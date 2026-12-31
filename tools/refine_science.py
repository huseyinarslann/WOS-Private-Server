"""Crystal sciences: Firecrystal/Spar (T11) + Refine (T12) research trees.

Config: tools/refine_science_config.json (tools/gen_refine_science_config.py)
from client v1.35.46:
  * firecrystal_technology_config / _conf / _tree  (30 techs, 264 levels)
      FirecrystalScience, unlock module 37 = Furnace 35 + server day 225,
      T11 unlock techs 7007 / 8007 / 9007 (add_type=2, limit_lv=1)
  * refine_technology_config / _conf / _tree        (69 techs, 1662 levels)
      RefineScience, unlock module 45 = Furnace 35 + server day 701,
      T12 unlock techs 10006 / 11006 / 12006 (add_type=2, limit_lv=1);
      x01..x05 weapon/equipment techs (if_weapon=1) have cost_time=0 and
      complete instantly on begin (RefineScienceCtrl.OnReqBeginResearchResponse
      checks GetTechnologyCostTime(tid_lev) > 0).
  * rules: time_convert_price 0.2222..., resource_convert_price + factor 0.0005,
      steel group 106/100082/100083, item_use 5/6 speed-up items
      (result_condition[1] seconds), stop refund 50 %.

Client protocol (spar_/refine_ prefixes are identical in shape):
  req_<t>_science_begin_research {tid_lev, qid}
      -> {code, researchinfo{endtime, qid, cost_time}}
  req_<t>_science_research_speed_up {tid_lev, use_diamond, items[{id,count}]}
      -> {code, give_change[]}
  req_<t>_science_research_complete_immediately {tid_lev} -> {code}
  req_<t>_science_research_stop {tid_lev} -> {code}
  pushes: notify_<t>_science_all_research, notify_<t>_science_research_complete
          {tid_lev}, notify_<t>_science_research_update {tid_lev, researchinfo}
Both trees share the single client queue QueueDefine.QueueType.FirecrystalScience
(= 8): at most one active research across both trees
(FirecrystalAndRefineScienceHelper.GetIsHaveTechnologyResearch).

Rules implemented from the client code:
  * begin: next level only (lev == researched+1 <= limit_lv), precondition
    triples (type 5 building level; type 14 tech level resolved refine first
    then spar fallback - RefineScienceHelper.IsConditionSatisfy), real cost
    payment (resource 102..106 + backpack 100082/100083); insufficient cost ->
    4105 err_reduceitemfail (client refreshes resources); queue busy -> 4206
    (same code as research.py); cost_time == 0 -> instant completion + push.
    Duration uses the shared single-player time scale
    (features_live._build_duration, WOS_BUILD_TIME_SCALE / CAP).
  * speed_up: use_diamond=true buys the remaining time with diamonds
    (ceil(remaining * time_convert_price), 101); otherwise the sent items must
    be Scientific (item_use[5]: 200401..200406) or Common (item_use[6]:
    200101..200106) speed-ups, each worth result_condition[1] seconds; wrong
    type -> 60 err_item_speed_up_type_not_match; missing items -> 51. Partial
    speed-up pushes notify_<t>_science_research_update; finishing pushes
    notify_<t>_science_research_complete.
  * complete_immediately: if tid_lev is the active research -> diamond cost of
    the remaining time (101), finish + push complete.  Otherwise the client
    offers "complete now" only when steel-group items (106/100082/100083,
    client IsInsufficientSteelList) are fully owned: they are consumed, missing
    other resources are bought with diamonds
    (ceil(sum(missing * resource_convert_price) * resource_convert_factor)),
    time is priced ceil(duration * time_convert_price); item 500007 missing
    costs 15 diamonds each.  The tech must be the next level and preconditions
    satisfied.  NOTE: the diamond time price uses the server-scaled duration
    (same basis as finishing an active research); the client dialog estimates
    from the raw config cost_time, so it may display more than is charged.
  * stop: removes the active research and refunds 50 % (floor per cost id).
  * tick / login: due researches complete (state + audit); notify_complete is
    pushed on tick, and notify_<t>_science_all_research is added to login
    pushes only when that tree has persisted state (fresh natural account init
    push count stays 56).

Natural gate: natural accounts need Furnace 35 + server day 225 (spar) /
701 (refine); before that every request returns 3503 with no state/audit
mutation.  Legacy fixtures delegate to the previous features_more handlers.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import features
import features_live
import live_state
from features import ok, push

E_COND = 3503             # err_condition_not_enough_level
E_ITEM = 51               # err_item_not_enough
E_BUSY = 4206             # err_cost_item_fail (single research queue busy)
E_REDUCE_FAIL = 4105      # err_reduceitemfail
E_WRONG_SPEEDUP = 60      # err_item_speed_up_type_not_match

TREES = ("spar", "refine")
STATE_KEY = {"spar": "spar_science", "refine": "refine_science"}
PREFIX = {"spar": "req_spar_science_", "refine": "req_refine_science_"}
NOTIFY = {
    "spar": {
        "all": "notify_spar_science_all_research",
        "complete": "notify_spar_science_research_complete",
        "update": "notify_spar_science_research_update",
    },
    "refine": {
        "all": "notify_refine_science_all_research",
        "complete": "notify_refine_science_research_complete",
        "update": "notify_refine_science_research_update",
    },
}
_OPS = (
    "begin_research",
    "research_complete_immediately",
    "research_stop",
    "research_speed_up",
)
REQ_NAMES = [PREFIX[k] + op for k in TREES for op in _OPS]

_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


# ---------------------------------------------------------------------------
# config helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "refine_science_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _cfg(kind: str) -> dict:
    return config()[kind]


def _rules() -> dict:
    return config()["rules"]


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _now() -> int:
    return int(time.time())


def _res_ids() -> set[str]:
    return {str(int(x)) for x in _rules().get("resource_ids") or []}


def _steel_group() -> set[str]:
    return {str(int(x)) for x in _rules().get("steel_group") or []}


def _diamond_id() -> str:
    return str(int(_rules().get("diamond_id") or 101))


def _speedup_items() -> dict[str, int]:
    out: dict[str, int] = {}
    for _ut, items in (_rules().get("speedup_items") or {}).items():
        for iid, secs in (items or {}).items():
            out[str(int(iid))] = int(secs)
    return out


def _speedup_use_type(iid: str) -> str | None:
    for ut, items in (_rules().get("speedup_items") or {}).items():
        if str(int(iid)) in {str(int(x)) for x in (items or {})}:
            return str(ut)
    return None


# ---------------------------------------------------------------------------
# state helpers (read paths never create empty state keys)
# ---------------------------------------------------------------------------

def ensure(data: dict, kind: str) -> dict:
    key = STATE_KEY[kind]
    s = data.get(key)
    if not isinstance(s, dict):
        s = {}
        data[key] = s
    for f in ("researched", "researching", "done"):
        if not isinstance(s.get(f), dict):
            s[f] = {}
    return s


def _peek(data: dict, kind: str) -> dict | None:
    s = data.get(STATE_KEY[kind])
    return s if isinstance(s, dict) else None


def _has_state(data: dict, kind: str) -> bool:
    s = _peek(data, kind)
    if not s:
        return False
    for f in ("researched", "researching", "done"):
        if isinstance(s.get(f), dict) and s[f]:
            return True
    return False


def _researched_lv(data: dict, kind: str, tid: int) -> int:
    s = _peek(data, kind)
    if not s:
        return 0
    return _int((s.get("researched") or {}).get(str(int(tid))))


def _tech_lv(data: dict, ident: int) -> int:
    """RefineScienceHelper.IsConditionSatisfy: refine level first, fall back
    to FirecrystalScienceHelper.GetTechnologyLv when refine has 0."""
    v = _researched_lv(data, "refine", ident)
    if v == 0:
        v = _researched_lv(data, "spar", ident)
    return v


def _active_any(data: dict, now: int):
    """(kind, tid_lev, info) of the active research across both trees."""
    for kind in TREES:
        s = _peek(data, kind)
        if not s:
            continue
        for tl, info in (s.get("researching") or {}).items():
            if isinstance(info, dict) and _int(info.get("endtime")) > now:
                return kind, _int(tl), info
    return None


def natural_unlocked(data: dict, kind: str, now: int | None = None) -> bool:
    import unlock_module
    now = _now() if now is None else int(now)
    op = _cfg(kind).get("open") or {}
    furnace = _int(((data.get("buildings") or {}).get("301") or {}).get("lv"))
    day = unlock_module.server_day(data, now)
    return furnace >= _int(op.get("furnace")) and day >= _int(op.get("day"))


SOLDIER_TIER_TECH = {
    (1, 11): ("spar", 7007), (2, 11): ("spar", 8007), (3, 11): ("spar", 9007),
    (1, 12): ("refine", 10006), (2, 12): ("refine", 11006), (3, 12): ("refine", 12006),
}


def researched_level(data: dict, kind: str, tid: int) -> int:
    return _researched_lv(data, kind, tid)


def soldier_tier_unlocked(data: dict, prefix: int, tier: int) -> bool:
    """Client GetIsUnlockSoldierT11/T12: a soldier tier is unlocked when the
    crystal science unlock tech (add_type=2) of that army type is researched
    (level > 0).  T1..T10 are not part of the crystal trees (always True)."""
    pair = SOLDIER_TIER_TECH.get((int(prefix), int(tier)))
    if pair is None:
        return True
    return _researched_lv(data, pair[0], pair[1]) > 0


def combat_power(data: dict) -> int:
    """Client RefineScienceCtrl:GetSciencePower: sum of add_combat for
    tid*100+level of every researched technology (refine + spar)."""
    total = 0
    for kind in TREES:
        s = _peek(data, kind)
        if not s:
            continue
        levels = _cfg(kind).get("levels") or {}
        for tid, lev in (s.get("researched") or {}).items():
            row = levels.get(str(_int(tid) * 100 + _int(lev)))
            if row:
                total += _int(row.get("add_combat"))
    return total


# ---------------------------------------------------------------------------
# inventory helpers
# ---------------------------------------------------------------------------

def _have(st, iid: str) -> int:
    if iid in _res_ids():
        return st.res(iid)
    return st.item_count(iid)


def _spend_delta(st, iid: str, n: int, reason: str):
    """Deduct n>0 from resources or backpack; returns wire delta entry."""
    if iid in _res_ids():
        st.spend(iid, n)
        st.note_resource_reason(iid, reason)
    else:
        st.add_item(iid, -n)
    return {"id": int(iid), "count": n}


def _gain_delta(st, iid: str, n: int, reason: str):
    if iid in _res_ids():
        st.add_res(iid, n)
        st.note_resource_reason(iid, reason)
    else:
        st.add_item(iid, n)
    return {"id": int(iid), "count": n}


def _split_deltas(pairs: list[dict]) -> tuple[list[dict], list[dict]]:
    res_ids = _res_ids()
    res = [x for x in pairs if str(x["id"]) in res_ids]
    bag = [x for x in pairs if str(x["id"]) not in res_ids]
    return res, bag


def _push_deltas(srv, conn, kind_deltas: list[dict], reason: str | None = None):
    """Push resource / backpack add|del deltas to the client."""
    if not kind_deltas:
        return
    # split by kind: "del" or "add"
    for typ in ("del", "add"):
        xs = [x for x in kind_deltas if x.get("kind") == typ]
        if not xs:
            continue
        res, bag = _split_deltas(xs)
        if res:
            push(srv, conn, "notify_resource_update",
                 {"type": typ, "data": [{"id": x["id"], "count": x["count"]} for x in res]})
        if bag:
            push(srv, conn, "notify_backpack_update",
                 {"type": typ, "data": [{"id": x["id"], "count": x["count"]} for x in bag]})


# ---------------------------------------------------------------------------
# pricing (client ResHelper / RefineScienceHelper.GetResearchNeedDiamond)
# ---------------------------------------------------------------------------

def diamond_by_time(seconds: int) -> int:
    if seconds <= 0:
        return 0
    return int(math.ceil(int(seconds) * float(_rules()["time_convert_price"])))


def diamond_by_res(missing: dict[str, int]) -> int:
    price = {str(k): float(v) for k, v in (_rules().get("resource_convert_price") or {}).items()}
    total = 0.0
    for k, cnt in missing.items():
        if cnt > 0 and str(k) in price:
            total += float(cnt) * price[str(k)]
    if total <= 0:
        return 0
    return int(math.ceil(total * float(_rules()["resource_convert_factor"])))


def _scaled_duration(st, base: int) -> int:
    if base <= 0:
        return 0
    return features_live._build_duration(int(base), st.data, "science_speed_up")


# ---------------------------------------------------------------------------
# preconditions / completion
# ---------------------------------------------------------------------------

def _pre_ok(st, lv: dict) -> bool:
    data = st.data
    for pre in lv.get("preconditions") or []:
        if len(pre) != 3:
            return False
        ptype, ident, need = _int(pre[0]), _int(pre[1]), _int(pre[2])
        if ptype == 5:  # building level (337 = WarCollege)
            if st.building_level(ident) < need:
                return False
        elif ptype == 14:  # technology (refine first, then firecrystal fallback)
            if _tech_lv(data, ident) < need:
                return False
        else:
            return False  # unknown condition type -> unmet
    return True


def _complete_entry(st, kind: str, s: dict, tid_lev: int, now: int,
                    via: str, extra: dict | None = None) -> int:
    import unlock_module
    tid, lev = tid_lev // 100, tid_lev % 100
    cur = _int((s.get("researched") or {}).get(str(tid)))
    new = max(cur, lev)
    s["researched"][str(tid)] = new
    s["done"][str(tid_lev)] = 1
    detail = {"kind": kind, "via": via,
              "server_day": unlock_module.server_day(st.data, now)}
    if extra:
        detail.update(extra)
    st.audit("%s_science_complete" % kind, category="science",
             before={"tid": tid, "lev": cur},
             after={"tid": tid, "lev": new, "tid_lev": int(tid_lev)},
             detail=detail)
    return new


def _push_power(srv, conn, now: int):
    try:
        push(srv, conn, "notify_player_power_update",
             live_state.power_update(srv.state.data, now))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# finishing due research (tick + login recovery)
# ---------------------------------------------------------------------------

def _finish_due_locked(st, now: int) -> list[tuple[str, int]]:
    done: list[tuple[str, int]] = []
    changed = False
    for kind in TREES:
        s = _peek(st.data, kind)
        if not s:
            continue
        rs = s.get("researching")
        if not isinstance(rs, dict):
            continue
        for tl in list(rs.keys()):
            info = rs.get(tl)
            if not isinstance(info, dict):
                rs.pop(tl, None)
                changed = True
                continue
            if _int(info.get("endtime")) > now:
                continue
            rs.pop(tl, None)
            _complete_entry(st, kind, s, _int(tl), now, via="timer")
            changed = True
            done.append((kind, _int(tl)))
    if changed:
        st.save()
    return done


def finish_due(st, now: int) -> list[tuple[str, int]]:
    with st.lock:
        return _finish_due_locked(st, now)


def tick(srv, conn, now: int | None = None) -> int:
    st = srv.state
    now = _now() if now is None else int(now)
    done = finish_due(st, now)
    for kind, tl in done:
        push(srv, conn, NOTIFY[kind]["complete"], {"tid_lev": tl})
    if done:
        _push_power(srv, conn, now)
    return len(done)


def push_payload(data: dict, kind: str) -> dict:
    s = _peek(data, kind) or {}
    researched = []
    for tid, lev in sorted((s.get("researched") or {}).items(),
                           key=lambda kv: _int(kv[0])):
        try:
            if _int(lev) > 0:
                researched.append({"tid": _int(tid), "lev": _int(lev)})
        except (TypeError, ValueError):
            continue
    researching = []
    for tl, info in sorted((s.get("researching") or {}).items(),
                           key=lambda kv: _int(kv[0])):
        if not isinstance(info, dict):
            continue
        researching.append({
            "tid_lev": _int(tl),
            "endtime": {
                "endtime": _int(info.get("endtime")),
                "qid": _int(info.get("qid")),
                "cost_time": _int(info.get("cost_time")),
            },
        })
    return {"researched": researched, "researching": researching}


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Login pushes: finish due research (offline progress) and report the
    persisted tree state only for trees that actually have state."""
    now = _now() if now is None else int(now)
    st = state
    with st.lock:
        finish_due(st, now)
    out: list[tuple[str, dict]] = []
    for kind in TREES:
        if _has_state(st.data, kind):
            out.append((NOTIFY[kind]["all"], push_payload(st.data, kind)))
    return out


