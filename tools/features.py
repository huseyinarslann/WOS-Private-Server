"""Stateful feature handlers for the Whiteout Survival mock server.

Every handler has the signature ``fn(srv, conn, req) -> dict`` and is looked
up by protocol name from :data:`HANDLERS` (when the server has no explicit
``on_<name>`` method).  Responses are merged on top of the generic schema
defaults by the server, so handlers only need to return the fields they set.

Feature families covered (see research/FEATURE_MATRIX.md):
  city / buildings / furnace / kitchen / research
  resources / backpack / shop / items
  heroes (upgrade, star, skills, training, search)
  troops (T1..T12 train/upgrade/dismiss/prefabs) + hospital
  world map (march, rally/mass, teleport, gather info, boss, scout/intel)
  PvP (city attack/defence via marches, wall defence, watches), SvS/cross capital
  alliance (create/join/quit, help, science, facilities, chests, trap, ranks)
  VIP, pets, experts, equipment (hero gear + lords gear/charm)
  mail, chat, friends, rankings, quests/achievements/daily/sign-in
  events (generic activity/reward endpoints), climb tower, polar expedition, ...
"""
from __future__ import annotations

import random
import time

import live_state

MOCK_UID = 200217707
MOCK_SERVER_ID = 1001
MOCK_AID = 10001
ALLIANCE_NAME = "MockLegion"

HANDLERS = {}
GENERIC = set()   # protocol names covered by the catch-all ok()/reward handlers


def handler(*names):
    def deco(fn):
        for n in names:
            HANDLERS[n] = fn
        return fn
    return deco


def ok(**kw) -> dict:
    d = {"code": 0}
    d.update(kw)
    return d


def push(srv, conn, name: str, data: dict):
    """Send a push; never let a bad push break request handling."""
    try:
        srv.send_push(conn, name, data)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[feature-push] %s failed: %r" % (name, e))
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# shared builders
# ---------------------------------------------------------------------------

def _user_alliance(st) -> dict:
    return live_state.user_alliance(st.data)


def _alliance_struct(st, now: int | None = None) -> dict | None:
    return live_state.alliance_struct(st.data)


def _as_list(v, default):
    if v is None:
        return list(default)
    if isinstance(v, (list, tuple)):
        return list(v)
    return [v]


def _member(uid=MOCK_UID, name="Dave", rank=5, power=None, now=None, image=None) -> dict:
    return {
        "uid": uid, "name": name, "rank": rank,
        "power": live_state.POWER if power is None else power,
        "kill_num": 0, "online": True, "join_time": now or int(time.time()),
        "lv": 30, "image": live_state.DEFAULT_IMAGE if image is None else image,
        "last_online": now or int(time.time()),
        "week_donate": 0, "total_donate": 0, "aid": MOCK_AID,
    }


def _mail_cover(m: dict) -> dict:
    param = b""
    if isinstance(m.get("cover_param"), dict):
        try:
            import msgpack_min
            param = msgpack_min.pack(m["cover_param"])
        except Exception:  # noqa: BLE001
            param = b""
    return {
        "mailid": int(m["id"]), "isread": 1 if m.get("read") else 0,
        "send_time": int(m.get("ts", int(time.time()))), "first_type": int(m.get("type", 1)),
        "second_type": int(m.get("second_type", 0) or 0),
        "attach_statue": 1 if m.get("rewards") else 0,
        "param": param, "deadline": int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0, "attach_deadline": 0,
        "mailid_new": "",
    }


def add_mail(srv, title="System", content="Welcome to Whiteout Survival", rewards=None,
             mtype=1, deadline=0, first_type=None, second_type=0,
             content_obj=None, cover_param=None) -> int:
    st = srv.state
    with st.lock:
        mid = int(st.data["mail"]["next_id"])
        st.data["mail"]["next_id"] = mid + 1
        rec = {
            "id": mid, "type": int(first_type if first_type is not None else mtype),
            "second_type": int(second_type or 0), "title": title, "content": content,
            "ts": int(time.time()), "read": False, "collected": False,
            "rewards": list(rewards or []), "deadline": deadline,
        }
        if content_obj is not None:
            rec["content_obj"] = content_obj
        if cover_param is not None:
            rec["cover_param"] = cover_param
        st.data["mail"]["mails"].append(rec)
        st.save()
    return mid


WORLD_RESOURCES = {
    102: "meat", 103: "wood", 104: "coal", 105: "iron", 101: "diamond",
}


# ---------------------------------------------------------------------------
# city / buildings / furnace / kitchen / research
# ---------------------------------------------------------------------------

@handler("req_upgrade_building")
def h_upgrade_building(srv, conn, req):
    st = srv.state
    bid = int(req.get("bid") or 0)
    now = int(time.time())
    with st.lock:
        b = st.building(bid)
        if b is None:
            return {"code": 0, "qid": 0, "expert_reduce_time": 0}
        lv = int(req.get("lev") or 0)
        new_lv = min(lv if lv > 0 else b["lv"] + 1, 80)
        st.set_building_level(bid, new_lv)
        st.spend(103, 1000)
        st.spend(104, 500)
        st.save()
    push(srv, conn, "notify_building_upgrade_finish",
         {"bid": bid, "lv": new_lv, "furniture_list": []})
    return {"code": 0, "qid": 0, "expert_reduce_time": 0}


@handler("req_upgrade_building_cancel")
def h_upgrade_building_cancel(srv, conn, req):
    return ok()


@handler("req_building_queue_speed")
def h_building_queue_speed(srv, conn, req):
    qid = int((req or {}).get("qid") or 0)
    return ok(give_change=[])


@handler("req_create_furniture")
def h_create_furniture(srv, conn, req):
    st = srv.state
    bid = int((req or {}).get("bid") or 301)
    conf_fid = int((req or {}).get("conf_fid") or 1)
    now = int(time.time())
    with st.lock:
        b = st.building(bid)
        if b is None:
            b = {"lv": 1, "status": 0, "qid": 0, "furniture": []}
            st.data["buildings"][str(bid)] = b
        f = next((x for x in b["furniture"] if x.get("conf_fid") == conf_fid), None)
        if f is None:
            f = {"fid": conf_fid, "conf_fid": conf_fid, "lv": 1}
            b["furniture"].append(f)
        st.save()
    return ok(furniture={
        "fid": f["fid"], "base": {"conf_fid": conf_fid, "lv": 1, "type": 0},
        "work_endtime": now, "remaining_mti": 0, "sid_list": [], "output_after_buff": 0,
    })


@handler("req_upgrade_furniture")
def h_upgrade_furniture(srv, conn, req):
    st = srv.state
    bid = int((req or {}).get("bid") or 301)
    conf_fid = int((req or {}).get("conf_fid") or 1)
    add_lv = int((req or {}).get("add_lv") or 1)
    with st.lock:
        b = st.building(bid)
        lv = 1
        if b is not None:
            f = next((x for x in b["furniture"] if x.get("conf_fid") == conf_fid), None)
            if f is None:
                f = {"fid": conf_fid, "conf_fid": conf_fid, "lv": 1}
                b["furniture"].append(f)
            f["lv"] = int(f.get("lv", 1)) + max(0, add_lv)
            lv = f["lv"]
        st.save()
    return ok(lv=lv)


@handler("req_stove_combustion_switch")
def h_stove_switch(srv, conn, req):
    st = srv.state
    sw = 1 if req.get("switch") else 0
    od = 1 if req.get("overdrive") else 0
    with st.lock:
        st.data["stove"]["switch"] = sw
        st.data["stove"]["overdrive"] = od
        st.save()
    push(srv, conn, "notify_stove_info", {"switch": sw, "overdrive": od})
    return ok()


