"""Festival Turntable (activity_type 2951, activity ids 2951001..2951008).

Config: tools/festival_turntable_config.json
(tools/gen_festival_turntable_config.py) from the real client configs:
  * 8 themed variants sharing one rule set: 2951001 FestivalTurntable,
    2951002 Anniversary, 2951003 SportsMeet, 2951004 WhiteBear,
    2951005 Halloween, 2951006 WorldCup2026, 2951007 Thanksgiving,
    2951008 MusicFestival.  Prefab duration [432000, 86400] = 5-day
    draw/task/gift stage + 1-day shop stage.
  * festival_turntable_config: Wish Voucher (620212) draw currency, Dream
    Mark (620213) shop/lucky currency, lucky_roll_cost 100, roll_num
    [1,10,20,50], 13 task ids, daily free gift gift_free.
  * festival_turntable_group: 72 warzone-day rows mapping activity + server
    day range to reward_group, shop_group, progress_reward_group.
  * festival_turntable_reward: 84 rows (7 groups x 12 slots, rate sum 10000;
    slots 1/4/7/10 are the lucky pool, total weight 200).
  * festival_turntable_progress: 21 rows (3 groups x 7 tiers:
    10/30/70/200/400/600/1000).
  * festival_turntable_shop: 150 rows (explicit indices 133..282, 15 groups;
    limit_type 0 event total, 1 UTC daily; price in Dream Marks).
  * basic_task_config tasks 1319381..1319411 (category 31): 105 login days
    x3, 141 Arena Challenge x3, 160 Polar Terror hunt x3, 134 Intel
    Mission x4.

Protocols:
  * req_festival_turntable_normal_roll 20641 {id, count} ->
    {code, slot_list[], reward[{id, reward[{id,count}]}]}
  * req_festival_turntable_lucky_roll 20642 {id} ->
    {code, slot, reward[{id,count}]}
  * req_festival_turntable_process_reward 20643 {id} ->
    {code, reward[{id,count}]}
  * req_festival_turntable_task_reward 20644 {id, task_id} -> {code}
  * req_festival_turntable_shop_buy 20645 {id, index, num} -> {code}
  * req_festival_turntable_free_gift 20646 {id} ->
    {code, last_free_gift_ts}
  * notify_festival_turntable_info 20647 {info}
  * notify_festival_turntable_task_update 20648 {id, quest{id, progress}}
  * Errors 16921..16940 (see config errors).

Schedule (ESTIMATED): 28-day cycle anchored to natural account opening UTC
midnight, offset 22 days, active 6 days (server days 23..28: 5-day stage 1 +
1-day stage 2), variant = cycle_index % 8 (224-day supercycle).  The group
row is locked at event start from the server day.  Fresh day-1 accounts stay
on the day-1 baseline (no event push).

State data["festival_turntable"]:
  {current{id, variant, start_ts, end_ts, stage2_ts, stage_start_list,
   serial_no, cycle_index, start_day, group_index, reward_group, shop_group,
   progress_group, cur_stage, day_key, shop_refresh_ts, login_day_key,
   login_days, lucky_value, process_value, process_rewarded,
   last_free_gift_ts, shop_limit{idx:count}, task_acc{task_id:raw},
   task_progress{task_id:progress}, task_finishs{task_id:true},
   pending_updates{task_id:progress}, rolls[], claims[], created_ts,
   updated_ts, archived}, history[], updated_ts}

Rewards are granted through experts._grant_pairs with ledger reasons
festival_turntable_roll / festival_turntable_lucky_roll /
festival_turntable_process_reward / festival_turntable_task_reward /
festival_turntable_free_gift / festival_turntable_shop_buy and reflected in
notify_backpack_update (del cost / add rewards) and notify_resource_update.
init_pushes is read-only; tick creates/rolls/archives the event and pushes
info on start/stage/day/login plus queued task updates.  Legacy non-natural
accounts and non-festival ids delegate to the previously captured handlers.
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

STATE_KEY = "festival_turntable"
ACTIVITY_TYPE = 2951
REQ_NAMES = (
    "req_festival_turntable_normal_roll",
    "req_festival_turntable_lucky_roll",
    "req_festival_turntable_process_reward",
    "req_festival_turntable_task_reward",
    "req_festival_turntable_shop_buy",
    "req_festival_turntable_free_gift",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_RNG = random.Random()

E_STAGE = 16921
E_COUNT = 16922
E_ACTIVITY = 16923
E_ITEM_COST = 16924
E_REWARD_GROUP = 16925
E_REWARD = 16926
E_LUCKY_COST = 16927
E_LUCKY_NOT_ENOUGH = 16928
E_NOT_PROCESS_GROUP = 16929
E_PROCESS_REWARD = 16930
E_FREE_TODAY = 16931
E_NOT_FREE_GIFT = 16932
E_FREE_FAIL = 16933
E_SHOP_NOT_EXIST = 16934
E_SHOP_GROUP = 16935
E_SHOP_LIMIT = 16936
E_SHOP_CURRENCY = 16937
E_SHOP_COST = 16938
E_SHOP_NUM = 16939
E_PROCESS_GROUP = 16940

HOOK_TYPES = {
    "arena_fight": 141,
    "defeat_polar_terror": 160,
    "intel_mission": 134,
}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "festival_turntable_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[festival_turntable] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "activities": {},
                    "group_rows": [], "ranges_by_activity": {}, "rewards": {},
                    "progress": {}, "shop": {}, "tasks": {}, "errors": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _utc_day(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def _day_start(now: int) -> int:
    return int(now) - (int(now) % 86400)


def _anchor(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def _sched_cfg() -> dict:
    return config().get("schedule") or {}


def _sys() -> dict:
    return config().get("system") or {}


def _activity(aid: int) -> dict | None:
    a = (config().get("activities") or {}).get(str(int(aid)))
    return a if isinstance(a, dict) else None


def _tasks(aid: int) -> list[dict]:
    act = _activity(aid) or {}
    out = []
    for tid in act.get("task_ids") or []:
        task = (config().get("tasks") or {}).get(str(_int(tid)))
        if isinstance(task, dict):
            out.append(task)
    return out


def _task(aid: int, tid: int) -> dict | None:
    for t in _tasks(aid):
        if _int(t.get("id")) == int(tid):
            return t
    return None


def _reward_rows(rg: int) -> list[dict]:
    rows = (config().get("rewards") or {}).get(str(int(rg))) or []
    return sorted([copy.deepcopy(r) for r in rows if isinstance(r, dict)],
                  key=lambda r: _int(r.get("slot")))


def _progress_rows(pg: int) -> list[dict] | None:
    groups = config().get("progress") or {}
    if str(int(pg)) not in groups:
        return None
    rows = [copy.deepcopy(r) for r in (groups.get(str(int(pg))) or [])
            if isinstance(r, dict)]
    return sorted(rows, key=lambda r: _int(r.get("times")))


def _shop_row(idx: int) -> dict | None:
    row = (config().get("shop") or {}).get(str(int(idx)))
    return row if isinstance(row, dict) else None


def _group_row(aid: int, day: int) -> dict | None:
    want = int(aid)
    wd = int(day)
    for row in config().get("group_rows") or []:
        if _int(row.get("activity_id")) != want:
            continue
        if _int(row.get("warzone_from"), 1) <= wd <= _int(row.get("warzone_to"), 100000):
            return row
    return None


def server_day(data: dict, now: int | None = None) -> int:
    now = _now() if now is None else int(now)
    anchor = _anchor(data, now)
    return max(1, (int(now) - anchor) // 86400 + 1)


def schedule(data: dict, now: int | None = None) -> dict:
    """Active 6-day Festival Turntable slot for a natural account (estimated
    28-day calendar, variants rotate cycle_index % 8)."""
    now = _now() if now is None else int(now)
    empty = {"active": False, "id": 0, "start_ts": 0, "end_ts": 0,
             "stage2_ts": 0, "stage_start_list": [], "cycle_index": 0,
             "cycle_start": 0, "serial_no": 0, "start_day": 0, "anchor": 0}
    if not _natural(data):
        return empty
    sc = _sched_cfg()
    cycle_sec = max(86400, _int(sc.get("cycle_days"), 28) * 86400)
    offset = max(0, _int(sc.get("offset_days"), 22)) * 86400
    active_sec = max(86400, _int(sc.get("active_days"), 6) * 86400)
    stage1_sec = min(active_sec, max(0, _int(sc.get("stage1_days"), 5)) * 86400)
    variants = [int(x) for x in (sc.get("variants") or [])]
    if not variants:
        return empty
    if event_force.enabled(data):
        w = event_force.window(data, now, id=int(variants[0]))
        stage2 = w["start_ts"] + stage1_sec
        w["stage2_ts"] = int(stage2)
        w["stage_start_list"] = [int(w["start_ts"]), int(stage2), int(w["end_ts"])]
        return w
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return empty
    elapsed = int(now) - anchor
    cyc_idx = elapsed // cycle_sec
    cycle_start = anchor + cyc_idx * cycle_sec
    start = cycle_start + offset
    end = start + active_sec
    aid = variants[cyc_idx % len(variants)]
    # stage1 5 days then stage2 1 day (prefab duration [432000, 86400])
    stage2 = start + stage1_sec
    return {
        "active": bool(start <= int(now) < end),
        "id": int(aid),
        "start_ts": int(start),
        "end_ts": int(end),
        "stage2_ts": int(stage2),
        "stage_start_list": [int(start), int(stage2), int(end)],
        "cycle_index": int(cyc_idx),
        "cycle_start": int(cycle_start),
        "serial_no": int(cyc_idx + 1),
        "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


# ---------------------------------------------------------------------------
# state / payloads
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


def _stage_for(cur: dict, now: int) -> int:
    s2 = _int(cur.get("stage2_ts"))
    if s2 <= 0:
        s2 = _int(cur.get("start_ts")) + _int(_sys().get("stage1_seconds"), 432000)
    return 1 if int(now) < s2 else 2


def _new_current(sch: dict, now: int) -> dict:
    aid = _int(sch.get("id"))
    act = _activity(aid) or {}
    grow = _group_row(aid, _int(sch.get("start_day"), 1))
    if not grow:
        raise ValueError("festival_turntable_groups_missing for %r day %r"
                         % (aid, sch.get("start_day")))
    today = _utc_day(now)
    cur = {
        "id": aid,
        "variant": str(act.get("variant") or ""),
        "start_ts": _int(sch.get("start_ts")),
        "end_ts": _int(sch.get("end_ts")),
        "stage2_ts": _int(sch.get("stage2_ts"))
        or (_int(sch.get("start_ts")) + _int(_sys().get("stage1_seconds"), 432000)),
        "serial_no": _int(sch.get("serial_no")),
        "cycle_index": _int(sch.get("cycle_index")),
        "start_day": _int(sch.get("start_day"), 1),
        "group_index": _int(grow.get("idx")),
        "reward_group": _int(grow.get("reward_group")),
        "shop_group": _int(grow.get("shop_group")),
        "progress_group": _int(grow.get("progress_reward_group")),
        "cur_stage": 1,
        "day_key": today,
        "shop_refresh_ts": _day_start(now),
        "login_day_key": today,
        "login_days": 1,
        "lucky_value": 0,
        "process_value": 0,
        "process_rewarded": 0,
        "last_free_gift_ts": 0,
        "shop_limit": {},
        "task_acc": {},
        "task_progress": {},
        "task_finishs": {},
        "pending_updates": {},
        "rolls": [],
        "claims": [],
        "created_ts": int(now),
        "updated_ts": int(now),
        "archived": False,
    }
    cur["cur_stage"] = _stage_for(cur, now)
    _refresh_tasks_locked(cur)
    # event start is delivered with the full info payload, not an update list
    cur["pending_updates"] = {}
    return cur


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("start_ts")) == _int(sch.get("start_ts")))


def _normalize_state_locked(cur: dict) -> bool:
    """Backfill fields on an older/partial state; returns True if changed."""
    changed = False
    for k, v in (("lucky_value", 0), ("process_value", 0),
                 ("process_rewarded", 0), ("last_free_gift_ts", 0),
                 ("login_days", 1)):
        if k not in cur:
            cur[k] = v
            changed = True
    for k in ("shop_limit", "task_acc", "task_progress", "task_finishs",
              "pending_updates"):
        if not isinstance(cur.get(k), dict):
            cur[k] = {}
            changed = True
    for k in ("rolls", "claims"):
        if not isinstance(cur.get(k), list):
            cur[k] = []
            changed = True
    if not cur.get("day_key"):
        cur["day_key"] = _utc_day(_int(cur.get("created_ts")) or _now())
        changed = True
    if not cur.get("login_day_key"):
        cur["login_day_key"] = str(cur.get("day_key"))
        changed = True
    if "cur_stage" not in cur:
        cur["cur_stage"] = 1
        changed = True
    if not _int(cur.get("shop_refresh_ts")):
        cur["shop_refresh_ts"] = _day_start(_int(cur.get("created_ts")) or _now())
        changed = True
    return changed


def _refresh_tasks_locked(cur: dict) -> bool:
    """Derive task_progress from real event counters; queue task updates on
    increases for unclaimed tasks.  Returns True when anything changed."""
    aid = _int(cur.get("id"))
    changed = False
    prog_map = cur.setdefault("task_progress", {})
    acc_map = cur.setdefault("task_acc", {})
    finishs = cur.setdefault("task_finishs", {})
    pending = cur.setdefault("pending_updates", {})
    login_days = max(0, _int(cur.get("login_days")))
    for task in _tasks(aid):
        tid = _int(task.get("id"))
        key = str(tid)
        num = max(1, _int(task.get("num"), 1))
        ty = _int(task.get("task_type"))
        if ty == 105:
            newp = min(num, login_days)
        else:
            newp = min(num, max(0, _int(acc_map.get(key), 0)))
        oldp = _int(prog_map.get(key), 0)
        newp = max(0, min(num, newp))
        if newp != oldp:
            prog_map[key] = newp
            changed = True
            if newp > oldp and not finishs.get(key):
                pending[key] = newp
    return changed


def _task_payload(cur: dict) -> dict:
    aid = _int(cur.get("id"))
    finishs = cur.get("task_finishs") or {}
    prog = cur.get("task_progress") or {}
    quests, fins = [], []
    for task in _tasks(aid):
        tid = _int(task.get("id"))
        key = str(tid)
        if finishs.get(key):
            fins.append({"id": tid, "isgetaward": True})
        else:
            p = _int(prog.get(key), 0)
            if p > 0:
                quests.append({"id": tid, "progress": min(p, max(1, _int(task.get("num"), 1)))})
    return {"quests": quests, "finishs": fins}


def _info_payload(cur: dict, now: int) -> dict:
    shop_limit = []
    for key in sorted((cur.get("shop_limit") or {}), key=lambda x: _int(x)):
        cnt = _int((cur.get("shop_limit") or {}).get(key), 0)
        if cnt > 0:
            shop_limit.append({"k": _int(key), "v": int(cnt)})
    return {
        "id": _int(cur.get("id")),
        "stage_start_list": [
            _int(cur.get("start_ts")),
            _int(cur.get("stage2_ts")),
            _int(cur.get("end_ts")),
        ],
        "cur_stage": _stage_for(cur, now),
        "group_index": _int(cur.get("group_index")),
        "lucky_value": _int(cur.get("lucky_value")),
        "process_value": _int(cur.get("process_value")),
        "process_rewarded": _int(cur.get("process_rewarded")),
        "last_free_gift_ts": _int(cur.get("last_free_gift_ts")),
        "shop_limit": shop_limit,
        "shop_refresh_ts": _int(cur.get("shop_refresh_ts")),
        "task": _task_payload(cur),
    }


def _summary(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")),
        "variant": str(cur.get("variant") or ""),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "cycle_index": _int(cur.get("cycle_index")),
        "start_day": _int(cur.get("start_day")),
        "group_index": _int(cur.get("group_index")),
        "reward_group": _int(cur.get("reward_group")),
        "shop_group": _int(cur.get("shop_group")),
        "progress_group": _int(cur.get("progress_group")),
        "lucky_value": _int(cur.get("lucky_value")),
        "process_value": _int(cur.get("process_value")),
        "process_rewarded": _int(cur.get("process_rewarded")),
        "login_days": _int(cur.get("login_days")),
        "last_free_gift_ts": _int(cur.get("last_free_gift_ts")),
        "shop_limit": {str(k): _int(v) for k, v in (cur.get("shop_limit") or {}).items()
                       if _int(v) > 0},
        "tasks_finished": sorted(_int(k) for k, v in (cur.get("task_finishs") or {}).items() if v),
        "claims": len(cur.get("claims") or []),
        "rolls": len(cur.get("rolls") or []),
        "archived_ts": _int(cur.get("updated_ts")),
        "reason": str(cur.get("_archive_reason") or ""),
    }


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str) -> None:
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    cur["_archive_reason"] = str(reason)
    summary = _summary(cur)
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-8]
    st.audit("festival_turntable_expire", category="event",
             before={"archived": False, "id": _int(cur.get("id")),
                     "lucky_value": _int(cur.get("lucky_value")),
                     "process_value": _int(cur.get("process_value")),
                     "process_rewarded": _int(cur.get("process_rewarded"))},
             after={"archived": True, "id": _int(cur.get("id"))},
             detail={"activity_id": _int(cur.get("id")),
                     "variant": str(cur.get("variant") or ""),
                     "reason": str(reason),
                     "serial_no": _int(cur.get("serial_no")),
                     "group_index": _int(cur.get("group_index")),
                     "lucky_value": _int(cur.get("lucky_value")),
                     "process_value": _int(cur.get("process_value")),
                     "process_rewarded": _int(cur.get("process_rewarded")),
                     "tasks_finished": summary["tasks_finished"],
                     "shop_limit": summary["shop_limit"]})


def _reset_daily_shop_locked(cur: dict) -> list[int]:
    """Reset limit_type 1 (UTC daily) shop counters; returns reset indices."""
    lim = cur.setdefault("shop_limit", {})
    reset: list[int] = []
    for k in list(lim.keys()):
        idx = _int(k)
        row = _shop_row(idx)
        if row and _int(row.get("limit_type")) == 1:
            if _int(lim.get(k)) > 0:
                reset.append(idx)
            lim.pop(k, None)
    return sorted(reset)


def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[str]]:
    """Sync/create the active event state.  Returns (cur, changed, events)."""
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    if not _matches(cur, sch):
        if isinstance(cur, dict) and not cur.get("archived"):
            _archive_locked(st, root, cur, now, "new_cycle")
        new_cur = _new_current(sch, now)
        root["current"] = new_cur
        root["updated_ts"] = int(now)
        act = _activity(_int(new_cur["id"])) or {}
        st.audit("festival_turntable_start", category="event",
                 after={"activity_id": _int(new_cur["id"]),
                        "variant": str(new_cur.get("variant") or ""),
                        "start_ts": _int(new_cur["start_ts"]),
                        "end_ts": _int(new_cur["end_ts"]),
                        "stage2_ts": _int(new_cur["stage2_ts"]),
                        "serial_no": _int(new_cur["serial_no"]),
                        "group_index": _int(new_cur["group_index"]),
                        "reward_group": _int(new_cur["reward_group"]),
                        "shop_group": _int(new_cur["shop_group"]),
                        "progress_group": _int(new_cur["progress_group"])},
                 detail={"activity_id": _int(new_cur["id"]),
                         "variant": str(new_cur.get("variant") or ""),
                         "name_en": str(act.get("name_en") or ""),
                         "start_day": _int(sch.get("start_day")),
                         "cycle_index": _int(sch.get("cycle_index")),
                         "stage_start_list": [
                             _int(new_cur.get("start_ts")),
                             _int(new_cur.get("stage2_ts")),
                             _int(new_cur.get("end_ts"))]})
        return new_cur, True, ["start"]

    changed = _normalize_state_locked(cur)
    events: list[str] = []

    stg = _stage_for(cur, now)
    if _int(cur.get("cur_stage")) != stg:
        old_stage = _int(cur.get("cur_stage"))
        cur["cur_stage"] = stg
        st.audit("festival_turntable_stage", category="event",
                 before={"cur_stage": old_stage},
                 after={"cur_stage": stg},
                 detail={"activity_id": _int(cur.get("id")),
                         "stage2_ts": _int(cur.get("stage2_ts")),
                         "now": int(now)})
        events.append("stage")
        changed = True

    today = _utc_day(now)
    if cur.get("day_key") != today:
        before_limit = {str(k): _int(v) for k, v in (cur.get("shop_limit") or {}).items()
                        if _int(v) > 0}
        reset = _reset_daily_shop_locked(cur)
        cur["shop_refresh_ts"] = _day_start(now)
        st.audit("festival_turntable_day", category="event",
                 before={"day_key": str(cur.get("day_key") or ""),
                         "shop_limit": before_limit},
                 after={"day_key": today,
                        "shop_refresh_ts": _int(cur.get("shop_refresh_ts")),
                        "shop_limit": {str(k): _int(v) for k, v in (cur.get("shop_limit") or {}).items()
                                       if _int(v) > 0}},
                 detail={"activity_id": _int(cur.get("id")),
                         "reset_daily": reset})
        cur["day_key"] = today
        events.append("day")
        changed = True

    if cur.get("login_day_key") != today:
        old_days = _int(cur.get("login_days"))
        cur["login_day_key"] = today
        cur["login_days"] = old_days + 1
        _refresh_tasks_locked(cur)
        st.audit("festival_turntable_login_day", category="event",
                 before={"login_days": old_days},
                 after={"login_days": _int(cur.get("login_days")),
                        "day_key": today},
                 detail={"activity_id": _int(cur.get("id")),
                         "login_day_key": today})
        events.append("login")
        changed = True

    if _refresh_tasks_locked(cur):
        changed = True
    if changed:
        cur["updated_ts"] = int(now)
        root["updated_ts"] = int(now)
    return cur, changed, events


def _readonly_view(data: dict, sch: dict, now: int) -> dict:
    """Copy of the active state normalised for ``now`` without persisting."""
    root = _root(data)
    cur = root.get("current") if root else None
    if not _matches(cur, sch):
        return _new_current(sch, now)
    view = copy.deepcopy(cur)
    _normalize_state_locked(view)
    stg = _stage_for(view, now)
    view["cur_stage"] = stg
    today = _utc_day(now)
    if view.get("day_key") != today:
        _reset_daily_shop_locked(view)
        view["shop_refresh_ts"] = _day_start(now)
        view["day_key"] = today
    if view.get("login_day_key") != today:
        view["login_day_key"] = today
        view["login_days"] = _int(view.get("login_days")) + 1
    _refresh_tasks_locked(view)
    return view


def _readonly_info(data: dict, now: int) -> dict | None:
    sch = schedule(data, now)
    if not sch.get("active") or not _activity(_int(sch.get("id"))):
        return None
    return _info_payload(_readonly_view(data, sch, now), now)


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_festival_turntable_info while a natural slot is active."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    info = _readonly_info(data, now)
    if not info:
        return []
    return [("notify_festival_turntable_info", {"info": info})]


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[festival_turntable push] %s failed: %r" % (name, e))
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
    with st.lock:
        sch = schedule(data, now)
        root = _root(data)
        cur = root.get("current") if root else None
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            if isinstance(cur, dict) and not cur.get("archived") \
                    and 0 < _int(cur.get("end_ts")) <= int(now):
                _archive_locked(st, root, cur, now, "ended")
                root["current"] = None
                root["updated_ts"] = int(now)
                st.save()
                changed = True
        else:
            cur, ch, events = _ensure_locked(st, sch, now)
            changed = changed or ch
            proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
            is_login = proto_now in ("req_loaddata", "loginauth")
            pending = cur.get("pending_updates") or {}
            if pending:
                for tid, prog in sorted(pending.items(), key=lambda kv: _int(kv[0])):
                    pushes.append(("notify_festival_turntable_task_update",
                                   {"id": _int(cur.get("id")),
                                    "quest": {"id": _int(tid), "progress": _int(prog)}}))
                cur["pending_updates"] = {}
                cur["updated_ts"] = int(now)
                changed = True
            if events and not is_login:
                pushes.insert(0, ("notify_festival_turntable_info",
                                  {"info": _info_payload(cur, now)}))
            if changed:
                st.save()
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# daily hook (arena fights, intel missions, polar terror hunts)
# ---------------------------------------------------------------------------

def on_progress(st, hook: str, amount: int, now: int | None = None) -> bool:
    """daily.add_progress fan-out: arena_fight, intel_mission,
    defeat_polar_terror feed task types 141, 134, 160 of the active event."""
    hook = str(hook or "")
    amount = _int(amount)
    if amount <= 0 or not _natural(st.data):
        return False
    ty = HOOK_TYPES.get(hook)
    if not ty:
        return False
    now = _now() if now is None else int(now)
    with st.lock:
        sch = schedule(st.data, now)
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            return False
        cur, ch, _events = _ensure_locked(st, sch, now)
        changed = ch
        details = []
        for task in _tasks(_int(cur.get("id"))):
            if _int(task.get("task_type")) != ty:
                continue
            tid = _int(task.get("id"))
            key = str(tid)
            if (cur.get("task_finishs") or {}).get(key):
                continue
            old_acc = _int((cur.get("task_acc") or {}).get(key), 0)
            new_acc = old_acc + amount
            cur.setdefault("task_acc", {})[key] = new_acc
            old_p = _int((cur.get("task_progress") or {}).get(key), 0)
            num = max(1, _int(task.get("num"), 1))
            new_p = min(num, new_acc)
            if new_p > old_p:
                cur.setdefault("task_progress", {})[key] = new_p
                cur.setdefault("pending_updates", {})[key] = new_p
                details.append({"task_id": tid, "num": num,
                                "before": old_p, "after": new_p,
                                "acc": new_acc})
                changed = True
        if details:
            cur["updated_ts"] = int(now)
            _ensure_root(st.data)["updated_ts"] = int(now)
            st.audit("festival_turntable_task_progress", category="event",
                     after={"tasks": details},
                     detail={"activity_id": _int(cur.get("id")),
                             "hook": hook, "task_type": ty,
                             "amount": amount})
        if changed:
            st.save()
        return changed


# ---------------------------------------------------------------------------
# grant helpers / handlers
# ---------------------------------------------------------------------------

def _weighted_pick(rng, rows: list[dict], weight_key: str = "rate") -> dict:
    total = sum(max(0, _int(r.get(weight_key))) for r in rows)
    if total <= 0 or not rows:
        raise ValueError("weighted_pick empty")
    roll = int(rng.randrange(total))
    acc = 0
    for row in rows:
        acc += max(0, _int(row.get(weight_key)))
        if roll < acc:
            return row
    return rows[-1]


def _grant_locked(st, pairs: list, reason: str, pushes: list) -> tuple[list, list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return kv, res_add, bag_add


def _append_log(lst: list, item: dict, limit: int = 200) -> None:
    lst.append(item)
    if len(lst) > limit:
        del lst[:-limit]


def _item_list(pairs) -> list[dict]:
    return [{"id": _int(p[0]), "count": _int(p[1])} for p in pairs or []
            if _int(p[0]) > 0 and _int(p[1]) > 0]


def _normal_roll_fn(st, cur, now, req, pushes):
    if _stage_for(cur, now) != 1:
        return ok(code=E_STAGE), False, []
    act = _activity(_int(cur.get("id"))) or {}
    count = _int(req.get("count"), 0)
    if count not in [_int(x) for x in (act.get("roll_num") or [])] or count <= 0:
        return ok(code=E_COUNT), False, []
    rows = _reward_rows(_int(cur.get("reward_group")))
    if len(rows) != 12 or sum(_int(r.get("rate")) for r in rows) != 10000:
        return ok(code=E_REWARD_GROUP), False, []
    currency = _int(act.get("currency"), _int(_sys().get("currency")))
    have = _int(st.item_count(currency))
    if have < count:
        return ok(code=E_ITEM_COST), False, []

    before = {"lucky_value": _int(cur.get("lucky_value")),
              "process_value": _int(cur.get("process_value")),
              "currency": currency, "item_count": have}
    st.add_item(currency, -int(count))
    pushes.append(("notify_backpack_update",
                   {"type": "del", "data": [{"id": currency, "count": int(count)}]}))

    slots: list[int] = []
    reward_resp: list[dict] = []
    agg: dict[int, int] = {}
    for _ in range(int(count)):
        row = _weighted_pick(_RNG, rows, "rate")
        slot = _int(row.get("slot"))
        iid, cnt = _int(row["reward"][0]), _int(row["reward"][1])
        slots.append(slot)
        agg[iid] = agg.get(iid, 0) + cnt
        reward_resp.append({"id": slot,
                            "reward": [{"id": iid, "count": cnt}]})
    if not slots:
        return ok(code=E_REWARD), False, []

    pairs = [[iid, agg[iid]] for iid in sorted(agg)]
    kv, res_add, bag_add = _grant_locked(st, pairs, "festival_turntable_roll", pushes)
    cur["lucky_value"] = _int(cur.get("lucky_value")) + int(count)
    cur["process_value"] = _int(cur.get("process_value")) + int(count)
    log = {"type": "normal_roll", "count": int(count), "slots": slots,
           "rewards": kv, "cost": [[currency, int(count)]], "ts": int(now)}
    _append_log(cur.setdefault("rolls", []), log)
    st.audit("festival_turntable_roll", category="event",
             before=before,
             after={"lucky_value": _int(cur.get("lucky_value")),
                    "process_value": _int(cur.get("process_value")),
                    "currency": currency,
                    "item_count": _int(st.item_count(currency))},
             detail={"activity_id": _int(cur.get("id")), "count": int(count),
                     "slots": slots, "rewards": kv, "res_add": res_add,
                     "bag_add": bag_add, "cost": [[currency, int(count)]],
                     "reward_group": _int(cur.get("reward_group")),
                     "process_rewarded": _int(cur.get("process_rewarded")),
                     "ledger_reason": "festival_turntable_roll"})
    return ok(code=0, slot_list=slots, reward=reward_resp), True, []


def _lucky_roll_fn(st, cur, now, req, pushes):
    if _stage_for(cur, now) != 1:
        return ok(code=E_STAGE), False, []
    act = _activity(_int(cur.get("id"))) or {}
    cost = _int(act.get("lucky_roll_cost"), _int(_sys().get("lucky_roll_cost")))
    if cost <= 0:
        return ok(code=E_LUCKY_COST), False, []
    have_lucky = _int(cur.get("lucky_value"))
    if have_lucky < cost:
        return ok(code=E_LUCKY_NOT_ENOUGH), False, []
    rows = _reward_rows(_int(cur.get("reward_group")))
    pool = [r for r in rows
            if _int(r.get("mark_effect_a")) == 1 or _int(r.get("mark_effect_s")) == 1]
    if not pool or sum(_int(r.get("rate")) for r in pool) <= 0:
        return ok(code=E_REWARD), False, []
    row = _weighted_pick(_RNG, pool, "rate")
    slot = _int(row.get("slot"))
    iid, cnt = _int(row["reward"][0]), _int(row["reward"][1])
    before = {"lucky_value": have_lucky,
              "process_value": _int(cur.get("process_value"))}
    kv, res_add, bag_add = _grant_locked(
        st, [[iid, cnt]], "festival_turntable_lucky_roll", pushes)
    cur["lucky_value"] = have_lucky - cost
    cur["process_value"] = _int(cur.get("process_value")) + 1
    log = {"type": "lucky_roll", "slot": slot, "rewards": kv,
           "lucky_cost": cost, "ts": int(now)}
    _append_log(cur.setdefault("rolls", []), log)
    st.audit("festival_turntable_lucky_roll", category="event",
             before=before,
             after={"lucky_value": _int(cur.get("lucky_value")),
                    "process_value": _int(cur.get("process_value"))},
             detail={"activity_id": _int(cur.get("id")), "slot": slot,
                     "lucky_cost": cost, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "reward_group": _int(cur.get("reward_group")),
                     "pool_slots": [_int(r.get("slot")) for r in pool],
                     "ledger_reason": "festival_turntable_lucky_roll"})
    return ok(code=0, slot=slot, reward=_item_list([[iid, cnt]])), True, []


def _process_reward_fn(st, cur, now, req, pushes):
    if _stage_for(cur, now) != 1:
        return ok(code=E_STAGE), False, []
    pg = _int(cur.get("progress_group"))
    rows = _progress_rows(pg)
    if rows is None:
        return ok(code=E_PROCESS_GROUP), False, []
    if not rows:
        return ok(code=E_NOT_PROCESS_GROUP), False, []
    idx = max(0, _int(cur.get("process_rewarded")))
    if idx >= len(rows):
        return ok(code=E_PROCESS_REWARD), False, []
    row = rows[idx]
    if _int(cur.get("process_value")) < _int(row.get("times")):
        return ok(code=E_PROCESS_REWARD), False, []
    pair = [_int(row["reward"][0]), _int(row["reward"][1])]
    if pair[0] <= 0 or pair[1] <= 0:
        return ok(code=E_PROCESS_REWARD), False, []
    before = {"process_rewarded": idx,
              "process_value": _int(cur.get("process_value"))}
    kv, res_add, bag_add = _grant_locked(
        st, [pair], "festival_turntable_process_reward", pushes)
    cur["process_rewarded"] = idx + 1
    claim = {"type": "process_reward", "index": idx + 1,
             "times": _int(row.get("times")), "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("festival_turntable_process_reward", category="event",
             before=before,
             after={"process_rewarded": _int(cur.get("process_rewarded")),
                    "process_value": _int(cur.get("process_value"))},
             detail={"activity_id": _int(cur.get("id")),
                     "progress_group": pg, "index": idx + 1,
                     "times": _int(row.get("times")), "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "festival_turntable_process_reward"})
    return ok(code=0, reward=_item_list([pair])), True, []


def _task_reward_fn(st, cur, now, req, pushes):
    if _stage_for(cur, now) != 1:
        return ok(code=E_STAGE), False, []
    tid = _int(req.get("task_id"))
    task = _task(_int(cur.get("id")), tid)
    if not task:
        return ok(code=E_REWARD), False, []
    key = str(tid)
    finishs = cur.setdefault("task_finishs", {})
    if finishs.get(key):
        return ok(code=E_REWARD), False, []
    num = max(1, _int(task.get("num"), 1))
    progress = _int((cur.get("task_progress") or {}).get(key), 0)
    if progress < num:
        return ok(code=E_REWARD), False, []
    pair = [_int(task["reward"][0]), _int(task["reward"][1])]
    if pair[0] <= 0 or pair[1] <= 0:
        return ok(code=E_REWARD), False, []
    before = {"task_id": tid, "progress": progress, "finished": False}
    kv, res_add, bag_add = _grant_locked(
        st, [pair], "festival_turntable_task_reward", pushes)
    finishs[key] = True
    cur.setdefault("task_progress", {})[key] = int(num)
    (cur.get("pending_updates") or {}).pop(key, None)
    claim = {"type": "task_reward", "task_id": tid, "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("festival_turntable_task_reward", category="event",
             before=before,
             after={"task_id": tid, "progress": int(num), "finished": True},
             detail={"activity_id": _int(cur.get("id")), "task_id": tid,
                     "task_type": _int(task.get("task_type")),
                     "num": int(num), "rewards": kv, "res_add": res_add,
                     "bag_add": bag_add,
                     "ledger_reason": "festival_turntable_task_reward"})
    return ok(code=0), True, []


def _free_gift_fn(st, cur, now, req, pushes):
    if _stage_for(cur, now) != 1:
        return ok(code=E_NOT_FREE_GIFT), False, []
    last = _int(cur.get("last_free_gift_ts"))
    if last > 0 and _utc_day(last) == _utc_day(now):
        return ok(code=E_FREE_TODAY), False, []
    act = _activity(_int(cur.get("id"))) or {}
    pairs = [[_int(p[0]), _int(p[1])] for p in (act.get("gift_free") or [])
             if _int(p[0]) > 0 and _int(p[1]) > 0]
    if not pairs:
        return ok(code=E_FREE_FAIL), False, []
    before = {"last_free_gift_ts": last}
    kv, res_add, bag_add = _grant_locked(
        st, pairs, "festival_turntable_free_gift", pushes)
    cur["last_free_gift_ts"] = int(now)
    claim = {"type": "free_gift", "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("festival_turntable_free_gift", category="event",
             before=before,
             after={"last_free_gift_ts": int(now)},
             detail={"activity_id": _int(cur.get("id")), "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "festival_turntable_free_gift"})
    return ok(code=0, last_free_gift_ts=int(now)), True, []


def _shop_buy_fn(st, cur, now, req, pushes):
    idx = _int(req.get("index"))
    num = _int(req.get("num"), 0)
    row = _shop_row(idx)
    if not row:
        return ok(code=E_SHOP_NOT_EXIST), False, []
    if _int(row.get("group")) != _int(cur.get("shop_group")):
        return ok(code=E_SHOP_GROUP), False, []
    if num <= 0:
        return ok(code=E_SHOP_NUM), False, []
    key = str(idx)
    lim = cur.setdefault("shop_limit", {})
    used = _int(lim.get(key), 0)
    limit = _int(row.get("limit_num"), 0)
    if limit <= 0 or used + num > limit:
        return ok(code=E_SHOP_LIMIT), False, []
    price = _int(row.get("price"))
    item_id = _int(row.get("item_id"))
    item_num = _int(row.get("item_num"), 1)
    currency = _int(row.get("currency"), _int(_sys().get("shop_currency")))
    cost = price * num
    if price <= 0 or item_id <= 0 or item_num <= 0:
        return ok(code=E_SHOP_COST), False, []
    have = _int(st.item_count(currency))
    if have < cost:
        return ok(code=E_SHOP_CURRENCY), False, []
    before = {"index": idx, "shop_limit": used, "currency": currency,
              "item_count": have, "num": num}
    st.add_item(currency, -int(cost))
    if _int(st.item_count(currency)) > have - cost:
        return ok(code=E_SHOP_COST), False, []
    pushes.append(("notify_backpack_update",
                   {"type": "del", "data": [{"id": currency, "count": int(cost)}]}))
    total_item = item_num * num
    kv, res_add, bag_add = _grant_locked(
        st, [[item_id, total_item]], "festival_turntable_shop_buy", pushes)
    if not kv:
        return ok(code=E_SHOP_COST), False, []
    lim[key] = used + num
    claim = {"type": "shop_buy", "index": idx, "num": num,
             "rewards": kv, "cost": [[currency, int(cost)]], "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("festival_turntable_shop_buy", category="event",
             before=before,
             after={"index": idx, "shop_limit": used + num,
                    "currency": currency,
                    "item_count": _int(st.item_count(currency))},
             detail={"activity_id": _int(cur.get("id")), "index": idx,
                     "group": _int(row.get("group")), "num": num,
                     "price": price, "cost": int(cost),
                     "currency": currency, "item_id": item_id,
                     "item_num": item_num, "total_item": total_item,
                     "rewards": kv, "res_add": res_add, "bag_add": bag_add,
                     "limit_type": _int(row.get("limit_type")),
                     "limit_num": limit,
                     "ledger_reason": "festival_turntable_shop_buy"})
    return ok(code=0), True, []


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        aid = _int(req.get("id"))
        if not sch.get("active") or _int(sch.get("id")) != aid \
                or not _activity(aid):
            return ok(code=E_ACTIVITY)
        cur, ch, events = _ensure_locked(st, sch, now)
        if events:
            pushes.append(("notify_festival_turntable_info",
                           {"info": _info_payload(cur, now)}))
        resp, mutated, extra = fn(st, cur, now, req, pushes)
        if extra:
            pushes.extend(extra)
        if mutated or ch:
            cur["updated_ts"] = int(now)
            _ensure_root(data)["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _handler_for(name: str, fn):
    def _h(srv, conn, req):
        data = srv.state.data
        req = req or {}
        if _natural(data) and _int(req.get("id")) in {
                int(x) for x in (_sched_cfg().get("variants") or [])}:
            return _run(srv, conn, name, req, fn)
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev else ok(code=E_ACTIVITY)
    _h.__name__ = "h_" + name[len("req_festival_turntable_"):]
    return _h


h_normal_roll = features.handler("req_festival_turntable_normal_roll")(
    _handler_for("req_festival_turntable_normal_roll", _normal_roll_fn))
h_lucky_roll = features.handler("req_festival_turntable_lucky_roll")(
    _handler_for("req_festival_turntable_lucky_roll", _lucky_roll_fn))
h_process_reward = features.handler("req_festival_turntable_process_reward")(
    _handler_for("req_festival_turntable_process_reward", _process_reward_fn))
h_task_reward = features.handler("req_festival_turntable_task_reward")(
    _handler_for("req_festival_turntable_task_reward", _task_reward_fn))
h_shop_buy = features.handler("req_festival_turntable_shop_buy")(
    _handler_for("req_festival_turntable_shop_buy", _shop_buy_fn))
h_free_gift = features.handler("req_festival_turntable_free_gift")(
    _handler_for("req_festival_turntable_free_gift", _free_gift_fn))
