"""Supremacy War (req_supremacy_war_*): real config-driven persistent state.

Config: tools/supremacy_config.json (gen_supremacy_config.py; client v1.35.46
supremacy_war_config/group/server_reward/pre_stage/pre_conf/office/skill).

Schedule (estimated anchoring): weekly season anchored Wednesday
2026-01-07 00:00 local: prep 24h (phase 1, move_city allowed), battle 5 days
(phase 2: enter / march / alliance skills), closed 1 day (phase 3).

State data["supremacy_war"]:
  season, cycle_start, phase, phase_end, in_war, crystal, points, marches {},
  next_march, skills {}, skill_cd {}, skill_records [], offices {"1": uid},
  manifesto, manifesto_ts, rank_claimed_season, rank_reward, history [].

Real rules:
  * enter: battle phase only (else 3503); exit: leaves war
  * march: battle + in_war; endpoint 1..1023 (natural-start: 0..1023 so every
    client fixed_obj coordinate incl. 0 is reachable); world_march stored
    (travel = max(1, min(60, manhattan // 20)) s); natural-start marches keep
    the decoded formation_build snapshot (hero_id/soldier); recall deletes +
    notify_world_march_del
  * move_city: prep phase only (audit supremacy_war_move_city)
  * use_alliance_skill {skill_id}: skill in config; per-alliance cooldown
    cooling_time; cost use_cost [510, N] paid from resource 510 -> 51 if short;
    audit supremacy_war_use_skill; record list
  * server_get_ranklist: 21 kingdoms (own at rank 1 + hash(season) % 7)
  * server_get_rank_reward {id, rank}: rank == own rank; reward row =
    smallest server_reward rank_range >= rank; once per season;
    experts._grant_pairs (ledger + pushes) + audit supremacy_war_rank_reward
  * offices: appoint {uid, office 1..5} / dismiss; manifesto <= 512 chars
  * everything else (task_reward, gifts, guess, feast, prepare boxes, shop
    free gift, president reward, occupy/embassy actions...): 3503 instead of
    the old free-reward mocks; state reads return real state / empty lists.
  * natural-start spire contests (battle round completion): rival alliance
    contest rolls are resolved with the original battle engine (battletype
    801 Supremacy_War_Guard) between a projected rival member army and the
    player's real garrison formation stored on the occupying march (heroes +
    owned idle troops); engine result decides hold/contest, real casualties
    feed wounded/revive, full battle_report + battle wire stored under
    supremacy_war.battle_reports, audit supremacy_war_spire_battle; natural
    control_list exposes those battles as map_cell rows.  Legacy fixtures
    (no natural_start) keep the original hash contest accounting.
  * natural-start capital/palace contest (battletype 802
    Supremacy_War_Palace): the Capital opens after build_open_time (1h; spires
    only during open 30-min windows); while occupied every completed round a
    deterministic rival alliance challenges (guaranteed, suppressed by skill 4
    shackle) using the same real-garrison vs projected-member engine battle;
    engine result decides held/contested and scales capital points, hold
    seconds and wounds; capital battles persist in battle_reports
    (kind=capital, key capital_...), sim.capital_contest_log, round_log
    capital_contest/capital_points/capital_hold_sec and audit
    supremacy_war_capital_battle.  Legacy fixtures keep the old fixed 1500
    capital points / 1800 hold seconds per round.
  * natural-start Supremacy casualty skills (Bölüm 84): active skill 1
    (Dragonblood Ward, config 101, show_position_decrease=2, buff [1,5000])
    heals 50% of the player's severely injured on Capital/Spire victories via
    supremacy_report_skill_changes -> battle_side.skill_change_infos (signed
    type 2, skill_id 101) and reduces report wound_count before the
    wounded/revive feed; skills 2/4 report conversions (config 201/401) are
    exposed by battle_stats.supremacy_report_skill_changes for Chief's City
    battles (detail-level skill_change_infos) when that battle flow is used.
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
MOCK_UID = 200217707
MOCK_AID = 10001
CYCLE_SEC = 7 * 86400
PREP_END = 86400
BATTLE_END = 6 * 86400
ANCHOR = None
E_COND = 3503
E_ITEM = 51
E_ALREADY = 9027
CAPTURE_POINTS = 1000      # estimated first-capture score per fixed object
STRIKE_PER_CAPTURE = 100   # estimated power-strike score per capture
MAX_ROSTER = 60            # config alliance_player_num fallback
SPIRE_ROUNDS = 5           # web: capital opens for 5 spire rounds
SPIRE_OPEN_SEC = 1800      # 30 min open
SPIRE_PROTECTED_SEC = 1800 # 30 min protected
SPIRE_ROUND_SEC = SPIRE_OPEN_SEC + SPIRE_PROTECTED_SEC
SPIRE_POINTS = 500         # estimated points per held spire per completed round
CAPITAL_POINTS = 1500      # estimated points for holding the capital per completed round
CAPITAL_HOLD_SEC = 1800
SPIRE_IDXS = (2, 3, 4, 5)
CAPITAL_IDX = 1
RIVAL_CONTEST_BP = 3000    # 30% contest chance per held spire per round (estimated)
PREP_BOX_POINTS = 50       # estimated: 50,000 alliance prep points = 1,000 chests -> 50/chest
# Champions' Eve alliance healing buff tiers (points threshold, healing speed bp, healing cost -bp)
PREP_BUFF_TIERS = ((50000, 10000, 0), (100000, 10000, 1000), (150000, 15000, 1000),
                   (200000, 15000, 2000), (250000, 20000, 3000))
CONTEST_WOUNDED = 60       # wounded per contested spire per round (estimated)
RIVAL_AIDS = tuple(9101 + i for i in range(7))


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "supremacy_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[supremacy] config load failed: %r" % (e,), flush=True)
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
        return default


def _h(*vals) -> int:
    x = 0x811C9DC5
    for v in vals:
        if isinstance(v, str):
            for b in v.encode("utf-8"):
                x ^= b
                x = (x * 0x01000193) & 0xFFFFFFFF
            continue
        v = int(v) & 0xFFFFFFFF
        for shift in (0, 8, 16, 24):
            x ^= (v >> shift) & 0xFF
            x = (x * 0x01000193) & 0xFFFFFFFF
    return x


def _natural_anchor(data) -> int | None:
    """Natural-start servers anchor event cycles at local midnight of server open."""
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
        ANCHOR = int(time.mktime((2026, 1, 7, 0, 0, 0, 0, 0, -1)))
    return ANCHOR


def cycle_start_for(now: int, data=None) -> int:
    a = anchor_ts(data)
    return a + ((int(now) - a) // CYCLE_SEC) * CYCLE_SEC


def phase_for(off: int) -> tuple:
    off = max(0, int(off))
    if off < PREP_END:
        return 1, PREP_END
    if off < BATTLE_END:
        return 2, BATTLE_END
    return 3, CYCLE_SEC


def group_for_day(wd: int) -> int:
    for g in (config().get("groups") or []):
        wd_r = g.get("warzone_day") or [0, 0]
        if _int(wd_r[0]) <= int(wd) <= _int(wd_r[1]):
            return _int(g.get("group_id"), 1)
    return 1


def _state(st) -> dict:
    sw = st.data.get("supremacy_war")
    if not isinstance(sw, dict):
        sw = {}
        st.data["supremacy_war"] = sw
    return sw


def _start_season(sw: dict, data: dict, cs: int, now: int) -> None:
    hist = list(sw.get("history") or [])[-20:]
    prev_season = _int(sw.get("season"), 0)
    prev_offices = sw.get("offices") or {}
    if prev_season > 0 and prev_offices:
        pres = _int(prev_offices.get("1"), 0) or MOCK_UID
        hist = ([{"season": prev_season,
                  "value": {"abbr": "MOCK", "nickName": "Chief", "ts": int(sw.get("cycle_start") or cs) + CYCLE_SEC,
                            "image": 1001, "uid": pres, "kid": live_state.WORLD_KID}}] + hist)[:20]
    season = (int(cs) - anchor_ts(data)) // CYCLE_SEC + 1
    created = _int(data.get("created"), int(now)) or int(now)
    wd = max(1, (int(now) - created) // 86400 + 1)
    phase, end_off = phase_for(int(now) - int(cs))
    sw.clear()
    sw.update({"season": season, "cycle_start": int(cs), "phase": phase, "phase_end": int(cs) + end_off,
               "group": group_for_day(wd), "warzone_day": wd, "in_war": False, "crystal": 0, "points": 0,
               "alliance_points": 0, "dominance": 0, "power_strike": {str(MOCK_UID): 0},
               "task_progress": {}, "task_claimed": [], "points_claimed": [],
               "marches": {}, "next_march": 5800001, "rallies": {},
               "skills": {}, "skill_cd": {}, "skill_records": [],
               "offices": {}, "manifesto": "", "manifesto_ts": 0, "rank_claimed_season": None,
               "rank_reward": None, "history": hist, "_cheat": None, "last_tick": int(now),
               "occupied": {}, "crystal_ts": int(now), "accrue_ts": int(now),
               "prepare_claimed_season": None, "president_claimed_season": None,
               "alliance_sup": _default_alliance_sup(),
               "cheat_calls": 0, "cheat_flags": {}, "prepare_score": 0, "mass_started": False,
               "feast_result": 0, "guess_result": 0, "table_added": 0, "watch_count": 0,
               "gov_test": False, "gov_global_test": False,
               "battle_t0": 0, "buffs": [], "wounded": 0,
               "sim": {"rounds_done": 0, "round_log": [], "capital_hold_sec": 0,
                       "spire_points": 0, "capital_points": 0},
               "last_settlement": None,
               "prep_buff": {"points": 0, "level": 0, "healing_speed_bp": 0,
                             "healing_cost_reduction_bp": 0, "next_threshold": 50000},
               "guess": _default_guess_state(), "feast": _default_feast_state(),
               "gifts": {"records": [], "next_id": 1, "sent": {}}, "shop_free_ts": 0,
               "embassies": [], "next_embassy": 1, "embassies_seeded": False,
               "wall": {"wound": 10000, "max_wound": 10000, "burn_start": 0, "burn_end": 0,
                        "burn_speed": 533, "fix_cd": 0, "last_burn_ts": 0},
               "watch": False, "watch_ts": 0, "expressions": {}})


def _default_alliance_sup() -> dict:
    return {"signup": None, "roster": {}, "ask": {}, "forbid": {}, "records": [],
            "next_record": 1, "request_mail": None}


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        sw = _state(st)
        cs = cycle_start_for(now, st.data)
        if not sw.get("season") or (sw.get("cycle_start") != cs and not sw.get("_cheat")):
            if not sw.get("season"):
                _start_season(sw, st.data, cs, now)
            elif int(cs) > _int(sw.get("cycle_start"), 0):
                settlement = _settle_season(st, sw, now)
                _start_season(sw, st.data, cs, now)
                sw["last_settlement"] = settlement
            st.save()
        _need = {"occupied": {}, "crystal_ts": now, "accrue_ts": now, "task_claimed": [],
                 "prepare_claimed_season": None, "president_claimed_season": None,
                 "alliance_points": 0, "dominance": 0, "power_strike": {str(MOCK_UID): 0},
                 "task_progress": {}, "points_claimed": [], "rallies": {},
                 "cheat_calls": 0, "cheat_flags": {}, "prepare_score": 0, "mass_started": False,
                 "feast_result": 0, "guess_result": 0, "table_added": 0, "watch_count": 0,
                 "gov_test": False, "gov_global_test": False,
                 "battle_t0": 0, "buffs": [], "wounded": 0, "last_settlement": None,
                 "prep_buff": {"points": 0, "level": 0, "healing_speed_bp": 0,
                               "healing_cost_reduction_bp": 0, "next_threshold": 50000},
                 "guess": _default_guess_state(), "feast": _default_feast_state(),
                 "gifts": {"records": [], "next_id": 1, "sent": {}}, "shop_free_ts": 0,
                 "embassies": [], "next_embassy": 1, "embassies_seeded": False,
                 "wall": {"wound": 10000, "max_wound": 10000, "burn_start": 0, "burn_end": 0,
                          "burn_speed": 533, "fix_cd": 0, "last_burn_ts": 0},
                 "watch": False, "watch_ts": 0, "expressions": {},
                 "sim": {"rounds_done": 0, "round_log": [], "capital_hold_sec": 0,
                         "spire_points": 0, "capital_points": 0}}
        changed = False
        for _k, _dv in _need.items():
            if _k not in sw:
                sw[_k] = _dv
                changed = True
        if not isinstance(sw.get("power_strike"), dict):
            sw["power_strike"] = {str(MOCK_UID): 0}
            changed = True
        sw["power_strike"].setdefault(str(MOCK_UID), 0)
        if not isinstance(sw.get("alliance_sup"), dict):
            sw["alliance_sup"] = _default_alliance_sup()
            changed = True
        else:
            for _k, _dv in _default_alliance_sup().items():
                if _k not in sw["alliance_sup"]:
                    sw["alliance_sup"][_k] = _dv
                    changed = True
        if changed:
            st.save()
        return True


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def _season_rank(sw: dict) -> int:
    return 1 + (_h(_int(sw.get("season"), 1), 7) % 7)


def _ranklist(sw: dict) -> list:
    my_rank = _season_rank(sw)
    out = []
    other_kid = 2001
    for r in range(1, 22):
        if r == my_rank:
            out.append({"kid": live_state.WORLD_KID, "uid": MOCK_UID})
        else:
            out.append({"kid": other_kid, "uid": 0})
            other_kid += 1
    return out


def _rank_reward_row(rank: int) -> dict | None:
    rows = sorted((config().get("server_reward") or []), key=lambda r: _int(r.get("rank_range")))
    for r in rows:
        if _int(rank) <= _int(r.get("rank_range")):
            return r
    return None


def _accrue(st, sw: dict, now: int) -> int:
    """Estimated point/crystal accrual during battle while in_war."""
    _wall_tick(st, sw, now)
    _process_marches(st, sw, now)
    _sync_buffs(sw, now)
    _battle_sim(st, sw, now)
    if not sw.get("in_war") or _int(sw.get("phase"), 1) != 2:
        return 0
    refresh = max(60, _int((config().get("config") or {}).get("crystal_refresh_time"), 900))
    gbp = _skill_bp(sw, 8, now)
    if gbp > 0:
        refresh = max(1, refresh * 10000 // (10000 + gbp))
    last_c = _int(sw.get("crystal_ts"), now)
    gain = max(0, (int(now) - last_c) // refresh)
    if gain > 0:
        sw["crystal"] = min(10, _int(sw.get("crystal")) + gain)
        sw["crystal_ts"] = last_c + gain * refresh
    last = _int(sw.get("accrue_ts"), now)
    mins = max(0, (int(now) - last) // 60)
    if mins <= 0:
        return 0
    occ = len(sw.get("occupied") or {})
    pts = (_int(sw.get("crystal")) + 100 * occ) * mins
    dbp = _skill_bp(sw, 2, now)
    if dbp > 0 and pts > 0:
        pts = pts * (10000 + dbp) // 10000
    sw["points"] = _int(sw.get("points")) + pts
    sw["alliance_points"] = _int(sw.get("alliance_points"), 0) + pts
    sw["accrue_ts"] = last + mins * 60
    return pts


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    with st.lock:
        sw = _state(st)
        if not sw.get("season"):
            return False
        before = (_int(sw.get("points")), _int(sw.get("crystal")))
        _accrue(st, sw, now)
        pushes = []
        changed = _guess_advance(st, sw, now, pushes)
        changed = _feast_advance(st, sw, now, pushes) or changed
        if (_int(sw.get("points")), _int(sw.get("crystal"))) != before or changed:
            sw["last_clock"] = now
            st.save()
        else:
            return False
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass
    return bool(pushes) or (_int(sw.get("points")), _int(sw.get("crystal"))) != before


def _fixed_obj_at(x: int, y: int) -> dict | None:
    for o in (config().get("fixed_obj") or []):
        if _int(o.get("x")) == int(x) and _int(o.get("y")) == int(y):
            return o
    return None


def _reward_grant(st, pairs, reason: str):
    if pairs and not isinstance(pairs[0], (list, tuple)):
        pairs = [(pairs[i], pairs[i + 1]) for i in range(0, len(pairs) - 1, 2)]
    pp = [(int(a), int(b)) for a, b in pairs if int(a) > 0 and int(b) > 0]
    return experts._grant_pairs(st, pp, reason) if pp else ([], [], [])


def _grant_pushes(res_add, bag_add) -> list:
    out = []
    if res_add:
        out.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        out.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out


# --- battle clock, spire/capital rounds, skill buffs, season settlement ------

def _battle_t0(sw: dict, now: int) -> int:
    if sw.get("_cheat"):
        return _int(sw.get("battle_t0"), 0) or (int(now) - 3600)
    cs = _int(sw.get("cycle_start"), cycle_start_for(now))
    return cs + PREP_END


def _battle_clock(sw: dict, now: int) -> dict:
    """Battle timeline: open_offset = max(battle_prepare_time, build_open_time)
    after battle start; 5 spire rounds of 30min open + 30min protected; the
    Capital is open during the same 5h window."""
    t0 = _battle_t0(sw, now)
    t = int(now) - int(t0)
    cfg = config().get("config") or {}
    prep = _int(cfg.get("battle_prepare_time"), 300) or 300
    open_off = max(prep, _int(cfg.get("build_open_time"), 3600) or 3600)
    win = SPIRE_ROUNDS * SPIRE_ROUND_SEC
    out = {"t0": t0, "t": t, "prep": prep, "open_offset": open_off,
           "open_ts": t0 + open_off, "window_end": t0 + open_off + win,
           "round": 0, "phase": "before", "capital_open": False,
           "round_start": 0, "round_end": 0, "done_rounds": 0}
    if t < 0:
        return out
    if t < open_off:
        out["phase"] = "prep"
        return out
    if t >= open_off + win:
        out["phase"] = "closed"
        out["round"] = SPIRE_ROUNDS
        out["done_rounds"] = SPIRE_ROUNDS
        return out
    inwin = t - open_off
    rnd = inwin // SPIRE_ROUND_SEC + 1
    off_in = inwin % SPIRE_ROUND_SEC
    out["round"] = rnd
    out["round_start"] = t0 + open_off + (rnd - 1) * SPIRE_ROUND_SEC
    out["round_end"] = out["round_start"] + SPIRE_ROUND_SEC
    out["phase"] = "open" if off_in < SPIRE_OPEN_SEC else "protected"
    out["capital_open"] = True
    out["done_rounds"] = rnd - 1
    return out


def _sync_buffs(sw: dict, now: int) -> list[dict]:
    buffs = sw.get("buffs")
    if not isinstance(buffs, list):
        buffs = []
    alive = [b for b in buffs if isinstance(b, dict) and _int(b.get("end", 0)) > int(now)]
    sw["buffs"] = alive
    return alive


def _skill_bp(sw: dict, sid: int, now: int) -> int:
    """Active buff value (basis points) for a skill, 0 when not active."""
    for b in _sync_buffs(sw, now):
        if _int(b.get("skill_id")) == int(sid):
            vals = b.get("buff_id") or []
            return _int(vals[1]) if len(vals) >= 2 else 0
    return 0


def _prep_buff_tiers() -> list:
    """Client supremacy_war_pre_buff tiers (alliance_lv_need -> alliance_buff
    10438 heal speed bp / 10439 heal cost reduction bp); constants fallback."""
    out = []
    for r in (config().get("pre_buff") or []):
        need = _int(r.get("need"), 0)
        if need <= 0:
            continue
        out.append((need, _int(r.get("healing_speed_bp"), 0),
                    _int(r.get("healing_cost_reduction_bp"), 0)))
    return out or list(PREP_BUFF_TIERS)


def _prep_buff(sw: dict) -> dict:
    """Champions' Eve alliance healing buff from prepare_score (alliance prep
    points) using client supremacy_war_pre_buff (verified equal to web table):
    50k -> +100% heal speed, 100k -> +100% / -10% cost, 150k -> +150% / -10%,
    200k -> +150% / -20%, 250k -> +200% / -30%."""
    pts = _int(sw.get("prepare_score"), 0)
    tiers = _prep_buff_tiers()
    lvl, sbp, cbp = 0, 0, 0
    for i, (need, s, c) in enumerate(tiers, start=1):
        if pts >= need:
            lvl, sbp, cbp = i, s, c
    return {"points": pts, "level": lvl, "healing_speed_bp": sbp,
            "healing_cost_reduction_bp": cbp,
            "next_threshold": (tiers[lvl][0] if lvl < len(tiers) else 0)}


def hospital_healing_bonus(st, now: int | None = None) -> dict:
    """Champions' Eve alliance healing bonus for the city clinic.

    Active while the Supremacy season is in preparation or battle phase
    (phase 1/2; phase 3 = closed) and prepare_score reached >= 50k
    (PREP_BUFF_TIERS: +100%/+100%,-10%/+150%,-10%/+150%,-20%/+200%,-30%)."""
    data = getattr(st, "data", None)
    sw = data.get("supremacy_war") if isinstance(data, dict) else None
    if not isinstance(sw, dict) or not _int(sw.get("season"), 0):
        return {"active": False, "level": 0, "healing_speed_bp": 0,
                "healing_cost_reduction_bp": 0}
    phase = _int(sw.get("phase"), 0)
    buff = _prep_buff(sw)
    active = phase in (1, 2) and buff["level"] > 0
    return {"active": active, "level": buff["level"] if active else 0,
            "healing_speed_bp": buff["healing_speed_bp"] if active else 0,
            "healing_cost_reduction_bp": buff["healing_cost_reduction_bp"] if active else 0}


def _update_prep_buff(st, sw: dict, now: int) -> dict:
    before = sw.get("prep_buff") if isinstance(sw.get("prep_buff"), dict) else {}
    buff = _prep_buff(sw)
    sw["prep_buff"] = buff
    if _int(before.get("level"), -1) != buff["level"] or _int(before.get("points"), -1) != buff["points"]:
        if st is not None and getattr(st, "db", None) is not None:
            st.audit("supremacy_war_prep_buff", category="supremacy",
                     before={"points": _int(before.get("points"), 0),
                             "level": _int(before.get("level"), 0)},
                     after=dict(buff),
                     detail={"ts": int(now)})
    return buff


def _sim(sw: dict) -> dict:
    sim = sw.get("sim")
    if not isinstance(sim, dict):
        sim = {"rounds_done": 0, "round_log": [], "capital_hold_sec": 0,
               "spire_points": 0, "capital_points": 0}
        sw["sim"] = sim
    for k, v in (("rounds_done", 0), ("round_log", []), ("capital_hold_sec", 0),
                 ("spire_points", 0), ("capital_points", 0), ("contest_log", []),
                 ("revived_wounded", 0)):
        sim.setdefault(k, v)
    if not isinstance(sim.get("rival_scores"), dict):
        season = _int(sw.get("season"), 1)
        sim["rival_scores"] = {str(aid): _h(season, aid, "ally_pts") % 4000
                               for aid in RIVAL_AIDS}
    return sim


def _contest_roll(sw: dict, round_no: int, spire_idx: int,
                  contest_bp: int | None = None) -> int:
    """Return the contesting rival aid (9101..9107) or 0 when the spire holds."""
    if contest_bp is None:
        contest_bp = RIVAL_CONTEST_BP
    if int(contest_bp) <= 0:
        return 0
    season = _int(sw.get("season"), 1)
    if (_h(season, round_no, spire_idx, "contest") % 10000) < int(contest_bp):
        return 9101 + (_h(season, round_no, spire_idx, "contest_by") % 7)
    return 0


def _natural_engine(st) -> bool:
    """Original battle engine spire contests are enabled on natural-start
    worlds (legacy fixtures keep the hash-only contest model unchanged)."""
    return bool(st is not None and isinstance(getattr(st, "data", None), dict)
                and st.data.get("natural_start"))


def _normalize_pairs(raw) -> list:
    """Decode pair_int_int request data (pysproto map/list) -> [[k, v], ...]."""
    items = []
    if isinstance(raw, dict):
        for k, val in raw.items():
            if isinstance(val, dict):
                kk = _int(val.get("k", k), _int(k))
                vv = _int(val.get("v"), 0)
            else:
                kk = _int(k)
                vv = _int(val)
            items.append((kk, vv))
    elif isinstance(raw, list):
        for i, val in enumerate(raw, 1):
            if isinstance(val, dict):
                items.append((_int(val.get("k", i), i), _int(val.get("v"), 0)))
            elif isinstance(val, (list, tuple)) and len(val) >= 2:
                items.append((_int(val[0]), _int(val[1])))
    items.sort()
    return [[int(k), int(v)] for k, v in items]


def _parse_march_formation(req) -> dict:
    """formation_build from req_supremacy_war_march -> stored march snapshot.

    Proto: hero_id *pair_int_int (position -> hero id) and soldier
    *pair_int_int (soldier id -> count)."""
    fb = (req or {}).get("formation") if isinstance(req, dict) else None
    if not isinstance(fb, dict):
        return {"hero_ids": [], "soldiers": []}
    raw_h = fb.get("hero_id", fb.get("hero_ids"))
    raw_s = fb.get("soldier", fb.get("soldiers"))
    pairs = [[pos, hid] for pos, hid in _normalize_pairs(raw_h)
             if pos > 0 and hid > 0][:10]
    sold = [[sid, cnt] for sid, cnt in _normalize_pairs(raw_s)
            if sid > 0 and cnt > 0][:30]
    return {"hero_ids": pairs, "soldiers": sold}


def _idle_troop_counts(data: dict) -> dict:
    """Owned idle soldiers summed per army type (1 shield / 2 spear / 3 archer)."""
    counts = {1: 0, 2: 0, 3: 0}
    idle = ((data.get("soldiers") or {}).get("idle") or {})
    for sid_s, c in idle.items():
        try:
            sid = _int(sid_s)
        except Exception:  # noqa: BLE001
            continue
        t = sid // 10000
        if t in counts and _int(c) > 0:
            counts[t] += _int(c)
    return counts


def _garrison_formation(st, m: dict | None) -> dict:
    """Resolve the player's spire garrison from the occupying march snapshot.

    Uses the real formation stored on req_supremacy_war_march (recruited
    heroes only, positions 1..5 unique; requested soldier counts capped at the
    real idle troop pool per army type).  When no valid formation was stored
    (legacy/empty request) it falls back to the player's strongest real heroes
    plus all owned idle troops.  Troops are not reserved/deducted in this
    Supremacy model; the battle snapshot is computed from owned idle counts."""
    data = st.data
    owned = _idle_troop_counts(data)
    recruited = set()
    for k, h in (data.get("heroes") or {}).items():
        if isinstance(h, dict):
            recruited.add(_int(h.get("id") or k))
    fb = m.get("formation") if isinstance(m, dict) else None
    fb = fb if isinstance(fb, dict) else {}
    pairs = []
    seen_pos = set()
    seen_hid = set()
    for p in fb.get("hero_ids") or []:
        try:
            pos, hid = _int(p[0]), _int(p[1])
        except Exception:  # noqa: BLE001
            continue
        if (1 <= pos <= 5 and hid > 0 and hid in recruited
                and pos not in seen_pos and hid not in seen_hid):
            pairs.append([pos, hid])
            seen_pos.add(pos)
            seen_hid.add(hid)
    pairs.sort()
    if not pairs:
        import battle_stats as _bs
        try:
            heroes = _bs.strongest_heroes(data)
        except Exception:  # noqa: BLE001
            heroes = []
        pairs = [[i, hid] for i, hid in enumerate(heroes[:5], 1)]
    req_counts = {1: 0, 2: 0, 3: 0}
    has_soldier = False
    for s in fb.get("soldiers") or []:
        try:
            sid, cnt = _int(s[0]), _int(s[1])
        except Exception:  # noqa: BLE001
            continue
        t = (sid // 10000) if sid > 0 else 0
        if t in req_counts and cnt > 0:
            req_counts[t] += cnt
            has_soldier = True
    if has_soldier:
        counts = {t: min(req_counts[t], owned.get(t, 0)) for t in (1, 2, 3)}
    else:
        counts = dict(owned)
    return {"hero_ids": pairs, "counts": counts, "owned": owned,
            "has_soldier_request": bool(has_soldier)}


def _player_garrison_side(st, m: dict | None):
    """Build the real player garrison flat side + slot alloc + formation."""
    import battle_stats as _bs
    form = _garrison_formation(st, m)
    if not form["hero_ids"]:
        return None, [], form
    side, alloc = _bs.side_with_counts_alloc(
        st.data, form["hero_ids"], form["counts"])
    if not side:
        return None, [], form
    return side, alloc, form


def _projected_report_meta(aid: int, side: dict, alloc: list, power: int) -> dict:
    """Report meta for a power-projected rival alliance attacker."""
    try:
        import arena_slg as _aslg
        sids = {str(t): {"id": _aslg._default_soldier_id(t), "star": 0}
                for t in (1, 2, 3)}
    except Exception:  # noqa: BLE001
        sids = {str(t): {"id": 10000 * t + 100, "star": 0} for t in (1, 2, 3)}
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {
        "player": {"uid": 0, "lv": 30, "nickName": "", "image": 0,
                   "abbr": "", "power": _int(power), "custom_image": "",
                   "skin_map": [], "kid": 0},
        "member_id": _int(aid),
        "heroes": [],
        "experts": [],
        "equipment_info": [],
        "ext_soldier_skills": [],
        "buff": [],
        "slots": slots,
        "soldier_ids": sids,
    }


def _resolve_site_battle(st, sw: dict, now: int, round_no: int, site_idx: int,
                         occ: dict | None, by_aid: int, bp5: int, bp6: int,
                         kind: str = "spire", bp1: int = 0):
    """Resolve one rival contest on a Supremacy fixed objective with the
    original battle engine (battletype 801 Supremacy_War_Guard for Spires,
    802 Supremacy_War_Palace for the Capital/Palace).

    Attacker (me in the engine flat) = rival alliance projected member army:
    rival member power (existing _rival_alliances projection: alliance power /
    members) relative to the player's real account power scales the player's
    real combat side rating (projected_army_side).  Defender (enemy in the
    engine flat) = real player garrison from the occupying march's stored
    formation (real recruited heroes + owned idle troops).  Returns None when
    the player has no real battle-capable side so the caller keeps legacy
    contest accounting.

    Outcome held = attacker lost (engine is_victory False).  Player troop
    casualties come from the engine report (def dead+wound+minor_wound -
    Supremacy capital/spire attacks only severely injure troops); skill 5 city
    defense (bp5) scales kept points and wounds, skill 6 revive (bp6) revives a
    share of the wounds.  Full battle_report payload + battle wire persist in
    sw["battle_reports"][report_key]; audit rows supremacy_war_spire_battle /
    supremacy_war_capital_battle (capital also records hold seconds)."""
    is_capital = (kind == "capital")
    battletype = 802 if is_capital else 801
    import battle_stats as _bs
    # find occupying march by occ.march_id (fall back to empty formation)
    mid = _int((occ or {}).get("march_id"))
    m = (sw.get("marches") or {}).get(str(mid)) if mid else None
    player_side, player_alloc, form = _player_garrison_side(st, m if isinstance(m, dict) else None)
    if not player_side:
        return None
    season = _int(sw.get("season"), 1)
    if is_capital:
        seed = 802000000 + (_h(season, round_no, site_idx, by_aid, "capital_battle") % 99000000)
        bid = 820000000 + (_h(season, round_no, site_idx, by_aid, "capital_battle_id") % 90000000)
        report_key = "capital_%d_%d_%d_%d" % (season, round_no, site_idx, by_aid)
    else:
        seed = 801000000 + (_h(season, round_no, site_idx, by_aid, "spire_battle") % 99000000)
        bid = 810000000 + (_h(season, round_no, site_idx, by_aid, "spire_battle_id") % 90000000)
        report_key = "%d_%d_%d_%d" % (season, round_no, site_idx, by_aid)
    player_rating = max(1, _bs.side_rating(player_side))
    row = next((r for r in _rival_alliances(sw) if _int(r.get("aid")) == _int(by_aid)), None)
    rival_power = _int((row or {}).get("power"), 2000000)
    rival_members = max(1, _int((row or {}).get("members"), 30))
    member_power = max(1, rival_power // rival_members)
    try:
        account_power = max(1, int(live_state.compute_power(st.data)))
    except Exception:  # noqa: BLE001
        account_power = player_rating
    ratio = max(0.05, min(20.0, float(member_power) / float(account_power)))
    target_rating = max(1, int(round(player_rating * ratio)))
    rival_side = _bs.projected_army_side(
        target_rating, units=max(1, min(5, len(player_side))),
        soldier_num=10, hero_cid=59002)
    rival_alloc = _bs.alloc_from_side(st.data, rival_side)
    rival_meta = _projected_report_meta(by_aid, rival_side, rival_alloc, member_power)
    import arena_slg as _aslg
    player_meta = _aslg._player_report_meta(
        st, {"hero_ids": form["hero_ids"]}, player_alloc, player_rating)
    version = _int((st.data.get("misc") or {}).get("client_version"), 1) or 1
    flat = _bs.make_battle(
        rival_side, player_side, seed=seed, battle_type=battletype,
        limit_time=120000, battle_id=bid, version=version)
    try:
        em = _bs.expert_effect_map_from_state(st.data)
        if em:
            flat["enemy_expert_effect_map"] = em
    except Exception:  # noqa: BLE001
        pass
    eres = _bs.simulate(flat, with_units=True)
    rival_won = bool(eres.get("is_victory"))
    held = not rival_won
    fo = next((o for o in (config().get("fixed_obj") or [])
               if _int(o.get("index")) == _int(site_idx)), None)
    point = {"x": _int((fo or {}).get("x", (occ or {}).get("x"))),
             "y": _int((fo or {}).get("y", (occ or {}).get("y")))}
    # Supremacy battlefield skill 1 (Dragonblood Ward, config 101): on a
    # Capital/Spire victory, 50% of severely injured troops are healed ->
    # side-level signed skill_change_infos + reduced wound_count.
    active_skills = {1: _int(bp1)} if _int(bp1) > 0 else {}
    skill_changes = _bs.supremacy_report_skill_changes(
        active_skills, battletype=battletype, atk_won=rival_won,
        player_side="def")
    payload = _bs.build_report_payload(
        battletype=battletype, seed=seed, kid=int(live_state.WORLD_KID),
        atk_won=rival_won, flat=flat, result=eres,
        atk_meta=rival_meta, def_meta=player_meta, point=point,
        skill_changes=skill_changes)
    rd = payload.get("result_data") or {}
    skill_change_infos = {
        "atk": list(((rd.get("atk") or {}).get("skill_change_infos") or [])),
        "def": list(((rd.get("def") or {}).get("skill_change_infos") or [])),
    }
    def_ov = ((payload.get("overview") or {}).get("def") or {})
    cas = {"dead": _int(def_ov.get("dead_count")),
           "wound": _int(def_ov.get("wound_count")),
           "minor_wound": _int(def_ov.get("minor_wound_count"))}
    cas_total = cas["dead"] + cas["wound"] + cas["minor_wound"]
    w = cas_total * (10000 - min(10000, max(0, _int(bp5)))) // 10000
    revived = (w * min(10000, max(0, _int(bp6))) // 10000) if _int(bp6) > 0 else 0
    w_left = w - revived
    kept_bp = 10000 if held else min(10000, max(0, _int(bp5)))
    reports = sw.get("battle_reports")
    if not isinstance(reports, dict):
        reports = {}
        sw["battle_reports"] = reports
    battle_wire = None
    try:
        battle_wire = _bs.to_wire(flat)
    except Exception:  # noqa: BLE001
        battle_wire = None
    entry = {
        "key": report_key, "battle_id": bid, "seed": seed, "battletype": battletype,
        "kind": kind, "site": int(site_idx), "season": season, "round": round_no,
        "spire": site_idx, "by_aid": _int(by_aid), "ts": int(now), "held": held,
        "rival_won": rival_won, "report_payload": payload,
        "battle_wire": battle_wire,
        "meta": {
            "engine": "original_v1.35.46",
            "time": _int(eres.get("battle_time")),
            "frames": _int(eres.get("frames")),
            "kill_events": len(eres.get("kill_events") or []),
            "player_rating": player_rating,
            "account_power": account_power,
            "rival_member_power": member_power,
            "rival_target_rating": target_rating,
            "player_formation": {"hero_ids": form["hero_ids"],
                                 "counts": form["counts"],
                                 "owned_idle": form["owned"]},
            "player_casualties": cas,
            "wounded": w_left, "revived": revived, "kept_bp": kept_bp,
            "skill_bp": {"1": _int(bp1)},
            "skill_change_infos": skill_change_infos,
        },
    }
    reports[report_key] = entry
    if len(reports) > 60:
        for k in sorted(reports, key=lambda kk: _int((reports.get(kk) or {}).get("ts")))[:len(reports) - 60]:
            reports.pop(k, None)
    audit_action = "supremacy_war_capital_battle" if is_capital else "supremacy_war_spire_battle"
    if st is not None and getattr(st, "db", None) is not None:
        try:
            st.audit(audit_action, category="supremacy",
                     before={"held": True, "wounded": _int(sw.get("wounded"), 0)},
                     after={"held": held, "wounded_delta": w_left, "revived": revived,
                            "kept_bp": kept_bp},
                     detail={"kind": kind, "season": season, "round": round_no,
                             "site": int(site_idx), "spire": site_idx,
                             "by_aid": _int(by_aid), "battle_id": bid, "seed": seed,
                             "battletype": battletype, "engine": "original_v1.35.46",
                             "rival_won": rival_won, "held": held,
                             "battle_time": _int(eres.get("battle_time")),
                             "frames": _int(eres.get("frames")),
                             "kill_events": len(eres.get("kill_events") or []),
                             "casualties": cas, "wounded": w_left, "revived": revived,
                             "skill_bp": {"1": _int(bp1)},
                             "skill_change_infos": skill_change_infos,
                             "player_rating": player_rating,
                             "rival_member_power": member_power,
                             "rival_target_rating": target_rating,
                             "report_key": report_key, "ts": int(now)})
        except Exception:  # noqa: BLE001
            pass
    return {
        "held": held, "rival_won": rival_won, "kept_bp": kept_bp,
        "wounded": w_left, "revived": revived, "casualties": cas,
        "battle_id": bid, "seed": seed, "report_key": report_key,
        "battletype": battletype, "kind": kind, "site": int(site_idx),
        "battle_time": _int(eres.get("battle_time")),
        "frames": _int(eres.get("frames")),
        "kill_events": len(eres.get("kill_events") or []),
        "player_rating": player_rating,
        "rival_member_power": member_power,
        "rival_target_rating": target_rating,
        "skill_bp": {"1": _int(bp1)},
        "skill_change_infos": skill_change_infos,
    }


def _resolve_spire_contest(st, sw: dict, now: int, round_no: int, spire_idx: int,
                           occ: dict | None, by_aid: int, bp5: int, bp6: int,
                           bp1: int = 0):
    """Spire/guard building contest -> engine battletype 801."""
    return _resolve_site_battle(st, sw, now, round_no, spire_idx, occ, by_aid,
                                bp5, bp6, kind="spire", bp1=bp1)


def _capital_contest_aid(sw: dict, round_no: int) -> int:
    """Deterministic rival challenger for the Capital each completed round
    (season, round) -> one of RIVAL_AIDS (estimated selection; the client
    config exposes no rival capital-challenge table)."""
    season = _int(sw.get("season"), 1)
    return int(RIVAL_AIDS[_h(season, int(round_no), "capital_contest") % len(RIVAL_AIDS)])


def _resolve_capital_contest(st, sw: dict, now: int, round_no: int, occ: dict | None,
                             by_aid: int, bp5: int, bp6: int, bp1: int = 0):
    """Capital/Palace contest -> engine battletype 802 (Supremacy_War_Palace)."""
    return _resolve_site_battle(st, sw, now, round_no, CAPITAL_IDX, occ, by_aid,
                                bp5, bp6, kind="capital", bp1=bp1)


def _control_battle_cells(st, sw: dict) -> list:
    """Natural control_list rows: real Supremacy guard battle history as
    proto map_cell entries (atk = rival alliance, def = player, res 1 = atk
    won / 2 = def won, time = resolution ts)."""
    reports = sw.get("battle_reports") if isinstance(sw.get("battle_reports"), dict) else {}
    data = st.data if isinstance(st.data, dict) else {}
    my_abbr = str(((data.get("alliance") or {}).get("abbr")) or "")
    my_name = str(data.get("nickname") or "")
    rows = []
    items = sorted((b for b in reports.values() if isinstance(b, dict)),
                   key=lambda b: (_int(b.get("ts")), _int(b.get("battle_id"))))
    for b in items[-50:]:
        rival_won = bool(b.get("rival_won"))
        rows.append({
            "idx": _int(b.get("battle_id")),
            "cell": {
                "atk": {"abbr": "", "name": "", "monster_id": 0,
                        "aid": _int(b.get("by_aid")), "kid": 0},
                "def": {"abbr": my_abbr, "name": my_name, "monster_id": 0,
                        "aid": MOCK_AID, "kid": int(live_state.WORLD_KID)},
                "res": 1 if rival_won else 2,
                "time": _int(b.get("ts")),
            },
        })
    return rows


def _battle_sim(st, sw: dict, now: int) -> int:
    """Process completed spire rounds.

    Each completed round: held spires (index 2..5) 500 pts and Capital 1500
    pts (x defense skill 2).  Rival alliances contest held spires with
    RIVAL_CONTEST_BP (30%) chance per spire: a contested spire yields 0 points
    (or 15% with skill 5 city defense) and adds CONTEST_WOUNDED wounded
    (reduced by skill 5; skill 6 revives 30% of them).  Rival alliances score
    per round; skill 4 (shackle) removes contests and cuts rival round points
    by its bp.
    """
    sim = _sim(sw)
    prev_done = _int(sim.get("rounds_done"), 0)
    clock = _battle_clock(sw, now)
    done = min(SPIRE_ROUNDS, _int(clock.get("done_rounds"), 0))
    if done <= prev_done:
        return 0
    occ = sw.get("occupied") or {}
    by_idx = {_int(o.get("index")): o for o in occ.values() if isinstance(o, dict)}
    bp1 = _skill_bp(sw, 1, now)
    dbp = _skill_bp(sw, 2, now)
    bp4 = _skill_bp(sw, 4, now)
    bp5 = _skill_bp(sw, 5, now)
    bp6 = _skill_bp(sw, 6, now)
    contest_bp = max(0, RIVAL_CONTEST_BP - min(10000, bp4))
    season = _int(sw.get("season"), 1)
    rival_scores = sim.get("rival_scores")
    if not isinstance(rival_scores, dict):
        rival_scores = {str(aid): 0 for aid in RIVAL_AIDS}
        sim["rival_scores"] = rival_scores
    contest_log = sim.setdefault("contest_log", [])
    awarded = 0
    log = sim.setdefault("round_log", [])
    new_entries = []
    use_engine = _natural_engine(st)
    for r in range(prev_done + 1, done + 1):
        spires = [i for i in SPIRE_IDXS if i in by_idx]
        has_cap = CAPITAL_IDX in by_idx
        rounds_pts = 0
        contests = []
        for idx in spires:
            by_aid = _contest_roll(sw, r, idx, contest_bp)
            base_pts = SPIRE_POINTS
            if dbp > 0:
                base_pts = base_pts * (10000 + dbp) // 10000
            pts = base_pts
            if by_aid:
                out = None
                if use_engine:
                    try:
                        out = _resolve_spire_contest(st, sw, now, r, idx,
                                                     by_idx.get(idx) or {}, by_aid,
                                                     bp5, bp6, bp1=bp1)
                    except Exception as e:  # noqa: BLE001
                        try:
                            print("[supremacy] spire battle failed: %r" % (e,), flush=True)
                        except Exception:  # noqa: BLE001
                            pass
                        out = None
                if out is not None:
                    kept_bp = out["kept_bp"]
                    pts = base_pts * kept_bp // 10000
                    w_left = out["wounded"]
                    revived = out["revived"]
                    if w_left > 0:
                        sw["wounded"] = _int(sw.get("wounded"), 0) + w_left
                    if revived > 0:
                        sim["revived_wounded"] = _int(sim.get("revived_wounded"), 0) + revived
                    ce = {"round": r, "spire": idx, "site": idx, "kind": "spire",
                          "by_aid": by_aid, "kept_bp": kept_bp,
                          "points": pts, "base_points": SPIRE_POINTS, "wounded": w_left,
                          "revived": revived, "engine": "original_v1.35.46",
                          "held": bool(out["held"]), "rival_won": bool(out["rival_won"]),
                          "battle_id": out["battle_id"], "seed": out["seed"],
                          "battletype": 801, "battle_time": out["battle_time"],
                          "frames": out["frames"], "kill_events": out["kill_events"],
                          "casualties": dict(out["casualties"]),
                          "skill_bp": dict(out.get("skill_bp") or {}),
                          "skill_change_infos": out.get("skill_change_infos") or {},
                          "report_key": out["report_key"],
                          "player_rating": out["player_rating"],
                          "rival_member_power": out["rival_member_power"],
                          "rival_target_rating": out["rival_target_rating"]}
                    contests.append(ce)
                    contest_log.append(ce)
                    rounds_pts += pts
                    continue
                kept_bp = min(10000, bp5)
                pts = base_pts * kept_bp // 10000
                w = CONTEST_WOUNDED * (10000 - min(10000, bp5)) // 10000
                revived = (w * min(10000, bp6) // 10000) if bp6 > 0 else 0
                w_left = w - revived
                if w_left > 0:
                    sw["wounded"] = _int(sw.get("wounded"), 0) + w_left
                if revived > 0:
                    sim["revived_wounded"] = _int(sim.get("revived_wounded"), 0) + revived
                ce = {"round": r, "spire": idx, "by_aid": by_aid, "kept_bp": kept_bp,
                      "points": pts, "base_points": SPIRE_POINTS, "wounded": w_left,
                      "revived": revived}
                contests.append(ce)
                contest_log.append(ce)
            rounds_pts += pts
        cap_pts = 0
        cap_hold = 0
        cap_contest = None
        if has_cap:
            cap_pts = CAPITAL_POINTS
            if dbp > 0:
                cap_pts = cap_pts * (10000 + dbp) // 10000
            cap_hold = CAPITAL_HOLD_SEC
            # Natural-start capital contest rule: the Capital/Palace is
            # challenged every completed round while occupied (guaranteed,
            # unlike the probabilistic spire roll), suppressed by skill 4
            # shackle (contest_bp <= 0).  Rival = deterministic capital
            # challenger aid; engine battletype 802.  Engine result decides
            # held/contested, capital points (x kept_bp), hold seconds and
            # real player casualties/wounds.
            if use_engine and contest_bp > 0:
                by_aid_cap = _capital_contest_aid(sw, r)
                out_cap = None
                try:
                    out_cap = _resolve_capital_contest(
                        st, sw, now, r, by_idx.get(CAPITAL_IDX) or {},
                        by_aid_cap, bp5, bp6, bp1=bp1)
                except Exception as e:  # noqa: BLE001
                    try:
                        print("[supremacy] capital battle failed: %r" % (e,), flush=True)
                    except Exception:  # noqa: BLE001
                        pass
                    out_cap = None
                if out_cap is not None:
                    kept_bp_cap = out_cap["kept_bp"]
                    cap_pts = cap_pts * kept_bp_cap // 10000
                    cap_hold = CAPITAL_HOLD_SEC * kept_bp_cap // 10000
                    w_left = out_cap["wounded"]
                    revived = out_cap["revived"]
                    if w_left > 0:
                        sw["wounded"] = _int(sw.get("wounded"), 0) + w_left
                    if revived > 0:
                        sim["revived_wounded"] = _int(sim.get("revived_wounded"), 0) + revived
                    cap_contest = {
                        "round": r, "site": CAPITAL_IDX, "spire": CAPITAL_IDX,
                        "kind": "capital", "by_aid": by_aid_cap,
                        "kept_bp": kept_bp_cap, "points": cap_pts,
                        "base_points": CAPITAL_POINTS,
                        "base_hold_sec": CAPITAL_HOLD_SEC, "hold_sec": cap_hold,
                        "wounded": w_left, "revived": revived,
                        "engine": "original_v1.35.46",
                        "held": bool(out_cap["held"]),
                        "rival_won": bool(out_cap["rival_won"]),
                        "battle_id": out_cap["battle_id"], "seed": out_cap["seed"],
                        "battletype": 802, "battle_time": out_cap["battle_time"],
                        "frames": out_cap["frames"], "kill_events": out_cap["kill_events"],
                        "casualties": dict(out_cap["casualties"]),
                        "skill_bp": dict(out_cap.get("skill_bp") or {}),
                        "skill_change_infos": out_cap.get("skill_change_infos") or {},
                        "report_key": out_cap["report_key"],
                        "player_rating": out_cap["player_rating"],
                        "rival_member_power": out_cap["rival_member_power"],
                        "rival_target_rating": out_cap["rival_target_rating"],
                    }
                    clog = sim.get("capital_contest_log")
                    if not isinstance(clog, list):
                        clog = []
                        sim["capital_contest_log"] = clog
                    clog.append(cap_contest)
                    del clog[:-100]
            rounds_pts += cap_pts
        if rounds_pts > 0:
            sw["points"] = _int(sw.get("points"), 0) + rounds_pts
            sw["alliance_points"] = _int(sw.get("alliance_points"), 0) + rounds_pts
        if has_cap:
            sim["capital_hold_sec"] = _int(sim.get("capital_hold_sec"), 0) + cap_hold
        sim["spire_points"] = _int(sim.get("spire_points"), 0) + len(spires) * SPIRE_POINTS
        sim["capital_points"] = _int(sim.get("capital_points"), 0) + (CAPITAL_POINTS if has_cap else 0)
        rival_gain = {}
        for aid in RIVAL_AIDS:
            gain = _h(season, r, aid, "rpts") % 1400
            if bp4 > 0:
                gain = gain * (10000 - min(10000, bp4)) // 10000
            rival_scores[str(aid)] = _int(rival_scores.get(str(aid)), 0) + gain
            rival_gain[str(aid)] = gain
        entry = {"round": r, "spires": spires, "capital": bool(has_cap),
                 "base_points": len(spires) * SPIRE_POINTS + (CAPITAL_POINTS if has_cap else 0),
                 "points": rounds_pts, "contests": contests, "rival_gain": rival_gain,
                 "defense_bp": dbp, "shackle_bp": bp4, "city_def_bp": bp5,
                 "revive_bp": bp6, "ts": int(now)}
        if use_engine:
            entry["capital_contest"] = cap_contest
            entry["capital_points"] = cap_pts if has_cap else 0
            entry["capital_hold_sec"] = cap_hold if has_cap else 0
        log.append(entry)
        new_entries.append(entry)
        awarded += rounds_pts
    del log[:-20]
    del contest_log[:-100]
    sim["rounds_done"] = done
    if st is not None and getattr(st, "db", None) is not None:
        st.audit("supremacy_war_spire_round", category="supremacy",
                 before={"rounds_done": prev_done, "points": _int(sw.get("points"), 0) - awarded},
                 after={"rounds_done": done, "points": _int(sw.get("points"), 0),
                        "alliance_points": _int(sw.get("alliance_points"), 0),
                        "wounded": _int(sw.get("wounded"), 0)},
                 detail={"rounds": new_entries, "points_awarded": awarded,
                         "contests": [c for e in new_entries for c in e["contests"]],
                         "capital_contests": [e.get("capital_contest") for e in new_entries
                                              if e.get("capital_contest")],
                         "rival_gain": {e["round"]: e["rival_gain"] for e in new_entries},
                         "defense_bp": dbp, "shackle_bp": bp4, "city_def_bp": bp5,
                         "revive_bp": bp6, "ts": int(now)})
    if st is not None:
        try:
            st.save()
        except Exception:  # noqa: BLE001
            pass
    return awarded



def _point_rank_row(rank: int) -> dict | None:
    for r in (config().get("point_rank_reward") or []):
        if _int(r.get("rank_min"), 1) <= _int(rank) <= _int(r.get("rank_max"), 99999):
            return r
    return None


def _final_point_rank(st, sw: dict) -> int:
    """Estimated zone-wide personal points rank from season hash and points."""
    season = _int(sw.get("season"), 1)
    pts = _int(sw.get("points"), 0)
    base = 1 + (_h(season, MOCK_AID, "point_rank") % 1200)
    gained = min(400, pts // 5000)
    return max(1, base - gained)


def _settle_season(st, sw: dict, now: int) -> dict | None:
    """Season rollover settlement: personal points rank reward from config
    point_rank_reward (once, ledger + audit). Alliance rank recorded."""
    season = _int(sw.get("season"), 0)
    if season <= 0:
        return None
    try:
        g = _guess(sw)
        if not g.get("settled") and (g.get("supports") or g.get("choose")):
            _guess_settle(st, sw, _int(sw.get("cycle_start"), now) + CYCLE_SEC, None, 0, False, None)
    except Exception:  # noqa: BLE001
        pass
    sim = _sim(sw)
    active = (bool(sw.get("in_war")) or _int(sw.get("alliance_points"), 0) > 0
              or _int(sw.get("points"), 0) > 0 or _int(sim.get("rounds_done"), 0) > 0
              or isinstance(_sup(sw).get("signup"), dict))
    if not active:
        return None
    pr = _final_point_rank(st, sw)
    row = _point_rank_row(pr)
    out, res_add, bag_add = ([], [], [])
    if row and row.get("reward"):
        out, res_add, bag_add = experts._grant_pairs(st, row.get("reward") or [],
                                                     "supremacy_war_point_rank_reward")
    ar = _alliance_rank(sw)
    settlement = {"season": season, "point_rank": pr, "point_reward": out,
                  "point_row": [row.get("rank_min"), row.get("rank_max")] if row else None,
                  "alliance_rank": ar,
                  "alliance_points": _int(sw.get("alliance_points"), 0),
                  "points": _int(sw.get("points"), 0),
                  "rounds_done": _int(sim.get("rounds_done"), 0),
                  "spire_points": _int(sim.get("spire_points"), 0),
                  "capital_points": _int(sim.get("capital_points"), 0),
                  "capital_hold_sec": _int(sim.get("capital_hold_sec"), 0),
                  "ts": int(now)}
    if st is not None and getattr(st, "db", None) is not None:
        st.audit("supremacy_war_season_settlement", category="supremacy",
                 before={"season": season, "settled": False},
                 after={"season": season, "settled": True, "point_rank": pr,
                        "alliance_rank": ar, "reward": out},
                 detail={"points": settlement["points"],
                         "alliance_points": settlement["alliance_points"],
                         "rounds_done": settlement["rounds_done"],
                         "row": settlement["point_row"], "ts": int(now)})
    return settlement


def _march_state(st) -> dict:
    fn = getattr(features, "_march", None)
    return fn


def _make_march(st, mtype: int, endpoint: dict, now: int) -> dict:
    sw = _state(st)
    mid = _int(sw.get("next_march"), 5800001)
    sw["next_march"] = mid + 1
    city = st.city_point()
    dist = abs(_int(endpoint["x"]) - _int(city["x"])) + abs(_int(endpoint["y"]) - _int(city["y"]))
    travel = max(1, min(60, dist // 20))
    try:
        import features_war
        m = features_war._march_struct(mid, MOCK_UID, city, endpoint, mtype, now)
    except Exception:  # noqa: BLE001
        m = {"id": mid, "owner": MOCK_UID, "type": mtype, "start": dict(city), "endpoint": dict(endpoint),
             "state": 1, "starttime": now, "endtime": now + travel}
    if not isinstance(m, dict):
        m = {"id": mid}
    m["id"] = mid
    m["type"] = mtype
    m["owner"] = MOCK_UID
    m["endpoint"] = dict(endpoint)
    m["endtime"] = now + travel
    m.setdefault("state", 1)
    m["supremacy"] = True
    return m


def _sup(sw: dict) -> dict:
    a = sw.get("alliance_sup")
    if not isinstance(a, dict):
        a = _default_alliance_sup()
        sw["alliance_sup"] = a
    for k, v in _default_alliance_sup().items():
        a.setdefault(k, v)
    return a


def _members(st) -> list[int]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    out = []
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) > 0:
            out.append(_int(m.get("uid")))
    if MOCK_UID not in out:
        out.insert(0, MOCK_UID)
    return out


def _add_record(sw: dict, typ: int, uid: int, target_uid: int = 0, operator: int = 0,
                now: int = 0) -> dict:
    a = _sup(sw)
    rid = _int(a.get("next_record"), 1)
    a["next_record"] = rid + 1
    rec = {"id": rid, "type": int(typ), "uid": int(uid), "target_uid": int(target_uid),
           "operator": int(operator), "time": int(now)}
    recs = a.setdefault("records", [])
    recs.append(rec)
    del recs[:-200]
    return rec


def _rival_alliances(sw: dict) -> list[dict]:
    """Rival alliances: live battle points from sim.rival_scores (seeded per
    season, grown each completed round in _battle_sim)."""
    season = _int(sw.get("season"), 1)
    rs = _sim(sw).get("rival_scores") or {}
    out = []
    for i in range(7):
        aid = 9101 + i
        out.append({"aid": aid, "points": _int(rs.get(str(aid)), 0),
                    "power": 2000000 + (_h(season, aid, "ally_power") % 40000000),
                    "members": 30 + (_h(season, aid, "ally_members") % 31),
                    "ts": 1790000000 + (_h(season, aid, "ally_ts") % 1000000)})
    return out


def _alliance_rank(sw: dict) -> int:
    my = _int(sw.get("alliance_points"), 0)
    return 1 + sum(1 for r in _rival_alliances(sw) if r["points"] > my)


def _alliance_points_rows(sw: dict) -> tuple[list[dict], int, dict]:
    rows = _rival_alliances(sw)
    own = {"aid": MOCK_AID, "points": _int(sw.get("alliance_points"), 0)}
    all_rows = rows + [own]
    all_rows.sort(key=lambda r: (-r["points"], r["aid"]))
    out = [{"key": r["aid"], "value": [r["points"], 0]} for r in all_rows]
    idx = next(i for i, r in enumerate(all_rows) if r["aid"] == MOCK_AID)
    return out, idx + 1, out[idx]


def _group_alliance_rows(st, sw: dict) -> tuple[list[dict], int, dict]:
    season = _int(sw.get("season"), 1)
    sg = _sup(sw).get("signup") if isinstance(_sup(sw).get("signup"), dict) else {}
    try:
        own_power = int(live_state.compute_power(st.data))
    except Exception:  # noqa: BLE001
        own_power = 1000000
    own = {"aid": MOCK_AID, "power": max(1, own_power), "members": len(_members(st)),
           "ts": _int(sg.get("ts")), "aid2": MOCK_AID}
    rows = []
    for i in range(7):
        aid = 9201 + i
        rows.append({"aid": aid, "power": 500000 + (_h(season, aid, "grp_power") % 50000000),
                     "members": 25 + (_h(season, aid, "grp_members") % 36),
                     "ts": 1790000000 + (_h(season, aid, "grp_ts") % 1000000), "aid2": aid})
    all_rows = rows + [own]
    all_rows.sort(key=lambda r: (-r["power"], r["aid"]))
    out = [{"key": r["aid"], "value": [r["power"], r["members"], r["ts"], r["aid2"]]} for r in all_rows]
    idx = next(i for i, r in enumerate(all_rows) if r["aid"] == MOCK_AID)
    return out, idx + 1, out[idx]


def _member_scores(st, sw: dict) -> list[tuple[int, int]]:
    season = _int(sw.get("season"), 1)
    out = []
    for uid in _members(st):
        if uid == MOCK_UID:
            out.append((uid, _int(sw.get("points"), 0)))
        else:
            out.append((uid, _h(season, uid, "sup_pts") % 60000))
    out.sort(key=lambda kv: (-kv[1], kv[0]))
    return out


def _points_info(st, sw: dict) -> dict:
    scores = _member_scores(st, sw)
    rank = next((i for i, (uid, _) in enumerate(scores, start=1) if uid == MOCK_UID), len(scores))
    return {"rank": rank, "points": _int(sw.get("points"), 0), "extra": []}


def _power_strike(sw: dict) -> dict:
    ps = sw.get("power_strike")
    if not isinstance(ps, dict):
        ps = {}
        sw["power_strike"] = ps
    ps.setdefault(str(MOCK_UID), 0)
    return ps


def _process_marches(st, sw: dict, now: int) -> list[int]:
    """Move arrived marches to working state; capture fixed objects and score."""
    arrived = []
    for mid_s, m in list((sw.get("marches") or {}).items()):
        if not isinstance(m, dict):
            continue
        if _int(m.get("state"), 1) != 1:
            continue
        if int(now) < _int(m.get("endtime"), 0):
            continue
        m["state"] = 2
        m["arrive_ts"] = int(now)
        arrived.append(_int(mid_s))
        oi = _int(m.get("occupy_obj"), 0)
        if oi > 0 and str(oi) not in (sw.get("occupied") or {}):
            obj = next((o for o in (config().get("fixed_obj") or [])
                        if _int(o.get("index")) == oi), None)
            ep = m.get("endpoint") or {}
            occ = {"index": oi, "type": _int((obj or {}).get("type")),
                   "x": _int(ep.get("x")), "y": _int(ep.get("y")),
                   "march_id": _int(mid_s), "ts": int(now), "captured": True}
            sw.setdefault("occupied", {})[str(oi)] = occ
            sw["points"] = _int(sw.get("points"), 0) + CAPTURE_POINTS
            sw["alliance_points"] = _int(sw.get("alliance_points"), 0) + CAPTURE_POINTS
            ps = _power_strike(sw)
            ps[str(MOCK_UID)] = _int(ps.get(str(MOCK_UID)), 0) + STRIKE_PER_CAPTURE
            if st is not None and getattr(st, "db", None) is not None:
                st.audit("supremacy_war_obj_captured", category="supremacy",
                         before={"occupied": len(sw["occupied"]) - 1,
                                 "points": sw["points"] - CAPTURE_POINTS},
                         after={"occupied": len(sw["occupied"]), "points": sw["points"],
                                "obj_index": oi, "march_id": _int(mid_s)},
                         detail={"alliance_points": sw["alliance_points"],
                                 "power_strike": ps.get(str(MOCK_UID)), "ts": int(now)})
    if arrived and st is not None and getattr(st, "db", None) is not None:
        try:
            st.save()
        except Exception:  # noqa: BLE001
            pass
    return arrived


def _release_occupied(sw: dict, mid: int) -> None:
    occ = sw.get("occupied") or {}
    for k, o in list(occ.items()):
        if isinstance(o, dict) and _int(o.get("march_id")) == _int(mid):
            occ.pop(k, None)


def _march_detail(st, m: dict) -> dict:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    if _natural_engine(st):
        data = st.data if isinstance(st.data, dict) else {}
        form = _garrison_formation(st, m)
        heroes = data.get("heroes") or {}
        hero_map = []
        for pos, hid in form["hero_ids"]:
            hd = heroes.get(str(hid))
            if not isinstance(hd, dict):
                continue
            hero_map.append({
                "pos": _int(pos),
                "hero": {"id": _int(hid), "lev": max(1, _int(hd.get("lev"), 1)),
                         "star": _int(hd.get("star")), "skills": [],
                         "elv": _int(hd.get("elv")),
                         "training_lev": _int(hd.get("training_lev"))},
            })
        req_sid = {}
        fb = m.get("formation") if isinstance(m, dict) else None
        for s in (fb.get("soldiers") if isinstance(fb, dict) else []) or []:
            try:
                sid, cnt = _int(s[0]), _int(s[1])
            except Exception:  # noqa: BLE001
                continue
            t = sid // 10000 if sid > 0 else 0
            if t in (1, 2, 3) and cnt > 0 and int(sid) > int(req_sid.get(t, 0)):
                req_sid[t] = int(sid)
        soldier_map = []
        for t in (1, 2, 3):
            cnt = _int((form.get("counts") or {}).get(t))
            if cnt > 0:
                soldier_map.append({"id": int(req_sid.get(t, 10000 * t + 100)),
                                    "star": 0, "count": cnt})
        power = 0
        try:
            import battle_stats as _bs
            side, _alloc = _bs.side_with_counts_alloc(
                data, form["hero_ids"], form["counts"])
            if side:
                power = _int(_bs.side_rating(side))
        except Exception:  # noqa: BLE001
            power = 0
        return {"owner": _int(m.get("owner"), MOCK_UID), "id": _int(m.get("id")),
                "hero_map": hero_map, "soldier_map": soldier_map,
                "state": _int(m.get("state"), 1),
                "endtime": _int(m.get("endtime")), "starttime": _int(m.get("starttime")),
                "nickName": str(data.get("nickname") or "Chief"),
                "abbr": str(a.get("abbr") or ""),
                "aid": _int(a.get("aid"), MOCK_AID), "persons_max": 10,
                "power": power, "troop_limit": 1000, "mass_soldier_max_num": 1000}
    return {"owner": _int(m.get("owner"), MOCK_UID), "id": _int(m.get("id")),
            "hero_map": [], "soldier_map": [], "state": _int(m.get("state"), 1),
            "endtime": _int(m.get("endtime")), "starttime": _int(m.get("starttime")),
            "nickName": "Chief", "abbr": str(a.get("abbr") or "MOCK"),
            "aid": _int(a.get("aid"), MOCK_AID), "persons_max": 10, "power": 100000,
            "troop_limit": 1000, "mass_soldier_max_num": 1000}


def _push_march_del(srv, conn, mid: int) -> None:
    push(srv, conn, "notify_world_march_del",
         {"id": mid, "owner": MOCK_UID, "type": 0, "kid": live_state.WORLD_KID})


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _start(*names):
    def _deco(fn):
        for n in names:
            features.handler(n)(fn)
        return fn
    return _deco


@_start("req_supremacy_war_enter")
def h_enter(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        cs = cycle_start_for(now, st.data)
        if int(sw.get("cycle_start") or 0) != cs and not sw.get("_cheat"):
            _start_season(sw, st.data, cs, now)
        phase = _int(sw.get("phase"), 1)
        if phase != 2 and not sw.get("_cheat"):
            return ok(code=E_COND)
        sw["in_war"] = True
        sw["accrue_ts"] = now
        sw["crystal_ts"] = now
        st.save()
        marches = list((sw.get("marches") or {}).values())
        in_war = True
        begin = int(sw["cycle_start"]) + PREP_END
        over = int(sw["cycle_start"]) + BATTLE_END
        pt = st.city_point()
    mar = marches[0] if marches else {}
    return ok(code=0, city_point={"x": _int(pt.get("x")), "y": _int(pt.get("y"))},
              march_info=mar, mass_master_marchs=[], chat_room_id=0, chat_alliance_room_id=0,
              begin_time=begin, over_time=over, burn_down_flag=False, crystal={}, skills=[],
              skill_stop_move_time=0)


@_start("req_supremacy_war_exit")
def h_exit(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["in_war"] = False
        st.save()
    return ok(code=0, time=_now())


@_start("req_supremacy_war_march")
def h_march(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    ep = req.get("endpoint") or {}
    try:
        ep = {"x": _int(ep.get("x")), "y": _int(ep.get("y"))}
    except Exception:  # noqa: BLE001
        return ok(code=E_COND)
    lo = 0 if _natural_engine(st) else 1
    if not (lo <= ep["x"] <= 1023 and lo <= ep["y"] <= 1023):
        return ok(code=E_COND)
    mtype = _int(req.get("type"), 1)
    if mtype <= 0:
        return ok(code=E_COND)
    extra = req.get("extra") if isinstance(req.get("extra"), dict) else {}
    prep_idx = _int(extra.get("prepare_time_index"))
    with st.lock:
        sw = _state(st)
        if not sw.get("in_war") and not sw.get("_cheat"):
            return ok(code=E_COND)
        if _int(sw.get("phase"), 1) != 2 and not sw.get("_cheat"):
            return ok(code=E_COND)
        if _natural_engine(st):
            _obj_now = _fixed_obj_at(ep["x"], ep["y"])
            if _obj_now is not None:
                _clk = _battle_clock(sw, now)
                _oi = _int(_obj_now.get("index"))
                if _oi == CAPITAL_IDX:
                    if not _clk.get("capital_open"):
                        return ok(code=E_COND)
                elif _oi in SPIRE_IDXS and _clk.get("phase") != "open":
                    return ok(code=E_COND)
        _process_marches(st, sw, now)
        _sync_buffs(sw, now)
        m = _make_march(st, mtype, ep, now)
        travel = max(1, _int(m.get("endtime"), now) - now)
        sbp = _skill_bp(sw, 7, now)
        if sbp > 0:
            travel = max(1, travel * 10000 // (10000 + sbp))
            m["endtime"] = now + travel
            m["speed_skill_bp"] = sbp
        m["travel"] = travel
        if _natural_engine(st):
            m["formation"] = _parse_march_formation(req)
        obj = _fixed_obj_at(ep["x"], ep["y"])
        if obj is not None:
            m["occupy_obj"] = _int(obj.get("index"))
            m["obj_type"] = _int(obj.get("type"))
        if prep_idx > 0:
            # rally (mass) preparing phase: prepare_time_index options -> minutes (estimated)
            prep_sec = max(1, prep_idx) * 60
            m["mass"] = True
            m["prepare_end"] = now + prep_sec
            m["state"] = 0
            m["endtime"] = now + prep_sec + travel
            m["invited"] = []
        sw.setdefault("marches", {})[str(m["id"])] = m
        st.save()
        st.audit("supremacy_war_march", category="supremacy",
                 before={"marches": len(sw["marches"]) - 1},
                 after={"march_id": m["id"], "endpoint": ep, "type": mtype,
                        "endtime": m.get("endtime"), "mass": bool(m.get("mass")),
                        "occupy_obj": m.get("occupy_obj")},
                 detail={"season": _int(sw.get("season"), 1), "travel": travel,
                         "prep_idx": prep_idx, "ts": now})
    push(srv, conn, "notify_world_march_add", {"march": m, "kid": live_state.WORLD_KID})
    return ok(code=0, march_info=m)

@_start("req_supremacy_war_march_recall")
def h_recall(srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = (sw.get("marches") or {}).pop(str(mid), None)
        if m is not None:
            _release_occupied(sw, mid)
            st.save()
            st.audit("supremacy_war_march_recall", category="supremacy",
                     before={"march_id": mid, "state": _int(m.get("state"), 1)},
                     after={"marches": len(sw["marches"])},
                     detail={"ts": now})
    if m is None:
        return ok(code=E_COND)
    _push_march_del(srv, conn, mid)
    return ok(code=0)

@_start("req_supremacy_war_march_speedup")
def h_march_speedup(srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    itemid = _int(req.get("itemid"))
    use_diamond = bool(req.get("use_diamond"))
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict):
            return ok(code=E_COND)
        remaining = max(0, _int(m.get("endtime"), now) - now)
        if remaining <= 0:
            return ok(code=0, endtime=_int(m.get("endtime"), now))
        used = None
        if itemid > 0 and st.item_count(itemid) >= 1:
            st.add_item(itemid, -1)
            used = "item"
            m["endtime"] = now + (remaining // 2)
            pushes.append(("notify_backpack_update", {"type": "del", "data": [{"id": itemid, "count": 1}]}))
        elif use_diamond:
            # estimated: 1 diamond per started minute of remaining march time
            cost = max(1, (remaining + 59) // 60)
            if st.res(101) < cost:
                return ok(code=E_ITEM)
            st.add_res(101, -cost)
            st.note_resource_reason(101, "supremacy_war_march_speedup_march_cost")
            used = "diamond"
            m["endtime"] = now
            pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": 101, "count": cost}]}))
        else:
            return ok(code=E_ITEM if itemid > 0 else E_COND)
        st.save()
        st.audit("supremacy_war_march_speedup", category="supremacy",
                 before={"march_id": mid, "remaining": remaining},
                 after={"march_id": mid, "endtime": _int(m.get("endtime")), "used": used},
                 detail={"itemid": itemid, "use_diamond": use_diamond, "ts": now})
        if _int(m.get("endtime")) <= now:
            _process_marches(st, sw, now)
        endtime = _int(m.get("endtime"), now)
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, endtime=endtime)


@_start("req_supremacy_war_march_off_work")
def h_march_off_work(srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict) or _int(m.get("state"), 1) != 2:
            return ok(code=E_COND)
        sw["marches"].pop(str(mid), None)
        _release_occupied(sw, mid)
        st.save()
        st.audit("supremacy_war_march_off_work", category="supremacy",
                 before={"march_id": mid, "state": 2},
                 after={"marches": len(sw["marches"]), "occupied": len(sw.get("occupied") or {})},
                 detail={"ts": now})
    _push_march_del(srv, conn, mid)
    return ok(code=0)

@_start("req_supremacy_war_move_city")
def h_move_city(srv, conn, req):
    pt = (req or {}).get("point") or {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    if not (1 <= x <= 1023 and 1 <= y <= 1023):
        return ok(code=E_COND)
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        if _int(sw.get("phase"), 1) != 1:
            return ok(code=E_COND)
        before = st.city_point()
        st.set_city_point(x, y)
        st.save()
        st.audit("supremacy_war_move_city", category="supremacy",
                 before={"city_point": before}, after={"city_point": {"x": x, "y": y}},
                 detail={"season": _int(sw.get("season"), 1), "ts": now})
    return ok(code=0, point={"x": x, "y": y})


@_start("req_supremacy_war_use_alliance_skill")
def h_use_skill(srv, conn, req):
    sid = _int((req or {}).get("skill_id"))
    sk = (config().get("skills") or {}).get(str(sid))
    if not sk:
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        if not sw.get("in_war") and not sw.get("_cheat"):
            return ok(code=E_COND)
        if _int(sw.get("phase"), 1) != 2 and not sw.get("_cheat"):
            return ok(code=E_COND)
        _sync_buffs(sw, now)
        cd_until = _int((sw.get("skill_cd") or {}).get(str(sid)))
        if cd_until > now:
            return ok(code=E_COND)
        cost = sk.get("use_cost") or []
        iid, cnt = (_int(cost[0]), _int(cost[1])) if len(cost) >= 2 else (0, 0)
        if iid > 0 and cnt > 0:
            if st.res(iid) < cnt:
                return ok(code=E_ITEM)
            st.add_res(iid, -cnt)
            st.note_resource_reason(iid, "supremacy_war_skill")
        cd = _int(sk.get("cooling_time"))
        sw.setdefault("skill_cd", {})[str(sid)] = now + (cd if cd > 0 else 0)
        sw.setdefault("skills", {})[str(sid)] = _int((sw.get("skills") or {}).get(str(sid))) + 1
        last_time = max(0, _int(sk.get("last_time")))
        buff = {"skill_id": sid, "start": now, "end": now + last_time,
                "add_type": _int(sk.get("add_type")), "buff_id": list(sk.get("buff_id") or [])}
        buffs = [b for b in _sync_buffs(sw, now) if _int(b.get("skill_id")) != sid]
        buffs.append(buff)
        sw["buffs"] = buffs
        healed = 0
        if sid == 3 and _int(sw.get("wounded"), 0) > 0:
            bp = _int((buff.get("buff_id") or [0, 0])[1])
            if bp > 0:
                healed = min(_int(sw.get("wounded")), max(1, _int(sw.get("wounded")) * bp // 10000))
                sw["wounded"] = _int(sw.get("wounded"), 0) - healed
        rec = {"skill_id": sid, "ts": now, "uid": MOCK_UID, "end_ts": buff["end"],
               "buffs": buff["buff_id"], "healed": healed}
        sw.setdefault("skill_records", []).append(rec)
        sw["skill_records"] = sw["skill_records"][-100:]
        st.save()
        st.audit("supremacy_war_use_skill", category="supremacy",
                 before={"skill_id": sid, "cooldown_until": cd_until},
                 after={"skill_id": sid, "cooldown_until": now + cd,
                        "uses": sw["skills"][str(sid)], "buff_end": buff["end"]},
                 detail={"cost_item": iid, "cost_count": cnt, "last_time": last_time,
                         "buff_id": buff["buff_id"], "add_type": buff["add_type"],
                         "healed": healed, "season": _int(sw.get("season"), 1), "ts": now})
    if cnt > 0 and iid > 0:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": [{"id": iid, "count": cnt}]})
    return ok(code=0)

@_start("req_supremacy_war_get_alliance_skill_op_record")
def h_skill_records(srv, conn, req):
    sw = _state(srv.state)
    return ok(code=0, records=list(sw.get("skill_records") or []))


@_start("req_supremacy_war_server_get_ranklist")
def h_ranklist(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        ranks = _ranklist(sw)
        my_rank = _season_rank(sw)
    return ok(code=0, ranks=ranks, my_rank=my_rank)


@_start("req_supremacy_war_server_get_rank_reward")
def h_rank_reward(srv, conn, req):
    req = req or {}
    rank = _int(req.get("rank"))
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        my_rank = _season_rank(sw)
        if rank != my_rank:
            return ok(code=E_COND)
        row = _rank_reward_row(rank)
        if row is None:
            return ok(code=E_COND)
        season = _int(sw.get("season"), 1)
        if _int(sw.get("rank_claimed_season"), 0) == season:
            return ok(code=E_COND)
        out, res_add, bag_add = experts._grant_pairs(st, row.get("reward") or [], "supremacy_war_rank_reward")
        sw["rank_claimed_season"] = season
        sw["rank_reward"] = {"season": season, "rank": rank, "reward": out, "ts": now}
        st.save()
        st.audit("supremacy_war_rank_reward", category="supremacy",
                 before={"season": season, "claimed": False, "rank": rank},
                 after={"season": season, "claimed": True, "rank": rank},
                 detail={"rank_range": _int(row.get("rank_range")), "reward": out, "ts": now})
    pushes = []
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    _emit(srv, conn, pushes)
    return ok(code=0)


@_start("req_supremacy_war_set_manifesto")
def h_manifesto(srv, conn, req):
    text = str((req or {}).get("manifesto") or "")
    limit = _int((config().get("config") or {}).get("manifesto_num"), 512)
    if len(text) > limit:
        return ok(code=E_COND)
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        sw["manifesto"] = text
        sw["manifesto_ts"] = now
        st.save()
        st.audit("supremacy_war_set_manifesto", category="supremacy", before={"len": 0},
                 after={"len": len(text)}, detail={"ts": now})
    return ok(code=0, modify_manifesto_ts=now, manifesto_like_id=0)


@_start("req_supremacy_war_appoint")
def h_appoint(srv, conn, req):
    req = req or {}
    uid, office = _int(req.get("uid"), MOCK_UID), _int(req.get("office"))
    if office < 1 or office > 5:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        offices = sw.setdefault("offices", {})
        # one office per uid
        for k, v in list(offices.items()):
            if _int(v) == uid and str(k) != str(office):
                offices.pop(k, None)
        before = offices.get(str(office))
        offices[str(office)] = uid
        st.save()
        st.audit("supremacy_war_appoint", category="supremacy",
                 before={"office": office, "uid": _int(before)}, after={"office": office, "uid": uid})
    return ok(code=0)


@_start("req_supremacy_war_dismiss")
def h_dismiss(srv, conn, req):
    office = _int((req or {}).get("office"))
    st = srv.state
    with st.lock:
        sw = _state(st)
        offices = sw.setdefault("offices", {})
        before = offices.pop(str(office), None)
        found = before is not None
        if found:
            st.save()
            st.audit("supremacy_war_dismiss", category="supremacy",
                     before={"office": office, "uid": _int(before)}, after={"office": office, "uid": 0})
    return ok(code=0 if found else E_COND)


@_start("req_supremacy_war_gov_get_history")
def h_gov_history(srv, conn, req):
    sw = _state(srv.state)
    return ok(code=0, list=list(sw.get("history") or []))


@_start("req_supremacy_war_gov_group_overview")
def h_gov_overview(srv, conn, req):
    st = srv.state
    sw = _state(st)
    offices = sw.get("offices") or {}
    pres = _int(offices.get("1"), MOCK_UID)
    return ok(code=0, uid=pres, dominance=0, manifesto=str(sw.get("manifesto") or ""),
              term_end_ts=int(sw.get("cycle_start") or _now()) + CYCLE_SEC)


@_start("req_supremacy_war_gov_get_dominion")
def h_gov_dominion(srv, conn, req):
    with srv.state.lock:
        sw = _state(srv.state)
        kids = sorted({_int(r.get("kid")) for r in _ranklist(sw) if _int(r.get("kid")) > 0})
    return ok(code=0, kids=[kids[0], kids[-1]] if kids else [], num=len(kids))


@_start("req_supremacy_war_gov_get_points")
def h_gov_points(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        pts = _int(sw.get("points"))
        ally_pts = _int(sw.get("alliance_points"))
    return ok(code=0, info={"points": pts, "alliance_points": ally_pts})


@_start("req_supremacy_war_gov_get_palace_self_rank")
def h_palace_self(srv, conn, req):
    sw = _state(srv.state)
    return ok(code=0, rank=_season_rank(sw), time=int(sw.get("cycle_start") or _now()))


@_start("req_supremacy_war_gov_get_alliance_points_rank")
def h_alliance_points_rank(srv, conn, req):
    with srv.state.lock:
        sw = _state(srv.state)
        rows, rank, self_row = _alliance_points_rows(sw)
    return ok(code=0, list_data=rows, self_rank=rank, self_rank_data=self_row)


@_start("req_supremacy_war_gov_get_alliance_points")
def h_alliance_points(srv, conn, req):
    return ok(code=0, rank=1)


@_start("req_supremacy_war_gov_get_members_points_rank")
def h_members_points_rank(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        scores = _member_scores(st, sw)
        info = _points_info(st, sw)
    return ok(code=0, score_map=[{"k": u, "v": p} for u, p in scores], info=info)


@_start("req_supremacy_war_gov_search_alliance_by_key")
def h_search_alliance(srv, conn, req):
    return ok(code=0, aids=[MOCK_AID])


@_start("req_supremacy_war_gov_get_points_rank")
def h_points_rank(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        scores = _member_scores(st, sw)
        info = _points_info(st, sw)
    return ok(code=0, list=[{"uid": u, "points": p} for u, p in scores], info=info)


@_start("req_supremacy_war_gov_get_palace_rank")
def h_palace_rank(srv, conn, req):
    return ok(code=0, rank=[])


@_start("req_supremacy_war_gov_get_all_president")
def h_all_president(srv, conn, req):
    return ok(code=0, group_arr=[])


@_start("req_supremacy_war_gov_get_100_player_uid", "req_supremacy_war_gov_get_top_100_uids")
def h_top_uids(srv, conn, req):
    return ok(code=0, uids=[])


@_start("req_supremacy_war_fort_rank_rsp")
def h_fort_rank_rsp(srv, conn, req):
    return ok(code=0)


@_start("req_supremacy_war_gov_group_dominance")
def h_gov_dominance(srv, conn, req):
    sw = _state(srv.state)
    return ok(code=0, dominance=_int(sw.get("dominance"), 0))


@_start("req_supremacy_war_gov_get_player_points")
def h_player_points(srv, conn, req):
    return ok(code=0, points_map=[])


@_start("req_supremacy_war_march_detail")
def h_march_detail(srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    owner = _int(req.get("owner"), 0)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, _now())
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict) or (owner and owner != MOCK_UID):
            return ok(code=E_COND)
        detail = _march_detail(st, m)
    return ok(code=0, detail=detail)


@_start("req_supremacy_war_occupy_obj_repatriate")
def h_obj_repatriate(srv, conn, req):
    req = req or {}
    pt = req.get("point") or {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    now = _now()
    st = srv.state
    removed = None
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        occ = sw.get("occupied") or {}
        for k, o in list(occ.items()):
            if isinstance(o, dict) and _int(o.get("x")) == x and _int(o.get("y")) == y:
                mid = _int(o.get("march_id"))
                occ.pop(k, None)
                removed = (sw.get("marches") or {}).pop(str(mid), None) or {"id": mid}
                break
        if removed is None:
            return ok(code=E_COND)
        st.save()
        st.audit("supremacy_war_occupy_obj_repatriate", category="supremacy",
                 before={"x": x, "y": y, "occupied": len(occ) + 1},
                 after={"occupied": len(occ), "march_id": _int(removed.get("id"))},
                 detail={"owner": _int(req.get("owner"), 0), "ts": now})
    _push_march_del(srv, conn, _int(removed.get("id")))
    return ok(code=0)


@_start("req_supremacy_war_resource_info")
def h_resource_info(srv, conn, req):
    pt = (req or {}).get("point") or {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    if not (1 <= x <= 1023 and 1 <= y <= 1023):
        return ok(code=E_COND)
    season = _int(_state(srv.state).get("season"), 1)
    n = 1 + (_h(x, y, season, "res") % 99999)
    return ok(code=0, res_count=n, collect_begin_time=0, collect_speed=100,
              collect_speed_add=[], collect_finish_time=0, collect_buff_info=[])


@_start("req_supremacy_war_map_search")
def h_map_search(srv, conn, req):
    req = req or {}
    objs = config().get("fixed_obj") or []
    if not objs:
        return ok(code=E_COND)
    t = _int(req.get("mapobj_type"), 0)
    obj = objs[t % len(objs)] if t > 0 else objs[0]
    return ok(code=0, point={"x": _int(obj.get("x")), "y": _int(obj.get("y"))})


# --- rally (mass) core -------------------------------------------------------

def _mass_march(sw, mid):
    m = (sw.get("marches") or {}).get(str(mid))
    if isinstance(m, dict) and m.get("mass"):
        return m
    return None


@_start("req_supremacy_war_mass_master_detail")
def h_mass_master_detail(srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    owner = _int(req.get("owner"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        _sync_buffs(sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and owner != MOCK_UID):
            return ok(code=E_COND)
        detail = _march_detail(st, m)
        rbp = _skill_bp(sw, 1, now)
        max_n = 20 + (20 * rbp // 10000 if rbp > 0 else 0)
    return ok(code=0, detail_list=[detail], max=max_n)


@_start("req_supremacy_war_mass_prepare_cancel", "req_supremacy_war_alliance_mass_prepare_cancel")
def h_mass_cancel(srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        m = _mass_march(sw, mid)
        if m is None or _int(m.get("state"), 0) != 0:
            return ok(code=E_COND)
        sw["marches"].pop(str(mid), None)
        st.save()
        st.audit("supremacy_war_mass_cancel", category="supremacy",
                 before={"march_id": mid, "state": 0}, after={"marches": len(sw["marches"])},
                 detail={"ts": now})
    _push_march_del(srv, conn, mid)
    return ok(code=0)


@_start("req_supremacy_war_alliance_mass_invite")
def h_mass_invite(srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    uids = sorted({_int(u) for u in (req.get("uids") or []) if _int(u) > 0})
    if not uids:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        m = _mass_march(sw, mid)
        if m is None or _int(m.get("state"), 0) != 0:
            return ok(code=E_COND)
        members = set(_members(st))
        if any(u not in members for u in uids):
            return ok(code=E_COND)
        before = list(m.get("invited") or [])
        merged = sorted(set(_int(x) for x in before) | set(uids))
        now = _now()
        max_n = 20 + (20 * _skill_bp(sw, 1, now) // 10000 if _skill_bp(sw, 1, now) > 0 else 0)
        if len(merged) > max_n:
            return ok(code=E_COND)
        m["invited"] = merged
        st.save()
        st.audit("supremacy_war_mass_invite", category="supremacy",
                 before={"march_id": mid, "invited": before},
                 after={"march_id": mid, "invited": m["invited"]},
                 detail={"uids": uids, "ts": _now()})
    return ok(code=0)


# --- alliance supremacy war protos -------------------------------------------

@_start("req_alliance_supremacy_war_sign_up")
def h_all_sign_up(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        if _int(sw.get("phase"), 1) == 3 and not sw.get("_cheat"):
            return ok(code=E_COND)
        a = _sup(sw)
        existed = isinstance(a.get("signup"), dict)
        if not existed:
            rank = _group_alliance_rows(st, sw)[1]
            a["signup"] = {"ts": now, "rank": rank, "aid": MOCK_AID}
            _add_record(sw, 0, MOCK_UID, now=now)
            st.save()
            st.audit("supremacy_war_alliance_sign_up", category="supremacy",
                     before={"signup": None}, after={"signup": a["signup"]},
                     detail={"ts": now})
        else:
            rank = _int(a["signup"].get("rank"), 1)
    return ok(code=0, rank=rank)


@_start("req_alliance_supremacy_war_dispatch_operator")
def h_all_dispatch(srv, conn, req):
    req = req or {}
    uid = _int(req.get("uid"))
    op = _int(req.get("operator"))
    if op not in (1, 2) or uid <= 0:
        return ok(code=E_COND)
    st = srv.state
    now = _now()
    if uid not in _members(st):
        return ok(code=E_COND)
    with st.lock:
        sw = _state(st)
        a = _sup(sw)
        roster = a.setdefault("roster", {})
        old = 1 if str(uid) in roster else 0
        max_roster = _int((config().get("config") or {}).get("alliance_player_num"), MAX_ROSTER)
        if op == 1:
            if old == 0 and len(roster) >= max_roster:
                return ok(code=E_COND)
            roster[str(uid)] = now
        else:
            if old == 0:
                return ok(code=E_COND)
            roster.pop(str(uid), None)
        rec = _add_record(sw, 1, MOCK_UID, target_uid=uid, operator=op, now=now)
        st.save()
        st.audit("supremacy_war_alliance_dispatch", category="supremacy",
                 before={"uid": uid, "roster": old},
                 after={"uid": uid, "roster": 1 if op == 1 else 0, "roster_size": len(roster)},
                 detail={"operator": op, "record_id": rec["id"], "ts": now})
    return ok(code=0)


@_start("req_alliance_supremacy_war_ask_for_battle")
def h_all_ask(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        a = _sup(sw)
        ask = a.setdefault("ask", {})
        prev = ask.get(str(MOCK_UID))
        ask[str(MOCK_UID)] = now
        _add_record(sw, 2, MOCK_UID, now=now)
        st.save()
        st.audit("supremacy_war_alliance_ask", category="supremacy",
                 before={"ask": prev}, after={"ask": now}, detail={"ts": now})
    return ok(code=0)


@_start("req_alliance_supremacy_war_forbid_for_battle")
def h_all_forbid(srv, conn, req):
    state = _int((req or {}).get("state"))
    if state not in (0, 1):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        a = _sup(sw)
        forb = a.setdefault("forbid", {})
        prev = str(MOCK_UID) in forb
        if state:
            forb[str(MOCK_UID)] = now
        else:
            forb.pop(str(MOCK_UID), None)
        _add_record(sw, 3, MOCK_UID, operator=state, now=now)
        st.save()
        st.audit("supremacy_war_alliance_forbid", category="supremacy",
                 before={"forbid": prev}, after={"forbid": bool(state)}, detail={"ts": now})
    return ok(code=0)


@_start("req_alliance_supremacy_war_records")
def h_all_records(srv, conn, req):
    st = srv.state
    ensure_state(st)
    with st.lock:
        sw = _state(st)
        records = list(_sup(sw).get("records") or [])
    return ok(code=0, records=records)


@_start("req_alliance_supremacy_war_send_request_mail")
def h_all_request_mail(srv, conn, req):
    req = req or {}
    uids = sorted({_int(u) for u in (req.get("uids") or []) if _int(u) > 0})
    now = _now()
    st = srv.state
    members = set(_members(st))
    if not uids or any(u not in members for u in uids):
        return ok(code=E_COND)
    with st.lock:
        sw = _state(st)
        a = _sup(sw)
        prev = a.get("request_mail")
        a["request_mail"] = {"uids": uids, "ts": now}
        _add_record(sw, 4, MOCK_UID, now=now)
        st.save()
        st.audit("supremacy_war_request_mail", category="supremacy",
                 before={"request_mail": prev}, after={"request_mail": a["request_mail"]},
                 detail={"uids": uids, "ts": now})
    return ok(code=0)


@_start("req_alliance_supremacy_war_group_alliance_rank")
def h_all_group_rank(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = _state(st)
        rows, rank, self_row = _group_alliance_rows(st, sw)
    return ok(code=0, list_data=rows, self_rank=rank, self_rank_data=self_row)


@_start("req_alliance_supremacy_war_power_strike_score")
def h_all_power_strike(srv, conn, req):
    st = srv.state
    ensure_state(st)
    with st.lock:
        sw = _state(st)
        ps = _power_strike(sw)
        scores = [{"uid": u, "score": _int(v)}
                  for u, v in sorted(ps.items(), key=lambda kv: (-_int(kv[1]), kv[0]))]
    return ok(code=0, scores=scores)


@_start("req_alliance_supremacy_war_get_points")
def h_all_get_points(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        info = _points_info(st, sw)
    return ok(code=0, info=info)


@_start("req_alliance_supremacy_war_get_points_rank")
def h_all_points_rank(srv, conn, req):
    req = req or {}
    start = max(1, _int(req.get("start"), 1))
    count = max(1, min(100, _int(req.get("count"), 20)))
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        scores = _member_scores(st, sw)
        info = _points_info(st, sw)
    cells = [{"uid": u, "points": p} for u, p in scores[start - 1:start - 1 + count]]
    return ok(code=0, list=cells, info=info)


@_start("req_alliance_supremacy_war_get_alliance_points_rank")
def h_all_alliance_rank(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = _state(st)
        rows, rank, self_row = _alliance_points_rows(sw)
    return ok(code=0, list_data=rows, self_rank=rank, self_rank_data=self_row)


@_start("req_alliance_supremacy_war_get_members_points_rank")
def h_all_members_rank(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        st.save()
        scores = _member_scores(st, sw)
        info = _points_info(st, sw)
    return ok(code=0, score_map=[{"k": u, "v": p} for u, p in scores], info=info)


@_start("req_alliance_supremacy_war_get_alliance_points")
def h_all_alliance_points(srv, conn, req):
    with srv.state.lock:
        sw = _state(srv.state)
        rank = _alliance_rank(sw)
    return ok(code=0, rank=rank)


@_start("req_alliance_supremacy_war_get_per_point_rewards")
def h_all_per_point(srv, conn, req):
    req = req or {}
    grade = _int(req.get("grade"))
    claim_all = bool(req.get("all"))
    rows = sorted((config().get("point_reward") or []), key=lambda r: _int(r.get("index")))
    by_idx = {_int(r.get("index")): r for r in rows}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        claimed = sorted(set(_int(x) for x in (sw.get("task_claimed") or [])))
        pts = _int(sw.get("points"))
        if claim_all:
            targets = [r for r in rows
                       if _int(r.get("index")) not in claimed and _int(r.get("points")) <= pts
                       and r.get("reward")]
        else:
            r = by_idx.get(grade)
            targets = [r] if (r is not None and _int(r.get("index")) not in claimed
                              and _int(r.get("points")) <= pts and r.get("reward")) else []
        if not targets:
            return ok(code=E_COND)
        before_n = len(claimed)
        rewards = {}
        for r in targets:
            out, res_add, bag_add = _reward_grant(st, r.get("reward"), "supremacy_war_per_point_reward")
            pushes += _grant_pushes(res_add, bag_add)
            for e in out:
                rewards[_int(e["k"])] = rewards.get(_int(e["k"]), 0) + _int(e["v"])
            claimed.append(_int(r.get("index")))
        sw["task_claimed"] = sorted(set(claimed))
        sw["points_claimed"] = list(sw["task_claimed"])
        st.save()
        st.audit("supremacy_war_per_point_reward", category="supremacy",
                 before={"points": pts, "claimed": before_n},
                 after={"claimed": len(sw["task_claimed"]), "rewards": rewards},
                 detail={"grades": [_int(r.get("index")) for r in targets],
                         "all": claim_all, "ts": now})
        claimed_out = list(sw["task_claimed"])
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0,
              point_reward_map=[{"k": i, "v": True} for i in claimed_out],
              rewards=[{"id": i, "count": c} for i, c in rewards.items()])


# --- spectator protos (read-only views of the same war state) ---------------

@_start("req_spectator_supremacy_war_enter")
def h_spec_enter(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["watch_count"] = _int(sw.get("watch_count"), 0) + 1
        st.save()
        cs = _int(sw.get("cycle_start"), cycle_start_for(now, st.data))
        begin = cs + PREP_END
        over = cs + BATTLE_END
    return ok(code=0, begin_time=begin, over_time=over)


@_start("req_spectator_supremacy_war_map_info")
def h_spec_map(srv, conn, req):
    return ok(code=0)


@_start("req_spectator_supremacy_war_control_list")
def h_spec_control(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        cells = []
        for o in (sw.get("occupied") or {}).values():
            cells.append({"idx": _int(o.get("index")),
                          "cell": {"atk": {"abbr": "MOCK", "name": "Chief", "monster_id": 0,
                                           "aid": MOCK_AID, "kid": live_state.WORLD_KID},
                                   "def": {"abbr": "ENMY", "name": "Guard", "monster_id": 0,
                                           "aid": 9001, "kid": live_state.WORLD_KID},
                                   "res": 1, "time": _int(o.get("ts"))}})
    return ok(code=0, list=cells)


@_start("req_spectator_supremacy_war_fort_rank_watch", "req_spectator_supremacy_war_fort_rank_rsp")
def h_spec_fort(srv, conn, req):
    return ok(code=0)


@_start("req_spectator_supremacy_war_exit")
def h_spec_exit(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["watch_count"] = max(0, _int(sw.get("watch_count"), 0) - 1)
        st.save()
    return ok(code=0)


@_start("req_spectator_supremacy_war_get_guard_info")
def h_spec_guard(srv, conn, req):
    rows = [{"id": _int(o.get("index")), "aid": MOCK_AID}
            for o in (config().get("fixed_obj") or []) if _int(o.get("index")) > 0]
    return ok(code=0, guard_infos=rows)


@_start("req_spectator_supremacy_war_watch_count")
def h_spec_watch_count(srv, conn, req):
    gids = [_int(x) for x in ((req or {}).get("group_ids") or []) if _int(x) > 0]
    st = srv.state
    with st.lock:
        sw = _state(st)
        season = _int(sw.get("season"), 1)
        if not gids:
            gids = [_int(sw.get("group"), 1)]
        rows = [{"group_id": g, "watch_count": 5 + (_h(season, g, "watch") % 30)
                 + _int(sw.get("watch_count"), 0)} for g in gids]
    return ok(code=0, map_watch_count=rows)


# pure state reads: code 0 with empty payloads (read-only views)
def _read_ok(srv, conn, req):
    return ok(code=0)


for _p in ("req_supremacy_war_map_info",
           "req_supremacy_war_extra_alliance_situation_info",
           "req_supremacy_war_march_detail_4_player_situation",
           "req_supremacy_war_defense_march_detail_4_alliance_situation",
           "req_supremacy_war_march_detail_4_recon_situation",
           "req_supremacy_war_fort_defense_watch", "req_supremacy_war_fort_rank_watch",
           "req_supremacy_war_watch_alliance_skill", "req_supremacy_war_rsp_watch_alliance_skill",
           "req_supremacy_war_fort_defense_rsp", "req_supremacy_war_gift_record",
           "req_supremacy_war_feast_list", "req_supremacy_war_feast_tables",
           "req_supremacy_war_feast_table_satiated_info", "req_supremacy_war_feast_player_records",
           "req_supremacy_war_guess_info"):
    features.handler(_p)(_read_ok)


@_start("req_supremacy_war_task_reward")
def h_task_reward(srv, conn, req):
    req = req or {}
    tid = _int(req.get("task_id", req.get("id")))
    rows = config().get("point_reward") or []
    row = next((r for r in rows if _int(r.get("index")) == tid), None)
    if row is None:
        row = next((r for r in rows if _int(r.get("points")) == tid), None)
    if row is None or not row.get("reward"):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        claimed = [_int(x) for x in (sw.get("task_claimed") or [])]
        if _int(row.get("index")) in claimed:
            return ok(code=E_COND)
        if _int(sw.get("points")) < _int(row.get("points")):
            return ok(code=E_COND)
        out, res_add, bag_add = _reward_grant(st, row.get("reward"), "supremacy_war_task_reward")
        claimed.append(_int(row.get("index")))
        sw["task_claimed"] = sorted(set(claimed))
        sw["points_claimed"] = list(sw["task_claimed"])
        st.save()
        st.audit("supremacy_war_task_reward", category="supremacy",
                 before={"task_index": _int(row.get("index")), "points": _int(sw.get("points")), "claimed": len(claimed) - 1},
                 after={"claimed": len(claimed)},
                 detail={"need_points": _int(row.get("points")), "reward": out, "season": _int(sw.get("season")), "ts": now})
    _emit(srv, conn, _grant_pushes(res_add, bag_add))
    return ok(code=0)


@_start("req_supremacy_war_prepare_show_info")
def h_prepare_show(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = _state(st)
        score = _int(sw.get("prepare_score"), 0)
        _update_prep_buff(st, sw, _now())
        st.save()
        rows = [{"stage": 1, "score": score, "player_score": score},
                {"stage": 2, "score": score, "player_score": score}]
    return ok(code=0, alliance=rows)


@_start("req_supremacy_war_prepare_get_box_reward")
def h_prepare_box(srv, conn, req):
    stage = (config().get("pre_stage") or {}).get("10002") or {}
    reward = stage.get("person_reward") or []
    need = stage.get("person_need_show") or [0, 0]
    need_res, need_cnt = _int(need[0]), _int(need[1])
    if not reward:
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        season = _int(sw.get("season"), 1)
        if _int(sw.get("prepare_claimed_season"), 0) == season:
            return ok(code=E_COND)
        have = st.res(need_res) if need_res > 0 else 0
        if have < need_cnt:
            return ok(code=E_COND)
        out, res_add, bag_add = _reward_grant(st, reward, "supremacy_war_prepare_reward")
        sw["prepare_claimed_season"] = season
        sw["prepare_score"] = _int(sw.get("prepare_score"), 0) + PREP_BOX_POINTS
        buff = _update_prep_buff(st, sw, now)
        st.save()
        st.audit("supremacy_war_prepare_reward", category="supremacy",
                 before={"season": season, "claimed": False, "need_res": need_res, "have": have,
                         "prepare_score": _int(sw.get("prepare_score"), 0) - PREP_BOX_POINTS},
                 after={"season": season, "claimed": True, "prepare_score": sw["prepare_score"],
                        "buff_level": buff["level"]},
                 detail={"need": need_cnt, "reward": out, "box_points": PREP_BOX_POINTS,
                         "prep_buff": buff, "ts": now})
    _emit(srv, conn, _grant_pushes(res_add, bag_add))
    return ok(code=0, reward=[{"id": _int(x["k"]), "count": _int(x["v"])} for x in out], count=1)


@_start("req_supremacy_war_get_president_reward")
def h_president_reward(srv, conn, req):
    reward = config().get("president_reward") or []
    if not reward:
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        season = _int(sw.get("season"), 1)
        offices = sw.get("offices") or {}
        pres = _int(offices.get("1"), MOCK_UID) if offices else MOCK_UID
        if pres != MOCK_UID:
            return ok(code=E_COND)
        if _int(sw.get("president_claimed_season"), 0) == season:
            return ok(code=E_COND)
        out, res_add, bag_add = _reward_grant(st, reward, "supremacy_war_president_reward")
        sw["president_claimed_season"] = season
        st.save()
        st.audit("supremacy_war_president_reward", category="supremacy",
                 before={"season": season, "claimed": False}, after={"season": season, "claimed": True},
                 detail={"president_uid": pres, "reward": out, "ts": now})
    _emit(srv, conn, _grant_pushes(res_add, bag_add))
    return ok(code=0)


@_start("req_supremacy_war_control_list")
def h_control_list(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        if _natural_engine(st):
            rows = _control_battle_cells(st, sw)
        else:
            rows = [{"type": _int(o.get("type")), "x": _int(o.get("x")), "y": _int(o.get("y")),
                     "index": _int(o.get("index")), "march_id": _int(o.get("march_id"))}
                    for o in (sw.get("occupied") or {}).values()]
        clock = _battle_clock(sw, now)
        sim = _sim(sw)
        extra = {"battle_time": _int(clock["t"]), "round": _int(clock["round"]),
                 "round_phase": str(clock["phase"]), "capital_open": bool(clock["capital_open"]),
                 "rounds_done": _int(sim.get("rounds_done")),
                 "capital_hold_sec": _int(sim.get("capital_hold_sec"))}
    return ok(code=0, list=rows, **extra)

@_start("req_supremacy_war_extra_situation_info")
def h_situation(srv, conn, req):
    st = srv.state
    now = _now()
    num = max(1, min(50, _int((req or {}).get("num"), 20)))
    with st.lock:
        sw = _state(st)
        _accrue(st, sw, now)
        marches = sorted((sw.get("marches") or {}).values(),
                         key=lambda m: _int(m.get("endtime"), 0))[:num]
        rows = [{"id": _int(m.get("id")), "march": m, "lv": 30, "power": 100000}
                for m in marches if isinstance(m, dict)]
        st.save()
        pts = _int(sw.get("points"))
        ally_pts = _int(sw.get("alliance_points"))
        cryst = _int(sw.get("crystal"))
        occ = len(sw.get("occupied") or {})
        clock = _battle_clock(sw, now)
        sim = _sim(sw)
        buffs = [{"skill_id": _int(b.get("skill_id")), "end": _int(b.get("end")),
                  "buff_id": list(b.get("buff_id") or [])} for b in _sync_buffs(sw, now)]
        extra = {"battle_time": _int(clock["t"]), "round": _int(clock["round"]),
                 "round_phase": str(clock["phase"]), "capital_open": bool(clock["capital_open"]),
                 "rounds_done": _int(sim.get("rounds_done")),
                 "spire_points": _int(sim.get("spire_points")),
                 "capital_points": _int(sim.get("capital_points")),
                 "capital_hold_sec": _int(sim.get("capital_hold_sec")),
                 "buffs": buffs, "wounded": _int(sw.get("wounded"), 0)}
    return ok(code=0, points=pts, crystal=cryst, occupied=occ, alliance_points=ally_pts,
              marches=rows, **extra)

def _deny(srv, conn, req):
    return ok(code=E_COND)


# free-reward / unmodeled action endpoints: explicitly denied (3503)
# ---------------------------------------------------------------------------
# Supremacy guess (activity 2931001), store free gift (2930001),
# king gift (send_gift/gift_record), feast (2934001).
# Config: supremacy_config.json["guess"|"store"|"feast"|"king_gifts"].
# ---------------------------------------------------------------------------

def _pairs_list(v) -> list:
    out = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, dict):
                out.append((_int(x.get("k", k)), _int(x.get("v", 0))))
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                out.append((_int(x[0]), _int(x[1])))
            else:
                out.append((_int(k), _int(x)))
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict):
                out.append((_int(x.get("k", x.get("id", 0))), _int(x.get("v", x.get("count", 0)))))
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                out.append((_int(x[0]), _int(x[1])))
    return [(a, b) for a, b in out if a > 0]


def _pairs_kv(pairs) -> list:
    return [{"k": int(a), "v": int(b)} for a, b in (pairs or [])]


def _pairs_merge(dst: dict, pairs) -> None:
    for iid, cnt in pairs or []:
        iid, cnt = int(iid), int(cnt)
        if iid > 0 and cnt > 0:
            dst[str(iid)] = _int(dst.get(str(iid))) + cnt


def _pairs_flat(d: dict) -> list:
    return [[int(k), _int(v)] for k, v in sorted(d.items(), key=lambda kv: int(kv[0])) if _int(v) > 0]


def _default_guess_state() -> dict:
    return {"supports": {}, "choose": {}, "settled": False, "settled_season": None,
            "result": None, "rank_points": 0, "rounds": 0}


def _default_feast_state() -> dict:
    return {"activity_id": 2934001, "serial_no": 1, "open_ts": 0, "time": 0, "reserve_time": 0,
            "tables": [], "next_table_id": 1, "satiated": {}, "records": [],
            "rewards": {}, "unread": False, "sys_sent": 0, "manual_tables": 0,
            "manual_points": [], "buy_count": {}, "gift_group_idx": 0}


def _guess(sw: dict) -> dict:
    g = sw.get("guess")
    if not isinstance(g, dict):
        g = _default_guess_state()
        sw["guess"] = g
    for k, v in _default_guess_state().items():
        if k not in g or (k in ("supports", "choose") and not isinstance(g.get(k), dict)):
            g[k] = v
    return g


def _feast(sw: dict) -> dict:
    f = sw.get("feast")
    if not isinstance(f, dict):
        f = _default_feast_state()
        sw["feast"] = f
    for k, v in _default_feast_state().items():
        if k not in f or (k in ("tables", "records", "manual_points") and not isinstance(f.get(k), list)) \
                or (k in ("satiated", "rewards", "buy_count") and not isinstance(f.get(k), dict)):
            f[k] = copy.deepcopy(v)
    return f


def _gifts(sw: dict) -> dict:
    g = sw.get("gifts")
    if not isinstance(g, dict):
        g = {"records": [], "next_id": 1, "sent": {}}
        sw["gifts"] = g
    g.setdefault("records", [])
    g.setdefault("next_id", 1)
    g.setdefault("sent", {})
    return g


def _act_id_ok(req, expected: int) -> bool:
    rid = _int((req or {}).get("id"), 0)
    return rid in (0, int(expected))


def _guess_cfg() -> dict:
    return config().get("guess") or {}


def _feast_cfg() -> dict:
    return config().get("feast") or {}


def _store_cfg() -> dict:
    return config().get("store") or {}


def _guess_window(sw: dict) -> dict:
    cs = _int(sw.get("cycle_start"), 0)
    dur = [_int(x) for x in (_guess_cfg().get("duration") or [172800, 212400, 21600, 198000])]
    total = sum(dur) or CYCLE_SEC
    return {"start": cs, "end": cs + total, "dur": dur, "total": total}


def _guess_stage(sw: dict, now: int, info: dict | None = None) -> int:
    """Activity state: 1 Preview, 2 Guess1, 3 Guess2, 4 Fight, 5 Notice, 6 Finished."""
    w = _guess_window(sw)
    off = int(now) - w["start"]
    if off < 0:
        return 0
    if off >= w["total"]:
        if off == w["total"]:
            return 5
        return 6
    d = w["dur"]
    if off < d[0]:
        return 1
    if off < d[0] + d[1]:
        return 2
    if off < d[0] + d[1] + d[2]:
        return 3
    return 4


def _guess_alliances(st, sw: dict) -> list:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    try:
        own_power = int(live_state.compute_power(st.data))
    except Exception:  # noqa: BLE001
        own_power = 1000000
    season = _int(sw.get("season"), 1)
    own_aid = _int(a.get("aid"), MOCK_AID)
    rows = [{"aid": own_aid, "abbr": str(a.get("abbr") or "MOCK"), "flag": 1, "flag_bg": 1,
             "attend_num": len(_members(st)), "attend_power": own_power, "total_power": own_power}]
    for i in range(7):
        aid = 9101 + i
        rows.append({"aid": aid, "abbr": "RV%d" % (i + 1), "flag": 1 + (i % 5), "flag_bg": 1 + (i % 3),
                     "attend_num": 30 + (_h(season, aid, "ally_members") % 31),
                     "attend_power": 2000000 + (_h(season, aid, "ally_power") % 40000000),
                     "total_power": 5000000 + (_h(season, aid, "ally_total") % 90000000)})
    return rows


def _guess_counts(sw: dict, rows: list) -> dict:
    g = _guess(sw)
    season = _int(sw.get("season"), 1)
    sup = g.get("supports") or {}
    out = {}
    for row in rows:
        aid = row["aid"]
        base = 20 + (_h(season, aid, "guess_support") % 300)
        out[str(aid)] = base + (1 if str(aid) in sup else 0)
    return out


def _question_cfg(qid: int) -> dict:
    for q in (_guess_cfg().get("questions") or []):
        if _int(q.get("id")) == int(qid):
            return q
    return {}


def _question_counts(sw: dict, qid: int) -> list:
    g = _guess(sw)
    season = _int(sw.get("season"), 1)
    c1 = 30 + (_h(season, qid, "qc1") % 200)
    c2 = 30 + (_h(season, qid, "qc2") % 200)
    ch = (g.get("choose") or {}).get(str(qid))
    if isinstance(ch, dict):
        if _int(ch.get("option")) == 1:
            c1 += 1
        elif _int(ch.get("option")) == 2:
            c2 += 1
    return [c1, c2]


def _question_payload(sw: dict, qid: int, reveal: bool = False, answers: dict | None = None) -> dict:
    qt = _question_cfg(qid)
    c1, c2 = _question_counts(sw, qid)
    ans = 0
    extra = []
    if reveal:
        ans = _int((answers or {}).get(str(qid)), 0)
        extra = [str(_int(qt.get("condition"))), str(_int(qt.get("stat_type"))),
                 str(_int(qt.get("predict_type")))]
    return {"id": int(qid), "options": [{"k": 1, "v": c1}, {"k": 2, "v": c2}],
            "answer": ans, "extra": extra}


def _guess_result_info(sw: dict) -> dict | None:
    res = _guess(sw).get("result")
    return res if isinstance(res, dict) else None


def _guess_settle(st, sw: dict, now: int, answers: dict | None = None, winner_aid: int = 0,
                  cheat: bool = False, out: list | None = None) -> dict | None:
    """Settle the guess: reveal answers, compute the guess rank, grant the
    configured question rewards (right/wrong) once per season."""
    g = _guess(sw)
    season = _int(sw.get("season"), 1)
    if g.get("settled") and _int(g.get("settled_season"), 0) == season:
        return None
    sysc = _guess_cfg().get("sys") or {}
    right_pts = _int(sysc.get("right"), 10000)
    wrong_pts = _int(sysc.get("wrong"), 500)
    qs = _guess_cfg().get("questions") or []
    rows = _guess_alliances(st, sw)
    own_aid = _int(rows[0]["aid"], MOCK_AID) if rows else MOCK_AID
    ans = {}
    for q in qs:
        qid = _int(q.get("id"))
        if answers and str(qid) in answers:
            a = _int(answers[str(qid)])
        else:
            a = 1 + (_h(season, qid, "guess_ans") % 2)
        ans[str(qid)] = a if a in (1, 2) else 1
    if not winner_aid:
        aids = [r["aid"] for r in rows] or [own_aid]
        winner_aid = _int(aids[_h(season, "guess_winner") % len(aids)])
    if winner_aid not in [r["aid"] for r in rows]:
        winner_aid = own_aid
    king_uid = MOCK_UID if winner_aid == own_aid else 210000000 + (winner_aid % 100000)
    rank = []
    for r in rows:
        aid = r["aid"]
        if aid == winner_aid:
            t = 3600 + (_h(season, aid, "guess_occ") % 1800)
        else:
            t = _h(season, aid, "guess_occ") % 3600
        rank.append({"aid": aid, "time": t})
    rank.sort(key=lambda x: (-x["time"], x["aid"]))
    qpayload = [_question_payload(sw, _int(q.get("id")), True, ans) for q in qs]
    choose = g.get("choose") or {}
    correct = 0
    wrong = 0
    reward: dict = {}
    for q in qs:
        qid = _int(q.get("id"))
        ch = choose.get(str(qid))
        if not isinstance(ch, dict):
            continue
        if _int(ch.get("option")) == ans[str(qid)]:
            correct += 1
            _pairs_merge(reward, [[int(a), int(b)] for a, b in (q.get("reward") or [])])
        else:
            wrong += 1
    points = correct * right_pts + wrong * wrong_pts
    g["rank_points"] = _int(g.get("rank_points"), 0) + points
    g["rounds"] = _int(g.get("rounds"), 0) + 1
    result = {"king_uid": king_uid, "rank": rank, "question": qpayload}
    g["result"] = result
    g["settled"] = True
    g["settled_season"] = season
    reward_flat = _pairs_flat(reward)
    res_out, res_add, bag_add = _reward_grant(st, reward_flat, "supremacy_war_guess_answer_reward")         if reward_flat else ([], [], [])
    pushes = out if out is not None else []
    pushes += _grant_pushes(res_add, bag_add)
    pushes.append(("notify_supremacy_war_guess_result", {"info": result}))
    st.audit("supremacy_war_guess_settle", category="supremacy",
             before={"season": season, "settled": False, "choices": len(choose)},
             after={"season": season, "settled": True, "winner_aid": winner_aid,
                    "king_uid": king_uid, "answers": ans, "correct": correct, "wrong": wrong,
                    "points": points, "reward": res_out},
             detail={"cheat": bool(cheat), "right_pts": right_pts, "wrong_pts": wrong_pts,
                     "reward_granted": res_out, "estimated": not cheat, "ts": int(now)})
    return result


def _guess_advance(st, sw: dict, now: int, out: list | None = None) -> bool:
    """Auto-settle the guess when the activity stage reaches Finished (6)."""
    if not sw.get("season"):
        return False
    g = _guess(sw)
    stage = _guess_stage(sw, now)
    if stage >= 6 and not (g.get("settled") and _int(g.get("settled_season"), 0) == _int(sw.get("season"), 1)):
        return _guess_settle(st, sw, now, None, 0, False, out) is not None
    return False


@_start("req_supremacy_war_guess_info")
def h_guess_info(srv, conn, req):
    req = req or {}
    if not _act_id_ok(req, 2931001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _guess_advance(st, sw, now, pushes)
        g = _guess(sw)
        rows = _guess_alliances(st, sw)
        counts = _guess_counts(sw, rows)
        alliances = [dict(r, num=_int(counts.get(str(r["aid"])))) for r in rows]
        settled = bool(g.get("settled") and _int(g.get("settled_season"), 0) == _int(sw.get("season"), 1))
        res = g.get("result") if settled else None
        answers = {}
        if settled and isinstance(res, dict):
            answers = {str(_int(q.get("id"))): _int(q.get("answer")) for q in (res.get("question") or [])}
        qinfo = [_question_payload(sw, _int(q.get("id")), settled, answers)
                 for q in (_guess_cfg().get("questions") or [])]
        st.save()
    return ok(code=0, alliance_info=alliances, question_info=qinfo)


@_start("req_supremacy_war_guess_alliance")
def h_guess_alliance(srv, conn, req):
    req = req or {}
    aid = _int(req.get("aid"))
    typ = _int(req.get("type"))
    now = _now()
    st = srv.state
    pushes = []
    if aid <= 0 or typ not in (1, 2) or not _act_id_ok(req, 2931001):
        return ok(code=E_COND)
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        _guess_advance(st, sw, now, pushes)
        stage = _guess_stage(sw, now)
        g = _guess(sw)
        rows = _guess_alliances(st, sw)
        valid = {r["aid"] for r in rows}
        settled = bool(g.get("settled") and _int(g.get("settled_season"), 0) == _int(sw.get("season"), 1))
        if settled or stage not in (2, 3) or aid not in valid:
            return ok(code=E_COND)
        sysc = _guess_cfg().get("sys") or {}
        sup = g.setdefault("supports", {})
        key = str(aid)
        if typ == 1:
            if key in sup:
                return ok(code=E_COND)
            if len(sup) >= _int(sysc.get("support_max"), 3):
                return ok(code=E_COND)
            cost_item = _int(sysc.get("cost_item"), 620191)
            cost_num = _int(sysc.get("cost_num"), 1000)
            if st.item_count(cost_item) < cost_num:
                return ok(code=E_ITEM)
            st.add_item(cost_item, -cost_num)
            pushes.append(("notify_backpack_update",
                           {"type": "del", "data": [{"id": cost_item, "count": cost_num}]}))
            sup[key] = {"aid": aid, "ts": now}
            st.save()
            st.audit("supremacy_war_guess_support", category="supremacy",
                     before={"supports": len(sup) - 1}, after={"supports": len(sup), "aid": aid},
                     detail={"cost_item": cost_item, "cost_num": cost_num, "ts": now})
        else:
            cur = sup.get(key)
            if not isinstance(cur, dict):
                return ok(code=E_COND)
            if now - _int(cur.get("ts"), 0) < _int(sysc.get("guess_interval"), 300):
                return ok(code=E_COND)
            sup.pop(key, None)
            st.save()
            st.audit("supremacy_war_guess_unsupport", category="supremacy",
                     before={"supports": len(sup) + 1, "aid": aid},
                     after={"supports": len(sup)}, detail={"ts": now})
        counts = _guess_counts(sw, rows)
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, alliance_info=[{"aid": r["aid"], "num": _int(counts.get(str(r["aid"])))}
                                     for r in rows])


@_start("req_supremacy_war_guess_question")
def h_guess_question(srv, conn, req):
    req = req or {}
    qid = _int(req.get("qid"))
    choose = _int(req.get("choose"))
    typ = _int(req.get("type"))
    now = _now()
    st = srv.state
    if qid <= 0 or typ not in (1, 2) or not _question_cfg(qid) or not _act_id_ok(req, 2931001):
        return ok(code=E_COND)
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _guess_advance(st, sw, now, pushes)
        stage = _guess_stage(sw, now)
        g = _guess(sw)
        if bool(g.get("settled") and _int(g.get("settled_season"), 0) == _int(sw.get("season"), 1)):
            return ok(code=E_COND)
        if stage not in (2, 3) or stage >= 6:
            return ok(code=E_COND)
        ch = g.setdefault("choose", {})
        key = str(qid)
        cur = ch.get(key)
        interval = _int((_guess_cfg().get("sys") or {}).get("guess_interval"), 300)
        if typ == 1:
            if choose not in (1, 2):
                return ok(code=E_COND)
            if isinstance(cur, dict) and now - _int(cur.get("ts"), 0) < interval:
                return ok(code=E_COND)
            before_opt = _int(cur.get("option")) if isinstance(cur, dict) else 0
            ch[key] = {"id": qid, "option": choose, "ts": now}
            st.save()
            st.audit("supremacy_war_guess_choose", category="supremacy",
                     before={"qid": qid, "option": before_opt},
                     after={"qid": qid, "option": choose},
                     detail={"ts": now})
        else:
            if not isinstance(cur, dict):
                return ok(code=E_COND)
            if now - _int(cur.get("ts"), 0) < interval:
                return ok(code=E_COND)
            ch.pop(key, None)
            st.save()
            st.audit("supremacy_war_guess_reset", category="supremacy",
                     before={"qid": qid, "option": _int(cur.get("option"))},
                     after={"qid": qid, "option": 0}, detail={"ts": now})
    return ok(code=0)


@_start("req_supremacy_war_guess_cheat_reward")
def h_guess_cheat_reward(srv, conn, req):
    req = req or {}
    if not _act_id_ok(req, 2931001):
        return ok(code=E_COND)
    ans_obj = req.get("answer") if isinstance(req.get("answer"), dict) else {}
    winner_aid = _int(ans_obj.get("aid"), 0)
    answers = {str(a): _int(b) for a, b in _pairs_list(ans_obj.get("answer") or [])}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        g = _guess(sw)
        if g.get("settled") and _int(g.get("settled_season"), 0) == _int(sw.get("season"), 1):
            return ok(code=E_ALREADY)
        res = _guess_settle(st, sw, now, answers, winner_aid, True, pushes)
        if res is None:
            return ok(code=E_ALREADY)
        st.save()
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


# --- Supremacy store: once-per-day free gift (config 2930001) ---------------

def _same_local_day(a: int, b: int) -> bool:
    return time.strftime("%Y%m%d", time.localtime(int(a))) == time.strftime("%Y%m%d", time.localtime(int(b)))


@_start("req_supremacy_war_shop_get_free_gift")
def h_shop_free_gift(srv, conn, req):
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        shop = _store_cfg().get("giftshop") or {}
        aid = _int(shop.get("aid"), 2930001)
        if not _act_id_ok(req, aid):
            return ok(code=E_COND)
        last = _int(sw.get("shop_free_ts"), 0)
        if last and _same_local_day(last, now):
            return ok(code=E_COND)
        free = [[int(a), int(b)] for a, b in (shop.get("free") or [])]
        if not free:
            return ok(code=E_COND)
        out, res_add, bag_add = _reward_grant(st, free, "supremacy_war_shop_free_gift")
        sw["shop_free_ts"] = now
        st.save()
        st.audit("supremacy_war_shop_free_gift", category="supremacy",
                 before={"last_get_free_gift_ts": last},
                 after={"last_get_free_gift_ts": now, "activity_id": aid},
                 detail={"reward": out, "shop_id": _int(shop.get("shop_id")), "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, last_get_free_gift_ts=now)


# --- Supremacy king gift (send_gift / gift_record) --------------------------

def _is_king(sw: dict) -> bool:
    king = _int((sw.get("offices") or {}).get("1"), 0)
    return king in (0, MOCK_UID)


def _king_gift_cfg(gid: int) -> dict:
    for g in (config().get("king_gifts") or []):
        if _int(g.get("id")) == int(gid):
            return g
    return {}


@_start("req_supremacy_war_send_gift")
def h_send_gift(srv, conn, req):
    req = req or {}
    gid = _int(req.get("id"))
    uids = []
    for u in (req.get("uids") or []):
        u = _int(u)
        if u > 0 and u not in uids:
            uids.append(u)
    now = _now()
    st = srv.state
    pushes = []
    if gid <= 0 or not uids:
        return ok(code=E_COND)
    gift = _king_gift_cfg(gid)
    if not gift or not gift.get("reward"):
        return ok(code=E_COND)
    members = set(_members(st))
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        if not _is_king(sw):
            return ok(code=E_COND)
        gs = _gifts(sw)
        sent = gs.setdefault("sent", {})
        before_cnt = _int(sent.get(str(gid)), 0)
        cap = _int(gift.get("num"), 0)
        fails = []
        ok_uids = []
        for u in uids:
            if u not in members:
                fails.append({"uid": u, "code": E_COND})
            elif before_cnt + len(ok_uids) >= cap:
                fails.append({"uid": u, "code": E_COND})
            else:
                ok_uids.append(u)
        if not ok_uids:
            return ok(code=E_COND, fails=fails)
        sent[str(gid)] = before_cnt + len(ok_uids)
        a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
        reward_pairs = [[int(x), int(y)] for x, y in (gift.get("reward") or [])]
        self_grant = MOCK_UID in ok_uids
        out, res_add, bag_add = _reward_grant(st, reward_pairs, "supremacy_war_king_gift")             if self_grant else ([], [], [])
        recs = gs.setdefault("records", [])
        for u in ok_uids:
            rid = _int(gs.get("next_id"), 1)
            gs["next_id"] = rid + 1
            mem = next((m for m in (a.get("members") or []) if _int(m.get("uid")) == u), {})
            recs.append({"id": rid, "abbr": str(a.get("abbr") or "MOCK"),
                         "nick_name": "Chief", "kid": live_state.WORLD_KID, "time": now,
                         "gift_id": gid,
                         "target": {"abbr": str(a.get("abbr") or "MOCK"),
                                    "nick_name": str(mem.get("name") or "Ally"),
                                    "kid": live_state.WORLD_KID, "uid": u}})
        st.save()
        st.audit("supremacy_war_send_gift", category="supremacy",
                 before={"gift_id": gid, "sent": before_cnt},
                 after={"gift_id": gid, "sent": sent[str(gid)], "uids": ok_uids},
                 detail={"fails": fails, "self_grant": self_grant, "reward": out,
                         "cap": cap, "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, fails=fails)


@_start("req_supremacy_war_gift_record")
def h_gift_record(srv, conn, req):
    req = req or {}
    idx = max(0, _int(req.get("idx"), 0))
    size = _int(req.get("size"), 0)
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, _now())
        recs = list(_gifts(sw).get("records") or [])
    # newest first; idx is a page start index (0-based)
    recs = list(reversed(recs))
    if size > 0:
        recs = recs[idx:idx + size]
    else:
        recs = recs[idx:]
    cells = []
    for r in recs:
        t = r.get("target") or {}
        cells.append({"id": _int(r.get("id")), "abbr": str(r.get("abbr") or ""),
                      "nickName": str(r.get("nick_name") or ""), "kid": _int(r.get("kid")),
                      "time": _int(r.get("time")), "gift_id": _int(r.get("gift_id")),
                      "target": {"abbr": str(t.get("abbr") or ""),
                                 "nickName": str(t.get("nick_name") or ""),
                                 "kid": _int(t.get("kid"))}})
    return ok(code=0, record=cells)


# --- Supremacy feast (activity 2934001) -------------------------------------

def _feast_window(sw: dict) -> dict:
    cs = _int(sw.get("cycle_start"), 0)
    f = _feast_cfg()
    dur = [_int(x) for x in (f.get("duration") or [108000, 90000, 0])]
    total = sum(dur) or 198000
    end = cs + CYCLE_SEC
    start = end - total
    stage_ts = [start]
    acc = start
    for d in dur:
        acc += d
        stage_ts.append(acc)
    return {"start": start, "end": end, "dur": dur, "total": total, "stage_ts": stage_ts}


def _meal_reward(meal_id: int) -> list:
    for b in (_feast_cfg().get("board") or []):
        if _int(b.get("meal_id")) == int(meal_id):
            return [[int(a), int(b2)] for a, b2 in (b.get("luck_reward") or [])]
    return []


def _feast_point() -> dict:
    coord = (_feast_cfg().get("config") or {}).get("feast_coordinate") or [584, 571]
    return {"x": _int(coord[0]), "y": _int(coord[1])}


def _pick_member(st, salt: int) -> int:
    mem = [u for u in _members(st) if u != MOCK_UID] or [MOCK_UID]
    return mem[_h(salt, "sitter") % len(mem)]


def _feast_activity_payload(sw: dict, now: int) -> dict:
    f = _feast(sw)
    win = _feast_window(sw)
    return {"id": _int(f.get("activity_id"), 2934001),
            "stage_ts": [int(x) for x in win["stage_ts"]],
            "serial_no": _int(sw.get("season"), 1),
            "buy_count": [], "gift_group_idx": _int(f.get("gift_group_idx"), 0),
            "unread_record": bool(f.get("unread"))}


def _feast_kingdom_payload(sw: dict, now: int) -> dict:
    f = _feast(sw)
    king = _int((sw.get("offices") or {}).get("1"), 0) or MOCK_UID
    return {"id": _int(f.get("activity_id"), 2934001),
            "feast": {"id": _int(f.get("activity_id"), 2934001), "time": _int(f.get("time")),
                      "uid": king, "point": _feast_point()}}


def _feast_advance(st, sw: dict, now: int, out: list | None = None) -> bool:
    """Emit config `system_board` tables/meals at their send_time offsets
    while the feast is open (max sustain_time)."""
    f = _feast(sw)
    open_ts = _int(f.get("open_ts"), 0)
    if open_ts <= 0 or int(now) < open_ts:
        return False
    win = _feast_window(sw)
    sustain = _int((_feast_cfg().get("config") or {}).get("sustain_time"), 3600)
    elapsed = min(int(now) - open_ts, sustain)
    board = _feast_cfg().get("system_board") or []
    new_tables = []
    changed = False
    sent = _int(f.get("sys_sent"), 0)
    while sent < len(board) and _int(board[sent].get("send_time"), 0) <= elapsed:
        entry = board[sent]
        sent += 1
        changed = True
        for meal_id, cnt in (entry.get("build") or []):
            for _ in range(_int(cnt)):
                tid = _int(f.get("next_table_id"), 1)
                f["next_table_id"] = tid + 1
                t = {"uid": 0, "table_id": tid, "meal_id": _int(meal_id)}
                f.setdefault("tables", []).append(t)
                new_tables.append(t)
                sitter = _pick_member(st, tid)
                rw = _meal_reward(_int(meal_id))
                f.setdefault("satiated", {}).setdefault(str(tid), {})[str(sitter)] = {
                    "time": int(now), "reward": rw}
                f.setdefault("records", []).append({"meal_id": _int(meal_id), "uid": 0,
                                                    "time": int(now), "reward": rw})
    if sent != _int(f.get("sys_sent"), 0):
        f["sys_sent"] = sent
        changed = True
    if new_tables and out is not None:
        out.append(("notify_supremacy_war_feast_add_table",
                    {"id": _int(f.get("activity_id"), 2934001), "tables": new_tables, "giftid": 0}))
    return changed


@_start("req_supremacy_war_feast_open")
def h_feast_open(srv, conn, req):
    req = req or {}
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        f = _feast(sw)
        if not _is_king(sw):
            return ok(code=E_COND)
        if _int(f.get("open_ts"), 0) > 0:
            return ok(code=E_ALREADY)
        f["open_ts"] = now
        f["time"] = now
        f["activity_id"] = _int((_feast_cfg().get("config") or {}).get("activity_id"), 2934001)
        _feast_advance(st, sw, now, pushes)
        st.save()
        st.audit("supremacy_war_feast_open", category="supremacy",
                 before={"open_ts": 0, "time": 0},
                 after={"open_ts": now, "time": now, "activity_id": f["activity_id"]},
                 detail={"ts": now})
        pushes.append(("notify_supremacy_war_feast_init", {"activity": _feast_activity_payload(sw, now)}))
        pushes.append(("notify_supremacy_war_feast_kingdom", _feast_kingdom_payload(sw, now)))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


@_start("req_supremacy_war_feast_reserve")
def h_feast_reserve(srv, conn, req):
    req = req or {}
    tm = _int(req.get("time"), 0)
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        f = _feast(sw)
        if not _is_king(sw):
            return ok(code=E_COND)
        win = _feast_window(sw)
        before = {"reserve_time": _int(f.get("reserve_time")), "time": _int(f.get("time"))}
        if tm == 0:
            f["reserve_time"] = 0
            if _int(f.get("open_ts"), 0) <= 0:
                f["time"] = 0
        else:
            if tm <= now or tm > win["end"] or _int(f.get("open_ts"), 0) > 0:
                return ok(code=E_COND)
            f["reserve_time"] = tm
            f["time"] = tm
        st.save()
        st.audit("supremacy_war_feast_reserve", category="supremacy",
                 before=before, after={"reserve_time": _int(f.get("reserve_time")),
                                       "time": _int(f.get("time"))},
                 detail={"ts": now})
        pushes.append(("notify_supremacy_war_feast_kingdom", _feast_kingdom_payload(sw, now)))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def _sim_feast_tables(st, sw: dict, kid: int, now: int) -> list:
    """Deterministic simulated kingdom feast tables (rival kingdoms)."""
    win = _feast_window(sw)
    period = max(1, win["total"] or 198000)
    season = _int(sw.get("season"), 1)
    open_t = win["start"] + (_h(season, kid, "feast_open") % 6) * 3600
    if now < open_t:
        return []
    elapsed = min(now - open_t, 3600)
    system_board = _feast_cfg().get("system_board") or []
    out = []
    tid = 1
    for entry in system_board:
        if _int(entry.get("send_time"), 0) > elapsed:
            break
        for meal_id, cnt in (entry.get("build") or []):
            for _ in range(_int(cnt)):
                out.append({"uid": 0, "table_id": tid, "meal_id": _int(meal_id)})
                tid += 1
    return out


@_start("req_supremacy_war_feast_list")
def h_feast_list(srv, conn, req):
    req = req or {}
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _feast_advance(st, sw, now, pushes)
        f = _feast(sw)
        win = _feast_window(sw)
        aid = _int((_feast_cfg().get("config") or {}).get("activity_id"), 2934001)
        king = _int((sw.get("offices") or {}).get("1"), 0) or MOCK_UID
        grp = _int(sw.get("group"), 1)
        season = _int(sw.get("season"), 1)
        feasts = []
        my_rank = _season_rank(sw)
        other_kid = 2001
        for r in range(1, 22):
            if r == my_rank:
                feasts.append({"kid": live_state.WORLD_KID, "uid": king, "id": aid,
                               "time": _int(f.get("time")), "group": grp})
            else:
                uid = 210000000 + ((season * 97 + other_kid * 13) % 90000)
                tm = win["start"] + (_h(season, other_kid, "feast_open") % 6) * 3600
                feasts.append({"kid": other_kid, "uid": uid, "id": aid, "time": tm, "group": grp})
                other_kid += 1
        st.save()
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, feasts=feasts)


@_start("req_supremacy_war_feast_tables")
def h_feast_tables(srv, conn, req):
    req = req or {}
    kid = _int(req.get("kid"), 0)
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _feast_advance(st, sw, now, pushes)
        f = _feast(sw)
        if kid in (0, live_state.WORLD_KID):
            tables = [dict(t) for t in (f.get("tables") or [])]
        else:
            tables = _sim_feast_tables(st, sw, kid, now)
        pt = _feast_point()
        st.save()
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, tables=tables, point=pt)


@_start("req_supremacy_war_feast_table_satiated_info")
def h_feast_satiated(srv, conn, req):
    req = req or {}
    kid = _int(req.get("kid"), 0)
    table_id = _int(req.get("table_id"), 0)
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _feast_advance(st, sw, now, pushes)
        f = _feast(sw)
        sustain = _int((_feast_cfg().get("config") or {}).get("sustain_time"), 3600)
        if kid in (0, live_state.WORLD_KID):
            if _int(f.get("open_ts"), 0) <= 0 or table_id <= 0:
                return ok(code=E_COND)
            if not any(_int(t.get("table_id")) == table_id for t in (f.get("tables") or [])):
                return ok(code=E_COND)
            over_time = _int(f.get("time"), 0) + sustain if _int(f.get("time"), 0) > 0 else 0
            sat = (f.get("satiated") or {}).get(str(table_id)) or {}
            rows = []
            for uid_s, v in sat.items():
                if isinstance(v, dict):
                    rows.append({"uid": _int(uid_s),
                                 "value": {"time": _int(v.get("time")),
                                           "reward": _pairs_kv(v.get("reward") or [])}})
        else:
            tables = _sim_feast_tables(st, sw, kid, now)
            if not any(_int(t.get("table_id")) == table_id for t in tables):
                return ok(code=E_COND)
            t = next(t for t in tables if _int(t.get("table_id")) == table_id)
            win = _feast_window(sw)
            open_t = win["start"] + (_h(_int(sw.get("season"), 1), kid, "feast_open") % 6) * 3600
            over_time = open_t + sustain
            sitter = _pick_member(st, kid * 100 + table_id)
            rows = [{"uid": sitter,
                     "value": {"time": open_t + _int(t.get("table_id")) * 30,
                               "reward": _pairs_kv(_meal_reward(_int(t.get("meal_id"))))}}]
        st.save()
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, over_time=over_time, satiated=rows)


@_start("req_supremacy_war_feast_player_records")
def h_feast_records(srv, conn, req):
    req = req or {}
    if not _act_id_ok(req, 2934001):
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        pushes = []
        _feast_advance(st, sw, now, pushes)
        f = _feast(sw)
        recs = []
        for r in (f.get("records") or []):
            recs.append({"meal_id": _int(r.get("meal_id")), "uid": _int(r.get("uid")),
                         "time": _int(r.get("time")),
                         "reward": _pairs_kv(r.get("reward") or [])})
        rewards = _pairs_kv(_pairs_flat(_pairs_dict(f.get("rewards"))))
        if f.get("unread"):
            f["unread"] = False
        st.save()
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, records=recs, rewards=rewards)


def _pairs_dict(d) -> dict:
    return dict(d) if isinstance(d, dict) else {}


# ---------------------------------------------------------------------------
# Supremacy battlefield actions: occupy captain / repatriate / recall /
# rally slaves / embassy help / city wall / watch / expressions / details.
# ---------------------------------------------------------------------------

SUP_EMBASSY_CAP = 10       # estimated help-march capacity of own city


def _sup_embassies(st, sw: dict, now: int) -> list:
    emb = sw.get("embassies")
    if not isinstance(emb, list):
        emb = []
        sw["embassies"] = emb
    if not sw.get("embassies_seeded"):
        nid = _int(sw.get("next_embassy"), 1)
        cp = st.city_point() if hasattr(st, "city_point") else {"x": 512, "y": 512}
        for u in [x for x in _members(st) if x != MOCK_UID][:2]:
            emb.append({"owner": _int(u), "id": nid, "uid": _int(u), "type": 5, "state": 2,
                        "starttime": int(now), "endtime": int(now), "aid": MOCK_AID,
                        "endpoint": {"x": _int(cp.get("x")), "y": _int(cp.get("y"))},
                        "target": MOCK_UID})
            nid += 1
        sw["next_embassy"] = nid
        sw["embassies_seeded"] = True
    return emb


def _sup_wall(sw: dict) -> dict:
    w = sw.get("wall")
    if not isinstance(w, dict):
        w = {"wound": 10000, "max_wound": 10000, "burn_start": 0, "burn_end": 0,
             "burn_speed": _int((config().get("config") or {}).get("burn_speed"), 533),
             "fix_cd": 0, "last_burn_ts": 0}
        sw["wall"] = w
    return w


def _wall_tick(st, sw: dict, now: int) -> bool:
    w = sw.get("wall")
    if not isinstance(w, dict) or _int(w.get("burn_end"), 0) <= 0:
        return False
    now = int(now)
    bstart = max(_int(w.get("burn_start"), now),
                 _int(w.get("last_burn_ts"), _int(w.get("burn_start"), now)))
    bend = min(now, _int(w.get("burn_end")))
    if bend > bstart:
        dmg = int(_int(w.get("burn_speed"), 533) * (bend - bstart) / 60.0)
        if dmg > 0:
            w["wound"] = max(0, _int(w.get("wound"), 10000) - dmg)
        w["last_burn_ts"] = bend
    if now >= _int(w.get("burn_end")):
        w["burn_start"] = 0
        w["burn_end"] = 0
        w["burn_speed"] = _int((config().get("config") or {}).get("burn_speed"), 533)
    return True


def _push_march_del_owner(srv, conn, mid: int, owner: int) -> None:
    push(srv, conn, "notify_world_march_del",
         {"id": int(mid), "owner": int(owner), "type": 0, "kid": live_state.WORLD_KID})


def _occ_at(sw: dict, x: int, y: int):
    for k, o in (sw.get("occupied") or {}).items():
        if isinstance(o, dict) and _int(o.get("x")) == int(x) and _int(o.get("y")) == int(y):
            return k, o
    return None, None


def _active_buff_map(sw: dict, now: int) -> list:
    out = []
    seen = set()
    for b in _sync_buffs(sw, now):
        sid = _int(b.get("skill_id"))
        if sid and sid not in seen:
            seen.add(sid)
            bp = _skill_bp(sw, sid, now)
            if bp > 0:
                out.append({"k": sid, "v": bp})
    return out


@_start("req_supremacy_war_mass_slave_repatriate", "req_supremacy_war_mass_slave_alliance_repatriate")
def h_sup_mass_slave_repatriate(srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    sid = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    removed = False
    with st.lock:
        sw = _state(st)
        for m in (sw.get("marches") or {}).values():
            if isinstance(m, dict) and m.get("mass"):
                keep = []
                for sm in (m.get("slaves") or []):
                    if isinstance(sm, dict) and _int(sm.get("id")) == sid \
                            and (not owner or _int(sm.get("owner")) == owner):
                        removed = True
                    else:
                        keep.append(sm)
                m["slaves"] = keep
        if not removed:
            for m in (sw.get("marches") or {}).values():
                if isinstance(m, dict) and m.get("mass") and _int(m.get("state"), -1) == 0:
                    inv = [_int(x) for x in (m.get("invited") or [])]
                    if owner and owner in inv:
                        m["invited"] = [x for x in inv if x != owner]
                        removed = True
                        break
        if not removed:
            return ok(code=E_COND)
        st.save()
        st.audit("supremacy_war_mass_slave_repatriate", category="supremacy",
                 before={"owner": owner, "id": sid}, after={"removed": True},
                 detail={"ts": now})
    if sid > 0:
        _push_march_del_owner(srv, conn, sid, owner or MOCK_UID)
    return ok(code=0)


@_start("req_supremacy_war_mass_march_detail_4_player_situation")
def h_sup_mass_detail_player(srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        _sync_buffs(sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and owner != MOCK_UID):
            return ok(code=E_COND)
        details = [_march_detail(st, m)]
        for sm in (m.get("slaves") or []):
            if isinstance(sm, dict):
                details.append(_march_detail(st, sm))
        bm = _active_buff_map(sw, now)
    return ok(code=0, detail_list=details, buff_map=bm)


@_start("req_supremacy_war_mass_march_detail_4_alliance_situation")
def h_sup_mass_detail_alliance(srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and owner != MOCK_UID):
            return ok(code=E_COND)
        details = [_march_detail(st, m)]
        for sm in (m.get("slaves") or []):
            if isinstance(sm, dict):
                details.append(_march_detail(st, sm))
        rbp = _skill_bp(sw, 1, now)
        max_n = 20 + (20 * rbp // 10000 if rbp > 0 else 0)
        cnt = 1000 * len(details)
        smax = 1000 * max_n
    return ok(code=0, detail_list=details, battle_info={}, soldier_count=cnt, soldier_max=smax)


@_start("req_supremacy_war_march_detail_4_player_situation")
def h_sup_march_detail_player(srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        _sync_buffs(sw, now)
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict) or (owner and _int(m.get("owner")) != owner):
            return ok(code=E_COND)
        d = _march_detail(st, m)
        bm = _active_buff_map(sw, now)
    return ok(code=0, detail=d, buff_map=bm)


@_start("req_supremacy_war_march_detail_4_recon_situation")
def h_sup_march_detail_recon(srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict) or (owner and _int(m.get("owner")) != owner):
            return ok(code=E_COND)
    return ok(code=0, state=_int(m.get("state"), 1), endtime=_int(m.get("endtime")),
              starttime=_int(m.get("starttime")))


@_start("req_supremacy_war_defense_march_detail_4_alliance_situation")
def h_sup_defense_detail(srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    att_id = _int(req.get("id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        _, occ = _occ_at(sw, x, y)
        if occ is None:
            return ok(code=E_COND)
        details = []
        gm = (sw.get("marches") or {}).get(str(_int(occ.get("march_id"))))
        if isinstance(gm, dict):
            details.append(_march_detail(st, gm))
        att = (sw.get("marches") or {}).get(str(att_id)) if att_id else None
        starttime = _int((att or {}).get("starttime"))
        endtime = _int((att or {}).get("endtime"))
        state = _int((att or {}).get("state"), 0)
        cnt = 1000 * len(details)
        smax = 1000 * max(1, _int((config().get("config") or {}).get("alliance_player_num"), 60))
    return ok(code=0, detail_list=details, battle_info={}, soldier_count=cnt, soldier_max=smax,
              starttime=starttime, endtime=endtime, state=state)


@_start("req_supremacy_war_extra_alliance_situation_info")
def h_sup_extra_alliance_situation(srv, conn, req):
    req = req or {}
    num = max(1, min(50, _int(req.get("num"), 20)))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        rows = []
        for m in sorted((sw.get("marches") or {}).values(),
                        key=lambda x: _int(x.get("endtime"), 0) if isinstance(x, dict) else 0):
            if not isinstance(m, dict):
                continue
            ep = m.get("endpoint") or {}
            if _fixed_obj_at(_int(ep.get("x")), _int(ep.get("y"))) is None:
                continue
            row = {"id": _int(m.get("id")), "owner": _int(m.get("owner"), MOCK_UID),
                   "startpoint": m.get("startpoint") or m.get("start") or {},
                   "endpoint": ep, "starttime": _int(m.get("starttime")),
                   "endtime": _int(m.get("endtime")), "state": _int(m.get("state"), 1),
                   "type": _int(m.get("type"), 1), "target_type": _int(m.get("target_type"), 0),
                   "aid": MOCK_AID}
            if m.get("mass"):
                row["mass_master"] = {"targetid": _int(m.get("occupy_obj")), "uids": list(m.get("invited") or []),
                                      "max": 20, "soldier_count": 1000, "soldier_max": 20000}
            rows.append(row)
            if len(rows) >= num:
                break
    return ok(code=0, to_marchs=rows)


@_start("req_supremacy_war_occupy_obj_change_captain")
def h_sup_occupy_change_captain(srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    owner = _int(req.get("owner"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        _, entry = _occ_at(sw, x, y)
        if entry is None:
            return ok(code=E_COND)
        if owner <= 0 or owner not in set(_members(st)):
            return ok(code=E_COND)
        old = _int(entry.get("captain"), MOCK_UID)
        if old == owner:
            return ok(code=E_COND)
        entry["captain"] = owner
        st.save()
        st.audit("supremacy_war_occupy_obj_change_captain", category="supremacy",
                 before={"obj_index": _int(entry.get("index")), "captain": old},
                 after={"obj_index": _int(entry.get("index")), "captain": owner},
                 detail={"point": {"x": x, "y": y}, "ts": now})
    return ok(code=0)


@_start("req_supremacy_war_occupy_obj_repatriate_all")
def h_sup_occupy_repatriate_all(srv, conn, req):
    pt = (req or {}).get("point") if isinstance((req or {}).get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    now = _now()
    st = srv.state
    removed = []
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        occ = sw.get("occupied") or {}
        for k, o in list(occ.items()):
            if isinstance(o, dict) and _int(o.get("x")) == x and _int(o.get("y")) == y:
                mid = _int(o.get("march_id"))
                occ.pop(k, None)
                m = (sw.get("marches") or {}).pop(str(mid), None) or {"id": mid}
                removed.append(m)
        if not removed:
            return ok(code=E_COND)
        st.save()
        st.audit("supremacy_war_occupy_obj_repatriate_all", category="supremacy",
                 before={"occupied": len(occ) + len(removed)},
                 after={"occupied": len(occ), "removed": [_int(m.get("id")) for m in removed]},
                 detail={"point": {"x": x, "y": y}, "ts": now})
    for m in removed:
        _push_march_del_owner(srv, conn, _int(m.get("id")), _int(m.get("owner"), MOCK_UID))
    return ok(code=0)


@_start("req_supremacy_war_captain_repatriation")
def h_sup_captain_repatriation(srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("march_id"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _process_marches(st, sw, now)
        m = (sw.get("marches") or {}).get(str(mid))
        if not isinstance(m, dict) or _int(m.get("state"), 1) != 1:
            return ok(code=E_COND)
        ep = m.get("endpoint") or {}
        if _int(ep.get("x")) != x or _int(ep.get("y")) != y:
            return ok(code=E_COND)
        if owner and _int(m.get("owner")) != owner:
            return ok(code=E_COND)
        sw["marches"].pop(str(mid), None)
        st.save()
        st.audit("supremacy_war_captain_repatriation", category="supremacy",
                 before={"march_id": mid, "state": 1, "point": {"x": x, "y": y}},
                 after={"marches": len(sw["marches"])},
                 detail={"owner": owner, "ts": now})
    _push_march_del_owner(srv, conn, mid, owner or MOCK_UID)
    return ok(code=0)


@_start("req_supremacy_war_embassy_help_simple_info")
def h_sup_embassy_simple(srv, conn, req):
    uid = _int((req or {}).get("uid"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        emb = _sup_embassies(st, sw, now)
        if uid in (0, MOCK_UID):
            exist = len(emb)
        else:
            exist = len([e for e in emb if _int(e.get("owner")) == uid])
        st.save()
    return ok(code=0, cap=SUP_EMBASSY_CAP, exist=exist, helped=False)


@_start("req_supremacy_war_embassy_help_march_detail_list")
def h_sup_embassy_list(srv, conn, req):
    uid = _int((req or {}).get("uid"), 0)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        emb = _sup_embassies(st, sw, now)
        rows = [e for e in emb if (uid in (0, MOCK_UID) or _int(e.get("owner")) == uid)]
        details = [_march_detail(st, e) for e in rows]
        st.save()
    return ok(code=0, march_detail_list=details, cap=SUP_EMBASSY_CAP)


@_start("req_supremacy_war_embassy_repatriation")
def h_sup_embassy_repatriation(srv, conn, req):
    target = _int((req or {}).get("target_uid"), 0)
    now = _now()
    st = srv.state
    removed = []
    with st.lock:
        sw = _state(st)
        emb = _sup_embassies(st, sw, now)
        keep = []
        for e in emb:
            if target == 0 or _int(e.get("owner")) == target:
                removed.append(e)
            else:
                keep.append(e)
        if not removed:
            return ok(code=E_COND)
        sw["embassies"] = keep
        st.save()
        st.audit("supremacy_war_embassy_repatriation", category="supremacy",
                 before={"embassies": len(keep) + len(removed)},
                 after={"embassies": len(keep), "removed": [_int(x.get("id")) for x in removed]},
                 detail={"target_uid": target, "ts": now})
    for e in removed:
        _push_march_del_owner(srv, conn, _int(e.get("id")), _int(e.get("owner")))
    return ok(code=0)


@_start("req_supremacy_war_wall_outfire")
def h_sup_wall_outfire(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        w = _sup_wall(sw)
        _wall_tick(st, sw, now)
        if _int(w.get("burn_end")) <= now:
            return ok(code=E_COND)
        cost = _int((config().get("config") or {}).get("outfire_cost"), 100)
        if st.res(101) < cost:
            return ok(code=E_ITEM)
        if cost > 0:
            st.spend(101, cost)
            try:
                st.note_resource_reason(101, "supremacy_war_wall_outfire")
            except Exception:  # noqa: BLE001
                pass
        before = {"burn_start": _int(w.get("burn_start")), "burn_end": _int(w.get("burn_end"))}
        w["burn_start"] = 0
        w["burn_end"] = 0
        w["last_burn_ts"] = now
        st.save()
        st.audit("supremacy_war_wall_outfire", category="supremacy", before=before,
                 after={"burn_end": 0, "wound": _int(w.get("wound"))},
                 detail={"cost_diamonds": cost, "ts": now})
        wound = _int(w.get("wound"))
    if cost > 0:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": [{"id": 101, "count": cost}]})
    return ok(code=0, wound=wound)


@_start("req_supremacy_war_wall_fix_defense")
def h_sup_wall_fix(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        w = _sup_wall(sw)
        _wall_tick(st, sw, now)
        if now < _int(w.get("fix_cd"), 0):
            return ok(code=E_COND)
        burning = _int(w.get("burn_end")) > now
        if _int(w.get("wound"), 10000) >= _int(w.get("max_wound"), 10000) and not burning:
            return ok(code=E_COND)
        fix_sec = _int((config().get("config") or {}).get("fix_time"), 1800) or 1800
        before = {"wound": _int(w.get("wound")), "burn_end": _int(w.get("burn_end")),
                  "fix_cd": _int(w.get("fix_cd"))}
        w["wound"] = _int(w.get("max_wound"), 10000)
        w["burn_start"] = 0
        w["burn_end"] = 0
        w["last_burn_ts"] = now
        w["fix_cd"] = now + fix_sec
        st.save()
        st.audit("supremacy_war_wall_fix_defense", category="supremacy", before=before,
                 after={"wound": w["wound"], "fix_cd": w["fix_cd"]},
                 detail={"fix_time": fix_sec, "ts": now})
        wound, fcd = w["wound"], w["fix_cd"]
    return ok(code=0, wound=wound, fix_cd=fcd, burn_data={})


@_start("req_supremacy_war_del_watch")
def h_sup_del_watch(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = bool(sw.get("watch"))
        sw["watch"] = False
        sw["watch_ts"] = now
        st.save()
        st.audit("supremacy_war_del_watch", category="supremacy",
                 before={"watch": before}, after={"watch": False}, detail={"ts": now})
    return ok(code=0)


@_start("req_supremacy_war_building_send_map_expression")
def h_sup_building_expression(srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    eid = _int(req.get("expression_id"), 0)
    if eid <= 0:
        return ok(code=E_COND)
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        obj = _fixed_obj_at(x, y)
        _, occ = _occ_at(sw, x, y)
        if obj is None and occ is None:
            return ok(code=E_COND)
        idx = _int(obj.get("index")) if obj is not None else _int((occ or {}).get("index"))
        key = "b%d" % idx
        sw.setdefault("expressions", {})[key] = {"expression_id": eid, "ts": now,
                                                  "point": {"x": x, "y": y}}
        st.save()
        st.audit("supremacy_war_building_send_map_expression", category="supremacy",
                 before={"key": key},
                 after={"key": key, "expression_id": eid},
                 detail={"point": {"x": x, "y": y}, "ts": now})
    return ok(code=0, send_time=now)


# superseded by the real handlers above (kept for register-order safety)
for _p in ():
    features.handler(_p)(_deny)


# --- cheat handlers ---------------------------------------------------------

@_start("req_supremacy_war_cheat_open", "req_supremacy_war_cheat_open_new")
def h_cheat_open(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        if not sw.get("season"):
            _start_season(sw, st.data, cycle_start_for(now, st.data), now)
        sw["_cheat"] = True
        sw["phase"] = 2
        sw["phase_end"] = now + 3600
        sw["battle_t0"] = now - 3600
        st.save()
        st.audit("supremacy_war_cheat_open", category="supremacy",
                 before={"phase": 1}, after={"phase": 2, "battle_t0": sw["battle_t0"]})
    return ok(code=0)


@_start("req_supremacy_war_cheat_close")
def h_cheat_close(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        sw["_cheat"] = None
        sw["in_war"] = False
        _start_season(sw, st.data, cycle_start_for(now, st.data), now)
        st.save()
    return ok(code=0)


@_start("req_supremacy_war_cheat_enter")
def h_cheat_enter(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        sw["in_war"] = True
        if not sw.get("battle_t0"):
            sw["battle_t0"] = now - 3600
        st.save()
        pt = st.city_point()
        cs = _int(sw.get("cycle_start"), cycle_start_for(now, st.data))
    return ok(code=0, city_point={"x": _int(pt.get("x")), "y": _int(pt.get("y"))}, march_info={},
              mass_master_marchs=[], chat_room_id=0, chat_alliance_room_id=0, begin_time=now,
              over_time=cs + BATTLE_END, burn_down_flag=False, crystal={}, skills=[], skill_stop_move_time=0)


@_start("req_supremacy_war_cheat_set_crystal")
def h_cheat_crystal(srv, conn, req):
    req = req or {}
    val = _int(req.get("cnt") or req.get("value") or req.get("crystal") or req.get("num") or 0)
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = _int(sw.get("crystal"))
        sw["crystal"] = max(0, val)
        st.save()
        st.audit("supremacy_war_cheat_crystal", category="supremacy",
                 before={"crystal": before}, after={"crystal": sw["crystal"]})
    return ok(code=0)


@_start("req_supremacy_war_cheat_reset_alliance_skill")
def h_cheat_reset_skill(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        prev_cd = dict(sw.get("skill_cd") or {})
        prev_buffs = list(sw.get("buffs") or [])
        sw["skill_cd"] = {}
        sw["buffs"] = []
        st.save()
        st.audit("supremacy_war_cheat_reset_skill", category="cheat",
                 before={"skill_cd": len(prev_cd), "buffs": len(prev_buffs)},
                 after={"skill_cd": 0, "buffs": 0}, detail={"ts": now})
    return ok(code=0)


# --- supremacy cheats (unified state; replaces old features_war cheat mocks) --

@_start("req_cheat_supremacy_war_task_progress")
def h_cheat_task_progress(srv, conn, req):
    req = req or {}
    tid = str(_int(req.get("task_id")))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        tp = sw.setdefault("task_progress", {})
        tp[tid] = _int(tp.get(tid)) + 1
        sw["points"] = _int(sw.get("points")) + 50
        sw["alliance_points"] = _int(sw.get("alliance_points")) + 50
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_task_progress", category="cheat",
                 before={"task_id": tid, "progress": tp[tid] - 1},
                 after={"task_id": tid, "progress": tp[tid], "points": sw["points"],
                        "alliance_points": sw["alliance_points"]}, detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_points")
def h_cheat_points(srv, conn, req):
    req = req or {}
    pts = _int(req.get("points"))
    ptype = _int(req.get("points_type"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        if ptype == 1:
            key = "alliance_points"
        elif ptype == 2:
            key = "dominance"
        else:
            key = "points"
        before = _int(sw.get(key))
        sw[key] = before + pts
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_points", category="cheat",
                 before={key: before}, after={key: sw[key]},
                 detail={"points_type": ptype, "ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_gov_add_dominance")
def h_cheat_dominance(srv, conn, req):
    req = req or {}
    n = _int(req.get("dominance") if req.get("dominance") is not None else
             (req.get("points") if req.get("points") is not None else 100))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = _int(sw.get("dominance"))
        sw["dominance"] = before + n
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_dominance", category="cheat",
                 before={"dominance": before}, after={"dominance": sw["dominance"]},
                 detail={"add": n, "ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_mass_lets_go")
def h_cheat_mass_lets_go(srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        m = _mass_march(sw, mid)
        if m is None:
            return ok(code=E_COND)
        if _int(m.get("state"), 0) == 0:
            travel = max(1, _int(m.get("travel"), 1))
            m["state"] = 1
            m["prepare_end"] = now
            m["endtime"] = now + travel
            sw["mass_started"] = True
            sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
            st.save()
            st.audit("supremacy_war_cheat_mass_lets_go", category="cheat",
                     before={"march_id": mid, "state": 0},
                     after={"march_id": mid, "state": 1, "endtime": m["endtime"]},
                     detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_prepare_add_score")
def h_cheat_prepare_score(srv, conn, req):
    req = req or {}
    n = _int(req.get("score") if req.get("score") is not None else req.get("add_score"))
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = _int(sw.get("prepare_score"))
        sw["prepare_score"] = max(0, before + n)
        buff = _update_prep_buff(st, sw, now)
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_prepare_score", category="cheat",
                 before={"prepare_score": before},
                 after={"prepare_score": sw["prepare_score"], "buff_level": buff["level"]},
                 detail={"add": n, "prep_buff": buff, "ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_feast_result")
def h_cheat_feast(srv, conn, req):
    req = req or {}
    uid = _int(req.get("uid")) or MOCK_UID
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = _int(sw.get("feast_result"))
        sw["feast_result"] = uid
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_feast", category="cheat",
                 before={"feast_result": before}, after={"feast_result": uid}, detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_guess_result")
def h_cheat_guess(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        season = _int(req.get("season")) or _int(sw.get("season"), 1)
        gid = _int(req.get("group_id"))
        before = sw.get("guess_result") or 0
        sw["guess_result"] = {"season": season, "group_id": gid,
                              "winner": _int(sw.get("group"), 1), "ts": now}
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_guess", category="cheat",
                 before={"guess_result": before}, after={"guess_result": sw["guess_result"]},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_start_supremacy_gov_test")
def h_cheat_gov_test(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = bool(sw.get("gov_test"))
        sw["gov_test"] = True
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_gov_test", category="cheat",
                 before={"gov_test": before}, after={"gov_test": True}, detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_supremacy_war_gov_global_test")
def h_cheat_gov_global(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = sw.get("gov_global_test") or False
        sw["gov_global_test"] = {"group_id": _int(req.get("id")), "season": _int(req.get("season")),
                                 "ts": now}
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        st.save()
        st.audit("supremacy_war_cheat_gov_global", category="cheat",
                 before={"gov_global_test": before}, after={"gov_global_test": sw["gov_global_test"]},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_add_supremacy_table")
def h_cheat_table(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    pushes = []
    x, y = _int(req.get("x")), _int(req.get("y"))
    meal_id = _int(req.get("meal_id"), 0)
    with st.lock:
        sw = _state(st)
        ensure_state(st, now)
        before = _int(sw.get("table_added"))
        sw["table_added"] = before + 1
        sw.setdefault("tables", []).append({"x": x, "y": y, "ts": now})
        sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
        f = _feast(sw)
        added = None
        limit = _int((_feast_cfg().get("config") or {}).get("board_march_limit"), 3)
        open_ts = _int(f.get("open_ts"), 0)
        if open_ts > 0 and now >= open_ts and _int(f.get("manual_tables"), 0) < limit:
            if meal_id <= 0 or not _meal_reward(meal_id):
                meal_id = 4
            tid = _int(f.get("next_table_id"), 1)
            f["next_table_id"] = tid + 1
            added = {"uid": MOCK_UID, "table_id": tid, "meal_id": meal_id}
            f.setdefault("tables", []).append(added)
            f.setdefault("manual_points", []).append({"x": x, "y": y, "table_id": tid})
            rw = _meal_reward(meal_id)
            f.setdefault("satiated", {}).setdefault(str(tid), {})[str(MOCK_UID)] = {
                "time": now, "reward": rw}
            f.setdefault("records", []).append({"meal_id": meal_id, "uid": MOCK_UID,
                                                "time": now, "reward": rw})
            f["unread"] = True
            _pairs_merge(f.setdefault("rewards", {}), rw)
            f["manual_tables"] = _int(f.get("manual_tables"), 0) + 1
            out, res_add, bag_add = _reward_grant(st, rw, "supremacy_war_feast_meal_reward")
            pushes = _grant_pushes(res_add, bag_add)
            pushes.append(("notify_supremacy_war_feast_add_table",
                           {"id": _int(f.get("activity_id"), 2934001), "tables": [added], "giftid": 0}))
            pushes.append(("notify_supremacy_war_feast_unread_record",
                           {"id": _int(f.get("activity_id"), 2934001), "unread_record": True}))
        st.save()
        st.audit("supremacy_war_cheat_table", category="cheat",
                 before={"table_added": before}, after={"table_added": sw["table_added"]},
                 detail={"x": x, "y": y, "table": added, "reward": None if added is None else rw,
                         "manual_tables": _int(f.get("manual_tables"), 0), "ts": now})
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def _make_cheat_clear(flag: str):
    def _h(srv, conn, req):
        now = _now()
        st = srv.state
        with st.lock:
            sw = _state(st)
            before = _int(sw.get(flag))
            sw[flag] = now
            sw["cheat_calls"] = _int(sw.get("cheat_calls")) + 1
            st.save()
            st.audit("supremacy_war_cheat_" + flag, category="cheat",
                     before={flag: before}, after={flag: now}, detail={"ts": now})
        return ok(code=0)
    return _h


features.handler("req_cheat_supremacy_battlefield_clear_all_monster")(_make_cheat_clear("monster_cleared_ts"))
features.handler("req_cheat_supremacy_battlefield_clear_all_resource")(_make_cheat_clear("resource_cleared_ts"))
