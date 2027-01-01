"""Polar Expedition ("Journey of Light", activity 2937001, type 2937).

Config: tools/polar_expedition_config.json (gen_polar_expedition_config.py)
from client v1.35.46:
  * activity_prefab[2937001]: duration [432000, 86400] = 5 days exploration +
    1 day treasure collection; name polarExpedition_title_01
  * polar_expedition_config[2937001]: speedup_item 700020 ("Pocket Watch"),
    speedup_time 3600, queue_gift 3001951, gift_free [700020, 1], mail 10241,
    mail_recyle 10242
  * polar_expedition_queue (4 teams): team 1 auto/free (type 1 NoCost);
    team 2 costs 2000 diamonds; team 3 costs 10000 diamonds; team 4 is the
    real-money queue_gift pack (no game protocol -> 3503); expedition_time
    28800 s (8 h) for every team
  * polar_expedition_reward_box (6 groups by server open day): [0,49],
    [50,154], [155,224], [225,322], [323,448], [449,99999]; flight drop
    801207 (90% chest 700016 Common, 10% chest 700017 Premium)
  * polar_expedition_gift (5 gift groups by server day): [0,154], [155,224],
    [225,322], [323,448], [449,99999]; queue_gift per group
  * polar_expedition_chest_reward: 6 groups x chests 700016..700019 (group 6
    has no 700019); rewards 100003/500230/200102, 100003/500231/200103,
    500220/510001/200103 and 500220x10/510001x10/200103x10; combines:
    3x 700016 -> drop 801205 -> 700017 x1; 3x 700017 -> drop 801206 ->
    700018 x1 (7500) or 700019 x1 (2500)
  * polar_expedition_times_reward: 6 groups x 14 milestones
    3/10/20/30/50/70/100/150/200/270/420/570/720/900 completed expeditions

Protocol (PolarExpeditionCtrl / ExploreSubView / BoxSubView, tags 20301..20310,
notifies 20311/20312):
  notify_polar_expedition_info {info pe_act_info}
  notify_polar_expedition_update {team_info pe_team_info}
  pe_act_info: id, start_ts, end_ts, serial_no, stage (2 explore, 3 collect),
    num (completed expeditions), receive_set map times->bool, team_infos,
    group (reward_box 1..6), daily_reward_ts, cur_stage_end_ts, gift_group
  pe_team_info: id, state 0 Normal / 1 Exploring / 2 CanReceive, end_ts,
    item_map chest -> count
  req_polar_expedition_unlock {id, team_id} -> {code}
  req_polar_expedition_start {id, team_id} -> {code, team_info}
  req_polar_expedition_start_all {id, auto} -> {code, team_infos}
  req_polar_expedition_speed_up {id, team_id, num} -> {code, team_info, num}
  req_polar_expedition_speed_up_all {id, auto} -> {code, team_infos, num}
  req_polar_expedition_get_chest {id, team_id} -> {code}
  req_polar_expedition_get_all_chest {id, auto} -> {code, team_infos}
  req_polar_expedition_get_times_reward {id, times} -> {code}
  req_polar_expedition_merge_chest {id, item_id, num} -> {code, items[]}
  req_polar_expedition_get_daily_reward {id} -> {code}

  Client error codes: 16651 conf_not_exist, 16652 unlocked, 16653 prev_locked,
  16654 locked, 16655 not_idle, 16656 not_working, 16657 not_finish,
  16658 times_not_enough, 16659 not_enough_combine_fail, 16660
  receive_same_day, 16661 received, 16662 stage_err, 16663 speed_up_finish;
  51 item not enough, 3503 invalid / real-money team 4 unavailable.

State data["polar_expedition"] = {serial_no, start, end, stage, group,
  gift_group, num, teams: {id: {id,state,end_ts,item_map}}, receive_set:{times:true},
  daily_reward_ts, settled}.
  Team 1 is auto-unlocked in every new cycle (client UI has no NoCost click
  branch).  Flights start only in exploration stage 2; completion (tick) rolls
  a Radiance chest into item_map and sets state CanReceive + increments num;
  get_chest/get_all_chest move those chest items to the backpack via
  experts._grant_pairs.  Treasure chests 700016..700019 are opened by the
  generic req_use_item flow (features_gameplay.h_use_item delegates natural
  polar chest ids to open_chest) using the active group's chest_reward.
  merge_chest consumes 3x source chests per craft and rolls drop 801205/801206.
  Daily free reward grants [700020,1] once per UTC day during stage 2.
  At event end (tick after end_ts) _settle auto-opens all remaining Radiance
  chest items in the backpack, unclaimed team item_maps and in-flight teams
  with the cycle's group rewards (audit polar_expedition_settle); Pocket
  Watches stay in the backpack for future runs.

Schedule is ESTIMATED (the client config has no calendar anchor; guides call
it irregular): 60-day cycle anchored at server open day 7 -> explore 5 days
(stage 2) + collect 1 day (stage 3) + 54-day gap.  Fresh accounts (day 1) and
all existing tests outside days 7..12 / 67..72 / ... get no extra init push.
Legacy fixtures (no natural_start) delegate each request to its previously
captured handler: the 5 non-reward requests go to features_more generic,
while get_chest/get_all_chest/get_times_reward/merge_chest/get_daily_reward
were overridden by legacy_cleanup to 3503 and that behaviour is preserved.
Legacy accounts receive no polar init push.
"""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

