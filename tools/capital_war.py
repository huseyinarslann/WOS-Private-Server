"""Capital War (Sunfire Castle) presidency: real config-driven state.

Replaces the permissive features_war.py Capital War mocks (and the legacy
free-reward block on req_capital_war_receive_president_reward) with real
handlers backed by tools/capital_war_config.json (generated from the client
v1.35.46 chunks: capital_war_office/skill/gift/config + capital_flag +
systemconfig.capital_war).

Covered client flows (all state persists in data["capital_war"], audited):
  * president identity / kingdom info: president_info, kingdom_showinfo,
    set_kingdom_name (2 renames per term - estimated), check_name,
    set_kingdom_flag (once per term, config flag ids), set_manifesto
    (once per server day, max 300 chars, config manifesto_len).
  * president reward: receive_president_reward -> capital_war_gift[99]
    (cross 999) once per term, config reward pairs via resource ledger.
  * president gifts (bestow): req_capital_war_gift with config limits
    num=1/5/30, no self-grant (8823), same-kingdom target (8822), target
    once per term (8821), num limit (8820), records + pagination.
  * president skills: config cost/cooldown/times/cycle/param; dominance
    deducted; use_count/use_time persisted; types 1 kingdom buff (buff push),
    2 war ban (war_ban_cd), 3 random move city, 4 map search city (point),
    5 redeem (config diamonds via ledger); scheduled tasks
    (add/get/modify/cancel) executed by tick().
  * offices: appoint/dismissal (be_appointed_cd, no self-appoint, single
    office per player, valid config ids), appointment records/list, orders
    queue (modify_order ADD/DELETE/PIN/MOVE_UP + min tenure office_op_cd
    auto-appointment in tick), applications (apply/review/agree_all/
    auto_agree/get list), ban list, office mode, buff modify (change_buff_cd).
  * watch endpoints the client needs for the office UI:
    watch_capital_war_order_list -> notify_capital_war_office_watch_data,
    watch_capital_war_president_data -> notify_capital_war_president_data.

Estimated (no client config found, marked in capital_war_config.json meta):
  * dominance initial pool (client has costs only) - 250000 recommended.
  * president reward period = term (gift num=1, red point GetGiftSend==0).
  * kingdom name rename limit = 2 per term (client shows edit button while
    modify_name_count <= 1).
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import features
import live_state
from features import MOCK_UID, ok

ROOT = Path(__file__).resolve().parent.parent

E_ELECT_TIMEUP = 8801
E_ELECT_NOT_WON = 8802
E_ELECT_PRESIDENT_EXIST = 8803
E_NOT_PRESIDENT = 8804
E_APPOINT_NOT_FOUND = 8807
E_PLAYER_HOLD_OFFICE = 8808
E_BE_APPOINTED_CD = 8809
E_OFFICE_NOT_APPOINTED = 8810
E_ELECT_SAME_ALLIANCE = 8811
E_CANNOT_APPOINT_SELF = 8812
E_ELECT_MUST_LEADER = 8813
E_DOMINANCE_NOT_ENOUGH = 8815
E_USE_SKILL_COUNT_LIMIT = 8816
E_WAR_BAN_NO_TARGET = 8817
E_WAR_BAN_SAME_KINGDOM = 8818
E_GIFT_CONF = 8819
E_GIFT_NUM_LIMIT = 8820
E_GIFT_ALREADY = 8821
E_GIFT_SAME_KINGDOM = 8822
E_GIFT_SELF = 8823
E_KINGDOM_NAMED = 8824
E_KINGDOM_FLAG_SET = 8825
E_MANIFESTO_LEN = 8826
E_KINGDOM_NAME_LEN = 8827
E_KINGDOM_NAME_ILLEGAL = 8828
E_MODIFY_SAME_DAY = 8829
E_SKILL_COOLDOWN = 8830
E_MANIFESTO_NIL = 8831
E_CITY_NOT_EXIST = 8832
E_KINGDOM_NAME_NIL = 8833
E_CANNOT_DISMISS_SELF = 8835
E_PERMISSION = 8836
E_NOT_FOUND_SKILL = 8839
E_SKILL_ONLY_LOCAL = 8840
E_SKILL_ONLY_NATIVE = 8842
E_BAN_MANIFESTO = 8843
E_PRESIDENT_QUIT = 8844
E_ALREADY_APPLY = 8846
E_APPLICATION_NOT_EXIST = 8848
E_ORDER_FULL = 8849
E_ORDER_NOT_EXIST = 8850
E_ALREADY_HOLD = 8858
E_ALREADY_IN_ORDER = 8859
E_TARGET_ALREADY_ORDER = 8861
E_CHANGE_BUFF_CD = 8865
E_TARGET_ORDER_APPOINT_FAIL = 8868
E_OFFICE_ID = 8869
E_SCHEDULE_SKILL_TYPE = 8871
E_SCHEDULE_TIME = 8872
E_SCHEDULE_NOT_EXIST = 8873
E_SCHEDULE_REDUNDANT = 8874
E_SCHEDULE_TASK_TYPE = 8875
E_WAR_BAN_CD = 8878

_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((ROOT / "tools" / "capital_war_config.json").read_text("utf-8"))
    return _CFG


def _sys(key, default=0):
    v = (config().get("system") or {}).get(key, default)
    return v


def _int(v, default=0):
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _now() -> int:
    return int(time.time())


def _same_day(a: int, b: int) -> bool:
    if not a or not b:
        return False
    return time.localtime(int(a))[:3] == time.localtime(int(b))[:3]


# ---------------------------------------------------------------------------
# Natural-start Capital War calendar (real client config: systemconfig.capital_war
# + capital_war_config[1].war_fight_time).
#   first_open_day=53, first_show_day=604800 (7d lead), first_start_hour=12,
#   start_week_day=6 (Mon=1..Sun=7 -> Saturday), start_hour=12,
#   war_fight_time=18000 (5h).
# Client formulas (CapitalWarHelper):
#   open_ts  = ZeroTime(serverOpen) + first_open_day*86400
#   show_ts  = open_ts - first_show_day
#   GetAdvanceOpenTime = open_ts - now
# ZeroTime uses UTC midnight with utc_offset=0 (notify_game_init).
# Natural accounts stay idle (state 0, no president/occupation) until the first
# weekly battle window; each window runs through the existing Sunfire Castle
# world battle flow (features_live capture/finalize: winner becomes president).
# Legacy mid-game fixtures keep the previous state model untouched.
# ---------------------------------------------------------------------------

def _utc_midnight(ts: int) -> int:
    return int(ts) - (int(ts) % 86400)


def natural_timeline(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    open_day0 = _utc_midnight(created)
    first_open_day = _int(_sys("first_open_day", 53))
    show_lead = _int(_sys("first_show_day", 604800))
    open_ts = open_day0 + first_open_day * 86400
    show_ts = open_ts - show_lead
    wd = _int(_sys("start_week_day", 6))
    wd = max(1, min(7, wd))  # 1=Monday .. 7=Sunday (Python tm_wday+1)
    first_hour = _int(_sys("first_start_hour", 12))
    later_hour = _int(_sys("start_hour", 12))
    war_dur = _int((config().get("config") or {}).get("war_fight_time"), 18000) or 18000
    cur_wd = time.gmtime(open_ts).tm_wday + 1
    days = (wd - cur_wd) % 7
    first_war_ts = open_ts + days * 86400 + first_hour * 3600
    if first_war_ts < open_ts:
        first_war_ts += 7 * 86400
    round_idx = None
    round_start = None
    round_end = None
    in_war = False
    if now >= first_war_ts:
        diff = later_hour - first_hour
        if diff == 0:
            k = (now - first_war_ts) // (7 * 86400)
            rs = first_war_ts + k * 7 * 86400
        else:
            base = first_war_ts + 7 * 86400 + diff * 3600
            if now < base:
                k, rs = 0, first_war_ts
            else:
                k = 1 + (now - base) // (7 * 86400)
                rs = base + (k - 1) * 7 * 86400
        round_idx = int(k)
        round_start = int(rs)
        round_end = int(rs + war_dur)
        in_war = bool(rs <= now < round_end)
    return {
        "created": int(created), "open_day0": int(open_day0),
        "open_ts": int(open_ts), "show_ts": int(show_ts),
        "first_war_ts": int(first_war_ts), "war_duration": int(war_dur),
        "round_idx": round_idx, "round_start": round_start,
        "round_end": round_end, "in_war": in_war,
        "weekday": int(wd), "first_start_hour": int(first_hour),
        "start_hour": int(later_hour),
    }


def seed_natural_idle(data: dict) -> None:
    """Reset the legacy mid-game capital_war preset for a natural account.

    A fresh natural account has no president, no occupation and idle state 0
    until the first Saturday battle window (day 53+).  Idempotent via
    data["capital_war_natural_seed"] checked by live_state.ensure_seed.
    """
    cw = data.get("capital_war")
    if not isinstance(cw, dict):
        cw = {}
        data["capital_war"] = cw
    cw.clear()
    cw.update({
        "state": 0, "show_state": 0, "endtime": 0, "show_endtime": 0,
        "president_uid": 0, "president_name": "", "manifesto": "",
        "manifesto_ts": 0, "manifesto_like_id": 0, "dominance": 0,
        "goal_points": 0, "is_winner": False, "term": 1,
        "term_start_ts": 0, "term_end_ts": 0, "elect_endtime": 0,
        "war_log": [], "natural_war_round_ts": 0, "natural_war_round": -1,
    })
    data["capital_war_natural_seed"] = True


def natural_requests_open(data: dict, now: int | None = None) -> bool:
    """Natural Capital War requests are allowed after the activity opens and a
    real phase is active.  An admin-opened war (``capital_war.admin_open``)
    starts a genuine fight window before server day 53 for max-era accounts."""
    if not data.get("natural_start"):
        return True
    now = _now() if now is None else int(now)
    cw = data.get("capital_war") or {}
    state = _int(cw.get("state"), 0)
    if cw.get("admin_open"):
        if state == 3:
            return bool(int(cw.get("endtime") or 0) > now)
        return state in (1, 2, 4, 5)
    tl = natural_timeline(data, now)
    if now < tl["open_ts"]:
        return False
    if state == 3:
        # fight requests are only valid inside a real battle window
        return bool(tl["in_war"])
    return state in (1, 2, 4, 5)


def sync_natural_state(st, now: int | None = None) -> list:
    """Start a natural weekly Sunfire Castle battle window when due.

    Returns (event_name, payload) pushes.  features_live.tick finalizes the
    battle at endtime through the existing world battle flow (winner becomes
    president, state 4 protected).  Idempotent per round (natural_war_round_ts).
    """
    now = _now() if now is None else int(now)
    data = st.data
    if not data.get("natural_start"):
        return []
    if (data.get("capital_war") or {}).get("admin_open"):
        return []
    tl = natural_timeline(data, now)
    if not tl["in_war"] or tl["round_start"] is None:
        return []
    if now < tl["open_ts"]:
        return []
    cw = _cw(st)
    if _int(cw.get("natural_war_round_ts")) == int(tl["round_start"]):
        return []
    # Do not override an already running fight with a different window.
    if _int(cw.get("state")) == 3 and _int(cw.get("endtime")) > now:
        with st.lock:
            cw["natural_war_round_ts"] = int(tl["round_start"])
            cw["natural_war_round"] = int(tl["round_idx"])
            cw["endtime"] = int(tl["round_end"])
            cw["show_endtime"] = int(tl["round_end"])
            st.save()
        return []
    with st.lock:
        cw["state"] = 3
        cw["show_state"] = 3
        cw["endtime"] = int(tl["round_end"])
        cw["show_endtime"] = int(tl["round_end"])
        cw["term_end_ts"] = int(tl["round_end"])
        cw["is_winner"] = False
        cw["natural_war_round_ts"] = int(tl["round_start"])
        cw["natural_war_round"] = int(tl["round_idx"])
        cw["goal_points"] = 0
        cw["occupant"] = dict(live_state.ENEMY_OCCUPANT)
        cw["occupied_at"] = int(now)
        cw["war_log"] = []
        st.save()
        st.audit("capital_war_natural_start", category="capital_war", before={},
                 after={"state": 3, "round_start": int(tl["round_start"]),
                        "round_end": int(tl["round_end"]), "round": int(tl["round_idx"])},
                 detail={"open_ts": tl["open_ts"], "first_war_ts": tl["first_war_ts"],
                         "war_duration": tl["war_duration"],
                         "schedule": "Sat 12:00 UTC weekly (start_week_day=6, start_hour=12)"})
    import features_live as _fl
    return [
        ("notify_capital_war_update_state", {
            "state": 3, "endtime": int(tl["round_end"]),
            "show_state": 3, "show_endtime": int(tl["round_end"]),
            "is_first": int(tl["round_idx"]) == 0, "is_occupy": True, "group": 1}),
        ("notify_world_mapobj_update", {
            "point": {"x": _fl.CAPITAL_POINT[0], "y": _fl.CAPITAL_POINT[1]},
            "change": _fl._capital_war_obj(st, now), "kid": live_state.WORLD_KID,
            "type": 20, "lod": 0}),
        ("notify_capital_war_watch_info", _fl._capital_war_watch_info(st, now)),
    ]


def start_admin_war(st, duration: int = 18000, now: int | None = None,
                    capture_finish_sec: int = 120) -> dict:
    """Open a genuine Sunfire Castle fight window for a max-era natural account.

    The war follows the real state machine (state 3 fight -> occupant captured
    by an attack march -> timer expires -> state 4 protected, holder's leader
    becomes president with office 1).  ``admin_open`` lets natural Capital War
    requests through before server day 53; ``hold_without_retake`` disables the
    180s enemy counterattack so the capture can carry the presidency.  After
    the first capture the remaining timer is shortened to
    ``capture_finish_sec`` seconds so the term starts promptly.
    """
    now = _now() if now is None else int(now)
    duration = max(60, min(7 * 86400, int(duration or 18000)))
    with st.lock:
        cw = _cw(st)
        cw.update({
            "state": 3, "show_state": 3,
            "endtime": now + duration, "show_endtime": now + duration,
            "term_start_ts": now, "term_end_ts": now + duration,
            "is_winner": False, "is_first": False,
            "goal_points": 0, "goal_points_by_uid": {},
            "occupant": dict(live_state.ENEMY_OCCUPANT), "occupied_at": now,
            "war_log": [], "president_uid": 0, "president_name": "",
            "elected_uid": 0, "elect_endtime": 0,
            "admin_open": True, "hold_without_retake": True,
            "admin_capture_finish_sec": max(10, int(capture_finish_sec or 120)),
            "natural_war_round_ts": 0, "natural_war_round": -1,
            "appointments": {}, "applications": {}, "bids": {},
            "orders": {}, "candidates": {}, "auto_agree_map": {},
            "buffs": {}, "war_bans": {}, "schedule_tasks": {},
            "skills": {}, "skills_used": {}, "skill_records": [],
            "gifts": {"sent": {}, "uids": []}, "gift_records": [],
            "appoint_records": [], "last_office_ts": {},
            "modify_name_count": 0, "modify_name_ts": 0,
            "manifesto_like_id": 0, "buff_office": 0, "buff_ts": 0,
        })
        cw.setdefault("manifesto", "")
        cw.setdefault("term", 1)
        sync_player_office(st, cw, now)
        st.save()
        st.audit("capital_war_admin_start", category="capital_war",
                 before={"alliance": bool(st.data.get("alliance"))},
                 after={"state": 3, "endtime": cw["endtime"],
                        "occupant": cw["occupant"], "duration": duration},
                 detail={"source": "admin_actions capital-war-start",
                         "capture_finish_sec": cw["admin_capture_finish_sec"],
                         "hold_without_retake": True,
                         "president_finalize": "at endtime when our alliance holds the castle"})
        return {"state": 3, "endtime": int(cw["endtime"]),
                "occupant": dict(cw["occupant"]),
                "capture_finish_sec": int(cw["admin_capture_finish_sec"]),
                "duration": duration}


_CW_DEFAULTS = {
    "kingdom_name": "MockKingdom",
    "kingdom_flag": 1,
    "manifesto": "",
    "manifesto_ts": 0,
    "auto_agree": False,
    "auto_agree_opts": {"only_native": False, "lv_limit": 0},
    "history": [],
    "migrant_president_uid": 0,
    "my_office": 0,
    "receive_reward_ts": 0,
    "president_uid": 0,
    "president_name": "",
    "elected_uid": 0,
    "appointments": {},
    "applications": {},
    "bids": {},
    "banned": [],
    "orders": {},
    "candidates": {},
    "auto_agree_map": {},
    "dominance": 1000,
    "skills": {},
    "skills_used": {},
    "skill_records": [],
    "skill_next_id": 1,
    "gifts": {"sent": {}, "uids": []},
    "gift_records": [],
    "gift_next_id": 1,
    "buffs": {},
    "war_bans": {},
    "schedule_tasks": {},
    "next_task": 1,
    "appoint_records": [],
    "last_office_ts": {},
    "modify_name_count": 0,
    "modify_name_ts": 0,
    "manifesto_like_id": 0,
    "buff_office": 0,
    "buff_ts": 0,
    "office_mode": 0,
    "office_mode_ts": 0,
}


def _cw(st) -> dict:
    cw = st.data.setdefault("capital_war", {})
    for k, v in _CW_DEFAULTS.items():
        if k not in cw or cw[k] is None:
            cw[k] = copy.deepcopy(v)
    if not isinstance(cw.get("gifts"), dict):
        cw["gifts"] = {"sent": {}, "uids": []}
    cw["gifts"].setdefault("sent", {})
    cw["gifts"].setdefault("uids", [])
    return cw


def _appt(v):
    if isinstance(v, dict):
        uid = _int(v.get("uid"))
        if uid <= 0:
            return None
        return {"uid": uid, "time": _int(v.get("time") if v.get("time") is not None else v.get("ts"))}
    uid = _int(v)
    return {"uid": uid, "time": 0} if uid > 0 else None


def _office_cfg(office):
    return (config().get("offices") or {}).get(str(_int(office)))


def _valid_office(office, allow_president=False) -> bool:
    oc = _office_cfg(office)
    if not oc or _int(oc.get("office_type")) != 1:
        return False
    if _int(oc.get("type")) == 0 and not allow_president:
        return False
    return True


def _active_pres(st, cw, now) -> bool:
    if _int(cw.get("president_uid")) != MOCK_UID:
        return False
    if _int(cw.get("state"), 4) == 4:
        return True
    ts = _int(cw.get("term_start_ts"))
    te = _int(cw.get("term_end_ts"))
    return bool(te and ts <= now < te)


def _is_pres(st, cw, now) -> bool:
    return _active_pres(st, cw, now)


def sync_player_office(st, cw=None, now=None) -> int:
    """Sync base_info office/appoint_time/buff_office fields from cw state."""
    cw = cw if cw is not None else _cw(st)
    now = now or _now()
    prev_office = _int(st.data.get("office"))
    if _active_pres(st, cw, now):
        office = 1
        appoint_time = _int(cw.get("term_start_ts") or cw.get("elected_ts") or now)
        appointer_office = 1
        appointer_uid = MOCK_UID
    else:
        office, appoint_time, appointer_office, appointer_uid = 0, 0, 0, 0
        for k, v in (cw.get("appointments") or {}).items():
            rec = _appt(v)
            if rec and rec["uid"] == MOCK_UID:
                office = _int(k)
                appoint_time = rec["time"]
                appointer_office = 1
                appointer_uid = MOCK_UID
                break
    st.data["office"] = office
    st.data["appoint_time"] = appoint_time
    st.data["appointer_office"] = appointer_office
    st.data["appointer_uid"] = appointer_uid
    # client treats 0 as truthy and looks up GetOfficeConfig(0).attrs -> crash;
    # default active buff office is the president office 1.
    if office == 1:
        bid = _int(cw.get("buff_office"))
        st.data["buff_office"] = bid if 1 <= bid <= 7 else 1
    else:
        st.data["buff_office"] = 0
    if office == 1 and prev_office != 1:
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "president", 1, now)
        except Exception:  # noqa: BLE001
            pass
    return office


def _member(st, uid):
    uid = _int(uid)
    if uid <= 0:
        return None
    a = st.data.get("alliance") or {}
    for m in a.get("members") or []:
        if _int(m.get("uid")) == uid:
            name = str(m.get("name") or "")
            if uid == MOCK_UID:
                name = str(st.data.get("nickname") or name or "Dave")
            return {"uid": uid, "name": name, "abbr": str(a.get("abbr") or ""),
                    "aid": _int(a.get("aid")), "kid": live_state.WORLD_KID,
                    "image": _int(m.get("image"), 1) or 1}
    if uid == MOCK_UID:
        return {"uid": uid, "name": str(st.data.get("nickname") or "Dave"),
                "abbr": str(a.get("abbr") or ""), "aid": _int(a.get("aid")),
                "kid": live_state.WORLD_KID, "image": live_state.DEFAULT_IMAGE}
    for b in ((st.data.get("world") or {}).get("bot_cities") or []):
        if isinstance(b, dict) and _int(b.get("uid")) == uid:
            return {"uid": uid, "name": str(b.get("nick") or ""),
                    "abbr": str(b.get("abbr") or ""), "aid": _int(b.get("aid")),
                    "kid": live_state.WORLD_KID, "image": 1}
    return None


def _city_point(st, uid):
    uid = _int(uid)
    w = st.data.get("world") or {}
    if uid == MOCK_UID:
        pt = w.get("city_point") or {}
        return {"x": _int(pt.get("x"), 512), "y": _int(pt.get("y"), 512)}
    for b in w.get("bot_cities") or []:
        if isinstance(b, dict) and _int(b.get("uid")) == uid:
            return {"x": _int(b.get("x")), "y": _int(b.get("y"))}
    return None


def _set_city_point(st, uid, x, y):
    uid = _int(uid)
    w = st.data.setdefault("world", {})
    if uid == MOCK_UID:
        w["city_point"] = {"x": int(x), "y": int(y)}
        return True
    for b in w.get("bot_cities") or []:
        if isinstance(b, dict) and _int(b.get("uid")) == uid:
            b["x"], b["y"] = int(x), int(y)
            return True
    return False


def _pres_nick(st, cw) -> str:
    return str(cw.get("president_name") or st.data.get("nickname") or "Dave")


def _emit_grant(srv, conn, res_add, bag_add):
    if not res_add and not bag_add:
        return
    if res_add:
        features.push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        features.push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def _grant_pairs(st, pairs, reason):
    import experts
    pp = [[_int(a), _int(b)] for a, b in pairs if _int(a) > 0 and _int(b) > 0]
    if not pp:
        return [], [], []
    return experts._grant_pairs(st, pp, reason)


def _push_president(srv, conn, st, now=None):
    now = now or _now()
    features.push(srv, conn, "notify_capital_war_president_data", {
        "president_data": live_state.capital_president_data(st.data, now),
        "is_full": True,
    })


def _buff_cell(cw, buff_id):
    b = (cw.get("buffs") or {}).get(str(_int(buff_id)))
    if not isinstance(b, dict):
        return None
    return {"id": _int(buff_id),
            "value": {"value": _int(b.get("value")),
                      "starttime": _int(b.get("starttime")),
                      "endtime": _int(b.get("endtime"))}}


def _push_buff(srv, conn, cw, buff_id):
    cell = _buff_cell(cw, buff_id)
    if not cell:
        return
    features.push(srv, conn, "notify_capital_war_set_buff",
                  {"buff_map": {_int(buff_id): cell}})


def _office_watch_payload(st, office) -> dict:
    cw = _cw(st)
    rec = _appt((cw.get("appointments") or {}).get(str(office)))
    order_list = []
    for o in (cw.get("orders") or {}).get(str(office)) or []:
        if isinstance(o, dict) and _int(o.get("uid")) > 0:
            order_list.append({"uid": _int(o.get("uid")), "ts": _int(o.get("ts"))})
    out = {
        "is_full": True,
        "list": order_list,
        "office": int(office),
        "slot_map": {},
        "cur_slot": 0,
        "dismiss": False,
    }
    # Empty office: OMIT uid/appoint_ts. Lua treats 0 as truthy, so sending
    # uid=0 makes CapitalWarOfficeDetailView think an official exists and
    # index PlayerCardCtrl:GetData(0) -> nil crash. Absent fields decode nil.
    if rec:
        out["uid"] = rec["uid"]
        out["appoint_ts"] = rec["time"]
    return out


def _push_office(srv, conn, st, office):
    features.push(srv, conn, "notify_capital_war_office_watch_data",
                  _office_watch_payload(st, office))


# ---------------------------------------------------------------------------
# office helpers
# ---------------------------------------------------------------------------

def _held_office(st, cw, uid, now=None) -> int:
    uid = _int(uid)
    if not uid:
        return 0
    now = now or _now()
    if _int(cw.get("president_uid")) == uid and _active_pres(st, cw, now):
        return 1
    for k, v in (cw.get("appointments") or {}).items():
        rec = _appt(v)
        if rec and rec["uid"] == uid:
            return _int(k)
    return 0


def _office_of_uid_in_orders(cw, uid, exclude_office=None) -> int:
    uid = _int(uid)
    for k, lst in (cw.get("orders") or {}).items():
        if exclude_office is not None and _int(k) == _int(exclude_office):
            continue
        for o in lst or []:
            if isinstance(o, dict) and _int(o.get("uid")) == uid:
                return _int(k)
    return 0


def _remove_from_orders(cw, uid):
    uid = _int(uid)
    for k, lst in list((cw.get("orders") or {}).items()):
        if not isinstance(lst, list):
            continue
        lst[:] = [o for o in lst if not (isinstance(o, dict) and _int(o.get("uid")) == uid)]
        if not lst:
            cw["orders"].pop(k, None)


def _remove_applications(cw, uid):
    uid = _int(uid)
    for k, apps in list((cw.get("applications") or {}).items()):
        if isinstance(apps, dict):
            apps.pop(str(uid), None)
            if not apps:
                cw["applications"].pop(k, None)


def _record_appt(cw, office, uid, ts, end_ts=0):
    recs = cw.setdefault("appoint_records", [])
    recs.append({"office": _int(office), "uid": _int(uid), "ts": _int(ts),
                 "end_ts": _int(end_ts)})
    if len(recs) > 1000:
        del recs[:-1000]


def _end_appt_record(cw, office, uid, now):
    for r in reversed(cw.get("appoint_records") or []):
        if (isinstance(r, dict) and _int(r.get("office")) == _int(office)
                and _int(r.get("uid")) == _int(uid) and not _int(r.get("end_ts"))):
            r["end_ts"] = _int(now)
            break


def _appoint_core(st, cw, office, uid, now, ignore_self=False):
    """Validate & apply an appointment (no save/audit/push). Returns code."""
    office = _int(office)
    uid = _int(uid)
    oc = _office_cfg(office)
    if not oc or _int(oc.get("office_type")) != 1 or _int(oc.get("type")) == 0:
        return E_OFFICE_ID
    info = _member(st, uid)
    if info is None:
        return E_APPOINT_NOT_FOUND
    if not ignore_self and uid == MOCK_UID:
        return E_CANNOT_APPOINT_SELF
    held = _held_office(st, cw, uid, now)
    if held == office:
        return E_ALREADY_HOLD
    if held:
        return E_PLAYER_HOLD_OFFICE
    last = _int((cw.get("last_office_ts") or {}).get(str(uid)))
    cd = _int(_sys("be_appointed_cd", 600))
    if last and now - last < cd:
        return E_BE_APPOINTED_CD
    old = _appt((cw.get("appointments") or {}).get(str(office)))
    if old and old["uid"] != uid:
        _end_appt_record(cw, office, old["uid"], now)
    cw.setdefault("appointments", {})[str(office)] = {"uid": uid, "time": int(now)}
    cw.setdefault("last_office_ts", {})[str(uid)] = int(now)
    _record_appt(cw, office, uid, now)
    _remove_from_orders(cw, uid)
    _remove_applications(cw, uid)
    return 0


def _process_orders(st, cw, now) -> list:
    """Auto-appoint queued order candidates when the office is vacant or the
    holder's minimum tenure (config office_op_cd) elapsed."""
    changed = []
    tenure = _int(_sys("office_op_cd", 1800))
    for office_str, orders in list((cw.get("orders") or {}).items()):
        if not isinstance(orders, list) or not orders:
            cw["orders"].pop(office_str, None)
            continue
        office = _int(office_str)
        if not _valid_office(office):
            cw["orders"].pop(office_str, None)
            continue
        while True:
            cur = (cw.get("orders") or {}).get(office_str)
            if not isinstance(cur, list) or not cur:
                break
            holder = _appt((cw.get("appointments") or {}).get(office_str))
            if holder and now < holder["time"] + tenure:
                break
            nxt = cur[0] if isinstance(cur[0], dict) else {}
            uid = _int(nxt.get("uid"))
            if uid <= 0:
                cur.pop(0)
                continue
            code = _appoint_core(st, cw, office, uid, now)
            if code == 0:
                # _appoint_core already removed uid from every order list
                changed.append((office, uid))
                continue
            if code in (E_ALREADY_HOLD, E_PLAYER_HOLD_OFFICE, E_APPOINT_NOT_FOUND):
                cur.pop(0)  # invalid candidate, drop and try next
                continue
            break  # e.g. E_BE_APPOINTED_CD: retry later
        if not ((cw.get("orders") or {}).get(office_str) or []):
            cw.get("orders", {}).pop(office_str, None)
    return changed


