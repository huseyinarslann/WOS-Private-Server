"""Lighthouse / War Intel radar (req_intelligence_*): real config-driven state.

Config: tools/intel_config.json (gen_intel_config.py; client v1.35.46):
  * events: 664 intel_config rows (type 1 SLG_MONSTER, 2 RESCUE_SURVIVORS,
    3 RPG_STAGE, 11 FIRE_CRYSTAL_LEAK, 100 VENTURE; power_level, quality_type,
    pool, existence_time, beat_reward, condition)
  * radar_levels: 20 intel_radar_config rows (upgrade_require, quest_num,
    upgrade_reward, upgrade_specify, quality_rate, type_num)
  * power_levels: 10 intel_power_config rows (thresholds 0,2,5,...,23)
  * pve: 7 intel_pve_config rows; system: intel_system_config row.

State data["intel"]:
  {radar_level, radar_exp, power_level, total_received, project_start_time,
   next_event_time, guide_tag, next_id, events: {id: {id, event_id, status,
   x, y, expire_ts, rewards, played, tag}}, last_tick}

Documented model (config["meta"]["estimated"]):
  * exp +1 per received event; radar level up when exp >= next level's
    upgrade_require (remainder carried); upgrade_reward granted per level.
  * power_level = 1 + count(power_levels[1..].upgrade_require <= total_received).
  * event board: quest_num active events for the current radar level;
    upgrade_specify ids first; type_num triples (type, min, max); remaining
    slots type 1 (SLG_MONSTER); pool==0 rows with power_level <= power_level.
  * quality picked by quality_rate weights; beat_reward is granted on
    receive (not duplicated at end_battle).
  * battle: start_battle returns features_live._battle_data (client-simulated
    like Adventure); end_battle cancel=false marks the event completed
    (client battle result is trusted), cancel=true resets it to idle.
  * finish_all completes basic intel events (types 1/2/3) instantly.

Pushes: notify_intelligence_info (login), notify_intelligence_events,
notify_intelligence_events_del, notify_intelligence_battle_result,
notify_intelligence_power_info, notify_resource_update/backpack_update.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import features
import experts
import features_live
from features import ok, push

_CFG = None
_RNG = random.Random()
BASIC_TYPES = (1, 2, 3)
E_NOT_EXIST = 2501
E_NOT_FINISH = 2504
E_FINISHED = 2511


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "intel_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[radar] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def set_rng(rng: random.Random) -> None:
    global _RNG
    _RNG = rng


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _levels() -> list:
    return config().get("radar_levels") or []


def _level_row(lvl: int) -> dict:
    rows = _levels()
    if not rows:
        return {}
    return rows[max(1, min(len(rows), int(lvl))) - 1]


def _power_for(total_received: int) -> int:
    th = [max(0, _int(p.get("upgrade_require"))) for p in (config().get("power_levels") or [])]
    if not th:
        return 1
    pl = 1
    for t in th[1:]:
        if int(total_received) >= t:
            pl += 1
    return min(len(th), pl)


def _weighted(items: list, rng: random.Random):
    total = sum(max(0, int(w)) for _, w in items)
    if not items:
        return None
    if total <= 0:
        return items[0][0]
    r = rng.random() * total
    acc = 0.0
    for it, w in items:
        acc += max(0, int(w))
        if r < acc:
            return it
    return items[-1][0]


def _event_info(ev: dict) -> dict:
    return {
        "id": _int(ev.get("id")), "event_id": _int(ev.get("event_id")),
        "status": _int(ev.get("status")), "x": _int(ev.get("x")), "y": _int(ev.get("y")),
        "expire_ts": _int(ev.get("expire_ts")),
        "rewards": [{"k": _int(a), "v": _int(b)} for a, b in (ev.get("rewards") or [])],
        "played": bool(ev.get("played")), "tag": _int(ev.get("tag")),
    }


def _events_map(events) -> dict:
    return {str(_int(ev.get("id"))): _event_info(ev) for ev in (events or [])}


def init_push(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    it = data.get("intel") if isinstance(data.get("intel"), dict) else {}
    evs = list((it.get("events") or {}).values())
    return {
        "radar_level": _int(it.get("radar_level"), 1),
        "radar_exp": _int(it.get("radar_exp")),
        "power_level": _int(it.get("power_level"), 1),
        "project_start_time": _int(it.get("project_start_time"), now),
        "events": _events_map(evs),
        "next_event_time": _int(it.get("next_event_time"), now),
        "guide_tag": bool(it.get("guide_tag")),
    }


# ---------------------------------------------------------------------------
# event generation
# ---------------------------------------------------------------------------

def _type_plan(level_row: dict, rng: random.Random) -> list:
    qn = max(1, _int(level_row.get("quest_num")) or 1)
    tn = [_int(x) for x in (level_row.get("type_num") or [])]
    plan: list = []
    for i in range(0, len(tn) - 2, 3):
        t, lo, hi = tn[i], tn[i + 1], tn[i + 2]
        if t <= 0:
            continue
        lo = max(0, lo)
        hi = max(lo, hi)
        cnt = lo if hi == lo else rng.randint(lo, hi)
        plan.extend([t] * cnt)
    if len(plan) > qn:
        plan = plan[:qn]
    while len(plan) < qn:
        plan.append(1)
    return plan


def _gen_event(st, it: dict, etype: int, now: int, rng: random.Random,
               specify_id: int | None = None, row_override: dict | None = None) -> dict | None:
    cfg = config()
    evs_cfg = cfg.get("events") or {}
    lvl = _int(it.get("radar_level"), 1)
    row = _level_row(lvl)
    power_lv = max(1, _int(it.get("power_level"), 1))
    used = {_int(ev.get("event_id")) for ev in (it.get("events") or {}).values()}
    erow = None
    if specify_id is not None:
        if specify_id not in used and str(specify_id) in evs_cfg:
            erow = evs_cfg[str(specify_id)]
    else:
        qr_src = row_override if isinstance(row_override, dict) else row
        qr = [(_int(a), _int(b)) for a, b in (qr_src.get("quality_rate") or []) if _int(b) > 0]
        q = _weighted(qr, rng) if qr else None
        base = [r for r in evs_cfg.values()
                if _int(r.get("type")) == _int(etype) and _int(r.get("pool")) == 0
                and 0 < _int(r.get("power_level")) <= power_lv
                and _int(r.get("existence_time")) > 0
                and _int(r.get("event_id")) not in used]
        cands = [r for r in base if q is None or _int(r.get("quality_type")) == _int(q)]
        if not cands:
            cands = base
        if cands:
            cands.sort(key=lambda r: _int(r.get("event_id")))
            erow = cands[rng.randrange(len(cands))]
    if not erow:
        return None
    nid = _int(it.get("next_id"), 1)
    it["next_id"] = nid + 1
    ev = {
        "id": nid, "event_id": _int(erow.get("event_id")), "status": 1,
        "x": 500 + rng.randrange(25), "y": 500 + rng.randrange(25),
        "expire_ts": int(now) + _int(erow.get("existence_time")),
        "rewards": [[_int(a), _int(b)] for a, b in (erow.get("beat_reward") or [])],
        "played": False, "tag": 0,
    }
    it.setdefault("events", {})[str(nid)] = ev
    return ev


def _leak_pool(st, now: int):
    """FireCrystalLeak radar pool override while the event is ACTIVE (natural
    or legacy; the schedule anchor is day 155 so early accounts are unaffected).
    Returns (pool_row, serial).  intel_event_refresh[2705001] has quest_num 999
    ("no level cap"); the board cap is the sum of type_num highs (2)."""
    try:
        import fire_crystal_leak as _leak
        ov, serial = _leak.radar_override(st.data, now)
    except Exception:  # noqa: BLE001
        return None, None
    if isinstance(ov, dict):
        tn = [_int(x) for x in (ov.get("type_num") or [])]
        cap = sum(tn[i + 2] for i in range(0, len(tn) - 2, 3))
        row = dict(ov)
        # intel_event_refresh stores quality_rate as a flat [quality, weight]
        # list (same layout as quality_rate in intel_radar_config rows is
        # parsed there as pairs); normalise to pairs for _gen_event.
        qr = ov.get("quality_rate") or []
        if qr and not isinstance(qr[0], (list, tuple)):
            qr = [[_int(qr[i]), _int(qr[i + 1])] for i in range(0, len(qr) - 1, 2)]
        row["quality_rate"] = qr
        row["quest_num"] = max(1, _int(cap))
        return row, serial
    return None, serial


def _sync_leak_board(st, it: dict, now: int) -> list:
    """Switch the intel board between the radar-level pool and the
    FireCrystalLeak event pool (type 11). Returns removed event ids."""
    _ov, serial = _leak_pool(st, now)
    cur = it.get("leak_serial")
    evs_cfg = config().get("events") or {}

    def _etype(ev):
        r = evs_cfg.get(str(_int(ev.get("event_id")))) or {}
        return _int(r.get("type"))

    removed: list = []
    if serial is not None and cur != serial:
        for k in list((it.get("events") or {}).keys()):
            ev = it["events"][k]
            if _etype(ev) != 11:
                it["events"].pop(k, None)
                removed.append(_int(ev.get("id")))
        it["leak_serial"] = serial
    elif serial is None and cur is not None:
        for k in list((it.get("events") or {}).keys()):
            ev = it["events"][k]
            if _etype(ev) == 11:
                it["events"].pop(k, None)
                removed.append(_int(ev.get("id")))
        it["leak_serial"] = None
    return removed


def _topup(st, it: dict, now: int, rng: random.Random) -> list:
    """Fill the board up to the current radar level's quest_num (or the
    FireCrystalLeak event pool while the event is ACTIVE)."""
    evs_cfg = config().get("events") or {}
    _sync_leak_board(st, it, now)
    row = _level_row(_int(it.get("radar_level"), 1))
    ov, _serial = _leak_pool(st, now)
    pool_row = ov if ov is not None else row
    qn = max(1, _int(pool_row.get("quest_num")) or 1)
    events = it.setdefault("events", {})
    active = [ev for ev in events.values()
              if _int(ev.get("expire_ts")) <= 0 or _int(ev.get("expire_ts")) > int(now)]
    new: list = []
    used = {_int(ev.get("event_id")) for ev in events.values()}
    for spec in (pool_row.get("upgrade_specify") or []):
        if len(active) >= qn:
            break
        spec = _int(spec)
        if spec in used or str(spec) not in evs_cfg:
            continue
        ev = _gen_event(st, it, 0, now, rng, specify_id=spec, row_override=ov)
        if ev:
            new.append(ev)
            active.append(ev)
            used.add(spec)
    plan = _type_plan(pool_row, rng)
    counts: dict = {}
    for ev in active:
        r = evs_cfg.get(str(_int(ev.get("event_id")))) or {}
        t = _int(r.get("type"))
        counts[t] = counts.get(t, 0) + 1
    for t in plan:
        if len(active) >= qn:
            break
        if counts.get(_int(t), 0) >= plan.count(t):
            continue
        ev = _gen_event(st, it, _int(t), now, rng, row_override=ov)
        if ev:
            new.append(ev)
            active.append(ev)
            counts[_int(t)] = counts.get(_int(t), 0) + 1
    guard = 0
    while len(active) < qn and guard < 20 and ov is None:
        guard += 1
        ev = (_gen_event(st, it, 1, now, rng) or _gen_event(st, it, 2, now, rng)
              or _gen_event(st, it, 3, now, rng))
        if not ev:
            break
        new.append(ev)
        active.append(ev)
    expires = [_int(ev.get("expire_ts")) for ev in active if _int(ev.get("expire_ts")) > 0]
    it["next_event_time"] = min(expires) if expires else int(now) + 600
    return new


def _expire(it: dict, now: int) -> list:
    events = it.get("events") or {}
    gone = []
    for k, ev in list(events.items()):
        exp = _int(ev.get("expire_ts"))
        if exp > 0 and exp <= int(now):
            events.pop(k, None)
            gone.append(_int(ev.get("id")))
    return sorted(gone)


def _state(st, now: int) -> dict:
    data = st.data
    it = data.get("intel")
    if not isinstance(it, dict):
        it = {}
        data["intel"] = it
    defaults = {"radar_level": 1, "radar_exp": 0, "power_level": 1, "total_received": 0,
                "project_start_time": int(now), "next_event_time": int(now),
                "guide_tag": False, "next_id": 1}
    for k, dv in defaults.items():
        if k not in it:
            it[k] = dv
    if not isinstance(it.get("events"), dict):
        it["events"] = {}
    if not it["events"] and not it.get("_board_init"):
        it["_board_init"] = True
        _topup(st, it, now, _RNG)
    return it


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        it = _state(st, now)
        changed = False
        if _expire(it, now):
            changed = True
        if _sync_leak_board(st, it, now):
            changed = True
        if _topup(st, it, now, _RNG):
            changed = True
        it["last_tick"] = now
        if changed:
            st.save()
        return changed


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    with st.lock:
        it = _state(st, now)
        gone = _expire(it, now)
        mode_gone = _sync_leak_board(st, it, now)
        new = _topup(st, it, now, _RNG)
        if gone or new or mode_gone:
            st.save()
        net = _int(it.get("next_event_time"))
    if gone or mode_gone:
        push(srv, conn, "notify_intelligence_events_del",
             {"ids": list(gone) + list(mode_gone)})
    if new:
        push(srv, conn, "notify_intelligence_events",
             {"events": _events_map(new), "next_event_time": net})
    return bool(gone or new or mode_gone)


# ---------------------------------------------------------------------------
# rewards / exp
# ---------------------------------------------------------------------------

def _sum_pairs(pairs) -> list:
    totals: dict = {}
    order: list = []
    for a, b in pairs:
        iid, cnt = _int(a), _int(b)
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [[iid, totals[iid]] for iid in order]


def _grant(st, pairs):
    pp = _sum_pairs(pairs)
    if not pp:
        return [], [], []
    return experts._grant_pairs(st, pp, "intel_reward")


def _add_exp_and_level(st, it: dict, gained: int, now: int, rng: random.Random):
    """Add radar exp, handle level ups (grant upgrade_reward, reset board on
    level up). Returns (levelled, upgrade_rewards, removed_ids, new_events)."""
    rows = _levels()
    lvl = max(1, min(len(rows) or 1, _int(it.get("radar_level"), 1)))
    exp = _int(it.get("radar_exp")) + max(0, int(gained))
    up_rewards: list = []
    levelled = False
    while rows and lvl < len(rows):
        nxt = rows[lvl]
        need = max(0, _int(nxt.get("upgrade_require")))
        if exp < need:
            break
        exp -= need
        lvl += 1
        levelled = True
        for a, b in (nxt.get("upgrade_reward") or []):
            up_rewards.append((_int(a), _int(b)))
        it["radar_level"] = lvl
    it["radar_exp"] = exp
    removed: list = []
    new_events: list = []
    if levelled:
        removed = sorted(_int(ev.get("id")) for ev in (it.get("events") or {}).values())
        it["events"] = {}
        new_events = _topup(st, it, now, rng)
    return levelled, up_rewards, removed, new_events


def _publish_rewards(srv, conn, res_add, bag_add) -> None:
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


# ---------------------------------------------------------------------------
# handlers (override the mock handlers in features_live.py)
# ---------------------------------------------------------------------------

@features.handler("req_intelligence_receive")
def h_intel_receive(srv, conn, req):
    st = srv.state
    eid = _int((req or {}).get("id"))
    now = _now()
    fw_updates: list = []
    with st.lock:
        it = _state(st, now)
        ev = (it.get("events") or {}).get(str(eid))
        if not ev:
            return ok(code=E_NOT_EXIST)
        if _int(ev.get("status")) != 2:
            return ok(code=E_NOT_FINISH)
        before = {"id": eid, "radar_level": _int(it["radar_level"]), "radar_exp": _int(it["radar_exp"]),
                  "total_received": _int(it["total_received"])}
        (it.get("events") or {}).pop(str(eid), None)
        it["total_received"] = _int(it.get("total_received")) + 1
        old_power = _int(it.get("power_level"), 1)
        levelled, up_rewards, removed, new_events = _add_exp_and_level(st, it, 1, now, _RNG)
        total = list(ev.get("rewards") or []) + list(up_rewards)
        # FireCrystalLeak intel events (type 11) additionally grant the event
        # currency (intel_event_config.event_additional_rewards, 610601 x1).
        try:
            import fire_crystal_leak as _leak
            total += _leak.additional_rewards(st.data, _int(ev.get("event_id")), now)
        except Exception:  # noqa: BLE001
            pass
        out, res_add, bag_add = _grant(st, total)
        pl = _power_for(it["total_received"])
        it["power_level"] = pl
        if not levelled:
            new_events = _topup(st, it, now, _RNG)
        it["last_tick"] = now
        st.save()
        st.audit("intel_receive", category="intel", before=before,
                 after={"radar_level": _int(it["radar_level"]), "radar_exp": _int(it["radar_exp"]),
                        "power_level": pl, "total_received": _int(it["total_received"])},
                 detail={"id": eid, "event_id": _int(ev.get("event_id")), "rewards": out,
                         "levelled": levelled, "removed_on_levelup": removed,
                         "new_events": [_int(x.get("id")) for x in new_events]})
        try:
            import daily as _daily
            _daily.add_progress(st, "intel_mission", 1, now)
        except Exception:  # noqa: BLE001
            pass
        try:
            import firecrystal_week as _fcw
            fw_updates = _fcw.on_daily_progress(st, "intel_mission", 1, now)
        except Exception as _e:  # noqa: BLE001
            try:
                st.audit("firecrystal_week_hook_error", category="firecrystal_week",
                         detail={"hook": "intel_mission", "error": repr(_e)})
            except Exception:  # noqa: BLE001
                pass
            fw_updates = []
        lv, exp = _int(it["radar_level"]), _int(it["radar_exp"])
        net = _int(it.get("next_event_time"))
    push(srv, conn, "notify_intelligence_events_del", {"ids": [eid] + list(removed)})
    _publish_rewards(srv, conn, res_add, bag_add)
    for upd in fw_updates:
        push(srv, conn, "notify_update_firecrystal_quest", {"quest": upd})
    if pl != old_power:
        push(srv, conn, "notify_intelligence_power_info", {"power_lv": pl})
    if levelled:
        push(srv, conn, "notify_intelligence_info", init_push(st.data, now))
    elif new_events:
        push(srv, conn, "notify_intelligence_events",
             {"events": _events_map(new_events), "next_event_time": net})
    return ok(code=0, level=lv, exp=exp, rewards=out)


@features.handler("req_intelligence_receive_onekey")
def h_intel_receive_onekey(srv, conn, req):
    st = srv.state
    now = _now()
    fw_updates: list = []
    with st.lock:
        it = _state(st, now)
        done = [ev for ev in (it.get("events") or {}).values() if _int(ev.get("status")) == 2]
        ids = sorted(_int(ev.get("id")) for ev in done)
        pairs: list = []
        try:
            import fire_crystal_leak as _leak
        except Exception:  # noqa: BLE001
            _leak = None
        for ev in done:
            pairs.extend((_int(a), _int(b)) for a, b in (ev.get("rewards") or []))
            if _leak is not None:
                pairs.extend((_int(a), _int(b)) for a, b in
                             _leak.additional_rewards(st.data, _int(ev.get("event_id")), now))
        for eid in ids:
            (it.get("events") or {}).pop(str(eid), None)
        old_power = _int(it.get("power_level"), 1)
        levelled = False
        up_rewards: list = []
        removed: list = []
        new_events: list = []
        if ids:
            it["total_received"] = _int(it.get("total_received")) + len(ids)
            levelled, up_rewards, removed, new_events = _add_exp_and_level(st, it, len(ids), now, _RNG)
        out, res_add, bag_add = _grant(st, pairs + list(up_rewards))
        if ids:
            try:
                import daily as _daily
                _daily.add_progress(st, "intel_mission", len(ids), now)
            except Exception:  # noqa: BLE001
                pass
            try:
                import firecrystal_week as _fcw
                fw_updates = _fcw.on_daily_progress(st, "intel_mission", len(ids), now)
            except Exception as _e:  # noqa: BLE001
                try:
                    st.audit("firecrystal_week_hook_error", category="firecrystal_week",
                             detail={"hook": "intel_mission", "error": repr(_e)})
                except Exception:  # noqa: BLE001
                    pass
                fw_updates = []
        pl = _power_for(_int(it.get("total_received")))
        it["power_level"] = pl
        if ids and not levelled:
            new_events = _topup(st, it, now, _RNG)
        it["last_tick"] = now
        if ids:
            st.save()
            st.audit("intel_receive_onekey", category="intel",
                     before={"count": len(ids), "power_level": old_power},
                     after={"radar_level": _int(it["radar_level"]), "radar_exp": _int(it["radar_exp"]),
                            "power_level": pl, "total_received": _int(it["total_received"])},
                     detail={"ids": ids, "rewards": out, "levelled": levelled,
                             "removed_on_levelup": removed})
        all_ids = sorted(set(ids) | set(removed))
        lv, exp = _int(it["radar_level"]), _int(it["radar_exp"])
        net = _int(it.get("next_event_time"))
    if all_ids:
        push(srv, conn, "notify_intelligence_events_del", {"ids": all_ids})
    _publish_rewards(srv, conn, res_add, bag_add)
    for upd in fw_updates:
        push(srv, conn, "notify_update_firecrystal_quest", {"quest": upd})
    if ids and pl != old_power:
        push(srv, conn, "notify_intelligence_power_info", {"power_lv": pl})
    if levelled:
        push(srv, conn, "notify_intelligence_info", init_push(st.data, now))
    elif ids:
        push(srv, conn, "notify_intelligence_events",
             {"events": _events_map(new_events), "next_event_time": net})
    return ok(code=0, level=lv, exp=exp, rewards=out, events=all_ids)


@features.handler("req_intelligence_play_animation")
def h_intel_play(srv, conn, req):
    st = srv.state
    eid = _int((req or {}).get("id"))
    now = _now()
    with st.lock:
        it = _state(st, now)
        ev = (it.get("events") or {}).get(str(eid))
        if ev and not ev.get("played"):
            ev["played"] = True
            st.save()
    return ok(code=0)


@features.handler("req_intelligence_set_guide_tag")
def h_intel_guide(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        it = _state(st, now)
        if not it.get("guide_tag"):
            it["guide_tag"] = True
            st.save()
    return ok(code=0)


@features.handler("req_intelligence_start_battle")
def h_intel_start(srv, conn, req):
    st = srv.state
    eid = _int((req or {}).get("id"))
    now = _now()
    with st.lock:
        it = _state(st, now)
        ev = (it.get("events") or {}).get(str(eid))
        if not ev:
            return ok(code=E_NOT_EXIST)
        stt = _int(ev.get("status"))
        if stt == 2:
            return ok(code=E_FINISHED)
        if stt != 1:
            return ok(code=E_NOT_FINISH)
        ev["status"] = 3
        st.save()
        st.audit("intel_start_battle", category="intel", before={"id": eid, "status": stt},
                 after={"id": eid, "status": 3}, detail={"event_id": _int(ev.get("event_id"))})
        event_id = _int(ev.get("event_id"))
        ev_cfg = dict(ev)
    # --- original battle engine: player squad vs war-intel event monster ---
    import battle_stats as _bs
    fhd = (req or {}).get("fight_heros_data") or {}
    raw_team = fhd.get("fight_heros") if isinstance(fhd, dict) else None
    if isinstance(raw_team, dict):
        raw_team = list(raw_team.values())
    team = []
    for h in (raw_team or []):
        try:
            hi = int(h if not isinstance(h, dict) else (h.get("v") or h.get("id") or 0))
        except Exception:
            hi = 0
        if hi > 0:
            team.append(hi)
    if not team:
        hs = []
        for k, h in (st.data.get("heroes") or {}).items():
            if isinstance(h, dict):
                hs.append((int(h.get("lev") or 0), int(h.get("star") or 0), int(h.get("id") or k)))
        hs.sort(key=lambda x: (-x[0], -x[1], x[2]))
        team = [x[2] for x in hs[:5]]
    atk_side = _bs.build_side(st.data, team)
    ev_cfg_row = (config().get("events") or {}).get(str(event_id)) or ev_cfg
    def_side = _bs.intel_enemy_side(ev_cfg_row)
    if atk_side and def_side:
        seed = event_id * 1009 + eid
        flat = _bs.make_battle(atk_side, def_side, seed=seed, battle_type=1,
                               limit_time=120000, battle_id=eid, version=1)
        _bs.attach_expert_effect_map(flat, st.data)
        eres = _bs.simulate(flat)
        wire = _bs.to_wire(flat)
        meta = {
            "event_id": event_id, "seed": seed, "win": bool(eres["is_victory"]),
            "timeout": bool(eres.get("is_timeout")),
            "time": int(eres.get("battle_time") or 0),
            "frames": int(eres.get("frames") or 0),
            "end_data": eres.get("end_data") or [],
            "engine": "original_v1.35.46", "estimated": True, "heroes": team,
        }
        with st.lock:
            it2 = _state(st, now)
            ev2 = (it2.get("events") or {}).get(str(eid))
            if isinstance(ev2, dict):
                ev2["_pending_battle"] = {"battle_data": wire, "result": meta}
                st.save()
        return ok(code=0, battle_troops_info=wire)
    battle = features_live._battle_data(seed=event_id * 1009 + eid, version=1)
    return ok(code=0, battle_troops_info=battle)


@features.handler("req_intelligence_end_battle")
def h_intel_end(srv, conn, req):
    st = srv.state
    req = req or {}
    eid = _int(req.get("id"))
    cancel = bool(req.get("cancel"))
    now = _now()
    lab_updates: list = []
    lost = False
    with st.lock:
        it = _state(st, now)
        ev = (it.get("events") or {}).get(str(eid))
        if not ev:
            return ok(code=E_NOT_EXIST)
        if cancel:
            if _int(ev.get("status")) == 3:
                ev["status"] = 1
                ev.pop("_pending_battle", None)
                st.save()
            return ok(code=0, reward=[])
        if _int(ev.get("status")) != 3:
            return ok(code=E_NOT_FINISH)
        pending = ev.pop("_pending_battle", None)
        battle_meta = None
        if isinstance(pending, dict):
            battle_meta = dict(pending.get("result") or {})
        if battle_meta is not None and not battle_meta.get("win"):
            ev["status"] = 1
            lost = True
            st.save()
            st.audit("intel_end_battle", category="intel", before={"id": eid, "status": 3},
                     after={"id": eid, "status": 1},
                     detail={"event_id": _int(ev.get("event_id")), "win": False,
                             "battle": battle_meta})
        else:
            ev["status"] = 2
            st.save()
            st.audit("intel_end_battle", category="intel", before={"id": eid, "status": 3},
                     after={"id": eid, "status": 2},
                     detail={"event_id": _int(ev.get("event_id")), "win": True,
                             "battle": battle_meta})
            try:
                import spar_laboratory as _slab
                lab_updates = _slab.on_intel_event(st, now)
            except Exception:  # noqa: BLE001
                lab_updates = []
    if lost:
        push(srv, conn, "notify_intelligence_battle_result", {"id": eid, "success": False})
        return ok(code=0, reward=[])
    push(srv, conn, "notify_intelligence_battle_result", {"id": eid, "success": True})
    for upd in lab_updates:
        push(srv, conn, "notify_spar_laboratory_quest_update", upd)
    return ok(code=0, reward=[])

@features.handler("req_intelligence_finish_all")
def h_intel_finish_all(srv, conn, req):
    st = srv.state
    now = _now()
    ids = [_int(x) for x in ((req or {}).get("ids") or [])]
    done_ids: list = []
    lab_updates: list = []
    with st.lock:
        it = _state(st, now)
        evs_cfg = config().get("events") or {}
        for eid in ids:
            ev = (it.get("events") or {}).get(str(eid))
            if not ev or _int(ev.get("status")) != 1:
                continue
            row = evs_cfg.get(str(_int(ev.get("event_id")))) or {}
            if _int(row.get("type")) not in BASIC_TYPES:
                continue
            ev["status"] = 2
            done_ids.append(eid)
        if done_ids:
            st.save()
            st.audit("intel_finish_all", category="intel", before={"ids": ids},
                     after={"completed": done_ids}, detail={"count": len(done_ids)})
            try:
                import spar_laboratory as _slab
                lab_updates = _slab.on_intel_event(st, now, count=len(done_ids))
            except Exception:  # noqa: BLE001
                lab_updates = []
        net = _int(it.get("next_event_time"))
        done_map = {str(eid): _event_info(it["events"][str(eid)]) for eid in done_ids if str(eid) in it["events"]}
    if done_ids:
        push(srv, conn, "notify_intelligence_events",
             {"events": done_map, "next_event_time": net})
        for upd in lab_updates:
            push(srv, conn, "notify_spar_laboratory_quest_update", upd)
    return ok(code=0, events=done_ids)
