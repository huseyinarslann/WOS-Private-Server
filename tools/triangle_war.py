"""Triangle War / Strongest Kingdom / Three Alliances War (activity 2920001).

Config: tools/triangle_war_config.json (gen_triangle_war_config.py) from the
client v1.35.46 strongest_king_* tables:
  * base: vote 172800s (2d), sign_up 172800s (2d), matching 86400s (1d),
    match 86400s (1d); match_time_stage [7200,43200,50400,68400,75600]
    (battlefield start offset from Fighting day 00:00 UTC for slot 1..5);
    matching_need_number 15, battle_quantity_limit 30, substitute limit 10,
    troop_num 3, player_castlelv 16, group2 condition alliance lv 6 + 40
    weekly logins, bye alliance/personal reward pairs.
  * 3 alliance rank rewards, 7 personal rank rewards, 30 exploit reward rows
    (corps_rank 1..3, group 1/24, points_from range), 4 battle conditions,
    94 buildings + positions + 126 edges + 28 NPCs for the warzone map.

This module implements the complete alliance activity layer (22 request
endpoints):
  Vote: req_alliance_triangle_war_vote / vote_notice / send_vote_mail.
  SignUp: req_alliance_triangle_war_sign_up, login_weekly, allowed_alliance,
    dispatch, dispatch_operator, onekey_dispatch, ask_for_battle,
    forbid_for_battle, alliance_appoint_commander, records.
  Formations: req_alliance_triangle_war_get_formations / set_formation.
  Matching/Fighting result: req_alliance_triangle_war_get_show_info,
    player_settle, alliance_settle, player_score, like_mvp, get_history.
  Mail helpers: req_alliance_triangle_send_vote_mail / send_request_mail.
Push: notify_alliance_triangle_war_info + notify_new_mail_syn for bye reward
mails.  Every mutation is saved through GameState (SQLite + JSON) and audited.

Schedule (estimated server choice; client only receives state_begin_ts/end):
  weekly Monday 00:00 UTC anchor; Vote Mon-Tue, SignUp Wed-Thu, Matching Fri
  (24h), Fighting Sat (24h, 5 battlefield slots), Sunday closed.  Activity
  config duration [518400, 0] = 6 days equals vote+signup+matching+match.

Single-player natural server: only one real alliance exists, so a signed-up
legion has no opponents and is resolved as a config bye (show_info.is_bye,
config match_bye_alliance_reward + match_bye_personal_reward mailed).  To keep
the event usable with a real one-member natural alliance, matching_need_number
(15) and sign_up/legion-2 weekly login thresholds are kept as config/gates
(legion 2 stays locked with 1 real login) while the bye result is allowed for
any signed-up legion (estimated).  The warzone map layer (enter/map/march/
building/battle endpoints 15981..16001, notifies 16021..16041) is intentionally
not simulated here; those endpoints keep the previous 3503 behavior and no
fake warzone state is created.

Legacy (non-natural) states delegate to the captured previous handlers.
"""
from __future__ import annotations

import copy
import time
from pathlib import Path

import features
import live_state
from features import ok, push

import json

_CFG = None
MOCK_UID = int(features.MOCK_UID)

STAGE_NOTHING = 0
STAGE_VOTE = 1
STAGE_SIGNUP = 2
STAGE_MATCHING = 3
STAGE_FIGHTING = 4

LEGION_ONE = 1
LEGION_TWO = 2
LEGIONS = (LEGION_ONE, LEGION_TWO)

E_NOT_JOIN = 1507
E_NO_PERMISSION = 1508
E_COND = 3503

# Dispatch operators from client define
OP_SET_FIGHTER = 1
OP_UNSET_FIGHTER = 2
OP_SET_SUBSTITUTE = 3
OP_UNSET_SUBSTITUTE = 4

REQ_NAMES = (
    "req_alliance_triangle_war_vote",
    "req_alliance_triangle_war_vote_notice",
    "req_alliance_triangle_war_sign_up",
    "req_alliance_triangle_war_dispatch",
    "req_alliance_triangle_war_ask_for_battle",
    "req_alliance_triangle_war_get_show_info",
    "req_alliance_triangle_war_set_formation",
    "req_alliance_triangle_war_login_weekly",
    "req_alliance_triangle_war_player_settle",
    "req_alliance_triangle_war_alliance_settle",
    "req_alliance_triangle_war_allowed_alliance",
    "req_alliance_triangle_war_get_history",
    "req_alliance_triangle_war_dispatch_operator",
    "req_alliance_triangle_war_get_formations",
    "req_alliance_triangle_war_records",
    "req_alliance_triangle_war_forbid_for_battle",
    "req_alliance_triangle_send_vote_mail",
    "req_alliance_triangle_send_request_mail",
    "req_triangle_war_onekey_dispatch",
    "req_triangle_war_player_score",
    "req_triangle_war_alliance_appoint_commander",
    "req_triangle_war_like_mvp",
)
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "triangle_war_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[triangle_war] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "base": {}, "alliance_rewards": [],
                    "personal_rewards": [], "exploits_rewards": [],
                    "buildings": [], "edges": {}, "npcs": {},
                    "battle_times": [], "battle_conditions": []}
    return _CFG


def _base() -> dict:
    return config().get("base") or {}


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _uid(data: dict) -> int:
    return _int(data.get("uid") or MOCK_UID, MOCK_UID)


def _alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    return a if isinstance(a, dict) and _int(a.get("aid")) > 0 else None


def _member_list(a: dict) -> list[dict]:
    return [m for m in (a.get("members") or []) if isinstance(m, dict)]


def _member_uids(data: dict) -> set[int]:
    a = _alliance(data)
    if not a:
        return set()
    return {_int(m.get("uid")) for m in _member_list(a) if _int(m.get("uid")) > 0}


def _self_member(data: dict) -> dict | None:
    a = _alliance(data)
    if not a:
        return None
    uid = _uid(data)
    for m in _member_list(a):
        if _int(m.get("uid")) == uid:
            return m
    return None


def _self_rank(data: dict) -> int:
    m = _self_member(data)
    return _int(m.get("rank")) if m else 0


def _furnace_lv(data: dict) -> int:
    for bid in ("301", "301.0"):
        b = (data.get("buildings") or {}).get(bid)
        if isinstance(b, dict):
            return _int(b.get("lv"))
    for bid, b in (data.get("buildings") or {}).items():
        if _int(bid) == 301 and isinstance(b, dict):
            return _int(b.get("lv"))
    return 0


def _member_name(data: dict, uid: int) -> str:
    if int(uid) == _uid(data):
        return str(data.get("nickname") or "Governor")
    for m in _member_list(_alliance(data) or {}):
        if _int(m.get("uid")) == int(uid):
            return str(m.get("name") or "Governor")
    return "Governor"


def _member_power(data: dict, uid: int) -> int:
    if int(uid) == _uid(data):
        try:
            return _int(live_state.compute_power(data))
        except Exception:  # noqa: BLE001
            pass
    for m in _member_list(_alliance(data) or {}):
        if _int(m.get("uid")) == int(uid):
            return _int(m.get("power"))
    return 0


def _alliance_base(data: dict) -> dict:
    a = _alliance(data) or {}
    flag = a.get("flag") if isinstance(a.get("flag"), list) else [a.get("flag") or 1]
    flag_bg = a.get("flag_bg") if isinstance(a.get("flag_bg"), list) else [a.get("flag_bg") or 1]
    return {
        "aid": _int(a.get("aid")), "name": str(a.get("name") or ""),
        "abbr": str(a.get("abbr") or ""),
        "flag": [_int(x, 1) for x in flag],
        "flag_bg": [_int(x, 1) for x in flag_bg],
        "leader": _int(a.get("leader")),
        "leader_name": str(a.get("leader_name") or ""),
        "count": max(1, len(_member_list(a))) if a else 0,
        "language": _int(a.get("language"), 1),
        "power_rank": _int(a.get("power_rank"), 1),
        "power": _int(a.get("power"), 0),
    }


def _flag1(a: dict) -> int:
    f = a.get("flag") if isinstance(a.get("flag"), list) else [a.get("flag") or 1]
    return _int(f[0], 1) if f else 1


def _flag_bg1(a: dict) -> int:
    f = a.get("flag_bg") if isinstance(a.get("flag_bg"), list) else [a.get("flag_bg") or 1]
    return _int(f[0], 1) if f else 1


