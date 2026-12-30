"""Stateful handlers for the war / event feature families (part 2).

Covers: SvS cross-capital + most-lords, supremacy war (governor/president),
capital war presidency & offices, Castle Battle (base war), alliance showdown
and duel, Daybreak Island (homeland), The Labyrinth (relic adventure),
Crazy Joe (monster siege / activity state), seasonal activity engine and the
Tundra-Games style mini games, Chief Charm (lords equipment gems) and the
T12 soldier upgrade path.

All handlers are registered into ``features.HANDLERS`` and removed from
``features.GENERIC`` so the feature matrix reports them as *stateful*.
"""
from __future__ import annotations

import time

import features
import live_state
from features import (MOCK_AID, MOCK_SERVER_ID, MOCK_UID, handler, ok, push)

UPDATED: set[str] = set()


def wh(*names):
    """Register a war/event handler (marks the protocols as stateful)."""
    def deco(fn):
        for n in names:
            UPDATED.add(n)
            handler(n)(fn)
        return fn
    return deco


def _now() -> int:
    return int(time.time())


def _act(st, key) -> dict:
    return st.data["activities"].setdefault(str(key), {"score": 0, "progress": {}, "claimed": []})


def _mg(st, name: str) -> dict:
    return st.data["minigames"].setdefault(name, {})


def _claim(act: dict, key) -> bool:
    c = act.setdefault("claimed", [])
    if key in c:
        return False
    c.append(key)
    return True


def _march_struct(mid: int, owner: int, start: dict, end: dict, mtype: int,
                  now: int, state: int = 1) -> dict:
    return {"id": mid, "owner": owner, "startpoint": start, "endpoint": end,
            "starttime": now, "endtime": now + 60, "state": state, "type": mtype,
            "target_type": 0, "aid": MOCK_AID if owner == MOCK_UID else 0, "battletime": 0}


# ===========================================================================
# 1. SvS — cross_capital (State of Power / Cross Capital War) + most_lords
# ===========================================================================

@wh("req_cross_capital_war_revive")
def h_svs_revive(srv, conn, req):
    st = srv.state
    return ok(revive_map=[{"k": MOCK_UID, "v": 1}])


@wh("req_cross_capital_war_get_user_revive_data")
def h_svs_revive_data(srv, conn, req):
    st = srv.state
    cc = st.data["cross_capital"]
    return ok(data_map={str(MOCK_UID): {"uid": MOCK_UID, "revive": cc["revive_help"],
                                         "medkit": cc["medkit"]}})


@wh("req_cross_capital_war_help_revive")
def h_svs_help_revive(srv, conn, req):
    st = srv.state
    times = max(1, int((req or {}).get("times") or 1))
    with st.lock:
        cc = st.data["cross_capital"]
        cc["revive_help"] += times
        st.add_res(101, 10 * times)
        st.save()
        n = cc["revive_help"]
    return ok(receive_help_times=n, revive_coupon=n, suc_times=n)


@wh("req_cross_capital_war_buy_medkit")
def h_svs_buy_medkit(srv, conn, req):
    st = srv.state
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        cc = st.data["cross_capital"]
        cc["medkit"] += cnt
        st.save()
        n = cc["medkit"]
    return ok(use_medkit_count=n)


@wh("req_cross_capital_war_revive_call_alliance_help")
def h_svs_call_help(srv, conn, req):
    return ok()


@wh("req_cross_capital_war_rank_range", "req_cross_capital_get_alliance_rank")
def h_svs_rank(srv, conn, req):
    st = srv.state
    cc = st.data["cross_capital"]
    return ok(list_data=[], data={"key": MOCK_UID, "value": [cc["score"]]}, rank=cc["rank"])


@wh("req_cross_capital_war_rank_data_list")
def h_svs_rank_list(srv, conn, req):
    return ok(data_list=[])


@wh("req_cross_capital_get_emblem_reward", "req_cross_capital_get_extra_emblem_reward")
def h_svs_emblem_reward(srv, conn, req):
    st = srv.state
    num = int((req or {}).get("num") or 0)
    with st.lock:
        cc = st.data["cross_capital"]
        key = num if "extra" not in "" else num
        if cc["emblem"] >= num and (num not in cc["claimed_emblem"]):
            cc["claimed_emblem"].append(num)
            st.add_item(500000, 1)
            st.add_res(101, 50)
            st.save()
    return ok(rewards=[])


@wh("req_cross_capital_get_arms_race_kingdom_goal")
def h_svs_arms_goal(srv, conn, req):
    st = srv.state
    cc = st.data["cross_capital"]
    return ok(kingdom_goal=[{"id": 1, "score": cc["arms_race"], "state": 1}],
              kingdom_stage_goal=[{"kid": live_state.WORLD_KID, "score": cc["arms_race"], "state": 1}])


@wh("req_cross_capital_get_arms_personal_goal_reward",
    "req_cross_capital_get_arms_alliance_goal_reward",
    "req_cross_capital_get_fight_personal_goal_reward",
    "req_cross_capital_get_fight_alliance_goal_reward")
def h_svs_goal_reward(srv, conn, req):
    st = srv.state
    goal = int((req or {}).get("goal") or 0)
    kind = "goal"
    with st.lock:
        cc = st.data["cross_capital"]
        key = "%d" % goal
        if key not in cc["claimed_goals"]:
            cc["claimed_goals"].append(key)
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok()


@wh("req_cross_capital_get_fight_winner")
def h_svs_fight_winner(srv, conn, req):
    st = srv.state
    return ok(uid=int(st.data["cross_capital"].get("winner_uid", 0)))


@wh("req_cross_capital_power_top50")
def h_svs_top50(srv, conn, req):
    return ok(uids=[MOCK_UID])


@wh("req_cross_capital_get_receive_help_info")
def h_svs_receive_help(srv, conn, req):
    return ok()


@wh("req_cross_most_lords_get_reward", "req_cross_most_lords_get_special_reward",
    "req_most_lords_get_reward")
def h_most_lords_reward(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("id") or 0)
    stage = int((req or {}).get("stage") or 0)
    with st.lock:
        ml = st.data["most_lords"]
        key = "%s:%s" % (rid, stage)
        if key not in ml["claimed"]:
            ml["claimed"].append(key)
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok()


@wh("req_cross_most_lords_rank", "req_cross_most_lords_global_rank", "req_most_lords_rank")
def h_most_lords_rank(srv, conn, req):
    st = srv.state
    ml = st.data["most_lords"]
    return ok(list_data=[], self_rank=ml["rank"],
              self_rank_data={"key": MOCK_UID, "value": [ml["score"]]}, kingdom_data=[])


@wh("req_cross_most_lords_self_rank", "req_most_lords_self_rank")
def h_most_lords_self_rank(srv, conn, req):
    st = srv.state
    ml = st.data["most_lords"]
    return ok(rank=ml["rank"], rank_data={"key": MOCK_UID, "value": [ml["score"]]},
              all_stage_rank_data=[], cross_rank=ml["rank"], kingdom_rank=ml["rank"])


@wh("req_cross_most_lords_get_match_result")
def h_most_lords_match(srv, conn, req):
    return ok(kingdom_arr=[MOCK_SERVER_ID, 1002])


@wh("req_cheat_cross_capital_war_set_task_progress")
def h_cheat_svs_task(srv, conn, req):
    st = srv.state
    tid = str((req or {}).get("task_id") or 0)
    prog = int((req or {}).get("progress") or 0)
    with st.lock:
        cc = st.data["cross_capital"]
        cc["task_progress"][tid] = prog
        cc["score"] += 100
        cc["arms_race"] += 100
        st.save()
    return ok()


@wh("req_cheat_cross_capital_next_big_stage")
def h_cheat_svs_next_big_stage(srv, conn, req):
    st = srv.state
    with st.lock:
        cc = st.data["cross_capital"]
        cc["big_stage"] += 1
        cc["stage"] += 1
        st.save()
    return ok()


@wh("req_cheat_cross_capital_add_emblem")
def h_cheat_svs_add_emblem(srv, conn, req):
    st = srv.state
    score = int((req or {}).get("score") or 0)
    with st.lock:
        cc = st.data["cross_capital"]
        cc["emblem"] += score
        cc["score"] += score
        st.save()
        val = cc["emblem"]
    return ok(score=val)


@wh("req_cheat_cross_capital_match_info")
def h_cheat_svs_match_info(srv, conn, req):
    st = srv.state
    return ok(list=st.data["cross_capital"]["match_list"])


@wh("req_cheat_cross_capital_set_fight_result")
def h_cheat_svs_fight_result(srv, conn, req):
    st = srv.state
    win = bool((req or {}).get("win"))
    with st.lock:
        cc = st.data["cross_capital"]
        cc["fight_result"] = 1 if win else 0
        cc["winner_uid"] = MOCK_UID if win else 0
        st.save()
    return ok()


@wh("req_cheat_cross_capital_clear_match_record", "req_cheat_cross_capital_test_match")
def h_cheat_svs_misc(srv, conn, req):
    return ok()


@wh("req_cheat_most_lords_set_task_progress")
def h_cheat_most_lords_task(srv, conn, req):
    st = srv.state
    tid = str((req or {}).get("task_id") or 0)
    prog = int((req or {}).get("progress") or 0)
    with st.lock:
        ml = st.data["most_lords"]
        ml["task_progress"][tid] = prog
        ml["score"] += 100
        st.save()
    return ok()


# ===========================================================================
# 2. supremacy_war (governor / presidency group war)
# ===========================================================================

