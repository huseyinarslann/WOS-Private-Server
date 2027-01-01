"""Magic Potion / Slush Station / Spectral Ice Shack.

Activity type 2439, activity id 2439001.  Config:
tools/magic_potion_config.json (tools/gen_magic_potion_config.py).

Protocols (game_proto):
  * req_magic_potion_start 21031 {id, mul} -> {code, level}
  * req_magic_potion_submit 21032 {id, seq[*integer]} ->
      {code, result, next_level, process_val}
  * req_magic_potion_task_reward 21033 {id, task_id} -> {code}
  * req_magic_potion_process_reward 21034 {id, process} -> {code}
  * req_magic_potion_give_up 21035 {id} -> {code}
  * notify_magic_potion_init 21031 {id, level_id, level_mul, process_val,
      process_rewarded, task_info, level_group, cost_group,
      stage_start_list}
  * notify_magic_potion_task_update 21032 {id, quest{id, progress}}
  * Errors: 41051..41064 (see constants), 7401 unknown activity,
    7410 not open, 3503 invalid/incomplete/claimed task.

Rules (from magic_potion_des_01 + MagicPotionCtrl / GameMainView):
  * Each order/stage has N Jam Gloops (colors 1..6 from magic_potion_chess).
    init_data[i] is the color of platform bottle i (source position i+1).
    The hidden target sequence is a permutation of those N distinct colors.
  * Player places bottles on the N platform slots; placing all N triggers
    req_magic_potion_submit with seq[slot-1] = source position 1..N.
  * Each newly placed bottle costs 1 Vivid Jam (620516) x level_mul;
    previously correct slots (locked in the last round) are not charged
    again.  If Vivid Jam is insufficient -> 41064 and nothing changes.
  * Result per slot = [source_pos, 1 if color == target[slot] else 0].
    Correct slots stay locked; wrong colors at a slot become forbidden for
    that slot (repeating one -> 41054; changing a locked slot -> 41055).
  * All slots correct completes the order: grants level_reward[level] *
    level_mul Vivid Vouchers (620517).  Normal levels 1..30 advance:
    next level <= 30 is generated immediately (level_mul=1) and returned as
    next_level; level 30 advances to special level 31 (level_mul=0, no
    next_level).  Special levels (level_id >= 31, config level 31 repeats)
    repeat forever and require req_magic_potion_start with a multiplier.
  * Special multiplier 1/2/5 needs current Vivid Jam >= condition
    [0,60,150]; once started it cannot change until completion or give_up
    (mul mismatch -> 41059).  give_up on a started special level clears
    its rounds and resets level_mul=0 without refunding spent Jams.
  * process_val = cumulative Vivid Jam spent; total-consumption reward
    tiers (50..1000) depend on start-day group [1,70,155,225,323,449].
  * Daily tasks category 49 reset at 00:00 UTC:
      1319644 type 160 Polar Terror hunt (defeat_polar_terror hook) -> 620516 x10
      1319645 type 120 Alliance Contribution (alliance_donate hook) -> 620516 x10
      1319646 type 158 Troop Power (barrack training hook) -> 620516 x15
      1319647 type 164 Payment (no provider hook; stays incomplete) -> 620516 x25
    Completed but unclaimed daily task rewards are combined into one reward mail
    at the daily reset (mail_conf 10367, subType 367, +14 days) and at event
    end/expiry (mail_conf 10368, subType 368, +14 days); magic_potion_des_02
    rule 3.  Mailed tasks are marked finished; req_mail_receive collects them.
  * Event end: Vivid Jam and Vivid Vouchers are kept (not recycled).  After
    running end + delay_time 600 s the state is archived to history with a
    magic_potion_expire audit.

Wire auto-maps (pysproto/game sproto `*Struct()` with empty parens):
  * notify init process_rewarded: list of {k: threshold, v: true} -> client
    map {[threshold] = true}.
  * task_info.quests: list of {id, progress} -> client map {[task_id] = progress};
    task_info.finishs: list of {id, isgetaward} -> client map {[task_id] = bool}.
  * level.round_data: list of {round_id, position_data: [{k: slot, v: [src, ok]}]}
    -> client map {[round_id] = position_data}; round ids stay 1..k so the
    client's ipairs(ctx.list) works (legal rounds are bounded by the no-repeat
    rule: at most N*(N-1)+1 rounds per level).

Schedule (ESTIMATED, no client calendar): 28-day cycle anchored to the
natural account opening UTC midnight; offset 11 days, 3 active days
(server cycle days 12..14 = 259200 s), 1 display day (day 15 = Shaved Ice
Stall window), 600 s grace after running end for an in-progress submit;
locked until Furnace 7 (activity_prefab open_condiftion [1,7]).

State data["magic_potion"]:
  {current{id, start_ts, end_ts, display_end_ts, game_end_ts, serial_no,
   cycle_index, start_day, cost_group, level_group, level_id, level_mul,
   init_data[], target[], rounds[{round_id, position_data{slot:[src,ok]}}],
   process_val, process_rewarded{threshold:true}, day_key,
   task_progress{task_id:progress}, task_finishs{task_id:true},
   pending_task_updates{task_id:progress}, levels_cleared,
   special_clears, claims[], created_ts, updated_ts, archived},
   history[], updated_ts}

Initial login push is read-only and deterministic (no puzzle RNG is used
until start/submit).  Legacy non-natural accounts delegate to previously
captured handlers.  The puzzle layout/target generation and bottle size
ranges are server-side reconstructions (config has no layouts) and are
documented as estimated.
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

STATE_KEY = "magic_potion"
ACTIVITY_ID = 2439001
ACTIVITY_TYPE = 2439
REQ_NAMES = (
    "req_magic_potion_start",
    "req_magic_potion_submit",
    "req_magic_potion_task_reward",
    "req_magic_potion_process_reward",
    "req_magic_potion_give_up",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_RNG = random.Random()

E_INIT = 41051
E_NOT_START = 41052
E_SEQ_LEN = 41053
E_SEQ = 41054
E_RIGHT_POS = 41055
E_PROCESS_CLAIMED = 41056
E_PROCESS_NOT_FOUND = 41057
E_PROCESS_VAL = 41058
E_MUL = 41059
E_OUT_OF_TIME = 41060
E_NOT_UNLOCK = 41061
E_NOT_INIT = 41062
E_NOT_SPECIAL = 41063
E_ITEM = 41064
E_NOT_EXIST = 7401
E_NOT_OPEN = 7410
E_COND = 3503

HOOK_TYPES = {"defeat_polar_terror": 160, "alliance_donate": 120}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "magic_potion_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[magic_potion] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "levels": [],
                    "level_rewards": {}, "process_rewards": {}, "tasks": {},
                    "task_hooks": {}, "item_names": {}, "strings": {},
                    "troop_power": {}}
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


def _sched_cfg() -> dict:
    return config().get("schedule") or {}


def _sys() -> dict:
    return config().get("system") or {}


def _item_id() -> int:
    return _int(_sys().get("item_id"), 620516)


def _currency_id() -> int:
    return _int(_sys().get("currency_id"), 620517)


def _delay_time() -> int:
    return max(0, _int(_sys().get("delay_time"), 600))


def _min_furnace() -> int:
    return max(0, _int(_sys().get("min_furnace"), 7))


def _furnace_level(data: dict) -> int:
    b = ((data or {}).get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _special_start() -> int:
    return max(1, _int(_sys().get("special_level_start"), 31))


def _multipliers() -> list[int]:
    return [_int(x) for x in (_sys().get("multiplier") or [1, 2, 5])]


def _multiplier_conditions() -> list[int]:
    return [_int(x) for x in (_sys().get("multiplier_condition") or [0, 60, 150])]


def _task_ids() -> list[int]:
    return [_int(x) for x in (_sys().get("task_id_group") or [])]


def _tasks() -> list[dict]:
    cfg = config().get("tasks") or {}
    out = []
    for tid in _task_ids():
        t = cfg.get(str(int(tid)))
        if isinstance(t, dict):
            out.append(t)
    return out


def _task(tid: int) -> dict | None:
    if int(tid) not in _task_ids():
        return None
    t = (config().get("tasks") or {}).get(str(int(tid)))
    return t if isinstance(t, dict) else None


def _level_row(level_id: int) -> dict | None:
    lv = max(1, int(level_id))
    rows = config().get("levels") or []
    for r in rows:
        if _int(r.get("level_id")) == lv:
            return r
    if lv >= _special_start() and rows:
        return rows[-1]
    return None


def _level_reward(level_group: int, level_id: int) -> int:
    rows = (config().get("level_rewards") or {}).get(str(int(level_group))) or []
    if not rows:
        return 0
    lv = max(1, min(int(level_id), _special_start()))
    for r in rows:
        if _int(r.get("level_id")) == lv:
            return _int(r.get("level_reward"))
    return _int(rows[-1].get("level_reward"))


def _process_rows(group: int) -> list[dict]:
    return sorted([r for r in ((config().get("process_rewards") or {}).get(str(int(group))) or [])
                   if isinstance(r, dict)], key=lambda r: _int(r.get("complete_count")))


def _process_row(group: int, threshold: int) -> dict | None:
    for r in _process_rows(group):
        if _int(r.get("complete_count")) == int(threshold):
            return r
    return None


def _bottle_count(level_id: int) -> int:
    # estimated tiers inferred from level reward ladder; special levels 31+ use 6
    lv = int(level_id)
    if lv >= _special_start():
        return 6
    if lv >= 21:
        return 5
    if lv >= 8:
        return 4
    return 3


def group_for_day(day: int) -> int:
    thresholds = sorted(_int(x) for x in (_sys().get("group_thresholds") or [1, 70, 155, 225, 323, 449]))
    if not thresholds:
        return 1
    pick = thresholds[0]
    for t in thresholds:
        if int(day) >= t:
            pick = t
    return pick


# ---------------------------------------------------------------------------
# schedule / eligibility
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Current-cycle Magic Potion slot (estimated calendar)."""
    now = _now() if now is None else int(now)
    empty = {"active": False, "grace": False, "id": 0, "start_ts": 0,
             "end_ts": 0, "display_end_ts": 0, "game_end_ts": 0,
             "cycle_index": 0, "cycle_start": 0, "serial_no": 0,
             "start_day": 0, "anchor": 0}
    sc = _sched_cfg()
    variants = [_int(x) for x in (sc.get("variants") or [ACTIVITY_ID])]
    if not _natural(data) or not variants:
        return empty
    if event_force.enabled(data):
        w = event_force.window(data, now, id=int(variants[0]), variant="", grace=False)
        display_sec = max(0, _int(sc.get("display_days"), 1) * 86400)
        grace_sec = max(0, _int(sc.get("grace_seconds"), 600))
        w["display_end_ts"] = int(w["end_ts"]) + display_sec
        w["game_end_ts"] = int(w["end_ts"]) + grace_sec
        return w
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return empty
    cycle_sec = max(86400, _int(sc.get("cycle_days"), 28) * 86400)
    offset = max(0, _int(sc.get("offset_days"), 11)) * 86400
    active_sec = max(86400, _int(sc.get("active_days"), 3) * 86400)
    display_sec = max(0, _int(sc.get("display_days"), 1) * 86400)
    grace_sec = max(0, _int(sc.get("grace_seconds"), 600))
    idx = (int(now) - anchor) // cycle_sec
    cycle_start = anchor + idx * cycle_sec
    start = cycle_start + offset
    end = start + active_sec
    display_end = end + display_sec
    game_end = end + grace_sec
    aid = variants[idx % len(variants)]
    return {
        "active": bool(start <= int(now) < end),
        "grace": bool(end <= int(now) < game_end),
        "id": int(aid),
        "variant": "",
        "start_ts": int(start),
        "end_ts": int(end),
        "display_end_ts": int(display_end),
        "game_end_ts": int(game_end),
        "cycle_index": int(idx),
        "cycle_start": int(cycle_start),
        "serial_no": int(idx + 1),
        "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


def _eligible(data: dict, now: int) -> bool:
    if not _natural(data):
        return False
    if event_force.enabled(data):
        return True
    return bool(_furnace_level(data) >= _min_furnace())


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


def _new_current(data: dict, sch: dict, now: int) -> dict:
    aid = _int(sch.get("id"), ACTIVITY_ID)
    start_day = _int(sch.get("start_day"), 1)
    group = group_for_day(start_day)
    return {
        "id": aid,
        "start_ts": _int(sch.get("start_ts")),
        "end_ts": _int(sch.get("end_ts")),
        "display_end_ts": _int(sch.get("display_end_ts")),
        "game_end_ts": _int(sch.get("game_end_ts")),
        "serial_no": _int(sch.get("serial_no")),
        "cycle_index": _int(sch.get("cycle_index")),
        "start_day": start_day,
        "cost_group": int(group),
        "level_group": int(group),
        "level_id": 1,
        "level_mul": 0,
        "init_data": None,
        "target": None,
        "rounds": [],
        "process_val": 0,
        "process_rewarded": {},
        "day_key": _utc_day(now),
        "task_progress": {},
        "task_finishs": {},
        "pending_task_updates": {},
        "levels_cleared": 0,
        "special_clears": 0,
        "claims": [],
        "created_ts": int(now),
        "updated_ts": int(now),
        "archived": False,
    }


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("start_ts")) == _int(sch.get("start_ts")))