def _access(data: dict, need_rank: bool = False) -> int:
    if _self_member(data) is None:
        return E_NOT_JOIN
    if need_rank and _self_rank(data) < 4:
        return E_NO_PERMISSION
    return 0


def _week_monday(ts: int) -> int:
    day = int(ts) // 86400
    return (day - ((day + 3) % 7)) * 86400


def timeline(data: dict, now: int | None = None) -> dict:
    """Weekly estimated schedule anchored at the account/server opening week.

    Monday 00:00 UTC Vote (2d) -> Wednesday 00:00 SignUp (2d) -> Friday 00:00
    Matching (1d) -> Saturday 00:00 Fighting (1d, five battlefield slots) ->
    Sunday closed.  Durations come from strongest_king_base_conf.
    """
    now = _now() if now is None else int(now)
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    anchor = _week_monday(created)
    week_idx = max(0, (now - anchor) // 604800)
    cycle_start = anchor + week_idx * 604800
    b = _base()
    d_vote = _int(b.get("vote_time"), 172800)
    d_sign = _int(b.get("sign_up_time"), 172800)
    d_match = _int(b.get("matching_time"), 86400)
    d_fight = _int(b.get("match_time"), 86400)
    t_vote = cycle_start
    t_sign = t_vote + d_vote
    t_match = t_sign + d_sign
    t_fight = t_match + d_match
    t_end = t_fight + d_fight
    next_cycle = cycle_start + 604800
    el = now - cycle_start
    if el < d_vote:
        stage, stage_begin, stage_end = STAGE_VOTE, t_vote, t_sign
    elif el < d_vote + d_sign:
        stage, stage_begin, stage_end = STAGE_SIGNUP, t_sign, t_match
    elif el < d_vote + d_sign + d_match:
        stage, stage_begin, stage_end = STAGE_MATCHING, t_match, t_fight
    elif el < d_vote + d_sign + d_match + d_fight:
        stage, stage_begin, stage_end = STAGE_FIGHTING, t_fight, t_end
    else:
        stage, stage_begin, stage_end = STAGE_NOTHING, t_end, next_cycle
    return {
        "anchor": anchor, "week_idx": week_idx, "phase": week_idx + 1,
        "cycle_start": cycle_start, "next_cycle_start": next_cycle,
        "stage": stage, "stage_begin_ts": stage_begin, "stage_end_ts": stage_end,
        "vote_start": t_vote, "signup_start": t_sign, "matching_start": t_match,
        "fighting_start": t_fight, "fighting_end": t_end,
        "vote_time": d_vote, "sign_up_time": d_sign, "matching_time": d_match,
        "match_time": d_fight,
    }


def _legion_need(data: dict, fw: dict, legion: int) -> list[int]:
    return [STAGE_SIGNUP]


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _new_legion() -> dict:
    return {
        "sign_indexes": [], "signed": False, "signed_ts": 0, "signed_by": 0,
        "fights": {}, "substitutes": {}, "ask_for_battle": {},
        "forbid_for_battle": {}, "commanders": {},
        "warzone_starttime": 0, "warzone_endtime": 0, "fight_index": 0,
        "match_count": 0, "is_bye": False, "bye_granted": False,
        "bye_mail_id": 0,
    }


def _legion(fw: dict, n: int) -> dict:
    legions = fw.setdefault("legions", {})
    key = str(int(n))
    row = legions.get(key)
    if not isinstance(row, dict):
        row = _new_legion()
        legions[key] = row
    for k, v in _new_legion().items():
        if k not in row or (isinstance(v, (dict, list)) and not isinstance(row.get(k), type(v))):
            row[k] = copy.deepcopy(v)
    return row


def _new_state(tl: dict) -> dict:
    return {
        "engine": "v1", "cycle_start": tl["cycle_start"], "phase": tl["phase"],
        "stage": tl["stage"], "vote": {}, "is_notice": False, "notice_ts": 0,
        "legions": {"1": _new_legion(), "2": _new_legion()},
        "formations": {}, "records": [], "next_record_id": 1,
        "login_cycle_start": tl["cycle_start"], "login_uids": [],
        "matched": False, "match_res_available": False, "result": None,
        "history": [], "stage_history": [], "events": [],
    }


def _ensure_shape(fw: dict, tl: dict) -> bool:
    changed = False
    defaults = {
        "engine": "v1", "cycle_start": tl["cycle_start"], "phase": tl["phase"],
        "stage": tl["stage"], "vote": {}, "is_notice": False, "notice_ts": 0,
        "legions": {"1": _new_legion(), "2": _new_legion()},
        "formations": {}, "records": [], "next_record_id": 1,
        "login_cycle_start": tl["cycle_start"], "login_uids": [],
        "matched": False, "match_res_available": False, "result": None,
        "history": [], "events": [],
    }
    for k, v in defaults.items():
        if k not in fw or (isinstance(v, (dict, list)) and not isinstance(fw.get(k), type(v))):
            fw[k] = copy.deepcopy(v)
            changed = True
    for n in LEGIONS:
        key = str(n)
        before = copy.deepcopy(fw["legions"].get(key))
        after = _legion(fw, n)
        if before != after:
            changed = True
    return changed


def _event(fw: dict, kind: str, **kw) -> None:
    ev = {"kind": kind}
    ev.update(kw)
    lst = fw.setdefault("events", [])
    if not isinstance(lst, list):
        lst = []
        fw["events"] = lst
    if ev not in lst:
        lst.append(ev)


def _login_count(fw: dict, data: dict) -> int:
    uids = {_int(u) for u in (fw.get("login_uids") or [])}
    return len(uids & _member_uids(data))


def _legion_unlocked(fw: dict, data: dict, legion: int) -> bool:
    if int(legion) == LEGION_ONE:
        return True
    if int(legion) != LEGION_TWO:
        return False
    b = _base()
    a = _alliance(data) or {}
    need_lv = _int(b.get("group2_condition1"), 6)
    need_login = _int(b.get("group2_condition2"), 40)
    return _int(a.get("lv"), 0) >= need_lv and _login_count(fw, data) >= need_login


def _add_record(fw: dict, data: dict, rec_type: int, now: int, **fields) -> dict:
    rid = _int(fw.get("next_record_id"), 1)
    fw["next_record_id"] = rid + 1
    rec = {"id": rid, "type": int(rec_type), "uid": _uid(data),
           "time": int(now)}
    rec.update(fields)
    recs = fw.setdefault("records", [])
    recs.append(rec)
    if len(recs) > 200:
        del recs[:-200]
    return rec


def _append_mail_locked(data: dict, now: int, title: str, content: str,
                        rewards: list[dict] | None = None, mtype: int = 1,
                        deadline: int = 0, extra: dict | None = None) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": int(mtype), "title": str(title),
        "content": str(content), "ts": int(now), "read": False,
        "collected": False, "rewards": list(rewards or []),
        "deadline": int(deadline),
    }
    if extra:
        mail.update(extra)
    mb["mails"].append(mail)
    return mail


def _merge_pairs(*pair_lists) -> list[list[int]]:
    totals: dict[int, int] = {}
    order: list[int] = []
    for pairs in pair_lists:
        for p in pairs or []:
            try:
                iid, cnt = _int(p[0]), _int(p[1])
            except Exception:  # noqa: BLE001
                continue
            if iid <= 0 or cnt <= 0:
                continue
            if iid not in totals:
                totals[iid] = 0
                order.append(iid)
            totals[iid] += cnt
    return [[iid, totals[iid]] for iid in order]


def _mail_rewards(pairs) -> list[dict]:
    return [{"id": iid, "count": cnt} for iid, cnt in _merge_pairs(pairs)]


# ---------------------------------------------------------------------------
# cycle / matching / history
# ---------------------------------------------------------------------------

