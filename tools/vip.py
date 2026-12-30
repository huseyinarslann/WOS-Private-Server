"""VIP: levels, daily login VIP EXP, daily free gift (current/uncollected), streak recover.

Config: tools/hospital_vip_config.json["vip"] (tools/gen_hospital_vip_config.py)
  * 12 VIP levels thresholds == MIT vip.json (0..2,400,000)
  * free_gift pairs per level from client vip_level.ljbc
  * daily login VIP EXP from MIT vip-sign-in.json: consecutive day 1..5+ -> 100/200/300/400/500
  * daily free gift: current VIP level once per day; on level-up an unclaimed old
    level becomes uncollected_daily_gift[old_lv]=day ts, claimable same day only
  * recover continuous login: frozen.state=2 + frozen_day>0 -> 500 gems, state=3
    (automatic streak freeze detection is not implemented; state can be set by game events/admin)

Limits: VIP privilege perks (buffs, shop, turntable, puzzle) remain legacy/unapplied.
"""
from __future__ import annotations

import datetime
import json
import time
from pathlib import Path

import features
from features import ok, push

MOCK_UID = features.MOCK_UID
_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "hospital_vip_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))["vip"]
        except Exception as e:  # noqa: BLE001
            print("[vip] config load failed: %r" % (e,), flush=True)
            _CFG = {"levels": {}, "max_level": 12, "sign_in_points": {}, "continuous_login": {}, "resource_ids": []}
    return _CFG


def _now() -> int:
    return int(time.time())


def _day(ts) -> str:
    ts = int(ts or 0)
    if ts <= 0:
        return ""
    return time.strftime("%Y%m%d", time.gmtime(ts))


def _same_day(a, b) -> bool:
    return _day(a) != "" and _day(a) == _day(b)


def _day_ord(day: str) -> int:
    try:
        return datetime.date(int(day[:4]), int(day[4:6]), int(day[6:8])).toordinal()
    except Exception:  # noqa: BLE001
        return 0


def _levels() -> dict:
    return config().get("levels") or {}


def _level(lv: int) -> dict | None:
    return _levels().get(str(int(lv)))


def _res_ids() -> set[int]:
    return set(int(x) for x in (config().get("resource_ids") or []))


def _map_pairs(v) -> dict[int, int]:
    out: dict[int, int] = {}
    if isinstance(v, dict):
        for k, x in v.items():
            try:
                lv = int(x.get("k") if isinstance(x, dict) and x.get("k") is not None else k)
                ts = int(x.get("v", 0) if isinstance(x, dict) else (x or 0))
            except (TypeError, ValueError):
                continue
            if lv > 0:
                out[lv] = ts
    elif isinstance(v, list):
        for x in v:
            if not isinstance(x, dict):
                continue
            try:
                lv = int(x.get("k", x.get("id", 0)) or 0)
                ts = int(x.get("v", x.get("count", 0)) or 0)
            except (TypeError, ValueError):
                continue
            if lv > 0:
                out[lv] = ts
    return out


def _uncollected_pairs(vp: dict) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in sorted((vp.get("uncollected_daily_gift") or {}).items(), key=lambda kv: int(kv[0]))]


def vip_push(data: dict) -> dict:
    v = data.get("vip") or {}
    return {
        "vip_lv": int(v.get("vip_lv", 0)),
        "vip_exp": int(v.get("vip_exp", 0)),
        "vip_active_endtime": int(v.get("vip_active_endtime", 0)),
        "get_daily_exp_ts": int(v.get("get_daily_exp_ts", 0)),
        "get_daily_gift_ts": int(v.get("get_daily_gift_ts", 0)),
        "uncollected_daily_gift": _uncollected_pairs(v),
        "vip_init_time": int(v.get("vip_init_time", 0)),
        "vip_upgrade_time": int(v.get("vip_upgrade_time", 0)),
        "frozen": dict(v.get("frozen") or {"state": 0, "frozen_day": 0, "cd_start_ts": 0}),
    }


