"""Thanksgiving Seven Days / CommonSevenDays 7-day sign-in (activity_type 2905).

Config: tools/thanksgiving_sign_config.json
(tools/gen_thanksgiving_sign_config.py) from the real client configs:
  * activity_prefab[2905001..2905004] (7-day BuildMeta duration [604800,0]):
    2905001 Harvest Messages (Thanksgiving),
    2905002 Holiday Greetings,
    2905003 / 2905004 Colorful Greetings.
  * thanksgivingday_sign: 7 days for server_index 290500101..290500401
    (activity_id * 100 + 1), each day flat free reward_1 and paid reward_2
    pairs.  (292400101 belongs to GardenSign and stays in garden_activity.)
  * thanksgivingday_config: paid pass config (item_1/item_2/payment_id
    190099/stamp/condition/alliance_gift) with BuildMeta defaults.
  * CommonSevenDaysCtrl/Helper/Read: sign_days unlocks free reward_1 when
    day <= sign_days; has_pay unlocks paid reward_2; free_award_record /
    buy_award_record hold claimed days; last_sign_ts, serial_no, server_index.

Protocols:
  * req_thanksgiving_sign_get_reward 15601 {id, day} ->
    {code, received_mark[{day, receive_type[{k,v}]}]}.  Claims all unclaimed
    eligible types for that day (free; paid too when has_pay).  Reward types:
    1 free, 2 paid.
  * req_thanksgiving_sign_get_all_reward 15602 {id} ->
    {code, rewards[{id,count}], received_mark[...]}.  Claims every unclaimed
    eligible day 1..sign_days; 11825 reward_count_not_enough when none.
  * notify_thanksgiving_sign_info 15610 {info{id, start_ts, end_ts, serial_no,
    server_index, last_sign_ts, sign_days, free_award_record[],
    buy_award_record[], has_pay}}.
  * notify_thanksgiving_sign_purchase 15611 {id} is only sent by a real
    payment flow; no payment provider exists here so has_pay stays false for
    natural accounts and the paid track stays locked (verified with a state
    fixture only).
  * Errors: 11821 not_open, 11822 exceed_sign_day, 11823 already_get,
    11824 conf_not_exist, 11825 reward_count_not_enough, 11826 empty_reward,
    11827 repeat_purchase, 11828 buy_server_index_error.

Schedule (ESTIMATED, see config meta): client config has no calendar for the
seasonal sign-ins.  28-day cycle anchored to the natural account opening UTC
midnight; active cycle days 2..8 (offset 1 day, 7 days = prefab duration);
variant = cycle_index % 4 in order 2905001, 2905002, 2905003, 2905004
(112-day supercycle).  Day 1 of the event unlocks sign_days=1 and each 00:00
UTC adds one up to 7.  Fresh day-1 accounts stay at the day-1 baseline (event
starts on day 2).

State data["thanksgiving_sign"]:
  {current{id, server_index, start_ts, end_ts, serial_no, sign_days,
   last_sign_ts, day_key, free_award_record[], buy_award_record[], has_pay,
   claims[], created_ts, updated_ts, archived}, history[], updated_ts}.
  Audits: thanksgiving_sign_start/day/claim/claim_all/expire.  Rewards use
  experts._grant_pairs(..., "thanksgiving_sign_reward") (resource ledger +
  backpack) and add pushes.  init_pushes is read-only; tick creates/rolls the
  event, archives it at end and pushes info only on day rollover/new slot
  (login batch already carries info).  Legacy non-natural accounts keep the
  original handlers.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

_CFG = None
_REQ_NAMES = ("req_thanksgiving_sign_get_reward", "req_thanksgiving_sign_get_all_reward")
_ORIG = {n: features.HANDLERS.get(n) for n in _REQ_NAMES}
E_NOT_OPEN = 11821
E_EXCEED = 11822
E_ALREADY = 11823
E_CONF = 11824
E_COUNT = 11825
E_EMPTY = 11826


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "thanksgiving_sign_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[thanksgiving_sign] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "activities": {}, "item_names": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _utc_day(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def _anchor(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def _activity(aid: int) -> dict | None:
    a = (config().get("activities") or {}).get(str(int(aid)))
    return a if isinstance(a, dict) else None


def _day_cfg(aid: int, day: int) -> dict | None:
    act = _activity(aid)
    if not act:
        return None
    for d in act.get("days") or []:
        if _int(d.get("day")) == int(day):
            return d
    return None


def schedule(data: dict, now: int | None = None) -> dict:
    """Active 7-day sign-in slot for a natural account (estimated calendar)."""
    now = _now() if now is None else int(now)
    if not _natural(data):
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0, "cycle_index": 0,
                "cycle_start": 0, "serial_no": 0, "server_index": 0, "start_day": 0}
    sched = config().get("schedule") or {}
    cycle_sec = max(86400, _int(sched.get("cycle_days"), 28) * 86400)
    offset = max(0, _int(sched.get("offset_days"), 1)) * 86400
    active_sec = max(86400, _int(sched.get("active_days"), 7) * 86400)
    variants = [int(x) for x in (sched.get("variants") or [])]
    if not variants:
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0, "cycle_index": 0,
                "cycle_start": 0, "serial_no": 0, "server_index": 0, "start_day": 0}
    if event_force.enabled(data):
        aid = int(variants[0])
        return event_force.window(data, now, id=aid, server_index=aid * 100 + 1)
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0, "cycle_index": 0,
                "cycle_start": 0, "serial_no": 0, "server_index": 0, "start_day": 0}
    elapsed = int(now) - anchor
    cyc_idx = elapsed // cycle_sec
    cycle_start = anchor + cyc_idx * cycle_sec
    start = cycle_start + offset
    end = start + active_sec
    aid = variants[cyc_idx % len(variants)]
    return {
        "active": bool(start <= int(now) < end),
        "id": int(aid),
        "start_ts": int(start),
        "end_ts": int(end),
        "cycle_index": int(cyc_idx),
        "cycle_start": int(cycle_start),
        "serial_no": int(cyc_idx + 1),
        "server_index": int(aid) * 100 + 1,
        "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


def sign_days_for(sch: dict, now: int) -> int:
    if not sch.get("start_ts"):
        return 0
    if int(now) < _int(sch.get("start_ts")):
        return 0
    active_days = max(1, _int((config().get("schedule") or {}).get("active_days"), 7))
    days = (int(now) - _int(sch["start_ts"])) // 86400 + 1
    return max(0, min(active_days, int(days)))


# ---------------------------------------------------------------------------
# state / payloads
# ---------------------------------------------------------------------------

def _root(data: dict) -> dict | None:
    r = data.get("thanksgiving_sign")
    return r if isinstance(r, dict) else None


def _ensure_root(data: dict) -> dict:
    r = data.get("thanksgiving_sign")
    if not isinstance(r, dict):
        r = {"current": None, "history": [], "updated_ts": 0}
        data["thanksgiving_sign"] = r
    if not isinstance(r.get("history"), list):
        r["history"] = []
    r.setdefault("current", None)
    return r


def _new_current(sch: dict, now: int) -> dict:
    sd = sign_days_for(sch, now)
    start = _int(sch.get("start_ts"))
    return {
        "id": _int(sch.get("id")),
        "server_index": _int(sch.get("server_index")),
        "start_ts": start,
        "end_ts": _int(sch.get("end_ts")),
        "serial_no": _int(sch.get("serial_no")),
        "sign_days": int(sd),
        "last_sign_ts": int(start + max(0, sd - 1) * 86400) if sd > 0 else 0,
        "day_key": _utc_day(now),
        "free_award_record": [],
        "buy_award_record": [],
        "has_pay": False,
        "claims": [],
        "created_ts": int(now),
        "updated_ts": int(now),
        "archived": False,
    }


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("start_ts")) == _int(sch.get("start_ts")))


def _info_payload(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")),
        "server_index": _int(cur.get("server_index")),
        "last_sign_ts": _int(cur.get("last_sign_ts")),
        "sign_days": _int(cur.get("sign_days")),
        "free_award_record": sorted(_int(x) for x in (cur.get("free_award_record") or [])),
        "buy_award_record": sorted(_int(x) for x in (cur.get("buy_award_record") or [])),
        "has_pay": bool(cur.get("has_pay")),
    }


def _readonly_info(data: dict, now: int) -> dict | None:
    sch = schedule(data, now)
    if not sch.get("active") or not _activity(_int(sch.get("id"))):
        return None
    root = _root(data)
    cur = root.get("current") if root else None
    if _matches(cur, sch):
        info = _info_payload(cur)
        # read-only day unlock view before the next tick persists it
        sd = sign_days_for(sch, now)
        if sd > _int(info.get("sign_days")):
            info["sign_days"] = int(sd)
            info["last_sign_ts"] = _int(sch["start_ts"]) + (sd - 1) * 86400
        return info
    return _info_payload(_new_current(sch, now))


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_thanksgiving_sign_info while active + natural."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    info = _readonly_info(data, now)
    if not info:
        return []
    return [("notify_thanksgiving_sign_info", {"info": info})]


def _summary(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")), "server_index": _int(cur.get("server_index")),
        "start_ts": _int(cur.get("start_ts")), "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")), "sign_days": _int(cur.get("sign_days")),
        "free_award_record": sorted(_int(x) for x in (cur.get("free_award_record") or [])),
        "buy_award_record": sorted(_int(x) for x in (cur.get("buy_award_record") or [])),
        "has_pay": bool(cur.get("has_pay")), "archived_ts": _int(cur.get("updated_ts")),
    }


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str) -> None:
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    hist = root.setdefault("history", [])
    hist.append(_summary(cur))
    del hist[:-6]
    st.audit("thanksgiving_sign_expire", category="event",
             before={"archived": False, "sign_days": _int(cur.get("sign_days"))},
             after={"archived": True},
             detail={"activity_id": _int(cur.get("id")), "reason": str(reason),
                     "free_award_record": sorted(_int(x) for x in (cur.get("free_award_record") or [])),
                     "buy_award_record": sorted(_int(x) for x in (cur.get("buy_award_record") or [])),
                     "sign_days": _int(cur.get("sign_days"))})


def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[str]]:
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    if _matches(cur, sch):
        changed = False
        events: list[str] = []
        for k in ("free_award_record", "buy_award_record"):
            if not isinstance(cur.get(k), list):
                cur[k] = []
                changed = True
        if "has_pay" not in cur:
            cur["has_pay"] = False
            changed = True
        sd = sign_days_for(sch, now)
        today = _utc_day(now)
        if sd > _int(cur.get("sign_days")):
            old_sd = _int(cur.get("sign_days"))
            cur["sign_days"] = int(sd)
            cur["last_sign_ts"] = _int(sch["start_ts"]) + (sd - 1) * 86400
            cur["day_key"] = today
            cur["updated_ts"] = int(now)
            st.audit("thanksgiving_sign_day", category="event",
                     before={"sign_days": old_sd},
                     after={"sign_days": int(sd), "last_sign_ts": cur["last_sign_ts"]},
                     detail={"activity_id": _int(cur.get("id")), "day": int(sd)})
            changed = True
            events.append("day")
        elif cur.get("day_key") != today:
            cur["day_key"] = today
            changed = True
        return cur, changed, events
    if isinstance(cur, dict) and not cur.get("archived"):
        _archive_locked(st, root, cur, now, "new_cycle")
    new_cur = _new_current(sch, now)
    root["current"] = new_cur
    root["updated_ts"] = int(now)
    st.audit("thanksgiving_sign_start", category="event",
             after={"activity_id": _int(new_cur["id"]),
                    "server_index": _int(new_cur["server_index"]),
                    "start_ts": _int(new_cur["start_ts"]),
                    "end_ts": _int(new_cur["end_ts"]),
                    "serial_no": _int(new_cur["serial_no"]),
                    "sign_days": _int(new_cur["sign_days"])},
             detail={"activity_id": _int(new_cur["id"]),
                     "start_day": _int(sch.get("start_day")),
                     "cycle_index": _int(sch.get("cycle_index"))})
    return new_cur, True, ["full"]


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[thanksgiving_sign push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    with st.lock:
        sch = schedule(data, now)
        root = _root(data)
        cur = root.get("current") if root else None
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            if isinstance(cur, dict) and not cur.get("archived") \
                    and 0 < _int(cur.get("end_ts")) <= int(now):
                _archive_locked(st, root, cur, now, "ended")
                root["current"] = None
                st.save()
                changed = True
        else:
            cur, ch, events = _ensure_locked(st, sch, now)
            changed = changed or ch
            proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
            is_login = proto_now in ("req_loaddata", "loginauth")
            if events and not is_login:
                pushes.append(("notify_thanksgiving_sign_info", {"info": _info_payload(cur)}))
            if changed:
                st.save()
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _grant_locked(st, cur: dict, pairs: list, reason: str):
    return experts._grant_pairs(st, pairs, reason)


def _claim_day_locked(st, cur: dict, day: int, now: int):
    """Grant all unclaimed eligible types for one day; returns (types, kv, res, bag) or error int."""
    daycfg = _day_cfg(_int(cur.get("id")), day)
    if not daycfg:
        return E_CONF
    sd = _int(cur.get("sign_days"))
    if day > sd:
        return E_EXCEED
    free_rec = [_int(x) for x in (cur.get("free_award_record") or [])]
    buy_rec = [_int(x) for x in (cur.get("buy_award_record") or [])]
    r1 = [list(p) for p in (daycfg.get("reward_1") or [])]
    r2 = [list(p) for p in (daycfg.get("reward_2") or [])]
    if not r1 and not r2:
        return E_EMPTY
    types: list[int] = []
    pairs: list = []
    if day not in free_rec and r1:
        types.append(1)
        pairs.extend(r1)
    if bool(cur.get("has_pay")) and day not in buy_rec and r2:
        types.append(2)
        pairs.extend(r2)
    if not types:
        return E_ALREADY
    kv, res_add, bag_add = _grant_locked(st, cur, pairs, "thanksgiving_sign_reward")
    if 1 in types:
        free_rec.append(day)
        free_rec = sorted(set(free_rec))
        cur["free_award_record"] = free_rec
    if 2 in types:
        buy_rec.append(day)
        buy_rec = sorted(set(buy_rec))
        cur["buy_award_record"] = buy_rec
    cur.setdefault("claims", []).append({
        "day": int(day), "types": types, "rewards": kv, "ts": int(now),
    })
    del cur["claims"][:-200]
    cur["updated_ts"] = int(now)
    return types, kv, res_add, bag_add


@features.handler("req_thanksgiving_sign_get_reward")
def h_get_reward(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        orig = _ORIG.get("req_thanksgiving_sign_get_reward")
        return orig(srv, conn, req) if orig else ok(code=3503)
    req = req or {}
    aid, day = _int(req.get("id")), _int(req.get("day"))
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        if not sch.get("active") or _int(sch.get("id")) != aid or not _activity(aid):
            return ok(code=E_NOT_OPEN)
        cur, _ch, _events = _ensure_locked(st, sch, now)
        before_free = list(cur.get("free_award_record") or [])
        before_buy = list(cur.get("buy_award_record") or [])
        res = _claim_day_locked(st, cur, day, now)
        if isinstance(res, int):
            return ok(code=res)
        types, kv, res_add, bag_add = res
        st.save()
        st.audit("thanksgiving_sign_claim", category="event",
                 before={"day": day, "free_award_record": before_free,
                         "buy_award_record": before_buy,
                         "has_pay": bool(cur.get("has_pay"))},
                 after={"day": day, "types": types,
                        "free_award_record": list(cur.get("free_award_record") or []),
                        "buy_award_record": list(cur.get("buy_award_record") or [])},
                 detail={"activity_id": aid, "day": day, "types": types,
                         "rewards": kv, "res_add": res_add, "bag_add": bag_add,
                         "server_index": _int(cur.get("server_index")),
                         "sign_days": _int(cur.get("sign_days")),
                         "ledger_reason": "thanksgiving_sign_reward"})
        if res_add:
            pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
        if bag_add:
            pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    _emit(srv, conn, pushes)
    return ok(code=0, received_mark=[
        {"day": int(day), "receive_type": [{"k": int(t), "v": True} for t in types]}])


@features.handler("req_thanksgiving_sign_get_all_reward")
def h_get_all(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        orig = _ORIG.get("req_thanksgiving_sign_get_all_reward")
        return orig(srv, conn, req) if orig else ok(code=3503)
    req = req or {}
    aid = _int(req.get("id"))
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        if not sch.get("active") or _int(sch.get("id")) != aid or not _activity(aid):
            return ok(code=E_NOT_OPEN)
        cur, _ch, _events = _ensure_locked(st, sch, now)
        sd = _int(cur.get("sign_days"))
        before_free = list(cur.get("free_award_record") or [])
        before_buy = list(cur.get("buy_award_record") or [])
        free_rec = set(_int(x) for x in (cur.get("free_award_record") or []))
        buy_rec = set(_int(x) for x in (cur.get("buy_award_record") or []))
        has_pay = bool(cur.get("has_pay"))
        all_pairs: list = []
        marks: list[dict] = []
        claimed_days: list[int] = []
        for day in range(1, min(7, sd) + 1):
            daycfg = _day_cfg(aid, day)
            if not daycfg:
                continue
            types: list[int] = []
            if day not in free_rec and (daycfg.get("reward_1") or []):
                types.append(1)
                all_pairs.extend(list(p) for p in daycfg["reward_1"])
            if has_pay and day not in buy_rec and (daycfg.get("reward_2") or []):
                types.append(2)
                all_pairs.extend(list(p) for p in daycfg["reward_2"])
            if not types:
                continue
            if 1 in types:
                free_rec.add(day)
            if 2 in types:
                buy_rec.add(day)
            claimed_days.append(day)
            marks.append({"day": int(day), "receive_type": [{"k": int(t), "v": True} for t in types]})
        if not claimed_days:
            return ok(code=E_COUNT)
        kv, res_add, bag_add = _grant_locked(st, cur, all_pairs, "thanksgiving_sign_reward")
        cur["free_award_record"] = sorted(free_rec)
        cur["buy_award_record"] = sorted(buy_rec)
        cur.setdefault("claims", []).append({
            "day": 0, "days": claimed_days,
            "types": [{"day": m["day"], "receive_type": m["receive_type"]} for m in marks],
            "rewards": kv, "ts": int(now), "all": True,
        })
        del cur["claims"][:-200]
        cur["updated_ts"] = int(now)
        st.save()
        st.audit("thanksgiving_sign_claim_all", category="event",
                 before={"free": before_free, "buy": before_buy,
                         "has_pay": has_pay, "sign_days": sd},
                 after={"free": list(cur["free_award_record"]),
                        "buy": list(cur["buy_award_record"])},
                 detail={"activity_id": aid, "days": claimed_days,
                         "received_mark": marks, "rewards": kv,
                         "res_add": res_add, "bag_add": bag_add,
                         "server_index": _int(cur.get("server_index")),
                         "sign_days": sd,
                         "ledger_reason": "thanksgiving_sign_reward"})
        if res_add:
            pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
        if bag_add:
            pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
        rewards = [{"id": _int(p.get("k")), "count": _int(p.get("v"))} for p in kv]
    _emit(srv, conn, pushes)
    return ok(code=0, rewards=rewards, received_mark=marks)
