"""Hero Training Camp (Drill Camp): instructors, student slots, cooldowns, level reset.

Config: tools/hero_train_config.json (tools/gen_hero_train_config.py)
  * 15 slots unlocked by furnace level (13 x5, 17,19,21,23,25,26,27,28,29,30)
  * teachers = top 5 recruited heroes (lev desc, star desc, id asc)
  * a student's training_lev = min(teacher levels) capped at 100
  * ending training starts 86400s slot cooldown; clearing costs 500 diamonds
  * reset hero level -> lev=1, refunds spent Hero EXP (resource 107) from
    client hero_level.uplv_cost for levels 2..lev, starts 86400s per-hero
    cooldown; clearing costs 500 diamonds.

Documented limits: req_hero_upgrade does not immediately recompute teachers;
teacher list is refreshed on init and on every hero_training request.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "hero_train_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[hero-train] config load failed: %r" % (e,), flush=True)
            _CFG = {"system": {}, "slots": {}, "levels": {}, "refund_item": 107,
                    "teacher_count": 5, "training_level_cap": 100}
    return _CFG


def _now() -> int:
    return int(time.time())


def _ht(st) -> dict:
    d = st.data.get("hero_train")
    if not isinstance(d, dict):
        d = {}
        st.data["hero_train"] = d
    return d


def _slot_count() -> int:
    return len(config().get("slots") or {}) or 15


def _hero_payload(h: dict) -> dict:
    out = dict(h)
    out["id"] = int(h.get("id") or 0)
    out["lev"] = int(h.get("lev") or 0)
    out["star"] = int(h.get("star") or 0)
    out["skills"] = list(h.get("skills") or [])
    out["recruit_ts"] = int(h.get("recruit_ts") or 0)
    out["hint"] = bool(h.get("hint") or False)
    out["elv"] = int(h.get("elv") or 0)
    out["training_lev"] = int(h.get("training_lev") or 0)
    return out


def _sorted_teachers(data: dict) -> list[int]:
    hs = []
    for k, h in (data.get("heroes") or {}).items():
        if isinstance(h, dict):
            hs.append((int(h.get("id") or k), int(h.get("lev") or 0), int(h.get("star") or 0)))
    hs.sort(key=lambda x: (-x[1], -x[2], x[0]))
    return [x[0] for x in hs[:int(config().get("teacher_count") or 5)]]


def _boost(data: dict, teacher_ids: list[int]) -> int:
    if len(teacher_ids) < int(config().get("teacher_count") or 5):
        return 0
    levs = []
    for hid in teacher_ids:
        h = (data.get("heroes") or {}).get(str(hid))
        if isinstance(h, dict):
            levs.append(int(h.get("lev") or 0))
    if not levs:
        return 0
    return min(int(config().get("training_level_cap") or 100), min(levs))


def _recompute_locked(st) -> tuple[list[int], bool]:
    """Recompute teacher_ids + student training_lev. Caller holds st.lock."""
    data = st.data
    d = _ht(st)
    old_teachers = [int(x) for x in (d.get("teacher_ids") or [])]
    teachers = _sorted_teachers(data)
    d["teacher_ids"] = teachers
    boost = _boost(data, teachers)
    students = {int(s.get("hero_id") or 0) for s in (d.get("slots") or {}).values()
                if isinstance(s, dict) and int(s.get("hero_id") or 0) > 0}
    for k, h in (data.get("heroes") or {}).items():
        if not isinstance(h, dict):
            continue
        hid = int(h.get("id") or k)
        h["training_lev"] = boost if hid in students else 0
    return teachers, teachers != old_teachers


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        d = _ht(st)
        slots = d.get("slots")
        if not isinstance(slots, dict):
            slots = {}
            d["slots"] = slots
            changed = True
        for i in range(1, _slot_count() + 1):
            s = slots.get(str(i))
            if not isinstance(s, dict):
                slots[str(i)] = {"id": i, "hero_id": 0, "cd_until": 0}
                changed = True
            else:
                for k, v in (("id", i), ("hero_id", 0), ("cd_until", 0)):
                    if k not in s:
                        s[k] = v
                        changed = True
        if not isinstance(d.get("reset_cd"), dict):
            d["reset_cd"] = {}
            changed = True
        if not isinstance(d.get("teacher_ids"), list):
            d["teacher_ids"] = []
            changed = True
        before = list(d["teacher_ids"])
        old_train = {int(h.get("id") or k): int(h.get("training_lev") or 0)
                     for k, h in (st.data.get("heroes") or {}).items() if isinstance(h, dict)}
        teachers, _ = _recompute_locked(st)
        if teachers != before:
            changed = True
        for k, h in (st.data.get("heroes") or {}).items():
            if isinstance(h, dict) and old_train.get(int(h.get("id") or k)) != int(h.get("training_lev") or 0):
                changed = True
        if changed:
            st.save()
    return changed


def init_push(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    d = data.get("hero_train") or {}
    slots = d.get("slots") or {}
    out_slots = []
    for i in range(1, _slot_count() + 1):
        s = slots.get(str(i)) or {"id": i, "hero_id": 0, "cd_until": 0}
        until = int(s.get("cd_until") or 0)
        out_slots.append({"id": i, "hero_id": int(s.get("hero_id") or 0),
                          "cd": until * 1000 if until > now else 0})
    reset = []
    for hid, until in sorted((d.get("reset_cd") or {}).items(), key=lambda kv: int(kv[0])):
        u = int(until or 0)
        if u > now:
            reset.append({"hero_id": int(hid), "cd": u * 1000})
    return {"teacher_id_list": [int(x) for x in (d.get("teacher_ids") or [])],
            "slot_list": out_slots, "reset_info": reset}


def _cd_left_ms(until: int, now: int) -> int:
    return int(until) * 1000 if int(until or 0) > now else 0


# ---------------------------------------------------------------------------
# operations
# ---------------------------------------------------------------------------

def set_slot_hero(st, slot_id: int, hero_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    slot_id, hero_id = int(slot_id or 0), int(hero_id or 0)
    with st.lock:
        _ensure_locked(st, now)
        d = _ht(st)
        teachers, t_changed = _recompute_locked(st)
        scfg = (config().get("slots") or {}).get(str(slot_id))
        if not scfg:
            return {"code": 3503, "reason": "unknown_slot"}
        furnace = int(st.building_level(301))
        if furnace < int(scfg.get("unlock_furnace") or 13):
            return {"code": 3503, "reason": "slot_locked", "need_furnace": int(scfg.get("unlock_furnace") or 13),
                    "furnace": furnace}
        slot = d["slots"].setdefault(str(slot_id), {"id": slot_id, "hero_id": 0, "cd_until": 0})
        if hero_id == 0:
            old = int(slot.get("hero_id") or 0)
            if old <= 0:
                return {"code": 3503, "reason": "slot_empty"}
            slot["hero_id"] = 0
            slot["cd_until"] = now + int((config().get("system") or {}).get("end_training_cooling") or 86400)
            oh = (st.data.get("heroes") or {}).get(str(old))
            if isinstance(oh, dict):
                oh["training_lev"] = 0
            _recompute_locked(st)
            st.save()
            st.audit("hero_training_end", category="heroes", before={"slot": slot_id, "hero_id": old},
                     after={"slot": slot_id, "hero_id": 0, "cd_until": slot["cd_until"]},
                     detail={"cd_endtime": slot["cd_until"] * 1000})
            return {"code": 0, "cd_endtime": slot["cd_until"] * 1000,
                    "hero": _hero_payload(oh) if isinstance(oh, dict) else {},
                    "teacher_changed": t_changed, "teachers": teachers}
        # assign a student
        if int(slot.get("hero_id") or 0) > 0:
            return {"code": 3503, "reason": "slot_occupied", "hero_id": int(slot["hero_id"])}
        if int(slot.get("cd_until") or 0) > now:
            return {"code": 3503, "reason": "slot_cooldown", "ready_at": int(slot["cd_until"])}
        if len(teachers) < int(config().get("teacher_count") or 5):
            return {"code": 3503, "reason": "not_enough_teachers", "teachers": len(teachers)}
        if hero_id in teachers:
            return {"code": 3503, "reason": "hero_is_teacher"}
        h = (st.data.get("heroes") or {}).get(str(hero_id))
        if not isinstance(h, dict):
            return {"code": 3503, "reason": "hero_not_recruited"}
        for sid, s in (d.get("slots") or {}).items():
            if isinstance(s, dict) and int(s.get("hero_id") or 0) == hero_id:
                return {"code": 3503, "reason": "hero_already_in_slot", "slot": int(sid)}
        before = {"slot": slot_id, "hero_id": 0, "cd_until": int(slot.get("cd_until") or 0)}
        slot["hero_id"] = hero_id
        slot["cd_until"] = 0
        _recompute_locked(st)
        st.save()
        st.audit("hero_training_set", category="heroes", before=before,
                 after={"slot": slot_id, "hero_id": hero_id, "cd_until": 0},
                 detail={"training_lev": int(h.get("training_lev") or 0),
                         "teachers": teachers, "furnace": furnace})
        return {"code": 0, "cd_endtime": 0, "hero": _hero_payload(h),
                "teacher_changed": t_changed, "teachers": teachers}


def _ensure_locked(st, now: int):
    d = _ht(st)
    if not isinstance(d.get("slots"), dict) or not isinstance(d.get("reset_cd"), dict):
        slots = d.get("slots") if isinstance(d.get("slots"), dict) else {}
        d["slots"] = slots
        for i in range(1, _slot_count() + 1):
            slots.setdefault(str(i), {"id": i, "hero_id": 0, "cd_until": 0})
        if not isinstance(d.get("reset_cd"), dict):
            d["reset_cd"] = {}
        if not isinstance(d.get("teacher_ids"), list):
            d["teacher_ids"] = []


def clear_train_cd(st, slot_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    slot_id = int(slot_id or 0)
    with st.lock:
        _ensure_locked(st, now)
        d = _ht(st)
        slot = d["slots"].get(str(slot_id))
        if not isinstance(slot, dict):
            return {"code": 3503, "reason": "unknown_slot"}
        if int(slot.get("cd_until") or 0) <= now:
            return {"code": 3503, "reason": "no_cooldown"}
        cost = int((config().get("system") or {}).get("clean_training_cooling_cost") or 500)
        if st.res(101) < cost:
            return {"code": 51, "reason": "not_enough_diamonds", "need": cost, "have": st.res(101)}
        before = {"slot": slot_id, "cd_until": int(slot.get("cd_until") or 0)}
        st.spend(101, cost)
        st.note_resource_reason(101, "hero_training_clear_cd")
        slot["cd_until"] = 0
        st.save()
        st.audit("hero_training_clear_cd", category="heroes", before=before,
                 after={"slot": slot_id, "cd_until": 0}, detail={"cost_diamonds": cost})
        return {"code": 0, "spent_res": [{"id": 101, "count": cost}]}


def clear_reset_cd(st, hero_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    hero_id = int(hero_id or 0)
    with st.lock:
        _ensure_locked(st, now)
        d = _ht(st)
        until = int((d.get("reset_cd") or {}).get(str(hero_id)) or 0)
        if until <= now:
            return {"code": 3503, "reason": "no_cooldown"}
        if not isinstance((st.data.get("heroes") or {}).get(str(hero_id)), dict):
            return {"code": 3503, "reason": "hero_not_recruited"}
        cost = int((config().get("system") or {}).get("clean_reset_cooling_cost") or 500)
        if st.res(101) < cost:
            return {"code": 51, "reason": "not_enough_diamonds", "need": cost, "have": st.res(101)}
        before = {"hero_id": hero_id, "cd_until": until}
        st.spend(101, cost)
        st.note_resource_reason(101, "hero_training_clear_reset_cd")
        d["reset_cd"].pop(str(hero_id), None)
        st.save()
        st.audit("hero_training_clear_reset_cd", category="heroes", before=before,
                 after={"hero_id": hero_id, "cd_until": 0}, detail={"cost_diamonds": cost})
        return {"code": 0, "spent_res": [{"id": 101, "count": cost}]}


def refund_xp_for_level(level: int) -> int:
    lv = int(level or 0)
    levels = config().get("levels") or {}
    total = 0
    for i in range(2, lv + 1):
        row = levels.get(str(i))
        if row:
            total += int(row.get("xp") or 0)
    return total


def reset_hero_lev(st, hero_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    hero_id = int(hero_id or 0)
    with st.lock:
        _ensure_locked(st, now)
        d = _ht(st)
        old_teachers, _ = _recompute_locked(st)
        h = (st.data.get("heroes") or {}).get(str(hero_id))
        if not isinstance(h, dict):
            return {"code": 3503, "reason": "hero_not_recruited"}
        lev = int(h.get("lev") or 0)
        if lev <= 1:
            return {"code": 3503, "reason": "already_level1"}
        until = int((d.get("reset_cd") or {}).get(str(hero_id)) or 0)
        if until > now:
            return {"code": 3503, "reason": "reset_cooldown", "ready_at": until}
        refund = refund_xp_for_level(lev)
        before = {"hero_id": hero_id, "lev": lev, "teachers": old_teachers}
        if refund > 0:
            st.add_res(107, refund)
            st.note_resource_reason(107, "hero_training_reset_lev")
        h["lev"] = 1
        cd_until = now + int((config().get("system") or {}).get("reset_level_cooling") or 86400)
        d.setdefault("reset_cd", {})[str(hero_id)] = cd_until
        teachers, t_changed = _recompute_locked(st)
        st.save()
        st.audit("hero_training_reset_lev", category="heroes", before=before,
                 after={"hero_id": hero_id, "lev": 1, "teachers": teachers,
                        "reset_cd_until": cd_until, "refund_xp": refund},
                 detail={"refund_item": int(config().get("refund_item") or 107),
                         "cd_endtime": cd_until * 1000,
                         "refund_formula": "sum(hero_level.uplv_cost[2] for levels 2..lev)"})
        return {"code": 0, "refund": refund, "cd_endtime": cd_until * 1000,
                "ret_items": ([{"id": int(config().get("refund_item") or 107), "count": refund}]
                              if refund > 0 else []),
                "hero": _hero_payload(h), "teachers": teachers,
                "teacher_changed": teachers != old_teachers}


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _push_res_del(srv, conn, spent):
    if spent:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": spent})


@features.handler("req_hero_training_set_slot_hero")
def h_set_slot(srv, conn, req):
    req = req or {}
    res = set_slot_hero(srv.state, int(req.get("slot_id") or 0), int(req.get("hero_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    push(srv, conn, "notify_hero_update", {"data": res["hero"], "fragment_num": 0})
    if res.get("teacher_changed"):
        push(srv, conn, "notify_hero_training_teacher_update",
             {"teacher_id_list": res.get("teachers") or []})
    return ok(cd_endtime=int(res.get("cd_endtime") or 0), result=res["hero"])


@features.handler("req_hero_training_reset_hero_lev")
def h_reset_lev(srv, conn, req):
    res = reset_hero_lev(srv.state, int((req or {}).get("hero_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    if res.get("refund"):
        push(srv, conn, "notify_resource_update",
             {"type": "add", "data": [{"id": int(config().get("refund_item") or 107),
                                       "count": int(res["refund"])}]})
    push(srv, conn, "notify_hero_update", {"data": res["hero"], "fragment_num": 0})
    if res.get("teacher_changed"):
        push(srv, conn, "notify_hero_training_teacher_update",
             {"teacher_id_list": res.get("teachers") or []})
    return ok(ret_item=res.get("ret_items") or [], cd_endtime=int(res.get("cd_endtime") or 0))


@features.handler("req_hero_training_train_clear_cd")
def h_clear_train_cd(srv, conn, req):
    res = clear_train_cd(srv.state, int((req or {}).get("slot_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_res_del(srv, conn, res.get("spent_res"))
    return ok()


@features.handler("req_hero_training_reset_lev_clear_cd")
def h_clear_reset_cd(srv, conn, req):
    res = clear_reset_cd(srv.state, int((req or {}).get("hero_id") or 0))
    if res["code"] != 0:
        return ok(code=res["code"])
    _push_res_del(srv, conn, res.get("spent_res"))
    return ok()
