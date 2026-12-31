"""City resource production (survivor workstations), offline accrual and sync.

Protocol (from game_proto s2c/c2s + client BackpackCtrl):
  * ``notify_produced_resource_init``  – full produced_resource map at login
  * ``notify_produced_resource_update`` – changed produced_resource entries
  * ``req_produced_resource_need_update`` – client asks for fresh production
    state (sent when opening a production building view)

State layout (persisted in the game snapshot):

  produced_resources = {
      "103": {
          "id": 103,
          "count": 1234,          # mirrors resources["103"] (client HUD uses it)
          "workstations": {
              "302000401": {"fid": 302000401, "ti_unit": 60,
                            "remaining_mti": 0, "output_after_buff": 2920},
              ...
          },
      }, ...
  }
  economy = {"last_ts": 1798..., "cap": 120000000}

Workstation mechanics (from the client's produce_param struct): each
workstation produces ``output_after_buff`` units per ``ti_unit`` seconds while
a survivor is assigned to it (``sid_list`` non-empty).  Output is added to the
player's resources directly (the client's BackpackCtrl stores produced_resource
``count`` in the same table as normal resources and shows it in the HUD, so the
count must always equal the resource total).  Production stops at the
Storehouse capacity (build id 327, dataset storehouseCapacity).

IMPORTANT: the client config exposes no numeric output rates (the live game
computes them server-side).  ``output_per_unit`` in ``tools/economy_config.json``
is an explicit tunable setting flagged ``estimated`` there.  Capacities and the
troop table come from the MIT-licensed whiteout-survival-data dataset.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
import live_state
from features import ok, push

_UPDATED: set[str] = set()


def hl(*names):
    def deco(fn):
        for n in names:
            features.HANDLERS[n] = fn
            features.GENERIC.discard(n)
            _UPDATED.add(n)
        return fn
    return deco


_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "economy_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[economy] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _now() -> int:
    return int(time.time())


def _cap(data: dict) -> int:
    cfg = config()
    caps = cfg.get("storehouse_capacity") or {}
    bid = str(cfg.get("storehouse_bid") or 327)
    lv = int(((data.get("buildings") or {}).get(bid) or {}).get("lv") or 0)
    if lv <= 0:
        return 0
    return int(caps.get(str(lv)) or caps.get("30") or 0)


def _station_workers(building: dict) -> dict[int, int]:
    """fid -> number of assigned survivors (sid_list) for a building."""
    out: dict[int, int] = {}
    for f in building.get("furniture") or []:
        if not isinstance(f, dict):
            continue
        try:
            fid = int(f.get("fid") or 0)
        except (TypeError, ValueError):
            continue
        out[fid] = len(f.get("sid_list") or [])
    return out


def ensure(data: dict) -> dict:
    pr = data.get("produced_resources")
    if not isinstance(pr, dict):
        pr = {}
        data["produced_resources"] = pr
    econ = data.get("economy")
    if not isinstance(econ, dict):
        econ = {}
        data["economy"] = econ
    return econ


def accrue(st, now: int | None = None) -> dict[int, int]:
    """Advance city production up to ``now`` (server clock).

    Returns {resource_id: gained_amount} for resources credited this call.
    Offline time is handled naturally: elapsed = now - economy.last_ts.
    """
    now = int(now or _now())
    data = st.data
    econ = ensure(data)
    cfg = config()
    buildings_cfg = cfg.get("buildings") or {}
    if not buildings_cfg:
        return {}
    last = int(econ.get("last_ts") or 0)
    elapsed = max(0, now - last) if last > 0 else 0
    cap = _cap(data)
    econ["cap"] = cap
    econ["last_ts"] = now
    unit_ms = int(cfg.get("unit_seconds") or 60) * 1000
    require_survivor = bool(cfg.get("survivor_required", True))
    resources = data.setdefault("resources", {})
    pr = data.setdefault("produced_resources", {})
    gains: dict[int, int] = {}
    for bid_s, bcfg in buildings_cfg.items():
        b = (data.get("buildings") or {}).get(str(bid_s))
        rid = int(bcfg.get("resource") or 0)
        if rid <= 0:
            continue
        outputs = bcfg.get("output_per_unit") or {}
        lv = int((b or {}).get("lv") or 0) if isinstance(b, dict) else 0
        out = 0
        if lv >= 1 and outputs:
            out = int(outputs.get(str(lv)) or outputs.get(str(max(int(k) for k in outputs))) or 0)
        ent = pr.get(str(rid))
        if not isinstance(ent, dict):
            ent = {"id": rid, "count": int(resources.get(str(rid), 0) or 0), "workstations": {}}
            pr[str(rid)] = ent
        stations = ent.setdefault("workstations", {})
        # keep the workstation list in sync with the building's furniture
        wanted = {int(bid_s) * 1_000_000 + int(conf) for conf in (bcfg.get("workstations") or [])}
        for fid_s in list(stations.keys()):
            if int(fid_s) not in wanted and int(fid_s) // 1_000_000 == int(bid_s):
                stations.pop(fid_s, None)
        if lv < 1:
            for fid in wanted:
                stations.pop(str(fid), None)
            continue
        workers = _station_workers(b)
        total_gain = 0
        for fid in sorted(wanted):
            key = str(fid)
            ws = stations.get(key)
            if not isinstance(ws, dict):
                ws = {"fid": fid, "ti_unit": int(unit_ms // 1000), "remaining_mti": 0,
                      "output_after_buff": out}
                stations[key] = ws
            ti_ms = max(1000, int(ws.get("ti_unit") or (unit_ms // 1000)) * 1000)
            if int(ws.get("output_after_buff") or 0) != out:
                ws["output_after_buff"] = out
            active = (not require_survivor) or workers.get(fid, 0) > 0
            if not active or elapsed <= 0:
                continue
            total_ms = int(ws.get("remaining_mti") or 0) + elapsed * 1000
            units = total_ms // ti_ms
            ws["remaining_mti"] = int(total_ms % ti_ms)
            if units > 0:
                total_gain += units * out
        if total_gain > 0:
            cur = int(resources.get(str(rid), 0) or 0)
            if cap > 0:
                total_gain = min(total_gain, max(0, cap - cur))
            if total_gain > 0:
                st.add_res(rid, total_gain)
                gains[rid] = total_gain
    # keep produced count identical to the resource total (client HUD uses it)
    for rid_s, ent in pr.items():
        if isinstance(ent, dict):
            ent["count"] = int(resources.get(str(rid_s), 0) or 0)
    for rid, g in gains.items():
        st.note_resource_reason(rid, "production")
    total_gain = sum(int(v) for v in gains.values())
    if total_gain > 0 and st.data.get("natural_start"):
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "produce_city", total_gain, now)
        except Exception:  # noqa: BLE001
            pass
    return gains


@hl("req_produced_resource_need_update")
def h_produced_resource_need_update(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        gains = accrue(st, now)
        if gains:
            st.save()
    # The produced_resource_update push is intentionally not sent (see
    # mock_server.make_init_pushes note about HUD resDatas); standard
    # resource_update keeps the client in sync.
    if gains:
        push(srv, conn, "notify_resource_update", {
            "type": "add", "data": [{"id": rid, "count": g} for rid, g in gains.items()]})
    return ok()


def tick(srv, conn, now: int | None = None) -> dict:
    """Accrue production during the periodic server tick (also covers offline
    time because elapsed is computed from timestamps, not loop iterations)."""
    st = srv.state
    with st.lock:
        return accrue(st, now)
