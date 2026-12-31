"""Generate tools/arena_config.json from client arena_explore_* configs.

Sources (v1.35.46 client Lua chunks):
  * systemconfig.arena                  : matchmaking, ELO K, times, intervals,
                                         cross_server_open_time=30,
                                         cross_server_mail_rank=500,
                                         cross_server_banner,
                                         day_rank_remain=3, week_rank_remain=1,
                                         reward_mail_id [10056..10059]
  * arena_explore_config[1]             : daily reward (times=5, reward [109,100,560000,1])
  * arena_explore_buy (5)               : challenge-time prices [100,200,400,600,800] (diamonds)
  * arena_explore_refresh (9)           : opponent refresh prices [0,0,0,5,10,20,30,40,50]
  * arena_explore_award (7)             : victory/lose rewards by furnace (city) level range
  * arena_explore_ranking_award (50)    : rank_type 1..4 rank reward tiers
  * arena_explore_robot_atb (150)       : robot opponents (fight, point, show_info)
  * drop_conf (800004, 800038, 800088)  : reward drops used by arena awards
  * resource_conf slot2                 : resource ids
  * hero_level.ljbc                     : hero base power per level (for team power)

Run:  python tools/gen_arena_config.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA


def parse_generic(filename: str) -> dict:
    text = (TMP / (filename + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    for m in re.finditer(r"ConfigMeta\.BuildMeta\((\w+),\s*", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue  # _G.Empty_Table / no defaults
        end = G._balanced(text, pos)
        defaults = G._parse_table_value(text[pos + 1:end], refs)
        tgt = refs.get(m.group(1))
        if isinstance(tgt, dict):
            for k, v in list(tgt.items()):
                if isinstance(v, list) and not v:
                    tgt[k] = {}
        if isinstance(tgt, list):
            for i, e in enumerate(tgt):
                if isinstance(e, list) and not e:
                    e = {}
                    tgt[i] = e
                if isinstance(e, dict):
                    for dk, dv in defaults.items():
                        if dk not in e or e[dk] is None:
                            e[dk] = copy.deepcopy(dv)
        elif isinstance(tgt, dict):
            entries = [v for k, v in tgt.items() if k != "_list" and isinstance(v, dict)]
            entries += [e for e in (tgt.get("_list") or []) if isinstance(e, dict)]
            for e in entries:
                for dk, dv in defaults.items():
                    if dk not in e or e[dk] is None:
                        e[dk] = copy.deepcopy(dv)
    return refs


def pairs(v):
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def triples(v):
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 2, 3):
            try:
                out.append([int(v[i]), int(v[i + 1]), int(v[i + 2])])
            except (TypeError, ValueError):
                pass
    return out


def _list_of(refs: dict) -> list:
    for v in refs.values():
        if isinstance(v, list):
            return v
    return []


def main():
    # --- systemconfig.arena ---
    sys_text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    i = sys_text.find("\n\tarena = {")
    ob = sys_text.find("{", i)
    end = G._balanced(sys_text, ob)
    ac = G._parse_table_value(sys_text[ob + 1:end], {})
    system = {
        "default_score": int(ac["default_score"]),
        "free_challenge_times": int(ac["free_challenge_times"]),
        "elo_k_value": int(ac["elo_k_value"]),
        "refresh_opponent_interval": int(ac["refresh_opponent_interval"]),
        "opponent_front_count": int(ac["opponent_front_count"]),
        "opponent_front_range": int(ac["opponent_front_range"]),
        "opponent_back_count": int(ac["opponent_back_count"]),
        "opponent_back_range": int(ac["opponent_back_range"]),
        "report_count_limit": int(ac["report_count_limit"]),
        "battle_time_limit": int(ac["battle_time_limit"]),
        "day_rank_remain": int(ac["day_rank_remain"]),
        "week_rank_remain": int(ac["week_rank_remain"]),
        "cross_server_open_time": int(ac["cross_server_open_time"]),
        "cross_server_mail_rank": int(ac["cross_server_mail_rank"]),
        "cross_server_banner": str(ac.get("cross_server_banner") or ""),
        "reward_mail_id": [int(x) for x in (ac.get("reward_mail_id") or [])],
    }
    assert system["default_score"] == 1000 and system["free_challenge_times"] == 5 and system["elo_k_value"] == 20
    assert system["opponent_front_count"] == 3 and system["opponent_back_count"] == 2
    assert system["day_rank_remain"] == 3 and system["week_rank_remain"] == 1
    assert system["cross_server_open_time"] == 30 and system["cross_server_mail_rank"] == 500
    assert system["cross_server_banner"] == "arena_single_bg_001"
    assert system["reward_mail_id"] == [10056, 10057, 10058, 10059]

    daily_raw = _list_of(parse_generic("game_config_default_arena_explore_config"))
    assert len(daily_raw) >= 1
    daily = {"times": int(daily_raw[0]["times"]), "reward": pairs(daily_raw[0]["reward"]),
             "mail": int(daily_raw[0].get("mail") or 0)}
    assert daily["times"] == 5 and daily["reward"] == [[109, 100], [560000, 1]]

    buy = [int(x.get("price") or 0) for x in _list_of(parse_generic("game_config_default_arena_explore_buy"))]
    assert buy == [100, 200, 400, 600, 800], buy
    refresh = [int(x.get("price") or 0) for x in _list_of(parse_generic("game_config_default_arena_explore_refresh"))]
    assert refresh == [0, 0, 0, 5, 10, 20, 30, 40, 50], refresh

    awards_raw = _list_of(parse_generic("game_config_default_arena_explore_award"))
    assert len(awards_raw) == 7
    awards = []
    for a in awards_raw:
        cl = [int(x) for x in a.get("city_level") or [1, 999]]
        row = {"city_level": cl, "victory_award": pairs(a.get("victory_award")),
               "lose_award": pairs(a.get("lose_award"))}
        assert row["victory_award"], row
        awards.append(row)

    rank_refs = parse_generic("game_config_default_arena_explore_ranking_award")
    rank_rows = []
    for x in _list_of_slot2(rank_refs):
        rk = x.get("ranking")
        rank_rows.append({
            "rank_type": int(x.get("rank_type") or 4),
            "ranking": [int(rk[0]), int(rk[1])] if isinstance(rk, list) and len(rk) == 2 else None,
            "award": pairs(x.get("award")),
        })
    assert len(rank_rows) == 50
    assert sorted(set(r["rank_type"] for r in rank_rows)) == [1, 2, 3, 4]

    robots_raw = _list_of_slot2(parse_generic("game_config_default_arena_explore_robot_atb"))
    assert len(robots_raw) == 150
    robots = {}
    for idx, x in enumerate(robots_raw, 1):
        show = [int(v) for v in (x.get("show_info") or [])]
        assert len(show) % 3 == 0 and len(show) >= 3, (idx, show[:9])
        robots[str(idx)] = {
            "id": idx,
            "fight": int(x.get("fight") or 60000),
            "point": int(x.get("point") or 1000),
            "robot_name": str(x.get("robot_name") or ""),
            "head_icon": str(x.get("head_icon") or ""),
            "show_info": show,
        }
    assert min(r["fight"] for r in robots.values()) == 60000 and max(r["fight"] for r in robots.values()) == 166500

    # --- drop tables for reward ids >= 800000 ---
    drop_ids = set()
    for a in awards:
        for pair in a["victory_award"] + a["lose_award"]:
            if pair[0] >= 800000:
                drop_ids.add(pair[0])
    drop_refs = parse_generic("game_config_default_drop_conf")
    drop_s2 = drop_refs.get("slot2") or {}
    drops = {}
    for did in sorted(drop_ids):
        entry = drop_s2.get(did) or drop_s2.get(str(did))
        assert isinstance(entry, dict), ("missing drop", did)
        rates = triples(entry.get("rates"))
        assert rates, ("empty drop", did)
        drops[str(did)] = rates

    rc = G.parse_lua_data("game_config_default_resource_conf")["slot2"]
    resource_ids = sorted(int(k) for k in rc.keys() if str(k).isdigit())

    lv_raw = G.parse_lua_data("game_config_default_hero_level")["slot1"]
    hero_power = {str(i): int(x.get("power") or 0) for i, x in enumerate(lv_raw, 1)}
    assert len(hero_power) == 80 and hero_power["1"] == 5000

    out = {
        "meta": {
            "source": "client systemconfig.arena + arena_explore_config/buy/refresh/award/ranking_award/robot_atb + drop_conf + resource_conf + hero_level (v1.35.46)",
            "rules": [
                "daily reset: free_times_use=0, buy_times=0, left_times=0, refresh_opponent_times=0, daily_reward=false, last_reset_ts=now",
                "free challenges = 5/day; bought challenges stored in left_times (buy_times counts purchases, left_times remaining bought); prices 100/200/400/600/800 diamonds (arena_explore_buy)",
                "opponent refresh: first 3/day free, then arena_explore_refresh prices (5..50 diamonds); same refresh interval 2s returns current list without charge",
                "opponents are arena_explore_robot_atb robots (150 configs; fight 60000..166500, point 1000); robot payload only type=1,id (+scores/defence_power)",
                "fight: team power = sum(hero_level.power[effective level]) of selected recruited heroes; win if attack_power >= robot.fight; loss otherwise",
                "ELO K=20 on player score vs robot score (robot_scores initialized from robot.point, updated zero-sum); robot scores clamped >= 0",
                "rank = 1 + number of leaderboard participants with better (score desc, score_time asc, uid asc); single-account mock starts with only self (rank 1)",
                "fight rewards from arena_explore_award by furnace (city) level range; reward entries [id,count]: 800xxx ids are drop_conf drops rolled once per count, resources by resource_conf, others backpack items; lose_award applied on loss",
                "daily reward requires today's completed challenges >= 5 (arena_explore_config[1].times); grants [109,100]+[560000,1] once per day",
                "rank award lists (ArenaHelper.GetRankAwardList): local explore daily=rank_type 1, season=rank_type 2; cross explore daily=rank_type 3, season=rank_type 4",
                "cross explore mode: ArenaCtrl.IsOpenCrossArena() = cross_server_open_time(30) <= DayCount(server open midnight UTC, ArenaHelper.GetSeasonEndTime() - 604800) (next Monday 00:00 UTC, +1 week only for Saturday/Sunday opening week); natural accounts before SLG day 64 use arena_type=2 / cross_groupid=1 once open, otherwise arena_type=1 / 0",
                "UTC daily boundary (00:00): previous day's rank is settled once and the matching daily rank_type row is mailed (title Arena Daily Reward; configured rank_type 1 local or 3 cross); daily counters reset; max day_rank_remain(3) expired days are backfilled (estimated mail retention)",
                "Monday 00:00 UTC season boundary: previous week's rank is settled once and the matching season rank_type row is mailed (title Arena Season Reward; rank_type 2 local or 4 cross); score/robot_scores/players/opponents reset, reports/defence kept, season_history/audit stored, notify_new_mail_syn pushed; max week_rank_remain(1) expired week is backfilled (estimated)",
                "cross explore season mail is limited to ranks <= cross_server_mail_rank(500) (estimated; higher ranks archived without mail); local explore has no rank cutoff; reward_mail_id [10056..10059] recorded in audit detail (exact per-mail template mapping not exposed by client Lua)",
            ],
        },
        "system": system,
        "daily_reward": daily,
        "buy_prices": buy,
        "refresh_prices": refresh,
        "awards": awards,
        "ranking_awards": rank_rows,
        "robots": robots,
        "drops": drops,
        "resource_ids": resource_ids,
        "hero_power": hero_power,
    }
    (ROOT / "tools" / "arena_config.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("arena_config.json: robots", len(robots), "| awards", len(awards), "| ranking rows", len(rank_rows),
          "| drops", {k: len(v) for k, v in drops.items()}, "| daily", daily)
    print("system:", system)


def _list_of_slot2(refs: dict) -> list:
    s2 = refs.get("slot2")
    if isinstance(s2, list):
        return [x for x in s2 if isinstance(x, dict)]
    if isinstance(s2, dict):
        return [v for v in s2.values() if isinstance(v, dict)]
    return []


if __name__ == "__main__":
    main()
