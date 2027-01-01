"""FireCrystalLeak ("Flame and Fangs") event: activity 2705001 (type 2705).

Config: tools/fire_crystal_leak_config.json (gen_fire_crystal_leak_config.py)
from client v1.35.46:
  * activity_prefab[2705001]: type 2705, duration [172800, 86400] (48 h active,
    24 h redeem), ending_reminder_seconds 43200 (12 h)
  * intel_event_config (8 rows): condition [type, value] (10 OpenServerDay /
    11 BattleFieldDay), currency 610601, activity 2705001,
    event_additional_rewards [610601, 1], expired exchange, calendar rewards
  * intel_event_store (77 rows, tables 2..8): index -> item [id, count], price,
    limit_num, currency 610601 (e.g. table 5: 402 = 100083 x8 for 3; table 6:
    503 = 100082 x1 for 20; table 8: 701 = 100081 x9 for 5, 702 = 100083 x9
    for 3, 703 = 100082 x2 for 30)
  * intel_event_refresh[2705001]: radar pool override while the event is ACTIVE:
    type_num [11, 2, 2] (two FireCrystalLeak intel events), quality_rate
    [5, 10000], quest_num 999 (board cap = sum of type_num highs = 2)

Client protocol (FireCrystalLeakCtrl / RadarRead / FireCrystalLeakSubPanel):
  notify_spar_leak_info {base{id, serial_no, cur_stage_idx, stage_ts[]},
                         buy_info[{id,count}], table_id}
      STAGE: PREVIEW=1, ACTIVE=2, REDEEM=3, END=4.  The client advances the
      stage when stage_ts[cur_stage_idx + 1] <= now, so stage_ts is
      [cycle start, preview end, active end, redeem end].
  req_spar_leak_buy {activity_id, index, count} -> {code}   (shop open in
      ACTIVE and REDEEM; stock = limit_num - bought; client batch max =
      min(stock, floor(have/price)))
  errors: 10202 err_spar_leak_locked (not open / wrong activity / stage),
          10201 err_spar_leak_not_enough_count (stock exceeded), 51 currency
          item (610601) not enough, 3503 unknown index.
  Store table selection (RadarRead.GetActivityEventConfigByWarZoneDays):
      rows sorted by table_id, scanned in reverse, first row whose condition is
      met -> highest table_id whose BattleFieldDay threshold is reached:
      3 (<155), 4 (155), 5 (225), 6 (323), 7 (491), 8 (701).

Radar integration (intel_event_refresh): while the event is ACTIVE the radar
board is switched to the leak pool: two type-11 intel events (11001..11010 from
intel_config, quality 5, power_level <= radar power level); when the event
leaves ACTIVE the leak events are dropped and the normal radar pool refills.
Receiving a completed type-11 event additionally grants the event currency
event_additional_rewards [610601, 1] (h_intel_receive / receive_onekey hook).

State data["fire_crystal_leak"] = {serial_no, start, stage_idx, table_id,
    buy_info: {index: bought_count}, expired_exchange?...}   (reset when the
weekly cycle changes).  The shop table is chosen once per cycle from the
cycle start day (RadarRead.GetActivityEventConfigByWarZoneDays).  When a
cycle ends, leftover event currency 610601 is converted using the event row's
event_expired_item_exchange pair [target_item, per_currency] (rows 1/2:
100013 x1, rows 3..8: 100113 x1; inferred from the systemconfig
expired_item_exchange map pattern) with audit fire_crystal_leak_expire.

Schedule is ESTIMATED (the client consumes server-pushed stage_ts and has no
calendar config): weekly 604800 s cycle anchored at server day 155 (module 32
Crystal_4_To_5), PREVIEW 43200 s, ACTIVE 172800 s, REDEEM 86400 s, rest gap
(END; no push).  Legacy fixtures (no natural_start) delegate to the previous
features_more handler for req_spar_leak_buy; radar/grant hooks are config-driven
and harmless for legacy states.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

E_COND = 3503
E_ITEM = 51
E_NOT_ENOUGH = 10201      # err_spar_leak_not_enough_count
E_LOCKED = 10202          # err_spar_leak_locked

REQ_NAMES = ("req_spar_leak_buy",)
_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "fire_crystal_leak_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _now() -> int:
    return int(time.time())


def _server_day(data: dict, now: int) -> int:
    import unlock_module
    return unlock_module.server_day(data, now)


# ---------------------------------------------------------------------------
# schedule (estimated)
# ---------------------------------------------------------------------------

def _anchor_ts(data: dict, now: int) -> int:
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or int(now)
    open_mid = int(created) - (int(created) % 86400)
    return open_mid + (_int(config()["schedule"].get("anchor_day"), 155) - 1) * 86400


def current_cycle(data: dict, now: int | None = None) -> dict | None:
    """Active event cycle: {activity_id, serial_no, start, stage_idx, stage_ts,
    preview_end, active_end, redeem_end}; None before the anchor or in the gap
    between cycles (END stage)."""
    now = _now() if now is None else int(now)
    if event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        p_end = int(start) + 1
        a_end = int(end) - 1
        return {"activity_id": _int(config().get("activity", {}).get("id"), 2705001),
                "serial_no": 1, "start": int(start), "stage_idx": 2,
                "stage_ts": [int(start), p_end, a_end, int(end)],
                "preview_end": p_end, "active_end": a_end, "redeem_end": int(end)}
    sch = config()["schedule"]
    anchor = _anchor_ts(data, now)
    if now < anchor:
        return None
    cycle = max(1, _int(sch.get("cycle_seconds"), 604800))
    prev = max(0, _int(sch.get("preview_seconds"), 43200))
    act = max(1, _int(sch.get("active_seconds"), 172800))
    red = max(0, _int(sch.get("redeem_seconds"), 86400))
    span = prev + act + red
    idx = (now - anchor) // cycle
    start = anchor + idx * cycle
    off = now - start
    if off >= span:
        return None
    stage = 1 if off < prev else (2 if off < prev + act else 3)
    p_end = start + prev
    a_end = p_end + act
    r_end = a_end + red
    return {"activity_id": _int(config()["activity"].get("id"), 2705001),
            "serial_no": int(idx) + 1, "start": int(start), "stage_idx": int(stage),
            "stage_ts": [int(start), int(p_end), int(a_end), int(r_end)],
            "preview_end": int(p_end), "active_end": int(a_end), "redeem_end": int(r_end)}


def radar_override(data: dict, now: int | None = None):
    """(pool_override, serial) while the event stage is ACTIVE, else (None, None).
    pool_override is the intel_event_refresh[2705001] row (type_num [11,2,2])."""
    now = _now() if now is None else int(now)
    cyc = current_cycle(data, now)
    if not cyc or cyc["stage_idx"] != 2:
        return None, None
    row = (config().get("refresh") or {}).get(str(cyc["activity_id"]))
    if not isinstance(row, dict):
        return None, None
    return row, cyc["serial_no"]


# ---------------------------------------------------------------------------
# event-row (table) selection
# ---------------------------------------------------------------------------

def select_event_row(data: dict, now: int | None = None) -> dict | None:
    """Mirror RadarRead.GetActivityEventConfigByWarZoneDays: rows sorted by
    table_id, scanned in reverse, first row whose condition is met."""
    now = _now() if now is None else int(now)
    rows = sorted(config().get("events") or [], key=lambda r: _int(r.get("table_id")))
    if not rows:
        return None
    day = _server_day(data, now)
    import unlock_module
    for row in reversed(rows):
        cond = row.get("condition") or []
        if len(cond) < 2:
            return row
        t, val = _int(cond[0]), _int(cond[1])
        if t in (10, 11):  # OpenServerDay / BattleFieldDay == 1-based server day
            if day >= val:
                return row
        elif t == 32:  # ModuleCompleted
            entry = (unlock_module.config().get("modules") or {}).get(str(val))
            if isinstance(entry, dict) and unlock_module.conditions_met(data, entry, now):
                return row
    return None


def store_table(data: dict, now: int | None = None, start: int | None = None):
    """(table_id, {index: row}); with start given, select the row for that
    cycle start day (keeps the shop table fixed for the whole event cycle)."""
    row = select_event_row(data, now if start is None else int(start))
    if not row:
        return None, None
    tid = _int(row.get("table_id"))
    return tid, (config().get("store") or {}).get(str(tid)) or {}


def _event_row_by_table(table_id: int) -> dict | None:
    for row in (config().get("events") or []):
        if _int(row.get("table_id")) == int(table_id):
            return row
    return None


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _peek(data: dict, cyc: dict | None) -> dict | None:
    if not cyc:
        return None
    s = data.get("fire_crystal_leak")
    if not isinstance(s, dict):
        return None
    if _int(s.get("serial_no")) != cyc["serial_no"] or _int(s.get("start")) != cyc["start"]:
        return None
    return s


def ensure_cycle(data: dict, cyc: dict) -> dict:
    tid, _table = store_table(data, start=cyc["start"])
    s = _peek(data, cyc)
    if s is None:
        s = {"serial_no": cyc["serial_no"], "start": cyc["start"],
             "stage_idx": 0, "table_id": _int(tid or 0), "buy_info": {}}
        data["fire_crystal_leak"] = s
    elif not _int(s.get("table_id")) and tid:
        s["table_id"] = _int(tid)
    if not isinstance(s.get("buy_info"), dict):
        s["buy_info"] = {}
    return s


def leak_info_payload(data: dict, now: int | None = None) -> dict | None:
    """notify_spar_leak_info payload (read-only)."""
    now = _now() if now is None else int(now)
    cyc = current_cycle(data, now)
    if not cyc:
        return None
    row = select_event_row(data, cyc["start"])
    if not row:
        return None
    s = _peek(data, cyc) or {}
    buy = [{"id": _int(k), "count": _int(v)}
           for k, v in sorted((s.get("buy_info") or {}).items(), key=lambda kv: _int(kv[0]))
           if _int(v) > 0]
    return {
        "base": {"id": cyc["activity_id"], "serial_no": cyc["serial_no"],
                 "cur_stage_idx": cyc["stage_idx"], "stage_ts": cyc["stage_ts"]},
        "buy_info": buy,
        "table_id": _int(row.get("table_id")),
    }


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Login push: notify_spar_leak_info while the event is in preview/active/redeem."""
    now = _now() if now is None else int(now)
    payload = leak_info_payload(state.data, now)
    if not payload:
        return []
    return [("notify_spar_leak_info", payload)]


