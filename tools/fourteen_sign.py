"""FourteenSign / "Sign-in & Earn It" + "Epic-7 Pass" (ActivityType/Id 3).

Config: tools/fourteen_sign_config.json (gen_fourteen_sign_config.py).

Client evidence: FourteenSignCtrl / FourteenSignRead / FourteenSignHelper,
FourteenSignPanel / FourteenSignItem, activity_prefab array entry 3
(activity_type 3, name 14day_sign_in_ui_01 = "Sign-in & Earn It"),
systemconfig.fourteen_sign (mail_id 10024, day_count 7,
fourteen_sign_receive_all 3), fourteenday_config (3 server indexes with
condition pairs [Stove,30,OpenServerDay,70] and [Stove,30,BattleFieldDay,701],
payment_id 190099), fourteenday_sign_in (3 x 7 days, reward_1 free /
reward_2 Epic-7 Pass), mail_conf 10024 (life 1209600, subType 24),
errcode 7501..7507 err_14day_*, proto 9701/9702 + notify 9731/9732.

Mechanics:
  * notify_fourteen_sign_info {server_index, last_sign_ts, sign_days,
    free_award_record, buy_award_record, has_pay}. sign_days counts the UTC
    days on which the player signed in during the window (max day_count 7);
    the first tick in the window signs day 1, each new UTC day signs once
    (missed offline days are not backfilled).
  * server_index variants (5004001 default; 5004002 Stove >= 30 and
    OpenServerDay >= 70; 5004003 Stove >= 30 and BattleFieldDay >= 701,
    both measured as server day on this single-server setup). Chosen at
    state creation.
  * req_fourteen_sign_get_reward {day} -> {code}: 7501 not open, 7504
    conf_not_exist, 7502 exceed_sign_day (day > sign_days), 7503 already_get
    (all obtainable rewards for the day claimed), 7506 empty_reward;
    grants reward_1 free and reward_2 when has_pay (Epic-7 Pass bought),
    ledger fourteen_sign_reward, audit fourteen_sign_get_reward.
  * req_fourteen_sign_get_all_reward {} -> {code, rewards}: one-key claim of
    every claimable day; needs at least fourteen_sign_receive_all (3)
    claimable days (else 7505 reward_count_not_enough / 7506 empty_reward
    when zero). rewards is *item() merged.
  * notify_fourteen_purchase {} (empty) is pushed by apply_purchase(), the
    internal payment callback: has_pay=true (7507 already_buy on repeat);
    no payment provider exists, so natural play never triggers it (tested
    with a direct apply_purchase fixture).
  * Schedule (estimated): 28-day cycle anchored to the account creation UTC
    midnight, offset 16 -> active cycle days 17..28 (12 days; the 7-day
    sign-in track leaves 5 spare days). Repeats each cycle so older servers
    can pick variants 5004002/5004003 (server day >= 70 / >= 701 with
    Furnace 30). The offset keeps the day 1/2/4/5/7/8/15/16 init-push
    fixtures intact.
  * Expiry at end_ts: unclaimed earned rewards (days 1..sign_days, free and,
    if has_pay, paid) mailed with mail 10024 (life 1209600, subType 24,
    "[Sign-in & Earn It] Event Reward") + notify_new_mail_syn + history +
    audit fourteen_sign_expire; next cycle opens a new serial.

Legacy non-natural accounts delegate to the captured fourteen family.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "fourteen_sign"
ACT_ID = 3
D = 86400

E_NOT_OPEN = 7501
E_EXCEED = 7502
E_ALREADY_GET = 7503
E_CONF = 7504
E_NOT_ENOUGH = 7505
E_EMPTY = 7506
E_ALREADY_BUY = 7507

REQ_NAMES = (
    "req_fourteen_sign_get_reward",
    "req_fourteen_sign_get_all_reward",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG: dict | None = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "fourteen_sign_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[fourteen_sign] config load failed: %r" % (e,), flush=True)
            _CFG = {}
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
        return default


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _uid(data: dict) -> int:
    return _int(data.get("uid"), 1)


def _utc_day(now: int) -> int:
    return int(now) // D


def _anchor(data: dict, now: int) -> int:
    created = _int(data.get("created"), now)
    return created - (created % D)


def _server_day(data: dict, now: int) -> int:
    return max(1, (int(now) - _anchor(data, now)) // D + 1)


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    if not isinstance(b, dict):
        b = (data.get("buildings") or {}).get(301)
    return _int((b or {}).get("lv")) if isinstance(b, dict) else 0


def _pairs_out(pairs) -> list[dict]:
    seen: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            if iid not in seen:
                seen[iid] = 0
                order.append(iid)
            seen[iid] += cnt
    return [{"id": iid, "count": seen[iid]} for iid in order]


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts")), "first_type": _int(m.get("type"), 1),
        "second_type": _int(m.get("second_type"), 0),
        "attach_statue": 1 if m.get("rewards") else 0, "param": b"",
        "deadline": _int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0,
        "attach_deadline": 0, "mailid_new": "",
    }


def _append_mail_locked(data: dict, now: int, template_id: int, sub_type: int,
                        title: str, content: str, rewards: list[dict], life: int = 0) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"] if isinstance(m, dict)), default=0)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(sub_type), "title": str(title),
        "content": str(content), "ts": int(now), "read": False, "collected": False,
        "rewards": [{"id": _int(r["id"]), "count": _int(r["count"])} for r in (rewards or [])
                    if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)), "mail_template_id": int(template_id),
    }
    mb["mails"].append(mail)
    return mail


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle anchored to account opening UTC midnight,
    offset 16 -> active cycle days 17..28 (12 days)."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "start_ts": 0, "end_ts": 0, "real_end_ts": 0,
        "serial_no": 0, "cycle_index": 0, "cycle_start": 0, "server_day": 0, "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * D
    off = max(0, _int(sc.get("offset_days"), 16)) * D
    act = max(1, _int(sc.get("active_days"), 12)) * D
    grace = max(0, _int(sc.get("grace_seconds"), 0))
    if event_force.enabled(data):
        w = event_force.window(data, now)
        w["real_end_ts"] = w["end_ts"]
        w["server_day"] = _server_day(data, now)
        return w
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    idx = (now - anchor) // cyc
    cycle_start = anchor + idx * cyc
    start = cycle_start + off
    end = start + act
    real_end = end + grace
    if not (start <= now < real_end):
        return empty
    return {
        "active": True, "start_ts": start, "end_ts": end, "real_end_ts": real_end,
        "serial_no": idx + 1, "cycle_index": idx, "cycle_start": cycle_start,
        "server_day": _server_day(data, now), "anchor": anchor,
    }


# ---------------------------------------------------------------------------
# variants (server_index)
# ---------------------------------------------------------------------------

def _variant(server_index: int) -> dict:
    return (config().get("variants") or {}).get(str(_int(server_index))) or {}


def _days_for(server_index: int) -> dict:
    return _variant(server_index).get("days") or {}


def _condition_ok(data: dict, cond: list[int], now: int) -> bool:
    """Flat [type, value, ...] pairs. 1 Stove >= value, 10 OpenServerDay >=
    value, 11 BattleFieldDay >= value (server day on this single-server
    setup); unknown condition types fail closed."""
    stove = _furnace_lv(data)
    sday = _server_day(data, now)
    pairs = [(_int(cond[i]), _int(cond[i + 1])) for i in range(0, len(cond) - 1, 2)]
    for ctype, val in pairs:
        if ctype == 1:
            if stove < val:
                return False
        elif ctype in (10, 11):
            if sday < val:
                return False
        else:
            return False
    return True


def server_index_for(data: dict, now: int) -> int:
    variants = config().get("variants") or {}
    # most specific first (5004003 -> 5004002 -> 5004001)
    for key in sorted(variants.keys(), reverse=True):
        v = variants.get(key) or {}
        if _condition_ok(data, v.get("condition") or [], now):
            return _int(v.get("server_index"), _int(key))
    return 5004001


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _root(data: dict, create: bool = False) -> dict | None:
    r = data.get(STATE_KEY)
    if not isinstance(r, dict) and create:
        r = {"current": None, "history": [], "updated_ts": 0}
        data[STATE_KEY] = r
    return r if isinstance(r, dict) else None


def _current(data: dict) -> dict | None:
    r = _root(data)
    cur = r.get("current") if r else None
    return cur if isinstance(cur, dict) and not cur.get("archived") else None


def _day_fields(cur: dict) -> None:
    cur.setdefault("sign_days", 0)
    cur.setdefault("last_sign_ts", 0)
    cur.setdefault("free_award_record", [])
    cur.setdefault("buy_award_record", [])
    cur.setdefault("has_pay", False)
    cur.setdefault("pay_ts", 0)
    cur.setdefault("server_index", 5004001)
    cur.setdefault("day_key", 0)


def _info_payload(cur: dict) -> dict:
    return {
        "server_index": _int(cur.get("server_index"), 5004001),
        "last_sign_ts": _int(cur.get("last_sign_ts")),
        "sign_days": _int(cur.get("sign_days")),
        "free_award_record": sorted({_int(x) for x in (cur.get("free_award_record") or [])}),
        "buy_award_record": sorted({_int(x) for x in (cur.get("buy_award_record") or [])}),
        "has_pay": bool(cur.get("has_pay")),
    }


def _new_state(st, sch: dict, now: int) -> dict:
    si = server_index_for(st.data, now)
    return {
        "id": ACT_ID, "start_ts": _int(sch["start_ts"]), "end_ts": _int(sch["end_ts"]),
        "real_end_ts": _int(sch["real_end_ts"]), "serial_no": _int(sch["serial_no"]),
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "server_index": si, "day_key": _utc_day(now), "sign_days": 1,
        "last_sign_ts": int(now), "free_award_record": [], "buy_award_record": [],
        "has_pay": False, "pay_ts": 0,
        "created_ts": int(now), "updated_ts": int(now),
        "archived": False, "archive_reason": "",
    }


def _view_state(data: dict, sch: dict, now: int) -> dict:
    return {
        "id": ACT_ID, "start_ts": sch["start_ts"], "end_ts": sch["end_ts"],
        "serial_no": sch["serial_no"], "cycle_index": sch["cycle_index"],
        "server_index": server_index_for(data, now), "day_key": _utc_day(now),
        "sign_days": 1, "last_sign_ts": int(now), "free_award_record": [],
        "buy_award_record": [], "has_pay": False, "archived": False,
    }


def _unclaimed_pairs(cur: dict) -> tuple[list[list[int]], list[dict]]:
    days = _days_for(cur.get("server_index"))
    sign_days = min(_int(cur.get("sign_days")), _int((config().get("config") or {}).get("day_count"), 7))
    free_rec = {_int(x) for x in (cur.get("free_award_record") or [])}
    buy_rec = {_int(x) for x in (cur.get("buy_award_record") or [])}
    pairs: list[list[int]] = []
    detail: list[dict] = []
    for day in range(1, max(0, sign_days) + 1):
        row = days.get(str(day)) or {}
        r1 = [[_int(p[0]), _int(p[1])] for p in (row.get("reward_1") or [])]
        r2 = [[_int(p[0]), _int(p[1])] for p in (row.get("reward_2") or [])]
        if r1 and day not in free_rec:
            pairs.extend(r1)
            detail.append({"day": day, "track": "free", "rewards": _pairs_out(r1)})
        if cur.get("has_pay") and r2 and day not in buy_rec:
            pairs.extend(r2)
            detail.append({"day": day, "track": "paid", "rewards": _pairs_out(r2)})
    return pairs, detail


def _expire_locked(st, root: dict, cur: dict, now: int, pushes: list) -> None:
    _day_fields(cur)
    mcfg = (config().get("mails") or {}).get("10024") or {}
    tpl = _int((config().get("config") or {}).get("mail_id"), 10024)
    _pairs, detail = _unclaimed_pairs(cur)
    rewards = _pairs_out(_pairs)
    mail_id = 0
    if rewards:
        m = _append_mail_locked(
            st.data, now, tpl, _int(mcfg.get("sub_type"), 24),
            mcfg.get("title") or "[Sign-in & Earn It] Event Reward",
            mcfg.get("content") or "Here are your earned but unclaimed rewards from the [Sign-in & Earn It] event.",
            rewards, _int(mcfg.get("life"), 0) or 1209600)
        mail_id = _int(m.get("id"))
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
    cur["archived"] = True
    cur["archive_reason"] = "expired"
    cur["archived_ts"] = int(now)
    root.setdefault("history", []).append({
        "serial_no": _int(cur.get("serial_no")), "cycle_index": _int(cur.get("cycle_index")),
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "free_award_record": sorted({_int(x) for x in (cur.get("free_award_record") or [])}),
        "buy_award_record": sorted({_int(x) for x in (cur.get("buy_award_record") or [])}),
        "has_pay": bool(cur.get("has_pay")), "mail_id": mail_id, "mail_rewards": rewards,
        "reason": "expired", "archived_ts": int(now),
    })
    del root["history"][:-12]
    root["current"] = None
    st.audit("fourteen_sign_expire", category="event", detail={
        "activity_id": ACT_ID, "serial_no": _int(cur.get("serial_no")),
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "has_pay": bool(cur.get("has_pay")), "mail_id": mail_id, "mail_template_id": tpl,
        "rewards": rewards, "unclaimed": detail})


def _maintain_locked(st, sch: dict, now: int, pushes: list) -> tuple[dict | None, bool]:
    data = st.data
    root = _root(data)
    cur = _current(data)
    changed = False
    if cur is not None:
        _day_fields(cur)
        if now >= _int(cur.get("real_end_ts")) or \
                (sch["active"] and _int(sch["serial_no"]) != _int(cur.get("serial_no"))):
            _expire_locked(st, root, cur, now, pushes)
            cur = None
            changed = True
    if cur is None and sch["active"]:
        root = _root(data, create=True)
        cur = _new_state(st, sch, now)
        root["current"] = cur
        changed = True
        st.audit("fourteen_sign_start", category="event", detail={
            "activity_id": ACT_ID, "cycle_index": _int(cur["cycle_index"]),
            "serial_no": _int(cur["serial_no"]), "server_index": _int(cur["server_index"]),
            "sign_days": _int(cur["sign_days"]), "server_day": _int(sch["server_day"]),
            "furnace_lv": _furnace_lv(data)})
        pushes.append(("notify_fourteen_sign_info", _info_payload(cur)))
    if cur is not None and not cur.get("archived"):
        day = _utc_day(now)
        if _int(cur.get("day_key")) != day:
            cur["day_key"] = day
            changed = True
            day_count = max(1, _int((config().get("config") or {}).get("day_count"), 7))
            if sch["active"] and _int(cur.get("sign_days")) < day_count:
                cur["sign_days"] = _int(cur.get("sign_days")) + 1
                cur["last_sign_ts"] = int(now)
                st.audit("fourteen_sign_daily", category="event", detail={
                    "activity_id": ACT_ID, "day": day, "sign_days": _int(cur["sign_days"]),
                    "server_index": _int(cur.get("server_index"))})
                pushes.append(("notify_fourteen_sign_info", _info_payload(cur)))
    if changed and cur is not None:
        cur["updated_ts"] = int(now)
    return cur, changed


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init: notify_fourteen_sign_info during the window."""
    now = _now() if now is None else int(now)
    data = state.data
    if not _natural(data):
        return []
    sch = schedule(data, now)
    if not sch["active"]:
        return []
    cur = _current(data)
    if cur is not None and _int(cur.get("serial_no")) != _int(sch["serial_no"]):
        cur = None
    view = cur if cur is not None else _view_state(data, sch, now)
    return [("notify_fourteen_sign_info", _info_payload(view))]


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    now = _now() if now is None else int(now)
    if not _natural(data):
        return False
    sch = schedule(data, now)
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        cur, changed = _maintain_locked(st, sch, now, pushes)
        if changed:
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return changed