E_ITEM = 51
E_COND = 3503
E_CONF = 16651
E_UNLOCKED = 16652
E_PREV = 16653
E_LOCKED = 16654
E_NOT_IDLE = 16655
E_NOT_WORKING = 16656
E_NOT_FINISH = 16657
E_TIMES = 16658
E_COMBINE = 16659
E_SAME_DAY = 16660
E_RECEIVED = 16661
E_STAGE = 16662
E_SPEEDUP_FINISH = 16663

REQ_NAMES = (
    "req_polar_expedition_unlock",
    "req_polar_expedition_start",
    "req_polar_expedition_start_all",
    "req_polar_expedition_speed_up",
    "req_polar_expedition_speed_up_all",
    "req_polar_expedition_get_chest",
    "req_polar_expedition_get_all_chest",
    "req_polar_expedition_get_times_reward",
    "req_polar_expedition_merge_chest",
    "req_polar_expedition_get_daily_reward",
)
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_RNG = random.Random()


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "polar_expedition_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _now() -> int:
    return int(time.time())


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


# ---------------------------------------------------------------------------
# schedule / group selection
# ---------------------------------------------------------------------------

def activity_cycle(data: dict, now: int | None = None) -> dict | None:
    """Active Polar Expedition cycle (open 5-day explore + 1-day collect) or
    None before the anchor / in the gap."""
    now = _now() if now is None else int(now)
    if event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        explore_end = end - 86400
        return {
            "id": _int((config().get("activity") or {}).get("id"), 2937001),
            "serial_no": 1, "start": int(start), "end": int(end),
            "explore_end": int(explore_end), "stage": 2,
            "stage_ts": [int(start), int(explore_end), int(end)],
            "cur_stage_end_ts": int(explore_end),
        }
    sch = config()["schedule"]
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or int(now)
    open_mid = created - (created % 86400)
    anchor = open_mid + (_int(sch.get("anchor_day"), 7) - 1) * 86400
    if now < anchor:
        return None
    cycle = max(1, _int(sch.get("cycle_days"), 60)) * 86400
    explore = max(1, _int(sch.get("explore_seconds"), 432000))
    collect = max(0, _int(sch.get("collect_seconds"), 86400))
    end_span = explore + collect
    idx = (now - anchor) // cycle
    start = anchor + idx * cycle
    off = now - start
    if off >= end_span:
        return None
    explore_end = start + explore
    end = explore_end + collect
    stage = 2 if now < explore_end else 3
    return {
        "id": _int((config().get("activity") or {}).get("id"), 2937001),
        "serial_no": int(idx) + 1,
        "start": int(start), "end": int(end),
        "explore_end": int(explore_end), "stage": int(stage),
        "stage_ts": [int(start), int(explore_end), int(end)],
        "cur_stage_end_ts": int(explore_end if stage == 2 else end),
    }


def _server_day(data: dict, ts: int) -> int:
    import unlock_module
    return unlock_module.server_day(data, int(ts))


def _day_in(cond, day: int) -> bool:
    if not cond:
        return False
    return len(cond) >= 3 and _int(cond[0]) == 2 and _int(cond[1]) <= day <= _int(cond[2])


def group_for_day(data: dict, day: int) -> tuple[int, int]:
    """(reward group 1..6, gift group 1..5) for a server open day."""
    cfg = config()
    group = 1
    for r in cfg.get("reward_boxes") or []:
        if _day_in(r.get("condition"), day):
            group = _int(r.get("reward_box"), 1)
            break
    gift = 1
    for r in cfg.get("gifts") or []:
        if _day_in(r.get("condition"), day):
            gift = _int(r.get("gift_group"), 1)
            break
    return group, gift


def group_for_cycle(data: dict, cyc: dict) -> tuple[int, int]:
    return group_for_day(data, _server_day(data, cyc["start"]))


def current_group(data: dict, now: int | None = None) -> tuple[int, int]:
    now = _now() if now is None else int(now)
    return group_for_day(data, _server_day(data, now))


# ---------------------------------------------------------------------------
# drop rolls
# ---------------------------------------------------------------------------

