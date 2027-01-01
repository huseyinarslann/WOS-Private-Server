"""Generate tools/find_goods_config.json from client v1.35.46 configs.

Find Goods / FindingGame (activity_type 2967, main activity 2967001,
slave activities 2968001 team mode + 2904008 level reward pass).

Client sources (decompiled config + Lua evidence):
  * activity_prefab[2967001]: type 2967, name find_ui_name_1, duration
    [259200, 600] (3 days + 600 s grace), open_condition [1,7]; 2968001
    (team) and 2904008 (level reward pass); 2904008/2968001 share window.
  * find_config[2967001]: energy 814 initial 20, currency 620287 (exchange
    1 energy / 5 coins, exchange_limit 200), cost/return per chapter,
    error_punish_condition [2,4], error_punish_times 3, item_transform_ratio
    80, once_item_numbers 3, ex_point 2800, infinite_rewards
    [101x2500, 510002x2, 510000x3], fast_mode_condition [5,12],
    slave_activitys [2968001, 2904008], task_mail_id 10335, open_gift
    12967001, experience 813, buy_times 25 + buy_times_cost.
  * find_chapter: 50 chapters (101..110, 201..210, ..., 501..510) with
    cost_energy, return_energy, quick_cost [814,x,620287,y], file_rewards,
    file_experience, one_redundant_item_number.
  * find_stage: 20 rows = 5 warzone_day bands (1, 83, 225, 323, 701) x 4
    stage_id (1..4); each row has chapter_map_id[10], chapter_group[10],
    two_level[6], two_points_group.
  * find_level: 498 levels keyed by level id (e.g. 10101): belong_chapter,
    front_level, level_name, level_challenge_time (seconds), min_challenge_time,
    free_prompt, auto_prompt_time, old_item_number, new_item_number flat
    [difficulty, count] pairs, show_rewards flat pairs.
  * find_map (52 rows: map id -> map_resource, map_small_image, map_name),
    find_map_item (2706 rows keyed by item id: item_resource_id, map_resource,
    item_difficulty_id default 1, item_name).
  * find_grade: 35 grades (stra_progress 0, 300, 700, ..., 76300; rewards).
  * find_two_config / find_two_reward: 2-player mode constants and 5 score
    reward rows (1000/2000/3500/5000/7000; BuildMeta scores_rewards
    [510001, 2]).
  * find_daliy_task[2967001].task_group [1319990..1319996] +
    basic_task_config category 46: 1319990 type 105 login x1 -> 814x50 +
    620287x50; 1319991 type 164 payment (=0, unpaid); 1319992..1319996 type
    238 finds 10/20/30/40/50.
  * find_preview (83/225/323 show_reward 7133/100081/510000/500240),
    find_rule (16 rows), find_imag_rule (6 rows), find_quick_chat,
    errcode 40721..40790, protocols 20931..20962 + notifies 20970..20993.

Target rule (estimated): each chapter keeps a pool of item_resource_id
values for its map; a level adds new items from new_item_number pairs
[difficulty, count] (candidates = find_map_item with map_resource and
item_difficulty_id) and targets = old_item_number sampled from the previous
pool + the new items.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402

OUT = ROOT / "tools" / "find_goods_config.json"
TMP = G.TMP_LUA
MAIN_ID = 2967001
TEAM_ID = 2968001
PASS_ID = 2904008

ERROR_CODES = {
    40721: "chapter_started", 40722: "not_active", 40723: "config_not_exist",
    40724: "chapter_not_start", 40725: "chapter_in_scene", 40726: "no_scene",
    40727: "scene_over", 40728: "in_punish_time", 40729: "not_in_target_group",
    40730: "no_item_area_config", 40731: "no_at_item_area", 40732: "all_chapter_pass",
    40733: "can_not_over_option", 40734: "already_has_tip_item", 40735: "no_tip_item",
    40736: "match_create_failed", 40737: "match_active_failed", 40738: "not_scene_time_begin",
    40739: "has_scene_time_begin", 40740: "had_in_room", 40741: "in_matching",
    40742: "no_challenge_num", 40743: "match_error", 40744: "create_room_error",
    40745: "room_not_exist", 40746: "room_is_full", 40747: "has_in_room",
    40748: "not_in_room", 40749: "not_room_member", 40750: "not_room_master",
    40751: "has_ready", 40752: "no_room_start_auth", 40753: "room_has_started",
    40754: "room_member_not_ready", 40755: "join_room_error", 40756: "dissolve_room_error",
    40757: "room_master_can_not_out", 40758: "out_room_error", 40759: "room_api_error",
    40760: "no_room_remove_auth", 40761: "room_not_full", 40762: "no_room_scene",
    40763: "room_item_marked", 40764: "room_scene_not_begin", 40765: "room_scene_stop",
    40766: "grade_reward_received", 40767: "grade_not_reach", 40768: "no_inf_extra_reward",
    40769: "no_task_component", 40770: "not_self_room_invite", 40771: "not_enough_energy",
    40772: "has_game_over", 40773: "no_daily_reward", 40774: "create_room_cooldown",
    40775: "not_all_item_found", 40776: "cheat", 40777: "quick_chat_frequent",
    40778: "no_join_global_rank", 40779: "no_free_prompt_cnt", 40780: "not_join_match_act",
    40781: "room_invite_cooldown", 40782: "round_already_settled", 40783: "room_type_no_func_method",
    40784: "member_not_same_kingdom", 40785: "fast_mode_locked", 40786: "quick_cost_not_enough",
    40787: "exchange_reach_limit", 40788: "exchange_over_limit", 40789: "unfinished_challenge",
    40790: "not_matching_to_solo",
}

PROTOCOLS = {
    "req_find_goods_start_chapter": 20931, "req_find_goods_scene_start": 20932,
    "req_find_goods_scene_mark": 20933, "req_find_goods_match": 20934,
    "req_find_goods_match_cancel": 20935, "req_find_goods_create_room": 20936,
    "req_find_goods_dissolve_room": 20937, "req_find_goods_room_ready": 20938,
    "req_find_goods_join_room": 20939, "req_find_goods_challenge_records": 20940,
    "req_find_goods_room_scene_start": 20941, "req_find_goods_room_scene_enter_confirm": 20942,
    "req_find_goods_room_scene_mark": 20943, "req_find_goods_daily_score_reward": 20944,
    "req_find_goods_progress_grade_reward": 20945, "req_find_goods_over_option": 20946,
    "req_find_goods_scene_tip": 20947, "req_find_goods_out_room": 20948,
    "req_find_goods_remove_room_member": 20949, "req_find_goods_scene_time_begin": 20950,
    "req_find_goods_task_reward": 20951, "req_find_goods_room_unready": 20953,
    "req_find_goods_room_enter": 20954, "req_find_goods_progress_infinite_receive": 20955,
    "req_find_goods_rank_info": 20956, "req_find_goods_settle": 20957,
    "req_find_goods_quick_chat": 20958, "req_update_find_goods_server_time": 20959,
    "req_find_goods_quick_pass": 20960, "req_find_goods_exchange": 20961,
    "req_find_goods_solo_enter": 20962,
    "notify_find_goods_act_info": 20970, "notify_find_goods_common": 20971,
    "notify_find_goods_room_member_join": 20972, "notify_find_goods_room_member_leave": 20973,
    "notify_find_goods_room_member_update": 20974, "notify_find_goods_match_result": 20975,
    "notify_find_goods_room_member_mark": 20976, "notify_find_goods_progress_num": 20977,
    "notify_find_goods_task_update": 20978, "notify_find_goods_match_timeout": 20979,
    "notify_find_goods_room_member_ready": 20980, "notify_find_goods_room_member_dissolve": 20981,
    "notify_find_goods_room_start": 20982, "notify_find_goods_room_scene_time_begin": 20983,
    "notify_find_goods_room_member_removed": 20984, "notify_find_goods_room_timeout": 20985,
    "notify_find_goods_room_daily_score": 20986, "notify_find_goods_energy": 20987,
    "notify_find_goods_room_settle": 20988, "notify_find_goods_quick_chat": 20989,
    "notify_find_goods_room_team": 20990, "notify_find_goods_auto_tip": 20992,
    "notify_find_goods_room_force_close": 20993,
}

TEXT_KEYS = [
    "find_ui_name_1", "find_ui_name_2", "find_ui_name_3", "find_ui_name_4", "find_ui_name_5",
    "find_details_title_2", "find_details_desc_1", "find_details_desc_2", "find_task_1",
    "find_image_rule_1", "find_image_rule_11", "task_desc_067", "task_desc_055",
]


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            try:
                out.append([int(flat[i]), int(flat[i + 1])])
            except (TypeError, ValueError):
                continue
    return out


def _slot_items(d: dict, key: str):
    v = d.get(key)
    if isinstance(v, list):
        return [(i, x) for i, x in enumerate(v)]
    if isinstance(v, dict):
        out = [(k, x) for k, x in v.items() if k != "_list"]
        for i, x in enumerate(v.get("_list") or []):
            out.append(("_list%d" % i, x))
        return out
    return []


def build() -> dict:
    lang = LangEn()
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]

    def pref(aid):
        r = prefab.get(aid) or {}
        nk, dk = r.get("activity_name"), r.get("calendar_desc")
        return {
            "id": aid, "activity_type": _int(r.get("activity_type")), "name_key": nk,
            "name_en": str(lang.get(nk) or "").strip(), "desc_key": dk,
            "desc_en": str(lang.get(dk) or "").strip(),
            "activity_icon": r.get("activity_icon"), "main_icon_id": _int(r.get("main_icon_id")),
            "priority": _int(r.get("priority")), "duration": [int(x) for x in (r.get("duration") or [])],
            "calendar_show_rule": _int(r.get("calendar_show_rule")),
            "calendar_color": r.get("calendar_color"),
            "calendar_show_reward": [int(x) for x in (r.get("calendar_show_reward") or [])],
            "func_des": _int(r.get("func_des")), "open_condiftion": list(r.get("open_condiftion") or []),
        }

    act = pref(MAIN_ID)
    team = pref(TEAM_ID)
    pass_act = pref(PASS_ID)
    assert act["activity_type"] == 2967 and act["duration"] == [259200, 600], act
    assert team["activity_type"] == 2968 and team["duration"] == [259200, 600], team
    assert pass_act["activity_type"] == 2904 and pass_act["duration"] == [259200, 0], pass_act

    # ---- find_config
    fc_all = G.parse_lua_data("game_config_default_find_config")["slot0"]
    cfg = fc_all.get(MAIN_ID) or fc_all.get(str(MAIN_ID))
    if not isinstance(cfg, dict):
        raise SystemExit("find_config 2967001 missing")
    cfg = {k: v for k, v in cfg.items() if k not in ("__clone",)}
    assert cfg["energy_init_num"] == [814, 20] and cfg["find_currency_id"] == 620287
    assert cfg["energy_exchange_currency"] == [814, 1, 620287, 5]
    assert cfg["exchange_limit"] == 200 and cfg["slave_activitys"] == [2968001, 2904008]
    assert cfg["ex_point"] == 2800 and cfg["error_punish_condition"] == [2, 4]
    assert cfg["error_punish_times"] == 3 and cfg["infinite_rewards"] == [101, 2500, 510002, 2, 510000, 3]

    # ---- chapters
    ch_rows = _slot_items(G.parse_lua_data("game_config_default_find_chapter"), "slot2")
    chapters = {}
    for _, r in ch_rows:
        if not isinstance(r, dict) or not r.get("chapter_id"):
            continue
        cid = _int(r["chapter_id"])
        chapters[str(cid)] = {
            "chapter_id": cid, "chapter_number": _int(r.get("chpater_number")),
            "cost_energy": _int(r.get("cost_energy")), "return_energy": _int(r.get("return_energy")),
            "quick_cost": _pairs(r.get("quick_cost")),
            "file_rewards": _pairs(r.get("file_rewards")),
            "file_experience": _int(r.get("file_experience")),
            "one_redundant_item_number": [int(x) for x in (r.get("one_redundant_item_number") or [])],
        }
    assert len(chapters) == 50 and sorted(int(k) for k in chapters)[:3] == [101, 102, 103]
    assert sorted(int(k) for k in chapters)[-1] == 510
    for cid in (101, 102, 103, 104, 105, 106, 107, 108, 109, 110):
        c = chapters[str(cid)]
        assert c["cost_energy"] > 0 and c["quick_cost"] and c["file_rewards"]
    assert chapters["101"]["return_energy"] == 10 and chapters["106"]["return_energy"] == 0

    # ---- stages
    st_text = (TMP / "game_config_default_find_stage.lua").read_text("utf-8", errors="replace")
    _bm = re.search(r"ConfigMeta\.BuildMeta\(slot2,\s*", st_text)
    _bpos = _bm.end()
    _bend = G._balanced(st_text, _bpos)
    _st_defaults = G._parse_table_value(st_text[_bpos + 1:_bend], {})
    st_rows = _slot_items(G.parse_lua_data("game_config_default_find_stage"), "slot2")
    stages = []
    for _, r in st_rows:
        if isinstance(r, list) and not r:
            r = json.loads(json.dumps(_st_defaults))
        if not isinstance(r, dict) or not r.get("stage_id"):
            continue
        stages.append({
            "stage_id": _int(r.get("stage_id")), "warzone_day": _int(r.get("warzone_day")),
            "chapter_map_id": [int(x) for x in (r.get("chapter_map_id") or [])],
            "chapter_group": [int(x) for x in (r.get("chapter_group") or [])],
            "two_level": [int(x) for x in (r.get("two_level") or [])],
            "two_points_group": _int(r.get("two_points_group")),
        })
    assert len(stages) == 20
    bands = sorted({s["warzone_day"] for s in stages})
    assert bands == [1, 83, 225, 323, 701], bands
    for s in stages:
        assert len(s["chapter_map_id"]) == 10 and len(s["chapter_group"]) == 10

    # ---- levels
    lv_raw = G.parse_lua_data("game_config_default_find_level")
    levels = {}
    for key, r in _slot_items(lv_raw, "slot2"):
        if not isinstance(r, dict) or not r.get("belong_chapter"):
            continue
        lid = _int(key) if not str(key).startswith("_list") else 0
        if not lid:
            continue
        tc, fl = _int(r.get("belong_chapter")), _int(r.get("front_level"))
        levels[str(lid)] = {
            "id": lid, "belong_chapter": tc, "front_level": fl,
            "level_name": r.get("level_name"), "level_challenge_time": _int(r.get("level_challenge_time")),
            "min_challenge_time": _int(r.get("min_challenge_time")),
            "free_prompt": _int(r.get("free_prompt")), "auto_prompt_time": _int(r.get("auto_prompt_time")),
            "old_item_number": _int(r.get("old_item_number")),
            "new_item_number": _pairs(r.get("new_item_number")),
            "two_redundant_item_number": [int(x) for x in (r.get("two_redundant_item_number") or [])],
            "show_rewards": _pairs(r.get("show_rewards")),
        }
    assert len(levels) == 485, len(levels)
    _two_ids = sorted({int(x) for s in stages for x in s["two_level"]})
    two_levels = {}
    _s2_lv = lv_raw.get("slot2") or {}
    for _tid in _two_ids:
        _r = _s2_lv.get(_tid) if isinstance(_s2_lv, dict) else None
        if isinstance(_r, dict):
            two_levels[str(_tid)] = {
                "id": _tid, "level_name": _r.get("level_name"),
                "level_challenge_time": _int(_r.get("level_challenge_time")),
                "free_prompt": _int(_r.get("free_prompt")),
                "new_item_number": _pairs(_r.get("new_item_number")),
                "two_redundant_item_number": [int(x) for x in (_r.get("two_redundant_item_number") or [])],
                "show_rewards": _pairs(_r.get("show_rewards")),
            }
    assert len(two_levels) >= 12, len(two_levels)
    by_ch = {}
    for lv in levels.values():
        by_ch.setdefault(lv["belong_chapter"], []).append(lv)
    for tc in chapters:
        rows = sorted(by_ch.get(int(tc), []), key=lambda x: x["front_level"])
        if not rows:
            raise SystemExit("chapter %s has no levels" % tc)
        if [x["front_level"] for x in rows] != list(range(1, len(rows) + 1)):
            raise SystemExit("chapter %s level fronts not consecutive: %r" % (tc, [x["front_level"] for x in rows]))
    assert len(by_ch[101]) == 5 and by_ch[101][0]["show_rewards"][0] == [813, 50]

    # ---- maps and map items
    map_raw = G.parse_lua_data("game_config_default_find_map")["slot1"]
    maps = {}
    for mid, r in map_raw.items():
        if str(mid) == "_list" or not isinstance(r, dict):
            continue
        m = _int(mid)
        nk = r.get("map_name")
        maps[str(m)] = {"map_id": m, "map_resource": _int(r.get("map_resource")),
                        "map_small_image": r.get("map_small_image"), "map_name_key": nk,
                        "map_name_en": str(lang.get(nk) or "") if nk else ""}
    assert len(maps) == 52, len(maps)
    mi_raw = G.parse_lua_data("game_config_default_find_map_item")["slot1"]
    _mi_text = (TMP / "game_config_default_find_map_item.lua").read_text("utf-8", errors="replace")
    _mi_bm = re.search(r"ConfigMeta\.BuildMeta\(slot1,\s*", _mi_text)
    _mi_bpos = _mi_bm.end()
    _mi_bend = G._balanced(_mi_text, _mi_bpos)
    _mi_defaults = G._parse_table_value(_mi_text[_mi_bpos + 1:_mi_bend], {})
    items_by_map: dict[str, dict[str, list[int]]] = {}
    n_items = 0
    for k, r in mi_raw.items():
        if str(k) == "_list" or not isinstance(r, dict):
            continue
        for _dk, _dv in _mi_defaults.items():
            if _dk not in r or r[_dk] is None:
                r[_dk] = _dv
        if _int(k) == 9999:
            continue
        if not r.get("item_resource_id"):
            continue
        n_items += 1
        mr = _int(r.get("map_resource"))
        df = max(1, _int(r.get("item_difficulty_id"), 1))
        items_by_map.setdefault(str(mr), {}).setdefault(str(df), []).append(_int(r.get("item_resource_id")))
    assert n_items == 2706, n_items
    for mr in items_by_map:
        for df in items_by_map[mr]:
            items_by_map[mr][df] = sorted(set(items_by_map[mr][df]))
    # every level's new_item_number must be satisfiable from its map's difficulty groups
    for tc, rows in by_ch.items():
        ch = chapters[str(tc)]
        # map id from stage row where chapter in chapter_group
        map_id = None
        for s in stages:
            if tc in s["chapter_group"]:
                map_id = s["chapter_map_id"][s["chapter_group"].index(tc)]
                break
        assert map_id is not None and str(map_id) in maps, (tc, map_id)
        mr = str(maps[str(map_id)]["map_resource"])
        for lv in rows:
            for diff, cnt in lv["new_item_number"]:
                cand = items_by_map.get(mr, {}).get(str(diff), [])
                if cnt > len(cand):
                    raise SystemExit("level %s needs %d items diff %d on map_resource %s but only %d" % (
                        lv["id"], cnt, diff, mr, len(cand)))

    # ---- grades
    g_rows = _slot_items(G.parse_lua_data("game_config_default_find_grade"), "slot2")
    grades = []
    for _, r in g_rows:
        if not isinstance(r, dict) or not r.get("grade"):
            continue
        grades.append({
            "grade": _int(r.get("grade")), "stra_progress": _int(r.get("stra_progress")),
            "rewards": _pairs(r.get("rewards")),
            "preview_effect": r.get("preview_effect") or "",
            "show_rewards_type": _int(r.get("show_rewards_type")),
            "reward_position": list(r.get("reward_position") or []),
        })
    grades.sort(key=lambda x: x["grade"])
    assert len(grades) == 35 and [g["grade"] for g in grades] == list(range(1, 36))
    assert grades[0]["stra_progress"] == 0 and grades[1]["stra_progress"] == 300
    assert grades[-1]["stra_progress"] == 76300 and grades[-1]["rewards"] == [[302660, 1]]

    # ---- two-player config / rewards
    two_all = G.parse_lua_data("game_config_default_find_two_config")["slot0"]
    two_cfg = two_all.get(TEAM_ID) or two_all.get(str(TEAM_ID)) or {}
    two_cfg = {k: v for k, v in two_cfg.items() if k != "__clone"}
    assert two_cfg["two_challenge_num"] == 20 and two_cfg["two_room_time"] == 10
    assert two_cfg["two_item_score"] == 100 and two_cfg["two_initial_correct_score"] == 2000
    two_rw = []
    for _, r in _slot_items(G.parse_lua_data("game_config_default_find_two_reward"), "slot2"):
        if isinstance(r, dict) and r.get("integral"):
            two_rw.append({"integral": _int(r.get("integral")), "rewards": _pairs(r.get("scores_rewards"))})
    assert [x["integral"] for x in two_rw] == [1000, 2000, 3500, 5000, 7000]
    assert two_rw[0]["rewards"] == [[500240, 1]] and two_rw[4]["rewards"] == [[500220, 1]]

    # ---- daily tasks
    daily = G.parse_lua_data("game_config_default_find_daliy_task")["slot0"]
    tg = ((daily.get(MAIN_ID) or daily.get(str(MAIN_ID)) or {}).get("task_group")) or []
    tg = [int(x) for x in tg]
    assert tg == list(range(1319990, 1319997)), tg
    bt = G.parse_lua_data("game_config_default_basic_task_config")["slot2"]
    bt_map = {}
    for k, r in _slot_items({"slot2": bt}, "slot2"):
        if isinstance(r, dict):
            tid = _int(r.get("id"), _int(k) if not str(k).startswith("_list") else 0)
            if tid:
                bt_map[tid] = r
            elif not str(k).startswith("_list"):
                bt_map[_int(k)] = r
    tasks = []
    for tid in tg:
        r = bt_map.get(tid)
        if not r:
            raise SystemExit("basic_task_config %d missing" % tid)
        assert _int(r.get("category")) == 46, (tid, r.get("category"))
        tasks.append({"id": tid, "task_type": _int(r.get("task_type")), "num": _int(r.get("num"), 1),
                      "des_key": r.get("des"), "des_en": str(lang.get(r.get("des")) or "").strip(),
                      "reward": _pairs(r.get("reward")), "rule": _int(r.get("rule"), 1)})
    assert [t["task_type"] for t in tasks] == [105, 164, 238, 238, 238, 238, 238]
    assert [t["num"] for t in tasks[2:]] == [10, 20, 30, 40, 50]
    assert tasks[0]["reward"] == [[814, 50], [620287, 50]]

    # ---- preview / rule / imag_rule / quick_chat
    prev_raw = G.parse_lua_data("game_config_default_find_preview")["slot1"]
    _pv_text = (TMP / "game_config_default_find_preview.lua").read_text("utf-8", errors="replace")
    _pv_bm = re.search(r"ConfigMeta\.BuildMeta\(slot1,\s*", _pv_text)
    _pv_bpos = _pv_bm.end()
    _pv_bend = G._balanced(_pv_text, _pv_bpos)
    _pv_defaults = G._parse_table_value(_pv_text[_pv_bpos + 1:_pv_bend], {})
    preview = {}
    for k, r in prev_raw.items():
        if str(k) in ("_list", "dup1"):
            continue
        try:
            day = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(r, list) and not r:
            r = json.loads(json.dumps(_pv_defaults))
        if not isinstance(r, dict) or not r.get("show_reward"):
            r = dict(r or {}, **json.loads(json.dumps(_pv_defaults)))
        preview[str(day)] = {"day": day, "show_reward": [int(x) for x in (r.get("show_reward") or [])]}
    assert sorted(int(k) for k in preview) == [83, 225, 323]
    rules = []
    for _, r in _slot_items(G.parse_lua_data("game_config_default_find_rule"), "slot1"):
        if isinstance(r, dict):
            rules.append({"title_key": r.get("title") or "", "desc_key": r.get("desc") or "",
                          "title_en": str(lang.get(r.get("title")) or "").strip() if r.get("title") else "",
                          "desc_en": str(lang.get(r.get("desc")) or "").strip() if r.get("desc") else ""})
    assert len(rules) == 17, len(rules)
    imag = []
    for _, r in _slot_items(G.parse_lua_data("game_config_default_find_imag_rule"), "slot1"):
        if isinstance(r, dict) and r.get("image_text"):
            imag.append({"page": _int(r.get("page"), 1), "image": r["image_text"][0],
                         "text_key": r["image_text"][1] if len(r["image_text"]) > 1 else ""})
    assert len(imag) == 6
    qc_raw = G.parse_lua_data("game_config_default_find_quick_chat")["slot0"] if "slot0" in G.parse_lua_data("game_config_default_find_quick_chat") else {}
    quick_chat = []
    for k, r in (qc_raw.items() if isinstance(qc_raw, dict) else []):
        if str(k) != "_list" and isinstance(r, dict):
            quick_chat.append({"chat_id": _int(k), "text_key": r.get("text") or r.get("desc") or ""})
    if not quick_chat:
        for i, (_, r) in enumerate(_slot_items(G.parse_lua_data("game_config_default_find_quick_chat"), "slot0")):
            if isinstance(r, dict):
                quick_chat.append({"chat_id": _int(r.get("id"), i + 1), "text_key": r.get("text") or r.get("desc") or ""})

    # ---- items
    items_raw = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_ids = set()
    for lv in levels.values():
        item_ids.update(p[0] for p in lv["show_rewards"])
    for ch in chapters.values():
        item_ids.update(p[0] for p in ch["file_rewards"])
        item_ids.update(p[0] for p in ch["quick_cost"])
    for g in grades:
        item_ids.update(p[0] for p in g["rewards"])
    for t in tasks:
        item_ids.update(p[0] for p in t["reward"])
    item_ids.update(p[0] for p in _pairs(cfg.get("infinite_rewards")))
    for d in preview.values():
        item_ids.update(d["show_reward"])
    item_ids.update({814, 620287, 813, 101})
    items = {}
    for iid in sorted(item_ids):
        ir = items_raw.get(iid) or items_raw.get(str(iid)) or {}
        nk = ir.get("name") or ("item_name_%d" % iid)
        nm = str(lang.get(nk) or "").strip()
        if nk and "||" in str(nk):
            base, num = str(nk).split("||", 1)
            nm = (str(lang.get(base) or "")).replace("%<1>", num).replace("%{num1}", num).replace("%{num}", num) or nm
        if not nm or "%<" in nm:
            nm = str(lang.get("item_name_%d" % iid) or lang.get("resource_name_%d" % iid) or lang.get("item_name_100001") or "").strip()
        items[str(iid)] = {"id": iid, "name_key": nk, "name_en": nm, "icon": ir.get("icon")}

    texts = {}
    for k in TEXT_KEYS:
        v = lang.get(k)
        if v:
            texts[k] = str(v).replace("\r", "").strip()

    return {
        "meta": {
            "source": "client v1.35.46 configs (activity_prefab 2967001/2968001/2904008, find_config, find_chapter, find_stage, find_level, find_map, find_map_item, find_grade, find_two_config, find_two_reward, find_preview, find_rule, find_imag_rule, find_quick_chat, find_daliy_task, basic_task_config, item_config) + FindingGameCtrl/Helper/Read/Data/TimeData/RankData + FindingGameDefine Lua + English language table",
            "generator": "tools/gen_find_goods_config.py",
            "feature": "Find Goods / FindingGame (activity_type 2967, main 2967001, team 2968001, level pass 2904008)",
            "schedule_estimated": {
                "cycle_days": 28, "offset_days": 24, "active_days": 3, "grace_seconds": 600,
                "rule": "28-day cycle anchored to the natural account opening UTC midnight; offset 24 -> cycle days 25..27 (259200 s = prefab duration) + 600 s grace; chosen to avoid day 1..8 and 16 init-push fixtures of existing tests.",
            },
            "stage_rule": "server_day bands 1/83/225/323/701 select the stage band; active stage_id = 1 of the band (chapter_group 101..110, 201..210, 301..310, 401..410, 501..510). Other stage_ids of the band (2..4) are kept in config for later expansion (estimated).",
            "target_rule": "per chapter a pool of item_resource_id values on the chapter map; each level adds new items from new_item_number [difficulty, count] pairs (candidates = find_map_item map_resource + item_difficulty_id) and targets = old_item_number sampled from the previous pool + the new items (estimated; client config carries counts, not ids).",
            "mark_rule": "scene_mark token = base64(hmac_sha1(xxx_key, '<item_id>&<time>')) as sent by FindingGameCtrl.ReqFindGoodsSceneMark (client formula). Wrong target -> 40729; every error_punish_condition[0]=2 wrong marks -> error_punish_ts = server_time + error_punish_condition[1]=4 s (estimated).",
        },
        "errors": {str(k): "err_find_goods_" + v for k, v in sorted(ERROR_CODES.items())},
        "protocols": PROTOCOLS,
        "schedule": {"cycle_days": 28, "offset_days": 24, "active_days": 3, "grace_seconds": 600},
        "activity": act, "team_activity": team, "pass_activity": pass_act,
        "config": cfg,
        "chapters": chapters, "stages": stages, "grades": grades, "maps": maps,
        "levels": levels, "two_levels": two_levels, "map_items": items_by_map,
        "two_config": two_cfg, "two_rewards": two_rw,
        "daily_tasks": tasks, "preview": preview, "rules": rules, "imag_rules": imag,
        "quick_chat": quick_chat, "items": items, "texts": texts,
    }


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    print("wrote", OUT, len(out.encode("utf-8")), "bytes; chapters", len(cfg["chapters"]), "stages", len(cfg["stages"]),
          "levels", len(cfg["levels"]), "grades", len(cfg["grades"]), "maps", len(cfg["maps"]),
          "map_items", sum(len(v) for d in cfg["map_items"].values() for v in d.values()),
          "tasks", len(cfg["daily_tasks"]), "items", len(cfg["items"]), "texts", len(cfg["texts"]))


if __name__ == "__main__":
    main()