def _ensure_result_locked(st, fw: dict, data: dict, now: int,
                          cycle_start: int | None = None) -> bool:
    """Resolve matching for the current cycle.  In the single-player natural
    world only one real alliance exists, so every signed-up legion gets a
    config bye (is_bye) and the configured bye reward mail."""
    if isinstance(fw.get("result"), dict) and _int(fw["result"].get("phase")) == _int(fw.get("phase")):
        return False
    signed = [L for L in LEGIONS if _legion(fw, L)["sign_indexes"]]
    if not signed:
        if not fw.get("match_res_available"):
            fw["match_res_available"] = False
            return False
        return False
    b = _base()
    stages = [_int(x) for x in (b.get("match_time_stage") or [])]
    battle_time = _int(b.get("match_battle_time"), 3600)
    cs = _int(cycle_start if cycle_start is not None else fw.get("cycle_start"))
    fighting_start = cs + _int(b.get("vote_time"), 172800) + _int(b.get("sign_up_time"), 172800) + _int(b.get("matching_time"), 86400)
    uids_self = _uid(data)
    mails = []
    for L in signed:
        leg = _legion(fw, L)
        first = _int((leg.get("sign_indexes") or [1])[0], 1)
        idx = min(max(1, first), max(1, len(stages))) if stages else 1
        leg["fight_index"] = idx
        offset = _int(stages[idx - 1], 0) if stages else 0
        leg["warzone_starttime"] = fighting_start + offset
        leg["warzone_endtime"] = fighting_start + offset + battle_time
        leg["match_count"] = len(leg.get("fights") or {}) + len(leg.get("substitutes") or {})
        leg["is_bye"] = True
        if not leg.get("bye_granted"):
            is_combatant = bool(leg["fights"].get(str(uids_self)) or
                                leg["substitutes"].get(str(uids_self)) or
                                _int(uids_self) in {_int(k) for k, v in leg["fights"].items() if v} or
                                _int(uids_self) in {_int(k) for k, v in leg["substitutes"].items() if v})
            pairs = list(b.get("match_bye_alliance_reward") or [])
            personal = []
            if is_combatant:
                personal = list(b.get("match_bye_personal_reward") or [])
                pairs = _merge_pairs(pairs, personal)
            mail = _append_mail_locked(
                data, now, "Triangle War Bye Reward",
                "Triangle War phase %d legion %d bye reward." % (_int(fw.get("phase")), L),
                _mail_rewards(pairs), deadline=now + 30 * 86400,
                extra={"triangle_war_bye": True, "phase": _int(fw.get("phase")),
                       "legion": L, "alliance_reward": [list(x) for x in (b.get("match_bye_alliance_reward") or [])],
                       "personal_reward": [list(x) for x in personal]})
            mid = _int(mail.get("id"))
            leg["bye_granted"] = True
            leg["bye_mail_id"] = mid
            mails.append(mid)
            _event(fw, "mail", mid=mid)
            st.audit("triangle_war_matching_bye", category="event",
                     before={"phase": fw.get("phase"), "legion": L, "bye_granted": False},
                     after={"phase": fw.get("phase"), "legion": L, "bye_granted": True,
                            "mail_id": mid, "is_bye": True},
                     detail={"cycle_start": cs, "sign_indexes": list(leg["sign_indexes"]),
                             "fight_index": idx, "match_count": leg["match_count"],
                             "warzone_starttime": leg["warzone_starttime"],
                             "warzone_endtime": leg["warzone_endtime"],
                             "is_combatant": is_combatant, "rewards": _mail_rewards(pairs),
                             "alliance_reward": b.get("match_bye_alliance_reward"),
                             "personal_reward": personal,
                             "matching_need_number": _int(b.get("matching_need_number"), 15),
                             "solo_bye": True})
    aid = _int((_alliance(data) or {}).get("aid"))
    alliance_list = []
    if aid:
        alliance_list.append({
            "aid": aid,
            "stat": [{"type": 200, "count": 0}],
            "occupy_building": [],
        })
    self_legion = 0
    for L in signed:
        leg = _legion(fw, L)
        fu = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        su = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        if uids_self in fu or uids_self in su:
            self_legion = L
            break
    player_list = []
    if self_legion:
        player_list.append({
            "uid": uids_self, "aid": aid,
            "stat": [{"type": 100, "count": 0}, {"type": 101, "count": 0},
                     {"type": 102, "count": 0}, {"type": 103, "count": 0},
                     {"type": 104, "count": int(now)}],
        })
    fw["result"] = {
        "phase": _int(fw.get("phase")), "bye": True, "signed": list(signed),
        "self_legion": self_legion, "player_list": player_list,
        "alliance_list": alliance_list, "generated_ts": int(now),
        "cycle_start": cs, "fighting_start": fighting_start,
        "fighting_end": fighting_start + _int(b.get("match_time"), 86400),
        "mails": mails,
    }
    fw["matched"] = True
    fw["match_res_available"] = True
    st.audit("triangle_war_matching_result", category="event",
             before={"phase": fw.get("phase"), "matched": False},
             after={"phase": fw.get("phase"), "matched": True,
                    "match_res_available": True, "is_bye": True,
                    "signed_legions": list(signed), "self_legion": self_legion,
                    "mails": mails},
             detail={"cycle_start": cs, "solo_single_alliance": True,
                     "alliance_list": alliance_list, "player_list": player_list})
    _event(fw, "info")
    return True


def _archive_cycle_locked(st, fw: dict, data: dict, now: int, tl: dict) -> bool:
    signed = [L for L in LEGIONS if _legion(fw, L)["sign_indexes"]]
    if not signed:
        return False
    # Offline beyond Fighting without visiting during the battle day: resolve
    # the bye result/reward before archiving.
    if not (isinstance(fw.get("result"), dict) and _int(fw["result"].get("phase")) == _int(fw.get("phase"))):
        _ensure_result_locked(st, fw, data, now, _int(fw.get("cycle_start")))
    a = _alliance(data) or {}
    if not a:
        return False
    aid = _int(a.get("aid"))
    self_uid = _uid(data)
    b = _base()
    cs = _int(fw.get("cycle_start"))
    fight_start = cs + _int(b.get("vote_time"), 172800) + _int(b.get("sign_up_time"), 172800) + _int(b.get("matching_time"), 86400)
    fight_end = fight_start + _int(b.get("match_time"), 86400)
    first = signed[0]
    entry = {
        "index": _int(fw.get("phase"), 1),
        "camps": [{
            "aid": aid, "kid": live_state.WORLD_KID, "camp": 1,
            "score": 0, "legion": first, "abbr": str(a.get("abbr") or ""),
            "aname": str(a.get("name") or ""), "flag": _flag1(a),
            "flag_bg": _flag_bg1(a),
        }],
        "starttime": fight_start, "endtime": fight_end,
        "bye": True,
    }
    if any(_uid(data) in {_int(k) for k, v in (_legion(fw, L).get("fights") or {}).items() if v} |
           {_int(k) for k, v in (_legion(fw, L).get("substitutes") or {}).items() if v}
           for L in signed):
        entry["score_map"] = [{"uid": self_uid, "values": [0]}]
    hist = fw.setdefault("history", [])
    if not any(_int(h.get("index")) == entry["index"] for h in hist if isinstance(h, dict)):
        hist.append(entry)
        hist.sort(key=lambda h: _int(h.get("index")))
        if len(hist) > 50:
            del hist[:-50]
        st.audit("triangle_war_cycle_archive", category="event",
                 before={"phase": fw.get("phase"), "history": len(hist) - 1},
                 after={"phase": fw.get("phase"), "history": len(hist)},
                 detail={"cycle_start": cs, "bye": True, "legions": signed,
                         "index": entry["index"]})
        return True
    return False


