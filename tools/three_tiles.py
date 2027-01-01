"""Three Tiles / Christmas Fantasia & Marvelous Fantasia.

Activity type 2911, activities 2911001 (Christmas Fantasia), 2911002 and
2911003 (Marvelous Fantasia).  Config: tools/three_tiles_config.json
(tools/gen_three_tiles_config.py).

Protocols (game_proto):
  * req_three_tiles_get_quest_reward 15781 {id, quest_id} -> {code}
  * req_three_tiles_get_progress_reward 15782 {id, progress} -> {code}
  * req_three_tiles_get_rank_info 15783 {id} -> {code, list_data, self_rank,
      self_rank_data}
  * req_three_tiles_start_level 15784 {id, level} -> {code, level_info}
  * req_three_tiles_over_level 15785 {id} -> {code}
  * req_three_tiles_level_use_item 15786 {id, item_id} -> {code}
  * req_three_tiles_level_click_gray 15787 {id, layer, key} -> {code}
  * req_three_tiles_get_level_info 15788 {id} -> {code, level_info}
  * notify_three_tiles_info 15810 {info, is_start_level}
  * notify_three_tiles_quest_upadte 15811 {id, quest{id, progress}}
  * notify_three_tiles_level_settlement 15812 {result, rank, progress,
      clear_card_nums, reward_card, ret_item, id, is_first, level,
      next_challenge_level}
  * notify_three_tiles_level_info 15813 {id, level_info}
  * notify_three_tiles_task_info 15814 {id, task_info}
  * Errors: 12001..12022 (THREE TILES errcode block) and 3503 for invalid /
    incomplete / already claimed task rewards.
  * Recover resources: 214 Marvelous Bell (2911001), 215 Marvelous Cocoa
    (2911002/2911003); 6 initial, +1 per 7200 s up to 10 (recover_attr_conf
    BuildMeta defaults); mirrored in data["resources"] and data["recover"].

Gameplay (ThreeTilesCtrl / ThreeTilesView / ThreeTilesRead):
  * A stage has a layered board built from three_tiles_pile positions plus
    countable_pos extra tiles (layers 1..count) and a multiset of card ids
    from cards_group (each count divisible by 3).
  * A tile is clickable when no tile in a higher layer occupies its 3x3
    neighbourhood (dx,dy in [-1,1]).  Clicking moves it from the board to
    select_data grouped after the last same card id (index += 1, appended to
    back_data).  Three same ids auto-eliminate (removed from select_data,
    back_data cleared, clear_card_nums += 3, cleared_triples[card_id] += 1,
    custom task type 171 +3).  select_data max is 7 items (12017 beyond).
  * Clearing the board while select_data is empty settles result 1: grants
    the stage reward pairs via experts._grant_pairs, increments progress
    (cap max_stage[0]=998), records pass_level[level]=true, chooses the next
    challenge level and pushes notify_three_tiles_level_settlement.
    Levels 1..21 / 22..42 / 43..63 belong to activities 2911001 / 2911002 /
    2911003.  Final level 21/42/63 ("The Grand Challenge") is routed once on
    the first clear of 20/41/62 when not yet passed; later clears of the
    pre-final level use config next_level (16/37/58); final level loops to
    itself (estimated).
  * Items: 620154 Remove/Shift (first up to 3 select tiles -> back_pos keys
    in the first layer lacking each key, append a layer if needed; storage
    zone max 4 layers -> 12020, empty select -> 12013); 620155 Withdraw
    (last back_data tile returns to its original layer/key; empty -> 12014);
    620156 Reconstruct (reshuffles board card ids in place, clears back_data,
    pushes notify_three_tiles_level_info; empty board -> 12015).  Free uses
    from stage free_items first; afterwards one backpack item is consumed
    (12011 if unavailable).  use_free_items[item_id] increments on every
    use; custom task type 173 +1 per successful use.
  * req_over_level ends a stage attempt as failed (settlement result 2,
    progress/challenge unchanged, entry cost not refunded) or the tick after
    end_ts settles an in-progress attempt as result 3 (ActOver) and refunds
    the entry cost via ret_item.  The event then archives to history, mail
    unclaimed milestone + completed task rewards (reward_mail 10166/10191,
    life 604800, subType 166/191) and the local rank 1 reward
    (rank_reward_mail 10167, life 604800, subType 167).
  * Permanent tasks (groups 106..110 -> 1314006..1314010, category 18):
    172 challenge stage x1, 171 eliminate 90/180/360 tiles, 173 use any item
    x5.  Progress is pushed with notify_three_tiles_quest_upadte (client
    spelling) and claimed through req_three_tiles_get_quest_reward.
  * Progress rewards at 1/3/5/10/15/16/18/20 stages cleared are claimed via
    req_three_tiles_get_progress_reward.
  * gift_group_arr exposes the eligible paid gift pack groups from
    three_tiles_gift: condition_1 is an elapsed server-day pair, condition_2
    is a LockCondition array (1 Stove>=v, 25 Stove v..v, 70 NotInTheScene).
    Gift purchase itself is handled by the generic gift/payment endpoints and
    is not part of this module.

Level generation (estimated): client config has positions and card counts
but no RNG; the server shuffles triple blocks and within-layer click order
(higher layers first) so clicking top layers in the generated order always
clears the stage.  The first generated board for a stage is stored in state
and resumed through get_level_info.

Read-only init_pushes returns notify_three_tiles_info while the estimated
28-day schedule is active (offset 17 -> cycle days 18..20; variant
cycle_index % 3 -> 2911001, 2911002, 2911003).  Non-natural accounts delegate
all 8 requests to previously captured legacy handlers.
"""
from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "three_tiles"
ACTIVITY_TYPE = 2911
ACTIVITY_IDS = (2911001, 2911002, 2911003)
ITEM_MOVE, ITEM_BACK, ITEM_REFRESH = 620154, 620155, 620156
VALID_ITEMS = (ITEM_MOVE, ITEM_BACK, ITEM_REFRESH)
RECOVER_IDS = (214, 215)
MAX_PROGRESS = 998
MAX_SELECT = 7
REQ_NAMES = (
    "req_three_tiles_get_quest_reward",
    "req_three_tiles_get_progress_reward",
    "req_three_tiles_get_rank_info",
    "req_three_tiles_start_level",
    "req_three_tiles_over_level",
    "req_three_tiles_level_use_item",
    "req_three_tiles_level_click_gray",
    "req_three_tiles_get_level_info",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_RNG = random.Random()

E_CONF = 12001
E_PROGRESS = 12002
E_PROGRESS_CLAIMED = 12003
E_PROGRESS_CFG = 12004
E_NOT_START = 12005
E_LEVEL_CFG = 12006
E_PREV_NOT_PASS = 12007
E_GEN_FAIL = 12008
E_IN_PROGRESS = 12009
E_CLICK_GRAY = 12010
E_ITEM = 12011
E_ITEM_EFFECT = 12012
E_REMOVE_FAIL = 12013
E_RECALL_FAIL = 12014
E_REFRESH_FAIL = 12015
E_NOT_REPEAT = 12016
E_SELECT_MAX = 12017
E_CHEAT = 12018
E_RANK = 12019
E_BACK_MAX = 12020
E_KEY = 12021
E_START = 12022
E_COND = 3503


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "three_tiles_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[three_tiles] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "activities": {},
                    "levels": {}, "piles": {}, "cards": [], "progress_rewards": {},
                    "rank_rewards": {}, "gifts": {}, "tasks": {}, "item_names": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return int(default)
        return int(float(v))
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _utc_day(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def _anchor(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def _server_day(data: dict, now: int) -> int:
    return int((int(now) - _anchor(data, now)) // 86400 + 1)


def _furnace_level(data: dict) -> int:
    b = ((data or {}).get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _sys() -> dict:
    return config().get("system") or {}


def _grid() -> dict:
    return _sys().get("grid") or {}


def _act(aid) -> dict | None:
    a = (config().get("activities") or {}).get(str(_int(aid)))
    return a if isinstance(a, dict) else None


def _level_cfg(aid: int, level: int) -> dict | None:
    lv = (config().get("levels") or {}).get(str(_int(level)))
    if isinstance(lv, dict) and _int(lv.get("activity_id")) == _int(aid):
        return lv
    return None


def _task(tid) -> dict | None:
    t = (config().get("tasks") or {}).get(str(_int(tid)))
    return t if isinstance(t, dict) and t.get("active") else None


def _tasks_for(act: dict) -> list[dict]:
    tasks = config().get("tasks") or {}
    return [tasks[t] for t in (act.get("tasks") or []) if isinstance(tasks.get(t), dict)]


def _shuffle(rng: random.Random, arr: list) -> None:
    for i in range(len(arr) - 1, 0, -1):
        j = rng.randrange(i + 1)
        arr[i], arr[j] = arr[j], arr[i]


def _decode_key(key: int) -> tuple[int, int]:
    key = int(key)
    y = key % 1000
    if y > 900:
        y -= 1000
    x = (key - y) // 1000
    return x, y


def _key(x: int, y: int) -> int:
    return int(x) * 1000 + int(y)


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    empty = {"active": False, "id": 0, "start_ts": 0, "end_ts": 0,
             "cycle_index": 0, "cycle_start": 0, "serial_no": 0,
             "start_day": 0, "anchor": 0}
    sc = config().get("schedule") or {}
    variants = [_int(x) for x in (sc.get("variants") or ACTIVITY_IDS)]
    if not _natural(data) or not variants:
        return empty
    if event_force.enabled(data):
        return event_force.window(data, now, id=int(variants[0]))
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return empty
    cycle_sec = max(86400, _int(sc.get("cycle_days"), 28) * 86400)
    offset = max(0, _int(sc.get("offset_days"), 17)) * 86400
    active_sec = max(86400, _int(sc.get("active_days"), 3) * 86400)
    idx = (int(now) - anchor) // cycle_sec
    cycle_start = anchor + idx * cycle_sec
    start = cycle_start + offset
    end = start + active_sec
    return {
        "active": bool(start <= int(now) < end),
        "id": int(variants[idx % len(variants)]),
        "start_ts": int(start), "end_ts": int(end),
        "cycle_index": int(idx), "cycle_start": int(cycle_start),
        "serial_no": int(idx + 1),
        "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


# ---------------------------------------------------------------------------
# recover resources 214 / 215
# ---------------------------------------------------------------------------

def _recover_defaults() -> dict:
    sy = _sys()
    d = (sy.get("recover") or {}).get("defaults") or {}
    return {"max": max(1, _int(d.get("max"), 10)), "cd": max(1, _int(d.get("cd"), 7200)),
            "recover": max(1, _int(d.get("recover"), 1))}


def _recover_attr(res_id: int) -> dict:
    d = _recover_defaults()
    rc = ((_sys().get("recover") or {}).get("attr_conf") or {}).get(str(_int(res_id))) or {}
    return {"max": max(1, _int(rc.get("max"), d["max"])),
            "cd": max(1, _int(rc.get("cd"), d["cd"])),
            "recover": max(1, _int(rc.get("recover"), d["recover"]))}


def _recover_root(data: dict, create: bool = False) -> dict:
    r = data.get("recover")
    if not isinstance(r, dict):
        if not create:
            return {}
        r = {}
        data["recover"] = r
    return r


def _recover_ent(data: dict, res_id: int, now: int, create: bool = False,
                 initial: int | None = None) -> tuple[dict | None, bool]:
    r = _recover_root(data, create=create)
    key = str(int(res_id))
    ent = r.get(key)
    attr = _recover_attr(res_id)
    if not isinstance(ent, dict):
        if not create:
            return None, False
        cnt = _int(initial, 0)
        ent = {"id": int(res_id), "count": int(cnt), "next_calc_ts": int(now),
               "recover": attr["recover"], "interval": attr["cd"], "max_count": attr["max"]}
        if cnt < attr["max"]:
            ent["next_calc_ts"] = int(now) + attr["cd"]
        r[key] = ent
        return ent, True
    changed = False
    for k, v in (("id", int(res_id)), ("recover", attr["recover"]),
                 ("interval", attr["cd"]), ("max_count", attr["max"])):
        if _int(ent.get(k), -1) != int(v):
            ent[k] = int(v)
            changed = True
    if "count" not in ent:
        ent["count"] = 0
        changed = True
    if "next_calc_ts" not in ent:
        ent["next_calc_ts"] = int(now)
        changed = True
    return ent, changed


def recover_public(ent: dict) -> dict:
    return {
        "id": _int(ent.get("id")), "count": _int(ent.get("count")),
        "next_calc_ts": _int(ent.get("next_calc_ts")),
        "recover": _int(ent.get("recover"), 1),
        "interval": _int(ent.get("interval"), 7200),
        "max_count": _int(ent.get("max_count"), 10),
    }


def recover_init_list(data: dict) -> list[dict]:
    r = _recover_root(data)
    out = []
    for res in RECOVER_IDS:
        ent = r.get(str(res))
        if isinstance(ent, dict):
            out.append(recover_public(ent))
    return out


def _advance_recover(ent: dict, now: int) -> bool:
    maxc = max(1, _int(ent.get("max_count"), 10))
    cnt = _int(ent.get("count"), 0)
    interval = max(1, _int(ent.get("interval"), 7200))
    rec = max(1, _int(ent.get("recover"), 1))
    nxt = _int(ent.get("next_calc_ts"), now)
    if cnt >= maxc:
        if nxt != int(now):
            ent["next_calc_ts"] = int(now)
            return True
        return False
    if nxt <= 0:
        nxt = int(now)
    if int(now) < nxt:
        return False
    steps = 1 + (int(now) - nxt) // interval
    add = min(maxc - cnt, steps * rec)
    if add <= 0:
        return False
    cnt += add
    used_steps = (add + rec - 1) // rec
    nxt = nxt + used_steps * interval
    if cnt >= maxc:
        nxt = int(now)
    ent["count"] = cnt
    ent["next_calc_ts"] = nxt
    return True


def _push_recover(pushes: list, ent: dict) -> None:
    pushes.append(("notify_recover_resource_update", {"data": [recover_public(ent)]}))


def _advance_recovers_locked(st, now: int, pushes: list) -> bool:
    data = st.data
    r = _recover_root(data)
    changed = False
    for res in RECOVER_IDS:
        ent = r.get(str(res))
        if not isinstance(ent, dict):
            continue
        before = _int(ent.get("count"), 0)
        if not _advance_recover(ent, now):
            continue
        changed = True
        after = _int(ent.get("count"), 0)
        data.setdefault("resources", {})[str(res)] = after
        if after != before:
            st.note_resource_reason(res, "three_tiles_recover")
            pushes.append(("notify_resource_update",
                           {"type": "add", "data": [{"id": int(res), "count": after - before}]}))
        _push_recover(pushes, ent)
    return changed


def _spend_recover_locked(st, ent: dict, res_id: int, n: int, now: int,
                          pushes: list, reason: str) -> bool:
    have = _int(ent.get("count"), 0)
    if have < int(n):
        return False
    was_full = have >= _int(ent.get("max_count"), 10)
    ent["count"] = have - int(n)
    if was_full or _int(ent.get("next_calc_ts")) <= 0:
        ent["next_calc_ts"] = int(now) + max(1, _int(ent.get("interval"), 7200))
    st.data.setdefault("resources", {})[str(int(res_id))] = _int(ent.get("count"))
    st.note_resource_reason(int(res_id), reason)
    pushes.append(("notify_resource_update",
                   {"type": "del", "data": [{"id": int(res_id), "count": int(n)}]}))
    _push_recover(pushes, ent)
    return True


def _ensure_activity_recover_locked(st, act: dict, now: int, events: list,
                                    new_cycle: bool) -> bool:
    """Create/normalize the event recover resource and mirror resources.

    On a new activity cycle the resource is topped up to its configured
    initial count (6) if lower (estimated; resource_desc_214/215 say Chiefs
    begin with 6 per event).  Existing balances above 6 are kept."""
    data = st.data
    cfg = act.get("config") or {}
    res = _int(cfg.get("recover_res"))
    init = [int(x) for x in (cfg.get("recover_res_initial") or [res, 6])]
    init_cnt = init[1] if len(init) >= 2 and init[0] == res else 6
    r = _recover_root(data, create=True)
    existed = isinstance(r.get(str(res)), dict)
    ent, ent_changed = _recover_ent(data, res, now, create=True, initial=init_cnt)
    assert ent is not None
    changed = ent_changed
    before_cnt = _int(ent.get("count"), 0)
    if new_cycle and _int(ent.get("count"), 0) < init_cnt:
        ent["count"] = int(init_cnt)
        if _int(ent.get("count"), 0) >= _int(ent.get("max_count"), 10):
            ent["next_calc_ts"] = int(now)
        else:
            ent["next_calc_ts"] = int(now) + max(1, _int(ent.get("interval"), 7200))
        changed = True
    res_key = str(res)
    resources = data.setdefault("resources", {})
    cur_res = _int(resources.get(res_key), 0)
    target = _int(ent.get("count"), 0)
    diff = target - cur_res
    if diff != 0:
        resources[res_key] = target
        st.note_resource_reason(res, "three_tiles_initial")
        pushes_add = diff if diff > 0 else 0
        if pushes_add:
            events.append(("notify_resource_update",
                           {"type": "add", "data": [{"id": int(res), "count": pushes_add}]}))
        else:
            events.append(("notify_resource_update",
                           {"type": "del", "data": [{"id": int(res), "count": -diff}]}))
        changed = True
    if changed or not existed:
        _push_recover(events, ent)
    if (not existed) or diff != 0 or (new_cycle and target != before_cnt):
        st.audit("three_tiles_initial", category="event",
                 before={"resource": int(res), "count": before_cnt, "resource_count": cur_res},
                 after={"resource": int(res), "count": target, "resource_count": target},
                 detail={"activity_id": _int(act.get("id")), "resource": int(res),
                         "existed": bool(existed), "new_cycle": bool(new_cycle),
                         "initial": int(init_cnt), "granted_vs_resources": int(diff)})
    return bool(changed)


# ---------------------------------------------------------------------------
# gift groups (paid packs) + lock conditions
# ---------------------------------------------------------------------------

def _lock_cond_ok(cond, furnace: int) -> bool:
    arr = [_int(x) for x in (cond or [])]
    i = 0
    while i < len(arr):
        typ = arr[i]
        if typ == 1:  # Stove >= v
            if i + 1 >= len(arr):
                return False
            if furnace < arr[i + 1]:
                return False
            i += 2
        elif typ == 25:  # StoveLevelRange min..max
            if i + 2 >= len(arr):
                return False
            if not (arr[i + 1] <= furnace <= arr[i + 2]):
                return False
            i += 3
        elif typ == 70:  # NotInTheScene(scene) - always true here
            i += 2
        else:
            return False
    return True


def _gift_groups_for(act: dict, data: dict, now: int) -> list[int]:
    day = _server_day(data, now)
    furnace = _furnace_level(data)
    for g in (act.get("gifts") or []):
        c1 = [_int(x) for x in (g.get("condition_1") or [])]
        if len(c1) < 2 or not (c1[0] <= day <= c1[1]):
            continue
        if _lock_cond_ok(g.get("condition_2"), furnace):
            return [int(x) for x in (g.get("gift_group") or [])]
    return []


# ---------------------------------------------------------------------------
# state helpers / payloads
# ---------------------------------------------------------------------------

def _root(data: dict) -> dict | None:
    r = data.get(STATE_KEY)
    return r if isinstance(r, dict) else None


def _ensure_root(data: dict) -> dict:
    r = data.get(STATE_KEY)
    if not isinstance(r, dict):
        r = {"current": None, "history": [], "updated_ts": 0}
        data[STATE_KEY] = r
    if not isinstance(r.get("history"), list):
        r["history"] = []
    r.setdefault("current", None)
    return r


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("start_ts")) == _int(sch.get("start_ts")))


def _new_current(data: dict, sch: dict, now: int) -> dict:
    aid = _int(sch.get("id"))
    act = _act(aid) or {}
    first = _int(act.get("first_level"), 1)
    return {
        "id": aid, "variant": aid,
        "start_ts": _int(sch.get("start_ts")), "end_ts": _int(sch.get("end_ts")),
        "serial_no": _int(sch.get("serial_no")), "cycle_index": _int(sch.get("cycle_index")),
        "start_day": _int(sch.get("start_day")),
        "progress": 0, "passed": {}, "received_progress": {},
        "challenge_level": first,
        "task_progress": {}, "task_finishs": {},
        "level": None, "invalid_clicks": 0,
        "day_key": _utc_day(now), "gift_groups": _gift_groups_for(act, data, now),
        "created_ts": int(now), "updated_ts": int(now), "archived": False,
    }


def _normalize_level_locked(level: dict) -> bool:
    changed = False
    for k, v in (("level", 0), ("index", 0), ("clear_total", 0)):
        if k not in level:
            level[k] = v
            changed = True
        else:
            iv = _int(level.get(k))
            if level.get(k) != iv:
                level[k] = iv
                changed = True
    layers = level.get("layers")
    if not isinstance(layers, list):
        level["layers"] = []
        changed = True
    else:
        new_layers = []
        for layer in layers:
            d = {}
            if isinstance(layer, dict):
                for k, v in layer.items():
                    d[str(_int(k))] = _int(v)
            if not isinstance(layer, dict) or d != layer:
                changed = True
            new_layers.append(d)
        if changed:
            level["layers"] = new_layers
    for k in ("select_data", "back_data"):
        arr = level.get(k)
        if not isinstance(arr, list):
            level[k] = []
            changed = True
            continue
        new_arr = []
        for e in arr:
            if not isinstance(e, dict):
                changed = True
                continue
            d = {"key": _int(e.get("key")), "id": _int(e.get("id")),
                 "layer": _int(e.get("layer")), "index": _int(e.get("index"))}
            if d != e:
                changed = True
            new_arr.append(d)
        if changed:
            level[k] = new_arr
    uf = level.get("use_free")
    if not isinstance(uf, dict):
        level["use_free"] = {}
        changed = True
    else:
        d = {str(_int(k)): _int(v) for k, v in uf.items() if _int(v) > 0}
        if d != uf:
            level["use_free"] = d
            changed = True
    cl = level.get("cleared")
    if not isinstance(cl, dict):
        level["cleared"] = {}
        changed = True
    else:
        d = {str(_int(k)): _int(v) for k, v in cl.items() if _int(v) > 0}
        if d != cl:
            level["cleared"] = d
            changed = True
    return changed


def _normalize_cur(cur: dict) -> bool:
    changed = False
    for k, v in (("progress", 0), ("challenge_level", 0), ("invalid_clicks", 0)):
        if k not in cur or _int(cur.get(k)) != cur.get(k):
            cur[k] = _int(cur.get(k), v)
            changed = True
    for k in ("passed", "received_progress", "task_progress", "task_finishs"):
        if not isinstance(cur.get(k), dict):
            cur[k] = {}
            changed = True
    # string keys for maps loaded from JSON / older state
    for k, cast in (("passed", bool), ("received_progress", bool),
                    ("task_progress", int), ("task_finishs", bool)):
        m = cur.get(k) or {}
        d = {}
        for kk, vv in m.items():
            nk = str(_int(kk))
            nv = bool(vv) if cast is bool else _int(vv)
            d[nk] = nv
        if d != m:
            cur[k] = d
            changed = True
    if not cur.get("day_key"):
        cur["day_key"] = _utc_day(_int(cur.get("created_ts")) or _now())
        changed = True
    if not isinstance(cur.get("gift_groups"), list):
        cur["gift_groups"] = []
        changed = True
    cur["gift_groups"] = [_int(x) for x in cur.get("gift_groups") or []]
    cur["progress"] = max(0, min(MAX_PROGRESS, _int(cur.get("progress"))))
    if isinstance(cur.get("level"), dict):
        if _normalize_level_locked(cur["level"]):
            changed = True
    elif cur.get("level") is not None:
        cur["level"] = None
        changed = True
    if _int(cur.get("challenge_level"), 0) <= 0:
        act = _act(cur.get("id")) or {}
        cur["challenge_level"] = _int(act.get("first_level"), 1)
        changed = True
    return changed


def _task_payload(cur: dict, act: dict) -> dict:
    prog = cur.get("task_progress") or {}
    fin = cur.get("task_finishs") or {}
    quests, finishs = [], []
    for task in _tasks_for(act):
        tid = _int(task.get("id"))
        key = str(tid)
        if fin.get(key):
            finishs.append({"id": tid, "isgetaward": True})
        else:
            num = max(1, _int(task.get("num"), 1))
            p = min(max(0, _int(prog.get(key), 0)), num)
            if p > 0:
                quests.append({"id": tid, "progress": p})
    return {"quests": quests, "finishs": finishs}


def _kv_true(mapping: dict, key_cast=int) -> list[dict]:
    out = []
    for k, v in mapping.items():
        if v:
            out.append({"k": key_cast(k), "v": True})
    out.sort(key=lambda e: e["k"])
    return out


def _info_payload(cur: dict, act: dict, data: dict, now: int) -> dict:
    return {
        "id": _int(cur.get("id")),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "pass_level": _kv_true(cur.get("passed") or {}, int),
        "progress": _int(cur.get("progress")),
        "received_progress_reward": _kv_true(cur.get("received_progress") or {}, int),
        "task_info": _task_payload(cur, act),
        "gift_group_arr": _gift_groups_for(act, data, now),
        "challenge_level": _int(cur.get("challenge_level")),
    }


def _select_wire(arr) -> list[dict]:
    return [{"key": _int(e.get("key")), "id": _int(e.get("id")),
             "layer": _int(e.get("layer")), "index": _int(e.get("index"))}
            for e in (arr or []) if isinstance(e, dict)]


def _level_info(level: dict) -> dict:
    layers_out = []
    for li, layer in enumerate(level.get("layers") or [], 1):
        data = []
        for k, v in sorted(((str(k), v) for k, v in (layer or {}).items()),
                           key=lambda kv: _int(kv[0])):
            data.append({"key": _int(k), "id": _int(v)})
        layers_out.append({"layer": li, "data": data})
    uf = []
    for k, v in sorted((level.get("use_free") or {}).items(), key=lambda kv: _int(kv[0])):
        if _int(v) > 0:
            uf.append({"k": _int(k), "v": _int(v)})
    return {
        "level": _int(level.get("level")),
        "use_free_items": uf,
        "level_data": layers_out,
        "select_data": _select_wire(level.get("select_data")),
        "back_data": _select_wire(level.get("back_data")),
        "index": _int(level.get("index")),
    }


def _reward_card_kv(cleared: dict) -> list[dict]:
    out = []
    for k, v in (cleared or {}).items():
        if _int(v) > 0:
            out.append({"k": _int(k), "v": _int(v)})
    out.sort(key=lambda e: e["k"])
    return out


def _rewards_from_pairs(pairs) -> list[dict]:
    totals: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": iid, "count": totals[iid]} for iid in order]


def _summary(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")), "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")), "serial_no": _int(cur.get("serial_no")),
        "cycle_index": _int(cur.get("cycle_index")),
        "progress": _int(cur.get("progress")),
        "passed_count": len([k for k, v in (cur.get("passed") or {}).items() if v]),
        "challenge_level": _int(cur.get("challenge_level")),
        "tasks_claimed": sorted(_int(k) for k, v in (cur.get("task_finishs") or {}).items() if v),
        "progress_rewards_claimed": sorted(_int(k) for k, v in (cur.get("received_progress") or {}).items() if v),
        "archived_ts": _int(cur.get("updated_ts")),
    }


# ---------------------------------------------------------------------------
# mail helpers
# ---------------------------------------------------------------------------

def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts")), "first_type": _int(m.get("type"), 1),
        "second_type": _int(m.get("second_type"), 0),
        "attach_statue": 1 if m.get("rewards") else 0, "param": b"",
        "deadline": _int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0,
        "attach_deadline": 0, "mailid_new": "",
    }


def _append_mail_locked(data: dict, now: int, template_id: int, sub_type: int,
                        title: str, content: str, rewards: list[dict],
                        life: int = 0, extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(sub_type),
        "title": str(title), "content": str(content), "ts": int(now),
        "read": False, "collected": False,
        "rewards": [{"id": _int(r.get("id")), "count": _int(r.get("count"))}
                    for r in (rewards or []) if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)),
        "mail_template_id": int(template_id),
    }
    if extra:
        mail.update(copy.deepcopy(extra))
    mb["mails"].append(mail)
    return mail


# ---------------------------------------------------------------------------
# level generation / helpers
# ---------------------------------------------------------------------------

def _generate_level_locked(act: dict, lvlcfg: dict, level_id: int) -> dict:
    """Generate a solvable board (estimated shuffle).

    Positions come from the configured pile + countable positions.  The click
    order is higher layers first (within a layer shuffled); triple blocks of
    identical card ids are shuffled and assigned to consecutive click slots,
    so clicking in that order clears the stage with zero items."""
    piles = config().get("piles") or {}
    pile = piles.get(str(_int(lvlcfg.get("cards_pile")))) or []
    positions = [[(int(x), int(y)) for x, y in layer] for layer in pile]
    grid = _grid()
    cpos = grid.get("countable_pos") or []
    for ci, cnt in enumerate(lvlcfg.get("countable_cards") or [], 1):
        if ci - 1 >= len(cpos):
            raise ValueError("countable_pos missing")
        xy = (_int(cpos[ci - 1].get("x")), _int(cpos[ci - 1].get("y")))
        for layer in range(1, int(cnt) + 1):
            while len(positions) < layer:
                positions.append([])
            positions[layer - 1].append(xy)
    # click order: top layer to bottom layer, shuffled within each layer
    order: list[tuple[int, int]] = []
    for li in range(len(positions) - 1, -1, -1):
        layer = list(positions[li])
        _shuffle(_RNG, layer)
        for x, y in layer:
            order.append((li + 1, _key(x, y)))
    triples: list[int] = []
    for cid, cnt in lvlcfg.get("cards_group") or []:
        cid_i, cnt_i = _int(cid), _int(cnt)
        if cnt_i % 3:
            raise ValueError("cards_group count not divisible by 3")
        for _ in range(cnt_i // 3):
            triples.append(cid_i)
    if len(triples) * 3 != len(order):
        raise ValueError("board/card count mismatch")
    _shuffle(_RNG, triples)
    layers: list[dict[str, int]] = [{} for _ in range(len(positions))]
    for ti, cid in enumerate(triples):
        for j in range(3):
            layer, key = order[ti * 3 + j]
            layers[layer - 1][str(key)] = int(cid)
    return {"level": int(level_id), "layers": layers, "select_data": [],
            "back_data": [], "index": 0, "use_free": {}, "cleared": {},
            "clear_total": 0,
            # hidden server-side click order (not part of the wire payload);
            # useful for debugging / replay tests of the generated solvable board.
            "solution": [[int(layer), int(key)] for layer, key in order]}


def _task_add_progress(cur: dict, act: dict, task_type: int, delta: int,
                       pushes: list) -> list[int]:
    changed: list[int] = []
    for task in _tasks_for(act):
        if _int(task.get("task_type")) != int(task_type):
            continue
        tid = _int(task.get("id"))
        key = str(tid)
        if (cur.get("task_finishs") or {}).get(key):
            continue
        old = _int((cur.get("task_progress") or {}).get(key), 0)
        num = max(1, _int(task.get("num"), 1))
        new = min(num, old + int(delta))
        if new > old:
            cur.setdefault("task_progress", {})[key] = new
            changed.append(tid)
            pushes.append(("notify_three_tiles_quest_upadte",
                           {"id": _int(cur.get("id")),
                            "quest": {"id": tid, "progress": new}}))
    return changed


def _grant_locked(st, pairs: list, reason: str, pushes: list) -> tuple[list, list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return kv, res_add, bag_add


def _next_challenge_level(act: dict, cur: dict, lvl_id: int, lvlcfg: dict,
                          first: bool) -> int:
    final = _int(act.get("final_level"))
    nxt = _int(lvlcfg.get("next_level"), lvl_id)
    if lvl_id >= final:
        return final
    if lvl_id == final - 1 and first and not (cur.get("passed") or {}).get(str(final)):
        return final
    return nxt if nxt > 0 else lvl_id


def _invalid_click(st, cur: dict, now: int, err: int, reason: str) -> tuple[dict, bool]:
    cnt = _int(cur.get("invalid_clicks"), 0) + 1
    limit = max(1, _int(_grid().get("cheating_detection"), 5))
    if cnt >= limit:
        st.audit("three_tiles_cheat", category="event", result="error",
                 before={"invalid_clicks": cnt - 1}, after={"invalid_clicks": 0},
                 detail={"activity_id": _int(cur.get("id")), "reason": reason,
                         "threshold": limit})
        cur["invalid_clicks"] = 0
        return ok(code=E_CHEAT), True
    cur["invalid_clicks"] = cnt
    return ok(code=err), True


# ---------------------------------------------------------------------------
# expiry / archive
# ---------------------------------------------------------------------------

def _archive_locked(st, root: dict, cur: dict, now: int, reason: str,
                    pushes: list) -> dict:
    data = st.data
    act = _act(cur.get("id")) or {}
    aid = _int(cur.get("id"))
    detail: dict = {"activity_id": aid, "reason": str(reason)}
    # 1) in-progress level: ActOver settlement + entry cost refund
    lvl = cur.get("level")
    if isinstance(lvl, dict):
        lvl_id = _int(lvl.get("level"))
        lcfg = _level_cfg(aid, lvl_id) or {}
        cost = [_int(x) for x in (lcfg.get("challenge_cost") or [])]
        ret_items = []
        if len(cost) >= 2 and cost[0] > 0 and cost[1] > 0:
            ent, _ = _recover_ent(data, cost[0], now, create=True, initial=0)
            assert ent is not None
            old_cnt = _int(ent.get("count"), 0)
            ent["count"] = old_cnt + cost[1]
            data.setdefault("resources", {})[str(cost[0])] = _int(ent.get("count"))
            st.note_resource_reason(cost[0], "three_tiles_refund")
            pushes.append(("notify_resource_update",
                           {"type": "add", "data": [{"id": int(cost[0]), "count": int(cost[1])}]}))
            _push_recover(pushes, ent)
            ret_items.append({"id": int(cost[0]), "count": int(cost[1])})
        progress = _int(cur.get("progress"))
        payload = {
            "result": 3, "rank": 1 if progress > 0 else -1, "progress": progress,
            "clear_card_nums": _int(lvl.get("clear_total")),
            "reward_card": _reward_card_kv(lvl.get("cleared") or {}),
            "ret_item": ret_items, "id": aid, "is_first": False,
            "level": lvl_id, "next_challenge_level": _int(cur.get("challenge_level")),
        }
        st.audit("three_tiles_settle", category="event",
                 before={"level": lvl_id, "progress": progress},
                 after={"level": None, "progress": progress, "result": 3},
                 detail={"activity_id": aid, "result": 3, "reason": str(reason),
                         "level": lvl_id, "clear_card_nums": payload["clear_card_nums"],
                         "ret_item": ret_items})
        pushes.append(("notify_three_tiles_level_settlement", payload))
        cur["level"] = None
        detail["act_over_settlement"] = True
        detail["refund"] = ret_items
    # 2) unclaimed milestone rewards + completed-unclaimed task rewards
    pairs: list[list[int]] = []
    claimed_thr: list[int] = []
    for row in sorted(act.get("progress_rewards") or [], key=lambda r: _int(r.get("progress"))):
        thr = _int(row.get("progress"))
        if thr <= _int(cur.get("progress")) and not (cur.get("received_progress") or {}).get(str(thr)):
            for p in row.get("reward") or []:
                pairs.append([_int(p[0]), _int(p[1])])
            cur.setdefault("received_progress", {})[str(thr)] = True
            claimed_thr.append(thr)
    mailed_tasks: list[int] = []
    for task in _tasks_for(act):
        tid = _int(task.get("id"))
        key = str(tid)
        if (cur.get("task_finishs") or {}).get(key):
            continue
        num = max(1, _int(task.get("num"), 1))
        if _int((cur.get("task_progress") or {}).get(key), 0) >= num:
            for p in task.get("reward") or []:
                pairs.append([_int(p[0]), _int(p[1])])
            cur.setdefault("task_finishs", {})[key] = True
            mailed_tasks.append(tid)
    milestone_mail_id = 0
    milestone_rewards: list[dict] = []
    if pairs:
        rewards = _rewards_from_pairs(pairs)
        mail_cfg = (act.get("mail") or {}).get("milestone") or {}
        template = _int((act.get("mail") or {}).get("milestone_mail"),
                        _int((act.get("config") or {}).get("reward_mail")))
        m = _append_mail_locked(
            data, now, template, _int(mail_cfg.get("sub_type"), 166),
            str(act.get("name_en") or ""), str((act.get("texts") or {}).get("unclaimed") or ""),
            rewards, _int(mail_cfg.get("life"), 604800),
            {"three_tiles_kind": "milestone", "activity_id": aid,
             "thresholds": claimed_thr, "tasks": mailed_tasks})
        milestone_mail_id = _int(m.get("id"))
        milestone_rewards = rewards
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
        st.audit("three_tiles_reward_mail", category="event", before={},
                 after={"mail_id": milestone_mail_id, "rewards": rewards,
                        "thresholds": claimed_thr, "tasks": mailed_tasks},
                 detail={"activity_id": aid, "template_id": template,
                         "tasks": mailed_tasks, "thresholds": claimed_thr})
    # 3) rank reward (single real local account: rank 1 when progress >= 1)
    rank_mail_id = 0
    rank_rewards: list[dict] = []
    rank = 1 if _int(cur.get("progress")) > 0 else -1
    if rank == 1:
        grp = str(_int((act.get("config") or {}).get("rank_reward_group"), 1))
        row = None
        for r in ((config().get("rank_rewards") or {}).get(grp) or []):
            rr = [_int(x) for x in (r.get("rank") or [])]
            if len(rr) == 1 and rr[0] == 1:
                row = r
                break
            if len(rr) >= 2 and rr[0] <= 1 <= rr[1]:
                row = r
                break
        if row:
            rank_pairs = [[_int(p[0]), _int(p[1])] for p in (row.get("reward") or [])]
            rank_rewards = _rewards_from_pairs(rank_pairs)
            mail_cfg = (act.get("mail") or {}).get("rank") or {}
            template = _int((act.get("mail") or {}).get("rank_mail"),
                            _int((act.get("config") or {}).get("rank_reward_mail")))
            m = _append_mail_locked(
                data, now, template, _int(mail_cfg.get("sub_type"), 167),
                str(act.get("name_en") or ""), str((act.get("texts") or {}).get("unclaimed") or ""),
                rank_rewards, _int(mail_cfg.get("life"), 604800),
                {"three_tiles_kind": "rank", "activity_id": aid, "rank": 1,
                 "progress": _int(cur.get("progress"))})
            rank_mail_id = _int(m.get("id"))
            pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
            st.audit("three_tiles_rank_mail", category="event", before={},
                     after={"mail_id": rank_mail_id, "rank": 1,
                            "rewards": rank_rewards},
                     detail={"activity_id": aid, "template_id": template,
                             "rank_group": grp, "progress": _int(cur.get("progress"))})
    # 4) archive
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    summary = _summary(cur)
    summary.update({"reason": str(reason),
                    "milestone_mail_id": milestone_mail_id,
                    "milestone_rewards": milestone_rewards,
                    "mailed_tasks": mailed_tasks, "mailed_thresholds": claimed_thr,
                    "rank": rank, "rank_mail_id": rank_mail_id,
                    "rank_rewards": rank_rewards})
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-8]
    detail.update({"progress": _int(cur.get("progress")), "rank": rank,
                   "milestone_mail_id": milestone_mail_id,
                   "milestone_rewards": milestone_rewards,
                   "mailed_tasks": mailed_tasks, "mailed_thresholds": claimed_thr,
                   "rank_mail_id": rank_mail_id, "rank_rewards": rank_rewards})
    st.audit("three_tiles_expire", category="event",
             before={"archived": False, "id": aid, "progress": _int(cur.get("progress"))},
             after={"archived": True, "id": aid, "rank": rank},
             detail=detail)
    return summary


# ---------------------------------------------------------------------------
# tick / ensure / read-only init
# ---------------------------------------------------------------------------

def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[tuple[str, dict]]]:
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    act = _act(sch.get("id")) or {}
    events: list[tuple[str, dict]] = []
    if not _matches(cur, sch):
        if isinstance(cur, dict) and not cur.get("archived"):
            _archive_locked(st, root, cur, now, "new_cycle", events)
        new_cur = _new_current(data, sch, now)
        root["current"] = new_cur
        root["updated_ts"] = int(now)
        st.audit("three_tiles_activity_start", category="event",
                 after={"activity_id": _int(new_cur["id"]),
                        "start_ts": _int(new_cur["start_ts"]),
                        "end_ts": _int(new_cur["end_ts"]),
                        "serial_no": _int(new_cur["serial_no"]),
                        "progress": 0, "challenge_level": _int(new_cur["challenge_level"]),
                        "gift_groups": list(new_cur.get("gift_groups") or [])},
                 detail={"activity_id": _int(new_cur["id"]),
                         "start_day": _int(new_cur["start_day"]),
                         "cycle_index": _int(new_cur["cycle_index"]),
                         "end_ts": _int(new_cur["end_ts"])})
        _ensure_activity_recover_locked(st, act, now, events, new_cycle=True)
        events.append(("notify_three_tiles_info",
                       {"info": _info_payload(new_cur, act, data, now),
                        "is_start_level": False}))
        return new_cur, True, events
    changed = _normalize_cur(cur)
    if _ensure_activity_recover_locked(st, act, now, events, new_cycle=False):
        changed = True
    today = _utc_day(now)
    if cur.get("day_key") != today:
        old_day = str(cur.get("day_key") or "")
        old_groups = [_int(x) for x in (cur.get("gift_groups") or [])]
        new_groups = _gift_groups_for(act, data, now)
        cur["day_key"] = today
        cur["gift_groups"] = new_groups
        changed = True
        if new_groups != old_groups:
            st.audit("three_tiles_day", category="event",
                     before={"day_key": old_day, "gift_groups": old_groups},
                     after={"day_key": today, "gift_groups": new_groups},
                     detail={"activity_id": _int(cur.get("id")),
                             "server_day": _server_day(data, now)})
            events.append(("notify_three_tiles_info",
                           {"info": _info_payload(cur, act, data, now),
                            "is_start_level": bool(isinstance(cur.get("level"), dict))}))
    if changed:
        cur["updated_ts"] = int(now)
        root["updated_ts"] = int(now)
    return cur, changed, events


def _readonly_view(data: dict, sch: dict, now: int) -> dict:
    root = _root(data)
    cur = root.get("current") if root else None
    if not _matches(cur, sch):
        return _new_current(data, sch, now)
    view = copy.deepcopy(cur)
    _normalize_cur(view)
    return view


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_three_tiles_info while the estimated window is active."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    if not _natural(data):
        return []
    sch = schedule(data, now)
    if not sch.get("active"):
        return []
    act = _act(sch.get("id"))
    if not act:
        return []
    view = _readonly_view(data, sch, now)
    return [("notify_three_tiles_info",
             {"info": _info_payload(view, act, data, now),
              "is_start_level": bool(isinstance(view.get("level"), dict))})]


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[three_tiles push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    saved = False
    with st.lock:
        adv = _advance_recovers_locked(st, now, pushes)
        changed = changed or adv
        sch = schedule(data, now)
        root = _root(data)
        cur = root.get("current") if root else None
        if sch.get("active"):
            cur, ch, events = _ensure_locked(st, sch, now)
            changed = changed or ch
            proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
            is_login = proto_now in ("req_loaddata", "loginauth")
            for name, payload in events:
                if is_login and name == "notify_three_tiles_info":
                    continue
                pushes.append((name, payload))
            if ch or adv:
                cur["updated_ts"] = int(now)
                _ensure_root(data)["updated_ts"] = int(now)
                st.save()
                saved = True
        else:
            if isinstance(cur, dict) and not cur.get("archived"):
                end_ts = _int(cur.get("end_ts"))
                if end_ts > 0 and int(now) >= end_ts:
                    _archive_locked(st, root, cur, now, "ended", pushes)
                    root["current"] = None
                    root["updated_ts"] = int(now)
                    changed = True
                    st.save()
                    saved = True
        if not saved and changed:
            st.save()
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# handler functions: fn(st, cur, now, req, pushes) -> (resp, mutated)
# ---------------------------------------------------------------------------

def _start_level_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    lvl_req = _int(req.get("level"))
    if isinstance(cur.get("level"), dict):
        return ok(code=E_IN_PROGRESS), False
    lcfg = _level_cfg(aid, lvl_req)
    if not lcfg:
        return ok(code=E_LEVEL_CFG), False
    challenge = _int(cur.get("challenge_level"))
    if lvl_req != challenge:
        prev = [_int(x) for x in (lcfg.get("previous_level") or [])]
        if any(str(p) not in (cur.get("passed") or {}) for p in prev):
            return ok(code=E_PREV_NOT_PASS), False
        return ok(code=E_START), False
    prev = [_int(x) for x in (lcfg.get("previous_level") or [])]
    if any(str(p) not in (cur.get("passed") or {}) for p in prev):
        return ok(code=E_PREV_NOT_PASS), False
    cost = [_int(x) for x in (lcfg.get("challenge_cost") or [0, 0])]
    res_id, cost_n = (cost[0], cost[1]) if len(cost) >= 2 else (0, 0)
    if res_id <= 0 or cost_n <= 0:
        return ok(code=E_START), False
    ent, _ = _recover_ent(st.data, res_id, now, create=False)
    if not isinstance(ent, dict) or _int(ent.get("count")) < cost_n:
        return ok(code=E_START), False
    try:
        lvl_state = _generate_level_locked(act, lcfg, lvl_req)
    except Exception as e:  # noqa: BLE001
        st.audit("three_tiles_generate_fail", category="event", result="error",
                 detail={"activity_id": aid, "level": lvl_req, "error": repr(e)})
        return ok(code=E_GEN_FAIL), False
    before = {"level_in_progress": False, "progress": _int(cur.get("progress")),
              "challenge_level": challenge, "recover": _int(ent.get("count")),
              "resource": _int((st.data.get("resources") or {}).get(str(res_id)), 0)}
    _spend_recover_locked(st, ent, res_id, cost_n, now, pushes, "three_tiles_start_level")
    cur["level"] = lvl_state
    cur["invalid_clicks"] = 0
    _task_add_progress(cur, act, 172, 1, pushes)
    tiles = sum(len(layer) for layer in lvl_state["layers"])
    st.audit("three_tiles_start", category="event", before=before,
             after={"level_in_progress": True, "level": lvl_req,
                    "progress": _int(cur.get("progress")),
                    "challenge_level": challenge,
                    "recover": _int(ent.get("count")),
                    "resource": _int((st.data.get("resources") or {}).get(str(res_id)), 0)},
             detail={"activity_id": aid, "level": lvl_req, "tiles": tiles,
                     "layers": len(lvl_state["layers"]),
                     "cost_resource": res_id, "cost_count": cost_n,
                     "cards_pile": _int(lcfg.get("cards_pile")),
                     "task_progress": dict(cur.get("task_progress") or {})})
    return ok(code=0, level_info=_level_info(cur["level"])), True


def _get_level_info_fn(st, cur, now, req, pushes):
    lvl = cur.get("level")
    if not isinstance(lvl, dict):
        return ok(code=E_NOT_START), False
    return ok(code=0, level_info=_level_info(lvl)), False


def _over_level_fn(st, cur, now, req, pushes):
    lvl = cur.get("level")
    if not isinstance(lvl, dict):
        return ok(code=E_NOT_START), False
    aid = _int(cur.get("id"))
    lvl_id = _int(lvl.get("level"))
    progress = _int(cur.get("progress"))
    rank = 1 if progress > 0 else -1
    payload = {
        "result": 2, "rank": rank, "progress": progress,
        "clear_card_nums": _int(lvl.get("clear_total")),
        "reward_card": _reward_card_kv(lvl.get("cleared") or {}),
        "ret_item": [], "id": aid, "is_first": False,
        "level": lvl_id, "next_challenge_level": _int(cur.get("challenge_level")),
    }
    cur["level"] = None
    cur["invalid_clicks"] = 0
    st.audit("three_tiles_settle", category="event",
             before={"level": lvl_id, "progress": progress, "in_progress": True},
             after={"level": None, "progress": progress, "in_progress": False},
             detail={"activity_id": aid, "result": 2, "level": lvl_id,
                     "clear_card_nums": payload["clear_card_nums"],
                     "reward_card": payload["reward_card"]})
    pushes.append(("notify_three_tiles_level_settlement", payload))
    return ok(code=0), True


def _settle_success_locked(st, cur, now, pushes):
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    lvl = cur["level"]
    lvl_id = _int(lvl.get("level"))
    lcfg = _level_cfg(aid, lvl_id) or {}
    first = not bool((cur.get("passed") or {}).get(str(lvl_id)))
    before = {"level": lvl_id, "first": first, "progress": _int(cur.get("progress")),
              "challenge_level": _int(cur.get("challenge_level")),
              "clear_card_nums": _int(lvl.get("clear_total"))}
    reward_pairs = [[_int(p[0]), _int(p[1])] for p in (lcfg.get("reward") or [])]
    kv, res_add, bag_add = _grant_locked(st, reward_pairs, "three_tiles_level_reward", pushes)
    cur.setdefault("passed", {})[str(lvl_id)] = True
    max_prog = _int((act.get("config") or {}).get("max_stage", [MAX_PROGRESS])[0], MAX_PROGRESS)
    new_prog = min(max_prog, _int(cur.get("progress")) + 1)
    cur["progress"] = new_prog
    nxt = _next_challenge_level(act, cur, lvl_id, lcfg, first)
    cur["challenge_level"] = int(nxt)
    rank = 1 if new_prog > 0 else -1
    payload = {
        "result": 1, "rank": rank, "progress": new_prog,
        "clear_card_nums": _int(lvl.get("clear_total")),
        "reward_card": _reward_card_kv(lvl.get("cleared") or {}),
        "ret_item": [], "id": aid, "is_first": bool(first),
        "level": lvl_id, "next_challenge_level": int(nxt),
    }
    cur["level"] = None
    cur["invalid_clicks"] = 0
    st.audit("three_tiles_settle", category="event", before=before,
             after={"level": None, "progress": new_prog, "challenge_level": int(nxt),
                    "passed_count": len([k for k, v in (cur.get("passed") or {}).items() if v])},
             detail={"activity_id": aid, "result": 1, "level": lvl_id,
                     "first": bool(first), "progress": new_prog,
                     "next_challenge_level": int(nxt),
                     "clear_card_nums": payload["clear_card_nums"],
                     "reward_card": payload["reward_card"],
                     "rewards": kv, "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "three_tiles_level_reward"})
    pushes.append(("notify_three_tiles_level_settlement", payload))
    return ok(code=0), True


def _click_gray_fn(st, cur, now, req, pushes):
    lvl = cur.get("level")
    if not isinstance(lvl, dict):
        return ok(code=E_NOT_START), False
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    layer = _int(req.get("layer"))
    key = _int(req.get("key"))
    layers = lvl.get("layers") or []
    if not (1 <= layer <= len(layers)):
        return _invalid_click(st, cur, now, E_KEY, "layer_out_of_range")
    kstr = str(key)
    tile_id = (layers[layer - 1] or {}).get(kstr)
    if tile_id is None:
        return _invalid_click(st, cur, now, E_KEY, "key_not_found")
    select = lvl.get("select_data") or []
    if len(select) >= MAX_SELECT:
        return ok(code=E_SELECT_MAX), False
    # blocked by any higher-layer tile within dx,dy in [-1,1]
    x, y = _decode_key(key)
    for li in range(layer, len(layers)):
        for ok_str in (layers[li] or {}).keys():
            ox, oy = _decode_key(_int(ok_str))
            if abs(ox - x) <= 1 and abs(oy - y) <= 1:
                return _invalid_click(st, cur, now, E_CLICK_GRAY, "covered_by_higher_layer")
    # move tile to select_data (grouped after last same id), append back_data
    del layers[layer - 1][kstr]
    lvl["index"] = _int(lvl.get("index")) + 1
    entry = {"key": int(key), "id": _int(tile_id), "layer": int(layer),
             "index": int(lvl["index"])}
    pos = len(select)
    for i in range(len(select) - 1, -1, -1):
        if _int(select[i].get("id")) == _int(tile_id):
            pos = i + 1
            break
    select.insert(pos, entry)
    lvl["select_data"] = select
    lvl.setdefault("back_data", []).append(dict(entry))
    cur["invalid_clicks"] = 0
    triple_id = None
    for i in range(len(select) - 1, -1, -1):
        cid = _int(select[i].get("id"))
        idxs = [j for j, e in enumerate(select) if _int(e.get("id")) == cid]
        if len(idxs) == 3:
            for j in reversed(idxs):
                select.pop(j)
            triple_id = cid
            break
    if triple_id is not None:
        lvl["back_data"] = []
        lvl["clear_total"] = _int(lvl.get("clear_total")) + 3
        cleared = lvl.setdefault("cleared", {})
        cleared[str(triple_id)] = _int(cleared.get(str(triple_id))) + 1
        _task_add_progress(cur, act, 171, 3, pushes)
        st.audit("three_tiles_eliminate", category="event",
                 before={"layer": layer, "key": key, "clear_total": lvl["clear_total"] - 3,
                         "select_size": len(select) + 3},
                 after={"layer": layer, "key": key, "clear_total": lvl["clear_total"],
                        "select_size": len(select), "select_left": len(select)},
                 detail={"activity_id": aid, "level": _int(lvl.get("level")),
                         "card_id": int(triple_id), "triples": _int(cleared.get(str(triple_id))),
                         "eliminated": 3})
    if not any(bool(layer_map) for layer_map in layers) and not select:
        return _settle_success_locked(st, cur, now, pushes)
    return ok(code=0), True


def _use_item_fn(st, cur, now, req, pushes):
    lvl = cur.get("level")
    if not isinstance(lvl, dict):
        return ok(code=E_NOT_START), False
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    item_id = _int(req.get("item_id"))
    if item_id not in VALID_ITEMS:
        return ok(code=E_ITEM), False
    lcfg = _level_cfg(aid, _int(lvl.get("level"))) or {}
    free_cfg = {_int(p[0]): _int(p[1]) for p in (lcfg.get("free_items") or []) if len(p) >= 2}
    uf = lvl.setdefault("use_free", {})
    used = _int(uf.get(str(item_id)), 0)
    free_left = max(0, free_cfg.get(item_id, 0) - used)
    is_free = free_left > 0
    layers = lvl.get("layers") or []
    select = lvl.get("select_data") or []
    back_data = lvl.get("back_data") or []
    # validate the action before consuming anything
    if item_id == ITEM_MOVE:
        if not select:
            return ok(code=E_REMOVE_FAIL), False
        back_max = max(1, _int(_grid().get("back_max_cards_num"), 4))
        if len(layers) >= back_max:
            bkeys = {_key(_int(p.get("x")), _int(p.get("y"))) for p in (_grid().get("back_pos") or [])}
            if any(str(k) in (layers[back_max - 1] or {}) for k in bkeys):
                return ok(code=E_BACK_MAX), False
    elif item_id == ITEM_BACK:
        if not back_data:
            return ok(code=E_RECALL_FAIL), False
    elif item_id == ITEM_REFRESH:
        if not any(bool(m) for m in layers):
            return ok(code=E_REFRESH_FAIL), False
    if not is_free and st.item_count(item_id) <= 0:
        return ok(code=E_ITEM), False
    before = {"level": _int(lvl.get("level")), "item_id": item_id,
              "use_free": dict(uf), "select_size": len(select),
              "back_size": len(back_data), "layers": len(layers),
              "free_left": free_left, "backpack": st.item_count(item_id)}
    paid = 0
    if not is_free:
        st.add_item(item_id, -1)
        paid = 1
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": item_id, "count": 1}]}))
    uf[str(item_id)] = used + 1
    action = ""
    if item_id == ITEM_MOVE:
        action = "remove"
        removed = select[:3]
        del select[:3]
        lvl["select_data"] = select
        lvl["back_data"] = []
        back_pos = _grid().get("back_pos") or []
        for idx, e in enumerate(removed):
            bp = back_pos[idx] if idx < len(back_pos) else back_pos[-1]
            nk = str(_key(_int(bp.get("x")), _int(bp.get("y"))))
            target = None
            for li in range(len(layers)):
                if nk not in (layers[li] or {}):
                    target = li
                    break
            if target is None:
                layers.append({})
                target = len(layers) - 1
            layers[target][nk] = _int(e.get("id"))
    elif item_id == ITEM_BACK:
        action = "withdraw"
        bd = back_data.pop()
        lvl["back_data"] = back_data
        for i, e in enumerate(select):
            if _int(e.get("key")) == _int(bd.get("key")) and _int(e.get("index")) == _int(bd.get("index")):
                select.pop(i)
                break
        lvl["select_data"] = select
        bi = _int(bd.get("layer")) - 1
        while bi < 0:
            bi += 1
        while len(layers) <= bi:
            layers.append({})
        layers[bi][str(_int(bd.get("key")))] = _int(bd.get("id"))
    elif item_id == ITEM_REFRESH:
        action = "reconstruct"
        slots = []
        ids = []
        for li, layer_map in enumerate(layers):
            for k, v in sorted((layer_map or {}).items(), key=lambda kv: _int(kv[0])):
                slots.append((li, k))
                ids.append(_int(v))
        _shuffle(_RNG, ids)
        for (li, k), cid in zip(slots, ids):
            layers[li][k] = int(cid)
        lvl["back_data"] = []
    _task_add_progress(cur, act, 173, 1, pushes)
    after = {"level": _int(lvl.get("level")), "item_id": item_id,
             "use_free": dict(uf), "select_size": len(lvl.get("select_data") or []),
             "back_size": len(lvl.get("back_data") or []), "layers": len(layers),
             "backpack": st.item_count(item_id)}
    st.audit("three_tiles_use_item", category="event", before=before, after=after,
             detail={"activity_id": aid, "level": _int(lvl.get("level")),
                     "item_id": item_id, "action": action, "free": bool(is_free),
                     "paid": int(paid), "used_free_count": _int(uf.get(str(item_id))),
                     "task_progress": dict(cur.get("task_progress") or {})})
    if item_id == ITEM_REFRESH:
        pushes.append(("notify_three_tiles_level_info",
                       {"id": aid, "level_info": _level_info(lvl)}))
    return ok(code=0), True


def _progress_reward_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    prog_req = _int(req.get("progress"))
    row = None
    for r in act.get("progress_rewards") or []:
        if _int(r.get("progress")) == prog_req:
            row = r
            break
    if not row:
        return ok(code=E_PROGRESS_CFG), False
    received = cur.setdefault("received_progress", {})
    key = str(prog_req)
    if received.get(key):
        return ok(code=E_PROGRESS_CLAIMED), False
    if _int(cur.get("progress")) < prog_req:
        return ok(code=E_PROGRESS), False
    pairs = [[_int(p[0]), _int(p[1])] for p in (row.get("reward") or [])]
    kv, res_add, bag_add = _grant_locked(st, pairs, "three_tiles_progress_reward", pushes)
    received[key] = True
    st.audit("three_tiles_progress_reward", category="event",
             before={"progress": _int(cur.get("progress")), "threshold": prog_req,
                     "received": False},
             after={"progress": _int(cur.get("progress")), "threshold": prog_req,
                    "received": True,
                    "received_progress": sorted(_int(k) for k, v in received.items() if v)},
             detail={"activity_id": aid, "progress": prog_req,
                     "special_reward": _int(row.get("special_reward")),
                     "reward_pairs": pairs, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "three_tiles_progress_reward"})
    return ok(code=0), True


def _quest_reward_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"))
    act = _act(aid) or {}
    tid = _int(req.get("quest_id"))
    task = _task(tid)
    if not task or str(tid) not in (act.get("tasks") or []):
        return ok(code=E_COND), False
    key = str(tid)
    fin = cur.setdefault("task_finishs", {})
    if fin.get(key):
        return ok(code=E_COND), False
    num = max(1, _int(task.get("num"), 1))
    prog = _int((cur.get("task_progress") or {}).get(key), 0)
    if prog < num:
        return ok(code=E_COND), False
    pairs = [[_int(p[0]), _int(p[1])] for p in (task.get("reward") or [])]
    before = {"task_id": tid, "progress": prog, "num": num, "claimed": False}
    kv, res_add, bag_add = _grant_locked(st, pairs, "three_tiles_task_reward", pushes)
    fin[key] = True
    st.audit("three_tiles_task_reward", category="event", before=before,
             after={"task_id": tid, "progress": prog, "num": num, "claimed": True},
             detail={"activity_id": aid, "task_id": tid,
                     "task_type": _int(task.get("task_type")), "num": num,
                     "reward_pairs": pairs, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "three_tiles_task_reward"})
    return ok(code=0), True


def _rank_info_fn(st, cur, now, req, pushes):
    # Global schema `rank_data { key 0: integer, value 1: *integer(0) }`:
    # list_data is the ranked array (array index = rank), entry.key = uid,
    # entry.value = [score(progress), timestamp]; the client's RankView uses
    # pairs(list_data) index as rank, entry.key as uid and entry.value[1] as
    # score.  self_rank / self_rank_data mirror the local player's entry.
    progress = _int(cur.get("progress"))
    uid = _int(st.data.get("uid"))
    ts = _int(cur.get("updated_ts") or now)
    if progress > 0:
        rd = {"key": uid, "value": [progress, ts]}
        return ok(code=0, list_data=[dict(rd)], self_rank=1,
                  self_rank_data=dict(rd)), False
    return ok(code=0, list_data=[], self_rank=-1,
              self_rank_data={"key": uid, "value": [0, 0]}), False


# ---------------------------------------------------------------------------
# request runner / legacy delegation
# ---------------------------------------------------------------------------

def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        adv = _advance_recovers_locked(st, now, pushes)
        saved = False
        aid = _int(req.get("id"))
        act = _act(aid)
        if not act:
            resp = ok(code=E_CONF)
        else:
            sch = schedule(data, now)
            if not sch.get("active") or _int(sch.get("id")) != aid:
                resp = ok(code=E_CONF)
            else:
                cur, ch, events = _ensure_locked(st, sch, now)
                pushes.extend(events)
                resp, mutated = fn(st, cur, now, req, pushes)
                if mutated or ch or adv:
                    cur["updated_ts"] = int(now)
                    _ensure_root(data)["updated_ts"] = int(now)
                    st.save()
                    saved = True
        if not saved and adv:
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _handler_for(name: str, fn):
    def _h(srv, conn, req):
        if _natural(srv.state.data):
            return _run(srv, conn, name, req, fn)
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev else ok(code=E_CONF)
    _h.__name__ = "h_" + name[len("req_three_tiles_"):]
    return _h


h_get_quest_reward = features.handler("req_three_tiles_get_quest_reward")(
    _handler_for("req_three_tiles_get_quest_reward", _quest_reward_fn))
h_get_progress_reward = features.handler("req_three_tiles_get_progress_reward")(
    _handler_for("req_three_tiles_get_progress_reward", _progress_reward_fn))
h_get_rank_info = features.handler("req_three_tiles_get_rank_info")(
    _handler_for("req_three_tiles_get_rank_info", _rank_info_fn))
h_start_level = features.handler("req_three_tiles_start_level")(
    _handler_for("req_three_tiles_start_level", _start_level_fn))
h_over_level = features.handler("req_three_tiles_over_level")(
    _handler_for("req_three_tiles_over_level", _over_level_fn))
h_level_use_item = features.handler("req_three_tiles_level_use_item")(
    _handler_for("req_three_tiles_level_use_item", _use_item_fn))
h_level_click_gray = features.handler("req_three_tiles_level_click_gray")(
    _handler_for("req_three_tiles_level_click_gray", _click_gray_fn))
h_get_level_info = features.handler("req_three_tiles_get_level_info")(
    _handler_for("req_three_tiles_get_level_info", _get_level_info_fn))
