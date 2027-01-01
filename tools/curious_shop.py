"""Curious Shop (activity 2702009, activity_type 2702, ValueExchange family).

The Duck Market / Wander Theater coin shop: spends 620295 Duck Coins on the
goods in good_value groups 5001..5008.  Config evidence and schedule details
live in tools/curious_shop_config.json (tools/gen_curious_shop_config.py):

  * activity_prefab[2702009]: type 2702, duckmarket_ui_41, ending reminder
    item 620295, ending_reminder_seconds [43200], prefab default duration
    [604800,0] = 7 days.
  * good_value_conf: 8 versions groups 5001..5008 (open_time / sever_time
    effective days 1, 50, 70, 113, 155, 225, 323, 449), all currency 620295,
    mail 10376, item_exchange [100001, 1].
  * good_value: 127 goods rows (table 1 only, no free exchange table 2 or
    daily box table 3), limit_type 1 daily 8 rows / limit_type 0 event 119.
  * Schedule (estimated, paired with Duck Market 2953001): 28-day cycle
    anchored to server open UTC midnight, offset 8 days, active 7 days
    (server days 9..15; one extra day after Duck Market's 6 days, matching
    7-day prefab default duration); eligibility Furnace >= 6 and server day
    >= 8.
  * Protocol: req_value_exchange_exchange 10801 {id, idx, count} -> {code};
    req_value_exchange_free_exchange 10802 {id, idx} -> {code} (no table 2
    rows for 2702009 -> 3503); notify_value_exchange_init 10826 {ve_info:
    {id, preview_ts, start_ts, end_ts, exchange_data, version,
    is_free_exchange}}.
  * Errors: 8701 exchange_num_over (count exceeds remaining limit), 51
    item_not_enough (insufficient 620295), 3503 generic (closed, unknown
    idx/version, count <= 0, wrong id).
  * Expiry: when the 7-day window closes leftover 620295 is removed and
    mailed as item 100001 x leftover (item_exchange [100001, 1], 1:1) via
    mail template 10376 (life 1209600, subType 376); also runs on ticks
    without shop state if the player still holds coins after the window.

State data["curious_shop"]:
  {id, cycle_start, start_ts, end_ts, preview_ts, serial_no, version,
   exchange_data{goods_idx: count}, is_free_exchange, day_key, claims,
   history, archived, conversion_mail_id, converted_amount,
   converted_currency, pending_mail_cover, created_ts, updated_ts}

Handlers chain with frozen_exchange.py (2702003): requests for id 2702003 or
legacy (non-natural) accounts are delegated to the saved previous handler;
this module only answers id 2702009 on natural accounts.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import event_force
import experts
import features
import frozen_exchange  # noqa: F401  (installs the 2702003 handler we chain to)
from features import ok, push

STATE_KEY = "curious_shop"
ACTIVITY_ID = 2702009
CURRENCY = 620295
E_COND = 3503
E_ITEM = 51
E_NUM_OVER = 8701
REQ_NAMES = ("req_value_exchange_exchange", "req_value_exchange_free_exchange")
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_GOODS_BY_GROUP: dict[int, list[dict]] | None = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "curious_shop_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[curious_shop] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "activity": {}, "system": {},
                    "versions": [], "goods": [], "errors": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _sched() -> dict:
    return config().get("schedule") or {}


def _sys() -> dict:
    return config().get("system") or {}


def _versions() -> list[dict]:
    return config().get("versions") or []


def _goods_for_group(group: int) -> list[dict]:
    global _GOODS_BY_GROUP
    if _GOODS_BY_GROUP is None:
        by: dict[int, list[dict]] = {}
        for g in config().get("goods") or []:
            by.setdefault(_int(g.get("group")), []).append(g)
        for rows in by.values():
            rows.sort(key=lambda r: (_int(r.get("order")), _int(r.get("idx"))))
        _GOODS_BY_GROUP = by
    return _GOODS_BY_GROUP.get(int(group), [])


def _goods_row(version: int, idx: int, table: int = 1) -> dict | None:
    for g in _goods_for_group(int(version)):
        if _int(g.get("idx")) == int(idx) and _int(g.get("table"), 1) == int(table):
            return g
    return None


def _version_for_day(day: int) -> dict:
    rows = sorted(_versions(), key=lambda v: (_int(v.get("effective_day")), _int(v.get("group"))))
    if not rows:
        return {"group": 5001, "effective_day": 1, "currency": CURRENCY}
    pick = None
    for v in rows:
        if _int(v.get("effective_day")) <= int(day):
            pick = v
    return pick or rows[0]


def _version_for_data(data: dict, now: int | None = None) -> int:
    now = _now() if now is None else int(now)
    return _int(_version_for_day(server_day(data, now)).get("group"), 5001)


def _furnace_level(data: dict) -> int:
    b = ((data or {}).get("buildings") or {}).get("301")
    return _int((b or {}).get("lv")) if isinstance(b, dict) else 0


def _open_mid(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def server_day(data: dict, now: int | None = None) -> int:
    now = _now() if now is None else int(now)
    anchor = _open_mid(data, now)
    return max(1, (int(now) - anchor) // 86400 + 1)


def _utc_day_str(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def cycle_for(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle, shop active 7 days from +8d (server days 9..15),
    paired with Duck Market 2953001 (active server days 9..14)."""
    now = _now() if now is None else int(now)
    sched = _sched()
    if event_force.enabled(data):
        w = event_force.window(data, now)
        return {"cycle_index": 0, "cycle_start": w["start_ts"],
                "start_ts": w["start_ts"], "end_ts": w["end_ts"],
                "preview_ts": w["start_ts"], "open": True, "serial_no": 1}
    cyc_sec = max(86400, _int(sched.get("cycle_days"), 28) * 86400)
    off = max(0, _int(sched.get("offset_days"), 8)) * 86400
    act = max(86400, _int(sched.get("active_days"), 7) * 86400)
    anchor = _open_mid(data, now)
    first_start = anchor + off
    idx = (int(now) - first_start) // cyc_sec
    start = first_start + idx * cyc_sec
    end = start + act
    return {
        "cycle_index": int(idx),
        "cycle_start": int(start),
        "start_ts": int(start),
        "end_ts": int(end),
        "preview_ts": int(start),
        "open": bool(start <= int(now) < end),
        "serial_no": int(idx + 1),
    }


