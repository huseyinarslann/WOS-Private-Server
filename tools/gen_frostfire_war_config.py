"""Generate tools/frostfire_war_config.json from client v1.35.46 configs.

Frostfire Mine / Frostfire War (client module family ``MineWar*``, activity
2417001, activity type 2417).  Tables extracted from the shipped Lua configs:
  * activity_prefab[2417001] (duration [86400, 0], calendar/icon metadata),
  * frostfire_war_config[1]: activity_id 2417001, stove_lv 16, 30-minute battle
    (battle_prepare_time 180 + battle_keep_time 1620), match_offset_time 600,
    match_wait_time 0, box_unlock_time 1380, super_res_omen 10, vein refresh
    marks [590,650,710,1190,1250,1310], drop_duration 240, relocation rules,
    move_cost_item [1..5], march_counter_limit [10,1,11,1],
    activity_interval_time 7, drop_duration, hero/soldier injured times.
  * frostfire_war_time: seven daily UTC slots [2,5,11,14,16,18,21].
  * resource 1300001..1300003 (veins, guards 7210013..15, speed 8/16/32,
    threshold 3000/5000/9000, count 8640/17280/34560, dead_drop 4000/5000/6000)
    and 1300004 (Vein Outburst, speed 200, count 4000).
  * monster 7210001..7210012 (Mine Patrols, lv 1/2, drop XP 75/150, recommend
    power 315k..106.92M) and 7210013..15 (Mine Guards).
  * skill 1..10 (two branches for slots 1..5), skill_slot thresholds
    [200,500,900,1500,2300].
  * gather_task 6 progress rows, gather_rank 40 rows (4 warzone_day bands x
    10 rank rows), occupation_rank 10 rows, fixed_obj center (115,115) 9x9
    type 303 with occupy_rewards 100000..20000, obj sizes 301..305.
  * notice 12 rows, result_detail 8 rows, rule 10 rows, teach 8 rows.
  * systemconfig_client.mine_war camera block, systemconfig.world_march gates,
    world_common_def mapobj/march type ids.
  * errcode err_frostfire_war_* values used by the handlers.

Run:  python -X utf8 tools/gen_frostfire_war_config.py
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
import speedup_items as SI  # noqa: E402

TMP = Path(r"C:\Users\swart\AppData\Local\Temp\opencode\ff_tmp")
OUT = Path(__file__).resolve().parent / "frostfire_war_config.json"

NEEDED = (
    "game_config_default_frostfire_war_config",
    "game_config_default_frostfire_war_time",
    "game_config_default_frostfire_war_resource",
    "game_config_default_frostfire_war_monster",
    "game_config_default_frostfire_war_skill",
    "game_config_default_frostfire_war_skill_slot",
    "game_config_default_frostfire_war_gather_task",
    "game_config_default_frostfire_war_gather_rank",
    "game_config_default_frostfire_war_occupation_rank",
    "game_config_default_frostfire_war_fixed_obj",
    "game_config_default_frostfire_war_obj",
    "game_config_default_frostfire_war_notice",
    "game_config_default_frostfire_war_result_detail",
    "game_config_default_frostfire_war_rule",
    "game_config_default_frostfire_war_teach",
    "game_config_default_activity_prefab",
    "game_config_default_systemconfig",
    "game_config_default_systemconfig_client",
    "game_config_default_world_common_def",
    "game_config_default_errcode",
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


def _parse(name: str) -> dict:
    """Parse top-level slotN = {...} and apply ConfigMeta.BuildMeta defaults."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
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


def _parse_direct_return(name: str):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    m = re.search(r"(?m)^return\s*\{", text)
    if not m:
        raise ValueError("no return table in " + name)
    pos = text.find("{", m.start())
    end = G._balanced(text, pos)
    raw = G._parse_table_value(text[pos + 1:end], refs)

    def _resolve(v):
        if isinstance(v, str) and v in refs:
            return refs[v]
        if isinstance(v, list):
            return [_resolve(x) for x in v]
        if isinstance(v, dict):
            return {k: _resolve(x) for k, x in v.items()}
        return v
    return _resolve(raw)


