"""Alliance Showdown / Alliance Championship (req_alliance_showdown_*): real state.

Config: tools/alliance_showdown_config.json (gen_alliance_showdown_config.py;
client v1.35.46 showdown_* configs).

Schedule (estimated anchoring, config["meta"]["estimated"]):
  * weekly season anchored Wednesday 2026-01-07 00:00 local time (cycle 7 days).
  * stage 1 apply:      offset      0 .. 169200   (47h, showdown_stage[1])
  * rounds r=1..5, base = 169200 + (r-1)*46800:
      stage 2 matching   base .. base+3600    (showdown_stage[2])
      stage 3 reorganize base+3600 .. +43200  (showdown_stage[3], deploy window)
      stage 4 fighting   base+43200 .. +46800 (showdown_stage[4]; settled at end)
  * stage 5 settle:     403200 .. 604800 (end of cycle).

State data["alliance_showdown"]:
  season, cycle_start, stage, round, stage_end, stars (alliance grade),
  max_stars (100), apply_grade, dan_awards [dan indexes already awarded],
  pid, group_aids [6], applied, player_type, player_formation, order [3],
  member_types {uid: type} (R4 overrides), records [operate records],
  invited [uids], rounds {r: {...}}, npc_rounds {r: {...}},
  npc_points {aid: pts}, season_points, history [last 10 settlements],
  settled_season, settlement (last), last_group?, _cheat [stage, round].

Scoring (estimated but deterministic, documented in config):
  * roster: player (when applied) + 19 NPC members; member power deterministic
    from (season, idx, stars) for NPC, live_state.compute_power(data)//1000
    for the player.
  * each round: opponent = paired NPC alliance from showdown_round (we are
    position 1); 3 paths (types 1,2,3) power = sum of members assigned to the
    path.  Path battles are resolved by the original client battle engine as
    sequential 1v1 waves (wave_info: loser eliminated, winner stays with
    halved bar total 1000 -> last, num++): the applied player's waves use the
    real state formation (s.player_formation heroes + soldiers) when
    buildable, NPC members use deterministic power-projected armies
    (battle_stats.projected_army_side); path result 1 atk / 2 def / 3 empty,
    match winner = more path wins, tie -> total power; draw -> no victory
    points.  Round records keep wave list + per-wave full battle_report
    payloads (build_report_payload battletype 26) + path member snapshots;
    req_alliance_showdown_battle_wave_report serves waves[wave-1] (1-based
    client index).
  * round win: victory_points[r-1] ([1,2,2,2,2,4]) and way_win_award granted
    once (audit alliance_showdown_round_settle).
  * season settle: group rank by (points, total power); star delta + award
    from showdown_rank_reward_c[dan(stars)][rank bucket]; stars clamped
    0..max_stars; crossing a showdown_dan tier grants its award once per dan
    (audit alliance_showdown_season_settle).
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import features
import experts
import live_state
from features import ok, push

_CFG = None
ACTIVITY_ID = 2430001
MOCK_UID = 200217707
MOCK_AID = 10001
WORLD_KID = 1
NPC_MEMBERS = 19
CYCLE_SEC = 7 * 86400
ANCHOR = None

E_NOT_IN_APPLY = 7701
E_NO_APPLY = 7702
E_NOT_REORG = 7703
E_NOT_IN_GROUP = 7704
E_TIME_OUT = 7705
E_NOT_OPEN = 7706
E_STOVE = 7707
E_ROUND_NOT_FINISH = 7708
E_SEASON_CLOSED = 7709
E_WAY_CHANGED = 7710
E_PLAYER_CHANGED = 7711

NPC_NAMES = ("Rival Legion", "Frost Company", "Iron Banner", "Northwind Pact",
             "Glacier Guard", "Tundra Wolves", "Snowfall Order", "Whiteout Pact")
NPC_ABBR = ("RIV", "FRS", "IRN", "NWP", "GLG", "TDW", "SNO", "WHO")
PATH_SHARE = (0.30, 0.34, 0.36)


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "alliance_showdown_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[alliance_showdown] config load failed: %r" % (e,), flush=True)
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
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _cfg() -> dict:
    return config().get("config") or {}


def _dan_rows() -> list:
    return config().get("dan") or []


def _vp() -> list:
    return [_int(x) for x in (config().get("victory_points") or [1, 2, 2, 2, 2, 4])]


def _natural_anchor(data) -> int | None:
    if isinstance(data, dict) and data.get("natural_start"):
        created = _int(data.get("created") or data.get("new_player_seeded_ts"), 0)
        if created > 0:
            lt = time.localtime(created)
            return int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
    return None


def anchor_ts(data=None) -> int:
    na = _natural_anchor(data)
    if na is not None:
        return na
    global ANCHOR
    if ANCHOR is None:
        # Wednesday 2026-01-07 00:00 local: weekly season, apply opens Wednesday 00:00
        ANCHOR = int(time.mktime((2026, 1, 7, 0, 0, 0, 0, 0, -1)))
    return ANCHOR


def cycle_start_for(now: int, data=None) -> int:
    a = anchor_ts(data)
    return a + ((int(now) - a) // CYCLE_SEC) * CYCLE_SEC


def season_for(cs: int, data=None) -> int:
    return (int(cs) - anchor_ts(data)) // CYCLE_SEC + 1


def phase_for(off: int) -> tuple:
    """Return (stage, round, stage_end_offset) for an offset inside the cycle."""
    off = max(0, int(off))
    apply_end = 169200
    if off < apply_end:
        return 1, 0, apply_end
    if off >= 403200:
        return 5, 5, CYCLE_SEC
    r = (off - apply_end) // 46800 + 1
    base = apply_end + (r - 1) * 46800
    sub = off - base
    if sub < 3600:
        return 2, r, base + 3600
    if sub < 43200:
        return 3, r, base + 43200
    return 4, r, base + 46800


def completed_rounds(off: int) -> int:
    """Number of rounds whose fighting stage has finished by `off`."""
    off = int(off)
    if off >= 403200:
        return 5
    if off < 169200 + 46800:
        return 0
    return min(5, (off - 169200) // 46800)


# ---------------------------------------------------------------------------
# deterministic simulation helpers (estimated)
# ---------------------------------------------------------------------------

def _h(*vals) -> int:
    x = 0x811C9DC5
    for v in vals:
        v = int(v) & 0xFFFFFFFF
        for shift in (0, 8, 16, 24):
            x ^= (v >> shift) & 0xFF
            x = (x * 0x01000193) & 0xFFFFFFFF
    return x


def group_aids(season: int) -> list:
    aids = [MOCK_AID]
    i = 1
    while len(aids) < 6:
        aid = 9300000 + (_h(season, i, 515) % 80000)
        if aid not in aids:
            aids.append(aid)
        i += 1
    return aids


def npc_identity(aid: int) -> tuple:
    h = _h(aid, 313)
    return NPC_NAMES[h % len(NPC_NAMES)], NPC_ABBR[h % len(NPC_ABBR)]


def dan_index(stars: int) -> int:
    """Client GRead.AllianceWarRead.GetDanId: tier index 1..16 for a star count."""
    stars = _int(stars)
    rows = _dan_rows()
    if not rows:
        return 1
    if stars > rows[-1]["star"]:
        return len(rows)
    for i in range(len(rows) - 1):
        if rows[i]["star"] < stars <= rows[i + 1]["star"]:
            return i + 1
    return 1


def rank_bucket(rank: int) -> str:
    rank = _int(rank, 6)
    if rank == 1:
        return "1"
    if rank in (2, 3):
        return "2~3"
    if rank in (4, 5):
        return "4~5"
    return "6"


def rank_reward_row(stars: int, rank: int) -> dict:
    d = dan_index(stars)
    bucket = rank_bucket(rank)
    for r in (config().get("rank_reward_c") or []):
        if _int(r.get("dan")) == d and str(r.get("rank")) == bucket:
            return r
    return {"dan": d, "star": "0", "rank": bucket, "award": []}


def _parse_delta(s) -> int:
    try:
        return int(str(s).strip())
    except (TypeError, ValueError):
        return 0


def _alliance(data: dict) -> dict | None:
    al = data.get("alliance")
    return al if isinstance(al, dict) else None


def player_name(data: dict) -> str:
    return str(data.get("nickname") or "Chief")


def player_power(data: dict) -> int:
    try:
        return max(1, live_state.compute_power(data) // 1000)
    except Exception:  # noqa: BLE001
        return 1000


def npc_member_power(season: int, idx: int, stars: int) -> int:
    return 120000 + (_h(season, idx, 91) % 300000) + max(0, int(stars)) * 1500


def npc_member_type(season: int, idx: int) -> int:
    return ((idx + season) % 3) + 1


def npc_alliance_power(season: int, aid: int, stars: int = 0) -> int:
    return 2400000 + (_h(season, aid, 41) % 3000000) + max(0, int(stars)) * 8000


def npc_alliance_stars(season: int, aid: int, my_stars: int) -> int:
    h = _h(season, aid, 57) % 25
    return max(0, min(100, int(my_stars) + h - 12))


def opp_round_of(season: int, round_idx: int) -> int:
    """Position (1..6) in the group paired with position 1 in the given round."""
    rounds = config().get("rounds") or []
    if not rounds:
        return 2
    lst = rounds[(max(1, min(5, int(round_idx))) - 1)]
    pairs = [(lst[0], lst[1]), (lst[2], lst[3]), (lst[4], lst[5])]
    for a, b in pairs:
        if a == 1:
            return b
        if b == 1:
            return a
    return 2


def opponent_for_round(season: int, round_idx: int) -> int:
    pos = opp_round_of(season, round_idx)
    return group_aids(season)[pos - 1]


def opp_path_powers(season: int, round_idx: int, opp_aid: int) -> dict:
    base = npc_alliance_power(season, opp_aid, npc_alliance_stars(season, opp_aid, 0))
    out = {}
    for t in (1, 2, 3):
        j = 88 + (_h(season, round_idx, opp_aid, t) % 25)
        out[t] = int(base * PATH_SHARE[t - 1] * j / 100.0)
    return out


def opp_roster(season: int, round_idx: int, opp_aid: int) -> list:
    """20 NPC opponent members whose powers sum to opp_path_powers by type."""
    pp = opp_path_powers(season, round_idx, opp_aid)
    out = []
    for t in (1, 2, 3):
        idxs = [i for i in range(1, 21) if ((i + season) % 3) + 1 == t]
        weights = [500 + (_h(season, opp_aid, round_idx, i, 73) % 1000) for i in idxs]
        sw = sum(weights) or 1
        acc = 0
        for j, i in enumerate(idxs):
            if j == len(idxs) - 1:
                pw = max(1, pp[t] - acc)
            else:
                pw = int(pp[t] * weights[j] / sw)
            acc += pw
            out.append({"uid": 940000000 + (opp_aid % 1000) * 100 + i, "name": "Rival%02d" % i,
                        "type": t, "power": int(pw)})
    return out


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _start_season(s: dict, data: dict, cs: int, now: int) -> None:
    stars = max(0, _int(s.get("stars"), 0))
    keep = {
        "stars": stars, "dan_awards": list(s.get("dan_awards") or []),
        "history": list(s.get("history") or [])[-10:],
        "settled_season": s.get("settled_season"), "settlement": s.get("settlement"),
        "last_group": s.get("last_group"),
    }
    season = season_for(cs, data)
    stage, rnd, end_off = phase_for(int(now) - int(cs))
    s.clear()
    s.update({
        "season": season, "cycle_start": int(cs), "stage": stage, "round": rnd,
        "stage_end": int(cs) + int(end_off), "max_stars": 100, "apply_grade": stars,
        "pid": 5000 + (_h(season, 7) % 4000), "group_aids": group_aids(season),
        "applied": False, "player_type": 1, "player_formation": {},
        "order": [1, 2, 3], "member_types": {}, "records": [], "invited": [],
        "rounds": {}, "npc_rounds": {}, "npc_points": {}, "season_points": 0,
        "last_tick": int(now), "_cheat": None,
        **{k: v for k, v in keep.items() if k != "last_group"},
    })
    s["last_group"] = keep.get("last_group")
    na = _natural_anchor(data)
    if na is not None:
        s["_anchor"] = int(na)


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        s = st.data.get("alliance_showdown")
        if not isinstance(s, dict) or not s.get("season"):
            s = {}
            st.data["alliance_showdown"] = s
            _start_season(s, st.data, cycle_start_for(now, st.data), now)
            st.save()
        return True


def member_type(s: dict, uid: int) -> int:
    if _int(uid) == MOCK_UID:
        return _int(s.get("player_type"), 1) or 1
    ov = (s.get("member_types") or {}).get(str(_int(uid)))
    if ov:
        return max(1, min(3, _int(ov)))
    idx = _int(uid) - 200218000
    return npc_member_type(_int(s.get("season"), 1), idx)


def members_list(s: dict, data: dict) -> list:
    """Applied roster: player (if applied) + 19 NPC members."""
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    out = []
    if s.get("applied"):
        out.append({"uid": MOCK_UID, "name": player_name(data), "type": member_type(s, MOCK_UID),
                    "power": player_power(data)})
    for idx in range(1, NPC_MEMBERS + 1):
        uid = 200218000 + idx
        out.append({"uid": uid, "name": "Chief%02d" % idx, "type": member_type(s, uid),
                    "power": npc_member_power(season, idx, stars)})
    return out


def path_totals(s: dict, data: dict, members: list | None = None) -> dict:
    mem = members if members is not None else members_list(s, data)
    out = {1: {"count": 0, "power": 0}, 2: {"count": 0, "power": 0}, 3: {"count": 0, "power": 0}}
    for m in mem:
        t = max(1, min(3, _int(m.get("type"), 1)))
        out[t]["count"] += 1
        out[t]["power"] += _int(m.get("power"), 0)
    return out


def way_cells(s: dict, data: dict, members: list | None = None) -> list:
    tot = path_totals(s, data, members)
    return [{"type": t, "value": {"count": int(tot[t]["count"]), "power": int(tot[t]["power"])}}
            for t in (1, 2, 3)]


def opp_cells(season: int, round_idx: int, opp_aid: int) -> list:
    pp = opp_path_powers(season, round_idx, opp_aid)
    return [{"type": t, "value": {"count": 7 if t != 2 else 6, "power": int(pp[t])}} for t in (1, 2, 3)]


def _battle_round_now(s: dict) -> int:
    stg = _int(s.get("stage"), 1)
    return _int(s.get("round"), 0) if 2 <= stg <= 5 else 0


def _target_round(s: dict) -> int:
    stg = _int(s.get("stage"), 1)
    rnd = _int(s.get("round"), 0)
    if 2 <= stg <= 4 and rnd >= 1:
        return rnd
    if stg == 5:
        return max(5, rnd)
    return 1


def standings(s: dict, data: dict) -> list:
    """Group standings: list of {aid, star, score, flag, kill_count, kill_power} sorted."""
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    mem = members_list(s, data)
    my_power = sum(_int(m["power"]) for m in mem)
    rows = []
    for aid in (s.get("group_aids") or [MOCK_AID]):
        aid = _int(aid)
        if aid == MOCK_AID:
            rows.append({"aid": aid, "star": stars, "score": _int(s.get("season_points"), 0),
                         "flag": _my_flags(s), "kill_count": _int(s.get("kill_count"), 0),
                         "kill_power": _my_kill_power(s), "_power": my_power})
        else:
            pts = _int((s.get("npc_points") or {}).get(str(aid)), 0)
            asc = npc_alliance_stars(season, aid, stars)
            rows.append({"aid": aid, "star": asc, "score": pts,
                         "flag": _npc_flags(s, aid), "kill_count": 3 + (_h(season, aid, 15) % 12),
                         "kill_power": npc_alliance_power(season, aid, asc) * (2 + _h(season, aid, 17) % 4),
                         "_power": npc_alliance_power(season, aid, asc)})
    rows.sort(key=lambda r: (-int(r["score"]), -int(r["_power"]), int(r["aid"])))
    return rows


def group_standings(s: dict, data: dict) -> list:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in standings(s, data)]


def my_rank(s: dict, data: dict) -> int:
    for i, r in enumerate(standings(s, data), start=1):
        if r["aid"] == MOCK_AID:
            return i
    return 1


def _my_flags(s: dict) -> int:
    return sum(_int((r or {}).get("my_flags"), 0) for r in (s.get("rounds") or {}).values())


def _my_kill_power(s: dict) -> int:
    return sum(_int((r or {}).get("kill_power"), 0) for r in (s.get("rounds") or {}).values())


def _npc_flags(s: dict, aid: int) -> int:
    fl = 0
    for r in (s.get("npc_rounds") or {}).values():
        for m in (r.get("matches") or []):
            if _int(m.get("atk")) == _int(aid):
                fl += _int(m.get("atk_flags"))
            elif _int(m.get("def")) == _int(aid):
                fl += _int(m.get("def_flags"))
    return fl


def activity_payload(s: dict, now: int | None = None) -> dict:
    cs = _int(s.get("cycle_start"), 0)
    return {"season": _int(s.get("season"), 1), "stage": _int(s.get("stage"), 1),
            "round": _int(s.get("round"), 0), "starttime": cs,
            "stagetime": _int(s.get("stage_end"), cs + CYCLE_SEC),
            "endtime": cs + CYCLE_SEC}


# ---------------------------------------------------------------------------
# Natural-start Alliance Showdown opening gate:
#   client showdown_config[1].player_level = 10 -> enrollment/UI requires
#   Furnace >= 10 (AllianceWarHelper.GetRedPointEnroll) and a real alliance
#   (AllianceCtrl.IsPlayerInAlliance; AllianceWarActivityView shows the
#   no-alliance state / furnace requirement).  activity_prefab[2301001]
#   (showdown_ui_1) has an empty open_condiftion, so the server state is the
#   gate authority.  Natural accounts get closed activity pushes (endtime 0
#   -> AllianceWarCtrl:IsOpenActivity() false) and 3503 on all requests until
#   Furnace >= 10 + data.alliance; then tick announces the active season once
#   per cycle.  Legacy fixtures keep the previous always-open behaviour.
# ---------------------------------------------------------------------------
SHOWDOWN_OPEN_FURNACE_LV = 10


def natural_unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return True
    b = (data.get("buildings") or {}).get("301")
    al = data.get("alliance")
    return (_int(b.get("lv")) if isinstance(b, dict) else 0) >= SHOWDOWN_OPEN_FURNACE_LV \
        and isinstance(al, dict) and _int(al.get("aid")) > 0


def closed_kingdom_payload() -> dict:
    return {"id": ACTIVITY_ID, "starttime": 0, "endtime": 0}


def closed_global_payload() -> dict:
    return {"season": 0, "stage": 0, "round": 0, "starttime": 0,
            "stagetime": 0, "endtime": 0}


def init_payloads(data: dict, now: int | None = None) -> dict:
    """notify_alliance_showdown_{activity,global_activity,grade} payloads."""
    now = _now() if now is None else int(now)
    if not natural_unlocked(data):
        return {"kingdom": closed_kingdom_payload(), "global": closed_global_payload(),
                "grade": {"grade": 0, "max_grade": 0}}
    s = data.get("alliance_showdown") or {}
    return {
        "kingdom": kingdom_activity_payload(s),
        "global": activity_payload(s, now),
        "grade": {"grade": _int(s.get("stars"), 0),
                  "max_grade": _int(s.get("max_stars"), 100)},
    }


def kingdom_activity_payload(s: dict) -> dict:
    cs = _int(s.get("cycle_start"), 0)
    return {"id": ACTIVITY_ID, "starttime": cs, "endtime": cs + CYCLE_SEC}


def _reward_pushes(res_add, bag_add) -> list:
    out = []
    if res_add:
        out.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        out.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out


# ---------------------------------------------------------------------------
# round / season settlement
# ---------------------------------------------------------------------------

def _npc_match(season: int, rnd: int, aid_a: int, aid_b: int) -> tuple:
    """Deterministic NPC vs NPC match -> (winner_aid, flags_a, flags_b)."""
    pa = npc_alliance_power(season, aid_a) * (85 + (_h(season, rnd, aid_a, 301) % 31)) // 100
    pb = npc_alliance_power(season, aid_b) * (85 + (_h(season, rnd, aid_b, 301) % 31)) // 100
    fa = fb = 0
    for t in (1, 2, 3):
        xa = int(pa * PATH_SHARE[t - 1] * (88 + (_h(season, rnd, aid_a, t, 307) % 25)) / 100.0)
        xb = int(pb * PATH_SHARE[t - 1] * (88 + (_h(season, rnd, aid_b, t, 307) % 25)) / 100.0)
        if xa > xb:
            fa += 1
        elif xb > xa:
            fb += 1
    if fa > fb:
        return aid_a, fa, fb
    if fb > fa:
        return aid_b, fb, fa
    if pa >= pb:
        return aid_a, fa, fb
    return aid_b, fb, fa


SHOWDOWN_BATTLE_TYPE = 26  # MailDefine.BattleType.Showdown


def _showdown_soldier_type(sid: int) -> int:
    sid = _int(sid)
    if 12001 <= sid <= 12003:
        return sid - 12000
    t = sid // 10000
    return t if t in (1, 2, 3) else 0


def _default_soldier_id(stype: int) -> int:
    try:
        import arena_slg as _ar
        return _ar._default_soldier_id(stype)
    except Exception:  # noqa: BLE001
        return int(stype) * 10000 + 100


def _meta_build(player: dict, member_id: int, heroes: list, experts: list,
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


def _member_playerinfo(data: dict, s: dict, mem: dict, *, abbr: str = "",
                       lv: int = 30, image: int = 1001) -> dict:
    uid = _int(mem.get("uid"))
    name = str(mem.get("name") or "")
    if uid == MOCK_UID:
        al = _alliance(data) or {}
        try:
            lv = max(1, _int(((data.get("buildings") or {}).get("301") or {}).get("lv", 30)))
        except Exception:  # noqa: BLE001
            lv = 30
        try:
            image = _int(live_state.player_image(data))
        except Exception:  # noqa: BLE001
            image = 1001
        abbr = str(al.get("abbr") or abbr or "")
        name = name or player_name(data)
    return {"uid": uid, "lv": max(1, _int(lv, 30)), "nickName": name,
            "image": _int(image, 1001), "abbr": str(abbr or ""),
            "power": _int(mem.get("power")), "custom_image": "",
            "skin_map": [], "kid": WORLD_KID}


def _list_playerinfo(data: dict, s: dict, mem: dict, *, abbr: str) -> dict:
    """showdown_battle_player wire fields only (uid/lv/nickName/image/power/
    custom_image; abbr/kid are not part of the proto struct)."""
    uid = _int(mem.get("uid"))
    if uid == MOCK_UID:
        p = _member_playerinfo(data, s, mem, abbr=abbr)
        return {"uid": p["uid"], "lv": p["lv"], "nickName": p["nickName"],
                "image": p["image"], "power": p["power"],
                "custom_image": p["custom_image"]}
    return {"uid": uid, "lv": 30, "nickName": str(mem.get("name") or ""),
            "image": 1001, "power": _int(mem.get("power")), "custom_image": ""}


def _member_engine_side(data: dict, s: dict, mem: dict, *, abbr: str = "") -> dict:
    """Build {side, alloc, meta, kind, uid} for one showdown member.

    Self member: real formation (s.player_formation) built with
    side_with_counts_alloc when at least one formation hero exists in state;
    otherwise power-projected.  NPC members (teammates / rivals): deterministic
    projected_army_side(member power)."""
    import battle_stats as _bs
    import arena_slg as _ar
    uid = _int(mem.get("uid"))
    power = _int(mem.get("power"), 100000)
    player = _member_playerinfo(data, s, mem, abbr=abbr)
    if uid == MOCK_UID:
        try:
            fmt = _fmt_formation(s.get("player_formation"))
            pairs = []
            for p in fmt.get("hero_id") or []:
                pos, hid = _int(p.get("k")), _int(p.get("v"))
                if 1 <= pos <= 5 and hid > 0 and str(hid) in (data.get("heroes") or {}):
                    pairs.append([pos, hid])
            counts = {1: 0, 2: 0, 3: 0}
            has_sol = False
            soldier_ids = _ar._soldier_id_map(data)
            for p in fmt.get("soldier") or []:
                sid, cnt = _int(p.get("k")), _int(p.get("v"))
                if cnt <= 0 or sid <= 0:
                    continue
                st = _showdown_soldier_type(sid)
                if st in counts:
                    counts[st] += cnt
                    has_sol = True
                    if 12001 <= sid <= 12003:
                        soldier_ids[str(st)] = {"id": _default_soldier_id(st), "star": 0}
                    else:
                        soldier_ids[str(st)] = {"id": sid, "star": 0}
            if not has_sol and pairs:
                counts = {1: 500, 2: 300, 3: 200}
            soldier_ids = _bs.player_soldier_meta(data, soldier_ids)
            if pairs:
                side, alloc = _bs.side_with_counts_alloc(data, pairs, counts)
                if side:
                    heroes = []
                    for pos, hid in pairs:
                        info = _bs.hero_recon_info(data, hid, idx=pos)
                        if info:
                            heroes.append(info)
                    heroes.sort(key=lambda h: h["idx"])
                    meta = _meta_build(
                        player, 1, heroes, _ar._experts_battle_list(data),
                        _ar._lords_equipment_report(data), alloc, soldier_ids,
                        _bs.ext_soldier_skills_from_state(data, soldier_ids))
                    return {"side": side, "alloc": alloc, "meta": meta,
                            "kind": "self_real", "uid": uid}
        except Exception as e:  # noqa: BLE001
            print("[alliance_showdown] self side build failed: %r" % (e,), flush=True)
    side = _bs.projected_army_side(power, units=2, soldier_num=5)
    alloc = _bs.alloc_from_side(data, side)
    sids = {str(t): {"id": _default_soldier_id(t), "star": 0} for t in (1, 2, 3)}
    meta = _meta_build(player, 1, [], [], [], alloc, sids)
    return {"side": side, "alloc": alloc, "meta": meta,
            "kind": "projected", "uid": uid}


def _showdown_wave_battle(data: dict, s: dict, *, season: int, rnd: int, typ: int,
                          wave_idx: int, atk_info: dict, def_info: dict) -> dict:
    """Run one showdown 1v1 wave through the original battle engine."""
    import battle_stats as _bs
    seed = 700000 + ((_int(season) * 1009 + _int(rnd) * 97 + _int(typ) * 29
                      + _int(wave_idx) * 13) & 0x7FFFF)
    flat = _bs.make_battle(
        copy.deepcopy(atk_info["side"]), copy.deepcopy(def_info["side"]),
        seed=seed, battle_type=SHOWDOWN_BATTLE_TYPE, limit_time=120000,
        battle_id=(_int(season) * 100000 + _int(rnd) * 1000
                   + _int(typ) * 100 + _int(wave_idx)))
    er = _bs.simulate(flat, with_units=True)
    win_atk = bool(er.get("is_victory"))
    payload = _bs.build_report_payload(
        battletype=SHOWDOWN_BATTLE_TYPE, seed=seed, kid=WORLD_KID,
        atk_won=win_atk, flat=flat, result=er,
        atk_meta=copy.deepcopy(atk_info["meta"]),
        def_meta=copy.deepcopy(def_info["meta"]))
    return {"win_atk": win_atk, "seed": seed, "payload": payload,
            "time": int(er.get("battle_time") or 0),
            "frames": int(er.get("frames") or 0),
            "kill_events": len(er.get("kill_events") or [])}


def _resolve_showdown_path(data: dict, s: dict, *, season: int, rnd: int, typ: int,
                           atk_members: list, def_members: list,
                           atk_abbr: str = "", def_abbr: str = "") -> dict:
    """Resolve one path (type 1..3) as sequential 1v1 engine waves.

    Each wave fights the current attacker vs current defender: loser is
    eliminated (next member enters), winner stays with halved bar
    (total 1000, count -> last, num++).  Returns path result (1 atk / 2 def /
    3 both empty), client wave_info list, battle_report payload per wave and
    engine meta summary."""
    atk_list = list(atk_members or [])
    def_list = list(def_members or [])
    if not atk_list and not def_list:
        return {"result": 3, "waves": [], "reports": [],
                "engine": {"battles": 0, "kill_events": 0, "self_real": False}}
    if not atk_list or not def_list:
        mem = (atk_list or def_list)[0]
        side_key = "atk" if atk_list else "def"
        wave = {"result": 1 if atk_list else 2}
        wave[side_key] = {"id": _int(mem["uid"]), "total": 1000, "count": 1000,
                          "last": 1000, "num": 1, "power": _int(mem.get("power"))}
        return {"result": 1 if atk_list else 2, "waves": [wave],
                "reports": [None],
                "engine": {"battles": 0, "kill_events": 0, "self_real": False}}
    cache = {}

    def info_for(mem, abbr):
        key = (_int(mem["uid"]), str(abbr or ""))
        if key not in cache:
            cache[key] = _member_engine_side(data, s, mem, abbr=abbr)
        return cache[key]

    state = {}

    def st_of(mem):
        uid = _int(mem["uid"])
        if uid not in state:
            state[uid] = {"total": 1000, "count": 1000, "num": 0}
        return state[uid]

    ai = di = 0
    waves, reports = [], []
    battles = 0
    kills = 0
    while ai < len(atk_list) and di < len(def_list):
        amem, dmem = atk_list[ai], def_list[di]
        ast, dst = st_of(amem), st_of(dmem)
        battle = _showdown_wave_battle(
            data, s, season=season, rnd=rnd, typ=typ, wave_idx=len(waves) + 1,
            atk_info=info_for(amem, atk_abbr), def_info=info_for(dmem, def_abbr))
        battles += 1
        kills += _int(battle.get("kill_events"))
        a_before, d_before = int(ast["count"]), int(dst["count"])
        win_atk = bool(battle["win_atk"])
        ast["num"] += 1
        dst["num"] += 1
        if win_atk:
            ast["count"] = max(1, int(ast["count"]) // 2)
            dst["count"] = 0
            di += 1
        else:
            dst["count"] = max(1, int(dst["count"]) // 2)
            ast["count"] = 0
            ai += 1
        waves.append({
            "atk": {"id": _int(amem["uid"]), "total": int(ast["total"]),
                    "count": a_before, "last": int(ast["count"]),
                    "num": int(ast["num"]), "power": _int(amem.get("power"))},
            "def": {"id": _int(dmem["uid"]), "total": int(dst["total"]),
                    "count": d_before, "last": int(dst["count"]),
                    "num": int(dst["num"]), "power": _int(dmem.get("power"))},
            "result": 1 if win_atk else 2,
        })
        reports.append(battle.get("payload"))
    if ai < len(atk_list):
        result = 1
    elif di < len(def_list):
        result = 2
    else:
        result = 1 if waves and _int(waves[-1]["result"]) == 1 else 2
    return {"result": result, "waves": waves, "reports": reports,
            "engine": {"engine": "original_v1.35.46", "battles": battles,
                       "kill_events": kills,
                       "self_real": any(v.get("kind") == "self_real"
                                        for v in cache.values())}}


def _finalize_round(st, s: dict, data: dict, rnd: int, now: int) -> list:
    pushes: list = []
    rnd = _int(rnd)
    if rnd < 1 or rnd > 5 or str(rnd) in (s.get("rounds") or {}):
        return pushes
    season = _int(s.get("season"), 1)
    vp = _vp()
    v = vp[rnd - 1] if rnd - 1 < len(vp) else 2
    members = members_list(s, data)
    my_tot = path_totals(s, data, members)
    opp_aid = opponent_for_round(season, rnd)
    opp_p = opp_path_powers(season, rnd, opp_aid)
    roster = opp_roster(season, rnd, opp_aid)
    my_abbr = str((_alliance(data) or {}).get("abbr") or "MOCK")
    _, opp_abbr = npc_identity(opp_aid)
    paths = []
    waves_by_type = {}
    reports_by_type = {}
    path_lists = {}
    engine_tot = {"battles": 0, "kill_events": 0, "self_real": False}
    my_flags = opp_flags = 0
    for t in (1, 2, 3):
        mp, op = _int(my_tot[t]["power"]), _int(opp_p[t])
        atk_mems = [m for m in members if _int(m.get("type")) == t]
        def_mems = [m for m in roster if _int(m.get("type")) == t]
        try:
            pres = _resolve_showdown_path(
                data, s, season=season, rnd=rnd, typ=t,
                atk_members=atk_mems, def_members=def_mems,
                atk_abbr=my_abbr, def_abbr=opp_abbr)
            res = _int(pres.get("result"), 3)
            if res not in (1, 2, 3):
                res = 3
            waves_by_type[str(t)] = pres.get("waves") or []
            reports_by_type[str(t)] = pres.get("reports") or []
            eng = pres.get("engine") or {}
            engine_tot["battles"] += _int(eng.get("battles"))
            engine_tot["kill_events"] += _int(eng.get("kill_events"))
            engine_tot["self_real"] = bool(engine_tot["self_real"] or eng.get("self_real"))
        except Exception as e:  # noqa: BLE001
            print("[alliance_showdown] path %d engine failed: %r" % (t, e), flush=True)
            res = 1 if mp > op else (2 if mp < op else 3)
            waves_by_type[str(t)] = []
            reports_by_type[str(t)] = []
        path_lists[str(t)] = {
            "atk": [{"id": _int(m["uid"]), "power": _int(m["power"]),
                     "playerinfo": _list_playerinfo(data, s, m, abbr=my_abbr)}
                    for m in atk_mems],
            "def": [{"id": _int(m["uid"]), "power": _int(m["power"]),
                     "playerinfo": _list_playerinfo(data, s, m, abbr=opp_abbr)}
                    for m in def_mems],
        }
        if res == 1:
            my_flags += 1
        elif res == 2:
            opp_flags += 1
        best_uid, best_pw = 0, -1
        for m in members:
            if _int(m.get("type")) == t and _int(m.get("power")) > best_pw:
                best_uid, best_pw = _int(m.get("uid")), _int(m.get("power"))
        paths.append({"type": t, "my_power": mp, "opp_power": op, "result": res,
                      "mvp": int(best_uid)})
    my_total = sum(_int(my_tot[t]["power"]) for t in (1, 2, 3))
    opp_total = sum(_int(opp_p[t]) for t in (1, 2, 3))
    if my_flags > opp_flags:
        mres = 1
    elif opp_flags > my_flags:
        mres = 2
    elif my_total > opp_total:
        mres = 1
    elif my_total < opp_total:
        mres = 2
    else:
        mres = 3
    my_pts = v if mres == 1 else 0
    opp_pts = v if mres == 2 else 0
    mvp = _round_mvp(members, paths)
    out: list = []
    if mres == 1:
        out, res_add, bag_add = experts._grant_pairs(st, _cfg().get("way_win_award") or [],
                                                     "alliance_showdown_round_reward")
        pushes += _reward_pushes(res_add, bag_add)
    name, _abbr = npc_identity(opp_aid)
    rec = {"round": rnd, "opp_aid": int(opp_aid), "opp_name": name, "result": mres,
           "my_flags": my_flags, "opp_flags": opp_flags, "my_pts": my_pts, "opp_pts": opp_pts,
           "my_total": my_total, "opp_total": opp_total, "paths": paths, "mvp": int(mvp),
           "kill_power": int(min(my_total, opp_total) * 0.6), "reward": out, "ts": int(now),
           "report_id": "sd%d_%d_%d" % (season, rnd, MOCK_AID),
           "waves": waves_by_type, "wave_reports": reports_by_type,
           "path_lists": path_lists,
           "engine": dict(engine_tot, engine="original_v1.35.46")}
    s.setdefault("rounds", {})[str(rnd)] = rec
    s["season_points"] = _int(s.get("season_points"), 0) + my_pts
    # NPC-vs-NPC matches of this round (the other pairs)
    rounds_cfg = config().get("rounds") or []
    npc_matches = []
    npc_pts = s.setdefault("npc_points", {})
    if rounds_cfg:
        lst = rounds_cfg[rnd - 1]
        aids = s.get("group_aids") or []
        for a_pos, b_pos in ((lst[2], lst[3]), (lst[4], lst[5])):
            if 1 in (a_pos, b_pos):
                continue
            aid_a, aid_b = _int(aids[a_pos - 1]), _int(aids[b_pos - 1])
            win, fa, fb = _npc_match(season, rnd, aid_a, aid_b)
            pts = 0
            if win == aid_a and fa > fb:
                npc_pts[str(aid_a)] = _int(npc_pts.get(str(aid_a)), 0) + v
                pts = v
            elif win == aid_b and fb > fa:
                npc_pts[str(aid_b)] = _int(npc_pts.get(str(aid_b)), 0) + v
                pts = v
            npc_matches.append({"atk": aid_a, "def": aid_b, "atk_flags": fa, "def_flags": fb,
                                "winner": win, "points": pts})
        # own match points for the opponent when we lose
        if opp_pts:
            npc_pts[str(opp_aid)] = _int(npc_pts.get(str(opp_aid)), 0) + opp_pts
        npc_matches.append({"atk": MOCK_AID, "def": int(opp_aid), "atk_flags": my_flags,
                            "def_flags": opp_flags, "winner": MOCK_AID if mres == 1 else (opp_aid if mres == 2 else 0),
                            "points": my_pts})
    s.setdefault("npc_rounds", {})[str(rnd)] = {"round": rnd, "matches": npc_matches}
    st.save()
    st.audit("alliance_showdown_round_settle", category="alliance",
             before={"round": rnd, "stage": _int(s.get("stage"), 1)},
             after={"result": mres, "my_flags": my_flags, "opp_flags": opp_flags,
                    "my_pts": my_pts, "opp_pts": opp_pts},
             detail={"season": season, "opp_aid": int(opp_aid), "opp_total": opp_total,
                     "my_total": my_total, "mvp": int(mvp), "reward": out,
                     "paths": [{k: p[k] for k in ("type", "my_power", "opp_power", "result")} for p in paths],
                    "waves": {k: len(v) for k, v in waves_by_type.items()},
                    "engine": rec.get("engine")})
    return pushes


def _round_mvp(members: list, paths: list) -> int:
    best_uid, best_pw = 0, -1
    for p in paths:
        if _int(p.get("result")) == 1 and _int(p.get("mvp")) > 0:
            for m in members:
                if _int(m.get("uid")) == _int(p.get("mvp")) and _int(m.get("power")) > best_pw:
                    best_uid, best_pw = _int(m.get("uid")), _int(m.get("power"))
    if best_uid:
        return best_uid
    for m in members:
        if _int(m.get("power")) > best_pw:
            best_uid, best_pw = _int(m.get("uid")), _int(m.get("power"))
    return best_uid


def _finish_season(st, s: dict, data: dict, now: int) -> list:
    pushes: list = []
    cs = _int(s.get("cycle_start"), 0)
    due = completed_rounds(int(now) - cs) if not s.get("_cheat") else 5
    for r in range(1, max(due, len(s.get("rounds") or {})) + 1):
        if r <= 5 and str(r) not in (s.get("rounds") or {}):
            pushes += _finalize_round(st, s, data, r, now)
    season = _int(s.get("season"), 1)
    rows = standings(s, data)
    rank = 1
    for i, row in enumerate(rows, start=1):
        if row["aid"] == MOCK_AID:
            rank = i
            break
    stars_before = _int(s.get("stars"), 0)
    dan_before = dan_index(stars_before)
    rrow = rank_reward_row(stars_before, rank)
    delta = _parse_delta(rrow.get("star"))
    max_stars = _int(s.get("max_stars"), 100)
    stars_after = max(0, min(max_stars, stars_before + delta))
    out, res_add, bag_add = experts._grant_pairs(st, rrow.get("award") or [], "alliance_showdown_rank_reward")
    pushes += _reward_pushes(res_add, bag_add)
    dan_after = dan_index(stars_after)
    awarded = set(_int(x) for x in (s.get("dan_awards") or []))
    dan_rewards = []
    for idx in range(dan_before, dan_after + 1):
        rows_d = _dan_rows()
        if idx < 1 or idx > len(rows_d) or idx in awarded:
            continue
        award = rows_d[idx - 1].get("award") or []
        if not award:
            continue
        o2, ra2, ba2 = experts._grant_pairs(st, award, "alliance_showdown_dan_reward")
        pushes += _reward_pushes(ra2, ba2)
        awarded.add(idx)
        dan_rewards.append({"dan": idx, "reward": o2})
    s["dan_awards"] = sorted(awarded)
    summary = {"season": season, "rank": rank, "points": _int(s.get("season_points"), 0),
               "stars_before": stars_before, "stars_after": stars_after, "delta": delta,
               "dan_before": dan_before, "dan_after": dan_after,
               "rank_bucket": rank_bucket(rank), "reward": out, "dan_rewards": dan_rewards,
               "rounds": len(s.get("rounds") or {}), "ts": int(now)}
    hist = list(s.get("history") or [])
    hist.insert(0, summary)
    s["history"] = hist[:10]
    s["stars"] = stars_after
    s["settled_season"] = season
    s["settlement"] = summary
    s["last_group"] = {"season": season, "group": _group_payload(st, s, data)}
    pushes.append(("notify_alliance_showdown_grade", {"grade": stars_after, "max_grade": max_stars}))
    st.save()
    st.audit("alliance_showdown_season_settle", category="alliance",
             before={"season": season, "stars": stars_before, "dan": dan_before},
             after={"stars": stars_after, "dan": dan_after, "rank": rank},
             detail={"points": summary["points"], "delta": delta, "reward": out,
                     "dan_rewards": dan_rewards, "standings": rows})
    final = (s.get("rounds") or {}).get("5") or {}
    if s.get("applied") and _int(final.get("result")) == 1:
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "championship_win", 1, now)
        except Exception:  # noqa: BLE001
            pass
    return pushes


# ---------------------------------------------------------------------------
# schedule sync
# ---------------------------------------------------------------------------

def sync(st, now: int | None = None) -> list:
    now = _now() if now is None else int(now)
    pushes: list = []
    with st.lock:
        data = st.data
        s = data.get("alliance_showdown")
        if not isinstance(s, dict) or not s.get("season"):
            s = {}
            data["alliance_showdown"] = s
            _start_season(s, data, cycle_start_for(now, data), now)
            st.save()
            return []
        cs = cycle_start_for(now, data)
        old_cs = _int(s.get("cycle_start"), 0)
        if cs > old_cs:
            pushes += _finish_season(st, s, data, now)
            _start_season(s, data, cs, now)
            pushes.append(("notify_alliance_showdown_global_activity", {"activity": activity_payload(s, now)}))
            pushes.append(("notify_alliance_showdown_activity", {"activity": kingdom_activity_payload(s)}))
            st.save()
            return pushes
        # round settlements due by real clock (independent of cheat stage overrides)
        due = completed_rounds(int(now) - cs) if not s.get("_cheat") else 0
        for r in range(1, due + 1):
            if str(r) not in (s.get("rounds") or {}):
                pushes += _finalize_round(st, s, data, r, now)
        stage, rnd, end_off = phase_for(int(now) - cs)
        cheat = s.get("_cheat")
        if cheat:
            tgt_stage, tgt_round = _int(cheat[0]), _int(cheat[1])
        else:
            tgt_stage, tgt_round = stage, rnd
        if (tgt_stage, tgt_round) != (_int(s.get("stage"), 1), _int(s.get("round"), 0)):
            s["stage"], s["round"] = tgt_stage, tgt_round
            if not cheat:
                s["stage_end"] = int(cs) + int(end_off)
            pushes.append(("notify_alliance_showdown_global_activity", {"activity": activity_payload(s, now)}))
            st.save()
        s["last_tick"] = now
    return pushes


def _flush(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    if st.data.get("natural_start") and not natural_unlocked(st.data):
        return False
    pushes = sync(st, now)
    if st.data.get("natural_start"):
        s = st.data.get("alliance_showdown") or {}
        cs = _int(s.get("cycle_start"), 0)
        if cs and _int(s.get("_natural_announced_cycle"), -1) != cs:
            with st.lock:
                s["_natural_announced_cycle"] = cs
                st.save()
            pp = init_payloads(st.data, now)
            pushes = [
                ("notify_alliance_showdown_activity", {"activity": pp["kingdom"]}),
                ("notify_alliance_showdown_global_activity", {"activity": pp["global"]}),
                ("notify_alliance_showdown_grade", pp["grade"]),
            ] + pushes
    if pushes:
        _flush(srv, conn, pushes)
        return True
    return False


# ---------------------------------------------------------------------------
# payload builders
# ---------------------------------------------------------------------------

def _group_payload(st, s: dict, data: dict) -> dict:
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    rounds_out = []
    rounds_cfg = config().get("rounds") or []
    for r in range(1, 6):
        rec = (s.get("npc_rounds") or {}).get(str(r))
        if not isinstance(rec, dict):
            continue
        results = []
        for m in (rec.get("matches") or []):
            atk, dfn = _int(m.get("atk")), _int(m.get("def"))
            rid = ""
            if atk == MOCK_AID or dfn == MOCK_AID:
                rd = (s.get("rounds") or {}).get(str(r)) or {}
                rid = str(rd.get("report_id") or "")
            results.append({"atk": {"aid": atk, "flag": _int(m.get("atk_flags"))},
                            "def": {"aid": dfn, "flag": _int(m.get("def_flags"))},
                            "report_id": rid})
        rounds_out.append({"index": r, "results": results})
    return {"pid": _int(s.get("pid"), 0), "alliances": group_standings(s, data),
            "rounds": rounds_out, "first_round_time": _int(s.get("cycle_start"), 0) + 169200}


def _brief_info(aid: int, stars: int, season: int) -> dict:
    if _int(aid) == MOCK_AID:
        return {"aid": MOCK_AID, "name": "MockLegion", "abbr": "MOCK", "flag": 0, "flag_bg": 0,
                "kid": WORLD_KID, "grade": int(stars)}
    name, abbr = npc_identity(aid)
    return {"aid": int(aid), "name": name, "abbr": abbr, "flag": 0, "flag_bg": 0, "kid": WORLD_KID,
            "grade": int(stars)}


def _pairs_of(v) -> list:
    out = []
    if isinstance(v, dict):
        for key, x in v.items():
            if isinstance(x, dict) and ("k" in x or "v" in x):
                out.append({"k": _int(x.get("k", key)), "v": _int(x.get("v", 0))})
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                out.append({"k": _int(x[0]), "v": _int(x[1])})
            else:
                out.append({"k": _int(key), "v": _int(x)})
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict) and ("k" in x or "v" in x):
                out.append({"k": _int(x.get("k", 0)), "v": _int(x.get("v", 0))})
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                out.append({"k": _int(x[0]), "v": _int(x[1])})
    return out


def _fmt_formation(formation) -> dict:
    f = formation if isinstance(formation, dict) else {}
    return {"hero_id": _pairs_of(f.get("hero_id")), "soldier": _pairs_of(f.get("soldier"))}


def _player_apply(s: dict) -> dict:
    return {"type": _int(s.get("player_type"), 1), "formation": _fmt_formation(s.get("player_formation"))}


def _apply_list_payload(s: dict, data: dict) -> dict:
    lst = [{"uid": _int(m["uid"]), "type": _int(m["type"]), "power": _int(m["power"])}
           for m in members_list(s, data)]
    out = {"list": lst, "order": list(s.get("order") or [1, 2, 3])}
    if s.get("applied"):
        out["player"] = _player_apply(s)
    return out


def _apply_detail_payload(s: dict, data: dict, uid: int) -> dict | None:
    mem = next((m for m in members_list(s, data) if _int(m["uid"]) == _int(uid)), None)
    if mem is None:
        return None
    heros = []
    soldiers = []
    if _int(uid) == MOCK_UID and s.get("applied"):
        form = s.get("player_formation") or {}
        hero_map = _fmt_formation(form).get("hero_id") or []
        for pair in hero_map:
            pos, hid = _int(pair.get("k")), _int(pair.get("v"))
            if hid <= 0:
                continue
            h = (data.get("heroes") or {}).get(str(hid)) or {}
            heros.append({"pos": pos, "hero": {"id": hid, "lev": _int(h.get("lev"), 30),
                                               "star": _int(h.get("star"), 3)}})
        sol_map = _fmt_formation(form).get("soldier") or []
        for pair in sol_map:
            sid, cnt = _int(pair.get("k")), _int(pair.get("v"))
            if sid > 0 and cnt > 0:
                soldiers.append({"id": sid, "star": 5, "count": cnt})
        if not heros:
            for i, hid in enumerate((50000, 50001, 50002)):
                h = (data.get("heroes") or {}).get(str(hid)) or {}
                heros.append({"pos": i + 1, "hero": {"id": hid, "lev": _int(h.get("lev"), 30),
                                                    "star": _int(h.get("star"), 3)}})
        if not soldiers:
            soldiers = [{"id": 12001, "star": 5, "count": 500}, {"id": 12002, "star": 5, "count": 300},
                        {"id": 12003, "star": 5, "count": 200}]
    else:
        base = 50001 + (_h(_int(s.get("season"), 1), uid, 401) % 8)
        for i in range(3):
            heros.append({"pos": i + 1, "hero": {"id": base + i, "lev": 30 + (i * 5), "star": 18 + (i % 2) * 6}})
        p = _int(mem.get("power"), 100000)
        soldiers = [{"id": 12001, "star": 5, "count": max(1, p // 900)},
                    {"id": 12002, "star": 5, "count": max(1, p // 1400)},
                    {"id": 12003, "star": 5, "count": max(1, p // 2000)}]
    return {"heros": heros, "soldier": soldiers,
            "buff_show": {"pet_skills": [], "city_items": [], "office": 0, "sp_war_office": 0,
                          "capital_war_skills": []}}


def _record(s: dict, rtype: int, uid: int, name: str, frm: int, to: int,
            target_uid: int = 0, target_name: str = "", now: int | None = None) -> None:
    recs = s.setdefault("records", [])
    recs.append({"type": int(rtype), "uid": int(uid), "from": int(frm), "to": int(to),
                 "target_uid": int(target_uid), "time": int(now or _now()),
                 "name": str(name), "target_name": str(target_name)})
    if len(recs) > 60:
        del recs[:-60]


def build_round_report(s: dict, data: dict, rnd: int) -> tuple:
    """Return (report_id, showdown_round_report dict) for a settled round."""
    rd = (s.get("rounds") or {}).get(str(_int(rnd)))
    if not isinstance(rd, dict):
        return "", {}
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    opp_aid = _int(rd.get("opp_aid"))
    opp_name, opp_abbr = npc_identity(opp_aid)
    members = members_list(s, data)
    roster = opp_roster(season, rnd, opp_aid)
    my_abbr = "MOCK"
    my_abbr = str((_alliance(data) or {}).get("abbr") or "MOCK")
    type_list = []
    for p in (rd.get("paths") or []):
        t = _int(p.get("type"))
        pl = ((rd.get("path_lists") or {}).get(str(t)) or {})
        atk_list = pl.get("atk") if isinstance(pl.get("atk"), list) else [
            {"id": _int(m["uid"]), "power": _int(m["power"]),
             "playerinfo": _list_playerinfo(data, s, m, abbr=my_abbr)}
            for m in members if _int(m.get("type")) == t]
        def_list = pl.get("def") if isinstance(pl.get("def"), list) else [
            {"id": _int(m["uid"]), "power": _int(m["power"]),
             "playerinfo": _list_playerinfo(data, s, m, abbr=opp_abbr)}
            for m in roster if _int(m.get("type")) == t]
        res = _int(p.get("result"))
        waves = copy.deepcopy(((rd.get("waves") or {}).get(str(t))) or [])
        if not isinstance(waves, list) or not waves:
            a0 = atk_list[0]["id"] if atk_list else 0
            d0 = def_list[0]["id"] if def_list else 0
            wave_res = 2 if res == 2 else 1
            waves = [{
                "atk": {"id": a0, "total": max(1, len(atk_list)), "count": max(1, len(atk_list)),
                        "last": max(1, len(atk_list)), "num": 1, "power": _int(p.get("my_power"))},
                "def": {"id": d0, "total": max(1, len(def_list)), "count": max(1, len(def_list)),
                        "last": max(1, len(def_list)), "num": 1, "power": _int(p.get("opp_power"))},
                "result": wave_res,
            }]
        type_list.append({"atk_list": atk_list, "def_list": def_list, "waves": waves,
                          "result": res})
    report = {
        "atk": {"aid": MOCK_AID, "name": "MockLegion", "abbr": my_abbr, "flag": 0, "flag_bg": 0,
                "kid": WORLD_KID, "grade": stars},
        "def": {"aid": opp_aid, "name": opp_name, "abbr": opp_abbr, "flag": 0, "flag_bg": 0,
                "kid": WORLD_KID, "grade": npc_alliance_stars(season, opp_aid, stars)},
        "mvp": _int(rd.get("mvp"), 0),
        "round": int(rnd),
        "type_list": type_list,
    }
    return str(rd.get("report_id") or ("sd%d_%d_%d" % (season, rnd, MOCK_AID))), report


def _encode(srv, type_name: str, data) -> bytes:
    try:
        proto = getattr(srv, "c2s", None)
        if proto is None:
            return b""
        return proto.encode(type_name, data) or b""
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[alliance_showdown] encode %s failed: %r" % (type_name, e))
        except Exception:  # noqa: BLE001
            pass
        return b""


def _find_report_round(s: dict, reportid: str):
    for k, rd in (s.get("rounds") or {}).items():
        if isinstance(rd, dict) and str(rd.get("report_id")) == str(reportid):
            return _int(k)
    return 0


# ---------------------------------------------------------------------------
# handlers (override the canned features_war @wh showdown handlers)
# ---------------------------------------------------------------------------

def _sync_flush(srv, conn, now: int) -> None:
    _flush(srv, conn, sync(srv.state, now))


def _cheat_next(st, s: dict, data: dict, now: int) -> list:
    pushes: list = []
    stage, rnd = _int(s.get("stage"), 1), _int(s.get("round"), 0)
    if stage == 1:
        new = (2, 1)
    elif stage == 2:
        new = (3, rnd or 1)
    elif stage == 3:
        new = (4, rnd or 1)
    elif stage == 4:
        r = rnd or 1
        if str(r) not in (s.get("rounds") or {}):
            pushes += _finalize_round(st, s, data, r, now)
        new = (5, 5) if r >= 5 else (2, r + 1)
    else:
        return pushes
    s["_cheat"] = [new[0], new[1]]
    s["stage"], s["round"] = new
    s["stage_end"] = int(now) + 3600
    st.save()
    pushes.append(("notify_alliance_showdown_global_activity", {"activity": activity_payload(s, now)}))
    st.audit("alliance_showdown_cheat_next_stage", category="alliance",
             before={"stage": stage, "round": rnd}, after={"stage": new[0], "round": new[1]})
    return pushes


@features.handler("req_alliance_showdown_activity_info")
def h_activity_info(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    data = st.data
    members = members_list(s, data)
    out = {"code": 0, "activity": activity_payload(s, now), "count": len(members),
           "group": {"pid": _int(s.get("pid")), "aids": list(s.get("group_aids") or []),
                     "rank": my_rank(s, data)},
           "grade": _int(s.get("stars"), 0), "apply_grade": _int(s.get("apply_grade"), 0)}
    if s.get("applied"):
        out["player"] = _player_apply(s)
    if 2 <= _int(s.get("stage"), 1) <= 5:
        rnd = _target_round(s)
        opp = opponent_for_round(_int(s.get("season"), 1), rnd)
        out["target"] = _brief_info(opp, npc_alliance_stars(_int(s.get("season"), 1), opp, _int(s.get("stars"), 0)),
                                    _int(s.get("season"), 1))
    return ok(**out)


@features.handler("req_alliance_showdown_alliance_info")
def h_alliance_info(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    season = _int(s.get("season"), 1)
    members = members_list(s, st.data)
    out = {"code": 0}
    if members:
        out["alliance"] = {"list": way_cells(s, st.data, members), "order": list(s.get("order") or [1, 2, 3])}
    if 2 <= _int(s.get("stage"), 1) <= 5:
        rnd = _target_round(s)
        opp = opponent_for_round(season, rnd)
        out["target"] = {"list": opp_cells(season, rnd, opp), "order": [1, 2, 3]}
    return ok(**out)


@features.handler("req_alliance_showdown_apply")
def h_apply(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    if _int(s.get("stage"), 1) != 1:
        return ok(code=E_NOT_IN_APPLY)
    if furnace_lv(st.data) < _int(_cfg().get("player_level"), 10):
        return ok(code=E_STOVE)
    ptype = _int(req.get("type"), 1)
    if ptype not in (1, 2, 3):
        return ok(code=3503)
    form = _fmt_formation(req.get("formation"))
    with st.lock:
        s["applied"] = True
        s["player_type"] = ptype
        s["player_formation"] = form
        s.setdefault("member_types", {})[str(MOCK_UID)] = ptype
        st.save()
        st.audit("alliance_showdown_apply", category="alliance",
                 before={"applied": False, "stars": _int(s.get("stars"), 0)},
                 after={"applied": True, "type": ptype},
                 detail={"season": _int(s.get("season"), 1), "heroes": len(form["hero_id"]),
                         "soldiers": len(form["soldier"])})
    return ok(code=0, list=way_cells(s, st.data))


@features.handler("req_alliance_showdown_change_type")
def h_change_type(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    ptype = _int(req.get("type"), 0)
    if ptype not in (1, 2, 3):
        return ok(code=3503)
    if not s.get("applied"):
        return ok(code=E_NO_APPLY)
    if _int(s.get("stage"), 1) == 4:
        return ok(code=E_TIME_OUT)
    with st.lock:
        before = _int(s.get("player_type"), 1)
        s["player_type"] = ptype
        s.setdefault("member_types", {})[str(MOCK_UID)] = ptype
        st.save()
        st.audit("alliance_showdown_change_type", category="alliance",
                 before={"type": before}, after={"type": ptype},
                 detail={"season": _int(s.get("season"), 1), "stage": _int(s.get("stage"), 1)})
    return ok(code=0, list=way_cells(s, st.data))


@features.handler("req_alliance_showdown_apply_list")
def h_apply_list(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    return ok(code=0, **_apply_list_payload(s, st.data))


@features.handler("req_alliance_showdown_apply_detail")
def h_apply_detail(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    uid = _int(req.get("uid"), MOCK_UID)
    det = _apply_detail_payload(s, st.data, uid)
    if det is None:
        return ok(code=E_NO_APPLY)
    return ok(code=0, **det)


@features.handler("req_alliance_showdown_reorganize")
def h_reorganize(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    order = [_int(x) for x in (req.get("order") or [])]
    if sorted(order) != [1, 2, 3]:
        return ok(code=3503)
    if _int(s.get("stage"), 1) not in (1, 2, 3):
        return ok(code=E_NOT_REORG)
    with st.lock:
        before = list(s.get("order") or [1, 2, 3])
        s["order"] = order
        st.save()
        st.audit("alliance_showdown_reorganize_legacy", category="alliance",
                 before={"order": before}, after={"order": order})
    return ok(code=0)


def _deploy_payload(s: dict, data: dict) -> dict:
    out = _apply_list_payload(s, data)
    out["alliance"] = {"list": way_cells(s, data), "order": list(s.get("order") or [1, 2, 3])}
    return out


@features.handler("req_alliance_showdown_reorganize_way")
def h_reorganize_way(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    if _int(s.get("stage"), 1) != 3:
        return ok(code=E_NOT_REORG)
    frm, to = _int(req.get("from")), _int(req.get("to"))
    if frm not in (1, 2, 3) or to not in (1, 2, 3) or frm == to:
        return ok(code=3503)
    cur = list(s.get("order") or [1, 2, 3])
    order = [_int(x) for x in (req.get("order") or [])]
    if order != cur:
        return ok(code=E_WAY_CHANGED, alliance={"list": way_cells(s, st.data), "order": cur})
    with st.lock:
        i, j = cur.index(frm), cur.index(to)
        cur[i], cur[j] = cur[j], cur[i]
        s["order"] = cur
        _record(s, 1, MOCK_UID, player_name(st.data), frm, to, 0, "", now)
        st.save()
        st.audit("alliance_showdown_reorganize_way", category="alliance",
                 before={"order": order}, after={"order": cur},
                 detail={"from": frm, "to": to, "season": _int(s.get("season"), 1)})
    return ok(code=0, alliance={"list": way_cells(s, st.data), "order": cur})


def _change_way(srv, conn, req, batch: bool):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    data = st.data
    if _int(s.get("stage"), 1) != 3:
        return ok(code=E_NOT_REORG)
    frm, to = _int(req.get("from")), _int(req.get("to"))
    if frm not in (1, 2, 3) or to not in (1, 2, 3) or frm == to:
        return ok(code=3503)
    cur = list(s.get("order") or [1, 2, 3])
    order = [_int(x) for x in (req.get("order") or [])]
    if order != cur:
        return ok(code=E_WAY_CHANGED, **_deploy_payload(s, data))
    if batch:
        uids = [_int(u) for u in (req.get("uids") or []) if _int(u) > 0]
    else:
        uids = [_int(req.get("uid"))] if _int(req.get("uid")) > 0 else []
    members = {_int(m["uid"]): m for m in members_list(s, data)}
    valid = [u for u in uids if u in members]
    if not valid:
        return ok(code=E_NO_APPLY, **_deploy_payload(s, data))
    wrong = [u for u in valid if _int(members[u].get("type")) != frm]
    if wrong and not batch and len(wrong) == len(valid):
        return ok(code=E_PLAYER_CHANGED, **_deploy_payload(s, data))
    with st.lock:
        moved = []
        for u in valid:
            if _int(members[u].get("type")) != frm:
                continue
            s.setdefault("member_types", {})[str(u)] = to
            moved.append(u)
            _record(s, 2, MOCK_UID, player_name(data), frm, to, u, str(members[u].get("name") or ""), now)
        st.save()
        st.audit("alliance_showdown_change_player_way", category="alliance",
                 before={"from": frm, "to": to, "uids": valid},
                 after={"moved": moved, "path_from": path_totals(s, data)[frm],
                        "path_to": path_totals(s, data)[to]},
                 detail={"batch": bool(batch), "season": _int(s.get("season"), 1)})
    return ok(code=0, **_deploy_payload(s, data))


@features.handler("req_alliance_showdown_change_player_way")
def h_change_player_way(srv, conn, req):
    return _change_way(srv, conn, req, batch=False)


@features.handler("req_alliance_showdown_batch_change_player_way")
def h_batch_change_player_way(srv, conn, req):
    return _change_way(srv, conn, req, batch=True)


@features.handler("req_alliance_showdown_group_info")
def h_group_info(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    season = _int(req.get("season"), 0)
    if season and season != _int(s.get("season"), 1):
        lg = s.get("last_group")
        if isinstance(lg, dict) and _int(lg.get("season")) == season:
            return ok(code=0, group=lg.get("group") or {})
        if season < _int(s.get("season"), 1):
            return ok(code=E_SEASON_CLOSED)
        return ok(code=E_NOT_IN_GROUP)
    return ok(code=0, group=_group_payload(st, s, st.data))


@features.handler("req_alliance_showdown_can_invite_uids")
def h_can_invite(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    invited = set(_int(x) for x in (s.get("invited") or []))
    members = {_int(m["uid"]) for m in members_list(s, st.data)}
    uids = [u for u in (200218001 + i for i in range(NPC_MEMBERS)) if u not in members and u not in invited]
    return ok(code=0, uids=uids)


@features.handler("req_alliance_showdown_invite_apply")
def h_invite_apply(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    uids = [_int(u) for u in (req.get("uids") or []) if _int(u) > 0]
    with st.lock:
        inv = s.setdefault("invited", [])
        for u in uids:
            if u not in inv:
                inv.append(u)
        if len(inv) > 200:
            del inv[:-200]
        st.save()
        st.audit("alliance_showdown_invite_apply", category="alliance",
                 before={"invited": len(inv) - len(uids)}, after={"invited": len(inv)},
                 detail={"uids": uids})
    return ok(code=0)


@features.handler("req_alliance_showdown_battle_report")
def h_battle_report(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    rid = str(req.get("reportid") or "")
    rnd = _find_report_round(s, rid)
    if not rnd:
        return ok(code=E_ROUND_NOT_FINISH, reportid=rid)
    rep_id, rep = build_round_report(s, st.data, rnd)
    return ok(code=0, report=_encode(srv, "showdown_round_report", rep), reportid=rep_id)


@features.handler("req_alliance_showdown_battle_round_report")
def h_round_report(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    rnd = _int(req.get("round"))
    if rnd < 1 or rnd > 5 or str(rnd) not in (s.get("rounds") or {}):
        return ok(code=E_ROUND_NOT_FINISH, reportid="")
    rep_id, rep = build_round_report(s, st.data, rnd)
    return ok(code=0, report=_encode(srv, "showdown_round_report", rep), reportid=rep_id)


@features.handler("req_alliance_showdown_battle_wave_report")
def h_wave_report(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    rid = str(req.get("reportid") or "")
    rnd = _find_report_round(s, rid)
    if not rnd:
        return ok(code=E_ROUND_NOT_FINISH)
    typ = _int(req.get("type"), 1)
    wave = _int(req.get("wave"), 0)
    rd = (s.get("rounds") or {}).get(str(rnd)) or {}
    reps = ((rd.get("wave_reports") or {}).get(str(typ)) or [])
    payload = None
    if 1 <= wave <= len(reps) and isinstance(reps[wave - 1], dict):
        payload = reps[wave - 1]
    if isinstance(payload, dict) and payload.get("overview") and payload.get("result_data"):
        raw = _encode(srv, "battle_report", payload)
        if raw:
            return ok(code=0, report=raw)
    # legacy rounds without stored wave reports keep the historical empty body
    return ok(code=0, report=b"")


@features.handler("req_alliance_showdown_test_battle")
def h_test_battle(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    data = st.data
    season = _int(s.get("season"), 1)
    rnd = _target_round(s)
    opp = opponent_for_round(season, rnd)
    members = members_list(s, data)
    my_tot = path_totals(s, data, members)
    opp_p = opp_path_powers(season, rnd, opp)
    roster = opp_roster(season, rnd, opp)
    my_abbr = str((_alliance(data) or {}).get("abbr") or "MOCK")
    opp_name0, opp_abbr0 = npc_identity(opp)
    type_list = []
    for t in (1, 2, 3):
        atk_mems = [m for m in members if _int(m.get("type")) == t]
        def_mems = [m for m in roster if _int(m.get("type")) == t]
        atk_list = [{"id": _int(m["uid"]), "power": _int(m["power"]),
                     "playerinfo": _list_playerinfo(data, s, m, abbr=my_abbr)}
                    for m in atk_mems]
        def_list = [{"id": _int(m["uid"]), "power": _int(m["power"]),
                     "playerinfo": _list_playerinfo(data, s, m, abbr=opp_abbr0)}
                    for m in def_mems]
        mp, op = _int(my_tot[t]["power"]), _int(opp_p[t])
        try:
            pres = _resolve_showdown_path(
                data, s, season=season, rnd=rnd, typ=t,
                atk_members=atk_mems, def_members=def_mems,
                atk_abbr=my_abbr, def_abbr=opp_abbr0)
            res = _int(pres.get("result"), 3)
            if res not in (1, 2, 3):
                res = 3
            waves = pres.get("waves") or []
        except Exception as e:  # noqa: BLE001
            print("[alliance_showdown] test battle path %d failed: %r" % (t, e), flush=True)
            res = 1 if mp > op else (2 if mp < op else 3)
            waves = []
        if not waves:
            wave_res = 2 if res == 2 else 1
            waves = [{
                "atk": {"id": atk_list[0]["id"] if atk_list else 0, "total": max(1, len(atk_list)),
                        "count": max(1, len(atk_list)), "last": max(1, len(atk_list)), "num": 1, "power": mp},
                "def": {"id": def_list[0]["id"] if def_list else 0, "total": max(1, len(def_list)),
                        "count": max(1, len(def_list)), "last": max(1, len(def_list)), "num": 1, "power": op},
                "result": wave_res,
            }]
        type_list.append({"atk_list": atk_list, "def_list": def_list, "waves": waves, "result": res})
    names = npc_identity(opp)
    report = {
        "atk": {"aid": MOCK_AID, "name": "MockLegion", "abbr": "MOCK", "flag": 0, "flag_bg": 0,
                "kid": WORLD_KID, "grade": _int(s.get("stars"), 0)},
        "def": {"aid": opp, "name": names[0], "abbr": names[1], "flag": 0, "flag_bg": 0,
                "kid": WORLD_KID, "grade": npc_alliance_stars(season, opp, _int(s.get("stars"), 0))},
        "mvp": 0, "round": rnd, "type_list": type_list,
    }
    return ok(code=0, report=report)


@features.handler("req_alliance_showdown_kingdom_join_alliances")
def h_kingdom_join(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    rows = [{"aid": MOCK_AID, "name": "MockLegion", "abbr": "MOCK", "flag": [0], "flag_bg": [0],
             "lv": 10, "exp": 0, "public": True, "count": len(members_list(s, st.data)),
             "notice": "", "manifesto": "", "condition": {"level": 1, "power": 0}, "language": 1,
             "leader": MOCK_UID, "rank_names": [], "leader_name": player_name(st.data),
             "power": sum(_int(m["power"]) for m in members_list(s, st.data)), "power_rank": 1,
             "notice_uid": 0, "apply_num": 0, "member_max": 100}]
    for aid in (s.get("group_aids") or [])[1:]:
        name, abbr = npc_identity(_int(aid))
        rows.append({"aid": _int(aid), "name": name, "abbr": abbr, "flag": [0], "flag_bg": [0],
                     "lv": 10, "exp": 0, "public": True, "count": 20, "notice": "", "manifesto": "",
                     "condition": {"level": 1, "power": 0}, "language": 1, "leader": 0,
                     "rank_names": [], "leader_name": "Chief", "power": npc_alliance_power(season, _int(aid), stars),
                     "power_rank": 2, "notice_uid": 0, "apply_num": 0, "member_max": 100})
    return ok(code=0, alliances=rows)


def _rank_rows(s: dict) -> tuple:
    season = _int(s.get("season"), 1)
    stars = _int(s.get("stars"), 0)
    cs = _int(s.get("cycle_start"), 0)
    rows = []
    for i in range(1, 26):
        aid = 9500000 + i
        h = _h(season, i, 201)
        st_i = max(0, min(100, stars + (h % 31) - 14))
        ts = cs + 169200 + (h % (5 * 86400))
        rows.append({"key": aid, "value": [st_i, ts], "_h": h})
    my_ts = cs + 169200
    rows.append({"key": MOCK_AID, "value": [stars, my_ts], "_h": 0})
    rows.sort(key=lambda r: (-int(r["value"][0]), int(r["value"][1]), int(r["key"])))
    my_rank_no = 1
    for i, r in enumerate(rows, start=1):
        if r["key"] == MOCK_AID:
            my_rank_no = i
            break
    data_rows = [{"key": r["key"], "value": list(r["value"])} for r in rows]
    my_data = {"key": MOCK_AID, "value": [stars, my_ts]}
    return data_rows, my_rank_no, my_data


@features.handler("req_alliance_showdown_rank_list", "req_alliance_showdown_warzone_rank_list")
def h_rank_list(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    rows, rank, my = _rank_rows(srv.state.data["alliance_showdown"])
    return ok(code=0, list=rows, rank=rank, data=my)


@features.handler("req_alliance_showdown_rank_info", "req_alliance_showdown_warzone_rank_info")
def h_rank_info(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    _rows, rank, my = _rank_rows(srv.state.data["alliance_showdown"])
    return ok(code=0, rank=rank, value=list(my["value"]))


@features.handler("req_alliance_showdown_operate_records")
def h_operate_records(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    s = srv.state.data["alliance_showdown"]
    return ok(code=0, records=list(s.get("records") or []))


@features.handler("req_cheat_alliance_showdown_next_stage")
def h_cheat_next(srv, conn, req):
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    pushes = _cheat_next(st, st.data["alliance_showdown"], st.data, now)
    _flush(srv, conn, pushes)
    return ok(code=0)


@features.handler("req_cheat_alliance_showdown_set_grade")
def h_cheat_set_grade(srv, conn, req):
    req = req or {}
    now = _now()
    _sync_flush(srv, conn, now)
    st = srv.state
    s = st.data["alliance_showdown"]
    g = max(0, min(_int(s.get("max_stars"), 100), _int(req.get("grade"), 0)))
    with st.lock:
        before = _int(s.get("stars"), 0)
        s["stars"] = g
        st.save()
        st.audit("alliance_showdown_cheat_set_grade", category="alliance",
                 before={"grade": before}, after={"grade": g})
    _flush(srv, conn, [("notify_alliance_showdown_grade", {"grade": g, "max_grade": _int(s.get("max_stars"), 100)})])
    return ok(code=0)


def furnace_lv(data: dict) -> int:
    b = ((data.get("buildings") or {}).get("301") or {})
    return _int(b.get("lv"), 30)