def _normalize_state_locked(cur: dict) -> bool:
    changed = False
    for k, v in (("level_id", 1), ("level_mul", 0), ("process_val", 0),
                 ("levels_cleared", 0), ("special_clears", 0),
                 ("cost_group", 1), ("level_group", 1)):
        if k not in cur:
            cur[k] = v
            changed = True
    if not isinstance(cur.get("rounds"), list):
        cur["rounds"] = []
        changed = True
    for k in ("process_rewarded", "task_progress", "task_finishs", "pending_task_updates"):
        if not isinstance(cur.get(k), dict):
            cur[k] = {}
            changed = True
    if not isinstance(cur.get("claims"), list):
        cur["claims"] = []
        changed = True
    if not cur.get("day_key"):
        cur["day_key"] = _utc_day(_int(cur.get("created_ts")) or _now())
        changed = True
    if not cur.get("game_end_ts"):
        cur["game_end_ts"] = _int(cur.get("end_ts")) + _delay_time()
        changed = True
    if not cur.get("display_end_ts"):
        cur["display_end_ts"] = _int(cur.get("end_ts")) + max(0, _int(_sched_cfg().get("display_days"), 1) * 86400)
        changed = True
    return changed


def _task_payload(cur: dict) -> dict:
    prog = cur.get("task_progress") or {}
    finishs = cur.get("task_finishs") or {}
    quests, fins = [], []
    for task in _tasks():
        tid = _int(task.get("id"))
        key = str(tid)
        if finishs.get(key):
            fins.append({"id": tid, "isgetaward": True})
        else:
            p = min(max(0, _int(prog.get(key), 0)), max(1, _int(task.get("num"), 1)))
            if p > 0:
                quests.append({"id": tid, "progress": p})
    return {"quests": quests, "finishs": fins}


