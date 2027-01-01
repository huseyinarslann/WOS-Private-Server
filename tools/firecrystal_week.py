"""Firecrystal Science Week ("Firecrystal Week", activity family 30311-30315).

Config: tools/firecrystal_week_config.json (gen_firecrystal_week_config.py)
from client v1.35.46:
  * firecrystal_mission_config: integral_id 277, lock_condition [5,337,1]
    (BuildingUnlock: building 337 War Academy level >= 1)
  * firecrystal_mission_group: 4 groups (order 1..4) chosen in descending order
    from the server open day at Monday 00:00 UTC + optional Timestamp condition
    (type 39, ts < server_time): groups 1 [225,322] gift 300279, 3 [323,700]
    +ts gift 300280, 4 [701,99999] +ts gift 300350, 2 [323,9999] fallback
    gift 300280; none matching -> (group 1, gift 0).
  * firecrystal_mission_progress: 4 chests per group (array ids 1..16) at
    integral 2/4/6/8 (reward 100083 or steel 106).
  * firecrystal_mission_reward: 4 groups x 9 tasks 1319412..1319420:
    free reward [277 x1 integral, 100083 x10/13/13/18]; paid extra_reward
    [100083 x same, 106 x4000/6000/12000/8000].
  * basic_task_config category 33 tasks:
      105 login days (1/3/5), 134 intel missions (10/20/40),
      160 Polar Terrors defeated (5/15/30).
  * client errors: 40171 err_firecrystal_repeat_purchase (weekly cash gift, not
    exposed), 40172 err_firecrystal_already_rewarded, 40173
    err_firecrystal_no_rewarded_chest, 901 err_quest_unfinish, 3503 locked /
    invalid.

Protocol (FirecrystalScienceTaskCtrl):
  notify_firecrystal_quests {quests *quest(id), finishs *firecrystal_quest_reward(id),
      integral, rewarded_chest_ids[], is_pay}
  notify_update_firecrystal_quest {quest{id, progress}}
  notify_update_firecrystal_integral {integral}
  req_get_firecrystal_quest_award {quest_ids[]}
      -> {code, reward_types *pair_int_int(), finish_infos *firecrystal_quest_reward(id)}
  req_get_firecrystal_chest_award {} -> {code, rewarded_chest_ids[]}

State data["firecrystal_week"] = {week_start (Monday 00:00 UTC), progress:{tid:int},
  finishs:{tid:{is_free_rewarded,is_pay_rewarded}}, integral:int,
  rewarded_chest_ids:[int], is_pay:bool, login_days:[utc_day_index]}.
Weekly reset Monday 00:00 UTC (client NextMondayZeroTime; server utc_offset 0).

Hooks:
  * tick (server process_payload before every request): weekly reset + audit,
    counts the first active request of each UTC day for task_type 105 (login
    days) and pushes notify_update_firecrystal_quest.
  * radar.h_intel_receive / h_intel_receive_onekey: on_daily_progress(...,
    "intel_mission", 1/len(ids)) -> task_type 134, pushes updates.
  * features_live world march Polar Terror victory: on_daily_progress(...,
    "defeat_polar_terror", 1) -> task_type 160, pushes updates.
  * init_pushes: notify_firecrystal_quests when natural + building 337 lv>=1
    (fresh accounts stay at 56 pushes; locked natural accounts get no push and
    all endpoints return 3503 without state/audit).
  * The weekly paid gift (gift_id in mission_group) is a real-money PayCtrl/
    GiftCtrl purchase with no game protocol; is_pay stays false. If is_pay is
    ever true (future payment integration), extra_reward claims work.

Legacy fixtures (no natural_start) delegate to the previous features_more
handlers; initial legacy behaviour is unchanged.

ESTIMATED: login days count any first active request of a UTC day (guide says
"cumulative login days"; exact login clock not distinguishable from activity).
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
E_UNFINISH = 901
E_ALREADY = 40172
E_NO_CHEST = 40173

REQ_NAMES = ("req_get_firecrystal_quest_award", "req_get_firecrystal_chest_award")
_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CACHE_STATE = None  # unused


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "firecrystal_week_config.json"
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


# ---------------------------------------------------------------------------
# calendar / unlock / group selection
# ---------------------------------------------------------------------------

def week_start(now: int | None = None) -> int:
    """Monday 00:00 UTC (Unix timestamp) of the week containing now."""
    now = _now() if now is None else int(now)
    day = now - (now % 86400)
    wd = time.gmtime(now).tm_wday  # Monday=0
    return day - wd * 86400


def unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return False
    if event_force.enabled(data):
        return True
    lock = (config().get("mission") or {}).get("lock") or {}
    bid = _int(lock.get("bid"), 337)
    lv = _int(lock.get("lv"), 1)
    b = (data.get("buildings") or {}).get(str(bid)) or {}
    return _int(b.get("lv")) >= lv


def _cond2_ok(c2: list, now: int) -> bool:
    if not c2:
        return True
    if len(c2) >= 2 and _int(c2[0]) == 39:  # Timestamp: ts < server_time
        return int(now) > _int(c2[1])
    return False


def current_group(data: dict, now: int | None = None) -> dict:
    """Mirror FirecrystalScienceTaskHelper.GetMissionGroup: descending order,
    Monday-zero BattleFieldOpenDay in [lo, hi], condition_2 timestamp met.
    Falls back to (group 1, gift 0)."""
    now = _now() if now is None else int(now)
    try:
        import unlock_module
        day = unlock_module.server_day(data, week_start(now))
    except Exception:  # noqa: BLE001
        day = 1
    rows = sorted(config().get("groups") or [], key=lambda g: -_int(g.get("order")))
    for g in rows:
        c = g.get("condition") or []
        if len(c) >= 2 and _int(c[0]) <= day <= _int(c[1]) and _cond2_ok(g.get("condition_2") or [], now):
            return dict(g)
    return {"group_id": 1, "order": 0, "gift_id": 0, "condition": [], "condition_2": []}


def active_tasks(group_id: int) -> list[dict]:
    cfg = config()
    rw = (cfg.get("rewards") or {}).get(str(group_id)) or {}
    out = []
    for tid in sorted((int(x) for x in rw.keys())):
        t = (cfg.get("tasks") or {}).get(str(tid)) or {}
        if not t:
            continue
        out.append({"id": tid, "task_type": _int(t.get("task_type")),
                    "num": max(1, _int(t.get("num"), 1)),
                    "des": t.get("des", ""), "jump": t.get("jump") or []})
    return out


def group_chests(group_id: int) -> list[dict]:
    rows = []
    for k, r in (config().get("progress") or {}).items():
        if _int(r.get("group_id")) == int(group_id):
            rows.append(dict(r))
    rows.sort(key=lambda r: _int(r.get("id")))
    return rows


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _new_state(wk: int) -> dict:
    return {"week_start": int(wk), "progress": {}, "finishs": {}, "integral": 0,
            "rewarded_chest_ids": [], "is_pay": False, "login_days": []}


def _peek(data: dict, now: int) -> dict | None:
    s = data.get("firecrystal_week")
    if not isinstance(s, dict):
        return None
    if _int(s.get("week_start")) != week_start(now):
        return None
    return s


def _ensure_locked(st, now: int) -> tuple[dict, dict | None]:
    """Ensure the current week state exists; returns (state, reset_info or None).
    Caller holds st.lock."""
    wk = week_start(now)
    s = st.data.get("firecrystal_week")
    old_week = None
    if isinstance(s, dict):
        old_week = _int(s.get("week_start"))
    if not isinstance(s, dict) or old_week != wk:
        old_snapshot = None
        if isinstance(s, dict):
            old_snapshot = {"week_start": old_week,
                            "integral": _int(s.get("integral")),
                            "claimed_tasks": len(s.get("finishs") or {}),
                            "rewarded_chests": list(s.get("rewarded_chest_ids") or []),
                            "login_days": len(s.get("login_days") or [])}
        s = _new_state(wk)
        st.data["firecrystal_week"] = s
        st.save()
        if old_snapshot is not None:
            st.audit("firecrystal_week_reset", category="firecrystal_week",
                     before=old_snapshot,
                     after={"week_start": wk, "integral": 0, "claimed_tasks": 0,
                            "rewarded_chests": [], "login_days": 0},
                     detail={"new_week_start": wk})
        return s, (old_snapshot if old_snapshot is not None else None)
    # normalise missing fields from older snapshots
    for k, dv in (("progress", {}), ("finishs", {}), ("rewarded_chest_ids", []),
                  ("login_days", [])):
        if not isinstance(s.get(k), type(dv)):
            s[k] = dv
    s["integral"] = _int(s.get("integral"))
    s["is_pay"] = bool(s.get("is_pay"))
    return s, None


def ensure_state(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        s, _ = _ensure_locked(st, now)
        return s


def _finish_flags(s: dict, tid: int) -> tuple[bool, bool]:
    f = (s.get("finishs") or {}).get(str(int(tid))) or {}
    return bool(f.get("is_free_rewarded")), bool(f.get("is_pay_rewarded"))


# ---------------------------------------------------------------------------
# read-only payload / init push
# ---------------------------------------------------------------------------

def payload(data: dict, now: int | None = None) -> dict | None:
    """notify_firecrystal_quests payload (read-only)."""
    now = _now() if now is None else int(now)
    if not unlocked(data):
        return None
    wk = week_start(now)
    s = data.get("firecrystal_week")
    if not isinstance(s, dict) or _int(s.get("week_start")) != wk:
        s = _new_state(wk)
    g = current_group(data, now)
    gid = _int(g.get("group_id"), 1)
    quests = []
    finishs = []
    for t in active_tasks(gid):
        tid = t["id"]
        p = _int((s.get("progress") or {}).get(str(tid)))
        free, pay = _finish_flags(s, tid)
        if free or pay:
            finishs.append({"id": tid, "is_free_rewarded": free, "is_pay_rewarded": pay})
        elif p > 0:
            quests.append({"id": tid, "progress": p})
    return {
        "quests": quests,
        "finishs": finishs,
        "integral": _int(s.get("integral")),
        "rewarded_chest_ids": sorted(_int(x) for x in (s.get("rewarded_chest_ids") or [])
                                     if _int(x) > 0),
        "is_pay": bool(s.get("is_pay")),
    }


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    now = _now() if now is None else int(now)
    pl = payload(state.data, now)
    if pl is None:
        return []
    return [("notify_firecrystal_quests", pl)]


# ---------------------------------------------------------------------------
# tick: weekly reset + login-day task progress
# ---------------------------------------------------------------------------

def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    if not st.data.get("natural_start") or not unlocked(st.data):
        return False
    fw_full = None
    fw_updates: list[dict] = []
    changed = False
    with st.lock:
        s, reset_info = _ensure_locked(st, now)
        if reset_info is not None:
            changed = True
        today = int(now) // 86400
        days = s.setdefault("login_days", [])
        if today not in [int(x) for x in days]:
            days.append(today)
            g = current_group(st.data, now)
            gid = _int(g.get("group_id"), 1)
            n_days = len(days)
            before = {}
            after = {}
            for t in active_tasks(gid):
                if _int(t.get("task_type")) != 105:
                    continue
                tid = t["id"]
                old = _int((s.get("progress") or {}).get(str(tid)))
                new = min(_int(t.get("num"), 1), max(old, n_days))
                if new != old:
                    s.setdefault("progress", {})[str(tid)] = new
                    before[str(tid)] = old
                    after[str(tid)] = new
                    fw_updates.append({"id": tid, "progress": new})
            st.save()
            st.audit("firecrystal_week_login_day", category="firecrystal_week",
                     before={"login_days": n_days - 1, "progress": before},
                     after={"login_days": n_days, "progress": after},
                     detail={"week_start": week_start(now), "utc_day": today,
                             "group_id": gid, "changes": fw_updates})
            changed = True
        if reset_info is not None:
            # full payload after login-day progress so a Monday reset includes it
            fw_full = payload(st.data, now)
    if fw_full:
        push(srv, conn, "notify_firecrystal_quests", fw_full)
    else:
        for upd in fw_updates:
            push(srv, conn, "notify_update_firecrystal_quest", {"quest": upd})
    return changed


# ---------------------------------------------------------------------------
# daily hooks: intel missions (134) and Polar Terrors (160)
# ---------------------------------------------------------------------------

_HOOK_TYPES = {"intel_mission": 134, "defeat_polar_terror": 160}


def on_daily_progress(st, hook: str, amount: int, now: int | None = None) -> list[dict]:
    """Advance the active group tasks of task_type 134 (intel_mission) or 160
    (defeat_polar_terror). Returns [{"id": tid, "progress": new}] changes for
    notify_update_firecrystal_quest pushes."""
    ttype = _HOOK_TYPES.get(str(hook))
    amount = _int(amount)
    if ttype is None or amount <= 0:
        return []
    if not st.data.get("natural_start") or not unlocked(st.data):
        return []
    now = _now() if now is None else int(now)
    changes: list[dict] = []
    with st.lock:
        s, _ = _ensure_locked(st, now)
        g = current_group(st.data, now)
        gid = _int(g.get("group_id"), 1)
        before = {}
        after = {}
        for t in active_tasks(gid):
            if _int(t.get("task_type")) != ttype:
                continue
            tid = t["id"]
            old = _int((s.get("progress") or {}).get(str(tid)))
            new = min(_int(t.get("num"), 1), old + amount)
            if new > old:
                s.setdefault("progress", {})[str(tid)] = new
                before[str(tid)] = old
                after[str(tid)] = new
                changes.append({"id": tid, "progress": new})
        if changes:
            st.save()
            st.audit("firecrystal_week_progress", category="firecrystal_week",
                     before={"progress": before}, after={"progress": after},
                     detail={"hook": hook, "task_type": ttype, "amount": amount,
                             "week_start": week_start(now), "group_id": gid,
                             "changes": changes})
    return changes


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    orig = _ORIG.get(name)
    return orig(srv, conn, req) if orig is not None else ok()


def _merge_adds(adds: list) -> list:
    totals: dict = {}
    order: list = []
    for a in adds or []:
        if not isinstance(a, dict):
            continue
        iid, cnt = _int(a.get("id")), _int(a.get("count"))
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": i, "count": totals[i]} for i in order]


def _push_grant(srv, conn, res_add: list, bag_add: list) -> None:
    res_add = _merge_adds(res_add)
    bag_add = _merge_adds(bag_add)
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def h_req_get_firecrystal_quest_award(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _legacy("req_get_firecrystal_quest_award", srv, conn, req)
    if not unlocked(st.data):
        return ok(code=E_COND)
    req = req or {}
    raw_ids = req.get("quest_ids") or []
    if not isinstance(raw_ids, (list, tuple)):
        raw_ids = [raw_ids]
    qids = []
    for x in raw_ids:
        qid = _int(x)
        if qid and qid not in qids:
            qids.append(qid)
    if not qids:
        return ok(code=E_COND)
    now = _now()
    cfg = config()
    integral_id = _int((cfg.get("mission") or {}).get("integral_id"), 277)
    with st.lock:
        s, _ = _ensure_locked(st, now)
        g = current_group(st.data, now)
        gid = _int(g.get("group_id"), 1)
        tasks = {t["id"]: t for t in active_tasks(gid)}
        rws = (cfg.get("rewards") or {}).get(str(gid)) or {}
        # validate atomically
        plan = []
        for qid in qids:
            t = tasks.get(qid)
            if not t or str(qid) not in rws:
                return ok(code=E_COND)
            p = _int((s.get("progress") or {}).get(str(qid)))
            if p < _int(t.get("num"), 1):
                return ok(code=E_UNFINISH)
            free_claimed, pay_claimed = _finish_flags(s, qid)
            can_free = not free_claimed
            can_pay = bool(s.get("is_pay")) and not pay_claimed
            if not can_free and not can_pay:
                return ok(code=E_ALREADY)
            plan.append((qid, rws[str(qid)], can_free, can_pay, free_claimed, pay_claimed))
        integral_before = _int(s.get("integral"))
        integral_add = 0
        grant_pairs: list[list[int]] = []
        reward_types: list[dict] = []
        finish_infos: list[dict] = []
        detail_claims = []
        for qid, rw, can_free, can_pay, free_claimed, pay_claimed in plan:
            claimed_free = bool(can_free)
            claimed_pay = bool(can_pay)
            if claimed_free:
                for iid, cnt in (rw.get("reward") or []):
                    iid, cnt = _int(iid), _int(cnt)
                    if iid == integral_id:
                        integral_add += cnt
                    elif iid > 0 and cnt > 0:
                        grant_pairs.append([iid, cnt])
            if claimed_pay:
                for iid, cnt in (rw.get("extra_reward") or []):
                    iid, cnt = _int(iid), _int(cnt)
                    if iid == integral_id:
                        integral_add += cnt
                    elif iid > 0 and cnt > 0:
                        grant_pairs.append([iid, cnt])
            fin = {"is_free_rewarded": bool(free_claimed or claimed_free),
                   "is_pay_rewarded": bool(pay_claimed or claimed_pay)}
            s.setdefault("finishs", {})[str(qid)] = fin
            rtype = 0 if (claimed_free and claimed_pay) else (1 if claimed_free else 2)
            reward_types.append({"k": qid, "v": rtype})
            finish_infos.append({"id": qid, "is_free_rewarded": fin["is_free_rewarded"],
                                 "is_pay_rewarded": fin["is_pay_rewarded"]})
            detail_claims.append({"id": qid, "free": claimed_free, "pay": claimed_pay,
                                  "reward_type": rtype})
        new_integral = integral_before + integral_add
        s["integral"] = new_integral
        out, res_add, bag_add = experts._grant_pairs(st, grant_pairs, "firecrystal_week_quest")
        st.save()
        st.audit("firecrystal_week_quest_award", category="firecrystal_week",
                 before={"integral": integral_before,
                         "claimed": len(s.get("finishs") or {}) - len(plan)},
                 after={"integral": new_integral,
                        "claimed": len(s.get("finishs") or {})},
                 detail={"week_start": week_start(now), "group_id": gid,
                         "gift_id": _int(g.get("gift_id")), "quest_ids": qids,
                         "claims": detail_claims, "integral_add": integral_add,
                         "integral": new_integral, "rewards": out})
    _push_grant(srv, conn, res_add, bag_add)
    if integral_add:
        push(srv, conn, "notify_update_firecrystal_integral", {"integral": new_integral})
    return ok(reward_types=reward_types, finish_infos=finish_infos)


def h_req_get_firecrystal_chest_award(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _legacy("req_get_firecrystal_chest_award", srv, conn, req)
    if not unlocked(st.data):
        return ok(code=E_COND)
    now = _now()
    cfg = config()
    integral_id = _int((cfg.get("mission") or {}).get("integral_id"), 277)
    with st.lock:
        s, _ = _ensure_locked(st, now)
        g = current_group(st.data, now)
        gid = _int(g.get("group_id"), 1)
        integral_before = _int(s.get("integral"))
        rewarded = [int(x) for x in (s.get("rewarded_chest_ids") or [])]
        claimable = [r for r in group_chests(gid)
                     if _int(r.get("id")) not in rewarded
                     and integral_before >= _int(r.get("integral"))]
        if not claimable:
            return ok(code=E_NO_CHEST)
        integral_add = 0
        grant_pairs: list[list[int]] = []
        ids = []
        for r in claimable:
            ids.append(_int(r.get("id")))
            iid, cnt = _int((r.get("reward") or [0, 0])[0]), _int((r.get("reward") or [0, 0])[1])
            if iid == integral_id:
                integral_add += cnt
            elif iid > 0 and cnt > 0:
                grant_pairs.append([iid, cnt])
        out, res_add, bag_add = experts._grant_pairs(st, grant_pairs, "firecrystal_week_chest")
        new_integral = integral_before + integral_add
        s["integral"] = new_integral
        rewarded.extend(ids)
        s["rewarded_chest_ids"] = sorted(set(rewarded))
        st.save()
        st.audit("firecrystal_week_chest_award", category="firecrystal_week",
                 before={"rewarded_chest_ids": [x for x in rewarded if x not in ids],
                         "integral": integral_before},
                 after={"rewarded_chest_ids": list(s["rewarded_chest_ids"]),
                        "integral": new_integral},
                 detail={"week_start": week_start(now), "group_id": gid,
                         "gift_id": _int(g.get("gift_id")), "chest_ids": ids,
                         "rewards": out})
    _push_grant(srv, conn, res_add, bag_add)
    if integral_add:
        push(srv, conn, "notify_update_firecrystal_integral", {"integral": new_integral})
    return ok(rewarded_chest_ids=ids)


def install():
    features.HANDLERS["req_get_firecrystal_quest_award"] = h_req_get_firecrystal_quest_award
    features.HANDLERS["req_get_firecrystal_chest_award"] = h_req_get_firecrystal_chest_award


install()
