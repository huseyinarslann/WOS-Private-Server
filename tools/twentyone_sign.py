"""TwentyoneSign / "Home & Beyond" + "Home & Beyond Epic Pass" (ActivityType/Id 14).

Config: tools/twentyone_sign_config.json (gen_twentyone_sign_config.py).

Client evidence: TwentyoneSignCtrl / TwentyoneSignRead / TwentyoneSignHelper,
TwentyoneSignPanel / TwentyoneSignItem, activity_prefab entry 14
(activity_type 14, name twentyone_signin_ui_01 = "Home & Beyond", slogan
"Log in daily and fight alongside your heroes!", icon activity_icon_14,
banner activity_banner_14, func_des 330), systemconfig.twentyone_sign
(server_open_day 8, day_count 21, twentyone_sign_unlock 6, mail_id 10139,
fourteen_sign_receive_all 3, day_duration 30), systemconfig.activity
.function_open_conditon [1, 6], twentyone_config 4002721 (payment_id 190499,
stamp ["1", "4500%"], no paid_rewards), twentyone_signin 21 rows
(400272101..400272121; reward_1 free track, reward_2 Epic Pass track;
BuildMeta defaults type_1 1 / type_2 1; days 1/4/7 free reward_1 are hero
cards 50028 Jasser / 50027 Seo-yoon / 50029 Lumak Bokan, paid track gives
their shards 500028/500027/500029 plus resources/items), mail_conf 10139
(life 2592000, subType 139, "[Home & Beyond] Event Rewards"),
err_21day_* 11501..11507, protocols 15301/15302 + notify 15311/15312 and
cheat 14005.

Mechanics:
  * notify_sign_21day_info {server_index, last_sign_ts, sign_days,
    free_award_record, buy_award_record, has_pay, start_ts}. sign_days counts
    the UTC days signed in during the window (max day_count 21); the first
    tick in the window signs day 1, each new UTC day signs once (missed
    offline days are not backfilled).
  * server_index: single config row 4002721.
  * req_sign_21day_get_reward {day} -> {code}: 11501 not_open, 11504
    conf_not_exist, 11502 exceed_sign_day (day > sign_days), 11503
    already_get, 11506 empty_reward; grants reward_1 free and reward_2 when
    has_pay (Home & Beyond Epic Pass bought); hero cards unlock the hero or
    convert to the hero's client recruit_return shards; ledger
    twentyone_sign_reward, audit twentyone_sign_get_reward.
  * req_sign_21day_get_all_reward {} -> {code, rewards}: one-key claim of
    every claimable day; needs at least fourteen_sign_receive_all (3)
    claimable days (else 11505 reward_count_not_enough / 11506 empty_reward
    when zero). rewards is *item() merged.
  * notify_sign_21day_purchase {} (empty) is pushed by apply_purchase(), the
    internal payment callback: has_pay=true (11507 already_buy on repeat);
    no payment provider exists, so natural play never triggers it (tested
    with a direct apply_purchase fixture).
  * Schedule (estimated): anchored to the server-open day (account creation
    UTC midnight = server day 1 00:00). Window starts on server_open_day 8
    at 00:00 UTC (start_ts = anchor + 7 days) and lasts day_duration 30 days
    (end_ts = start_ts + 30 days; client GetEndTs formula). twentyone_sign_unlock
    6 is the Furnace (Stove) level required to open the event (same 6 as
    systemconfig.activity.function_open_conditon [1, 6]). One-shot per
    account (no repeat config); after end_ts the state expires.
  * Expiry at end_ts: unclaimed earned rewards (days 1..sign_days, free and,
    if has_pay, paid) mailed with mail 10139 (life 2592000, subType 139,
    "[Home & Beyond] Event Rewards") + notify_new_mail_syn + history + audit
    twentyone_sign_expire.

Legacy non-natural accounts delegate to the captured handlers (daily rewards
for the two reqs, cheats family for req_cheat_unlock_sign_21day). Natural
accounts reject the cheat protocol with 3503.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "twentyone_sign"
ACT_ID = 14
D = 86400
HERO_MIN = 50000
HERO_MAX = 51999

E_NOT_OPEN = 11501
E_EXCEED = 11502
E_ALREADY_GET = 11503
E_CONF = 11504
E_NOT_ENOUGH = 11505
E_EMPTY = 11506
E_ALREADY_BUY = 11507
E_COND = 3503

REQ_NAMES = (
    "req_sign_21day_get_reward",
    "req_sign_21day_get_all_reward",
)
CHEAT_NAME = "req_cheat_unlock_sign_21day"
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES + (CHEAT_NAME,)}
_CFG: dict | None = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "twentyone_sign_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[twentyone_sign] config load failed: %r" % (e,), flush=True)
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


def _merge_pairs(pairs) -> list[list[int]]:
    seen: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            if iid not in seen:
                seen[iid] = 0
                order.append(iid)
            seen[iid] += cnt
    return [[iid, seen[iid]] for iid in order]


def _is_hero(iid: int) -> bool:
    return HERO_MIN <= _int(iid) <= HERO_MAX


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
# schedule (estimated; see gen_twentyone_sign_config.py)
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated one-shot window: server-open day 8 00:00 UTC + 30 days.

    The event requires Furnace (Stove) level >= twentyone_sign_unlock (6)
    and is open only inside [start_ts, end_ts)."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "start_ts": 0, "end_ts": 0, "real_end_ts": 0,
        "serial_no": 0, "cycle_index": 0, "cycle_start": 0, "server_day": 0, "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    if event_force.enabled(data):
        w = event_force.window(data, now)
        w["real_end_ts"] = w["end_ts"]
        w["server_day"] = _server_day(data, now)
        return w
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    open_day = max(1, _int(sc.get("server_open_day"), 8))
    start = anchor + (open_day - 1) * D
    duration = max(1, _int(sc.get("day_duration"), 30))
    end = start + duration * D
    if not (start <= now < end):
        return empty
    unlock = max(0, _int(sc.get("unlock_furnace"), 6))
    if _furnace_lv(data) < unlock:
        return empty
    return {
        "active": True, "start_ts": start, "end_ts": end, "real_end_ts": end,
        "serial_no": 1, "cycle_index": 0, "cycle_start": anchor,
        "server_day": _server_day(data, now), "anchor": anchor,
    }


def server_index_for(data: dict | None = None, now: int | None = None) -> int:
    variants = config().get("variants") or {}
    if "4002721" in variants:
        return 4002721
    keys = sorted(variants.keys(), key=lambda x: _int(x))
    return _int(keys[0], 4002721) if keys else 4002721


def _variant(server_index: int) -> dict:
    return (config().get("variants") or {}).get(str(_int(server_index))) or {}


def _days_for(server_index: int) -> dict:
    return _variant(server_index).get("days") or {}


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
    cur.setdefault("server_index", 4002721)
    cur.setdefault("start_ts", 0)
    cur.setdefault("end_ts", 0)
    cur.setdefault("real_end_ts", cur.get("end_ts", 0))
    cur.setdefault("day_key", 0)


def _info_payload(cur: dict) -> dict:
    return {
        "server_index": _int(cur.get("server_index"), 4002721),
        "last_sign_ts": _int(cur.get("last_sign_ts")),
        "sign_days": _int(cur.get("sign_days")),
        "free_award_record": sorted({_int(x) for x in (cur.get("free_award_record") or [])}),
        "buy_award_record": sorted({_int(x) for x in (cur.get("buy_award_record") or [])}),
        "has_pay": bool(cur.get("has_pay")),
        "start_ts": _int(cur.get("start_ts")),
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


def _day_count() -> int:
    return max(1, _int((config().get("config") or {}).get("day_count"), 21))


def _unclaimed_pairs(cur: dict) -> tuple[list[list[int]], list[dict]]:
    days = _days_for(cur.get("server_index"))
    sign_days = min(_int(cur.get("sign_days")), _day_count())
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
    mcfg = (config().get("mails") or {}).get("10139") or {}
    tpl = _int((config().get("config") or {}).get("mail_id"), 10139)
    _pairs, detail = _unclaimed_pairs(cur)
    rewards = _pairs_out(_pairs)
    mail_id = 0
    if rewards:
        m = _append_mail_locked(
            st.data, now, tpl, _int(mcfg.get("sub_type"), 139),
            mcfg.get("title") or "[Home & Beyond] Event Rewards",
            mcfg.get("content") or "Here are your earned but unclaimed rewards from the [Home & Beyond] event.",
            rewards, _int(mcfg.get("life"), 0) or 2592000)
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
    st.audit("twentyone_sign_expire", category="event", detail={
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
        if now >= _int(cur.get("real_end_ts")):
            _expire_locked(st, root, cur, now, pushes)
            cur = None
            changed = True
    if cur is None and sch["active"]:
        root = _root(data, create=True)
        cur = _new_state(st, sch, now)
        root["current"] = cur
        changed = True
        st.audit("twentyone_sign_start", category="event", detail={
            "activity_id": ACT_ID, "cycle_index": _int(cur["cycle_index"]),
            "serial_no": _int(cur["serial_no"]), "server_index": _int(cur["server_index"]),
            "sign_days": _int(cur["sign_days"]), "server_day": _int(sch["server_day"]),
            "start_ts": _int(cur["start_ts"]), "end_ts": _int(cur["end_ts"]),
            "furnace_lv": _furnace_lv(data)})
        pushes.append(("notify_sign_21day_info", _info_payload(cur)))
    if cur is not None and not cur.get("archived"):
        day = _utc_day(now)
        if _int(cur.get("day_key")) != day:
            cur["day_key"] = day
            changed = True
            day_count = _day_count()
            if sch["active"] and _int(cur.get("sign_days")) < day_count:
                cur["sign_days"] = _int(cur.get("sign_days")) + 1
                cur["last_sign_ts"] = int(now)
                st.audit("twentyone_sign_daily", category="event", detail={
                    "activity_id": ACT_ID, "day": day, "sign_days": _int(cur.get("sign_days")),
                    "server_index": _int(cur.get("server_index"))})
                pushes.append(("notify_sign_21day_info", _info_payload(cur)))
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
    """Read-only init: notify_sign_21day_info during the window."""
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
    return [("notify_sign_21day_info", _info_payload(view))]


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

def _grant(st, now: int, pairs: list[list[int]], pushes: list) -> tuple[list[list[int]], list[dict]]:
    """Grant flat reward pairs. Hero card ids (50000..51999) unlock the hero
    (notify_hero_update) or convert at the hero's client recruit_return shards.
    Other ids go through experts._grant_pairs (resources + backpack + ledger)."""
    import hero_recruit

    norm: list[list[int]] = []
    out: list[list[int]] = []
    hero_changes: list[dict] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid <= 0 or cnt <= 0:
            continue
        if _is_hero(iid):
            res = hero_recruit.grant_hero_card(st, iid, cnt, now)
            if res.get("unlocked"):
                out.extend(res.get("granted") or [])
                pushes.append(("notify_hero_update", {"data": res["hero"], "fragment_num": 0}))
            elif _int(res.get("shard_count")) > 0:
                # duplicate hero card -> recruit_return shards via the normal
                # backpack/ledger grant path below
                norm.append([_int(res["shard_item"]), _int(res["shard_count"])])
                out.append([_int(res["shard_item"]), _int(res["shard_count"])])
            else:
                norm.append([iid, cnt])
                out.append([iid, cnt])
            hero_changes.append({
                "hero_id": iid, "count": cnt, "unlocked": bool(res.get("unlocked")),
                "duplicate": bool(res.get("duplicate")),
                "shard_item": _int(res.get("shard_item")), "shard_count": _int(res.get("shard_count")),
            })
        else:
            norm.append([iid, cnt])
            out.append([iid, cnt])
    if norm:
        kv, res_add, bag_add = experts._grant_pairs(st, norm, "twentyone_sign_reward")
        if res_add:
            pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
        if bag_add:
            pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out, hero_changes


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
    out_pairs, hero_changes = _grant(st, now, pairs, pushes)
    if f:
        cur["free_award_record"] = sorted({_int(x) for x in (cur.get("free_award_record") or [])} | {day})
    if p:
        cur["buy_award_record"] = sorted({_int(x) for x in (cur.get("buy_award_record") or [])} | {day})
    st.audit("twentyone_sign_get_reward", category="event", detail={
        "activity_id": ACT_ID, "day": day, "tracks": tracks,
        "rewards": _pairs_out(out_pairs), "hero_changes": hero_changes,
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "ledger_reason": "twentyone_sign_reward"})
    return ok(), True


def _get_all_reward(st, cur, now, req, pushes, sch):
    days = _days_for(cur.get("server_index"))
    cfg = config().get("config") or {}
    day_count = max(1, _int(cfg.get("day_count"), 21))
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
    out_pairs, hero_changes = _grant(st, now, pairs, pushes)
    cur["free_award_record"] = sorted(free_rec)
    cur["buy_award_record"] = sorted(buy_rec)
    rewards = _pairs_out(out_pairs)
    st.audit("twentyone_sign_get_all_reward", category="event", detail={
        "activity_id": ACT_ID, "claimed": claimed, "rewards": rewards,
        "hero_changes": hero_changes,
        "server_index": _int(cur.get("server_index")), "sign_days": _int(cur.get("sign_days")),
        "ledger_reason": "twentyone_sign_reward"})
    return ok(rewards=rewards), True


def apply_purchase(st, now: int, pushes: list | None = None) -> dict:
    """Internal payment callback for the Home & Beyond Epic Pass
    (payment_id 190499). No payment provider exists in natural play; tests /
    a future payment integration call this under st.lock and save."""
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
        _grant(st, int(now), bonus, pushes)
    pushes.append(("notify_sign_21day_purchase", {}))
    st.audit("twentyone_sign_purchase", category="event", detail={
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


def _cheat(srv, conn, req):
    if _natural(srv.state.data):
        return ok(code=E_COND)
    prev = _PREV.get(CHEAT_NAME)
    return prev(srv, conn, req) if prev is not None else ok(code=E_COND)


_HANDLERS = {
    "req_sign_21day_get_reward": _get_reward,
    "req_sign_21day_get_all_reward": _get_all_reward,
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

features.HANDLERS[CHEAT_NAME] = _cheat
