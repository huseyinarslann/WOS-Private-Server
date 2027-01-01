"""Infinite Box activity (activity_id 2510001, activity_type 2510).

Config: tools/infinite_box_config.json (tools/gen_infinite_box_config.py) from
client v1.35.46 Lua configs:
  * activity_prefab[2510001]: activity_name "infinite_box_01", type 2510,
    duration [172800, 0] = 48h.
  * infinite_box_main: 18 rows = 6 server-day condition groups x 3 Furnace
    bands (StoveLevelRange [25,min,max] = 0-21 / 22-29 / 30+):
      server days 1-69   (OpenServerDayRange [23,1,69])        -> [1,2] / [3,4] / [5,6]
      server days 70-154 ([91,70,154])                          -> [1,2] / [3,4] / [7,8]
      server days 155-224 (BattleFieldDayRange [24,155,224])    -> [1,2] / [3,4] / [9,10]
      server days 225-322 ([24,225,322])                        -> [1,2] / [3,4] / [11,12]
      server days 323-490 ([24,323,490])                        -> [1,2] / [3,4] / [13,14]
      server days 491+ (BuildMeta default [24,491,999999])      -> [1,2] / [3,4] / [15,16]
    BattleFieldDay equals the server open day with utc_offset=0.
  * infinite_box_gift: 16 reward groups x 31 orders = 496 rows.  Every group
    follows the same free/paid pattern FPFFPFFP...: 21 free gifts
    (recharge_idx 0) and 10 paid gifts (recharge_idx 4800000..4800159) at
    orders 2,5,8,11,14,17,20,23,26,29.  Each gift row carries its real
    [item, count] reward list; group pairs differ (e.g. group 1 vs 2 paid
    rewards 500220 vs 500240) so choosing the reward group matters.
  * infinite_box_recharge: 160 recharge_idx -> payment_id rows (empty rows use
    BuildMeta default payment_id 109999).
  * game_proto_errcode: 9901 conf_not_exist, 9902 not_free_reward,
    9903 recharge_id_not_match, 9904 already_buy, 9905 group_not_exist,
    9906 cur_order_cannot_change.

Schedule (ESTIMATED; activity_prefab only gives the 48h duration):
  every 28 days anchored to server open UTC midnight; active window =
  cycle_start + 2 days .. +4 days (48h, server days 3-4 of each cycle);
  serial_no = cycle index + 1.

State data["infinite_box"]: id, cycle_start, start_ts, end_ts, serial_no,
cur_order (1..32), reward_group, reward_group_arr (locked at cycle start),
buy_gift_mark {order: True} for paid purchases only, claims[] log, history[]
(last 12 previous cycles), created_ts/updated_ts.

Mechanics:
  * req_infinite_box_change_group {id, group}: group must be in
    reward_group_arr (9905); allowed only while cur_order == 1 and no paid
    purchase (9906); updates selected reward_group and pushes updated
    notify_infinite_box_info.
  * req_infinite_box_get_reward {id}: claims the current order only when its
    gift row has recharge_idx == 0 (free); paid current order -> 9902 and no
    mutation; missing config row -> 9901.  Grants the real gift_reward list
    through experts._grant_pairs (resources + ledger reason
    infinite_box_get_reward, other items to backpack), advances cur_order,
    records claims[], audits infinite_box_get_reward and pushes
    notify_infinite_box_info + notify_resource_update/notify_backpack_update.
  * Paid orders require the real-money payment flow (infinite_box_recharge
    payment_id) which has no client game protocol / payment provider in this
    server.  Internal helper apply_paid_order(st, recharge_idx) validates the
    current paid order against the recharge table, grants the paid gift
    (reason infinite_box_recharge_success), records buy_gift_mark and
    advances cur_order for a future payment integration; it is not registered
    as a client request and never grants a paid gift from client input.
  * init_pushes: natural + active window + matching condition row ->
    read-only notify_infinite_box_info preview (no state mutation).  Fresh
    Furnace-1 accounts outside the estimated window keep the 56-push baseline.
  * tick: when a persisted state from a previous cycle exists and a new
    active window opens, archives the old cycle in history, resets state and
    pushes notify_infinite_box_prepared once.
  * Closed window / wrong id -> 3503 with no state/audit mutation.  Legacy
    fixtures (no natural_start) delegate to the previous features_more
    handlers unchanged.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

ACTIVITY_ID = 2510001
ACTIVITY_TYPE = 2510
STATE_KEY = "infinite_box"
E_COND = 3503

REQ_NAMES = ("req_infinite_box_get_reward", "req_infinite_box_change_group")
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "infinite_box_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[infinite_box] config load failed: %r" % (e,), flush=True)
            _CFG = {"activity": {}, "schedule": {}, "main_conditions": [],
                    "gifts": {}, "recharge": {}, "errors": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return int(default)
        return int(float(v))
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _err(name: str, default: int = E_COND) -> int:
    return _int((config().get("errors") or {}).get(name), default)


def _open_mid(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def server_day(data: dict, now: int) -> int:
    """1-based server open day (UTC midnight anchor, utc_offset=0)."""
    anchor = _open_mid(data, now)
    return max(1, (int(now) - anchor) // 86400 + 1)


def furnace_lv(data: dict) -> int:
    b = ((data or {}).get("buildings") or {}).get("301")
    return _int(b.get("lv") if isinstance(b, dict) else 0, 1)


def cycle_for(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle anchored to server open UTC midnight; active
    window is cycle_start+2d .. +4d (48h), serial_no = cycle index + 1."""
    now = _now() if now is None else int(now)
    sched = config().get("schedule") or {}
    if event_force.enabled(data):
        w = event_force.window(data, now)
        return {"cycle_start": w["start_ts"], "start_ts": w["start_ts"],
                "end_ts": w["end_ts"], "serial_no": 1, "open": True}
    cyc_sec = max(86400, _int(sched.get("cycle_seconds"), 2419200))
    offset = max(0, _int(sched.get("open_offset_seconds"), 172800))
    dur = max(1, _int(sched.get("open_seconds"), 172800))
    anchor = _open_mid(data, now)
    elapsed = now - anchor
    if elapsed < 0:
        idx = -1
        cycle_start = anchor - cyc_sec
    else:
        idx = elapsed // cyc_sec
        cycle_start = anchor + idx * cyc_sec
    open_start = cycle_start + offset
    open_end = open_start + dur
    return {
        "cycle_start": int(cycle_start),
        "start_ts": int(open_start),
        "end_ts": int(open_end),
        "serial_no": int(idx + 1) if idx >= 0 else 0,
        "open": bool(elapsed >= 0 and open_start <= now < open_end),
    }