def _expire_cycle(st, s: dict, now: int) -> tuple[dict, list, list]:
    """Mark the saved cycle END and convert leftover currency 610601 with the
    cycle's event_expired_item_exchange.  Caller holds st.lock; saves state."""
    info = {"expired": None, "table_id": _int(s.get("table_id")), "stage": 4}
    cur = _int((config().get("rules") or {}).get("currency_item"), 610601)
    left = st.item_count(str(cur))
    row = _event_row_by_table(_int(s.get("table_id")))
    pairs = (row or {}).get("expired_exchange") or []
    res_add: list = []
    bag_add: list = []
    if left > 0 and pairs and len(pairs[0]) >= 2:
        item_id, per = _int(pairs[0][0]), _int(pairs[0][1])
        if item_id > 0 and per > 0:
            got = left * per
            st.add_item(str(cur), -left)
            _out, res_add, bag_add = experts._grant_pairs(
                st, [[item_id, got]], "fire_crystal_leak_expire")
            info["expired"] = {"from": cur, "leftover": left,
                               "item": item_id, "count": got}
    s["stage_idx"] = 4
    s["expired_exchange"] = info["expired"]
    st.save()
    return info, res_add, bag_add


def _publish_expire(srv, conn, info: dict, res_add: list, bag_add: list) -> None:
    exp = info.get("expired")
    if exp:
        push(srv, conn, "notify_backpack_update",
             {"type": "del", "data": [{"id": exp["from"], "count": exp["leftover"]}]})
        if res_add:
            push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
        if bag_add:
            push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def tick(srv, conn, now: int | None = None) -> bool:
    """Announce new cycles and stage changes (preview -> active -> redeem);
    entering the gap marks the state END silently (the client clock does too)
    and converts leftover event currency via event_expired_item_exchange."""
    st = srv.state
    now = _now() if now is None else int(now)
    cyc = current_cycle(st.data, now)
    s = st.data.get("fire_crystal_leak") if isinstance(st.data.get("fire_crystal_leak"), dict) else None
    if not cyc:
        if s is not None and _int(s.get("stage_idx")) != 4:
            with st.lock:
                prev_stage = _int(s.get("stage_idx"))
                info, res_add, bag_add = _expire_cycle(st, s, now)
                st.audit("fire_crystal_leak_stage", category="leak",
                         before={"stage": prev_stage, "serial_no": _int(s.get("serial_no"))},
                         after={"stage": 4, "serial_no": _int(s.get("serial_no"))},
                         detail={"activity_id": _int(config()["activity"].get("id")),
                                 "table_id": info["table_id"],
                                 "expired_exchange": info["expired"],
                                 "estimated_schedule": True})
                if info["expired"]:
                    st.audit("fire_crystal_leak_expire", category="leak",
                             before={"currency": info["expired"]["leftover"],
                                     "stage": prev_stage},
                             after={"item": info["expired"]["item"],
                                    "count": info["expired"]["count"], "stage": 4},
                             detail={"serial_no": _int(s.get("serial_no")),
                                     "table_id": info["table_id"],
                                     "expired_exchange": info["expired"]})
            _publish_expire(srv, conn, info, res_add, bag_add)
            return True
        return False
    if _peek(st.data, cyc) is not None and _int(s.get("stage_idx")) == cyc["stage_idx"]:
        return False
    old_exp = None
    payload = None
    with st.lock:
        s_old = st.data.get("fire_crystal_leak")
        if (isinstance(s_old, dict) and _peek(st.data, cyc) is None
                and _int(s_old.get("stage_idx")) != 4):
            old_info, old_res, old_bag = _expire_cycle(st, s_old, now)
            old_exp = (old_info, old_res, old_bag)
            if old_info["expired"]:
                st.audit("fire_crystal_leak_expire", category="leak",
                         before={"currency": old_info["expired"]["leftover"]},
                         after={"item": old_info["expired"]["item"],
                                "count": old_info["expired"]["count"]},
                         detail={"serial_no": _int(s_old.get("serial_no")),
                                 "table_id": old_info["table_id"],
                                 "expired_exchange": old_info["expired"]})
        s = ensure_cycle(st.data, cyc)
        prev_stage = _int(s.get("stage_idx"))
        s["stage_idx"] = cyc["stage_idx"]
        st.save()
        row = select_event_row(st.data, cyc["start"]) or {}
        st.audit("fire_crystal_leak_stage", category="leak",
                 before={"stage": prev_stage, "serial_no": cyc["serial_no"]},
                 after={"stage": cyc["stage_idx"], "serial_no": cyc["serial_no"]},
                 detail={"activity_id": cyc["activity_id"], "stage_ts": cyc["stage_ts"],
                         "table_id": _int(row.get("table_id")),
                         "estimated_schedule": True})
        payload = leak_info_payload(st.data, now)
    if old_exp:
        _publish_expire(srv, conn, *old_exp)
    if payload:
        push(srv, conn, "notify_spar_leak_info", payload)
    return True