def _roll_drop(drop_id: int, rng: random.Random | None = None):
    """Weighted roll -> (item_id, count)."""
    rates = (config().get("drops") or {}).get(str(int(drop_id))) or []
    total = sum(_int(r[2]) for r in rates if _int(r[2]) > 0)
    if not rates or total <= 0:
        return 0, 0
    rng = rng or _RNG
    roll = rng.random() * total
    acc = 0
    for iid, cnt, w in rates:
        w = _int(w)
        if w <= 0:
            continue
        acc += w
        if roll < acc:
            return _int(iid), max(1, _int(cnt, 1))
    iid, cnt, _w = rates[-1]
    return _int(iid), max(1, _int(cnt, 1))


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _new_state(data: dict, cyc: dict) -> dict:
    group, gift = group_for_cycle(data, cyc)
    return {
        "serial_no": cyc["serial_no"], "start": cyc["start"], "end": cyc["end"],
        "stage": cyc["stage"], "group": group, "gift_group": gift,
        "num": 0,
        "teams": {"1": {"id": 1, "state": 0, "end_ts": 0, "item_map": {}}},
        "receive_set": {}, "daily_reward_ts": 0, "settled": False,
    }


def _peek(data: dict, cyc: dict) -> dict | None:
    s = data.get("polar_expedition")
    if not isinstance(s, dict):
        return None
    if _int(s.get("serial_no")) != cyc["serial_no"] or _int(s.get("start")) != cyc["start"]:
        return None
    return s


def _normalise_state(s: dict) -> dict:
    if not isinstance(s.get("teams"), dict):
        s["teams"] = {}
    for tid in [1, 2, 3, 4]:
        if str(tid) in s["teams"] and isinstance(s["teams"][str(tid)], dict):
            t = s["teams"][str(tid)]
            t["id"] = tid
            t["state"] = _int(t.get("state"))
            t["end_ts"] = _int(t.get("end_ts"))
            if not isinstance(t.get("item_map"), dict):
                t["item_map"] = {}
    if "1" not in s["teams"]:
        s["teams"]["1"] = {"id": 1, "state": 0, "end_ts": 0, "item_map": {}}
    if not isinstance(s.get("receive_set"), dict):
        s["receive_set"] = {}
    s["num"] = _int(s.get("num"))
    s["stage"] = _int(s.get("stage"), 2)
    s["group"] = _int(s.get("group"), 1)
    s["gift_group"] = _int(s.get("gift_group"), 1)
    s["daily_reward_ts"] = _int(s.get("daily_reward_ts"))
    s["settled"] = bool(s.get("settled"))
    return s


def _ensure_locked(st, cyc: dict) -> tuple[dict, bool]:
    data = st.data
    s = _peek(data, cyc)
    if s is None:
        s = _new_state(data, cyc)
        data["polar_expedition"] = s
        st.save()
        return s, True
    return _normalise_state(s), False


def ensure_state(st, cyc: dict) -> dict:
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        return s


def _flight_drop(s: dict) -> int:
    gid = _int(s.get("group"), 1)
    for r in config().get("reward_boxes") or []:
        if _int(r.get("reward_box")) == gid:
            return _int(r.get("expedition_reward"), 801207)
    return 801207


def _queue_cfg(team_id: int) -> dict | None:
    for q in config().get("queue") or []:
        if _int(q.get("team_id")) == team_id:
            return q
    return None


def _team_payload(team: dict) -> dict:
    stt = _int(team.get("state"))
    imap = team.get("item_map") or {}
    rows = []
    if stt == 2:
        rows = [{"k": _int(k), "v": _int(v)} for k, v in sorted(imap.items(), key=lambda kv: _int(kv[0]))
                if _int(v) > 0]
    return {"id": _int(team.get("id")), "state": stt,
            "end_ts": _int(team.get("end_ts")) if stt == 1 else 0,
            "item_map": rows}


def _act_payload(data: dict, now: int, cyc: dict | None = None, s: dict | None = None) -> dict | None:
    cyc = cyc or activity_cycle(data, now)
    if not cyc:
        return None
    if s is None:
        s = _peek(data, cyc)
        if s is None:
            s = _new_state(data, cyc)
        else:
            s = _normalise_state(s)
    teams = []
    for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
        t = (s.get("teams") or {}).get(str(tid))
        if isinstance(t, dict):
            t["id"] = tid
            teams.append(_team_payload(t))
    rs = s.get("receive_set") or {}
    rset = [{"k": _int(k), "v": bool(rs[k])} for k in sorted(rs.keys(), key=lambda x: _int(x))]
    return {
        "id": _int(cyc["id"]), "start_ts": cyc["start"], "end_ts": cyc["end"],
        "serial_no": cyc["serial_no"], "stage": cyc["stage"],
        "num": _int(s.get("num")), "receive_set": rset,
        "team_infos": teams, "group": _int(s.get("group"), 1),
        "daily_reward_ts": _int(s.get("daily_reward_ts")),
        "cur_stage_end_ts": cyc["cur_stage_end_ts"],
        "gift_group": _int(s.get("gift_group"), 1),
    }