def _cond_ok(cond, day: int, furnace: int) -> bool:
    if not isinstance(cond, (list, tuple)) or len(cond) < 3:
        return False
    ctype, lo, hi = _int(cond[0]), _int(cond[1]), _int(cond[2])
    if ctype in (23, 24, 91):
        # OpenServerDayRange / BattleFieldDayRange / OpenServerDayMinBattleFieldDayMax
        # (BattleFieldDay and OpenServerDay share the UTC-midnight server day).
        val = int(day)
    elif ctype == 25:
        val = int(furnace)
    else:
        return False
    return lo <= val <= hi


def match_main_row(data: dict, now: int | None = None) -> dict | None:
    now = _now() if now is None else int(now)
    day = server_day(data, now)
    fv = furnace_lv(data)
    for row in config().get("main_conditions") or []:
        if (_cond_ok(row.get("server_condition"), day, fv)
                and _cond_ok(row.get("personal_condition"), day, fv)):
            return row
    return None


def groups_for(data: dict, now: int | None = None) -> list[int] | None:
    row = match_main_row(data, now)
    if not row:
        return None
    rg = row.get("reward_group") or []
    if not isinstance(rg, (list, tuple)) or len(rg) < 2:
        return None
    return [_int(rg[0]), _int(rg[1])]