# ---------------------------------------------------------------------------
# request handlers
# ---------------------------------------------------------------------------

def _begin(srv, conn, kind: str, req: dict, now: int):
    st = srv.state
    tid_lev = _int(req.get("tid_lev"))
    qid = _int(req.get("qid"))
    if qid <= 0:
        qid = 1  # server does not persist a qtype-8 queue entry; mirror research.py
    cfg = _cfg(kind)
    lv = (cfg.get("levels") or {}).get(str(tid_lev))
    if not isinstance(lv, dict):
        return ok(code=E_COND)
    tid, lev = _int(lv.get("tid")), _int(lv.get("lev"))
    tech = (cfg.get("tech") or {}).get(str(tid)) or {}
    deltas: list[dict] = []
    instant = False
    with st.lock:
        s0 = _peek(st.data, kind) or {}
        if _active_any(st.data, now):
            return ok(code=E_BUSY)
        cur = _int((s0.get("researched") or {}).get(str(tid)))
        if cur >= lev or lev != cur + 1 or lev > _int(tech.get("limit_lv")):
            return ok(code=E_COND)
        if not _pre_ok(st, lv):
            return ok(code=E_COND)
        cost = {str(int(k)): _int(v) for k, v in (lv.get("cost") or {}).items()}
        for k, v in cost.items():
            if _have(st, k) < v:
                return ok(code=E_REDUCE_FAIL)
        s = ensure(st.data, kind)
        reason = "%s_science_begin" % kind
        for k, v in cost.items():
            if v <= 0:
                continue
            deltas.append(dict(_spend_delta(st, k, v, reason), kind="del"))
        base = _int(lv.get("cost_time"))
        if base <= 0:
            _complete_entry(st, kind, s, tid_lev, now, via="instant",
                            extra={"cost": cost})
            st.save()
            instant = True
        else:
            duration = _scaled_duration(st, base)
            info = {
                "endtime": now + duration,
                "qid": qid,
                "cost_time": duration,
                "_paid": cost,
                "_base_time": base,
            }
            s["researching"][str(tid_lev)] = info
            st.save()
            st.audit("%s_science_start" % kind, category="science",
                     before={"tid": tid, "lev": cur},
                     after={"tid": tid, "lev": lev, "tid_lev": tid_lev,
                            "endtime": now + duration, "cost": cost},
                     detail={"kind": kind, "qid": qid, "base_time": base,
                             "duration": duration})
    _push_deltas(srv, conn, deltas)
    if instant:
        push(srv, conn, NOTIFY[kind]["complete"], {"tid_lev": tid_lev})
        _push_power(srv, conn, now)
        return ok()
    public = {k: v for k, v in info.items() if not k.startswith("_")}
    return ok(researchinfo=public)


