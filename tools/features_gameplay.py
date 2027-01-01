"""Gameplay handlers: teleports, online rewards, alliance donations, item use
(chest/key/shield), pets, opinion (satisfaction) and lords equipment push.

Imported by mock_server after features_live so its @hl handlers take precedence.
"""
from __future__ import annotations

import random
import time

import features
import features_live
import live_state
from features import MOCK_AID, MOCK_UID, ok, push  # noqa: F401

UPDATED: set[str] = set()


# --- shop: add cheap resource/gem goods to every store tab (real goods ids
# from shop_catalog.json so the client resolves icons/prices from its config).
def _cheap_shop_pool() -> list[dict]:
    cat = features_live._shop_catalog()
    pool, seen = [], set()
    for group in ("stores", "fixed"):
        for slist in (cat.get(group) or {}).values():
            for it in slist or []:
                try:
                    cid = int(it["conf_id"])
                    cur = int(it.get("currency") or 0)
                    price = int(it.get("price") or 0)
                except Exception:  # noqa: BLE001
                    continue
                if cur in (101, 102, 103, 104, 105) and 0 < price <= 300000 and cid not in seen:
                    seen.add(cid)
                    pool.append(it)
    pool.sort(key=lambda x: int(x.get("price") or 0))
    return pool[:28]


_orig_shop_items = features_live._shop_items


def _shop_items_with_cheap(store_id: int) -> list[dict]:
    items = list(_orig_shop_items(store_id) or [])
    # Crystal/spar shop 1101 and SLG 3 League shop 2601 keep their real config
    # goods only (100081/100083 exchange; SLG3 League Coin 700101 goods).
    if int(store_id or 0) in (1101, 2601):
        return items
    pool = _cheap_shop_pool()
    if not pool:
        return items
    start = (int(store_id or 0) * 5) % len(pool)
    extras = [pool[(start + i) % len(pool)] for i in range(min(6, len(pool)))]
    if not items:
        return extras
    have = {int(x["conf_id"]) for x in items}
    items = items[:12] + [x for x in extras if int(x["conf_id"]) not in have]
    return items


features_live._shop_items = _shop_items_with_cheap


def hl(*names):
    def deco(fn):
        for n in names:
            features.HANDLERS[n] = fn
            features.GENERIC.discard(n)
            UPDATED.add(n)
        return fn
    return deco


def _now() -> int:
    return int(time.time())


def _city_obj(st, kid: int = None) -> dict:
    kid = live_state.WORLD_KID if kid is None else kid
    cp = st.city_point()
    return {"point": {"x": int(cp["x"]), "y": int(cp["y"])}, "type": 1, "id": 1,
            "map_city": {"uid": MOCK_UID, "lv": int(st.building_level(301) or 30),
                         "nickName": st.data.get("nickname", "Dave"), "aid": 0,
                         "abbr": "MOCK", "kid": kid}}


def _do_move_city(srv, conn, x: int, y: int) -> dict:
    st = srv.state
    x = max(1, min(1022, int(x)))
    y = max(1, min(1022, int(y)))
    old = dict(st.city_point())
    with st.lock:
        st.set_city_point(x, y)
        st.save()
    kid = live_state.WORLD_KID
    push(srv, conn, "notify_world_mapobj_del",
         {"point": {"x": int(old["x"]), "y": int(old["y"])}, "kid": kid, "type": 1, "lod": 0})
    push(srv, conn, "notify_world_mapobj_add",
         {"obj": _city_obj(st, kid), "kid": kid, "lod": 0})
    return {"x": x, "y": y}


@hl("req_world_move_city")
def h_world_move_city(srv, conn, req):
    pt = (req or {}).get("point") or {"x": 512, "y": 512}
    p = _do_move_city(srv, conn, pt.get("x", 512), pt.get("y", 512))
    return ok(point=p)


@hl("req_world_random_move_city")
def h_world_random_move_city(srv, conn, req):
    # random relocation around the kingdom center (like the real random teleport)
    rx = 512 + random.randint(-40, 40)
    ry = 512 + random.randint(-40, 40)
    p = _do_move_city(srv, conn, rx, ry)
    return ok(point=p)


@hl("req_world_wormhole_jumping_random")
def h_wormhole_random(srv, conn, req):
    rx = 512 + random.randint(-60, 60)
    ry = 512 + random.randint(-60, 60)
    _do_move_city(srv, conn, rx, ry)
    return ok(jump_time=10)