def eligible(data: dict, now: int | None = None) -> bool:
    if not _natural(data):
        return False
    if event_force.enabled(data):
        return True
    now = _now() if now is None else int(now)
    sched = _sched()
    return (_furnace_level(data) >= _int(sched.get("furnace_min"), 6)
            and server_day(data, now) >= _int(sched.get("min_server_day"), 8))


def active_now(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return eligible(data, now) and cycle_for(data, now)["open"]


def _last_ended_window_start(data: dict, now: int) -> int | None:
    sched = _sched()
    cyc_sec = max(86400, _int(sched.get("cycle_days"), 28) * 86400)
    off = max(0, _int(sched.get("offset_days"), 8)) * 86400
    act = max(86400, _int(sched.get("active_days"), 7) * 86400)
    first_start = _open_mid(data, now) + off
    if int(now) < first_start + act:
        return None
    idx = (int(now) - first_start) // cyc_sec
    start = first_start + idx * cyc_sec
    if int(now) < start + act:
        return None
    return int(start)


# ---------------------------------------------------------------------------
# state / payloads
# ---------------------------------------------------------------------------

def _new_state(data: dict, cyc: dict, now: int) -> dict:
    version = _version_for_data(data, now)
    return {
        "id": ACTIVITY_ID,
        "cycle_start": int(cyc["cycle_start"]),
        "start_ts": int(cyc["start_ts"]),
        "end_ts": int(cyc["end_ts"]),
        "preview_ts": int(cyc.get("preview_ts", cyc["start_ts"])),
        "serial_no": int(cyc["serial_no"]),
        "version": version,
        "exchange_data": {},
        "is_free_exchange": False,
        "day_key": _utc_day_str(now),
        "claims": [],
        "history": [],
        "archived": False,
        "conversion_mail_id": 0,
        "converted_amount": 0,
        "converted_currency": 0,
        "pending_mail_cover": None,
        "created_ts": int(now),
        "updated_ts": int(now),
    }


def _state(data: dict) -> dict | None:
    s = data.get(STATE_KEY)
    return s if isinstance(s, dict) else None


def _summary(s: dict) -> dict:
    return {
        "cycle_start": _int(s.get("cycle_start")),
        "serial_no": _int(s.get("serial_no")),
        "version": _int(s.get("version")),
        "exchange_data": {str(k): _int(v) for k, v in (s.get("exchange_data") or {}).items() if _int(v) > 0},
        "is_free_exchange": bool(s.get("is_free_exchange")),
        "conversion_mail_id": _int(s.get("conversion_mail_id")),
        "converted_amount": _int(s.get("converted_amount")),
        "converted_currency": _int(s.get("converted_currency")),
        "archived_ts": _int(s.get("updated_ts")),
    }


def _normalize_state(s: dict) -> bool:
    changed = False
    defaults = {
        "id": ACTIVITY_ID, "cycle_start": 0, "start_ts": 0, "end_ts": 0,
        "preview_ts": 0, "serial_no": 1, "version": 5001, "exchange_data": {},
        "is_free_exchange": False, "day_key": "", "claims": [], "history": [],
        "archived": False, "conversion_mail_id": 0, "converted_amount": 0,
        "converted_currency": 0, "created_ts": 0, "updated_ts": 0,
    }
    for k, v in defaults.items():
        if k not in s:
            s[k] = copy.deepcopy(v)
            changed = True
    if not isinstance(s.get("exchange_data"), dict):
        s["exchange_data"] = {}
        changed = True
    for k in ("claims", "history"):
        if not isinstance(s.get(k), list):
            s[k] = []
            changed = True
    return changed


def _reset_daily_limits(s: dict) -> bool:
    changed = False
    ex = s.get("exchange_data") or {}
    for g in _goods_for_group(_int(s.get("version"), 5001)):
        if _int(g.get("limit_type")) == 1:
            key = str(_int(g.get("idx")))
            if key in ex:
                ex.pop(key, None)
                changed = True
    return changed


def _ve_info_payload(s: dict) -> dict:
    ex = []
    for k, v in sorted((s.get("exchange_data") or {}).items(), key=lambda kv: _int(kv[0])):
        if _int(v) > 0:
            ex.append({"k": _int(k), "v": _int(v)})
    return {
        "id": ACTIVITY_ID,
        "preview_ts": _int(s.get("preview_ts"), _int(s.get("start_ts"))),
        "start_ts": _int(s.get("start_ts")),
        "end_ts": _int(s.get("end_ts")),
        "exchange_data": ex,
        "version": _int(s.get("version"), 5001),
        "is_free_exchange": bool(s.get("is_free_exchange")),
    }


def _sync_locked(st, now: int) -> tuple[dict, bool, list[str]]:
    data = st.data
    cyc = cycle_for(data, now)
    s = _state(data)
    events: list[str] = []
    changed = False
    expected_version = _version_for_data(data, now)
    if not isinstance(s, dict):
        s = _new_state(data, cyc, now)
        data[STATE_KEY] = s
        return s, True, ["full"]
    if _normalize_state(s):
        changed = True
    if s.get("archived") or _int(s.get("cycle_start")) != int(cyc["cycle_start"]) \
            or _int(s.get("id")) != ACTIVITY_ID:
        old = _summary(s)
        hist = list(s.get("history") or [])
        if not hist or _int(hist[-1].get("cycle_start")) != old["cycle_start"]:
            hist.append(old)
        pending_cover = None
        # stale leftover currency from the previous cycle is converted now
        if st.item_count(CURRENCY) > 0:
            mail = _convert_leftover_locked(
                st, now, _int(s.get("cycle_start")) or (int(cyc["cycle_start"]) - 28 * 86400),
                "shop_new_cycle")
            if mail:
                pending_cover = _mail_cover(mail)
        new_s = _new_state(data, cyc, now)
        new_s["history"] = hist[-7:]
        new_s["pending_mail_cover"] = pending_cover
        data[STATE_KEY] = new_s
        return new_s, True, ["full"]
    if _int(s.get("version"), 5001) != expected_version:
        # version changed mid-cycle (e.g. day 70 group 5002 -> 5003):
        # counters for the old version's goods are reset for the new version
        s["version"] = expected_version
        s["exchange_data"] = {}
        s["is_free_exchange"] = False
        events.append("full")
        st.audit("curious_shop_version_change", category="event",
                 after={"version": expected_version, "cycle_start": _int(s.get("cycle_start"))},
                 detail={"act_id": ACTIVITY_ID, "server_day": server_day(data, now)})
        changed = True
    if _int(s.get("end_ts")) != int(cyc["end_ts"]):
        s["end_ts"] = int(cyc["end_ts"])
        changed = True
    today = _utc_day_str(now)
    if s.get("day_key") != today:
        s["day_key"] = today
        if _reset_daily_limits(s):
            changed = True
        events.append("day")
    if changed:
        s["updated_ts"] = int(now)
    return s, changed, events


def _readonly_ve_info(state, now: int) -> dict:
    data = state.data if hasattr(state, "data") else state
    cyc = cycle_for(data, now)
    s = _state(data)
    if not isinstance(s, dict) or s.get("archived") \
            or _int(s.get("cycle_start")) != int(cyc["cycle_start"]):
        return _ve_info_payload(_new_state(data, cyc, now))
    view = copy.deepcopy(s)
    _normalize_state(view)
    ver = _version_for_data(data, now)
    if _int(view.get("version"), 5001) != ver:
        view["version"] = ver
        view["exchange_data"] = {}
        view["is_free_exchange"] = False
    if view.get("day_key") != _utc_day_str(now):
        view["day_key"] = _utc_day_str(now)
        _reset_daily_limits(view)
    return _ve_info_payload(view)


# ---------------------------------------------------------------------------
# mail / conversion
# ---------------------------------------------------------------------------

def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, title: str, content: str,
                        rewards: list[dict], deadline: int, extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": 0,
        "title": str(title), "content": str(content),
        "ts": int(now), "read": False, "collected": False,
        "rewards": copy.deepcopy(rewards or []),
        "deadline": int(deadline),
    }
    if extra:
        mail.update(copy.deepcopy(extra))
    mb["mails"].append(mail)
    return mail


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts", _now())),
        "first_type": _int(m.get("type", 1)),
        "second_type": _int(m.get("second_type", 0) or 0),
        "attach_statue": 1 if m.get("rewards") else 0,
        "param": b"", "deadline": _int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0, "attach_deadline": 0,
        "mailid_new": "",
    }