def _init_payload(cur: dict) -> dict:
    pr = []
    for k, v in sorted((cur.get("process_rewarded") or {}).items(), key=lambda kv: _int(kv[0])):
        if v:
            pr.append({"k": _int(k), "v": True})
    return {
        "id": _int(cur.get("id"), ACTIVITY_ID),
        "level_id": _int(cur.get("level_id"), 1),
        "level_mul": _int(cur.get("level_mul")),
        "process_val": _int(cur.get("process_val")),
        "process_rewarded": pr,
        "task_info": _task_payload(cur),
        "level_group": _int(cur.get("level_group"), 1),
        "cost_group": _int(cur.get("cost_group"), 1),
        "stage_start_list": [_int(cur.get("start_ts")), _int(cur.get("end_ts")),
                             _int(cur.get("display_end_ts"))],
    }


def _position_pairs(posmap: dict) -> list[dict]:
    out = []
    for slot_s, pair in sorted((posmap or {}).items(), key=lambda kv: _int(kv[0])):
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            out.append({"k": _int(slot_s), "v": [_int(pair[0]), _int(pair[1])]})
    return out


def _rounds_payload(cur: dict) -> list[dict]:
    out = []
    for rnd in cur.get("rounds") or []:
        if isinstance(rnd, dict):
            out.append({"round_id": _int(rnd.get("round_id")),
                        "position_data": _position_pairs(rnd.get("position_data") or {})})
    return out


def _level_payload(cur: dict) -> dict:
    init = [_int(x) for x in (cur.get("init_data") or [])]
    return {"init_data": init, "round_data": _rounds_payload(cur)}


def _last_posmap(cur: dict) -> dict:
    rounds = cur.get("rounds") or []
    if not rounds:
        return {}
    last = rounds[-1]
    return last.get("position_data") if isinstance(last, dict) and isinstance(last.get("position_data"), dict) else {}


