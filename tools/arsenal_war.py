"""Arsenal War (req_alliance_arsenal_war_* + req_arsenal_war_*): real config/state slice.

Config: tools/arsenal_war_config.json (gen_arsenal_war_config.py; client
v1.35.46 arsenalwar_config/reward_group/personal_reward/record).

Schedule (estimated): 7-day cycle anchored Wednesday 2026-01-07 00:00 local.
  * offset 0 .. sign_up_time (172800s = 2d): signup + vote open
  * offset 172800 .. 259200 (sign_up_time + matching_time 86400s): matching
  * battle window cycle_start+259200 .. +432000 (match_time 172800s); wave
    windows at battle_start + match_time_stage [93600,129600,136800,154800]
    for match_battle_time 3600s.
  * after 432000: settle.
Cheat handlers (timeup/first_open/set_fraction) can force battle waves.

State data["arsenal_war"]: season, cycle_start, day/offset/phase/stage/round,
reward_group 1..6, group_id, legion_id (1..64), signup, votes, vote_notice_ts,
battle_members {uid: 1 fight | 2 substitute}, ask_battle, forbid_legions,
records, next_record, mail_log, fraction, login_week, login_days, in_war,
city_point, next_march, marches, move_num, last_exit_ts, _cheat.

Real handlers: alliance signup/vote/vote_notice/ask/forbid/dispatch (full
fights+substitutes roster)/dispatch_operator/onekey_dispatch/records/history/
login_weekly/get_show_info/allowed_alliance + power strike scores; battlefield
enter/exit/move_city/march/recall/detail/map_info/stat_info; match result
rewards (last_battle_result: wave battle resolved by the original engine --
player real army (strongest 5 owned heroes + escort squads) vs projected enemy
legion mirror -- scoring from destroyed unit power, hash fallback if no army;
winner_reward / loser_reward + personal_reward row by gear, once per season/reward_group/round,
fraction 300/100, audit + ledger), get_count_reward (settle phase, count_reward
once per season), like_mvp (non-self MVP, 20 like cap); cheats first_open
(battle round 1), timeup (round 1->2->3->4->settle), set_fraction. All other
arsenal war protos (mass/embassy/occupy/zombie/hospital/wall/expressions/
like_mvp_watch/spectator etc) explicitly return their validation / 3503,
never generic ok()/free rewards.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import time
from pathlib import Path

import experts
import features
import arsenal_battle as AB
import live_state
from features import ok, push

import sys as _sys
self_mod = _sys.modules[__name__]

_CFG = None
CYCLE_DAYS = 7
CYCLE_SEC = CYCLE_DAYS * 86400
MOCK_UID = 200217707
MOCK_AID = 10001
E_COND = 3503
E_ITEM = 51
E_ALREADY = 9027          # err_arsenal_war_already_get
E_COUNT_NONE = 9032       # err_arsenal_war_count_reward_not_exist
E_NO_LAST = 9128          # err_arsenal_war_do_not_had_last_phase
E_MVP_INVALID = 9133      # err_arsenal_war_mvp_invalid
E_MVP_LIKE_SELF = 9134    # err_arsenal_war_mvp_like_self
E_MVP_LIKE_TOTAL = 9135   # err_arsenal_war_mvp_like_total_limit


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "arsenal_war_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[arsenal_war] config load failed: %r" % (e,), flush=True)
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


def _dicts(v) -> list[dict]:
    if isinstance(v, dict):
        return [x for x in v.values() if isinstance(x, dict)]
    return [x for x in (v or []) if isinstance(x, dict)]


def _mc() -> dict:
    return config().get("match_config") or {}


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
    return int(time.mktime((2026, 1, 7, 0, 0, 0, 0, 0, -1)))


def cycle_start_for(now: int, data=None) -> int:
    a = anchor_ts(data)
    return a + ((int(now) - a) // CYCLE_SEC) * CYCLE_SEC


def season_for(cs: int, data=None) -> int:
    return (int(cs) - anchor_ts(data)) // CYCLE_SEC + 1


def _reward_group_for(data: dict, now: int) -> int:
    created = _int(data.get("created"), now) or now
    # reward_group conditions are 1-based server days (1..84, 85..112, ...)
    day = max(1, (int(now) - created) // 86400 + 1)
    for row in config().get("reward_groups") or []:
        if _int(row.get("start_day")) <= day <= _int(row.get("end_day"), 9999999):
            return _int(row.get("reward_group"), 1)
    return 6


def _own_legion(season: int, group: int) -> int:
    return 1 + ((int(season) * 131 + int(group) * 17) % 64)


def _info(sw: dict, now: int) -> dict:
    mc = _mc()
    cheat = sw.get("_cheat")
    if isinstance(cheat, dict) and cheat.get("battle"):
        dur = _int(mc.get("match_battle_time"), 3600) or 3600
        rnd = max(1, min(4, _int(cheat.get("round"), 1)))
        return {"cycle_start": _int(sw.get("cycle_start"), 0), "offset": 259200,
                "phase": "battle", "battle_active": True,
                "battle_start": int(now) - 600 - (rnd - 1) * 1000, "battle_end": int(now) + dur,
                "signup_open": bool(cheat.get("signup")), "vote_open": bool(cheat.get("vote")),
                "stage": 1, "round": rnd, "match_ts": int(now) - 600}
    if isinstance(cheat, dict) and cheat.get("settle"):
        cs0 = _int(sw.get("cycle_start"), 0)
        return {"cycle_start": cs0, "offset": 432000,
                "phase": "settle", "battle_active": False,
                "battle_start": cs0 + 259200, "battle_end": cs0 + 432000,
                "signup_open": bool(cheat.get("signup")), "vote_open": bool(cheat.get("vote")),
                "stage": 2, "round": 4, "match_ts": 0}
    sw_anchor = _int(sw.get("_anchor"), 0)
    cs = (sw_anchor + ((int(now) - sw_anchor) // CYCLE_SEC) * CYCLE_SEC
          if sw_anchor > 0 else cycle_start_for(now))
    off = max(0, int(now) - cs)
    su = _int(mc.get("sign_up_time"), 172800)
    vt = _int(mc.get("vote_time"), 172800)
    mt = _int(mc.get("matching_time"), 86400)
    bstart = cs + su + mt
    bend = bstart + _int(mc.get("match_time"), 172800)
    dur = _int(mc.get("match_battle_time"), 3600) or 3600
    waves = [_int(x) for x in (mc.get("match_time_stage") or [93600, 129600, 136800, 154800])]
    active, round_no, match_ts = False, 0, 0
    for i, woff in enumerate(waves, start=1):
        w = bstart + woff
        if w <= int(now) < w + dur:
            active, round_no, match_ts = True, i, w
            break
        if int(now) < w:
            match_ts = match_ts or w
    phase = "signup" if off < su else ("matching" if int(now) < bstart else
                                       ("battle" if active else ("matchday" if int(now) < bend else "settle")))
    return {"cycle_start": cs, "offset": off, "phase": phase, "battle_active": active,
            "battle_start": bstart, "battle_end": bend,
            "signup_open": (off < su) or bool(isinstance(cheat, dict) and cheat.get("signup")),
            "vote_open": (off < vt) or bool(isinstance(cheat, dict) and cheat.get("vote")),
            "stage": 1 if int(now) < bend else 2,
            "round": round_no, "match_ts": match_ts}


def _default_state() -> dict:
    return {
        "season": 0, "cycle_start": 0, "phase": "signup", "day": 1, "stage": 1, "round": 0,
        "reward_group": 1, "group_id": 1, "legion_id": 0, "signup": None, "votes": {},
        "vote_notice_ts": 0, "battle_members": {}, "forbid_legions": {}, "ask_battle": {},
        "records": [], "next_record": 1, "mail_log": [], "fraction": 0,
        "login_week": "", "login_days": [], "in_war": False,
        "city_point": {"x": 512, "y": 512}, "next_march": 8200001, "marches": {},
        "move_num": 0, "last_exit_ts": 0, "history": [],
        "match_results": {}, "battle_claims": [], "count_claimed": [], "mvp_likes": {},
        "_cheat": None,
    }


def _state(st) -> dict:
    sw = st.data.get("arsenal_war")
    if not isinstance(sw, dict):
        sw = _default_state()
        st.data["arsenal_war"] = sw
    return sw


def _start_season(sw: dict, season: int, cs: int, now: int, data: dict) -> None:
    keep_cheat = (dict(sw["_cheat"]) if isinstance(sw.get("_cheat"), dict)
                  and (sw["_cheat"].get("battle") or sw["_cheat"].get("settle")) else None)
    sw.clear()
    sw.update(_default_state())
    sw["_cheat"] = keep_cheat
    sw["season"] = int(season)
    sw["cycle_start"] = int(cs)
    sw["group_id"] = 1 + ((int(season) - 1) % 4)
    sw["reward_group"] = _reward_group_for(data, now)
    sw["legion_id"] = _own_legion(season, sw["group_id"])
    na = _natural_anchor(data)
    if na is not None:
        sw["_anchor"] = int(na)


def _sync(st, sw: dict, now: int) -> dict:
    info = _info(sw, now)
    sw["phase"] = info["phase"]
    sw["day"] = min(CYCLE_DAYS, info["offset"] // 86400 + 1) if not info.get("battle_active") or sw.get("_cheat") else sw.get("day", 1)
    sw["stage"] = info["stage"]
    sw["round"] = info["round"]
    week = time.strftime("%G%V", time.localtime(int(now)))
    day = time.strftime("%Y%m%d", time.localtime(int(now)))
    if sw.get("login_week") != week:
        sw["login_week"] = week
        sw["login_days"] = []
    if day not in (sw.get("login_days") or []):
        sw.setdefault("login_days", []).append(day)
        sw["login_days"] = sw["login_days"][-7:]
    if st is not None and hasattr(st, "data"):
        try:
            _refresh_army(st.data, sw)
        except Exception:  # noqa: BLE001
            pass
    return info


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        sw = _state(st)
        before = json.dumps(sw, sort_keys=True, ensure_ascii=False)
        cs = cycle_start_for(now, st.data)
        season = season_for(cs, st.data)
        prev = _int(sw.get("season"), 0)
        for _k, _dv in (("match_results", {}), ("battle_claims", []),
                        ("count_claimed", []), ("mvp_likes", {})):
            if _k not in sw or sw[_k] is None:
                sw[_k] = _dv
        if (_int(sw.get("cycle_start"), 0) != cs and not sw.get("_cheat")) or not prev:
            _start_season(sw, season, cs, now, st.data)
            if prev > 0:
                st.audit("arsenal_war_season_start", category="activities",
                         before={"season": prev},
                         after={"season": season, "cycle_start": cs,
                                "group_id": sw["group_id"], "legion_id": sw["legion_id"]},
                         detail={"ts": now})
        sw["reward_group"] = _reward_group_for(st.data, now)
        if not sw.get("group_id"):
            sw["group_id"] = 1 + ((season - 1) % 4)
        if not sw.get("legion_id"):
            sw["legion_id"] = _own_legion(sw["season"], sw["group_id"])
        _sync(st, sw, now)
        if sw.get("in_war"):
            AB.ensure(self_mod, st, sw, now)
        if json.dumps(sw, sort_keys=True, ensure_ascii=False) != before:
            st.save()
    return True


# Natural-start opening gate: Arsenal War / Arsenal League are alliance events
# that require Furnace >= player_castlelv (arsenalwar_config / arsenal_league
# match_config player_castlelv = 16, verified in client ArsenalWarHelper
# IsUnlockLegion / IsCanJoinCompetition + GetArsenalWarActivityTabState which
# requires an alliance).  Legacy fixtures stay unrestricted.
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


def _flush(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def _members(st) -> list[int]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    out = []
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) > 0:
            out.append(_int(m.get("uid")))
    if MOCK_UID not in out:
        out.insert(0, MOCK_UID)
    return out


def _hash_n(*parts) -> int:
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


def _pair_rows(rows) -> list[tuple[int, int]]:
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


def _merge_pairs(pairs) -> list[dict]:
    d, order = {}, []
    for a, b in pairs:
        a, b = int(a), int(b)
        if a <= 0 or b <= 0:
            continue
        if a not in d:
            order.append(a)
            d[a] = 0
        d[a] += b
    return [{"k": i, "v": d[i]} for i in order]


def _personal_reward_row(group: int, winner_loser: int, gear: int) -> dict | None:
    rows = [r for r in (config().get("personal_reward") or [])
            if _int(r.get("group")) == _int(group)
            and _int(r.get("winner_loser")) == _int(winner_loser)]
    if not rows:
        return None
    rows.sort(key=lambda r: _int(r.get("gear")))
    for r in rows:
        if _int(gear) <= _int(r.get("gear")):
            return r
    return rows[-1]


def _grant(st, pairs, reason: str):
    pp = [(int(a), int(b)) for a, b in pairs]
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


def _match_winner(sw: dict, reward_group: int, match_id: int) -> int:
    key = "%s:%s" % (int(reward_group), int(match_id))
    mr = sw.setdefault("match_results", {})
    if key not in mr:
        mr[key] = 1 + (_hash_n(sw.get("season"), reward_group, match_id, "winner") % 2)
    return _int(mr[key], 1)


def _fighters(sw: dict) -> list[int]:
    return sorted(_int(u) for u, v in (sw.get("battle_members") or {}).items()
                  if _int(v) == 1 and _int(u) > 0)


def _mvp_uid(sw: dict, reward_group: int, round_no: int) -> int:
    fighters = _fighters(sw)
    if not fighters:
        return MOCK_UID
    return fighters[_hash_n(sw.get("season"), reward_group, round_no, "mvp") % len(fighters)]


def _last_wave(sw: dict, info: dict, now: int):
    """Last battle wave/round that has started (cheat battle/settle aware)."""
    cheat = sw.get("_cheat") if isinstance(sw.get("_cheat"), dict) else {}
    if cheat.get("settle"):
        return 4
    if cheat.get("battle"):
        return max(1, min(4, _int(cheat.get("round"), 1)))
    bstart = _int(info.get("battle_start"), 0)
    waves = [_int(x) for x in (_mc().get("match_time_stage") or [])]
    best = 0
    for i, off in enumerate(waves, start=1):
        if bstart and bstart + off <= int(now):
            best = i
    return best or None


def _refresh_army(data: dict, sw: dict) -> dict | None:
    """Snapshot the player's real army (strongest 5 owned heroes with their
    real gear/skills/level/star + default escort squads) for the wave engine
    battle; stored in sw["_army"] so _battle_snapshot(sw, ...) stays pure."""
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


def _simulate_match_wave(sw: dict, reward_group: int, round_no: int, mid: int,
                         army: dict) -> dict | None:
    """Original-engine battle for one Arsenal War wave: the player's real army
    vs a power-projected enemy legion mirror (enemy rating = real side rating
    * deterministic 85..115% wave factor).  Returns engine result summary +
    damage-derived wave scores or None when the battle cannot be built."""
    try:
        import battle_stats as _bs
        side = army.get("side")
        if not isinstance(side, dict) or not side:
            return None
        season = _int(sw.get("season"), 1)
        rg = _int(reward_group, 1)
        rnd = _int(round_no, 1)
        seed = 730000 + ((season * 1009 + rg * 97 + rnd * 13 + (int(mid) % 100)) & 0x7FFFF)
        atk_rating = _bs.side_rating(side)
        factor = 0.85 + (_hash_n(season, rg, rnd, "enemy_factor") % 31) / 100.0
        enemy_rating = max(9, int(round(atk_rating * factor)))
        def_side = _bs.mirror_enemy_side(side, enemy_rating)
        flat = _bs.make_battle(copy.deepcopy(side), def_side, seed=seed,
                               battle_type=2, limit_time=120000,
                               battle_id=int(mid) % 100000000)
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
                k, v = int(ev[0]), int(ev[1])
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
            own_score = enemy_score = 1000 + (_hash_n(season, rg, rnd, "score") % 500)
        lead = 1 + (_hash_n(season, rg, rnd, "lead") % 400)
        if won:
            own_score = max(own_score, enemy_score + lead)
        else:
            enemy_score = max(enemy_score, own_score + lead)
        return {
            "won": won, "own_score": int(own_score), "enemy_score": int(enemy_score),
            "own_damage": int(own_dmg), "enemy_damage": int(enemy_dmg),
            "meta": {
                "engine": "original_v1.35.46", "seed": int(seed),
                "time": int(er.get("battle_time") or 0),
                "frames": int(er.get("frames") or 0),
                "timeout": bool(er.get("is_timeout")),
                "end_data": er.get("end_data") or [],
                "kill_events": len(er.get("kill_events") or []),
                "atk_rating": int(atk_rating), "enemy_rating": int(enemy_rating),
                "enemy_projected": True,
                "own_damage": int(own_dmg), "enemy_damage": int(enemy_dmg),
            },
        }
    except Exception as e:  # noqa: BLE001
        try:
            print("[arsenal_war] wave engine failed: %r" % (e,), flush=True)
        except Exception:  # noqa: BLE001
            pass
        return None


def _battle_snapshot(sw: dict, reward_group: int, round_no: int) -> dict:
    """Battle outcome for one wave/round.

    Original engine battle (player real army vs power-projected enemy legion
    mirror) when sw["_army"] is available; legacy hash fallback otherwise."""
    season = _int(sw.get("season"), 1)
    mid = 1000000 * season + 10000 * int(reward_group) + 100 * int(round_no) + 1
    army = sw.get("_army") if isinstance(sw.get("_army"), dict) else None
    eng = _simulate_match_wave(sw, reward_group, round_no, mid, army) if army else None
    if eng is not None:
        winner = 1 if eng["won"] else 2
        sw.setdefault("match_results", {})["%s:%s" % (int(reward_group), int(mid))] = winner
        return {"season": season, "round": int(round_no), "mid": mid, "winner": winner,
                "won": bool(eng["won"]), "own_score": int(eng["own_score"]),
                "enemy_score": int(eng["enemy_score"]),
                "mvp_uid": _mvp_uid(sw, reward_group, round_no),
                "fighters": _fighters(sw), "engine": eng["meta"]}
    winner = _match_winner(sw, reward_group, mid)
    won = winner == 1
    own_score = 1000 + (_hash_n(season, reward_group, round_no, "own_score") % 900)
    enemy_score = 1000 + (_hash_n(season, reward_group, round_no, "enemy_score") % 900)
    lead = 1 + (_hash_n(season, reward_group, round_no, "lead") % 400)
    if won:
        own_score = max(own_score, enemy_score + lead)
    else:
        enemy_score = max(enemy_score, own_score + lead)
    return {"season": season, "round": int(round_no), "mid": mid, "winner": winner,
            "won": won, "own_score": own_score, "enemy_score": enemy_score,
            "mvp_uid": _mvp_uid(sw, reward_group, round_no), "fighters": _fighters(sw),
            "engine": None}


def _side_info(aid: int, side: int, abbr: str, name: str, score: int, count: int,
               legion_id: int) -> dict:
    return {"aid": aid, "kid": live_state.WORLD_KID, "side": side,
            "info": {"aid": aid, "kid": live_state.WORLD_KID, "abbr": abbr, "name": name,
                     "flag": 1, "flag_bg": 1},
            "overview": {"score": score, "ctrl_time": 0, "sum_kill_score": score // 2,
                         "occupy_score": score // 4, "pickup_score": 0, "collect_score": 0,
                         "def_zombie_count": 0},
            "count": max(1, count), "legion_id": legion_id}


def _like_key(sw: dict, reward_group: int, round_no: int) -> str:
    return "%s:%s:%s" % (sw.get("season"), reward_group, round_no)


def _like_list(sw: dict, reward_group: int, round_no: int) -> list[int]:
    return list((sw.get("mvp_likes") or {}).get(_like_key(sw, reward_group, round_no)) or [])[-20:]


def _record(sw: dict, typ: int, uid: int, target_uid: int = 0, old_legion: int = 0,
            legion: int = 0, operator: int = 0, old_index: int = 0, new_index: int = 0,
            now: int = 0, old_state: int = 0) -> dict:
    rid = _int(sw.get("next_record"), 1) + 1
    sw["next_record"] = rid
    rec = {"id": rid, "type": int(typ), "uid": int(uid), "target_uid": int(target_uid),
           "old_legion": int(old_legion), "legion": int(legion), "operator": int(operator),
           "old_index": int(old_index), "new_index": int(new_index), "time": int(now),
           "old_state": int(old_state)}
    recs = sw.setdefault("records", [])
    recs.append(rec)
    del recs[:-200]
    return rec


def _start(*names):
    def deco(fn):
        for n in names:
            features.handler(n)(fn)
        return fn
    return deco


def _deny(srv, conn, req):
    return ok(code=E_COND)


# ---------------------------------------------------------------------------
# alliance handlers
# ---------------------------------------------------------------------------

@_start("req_alliance_arsenal_war_get_history")
def h_history(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    start = _int((req or {}).get("start"))
    count = max(1, min(50, _int((req or {}).get("count"), 20)))
    hist = list(sw.get("history") or [])
    return ok(code=0, list=hist[-count - start:] if start else hist[-count:])


@_start("req_alliance_arsenal_war_vote")
def h_vote(srv, conn, req):
    now = _now()
    idxs = sorted({_int(x) for x in ((req or {}).get("indexes") or []) if 1 <= _int(x) <= 5})
    if not idxs:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        if not info["vote_open"]:
            return ok(code=E_COND)
        votes = sw.setdefault("votes", {})
        for i in idxs:
            votes[str(i)] = _int(votes.get(str(i))) + 1
        _record(sw, 0, MOCK_UID, new_index=idxs[0], now=now)
        st.save()
        st.audit("arsenal_war_vote", category="activities",
                 before={"votes": len(votes)}, after={"votes": dict(votes)},
                 detail={"indexes": idxs, "season": sw["season"], "ts": now})
        out = dict(votes)
    return ok(code=0, votes=out)


@_start("req_alliance_arsenal_war_vote_notice")
def h_vote_notice(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        sw["vote_notice_ts"] = now
        st.save()
        st.audit("arsenal_war_vote_notice", category="activities", before={},
                 after={"vote_notice_ts": now}, detail={"ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_sign_up")
def h_sign_up(srv, conn, req):
    now = _now()
    req = req or {}
    legion = _int(req.get("legion"))
    idxs = sorted({_int(x) for x in (req.get("indexes") or []) if 1 <= _int(x) <= 5})
    if not (1 <= legion <= 64) or not idxs:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        if not info["signup_open"]:
            return ok(code=E_COND)
        prev = sw.get("signup") or {}
        sw["signup"] = {"legion": legion, "indexes": idxs, "ts": now}
        sw["legion_id"] = legion
        _record(sw, 1, MOCK_UID, old_legion=_int(prev.get("legion")), legion=legion,
                old_index=_int((prev.get("indexes") or [0])[0]), new_index=idxs[0], now=now)
        st.save()
        st.audit("arsenal_war_sign_up", category="activities", before={"signup": prev or None},
                 after={"signup": sw["signup"]},
                 detail={"indexes": idxs, "legion": legion, "season": sw["season"], "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_ask_for_battle")
def h_ask(srv, conn, req):
    now = _now()
    legion = _int((req or {}).get("legion"))
    if not (1 <= legion <= 64):
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        prev = (sw.setdefault("ask_battle", {}) or {}).get(str(MOCK_UID))
        sw["ask_battle"][str(MOCK_UID)] = {"legion": legion, "ts": now}
        _record(sw, 2, MOCK_UID, target_uid=MOCK_UID, legion=legion, now=now)
        st.save()
        st.audit("arsenal_war_ask_for_battle", category="activities",
                 before={"ask": prev}, after={"ask": sw["ask_battle"][str(MOCK_UID)]},
                 detail={"legion": legion, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_forbid_for_battle")
def h_forbid(srv, conn, req):
    now = _now()
    infos = _dicts((req or {}).get("infos"))
    if not infos:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        forb = sw.setdefault("forbid_legions", {})
        before = dict(forb)
        for it in infos:
            lg, state = _int(it.get("legion")), _int(it.get("state"))
            if lg <= 0 or state not in (0, 1):
                return ok(code=E_COND)
            if state:
                forb[str(lg)] = True
            else:
                forb.pop(str(lg), None)
        st.save()
        st.audit("arsenal_war_forbid_for_battle", category="activities",
                 before={"forbid_legions": before}, after={"forbid_legions": dict(forb)},
                 detail={"infos": infos, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_dispatch")
def h_dispatch(srv, conn, req):
    now = _now()
    req = req or {}
    fights = [_int(x) for x in (req.get("fights") or []) if _int(x) > 0]
    subs = [_int(x) for x in (req.get("substitutes") or []) if _int(x) > 0]
    legion = _int(req.get("legion"))
    if not (1 <= legion <= 64) or len(set(fights)) != len(fights) or len(set(subs)) != len(subs):
        return ok(code=E_COND)
    if set(fights) & set(subs):
        return ok(code=E_COND)
    members = set(_members(srv.state))
    if any(u not in members for u in fights + subs):
        return ok(code=E_COND)
    mc = _mc()
    if len(fights) > _int(mc.get("battle_quantity_limit"), 30) or len(subs) > _int(mc.get("substitute_quantity_limit"), 10):
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        before = dict(sw.get("battle_members") or {})
        mem = {}
        for u in fights:
            mem[str(u)] = 1
        for u in subs:
            mem[str(u)] = 2
        sw["battle_members"] = mem
        _record(sw, 2, MOCK_UID, legion=legion, now=now)
        st.save()
        st.audit("arsenal_war_dispatch", category="activities",
                 before={"fighters": sum(1 for v in before.values() if _int(v) == 1),
                         "subs": sum(1 for v in before.values() if _int(v) == 2)},
                 after={"fighters": len(fights), "subs": len(subs), "fights": fights,
                        "substitutes": subs, "legion": legion},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_dispatch_operator")
def h_dispatch_operator(srv, conn, req):
    now = _now()
    req = req or {}
    uid, op, legion = _int(req.get("uid")), _int(req.get("operator")), _int(req.get("legion"))
    if uid <= 0 or op not in (1, 2, 3, 4) or not (0 <= legion <= 64):
        return ok(code=E_COND)
    if uid not in _members(srv.state):
        return ok(code=E_COND)
    mc = _mc()
    max_fight = _int(mc.get("battle_quantity_limit"), 30)
    max_sub = _int(mc.get("substitute_quantity_limit"), 10)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        mem = sw.setdefault("battle_members", {})
        old = _int(mem.get(str(uid)))
        fight_n = sum(1 for v in mem.values() if _int(v) == 1)
        sub_n = sum(1 for v in mem.values() if _int(v) == 2)
        if op == 1:
            if old != 1:
                if fight_n >= max_fight:
                    return ok(code=E_COND)
                mem[str(uid)] = 1
        elif op == 2:
            if old == 1:
                mem.pop(str(uid), None)
        elif op == 3:
            if old != 2:
                if sub_n >= max_sub:
                    return ok(code=E_COND)
                mem[str(uid)] = 2
        else:
            if old == 2:
                mem.pop(str(uid), None)
        _record(sw, 2, MOCK_UID, target_uid=uid, legion=legion, operator=op,
                now=now, old_state=old)
        st.save()
        st.audit("arsenal_war_dispatch_operator", category="activities",
                 before={"uid": uid, "state": old, "fight": fight_n, "sub": sub_n},
                 after={"uid": uid, "state": _int(mem.get(str(uid))),
                        "fight": sum(1 for v in mem.values() if _int(v) == 1),
                        "sub": sum(1 for v in mem.values() if _int(v) == 2)},
                 detail={"operator": op, "legion": legion, "max_fight": max_fight,
                         "max_sub": max_sub, "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_onekey_dispatch")
def h_onekey(srv, conn, req):
    now = _now()
    req = req or {}
    legion = _int(req.get("legion"))
    if not (1 <= legion <= 64):
        return ok(code=E_COND)
    excl = {_int(e.get("uid")) for e in _dicts(req.get("except")) if e.get("v")}
    max_fight = _int(_mc().get("battle_quantity_limit"), 30)
    st = srv.state
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        if not sw.get("signup"):
            return ok(code=E_COND)
        mem = sw.setdefault("battle_members", {})
        fight_n = sum(1 for v in mem.values() if _int(v) == 1)
        n = 0
        for uid in _members(st):
            if uid in excl or _int(mem.get(str(uid))) == 1:
                continue
            if fight_n >= max_fight:
                break
            mem[str(uid)] = 1
            fight_n += 1
            n += 1
        _record(sw, 2, MOCK_UID, legion=legion, now=now)
        st.save()
        st.audit("arsenal_war_onekey_dispatch", category="activities",
                 before={"fight": fight_n - n}, after={"fight": fight_n},
                 detail={"legion": legion, "dispatched": n, "except": sorted(excl), "ts": now})
    return ok(code=0)


@_start("req_alliance_arsenal_war_records")
def h_records(srv, conn, req):
    st = srv.state
    ensure_state(st)
    return ok(code=0, records=list(_state(st).get("records") or []))


@_start("req_alliance_arsenal_war_login_weekly")
def h_login_weekly(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = _state(st)
        _sync(st, sw, now)
        n = len(sw.get("login_days") or [])
    return ok(code=0, count=n)


@_start("req_alliance_arsenal_war_allowed_alliance")
def h_allowed(srv, conn, req):
    st = srv.state
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return ok(code=0, aids=[_int(a.get("aid"), MOCK_AID)])


@_start("req_alliance_arsenal_war_get_show_info")
def h_show_info(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    lg = _int(sw.get("legion_id"), 1)
    mem = sw.get("battle_members") or {}
    self_info = {"kid": live_state.WORLD_KID, "aid": _int(a.get("aid"), MOCK_AID),
                 "fighter_count": sum(1 for v in mem.values() if _int(v) == 1),
                 "fighter_score": 0, "score": 0, "is_win": False, "legion_id": lg,
                 "flag": 1, "flag_bg": 1}
    return ok(code=0, infos=[{"legion_id": lg, "self_info": self_info}])


@_start("req_arsenal_war_alliance_power_strike_score")
def h_power_old(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    return ok(code=0, scores=[{"uid": MOCK_UID, "score": 0}])


@_start("req_arsenal_war_alliance_power_strike_score_new")
def h_power_new(srv, conn, req):
    st = srv.state
    ensure_state(st)
    sw = _state(st)
    return ok(code=0, scores=[{"uid": MOCK_UID,
                               "info": {"strike_score": 0, "arsenal_score": _int(sw.get("fraction"), 0)}}])


# ---------------------------------------------------------------------------
# battlefield core
# ---------------------------------------------------------------------------

def _alliance_infos(st, sw: dict) -> list[dict]:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    lg = _int(sw.get("legion_id"), 1)
    sc = sw.get("battle_score") if isinstance(sw.get("battle_score"), dict) else {}
    own = {"side": 1, "aid": _int(a.get("aid"), MOCK_AID), "kid": live_state.WORLD_KID,
           "abbr": str(a.get("abbr") or "MOCK"), "aname": str(a.get("name") or "Mock Alliance"),
           "flag": 1, "flag_bg": 1, "score": _int(sc.get("1"))}
    enemy = {"side": 2, "aid": AB.enemy_aid(sw), "kid": live_state.WORLD_KID,
             "abbr": "ENMY", "aname": "Enemy Legion %d" % (1 + (lg % 64)),
             "flag": 1, "flag_bg": 1, "score": _int(sc.get("2"))}
    return [own, enemy]


def _enter_data(st, sw: dict, info: dict, now: int) -> dict:
    mc = _mc()
    free_max = _int(mc.get("relocation_free_max_count"), 1)
    move_num = _int(sw.get("move_num"), 0)
    cd = _int(mc.get("relocation_free_cd"), 720)
    if AB.own_holds_type(sw, AB.TRANSIT_TYPE):
        cd = cd // 2
    return {
        "city_point": dict(sw.get("city_point") or {"x": 512, "y": 512}),
        "starttime": _int(info.get("battle_start"), now),
        "endtime": _int(info.get("battle_end"), now),
        "alliance_infos": _alliance_infos(st, sw),
        "move_city_free": {"count": max(0, free_max - move_num),
                           "next_calc_ts": int(now) + cd,
                           "move_num": move_num},
        "chat_room_id": 0, "state": 1,
        "aid": _int(((st.data.get("alliance") or {}) if isinstance(st.data.get("alliance"), dict) else {}).get("aid"), MOCK_AID),
        "burn_down_flag": False, "battlefield_id": "arsenal_war_%d" % _int(sw.get("season"), 1),
        "free_heal_cnt": _int(sw.get("free_heal_cnt"), 0),
    }


@_start("req_arsenal_war_enter_battlefield")
def h_enter(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        if not info["battle_active"] and not (isinstance(sw.get("_cheat"), dict) and sw["_cheat"].get("battle")):
            return ok(code=E_COND)
        was = bool(sw.get("in_war"))
        sw["in_war"] = True
        AB.ensure(self_mod, st, sw, now, info)
        AB.accrue(self_mod, st, sw, now, info)
        st.save()
        if not was:
            st.audit("arsenal_war_enter_battlefield", category="activities",
                     before={"in_war": False},
                     after={"in_war": True, "round": info["round"]},
                     detail={"phase": info["phase"], "season": sw["season"], "ts": now})
        data = _enter_data(st, sw, info, now)
        epushes = AB.enter_pushes(self_mod, sw, now)
    for _name, _payload in epushes:
        push(srv, conn, _name, _payload)
    return ok(code=0, **data)


@_start("req_arsenal_war_exit_battlefield")
def h_exit(srv, conn, req):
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
            st.audit("arsenal_war_exit_battlefield", category="activities",
                     before={"in_war": True}, after={"in_war": False}, detail={"ts": now})
        cool = _int(_mc().get("battle_quit_cooling_time"), 720)
    return ok(code=0, state=0, re_enter_battlefield_cd_entime=now + cool)


@_start("req_arsenal_war_move_city")
def h_move_city(srv, conn, req):
    now = _now()
    pt = (req or {}).get("point") if isinstance((req or {}).get("point"), dict) else {}
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    if not (1 <= x <= 1023 and 1 <= y <= 1023):
        return ok(code=E_COND)
    st = srv.state
    free_max = _int(_mc().get("relocation_free_max_count"), 1)
    with st.lock:
        sw = _state(st)
        if not sw.get("in_war"):
            return ok(code=E_COND)
        move_num = _int(sw.get("move_num"), 0)
        used_item = 0
        if move_num >= free_max:
            if st.item_count(610102) < 1:
                return ok(code=E_ITEM)
            st.add_item(610102, -1)
            used_item = 1
        old_pt = dict(sw.get("city_point") or {"x": 512, "y": 512})
        sw["city_point"] = {"x": x, "y": y}
        sw["move_num"] = move_num + 1
        st.save()
        st.audit("arsenal_war_move_city", category="activities",
                 before={"city_point": old_pt, "move_num": move_num},
                 after={"city_point": sw["city_point"], "move_num": sw["move_num"]},
                 detail={"free_max": free_max, "used_item": used_item, "ts": now})
        pushes = [("notify_backpack_update", {"type": "del", "data": [{"id": 610102, "count": 1}]})] if used_item else []
        mn = sw["move_num"]
    _flush(srv, conn, pushes)
    return ok(code=0, point={"x": x, "y": y}, move_num=mn)


# ---------------------------------------------------------------------------
# match result / rewards / MVP like
# ---------------------------------------------------------------------------

@_start("req_arsenal_war_last_battle_result")
def h_last_result(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        rnd = _last_wave(sw, info, now)
        if rnd is None:
            return ok(code=E_NO_LAST)
        if not (isinstance(sw.get("signup"), dict) and _int(sw["signup"].get("legion")) > 0):
            return ok(code=E_COND)
        rg = _int(sw.get("reward_group"), 1)
        snap = _battle_snapshot(sw, rg, rnd)
        mc = _mc()
        won = snap["won"]
        ally_pairs = _flat_pairs(mc.get("winner_reward" if won else "loser_reward") or [])
        try:
            gear = max(1, int(live_state.compute_power(st.data)))
        except Exception:  # noqa: BLE001
            gear = 1
        prow = _personal_reward_row(rg, 1 if won else 2, gear)
        pers_pairs = _pair_rows((prow or {}).get("reward") or [])
        ckey = "%s:%s:%s" % (snap["season"], rg, rnd)
        claimed = sw.setdefault("battle_claims", [])
        first = ckey not in claimed
        if first:
            out1, res1, bag1 = _grant(st, ally_pairs, "arsenal_war_battle_alliance_reward")
            if res1:
                # persist before the personal grant so resource ledger lines keep
                # their distinct reasons (alliance vs personal reward)
                st.save()
            out2, res2, bag2 = _grant(st, pers_pairs, "arsenal_war_battle_personal_reward")
            claimed.append(ckey)
            add_frac = 300 if won else 100
            sw["fraction"] = _int(sw.get("fraction"), 0) + add_frac
            st.save()
            st.audit("arsenal_war_battle_result_reward", category="activities",
                     before={"season": snap["season"], "reward_group": rg, "round": rnd,
                             "winner_side": snap["winner"], "claimed": False},
                     after={"claimed": True, "won": won, "gear": gear,
                            "personal_row_gear": _int((prow or {}).get("gear")),
                            "fraction": sw["fraction"]},
                     detail={"alliance_reward": out1, "personal_reward": out2,
                             "reward_key": "winner_reward" if won else "loser_reward",
                             "battle": snap.get("engine"), "ts": now})
            pushes = _grant_pushes(res1, bag1) + _grant_pushes(res2, bag2)
        else:
            out1, out2 = _merge_pairs(ally_pairs), _merge_pairs(pers_pairs)
            add_frac = 0
        a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
        aid = _int(a.get("aid"), MOCK_AID)
        lg = _int(sw.get("legion_id"), 1)
        enemy_aid = 90001 + (lg % 64)
        enemy_lg = 1 + (lg % 10)
        sides = [
            _side_info(aid, 1, str(a.get("abbr") or "MOCK"), str(a.get("name") or "Mock Alliance"),
                       snap["own_score"], max(1, len(snap["fighters"])), lg),
            _side_info(enemy_aid, 2, "ENMY", "Enemy Legion %d" % enemy_lg,
                       snap["enemy_score"], 1, enemy_lg),
        ]
        mvp_uid = snap["mvp_uid"]
        mvp = {"uid": mvp_uid, "score": snap["own_score"], "side": 1,
               "name": (str(a.get("name") or "Mock Alliance") if mvp_uid == MOCK_UID
                        else "Fighter %d" % mvp_uid),
               "image": 0, "upload_image": "", "like_uids": _like_list(sw, rg, rnd)}
        vs = {"value": snap["own_score"], "avg": snap["own_score"], "max": snap["own_score"],
              "is_new_record": first}
        player = {k: dict(vs) for k in ("score", "kill_num", "wound_num", "heal_num",
                                        "kill_score", "occupy_score", "pickup_score",
                                        "collect_score")}
        result = {"result": snap["winner"], "sides": sides, "mvp": mvp}
        alliance = {"side": 1, "add_fraction": add_frac,
                    "fraction_new": _int(sw.get("fraction"), 0)}
    _flush(srv, conn, pushes)
    return ok(code=0, result=result, alliance=alliance, player=player,
              alliance_reward=out1, personal_reward=out2)


@_start("req_arsenal_war_get_count_reward")
def h_count_reward(srv, conn, req):
    now = _now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        if info.get("phase") != "settle":
            return ok(code=E_COUNT_NONE)
        if not (isinstance(sw.get("signup"), dict) and _int(sw["signup"].get("legion")) > 0):
            return ok(code=E_COUNT_NONE)
        season = _int(sw.get("season"), 1)
        claimed = sw.setdefault("count_claimed", [])
        if season in claimed:
            return ok(code=E_ALREADY)
        pairs = _flat_pairs(_mc().get("count_reward") or [])
        out, res_add, bag_add = _grant(st, pairs, "arsenal_war_count_reward")
        claimed.append(season)
        st.save()
        st.audit("arsenal_war_count_reward", category="activities",
                 before={"season": season, "claimed": False},
                 after={"claimed": True, "reward": out},
                 detail={"pairs": pairs, "ts": now})
        pushes = _grant_pushes(res_add, bag_add)
    _flush(srv, conn, pushes)
    return ok(code=0)


@_start("req_arsenal_war_like_mvp")
def h_like_mvp(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        info = _sync(st, sw, now)
        rnd = _last_wave(sw, info, now)
        if rnd is None:
            return ok(code=E_MVP_INVALID)
        if not (isinstance(sw.get("signup"), dict) and _int(sw["signup"].get("legion")) > 0):
            return ok(code=E_COND)
        rg = _int(sw.get("reward_group"), 1)
        mvp_uid = _mvp_uid(sw, rg, rnd)
        if mvp_uid == MOCK_UID:
            return ok(code=E_MVP_LIKE_SELF)
        key = _like_key(sw, rg, rnd)
        likes_all = sw.setdefault("mvp_likes", {})
        likes = likes_all.setdefault(key, [])
        if MOCK_UID in likes:
            return ok(code=E_ALREADY)
        if len(likes) >= 20:
            return ok(code=E_MVP_LIKE_TOTAL)
        likes.append(MOCK_UID)
        st.save()
        st.audit("arsenal_war_like_mvp", category="activities",
                 before={"round": rnd, "mvp_uid": mvp_uid, "likes": len(likes) - 1},
                 after={"round": rnd, "mvp_uid": mvp_uid, "likes": len(likes)},
                 detail={"uid": MOCK_UID, "ts": now})
        out = list(likes[-20:])
    return ok(code=0, like_uids=out)


# ---------------------------------------------------------------------------
# cheats
# ---------------------------------------------------------------------------

@_start("req_cheat_arsenal_war_first_open")
def h_cheat_open(srv, conn, req):
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        sw["_cheat"] = {"battle": True, "round": 1}
        st.save()
        st.audit("arsenal_war_cheat_open", category="cheat", before={},
                 after={"cheat": dict(sw["_cheat"])}, detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_arsenal_war_timeup")
def h_cheat_timeup(srv, conn, req):
    """Cheat: advance the battle phases (round 1 -> 2 -> 3 -> 4 -> settle)."""
    now = _now()
    st = srv.state
    with st.lock:
        sw = _state(st)
        cur = sw.get("_cheat") if isinstance(sw.get("_cheat"), dict) else {}
        before = dict(cur)
        if cur.get("settle"):
            new = {"settle": True, "round": 4}
        elif cur.get("battle"):
            rnd = max(1, min(4, _int(cur.get("round"), 1)))
            new = {"settle": True, "round": 4} if rnd >= 4 else {"battle": True, "round": rnd + 1}
        else:
            new = {"battle": True, "round": 1}
        sw["_cheat"] = new
        _sync(st, sw, now)
        st.save()
        st.audit("arsenal_war_cheat_timeup", category="cheat", before={"cheat": before},
                 after={"cheat": new, "phase": sw.get("phase"), "round": sw.get("round")},
                 detail={"ts": now})
    return ok(code=0)


@_start("req_cheat_alliance_arsenal_war_set_fraction")
def h_cheat_fraction(srv, conn, req):
    now = _now()
    val = max(0, _int((req or {}).get("fraction")))
    st = srv.state
    with st.lock:
        sw = _state(st)
        before = _int(sw.get("fraction"), 0)
        sw["fraction"] = val
        st.save()
        st.audit("arsenal_war_cheat_fraction", category="cheat", before={"fraction": before},
                 after={"fraction": val}, detail={"ts": now})
    return ok(code=0)


# ---------------------------------------------------------------------------
# explicit deny for all unmodeled arsenal war protos
# ---------------------------------------------------------------------------

_UNMODELED = (
    "req_arsenal_war_spectator_enter_battlefield", "req_arsenal_war_spectator_battlefield_map_info",
    "req_arsenal_war_spectator_exit_battlefield", "req_arsenal_war_spectator_battlefield_stat_info",
    "req_cheat_arsenal_war_enter_battlefield", "req_cheat_arsenal_war_close_battlefield",
    "req_cheat_arsenal_war_next_stage", "req_cheat_arsenal_war_add_count",
)
for _n in _UNMODELED:
    features.handler(_n)(_deny)


def _register_remaining():
    p = Path(__file__).resolve().parent.parent / "research" / "game_proto_game_proto_c2s.txt"
    if not p.exists():
        return
    try:
        text = p.read_text("utf-8", errors="ignore")
    except OSError:
        return
    for n in re.findall(r"(?m)^(req_[a-zA-Z0-9_]*arsenal_war[a-zA-Z0-9_]*)\s+\d+", text):
        h = features.HANDLERS.get(n)
        if h is None or h.__module__ != __name__:
            features.HANDLERS[n] = _deny


_register_remaining()


AB.register(self_mod)
