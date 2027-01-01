"""Arsenal League (arsenal_league_*): first real config-backed slice.

Config: tools/arsenal_league_config.json (gen_arsenal_league_config.py; client
v1.35.46 arsenal_league_* configs + basic_task_config 1319960..1319970).

Schedule (estimated anchor, same as Alliance Showdown): 21-day cycle anchored
Wednesday 2026-01-07 00:00 local. Days 1-3 signup (sign_up_time 259200s), days
1-2 vote (vote_time 172800s), days 1-6 preparation, knockout match days
[7,9,11,13] stage 5, final match days [15,17,19] stage 6, days 20-21 settle.
Battle window on a match day: day_start + match_time_stage[round-1] for
match_battle_time (3600s). Cheat handlers can force/extend stages for tests.

Implemented real state (`data["arsenal_league"]`):
  * signup / vote / vote_notice / ask_for_battle / forbid_for_battle
  * dispatch_operator (1 fight, 2 cancel, 3 substitute, 4 cancel substitute;
    limits battle_quantity_limit 30 / substitute_quantity_limit 20)
  * onekey_dispatch (alliance members except exclusions), records, history
  * send_vote_mail / send_request_mail (mail log + audit)
  * power_strike_score, login_weekly, get_participant_uids
  * task_reward {type 1 daily/2 weekly, task_id}: active task list per
    reward_group, one claim per period, rewards via experts._grant_pairs;
    hooks 120 alliance_donate / 160 defeat_polar_terror / 158 train_any
  * guess winner/champion bets consume items 700024/700025 (real balances),
    limits from guess config, bet info/history endpoints read real state;
    winner bets settle on the match winner; champion reward 3503 (no
    champion simulation)
  * honor_kingdom_reward {group_id, rank}: own kingdom rank (estimated hash
    1..4), kingdom_reward row, once per season, experts._grant_pairs + audit
  * battlefield core: enter/exit (battle window or cheat), move_city (1 free
    relocation then item 610102), march/recall persisted in world-march shape
    + notify_world_march_add/del, battlefield_map_info/stat_info/march_detail
  * own-group match results (last_battle_reuslt rewards, winner-bet settlement,
    match info): original engine battle between the player's real army
    (strongest 5 owned heroes with gear/skills + escort squads, snapshot in
    sw._army) and a power-projected enemy legion mirror (85..115% hash wave
    factor); scores from destroyed unit power; other groups keep the hash
    fallback (estimated).
  * explicit 3503 for unmodeled battle actions (mass/embassy/occupy/zombie/
    defense/expression/spectator/hospital/wall/favorites/cheats) and every
    other arsenal proto not implemented here (registered at import bottom)
"""
from __future__ import annotations

import copy
import json
import re
import time
from pathlib import Path

import features
import arsenal_battle as AB
import experts
import live_state
from features import ok, push

import sys as _sys
self_mod = _sys.modules[__name__]

_CFG = None
ANCHOR = None
CYCLE_DAYS = 21
CYCLE_SEC = CYCLE_DAYS * 86400
MOCK_UID = 200217707
MOCK_AID = 10001
E_COND = 3503
E_ITEM = 51


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "arsenal_league_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[arsenal_league] config load failed: %r" % (e,), flush=True)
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


def _pairs(rows) -> list[tuple[int, int]]:
    out = []
    for p in rows or []:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            a, b = _int(p[0]), _int(p[1])
            if a > 0 and b > 0:
                out.append((a, b))
        elif isinstance(p, dict):
            a, b = _int(p.get("k", p.get("id"))), _int(p.get("v", p.get("count")))
            if a > 0 and b > 0:
                out.append((a, b))
    return out


def _dicts(v) -> list[dict]:
    if isinstance(v, dict):
        return [x for x in v.values() if isinstance(x, dict)]
    return [x for x in (v or []) if isinstance(x, dict)]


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
        ANCHOR = int(time.mktime((2026, 1, 7, 0, 0, 0, 0, 0, -1)))
    return ANCHOR