def _block_at(text: str, needle: str) -> dict:
    i = text.find(needle)
    if i < 0:
        raise KeyError(needle)
    pos = text.find("{", i + len(needle) - 1)
    if pos < 0:
        raise KeyError(needle)
    end = G._balanced(text, pos)
    val = G._parse_table_value(text[pos + 1:end], {})
    return val if isinstance(val, dict) else {}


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


def _clean_nested(v):
    """Turn parsed Lua dicts with numeric/list noise into plain JSON values."""
    if isinstance(v, list):
        return [_clean_nested(x) for x in v if x is not None]
    if isinstance(v, dict):
        if v.get("_list") is not None:
            return [_clean_nested(x) for x in v["_list"] if x is not None]
        out = {}
        for k, val in v.items():
            if str(k).startswith("_"):
                continue
            out[str(k)] = _clean_nested(val)
        return out
    return v


def _rows(tbl) -> list[dict]:
    """Normalize G parser output (list / _list dict) to a plain list."""
    if isinstance(tbl, list):
        return [r for r in tbl if isinstance(r, dict)]
    if isinstance(tbl, dict):
        out = []
        for i, r in enumerate(tbl.get("_list") or [], 1):
            if isinstance(r, dict):
                r = dict(r)
                r.setdefault("_idx", i)
                out.append(r)
        for k, r in tbl.items():
            if k == "_list" or not isinstance(r, dict):
                continue
            kk = _int(k, 0)
            if kk <= 0:
                continue
            r = dict(r)
            r.setdefault("_idx", kk)
            out.append(r)
        out.sort(key=lambda r: _int(r.get("_idx"), 0))
        return out
    return []


def _find_row(prefab: dict, aid: int) -> dict | None:
    for slot in ("slot1", "slot2", "slot0"):
        tbl = prefab.get(slot)
        if isinstance(tbl, dict):
            for key in (str(aid), int(aid)):
                if key in tbl and isinstance(tbl[key], dict):
                    return tbl[key]
        if isinstance(tbl, list):
            for r in tbl:
                if isinstance(r, dict) and _int(r.get("id")) == aid:
                    return r
    return None


