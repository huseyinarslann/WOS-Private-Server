"""The Labyrinth / Relic Adventure (req_relic_adventure_*): full real state machine.

Config: tools/labyrinth_config.json (gen_labyrinth_config.py; client v1.35.46
game_config_default_relic_adventure_* + basic_task_config +
systemconfig.relic_adventure).

Client-verified rules:
  * Activity id 2427001 (task activity 2430001), client notify_relic_adventure_info
    carries start_ts/end_ts/version/conf_id, current floor, is_auto, daily tasks,
    open_acc_box and free_gift_get_time.
  * conf_id 1..8 comes from relic_adventure_conf.condition_1 [24, start_day,
    end_day] against elapsed server days (now - state.created) // 86400.
  * Every floor has 25 grid positions. Player first selects the big reward
    (req_relic_adventure_select reward_id = choose_reward.num 1..5 for the
    current floor's reward_group), then opens the floor
    (req_relic_adventure_start_floor is_open=true). Each draw picks one
    unrevealed position (req_relic_adventure_draw grid_id) or auto draws
    (req_relic_adventure_auto_draw) and consumes 1 ticket (item 620188,
    systemconfig.relic_adventure.cost_item). The response grid.index is the
    drop_reward slot: 1 = big reward, 2..25 = normal drop rewards.
  * Big reward draws advance the floor ((floor-1) % 5 + 1 selects the floor
    config; floor 5/10/... are special type 2 floors). Guaranteed by
    systemconfig guaranteeed_num1=14 (normal) / guaranteeed_num2=22 (special)
    draws; the per-draw big-reward rate tiers come from
    relic_adventure_guaranteeed groups 1/2 (rate 99999 = forced).
  * Milestone boxes (relic_adventure_reward_box, 21 rows sort 1..21,
    floor_num 2..100) are claimable once when pass_floor >= floor_num
    (pass_floor = floor-1, or floor_num=2000 when the final floor's big
    reward was drawn).
  * Daily tasks = conf.task_group tasks + conf.consume_task_groups tasks for
    the current activity day; reset on local calendar day change. Task type
    288 advances per grid draw; type 120/160/158 follow alliance donate /
    defeat polar terror / soldier training via daily.add_progress hooks;
    type 164 (jump 40052) is an unmodeled paid/pack task and stays incomplete.
  * systemconfig.free_item=3 is interpreted (estimated) as 3 free tickets per
    local day granted on first ensure/login.
  * free_gift is empty in the client config -> 3503 (no free gift reward).

All rewards and purchases are persisted in SQLite (audit + resource ledger via
experts._grant_pairs for resource ids); state is mirrored to JSON.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import features
import experts
from features import ok, push

_CFG = None
_RNG = random.Random()

ACTIVITY_ID = 2427001
E_COND = 3503
E_UNSELECTED = 16000        # err_relic_adventure_unselected_big_reward
E_HAVE_OPENED = 16001       # err_relic_adventure_have_opened
E_MAX_FLOOR = 16002         # err_relic_adventure_max_floor
E_TASK_NOT_FINISH = 16003   # err_relic_adventure_task_not_finish
E_TASK_REWARDED = 16004     # err_relic_adventure_task_rewarded
E_BOX_OPENED = 16005        # err_relic_adventure_box_opened
E_BOX_LACK = 16006          # err_relic_adventure_box_lack
E_FREE_GIFT = 16007         # err_relic_adventure_free_gift
E_ITEM_LACK = 16008         # err_relic_adventure_item_lack

DRAW_HOOKS = {
    "alliance_donate": {120},
    "defeat_polar_terror": {160},
    "train_321": {158},
    "train_322": {158},
    "train_323": {158},
}
LEGACY_KEYS = ("tasks", "selected", "boxes", "floors", "auto")


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "labyrinth_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[labyrinth] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return int(default)


def _day_str(now: int) -> str:
    return time.strftime("%Y%m%d", time.localtime(int(now)))


def _new_floor(floor: int) -> dict:
    return {"floor": int(floor), "big_reward": None, "open_grids": {}, "is_open": False}


# ---------------------------------------------------------------------------
# config helpers
# ---------------------------------------------------------------------------

def _conf_row(conf_id: int) -> dict:
    rows = config().get("conf") or []
    idx = max(1, min(len(rows), _int(conf_id, 1))) - 1
    return rows[idx]


def _floor_cfg(conf_id: int, floor: int) -> dict:
    cfg = config()
    crow = _conf_row(conf_id)
    rows = cfg["floors"][str(crow["group"])]
    return rows[(_int(floor, 1) - 1) % len(rows)]


def _boxes_for(conf: dict) -> list[dict]:
    cfg = config()
    return cfg["boxes"].get(str(conf.get("reward_box_group") or 1001)) or []


def _select_conf(data: dict, now: int) -> tuple[int, dict, int, int, int]:
    cfg = config()
    created = _int(data.get("created"), now) or now
    elapsed = max(0, (int(now) - created) // 86400)
    rows = cfg.get("conf") or []
    chosen, cid = rows[-1], len(rows)
    for i, row in enumerate(rows, start=1):
        cond = row.get("condition") or [24, 0, 999999]
        if _int(cond[1]) <= elapsed <= _int(cond[2]):
            chosen, cid = row, i
            break
    start_ts = created + _int(chosen.get("start_day")) * 86400
    end_ts = created + (_int(chosen.get("end_day")) + 1) * 86400 - 1
    return cid, chosen, start_ts, end_ts, elapsed


def _task_day_index(ra: dict, now: int) -> int:
    start = _int(ra.get("start_ts"), now) or now
    elapsed = max(0, (int(now) - start) // 86400)
    return max(1, min(5, elapsed + 1))


def _active_task_ids(ra: dict, conf: dict, now: int) -> list[int]:
    cfg = config()
    day = str(_task_day_index(ra, now))
    out: list[int] = []
    groups = [conf.get("task_group")] + list(conf.get("consume_task_groups") or [])
    for g in groups:
        days = (cfg.get("task_groups") or {}).get(str(g)) or {}
        ids = days.get(day) or days.get("1") or []
        for tid in ids:
            tid = _int(tid)
            if tid and tid not in out:
                out.append(tid)
    return out


def _reward_pairs(flat) -> list[tuple[int, int]]:
    out = []
    if isinstance(flat, (list, tuple)) and flat and not isinstance(flat[0], (list, tuple, dict)):
        for i in range(0, len(flat) - 1, 2):
            out.append((_int(flat[i]), _int(flat[i + 1])))
    elif isinstance(flat, (list, tuple)):
        for p in flat:
            if isinstance(p, dict):
                out.append((_int(p.get("id", p.get("k"))), _int(p.get("count", p.get("v")))))
            elif isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append((_int(p[0]), _int(p[1])))
    return [(a, b) for a, b in out if a > 0 and b > 0]


def _floor_payload(fd: dict) -> dict:
    d = {
        "floor": _int(fd.get("floor"), 1),
        "open_grids": [
            {"id": _int(k), "index": _int(v.get("index"))}
            for k, v in sorted((fd.get("open_grids") or {}).items(), key=lambda kv: _int(kv[0]))
        ],
        "is_open": bool(fd.get("is_open")),
    }
    if fd.get("big_reward") is not None:
        d["big_reward"] = _int(fd.get("big_reward"))
    return d


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _ensure_locked(st, now: int) -> dict:
    """Normalise/migrate data["relic_adventure"] (idempotent). Caller holds st.lock."""
    cfg = config()
    ra = st.data.get("relic_adventure")
    changed = False
    if not isinstance(ra, dict):
        ra = {}
        st.data["relic_adventure"] = ra
        changed = True

    conf_id, crow, start_ts, end_ts, _elapsed = _select_conf(st.data, now)
    floor_num = _int(crow.get("floor_num"), 2000)
    prev_conf = _int(ra.get("conf_id"), 0)

    legacy_keys = [k for k in LEGACY_KEYS if k in ra]
    migrated = bool(legacy_keys)
    if migrated:
        auto_old = bool(ra.get("auto", ra.get("is_auto", False)))
        floor_old = max(1, min(floor_num, _int(ra.get("floor"), 1)))
        for k in legacy_keys:
            ra.pop(k, None)
        ra["is_auto"] = auto_old
        ra["floor"] = floor_old
        ra["max_floor"] = max(floor_old, _int(ra.get("max_floor"), floor_old))
        ra["floor_data"] = _new_floor(floor_old)
        ra["open_acc_box"] = []
        ra["quests"] = {}
        ra["finishs"] = {}
        ra["task_day"] = ""
        changed = True

    defaults = {
        "conf_id": 0, "group": 0, "start_ts": 0, "end_ts": 0, "version": 0,
        "floor": 1, "max_floor": 1, "is_auto": False, "draws": 0,
        "task_day": "", "quests": {}, "finishs": {}, "open_acc_box": [],
        "free_gift_ts": 0, "free_gift_day": "", "free_day": "",
        "winning_records": [], "next_record": 0, "schema": 2,
    }
    for k, dv in defaults.items():
        if k not in ra or ra[k] is None or (isinstance(dv, dict) and not isinstance(ra[k], dict)):
            ra[k] = list(dv) if isinstance(dv, list) else (dict(dv) if isinstance(dv, dict) else dv)
            changed = True
    if ra.get("schema") != 2:
        ra["schema"] = 2
        changed = True
    if not isinstance(ra.get("quests"), dict):
        ra["quests"] = {}
        changed = True
    if not isinstance(ra.get("finishs"), dict):
        ra["finishs"] = {}
        changed = True
    if not isinstance(ra.get("winning_records"), list):
        ra["winning_records"] = []
        changed = True
    if not isinstance(ra.get("open_acc_box"), list):
        ra["open_acc_box"] = []
        changed = True
    # normalise open_acc_box to unique sorted ints
    boxes_norm = sorted({_int(x) for x in ra.get("open_acc_box") or [] if _int(x) > 0})
    if boxes_norm != ra.get("open_acc_box"):
        ra["open_acc_box"] = boxes_norm
        changed = True

    # conf period handling
    if prev_conf == 0:
        ra["conf_id"] = conf_id
        ra["group"] = _int(crow.get("group"))
        ra["start_ts"] = start_ts
        ra["end_ts"] = end_ts
        ra["version"] = conf_id
        changed = True
    elif prev_conf != conf_id:
        old_floor = _int(ra.get("floor"), 1)
        ra["conf_id"] = conf_id
        ra["group"] = _int(crow.get("group"))
        ra["start_ts"] = start_ts
        ra["end_ts"] = end_ts
        ra["version"] = conf_id
        ra["floor"] = 1
        ra["max_floor"] = 1
        ra["floor_data"] = _new_floor(1)
        ra["open_acc_box"] = []
        ra["quests"] = {}
        ra["finishs"] = {}
        ra["task_day"] = ""
        changed = True
        st.audit("labyrinth_period_rollover", category="activities",
                 before={"conf_id": prev_conf, "floor": old_floor},
                 after={"conf_id": conf_id, "floor": 1},
                 detail={"group": ra["group"], "start_ts": start_ts, "end_ts": end_ts})

    # current floor data
    floor = max(1, min(floor_num, _int(ra.get("floor"), 1)))
    if floor != _int(ra.get("floor"), 0):
        ra["floor"] = floor
        changed = True
    ra["max_floor"] = max(floor, _int(ra.get("max_floor"), floor))
    fd = ra.get("floor_data")
    if not isinstance(fd, dict):
        fd = _new_floor(floor)
        ra["floor_data"] = fd
        changed = True
    else:
        if _int(fd.get("floor"), 0) != floor:
            fd = _new_floor(floor)
            ra["floor_data"] = fd
            changed = True
        befor = json.dumps(fd, sort_keys=True, ensure_ascii=False)
        og = fd.get("open_grids")
        if not isinstance(og, dict):
            og = {}
        nog = {}
        for k, v in og.items():
            if isinstance(v, dict):
                gid = _int(v.get("id", k))
                idx = _int(v.get("index"))
                if gid > 0 and 1 <= idx <= 25:
                    nog[str(gid)] = {"id": gid, "index": idx}
        fd["open_grids"] = nog
        br = fd.get("big_reward")
        fd["big_reward"] = _int(br) if br not in (None, 0, "0") else None
        fd["is_open"] = bool(fd.get("is_open"))
        if json.dumps(fd, sort_keys=True, ensure_ascii=False) != befor:
            changed = True
    ra["is_auto"] = bool(ra.get("is_auto"))

    today = _day_str(now)
    if ra.get("task_day") != today:
        ra["task_day"] = today
        ra["quests"] = {}
        ra["finishs"] = {}
        changed = True

    # daily free tickets (estimated interpretation of systemconfig.free_item=3)
    free_n = max(0, _int((cfg.get("system") or {}).get("free_item"), 0))
    if free_n > 0 and ra.get("free_day") != today:
        cost_id = _int((cfg.get("system") or {}).get("cost_item"), 620188)
        prev_free_day = ra.get("free_day") or ""
        st.add_item(cost_id, free_n)
        ra["free_day"] = today
        changed = True
        st.audit("labyrinth_daily_free_tickets", category="activities",
                 before={"free_day": prev_free_day, "tickets": 0},
                 after={"free_day": today, "tickets": free_n},
                 detail={"cost_item": cost_id, "free_item": free_n, "day": today,
                         "estimated": True})

    if migrated:
        st.audit("labyrinth_migrate_legacy", category="activities",
                 before={"floor": ra["floor"], "draws": _int(ra.get("draws"))},
                 after={"conf_id": ra["conf_id"], "floor": ra["floor"], "draws": _int(ra.get("draws"))},
                 detail={"legacy_keys": legacy_keys, "reset_floor_data": True})
    if changed:
        st.save()
    return ra


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        before = json.dumps(st.data.get("relic_adventure"), sort_keys=True, ensure_ascii=False)
        ra = _ensure_locked(st, now)
        return json.dumps(ra, sort_keys=True, ensure_ascii=False) != before


def _info_locked(st, ra: dict, now: int) -> dict:
    cfg = config()
    conf = _conf_row(ra["conf_id"])
    active = _active_task_ids(ra, conf, now)
    quests, finishs = [], []
    for tid in active:
        t = cfg["tasks"].get(str(tid)) or {}
        if str(tid) in ra["finishs"]:
            finishs.append({"id": int(tid), "isgetaward": True})
        else:
            p = _int(ra["quests"].get(str(tid)), 0)
            if p > 0:
                quests.append({"id": int(tid), "progress": min(p, _int(t.get("num"), 1))})
    return {
        "id": ACTIVITY_ID,
        "start_ts": _int(ra.get("start_ts")),
        "end_ts": _int(ra.get("end_ts")),
        "version": _int(ra.get("version"), ra["conf_id"]),
        "conf_id": _int(ra.get("conf_id"), 1),
        "floor": _floor_payload(ra["floor_data"]),
        "is_auto": bool(ra.get("is_auto")),
        "tasks": {"quests": quests, "finishs": finishs},
        "open_acc_box": [{"k": _int(s), "v": True} for s in ra.get("open_acc_box") or []],
        "free_gift_get_time": _int(ra.get("free_gift_ts")),
    }


def info_payload(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        ra = _ensure_locked(st, now)
        return _info_locked(st, ra, now)


def winning_records_payload(st) -> list[dict]:
    ra = st.data.get("relic_adventure") or {}
    return list(ra.get("winning_records") or [])


# ---------------------------------------------------------------------------
# grant / push helpers
# ---------------------------------------------------------------------------

def _grant(st, pairs: list[tuple[int, int]], reason: str):
    pp = [(int(a), int(b)) for a, b in pairs if _int(a) > 0 and _int(b) > 0]
    if not pp:
        return [], [], []
    return experts._grant_pairs(st, pp, reason)


def _emit(srv, conn, pushes: list[tuple[str, dict]]) -> None:
    for name, data in pushes or []:
        push(srv, conn, name, data)


def _grant_pushes(out, res_add, bag_add) -> list[tuple[str, dict]]:
    ps = []
    if res_add:
        ps.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        ps.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return ps


def _merge_out(acc: list[dict], items: list[dict]) -> None:
    by = {_int(e.get("k")): i for i, e in enumerate(acc)}
    for e in items or []:
        k = _int(e.get("k"))
        if k not in by:
            by[k] = len(acc)
            acc.append({"k": k, "v": _int(e.get("v"))})
        else:
            acc[by[k]]["v"] = _int(acc[by[k]].get("v")) + _int(e.get("v"))


def _merge_adds(acc: list[dict], items: list[dict]) -> None:
    by = {_int(e.get("id")): i for i, e in enumerate(acc)}
    for e in items or []:
        iid = _int(e.get("id"))
        if iid not in by:
            by[iid] = len(acc)
            acc.append({"id": iid, "count": _int(e.get("count"))})
        else:
            acc[by[iid]]["count"] = _int(acc[by[iid]].get("count")) + _int(e.get("count"))


def _update_pushes(changed: list[dict]) -> list[tuple[str, dict]]:
    return [("notify_relic_adventure_update",
             {"id": ACTIVITY_ID, "quest": {"id": _int(c.get("id")), "progress": _int(c.get("progress"))}})
            for c in changed or []]


# ---------------------------------------------------------------------------
# draw logic
# ---------------------------------------------------------------------------

def _big_weight(cfg: dict, floor_type: int, next_draw_num: int) -> int:
    gtype = "1" if _int(floor_type, 1) == 1 else "2"
    tiers = (cfg.get("guarantee") or {}).get(gtype) or []
    rate = _int((cfg.get("drop_reward") or {}).get("1", {}).get("rate_c"), 2)
    for row in tiers:
        if next_draw_num >= _int(row.get("num"), 1):
            rate = _int(row.get("rate"), rate)
    return rate


def _pick_index(cfg: dict, fd: dict, floor_cfg: dict) -> int:
    used = {_int(g.get("index")) for g in (fd.get("open_grids") or {}).values()}
    normals = [i for i in range(2, 26) if i not in used]
    big_avail = 1 not in used
    if not normals:
        return 1
    if not big_avail:
        return _RNG.choice(normals)
    next_num = len(fd.get("open_grids") or {}) + 1
    ftype = _int(floor_cfg.get("type"), 1)
    limit = _int((cfg.get("system") or {}).get("guaranteeed_num1" if ftype == 1 else "guaranteeed_num2"), 14)
    rate = _big_weight(cfg, ftype, next_num)
    if next_num >= limit or rate >= 99999:
        return 1
    cands = [1] + normals
    weights = [max(1, rate)] + [max(1, _int((cfg.get("drop_reward") or {}).get(str(i), {}).get("rate_c"), 10))
                                for i in normals]
    return _RNG.choices(cands, weights=weights, k=1)[0]


def _winning_record(st, ra: dict, pair: list[int], open_num: int, now: int) -> dict:
    rid = _int(ra.get("next_record"), 0) + 1
    ra["next_record"] = rid
    rec = {
        "uid": _int(st.data.get("uid")),
        "item_id": _int(pair[0]),
        "item_count": _int(pair[1]),
        "open_num": _int(open_num),
        "record_ts": int(now),
        "record_id": rid,
        "nick_name": str(st.data.get("nickname") or "Chief"),
        "abbr": "MOCK",
    }
    recs = ra.setdefault("winning_records", [])
    recs.append(rec)
    limit = max(1, _int((config().get("system") or {}).get("record_max_number"), 100))
    if len(recs) > limit:
        del recs[:-limit]
    return rec


def _draw_one_locked(st, ra: dict, fd: dict, grid_id: int, now: int) -> dict:
    cfg = config()
    conf = _conf_row(ra["conf_id"])
    floor_num = _int(conf.get("floor_num"), 2000)
    floor_cfg = _floor_cfg(ra["conf_id"], fd["floor"])
    idx = _pick_index(cfg, fd, floor_cfg)
    if idx == 1:
        rg = str(floor_cfg.get("reward_group"))
        opt = _int(fd.get("big_reward"), 1)
        row = next((r for r in (cfg.get("choose_reward") or {}).get(rg, []) if _int(r.get("num")) == opt), None)
        if row is None:
            raise RuntimeError("labyrinth: no choose reward %s/%s" % (rg, opt))
        pair = [_int(row["item"][0]), _int(row["item"][1])]
    else:
        slot = (cfg.get("drop_reward") or {}).get(str(idx)) or {}
        rp = slot.get("reward") or [0, 0]
        pair = [_int(rp[0]), _int(rp[1])]

    cost_id = _int((cfg.get("system") or {}).get("cost_item"), 620188)
    st.add_item(cost_id, -1)
    out, res_add, bag_add = _grant(st, [(pair[0], pair[1])], "labyrinth_draw")
    fd.setdefault("open_grids", {})[str(grid_id)] = {"id": int(grid_id), "index": int(idx)}
    ra["draws"] = _int(ra.get("draws"), 0) + 1
    open_num = len(fd["open_grids"])
    advanced = False
    floor_out = None
    record = None
    if idx == 1:
        record = _winning_record(st, ra, pair, open_num, now)
        if _int(fd.get("floor"), 1) < floor_num:
            newf = _int(fd["floor"], 1) + 1
            ra["floor"] = newf
            ra["max_floor"] = max(_int(ra.get("max_floor"), 1), newf)
            nfd = _new_floor(newf)
            ra["floor_data"] = nfd
            advanced = True
            floor_out = _floor_payload(nfd)
        else:
            fd["is_open"] = False
            ra["max_floor"] = max(_int(ra.get("max_floor"), 1), _int(fd.get("floor"), 1))
            advanced = True
            floor_out = _floor_payload(fd)
    return {
        "grid": {"id": int(grid_id), "index": int(idx)},
        "pair": pair, "out": out, "res_add": res_add, "bag_add": bag_add,
        "big": idx == 1, "advanced": advanced, "floor": floor_out,
        "record": record, "open_num": open_num,
    }


def _add_draw_progress_locked(st, ra: dict, conf: dict, amount: int, now: int) -> list[dict]:
    cfg = config()
    changed = []
    for tid in _active_task_ids(ra, conf, now):
        if str(tid) in ra["finishs"]:
            continue
        t = (cfg.get("tasks") or {}).get(str(tid)) or {}
        if _int(t.get("task_type")) != 288:
            continue
        old = _int(ra["quests"].get(str(tid)), 0)
        num = max(1, _int(t.get("num"), 1))
        new = min(num, old + int(amount))
        if new != old:
            ra["quests"][str(tid)] = new
            changed.append({"id": int(tid), "progress": new})
    return changed


def _progress_for_types_locked(st, ra: dict, conf: dict, task_types: set[int], amount: int, now: int) -> list[dict]:
    cfg = config()
    changed = []
    for tid in _active_task_ids(ra, conf, now):
        if str(tid) in ra["finishs"]:
            continue
        t = (cfg.get("tasks") or {}).get(str(tid)) or {}
        if _int(t.get("task_type")) not in task_types:
            continue
        old = _int(ra["quests"].get(str(tid)), 0)
        num = max(1, _int(t.get("num"), 1))
        new = min(num, old + int(amount))
        if new != old:
            ra["quests"][str(tid)] = new
            changed.append({"id": int(tid), "progress": new})
    return changed


def on_daily_progress(st, hook: str, amount: int, now: int | None = None) -> list[dict]:
    """Called by daily.add_progress: advances Labyrinth cross-activity tasks."""
    types = DRAW_HOOKS.get(str(hook or ""))
    if not types or _int(amount) <= 0:
        return []
    now = _now() if now is None else int(now)
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        changed = _progress_for_types_locked(st, ra, conf, types, _int(amount), now)
        if changed:
            st.save()
        return changed


def _is_all_over(ra: dict, conf: dict) -> bool:
    fd = ra.get("floor_data") or {}
    floor_num = _int(conf.get("floor_num"), 2000)
    if _int(fd.get("floor"), 1) < floor_num:
        return False
    return any(_int(g.get("index")) == 1 for g in (fd.get("open_grids") or {}).values())


def _pass_floor(ra: dict, conf: dict) -> int:
    floor_num = _int(conf.get("floor_num"), 2000)
    if _is_all_over(ra, conf):
        return floor_num
    return max(0, _int((ra.get("floor_data") or {}).get("floor"), 1) - 1)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

@features.handler("req_relic_adventure_select")
def h_select(srv, conn, req):
    req = req or {}
    reward_id = _int(req.get("reward_id"))
    now = _now()
    st = srv.state
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        fd = ra["floor_data"]
        if fd.get("is_open"):
            return ok(code=E_HAVE_OPENED)
        if fd.get("big_reward") is not None:
            return ok(code=E_COND)
        floor_cfg = _floor_cfg(ra["conf_id"], fd["floor"])
        opts = (config().get("choose_reward") or {}).get(str(floor_cfg.get("reward_group"))) or []
        if reward_id not in {_int(r.get("num")) for r in opts}:
            return ok(code=E_COND)
        fd["big_reward"] = reward_id
        st.save()
        st.audit("labyrinth_select_big_reward", category="activities",
                 before={"floor": fd["floor"], "big_reward": None},
                 after={"floor": fd["floor"], "big_reward": reward_id},
                 detail={"reward_group": floor_cfg.get("reward_group"), "conf_id": ra["conf_id"],
                         "reward_opt": next(r["item"] for r in opts if _int(r.get("num")) == reward_id)})
    return ok(code=0)


@features.handler("req_relic_adventure_start_floor")
def h_start_floor(srv, conn, req):
    req = req or {}
    is_open = bool(req.get("is_open"))
    now = _now()
    st = srv.state
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        fd = ra["floor_data"]
        if is_open:
            if _is_all_over(ra, conf):
                return ok(code=E_MAX_FLOOR)
            if fd.get("big_reward") is None:
                return ok(code=E_UNSELECTED)
            if fd.get("is_open"):
                return ok(code=0)
            fd["is_open"] = True
            st.save()
            st.audit("labyrinth_start_floor", category="activities",
                     before={"floor": fd["floor"], "is_open": False},
                     after={"floor": fd["floor"], "is_open": True},
                     detail={"big_reward": fd.get("big_reward"), "conf_id": ra["conf_id"]})
            return ok(code=0)
        if fd.get("is_open"):
            fd["is_open"] = False
            st.save()
            st.audit("labyrinth_stop_floor", category="activities",
                     before={"floor": fd["floor"], "is_open": True},
                     after={"floor": fd["floor"], "is_open": False},
                     detail={"conf_id": ra["conf_id"]})
        return ok(code=0)


@features.handler("req_relic_adventure_draw")
def h_draw(srv, conn, req):
    req = req or {}
    grid_id = _int(req.get("grid_id"))
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        fd = ra["floor_data"]
        if fd.get("big_reward") is None:
            return ok(code=E_UNSELECTED)
        if not fd.get("is_open"):
            return ok(code=E_HAVE_OPENED)
        if grid_id < 1 or grid_id > 25 or str(grid_id) in (fd.get("open_grids") or {}):
            return ok(code=E_COND)
        cfg = config()
        cost_id = _int((cfg.get("system") or {}).get("cost_item"), 620188)
        if st.item_count(cost_id) < 1:
            return ok(code=E_ITEM_LACK)
        floor_before = _int(fd.get("floor"), 1)
        res = _draw_one_locked(st, ra, fd, grid_id, now)
        changed = _add_draw_progress_locked(st, ra, conf, 1, now)
        st.save()
        st.audit("labyrinth_draw", category="activities",
                 before={"floor": floor_before, "draws": _int(ra.get("draws"), 0) - 1},
                 after={"floor": _int(ra.get("floor"), 1), "draws": _int(ra.get("draws"))},
                 detail={"conf_id": ra["conf_id"], "grid_id": grid_id, "index": res["grid"]["index"],
                         "reward": res["out"], "cost_item": cost_id, "cost_count": 1,
                         "big": res["big"], "advanced": res["advanced"],
                         "open_acc_box": ra.get("open_acc_box") or []})
        pushes.append(("notify_backpack_update", {"type": "del", "data": [{"id": cost_id, "count": 1}]}))
        pushes += _grant_pushes(res["out"], res["res_add"], res["bag_add"])
        pushes += _update_pushes(changed)
        if res["record"]:
            pushes.append(("notify_relic_adventure_winning_records",
                           {"id": ACTIVITY_ID, "records": [res["record"]]}))
        out = ok(code=0, grid=res["grid"])
        if res["advanced"] and res["floor"] is not None:
            out["floor"] = res["floor"]
    _emit(srv, conn, pushes)
    try:
        import daily as _daily
        _daily.add_progress(st, "labyrinth_challenge", 1, now)
    except Exception:  # noqa: BLE001
        pass
    return out


@features.handler("req_relic_adventure_auto_draw")
def h_auto_draw(srv, conn, req):
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        fd = ra["floor_data"]
        if fd.get("big_reward") is None:
            return ok(code=E_UNSELECTED)
        if not fd.get("is_open"):
            return ok(code=E_HAVE_OPENED)
        cfg = config()
        cost_id = _int((cfg.get("system") or {}).get("cost_item"), 620188)
        if st.item_count(cost_id) < 1:
            return ok(code=E_ITEM_LACK)
        floor_before = _int(fd.get("floor"), 1)
        draws_before = _int(ra.get("draws"), 0)
        grids: list[dict] = []
        total_out: list[dict] = []
        total_res: list[dict] = []
        total_bag: list[dict] = []
        advanced = False
        floor_out = None
        record = None
        while st.item_count(cost_id) > 0 and fd.get("is_open"):
            used = {_int(k) for k in (fd.get("open_grids") or {})}
            choices = [i for i in range(1, 26) if i not in used]
            if not choices:
                break
            gid = _RNG.choice(choices)
            res = _draw_one_locked(st, ra, fd, gid, now)
            grids.append(res["grid"])
            _merge_out(total_out, res["out"])
            _merge_adds(total_res, res["res_add"])
            _merge_adds(total_bag, res["bag_add"])
            if res["big"]:
                advanced = True
                floor_out = res["floor"]
                record = res["record"]
                break
        if not grids:
            return ok(code=E_ITEM_LACK)
        changed = _add_draw_progress_locked(st, ra, conf, len(grids), now)
        st.save()
        st.audit("labyrinth_auto_draw", category="activities",
                 before={"floor": floor_before, "draws": draws_before},
                 after={"floor": _int(ra.get("floor"), 1), "draws": _int(ra.get("draws"))},
                 detail={"conf_id": ra["conf_id"], "grids": grids, "draws": len(grids),
                         "reward": total_out, "cost_item": cost_id, "cost_count": len(grids),
                         "big": advanced, "advanced": advanced})
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": cost_id, "count": len(grids)}]}))
        pushes += _grant_pushes(total_out, total_res, total_bag)
        pushes += _update_pushes(changed)
        if record:
            pushes.append(("notify_relic_adventure_winning_records",
                           {"id": ACTIVITY_ID, "records": [record]}))
        out = ok(code=0, grids=grids)
        if advanced and floor_out is not None:
            out["floor"] = floor_out
    _emit(srv, conn, pushes)
    try:
        import daily as _daily
        _daily.add_progress(st, "labyrinth_challenge", len(grids), now)
    except Exception:  # noqa: BLE001
        pass
    return out


@features.handler("req_relic_adventure_task")
def h_task(srv, conn, req):
    req = req or {}
    tid = _int(req.get("task_id", req.get("id")))
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        active = _active_task_ids(ra, conf, now)
        if tid not in active:
            # accept legacy old-mock id field only when no task_id was sent
            return ok(code=E_COND)
        cfg = config()
        t = (cfg.get("tasks") or {}).get(str(tid)) or {}
        if str(tid) in ra["finishs"]:
            return ok(code=E_TASK_REWARDED)
        prog = _int(ra["quests"].get(str(tid)), 0)
        num = max(1, _int(t.get("num"), 1))
        if prog < num:
            return ok(code=E_TASK_NOT_FINISH)
        pairs = _reward_pairs(t.get("reward") or [])
        out, res_add, bag_add = _grant(st, pairs, "labyrinth_task_reward")
        ra["finishs"][str(tid)] = True
        st.save()
        st.audit("labyrinth_task_reward", category="activities",
                 before={"task_id": tid, "progress": prog, "finished": False},
                 after={"task_id": tid, "finished": True},
                 detail={"reward": out, "task_type": _int(t.get("task_type")),
                         "day": ra.get("task_day"), "conf_id": ra["conf_id"]})
        pushes += _grant_pushes(out, res_add, bag_add)
    _emit(srv, conn, pushes)
    return ok(code=0)


@features.handler("req_relic_adventure_acc_box")
def h_acc_box(srv, conn, req):
    req = req or {}
    box_id = _int(req.get("reward_id"))
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        row = next((b for b in _boxes_for(conf) if _int(b.get("sort")) == box_id), None)
        if row is None:
            return ok(code=E_COND)
        claimed = {_int(x) for x in ra.get("open_acc_box") or []}
        if box_id in claimed:
            return ok(code=E_BOX_OPENED)
        pass_floor = _pass_floor(ra, conf)
        if _int(row.get("floor_num")) > pass_floor:
            return ok(code=E_BOX_LACK)
        pair = [_int(row["reward"][0]), _int(row["reward"][1])]
        out, res_add, bag_add = _grant(st, [(pair[0], pair[1])], "labyrinth_acc_box")
        ra["open_acc_box"] = sorted(claimed | {box_id})
        st.save()
        st.audit("labyrinth_acc_box", category="activities",
                 before={"box": box_id, "claimed": False, "pass_floor": pass_floor},
                 after={"box": box_id, "claimed": True, "pass_floor": pass_floor},
                 detail={"floor_num": _int(row.get("floor_num")), "reward": out,
                         "conf_id": ra["conf_id"]})
        pushes += _grant_pushes(out, res_add, bag_add)
    _emit(srv, conn, pushes)
    return ok(code=0)


@features.handler("req_relic_adventure_set_auto")
def h_set_auto(srv, conn, req):
    val = bool((req or {}).get("is_auto"))
    now = _now()
    st = srv.state
    with st.lock:
        ra = _ensure_locked(st, now)
        before = bool(ra.get("is_auto"))
        if before != val:
            ra["is_auto"] = val
            st.save()
            st.audit("labyrinth_set_auto", category="activities",
                     before={"is_auto": before}, after={"is_auto": val},
                     detail={"conf_id": ra["conf_id"]})
    return ok(code=0)


@features.handler("req_relic_adventure_free_gift")
def h_free_gift(srv, conn, req):
    cfg = config()
    free_gift = ((cfg.get("gift") or {}).get("free_gift")) or []
    if not free_gift:
        # client config has no free gift reward -> never invent one
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        today = _day_str(now)
        if ra.get("free_gift_day") == today:
            return ok(code=E_FREE_GIFT, free_gift_get_time=_int(ra.get("free_gift_ts")))
        pairs = _reward_pairs(free_gift)
        out, res_add, bag_add = _grant(st, pairs, "labyrinth_free_gift")
        before_day = ra.get("free_gift_day") or ""
        ra["free_gift_ts"] = now
        ra["free_gift_day"] = today
        st.save()
        st.audit("labyrinth_free_gift", category="activities",
                 before={"free_gift_day": before_day, "free_gift_ts": _int(ra.get("free_gift_ts"))},
                 after={"free_gift_day": today, "free_gift_ts": now},
                 detail={"reward": out, "day": today, "config_driven": True})
        pushes += _grant_pushes(out, res_add, bag_add)
    _emit(srv, conn, pushes)
    return ok(code=0, free_gift_get_time=now)


@features.handler("req_relic_adventure_watch_winning_info", "req_relic_adventure_watch_winning_info_rsp")
def h_watch(srv, conn, req):
    return ok(code=0)


# ---------------------------------------------------------------------------
# cheat handlers (admin/test helpers; state changes audited)
# ---------------------------------------------------------------------------

@features.handler("req_cheat_relic_adventure_info")
def h_cheat_info(srv, conn, req):
    now = _now()
    _ensure_locked(srv.state, now)
    return ok(code=0)


@features.handler("req_cheat_relic_adventure_set_floor")
def h_cheat_set_floor(srv, conn, req):
    req = req or {}
    floor_id = _int(req.get("floor_id"), 1)
    now = _now()
    st = srv.state
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        floor_num = _int(conf.get("floor_num"), 2000)
        new_floor = max(1, min(floor_num, floor_id))
        old_floor = _int(ra.get("floor"), 1)
        ra["floor"] = new_floor
        ra["max_floor"] = max(_int(ra.get("max_floor"), 1), new_floor)
        ra["floor_data"] = _new_floor(new_floor)
        st.save()
        st.audit("labyrinth_cheat_set_floor", category="cheat",
                 before={"floor": old_floor}, after={"floor": new_floor},
                 detail={"floor_id": floor_id, "conf_id": ra["conf_id"]})
    return ok(code=0)


@features.handler("req_cheat_finish_relic_adventure_quest")
def h_cheat_finish_quest(srv, conn, req):
    req = req or {}
    tid = _int(req.get("task_id"))
    now = _now()
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        ra = _ensure_locked(st, now)
        conf = _conf_row(ra["conf_id"])
        if tid not in _active_task_ids(ra, conf, now):
            return ok(code=E_COND)
        t = (config().get("tasks") or {}).get(str(tid)) or {}
        num = max(1, _int(t.get("num"), 1))
        old = _int(ra["quests"].get(str(tid)), 0)
        ra["quests"][str(tid)] = num
        st.save()
        st.audit("labyrinth_cheat_finish_quest", category="cheat",
                 before={"task_id": tid, "progress": old}, after={"task_id": tid, "progress": num},
                 detail={"num": num, "conf_id": ra["conf_id"]})
        pushes += _update_pushes([{"id": tid, "progress": num}])
    _emit(srv, conn, pushes)
    return ok(code=0)
