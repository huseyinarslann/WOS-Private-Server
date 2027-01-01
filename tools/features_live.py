"""Live-client corrective handlers (overrides minimal mock handlers).

Focus: make the features the user actually taps in the Android client work:
building queue/upgrade, survivor assignment + furniture workstations, troops
(train/upgrade/finish), adventure PVE (Kesif/kasif) + intelligence battles,
world marches (gather/attack/scout lifecycle), VIP state, chat send responses.

Imported by mock_server after features_war so its handlers take precedence.
"""
from __future__ import annotations

import time

import features
import live_state
from features import MOCK_AID, MOCK_SERVER_ID, MOCK_UID, ok, push

UPDATED: set[str] = set()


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


def _push(srv, conn, name, data):
    try:
        srv.send_push(conn, name, data)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[live-push] %s failed: %r" % (name, e))
        except Exception:  # noqa: BLE001
            pass


# ===========================================================================
# chat send (kingdom / alliance / etc.) — response needs mid + msg echo
# ===========================================================================

def _chat_store(srv, req):
    st = srv.state
    now = _now()
    req = req or {}
    msg = str(req.get("msg") or "")
    attrs = str(req.get("attrs") or "")
    with st.lock:
        ch = st.data.setdefault("chat", {})
        n = int(ch.get("next_mid") or (len(ch.get("messages", [])) + 1))
        ch["next_mid"] = n + 1
        mid = "m%d_%d" % (now, n)
        entry = {
            "mid": mid, "ts": now, "uid": MOCK_UID, "name": st.data.get("nickname", "Dave"),
            "msg": msg, "attrs": attrs, "proto": "chat",
        }
        msgs = ch.setdefault("messages", [])
        msgs.append(entry)
        if len(msgs) > 300:
            del msgs[:-300]
        st.save()
    return mid, msg, now


@hl("req_chat_send_kingdom", "req_chat_cross_capital_send_kingdom")
def h_chat_send_kingdom(srv, conn, req):
    mid, msg, now = _chat_store(srv, req)
    return ok(rtmcode=0, mid=mid, msg=msg, broadcast_ts=now)


@hl("req_chat_send_alliance", "req_chat_send_alliance_r4", "req_chat_send_room")
def h_chat_send_alliance(srv, conn, req):
    mid, msg, _now_ = _chat_store(srv, req)
    return ok(rtmcode=0, mid=mid, msg=msg)


@hl("req_chat_send_p2p")
def h_chat_send_p2p(srv, conn, req):
    mid, msg, _now_ = _chat_store(srv, req)
    return ok(rtmcode=0, mid=mid, msg=msg, lv_limit=0)


@hl("req_chat_send_to_uids")
def h_chat_send_to_uids(srv, conn, req):
    mid, msg, _now_ = _chat_store(srv, req)
    return ok(rtmcode=0, mid=mid, msg=msg, beblocklist=[], lv_limit=[])


@hl("req_chat_send_to_self")
def h_chat_send_to_self(srv, conn, req):
    mid, _msg, _now_ = _chat_store(srv, req)
    return ok(rtmcode=0, mid=mid)


# ===========================================================================
# building queue / upgrade / speedup / cancel / help
# ===========================================================================

DEFAULT_BUILD_TIME = 12


def _queues(st) -> dict:
    q = st.data.get("queues")
    if not isinstance(q, dict) or "map" not in q:
        q = live_state.default_queues()
        st.data["queues"] = q
    return q


def _idle_building_queue(st) -> dict | None:
    q = _queues(st)
    for ent in q["map"].values():
        base = ent.get("base") or {}
        if int(base.get("qtype", 1)) == 1 and int(ent.get("status", 1)) == 1:
            return ent
    return None


def _finish_building_queue(srv, conn, qid: int, now: int | None = None):
    """Complete one building queue and return pushes to send after state save."""
    st = srv.state
    now = now or _now()
    pushes = []
    with st.lock:
        q = _queues(st)
        ent = q["map"].get(str(qid)) or q["map"].get(qid)
        if not ent or int(ent.get("status", 1)) != 2:
            return pushes
        bid = int(ent.get("bid") or 0)
        target_lv = int(ent.get("target_lv") or 0)
        ent["status"] = 1
        ent["end_time"] = 0
        ent["total_time"] = 0
        ent["bid"] = 0
        ent["target_lv"] = 0
        ent["base_lv"] = 0
        ent["help_id"] = 0
        ent.pop("_paid", None)
        pushes.append(("notify_queue_timeout", {"qid": int(ent["qid"])}))
        if bid:
            b = st.data["buildings"].get(str(bid))
            if b is not None:
                old_lv = int(b.get("lv", 1))
                b["lv"] = max(int(b.get("lv", 1)), target_lv or (int(b.get("lv", 1)) + 1))
                b["status"] = 0
                b["qid"] = 0
                live_state.sync_furniture(st.data)
                pushes.append(("notify_building_upgrade_finish", {
                    "bid": bid, "lv": int(b["lv"]), "furniture_list": b.get("furniture", []),
                }))
                st.audit("building_upgrade_finish", category="city",
                         before={"bid": bid, "lv": old_lv, "base_lv": int(ent.get("base_lv") or old_lv)},
                         after={"bid": bid, "lv": int(b["lv"])},
                         detail={"qid": int(ent.get("qid") or qid)})
                try:
                    import daily as _daily
                    _daily.add_progress(st, "build_upgrade", 1, now)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    import target_integral as _ti
                    _ti.on_building_power(
                        st, _building_power(bid, int(b["lv"])) - _building_power(bid, old_lv), now)
                except Exception:  # noqa: BLE001
                    pass
        st.save()
    return pushes


def _do_pushes(srv, conn, pushes):
    for name, data in pushes:
        _push(srv, conn, name, data)


_BUILD_LEVELS = None


def _build_cfg() -> dict:
    global _BUILD_LEVELS
    if _BUILD_LEVELS is None:
        p = _Path(__file__).resolve().parent / "build_levels.json"
        try:
            _BUILD_LEVELS = json.loads(p.read_text("utf-8")).get("buildings", {})
        except Exception:  # noqa: BLE001
            _BUILD_LEVELS = {}
    return _BUILD_LEVELS


def _building_power(bid: int, lv: int) -> int:
    """Per-level building power from build_levels.json (0 if unknown)."""
    try:
        b = _build_cfg().get(str(int(bid))) or {}
        row = (b.get("levels") or {}).get(str(int(lv))) or {}
        return int(row.get("power") or 0)
    except Exception:  # noqa: BLE001
        return 0


def _build_duration(cost_time: int, data: dict | None = None, attr: str | None = None) -> int:
    """Real config costTime scaled for single-player playability (env-tunable);
    optional alliance-science speed bonus (`attr`) applied to the scaled seconds."""
    import os
    try:
        scale = float(os.environ.get("WOS_BUILD_TIME_SCALE", "0.01"))
    except ValueError:
        scale = 0.01
    try:
        cap = int(os.environ.get("WOS_BUILD_TIME_CAP", "300"))
    except ValueError:
        cap = 300
    t = max(1, int(round(int(cost_time) * scale)))
    if cap > 0:
        t = min(t, cap)
    if data is not None and attr:
        try:
            import alliance_science
            t = alliance_science.apply_speed(data, attr, t)
        except Exception:  # noqa: BLE001
            pass
    return max(1, t)


_RES_KEYS = ("101", "102", "103", "104", "105", "106", "107", "100101")


def _pay_cost(st, cost: dict, purpose: str | None = None) -> bool:
    for k, v in cost.items():
        kk = str(k)
        if kk in _RES_KEYS:
            if st.res(kk) < int(v):
                return False
        elif st.item_count(kk) < int(v):
            return False
    for k, v in cost.items():
        kk = str(k)
        if kk in _RES_KEYS:
            st.spend(kk, int(v))
        else:
            st.add_item(kk, -int(v))
    # 100082 Refined Fire Crystals are skipped by the generic item hook
    # (they need a purpose: building upgrade vs research).
    if purpose == "building" and int(cost.get("100082") or 0) > 0:
        try:
            import target_integral as _ti
            _ti.on_refined_fc(st, int(cost.get("100082") or 0), "building")
        except Exception:  # noqa: BLE001
            pass
    return True


def _refund_cost(st, cost: dict | None):
    for k, v in (cost or {}).items():
        kk = str(k)
        if kk in _RES_KEYS:
            st.add_res(kk, int(v))
        else:
            st.add_item(kk, int(v))


@hl("req_upgrade_building")
def h_upgrade_building(srv, conn, req):
    st = srv.state
    req = req or {}
    now = _now()
    bid = int(req.get("bid") or 0)
    use_diamond = bool(req.get("use_diamond"))
    pushes = []
    with st.lock:
        b = st.building(bid)
        if b is not None and (int(b.get("status") or 0) != 0 or int(b.get("qid") or 0) != 0):
            return ok(code=3503)  # already under construction/upgrade
        is_new_build = b is None
        # building from scratch: only configured level-1 rows (natural start:
        # constructionsite lv0 -> queue -> lv1 on finish)
        cur_lv = 0 if is_new_build else int(b.get("lv", 0))
        target_lv = cur_lv + 1
        bcfg = _build_cfg().get(str(bid)) or {}
        levels = bcfg.get("levels") or {}
        if is_new_build and str(target_lv) not in levels:
            # Crystal-era buildings may start at a base level > 1 (client
            # build337 War Academy rows are blv 35..80; state lv 35 = built).
            nk = sorted(int(k) for k in levels.keys() if str(k).isdigit())
            if nk:
                target_lv = nk[0]
        lvcfg = levels.get(str(target_lv))
        if lvcfg is None:
            try:
                srv.log("[live-upgrade] bid=%s lv=%s max (no cfg for %s)" % (bid, cur_lv, target_lv))
            except Exception:  # noqa: BLE001
                pass
            return ok(code=3503)
        # Crystal Refining Lab (336): client build336 unlock_condition = {32, 32}
        # = module 32 completed (Crystal_4_To_5, BattleFieldDay >= 155); the
        # building plus spar purify belongs to the crystal era.
        if st.data.get("natural_start") and int(bid) == 336:
            try:
                import unlock_module as _um
                _entry = (_um.config().get("modules") or {}).get("32")
                if not _entry or not _um.conditions_met(st.data, _entry, now):
                    return ok(code=3503)
            except Exception:  # noqa: BLE001
                return ok(code=3503)
        # War Academy (337) client build337 unlock_condition is [32, module]:
        # lv 35..55 -> module 37 FirecrystalScience (F35 + day 225),
        # lv 56..70 -> module 33 (day 323), lv 71..80 -> module 34 (day 491).
        if st.data.get("natural_start") and int(bid) == 337:
            try:
                import unlock_module as _um
                mid = 37 if target_lv <= 55 else (33 if target_lv <= 70 else 34)
                _entry = (_um.config().get("modules") or {}).get(str(mid))
                if not _entry or not _um.conditions_met(st.data, _entry, now):
                    return ok(code=3503)
            except Exception:  # noqa: BLE001
                return ok(code=3503)
        pre = lvcfg.get("pre")
        if pre:
            pb, pl = int(pre[0]), int(pre[1])
            if st.building_level(pb) < pl:
                try:
                    srv.log("[live-upgrade] bid=%s blocked: needs %s lv%s (has %s)" % (
                        bid, pb, pl, st.building_level(pb)))
                except Exception:  # noqa: BLE001
                    pass
                return ok(code=3503)  # err_condition_not_enough_level
        cost = {str(k): int(v) for k, v in (lvcfg.get("cost") or {}).items()}
        if not _pay_cost(st, cost, purpose="building"):
            return ok(code=51)  # err_item_not_enough
        duration = _build_duration(lvcfg.get("time") or 0, st.data, "building_speed_increase")
        if use_diamond:
            if st.res(101) < 50:
                _refund_cost(st, cost)
                return ok(code=51)
            st.spend(101, 50)
            before_lv = cur_lv
            if is_new_build:
                b = {"lv": 0, "status": 0, "qid": 0, "furniture": []}
                st.data["buildings"][str(bid)] = b
            b["lv"] = target_lv
            b["status"] = 0
            b["qid"] = 0
            live_state.sync_furniture(st.data)
            st.save()
            st.audit("building_upgrade_start" if is_new_build else "building_upgrade_finish",
                     category="city",
                     before={"bid": bid, "lv": before_lv}, after={"bid": bid, "lv": target_lv},
                     detail={"use_diamond": True, "diamond_cost": 50, "new_build": is_new_build})
            try:
                import daily as _daily
                _daily.add_progress(st, "build_upgrade", 1, now)
            except Exception:  # noqa: BLE001
                pass
            _push(srv, conn, "notify_building_upgrade_finish", {
                "bid": bid, "lv": target_lv, "furniture_list": b.get("furniture", []),
            })
            _push(srv, conn, "notify_resource_init", {"data": live_state.resource_list(st.data)})
            return ok(qid=0, expert_reduce_time=0)
        ent = _idle_building_queue(st)
        if ent is None:
            _refund_cost(st, cost)
            st.save()
            return ok(code=4206)  # no idle queue
        if is_new_build:
            # construction site: lv 0 until queue finish (shelter_info skips
            # lv<=0; notify_building_upgrade_finish adds the lv1 building)
            b = {"lv": 0, "status": 1, "qid": 0, "furniture": []}
            st.data["buildings"][str(bid)] = b
        qid = int(ent["qid"])
        ent["status"] = 2
        ent["end_time"] = now + duration
        ent["total_time"] = duration
        ent["bid"] = bid
        ent["target_lv"] = target_lv
        ent["base_lv"] = cur_lv
        ent["help_id"] = 0
        ent["_paid"] = cost
        b["status"] = 1  # EntityUpgrade
        b["qid"] = qid
        st.save()
        qlist = live_state.queue_list(st.data)
        reslist = live_state.resource_list(st.data)
        st.audit("building_upgrade_start", category="city",
                 before={"bid": bid, "lv": cur_lv},
                 after={"bid": bid, "lv": target_lv, "qid": qid,
                        "end_time": int(ent["end_time"]), "cost": cost})
    try:
        srv.log("[live-upgrade] start bid=%s lv=%s->%s qid=%s dur=%ss end=%s cost=%s" % (
            bid, cur_lv, target_lv, qid, duration, ent.get("end_time"), cost))
    except Exception:  # noqa: BLE001
        pass
    _push(srv, conn, "notify_queue_info", {"queue_map": qlist})
    _push(srv, conn, "notify_resource_init", {"data": reslist})
    return ok(qid=qid, expert_reduce_time=0)


@hl("req_upgrade_building_cancel")
def h_upgrade_building_cancel(srv, conn, req):
    st = srv.state
    bid = int((req or {}).get("bid") or 0)
    pushes = []
    with st.lock:
        q = _queues(st)
        qid = 0
        for ent in q["map"].values():
            if int(ent.get("bid") or 0) == bid and int(ent.get("status", 1)) == 2:
                qid = int(ent["qid"])
                _refund_cost(st, ent.get("_paid"))
                ent.pop("_paid", None)
                ent["status"] = 1
                ent["end_time"] = 0
                ent["total_time"] = 0
                ent["bid"] = 0
                ent["target_lv"] = 0
                ent["base_lv"] = 0
                break
        b = st.building(bid)
        if b is not None:
            if int(b.get("lv", 0)) <= 0:
                # cancel of a brand-new construction: remove the lv0 site
                st.data["buildings"].pop(str(bid), None)
            else:
                b["status"] = 0
                b["qid"] = 0
        st.save()
        if qid:
            pushes.append(("notify_queue_cancel", {"qid": qid}))
            pushes.append(("notify_queue_info", {"queue_map": live_state.queue_list(st.data)}))
            pushes.append(("notify_resource_init", {"data": live_state.resource_list(st.data)}))
    _do_pushes(srv, conn, pushes)
    return ok()