# ---------------------------------------------------------------------------
# rewards
# ---------------------------------------------------------------------------

def _grant(st, pairs: list[list[int]], pushes: list) -> None:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, "fourteen_sign_reward")
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))


def _claimable(cur: dict, day: int, row: dict) -> tuple[bool, bool]:
    free_rec = {_int(x) for x in (cur.get("free_award_record") or [])}
    buy_rec = {_int(x) for x in (cur.get("buy_award_record") or [])}
    r1 = row.get("reward_1") or []
    r2 = row.get("reward_2") or []
    f = bool(r1) and day not in free_rec
    p = bool(cur.get("has_pay")) and bool(r2) and day not in buy_rec
    return f, p


def _get_reward(st, cur, now, req, pushes, sch):
    day = _int(req.get("day"))
    days = _days_for(cur.get("server_index"))
    row = days.get(str(day))
    if row is None:
        return ok(code=E_CONF), False
    if day > _int(cur.get("sign_days")):
        return ok(code=E_EXCEED), False
    f, p = _claimable(cur, day, row)
    if not f and not p:
        free_rec = {_int(x) for x in (cur.get("free_award_record") or [])}
        buy_rec = {_int(x) for x in (cur.get("buy_award_record") or [])}
        if day in free_rec or day in buy_rec:
            return ok(code=E_ALREADY_GET), False
        return ok(code=E_EMPTY), False
    pairs: list[list[int]] = []
    tracks: list[str] = []
    if f:
        pairs.extend([_int(x[0]), _int(x[1])] for x in row.get("reward_1") or [])
        tracks.append("free")
    if p:
        pairs.extend([_int(x[0]), _int(x[1])] for x in row.get("reward_2") or [])
        tracks.append("paid")
    _grant(st, pairs, pushes)
    if f:
        cur["free_award_record"] = sorted({_int(x) for x in (cur.get("free_award_record") or [])} | {day})
    if p:
        cur["buy_award_record"] = sorted({_int(x) for x in (cur.get("buy_award_record") or [])} | {day})
    st.audit("fourteen_sign_get_reward", category="event", detail={
        "activity_id": ACT_ID, "day": day, "tracks": tracks, "rewards": _pairs_out(pairs),
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "ledger_reason": "fourteen_sign_reward"})
    return ok(), True