@hl("req_world_wormhole_jumping_to_point", "req_world_gohome_to_point")
def h_wormhole_to_point(srv, conn, req):
    pt = (req or {}).get("point") or {"x": 512, "y": 512}
    _do_move_city(srv, conn, pt.get("x", 512), pt.get("y", 512))
    return ok()


# ---------------------------------------------------------------------------
# online rewards
# ---------------------------------------------------------------------------

@hl("req_receive_online_reward")
def h_receive_online_reward(srv, conn, req):
    """Online reward chest: one claim per 60 s of server time (cooldown tracked
    in state so reconnects/duplicate requests cannot farm it)."""
    st = srv.state
    now = _now()
    rewards = [{"id": 102, "count": 2000}, {"id": 103, "count": 2000}]
    with st.lock:
        o = st.data.setdefault("online_reward", {})
        next_ts = int(o.get("next_ts") or 0)
        if now < next_ts:
            # cooldown still running: nothing is granted
            return ok(online_reward=[], receive_start_time=next_ts, reward_duration=60)
        o["claims"] = int(o.get("claims", 0)) + 1
        o["last_claim"] = now
        o["next_ts"] = now + 60
        for rw in rewards:
            st.add_res(int(rw["id"]), int(rw["count"]))
        st.note_resource_reason(102, "online_reward")
        st.note_resource_reason(103, "online_reward")
        st.save()
        st.audit("online_reward_claim", category="economy", after=rewards,
                 detail={"claims": o["claims"], "next_ts": o["next_ts"]})
        try:
            import daily as _daily
            _daily.add_progress(st, "online_reward", 1, now)
        except Exception:  # noqa: BLE001
            pass
    push(srv, conn, "notify_resource_update", {"type": "add", "data": rewards})
    return ok(online_reward=rewards, receive_start_time=o["next_ts"], reward_duration=60)


# ---------------------------------------------------------------------------
# alliance science donation (contribution)
# ---------------------------------------------------------------------------