def _push_info(srv, conn, data: dict, now: int, s: dict | None = None) -> None:
    pl = _act_payload(data, now, s=s)
    if pl is not None:
        push(srv, conn, "notify_polar_expedition_info", {"info": pl})


def _push_team_update(srv, conn, team: dict) -> None:
    push(srv, conn, "notify_polar_expedition_update", {"team_info": _team_payload(team)})


def _merge_adds(adds: list) -> list:
    totals: dict = {}
    order: list = []
    for a in adds or []:
        if not isinstance(a, dict):
            continue
        iid, cnt = _int(a.get("id")), _int(a.get("count"))
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": i, "count": totals[i]} for i in order]


def _push_grant(srv, conn, res_add: list, bag_add: list) -> None:
    res_add = _merge_adds(res_add)
    bag_add = _merge_adds(bag_add)
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    now = _now() if now is None else int(now)
    if not _natural(state.data):
        return []
    pl = _act_payload(state.data, now)
    if pl is None:
        return []
    return [("notify_polar_expedition_info", {"info": pl})]


# ---------------------------------------------------------------------------
# team completion / settlement / tick
# ---------------------------------------------------------------------------

def _complete_team(s: dict, tid: int, rng: random.Random | None = None) -> bool:
    t = (s.get("teams") or {}).get(str(tid))
    if not isinstance(t, dict) or _int(t.get("state")) != 1:
        return False
    chest, qty = _roll_drop(_flight_drop(s), rng or _RNG)
    if chest <= 0:
        return False
    t["state"] = 2
    t["end_ts"] = 0
    t["item_map"] = {str(chest): int(qty)}
    s["num"] = _int(s.get("num")) + 1
    return True


def _chest_cfg_for(group: int, chest_id: int) -> dict | None:
    return ((config().get("chests") or {}).get(str(group)) or {}).get(str(chest_id))