def _get_all_reward(st, cur, now, req, pushes, sch):
    days = _days_for(cur.get("server_index"))
    cfg = config().get("config") or {}
    day_count = max(1, _int(cfg.get("day_count"), 7))
    receive_all = max(1, _int(cfg.get("receive_all"), 3))
    sign_days = min(_int(cur.get("sign_days")), day_count)
    claimable: list[tuple[int, bool, bool, dict]] = []
    for day in range(1, max(0, sign_days) + 1):
        row = days.get(str(day)) or {}
        f, p = _claimable(cur, day, row)
        if f or p:
            claimable.append((day, f, p, row))
    if not claimable:
        return ok(code=E_EMPTY), False
    if len(claimable) < receive_all:
        return ok(code=E_NOT_ENOUGH), False
    pairs: list[list[int]] = []
    claimed: list[dict] = []
    free_rec = {_int(x) for x in (cur.get("free_award_record") or [])}
    buy_rec = {_int(x) for x in (cur.get("buy_award_record") or [])}
    for day, f, p, row in claimable:
        tracks = []
        if f:
            pairs.extend([_int(x[0]), _int(x[1])] for x in row.get("reward_1") or [])
            free_rec.add(day)
            tracks.append("free")
        if p:
            pairs.extend([_int(x[0]), _int(x[1])] for x in row.get("reward_2") or [])
            buy_rec.add(day)
            tracks.append("paid")
        claimed.append({"day": day, "tracks": tracks})
    _grant(st, pairs, pushes)
    cur["free_award_record"] = sorted(free_rec)
    cur["buy_award_record"] = sorted(buy_rec)
    rewards = _pairs_out(pairs)
    st.audit("fourteen_sign_get_all_reward", category="event", detail={
        "activity_id": ACT_ID, "claimed": claimed, "rewards": rewards,
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "ledger_reason": "fourteen_sign_reward"})
    return ok(rewards=rewards), True