def _level_for_exp(exp: int) -> int:
    best = 1
    for lv_s, row in _levels().items():
        if int(exp) >= int(row.get("vip_exp") or 0):
            best = max(best, int(lv_s))
    return min(best, int(config().get("max_level") or 12))


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    today = _day(now)
    changed = False
    with st.lock:
        v = st.data.get("vip")
        if not isinstance(v, dict):
            v = {}
            st.data["vip"] = v
            changed = True
        if not isinstance(v.get("frozen"), dict):
            v["frozen"] = {"state": 0, "frozen_day": 0, "cd_start_ts": 0}
            changed = True
        for k, dflt in (("vip_lv", 0), ("vip_exp", 0), ("vip_active_endtime", 0),
                        ("get_daily_exp_ts", 0), ("get_daily_gift_ts", 0),
                        ("vip_init_time", now), ("vip_upgrade_time", 0)):
            if k not in v:
                v[k] = dflt
                changed = True
        for k in ("uncollected_daily_gift", "daily_gift_claimed"):
            if not isinstance(v.get(k), dict):
                v[k] = {}
                changed = True
        v["uncollected_daily_gift"] = {str(k): int(ts) for k, ts in _map_pairs(v.get("uncollected_daily_gift")).items() if _same_day(ts, now)}
        v["daily_gift_claimed"] = {str(k): int(ts) for k, ts in _map_pairs(v.get("daily_gift_claimed")).items() if _same_day(ts, now)}
        last = str(v.get("last_login_day") or "")
        cur = int(v.get("continuous_login_day") or 0)
        if not last:
            cur = max(1, cur)
            last = today
            v["continuous_login_day"] = cur
            v["last_login_day"] = today
            changed = True
        elif last != today:
            delta = _day_ord(today) - _day_ord(last)
            cur = (cur + 1) if delta == 1 else 1
            v["continuous_login_day"] = max(1, cur)
            v["last_login_day"] = today
            changed = True
        if int(v.get("vip_lv") or 0) <= 0:
            v["vip_lv"] = _level_for_exp(int(v.get("vip_exp") or 0))
            changed = True
        if not int(v.get("vip_init_time") or 0):
            v["vip_init_time"] = now
            changed = True
        if changed:
            st.save()
    return changed


def _grant_pairs(st, pairs: list, reason: str):
    res_add, bag_add, out = [], [], []
    rid_set = _res_ids()
    totals: dict[int, int] = {}
    order: list[int] = []
    for pair in pairs or []:
        iid, cnt = int(pair[0]), int(pair[1])
        if cnt <= 0:
            continue
        if iid in rid_set:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, reason)
            res_add.append({"id": iid, "count": cnt})
        else:
            st.add_item(iid, cnt)
            bag_add.append({"id": iid, "count": cnt})
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    for iid in order:
        out.append({"k": iid, "v": totals[iid]})
    return out, res_add, bag_add