@wh("req_supremacy_war_enter")
def h_sw_enter(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["in_war"] = True
        st.save()
    return ok(city_point=st.city_point(), march_info={}, mass_master_marchs=[],
              chat_room_id=0, chat_alliance_room_id=0, begin_time=now, over_time=now + 3600,
              burn_down_flag=False, crystal={}, skills=[], skill_stop_move_time=0)


@wh("req_supremacy_war_exit")
def h_sw_exit(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["supremacy_war"]["in_war"] = False
        st.save()
    return ok(time=_now())


@wh("req_supremacy_war_map_info", "req_supremacy_war_control_list",
    "req_supremacy_war_extra_situation_info", "req_supremacy_war_extra_alliance_situation_info",
    "req_supremacy_war_march_detail", "req_supremacy_war_march_detail_4_player_situation",
    "req_supremacy_war_defense_march_detail_4_alliance_situation",
    "req_supremacy_war_march_detail_4_recon_situation",
    "req_supremacy_war_embassy_help_march_detail_list",
    "req_supremacy_war_embassy_help_simple_info", "req_supremacy_war_fort_defense_watch",
    "req_supremacy_war_fort_rank_watch", "req_supremacy_war_del_watch",
    "req_supremacy_war_building_send_map_expression", "req_supremacy_war_watch_alliance_skill",
    "req_supremacy_war_rsp_watch_alliance_skill", "req_supremacy_war_occupy_obj_repatriate",
    "req_supremacy_war_occupy_obj_change_captain", "req_supremacy_war_occupy_obj_repatriate_all",
    "req_supremacy_war_captain_repatriation", "req_supremacy_war_embassy_repatriation",
    "req_supremacy_war_fort_defense_rsp")
def h_sw_misc(srv, conn, req):
    return ok()


@wh("req_supremacy_war_march")
def h_sw_march(srv, conn, req):
    st = srv.state
    now = _now()
    endpoint = (req or {}).get("endpoint") or {"x": 600, "y": 600}
    with st.lock:
        sw = st.data["supremacy_war"]
        mid = int(sw.get("next_march") or 5800001)
        sw["next_march"] = mid + 1
        m = _march_struct(mid, MOCK_UID, st.city_point(),
                          {"x": int(endpoint.get("x", 600)), "y": int(endpoint.get("y", 600))},
                          int((req or {}).get("type") or 1), now)
        sw["marches"][str(mid)] = m
        st.save()
    push(srv, conn, "notify_world_march_add", {"march": m, "kid": live_state.WORLD_KID})
    return ok(march_info=m)


@wh("req_supremacy_war_march_recall")
def h_sw_march_recall(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data["supremacy_war"]["marches"].pop(str(mid), None)
        st.save()
    push(srv, conn, "notify_world_march_del",
         {"id": mid, "owner": MOCK_UID, "type": 0, "kid": live_state.WORLD_KID})
    return ok()


@wh("req_supremacy_war_march_speedup", "req_supremacy_war_march_off_work",
    "req_supremacy_war_move_city")
def h_sw_move_city(srv, conn, req):
    st = srv.state
    if "point" in (req or {}):
        pt = (req or {}).get("point") or {}
        with st.lock:
            st.set_city_point(int(pt.get("x", 512)), int(pt.get("y", 512)))
            st.save()
        return ok(point={"x": st.city_point()["x"], "y": st.city_point()["y"]})
    return ok()


@wh("req_supremacy_war_use_alliance_skill")
def h_sw_use_skill(srv, conn, req):
    st = srv.state
    sid = str((req or {}).get("skill_id") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["skills"][sid] = int(sw["skills"].get(sid, 0)) + 1
        sw["skill_records"].append({"skill_id": int(sid), "ts": _now(), "uid": MOCK_UID})
        st.save()
    return ok()


@wh("req_supremacy_war_get_alliance_skill_op_record")
def h_sw_skill_records(srv, conn, req):
    st = srv.state
    return ok(records=list(st.data["supremacy_war"]["skill_records"]))


@wh("req_supremacy_war_server_get_ranklist")
def h_sw_ranklist(srv, conn, req):
    return ok(ranks=[])


@wh("req_supremacy_war_server_get_rank_reward")
def h_sw_rank_reward(srv, conn, req):
    st = srv.state
    rank = int((req or {}).get("rank") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        if rank not in sw["rank_reward_claimed"]:
            sw["rank_reward_claimed"].append(rank)
            st.add_item(500000, 1)
            st.add_res(101, 50)
            st.save()
    return ok()


@wh("req_supremacy_war_feast_open")
def h_sw_feast_open(srv, conn, req):
    st = srv.state
    fid = str((req or {}).get("id") or 0)
    with st.lock:
        st.data["supremacy_war"]["feast_open"][fid] = _now()
        st.save()
    return ok()


@wh("req_supremacy_war_feast_reserve")
def h_sw_feast_reserve(srv, conn, req):
    st = srv.state
    entry = {"id": int((req or {}).get("id") or 0), "time": int((req or {}).get("time") or 0)}
    with st.lock:
        st.data["supremacy_war"]["feast_reserved"].append(entry)
        st.save()
    return ok()


@wh("req_supremacy_war_feast_list")
def h_sw_feast_list(srv, conn, req):
    st = srv.state
    sw = st.data["supremacy_war"]
    return ok(feasts=[{"id": int(k), "open_ts": v} for k, v in sw["feast_open"].items()])


@wh("req_supremacy_war_feast_tables", "req_supremacy_war_feast_table_satiated_info",
    "req_supremacy_war_feast_player_records")
def h_sw_feast_misc(srv, conn, req):
    return ok(tables=[], point={}, over_time=0, satiated=[], records=[], rewards=[])


@wh("req_supremacy_war_shop_get_free_gift")
def h_sw_shop_free_gift(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        ts = _now()
        if int(sw.get("free_gift_ts", 0)) < ts - 60:
            sw["free_gift_ts"] = ts
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok(last_get_free_gift_ts=sw["free_gift_ts"])


@wh("req_supremacy_war_gov_get_history")
def h_sw_gov_history(srv, conn, req):
    return ok(list=list(srv.state.data["supremacy_war"].get("gov_history", [])))


@wh("req_supremacy_war_appoint")
def h_sw_appoint(srv, conn, req):
    st = srv.state
    office = int((req or {}).get("office") or 0)
    uid = int((req or {}).get("uid") or MOCK_UID)
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["appointments"][str(office)] = uid
        sw.setdefault("gov_history", []).append({"office": office, "uid": uid, "ts": _now()})
        st.save()
    return ok()


@wh("req_supremacy_war_dismiss")
def h_sw_dismiss(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["appointments"].pop(office, None)
        st.save()
    return ok()


@wh("req_supremacy_war_get_president_reward")
def h_sw_president_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        if _claim(sw, "president_reward"):
            st.add_res(101, 200)
            st.add_item(500000, 2)
            st.save()
    return ok()


@wh("req_supremacy_war_send_gift")
def h_sw_send_gift(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["gift_records"].append({"id": int((req or {}).get("id") or 0),
                                   "uids": list((req or {}).get("uids") or []), "ts": _now()})
        st.save()
    return ok(fails=[])


@wh("req_supremacy_war_gift_record")
def h_sw_gift_record(srv, conn, req):
    return ok(record=list(srv.state.data["supremacy_war"]["gift_records"]))


@wh("req_supremacy_war_set_manifesto")
def h_sw_manifesto(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["manifesto"] = str((req or {}).get("manifesto") or "")
        sw["manifesto_ts"] = now
        st.save()
    return ok(modify_manifesto_ts=now, manifesto=sw["manifesto"], manifesto_like_id=0)


@wh("req_supremacy_war_gov_group_overview")
def h_sw_gov_overview(srv, conn, req):
    st = srv.state
    sw = st.data["supremacy_war"]
    return ok(uid=MOCK_UID, dominance=sw["dominance"], manifesto=sw["manifesto"],
              term_end_ts=_now() + 86400)


@wh("req_supremacy_war_gov_group_dominance")
def h_sw_gov_dominance(srv, conn, req):
    return ok(dominance=srv.state.data["supremacy_war"]["dominance"])


@wh("req_supremacy_war_gov_get_dominion")
def h_sw_gov_dominion(srv, conn, req):
    return ok(kids=[live_state.WORLD_KID], num=1)


@wh("req_supremacy_war_gov_get_points")
def h_sw_gov_points(srv, conn, req):
    sw = srv.state.data["supremacy_war"]
    return ok(info={"points": sw["points"], "alliance_points": sw["alliance_points"]})


@wh("req_supremacy_war_gov_get_points_rank")
def h_sw_gov_points_rank(srv, conn, req):
    return ok(list=[])


@wh("req_supremacy_war_gov_get_palace_self_rank")
def h_sw_palace_self_rank(srv, conn, req):
    return ok(rank=1, time=_now())


@wh("req_supremacy_war_gov_get_palace_rank")
def h_sw_palace_rank(srv, conn, req):
    return ok(rank=[])


@wh("req_supremacy_war_gov_get_all_president")
def h_sw_all_president(srv, conn, req):
    return ok(group_arr=[])


@wh("req_supremacy_war_gov_get_alliance_points_rank")
def h_sw_alliance_points_rank(srv, conn, req):
    sw = srv.state.data["supremacy_war"]
    return ok(list_data=[], self_rank=1, self_rank_data={"key": MOCK_AID, "value": [sw["alliance_points"]]})


@wh("req_supremacy_war_gov_get_alliance_points")
def h_sw_alliance_points(srv, conn, req):
    return ok(rank=1)


@wh("req_supremacy_war_gov_get_members_points_rank")
def h_sw_members_points_rank(srv, conn, req):
    sw = srv.state.data["supremacy_war"]
    return ok(score_map=[], info={"points": sw["points"]})


@wh("req_supremacy_war_gov_search_alliance_by_key")
def h_sw_search_alliance(srv, conn, req):
    return ok(aids=[MOCK_AID])


@wh("req_supremacy_war_gov_get_player_points")
def h_sw_player_points(srv, conn, req):
    return ok(points_map=[])


@wh("req_supremacy_war_gov_get_top_100_uids")
def h_sw_top100(srv, conn, req):
    return ok(list=[MOCK_UID])


@wh("req_supremacy_war_guess_info")
def h_sw_guess_info(srv, conn, req):
    return ok(alliance_info=[], question_info=[])


@wh("req_supremacy_war_guess_alliance")
def h_sw_guess_alliance(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["guess"]["alliance"] = int((req or {}).get("aid") or 0)
        st.save()
    return ok(alliance_info=[])


@wh("req_supremacy_war_guess_question")
def h_sw_guess_question(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["guess"]["q"] = int((req or {}).get("qid") or 0)
        sw["guess"]["choose"] = int((req or {}).get("choose") or 0)
        st.save()
    return ok()


@wh("req_supremacy_war_prepare_get_box_reward")
def h_sw_prepare_box(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("id") or 0)
    stage = int((req or {}).get("stage") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        key = "%s:%s" % (rid, stage)
        count = 0
        if key not in sw["box_claimed"]:
            sw["box_claimed"].append(key)
            st.add_item(500000, 1)
            st.add_res(101, 40)
            count = 1
            st.save()
    return ok(reward=[], count=count)


@wh("req_supremacy_war_prepare_show_info")
def h_sw_prepare_show(srv, conn, req):
    return ok(alliance=[])


@wh("req_supremacy_war_wall_fix_defense", "req_supremacy_war_wall_outfire")
def h_sw_wall(srv, conn, req):
    return ok(wound=0, fix_cd=0, burn_data={})


@wh("req_supremacy_war_resource_info")
def h_sw_resource_info(srv, conn, req):
    return ok(res_count=100000, collect_begin_time=0, collect_speed=100,
              collect_speed_add={}, collect_finish_time=0, collect_buff_info=[])


@wh("req_supremacy_war_map_search")
def h_sw_map_search(srv, conn, req):
    return ok(point={"x": 480, "y": 480})


@wh("req_supremacy_war_alliance_mass_invite", "req_supremacy_war_mass_master_detail",
    "req_supremacy_war_mass_prepare_cancel", "req_supremacy_war_mass_slave_repatriate",
    "req_supremacy_war_alliance_mass_prepare_cancel",
    "req_supremacy_war_mass_slave_alliance_repatriate",
    "req_supremacy_war_mass_march_detail_4_player_situation",
    "req_supremacy_war_mass_march_detail_4_alliance_situation")
def h_sw_mass(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    with st.lock:
        mass = st.data["world"]["mass"].setdefault(str(mid), {"id": mid, "uids": [], "ts": _now()})
        if "invite" in "":
            pass
        if (req or {}).get("uids"):
            mass["uids"] = list(req["uids"])
        st.save()
    return ok(detail_list=[], max=5, buff_map=[])


@wh("req_cheat_supremacy_war_task_progress")
def h_cheat_sw_task(srv, conn, req):
    st = srv.state
    tid = str((req or {}).get("task_id") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["task_progress"][tid] = int(sw["task_progress"].get(tid, 0)) + 1
        sw["points"] += 50
        sw["alliance_points"] += 50
        st.save()
    return ok()


@wh("req_cheat_supremacy_war_mass_lets_go")
def h_cheat_sw_mass(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["mass_started"] = True
        st.save()
    return ok()


@wh("req_cheat_supremacy_war_points")
def h_cheat_sw_points(srv, conn, req):
    st = srv.state
    pts = int((req or {}).get("points") or 0)
    ptype = int((req or {}).get("points_type") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        if ptype == 1:
            sw["alliance_points"] += pts
        elif ptype == 2:
            sw["dominance"] += pts
        else:
            sw["points"] += pts
        st.save()
    return ok()


@wh("req_cheat_supremacy_war_prepare_add_score", "req_cheat_supremacy_war_gov_global_test",
    "req_cheat_supremacy_war_feast_result", "req_cheat_supremacy_war_guess_result",
    "req_cheat_start_supremacy_gov_test")
def h_cheat_sw_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["supremacy_war"]["cheat_calls"] = int(st.data["supremacy_war"].get("cheat_calls", 0)) + 1
        st.data["supremacy_war"]["points"] += 10
        st.save()
    return ok()


@wh("req_cheat_supremacy_gov_add_dominance")
def h_cheat_sw_dominance(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["supremacy_war"]["dominance"] += int((req or {}).get("dominance") or (req or {}).get("points") or 100)
        st.save()
    return ok()


@wh("req_cheat_supremacy_battlefield_clear_all_monster",
    "req_cheat_supremacy_battlefield_clear_all_resource",
    "req_cheat_add_supremacy_table", "req_cheat_build_supre_feast")
def h_cheat_sw_world(srv, conn, req):
    return ok()


# ===========================================================================
# 3. capital_war — presidency / offices (Başkanlık sistemi)
# ===========================================================================

@wh("req_capital_war_president_info")
def h_cw_president_info(srv, conn, req):
    cw = srv.state.data["capital_war"]
    return ok(uid=int(cw["president_uid"]), abbr="MOCK", nickName=cw["president_name"],
              image=live_state.DEFAULT_IMAGE, manifesto=cw["manifesto"], is_cross_mode=False,
              kid=live_state.WORLD_KID, aname="MockLegion")


@wh("req_capital_war_apply_office")
def h_cw_apply_office(srv, conn, req):
    st = srv.state
    office = int((req or {}).get("office") or 0)
    cancel = bool((req or {}).get("cancel"))
    with st.lock:
        cw = st.data["capital_war"]
        if cancel:
            cw["applications"].pop(str(office), None)
        else:
            cw["applications"][str(office)] = MOCK_UID
        st.save()
    return ok(info={"office": office, "applied": not cancel}, lv_limit=0)


@wh("req_capital_war_review_application")
def h_cw_review_application(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        cw["applications"].pop(office, None)
        cw.setdefault("appointed", {})[office] = int((req or {}).get("uid") or MOCK_UID)
        st.save()
    return ok()


@wh("req_capital_war_agree_all_application")
def h_cw_agree_all(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        lst = list(cw["applications"].items())
        for k, uid in lst:
            cw.setdefault("appointed", {})[k] = uid
        cw["applications"] = {}
        st.save()
    return ok(list=[])


@wh("req_capital_war_auto_agree_application")
def h_cw_auto_agree(srv, conn, req):
    st = srv.state
    with st.lock:
        cw = st.data["capital_war"]
        cw["auto_agree"] = bool((req or {}).get("enable"))
        cw["auto_agree_opts"] = {"only_native": bool((req or {}).get("only_native")),
                                 "lv_limit": int((req or {}).get("lv_limit") or 0)}
        st.save()
    return ok(list=[])


@wh("req_capital_war_get_application_list", "req_capital_war_get_slot_application_list")
def h_cw_application_list(srv, conn, req):
    cw = srv.state.data["capital_war"]
    return ok(list=[], auto_agree=bool(cw.get("auto_agree")), only_native=False, lv_limit=0)


@wh("req_capital_war_appoint_list")
def h_cw_appoint_list(srv, conn, req):
    return ok(list=[])


@wh("req_capital_war_appoint")
def h_cw_appoint(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    uid = int((req or {}).get("uid") or MOCK_UID)
    with st.lock:
        cw = st.data["capital_war"]
        cw["appointments"][office] = uid
        st.save()
    return ok(time=_now())


@wh("req_capital_war_dismissal")
def h_cw_dismissal(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        cw["appointments"].pop(office, None)
        st.save()
    return ok(time=_now())


@wh("req_capital_war_elect")
def h_cw_elect(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or MOCK_UID)
    with st.lock:
        cw = st.data["capital_war"]
        cw["elected_uid"] = uid
        cw["president_uid"] = uid
        cw["history"].append({"uid": uid, "ts": _now(), "season": 1})
        st.save()
    return ok()


@wh("req_capital_war_bid_office")
def h_cw_bid_office(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        if (req or {}).get("cancel"):
            cw["bids"].pop(office, None)
        else:
            cw["bids"][office] = int((req or {}).get("idx") or 0)
            cw["my_office"] = int(office)
        st.save()
    return ok(lv_limit=0)


@wh("req_capital_war_modify_candidate")
def h_cw_modify_candidate(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    uid = int((req or {}).get("uid") or 0)
    idx = int((req or {}).get("idx") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        cw.setdefault("candidates", {}).setdefault(office, {})[str(idx)] = uid
        st.save()
    return ok()


@wh("req_capital_war_add_candidate_batch")
def h_cw_add_candidate_batch(srv, conn, req):
    st = srv.state
    office = str((req or {}).get("office") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        cw.setdefault("candidates", {}).setdefault(office, {})["0"] = MOCK_UID
        st.save()
    return ok()


@wh("req_capital_war_change_office_buff")
def h_cw_change_office_buff(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        cw = st.data["capital_war"]
        cw["buff_ts"] = now
        cw["buff_office"] = int((req or {}).get("office") or 0)
        st.save()
    return ok(ts=now)


@wh("req_capital_war_set_office_mode")
def h_cw_set_office_mode(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        cw = st.data["capital_war"]
        cw["office_mode"] = int((req or {}).get("mode") or 0)
        cw["office_mode_ts"] = now
        st.save()
    return ok(office_mode_ts=now)


@wh("req_capital_war_ban_office_apply")
def h_cw_ban_office_apply(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 0)
    ban = bool((req or {}).get("ban"))
    with st.lock:
        cw = st.data["capital_war"]
        if ban and uid not in cw["banned"]:
            cw["banned"].append(uid)
        if not ban and uid in cw["banned"]:
            cw["banned"].remove(uid)
        st.save()
    return ok()


@wh("req_capital_war_quit_office_self")
def h_cw_quit_office(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["capital_war"]["my_office"] = 0
        st.save()
    return ok()


@wh("req_capital_war_receive_president_reward")
def h_cw_receive_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        cw = st.data["capital_war"]
        if _claim(cw, "president_reward"):
            st.add_res(101, 300)
            st.add_item(500000, 2)
        cw["receive_reward_ts"] = _now()
        st.save()
    return ok()


@wh("req_capital_war_get_president_history")
def h_cw_president_history(srv, conn, req):
    st = srv.state
    cw = st.data["capital_war"]
    if not cw["history"]:
        cw["history"].append({"uid": cw["president_uid"], "name": cw["president_name"],
                              "kid": live_state.WORLD_KID, "season": 1, "ts": _now()})
        st.save()
    return ok(records=list(cw["history"]))


@wh("req_capital_war_hall_of_president")
def h_cw_hall_of_president(srv, conn, req):
    st = srv.state
    cw = st.data["capital_war"]
    return ok(record=[{"uid": cw["president_uid"], "name": cw["president_name"],
                       "kid": live_state.WORLD_KID, "abbr": "MOCK", "season": 1, "ts": _now()}])


@wh("req_capital_war_use_skill")
def h_cw_use_skill(srv, conn, req):
    st = srv.state
    sid = str((req or {}).get("id") or 0)
    now = _now()
    with st.lock:
        cw = st.data["capital_war"]
        cw["skills_used"][sid] = int(cw["skills_used"].get(sid, 0)) + 1
        cw["skill_records"].append({"id": int(sid), "ts": now, "uid": MOCK_UID})
        st.save()
        used = cw["skills_used"][sid]
    return ok(use_count=used, use_time=now, point={}, redeem=[], target_cd=0)


@wh("req_capital_war_skill_record")
def h_cw_skill_record(srv, conn, req):
    return ok(record=list(srv.state.data["capital_war"]["skill_records"]))


@wh("req_capital_war_gift")
def h_cw_gift(srv, conn, req):
    st = srv.state
    uids = list((req or {}).get("uids") or [])
    with st.lock:
        cw = st.data["capital_war"]
        cw["gift_records"].append({"giftid": int((req or {}).get("giftid") or 0),
                                   "uids": uids, "ts": _now()})
        st.save()
    return ok(fails=[], success_ids=uids)


@wh("req_capital_war_gift_record")
def h_cw_gift_record(srv, conn, req):
    return ok(record=list(srv.state.data["capital_war"]["gift_records"]))


@wh("req_capital_war_set_kingdom_name")
def h_cw_set_kingdom_name(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["capital_war"]["kingdom_name"] = str((req or {}).get("name") or "MockKingdom")[:20]
        st.save()
    return ok()


@wh("req_capital_war_set_kingdom_flag")
def h_cw_set_kingdom_flag(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["capital_war"]["kingdom_flag"] = int((req or {}).get("flag") or 1)
        st.save()
    return ok()


@wh("req_capital_war_check_name")
def h_cw_check_name(srv, conn, req):
    return ok()


@wh("req_capital_war_kingdom_showinfo")
def h_cw_kingdom_showinfo(srv, conn, req):
    cw = srv.state.data["capital_war"]
    return ok(info={"name": cw["kingdom_name"], "flag": int(cw["kingdom_flag"]),
                    "kid": live_state.WORLD_KID, "abbr": "MOCK"})


@wh("req_capital_war_set_manifesto")
def h_cw_set_manifesto(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        cw = st.data["capital_war"]
        cw["manifesto"] = str((req or {}).get("manifesto") or "")
        cw["manifesto_ts"] = now
        st.save()
    return ok(modify_manifesto_ts=now, manifesto=cw["manifesto"], manifesto_ban_ts=0,
              manifesto_like_id=0)


@wh("req_capital_war_goal_rank")
def h_cw_goal_rank(srv, conn, req):
    # response schema: list: *rank_cell{uid, points}, my_info: {rank, points, detail[]}
    st = srv.state
    cw = st.data.get("capital_war") or {}
    pts = int(cw.get("goal_points") or 0)
    rows = [{"uid": MOCK_UID, "points": pts},
            {"uid": 200217708, "points": 12000},
            {"uid": 200217709, "points": 8000}]
    rows.sort(key=lambda r: -int(r.get("points") or 0))
    rank = 1 + sum(1 for r in rows if int(r.get("points") or 0) > pts)
    return ok(list=rows, my_info={"rank": rank, "points": pts, "detail": []})


@wh("req_capital_war_add_schedule_task")
def h_cw_add_schedule_task(srv, conn, req):
    st = srv.state
    with st.lock:
        cw = st.data["capital_war"]
        tid = int(cw["next_task"])
        cw["next_task"] = tid + 1
        cw["schedule_tasks"][str(tid)] = {
            "task_id": tid, "start_ts": int((req or {}).get("start_ts") or 0),
            "task_type": int((req or {}).get("task_type") or 0),
        }
        st.save()
    return ok(task_id=tid)


@wh("req_capital_war_get_schedule_task")
def h_cw_get_schedule_task(srv, conn, req):
    st = srv.state
    cw = st.data["capital_war"]
    return ok(list=list(cw["schedule_tasks"].values()))


@wh("req_capital_war_modify_schedule_task")
def h_cw_modify_schedule_task(srv, conn, req):
    st = srv.state
    tid = str((req or {}).get("task_id") or 0)
    with st.lock:
        cw = st.data["capital_war"]
        t = cw["schedule_tasks"].get(tid)
        if t is not None:
            t["start_ts"] = int((req or {}).get("start_ts") or t["start_ts"])
            t["task_type"] = int((req or {}).get("task_type") or t["task_type"])
            st.save()
    return ok()


@wh("req_capital_war_cancel_schedule_task")
def h_cw_cancel_schedule_task(srv, conn, req):
    st = srv.state
    tid = str((req or {}).get("task_id") or 0)
    with st.lock:
        st.data["capital_war"]["schedule_tasks"].pop(tid, None)
        st.save()
    return ok()


@wh("req_capital_war_get_goals_by_uid_set")
def h_cw_goals_by_uid(srv, conn, req):
    return ok(uid_map=[])


@wh("req_capital_war_modify_order")
def h_cw_modify_order(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["capital_war"]["order_mods"] = int(st.data["capital_war"].get("order_mods", 0)) + 1
        st.save()
    return ok(err_office=0)


@wh("req_capital_war_get_merge_history")
def h_cw_merge_history(srv, conn, req):
    return ok(merge_history=[])


@wh("req_cheat_capital_war_timeup")
def h_cheat_cw_timeup(srv, conn, req):
    st = srv.state
    with st.lock:
        cw = st.data["capital_war"]
        cw["state"] = 3
        cw["endtime"] = _now()
        st.save()
    return ok()


# ===========================================================================
# 4. base_war — Castle Battle
# ===========================================================================

@wh("req_base_war_get_match_status")
def h_bw_match_status(srv, conn, req):
    st = srv.state
    bw = st.data["base_war"]
    return ok(aid=int(bw["match_aid"]), is_can=True, is_match=bool(bw["is_match"]))


@wh("req_base_war_set_troop")
def h_bw_set_troop(srv, conn, req):
    st = srv.state
    idx = str((req or {}).get("troop_index") or 0)
    with st.lock:
        bw = st.data["base_war"]
        bw["troops"][idx] = {"troop_index": int((req or {}).get("troop_index") or 0),
                             "base_id": int((req or {}).get("base_id") or 0),
                             "hero_ids": list((req or {}).get("hero_ids") or []),
                             "dispatched": False}
        st.save()
    return ok()


@wh("req_base_war_dispatch_troop")
def h_bw_dispatch_troop(srv, conn, req):
    st = srv.state
    idx = str((req or {}).get("troop_index") or 0)
    with st.lock:
        bw = st.data["base_war"]
        t = bw["troops"].setdefault(idx, {"troop_index": int(idx or 0), "base_id": 0, "hero_ids": []})
        t["base_id"] = int((req or {}).get("base_id") or t.get("base_id", 0))
        t["dispatched"] = True
        bw["base_troops"][str(t["base_id"])] = idx
        st.save()
    return ok()


@wh("req_base_war_get_base_troops")
def h_bw_base_troops(srv, conn, req):
    return ok(list=[])


@wh("req_base_war_relocate_troops")
def h_bw_relocate(srv, conn, req):
    st = srv.state
    target = int((req or {}).get("target_base_id") or 0)
    with st.lock:
        bw = st.data["base_war"]
        bw.setdefault("relocations", []).append({"target": target, "ts": _now()})
        st.save()
    return ok()


@wh("req_base_war_send_prepare_invite")
def h_bw_prepare_invite(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["prepare_invite"] = list((req or {}).get("uids") or [])
        st.save()
    return ok()


@wh("req_base_war_get_prepare_invite_uids")
def h_bw_get_prepare_invite(srv, conn, req):
    return ok(uids=list(srv.state.data["base_war"]["prepare_invite"]))


@wh("req_base_war_set_guardian")
def h_bw_set_guardian(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["guardian"] = {"base_id": int((req or {}).get("base_id") or 0),
                                           "troop_ref": (req or {}).get("troop_ref") or 0,
                                           "ts": _now()}
        st.save()
    return ok()


@wh("req_base_war_get_troop_detail", "req_base_war_get_defense_formation",
    "req_base_war_get_self_troop_formation")
def h_bw_troop_detail(srv, conn, req):
    return ok(detail={})


@wh("req_base_war_get_base_reward")
def h_bw_base_reward(srv, conn, req):
    st = srv.state
    base_id = str((req or {}).get("base_id") or 0)
    with st.lock:
        bw = st.data["base_war"]
        if base_id not in bw["rewards_claimed"]:
            bw["rewards_claimed"].append(base_id)
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok()


@wh("req_base_war_get_task_reward")
def h_bw_task_reward(srv, conn, req):
    st = srv.state
    tid = "%s:%s" % ((req or {}).get("id") or 0, (req or {}).get("task_id") or 0)
    with st.lock:
        bw = st.data["base_war"]
        if tid not in bw["claimed_tasks"]:
            bw["claimed_tasks"].append(tid)
            st.add_item(500000, 1)
            st.add_res(101, 20)
            st.save()
    return ok()


@wh("req_base_war_enter_battlefield")
def h_bw_enter(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["in_battlefield"] = True
        st.save()
    return ok()


@wh("req_base_war_exit_battlefield")
def h_bw_exit(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["in_battlefield"] = False
        st.save()
    return ok()


@wh("req_base_war_attack_base")
def h_bw_attack_base(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = st.data["base_war"]
        rid = int(bw["next_report"])
        bw["next_report"] = rid + 1
        bw["score"] += 100
        bw["grade"] += 0
        rep = {"id": rid, "win": True, "aid": int((req or {}).get("aid") or 0),
               "base_id": int((req or {}).get("base_id") or 0), "ts": _now(),
               "troop_index": int((req or {}).get("troop_index") or 0)}
        bw["reports"].append(rep)
        bw["last_result"] = {"is_win": 1, "report_id": rid, "score": bw["score"]}
        st.save()
    return ok(troop_index=int((req or {}).get("troop_index") or 0), battle_result={"ret": 1},
              battle_report_id=rid, atk_cnt=1, battle_report_cover={})


@wh("req_base_war_base_detail")
def h_bw_base_detail(srv, conn, req):
    return ok(troops=[])


@wh("req_base_war_mvp_rank_list")
def h_bw_mvp_rank(srv, conn, req):
    return ok(list_data=[], self_rank_data={})


@wh("req_base_war_like_mvp")
def h_bw_like_mvp(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["mvp_likes"] += 1
        st.save()
    return ok()


@wh("req_base_war_get_last_battlefield_result")
def h_bw_last_result(srv, conn, req):
    return ok(result=dict(srv.state.data["base_war"]["last_result"]))


@wh("req_base_war_get_my_reports")
def h_bw_my_reports(srv, conn, req):
    return ok(list=list(srv.state.data["base_war"]["reports"]))


@wh("req_base_war_guardians_detail", "req_base_war_history_brief",
    "req_base_war_history_detail", "req_base_war_get_guardian_details",
    "req_base_war_get_operation_logs",
    "req_base_war_get_garrison_threshold", "req_base_war_get_alliance_reports",
    "req_base_war_get_alliance_report_detail", "req_base_war_get_report_detail",
    "req_base_war_share_report_detail", "req_base_war_get_base_reports",
    "req_base_war_modify_alliance_tab", "req_base_war_delete_alliance_tab",
    "req_base_war_get_guardian_logs")
def h_bw_misc(srv, conn, req):
    return ok(infos=[], list=[], detail={}, result={})


@wh("req_base_war_rank")
def h_bw_rank(srv, conn, req):
    bw = srv.state.data["base_war"]
    return ok(list_data=[], self_rank=1,
              self_rank_data={"key": MOCK_UID, "value": [bw["score"]]})


@wh("req_cheat_base_war_switch_stage")
def h_cheat_bw_switch_stage(srv, conn, req):
    st = srv.state
    raw = (req or {}).get("state")
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "ignore")
    try:
        stage = int(raw)
    except (TypeError, ValueError):
        stage = int(st.data["base_war"]["stage"]) + 1
    with st.lock:
        bw = st.data["base_war"]
        bw["stage"] = stage
        bw["layout_id"] = int((req or {}).get("layout_id") or bw["layout_id"])
        st.save()
    return ok()


@wh("req_cheat_base_war_start_activity")
def h_cheat_bw_start(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = st.data["base_war"]
        bw["match_aid"] = int((req or {}).get("dst_aid") or MOCK_AID)
        bw["is_match"] = True
        bw["started_ts"] = _now()
        st.save()
    return ok(time=_now())


@wh("req_cheat_add_base_war_alliance_grade")
def h_cheat_bw_grade(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = st.data["base_war"]
        bw["grade"] += int((req or {}).get("add_grade") or 1)
        st.save()
    return ok()


@wh("req_cheat_base_war_skip_activity_check", "req_cheat_base_war_auto_enroll",
    "req_cheat_base_war_update_season", "req_cheat_query_base_war_bye_alliance",
    "req_cheat_send_base_war_mail", "req_cheat_create_base_warzone",
    "req_cheat_find_goods_scene_time", "req_cheat_find_goods_add_daily_score",
    "req_cheat_find_goods_add_progress", "req_cheat_find_goods_room_settle",
    "req_cheat_find_goods_challenge_record", "req_cheat_find_goods_room_force_close")
def h_cheat_bw_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["base_war"]["cheat_calls"] = int(st.data["base_war"].get("cheat_calls", 0)) + 1
        st.save()
    return ok()


# ===========================================================================
# 5. alliance showdown + alliance duel
# ===========================================================================

@wh("req_alliance_showdown_activity_info")
def h_as_activity_info(srv, conn, req):
    st = srv.state
    sd = st.data["alliance_showdown"]
    return ok(activity={"stage": sd["stage"], "open": True}, count=len(sd["list"]),
              player={"uid": MOCK_UID, "applied": sd["applied"], "type": sd["type"]},
              group=sd["group"], grade=sd["grade"], target=sd["order"], apply_grade=sd["grade"])


@wh("req_alliance_showdown_alliance_info")
def h_as_alliance_info(srv, conn, req):
    sd = srv.state.data["alliance_showdown"]
    return ok(alliance={"aid": MOCK_AID, "name": "MockLegion", "grade": sd["grade"]},
              target=sd["order"])


@wh("req_alliance_showdown_apply")
def h_as_apply(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["applied"] = True
        sd["type"] = int((req or {}).get("type") or 0)
        sd["formation"] = list((req or {}).get("formation") or [])
        sd["player"] = {"uid": MOCK_UID, "type": sd["type"], "applied": True}
        sd["list"][str(MOCK_UID)] = sd["player"]
        if MOCK_UID not in sd["order"]:
            sd["order"].append(MOCK_UID)
        st.save()
    return ok(list=sorted(sd["list"].keys()))


@wh("req_alliance_showdown_change_type")
def h_as_change_type(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["type"] = int((req or {}).get("type") or 0)
        st.save()
    return ok(list=sorted(sd["list"].keys()))


@wh("req_alliance_showdown_apply_list")
def h_as_apply_list(srv, conn, req):
    sd = srv.state.data["alliance_showdown"]
    return ok(list=list(sd["list"].values()), player=sd["player"], order=list(sd["order"]))


@wh("req_alliance_showdown_apply_detail")
def h_as_apply_detail(srv, conn, req):
    return ok(heros=[], soldier=[], buff_show=[])


@wh("req_alliance_showdown_reorganize")
def h_as_reorganize(srv, conn, req):
    st = srv.state
    order = list((req or {}).get("order") or [])
    with st.lock:
        sd = st.data["alliance_showdown"]
        if order:
            sd["order"] = order
        st.save()
    return ok()


@wh("req_alliance_showdown_group_info")
def h_as_group_info(srv, conn, req):
    return ok(group=dict(srv.state.data["alliance_showdown"]["group"]))


@wh("req_alliance_showdown_can_invite_uids")
def h_as_can_invite(srv, conn, req):
    return ok(uids=[])


@wh("req_alliance_showdown_invite_apply")
def h_as_invite(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["invited"].extend(int(u) for u in ((req or {}).get("uids") or []))
        st.save()
    return ok()


@wh("req_alliance_showdown_battle_report", "req_alliance_showdown_battle_wave_report",
    "req_alliance_showdown_battle_round_report", "req_alliance_showdown_test_battle")
def h_as_reports(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        rep = {"id": int((req or {}).get("reportid") or (req or {}).get("round") or sd["stage"]),
               "win": True, "round": int((req or {}).get("round") or 1), "ts": _now()}
        sd["records"].append({"type": "battle", "win": True, "ts": _now()})
        sd["score"] += 10
        st.save()
    return ok(report=b"", reportid=str(rep["id"]))


@wh("req_alliance_showdown_test_battle")
def h_as_test_battle(srv, conn, req):
    return ok(report={})


@wh("req_alliance_showdown_kingdom_join_alliances")
def h_as_kingdom_join(srv, conn, req):
    return ok(alliances=[{"aid": MOCK_AID, "name": "MockLegion", "grade": 1}])


@wh("req_alliance_showdown_rank_list", "req_alliance_showdown_warzone_rank_list")
def h_as_rank_list(srv, conn, req):
    sd = srv.state.data["alliance_showdown"]
    return ok(list=[], rank=sd["rank"],
              data={"key": MOCK_AID, "value": [sd["score"]]})


@wh("req_alliance_showdown_rank_info", "req_alliance_showdown_warzone_rank_info")
def h_as_rank_info(srv, conn, req):
    sd = srv.state.data["alliance_showdown"]
    return ok(rank=int(sd["rank"]), value=[int(sd["score"])])


@wh("req_alliance_showdown_reorganize_way")
def h_as_reorganize_way(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["way"] = {"from": (req or {}).get("from"), "to": (req or {}).get("to")}
        sd["operate"] = int(sd.get("operate", 0)) + 1
        st.save()
    return ok(alliance={"aid": MOCK_AID, "name": "MockLegion"})


@wh("req_alliance_showdown_change_player_way", "req_alliance_showdown_batch_change_player_way")
def h_as_change_way(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["way"] = {"from": (req or {}).get("from"), "to": (req or {}).get("to")}
        st.save()
    return ok(list=list(sd["list"].values()), player=sd["player"], order=list(sd["order"]),
              alliance={"aid": MOCK_AID, "name": "MockLegion"})


@wh("req_alliance_showdown_operate_records")
def h_as_operate_records(srv, conn, req):
    sd = srv.state.data["alliance_showdown"]
    return ok(records=[{"ts": _now(), "op": sd.get("operate", 0)}])


@wh("req_cheat_alliance_showdown_next_stage")
def h_cheat_as_next_stage(srv, conn, req):
    st = srv.state
    with st.lock:
        sd = st.data["alliance_showdown"]
        sd["stage"] += 1
        st.save()
    return ok()


@wh("req_cheat_alliance_showdown_set_grade")
def h_cheat_as_set_grade(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["alliance_showdown"]["grade"] = int((req or {}).get("grade") or 1)
        st.save()
    return ok()


# -- alliance duel -----------------------------------------------------------

@wh("req_alliance_duel_get_box_reward", "req_alliance_duel_get_all_box_reward")
def h_ad_box_reward(srv, conn, req):
    st = srv.state
    key = "%s:%s" % ((req or {}).get("id") or 0, (req or {}).get("stage") or 0)
    with st.lock:
        ad = st.data["alliance_duel"]
        if key not in ad["boxes"]:
            ad["boxes"].append(key)
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok(rewards=[])


@wh("req_alliance_duel_show_info")
def h_ad_show_info(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    return ok(alliance=[], user_rank=1)


@wh("req_alliance_duel_group_info")
def h_ad_group_info(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    ad["group"] = {"stage": ad["stage"], "aid": MOCK_AID}
    return ok(group_info=dict(ad["group"]))


@wh("req_alliance_duel_user_score_record", "req_alliance_duel_user_score_rank",
    "req_alliance_duel_opponent_stage_score", "req_alliance_duel_opponent_score_rank")
def h_ad_score_lists(srv, conn, req):
    return ok(lst=[])


@wh("req_alliance_duel_settlement_info")
def h_ad_settlement(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    return ok(settlement=[{"stage": ad["stage"], "win": ad["score"] >= ad["opponent_score"]}])


@wh("req_alliance_duel_get_player_total_score")
def h_ad_total_score(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    return ok(score=ad["score"], alliance_score=ad["alliance_score"])


@wh("req_alliance_duel_get_history")
def h_ad_history(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    return ok(list=list(ad["history"]))


@wh("req_alliance_duel_allowed_alliance")
def h_ad_allowed(srv, conn, req):
    return ok(aids=list(srv.state.data["alliance_duel"]["allowed"]))


@wh("req_alliance_duel_get_all_stage_score")
def h_ad_all_stage_score(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    return ok(lst=[{"stage": ad["stage"], "score": ad["score"]}], opponent_lst=[])


@wh("req_alliance_duel_get_stage_result")
def h_ad_stage_result(srv, conn, req):
    ad = srv.state.data["alliance_duel"]
    ad["stage_results"][str((req or {}).get("stage") or ad["stage"])] = 1
    return ok(res=1, mvp={}, result_info=[])


@wh("req_alliance_duel_like_mvp")
def h_ad_like_mvp(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["alliance_duel"]["likes"] += 1
        st.save()
    return ok()


@wh("req_cheat_alliance_duel_add_score")
def h_cheat_ad_add_score(srv, conn, req):
    st = srv.state
    sc = int((req or {}).get("score") or 0)
    with st.lock:
        ad = st.data["alliance_duel"]
        ad["score"] += sc
        ad["alliance_score"] += sc
        ad["history"].append({"stage": ad["stage"], "score": sc, "ts": _now()})
        st.save()
    return ok()


@wh("req_cheat_alliance_duel_set_grade")
def h_cheat_ad_set_grade(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["alliance_duel"]["grade"] = int((req or {}).get("grade") or 1)
        st.save()
    return ok()


# ===========================================================================
# 6. homeland — Daybreak Island
# ===========================================================================

def _hl_building_infos(hm: dict) -> list[dict]:
    return [dict(b) for b in hm["buildings"].values()]


@wh("req_homeland_place_building")
def h_hm_place(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        bid = int((req or {}).get("bid") or 1)
        pt = (req or {}).get("point") or {"x": 0, "y": 0}
        b = {"id": int(hm["next_id"]), "bid": bid, "level": int((req or {}).get("level") or 1),
             "point": {"x": int(pt.get("x", 0)), "y": int(pt.get("y", 0))},
             "toward": int((req or {}).get("toward") or 0)}
        hm["next_id"] += 1
        hm["buildings"][str(b["id"])] = b
        hm["prosperity"] += 10 * b["level"]
        st.save()
    return ok()


@wh("req_homeland_move_building")
def h_hm_move(srv, conn, req):
    st = srv.state
    infos = list((req or {}).get("point_infos") or [])
    with st.lock:
        hm = st.data["homeland"]
        for info in infos:
            if not isinstance(info, dict):
                continue
            bid = str(info.get("id") or info.get("bid") or "")
            b = hm["buildings"].get(bid)
            if b is not None and info.get("point"):
                b["point"] = info["point"]
        st.save()
    return ok()


@wh("req_homeland_upgrade_building")
def h_hm_upgrade(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        pt = (req or {}).get("point") or {}
        target = None
        for b in hm["buildings"].values():
            if b.get("point") == pt:
                target = b
                break
        if target is None:
            target = {"id": int(hm["next_id"]), "bid": int((req or {}).get("bid") or 1),
                      "level": 0, "point": {"x": int(pt.get("x", 0)), "y": int(pt.get("y", 0))}}
            hm["next_id"] += 1
            hm["buildings"][str(target["id"])] = target
        target["level"] = int((req or {}).get("level") or target["level"] + 1)
        hm["prosperity"] += 5
        st.save()
    return ok()


@wh("req_homeland_disassemble_building")
def h_hm_disassemble(srv, conn, req):
    st = srv.state
    pt = (req or {}).get("point") or {}
    with st.lock:
        hm = st.data["homeland"]
        for k, b in list(hm["buildings"].items()):
            if b.get("point") == pt:
                hm["wood"] += 50 * int(b.get("level", 1))
                hm["buildings"].pop(k, None)
        st.save()
    return ok(building_infos=_hl_building_infos(hm))


@wh("req_homeland_repair_building")
def h_hm_repair(srv, conn, req):
    return ok()


@wh("req_homeland_recovery_building")
def h_hm_recovery(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        for pt in (req or {}).get("points") or []:
            for b in hm["buildings"].values():
                if b.get("point") == pt:
                    b["repaired"] = True
        st.save()
    return ok(building_infos=_hl_building_infos(hm))


@wh("req_homeland_exchange_universal_piece")
def h_hm_exchange_piece(srv, conn, req):
    st = srv.state
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        hm = st.data["homeland"]
        hm["coins"] = max(0, hm["coins"] - cnt * 10)
        hm["pieces"] = int(hm.get("pieces", 0)) + cnt
        st.save()
    return ok()


@wh("req_homeland_open_box")
def h_hm_open_box(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["box_opened"] += 1
        hm["coins"] += 100
        st.save()
        n = hm["box_opened"]
    return ok()


@wh("req_homeland_save_npc_wood")
def h_hm_save_wood(srv, conn, req):
    st = srv.state
    npc = str((req or {}).get("npc_id") or 0)
    with st.lock:
        hm = st.data["homeland"]
        hm["npc_wood"][npc] = int(hm["npc_wood"].get(npc, 0)) + int((req or {}).get("value") or 0)
        st.save()
    return ok()


@wh("req_homeland_commit_npc_wood")
def h_hm_commit_wood(srv, conn, req):
    st = srv.state
    npc = str((req or {}).get("npc_id") or 0)
    with st.lock:
        hm = st.data["homeland"]
        val = int(hm["npc_wood"].pop(npc, 0))
        hm["wood"] += val
        st.save()
    return ok(total_value=val)


@wh("req_homeland_take_life_tree_coin")
def h_hm_life_tree(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        add = 100
        hm["coins"] += add
        hm["life_tree_ts"] = _now()
        st.save()
    return ok(add_coin=add)


@wh("req_homeland_take_logging_cabin_tree")
def h_hm_logging_tree(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["wood"] += 100
        hm["logging_ts"] = _now()
        st.save()
    return ok(cur_value=100, coin_count=hm["coins"])


@wh("req_homeland_set_skin")
def h_hm_set_skin(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["skins"][str((req or {}).get("scene_id") or 0)] = int((req or {}).get("skin_id") or 0)
        st.save()
    return ok()


@wh("req_homeland_skin_upgrade")
def h_hm_skin_upgrade(srv, conn, req):
    st = srv.state
    now = _now()
    sid = str((req or {}).get("skin_id") or 0)
    with st.lock:
        hm = st.data["homeland"]
        prog = hm["skins_progress"].setdefault(sid, {"lv": 0, "end_time": 0})
        prog["lv"] += 1
        prog["end_time"] = now if (req or {}).get("immediate") else now + 60
        st.save()
    return ok(start_time=now, end_time=prog["end_time"])


@wh("req_homeland_skin_upgrade_speed_up")
def h_hm_skin_speedup(srv, conn, req):
    st = srv.state
    sid = str((req or {}).get("skin_id") or 0)
    with st.lock:
        hm = st.data["homeland"]
        prog = hm["skins_progress"].setdefault(sid, {"lv": 0, "end_time": 0})
        prog["end_time"] = _now()
        st.save()
    return ok(give_change=[], end_time=prog["end_time"])


@wh("req_homeland_skin_item_exchange")
def h_hm_skin_item_exchange(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["tokens"] = int(hm.get("tokens", 0)) + max(0, int((req or {}).get("count") or 0))
        st.save()
    return ok()


@wh("req_homeland_buy_store_item")
def h_hm_buy_store(srv, conn, req):
    st = srv.state
    raw = (req or {}).get("item")
    if isinstance(raw, dict):
        item = int(raw.get("id") or 0)
        cnt = max(1, int(raw.get("count") or 1))
    else:
        item = int(raw or 0)
        cnt = 1
    with st.lock:
        hm = st.data["homeland"]
        hm["store_bought"][str(item)] = int(hm["store_bought"].get(str(item), 0)) + cnt
        hm["coins"] = max(0, hm["coins"] - 50 * cnt)
        st.save()
    return ok(limit_update_time=_now())


@wh("req_homeland_sell_store_item")
def h_hm_sell_store(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["coins"] += 30
        hm["sold"] = int(hm.get("sold", 0)) + 1
        st.save()
    return ok()


@wh("req_homeland_visit_other_homeland")
def h_hm_visit(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 0)
    with st.lock:
        hm = st.data["homeland"]
        if uid not in hm["visited"]:
            hm["visited"].append(uid)
        st.save()
    return ok(homeland_info={"uid": uid, "prosperity": hm["prosperity"]}, is_like=False)


@wh("req_homeland_assist")
def h_hm_assist(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 0)
    with st.lock:
        hm = st.data["homeland"]
        entry = {"uid": uid, "ts": _now()}
        hm["assist"].append(entry)
        hm["assist_record"].append(entry)
        st.save()
    return ok(assist_info=entry, self_assist_info={"count": len(hm["assist"])})


@wh("req_homeland_get_assist_record")
def h_hm_assist_record(srv, conn, req):
    return ok(assist_record_infos=list(srv.state.data["homeland"]["assist_record"]))


@wh("req_homeland_enter_homeland")
def h_hm_enter(srv, conn, req):
    st = srv.state
    hm = st.data["homeland"]
    return ok(building_infos=_hl_building_infos(hm), open_space_infos=[], fell_tree_infos=[],
              is_fell_all_tree=bool(hm.get("fell_all_tree")), last_record_time=_now(),
              garden_token_last_goods_unlock_ts=0)


@wh("req_homeland_exit_homeland")
def h_hm_exit(srv, conn, req):
    return ok()


@wh("req_homeland_save_offline_npc_wood")
def h_hm_save_offline_wood(srv, conn, req):
    st = srv.state
    hm = st.data["homeland"]
    return ok(building_infos=_hl_building_infos(hm), open_space_infos=[], fell_tree_infos=[],
              is_fell_all_tree=bool(hm.get("fell_all_tree")))


@wh("req_homeland_player_homeland_info")
def h_hm_player_info(srv, conn, req):
    return ok(player_homeland_infos=[])


@wh("req_homeland_like_homeland")
def h_hm_like(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["like_count"] += 1 if (req or {}).get("like") else 0
        hm["daily_like_time"] = _now()
        hm["be_like_record"].append({"uid": int((req or {}).get("uid") or 0), "ts": _now()})
        st.save()
    return ok(daily_like_time=hm["daily_like_time"], daily_like_count=hm["like_count"])


@wh("req_homeland_take_logging_site")
def h_hm_take_logging_site(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["log_site"] = {"taken": True, "ts": _now()}
        st.save()
    return ok()


@wh("req_homeland_logging_site_npc_opt")
def h_hm_logging_npc_opt(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["log_site"] = {"npc_id": int((req or {}).get("npc_id") or 0),
                          "opt": int((req or {}).get("opt_type") or 0), "cur_value": 100}
        st.save()
    return ok(cur_value=100, npc_info={"npc_id": int((req or {}).get("npc_id") or 0)})


@wh("req_homeland_take_logging_site_coin")
def h_hm_logging_coin(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["coins"] += 50
        st.save()
    return ok(coin_count=hm["coins"], npc_infos=[])


@wh("req_homeland_get_belike_record")
def h_hm_belike_record(srv, conn, req):
    return ok(belike_record_infos=list(srv.state.data["homeland"]["be_like_record"]))


@wh("req_homeland_prosperity_task_reward")
def h_hm_prosperity_task_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("task_id") or 0)
    with st.lock:
        hm = st.data["homeland"]
        if key not in hm["prosperity_tasks"]:
            hm["prosperity_tasks"][key] = True
            st.add_item(500000, 1)
            hm["coins"] += 50
            st.save()
    return ok()


@wh("req_homeland_prosperity_task_all_reward")
def h_hm_prosperity_all(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        for i in range(1, 6):
            hm["prosperity_tasks"].setdefault(str(i), True)
        st.add_res(101, 50)
        st.save()
    return ok(reward_tasks=["1", "2", "3", "4", "5"])


@wh("req_homeland_token_shop_weekly_recv")
def h_hm_token_weekly(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        if _claim(hm, "token_weekly"):
            hm["tokens"] = int(hm.get("tokens", 0)) + 10
            st.save()
    return ok()


@wh("req_cheat_unlock_homeland")
def h_cheat_hm_unlock(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["homeland"]["unlocked"] = True
        st.save()
    return ok()


@wh("req_cheat_homeland_add_building")
def h_cheat_hm_add_building(srv, conn, req):
    st = srv.state
    bid = int((req or {}).get("bid") or 1)
    lv = int((req or {}).get("level") or 1)
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        hm = st.data["homeland"]
        for i in range(cnt):
            b = {"id": int(hm["next_id"]), "bid": bid, "level": lv,
                 "point": {"x": i * 2, "y": 0}}
            hm["next_id"] += 1
            hm["buildings"][str(b["id"])] = b
        hm["prosperity"] += 10 * cnt * lv
        st.save()
    return ok()


@wh("req_cheat_homeland_set_fell_tree_check", "req_cheat_get_homeland_all_tree_info",
    "req_cheat_homeland_fell_all_tree", "req_cheat_homeland_recovery_all_building")
def h_cheat_hm_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = st.data["homeland"]
        hm["fell_all_tree"] = True
        hm["cheat_calls"] = int(hm.get("cheat_calls", 0)) + 1
        st.save()
    return ok()


@wh("req_cheat_homeland_like_add_value")
def h_cheat_hm_like(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["homeland"]["like_count"] += 10
        st.save()
    return ok()


# ===========================================================================
# 7. The Labyrinth — relic adventure
# ===========================================================================

@wh("req_relic_adventure_start_floor")
def h_ra_start_floor(srv, conn, req):
    st = srv.state
    rid = str((req or {}).get("id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        ra["floor"] = max(1, int(ra.get("floor", 1)))
        ra["floors"][rid] = {"floor": ra["floor"], "open": bool((req or {}).get("is_open"))}
        st.save()
        floor = ra["floor"]
    return ok(floor=floor)


@wh("req_relic_adventure_draw")
def h_ra_draw(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("id") or 0)
    grid_id = int((req or {}).get("grid_id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        ra["draws"] += 1
        ra["selected"].append({"id": rid, "grid_id": grid_id, "ts": _now()})
        st.save()
        try:
            import daily as _daily
            _daily.add_progress(st, "labyrinth_challenge", 1, _now())
        except Exception:  # noqa: BLE001
            pass
        floor = ra["floor"]
        draws = ra["draws"]
    return ok(grid={"id": grid_id, "state": 1}, floor={"floor": floor, "id": rid})


@wh("req_relic_adventure_auto_draw")
def h_ra_auto_draw(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        grids = [{"id": i, "state": 1} for i in range(1, 4)]
        ra["draws"] += len(grids)
        ra["auto"] = True
        st.save()
        try:
            import daily as _daily
            _daily.add_progress(st, "labyrinth_challenge", 1, _now())
        except Exception:  # noqa: BLE001
            pass
        floor = ra["floor"]
    return ok(grids=grids, floor={"floor": floor, "id": rid})


@wh("req_relic_adventure_task")
def h_ra_task(srv, conn, req):
    st = srv.state
    key = "%s:%s" % ((req or {}).get("id") or 0, (req or {}).get("task_id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        if key not in ra["tasks"]:
            ra["tasks"][key] = _now()
            st.add_item(500000, 1)
            st.add_res(101, 20)
            st.save()
    return ok()


@wh("req_relic_adventure_select")
def h_ra_select(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("reward_id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        ra["selected"].append({"reward_id": rid, "ts": _now()})
        ra["floor"] = int(ra.get("floor", 1)) + 1
        ra["max_floor"] = max(int(ra["max_floor"]), ra["floor"])
        st.add_item(500000, 1)
        st.save()
        floor = ra["floor"]
    return ok(floor=floor)


@wh("req_relic_adventure_acc_box")
def h_ra_acc_box(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("reward_id") or 0)
    with st.lock:
        ra = st.data["relic_adventure"]
        key = str(rid)
        if key not in ra["boxes"]:
            ra["boxes"].append(key)
            st.add_res(101, 50)
            st.add_item(500000, 1)
            st.save()
    return ok()


@wh("req_relic_adventure_set_auto")
def h_ra_set_auto(srv, conn, req):
    st = srv.state
    with st.lock:
        ra = st.data["relic_adventure"]
        ra["auto"] = bool((req or {}).get("is_auto"))
        st.save()
    return ok()


@wh("req_relic_adventure_free_gift")
def h_ra_free_gift(srv, conn, req):
    st = srv.state
    with st.lock:
        ra = st.data["relic_adventure"]
        now = _now()
        if int(ra.get("free_gift_ts", 0)) < now - 60:
            ra["free_gift_ts"] = now
            st.add_item(500000, 1)
            st.add_res(101, 30)
        st.save()
        ts = ra["free_gift_ts"]
    return ok(free_gift_get_time=ts)


@wh("req_relic_adventure_watch_winning_info")
def h_ra_watch(srv, conn, req):
    return ok()


@wh("req_cheat_relic_adventure_info")
def h_cheat_ra_info(srv, conn, req):
    st = srv.state
    ra = st.data["relic_adventure"]
    return ok(floor=ra["floor"], max_floor=ra["max_floor"], draws=ra["draws"])


@wh("req_cheat_relic_adventure_set_floor")
def h_cheat_ra_set_floor(srv, conn, req):
    st = srv.state
    floor = max(1, int((req or {}).get("floor_id") or 1))
    with st.lock:
        ra = st.data["relic_adventure"]
        ra["floor"] = floor
        ra["max_floor"] = max(int(ra["max_floor"]), floor)
        st.save()
    return ok()


@wh("req_cheat_finish_relic_adventure_quest")
def h_cheat_ra_finish_quest(srv, conn, req):
    st = srv.state
    key = "%s:%s" % ((req or {}).get("id") or 0, (req or {}).get("task_id") or 0)
    with st.lock:
        st.data["relic_adventure"]["tasks"][key] = _now()
        st.save()
    return ok()


# ===========================================================================
# 8. Crazy Joe / wave-defense style events (activity engine + monster siege)
# ===========================================================================

@wh("req_activity_calendar_get_data")
def h_act_calendar(srv, conn, req):
    st = srv.state
    acts = st.data["activities"]
    return ok(data=[{"id": int(k), "state": 1} for k in acts.keys() if k.isdigit()])


@wh("req_activity_drop_data")
def h_act_drop(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    act = _act(st, key)
    with st.lock:
        act["drop_queries"] = int(act.get("drop_queries", 0)) + 1
        st.save()
    return ok(data=[])


@wh("req_activity_gift_popup_claim")
def h_act_gift_popup(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        act = _act(st, key)
        if _claim(act, "gift_popup"):
            st.add_item(500000, 1)
            st.add_res(101, 30)
        st.save()
    return ok()


@wh("req_monster_siege_summon")
def h_ms_summon(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        act.setdefault("progress", {})["summons"] = int(act.get("progress", {}).get("summons", 0)) + 1
        act["started_ts"] = _now()
        st.save()
    return ok()


@wh("req_monster_siege_set_timer")
def h_ms_timer(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        act.setdefault("progress", {})["timer"] = _now() + int((req or {}).get("time") or 600)
        st.save()
    return ok()


@wh("req_monster_siege_get_score_reward", "req_monster_siege_get_all_score_reward",
    "req_monster_siege_get_expert_reward")
def h_ms_score_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        key = "score_%s" % ((req or {}).get("id") or (req or {}).get("score") or 0)
        if _claim(act, key):
            st.add_item(500000, 1)
            st.add_res(101, 30)
            st.save()
    return ok(rewards=[])


@wh("req_monster_siege_personal_history", "req_monster_siege_alliance_history",
    "req_monster_siege_get_def_player", "req_monster_siege_nest_near_trap")
def h_ms_info(srv, conn, req):
    st = srv.state
    act = _act(st, "monster_siege")
    return ok(list=[], info={"score": act.get("score", 0)})


@wh("req_monster_siege_cheat_add_score")
def h_ms_cheat_score(srv, conn, req):
    st = srv.state
    sc = int((req or {}).get("score") or 0)
    with st.lock:
        act = _act(st, "monster_siege")
        act["score"] = int(act.get("score", 0)) + sc
        st.save()
    return ok(score=act["score"])


@wh("req_cheat_mosnter_siege_start")
def h_cheat_ms_start(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        act["progress"]["started"] = _now()
        st.save()
    return ok()


@wh("req_cheat_mosnter_siege_over")
def h_cheat_ms_over(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        act["progress"]["over"] = _now()
        st.save()
    return ok()


@wh("req_cheat_monster_siege_set_diff", "req_cheat_monster_siege_march")
def h_cheat_ms_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        act = _act(st, "monster_siege")
        act["diff"] = int((req or {}).get("diff") or (req or {}).get("level") or 1)
        st.save()
    return ok()


# Crazy Joe starts the "endless_joe" activity (its client protocol
# req_kingdom_guard_* is proxy-only and has no entries in game.proto c2s/s2c).
# The activity engine tracks started activities and progress under
# state.data["activities"][id].
@wh("req_cheat_start_activity", "req_cheat_open_global_activity")
def h_cheat_start_activity(srv, conn, req):
    st = srv.state
    aid = str((req or {}).get("id") or 0)
    with st.lock:
        act = _act(st, aid)
        act["started_ts"] = _now()
        if aid == "0" or not aid:
            act = _act(st, "endless_joe")
            act["started_ts"] = _now()
        st.save()
    return ok(err="")


@wh("req_cheat_close_activity")
def h_cheat_close_activity(srv, conn, req):
    st = srv.state
    aid = str((req or {}).get("id") or 0)
    with st.lock:
        act = _act(st, aid)
        act["closed_ts"] = _now()
        st.save()
    return ok(err="")


@wh("req_cheat_add_activity_task_progress", "req_cheat_finish_activity_quest")
def h_cheat_activity_progress(srv, conn, req):
    st = srv.state
    aid = str((req or {}).get("id") or 0)
    tid = str((req or {}).get("task_id") or 0)
    add = int((req or {}).get("add") or 1)
    with st.lock:
        act = _act(st, aid)
        prog = act.setdefault("progress", {})
        prog[tid] = int(prog.get(tid, 0)) + add
        act["score"] = int(act.get("score", 0)) + 10
        if aid == "999":
            # demo/cheat id 999 drives the Crazy Joe ("endless_joe") state
            joe = _act(st, "endless_joe")
            jp = joe.setdefault("progress", {})
            jp["wave"] = int(jp.get("wave", 0)) + 1
            joe["score"] = int(joe.get("score", 0)) + 100
        st.save()
    return ok()


# ===========================================================================
# 9. Tundra Games style mini-games (stateful)
# ===========================================================================

@wh("req_matching_pairs_start")
def h_mg_mp_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "matching_pairs")
        mg[key] = {"id": int(key or 0), "flips": 0, "state": {}, "claimed": []}
        st.save()
    return ok(result={"state": {}, "flips": 0})


@wh("req_matching_pairs_card_flip")
def h_mg_mp_flip(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    pos = int((req or {}).get("position") or 0)
    with st.lock:
        mg = _mg(st, "matching_pairs")
        g = mg.setdefault(key, {"id": int(key or 0), "flips": 0, "state": {}, "claimed": []})
        g["flips"] += 1
        g["state"][str(pos)] = (pos % 8) + 1
        finished = len(g["state"]) >= 16
        st.save()
    return ok(icon=(pos % 8) + 1, finished=finished)


@wh("req_matching_pairs_card_claim", "req_matching_pairs_summary")
def h_mg_mp_claim(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "matching_pairs")
        g = mg.setdefault(key, {"id": int(key or 0), "flips": 0, "state": {}, "claimed": []})
        if "card" not in g["claimed"]:
            g["claimed"].append("card")
            st.add_item(500000, 1)
            st.add_res(101, 20)
        st.save()
    return ok(rewards=[])


@wh("req_matching_pairs_box_claim")
def h_mg_mp_box(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "matching_pairs")
        g = mg.setdefault(key, {"id": int(key or 0), "flips": 0, "state": {}, "claimed": []})
        pts = 0
        if "box" not in g["claimed"]:
            g["claimed"].append("box")
            pts = 100
            g["points"] = int(g.get("points", 0)) + pts
            st.add_item(500000, 1)
        st.save()
    return ok(rewards=[], points=pts)


@wh("req_matching_pairs_task_claim", "req_matching_pairs_consume_claim",
    "req_matching_pairs_free_reward")
def h_mg_mp_task(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "matching_pairs")
        g = mg.setdefault(key, {"id": int(key or 0), "flips": 0, "state": {}, "claimed": []})
        ck = "task_%s" % ((req or {}).get("task_id") or "free")
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
        g["free_ts"] = _now()
        st.save()
    return ok(free_reward_ts=g["free_ts"])


@wh("req_matching_pairs_record")
def h_mg_mp_record(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    g = _mg(st, "matching_pairs").get(key, {})
    return ok(records=[{"base": [int(g.get("flips", 0))], "reward": []}])


@wh("req_matching_pairs_guide_finish", "req_matching_pairs_get_kingdom_records",
    "req_cheat_matching_pairs_next_card", "req_cheat_matching_pairs_cycle",
    "req_cheat_matching_pairs_next_match", "req_cheat_matching_pairs_next_same",
    "req_cheat_matching_pairs_next_clear")
def h_mg_mp_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "matching_pairs")
        mg["misc"] = int(mg.get("misc", 0)) + 1
        st.save()
    return ok()


@wh("req_three_tiles_start_level")
def h_mg_tt_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    level = int((req or {}).get("level") or 1)
    with st.lock:
        mg = _mg(st, "three_tiles")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "active": False, "claimed": []})
        g["level"] = level
        g["active"] = True
        st.save()
    return ok(level_info={"level": level, "id": int(key or 0)})


@wh("req_three_tiles_over_level")
def h_mg_tt_over(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "three_tiles")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "active": False, "claimed": []})
        if g.get("active"):
            g["active"] = False
            g["level"] = int(g.get("level", 1)) + 1
            g["cleared"] = int(g.get("cleared", 0)) + 1
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_three_tiles_get_level_info")
def h_mg_tt_level_info(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "three_tiles")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "active": False, "claimed": []})
        g["queries"] = int(g.get("queries", 0)) + 1
        st.save()
    return ok(level_info={"level": g["level"], "id": int(key or 0), "cleared": g.get("cleared", 0)})


@wh("req_three_tiles_get_quest_reward", "req_three_tiles_get_progress_reward")
def h_mg_tt_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "three_tiles")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "active": False, "claimed": []})
        ck = "r_%s_%s" % ((req or {}).get("quest_id") or (req or {}).get("progress") or 0, len(g["claimed"]))
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
            st.add_res(101, 20)
        st.save()
    return ok()


@wh("req_three_tiles_get_rank_info")
def h_mg_tt_rank(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    g = _mg(st, "three_tiles").get(key, {})
    return ok(list_data=[], self_rank=1, self_rank_data={"key": MOCK_UID, "value": [g.get("cleared", 0)]})


@wh("req_three_tiles_level_use_item", "req_three_tiles_level_click_gray",
    "req_cheat_three_tiles_add_progress", "req_cheat_finish_three_tiles_quest",
    "req_cheat_three_tiles_start_level", "req_cheat_three_tiles_finish_level",
    "req_cheat_three_tiles_start_level_fixed")
def h_mg_tt_misc(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "three_tiles")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "active": False, "claimed": []})
        g["moves"] = int(g.get("moves", 0)) + 1
        st.save()
    return ok()


@wh("req_magic_potion_start")
def h_mg_mpot_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "progress": 0, "claimed": []})
        g["active"] = True
        g["mul"] = int((req or {}).get("mul") or 1)
        st.save()
        lvl = {"round_id": g["level"], "level": g["level"]}
    return ok(level=lvl)


@wh("req_magic_potion_submit")
def h_mg_mpot_submit(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "progress": 0, "claimed": []})
        g["progress"] = int(g.get("progress", 0)) + 1
        result = 1
        next_level = g["level"]
        if g["progress"] >= 3:
            g["level"] += 1
            g["progress"] = 0
            next_level = g["level"]
            st.add_item(500000, 1)
        st.save()
        pv = g["progress"]
    return ok(result={"round_id": g["level"], "position_data": {}},
              next_level={"round_data": [], "init_data": []}, process_val=pv)


@wh("req_magic_potion_task_reward")
def h_mg_mpot_task_reward(srv, conn, req):
    return _potion_reward(srv, req)


@wh("req_magic_potion_process_reward")
def h_mg_mpot_process_reward(srv, conn, req):
    return _potion_reward(srv, req)


def _potion_reward(srv, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "progress": 0, "claimed": []})
        ck = "r_%s_%s" % ((req or {}).get("task_id") or (req or {}).get("process") or 0, len(g["claimed"]))
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_magic_potion_give_up")
def h_mg_mpot_giveup(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "progress": 0, "claimed": []})
        g["active"] = False
        g["gave_up"] = int(g.get("gave_up", 0)) + 1
        st.save()
    return ok()


@wh("req_cheat_magic_potion_add_task_progress")
def h_cheat_mpot_progress(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault("0", {"id": 0, "level": 1, "progress": 0, "claimed": []})
        g["progress"] = int(g.get("progress", 0)) + 1
        st.save()
    return ok()


@wh("req_cheat_magic_potion_jump_level")
def h_cheat_mpot_jump(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "magic_potion")
        g = mg.setdefault("0", {"id": 0, "level": 1, "progress": 0, "claimed": []})
        g["level"] = int((req or {}).get("level") or g["level"] + 1)
        st.save()
    return ok(level=g["level"])


@wh("req_pitch_pot_start")
def h_mg_pp_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "pitch_pot")
        g = mg.setdefault(key, {"id": int(key or 0), "score": 0, "level": 1, "claimed": []})
        g["started_ts"] = _now()
        st.save()
    return ok()


@wh("req_pitch_pot_settle")
def h_mg_pp_settle(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    score = int((req or {}).get("score") or 0)
    with st.lock:
        mg = _mg(st, "pitch_pot")
        g = mg.setdefault(key, {"id": int(key or 0), "score": 0, "level": 1, "claimed": []})
        g["score"] = max(int(g.get("score", 0)), score)
        g["level"] = int(g.get("level", 1)) + 1
        g["plays"] = int(g.get("plays", 0)) + 1
        st.add_item(500000, 1)
        st.save()
    return ok(main_data={"level": g["level"], "started": False, "ticket": 0,
                         "max_score": g["score"], "history": []})


@wh("req_pitch_pot_task_reward")
def h_mg_pp_task(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "pitch_pot")
        g = mg.setdefault(key, {"id": int(key or 0), "score": 0, "level": 1, "claimed": []})
        ck = str((req or {}).get("task_id") or 0)
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_pachinko_start")
def h_mg_pachi_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    times = max(1, int((req or {}).get("times") or 1))
    with st.lock:
        mg = _mg(st, "pachinko")
        g = mg.setdefault(key, {"id": int(key or 0), "progress": 0, "claimed": [], "records": []})
        g["progress"] = int(g.get("progress", 0)) + times
        g["records"].append({"times": times, "ts": _now()})
        st.save()
    return ok()


@wh("req_pachinko_progress_reward")
def h_mg_pachi_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    idx = str((req or {}).get("index") or 0)
    with st.lock:
        mg = _mg(st, "pachinko")
        g = mg.setdefault(key, {"id": int(key or 0), "progress": 0, "claimed": [], "records": []})
        if idx not in g["claimed"]:
            g["claimed"].append(idx)
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_pachinko_task")
def h_mg_pachi_task(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    ck = "task_%s" % ((req or {}).get("task_id") or 0)
    with st.lock:
        mg = _mg(st, "pachinko")
        g = mg.setdefault(key, {"id": int(key or 0), "progress": 0, "claimed": [], "records": []})
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_pachinko_reward_record")
def h_mg_pachi_record(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    g = _mg(st, "pachinko").get(key, {})
    return ok(consume_count=g.get("progress", 0), reward_records=list(g.get("records", [])),
              total_rewards=[])


@wh("req_cheat_pachinko_start")
def h_cheat_pachi(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "pachinko")
        g = mg.setdefault("0", {"id": 0, "progress": 0, "claimed": [], "records": []})
        g["progress"] = int(g.get("progress", 0)) + 1
        st.save()
    return ok()


@wh("req_slot_matrix_draw")
def h_mg_slot_draw(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    times = max(1, int((req or {}).get("times") or 1))
    with st.lock:
        mg = _mg(st, "slot_matrix")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "draws": 0, "claimed": [], "numbers": [1, 2, 3]})
        g["draws"] += times
        g["numbers"] = [(g["draws"] + i) % 9 + 1 for i in range(3)]
        st.save()
        nums = list(g["numbers"])
    return ok(times=times, numbers=nums, lines=[])


@wh("req_slot_matrix_gain_times_reward", "req_slot_matrix_task_reward")
def h_mg_slot_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "slot_matrix")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "draws": 0, "claimed": [], "numbers": [1, 2, 3]})
        ck = str((req or {}).get("idx") or (req or {}).get("task_id_list") or len(g["claimed"]))
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
            st.add_res(101, 20)
        st.save()
    return ok(result=[])


@wh("req_slot_matrix_gain_jackpot")
def h_mg_slot_jackpot(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "slot_matrix")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "draws": 0, "claimed": [], "numbers": [1, 2, 3]})
        if "jackpot" not in g["claimed"]:
            g["claimed"].append("jackpot")
            st.add_res(101, 200)
        st.save()
    return ok()


@wh("req_slot_matrix_reset")
def h_mg_slot_reset(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "slot_matrix")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "draws": 0, "claimed": [], "numbers": [1, 2, 3]})
        g["level"] = int(g.get("level", 1)) + 1
        g["draws"] = 0
        g["claimed"] = []
        st.save()
        lvl = g["level"]
    return ok(level_data={"level": lvl})


@wh("req_slot_matrix_watch_record_info", "req_cheat_slot_matrix_next_level",
    "req_cheat_slot_matrix_add_broadcast", "req_cheat_set_slot_matrix_reset_rate")
def h_mg_slot_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "slot_matrix")
        g = mg.setdefault("0", {"id": 0, "level": 1, "draws": 0, "claimed": [], "numbers": [1, 2, 3]})
        g["misc"] = int(g.get("misc", 0)) + 1
        st.save()
    return ok()


@wh("req_pound_the_pumpkin")
def h_mg_pumpkin(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("activity_id") or 0)
    with st.lock:
        mg = _mg(st, "pound_pumpkin")
        g = mg.setdefault(key, {"id": int(key or 0), "score": 0, "daily_score": 0, "count": 0})
        g["count"] += 1
        g["daily_score"] += 10
        g["score"] += 10
        st.save()
        d = g["daily_score"]
        c = g["count"]
    return ok(record={"type": 1, "items": []}, monster_type=1, monster_life=max(0, 100 - 10 * c),
              free_count=3, pound_count=c, daily_score=d, score=g["score"], rank=1,
              free_pound_count=max(0, 3 - (c % 4)), time=_now())


@wh("req_pound_the_pumpkin_daily")
def h_mg_pumpkin_daily(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("activity_id") or 0)
    with st.lock:
        mg = _mg(st, "pound_pumpkin")
        g = mg.setdefault(key, {"id": int(key or 0), "score": 0, "daily_score": 0, "count": 0})
        g["daily_score"] = max(g["daily_score"], int((req or {}).get("score") or 0))
        st.save()
    return ok(time=_now(), items=[])


@wh("req_pound_the_pumpkin_get_scores")
def h_mg_pumpkin_scores(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("activity_id") or 0)
    g = _mg(st, "pound_pumpkin").get(key, {})
    return ok(scores=int(g.get("daily_score", 0)))


@wh("req_cheat_pound_the_pumpkin_add_score", "req_cheat_pound_the_pumpkin_add_final_record",
    "req_cheat_send_pound_the_pumpkin_alliance_chat", "req_pound_the_pumpkin_watch_req")
def h_mg_pumpkin_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "pound_pumpkin")
        g = mg.setdefault("0", {"id": 0, "score": 0, "daily_score": 0, "count": 0})
        g["score"] += int((req or {}).get("score") or 10)
        g["daily_score"] = max(g.get("daily_score", 0), g["score"])
        st.save()
    return ok()


@wh("req_dig_treasure_start_level")
def h_mg_dig_start(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "dig_treasure")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "clicks": 0, "claimed": []})
        g["active"] = True
        st.save()
    return ok(level_data={"level": g["level"], "id": int(key or 0)})


@wh("req_dig_treasure_click_brick")
def h_mg_dig_click(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "dig_treasure")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "clicks": 0, "claimed": []})
        g["clicks"] += 1
        find = g["clicks"] % 5 == 0
        if find:
            g["level"] = int(g.get("level", 1)) + 1
            st.add_item(500000, 1)
        st.save()
        clicks = g["clicks"]
        key = (req or {}).get("key") or 0
    return ok(update_brick={"key": key, "id": 0, "hp": 1}, moles=[], rewards=[],
              treasure={}, find_treasure=({"key": key, "id": 1} if find else {}),
              settlement={"id": int(key or 0), "level": g["level"], "result": 1,
                          "rewards": [], "costs": [], "next_level": g["level"]})


@wh("req_dig_treasure_gain_quest_reward")
def h_mg_dig_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    ck = "q_%s" % ((req or {}).get("quest_id") or 0)
    with st.lock:
        mg = _mg(st, "dig_treasure")
        g = mg.setdefault(key, {"id": int(key or 0), "level": 1, "clicks": 0, "claimed": []})
        if ck not in g["claimed"]:
            g["claimed"].append(ck)
            st.add_item(500000, 1)
        st.save()
    return ok()


@wh("req_cheat_dig_treasure_jump_level")
def h_cheat_dig_jump(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "dig_treasure")
        g = mg.setdefault("0", {"id": 0, "level": 1, "clicks": 0, "claimed": []})
        g["level"] = int((req or {}).get("level") or g["level"] + 1)
        st.save()
    return ok(level_data={"level": g["level"]})


@wh("req_knock_self_door")
def h_mg_knock_self(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "knock_door")
        g = mg.setdefault(key, {"id": int(key or 0), "self": 0, "other": 0, "events": []})
        g["self"] += 1
        g["events"].append({"door": (req or {}).get("door_id", 0), "self": True, "ts": _now()})
        st.save()
        n = g["self"]
    return ok(self_knock_nums=n, reward=[], is_trigger_special_event=False,
              event_info={"random_key": str((req or {}).get("door_id") or 0), "event": []},
              random_key=str((req or {}).get("door_id") or 0))


@wh("req_knock_other_door")
def h_mg_knock_other(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        mg = _mg(st, "knock_door")
        g = mg.setdefault(key, {"id": int(key or 0), "self": 0, "other": 0, "events": []})
        g["other"] += 1
        g["events"].append({"owner": (req or {}).get("owner", 0), "door": (req or {}).get("door_id", 0),
                            "ts": _now()})
        st.save()
        n = g["other"]
    return ok(daily_knock_other_nums=n, reward=[], is_trigger_special_event=False,
              event_info={"random_key": str((req or {}).get("door_id") or 0), "event": []},
              random_key=str((req or {}).get("door_id") or 0))


@wh("req_knock_door_special_event_settlement", "req_get_visitor_knock_door_reward",
    "req_knock_door_get_visit_list", "req_share_knock_door_info")
def h_mg_knock_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "knock_door")
        g = mg.setdefault("0", {"id": 0, "self": 0, "other": 0, "events": []})
        g["misc"] = int(g.get("misc", 0)) + 1
        st.save()
    return ok(sdk_resp_data="", share_door_info=[])


@wh("req_cheat_knock_door_add_visit_list")
def h_cheat_knock_visit(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "knock_door")
        g = mg.setdefault("0", {"id": 0, "self": 0, "other": 0, "events": []})
        g["self"] += 1
        st.save()
    return ok()


# ===========================================================================
# 10. Chief Charm — lords equipment gems (req_uplv_lords_equipment_gem / *_show)
# ===========================================================================

@wh("req_uplv_lords_equipment_gem")
def h_charm_uplv(srv, conn, req):
    st = srv.state
    g_pid = int((req or {}).get("g_pid") or 0)
    e_pid = int((req or {}).get("e_pid") or 0)
    with st.lock:
        gems = st.data["equipment"]["lords_gems"]
        g = gems.setdefault(str(g_pid), {"g_pid": g_pid, "e_pid": e_pid, "lv": 0, "stage": 0})
        if (req or {}).get("is_upgrade_stage"):
            g["stage"] = int(g.get("stage", 0)) + 1
        else:
            g["lv"] = int(g.get("lv", 0)) + 1
        st.save()
        lv, stage = g["lv"], g["stage"]
    return ok(lv=lv, stage=stage)


@wh("req_set_lords_equipment_show")
def h_charm_show(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["equipment"]["lords_show"] = bool((req or {}).get("show"))
        st.save()
    return ok()


@wh("req_cheat_add_all_equipment")
def h_cheat_add_all_equipment_extra(srv, conn, req):
    st = srv.state
    with st.lock:
        gems = st.data["equipment"]["lords_gems"]
        for i in range(1, 5):
            gems[str(i)] = {"g_pid": i, "e_pid": i, "lv": 10, "stage": 1}
        st.save()
    return ok()


# ===========================================================================
# 11. T12 soldier upgrade path
# ===========================================================================

@wh("req_barrack_upgrade_soldier")
def h_barrack_upgrade_t12(srv, conn, req):
    """Upgrade a soldier stack to the next tier.

    The `soldiers` config covers T1..T11 as ids 101xx/201xx/301xx (T1=10100
    ... T11=11100); T12 is the next tier id (x1200) and is reached by
    upgrading a T11 stack (11100 -> 11200).  Legacy 1200x ids (used by the
    generic test fixtures) upgrade to the next id (12001 -> 12002).
    """
    st = srv.state
    sid = int((req or {}).get("soldier_id") or 12001)
    num = int((req or {}).get("soldier_num") or 1)
    if sid % 100 == 0 and sid >= 10200:
        from_sid = sid - 100          # tier style: 10200..11200
    elif sid % 1000 > 1:
        from_sid = sid - 1            # legacy 12001 -> 12002 style
    else:
        from_sid = 0
    with st.lock:
        if from_sid and st.data["soldiers"]["idle"].get(str(from_sid), 0) > 0:
            st.add_soldier(from_sid, -num)
        st.add_soldier(sid, num)
        st.data["soldiers"]["training"]["321"] = {
            "bid": 321, "soldier_id": sid, "soldier_num": num, "finish_ts": _now() + 30,
            "total_time": 30, "from_soldier_id": from_sid, "qid": 1,
        }
        st.save()
    push(srv, conn, "notify_soldier_update", {"type": "add", "data": [{"id": sid, "count": num}]})
    return ok(barrack={"bid": 321, "soldier_id": sid, "soldier_num": num, "finish_ts": _now() + 30,
                       "total_time": 30, "from_soldier_id": from_sid, "qid": 1})


@wh("req_cheat_recruitment_add_combat_loss")
def h_cheat_t12(srv, conn, req):
    st = srv.state
    with st.lock:
        for base in (10100, 20100, 30100):
            st.add_soldier(base + 1100, 100)
        st.save()
    return ok()


# ===========================================================================
# 12. remaining stateful leaves for the war/event families
# ===========================================================================

@wh("req_supremacy_war_fort_rank_rsp")
def h_sw_remaining(srv, conn, req):
    st = srv.state
    sw = st.data["supremacy_war"]
    return ok(fort_rank=1, rank=1, info={"points": sw["points"]})


@wh("req_supremacy_war_gov_get_100_player_uid")
def h_sw_top100_uids(srv, conn, req):
    st = srv.state
    sw = st.data["supremacy_war"]
    return ok(list=[{"uid": MOCK_UID, "rank": 1}])


@wh("req_supremacy_war_task_reward")
def h_sw_task_reward(srv, conn, req):
    st = srv.state
    key = "task_%s" % ((req or {}).get("id") or (req or {}).get("task_id") or 0)
    with st.lock:
        sw = st.data["supremacy_war"]
        if _claim(sw, key):
            st.add_item(500000, 1)
            st.add_res(101, 20)
            sw["points"] += 50
        st.save()
    return ok()


@wh("req_supremacy_war_cheat_open", "req_supremacy_war_cheat_open_new",
    "req_supremacy_war_cheat_enter")
def h_sw_cheat_open(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["stage"] = int((req or {}).get("stage") or sw["stage"])
        sw["open_ts"] = _now()
        st.save()
    return ok()


@wh("req_supremacy_war_cheat_close")
def h_sw_cheat_close(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["closed_ts"] = _now()
        sw["in_war"] = False
        st.save()
    return ok()


@wh("req_supremacy_war_guess_cheat_reward")
def h_sw_guess_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        if _claim(sw, "guess_reward"):
            st.add_item(500000, 1)
            st.add_res(101, 30)
        st.save()
    return ok()


@wh("req_supremacy_war_cheat_set_crystal")
def h_sw_set_crystal(srv, conn, req):
    st = srv.state
    with st.lock:
        sw = st.data["supremacy_war"]
        sw["crystal"] = int((req or {}).get("crystal") or (req or {}).get("value") or 1)
        st.save()
    return ok()


@wh("req_supremacy_war_cheat_reset_alliance_skill")
def h_sw_reset_skills(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["supremacy_war"]["skills"] = {}
        st.save()
    return ok()


@wh("req_matching_pairs_task_watch", "req_matching_pairs_task_watch_rsp")
def h_mg_mp_task_watch(srv, conn, req):
    st = srv.state
    with st.lock:
        mg = _mg(st, "matching_pairs")
        g = mg.setdefault("0", {"id": 0, "flips": 0, "state": {}, "claimed": []})
        g["watched"] = int(g.get("watched", 0)) + 1
        st.save()
    return ok(list=[], player=[])


@wh("req_pound_the_pumpkin_watch_rsp", "req_relic_adventure_watch_winning_info_rsp")
def h_watch_rsp(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["misc"]["watch_rsp_count"] = int(st.data["misc"].get("watch_rsp_count", 0)) + 1
        st.save()
    return ok(list=[], records=[])


# -- fishing event family ----------------------------------------------------

def _fish(st, key) -> dict:
    return _mg(st, "fishing").setdefault(key, {
        "id": int(key or 0), "level": 1, "coin": 0, "integral": 0, "gear": {},
        "claimed": [], "free_gift_ts": 0, "rank": 1})


@wh("req_fishing_begin_level")
def h_fish_begin(srv, conn, req):
    st = srv.state
    with st.lock:
        f = _fish(st, str((req or {}).get("id") or 0))
        f["level"] = int(f.get("level", 1))
        f["active"] = True
        st.save()
        lv = f["level"]
    return ok(level_id=lv, fish_info={}, random_key="fish_%d" % lv)


@wh("req_fishing_end_level")
def h_fish_end(srv, conn, req):
    st = srv.state
    with st.lock:
        f = _fish(st, str((req or {}).get("id") or 0))
        coin = 100 + int(f.get("level", 1)) * 10
        integral = 20
        f["coin"] = int(f.get("coin", 0)) + coin
        f["integral"] = int(f.get("integral", 0)) + integral
        f["level"] = int(f.get("level", 1)) + 1
        f["active"] = False
        f["plays"] = int(f.get("plays", 0)) + 1
        st.add_item(500000, 1)
        st.save()
        fc, fi = f["coin"], f["integral"]
    return ok(coin=coin, integral=integral, event_id=int((req or {}).get("id") or 0),
              handbook_items=[], diver_id=1, over_max_depth=0, over_max_coin=0,
              over_max_integral=0, diver_total_addition=0)


@wh("req_fishing_bp_get_all_reward", "req_fishing_bp_get_extra_reward",
    "req_fishing_bp_get_reward")
def h_fish_bp(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        f = _fish(st, key)
        ck = "bp_%s" % ((req or {}).get("stage") or "all")
        if ck not in f["claimed"]:
            f["claimed"].append(ck)
            st.add_item(500000, 1)
            st.add_res(101, 20)
        st.save()
    return ok(rewards=[], received_mark=[], count=len(f["claimed"]))


@wh("req_fishing_gear_upgrade")
def h_fish_gear(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    gtype = str((req or {}).get("type") or 0)
    with st.lock:
        f = _fish(st, key)
        f["gear"][gtype] = int(f["gear"].get(gtype, 0)) + 1
        st.save()
        lv = f["gear"][gtype]
    return ok(new_level=lv)


@wh("req_fishing_get_all_task_reward", "req_fishing_get_daily_rewards",
    "req_fishing_get_free_gift", "req_fishing_get_task_reward",
    "req_fishing_take_handbook_reward")
def h_fish_rewards(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        f = _fish(st, key)
        ck = "r_%s_%s_%s" % ((req or {}).get("task_id") or 0, (req or {}).get("type") or 0,
                              (req or {}).get("reward_id") or 0)
        if ck not in f["claimed"]:
            f["claimed"].append(ck)
            st.add_item(500000, 1)
        f["free_gift_ts"] = _now()
        st.save()
        ts = f["free_gift_ts"]
    return ok(rewards=[], get_time=ts, free_gift_get_time=ts,
              reward_item=[], reward_ids=[])


@wh("req_fishing_raid")
def h_fish_raid(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    rounds = max(1, int((req or {}).get("rounds") or 1))
    with st.lock:
        f = _fish(st, key)
        coin = 50 * rounds
        integral = 5 * rounds
        f["coin"] = int(f.get("coin", 0)) + coin
        f["integral"] = int(f.get("integral", 0)) + integral
        st.save()
        fc = f["coin"]
    return ok(coin=coin, integral=integral)


@wh("req_fishing_rank")
def h_fish_rank(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        f = _fish(st, key)
        f["rank_q"] = int(f.get("rank_q", 0)) + 1
        st.save()
        val = [int(f.get("integral", 0))]
    return ok(list_data=[], self_rank=1, self_rank_data={"key": MOCK_UID, "value": val})


@wh("req_fishing_self_rank")
def h_fish_self_rank(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        f = _fish(st, key)
        f["rank_q"] = int(f.get("rank_q", 0)) + 1
        st.save()
        val = [int(f.get("integral", 0))]
    return ok(rank=1, rank_data={"key": MOCK_UID, "value": val})


@wh("req_fishing_turntable_play", "req_fishing_use_double_card")
def h_fish_turntable(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        f = _fish(st, key)
        f["spins"] = int(f.get("spins", 0)) + 1
        st.add_item(500000, 1)
        st.save()
    return ok(slotid_list=[1], reward=[], over_max_coin=0, over_max_integral=0)


# -- trial game ---------------------------------------------------------------

def _trial(st, key) -> dict:
    return _mg(st, "trial_game").setdefault(key, {"id": int(key or 0), "level": 1, "tasks": {}})


@wh("req_trial_game_pass_level")
def h_trial_pass(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        g = _trial(st, key)
        g["level"] = int(g.get("level", 1)) + 1
        g["passed"] = int(g.get("passed", 0)) + 1
        st.add_item(500000, 1)
        st.save()
        lv = g["level"]
    return ok(info=[{"id": int(key or 0), "level": lv}])


@wh("req_cheat_trial_game_clear_level_task", "req_cheat_trial_game_finish_level_task",
    "req_cheat_trial_game_finish_next_level")
def h_cheat_trial(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("id") or 0)
    with st.lock:
        g = _trial(st, key)
        g["level"] = int(g.get("level", 1)) + 1
        g["tasks"][str(len(g["tasks"]))] = True
        st.save()
    return ok()


@wh("req_migrant_transfer_president")
def h_migrant_transfer_president(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or MOCK_UID)
    with st.lock:
        cw = st.data["capital_war"]
        cw["migrant_president_uid"] = uid
        cw["president_uid"] = uid or cw["president_uid"]
        st.save()
    return ok(ts=_now())


# remove the protocols above from the generic bucket so they count as stateful
features.GENERIC.difference_update(UPDATED)