def _convert_leftover_locked(st, now: int, cycle_start: int, reason: str) -> dict | None:
    have = _int(st.item_count(CURRENCY))
    if have <= 0:
        return None
    sysc = _sys()
    ex = sysc.get("item_exchange") or [100001, 1]
    item_id = _int(ex[0] if len(ex) > 0 else 100001, 100001)
    rate = _int(ex[1] if len(ex) > 1 else 1, 1)
    amount = have * max(1, rate)
    mail_id = _int(sysc.get("mail_id"), 10376)
    life = _int(sysc.get("mail_life"), 1209600)
    st.add_item(CURRENCY, -have)
    rewards = [{"id": item_id, "count": amount}]
    mail = _append_mail_locked(
        st.data, now, "Curious Shop Leftover Conversion",
        "Unused Duck Coins from the Curious Shop were converted into items after the shop closed.",
        rewards, int(now) + max(86400, life),
        {"curious_shop_conversion": True,
         "mail_template_id": mail_id,
         "converted_currency": CURRENCY,
         "converted_count": have,
         "converted_cycle_start": int(cycle_start),
         "conversion_reason": reason})
    st.audit("curious_shop_convert_mail", category="event",
             before={"currency": CURRENCY, "item_count": have},
             after={"currency": CURRENCY, "item_count": 0,
                    "mail_id": _int(mail.get("id")), "rewards": rewards},
             detail={"act_id": ACTIVITY_ID, "mail_template_id": mail_id,
                     "rate": [item_id, max(1, rate)], "cycle_start": int(cycle_start),
                     "reason": reason, "ledger_reason": "curious_shop_convert"})
    return mail