def cycle_start_for(now: int, data=None) -> int:
    a = anchor_ts(data)
    return a + ((int(now) - a) // CYCLE_SEC) * CYCLE_SEC


def season_for(cs: int, data=None) -> int:
    return (int(cs) - anchor_ts(data)) // CYCLE_SEC + 1


def _match_arrays() -> tuple[list[int], list[int], list[int], int]:
    mc = config().get("match_config") or {}
    kd = [_int(x) for x in (mc.get("knockout_match_day") or [7, 9, 11, 13])]
    fd = [_int(x) for x in (mc.get("final_match_day") or [15, 17, 19])]
    mts = [_int(x) for x in (mc.get("match_time_stage") or [7200, 25200, 43200, 50400, 68400])]
    dur = _int(mc.get("match_battle_time"), 3600) or 3600
    return kd, fd, mts, dur


def _day_info(day: int, day_start: int, now: int) -> dict:
    kd, fd, mts, dur = _match_arrays()
    mc = config().get("match_config") or {}
    day = max(1, min(CYCLE_DAYS, _int(day, 1)))
    off_in_day = max(0, int(now) - int(day_start))
    stage, round_no, match_ts, active = 1, 0, 0, False
    if day in kd or day in fd:
        lst = kd if day in kd else fd
        stage = 5 if day in kd else 6
        idx = lst.index(day)
        round_no = idx + 1
        offset = mts[min(idx, len(mts) - 1)] if mts else 0
        match_ts = int(day_start) + offset
        active = match_ts <= int(now) < match_ts + dur
    if day <= 3:
        phase = "signup"
    elif day <= 6:
        phase = "prep"
    elif day >= 20:
        phase = "settle"
    elif day in kd or day in fd:
        phase = "battle" if active else "matchday"
    else:
        phase = "prep"
    signup_open = day <= 3 and (int(now) - int(day_start)) < _int(mc.get("sign_up_time"), 259200)
    vote_open = day <= 2 and (int(now) - int(day_start)) < _int(mc.get("vote_time"), 172800)
    if day in (7, 9, 11, 13, 15, 17, 19):
        # signup/vote only in the opening window
        pass
    return {"day": day, "phase": phase, "stage": stage, "round": round_no,
            "match_ts": match_ts, "battle_start": match_ts if match_ts else 0,
            "battle_end": (match_ts + dur) if match_ts else 0, "battle_active": active,
            "signup_open": signup_open, "vote_open": vote_open,
            "day_start": int(day_start)}


def _info(sw: dict, now: int) -> dict:
    cheat = sw.get("_cheat")
    if isinstance(cheat, dict) and cheat.get("battle"):
        day = max(1, min(CYCLE_DAYS, _int(cheat.get("day"), 7)))
        base = _day_info(day, int(now) - 3600, now)
        dur = _int((config().get("match_config") or {}).get("match_battle_time"), 3600) or 3600
        stage = base["stage"] if base["stage"] in (5, 6) else 5
        return dict(base, day=day, phase="battle", stage=stage, round=base["round"] or 1,
                    battle_active=True, battle_start=int(now) - 600, battle_end=int(now) + dur,
                    signup_open=False, vote_open=False, match_ts=int(now) - 600,
                    day_start=int(now) - 3600)
    if isinstance(cheat, dict) and cheat.get("day"):
        day = max(1, min(CYCLE_DAYS, _int(cheat.get("day"), 1)))
        base = _day_info(day, int(now) - 3600, now)
        # allow signup/vote in cheat day even if not in real window
        base["signup_open"] = day <= 6
        base["vote_open"] = day <= 6
        return base
    sw_anchor = _int(sw.get("_anchor"), 0)
    cs = (sw_anchor + ((int(now) - sw_anchor) // CYCLE_SEC) * CYCLE_SEC
          if sw_anchor > 0 else cycle_start_for(now))
    off = max(0, int(now) - cs)
    day = min(CYCLE_DAYS, off // 86400 + 1)
    return _day_info(day, cs + (day - 1) * 86400, now)


def _reward_group_for(data: dict, now: int) -> int:
    created = _int(data.get("created"), now) or now
    elapsed = max(0, (int(now) - created) // 86400)
    for row in config().get("reward_groups") or []:
        if _int(row.get("start_day")) <= elapsed <= _int(row.get("end_day"), 999999):
            return _int(row.get("reward_group"), 1)
    return 4


def _own_legion(season: int, group: int) -> int:
    return 1 + ((int(season) * 131 + int(group) * 17) % 16)


def _own_kingdom_rank(sw: dict) -> int:
    s, g = _int(sw.get("season"), 1), _int(sw.get("group_id"), 1)
    return 1 + ((s * 37 + g * 11 + 5) % 4)


def _hash_n(*parts) -> int:
    import hashlib
    raw = "|".join(str(p) for p in parts).encode("utf-8")
    return int(hashlib.md5(raw).hexdigest()[:12], 16)


def _flat_pairs(flat) -> list[tuple[int, int]]:
    out = []
    vals = list(flat or [])
    for i in range(0, len(vals) - 1, 2):
        a, b = _int(vals[i]), _int(vals[i + 1])
        if a > 0 and b > 0:
            out.append((a, b))
    return out


def _last_match(info: dict, now: int, force: bool = False):
    """Return (stage, round_no, day) for the most recent completed/active match."""
    kd, fd, mts, dur = _match_arrays()
    day = _int(info.get("day"), 1)
    best = None
    for lst, stage in ((kd, 5), (fd, 6)):
        for i, d in enumerate(lst, start=1):
            d = _int(d)
            if d < day:
                best = (stage, i, d)
            elif d == day:
                off = _int(mts[min(i - 1, len(mts) - 1)]) if mts else 0
                t_end = _int(info.get("day_start"), 0) + off + dur
                if force or (t_end and int(now) >= t_end):
                    best = (stage, i, d)
    if best is None:
        return None
    # when multiple match days are in the past pick the latest by day
    return best


def _refresh_army(data: dict, sw: dict) -> dict | None:
    """Snapshot the player's real army (strongest 5 owned heroes with real
    gear/skills/level/star + default escort squads) for the league match
    engine battle; stored in sw["_army"]."""
    try:
        import battle_stats as _bs
        team = _bs.strongest_heroes(data)
        if not team:
            return None
        side = _bs.build_side(data, team)
        if not side:
            return None
        snap = {"side": side, "alloc": _bs.alloc_from_side(data, side)}
        if sw.get("_army") != snap:
            sw["_army"] = snap
        return snap
    except Exception:  # noqa: BLE001
        return None


def _simulate_league_match(sw: dict, group: int, match_id: int,
                           army: dict) -> dict | None:
    """Own-group match resolved by the original engine: player real army vs
    power-projected enemy legion mirror (rating factor 85..115% from hash)."""
    try:
        import battle_stats as _bs
        side = army.get("side")
        if not isinstance(side, dict) or not side:
            return None
        season = _int(sw.get("season"), 1)
        grp = _int(group, 1)
        mid = _int(match_id, 1)
        seed = 740000 + ((season * 1009 + grp * 97 + mid * 13) & 0x7FFFF)
        atk_rating = _bs.side_rating(side)
        factor = 0.85 + (_hash_n(season, grp, mid, "enemy_factor") % 31) / 100.0
        enemy_rating = max(9, int(round(atk_rating * factor)))
        def_side = _bs.mirror_enemy_side(side, enemy_rating)
        flat = _bs.make_battle(copy.deepcopy(side), def_side, seed=seed,
                               battle_type=2, limit_time=120000,
                               battle_id=mid % 100000000)
        er = _bs.simulate(flat, with_units=True)
        won = bool(er.get("is_victory"))
        units = {}
        for u in (er.get("units") or []):
            if isinstance(u, dict):
                units[_int(u.get("index"))] = u

        def _upow(u: dict) -> int:
            return (int(round(float(u.get("atk") or 0))) * 3
                    + int(round(float(u.get("def") or 0))) * 3
                    + int(round(float(u.get("maxhp") or u.get("hp") or 0))))

        own_dmg = enemy_dmg = 0
        for ev in (er.get("kill_events") or []):
            try:
                _k, v = int(ev[0]), int(ev[1])
            except Exception:  # noqa: BLE001
                continue
            vu = units.get(v)
            if vu is None:
                continue
            pw = _upow(vu)
            if (v // 100) >= 6:
                own_dmg += pw
            else:
                enemy_dmg += pw
        total = own_dmg + enemy_dmg
        if total > 0:
            own_score = 1000 + int(999 * own_dmg / total)
            enemy_score = 1000 + int(999 * enemy_dmg / total)
        else:
            own_score = enemy_score = 1000 + (_hash_n(season, grp, mid, "score") % 500)
        lead = 1 + (_hash_n(season, grp, mid, "lead") % 500)
        if won:
            own_score = max(own_score, enemy_score + lead)
        else:
            enemy_score = max(enemy_score, own_score + lead)
        return {
            "winner": 1 if won else 2, "won": won,
            "own_score": int(own_score), "enemy_score": int(enemy_score),
            "meta": {"engine": "original_v1.35.46", "seed": int(seed),
                     "time": int(er.get("battle_time") or 0),
                     "frames": int(er.get("frames") or 0),
                     "timeout": bool(er.get("is_timeout")),
                     "end_data": er.get("end_data") or [],
                     "kill_events": len(er.get("kill_events") or []),
                     "atk_rating": int(atk_rating), "enemy_rating": int(enemy_rating),
                     "enemy_projected": True,
                     "own_damage": int(own_dmg), "enemy_damage": int(enemy_dmg)},
        }
    except Exception as e:  # noqa: BLE001
        try:
            print("[arsenal_league] match engine failed: %r" % (e,), flush=True)
        except Exception:  # noqa: BLE001
            pass
        return None


def _match_winner(sw: dict, group: int, match_id: int) -> int:
    key = "%s:%s" % (int(group), int(match_id))
    mr = sw.setdefault("match_results", {})
    if key in mr:
        return _int(mr[key], 1)
    grp = _int(group)
    own_group = grp in (_int(sw.get("group_id")),
                        _int(sw.get("reward_group")))
    army = sw.get("_army") if isinstance(sw.get("_army"), dict) else None
    if own_group and army:
        eng = _simulate_league_match(sw, group, match_id, army)
        if eng is not None:
            mr[key] = _int(eng["winner"], 1)
            sw.setdefault("match_engine", {})[key] = {
                "winner": _int(eng["winner"], 1),
                "own_score": _int(eng["own_score"]),
                "enemy_score": _int(eng["enemy_score"]),
                "meta": eng.get("meta") or {},
            }
            return _int(mr[key], 1)
    mr[key] = 1 + (_hash_n(sw.get("season"), group, match_id, "winner") % 2)
    return _int(mr[key], 1)


def _own_league_rank(sw: dict) -> int:
    return 1 + (_hash_n(sw.get("season"), sw.get("group_id"), sw.get("legion_id"), "league_rank") % 64)


def _champion_round_mults() -> list[int]:
    """Champion stake multipliers per prediction round (5 rounds).

    Config champion_guess_multiplying is a flat (key, multiplier) pair list
    [5,16,7,8,9,4,11,3,13,2] -> multipliers 16, 8, 4, 3, 2 (matches public
    Tundra Arms League rules: x16/x8/x4/x3/x2).
    """
    raw = [_int(x) for x in (_guess_cfg().get("champion_guess_multiplying") or [])]
    if len(raw) == 10:
        return raw[1::2]
    return raw or [16, 8, 4, 3, 2]


def _champion_round_for_day(day: int):
    """Champion prediction rounds run on the 5 non-match betting days before
    the last 5 match days (Elim R3, Elim R4, Championship R1-R3).
    Returns (round_idx 1..5, multiplier) or None when betting is closed."""
    kd, fd, mts, dur = _match_arrays()
    days = sorted(set(int(x) for x in kd) | set(int(x) for x in fd))
    if len(days) < 5:
        return None
    targets = days[-5:]
    mults = _champion_round_mults()
    for i, target in enumerate(targets):
        if int(day) == target - 1 and i < len(mults):
            return i + 1, mults[i]
    return None


def _champion_bet_rounds(bet: dict) -> dict[int, int]:
    rounds = bet.get("rounds") if isinstance(bet, dict) else None
    if isinstance(rounds, dict) and rounds:
        return {int(k): _int(v) for k, v in rounds.items() if _int(v) > 0}
    # legacy entries created before round tracking: treat total as round 1 stake
    total = _int((bet or {}).get("total"))
    return {1: total} if total > 0 else {}


def _champion_legion(sw: dict, group: int) -> int:
    return 1 + (_hash_n(sw.get("season"), group, "champion") % 64)


def _rank_reward_row(reward_group: int, rank: int) -> dict | None:
    for r in config().get("rank_reward") or []:
        if _int(r.get("reward_group")) == _int(reward_group) and _int(r.get("rank_min")) <= _int(rank) <= _int(r.get("rank_max")):
            return r
    return None


def _personal_reward_row(stage: int, group: int, winner_loser: int, gear: int) -> dict | None:
    rows = [r for r in (config().get("personal_reward") or [])
            if _int(r.get("stage")) == _int(stage) and _int(r.get("group")) == _int(group)
            and _int(r.get("winner_loser")) == _int(winner_loser)]
    if not rows:
        return None
    rows.sort(key=lambda r: _int(r.get("gear")))
    for r in rows:
        if _int(gear) <= _int(r.get("gear")):
            return r
    return rows[-1]


def _default_state() -> dict:
    return {
        "season": 0, "cycle_start": 0, "day": 1, "phase": "signup", "stage": 1, "round": 0,
        "reward_group": 1, "group_id": 1, "legion_id": 0, "signup": None,
        "votes": {}, "vote_notice_ts": 0, "battle_members": {}, "forbid_legions": {},
        "ask_battle": {}, "records": [], "next_record": 1,
        "mail_log": [], "power_strike": {}, "login_week": "", "login_days": [],
        "task_day": "", "task_week": "", "task_quests_day": {}, "task_quests_week": {},
        "task_finish_day": {}, "task_finish_week": {},
        "guess": {"winner_bets": {}, "champion_bets": {}, "pools": {}, "history": []},
        "match_results": {}, "battle_claims": [], "champion_claimed": [],
        "season_rewards": [], "kingdom_claimed": [], "in_war": False,
        "city_point": {"x": 512, "y": 512},
        "next_march": 8100001, "marches": {}, "move_num": 0, "last_exit_ts": 0,
        "battle_end_ts": 0, "history": [], "_cheat": None,
    }


def _state(st) -> dict:
    sw = st.data.get("arsenal_league")
    if not isinstance(sw, dict):
        sw = _default_state()
        st.data["arsenal_league"] = sw
    return sw


def _start_season(sw: dict, season: int, cs: int, now: int, data: dict) -> None:
    keep_cheat = sw.get("_cheat")
    sw.clear()
    sw.update(_default_state())
    sw["_cheat"] = keep_cheat
    sw["season"] = int(season)
    sw["cycle_start"] = int(cs)
    sw["group_id"] = 1 + ((int(season) - 1) % 4)
    sw["reward_group"] = _reward_group_for(data, now)
    sw["legion_id"] = _own_legion(season, sw["group_id"])
    sw["power_strike"] = {str(MOCK_UID): 0}
    na = _natural_anchor(data)
    if na is not None:
        sw["_anchor"] = int(na)


def _iso_week(now: int) -> str:
    return time.strftime("%G%V", time.localtime(int(now)))


def _day_str(now: int) -> str:
    return time.strftime("%Y%m%d", time.localtime(int(now)))


def _sync_calendar(st, sw: dict, now: int) -> dict:
    info = _info(sw, now)
    sw.update({"day": info["day"], "phase": info["phase"], "stage": info["stage"],
               "round": info["round"]})
    if st is not None and hasattr(st, "data"):
        try:
            _refresh_army(st.data, sw)
        except Exception:  # noqa: BLE001
            pass
    day = _day_str(now)
    week = _iso_week(now)
    if sw.get("task_day") != day:
        sw["task_day"] = day
        sw["task_quests_day"] = {}
        sw["task_finish_day"] = {}
    if sw.get("task_week") != week:
        sw["task_week"] = week
        sw["task_quests_week"] = {}
        sw["task_finish_week"] = {}
    if sw.get("login_week") != week:
        sw["login_week"] = week
        sw["login_days"] = []
    if day not in (sw.get("login_days") or []):
        sw.setdefault("login_days", []).append(day)
        sw["login_days"] = sw["login_days"][-7:]
    sw.setdefault("power_strike", {}).setdefault(str(MOCK_UID), 0)
    return info


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        sw = _state(st)
        before = json.dumps(sw, sort_keys=True, ensure_ascii=False)
        cs = cycle_start_for(now, st.data)
        season = season_for(cs, st.data)
        prev_season = _int(sw.get("season"), 0)
        for _k, _dv in (("match_results", {}), ("battle_claims", []), ("champion_claimed", []),
                        ("season_rewards", [])):
            if _k not in sw or sw[_k] is None:
                sw[_k] = _dv
        if _int(sw.get("cycle_start"), 0) != cs and not sw.get("_cheat"):
            prev_signup = sw.get("signup") if isinstance(sw.get("signup"), dict) else None
            prev_rg = _int(sw.get("reward_group"), 1)
            prev_group = _int(sw.get("group_id"), 1)
            prev_rank = _own_league_rank(sw) if prev_season > 0 and prev_signup else 0
            _start_season(sw, season, cs, now, st.data)
            if prev_season > 0:
                st.audit("arsenal_league_season_start", category="activities",
                         before={"season": prev_season},
                         after={"season": season, "cycle_start": cs,
                                "group_id": sw["group_id"], "legion_id": sw["legion_id"]},
                         detail={"ts": now})
                if prev_rank > 0:
                    row = _rank_reward_row(prev_rg, prev_rank)
                    if row is not None:
                        pairs = _pairs(row.get("legion_reward") or []) + _pairs(row.get("union_reward") or [])
                        out, res_add, bag_add = _grant(st, pairs, "arsenal_league_season_rank_reward")
                        sw.setdefault("season_rewards", []).append(
                            {"season": prev_season, "reward_group": prev_rg, "group_id": prev_group,
                             "rank": prev_rank, "reward": out, "ts": now})
                        st.save()
                        st.audit("arsenal_league_season_rank_reward", category="activities",
                                 before={"season": prev_season, "reward_group": prev_rg,
                                         "group_id": prev_group, "rank": prev_rank},
                                 after={"reward_granted": True, "row": row},
                                 detail={"reward": out, "ts": now})
        elif not prev_season:
            _start_season(sw, season, cs, now, st.data)
        sw["reward_group"] = _reward_group_for(st.data, now)
        if not sw.get("group_id"):
            sw["group_id"] = 1 + ((season - 1) % 4)
        if not sw.get("legion_id") and not sw.get("signup"):
            sw["legion_id"] = _own_legion(sw["season"], sw["group_id"])
        _sync_calendar(st, sw, now)
        if json.dumps(sw, sort_keys=True, ensure_ascii=False) != before:
            st.save()
    return True



# Natural-start opening gate: Arsenal League is an alliance event requiring
# Furnace >= arsenal_league match_config.player_castlelv (16) and a real
# alliance (client ArsenalLeagueCompetitionHelper IsCanJoinCompetition /
# IsUnlockLegion checks Furnace >= player_castlelv and alliance membership).
# Legacy fixtures stay unrestricted.
ARSENAL_OPEN_FURNACE_LV = 16


def natural_unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return True
    b = (data.get("buildings") or {}).get("301")
    al = data.get("alliance")
    return (_int(b.get("lv")) if isinstance(b, dict) else 0) >= ARSENAL_OPEN_FURNACE_LV \
        and isinstance(al, dict) and _int(al.get("aid")) > 0


def tick(srv, conn, now: int | None = None) -> bool:
    if srv.state.data.get("natural_start") and not natural_unlocked(srv.state.data):
        return False
    return AB.tick(self_mod, srv, conn, now)

def _members(st) -> list[int]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    out = []
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) > 0:
            out.append(_int(m.get("uid")))
    if MOCK_UID not in out:
        out.insert(0, MOCK_UID)
    return out


def _flush(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def _grant(st, pairs, reason: str):
    pp = [(int(a), int(b)) for a, b in _pairs(pairs)]
    if not pp:
        return [], [], []
    return experts._grant_pairs(st, pp, reason)


def _grant_pushes(res_add, bag_add) -> list:
    ps = []
    if res_add:
        ps.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        ps.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return ps


def _add_record(sw: dict, rec_type: int, uid: int, target_uid: int = 0, old_legion: int = 0,
                legion: int = 0, operator: int = 0, old_index=None, new_index=None,
                now: int = 0, old_state: int = 0) -> dict:
    rid = _int(sw.get("next_record"), 1) + 1
    sw["next_record"] = rid
    rec = {"id": rid, "type": int(rec_type), "uid": int(uid), "target_uid": int(target_uid),
           "old_legion": int(old_legion), "legion": int(legion), "operator": int(operator),
           "old_index": [int(x) for x in (old_index or [])],
           "new_index": [int(x) for x in (new_index or [])], "time": int(now),
           "old_state": int(old_state)}
    recs = sw.setdefault("records", [])
    recs.append(rec)
    del recs[:-200]
    return rec


def _member_uids(st) -> list[int]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    uids = []
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) > 0:
            uids.append(_int(m.get("uid")))
    if MOCK_UID not in uids:
        uids.insert(0, MOCK_UID)
    return uids


def _active_task_ids(sw: dict, task_type: int) -> list[int]:
    cfg = config()
    groups = cfg.get("task_groups") or {}
    g = str(sw.get("reward_group") or 1)
    return [int(x) for x in ((groups.get(g) or {}).get(str(task_type)) or [])]


def _task_list_type(task_id: int) -> int:
    cfg = config()
    for types in (cfg.get("task_groups") or {}).values():
        for t, lst in types.items():
            if int(task_id) in [int(x) for x in lst]:
                return int(t)
    return 0


def on_progress(st, hook: str, amount: int, now: int | None = None) -> list[dict]:
    """Called by daily.add_progress for shared cross-activity task hooks."""
    hook_map = {"alliance_donate": {120}, "defeat_polar_terror": {160},
                "train_321": {158}, "train_322": {158}, "train_323": {158}}
    types = hook_map.get(str(hook))
    if not types or _int(amount) <= 0:
        return []
    now = _now() if now is None else int(now)
    changed = []
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        cfg = config()
        for ttype in (1, 2):
            q = sw["task_quests_day"] if ttype == 1 else sw["task_quests_week"]
            fin = sw["task_finish_day"] if ttype == 1 else sw["task_finish_week"]
            for tid in _active_task_ids(sw, ttype):
                if str(tid) in fin:
                    continue
                tdef = (cfg.get("tasks") or {}).get(str(tid)) or {}
                if _int(tdef.get("task_type")) not in types:
                    continue
                old = _int(q.get(str(tid)), 0)
                num = max(1, _int(tdef.get("num"), 1))
                new = min(num, old + _int(amount))
                if new != old:
                    q[str(tid)] = new
                    changed.append({"task_type": ttype, "id": tid, "progress": new})
        if changed:
            st.save()
    return changed


# ---------------------------------------------------------------------------
# alliance handlers
# ---------------------------------------------------------------------------

def _start(*names):
    def deco(fn):
        for n in names:
            features.handler(n)(fn)
        return fn
    return deco


@_start("req_alliance_arsenal_league_get_history")
def h_get_history(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    hist = []
    for h in (sw.get("history") or [])[-20:]:
        if isinstance(h, dict):
            hist.append(h)
    return ok(code=0, history=hist)


@_start("req_alliance_arsenal_league_vote")
def h_vote(srv, conn, req):
    req = req or {}
    now = _now()
    idxs = [_int(x) for x in (req.get("indexes") or []) if 1 <= _int(x) <= 5]
    if not idxs:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        if not info["vote_open"]:
            return ok(code=E_COND)
        votes = sw.setdefault("votes", {})
        for i in sorted(set(idxs)):
            votes[str(i)] = _int(votes.get(str(i))) + 1
        _add_record(sw, 0, MOCK_UID, old_index=[], new_index=sorted(set(idxs)), now=now)
        st.save()
        st.audit("arsenal_league_vote", category="activities",
                 before={"votes": len(votes)}, after={"votes": votes},
                 detail={"indexes": sorted(set(idxs)), "season": sw["season"], "ts": now})
        out_votes = dict(votes)
    return ok(code=0, votes=out_votes)


@_start("req_alliance_arsenal_league_vote_notice")
def h_vote_notice(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        sw["vote_notice_ts"] = now
        st.save()
        st.audit("arsenal_league_vote_notice", category="activities",
                 before={"vote_notice_ts": 0}, after={"vote_notice_ts": now},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_sign_up")
def h_sign_up(srv, conn, req):
    req = req or {}
    now = _now()
    legion = _int(req.get("legion"))
    idxs = sorted({_int(x) for x in (req.get("indexes") or []) if 1 <= _int(x) <= 5})
    max_legion = _int(((config().get("match_config") or {}).get("participate_legion_num") or [64])[0], 64)
    if not (1 <= legion <= max_legion) or not idxs:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        if not info["signup_open"]:
            return ok(code=E_COND)
        prev = sw.get("signup")
        old_legion = _int((prev or {}).get("legion"))
        old_idx = list((prev or {}).get("indexes") or [])
        sw["signup"] = {"legion": legion, "indexes": idxs, "ts": now}
        sw["legion_id"] = legion
        _add_record(sw, 1, MOCK_UID, old_legion=old_legion, legion=legion,
                    old_index=old_idx, new_index=idxs, now=now)
        st.save()
        st.audit("arsenal_league_sign_up", category="activities",
                 before={"signup": prev}, after={"signup": sw["signup"]},
                 detail={"indexes": idxs, "legion": legion, "season": sw["season"], "ts": now})
        if prev is None:
            try:
                import puzzle as _puzzle
                _puzzle.on_event(st, "arsenal_selected", 1, now)
            except Exception:  # noqa: BLE001
                pass
    return ok(code=0)


@_start("req_alliance_arsenal_league_ask_for_battle")
def h_ask_battle(srv, conn, req):
    req = req or {}
    now = _now()
    legion = _int(req.get("legion"))
    if not (1 <= legion <= 64):
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        prev = (sw.setdefault("ask_battle", {}) or {}).get(str(MOCK_UID))
        sw["ask_battle"][str(MOCK_UID)] = {"legion": legion, "ts": now}
        _add_record(sw, 2, MOCK_UID, target_uid=MOCK_UID, legion=legion, now=now)
        st.save()
        st.audit("arsenal_league_ask_for_battle", category="activities",
                 before={"ask": prev}, after={"ask": sw["ask_battle"][str(MOCK_UID)]},
                 detail={"legion": legion, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_forbid_for_battle")
def h_forbid_battle(srv, conn, req):
    req = req or {}
    now = _now()
    infos = _dicts(req.get("infos"))
    if not infos:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        forb = sw.setdefault("forbid_legions", {})
        before = dict(forb)
        for it in infos:
            lg = _int(it.get("legion"))
            state = _int(it.get("state"))
            if lg <= 0 or state not in (0, 1):
                return ok(code=E_COND)
            if state == 1:
                forb[str(lg)] = True
            else:
                forb.pop(str(lg), None)
        _add_record(sw, 2, MOCK_UID, now=now)
        st.save()
        st.audit("arsenal_league_forbid_for_battle", category="activities",
                 before={"forbid_legions": before}, after={"forbid_legions": dict(forb)},
                 detail={"infos": infos, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_dispatch_operator")
def h_dispatch_operator(srv, conn, req):
    req = req or {}
    now = _now()
    uid = _int(req.get("uid"))
    op = _int(req.get("operator"))
    legion = _int(req.get("legion"))
    if uid <= 0 or op not in (1, 2, 3, 4) or not (0 <= legion <= 64):
        return ok(code=E_COND)
    if uid not in _member_uids(srv.state):
        return ok(code=E_COND)
    st = srv.state
    mc = config().get("match_config") or {}
    max_fight = _int(mc.get("battle_quantity_limit"), 30)
    max_sub = _int(mc.get("substitute_quantity_limit"), 20)
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        mem = sw.setdefault("battle_members", {})
        old_state = _int(mem.get(str(uid)))
        fight_n = sum(1 for v in mem.values() if _int(v) == 1)
        sub_n = sum(1 for v in mem.values() if _int(v) == 2)
        if op == 1:
            if old_state == 1:
                pass
            elif fight_n >= max_fight:
                return ok(code=E_COND)
            else:
                mem[str(uid)] = 1
        elif op == 2:
            if old_state == 1:
                mem.pop(str(uid), None)
        elif op == 3:
            if old_state == 2:
                pass
            elif sub_n >= max_sub:
                return ok(code=E_COND)
            else:
                mem[str(uid)] = 2
        else:  # 4 cancel substitute
            if old_state == 2:
                mem.pop(str(uid), None)
        _add_record(sw, 2, MOCK_UID, target_uid=uid, legion=legion, operator=op,
                    now=now, old_state=old_state)
        st.save()
        st.audit("arsenal_league_dispatch_operator", category="activities",
                 before={"uid": uid, "state": old_state, "fight": fight_n, "sub": sub_n},
                 after={"uid": uid, "state": _int(mem.get(str(uid))),
                        "fight": sum(1 for v in mem.values() if _int(v) == 1),
                        "sub": sum(1 for v in mem.values() if _int(v) == 2)},
                 detail={"operator": op, "legion": legion, "max_fight": max_fight,
                         "max_sub": max_sub, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_onekey_dispatch")
def h_onekey_dispatch(srv, conn, req):
    req = req or {}
    now = _now()
    legion = _int(req.get("legion"))
    if not (1 <= legion <= 64):
        return ok(code=E_COND)
    except_uids = set()
    for e in _dicts(req.get("except")):
        if e.get("v"):
            except_uids.add(_int(e.get("uid")))
    st = srv.state
    mc = config().get("match_config") or {}
    max_fight = _int(mc.get("battle_quantity_limit"), 30)
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        mem = sw.setdefault("battle_members", {})
        fight_n = sum(1 for v in mem.values() if _int(v) == 1)
        dispatched = 0
        for uid in _member_uids(st):
            if uid in except_uids:
                continue
            if _int(mem.get(str(uid))) == 1:
                continue
            if fight_n >= max_fight:
                break
            mem[str(uid)] = 1
            fight_n += 1
            dispatched += 1
        _add_record(sw, 3, MOCK_UID, legion=legion, now=now)
        st.save()
        st.audit("arsenal_league_onekey_dispatch", category="activities",
                 before={"fight": fight_n - dispatched}, after={"fight": fight_n},
                 detail={"legion": legion, "dispatched": dispatched,
                         "except": sorted(except_uids), "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_send_vote_mail", "req_alliance_arsenal_league_send_request_mail")
def h_send_mail(srv, conn, req):
    req = req or {}
    now = _now()
    uids = [_int(u) for u in (req.get("uids") or []) if _int(u) > 0]
    if not uids:
        return ok(code=E_COND)
    st = srv.state
    kind = "vote_mail" if (req.get("_kind") == "vote" or False) else "mail"
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        sw.setdefault("mail_log", []).append({"uids": uids, "ts": now})
        sw["mail_log"] = sw["mail_log"][-100:]
        st.save()
        st.audit("arsenal_league_send_mail", category="activities",
                 before={"mails": len(sw["mail_log"]) - 1},
                 after={"mails": len(sw["mail_log"])},
                 detail={"uids": uids, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_league_records")
def h_records(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    return ok(code=0, records=list(sw.get("records") or []))


@_start("req_alliance_arsenal_league_power_strike_score")
def h_power_score(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    scores = [{"uid": _int(uid), "info": {"strike_score": _int(sc)}}
              for uid, sc in sorted((sw.get("power_strike") or {}).items(), key=lambda kv: _int(kv[0]))]
    return ok(code=0, scores=scores)


@_start("req_alliance_arsenal_league_login_weekly")
def h_login_weekly(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        n = len(sw.get("login_days") or [])
    return ok(code=0, count=n)


@_start("req_alliance_arsenal_league_get_participant_uids")
def h_participants(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    return ok(code=0, uid_set=[{"k": _int(uid), "v": True}
                               for uid in sorted((sw.get("battle_members") or {}).keys(),
                                                 key=lambda x: _int(x))])


# ---------------------------------------------------------------------------
# tasks
# ---------------------------------------------------------------------------

@_start("req_arsenal_league_task_reward")
def h_task_reward(srv, conn, req):
    req = req or {}
    now = _now()
    ttype = _int(req.get("type"), 1)
    tid = _int(req.get("task_id"))
    if ttype not in (1, 2) or tid <= 0:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        active = _active_task_ids(sw, ttype)
        if tid not in active:
            return ok(code=E_COND)
        q = sw["task_quests_day"] if ttype == 1 else sw["task_quests_week"]
        fin = sw["task_finish_day"] if ttype == 1 else sw["task_finish_week"]
        cfg = config()
        tdef = (cfg.get("tasks") or {}).get(str(tid)) or {}
        if tid <= 0 or not tdef:
            return ok(code=E_COND)
        if str(tid) in fin:
            return ok(code=E_COND)
        prog = _int(q.get(str(tid)), 0)
        num = max(1, _int(tdef.get("num"), 1))
        if prog < num:
            return ok(code=E_COND)
        pairs = _pairs(tdef.get("reward") or [])
        out, res_add, bag_add = _grant(st, pairs, "arsenal_league_task_reward")
        fin[str(tid)] = True
        st.save()
        st.audit("arsenal_league_task_reward", category="activities",
                 before={"task_id": tid, "type": ttype, "progress": prog, "claimed": False},
                 after={"task_id": tid, "type": ttype, "claimed": True},
                 detail={"reward": out, "season": sw.get("season"),
                         "reward_group": sw.get("reward_group"), "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    _flush(srv, conn, pushes)
    return ok(code=0)


# ---------------------------------------------------------------------------
# guess (betting with real item consumption; payouts not modeled)
# ---------------------------------------------------------------------------

def _guess(sw: dict) -> dict:
    g = sw.setdefault("guess", {})
    g.setdefault("winner_bets", {})
    g.setdefault("champion_bets", {})
    g.setdefault("pools", {})
    g.setdefault("history", [])
    return g


def _guess_cfg() -> dict:
    return config().get("guess") or {}


@_start("req_arsenal_league_guess_bet_winner")
def h_guess_winner(srv, conn, req):
    req = req or {}
    now = _now()
    gid = _int(req.get("group_id"))
    match_id = _int(req.get("match_id"))
    side = _int(req.get("side"))
    num = _int(req.get("num"))
    gc = _guess_cfg()
    item = _int(gc.get("competition_guess_item"), 700024)
    mn, mx = _int(gc.get("competition_guess_min_num"), 1), _int(gc.get("competition_guess_max_num"), 10000)
    limit = _int(gc.get("competition_guess_num_limit"), 3)
    if match_id <= 0 or side not in (1, 2) or num < mn or num > mx:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        gid = gid if gid > 0 else _int(sw.get("group_id"), 1)
        g = _guess(sw)
        bets = g["winner_bets"].setdefault(str(gid), {})
        key = str(match_id)
        if ("%s:%s" % (gid, match_id)) in (sw.get("match_results") or {}):
            return ok(code=E_COND)
        prev = bets.get(key)
        if prev and _int(prev.get("side")) != side:
            return ok(code=E_COND)
        new_total = _int((prev or {}).get("amount")) + num
        if new_total > mx:
            return ok(code=E_COND)
        if prev is None and len(bets) >= limit:
            return ok(code=E_COND)
        have = st.item_count(item)
        if have < num:
            return ok(code=E_ITEM)
        st.add_item(item, -num)
        bets[key] = {"side": side, "amount": new_total, "ts": _int((prev or {}).get("ts"), now)}
        pools = g["pools"].setdefault(str(gid), {}).setdefault(key, {"1": 0, "2": 0})
        pools[str(side)] = _int(pools.get(str(side))) + num
        g["history"].append({"kind": "winner", "group_id": gid, "match_id": match_id,
                             "side": side, "num": num, "ts": now})
        g["history"] = g["history"][-200:]
        st.save()
        st.audit("arsenal_league_guess_winner", category="activities",
                 before={"item": item, "have": have, "bet": prev},
                 after={"have": have - num, "bet": bets[key], "pools": pools},
                 detail={"num": num, "side": side, "match_id": match_id, "group_id": gid, "ts": now})
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "match_stake", num, now)
        except Exception:  # noqa: BLE001
            pass
        attend = sum(1 for v in bets.values() if isinstance(v, dict))
        pushes = [("notify_backpack_update", {"type": "del", "data": [{"id": item, "count": num}]})]
        info = {"match_id": match_id, "attend_num": attend,
                "sides": [_int(pools.get("1")), _int(pools.get("2"))]}
    _flush(srv, conn, pushes)
    return ok(code=0, info=info)


def _settle_winner_bets(st, sw: dict, gid: int, now: int, only_match: int = 0) -> list:
    g = _guess(sw)
    bets = g["winner_bets"].get(str(gid)) or {}
    pools_all = g["pools"].get(str(gid)) or {}
    pushes, audits = [], []
    for mid_s, b in sorted(bets.items(), key=lambda kv: _int(kv[0])):
        mid = _int(mid_s)
        if only_match and mid != int(only_match):
            continue
        if not isinstance(b, dict) or b.get("paid"):
            continue
        winner = _match_winner(sw, gid, mid)
        amount = _int(b.get("amount"))
        # public TAL rules: right call pays back double the stake; wrong call
        # refunds half the stake (nothing if only 1 was staked)
        if _int(b.get("side")) == winner:
            payout = amount * 2
            won = True
        else:
            payout = amount // 2
            won = False
        if payout > 0:
            out, res_add, bag_add = _grant(st, [(700024, payout)], "arsenal_league_guess_payout")
            pushes += _grant_pushes(res_add, bag_add)
        else:
            out = []
        b["paid"] = True
        b["payout"] = payout
        b["profit"] = payout - amount
        audits.append({"match_id": mid, "side": _int(b.get("side")),
                       "amount": amount, "winner_side": winner, "payout": payout,
                       "profit": payout - amount, "won": won})
    if audits:
        st.save()
        st.audit("arsenal_league_guess_payout", category="activities",
                 before={"group_id": gid, "settled": len(audits)},
                 after={"results": [(a["match_id"], a["winner_side"], a["payout"]) for a in audits]},
                 detail={"bets": audits, "ts": now})
    return pushes


@_start("req_arsenal_league_guess_get_winner_bet_info")
def h_guess_winner_info(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        ensure_state(st, now)
        sw = _state(st)
        gid = _int(req.get("group_id"), _int(sw.get("group_id"), 1))
        pushes = _settle_winner_bets(st, sw, gid, now)
        g = _guess(sw)
        wanted = {_int(x) for x in (req.get("matches") or []) if _int(x) > 0}
        bets = (g["winner_bets"].get(str(gid)) or {})
        pools_all = g["pools"].get(str(gid)) or {}
        infos, self_info = [], []
        for mid_s, b in sorted(bets.items(), key=lambda kv: _int(kv[0])):
            mid = _int(mid_s)
            if wanted and mid not in wanted:
                continue
            pl = pools_all.get(mid_s) or {"1": 0, "2": 0}
            infos.append({"match_id": mid, "attend_num": len(bets),
                          "sides": [_int(pl.get("1")), _int(pl.get("2"))]})
            self_info.append({"match_id": mid, "side": _int(b.get("side")),
                              "num": _int(b.get("amount")), "profit": _int(b.get("profit"), 0)})
    _flush(srv, conn, pushes)
    return ok(code=0, infos=infos, self_info=self_info)


@_start("req_arsenal_league_guess_get_winner_bet_history")
def h_guess_winner_history(srv, conn, req):
    st = srv.state
    now = _now()
    pushes = []
    with st.lock:
        ensure_state(st, now)
        sw = _state(st)
        g = _guess(sw)
        for gid_s in (g["winner_bets"] or {}).keys():
            pushes += _settle_winner_bets(st, sw, _int(gid_s), now)
        out = []
        for gid_s, bets in (g["winner_bets"] or {}).items():
            rows = []
            for mid_s, b in sorted((bets or {}).items(), key=lambda kv: _int(kv[0])):
                rows.append({"match_id": _int(mid_s), "side": _int(b.get("side")),
                             "num": _int(b.get("amount")), "profit": _int(b.get("profit"), 0),
                             "bet_time": _int(b.get("ts"))})
            out.append({"group_id": _int(gid_s), "match_bet_infos": rows})
    _flush(srv, conn, pushes)
    return ok(code=0, infos=out)


@_start("req_arsenal_league_guess_bet_champion")
def h_guess_champion(srv, conn, req):
    req = req or {}
    now = _now()
    gid = _int(req.get("group_id"))
    aid = _int(req.get("aid"))
    legion_id = _int(req.get("legion_id"))
    num = _int(req.get("num"))
    gc = _guess_cfg()
    item = _int(gc.get("champion_guess_item"), 700025)
    mx = _int(gc.get("champion_guess_max_num"), 800)
    mn = _int(gc.get("competition_guess_min_num"), 1)
    if legion_id <= 0 or legion_id > 64 or aid <= 0 or num < mn or num > mx:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        day = _int(sw.get("day"), 1)
        cr = _champion_round_for_day(day)
        if cr is None:
            return ok(code=E_COND)
        ridx, mult = cr
        max_season = mx * len(_champion_round_mults())
        gid = gid if gid > 0 else _int(sw.get("group_id"), 1)
        g = _guess(sw)
        cbets = g["champion_bets"].setdefault(str(gid), {})
        key = str(legion_id)
        prev = cbets.get(key) if isinstance(cbets.get(key), dict) else None
        rounds = dict(prev.get("rounds") or {}) if prev else {}
        if prev and not rounds:
            rounds = {"1": _int(prev.get("total"))}
        new_round = _int(rounds.get(str(ridx))) + num
        if new_round > mx:
            return ok(code=E_COND)
        new_total = _int((prev or {}).get("total")) + num
        if new_total > max_season:
            return ok(code=E_COND)
        have = st.item_count(item)
        if have < num:
            return ok(code=E_ITEM)
        st.add_item(item, -num)
        rounds[str(ridx)] = new_round
        entry = {"legion_id": legion_id, "aid": aid, "total": new_total,
                 "rounds": rounds, "ts": _int((prev or {}).get("ts"), now)}
        cbets[key] = entry
        g["history"].append({"kind": "champion", "group_id": gid, "legion_id": legion_id,
                             "aid": aid, "num": num, "round": ridx, "multiplier": mult, "ts": now})
        g["history"] = g["history"][-200:]
        st.save()
        st.audit("arsenal_league_guess_champion", category="activities",
                 before={"item": item, "have": have, "bet": prev},
                 after={"have": have - num, "bet": entry},
                 detail={"num": num, "round": ridx, "multiplier": mult,
                         "legion_id": legion_id, "aid": aid, "group_id": gid, "ts": now})
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "champion_stake", num, now)
        except Exception:  # noqa: BLE001
            pass
        pushes = [("notify_backpack_update", {"type": "del", "data": [{"id": item, "count": num}]})]
        info = {"legion": {"legion_id": legion_id, "aid": aid, "kid": 1},
                "total_num": new_total, "is_lost": False, "kid": 1}
    _flush(srv, conn, pushes)
    return ok(code=0, info=info)


@_start("req_arsenal_league_guess_get_champion_bet_info")
def h_guess_champion_info(srv, conn, req):
    req = req or {}
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    gid = _int(req.get("group_id"), _int(sw.get("group_id"), 1))
    g = _guess(sw)
    cbets = g["champion_bets"].get(str(gid)) or {}
    wanted = {_int(x) for x in (req.get("alliance_legion_list") or []) if _int(x) > 0}
    infos, self_info = [], []
    for lg_s, b in sorted(cbets.items(), key=lambda kv: _int(kv[0])):
        lg = _int(lg_s)
        if wanted and lg not in wanted:
            continue
        infos.append({"legion": {"legion_id": lg, "aid": _int(b.get("aid")), "kid": 1},
                      "total_num": _int(b.get("total")), "is_lost": False, "kid": 1})
        rnds = _champion_bet_rounds(b)
        self_info.append({"alliance_legion_id": lg,
                          "round_num": [{"k": k, "v": v} for k, v in sorted(rnds.items())]})
    champ = _champion_legion(sw, gid)
    ckey = "%s:%s" % (sw.get("season"), gid)
    settled = _int(sw.get("day"), 1) >= 20
    not_rew = bool(settled and str(champ) in cbets and ckey not in (sw.get("champion_claimed") or []))
    return ok(code=0, infos=infos, self_info=self_info, not_rewarded=not_rew)


@_start("req_arsenal_league_guess_get_champion_bet_history")
def h_guess_champion_history(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    g = _guess(sw)
    out = []
    for gid_s, cbets in (g["champion_bets"] or {}).items():
        rows = []
        for lg_s, b in sorted((cbets or {}).items(), key=lambda kv: _int(kv[0])):
            rows.append({"legion": {"legion_id": _int(lg_s), "aid": _int(b.get("aid")), "kid": 1},
                         "is_lost": False,
                         "round_detail": [{"k": 1, "v": _int(b.get("total"))}],
                         "bet_time": _int(b.get("ts"))})
        out.append({"group_id": _int(gid_s), "legion_bet_infos": rows})
    return ok(code=0, infos=out)


@_start("req_arsenal_league_guess_get_champion_bet_get_champion_reward")
def h_guess_champion_reward(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if _int(sw.get("day"), 1) < 20:
            # champion is only decided after the final match (day 19); settle phase starts day 20
            return ok(code=E_COND)
        gid = _int(req.get("group_id"), _int(sw.get("group_id"), 1))
        g = _guess(sw)
        cbets = g["champion_bets"].get(str(gid)) or {}
        champ = _champion_legion(sw, gid)
        bet = cbets.get(str(champ))
        if not isinstance(bet, dict):
            return ok(code=E_COND)
        ckey = "%s:%s" % (sw.get("season"), gid)
        claimed = sw.setdefault("champion_claimed", [])
        if ckey in claimed:
            return ok(code=E_COND)
        mults = _champion_round_mults()
        rounds = _champion_bet_rounds(bet)
        payout = sum(amount * (mults[i - 1] if 0 < i <= len(mults) else 1)
                     for i, amount in rounds.items())
        amount = _int(bet.get("total"))
        out, res_add, bag_add = _grant(st, [(700025, payout)], "arsenal_league_guess_champion_reward")
        claimed.append(ckey)
        st.save()
        st.audit("arsenal_league_guess_champion_reward", category="activities",
                 before={"group_id": gid, "champion": champ, "bet": amount,
                         "rounds": rounds, "claimed": False},
                 after={"payout": payout, "mults": mults, "claimed": True},
                 detail={"reward": out, "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    _flush(srv, conn, pushes)
    return ok(code=0)


@_start("req_arsenal_league_guess_get_rank")
def h_guess_rank(srv, conn, req):
    return ok(code=0, list_data=[], self_rank=0, self_rank_data={})


# ---------------------------------------------------------------------------
# honor / kingdom reward
# ---------------------------------------------------------------------------

@_start("req_arsenal_league_honor_kingdom_reward")
def h_kingdom_reward(srv, conn, req):
    req = req or {}
    now = _now()
    rank = _int(req.get("rank"))
    gid = _int(req.get("group_id"))
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        own_rank = _own_kingdom_rank(sw)
        if rank != own_rank:
            return ok(code=E_COND)
        gid = gid if gid > 0 else _int(sw.get("group_id"), 1)
        key = "%s:%s" % (sw["season"], gid)
        claimed = sw.setdefault("kingdom_claimed", [])
        if key in claimed:
            return ok(code=E_COND)
        row = next((r for r in (config().get("kingdom_reward") or []) if _int(r.get("rank")) == rank), None)
        if row is None:
            return ok(code=E_COND)
        pairs = _pairs(row.get("reward") or [])
        out, res_add, bag_add = _grant(st, pairs, "arsenal_league_kingdom_reward")
        claimed.append(key)
        st.save()
        st.audit("arsenal_league_kingdom_reward", category="activities",
                 before={"season": sw["season"], "group_id": gid, "rank": rank, "claimed": False},
                 after={"season": sw["season"], "group_id": gid, "rank": rank, "claimed": True},
                 detail={"reward": out, "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    _flush(srv, conn, pushes)
    return ok(code=0)


@_start("req_arsenal_league_honor_alliance_rank", "req_arsenal_league_honor_mvp_info")
def h_honor_read(srv, conn, req):
    return ok(code=0, data=[])


# ---------------------------------------------------------------------------
# read-only match endpoints
# ---------------------------------------------------------------------------

@_start("req_arsenal_league_schedule")
def h_schedule(srv, conn, req):
    ensure_state(srv.state)
    return ok(code=0, total_round=0, duel_legions=[], match_results=[])


@_start("req_arsenal_league_match_info")
def h_match_info(srv, conn, req):
    return ok(code=0)


@_start("req_arsenal_league_match_infos_8_stage")
def h_match_infos_stage(srv, conn, req):
    return ok(code=0, match_infos=[])


@_start("req_arsenal_league_refresh_match_info")
def h_refresh_match_info(srv, conn, req):
    return ok(code=0, match_infos=[])


@_start("req_arsenal_league_legion_match_info")
def h_legion_match_info(srv, conn, req):
    return ok(code=0)


@_start("req_arsenal_league_legion_rank",
        "req_arsenal_league_legion_score_rank")
def h_legion_rank(srv, conn, req):
    return ok(code=0, list_data=[], self_rank=0, self_rank_data={})


@_start("req_arsenal_league_last_battle_reuslt")
def h_last_result(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        cheat = sw.get("_cheat") if isinstance(sw.get("_cheat"), dict) else {}
        day = _int(sw.get("day"), 1)
        force = bool(cheat.get("battle")) and _int(cheat.get("day"), 0) == day
        lm = _last_match(info, now, force=force)
        if lm is None:
            return ok(code=E_COND)
        stage, rnd, match_day = lm
        rg = _int(sw.get("reward_group"), 1)
        season = _int(sw.get("season"), 1)
        mid = 1000000 * season + 10000 * rg + 100 * stage + rnd
        winner = _match_winner(sw, rg, mid)
        win = winner == 1
        eng_key = "%s:%s" % (rg, mid)
        eng_info = (sw.get("match_engine") or {}).get(eng_key)
        mc = config().get("match_config") or {}
        if stage == 6:
            wkey, lkey = "winner_reward02", "loser_reward02"
        else:
            wkey, lkey = "winner_reward", "loser_reward"
        legion_pairs = _flat_pairs(mc.get(wkey if win else lkey) or [])
        try:
            gear = max(1, int(live_state.compute_power(st.data)))
        except Exception:  # noqa: BLE001
            gear = 1
        prow = _personal_reward_row(stage, rg, 1 if win else 2, gear)
        personal_pairs = _pairs((prow or {}).get("reward") or [])
        ckey = "%s:%s:%s:%s" % (season, rg, stage, rnd)
        claimed = sw.setdefault("battle_claims", [])
        first = ckey not in claimed
        if first:
            out1, res1, bag1 = _grant(st, legion_pairs, "arsenal_league_battle_legion_reward")
            out2, res2, bag2 = _grant(st, personal_pairs, "arsenal_league_battle_personal_reward")
            claimed.append(ckey)
            st.save()
            st.audit("arsenal_league_battle_result_reward", category="activities",
                     before={"season": season, "reward_group": rg, "stage": stage, "round": rnd,
                             "match_day": match_day, "match_id": mid, "winner_side": winner,
                             "claimed": False},
                     after={"claimed": True, "gear": gear, "won": win,
                            "personal_row_gear": _int((prow or {}).get("gear"))},
                     detail={"legion_reward": out1, "personal_reward": out2,
                             "reward_key": wkey if win else lkey,
                             "battle": (eng_info or {}).get("meta") if isinstance(eng_info, dict) else None,
                             "ts": now})
            pushes = _grant_pushes(res1, bag1) + _grant_pushes(res2, bag2)
        else:
            # recompute display pairs without granting again
            def _merge(ps):
                d = {}
                for a, b in ps:
                    d[a] = d.get(a, 0) + b
                return [{"k": int(a), "v": int(b)} for a, b in d.items()]
            out1, out2 = _merge(legion_pairs), _merge(personal_pairs)
        if isinstance(eng_info, dict) and _int(eng_info.get("own_score"), 0) > 0:
            own_score = _int(eng_info.get("own_score"))
            enemy_score = _int(eng_info.get("enemy_score"))
            if win:
                own_score = max(own_score, enemy_score + 1)
            elif not win:
                enemy_score = max(enemy_score, own_score + 1)
        else:
            own_score = 1000 + (_hash_n(season, rg, stage, rnd, "own_score") % 900)
            enemy_score = 1000 + (_hash_n(season, rg, stage, rnd, "enemy_score") % 900)
            if win:
                own_score = max(own_score, enemy_score + 1 + (_hash_n(season, rg, stage, rnd, "lead") % 500))
            else:
                enemy_score = max(enemy_score, own_score + 1 + (_hash_n(season, rg, stage, rnd, "lead") % 500))
        a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
        lg = _int(sw.get("legion_id"), 1)
        own_side = {"aid": _int(a.get("aid"), MOCK_AID), "kid": live_state.WORLD_KID, "side": 1,
                    "info": {"aid": _int(a.get("aid"), MOCK_AID), "kid": live_state.WORLD_KID,
                             "abbr": str(a.get("abbr") or "MOCK"),
                             "name": str(a.get("name") or "Mock Alliance"),
                             "flag": 1, "flag_bg": 1},
                    "overview": {"score": own_score, "ctrl_time": 0, "sum_kill_score": own_score // 2,
                                 "occupy_score": own_score // 4, "pickup_score": 0,
                                 "collect_score": 0, "def_zombie_count": 0},
                    "count": max(1, sum(1 for v in (sw.get("battle_members") or {}).values() if _int(v) == 1)),
                    "legion_id": lg}
        enemy_side = {"aid": 90001 + (lg % 64), "kid": live_state.WORLD_KID, "side": 2,
                      "info": {"aid": 90001 + (lg % 64), "kid": live_state.WORLD_KID,
                               "abbr": "ENMY", "name": "Enemy Legion %d" % (1 + (lg % 64)),
                               "flag": 1, "flag_bg": 1},
                      "overview": {"score": enemy_score, "ctrl_time": 0, "sum_kill_score": enemy_score // 2,
                                   "occupy_score": enemy_score // 4, "pickup_score": 0,
                                   "collect_score": 0, "def_zombie_count": 0},
                      "count": 1, "legion_id": 1 + (lg % 10)}
        vs = {"value": own_score, "avg": own_score, "max": own_score, "is_new_record": first}
        player = {k: dict(vs) for k in ("score", "kill_num", "wound_num", "heal_num", "kill_score",
                                        "occupy_score", "pickup_score", "collect_score")}
        result = {"winner_side": winner, "sides": [own_side, enemy_side],
                  "mvp": {"uid": MOCK_UID, "score": own_score, "side": 1,
                          "name": str(a.get("name") or "Mock Alliance"), "image": 0,
                          "upload_image": ""},
                  "is_rematch": False}
        frac = _int(sw.get("fraction"), 0)
        add_frac = 500 if win else 200
        sw["fraction"] = frac + add_frac if first else frac
        if first:
            st.save()
        alliance = {"side": 1, "add_fraction": add_frac if first else 0,
                    "fraction_new": _int(sw.get("fraction"), 0)}
        like_uids = []
    _flush(srv, conn, pushes)
    return ok(code=0, result=result, alliance=alliance, player=player,
              legion_reward=out1, personal_reward=out2, like_uids=like_uids)

@_start("req_arsenal_league_like_mvp")
def h_like_mvp(srv, conn, req):
    return ok(code=0, like_uids=[])


@_start("req_arsenal_league_like_mvp_watch")
def h_like_mvp_watch(srv, conn, req):
    return ok(code=0)


def _alliance_infos(st, sw: dict, now: int) -> list[dict]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    lg = _int(sw.get("legion_id"), 1)
    sc = sw.get("battle_score") if isinstance(sw.get("battle_score"), dict) else {}
    own = {"side": 1, "aid": _int(a.get("aid"), MOCK_AID), "kid": live_state.WORLD_KID,
           "abbr": str(a.get("abbr") or "MOCK"), "aname": str(a.get("name") or "Mock Alliance"),
           "flag": 1, "flag_bg": 1, "legion_id": lg, "score": _int(sc.get("1"))}
    enemy_lg = 1 + (lg % 16)
    enemy = {"side": 2, "aid": AB.enemy_aid(sw), "kid": live_state.WORLD_KID,
             "abbr": "ENMY", "aname": "Enemy Legion %d" % enemy_lg,
             "flag": 1, "flag_bg": 1, "legion_id": enemy_lg, "score": _int(sc.get("2"))}
    return [own, enemy]


def _enter_data(st, sw: dict, info: dict, now: int) -> dict:
    mc = config().get("match_config") or {}
    free_max = _int(mc.get("relocation_free_max_count"), 1)
    move_num = _int(sw.get("move_num"), 0)
    reloc_cd = _int(mc.get("relocation_free_cd"), 720)
    if AB.own_holds_type(sw, AB.TRANSIT_TYPE):
        reloc_cd = reloc_cd // 2
    return {
        "city_point": dict(sw.get("city_point") or {"x": 512, "y": 512}),
        "starttime": _int(info.get("battle_start"), now),
        "endtime": _int(info.get("battle_end"), now),
        "alliance_infos": _alliance_infos(st, sw, now),
        "move_city_free": {"count": max(0, free_max - move_num),
                           "next_calc_ts": int(now) + reloc_cd, "move_num": move_num},
        "chat_room_id": 0, "state": 1,
        "aid": _int(((st.data.get("alliance") or {}) if isinstance(st.data.get("alliance"), dict) else {}).get("aid"), MOCK_AID),
        "burn_down_flag": False, "side": 1, "free_heal_cnt": _int(sw.get("free_heal_cnt"), 0),
    }


@_start("req_arsenal_league_enter_battlefield")
def h_enter_battlefield(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        if not info["battle_active"] and not (isinstance(sw.get("_cheat"), dict) and sw["_cheat"].get("battle")):
            return ok(code=E_COND)
        was = bool(sw.get("in_war"))
        sw["in_war"] = True
        sw["battle_end_ts"] = _int(info.get("battle_end"), now)
        AB.ensure(self_mod, st, sw, now, info)
        AB.accrue(self_mod, st, sw, now, info)
        st.save()
        if not was:
            st.audit("arsenal_league_enter_battlefield", category="activities",
                     before={"in_war": False}, after={"in_war": True,
                                                       "endtime": sw["battle_end_ts"]},
                     detail={"phase": info["phase"], "day": info["day"],
                             "stage": info["stage"], "round": info["round"],
                             "season": sw["season"], "ts": now})
        data = _enter_data(st, sw, info, now)
        epushes = AB.enter_pushes(self_mod, sw, now)
    for _name, _payload in epushes:
        push(srv, conn, _name, _payload)
    return ok(code=0, **data)


@_start("req_arsenal_league_exit_battlefield")
def h_exit_battlefield(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        was = bool(sw.get("in_war"))
        sw["in_war"] = False
        AB.on_exit(self_mod, st, sw, now)
        sw["last_exit_ts"] = now
        st.save()
        if was:
            st.audit("arsenal_league_exit_battlefield", category="activities",
                     before={"in_war": True, "marches": len(sw.get("marches") or {})},
                     after={"in_war": False}, detail={"ts": now})
        mc = config().get("match_config") or {}
        cool = _int(mc.get("battle_quit_cooling_time"), 720)
    return ok(code=0, state=0, re_enter_battlefield_cd_entime=now + cool)


@_start("req_arsenal_league_move_city")
def h_move_city(srv, conn, req):
    req = req or {}
    now = _now()
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    if not (1 <= x <= 1023 and 1 <= y <= 1023):
        return ok(code=E_COND)
    st = srv.state
    mc = config().get("match_config") or {}
    free_max = _int(mc.get("relocation_free_max_count"), 1)
    with st.lock:
        sw = _state(st)
        if not sw.get("in_war"):
            return ok(code=E_COND)
        move_num = _int(sw.get("move_num"), 0)
        cost_item = 610102
        used_item = 0
        if move_num >= free_max:
            if st.item_count(cost_item) < 1:
                return ok(code=E_ITEM)
            st.add_item(cost_item, -1)
            used_item = 1
        old_pt = dict(sw.get("city_point") or {"x": 512, "y": 512})
        sw["city_point"] = {"x": x, "y": y}
        sw["move_num"] = move_num + 1
        st.save()
        st.audit("arsenal_league_move_city", category="activities",
                 before={"city_point": old_pt, "move_num": move_num},
                 after={"city_point": sw["city_point"], "move_num": sw["move_num"]},
                 detail={"free_max": free_max, "used_item": used_item,
                         "cost_item": cost_item if used_item else 0, "ts": now})
        pushes = [("notify_backpack_update", {"type": "del", "data": [{"id": cost_item, "count": 1}]})] if used_item else []
        mn = sw["move_num"]
    _flush(srv, conn, pushes)
    return ok(code=0, point={"x": x, "y": y}, move_num=mn)


# ---------------------------------------------------------------------------
# cheats (admin/test only)
# ---------------------------------------------------------------------------

@_start("req_cheat_open_arsenal_league_battlefield")
def h_cheat_open(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["_cheat"] = {"battle": True, "day": 7}
        sw["in_war"] = False
        _info(sw, now)
        st.save()
        st.audit("arsenal_league_cheat_open", category="cheat",
                 before={"cheat": None}, after={"cheat": sw["_cheat"]}, detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_close_arsenal_league_battlefield", "req_cheat_arsenal_league_close_activity")
def h_cheat_close(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        prev = sw.get("_cheat")
        sw["_cheat"] = None
        sw["in_war"] = False
        sw["marches"] = {}
        _sync_calendar(st, sw, now)
        st.save()
        st.audit("arsenal_league_cheat_close", category="cheat",
                 before={"cheat": prev}, after={"cheat": None, "in_war": False},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_enter_arsenal_league_battlefield")
def h_cheat_enter(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["_cheat"] = {"battle": True, "day": 7}
        info = _info(sw, now)
        sw["in_war"] = True
        sw["battle_end_ts"] = _int(info.get("battle_end"), now)
        AB.ensure(self_mod, st, sw, now, info)
        AB.accrue(self_mod, st, sw, now, info)
        st.save()
        st.audit("arsenal_league_cheat_enter", category="cheat",
                 before={"in_war": False}, after={"in_war": True, "cheat": sw["_cheat"]},
                 detail={"ts": now})
        data = _enter_data(st, sw, info, now)
    return ok(code=0, **data)


@_start("req_cheat_arsenal_league_next_stage")
def h_cheat_next_stage(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        cur = sw.get("_cheat") if isinstance(sw.get("_cheat"), dict) else {}
        cur_day = _int(cur.get("day"), _int(sw.get("day"), 1))
        nxt = cur_day + 1
        if nxt > CYCLE_DAYS:
            nxt = 1
        battle = nxt in (7, 9, 11, 13, 15, 17, 19)
        sw["_cheat"] = {"day": nxt, "battle": battle}
        info = _info(sw, now)
        sw.update({"day": info["day"], "phase": info["phase"],
                   "stage": info["stage"], "round": info["round"]})
        st.save()
        st.audit("arsenal_league_cheat_next_stage", category="cheat",
                 before={"day": cur_day}, after={"day": nxt, "battle": battle},
                 detail={"ts": now})
        stage = info["stage"]
    return ok(code=0, cur_stage=stage)


@_start("req_cheat_finish_arsenal_league_task_process")
def h_cheat_finish_task(srv, conn, req):
    req = req or {}
    now = _now()
    tid = _int(req.get("task_id"))
    ttype = _int(req.get("type"), _task_list_type(tid) or 1)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync_calendar(st, sw, now)
        if ttype not in (1, 2) or tid not in _active_task_ids(sw, ttype):
            return ok(code=E_COND)
        tdef = (config().get("tasks") or {}).get(str(tid)) or {}
        num = max(1, _int(tdef.get("num"), 1))
        q = sw["task_quests_day"] if ttype == 1 else sw["task_quests_week"]
        old = _int(q.get(str(tid)), 0)
        q[str(tid)] = num
        st.save()
        st.audit("arsenal_league_cheat_finish_task", category="cheat",
                 before={"task_id": tid, "type": ttype, "progress": old},
                 after={"task_id": tid, "type": ttype, "progress": num},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_arsenal_league_cheat_legion_sign_up")
def h_cheat_legion_sign_up(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sg = sw.get("signup") if isinstance(sw.get("signup"), dict) else {}
        sg.setdefault("legion", _int(sw.get("legion_id"), 1))
        sg.setdefault("indexes", [1])
        sg["ts"] = now
        sg["cheat_cnt"] = _int(req.get("cnt"), 1)
        sw["signup"] = sg
        st.save()
        st.audit("arsenal_league_cheat_sign_up", category="cheat",
                 before={}, after={"signup": sw["signup"]}, detail={"ts": now})
    return ok(code=0)


# ---------------------------------------------------------------------------
# explicit deny for unmodeled arsenal actions + registration of ALL remaining
# req_*arsenal* protos so nothing falls through to generic ok()/free rewards.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# spectator (real read-only state, battle window gate, audit)
# ---------------------------------------------------------------------------

def _spectate(sw: dict) -> dict:
    sp = sw.get("spectate")
    if not isinstance(sp, dict):
        sp = {"active": False, "battlefield_id": "", "entered_ts": 0}
        sw["spectate"] = sp
    return sp


def _spec_init_payload(st, sw: dict, info: dict, now: int) -> dict:
    AB.ensure(self_mod, st, sw, now, info)
    pushes = []
    AB.accrue(self_mod, st, sw, now, info, out=pushes)
    objs = [AB.mapobj_payload(self_mod, sw, b, now) for b in (sw.get("objs") or {}).values()]
    objs += [AB._crumb_payload(c) for c in (sw.get("crumbs") or {}).values()]
    marchs = list((sw.get("marches") or {}).values()) + list(sw.get("embassies") or [])
    sc = sw.get("battle_score") if isinstance(sw.get("battle_score"), dict) else {}
    return {"objs": objs, "marchs": marchs, "zombie_marches": list(sw.get("zombie_marches") or []),
            "side_score": [{"side": 1, "score": _int(sc.get("1"))}, {"side": 2, "score": _int(sc.get("2"))}],
            "send_begin": True, "send_end": False}


@_start("req_arsenal_league_spectator_enter_battlefield", "req_spectator_arsenal_league_enter")
def h_spec_enter(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        cheat = sw.get("_cheat") if isinstance(sw.get("_cheat"), dict) else {}
        if not info.get("battle_active") and not cheat.get("battle"):
            return ok(code=E_COND)
        sp = _spectate(sw)
        was = bool(sp.get("active"))
        bid = str(req.get("battlefield_id") or ("arsenal_league_%s" % _int(sw.get("season"), 1)))
        sp.update({"active": True, "battlefield_id": bid, "entered_ts": now})
        payload = _spec_init_payload(st, sw, info, now)
        st.save()
        if not was:
            st.audit("arsenal_league_spectator_enter", category="activities",
                     before={"active": False},
                     after={"active": True, "battlefield_id": bid},
                     detail={"season": _int(sw.get("season"), 1), "ts": now})
        data = {"starttime": _int(info.get("battle_start"), now),
                "endtime": _int(info.get("battle_end"), now),
                "alliance_infos": _alliance_infos(st, sw, now)}
    push(srv, conn, "notify_spectator_arsenal_league_battlefield_init_info", payload)
    return ok(code=0, **data)


@_start("req_arsenal_league_spectator_battlefield_map_info", "req_spectator_arsenal_league_map_info")
def h_spec_map(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync_calendar(st, sw, now)
        sp = _spectate(sw)
        if not sp.get("active"):
            return ok(code=E_COND)
        payload = _spec_init_payload(st, sw, info, now)
        st.save()
        sc1 = _int((sw.get("battle_score") or {}).get("1"))
    push(srv, conn, "notify_spectator_arsenal_league_battlefield_init_info", payload)
    push(srv, conn, "notify_spectator_arsenal_league_alliance_score_update",
         {"side": 1, "score": sc1, "score_offset": 0, "source": 0})
    return ok(code=0)


@_start("req_arsenal_league_spectator_exit_battlefield", "req_spectator_arsenal_league_exit")
def h_spec_exit(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sp = _spectate(sw)
        was = bool(sp.get("active"))
        bid = str(sp.get("battlefield_id") or "")
        sp["active"] = False
        st.save()
        if was:
            st.audit("arsenal_league_spectator_exit", category="activities",
                     before={"active": True, "battlefield_id": bid},
                     after={"active": False}, detail={"ts": now})
    return ok(code=0)


@_start("req_arsenal_league_spectator_battlefield_stat_info",
        "req_spectator_arsenal_league_battlefield_stat_info")
def h_spec_stat(srv, conn, req):
    return AB.h_stat_info(self_mod, srv, conn, req)


@_start("req_spectator_arsenal_league_watch_count")
def h_spec_watch_count(srv, conn, req):
    req = req or {}
    ids = [str(x) for x in (req.get("battlefield_ids") or [])][:20]
    now = _now()
    with srv.state.lock:
        sw = _state(srv.state)
        sp = _spectate(sw)
        season = _int(sw.get("season"), 1)
        rows = []
        for bid in ids:
            n = 3 + (_hash_n(season, bid, "spectators") % 18)
            if sp.get("active") and sp.get("battlefield_id") == bid:
                n += 1
            rows.append({"battlefield_id": bid, "watch_count": n})
    return ok(code=0, map_watch_count=rows)


def _deny(srv, conn, req):
    return ok(code=E_COND)


_UNMODELED = (
    "req_arsenal_league_honor_hall_reward",
    "req_cheat_arsenal_league_task_mail",
    "req_cheat_arsenal_league_mail",
    "req_cheat_update_arsenal_league_honor_info",
    "req_cheat_arsenal_league_honor_rematch",
)
for _n in _UNMODELED:
    features.handler(_n)(_deny)


def _register_remaining():
    root = Path(__file__).resolve().parent.parent
    p = root / "research" / "game_proto_game_proto_c2s.txt"
    if not p.exists():
        return
    try:
        text = p.read_text("utf-8", errors="ignore")
    except OSError:
        return
    for n in re.findall(r"(?m)^(req_[a-zA-Z0-9_]*arsenal[a-zA-Z0-9_]*)\s+\d+", text):
        h = features.HANDLERS.get(n)
        if h is None or h.__module__ != __name__:
            features.HANDLERS[n] = _deny


_register_remaining()


AB.register(self_mod)
