"""Spar Purify: Crystal Refining Lab (building 336) fire-crystal refining.

Config: tools/spar_purify_config.json (tools/gen_spar_purify_config.py) from
client v1.35.46:
  * systemconfig.spar_purify:
        purify_condition       = [5, 336, 1]                 -> Crystal Refining Lab lv1
        super_purify_condition = [5, 336, 1, 5, 301, 55, 32, 33]
                                 -> building 336 lv1 + Furnace lv55 + module 33
                                    (Crystal module 33 = BattleFieldDay >= 323)
  * spar_purify_cnf: 9 daily tiers; each tier consumes 102..105 (5000/10000/
    20000/30000/40000 for tiers 1-5, 50000 for 6-9) and gives the weighted
    reward 100081 x1..x5 (4000/3000/1500/1000/500).  Tier availability
    (PurifyCtrl.GetSpaPurifyMaxCount walks the rows backwards):
        tiers 1-5: ModuleCompleted 32 (Crystal_4_To_5, day 155)
        tier 6:    BattleFieldDay >= 225
        tier 7:    ModuleCompleted 33 (day 323)
        tier 8:    ModuleCompleted 34 (day 491)
        tier 9:    BattleFieldDay >= 701
  * spar_super_purify_cnf: weekly counter max 100; brackets by slot number:
        1..20: 100081 x20, 21..40: x50, 41..60: x100, 61..80: x130, 81..100: x160
    weighted reward 100082 (amount 1..12, weights sum 10000 per bracket);
    first super purify of the day costs 50 % (PurifyCtrl.IsFirstTime /
    GetSuperPurifyConsume -> floor(amount * 0.5)).

Client protocol (PurifyCtrl / SparPurifyView):
  notify_spar_info {purify_count, purify_time, super_purify_count, super_purify_time}
      purify_count resets on a new UTC day (TimeUtil.IsSameDay), super count on a
      new Monday-based UTC week (TimeUtil.IsSameWeek / MondayZeroTime).
  req_spar_purify -> {code, items[{id,count}]}    (one tier: purify_count+1)
  req_spar_super_purify {count} -> {code, items[], time}
  error codes: 10051 purify not open, 10052 super purify not open,
               10053 purify count exhausted for today, 10054 super purify count
               exhausted for the week, 10055 requested count exceeds the weekly
               maximum remaining; 51 err_item_not_enough.

Natural gate: building 336 exists / module 32 (day 155) - the client build336
unlock_condition {32, 32} is enforced in features_live.h_upgrade_building.
Before opening, natural accounts get 10051/10052 (the system's own client error
codes) and no state/audit mutation.  Legacy fixtures delegate to the previous
features_more handlers (families bookkeeping).

Together with the spar shop (features_live store 1101: 10x 100081 -> 13x 100083,
5000 steel -> 1x 100083; opens day 225) this closes the natural crystal loop:
resources -> purify -> 100081 -> super purify -> 100082 and shop -> 100083.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import features
from features import ok, push

E_COND = 3503
E_ITEM = 51
E_PURIFY_NOT_OPEN = 10051
E_SUPER_NOT_OPEN = 10052
E_PURIFY_NO_COUNT = 10053
E_SUPER_NO_COUNT = 10054
E_SUPER_OVER_MAX = 10055

REQ_NAMES = ("req_spar_purify", "req_spar_super_purify")
_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "spar_purify_config.json"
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
# counters: purify resets on a new UTC day, super purify on a new Monday week
# (client TimeUtil.IsSameDay / IsSameWeek + MondayZeroTime, utc_offset=0)
# ---------------------------------------------------------------------------

def _day_id(ts: int) -> int:
    return int(ts) // 86400


def _week_id(ts: int) -> int:
    # 1970-01-01 was a Thursday: (day + 3) // 7 buckets start on Monday 00:00 UTC
    return (int(ts) // 86400 + 3) // 7


def _is_first_super_today(super_time: int, now: int) -> bool:
    """PurifyCtrl.IsFirstTime: True when super_purify_time is unset or not the
    same UTC day as now (50 % discount on the first super purify of the day)."""
    t = _int(super_time)
    if t <= 0:
        return True
    return _day_id(t) != _day_id(now)


def _counters(data: dict, now: int) -> dict:
    s = data.get("spar_purify")
    s = s if isinstance(s, dict) else {}
    pt = _int(s.get("purify_time"))
    pc = _int(s.get("purify_count"))
    if pt <= 0 or _day_id(pt) != _day_id(now):
        pc = 0
    st = _int(s.get("super_purify_time"))
    sc = _int(s.get("super_purify_count"))
    if st <= 0 or _week_id(st) != _week_id(now):
        sc = 0
    return {"purify_count": max(0, pc), "purify_time": pt,
            "super_purify_count": max(0, sc), "super_purify_time": st}


def _ensure(data: dict) -> dict:
    s = data.get("spar_purify")
    if not isinstance(s, dict):
        s = {}
        data["spar_purify"] = s
    s.setdefault("purify_count", 0)
    s.setdefault("purify_time", 0)
    s.setdefault("super_purify_count", 0)
    s.setdefault("super_purify_time", 0)
    return s


def push_payload(data: dict, now: int | None = None) -> dict:
    """notify_spar_info payload (read-only for fresh / legacy accounts)."""
    now = _now() if now is None else int(now)
    return _counters(data, now)


# ---------------------------------------------------------------------------
# conditions / gates
# ---------------------------------------------------------------------------

def _cond_ok(data: dict, cond, now: int) -> bool:
    if not isinstance(cond, (list, tuple)) or not cond:
        return False
    t = int(cond[0])
    if t == 5 and len(cond) >= 3:  # BuildingUnlock: [5, bid, lv]
        b = (data.get("buildings") or {}).get(str(int(cond[1]))) or {}
        return _int(b.get("lv")) >= int(cond[2])
    if t == 11 and len(cond) >= 2:  # BattleFieldDay: [11, day]
        return _server_day(data, now) >= int(cond[1])
    if t == 32 and len(cond) >= 2:  # ModuleCompleted: [32, module_id]
        import unlock_module
        entry = (unlock_module.config().get("modules") or {}).get(str(int(cond[1])))
        if not isinstance(entry, dict):
            return False
        return unlock_module.conditions_met(data, entry, now)
    return False


def _all_ok(data: dict, conds, now: int) -> bool:
    return all(_cond_ok(data, c, now) for c in (conds or []))


def purify_open(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return _all_ok(data, config()["conditions"]["purify"], now)


def super_open(data: dict, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    return _all_ok(data, config()["conditions"]["super_purify"], now)


def available_tiers(data: dict, now: int | None = None) -> int:
    """Number of purify tiers available today (PurifyCtrl.GetSpaPurifyMaxCount:
    highest row whose condition is satisfied, 0 when none)."""
    now = _now() if now is None else int(now)
    rows = config()["purify"]
    for i in range(len(rows), 0, -1):
        if _cond_ok(data, rows[i - 1]["condition"], now):
            return i
    return 0


def roll_reward(entries: list, rand: int | None = None) -> tuple[int, int]:
    """Weighted pick from [[item_id, amount, weight], ...]; `rand` (0..total-1)
    can be supplied for deterministic tests."""
    total = sum(int(w) for _, _, w in entries)
    if total <= 0:
        return int(entries[0][0]), int(entries[0][1])
    x = random.randrange(total) if rand is None else int(rand) % total
    acc = 0
    for item_id, amount, weight in entries:
        acc += int(weight)
        if x < acc:
            return int(item_id), int(amount)
    return int(entries[-1][0]), int(entries[-1][1])


def _super_row(cfg: dict, idx: int) -> dict:
    for r in cfg["super"]:
        if idx <= int(r["number"]):
            return r
    return cfg["super"][-1]


def super_plan(data: dict, count: int, now: int) -> tuple[int, list[tuple[int, int]]]:
    """Sequential cost and reward rolls for `count` super purifies starting at
    the current weekly counter (first-of-day discount on the first step)."""
    cfg = config()
    rules = cfg["rules"]
    cnt = _counters(data, now)
    start = cnt["super_purify_count"]
    first = _is_first_super_today(cnt["super_purify_time"], now)
    pct = _int(rules.get("super_first_day_discount_pct"), 50)
    total_cost = 0
    rewards: dict[int, int] = {}
    for k in range(int(count)):
        row = _super_row(cfg, start + k + 1)
        amt = int(next(iter(row["consume"].values())))
        if first and k == 0:
            amt = amt * (100 - pct) // 100
        total_cost += amt
        item_id, amount = roll_reward(row["rewards"])
        rewards[item_id] = rewards.get(item_id, 0) + amount
    return total_cost, sorted(rewards.items())


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def h_spar_purify(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_purify")
        return orig(srv, conn, req) if orig is not None else ok()
    now = _now()
    if not purify_open(st.data, now):
        return ok(code=E_PURIFY_NOT_OPEN)
    tiers = available_tiers(st.data, now)
    if tiers <= 0:
        return ok(code=E_PURIFY_NOT_OPEN)
    rows = config()["purify"]
    with st.lock:
        cnt = _counters(st.data, now)
        used = cnt["purify_count"]
        if used >= tiers:
            return ok(code=E_PURIFY_NO_COUNT)
        row = rows[used]
        consume = {str(int(k)): int(v) for k, v in (row.get("consume") or {}).items()}
        for rid, amt in consume.items():
            if st.res(rid) < amt:
                return ok(code=E_ITEM)
        res_del = []
        for rid, amt in consume.items():
            st.spend(rid, amt)
            st.note_resource_reason(rid, "spar_purify")
            res_del.append({"id": int(rid), "count": amt})
        item_id, amount = roll_reward(row["rewards"])
        st.add_item(str(item_id), amount)
        s = _ensure(st.data)
        s["purify_count"] = used + 1
        s["purify_time"] = now
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "standard_refine", 1, now)
        except Exception:  # noqa: BLE001
            pass
        st.save()
        st.audit("spar_purify", category="purify",
                 before={"purify_count": used, "tier": used + 1},
                 after={"purify_count": used + 1, "item": item_id, "count": amount},
                 detail={"tier": used + 1, "consume": consume,
                         "reward": {"id": item_id, "count": amount},
                         "server_day": _server_day(st.data, now)})
        payload = push_payload(st.data, now)
    push(srv, conn, "notify_resource_update", {"type": "del", "data": res_del})
    push(srv, conn, "notify_backpack_update",
         {"type": "add", "data": [{"id": int(item_id), "count": int(amount)}]})
    push(srv, conn, "notify_spar_info", payload)
    return ok(items=[{"id": int(item_id), "count": int(amount)}])


def h_spar_super_purify(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_super_purify")
        return orig(srv, conn, req) if orig is not None else ok()
    req = req or {}
    now = _now()
    if not super_open(st.data, now):
        return ok(code=E_SUPER_NOT_OPEN)
    count = _int(req.get("count"), 1)
    if count <= 0:
        return ok(code=E_COND)
    cfg = config()
    rules = cfg["rules"]
    cap = _int(rules.get("super_max_per_week"), 100)
    cur_item = int(rules.get("super_currency_item") or 100081)
    with st.lock:
        cnt = _counters(st.data, now)
        used = cnt["super_purify_count"]
        remaining = max(0, cap - used)
        if remaining <= 0:
            return ok(code=E_SUPER_NO_COUNT)
        if count > remaining:
            return ok(code=E_SUPER_OVER_MAX)
        first = _is_first_super_today(cnt["super_purify_time"], now)
        total_cost, rewards = super_plan(st.data, count, now)
        if st.item_count(str(cur_item)) < total_cost:
            return ok(code=E_ITEM)
        bag_delta = [{"id": int(cur_item), "count": -int(total_cost)}]
        st.add_item(str(cur_item), -int(total_cost))
        for item_id, amount in rewards:
            st.add_item(str(item_id), int(amount))
            bag_delta.append({"id": int(item_id), "count": int(amount)})
        s = _ensure(st.data)
        s["super_purify_count"] = used + count
        s["super_purify_time"] = now
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "super_refine", count, now)
        except Exception:  # noqa: BLE001
            pass
        st.save()
        st.audit("spar_super_purify", category="purify",
                 before={"super_purify_count": used, "first_of_day": first},
                 after={"super_purify_count": used + count},
                 detail={"count": count, "cost_item": cur_item, "cost": int(total_cost),
                         "first_of_day": first,
                         "rewards": [{"id": i, "count": a} for i, a in rewards],
                         "server_day": _server_day(st.data, now)})
        payload = push_payload(st.data, now)
    push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_delta})
    push(srv, conn, "notify_spar_info", payload)
    return ok(items=[{"id": int(i), "count": int(a)} for i, a in rewards], time=now)


def install():
    features.HANDLERS["req_spar_purify"] = h_spar_purify
    features.HANDLERS["req_spar_super_purify"] = h_spar_super_purify


install()
