"""Natural-start Chief Gear & Chief Charm (lords equipment / lords gems).

Real client config: tools/lords_equipment_config.json
(gen_lords_equipment_config.py) from v1.35.46:
  * lords_equipment_config: 906 rows, 6 parts x 151 (strength_level 0..54,
    level_stage stages inside a strength level, cost pairs, score, combat,
    open_condition server-day gates [11,176] / [11,365]).
  * lords_gem_config: 228 rows, 3 gem types x 76 (strength_level 0..18,
    level_stage stages inside a strength level, cost pairs, score, combat,
    open_condition server-day gates [11,281] / [11,533]).
  * lords_equipment_gem: 6 parts -> default_equipment_id, default_gem_id,
    gem_type (parts 1/2 type 2 gem 200, parts 3/4 type 1 gem 100,
    parts 5/6 type 3 gem 300).
  * systemconfig.lords_equipment: show condition Furnace 20, equip unlock
    Furnace 22, gem unlock Furnace 25.

Client flow (LordEquipmentCtrl / PlayerEquipmentView):
  * notify_lords_equipment_info carries 6 parts {e_pid, lords_equipment:
    {equipid, gems{slot: gemid}} + equip_show}.
  * req_uplv_lords_equipment {e_pid, is_upgrade_stage}: success response is
    only {code}; client advances equipid with GetNextLordEquipmentId (walk
    rows of the same strength level in ascending id order, then the next
    strength level; `next` in the generated config is exactly that row).
  * req_uplv_lords_equipment_gem {e_pid, g_pid, is_upgrade_stage}: same
    progression for the part's gem_type; client blocks gem upgrade while the
    part's equipment StrengthLevel is 0 (server enforces the same rule).
  * req_set_lords_equipment_show {show}: privacy toggle.

Server (natural accounts only):
  * state lives in data["equipment"]["lords"][pid] = {e_pid, equip_id} and
    data["equipment"]["lords_gems"]["pid:slot"] = {e_pid, g_pid, gem_id};
    data["equipment"]["lords_show"] is a bool. Defaults are filled lazily
    only after every validation passes, so rejected calls never mutate state.
  * costs are paid from backpack items 600021..600026/600051 via
    GameState.add_item (which also feeds the mobilization item hook).
    insufficient items -> 51 (err_item_not_enough). Locked / not eligible /
    invalid / max -> 3503, no mutation, no audit.
  * success is saved, audited (action lords_equipment_upgrade /
    lords_equipment_gem_upgrade / lords_equipment_set_show), pushed with
    notify_lords_equipment_info, and feeds mobilization score tasks
    150 (Chief Gear) / 151 (Chief Charm) through on_equip_score_delta /
    on_gem_score_delta with the exact config score delta.
  * non-natural states delegate to the legacy handlers captured at import.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import features
import unlock_module
from features import ok, push

_CFG_LOCK = threading.Lock()
_CFG: dict | None = None

E_COND = 3503             # err_condition_not_enough_level
E_ITEM = 51               # err_item_not_enough

ENDPOINTS = (
    "req_uplv_lords_equipment",
    "req_uplv_lords_equipment_gem",
    "req_set_lords_equipment_show",
)
# Captured after features_gameplay/features_war registered the legacy handlers.
_ORIG = {n: features.HANDLERS.get(n) for n in ENDPOINTS}


def config() -> dict:
    global _CFG
    if _CFG is None:
        with _CFG_LOCK:
            if _CFG is None:
                path = Path(__file__).resolve().parent / "lords_equipment_config.json"
                _CFG = json.loads(path.read_text(encoding="utf-8"))
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _furnace(data: dict) -> int:
    return _int(((data.get("buildings") or {}).get("301") or {}).get("lv"))


def _cond_ok(cond, data: dict, now: int) -> bool:
    """Evaluate a client LockCondition parameter list (all conditions AND).

    Config only uses type 11 (BattleFieldDay = 1-based server open day anchored
    at UTC midnight of data["created"]), type 1 (Stove/Furnace) and type 10
    (OpenServerDay = same server open day). Unknown types fail closed.
    """
    if not cond:
        return True
    if not isinstance(cond, list) or len(cond) % 2 != 0:
        return False
    for i in range(0, len(cond), 2):
        ctype, val = _int(cond[i]), _int(cond[i + 1])
        if ctype == 11 or ctype == 10:
            if unlock_module.server_day(data, now) < val:
                return False
        elif ctype == 1:
            if _furnace(data) < val:
                return False
        else:
            return False
    return True


def show_open(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return _cond_ok((config().get("system") or {}).get("function_show_condition"), data, now)


def equip_open(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return _cond_ok((config().get("system") or {}).get("equip_open_condition"), data, now)


def gem_open(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return _cond_ok((config().get("system") or {}).get("gem_open_condition"), data, now)


def _part(pid: int) -> dict | None:
    p = (config().get("parts") or {}).get(str(pid))
    return p if isinstance(p, dict) else None


def default_equip_id(pid: int) -> int:
    p = _part(pid) or {}
    return _int(p.get("default_equipment_id"), 1000 * pid)


def default_gem_id(pid: int) -> int:
    p = _part(pid) or {}
    return _int(p.get("default_gem_id"), 100 * _int(p.get("gem_type"), 1))


def part_gem_type(pid: int) -> int:
    p = _part(pid) or {}
    return _int(p.get("gem_type"))


def _equip(eid) -> dict | None:
    row = (config().get("equip") or {}).get(str(_int(eid)))
    return row if isinstance(row, dict) else None


def _gem(gid) -> dict | None:
    row = (config().get("gem") or {}).get(str(_int(gid)))
    return row if isinstance(row, dict) else None


def _valid_equip(eid, pid: int) -> bool:
    row = _equip(eid)
    return bool(row and _int(row.get("part")) == int(pid))


def _valid_gem(gid, pid: int) -> bool:
    row = _gem(gid)
    return bool(row and _int(row.get("gem_type")) == part_gem_type(pid))


def current_equip_id(data: dict, pid: int) -> int:
    """Read-only current equipment id (stored valid id or part default)."""
    row = ((data.get("equipment") or {}).get("lords") or {}).get(str(pid))
    if isinstance(row, dict):
        eid = _int(row.get("equip_id"))
        if _valid_equip(eid, pid):
            return eid
    return default_equip_id(pid)


def _gem_key(pid: int, gpid: int) -> str:
    return "%d:%d" % (int(pid), int(gpid))


def current_gem_id(data: dict, pid: int, gpid: int) -> int:
    """Read-only current gem id for slot (stored valid id or default)."""
    gems = (data.get("equipment") or {}).get("lords_gems") or {}
    raw = gems.get(_gem_key(pid, gpid)) if isinstance(gems, dict) else None
    gid = 0
    if isinstance(raw, dict):
        gid = _int(raw.get("gem_id") or raw.get("id"))
    elif isinstance(raw, (int, float)):
        gid = _int(raw)
    if _valid_gem(gid, pid):
        return gid
    return default_gem_id(pid)


def ensure_state_locked(data: dict, now: int | None = None) -> dict:
    """Fill default equipment / unlocked gem slots without touching valid rows."""
    eq = data.setdefault("equipment", {})
    if not isinstance(eq.get("lords"), dict):
        eq["lords"] = {}
    lords = eq["lords"]
    for pid in range(1, 7):
        row = lords.get(str(pid))
        if not isinstance(row, dict) or not _valid_equip(row.get("equip_id"), pid):
            lords[str(pid)] = {"e_pid": pid, "equip_id": default_equip_id(pid)}
    if gem_open(data, now):
        if not isinstance(eq.get("lords_gems"), dict):
            eq["lords_gems"] = {}
        gems = eq["lords_gems"]
        for pid in range(1, 7):
            for gpid in range(1, 4):
                key = _gem_key(pid, gpid)
                raw = gems.get(key)
                gid = 0
                if isinstance(raw, dict):
                    gid = _int(raw.get("gem_id") or raw.get("id"))
                elif isinstance(raw, (int, float)):
                    gid = _int(raw)
                if not _valid_gem(gid, pid):
                    gems[key] = {"e_pid": pid, "g_pid": gpid,
                                 "gem_id": default_gem_id(pid)}
    return eq


def push_payload(data: dict, now: int | None = None) -> dict:
    """Read-only notify_lords_equipment_info payload merged with defaults."""
    now = _now() if now is None else int(now)
    eq = data.get("equipment") or {}
    gem_on = gem_open(data, now)
    stored_gems = eq.get("lords_gems") if isinstance(eq.get("lords_gems"), dict) else {}
    items = []
    for pid in range(1, 7):
        gems_map: dict[str, dict] = {}
        has_stored = any(_gem_key(pid, s) in stored_gems for s in (1, 2, 3))
        if gem_on or has_stored:
            for gpid in (1, 2, 3):
                gid = current_gem_id(data, pid, gpid)
                if gid > 0:
                    # sproto map (key tag 0 = k, value tag 1 = v): pysproto
                    # encodes dict[str, {k, v}] as the wire map the client
                    # decodes to gems[gpid] = gid.
                    gems_map[str(gpid)] = {"k": gpid, "v": gid}
        items.append({
            "e_pid": pid,
            "lords_equipment": {
                "equipid": current_equip_id(data, pid),
                "gems": gems_map,
            },
        })
    show = eq.get("lords_show")
    return {"lords_equipments": items, "equip_show": bool(show) if isinstance(show, bool) else False}


def score_equip(data: dict) -> int:
    total = 0
    for pid in range(1, 7):
        row = _equip(current_equip_id(data, pid))
        if row:
            total += _int(row.get("score"))
    return total


def score_gem(data: dict) -> int:
    total = 0
    for pid in range(1, 7):
        for gpid in (1, 2, 3):
            row = _gem(current_gem_id(data, pid, gpid))
            if row:
                total += _int(row.get("score"))
    return total


def combat_power(data: dict) -> int:
    """Sum of real config combat for all 6 parts and their 3x3 gem slots."""
    total = 0
    for pid in range(1, 7):
        row = _equip(current_equip_id(data, pid))
        if row:
            total += _int(row.get("combat"))
        for gpid in (1, 2, 3):
            grow = _gem(current_gem_id(data, pid, gpid))
            if grow:
                total += _int(grow.get("combat"))
    return total


def _cost_pairs(cost) -> list[tuple[int, int]]:
    if not isinstance(cost, list) or len(cost) % 2 != 0:
        return []
    out: list[tuple[int, int]] = []
    for i in range(0, len(cost), 2):
        iid, cnt = _int(cost[i]), _int(cost[i + 1])
        if iid <= 0 or cnt <= 0:
            return []
        out.append((iid, cnt))
    return out


def _cost_ok(st, cost) -> bool:
    pairs = _cost_pairs(cost)
    if not pairs:
        return True
    merged: dict[int, int] = {}
    for iid, cnt in pairs:
        merged[iid] = merged.get(iid, 0) + cnt
    return all(st.item_count(iid) >= cnt for iid, cnt in merged.items())


def _pay_cost(st, cost) -> list[dict]:
    pairs = _cost_pairs(cost)
    merged: dict[int, int] = {}
    for iid, cnt in pairs:
        merged[iid] = merged.get(iid, 0) + cnt
    paid = []
    for iid in sorted(merged):
        cnt = merged[iid]
        st.add_item(iid, -cnt)
        paid.append({"id": iid, "count": cnt, "kind": "del"})
    return paid


def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is None:
        return ok(code=E_COND)
    return fn(srv, conn, req)


def _notify_score_delta(st, kind: str, delta: int, now: int) -> None:
    if delta <= 0:
        return
    try:
        import mobilization as _mob
        if kind == "equip":
            _mob.on_equip_score_delta(st, delta, now)
        else:
            _mob.on_gem_score_delta(st, delta, now)
    except Exception:  # noqa: BLE001
        pass
    try:
        import target_integral as _ti
        if kind == "equip":
            _ti.on_equip_score_delta(st, delta, now)
        else:
            _ti.on_gem_score_delta(st, delta, now)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

@features.handler("req_uplv_lords_equipment")
def h_uplv_equipment(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _legacy("req_uplv_lords_equipment", srv, conn, req)
    now = _now()
    req = req or {}
    pid = _int(req.get("e_pid"))
    payload = None
    delta = 0
    with st.lock:
        if not equip_open(data, now) or pid not in range(1, 7):
            return ok(code=E_COND)
        cur = current_equip_id(data, pid)
        row = _equip(cur)
        nxt = _int((row or {}).get("next"))
        if not row or nxt == cur:
            return ok(code=E_COND)       # already max
        target = _equip(nxt)
        if not target or _int(target.get("part")) != pid:
            return ok(code=E_COND)
        if not _cond_ok(target.get("open_condition"), data, now):
            return ok(code=E_COND)       # server-day gate
        cost = target.get("cost") or []
        if not _cost_ok(st, cost):
            return ok(code=E_ITEM)
        before_score = score_equip(data)
        ensure_state_locked(data, now)
        data["equipment"]["lords"][str(pid)]["equip_id"] = nxt
        paid = _pay_cost(st, cost)
        st.save()
        after_score = score_equip(data)
        delta = after_score - before_score
        st.audit(
            "lords_equipment_upgrade", category="equipment",
            before={"part": pid, "equip_id": cur, "score": before_score},
            after={"part": pid, "equip_id": nxt, "score": after_score},
            detail={
                "cost": paid,
                "day": unlock_module.server_day(data, now),
                "is_upgrade_stage": bool(req.get("is_upgrade_stage")),
                "strength_level": _int(target.get("strength_level")),
                "level_stage": _int(target.get("level_stage")),
            })
        payload = push_payload(data, now)
    _notify_score_delta(st, "equip", delta, now)
    push(srv, conn, "notify_lords_equipment_info", payload)
    return ok()


@features.handler("req_uplv_lords_equipment_gem")
def h_uplv_gem(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _legacy("req_uplv_lords_equipment_gem", srv, conn, req)
    now = _now()
    req = req or {}
    pid = _int(req.get("e_pid"))
    gpid = _int(req.get("g_pid"))
    payload = None
    delta = 0
    with st.lock:
        if (not equip_open(data, now) or not gem_open(data, now)
                or pid not in range(1, 7) or gpid not in (1, 2, 3)):
            return ok(code=E_COND)
        erow = _equip(current_equip_id(data, pid))
        if not erow or _int(erow.get("strength_level")) <= 0:
            return ok(code=E_COND)       # client requires equip StrengthLevel > 0
        cur = current_gem_id(data, pid, gpid)
        row = _gem(cur)
        nxt = _int((row or {}).get("next"))
        if not row or nxt == cur:
            return ok(code=E_COND)       # already max
        target = _gem(nxt)
        if not target or _int(target.get("gem_type")) != part_gem_type(pid):
            return ok(code=E_COND)
        if not _cond_ok(target.get("open_condition"), data, now):
            return ok(code=E_COND)       # server-day gate
        cost = target.get("cost") or []
        if not _cost_ok(st, cost):
            return ok(code=E_ITEM)
        before_score = score_gem(data)
        ensure_state_locked(data, now)
        data["equipment"]["lords_gems"][_gem_key(pid, gpid)] = {
            "e_pid": pid, "g_pid": gpid, "gem_id": nxt}
        paid = _pay_cost(st, cost)
        st.save()
        after_score = score_gem(data)
        delta = after_score - before_score
        st.audit(
            "lords_equipment_gem_upgrade", category="equipment",
            before={"e_pid": pid, "g_pid": gpid, "gem_id": cur, "score": before_score},
            after={"e_pid": pid, "g_pid": gpid, "gem_id": nxt, "score": after_score},
            detail={
                "cost": paid,
                "day": unlock_module.server_day(data, now),
                "is_upgrade_stage": bool(req.get("is_upgrade_stage")),
                "strength_level": _int(target.get("strength_level")),
                "level_stage": _int(target.get("level_stage")),
            })
        payload = push_payload(data, now)
    _notify_score_delta(st, "gem", delta, now)
    push(srv, conn, "notify_lords_equipment_info", payload)
    return ok()


@features.handler("req_set_lords_equipment_show")
def h_set_show(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _legacy("req_set_lords_equipment_show", srv, conn, req)
    now = _now()
    show = bool((req or {}).get("show"))
    with st.lock:
        if not show_open(data, now):
            return ok(code=E_COND)
        eq = data.setdefault("equipment", {})
        raw = eq.get("lords_show")
        before = bool(raw) if isinstance(raw, bool) else False
        eq["lords_show"] = show
        st.save()
        st.audit(
            "lords_equipment_set_show", category="equipment",
            before={"equip_show": before}, after={"equip_show": show},
            detail={"furnace": _furnace(data)})
    return ok()
