"""Pitch Pot / Pot of Fortune (activity_type 2436, 2436001 & 2436003).

Config: tools/pitch_pot_config.json (tools/gen_pitch_pot_config.py) from the
real client configs:
  * 2 seasonal variants: 2436001 PitchPot and 2436003 PitchPot_MidAutumn2026;
    activity_prefab duration [604800, 600] = 7-day event + 10-minute
    settlement window, name "Pot of Fortune".
  * pitchpot_config: Pot Tickets resource 960 (ticket_item), ticket_num 2,
    score rules (normal mouth 100 / handle 150, golden pot 150 / 200,
    First Hit 300, Final Hit 200, Hit Streak 100, Precision Streak 200,
    Perfect Round 350, golden pot every 3 precision hits), reward_mail /
    daily_reward_mail ids.
  * pitchpot_level: 2 levels (normalbottle_count 8, advancedbottle_appear_count
    3), perfect score 4650.
  * pitchpot_level_reward: 4 score tiers per activity (0/1000/1500/2500).
  * pitchpot_task + basic_task_config: 13 tasks per activity (2 daily +
    11 seasonal): login / finish round today, total points (3000/10000/
    30000/60000), achievement counters (First Hit x3, Final Hit x3,
    Hit/Precision Streak x3/x10/x30, Perfect Round x3/x10).
  * pitchpot_achievement / Define.PitchPotDefine.AchieveType: 1 Hit,
    2 PerfectHit, 3 FirstBottleHit, 4 ContinueHit, 5 ContinuePerfectHit,
    6 LastBottleHit, 7 AllBottleHit; task condition alias 8 = 4 + 5.

Protocols:
  * req_pitch_pot_start 20901 {id} -> {code}: costs 1 Pot Ticket, marks
    started=true; an already-started round is resumed without another charge.
  * req_pitch_pot_settle 20902 {id, score, achieve[*pair_int_int],
    n_normal, n_advance} -> {code, main_data}: server validates the
    client-reported mini-game result (the client PitchPotGame is the game
    authority for the arrow physics), advances level (1 -> 2, last repeats),
    accumulates history/total score, grants the round reward tier, updates
    tasks and returns the new main_data.
  * req_pitch_pot_task_reward 20903 {id, task_id} -> {code}.
  * notify_pitch_pot_info 20925 {id, info{id, start_ts, end_ts, serial_no,
    warzone_group, main_data{level, started, ticket, max_score, history}}}
  * notify_pitch_pot_ticket 20926 {id, ticket}
  * notify_pitch_pot_task_update 20927 {id, quest{id, progress}}
  * notify_pitch_pot_task_info 20928 {id, task{quests, finishs}}
  * Errors 40701..40710 (see config errors).

Schedule (ESTIMATED): 28-day cycle anchored to the natural account opening
UTC midnight, offset 21 days, active 7 days (server days 22..28, same final
festival week as Festival Turntable 23..28), settle grace 600 s after event
end, variant = cycle_index % 2 in order 2436001, 2436003 (56-day supercycle).

State data["pitch_pot"]:
  {current{id, variant, start_ts, end_ts, settle_ts, serial_no, cycle_index,
   start_day, warzone_group, level, started, started_ts, ticket, max_score,
   history{type:count}, total_score, rounds, day_key, daily_rounds,
   login_progress, task_progress{task_id:progress}, task_finishs{task_id:true},
   claims[], settles[], created_ts, updated_ts, archived}, history[],
   updated_ts}

Pot Tickets are resource 960: main_data.ticket mirrors the resource count.
A new event tops the resource up to ticket_num (2, inferred from config);
daily login task (+2) and daily finish-round task (+1) add more tickets via
experts._grant_pairs, and start spends one.  Rewards use
experts._grant_pairs with ledger reasons pitch_pot_initial_ticket /
pitch_pot_round_reward / pitch_pot_task_reward.  init_pushes is read-only
(notify_pitch_pot_info + notify_pitch_pot_task_info); tick creates/rolls/
archives the event and pushes info/task info on start or UTC day rollover.
Legacy non-natural accounts and other ids delegate to captured handlers.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "pitch_pot"
ACTIVITY_TYPE = 2436
REQ_NAMES = (
    "req_pitch_pot_start",
    "req_pitch_pot_settle",
    "req_pitch_pot_task_reward",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
TICKET_RES = 960

E_NO_TICKET = 40701
E_NOT_ACTIVE = 40702
E_OVER_DELAY = 40703
E_NOT_START = 40704
E_SCORE_MAX = 40705
E_ACHIEVE = 40706
E_CONFIG = 40707
E_TASK_NOT_COMPLETE = 40708
E_TASK_CLAIMED = 40709
E_NOT_TASK = 40710


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "pitch_pot_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[pitch_pot] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "activities": {},
                    "levels": {}, "level_rewards": {}, "tasks": {}, "errors": {}}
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


def _task_ids(aid: int) -> list[int]:
    act = _activity(aid) or {}
    return [_int(x) for x in ((act.get("daily_task_ids") or [])
                              + (act.get("seasonal_task_ids") or []))]


def _tasks(aid: int) -> list[dict]:
    out = []
    tasks = config().get("tasks") or {}
    for tid in _task_ids(aid):
        t = tasks.get(str(int(tid)))
        if isinstance(t, dict):
            out.append(t)
    return out


def _task(aid: int, tid: int) -> dict | None:
    return (config().get("tasks") or {}).get(str(int(tid))) \
        if int(tid) in _task_ids(aid) else None


def _level(level: int) -> dict:
    levels = config().get("levels") or {}
    n = max(1, _int(level, 1))
    row = levels.get(str(n))
    if not isinstance(row, dict):
        max_lv = max((_int(k) for k in levels), default=1)
        row = levels.get(str(max_lv)) or {"level": max_lv, "normalbottle_count": 8,
                                          "advancedbottle_appear_count": 3,
                                          "perfect_score": 4650}
    return row


def _max_level() -> int:
    return max((_int(k) for k in (config().get("levels") or {})), default=1)


def _reward_for(aid: int, score: int) -> dict | None:
    rows = []
    act = _activity(aid) or {}
    rows = [r for r in (act.get("level_rewards") or []) if isinstance(r, dict)]
    pick = None
    for r in sorted(rows, key=lambda x: _int(x.get("reward_score"))):
        if _int(r.get("reward_score")) <= int(score):
            pick = r
    return pick


def _anchor_slot(anchor: int, idx: int, now: int) -> dict:
    sc = _sched_cfg()
    cycle_sec = max(86400, _int(sc.get("cycle_days"), 28) * 86400)
    offset = max(0, _int(sc.get("offset_days"), 21)) * 86400
    active_sec = max(86400, _int(sc.get("active_days"), 7) * 86400)
    settle_sec = max(0, _int(sc.get("settle_seconds"), 600))
    variants = [int(x) for x in (sc.get("variants") or [])]
    if not variants:
        return {"active": False, "grace": False, "id": 0, "start_ts": 0,
                "end_ts": 0, "settle_ts": 0, "cycle_index": 0,
                "cycle_start": 0, "serial_no": 0, "start_day": 0, "anchor": anchor}
    cyc_idx = int(idx)
    cycle_start = anchor + cyc_idx * cycle_sec
    start = cycle_start + offset
    end = start + active_sec
    settle_ts = end + settle_sec
    aid = variants[cyc_idx % len(variants)]
    return {
        "active": bool(start <= int(now) < end),
        "grace": bool(end <= int(now) < settle_ts),
        "id": int(aid),
        "start_ts": int(start),
        "end_ts": int(end),
        "settle_ts": int(settle_ts),
        "cycle_index": int(cyc_idx),
        "cycle_start": int(cycle_start),
        "serial_no": int(cyc_idx + 1),
        "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


def schedule(data: dict, now: int | None = None) -> dict:
    """Active/grace Pitch Pot slot for a natural account (estimated calendar)."""
    now = _now() if now is None else int(now)
    empty = {"active": False, "grace": False, "id": 0, "start_ts": 0,
             "end_ts": 0, "settle_ts": 0, "cycle_index": 0, "cycle_start": 0,
             "serial_no": 0, "start_day": 0, "anchor": 0}
    if not _natural(data) or not (_sched_cfg().get("variants") or []):
        return empty
    if event_force.enabled(data):
        variants = [int(x) for x in (_sched_cfg().get("variants") or [])]
        settle_sec = max(0, _int(_sched_cfg().get("settle_seconds"), 600))
        w = event_force.window(data, now, id=variants[0], grace=False)
        w["settle_ts"] = int(w["end_ts"]) + settle_sec
        return w
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return empty
    cycle_sec = max(86400, _int(_sched_cfg().get("cycle_days"), 28) * 86400)
    idx = (int(now) - anchor) // cycle_sec
    cur = _anchor_slot(anchor, idx, now)
    if cur["active"] or cur["grace"]:
        return cur
    if idx > 0:
        prev = _anchor_slot(anchor, idx - 1, now)
        if prev["grace"]:
            return prev
    return cur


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


def _normalise_history(raw) -> dict:
    out: dict[str, int] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                kk, vv = _int(v.get("k", k)), _int(v.get("v"))
            else:
                kk, vv = _int(k), _int(v)
            if 1 <= kk <= 7 and vv > 0:
                out[str(kk)] = out.get(str(kk), 0) + vv
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                kk = _int(it.get("k", it.get("type", 0)))
                vv = _int(it.get("v", it.get("count", 0)))
            elif isinstance(it, (list, tuple)) and len(it) >= 2:
                kk, vv = _int(it[0]), _int(it[1])
            else:
                continue
            if 1 <= kk <= 7 and vv > 0:
                out[str(kk)] = out.get(str(kk), 0) + vv
    return out


def _new_current(data: dict, sch: dict, now: int, ticket: int) -> dict:
    aid = _int(sch.get("id"))
    act = _activity(aid) or {}
    today = _utc_day(now)
    cur = {
        "id": aid,
        "variant": str(act.get("variant") or ""),
        "start_ts": _int(sch.get("start_ts")),
        "end_ts": _int(sch.get("end_ts")),
        "settle_ts": _int(sch.get("settle_ts")),
        "serial_no": _int(sch.get("serial_no")),
        "cycle_index": _int(sch.get("cycle_index")),
        "start_day": _int(sch.get("start_day"), 1),
        "warzone_group": _int(act.get("warzone_group"), 1),
        "level": 1,
        "started": False,
        "started_ts": 0,
        "ticket": max(0, _int(ticket)),
        "max_score": 0,
        "history": {},
        "total_score": 0,
        "rounds": 0,
        "day_key": today,
        "daily_rounds": 0,
        "login_progress": 1,
        "task_progress": {},
        "task_finishs": {},
        "claims": [],
        "settles": [],
        "created_ts": int(now),
        "updated_ts": int(now),
        "archived": False,
    }
    _refresh_tasks_locked(cur)
    return cur


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("start_ts")) == _int(sch.get("start_ts")))


def _history_value(cur: dict, ctype: int) -> int:
    """Total achievement count for a *task* condition type.  Condition 8 is
    the union of ContinueHit (4) and ContinuePerfectHit (5); 3/6/7 are the
    single First Hit / Final Hit / Perfect Round counters."""
    hist = cur.get("history") or {}
    if int(ctype) == 8:
        return _int(hist.get("4"), 0) + _int(hist.get("5"), 0)
    return _int(hist.get(str(int(ctype))), 0)


def _compute_task_progress(cur: dict, task: dict) -> int:
    ty = _int(task.get("task_type"))
    num = max(1, _int(task.get("num"), 1))
    if ty == 105:  # Log in (daily, num 1)
        return min(num, max(0, _int(cur.get("login_progress"), 1)))
    if ty == 262:  # Finish N round(s) today
        return min(num, max(0, _int(cur.get("daily_rounds"))))
    if ty == 263:  # Earn N points in total
        return min(num, max(0, _int(cur.get("total_score"))))
    if ty == 264:  # Achievement counter, condition [264, ctype]
        cond = task.get("condition") or []
        ctype = _int(cond[1]) if len(cond) >= 2 else 0
        if ctype in (3, 4, 5, 6, 7, 8):
            return min(num, _history_value(cur, ctype))
        return 0
    return 0


def _refresh_tasks_locked(cur: dict) -> list[tuple[int, int]]:
    """Recompute task progress; returns [(task_id, progress)] for unclaimed
    tasks whose progress increased."""
    aid = _int(cur.get("id"))
    prog = cur.setdefault("task_progress", {})
    finishs = cur.setdefault("task_finishs", {})
    changed: list[tuple[int, int]] = []
    for task in _tasks(aid):
        tid = _int(task.get("id"))
        key = str(tid)
        newp = _compute_task_progress(cur, task)
        oldp = _int(prog.get(key), 0)
        if newp != oldp:
            prog[key] = newp
            if newp > oldp and not finishs.get(key):
                changed.append((tid, newp))
    return changed


def _task_payload(cur: dict) -> dict:
    aid = _int(cur.get("id"))
    prog = cur.get("task_progress") or {}
    finishs = cur.get("task_finishs") or {}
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


def _main_data_payload(cur: dict) -> dict:
    hist = []
    for t in range(1, 8):
        c = _int((cur.get("history") or {}).get(str(t)), 0)
        if c > 0:
            hist.append({"k": int(t), "v": int(c)})
    return {
        "level": _int(cur.get("level"), 1),
        "started": bool(cur.get("started")),
        "ticket": max(0, _int(cur.get("ticket"))),
        "max_score": _int(cur.get("max_score")),
        "history": hist,
    }


def _info_payload(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "warzone_group": _int(cur.get("warzone_group"), 1),
        "main_data": _main_data_payload(cur),
    }


def _summary(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")),
        "variant": str(cur.get("variant") or ""),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "settle_ts": _int(cur.get("settle_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "cycle_index": _int(cur.get("cycle_index")),
        "start_day": _int(cur.get("start_day")),
        "level": _int(cur.get("level"), 1),
        "max_score": _int(cur.get("max_score")),
        "total_score": _int(cur.get("total_score")),
        "rounds": _int(cur.get("rounds")),
        "ticket": _int(cur.get("ticket")),
        "history": {str(k): _int(v) for k, v in (cur.get("history") or {}).items()
                    if _int(v) > 0},
        "tasks_claimed": sorted(_int(k) for k, v in (cur.get("task_finishs") or {}).items() if v),
        "claims": len(cur.get("claims") or []),
        "archived_ts": _int(cur.get("updated_ts")),
    }


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str) -> None:
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    summary = _summary(cur)
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-8]
    st.audit("pitch_pot_expire", category="event",
             before={"archived": False, "id": _int(cur.get("id")),
                     "level": _int(cur.get("level"), 1),
                     "total_score": _int(cur.get("total_score")),
                     "ticket": _int(cur.get("ticket"))},
             after={"archived": True, "id": _int(cur.get("id"))},
             detail={"activity_id": _int(cur.get("id")),
                     "variant": str(cur.get("variant") or ""),
                     "reason": str(reason),
                     "serial_no": _int(cur.get("serial_no")),
                     "total_score": _int(cur.get("total_score")),
                     "rounds": _int(cur.get("rounds")),
                     "max_score": _int(cur.get("max_score")),
                     "history": summary["history"],
                     "tasks_claimed": summary["tasks_claimed"]})


def _normalise_state_locked(cur: dict) -> bool:
    changed = False
    for k, v in (("level", 1), ("started", False), ("started_ts", 0),
                 ("ticket", 0), ("max_score", 0), ("total_score", 0),
                 ("rounds", 0), ("daily_rounds", 0), ("login_progress", 1)):
        if k not in cur:
            cur[k] = v
            changed = True
    if not isinstance(cur.get("history"), dict):
        cur["history"] = _normalise_history(cur.get("history"))
        changed = True
    for k in ("task_progress", "task_finishs"):
        if not isinstance(cur.get(k), dict):
            cur[k] = {}
            changed = True
    for k in ("claims", "settles"):
        if not isinstance(cur.get(k), list):
            cur[k] = []
            changed = True
    if not cur.get("day_key"):
        cur["day_key"] = _utc_day(_int(cur.get("created_ts")) or _now())
        changed = True
    return changed


def _reset_day_locked(cur: dict, now: int) -> bool:
    """UTC daily task reset; returns True if the day changed."""
    today = _utc_day(now)
    if cur.get("day_key") == today:
        return False
    cur["day_key"] = today
    cur["daily_rounds"] = 0
    cur["login_progress"] = 1
    # daily tasks become unclaimed again; seasonal claims persist
    for task in _tasks(_int(cur.get("id"))):
        if _int(task.get("group_type")) == 1:
            (cur.get("task_finishs") or {}).pop(str(_int(task.get("id"))), None)
    _refresh_tasks_locked(cur)
    return True


def _init_initial_ticket_locked(st, cur: dict, act: dict) -> int:
    """Top up resource 960 up to ticket_num at event start (estimated)."""
    need = max(0, _int(act.get("ticket_num"), 2))
    have = _int(st.res(TICKET_RES))
    grant = max(0, need - have)
    if grant > 0:
        st.add_res(TICKET_RES, grant)
        st.note_resource_reason(TICKET_RES, "pitch_pot_initial_ticket")
    cur["ticket"] = _int(st.res(TICKET_RES))
    return grant


def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[str], int]:
    """Ensure current state for an active slot.  Returns
    (cur, changed, events, initial_ticket_grant)."""
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    if not _matches(cur, sch):
        if isinstance(cur, dict) and not cur.get("archived"):
            _archive_locked(st, root, cur, now, "new_cycle")
        act = _activity(_int(sch.get("id"))) or {}
        initial_ticket = max(_int(act.get("ticket_num"), 2), _int(st.res(TICKET_RES)))
        new_cur = _new_current(data, sch, now, initial_ticket)
        grant = _init_initial_ticket_locked(st, new_cur, act)
        root["current"] = new_cur
        root["updated_ts"] = int(now)
        st.audit("pitch_pot_activity_start", category="event",
                 after={"activity_id": _int(new_cur["id"]),
                        "variant": str(new_cur.get("variant") or ""),
                        "start_ts": _int(new_cur["start_ts"]),
                        "end_ts": _int(new_cur["end_ts"]),
                        "settle_ts": _int(new_cur["settle_ts"]),
                        "serial_no": _int(new_cur["serial_no"]),
                        "ticket": _int(new_cur["ticket"]),
                        "initial_ticket_granted": int(grant)},
                 detail={"activity_id": _int(new_cur["id"]),
                         "variant": str(new_cur.get("variant") or ""),
                         "name_en": str(act.get("name_en") or ""),
                         "start_day": _int(sch.get("start_day")),
                         "cycle_index": _int(sch.get("cycle_index")),
                         "initial_ticket_granted": int(grant),
                         "ticket_item": TICKET_RES})
        return new_cur, True, ["start"], int(grant)

    changed = _normalise_state_locked(cur)
    events: list[str] = []
    old_day_key = str(cur.get("day_key") or "")
    old_daily_rounds = _int(cur.get("daily_rounds"))
    if _reset_day_locked(cur, now):
        st.audit("pitch_pot_day", category="event",
                 before={"day_key": old_day_key,
                         "daily_rounds": old_daily_rounds},
                 after={"day_key": _utc_day(now), "login_progress": 1,
                        "daily_rounds": 0,
                        "task_progress": dict(cur.get("task_progress") or {})},
                 detail={"activity_id": _int(cur.get("id")),
                         "server_day": int((int(now) - _anchor(data, now)) // 86400 + 1),
                         "daily_task_ids": [_int(x) for x in
                                            ((_activity(_int(cur.get("id"))) or {})
                                             .get("daily_task_ids") or [])]})
        events.append("day")
        changed = True
    if _refresh_tasks_locked(cur):
        changed = True
    if changed:
        cur["updated_ts"] = int(now)
        root["updated_ts"] = int(now)
    return cur, changed, events, 0


def _readonly_view(data: dict, sch: dict, now: int, data_get_res=None) -> dict:
    root = _root(data)
    cur = root.get("current") if root else None
    if not _matches(cur, sch):
        act = _activity(_int(sch.get("id"))) or {}
        have = 0
        if isinstance(data.get("resources"), dict):
            have = _int(data["resources"].get(str(TICKET_RES)), 0)
        ticket = max(_int(act.get("ticket_num"), 2), have)
        return _new_current(data, sch, now, ticket)
    view = copy.deepcopy(cur)
    _normalise_state_locked(view)
    _reset_day_locked(view, now)
    _refresh_tasks_locked(view)
    return view


def _readonly_info(data: dict, now: int) -> tuple[dict, dict] | None:
    sch = schedule(data, now)
    if not sch.get("active") or not _activity(_int(sch.get("id"))):
        return None
    cur = _readonly_view(data, sch, now)
    return _info_payload(cur), _task_payload(cur)


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_pitch_pot_info + notify_pitch_pot_task_info while a
    natural slot is in its 7-day active window."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    res = _readonly_info(data, now)
    if not res:
        return []
    info, task = res
    aid = _int(info.get("id"))
    return [("notify_pitch_pot_info", {"id": aid, "info": info}),
            ("notify_pitch_pot_task_info", {"id": aid, "task": task})]


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[pitch_pot push] %s failed: %r" % (name, e))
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
        if sch.get("active") and _activity(_int(sch.get("id"))):
            cur, ch, events, grant = _ensure_locked(st, sch, now)
            changed = changed or ch
            if grant > 0:
                pushes.append(("notify_resource_update",
                               {"type": "add", "data": [{"id": TICKET_RES, "count": grant}]}))
            proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
            is_login = proto_now in ("req_loaddata", "loginauth")
            if events and not is_login:
                if "start" in events:
                    pushes.append(("notify_pitch_pot_info",
                                   {"id": _int(cur.get("id")),
                                    "info": _info_payload(cur)}))
                    pushes.append(("notify_pitch_pot_task_info",
                                   {"id": _int(cur.get("id")),
                                    "task": _task_payload(cur)}))
                elif "day" in events:
                    pushes.append(("notify_pitch_pot_task_info",
                                   {"id": _int(cur.get("id")),
                                    "task": _task_payload(cur)}))
            if changed:
                st.save()
        elif sch.get("grace"):
            pass  # allow settle until settle_ts; no init state during grace
        else:
            if isinstance(cur, dict) and not cur.get("archived"):
                limit = _int(cur.get("settle_ts")) or (_int(cur.get("end_ts")) + 600)
                if 0 < _int(cur.get("end_ts")) and int(now) >= limit:
                    _archive_locked(st, root, cur, now, "ended")
                    root["current"] = None
                    root["updated_ts"] = int(now)
                    st.save()
                    changed = True
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# validation / helpers
# ---------------------------------------------------------------------------

def _norm_pairs(raw) -> dict[int, int]:
    """Normalise *pair_int_int() request maps (dict/list/struct shapes)."""
    out: dict[int, int] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                kk = _int(v.get("k", k))
                vv = _int(v.get("v", 0))
            elif isinstance(v, (list, tuple)) and len(v) >= 2:
                kk, vv = _int(v[0]), _int(v[1])
            else:
                kk, vv = _int(k), _int(v)
            out[kk] = out.get(kk, 0) + vv
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                kk = _int(it.get("k", it.get("id", 0)))
                vv = _int(it.get("v", it.get("count", 0)))
            elif isinstance(it, (list, tuple)) and len(it) >= 2:
                kk, vv = _int(it[0]), _int(it[1])
            else:
                continue
            out[kk] = out.get(kk, 0) + vv
    return out


def _validate_settle(cur: dict, req: dict) -> tuple[int, dict | None]:
    """Return (code, detail).  code 0 when the client-reported round result is
    consistent with the level rules, score formula and achievement caps."""
    lv = _level(_int(cur.get("level"), 1))
    rules = (_activity(_int(cur.get("id"))) or {}).get("score_rules") or {}
    score = _int(req.get("score"), -1)
    max_score = _int(lv.get("perfect_score"), 4650)
    if score < 0 or score > max_score:
        return E_SCORE_MAX, None
    n_normal = _int(req.get("n_normal"), -1)
    n_advance = _int(req.get("n_advance"), -1)
    max_normal = _int(lv.get("normalbottle_count"), 8)
    max_adv = _int(lv.get("advancedbottle_appear_count"), 3)
    if n_normal < 0 or n_normal > max_normal or n_advance < 0 or n_advance > max_adv:
        return E_ACHIEVE, None
    ach = _norm_pairs(req.get("achieve"))
    for k, v in ach.items():
        if k not in (1, 2, 3, 4, 5, 6, 7) or v < 0:
            return E_ACHIEVE, None
    h = _int(ach.get(1), 0)
    p = _int(ach.get(2), 0)
    c3 = _int(ach.get(3), 0)
    c4 = _int(ach.get(4), 0)
    c5 = _int(ach.get(5), 0)
    c6 = _int(ach.get(6), 0)
    c7 = _int(ach.get(7), 0)
    hits = n_normal + n_advance
    caps = lv.get("max_achieve") or {}
    if h + p != hits:
        return E_ACHIEVE, None
    if c3 > _int(caps.get("3"), 1) or c6 > _int(caps.get("6"), 1) \
            or c7 > _int(caps.get("7"), 1):
        return E_ACHIEVE, None
    if c4 + c5 > max(0, hits - 1) or c5 > max(0, p - 1):
        return E_ACHIEVE, None
    if c3 and n_normal < 1:
        return E_ACHIEVE, None
    if c6 and n_normal < 1:
        return E_ACHIEVE, None
    if c7 and n_normal != max_normal:
        return E_ACHIEVE, None
    if n_advance > 0 and n_normal < _int(rules.get("advancedbottle_appear"), 3):
        return E_ACHIEVE, None
    normal_hit = _int(rules.get("normalbottle_normalhit_score"), 100)
    normal_prec = _int(rules.get("normalbottle_precisionhit_score"), 150)
    adv_hit = _int(rules.get("advancedbottle_normalhit_score"), 150)
    adv_prec = _int(rules.get("advancedbottle_precisionhit_score"), 200)
    # total hit points: n_normal normal bottles + n_advance golden bottles,
    # p of all hits perfect.  normal_prec-normal_hit must equal
    # adv_prec-adv_hit (50 in the real config), so the split of p between
    # normal and golden hits drops out.
    if normal_prec - normal_hit != adv_prec - adv_hit:
        return E_ACHIEVE, None
    expected = (n_normal * normal_hit + n_advance * adv_hit
                + p * (normal_prec - normal_hit)
                + c3 * _int(rules.get("initial_hit_score"), 300)
                + c4 * _int(rules.get("combo_hit_score"), 100)
                + c5 * _int(rules.get("combo_precision_hit_score"), 200)
                + c6 * _int(rules.get("final_hit_score"), 200)
                + c7 * _int(rules.get("all_hit_score"), 350))
    if expected != score:
        return E_ACHIEVE, None
    return 0, {
        "score": score, "achieve": {str(k): v for k, v in sorted(ach.items())},
        "n_normal": n_normal, "n_advance": n_advance,
        "normal": max_normal, "advanced": max_adv,
        "expected_score": expected, "perfect_score": max_score,
    }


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


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _start_fn(st, cur, now, req, pushes):
    if bool(cur.get("started")):
        # resume unfinished round: no extra ticket charge
        return ok(code=0), False, []
    have = _int(st.res(TICKET_RES))
    if have <= 0 or _int(cur.get("ticket")) <= 0:
        return ok(code=E_NO_TICKET), False, []
    before = {"started": False, "ticket": _int(cur.get("ticket")),
              "resource_960": have, "level": _int(cur.get("level"), 1)}
    st.add_res(TICKET_RES, -1)
    st.note_resource_reason(TICKET_RES, "pitch_pot_start")
    cur["ticket"] = _int(st.res(TICKET_RES))
    cur["started"] = True
    cur["started_ts"] = int(now)
    pushes.append(("notify_resource_update",
                   {"type": "del", "data": [{"id": TICKET_RES, "count": 1}]}))
    st.audit("pitch_pot_start", category="event",
             before=before,
             after={"started": True, "ticket": _int(cur.get("ticket")),
                    "resource_960": _int(st.res(TICKET_RES)),
                    "level": _int(cur.get("level"), 1)},
             detail={"activity_id": _int(cur.get("id")),
                     "level": _int(cur.get("level"), 1),
                     "started_ts": int(now), "ticket_item": TICKET_RES,
                     "ledger_reason": "pitch_pot_start"})
    return ok(code=0), True, []


def _settle_fn(st, cur, now, req, pushes):
    if int(now) > _int(cur.get("settle_ts")):
        return ok(code=E_OVER_DELAY), False, []
    if not bool(cur.get("started")):
        return ok(code=E_NOT_START), False, []
    code, detail = _validate_settle(cur, req or {})
    if code != 0:
        return ok(code=code), False, []
    # day rollover may happen inside the 10-minute grace window
    day_changed = _reset_day_locked(cur, now)
    aid = _int(cur.get("id"))
    level_before = _int(cur.get("level"), 1)
    level_after = min(_max_level(), level_before + 1)
    before = {
        "level": level_before, "started": True,
        "ticket": _int(cur.get("ticket")),
        "max_score": _int(cur.get("max_score")),
        "total_score": _int(cur.get("total_score")),
        "history": dict(cur.get("history") or {}),
        "daily_rounds": _int(cur.get("daily_rounds")),
        "task_progress": dict(cur.get("task_progress") or {}),
    }
    score = _int(detail["score"])
    cur["started"] = False
    cur["started_ts"] = 0
    cur["level"] = level_after
    cur["max_score"] = max(_int(cur.get("max_score")), score)
    cur["total_score"] = _int(cur.get("total_score")) + score
    cur["daily_rounds"] = _int(cur.get("daily_rounds")) + 1
    cur["rounds"] = _int(cur.get("rounds")) + 1
    hist = cur.setdefault("history", {})
    for t in range(1, 8):
        c = _int((detail.get("achieve") or {}).get(str(t)), 0)
        if c > 0:
            hist[str(t)] = _int(hist.get(str(t))) + c
    tier = _reward_for(aid, score)
    tier_score = _int((tier or {}).get("reward_score"), 0)
    reward_pairs = [list(p) for p in ((tier or {}).get("reward") or [])]
    kv, res_add, bag_add = _grant_locked(st, reward_pairs, "pitch_pot_round_reward", pushes)
    changed_tasks = _refresh_tasks_locked(cur)
    for tid, prog in changed_tasks:
        pushes.append(("notify_pitch_pot_task_update",
                       {"id": aid, "quest": {"id": int(tid), "progress": int(prog)}}))
    log = {"type": "settle", "score": score, "achieve": detail["achieve"],
           "n_normal": detail["n_normal"], "n_advance": detail["n_advance"],
           "level_before": level_before, "level_after": level_after,
           "reward_score": tier_score, "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("settles", []), log)
    _append_log(cur.setdefault("claims", []),
                {"type": "round_reward", "score": score, "tier": tier_score,
                 "rewards": kv, "ts": int(now)})
    st.audit("pitch_pot_settle", category="event",
             before=before,
             after={"level": level_after, "started": False,
                    "ticket": _int(cur.get("ticket")),
                    "max_score": _int(cur.get("max_score")),
                    "total_score": _int(cur.get("total_score")),
                    "history": dict(cur.get("history") or {}),
                    "daily_rounds": _int(cur.get("daily_rounds")),
                    "task_progress": dict(cur.get("task_progress") or {})},
             detail={"activity_id": aid,
                     "variant": str(cur.get("variant") or ""),
                     "score": score, "achieve": detail["achieve"],
                     "n_normal": detail["n_normal"],
                     "n_advance": detail["n_advance"],
                     "achieved_in_round": detail,
                     "level_before": level_before,
                     "level_after": level_after,
                     "level_reached_max": level_after >= _max_level(),
                     "reward_score": tier_score,
                     "reward_pairs": reward_pairs,
                     "rewards": kv, "res_add": res_add, "bag_add": bag_add,
                     "changed_tasks": [{"task_id": t, "progress": p}
                                       for t, p in changed_tasks],
                     "day_changed_in_grace": bool(day_changed),
                     "history": dict(cur.get("history") or {}),
                     "max_score": _int(cur.get("max_score")),
                     "total_score": _int(cur.get("total_score")),
                     "ledger_reason": "pitch_pot_round_reward"})
    return ok(code=0, main_data=_main_data_payload(cur)), True, []


def _task_reward_fn(st, cur, now, req, pushes):
    tid = _int(req.get("task_id"))
    aid = _int(cur.get("id"))
    task = _task(aid, tid)
    if not task:
        return ok(code=E_NOT_TASK), False, []
    key = str(tid)
    if (cur.get("task_finishs") or {}).get(key):
        return ok(code=E_TASK_CLAIMED), False, []
    num = max(1, _int(task.get("num"), 1))
    prog = _int((cur.get("task_progress") or {}).get(key), 0)
    if prog < num:
        return ok(code=E_TASK_NOT_COMPLETE), False, []
    pairs = [list(p) for p in (task.get("reward") or [])]
    before = {"task_id": tid, "progress": prog, "num": num,
              "claimed": False, "ticket": _int(cur.get("ticket"))}
    kv, res_add, bag_add = _grant_locked(st, pairs, "pitch_pot_task_reward", pushes)
    cur.setdefault("task_finishs", {})[key] = True
    cur.setdefault("task_progress", {})[key] = int(num)
    new_ticket = _int(st.res(TICKET_RES))
    ticket_changed = new_ticket != _int(cur.get("ticket"))
    cur["ticket"] = new_ticket
    if ticket_changed:
        pushes.append(("notify_pitch_pot_ticket",
                       {"id": aid, "ticket": int(new_ticket)}))
    _append_log(cur.setdefault("claims", []),
                {"type": "task_reward", "task_id": tid, "rewards": kv, "ts": int(now)})
    st.audit("pitch_pot_task_reward", category="event",
             before=before,
             after={"task_id": tid, "progress": int(num), "claimed": True,
                    "ticket": new_ticket},
             detail={"activity_id": aid, "task_id": tid,
                     "task_type": _int(task.get("task_type")),
                     "group": str(task.get("group") or ""), "num": num,
                     "reward_pairs": pairs, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ticket_changed": bool(ticket_changed),
                     "ledger_reason": "pitch_pot_task_reward"})
    return ok(code=0), True, []


def _run(srv, conn, name: str, req, fn, allow_grace: bool = False):
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        aid = _int(req.get("id"))
        if not _activity(aid):
            return ok(code=E_CONFIG)
        sch = schedule(data, now)
        if _int(sch.get("id")) != aid or not (sch.get("active")
                                              or (allow_grace and sch.get("grace"))):
            if allow_grace:
                # A settle arriving after the 600-second grace window must
                # report 40703 over_delay_time while the slot state exists.
                root = _root(data)
                late = root.get("current") if root else None
                if isinstance(late, dict) and not late.get("archived") \
                        and _int(late.get("id")) == aid \
                        and int(now) > _int(late.get("settle_ts")):
                    resp, mutated, extra = fn(st, late, now, req, pushes)
                    if extra:
                        pushes.extend(extra)
                    if mutated:
                        late["updated_ts"] = int(now)
                        st.save()
                    _emit(srv, conn, pushes)
                    return resp
            return ok(code=E_NOT_ACTIVE)
        if sch.get("active"):
            cur, ch, events, grant = _ensure_locked(st, sch, now)
            if grant > 0:
                pushes.append(("notify_resource_update",
                               {"type": "add",
                                "data": [{"id": TICKET_RES, "count": grant}]}))
            if events:
                if "start" in events:
                    pushes.append(("notify_pitch_pot_info",
                                   {"id": _int(cur.get("id")),
                                    "info": _info_payload(cur)}))
                pushes.append(("notify_pitch_pot_task_info",
                               {"id": _int(cur.get("id")),
                                "task": _task_payload(cur)}))
        else:
            root = _root(data)
            cur = root.get("current") if root else None
            ch = False
            if not _matches(cur, sch):
                return ok(code=E_NOT_START)
        resp, mutated, extra = fn(st, cur, now, req, pushes)
        if extra:
            pushes.extend(extra)
        if mutated or ch:
            cur["updated_ts"] = int(now)
            _ensure_root(data)["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _handler_for(name: str, fn, allow_grace: bool = False):
    def _h(srv, conn, req):
        data = srv.state.data
        req = req or {}
        if _natural(data) and _int(req.get("id")) in {
                int(x) for x in (_sched_cfg().get("variants") or [])}:
            return _run(srv, conn, name, req, fn, allow_grace=allow_grace)
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev else ok(code=E_NOT_ACTIVE)
    _h.__name__ = "h_" + name[len("req_pitch_pot_"):]
    return _h


h_start = features.handler("req_pitch_pot_start")(
    _handler_for("req_pitch_pot_start", _start_fn))
h_settle = features.handler("req_pitch_pot_settle")(
    _handler_for("req_pitch_pot_settle", _settle_fn, allow_grace=True))
h_task_reward = features.handler("req_pitch_pot_task_reward")(
    _handler_for("req_pitch_pot_task_reward", _task_reward_fn))
