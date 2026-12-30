"""Hero skill upgrades (req_hero_upgrade_skill) with real manual item costs.

Config: tools/hero_skill_config.json (gen_hero_skill_config.py; client v1.35.46
game_config_default_hero_skill_upgrade + hero_config):
  * heroes: per hero id -> quality (3 Rare / 4 Epic / 5 Legendary), normal
    skill id, skills [{id, pos}] for skill_01..skill_06 (pos 1..6)
  * upgrade: key "quality:pos:level" -> {need_star, power, cost [item, count]}
    - need_star = client star_lv threshold (0/6/12/18/24 = 0/1/2/3/4 stars;
      hero star field is star_lv 0..30, see heroes.py)
    - cost: manual item per quality & pos group (q3 500202/500212,
      q4 500201/500211, q5 500200/500210) x 10/30/50/75 for level 2..5;
      level 1 is free/unlocked.

Rules:
  * hero must be owned; skillid must be one of the hero's skill_01..06 ids
    (skill_normal is not upgradable) -> else 3503
  * level 5 is max -> 3503
  * hero.star (star_lv) >= next level need_star -> else 3503
  * backpack manual item count >= cost -> else 51 (nothing consumed)
  * on success: item consumed (notify_backpack_update del), skill lv +1,
    state saved, audit hero_upgrade_skill, notify_hero_update pushed,
    response {code: 0, result: hero}

State: hero.skills = [{id, lv}] (owned heroes). ensure_state() adds missing
config skills (and skill_normal) at lv 1 for heroes created before the skill
system existed.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
MAX_SKILL_LV = 5


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "hero_skill_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[hero_skills] config load failed: %r" % (e,), flush=True)
            _CFG = {"heroes": {}, "upgrade": {}}
    return _CFG


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def hero_def(hid: int) -> dict | None:
    d = (config().get("heroes") or {}).get(str(_int(hid)))
    return d if isinstance(d, dict) else None


def skill_def(hid: int, skillid: int) -> dict | None:
    d = hero_def(hid)
    if not d:
        return None
    for sk in d.get("skills") or []:
        if _int(sk.get("id")) == _int(skillid):
            return sk
    return None


def upgrade_row(quality: int, pos: int, level: int) -> dict | None:
    r = (config().get("upgrade") or {}).get("%d:%d:%d" % (int(quality), int(pos), int(level)))
    return r if isinstance(r, dict) else None


def _skill_map(h: dict) -> dict:
    out: dict = {}
    for sk in (h.get("skills") or []):
        if isinstance(sk, dict) and _int(sk.get("id")) > 0:
            out[_int(sk.get("id"))] = _int(sk.get("lv"), 1) or 1
    return out


def normalize_skills(h: dict, hid: int | None = None) -> bool:
    """Ensure hero.skills contains skill_normal + every config skill (lv>=1)."""
    hid = _int(hid if hid is not None else h.get("id"))
    d = hero_def(hid)
    if not d:
        return False
    cur = _skill_map(h)
    new_list = []
    used = set()
    normal = _int(d.get("normal"))
    if normal > 0:
        new_list.append({"id": normal, "lv": max(1, cur.get(normal, 1))})
        used.add(normal)
    for sk in d.get("skills") or []:
        sid = _int(sk.get("id"))
        if sid <= 0 or sid in used:
            continue
        new_list.append({"id": sid, "lv": max(1, cur.get(sid, 1))})
        used.add(sid)
    for sk in (h.get("skills") or []):
        if isinstance(sk, dict) and _int(sk.get("id")) > 0 and _int(sk.get("id")) not in used:
            new_list.append({"id": _int(sk.get("id")), "lv": max(1, _int(sk.get("lv"), 1))})
            used.add(_int(sk.get("id")))
    old = [(s.get("id"), s.get("lv")) for s in (h.get("skills") or []) if isinstance(s, dict)]
    new_sig = [(s["id"], s["lv"]) for s in new_list]
    if old == new_sig:
        return False
    h["skills"] = new_list
    return True


def ensure_state(st) -> int:
    """Fill missing skill entries for all owned heroes (idempotent)."""
    changed = 0
    with st.lock:
        for hid_s, h in (st.data.get("heroes") or {}).items():
            if not isinstance(h, dict):
                continue
            try:
                if normalize_skills(h, _int(h.get("id"), _int(hid_s))):
                    changed += 1
            except Exception:  # noqa: BLE001
                continue
        if changed:
            st.save()
    return changed


def upgrade(st, hid: int, skillid: int) -> dict:
    """Upgrade one hero skill by one level against real manual item cost."""
    hid, skillid = _int(hid), _int(skillid)
    with st.lock:
        h = st.hero(hid)
        if not isinstance(h, dict):
            return {"code": 3503, "reason": "hero_not_owned"}
        d = hero_def(hid)
        if not d:
            return {"code": 3503, "reason": "hero_config_missing"}
        normalize_skills(h, hid)
        sdef = skill_def(hid, skillid)
        if not sdef:
            return {"code": 3503, "reason": "skill_not_in_hero", "hero": h}
        pos = _int(sdef.get("pos"))
        quality = _int(d.get("quality"), 5)
        entry = next((s for s in h["skills"] if _int(s.get("id")) == skillid), None)
        lv = _int(entry.get("lv"), 1) if entry else 1
        if lv >= MAX_SKILL_LV:
            return {"code": 3503, "reason": "skill_max_level", "lv": lv, "hero": h}
        nxt = lv + 1
        row = upgrade_row(quality, pos, nxt)
        if not row:
            return {"code": 3503, "reason": "upgrade_config_missing", "quality": quality, "pos": pos, "level": nxt}
        star_lv = max(0, _int(h.get("star"), 0))
        need_star = _int(row.get("need_star"), 0)
        if star_lv < need_star:
            return {"code": 3503, "reason": "star_too_low", "need_star": need_star,
                    "star_lv": star_lv, "hero": h}
        cost = row.get("cost") or []
        iid = _int(cost[0]) if len(cost) >= 2 else 0
        cnt = _int(cost[1]) if len(cost) >= 2 else 0
        have = st.item_count(iid) if iid > 0 else 0
        if cnt > 0 and have < cnt:
            return {"code": 51, "reason": "item_not_enough", "item": iid, "need": cnt,
                    "have": have, "hero": h}
        if cnt > 0:
            st.add_item(iid, -cnt)
        entry["lv"] = nxt
        st.save()
        st.audit("hero_upgrade_skill", category="heroes",
                 before={"hero_id": hid, "skill_id": skillid, "lv": lv, "item": iid, "have": have},
                 after={"hero_id": hid, "skill_id": skillid, "lv": nxt, "item": iid,
                        "have": max(0, have - cnt) if iid > 0 else 0},
                 detail={"cost_item": iid, "cost_count": cnt, "quality": quality, "pos": pos,
                         "need_star": need_star, "star_lv": star_lv,
                         "power": _int(row.get("power")), "level": nxt})
        return {"code": 0, "hero": h, "lv": nxt, "power": _int(row.get("power")),
                "item": iid, "count": cnt, "reason": "ok"}


@features.handler("req_hero_upgrade_skill")
def h_hero_upgrade_skill(srv, conn, req):
    req = req or {}
    st = srv.state
    hid = _int(req.get("id"))
    skillid = _int(req.get("skillid"))
    res = upgrade(st, hid, skillid)
    code = _int(res.get("code"))
    if code != 0:
        return ok(code=code)
    if _int(res.get("count")) > 0 and _int(res.get("item")) > 0:
        push(srv, conn, "notify_backpack_update",
             {"type": "del", "data": [{"id": _int(res["item"]), "count": _int(res["count"])}]})
    hero = res["hero"]
    push(srv, conn, "notify_hero_update", {"data": hero, "fragment_num": 0})
    return ok(code=0, result=hero)


# keep time import used by future timing extensions
_ = time