def _speed_up(srv, conn, kind: str, req: dict, now: int):
    st = srv.state
    tid_lev = _int(req.get("tid_lev"))
    use_diamond = bool(req.get("use_diamond"))
    items = req.get("items") or []
    deltas: list[dict] = []
    completed = False
    update_payload = None
    with st.lock:
        s = _peek(st.data, kind)
        info = ((s or {}).get("researching") or {}).get(str(tid_lev)) if s else None
        if not isinstance(info, dict):
            return ok(code=E_COND)
        remaining = max(0, _int(info.get("endtime")) - now)
        if remaining <= 0:
            s["researching"].pop(str(tid_lev), None)
            _complete_entry(st, kind, s, tid_lev, now, via="speedup_due")
            st.save()
            completed = True
        elif use_diamond:
            cost_d = diamond_by_time(remaining)
            if cost_d > 0 and st.res(_diamond_id()) < cost_d:
                return ok(code=E_ITEM)
            if cost_d > 0:
                st.spend(_diamond_id(), cost_d)
                st.note_resource_reason(_diamond_id(), "%s_science_diamond_finish" % kind)
                deltas.append({"id": int(_diamond_id()), "count": cost_d, "kind": "del"})
            s["researching"].pop(str(tid_lev), None)
            _complete_entry(st, kind, s, tid_lev, now, via="diamond_time",
                            extra={"diamonds": cost_d, "remaining": remaining})
            st.save()
            completed = True
        else:
            if not items:
                return ok(code=E_ITEM)
            allowed = _speedup_items()
            use: list[tuple[str, int]] = []
            total_secs = 0
            for it in items:
                if not isinstance(it, dict):
                    return ok(code=E_WRONG_SPEEDUP)
                iid = _int(it.get("id"))
                cnt = _int(it.get("count"))
                if iid <= 0 or cnt <= 0:
                    return ok(code=E_WRONG_SPEEDUP)
                if str(iid) not in allowed:
                    return ok(code=E_WRONG_SPEEDUP)
                use.append((str(iid), cnt))
                total_secs += cnt * int(allowed[str(iid)])
            # merge duplicates (same id sent twice) before stock check
            merged: dict[str, int] = {}
            for iid, cnt in use:
                merged[iid] = merged.get(iid, 0) + cnt
            for iid, cnt in merged.items():
                if st.item_count(iid) < cnt:
                    return ok(code=E_ITEM)
            reason = "%s_science_speedup" % kind
            for iid, cnt in merged.items():
                st.add_item(iid, -cnt)
                deltas.append({"id": int(iid), "count": cnt, "kind": "del"})
            if total_secs >= remaining:
                s["researching"].pop(str(tid_lev), None)
                _complete_entry(st, kind, s, tid_lev, now, via="speedup_items",
                                extra={"items": merged, "seconds": total_secs,
                                       "qid": _int(info.get("qid"))})
                st.save()
                completed = True
            else:
                new_end = _int(info.get("endtime")) - total_secs
                info["endtime"] = new_end
                st.save()
                st.audit("%s_science_speedup" % kind, category="science",
                         after={"tid_lev": tid_lev, "endtime": new_end,
                                "seconds": total_secs},
                         detail={"kind": kind, "items": merged,
                                 "qid": _int(info.get("qid"))})
                update_payload = {"tid_lev": tid_lev, "researchinfo": {
                    "endtime": new_end, "qid": _int(info.get("qid")),
                    "cost_time": _int(info.get("cost_time"))}}
    _push_deltas(srv, conn, deltas)
    if completed:
        push(srv, conn, NOTIFY[kind]["complete"], {"tid_lev": tid_lev})
        _push_power(srv, conn, now)
    elif update_payload is not None:
        push(srv, conn, NOTIFY[kind]["update"], update_payload)
    return ok(give_change=[])


