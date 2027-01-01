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

Single-player natural server: only one real alliance exists, so at Fighting
matching there are no opponent alliances or player legions to invent:
  * If the local account is assigned as fighter/substitute for a signed-up
    legion, that legion enters a SOLO WARZONE on the real config map (94
    buildings, 126 edges, 28 NPC rows, 4 NPC groups; NPC guardians are scaled
    by SOLO_NPC_SCALE = 0.15 estimated for a single player) and is_bye = false.
    The client needs match_count >= matching_need_number (15) to enable the
    enter button, so the solo match_count is relaxed to max(actual, 15)
    (estimated); real fights/substitutes are untouched.
  * A signed-up legion without any local combatant resolves as the config bye
    (show_info.is_bye = true, config match_bye_alliance_reward mailed; the
    personal bye reward needs a local combatant and is not invented here).
  * sign_up/legion-2 weekly login thresholds stay config gates (legion 2 is
    locked with a single real member / 40 logins).
Warzone request endpoints (19, tags 15981..16001):
  enter_warzone, map_info, del_watch, march_revive, march_move, quit_warzone,
  march_speedup, score_rank, appoint_lord, march_conscription, march_dismiss,
  march_rush, march_retreat, battle_speedup, apply_for_lord,
  get_building_battle_report, get_player_info_by_appoint,
  get_building_battle_report_detail, heartbeat.
  Notifies pushed: mapobjs, marchs, mapobj_update, march_update, march_del,
  warzone_result, camp_update, player_enter, player_quit, player_food_update,
  player_init, information, player_stat_info_update, player_lord.
  Client rules used from decompiled TriangleWarMapCtrl / BuildingDataBase /
  TriangleWarMapRead: server-authored working marches at own base 101 (one per
  non-empty saved formation, power = player_power / formations, full 3x100000
  soldiers), Dijkstra path on triangle_war_edge, travel = distance / troop_speed
  (rush/retreat x1.5), fuel = sum cost_food (400/s recover, cap 300000),
  battle stage [180, 1020, 1200, 1200]s gates unlock_stage 1..4, battle after
  building fight_time (10s; center 5s), win captures + first-capture extra_goal
  (center 50000) + 10% soldier loss, loss kills 60% and auto-revives after 60s,
  manual revive = 600 food per remaining second, conscription = ceil(missing *
  0.12) food, battle speedup = 5000 diamonds per -1s, march speedup item
  (speedup_items 30 rows; diamond fallback 5 per started minute, estimated),
  score = capture_goal * floor(held seconds) per owned building (client
  GetScore) + extra_score.  Warzone end settles rank 1 alliance reward + rank
  1 personal reward + exploit row matching final exploit (all config pairs),
  mails "Triangle War Reward", pushes warzone_result/camp_update/info, archives
  history entry with score_map/mvp, and advances offline catch-ups at login
  or Monday rollover.

