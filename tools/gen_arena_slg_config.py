"""Generate tools/arena_slg_config.json from the v1.35.46 client configs.

Sources (client Lua chunks decompiled by tools/gen_pet_config.py cache):
  * arena_slg_system_config[1]   : free challenges 5, front 3/range 50,
                                   back 2/range 100, default_score 1000,
                                   refresh interval 2s, report limit 50,
                                   battle_time_limit 1500, open_limit [11,64]
  * arena_slg_robot_atb          : 150 slots (141 robot configs; slots
                                   123,125,128,131,133,134,142,145,148 are
                                   empty), hero/soldier/buff packs, fight
                                   tiers 1123 / 6302 / 19365 / 114744 / 419436,
                                   point 1000
  * arena_slg_expert             : 3 expert definitions (7003/7004/7010)
  * arena_explore_config[1]      : shared ArenaRead daily reward (times 5,
                                   [109,100]+[560000,1], mail 10425)
  * arena_explore_buy            : shared ArenaRead challenge prices
                                   100/200/400/600/800 diamonds
  * arena_explore_refresh        : shared ArenaRead refresh prices
                                   0,0,0,5,10,20,30,40,50 diamonds
  * systemconfig.world_march     : default_troop_limit 500 (base arena troop
                                   capacity; the client uses max(attribute
                                   troop limit, this default))
  * soldiers                     : id -> soldier_type (1 infantry/shield,
                                   2 cavalry/spear, 3 archer), lv, quality,
                                   free_weight
  * systemconfig.arena           : shared ArenaRead system block
                                   (cross_server_open_time 30,
                                   cross_server_mail_rank 500, elo_k_value,
                                   reward_mail_id 10056..10059, ...)

LockConditionDefine.CONDITION_TYPE.BattleFieldDay = 11 and the client
BattleFieldDay check compares GetBattleFieldOpenDay() >= value; with the
server UTC-midnight anchor (notify_game_init utc_offset=0) this equals the
1-based server open day (unlock_module.server_day).

ArenaRead.GetDailyRewardCfg / GetChallengeCountPrice / GetRefreshCountPrice
are shared with arena_slg (ArenaSlgRead delegates to GRead.ArenaRead), so the
same values already parsed into arena_config.json are embedded here.

Run:  python -X utf8 tools/gen_arena_slg_config.py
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


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def groups(v, width: int) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - width + 1, width):
            try:
                out.append([int(v[i + j]) for j in range(width)])
            except (TypeError, ValueError):
                pass
    return out


def _systemconfig_block(key: str) -> dict:
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^\t%s = \{" % re.escape(key), text)
    if not m:
        raise KeyError(key)
    ob = text.find("{", m.start())
    end = G._balanced(text, ob)
    return G._parse_table_value(text[ob + 1:end], {})


def _systemconfig_value(key: str, subkey: str):
    return _systemconfig_block(key)[subkey]


def main():
    sys_ref = G.parse_lua_data("game_config_default_arena_slg_system_config")
    system = copy.deepcopy(sys_ref["slot0"][0])
    open_limit = [int(x) for x in system.get("open_limit") or []]
    if len(open_limit) != 2 or open_limit[0] != 11:
        raise SystemExit("unexpected arena_slg open_limit %r (expected [11, 64])" % (open_limit,))

    robots_ref = G.parse_lua_data("game_config_default_arena_slg_robot_atb")
    raw_robots = robots_ref["slot2"]
    robots = {}
    empty_ids = []
    for i, x in enumerate(raw_robots, 1):
        if not isinstance(x, dict) or not x.get("fight"):
            empty_ids.append(i)
            continue
        robots[str(i)] = {
            "id": int(i),
            "fight": int(x.get("fight") or 0),
            "point": int(x.get("point") or 0),
            "robot_name": str(x.get("robot_name") or ""),
            "head_icon": str(x.get("head_icon") or ""),
            # raw client layout: heros = [hero, star, lv, x] * n,
            # soldier = [soldier, star, count] * n, buff = [buff_id, value] * n
            "hero_groups": groups(x.get("heros") or [], 4),
            "soldier_groups": groups(x.get("soldier") or [], 3),
            "buff_pairs": pairs(x.get("buff") or []),
        }

    experts_ref = G.parse_lua_data("game_config_default_arena_slg_expert")
    experts = []
    for row in experts_ref.get("slot0") or []:
        if isinstance(row, dict):
            experts.append({"expert_ID": int(row.get("expert_ID") or 0),
                            "expert_skill": [int(s) for s in (row.get("expert_skill") or [])]})

    daily_ref = G.parse_lua_data("game_config_default_arena_explore_config")["slot0"][0]
    daily = {"times": int(daily_ref.get("times") or 0),
             "reward": pairs(daily_ref.get("reward") or []),
             "mail": int(daily_ref.get("mail") or 0)}
    buy_ref = G.parse_lua_data("game_config_default_arena_explore_buy")["slot0"]
    buy_prices = [int(r.get("price") or 0) for r in buy_ref if isinstance(r, dict)]
    refresh_ref = G.parse_lua_data("game_config_default_arena_explore_refresh")["slot1"]
    refresh_prices = []
    for r in refresh_ref:
        if isinstance(r, dict) and r.get("price") is not None:
            refresh_prices.append(int(r["price"]))
        else:
            refresh_prices.append(0)

    # arena_explore_ranking_award (50 rows, slot2 BuildMeta): rank_type 1=local
    # daily, 2=local season (ArenaHelper.GetRankAwardList non-cross 1+2),
    # 3=cross daily (ArenaHelper cross 3+4, ArenaSlgHelper.IsCrossSlg 3+4),
    # 4=season (ArenaSlgHelper local SLG 1+4, cross SLG 3+4).
    rank_ref = G.parse_lua_data("game_config_default_arena_explore_ranking_award",
                                apply_buildmeta=True)
    rank_awards = []
    for r in rank_ref.get("slot2") or []:
        if not isinstance(r, dict):
            continue
        ranking = [int(x) for x in (r.get("ranking") or [])]
        award_flat = r.get("award") or []
        award = []
        for i in range(0, len(award_flat) - 1, 2):
            award.append([int(award_flat[i]), int(award_flat[i + 1])])
        if len(ranking) != 2 or not award:
            continue
        rank_awards.append({
            "rank_type": int(r.get("rank_type") or 0),
            "ranking": ranking,
            "award": award,
        })
    by_type = {}
    for row in rank_awards:
        by_type[row["rank_type"]] = by_type.get(row["rank_type"], 0) + 1
    if len(rank_awards) != 50 or by_type != {1: 9, 2: 16, 3: 9, 4: 16}:
        raise SystemExit("unexpected arena ranking award rows: %d %r" % (len(rank_awards), by_type))

    soldiers_ref = G.parse_lua_data("game_config_default_soldiers")
    soldier_types = {}
    for k, v in (soldiers_ref.get("slot2") or {}).items():
        if not isinstance(v, dict):
            continue
        soldier_types[str(int(k))] = {
            "type": int(v.get("soldier_type") or 0),
            "lv": int(v.get("lv") or 0),
            "quality": int(v.get("quality") or 0),
            "free_weight": int(v.get("free_weight") or 0),
            "barrack_level": int(v.get("barrack_level") or 0),
        }

    try:
        troop_base = int(_systemconfig_value("world_march", "default_troop_limit"))
    except Exception:  # noqa: BLE001
        troop_base = 500

    shared_raw = _systemconfig_block("arena")
    shared_arena = {}
    for k, v in shared_raw.items():
        if isinstance(v, (int, float, str, list)):
            shared_arena[str(k)] = copy.deepcopy(v)
    if int(shared_arena.get("cross_server_open_time") or 0) != 30:
        raise SystemExit("unexpected systemconfig.arena.cross_server_open_time %r"
                         % (shared_arena.get("cross_server_open_time"),))
    if int(shared_arena.get("cross_server_mail_rank") or 0) != 500:
        raise SystemExit("unexpected systemconfig.arena.cross_server_mail_rank %r"
                         % (shared_arena.get("cross_server_mail_rank"),))

    out = {
        "meta": {
            "source": "client arena_slg_system_config + arena_slg_robot_atb + "
                      "arena_slg_expert + arena_explore_config/buy/refresh + "
                      "arena_explore_ranking_award + systemconfig.world_march + "
                      "soldiers (v1.35.46)",
            "open_condition": "LockConditionDefine.CONDITION_TYPE.BattleFieldDay=11; "
                              "GetBattleFieldOpenDay() >= 64 == server open day >= 64 "
                              "(UTC midnight anchor)",
            "rules": [
                "daily reset (UTC day): free_times_use=0, buy_times=0, left_times=0, "
                "refresh_opponent_times=0, daily_reward=false, last_reset_ts=now",
                "free challenges = 5/day; bought challenges stored in left_times "
                "(buy_times counts purchases); 5 purchase slots at 100/200/400/600/800 diamonds",
                "opponent refresh: first 3/day free, then 5/10/20/30/40/50 diamonds; "
                "requests within refresh_opponent_interval (2s) return the current list unchanged",
                "opponents: 3 front + 2 back from the 141 configured robots (slots "
                "123/125/128/131/133/134/142/145/148 are empty in client config); "
                "matchmaking uses robot scores (config point=1000) within +50/-100 score ranges",
                "robot tiers (fight): 1-30=1123, 31-60=6302, 61-90=19365, "
                "91-120=114744, 121-150=419436 (excluding empty slots)",
                "team power = sum(hero_level.power[effective level]) + "
                "sum(soldier count * max free_weight of owned soldier tier for that type)",
                "win iff attacker team power >= defender power (robot fight / player defence power); "
                "ELO K=20 from systemconfig.arena (shared ArenaRead system cfg)",
                "daily reward requires 5 completed challenges: [109,100]+[560000,1], mail 10425",
                "fight rewards: arena_explore_award victory/lose by furnace level "
                "(shared arena_config.json via ArenaRead)",
                "rank lists (ArenaSlgHelper.GetRankAwardList): local SLG daily=rank_type 1 "
                "+ season=rank_type 4; cross SLG daily=rank_type 3 + season=rank_type 4; "
                "weekly season boundary Monday 00:00 UTC, settlement computes the previous "
                "rank and mails the matching rank_type 4 award, then resets "
                "score/robot_scores/players/opponents/reports",
                "cross-server mode (ArenaCtrl.IsOpenCrossArena): arena_type 4, "
                "cross_groupid 1; natural SLG unlock day 64 is always after the "
                "cross_server_open_time=30 condition, so natural accounts enter 4/1; "
                "cross settlement mail applies to ranks <= cross_server_mail_rank (500, "
                "estimated eligibility cutoff); a mode change settles the old mode on "
                "Monday first or archives+resets mid-week",
            ],
        },
        "system": system,
        "shared_arena": shared_arena,
        "cross_server": {
            "open_time_days": int(shared_arena.get("cross_server_open_time") or 30),
            "mail_rank_limit": int(shared_arena.get("cross_server_mail_rank") or 500),
            "group_id": 1,
            "group_id_estimated": True,
            "rule": "Client ArenaCtrl.IsOpenCrossArena: cross_server_open_time <= "
                    "TimeUtil.DayCount(TimeUtil.GetSeverOpenTime(), "
                    "ArenaHelper.GetSeasonEndTime() - 604800); "
                    "GetSeasonEndTime = NextMondayZeroTime(now) + 604800 only while "
                    "IsOpenWeekendWeek (opened Sat/Sun and same week). ArenaSlg unlocks "
                    "server day 64 (week Monday day count >= 58 > 30), so natural "
                    "accounts enter arena_type 4 with cross_groupid 1 (single real "
                    "kingdom group; no rival servers or players invented).",
        },
        "open_condition": {
            "condition_type": open_limit[0],
            "condition": "battlefield_day",
            "value": open_limit[1],
            "open_limit": open_limit,
        },
        "troop_limit_base": troop_base,
        "daily_reward": daily,
        "buy_prices": buy_prices,
        "refresh_prices": refresh_prices,
        "rank_awards": rank_awards,
        "season_rule": {
            "week_start": "monday_00_utc",
            "local_daily_rank_type": 1,
            "local_season_rank_type": 4,
            "cross_daily_rank_type": 3,
            "cross_season_rank_type": 4,
        },
        "robots": robots,
        "empty_robot_ids": empty_ids,
        "experts": experts,
        "soldier_types": soldier_types,
    }
    dst = ROOT / "tools" / "arena_slg_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote %s: robots=%d empty=%d experts=%d buy=%d refresh=%d soldiers=%d troop_base=%d"
          % (dst, len(robots), len(empty_ids), len(experts), len(buy_prices),
             len(refresh_prices), len(soldier_types), troop_base))


if __name__ == "__main__":
    main()