def _complete_immediately(srv, conn, kind: str, req: dict, now: int):
    st = srv.state
    tid_lev = _int(req.get("tid_lev"))
    cfg = _cfg(kind)
    lv = (cfg.get("levels") or {}).get(str(tid_lev))
    if not isinstance(lv, dict):
        return ok(code=E_COND)
    tid, lev = _int(lv.get("tid")), _int(lv.get("lev"))
    tech = (cfg.get("tech") or {}).get(str(tid)) or {}
    deltas: list[dict] = []
    with st.lock:
        s0 = _peek(st.data, kind) or {}
        info = (s0.get("researching") or {}).get(str(tid_lev))
        if isinstance(info, dict):
            s = ensure(st.data, kind)
            # Case A: finish the active research with diamonds for remaining time
            remaining = max(0, _int(info.get("endtime")) - now)
            cost_d = diamond_by_time(remaining)
            if cost_d > 0:
                if st.res(_diamond_id()) < cost_d:
                    return ok(code=E_ITEM)
                st.spend(_diamond_id(), cost_d)
                st.note_resource_reason(_diamond_id(),
                                        "%s_science_complete_immediately" % kind)
                deltas.append({"id": int(_diamond_id()), "count": cost_d, "kind": "del"})
            s["researching"].pop(str(tid_lev), None)
            _complete_entry(st, kind, s, tid_lev, now, via="diamond_time",
                            extra={"diamonds": cost_d, "remaining": remaining})
            st.save()
        else:
            # Case B: instant-complete purchase for the next level
            cur = _int((s0.get("researched") or {}).get(str(tid)))
            if cur >= lev or lev != cur + 1 or lev > _int(tech.get("limit_lv")):
                return ok(code=E_COND)
            if not _pre_ok(st, lv):
                return ok(code=E_COND)
            cost = {str(int(k)): _int(v) for k, v in (lv.get("cost") or {}).items()}
            steel = _steel_group()
            price = {str(k): float(v) for k, v in
                     (_rules().get("resource_convert_price") or {}).items()}
            special = "500007"
            special_dia = _int(_rules().get("steel_item_diamond"), 15)
            missing: dict[str, int] = {}
            # steel group must be fully owned (client IsInsufficientSteelList)
            for k, v in cost.items():
                if k in steel and _have(st, k) < v:
                    return ok(code=E_ITEM)
            for k, v in cost.items():
                if k in steel:
                    continue
                have = _have(st, k)
                if have < v:
                    miss = v - have
                    if k != special and k not in price:
                        return ok(code=E_ITEM)  # cannot buy this item with diamonds
                    missing[k] = miss
            base = _int(lv.get("cost_time"))
            duration = _scaled_duration(st, base)
            cost_d = diamond_by_time(duration) + diamond_by_res(
                {k: v for k, v in missing.items() if k != special}) \
                + int(math.ceil(missing.get(special, 0) * special_dia))
            if cost_d > 0 and st.res(_diamond_id()) < cost_d:
                return ok(code=E_ITEM)
            s = ensure(st.data, kind)
            # pay: steel group + owned parts of other costs from inventory
            reason = "%s_science_complete_immediately" % kind
            paid: dict[str, int] = {}
            for k, v in cost.items():
                if v <= 0:
                    continue
                take = v if k in steel else min(_have(st, k), v)
                if take > 0:
                    deltas.append(dict(_spend_delta(st, k, take, reason), kind="del"))
                    paid[k] = take
            if cost_d > 0:
                st.spend(_diamond_id(), cost_d)
                st.note_resource_reason(_diamond_id(), reason)
                deltas.append({"id": int(_diamond_id()), "count": cost_d, "kind": "del"})
            _complete_entry(st, kind, s, tid_lev, now, via="instant_buy",
                            extra={"diamonds": cost_d, "cost": cost,
                                   "paid_inventory": paid, "missing": missing,
                                   "duration": duration})
            st.save()
    _push_deltas(srv, conn, deltas)
    push(srv, conn, NOTIFY[kind]["complete"], {"tid_lev": tid_lev})
    _push_power(srv, conn, now)
    return ok()