def apply_purchase(st, now: int, pushes: list | None = None) -> dict:
    """Internal payment callback for the Epic-7 Pass (payment_id 190099).
    No payment provider exists in natural play; tests / a future payment
    integration call this under st.lock and save state afterwards."""
    pushes = pushes if pushes is not None else []
    cur = _current(st.data)
    sch = schedule(st.data, int(now))
    if cur is None or not sch["active"]:
        return ok(code=E_NOT_OPEN)
    if cur.get("has_pay"):
        return ok(code=E_ALREADY_BUY)
    var = _variant(cur.get("server_index"))
    cur["has_pay"] = True
    cur["pay_ts"] = int(now)
    bonus = [[_int(p[0]), _int(p[1])] for p in (var.get("paid_rewards") or [])]
    if bonus:
        _grant(st, bonus, pushes)
    pushes.append(("notify_fourteen_purchase", {}))
    st.audit("fourteen_sign_purchase", category="event", detail={
        "activity_id": ACT_ID, "server_index": _int(cur.get("server_index")),
        "payment_id": _int(var.get("payment_id")), "bonus_rewards": _pairs_out(bonus)})
    return ok()


# ---------------------------------------------------------------------------
# request dispatch
# ---------------------------------------------------------------------------

def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev is not None else ok(code=E_NOT_OPEN)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        cur, changed = _maintain_locked(st, sch, now, pushes)
        resp = ok(code=E_NOT_OPEN)
        mut = False
        if cur is not None and sch["active"]:
            resp, mut = fn(st, cur, now, req or {}, pushes, sch)
        if changed or mut:
            if cur is not None:
                cur["updated_ts"] = int(now)
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


_HANDLERS = {
    "req_fourteen_sign_get_reward": _get_reward,
    "req_fourteen_sign_get_all_reward": _get_all_reward,
}


def _mk(name: str):
    fn = _HANDLERS[name]

    def _h(srv, conn, req):
        return _run(srv, conn, name, req, fn)
    _h.__name__ = "h_" + name[len("req_"):]
    return _h


for _n in REQ_NAMES:
    features.HANDLERS[_n] = _mk(_n)
    features.GENERIC.discard(_n)