# ---------------------------------------------------------------------------
# radar hook: event currency for completed FireCrystalLeak intel events
# ---------------------------------------------------------------------------

def additional_rewards(data: dict, event_id: int, now: int | None = None) -> list[list[int]]:
    """event_additional_rewards (610601 x1) when the intel event is a type-11
    FireCrystalLeak event; [] otherwise."""
    now = _now() if now is None else int(now)
    try:
        import radar
        row = (radar.config().get("events") or {}).get(str(int(event_id))) or {}
    except Exception:  # noqa: BLE001
        return []
    if _int(row.get("type")) != _int((config().get("rules") or {}).get("leak_event_type"), 11):
        return []
    sel = select_event_row(data, now)
    if not sel:
        return []
    return [[_int(a), _int(b)] for a, b in (sel.get("additional_rewards") or [])]


# ---------------------------------------------------------------------------
# handler: req_spar_leak_buy
# ---------------------------------------------------------------------------

def h_req_spar_leak_buy(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_leak_buy")
        return orig(srv, conn, req) if orig is not None else ok()
    req = req or {}
    now = _now()
    cyc = current_cycle(st.data, now)
    aid = _int(req.get("activity_id"))
    index = _int(req.get("index"))
    cnt = _int(req.get("count"), 1)
    if (not cyc or cyc["stage_idx"] not in (2, 3)
            or aid != _int((config().get("rules") or {}).get("activity_id"), 2705001)):
        return ok(code=E_LOCKED)
    tid, table = store_table(st.data, start=cyc["start"])
    scfg = (table or {}).get(str(index))
    if not isinstance(scfg, dict) or cnt <= 0:
        return ok(code=E_COND)
    price = _int(scfg.get("price"))
    limit = _int(scfg.get("limit"))
    cur = _int(scfg.get("currency"), 610601)
    item = scfg.get("item") or [0, 0]
    item_id, item_cnt = _int(item[0]), _int(item[1])
    with st.lock:
        s = ensure_cycle(st.data, cyc)
        if _int(s.get("table_id")) != _int(tid):
            s["table_id"] = _int(tid)
        bought = _int((s.get("buy_info") or {}).get(str(index)))
        if limit > 0 and bought + cnt > limit:
            return ok(code=E_NOT_ENOUGH)
        need = price * cnt
        if st.item_count(str(cur)) < need:
            return ok(code=E_ITEM)
        st.add_item(str(cur), -need)
        out, res_add, bag_add = experts._grant_pairs(
            st, [[item_id, item_cnt * cnt]], "fire_crystal_leak_buy")
        s["buy_info"][str(index)] = bought + cnt
        st.save()
        st.audit("fire_crystal_leak_buy", category="leak",
                 before={"index": index, "count": bought},
                 after={"index": index, "count": bought + cnt},
                 detail={"activity_id": aid, "serial_no": cyc["serial_no"],
                         "stage": cyc["stage_idx"], "table_id": _int(tid),
                         "currency": cur, "cost": need, "rewards": out})
        new_count = bought + cnt
    push(srv, conn, "notify_backpack_update",
         {"type": "del", "data": [{"id": cur, "count": need}]})
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})
    return ok()


def install():
    features.HANDLERS["req_spar_leak_buy"] = h_req_spar_leak_buy


install()
