"""Hero gear strengthening with real XP tables from the client config.

Config: tools/hero_gear_config.json (client hero_equipment_strength 201 levels:
need_exp per strength level; hero_equipment_config 60 gear ids: limit strength
level and material XP `strentth_exp`).

Protocol:
  notify_equipment_info {equip_detail:*equip_detail_info(uid), equip_common:*equip_common()}
  notify_equipment_update {equip_common, equip_detail_change:*equip_detail_change()}
  req_strengthen_equipment {uid, cost_item:{item, equip_common, uid_equip}}

Rules implemented:
  * `uid_equip`: other owned gear uids are consumed, each grants its
    equipment[eid].material_exp XP
  * `equip_common`: consumes from equipment.common_gear inventory (same XP rule)
  * `item`: backpack XP items cannot be priced (numeric Enhancement XP item
    ids are not mapped in the client data we extracted) -> rejected with code
    51, no fake progress
  * XP fills strength levels using levels[lv].need_exp; level capped by the
    gear's limit_strength_level; leftover XP stays in `exp`.
"""
from __future__ import annotations

import json
from pathlib import Path

import features
from features import ok, push

_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "hero_gear_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[hero-gear] config load failed: %r" % (e,), flush=True)
            _CFG = {"levels": {}, "equipment": {}}
    return _CFG


def _gear_map(st) -> dict:
    return st.data.setdefault("equipment", {}).setdefault("hero_gear", {})


def detail(g: dict) -> dict:
    return {
        "uid": int(g.get("uid") or 0), "eid": int(g.get("eid") or 0),
        "slv": int(g.get("slv") or 0), "exp": int(g.get("exp") or 0),
        "rlv": int(g.get("rlv") or 0), "sid": int(g.get("sid") or 0),
        "hid": int(g.get("hid") or 0), "chg": bool(g.get("chg") or False),
        "slv_ts": int(g.get("slv_ts") or 0), "rlv_ts": int(g.get("rlv_ts") or 0),
        "rstage": int(g.get("rstage") or 0),
    }


def equipment_info_push(data: dict) -> dict:
    gear = (data.get("equipment") or {}).get("hero_gear") or {}
    common = (data.get("equipment") or {}).get("common_gear") or {}
    return {
        "equip_detail": [detail(g) for g in gear.values() if isinstance(g, dict)],
        "equip_common": [{"eid": int(k), "count": int(v)} for k, v in common.items() if int(v or 0) > 0],
    }


def _need(lv: int) -> int:
    return int(((config().get("levels") or {}).get(str(int(lv))) or {}).get("need_exp") or 0)