def _settle_locked(st, s: dict, now: int) -> tuple[list, list, dict]:
    """Auto-open all remaining Radiance chest items (backpack, team item_map,
    and in-flight flights) with the cycle group's chest rewards.  Caller holds
    st.lock; saves and audits; sets s['settled']=True."""
    group = _int(s.get("group"), 1)
    chest_ids = [_int(x) for x in (config().get("rules") or {}).get("chest_ids") or []]
    # complete any in-flight team first so its chest is included
    for tid in sorted(_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0):
        t = (s.get("teams") or {}).get(str(tid))
        if isinstance(t, dict) and _int(t.get("state")) == 1:
            _complete_team(s, tid)
    backpack_chests: dict[int, int] = {}
    team_chests: dict[int, int] = {}
    for cid in chest_ids:
        cnt = st.item_count(cid)
        if cnt > 0:
            backpack_chests[cid] = cnt
    for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
        t = (s.get("teams") or {}).get(str(tid))
        if not isinstance(t, dict):
            continue
        for k, v in (t.get("item_map") or {}).items():
            cid, cnt = _int(k), _int(v)
            if cnt > 0 and cid in chest_ids:
                team_chests[cid] = team_chests.get(cid, 0) + cnt
        t["state"] = 0
        t["end_ts"] = 0
        t["item_map"] = {}
    total_chests: dict[int, int] = {}
    for src in (backpack_chests, team_chests):
        for cid, cnt in src.items():
            total_chests[cid] = total_chests.get(cid, 0) + cnt
    for cid, cnt in backpack_chests.items():
        st.add_item(str(cid), -cnt)
    grant_pairs: list[list[int]] = []
    opened_rows = []
    for cid in sorted(total_chests):
        cnt = total_chests[cid]
        cfg = _chest_cfg_for(group, cid)
        if not cfg:
            continue
        opened_rows.append({"chest_id": cid, "count": cnt})
        for rid, ramt in cfg.get("reward") or []:
            grant_pairs.append([_int(rid), _int(ramt) * cnt])
    out, res_add, bag_add = experts._grant_pairs(st, grant_pairs, "polar_expedition_settle")
    s["settled"] = True
    s["settled_ts"] = int(now)
    if team_chests:
        # keep the last settled summary for audit/reference only
        s["settled_team_chests"] = {str(k): v for k, v in sorted(team_chests.items())}
    st.save()
    st.audit("polar_expedition_settle", category="polar",
             before={"serial_no": _int(s.get("serial_no")),
                     "backpack_chests": {str(k): v for k, v in sorted(backpack_chests.items())}},
             after={"settled": True, "opened": opened_rows,
                    "rewards": out, "group": group},
             detail={"team_chests": {str(k): v for k, v in sorted(team_chests.items())},
                     "group": group, "gift_group": _int(s.get("gift_group"), 1)})
    del_adds = [{"id": cid, "count": cnt} for cid, cnt in sorted(backpack_chests.items())]
    return res_add, bag_add, {"del": del_adds}


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    if not _natural(st.data):
        return False
    data = st.data
    cyc = activity_cycle(data, now)
    if cyc is not None:
        fw_info = False
        updates: list[dict] = []
        old_settle = None
        with st.lock:
            old = data.get("polar_expedition")
            s = _peek(data, cyc)
            if s is None:
                if isinstance(old, dict) and not old.get("settled"):
                    old_settle = _settle_locked(st, _normalise_state(old), now)
                s = _new_state(data, cyc)
                data["polar_expedition"] = s
                st.save()
                st.audit("polar_expedition_cycle_start", category="polar",
                         after={"serial_no": cyc["serial_no"], "start": cyc["start"],
                                "end": cyc["end"], "group": s["group"],
                                "gift_group": s["gift_group"]},
                         detail={"estimated_schedule": True, "stage_ts": cyc["stage_ts"]})
                fw_info = True
            else:
                _normalise_state(s)
                if _int(s.get("stage")) != cyc["stage"]:
                    prev = _int(s.get("stage"))
                    s["stage"] = cyc["stage"]
                    st.save()
                    st.audit("polar_expedition_stage", category="polar",
                             before={"stage": prev, "serial_no": cyc["serial_no"]},
                             after={"stage": cyc["stage"], "serial_no": cyc["serial_no"]},
                             detail={"stage_ts": cyc["stage_ts"], "cur_stage_end_ts": cyc["cur_stage_end_ts"]})
                    fw_info = True
            due = []
            for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
                t = (s.get("teams") or {}).get(str(tid))
                if isinstance(t, dict) and _int(t.get("state")) == 1 and _int(t.get("end_ts")) <= now:
                    if _complete_team(s, tid):
                        due.append(dict(t))
            if due:
                st.save()
                st.audit("polar_expedition_arrive", category="polar",
                         before={"count": len(due)},
                         after={"num": _int(s.get("num"))},
                         detail={"teams": [{"id": _int(t["id"]), "item_map": t.get("item_map")} for t in due]})
                if not fw_info:
                    updates = due
        if old_settle:
            res_add, bag_add, extra = old_settle
            if extra and extra.get("del"):
                push(srv, conn, "notify_backpack_update", {"type": "del", "data": extra["del"]})
            _push_grant(srv, conn, res_add, bag_add)
        if fw_info:
            _push_info(srv, conn, data, now, s)
        else:
            for t in updates:
                _push_team_update(srv, conn, t)
        return bool(fw_info or updates or old_settle)
    # no active cycle: settle any unsettled stored state
    s = data.get("polar_expedition")
    if isinstance(s, dict) and not s.get("settled"):
        with st.lock:
            s = _normalise_state(s)
            if s.get("settled"):
                return False
            res_add, bag_add, extra = _settle_locked(st, s, now)
        if extra and extra.get("del"):
            push(srv, conn, "notify_backpack_update", {"type": "del", "data": extra["del"]})
        _push_grant(srv, conn, res_add, bag_add)
        return True
    return False


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    orig = _ORIG.get(name)
    return orig(srv, conn, req) if orig is not None else ok()


def _begin(srv, conn, name, req):
    """Common natural/activity/id validation. Returns (st, req, now, cyc, err_resp)."""
    st = srv.state
    if not _natural(st.data):
        return st, req or {}, 0, None, _legacy(name, srv, conn, req)
    req = req or {}
    aid = _int(req.get("id"))
    if aid not in (0, 2937001):
        return st, req, 0, None, ok(code=E_CONF)
    now = _now()
    cyc = activity_cycle(st.data, now)
    if cyc is None:
        return st, req, now, None, ok(code=E_NOT_WORKING)
    return st, req, now, cyc, None