def eligible(data: dict, now: int | None = None) -> bool:
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    return bool(cycle_for(data, now)["open"] and groups_for(data, now))


def _gift_row(reward_group: int, order: int) -> dict | None:
    rows = (config().get("gifts") or {}).get(str(int(reward_group))) or {}
    row = rows.get(str(int(order)))
    return row if isinstance(row, dict) else None


def _recharge_cfg(recharge_idx: int) -> dict | None:
    row = (config().get("recharge") or {}).get(str(int(recharge_idx)))
    return row if isinstance(row, dict) else None


def _new_state(data: dict, now: int, arr: list[int] | None = None,
               history: list | None = None) -> dict:
    cyc = cycle_for(data, now)
    if arr is None:
        arr = groups_for(data, now) or []
    arr = [_int(x) for x in arr]
    return {
        "id": ACTIVITY_ID,
        "cycle_start": int(cyc["cycle_start"]),
        "start_ts": int(cyc["start_ts"]),
        "end_ts": int(cyc["end_ts"]),
        "serial_no": int(cyc["serial_no"]),
        "cur_order": 1,
        "reward_group": int(arr[0]) if arr else 0,
        "reward_group_arr": arr,
        "buy_gift_mark": {},
        "claims": [],
        "history": list(history or [])[-12:],
        "created_ts": int(now),
        "updated_ts": int(now),
        "_prepared_serial": 0,
    }


def info_payload(s: dict) -> dict:
    marks = s.get("buy_gift_mark") or {}
    mark_list = []
    if isinstance(marks, dict):
        for k in sorted(marks, key=lambda x: _int(x)):
            if marks.get(k):
                mark_list.append({"id": _int(k), "value": True})
    return {
        "id": ACTIVITY_ID,
        "start_ts": _int(s.get("start_ts")),
        "end_ts": _int(s.get("end_ts")),
        "serial_no": _int(s.get("serial_no")),
        "cur_order": _int(s.get("cur_order"), 1),
        "reward_group": _int(s.get("reward_group")),
        "buy_gift_mark": mark_list,
        "reward_group_arr": [_int(x) for x in (s.get("reward_group_arr") or [])],
    }


def _cycle_summary(s: dict, now: int, archived: bool = True) -> dict:
    return {
        "id": ACTIVITY_ID,
        "serial_no": _int(s.get("serial_no")),
        "cycle_start": _int(s.get("cycle_start")),
        "start_ts": _int(s.get("start_ts")),
        "end_ts": _int(s.get("end_ts")),
        "cur_order": _int(s.get("cur_order"), 1),
        "reward_group": _int(s.get("reward_group")),
        "reward_group_arr": [_int(x) for x in (s.get("reward_group_arr") or [])],
        "paid_orders": sorted(_int(k) for k, v in (s.get("buy_gift_mark") or {}).items() if v),
        "claims": len(s.get("claims") or []),
        "archived_ts": int(now) if archived else 0,
    }