def _reset_cycle_locked(st, fw: dict, data: dict, tl: dict, now: int) -> bool:
    old_phase = _int(fw.get("phase"), 0)
    old_cycle = _int(fw.get("cycle_start"), 0)
    fw["cycle_start"] = tl["cycle_start"]
    fw["phase"] = tl["phase"]
    fw["stage"] = tl["stage"]
    fw["vote"] = {}
    fw["is_notice"] = False
    fw["notice_ts"] = 0
    fw["legions"] = {"1": _new_legion(), "2": _new_legion()}
    fw["records"] = []
    fw["next_record_id"] = 1
    fw["login_cycle_start"] = tl["cycle_start"]
    fw["login_uids"] = []
    fw["matched"] = False
    fw["match_res_available"] = False
    fw["result"] = None
    # Keep pending events (an offline archive may have queued a bye reward
    # mail push) and always announce the new cycle state.
    _event(fw, "info")
    st.audit("triangle_war_cycle_start",
             category="event",
             before={"phase": old_phase, "cycle_start": old_cycle},
             after={"phase": fw["phase"], "cycle_start": fw["cycle_start"]},
             detail={"stage": tl["stage"], "ts": int(now)})
    return True


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    tl = timeline(st.data, now)
    changed = False
    with st.lock:
        data = st.data
        if _alliance(data) is None:
            return False
        fw = data.get("triangle_war")
        if not isinstance(fw, dict):
            fw = _new_state(tl)
            data["triangle_war"] = fw
            changed = True
            st.audit("triangle_war_init", category="event", before={},
                     after={"phase": fw["phase"], "cycle_start": fw["cycle_start"]},
                     detail={"ts": int(now)})
        if _ensure_shape(fw, tl):
            changed = True
        if _int(fw.get("cycle_start")) != _int(tl["cycle_start"]):
            if _int(fw.get("cycle_start")) < _int(tl["cycle_start"]):
                _archive_cycle_locked(st, fw, data, now, tl)
            _reset_cycle_locked(st, fw, data, tl, now)
            changed = True
        old_stage = _int(fw.get("stage"), 0)
        new_stage = _int(tl["stage"])
        if new_stage == STAGE_FIGHTING:
            if _ensure_result_locked(st, fw, data, now, _int(fw.get("cycle_start"))):
                changed = True
        if old_stage != new_stage or _int(fw.get("stage")) != new_stage:
            fw["stage"] = new_stage
            changed = True
            _event(fw, "info")
            st.audit("triangle_war_stage_change", category="event",
                     before={"stage": old_stage, "phase": fw.get("phase")},
                     after={"stage": new_stage, "phase": fw.get("phase")},
                     detail={"stage_begin_ts": tl["stage_begin_ts"],
                             "stage_end_ts": tl["stage_end_ts"],
                             "cycle_start": tl["cycle_start"]})
        # Weekly login tracking: the local account logs in on access; unique
        # alliance member uids are counted for the Monday-UTC week.
        if _int(fw.get("login_cycle_start")) != _int(tl["cycle_start"]):
            fw["login_cycle_start"] = tl["cycle_start"]
            fw["login_uids"] = []
            changed = True
        uid = _uid(data)
        lu = {_int(u) for u in (fw.get("login_uids") or [])}
        if uid not in lu:
            lu.add(uid)
            fw["login_uids"] = sorted(lu)
            changed = True
            st.audit("triangle_war_weekly_login", category="event",
                     before={"cycle_start": fw.get("login_cycle_start"), "count": len(lu) - 1},
                     after={"cycle_start": fw.get("login_cycle_start"), "count": _login_count(fw, data)},
                     detail={"uid": uid})
        if changed:
            st.save()
    return changed


# ---------------------------------------------------------------------------
# payload builders
# ---------------------------------------------------------------------------

def _fmt_uid_map(d: dict, val_key: str = "v") -> list[dict]:
    out = []
    for k, v in (d or {}).items():
        if v:
            out.append({"uid": _int(k), val_key: True})
    out.sort(key=lambda x: x["uid"])
    return out


def _set_list(d: dict, key_name: str = "i") -> list[dict]:
    out = []
    for k, v in (d or {}).items():
        if v:
            out.append({key_name: _int(k), "b": True})
    out.sort(key=lambda x: x[key_name])
    return out


def _legion_payload(fw: dict, legion: int) -> dict:
    leg = _legion(fw, legion)
    return {
        "sign_indexes": [_int(x) for x in (leg.get("sign_indexes") or [])],
        "fights": _fmt_uid_map(leg.get("fights") or {}),
        "substitutes": _fmt_uid_map(leg.get("substitutes") or {}),
        "ask_for_battle": _set_list(leg.get("ask_for_battle") or {}),
        "forbid_for_battle": _set_list(leg.get("forbid_for_battle") or {}),
        "warzone_starttime": _int(leg.get("warzone_starttime")),
        "warzone_endtime": _int(leg.get("warzone_endtime")),
        "fight_index": _int(leg.get("fight_index")),
        "match_count": _int(leg.get("match_count")),
        "commanders": [{"slot_id": _int(k), "uid": _int(v)}
                       for k, v in sorted((leg.get("commanders") or {}).items(),
                                          key=lambda kv: _int(kv[0])) if _int(v) > 0],
    }


def _vote_payload(fw: dict) -> list[dict]:
    out = []
    for uid_s, idxs in sorted((fw.get("vote") or {}).items(), key=lambda kv: _int(kv[0])):
        if not isinstance(idxs, list) or not idxs:
            continue
        out.append({"uid": _int(uid_s),
                    "index": [{"i": _int(i), "b": True} for i in sorted({_int(x) for x in idxs})]})
    return out


def info_payload(fw: dict, data: dict, now: int, tl: dict | None = None) -> dict:
    tl = tl or timeline(data, now)
    stage = _int(tl["stage"]) if _int(tl["cycle_start"]) == _int(fw.get("cycle_start")) else _int(fw.get("stage"))
    has_res = bool(isinstance(fw.get("result"), dict) and
                   _int(fw["result"].get("phase")) == _int(fw.get("phase")) and
                   fw.get("match_res_available"))
    can_sign = bool(_alliance(data) and stage in (STAGE_VOTE, STAGE_SIGNUP, STAGE_MATCHING, STAGE_FIGHTING))
    return {
        "vote": _vote_payload(fw),
        "is_notice": bool(fw.get("is_notice")),
        "sign_indexes": [],
        "can_sign": can_sign,
        "state": stage,
        "state_begin_ts": _int(tl["stage_begin_ts"]) if _int(tl["cycle_start"]) == _int(fw.get("cycle_start")) else 0,
        "state_end_ts": _int(tl["stage_end_ts"]) if _int(tl["cycle_start"]) == _int(fw.get("cycle_start")) else 0,
        "match_res_avaiable": has_res,
        "legions": [{"id": L, "info": _legion_payload(fw, L)} for L in LEGIONS],
        "login_count": _login_count(fw, data),
        "kingdom_phase": _int(fw.get("phase"), 1),
    }


def _own_camp_show_info(data: dict, fw: dict, legion: int) -> dict:
    a = _alliance(data) or {}
    leg = _legion(fw, legion)
    return {
        "aid": _int(a.get("aid")), "kid": live_state.WORLD_KID,
        "legion_id": int(legion), "camp": 1, "rank": 1,
        "fighter_count": len(leg.get("fights") or {}) + len(leg.get("substitutes") or {}),
        "score": 0,
    }


def show_info_payload(fw: dict, data: dict) -> dict:
    res = fw.get("result") if isinstance(fw.get("result"), dict) else None
    has_res = bool(res and _int(res.get("phase")) == _int(fw.get("phase")))
    infos = []
    self_legion = 0
    if has_res:
        self_legion = _int(res.get("self_legion"))
        for L in res.get("signed") or []:
            leg = _legion(fw, L)
            infos.append({
                "legion_id": int(L),
                "show_map": [_own_camp_show_info(data, fw, L)],
                "is_bye": True,
                "commanders": [{"slot_id": _int(k), "uid": _int(v)}
                               for k, v in sorted((leg.get("commanders") or {}).items(),
                                                  key=lambda kv: _int(kv[0])) if _int(v) > 0],
            })
    rank_legion = 1 if infos else 0
    return {
        "code": 0,
        "infos": infos,
        "kingdom_phase": _int(fw.get("phase"), 1),
        "alliance_legion_rank": 1 if (has_res and self_legion) else 0,
        "self_legion": self_legion,
        "self_legion_rank": 1 if self_legion else 0,
        "self_rank": 1 if self_legion else 0,
        "self_exploit": 0,
    }


def _mail_cover(mail: dict) -> dict:
    return features._mail_cover(mail)


def _render_events(events: list[dict], data: dict, now: int) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    fw = data.get("triangle_war") if isinstance(data.get("triangle_war"), dict) else {}
    tl = timeline(data, now)
    for ev in events or []:
        kind = ev.get("kind")
        if kind == "info":
            out.append(("notify_alliance_triangle_war_info",
                        info_payload(fw, data, now, tl)))
        elif kind == "mail":
            mid = _int(ev.get("mid"))
            mail = next((m for m in (data.get("mail", {}).get("mails") or [])
                         if isinstance(m, dict) and _int(m.get("id")) == mid), None)
            if isinstance(mail, dict):
                out.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
    return out