def _apply_rows(cw, office) -> list:
    apps = (cw.get("applications") or {}).get(str(office))
    rows = []
    if isinstance(apps, dict):
        for k, v in apps.items():
            uid = _int(v.get("uid") if isinstance(v, dict) else (k if _int(k) > 0 else v))
            ts = _int(v.get("ts") if isinstance(v, dict) else 0)
            if uid > 0:
                rows.append({"uid": uid, "ts": ts})
    elif isinstance(apps, list):
        for v in apps:
            if isinstance(v, dict) and _int(v.get("uid")) > 0:
                rows.append({"uid": _int(v.get("uid")), "ts": _int(v.get("ts"))})
    rows.sort(key=lambda r: r["ts"])
    return rows


def _valid_kingdom_name(name) -> int:
    if name is None:
        return E_KINGDOM_NAME_NIL
    name = str(name)
    if not name:
        return E_KINGDOM_NAME_NIL
    lo, hi = (_sys("kingdom_name_len_range", [3, 16]) + [3, 16])[:2]
    n = len(name)
    if n < _int(lo, 3) or n > _int(hi, 16):
        return E_KINGDOM_NAME_LEN
    if name.strip() != name or any((not ch.isprintable()) for ch in name):
        return E_KINGDOM_NAME_ILLEGAL
    return 0


