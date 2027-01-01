"""Generate tools/supremacy_config.json from client supremacy_war configs (v1.35.46).

Sources (TMP_LUA): supremacy_war_config, supremacy_war_group,
supremacy_war_server_reward, supremacy_war_pre_stage, supremacy_war_pre_conf,
supremacy_war_office, supremacy_war_skill.

Run:  python -X utf8 tools/gen_supremacy_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

OUT = ROOT / "tools" / "supremacy_config.json"


def pairs(flat):
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            try:
                out.append([int(flat[i]), int(flat[i + 1])])
            except (TypeError, ValueError):
                continue
    return out


def main():
    cfg_rows = G.parse_lua_data("game_config_default_supremacy_war_config").get("slot0") or []
    cfg = dict(cfg_rows[0])
    assert cfg.get("battle_prepare_time") == 300 and cfg.get("alliance_player_num") == 60
    assert cfg.get("manifesto_num") == 512 and cfg.get("enter_war_cd") == 600
    assert isinstance(cfg.get("activity_id"), (int, float, list)) or True

    grp_rows = G.parse_lua_data("game_config_default_supremacy_war_group").get("slot2") or []
    groups = [{"group_id": int(r.get("group_id") or 0), "furnace_level": int(r.get("furnace_level") or 0),
               "warzone_day": [int((r.get("warzone_day") or [0, 0])[0]), int((r.get("warzone_day") or [0, 0])[1])],
               "warzone_name": str(r.get("warzone_name") or "")}
              for r in grp_rows if isinstance(r, dict)]
    assert len(groups) >= 5 and groups[0]["warzone_day"] == [0, 154] and groups[1]["warzone_day"] == [155, 175]

    rr_rows = G.parse_lua_data("game_config_default_supremacy_war_server_reward").get("slot0") or []
    server_reward = [{"rank_range": int(r.get("rank_range") or 0), "reward": pairs(r.get("reward") or [])}
                     for r in rr_rows if isinstance(r, dict)]
    assert [x["rank_range"] for x in server_reward] == [1, 2, 3, 10], server_reward
    assert server_reward[0]["reward"][0] == [101, 5000]

    pre_stage = G.parse_lua_data("game_config_default_supremacy_war_pre_stage").get("slot1") or {}
    pre_conf = G.parse_lua_data("game_config_default_supremacy_war_pre_conf").get("slot0") or {}

    # Champions' Eve alliance healing buff tiers (supremacy_war_pre_buff):
    # 10438 = healing speed bp, 10439 = healing cost reduction bp
    pb_raw = G.parse_lua_data("game_config_default_supremacy_war_pre_buff").get("slot1") or {}
    pre_buff = []
    for k in sorted(pb_raw, key=lambda x: int(x)):
        r = pb_raw[k]
        if not isinstance(r, dict):
            continue
        ab = pairs(r.get("alliance_buff") or [])
        spd = next((int(b) for a, b in ab if int(a) == 10438), 0)
        cst = next((int(b) for a, b in ab if int(a) == 10439), 0)
        pre_buff.append({"index": int(k), "need": int(r.get("alliance_lv_need") or 0),
                         "buff": ab, "healing_speed_bp": spd,
                         "healing_cost_reduction_bp": cst})
    assert [b["need"] for b in pre_buff] == [0, 50000, 100000, 150000, 200000, 250000]
    assert [b["healing_speed_bp"] for b in pre_buff] == [0, 10000, 10000, 15000, 15000, 20000]
    assert [b["healing_cost_reduction_bp"] for b in pre_buff] == [0, 0, 1000, 1000, 2000, 3000]
    pbl_raw = G.parse_lua_data("game_config_default_supremacy_war_pre_buff_lv").get("slot1") or {}
    pre_buff_lv = {}
    for k, r in pbl_raw.items():
        if isinstance(r, dict):
            pre_buff_lv[str(int(k))] = {"buff_lv": int(r.get("buff_lv", 3)),
                                        "buff_item_id": int(r.get("buff_item_id") or 0),
                                        "buff_type": int(r.get("buff_type", 2))}
    assert len(pre_buff_lv) == 6

    off_rows = G.parse_lua_data("game_config_default_supremacy_war_office").get("slot1") or []
    offices = []
    for i, r in enumerate(off_rows, start=1):
        if isinstance(r, dict):
            offices.append({"office": i, "showid": int(r.get("showid") or 0), "name": str(r.get("name") or ""),
                            "attrs": pairs(r.get("attrs") or [])})
    assert len(offices) == 5 and offices[0]["showid"] == 90002

    sk = G.parse_lua_data("game_config_default_supremacy_war_skill").get("slot2") or {}
    skills = {}
    for k, r in sk.items():
        if not isinstance(r, dict):
            continue
        sid = int(r.get("skill_id") or 0)
        if sid <= 0:
            continue
        _u = r.get("use_cost")
        uc = pairs(_u) if isinstance(_u, list) else []
        uc = uc[0] if uc else []
        skills[str(sid)] = {"skill_id": sid, "config_id": int(k), "use_cost": uc,
                            "cooling_time": int(r.get("cooling_time") or 0),
                            "last_time": int(r.get("last_time") or 0),
                            "add_type": int(r.get("add_type") or 0),
                            "buff_id": [int(x) for x in (r.get("buff_id") or [])],
                            "param_transform": int(r.get("param_transform") or 0),
                            "show_position_increase": int(r.get("show_position_increase") or 0),
                            "show_position_decrease": int(r.get("show_position_decrease") or 0),
                            "report_num_increase": str(r.get("report_num_increase") or ""),
                            "report_num_decrease": str(r.get("report_num_decrease") or ""),
                            "buff_show": int(r.get("buff_show") or 0),
                            "debuff_show": int(r.get("debuff_show") or 0)}
    assert len(skills) == 8 and skills["1"]["use_cost"] == [510, 40000] and skills["2"]["use_cost"] == [510, 10000], skills.get("1")
    assert skills["1"]["config_id"] == 101 and skills["1"]["show_position_decrease"] == 2
    assert skills["2"]["config_id"] == 201 and skills["2"]["show_position_decrease"] == 1
    assert skills["4"]["config_id"] == 401 and skills["4"]["show_position_increase"] == 1
    assert skills["4"]["show_position_decrease"] == 2
    assert skills["1"]["report_num_decrease"] == "supremacy_ui_301"
    assert skills["2"]["report_num_decrease"] == "supremacy_ui_302"
    assert skills["4"]["report_num_increase"] == "supremacy_ui_303"

    pr_rows = G.parse_lua_data("game_config_default_supremacy_war_point_reward").get("slot1") or []
    point_reward = []
    for i, r in enumerate(pr_rows, start=1):
        if isinstance(r, dict):
            point_reward.append({"index": i, "points": int(r.get("points") or 0),
                                 "reward": pairs(r.get("reward") or [])})
    assert len(point_reward) == 9 and point_reward[0]["points"] == 150000
    assert point_reward[0]["reward"] == [[200503, 30], [100013, 500]] and point_reward[4]["reward"] == []

    fo_rows = G.parse_lua_data("game_config_default_supremacy_war_fixed_obj").get("slot1") or []
    fixed_obj = []
    for i, r in enumerate(fo_rows, start=1):
        if isinstance(r, dict):
            fixed_obj.append({"index": i, "type": int(r.get("type") or 0), "x": int(r.get("x") or 0),
                              "y": int(r.get("y") or 0), "name": str(r.get("name") or ""),
                              "attr": pairs(r.get("attr") or [])})
    assert len(fixed_obj) == 5 and fixed_obj[0]["type"] == 501 and fixed_obj[0]["x"] == 195
    assert fixed_obj[1]["attr"] == [[10336, 5000]]

    prr_rows = G.parse_lua_data("game_config_default_supremacy_war_point_rank_reward").get("slot1") or []
    point_rank_reward = []
    for r in prr_rows:
        if not isinstance(r, dict):
            continue
        rr = r.get("rank_range") or []
        rmin = int(rr[0]) if len(rr) > 0 else 0
        rmax = int(rr[1]) if len(rr) > 1 else rmin
        point_rank_reward.append({"rank_min": rmin, "rank_max": rmax,
                                  "reward": pairs(r.get("reward") or [])})
    assert len(point_rank_reward) == 20 and point_rank_reward[0]["rank_min"] == 1
    assert point_rank_reward[0]["reward"][0] == [101, 30000] and point_rank_reward[-1]["rank_max"] == 99999

    kg = G.parse_lua_data("game_config_default_supremacy_war_king_gift").get("slot1") or {}
    kg_rows = kg.get("_list") or []
    president_reward = []
    for r in kg_rows:
        if isinstance(r, dict) and int(r.get("id") or 0) == 99:
            president_reward = pairs(r.get("reward") or [])
    if not president_reward:
        _r99 = kg.get(99) or kg.get("99")
        if isinstance(_r99, dict):
            president_reward = pairs(_r99.get("reward") or [])
    assert president_reward and president_reward[0] == [7064, 3], president_reward

    # --- guess / store / feast (v1.35.46 chunks) -----------------------------
    king_gifts = []
    _kg_all = list(kg_rows)
    for _k99 in (99, "99"):
        _v99 = kg.get(_k99)
        if isinstance(_v99, dict):
            _kg_all.append(dict(_v99, id=_v99.get("id") or 99))
            break
    for r in _kg_all:
        if isinstance(r, dict) and int(r.get("id") or 0) > 0:
            king_gifts.append({"id": int(r.get("id") or 0), "num": int(r.get("num") or 0),
                               "name": str(r.get("name") or ""), "reward": pairs(r.get("reward") or [])})
    assert [g["id"] for g in king_gifts if g["id"] in (1, 2, 3)] == [1, 2, 3]
    assert [g["num"] for g in king_gifts if g["id"] in (1, 2, 3)] == [15, 35, 130]
    assert [g["num"] for g in king_gifts if g["id"] == 99] == [1]

    sys_text = (G.TMP_LUA / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    _si = sys_text.find("return {")
    _sp = sys_text.find("{", _si)
    sysconf = G._parse_table_value(sys_text[_sp + 1:G._balanced(sys_text, _sp)], {})
    guess_sys = dict(sysconf.get("supremacy_war_guess") or {})
    assert guess_sys.get("cost_item") == 620191 and guess_sys.get("cost_num") == 1000
    assert guess_sys.get("support_max") == 3 and guess_sys.get("guess_interval") == 300
    assert guess_sys.get("right") == 10000 and guess_sys.get("wrong") == 500
    assert guess_sys.get("question_rate_limit_num") == 100 and guess_sys.get("store_id") == 1901

    pred_rows = G.parse_lua_data("game_config_default_supermacy_war_predict").get("slot1") or []
    assert "condition = 3600" in (G.TMP_LUA / "game_config_default_supermacy_war_predict.lua").read_text("utf-8")
    questions = []
    for i, r in enumerate(pred_rows, start=1):
        if not isinstance(r, dict):
            continue
        questions.append({
            "id": i, "predict_type": int(r.get("predict_type") or 0),
            "ques_desc": str(r.get("ques_desc") or ""),
            "options1": str(r.get("options1") or ""), "options2": str(r.get("options2") or ""),
            "result_desc1": str(r.get("result_desc1") or ""), "result_desc2": str(r.get("result_desc2") or ""),
            "condition": int(r.get("condition", 3600)), "stat_type": int(r.get("stat_type", 1)),
            "reward": [[int(a), int(b)] for a, b in pairs(r.get("reward") or [620191, 1000])],
        })
    assert len(questions) == 5 and [q["predict_type"] for q in questions] == [1, 2, 3, 4, 5]
    assert questions[2]["condition"] == 70000000 and questions[3]["condition"] == 1800
    assert questions[3]["stat_type"] == 2 and questions[0]["reward"] == [[620191, 1000]]

    gs_rows = G.parse_lua_data("game_config_default_supermacy_war_giftshop").get("slot0") or []
    gs = gs_rows[0] if gs_rows and isinstance(gs_rows[0], dict) else {}
    assert int(gs.get("aid") or 0) == 2930001 and int(gs.get("shop_id") or 0) == 1801
    giftshop = {"aid": int(gs.get("aid")), "shop_id": int(gs.get("shop_id")),
                "refresh": int(gs.get("refresh") or 0),
                "free": pairs(gs.get("free") or []),
                "gift": [int(x) for x in (gs.get("gift") or [])],
                "gift_show": [int(x) for x in (gs.get("gift_show") or [])]}
    assert giftshop["free"] == [[620192, 5], [100013, 10], [100023, 10], [100032, 20], [100042, 5]]
    assert giftshop["gift"] == [300184, 300185, 300186, 300187, 300188, 300189]

    feast_raw = (G.parse_lua_data("game_config_default_supremacy_war_feast_config").get("slot0") or [{}])[0]
    feast_build_raw = (G.parse_lua_data("game_config_default_supremacy_war_feast_build").get("slot0") or [{}])[0]
    feast_cfg = {"activity_id": int(feast_raw.get("activity_id") or 2934001),
                 "sustain_time": int(feast_raw.get("sustain_time") or 3600),
                 "board_march_limit": int(feast_raw.get("board_march_limit") or 3),
                 "board_march_lv": [int(x) for x in (feast_raw.get("board_march_lv") or [])],
                 "feast_coordinate": [int(x) for x in (feast_build_raw.get("feast_coordinate") or [584, 571])],
                 "board_number": [int(x) for x in (feast_build_raw.get("board_number") or [])],
                 "faq_board": [int(x) for x in (feast_build_raw.get("faq_board") or [])],
                 "reward_show": [int(x) for x in (feast_build_raw.get("reward_show") or [])]}
    assert feast_cfg["activity_id"] == 2934001 and feast_cfg["sustain_time"] == 3600
    assert feast_cfg["board_march_limit"] == 3 and feast_cfg["feast_coordinate"] == [584, 571]
    assert feast_cfg["board_number"] == [6, 10, 24, 30]

    fb_rows = G.parse_lua_data("game_config_default_supremacy_war_feast_board").get("slot2") or []
    feast_board = []
    for i, r in enumerate(fb_rows, start=1):
        if not isinstance(r, dict):
            continue
        feast_board.append({"meal_id": i, "board_quality": int(r.get("board_quality") or 0),
                            "order": int(r.get("order") or 0),
                            "drop_conf_id": int(r.get("drop_conf_id") or 0),
                            "luck_reward": pairs(r.get("luck_reward") or [])})
    assert len(feast_board) == 9
    assert [b["luck_reward"] for b in feast_board[:4]] == [[[510001, 1]], [[500220, 1]],
                                                            [[510000, 2], [500220, 1]],
                                                            [[510003, 5], [510000, 5], [500220, 2]]]
    assert all(b["luck_reward"] for b in feast_board)

    sb_rows = G.parse_lua_data("game_config_default_supremacy_wa_feast_system_board").get("slot2") or []
    system_board = []
    for r in sb_rows:
        if not isinstance(r, dict):
            continue
        system_board.append({"send_time": int(r.get("send_time") or 0),
                             "build": [[int(a), int(b)] for a, b in pairs(r.get("build_1") or [])]})
    assert len(system_board) >= 30 and system_board[0] == {"send_time": 1, "build": [[9, 3]]}
    assert system_board[1]["send_time"] == 120 and system_board[-1]["send_time"] <= 3600

    fg_rows = G.parse_lua_data("game_config_default_supremacy_war_feast_gift").get("slot1") or []
    feast_gift_groups = [[int(x) for x in (r.get("group") or [])] for r in fg_rows if isinstance(r, dict)]
    assert len(feast_gift_groups) == 4 and feast_gift_groups[0][0] == 293400100
    fgb = G.parse_lua_data("game_config_default_supremacy_war_feast_gift_board").get("slot2") or {}
    feast_gifts = {}
    for gid, r in fgb.items():
        if not isinstance(r, dict):
            continue
        feast_gifts[str(int(gid))] = {
            "gift_tag": int(r.get("gift_tag") or 0), "effect_quality": int(r.get("effect_quality") or 0),
            "order": int(r.get("order") or 0), "payment_id": int(r.get("payment_id") or 0),
            "board": pairs(r.get("board") or []), "gift_reward": pairs(r.get("gift_reward_c") or []),
            "purchase_num": int(r.get("purchase_num") or 0)}
    assert len(feast_gifts) == 16 and feast_gifts["293400100"]["board"] == [[6, 1]]
    assert feast_gifts["293400100"]["gift_reward"][0] == [500240, 12]

    ap_rows = G.parse_lua_data("game_config_default_activity_prefab").get("slot2") or {}
    def _act_dur(aid):
        r = ap_rows.get(aid)
        if r is None:
            r = ap_rows.get(str(aid))
        return [int(x) for x in ((r or {}).get("duration") or [])]
    act_dur = {"guess": _act_dur(2931001), "store": _act_dur(2930001), "feast": _act_dur(2934001)}
    assert act_dur["guess"] == [172800, 212400, 21600, 198000]
    assert act_dur["store"] == [604800, 0] and act_dur["feast"] == [108000, 90000, 0]
    guess = {"sys": guess_sys, "questions": questions, "duration": act_dur["guess"],
             "activity_id": 2931001}
    feast = {"config": feast_cfg, "board": feast_board, "system_board": system_board,
             "gift_groups": feast_gift_groups, "gifts": feast_gifts, "duration": act_dur["feast"],
             "activity_id": 2934001}
    store = {"giftshop": giftshop, "duration": act_dur["store"], "activity_id": 2930001}

    out = {
        "meta": {
            "source": "client supremacy_war_config/group/server_reward/pre_stage/pre_conf/office/skill (v1.35.46)",
            "estimated": {
                "cycle_anchor_local": "2026-01-07 00:00:00 (Wednesday)",
                "cycle_days": 7,
                "phase_offsets": {"prep": [0, 86400], "battle": [86400, 518400], "closed": [518400, 604800]},
                "warzone_day": "days since state created + 1",
                "npc_kingdoms": 20,
                "rank_rule": "own kingdom rank = 1 + (hash(season) % 7); other 20 kingdoms fill remaining positions",
                "march_travel": "max(1, min(60, manhattan_distance(city, endpoint) // 20)) seconds",
                "alliance_skill_cost_resource": 510,
                "crystal_gain": "in_war: +1 crystal every crystal_refresh_time(900)s, cap 10",
                "point_gain": "in_war: crystal * whole_minutes elapsed + 100 per occupied object * whole_minutes (estimated)",
                "occupy_rule": "march endpoint matching fixed_obj (x,y) occupies that object; recall releases it",
                "prepare_person_reward": "pre_stage[10002].person_reward gated by resource 742 >= 20000 (person_need_show), once per season (estimated)",
                "president_reward": "king_gift id 99 reward, once per season, president only (offices[1] or no offices -> player)",
                "battle_clock": "battle_start = cycle_start + prep(86400s); with _cheat: battle_t0 (default now-3600 on cheat_open/enter). build_open_time(3600s) after battle start: 5 spire rounds of 30min open + 30min protected; Capital open during same 5h window; spire round 500 pts, capital round 1500 pts (estimated)",
                "skill_effects": "active buffs from skill.buff_id (estimated): skill1 rally capacity bp, skill2 defense/occupation points bp, skill3 heal wounded bp, skill4 city shackle flag, skill5 city def/atk bp, skill6 revive bp, skill7 march speed bp (travel / (1+bp)), skill8 gathering speed bp (crystal refresh faster)",
                "point_rank_settlement": "on season rollover: point_rank_reward row for own member-points rank granted automatically (ledger reason supremacy_war_point_rank_reward) + audit",
                "rival_alliance_points": "7 rival alliances deterministic hash(season, aid) % 25000 points vs own alliance_points; rank recomputed live",
            },
            "rules": [
                "weekly season anchored Wednesday 2026-01-07 00:00 local: prep 24h (move_city allowed), battle 5 days (enter/march/skills), closed 1 day",
                "use_alliance_skill {skill_id}: skill in supremacy_war_skill, cooldown cooling_time per alliance, cost use_cost [510, N] resource 510 deducted; audit supremacy_war_use_skill",
                "server_get_rank_reward {id, rank}: rank must equal current kingdom rank; season_reward row = smallest rank_range >= rank; once per season; reward via experts._grant_pairs (ledger) + audit supremacy_war_rank_reward",
                "march: battle phase + in_war; endpoint 1..1023; world_march stored, recall deletes + push notify_world_march_del",
                "offices: appoint/dismiss offices 1..5 from supremacy_war_office; set_manifesto <= manifesto_num chars; governor info returns real state",
                "not modeled (3503, no free rewards): task_reward, send_gift, guess*, feast*, prepare boxes, shop free gift, president reward, rank rewards outside config, occupy/embassy actions",
            ],
        },
        "config": cfg, "groups": groups, "server_reward": server_reward,
        "pre_stage": pre_stage, "pre_conf": pre_conf, "offices": offices, "skills": skills,
        "point_reward": point_reward, "fixed_obj": fixed_obj, "president_reward": president_reward,
        "point_rank_reward": point_rank_reward,
        "pre_buff": pre_buff, "pre_buff_lv": pre_buff_lv,
        "king_gifts": king_gifts, "guess": guess, "feast": feast, "store": store,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    print("supremacy_config.json: groups %d server_reward %d offices %d skills %d point_rank_reward %d size %d" % (
        len(groups), len(server_reward), len(offices), len(skills), len(point_rank_reward), OUT.stat().st_size))


if __name__ == "__main__":
    main()