def main() -> None:
    for n in NEEDED:
        _ensure_lua(n)

    cfg_raw = _rows(_parse("game_config_default_frostfire_war_config").get("slot0"))
    assert len(cfg_raw) == 1
    cfg = {k: _clean_nested(v) for k, v in cfg_raw[0].items() if not str(k).startswith("_")}
    assert _int(cfg.get("activity_id")) == 2417001
    assert _int(cfg.get("stove_lv")) == 16
    assert _int(cfg.get("battle_prepare_time")) == 180
    assert _int(cfg.get("battle_keep_time")) == 1620
    assert _int(cfg.get("match_offset_time")) == 600
    assert _int(cfg.get("box_unlock_time")) == 1380
    assert [int(x) for x in cfg.get("move_cost_item") or []] == [1, 2, 3, 4, 5]

    times_raw = _rows(_parse("game_config_default_frostfire_war_time").get("slot0"))
    times = [{"index": i + 1, "start_hour": _int(r.get("start_time"))}
             for i, r in enumerate(times_raw)]
    assert [x["start_hour"] for x in times] == [2, 5, 11, 14, 16, 18, 21]
    for t in times:
        h = t["start_hour"]
        t["apply_offset"] = h * 3600 - _int(cfg.get("match_offset_time"))
        t["match_offset"] = h * 3600
        t["end_offset"] = h * 3600 + _int(cfg.get("battle_prepare_time")) + _int(cfg.get("battle_keep_time"))

    res_raw = _clean_nested(_parse("game_config_default_frostfire_war_resource").get("slot1") or {})
    resources = {}
    for k in sorted(res_raw, key=lambda x: _int(x)):
        if not str(k).isdigit():
            continue
        r = res_raw[k]
        rid = _int(k)
        resources[str(rid)] = {
            "id": rid, "monster_id": _int(r.get("monster_id")),
            "name": str(r.get("name") or ""), "prefabName": str(r.get("prefabName") or ""),
            "icon": str(r.get("icon") or ""), "speed": _int(r.get("speed")),
            "threshold_value": _int(r.get("threshold_value")),
            "res_count": _int(r.get("res_count")), "dead_drop": _int(r.get("dead_drop")),
            "level": _int(r.get("level")), "march_ui": str(r.get("march_ui") or ""),
        }
    assert sorted(resources, key=int) == ["1300001", "1300002", "1300003", "1300004"]
    assert [resources[str(i)]["speed"] for i in range(1300001, 1300005)] == [8, 16, 32, 200]
    assert [resources[str(i)]["res_count"] for i in range(1300001, 1300005)] == [8640, 17280, 34560, 4000]
    assert [resources[str(i)]["threshold_value"] for i in range(1300001, 1300004)] == [3000, 5000, 9000]
    assert [resources[str(i)]["dead_drop"] for i in range(1300001, 1300004)] == [4000, 5000, 6000]
    assert [resources[str(i)]["monster_id"] for i in range(1300001, 1300005)] == [7210013, 7210014, 7210015, 0]

    mon_raw = _clean_nested(_parse("game_config_default_frostfire_war_monster").get("slot2") or {})
    monsters = {}
    for k in sorted(mon_raw, key=lambda x: _int(x)):
        if not str(k).isdigit():
            continue
        r = mon_raw[k]
        mid = _int(k)
        monsters[str(mid)] = {
            "id": mid, "name": str(r.get("name") or ""),
            "level": _int(r.get("level")), "recommendPower": _int(r.get("recommendPower")),
            "soldier": _int(r.get("soldier")), "dropid": _int(r.get("dropid")),
            "des": str(r.get("des") or ""), "head": str(r.get("head") or ""),
            "desImg": str(r.get("desImg") or ""), "npc_model": [_int(x) for x in (r.get("npc_model") or [])],
            "npc_pos": [float(x) for x in (r.get("npc_pos") or [])],
            "npc_scale": [float(x) for x in (r.get("npc_scale") or [])],
            "sound_ui": str(r.get("sound_ui") or ""), "sound_die": str(r.get("sound_die") or ""),
            "sound_attack": str(r.get("sound_attack") or ""),
        }
    assert len(monsters) == 15
    assert monsters["7210001"]["recommendPower"] == 315000 and monsters["7210002"]["recommendPower"] == 1950000
    assert monsters["7210012"]["recommendPower"] == 106920000
    assert monsters["7210013"]["recommendPower"] == 315000 and monsters["7210014"]["recommendPower"] == 1950000
    assert monsters["7210015"]["recommendPower"] == 18810000
    assert monsters["7210001"]["dropid"] == 75 and monsters["7210002"]["dropid"] == 150
    assert monsters["7210013"]["dropid"] == 0

    skills_raw = _rows(_parse("game_config_default_frostfire_war_skill").get("slot1"))
    skills = []
    for i, r in enumerate(skills_raw, 1):
        skills.append({"id": i, "slot": _int(r.get("slot")),
                       "effects": [_int(x) for x in (r.get("effects") or [])],
                       "skill_des": str(r.get("skill_des") or ""),
                       "skill_icon": str(r.get("skill_icon") or ""),
                       "skill_name": str(r.get("skill_name") or "")})
    assert len(skills) == 10 and [s["slot"] for s in skills] == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert skills[0]["effects"] == [1080, 60] and skills[1]["effects"] == [1500]
    assert skills[2]["effects"] == [12000] and skills[3]["effects"] == [25]
    assert skills[4]["effects"] == [5000, 60] and skills[5]["effects"] == [5000, 60]
    assert skills[6]["effects"] == [15] and skills[7]["effects"] == [30]
    assert skills[8]["effects"] == [60, 66, 300, 60] and skills[9]["effects"] == [60, 50, 300]

    slots_raw = _rows(_parse("game_config_default_frostfire_war_skill_slot").get("slot0"))
    skill_slots = [{"slot": i + 1, "point": _int(r.get("point"))} for i, r in enumerate(slots_raw)]
    assert [x["point"] for x in skill_slots] == [200, 500, 900, 1500, 2300]

    task_raw = _rows(_parse("game_config_default_frostfire_war_gather_task").get("slot2"))
    gather_tasks = []
    for i, r in enumerate(task_raw, 1):
        gather_tasks.append({"idx": i, "progress": _int(r.get("progress")),
                             "rewards": _pairs(r.get("rewards") or [])})
    assert [t["progress"] for t in gather_tasks] == [10000, 25000, 40000, 75000, 100000, 150000]
    assert gather_tasks[0]["rewards"][0] == [200303, 4]
    assert gather_tasks[3]["rewards"][0] == [600025, 10] and len(gather_tasks[3]["rewards"]) == 5
    assert len(gather_tasks[4]["rewards"]) == 5 and gather_tasks[5]["rewards"] == gather_tasks[4]["rewards"]

    rank_raw = _rows(_parse("game_config_default_frostfire_war_gather_rank").get("slot2"))
    gather_ranks = []
    for r in rank_raw:
        wd = [_int(x) for x in (r.get("warzone_day") or [])]
        rk = [_int(x) for x in (r.get("rank") or [])]
        gather_ranks.append({"warzone_day": [wd[0], wd[1] if len(wd) > 1 else wd[0]],
                             "rank": [rk[0], rk[1] if len(rk) > 1 else rk[0]],
                             "rewards": _pairs(r.get("rewards") or [])})
    assert len(gather_ranks) == 40
    assert [(g["warzone_day"], g["rank"]) for g in gather_ranks[:3]] == [
        ([1, 84], [1, 1]), ([1, 84], [2, 2]), ([1, 84], [3, 3])]
    assert gather_ranks[0]["rewards"] == [[303133, 1], [600024, 80], [600025, 50], [101, 4000], [100102, 150]]
    assert gather_ranks[-1]["warzone_day"] == [281, 9999999] and gather_ranks[-1]["rank"] == [201, 500]
    assert gather_ranks[-1]["rewards"] == [[600024, 12], [600025, 12], [700050, 1], [101, 600], [100102, 75]]

    occ_raw = _rows(_parse("game_config_default_frostfire_war_occupation_rank").get("slot0"))
    occupation_ranks = [{"rank": i + 1, "rewards": _int(r.get("rewards"))} for i, r in enumerate(occ_raw)]
    assert [o["rewards"] for o in occupation_ranks] == [100000, 80000, 60000, 55000, 50000, 40000, 35000, 30000, 25000, 20000]

    fixed_raw = _rows(_parse("game_config_default_frostfire_war_fixed_obj").get("slot0"))
    fixed_objects = []
    for i, r in enumerate(fixed_raw, 1):
        fixed_objects.append({
            "id": i, "x": _int(r.get("x")), "y": _int(r.get("y")), "type": _int(r.get("type")),
            "name": str(r.get("name") or ""), "small_icon": str(r.get("small_icon") or ""),
            "occupy_rewards": [_int(x) for x in (r.get("occupy_rewards") or [])],
        })
    assert len(fixed_objects) == 1 and fixed_objects[0]["x"] == 115 and fixed_objects[0]["y"] == 115
    assert fixed_objects[0]["type"] == 303 and len(fixed_objects[0]["occupy_rewards"]) == 10

    obj_raw = _parse("game_config_default_frostfire_war_obj").get("slot1") or {}
    objects = {}
    for k in ("301", "302", "303", "304", "305"):
        r = obj_raw.get(int(k)) if isinstance(obj_raw, dict) else None
        if not isinstance(r, dict) or not r:
            r = obj_raw.get(k) if isinstance(obj_raw, dict) else None
        if not isinstance(r, dict):
            r = {}
        dflt = {"width": 1, "height": 1, "aoi_width": 0, "aoi_height": 0, "territory_type": 0}
        objects[k] = {"width": _int(r.get("width", dflt["width"]), 1),
                      "height": _int(r.get("height", dflt["height"]), 1),
                      "aoi_width": _int(r.get("aoi_width", 0), 0),
                      "aoi_height": _int(r.get("aoi_height", 0), 0),
                      "territory_type": _int(r.get("territory_type", 0), 0)}
    assert objects["301"]["width"] == 2 and objects["301"]["aoi_width"] == 1
    assert objects["302"]["width"] == 4 and objects["303"]["width"] == 9
    assert objects["304"]["width"] == 1 and objects["305"]["width"] == 1
    objects["default"] = {"width": 2, "height": 2, "aoi_width": 0, "aoi_height": 0, "territory_type": 0}

    notices = [{"time": _int(r.get("time")), "tip": str(r.get("tip") or ""),
                "res_id": _int(r.get("res_id")), "type": _int(r.get("type"))}
               for r in _rows(_parse("game_config_default_frostfire_war_notice").get("slot1"))]
    assert len(notices) == 12 and notices[0]["time"] == 540 and notices[-1]["time"] == 1380
    result_details = [{"result_type": _int(r.get("result_type")), "detail_name": str(r.get("detail_name") or ""),
                       "sort_id": _int(r.get("sort_id"))}
                      for r in _rows(_parse("game_config_default_frostfire_war_result_detail").get("slot0"))]
    assert len(result_details) == 8 and result_details[-1]["result_type"] == 9
    rules = [{"title": str(r.get("title") or ""), "tab": _int(r.get("tab")),
              "desc": str(r.get("desc") or ""), "resource_id": _int(r.get("resource_id"))}
             for r in _rows(_parse("game_config_default_frostfire_war_rule").get("slot1"))]
    assert len(rules) == 10 and [r["tab"] for r in rules] == [1, 1, 1, 2, 2, 2, 2, 2, 3, 3]
    teach = [{"content": str(r.get("content") or ""), "bg": str(r.get("bg") or "")}
             for r in _rows(_parse("game_config_default_frostfire_war_teach").get("slot0"))]
    assert len(teach) == 8

    prefab = _parse("game_config_default_activity_prefab")
    act = _find_row(prefab, 2417001)
    assert isinstance(act, dict)
    activity = {
        "id": 2417001, "activity_type": _int(act.get("activity_type")),
        "duration": [_int(x) for x in (act.get("duration") or [])],
        "priority": _int(act.get("priority")),
        "activity_name": str(act.get("activity_name") or ""),
        "slogan": str(act.get("slogan") or ""),
        "activity_icon": str(act.get("activity_icon") or ""),
        "calendar_desc": str(act.get("calendar_desc") or ""),
        "calendar_show_reward": [_int(x) for x in (act.get("calendar_show_reward") or [])],
    }
    assert activity["activity_type"] == 2417 and activity["duration"] == [86400, 0]
    assert activity["activity_name"] == "frostfire_mines_ui_001"

    sys_text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="ignore")
    wm = _block_at(sys_text, "\tworld_march = {")
    world_march = {k: _clean_nested(v) for k, v in wm.items() if isinstance(v, (int, float, str, list))}
    assert _int(world_march.get("atk_time")) == 5 and _int(world_march.get("default_troop_limit")) == 500
    assert _int(world_march.get("base_speed")) == 11

    sysc_text = (TMP / "game_config_default_systemconfig_client.lua").read_text(
        "utf-8", errors="ignore")
    mine_war_client = _block_at(sysc_text, "\tmine_war = {")
    formation_unlock = []
    fm = sys_text.find("formation_unlockingc_conditions = {")
    if fm >= 0:
        pos = sys_text.find("{", fm)
        end = G._balanced(sys_text, pos)
        raw = G._parse_table_value(sys_text[pos + 1:end], {})
        vals = raw.get("_list") if isinstance(raw, dict) else raw
        for row in vals or []:
            if isinstance(row, list):
                formation_unlock.append([_int(x) for x in row])
    assert len(formation_unlock) == 12, formation_unlock

    wcd = _parse_direct_return("game_config_default_world_common_def")
    mtypes = _clean_nested(wcd.get("mapobj_type") or {})
    march_types = _clean_nested(wcd.get("march_type") or {})
    world_common = {
        "mapobj_type": {k: _int(mtypes.get(k)) for k in (
            "map_city", "map_frostfire_resource", "map_frostfire_burst_res",
            "map_frostfire_center", "map_frostfire_monster", "map_frostfire_sub_res")},
        "march_type": {k: _int(march_types.get(k)) for k in (
            "frostfire_war_pickup", "frostfire_war_atk_monster", "frostfire_war_collect",
            "frostfire_war_atk_center", "frostfire_war_burst_collect",
            "frostfire_war_res_recon", "frostfire_war_burst_res_recon",
            "frostfire_war_center_recon")},
        "march_state_enum": _clean_nested(wcd.get("march_state_enum") or {}),
        "search_obj_type": _clean_nested(wcd.get("search_obj_type") or {}),
        "march_counter_classify": _clean_nested(wcd.get("march_counter_classify") or {}),
        "world_map_type": _clean_nested(wcd.get("world_map_type") or {}),
    }
    assert world_common["mapobj_type"] == {
        "map_city": 1, "map_frostfire_resource": 301, "map_frostfire_burst_res": 302,
        "map_frostfire_center": 303, "map_frostfire_monster": 304, "map_frostfire_sub_res": 305}
    assert world_common["march_type"]["frostfire_war_pickup"] == 801
    assert world_common["march_type"]["frostfire_war_atk_monster"] == 802
    assert world_common["march_type"]["frostfire_war_collect"] == 803
    assert world_common["march_type"]["frostfire_war_atk_center"] == 804
    assert world_common["march_type"]["frostfire_war_burst_collect"] == 805
    assert world_common["march_counter_classify"]["frostfire_war_pick_up"] == 10
    assert world_common["march_counter_classify"]["frostfire_war_center"] == 11

    err_text = (TMP / "game_config_default_errcode.lua").read_text("utf-8", errors="ignore")
    errors = {}
    for m in re.finditer(r"(?m)^\s*(err_frostfire_war_\w+|err_world_frostfire_war_lock|err_delete_role_in_frostfire_war)\s*=\s*(\d+)", err_text):
        errors[m.group(1)] = _int(m.group(2))
    assert errors["err_frostfire_war_stove_lv_limit"] == 10727
    assert errors["err_frostfire_war_enter_match_fail"] == 10716
    assert errors["err_frostfire_war_warzone_entered"] == 10724
    assert errors["err_frostfire_war_collect_reward_had_gotten"] == 10746

    assert cfg["march_counter_limit"] == [10, 1, 11, 1]

    out = {
        "meta": {
            "source": "client v1.35.46 frostfire_war_* + mine_war* + activity_prefab[2417001] "
                      "+ systemconfig.world_march/systemconfig_client.mine_war + world_common_def + errcode",
            "activity_id": 2417001, "activity_type": 2417,
            "duration": activity["duration"],
            "schedule_estimated": True, "state_estimated": True,
            "notes": [
                "7 daily UTC slots from frostfire_war_time [2,5,11,14,16,18,21]; sign-up opens 600s "
                "before each slot (match_offset_time), battle window [start, start+1800), centre opens "
                "at start+1380 (box_unlock_time), first 180s is preparation (battle_prepare_time).",
                "activity_interval_time=7 is used as a 7-day cadence anchored at server open day "
                "(estimated; public guides describe a bi-weekly cadence).",
                "Map is 240x240 (MineWarMapDefine); fixed Smelter at (115,115) 9x9 type 303 and "
                "forbidden zone x,y in [109,129] from client MineWarScene.GetTerrainType. Vein/"
                "patrol positions are server-authoritative deterministic ring placements (estimated) "
                "using config counts, monsters and sizes.",
                "Single-player state contains only the local Chief; no fake opponent Chiefs are "
                "invented. Ranks list real participants (the local Chief).",
            ],
        },
        "activity": activity,
        "config": cfg,
        "system": {
            "world_march": world_march,
            "formation_unlock": formation_unlock,
            "mine_war_client": {k: _clean_nested(v) for k, v in mine_war_client.items()},
            "map_size": [240, 240],
            "forbidden_zone": [109, 109, 129, 129],
            "center_pos": [115, 115],
            "city_spawn": [200, 200],
            "max_skill_point": 2300,
            "skill_slot": 5,
        },
        "times": times,
        "resources": resources,
        "monsters": monsters,
        "skills": skills,
        "skill_slots": skill_slots,
        "gather_tasks": gather_tasks,
        "gather_ranks": gather_ranks,
        "occupation_ranks": occupation_ranks,
        "fixed_objects": fixed_objects,
        "objects": objects,
        "notices": notices,
        "result_details": result_details,
        "rules": rules,
        "teach": teach,
        "world_common": world_common,
        "errors": errors,
        "speedup_items": SI.extract(),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print("wrote", OUT.name, OUT.stat().st_size, "bytes; resources", len(resources),
          "monsters", len(monsters), "skills", len(skills), "tasks", len(gather_tasks),
          "gather_ranks", len(gather_ranks), "occupation_ranks", len(occupation_ranks),
          "fixed", len(fixed_objects), "times", len(times))


if __name__ == "__main__":
    main()