Legacy (non-natural) states delegate to the captured previous handlers.
"""
from __future__ import annotations

import copy
import heapq
import math
import time
from pathlib import Path

import event_force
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
E_ITEM = 51

# WorldMapDefine.triangle_march_state_enum / world_common_def
MARCH_FINISH = 0
MARCH_IDLE = 1
MARCH_MOVING = 2
MARCH_WORKING = 3
MARCH_BATTLING = 4

# world_mapobj.type == strongest_king_building.build_type (401..405);
# BuildingMap[type] nested field name in world_mapobj.
BUILDING_FIELD = {
    401: "map_triangle_base",
    402: "map_triangle_center",
    403: "map_triangle_core",
    404: "map_triangle_city",
    405: "map_triangle_port",
}
WARZONE_CAMP = 1
SOLO_NPC_SCALE = 0.15  # estimated solo scaling of strongest_king_npc.monster_power
SOLDIER_TYPES = (11200, 21200, 31200)

WARZONE_REQ_NAMES = (
    "req_triangle_war_enter_warzone",
    "req_triangle_war_map_info",
    "req_triangle_war_del_watch",
    "req_triangle_war_march_revive",
    "req_triangle_war_march_move",
    "req_triangle_war_quit_warzone",
    "req_triangle_war_march_speedup",
    "req_triangle_war_score_rank",
    "req_triangle_war_appoint_lord",
    "req_triangle_war_march_conscription",
    "req_triangle_war_march_dismiss",
    "req_triangle_war_march_rush",
    "req_triangle_war_march_retreat",
    "req_triangle_war_battle_speedup",
    "req_triangle_war_apply_for_lord",
    "req_triangle_war_get_building_battle_report",
    "req_triangle_war_get_player_info_by_appoint",
    "req_triangle_war_get_building_battle_report_detail",
    "req_triangle_war_heartbeat",
)
# Registered by mock_server's natural cheat gate / features_more; kept here for
# inventory / tests.
WARZONE_CHEAT_NAMES = (
    "req_cheat_create_triangle_warzone",
    "req_cheat_triangle_warzone_set_food",
    "req_cheat_triangle_war_set_formation",
    "req_cheat_triangle_war_get_warzone_id",
    "req_cheat_triangle_war_add_alliance_score",
    "req_cheat_triangle_war_add_player_exploit",
)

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
_ORIG = {n: features.HANDLERS.get(n) for n in (REQ_NAMES + WARZONE_REQ_NAMES)}
_BUILDING_IDX: dict | None = None
_GRAPH: dict | None = None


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


def _building_idx() -> dict:
    global _BUILDING_IDX
    if _BUILDING_IDX is None:
        _BUILDING_IDX = {int(b["id"]): b for b in (config().get("buildings") or [])
                         if isinstance(b, dict) and _int(b.get("id")) > 0}
    return _BUILDING_IDX


def _building_cfg(bid) -> dict | None:
    return _building_idx().get(_int(bid))


def _map_pos(bid) -> list[float]:
    row = (config().get("map_buildings") or {}).get(str(_int(bid))) or {}
    pos = row.get("pos") or [70.5, 0.0, 68.5]
    return [float(pos[0]) if len(pos) > 0 else 0.0,
            float(pos[1]) if len(pos) > 1 else 0.0,
            float(pos[2]) if len(pos) > 2 else 0.0]


def _graph() -> dict[int, list[tuple[int, int, int]]]:
    """bid -> [(to, distance, cost_food)] built from triangle_war_edge."""
    global _GRAPH
    if _GRAPH is None:
        g: dict[int, list] = {}
        for e in (config().get("edges") or {}).values():
            if not isinstance(e, dict):
                continue
            u, v = _int(e.get("from")), _int(e.get("to"))
            if u <= 0 or v <= 0:
                continue
            d, food = _int(e.get("distance"), 60), _int(e.get("cost_food"), 1500)
            g.setdefault(u, []).append((v, d, food))
            if _int(e.get("bidirect"), 0) != 0:
                g.setdefault(v, []).append((u, d, food))
        _GRAPH = g
    return _GRAPH


def _shortest_path(src: int, dst: int) -> dict | None:
    """Dijkstra on triangle_war_edge (distance weight).  Returns
    {nodes:[...excluding src], dist, food, times:[ms per edge]} or None."""
    src, dst = _int(src), _int(dst)
    if src == dst:
        return {"nodes": [], "dist": 0, "food": 0, "times": []}
    g = _graph()
    if src not in g or dst not in g:
        return None
    speed = max(1, _int(_base().get("troop_speed"), 11))
    best = {src: (0, 0, [])}  # node -> (dist, food, nodes)
    prev: dict[int, tuple[int, int, int]] = {}  # node -> (prev, dist, food)
    heap = [(0, 0, src, [])]
    while heap:
        dist, food, u, nodes = heapq.heappop(heap)
        if u == dst:
            times = []
            cur = dst
            chain = []
            while cur != src:
                p, _, _fd = prev[cur]
                # edge distance from best? store distance in prev tuple
                chain.append((cur, p))
                cur = p
            # rebuild edge distances from g
            for a, b in reversed(chain):
                ed = next((dd for (vv, dd, _ff) in g[a] if vv == b), 0)
                times.append(max(1, int(math.ceil(ed / float(speed) * 1000.0))))
            return {"nodes": nodes, "dist": dist, "food": food, "times": times}
        if dist > best.get(u, (10**18,))[0]:
            continue
        for v, d, fd in g.get(u, []):
            nd, nf = dist + d, food + fd
            if nd < best.get(v, (10**18, 0, []))[0]:
                best[v] = (nd, nf, nodes + [v])
                prev[v] = (u, nd, nf)
                heapq.heappush(heap, (nd, nf, v, nodes + [v]))
    return None


def _npc_for_building(bid: int) -> dict:
    """Map strongest_king_building.npc_id (1..4 group) to a row of
    strongest_king_npc; deterministic per building id."""
    cfg = _building_cfg(bid) or {}
    g = _int(cfg.get("npc_id"), 0)
    if g <= 0:
        return {}
    rows = sorted((v for v in (config().get("npcs") or {}).values()
                   if isinstance(v, dict) and _int(v.get("group")) == g),
                  key=lambda v: _int(v.get("id")))
    if not rows:
        return {}
    return rows[_int(bid) % len(rows)]


def _npc_power(bid: int) -> int:
    return _int(_npc_for_building(bid).get("monster_power"))


def _npc_soldier_total(bid: int) -> int:
    n = _npc_for_building(bid)
    sol = n.get("soldier") or []
    if isinstance(sol, list) and len(sol) >= 3:
        # [soldier_id, count, ...] or [id, flag, count, ...]
        if len(sol) % 3 == 0:
            return sum(_int(sol[i + 2]) for i in range(0, len(sol), 3))
        if len(sol) % 2 == 0:
            return sum(_int(sol[i + 1]) for i in range(0, len(sol), 2))
    return 90000


def _stage_cumulative() -> list[int]:
    out, s = [], 0
    for x in (_base().get("battle_stage_time") or [180, 1020, 1200, 1200]):
        s += _int(x)
        out.append(s)
    return out


def _wz_stage(wz: dict, now: int) -> int:
    elapsed = max(0, int(now) - _int(wz.get("start")))
    cum = _stage_cumulative()
    for i, c in enumerate(cum, 1):
        if elapsed < c:
            return i
    return 5


def _battle_stage_end(wz: dict, now: int) -> int:
    """End timestamp (seconds) of the current battle stage."""
    start = _int(wz.get("start"))
    elapsed = max(0, int(now) - start)
    for c in _stage_cumulative():
        if elapsed < c:
            return start + c
    return _int(wz.get("end"))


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
        "warzone": None, "history": [], "stage_history": [], "events": [],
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
        "warzone": None, "history": [], "events": [],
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
# warzone (solo config battlefield: 94 buildings / 126 edges / NPC guardians)
# ---------------------------------------------------------------------------

def _wz_limit() -> int:
    nums = _base().get("soldier_num") or [100000, 100000, 100000]
    return sum(_int(x) for x in nums)


def _wz_full_soldiers() -> list[dict]:
    nums = _base().get("soldier_num") or [100000, 100000, 100000]
    out = []
    for i, sid in enumerate(SOLDIER_TYPES):
        cnt = _int(nums[i]) if i < len(nums) else 100000
        out.append({"id": int(sid), "count": max(0, cnt)})
    return out


def _wz_soldier_total(m: dict) -> int:
    return sum(_int(s.get("count")) for s in (m.get("soldiers") or [])
               if isinstance(s, dict))


def _wz_update_power(m: dict) -> None:
    lim = max(1, _wz_limit())
    base_power = max(1, _int(m.get("base_power"), 1))
    m["origin_power"] = base_power
    if _int(m.get("state")) == MARCH_IDLE:
        m["power"] = 0
    else:
        m["power"] = max(0, int(base_power * _wz_soldier_total(m) // lim))


def _wz_apply_losses(m: dict, ratio: float) -> int:
    total = _wz_soldier_total(m)
    if total <= 0 or ratio <= 0:
        return 0
    loss = min(total, int(math.ceil(total * float(ratio))))
    left = loss
    for s in reversed(m.get("soldiers") or []):
        take = min(_int(s.get("count")), left)
        s["count"] = _int(s.get("count")) - take
        left -= take
        if left <= 0:
            break
    _wz_update_power(m)
    return loss


def _wz_food_sync(wz: dict, now: int) -> None:
    f = wz.get("food") or {}
    last = _int(f.get("last_ts"), now)
    if int(now) > last:
        f["value"] = min(_int(f.get("max"), 300000),
                         _int(f.get("value")) + _int(f.get("recover"), 400) * (int(now) - last))
        f["last_ts"] = int(now)
    wz["food"] = f


def _wz_food_payload(wz: dict, now: int) -> dict:
    _wz_food_sync(wz, now)
    f = wz.get("food") or {}
    return {"food_value": _int(f.get("value")), "pre_recover_value": _int(f.get("recover"), 400),
            "last_time": int(now)}


def _wz_food_spend(wz: dict, now: int, cost: int) -> bool:
    _wz_food_sync(wz, now)
    f = wz.get("food") or {}
    if _int(f.get("value")) < int(cost):
        return False
    f["value"] = _int(f.get("value")) - int(cost)
    return True


def _wz_score_ms(wz: dict, up_to_ms: int) -> int:
    end_ms = _int(wz.get("end")) * 1000
    upto = max(0, min(int(up_to_ms), end_ms))
    score = int(wz.get("extra_score") or 0)
    aid = _int(wz.get("own_aid"))
    for bid_s, b in (wz.get("buildings") or {}).items():
        if _int(b.get("aid")) != aid or not _int(b.get("defense_begin_ms")):
            continue
        cfg = _building_cfg(bid_s) or {}
        held = max(0, upto - _int(b.get("defense_begin_ms")))
        # client GetScore: capture_goal * floor(held_seconds) per building
        score += _int(cfg.get("capture_goal"), 0) * (held // 1000)
    return int(score)


def _wz_score_now(wz: dict, now: int) -> int:
    return _wz_score_ms(wz, int(now) * 1000)


def _wz_stat_list_now(wz: dict, now: int) -> list[dict]:
    score = _wz_score_now(wz, now)
    return [{"type": 100, "count": score}, {"type": 101, "count": _int(wz.get("kills"))},
            {"type": 102, "count": _int(wz.get("dead"))},
            {"type": 103, "count": _int(wz.get("assist"))},
            {"type": 104, "count": int(now)}]


def _wz_owned_buildings(wz: dict) -> list[int]:
    aid = _int(wz.get("own_aid"))
    return sorted(_int(k) for k, b in (wz.get("buildings") or {}).items()
                  if _int(b.get("aid")) == aid)


def _wz_find_march(wz: dict, mid) -> dict | None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    return m if isinstance(m, dict) and _int(m.get("owner")) == _int(wz.get("own_uid")) else None


def _wz_create_marches_locked(fw: dict, wz: dict, data: dict) -> list[int]:
    """Create one march per non-empty saved formation at own camp base 101."""
    forms = fw.get("formations") or {}
    troop_num = _int(_base().get("troop_num"), 3)
    squads = []
    for fid in range(1, troop_num + 1):
        fmap = forms.get(str(fid))
        if not isinstance(fmap, dict) or not fmap:
            continue
        heroes = []
        for pos_s, hid in sorted(fmap.items(), key=lambda kv: _int(kv[0])):
            hid = _int(hid)
            if hid <= 0:
                continue
            h = (data.get("heroes") or {}).get(str(hid)) or {}
            heroes.append({"pos": _int(pos_s), "id": hid, "lv": max(1, _int(h.get("lev"), 1)),
                           "training_lv": _int(h.get("training_lev", h.get("training_lv", 0))),
                           "star": _int(h.get("star"))})
        if heroes:
            squads.append((fid, heroes))
    if not squads:
        return []
    uid = _uid(data)
    existing = {_int(m.get("formationid")) for m in (wz.get("marches") or {}).values()
                if isinstance(m, dict)}
    player_power = _member_power(data, uid)
    share = max(1, int(player_power) // max(1, len(squads)))
    base_bid = str(_int(wz.get("own_base"), 101))
    base_b = wz["buildings"].setdefault(base_bid, {})
    base_b.setdefault("defenses", {})
    created = []
    for fid, heroes in squads:
        if fid in existing:
            continue
        mid = _int(wz.get("next_march_id"), 1)
        wz["next_march_id"] = mid + 1
        m = {
            "id": mid, "owner": uid, "formationid": int(fid), "camp": WARZONE_CAMP,
            "state": MARCH_WORKING, "startpointid": _int(wz.get("own_base"), 101),
            "endpointid": _int(wz.get("own_base"), 101),
            "start_ms": 0, "end_ms": 0, "arrive_ms": 0, "path": [], "move_rate": 0.0,
            "base_power": share, "power": share, "origin_power": share,
            "heroes": heroes, "soldiers": _wz_full_soldiers(),
            "mode": "normal",
        }
        wz["marches"][str(mid)] = m
        base_b["defenses"][str(mid)] = uid
        created.append(mid)
    return created


def _new_warzone_locked(st, fw: dict, data: dict, legion: int, cycle_start: int,
                        start: int, end: int, now: int) -> dict:
    b = _base()
    a = _alliance(data) or {}
    aid = _int(a.get("aid"))
    uid = _uid(data)
    start_ms = int(start) * 1000
    buildings = {}
    for bid, cfg in _building_idx().items():
        is_base = int(bid) == 101
        buildings[str(bid)] = {
            "aid": aid if is_base else 0,
            "defense_begin_ms": start_ms if is_base else 0,
            "first_captured": bool(is_base),
            "lord": 0, "is_monster": bool((not is_base) and _int(cfg.get("npc_id")) > 0),
            "attacks": {}, "defenses": {}, "next_battle_ms": 0, "applications": [],
        }
    wz = {
        "legion": int(legion), "camp": WARZONE_CAMP, "own_aid": aid, "own_uid": uid,
        "cycle_start": int(cycle_start), "start": int(start), "end": int(end),
        "own_base": 101, "entered": False, "enter_ts": 0, "quit_cd": 0,
        "settled": False, "settled_ts": 0, "reward_mail_id": 0,
        "last_tick_ms": start_ms,
        "food": {"value": _int(b.get("default_res"), 100000),
                 "last_ts": int(start), "recover": _int(b.get("res_recover"), 400),
                 "max": _int(b.get("res_max"), 300000)},
        "kills": 0, "dead": 0, "assist": 0, "extra_score": 0,
        "buildings": buildings, "marches": {}, "next_march_id": 1,
        "reports": {}, "report_details": {}, "next_report_id": 1,
        "information": [], "next_info_id": 1, "mvp_likes": {},
    }
    fw["warzone"] = wz
    made = _wz_create_marches_locked(fw, wz, data)
    st.audit("triangle_war_warzone_init", category="event", before={},
             after={"phase": fw.get("phase"), "legion": int(legion),
                    "start": int(start), "end": int(end), "marches": made},
             detail={"buildings": len(buildings), "own_base": 101, "aid": aid,
                     "formation_marches": made, "food": copy.deepcopy(wz["food"]),
                     "solo_npc_scale": SOLO_NPC_SCALE})
    return wz


def _wz_push(fw: dict, name: str, payload: dict) -> None:
    _event(fw, "push", name=name, data=payload)


def _wz_march_payload(m: dict) -> dict:
    return {
        "id": _int(m.get("id")), "owner": _int(m.get("owner")),
        "startpointid": _int(m.get("startpointid")), "endpointid": _int(m.get("endpointid")),
        "starttime": _int(m.get("start_ms")), "endtime": _int(m.get("end_ms")),
        "path": [{"dst": _int(p.get("dst")), "t": _int(p.get("t"))}
                 for p in (m.get("path") or []) if isinstance(p, dict)],
        "state": _int(m.get("state")),
        "squad_list": {
            "hero": [dict(h) for h in (m.get("heroes") or [])],
            "soldier": [{"id": _int(s.get("id")), "count": _int(s.get("count"))}
                        for s in (m.get("soldiers") or []) if isinstance(s, dict)],
        },
        "camp": _int(m.get("camp"), WARZONE_CAMP),
        "equiped_skin": [],
        "power": _int(m.get("power")), "formationid": _int(m.get("formationid")),
        "move_rate": float(m.get("move_rate") or 0.0),
        "origin_power": _int(m.get("origin_power")),
    }


def _wz_march_update_push(fw: dict, wz: dict, mid) -> None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    if not isinstance(m, dict):
        return
    _wz_push(fw, "notify_triangle_war_march_update",
             {"id": _int(mid), "owner": _int(m.get("owner")),
              "change": _wz_march_payload(m), "del": {}})


def _wz_march_add_push(fw: dict, wz: dict, mid) -> None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    if isinstance(m, dict):
        _wz_push(fw, "notify_triangle_war_march_add", {"march": _wz_march_payload(m)})


def _wz_march_del_push(fw: dict, owner: int, mid) -> None:
    _wz_push(fw, "notify_triangle_war_march_del", {"id": _int(mid), "owner": _int(owner)})


def _wz_npc_march_payload(bid: int) -> dict:
    """world_march_detail for a neutral building's NPC guardian.  Client
    TriangleWarBuildingDataBase.UpdateNpcMarchMap keys it by id ==
    defenses[i].march_id (strongest_king_npc row id) and reads soldier_map
    for the defender card (TriangleWarBuildingInfoWarItem)."""
    npc = _npc_for_building(bid)
    if not npc:
        return {}
    sol = npc.get("soldier") or []
    smap = []
    if isinstance(sol, list):
        for i in range(0, len(sol) - 2, 3):
            sid, flag, cnt = _int(sol[i]), _int(sol[i + 1]), _int(sol[i + 2])
            if sid > 0 and cnt > 0:
                smap.append({"id": sid, "star": flag, "count": cnt})
    return {
        "owner": 0, "id": _int(npc.get("id")), "hero_map": [], "soldier_map": smap,
        "state": 0, "nickName": str(npc.get("name") or ""), "abbr": "", "aid": 0,
        "persons_max": 1, "power": _int(npc.get("monster_power")), "troop_limit": 0,
        "mass_soldier_max_num": 0,
    }


def _wz_building_payload(wz: dict, bid) -> dict:
    bid = _int(bid)
    cfg = _building_cfg(bid) or {}
    b = (wz.get("buildings") or {}).get(str(bid)) or {}
    field = BUILDING_FIELD.get(_int(cfg.get("build_type")), "map_triangle_city")
    npc_alive = bool(b.get("is_monster")) and _int(cfg.get("npc_id")) > 0
    npc_pid = _int(_npc_for_building(bid).get("id")) if npc_alive else 0
    defenses = []
    if npc_alive and npc_pid > 0:
        # NPC guardian as first defender (uid 0, is_monster true, march_id =
        # strongest_king_npc id); client pool copies soldier_map from
        # monsters_list into the defender card.
        defenses.append({"uid": 0, "march_id": npc_pid, "is_monster": True})
    for mid_s, uid in sorted((b.get("defenses") or {}).items(), key=lambda kv: _int(kv[0])):
        if str(_int(mid_s)) in (wz.get("marches") or {}):
            defenses.append({"uid": _int(uid), "march_id": _int(mid_s), "is_monster": False})
    attacks = []
    for mid_s, uid in sorted((b.get("attacks") or {}).items(), key=lambda kv: _int(kv[0])):
        if str(_int(mid_s)) in (wz.get("marches") or {}):
            attacks.append({"uid": _int(uid), "march_id": _int(mid_s), "is_monster": False})
    monsters = [_wz_npc_march_payload(bid)] if (npc_alive and npc_pid > 0) else []
    nested = {
        "defenses": defenses, "attacks": attacks, "monsters_list": monsters, "monsters_lounge": [],
        "next_battle_time": _int(b.get("next_battle_ms")),
        "is_monster": npc_alive, "monster_revive_time": 0,
    }
    if _int(b.get("aid")):
        nested["aid"] = _int(b.get("aid"))
    if _int(b.get("defense_begin_ms")):
        nested["defense_begin_time"] = _int(b.get("defense_begin_ms"))
    if _int(b.get("lord")):
        nested["lord"] = _int(b.get("lord"))
    pos = _map_pos(bid)
    return {"id": bid, "type": _int(cfg.get("build_type"), 404),
            "point": {"x": pos[0], "y": pos[2]}, field: nested}


def _wz_building_update_push(fw: dict, wz: dict, bid) -> None:
    ch = _wz_building_payload(wz, bid)
    _wz_push(fw, "notify_triangle_war_mapobj_update",
             {"id": _int(bid), "type": _int(ch.get("type"), 404), "change": ch, "del": {}})


def _wz_camp_payload(fw: dict, wz: dict, data: dict, now: int) -> dict:
    a = _alliance(data) or {}
    leg = _legion(fw, _int(wz.get("legion"), 1))
    score = _wz_score_now(wz, now)
    return {
        "camp": WARZONE_CAMP, "aid": _int(wz.get("own_aid")), "kid": live_state.WORLD_KID,
        "abbr": str(a.get("abbr") or ""), "aname": str(a.get("name") or ""),
        "flag": _flag1(a), "flag_bg": _flag_bg1(a),
        "stat": [{"type": 200, "count": score}],
        "commanders": [{"k": _int(slot), "v": _int(uid)}
                       for slot, uid in sorted((leg.get("commanders") or {}).items(),
                                               key=lambda kv: _int(kv[0])) if _int(uid) > 0],
    }


def _wz_camp_push(fw: dict, wz: dict, data: dict, now: int) -> None:
    _wz_push(fw, "notify_triangle_war_camp_update",
             {"camp": WARZONE_CAMP, "camp_data": _wz_camp_payload(fw, wz, data, now)})


def _wz_food_push(fw: dict, wz: dict, now: int) -> None:
    _wz_push(fw, "notify_triangle_war_player_food_update",
             {"food_info": _wz_food_payload(wz, now)})


def _wz_stat_push(fw: dict, wz: dict, now: int) -> None:
    _wz_push(fw, "notify_triangle_war_player_stat_info_update",
             {"stat": _wz_stat_list_now(wz, now)})


def _wz_info_push(fw: dict, wz: dict, typ: int, now: int, **fields) -> None:
    iid = _int(wz.get("next_info_id"), 1)
    wz["next_info_id"] = iid + 1
    info = {"type": int(typ), "id": iid, "time": int(now)}
    info.update(fields)
    wz.setdefault("information", []).append(info)
    del wz["information"][:-50]
    _wz_push(fw, "notify_triangle_war_information", {"infos": [info]})


def _wz_remove_from_buildings(wz: dict, mid) -> None:
    mid_s = str(_int(mid))
    for b in (wz.get("buildings") or {}).values():
        if isinstance(b, dict):
            (b.get("defenses") or {}).pop(mid_s, None)
            (b.get("attacks") or {}).pop(mid_s, None)


def _wz_full_restore(m: dict, wz: dict) -> None:
    base = _int(wz.get("own_base"), 101)
    m["soldiers"] = _wz_full_soldiers()
    m["state"] = MARCH_WORKING
    m["startpointid"] = base
    m["endpointid"] = base
    m["start_ms"] = 0
    m["end_ms"] = 0
    m["arrive_ms"] = 0
    m["path"] = []
    m["move_rate"] = 0.0
    m["mode"] = "normal"
    _wz_update_power(m)
    base_b = wz["buildings"].setdefault(str(base), {})
    base_b.setdefault("defenses", {})[str(_int(m.get("id")))] = _int(m.get("owner"))
    base_b.setdefault("attacks", {}).pop(str(_int(m.get("id"))), None)


def _wz_settle_lists(fw: dict, wz: dict, data: dict, now: int) -> tuple[list[dict], list[dict]]:
    uid = _uid(data)
    aid = _int(wz.get("own_aid"))
    score = _wz_score_now(wz, min(int(now), _int(wz.get("end"))))
    players = []
    if wz.get("entered"):
        players.append({"uid": uid, "aid": aid,
                        "stat": [{"type": 100, "count": score},
                                 {"type": 101, "count": _int(wz.get("kills"))},
                                 {"type": 102, "count": _int(wz.get("dead"))},
                                 {"type": 103, "count": _int(wz.get("assist"))},
                                 {"type": 104, "count": int(now)}]})
    alliances = [{"aid": aid, "stat": [{"type": 200, "count": score}],
                  "occupy_building": _wz_owned_buildings(wz)}]
    return players, alliances


def _wz_make_report_locked(fw: dict, wz: dict, data: dict, bid: int, m: dict,
                           win: bool, ts_ms: int, npc_power_eff: int,
                           before_total: int, lost: int,
                           atk_power: int | None = None,
                           report_payload: dict | None = None) -> int:
    rid = _int(wz.get("next_report_id"), 1)
    wz["next_report_id"] = rid + 1
    a = _alliance(data) or {}
    if atk_power is None:
        atk_power = _int(m.get("power"))
    rec = {
        "time": int(ts_ms // 1000), "win": bool(win), "atk_uid": _int(m.get("owner")),
        "atk_formation_id": _int(m.get("formationid")),
        "atk_abbr": str(a.get("abbr") or ""), "atk_camp": WARZONE_CAMP,
        "atk_power": int(atk_power), "atk_total_soldier_count": int(before_total),
        "atk_loss_soldier_count": int(lost), "def_uid": 0, "def_formation_id": 0,
        "def_abbr": "", "def_camp": 0, "def_power": int(npc_power_eff),
        "def_total_soldier_count": _npc_soldier_total(bid),
        "def_loss_soldier_count": _npc_soldier_total(bid) if win else 0,
        "def_is_npc": True, "report_id": rid,
    }
    lst = wz.setdefault("reports", {}).setdefault(str(int(bid)), [])
    lst.append(rec)
    del lst[:-50]
    wz.setdefault("report_details", {})[str(rid)] = {
        "report_id": rid, "bid": int(bid), "win": bool(win), "time": int(ts_ms // 1000),
        "atk_uid": _int(m.get("owner")), "atk_name": _member_name(data, _int(m.get("owner"))),
        "atk_abbr": str(a.get("abbr") or ""), "atk_power": int(atk_power),
        "atk_heroes": copy.deepcopy(m.get("heroes") or []),
        "atk_soldiers": copy.deepcopy(m.get("soldiers") or []),
        "atk_loss": int(lost),
        "def_power": int(npc_power_eff), "npc_name": str(_npc_for_building(bid).get("name") or ""),
    }
    if isinstance(report_payload, dict) and report_payload:
        wz["report_details"][str(rid)]["report_payload"] = report_payload
    return rid


def _warzone(fw: dict) -> dict | None:
    wz = fw.get("warzone")
    return wz if isinstance(wz, dict) else None


def _wz_advance_locked(st, fw: dict, data: dict, now: int) -> bool:
    """Process march arrivals, battles and auto-revives up to min(now,end),
    then settle rewards at battlefield end.  Runs inside ensure_state lock."""
    wz = _warzone(fw)
    if not wz:
        return False
    changed = False
    _wz_food_sync(wz, int(now))
    now_ms = int(now) * 1000
    end_ms = _int(wz.get("end")) * 1000
    target_ms = min(now_ms, end_ms)
    guard = 0
    while guard < 1000:
        guard += 1
        due_ms = None
        kind = None
        key = None
        for mid_s, m in (wz.get("marches") or {}).items():
            if not isinstance(m, dict):
                continue
            stt = _int(m.get("state"))
            if stt == MARCH_MOVING and 0 < _int(m.get("arrive_ms")) <= target_ms:
                t = _int(m.get("arrive_ms"))
                if due_ms is None or t < due_ms:
                    due_ms, kind, key = t, "arrive", mid_s
            elif stt == MARCH_IDLE and 0 < _int(m.get("end_ms")) <= target_ms:
                t = _int(m.get("end_ms"))
                if due_ms is None or t < due_ms:
                    due_ms, kind, key = t, "revive", mid_s
        for bid_s, b in (wz.get("buildings") or {}).items():
            bt = _int(b.get("next_battle_ms"))
            if bt > 0 and bt <= target_ms and (b.get("attacks") or {}):
                if due_ms is None or bt < due_ms:
                    due_ms, kind, key = bt, "battle", bid_s
        if due_ms is None:
            break
        if kind == "arrive":
            _wz_arrive_locked(st, fw, data, wz, key, int(due_ms))
        elif kind == "revive":
            _wz_auto_revive_locked(st, fw, data, wz, key, int(due_ms))
        else:
            _wz_resolve_battle_locked(st, fw, data, wz, int(key), int(due_ms))
        changed = True
    if _int(wz.get("last_tick_ms")) < target_ms:
        wz["last_tick_ms"] = target_ms
        changed = True
    if int(now) >= _int(wz.get("end")) and not wz.get("settled"):
        _wz_finalize_locked(st, fw, data, now)
        changed = True
    return changed


def _wz_arrive_locked(st, fw: dict, data: dict, wz: dict, mid, ts_ms: int) -> None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    if not isinstance(m, dict) or _int(m.get("state")) != MARCH_MOVING:
        return
    dest = _int(m.get("endpointid"))
    cfg = _building_cfg(dest) or {}
    b = wz["buildings"].setdefault(str(dest), {})
    m["path"] = []
    m["start_ms"] = 0
    m["end_ms"] = 0
    m["arrive_ms"] = 0
    m["move_rate"] = 0.0
    m["startpointid"] = dest
    m["endpointid"] = dest
    m["mode"] = "normal"
    if _int(b.get("aid")) == _int(wz.get("own_aid")):
        m["state"] = MARCH_WORKING
        _wz_update_power(m)
        b.setdefault("defenses", {})[str(_int(mid))] = _int(m.get("owner"))
        (b.get("attacks") or {}).pop(str(_int(mid)), None)
        _wz_march_update_push(fw, wz, mid)
        _wz_building_update_push(fw, wz, dest)
        st.audit("triangle_war_march_arrive", category="event",
                 before={"march_id": _int(mid), "state": MARCH_MOVING},
                 after={"march_id": _int(mid), "state": MARCH_WORKING, "building": dest},
                 detail={"kind": "garrison", "ts_ms": int(ts_ms)})
        return
    m["state"] = MARCH_BATTLING
    _wz_update_power(m)
    b.setdefault("attacks", {})[str(_int(mid))] = _int(m.get("owner"))
    if not _int(b.get("next_battle_ms")):
        fight_s = max(1, _int(cfg.get("fight_time"), 10))
        b["next_battle_ms"] = int(ts_ms) + fight_s * 1000
    _wz_march_update_push(fw, wz, mid)
    _wz_building_update_push(fw, wz, dest)
    st.audit("triangle_war_march_arrive", category="event",
             before={"march_id": _int(mid), "state": MARCH_MOVING},
             after={"march_id": _int(mid), "state": MARCH_BATTLING, "building": dest},
             detail={"kind": "attack", "next_battle_ms": _int(b.get("next_battle_ms")),
                     "ts_ms": int(ts_ms), "npc_id": _int(cfg.get("npc_id"))})


def _wz_auto_revive_locked(st, fw: dict, data: dict, wz: dict, mid, ts_ms: int) -> None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    if not isinstance(m, dict) or _int(m.get("state")) != MARCH_IDLE:
        return
    _wz_remove_from_buildings(wz, mid)
    _wz_full_restore(m, wz)
    _wz_march_update_push(fw, wz, mid)
    _wz_building_update_push(fw, wz, _int(wz.get("own_base"), 101))
    st.audit("triangle_war_march_auto_revive", category="event",
             before={"march_id": _int(mid), "state": MARCH_IDLE},
             after={"march_id": _int(mid), "state": MARCH_WORKING},
             detail={"ts_ms": int(ts_ms), "building": _int(wz.get("own_base"), 101)})


def _wz_attack_army_spec(att) -> tuple[list, list]:
    """Combine the attacking marches into one engine army: distinct heroes in
    up to 5 slots (march id order, march hero order) + summed soldier counts
    per soldier id across all attacking marches."""
    pairs: list = []
    used = set()
    agg: dict[int, int] = {}
    ordered = sorted(att or [], key=lambda x: _int(x[0]))
    for _mid, m in ordered:
        for s in (m.get("soldiers") or []):
            if not isinstance(s, dict):
                continue
            sid = _int(s.get("id")); cnt = _int(s.get("count"))
            if sid > 0 and cnt > 0:
                agg[sid] = agg.get(sid, 0) + cnt
    for _mid, m in ordered:
        for h in (m.get("heroes") or []):
            if not isinstance(h, dict):
                continue
            hid = _int(h.get("id"))
            if hid <= 0 or hid in used:
                continue
            used.add(hid)
            pairs.append([len(pairs) + 1, hid])
            if len(pairs) >= 5:
                break
        if len(pairs) >= 5:
            break
    soldiers = [{"id": sid, "count": cnt}
                for sid, cnt in sorted(agg.items()) if cnt > 0]
    return pairs, soldiers


def _wz_default_soldier_id(stype: int) -> int:
    try:
        import arena_slg as _ar
        return _ar._default_soldier_id(stype)
    except Exception:  # noqa: BLE001
        return int(stype) * 10000 + 100


def _wz_report_meta(player: dict, member_id: int, heroes: list, experts: list,
                    equipment_info: list, alloc: list, soldier_ids: dict,
                    ext_soldier_skills: list | None = None) -> dict:
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {"player": player, "member_id": int(member_id), "heroes": heroes,
            "experts": experts, "equipment_info": equipment_info,
            "ext_soldier_skills": ext_soldier_skills or [], "buff": [], "slots": slots,
            "soldier_ids": soldier_ids}


def _wz_build_report_payload(data: dict, wz: dict, bid: int, duel: dict, *,
                             seed: int, win: bool, pairs: list, eff: int,
                             total_power: int, atk_uid: int, atk_name: str,
                             atk_abbr: str, member_id: int,
                             npc_name: str) -> dict | None:
    """Engine duel result -> full battle_report payload.

    atk side = real attacking army (hero_recon_info from state + engine alloc
    slots); def side = projected NPC mirror (same slot layout, no heroes,
    default config soldier ids per army type, power = effective NPC power)."""
    try:
        import battle_stats as _bs
        import arena_slg as _ar
        if not (duel.get("result") or {}).get("units"):
            return None
        a_heroes = []
        for pos, hid in pairs or []:
            info = _bs.hero_recon_info(data, hid, idx=_int(pos))
            if info:
                a_heroes.append(info)
        a_heroes.sort(key=lambda h: h["idx"])
        lv = 30
        try:
            lv = max(1, _int(((data.get("buildings") or {}).get("301") or {}).get("lv", 30)))
        except Exception:  # noqa: BLE001
            lv = 30
        a_player = {"uid": _int(atk_uid), "lv": lv, "nickName": str(atk_name or ""),
                    "image": _int(live_state.player_image(data)),
                    "abbr": str(atk_abbr or ""), "power": _int(total_power),
                    "custom_image": "", "skin_map": [], "kid": live_state.WORLD_KID}
        a_sids = _bs.player_soldier_meta(data, _ar._soldier_id_map(data))
        a_meta = _wz_report_meta(
            a_player, member_id, a_heroes, _ar._experts_battle_list(data),
            _ar._lords_equipment_report(data), duel.get("atk_alloc") or [],
            a_sids, _bs.ext_soldier_skills_from_state(data, a_sids))
        d_alloc = duel.get("def_alloc") or []
        d_soldier_ids = {}
        for t in (1, 2, 3):
            d_soldier_ids[str(t)] = {"id": _wz_default_soldier_id(t), "star": 0}
        d_player = {"uid": 0, "lv": 30, "nickName": str(npc_name or "NPC"),
                    "image": 1001, "abbr": "", "power": _int(eff),
                    "custom_image": "", "skin_map": [], "kid": live_state.WORLD_KID}
        d_meta = _wz_report_meta(d_player, 0, [], [], [], d_alloc, d_soldier_ids)
        return _bs.build_report_payload(
            battletype=7, seed=_int(seed), kid=live_state.WORLD_KID, atk_won=bool(win),
            flat=duel.get("flat") or {}, result=duel.get("result") or {},
            atk_meta=a_meta, def_meta=d_meta)
    except Exception as e:  # noqa: BLE001
        try:
            print("[triangle_war report] payload build failed: %r" % (e,), flush=True)
        except Exception:  # noqa: BLE001
            pass
        return None


def _wz_resolve_battle_locked(st, fw: dict, data: dict, wz: dict, bid: int, ts_ms: int) -> None:
    bid_s = str(_int(bid))
    b = (wz.get("buildings") or {}).get(bid_s)
    cfg = _building_cfg(bid) or {}
    if not isinstance(b, dict):
        return
    att = []
    for mid_s in list((b.get("attacks") or {}).keys()):
        m = (wz.get("marches") or {}).get(str(_int(mid_s)))
        if isinstance(m, dict) and _int(m.get("state")) == MARCH_BATTLING:
            att.append((int(_int(mid_s)), m))
    if not att:
        b["attacks"] = {}
        b["next_battle_ms"] = 0
        _wz_building_update_push(fw, wz, bid)
        return
    own_aid = _int(wz.get("own_aid"))
    base_npc = _npc_power(bid) if _int(b.get("aid")) != own_aid else 0
    eff = int(base_npc * SOLO_NPC_SCALE) if base_npc > 0 else 0
    total_power = sum(_int(m.get("power")) for _mid, m in att)
    win = total_power >= eff
    battle_meta = None
    report_payload = None
    # --- original client battle engine: real attacking army vs projected NPC ---
    if eff > 0:
        try:
            import battle_stats as _bs
            _pairs, _sold = _wz_attack_army_spec(att)
            _seed = 800000 + _int(bid) * 1000 + _int(wz.get("season"), 1) * 37
            if _pairs and _sold:
                _duel = _bs.duel_with_power(
                    data, _pairs, eff, max(1, total_power),
                    seed=_seed, battle_type=2, limit_time=120000,
                    battle_id=_int(bid), soldiers=_sold, enemy_count=3,
                    with_units=True)
            else:
                _team = _bs.strongest_heroes(data)
                _duel = _bs.duel_with_power(
                    data, _team, eff, max(1, total_power),
                    seed=_seed, battle_type=2, limit_time=120000,
                    battle_id=_int(bid), enemy_count=3, with_units=True)
                _pairs = [[i + 1, h] for i, h in enumerate(_team or [])]
                _sold = None
            if _duel is not None:
                win = bool(_duel["win"])
                _er = _duel["result"]
                battle_meta = {
                    "engine": _duel["engine"], "seed": _seed, "win": bool(win),
                    "time": int(_er.get("battle_time") or 0),
                    "frames": int(_er.get("frames") or 0),
                    "timeout": bool(_er.get("is_timeout")),
                    "end_data": _er.get("end_data") or [],
                    "kill_events": len(_er.get("kill_events") or []),
                    "atk_rating": _duel["atk_rating"],
                    "enemy_rating": _duel["enemy_rating"],
                    "enemy_projected": True,
                }
                _m0 = sorted(att, key=lambda x: _int(x[0]))[0][1]
                report_payload = _wz_build_report_payload(
                    data, wz, bid, _duel, seed=_seed, win=win, pairs=_pairs,
                    eff=eff, total_power=total_power,
                    atk_uid=_int(_m0.get("owner")),
                    atk_name=_member_name(data, _int(_m0.get("owner"))),
                    atk_abbr=str((_alliance(data) or {}).get("abbr") or ""),
                    member_id=_int(_m0.get("formationid"), 1) or 1,
                    npc_name=str(_npc_for_building(bid).get("name") or ""))
        except Exception:  # noqa: BLE001
            battle_meta = None
            report_payload = None
    revive_s = _int(_base().get("march_revive_time"), 60)
    reports = []
    if win:
        npc_total = _npc_soldier_total(bid) if base_npc > 0 else 0
        if base_npc > 0:
            wz["kills"] = _int(wz.get("kills")) + npc_total
        ratio = 0.10 if eff > 0 else 0.0
        first = not b.get("first_captured")
        bonus = _int(cfg.get("extra_goal"), 0) if first else 0
        wz["extra_score"] = _int(wz.get("extra_score")) + bonus
        b["aid"] = own_aid
        b["defense_begin_ms"] = int(ts_ms)
        b["is_monster"] = False
        b["first_captured"] = True
        b["lord"] = 0
        b["attacks"] = {}
        b["next_battle_ms"] = 0
        for mid, m in att:
            before_total = _wz_soldier_total(m)
            power_before = _int(m.get("power"))
            lost = _wz_apply_losses(m, ratio)
            wz["dead"] = _int(wz.get("dead")) + lost
            m["state"] = MARCH_WORKING
            m["startpointid"] = _int(bid)
            m["endpointid"] = _int(bid)
            m["start_ms"] = 0
            m["end_ms"] = 0
            m["path"] = []
            m["arrive_ms"] = 0
            m["move_rate"] = 0.0
            m["mode"] = "normal"
            _wz_update_power(m)
            b.setdefault("defenses", {})[str(mid)] = _int(m.get("owner"))
            _wz_march_update_push(fw, wz, mid)
            reports.append(_wz_make_report_locked(fw, wz, data, bid, m, True, ts_ms,
                                                  eff, before_total, lost,
                                                  atk_power=power_before,
                                                  report_payload=report_payload))
        _wz_building_update_push(fw, wz, bid)
        _wz_info_push(fw, wz, 1, ts_ms // 1000,
                      information_occupy={"aid": own_aid, "bid": _int(bid)})
        _wz_camp_push(fw, wz, data, ts_ms // 1000)
        _wz_stat_push(fw, wz, ts_ms // 1000)
        st.audit("triangle_war_building_battle", category="event",
                 before={"building": _int(bid), "aid": 0, "attacks": [mid for mid, _m in att]},
                 after={"building": _int(bid), "aid": own_aid, "win": True},
                 detail={"win": True, "npc_power": base_npc, "npc_effective": eff,
                         "solo_npc_scale": SOLO_NPC_SCALE, "attack_power": total_power,
                         "first_capture": first, "extra_goal": bonus, "loss_ratio": ratio,
                         "reports": reports, "defenses": sorted((b.get("defenses") or {}).keys()),
                         "battle": battle_meta, "ts_ms": int(ts_ms)})
        return
    # loss: attackers die (idle) and auto-revive after march_revive_time
    for mid, m in att:
        before_total = _wz_soldier_total(m)
        power_before = _int(m.get("power"))
        lost = _wz_apply_losses(m, 0.60)
        wz["dead"] = _int(wz.get("dead")) + lost
        _wz_remove_from_buildings(wz, mid)
        m["state"] = MARCH_IDLE
        m["start_ms"] = int(ts_ms)
        m["end_ms"] = int(ts_ms) + revive_s * 1000
        m["path"] = []
        m["arrive_ms"] = 0
        m["move_rate"] = 0.0
        m["mode"] = "normal"
        _wz_update_power(m)
        _wz_march_update_push(fw, wz, mid)
        reports.append(_wz_make_report_locked(fw, wz, data, bid, m, False, ts_ms,
                                              eff, before_total, lost,
                                              atk_power=power_before,
                                              report_payload=report_payload))
    b["attacks"] = {}
    b["next_battle_ms"] = 0
    _wz_building_update_push(fw, wz, bid)
    _wz_stat_push(fw, wz, ts_ms // 1000)
    st.audit("triangle_war_building_battle", category="event",
             before={"building": _int(bid), "aid": 0, "attacks": [mid for mid, _m in att]},
             after={"building": _int(bid), "aid": 0, "win": False},
             detail={"win": False, "npc_power": base_npc, "npc_effective": eff,
                     "solo_npc_scale": SOLO_NPC_SCALE, "attack_power": total_power,
                     "loss_ratio": 0.60, "reports": reports, "revive_ms": revive_s * 1000,
                     "battle": battle_meta, "ts_ms": int(ts_ms)})


def _alliance_reward_pairs(rank: int) -> list[list[int]]:
    for r in config().get("alliance_rewards") or []:
        if _int(r.get("group_id"), 1) > 1:
            continue
        rr = r.get("rank_range") or []
        if rr and _int(rr[0]) <= rank <= (_int(rr[-1]) if len(rr) > 1 else _int(rr[0])):
            return [[_int(x[0]), _int(x[1])] for x in (r.get("rewards") or [])]
    return []


def _personal_reward_pairs(rank: int) -> list[list[int]]:
    for r in config().get("personal_rewards") or []:
        if _int(r.get("group_id"), 1) > 1:
            continue
        rr = r.get("rank_range") or []
        if rr and _int(rr[0]) <= rank <= (_int(rr[-1]) if len(rr) > 1 else _int(rr[0])):
            return [[_int(x[0]), _int(x[1])] for x in (r.get("rewards") or [])]
    return []


def _exploit_reward_pairs(points: int, corps_rank: int = 1) -> list[list[int]]:
    points = _int(points)
    for r in config().get("exploits_rewards") or []:
        if _int(r.get("group_id"), 1) > 1 or _int(r.get("corps_rank")) != int(corps_rank):
            continue
        pf = r.get("points_from") or []
        if not pf:
            continue
        lo = _int(pf[0])
        hi = _int(pf[1]) if len(pf) > 1 else 10 ** 12
        if lo <= points <= hi:
            return [[_int(x[0]), _int(x[1])] for x in (r.get("rewards") or [])]
    return []


def _wz_finalize_locked(st, fw: dict, data: dict, now: int) -> None:
    wz = _warzone(fw)
    if not wz or wz.get("settled"):
        return
    end = _int(wz.get("end"))
    end_ms = end * 1000
    score = _wz_score_ms(wz, end_ms)
    entered = bool(wz.get("entered"))
    exploit = score if entered else 0
    players, alliances = _wz_settle_lists(fw, wz, data, end)
    wz["settled"] = True
    wz["settled_ts"] = int(end)
    wz["final_score"] = score
    wz["final_exploit"] = exploit
    alliance_pairs = _alliance_reward_pairs(1)
    personal_pairs = _personal_reward_pairs(1) if entered else []
    exploit_pairs = _exploit_reward_pairs(exploit, 1) if entered else []
    pairs = _merge_pairs(alliance_pairs, personal_pairs, exploit_pairs)
    mail_id = 0
    if pairs:
        a = _alliance(data) or {}
        mail = _append_mail_locked(
            data, now, "Triangle War Reward",
            "Triangle War phase %d legion %d result: rank 1, score %d, exploit %d." % (
                _int(fw.get("phase")), _int(wz.get("legion")), score, exploit),
            _mail_rewards(pairs), deadline=now + 30 * 86400,
            extra={"triangle_war_reward": True, "phase": _int(fw.get("phase")),
                   "legion": _int(wz.get("legion")), "rank": 1, "score": score,
                   "exploit": exploit, "entered": entered,
                   "alliance_reward": alliance_pairs, "personal_reward": personal_pairs,
                   "exploit_reward": exploit_pairs})
        mail_id = _int(mail.get("id"))
        wz["reward_mail_id"] = mail_id
        _event(fw, "mail", mid=mail_id)
    res = fw.get("result") if isinstance(fw.get("result"), dict) else {}
    res.update({
        "phase": _int(fw.get("phase")), "mode": "warzone", "bye": False,
        "signed": [_int(wz.get("legion"))], "self_legion": _int(wz.get("legion")) if entered else 0,
        "player_list": players, "alliance_list": alliances, "settled": True,
        "final_score": score, "final_exploit": exploit,
        "kills": _int(wz.get("kills")), "dead": _int(wz.get("dead")),
        "reward_mail_id": mail_id, "legion": _int(wz.get("legion")),
        "warzone_starttime": _int(wz.get("start")), "warzone_endtime": _int(wz.get("end")),
        "cycle_start": _int(fw.get("cycle_start")),
    })
    fw["result"] = res
    fw["matched"] = True
    fw["match_res_available"] = True
    _wz_push(fw, "notify_triangle_war_warzone_result",
             {"player_settle": copy.deepcopy(players),
              "alliance_settle": copy.deepcopy(alliances)})
    _wz_camp_push(fw, wz, data, end)
    _event(fw, "info")
    st.audit("triangle_war_warzone_settle", category="event",
             before={"phase": fw.get("phase"), "legion": _int(wz.get("legion")), "settled": False},
             after={"phase": fw.get("phase"), "legion": _int(wz.get("legion")), "settled": True,
                    "score": score, "exploit": exploit, "mail_id": mail_id},
             detail={"entered": entered, "kills": _int(wz.get("kills")),
                     "dead": _int(wz.get("dead")), "owned_buildings": _wz_owned_buildings(wz),
                     "alliance_reward": alliance_pairs, "personal_reward": personal_pairs,
                     "exploit_reward": exploit_pairs, "rewards": _mail_rewards(pairs),
                     "warzone_start": _int(wz.get("start")), "warzone_end": end,
                     "solo_npc_scale": SOLO_NPC_SCALE})


# ---------------------------------------------------------------------------
# cycle / matching / history
# ---------------------------------------------------------------------------

def _ensure_result_locked(st, fw: dict, data: dict, now: int,
                          cycle_start: int | None = None) -> bool:
    """Resolve matching for the current cycle.

    Single-player natural world has only one real alliance:
      * a signed legion where the local player is an assigned fighter /
        substitute enters a solo config battlefield (warzone, is_bye=false):
        real building/NPC/edge tables, NPC guardians scaled by SOLO_NPC_SCALE,
        rank/exploit rewards settled at battlefield end;
      * a signed legion without any local combatant stays a config bye
        (match_bye_alliance_reward mail, no personal reward because the local
        account is not a fighter/substitute).
    No rival alliance or player is invented.
    """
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
    need_number = _int(b.get("matching_need_number"), 15)
    combatant_legion = 0
    for L in signed:
        leg = _legion(fw, L)
        first = _int((leg.get("sign_indexes") or [1])[0], 1)
        idx = min(max(1, first), max(1, len(stages))) if stages else 1
        leg["fight_index"] = idx
        offset = _int(stages[idx - 1], 0) if stages else 0
        leg["warzone_starttime"] = fighting_start + offset
        leg["warzone_endtime"] = fighting_start + offset + battle_time
        actual = len(leg.get("fights") or {}) + len(leg.get("substitutes") or {})
        leg["match_count"] = actual
        fu = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        su = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        if (uids_self in fu or uids_self in su) and not combatant_legion:
            combatant_legion = int(L)
    if combatant_legion:
        L = combatant_legion
        leg = _legion(fw, L)
        leg["is_bye"] = False
        leg["bye_granted"] = False
        leg["bye_mail_id"] = 0
        # solo accommodation: client OnBtnEnterClick requires match_count >=
        # matching_need_number (15); the real one-member roster is relaxed.
        leg["match_count"] = max(len(leg.get("fights") or {}) + len(leg.get("substitutes") or {}), need_number)
        start, end = _int(leg["warzone_starttime"]), _int(leg["warzone_endtime"])
        wz = _new_warzone_locked(st, fw, data, L, cs, start, end, now)
        fw["result"] = {
            "phase": _int(fw.get("phase")), "mode": "warzone", "bye": False,
            "signed": [L], "self_legion": L, "legion": L,
            "player_list": [], "alliance_list": [], "generated_ts": int(now),
            "cycle_start": cs, "fighting_start": fighting_start,
            "fighting_end": fighting_start + _int(b.get("match_time"), 86400),
            "warzone_starttime": start, "warzone_endtime": end,
            "settled": False, "mails": [],
        }
        fw["matched"] = True
        fw["match_res_available"] = True
        st.audit("triangle_war_matching_result", category="event",
                 before={"phase": fw.get("phase"), "matched": False},
                 after={"phase": fw.get("phase"), "matched": True,
                        "match_res_available": True, "is_bye": False,
                        "mode": "warzone", "signed_legions": [L],
                        "self_legion": L, "warzone_start": start, "warzone_end": end},
                 detail={"cycle_start": cs, "legion": L, "fight_index": _int(leg.get("fight_index")),
                         "sign_indexes": list(leg["sign_indexes"]),
                         "match_count": leg["match_count"], "real_combatants": len(leg.get("fights") or {}) + len(leg.get("substitutes") or {}),
                         "matching_need_number": need_number, "solo_warzone": True,
                         "marches": sorted((wz.get("marches") or {}).keys()),
                         "buildings": len(wz.get("buildings") or {})})
        _event(fw, "info")
        return True
    # ---- config bye path (no local combatant assigned) ----
    mails = []
    for L in signed:
        leg = _legion(fw, L)
        leg["is_bye"] = True
        if not leg.get("bye_granted"):
            pairs = list(b.get("match_bye_alliance_reward") or [])
            mail = _append_mail_locked(
                data, now, "Triangle War Bye Reward",
                "Triangle War phase %d legion %d bye reward." % (_int(fw.get("phase")), L),
                _mail_rewards(pairs), deadline=now + 30 * 86400,
                extra={"triangle_war_bye": True, "phase": _int(fw.get("phase")),
                       "legion": L, "alliance_reward": [list(x) for x in (b.get("match_bye_alliance_reward") or [])],
                       "personal_reward": []})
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
                             "fight_index": _int(leg.get("fight_index")),
                             "match_count": leg["match_count"],
                             "warzone_starttime": leg["warzone_starttime"],
                             "warzone_endtime": leg["warzone_endtime"],
                             "is_combatant": False, "rewards": _mail_rewards(pairs),
                             "alliance_reward": b.get("match_bye_alliance_reward"),
                             "personal_reward": [],
                             "matching_need_number": need_number, "solo_bye": True})
    aid = _int((_alliance(data) or {}).get("aid"))
    alliance_list = [{"aid": aid, "stat": [{"type": 200, "count": 0}], "occupy_building": []}] if aid else []
    fw["result"] = {
        "phase": _int(fw.get("phase")), "mode": "bye", "bye": True, "signed": list(signed),
        "self_legion": 0, "player_list": [], "alliance_list": alliance_list,
        "generated_ts": int(now), "cycle_start": cs, "fighting_start": fighting_start,
        "fighting_end": fighting_start + _int(b.get("match_time"), 86400),
        "settled": True, "mails": mails,
    }
    fw["matched"] = True
    fw["match_res_available"] = True
    st.audit("triangle_war_matching_result", category="event",
             before={"phase": fw.get("phase"), "matched": False},
             after={"phase": fw.get("phase"), "matched": True,
                    "match_res_available": True, "is_bye": True,
                    "mode": "bye", "signed_legions": list(signed),
                    "self_legion": 0, "mails": mails},
             detail={"cycle_start": cs, "solo_single_alliance": True,
                     "alliance_list": alliance_list, "player_list": []})
    _event(fw, "info")
    return True


def _archive_cycle_locked(st, fw: dict, data: dict, now: int, tl: dict) -> bool:
    signed = [L for L in LEGIONS if _legion(fw, L)["sign_indexes"]]
    if not signed and _warzone(fw) is None:
        return False
    # Offline beyond Fighting without visiting during the battle day: resolve
    # the result/rewards for the old cycle before archiving.
    result_ok = isinstance(fw.get("result"), dict) and _int(fw["result"].get("phase")) == _int(fw.get("phase"))
    if _warzone(fw) is not None:
        _wz_advance_locked(st, fw, data, now)
    if not result_ok:
        _ensure_result_locked(st, fw, data, now, _int(fw.get("cycle_start")))
        # A solo battlefield created offline at rollover is resolved and
        # settled right here (base score, NPC battles skipped without marches).
        if _warzone(fw) is not None:
            _wz_advance_locked(st, fw, data, now)
    a = _alliance(data) or {}
    if not a:
        return False
    aid = _int(a.get("aid"))
    self_uid = _uid(data)
    b = _base()
    cs = _int(fw.get("cycle_start"))
    fight_start = cs + _int(b.get("vote_time"), 172800) + _int(b.get("sign_up_time"), 172800) + _int(b.get("matching_time"), 86400)
    fight_end = fight_start + _int(b.get("match_time"), 86400)
    res = fw.get("result") if isinstance(fw.get("result"), dict) else {}
    mode = res.get("mode") or ("bye" if res.get("bye") else "warzone")
    first = _int(res.get("legion")) if mode == "warzone" else (signed[0] if signed else 1)
    entry = {
        "index": _int(fw.get("phase"), 1),
        "camps": [{
            "aid": aid, "kid": live_state.WORLD_KID, "camp": 1,
            "score": 0, "legion": first, "abbr": str(a.get("abbr") or ""),
            "aname": str(a.get("name") or ""), "flag": _flag1(a),
            "flag_bg": _flag_bg1(a),
        }],
        "starttime": fight_start, "endtime": fight_end,
        "bye": True, "mode": "bye",
    }
    if mode == "warzone" and res.get("settled"):
        score = _int(res.get("final_score"))
        exploit = _int(res.get("final_exploit"))
        entry["bye"] = False
        entry["mode"] = "warzone"
        entry["camps"][0]["score"] = score
        entry["camps"][0]["legion"] = first
        entry["camps"][0]["kid"] = live_state.WORLD_KID
        entry["starttime"] = _int(res.get("warzone_starttime"), fight_start)
        entry["endtime"] = _int(res.get("warzone_endtime"), fight_end)
        if res.get("self_legion"):
            entry["score_map"] = [{"uid": self_uid, "values": [exploit]}]
            if exploit > 0:
                entry["mvp"] = {"uid": self_uid, "aid": aid,
                                "name": _member_name(data, self_uid),
                                "image": live_state.DEFAULT_IMAGE, "upload_image": ""}
    elif any(_uid(data) in {_int(k) for k, v in (_legion(fw, L).get("fights") or {}).items() if v} |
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
                 detail={"cycle_start": cs, "bye": bool(entry["bye"]),
                         "mode": entry["mode"], "legions": signed,
                         "score": entry["camps"][0]["score"],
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
    fw["warzone"] = None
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
        # Solo battlefield progression: march arrivals, NPC battles, auto
        # revives and settlement at warzone end; all inside the state lock.
        if _warzone(fw) is not None and _wz_advance_locked(st, fw, data, now):
            changed = True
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


def _own_camp_show_info(data: dict, fw: dict, legion: int,
                        score: int | None = None, fighter_count: int | None = None) -> dict:
    a = _alliance(data) or {}
    leg = _legion(fw, legion)
    if fighter_count is None:
        fighter_count = len(leg.get("fights") or {}) + len(leg.get("substitutes") or {})
    return {
        "aid": _int(a.get("aid")), "kid": live_state.WORLD_KID,
        "legion_id": int(legion), "camp": WARZONE_CAMP, "rank": 1,
        "fighter_count": int(fighter_count),
        "score": _int(score or 0),
    }


def show_info_payload(fw: dict, data: dict, now: int | None = None) -> dict:
    res = fw.get("result") if isinstance(fw.get("result"), dict) else None
    has_res = bool(res and _int(res.get("phase")) == _int(fw.get("phase")))
    mode = (res or {}).get("mode") or ("bye" if (res or {}).get("bye") else "")
    now = _now() if now is None else int(now)
    infos = []
    self_legion = 0
    self_exploit = 0
    if has_res:
        if mode == "warzone":
            wz = _warzone(fw)
            self_legion = _int(res.get("self_legion"))
            L = _int(res.get("legion"), 1)
            score = _int(res.get("final_score")) if res.get("settled") else (
                _wz_score_now(wz, now) if wz else 0)
            if res.get("settled"):
                self_exploit = _int(res.get("final_exploit"))
            elif wz and wz.get("entered"):
                self_exploit = score
            leg = _legion(fw, L)
            infos.append({
                "legion_id": L,
                "show_map": [_own_camp_show_info(
                    data, fw, L, score=score,
                    fighter_count=len(leg.get("fights") or {}) + len(leg.get("substitutes") or {}))],
                "is_bye": False,
                "commanders": [{"slot_id": _int(k), "uid": _int(v)}
                               for k, v in sorted((leg.get("commanders") or {}).items(),
                                                  key=lambda kv: _int(kv[0])) if _int(v) > 0],
            })
        else:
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
    return {
        "code": 0,
        "infos": infos,
        "kingdom_phase": _int(fw.get("phase"), 1),
        "alliance_legion_rank": 1 if (has_res and infos) else 0,
        "self_legion": self_legion,
        "self_legion_rank": 1 if (has_res and self_legion) else 0,
        "self_rank": 1 if (has_res and self_legion) else 0,
        "self_exploit": _int(self_exploit),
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
        elif kind == "push":
            name = str(ev.get("name") or "")
            payload = ev.get("data")
            if name and isinstance(payload, dict):
                out.append((name, payload))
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
    if not _natural(data) or (_alliance(data) is None
                              and not event_force.enabled(data)):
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
        if _int(fw.get("stage")) in (STAGE_NOTHING, STAGE_FIGHTING):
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
        return show_info_payload(fw, data, now)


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
        if res.get("mode") == "warzone" and not res.get("settled"):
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
        if res.get("mode") == "warzone" and not res.get("settled"):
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
        if res.get("mode") == "warzone" and not res.get("settled"):
            return ok(code=E_COND)
        players = res.get("player_list") or []
        if rank > len(players):
            return ok(code=E_COND)
        wz = _warzone(fw)
        if wz:
            likes = wz.setdefault("mvp_likes", {})
            key = "%d:%d" % (int(legion), int(rank))
            arr = likes.setdefault(key, [])
            if _uid(data) not in arr:
                arr.append(_uid(data))
                st.save()
                st.audit("triangle_war_like_mvp", category="event", before={},
                         after={"legion": int(legion), "rank": int(rank),
                                "likes": len(arr)},
                         detail={"phase": fw.get("phase"), "uid": _uid(data)})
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
# warzone handlers (19 request endpoints)
# ---------------------------------------------------------------------------

def _wz_ctx_locked(st, data: dict, now: int, need_entered: bool = True):
    """Caller holds st.lock and ran ensure_state.  Returns (fw, wz) or (fw, None)."""
    fw = data.get("triangle_war") if isinstance(data.get("triangle_war"), dict) else {}
    res = fw.get("result") if isinstance(fw.get("result"), dict) else {}
    wz = _warzone(fw)
    if not wz or res.get("mode") != "warzone":
        return fw, None
    if _int(fw.get("stage")) != STAGE_FIGHTING:
        return fw, None
    if now < _int(wz.get("start")) or now >= _int(wz.get("end")):
        return fw, None
    if wz.get("settled"):
        return fw, None
    if need_entered and not wz.get("entered"):
        return fw, None
    return fw, wz


def _h_enter_warzone(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        res = fw.get("result") if isinstance(fw.get("result"), dict) else {}
        wz = _warzone(fw)
        if not wz or res.get("mode") != "warzone" or wz.get("settled"):
            return ok(code=E_COND)
        if _int(fw.get("stage")) != STAGE_FIGHTING:
            return ok(code=E_COND)
        start, end = _int(wz.get("start")), _int(wz.get("end"))
        if now < start or now >= end:
            return ok(code=E_COND)
        L = _int(wz.get("legion"), 1)
        leg = _legion(fw, L)
        uid = _uid(data)
        fu = {_int(k) for k, v in (leg.get("fights") or {}).items() if v}
        su = {_int(k) for k, v in (leg.get("substitutes") or {}).items() if v}
        is_f, is_s = uid in fu, uid in su
        if not (is_f or is_s):
            return ok(code=E_COND)
        if is_s and not is_f:
            sub_t = _int(_base().get("substitute_battle_time"), 180)
            if now < start + sub_t:
                return ok(code=E_COND)
        if _int(wz.get("quit_cd")) > now and not wz.get("entered"):
            return ok(code=E_COND)
        if not wz.get("marches"):
            _wz_create_marches_locked(fw, wz, data)
        if not wz.get("marches"):
            return ok(code=E_COND)
        _wz_food_sync(wz, now)
        first_enter = not wz.get("entered")
        wz["entered"] = True
        wz["enter_ts"] = int(now) if first_enter else _int(wz.get("enter_ts"), now)
        wz["quit_cd"] = 0
        if first_enter:
            _wz_push(fw, "notify_triangle_war_player_enter", {"uid": uid, "camp": WARZONE_CAMP})
            _wz_push(fw, "notify_triangle_war_player_init",
                     {"player_state": 1, "quit_warzone_cd": 0, "endtime": end,
                      "chat_room_id": 0, "main_chat_room_id": 0})
        _wz_camp_push(fw, wz, data, now)
        st.save()
        st.audit("triangle_war_enter_warzone", category="event",
                 before={"entered": first_enter is False, "phase": fw.get("phase")},
                 after={"entered": True, "state": _wz_stage(wz, now)},
                 detail={"legion": L, "warzone_start": start, "warzone_end": end,
                         "marches": sorted(wz.get("marches") or {}),
                         "buildings": len(wz.get("buildings") or {}),
                         "is_fighter": is_f, "is_substitute": is_s})
        camp_map = [_wz_camp_payload(fw, wz, data, now)]
        return {
            "code": 0, "starttime": start, "endtime": end,
            "chat_room_id": 0, "state": _wz_stage(wz, now),
            "camp_map": camp_map,
            "player_map": [{"camp": WARZONE_CAMP, "uid_set": [{"k": uid, "v": True}]}],
            "food_info": _wz_food_payload(wz, now),
            "self_stat": _wz_stat_list_now(wz, now),
            "warzone_ts": int(now) * 1000, "main_chat_room_id": 0,
        }


def _h_map_info(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    session = _int((req or {}).get("session"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        datalist = [_wz_building_payload(wz, bid) for bid in sorted(_building_idx())]
        marches = [_wz_march_payload(m) for m in (wz.get("marches") or {}).values()
                   if isinstance(m, dict)]
        marches.sort(key=lambda m: _int(m.get("id")))
        _wz_push(fw, "notify_triangle_war_mapobjs",
                 {"session": session, "datalist": datalist, "end_flag": True})
        _wz_push(fw, "notify_triangle_war_marchs",
                 {"session": session, "datalist": marches, "end_flag": True})
        st.save()
        st.audit("triangle_war_map_info", category="event", before={}, after={"session": session},
                 detail={"phase": fw.get("phase"), "objects": len(datalist), "marches": len(marches)})
    return ok(code=0)


def _h_del_watch(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
    return ok(code=0)


def _h_quit_warzone(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        cd = int(now) + _int(_base().get("battle_quit_cooling_time"), 720)
        wz["entered"] = False
        wz["quit_cd"] = cd
        _wz_push(fw, "notify_triangle_war_player_quit", {"uid": _uid(data), "camp": WARZONE_CAMP})
        st.save()
        st.audit("triangle_war_quit_warzone", category="event",
                 before={"entered": True}, after={"entered": False, "quit_warzone_cd": cd},
                 detail={"phase": fw.get("phase"), "legion": wz.get("legion"),
                         "warzone_end": wz.get("end")})
        return ok(code=0, quit_warzone_cd=cd)


def _h_heartbeat(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
    return ok(warzone_ts=int(now) * 1000)


def _wz_prepare_move_locked(st, data: dict, fw: dict, wz: dict, m: dict,
                            target: int, now: int, speed_mult: float = 1.0,
                            kind: str = "move"):
    target = _int(target)
    cfg = _building_cfg(target)
    if not cfg:
        return None, E_COND
    stage = _wz_stage(wz, now)
    if _int(cfg.get("unlock_stage"), 1) > stage:
        return None, E_COND
    src = _int(m.get("endpointid"))
    if target == src:
        return None, E_COND
    if kind == "retreat":
        b = wz["buildings"].get(str(target)) or {}
        if _int(b.get("aid")) != _int(wz.get("own_aid")):
            return None, E_COND
    path = _shortest_path(src, target)
    if not path or not path.get("nodes"):
        return None, E_COND
    _wz_food_sync(wz, now)
    if path["food"] > _int((wz.get("food") or {}).get("value")):
        return None, E_COND
    times = [max(1, int(math.ceil(t / float(speed_mult)))) for t in path["times"]]
    total_ms = sum(times)
    now_ms = int(now) * 1000
    wz["food"]["value"] = _int(wz["food"].get("value")) - _int(path["food"])
    _wz_remove_from_buildings(wz, m.get("id"))
    # Client march.path is consumed by TriangleWarMapMarchData._CalculatePathInfo:
    # consecutive dst entries form road sections via GetPathSectionId(prev, dst),
    # so the first entry must be the source building (t=0) followed by each
    # hop with its travel time in ms.
    pts = [{"dst": int(src), "t": 0}]
    pts += [{"dst": int(node), "t": int(t)} for node, t in zip(path["nodes"], times)]
    m["state"] = MARCH_MOVING
    m["startpointid"] = src
    m["endpointid"] = target
    m["start_ms"] = now_ms
    m["end_ms"] = now_ms + int(total_ms)
    m["arrive_ms"] = now_ms + int(total_ms)
    m["path"] = pts
    m["move_rate"] = 0.0
    m["mode"] = kind
    _wz_march_update_push(fw, wz, m.get("id"))
    _wz_building_update_push(fw, wz, src)
    _wz_food_push(fw, wz, now)
    st.audit("triangle_war_march_%s" % kind, category="event",
             before={"march_id": _int(m.get("id")), "building": src,
                     "state": MARCH_WORKING},
             after={"march_id": _int(m.get("id")), "building": target,
                    "state": MARCH_MOVING, "endtime": int(m["end_ms"])},
             detail={"path": [int(n) for n in path["nodes"]], "distance": path["dist"],
                     "food_cost": path["food"], "total_ms": total_ms,
                     "food_left": _int(wz["food"].get("value")),
                     "speed_mult": speed_mult, "mode": kind,
                     "phase": fw.get("phase")})
    return {"path": [int(src)] + [int(n) for n in path["nodes"]], "total_ms": int(total_ms),
            "food_cost": _int(path["food"]), "endtime": int(m["end_ms"])}, 0


def _h_march_move(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    mid = _int(req.get("id"), 0)
    p = _int_list(req.get("path"))
    if not p:
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=E_COND)
        res, code = _wz_prepare_move_locked(st, data, fw, wz, m, p[-1], now, 1.0, "move")
        if code:
            return ok(code=code)
        st.save()
        return ok(path=res["path"])


def _h_march_rush(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    mid, target = _int(req.get("id"), 0), _int(req.get("targetid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=E_COND)
        res, code = _wz_prepare_move_locked(st, data, fw, wz, m, target, now, 1.5, "rush")
        if code:
            return ok(code=code)
        st.save()
    return ok(code=0)


def _h_march_retreat(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    mid, target = _int(req.get("id"), 0), _int(req.get("targetid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=E_COND)
        res, code = _wz_prepare_move_locked(st, data, fw, wz, m, target, now, 1.5, "retreat")
        if code:
            return ok(code=code)
        st.save()
    return ok(code=0)


def _h_march_revive(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    mid = _int((req or {}).get("id"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_IDLE:
            return ok(code=E_COND)
        now_ms = int(now) * 1000
        remain_ms = max(0, _int(m.get("end_ms")) - now_ms)
        cost = int(math.ceil(_int(_base().get("march_revive_cost"), 600) * remain_ms / 1000.0))
        if cost > 0 and not _wz_food_spend(wz, now, cost):
            return ok(code=E_COND)
        _wz_remove_from_buildings(wz, mid)
        _wz_full_restore(m, wz)
        _wz_march_update_push(fw, wz, mid)
        _wz_building_update_push(fw, wz, _int(wz.get("own_base"), 101))
        _wz_food_push(fw, wz, now)
        st.save()
        st.audit("triangle_war_march_revive", category="event",
                 before={"march_id": mid, "state": MARCH_IDLE, "end_ms": now_ms + remain_ms},
                 after={"march_id": mid, "state": MARCH_WORKING, "building": _int(wz.get("own_base"), 101)},
                 detail={"food_cost": cost, "remain_ms": remain_ms,
                         "food_left": _int((wz.get("food") or {}).get("value")),
                         "phase": fw.get("phase")})
    return ok(code=0)


def _h_march_speedup(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    mid = _int(req.get("id"), 0)
    itemid = _int(req.get("itemid"), 0)
    use_diamond = bool(req.get("use_diamond"))
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_MOVING:
            return ok(code=E_COND)
        now_ms = int(now) * 1000
        remain = max(0, _int(m.get("end_ms")) - now_ms)
        items = config().get("speedup_items") or {}
        secs = _int((items.get(str(itemid)) or {}).get("seconds"), 0) if itemid > 0 else 0
        paid = None
        if itemid > 0 and secs > 0 and st.item_count(itemid) >= 1:
            st.add_item(itemid, -1)
            reduce_ms = secs * 1000
            paid = {"item": itemid, "count": 1, "seconds": secs}
        elif use_diamond:
            cost_d = max(1, int((remain + 59999) // 60000)) * 5
            if not st.spend(101, cost_d):
                return ok(code=E_ITEM)
            st.note_resource_reason(101, "triangle_war_march_speedup")
            reduce_ms = remain
            paid = {"diamond": cost_d, "finish": True}
        else:
            return ok(code=E_ITEM)
        new_end = max(now_ms, _int(m.get("end_ms")) - int(reduce_ms))
        m["end_ms"] = new_end
        m["arrive_ms"] = new_end
        if new_end <= now_ms:
            _wz_advance_locked(st, fw, data, now)
            if str(mid) in (wz.get("marches") or {}) and _int(m.get("state")) != MARCH_MOVING:
                endtime = now_ms
            else:
                endtime = _int(m.get("end_ms"))
        else:
            _wz_march_update_push(fw, wz, mid)
            endtime = new_end
        st.save()
        st.audit("triangle_war_march_speedup", category="event",
                 before={"march_id": mid, "end_ms": now_ms + remain},
                 after={"march_id": mid, "end_ms": new_end, "state": _int(m.get("state"))},
                 detail={"paid": paid, "remain_ms": remain, "phase": fw.get("phase")})
    return ok(code=0, endtime=int(endtime))


def _h_march_conscription(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    mid, bid = _int(req.get("id"), 0), _int(req.get("bid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=E_COND)
        if bid <= 0:
            bid = _int(m.get("endpointid"))
        if _int(m.get("endpointid")) != bid:
            return ok(code=E_COND)
        b = (wz.get("buildings") or {}).get(str(bid)) or {}
        if _int(b.get("aid")) != _int(wz.get("own_aid")):
            return ok(code=E_COND)
        if (b.get("attacks") or {}) or _int(b.get("next_battle_ms")) > 0:
            return ok(code=E_COND)
        limit = _wz_limit()
        total = _wz_soldier_total(m)
        missing = max(0, limit - total)
        if missing <= 0:
            return ok(code=E_COND)
        rate = float(_base().get("conscription_cost_res") or 0.12)
        cost = int(math.ceil(missing * rate))
        if cost > 0 and not _wz_food_spend(wz, now, cost):
            return ok(code=E_COND)
        full = _wz_full_soldiers()
        by_id = {s["id"]: s for s in (m.get("soldiers") or [])}
        for cap in full:
            sid = cap["id"]
            cur = by_id.get(sid)
            c0 = _int(cur.get("count")) if cur else 0
            add = min(missing, max(0, cap["count"] - c0))
            if add > 0:
                if cur is None:
                    cur = {"id": sid, "count": 0}
                    m.setdefault("soldiers", []).append(cur)
                    by_id[sid] = cur
                cur["count"] = c0 + add
                missing -= add
            if missing <= 0:
                break
        _wz_update_power(m)
        _wz_march_update_push(fw, wz, mid)
        _wz_food_push(fw, wz, now)
        st.save()
        st.audit("triangle_war_march_conscription", category="event",
                 before={"march_id": mid, "soldiers": total},
                 after={"march_id": mid, "soldiers": _wz_soldier_total(m),
                        "power": _int(m.get("power"))},
                 detail={"building": bid, "food_cost": cost,
                         "food_left": _int((wz.get("food") or {}).get("value")),
                         "rate": rate, "phase": fw.get("phase")})
    return ok(code=0)


def _h_march_dismiss(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    mid = _int((req or {}).get("id"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        m = _wz_find_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=E_COND)
        bid = _int(m.get("endpointid"))
        b = (wz.get("buildings") or {}).get(str(bid)) or {}
        if (b.get("attacks") or {}) or _int(b.get("next_battle_ms")) > 0:
            return ok(code=E_COND)
        _wz_remove_from_buildings(wz, mid)
        wz["marches"].pop(str(mid), None)
        _wz_march_del_push(fw, _uid(data), mid)
        _wz_building_update_push(fw, wz, bid)
        st.save()
        st.audit("triangle_war_march_dismiss", category="event",
                 before={"march_id": mid, "state": MARCH_WORKING, "building": bid},
                 after={"march_id": mid, "state": None},
                 detail={"formationid": _int(m.get("formationid")),
                         "power": _int(m.get("power")), "phase": fw.get("phase")})
    return ok(code=0)


def _h_battle_speedup(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    bid = _int((req or {}).get("bid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        b = (wz.get("buildings") or {}).get(str(bid))
        if not b or not (b.get("attacks") or {}) or _int(b.get("next_battle_ms")) <= 0:
            return ok(code=E_COND)
        now_ms = int(now) * 1000
        if _int(b.get("next_battle_ms")) <= now_ms:
            _wz_advance_locked(st, fw, data, now)
            return ok(code=0)
        cost = _base().get("fight_speed_up_cost") or [[101, 5000]]
        rid, need = _int(cost[0][0], 101), _int(cost[0][1], 5000)
        if st.res(rid) < need:
            return ok(code=E_ITEM)
        st.spend(rid, need)
        st.note_resource_reason(rid, "triangle_war_battle_speedup")
        step = max(1, _int(_base().get("fight_speed_up_time"), 1)) * 1000
        old_bt = _int(b.get("next_battle_ms"))
        new_bt = max(now_ms, old_bt - step)
        b["next_battle_ms"] = new_bt
        if new_bt <= now_ms:
            _wz_advance_locked(st, fw, data, now)
        else:
            _wz_building_update_push(fw, wz, bid)
        st.save()
        st.audit("triangle_war_battle_speedup", category="event",
                 before={"building": bid, "next_battle_ms": old_bt},
                 after={"building": bid, "next_battle_ms": new_bt,
                        "attacks": sorted((b.get("attacks") or {}).keys())},
                 detail={"cost": [rid, need], "reduce_ms": step,
                         "captured": _int(b.get("aid")) == _int(wz.get("own_aid")),
                         "aid": _int(b.get("aid")),
                         "attacks": sorted((b.get("attacks") or {}).keys()),
                         "phase": fw.get("phase")})
    return ok(code=0)


def _h_score_rank(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        res = fw.get("result") if isinstance(fw.get("result"), dict) else {}
        wz = _warzone(fw)
        if res.get("mode") == "warzone" and res.get("settled"):
            players = copy.deepcopy(res.get("player_list") or [])
        elif wz:
            players, _all = _wz_settle_lists(fw, wz, data, now)
        else:
            players = []
    return ok(data=players)


def _h_apply_for_lord(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    bid = _int((req or {}).get("bid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        b = (wz.get("buildings") or {}).get(str(bid))
        cfg = _building_cfg(bid) or {}
        if not b or _int(b.get("aid")) != _int(wz.get("own_aid")):
            return ok(code=E_COND)
        if _int(cfg.get("appointment"), 0) != 1:
            return ok(code=E_COND)
        uid = _uid(data)
        apps = b.setdefault("applications", [])
        if uid in apps:
            return ok(code=0)
        apps.append(uid)
        st.save()
        st.audit("triangle_war_apply_for_lord", category="event", before={},
                 after={"building": bid, "uid": uid, "applications": list(apps)},
                 detail={"phase": fw.get("phase")})
    return ok(code=0)


def _h_appoint_lord(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data, need_rank=True)
    if err:
        return ok(code=err)
    req = req or {}
    bid, uid = _int(req.get("bid"), 0), _int(req.get("uid"), 0)
    if not _valid_member(data, uid):
        return ok(code=E_COND)
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        b = (wz.get("buildings") or {}).get(str(bid))
        cfg = _building_cfg(bid) or {}
        if not b or _int(b.get("aid")) != _int(wz.get("own_aid")):
            return ok(code=E_COND)
        if _int(cfg.get("appointment"), 0) != 1:
            return ok(code=E_COND)
        old = _int(b.get("lord"))
        b["lord"] = uid
        _wz_building_update_push(fw, wz, bid)
        _wz_push(fw, "notify_triangle_war_player_lord", {"bid": int(bid)})
        st.save()
        st.audit("triangle_war_appoint_lord", category="event",
                 before={"building": bid, "lord": old},
                 after={"building": bid, "lord": uid},
                 detail={"appointments_enabled": True, "applications": list(b.get("applications") or []),
                         "by": _uid(data), "phase": fw.get("phase")})
    return ok(code=0)


def _h_get_player_info_by_appoint(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    uids = _int_list((req or {}).get("uids")) or []
    with st.lock:
        ensure_state(st, now)
        fw, wz = _wz_ctx_locked(st, data, now, need_entered=True)
        if not wz:
            return ok(code=E_COND)
        _wz_food_sync(wz, now)
        own_food = _int((wz.get("food") or {}).get("value"))
        members = _member_uids(data)
        infos = []
        for u in sorted({int(x) for x in uids if int(x) in members}):
            infos.append({"uid": u, "food_value": own_food if u == _uid(data) else 0})
    return ok(infos=infos)


def _h_building_report(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    bid = _int((req or {}).get("bid"), 0)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        wz = _warzone(fw)
        if not wz or not _building_cfg(bid):
            return ok(code=E_COND)
        reps = copy.deepcopy((wz.get("reports") or {}).get(str(bid)) or [])
    reps.reverse()
    return ok(reports=reps)


def _battle_report_side(uid, name, abbr, power, heroes, soldiers, force=False):
    formations = []
    if heroes or soldiers or force:
        formations.append({
            "id": 1,
            "playerinfo": {"uid": _int(uid), "lv": 30, "nickName": str(name or ""),
                           "abbr": str(abbr or ""), "power": _int(power),
                           "kid": live_state.WORLD_KID, "image": live_state.DEFAULT_IMAGE,
                           "custom_image": "", "skin_map": []},
            "hero_list": [{"idx": i + 1, "id": _int(h.get("id")), "star": _int(h.get("star")),
                           "lv": _int(h.get("lv"), 1), "arr_skill_lv": []}
                          for i, h in enumerate(heroes or [])],
            "formation": [{"soldier_type": _int(s.get("id")), "detail": []}
                          for s in (soldiers or [])],
            "loss_power": 0,
        })
    return {"formations": formations, "buff": []}


def _triangle_battle_report_payload(d: dict) -> dict:
    """battle_report struct (proto field 1 of the detail response).  Returns
    the stored engine-derived payload (build_report_payload) when present;
    falls back to the previous estimated summary for legacy records."""
    rp = d.get("report_payload")
    if isinstance(rp, dict) and rp.get("overview") and rp.get("result_data"):
        return rp
    atk_kill = _npc_soldier_total(d.get("bid") or 0) if d.get("win") else 0
    return {
        "overview": {
            "result": 1 if d.get("win") else 2,
            "kid": live_state.WORLD_KID,
            "atk": {"count": 1, "kill_count": int(atk_kill), "dead_count": 0,
                    "wound_count": int(d.get("atk_loss", 0)), "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1}, "loss_power": 0},
            "def": {"count": 1, "kill_count": int(d.get("atk_loss", 0)) if not d.get("win") else 0,
                    "dead_count": 0, "wound_count": 0, "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1}, "loss_power": 0},
            "point": {"x": 1, "y": 1},
        },
        "result_data": {
            "battletype": 7, "randomseed": _int(d.get("report_id")),
            "atk": _battle_report_side(d.get("atk_uid"), d.get("atk_name"),
                                       d.get("atk_abbr"), d.get("atk_power"),
                                       d.get("atk_heroes"), d.get("atk_soldiers")),
            "def": _battle_report_side(0, d.get("npc_name") or "NPC", "",
                                       d.get("def_power"), [], [], force=True),
        },
    }


def _h_building_report_detail(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    err = _access(data)
    if err:
        return ok(code=err)
    req = req or {}
    bid, rid = _int(req.get("bid"), 0), _int(req.get("report_id"), 0)
    with st.lock:
        ensure_state(st, now)
        fw = data["triangle_war"]
        wz = _warzone(fw)
        if not wz:
            return ok(code=E_COND)
        d = (wz.get("report_details") or {}).get(str(rid))
        if not isinstance(d, dict) or _int(d.get("bid")) != bid:
            return ok(code=E_COND)
        payload = _triangle_battle_report_payload(d)
    return ok(code=0, battle_report=payload)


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
        elif name == "req_triangle_war_enter_warzone":
            res = _h_enter_warzone(srv, conn, name, req)
        elif name == "req_triangle_war_map_info":
            res = _h_map_info(srv, conn, name, req)
        elif name == "req_triangle_war_del_watch":
            res = _h_del_watch(srv, conn, name, req)
        elif name == "req_triangle_war_march_revive":
            res = _h_march_revive(srv, conn, name, req)
        elif name == "req_triangle_war_march_move":
            res = _h_march_move(srv, conn, name, req)
        elif name == "req_triangle_war_quit_warzone":
            res = _h_quit_warzone(srv, conn, name, req)
        elif name == "req_triangle_war_march_speedup":
            res = _h_march_speedup(srv, conn, name, req)
        elif name == "req_triangle_war_score_rank":
            res = _h_score_rank(srv, conn, name, req)
        elif name == "req_triangle_war_appoint_lord":
            res = _h_appoint_lord(srv, conn, name, req)
        elif name == "req_triangle_war_march_conscription":
            res = _h_march_conscription(srv, conn, name, req)
        elif name == "req_triangle_war_march_dismiss":
            res = _h_march_dismiss(srv, conn, name, req)
        elif name == "req_triangle_war_march_rush":
            res = _h_march_rush(srv, conn, name, req)
        elif name == "req_triangle_war_march_retreat":
            res = _h_march_retreat(srv, conn, name, req)
        elif name == "req_triangle_war_battle_speedup":
            res = _h_battle_speedup(srv, conn, name, req)
        elif name == "req_triangle_war_apply_for_lord":
            res = _h_apply_for_lord(srv, conn, name, req)
        elif name == "req_triangle_war_get_building_battle_report":
            res = _h_building_report(srv, conn, name, req)
        elif name == "req_triangle_war_get_player_info_by_appoint":
            res = _h_get_player_info_by_appoint(srv, conn, name, req)
        elif name == "req_triangle_war_get_building_battle_report_detail":
            res = _h_building_report_detail(srv, conn, name, req)
        elif name == "req_triangle_war_heartbeat":
            res = _h_heartbeat(srv, conn, name, req)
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


for _n in (REQ_NAMES + WARZONE_REQ_NAMES):
    if _n in features.HANDLERS or _n in _ORIG or _n.startswith("req_alliance_triangle") or _n.startswith("req_triangle_war"):
        features.HANDLERS[_n] = _make_handler(_n)