# ---------------------------------------------------------------------------
# grant / emit / legacy / run
# ---------------------------------------------------------------------------

def _grant(st, pairs, reason: str, pushes) -> tuple[list[dict], list, list]:
    out_kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out_kv, res_add, bag_add


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[curious_shop push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    now = _now()
    if not active_now(data, now):
        return ok(code=E_COND)
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        s, synced, events = _sync_locked(st, now)
        if "full" in events:
            pushes.append(("notify_value_exchange_init", {"ve_info": _ve_info_payload(s)}))
        cover = s.pop("pending_mail_cover", None)
        if cover:
            pushes.append(("notify_new_mail_syn", {"mail_cover_info": cover}))
            synced = True
        resp, mutated, extra = fn(st, s, now, req, pushes)
        if extra:
            pushes.extend(extra)
        if synced or mutated:
            s["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _exchange_fn(st, s, now, req, pushes):
    count = _int(req.get("count"), 0)
    idx = _int(req.get("idx"))
    if count <= 0:
        return ok(code=E_COND), False, []
    version = _int(s.get("version"), 5001)
    row = _goods_row(version, idx, 1)
    if row is None:
        return ok(code=E_COND), False, []
    ex = s.setdefault("exchange_data", {})
    key = str(idx)
    used = _int(ex.get(key), 0)
    limit = _int(row.get("limit_num"), 0)
    remain = limit - used
    if remain <= 0 or count > remain:
        return ok(code=E_NUM_OVER), False, []
    currency = _int(row.get("currency"), CURRENCY)
    price = _int(row.get("price"), 0)
    cost = price * count
    have = _int(st.item_count(currency))
    if have < cost:
        return ok(code=E_ITEM), False, []
    before = {"idx": idx, "version": version, "exchange_times": used,
              "currency": currency, "item_count": have,
              "is_free_exchange": bool(s.get("is_free_exchange"))}
    if cost > 0:
        st.add_item(currency, -cost)
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": currency, "count": cost}]}))
    item_id = _int(row.get("item_id"))
    item_num = _int(row.get("item_num"), 1)
    total_item = item_num * count
    out_kv, res_add, bag_add = _grant(
        st, [[item_id, total_item]], "curious_shop_buy", pushes)
    ex[key] = used + count
    claims = s.setdefault("claims", [])
    claims.append({"type": "exchange", "idx": idx, "count": count,
                   "version": version, "currency": currency, "cost": cost,
                   "item_id": item_id, "item_num": item_num,
                   "total_item": total_item, "ts": int(now)})
    del claims[:-200]
    st.audit("curious_shop_buy", category="event", before=before,
             after={"idx": idx, "exchange_times": used + count,
                    "currency": currency, "item_count": st.item_count(currency),
                    "version": version},
             detail={"act_id": ACTIVITY_ID, "version": version, "idx": idx,
                     "count": count, "currency": currency, "price": price,
                     "cost": cost, "item_id": item_id, "item_num": item_num,
                     "total_item": total_item, "rewards": out_kv,
                     "res_add": res_add, "bag_add": bag_add,
                     "limit_num": limit, "limit_type": _int(row.get("limit_type")),
                     "ledger_reason": "curious_shop_buy"})
    return ok(code=0), True, []


@features.handler("req_value_exchange_exchange")
def h_exchange(srv, conn, req):
    data = srv.state.data
    req = req or {}
    if _natural(data) and _int(req.get("id")) == ACTIVITY_ID:
        return _run(srv, conn, "req_value_exchange_exchange", req, _exchange_fn)
    prev = _PREV.get("req_value_exchange_exchange")
    return prev(srv, conn, req) if prev else ok(code=E_COND)


@features.handler("req_value_exchange_free_exchange")
def h_free_exchange(srv, conn, req):
    data = srv.state.data
    req = req or {}
    if _natural(data) and _int(req.get("id")) == ACTIVITY_ID:
        # good_value has table 1 only for 2702009: no free diamond exchange row
        if not active_now(data, _now()):
            return ok(code=E_COND)
        return ok(code=E_COND)
    prev = _PREV.get("req_value_exchange_free_exchange")
    return prev(srv, conn, req) if prev else ok(code=E_COND)


# ---------------------------------------------------------------------------
# login init / tick
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_value_exchange_init while natural + eligible + active
    7-day shop window (server days 9..15 of each 28-day cycle)."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    if not active_now(data, now):
        return []
    return [("notify_value_exchange_init",
             {"ve_info": _readonly_ve_info(state, now)})]


def _archive_state_locked(st, s: dict, now: int, mail: dict | None, reason: str) -> None:
    s["archived"] = True
    s["updated_ts"] = int(now)
    if mail:
        s["conversion_mail_id"] = _int(mail.get("id"))
        s["converted_amount"] = _int((mail.get("rewards") or [{}])[0].get("count"))
        s["converted_currency"] = _int(mail.get("converted_currency"))
    s["history"] = (s.get("history") or [])[-7:] + [_summary(s)]
    st.audit("curious_shop_expire", category="event",
             before={"archived": False, "version": _int(s.get("version"))},
             after={"archived": True, "conversion_mail_id": _int(s.get("conversion_mail_id")),
                    "converted_amount": _int(s.get("converted_amount")),
                    "converted_currency": _int(s.get("converted_currency"))},
             detail={"act_id": ACTIVITY_ID, "cycle_start": _int(s.get("cycle_start")),
                     "version": _int(s.get("version")),
                     "exchange_data": dict(s.get("exchange_data") or {}),
                     "conversion_mail_id": _int(s.get("conversion_mail_id")),
                     "reason": reason})


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    with st.lock:
        s = _state(data)
        if active_now(data, now):
            s, synced, events = _sync_locked(st, now)
            if "full" in events:
                pushes.append(("notify_value_exchange_init", {"ve_info": _ve_info_payload(s)}))
            cover = s.pop("pending_mail_cover", None)
            if cover:
                pushes.append(("notify_new_mail_syn", {"mail_cover_info": cover}))
                synced = True
            if synced:
                st.save()
                changed = True
        else:
            handled = False
            if isinstance(s, dict) and not s.get("archived") \
                    and int(now) >= _int(s.get("end_ts"), 0) > 0:
                mail = _convert_leftover_locked(
                    st, now, _int(s.get("cycle_start")), "shop_expire")
                _archive_state_locked(st, s, now, mail, "shop_expire")
                st.save()
                if mail:
                    pushes.append(("notify_new_mail_syn",
                                   {"mail_cover_info": _mail_cover(mail)}))
                changed = True
                handled = True
            if not handled and eligible(data, now):
                # player never opened the shop state: still convert leftover at close
                ended_start = _last_ended_window_start(data, now)
                if ended_start is not None and st.item_count(CURRENCY) > 0:
                    mail = _convert_leftover_locked(
                        st, now, ended_start, "shop_expire_no_state")
                    if mail:
                        st.save()
                        pushes.append(("notify_new_mail_syn",
                                       {"mail_cover_info": _mail_cover(mail)}))
                        st.audit("curious_shop_expire", category="event",
                                 after={"archived": True,
                                        "conversion_mail_id": _int(mail.get("id"))},
                                 detail={"act_id": ACTIVITY_ID,
                                         "cycle_start": int(ended_start),
                                         "version": _version_for_day(server_day(data, now))["group"],
                                         "conversion_mail_id": _int(mail.get("id")),
                                         "reason": "shop_expire_no_state"})
                        changed = True
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed
