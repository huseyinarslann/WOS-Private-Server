"""Arena (regular arena_explore): real robot/config opponents, ELO score,
rank, rewards, daily reward, challenge/refresh buying.

Config: tools/arena_config.json (tools/gen_arena_config.py) from client
systemconfig.arena + arena_explore_config/buy/refresh/award/ranking_award/
robot_atb + drop_conf + resource_conf + hero_level.

Implemented:
  * 5 free challenges/day; bought challenges (left_times) up to 5/day with
    prices 100/200/400/600/800 diamonds (101) from arena_explore_buy.
  * opponents = 5 robot ids sampled from 150 arena_explore_robot_atb configs;
    robot payload {type:1,id}; refresh first 3/day free then prices
    5..50 diamonds from arena_explore_refresh; 2s refresh interval returns the
    current list without charge.
  * req_arena_fight: validates recruited heroes, team power = sum of
    hero_level.power[effective level] (training_lev applied); win iff
    attack_power >= robot.fight; ELO K=20 updates player score and robot score
    (robot_scores initialized from robot.point); report stored (limit 50).
  * rank: among arena.players (starts with self only), sorted by score desc /
    score_time asc / uid asc; rank = 1 + better players.
  * rewards from arena_explore_award by furnace level range; 800xxx ids are
    drop_conf drops rolled per count, resources via resource_conf, other ids
    backpack items; lose_award applied on loss; ledger/audit.
  * req_arena_get_daily_reward: requires 5 completed challenges today; grants
    arena_explore_config[1].reward [109,100]+[560000,1] once/day.
  * req_arena_set_defence_heroes / get_defence_team_info / get_battle_data /
    report / read_report / rank_range.

Documented limits:
  * matchmaking picks random robots from the 150-robot config (opponent_front/
    back rank ranges are not applied because robots are not ranked entities).
  * hero team power uses base hero_level power only (no star/skills/equipment).
  * other real players' defence fights require arena.players entries with
    power/hero_array; default single-account state has only self.
  * arena_slg_* stays on the legacy path; ranking tier mail settlement is not
    sent (tiers parsed in config).
"""
from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path

import features
import features_live
import live_state
from features import ok, push

MOCK_UID = features.MOCK_UID
_LEGACY_DISPATCH = features_live.arena_dispatch
_CFG = None
_RNG = random.Random()


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "arena_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[arena] config load failed: %r" % (e,), flush=True)
            _CFG = {"system": {}, "daily_reward": {}, "buy_prices": [], "refresh_prices": [],
                    "awards": [], "robots": {}, "drops": {}, "resource_ids": [], "hero_power": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _day(ts) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(ts or 0)))


def _sys() -> dict:
    return config().get("system") or {}


def system() -> dict:
    return _sys()


def _res_ids() -> set[int]:
    return set(int(x) for x in (config().get("resource_ids") or []))


_GEAR_IDS = None


def _gear_ids() -> set[int]:
    """Hero gear eids from hero_gear_config.json (award drop 800038 grants
    these; they belong to equipment.common_gear, not the backpack)."""
    global _GEAR_IDS
    if _GEAR_IDS is None:
        try:
            p = Path(__file__).resolve().parent / "hero_gear_config.json"
            d = json.loads(p.read_text("utf-8"))
            _GEAR_IDS = set(int(k) for k in (d.get("equipment") or {}).keys())
        except Exception as e:  # noqa: BLE001
            print("[arena] hero_gear_config load failed: %r" % (e,), flush=True)
            _GEAR_IDS = set()
    return _GEAR_IDS


def _robots() -> dict:
    return config().get("robots") or {}


def _pair_list(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def _pad5(arr) -> list[int]:
    vals = []
    for x in arr or []:
        try:
            vals.append(int(x or 0))
        except (TypeError, ValueError):
            vals.append(0)
        if len(vals) >= 5:
            break
    return (vals + [0, 0, 0, 0, 0])[:5]


def hero_power(data: dict, hid: int) -> int:
    hid = int(hid or 0)
    if hid <= 0:
        return 0
    h = (data.get("heroes") or {}).get(str(hid))
    if not isinstance(h, dict):
        return 0
    lev = int(h.get("lev") or 1)
    tl = int(h.get("training_lev") or 0)
    eff = tl if tl > lev else lev
    eff = max(1, min(80, eff))
    return int((config().get("hero_power") or {}).get(str(eff)) or 0)


def team_power(data: dict, hero_array) -> int:
    return sum(hero_power(data, int(h or 0)) for h in (hero_array or []))


def _default_heroes(data: dict) -> list[int]:
    hs = []
    for k, h in (data.get("heroes") or {}).items():
        if isinstance(h, dict):
            hs.append((int(h.get("id") or k), int(h.get("lev") or 0), int(h.get("star") or 0)))
    hs.sort(key=lambda x: (-x[1], -x[2], x[0]))
    out = [x[0] for x in hs[:5]]
    return _pad5(out)


def _self_player(data: dict, a: dict, now: int) -> dict:
    p = a.setdefault("players", {}).setdefault(str(MOCK_UID), {})
    p["uid"] = MOCK_UID
    p.setdefault("nickName", str(data.get("nickname") or "Governor"))
    p.setdefault("lv", int(((data.get("buildings") or {}).get("301") or {}).get("lv", 1) or 1))
    p.setdefault("image", int((data.get("misc") or {}).get("image") or 1001))
    p.setdefault("fid", 1001)
    p.setdefault("kid", live_state.WORLD_KID)
    p.setdefault("vip", int((data.get("vip") or {}).get("level") or 0))
    p.setdefault("language", "tr")
    p["score"] = int(a.get("score") or _sys().get("default_score") or 1000)
    p.setdefault("score_time", int(a.get("score_time") or now))
    p["score_time"] = int(a.get("score_time") or now)
    p["power"] = int((data.get("misc") or {}).get("power") or live_state.compute_power(data))
    p.setdefault("hero_array", _pad5((a.get("base") or {}).get("hero_array") or _default_heroes(data)))
    return p


def _init_robots(a: dict) -> None:
    rs = a.get("robot_scores")
    if not isinstance(rs, dict):
        rs = {}
        a["robot_scores"] = rs
    for idx, r in _robots().items():
        rs.setdefault(str(idx), int(r.get("point") or 1000))


def _reset_daily(a: dict, now: int) -> None:
    base = a.setdefault("base", {})
    base["free_times_use"] = 0
    base["buy_times"] = 0
    base["left_times"] = 0
    base["last_reset_ts"] = now
    base["refresh_opponent_times"] = 0
    base["refresh_opponent_ts"] = 0
    base["daily_reward"] = False
    a["daily_claimed"] = False


def ensure_state(st, now: int | None = None) -> bool:
    """Initialise/migrate arena v2 state and apply daily reset."""
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        data = st.data
        a = data.get("arena")
        if not isinstance(a, dict):
            a = {}
            data["arena"] = a
            changed = True
        base = a.get("base")
        if not isinstance(base, dict):
            base = {}
            a["base"] = base
            changed = True
        if a.get("engine") != "v2":
            ha = _pad5(base.get("hero_array") or _default_heroes(data))
            ch = _pad5(base.get("challenge_hero") or ha)
            base.clear()
            base.update({
                "hero_array": ha, "free_times_use": 0, "buy_times": 0, "left_times": 0,
                "last_reset_ts": now, "challenge_hero": ch, "read_report_id": 0,
                "refresh_opponent_times": 0, "refresh_opponent_ts": 0, "daily_reward": False,
            })
            a["engine"] = "v2"
            a["score"] = int(a.get("score") or _sys().get("default_score") or 1000)
            a["score_time"] = now
            a["opponents"] = []
            a["reports"] = []
            a["next_report"] = 681001
            a["robot_scores"] = {}
            a["players"] = {}
            a["defence_heroes"] = ha
            a["daily_claimed"] = False
            changed = True
        for k, v in (("score", _sys().get("default_score") or 1000), ("score_time", now),
                     ("opponents", []), ("reports", []), ("next_report", 681001),
                     ("robot_scores", {}), ("players", {}), ("defence_heroes", None)):
            if k not in a or (isinstance(v, dict) and not isinstance(a.get(k), dict)) \
                    or (isinstance(v, list) and not isinstance(a.get(k), list)):
                a[k] = copy.deepcopy(v) if isinstance(v, (dict, list)) else v
                changed = True
        if not a.get("defence_heroes"):
            a["defence_heroes"] = list(base.get("hero_array") or _pad5([]))
            changed = True
        base["hero_array"] = _pad5(base.get("hero_array") or a["defence_heroes"])
        base["challenge_hero"] = _pad5(base.get("challenge_hero") or base["hero_array"])
        for k, v in (("free_times_use", 0), ("buy_times", 0), ("left_times", 0),
                     ("read_report_id", 0), ("refresh_opponent_times", 0),
                     ("refresh_opponent_ts", 0), ("daily_reward", False),
                     ("last_reset_ts", now)):
            if k not in base:
                base[k] = v
                changed = True
        if _day(base.get("last_reset_ts")) != _day(now):
            _reset_daily(a, now)
            changed = True
        _init_robots(a)
        sp = _self_player(data, a, now)
        if sp.get("power"):
            sp["hero_array"] = list(base["hero_array"])
        if a.get("_saved_marker") != 1:
            a["_saved_marker"] = 1
            changed = True
        if changed:
            st.save()
    return changed


def _ensure(st, now: int) -> dict:
    a = st.data.get("arena")
    if not isinstance(a, dict) or a.get("engine") != "v2":
        ensure_state(st, now)
        a = st.data["arena"]
    elif _day((a.get("base") or {}).get("last_reset_ts")) != _day(now):
        _reset_daily(a, now)
    _init_robots(a)
    _self_player(st.data, a, now)
    return a


def base_out(a: dict) -> dict:
    b = copy.deepcopy(a.get("base") or {})
    b["hero_array"] = _pad5(b.get("hero_array"))
    b["challenge_hero"] = _pad5(b.get("challenge_hero"))
    b["free_times_use"] = int(b.get("free_times_use") or 0)
    b["buy_times"] = int(b.get("buy_times") or 0)
    b["left_times"] = int(b.get("left_times") or 0)
    b["last_reset_ts"] = int(b.get("last_reset_ts") or 0)
    b["read_report_id"] = int(b.get("read_report_id") or 0)
    b["refresh_opponent_times"] = int(b.get("refresh_opponent_times") or 0)
    b["refresh_opponent_ts"] = int(b.get("refresh_opponent_ts") or 0)
    b["daily_reward"] = bool(b.get("daily_reward") or False)
    return b


def _rank_map(a: dict) -> dict[int, int]:
    players = [p for p in (a.get("players") or {}).values() if isinstance(p, dict)]
    players.sort(key=lambda p: (-int(p.get("score") or 0), int(p.get("score_time") or 0), int(p.get("uid") or 0)))
    return {int(p["uid"]): i + 1 for i, p in enumerate(players)}


def rank_of(a: dict, uid: int = MOCK_UID) -> int:
    return int(_rank_map(a).get(int(uid), 0))


def _player_info(p: dict) -> dict:
    return {
        "nickName": str(p.get("nickName") or "Governor"),
        "lv": int(p.get("lv") or 1), "uid": int(p.get("uid") or 0),
        "offline_time": int(p.get("offline_time") or 0), "power": int(p.get("power") or 0),
        "image": int(p.get("image") or 1001), "vip": int(p.get("vip") or 0),
        "language": str(p.get("language") or "tr"), "kid": int(p.get("kid") or live_state.WORLD_KID),
        "fid": int(p.get("fid") or 1001), "stove_lv": int(p.get("stove_lv") or p.get("lv") or 1),
    }


def _gen_opponents(st, a: dict, now: int, rng) -> list[dict]:
    """Sample 5 robot opponents from the 150 config entries (type 1 only id)."""
    ids = sorted(int(k) for k in _robots())
    n = min(len(ids), int(_sys().get("opponent_front_count") or 3) + int(_sys().get("opponent_back_count") or 2))
    picked = rng.sample(ids, n) if n < len(ids) else list(ids)
    out = [{"type": 1, "id": int(i)} for i in picked]
    a["opponents"] = out
    return out


def _get_opponents(st, a: dict, now: int, rng=None) -> list[dict]:
    opp = a.get("opponents") or []
    if not opp:
        opp = _gen_opponents(st, a, now, rng or _RNG)
    return [dict(x) for x in opp]


def _elo_delta(my_score: int, opp_score: int, win: bool) -> int:
    k = int(_sys().get("elo_k_value") or 20)
    expected = 1.0 / (1.0 + 10.0 ** ((int(opp_score) - int(my_score)) / 400.0))
    val = k * ((1.0 if win else 0.0) - expected)
    return int(val + 0.5) if val >= 0 else -int(-val + 0.5)


def _roll_drop(rates: list, rng) -> tuple[int, int]:
    total = sum(int(r[2]) for r in rates)
    roll = rng.randrange(total) if total > 0 else 0
    acc = 0
    for r in rates:
        acc += int(r[2])
        if roll < acc:
            return int(r[0]), int(r[1])
    return int(rates[-1][0]), int(rates[-1][1])


def grant_pairs(st, pairs: list, reason: str, rng) -> dict:
    """Grant arena reward pairs; 800xxx ids are drop_conf drops.
    Hero gear eids (award 800038 drops) go to equipment.common_gear (wear
    converts them to owned gear uids); resources by resource_conf; everything
    else to the backpack."""
    drops = config().get("drops") or {}
    rid_set = _res_ids()
    gear_ids = _gear_ids()
    totals: dict[int, int] = {}
    order: list[int] = []
    res_add, bag_add, equip_add = [], [], []
    equip_totals: dict[int, int] = {}
    details = []

    def _mark(iid: int, cnt: int):
        if iid <= 0 or cnt <= 0:
            return
        if iid in gear_ids:
            cg = st.data.setdefault("equipment", {}).setdefault("common_gear", {})
            cur = int(cg.get(str(iid), 0) or 0) + int(cnt)
            cg[str(iid)] = cur
            equip_totals[iid] = equip_totals.get(iid, 0) + int(cnt)
        elif iid in rid_set:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, reason)
            res_add.append({"id": iid, "count": cnt})
        else:
            st.add_item(iid, cnt)
            bag_add.append({"id": iid, "count": cnt})
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt

    for pair in pairs or []:
        try:
            iid, cnt = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        if cnt <= 0:
            continue
        if str(iid) in drops:
            for _ in range(cnt):
                di, dc = _roll_drop(drops[str(iid)], rng)
                _mark(di, dc)
                details.append({"drop": iid, "item": di, "count": dc})
        else:
            _mark(iid, cnt)
            details.append({"item": iid, "count": cnt})
    rewards = [{"id": i, "count": totals[i]} for i in order]
    equip_add = [{"eid": int(eid), "count": int(cnt)}
                 for eid, cnt in sorted(equip_totals.items()) if cnt > 0]
    return {"rewards": rewards, "res_add": res_add, "bag_add": bag_add,
            "equip_add": equip_add, "details": details}


def award_for_level(level: int) -> dict:
    lv = int(level or 0)
    rows = config().get("awards") or []
    for row in rows:
        cl = row.get("city_level") or [1, 999]
        if int(cl[0]) <= lv <= int(cl[1]):
            return row
    return rows[-1] if rows else {"victory_award": [], "lose_award": []}


def buy_challenge(st, times: int = 1, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    n = int(times or 1)
    prices = config().get("buy_prices") or []
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        done = int(base.get("buy_times") or 0)
        if n < 1:
            return {"code": 3503, "reason": "bad_times"}
        if done + n > len(prices):
            return {"code": 3503, "reason": "max_buy", "buy_times": done, "max": len(prices)}
        total = sum(int(x) for x in prices[done:done + n])
        if st.res(101) < total:
            return {"code": 51, "reason": "not_enough_diamonds", "need": total, "have": st.res(101)}
        before = {"buy_times": done, "left_times": int(base.get("left_times") or 0)}
        st.spend(101, total)
        st.note_resource_reason(101, "arena_buy_challenge")
        base["buy_times"] = done + n
        base["left_times"] = int(base.get("left_times") or 0) + n
        st.save()
        st.audit("arena_buy_challenge", category="arena", before=before,
                 after={"buy_times": base["buy_times"], "left_times": base["left_times"]},
                 detail={"count": n, "cost_diamonds": total})
        return {"code": 0, "base": base_out(a), "spent_res": [{"id": 101, "count": total}]}


def refresh_opponents(st, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    prices = config().get("refresh_prices") or [0]
    interval = int(_sys().get("refresh_opponent_interval") or 2)
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        count = int(base.get("refresh_opponent_times") or 0)
        last_ts = int(base.get("refresh_opponent_ts") or 0)
        if last_ts and now - last_ts < interval:
            # request too frequent: return current list without charge/state change
            return {"code": 0, "opponents": _get_opponents(st, a, now, rng),
                    "refresh_opponent_times": count, "refresh_opponent_ts": last_ts,
                    "too_frequent": True, "cost_diamonds": 0}
        price = int(prices[min(count, len(prices) - 1)] or 0)
        if price > 0 and st.res(101) < price:
            return {"code": 51, "reason": "not_enough_diamonds", "need": price, "have": st.res(101)}
        before = {"refresh_opponent_times": count, "refresh_opponent_ts": last_ts,
                  "opponents": [x.get("id") for x in a.get("opponents") or []]}
        if price > 0:
            st.spend(101, price)
            st.note_resource_reason(101, "arena_refresh_opponent")
        opp = _gen_opponents(st, a, now, rng)
        base["refresh_opponent_times"] = count + 1
        base["refresh_opponent_ts"] = now
        st.save()
        st.audit("arena_refresh_opponent", category="arena", before=before,
                 after={"refresh_opponent_times": count + 1, "refresh_opponent_ts": now,
                        "opponents": [x["id"] for x in opp]},
                 detail={"cost_diamonds": price})
        return {"code": 0, "opponents": opp, "refresh_opponent_times": count + 1,
                "refresh_opponent_ts": now, "too_frequent": False,
                "spent_res": ([{"id": 101, "count": price}] if price > 0 else [])}


def set_defence(st, hero_array, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        a = _ensure(st, now)
        arr = _pad5(hero_array)
        recruited = {int(h.get("id") or k) for k, h in (st.data.get("heroes") or {}).items() if isinstance(h, dict)}
        used = [h for h in arr if h > 0]
        if not used:
            return {"code": 3503, "reason": "empty_team"}
        for h in used:
            if h not in recruited:
                return {"code": 3503, "reason": "hero_not_recruited", "hero": h}
        if len(set(used)) != len(used):
            return {"code": 3503, "reason": "duplicate_hero"}
        before = {"hero_array": list(a["base"].get("hero_array") or [])}
        a["base"]["hero_array"] = arr
        a["defence_heroes"] = arr
        sp = (a.get("players") or {}).get(str(MOCK_UID))
        if isinstance(sp, dict):
            sp["hero_array"] = arr
        st.save()
        st.audit("arena_set_defence", category="arena", before=before, after={"hero_array": arr},
                 detail={"power": team_power(st.data, arr)})
        return {"code": 0, "base": base_out(a)}


def _defence_team(st, a: dict, uid: int, robot_id: int | None = None) -> dict:
    uid = int(uid or 0)
    robots = _robots()
    if robot_id is not None:
        uid = int(robot_id)
    if str(uid) in robots:
        r = robots[str(uid)]
        show = r.get("show_info") or []
        hmap = []
        for pos, i in enumerate(range(0, len(show) - 2, 3), 1):
            hmap.append({"pos": pos, "id": int(show[i]), "lv": int(show[i + 2]),
                         "star": int(show[i + 1]), "training_lev": 0})
        return {"code": 0, "hero_map": hmap, "expert_effect_map": [], "power": int(r.get("fight") or 0)}
    p = (a.get("players") or {}).get(str(uid))
    if not isinstance(p, dict):
        return {"code": 3503, "reason": "player_not_found"}
    arr = _pad5(p.get("hero_array") or _default_heroes(st.data))
    hmap = []
    for pos, hid in enumerate(arr, 1):
        if hid <= 0:
            continue
        h = (st.data.get("heroes") or {}).get(str(hid))
        if not isinstance(h, dict):
            continue
        hmap.append({"pos": pos, "id": hid, "lv": int(h.get("lev") or 1), "star": int(h.get("star") or 0),
                     "training_lev": int(h.get("training_lev") or 0)})
    return {"code": 0, "hero_map": hmap, "expert_effect_map": [],
            "power": team_power(st.data, arr)}


def fight(st, req: dict, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    req = req or {}
    otype = int(req.get("opponent_type") or 0)
    oid = int(req.get("opponent_id") or 0)
    heroes = _pad5(req.get("hero_array") or [])
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        sysc = _sys()
        free_used = int(base.get("free_times_use") or 0)
        left = int(base.get("left_times") or 0)
        free_max = int(sysc.get("free_challenge_times") or 5)
        if free_used >= free_max and left <= 0:
            return {"code": 3503, "reason": "no_challenge_times"}
        recruited = {int(h.get("id") or k) for k, h in (st.data.get("heroes") or {}).items() if isinstance(h, dict)}
        used = [h for h in heroes if h > 0]
        if not used:
            return {"code": 3503, "reason": "empty_team"}
        if len(set(used)) != len(used) or any(h not in recruited for h in used):
            return {"code": 3503, "reason": "invalid_hero"}
        atk_power = team_power(st.data, heroes)
        if atk_power <= 0:
            return {"code": 3503, "reason": "zero_power"}
        # opponent
        if otype == 1:
            if str(oid) not in _robots():
                return {"code": 3503, "reason": "robot_not_found"}
            if not any(int(x.get("id") or 0) == oid for x in (a.get("opponents") or [])
                       if isinstance(x, dict) and int(x.get("type") or 0) == 1):
                # allow fighting any listed robot; otherwise reject if list exists and id absent
                if a.get("opponents"):
                    return {"code": 3503, "reason": "opponent_not_in_list"}
            rc = _robots()[str(oid)]
            def_power = int(rc.get("fight") or 0)
            my_score = int(a.get("score") or 1000)
            opp_score = int((a.get("robot_scores") or {}).get(str(oid), rc.get("point") or 1000))
        else:
            if oid == MOCK_UID:
                return {"code": 3503, "reason": "self_fight"}
            pl = (a.get("players") or {}).get(str(oid))
            if not isinstance(pl, dict):
                return {"code": 3503, "reason": "player_not_found"}
            def_power = int(pl.get("power") or 0)
            my_score = int(a.get("score") or 1000)
            opp_score = int(pl.get("score") or 1000)
        win = atk_power >= def_power
        delta = _elo_delta(my_score, opp_score, win)
        my_new = max(0, my_score + delta)
        opp_new = max(0, opp_score - delta)
        rank_old = rank_of(a, MOCK_UID)
        # apply time consumption
        if free_used < free_max:
            base["free_times_use"] = free_used + 1
        else:
            base["left_times"] = left - 1
        base["challenge_hero"] = heroes
        # update scores
        a["score"] = my_new
        a["score_time"] = now
        sp = _self_player(st.data, a, now)
        sp["score"] = my_new
        sp["score_time"] = now
        sp["hero_array"] = list(base.get("hero_array") or _default_heroes(st.data))
        if otype == 1:
            a.setdefault("robot_scores", {})[str(oid)] = opp_new
        else:
            pl["score"] = opp_new
            pl["score_time"] = now
        rank_new = rank_of(a, MOCK_UID)
        # rewards
        lv = int(st.building_level(301) or 1)
        aw = award_for_level(lv)
        pairs = aw.get("victory_award") if win else aw.get("lose_award")
        if not pairs:
            pairs = aw.get("victory_award") or []
        granted = grant_pairs(st, pairs, "arena_fight", rng)
        # report
        rid = int(a.get("next_report") or 681001)
        a["next_report"] = rid + 1
        rep = {
            "id": rid, "atk_id": MOCK_UID, "atk_score_origin": my_score, "atk_score_new": my_new,
            "def_type": otype, "def_id": oid, "def_score_origin": opp_score, "def_score_new": opp_new,
            "win": bool(win), "revenged": False, "atk_attack_power": atk_power,
            "atk_defence_power": team_power(st.data, base.get("hero_array") or []),
            "def_defence_power": def_power, "time": now, "is_slg": False,
        }
        reps = a.setdefault("reports", [])
        reps.append(rep)
        lim = int(sysc.get("report_count_limit") or 50)
        if len(reps) > lim:
            del reps[:-lim]
        st.save()
        st.audit("arena_fight", category="arena",
                 before={"score": my_score, "rank": rank_old, "opp_score": opp_score,
                         "free_times_use": free_used, "left_times": left},
                 after={"score": my_new, "rank": rank_new, "opp_score": opp_new,
                        "free_times_use": int(base["free_times_use"]), "left_times": int(base["left_times"] or 0)},
                 detail={"opponent_type": otype, "opponent_id": oid, "win": bool(win),
                         "atk_power": atk_power, "def_power": def_power, "elo_delta": delta,
                         "rewards": granted["rewards"], "reward_details": granted["details"],
                         "furnace_level": lv, "report_id": rid})
        battle = features_live._battle_data(seed=rid, version=int(req.get("version") or 1),
                                            battle_type=2, me_win=bool(win), me_heroes=used)
        pawn = [{"index": i, "hp": 100 if win else 0} for i in range(6)]
        return {"code": 0, "base": base_out(a), "report": rep, "rank_old": rank_old,
                "rank_new": rank_new, "rewards": granted["rewards"],
                "res_add": granted["res_add"], "bag_add": granted["bag_add"],
                "equip_add": granted.get("equip_add") or [],
                "battle_data": battle, "pawn_status": pawn, "reward_expert_effect_map": []}


def get_daily_reward(st, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        cfg = config().get("daily_reward") or {}
        need = int(cfg.get("times") or 5)
        done_times = (int(base.get("free_times_use") or 0) + int(base.get("buy_times") or 0)
                      - int(base.get("left_times") or 0))
        if base.get("daily_reward"):
            return {"code": 3503, "reason": "already_claimed"}
        if done_times < need:
            return {"code": 3503, "reason": "not_completed", "done": done_times, "need": need}
        granted = grant_pairs(st, cfg.get("reward") or [], "arena_daily_reward", rng)
        base["daily_reward"] = True
        a["daily_claimed"] = True
        st.save()
        st.audit("arena_daily_reward", category="arena",
                 before={"daily_reward": False, "done_times": done_times},
                 after={"daily_reward": True, "done_times": done_times},
                 detail={"rewards": granted["rewards"], "details": granted["details"]})
        return {"code": 0, "base": base_out(a), "rewards": granted["rewards"],
                "res_add": granted["res_add"], "bag_add": granted["bag_add"],
                "equip_add": granted.get("equip_add") or []}


def rank_range(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        a = _ensure(st, now)
        rm = _rank_map(a)
        players = sorted((p for p in (a.get("players") or {}).values() if isinstance(p, dict)),
                         key=lambda p: rm.get(int(p.get("uid") or 0), 999999))
        rows = []
        for p in players:
            rows.append({"key": int(p.get("uid") or 0),
                         "value": [int(p.get("score") or 0), int(p.get("score_time") or 0),
                                   int(p.get("power") or 0)]})
        mine = next((r for r in rows if r["key"] == MOCK_UID), {"key": MOCK_UID, "value": [0, 0, 0]})
        return {"code": 0, "list_data": rows, "data": mine,
                "rank": int(rm.get(MOCK_UID, -1)), "cross_groupid": 0}


# ---------------------------------------------------------------------------
# dispatch + handlers
# ---------------------------------------------------------------------------

# Regular Arena opens with the Arena building (CityDefine.Arena = 326).
# Evidence from the client: build_levels 326 (max_lv 1, cost {}, time 2,
# preCond [301,8]); Guide_Arena_Build_1 triggers with IsSameBuildingLevel
# 301;8 and guides construction of 326 (GuideID.Arena_Build = 200118); the
# Arena screen is opened from the constructed building (Guide_Arena_Open_1
# runs on ARENA_MAIN_VIEW).  Natural accounts are gated on building 326 lv>=1;
# legacy mid-game fixtures keep the previous unrestricted behaviour.
ARENA_BUILDING_BID = 326


def building_lv(data: dict, bid: int) -> int:
    b = (data.get("buildings") or {}).get(str(int(bid)))
    if not isinstance(b, dict):
        return 0
    try:
        return int(b.get("lv") or 0)
    except (TypeError, ValueError):
        return 0


def arena_unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return True
    return building_lv(data, ARENA_BUILDING_BID) >= 1


def dispatch(srv, conn, name: str, req: dict) -> dict:
    if name.startswith("req_arena_slg"):
        if srv.state.data.get("natural_start"):
            import arena_slg
            return arena_slg.dispatch(srv, conn, name, req)
        return _LEGACY_DISPATCH(srv, conn, name, req)
    st = srv.state
    if not arena_unlocked(st.data):
        # No arena state/audit mutation before the Arena building exists.
        return ok(code=3503)
    req = req or {}
    now = _now()
    if name == "req_arena_get_opponent":
        with st.lock:
            a = _ensure(st, now)
            opp = _get_opponents(st, a, now)
        return ok(opponents=opp)
    if name == "req_arena_refresh_opponent":
        res = refresh_opponents(st, now)
        if res["code"] != 0:
            return ok(code=res["code"])
        if res.get("spent_res"):
            push(srv, conn, "notify_resource_update", {"type": "del", "data": res["spent_res"]})
        return ok(opponents=res["opponents"], refresh_opponent_times=res["refresh_opponent_times"],
                  refresh_opponent_ts=res["refresh_opponent_ts"])
    if name == "req_arena_fight":
        res = fight(st, req, now)
        if res["code"] != 0:
            return ok(code=res["code"])
        try:
            import daily as _daily
            _daily.add_progress(st, "arena_fight", 1, now)
        except Exception:  # noqa: BLE001
            pass
        if res.get("res_add"):
            push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
        if res.get("bag_add"):
            push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
        if res.get("equip_add"):
            push(srv, conn, "notify_equipment_update",
                 {"equip_common": res["equip_add"], "equip_detail_change": []})
        return ok(base=res["base"], report=res["report"], rank_old=res["rank_old"],
                  rank_new=res["rank_new"], rewards=res["rewards"], battle_data=res["battle_data"],
                  pawn_status=res["pawn_status"], reward_expert_effect_map=[])
    if name == "req_arena_buy_challenge_times":
        res = buy_challenge(st, int(req.get("buy_times") or 1), now)
        if res["code"] != 0:
            return ok(code=res["code"])
        if res.get("spent_res"):
            push(srv, conn, "notify_resource_update", {"type": "del", "data": res["spent_res"]})
        return ok(base=res["base"])
    if name == "req_arena_set_defence_heroes":
        res = set_defence(st, req.get("hero_array") or [], now)
        if res["code"] != 0:
            return ok(code=res["code"])
        return ok()
    if name == "req_arena_get_defence_team_info":
        with st.lock:
            a = _ensure(st, now)
            # robot ids are 1..150; but a player uid could coincide in theory - player table wins if present
            uid = int(req.get("uid") or 0)
            if str(uid) not in (a.get("players") or {}) and str(uid) in _robots():
                res = _defence_team(st, a, uid, robot_id=uid)
            else:
                res = _defence_team(st, a, uid)
        if res["code"] != 0:
            return ok(code=res["code"])
        return ok(hero_map=res["hero_map"], expert_effect_map=res["expert_effect_map"])
    if name == "req_arena_get_daily_reward":
        res = get_daily_reward(st, now)
        if res["code"] != 0:
            return ok(code=res["code"], base=base_out(_ensure(st, now)))
        if res.get("res_add"):
            push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
        if res.get("bag_add"):
            push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
        if res.get("equip_add"):
            push(srv, conn, "notify_equipment_update",
                 {"equip_common": res["equip_add"], "equip_detail_change": []})
        return ok(base=res["base"])
    if name == "req_arena_report":
        with st.lock:
            a = _ensure(st, now)
            reps = list(a.get("reports") or [])
        return ok(reports=reps)
    if name == "req_arena_read_report":
        with st.lock:
            a = _ensure(st, now)
            a["base"]["read_report_id"] = int(req.get("report_id") or 0)
            st.save()
        return ok()
    if name == "req_arena_get_battle_data":
        with st.lock:
            a = _ensure(st, now)
            rid = int(req.get("report_id") or 0)
            rep = next((r for r in a.get("reports") or [] if int(r.get("id") or 0) == rid), None)
        if not isinstance(rep, dict):
            return ok(code=3503)
        return ok(battle_data=features_live._battle_data(seed=rid, version=1, battle_type=2,
                                                         me_win=bool(rep.get("win")),
                                                         me_heroes=[]),
                  atk_attack_power=int(rep.get("atk_attack_power") or 0),
                  def_defence_power=int(rep.get("def_defence_power") or 0))
    if name == "req_arena_rank_range":
        return ok(**rank_range(st, now))
    return _LEGACY_DISPATCH(srv, conn, name, req)


# patch features_live.arena_dispatch so mock_server's explicit on_req_arena_*
# methods (which call features_live.arena_dispatch) use this module.
features_live.arena_dispatch = dispatch
