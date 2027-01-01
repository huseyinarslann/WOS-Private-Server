"""Exploration (Explorer's Cabin / adventure PvE) and idle hang-up rewards.

Config: tools/explore_config.json (generated from the client chunk
game_config_default_explore_level_config: 1000 stages with clear_reward and
hangs_reward; 106 Component + 107 Hero EXP are in both).

Protocol:
  req_begin_adventure_pve {checkpoint} -> battle_troops_info, hang_start_time
  req_end_adventure_pve {checkpoint}   -> is_win, clear_reward (only for a new
                                          stage; replaying a cleared stage pays nothing)
  req_fast_adventure_pve {checkpoint}  -> pass_checkpoint, clear_reward (up to 3
                                          new stages; server setting, config has no count)
  req_get_hang_up_reward               -> collects idle rewards, resets timer
  req_open_hang_up_reward_view         -> shows pending idle rewards

Idle (hang-up) mechanics:
  * rate = hangs_reward of the highest cleared stage (pass_checkpoint)
  * accum = hours_elapsed * rate, capped at HANG_CAP_HOURS (12h; server setting -
    the client config has no unit/cap, documented as assumption)
  * values are sent in `hungs_awards {id, value(4 decimals)}` by passing the
    plain number (pysproto applies the 10^4 decimal scaling).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
import features_live
import live_state
from features import ok, push

HANG_CAP_HOURS = 12
FAST_MAX_STAGES = 3

_CFG = None
_UPDATED: set[str] = set()


def hl(*names):
    def deco(fn):
        for n in names:
            features.HANDLERS[n] = fn
            features.GENERIC.discard(n)
            _UPDATED.add(n)
        return fn
    return deco


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "explore_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[explore] config load failed: %r" % (e,), flush=True)
            _CFG = {"stages": {}}
    return _CFG


def stage(n: int) -> dict | None:
    return (config().get("stages") or {}).get(str(int(n)))


def _now() -> int:
    return int(time.time())


def adv(data: dict) -> dict:
    a = data.get("adventure")
    if not isinstance(a, dict):
        a = {}
        data["adventure"] = a
    a.setdefault("pass_checkpoint", 0)
    a.setdefault("hang_start_time", 0)
    a.setdefault("checkpoints", {})
    return a


def grant_items(st, pairs, reason: str) -> list[dict]:
    out = []
    for pair in pairs or []:
        try:
            iid, cnt = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        if cnt <= 0:
            continue
        if 101 <= iid <= 199:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, reason)
        else:
            st.add_item(iid, cnt)
        out.append({"id": iid, "count": cnt})
    return out


def merge_items(items: list[dict]) -> list[dict]:
    """Merge duplicate item ids (the wire type `*item()` is a map keyed by id,
    so repeated ids would otherwise overwrite each other on the client)."""
    order: list[int] = []
    totals: dict[int, int] = {}
    for it in items or []:
        iid, cnt = int(it.get("id") or 0), int(it.get("count") or 0)
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": iid, "count": totals[iid]} for iid in order]


def hang_pending(data: dict, now: int | None = None) -> list[dict]:
    """Pending idle rewards [{id, value}] for the highest cleared stage."""
    now = int(now or _now())
    a = adv(data)
    cp = int(a.get("pass_checkpoint") or 0)
    start = int(a.get("hang_start_time") or 0)
    if cp < 1 or start <= 0 or now <= start:
        return []
    st_cfg = stage(cp)
    if not st_cfg:
        return []
    hours = min(HANG_CAP_HOURS, (now - start) // 3600)
    if hours <= 0:
        return []
    return [{"id": int(p[0]), "value": int(p[1]) * int(hours)}
            for p in (st_cfg.get("hangs_reward") or []) if int(p[1]) > 0]


@hl("req_begin_adventure_pve")
def h_begin_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    cp = int(req.get("checkpoint") or 1)
    now = _now()
    scfg = stage(cp)
    if not scfg:
        return ok(code=3503)
    with st.lock:
        a = adv(st.data)
        passed = int(a.get("pass_checkpoint") or 0)
        if cp > passed + 1:
            return ok(code=3503)
        if not a.get("hang_start_time"):
            a["hang_start_time"] = now
        st.save()
        hang = int(a.get("hang_start_time") or now)
    # --- original battle engine: build real player vs stage monster battle ---
    import battle_stats as _bs
    fhd = req.get("fight_heros_data") or {}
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
    def_side = _bs.stage_enemy_side(scfg)
    if atk_side and def_side:
        seed = cp * 1009 + 7
        flat = _bs.make_battle(atk_side, def_side, seed=seed, battle_type=1,
                               limit_time=120000, battle_id=cp, version=1)
        _bs.attach_expert_effect_map(flat, st.data)
        eres = _bs.simulate(flat)
        wire = _bs.to_wire(flat)
        meta = {
            "checkpoint": cp, "seed": seed, "win": bool(eres["is_victory"]),
            "timeout": bool(eres.get("is_timeout")),
            "time": int(eres.get("battle_time") or 0),
            "frames": int(eres.get("frames") or 0),
            "end_data": eres.get("end_data") or [],
            "engine": "original_v1.35.46",
            "monster_estimated": _bs.stage_is_estimated(scfg),
            "heroes": team,
        }
        with st.lock:
            a = adv(st.data)
            a["pending_battle"] = {"checkpoint": cp, "battle_data": wire, "result": meta}
            st.save()
        return ok(code=0, battle_troops_info=wire, is_fast=False,
                  hang_start_time=hang, clear_reward=[])
    return ok(code=0, battle_troops_info=features_live._battle_data(seed=cp * 1009 + 7, version=1),
              is_fast=False, hang_start_time=hang, clear_reward=[])


@hl("req_end_adventure_pve")
def h_end_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    cp = int(req.get("checkpoint") or 1)
    now = _now()
    scfg = stage(cp)
    if not scfg:
        return ok(code=3503, is_win=False)
    with st.lock:
        a = adv(st.data)
        passed = int(a.get("pass_checkpoint") or 0)
        if cp > passed + 1:
            return ok(code=3503, is_win=False)
        if cp <= passed:
            # already cleared: battle is still won but no reward is paid twice
            return ok(code=0, is_win=True, hang_start_time=int(a.get("hang_start_time") or now),
                      clear_reward=[])
        pending = a.get("pending_battle")
        battle_meta = None
        if isinstance(pending, dict) and int(pending.get("checkpoint") or 0) == cp:
            battle_meta = dict(pending.get("result") or {})
            a.pop("pending_battle", None)
        if battle_meta is not None and not battle_meta.get("win"):
            st.save()
            st.audit("exploration_battle_lost", category="exploration",
                     before={"pass_checkpoint": passed}, after={"pass_checkpoint": passed},
                     detail={"checkpoint": cp, "battle": battle_meta})
            return ok(code=0, is_win=False,
                      hang_start_time=int(a.get("hang_start_time") or now), clear_reward=[])
        items = grant_items(st, scfg.get("clear_reward") or [], "exploration_clear")
        a["pass_checkpoint"] = cp
        if not a.get("hang_start_time"):
            a["hang_start_time"] = now
        a.setdefault("checkpoints", {})[str(cp)] = {"win": True, "ts": now}
        st.save()
        st.audit("exploration_clear", category="exploration",
                 before={"pass_checkpoint": passed}, after={"pass_checkpoint": cp},
                 detail={"reward": items, "battle": battle_meta})
        hang = int(a.get("hang_start_time") or now)
        reslist = live_state.resource_list(st.data)
        bplist = live_state.backpack_list(st.data)
    push(srv, conn, "notify_resource_init", {"data": reslist})
    push(srv, conn, "notify_backpack_init", {"data": bplist})
    return ok(code=0, is_win=True, hang_start_time=hang, clear_reward=merge_items(items))


@hl("req_fast_adventure_pve")
def h_fast_adventure_pve(srv, conn, req):
    st = srv.state
    req = req or {}
    now = _now()
    with st.lock:
        a = adv(st.data)
        passed = int(a.get("pass_checkpoint") or 0)
        start = passed + 1
        req_cp = int(req.get("checkpoint") or start)
        if req_cp > start:
            start = req_cp
        all_items = []
        cleared = []
        n = 0
        while n < FAST_MAX_STAGES:
            scfg = stage(start)
            if not scfg:
                break
            items = grant_items(st, scfg.get("clear_reward") or [], "exploration_clear")
            all_items.extend(items)
            cleared.append(start)
            a["pass_checkpoint"] = start
            a.setdefault("checkpoints", {})[str(start)] = {"win": True, "ts": now, "fast": True}
            start += 1
            n += 1
        if not a.get("hang_start_time"):
            a["hang_start_time"] = now
        if cleared:
            st.save()
            st.audit("exploration_fast_clear", category="exploration",
                     before={"pass_checkpoint": passed},
                     after={"pass_checkpoint": int(a["pass_checkpoint"])},
                     detail={"cleared": cleared, "reward": all_items})
        hang = int(a.get("hang_start_time") or now)
        new_cp = int(a.get("pass_checkpoint") or passed)
        reslist = live_state.resource_list(st.data)
        bplist = live_state.backpack_list(st.data)
    if cleared:
        push(srv, conn, "notify_resource_init", {"data": reslist})
        push(srv, conn, "notify_backpack_init", {"data": bplist})
    return ok(code=0, pass_checkpoint=new_cp, clear_reward=merge_items(all_items), hang_start_time=hang)


@hl("req_open_hang_up_reward_view")
def h_open_hang_up_reward_view(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        pend = hang_pending(st.data, now)
    return ok(open_hang_up_reward_view_time=now, current_reward=pend, expert_reward=[])


@hl("req_get_hang_up_reward")
def h_get_hang_up_reward(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        pend = hang_pending(st.data, now)
        items = grant_items(st, [[p["id"], p["value"]] for p in pend], "explore_hang_idle")
        a = adv(st.data)
        if items:
            a["hang_start_time"] = now
            st.save()
            st.audit("explore_hang_collect", category="exploration",
                     after={"hang_start_time": now}, detail={"reward": items})
        hang = int(a.get("hang_start_time") or now)
        reslist = live_state.resource_list(st.data)
        bplist = live_state.backpack_list(st.data)
    if items:
        push(srv, conn, "notify_resource_init", {"data": reslist})
        push(srv, conn, "notify_backpack_init", {"data": bplist})
    return ok(code=0, hang_start_time=hang, current_reward=pend, expert_reward=[])