# ---------------------------------------------------------------------------
# skills
# ---------------------------------------------------------------------------

def _skill_cell(sid, rec) -> dict:
    return {"id": _int(sid), "value": {"use_count": _int(rec.get("use_count")),
                                       "use_time": _int(rec.get("use_time"))}}


def _perform_skill(st, cw, skill, req, now):
    """Validate + apply a skill use. Returns (code, result|None)."""
    sid = _int(skill.get("id"))
    extra = (req or {}).get("extra")
    extra = extra if isinstance(extra, dict) else {}
    target_uid = _int(extra.get("uid"))

    raw = (cw.get("skills") or {}).get(str(sid))
    rec = ({"use_count": _int(raw.get("use_count")), "use_time": _int(raw.get("use_time"))}
           if isinstance(raw, dict) else {"use_count": 0, "use_time": 0})
    if _int(skill.get("cycle"), 2) == 1 and not _same_day(rec["use_time"], now):
        rec["use_count"] = 0
    cnt = rec["use_count"]
    last_use = rec["use_time"]
    times = _int(skill.get("times"))
    if times and cnt >= times:
        return E_USE_SKILL_COUNT_LIMIT, None
    cd = _int(skill.get("cd"))
    if cd > 0 and last_use and now - last_use < cd:
        return E_SKILL_COOLDOWN, None
    cost = _int(skill.get("cost"))
    dom = _int(cw.get("dominance"))
    if cost > dom:
        return E_DOMINANCE_NOT_ENOUGH, None

    stype = _int(skill.get("type"))
    param = list(skill.get("param") or [])
    point = None
    redeem = {}
    res_add, bag_add = [], []
    target = None
    buff_id = 0
    new_buff = None

    if stype == 1:  # kingdom buff (param: attr_id, value; live seconds)
        if len(param) < 2:
            return E_NOT_FOUND_SKILL, None
        buff_id = _int(param[0])
        live = _int(skill.get("live")) or 3600
        new_buff = {"value": _int(param[1]), "starttime": int(now),
                    "endtime": int(now) + live}
    elif stype in (2, 3, 4):
        if target_uid <= 0:
            return (E_WAR_BAN_NO_TARGET if stype == 2 else E_CITY_NOT_EXIST), None
        info = _member(st, target_uid)
        if info is None:
            return (E_WAR_BAN_NO_TARGET if stype == 2 else E_CITY_NOT_EXIST), None
        pt = _city_point(st, target_uid)
        if stype == 2:  # war ban (same kingdom check: single kingdom mock)
            last_ban = _int((cw.get("war_bans") or {}).get(str(target_uid)))
            if last_ban and now - last_ban < _int(_sys("war_ban_cd", 28800)):
                return E_WAR_BAN_CD, None
            target = info
        else:
            if pt is None:
                return E_CITY_NOT_EXIST, None
            if stype == 3:  # random move city
                rng = (_int(target_uid) * 1103515245 + int(now) * 12345 + sid) & 0x7FFFFFFF
                nx = max(10, min(1010, int(pt["x"]) + (rng % 11) - 5))
                ny = max(10, min(1010, int(pt["y"]) + ((rng // 11) % 11) - 5))
                if nx == int(pt["x"]) and ny == int(pt["y"]):
                    nx = max(10, min(1010, nx + 1))
                point = {"x": nx, "y": ny}
                _set_city_point(st, target_uid, nx, ny)
            else:  # map search city -> return coordinates
                point = {"x": int(pt["x"]), "y": int(pt["y"])}
            target = info
    elif stype == 5:  # redeem: param = [item, count] * times, one per use
        idx = cnt
        if idx * 2 + 1 >= len(param):
            return E_USE_SKILL_COUNT_LIMIT, None
        rid, cntv = _int(param[idx * 2]), _int(param[idx * 2 + 1])
        if rid > 0 and cntv > 0:
            redeem = {rid: {"id": rid, "count": cntv}}
    else:
        return E_NOT_FOUND_SKILL, None

    # ---- mutation ----
    if stype == 1 and new_buff is not None:
        cw.setdefault("buffs", {})[str(buff_id)] = new_buff
    elif stype == 2 and target is not None:
        cw.setdefault("war_bans", {})[str(target_uid)] = int(now)
    if redeem:
        out, res_add, bag_add = _grant_pairs(
            st, [[k, v["count"]] for k, v in redeem.items()], "capital_war_skill_redeem")
    cw["dominance"] = dom - cost
    rec["use_count"] = cnt + 1
    rec["use_time"] = int(now)
    cw.setdefault("skills", {})[str(sid)] = rec
    cw.setdefault("skills_used", {})[str(sid)] = rec["use_count"]

    a = st.data.get("alliance") or {}
    rid = _int(cw.get("skill_next_id"), 1) or 1
    cw["skill_next_id"] = rid + 1
    row = {
        "id": rid, "abbr": str(a.get("abbr") or ""), "nickName": _pres_nick(st, cw),
        "time": int(now), "skill_id": sid,
        "redeem": redeem, "kid": live_state.WORLD_KID,
    }
    if target is not None:
        row["target"] = {"abbr": target["abbr"], "nickName": target["name"],
                         "kid": live_state.WORLD_KID}
    recs = cw.setdefault("skill_records", [])
    recs.append(row)
    if len(recs) > 300:
        del recs[:-300]
    return 0, {
        "use_count": rec["use_count"], "use_time": int(now), "point": point,
        "redeem": redeem, "target": target, "target_uid": target_uid,
        "res_add": res_add, "bag_add": bag_add, "buff_id": buff_id, "skill": skill,
    }


# ---------------------------------------------------------------------------
# handlers: identity / kingdom info
# ---------------------------------------------------------------------------

@features.handler("req_capital_war_president_info")
def h_president_info(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    occ = live_state.capital_occupant(st.data)
    uid = _int(cw.get("president_uid")) or _int(occ.get("uid"))
    info = _member(st, uid) or {}
    if uid == MOCK_UID:
        info = _member(st, MOCK_UID) or info
    return ok(uid=uid, abbr=str(info.get("abbr") if info else occ.get("abbr") or ""),
              nickName=str(cw.get("president_name") or info.get("name") or occ.get("nick") or ""),
              image=live_state.DEFAULT_IMAGE, manifesto=str(cw.get("manifesto") or ""),
              is_cross_mode=False, kid=live_state.WORLD_KID,
              aname=str(occ.get("name") or (st.data.get("alliance") or {}).get("name") or ""))


@features.handler("req_capital_war_kingdom_showinfo")
def h_kingdom_showinfo(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    a = st.data.get("alliance") or {}
    uid = _int(cw.get("president_uid"))
    info = _member(st, uid) or {}
    return ok(info={
        "name": str(cw.get("kingdom_name") or "MockKingdom"),
        "flag": _int(cw.get("kingdom_flag")),
        "abbr": str(info.get("abbr") or a.get("abbr") or ""),
        "nickName": str(cw.get("president_name") or info.get("name") or ""),
        "owner_kid": live_state.WORLD_KID, "super_count": 0,
        "server_open_time": _int(st.data.get("created")), "warzone_start_time": 0,
    })


@features.handler("req_capital_war_set_kingdom_name")
def h_set_kingdom_name(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    name = (req or {}).get("name")
    code = _valid_kingdom_name(name)
    if code:
        return ok(code=code)
    name = str(name)
    limit = _int((config().get("meta", {}).get("estimated") or {}).get("kingdom_name_rename_limit", 2), 2)
    with st.lock:
        cnt = _int(cw.get("modify_name_count"))
        if cnt >= limit:
            return ok(code=E_KINGDOM_NAMED)
        before = {"kingdom_name": cw.get("kingdom_name"), "modify_name_count": cnt}
        cw["kingdom_name"] = name
        cw["modify_name_ts"] = now
        cw["modify_name_count"] = cnt + 1
        st.save()
        st.audit("capital_war_set_kingdom_name", category="capital_war", before=before,
                 after={"kingdom_name": name, "modify_name_count": cnt + 1},
                 detail={"rename_limit": limit, "estimated_limit": True})
    _push_president(srv, conn, st, now)
    return ok()


@features.handler("req_capital_war_check_name")
def h_check_name(srv, conn, req):
    code = _valid_kingdom_name((req or {}).get("name"))
    return ok() if code == 0 else ok(code=code)


@features.handler("req_capital_war_set_kingdom_flag")
def h_set_kingdom_flag(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    flag = _int((req or {}).get("flag"))
    if str(flag) not in (config().get("flags") or {}):
        return ok(code=E_OFFICE_ID)
    with st.lock:
        if _int(cw.get("kingdom_flag")) > 0:
            return ok(code=E_KINGDOM_FLAG_SET)
        before = _int(cw.get("kingdom_flag"))
        cw["kingdom_flag"] = flag
        st.save()
        st.audit("capital_war_set_kingdom_flag", category="capital_war",
                 before={"kingdom_flag": before}, after={"kingdom_flag": flag},
                 detail={"flag_img": config()["flags"][str(flag)].get("img")})
    _push_president(srv, conn, st, now)
    return ok()


@features.handler("req_capital_war_set_manifesto")
def h_set_manifesto(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    text = (req or {}).get("manifesto")
    if text is None or str(text) == "":
        return ok(code=E_MANIFESTO_NIL)
    text = str(text)
    max_len = _int(_sys("manifesto_len", 300), 300)
    if len(text) > max_len:
        return ok(code=E_MANIFESTO_LEN)
    with st.lock:
        last = _int(cw.get("manifesto_ts"))
        if last and _same_day(last, now):
            return ok(code=E_MODIFY_SAME_DAY)
        before = {"manifesto": cw.get("manifesto"), "manifesto_ts": last}
        cw["manifesto"] = text
        cw["manifesto_ts"] = now
        like_id = 0
        cw["manifesto_like_id"] = like_id
        st.save()
        st.audit("capital_war_set_manifesto", category="capital_war", before=before,
                 after={"manifesto": text, "manifesto_ts": now, "manifesto_like_id": like_id},
                 detail={"len": len(text), "max_len": max_len})
    _push_president(srv, conn, st, now)
    return ok(modify_manifesto_ts=now, manifesto=text, manifesto_ban_ts=0,
              manifesto_like_id=like_id)


# ---------------------------------------------------------------------------
# handlers: president reward / gifts
# ---------------------------------------------------------------------------

@features.handler("req_capital_war_receive_president_reward")
def h_receive_president_reward(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    gid = 99
    gift = (config().get("gifts") or {}).get(str(gid))
    if not gift:
        return ok(code=E_GIFT_CONF)
    res_add = bag_add = []
    with st.lock:
        gifts = cw["gifts"]
        before = _int((gifts.get("sent") or {}).get(str(gid)))
        if before >= _int(gift.get("num"), 1):
            return ok(code=E_GIFT_NUM_LIMIT)
        out, res_add, bag_add = _grant_pairs(st, gift.get("reward") or [],
                                             "capital_war_president_reward")
        gifts["sent"][str(gid)] = before + 1
        uids = gifts.setdefault("uids", [])
        if MOCK_UID not in [_int(u) for u in uids]:
            uids.append(MOCK_UID)
        cw["receive_reward_ts"] = now
        st.save()
        st.audit("capital_war_president_reward", category="capital_war",
                 before={"gift_map": {str(gid): before}},
                 after={"gift_map": {str(gid): before + 1}},
                 detail={"gift_id": gid, "reward": gift.get("reward"), "grant": out,
                         "period": "term", "estimated_period": True})
    _push_president(srv, conn, st, now)
    _emit_grant(srv, conn, res_add, bag_add)
    return ok()


def _gift_record_row(st, rec, now):
    info = _member(st, _int(rec.get("uid"))) or {}
    a = st.data.get("alliance") or {}
    return {
        "id": _int(rec.get("id")), "abbr": str(a.get("abbr") or ""),
        "nickName": _pres_nick(st, _cw(st)), "time": _int(rec.get("time") or now),
        "gift_id": _int(rec.get("gift_id")),
        "target": {"abbr": str(info.get("abbr") or ""),
                   "nickName": str(info.get("name") or ""),
                   "kid": live_state.WORLD_KID},
        "kid": live_state.WORLD_KID,
    }


@features.handler("req_capital_war_gift")
def h_gift(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    gid = _int((req or {}).get("giftid"))
    gift = (config().get("gifts") or {}).get(str(gid))
    if not gift or _int(gift.get("office_type")) != 1 or gid in (99, 999):
        return ok(code=E_GIFT_CONF)
    raw_uids = (req or {}).get("uids") or []
    uids = []
    for u in raw_uids:
        uid = _int(u)
        if uid > 0 and uid not in uids:
            uids.append(uid)
    if not uids:
        return ok(fails={}, success_ids=[])

    with st.lock:
        gifts = cw["gifts"]
        sent_before = _int((gifts.get("sent") or {}).get(str(gid)))
        remaining = _int(gift.get("num"), 1) - sent_before
        gifted = {_int(u) for u in (gifts.get("uids") or [])}
        success, fails = [], {}
        for uid in uids:
            if uid == MOCK_UID:
                fails[uid] = E_GIFT_SELF
            elif _member(st, uid) is None:
                fails[uid] = E_GIFT_SAME_KINGDOM
            elif uid in gifted:
                fails[uid] = E_GIFT_ALREADY
            elif remaining <= 0:
                fails[uid] = E_GIFT_NUM_LIMIT
            else:
                remaining -= 1
                success.append(uid)
        if success:
            gifts["sent"][str(gid)] = sent_before + len(success)
            glist = gifts.setdefault("uids", [])
            for uid in success:
                glist.append(uid)
                rid = _int(cw.get("gift_next_id"), 1) or 1
                cw["gift_next_id"] = rid + 1
                cw.setdefault("gift_records", []).append({
                    "id": rid, "uid": uid, "gift_id": gid, "time": now,
                    "reward": gift.get("reward"), "granted_to": uid,
                })
            recs = cw["gift_records"]
            if len(recs) > 500:
                del recs[:-500]
            st.save()
            st.audit("capital_war_president_gift", category="capital_war",
                     before={"gift_id": gid, "sent": sent_before},
                     after={"gift_id": gid, "sent": sent_before + len(success)},
                     detail={"success_ids": success, "fails": fails,
                             "reward": gift.get("reward"), "num": gift.get("num")})
        elif fails:
            st.audit("capital_war_president_gift_rejected", category="capital_war",
                     before={"gift_id": gid, "sent": sent_before},
                     after={"gift_id": gid, "sent": sent_before},
                     detail={"fails": fails}, result="denied")
    if success:
        _push_president(srv, conn, st, now)
    fails_map = {uid: {"uid": uid, "code": code} for uid, code in fails.items()}
    return ok(fails=fails_map, success_ids=success)


@features.handler("req_capital_war_gift_record")
def h_gift_record(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    now = _now()
    idx = _int((req or {}).get("idx"))
    recs = [r for r in (cw.get("gift_records") or []) if isinstance(r, dict) and _int(r.get("uid")) > 0]
    rows = [_gift_record_row(st, r, now) for r in recs]
    if idx > 0:
        start = max(0, idx - 1)
        rows = rows[start:start + 10]
    else:
        rows = rows[-10:]
    return ok(record=rows)


# ---------------------------------------------------------------------------
# handlers: skills / schedule tasks
# ---------------------------------------------------------------------------

@features.handler("req_capital_war_use_skill")
def h_use_skill(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    sid = _int(req.get("id"))
    skill = (config().get("skills") or {}).get(str(sid))
    if not skill:
        return ok(code=E_NOT_FOUND_SKILL)
    if _int(skill.get("office_type")) != 1:
        return ok(code=E_SKILL_ONLY_LOCAL)
    extra = req.get("extra") if isinstance(req.get("extra"), dict) else {}
    if bool(extra.get("enemy_effect")):
        return ok(code=E_SKILL_ONLY_NATIVE)
    # is_reserve>0 only means the skill can ALSO be scheduled (add_schedule_task);
    # the client appointment view's "Hemen Kullan" sends req_capital_war_use_skill
    # directly for reserve skills too.
    with st.lock:
        before = {"dominance": _int(cw.get("dominance")),
                  "skill": copy.deepcopy(cw.get("skills", {}).get(str(sid)))}
        code, res = _perform_skill(st, cw, skill, req, now)
        if code:
            return ok(code=code)
        st.save()
        st.audit("capital_war_use_skill", category="capital_war", before=before,
                 after={"dominance": cw.get("dominance"),
                        "skill": cw.get("skills", {}).get(str(sid))},
                 detail={"skill_id": sid, "type": _int(skill.get("type")),
                         "use_count": res["use_count"], "point": res["point"],
                         "redeem": res["redeem"],
                         "target_uid": res["target"]["uid"] if res["target"] else 0})
    resp = ok(use_count=res["use_count"], use_time=res["use_time"],
              redeem=res["redeem"], target_cd=0)
    if res["point"]:
        resp["point"] = res["point"]
    _push_president(srv, conn, st, now)
    if res["buff_id"]:
        _push_buff(srv, conn, cw, res["buff_id"])
    _emit_grant(srv, conn, res["res_add"], res["bag_add"])
    return resp


@features.handler("req_capital_war_skill_record")
def h_skill_record(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    idx = _int((req or {}).get("idx"))
    recs = [r for r in (cw.get("skill_records") or []) if isinstance(r, dict)]
    rows = []
    for r in recs:
        row = {"id": _int(r.get("id")), "abbr": str(r.get("abbr") or ""),
               "nickName": str(r.get("nickName") or ""), "time": _int(r.get("time")),
               "skill_id": _int(r.get("skill_id")), "redeem": r.get("redeem") or {},
               "kid": _int(r.get("kid"), live_state.WORLD_KID)}
        tgt = r.get("target")
        if isinstance(tgt, dict) and tgt:
            row["target"] = {"abbr": str(tgt.get("abbr") or ""),
                             "nickName": str(tgt.get("nickName") or ""),
                             "kid": _int(tgt.get("kid"), live_state.WORLD_KID)}
        rows.append(row)
    if idx > 0:
        start = max(0, idx - 1)
        rows = rows[start:start + 10]
    else:
        rows = rows[-10:]
    return ok(record=rows)


def _task_row(t) -> dict:
    sd = t.get("skill_data") if isinstance(t.get("skill_data"), dict) else {}
    out = {"task_id": _int(t.get("task_id")), "start_ts": _int(t.get("start_ts")),
           "task_type": _int(t.get("task_type"), 1)}
    if sd:
        out["skill_data"] = {"skill_id": _int(sd.get("skill_id")),
                             "enemy_effect": bool(sd.get("enemy_effect"))}
    return out


@features.handler("req_capital_war_add_schedule_task")
def h_add_schedule_task(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    if _int(req.get("task_type"), 1) != 1:
        return ok(code=E_SCHEDULE_TASK_TYPE)
    sd = req.get("skill_data") if isinstance(req.get("skill_data"), dict) else {}
    sid = _int(sd.get("skill_id"))
    skill = (config().get("skills") or {}).get(str(sid))
    if not skill or _int(skill.get("office_type")) != 1:
        return ok(code=E_NOT_FOUND_SKILL)
    if _int(skill.get("is_reserve")) <= 0:
        return ok(code=E_SCHEDULE_SKILL_TYPE)
    start_ts = _int(req.get("start_ts"))
    term_end = _int(cw.get("term_end_ts") or 0)
    if start_ts <= now or (term_end and start_ts > term_end):
        return ok(code=E_SCHEDULE_TIME)
    tasks = cw.setdefault("schedule_tasks", {})
    if len(tasks) >= _int(_sys("reserve_list_max", 100), 100):
        return ok(code=E_ORDER_FULL)
    for t in tasks.values():
        if isinstance(t, dict) and _int((t.get("skill_data") or {}).get("skill_id")) == sid:
            return ok(code=E_SCHEDULE_REDUNDANT)
    with st.lock:
        tid = _int(cw.get("next_task"), 1) or 1
        cw["next_task"] = tid + 1
        tasks[str(tid)] = {"task_id": tid, "start_ts": start_ts, "task_type": 1,
                           "skill_data": {"skill_id": sid,
                                          "enemy_effect": bool(sd.get("enemy_effect"))}}
        st.save()
        st.audit("capital_war_add_schedule_task", category="capital_war", before={},
                 after={"task_id": tid, "start_ts": start_ts, "skill_id": sid})
    return ok(task_id=tid)


@features.handler("req_capital_war_get_schedule_task")
def h_get_schedule_task(srv, conn, req):
    cw = _cw(srv.state)
    rows = [_task_row(t) for t in (cw.get("schedule_tasks") or {}).values()
            if isinstance(t, dict)]
    rows.sort(key=lambda r: r["start_ts"])
    return ok(list=rows)


@features.handler("req_capital_war_modify_schedule_task")
def h_modify_schedule_task(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    tid = str(_int(req.get("task_id")))
    with st.lock:
        t = (cw.get("schedule_tasks") or {}).get(tid)
        if not isinstance(t, dict):
            return ok(code=E_SCHEDULE_NOT_EXIST)
        if _int(req.get("task_type"), 1) != 1:
            return ok(code=E_SCHEDULE_TASK_TYPE)
        sd = req.get("skill_data") if isinstance(req.get("skill_data"), dict) else {}
        sid = _int(sd.get("skill_id")) or _int((t.get("skill_data") or {}).get("skill_id"))
        skill = (config().get("skills") or {}).get(str(sid))
        if not skill or _int(skill.get("is_reserve")) <= 0 or _int(skill.get("office_type")) != 1:
            return ok(code=E_SCHEDULE_SKILL_TYPE)
        start_ts = _int(req.get("start_ts"), _int(t.get("start_ts")))
        term_end = _int(cw.get("term_end_ts") or 0)
        if start_ts <= now or (term_end and start_ts > term_end):
            return ok(code=E_SCHEDULE_TIME)
        for k, other in cw["schedule_tasks"].items():
            if k != tid and isinstance(other, dict) and \
                    _int((other.get("skill_data") or {}).get("skill_id")) == sid:
                return ok(code=E_SCHEDULE_REDUNDANT)
        before = dict(t)
        t["start_ts"] = start_ts
        t["skill_data"] = {"skill_id": sid, "enemy_effect": bool(sd.get("enemy_effect"))}
        st.save()
        st.audit("capital_war_modify_schedule_task", category="capital_war", before=before,
                 after=dict(t))
    return ok()


@features.handler("req_capital_war_cancel_schedule_task")
def h_cancel_schedule_task(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_SCHEDULE_NOT_EXIST)
    tid = str(_int((req or {}).get("task_id")))
    with st.lock:
        t = (cw.get("schedule_tasks") or {}).pop(tid, None)
        if not isinstance(t, dict):
            return ok(code=E_SCHEDULE_NOT_EXIST)
        st.save()
        st.audit("capital_war_cancel_schedule_task", category="capital_war", before=t, after={})
    return ok()


# ---------------------------------------------------------------------------
# handlers: offices / applications / orders / watch
# ---------------------------------------------------------------------------

@features.handler("req_capital_war_appoint")
def h_appoint(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office, uid = _int(req.get("office")), _int(req.get("uid"))
    with st.lock:
        before = copy.deepcopy((cw.get("appointments") or {}).get(str(office)))
        code = _appoint_core(st, cw, office, uid, now)
        if code:
            return ok(code=code)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_appoint", category="capital_war", before={"office": office, "value": before},
                 after={"office": office, "uid": uid, "time": now})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok(time=now)


def _sync_office(st, cw, now):
    sync_player_office(st, cw, now)


@features.handler("req_capital_war_dismissal")
def h_dismissal(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office = _int((req or {}).get("office"))
    if not _valid_office(office) and office != 1:
        return ok(code=E_OFFICE_ID)
    with st.lock:
        old = _appt((cw.get("appointments") or {}).get(str(office)))
        if not old:
            return ok(code=E_OFFICE_NOT_APPOINTED)
        if old["uid"] == MOCK_UID:
            return ok(code=E_CANNOT_DISMISS_SELF)
        cw["appointments"].pop(str(office), None)
        _end_appt_record(cw, office, old["uid"], now)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_dismissal", category="capital_war",
                 before={"office": office, "value": old},
                 after={"office": office, "value": None})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok(time=now)


@features.handler("req_capital_war_appoint_list")
def h_appoint_list(srv, conn, req):
    st = srv.state
    office = _int((req or {}).get("office"))
    cw = _cw(st)
    rows = []
    for r in reversed(cw.get("appoint_records") or []):
        if not isinstance(r, dict) or _int(r.get("office")) != office:
            continue
        uid = _int(r.get("uid"))
        info = _member(st, uid) or {}
        rows.append({"uid": uid, "ts": _int(r.get("ts")),
                     "abbr": str(info.get("abbr") or ""),
                     "name": str(info.get("name") or ""),
                     "kid": live_state.WORLD_KID,
                     "end_ts": _int(r.get("end_ts"))})
        if len(rows) >= 50:
            break
    return ok(list=rows)


@features.handler("req_capital_war_apply_office")
def h_apply_office(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    office = _int(req.get("office"))
    cancel = bool(req.get("cancel"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID)
    if _is_pres(st, cw, now) or _held_office(st, cw, MOCK_UID, now):
        return ok(code=E_ALREADY_HOLD)
    with st.lock:
        apps = cw.setdefault("applications", {}).setdefault(str(office), {})
        if not isinstance(apps, dict):
            apps = {}
            cw["applications"][str(office)] = apps
        if cancel:
            if str(MOCK_UID) not in apps:
                return ok(code=E_APPLICATION_NOT_EXIST)
            apps.pop(str(MOCK_UID), None)
            if not apps:
                cw["applications"].pop(str(office), None)
            info = {"id": office, "ts": 0, "status": 1}
        else:
            if MOCK_UID in [_int(u) for u in (cw.get("banned") or [])]:
                return ok(code=E_PERMISSION)
            if str(MOCK_UID) in apps:
                return ok(code=E_ALREADY_APPLY)
            if len(apps) >= _int(_sys("office_list_max", 100), 100):
                return ok(code=E_ORDER_FULL)
            apps[str(MOCK_UID)] = {"uid": MOCK_UID, "ts": now}
            info = {"id": office, "ts": now, "status": 0}
        st.save()
        st.audit("capital_war_apply_office", category="capital_war", before={},
                 after={"office": office, "cancel": cancel, "uid": MOCK_UID})
    return ok(info=info, lv_limit=0)


@features.handler("req_capital_war_review_application")
def h_review_application(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office, uid, opt = _int(req.get("office")), _int(req.get("uid")), _int(req.get("opt"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID)
    with st.lock:
        apps = (cw.get("applications") or {}).get(str(office)) or {}
        if not isinstance(apps, dict) or str(uid) not in apps:
            return ok(code=E_APPLICATION_NOT_EXIST)
        if opt == 0:
            code = _appoint_core(st, cw, office, uid, now)
            if code:
                return ok(code=code)
            _sync_office(st, cw, now)
        apps.pop(str(uid), None)
        if not apps:
            cw["applications"].pop(str(office), None)
        st.save()
        st.audit("capital_war_review_application", category="capital_war", before={},
                 after={"office": office, "uid": uid, "opt": opt})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok()


@features.handler("req_capital_war_agree_all_application")
def h_agree_all(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office = _int((req or {}).get("office"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID)
    with st.lock:
        apps = (cw.get("applications") or {}).get(str(office)) or {}
        if not isinstance(apps, dict):
            apps = {}
        for row in _apply_rows(cw, office):
            uid = row["uid"]
            code = _appoint_core(st, cw, office, uid, now)
            if code == 0:
                apps.pop(str(uid), None)
        # re-read remainder
        rem = (cw.get("applications") or {}).get(str(office)) or {}
        if not rem:
            cw["applications"].pop(str(office), None)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_agree_all_application", category="capital_war", before={},
                 after={"office": office, "remaining": len(rem or {})})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok(list=_apply_rows(cw, office))


@features.handler("req_capital_war_auto_agree_application")
def h_auto_agree(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office = _int(req.get("office"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID)
    cfg_row = {"enable": bool(req.get("enable")), "only_native": bool(req.get("only_native")),
               "lv_limit": _int(req.get("lv_limit"))}
    with st.lock:
        cw.setdefault("auto_agree_map", {})[str(office)] = cfg_row
        cw["auto_agree"] = cfg_row["enable"]
        if cfg_row["enable"]:
            apps = (cw.get("applications") or {}).get(str(office)) or {}
            if isinstance(apps, dict):
                for row in _apply_rows(cw, office):
                    if _appoint_core(st, cw, office, row["uid"], now) == 0:
                        apps.pop(str(row["uid"]), None)
                if not apps:
                    cw["applications"].pop(str(office), None)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_auto_agree_application", category="capital_war", before={},
                 after={"office": office, **cfg_row})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok(list=_apply_rows(cw, office))


@features.handler("req_capital_war_get_application_list")
def h_application_list(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    office = _int((req or {}).get("office"))
    cfg_row = (cw.get("auto_agree_map") or {}).get(str(office)) or {}
    return ok(list=_apply_rows(cw, office), auto_agree=bool(cfg_row.get("enable")),
              only_native=bool(cfg_row.get("only_native")),
              lv_limit=_int(cfg_row.get("lv_limit")))


@features.handler("req_capital_war_get_slot_application_list")
def h_slot_application_list(srv, conn, req):
    req = req or {}
    st = srv.state
    cw = _cw(st)
    office = _int(req.get("office"))
    cfg_row = (cw.get("auto_agree_map") or {}).get(str(office)) or {}
    return ok(list={"order_uid": 0, "list": []}, auto_agree=bool(cfg_row.get("enable")),
              only_native=bool(cfg_row.get("only_native")),
              lv_limit=_int(cfg_row.get("lv_limit")))


@features.handler("req_capital_war_modify_order")
def h_modify_order(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT, err_office=0)
    office, uid, opt, idx = (_int(req.get("office")), _int(req.get("uid")),
                             _int(req.get("opt")), _int(req.get("idx"), 1))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID, err_office=0)
    changed = []
    with st.lock:
        orders = cw.setdefault("orders", {}).setdefault(str(office), [])
        if not isinstance(orders, list):
            orders = []
            cw["orders"][str(office)] = orders
        if opt == 0:  # ADD
            if uid <= 0 or _member(st, uid) is None:
                return ok(code=E_APPOINT_NOT_FOUND, err_office=0)
            if uid == MOCK_UID:
                return ok(code=E_CANNOT_APPOINT_SELF, err_office=0)
            held = _held_office(st, cw, uid, now)
            if held:
                return ok(code=E_PLAYER_HOLD_OFFICE if held != office else E_ALREADY_HOLD,
                          err_office=0)
            other = _office_of_uid_in_orders(cw, uid, exclude_office=office)
            if other:
                return ok(code=0, err_office=other)
            if any(_int(o.get("uid")) == uid for o in orders if isinstance(o, dict)):
                return ok(code=E_ALREADY_IN_ORDER, err_office=0)
            if len(orders) >= _int(_sys("reserve_list_max", 100), 100):
                return ok(code=E_ORDER_FULL, err_office=0)
            orders.append({"uid": uid, "ts": now})
        elif opt == 1:  # DELETE
            if idx < 1 or idx > len(orders):
                return ok(code=E_ORDER_NOT_EXIST, err_office=0)
            orders.pop(idx - 1)
        elif opt == 2:  # PIN
            if idx < 1 or idx > len(orders):
                return ok(code=E_ORDER_NOT_EXIST, err_office=0)
            orders.insert(0, orders.pop(idx - 1))
        elif opt == 3:  # MOVE_UP
            if idx < 1 or idx > len(orders):
                return ok(code=E_ORDER_NOT_EXIST, err_office=0)
            if idx > 1:
                orders[idx - 2], orders[idx - 1] = orders[idx - 1], orders[idx - 2]
        else:
            return ok(code=E_PERMISSION, err_office=0)
        changed = _process_orders(st, cw, now)
        if not orders:
            cw["orders"].pop(str(office), None)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_modify_order", category="capital_war", before={},
                 after={"office": office, "uid": uid, "opt": opt, "idx": idx,
                        "appointed": changed})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok(err_office=0)


@features.handler("req_capital_war_change_office_buff")
def h_change_office_buff(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office = _int((req or {}).get("office"))
    oc = _office_cfg(office)
    if not oc or _int(oc.get("office_type")) != 1 or _int(oc.get("type")) == 2:
        return ok(code=E_OFFICE_ID)
    cd = _int(_sys("change_buff_cd", 300), 300)
    with st.lock:
        last = _int(cw.get("buff_ts"))
        if last and now - last < cd:
            return ok(code=E_CHANGE_BUFF_CD)
        before = {"buff_office": _int(cw.get("buff_office")), "buff_ts": last}
        cw["buff_office"] = office
        cw["buff_ts"] = now
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_change_office_buff", category="capital_war", before=before,
                 after={"buff_office": office, "buff_ts": now})
    _push_president(srv, conn, st, now)
    return ok(ts=now)


@features.handler("req_capital_war_set_office_mode")
def h_set_office_mode(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    mode = _int((req or {}).get("mode"))
    if mode not in (0, 1):
        return ok(code=E_PERMISSION)
    with st.lock:
        before = _int(cw.get("office_mode"))
        cw["office_mode"] = mode
        cw["office_mode_ts"] = now
        st.save()
        st.audit("capital_war_set_office_mode", category="capital_war",
                 before={"office_mode": before},
                 after={"office_mode": mode, "office_mode_ts": now})
    _push_president(srv, conn, st, now)
    return ok(office_mode_ts=now)


@features.handler("req_capital_war_ban_office_apply")
def h_ban_office_apply(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    uid, ban = _int(req.get("uid")), bool(req.get("ban"))
    if uid <= 0:
        return ok(code=E_APPOINT_NOT_FOUND)
    with st.lock:
        banned = cw.setdefault("banned", [])
        if ban:
            if len(banned) >= _int(_sys("ban_office_max", 100), 100) and uid not in banned:
                return ok(code=E_ORDER_FULL)
            if uid not in banned:
                banned.append(uid)
        elif uid in banned:
            banned.remove(uid)
        st.save()
        st.audit("capital_war_ban_office_apply", category="capital_war", before={},
                 after={"uid": uid, "ban": ban, "count": len(banned)})
    return ok()


@features.handler("req_capital_war_quit_office_self")
def h_quit_office_self(srv, conn, req):
    st = srv.state
    now = _now()
    cw = _cw(st)
    if _is_pres(st, cw, now):
        return ok(code=E_PRESIDENT_QUIT)
    with st.lock:
        office = _held_office(st, cw, MOCK_UID, now)
        if not office:
            return ok(code=E_OFFICE_NOT_APPOINTED)
        cw["appointments"].pop(str(office), None)
        _end_appt_record(cw, office, MOCK_UID, now)
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_quit_office_self", category="capital_war", before={"office": office},
                 after={"office": 0})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok()


@features.handler("req_capital_war_bid_office")
def h_bid_office(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    office, idx = _int(req.get("office")), _int(req.get("idx"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID, lv_limit=0)
    if _is_pres(st, cw, now) or _held_office(st, cw, MOCK_UID, now):
        return ok(code=E_ALREADY_HOLD, lv_limit=0)
    with st.lock:
        bids = cw.setdefault("bids", {}).setdefault(str(office), {})
        key = str(idx)
        if req.get("cancel"):
            bids.pop(key, None)
            if not bids:
                cw["bids"].pop(str(office), None)
        else:
            bids[key] = {"uid": MOCK_UID, "ts": now}
        st.save()
        st.audit("capital_war_bid_office", category="capital_war", before={},
                 after={"office": office, "idx": idx, "cancel": bool(req.get("cancel"))})
    return ok(lv_limit=0)


@features.handler("req_capital_war_modify_candidate")
def h_modify_candidate(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office, uid, idx = _int(req.get("office")), _int(req.get("uid")), _int(req.get("idx"))
    if not _valid_office(office) or uid <= 0:
        return ok(code=E_OFFICE_ID)
    with st.lock:
        cands = cw.setdefault("candidates", {}).setdefault(str(office), {})
        if uid == MOCK_UID:
            return ok(code=E_CANNOT_APPOINT_SELF)
        cands[str(idx)] = {"uid": uid, "ts": now}
        st.save()
        st.audit("capital_war_modify_candidate", category="capital_war", before={},
                 after={"office": office, "uid": uid, "idx": idx})
    return ok()


@features.handler("req_capital_war_add_candidate_batch")
def h_add_candidate_batch(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    if not _is_pres(st, cw, now):
        return ok(code=E_NOT_PRESIDENT)
    office = _int(req.get("office"))
    if not _valid_office(office):
        return ok(code=E_OFFICE_ID)
    with st.lock:
        cfg_row = {"enable": True if req.get("auto") is None else bool(req.get("auto")),
                   "only_native": bool(req.get("only_native")),
                   "lv_limit": _int(req.get("lv_limit"))}
        cw.setdefault("auto_agree_map", {})[str(office)] = cfg_row
        cands = (cw.get("candidates") or {}).get(str(office)) or {}
        approved = 0
        if isinstance(cands, dict):
            for row in list(cands.values()):
                uid = _int((row or {}).get("uid"))
                if uid and _appoint_core(st, cw, office, uid, now) == 0:
                    approved += 1
        _sync_office(st, cw, now)
        st.save()
        st.audit("capital_war_add_candidate_batch", category="capital_war", before={},
                 after={"office": office, **cfg_row, "approved": approved})
    _push_president(srv, conn, st, now)
    _push_office(srv, conn, st, office)
    return ok()


@features.handler("req_capital_war_get_goals_by_uid_set")
def h_goals_by_uid(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    goals = cw.get("goal_points_by_uid") or {}
    pts = _int(cw.get("goal_points"))
    req_set = (req or {}).get("uid_set")
    wanted = set()
    if isinstance(req_set, dict):
        for k in req_set:
            wanted.add(_int(k))
    elif isinstance(req_set, list):
        for row in req_set:
            if isinstance(row, dict):
                wanted.add(_int(row.get("k") if row.get("k") is not None else row.get("uid")))
    if not wanted and pts > 0:
        wanted.add(MOCK_UID)
    out = {}
    for uid in wanted:
        if uid <= 0:
            continue
        val = _int(goals.get(str(uid)))
        if uid == MOCK_UID and pts > 0:
            val = max(val, pts)
        if val > 0:
            out[uid] = {"uid": uid, "goal": val}
    return ok(uid_map=out)


# ---------------------------------------------------------------------------
# handlers: history / watch
# ---------------------------------------------------------------------------

def _history_rows(st, cw):
    st_rows = []
    hist = [h for h in (cw.get("history") or []) if isinstance(h, dict)]
    cur_uid = _int(cw.get("president_uid"))
    has_cur = any(_int(h.get("uid")) == cur_uid for h in hist) and bool(hist)
    entries = list(hist)
    if not has_cur and cur_uid:
        entries.append({"uid": cur_uid, "name": cw.get("president_name"),
                        "kid": live_state.WORLD_KID, "season": 1,
                        "ts": _int(cw.get("term_start_ts") or _now())})
    for h in entries:
        uid = _int(h.get("uid"))
        info = _member(st, uid) or {}
        name = str(h.get("name") or h.get("nickName") or info.get("name") or "")
        st_rows.append({
            "abbr": str(h.get("abbr") or info.get("abbr") or ""),
            "nickName": name, "time": _int(h.get("time") or h.get("ts")),
            "image": live_state.DEFAULT_IMAGE, "uid": uid,
            "kid": _int(h.get("kid"), live_state.WORLD_KID), "is_cross_mode": False,
        })
    return st_rows


@features.handler("req_capital_war_get_president_history")
def h_president_history(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    if not cw.get("history"):
        cur = _int(cw.get("president_uid"))
        if cur:
            cw["history"] = [{"uid": cur, "name": cw.get("president_name"),
                              "kid": live_state.WORLD_KID, "season": 1,
                              "ts": _int(cw.get("term_start_ts") or _now())}]
            with st.lock:
                st.save()
    return ok(records=_history_rows(st, cw))


@features.handler("req_capital_war_hall_of_president")
def h_hall_of_president(srv, conn, req):
    st = srv.state
    cw = _cw(st)
    return ok(record=_history_rows(st, cw))


@features.handler("req_capital_war_elect")
def h_elect(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    cw = _cw(st)
    uid = _int(req.get("uid"))
    a = st.data.get("alliance") or {}
    if _int(cw.get("state"), 4) != 4 or not bool(cw.get("is_winner", False)):
        return ok(code=E_ELECT_NOT_WON)
    elect_end = _int(cw.get("elect_endtime"))
    if elect_end and now > elect_end:
        return ok(code=E_ELECT_TIMEUP)
    if _int(a.get("leader")) != MOCK_UID:
        return ok(code=E_ELECT_MUST_LEADER)
    if not uid or _member(st, uid) is None:
        return ok(code=E_ELECT_SAME_ALLIANCE)
    if _int(cw.get("president_uid")):
        return ok(code=E_ELECT_PRESIDENT_EXIST)
    with st.lock:
        member = _member(st, uid) or {}
        end = now + 7 * 86400
        cw["elected_uid"] = uid
        cw["president_uid"] = uid
        cw["president_name"] = str(member.get("name") or _pres_nick(st, cw))
        cw["term_start_ts"] = now
        cw["term_end_ts"] = end
        cw["term"] = _int(cw.get("term"), 1) + 1
        cw["endtime"] = end
        cw["show_endtime"] = end
        if uid == MOCK_UID:
            cw.pop("occupant", None)
        # new term: reset term-scoped president resources
        for k, v in _CW_DEFAULTS.items():
            if k not in ("appointments", "applications", "bids", "banned", "orders",
                         "candidates", "auto_agree_map", "dominance", "skills",
                         "skills_used", "skill_records", "skill_next_id", "gifts",
                         "gift_records", "gift_next_id", "buffs", "war_bans",
                         "schedule_tasks", "next_task", "appoint_records",
                         "last_office_ts", "modify_name_count", "modify_name_ts",
                         "manifesto_like_id", "buff_office", "buff_ts",
                         "office_mode", "office_mode_ts"):
                continue
        cw["skills"], cw["skills_used"] = {}, {}
        cw["gifts"] = {"sent": {}, "uids": []}
        cw["appointments"], cw["orders"], cw["applications"] = {}, {}, {}
        cw["buffs"], cw["war_bans"], cw["schedule_tasks"] = {}, {}, {}
        cw["appoint_records"], cw["last_office_ts"] = [], {}
        cw["modify_name_count"], cw["modify_name_ts"] = 0, 0
        cw["buff_office"], cw["buff_ts"] = 0, 0
        cw.setdefault("history", []).append({"uid": uid, "name": cw["president_name"],
                                             "kid": live_state.WORLD_KID, "season": 1, "ts": now})
        office = sync_player_office(st, cw, now)
        st.save()
        st.audit("capital_war_elect", category="capital_war", before={},
                 after={"president_uid": uid, "term": cw["term"], "term_end_ts": end})
    if uid == MOCK_UID and office == 1:
        features.push(srv, conn, "notify_player_appoint_office", {
            "office": 1, "appoint_time": now, "appointer_office": 0, "appointer_uid": MOCK_UID})
    _push_president(srv, conn, st, now)
    return ok()


@features.handler("watch_capital_war_order_list")
def h_watch_order_list(srv, conn, req):
    st = srv.state
    office = _int((req or {}).get("office"))
    _push_office(srv, conn, st, office)
    return ok()


@features.handler("rsp_watch_capital_war_order_list")
def h_rsp_watch_order_list(srv, conn, req):
    return {}


@features.handler("watch_capital_war_president_data")
def h_watch_president_data(srv, conn, req):
    st = srv.state
    _push_president(srv, conn, st)
    return {}


@features.handler("rsp_watch_capital_war_president_data")
def h_rsp_watch_president_data(srv, conn, req):
    return {}


# ---------------------------------------------------------------------------
# tick: scheduled skills, buff expiry, order queue auto-appointment
# ---------------------------------------------------------------------------

def tick(srv, conn, now):
    st = srv.state
    # Natural account: open the weekly Sunfire Castle battle window when due.
    if st.data.get("natural_start"):
        try:
            for name, payload in sync_natural_state(st, now):
                features.push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[capital_war natural] failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass
    if not isinstance(st.data.get("capital_war"), dict):
        return
    cw = st.data.get("capital_war") or {}
    if not (cw.get("schedule_tasks") or cw.get("orders") or cw.get("buffs")):
        return
    did_order_push = []
    skill_pushes = []
    grant_pushes = []
    buff_removed = []
    changed = False
    with st.lock:
        # expire buffs
        buffs = cw.get("buffs") or {}
        if isinstance(buffs, dict):
            for bid in list(buffs.keys()):
                b = buffs.get(bid)
                if isinstance(b, dict) and _int(b.get("endtime")) and _int(b.get("endtime")) <= now:
                    buffs.pop(bid, None)
                    buff_removed.append(_int(bid))
                    changed = True
        # scheduled skill tasks due
        tasks = cw.get("schedule_tasks") or {}
        if isinstance(tasks, dict):
            for tid in list(tasks.keys()):
                t = tasks.get(tid)
                if not isinstance(t, dict) or _int(t.get("start_ts")) > now:
                    continue
                tasks.pop(tid, None)
                changed = True
                sd = t.get("skill_data") or {}
                sid = _int(sd.get("skill_id"))
                skill = (config().get("skills") or {}).get(str(sid))
                if not skill:
                    st.audit("capital_war_schedule_task_failed", category="capital_war",
                             detail={"task_id": _int(t.get("task_id")), "skill_id": sid,
                                     "code": E_NOT_FOUND_SKILL}, result="denied")
                    continue
                req = {"id": sid, "extra": {"enemy_effect": bool(sd.get("enemy_effect"))}}
                before = {"dominance": _int(cw.get("dominance")),
                          "skill": copy.deepcopy((cw.get("skills") or {}).get(str(sid)))}
                code, res = _perform_skill(st, cw, skill, req, now)
                if code:
                    st.audit("capital_war_schedule_task_failed", category="capital_war",
                             detail={"task_id": _int(t.get("task_id")), "skill_id": sid,
                                     "code": code}, result="denied")
                    continue
                skill_pushes.append({
                    "skill_info": _skill_cell(sid, cw["skills"][str(sid)]),
                })
                if res["buff_id"]:
                    cell = _buff_cell(cw, res["buff_id"])
                    if cell:
                        skill_pushes.append(("buff", {_int(res["buff_id"]): cell}))
                if res["res_add"] or res["bag_add"]:
                    grant_pushes.append((res["res_add"], res["bag_add"]))
                st.audit("capital_war_schedule_skill_executed", category="capital_war",
                         before=before, after={"dominance": cw.get("dominance"),
                                               "skill": cw.get("skills", {}).get(str(sid))},
                         detail={"task_id": _int(t.get("task_id")), "skill_id": sid})
        # office order queue auto-appointment
        if cw.get("orders"):
            ch = _process_orders(st, cw, now)
            if ch:
                changed = True
                did_order_push.extend(ch)
        if changed:
            sync_player_office(st, cw, now)
            st.save()
    # pushes outside the lock
    if did_order_push or changed:
        _push_president(srv, conn, st, now)
    for office, _uid in did_order_push:
        _push_office(srv, conn, st, office)
    for p in skill_pushes:
        if isinstance(p, tuple) and p[0] == "buff":
            features.push(srv, conn, "notify_capital_war_set_buff", {"buff_map": p[1]})
        elif isinstance(p, dict) and "skill_info" in p:
            features.push(srv, conn, "notify_capital_war_skill_update", p)
    if buff_removed:
        features.push(srv, conn, "notify_capital_war_remove_buff", {"ids": buff_removed})
    for res_add, bag_add in grant_pushes:
        _emit_grant(srv, conn, res_add, bag_add)