def _ensure_state_locked(st, now: int) -> tuple[dict | None, dict | None, bool]:
    data = st.data
    cyc = cycle_for(data, now)
    if not cyc["open"]:
        return None, cyc, False
    arr = groups_for(data, now)
    if not arr:
        return None, cyc, False
    s = data.get(STATE_KEY)
    changed = False
    if not isinstance(s, dict) or _int(s.get("cycle_start"), -1) != int(cyc["cycle_start"]):
        prev = s if isinstance(s, dict) else None
        history = []
        if prev:
            history = list(prev.get("history") or []) if isinstance(prev.get("history"), list) else []
            history.append(_cycle_summary(prev, now, archived=True))
            history = history[-12:]
        s = _new_state(data, now, arr, history)
        data[STATE_KEY] = s
        changed = True
        st.audit("infinite_box_cycle_start", category="event",
                 before=_cycle_summary(prev, now, archived=False) if prev else {},
                 after={"serial_no": s["serial_no"], "start_ts": s["start_ts"],
                        "end_ts": s["end_ts"], "reward_group": s["reward_group"],
                        "reward_group_arr": s["reward_group_arr"]},
                 detail={"cycle_start": s["cycle_start"],
                         "server_day": server_day(data, now),
                         "furnace_lv": furnace_lv(data),
                         "previous": _cycle_summary(prev, now) if prev else None})
        return s, cyc, changed
    # normalize persisted fields
    for k, v in (("buy_gift_mark", {}), ("claims", []), ("history", []),
                 ("reward_group_arr", arr), ("cur_order", 1),
                 ("reward_group", int(arr[0]) if arr else 0)):
        if k not in s or (isinstance(v, dict) and not isinstance(s.get(k), dict)) \
                or (isinstance(v, list) and not isinstance(s.get(k), list)):
            s[k] = v.copy() if isinstance(v, (dict, list)) else v
            changed = True
    for k, v in (("cycle_start", cyc["cycle_start"]), ("start_ts", cyc["start_ts"]),
                 ("end_ts", cyc["end_ts"]), ("serial_no", cyc["serial_no"]),
                 ("id", ACTIVITY_ID)):
        if _int(s.get(k)) != _int(v):
            s[k] = _int(v)
            changed = True
    return s, cyc, changed


def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok(code=E_COND)