def _stop(srv, conn, kind: str, req: dict, now: int):
    st = srv.state
    tid_lev = _int(req.get("tid_lev"))
    pct = _int(_cfg(kind).get("stop_return"), 50)
    deltas: list[dict] = []
    with st.lock:
        s = _peek(st.data, kind)
        info = ((s or {}).get("researching") or {}).get(str(tid_lev)) if s else None
        if not isinstance(info, dict):
            return ok(code=E_COND)
        s["researching"].pop(str(tid_lev), None)
        paid = info.get("_paid") or {}
        refunded: dict[str, int] = {}
        reason = "%s_science_stop_refund" % kind
        for k, v in paid.items():
            amt = int(_int(v) * pct // 100)
            if amt <= 0:
                continue
            refunded[str(int(k))] = amt
            deltas.append(dict(_gain_delta(st, str(int(k)), amt, reason), kind="add"))
        st.save()
        st.audit("%s_science_stop" % kind, category="science",
                 after={"tid_lev": tid_lev},
                 detail={"kind": kind, "refund_pct": pct, "refunded": refunded,
                         "qid": _int(info.get("qid"))})
    _push_deltas(srv, conn, deltas)
    return ok()


# ---------------------------------------------------------------------------
# dispatch / registration
# ---------------------------------------------------------------------------

def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    req = req or {}
    kind = "spar" if name.startswith(PREFIX["spar"]) else "refine"
    if not st.data.get("natural_start"):
        # legacy fixtures keep the previous features_more handlers
        orig = _ORIG.get(name)
        return orig(srv, conn, req) if orig is not None else ok(code=E_COND)
    now = _now()
    if not natural_unlocked(st.data, kind, now):
        return ok(code=E_COND)
    # finish anything whose timer already elapsed before handling the request
    for dk, tl in finish_due(st, now):
        push(srv, conn, NOTIFY[dk]["complete"], {"tid_lev": tl})
        _push_power(srv, conn, now)
    op = name[len(PREFIX[kind]):]
    if op == "begin_research":
        return _begin(srv, conn, kind, req, now)
    if op == "research_speed_up":
        return _speed_up(srv, conn, kind, req, now)
    if op == "research_complete_immediately":
        return _complete_immediately(srv, conn, kind, req, now)
    if op == "research_stop":
        return _stop(srv, conn, kind, req, now)
    return ok(code=E_COND)


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in REQ_NAMES:
    features.HANDLERS[_n] = _make_handler(_n)