def get_daily_exp(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        ensure_state(st, now)
        v = st.data["vip"]
        if _same_day(v.get("get_daily_exp_ts"), now):
            return {"code": 3503, "reason": "daily_exp_today_get", "add_vip_exp": 0,
                    "continuous_login_day": int(v.get("continuous_login_day") or 1), "lv_up": False}
        day = max(1, int(v.get("continuous_login_day") or 1))
        pts = config().get("sign_in_points") or {}
        add = int(pts.get(str(min(day, 5))) or pts.get("5") or 500)
        old_lv, old_exp = int(v.get("vip_lv") or 0), int(v.get("vip_exp") or 0)
        new_exp = old_exp + add
        new_lv = max(old_lv, _level_for_exp(new_exp))
        new_lv = min(new_lv, int(config().get("max_level") or 12))
        before = {"vip_lv": old_lv, "vip_exp": old_exp, "continuous_login_day": day}
        lv_up = new_lv > old_lv
        if lv_up:
            # unclaimed old current level gift becomes uncollected for today
            claimed = v.setdefault("daily_gift_claimed", {})
            old_claimed = (_same_day(claimed.get(str(old_lv)), now)
                           or _same_day(v.get("get_daily_gift_ts"), now)) if old_lv >= 1 else True
            if old_lv >= 1 and not old_claimed:
                v.setdefault("uncollected_daily_gift", {})[str(old_lv)] = now
            v["vip_lv"] = new_lv
            v["vip_upgrade_time"] = now
        v["vip_exp"] = new_exp
        v["get_daily_exp_ts"] = now
        st.save()
        st.audit("vip_daily_exp", category="vip", before=before,
                 after={"vip_lv": int(v["vip_lv"]), "vip_exp": new_exp,
                        "get_daily_exp_ts": now, "lv_up": lv_up},
                 detail={"add_vip_exp": add, "continuous_login_day": day,
                         "uncollected": _uncollected_pairs(v)})
        return {"code": 0, "add_vip_exp": add, "continuous_login_day": day, "lv_up": lv_up,
                "vip": vip_push(st.data)}


def claim_daily_gift(st, lv: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    lv = int(lv or 0)
    with st.lock:
        ensure_state(st, now)
        v = st.data["vip"]
        row = _level(lv)
        if not row or lv < 1 or lv > int(config().get("max_level") or 12):
            return {"code": 3503, "reason": "bad_level"}
        cur_lv = int(v.get("vip_lv") or 0)
        if lv > cur_lv:
            return {"code": 3503, "reason": "level_locked", "vip_lv": cur_lv}
        claimed = v.setdefault("daily_gift_claimed", {})
        if _same_day(claimed.get(str(lv)), now):
            return {"code": 3503, "reason": "already_claimed"}
        if lv == cur_lv:
            if _same_day(v.get("get_daily_gift_ts"), now) and str(lv) not in claimed:
                return {"code": 3503, "reason": "already_claimed"}
        else:
            unc = v.setdefault("uncollected_daily_gift", {})
            if not _same_day(unc.get(str(lv)), now):
                return {"code": 3503, "reason": "not_available"}
        before = {"vip_lv": cur_lv, "lv": lv, "get_daily_gift_ts": int(v.get("get_daily_gift_ts") or 0),
                  "uncollected": _uncollected_pairs(v)}
        rewards, res_add, bag_add = _grant_pairs(st, row.get("free_gift") or [], "vip_daily_gift")
        claimed[str(lv)] = now
        if lv == cur_lv:
            v["get_daily_gift_ts"] = now
        v.get("uncollected_daily_gift", {}).pop(str(lv), None)
        st.save()
        st.audit("vip_daily_gift", category="vip", before=before,
                 after={"vip_lv": cur_lv, "lv": lv, "get_daily_gift_ts": int(v.get("get_daily_gift_ts") or 0),
                        "uncollected": _uncollected_pairs(v)},
                 detail={"rewards": rewards, "lv": lv})
        return {"code": 0, "rewards": rewards, "res_add": res_add, "bag_add": bag_add,
                "get_daily_gift_ts": int(v.get("get_daily_gift_ts") or 0),
                "uncollected": _uncollected_pairs(v), "vip": vip_push(st.data)}


def recover_continuous(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        ensure_state(st, now)
        v = st.data["vip"]
        fz = v.setdefault("frozen", {"state": 0, "frozen_day": 0, "cd_start_ts": 0})
        if int(fz.get("state") or 0) != 2 or int(fz.get("frozen_day") or 0) <= 0:
            return {"code": 3503, "reason": "not_frozen", "frozen": dict(fz)}
        cost = ((config().get("continuous_login") or {}).get("cost") or [[101, 500]])[0]
        cid, cnt = int(cost[0]), int(cost[1])
        if st.res(cid) < cnt:
            return {"code": 51, "reason": "not_enough_currency", "need": cnt, "have": st.res(cid)}
        before = {"frozen": dict(fz), "continuous_login_day": int(v.get("continuous_login_day") or 0)}
        st.spend(cid, cnt)
        st.note_resource_reason(cid, "vip_recover_login")
        day = int(fz.get("frozen_day") or 0)
        v["continuous_login_day"] = day
        v["last_login_day"] = _day(now)
        fz["state"] = 3
        fz["frozen_day"] = 0
        st.save()
        st.audit("vip_recover_login", category="vip", before=before,
                 after={"frozen": dict(fz), "continuous_login_day": day},
                 detail={"cost": [{"id": cid, "count": cnt}]})
        return {"code": 0, "frozen": dict(fz), "continuous_login_day": day,
                "spent_res": [{"id": cid, "count": cnt}], "vip": vip_push(st.data)}


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _push_res(srv, conn, typ, items):
    if items:
        push(srv, conn, "notify_resource_update", {"type": typ, "data": items})


@features.handler("req_vip_get_daily_exp")
def h_daily_exp(srv, conn, req):
    res = get_daily_exp(srv.state)
    if res["code"] != 0:
        return ok(code=res["code"])
    push(srv, conn, "notify_vip_update", res["vip"])
    return ok(add_vip_exp=res["add_vip_exp"], continuous_login_day=res["continuous_login_day"],
              lv_up=res["lv_up"])


@features.handler("req_vip_get_daily_free_gift")
def h_daily_gift(srv, conn, req):
    res = claim_daily_gift(srv.state, int((req or {}).get("lv") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_res(srv, conn, "add", res.get("res_add"))
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    push(srv, conn, "notify_vip_update", res["vip"])
    return ok(rewards=res["rewards"], get_daily_gift_ts=res["get_daily_gift_ts"],
              uncollected_daily_gift=res["uncollected"])


@features.handler("req_vip_recover_continuous_login")
def h_recover(srv, conn, req):
    res = recover_continuous(srv.state)
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_res(srv, conn, "del", res.get("spent_res"))
    push(srv, conn, "notify_vip_update", res["vip"])
    return ok(frozen=res["frozen"], continuous_login_day=res["continuous_login_day"])