def flush_events(srv, conn, st, now: int | None = None) -> bool:
    data = st.data
    now = _now() if now is None else int(now)
    with st.lock:
        fw = data.get("triangle_war")
        if not isinstance(fw, dict):
            return False
        events = fw.get("events")
        if not isinstance(events, list) or not events:
            return False
        fw["events"] = []
        st.save()
    pushes = _render_events(events, data, now)
    sent = False
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
            sent = True
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[triangle_war push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass
    return sent


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Login-time notify_alliance_triangle_war_info for natural accounts with
    a real alliance; fresh accounts stay at the 56-push baseline."""
    data = state.data if hasattr(state, "data") else state
    if not _natural(data) or _alliance(data) is None:
        return []
    now = _now() if now is None else int(now)
    if hasattr(state, "data"):
        try:
            ensure_state(state, now)
        except Exception as e:  # noqa: BLE001
            print("[triangle_war init_pushes] failed: %r" % (e,), flush=True)
    with state.lock:
        fw = data.get("triangle_war")
        events = []
        if isinstance(fw, dict):
            events = list(fw.get("events") or [])
            fw["events"] = []
            if events:
                state.save()
    rendered = _render_events(events, data, now)
    info = ("notify_alliance_triangle_war_info",
            info_payload(data.get("triangle_war") or _new_state(timeline(data, now)),
                         data, now))
    # Always provide one info push at login; keep any pending mail push(es)
    # generated while offline, but avoid a duplicate info push.
    out = [info]
    for name, payload in rendered:
        if name == "notify_alliance_triangle_war_info":
            continue
        out.append((name, payload))
    return out


# ---------------------------------------------------------------------------
# request parsing helpers
# ---------------------------------------------------------------------------

def _int_list(raw) -> list[int] | None:
    if raw is None:
        return []
    if isinstance(raw, dict):
        # pysproto can decode an auto-map/int-array in either shape.
        vals = []
        for v in raw.values():
            if isinstance(v, dict):
                vals.append(_int(v.get("v", v.get("k", 0))))
            else:
                vals.append(_int(v))
        return vals
    if isinstance(raw, (list, tuple)):
        out = []
        for x in raw:
            if isinstance(x, dict):
                out.append(_int(x.get("v", x.get("k", 0))))
            else:
                try:
                    out.append(int(x))
                except (TypeError, ValueError):
                    return None
        return out
    return None


def _parse_int_map(raw) -> dict[int, int] | None:
    """pair_int_int map: pysproto decoded {k:{k,v}} or Lua-style {k:v}."""
    if raw is None:
        return {}
    out: dict[int, int] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            kk = _int(k)
            if kk <= 0:
                continue
            if isinstance(v, dict):
                vv = _int(v.get("v", v.get("value", 0)))
            else:
                try:
                    vv = int(v)
                except (TypeError, ValueError):
                    return None
            out[kk] = vv
        return out
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if not isinstance(item, dict):
                return None
            kk = _int(item.get("k", item.get("slot_id", 0)))
            if kk <= 0:
                continue
            out[kk] = _int(item.get("v", item.get("uid", 0)))
        return out
    return None


def _parse_uidset(raw) -> set[int]:
    out: set[int] = set()
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                okv = bool(v.get("v", v.get("b", True)))
            else:
                okv = bool(v)
            if okv and _int(k) > 0:
                out.add(_int(k))
    elif isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, dict):
                uid = _int(item.get("uid", item.get("i", 0)))
                if uid > 0 and (item.get("v") is None or bool(item.get("v"))):
                    out.add(uid)
            else:
                u = _int(item)
                if u > 0:
                    out.add(u)
    return out


def _valid_member(data: dict, uid: int) -> bool:
    return _int(uid) > 0 and _int(uid) in _member_uids(data)


def _record_dispatch_change(st, fw: dict, data: dict, now: int, u: int, op: int,
                            legion: int, old_legion: int = 0, old_state: int = 0) -> None:
    rtype = 4 if op in (OP_UNSET_FIGHTER, OP_UNSET_SUBSTITUTE) else 3
    if op in (OP_SET_FIGHTER, OP_SET_SUBSTITUTE):
        if old_state and old_legion == legion and old_state != op:
            rtype = 6
        elif old_legion and old_legion != legion:
            rtype = 5
    _add_record(fw, data, rtype, now, target_uid=int(u), operator=int(op),
                legion=int(legion), old_legion=int(old_legion) if old_legion else None,
                old_state=int(old_state) if old_state else None)


def _find_combatant(fw: dict, uid: int) -> tuple[int, str] | None:
    uid = _int(uid)
    for L in LEGIONS:
        leg = _legion(fw, L)
        if _int(uid) in {_int(k) for k, v in (leg.get("fights") or {}).items() if v}:
            return L, "fighter"
        if _int(uid) in {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}:
            return L, "substitute"
    return None


def _remove_combatant(leg: dict, uid: int) -> tuple[str, int] | None:
    uid_s = str(_int(uid))
    if _int(uid) in {_int(k) for k, v in (leg.get("fights") or {}).items() if v}:
        for k in list(leg["fights"].keys()):
            if _int(k) == _int(uid):
                leg["fights"].pop(k, None)
        return "fighter", OP_SET_FIGHTER
    if _int(uid) in {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}:
        for k in list(leg["substitutes"].keys()):
            if _int(k) == _int(uid):
                leg["substitutes"].pop(k, None)
        return "substitute", OP_SET_SUBSTITUTE
    return None


def _set_combatant_map(m: dict, uid: int) -> None:
    for k in list(m.keys()):
        m.pop(k, None)
    m[str(_int(uid))] = True


def _legion_state(data: dict, fw: dict, legion: int) -> int | None:
    if _int(legion) not in LEGIONS:
        return None
    if not _legion_unlocked(fw, data, int(legion)):
        return None
    return int(legion)


# ---------------------------------------------------------------------------
# handlers: vote / notice / mails
# ---------------------------------------------------------------------------

def _h_vote(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    uids = _uid(data)
    err = _access(data)
    if err:
        return ok(code=err)
    if _furnace_lv(data) < _int(_base().get("player_castlelv"), 16):
        return ok(code=E_COND)
    idxs = _int_list((req or {}).get("indexes"))
    if not idxs or len(set(idxs)) != len(idxs):
        return ok(code=E_COND)
    n_stages = len(_base().get("match_time_stage") or [])
    idxs = sorted(idxs)
    if len(idxs) == 0 or len(idxs) > _int(_base().get("vote_max"), 5):
        return ok(code=E_COND)
    if any(i < 1 or i > n_stages for i in idxs):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_VOTE:
            return ok(code=E_COND)
        uid_s = str(uids)
        before = list((fw.get("vote") or {}).get(uid_s) or [])
        if before == idxs:
            return ok(code=0)
        fw.setdefault("vote", {})[uid_s] = idxs
        st.save()
        st.audit("triangle_war_vote", category="event",
                 before={"uid": uids, "indexes": before},
                 after={"uid": uids, "indexes": idxs},
                 detail={"phase": fw.get("phase"), "count": len(idxs)})
        _event(fw, "info")
    return ok(code=0)


def _h_vote_notice(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_VOTE:
            return ok(code=E_COND)
        if fw.get("is_notice"):
            return ok(code=0)
        fw["is_notice"] = True
        fw["notice_ts"] = int(now)
        st.save()
        st.audit("triangle_war_vote_notice", category="event",
                 before={"is_notice": False}, after={"is_notice": True},
                 detail={"phase": fw.get("phase"), "uid": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _h_send_mail(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    uids_raw = _int_list((req or {}).get("uids"))
    if not uids_raw:
        return ok(code=E_COND)
    kind = "vote" if name == "req_alliance_triangle_send_vote_mail" else "request"
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        stage = _int(fw.get("stage"))
        if kind == "vote" and stage != STAGE_VOTE:
            return ok(code=E_COND)
        if kind == "request" and stage not in (STAGE_SIGNUP, STAGE_MATCHING):
            return ok(code=E_COND)
        members = _member_uids(data)
        targets = sorted({int(u) for u in uids_raw})
        if not targets or any(u not in members for u in targets):
            return ok(code=E_COND)
        mids = []
        for target in targets:
            title = ("Triangle War Vote Notice" if kind == "vote"
                     else "Triangle War Battle Request")
            content = ("%s requests alliance members to vote for Triangle War "
                       "battle time." % _member_name(data, _uid(data))) if kind == "vote" else (
                       "%s asks for support in Triangle War." % _member_name(data, _uid(data)))
            mail = _append_mail_locked(data, now, title, content, [],
                                       deadline=now + 7 * 86400,
                                       extra={"triangle_war_mail": kind,
                                              "phase": fw.get("phase"),
                                              "from_uid": _uid(data)})
            mid = _int(mail.get("id"))
            mids.append(mid)
            if target == _uid(data):
                _event(fw, "mail", mid=mid)
        st.save()
        st.audit("triangle_war_send_%s_mail" % kind, category="event",
                 before={}, after={"targets": targets, "mail_ids": mids},
                 detail={"phase": fw.get("phase"), "from_uid": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


# ---------------------------------------------------------------------------
# handlers: signup / login / allowed / dispatch
# ---------------------------------------------------------------------------

def _h_login_weekly(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        count = _login_count(fw, data)
    return ok(count=count)


def _h_allowed_alliance(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    err = _access(data)
    if err:
        return ok(code=err)
    aid = _int((_alliance(data) or {}).get("aid"))
    return ok(aids=[aid] if aid else [])


def _h_sign_up(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    req = req or {}
    idxs = _int_list(req.get("indexes"))
    legion = _int(req.get("legion"), 0)
    n_stages = len(_base().get("match_time_stage") or [])
    max_idx = _int(_base().get("sign_up_max"), 4)
    if not idxs or len(idxs) > max_idx or len(set(idxs)) != len(idxs):
        return ok(code=E_COND)
    if any(i < 1 or i > n_stages for i in idxs):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        old = list(leg.get("sign_indexes") or [])
        if old == idxs and leg.get("signed"):
            return ok(code=0)
        leg["sign_indexes"] = list(idxs)
        leg["signed"] = True
        leg["signed_ts"] = int(now)
        leg["signed_by"] = _uid(data)
        if not old:
            _add_record(fw, data, 1, now, legion=L,
                        new_index=_int(idxs[0]))
        else:
            _add_record(fw, data, 2, now, legion=L,
                        old_index=_int(old[0]), new_index=_int(idxs[0]))
        st.save()
        st.audit("triangle_war_sign_up", category="event",
                 before={"legion": L, "indexes": old},
                 after={"legion": L, "indexes": list(idxs)},
                 detail={"phase": fw.get("phase"), "signed_by": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _diff_dispatch_maps(st, fw, data, now, legion, old_f, old_s, new_f, new_s) -> None:
    ou = {_int(u) for u in old_f} | {_int(u) for u in old_s}
    nu = {_int(u) for u in new_f} | {_int(u) for u in new_s}
    for u in sorted(ou - nu):
        _record_dispatch_change(st, fw, data, now, u, OP_UNSET_FIGHTER,
                                legion, old_legion=legion)
    for u in sorted(nu - ou):
        op = OP_SET_FIGHTER if u in new_f else OP_SET_SUBSTITUTE
        _record_dispatch_change(st, fw, data, now, u, op, legion)
    for u in sorted(ou & nu):
        was_f = u in {_int(x) for x in old_f}
        is_f = u in {_int(x) for x in new_f}
        if was_f != is_f:
            op = OP_SET_FIGHTER if is_f else OP_SET_SUBSTITUTE
            old_state = OP_SET_FIGHTER if was_f else OP_SET_SUBSTITUTE
            _record_dispatch_change(st, fw, data, now, u, op, legion,
                                    old_legion=legion, old_state=old_state)


def _h_dispatch(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    req = req or {}
    legion = _int(req.get("legion"), 0)
    f_list = _int_list(req.get("fights")) or []
    s_list = _int_list(req.get("substitutes")) or []
    if len(set(f_list)) != len(f_list) or len(set(s_list)) != len(s_list):
        return ok(code=E_COND)
    if set(f_list) & set(s_list):
        return ok(code=E_COND)
    b = _base()
    if len(f_list) > _int(b.get("battle_quantity_limit"), 30) or len(s_list) > _int(b.get("substitute_quantity_limit"), 10):
        return ok(code=E_COND)
    members = _member_uids(data)
    if any(_int(u) not in members or _int(u) <= 0 for u in f_list + s_list):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        if not leg.get("sign_indexes"):
            return ok(code=E_COND)
        forbid = {_int(k) for k, v in (leg.get("forbid_for_battle") or {}).items() if v}
        if any(_int(u) in forbid for u in f_list + s_list):
            return ok(code=E_COND)
        for u in f_list + s_list:
            other = _find_combatant(fw, _int(u))
            if other and other[0] != L:
                return ok(code=E_COND)
        old_f = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        old_s = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        new_f = {_int(u) for u in f_list}
        new_s = {_int(u) for u in s_list}
        if old_f == new_f and old_s == new_s:
            return ok(code=0)
        _diff_dispatch_maps(st, fw, data, now, L, old_f, old_s, new_f, new_s)
        leg["fights"] = {str(u): True for u in sorted(new_f)}
        leg["substitutes"] = {str(u): True for u in sorted(new_s)}
        for k in list((leg.get("ask_for_battle") or {}).keys()):
            if _int(k) in new_f or _int(k) in new_s:
                leg["ask_for_battle"].pop(k, None)
        st.save()
        st.audit("triangle_war_dispatch", category="event",
                 before={"legion": L, "fights": sorted(old_f), "substitutes": sorted(old_s)},
                 after={"legion": L, "fights": sorted(new_f), "substitutes": sorted(new_s)},
                 detail={"phase": fw.get("phase"), "by": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _h_dispatch_operator(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    req = req or {}
    uid = _int(req.get("uid"), 0)
    op = _int(req.get("operator"), 0)
    legion = _int(req.get("legion"), 0)
    if op not in (OP_SET_FIGHTER, OP_UNSET_FIGHTER, OP_SET_SUBSTITUTE, OP_UNSET_SUBSTITUTE):
        return ok(code=E_COND)
    if not _valid_member(data, uid):
        return ok(code=E_COND)
    b = _base()
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        if not leg.get("sign_indexes"):
            return ok(code=E_COND)
        existing = _find_combatant(fw, uid)
        if op in (OP_SET_FIGHTER, OP_SET_SUBSTITUTE):
            if (leg.get("forbid_for_battle") or {}).get(str(uid)):
                return ok(code=E_COND)
            target_key = "fights" if op == OP_SET_FIGHTER else "substitutes"
            role_name = "fighter" if op == OP_SET_FIGHTER else "substitute"
            # same legion/role: idempotent success
            if existing and existing == (L, role_name):
                return ok(code=0)
            # other legion cannot hold the same member
            if existing and existing[0] != L:
                return ok(code=E_COND)
            limit = _int(b.get("battle_quantity_limit"), 30) if target_key == "fights" else _int(b.get("substitute_quantity_limit"), 10)
            cur = {_int(k) for k, v in (leg.get(target_key) or {}).items() if v}
            if uid not in cur and len(cur) >= limit:
                return ok(code=E_COND)
            old_legion = existing[0] if existing else 0
            old_state = OP_SET_FIGHTER if (existing and existing[1] == "fighter") else (OP_SET_SUBSTITUTE if existing else 0)
            if existing:
                _remove_combatant(_legion(fw, existing[0]), uid)
            _set_combatant_map(leg[target_key], uid)
            for k in list((leg.get("ask_for_battle") or {}).keys()):
                if _int(k) == uid:
                    leg["ask_for_battle"].pop(k, None)
            _record_dispatch_change(st, fw, data, now, uid, op, L,
                                    old_legion=old_legion, old_state=old_state)
            before_desc = {"legion": old_legion or None, "role": existing[1] if existing else None}
            after_desc = {"legion": L, "role": role_name}
        else:
            want_role = "fighter" if op == OP_UNSET_FIGHTER else "substitute"
            if not existing or existing[0] != L or existing[1] != want_role:
                return ok(code=E_COND)
            _remove_combatant(leg, uid)
            _record_dispatch_change(st, fw, data, now, uid, op, L)
            before_desc = {"legion": L, "role": want_role}
            after_desc = {"legion": None, "role": None}
        st.save()
        st.audit("triangle_war_dispatch_operator", category="event",
                 before=before_desc, after=after_desc,
                 detail={"phase": fw.get("phase"), "uid": uid, "operator": op,
                         "legion": L, "by": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _h_onekey_dispatch(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    if _furnace_lv(data) < _int(_base().get("player_castlelv"), 16):
        return ok(code=E_COND)
    req = req or {}
    legion = _int(req.get("legion"), 0)
    except_uids = _parse_uidset(req.get("except"))
    b = _base()
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        if _int(fw.get("phase"), 1) <= 1:
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        if not leg.get("sign_indexes"):
            return ok(code=E_COND)
        forbid = {_int(k) for k, v in (leg.get("forbid_for_battle") or {}).items() if v}
        f_lim = _int(b.get("battle_quantity_limit"), 30)
        s_lim = _int(b.get("substitute_quantity_limit"), 10)
        cur_f = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        cur_s = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        cands = []
        for u in _member_uids(data):
            if u in except_uids or u in forbid:
                continue
            if u in cur_f or u in cur_s:
                continue
            ex = _find_combatant(fw, u)
            if ex and ex[0] != L:
                continue
            cands.append(u)
        cands.sort(key=lambda u: (-_member_power(data, u), u))
        added_f, added_s = [], []
        for u in cands:
            if len(cur_f) < f_lim:
                cur_f.add(u)
                added_f.append(u)
            elif len(cur_s) < s_lim:
                cur_s.add(u)
                added_s.append(u)
            else:
                break
        if not added_f and not added_s:
            return ok(code=0)
        old_f = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        old_s = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        # one-key only appends to existing lists in this implementation path
        leg["fights"] = {str(u): True for u in sorted(cur_f)}
        leg["substitutes"] = {str(u): True for u in sorted(cur_s)}
        _add_record(fw, data, 7, now, legion=L)
        st.save()
        st.audit("triangle_war_onekey_dispatch", category="event",
                 before={"legion": L, "fights": sorted(old_f), "substitutes": sorted(old_s)},
                 after={"legion": L, "fights": sorted(cur_f), "substitutes": sorted(cur_s)},
                 detail={"phase": fw.get("phase"), "added_fights": added_f,
                         "added_substitutes": added_s, "excluded": sorted(except_uids),
                         "forbidden": sorted(forbid), "by": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _h_ask_for_battle(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    uid = _uid(data)
    err = _access(data)
    if err:
        return ok(code=err)
    if _furnace_lv(data) < _int(_base().get("player_castlelv"), 16):
        return ok(code=E_COND)
    legion = _int((req or {}).get("legion"), 0)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        if not leg.get("sign_indexes"):
            return ok(code=E_COND)
        if _find_combatant(fw, uid):
            return ok(code=E_COND)
        if (leg.get("ask_for_battle") or {}).get(str(uid)):
            return ok(code=0)
        for n in LEGIONS:
            lg = _legion(fw, n)
            for k in list((lg.get("ask_for_battle") or {}).keys()):
                if _int(k) == uid:
                    lg["ask_for_battle"].pop(k, None)
        leg.setdefault("ask_for_battle", {})[str(uid)] = True
        for k in list((leg.get("forbid_for_battle") or {}).keys()):
            if _int(k) == uid:
                leg["forbid_for_battle"].pop(k, None)
        st.save()
        st.audit("triangle_war_ask_for_battle", category="event",
                 before={}, after={"legion": L, "uid": uid},
                 detail={"phase": fw.get("phase")})
        _event(fw, "info")
    return ok(code=0)


def _parse_forbid_infos(raw) -> list[tuple[int, int]] | None:
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                legion = _int(v.get("legion", v.get("k", k)))
                state = _int(v.get("state", v.get("v", 0)))
            else:
                legion, state = _int(k), _int(v)
            out.append((legion, state))
        return out
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if not isinstance(item, dict):
                return None
            out.append((_int(item.get("legion", 0)), _int(item.get("state", 0))))
        return out
    return None


def _h_forbid_for_battle(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    uid = _uid(data)
    err = _access(data)
    if err:
        return ok(code=err)
    if _furnace_lv(data) < _int(_base().get("player_castlelv"), 16):
        return ok(code=E_COND)
    infos = _parse_forbid_infos((req or {}).get("infos"))
    if not infos:
        return ok(code=E_COND)
    if any(L not in LEGIONS or stt not in (0, 1) for L, stt in infos):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) != STAGE_SIGNUP:
            return ok(code=E_COND)
        # Validate every entry before mutating anything (atomic request).
        ex = _find_combatant(fw, uid)
        for L, stt in infos:
            if _legion_state(data, fw, L) is None:
                return ok(code=E_COND)
            leg = _legion(fw, L)
            if not leg.get("sign_indexes"):
                return ok(code=E_COND)
            if stt and ex and ex[0] == L:
                return ok(code=E_COND)
        changes = []
        for L, stt in infos:
            leg = _legion(fw, L)
            forbid = leg.get("forbid_for_battle") or {}
            cur = bool(forbid.get(str(uid)))
            if stt:
                if not cur:
                    leg.setdefault("forbid_for_battle", {})[str(uid)] = True
                    for k in list((leg.get("ask_for_battle") or {}).keys()):
                        if _int(k) == uid:
                            leg["ask_for_battle"].pop(k, None)
                    changes.append((L, True))
            else:
                if cur:
                    for k in list(forbid.keys()):
                        if _int(k) == uid:
                            forbid.pop(k, None)
                    changes.append((L, False))
        if not changes:
            return ok(code=0)
        st.save()
        st.audit("triangle_war_forbid_for_battle", category="event",
                 before={}, after={"changes": [{"legion": L, "state": s} for L, s in changes]},
                 detail={"phase": fw.get("phase"), "uid": uid})
        _event(fw, "info")
    return ok(code=0)


# ---------------------------------------------------------------------------
# handlers: formations / commander / records / form/settle
# ---------------------------------------------------------------------------

def _h_set_formation(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    fid = _int(req.get("formationid"), 0)
    troop_num = _int(_base().get("troop_num"), 3)
    if fid < 1 or fid > troop_num:
        return ok(code=E_COND)
    hmap = _parse_int_map(req.get("hero_map"))
    if hmap is None:
        return ok(code=E_COND)
    owned = {_int(k) for k in (data.get("heroes") or {}).keys()}
    clean: dict[int, int] = {}
    for pos, hid in hmap.items():
        if pos < 1 or pos > 5:
            return ok(code=E_COND)
        if hid == 0:
            continue
        if hid not in owned:
            return ok(code=E_COND)
        clean[pos] = hid
    if len(set(clean.values())) != len(clean):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        if _int(fw.get("stage")) == STAGE_NOTHING:
            return ok(code=E_COND)
        forms = fw.setdefault("formations", {})
        # a hero cannot be used by two formations at once
        used_elsewhere = set()
        for k, v in forms.items():
            if _int(k) == fid or not isinstance(v, dict):
                continue
            used_elsewhere |= {_int(x) for x in v.values() if _int(x) > 0}
        if used_elsewhere & set(clean.values()):
            return ok(code=E_COND)
        before = dict(forms.get(str(fid)) or {})
        forms[str(fid)] = {str(pos): hid for pos, hid in sorted(clean.items())}
        st.save()
        st.audit("triangle_war_set_formation", category="event",
                 before={"formationid": fid, "hero_map": before},
                 after={"formationid": fid, "hero_map": clean},
                 detail={"phase": fw.get("phase"), "uid": _uid(data),
                         "owned_heroes": sorted(owned)})
        _event(fw, "info")
    return ok(code=0)


def _h_get_formations(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        forms = fw.get("formations") or {}
        out = []
        for fids in sorted(forms.keys(), key=lambda x: _int(x)):
            hm = forms.get(fids) or {}
            if not isinstance(hm, dict):
                continue
            out.append({
                "id": _int(fids),
                "hero_map": [{"k": _int(p), "v": _int(h)}
                             for p, h in sorted(hm.items(), key=lambda kv: _int(kv[0]))
                             if _int(h) > 0],
            })
    return ok(battle_formation=out)


def _h_commander(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    req = req or {}
    legion = _int(req.get("legion"), 0)
    cmds = _parse_int_map(req.get("commanders"))
    if cmds is None or not cmds:
        return ok(code=E_COND)
    if any(slot not in (1, 2) for slot in cmds):
        return ok(code=E_COND)
    if any(v < 0 for v in cmds.values()):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        stage = _int(fw.get("stage"))
        if stage not in (STAGE_SIGNUP, STAGE_MATCHING, STAGE_FIGHTING):
            return ok(code=E_COND)
        L = _legion_state(data, fw, legion)
        if L is None:
            return ok(code=E_COND)
        leg = _legion(fw, L)
        if not leg.get("sign_indexes"):
            return ok(code=E_COND)
        # no active (non-bye) battlefield commander changes
        res = fw.get("result")
        if stage == STAGE_FIGHTING and isinstance(res, dict) and not res.get("bye"):
            return ok(code=E_COND)
        members = _member_uids(data)
        # Build the proposed full map: omitted slots stay unchanged.
        cur = {_int(k): _int(v) for k, v in (leg.get("commanders") or {}).items() if _int(v) > 0}
        new = dict(cur)
        for slot, uid in cmds.items():
            if uid == 0:
                new.pop(slot, None)
            else:
                if uid not in members:
                    return ok(code=E_COND)
                new[slot] = uid
        if len(set(new.values())) != len(new.values()):
            return ok(code=E_COND)
        if new == cur:
            return ok(code=0)
        ops = []
        # Build record (appoint/dismiss/replace per slot touched)
        # Use one record per changed slot from high to low for deterministic ids.
        recs_created = []
        for slot in sorted(cmds):
            old_u = cur.get(slot)
            new_u = new.get(slot)
            if old_u == new_u:
                continue
            if old_u and new_u:
                ops = [{"type": 1, "uid": int(new_u)}, {"type": 2, "uid": int(old_u)}]
                rec = _add_record(fw, data, 9, now, legion=L, target_uid=int(new_u),
                                  commander_opt_infos=ops)
            elif new_u:
                ops = [{"type": 1, "uid": int(new_u)}]
                rec = _add_record(fw, data, 8, now, legion=L, target_uid=int(new_u),
                                  commander_opt_infos=ops)
            else:
                ops = [{"type": 2, "uid": int(old_u)}]
                rec = _add_record(fw, data, 11, now, legion=L, target_uid=int(old_u),
                                  commander_opt_infos=ops)
            recs_created.append({"slot_id": int(slot), "old": old_u, "new": new_u,
                                 "ops": ops, "record_id": rec["id"]})
        leg["commanders"] = {str(s): int(u) for s, u in sorted(new.items())}
        st.save()
        st.audit("triangle_war_appoint_commander", category="event",
                 before={"legion": L, "commanders": cur},
                 after={"legion": L, "commanders": new},
                 detail={"phase": fw.get("phase"), "changes": recs_created,
                         "by": _uid(data)})
        _event(fw, "info")
    return ok(code=0)


def _h_records(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        recs = copy.deepcopy(fw.get("records") or [])
    # client appends server list then reverses it; send chronological order
    return ok(records=recs)


def _h_player_score(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    scores = []
    for u in sorted(_member_uids(data)):
        scores.append({"uid": u, "score": _member_power(data, u)})
    with st.lock:
        ensure_state(st, now)
    return ok(scores=scores)


def _h_get_show_info(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        return show_info_payload(fw, data)


def _settle_lists(fw: dict, data: dict) -> tuple[list[dict], list[dict]]:
    res = fw.get("result") if isinstance(fw.get("result"), dict) else None
    if not res or _int(res.get("phase")) != _int(fw.get("phase")):
        return [], []
    return copy.deepcopy(res.get("player_list") or []), copy.deepcopy(res.get("alliance_list") or [])


def _h_player_settle(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    legion = _int((req or {}).get("legion"), 0)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        res = fw.get("result") if isinstance(fw.get("result"), dict) else None
        if not res or _int(res.get("phase")) != _int(fw.get("phase")):
            return ok(code=E_COND)
        if legion not in (res.get("signed") or []):
            return ok(code=E_COND)
        players, _alliances = _settle_lists(fw, data)
    return ok(data=players)


def _h_alliance_settle(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    legion = _int((req or {}).get("legion"), 0)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        res = fw.get("result") if isinstance(fw.get("result"), dict) else None
        if not res or _int(res.get("phase")) != _int(fw.get("phase")):
            return ok(code=E_COND)
        if legion not in (res.get("signed") or []):
            return ok(code=E_COND)
        _players, alliances = _settle_lists(fw, data)
    return ok(data=alliances)


def _h_like_mvp(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    legion = _int(req.get("legion"), 0)
    rank = _int(req.get("rank"), 0)
    if legion not in LEGIONS or rank < 1 or rank > 3:
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        res = fw.get("result") if isinstance(fw.get("result"), dict) else None
        if not res or _int(res.get("phase")) != _int(fw.get("phase")):
            return ok(code=E_COND)
        if res.get("bye"):
            # no battlefield MVP exists for a bye; do not invent one
            return ok(code=E_COND)
        if legion not in (res.get("signed") or []):
            return ok(code=E_COND)
        players = res.get("player_list") or []
        if rank > len(players):
            return ok(code=E_COND)
    return ok(code=0)


def _h_get_history(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    start = _int(req.get("start"), 0)
    count = _int(req.get("count"), 20) or 20
    count = max(1, min(count, 50))
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        hist = [copy.deepcopy(h) for h in (fw.get("history") or [])
                if isinstance(h, dict) and _int(h.get("index")) > 0]
        hist.sort(key=lambda h: _int(h["index"]), reverse=True)
        if not hist:
            return ok(list=[])
        hi = start if start > 0 else _int(hist[0]["index"])
        rows = [h for h in hist if _int(h["index"]) <= hi][:count]
    return ok(list=rows)


# ---------------------------------------------------------------------------
# dispatch / tick
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is None:
        return ok(code=E_COND)
    return fn(srv, conn, req)


def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    err = _access(data)
    if err:
        return ok(code=err)
    try:
        if name == "req_alliance_triangle_war_vote":
            res = _h_vote(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_vote_notice":
            res = _h_vote_notice(srv, conn, name, req)
        elif name in ("req_alliance_triangle_send_vote_mail",
                      "req_alliance_triangle_send_request_mail"):
            res = _h_send_mail(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_login_weekly":
            res = _h_login_weekly(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_allowed_alliance":
            res = _h_allowed_alliance(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_sign_up":
            res = _h_sign_up(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_dispatch":
            res = _h_dispatch(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_dispatch_operator":
            res = _h_dispatch_operator(srv, conn, name, req)
        elif name == "req_triangle_war_onekey_dispatch":
            res = _h_onekey_dispatch(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_ask_for_battle":
            res = _h_ask_for_battle(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_forbid_for_battle":
            res = _h_forbid_for_battle(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_set_formation":
            res = _h_set_formation(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_get_formations":
            res = _h_get_formations(srv, conn, name, req)
        elif name == "req_triangle_war_alliance_appoint_commander":
            res = _h_commander(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_records":
            res = _h_records(srv, conn, name, req)
        elif name == "req_triangle_war_player_score":
            res = _h_player_score(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_get_show_info":
            res = _h_get_show_info(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_player_settle":
            res = _h_player_settle(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_alliance_settle":
            res = _h_alliance_settle(srv, conn, name, req)
        elif name == "req_triangle_war_like_mvp":
            res = _h_like_mvp(srv, conn, name, req)
        elif name == "req_alliance_triangle_war_get_history":
            res = _h_get_history(srv, conn, name, req)
        else:
            res = ok(code=E_COND)
    finally:
        try:
            flush_events(srv, conn, st, now)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[triangle_war flush] failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass
    return res


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data) or _alliance(data) is None:
        return False
    now = _now() if now is None else int(now)
    try:
        ensure_state(st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[triangle_war tick] ensure failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False
    try:
        return flush_events(srv, conn, st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[triangle_war tick] flush failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in REQ_NAMES:
    if _n in features.HANDLERS or _n in _ORIG or _n.startswith("req_alliance_triangle") or _n.startswith("req_triangle_war"):
        features.HANDLERS[_n] = _make_handler(_n)
