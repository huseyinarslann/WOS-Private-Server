"""Generate tools/mobilization_config.json from client v1.35.46 Lua configs.

Alliance Mobilization (activity 2300001, activity_type 2300).

Sources (decompiled into lua_tmp; chunks under research/luachunks):
  * game_config_default_activity_prefab[2300001]: activity_type 2300,
    name league_name_1, duration [518400, 86400] (6 days active + 1 day
    settlement), icon/calendar data, ending_reminder_item 630300.
  * game_config_default_systemconfig.mobilization_conf: player_level 10,
    alliance_count 15, refresh_time 1800, buy_cost [0,50,50,50,200,200,200,
    1000,1000,1000], receive_count 9, special_count 10, optional_itemid
    510028, unlimited_goal 200, unlimited_reward [801211], personal_position
    {count 2, refresh_time [120,300], cd_pay_cost [101,500]},
    activity_end_time 60, special_conditions, mobilization_milestone.
  * mobilization_grade (5 rows; ConfigMeta defaults promote_rank 3,
    downgrade_rank 3, public_task_position 14, promote_alliance_score 7000,
    show_reward [500220,1,500240,1,100004,1]).
  * mobilization_score_lv (27 alliance_score thresholds).
  * mobilization_task_config (9 rows, ConfigMeta defaults task_category 3,
    weak_range {19}).
  * mobilization_task_detail (2310 rows): task_group, task_type 122/133/135/
    139/150/151/156/157/158/166/167/275/282, task_quality 3..5, score, num,
    limit_time, public_weight, public_condition (min league grade),
    personal_condition / get_condition (min furnace), optional (premium
    voucher 510028 pick), show_multiple (0 public / 120 normal / 200 high),
    notes_group, condition, jump, task_desc, task_image.
  * mobilization_task_notes (7 gear/charm material point rows).
  * mobilization_milestone (456 rows: group 1..4 x grade 1..5 x levels),
    mobilization_personal_rank (30 rows), mobilization_alliance_rank (28),
    mobilization_gift_config (18 real-money gift rows), mobilization_shop_config.
  * firecrystal_points_config (100081=10, 100082=150, 100083=5).
  * drop_conf[801211] daily-unlimited chest rates.
  * item_config: speedup items (use_type 3..7,43 -> minutes from
    resources_num; category 1 build=3, 2 research=5, 3 training=4,
    5 treatment=7), item_type 3 (hero shards) / 6 (expert sigils).
  * lords_equipment_config score / lords_gem_config score (Chief Gear /
    Chief Charm score lookups, used by task types 150/151).
  * troops_config.json: soldier power per sid (task type 158).
  * systemconfig.lords_equipment.equip_strength_item / gem_strength_item
    (task type 282 material point items).

Run:  python -X utf8 tools/gen_mobilization_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "mobilization_config.json"

PLAIN = (
    "game_config_default_activity_prefab",
    "game_config_default_systemconfig",
    "game_config_default_mobilization_grade",
    "game_config_default_mobilization_score_lv",
    "game_config_default_mobilization_task_config",
    "game_config_default_mobilization_task_detail",
    "game_config_default_mobilization_task_notes",
    "game_config_default_mobilization_milestone",
    "game_config_default_mobilization_personal_rank",
    "game_config_default_mobilization_alliance_rank",
    "game_config_default_mobilization_gift_config",
    "game_config_default_mobilization_shop_config",
    "game_config_default_firecrystal_points_config",
    "game_config_default_drop_conf",
    "game_config_default_item_config",
    "game_config_default_lords_equipment_config",
    "game_config_default_lords_gem_config",
)


def _ensure_lua(name: str) -> None:
    dst = TMP / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    TMP.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))


def parse_slot_buildmeta(fn: str, slot: str = "slot2") -> object:
    """Parse a config chunk and apply ConfigMeta.BuildMeta(slot, defaults) for
    the given slot (gen_pet_config only auto-applies slot2 defaults)."""
    import copy
    text = (TMP / (fn + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        name = m.group(1)
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[name] = G._parse_table_value(text[pos + 1:end], refs)
    bm = re.search(r"ConfigMeta\.BuildMeta\(%s,\s*" % re.escape(slot), text)
    if bm:
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        target = refs.get(slot)
        entries = []
        if isinstance(target, list):
            entries = [e for e in target if isinstance(e, dict)]
        elif isinstance(target, dict):
            entries = [e for e in target.values() if isinstance(e, dict)]
        for entry in entries:
            for dk, dv in defaults.items():
                if dk not in entry or entry[dk] is None:
                    entry[dk] = copy.deepcopy(dv)
    return refs.get(slot)


def parse_return_table(fn: str) -> dict:
    text = (TMP / (fn + ".lua")).read_text("utf-8", errors="replace")
    i = text.find("return {")
    if i < 0:
        i = text.find("{")
    pos = text.find("{", i)
    end = G._balanced(text, pos)
    tbl = G._parse_table_value(text[pos + 1:end], {})
    return tbl if isinstance(tbl, dict) else {}


def _pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def _compact_task(tid, r: dict) -> dict:
    cond = r.get("condition")
    if not isinstance(cond, list):
        cond = []
    return {
        "type": int(r.get("task_type") or 0),
        "quality": int(r.get("task_quality") or 0),
        "score": int(r.get("score") or 0),
        "num": int(r.get("num") or 0),
        "limit": int(r.get("limit_time") or 0),
        "pubw": int(r.get("public_weight") or 0),
        "pubc": int(r.get("public_condition") or 0),
        "pers": int(r.get("personal_condition") or 0),
        "get": int(r.get("get_condition") or 0),
        "optional": int(r.get("optional") or 0),
        "show": int(r.get("show_multiple") or 0),
        "notes": int(r.get("notes_group") or 0),
        "condition": [int(x) for x in cond if isinstance(x, (int, float))],
        "group": int(r.get("task_group") or 0),
        "desc": str(r.get("task_desc") or ""),
        "image": str(r.get("task_image") or ""),
        "jump": r.get("jump") if isinstance(r.get("jump"), list) else [],
    }


def main() -> None:
    for n in PLAIN:
        _ensure_lua(n)

    # ------------------------------------------------------------ activity
    prefab = G.parse_lua_data("game_config_default_activity_prefab",
                              apply_buildmeta=False)
    plist = prefab.get("slot2") or {}
    act = plist.get(2300001) or plist.get("2300001")
    if not isinstance(act, dict):
        raise SystemExit("activity_prefab[2300001] missing")
    activity = {
        "id": 2300001, "type": int(act.get("activity_type") or 2300),
        "name": act.get("activity_name") or "league_name_1",
        "slogan": act.get("slogan") or "",
        "duration": [int(x) for x in (act.get("duration") or [518400, 86400])],
        "calendar_rewards": [int(x) for x in (act.get("calendar_show_reward") or [])],
        "ending_reminder_item": int(act.get("ending_reminder_item") or 630300),
        "calendar_show_rule": int(act.get("calendar_show_rule") or 0),
        "show_cumulative_recharge": int(act.get("show_cumulative_recharge") or 0),
    }

    # ------------------------------------------------------------ systemconf
    syscfg = parse_return_table("game_config_default_systemconfig")
    conf = syscfg.get("mobilization_conf") or {}
    if not conf:
        raise SystemExit("systemconfig.mobilization_conf missing")
    lords_conf = syscfg.get("lords_equipment") or {}

    # ------------------------------------------------------------ grade
    grade_rows = parse_slot_buildmeta("game_config_default_mobilization_grade", "slot1")
    if not isinstance(grade_rows, list):
        raw = G.parse_lua_data("game_config_default_mobilization_grade", apply_buildmeta=False)
        grade_rows = raw.get("slot1")
    grades = []
    for i, r in enumerate(grade_rows or [], 1):
        grades.append({
            "grade": i,
            "name": str(r.get("grade_name") or ""),
            "icon": str(r.get("grade_icon") or ""),
            "chat_icon": str(r.get("chat_icon") or ""),
            "score_leve_max": int(r.get("score_leve_max") or 0),
            "public_task_position": int(r.get("public_task_position") or 14),
            "promote_rank": int(r.get("promote_rank") or 3),
            "downgrade_rank": int(r.get("downgrade_rank") or 3),
            "promote_alliance_score": int(r.get("promote_alliance_score") or 7000),
            "downgrade_alliance_score": int(r.get("downgrade_alliance_score") or 0),
            "show_reward": [int(x) for x in (r.get("show_reward") or [500220, 1, 500240, 1, 100004, 1])],
        })
    assert len(grades) == 5 and grades[0]["public_task_position"] == 14 \
        and grades[3]["public_task_position"] == 17 \
        and grades[4]["public_task_position"] == 20, grades

    # ------------------------------------------------------------ score lv
    score_lv = [int(r.get("alliance_score") or 0)
                for r in (G.parse_lua_data("game_config_default_mobilization_score_lv").get("slot0") or [])]
    assert len(score_lv) == 27 and score_lv[:5] == [0, 100, 2000, 3000, 4000]

    # ------------------------------------------------------------ task config
    tcfg = parse_slot_buildmeta("game_config_default_mobilization_task_config", "slot2")
    task_config = []
    for r in tcfg or []:
        wr = r.get("weak_range") or [19]
        wr = [int(x) for x in wr]
        task_config.append({
            "category": int(r.get("task_category") or 3),
            "weak_range": wr,
            "weak": {str(d): int(r.get("weak_%d" % d) or 0) for d in range(1, 7)},
        })
    assert len(task_config) == 9

    # ------------------------------------------------------------ task detail
    tdetail = G.parse_lua_data("game_config_default_mobilization_task_detail")["slot2"]
    tasks = {str(int(tid)): _compact_task(tid, r) for tid, r in tdetail.items()}
    assert len(tasks) == 2310
    notes = G.parse_lua_data("game_config_default_mobilization_task_notes")["slot1"]

    # ------------------------------------------------------------ milestones
    ms_raw = G.parse_lua_data("game_config_default_mobilization_milestone")["slot2"]
    milestones: dict = {}
    for r in ms_raw.values():
        g = str(int(r["group_id"]))
        gr = str(int(r["alliance_grade"]))
        milestones.setdefault(g, {}).setdefault(gr, []).append({
            "level": int(r["reward_level"]),
            "alliance_score": int(r["alliance_score"]),
            "personal_score": int(r["personal_score"]),
            "alliance_reward": [int(x) for x in (r.get("alliance_reward") or [])],
            "personal_reward": [int(x) for x in (r.get("personal_reward") or [])],
        })
    for g in milestones.values():
        for gr in g.values():
            gr.sort(key=lambda x: x["level"])
    assert sum(len(v) for g in milestones.values() for v in g.values()) == 456
    assert [len(milestones["1"][str(i)]) for i in range(1, 6)] == [18, 21, 23, 25, 27]

    # ------------------------------------------------------------ ranks
    pr_raw = G.parse_lua_data("game_config_default_mobilization_personal_rank")["slot2"]
    personal_rank: dict = {}
    for r in pr_raw.values():
        g = str(int(r["alliance_grade"]))
        personal_rank.setdefault(g, []).append({
            "rank": int(r["rank"]),
            "level_type": int(r.get("level_type") or 1),
            "alliance_score_level": int(r["alliance_score_level"]),
            "personal_score": int(r.get("personal_score") or 0),
            "reward": [int(x) for x in (r.get("reward") or [])],
        })
    for g in personal_rank.values():
        g.sort(key=lambda x: x["rank"])
    assert sum(len(v) for v in personal_rank.values()) == 30

    ar_raw = G.parse_lua_data("game_config_default_mobilization_alliance_rank")["slot2"]
    alliance_rank: dict = {}
    for r in ar_raw.values():
        g = str(int(r["alliance_grade"]))
        alliance_rank.setdefault(g, []).append({
            "max_rank": int(r["max_rank"]),
            "min_rank": int(r["min_rank"]),
            "alliance_score_level": int(r["alliance_score_level"]),
            "reward": [int(x) for x in (r.get("reward") or [])],
        })
    for g in alliance_rank.values():
        g.sort(key=lambda x: x["max_rank"])
    assert sum(len(v) for v in alliance_rank.values()) == 28

    # ------------------------------------------------------------ gifts
    gift_raw = G.parse_lua_data("game_config_default_mobilization_gift_config")["slot2"]
    gifts: dict = {}
    for r in gift_raw:
        g = str(int(r.get("group_id") or 0))
        gifts.setdefault(g, []).append({
            "gift_id": int(r["gift_id"]),
            "group_id": int(r["group_id"]),
            "week_day": [int(x) for x in (r.get("week_day") or [])],
            "gift_name": str(r.get("gift_name") or ""),
            "gift_reward": [int(x) for x in (r.get("gift_reward") or [])],
            "gift_show_reward": [int(x) for x in (r.get("gift_show_reward") or [])],
            "alliance_gift": int(r.get("alliance_gift") or 0),
            "purchase_num": int(r.get("purchase_num") or 1),
            "payment_id": int(r.get("payment_id") or 0),
        })
    assert sum(len(v) for v in gifts.values()) == 18

    shop_cfg = G.parse_lua_data("game_config_default_mobilization_shop_config").get("slot0") or []

    # ------------------------------------------------------------ fire crystal
    fc_raw = G.parse_lua_data("game_config_default_firecrystal_points_config", apply_buildmeta=False)
    fc = {}
    for r in (fc_raw.get("slot1") or []):
        fc[str(int(r["item_id"]))] = int(r.get("points") or 0)
    assert fc == {"100081": 10, "100082": 150, "100083": 5}, fc

    # ------------------------------------------------------------ drop 801211
    drop_raw = G.parse_lua_data("game_config_default_drop_conf")["slot2"]
    drow = drop_raw.get(801211) or drop_raw.get("801211") or {}
    drop_801211 = {"rates": [int(x) for x in (drow.get("rates") or [])],
                   "name": drow.get("name") or "league_ui_86"}
    assert drop_801211["rates"] == [110, 5000, 10000, 510024, 1, 10000], drop_801211

    # ------------------------------------------------------------ item meta
    items = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=False)["slot2"]
    speedups = {}
    item_types = {}
    for iid, r in items.items():
        if not isinstance(r, dict):
            continue
        ii = int(iid)
        ut = int(r.get("use_type") or 0)
        it = int(r.get("item_type") or 0)
        if it in (3, 6):
            item_types[str(ii)] = it
        if ut in (3, 4, 5, 6, 7, 43):
            mins = int(r.get("resources_num") or 0)
            if mins <= 0:
                rc = r.get("result_condition") or []
                if rc and isinstance(rc[0], (int, float)):
                    mins = int(rc[0]) // 60
            if mins > 0:
                speedups[str(ii)] = {"use_type": ut, "minutes": mins}
    assert len(speedups) >= 30 and "200203" in speedups and speedups["200203"]["minutes"] == 60
    assert item_types.get("570001") == 6 and "500009" in item_types

    # ------------------------------------------------------------ gear/gem score
    le_raw = G.parse_lua_data("game_config_default_lords_equipment_config")
    le = le_raw.get("slot2") or {}
    equip_score = {}
    for k, v in le.items():
        if isinstance(v, dict) and str(k).isdigit():
            equip_score[str(int(k))] = int(v.get("score") or 0)
    lg_raw = G.parse_lua_data("game_config_default_lords_gem_config")
    lg = lg_raw.get("slot2") or {}
    gem_score = {}
    for k, v in lg.items():
        if isinstance(v, dict) and str(k).isdigit():
            gem_score[str(int(k))] = int(v.get("score") or 0)
    assert len(equip_score) > 800 and len(gem_score) > 200
    assert equip_score.get("10540") == 461880, equip_score.get("10540")

    # ------------------------------------------------------------ troops power
    troop_cfg = json.loads((ROOT / "tools" / "troops_config.json").read_text("utf-8"))
    troop_power = {}
    for grp in (troop_cfg.get("types") or {}).values():
        for tier, row in (grp.get("tiers") or {}).items():
            sid = int(row.get("sid") or 0)
            if sid:
                troop_power[str(sid)] = int(row.get("power") or 0)
    assert troop_power.get("10100") == 3

    # ------------------------------------------------------------ pet awakening
    pet_cfg = json.loads((ROOT / "tools" / "pet_config.json").read_text("utf-8"))
    pet_quality = {str(int(k)): int(v.get("quality") or 0)
                   for k, v in (pet_cfg.get("pets") or {}).items() if isinstance(v, dict)}
    pet_awake = {}
    for q, rows in (pet_cfg.get("awakening") or {}).items():
        if isinstance(rows, dict):
            pet_awake[str(int(q))] = {str(int(lv)): int(r.get("awakening_point") or 0)
                                      for lv, r in rows.items() if isinstance(r, dict)}
    assert pet_awake.get("1", {}).get("1") == 500, pet_awake.get("1")

    out = {
        "meta": {
            "source": "client v1.35.46 Lua configs",
            "generated_by": "tools/gen_mobilization_config.py",
            "activity_id": 2300001,
            "activity_type": 2300,
            "estimated": {
                "schedule": "weekly Monday 00:00 UTC active for 6 days, Sunday 00:00-24:00 UTC settlement; prediction collapsed (stage_ts[1]=stage_ts[2]); official cadence is monthly",
                "solo_alliance": "natural single-player alliances join with the real alliance aid even when member count < 15; alliance.score = sum of real member scores (the player)",
                "npc_bracket": "19 deterministic NPC alliances fill the 20-alliance bracket for rank/promotion; boss score profile estimated",
                "task_roll": "public board = task_group 1 weighted by public_weight; personal base = task_group rows with optional=0 and public_weight=0; optional pick list = group rows optional=1 (filters: grade public_condition, furnace personal_condition/get_condition)",
                "score_reward_thresholds": "expert 7006 skill 70061 sp_buff2 thresholds 1500/3000/5000 and reward pairs 100081x20+600025x20 / 500240x10+500231x10 / 100081x30+600024x20 (chest lock skill lv 1/6/10)",
                "gift_group": "player.gift_group_id defaults to 1 (real-money payment_id packs have no game protocol)",
            },
        },
        "activity": activity,
        "conf": {
            "downgrade_mail": int(conf.get("downgrade_mail") or 20045),
            "upgrade_mail": int(conf.get("upgrade_mail") or 20044),
            "milestone_mail": int(conf.get("milestone_mail") or 10026),
            "alliance_rank_mail": int(conf.get("alliance_rank_mail") or 20175),
            "personal_rank_mail": int(conf.get("personal_rank_mail") or 20176),
            "score_downgrade_mail": int(conf.get("score_downgrade_mail") or 20046),
            "optional_return_mail": int(conf.get("optional_return_mail") or 10308),
            "open_weak_day": int(conf.get("open_weak_day") or 1),
            "activity_end_time": int(conf.get("activity_end_time") or 60),
            "player_level": int(conf.get("player_level") or 10),
            "alliance_count": int(conf.get("alliance_count") or 15),
            "refresh_time": int(conf.get("refresh_time") or 1800),
            "optional_itemid": int(conf.get("optional_itemid") or 510028),
            "unlimited_goal": int(conf.get("unlimited_goal") or 200),
            "unlimited_reward": [int(x) for x in (conf.get("unlimited_reward") or [801211])],
            "receive_count": int(conf.get("receive_count") or 9),
            "special_count": int(conf.get("special_count") or 10),
            "buy_cost": [int(x) for x in (conf.get("buy_cost") or [])],
            "personal_position": {
                "count": int((conf.get("personal_position") or {}).get("count") or 2),
                "refresh_time": [int(x) for x in ((conf.get("personal_position") or {}).get("refresh_time") or [120, 300])],
                "cd_pay_cost": [int(x) for x in ((conf.get("personal_position") or {}).get("cd_pay_cost") or [101, 500])],
            },
            "special_conditions": [int(x) for x in (conf.get("special_conditions") or [])],
            "mobilization_milestone": conf.get("mobilization_milestone") or [],
            "lords_equip_strength_item": [int(x) for x in (lords_conf.get("equip_strength_item") or [600021, 600022, 600023])],
            "lords_gem_strength_item": [int(x) for x in (lords_conf.get("gem_strength_item") or [600024, 600025, 600026])],
            "lords_equip_open_condition": [int(x) for x in (lords_conf.get("equip_open_condition") or [1, 22])],
            "lords_gem_open_condition": [int(x) for x in (lords_conf.get("gem_open_condition") or [1, 25])],
        },
        "grades": grades,
        "score_lv": score_lv,
        "task_config": task_config,
        "tasks": tasks,
        "task_notes": notes,
        "milestones": milestones,
        "personal_rank": personal_rank,
        "alliance_rank": alliance_rank,
        "gifts": gifts,
        "shop_config": shop_cfg,
        "firecrystal_points": fc,
        "drop_unlimited": {"801211": drop_801211},
        "speedups": speedups,
        "item_types": item_types,
        "equip_score": equip_score,
        "gem_score": gem_score,
        "troop_power": troop_power,
        "pet_quality": pet_quality,
        "pet_awake": pet_awake,
        "shop_id": 3401,
        "coin_item": 630300,
        "errors": {
            "not_open": 8401, "alliance_not_join": 8402, "quest_exist": 8403,
            "can_not_join": 8404, "stove_level_limit": 8405,
            "not_in_same_alliance": 8406, "pos_quest_not_exist": 8407,
            "quest_count_not_enough": 8408, "not_get_quest": 8409,
            "quest_not_finish": 8410, "pos_quest_is_received": 8411,
            "alliance_score_not_enough": 8412, "not_milestone_reward": 8413,
            "over_day_buy_limit": 8414, "req_global_timeout": 8415,
            "not_reach_condition": 8416, "history_grade": 8417,
            "pos_in_day_cd": 8418, "pos_not_in_cd": 8419,
            "pos_quest_not_optional": 8420, "pos_quest_not_in_group": 8421,
            "gift_not_exist": 8422, "gift_already_bought": 8423,
            "score_reward_already_get": 8424,
            "score_reward_score_not_enough": 8425,
            "join_grade_not_enough": 8426,
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes; tasks", len(tasks),
          "milestones", sum(len(v) for g in milestones.values() for v in g.values()),
          "equip_score", len(equip_score), "gem_score", len(gem_score),
          "speedups", len(speedups))


if __name__ == "__main__":
    main()
