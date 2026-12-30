"""7-day sign-in (req_getaward_byday / req_seven_sign_one_click_award).

Config: tools/seven_sign_config.json (gen_seven_sign_config.py) from client
game_config_default_sevendays_sign_in (7 daily rewards: 101x500, 50012x1,
600002x10, 500012x15, 500200x20, 620007x1, 500253x5).

State data["seven_sign"] = {sign_days, claimed:[day...], lastsign_time}.
sign_days = min(7, 1 + local calendar days since account creation).
Notifies client via notify_sevensign_info (init push + after claims).
"""
from __future__ import annotations

import datetime as _dt
import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
E_COND = 3503
_ORIG_DAY = None
_ORIG_ALL = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((Path(__file__).resolve().parent / "seven_sign_config.json")
                          .read_text("utf-8"))
    return _CFG


def _local_ord(ts: int) -> int:
    return _dt.date.fromtimestamp(int(ts)).toordinal()


def ensure_state(data: dict, now: int | None = None) -> dict:
    now = int(now or time.time())
    created = int(data.get("created") or data.get("new_player_seeded_ts") or now)
    days = min(7, max(1, 1 + (_local_ord(now) - _local_ord(created))))
    s = data.get("seven_sign")
    if not isinstance(s, dict):
        s = {}
        data["seven_sign"] = s
    claimed = [int(x) for x in (s.get("claimed") or []) if isinstance(x, (int, float, str))
               and str(x).lstrip("-").isdigit() and 1 <= int(x) <= 7]
    s["claimed"] = sorted(set(claimed))
    s["sign_days"] = max(int(s.get("sign_days") or 0), days)
    if int(s["sign_days"]) > 7:
        s["sign_days"] = 7
    s.setdefault("lastsign_time", 0)
    return s


def push_payload(data: dict, now: int | None = None) -> dict:
    s = ensure_state(data, now)
    return {
        "sign_days": int(s.get("sign_days") or 1),
        "get_award_info": list(s.get("claimed") or []),
        "lastsign_time": int(s.get("lastsign_time") or 0),
    }


def _grant(st, item_id: int, count: int):
    if 101 <= item_id <= 199:
        st.add_res(item_id, count)
        st.note_resource_reason(item_id, "seven_sign")
        return ("notify_resource_update",
                {"type": "add", "data": [{"id": item_id, "count": count}]})
    st.add_item(item_id, count)
    return ("notify_backpack_update",
            {"type": "add", "data": [{"id": item_id, "count": count}]})


def _claim_locked(st, day: int, now: int):
    """Claim one day; returns (code, push_tuple_or_None)."""
    cfg = config()
    rows = {int(r["day"]): r for r in (cfg.get("days") or [])}
    row = rows.get(int(day))
    if row is None:
        return E_COND, None
    s = ensure_state(st.data, now)
    if int(day) > int(s["sign_days"]) or int(day) in (s.get("claimed") or []):
        return E_COND, None
    p = _grant(st, int(row["item_id"]), int(row["count"]))
    s["claimed"] = sorted(set(list(s.get("claimed") or []) + [int(day)]))
    s["lastsign_time"] = now
    return 0, p


def h_getaward_byday(srv, conn, req):
    st = srv.state
    day = int((req or {}).get("day") or 0)
    now = int(time.time())
    with st.lock:
        code, p = _claim_locked(st, day, now)
        if code != 0:
            return ok(code=code)
        st.save()
        row = next(r for r in config()["days"] if int(r["day"]) == day)
        st.audit("seven_sign_claim", category="events", before={"day": day, "claimed": False},
                 after={"day": day, "claimed": True},
                 detail={"reward": [{"id": int(row["item_id"]), "count": int(row["count"])}]})
        payload = push_payload(st.data, now)
    push(srv, conn, p[0], p[1])
    push(srv, conn, "notify_sevensign_info", payload)
    return ok(code=0)


def h_one_click(srv, conn, req):
    st = srv.state
    now = int(time.time())
    granted = []
    pushes = []
    with st.lock:
        s = ensure_state(st.data, now)
        for day in range(1, int(s["sign_days"]) + 1):
            if day in (s.get("claimed") or []):
                continue
            code, p = _claim_locked(st, day, now)
            if code != 0:
                continue
            granted.append(day)
            pushes.append(p)
        if granted:
            st.save()
            st.audit("seven_sign_claim_all", category="events", before={},
                     after={"days": granted}, detail={})
        payload = push_payload(st.data, now)
    for name, data in pushes:
        push(srv, conn, name, data)
    if granted:
        push(srv, conn, "notify_sevensign_info", payload)
    return ok(code=0, award_success_list=granted)


def install():
    global _ORIG_DAY, _ORIG_ALL
    cur_day = features.HANDLERS.get("req_getaward_byday")
    cur_all = features.HANDLERS.get("req_seven_sign_one_click_award")
    if cur_day is not None and cur_day is not h_getaward_byday:
        _ORIG_DAY = cur_day
    if cur_all is not None and cur_all is not h_one_click:
        _ORIG_ALL = cur_all
    features.HANDLERS["req_getaward_byday"] = h_getaward_byday
    features.HANDLERS["req_seven_sign_one_click_award"] = h_one_click