@hl("req_building_queue_speed")
def h_building_queue_speed(srv, conn, req):
    st = srv.state
    req = req or {}
    qid = int(req.get("qid") or 0)
    now = _now()
    use_diamond = bool(req.get("use_diamond"))
    pushes = []
    with st.lock:
        q = _queues(st)
        ent = q["map"].get(str(qid)) or q["map"].get(qid)
        if ent is not None and int(ent.get("status", 1)) == 2:
            items = req.get("items") or []
            if st.data.get("natural_start") and (use_diamond or items):
                remaining = max(0, int(ent.get("end_time", now)) - now)
                if remaining > 0:
                    if use_diamond:
                        cost_d = max(1, (remaining + 59) // 60) * 5
                        if not st.spend(101, cost_d):
                            return ok(code=51)
                    else:
                        for it in items:
                            iid = int((it or {}).get("id") or 0)
                            cnt = int((it or {}).get("count") or 0)
                            if iid <= 0 or cnt < 0 or st.item_count(iid) < cnt:
                                return ok(code=51)
                        for it in items:
                            iid = int((it or {}).get("id") or 0)
                            cnt = int((it or {}).get("count") or 0)
                            if cnt > 0:
                                st.add_item(iid, -cnt)
                ent["end_time"] = now - 1
            elif use_diamond or items:
                ent["end_time"] = now - 1
            else:
                ent["end_time"] = max(now, int(ent.get("end_time", now)) - 5)
        st.save()
    if ent is not None and int(ent.get("end_time", 0)) <= now:
        pushes = _finish_building_queue(srv, conn, qid, now)
    elif ent is not None:
        pushes = [("notify_queue_update", {"queue_map": live_state.queue_list(st.data)})]
    _do_pushes(srv, conn, pushes)
    return ok(give_change=[])


@hl("req_purchase_queue_time")
def h_purchase_queue_time(srv, conn, req):
    st = srv.state
    req = req or {}
    qid = int(req.get("qid") or 0)
    now = _now()
    cnt = max(1, int(req.get("count") or 1))
    with st.lock:
        q = _queues(st)
        ent = q["map"].get(str(qid)) or q["map"].get(qid)
        if ent is None:
            return ok(code=3503)
        cost = 100 * cnt
        if st.res(101) < cost:
            return ok(code=51)
        ent["base"]["purchased_endtime"] = now + cnt * 2 * 86400
        st.spend(101, cost)
        st.note_resource_reason(101, "purchase_queue_time")
        st.save()
        st.audit("queue_purchase", category="city", before={"qid": qid},
                 after={"qid": qid, "purchased_endtime": int(ent["base"]["purchased_endtime"])},
                 detail={"count": cnt, "diamond_cost": cost})
        qlist = live_state.queue_list(st.data)
    _push(srv, conn, "notify_queue_info", {"queue_map": qlist})
    return ok(purchased_endtime=int(ent["base"]["purchased_endtime"]))


@hl("req_queue_ask_for_help")
def h_queue_ask_for_help(srv, conn, req):
    qid = int((req or {}).get("qid") or 0)
    return ok(finish=False, help_num=1, help_max=20)


# ===========================================================================
# survivors / assignment (gorevlendirme)
# ===========================================================================

def _find_survivor(data, sid):
    if sid is None:
        return None
    try:
        want = int(sid)
    except (TypeError, ValueError):
        return None
    for s in data.get("survivors", []):
        if int(s.get("sid", -1)) == want:
            return s
    return None


def _apply_survivor_assignment(data, sid, fid_work, typ):
    s = _find_survivor(data, sid)
    if s is None:
        return False
    if int(typ) == 1:
        s["fid_work"] = int(fid_work or 0)
    else:
        s["fid_work"] = 0
    return True


def _natural_station(st, fid_work):
    """Return (building, entry, conf_fid) for a built lv>=1 station furniture."""
    try:
        import furniture as _furn
        fcfg = _furn._furn_cfg(int(fid_work) % 1_000_000)
    except Exception:  # noqa: BLE001
        fcfg = None
    if not fcfg or not int(fcfg.get("isstation") or 0):
        return None
    for bid_s, b in (st.data.get("buildings") or {}).items():
        if int(b.get("lv") or 0) < 1:
            continue
        for f in b.get("furniture") or []:
            if not isinstance(f, dict):
                continue
            if int(f.get("fid") or 0) != int(fid_work):
                continue
            base = f.get("base") if isinstance(f.get("base"), dict) else {}
            if int(base.get("lv") if base.get("lv") is not None else f.get("lv", 0)) < 1:
                continue
            return str(bid_s), f, int(fid_work) % 1_000_000
    return None


def _natural_assign_one(st, sid, fid_work, typ, now):
    """Validate + apply a natural-start survivor assignment. Returns error code."""
    s = _find_survivor(st.data, sid)
    if s is None:
        return 6303  # err_survivor_id_wrong
    typ = int(typ or 1)
    if typ == 2:
        s["fid_work"] = 0
        s["working"] = False
        return 0
    if typ != 1:
        return 6302  # err_survivor_status_wrong
    if s.get("is_sick") or int(s.get("status") or 0) != 0:
        return 6302
    fid_work = int(fid_work or 0)
    if fid_work <= 0:
        return 3503
    cur = int(s.get("fid_work") or 0)
    if cur and cur != fid_work:
        return 6300  # err_survivor_working
    if cur == fid_work:
        return 0
    if _natural_station(st, fid_work) is None:
        return 3503  # station not built / not a workstation
    for other in st.data.get("survivors") or []:
        if not isinstance(other, dict) or int(other.get("sid", -1)) == int(sid):
            continue
        if int(other.get("fid_work") or 0) == fid_work:
            return 6300  # station already occupied
    s["fid_work"] = fid_work
    return 0


@hl("req_survivor_send_or_fired")
def h_survivor_send_or_fired(srv, conn, req):
    st = srv.state
    req = req or {}
    natural = bool(st.data.get("natural_start"))
    err = 0
    with st.lock:
        live_state.ensure_seed(st)
        if natural:
            err = _natural_assign_one(st, req.get("sid"), req.get("fid_work"),
                                      req.get("type") or 1, _now())
        if not err:
            if not natural:
                _apply_survivor_assignment(st.data, req.get("sid"), req.get("fid_work"),
                                           req.get("type") or 1)
            live_state.sync_furniture(st.data)
            st.save()
            if natural:
                s = _find_survivor(st.data, req.get("sid"))
                st.audit("survivor_assign", category="city",
                         before={}, after={"sid": int(req.get("sid") or 0),
                                           "fid_work": int(s.get("fid_work") or 0) if s else 0,
                                           "type": int(req.get("type") or 1)},
                         detail={"natural": True})
            payload = live_state.survivors_push(st.data)
        else:
            payload = None
    if err:
        return ok(code=err)
    if natural:
        push(srv, conn, "notify_survivor_info", payload)
    return ok()


@hl("req_survivor_send_and_fired_batch")
def h_survivor_batch(srv, conn, req):
    st = srv.state
    natural = bool(st.data.get("natural_start"))
    err = 0
    with st.lock:
        live_state.ensure_seed(st)
        raw_items = (req or {}).get("req_data") or []
        if isinstance(raw_items, dict):
            raw_items = list(raw_items.values())
        items = [it for it in raw_items if isinstance(it, dict)]
        if natural:
            snap = [dict(s) for s in st.data.get("survivors") or [] if isinstance(s, dict)]
            for it in items:
                err = _natural_assign_one(st, it.get("sid"), it.get("fid_work"),
                                          it.get("type") or 1, _now())
                if err:
                    st.data["survivors"] = snap
                    break
        else:
            for it in items:
                _apply_survivor_assignment(st.data, it.get("sid"), it.get("fid_work"),
                                           it.get("type") or 1)
        if not err:
            live_state.sync_furniture(st.data)
            st.save()
            if natural:
                st.audit("survivor_assign_batch", category="city", before={},
                         after={"items": [{"sid": int(it.get("sid") or 0),
                                           "fid_work": int(it.get("fid_work") or 0),
                                           "type": int(it.get("type") or 1)} for it in items]},
                         detail={"natural": True})
            payload = live_state.survivors_push(st.data)
        else:
            payload = None
    if err:
        return ok(code=err)
    if natural:
        push(srv, conn, "notify_survivor_info", payload)
    return ok()


@hl("req_survivor_work_start")
def h_survivor_work_start(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("sid") or 0)
    now = _now()
    natural = bool(st.data.get("natural_start"))
    with st.lock:
        s = _find_survivor(st.data, sid)
        if natural:
            if s is None:
                return ok(code=6303)
            if not int(s.get("fid_work") or 0):
                return ok(code=6305)  # err_survivor_not_working (no station)
            if s.get("is_sick") or int(s.get("status") or 0) != 0:
                return ok(code=6302)
            if _natural_station(st, int(s["fid_work"])) is None:
                return ok(code=3503)
        if s:
            s["working"] = True
            s["work_start_ts"] = now
            st.save()
            if natural:
                st.audit("survivor_work_start", category="city",
                         before={"sid": sid, "working": False},
                         after={"sid": sid, "working": True, "work_start_ts": now},
                         detail={"fid_work": int(s.get("fid_work") or 0)})
            payload = live_state.survivors_push(st.data)
        else:
            payload = None
    if natural and payload:
        push(srv, conn, "notify_survivor_info", payload)
    return ok(time=now)


@hl("req_survivor_work_pause")
def h_survivor_work_pause(srv, conn, req):
    st = srv.state
    now = _now()
    natural = bool(st.data.get("natural_start"))
    with st.lock:
        for sid in (req or {}).get("sid_list") or []:
            s = _find_survivor(st.data, sid)
            if s:
                s["working"] = False
                s["work_pause_ts"] = now
        st.save()
        if natural:
            st.audit("survivor_work_pause", category="city", before={},
                     after={"sid_list": [int(x) for x in ((req or {}).get("sid_list") or [])],
                            "work_pause_ts": now}, detail={"natural": True})
        payload = live_state.survivors_push(st.data) if natural else None
    if natural:
        push(srv, conn, "notify_survivor_info", payload)
    return ok()


@hl("req_survivor_sick")
def h_survivor_sick(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("sid") or 0)
    now = _now()
    with st.lock:
        s = _find_survivor(st.data, sid)
        end = now + 30
        bed = 307_000_702
        if s is not None:
            s["is_sick"] = True
            s["status"] = 2
            s["fid_ibed"] = bed
            s["cure_end_time"] = end
            s["total_cure_time"] = 30
        st.save()
    return ok(fid_ibed=bed, cure_end_time=end, total_cure_time=30)


@hl("req_survivor_update_cure_end_time")
def h_survivor_update_cure(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("sid") or 0)
    with st.lock:
        s = _find_survivor(st.data, sid)
        if s is not None:
            s["cure_end_time"] = int((req or {}).get("cure_end_time") or s.get("cure_end_time", 0))
            st.save()
    return ok()


@hl("req_survivor_cure_finish")
def h_survivor_cure_finish(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("sid") or 0)
    with st.lock:
        s = _find_survivor(st.data, sid)
        if s is not None:
            s["is_sick"] = False
            s["status"] = 0
            s["fid_ibed"] = 0
            s["cure_end_time"] = 0
            st.save()
    return ok(suc=True)


@hl("req_survivor_riot")
def h_survivor_riot(srv, conn, req):
    return ok(riot_data={"start_time": 0, "detect_time": 0})


@hl("req_survivor_update_riot_detect_time")
def h_survivor_riot_time(srv, conn, req):
    return ok()


@hl("req_hunting_tool_obtain")
def h_hunting_tool(srv, conn, req):
    return ok(work_endtime=_now() + 30)


@hl("req_temp_survivor_confirm")
def h_temp_survivor_confirm(srv, conn, req):
    return ok()


@hl("req_schedule_info")
def h_schedule_info(srv, conn, req):
    now = _now()
    return ok(qtime_id=1, start_time=now, server_time=now)


@hl("req_loaddata_4_survivor")
def h_loaddata_4_survivor(srv, conn, req):
    return ok()


@hl("req_save_client_data")
def h_save_client_data(srv, conn, req):
    st = srv.state
    with st.lock:
        d = (req or {}).get("data") or {}
        if isinstance(d, dict):
            sv = st.data.setdefault("survivor", {})
            if "law_point" in d:
                sv["law_point"] = d.get("law_point")
            if isinstance(d.get("survivor"), list):
                sv["save"] = d.get("survivor")
        st.save()
    return ok()


# ===========================================================================
# barrack / soldiers
# ===========================================================================

def _barrack_bid(sid: int) -> int:
    s = abs(int(sid))
    if s >= 100000:
        return 321
    tier_group = (s // 10000) % 10  # 1 infantry, 2 lancer, 3 marksman
    if tier_group == 2:
        return 322
    if tier_group == 3:
        return 323
    if s >= 20000:
        return 322
    if s >= 30000:
        return 323
    return 321


def _from_soldier_id(sid: int) -> int:
    if sid % 100 == 0 and sid >= 10200:
        return sid - 100
    if sid % 1000 > 1:
        return sid - 1
    return 0


_TROOPS_CFG = None
_TROOP_TYPE_BY_PREFIX = {1: "infantry", 2: "lancer", 3: "marksman"}


def _troops_cfg() -> dict:
    """Troop cost/time/unlock table from whiteout-survival-data (MIT) via
    tools/gen_economy_config.py -> tools/troops_config.json."""
    global _TROOPS_CFG
    if _TROOPS_CFG is None:
        p = _Path(__file__).resolve().parent / "troops_config.json"
        try:
            _TROOPS_CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[barrack] troops_config.json load failed: %r" % (e,), flush=True)
            _TROOPS_CFG = {}
    return _TROOPS_CFG


def _soldier_info(sid: int) -> dict | None:
    """Resolve a protocol soldier id (e.g. 11200 = T12 infantry) to config.
    Encoding: type prefix 1/2/3 * 10000 + tier * 100 (variant 00)."""
    try:
        sid = int(sid or 0)
    except (TypeError, ValueError):
        return None
    if sid <= 0 or sid % 100 != 0:
        return None
    prefix = sid // 10000
    tier = (sid % 10000) // 100
    name = _TROOP_TYPE_BY_PREFIX.get(prefix)
    if not name:
        return None
    tiers = (((_troops_cfg().get("types") or {}).get(name) or {}).get("tiers") or {})
    entry = tiers.get(str(tier))
    if not entry:
        return None
    return {"type": name, "prefix": prefix, "tier": tier, "cfg": entry}


def _train_duration(base_seconds: int, data: dict | None = None) -> int:
    """Scale the config training time (per-soldier seconds) for single-player
    playability.  Env: WOS_TRAIN_TIME_SCALE (default = build scale, 0.01),
    WOS_TRAIN_TIME_CAP (default = build cap, 300 s).  Optional alliance-science
    barrack_training_speed_increase bonus is applied when data is passed."""
    import os
    try:
        scale = float(os.environ.get("WOS_TRAIN_TIME_SCALE",
                                     os.environ.get("WOS_BUILD_TIME_SCALE", "0.01")))
    except ValueError:
        scale = 0.01
    try:
        cap = int(os.environ.get("WOS_TRAIN_TIME_CAP",
                                 os.environ.get("WOS_BUILD_TIME_CAP", "300")))
    except ValueError:
        cap = 300
    t = max(1, int(round(int(base_seconds) * scale)))
    if cap > 0:
        t = min(t, cap)
    if data is not None:
        try:
            import alliance_science
            t = alliance_science.apply_speed(data, "barrack_training_speed_increase", t)
        except Exception:  # noqa: BLE001
            pass
    return max(1, t)


def _amount(st, sid) -> int:
    return int(st.data.get("soldiers", {}).get("idle", {}).get(str(sid), 0))


def _barrack_state(st, bid, sid, num, finish_ts, total_time, from_sid, qid=0):
    return {"bid": int(bid), "soldier_id": int(sid), "soldier_num": int(num),
            "finish_ts": int(finish_ts), "total_time": int(total_time),
            "from_soldier_id": int(from_sid), "qid": int(qid)}


def _public_barrack(tr: dict) -> dict:
    return {k: v for k, v in tr.items() if not str(k).startswith("_")}


def _start_barrack(srv, conn, req, upgrade=False):
    """Train (or upgrade from the previous tier) soldiers using the real
    troop table: resource cost per soldier, unlock camp level and training
    time all come from troops_config.json.  No free units, no silent instant
    grant: the request's legacy ``immediate`` flag is ignored unless the cost
    is actually paid through the normal timed queue."""
    st = srv.state
    req = req or {}
    sid = int(req.get("soldier_id") or (11200 if upgrade else 10100))
    num = int(req.get("soldier_num") or 1)
    now = _now()
    info = _soldier_info(sid)
    if info is None or num < 1 or num > 10_000_000:
        return ok(code=3503)
    tcfg = info["cfg"]
    bid = _barrack_bid(sid)
    pushes = []
    with st.lock:
        b = st.building(bid)
        if b is None:
            return ok(code=3503)
        camp_lv = int(b.get("lv") or 0)
        if camp_lv < int(tcfg.get("unlock_camp_level") or 1):
            return ok(code=3503)
        # T11/T12 soldiers: client FirecrystalScienceHelper.GetIsUnlockSoldierT11
        # / RefineScienceHelper.GetIsUnlockSoldierT12 require the crystal-science
        # unlock technology (7007/8007/9007 for T11, 10006/11006/12006 for T12)
        # to be researched.  Natural accounts are gated; legacy fixtures keep
        # the previous behaviour.
        if st.data.get("natural_start") and info["tier"] >= 11:
            import refine_science as _crystal
            if not _crystal.soldier_tier_unlocked(st.data, info["prefix"], info["tier"]):
                return ok(code=3503)
        sold = st.data.setdefault("soldiers", {})
        idle = sold.setdefault("idle", {})
        training = sold.setdefault("training", {})
        cur = training.get(str(bid))
        if isinstance(cur, dict) and int(cur.get("soldier_num") or 0) > 0 \
                and int(cur.get("finish_ts") or 0) > now:
            return ok(code=4206)  # barrack queue is busy
        from_sid = _from_soldier_id(sid) if upgrade else 0
        if upgrade:
            prev = _soldier_info(from_sid)
            if prev is None or prev["prefix"] != info["prefix"] or prev["tier"] != info["tier"] - 1:
                return ok(code=3503)
        cost = {str(k): int(v) * num for k, v in (tcfg.get("cost") or {}).items()}
        if from_sid and int(idle.get(str(from_sid), 0)) < num:
            return ok(code=51)
        if not _pay_cost(st, cost):
            return ok(code=51)
        if from_sid:
            left = int(idle.get(str(from_sid), 0)) - num
            if left > 0:
                idle[str(from_sid)] = left
            else:
                idle.pop(str(from_sid), None)
            pushes.append(("notify_soldier_update",
                           {"type": "del", "data": [{"id": from_sid, "count": num}]}))
        base_total = max(1, int(tcfg.get("time") or 1)) * num
        duration = _train_duration(base_total, st.data)
        train = _barrack_state(st, bid, sid, num, now + duration, duration, from_sid, 0)
        train["_paid"] = cost
        train["_base_time"] = base_total
        training[str(bid)] = train
        st.save()
        reslist = live_state.resource_list(st.data)
        bstate = _public_barrack(train)
        st.audit("troop_train_start", category="army",
                 after={"soldier_id": sid, "count": num, "cost": cost,
                        "finish_ts": now + duration, "upgrade": bool(upgrade)})
    _push(srv, conn, "notify_resource_init", {"data": reslist})
    for nm, dat in pushes:
        _push(srv, conn, nm, dat)
    return ok(barrack=bstate)


@hl("req_barrack_train_soldier")
def h_barrack_train(srv, conn, req):
    return _start_barrack(srv, conn, req, upgrade=False)


@hl("req_barrack_upgrade_soldier")
def h_barrack_upgrade(srv, conn, req):
    return _start_barrack(srv, conn, req, upgrade=True)


def _finish_barrack_training(srv, conn, bid: str, now: int | None = None):
    st = srv.state
    now = now or _now()
    pushes = []
    done = None
    with st.lock:
        training = st.data.setdefault("soldiers", {}).setdefault("training", {})
        tr = training.get(str(bid))
        if not isinstance(tr, dict) or int(tr.get("finish_ts", 0)) > now:
            return pushes
        if not int(tr.get("soldier_num") or 0):
            training.pop(str(bid), None)
            return pushes
        training.pop(str(bid), None)
        sid = int(tr.get("soldier_id") or 0)
        num = int(tr.get("soldier_num") or 0)
        if sid and num:
            idle = st.data["soldiers"].setdefault("idle", {})
            idle[str(sid)] = int(idle.get(str(sid), 0)) + num
            done = (sid, num)
        st.save()
        daily_ups = []
        if done:
            st.audit("troop_train_finish", category="army",
                     after={"soldier_id": done[0], "count": done[1]},
                     detail={"bid": int(tr.get("bid") or bid), "from": int(tr.get("from_soldier_id") or 0)})
            try:
                import daily as _daily
                daily_ups = _daily.add_progress(st, "train_%d" % int(tr.get("bid") or bid), done[1], now)
            except Exception:  # noqa: BLE001
                daily_ups = []
            try:
                import mobilization as _mob
                _mob.on_troop_trained(st, done[0], done[1], now)
            except Exception:  # noqa: BLE001
                pass
            try:
                import frozen_soil as _fs
                _fs.on_troop_trained(st, done[0], done[1], now)
            except Exception:  # noqa: BLE001
                pass
            try:
                import daily_activity as _da
                _da.on_troops_trained(st, done[0], done[1], int(tr.get("bid") or bid), now)
            except Exception:  # noqa: BLE001
                pass
            try:
                import target_integral as _ti
                _ti.on_troops_trained(st, done[0], done[1],
                                      int(tr.get("from_soldier_id") or 0), now)
            except Exception:  # noqa: BLE001
                pass
            try:
                import magic_potion as _mp
                _mp.on_troops_trained(st, done[0], done[1],
                                      int(tr.get("from_soldier_id") or 0), now)
            except Exception:  # noqa: BLE001
                pass
        for upd in daily_ups:
            pushes.append(("notify_update_dailyquest", {"quest": upd}))
        pushes.append(("notify_barrack_train_finish",
                       {"bid": int(tr.get("bid") or bid), "auto_recruit": True}))
        if sid and num:
            pushes.append(("notify_soldier_update",
                           {"type": "add", "data": [{"id": sid, "count": num}]}))
    return pushes


@hl("req_barrack_recruit_soldier")
def h_barrack_recruit(srv, conn, req):
    st = srv.state
    now = _now()
    result = []
    pushes = []
    for bid in (req or {}).get("arr_bid") or []:
        pushes += _finish_barrack_training(srv, conn, str(bid), now)
        tr = st.data.get("soldiers", {}).get("training", {}).get(str(bid))
        if isinstance(tr, dict):
            result.append({"code": 0, "bid": int(bid),
                           "soldier_id": int(tr.get("soldier_id") or 0),
                           "soldier_num": int(tr.get("soldier_num") or 0)})
        else:
            result.append({"code": 0, "bid": int(bid), "soldier_id": 0, "soldier_num": 0})
    _do_pushes(srv, conn, pushes)
    return ok(map_result=result)


@hl("req_barrack_cancel_train")
def h_barrack_cancel(srv, conn, req):
    st = srv.state
    bid = str(int((req or {}).get("bid") or 321))
    pushes = []
    refunded = []
    with st.lock:
        training = st.data.setdefault("soldiers", {}).setdefault("training", {})
        tr = training.pop(bid, None)
        if isinstance(tr, dict):
            paid = tr.get("_paid") or {}
            if paid:
                _refund_cost(st, paid)
                refunded = [{"id": int(k), "count": int(v)} for k, v in paid.items()]
            if int(tr.get("from_soldier_id") or 0) > 0:
                fid = int(tr["from_soldier_id"])
                num = int(tr.get("soldier_num") or 0)
                idle = st.data["soldiers"].setdefault("idle", {})
                idle[str(fid)] = int(idle.get(str(fid), 0)) + num
                pushes.append(("notify_soldier_update",
                               {"type": "add", "data": [{"id": fid, "count": num}]}))
            if refunded:
                pushes.append(("notify_resource_init", {"data": live_state.resource_list(st.data)}))
        st.save()
    _do_pushes(srv, conn, pushes)
    return ok(items=refunded)


@hl("req_barrack_speed_up")
def h_barrack_speedup(srv, conn, req):
    """Finish the running barrack training only against real payment: diamonds
    (5 per started remaining minute, server setting) or the speedup items the
    client sends.  No free completion."""
    st = srv.state
    req = req or {}
    bid = str(int(req.get("bid") or 321))
    now = _now()
    with st.lock:
        tr = st.data.get("soldiers", {}).get("training", {}).get(bid)
        if not isinstance(tr, dict) or not int(tr.get("soldier_num") or 0):
            return ok(give_change=[])
        remaining = max(0, int(tr.get("finish_ts") or 0) - now)
        if remaining > 0:
            cost_d = max(1, (remaining + 59) // 60) * 5
            items = req.get("items") or []
            if req.get("use_diamond"):
                if not st.spend(101, cost_d):
                    return ok(code=51)
            elif items:
                for it in items:
                    iid = int((it or {}).get("id") or 0)
                    cnt = int((it or {}).get("count") or 0)
                    if iid <= 0 or cnt < 0 or st.item_count(iid) < cnt:
                        return ok(code=51)
                for it in items:
                    st.add_item(int(it.get("id")), -int(it.get("count") or 0))
            else:
                return ok(code=51)
            tr["finish_ts"] = now - 1
            st.save()
    pushes = _finish_barrack_training(srv, conn, bid, now)
    _do_pushes(srv, conn, pushes)
    return ok(give_change=[])


@hl("req_soldier_dismiss")
def h_soldier_dismiss(srv, conn, req):
    st = srv.state
    sid = str(int((req or {}).get("id") or 0))
    cnt = int((req or {}).get("count") or 0)
    with st.lock:
        idle = st.data.setdefault("soldiers", {}).setdefault("idle", {})
        have = int(idle.get(sid, 0))
        new = max(0, have - max(0, cnt))
        if new:
            idle[sid] = new
        else:
            idle.pop(sid, None)
        st.save()
    _push(srv, conn, "notify_soldier_update",
          {"type": "del", "data": [{"id": int(sid), "count": cnt}]})
    return ok()


@hl("req_soldier_set_prefab")
def h_soldier_set_prefab(srv, conn, req):
    st = srv.state
    prefab = (req or {}).get("prefab") or {}
    natural = bool(st.data.get("natural_start"))
    if natural and (not isinstance(prefab, dict) or not prefab):
        return ok(code=3503)
    with st.lock:
        prefs = st.data.setdefault("soldiers", {}).setdefault("prefabs", [])
        pid = int(prefab.get("id") or 0) if isinstance(prefab, dict) else 0
        if natural and pid <= 0:
            pid = len(prefs) + 1
        if not pid:
            pid = len(prefs) + 1
        entry = {"id": pid, "prefab": prefab.get("prefab") if isinstance(prefab, dict) else {}}
        if natural:
            existing = next((i for i, x in enumerate(prefs)
                             if isinstance(x, dict) and int(x.get("id") or 0) == pid), None)
            if existing is not None:
                prefs[existing] = entry
            else:
                prefs.append(entry)
            st.save()
            st.audit("soldier_prefab_save", category="army", before={}, after=entry,
                     detail={"natural": True})
        else:
            prefs.append(entry)
            st.save()
    return ok()


@hl("req_soldier_set_auto_join_prefab")
def h_soldier_set_auto(srv, conn, req):
    st = srv.state
    prefab = (req or {}).get("prefab") or {}
    natural = bool(st.data.get("natural_start"))
    if natural and (not isinstance(prefab, dict) or not prefab):
        return ok(code=3503)
    with st.lock:
        st.data.setdefault("soldiers", {})["auto_join_prefab"] = prefab
        st.save()
        if natural:
            st.audit("soldier_auto_join_prefab", category="army", before={},
                     after={"prefab": prefab}, detail={"natural": True})
    return ok()


# ===========================================================================
# adventure PVE (Kesif / kasif) + intelligence battles
# ===========================================================================

def _battle_data(seed: int = 123456, version: int = 1, **kw) -> dict:
    import mock_server
    return mock_server.make_battle_data(seed=seed, version=version, **kw)


def _adv(st) -> dict:
    return st.data.setdefault("adventure", {"pass_checkpoint": 0,
                                             "hang_start_time": 0, "checkpoints": {}})


@hl("req_begin_adventure_pve")
def h_begin_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    cp = int(req.get("checkpoint") or 1)
    now = _now()
    with st.lock:
        adv = _adv(st)
        if not adv.get("hang_start_time"):
            adv["hang_start_time"] = now - 60
        st.save()
        hang = int(adv.get("hang_start_time") or now)
    return ok(battle_troops_info=_battle_data(seed=cp * 1009 + 7, version=1),
              is_fast=False, hang_start_time=hang, clear_reward=[])


@hl("req_end_adventure_pve")
def h_end_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    cp = int(req.get("checkpoint") or 1)
    now = _now()
    rewards = [{"id": 102, "count": 500}, {"id": 103, "count": 500},
               {"id": 101, "count": 20}]
    with st.lock:
        adv = _adv(st)
        adv["pass_checkpoint"] = max(int(adv.get("pass_checkpoint", 0)), cp)
        adv["hang_start_time"] = now
        adv.setdefault("checkpoints", {})[str(cp)] = {"win": True, "ts": now}
        for it in rewards:
            if int(it["id"]) in (101, 102, 103, 104, 105):
                st.add_res(it["id"], it["count"])
            else:
                st.add_item(it["id"], it["count"])
        st.save()
    _push(srv, conn, "notify_resource_init",
          {"data": live_state.resource_list(st.data)})
    return ok(is_win=True, hang_start_time=now, clear_reward=rewards)


@hl("req_fast_adventure_pve")
def h_fast_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    cp = int(req.get("checkpoint") or 1)
    now = _now()
    rewards = [{"id": 102, "count": 1000}, {"id": 103, "count": 1000},
               {"id": 101, "count": 30}]
    with st.lock:
        adv = _adv(st)
        new_cp = cp + 2
        adv["pass_checkpoint"] = max(int(adv.get("pass_checkpoint", 0)), new_cp)
        adv["hang_start_time"] = now
        for it in rewards:
            st.add_res(it["id"], it["count"])
        st.save()
    _push(srv, conn, "notify_resource_init",
          {"data": live_state.resource_list(st.data)})
    return ok(pass_checkpoint=new_cp, clear_reward=rewards, hang_start_time=now)


# intelligence (war intel radar) stateful
def _intel(st) -> dict:
    return st.data.setdefault("intel", {"next_id": 1, "events": {}, "level": 1, "exp": 0})


@hl("req_intelligence_start_battle")
def h_intel_start(srv, conn, req):
    st = srv.state
    req = req or {}
    iid = int(req.get("id") or 1)
    with st.lock:
        it = _intel(st)
        ev = it["events"].setdefault(str(iid), {"id": iid, "status": 1, "ts": _now()})
        ev["status"] = 2
        st.save()
    return ok(battle_troops_info=_battle_data(seed=5000 + iid, version=1))


@hl("req_intelligence_end_battle")
def h_intel_end(srv, conn, req):
    st = srv.state
    req = req or {}
    iid = int(req.get("id") or 1)
    cancel = bool(req.get("cancel"))
    with st.lock:
        it = _intel(st)
        ev = it["events"].setdefault(str(iid), {"id": iid, "status": 1, "ts": _now()})
        ev["status"] = 3 if cancel else 4
        ev["win"] = not cancel
        if not cancel:
            st.add_res(101, 20)
        it["events"][str(iid)] = ev
        st.save()
    return ok(reward=[] if cancel else [{"k": 101, "v": 20}])


@hl("req_intelligence_receive", "req_intelligence_receive_onekey", "req_intelligence_finish_all")
def h_intel_receive(srv, conn, req):
    st = srv.state
    now = _now()
    rewards = []
    events = []
    with st.lock:
        it = _intel(st)
        for eid, ev in it["events"].items():
            if ev.get("status") in (1, 2, 4) and not ev.get("claimed"):
                ev["claimed"] = True
                ev["status"] = 5
                events.append(int(eid))
        if not events:
            # create one claimable event so the reward button still works
            eid = it["next_id"]
            it["next_id"] += 1
            it["events"][str(eid)] = {"id": eid, "status": 5, "claimed": True, "ts": now}
            events.append(eid)
        it["exp"] = int(it.get("exp", 0)) + 30
        it["level"] = max(1, int(it.get("level", 1)) + (1 if it["exp"] >= 100 else 0))
        st.add_res(101, 30)
        st.add_item(500000, 1)
        rewards.append({"k": 101, "v": 30})
        st.save()
        lv = int(it["level"])
        exp = int(it["exp"])
    return ok(level=lv, exp=exp, rewards=rewards, events=events)


@hl("req_intelligence_play_animation", "req_intelligence_set_guide_tag")
def h_intel_misc(srv, conn, req):
    return ok()


@hl("req_cheat_intelligence_finish", "req_cheat_intelligence_finish_all",
    "req_cheat_intelligence_add_event")
def h_cheat_intel(srv, conn, req):
    st = srv.state
    with st.lock:
        it = _intel(st)
        eid = int((req or {}).get("id") or it["next_id"])
        it["next_id"] = max(int(it["next_id"]), eid + 1)
        it["events"][str(eid)] = {"id": eid, "status": 5, "ts": _now()}
        st.save()
    lv = int(it.get("level", 1))
    exp = int(it.get("exp", 0))
    return ok(level=lv, exp=exp)


# ===========================================================================
# world map fog-of-war: whole map revealed (all_clear)
# ===========================================================================

def fog_tree_all_clear() -> dict:
    """fog_cell_node with all_clear=true -> client's WorldMapFogCtrl/native fog
    grid treats the whole 1200x1200 world map as revealed (no clouds)."""
    return {"all_clear": True, "nodes": []}


def fog_data_push() -> dict:
    return {"map": fog_tree_all_clear(), "march_list": []}


@hl("req_cheat_remove_fog")
def h_cheat_remove_fog(srv, conn, req):
    # The client's cheat view can also ask to clear a rect; answer with a fully
    # cleared fog tree so OnReqCheatRemoveFog applies all_clear to the fog grid.
    return ok(map=fog_tree_all_clear())


# ===========================================================================
# Sunfire Castle (capital war) phase control
# ===========================================================================

# game_config_default_capital_war_config.war_fight_time (5 hours)
CAPITAL_WAR_FIGHT_TIME = 18000
CAPITAL_POINT = (597, 597)
# After our alliance captures the castle during the fight, the enemy alliance
# counterattacks and retakes it after this many seconds (war keeps running).
CAPITAL_COUNTERATTACK_DELAY = 180


def _capital_war_obj(st, now: int) -> dict:
    """world_mapobj payload for the state capital matching capital_war state
    (occupant = data.capital_war.occupant, default own alliance)."""
    cw = st.data.get("capital_war") or {}
    occ = live_state.capital_occupant(st.data)
    cstate = int(cw.get("state") if cw.get("state") is not None else 4)
    cend = int(cw.get("endtime") or 0) or (now + 7 * 86400)
    uid = int(occ.get("uid") or 0)
    nick = str(occ.get("nick") or "")
    wk = live_state.WORLD_KID
    return {
        "point": {"x": CAPITAL_POINT[0], "y": CAPITAL_POINT[1]}, "type": 20, "id": 1,
        "map_capital": {
            "id": 1, "state": cstate, "endtime": cend,
            "aid": int(occ.get("aid") or 0), "abbr": str(occ.get("abbr") or ""),
            "nick_name": nick, "uids": [], "occupy_endtime": cend, "is_monster": False,
            "uid": uid, "aname": str(occ.get("name") or ""),
            "flag": int(occ.get("flag") or 1), "flag_bg": int(occ.get("flag_bg") or 2),
            "lord_name": nick, "def_kid": wk, "occupied_kid": wk,
            "lord_uid": uid, "super_count": 0,
        },
    }


def _capital_war_winner_info(st) -> dict:
    a = st.data.get("alliance") or {}
    return {"aid": int(a.get("aid", live_state.MOCK_AID)), "name": str(a.get("name", "MockLegion")),
            "abbr": str(a.get("abbr", "MCKL")), "flag": 1, "flag_bg": 2}


def set_capital_war_phase(st, phase: int, duration: int = 0, now: int | None = None) -> dict:
    """Set capital war phase: 0 idle, 1 warning, 2 prepare, 3 fight (war time),
    4 protected (president term active), 5 cross."""
    now = now or _now()
    with st.lock:
        cw = st.data.setdefault("capital_war", {})
        cw["state"] = int(phase)
        cw["show_state"] = int(phase)
        if duration:
            end = now + int(duration)
            cw["endtime"] = end
            cw["show_endtime"] = end
            cw["term_end_ts"] = end
        elif int(phase) == 3:
            cw["endtime"] = now + CAPITAL_WAR_FIGHT_TIME
            cw["show_endtime"] = cw["endtime"]
        cw["is_winner"] = (int(phase) == 4)
        if int(phase) == 3:
            cw.setdefault("goal_points", 520000)
            # At war the castle is held by an enemy alliance unless an occupant
            # was set explicitly (so the player can attack & capture it).
            if not isinstance(cw.get("occupant"), dict):
                cw["occupant"] = dict(live_state.ENEMY_OCCUPANT)
            cw["occupied_at"] = now
            cw["war_log"] = []
        elif int(phase) == 4:
            # president term: our alliance holds the castle, Dave is president
            cw.pop("occupant", None)
        st.save()
        return dict(cw)


@hl("req_cheat_capital_war_timeup")
def h_cheat_capital_war_timeup(srv, conn, req):
    st = srv.state
    now = _now()
    cw = set_capital_war_phase(st, 3, CAPITAL_WAR_FIGHT_TIME, now)
    end = int(cw.get("endtime") or (now + CAPITAL_WAR_FIGHT_TIME))
    _push(srv, conn, "notify_capital_war_update_state", {
        "state": 3, "endtime": end, "show_state": 3, "show_endtime": end,
        "is_first": False, "is_occupy": True, "group": 1,
    })
    _push(srv, conn, "notify_world_mapobj_update", {
        "point": {"x": CAPITAL_POINT[0], "y": CAPITAL_POINT[1]},
        "change": _capital_war_obj(st, now), "kid": live_state.WORLD_KID, "type": 20, "lod": 0,
    })
    return ok()


def _capital_war_watch_info(st, now: int) -> dict:
    """notify_capital_war_watch_info payload: current castle holder + occupation."""
    cw = st.data.get("capital_war") or {}
    occ = live_state.capital_occupant(st.data)
    since = int(cw.get("occupied_at") or cw.get("term_start_ts") or now)
    return {
        "aid": int(occ.get("aid") or 0), "abbr": str(occ.get("abbr") or ""),
        "aname": str(occ.get("name") or ""),
        "points": int(cw.get("goal_points") or 0), "is_full": True,
        "rank": 1,
        "occupy_info": [{
            "score": max(0, now - since), "time": since,
            "abbr": str(occ.get("abbr") or ""), "aname": str(occ.get("name") or ""),
            "aid": int(occ.get("aid") or 0),
        }],
        "flag": int(occ.get("flag") or 1), "flag_bg": int(occ.get("flag_bg") or 2),
        "nick_name": str(occ.get("nick") or ""),
        "occupied_kid": live_state.WORLD_KID,
    }


def _capture_capital(st, now: int) -> dict:
    """Our alliance captures the Sunfire Castle during the fight phase.

    The war keeps running (capital_war.state stays 3 until endtime); the castle
    is simply held by our alliance now (occupant = own alliance) and can be
    shown with our banner on the world map while war music keeps playing.
    """
    with st.lock:
        cw = st.data.setdefault("capital_war", {})
        cw["occupant"] = live_state.our_occupant(st.data)
        cw["occupied_at"] = now
        cw["goal_points"] = int(cw.get("goal_points") or 0) + 5000
        cw.setdefault("goal_points_by_uid", {})[str(MOCK_UID)] = (
            int((cw.get("goal_points_by_uid") or {}).get(str(MOCK_UID)) or 0) + 5000)
        # Admin-opened war: after the castle is captured, finish the fight
        # shortly after so the holder becomes president without waiting 5h.
        if cw.get("admin_open") and int(cw.get("admin_capture_finish_sec") or 0) > 0:
            end = int(now) + int(cw["admin_capture_finish_sec"])
            cw["endtime"] = end
            cw["show_endtime"] = end
            cw["term_end_ts"] = end
        cw.setdefault("war_log", []).append({
            "ts": now, "aid": int(cw["occupant"]["aid"]), "uid": MOCK_UID,
            "nick": cw["occupant"].get("nick", "Dave"), "event": "occupy",
        })
        st.save()
        return {"state": int(cw.get("state") if cw.get("state") is not None else 3),
                "endtime": int(cw.get("endtime") or 0),
                "goal_points": int(cw["goal_points"])}


def _enemy_retake_capital(st, now: int) -> dict:
    """RagnarLegion counterattacks while the war runs: castle flips back."""
    with st.lock:
        cw = st.data.setdefault("capital_war", {})
        occ = dict(live_state.ENEMY_OCCUPANT)
        cw["occupant"] = occ
        cw["occupied_at"] = now
        cw.setdefault("war_log", []).append({
            "ts": now, "aid": int(occ["aid"]), "uid": int(occ["uid"]),
            "nick": occ.get("nick", ""), "event": "occupy",
        })
        st.save()
        return {"state": int(cw.get("state") if cw.get("state") is not None else 3),
                "endtime": int(cw.get("endtime") or 0)}


def _finalize_capital_war(st, now: int) -> dict:
    """War timer expired (state 3 -> 4): whichever alliance holds the castle
    when the fight ends wins the term."""
    with st.lock:
        cw = st.data.setdefault("capital_war", {})
        occ = live_state.capital_occupant(st.data)
        ours = int(occ.get("aid") or 0) == live_state.MOCK_AID
        end = now + 7 * 86400
        cw["state"] = 4
        cw["show_state"] = 4
        cw["endtime"] = end
        cw["show_endtime"] = end
        cw["term_start_ts"] = now
        cw["term_end_ts"] = end
        cw["is_winner"] = bool(ours)
        cw["term"] = int(cw.get("term", 1)) + 1
        if ours:
            cw.pop("occupant", None)  # capital_occupant falls back to our alliance
            cw["president_uid"] = MOCK_UID
            cw["president_name"] = st.data.get("nickname", "Dave")
            cw["elected_uid"] = MOCK_UID
            cw["term_start_ts"] = now
            cw["term_end_ts"] = end
            # new presidential term: reset term-scoped offices / skills / gifts
            cw["skills"], cw["skills_used"] = {}, {}
            cw["gifts"] = {"sent": {}, "uids": []}
            cw["appointments"], cw["orders"], cw["applications"] = {}, {}, {}
            cw["buffs"], cw["war_bans"], cw["schedule_tasks"] = {}, {}, {}
            cw["appoint_records"], cw["last_office_ts"] = [], {}
            cw["bids"], cw["candidates"], cw["auto_agree_map"] = {}, {}, {}
            cw["modify_name_count"], cw["modify_name_ts"] = 0, 0
            cw["manifesto_like_id"] = 0
            cw["buff_office"], cw["buff_ts"] = 0, 0
            winner = _capital_war_winner_info(st)
        else:
            cw["occupant"] = dict(occ)
            cw["president_uid"] = int(occ.get("uid") or 0)
            cw["president_name"] = str(occ.get("nick") or "Ragnar")
            winner = {"aid": int(occ.get("aid") or 0), "name": str(occ.get("name") or ""),
                      "abbr": str(occ.get("abbr") or ""),
                      "flag": int(occ.get("flag") or 1), "flag_bg": int(occ.get("flag_bg") or 2)}
        try:
            import capital_war as _cap
            _cap.sync_player_office(st, cw, now)
        except Exception:  # noqa: BLE001
            pass
        cw.setdefault("war_log", []).append({
            "ts": now, "aid": int(occ.get("aid") or 0), "uid": int(occ.get("uid") or 0),
            "nick": str(occ.get("nick") or ""), "event": "win",
        })
        st.save()
        return {"ours": ours, "endtime": end, "winner": winner,
                "president": int(cw["president_uid"])}


@hl("watch_capital_war_info")
def h_watch_capital_war_info(srv, conn, req):
    now = _now()
    _push(srv, conn, "notify_capital_war_watch_info",
          _capital_war_watch_info(srv.state, now))
    return ok()


# ===========================================================================
# world map marches (gather / attack / scout) with lifecycle
# ===========================================================================

_MARCH_TYPE_NAMES = {
    1: "recon_city", 2: "atk_city", 3: "atk_monster", 4: "collect_resource",
    5: "help_city", 6: "atk_camp", 7: "recon_camp", 8: "recon_resource",
    13: "atk_minor_fort", 17: "atk_major_fort", 20: "atk_capital",
    25: "atk_world_boss", 100: "mass_city", 101: "mass_monster",
}


def _world(st):
    return st.data.setdefault("world", {})


def _find_world_obj(srv, x, y, typ=None):
    try:
        return srv._find_mapobj(int(x), int(y), typ)
    except Exception:  # noqa: BLE001
        return None


def _push_march_add(srv, conn, march):
    """Own march added: world map display (notify_world_march_add) and the
    client's self-march bookkeeping (notify_player_march_add, drives the
    İntikal list / march counter / CheckHasIdleMarch)."""
    kid = live_state.WORLD_KID
    _push(srv, conn, "notify_world_march_add", {"march": march, "kid": kid})
    _push(srv, conn, "notify_player_march_add", {"march": march, "kid": kid})


def _push_march_update(srv, conn, march):
    kid = live_state.WORLD_KID
    mid = int(march.get("id") or 0)
    mtype = int(march.get("type") or 0)
    _push(srv, conn, "notify_world_march_update", {
        "id": mid, "owner": MOCK_UID, "type": mtype, "change": march, "kid": kid})
    _push(srv, conn, "notify_player_march_update", {
        "id": mid, "type": mtype, "change": march, "kid": kid})


def _push_march_del(srv, conn, mid, mtype):
    kid = live_state.WORLD_KID
    _push(srv, conn, "notify_world_march_del", {
        "id": int(mid), "owner": MOCK_UID, "type": int(mtype), "kid": kid})
    _push(srv, conn, "notify_player_march_del", {
        "id": int(mid), "type": int(mtype), "ret_code": 0, "kid": kid})


def _norm_pairs(raw):
    """Normalise sproto *pair_int_int / *keyed structs into [(k, v)].

    pysproto decodes keyed arrays either as {k: {'k': k, 'v': v}} or
    {k: v} or [{k, v}, ...]; handle all shapes.
    """
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                kk = int(v.get("k", k))
                vv = int(v.get("v", v.get("count", 1)) or 1)
            else:
                kk = int(k)
                vv = int(v or 1)
            out.append((kk, vv))
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                kk = int(it.get("k", it.get("id", 0)) or 0)
                vv = int(it.get("v", it.get("count", 1)) or 1)
                if kk:
                    out.append((kk, vv))
            elif isinstance(it, (int, float)):
                out.append((int(it), 1))
    return out


def _march_squad(req, state):
    form = (req or {}).get("formation") or {}
    heroes = [{"k": k, "v": v} for k, v in _norm_pairs(form.get("hero_id"))]
    soldiers = [{"id": k, "count": v, "minor_wound": 0}
                for k, v in _norm_pairs(form.get("soldier"))]
    if not soldiers:
        # sensible default: use a slice of idle troops
        idle = state.data.get("soldiers", {}).get("idle", {})
        for sid_s, cnt in idle.items():
            if int(cnt) > 0 and len(soldiers) < 3:
                soldiers.append({"id": int(sid_s), "count": min(100, int(cnt)),
                                 "minor_wound": 0})
    if not heroes:
        heroes = [{"k": 50000, "v": 1}]
    return {"id": 1, "hero_id": heroes, "soldier": soldiers}


_MARCH_TYPES = {1, 2, 3, 4, 8, 20, 21, 22, 23, 25, 100, 101}


def _natural_march_check(st, req):
    """Validate a natural-start march request. Returns (code, pairs, mtype, ex, ey)."""
    endpoint = req.get("endpoint")
    form = req.get("formation")
    if not isinstance(endpoint, dict) or not isinstance(form, dict):
        return 3503, [], 0, 0, 0
    try:
        ex, ey = int(endpoint.get("x")), int(endpoint.get("y"))
    except (TypeError, ValueError):
        return 3503, [], 0, 0, 0
    if ex < 1 or ex > 1023 or ey < 1 or ey > 1023:
        return 3503, [], 0, 0, 0
    mtype = int(req.get("type") or 0)
    if mtype not in _MARCH_TYPES:
        return 3503, [], 0, 0, 0
    if _furnace_level(st) < 7:  # systemconfig.world_city.unlock_world_map_lv
        return 3503, [], 0, 0, 0
    pairs = _norm_pairs(form.get("soldier"))
    if not pairs:
        return 3503, [], 0, 0, 0
    idle = st.data.get("soldiers", {}).get("idle", {})
    for sid, cnt in pairs:
        if cnt <= 0 or _soldier_info(sid) is None:
            return 3503, [], 0, 0, 0
        if int(idle.get(str(sid), 0)) < cnt:
            return 51, [], 0, 0, 0
    # march squad capacity = world_march.default_troop_limit (500) + completed
    # research troop_limit_increase (AttributeHelper buff 10506).
    try:
        import research
        _cap = research.troop_limit(st.data)
    except Exception:  # noqa: BLE001
        _cap = 500
    if sum(cnt for _sid, cnt in pairs) > _cap:
        return 3503, [], 0, 0, 0
    heroes = _norm_pairs(form.get("hero_id"))
    if not heroes:
        return 3503, [], 0, 0, 0
    # pair_int_int for hero_id is {position: hero_id}
    for pos, hid in heroes:
        if st.hero(hid) is None:
            return 3503, [], 0, 0, 0
    return 0, pairs, mtype, ex, ey


def _return_march_troops(st, march):
    """Return surviving march troops to idle for natural-start marches."""
    if not isinstance(march, dict):
        return []
    if not march.get("_natural_troops"):
        return []
    idle = st.data.setdefault("soldiers", {}).setdefault("idle", {})
    back = []
    for sq in (march.get("squad_list") or {}).get("soldier") or []:
        if not isinstance(sq, dict):
            continue
        sid = int(sq.get("id") or 0)
        cnt = int(sq.get("count") or 0)
        if sid <= 0 or cnt <= 0:
            continue
        idle[str(sid)] = int(idle.get(str(sid), 0)) + cnt
        back.append({"id": sid, "count": cnt})
    march["_natural_troops"] = False
    return back


# Natural world-battle wounds: the client exposes no world-battle wound-rate
# config (hospital treatment_time/cost are per-soldier config values, but the
# share of a marching squad wounded in battle is server-side).  Estimated rule:
# 10% (ceil, at least 1) of each committed squad is wounded after a natural
# battle victory; wounded soldiers leave the march and wait in soldiers.wounded
# for the Hospital (building 331), survivors return home normally.
NATURAL_BATTLE_WOUND_PCT = 10


def _natural_battle_wounds(st, march: dict, now: int) -> list[dict]:
    """Move estimated battle wounded from a natural march to hospital state."""
    if not isinstance(march, dict) or not march.get("_natural_troops"):
        return []
    if not st.data.get("natural_start"):
        return []
    soldiers = (march.get("squad_list") or {}).get("soldier") or []
    wounded: dict[int, int] = {}
    for sq in soldiers:
        if not isinstance(sq, dict):
            continue
        sid = int(sq.get("id") or 0)
        cnt = int(sq.get("count") or 0)
        if sid <= 0 or cnt <= 0:
            continue
        w = max(1, (cnt * NATURAL_BATTLE_WOUND_PCT + 99) // 100)
        w = min(cnt, w)
        if w <= 0:
            continue
        sq["count"] = cnt - w
        wounded[sid] = wounded.get(sid, 0) + w
    if not wounded:
        return []
    wmap = st.data.setdefault("soldiers", {}).setdefault("wounded", {})
    for sid, cnt in wounded.items():
        wmap[str(sid)] = int(wmap.get(str(sid), 0)) + cnt
    pairs = [{"k": int(sid), "v": int(cnt)} for sid, cnt in sorted(wounded.items())]
    st.audit("hospital_wound", category="hospital",
             before={"wounded": {k: int(v) for k, v in wmap.items() if int(v) > 0}},
             after={"wounded": {str(p["k"]): int(wmap.get(str(p["k"]), 0)) for p in pairs}},
             detail={"march_id": int(march.get("id") or 0),
                     "source": "world_battle", "pct": NATURAL_BATTLE_WOUND_PCT,
                     "estimated": True})
    return pairs


def _furnace_level(st) -> int:
    try:
        return int(((st.data.get("buildings") or {}).get("301") or {}).get("lv") or 0)
    except (TypeError, ValueError):
        return 0


def world_march_create(srv, conn, req):
    st = srv.state
    req = req or {}
    now = _now()
    natural = bool(st.data.get("natural_start"))
    if natural and int(req.get("type") or 0) == 23:
        import truck_escort
        return truck_escort.dispatch(srv, conn, req)
    if natural and int(req.get("type") or 0) == 1001:
        # to_a_banquet: Thanksgiving Feast dining team (no troops/formation)
        import thanksgiving_feast
        return thanksgiving_feast.banquet_march(srv, conn, req)
    nat_pairs = []
    if natural:
        ncode, nat_pairs, mtype, _ex, _ey = _natural_march_check(st, req)
        if ncode:
            return ok(code=ncode)
    mtype = int(req.get("type") or 4)
    endpoint = req.get("endpoint") or {"x": 518, "y": 514}
    ex, ey = int(endpoint.get("x") or 518), int(endpoint.get("y") or 514)
    cp = _world(st).get("city_point") or {"x": 512, "y": 512}
    sx, sy = int(cp.get("x", 512)), int(cp.get("y", 512))
    # locate target object
    target = None
    want_type = {4: 2, 8: 2, 3: 3, 25: 105, 1: 1, 2: 1, 20: 20, 22: 20,
                 21: 24, 23: 24}.get(mtype)
    target = _find_world_obj(srv, ex, ey, want_type)
    if target is None:
        target = _find_world_obj(srv, ex, ey)
    target_type = int(target.get("type", 0)) if target else 0
    target_obj_id = int(target.get("id", 0)) if target else 0
    tpayload = {}
    if target:
        for k, v in target.items():
            if k == "point":
                continue
            if isinstance(v, dict):
                tpayload = v
                break
    if natural:
        if target is None:
            return ok(code=3503)
        if want_type and target_type != want_type:
            return ok(code=3503)
        if mtype in (2, 100):
            # Chief's City attack requires another Chief's city target (not own)
            tuid = int(tpayload.get("uid") or 0)
            if target_type != 1 or tuid <= 0 or tuid == MOCK_UID:
                return ok(code=3503)
        if mtype == 20:
            # Sunfire Castle attack: only during an active fight window, by an
            # alliance member, and only while an enemy alliance holds it.
            cw = st.data.get("capital_war") or {}
            if int(cw.get("state") or 0) != 3 or int(cw.get("endtime") or 0) <= now:
                return ok(code=3503)
            if st.alliance() is None:
                return ok(code=3503)
            occ = live_state.capital_occupant(st.data)
            if int(occ.get("aid") or 0) == int(live_state.MOCK_AID):
                return ok(code=3503)
    travel = 5
    # Alliance science "march_move_speed" boost shortens march travel time.
    # Base travel is the server's flat 5s model; the buff value/10000 is the
    # percent speed-up (tech 5001: 100..500 = +1%..+5%) -> int(5 / factor),
    # so 5s -> 4s once the tech is active (documented estimate; return trip
    # reuses the stored _travel).
    try:
        import alliance_science
        _f = alliance_science.speed_factor(st.data, "march_move_speed")
        if _f > 1.0:
            travel = max(1, int(travel / _f))
    except Exception:  # noqa: BLE001
        pass
    mid = 0
    with st.lock:
        w = _world(st)
        mid = int(w.get("next_march_id") or 5752001)
        w["next_march_id"] = mid + 1
        squad = _march_squad(req, st)
        march = {
            "id": mid, "owner": MOCK_UID,
            "startpoint": {"x": sx, "y": sy},
            "endpoint": {"x": ex, "y": ey},
            "move_startpoint": {"x": float(sx), "y": float(sy)},
            "move_endpoint": {"x": float(ex), "y": float(ey)},
            "starttime": now, "endtime": now + travel,
            "move_split_segment": [],
            "state": 2, "type": mtype,
            "squad_list": squad, "formationid": 1,
            "target_type": target_type, "aid": 0, "battletime": 0,
            "kid": live_state.WORLD_KID, "world_kid": live_state.WORLD_KID,
            "_phase": "going", "_target_obj_id": target_obj_id,
            "_travel": travel,
        }
        if mtype in (1, 2, 100) and isinstance(tpayload, dict) and tpayload:
            march["_target_city"] = dict(tpayload)
        extra = req.get("extra") or {}
        if mtype == 4:
            rid = int(tpayload.get("id") or 0)
            if not rid:
                # derive from point nearest known resource
                try:
                    import mock_server
                    for r_id, rx, ry in mock_server.WORLD_RESOURCES:
                        if abs(rx - ex) <= 1 and abs(ry - ey) <= 1:
                            rid = r_id
                            break
                except Exception:  # noqa: BLE001
                    pass
            if not rid:
                rid = 1250101
            march["collect_resource"] = {
                "refresh_id": rid,
                "target": target_obj_id or ex * 10000 + ey,
                "target_aid": 0, "target_side": 0,
            }
            march["_refresh_id"] = rid
            march["_collect_time"] = 12
        elif mtype == 3:
            monster_id = int(extra.get("monsterid") or tpayload.get("id") or 7100001)
            march["atk_monster"] = {"monster_id": monster_id}
            march["_monster_id"] = monster_id
            march["_work_time"] = 3
        elif mtype == 8:
            rid = int(tpayload.get("id") or 1250101)
            march["recon_resource"] = {
                "refresh_id": rid, "target": target_obj_id,
                "target_aid": 0, "target_side": 0,
            }
            march["_refresh_id"] = rid
        elif mtype == 1:
            march["recon_city"] = {"target": target_obj_id or 200217708,
                                   "target_aid": 0, "target_side": 0}
        elif mtype in (2, 100):
            march["atk_city"] = {"target": target_obj_id or 200217708,
                                 "target_aid": 0, "target_side": 0}
            march["_work_time"] = 3
        elif mtype in (25, 101):
            march["atk_world_boss"] = {
                "monster_id": int(extra.get("monsterid") or 1)}
            march["_work_time"] = 3
        elif mtype == 20:
            march["atk_capital"] = {"targetid": target_obj_id or 1}
            march["_work_time"] = 3
        elif mtype == 22:
            # recon_capital ("Gözetle" on the Sunfire Castle popup)
            march["recon_capital"] = {
                "targetid": target_obj_id or 1, "target_aid": 0, "target_side": 0}
        elif mtype == 21:
            # atk_tower (Sunfire towers, map type 24)
            march["atk_tower"] = {"targetid": target_obj_id or 0}
            march["_work_time"] = 3
            march["_tower_id"] = target_obj_id or 0
        elif mtype == 23:
            # recon_tower
            march["recon_tower"] = {
                "targetid": target_obj_id or 0, "target_aid": 0, "target_side": 0}
        else:
            march["_work_time"] = 3
        removed_troops = []
        if natural:
            idle = st.data.setdefault("soldiers", {}).setdefault("idle", {})
            for sid, cnt in nat_pairs:
                left = int(idle.get(str(sid), 0)) - int(cnt)
                if left > 0:
                    idle[str(sid)] = left
                else:
                    idle.pop(str(sid), None)
                removed_troops.append({"id": int(sid), "count": -int(cnt)})
            march["_natural_troops"] = True
        w["marches"][str(mid)] = march
        st.save()
        if natural:
            st.audit("world_march_start", category="world", before={"soldiers": 0},
                     after={"mid": mid, "type": mtype, "endpoint": {"x": ex, "y": ey}},
                     detail={"squad": march.get("squad_list"), "travel": travel})
    _push_march_add(srv, conn, march)
    if natural and removed_troops:
        _push(srv, conn, "notify_soldier_update", {"type": "del", "data": removed_troops})
    return ok(march_info=march)


@hl("req_world_march_recall")
def h_world_march_recall(srv, conn, req):
    st = srv.state
    mid = str(int((req or {}).get("id") or 0))
    removed = None
    back = []
    natural = bool(st.data.get("natural_start"))
    with st.lock:
        w = _world(st)
        removed = (w.get("marches") or {}).pop(mid, None)
        if removed and natural:
            back = _return_march_troops(st, removed)
            st.audit("world_march_recall", category="world", before={"mid": int(mid)},
                     after={"mid": int(mid), "returned": back}, detail={})
        st.save()
    if removed:
        _push_march_del(srv, conn, int(removed.get("id") or mid),
                        int(removed.get("type") or 0))
        if natural and back:
            _push(srv, conn, "notify_soldier_update",
                  {"type": "add", "data": [{"id": x["id"], "count": x["count"]} for x in back]})
    return ok()


@hl("req_world_march_off_work")
def h_world_march_off_work(srv, conn, req):
    return h_world_march_recall(srv, conn, req)


def _world_march_update(srv, conn, march):
    _push_march_update(srv, conn, march)


def _resource_reward_for(rid: int) -> tuple[int, int]:
    res = (rid // 100) % 10
    lvl = rid % 100 or 1
    res_id = {1: 102, 2: 103, 3: 104, 4: 105}.get(res, 103)
    return res_id, max(100, 300 * min(9, lvl))


# ===========================================================================
# arena (stateful opponents, fights, reports, rank, daily reward)
# ===========================================================================

def _arena(st) -> dict:
    a = st.data.setdefault("arena", {})
    now = _now()
    base = a.setdefault("base", {})
    base.setdefault("hero_array", [50000, 50001, 50002])
    base.setdefault("free_times_use", 0)
    base.setdefault("buy_times", 0)
    base.setdefault("left_times", 5)
    base.setdefault("last_reset_ts", now)
    base.setdefault("challenge_hero", [50000, 50001, 50002])
    base.setdefault("read_report_id", 0)
    base.setdefault("refresh_opponent_times", 5)
    base.setdefault("refresh_opponent_ts", now)
    base.setdefault("daily_reward", False)
    a.setdefault("rank", 120)
    a.setdefault("reports", [])
    a.setdefault("next_report", 681001)
    a.setdefault("defence_heroes", [50000, 50001, 50002])
    a.setdefault("daily_claimed", False)
    return a


def _arena_base(st) -> dict:
    b = dict(_arena(st)["base"])
    b["hero_array"] = list(b.get("hero_array") or [])
    b["challenge_hero"] = list(b.get("challenge_hero") or [])
    return b


def _arena_opponents(now: int) -> list[dict]:
    out = []
    for i, (uid, name, power) in enumerate((
            (200217708, "MockEnemy1", 28123456),
            (200217709, "MockEnemy2", 27555123),
            (200217710, "MockEnemy3", 26999876),
            (200217711, "MockEnemy4", 26555123))):
        out.append({
            "type": 0, "id": uid, "scores": 1500 - i * 10,
            "player_info": {
                "nickName": name, "lv": 30, "uid": uid, "offline_time": 3600,
                "power": power, "image": 1, "vip": 5, "language": "tr",
                "kid": live_state.WORLD_KID, "fid": 1001, "stove_lv": 30,
            },
            "defence_power": power - 500000, "no_opponent_info": False,
        })
    return out


def arena_dispatch(srv, conn, name, req):
    st = srv.state
    req = req or {}
    now = _now()
    if name in ("req_arena_get_opponent", "req_arena_slg_get_opponent"):
        return ok(opponents=_arena_opponents(now))
    if name in ("req_arena_refresh_opponent", "req_arena_slg_refresh_opponent"):
        with st.lock:
            a = _arena(st)
            base = a["base"]
            base["refresh_opponent_times"] = max(0, int(base.get("refresh_opponent_times", 0)))
            base["refresh_opponent_ts"] = now
            base["last_reset_ts"] = base.get("last_reset_ts", now)
            st.save()
        return ok(opponents=_arena_opponents(now),
                  refresh_opponent_times=int(base.get("refresh_opponent_times", 0)),
                  refresh_opponent_ts=now)
    if name == "req_arena_set_defence_heroes":
        heroes = list(req.get("hero_array") or [])
        with st.lock:
            a = _arena(st)
            a["base"]["hero_array"] = heroes
            a["defence_heroes"] = heroes
            st.save()
        return ok()
    if name in ("req_arena_get_defence_team_info", "req_arena_slg_get_defence_team_info"):
        with st.lock:
            a = _arena(st)
            heroes = list(a.get("base", {}).get("hero_array") or [50000, 50001, 50002])
            hmap = []
            for i, hid in enumerate(heroes):
                if int(hid or 0) > 0:
                    hmap.append({"pos": i + 1, "id": int(hid), "lv": 30, "star": 18,
                                 "training_lev": 0})
        return ok(hero_map=hmap, hero_list=hmap, soldier_map=[], expert_effect_map=[],
                  expert_list=[], power=live_state.POWER)
    if name == "req_arena_fight":
        opp = int(req.get("opponent_id") or 200217708)
        heroes = list(req.get("hero_array") or [])
        with st.lock:
            a = _arena(st)
            base = a["base"]
            rid = int(a.get("next_report") or 681001)
            a["next_report"] = rid + 1
            old_rank = int(a.get("rank") or 120)
            new_rank = max(1, old_rank - 24)
            win = True
            rep = {
                "id": rid, "atk_id": MOCK_UID, "atk_score_origin": 1500,
                "atk_score_new": 1520, "def_type": int(req.get("opponent_type") or 0),
                "def_id": opp, "def_score_origin": 1500, "def_score_new": 1480,
                "win": win, "revenged": False, "atk_attack_power": live_state.POWER,
                "atk_defence_power": 28765432, "def_defence_power": 28000000,
                "time": now, "is_slg": False,
            }
            a["rank"] = new_rank
            base["left_times"] = max(0, int(base.get("left_times", 0)) - 1)
            base["free_times_use"] = int(base.get("free_times_use", 0)) + 1
            if heroes:
                base["challenge_hero"] = heroes
            a["reports"].append(rep)
            if len(a["reports"]) > 50:
                del a["reports"][:-50]
            rewards = [{"id": 100001, "count": 50}, {"id": 100002, "count": 10}]
            for rw in rewards:
                st.add_item(int(rw["id"]), int(rw["count"]))
            st.save()
            base_out = _arena_base(st)
        use_heroes = [int(h) for h in (heroes or base_out.get("challenge_hero") or [50000, 50001, 50002]) if int(h or 0) >= 50000]
        return ok(base=base_out, report=rep, rank_old=old_rank, rank_new=new_rank,
                  rewards=rewards,
                  battle_data=_battle_data(seed=rid, version=1, battle_type=2,
                                           me_win=win, me_heroes=use_heroes),
                  pawn_status=[{"index": i, "hp": 100 if win else 0} for i in range(6)],
                  reward_expert_effect_map=[])
    if name == "req_arena_slg_fight":
        with st.lock:
            a = _arena(st)
            rid = int(a.get("next_report") or 681001)
            a["next_report"] = rid + 1
            rep = {
                "id": rid, "atk_id": MOCK_UID, "atk_score_origin": 1500,
                "atk_score_new": 1520, "def_type": int(req.get("opponent_type") or 0),
                "def_id": int(req.get("opponent_id") or 200217708),
                "def_score_origin": 1500, "def_score_new": 1480, "win": True,
                "revenged": False, "atk_attack_power": live_state.POWER,
                "atk_defence_power": 28765432, "def_defence_power": 28000000,
                "time": now, "is_slg": True,
            }
            a["reports"].append(rep)
            st.save()
            base_out = _arena_base(st)
        return ok(base=base_out, report=rep, rank_old=120, rank_new=96,
                  rewards=[{"id": 100001, "count": 50}], fight_result={"win": True},
                  reward_expert_effect_map=[])
    if name == "req_arena_report":
        return ok(reports=list(_arena(st).get("reports", [])))
    if name in ("req_arena_get_battle_data",):
        bd = _battle_data(seed=654321, version=1, battle_type=2)
        return ok(battle_data=bd, atk_attack_power=live_state.POWER,
                  def_defence_power=28765432)
    if name == "req_arena_slg_get_battle_data":
        return ok(battle_data=b"", atk_attack_power=live_state.POWER,
                  def_defence_power=28765432)
    if name == "req_arena_get_daily_reward":
        with st.lock:
            a = _arena(st)
            if not a["base"].get("daily_reward"):
                a["base"]["daily_reward"] = True
                a["daily_claimed"] = True
                st.add_res(101, 50)
                st.save()
            base_out = _arena_base(st)
        return ok(base=base_out)
    if name == "req_arena_buy_challenge_times":
        n = max(1, int(req.get("buy_times") or 1))
        with st.lock:
            a = _arena(st)
            a["base"]["buy_times"] = int(a["base"].get("buy_times", 0)) + n
            a["base"]["left_times"] = int(a["base"].get("left_times", 0)) + n
            st.save()
            base_out = _arena_base(st)
        return ok(base=base_out)
    if name == "req_arena_read_report":
        with st.lock:
            a = _arena(st)
            a["base"]["read_report_id"] = int(req.get("report_id") or 0)
            st.save()
        return ok()
    if name in ("req_arena_rank_range", "req_arena_slg_rank_range"):
        a = _arena(st)
        sc = 1520
        uid = MOCK_UID
        row = {"key": uid, "value": [sc]}
        list_data = [row,
                     {"key": 200217708, "value": [1500]},
                     {"key": 200217709, "value": [1490]},
                     {"key": 200217710, "value": [1480]}]
        return ok(list_data=list_data, data=row, rank=int(a.get("rank", 120)),
                  cross_groupid=0)
    if name == "req_arena_slg_get_formation_info":
        return ok(attack_formation={}, defence_formation={}, troop_limit=100000)
    if name == "req_arena_slg_set_defence_formation":
        return ok(troop_limit=100000, power=live_state.POWER)
    if name == "req_arena_slg_get_share_battle_data":
        return ok(battle_data=b"", atk_attack_power=live_state.POWER,
                  def_defence_power=28765432, battle_ts=now)
    return ok()


# ===========================================================================
# hero search / recruitment (config-driven gacha; fixes HeroRecruitResultView)
# ===========================================================================

import random as _random

_HERO_RECRUIT = None


def _hero_recruit_cfg() -> dict:
    global _HERO_RECRUIT
    if _HERO_RECRUIT is None:
        p = _Path(__file__).resolve().parent / "hero_recruit_data.json"
        try:
            _HERO_RECRUIT = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _HERO_RECRUIT = {"drops": {}, "search_conf": {}, "box_cost_score": 720}
    return _HERO_RECRUIT


def _hs_prepare(data: dict, now: int) -> dict:
    """Ensures the hero_search state block exists and regenerates free searches."""
    hs = data.setdefault("hero_search", {})
    hs.setdefault("free_search_times", 0)
    hs.setdefault("free_fresh_ts", now)
    hs.setdefault("total_score", 0)
    hs.setdefault("search_time", {})
    hs.setdefault("draw_seq", 0)
    hs.setdefault("epic_free_ts", 0)
    hs.setdefault("first_rewards", {})
    conf = _hero_recruit_cfg()["search_conf"].get("1", {})
    cap = int(conf.get("max_times", 5))
    interval = max(1, int(conf.get("time_interval", 300)))
    free = int(hs.get("free_search_times", 0))
    last = int(hs.get("free_fresh_ts") or now)
    if now > last and free < cap:
        gain = (now - last) // interval
        if gain > 0:
            free = min(cap, free + int(gain))
            last = last + int(gain) * interval
            hs["free_search_times"] = free
            hs["free_fresh_ts"] = last
    elif free >= cap:
        hs["free_fresh_ts"] = max(last, now) if now > last else last
    return hs


def _hs_search_time_list(hs: dict, now: int) -> list[dict]:
    conf = _hero_recruit_cfg()["search_conf"].get("1", {})
    cap = int(conf.get("max_times", 5))
    interval = int(conf.get("time_interval", 300))
    free = int(hs.get("free_search_times", 0))
    if free >= cap:
        nxt = (now // 86400 + 1) * 86400
    else:
        nxt = int(hs.get("free_fresh_ts", now)) + interval
    return [
        {"search_type": 1, "time": int(nxt)},
        {"search_type": 2, "time": int(hs.get("epic_free_ts", 0) or 0)},
    ]


def hero_search_push(data: dict, now: int | None = None) -> dict:
    now = now or _now()
    hs = _hs_prepare(data, now)
    return {
        "free_search_times": int(hs.get("free_search_times", 0)),
        "total_score": int(hs.get("total_score", 0)),
        "search_time": _hs_search_time_list(hs, now),
        "high_lev_first_rearch": False,
        "epic_first_rearch": bool(hs.get("first_rewards", {}).get("2")),
    }


def _hs_draw(rng, drop_id) -> tuple[int, int]:
    rates = _hero_recruit_cfg()["drops"].get(str(drop_id)) or []
    total = sum(int(r[2]) for r in rates)
    if total <= 0:
        return 500000, 1
    roll = rng.randrange(total)
    acc = 0
    for iid, amount, weight in rates:
        acc += int(weight)
        if roll < acc:
            return int(iid), int(amount)
    return int(rates[-1][0]), int(rates[-1][1])


def _hs_apply_item(st, hs, iid: int, amount: int, now: int, changes: list,
                   backpack_delta: dict, raw: dict):
    raw[iid] = raw.get(iid, 0) + amount
    if 50000 <= iid <= 50069:
        # hero card: unlock when missing, otherwise convert to hero shards
        if st.hero(iid) is None:
            if st.data.get("natural_start"):
                import hero_recruit as _hr
                st.data["heroes"][str(iid)] = _hr._new_hero(iid, now)
            else:
                import mock_server as _ms
                st.data["heroes"][str(iid)] = _ms.make_hero(iid, now)
            try:
                import daily as _daily
                _daily.add_progress(st, "recruit_hero", 1, now)
            except Exception:  # noqa: BLE001
                pass
            c = next((x for x in changes if x["hero"] == iid), None)
            if c:
                c["num"] += amount
            else:
                changes.append({"hero": iid, "num": amount})
        else:
            shard = 500000 + (iid - 50000)
            st.add_item(shard, amount)
            backpack_delta[shard] = backpack_delta.get(shard, 0) + amount
            c = next((x for x in changes if x["hero"] == iid), None)
            if c:
                c["num"] += amount
            else:
                changes.append({"hero": iid, "num": amount})
    elif 500000 <= iid < 500100:
        # hero shard item
        st.add_item(iid, amount)
        backpack_delta[iid] = backpack_delta.get(iid, 0) + amount
        hid = 50000 + (iid - 500000)
        c = next((x for x in changes if x["hero"] == hid), None)
        if c:
            c["num"] += amount
        else:
            changes.append({"hero": hid, "num": amount})
    elif iid in (101, 102, 103, 104, 105):
        st.add_res(iid, amount)
    else:
        st.add_item(iid, amount)
        backpack_delta[iid] = backpack_delta.get(iid, 0) + amount


def hero_search_times(srv, conn, req):
    """req_hero_search_times: real gacha with weights, costs and state updates."""
    st = srv.state
    req = req or {}
    now = _now()
    cfg = _hero_recruit_cfg()
    stype = int(req.get("search_type") or 1)
    cost_type = int(req.get("cost_type") or 1)
    times = int(req.get("times") or 1)
    if stype not in (1, 2, 3):
        stype = 1
    times = 10 if times > 1 else 1
    sconf = cfg["search_conf"].get(str(stype), {})
    with st.lock:
        hs = _hs_prepare(st.data, now)
        if stype == 3:
            cost = int(cfg.get("box_cost_score", 720)) * times
            if int(hs.get("total_score", 0)) < cost:
                return ok(code=4206)  # err_cost_item_fail
            hs["total_score"] = int(hs["total_score"]) - cost
        elif stype == 1:
            free = int(hs.get("free_search_times", 0))
            use_free = min(free, times) if cost_type == 1 else 0
            need = times - use_free
            item = int(sconf.get("cost_item", 600001))
            if need > 0:
                if st.item_count(item) < need:
                    return ok(code=51)  # err_item_not_enough
                st.add_item(item, -need)
            hs["free_search_times"] = free - use_free
            if use_free > 0 and free >= int(sconf.get("max_times", 5)):
                hs["free_fresh_ts"] = now
        else:  # stype == 2 (EPIC, free every 48h else silver key)
            free = 0
            if cost_type == 1 and now >= int(hs.get("epic_free_ts", 0) or 0):
                free = 1
            need = times - free
            item = int(sconf.get("cost_item", 600002))
            if need > 0:
                if st.item_count(item) < need:
                    return ok(code=51)  # err_item_not_enough
                st.add_item(item, -need)
            hs["epic_free_ts"] = now + int(sconf.get("time_interval", 172800))
        score_gain = int(sconf.get("score", 0)) * times
        if score_gain:
            hs["total_score"] = min(99999999, int(hs.get("total_score", 0)) + score_gain)
        hs["draw_seq"] = int(hs.get("draw_seq", 0)) + 1
        seq = int(hs["draw_seq"])
        rng = _random.Random(((int(st.data.get("uid") or 0) + 7) * 1000003) ^ (seq * 7919) ^ (now & 0xFFFFFF))
        raw = {}
        changes = []
        backpack_delta = {}
        if stype == 2 and not hs["first_rewards"].get("2") and sconf.get("first_reward"):
            fr = sconf["first_reward"]
            _hs_apply_item(st, hs, int(fr[0]), int(fr[1]), now, changes, backpack_delta, raw)
            hs["first_rewards"]["2"] = True
        for _ in range(times):
            iid, amt = _hs_draw(rng, sconf.get("drop_id", 800001))
            _hs_apply_item(st, hs, iid, amt, now, changes, backpack_delta, raw)
            fd = int(sconf.get("fixed_drop") or 0)
            if fd:
                fi, fa = _hs_draw(rng, fd)
                _hs_apply_item(st, hs, fi, fa, now, changes, backpack_delta, raw)
            fx = sconf.get("fixed_reward")
            if fx:
                _hs_apply_item(st, hs, int(fx[0]), int(fx[1]), now, changes, backpack_delta, raw)
        if not raw:
            _hs_apply_item(st, hs, 500000, 1, now, changes, backpack_delta, raw)
        try:
            import daily as _daily
            if stype == 1:
                _daily.add_progress(st, "recruit_advanced", times, now)
            elif stype == 2:
                _daily.add_progress(st, "recruit_epic", times, now)
        except Exception:  # noqa: BLE001
            pass
        st.save()
        push_data = hero_search_push(st.data, now)
        stime = _hs_search_time_list(hs, now)
        free_now = int(hs.get("free_search_times", 0))
    if backpack_delta:
        _push(srv, conn, "notify_backpack_update", {
            "type": "add",
            "data": [{"id": k, "count": v} for k, v in backpack_delta.items()],
        })
    _push(srv, conn, "notify_hero_search_data", push_data)
    reward_before = [{"id": k, "count": v} for k, v in raw.items()]
    sort_reward = [{"id": 1, "reward": [{"id": k, "count": v} for k, v in raw.items()]}]
    return ok(hero_change_map=changes, search_time=stime,
              reward_before_change=reward_before, sort_reward=sort_reward,
              free_search_times=free_now)


# ===========================================================================
# market / shop (store catalog)
# ===========================================================================

import json
from pathlib import Path as _Path

_SHOP_CATALOG = None


def _shop_catalog() -> dict:
    global _SHOP_CATALOG
    if _SHOP_CATALOG is None:
        p = _Path(__file__).resolve().parent / "shop_catalog.json"
        try:
            _SHOP_CATALOG = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _SHOP_CATALOG = {"stores": {}, "fixed": {}, "meta": {}}
    return _SHOP_CATALOG


def _shop_state(st) -> dict:
    s = st.data.setdefault("shop", {})
    s.setdefault("buys", {})
    s.setdefault("refresh", {})
    s.setdefault("first_refresh", {})
    return s


def _shop_items(store_id: int) -> list[dict]:
    cat = _shop_catalog()
    return (cat.get("fixed", {}).get(str(store_id))
            or cat.get("stores", {}).get(str(store_id))
            or [])


def _shop_cond_ok(data: dict, cond, now: int) -> bool:
    """Goods availability condition (populated for the crystal/spar store 1101
    from client store_item_sp_conf.refresh_condition):
      type 11 -> BattleFieldDay (server open day, UTC anchor) >= value
      type 24 -> BattleFieldDayRange [lo, hi] inclusive
    Empty/absent condition = always available; unknown types are treated as
    unavailable (never silently granted)."""
    if not cond:
        return True
    if not isinstance(cond, (list, tuple)):
        return False
    import unlock_module
    day = unlock_module.server_day(data, now)
    t = int(cond[0])
    if t == 11 and len(cond) >= 2:
        return day >= int(cond[1])
    if t == 24 and len(cond) >= 3:
        return int(cond[1]) <= day <= int(cond[2])
    return False


# Natural accounts: store 1101 (Crystal Refining Lab / spar shop) opens on
# BattleFieldDay 225 (client store_base_conf[11011].condition = [11, 225]).
_SHOP_NATURAL_OPEN_DAY = {1101: 225}


def _shop_natural_locked(st, store_id: int, now: int) -> bool:
    if not st.data.get("natural_start"):
        return False
    if int(store_id) == 3401:
        # Alliance Mobilization store: open only during the activity
        # (activiting or settlement stage).
        try:
            import mobilization as _mob
            return not _mob.store_open(st.data, now)
        except Exception:  # noqa: BLE001
            return True
    if int(store_id) == 2401:
        # Brawl War shop (Brawl Coin 620288): open only while the weekly
        # Brawl War Fight/Show stage runs and the account is eligible.
        try:
            import brawl_war as _bw
            return not _bw.store_open(st.data, now)
        except Exception:  # noqa: BLE001
            return True
    if int(store_id) == 2601:
        # SLG 3 League store (League Coin 700101): open only during the
        # 8-day SLG 3 League window (sign-up start .. display end) and
        # Furnace >= 30 (same gate as the event init push).
        try:
            import slg3_league as _slg3
            return not _slg3.store_open(st.data, now)
        except Exception:  # noqa: BLE001
            return True
    day = _SHOP_NATURAL_OPEN_DAY.get(int(store_id))
    if not day:
        return False
    import unlock_module
    return unlock_module.server_day(st.data, now) < day


_STORE_OPEN_CFG = None


def _store_open_cfg() -> dict:
    """Client store_base_conf LockCondition rows (tools/store_open_config.json)."""
    global _STORE_OPEN_CFG
    if _STORE_OPEN_CFG is None:
        p = _Path(__file__).resolve().parent / "store_open_config.json"
        try:
            _STORE_OPEN_CFG = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _STORE_OPEN_CFG = {"stores": {}, "fixed_store_ids": [],
                               "special_store_ids": [], "module_gated_store_ids": []}
    return _STORE_OPEN_CFG


def _store_lock_cond_ok(data: dict, cond: list, now: int) -> bool:
    """Evaluate a parsed store_base_conf LockCondition (see gen_store_open_config)."""
    if not cond:
        return True
    import unlock_module
    day = unlock_module.server_day(data, now)
    for part in cond:
        t = int(part.get("type") or 0)
        if t == 1:  # Stove = Furnace level
            furn = int(((data.get("buildings") or {}).get("301") or {}).get("lv") or 0)
            if furn < int(part.get("value") or 0):
                return False
        elif t == 2:  # VIP level
            vip = int((data.get("vip") or {}).get("vip_lv") or 0)
            if vip < int(part.get("value") or 0):
                return False
        elif t == 5:  # BuildingUnlock [5, bid, lv]
            b = (data.get("buildings") or {}).get(str(int(part.get("bid") or 0))) or {}
            if int(b.get("lv") or 0) < int(part.get("lv") or 0):
                return False
        elif t == 10:  # OpenServerDay
            if day < int(part.get("value") or 0):
                return False
        elif t == 11:  # BattleFieldDay (server day used as BFD)
            if day < int(part.get("value") or 0):
                return False
        elif t == 39:  # Timestamp (active once server time passed it)
            if int(now) < int(part.get("value") or 0):
                return False
        elif t == 49:  # OpenServerWeekRange
            week = (day - 1) // 7 + 1
            if not (int(part.get("start") or 0) <= week <= int(part.get("end") or 0)):
                return False
        else:
            return False
    return True


def _store_conf_available(data: dict, store_id: int, now: int) -> bool:
    """Mirror client StoreRead.GetStoreConf(storeId): an active store_base_conf
    row exists for store_type == store_id.  Fixed/special stores never call it."""
    cfg = _store_open_cfg()
    sid = int(store_id)
    if sid in {int(x) for x in cfg.get("fixed_store_ids") or []}:
        return True
    if sid in {int(x) for x in cfg.get("special_store_ids") or []}:
        return True
    ent = (cfg.get("stores") or {}).get(str(sid))
    if not ent:
        return True  # unknown/non-config store id: legacy behaviour (empty goods)
    rows = ent.get("rows") or []
    if not rows:
        return True
    return any(_store_lock_cond_ok(data, r.get("parsed") or [], now) for r in rows)


def _store_base_locked(st, store_id: int, now: int) -> bool:
    """Locked by client store_base_conf (no active GetStoreConf row); module
    gated stores (1101/2401/2601/3401) are handled by _shop_natural_locked."""
    sid = int(store_id)
    cfg = _store_open_cfg()
    if sid in {int(x) for x in cfg.get("module_gated_store_ids") or []}:
        return False
    return not _store_conf_available(st.data, sid, now)


def _shop_info_visible(st, store_id: int, now: int) -> bool:
    """Whether req_shop_info_array should return this store's info.

    Sending an info struct for a store whose client GetStoreConf(storeId) is nil
    leaves StoreInfo._fresgCostCfs nil and crashes the client red-point update
    (StoreHelper.GetRefreshGoodsPrice / GetRedPointVendor for store 801 Vendor
    on a Furnace 1 account).  Module-gated stores (1101/2401/2601/3401) keep
    their dedicated gates via _shop_natural_locked."""
    sid = int(store_id)
    if _shop_natural_locked(st, sid, now):
        return False
    cfg = _store_open_cfg()
    if sid in {int(x) for x in cfg.get("module_gated_store_ids") or []}:
        return True
    return _store_conf_available(st.data, sid, now)


def _shop_goods_list(st, store_id: int, now: int | None = None) -> list[dict]:
    now = _now() if now is None else int(now)
    shop = _shop_state(st)
    out = []
    for it in _shop_items(store_id):
        if not _shop_cond_ok(st.data, it.get("refresh_condition"), now):
            continue
        cid = int(it["conf_id"])
        bought = int(shop["buys"].get("%s:%s" % (store_id, cid), 0))
        out.append({"id": cid, "conf_id": cid, "buy_count": bought, "tag": 0,
                    "grid_id": len(out) + 1, "unlock_ts": 0})
    return out


def _shop_payload(st, store_id: int, now: int | None = None) -> dict:
    now = now or _now()
    shop = _shop_state(st)
    sid = str(store_id)
    if sid not in shop["first_refresh"]:
        shop["first_refresh"][sid] = now
    return {
        "id": int(store_id),
        "goods": _shop_goods_list(st, store_id, now),
        "last_refresh_ts": now,
        "refresh_times": int(shop["refresh"].get(sid, 0)),
        "first_refresh_time": int(shop["first_refresh"][sid]),
        "expert_count": 0,
    }


@hl("req_shop_info_array")
def h_shop_info_array(srv, conn, req):
    st = srv.state
    now = _now()
    ids = []
    for x in (req or {}).get("arr_id") or []:
        try:
            ids.append(int(x))
        except (TypeError, ValueError):
            pass
    if not ids:
        ids = [101, 201, 301, 701, 801]
    with st.lock:
        # keep a record of requested shop tabs
        st.data.setdefault("shop", {})["info_array_ids"] = ids
        st.data["shop"]["info_array_calls"] = int(
            st.data["shop"].get("info_array_calls", 0)) + 1
        # Only stores whose client store_base_conf row is active (omit locked
        # stores: their StoreInfo._fresgCostCfs stays nil and crashes redpoints).
        visible = [sid for sid in ids if _shop_info_visible(st, sid, now)]
        st.data["shop"]["info_array_visible_ids"] = visible
        infos = [_shop_payload(st, sid, now) for sid in visible]
        st.save()
    return ok(map_info=infos)


@hl("req_shop_info")
def h_shop_info(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("shop_id") or 101)
    now = _now()
    if _shop_natural_locked(st, sid, now) or _store_base_locked(st, sid, now):
        return ok(code=3503)
    with st.lock:
        info = _shop_payload(st, sid, now)
        st.save()
    return ok(info=info)


@hl("req_shop_refresh")
def h_shop_refresh(srv, conn, req):
    st = srv.state
    sid = int((req or {}).get("shop_id") or 101)
    now = _now()
    if _shop_natural_locked(st, sid, now) or _store_base_locked(st, sid, now):
        return ok(code=3503)
    with st.lock:
        shop = _shop_state(st)
        key = str(sid)
        shop["refresh"][key] = int(shop["refresh"].get(key, 0)) + 1
        info = _shop_payload(st, sid, now)
        st.save()
    return ok(info=info)


@hl("req_shop_buy")
def h_shop_buy(srv, conn, req):
    st = srv.state
    req = req or {}
    sid = int(req.get("shop_id") or 0)
    gid = int(req.get("goods_id") or 0)
    cnt = max(1, int(req.get("count") or 1))
    now = _now()
    items = _shop_items(sid)
    it = next((x for x in items if int(x["conf_id"]) == gid), None)
    if it is None:
        # search all catalogs by conf_id
        cat = _shop_catalog()
        for group in ("fixed", "stores"):
            for slist in cat.get(group, {}).values():
                for x in slist:
                    if int(x["conf_id"]) == gid:
                        it = x
                        break
                if it:
                    break
            if it:
                break
    if it is None:
        return ok(code=3503)  # unknown goods: never grant pseudo-items
    if _shop_natural_locked(st, sid, now) or _store_base_locked(st, sid, now):
        return ok(code=3503)
    if not _shop_cond_ok(st.data, it.get("refresh_condition"), now):
        return ok(code=3503)  # goods not available in the current server-day window
    with st.lock:
        shop = _shop_state(st)
        key = "%s:%s" % (sid, gid)
        total = int(shop["buys"].get(key, 0)) + cnt
        limit = int(it.get("limit") or 0)
        if limit > 0 and total > limit:
            return ok(code=3503)
        price = int(it.get("price") or 0)
        cur = int(it.get("currency") or 101)
        spent_res, spent_bag = [], []
        if price > 0:
            need = price * cnt
            if str(cur) in (st.data.get("resources") or {}):
                if st.res(cur) < need:
                    return ok(code=51)
                st.spend(cur, need)
                st.note_resource_reason(cur, "shop_buy")
                spent_res = [{"id": cur, "count": need}]
            else:
                if st.item_count(cur) < need:
                    return ok(code=51)
                st.add_item(cur, -need)
                spent_bag = [{"id": cur, "count": -need}]
        shop["buys"][key] = total
        item_id = int(it.get("item_id") or gid)
        # per-purchase item count from store_item_sp_conf (e.g. spar shop 1101:
        # 10x 100081 -> 13x 100083); defaults to 1 for the base catalog rows
        per = max(1, int(it.get("count") or 1))
        give = per * cnt
        st.add_item(item_id, give)
        st.save()
        st.audit("shop_buy", category="shop", before={"buys": total - cnt},
                 after={"buys": total}, detail={"shop_id": sid, "conf_id": gid,
                                                "item_id": item_id, "count": cnt,
                                                "give": give, "per_unit": per,
                                                "spent_res": spent_res, "spent_bag": spent_bag})
    good = {"id": gid, "conf_id": gid, "buy_count": total, "tag": 0,
            "grid_id": 1, "unlock_ts": 0}
    if spent_res:
        _push(srv, conn, "notify_resource_update", {"type": "del", "data": spent_res})
    _push(srv, conn, "notify_backpack_update",
          {"type": "add", "data": spent_bag + [{"id": item_id, "count": give}]})
    return ok(goods=good, new_goods=good)


# ===========================================================================
# likes / alliance announcement likes
# ===========================================================================

def _likes(st) -> dict:
    return st.data.setdefault("likes", {"selected": {}, "counts": {}, "options": {}
                                        if False else {}})


@hl("req_like_get")
def h_like_get(srv, conn, req):
    st = srv.state
    lid = int((req or {}).get("id") or 0)
    with st.lock:
        lk = _likes(st)
        cnt = int(lk["counts"].get(str(lid), 1))
        lk["counts"][str(lid)] = cnt
        st.save()
    return ok(value=cnt)


@hl("req_like_incr")
def h_like_incr(srv, conn, req):
    st = srv.state
    req = req or {}
    lid = int(req.get("id") or 0)
    cancel = bool(req.get("cancel"))
    with st.lock:
        lk = _likes(st)
        key = str(lid)
        cur = int(lk["counts"].get(key, 1))
        was = bool(lk["selected"].get(key))
        if cancel and was:
            cur = max(0, cur - 1)
        elif not cancel and not was:
            cur += 1
        lk["selected"][key] = not cancel
        lk["counts"][key] = cur
        st.save()
    return ok(value=cur)


@hl("req_like_get_all_options_value", "req_like_incr_single_option")
def h_like_options(srv, conn, req):
    st = srv.state
    req = req or {}
    lid = int(req.get("id") or 0)
    opt = int(req.get("option") or 0)
    with st.lock:
        lk = _likes(st)
        om = lk.setdefault("options", {}).setdefault(str(lid), {})
        if "option" in req:
            cur = int(om.get(str(opt), 0))
            om[str(opt)] = max(0, cur + (-1 if req.get("cancel") else 1))
        if not om:
            om["1"] = 1
        vmap = [{"k": int(k), "v": int(v)} for k, v in om.items()]
        st.save()
    return ok(value_map=vmap)


@hl("req_alliance_cur_notice_like_data")
def h_alliance_notice_like(srv, conn, req):
    st = srv.state
    with st.lock:
        lk = _likes(st)
        ad = lk.setdefault("alliance_notice", {"like": 3, "unlike": 0, "type": 0})
        st.save()
    return ok(like_data=dict(ad))


@hl("req_alliance_like_notice")
def h_alliance_like_notice(srv, conn, req):
    st = srv.state
    req = req or {}
    typ = int(req.get("type") or 0)
    with st.lock:
        lk = _likes(st)
        ad = lk.setdefault("alliance_notice", {"like": 3, "unlike": 0, "type": 0})
        old = int(ad.get("type", 0))
        if typ == 1:
            if old == 1:
                ad["like"] = max(0, int(ad["like"]) - 1)
                ad["type"] = 0
            else:
                if old == 2:
                    ad["unlike"] = max(0, int(ad["unlike"]) - 1)
                ad["like"] = int(ad["like"]) + 1
                ad["type"] = 1
        elif typ == 2:
            if old == 2:
                ad["unlike"] = max(0, int(ad["unlike"]) - 1)
                ad["type"] = 0
            else:
                if old == 1:
                    ad["like"] = max(0, int(ad["like"]) - 1)
                ad["unlike"] = int(ad["unlike"]) + 1
                ad["type"] = 2
        st.save()
    return ok(like=int(ad["like"]), unlike=int(ad["unlike"]), last_time=_now())


# ===========================================================================
# timers (called by mock_server heartbeat/background tick)
# ===========================================================================

def tick(srv, conn, now: int | None = None):
    now = now or _now()
    st = srv.state
    due_queues = []
    due_barracks = []
    daily_updates: list[dict] = []
    spar_lab_updates: list[dict] = []
    fcweek_updates: list[dict] = []
    march_events = []
    with st.lock:
        try:
            import economy as _economy
            econ_gains = _economy.accrue(st, now)
        except Exception as e:  # noqa: BLE001
            econ_gains = {}
            try:
                srv.log("[economy] accrue failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass
        q = st.data.get("queues")
        if isinstance(q, dict):
            for ent in (q.get("map") or {}).values():
                if int(ent.get("status", 1)) == 2 and int(ent.get("end_time", 0)) <= now:
                    due_queues.append(int(ent["qid"]))
        training = st.data.get("soldiers", {}).get("training") or {}
        for bid, tr in training.items():
            if isinstance(tr, dict) and int(tr.get("finish_ts", 0)) <= now:
                due_barracks.append(str(bid))
        w = st.data.get("world") or {}
        marches = w.get("marches") or {}
        for mid, m in list(marches.items()):
            if not isinstance(m, dict):
                continue
            mtype = int(m.get("type") or 0)
            state = int(m.get("state") or 0)
            if state == 2 and int(m.get("endtime") or 0) <= now:
                if mtype == 4:
                    m["state"] = 3
                    m["_phase"] = "working"
                    m["_work_end"] = now + int(m.get("_collect_time") or 12)
                    m["endtime"] = m["_work_end"]
                elif mtype in (1, 8):
                    m["state"] = 4
                    m["_phase"] = "returning"
                    m["endtime"] = now + int(m.get("_travel") or 5)
                    if mtype == 8:
                        crid = int(m.get("_refresh_id") or 1250101)
                        it = _intel(st)
                        eid = int(it.get("next_id") or 1)
                        it["next_id"] = eid + 1
                        it.setdefault("events", {})[str(eid)] = {
                            "id": eid, "status": 5, "ts": now, "resource_id": crid}
                else:
                    m["state"] = 3
                    m["_phase"] = "working"
                    m["_work_end"] = now + int(m.get("_work_time") or 3)
                    m["endtime"] = m["_work_end"]
                march_events.append(("update", mid, dict(m)))
                ex, ey = int(m["endpoint"]["x"]), int(m["endpoint"]["y"])
                if mtype == 3:
                    march_events.append(("monster_anim", mid, {"x": ex, "y": ey, "win": False, "ts": now}))
                elif mtype == 4:
                    march_events.append(("resource_mark", mid, {"x": ex, "y": ey, "march_id": int(m["id"])}))
                elif mtype in (1, 8):
                    tc = m.get("_target_city") if isinstance(m.get("_target_city"), dict) else {}
                    march_events.append(("scout_mail", mid, {
                        "x": ex, "y": ey, "kind": mtype,
                        "target_uid": int(tc.get("uid") or 0)}))
            elif state == 3 and int(m.get("_work_end") or m.get("endtime") or 0) <= now:
                ex, ey = int(m["endpoint"]["x"]), int(m["endpoint"]["y"])
                if mtype == 1001:
                    try:
                        import thanksgiving_feast as _tf
                        _tfp = _tf.arrive_banquet_march(st, m, now)
                        if _tfp:
                            march_events.append(("feast_pushes", mid, _tfp))
                    except Exception as _e:  # noqa: BLE001
                        try:
                            srv.log("[thanksgiving_feast] banquet arrival failed: %r" % (_e,))
                        except Exception:  # noqa: BLE001
                            pass
                if mtype == 4:
                    rid = int(m.get("_refresh_id") or 1250101)
                    res_id, amt = _resource_reward_for(rid)
                    try:
                        import alliance_science as _as
                        _attr = {102: "collect_meat", 103: "collect_wood",
                                 104: "collect_coal", 105: "collect_steel"}.get(res_id)
                        if _attr:
                            amt = max(1, int(round(amt * _as.speed_factor(st.data, _attr))))
                    except Exception:  # noqa: BLE001
                        pass
                    st.add_res(res_id, amt)
                    st.note_resource_reason(res_id, "world_gather")
                    m["_reward"] = [{"id": res_id, "count": amt}]
                    march_events.append(("resource", mid, [{"id": res_id, "count": amt}]))
                    try:
                        import daily as _daily
                        daily_updates.extend(_daily.add_progress(st, "gather_%d" % res_id, amt, now))
                        daily_updates.extend(_daily.add_progress(st, "gather_any", 1, now))
                    except Exception:  # noqa: BLE001
                        pass
                    try:
                        import spar_laboratory as _slab
                        spar_lab_updates.extend(_slab.on_resource_gathered(st, res_id, amt, now))
                    except Exception as e:  # noqa: BLE001
                        try:
                            srv.log("[spar_laboratory] gather hook failed: %r" % (e,))
                        except Exception:  # noqa: BLE001
                            pass
                    try:
                        import mobilization as _mob
                        _mob.on_gather(st, res_id, amt, now)
                    except Exception:  # noqa: BLE001
                        pass
                    try:
                        import slg3_league as _slg3
                        _slg3.on_hook(st, "gather_resource", amt, now, res_id=res_id)
                    except Exception:  # noqa: BLE001
                        pass
                elif mtype in (2, 100) and st.data.get("natural_start"):
                    # Chief's City attack: real engine battletype 7 (City),
                    # report + casualties + structured battle mail + city
                    # casualty skills (201/401 helper) from real state.
                    try:
                        import world_battle as _wb
                        _wb.resolve_city_march(srv, st, m, now, march_events)
                    except Exception as _e:  # noqa: BLE001
                        try:
                            srv.log("[world_battle] city battle failed: %r" % (_e,))
                        except Exception:  # noqa: BLE001
                            pass
                        m["battleresult"] = 2
                        m["_battle"] = {"engine": "original_v1.35.46", "win": False,
                                        "error": "city_battle_exception"}
                elif mtype == 20 and st.data.get("natural_start"):
                    # Sunfire Castle (Capital War): real attacker formation vs
                    # the current occupant's real profile (Ragnar when enemy-held).
                    try:
                        import world_battle as _wb
                        wres = _wb.resolve_city_march(srv, st, m, now, march_events, capital=True)
                        if wres and wres.get("win"):
                            cap = _capture_capital(st, now)
                            march_events.append(("capital_capture", mid, cap))
                    except Exception as _e:  # noqa: BLE001
                        try:
                            srv.log("[world_battle] capital battle failed: %r" % (_e,))
                        except Exception:  # noqa: BLE001
                            pass
                        m["battleresult"] = 2
                        m["_battle"] = {"engine": "original_v1.35.46", "win": False,
                                        "error": "capital_battle_exception"}
                elif mtype in (2, 3, 25, 100, 101):
                    # --- original client battle engine for world marches ---
                    wb_win = True
                    wb_meta = None
                    if st.data.get("natural_start"):
                        try:
                            import battle_stats as _bs
                            sq = m.get("squad_list") or {}
                            hlist = []
                            for hh in (sq.get("hero_id") or []):
                                if isinstance(hh, dict):
                                    hk = int(hh.get("k") or 0); hv = int(hh.get("v") or 0)
                                    if hv > 0:
                                        hlist.append([hk if hk > 0 else len(hlist) + 1, hv])
                            slist = []
                            for ss in (sq.get("soldier") or []):
                                if isinstance(ss, dict):
                                    sid = int(ss.get("id") or 0); cnt = int(ss.get("count") or 0)
                                    if sid > 0 and cnt > 0:
                                        slist.append({"id": sid, "count": cnt})
                            atk_side = _bs.side_from_soldier_list(st.data, hlist, slist) if hlist else {}
                            if atk_side:
                                arating = max(1, _bs.side_rating(atk_side))
                                if mtype in (3, 101):
                                    mid_m = int(m.get("_monster_id") or 7100001)
                                    mlv = mid_m - 7100000 if 7100001 <= mid_m <= 7100029 else 10
                                    mlv = max(1, min(29, mlv))
                                    enemy_rating = 700 * mlv * mlv
                                elif mtype in (2, 100):
                                    tlv = 30
                                    try:
                                        tobj = _find_world_obj(srv, ex, ey, 1) or {}
                                        for vv in tobj.values():
                                            if isinstance(vv, dict) and vv.get("lv") is not None:
                                                tlv = int(vv.get("lv") or 30); break
                                    except Exception:  # noqa: BLE001
                                        tlv = 30
                                    enemy_rating = max(100, int(arating * (0.45 + 0.03 * tlv)))
                                elif mtype == 20:
                                    enemy_rating = max(100, int(arating * 0.75))
                                elif mtype in (25,):
                                    enemy_rating = max(100, int(arating * 2.0))
                                else:
                                    enemy_rating = max(100, int(arating * 0.9))
                                seed_wb = 960000 + ((int(mid) * 131 + mtype * 7) % 100000)
                                flat_wb = _bs.make_battle(
                                    atk_side, _bs.mirror_enemy_side(atk_side, enemy_rating),
                                    seed=seed_wb, battle_type=2, limit_time=120000,
                                    battle_id=int(mid))
                                _bs.attach_expert_effect_map(flat_wb, st.data)
                                er_wb = _bs.simulate(flat_wb)
                                wb_win = bool(er_wb["is_victory"])
                                wb_meta = {
                                    "engine": "original_v1.35.46", "seed": seed_wb,
                                    "win": bool(wb_win),
                                    "time": int(er_wb.get("battle_time") or 0),
                                    "frames": int(er_wb.get("frames") or 0),
                                    "timeout": bool(er_wb.get("is_timeout")),
                                    "end_data": er_wb.get("end_data") or [],
                                    "atk_rating": arating, "enemy_rating": int(enemy_rating),
                                    "enemy_projected": True,
                                }
                        except Exception as _e:  # noqa: BLE001
                            wb_meta = None
                    m["_battle"] = wb_meta
                    if not wb_win:
                        m["battleresult"] = 2
                        wound_pairs = _natural_battle_wounds(st, m, now)
                        if wound_pairs:
                            march_events.append(("wounded", mid, wound_pairs))
                        if mtype in (2, 3, 20, 21, 100):
                            march_events.append(("battle_mail", mid, {"x": ex, "y": ey, "type": mtype}))
                        try:
                            st.audit("world_battle_lost", category="world",
                                     before={"march_id": int(mid), "type": int(mtype)},
                                     after={"win": False}, detail={"battle": wb_meta})
                        except Exception:  # noqa: BLE001
                            pass
                    else:
                        st.add_res(101, 5)
                        st.add_res(102, 200)
                        st.add_res(103, 200)
                        st.note_resource_reason(101, "world_battle")
                        st.note_resource_reason(102, "world_battle")
                        st.note_resource_reason(103, "world_battle")
                        m["battleresult"] = 1
                        wound_pairs = _natural_battle_wounds(st, m, now)
                        if wound_pairs:
                            march_events.append(("wounded", mid, wound_pairs))
                        if mtype == 3:
                            try:
                                import daily as _daily
                                daily_updates.extend(_daily.add_progress(st, "defeat_polar_terror", 1, now))
                                _daily.add_progress(st, "defeat_beast", 1, now)
                            except Exception:  # noqa: BLE001
                                pass
                            try:
                                import firecrystal_week as _fcw
                                fcweek_updates.extend(_fcw.on_daily_progress(
                                    st, "defeat_polar_terror", 1, now))
                            except Exception as _e:  # noqa: BLE001
                                try:
                                    srv.log("[firecrystal_week] polar hook failed: %r" % (_e,))
                                except Exception:  # noqa: BLE001
                                    pass
                            try:
                                import slg3_league as _slg3
                                _slg3.on_hook(st, "defeat_polar_terror", 1, now)
                            except Exception as _e:  # noqa: BLE001
                                try:
                                    srv.log("[slg3_league] polar hook failed: %r" % (_e,))
                                except Exception:  # noqa: BLE001
                                    pass
                        try:
                            import mobilization as _mob
                            _mob.on_monster_kill(st, mtype, now)
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            import frozen_soil as _fs
                            _fs.on_monster_kill(st, mtype, now)
                        except Exception:  # noqa: BLE001
                            pass
                        march_events.append(("resource", mid, [
                            {"id": 102, "count": 200}, {"id": 103, "count": 200},
                            {"id": 101, "count": 5}]))
                        if mtype == 20:
                            cap = _capture_capital(st, now)
                            march_events.append(("capital_capture", mid, cap))
                        if mtype == 21:
                            tid = int(m.get("_tower_id") or 0)
                            if tid:
                                tws = w.setdefault("towers", {})
                                tw = dict(tws.get(str(tid)) or {})
                                tw.update({"state": 0, "aid": live_state.MOCK_AID,
                                           "uid": MOCK_UID, "abbr": "MCKL",
                                           "name": "MockLegion", "nick": st.data.get("nickname", "Dave"),
                                           "flag": 1, "flag_bg": 2, "endtime": now + 3600})
                                tws[str(tid)] = tw
                                march_events.append(("tower_capture", mid, {"tower_id": tid, "x": ex, "y": ey}))
                        if mtype == 3:
                            march_events.append(("monster_anim", mid, {"x": ex, "y": ey, "win": True, "ts": now}))
                            w.setdefault("monster_respawns", []).append({"x": ex, "y": ey, "at": now + 12})
                        if mtype in (2, 3, 20, 21, 100):
                            march_events.append(("battle_mail", mid, {"x": ex, "y": ey, "type": mtype}))
                elif mtype == 4:
                    pass
                if mtype == 4:
                    march_events.append(("resource_mark", mid, {"x": ex, "y": ey, "march_id": 0}))
                elif mtype == 22:
                    march_events.append(("scout_mail", mid, {"x": ex, "y": ey, "kind": mtype}))
                m["state"] = 4
                m["_phase"] = "returning"
                m["endtime"] = now + int(m.get("_travel") or 5)
                march_events.append(("update", mid, dict(m)))
            elif state == 4 and int(m.get("endtime") or 0) <= now:
                if st.data.get("natural_start") and m.get("_natural_troops"):
                    back = _return_march_troops(st, m)
                    if back:
                        march_events.append(("soldiers_back", mid, back))
                marches.pop(mid, None)
                march_events.append(("del", mid, dict(m)))
        # respawn monsters whose death animation finished
        rs = w.get("monster_respawns") or []
        if rs:
            left = []
            for r in rs:
                if int(r.get("at") or 0) <= now:
                    march_events.append(("monster_anim", 0, {"x": r["x"], "y": r["y"], "win": False, "ts": 0}))
                else:
                    left.append(r)
            w["monster_respawns"] = left
        # Sunfire Castle: when the 5h fight timer expires, the alliance holding
        # the castle becomes the winner (protected term 4, 7 days president).
        cw = st.data.get("capital_war") or {}
        if int(cw.get("state", -1)) == 3 and 0 < int(cw.get("endtime") or 0) <= now:
            war_end = _finalize_capital_war(st, now)
            march_events.append(("capital_end", 0, war_end))
            cw = st.data.get("capital_war") or {}
        if int(cw.get("state", -1)) == 3 and not cw.get("hold_without_retake"):
            occ = live_state.capital_occupant(st.data)
            elapsed = now - int(cw.get("occupied_at") or now)
            if (int(occ.get("aid") or 0) == live_state.MOCK_AID
                    and elapsed >= CAPITAL_COUNTERATTACK_DELAY):
                retake = _enemy_retake_capital(st, now)
                march_events.append(("capital_enemy_retake", 0, retake))
        if due_queues or due_barracks or march_events or econ_gains:
            st.save()
    for upd in daily_updates:
        try:
            _push(srv, conn, "notify_update_dailyquest", {"quest": upd})
        except Exception:  # noqa: BLE001
            pass
    for upd in spar_lab_updates:
        try:
            _push(srv, conn, "notify_spar_laboratory_quest_update", upd)
        except Exception:  # noqa: BLE001
            pass
    for upd in fcweek_updates:
        try:
            _push(srv, conn, "notify_update_firecrystal_quest", {"quest": upd})
        except Exception:  # noqa: BLE001
            pass
    if econ_gains:
        try:
            _push(srv, conn, "notify_resource_update", {
                "type": "add", "data": [{"id": rid, "count": g} for rid, g in econ_gains.items()]})
        except Exception:  # noqa: BLE001
            pass
    for qid in due_queues:
        pushes = _finish_building_queue(srv, conn, qid, now)
        _do_pushes(srv, conn, pushes)
    for bid in due_barracks:
        pushes = _finish_barrack_training(srv, conn, bid, now)
        _do_pushes(srv, conn, pushes)
    try:
        import research as _research
        _research.ensure(st.data)
        if st.data["research"].get("researching"):
            for name, data in _research.tick(srv, conn, now):
                _push(srv, conn, name, data)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[research] tick failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
    for kind, mid, payload in march_events:
        if kind == "update":
            _push_march_update(srv, conn, payload)
        elif kind == "del":
            _push_march_del(srv, conn, int(payload.get("id") or mid),
                            int(payload.get("type") or 0))
        elif kind == "resource":
            _push(srv, conn, "notify_resource_update",
                  {"type": "add", "data": payload})
        elif kind == "soldiers_back":
            _push(srv, conn, "notify_soldier_update",
                  {"type": "add", "data": [{"id": int(x["id"]), "count": int(x["count"])}
                                           for x in (payload or [])]})
        elif kind == "wounded":
            _push(srv, conn, "notify_hospital_wound_soldiers",
                  {"wound_soldiers": list(payload or [])})
        elif kind == "monster_anim":
            obj = _find_world_obj(srv, payload["x"], payload["y"], 3)
            if obj and isinstance(obj.get("map_monster"), dict):
                mm = obj["map_monster"]
                change = {"point": obj["point"], "type": 3, "id": int(obj.get("id") or 0),
                          "map_monster": {"id": mm.get("id"), "atk_point": mm.get("atk_point") or {"x": payload["x"], "y": payload["y"]},
                                          "win": bool(payload.get("win")), "time": int(payload.get("ts") or 0)}}
                _push(srv, conn, "notify_world_mapobj_update", {
                    "point": obj["point"], "change": change, "kid": live_state.WORLD_KID,
                    "type": 3, "lod": 0})
        elif kind == "tower_capture":
            obj = _find_world_obj(srv, payload.get("x", 0), payload.get("y", 0), 24)
            if obj:
                _push(srv, conn, "notify_world_mapobj_update", {
                    "point": obj["point"], "change": obj, "kid": live_state.WORLD_KID,
                    "type": 24, "lod": 0})
        elif kind == "resource_mark":
            obj = _find_world_obj(srv, payload["x"], payload["y"], 2)
            if obj and isinstance(obj.get("map_resource"), dict):
                mr = obj["map_resource"]
                change = {"point": obj["point"], "type": 2, "id": int(obj.get("id") or 0),
                          "map_resource": {"id": mr.get("id"), "uid": int(mr.get("uid") or 0), "aid": int(mr.get("aid") or 0),
                                           "march_id": int(payload.get("march_id") or 0), "kid": live_state.WORLD_KID}}
                _push(srv, conn, "notify_world_mapobj_update", {
                    "point": obj["point"], "change": change, "kid": live_state.WORLD_KID,
                    "type": 2, "lod": 0})
        elif kind == "battle_mail_city":
            _push(srv, conn, "notify_new_mail_syn",
                  {"mail_cover_info": payload.get("cover") or {}})
            try:
                import features_gameplay as _fg
                _push(srv, conn, "notify_mail_type_info_syn",
                      {"infolist": _fg.mail_type_infos(st.data)})
            except Exception:  # noqa: BLE001
                pass
        elif kind == "battle_mail":
            import features as _feat
            mid_mail = _feat.add_mail(srv, title="Savaş Raporu",
                                      content="Hedef X:%d Y:%d saldırıldı. Sonuç: Zafer!" % (payload["x"], payload["y"]),
                                      rewards=[{"id": 101, "count": 5}])
            mtail = srv.state.data["mail"]["mails"][-1]
            _push(srv, conn, "notify_new_mail_syn", {"mail_cover_info": _feat._mail_cover(mtail)})
            try:
                import features_gameplay as _fg
                _push(srv, conn, "notify_mail_type_info_syn", {"infolist": _fg.mail_type_infos(st.data)})
            except Exception:  # noqa: BLE001
                pass
        elif kind == "scout_mail":
            import features as _feat
            scout_cover = None
            try:
                import world_cities as _wc
                sout = _wc.build_scout_mail(srv, st, payload)
                scout_cover = (sout or {}).get("cover")
            except Exception as _e:  # noqa: BLE001
                try:
                    srv.log("[world_cities] scout mail failed: %r" % (_e,))
                except Exception:
                    pass
                scout_cover = None
            if not scout_cover:
                _feat.add_mail(srv, title="Gözetleme Raporu",
                               content="X:%d Y:%d bölgesi gözetlendi. Detaylar ektedir." % (payload["x"], payload["y"]),
                               rewards=[])
                mtail = srv.state.data["mail"]["mails"][-1]
                scout_cover = _feat._mail_cover(mtail)
            _push(srv, conn, "notify_new_mail_syn", {"mail_cover_info": scout_cover})
            try:
                import features_gameplay as _fg
                _push(srv, conn, "notify_mail_type_info_syn", {"infolist": _fg.mail_type_infos(st.data)})
            except Exception:  # noqa: BLE001
                pass
        elif kind == "feast_pushes":
            for _pn, _pd in payload or []:
                _push(srv, conn, _pn, _pd)
        elif kind == "capital_capture":
            # Occupied by our alliance during the fight: war continues (state 3)
            # with our banner on the castle; timer keeps running.
            end = int(payload.get("endtime") or now)
            _push(srv, conn, "notify_capital_war_update_state", {
                "state": 3, "endtime": end, "show_state": 3, "show_endtime": end,
                "is_first": False, "is_occupy": True, "group": 1,
            })
            _push(srv, conn, "notify_capital_war_watch_info",
                  _capital_war_watch_info(st, now))
            _push(srv, conn, "notify_world_mapobj_update", {
                "point": {"x": CAPITAL_POINT[0], "y": CAPITAL_POINT[1]},
                "change": _capital_war_obj(st, now), "kid": live_state.WORLD_KID,
                "type": 20, "lod": 0,
            })
        elif kind == "capital_enemy_retake":
            end = int(payload.get("endtime") or now)
            _push(srv, conn, "notify_capital_war_update_state", {
                "state": 3, "endtime": end, "show_state": 3, "show_endtime": end,
                "is_first": False, "is_occupy": True, "group": 1,
            })
            _push(srv, conn, "notify_capital_war_watch_info",
                  _capital_war_watch_info(st, now))
            _push(srv, conn, "notify_world_mapobj_update", {
                "point": {"x": CAPITAL_POINT[0], "y": CAPITAL_POINT[1]},
                "change": _capital_war_obj(st, now), "kid": live_state.WORLD_KID,
                "type": 20, "lod": 0,
            })
        elif kind == "capital_end":
            end = int(payload.get("endtime") or now)
            winner = payload.get("winner") or _capital_war_winner_info(st)
            _push(srv, conn, "notify_capital_war_update_state", {
                "state": 4, "endtime": end, "show_state": 4, "show_endtime": end,
                "is_first": False, "is_occupy": True, "group": 1,
                "winner_alliance": winner,
            })
            if payload.get("ours"):
                _push(srv, conn, "notify_capital_war_win", {
                    "elect_endtime": end,
                    "president": int(payload.get("president") or MOCK_UID),
                    "is_cross_mode": False, "vassal_kid": 0,
                })
                _push(srv, conn, "notify_player_appoint_office", {
                    "office": 1, "appoint_time": int(now),
                    "appointer_office": 0, "appointer_uid": MOCK_UID,
                })
                _push(srv, conn, "notify_capital_war_president_data", {
                    "president_data": live_state.capital_president_data(st.data, now),
                    "is_full": True,
                })
            _push(srv, conn, "notify_capital_war_watch_info",
                  _capital_war_watch_info(st, now))
            _push(srv, conn, "notify_world_mapobj_update", {
                "point": {"x": CAPITAL_POINT[0], "y": CAPITAL_POINT[1]},
                "change": _capital_war_obj(st, now), "kid": live_state.WORLD_KID,
                "type": 20, "lod": 0,
            })
