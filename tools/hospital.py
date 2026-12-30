"""Hospital (Infirmary): wounded soldiers, treatment queue, diamonds speedup, cancel, dismiss.

Config: tools/hospital_vip_config.json (tools/gen_hospital_vip_config.py)
  * 36 soldier configs: treatment_time (s/soldier), cost_mh (resources/soldier)
  * capacity = systemconfig.hospital.basic_wounded_soldier_limit (1000; buffs ignored)
  * heal time = sum(treatment_time*count) (min 1s); cost = sum(cost_mh*count)
  * immediate = time diamonds (ceil(tt*time_convert_price=0.2222...)) + diamonds for
    missing resources (ceil(sum(missing*resource_convert_price)*0.0005)); owned
    resource portion is consumed
  * speed_up diamond cost = ceil(remaining_seconds * time_convert_price); item
    speedups have no extracted duration mapping -> rejected (3503)
  * cancel refunds full resources and returns wounded soldiers
  * tick completes due queue and pushes notify_hospital_heal_finish; login
    ensure_state completes offline-due queue before init pushes.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
# CityDefine/EntityConfigBuildID: hospital building 331 (build_levels.json:
# lv1 pre [301, 10], cost {103: 80}, time 2s).  Natural accounts cannot use the
# Hospital until the building exists; legacy fixtures keep the old behaviour.
HOSPITAL_BUILDING_BID = 331


def natural_unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return True
    b = (data.get("buildings") or {}).get(str(HOSPITAL_BUILDING_BID)) or {}
    return int(b.get("lv") or 0) >= 1


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "hospital_vip_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))["hospital"]
        except Exception as e:  # noqa: BLE001
            print("[hospital] config load failed: %r" % (e,), flush=True)
            _CFG = {"soldiers": {}, "system": {}, "resource_ids": []}
    return _CFG


def _now() -> int:
    return int(time.time())


def _soldier_cfg(sid: int) -> dict | None:
    return (config().get("soldiers") or {}).get(str(int(sid)))


def _soldiers(st) -> dict:
    s = st.data.setdefault("soldiers", {})
    if not isinstance(s.get("wounded"), dict):
        s["wounded"] = {}
    if not isinstance(s.get("idle"), dict):
        s["idle"] = {}
    if not isinstance(s.get("heal"), dict):
        s["heal"] = None
    return s


def _pairs_payload(d: dict) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in sorted(d.items(), key=lambda kv: int(kv[0]))
            if int(v) > 0]


def _pairs_changed(d: dict) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in sorted(d.items(), key=lambda kv: int(kv[0]))]


def _heal_payload(heal) -> dict:
    if not isinstance(heal, dict) or not heal.get("pairs"):
        return {}
    sol = {int(k): int(v) for k, v in (heal.get("pairs") or [])}
    return {"soldiers": _pairs_payload(sol), "finish_ts": int(heal.get("finish_ts") or 0),
            "total_time": int(heal.get("total_time") or 0)}


def push_payload(data: dict) -> dict:
    s = data.get("soldiers") or {}
    wounded = s.get("wounded") or {}
    return {"heal_data": _heal_payload(s.get("heal")),
            "wound_soldiers": _pairs_payload(wounded)}


def _req_pairs(v) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, dict):
                kk = int(x.get("k", x.get("id", k)) or 0)
                vv = int(x.get("v", x.get("count", 0)) or 0)
            else:
                kk, vv = int(k), int(x or 0)
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict):
                kk = int(x.get("k", x.get("id", 0)) or 0)
                vv = int(x.get("v", x.get("count", 0)) or 0)
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                kk, vv = int(x[0]), int(x[1])
            else:
                continue
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    agg: dict[int, int] = {}
    order: list[int] = []
    for k, v in out:
        if k not in agg:
            order.append(k)
            agg[k] = 0
        agg[k] += v
    return [(k, agg[k]) for k in order]


def _add_idle(soldiers: dict, sid: int, cnt: int) -> None:
    idle = soldiers.setdefault("idle", {})
    idle[str(sid)] = int(idle.get(str(sid), 0) or 0) + int(cnt)


def _complete_locked(st, soldiers: dict) -> list[tuple[int, int]]:
    heal = soldiers.get("heal")
    if not isinstance(heal, dict) or not heal.get("pairs"):
        soldiers["heal"] = None
        return []
    pairs = [(int(k), int(v)) for k, v in heal.get("pairs") or []]
    for sid, cnt in pairs:
        _add_idle(soldiers, sid, cnt)
    soldiers["heal"] = None
    if pairs:
        try:
            import daily as _daily
            _daily.add_progress(st, "heal_soldiers", sum(int(c) for _, c in pairs), _now())
        except Exception:  # noqa: BLE001
            pass
    return pairs


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        s = _soldiers(st)
        heal = s.get("heal")
        if isinstance(heal, dict) and heal.get("pairs") and int(heal.get("finish_ts") or 0) <= now:
            before = dict(heal)
            pairs = _complete_locked(st, s)
            st.save()
            st.audit("hospital_heal_finish", category="hospital",
                     before={"finish_ts": before.get("finish_ts")},
                     after={"healed": [{"k": k, "v": v} for k, v in pairs]},
                     detail={"offline": True, "total_time": before.get("total_time")})
            changed = True
    return changed


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    done = None
    with st.lock:
        s = _soldiers(st)
        heal = s.get("heal")
        if isinstance(heal, dict) and heal.get("pairs") and int(heal.get("finish_ts") or 0) <= now:
            before = dict(heal)
            done = _complete_locked(st, s)
            st.save()
            st.audit("hospital_heal_finish", category="hospital",
                     before={"finish_ts": before.get("finish_ts")},
                     after={"healed": [{"k": k, "v": v} for k, v in done]},
                     detail={"offline": False, "total_time": before.get("total_time")})
    if done:
        try:
            push(srv, conn, "notify_hospital_heal_finish", {"soldiers": [{"k": k, "v": v} for k, v in done]})
            push(srv, conn, "notify_soldier_update",
                 {"type": "add", "data": [{"id": k, "count": v} for k, v in done]})
        except Exception:  # noqa: BLE001
            pass
        return True
    return False


def heal_soldiers(st, soldiers_sel, immediate: bool = False, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    sel = _req_pairs(soldiers_sel)
    sysc = config().get("system") or {}
    with st.lock:
        s = _soldiers(st)
        if isinstance(s.get("heal"), dict) and s["heal"].get("pairs"):
            return {"code": 3503, "reason": "already_healing"}
        if not sel:
            return {"code": 3503, "reason": "empty_selection"}
        wounded = s.setdefault("wounded", {})
        for sid, cnt in sel:
            if not _soldier_cfg(sid):
                return {"code": 3503, "reason": "unknown_soldier", "sid": sid}
            if int(wounded.get(str(sid), 0) or 0) < cnt:
                return {"code": 3503, "reason": "not_enough_wounded", "sid": sid,
                        "need": cnt, "have": int(wounded.get(str(sid), 0) or 0)}
        total_cnt = sum(c for _, c in sel)
        total_time = max(1, int(math.floor(sum(_soldier_cfg(sid)["treatment_time"] * cnt for sid, cnt in sel))))
        try:
            import alliance_science
            total_time = alliance_science.apply_speed(st.data, "soldier_cure_speed_increase", total_time)
        except Exception:  # noqa: BLE001
            pass
        sup_buff = {"active": False, "level": 0, "healing_speed_bp": 0,
                    "healing_cost_reduction_bp": 0}
        try:
            import supremacy as _supremacy
            sup_buff = _supremacy.hospital_healing_bonus(st, now)
        except Exception:  # noqa: BLE001
            pass
        if sup_buff.get("active") and int(sup_buff.get("healing_speed_bp") or 0) > 0:
            # Supremacy Champions' Eve alliance healing speed buff (+bp)
            total_time = max(1, int(math.floor(
                total_time * 10000.0 / (10000.0 + int(sup_buff["healing_speed_bp"])))))
        costs: dict[int, int] = {}
        for sid, cnt in sel:
            for rid, per in _soldier_cfg(sid)["cost_mh"]:
                costs[int(rid)] = costs.get(int(rid), 0) + int(per) * cnt
        if sup_buff.get("active") and int(sup_buff.get("healing_cost_reduction_bp") or 0) > 0:
            # Supremacy Champions' Eve healing cost reduction (-bp, rounded up)
            cb = int(sup_buff["healing_cost_reduction_bp"])
            costs = {rid: max(0, int(math.ceil(v * (10000 - cb) / 10000.0)))
                     for rid, v in costs.items()}
        before = {"wounded": {str(k): int(v) for k, v in wounded.items()}}
        spent_res = []
        healed = [(sid, cnt) for sid, cnt in sel]
        if immediate:
            tprice = float(sysc.get("time_convert_price") or 0.2222222222222222)
            rfactor = float(sysc.get("resource_convert_factor") or 0.0005)
            conv = sysc.get("resource_convert_price") or {}
            time_gems = int(math.ceil(total_time * tprice))
            missing_val = 0.0
            own_use: dict[int, int] = {}
            for rid, need in costs.items():
                have = st.res(rid)
                use = min(have, need)
                own_use[rid] = use
                miss = need - use
                if miss > 0:
                    missing_val += miss * float(conv.get(str(rid), 0) or 0)
            miss_gems = int(math.ceil(missing_val * rfactor)) if missing_val > 0 else 0
            total_gems = time_gems + miss_gems
            if st.res(101) < total_gems:
                return {"code": 51, "reason": "not_enough_diamonds", "need": total_gems, "have": st.res(101)}
            for rid, use in own_use.items():
                if use > 0:
                    st.spend(rid, use)
                    st.note_resource_reason(rid, "hospital_heal_immediate")
                    spent_res.append({"id": rid, "count": use})
            if total_gems > 0:
                st.spend(101, total_gems)
                st.note_resource_reason(101, "hospital_heal_immediate")
                spent_res.append({"id": 101, "count": total_gems})
            for sid, cnt in sel:
                left = int(wounded.get(str(sid), 0) or 0) - cnt
                if left > 0:
                    wounded[str(sid)] = left
                else:
                    wounded.pop(str(sid), None)
                _add_idle(s, sid, cnt)
            st.save()
            st.audit("hospital_heal_immediate", category="hospital",
                     before=before, after={"healed": [{"k": k, "v": v} for k, v in healed],
                                           "wounded": {str(k): int(v) for k, v in wounded.items()}},
                     detail={"total_time": total_time, "time_gems": time_gems,
                             "missing_res_gems": miss_gems, "total_gems": total_gems,
                             "resource_costs": [{"id": k, "count": v} for k, v in costs.items()],
                             "spent_res": spent_res,
                             "supremacy_buff": sup_buff if sup_buff.get("active") else None})
            changed_w = {str(sid): int(wounded.get(str(sid), 0) or 0) for sid, _ in sel}
            return {"code": 0, "immediate": True, "heal_data": {},
                    "wound_soldiers": _pairs_changed(changed_w),
                    "healed": [{"k": k, "v": v} for k, v in healed],
                    "spent_res": spent_res, "total_gems": total_gems, "total_time": total_time}
        # normal treatment: resources must be owned
        for rid, need in costs.items():
            if st.res(rid) < need:
                return {"code": 51, "reason": "not_enough_resource", "rid": rid,
                        "need": need, "have": st.res(rid)}
        for rid, need in costs.items():
            st.spend(rid, need)
            st.note_resource_reason(rid, "hospital_heal")
            spent_res.append({"id": rid, "count": need})
        for sid, cnt in sel:
            left = int(wounded.get(str(sid), 0) or 0) - cnt
            if left > 0:
                wounded[str(sid)] = left
            else:
                wounded.pop(str(sid), None)
        heal = {"pairs": [[sid, cnt] for sid, cnt in sel],
                "finish_ts": now + total_time, "total_time": total_time,
                "cost": [[rid, need] for rid, need in costs.items()],
                "start_ts": now}
        s["heal"] = heal
        st.save()
        st.audit("hospital_heal_start", category="hospital", before=before,
                 after={"heal": _heal_payload(heal),
                        "wounded": {str(k): int(v) for k, v in wounded.items()}},
                 detail={"resource_costs": [{"id": k, "count": v} for k, v in costs.items()],
                         "spent_res": spent_res,
                         "supremacy_buff": sup_buff if sup_buff.get("active") else None})
        changed_w = {str(sid): int(wounded.get(str(sid), 0) or 0) for sid, _ in sel}
        return {"code": 0, "immediate": False, "heal_data": _heal_payload(heal),
                "wound_soldiers": _pairs_changed(changed_w), "spent_res": spent_res,
                "total_time": total_time, "finish_ts": now + total_time,
                "supremacy_buff": sup_buff if sup_buff.get("active") else None}


def speed_up(st, use_diamond: bool, items=None, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    sysc = config().get("system") or {}
    with st.lock:
        s = _soldiers(st)
        heal = s.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return {"code": 3503, "reason": "no_active_heal"}
        remaining = max(0, int(heal.get("finish_ts") or 0) - now)
        if remaining <= 0:
            pairs = _complete_locked(st, s)
            st.save()
            return {"code": 0, "give_change": [], "completed": [{"k": k, "v": v} for k, v in pairs],
                    "spent_res": [], "already_done": True}
        if not use_diamond:
            if items:
                return {"code": 3503, "reason": "item_speedup_unmapped"}
            return {"code": 3503, "reason": "no_payment"}
        tprice = float(sysc.get("time_convert_price") or 0.2222222222222222)
        cost = int(math.ceil(remaining * tprice))
        if st.res(101) < cost:
            return {"code": 51, "reason": "not_enough_diamonds", "need": cost, "have": st.res(101)}
        before = {"remaining": remaining, "finish_ts": int(heal.get("finish_ts") or 0)}
        st.spend(101, cost)
        st.note_resource_reason(101, "hospital_speed_up")
        pairs = _complete_locked(st, s)
        st.save()
        st.audit("hospital_speed_up", category="hospital", before=before,
                 after={"healed": [{"k": k, "v": v} for k, v in pairs]},
                 detail={"cost_diamonds": cost, "remaining": remaining})
        return {"code": 0, "give_change": [], "completed": [{"k": k, "v": v} for k, v in pairs],
                "spent_res": [{"id": 101, "count": cost}], "cost_diamonds": cost}


def cancel_heal(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        s = _soldiers(st)
        heal = s.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return {"code": 3503, "reason": "no_active_heal"}
        before = {"heal": _heal_payload(heal)}
        refund = []
        for rid, cnt in heal.get("cost") or []:
            st.add_res(int(rid), int(cnt))
            st.note_resource_reason(int(rid), "hospital_cancel_refund")
            refund.append({"id": int(rid), "count": int(cnt)})
        wounded = s.setdefault("wounded", {})
        changed = {}
        for sid, cnt in heal.get("pairs") or []:
            sid, cnt = int(sid), int(cnt)
            wounded[str(sid)] = int(wounded.get(str(sid), 0) or 0) + cnt
            changed[str(sid)] = wounded[str(sid)]
        s["heal"] = None
        st.save()
        st.audit("hospital_heal_cancel", category="hospital", before=before,
                 after={"refund": refund, "wounded": {str(k): int(v) for k, v in wounded.items()}},
                 detail={"refund": refund})
        return {"code": 0, "items": refund, "wound_soldiers": _pairs_payload(changed),
                "res_add": refund, "changed": changed}


def dismiss_wounded(st, sid: int, count: int) -> dict:
    sid, count = int(sid or 0), int(count or 0)
    with st.lock:
        s = _soldiers(st)
        wounded = s.setdefault("wounded", {})
        have = int(wounded.get(str(sid), 0) or 0)
        if sid <= 0 or not _soldier_cfg(sid) or count <= 0 or have < count:
            return {"code": 3503, "reason": "invalid_dismiss", "have": have}
        left = have - count
        if left > 0:
            wounded[str(sid)] = left
        else:
            wounded.pop(str(sid), None)
        st.save()
        st.audit("hospital_wound_dismiss", category="hospital",
                 before={"sid": sid, "count": have}, after={"sid": sid, "count": left},
                 detail={"dismissed": count})
        return {"code": 0, "wound_soldiers": _pairs_changed({str(sid): left}), "left": left}


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _push_res(srv, conn, typ, items):
    if items:
        push(srv, conn, "notify_resource_update", {"type": typ, "data": items})


@features.handler("req_hospital_heal_soldier")
def h_heal(srv, conn, req):
    req = req or {}
    res = heal_soldiers(srv.state, req.get("soldiers"), bool(req.get("immediate")))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_res(srv, conn, "del", res.get("spent_res"))
    if res.get("immediate"):
        push(srv, conn, "notify_soldier_update", {"type": "add", "data": [
            {"id": int(x["k"]), "count": int(x["v"])} for x in res.get("healed") or []]})
    return ok(heal_data=res.get("heal_data") or {}, wound_soldiers=res.get("wound_soldiers") or [])


@features.handler("req_hospital_speed_up")
def h_speed_up(srv, conn, req):
    req = req or {}
    res = speed_up(srv.state, bool(req.get("use_diamond")), req.get("items"))
    if res["code"] != 0:
        return ok(code=res["code"], give_change=[])
    _push_res(srv, conn, "del", res.get("spent_res"))
    done = res.get("completed") or []
    if done:
        push(srv, conn, "notify_hospital_heal_finish", {"soldiers": done})
        push(srv, conn, "notify_soldier_update", {"type": "add", "data": [
            {"id": int(x["k"]), "count": int(x["v"])} for x in done]})
    return ok(give_change=[])


@features.handler("req_hospital_cancel_heal")
def h_cancel(srv, conn, req):
    res = cancel_heal(srv.state)
    if res["code"] != 0:
        return ok(code=res["code"], items=[], wound_soldiers=[])
    _push_res(srv, conn, "add", res.get("res_add"))
    if res.get("wound_soldiers"):
        push(srv, conn, "notify_hospital_wound_soldiers", {"wound_soldiers": res["wound_soldiers"]})
    return ok(items=res.get("items") or [], wound_soldiers=res.get("wound_soldiers") or [])


@features.handler("req_hospital_wound_dismiss")
def h_dismiss(srv, conn, req):
    req = req or {}
    res = dismiss_wounded(srv.state, int(req.get("id") or 0), int(req.get("count") or 0))
    if res["code"] != 0:
        return ok(code=res["code"], wound_soldiers=[])
    if res.get("wound_soldiers"):
        push(srv, conn, "notify_hospital_wound_soldiers", {"wound_soldiers": res["wound_soldiers"]})
    return ok(wound_soldiers=res.get("wound_soldiers") or [])