def h_unlock(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_unlock", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    team_id = _int(req.get("team_id"))
    qcfg = _queue_cfg(team_id)
    if qcfg is None:
        return ok(code=E_COND)
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        if str(team_id) in (s.get("teams") or {}):
            return ok(code=E_UNLOCKED)
        if team_id > 1 and str(team_id - 1) not in (s.get("teams") or {}):
            return ok(code=E_PREV)
        utype = _int(qcfg.get("unlock_type"))
        if utype == 1:
            cost = 0
        elif utype == 2:
            cost = _int(qcfg.get("unlock_value"))
            if cost <= 0 or st.res(101) < cost:
                return ok(code=E_ITEM)
            if not st.spend(101, cost):
                return ok(code=E_ITEM)
            st.note_resource_reason(101, "polar_expedition_unlock")
        else:
            # team 4 is the real-money queue_gift pack: no game protocol
            return ok(code=E_COND)
        team = {"id": team_id, "state": 0, "end_ts": 0, "item_map": {}}
        s.setdefault("teams", {})[str(team_id)] = team
        st.save()
        st.audit("polar_expedition_unlock", category="polar",
                 before={"teams": sorted(_int(k) for k in s["teams"])},
                 after={"team_id": team_id, "unlock_type": utype, "cost": cost},
                 detail={"serial_no": cyc["serial_no"], "diamonds": cost,
                         "unlock_value": _int(qcfg.get("unlock_value"))})
    return ok()


def h_start(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_start", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    team_id = _int(req.get("team_id"))
    qcfg = _queue_cfg(team_id)
    if qcfg is None:
        return ok(code=E_COND)
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        team = (s.get("teams") or {}).get(str(team_id))
        if not isinstance(team, dict):
            return ok(code=E_LOCKED)
        if _int(team.get("state")) != 0:
            return ok(code=E_NOT_IDLE)
        team["state"] = 1
        team["end_ts"] = int(now) + _int(qcfg.get("expedition_time"), 28800)
        team["item_map"] = {}
        st.save()
        st.audit("polar_expedition_dispatch", category="polar",
                 before={"team_id": team_id, "state": 0},
                 after={"team_id": team_id, "state": 1, "end_ts": team["end_ts"]},
                 detail={"serial_no": cyc["serial_no"],
                         "expedition_time": _int(qcfg.get("expedition_time"), 28800)})
        tp = _team_payload(team)
    return ok(team_info=tp)


def h_start_all(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_start_all", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    started = []
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
            team = s["teams"].get(str(tid))
            if not isinstance(team, dict) or _int(team.get("state")) != 0:
                continue
            qcfg = _queue_cfg(tid)
            if qcfg is None:
                continue
            team["state"] = 1
            team["end_ts"] = int(now) + _int(qcfg.get("expedition_time"), 28800)
            team["item_map"] = {}
            started.append(_team_payload(team))
        if not started:
            return ok(code=E_NOT_IDLE)
        st.save()
        st.audit("polar_expedition_dispatch_all", category="polar",
                 before={"started": 0}, after={"count": len(started)},
                 detail={"serial_no": cyc["serial_no"], "teams": [x["id"] for x in started]})
    return ok(team_infos=started)


def _watch_item() -> int:
    return _int((config().get("main") or {}).get("speedup_item"), 700020)


def _watch_time() -> int:
    return max(1, _int((config().get("main") or {}).get("speedup_time"), 3600))


def h_speed_up(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_speed_up", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    team_id = _int(req.get("team_id"))
    num = _int(req.get("num"))
    if num <= 0 or _queue_cfg(team_id) is None:
        return ok(code=E_COND)
    item = _watch_item()
    step = _watch_time()
    completed = False
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        team = (s.get("teams") or {}).get(str(team_id))
        if not isinstance(team, dict):
            return ok(code=E_LOCKED)
        if _int(team.get("state")) != 1:
            return ok(code=E_SPEEDUP_FINISH)
        if st.item_count(item) < num:
            return ok(code=E_ITEM)
        st.add_item(str(item), -num)
        team["end_ts"] = _int(team.get("end_ts")) - num * step
        if _int(team["end_ts"]) <= now:
            completed = _complete_team(s, team_id)
        st.save()
        st.audit("polar_expedition_speed_up", category="polar",
                 before={"team_id": team_id, "state": 1},
                 after={"team_id": team_id, "state": _int(team.get("state")),
                        "end_ts": _int(team.get("end_ts")), "num": _int(s.get("num"))},
                 detail={"serial_no": cyc["serial_no"], "watches": num,
                         "item": item, "time_removed": num * step, "completed": completed})
        tp = _team_payload(team)
        cur_num = _int(s.get("num"))
    push(srv, conn, "notify_backpack_update",
         {"type": "del", "data": [{"id": item, "count": num}]})
    return ok(team_info=tp, num=cur_num)


def h_speed_up_all(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_speed_up_all", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    item = _watch_item()
    step = _watch_time()
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        exploring = []
        total_watches = 0
        for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
            team = s["teams"].get(str(tid))
            if isinstance(team, dict) and _int(team.get("state")) == 1:
                remain = max(0, _int(team.get("end_ts")) - int(now))
                need = int(math.ceil(remain / float(step))) if remain > 0 else 0
                exploring.append((tid, team, need))
                total_watches += need
        if not exploring:
            return ok(code=E_SPEEDUP_FINISH)
        if total_watches > 0 and st.item_count(item) < total_watches:
            return ok(code=E_ITEM)
        if total_watches > 0:
            st.add_item(str(item), -total_watches)
        out_teams = []
        for tid, team, need in exploring:
            team["end_ts"] = _int(team.get("end_ts")) - need * step
            if _int(team["end_ts"]) <= now:
                _complete_team(s, tid)
            out_teams.append(_team_payload(team))
        st.save()
        st.audit("polar_expedition_speed_up_all", category="polar",
                 before={"exploring": len(exploring)},
                 after={"num": _int(s.get("num"))},
                 detail={"serial_no": cyc["serial_no"], "watches": total_watches,
                         "item": item, "teams": [x["id"] for x in out_teams]})
        cur_num = _int(s.get("num"))
    if total_watches > 0:
        push(srv, conn, "notify_backpack_update",
             {"type": "del", "data": [{"id": item, "count": total_watches}]})
    return ok(team_infos=out_teams, num=cur_num)


def _grant_item_map(st, item_map: dict, reason: str):
    pairs = []
    for k, v in sorted((item_map or {}).items(), key=lambda kv: _int(kv[0])):
        cid, cnt = _int(k), _int(v)
        if cid > 0 and cnt > 0:
            pairs.append([cid, cnt])
    return experts._grant_pairs(st, pairs, reason)


def h_get_chest(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_get_chest", req)
    if err is not None:
        return err
    team_id = _int(req.get("team_id"))
    if _queue_cfg(team_id) is None:
        return ok(code=E_COND)
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        team = (s.get("teams") or {}).get(str(team_id))
        if not isinstance(team, dict):
            return ok(code=E_LOCKED)
        if _int(team.get("state")) != 2:
            return ok(code=E_NOT_FINISH)
        imap = dict(team.get("item_map") or {})
        out, res_add, bag_add = _grant_item_map(st, imap, "polar_expedition_chest")
        team["state"] = 0
        team["end_ts"] = 0
        team["item_map"] = {}
        st.save()
        st.audit("polar_expedition_get_chest", category="polar",
                 before={"team_id": team_id, "state": 2, "item_map": imap},
                 after={"team_id": team_id, "state": 0},
                 detail={"serial_no": cyc["serial_no"], "rewards": out})
    _push_grant(srv, conn, res_add, bag_add)
    return ok()


def h_get_all_chest(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_get_all_chest", req)
    if err is not None:
        return err
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        done = []
        for tid in sorted((_int(k) for k in (s.get("teams") or {}).keys() if _int(k) > 0)):
            team = s["teams"].get(str(tid))
            if isinstance(team, dict) and _int(team.get("state")) == 2:
                done.append((tid, team))
        if not done:
            return ok(code=E_NOT_FINISH)
        merged: dict[str, int] = {}
        team_ids = []
        for tid, team in done:
            team_ids.append(tid)
            for k, v in (team.get("item_map") or {}).items():
                merged[str(k)] = _int(merged.get(str(k))) + _int(v)
            team["state"] = 0
            team["end_ts"] = 0
            team["item_map"] = {}
        out, res_add, bag_add = _grant_item_map(st, merged, "polar_expedition_chest")
        st.save()
        st.audit("polar_expedition_get_all_chest", category="polar",
                 before={"teams": team_ids}, after={"count": len(team_ids)},
                 detail={"serial_no": cyc["serial_no"], "item_map": merged, "rewards": out})
        team_infos = [_team_payload(s["teams"][str(tid)]) for tid in team_ids]
    _push_grant(srv, conn, res_add, bag_add)
    return ok(team_infos=team_infos)


def h_get_times_reward(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_get_times_reward", req)
    if err is not None:
        return err
    times = _int(req.get("times"))
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        group = _int(s.get("group"), 1)
        row = ((config().get("times_rewards") or {}).get(str(group)) or {}).get(str(times))
        if not isinstance(row, dict):
            return ok(code=E_CONF)
        if (s.get("receive_set") or {}).get(str(times)):
            return ok(code=E_RECEIVED)
        if _int(s.get("num")) < times:
            return ok(code=E_TIMES)
        out, res_add, bag_add = experts._grant_pairs(
            st, [[_int(a), _int(b)] for a, b in (row.get("reward") or [])],
            "polar_expedition_times")
        s.setdefault("receive_set", {})[str(times)] = True
        st.save()
        st.audit("polar_expedition_times_reward", category="polar",
                 before={"times": times, "received": False},
                 after={"times": times, "received": True, "num": _int(s.get("num"))},
                 detail={"serial_no": cyc["serial_no"], "group": group, "rewards": out})
    _push_grant(srv, conn, res_add, bag_add)
    return ok()


def h_merge_chest(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_merge_chest", req)
    if err is not None:
        return err
    item_id = _int(req.get("item_id"))
    num = _int(req.get("num"))
    if num <= 0 or item_id <= 0:
        return ok(code=E_COND)
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        group = _int(s.get("group"), 1)
        cfg = _chest_cfg_for(group, item_id)
        combine = (cfg or {}).get("combine") or []
        if not cfg or len(combine) < 2 or _int(combine[0]) <= 0 or _int(combine[1]) <= 0:
            return ok(code=E_COMBINE)
        cost = _int(combine[0])
        drop = _int(combine[1])
        need = cost * num
        have = st.item_count(item_id)
        if have < need:
            return ok(code=E_COMBINE)
        st.add_item(str(item_id), -need)
        results: dict[int, int] = {}
        for _ in range(num):
            rid, rcnt = _roll_drop(drop, _RNG)
            if rid > 0 and rcnt > 0:
                results[rid] = results.get(rid, 0) + rcnt
        out, res_add, bag_add = experts._grant_pairs(
            st, [[rid, cnt] for rid, cnt in sorted(results.items())],
            "polar_expedition_merge")
        st.save()
        st.audit("polar_expedition_merge_chest", category="polar",
                 before={"item_id": item_id, "count": have},
                 after={"item_id": item_id, "count": have - need,
                        "results": {str(k): v for k, v in sorted(results.items())}},
                 detail={"serial_no": cyc["serial_no"], "num": num, "cost": need,
                         "drop": drop, "group": group,
                         "rewards": [{"k": k, "v": v} for k, v in sorted(results.items())],
                         "out": out})
        items = [{"id": rid, "num": cnt} for rid, cnt in sorted(results.items())]
    push(srv, conn, "notify_backpack_update",
         {"type": "del", "data": [{"id": item_id, "count": need}]})
    _push_grant(srv, conn, res_add, bag_add)
    return ok(items=items)


def h_get_daily_reward(srv, conn, req):
    st, req, now, cyc, err = _begin(srv, conn, "req_polar_expedition_get_daily_reward", req)
    if err is not None:
        return err
    if cyc["stage"] != 2:
        return ok(code=E_STAGE)
    free = _ints((config().get("main") or {}).get("gift_free")) or [700020, 1]
    with st.lock:
        s, _ = _ensure_locked(st, cyc)
        last = _int(s.get("daily_reward_ts"))
        today = int(now) // 86400
        if last > 0 and last // 86400 == today:
            return ok(code=E_SAME_DAY)
        out, res_add, bag_add = experts._grant_pairs(
            st, [[_int(free[0]), _int(free[1])]], "polar_expedition_daily")
        s["daily_reward_ts"] = int(now)
        st.save()
        st.audit("polar_expedition_daily_reward", category="polar",
                 before={"daily_reward_ts": last},
                 after={"daily_reward_ts": int(now)},
                 detail={"serial_no": cyc["serial_no"], "group": _int(s.get("group"), 1),
                         "rewards": out})
    _push_grant(srv, conn, res_add, bag_add)
    return ok()


def _ints(v) -> list[int]:
    out = []
    for x in (v or []):
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            pass
    return out


# ---------------------------------------------------------------------------
# generic req_use_item hook for Radiance chests 700016..700019
# ---------------------------------------------------------------------------

def open_chest(srv, conn, req) -> dict:
    st = srv.state
    req = req or {}
    iid = _int(req.get("id"))
    cnt = max(1, _int(req.get("count"), 1))
    chest_ids = [_int(x) for x in (config().get("rules") or {}).get("chest_ids") or []]
    if iid not in chest_ids:
        return ok(code=E_CONF, result=[])
    now = _now()
    have = st.item_count(iid)
    if have <= 0:
        return ok(result=[])
    use = min(have, cnt)
    with st.lock:
        cyc = activity_cycle(st.data, now)
        s = _peek(st.data, cyc) if cyc else None
        if s is not None:
            group = _int(s.get("group"), 1)
        else:
            group, _gift = current_group(st.data, now)
        cfg = _chest_cfg_for(group, iid)
        if not cfg:
            return ok(code=E_CONF, result=[])
        st.add_item(str(iid), -use)
        pairs = [[_int(rid), _int(ramt) * use] for rid, ramt in (cfg.get("reward") or [])]
        out, res_add, bag_add = experts._grant_pairs(st, pairs, "polar_expedition_open_chest")
        st.save()
        st.audit("polar_expedition_open_chest", category="polar",
                 before={"item_id": iid, "count": have},
                 after={"item_id": iid, "count": have - use},
                 detail={"group": group, "count": use,
                         "rewards": out})
        result = [{"id": _int(x.get("k")), "count": _int(x.get("v"))} for x in out]
    push(srv, conn, "notify_backpack_update",
         {"type": "del", "data": [{"id": iid, "count": use}]})
    _push_grant(srv, conn, res_add, bag_add)
    return ok(result=result)


def install():
    mapping = {
        "req_polar_expedition_unlock": h_unlock,
        "req_polar_expedition_start": h_start,
        "req_polar_expedition_start_all": h_start_all,
        "req_polar_expedition_speed_up": h_speed_up,
        "req_polar_expedition_speed_up_all": h_speed_up_all,
        "req_polar_expedition_get_chest": h_get_chest,
        "req_polar_expedition_get_all_chest": h_get_all_chest,
        "req_polar_expedition_get_times_reward": h_get_times_reward,
        "req_polar_expedition_merge_chest": h_merge_chest,
        "req_polar_expedition_get_daily_reward": h_get_daily_reward,
    }
    for k, fn in mapping.items():
        features.HANDLERS[k] = fn


install()