def _emit(srv, conn, res: dict) -> None:
    for pname, payload in res.get("pushes") or []:
        push(srv, conn, pname, payload)
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update",
             {"type": "add", "data": res["res_add"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update",
             {"type": "add", "data": res["bag_add"]})


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    now = _now()
    data = st.data
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    cyc = cycle_for(data, now)
    arr = groups_for(data, now)
    if not cyc["open"] or not arr:
        return ok(code=E_COND)
    if not _id_ok(req or {}):
        return ok(code=E_COND)
    res = {"pushes": [], "res_add": [], "bag_add": []}
    with st.lock:
        s, cyc2, changed = _ensure_state_locked(st, now)
        if s is None:
            return ok(code=E_COND)
        resp, mutated = fn(st, s, cyc2, now, req or {}, res)
        if changed or mutated or res["res_add"] or res["bag_add"]:
            st.save()
    _emit(srv, conn, res)
    return resp


def _id_ok(req: dict) -> bool:
    rid = _int((req or {}).get("id"))
    return rid in (0, ACTIVITY_ID)


# ---------------------------------------------------------------------------
# client request handlers
# ---------------------------------------------------------------------------

@features.handler("req_infinite_box_get_reward")
def h_get_reward(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=E_COND), False
        cur = _int(s.get("cur_order"), 1)
        rg = _int(s.get("reward_group"))
        row = _gift_row(rg, cur)
        if row is None:
            return ok(code=_err("err_infinite_box_conf_not_exist", 9901)), False
        if not row.get("free"):
            return ok(code=_err("err_infinite_box_not_free_reward", 9902)), False
        marks = s.setdefault("buy_gift_mark", {})
        if marks.get(str(cur)):
            return ok(code=_err("err_infinite_box_already_buy", 9904)), False
        pairs = row.get("reward") or []
        out, res_add, bag_add = experts._grant_pairs(
            st, pairs, "infinite_box_get_reward")
        res["res_add"].extend(res_add or [])
        res["bag_add"].extend(bag_add or [])
        s["cur_order"] = cur + 1
        s["updated_ts"] = int(now)
        claim = {"order": cur, "reward_group": rg, "free": True,
                 "price": _int(row.get("price")), "rewards": out,
                 "ts": int(now)}
        claims = s.setdefault("claims", [])
        claims.append(claim)
        del claims[:-80]
        st.audit("infinite_box_get_reward", category="event",
                 before={"cur_order": cur, "reward_group": rg,
                         "serial_no": _int(s.get("serial_no"))},
                 after={"cur_order": cur + 1, "reward_group": rg,
                        "serial_no": _int(s.get("serial_no")),
                        "rewards": out},
                 detail={"activity_id": ACTIVITY_ID, "order": cur,
                         "cycle_start": _int(s.get("cycle_start")),
                         "serial_no": _int(s.get("serial_no")),
                         "reward_group": rg, "free": True,
                         "recharge_idx": 0, "price": _int(row.get("price")),
                         "rewards": out, "reward_pairs": pairs,
                         "res_add": res_add, "bag_add": bag_add})
        res["pushes"].append(("notify_infinite_box_info", {"info": info_payload(s)}))
        return ok(), True
    return _run(srv, conn, "req_infinite_box_get_reward", req, fn)


@features.handler("req_infinite_box_change_group")
def h_change_group(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=E_COND), False
        group = _int(req.get("group"))
        arr = [_int(x) for x in (s.get("reward_group_arr") or [])]
        if group not in arr:
            return ok(code=_err("err_infinite_box_group_not_exist", 9905)), False
        marks = s.get("buy_gift_mark") or {}
        has_paid = any(bool(v) for v in marks.values())
        if _int(s.get("cur_order"), 1) != 1 or has_paid:
            return ok(code=_err("err_infinite_box_cur_order_cannot_change", 9906)), False
        old = _int(s.get("reward_group"))
        if group == old:
            return ok(), False
        s["reward_group"] = group
        s["updated_ts"] = int(now)
        st.audit("infinite_box_change_group", category="event",
                 before={"reward_group": old, "cur_order": _int(s.get("cur_order"))},
                 after={"reward_group": group, "cur_order": _int(s.get("cur_order"))},
                 detail={"activity_id": ACTIVITY_ID, "serial_no": _int(s.get("serial_no")),
                         "cycle_start": _int(s.get("cycle_start")),
                         "reward_group_arr": arr, "group": group})
        res["pushes"].append(("notify_infinite_box_info", {"info": info_payload(s)}))
        return ok(), True
    return _run(srv, conn, "req_infinite_box_change_group", req, fn)


# ---------------------------------------------------------------------------
# internal paid-order fulfillment hook (future payment integration)
# ---------------------------------------------------------------------------

def apply_paid_order(st, recharge_idx: int, info_id: int = ACTIVITY_ID,
                     now: int | None = None) -> dict:
    """Server-side fulfillment for a real-money Infinite Box gift purchase.

    Not reachable from the client game protocol (no payment provider is wired
    yet).  Validates that the current order is a paid gift whose recharge_idx
    matches infinite_box_recharge, grants the configured paid gift_reward via
    experts._grant_pairs (resource ledger + backpack), records
    buy_gift_mark[order]=True, advances cur_order and audits
    infinite_box_recharge_success.  Durations/cycle are checked against the
    same active window.
    """
    now = _now() if now is None else int(now)
    data = st.data
    if not _natural(data):
        return {"code": E_COND, "reason": "legacy"}
    if _int(info_id) not in (0, ACTIVITY_ID):
        return {"code": E_COND, "reason": "bad_id"}
    with st.lock:
        cyc = cycle_for(data, now)
        arr = groups_for(data, now)
        if not cyc["open"] or not arr:
            return {"code": E_COND, "reason": "closed"}
        s, cyc, _ = _ensure_state_locked(st, now)
        if s is None:
            return {"code": E_COND, "reason": "closed"}
        cur = _int(s.get("cur_order"), 1)
        rg = _int(s.get("reward_group"))
        row = _gift_row(rg, cur)
        if row is None:
            return {"code": _err("err_infinite_box_conf_not_exist", 9901),
                    "reason": "conf_not_exist"}
        if row.get("free") or _int(row.get("recharge_idx")) != _int(recharge_idx):
            return {"code": _err("err_infinite_box_recharge_id_not_match", 9903),
                    "reason": "recharge_id_not_match", "order": cur,
                    "expected_recharge_idx": _int(row.get("recharge_idx"))}
        rc = _recharge_cfg(recharge_idx)
        if not rc or _int(rc.get("payment_id")) <= 0:
            return {"code": _err("err_infinite_box_recharge_id_not_match", 9903),
                    "reason": "unknown_recharge"}
        marks = s.setdefault("buy_gift_mark", {})
        if marks.get(str(cur)):
            return {"code": _err("err_infinite_box_already_buy", 9904),
                    "reason": "already_buy", "order": cur}
        pairs = row.get("reward") or []
        out, res_add, bag_add = experts._grant_pairs(
            st, pairs, "infinite_box_recharge_success")
        marks[str(cur)] = True
        s["cur_order"] = cur + 1
        s["updated_ts"] = int(now)
        claim = {"order": cur, "reward_group": rg, "free": False,
                 "price": _int(row.get("price")),
                 "recharge_idx": _int(recharge_idx),
                 "payment_id": _int(rc.get("payment_id")),
                 "rewards": out, "ts": int(now)}
        claims = s.setdefault("claims", [])
        claims.append(claim)
        del claims[:-80]
        st.audit("infinite_box_recharge_success", category="event",
                 before={"cur_order": cur, "reward_group": rg,
                         "buy_gift_mark": sorted(_int(k) for k, v in marks.items()
                                                 if v and k != str(cur))},
                 after={"cur_order": cur + 1, "reward_group": rg,
                        "buy_gift_mark": sorted(_int(k) for k, v in marks.items() if v),
                        "rewards": out},
                 detail={"activity_id": ACTIVITY_ID, "order": cur,
                         "cycle_start": _int(s.get("cycle_start")),
                         "serial_no": _int(s.get("serial_no")),
                         "reward_group": rg, "free": False,
                         "recharge_idx": _int(recharge_idx),
                         "payment_id": _int(rc.get("payment_id")),
                         "alliance_gift": _int(row.get("alliance_gift")),
                         "price": _int(row.get("price")),
                         "rewards": out, "reward_pairs": pairs,
                         "res_add": res_add, "bag_add": bag_add,
                         "payment_flow": "internal hook (no client protocol)"})
        st.save()
        info = info_payload(s)
    return {"code": 0, "order": cur, "reward_group": rg, "free": False,
            "recharge_idx": _int(recharge_idx),
            "payment_id": _int(rc.get("payment_id")),
            "rewards": out, "res_add": res_add, "bag_add": bag_add,
            "info": info}


# ---------------------------------------------------------------------------
# login init push / tick
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_infinite_box_info preview while natural + active
    window + matching condition row.  Does not create/mutate state."""
    data = state.data if hasattr(state, "data") else state
    if not _natural(data):
        return []
    now = _now() if now is None else int(now)
    cyc = cycle_for(data, now)
    if not cyc["open"]:
        return []
    arr = groups_for(data, now)
    if not arr:
        return []
    s = data.get(STATE_KEY)
    if isinstance(s, dict) and _int(s.get("cycle_start"), -1) == int(cyc["cycle_start"]):
        info = info_payload(s)
    else:
        info = info_payload(_new_state(data, now, arr))
    return [("notify_infinite_box_info", {"info": info})]


def tick(srv, conn, now: int | None = None) -> bool:
    """When a persisted state from an older cycle exists and a new active
    window opens, archive/reset and push notify_infinite_box_prepared once."""
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    cyc = cycle_for(data, now)
    if not cyc["open"] or not groups_for(data, now):
        return False
    s = data.get(STATE_KEY)
    if not isinstance(s, dict):
        return False
    if _int(s.get("cycle_start"), -1) == int(cyc["cycle_start"]):
        return False
    with st.lock:
        s, cyc2, changed = _ensure_state_locked(st, now)
        if s is None:
            return False
        if changed:
            s["_prepared_serial"] = _int(cyc2["serial_no"])
            st.save()
    push(srv, conn, "notify_infinite_box_prepared", {"info": info_payload(s)})
    return True