def _i(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def _donate(srv, conn, req, diamond: bool):
    """Alliance science donation: real cost/progress config (alliance_tech.py)."""
    import alliance_tech
    st = srv.state
    sid = _i((req or {}).get("id") or 0)
    lvl = _i((req or {}).get("level") or 0)
    res = alliance_tech.donate(st, sid, lvl, diamond)
    if int(res.get("code") or 0) != 0:
        return ok(code=int(res.get("code")), multiple=1,
                  rank_data={"rank": 1, "value": int(res.get("value") or 0)})
    try:
        import slg3_league as _slg3
        _slg3.on_hook(st, "alliance_donate", 1)
    except Exception:  # noqa: BLE001
        pass
    if res.get("completed"):
        try:
            push(srv, conn, "notify_alliance_science_research_finish",
                 {"science": {"id": sid, "lv": int(res.get("level") or 0),
                              "donate": int(res.get("progress") or 0)}})
        except Exception:  # noqa: BLE001
            pass
    return ok(multiple=1, rank_data={"rank": 1, "value": int(res.get("points") or 0)})


@hl("req_alliance_science_donate")
def h_alliance_science_donate(srv, conn, req):
    return _donate(srv, conn, req, False)


@hl("req_alliance_science_diamond_donate")
def h_alliance_science_diamond_donate(srv, conn, req):
    return _donate(srv, conn, req, True)


# ---------------------------------------------------------------------------
# item use: chests/keys grant rewards (client plays reward animation when the
# response `result` list is non-empty) and shield items activate a shield.
# ---------------------------------------------------------------------------

SHIELD_ITEM_IDS = set(range(200101, 200107)) | set(range(200301, 200307)) | \
    set(range(200401, 200407)) | set(range(200501, 200507))
CHEST_REWARDS = [
    {"id": 101, "count": 50}, {"id": 102, "count": 5000}, {"id": 103, "count": 5000},
    {"id": 104, "count": 2000}, {"id": 105, "count": 1000}, {"id": 100001, "count": 5},
    {"id": 100002, "count": 5},
]


@hl("req_use_item")
def h_use_item(srv, conn, req):
    st = srv.state
    req = req or {}
    iid = int(req.get("id") or 0)
    cnt = max(1, int(req.get("count") or 1))
    now = _now()
    have = st.item_count(iid)
    if st.data.get("natural_start") and iid in (700016, 700017, 700018, 700019):
        # Polar Expedition (Journey of Light) Radiance chests open with the
        # active reward group's chest_reward table.
        import polar_expedition
        return polar_expedition.open_chest(srv, conn, req)
    if iid <= 0 or have <= 0:
        return {"code": 0, "result": []}
    use = min(have, cnt)
    rewards = []
    with st.lock:
        st.add_item(iid, -use)
        if iid in SHIELD_ITEM_IDS:
            dur = 8 * 3600
            if iid % 10 >= 4:
                dur = 24 * 3600
            elif iid % 10 >= 2:
                dur = 3 * 3600
            misc = st.data.setdefault("misc", {})
            misc["shield_end_ts"] = max(int(misc.get("shield_end_ts") or 0), now) + dur * use
            st.save()
            return ok(result=[])
        n = min(4, max(2, use + 1))
        for rw in random.sample(CHEST_REWARDS, n):
            amount = int(rw["count"]) * use
            if int(rw["id"]) < 100000:
                st.add_res(int(rw["id"]), amount)
            else:
                st.add_item(int(rw["id"]), amount)
            rewards.append({"id": int(rw["id"]), "count": amount})
        st.save()
    push(srv, conn, "notify_resource_update", {"type": "add", "data": rewards})
    return ok(result=rewards)


# ---------------------------------------------------------------------------
# pets (legacy placeholder handlers; overridden by tools/pets.py, which is
# imported after this module by mock_server and registers real config-driven
# upgrade/break/refinement/domestication/skill handlers)
# ---------------------------------------------------------------------------

def _pet(st, pid: int) -> dict:
    pets = st.data.setdefault("pets", {})
    p = pets.get(str(pid))
    if not isinstance(p, dict):
        p = {"id": pid, "lv": 1, "break_lv": 0, "attr": [], "wash_attr": [],
             "is_unlock": True,
             "pet_domestication_info": {"type": 1, "last_time": 0, "count": 0,
                                        "value": 0, "total_count": 0}}
        pets[str(pid)] = p
    p.setdefault("is_unlock", True)
    return p


@hl("req_pet_upgrade")
def h_pet_upgrade(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 55001)
    tgt = int((req or {}).get("upgrade_lv") or 0)
    with st.lock:
        p = _pet(st, pid)
        cur = int(p.get("lv", 1))
        new_lv = min(150, tgt if tgt > cur else cur + max(1, tgt or 1))
        p["lv"] = new_lv
        st.save()
    push(srv, conn, "notify_pet_update", {"info": p})
    return ok(lv=new_lv)


@hl("req_pet_break")
def h_pet_break(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 55001)
    with st.lock:
        p = _pet(st, pid)
        p["break_lv"] = min(14, int(p.get("break_lv", 0)) + 1)
        st.save()
    push(srv, conn, "notify_pet_update", {"info": p})
    return ok(break_lv=int(p["break_lv"]))


@hl("req_pet_attr_wash")
def h_pet_attr_wash(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 55001)
    attrs = [{"id": 101, "value": 120}, {"id": 102, "value": 120}]
    with st.lock:
        p = _pet(st, pid)
        p["wash_attr"] = attrs
        st.save()
    return ok(pet_attr=attrs)


@hl("req_pet_replace_attr")
def h_pet_replace_attr(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 55001)
    with st.lock:
        p = _pet(st, pid)
        p["attr"] = list(p.get("wash_attr") or [])
        st.save()
    push(srv, conn, "notify_pet_update", {"info": p})
    return ok()


@hl("req_pet_cancel_wash_attr")
def h_pet_cancel_wash_attr(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 55001)
    with st.lock:
        p = _pet(st, pid)
        p["wash_attr"] = []
        st.save()
    return ok()


@hl("req_pet_use_skill")
def h_pet_use_skill(srv, conn, req):
    st = srv.state
    rewards = [{"id": 102, "count": 100}, {"id": 103, "count": 100}]
    with st.lock:
        for rw in rewards:
            st.add_res(int(rw["id"]), int(rw["count"]))
        st.save()
    return ok(reward=rewards)


@hl("req_pet_play")
def h_pet_play(srv, conn, req):
    st = srv.state
    st.data.setdefault("misc", {})["pet_play_ts"] = _now()
    st.save()
    return ok(reward=[{"id": 102, "count": 50}])


@hl("req_pet_domestication")
def h_pet_domestication(srv, conn, req):
    st = srv.state
    req = req or {}
    pid = int(req.get("id") or 55001)
    now = _now()
    with st.lock:
        p = _pet(st, pid)
        info = p.setdefault("pet_domestication_info", {"type": 1, "last_time": 0, "count": 0, "value": 0, "total_count": 0})
        info["last_time"] = now
        info["count"] = int(info.get("count", 0)) + 1
        info["value"] = int(info.get("value", 0)) + int(req.get("value") or 1)
        st.save()
    return ok(last_time=now, count=int(info["count"]), is_finish=True, is_unlock=True)


@hl("req_pet_set_show")
def h_pet_set_show(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("id") or 0)
    with st.lock:
        st.data.setdefault("misc", {})["pet_show"] = pid
        _pet(st, pid or 55001)
        st.save()
    push(srv, conn, "notify_pet_ex_info", {"info": live_state.pet_ex_push(st.data)["info"]})
    return ok()


@hl("req_pet_get_upgrade_initial_item")
def h_pet_initial_item(srv, conn, req):
    return ok()


# ---------------------------------------------------------------------------
# leaderboards (req_rank_info / req_rank_range / req_search_rank)
# ---------------------------------------------------------------------------

def _rank_score(st, rtype: int) -> int:
    if int(rtype or 0) in (0, 1):
        return int(live_state.compute_power(st.data))
    return int(1000000 + int(rtype or 0) * 137)


@hl("req_rank_info")
def h_rank_info(srv, conn, req):
    st = srv.state
    now = _now()
    types = []
    raw = (req or {}).get("list_type") or []
    if isinstance(raw, dict):
        raw = list(raw.values())
    for it in raw:
        if isinstance(it, dict):
            types.append(int(it.get("type") or 0))
        elif isinstance(it, (int, float)):
            types.append(int(it))
    if not types:
        types = [0]
    infos = []
    for t in types[:20]:
        score = _rank_score(st, t)
        infos.append({
            "type": t, "ext": {}, "top": {"key": 200217708, "value": [score + 5000, now]},
            "self_rank": 1, "count": 3, "self_value": [score, now],
        })
    return ok(list_info=infos)


@hl("req_rank_range")
def h_rank_range(srv, conn, req):
    st = srv.state
    now = _now()
    t = int((req or {}).get("type") or 0)
    score = _rank_score(st, t)
    rows = [
        {"key": MOCK_UID, "value": [score, now]},
        {"key": 200217708, "value": [int(score * 0.72), now]},
        {"key": 200217709, "value": [int(score * 0.65), now]},
        {"key": 200217710, "value": [int(score * 0.51), now]},
        {"key": 200217711, "value": [int(score * 0.4), now]},
    ]
    rows.sort(key=lambda r: -int(r["value"][0]))
    return ok(list_data=rows, data=rows[0], rank=1)


@hl("req_search_rank")
def h_search_rank(srv, conn, req):
    st = srv.state
    t = int((req or {}).get("type") or 0)
    score = _rank_score(st, t)
    return ok(data={"key": MOCK_UID, "value": [score, _now()]}, rank=1)


# ---------------------------------------------------------------------------
# mail list / type counts / detail
# ---------------------------------------------------------------------------

def mail_type_infos(data: dict) -> list[dict]:
    groups = {}
    for m in (data.get("mail") or {}).get("mails") or []:
        t = int(m.get("type", 1))
        g = groups.setdefault(t, {"type": t, "num": 0, "un_readnum": 0,
                                  "can_get_attach": 0, "read_time": 0, "last_time": 0,
                                  "del_count": 0})
        g["num"] += 1
        if not m.get("read"):
            g["un_readnum"] += 1
        if m.get("rewards") and not m.get("collected"):
            g["can_get_attach"] += 1
        g["last_time"] = max(g["last_time"], int(m.get("ts", 0)))
    return list(groups.values())


@hl("req_mail_type_info")
def h_mail_type_info(srv, conn, req):
    infos = mail_type_infos(srv.state.data)
    push(srv, conn, "notify_mail_type_info_syn", {"infolist": infos})
    return ok()


@hl("req_mail_detail_info", "req_mail_cache_detail_info")
def h_mail_detail(srv, conn, req):
    st = srv.state
    mid = int((req or {}).get("mailid") or (req or {}).get("id") or 0)
    text = ""
    content_obj = None
    for m in st.data.get("mail", {}).get("mails", []):
        if int(m.get("id", 0)) == mid:
            text = "%s\n%s" % (m.get("title", ""), m.get("content", ""))
            content_obj = m.get("content_obj")
            break
    if isinstance(content_obj, (bytes, bytearray)):
        return ok(detail_info=bytes(content_obj))
    if content_obj is not None:
        try:
            import base64
            import msgpack_min
            out_obj = content_obj
            sub = content_obj.get("content") if isinstance(content_obj, dict) else None
            if isinstance(sub, dict) and isinstance(sub.get("battle_result_b64"), str):
                raw = base64.b64decode(sub.get("battle_result_b64") or "")
                new_sub = {k: v for k, v in sub.items() if k != "battle_result_b64"}
                new_sub["battle_result"] = raw
                out_obj = dict(content_obj)
                out_obj["content"] = new_sub
            return ok(detail_info=msgpack_min.pack(out_obj))
        except Exception:  # noqa: BLE001
            pass
    return ok(detail_info=text.encode("utf-8"))


# ---------------------------------------------------------------------------
# public opinion / satisfaction (Suggestion Box)
# ---------------------------------------------------------------------------

@hl("req_process_opinion")
def h_process_opinion(srv, conn, req):
    st = srv.state
    req = req or {}
    now = _now()
    with st.lock:
        op = live_state.opinion_ensure(st.data)
        ids = [int(x) for x in (req.get("ids") or [])]
        done = []
        left = []
        for letter in op["opinion_list"]:
            if not ids or int(letter.get("id")) in ids:
                done.append(letter)
            else:
                left.append(letter)
        op["opinion_list"] = left
        gain = 5 * max(1, len(done))
        op["satisfaction"] = min(100, int(op.get("satisfaction", 0)) + gain)
        op["max_satisfaction"] = max(int(op.get("max_satisfaction", 0)), int(op["satisfaction"]))
        st.save()
    sample = (done[0] if done else {"id": 0, "type": 1, "sid": 1, "img_id": 1, "name_id": 1,
                                    "content_id": 1, "is_anonymity": False, "choice_id": 0, "select_id": 0})
    push(srv, conn, "notify_opinion_update", {
        "opinion": sample, "satisfaction": int(op["satisfaction"]),
        "max_satisfaction": int(op["max_satisfaction"]), "emergency_end_cd": 0,
        "satisfaction_history": list(op.get("satisfaction_history") or [])})
    return ok()


@hl("req_trigger_opinion")
def h_trigger_opinion(srv, conn, req):
    st = srv.state
    req = req or {}
    with st.lock:
        op = live_state.opinion_ensure(st.data)
        nid = int(op.get("next_id", 1))
        op["next_id"] = nid + 1
        op["opinion_list"].insert(0, {
            "id": nid, "type": int(req.get("type") or 1), "sid": int(req.get("sid") or 1),
            "img_id": 1, "name_id": 1, "content_id": int(req.get("content_id") or 1),
            "is_anonymity": bool(req.get("is_anonymity")), "choice_id": int(req.get("choice_id") or 0),
            "select_id": 0})
        st.save()
    return ok()


# ---------------------------------------------------------------------------
# lords equipment (chief gear) upgrade -> state + push
# ---------------------------------------------------------------------------

@hl("req_uplv_lords_equipment")
def h_uplv_lords_equipment(srv, conn, req):
    st = srv.state
    pid = int((req or {}).get("e_pid") or 1)
    try:
        import mobilization as _mob
        before_score = _mob.compute_equip_score(st.data)
    except Exception:  # noqa: BLE001
        _mob, before_score = None, 0
    with st.lock:
        eq = st.data.setdefault("equipment", {})
        lords = eq.setdefault("lords", {})
        cur = lords.setdefault(str(pid), {"e_pid": pid, "lv": 1, "stage": 0})
        cur["lv"] = int(cur.get("lv", 1)) + 1
        cur["equip_id"] = live_state.LORDS_EQUIP_MAX.get(pid)
        st.save()
    if _mob is not None:
        try:
            delta = _mob.compute_equip_score(st.data) - before_score
            if delta > 0:
                _mob.on_equip_score_delta(st, delta)
        except Exception:  # noqa: BLE001
            pass
    push(srv, conn, "notify_lords_equipment_info", live_state.lords_equipment_push(st.data))
    return ok()


@hl("req_uplv_lords_equipment_gem")
def h_uplv_lords_equipment_gem(srv, conn, req):
    st = srv.state
    try:
        import mobilization as _mob
        before = _mob.compute_gem_score(st.data)
    except Exception:  # noqa: BLE001
        _mob, before = None, 0
    with st.lock:
        st.save()
    if _mob is not None:
        try:
            delta = _mob.compute_gem_score(st.data) - before
            if delta > 0:
                _mob.on_gem_score_delta(st, delta)
        except Exception:  # noqa: BLE001
            pass
    push(srv, conn, "notify_lords_equipment_info", live_state.lords_equipment_push(st.data))
    return ok()


@hl("req_set_lords_equipment_show")
def h_set_lords_equipment_show(srv, conn, req):
    st = srv.state
    with st.lock:
        st.data.setdefault("equipment", {})["lords_show"] = bool((req or {}).get("show"))
        st.save()
    return ok()
