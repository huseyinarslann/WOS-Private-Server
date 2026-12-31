"""Generate tools/slg3_league_config.json from client v1.35.46 configs.

SLG 3 League / 3-Team Champion (activity 2980001, activity type 2980).
Tables extracted from the shipped Lua configs:
  * activity_prefab[2980001]: name slg_3team_champion_ui_42, duration
    [86400, 172800, 86400, 86400, 126000, 133200] = 8 days
    (preview 1d, apply 2d, qualifiers 1d, knockout 1d, finals 35h, display 37h).
  * slg_3_league_config[1]: 50 fields - level_require 30, qualifiers_start
    43200, qualifiers_coolown 3600, qualifiers_max_round 10,
    qualifiers_defeat_times 3, battle_settlement_waiting_time 900,
    battle_settlement_match_show_time 300, pre_war_deadline 60,
    eliminations_timeline [36000, 57600, 79200], finals_timeline
    [39600, 82800, 126000], qualifiers_battle_points [0.0015, 0.001, 500000],
    hero_soldier_num 100000, declaration_cd 300, like_num 3,
    like_reward [100003, 1], bet_item 700101, bet_mininum 1, bet_max 200,
    bet_limit 5, bet_interval 300, bet_close_waiting_time 46800,
    eliminations_bet_odds 2, finals_bet_odds 2, loss_return_rate 100,
    mail ids 10340..10393 and 10370/10371/10374/10378.
  * slg_3_league_match_plan: 63 matches (stage 4 knockout: 8 groups x 7
    matches = 56, match ids 1..56; stage 5 finals: 1 group x 7 matches,
    ids 57..63; round 1 uses seeds [1,seed], later rounds reference source
    match ids).
  * slg_3_league_pq_reward: 10 qualifier rounds (victory_reward
    [700101,100,510001,1,510027,1,500231,1]; mail_defeat_reward
    [700101,50,510027,1,500230,5]).
  * slg_3_league_rank_reward: 7 rows, season [1,9999];
    slg_3_league_server_reward: 5 rows.
  * slg_3_league_honor: 2 rows; slg_3_league_process: 7 nodes;
    slg_3_league_war_group: 26 groups (show_reward [302685,7134,7135]).
  * slg_3_league_task_group: 2 groups (server_condition [24,0,224] and
    [24,225,9999999999] = server open day ranges).
  * slg_3_league_task: 70 tasks (2 groups x 5 chains x 7 tiers; task types
    105 login days, 120 alliance donate, 137 gather 102 meat,
    160 defeat Polar Terror, 133 speedup minutes).
  * slg_3_league_skin_config: 14 rows.
  * game_proto_errcode.lua: err_slg_3_league_* codes 40930..40984.
  * systemconfig.world_march.default_troop_limit = 500.

Run:  python -X utf8 tools/gen_slg3_league_config.py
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

CACHE_DIRS = (
    Path(r"C:\Users\swart\AppData\Local\Temp\opencode\slg3_tmp"),
    Path(r"C:\Users\swart\AppData\Local\Temp\opencode\ff_tmp"),
)
TMP = CACHE_DIRS[0]
OUT = Path(__file__).resolve().parent / "slg3_league_config.json"

NEEDED = (
    "game_config_default_slg_3_league_config",
    "game_config_default_slg_3_league_honor",
    "game_config_default_slg_3_league_match_plan",
    "game_config_default_slg_3_league_pq_reward",
    "game_config_default_slg_3_league_process",
    "game_config_default_slg_3_league_rank_reward",
    "game_config_default_slg_3_league_server_reward",
    "game_config_default_slg_3_league_skin_config",
    "game_config_default_slg_3_league_task",
    "game_config_default_slg_3_league_task_group",
    "game_config_default_slg_3_league_war_group",
    "game_config_default_slg3_team_champ_process",
    "game_config_default_activity_prefab",
    "game_config_default_systemconfig",
    "game_proto_errcode",
)


def _lua_path(name: str) -> Path:
    for d in CACHE_DIRS:
        p = d / (name + ".lua")
        if p.exists() and p.stat().st_size > 0:
            return p
    dst = TMP / (name + ".lua")
    pkg = ROOT / "tools" / "python" / "Lib" / "site-packages"
    if pkg.exists() and str(pkg) not in sys.path:
        sys.path.insert(0, str(pkg))
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    TMP.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))
    return dst


def _parse(name: str) -> dict:
    text = _lua_path(name).read_text("utf-8", errors="ignore")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    for m in re.finditer(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        defaults = G._parse_table_value(text[pos + 1:end], refs)
        if not isinstance(defaults, dict) or not defaults:
            continue
        for row in G._slot_values(refs.get(m.group(1))):
            for dk, dv in defaults.items():
                if dk not in row or row[dk] is None:
                    row[dk] = copy.deepcopy(dv)
    return refs


def _clean(v):
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()
                if not callable(x)}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    return str(v)


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([_int(flat[i]), _int(flat[i + 1])])
    return out


def _rows(v) -> list[dict]:
    if isinstance(v, dict):
        if "slot1" in v or "slot0" in v:
            return _rows(v.get("slot1", v.get("slot0")))
        return [_clean(x) for x in v.values() if isinstance(x, dict)]
    if isinstance(v, list):
        return [_clean(x) for x in v if isinstance(x, dict)]
    return []


def _slot_rows(refs: dict, key: str) -> list:
    v = refs.get(key)
    if isinstance(v, dict):
        for k in ("_list", "slot1", "slot0", "slot2"):
            if k in v and isinstance(v[k], list):
                return v[k]
        return [x for x in v.values() if isinstance(x, dict)]
    return v if isinstance(v, list) else []


def main() -> None:
    cfg_ref = _parse("game_config_default_slg_3_league_config")
    cfg_rows = _slot_rows(cfg_ref, "slot0")
    assert len(cfg_rows) == 1, len(cfg_rows)
    cfg = _clean(cfg_rows[0])
    assert _int(cfg["activity_id"]) == 2980001
    assert _int(cfg["level_require"]) == 30
    assert _int(cfg["qualifiers_start"]) == 43200
    assert _int(cfg["qualifiers_coolown"]) == 3600
    assert _int(cfg["qualifiers_defeat_times"]) == 3
    assert _int(cfg["qualifiers_max_round"]) == 10
    assert _int(cfg["battle_settlement_waiting_time"]) == 900
    assert _int(cfg["pre_war_deadline"]) == 60
    assert _int(cfg["hero_soldier_num"]) == 100000
    assert _int(cfg["bet_item"]) == 700101
    assert _int(cfg["bet_limit"]) == 5 and _int(cfg["bet_max"]) == 200
    assert _int(cfg["bet_interval"]) == 300
    assert _int(cfg["bet_close_waiting_time"]) == 46800
    assert _int(cfg["declaration_cd"]) == 300
    assert _int(cfg["like_num"]) == 3
    assert _pairs(cfg["like_reward"]) == [[100003, 1]]
    assert [float(x) for x in cfg["eliminations_timeline"]] == [36000, 57600, 79200]
    assert [float(x) for x in cfg["finals_timeline"]] == [39600, 82800, 126000]
    assert [float(x) for x in cfg["qualifiers_battle_points"]] == [0.0015, 0.001, 500000]

    ap = _parse("game_config_default_activity_prefab")
    ap_rows = ap.get("slot2") or {}
    activity = _clean(ap_rows.get(2980001) or ap_rows.get("2980001"))
    assert isinstance(activity, dict) and activity, "activity_prefab 2980001 missing"
    assert _int(activity["activity_type"]) == 2980
    assert [int(x) for x in activity["duration"]] == [86400, 172800, 86400, 86400, 126000, 133200]
    sub_activities = {}
    for aid in (37, 38, 39, 40, 41):
        row = ap_rows.get(aid)
        if isinstance(row, dict):
            sub_activities[str(aid)] = _clean(row)

    match_ref = _parse("game_config_default_slg_3_league_match_plan")
    plan_raw = _slot_rows(match_ref, "slot1")
    assert len(plan_raw) == 63, len(plan_raw)
    plan = []
    for i, row in enumerate(plan_raw, 1):
        r = _clean(row)
        r["id"] = i
        r["stage"] = _int(r.get("stage"))
        r["group"] = _int(r.get("group"))
        r["round"] = _int(r.get("round"))
        r["schedule"] = _int(r.get("schedule"), 1) or 1
        r["blue_legion"] = [_int(x) for x in (r.get("blue_legion") or [])]
        r["red_legion"] = [_int(x) for x in (r.get("red_legion") or [])]
        plan.append(r)
    assert [r["stage"] for r in plan].count(4) == 56
    assert [r["stage"] for r in plan].count(5) == 7
    assert plan[0]["id"] == 1 and plan[0]["stage"] == 4 and plan[0]["group"] == 1
    assert plan[0]["blue_legion"] == [1, 1] and plan[0]["red_legion"] == [1, 2]
    assert plan[56]["id"] == 57 and plan[56]["stage"] == 5
    assert plan[56]["blue_legion"] == [4, 1] and plan[56]["red_legion"] == [4, 8]
    assert plan[62]["id"] == 63 and plan[62]["round"] == 3

    pq_raw = _slot_rows(_parse("game_config_default_slg_3_league_pq_reward"), "slot1")
    assert len(pq_raw) == 10
    pq_rewards = []
    for i, row in enumerate(pq_raw, 1):
        r = _clean(row)
        r["round"] = i
        r["victory_reward"] = _pairs(r.get("victory_reward"))
        r["mail_defeat_reward"] = _pairs(r.get("mail_defeat_reward"))
        assert r["victory_reward"] == [[700101, 100], [510001, 1], [510027, 1], [500231, 1]]
        assert r["mail_defeat_reward"] == [[700101, 50], [510027, 1], [500230, 5]]
        pq_rewards.append(r)

    rank_raw = _slot_rows(_parse("game_config_default_slg_3_league_rank_reward"), "slot1")
    assert len(rank_raw) == 7
    rank_rewards = []
    for row in rank_raw:
        r = _clean(row)
        r["rank_range"] = [_int(x) for x in r["rank_range"]]
        r["season"] = [_int(x) for x in r.get("season", [1, 9999])]
        r["reward"] = _pairs(r.get("reward"))
        rank_rewards.append(r)
    server_raw = _slot_rows(_parse("game_config_default_slg_3_league_server_reward"), "slot1")
    assert len(server_raw) == 5
    server_rewards = []
    for row in server_raw:
        r = _clean(row)
        r["rank_range"] = [_int(x) for x in r["rank_range"]]
        r["season"] = [_int(x) for x in r.get("season", [1, 9999])]
        r["reward"] = _pairs(r.get("reward"))
        server_rewards.append(r)

    honor_raw = _slot_rows(_parse("game_config_default_slg_3_league_honor"), "slot1")
    assert len(honor_raw) == 2
    process_raw = _slot_rows(_parse("game_config_default_slg_3_league_process"), "slot1")
    assert len(process_raw) == 7
    process = []
    for row in process_raw:
        r = _clean(row)
        r["stage"] = _int(r.get("stage"))
        r["node_order"] = _int(r.get("node_order"))
        r["node_time"] = _int(r.get("node_time"))
        process.append(r)
    process.sort(key=lambda r: (r["stage"], r["node_order"]))

    wg_raw = _slot_rows(_parse("game_config_default_slg_3_league_war_group"), "slot1")
    assert len(wg_raw) == 26
    war_groups = []
    for row in wg_raw:
        r = _clean(row)
        r["group_id"] = _int(r.get("group_id"))
        r["show_reward"] = [_int(x) for x in r.get("show_reward") or []]
        assert r["show_reward"] == [302685, 7134, 7135]
        war_groups.append(r)

    tg_raw = _slot_rows(_parse("game_config_default_slg_3_league_task_group"), "slot0")
    assert len(tg_raw) == 2
    task_groups = []
    for i, row in enumerate(tg_raw, 1):
        r = _clean(row)
        r["group_idx"] = i
        r["server_condition"] = [float(x) for x in r["server_condition"]]
        task_groups.append(r)
    assert task_groups[0]["server_condition"] == [24.0, 0.0, 224.0]
    assert task_groups[1]["server_condition"] == [24.0, 225.0, 9999999999.0]

    task_ref = _parse("game_config_default_slg_3_league_task")
    task_slot2 = task_ref.get("slot2") or {}
    tasks = {}
    for tid, row in sorted(task_slot2.items(), key=lambda kv: int(kv[0])):
        if not isinstance(row, dict):
            continue
        r = _clean(row)
        r["id"] = int(tid)
        r["task_group"] = _int(r.get("task_group"))
        r["task_type"] = _int(r.get("task_type"))
        r["num"] = _int(r.get("num"))
        r["preconditions"] = _int(r.get("preconditions"))
        r["category"] = _int(r.get("category"))
        r["jump"] = [_int(x) for x in (r.get("jump") or []) if _int(x) > 0 or x == 0]
        r["reward"] = _pairs(r.get("reward"))
        tasks[str(tid)] = r
    assert len(tasks) == 70, len(tasks)
    group_ids = {t["task_group"] for t in tasks.values()}
    assert group_ids == {1, 2}
    for g in (1, 2):
        gt = [t for t in tasks.values() if t["task_group"] == g]
        assert len(gt) == 35
        assert sum(1 for t in gt if not t["preconditions"]) == 5
        assert {t["task_type"] for t in gt} == {105, 120, 137, 160, 133}

    skin_ref = _parse("game_config_default_slg_3_league_skin_config")
    skins = _clean(skin_ref.get("slot1") or {})
    assert isinstance(skins, dict) and len(skins) == 14

    sys_ref = _parse("game_config_default_systemconfig")
    wm = (sys_ref.get("slot1") or {}).get("world_march") if isinstance(sys_ref.get("slot1"), dict) else None
    if not isinstance(wm, dict):
        wm = {}
        for v in sys_ref.values():
            if isinstance(v, dict) and isinstance(v.get("world_march"), dict):
                wm = v["world_march"]
                break
    troop_base = _int(wm.get("default_troop_limit"), 500)

    err_text = _lua_path("game_proto_errcode").read_text("utf-8", errors="ignore")
    errors = {}
    for m in re.finditer(r"(?m)^\s*(err_slg_3_league_\w+)\s*=\s*(\d+)", err_text):
        errors[m.group(1)] = _int(m.group(2))
    assert errors.get("err_slg_3_league_level_not_enough") == 40946
    assert errors.get("err_slg_3_league_already_apply") == 40970
    assert errors.get("err_slg_3_league_manifesto_ban_ts") == 40948
    assert errors.get("err_slg_3_league_not_champion") == 40968
    assert errors.get("err_slg_3_league_guess_cancel_cd") == 40983
    assert len(errors) >= 40, len(errors)

    durations = [int(x) for x in activity["duration"]]
    stage_ends = []
    acc = 0
    for d in durations:
        acc += d
        stage_ends.append(acc)
    assert acc == 8 * 86400

    mail_ids = {k: _int(v) for k, v in cfg.items()
                if k.endswith("_mail") or k.endswith("_publicize")}
    out = {
        "meta": {
            "source": "client v1.35.46 slg_3_league_* (11 tables) + slg3_team_champ_process "
                      "+ activity_prefab[2980001] + systemconfig.world_march + game_proto_errcode",
            "activity_id": 2980001,
            "activity_type": 2980,
            "activity_name": "slg_3team_champion_ui_42",
            "duration": durations,
            "cycle_seconds": acc,
            "stage_end_offsets": stage_ends,
            "schedule_estimated": True,
            "combat_estimated": True,
            "notes": [
                "8-day cycle (sum of activity_prefab[2980001].duration) anchored at the server "
                "open UTC midnight (data.created - created % 86400): stage 1 preview 86400s, "
                "stage 2 sign-up 172800s, stage 3 qualifiers 86400s, stage 4 knockout 86400s, "
                "stage 5 finals 126000s, stage 6 display 133200s.",
                "Qualifier rounds start at stage3_start + qualifiers_start(43200) + "
                "qualifiers_coolown(3600)*(round-1) for rounds 1..10; knockout rounds at "
                "stage4_start + eliminations_timeline [36000,57600,79200]; finals rounds at "
                "stage5_start + finals_timeline [39600,82800,126000] (round 3 starts at the "
                "display boundary); matches settle at round_start + battle_settlement_waiting_time(900).",
                "Single real account: no rival Chiefs are invented. The local player enters "
                "bye/walkover matches; 3v3 relay battle simulation is implemented for real "
                "two-side matches (formation powers from hero+soldier state) and marked estimated.",
                "qualifiers battle points [0.0015, 0.001, 500000] interpreted as win rate, "
                "loss rate and cap (estimated).",
                "guess odds 2 (win payout 2x stake) and loss_return_rate 100 interpreted as "
                "100% of stake lost (estimated); bet cancellation allowed after bet_interval 300s.",
                "formation capacity = world_march.default_troop_limit (500) + hero_soldier_num "
                "(100000) = 100500; attribute/research troop-limit bonuses are not modelled.",
                "task types: 105 login days, 120 alliance donate count, 137 meat(102) gathered, "
                "160 Polar Terrors defeated, 133 speedup minutes (empty condition = any speedup).",
            ],
        },
        "activity": activity,
        "sub_activities": sub_activities,
        "config": cfg,
        "mail_ids": mail_ids,
        "match_plan": plan,
        "pq_rewards": pq_rewards,
        "rank_rewards": rank_rewards,
        "server_rewards": server_rewards,
        "honors": [_clean(x) for x in honor_raw],
        "process": process,
        "war_groups": war_groups,
        "task_groups": task_groups,
        "tasks": tasks,
        "skins": skins,
        "guess": {
            "bet_item": _int(cfg["bet_item"]),
            "bet_mininum": _int(cfg["bet_mininum"]),
            "bet_max": _int(cfg["bet_max"]),
            "bet_limit": _int(cfg["bet_limit"]),
            "bet_interval": _int(cfg["bet_interval"]),
            "bet_close_waiting_time": _int(cfg["bet_close_waiting_time"]),
            "eliminations_bet_odds": _int(cfg["eliminations_bet_odds"]),
            "finals_bet_odds": _int(cfg["finals_bet_odds"]),
            "loss_return_rate": _int(cfg["loss_return_rate"]),
        },
        "like": {"like_num": _int(cfg["like_num"]), "like_reward": _pairs(cfg["like_reward"])},
        "errors": errors,
        "system": {
            "default_troop_limit": troop_base,
            "hero_soldier_num": _int(cfg["hero_soldier_num"]),
            "formation_count": 3,
            "team_member_count": 3,
            "battlefield_max_round": 5,
            "primary_advancement_rank": 64,
            "disuse_advancement_rank": 8,
            "primary_match_base": 100,
            "manifesto_min": 3,
            "manifesto_max": 30,
            "qualifiers_match_base": 100,
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes;",
          "plan", len(plan), "tasks", len(tasks), "errors", len(errors))


if __name__ == "__main__":
    main()