def strengthen(st, uid: int, cost_item: dict | None) -> dict:
    cfg = config()
    with st.lock:
        gear = _gear_map(st)
        g = gear.get(str(int(uid)))
        if not isinstance(g, dict):
            return {"code": 3503, "reason": "gear_not_found"}
        ecfg = (cfg.get("equipment") or {}).get(str(g.get("eid")))
        if not ecfg:
            return {"code": 3503, "reason": "equipment_config_missing"}
        limit = int(ecfg.get("limit") or 0)
        cur = int(g.get("slv") or 0)
        exp = int(g.get("exp") or 0)
        if limit and cur >= limit:
            return {"code": 3503, "reason": "max_strength", "slv": cur}
        ci = cost_item or {}
        items = ci.get("item") or []
        if isinstance(items, dict):
            items = list(items.values())
        sitems = cfg.get("strength_items") or {}
        want_items: dict = {}
        for it in items:
            if not isinstance(it, dict):
                continue
            iid = int(it.get("id") or it.get("item") or 0)
            cnt = int(it.get("count") or 0)
            if cnt <= 0:
                continue
            if str(iid) not in sitems:
                return {"code": 51, "reason": "item_xp_unmapped", "item": iid}
            want_items[iid] = want_items.get(iid, 0) + cnt
        uids = ci.get("uid_equip") or []
        if isinstance(uids, dict):
            uids = list(uids.values())
        uids = [int(u) for u in uids if int(u or 0) > 0 and int(u) != int(uid)]
        commons = ci.get("equip_common") or []
        if isinstance(commons, dict):
            raw_common = commons
            commons = []
            for k, c in raw_common.items():
                if isinstance(c, dict):
                    commons.append(c)
                else:
                    commons.append({"eid": int(k), "count": int(c or 0)})
        commons = [(int((c or {}).get("eid") or 0), int((c or {}).get("count") or 0))
                   for c in commons if int((c or {}).get("count") or 0) > 0]
        if not uids and not commons and not want_items:
            return {"code": 51, "reason": "no_material"}
        for iid, cnt in want_items.items():
            if st.item_count(iid) < cnt:
                return {"code": 51, "reason": "item_missing", "item": iid,
                        "need": cnt, "have": st.item_count(iid)}
        for u in uids:
            if not isinstance(gear.get(str(u)), dict):
                return {"code": 51, "reason": "material_uid_missing", "uid": u}
        common_store = st.data.setdefault("equipment", {}).setdefault("common_gear", {})
        for eid, cnt in commons:
            if eid <= 0 or int(common_store.get(str(eid), 0) or 0) < cnt:
                return {"code": 51, "reason": "common_gear_missing", "eid": eid}
        total_xp = 0
        cost_uids = []
        for u in uids:
            og = gear.pop(str(u))
            mcfg = (cfg.get("equipment") or {}).get(str(og.get("eid"))) or {}
            total_xp += int(mcfg.get("material_exp") or 0)
            cost_uids.append(u)
        for eid, cnt in commons:
            left = int(common_store.get(str(eid), 0) or 0) - cnt
            if left > 0:
                common_store[str(eid)] = left
            else:
                common_store.pop(str(eid), None)
            mcfg = (cfg.get("equipment") or {}).get(str(eid)) or {}
            total_xp += int(mcfg.get("material_exp") or 0) * cnt
        bag_del = []
        for iid, cnt in want_items.items():
            st.add_item(iid, -cnt)
            total_xp += int(sitems[str(iid)]) * cnt
            bag_del.append({"id": int(iid), "count": int(cnt)})
        if total_xp <= 0:
            return {"code": 51, "reason": "no_xp"}
        before = {"uid": int(uid), "slv": cur, "exp": exp}
        exp += total_xp
        new_lv = cur
        while limit and new_lv < limit:
            n = _need(new_lv + 1)
            if n <= 0 or exp < n:
                break
            exp -= n
            new_lv += 1
        g["slv"] = new_lv
        g["exp"] = exp
        st.save()
        st.audit("hero_gear_strengthen", category="equipment", before=before,
                 after={"uid": int(uid), "slv": new_lv, "exp": exp},
                 detail={"xp_gained": total_xp, "cost_uids": cost_uids,
                         "common": commons, "items": bag_del, "limit": limit})
        return {"code": 0, "uid": int(uid), "slv": new_lv, "exp": exp, "xp_gained": total_xp,
                "limit": limit, "cost_uids": cost_uids, "bag_del": bag_del,
                "commons": commons}


@features.handler("req_strengthen_equipment")
def h_strengthen_equipment(srv, conn, req):
    st = srv.state
    req = req or {}
    uid = int(req.get("uid") or 0)
    res = strengthen(st, uid, req.get("cost_item"))
    if int(res.get("code") or 0) != 0:
        return ok(code=int(res.get("code") or 51))
    changes = []
    g = _gear_map(st).get(str(uid))
    if isinstance(g, dict):
        changes.append({"type": "chg", "equip_detail": [detail(g)]})
    dels = res.get("cost_uids") or []
    if dels:
        changes.append({"type": "del", "equip_detail": [{"uid": int(u)} for u in dels]})
    common_delta = [{"eid": int(eid), "count": -int(cnt)}
                    for eid, cnt in (res.get("commons") or []) if int(cnt) > 0]
    push(srv, conn, "notify_equipment_update",
         {"equip_common": common_delta, "equip_detail_change": changes})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": res["bag_del"]})
    try:
        import daily as _daily
        _daily.add_progress(st, "gear_strengthen", 1, None)
    except Exception:  # noqa: BLE001
        pass
    return ok(code=0)