def _summary(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id"), ACTIVITY_ID),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "display_end_ts": _int(cur.get("display_end_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "cycle_index": _int(cur.get("cycle_index")),
        "group": _int(cur.get("cost_group"), 1),
        "level_id": _int(cur.get("level_id"), 1),
        "level_mul": _int(cur.get("level_mul")),
        "process_val": _int(cur.get("process_val")),
        "process_rewards_claimed": sorted(_int(k) for k, v in (cur.get("process_rewarded") or {}).items() if v),
        "tasks_claimed": sorted(_int(k) for k, v in (cur.get("task_finishs") or {}).items() if v),
        "levels_cleared": _int(cur.get("levels_cleared")),
        "special_clears": _int(cur.get("special_clears")),
        "claims": len(cur.get("claims") or []),
        "archived_ts": _int(cur.get("updated_ts")),
    }


def _mail_cfg() -> dict:
    return config().get("mail") or {}


def _daily_mail_id() -> int:
    return _int(_mail_cfg().get("daily_reset_mail_id"), 10367)


def _event_mail_id() -> int:
    return _int(_mail_cfg().get("event_end_mail_id"), 10368)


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


def _append_mail_locked(data: dict, now: int, template_id: int, second_type: int,
                        title: str, content: str, rewards: list[dict],
                        life: int = 0) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(second_type),
        "title": str(title), "content": str(content), "ts": int(now),
        "read": False, "collected": False,
        "rewards": [{"id": _int(r.get("id")), "count": _int(r.get("count"))}
                    for r in (rewards or []) if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)),
        "mail_template_id": int(template_id),
    }
    mb["mails"].append(mail)
    return mail


def _mail_unclaimed_tasks_locked(st, cur: dict, now: int, template_id: int,
                                 reason: str) -> dict | None:
    """Mail completed but unclaimed category-49 daily task rewards.

    magic_potion_des_02 rule 3: earned but unclaimed rewards are sent via Mail
    at the 00:00 UTC daily reset (mail_conf 10367, subType 367) or when the
    event ends (mail_conf 10368, subType 368).  Mailed tasks are marked as
    finished so they cannot be claimed twice.
    """
    mc = _mail_cfg()
    finishs = cur.setdefault("task_finishs", {})
    prog = cur.get("task_progress") or {}
    before_fin = dict(finishs)
    totals: dict[int, int] = {}
    order: list[int] = []
    mailed_tasks: list[int] = []
    for task in _tasks():
        tid = _int(task.get("id"))
        key = str(tid)
        if finishs.get(key):
            continue
        num = max(1, _int(task.get("num"), 1))
        if _int(prog.get(key), 0) < num:
            continue
        rw = task.get("reward") or []
        if len(rw) >= 2:
            iid, cnt = _int(rw[0]), _int(rw[1])
            if iid > 0 and cnt > 0:
                if iid not in totals:
                    order.append(iid)
                    totals[iid] = 0
                totals[iid] += cnt
        finishs[key] = True
        mailed_tasks.append(tid)
    if not mailed_tasks:
        return None
    rewards = [{"id": iid, "count": totals[iid]} for iid in order]
    is_daily = int(template_id) == _daily_mail_id()
    if is_daily:
        title = str(mc.get("daily_title") or "Daily Missions")
        content = str(mc.get("daily_content") or
                      "Daily Missions have reset. Your earned but unclaimed rewards have been sent.")
        life = _int(mc.get("daily_life"), 1209600)
        second_type = _int(mc.get("daily_sub_type"), 367)
    else:
        title = str(mc.get("event_title") or "Slush Station")
        content = str(mc.get("event_content") or
                      "Unclaimed Slush Station daily mission rewards.")
        life = _int(mc.get("event_life"), 1209600)
        second_type = _int(mc.get("event_sub_type"), 368)
    mail = _append_mail_locked(st.data, now, template_id, second_type,
                               title, content, rewards, life)
    info = {"mail_id": _int(mail.get("id")), "template_id": int(template_id),
            "second_type": int(second_type), "tasks": mailed_tasks,
            "rewards": copy.deepcopy(rewards), "reason": str(reason),
            "deadline": _int(mail.get("deadline"))}
    st.audit("magic_potion_task_mail", category="event",
             before={"task_finishs": before_fin,
                     "task_progress": dict(prog)},
             after={"task_finishs": dict(finishs), "mail_id": info["mail_id"],
                    "rewards": copy.deepcopy(rewards)},
             detail={"activity_id": _int(cur.get("id")), **info})
    return {"mail": mail, "info": info}


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str,
                    pushes: list | None = None) -> dict:
    mailed = _mail_unclaimed_tasks_locked(st, cur, now, _event_mail_id(), reason)
    if mailed and pushes is not None:
        pushes.append(("notify_new_mail_syn",
                       {"mail_cover_info": _mail_cover(mailed["mail"])}))
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    cur["pending_task_updates"] = {}
    summary = _summary(cur)
    summary["reason"] = str(reason)
    if mailed:
        summary["mail_id"] = _int(mailed["mail"].get("id"))
        summary["mailed_tasks"] = list(mailed["info"]["tasks"])
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-8]
    st.audit("magic_potion_expire", category="event",
             before={"archived": False, "id": _int(cur.get("id")),
                     "level_id": _int(cur.get("level_id"), 1),
                     "level_mul": _int(cur.get("level_mul")),
                     "process_val": _int(cur.get("process_val"))},
             after={"archived": True, "id": _int(cur.get("id")),
                    "mail_id": summary.get("mail_id", 0)},
             detail={"activity_id": _int(cur.get("id")), "reason": str(reason),
                     "serial_no": _int(cur.get("serial_no")),
                     "group": _int(cur.get("cost_group"), 1),
                     "level_id": _int(cur.get("level_id"), 1),
                     "process_val": _int(cur.get("process_val")),
                     "levels_cleared": _int(cur.get("levels_cleared")),
                     "special_clears": _int(cur.get("special_clears")),
                     "tasks_claimed": summary["tasks_claimed"],
                     "task_mail": mailed["info"] if mailed else None,
                     "items_kept": [_item_id(), _currency_id()]})
    return summary