@handler("req_kitchen_set_production")
def h_kitchen_set_production(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["stove"]["production_food_id"] = int((req or {}).get("id") or 1)
        st.save()
    return ok()


@handler("req_kitchen_cook_finish")
def h_kitchen_cook_finish(srv, conn, req):
    st = srv.state
    with st.lock:
        for fid in (req or {}).get("food_array") or []:
            st.data["stove"]["foods"].append(int(fid))
        st.save()
    return ok()


@handler("req_kitchen_eat_finish")
def h_kitchen_eat_finish(srv, conn, req):
    st = srv.state
    want = max(0, int((req or {}).get("count") or 0))
    with st.lock:
        foods = st.data["stove"]["foods"]
        n = min(want, len(foods))  # only eat food that actually exists
        if n <= 0:
            return ok()
        del foods[:n]
        st.add_res(102, n * 10000)
        st.save()
    return ok()


@handler("req_begin_research")
def h_begin_research(srv, conn, req):
    st = srv.state
    tid_lev = int((req or {}).get("tid_lev") or 0)
    now = int(time.time())
    with st.lock:
        st.data["research"]["active"][str(tid_lev)] = {"endtime": now + 60, "qid": 1, "cost_time": 60}
        st.data["research"]["done"][str(tid_lev)] = int(st.data["research"]["done"].get(str(tid_lev), 0)) + 1
        st.save()
    push(srv, conn, "notify_research_complete", {"tid_lev": tid_lev})
    return ok(researchinfo={"endtime": now + 60, "qid": 1, "cost_time": 60})


@handler("req_research_complete_immediately", "req_research_speed_up")
def h_research_finish(srv, conn, req):
    st = srv.state
    tid_lev = int((req or {}).get("tid_lev") or 0)
    with st.lock:
        st.data["research"]["active"].pop(str(tid_lev), None)
        st.data["research"]["done"][str(tid_lev)] = int(st.data["research"]["done"].get(str(tid_lev), 0)) + 1
        st.save()
    push(srv, conn, "notify_research_complete", {"tid_lev": tid_lev})
    return ok(give_change=[])


@handler("req_research_stop")
def h_research_stop(srv, conn, req):
    st = srv.state
    tid_lev = int((req or {}).get("tid_lev") or 0)
    with st.lock:
        st.data["research"]["active"].pop(str(tid_lev), None)
        st.save()
    return ok()


@handler("req_produced_resource_need_update")
def h_produced_resource(srv, conn, req):
    return ok()


def _day_key(now: int | None = None) -> str:
    return time.strftime("%Y%m%d", time.localtime(int(now or time.time())))


@handler("req_get_build_daily_reward")
def h_build_daily_reward(srv, conn, req):
    st = srv.state
    now = int(time.time())
    key = "build_daily_%s" % _day_key(now)
    with st.lock:
        claimed = st.data.setdefault("events", {}).setdefault("claimed", {})
        if claimed.get(key):
            return ok(rewards=[])
        claimed[key] = now
        rewards = ((102, 50000), (103, 50000), (104, 20000), (105, 10000))
        for rid, amount in rewards:
            st.add_res(rid, amount)
        st.save()
        st.audit("daily_build_reward", category="economy",
                 after=[{"id": r, "count": c} for r, c in rewards], detail={"day": key})
    return ok(rewards=[])


@handler("req_get_build_special_reward")
def h_build_special_reward(srv, conn, req):
    st = srv.state
    key = str((req or {}).get("key") or "")
    with st.lock:
        claimed = st.data.setdefault("events", {}).setdefault("claimed", {})
        ck = "build_special_%s" % key
        if not key or claimed.get(ck):
            return ok()  # already claimed: never grant twice
        claimed[ck] = int(time.time())
        st.add_res(101, 100)
        st.save()
        st.audit("build_special_reward", category="economy", after={"101": 100}, detail={"key": key})
    return ok()


@handler("req_trigger_resource_gift")
def h_trigger_resource_gift(srv, conn, req):
    st = srv.state
    now = int(time.time())
    key = "resource_gift_%s" % _day_key(now)
    with st.lock:
        claimed = st.data.setdefault("events", {}).setdefault("claimed", {})
        if claimed.get(key):
            return ok()
        claimed[key] = now
        st.add_res(103, 10000)
        st.add_res(104, 5000)
        st.save()
        st.audit("resource_gift", category="economy",
                 after=[{"id": 103, "count": 10000}, {"id": 104, "count": 5000}],
                 detail={"day": key})
    return ok()


@handler("req_shelter_wish_get_wish_reward", "req_shelter_wish_get_harvest_reward",
         "req_shelter_wish_harvest_crop")
def h_shelter_wish(srv, conn, req):
    st = srv.state
    now = int(time.time())
    name = "wish_%s" % ("harvest" if "harvest" in str(getattr(conn, "last_proto", "")) else "wish")
    with st.lock:
        claimed = st.data.setdefault("events", {}).setdefault("claimed", {})
        key = "shelter_%s_%s" % (name, _day_key(now))
        if claimed.get(key):
            return ok(rewards=[], ts=now)
        claimed[key] = now
        st.add_res(102, 10000)
        st.add_res(103, 10000)
        st.save()
        st.audit("shelter_wish_reward", category="economy",
                 after=[{"id": 102, "count": 10000}, {"id": 103, "count": 10000}],
                 detail={"day": key})
    return ok(rewards=[], ts=now)


@handler("req_cheat_shelter_upgrade_all")
def h_cheat_upgrade_all(srv, conn, req):
    st = srv.state
    lv = int((req or {}).get("stove_lv") or 30)
    now_lv = max(1, lv - 1)
    with st.lock:
        for bid in list(st.data["buildings"].keys()):
            b = st.data["buildings"][bid]
            b["lv"] = 80 if bid == "301" else max(int(b.get("lv", 1)), min(now_lv, 80))
        st.data["buildings"].setdefault("301", {"lv": 80, "status": 0, "qid": 0, "furniture": []})
        st.data["buildings"]["301"]["lv"] = max(1, lv)
        st.save()
    return ok()


# ---------------------------------------------------------------------------
# heroes
# ---------------------------------------------------------------------------

def _hero_or_new(st, hid: int) -> dict:
    h = st.hero(hid)
    if h is None:
        skill_base = 500000 + (hid - 50000) * 10
        h = {"id": hid, "lev": 30, "star": 18,
             "skills": [{"id": skill_base, "lv": 1}, {"id": skill_base + 1, "lv": 1}],
             "recruit_ts": int(time.time()) - 86400, "hint": False, "elv": 0, "training_lev": 0}
    return h


@handler("req_hero_upgrade_skill")
def h_hero_upgrade_skill(srv, conn, req):
    st = srv.state
    hid = int((req or {}).get("id") or 50000)
    skill_id = int((req or {}).get("skillid") or 0)
    with st.lock:
        h = _hero_or_new(st, hid)
        sk = next((s for s in h["skills"] if s["id"] == skill_id), None)
        if sk is None:
            sk = {"id": skill_id, "lv": 1}
            h["skills"].append(sk)
        sk["lv"] = int(sk.get("lv", 1)) + 1
        st.data["heroes"][str(hid)] = h
        st.save()
    push(srv, conn, "notify_hero_update", {"data": h, "fragment_num": 0})
    return ok(result=h)


@handler("req_hero_debris_exchange")
def h_hero_debris_exchange(srv, conn, req):
    return ok()


@handler("req_hero_set_hint_status")
def h_hero_set_hint(srv, conn, req):
    st = srv.state
    hid = int((req or {}).get("id") or 0)
    with st.lock:
        h = st.hero(hid)
        if h:
            h["hint"] = bool(req.get("hint"))
            st.save()
    return ok()


@handler("req_hero_login_pop")
def h_hero_login_pop(srv, conn, req):
    return ok()


@handler("req_hero_training_set_slot_hero")
def h_hero_training_set_slot(srv, conn, req):
    st = srv.state
    hid = int((req or {}).get("hero_id") or 0)
    with st.lock:
        h = st.hero(hid) or _hero_or_new(st, hid) if hid else None
        if h:
            st.data["heroes"][str(hid)] = h
            st.save()
    return ok(cd_endtime=0, result=h or {})


@handler("req_hero_training_reset_hero_lev")
def h_hero_training_reset_lev(srv, conn, req):
    return ok(ret_item=[], cd_endtime=0)


@handler("req_hero_training_train_clear_cd", "req_hero_training_reset_lev_clear_cd")
def h_hero_training_clear_cd(srv, conn, req):
    return ok()


@handler("req_hero_story_claim_reward", "req_hero_trial_get_reward",
         "req_hero_turntable_play", "req_hero_turntable_extra_reward",
         "req_hero_turntable_get_free_gift", "req_hero_turntable_switch_version",
         "req_hero_growth_bp_get_free_gift_reward", "req_hero_growth_bp_get_all_reward")
def h_hero_extra_rewards(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_res(101, 100)
        st.add_item(500000, 5)
        st.save()
    return ok()


# ---------------------------------------------------------------------------
# soldiers / barracks / hospital
# ---------------------------------------------------------------------------

def _barrack_resp(sid: int, num: int, bid: int = 321, from_sid: int = 0) -> dict:
    now = int(time.time())
    return {"bid": bid, "soldier_id": sid, "soldier_num": num,
            "finish_ts": now + 30, "total_time": 30,
            "from_soldier_id": from_sid, "qid": 1}


@handler("req_barrack_train_soldier")
def h_barrack_train(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("soldier_id") or 12001)
    num = int((req or {}).get("soldier_num") or 1)
    with st.lock:
        st.add_soldier(sid, num)
        st.data["soldiers"]["training"]["321"] = _barrack_resp(sid, num)
        st.spend(102, num * 10)
        st.spend(103, num * 10)
        st.save()
    push(srv, conn, "notify_soldier_update", {"type": "add", "data": [{"id": sid, "count": num}]})
    return ok(barrack=_barrack_resp(sid, num))


@handler("req_barrack_recruit_soldier")
def h_barrack_recruit(srv, conn, req):
    return ok(map_result=[])


@handler("req_barrack_upgrade_soldier")
def h_barrack_upgrade(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("soldier_id") or 12002)
    num = int((req or {}).get("soldier_num") or 1)
    from_sid = sid - 1 if sid % 1000 > 1 else 0
    with st.lock:
        if from_sid:
            st.add_soldier(from_sid, -num)
        st.add_soldier(sid, num)
        st.data["soldiers"]["training"]["321"] = _barrack_resp(sid, num, from_sid=from_sid)
        st.save()
    push(srv, conn, "notify_soldier_update", {"type": "add", "data": [{"id": sid, "count": num}]})
    return ok(barrack=_barrack_resp(sid, num, from_sid=from_sid))


@handler("req_barrack_speed_up")
def h_barrack_speed_up(srv, conn, req):
    return ok(give_change=[])


@handler("req_barrack_cancel_train")
def h_barrack_cancel_train(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["soldiers"]["training"].pop("321", None)
        st.save()
    return ok(items=[])


@handler("req_hospital_heal_soldier")
def h_hospital_heal(srv, conn, req):
    st = srv.state
    now = int(time.time())
    with st.lock:
        healed = []
        for sid, cnt in (st.data["soldiers"]["wounded"] or {}).items():
            if cnt > 0:
                st.add_soldier(int(sid), int(cnt))
                healed.append({"id": int(sid), "count": int(cnt)})
        st.data["soldiers"]["wounded"] = {}
        st.data["soldiers"]["heal"] = None
        st.save()
    push(srv, conn, "notify_soldier_update",
         {"type": "add", "data": [{"id": h["id"], "count": h["count"]} for h in healed]})
    return ok(heal_data={"soldiers": [], "finish_ts": now, "total_time": 0}, wound_soldiers=[])


@handler("req_hospital_speed_up")
def h_hospital_speed_up(srv, conn, req):
    return ok(give_change=[])


@handler("req_hospital_cancel_heal")
def h_hospital_cancel_heal(srv, conn, req):
    return ok(items=[], wound_soldiers=[])


@handler("req_hospital_wound_dismiss")
def h_hospital_wound_dismiss(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("id") or 0)
    cnt = int((req or {}).get("count") or 1)
    with st.lock:
        st.add_wounded(sid, -cnt)
        st.save()
    return ok(wound_soldiers=[])


@handler("req_soldier_set_prefab")
def h_soldier_set_prefab(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["soldiers"]["prefabs"].append(req.get("prefab") or {})
        st.save()
    return ok()


@handler("req_soldier_dismiss")
def h_soldier_dismiss(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("id") or 0)
    cnt = int((req or {}).get("count") or 0)
    with st.lock:
        st.add_soldier(sid, -cnt)
        st.save()
    return ok()


@handler("req_soldier_set_auto_join_prefab")
def h_soldier_set_auto_prefab(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["soldiers"]["auto_join_prefab"] = req.get("prefab") or {}
        st.save()
    return ok()


@handler("req_cheat_add_wound")
def h_cheat_add_wound(srv, conn, req):
    st = srv.state
    with st.lock:
        for k, v in (req or {}).items():
            if isinstance(v, list):
                for i, val in enumerate(v):
                    if isinstance(val, int):
                        st.add_wounded(val if i % 2 == 0 else 12001, 1)
        st.add_wounded(12001, 100)
        st.save()
    push(srv, conn, "notify_hospital_wound_soldiers",
         {"wound_soldiers": [{"id": int(k), "count": int(v)} for k, v in
                             st.data["soldiers"]["wounded"].items()]})
    return ok()


@handler("req_cheat_clear_wound_soldier")
def h_cheat_clear_wound(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["soldiers"]["wounded"] = {}
        st.save()
    return ok()


# ---------------------------------------------------------------------------
# world map / marches / pvp / rally (mass) / teleport / scout / trade
# ---------------------------------------------------------------------------

def _march_struct(st, mid: int, owner: int, start: dict, end: dict, mtype: int,
                  starttime: int, endtime: int, state: int = 1) -> dict:
    return {
        "id": mid, "owner": owner, "startpoint": start, "endpoint": end,
        "starttime": starttime, "endtime": endtime, "state": state, "type": mtype,
        "target_type": 0, "aid": MOCK_AID if st.alliance() else 0, "battletime": 0,
    }


@handler("req_world_march_recall")
def h_world_march_recall(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data["world"]["marches"].pop(str(mid), None)
        st.save()
    push(srv, conn, "notify_world_march_del",
         {"id": mid, "owner": MOCK_UID, "type": 0, "kid": live_state.WORLD_KID})
    return ok()


@handler("req_world_march_off_work")
def h_world_march_off_work(srv, conn, req):
    return ok()


@handler("req_world_march_detail")
def h_world_march_detail(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    m = st.data["world"]["marches"].get(str(mid))
    if m:
        return ok(detail=dict(m))
    return ok(detail={})


@handler("req_world_march_detail_4_player_situation",
         "req_world_march_send_map_expression", "req_world_defense_march_detail_4_alliance_situation")
def h_world_march_misc(srv, conn, req):
    return ok(detail_list=[])


# -- rally = "mass" march (alliance mass march) -----------------------------

@handler("req_world_alliance_mass_invite")
def h_mass_invite(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data["world"]["mass"].setdefault(str(mid), {"id": mid, "uids": [], "ts": int(time.time())})
        st.data["world"]["mass"][str(mid)]["uids"] = list((req or {}).get("uids") or [])
        st.save()
    return ok()


@handler("req_world_mass_master_detail", "req_world_mass_march_detail_4_player_situation",
         "req_world_mass_march_detail_4_alliance_situation")
def h_mass_detail(srv, conn, req):
    return ok(detail_list=[], max=5, buff_map=[])


@handler("req_world_mass_prepare_cancel", "req_world_mass_slave_repatriate",
         "req_world_alliance_mass_prepare_cancel", "req_world_mass_slave_alliance_repatriate")
def h_mass_cancel(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data["world"]["mass"].pop(str(mid), None)
        st.save()
    return ok()


# -- teleport / city move ---------------------------------------------------

@handler("req_world_move_city", "req_world_random_move_city")
def h_world_move_city(srv, conn, req):
    st = srv.state
    pt = (req or {}).get("point")
    if not pt:
        pt = {"x": random.randint(400, 600), "y": random.randint(400, 600)}
    x, y = int(pt.get("x", 512)), int(pt.get("y", 512))
    with st.lock:
        st.set_city_point(x, y)
        st.save()
    return ok(point={"x": x, "y": y})


@handler("req_world_gohome")
def h_world_gohome(srv, conn, req):
    st = srv.state
    pt = {"x": 512, "y": 512}
    with st.lock:
        st.set_city_point(pt["x"], pt["y"])
        st.save()
    return ok()


@handler("req_world_wormhole_jumping_random")
def h_wormhole_random(srv, conn, req):
    st = srv.state
    pt = {"x": random.randint(300, 900), "y": random.randint(300, 900)}
    with st.lock:
        st.set_city_point(pt["x"], pt["y"])
        st.save()
    return ok(jump_time=10)


@handler("req_world_wormhole_jumping_to_point", "req_world_gohome_to_point")
def h_wormhole_to_point(srv, conn, req):
    st = srv.state
    pt = (req or {}).get("point") or {"x": 512, "y": 512}
    with st.lock:
        st.set_city_point(int(pt.get("x", 512)), int(pt.get("y", 512)))
        st.save()
    return ok()


@handler("req_world_occupy_obj_repatriate", "req_world_occupy_obj_change_captain",
         "req_world_occupy_obj_repatriate_all")
def h_world_occupy(srv, conn, req):
    return ok()


@handler("req_world_resource_info")
def h_world_resource_info(srv, conn, req):
    pt = (req or {}).get("point") or {}
    obj = srv._find_mapobj(int(pt.get("x", 0)), int(pt.get("y", 0)), 2)
    rid = obj["map_resource"]["id"] if obj and "map_resource" in obj else 1250101
    return ok(res_count=100000, collect_begin_time=0, collect_speed=100,
              collect_speed_add=0, collect_finish_time=0, collect_buff_info=[], res_load=0,
              res_id=rid)


@handler("req_world_alliance_resource_info", "req_world_fort_pro_progress",
         "req_world_fort_pro_fight_members", "req_world_get_minor_fort_can_fight",
         "req_world_search_table", "req_world_search_supremacy_table",
         "req_world_building_send_map_expression")
def h_world_misc(srv, conn, req):
    return ok()


@handler("req_world_boss_get_quest_reward")
def h_world_boss_quest_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_item(500000, 1)
        st.save()
    return ok()


@handler("req_world_boss_get_rank")
def h_world_boss_rank(srv, conn, req):
    return ok(list_data=[], self_rank=1, self_rank_data={"key": MOCK_UID, "value": [1000000]})


@handler("req_world_boss_get_last_attack_records")
def h_world_boss_records(srv, conn, req):
    return ok(records=[])


@handler("req_icefield_hunter_collect_master_reward", "req_icefield_hunter_exchange",
         "req_icefield_hunter2_collect_master_reward", "req_icefield_hunter2_exchange",
         "req_pet_monster_search")
def h_icefield_misc(srv, conn, req):
    return ok(point={"x": 517, "y": 509})


@handler("req_monster_siege_summon", "req_monster_siege_set_timer",
         "req_monster_siege_get_score_reward", "req_monster_siege_personal_history",
         "req_monster_siege_alliance_history", "req_monster_siege_get_all_score_reward",
         "req_monster_siege_get_def_player", "req_monster_siege_nest_near_trap",
         "req_monster_siege_get_expert_reward")
def h_monster_siege(srv, conn, req):
    return ok()


# -- scouting / intelligence -------------------------------------------------

@handler("req_intelligence_start_battle")
def h_intel_start(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["world"]["scouted"]["last"] = int(time.time())
        st.save()
    return ok()


@handler("req_intelligence_end_battle", "req_intelligence_play_animation",
         "req_intelligence_set_guide_tag")
def h_intel_misc(srv, conn, req):
    return ok()


@handler("req_intelligence_receive", "req_intelligence_receive_onekey",
         "req_intelligence_finish_all")
def h_intel_receive(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_res(101, 50)
        st.save()
    return ok(rewards=[])


@handler("req_cheat_intelligence_finish", "req_cheat_intelligence_finish_all",
         "req_cheat_intelligence_add_event")
def h_cheat_intel(srv, conn, req):
    return ok()


# -- wall defence / city attack & defence ------------------------------------

@handler("req_wall_fix_defense", "req_wall_set_auto_defense")
def h_wall_defense(srv, conn, req):
    return ok()


# -- resource trade ----------------------------------------------------------

@handler("req_alliance_exchange_resource")
def h_alliance_exchange_resource(srv, conn, req):
    st = srv.state
    rid = int((req or {}).get("id") or 103)
    cnt = int((req or {}).get("count") or 1)
    cost = rid + 1 if rid < 105 else 102
    with st.lock:
        if st.spend(cost, cnt) and st.spend(101, cnt):
            st.add_res(rid, cnt * 2)
            st.save()
    return ok()


# -- world boss / polar expedition / climbtower / events ---------------------

@handler("req_polar_expedition_unlock")
def h_polar_unlock(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["events"]["claimed"]["polar_unlocked"] = True
        st.save()
    return ok()


@handler("req_polar_expedition_start", "req_polar_expedition_start_all",
         "req_polar_expedition_speed_up", "req_polar_expedition_speed_up_all")
def h_polar_start(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["events"]["progress"]["polar"] = int(st.data["events"]["progress"].get("polar", 0)) + 1
        st.save()
    return ok()


@handler("req_polar_expedition_get_chest", "req_polar_expedition_get_all_chest",
         "req_polar_expedition_get_times_reward", "req_polar_expedition_merge_chest",
         "req_polar_expedition_get_daily_reward")
def h_polar_reward(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_res(101, 50)
        st.add_item(500000, 1)
        st.save()
    return ok(rewards=[])


@handler("req_climbtower_info", "req_climbtower_tower_info", "req_player_climbtower_info")
def h_climbtower_info(srv, conn, req):
    st = srv.state
    ct = st.data["climbtower"]
    return ok(towers=[], total_passed_cnt=int(ct["max_floor"]) - 1, rewarded_chests=[])


@handler("req_climbtower_challenge", "req_climbtower_quick_challenge")
def h_climbtower_challenge(srv, conn, req):
    st = srv.state
    with st.lock:
        ct = st.data["climbtower"]
        ct["floor"] = int(ct.get("floor", 1)) + 1
        ct["max_floor"] = max(int(ct.get("max_floor", 1)), ct["floor"])
        st.add_item(500000, 1)
        st.save()
    return ok(is_win=True, first_reward=[], normal_reward=[], formation_prefab=[],
              expert_reward=[], expert_effect_source=[],
              battle_result={"atk_power": 30000000, "def_power": 25000000, "round_result": []})


@handler("req_climbtower_sweep", "req_climbtower_chest_reward")
def h_climbtower_reward(srv, conn, req):
    return ok()


@handler("req_climbtower_reports", "req_climbtower_alliance_rank_info",
         "req_climbtower_alliance_tower_rank_list")
def h_climbtower_lists(srv, conn, req):
    return ok()


@handler("req_climbtower_report_detail", "req_climbtower_share_report",
         "req_climbtower_share_report_detail", "req_climbtower_report_readall",
         "req_climbtower_batch_read_report", "req_cheat_climbtower", "req_cheat_climbtower_formation")
def h_climbtower_misc(srv, conn, req):
    return ok()


@handler("req_boss_endless_trial_get_rank", "req_boss_endless_trial_get_rank_army",
         "req_boss_endless_trial_get_records", "req_boss_endless_trial_get_record_army",
         "req_boss_endless_trial_get_record_settlement")
def h_endless_trial_lists(srv, conn, req):
    return ok()


@handler("req_boss_endless_trial_claim_achievement", "req_boss_endless_trial_claim_attack")
def h_endless_trial_claim(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_item(500000, 2)
        st.save()
    return ok(rewards=[])


# ---------------------------------------------------------------------------
# alliance
# ---------------------------------------------------------------------------

def _new_alliance(st, name=None, abbr=None, flag=None, flag_bg=None,
                  manifesto="", language=1, public=True, now=None) -> dict:
    now = now or int(time.time())
    aid = MOCK_AID
    return {
        "aid": aid, "name": (name or ALLIANCE_NAME)[:20], "abbr": (abbr or "MCKL")[:5],
        "flag": _as_list(flag, [1]), "flag_bg": _as_list(flag_bg, [1]), "lv": 5, "exp": 1000,
        "public": bool(public), "notice": "Welcome to %s!" % (name or ALLIANCE_NAME),
        "manifesto": manifesto or "Whiteout Survival mock alliance",
        "language": int(language or 1), "leader": MOCK_UID,
        "leader_name": st.data.get("nickname", "Dave"), "join_time": now,
        "members": [_member(now=now)], "helps": [], "science": {}, "buildings": [],
        "chests": [], "trap": {"donate": 0, "score": 0}, "applys": [], "invites": [],
    }


@handler("req_alliance_create")
def h_alliance_create(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["alliance"] = _new_alliance(
            st, name=(req or {}).get("name"), flag=(req or {}).get("flag"),
            flag_bg=(req or {}).get("flag_bg"), manifesto=(req or {}).get("manifesto", ""),
            language=(req or {}).get("language", 1), public=(req or {}).get("public", True))
        st.save()
        player = _user_alliance(st)
        alliance = _alliance_struct(st)
    push(srv, conn, "notify_alliance_init", {"player": player, "alliance": alliance})
    return ok(player=player, alliance=alliance)


@handler("req_alliance_check_name", "req_alliance_check_abbr")
def h_alliance_check_name(srv, conn, req):
    return ok()


@handler("req_alliance_join", "req_alliance_fast_join")
def h_alliance_join(srv, conn, req):
    st = srv.state
    with st.lock:
        if not st.alliance():
            st.data["alliance"] = _new_alliance(st)
        st.save()
        player = _user_alliance(st)
        alliance = _alliance_struct(st)
    push(srv, conn, "notify_alliance_init", {"player": player, "alliance": alliance})
    return ok(alliance=alliance, player=player)


@handler("req_alliance_quit", "req_alliance_dismiss")
def h_alliance_quit(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["alliance"] = None
        st.save()
        player = _user_alliance(st)
    push(srv, conn, "notify_alliance_init", {"player": player})
    return ok(player=player)


@handler("req_alliance_apply_join", "req_alliance_cancel_apply", "req_alliance_deal_apply",
         "req_alliance_invite_member", "req_alliance_deal_invite", "req_alliance_quit_and_join")
def h_alliance_join_misc(srv, conn, req):
    return ok()


@handler("req_alliance_modify_notice")
def h_alliance_modify_notice(srv, conn, req):
    st = srv.state
    with st.lock:
        a = st.alliance()
        if a is not None:
            a["notice"] = (req or {}).get("notice", a.get("notice", ""))
            st.save()
            push(srv, conn, "notify_alliance_update",
                 {"alliance": _alliance_struct(st), "members": []})
    return ok()


@handler("req_alliance_modify_name", "req_alliance_modify_abbr", "req_alliance_modify_flag",
         "req_alliance_modify_manifesto", "req_alliance_modify_language",
         "req_alliance_modify_recruit_type", "req_alliance_modify_recruit_cond",
         "req_alliance_modify_rank_name", "req_alliance_change_rank", "req_alliance_setting")
def h_alliance_modify(srv, conn, req):
    st = srv.state
    with st.lock:
        a = st.alliance()
        if a is not None:
            if "name" in (req or {}):
                a["name"] = str(req["name"])[:20]
            if "abbr" in (req or {}):
                a["abbr"] = str(req["abbr"])[:5]
            if "flag" in (req or {}):
                a["flag"] = req["flag"] if isinstance(req["flag"], list) else [req["flag"]]
            if "flag_bg" in (req or {}):
                a["flag_bg"] = req["flag_bg"] if isinstance(req["flag_bg"], list) else [req["flag_bg"]]
            if "manifesto" in (req or {}):
                a["manifesto"] = str(req["manifesto"])
            if "language" in (req or {}):
                a["language"] = int(req["language"])
            st.save()
    return ok()


@handler("req_alliance_help_all")
def h_alliance_help_all(srv, conn, req):
    st = srv.state
    with st.lock:
        a = st.alliance()
        n = len(a.get("helps", [])) if a else 0
        if a:
            a["helps"] = []
        st.add_res(101, 10)
        st.save()
    return ok(count=n, rewards=[], day_glory=n)


@handler("req_alliance_science_research", "req_alliance_science_donate",
         "req_alliance_science_diamond_donate", "req_alliance_science_recommend",
         "req_alliance_science_cancel_recommend")
def h_alliance_science(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("id") or 0)
    with st.lock:
        a = st.alliance()
        lv = 0
        if a is not None and sid:
            lv = int(a["science"].get(str(sid), 0)) + 1
            a["science"][str(sid)] = lv
            st.save()
        if sid:
            push(srv, conn, "notify_alliance_science_research_finish",
                 {"science": {"id": sid, "lv": max(lv, 1), "donate": lv}})
    return ok(multiple=1, rank_data={"rank": 1, "value": lv or 1})


@handler("req_alliance_building_add")
def h_alliance_building_add(srv, conn, req):
    st = srv.state
    bid = int((req or {}).get("bid") or 0)
    x = int((req or {}).get("x") or 597)
    y = int((req or {}).get("y") or 597)
    with st.lock:
        a = st.alliance()
        if a is not None:
            a["buildings"].append({"id": len(a["buildings"]) + 1, "x": x, "y": y,
                                   "bid": bid, "blv": 1, "ts": int(time.time())})
            st.save()
    return ok()


@handler("req_alliance_building_remove")
def h_alliance_building_remove(srv, conn, req):
    return ok()


@handler("req_alliance_building_list")
def h_alliance_building_list(srv, conn, req):
    return ok(building_type_2_list=[], bid_2_rebuild_cd=[], merged=False,
              merge_zero_ts=0, building_storage=[])


@handler("req_alliance_building_list_exist")
def h_alliance_building_list_exist(srv, conn, req):
    return ok()


@handler("req_alliance_members")
def h_alliance_members(srv, conn, req):
    st = srv.state
    a = st.alliance()
    now = int(time.time())
    members = [_member(now=now)]
    if a is not None:
        for m in a.get("members", []):
            if m.get("uid") != MOCK_UID:
                members.append(m)
    return ok(members=members)


@handler("req_alliance_member_info_by_key", "req_alliance_detail_info",
         "req_alliance_power", "req_alliance_online_info", "req_alliance_applys")
def h_alliance_info(srv, conn, req):
    return ok()


@handler("req_alliance_search_by_key", "req_alliance_search_by_key_filter")
def h_alliance_search(srv, conn, req):
    st = srv.state
    a = st.alliance()
    if a:
        return ok(alliances=[_alliance_struct(st)], aids=[int(a["aid"])])
    return ok(alliances=[], aids=[])


@handler("req_alliance_search_init")
def h_alliance_search_init(srv, conn, req):
    return ok()


@handler("req_alliance_recommend_alliance")
def h_alliance_recommend(srv, conn, req):
    st = srv.state
    if not st.alliance():
        return ok()
    return ok(alliance=_alliance_struct(st))


@handler("req_alliance_recommend_players")
def h_alliance_recommend_players(srv, conn, req):
    return ok()


@handler("req_alliance_trap_info")
def h_alliance_trap_info(srv, conn, req):
    return ok(mass_start_time=0, mass_end_time=0, cool_end_time=0, donate=0,
              total_score=0, reserve_time=0)


@handler("req_alliance_trap_start", "req_alliance_trap_buff_strengthen",
         "req_alliance_trap_join_count", "req_alliance_trap_get_personal_score_reward",
         "req_alliance_trap_batch_get_personal_score_reward", "req_alliance_trap_get_mass_record",
         "req_alliance_trap_auto_reserve")
def h_alliance_trap(srv, conn, req):
    return ok()


@handler("req_alliance_receive_chest", "req_alliance_receive_chest_by_type",
         "req_alliance_receive_chest_by_ids", "req_alliance_rank_get_rewards",
         "req_alliance_trap_get_personal_score_reward")
def h_alliance_chests(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_res(101, 20)
        st.add_item(500000, 1)
        st.save()
    return ok(rewards=[])


@handler("req_alliance_chest_set_anonymity")
def h_alliance_chest_anon(srv, conn, req):
    return ok()


@handler("req_alliance_rank_data", "req_alliance_player_rank_data",
         "req_alliance_members_power_rank", "req_alliance_members_kill_num_rank",
         "req_alliance_battle_logs", "req_alliance_dev_get_rank", "req_alliance_dev_get_daily")
def h_alliance_ranks(srv, conn, req):
    return ok()


@handler("req_alliances_info", "req_alliances_baseinfo", "req_alliances_brief_info",
         "req_alliance_get_notice_history", "req_alliance_del_notice_history",
         "req_alliance_whitelist_get")
def h_alliance_misc(srv, conn, req):
    return ok()


@handler("req_alliance_whitelist_add", "req_alliance_like_notice", "req_alliance_cur_notice_like_data",
         "req_alliance_reserve_notice", "req_alliance_cancel_reserve_notice",
         "req_alliance_change_reserve_notice", "req_alliance_get_all_reserve_notice",
         "req_alliance_get_reserve_notice_count", "req_alliance_star_history_notice",
         "req_alliance_top_history_notice", "req_alliance_history_notice_open_like")
def h_alliance_notice_misc(srv, conn, req):
    return ok()


@handler("req_alliance_world_reconn_report", "req_alliance_hall_move",
         "req_alliance_cross_capital_war_win_history", "req_alliance_send_ranks_mail",
         "req_alliance_modify_recruit_type", "req_alliance_change_leader",
         "req_alliance_replace_leader")
def h_alliance_misc2(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# VIP
# ---------------------------------------------------------------------------

@handler("req_vip_get_daily_exp")
def h_vip_daily_exp(srv, conn, req):
    st = srv.state
    now = int(time.time())
    with st.lock:
        v = st.data["vip"]
        add = 10 if v.get("get_daily_exp_ts", 0) < now - 60 else 0
        if add:
            v["vip_exp"] = int(v.get("vip_exp", 0)) + add
            v["get_daily_exp_ts"] = now
            st.save()
    push(srv, conn, "notify_vip_update", st.data["vip"])
    return ok(add_vip_exp=add, continuous_login_day=3, lv_up=False)


@handler("req_vip_get_daily_free_gift")
def h_vip_daily_gift(srv, conn, req):
    st = srv.state
    now = int(time.time())
    with st.lock:
        v = st.data["vip"]
        v["get_daily_gift_ts"] = now
        st.add_res(101, 100)
        st.save()
    push(srv, conn, "notify_vip_update", v)
    return ok(rewards=[], get_daily_gift_ts=now, uncollected_daily_gift=[])


@handler("req_vip_privilege_turntable_play_free", "req_vip_privilege_turntable_play",
         "req_vip_privilege_puzzle", "req_vip_privilege_get_red_packet_reward",
         "req_vip_recover_continuous_login", "req_vip_social_close", "req_vip_social_code",
         "req_vip_social_link")
def h_vip_misc(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# pets / experts / equipment
# ---------------------------------------------------------------------------

@handler("req_pet_upgrade")
def h_pet_upgrade(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 1)
    add = int((req or {}).get("upgrade_lv") or 1)
    with st.lock:
        pet = st.data["pets"].setdefault(str(pid), {"id": pid, "lv": 1, "star": 1, "skill_lv": 1})
        pet["lv"] = int(pet.get("lv", 1)) + max(1, add)
        st.save()
        lv = pet["lv"]
    return ok(lv=lv)


@handler("req_pet_break")
def h_pet_break(srv, conn, req):
    return ok()


@handler("req_pet_attr_wash", "req_pet_replace_attr", "req_pet_cancel_wash_attr")
def h_pet_attrs(srv, conn, req):
    return ok()


@handler("req_pet_play")
def h_pet_play(srv, conn, req):
    return ok()


@handler("req_pet_use_skill")
def h_pet_use_skill(srv, conn, req):
    return ok(reward=[])


@handler("req_pet_set_show")
def h_pet_set_show(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["misc"]["pet_show"] = (req or {}).get("pet_id", (req or {}).get("id", 0))
        st.save()
    return ok()


@handler("req_pet_domestication")
def h_pet_domestication(srv, conn, req):
    return ok()


@handler("req_pet_get_upgrade_initial_item")
def h_pet_initial_item(srv, conn, req):
    return ok()


@handler("req_pet_adventure_dispatch", "req_pet_adventure_get_reward",
         "req_pet_adventure_share_alliance_reward", "req_pet_adventure_self_share_lst")
def h_pet_adventure(srv, conn, req):
    return ok()


@handler("req_expert_unlock_room", "req_expert_send_gift", "req_expert_break",
         "req_expert_story", "req_expert_skill_research", "req_expert_skill_research_speedup",
         "req_expert_skill_cancel_research", "req_expert_skill_lv_up", "req_expert_drawing_lv_up",
         "req_expert_debris_exchange", "req_expert_drawing_onekey_lv_up", "req_expert_debut_shown",
         "req_get_expert_quest_award")
def h_expert_misc(srv, conn, req):
    st = srv.state
    eid = int((req or {}).get("id") or (req or {}).get("expert_id") or 0)
    if eid:
        with st.lock:
            e = st.data["experts"].setdefault(str(eid), {"id": eid, "lv": 1, "favour": 0, "room": 1})
            st.save()
    return ok()


@handler("req_use_expert_skill")
def h_expert_use_skill(srv, conn, req):
    return ok()


# -- hero gear / lords equipment (chief gear & charm) -------------------------

@handler("req_wear_equipment")
def h_wear_equipment(srv, conn, req):
    st = srv.state
    info = (req or {}).get("equip_info") or {}
    natural = bool(st.data.get("natural_start"))
    with st.lock:
        uid = int(info.get("uid") or 0)
        if natural:
            # natural accounts may only equip an existing owned item or convert
            # one unowned gear item from equipment.common_gear (real inventory
            # dropped by arena 800038/gear rewards) into an owned gear uid.
            eq = st.data.setdefault("equipment", {})
            gear = eq.setdefault("hero_gear", {})
            g = gear.get(str(uid)) if uid else None
            if not isinstance(g, dict):
                eid = int(info.get("eid") or 0)
                cg_raw = eq.get("common_gear")
                cg = cg_raw if isinstance(cg_raw, dict) else {}
                if uid or eid <= 0 or int(cg.get(str(eid), 0) or 0) <= 0:
                    return ok(code=3503)
                try:
                    import hero_gear as _hg
                    ecfg = (_hg.config().get("equipment") or {}).get(str(eid))
                except Exception:  # noqa: BLE001
                    ecfg = None
                if not isinstance(ecfg, dict):
                    return ok(code=3503)
                hid = int(info.get("hid") or 0)
                sid = int(info.get("sid") or 0)
                if not hid or st.hero(hid) is None or sid not in (1, 2, 3, 4):
                    return ok(code=3503)
                before_count = int(cg.get(str(eid), 0) or 0)
                if before_count <= 1:
                    cg.pop(str(eid), None)
                else:
                    cg[str(eid)] = before_count - 1
                uid = int(eq.get("next_uid") or 9001)
                while str(uid) in gear:
                    uid += 1
                eq["next_uid"] = uid + 1
                g = {"uid": uid, "eid": eid, "sid": sid, "hid": hid, "lv": 0,
                     "slv": 0, "exp": 0, "rlv": 0, "chg": False, "slv_ts": 0,
                     "rlv_ts": 0, "rstage": 0}
                gear[str(uid)] = g
                st.save()
                st.audit("equipment_wear", category="equipment",
                         before={"uid": 0, "eid": eid, "common_count": before_count},
                         after={"uid": uid, "eid": eid, "hid": hid, "sid": sid,
                                "common_count": before_count - 1},
                         detail={"natural": True, "from_common_gear": True})
                out = dict(g)
                push(srv, conn, "notify_equipment_update", {
                    "equip_common": [{"eid": eid, "count": -1}],
                    "equip_detail_change": [{"type": "add", "equip_detail": [out]}],
                })
                return ok(uid=uid)
            hid = int(info.get("hid") if info.get("hid") is not None else g.get("hid") or 0)
            if hid and st.hero(hid) is None:
                return ok(code=3503)
            sid = int(info.get("sid") if info.get("sid") is not None else g.get("sid") or 0)
            if sid and sid not in (1, 2, 3, 4):
                return ok(code=3503)
            before = {"uid": uid, "hid": int(g.get("hid") or 0), "sid": int(g.get("sid") or 0)}
            if hid:
                g["hid"] = hid
            if sid:
                g["sid"] = sid
            st.save()
            st.audit("equipment_wear", category="equipment", before=before,
                     after={"uid": uid, "hid": int(g.get("hid") or 0),
                            "sid": int(g.get("sid") or 0)}, detail={"natural": True})
            out = dict(g)
            push(srv, conn, "notify_equipment_update", {
                "equip_common": [],
                "equip_detail_change": [{"type": "update", "equip_detail": [out]}],
            })
            return ok(uid=uid)
        if not uid:
            uid = int(st.data["equipment"]["next_uid"])
            st.data["equipment"]["next_uid"] = uid + 1
        g = {"uid": uid, "eid": int(info.get("eid") or 0), "sid": int(info.get("sid") or 0),
             "hid": int(info.get("hid") or 0), "lv": 0, "slv": 0, "exp": 0, "rlv": 0,
             "chg": False, "slv_ts": 0, "rlv_ts": 0, "rstage": 0}
        st.data["equipment"]["hero_gear"][str(uid)] = g
        st.save()
    push(srv, conn, "notify_equipment_update", {
        "equip_common": [],
        "equip_detail_change": [{"type": "add", "equip_detail": [g]}],
    })
    return ok(uid=uid)


@handler("req_takeoff_equipment")
def h_takeoff_equipment(srv, conn, req):
    return ok()


@handler("req_quick_wear_equipment")
def h_quick_wear(srv, conn, req):
    if srv.state.data.get("natural_start"):
        # not implemented for natural accounts yet: never return a fake uid
        return ok(code=3503)
    return ok(uid=9000)


@handler("req_quick_takeoff_equipment")
def h_quick_takeoff(srv, conn, req):
    return ok()


@handler("req_strengthen_equipment", "req_refined_equipment", "req_equipment_break",
         "req_equipment_temper")
def h_strengthen_equipment(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 0)
    with st.lock:
        g = st.data["equipment"]["hero_gear"].get(str(uid))
        if g:
            g["lv"] = int(g.get("lv", 1)) + 1
            st.save()
    return ok()


@handler("req_equipment_strength_recast_free", "req_equipment_strength_recast",
         "req_equipment_refined_recast_free", "req_equipment_refined_recast")
def h_equipment_recast(srv, conn, req):
    return ok()


@handler("req_unlock_exclusive_equipment")
def h_unlock_exclusive(srv, conn, req):
    return ok()


@handler("req_strengthen_exclusive_equipment")
def h_strengthen_exclusive(srv, conn, req):
    return ok()


@handler("req_uplv_lords_equipment")
def h_uplv_lords_equipment(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("e_pid") or 0)
    with st.lock:
        e = st.data["equipment"]["lords"].setdefault(str(pid), {"e_pid": pid, "lv": 1, "stage": 0})
        if req.get("is_upgrade_stage"):
            e["stage"] = int(e.get("stage", 0)) + 1
        else:
            e["lv"] = int(e.get("lv", 1)) + 1
        st.save()
    return ok()


@handler("req_uplv_lords_equipment_gem", "req_set_lords_equipment_show")
def h_lords_equipment_misc(srv, conn, req):
    return ok()


@handler("req_cheat_add_all_equipment")
def h_cheat_add_equipment(srv, conn, req):
    st = srv.state
    with st.lock:
        for i in range(8):
            uid = int(st.data["equipment"]["next_uid"])
            st.data["equipment"]["next_uid"] = uid + 1
            st.data["equipment"]["hero_gear"][str(uid)] = {
                "uid": uid, "eid": 2000 + i % 8, "sid": 1 + i % 4, "hid": 50000, "lv": 10,
            }
        st.save()
    return ok()


@handler("req_cheat_equip_full")
def h_cheat_equip_full(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# items / backpack / shop
# ---------------------------------------------------------------------------

@handler("req_use_item")
def h_use_item(srv, conn, req):
    st = srv.state
    iid = int((req or {}).get("id") or 0)
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        have = st.item_count(iid)
        if have > 0:
            st.add_item(iid, -min(have, cnt))
        # most items in WOS are resource packs / speedups / chests
        st.add_res(102, 1000 * cnt)
        st.save()
    return ok(result=[])


@handler("req_batch_use_item")
def h_batch_use_item(srv, conn, req):
    st = srv.state
    if st.data.get("natural_start"):
        # legacy handler granted +1000 food regardless of items; real item-use
        # tables are not wired yet, so natural accounts get a clean rejection
        return ok(code=3503)
    with st.lock:
        for p in (req or {}).get("params") or []:
            if isinstance(p, dict) and p.get("id"):
                st.add_item(int(p["id"]), -int(p.get("count", 1)))
        st.add_res(102, 1000)
        st.save()
    return ok(result=[])


@handler("req_merge_item", "req_exchange_expire_item", "req_customize_item",
         "req_customize_item_get_free_box", "req_accumulative_select_item")
def h_item_misc(srv, conn, req):
    return ok()


@handler("req_shop_buy")
def h_shop_buy(srv, conn, req):
    st = srv.state
    shop_id = int((req or {}).get("shop_id") or 0)
    goods_id = int((req or {}).get("goods_id") or 0)
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        key = "%s:%s" % (shop_id, goods_id)
        st.data["shop"]["buys"][key] = int(st.data["shop"]["buys"].get(key, 0)) + cnt
        st.add_item(goods_id, cnt)
        st.save()
    g = {"id": goods_id, "conf_id": goods_id, "buy_count": cnt, "tag": 0, "grid_id": 1, "unlock_ts": 0}
    return ok(goods=g, new_goods=g)


@handler("req_shop_quick_buy")
def h_shop_quick_buy(srv, conn, req):
    st = srv.state
    iid = int((req or {}).get("id") or 0)
    cnt = max(1, int((req or {}).get("count") or 1))
    with st.lock:
        st.add_item(iid, cnt)
        st.save()
    return ok(result=[])


@handler("req_shop_refresh")
def h_shop_refresh(srv, conn, req):
    now = int(time.time())
    sid = int((req or {}).get("shop_id") or 0)
    return ok(info={"id": sid, "goods": [], "last_refresh_ts": now, "refresh_times": 1,
                    "first_refresh_time": now, "expert_count": 0})


@handler("req_shop_info")
def h_shop_info(srv, conn, req):
    return ok()


@handler("req_limit_time_shop_buy", "req_limit_time_shop_get_free_gift",
         "req_limit_time_shop_get_box_reward", "req_limit_time_task_get_reward",
         "req_gift_buy_free_gift", "req_exchange_cdkey", "req_exchange_activity_exchange",
         "req_exchange_activity_exchange_all")
def h_shop_extra(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_item(500000, 1)
        st.save()
    return ok()


# ---------------------------------------------------------------------------
# mail
# ---------------------------------------------------------------------------

@handler("req_mail_cover_list")
def h_mail_cover_list(srv, conn, req):
    st = srv.state
    ft = int((req or {}).get("first_type") or 0)
    begin = int((req or {}).get("beginidx") or 0)
    end = int((req or {}).get("endidx") or 50)
    with st.lock:
        mails = list(st.data["mail"]["mails"])
    covers = [_mail_cover(m) for m in mails if ft in (0, m.get("type", 1))]
    covers = covers[begin:end + 1] if end else covers[begin:]
    return ok(coverlist=covers)


@handler("req_mail_read")
def h_mail_read(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("mailid") or 0)
    with st.lock:
        for m in st.data["mail"]["mails"]:
            if int(m["id"]) == mid:
                m["read"] = True
        st.save()
    return ok()


@handler("req_mail_onekey_read")
def h_mail_onekey_read(srv, conn, req):
    st = srv.state
    with st.lock:
        for m in st.data["mail"]["mails"]:
            m["read"] = True
        st.save()
    return ok(rewards=[], readlist=[])


@handler("req_mail_receive")
def h_mail_receive(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("mailid") or 0)
    rewards = []
    hero_unlocks = []
    with st.lock:
        for m in st.data["mail"]["mails"]:
            if int(m["id"]) == mid and not m.get("collected"):
                m["collected"] = True
                m["read"] = True
                rewards = m.get("rewards") or []
                natural = bool(st.data.get("natural_start"))
                res_ids = set()
                hr = None
                if natural:
                    try:
                        import experts as _experts
                        res_ids = _experts._res_ids()
                    except Exception:  # noqa: BLE001
                        res_ids = set()
                    try:
                        import hero_recruit as _hr
                        hr = _hr
                    except Exception:  # noqa: BLE001
                        hr = None
                granted = []
                for r in rewards:
                    if isinstance(r, dict) and r.get("id") is not None:
                        iid, cnt = int(r["id"]), int(r.get("count", 1))
                        if natural and 50000 <= iid <= 51999 and hr is not None:
                            # hero card (IDType.Hero 50000..51999): unlock the
                            # hero or convert at the client recruit_return
                            res = hr.grant_hero_card(st, iid, cnt, int(time.time()))
                            if res.get("unlocked") and res.get("hero"):
                                hero_unlocks.append(res["hero"])
                                granted.append({"id": iid, "count": cnt})
                            elif int(res.get("shard_count") or 0) > 0:
                                st.add_item(int(res["shard_item"]), int(res["shard_count"]))
                                granted.append({"id": int(res["shard_item"]),
                                                "count": int(res["shard_count"])})
                            else:
                                st.add_item(iid, cnt)
                                granted.append(r)
                        elif natural and iid in res_ids:
                            # resource ids (diamonds 101, arena coin 109, ...)
                            # must go to resources + ledger, not the backpack
                            st.add_res(iid, cnt)
                            st.note_resource_reason(iid, "mail_reward")
                            granted.append(r)
                        else:
                            st.add_item(iid, cnt)
                            granted.append(r)
                    else:
                        granted.append(r)
                rewards = granted
                st.save()
                break
    for hero in hero_unlocks:
        push(srv, conn, "notify_hero_update", {"data": hero, "fragment_num": 0})
    return ok(rewards=rewards)


@handler("req_mail_collect")
def h_mail_collect(srv, conn, req):
    return ok()


@handler("req_mail_delete")
def h_mail_delete(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("mailid") or 0)
    with st.lock:
        st.data["mail"]["mails"] = [m for m in st.data["mail"]["mails"] if int(m["id"]) != mid]
        st.save()
    return ok()


@handler("req_mail_delete_by_firt_type")
def h_mail_delete_by_type(srv, conn, req):
    st = srv.state
    ft = int((req or {}).get("first_type") or 0)
    with st.lock:
        st.data["mail"]["mails"] = [m for m in st.data["mail"]["mails"] if m.get("type", 1) != ft]
        st.save()
    return ok()


@handler("req_mail_detail_info", "req_mail_cache_detail_info")
def h_mail_detail(srv, conn, req):
    return ok(detail_info=b"")


@handler("req_mail_like", "req_mail_unlike", "req_mail_like_info", "req_mail_cancel_collect",
         "req_mail_detail_info_share", "req_mail_detail_info_forward")
def h_mail_misc(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# chat / friends / social
# ---------------------------------------------------------------------------

@handler("req_chat_get_token")
def h_chat_token(srv, conn, req):
    # No real RTM backend: report a retryable rtm error so the client backs
    # off (0.5s..4s) instead of calling the native SDK login in a tight loop.
    # The chat logic channels are created by notify_chat_init, so composing
    # and sending messages still works via the sproto send response.
    return ok(rtmcode=1)


def st_token(srv):
    return srv.state.data["chat"].get("token", "MOCK_CHAT_TOKEN")


@handler("req_chat_send_kingdom", "req_chat_send_alliance", "req_chat_send_p2p",
         "req_chat_send_to_uids", "req_chat_send_room", "req_chat_send_alliance_r4",
         "req_chat_send_to_self", "req_chat_cross_capital_send_kingdom",
         "req_chat_send_emoji")
def h_chat_send(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data["chat"]["messages"].append({
            "ts": int(time.time()), "req": {k: v for k, v in (req or {}).items()
                                           if isinstance(v, (int, str, float, bool))},
        })
        st.data["chat"]["messages"] = st.data["chat"]["messages"][-200:]
        st.save()
    return ok()


@handler("req_chat_block", "req_chat_unblock", "req_chat_temporary_block", "req_chat_ban_stranger",
         "req_chat_set_reddot_ts", "req_chat_translate_feedback", "req_chat_set_p2p_history_del_ts",
         "req_chat_set_stranger_lv_limit", "req_chat_translate", "req_chat_players_info_by_key",
         "req_chat_set_recent_contact", "req_chat_clean_at", "req_chat_set_read_mark",
         "req_chat_set_show_self_skin", "req_chat_at", "req_chat_withdraw",
         "req_chat_check_p2p_limit", "req_chat_share_to_chat", "req_chat_add_unread_mark",
         "req_chat_remove_unread_mark", "req_chat_cancel_emoji")
def h_chat_misc(srv, conn, req):
    return ok()


@handler("req_chat_group_create", "req_chat_group_add_member", "req_chat_group_del_member",
         "req_chat_group_modify_name", "req_chat_group_quit", "req_chat_group_detail",
         "req_chat_login_room", "req_chat_group_change_group_owner",
         "req_chat_group_change_group_notice", "req_chat_group_del_history_notice",
         "req_chat_group_get_group_notice", "req_chat_group_get_group_notice_history",
         "req_chat_group_change_invite_review", "req_chat_group_join_friend_list")
def h_chat_group(srv, conn, req):
    return ok()


@handler("req_friend_add")
def h_friend_add(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or (req or {}).get("fid") or 200217709)
    with st.lock:
        if uid not in st.data["friends"]["friends"]:
            st.data["friends"]["friends"].append(uid)
        st.save()
    push(srv, conn, "notify_friend_add", {"uid": uid})
    return ok()


@handler("req_friend_accept", "req_friend_refuse")
def h_friend_accept(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 200217709)
    with st.lock:
        apps = st.data["friends"]["applications"]
        if uid in apps:
            apps.remove(uid)
        if uid not in st.data["friends"]["friends"]:
            st.data["friends"]["friends"].append(uid)
        st.save()
    return ok()


@handler("req_friend_del")
def h_friend_del(srv, conn, req):
    st = srv.state
    uid = int((req or {}).get("uid") or 0)
    with st.lock:
        if uid in st.data["friends"]["friends"]:
            st.data["friends"]["friends"].remove(uid)
        st.save()
    push(srv, conn, "notify_friend_del", {"uid": uid})
    return ok()


@handler("req_friend_set_apply_lv_limit", "req_friend_set_alias", "req_friend_get_alias",
         "req_friend_check_alias")
def h_friend_misc(srv, conn, req):
    return ok()


@handler("req_like_incr", "req_like_get", "req_like_incr_single_option",
         "req_like_get_all_options_value", "req_social_gift_milestone_reward",
         "req_social_gift_send", "req_social_gift_check_content", "req_social_gift_set_showcase",
         "req_social_gift_records", "req_social_gift_query_other", "req_social_gift_report",
         "req_social_gift_gift_detail", "req_social_gift_page_all_records",
         "req_social_gift_set_disclaimer")
def h_social(srv, conn, req):
    return ok()


@handler("req_favorites_single_tab_modify", "req_favorites_single_tab_del",
         "req_favorites_alliance_tab_modify", "req_favorites_alliance_tab_del",
         "req_favorites_arsenal_single_tab_modify", "req_favorites_arsenal_single_tab_del",
         "req_favorites_arsenal_alliance_tab_modify", "req_favorites_arsenal_alliance_tab_del",
         "req_favorites_triangle_alliance_tab_modify", "req_favorites_triangle_alliance_tab_del",
         "req_favorites_supremacy_single_tab_modify", "req_favorites_supremacy_single_tab_del",
         "req_favorites_supremacy_alliance_tab_modify", "req_favorites_supremacy_alliance_tab_del",
         "req_favorites_arsenal_league_single_tab_modify", "req_favorites_arsenal_league_single_tab_del",
         "req_favorites_arsenal_league_alliance_tab_modify", "req_favorites_arsenal_league_alliance_tab_del")
def h_favorites(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# player profile / rankings
# ---------------------------------------------------------------------------

def _profile(st, uid=MOCK_UID) -> dict:
    pt = st.city_point()
    return {
        "uid": uid, "nickName": st.data.get("nickname", "Dave"), "lv": 30,
        "power": int((st.data.get("misc") or {}).get("power") or live_state.compute_power(st.data)),
        "kid": live_state.WORLD_KID, "image": live_state.player_image(st.data),
        "vip": int(st.data["vip"].get("vip_lv", 5)),
        "abbr": "MOCK", "stove_lv": st.building_level(301) or 30, "language": "tr",
        "point": pt, "aid": (st.alliance() or {}).get("aid", 0),
        "abbr_alliance": (st.alliance() or {}).get("abbr", ""),
    }


@handler("req_player_detail_info", "req_player_info_by_name", "req_player_info_by_fid")
def h_player_info(srv, conn, req):
    st = srv.state
    return ok(result=_profile(st))


@handler("req_players_base_info", "req_players_base_info_with_permission",
         "req_players_info_from_kingdoms", "req_players_info_by_key")
def h_players_info(srv, conn, req):
    st = srv.state
    return ok(result=[_profile(st)], overload=0)


@handler("req_player_self_record")
def h_player_self_record(srv, conn, req):
    return ok(records=[])


@handler("req_player_other_record")
def h_player_other_record(srv, conn, req):
    return ok(player_records=[])


@handler("req_player_modify_name")
def h_player_modify_name(srv, conn, req):
    st = srv.state
    with st.lock:
        if (req or {}).get("name"):
            st.data["nickname"] = str(req["name"])[:20]
            st.data.setdefault("misc", {})["modify_name"] = True
            st.save()
    res = live_state.base_info(st.data, int(time.time()))
    res["modify_name"] = True
    return ok(result=res)


@handler("req_player_check_name")
def h_player_check_name(srv, conn, req):
    return ok()


@handler("req_player_modify_image")
def h_player_modify_image(srv, conn, req):
    """Change the player's figure/avatar (player_image_conf id: 1001/1002 chiefs,
    1003..1083 hero figures). id<=0 restores the default figure."""
    st = srv.state
    now = int(time.time())
    try:
        fid = int((req or {}).get("id") or 0)
    except (TypeError, ValueError):
        fid = 0
    if fid <= 0 or not (1001 <= fid <= 1099):
        fid = live_state.DEFAULT_IMAGE
    with st.lock:
        misc = st.data.setdefault("misc", {})
        misc["image"] = fid
        st.save()
    res = live_state.base_info(st.data, now)
    push(srv, conn, "notify_player_image_update", {"image": fid})
    push(srv, conn, "notify_player_power_update", live_state.power_update(st.data, now))
    return ok(result=res)


@handler("req_player_set_init_kid_show")
def h_player_init_kid_show(srv, conn, req):
    return ok()


@handler("req_rank_info")
def h_rank_info(srv, conn, req):
    return ok(list_info=[])


@handler("req_rank_range")
def h_rank_range(srv, conn, req):
    st = srv.state
    return ok(list_data=[], data={"key": MOCK_UID, "value": [live_state.POWER]}, rank=1)


# ---------------------------------------------------------------------------
# quests / achievements / daily / sign-in / rewards
# ---------------------------------------------------------------------------

@handler("req_achievement_info")
def h_achievement_info(srv, conn, req):
    return ok(infos=[])


@handler("req_achievement_get_reward")
def h_achievement_reward(srv, conn, req):
    st = srv.state
    aid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data["events"]["claimed"]["ach_%d" % aid] = True
        st.add_item(500000, 1)
        st.add_res(101, 50)
        st.save()
    return ok()


@handler("req_achievement_get_rank_data")
def h_achievement_rank(srv, conn, req):
    return ok()


def _legacy_claim_once(srv, name: str, reward_note: str = "") -> bool:
    """One claim per server day per endpoint for legacy reward handlers whose
    underlying gameplay is not implemented yet.  No resources/items are granted
    without a real progression source (events.claimed records the attempt)."""
    st = srv.state
    now = int(time.time())
    key = "legacy_%s_%s" % (name or "unknown", _day_key(now))
    with st.lock:
        claimed = st.data.setdefault("events", {}).setdefault("claimed", {})
        if claimed.get(key):
            return False
        claimed[key] = now
        st.save()
        st.audit("legacy_claim_no_reward", category="economy",
                 detail={"proto": name, "day": key, "note": reward_note})
    return True


@handler("req_daily_claim_slot_reward")
def h_daily_slot_reward(srv, conn, req):
    _legacy_claim_once(srv, getattr(conn, "last_proto", "req_daily_claim_slot_reward"),
                       "daily slot reward needs real slot progression")
    return ok(rewards=[])


@handler("req_daily_claim_free_reward")
def h_daily_free_reward(srv, conn, req):
    _legacy_claim_once(srv, getattr(conn, "last_proto", "req_daily_claim_free_reward"),
                       "daily free reward needs real daily task progression")
    return ok(rewards=[])


@handler("req_daily_task_activity_get_task_reward",
         "req_daily_task_activity_get_integral_reward",
         "req_sign_21day_get_reward", "req_sign_21day_get_all_reward",
         "req_seven_sign_one_click_award", "req_seven_recruit_quest_get_award",
         "req_sign_draw_get_sign_progress_reward", "req_get_chapterquest_award",
         "req_questionnaire_get_reward", "req_accumulative_collect_reward",
         "req_activity_gift_popup_claim", "req_get_active_recharge_quest_reward",
         "req_get_active_recharge_score_reward", "req_get_hang_up_reward")
def h_daily_rewards(srv, conn, req):
    # Legacy bulk reward endpoint: task/chapter/recharge progression is not
    # implemented yet, so no unearned currency is granted.
    _legacy_claim_once(srv, getattr(conn, "last_proto", "daily_reward_group"))
    return ok(rewards=[], integral=0, geted_boxid=[])


@handler("req_sign_draw_lottery_free", "req_sign_draw_lottery", "req_questionnaire_writed",
         "req_questionnaire_give_up", "req_open_hang_up_reward_view",
         "req_daily_bundle_select_hero", "req_daily_bundle_get_free_gift")
def h_daily_misc(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# generic events / activities (reward claims etc.)
# ---------------------------------------------------------------------------

_EVENT_REWARD_SUFFIXES = (
    "_get_reward", "_get_award", "_get_task_reward", "_claim_reward", "_claim",
    "_open_chest", "_progress_reward", "_get_free_gift", "_get_chest", "_get_all_chest",
    "_get_score_reward", "_get_daily_reward", "_get_milestone_reward", "_get_box_reward",
    "_one_key_claim", "_onekey_claim", "_get_reward_all", "_gain_reward",
)


def _event_reward_handler(srv, conn, req):
    # Generic event claim handler: the event's real progression/reward table is
    # not implemented; mark the claim once per server day and grant nothing.
    _legacy_claim_once(srv, getattr(conn, "last_proto", "event_reward"),
                       "generic event reward needs real event progression")
    return ok(rewards=[])


@handler("req_activity_calendar_get_data", "req_activity_drop_data", "req_activity_gift_popup_claim",
         "req_get_active_recharge_quest_reward")
def h_activity_misc(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# generic "success" families (battlefields, events, supremacy, frostfire,
# arsenal, brawl, find goods, truck, three tiles, fishing, ...)
# ---------------------------------------------------------------------------

def _ok_handler(srv, conn, req):
    return ok()


_GENERIC_PREFIXES = (
    "req_supremacy_war_", "req_frostfire_war_", "req_arsenal_", "req_brawl_war_",
    "req_base_war_", "req_find_goods_", "req_truck_escort_", "req_three_tiles_",
    "req_fishing_", "req_monopoly_", "req_linkage_", "req_balloon_", "req_red_",
    "req_anniv_", "req_puzzle_", "req_ramadan_", "req_icebound_", "req_duck_",
    "req_fes_", "req_festival_", "req_fortune_", "req_recharge_", "req_slot_",
    "req_frozen_", "req_thanksgiving_", "req_capital_war_", "req_cross_capital_",
    "req_cross_most_lords_", "req_climbtower_", "req_homeland_", "req_daybreak_",
    "req_skin_", "req_dress_", "req_migrant_", "req_matching_pairs_", "req_piece_",
    "req_mobilization_", "req_alliance_showdown_", "req_alliance_duel_",
    "req_alliance_arsenal_", "req_alliance_trap_", "req_fire_crystal_", "req_refine_science_",
    "req_spar_science_", "req_spar_laboratory_", "req_spar_purify_", "req_refine_",
    "req_arena_cheat_",
)


def _register_generic():
    # Register a generic ok() handler for every not-yet-covered protocol whose
    # name matches one of the event/battlefield/feature prefixes.
    import json as _json
    cat = Path = __import__("pathlib").Path
    root = cat(__file__).resolve().parent.parent
    p = root / "research" / "endpoints_catalog.json"
    if not p.exists():
        return
    try:
        data = _json.loads(p.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return
    for e in data.get("endpoints", []):
        if e.get("kind") != "c2s":
            continue
        n = e.get("name", "")
        if n in HANDLERS:
            continue
        if n.startswith(_GENERIC_PREFIXES) or n.endswith(_EVENT_REWARD_SUFFIXES):
            HANDLERS[n] = _event_reward_handler if n.endswith(_EVENT_REWARD_SUFFIXES) else _ok_handler
            GENERIC.add(n)


_register_generic()


# ---------------------------------------------------------------------------
# cheat/state helpers (useful for manual tests)
# ---------------------------------------------------------------------------

@handler("req_cheat_set_hero_lev")
def h_cheat_set_hero_lev(srv, conn, req):
    st = srv.state
    hid = int((req or {}).get("id") or 50000)
    lev = int((req or {}).get("lev") or 30)
    with st.lock:
        h = _hero_or_new(st, hid)
        h["lev"] = lev
        st.data["heroes"][str(hid)] = h
        st.save()
    return ok()


@handler("req_cheat_set_guide_step")
def h_cheat_set_guide_step(srv, conn, req):
    return ok()


@handler("req_cheat_send_mail")
def h_cheat_send_mail(srv, conn, req):
    rewards = []
    raw = (req or {}).get("reward") or []
    items = list(raw.values()) if isinstance(raw, dict) else list(raw)
    for it in items:
        if isinstance(it, dict) and "id" in it:
            rewards.append({"id": it["id"], "count": it.get("count", 1)})
    add_mail(srv, title="Mock Mail", content=(req or {}).get("content", ""), rewards=rewards)
    st = srv.state
    push(srv, conn, "notify_new_mail_syn",
         {"mail_cover_info": _mail_cover(st.data["mail"]["mails"][-1])})
    return ok()


@handler("req_cheat_unlock_expert")
def h_cheat_unlock_expert(srv, conn, req):
    st = srv.state
    eid = int((req or {}).get("expert_id") or 1)
    with st.lock:
        st.data["experts"][str(eid)] = {"id": eid, "lv": 1, "favour": int((req or {}).get("favour") or 0), "room": 1}
        st.save()
    return ok()


@handler("req_cheat_pet_unlock")
def h_cheat_pet_unlock(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 1)
    with st.lock:
        st.data["pets"].setdefault(str(pid), {"id": pid, "lv": 1, "star": 1, "skill_lv": 1})
        st.save()
    return ok()


@handler("req_cheat_refresh_resource", "req_cheat_refresh_monster",
         "req_cheat_wormhole_jumping", "req_cheat_go_home", "req_cheat_switch_wormhole",
         "req_cheat_refresh_activity_event", "req_cheat_remove_fog")
def h_cheat_world(srv, conn, req):
    return ok()


@handler("req_cheat_set_pass_checkpoint", "req_cheat_finish_chapter",
         "req_cheat_finish_chapterquest", "req_cheat_finish_all_chapter_quests",
         "req_cheat_finish_all_daily_quest", "req_cheat_new_quest",
         "req_cheat_restart_chapter_quest", "req_cheat_triger_quest_processs",
         "req_cheat_set_quest_processs", "req_cheat_finish_growth_quest",
         "req_cheat_pass_chapter_level")
def h_cheat_quests(srv, conn, req):
    return ok()


@handler("req_cheat_recharge")
def h_cheat_recharge(srv, conn, req):
    st = srv.state
    with st.lock:
        st.add_res(101, 10000)
        st.data["misc"]["total_recharge"] = int(st.data["misc"].get("total_recharge", 0)) + 100
        st.save()
    return ok()


@handler("req_cheat_add")
def h_cheat_add(srv, conn, req):
    # req_cheat_add data: array of {id, count} item grants (resource or item ids)
    st = srv.state
    with st.lock:
        for it in (req or {}).get("data") or []:
            if isinstance(it, dict):
                iid = int(it.get("id") or 0)
                cnt = int(it.get("count") or 0)
                if iid in (101, 102, 103, 104, 105):
                    st.add_res(iid, cnt)
                else:
                    st.add_item(iid, cnt)
        st.save()
    return ok()


@handler("req_cheat_echo")
def h_cheat_echo(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# stateful engine for the remaining families (events/seasonal/rewards/
# speedups/trade/shop/decoration/alliance wars) -- see tools/features_more.py
# ---------------------------------------------------------------------------
import features_more  # noqa: E402,F401
