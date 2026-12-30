"""Pet Adventure: config-driven dispatch, rewards, refresh and alliance shares.

Config: tools/pet_adventure_config.json (tools/gen_pet_adventure_config.py)
  * 9 areas (index 1..9); BattleFieldDay condition [24, lo, hi] with server
    battlefield_day=1 -> indexes 1..4 eligible.
  * dispatch costs explore_cost [201,10] (Commander Stamina), 4/day
    (explore_day_times), pet power >= need_pet_power, pet not already away.
  * timer = config.time (3h/4h/5h); claim gives personal_reward once and
    re-rolls the area by refresh_weight; alliance reward triggers with
    alliance_reward_probability %.
  * alliance shares: share window 86400s, max 20 receivers, 5 claims/day;
    claim reward = weighted roll of drop_conf[800095].

Documented limits:
  * single-account mock server has only self in alliance.members, so the
    alliance share list is empty unless another member's share exists in
    state (alliance_shares); own shares are never claimable by self.
  * quality_must_refresh_time (8h idle auto-refresh) is not applied.
  * expert bonus (extra daily adventure / reward multiple) is not applied.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import features
import pets
from features import ok, push

MOCK_UID = 200217707
INITIAL_AREA_COUNT = 4
_CFG = None
_RNG = random.Random()


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "pet_adventure_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[pet-adventure] config load failed: %r" % (e,), flush=True)
            _CFG = {"system": {}, "areas": {}, "alliance_share_drop": {"rates": []},
                    "resource_ids": [], "meta": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _day(ts: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(ts or 0)))


def _res_ids() -> set[int]:
    return set(int(x) for x in (config().get("resource_ids") or []))


def _area_cfg(index: int) -> dict | None:
    return (config().get("areas") or {}).get(str(int(index)))


def _eligible_indexes() -> list[int]:
    meta = config().get("meta") or {}
    el = meta.get("eligible_indexes")
    if isinstance(el, list) and el:
        return [int(x) for x in el]
    bd = int(meta.get("battlefield_day") or 1)
    out = []
    for idx, a in sorted((config().get("areas") or {}).items(), key=lambda kv: int(kv[0])):
        c = a.get("condition") or []
        if len(c) == 3 and int(c[0]) == 24 and int(c[1]) <= bd <= int(c[2]):
            out.append(int(idx))
    return out or [1, 2, 3, 4]


def _new_area(aid: int, index: int, now: int) -> dict:
    return {"id": int(aid), "index": int(index), "pet_id": 0, "start_time": 0,
            "finish_time": 0, "refresh_time": int(now), "is_reward_multiple": False}


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        pa = st.data.get("pet_adventure")
        if not isinstance(pa, dict):
            pa = {}
            st.data["pet_adventure"] = pa
            changed = True
        areas = pa.get("areas")
        if not isinstance(areas, dict) or not areas:
            areas = {}
            elig = _eligible_indexes()
            for i in range(INITIAL_AREA_COUNT):
                aid = i + 1
                areas[str(aid)] = _new_area(aid, elig[i % len(elig)], now)
            pa["areas"] = areas
            changed = True
        for aid, a in areas.items():
            if not isinstance(a, dict):
                areas[aid] = _new_area(int(aid), _eligible_indexes()[0], now)
                changed = True
                continue
            a.setdefault("id", int(aid))
            if int(a.get("index") or 0) not in [int(x) for x in (config().get("areas") or {})]:
                a["index"] = _eligible_indexes()[0]
                changed = True
            for k, v in (("pet_id", 0), ("start_time", 0), ("finish_time", 0),
                         ("refresh_time", now), ("is_reward_multiple", False)):
                if k not in a:
                    a[k] = v
                    changed = True
        for k, v in (("daily_adventure_nums", 0), ("daily_get_share_nums", 0),
                     ("alliance_rewards", {}), ("alliance_shares", {}),
                     ("next_reward_id", 1), ("next_share_id", 1), ("day", _day(now))):
            if k not in pa or (isinstance(v, dict) and not isinstance(pa.get(k), dict)):
                pa[k] = v
                changed = True
        if pa.get("day") != _day(now):
            pa["day"] = _day(now)
            pa["daily_adventure_nums"] = 0
            pa["daily_get_share_nums"] = 0
            changed = True
        if changed:
            st.save()
    return changed


def _ensure(st, now: int) -> dict:
    # fast path: assumes ensure_state ran at login; still handles a new day
    pa = st.data.setdefault("pet_adventure", {})
    if not pa.get("areas"):
        ensure_state(st, now)
    elif pa.get("day") != _day(now):
        pa["day"] = _day(now)
        pa["daily_adventure_nums"] = 0
        pa["daily_get_share_nums"] = 0
    return pa


def _area_payload(a: dict) -> dict:
    out = {"id": int(a.get("id") or 0), "index": int(a.get("index") or 0),
           "refresh_time": int(a.get("refresh_time") or 0)}
    if int(a.get("pet_id") or 0) > 0:
        out["pet_id"] = int(a["pet_id"])
        out["start_time"] = int(a.get("start_time") or 0)
        out["finish_time"] = int(a.get("finish_time") or 0)
        out["is_reward_multiple"] = bool(a.get("is_reward_multiple") or False)
    return out


def _own_reward_payload(r: dict) -> dict:
    out = {"id": int(r.get("id") or 0)}
    if int(r.get("share_id") or 0) > 0:
        out["share_id"] = int(r["share_id"])
    out["expire_time"] = int(r.get("expire_time") or 0)
    out["pet_id"] = int(r.get("pet_id") or 0)
    out["del_time"] = int(r.get("del_time") or 0)
    out["index"] = int(r.get("index") or 0)
    return out


def push_payload(data: dict) -> dict:
    pa = data.get("pet_adventure") or {}
    areas = pa.get("areas") or {}
    own = pa.get("alliance_rewards") or {}
    return {"info": {
        "area_info": [_area_payload(areas[k]) for k in sorted(areas, key=lambda x: int(x))],
        "daily_adventure_nums": int(pa.get("daily_adventure_nums") or 0),
        "daily_get_share_nums": int(pa.get("daily_get_share_nums") or 0),
        "alliance_reward": [_own_reward_payload(own[k]) for k in sorted(own, key=lambda x: int(x))
                            if isinstance(own[k], dict)],
    }}


def pet_power(data: dict, pid: int) -> int:
    pc = pets.pet_cfg(pid)
    p = (data.get("pets") or {}).get(str(int(pid)))
    if not pc or not isinstance(p, dict) or not p.get("is_unlock"):
        return -1
    q = int(pc["quality"])
    lv = int(p.get("lv") or 0)
    bl = int(p.get("break_lv") or 0)
    lc = pets.level_cfg(q, lv) or {}
    ac = pets.awakening_cfg(q, bl) if bl > 0 else None
    attr = sum(int(a.get("value") or 0) for a in (p.get("attr") or []) if isinstance(a, dict))
    return int(lc.get("power") or 0) + int((ac or {}).get("power") or 0) + attr * 120


def _weighted_pick(rng, items: list[tuple[int, int]]) -> int:
    total = sum(w for _, w in items)
    if total <= 0:
        return items[0][0]
    r = rng.randrange(total)
    acc = 0
    for idx, w in items:
        acc += int(w)
        if r < acc:
            return int(idx)
    return int(items[-1][0])


def _pick_refresh_index(rng) -> int:
    items = []
    for idx in _eligible_indexes():
        a = _area_cfg(idx) or {}
        items.append((idx, int(a.get("refresh_weight") or 1)))
    return _weighted_pick(rng, items)


def _drop_roll(rates: list, rng) -> tuple[int, int]:
    total = sum(int(r[2]) for r in rates)
    roll = rng.randrange(total) if total > 0 else 0
    acc = 0
    for r in rates:
        acc += int(r[2])
        if roll < acc:
            return int(r[0]), int(r[1])
    return int(rates[-1][0]), int(rates[-1][1])


def _grant_pairs(st, pairs: list, reason: str) -> tuple[list[dict], list[dict], list[dict]]:
    res_add, bag_add, out = [], [], []
    rid_set = _res_ids()
    totals: dict[int, int] = {}
    order: list[int] = []
    for pair in pairs:
        try:
            iid, cnt = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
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
        out.append({"id": iid, "count": totals[iid]})
    return out, res_add, bag_add


# ---------------------------------------------------------------------------
# core operations (callable directly for tests)
# ---------------------------------------------------------------------------

def dispatch(st, area_id: int, pet_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    area_id, pet_id = int(area_id or 0), int(pet_id or 0)
    with st.lock:
        pa = _ensure(st, now)
        areas = pa.get("areas") or {}
        area = areas.get(str(area_id))
        if not isinstance(area, dict):
            return {"code": 3503, "reason": "unknown_area"}
        if int(area.get("pet_id") or 0) > 0:
            return {"code": 3503, "reason": "area_busy"}
        cfg = _area_cfg(int(area.get("index") or 0))
        if not cfg:
            return {"code": 3503, "reason": "area_config_missing"}
        if pet_id <= 0 or not pets.pet_cfg(pet_id):
            return {"code": 3503, "reason": "invalid_pet"}
        p = (st.data.get("pets") or {}).get(str(pet_id))
        if not isinstance(p, dict) or not p.get("is_unlock"):
            return {"code": 3503, "reason": "pet_locked"}
        for aid, a in areas.items():
            if int(a.get("pet_id") or 0) == pet_id:
                return {"code": 3503, "reason": "pet_already_dispatched", "area": int(aid)}
        power = pet_power(st.data, pet_id)
        need_power = int(cfg.get("need_pet_power") or 0)
        if power < need_power:
            return {"code": 3503, "reason": "pet_power_low", "power": power, "need_power": need_power}
        sysc = config().get("system") or {}
        limit = int(sysc.get("explore_day_times") or 4)
        used = int(pa.get("daily_adventure_nums") or 0)
        if used >= limit:
            return {"code": 3503, "reason": "daily_limit", "limit": limit}
        costs: dict[int, int] = {}
        for iid, cnt in cfg.get("explore_cost") or []:
            costs[int(iid)] = costs.get(int(iid), 0) + int(cnt)
        for iid, cnt in costs.items():
            if st.res(iid) < cnt:
                return {"code": 51, "reason": "not_enough_resource", "rid": iid,
                        "need": cnt, "have": st.res(iid)}
        spent = []
        for iid, cnt in costs.items():
            st.spend(iid, cnt)
            st.note_resource_reason(iid, "pet_adventure_dispatch")
            spent.append({"id": iid, "count": cnt})
        before = {"aid": area_id, "index": int(area["index"]), "daily": used}
        area["pet_id"] = pet_id
        area["start_time"] = now
        area["finish_time"] = now + int(cfg.get("time") or 18000)
        area["is_reward_multiple"] = False
        pa["daily_adventure_nums"] = used + 1
        st.save()
        st.audit("pet_adventure_dispatch", category="pet", before=before,
                 after={"aid": area_id, "index": int(area["index"]), "pet_id": pet_id,
                        "daily": used + 1, "finish_time": area["finish_time"]},
                 detail={"cost": spent, "need_pet_power": need_power, "pet_power": power,
                         "duration": int(cfg.get("time") or 18000)})
        return {"code": 0, "start_time": now, "finish_time": int(area["finish_time"]),
                "is_reward_multiple": False, "spent_res": spent, "daily": used + 1}


def claim_reward(st, area_id: int, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    area_id = int(area_id or 0)
    rng = rng if rng is not None else _RNG
    with st.lock:
        pa = _ensure(st, now)
        areas = pa.get("areas") or {}
        area = areas.get(str(area_id))
        if not isinstance(area, dict):
            return {"code": 3503, "reason": "unknown_area"}
        pid = int(area.get("pet_id") or 0)
        if pid <= 0:
            return {"code": 3503, "reason": "no_active_adventure"}
        if now < int(area.get("finish_time") or 0):
            return {"code": 3503, "reason": "not_finished", "finish_time": int(area["finish_time"])}
        idx = int(area.get("index") or 0)
        cfg = _area_cfg(idx)
        if not cfg:
            return {"code": 3503, "reason": "area_config_missing"}
        before = {"aid": area_id, "index": idx, "pet_id": pid,
                  "finish_time": int(area["finish_time"]), "reward": list(cfg.get("personal_reward") or [])}
        rewards, res_add, bag_add = _grant_pairs(st, cfg.get("personal_reward") or [], "pet_adventure_reward")
        # alliance reward trigger
        sysc = config().get("system") or {}
        ally = None
        prob = int(cfg.get("alliance_reward_probability") or 0)
        if prob > 0 and rng.randrange(100) < prob:
            rid = int(pa.get("next_reward_id") or 1)
            pa["next_reward_id"] = rid + 1
            ally = {
                "id": rid, "share_id": 0,
                "expire_time": now + int(sysc.get("alliance_reward_exist_time") or 1296000),
                "pet_id": pid, "index": idx,
                "del_time": now + int(sysc.get("alliance_rewar_client_show_time") or 172800),
            }
            pa.setdefault("alliance_rewards", {})[str(rid)] = ally
        # refresh area
        new_idx = _pick_refresh_index(rng)
        area["index"] = new_idx
        area["pet_id"] = 0
        area["start_time"] = 0
        area["finish_time"] = 0
        area["is_reward_multiple"] = False
        area["refresh_time"] = now
        st.save()
        ally_payload = _own_reward_payload(ally) if ally else None
        st.audit("pet_adventure_reward", category="pet", before=before,
                 after={"aid": area_id, "index": new_idx, "refresh_time": now},
                 detail={"rewards": rewards, "alliance_reward": ally_payload,
                         "daily_adventure_nums": int(pa.get("daily_adventure_nums") or 0)})
        return {"code": 0, "rewards": rewards, "res_add": res_add, "bag_add": bag_add,
                "refresh_index": new_idx, "refresh_time": now, "alliance_reward": ally_payload,
                "area": _area_payload(area), "info": push_payload(st.data)["info"]}


def share_reward(st, reward_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    reward_id = int(reward_id or 0)
    with st.lock:
        pa = _ensure(st, now)
        own = (pa.get("alliance_rewards") or {}).get(str(reward_id))
        if not isinstance(own, dict):
            return {"code": 3503, "reason": "reward_not_found"}
        if int(own.get("share_id") or 0) > 0:
            return {"code": 3503, "reason": "already_shared", "share_id": int(own["share_id"])}
        if now > int(own.get("expire_time") or 0):
            return {"code": 3503, "reason": "reward_expired"}
        sysc = config().get("system") or {}
        sid = int(pa.get("next_share_id") or 1)
        pa["next_share_id"] = sid + 1
        expire = now + int(sysc.get("alliance_reward_share_time") or 86400)
        own["share_id"] = sid
        own["expire_time"] = expire
        own["del_time"] = now + int(sysc.get("alliance_rewar_client_show_time") or 172800)
        share = {"uid": MOCK_UID, "share_id": sid, "reward_user_infos": [],
                 "expire_time": expire, "item_id": int(own.get("index") or 0),
                 "pet_id": int(own.get("pet_id") or 0), "created": now}
        pa.setdefault("alliance_shares", {})[str(sid)] = share
        st.save()
        st.audit("pet_adventure_share", category="pet", before={"reward_id": reward_id, "share_id": 0},
                 after={"reward_id": reward_id, "share_id": sid, "expire_time": expire},
                 detail={"pet_id": int(own.get("pet_id") or 0), "index": int(own.get("index") or 0)})
        return {"code": 0, "share_id": sid, "expire_time": expire,
                "reward": _own_reward_payload(own)}


def _share_info(s: dict) -> dict:
    infos = []
    for r in s.get("reward_user_infos") or []:
        if not isinstance(r, dict):
            continue
        infos.append({"uid": int(r.get("uid") or 0),
                      "reward": [{"id": int(x.get("id") or 0), "count": int(x.get("count") or 0)}
                                 for x in (r.get("reward") or []) if isinstance(x, dict)],
                      "time": int(r.get("time") or 0)})
    return {"uid": int(s.get("uid") or 0), "share_id": int(s.get("share_id") or 0),
            "reward_user_infos": infos, "expire_time": int(s.get("expire_time") or 0),
            "item_id": int(s.get("item_id") or 0)}


def self_share_list(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        pa = _ensure(st, now)
        own = pa.get("alliance_rewards") or {}
        items = [_own_reward_payload(own[k]) for k in sorted(own, key=lambda x: int(x))
                 if isinstance(own[k], dict)]
        return {"code": 0, "info": items}


def get_share_info(st, share_id: int, is_self: bool = False, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    share_id = int(share_id or 0)
    with st.lock:
        pa = _ensure(st, now)
        if is_self:
            own = pa.get("alliance_rewards") or {}
            r = own.get(str(share_id))
            if not isinstance(r, dict):
                for x in own.values():
                    if isinstance(x, dict) and int(x.get("share_id") or 0) == share_id:
                        r = x
                        break
            if not isinstance(r, dict):
                return {"code": 3503, "reason": "share_not_found"}
            sid = int(r.get("share_id") or 0)
            if sid <= 0:
                return {"code": 3503, "reason": "not_shared"}
            s = (pa.get("alliance_shares") or {}).get(str(sid))
            if not isinstance(s, dict):
                return {"code": 3503, "reason": "share_not_found"}
            return {"code": 0, "share": _share_info(s)}
        s = (pa.get("alliance_shares") or {}).get(str(share_id))
        if not isinstance(s, dict):
            return {"code": 3503, "reason": "share_not_found"}
        return {"code": 0, "share": _share_info(s)}


def alliance_reward_list(st, start: int = 1, count: int = 20, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    start = max(1, int(start or 1))
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = 20
    if count <= 0:
        count = 20
    with st.lock:
        pa = _ensure(st, now)
        max_recv = int((config().get("system") or {}).get("alliance_reward_receive_num") or 20)
        rows = []
        for sid, s in sorted((pa.get("alliance_shares") or {}).items(), key=lambda kv: int(kv[0])):
            if not isinstance(s, dict):
                continue
            if int(s.get("uid") or 0) == MOCK_UID:
                continue
            if now > int(s.get("expire_time") or 0):
                continue
            if len(s.get("reward_user_infos") or []) >= max_recv:
                continue
            rows.append(_share_info(s))
        return {"code": 0, "infos": rows[start - 1:start - 1 + count], "total": len(rows)}


def _claim_share_locked(st, pa: dict, share_id: int, now: int, rng, sysc: dict) -> dict:
    share = (pa.get("alliance_shares") or {}).get(str(int(share_id)))
    if not isinstance(share, dict):
        return {"code": 3503, "reason": "share_not_found"}
    if int(share.get("uid") or 0) == MOCK_UID:
        return {"code": 3503, "reason": "own_share"}
    if now > int(share.get("expire_time") or 0):
        return {"code": 3503, "reason": "share_expired"}
    receivers = share.setdefault("reward_user_infos", [])
    if len(receivers) >= int(sysc.get("alliance_reward_receive_num") or 20):
        return {"code": 3503, "reason": "receive_limit"}
    if any(int(r.get("uid") or 0) == MOCK_UID for r in receivers if isinstance(r, dict)):
        return {"code": 3503, "reason": "already_received"}
    if int(pa.get("daily_get_share_nums") or 0) >= int(sysc.get("alliance_reward_daily_times") or 5):
        return {"code": 3503, "reason": "daily_limit"}
    rates = (config().get("alliance_share_drop") or {}).get("rates") or []
    iid, cnt = _drop_roll(rates, rng)
    rewards, res_add, bag_add = _grant_pairs(st, [[iid, cnt]],
                                             "pet_adventure_take_share")
    receivers.append({"uid": MOCK_UID, "reward": rewards, "time": now})
    pa["daily_get_share_nums"] = int(pa.get("daily_get_share_nums") or 0) + 1
    return {"code": 0, "reward": rewards, "res_add": res_add, "bag_add": bag_add,
            "share_id": int(share_id), "daily_get_share_nums": pa["daily_get_share_nums"]}


def take_alliance_reward(st, share_id: int, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    with st.lock:
        pa = _ensure(st, now)
        sysc = config().get("system") or {}
        before = {"share_id": int(share_id or 0), "daily_get_share_nums": int(pa.get("daily_get_share_nums") or 0)}
        res = _claim_share_locked(st, pa, int(share_id or 0), now, rng, sysc)
        if res["code"] != 0:
            return res
        st.save()
        st.audit("pet_adventure_take_share", category="pet", before=before,
                 after={"share_id": res["share_id"], "daily_get_share_nums": res["daily_get_share_nums"]},
                 detail={"reward": res["reward"], "drop_id": 800095})
        return res


def batch_take_alliance_reward(st, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    with st.lock:
        pa = _ensure(st, now)
        sysc = config().get("system") or {}
        daily_limit = int(sysc.get("alliance_reward_daily_times") or 5)
        max_recv = int(sysc.get("alliance_reward_receive_num") or 20)
        remaining = daily_limit - int(pa.get("daily_get_share_nums") or 0)
        if remaining <= 0:
            return {"code": 3503, "reason": "daily_limit"}
        candidates = []
        for sid, s in sorted((pa.get("alliance_shares") or {}).items(), key=lambda kv: int(kv[0])):
            if not isinstance(s, dict):
                continue
            if int(s.get("uid") or 0) == MOCK_UID or now > int(s.get("expire_time") or 0):
                continue
            recv = s.get("reward_user_infos") or []
            if len(recv) >= max_recv or any(int(r.get("uid") or 0) == MOCK_UID for r in recv if isinstance(r, dict)):
                continue
            candidates.append(int(sid))
        if not candidates:
            return {"code": 3503, "reason": "no_share", "reward": [], "share_ids": []}
        share_ids, rewards, res_add, bag_add = [], [], [], []
        totals: dict[int, int] = {}
        order: list[int] = []
        before = {"daily_get_share_nums": int(pa.get("daily_get_share_nums") or 0)}
        for sid in candidates[:remaining]:
            r = _claim_share_locked(st, pa, sid, now, rng, sysc)
            if r["code"] != 0:
                continue
            share_ids.append(sid)
            res_add += r.get("res_add") or []
            bag_add += r.get("bag_add") or []
            for it in r["reward"]:
                iid, cnt = int(it["id"]), int(it["count"])
                if iid not in totals:
                    order.append(iid)
                    totals[iid] = 0
                totals[iid] += cnt
        rewards = [{"id": i, "count": totals[i]} for i in order]
        if not share_ids:
            return {"code": 3503, "reason": "no_share", "reward": [], "share_ids": []}
        st.save()
        st.audit("pet_adventure_batch_take_share", category="pet", before=before,
                 after={"share_ids": share_ids, "daily_get_share_nums": int(pa.get("daily_get_share_nums") or 0)},
                 detail={"rewards": rewards, "drop_id": 800095})
        return {"code": 0, "reward": rewards, "share_ids": share_ids,
                "res_add": res_add, "bag_add": bag_add,
                "daily_get_share_nums": int(pa.get("daily_get_share_nums") or 0)}


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _push_adds(srv, conn, res_add, bag_add):
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def _push_info(srv, conn):
    push(srv, conn, "notify_pet_adventure_info", push_payload(srv.state.data))


@features.handler("req_pet_adventure_dispatch")
def h_dispatch(srv, conn, req):
    req = req or {}
    res = dispatch(srv.state, int(req.get("id") or 0), int(req.get("pet_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    try:
        import daily as _daily
        _daily.add_progress(srv.state, "pet_adventure", 1)
    except Exception:  # noqa: BLE001
        pass
    if res.get("spent_res"):
        push(srv, conn, "notify_resource_update", {"type": "del", "data": res["spent_res"]})
    return ok(start_time=res["start_time"], finish_time=res["finish_time"],
              is_reward_multiple=res["is_reward_multiple"])


@features.handler("req_pet_adventure_get_reward")
def h_get_reward(srv, conn, req):
    res = claim_reward(srv.state, int((req or {}).get("id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_adds(srv, conn, res.get("res_add"), res.get("bag_add"))
    ret = ok(refresh_index=res["refresh_index"], refresh_time=res["refresh_time"])
    if res.get("alliance_reward"):
        ret["alliance_reward"] = res["alliance_reward"]
    return ret


@features.handler("req_pet_adventure_share_alliance_reward")
def h_share(srv, conn, req):
    res = share_reward(srv.state, int((req or {}).get("id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    push(srv, conn, "notify_pet_adventure_alliance_share_reward", {"time": _now()})
    _push_info(srv, conn)
    return ok(share_id=res["share_id"], expire_time=res["expire_time"])


@features.handler("req_pet_adventure_self_share_lst")
def h_self_list(srv, conn, req):
    res = self_share_list(srv.state)
    return ok(info=res["info"])


@features.handler("req_pet_adventure_get_alliance_reward_info")
def h_share_info(srv, conn, req):
    req = req or {}
    res = get_share_info(srv.state, int(req.get("share_id") or 0), bool(req.get("is_self")))
    if res["code"] != 0:
        return ok(code=res["code"])
    return ok(share_reward_info=res["share"])


@features.handler("req_pet_adventure_get_alliance_reward_list")
def h_share_list(srv, conn, req):
    req = req or {}
    res = alliance_reward_list(srv.state, int(req.get("start") or 1), int(req.get("count") or 20))
    return ok(share_reward_infos=res["infos"])


@features.handler("req_pet_adventure_take_alliance_reward")
def h_take(srv, conn, req):
    res = take_alliance_reward(srv.state, int((req or {}).get("share_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_adds(srv, conn, res.get("res_add"), res.get("bag_add"))
    return ok(reward=res["reward"])


@features.handler("req_pet_adventure_batch_take_alliance_reward")
def h_batch_take(srv, conn, req):
    res = batch_take_alliance_reward(srv.state)
    if res["code"] != 0:
        return ok(code=res["code"], reward=[], share_ids=[])
    _push_adds(srv, conn, res.get("res_add"), res.get("bag_add"))
    return ok(reward=res["reward"], share_ids=res["share_ids"])
