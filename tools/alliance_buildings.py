"""Alliance buildings state (req_alliance_building_add/remove/list/list_exist).

Config: tools/alliance_building_config.json (client v1.35.46
alliance_building_conf 27 rows, alliance_building_cost 44 rows,
alliance_building_attribute facility levels).

State (data["alliance"]):
  buildings: [{id, x, y, bid, map_obj, limit_group, hp, max_hp, blv,
               finish_ts, build_seconds, occupy_aid, ts, cost}]
  next_building_id: int

Rules (see config["meta"]["rules"]):
  * flag (map_obj 32, building_id 3): cap = 10 (estimated base) +
    alliance_flag_count_increase science bonus; cost from
    alliance_building_cost limit_group 2 rows for the next flag count
    (counts 1..10 free, 11+ cost alliance resources 501-504).
  * limit_group 1 hall: group cap max(type_quantity)=1; cost row limit_group 1.
  * limit_group 3 towers: group cap 2; cost row limit_group 3.
  * limit_group 4 facilities: per-bid cap type_quantity (3), free.
  * limit_group 6 resource centers: group cap 4, cost row limit_group 6.
  * limit_group 5 (event buildings) are not placeable (5102).
  * max_hp = conf.max_hp * (1 + alliance_building_hp_increase/10000);
    hp    = max_hp * min(100, init_hp) / 100.
  * build seconds = int(5 / alliance_building_build_speed factor) (measured:
    5s base, 4s with the science bonus); is_finish = now >= finish_ts.
  * warehouse_capacity(data) = 500000 * count(map_obj 39) *
    (1 + alliance_warehouse_capacity/10000) (estimated base per center).

Handlers push notify_alliance_building_add / _remove and
notify_alliance_resource_update; login push notify_alliance_building_simple_info
is built by init_push(data).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
import alliance_science
import live_state
from features import ok, push

_CFG = None
E_MAX = 1535          # err_alliance_building_max_count
E_POS = 5101          # err_alliance_building_invalid_pos
E_TYPE = 5102         # err_alliance_building_type_not_match
E_NOT_FINISH = 5105   # err_alliance_building_not_finish
E_NOT_FOUND = 5106    # err_alliance_building_not_create
E_NO_POS = 5112       # err_alliance_building_no_position
E_COST = 51           # not enough alliance resources
BASE_FLAG_CAP = 10
BASE_BUILD_SECONDS = 5
RESOURCE_CENTER_CAPACITY = 500000
COORD_MIN = 1
COORD_MAX = 1023
OWN_CITY = (512, 512)


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "alliance_building_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[alliance_buildings] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _conf() -> dict:
    return config().get("conf") or {}


def _conf_row(bid) -> dict | None:
    r = _conf().get(str(_int(bid)))
    return r if isinstance(r, dict) else None


def _a(data: dict) -> dict:
    a = data.get("alliance")
    if not isinstance(a, dict):
        if data.get("natural_start"):
            # natural-start accounts without an alliance must not get a
            # placeholder alliance dict; operations fail as no-resource/no-op
            return {}
        a = {}
        data["alliance"] = a
    return a


def _bs(a: dict) -> list:
    bs = a.get("buildings")
    if not isinstance(bs, list):
        bs = []
        a["buildings"] = bs
    return bs


# ---------------------------------------------------------------------------
# science bonus helpers
# ---------------------------------------------------------------------------

def flag_cap(data: dict) -> int:
    return BASE_FLAG_CAP + max(0, _int(alliance_science.bonus(data, "alliance_flag_count_increase")))


def build_seconds(data: dict) -> int:
    f = alliance_science.speed_factor(data, "alliance_building_build_speed")
    if f > 1.0:
        return max(1, int(BASE_BUILD_SECONDS / f))
    return BASE_BUILD_SECONDS


def max_hp_for(data: dict, row: dict) -> int:
    b = max(0, _int(alliance_science.bonus(data, "alliance_building_hp_increase")))
    return max(1, int(round(_int(row.get("max_hp")) * (1.0 + b / 10000.0))))


def init_hp_for(data: dict, row: dict, max_hp: int | None = None) -> int:
    mh = _int(max_hp) if max_hp is not None else max_hp_for(data, row)
    pct = _int(row.get("init_hp"))
    if pct <= 0:
        pct = 100
    pct = min(100, pct)
    return max(1, int(round(mh * pct / 100.0)))


def warehouse_capacity(data: dict) -> int:
    a = data.get("alliance") if isinstance(data.get("alliance"), dict) else {}
    centers = sum(1 for b in (a.get("buildings") or []) if isinstance(b, dict) and _int(b.get("map_obj")) == 39)
    b = max(0, _int(alliance_science.bonus(data, "alliance_warehouse_capacity")))
    return int(round(RESOURCE_CENTER_CAPACITY * centers * (1.0 + b / 10000.0)))


# ---------------------------------------------------------------------------
# payloads
# ---------------------------------------------------------------------------

def is_finish(b: dict, now: int) -> bool:
    ft = _int(b.get("finish_ts"))
    return ft <= _int(now)


def _building_payload(b: dict, now: int) -> dict:
    return {
        "id": _int(b.get("id")), "x": _int(b.get("x")), "y": _int(b.get("y")),
        "bid": _int(b.get("bid")), "hp": _int(b.get("hp")),
        "blv": _int(b.get("blv"), 1), "is_finish": bool(is_finish(b, now)),
        "is_active": True, "occupy_aid": 0, "is_join": False,
    }


def _simple_payload(b: dict) -> dict:
    out = {"id": _int(b.get("id")), "x": _int(b.get("x")), "y": _int(b.get("y")),
           "bid": _int(b.get("bid")), "blv": _int(b.get("blv"), 1)}
    if _int(b.get("map_obj")) == 39:
        out["resource_info"] = {"end_time": 0}
    return out


def flag_count(a: dict) -> int:
    return sum(1 for b in (a.get("buildings") or []) if isinstance(b, dict) and _int(b.get("map_obj")) == 32)


def init_push(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    a = data.get("alliance") if isinstance(data.get("alliance"), dict) else {}
    bs = [b for b in (a.get("buildings") or []) if isinstance(b, dict)]
    return {"building_list": [_simple_payload(b) for b in bs],
            "redtip": 0, "flag_num": flag_count(a)}


def _resource_push(a: dict) -> tuple[str, dict]:
    return ("notify_alliance_resource_update", {
        "resource": live_state.alliance_resource_items(a),
        "resource_produce": [], "resource_exchange": {},
    })


# ---------------------------------------------------------------------------
# costs / caps
# ---------------------------------------------------------------------------

def _cost_for(limit_group: int, count: int) -> list[list[int]]:
    rows = [r for r in (config().get("costs") or []) if _int(r.get("limit_group")) == _int(limit_group)]
    for r in rows:
        if _int(r.get("count_min")) <= _int(count) <= _int(r.get("count_max")):
            return [[_int(a), _int(b)] for a, b in (r.get("cost") or [])]
    # fallback: last row with count_min <= count (e.g. limit_group 6 counts 2..4)
    cands = [r for r in rows if _int(r.get("count_min")) <= _int(count)]
    if cands:
        r = max(cands, key=lambda x: _int(x.get("count_min")))
        return [[_int(a), _int(b)] for a, b in (r.get("cost") or [])]
    return []


def _group_rows(limit_group: int) -> list[dict]:
    return [r for r in _conf().values() if _int(r.get("limit_group")) == _int(limit_group)]


def _placeable(row: dict) -> bool:
    if _int(row.get("limit_group")) == 5:
        return False
    if _int(row.get("map_obj")) == 32:
        return True
    return _int(row.get("type_quantity")) > 0


def _cap_info(data: dict, a: dict, row: dict) -> tuple[int, int]:
    """Return (current_count, cap) for adding this building row."""
    bs = [b for b in (a.get("buildings") or []) if isinstance(b, dict)]
    if _int(row.get("map_obj")) == 32:
        return flag_count(a), flag_cap(data)
    lg = _int(row.get("limit_group"))
    if lg == 5:  # event venue buildings: precheck in thanksgiving_feast
        return 0, 1
    if lg == 4:  # facilities: per-bid cap = type_quantity
        cur = sum(1 for b in bs if _int(b.get("bid")) == _int(row.get("building_id")))
        return cur, _int(row.get("type_quantity"))
    cur = sum(1 for b in bs if _int(b.get("limit_group")) == lg)
    caps = [_int(r.get("type_quantity")) for r in _group_rows(lg) if _int(r.get("type_quantity")) > 0]
    return cur, (max(caps) if caps else 0)


# ---------------------------------------------------------------------------
# operations
# ---------------------------------------------------------------------------

def add_building(st, bid, x, y, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    bid, x, y = _int(bid), _int(x), _int(y)
    row = _conf_row(bid)
    if not row:
        return {"code": E_TYPE, "reason": "type_not_match", "pushes": []}
    is_event = _int(row.get("limit_group")) == 5
    if is_event:
        if _int(row.get("map_obj")) not in (42, 43, 44):
            return {"code": E_TYPE, "reason": "type_not_match", "pushes": []}
    elif not _placeable(row):
        return {"code": E_TYPE, "reason": "type_not_match", "pushes": []}
    if x < COORD_MIN or x > COORD_MAX or y < COORD_MIN or y > COORD_MAX:
        return {"code": E_POS, "reason": "invalid_pos", "pushes": []}
    if (x, y) == OWN_CITY:
        return {"code": E_POS, "reason": "own_city", "pushes": []}
    with st.lock:
        data = st.data
        a = _a(data)
        bs = _bs(a)
        tf_pushes = []
        if is_event and not data.get("natural_start"):
            return {"code": E_TYPE, "reason": "type_not_match", "pushes": []}
        if is_event:
            import thanksgiving_feast as _tf
            why = _tf.building_precheck(st, row, now)
            if why is not None:
                return {"code": _int(why.get("code"), E_TYPE),
                        "reason": why.get("reason", "type_not_match"), "pushes": []}
        if any(_int(b.get("x")) == x and _int(b.get("y")) == y for b in bs if isinstance(b, dict)):
            return {"code": E_NO_POS, "reason": "pos_occupied", "pushes": []}
        cur, cap = _cap_info(data, a, row)
        if cur >= cap:
            return {"code": E_MAX, "reason": "max_count", "limit_group": _int(row.get("limit_group")),
                    "count": cur, "cap": cap, "pushes": []}
        lg = _int(row.get("limit_group"))
        next_count = cur + 1
        cost = _cost_for(lg, next_count)
        res = a.get("resources") if isinstance(a.get("resources"), dict) else {}
        for iid, cnt in cost:
            if _int(res.get(str(iid))) < cnt:
                return {"code": E_COST, "reason": "alliance_resource", "item": iid, "need": cnt,
                        "have": _int(res.get(str(iid))), "pushes": []}
        before_res = {str(iid): _int(res.get(str(iid))) for iid, _ in cost}
        for iid, cnt in cost:
            res[str(iid)] = _int(res.get(str(iid))) - cnt
        a["resources"] = res
        secs = build_seconds(data)
        mhp = max_hp_for(data, row)
        b = {
            "id": _int(a.get("next_building_id"), 1), "x": x, "y": y, "bid": bid,
            "map_obj": _int(row.get("map_obj")), "limit_group": lg,
            "hp": init_hp_for(data, row, mhp), "max_hp": mhp, "blv": 1,
            "finish_ts": now + secs, "build_seconds": secs, "occupy_aid": 0,
            "ts": now, "cost": cost,
        }
        a["next_building_id"] = b["id"] + 1
        bs.append(b)
        if is_event:
            tf_pushes = _tf.on_building_placed(st, b, now) or []
        st.save()
        st.audit("alliance_building_add", category="alliance",
                 before={"count": len(bs) - 1, "alliance_resources": before_res},
                 after={"building": {k: b[k] for k in ("id", "x", "y", "bid", "map_obj", "hp", "max_hp", "finish_ts")},
                        "flag_num": flag_count(a)},
                 detail={"bid": bid, "limit_group": lg, "count": next_count, "cap": cap,
                         "cost": cost, "build_seconds": secs, "ts": now})
        pushes = [("notify_alliance_building_add", {
            "building_simple": _simple_payload(b), "redtip": 0, "flag_num": flag_count(a)})]
        if cost:
            pushes.append(_resource_push(a))
        if tf_pushes:
            pushes.extend(tf_pushes)
        return {"code": 0, "building": b, "pushes": pushes, "flag_num": flag_count(a)}


def remove_building(st, building_id=0, x=0, y=0, mapobj_type=0, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    building_id, x, y, mapobj_type = _int(building_id), _int(x), _int(y), _int(mapobj_type)
    with st.lock:
        a = _a(st.data)
        bs = _bs(a)
        idx = -1
        if building_id > 0:
            for i, b in enumerate(bs):
                if isinstance(b, dict) and _int(b.get("id")) == building_id:
                    idx = i
                    break
        if idx < 0 and (x or y):
            for i, b in enumerate(bs):
                if not isinstance(b, dict) or _int(b.get("x")) != x or _int(b.get("y")) != y:
                    continue
                if mapobj_type and _int(b.get("map_obj")) != mapobj_type:
                    continue
                idx = i
                break
        if idx < 0:
            return {"code": E_NOT_FOUND, "reason": "not_found", "pushes": []}
        b = bs[idx]
        if not is_finish(b, now):
            return {"code": E_NOT_FINISH, "reason": "not_finish", "pushes": []}
        tf_pushes = []
        if _int(b.get("limit_group")) == 5:
            import thanksgiving_feast as _tf
            why = _tf.building_precheck_remove(st, b, now)
            if why is not None:
                return {"code": _int(why.get("code"), E_TYPE),
                        "reason": why.get("reason", "feast_open"), "pushes": []}
        bs.pop(idx)
        if _int(b.get("limit_group")) == 5:
            tf_pushes = _tf.on_building_removed(st, b, now) or []
        st.save()
        st.audit("alliance_building_remove", category="alliance",
                 before={"building": {k: b.get(k) for k in ("id", "x", "y", "bid", "map_obj", "hp")}},
                 after={"count": len(bs), "flag_num": flag_count(a)},
                 detail={"building_id": _int(b.get("id")), "bid": _int(b.get("bid")), "ts": now})
        pushes = [("notify_alliance_building_remove", {
            "id": _int(b.get("id")), "redtip": 0, "flag_num": flag_count(a)})]
        if tf_pushes:
            pushes.extend(tf_pushes)
        return {"code": 0, "removed": {k: b.get(k) for k in ("id", "x", "y", "bid")},
                "pushes": pushes, "flag_num": flag_count(a)}


def list_buildings(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    groups: dict = {}
    for b in (a.get("buildings") or []):
        if not isinstance(b, dict):
            continue
        mo = _int(b.get("map_obj"))
        groups.setdefault(mo, []).append(_building_payload(b, now))
    return {"building_type_2_list": [{"mapobj_type": mo, "building_list": groups[mo]} for mo in sorted(groups)],
            "bid_2_rebuild_cd": [], "merged": False, "merge_zero_ts": 0, "building_storage": []}


def list_exist(st, mapobj_type, now: int | None = None) -> list[dict]:
    now = _now() if now is None else int(now)
    mo = _int(mapobj_type)
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return [_building_payload(b, now) for b in (a.get("buildings") or [])
            if isinstance(b, dict) and _int(b.get("map_obj")) == mo]


# ---------------------------------------------------------------------------
# handlers (override legacy features.py alliance building handlers)
# ---------------------------------------------------------------------------

def _emit(srv, conn, res: dict) -> None:
    for name, payload in (res.get("pushes") or []):
        push(srv, conn, name, payload)


@features.handler("req_alliance_building_add")
def h_building_add(srv, conn, req):
    req = req or {}
    res = add_building(srv.state, req.get("bid"), req.get("x"), req.get("y"))
    if res.get("code") == 0:
        _emit(srv, conn, res)
    return ok(code=_int(res.get("code")))


@features.handler("req_alliance_building_remove")
def h_building_remove(srv, conn, req):
    req = req or {}
    res = remove_building(srv.state, req.get("id"), req.get("x"), req.get("y"), req.get("mapobj_type"))
    if res.get("code") == 0:
        _emit(srv, conn, res)
    return ok(code=_int(res.get("code")))


@features.handler("req_alliance_building_list")
def h_building_list(srv, conn, req):
    out = list_buildings(srv.state)
    return ok(code=0, **out)


@features.handler("req_alliance_building_list_exist")
def h_building_list_exist(srv, conn, req):
    mo = _int((req or {}).get("mapobj_type"))
    return ok(code=0, building_list=list_exist(srv.state, mo))