def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[tuple[str, dict]]]:
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    events: list[tuple[str, dict]] = []
    if not _matches(cur, sch):
        if isinstance(cur, dict) and not cur.get("archived"):
            _archive_locked(st, root, cur, now, "new_cycle", events)
        new_cur = _new_current(data, sch, now)
        root["current"] = new_cur
        root["updated_ts"] = int(now)
        st.audit("magic_potion_activity_start", category="event",
                 after={"activity_id": _int(new_cur["id"]),
                        "start_ts": _int(new_cur["start_ts"]),
                        "end_ts": _int(new_cur["end_ts"]),
                        "serial_no": _int(new_cur["serial_no"]),
                        "group": _int(new_cur["cost_group"]),
                        "level_id": _int(new_cur["level_id"]),
                        "level_mul": _int(new_cur["level_mul"])},
                 detail={"activity_id": _int(new_cur["id"]),
                         "start_day": _int(new_cur["start_day"]),
                         "cycle_index": _int(new_cur["cycle_index"]),
                         "cost_group": _int(new_cur["cost_group"]),
                         "level_group": _int(new_cur["level_group"]),
                         "display_end_ts": _int(new_cur["display_end_ts"]),
                         "game_end_ts": _int(new_cur["game_end_ts"])})
        events.append(("notify_magic_potion_init", _init_payload(new_cur)))
        return new_cur, True, events
    changed = _normalize_state_locked(cur)
    today = _utc_day(now)
    if cur.get("day_key") != today:
        old_day = str(cur.get("day_key") or "")
        old_prog = dict(cur.get("task_progress") or {})
        old_fin = dict(cur.get("task_finishs") or {})
        mailed = _mail_unclaimed_tasks_locked(st, cur, now, _daily_mail_id(), "daily_reset")
        cur["day_key"] = today
        cur["task_progress"] = {}
        cur["task_finishs"] = {}
        cur["pending_task_updates"] = {}
        st.audit("magic_potion_day", category="event",
                 before={"day_key": old_day, "task_progress": old_prog,
                         "task_finishs": old_fin},
                 after={"day_key": today, "task_progress": {}, "task_finishs": {},
                        "mail_id": _int(mailed["info"]["mail_id"]) if mailed else 0},
                 detail={"activity_id": _int(cur.get("id")),
                         "server_day": int((int(now) - _anchor(data, now)) // 86400 + 1),
                         "task_mail": mailed["info"] if mailed else None})
        if mailed:
            events.append(("notify_new_mail_syn",
                           {"mail_cover_info": _mail_cover(mailed["mail"])}))
        events.append(("notify_magic_potion_init", _init_payload(cur)))
        changed = True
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
    _normalize_state_locked(view)
    today = _utc_day(now)
    if view.get("day_key") != today:
        view["day_key"] = today
        view["task_progress"] = {}
        view["task_finishs"] = {}
        view["pending_task_updates"] = {}
    return view


def _readonly_init(data: dict, now: int) -> dict | None:
    if not _eligible(data, now):
        return None
    sch = schedule(data, now)
    if not sch.get("active"):
        return None
    return _init_payload(_readonly_view(data, sch, now))


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_magic_potion_init while active, Furnace >= 7."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    payload = _readonly_init(data, now)
    if not payload:
        return []
    return [("notify_magic_potion_init", payload)]


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[magic_potion push] %s failed: %r" % (name, e))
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
        if sch.get("active") and _eligible(data, now):
            cur, ch, events = _ensure_locked(st, sch, now)
            changed = changed or ch
            proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
            is_login = proto_now in ("req_loaddata", "loginauth")
            if events and not is_login:
                pushes.extend(events)
            pending = cur.get("pending_task_updates") or {}
            if pending:
                if is_login:
                    cur["pending_task_updates"] = {}
                    changed = True
                else:
                    for tid in sorted(pending, key=lambda x: _int(x)):
                        pushes.append(("notify_magic_potion_task_update",
                                       {"id": _int(cur.get("id")),
                                        "quest": {"id": _int(tid),
                                                  "progress": _int(pending[tid])}}))
                    cur["pending_task_updates"] = {}
                    changed = True
            if changed:
                cur["updated_ts"] = int(now)
                _ensure_root(data)["updated_ts"] = int(now)
                st.save()
        else:
            if isinstance(cur, dict) and not cur.get("archived"):
                game_end = _int(cur.get("game_end_ts")) or (_int(cur.get("end_ts")) + _delay_time())
                if game_end > 0 and int(now) >= game_end:
                    _archive_locked(st, root, cur, now, "ended", pushes)
                    root["current"] = None
                    root["updated_ts"] = int(now)
                    st.save()
                    changed = True
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# task hooks (daily.add_progress + barrack training)
# ---------------------------------------------------------------------------

def _add_task_progress(st, task_type: int, amount: int, now: int | None,
                       source: str) -> bool:
    amount = _int(amount)
    if amount <= 0 or not _natural(st.data):
        return False
    now = _now() if now is None else int(now)
    with st.lock:
        if not _eligible(st.data, now):
            return False
        sch = schedule(st.data, now)
        if not sch.get("active"):
            return False
        cur, ch, _events = _ensure_locked(st, sch, now)
        changed = ch
        details = []
        for task in _tasks():
            if _int(task.get("task_type")) != int(task_type):
                continue
            tid = _int(task.get("id"))
            key = str(tid)
            if (cur.get("task_finishs") or {}).get(key):
                continue
            old = _int((cur.get("task_progress") or {}).get(key), 0)
            num = max(1, _int(task.get("num"), 1))
            new = min(num, old + amount)
            if new > old:
                cur.setdefault("task_progress", {})[key] = new
                cur.setdefault("pending_task_updates", {})[key] = new
                details.append({"task_id": tid, "before": old, "after": new, "num": num})
                changed = True
        if details:
            cur["updated_ts"] = int(now)
            _ensure_root(st.data)["updated_ts"] = int(now)
            st.audit("magic_potion_task_progress", category="event",
                     after={"tasks": details},
                     detail={"activity_id": _int(cur.get("id")),
                             "task_type": int(task_type), "amount": int(amount),
                             "source": str(source)})
        if changed:
            st.save()
        return bool(details)


def on_progress(st, hook: str, amount: int, now: int | None = None) -> bool:
    """daily.add_progress fan-out: defeat_polar_terror -> 160,
    alliance_donate -> 120."""
    ty = HOOK_TYPES.get(str(hook or ""))
    if not ty:
        return False
    return _add_task_progress(st, ty, amount, now, "daily:" + str(hook))


def on_troops_trained(st, sid: int, count: int, from_sid: int = 0,
                      now: int | None = None) -> bool:
    """Barrack training/promotion completion -> task type 158 troop power."""
    count = _int(count)
    sid_i, from_i = _int(sid), _int(from_sid)
    if count <= 0 or sid_i <= 0 or not _natural(st.data):
        return False
    power = config().get("troop_power") or {}
    p_new = _int(power.get(str(sid_i)))
    p_old = _int(power.get(str(from_i))) if from_i else 0
    delta = ((p_new - p_old) if from_i else p_new) * count
    if delta <= 0:
        return False
    return _add_task_progress(st, 158, delta, now, "troop_power:%d" % sid_i)


# ---------------------------------------------------------------------------
# levels / helpers
# ---------------------------------------------------------------------------

def _shuffle(rng: random.Random, arr: list) -> None:
    for i in range(len(arr) - 1, 0, -1):
        j = rng.randrange(i + 1)
        arr[i], arr[j] = arr[j], arr[i]


def _generate_level_locked(cur: dict, level_id: int) -> None:
    """Create init_data (platform colors) and hidden target permutation."""
    n = _bottle_count(level_id)
    colors = list(_RNG.sample([1, 2, 3, 4, 5, 6], n))
    target = list(colors)
    if n > 1:
        for _ in range(16):
            _shuffle(_RNG, target)
            if target != colors:
                break
        else:
            target = colors[1:] + colors[:1]
    cur["init_data"] = [int(x) for x in colors]
    cur["target"] = [int(x) for x in target]
    cur["rounds"] = []


def _has_puzzle(cur: dict) -> bool:
    return bool(isinstance(cur.get("init_data"), list) and cur.get("init_data")
                and isinstance(cur.get("target"), list) and len(cur.get("target") or []) == len(cur.get("init_data") or []))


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
    aid = _int(cur.get("id"), ACTIVITY_ID)
    mul = _int(req.get("mul"), 1)
    if mul <= 0:
        mul = 1
    level = _int(cur.get("level_id"), 1)
    special = level >= _special_start()
    cold = _int(cur.get("level_mul"), 0)
    created = False
    if not special:
        if mul != 1:
            return ok(code=E_NOT_SPECIAL), False, []
        if cold <= 0 or not _has_puzzle(cur):
            try:
                _generate_level_locked(cur, level)
            except Exception as e:  # noqa: BLE001
                try:
                    st.audit("magic_potion_init_error", category="event", result="error",
                             detail={"activity_id": aid, "level_id": level, "error": repr(e)})
                except Exception:  # noqa: BLE001
                    pass
                return ok(code=E_INIT), False, []
            cur["level_mul"] = 1
            created = True
    else:
        mults = _multipliers()
        conds = _multiplier_conditions()
        if mul not in mults:
            return ok(code=E_MUL), False, []
        if cold > 0:
            if mul != cold:
                return ok(code=E_MUL), False, []
            if not _has_puzzle(cur):
                try:
                    _generate_level_locked(cur, level)
                except Exception:  # noqa: BLE001
                    return ok(code=E_INIT), False, []
                cur["level_mul"] = mul
                created = True
            # else resume existing special order
        else:
            idx = mults.index(mul)
            need = conds[idx] if idx < len(conds) else 0
            have = _int(st.item_count(_item_id()))
            if have < need:
                return ok(code=E_ITEM), False, []
            try:
                _generate_level_locked(cur, level)
            except Exception:  # noqa: BLE001
                return ok(code=E_INIT), False, []
            cur["level_mul"] = mul
            created = True
    if created:
        st.audit("magic_potion_start", category="event",
                 after={"level_id": level, "level_mul": _int(cur.get("level_mul")),
                        "special": bool(special)},
                 detail={"activity_id": aid, "level_id": level, "mul": mul,
                         "special": bool(special),
                         "bottle_count": len(cur.get("init_data") or []),
                         "vivid_jam": _int(st.item_count(_item_id()))})
    return ok(code=0, level=_level_payload(cur)), bool(created), []


def _submit_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"), ACTIVITY_ID)
    mul = _int(cur.get("level_mul"), 0)
    level_id = _int(cur.get("level_id"), 1)
    if mul <= 0 or not _has_puzzle(cur):
        return ok(code=E_NOT_START), False, []
    init_data = [_int(x) for x in (cur.get("init_data") or [])]
    target = [_int(x) for x in (cur.get("target") or [])]
    n = len(init_data)
    raw_seq = req.get("seq")
    seq = [_int(x, -1) for x in raw_seq] if isinstance(raw_seq, list) else []
    if len(seq) != n:
        return ok(code=E_SEQ_LEN), False, []
    if sorted(seq) != list(range(1, n + 1)):
        return ok(code=E_SEQ), False, []
    rounds = cur.get("rounds") or []
    last = _last_posmap(cur)
    locked: dict[int, int] = {}
    for slot_s, pair in last.items():
        if isinstance(pair, (list, tuple)) and len(pair) >= 2 and _int(pair[1]) == 1:
            locked[_int(slot_s)] = _int(pair[0])
    if len(locked) >= n:
        return ok(code=E_SEQ), False, []
    for slot, src in locked.items():
        if slot < 1 or slot > n or seq[slot - 1] != src:
            return ok(code=E_RIGHT_POS), False, []
    # repeating a color already marked incorrect at a slot is not allowed
    for rnd in rounds:
        pm = rnd.get("position_data") if isinstance(rnd, dict) else None
        if not isinstance(pm, dict):
            continue
        for slot_s, pair in pm.items():
            if not (isinstance(pair, (list, tuple)) and len(pair) >= 2):
                continue
            if _int(pair[1]) != 0:
                continue
            slot = _int(slot_s)
            prev_src = _int(pair[0])
            if slot < 1 or slot > n or prev_src < 1 or prev_src > n:
                continue
            wrong_color = init_data[prev_src - 1]
            cand = seq[slot - 1]
            if init_data[cand - 1] == wrong_color:
                return ok(code=E_SEQ), False, []
    new_placements = n - len(locked)
    cost = new_placements * mul
    if cost <= 0:
        return ok(code=E_SEQ), False, []
    item = _item_id()
    have = _int(st.item_count(item))
    if have < cost:
        return ok(code=E_ITEM), False, []
    before = {"level_id": level_id, "level_mul": mul,
              "process_val": _int(cur.get("process_val")),
              "rounds": len(rounds), "vivid_jam": have,
              "locked": len(locked)}
    comp = _int(cur.get("cost_group"), 1)
    lg = _int(cur.get("level_group"), 1)
    st.add_item(item, -cost)
    pushes.append(("notify_backpack_update",
                   {"type": "del", "data": [{"id": item, "count": int(cost)}]}))
    result_map: dict[str, list[int]] = {}
    correct_n = 0
    for slot in range(1, n + 1):
        src = seq[slot - 1]
        ok_flag = 1 if init_data[src - 1] == target[slot - 1] else 0
        result_map[str(slot)] = [int(src), int(ok_flag)]
        correct_n += ok_flag
    round_id = len(rounds) + 1
    rounds.append({"round_id": int(round_id), "position_data": result_map})
    cur["rounds"] = rounds
    cur["process_val"] = _int(cur.get("process_val")) + cost
    all_ok = correct_n == n
    result_struct = {"round_id": int(round_id),
                     "position_data": _position_pairs(result_map)}
    next_payload = None
    reward_kv: list = []
    reward_amount = 0
    next_level_id = level_id
    if all_ok:
        reward_mult = mul
        reward_amount = _level_reward(lg, level_id) * reward_mult
        kv, res_add, bag_add = _grant_locked(
            st, [[_currency_id(), reward_amount]], "magic_potion_level_reward", pushes)
        reward_kv = kv
        cur["levels_cleared"] = _int(cur.get("levels_cleared")) + 1
        if level_id >= _special_start():
            cur["special_clears"] = _int(cur.get("special_clears")) + 1
        next_level_id = level_id + 1
        next_payload = None
        if next_level_id >= _special_start():
            cur["level_id"] = next_level_id
            cur["level_mul"] = 0
            cur["init_data"] = None
            cur["target"] = None
            cur["rounds"] = []
        else:
            cur["level_id"] = next_level_id
            cur["level_mul"] = 1
            _generate_level_locked(cur, next_level_id)
            next_payload = _level_payload(cur)
        claim = {"type": "level_reward", "level_id": level_id,
                 "reward_level": min(level_id, _special_start()),
                 "multiplier": reward_mult, "reward_amount": reward_amount,
                 "rewards": reward_kv, "ts": int(now)}
        _append_log(cur.setdefault("claims", []), claim)
    after = {"level_id": _int(cur.get("level_id"), 1),
             "level_mul": _int(cur.get("level_mul")),
             "process_val": _int(cur.get("process_val")),
             "rounds": len(cur.get("rounds") or []),
             "vivid_jam": _int(st.item_count(item)),
             "locked": len(locked)}
    st.audit("magic_potion_submit", category="event",
             before=before, after=after,
             detail={"activity_id": aid, "level_id": level_id,
                     "level_mul": mul, "round_id": round_id,
                     "seq": seq, "correct": correct_n, "completed": bool(all_ok),
                     "next_level_id": next_level_id,
                     "cost": int(cost), "cost_item": item,
                     "new_placements": int(new_placements),
                     "process_val": _int(cur.get("process_val")),
                     "reward_amount": int(reward_amount),
                     "rewards": reward_kv,
                     "target": target, "init_data": init_data,
                     "result": _position_pairs(result_map),
                     "ledger_reason": "magic_potion_level_reward" if all_ok else ""})
    resp = {"code": 0, "result": result_struct,
            "process_val": _int(cur.get("process_val"))}
    if next_payload is not None:
        resp["next_level"] = next_payload
    return resp, True, []


def _give_up_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"), ACTIVITY_ID)
    level_id = _int(cur.get("level_id"), 1)
    if level_id < _special_start():
        return ok(code=E_NOT_SPECIAL), False, []
    mul = _int(cur.get("level_mul"), 0)
    if mul <= 0:
        return ok(code=E_NOT_START), False, []
    before = {"level_id": level_id, "level_mul": mul,
              "rounds": len(cur.get("rounds") or []),
              "process_val": _int(cur.get("process_val"))}
    cur["level_mul"] = 0
    cur["init_data"] = None
    cur["target"] = None
    cur["rounds"] = []
    st.audit("magic_potion_give_up", category="event",
             before=before,
             after={"level_id": level_id, "level_mul": 0, "rounds": 0,
                    "process_val": _int(cur.get("process_val"))},
             detail={"activity_id": aid, "level_id": level_id,
                     "level_mul_before": mul,
                     "process_val": _int(cur.get("process_val")),
                     "refunded": False})
    return ok(code=0), True, []


def _task_reward_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"), ACTIVITY_ID)
    tid = _int(req.get("task_id"))
    task = _task(tid)
    if not task:
        return ok(code=E_COND), False, []
    key = str(tid)
    if (cur.get("task_finishs") or {}).get(key):
        return ok(code=E_COND), False, []
    num = max(1, _int(task.get("num"), 1))
    prog = _int((cur.get("task_progress") or {}).get(key), 0)
    if prog < num:
        return ok(code=E_COND), False, []
    pairs = [[_int(p[0]), _int(p[1])] for p in ([task.get("reward")] if task.get("reward") else [])]
    before = {"task_id": tid, "progress": prog, "num": num, "claimed": False,
              "vivid_jam": _int(st.item_count(_item_id()))}
    kv, res_add, bag_add = _grant_locked(st, pairs, "magic_potion_task_reward", pushes)
    cur.setdefault("task_finishs", {})[key] = True
    cur.setdefault("task_progress", {})[key] = num
    (cur.get("pending_task_updates") or {}).pop(key, None)
    claim = {"type": "task_reward", "task_id": tid, "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("magic_potion_task_reward", category="event",
             before=before,
             after={"task_id": tid, "progress": num, "claimed": True,
                    "vivid_jam": _int(st.item_count(_item_id()))},
             detail={"activity_id": aid, "task_id": tid,
                     "task_type": _int(task.get("task_type")), "num": num,
                     "reward_pairs": pairs, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "magic_potion_task_reward"})
    return ok(code=0), True, []


def _process_reward_fn(st, cur, now, req, pushes):
    aid = _int(cur.get("id"), ACTIVITY_ID)
    group = _int(cur.get("cost_group"), 1)
    process = _int(req.get("process"))
    row = _process_row(group, process)
    if not row:
        return ok(code=E_PROCESS_NOT_FOUND), False, []
    key = str(process)
    pr = cur.setdefault("process_rewarded", {})
    if pr.get(key):
        return ok(code=E_PROCESS_CLAIMED), False, []
    pv = _int(cur.get("process_val"))
    if pv < process:
        return ok(code=E_PROCESS_VAL), False, []
    rw = row.get("reward") or []
    pairs = [[_int(rw[0]), _int(rw[1])]] if len(rw) >= 2 else []
    before = {"process": process, "process_val": pv, "claimed": False,
              "cost_group": group}
    kv, res_add, bag_add = _grant_locked(
        st, pairs, "magic_potion_process_reward", pushes)
    pr[key] = True
    claim = {"type": "process_reward", "process": process,
             "rewards": kv, "ts": int(now)}
    _append_log(cur.setdefault("claims", []), claim)
    st.audit("magic_potion_process_reward", category="event",
             before=before,
             after={"process": process, "process_val": pv, "claimed": True,
                    "process_rewarded": sorted(_int(k) for k, v in pr.items() if v)},
             detail={"activity_id": aid, "group": group, "process": process,
                     "reward_pairs": pairs, "rewards": kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "ledger_reason": "magic_potion_process_reward"})
    return ok(code=0), True, []


def _run(srv, conn, name: str, req, fn, allow_grace: bool = False):
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        aid = _int(req.get("id"))
        if aid != ACTIVITY_ID:
            return ok(code=E_NOT_EXIST)
        sch = schedule(data, now)
        if not sch.get("active"):
            if sch.get("grace") and allow_grace:
                if not _eligible(data, now):
                    return ok(code=E_NOT_UNLOCK)
                root = _root(data)
                cur = root.get("current") if root else None
                if not _matches(cur, sch):
                    return ok(code=E_OUT_OF_TIME)
                resp, mutated, extra = fn(st, cur, now, req, pushes)
                if extra:
                    pushes.extend(extra)
                if mutated:
                    cur["updated_ts"] = int(now)
                    _ensure_root(data)["updated_ts"] = int(now)
                    st.save()
                _emit(srv, conn, pushes)
                return resp
            start_ts = _int(sch.get("start_ts"))
            if start_ts and int(now) < start_ts:
                return ok(code=E_NOT_UNLOCK if _furnace_level(data) < _min_furnace() else E_NOT_OPEN)
            return ok(code=E_OUT_OF_TIME)
        if not _eligible(data, now):
            return ok(code=E_NOT_UNLOCK)
        cur, ch, events = _ensure_locked(st, sch, now)
        if events:
            pushes.extend(events)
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
        if _natural(data):
            return _run(srv, conn, name, req, fn, allow_grace=allow_grace)
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev else ok(code=E_NOT_OPEN)
    _h.__name__ = "h_" + name[len("req_magic_potion_"):]
    return _h


h_start = features.handler("req_magic_potion_start")(
    _handler_for("req_magic_potion_start", _start_fn))
h_submit = features.handler("req_magic_potion_submit")(
    _handler_for("req_magic_potion_submit", _submit_fn, allow_grace=True))
h_task_reward = features.handler("req_magic_potion_task_reward")(
    _handler_for("req_magic_potion_task_reward", _task_reward_fn))
h_process_reward = features.handler("req_magic_potion_process_reward")(
    _handler_for("req_magic_potion_process_reward", _process_reward_fn))
h_give_up = features.handler("req_magic_potion_give_up")(
    _handler_for("req_magic_potion_give_up", _give_up_fn, allow_grace=True))
