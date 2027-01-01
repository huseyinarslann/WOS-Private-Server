"""Shared battlefield model for Arsenal War & Arsenal League (Foundry Battle).

Used by arsenal_war.py and arsenal_league.py (`register(module)` at import).

Real config (arsenal_war_config.json / arsenal_league_config.json):
  * buildings (11): client arsenalwar_building.lua rows:
      type 201 Imperial Foundry (1), 202 Prototype Site (2), 203 Repair Facility (4),
      204 Munitions Warehouse (1), 205 Mercenary Camp (1), 206 Transit Station (1),
      207 Boiler Room (1)
      first_integral [alliance, personal] first-control bonus
      continued_integral [alliance, personal] points per second while held
      continued_storage direct payout capacity (overflow beyond it is split 50/50
      between score and a bubble; the bubble scatters as Arsenal Supplies crumbs
      when the building falls)
      personal_points_speedup [hold_seconds, personal/s after] (30 min double)
      control_time 120s (halved while holding Boiler Room 207), open 180/900s
  * map_obj footprint, mass {persons_max 5, prepare_time [60,120,180,300]}
  * match_config: call_npc_* (Mercenary Camp strikes), hospital_speed 10000,
    hospital_free 1, burn_speed/burn_time/fix_time/fix_value/outfire_cost,
    relocation_free_cd

March states: client march_state_enum {finish 0, idle 1, moving 2, working 3,
returning 4, preparing 5}; march types from world_common_def slot5
(5 help_city, 601 atk_arsenal_building, 602 recon_arsenal_building,
603 mass_arsenal_building, 604 arsenal_war_take_crumb, 605 collect_weapon_workshop,
606 recon_weapon_workshop, 701 zombie_atk_center, 702 zombie_atk_building).

Simulated opponent (single-player mock): enemy legion aid = 90001 + (legion % 64)
holds the first Prototype Site (building id 2) with an estimated garrison power;
two simulated alliance members are stationed as embassy help marches at the
player's city. All estimates are flagged `estimated` in audit detail/meta.
"""
from __future__ import annotations

import math
import time

import features
import hospital as hospital_mod
import live_state
from features import ok, push

# march_state_enum (game_proto_world_common_def.lua)
ST_FINISH = 0
ST_IDLE = 1
ST_MOVING = 2
ST_WORKING = 3
ST_RETURNING = 4
ST_PREPARING = 5

# march_type (game_proto_world_common_def.lua slot5)
T_HELP_CITY = 5
T_ATK_BUILDING = 601
T_RECON_BUILDING = 602
T_MASS_BUILDING = 603
T_TAKE_CRUMB = 604
T_COLLECT_WORKSHOP = 605
T_RECON_WORKSHOP = 606
T_ZOMBIE_CENTER = 701
T_ZOMBIE_BUILDING = 702
BUILDING_MARCH_TYPES = (T_ATK_BUILDING, T_MASS_BUILDING)

# world_mapobj type numbers (game_proto_world_common_def.lua)
MAPOBJ_TYPE = {201: 22, 202: 23, 203: 24, 204: 25, 205: 26, 206: 27, 207: 28, 208: 29, 209: 30}
MAPOBJ_FIELD = {22: "map_arsenal_center", 23: "map_arsenal_treatment_plant",
                24: "map_arsenal_factory", 25: "map_arsenal_warehouse",
                26: "map_arsenal_zombie_camp", 27: "map_arsenal_parking_apron",
                28: "map_arsenal_power_station", 29: "map_arsenal_weapon_workshop",
                30: "map_arsenal_war_crumb"}
WORKSHOP_TYPE = 29
WORKSHOP_SPOTS = {
    1: [(320, 320), (700, 320), (320, 700), (700, 700)],
    2: [(510, 150), (510, 870), (150, 510), (870, 510)],
}
BOILER_TYPE = 207      # steamBoiler_: control time -50% while held
TRANSIT_TYPE = 206     # transferStation_: relocation cooldown -50% while held
WAREHOUSE_TYPE = 204   # arsenal_: [4,2001,1,4,2002,1] (+15% dmg, -15% dmg taken)
CAMP_TYPE = 205        # mercenaryCamp_: call_zombie strikes
EMBASSY_CAP = 10       # estimated: help-march capacity of own city
MARCH_POWER = 1_000_000        # estimated own march power
ENEMY_DEF_POWER = 300_000      # estimated simulated enemy garrison power (Prototype Site 2)
WALL_MAX = 10000               # estimated city wall defence pool
CRUMB_LIFE = 300               # estimated Arsenal Supplies lifetime (s)
MAX_CRUMB_PARTS = 5


def _int(v, d=0) -> int:
    try:
        if v is None:
            return d
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return d


def _cfgm(mod) -> dict:
    try:
        return mod.config() or {}
    except Exception:  # noqa: BLE001
        return {}


def _mc(mod) -> dict:
    return _cfgm(mod).get("match_config") or {}


def default_battle_state() -> dict:
    return {
        "objs": {}, "battle_start_ts": 0,
        "battle_score": {"1": 0, "2": 0}, "personal_score": 0,
        "battle_accrue_ts": 0, "crumbs": {}, "next_crumb_id": 1,
        "embassies": [], "next_embassy": 1,
        "wounded": {}, "heal": None, "free_heal_cnt": 0, "healed_total": {},
        "wall": {"wound": 0, "max_wound": 0, "burn_start": 0, "burn_end": 0,
                 "burn_speed": 0, "fix_cd": 0, "last_burn_ts": 0},
        "watch": False, "watch_ts": 0, "mvp_watch": {}, "expressions": {},
        "zombie_marches": [], "next_zombie": 1,
        "workshops": {}, "workshop_waves_done": [], "next_workshop_id": 1,
    }


def enemy_aid(sw: dict) -> int:
    return 90001 + (_int(sw.get("legion_id"), 1) % 64)


def own_holds_type(sw: dict, btype: int) -> bool:
    """True when own side holds `btype` with at least one garrison march."""
    for o in (sw.get("objs") or {}).values():
        if isinstance(o, dict) and _int(o.get("type")) == int(btype) \
                and _int(o.get("side")) == 1 and o.get("garrison"):
            return True
    return False


def _bconf(mod, btype: int) -> dict:
    for r in (_cfgm(mod).get("buildings") or []):
        if _int(r.get("type")) == int(btype):
            return r
    return {}


def _bconf_by_id(mod, bid: int) -> dict:
    for r in (_cfgm(mod).get("buildings") or []):
        if _int(r.get("id")) == int(bid):
            return r
    return {}


def _max_persons(mod) -> int:
    return max(1, _int((_cfgm(mod).get("mass") or {}).get("persons_max"), 5))


def _battlefield_id(sw: dict) -> str:
    return "arsenal_battle_%s_%s" % (sw.get("season", 1), sw.get("cycle_start", 0))


def _crumb_at(sw: dict, x: int, y: int):
    for c in (sw.get("crumbs") or {}).values():
        if isinstance(c, dict) and _int(c.get("x")) == int(x) and _int(c.get("y")) == int(y):
            return c
    return None


def _building_by_id(sw: dict, bid: int):
    for o in (sw.get("objs") or {}).values():
        if isinstance(o, dict) and _int(o.get("id")) == int(bid):
            return o
    return None


def _building_at(sw: dict, point):
    if not isinstance(point, dict):
        return None
    return (sw.get("objs") or {}).get("%d,%d" % (_int(point.get("x")), _int(point.get("y"))))


def _march(sw: dict, mid: int):
    m = (sw.get("marches") or {}).get(str(int(mid)))
    return m if isinstance(m, dict) else None


def ensure(mod, st, sw: dict, now: int, info: dict | None = None) -> bool:
    """Lazily create battlefield state (11 buildings, enemy garrison, embassies,
    wall, clinic) inside `sw`; migrates older states in place."""
    now = int(now)
    changed = False
    dflt = default_battle_state()
    for k, v in dflt.items():
        if k not in sw or (k in ("battle_score", "wall", "mvp_watch", "expressions", "crumbs") and not isinstance(sw.get(k), dict)):
            sw[k] = v
            changed = True
    if not isinstance(sw.get("wounded"), dict):
        sw["wounded"] = {}
        changed = True
    if not isinstance(sw.get("embassies"), list):
        sw["embassies"] = []
        changed = True
    if not isinstance(sw.get("zombie_marches"), list):
        sw["zombie_marches"] = []
        changed = True
    if not isinstance(sw.get("healed_total"), dict):
        sw["healed_total"] = {}
        changed = True
    if not isinstance(sw.get("workshops"), dict):
        sw["workshops"] = {}
        changed = True
    if not isinstance(sw.get("workshop_waves_done"), list):
        sw["workshop_waves_done"] = []
        changed = True
    if info is None:
        try:
            info = mod._info(sw, now)
        except Exception:  # noqa: BLE001
            info = {}
    if not _int(sw.get("battle_start_ts"), 0):
        sw["battle_start_ts"] = _int((info or {}).get("battle_start"), now) or now
        changed = True
    if not sw.get("objs"):
        objs = {}
        for row in (_cfgm(mod).get("buildings") or []):
            x, y = _int(row.get("x")), _int(row.get("y"))
            objs["%d,%d" % (x, y)] = {
                "id": _int(row.get("id")), "type": _int(row.get("type")), "x": x, "y": y,
                "aid": 0, "side": 0, "state": 0, "time": 0, "uid": 0,
                "garrison": [], "control_aid": 0, "control_end": 0,
                "paid": 0, "overflow": 0, "hold_start": 0, "last_accrue": 0,
                "first_occupy": [], "scores": [], "call_zombie_time": 0,
                "zombie_count": 0, "buffs": [], "def_power": 0,
            }
        sw["objs"] = objs
        changed = True
        # simulated enemy legion garrison on the first Prototype Site (id 2)
        b2 = _building_by_id(sw, 2)
        if b2 is not None:
            b2.update({"aid": enemy_aid(sw), "side": 2, "state": 1, "uid": 0,
                       "def_power": ENEMY_DEF_POWER,
                       "scores": [{"aid": enemy_aid(sw), "score": 0}]})
        # wall (alliance war city wall)
        bs = _int(_mc(mod).get("burn_speed"), 533)
        sw["wall"] = {"wound": WALL_MAX, "max_wound": WALL_MAX, "burn_start": 0,
                      "burn_end": 0, "burn_speed": bs, "fix_cd": 0, "last_burn_ts": now}
        # embassy help marches: two simulated alliance members at own city
        city = sw.get("city_point") or {"x": 512, "y": 512}
        try:
            mem = [u for u in mod._members(st) if _int(u) != mod.MOCK_UID][:2]
        except Exception:  # noqa: BLE001
            mem = []
        emb = []
        nid = _int(sw.get("next_embassy"), 1)
        for u in mem:
            emb.append({"owner": _int(u), "id": nid, "uid": _int(u), "type": T_HELP_CITY,
                        "state": ST_WORKING, "starttime": now, "endtime": now,
                        "aid": mod.MOCK_AID, "endpoint": dict(city), "target": mod.MOCK_UID})
            nid += 1
        sw["embassies"] = emb
        sw["next_embassy"] = nid
    if not _int(sw.get("battle_accrue_ts"), 0):
        sw["battle_accrue_ts"] = now
        changed = True
    if changed:
        st.save()
    return changed


# ---------------------------------------------------------------------------
# map object payloads / detail helpers
# ---------------------------------------------------------------------------

def _building_buffs(mod, b: dict, now: int) -> list[dict]:
    out = []
    if _int(b.get("type")) == WAREHOUSE_TYPE and _int(b.get("aid")) == mod.MOCK_AID:
        # arsenal_ config buff [4, 2001, 1, 4, 2002, 1]: two effect groups of 1s?
        for bid, val in ((2001, 1500), (2002, 1500)):
            out.append({"id": bid, "value": {"value": val, "time": 0}})
    for x in (b.get("buffs") or []):
        if isinstance(x, dict):
            out.append(x)
    return out


def mapobj_payload(mod, sw: dict, b: dict, now: int) -> dict:
    t = MAPOBJ_TYPE.get(_int(b.get("type")), 0)
    field = MAPOBJ_FIELD.get(t, "map_arsenal_center")
    mb = {
        "id": _int(b.get("id")), "aid": _int(b.get("aid")), "state": _int(b.get("state")),
        "time": _int(b.get("time")), "uid": _int(b.get("uid")),
        "scores": [{"aid": _int(s.get("aid")), "score": _int(s.get("score"))}
                   for s in (b.get("scores") or [])],
        "persons_max": _max_persons(mod), "score_begin": _int(b.get("hold_start")),
        "buffs": _building_buffs(mod, b, now),
        "call_zombie_time": _int(b.get("call_zombie_time")),
        "zombie_count": _int(b.get("zombie_count")),
        "overflow": _int(b.get("overflow")),
        "first_occupy": [{"aid": _int(f.get("aid")), "tag": bool(f.get("tag"))}
                         for f in (b.get("first_occupy") or [])],
        "side": _int(b.get("side")),
    }
    return {"id": _int(b.get("id")), "type": t,
            "point": {"x": _int(b.get("x")), "y": _int(b.get("y"))}, field: mb}


def _crumb_payload(c: dict) -> dict:
    return {"id": _int(c.get("id")), "type": 30,
            "point": {"x": _int(c.get("x")), "y": _int(c.get("y"))},
            "map_arsenal_war_crumb": {"parent_id": _int(c.get("parent")),
                                      "integral": _int(c.get("integral"))}}


def mapobj_push(mod, sw: dict, b: dict, now: int) -> tuple[str, dict]:
    t = MAPOBJ_TYPE.get(_int(b.get("type")), 0)
    return ("notify_%s_mapobj_update" % mod.__name__,
            {"point": {"x": _int(b.get("x")), "y": _int(b.get("y"))},
             "change": mapobj_payload(mod, sw, b, now), "type": t,
             "battlefield_id": _battlefield_id(sw)})


def march_detail(mod, st, m: dict) -> dict:
    a = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return {"owner": _int(m.get("owner"), mod.MOCK_UID), "id": _int(m.get("id")),
            "hero_map": [], "soldier_map": [], "state": _int(m.get("state"), ST_MOVING),
            "endtime": _int(m.get("endtime")), "starttime": _int(m.get("starttime")),
            "nickName": "Chief", "abbr": str(a.get("abbr") or "MOCK"),
            "aid": _int(a.get("aid"), mod.MOCK_AID), "persons_max": _max_persons(mod),
            "power": _int(m.get("power"), MARCH_POWER), "troop_limit": 1000,
            "mass_soldier_max_num": 1000}


def _march_del_push(mod, mid: int, owner: int | None = None) -> tuple[str, dict]:
    return ("notify_world_march_del",
            {"id": int(mid), "owner": int(mod.MOCK_UID if owner is None else owner),
             "type": 0, "kid": live_state.WORLD_KID})


def _pairs_positive(d: dict) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in sorted(d.items(), key=lambda kv: int(kv[0]))
            if _int(v) > 0]


def _pairs_changed(d: dict) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in sorted(d.items(), key=lambda kv: int(kv[0]))]


def _heal_payload(heal) -> dict:
    if not isinstance(heal, dict) or not heal.get("pairs"):
        return {}
    return {"soldiers": [{"k": _int(k), "v": _int(v)} for k, v in heal["pairs"]],
            "finish_ts": _int(heal.get("finish_ts")), "total_time": _int(heal.get("total_time"))}


def _wall_burn_data(wall: dict) -> dict:
    if _int(wall.get("burn_end")) > 0:
        return {"starttime": _int(wall.get("burn_start")), "endtime": _int(wall.get("burn_end")),
                "speed": _int(wall.get("burn_speed"))}
    return {}


def _zombie_attacks(sw: dict) -> list[dict]:
    return [z for z in (sw.get("zombie_marches") or []) if isinstance(z, dict)]


def _workshop_payload(w: dict) -> dict:
    return {"id": _int(w.get("id")), "type": WORKSHOP_TYPE,
            "point": {"x": _int(w.get("x")), "y": _int(w.get("y"))},
            "map_arsenal_weapon_workshop": {
                "id": _int(w.get("id")), "uid": _int(w.get("uid")), "aid": _int(w.get("aid")),
                "march_id": _int(w.get("march_id")), "begin_time": _int(w.get("begin")),
                "count": _int(w.get("count")), "side": _int(w.get("side"))}}


def _workshops_advance(mod, st, sw: dict, now: int, pushes: list) -> bool:
    """Weapon Workshop waves (config workshop.waves: at 900s/1200s after battle
    start, 4 workshops x 4800 pts each; estimated from web guides), collection
    completion (60s gather by a working type-605 march) and expiry."""
    pref = mod.__name__
    changed = False
    ws = sw.setdefault("workshops", {})
    done = sw.setdefault("workshop_waves_done", [])
    cfg = (_cfgm(mod).get("workshop") or {})
    waves = cfg.get("waves") or [{"at": 900, "count": 4, "points": 4800},
                                 {"at": 1200, "count": 4, "points": 4800}]
    bstart = _int(sw.get("battle_start_ts"), now)
    elapsed = int(now) - bstart
    lifetime = _int(cfg.get("lifetime_sec"), 900)
    for wi, wave in enumerate(waves, start=1):
        if wi in done or elapsed < _int(wave.get("at"), 0):
            continue
        done.append(wi)
        changed = True
        spots = WORKSHOP_SPOTS.get(wi) or [(300 + 30 * i, 300 + 30 * i) for i in range(8)]
        cnt = min(_int(wave.get("count"), 4), len(spots))
        for i in range(cnt):
            x, y = spots[i]
            wid = _int(sw.get("next_workshop_id"), 1)
            sw["next_workshop_id"] = wid + 1
            w = {"id": wid, "x": x, "y": y, "aid": 0, "uid": 0, "side": 0, "march_id": 0,
                 "begin": 0, "count": _int(wave.get("points"), 4800), "wave": wi,
                 "spawn": int(now), "expire": int(now) + lifetime}
            ws["%d,%d" % (x, y)] = w
            st.audit("%s_weapon_workshop_spawn" % pref, category="activities",
                     before={"wave": wi, "workshops": len(ws) - 1},
                     after={"workshop_id": wid, "point": {"x": x, "y": y}, "count": w["count"]},
                     detail={"wave": wi, "elapsed": elapsed, "lifetime_sec": lifetime,
                             "ts": int(now), "estimated": True})
            pushes.append(("notify_%s_mapobj_add" % pref,
                           {"obj": _workshop_payload(w), "battlefield_id": _battlefield_id(sw)}))
    collect_sec = _int(cfg.get("collect_sec"), 60)
    for key in list(ws.keys()):
        w = ws.get(key)
        if not isinstance(w, dict):
            ws.pop(key, None)
            continue
        mid = _int(w.get("march_id"), 0)
        if _int(w.get("aid")) == mod.MOCK_AID and mid:
            m = _march(sw, mid)
            if m is None or _int(m.get("state")) != ST_WORKING:
                w.update({"aid": 0, "uid": 0, "side": 0, "march_id": 0, "begin": 0})
                changed = True
                pushes.append(("notify_%s_mapobj_update" % pref,
                               {"point": {"x": _int(w.get("x")), "y": _int(w.get("y"))},
                                "change": _workshop_payload(w), "type": WORKSHOP_TYPE,
                                "battlefield_id": _battlefield_id(sw)}))
                continue
            if int(now) >= _int(w.get("begin"), 0) + collect_sec:
                sc = sw.setdefault("battle_score", {"1": 0, "2": 0})
                gain = _int(w.get("count"))
                sc["1"] = _int(sc.get("1")) + gain
                ws.pop(key, None)
                m["state"] = ST_RETURNING
                m["endtime"] = int(now)
                changed = True
                st.audit("%s_weapon_workshop_collected" % pref, category="activities",
                         before={"workshop_id": _int(w.get("id")), "count": gain},
                         after={"battle_score": dict(sc), "march_id": mid},
                         detail={"wave": _int(w.get("wave")),
                                 "point": {"x": _int(w.get("x")), "y": _int(w.get("y"))},
                                 "ts": int(now)})
                pushes.append(("notify_%s_mapobj_del" % pref,
                               {"point": {"x": _int(w.get("x")), "y": _int(w.get("y"))},
                                "type": WORKSHOP_TYPE, "battlefield_id": _battlefield_id(sw)}))
                pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
                continue
        if not _int(w.get("march_id")) and int(now) > _int(w.get("expire"), now + 1):
            ws.pop(key, None)
            changed = True
            pushes.append(("notify_%s_mapobj_del" % pref,
                           {"point": {"x": _int(w.get("x")), "y": _int(w.get("y"))},
                            "type": WORKSHOP_TYPE, "battlefield_id": _battlefield_id(sw)}))
    return changed


# ---------------------------------------------------------------------------
# accrual engine (arrivals, control completion, points, crumbs, clinic, wall)
# ---------------------------------------------------------------------------

def _control_secs(mod, sw: dict, btype: int) -> int:
    base = _int(_bconf(mod, btype).get("control_time"), 120) or 120
    boiler = next((o for o in (sw.get("objs") or {}).values()
                   if _int(o.get("type")) == BOILER_TYPE), None)
    if boiler is not None and _int(boiler.get("aid")) == mod.MOCK_AID and bool(boiler.get("garrison")):
        base = max(1, base // 2)
    return base


def _scatter_crumbs(mod, st, sw: dict, b: dict, now: int, pushes: list) -> int:
    ov = _int(b.get("overflow"))
    if ov <= 0:
        return 0
    n = min(MAX_CRUMB_PARTS, max(1, ov // 500))
    part = ov // n
    rem = ov - part * n
    offs = [(1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)]
    total = 0
    for i in range(n):
        cid = _int(sw.get("next_crumb_id"), 1)
        sw["next_crumb_id"] = cid + 1
        gain = part + (rem if i == n - 1 else 0)
        dx, dy = offs[i % len(offs)]
        c = {"id": cid, "parent": _int(b.get("id")), "x": _int(b.get("x")) + dx,
             "y": _int(b.get("y")) + dy, "integral": gain, "aid": 0,
             "created": int(now), "expire": int(now) + CRUMB_LIFE}
        sw.setdefault("crumbs", {})[str(cid)] = c
        total += gain
        pushes.append(("notify_%s_mapobj_add" % mod.__name__,
                       {"obj": _crumb_payload(c), "battlefield_id": _battlefield_id(sw)}))
    b["overflow"] = 0
    st.audit("%s_building_overflow_scatter" % mod.__name__, category="activities",
             before={"building": b["id"], "overflow": ov},
             after={"crumbs": n, "total": total},
             detail={"ts": int(now), "estimated": True, "crumb_seconds": CRUMB_LIFE})
    return total


def _arrive_march(mod, st, sw: dict, m: dict, now: int, pushes: list) -> None:
    pref = mod.__name__
    ep = m.get("endpoint") or {}
    x, y = _int(ep.get("x")), _int(ep.get("y"))
    mtype = _int(m.get("type"))
    mid = _int(m.get("id"))
    crumb = _crumb_at(sw, x, y)
    if crumb is not None and mtype in (T_TAKE_CRUMB, 1) and _int(crumb.get("aid")) == 0 \
            and now <= _int(crumb.get("expire"), now + 1):
        crumb["aid"] = mod.MOCK_AID
        gain = _int(crumb.get("integral"))
        sc = sw.setdefault("battle_score", {"1": 0, "2": 0})
        sc["1"] = _int(sc.get("1")) + gain
        sw.setdefault("crumbs", {}).pop(str(crumb["id"]), None)
        m["state"] = ST_RETURNING
        m["endtime"] = int(now)
        st.audit("%s_crumb_collected" % pref, category="activities",
                 before={"crumb": crumb["id"], "integral": gain},
                 after={"battle_score": dict(sc)},
                 detail={"march_id": mid, "ts": int(now)})
        pushes.append(("notify_%s_mapobj_del" % pref,
                       {"point": {"x": x, "y": y}, "type": 30,
                        "battlefield_id": _battlefield_id(sw)}))
        pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        return
    wshop = (sw.get("workshops") or {}).get("%d,%d" % (x, y))
    if isinstance(wshop, dict) and not _int(wshop.get("aid")) \
            and mtype in (T_COLLECT_WORKSHOP, T_ATK_BUILDING, 1):
        wshop.update({"aid": mod.MOCK_AID, "uid": mod.MOCK_UID, "side": 1,
                      "march_id": mid, "begin": int(now)})
        m["state"] = ST_WORKING
        pushes.append(("notify_%s_mapobj_update" % pref,
                       {"point": {"x": x, "y": y}, "change": _workshop_payload(wshop),
                        "type": WORKSHOP_TYPE, "battlefield_id": _battlefield_id(sw)}))
        pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        return
    b = _building_at(sw, {"x": x, "y": y})
    if b is None:
        m["state"] = ST_WORKING
        pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        return
    bconf = _bconf(mod, _int(b.get("type")))
    open_at = _int(sw.get("battle_start_ts"), now) + _int(bconf.get("open"), 0)
    if now < open_at:
        m["endtime"] = open_at
        return
    aid = _int(b.get("aid"))
    ea = enemy_aid(sw)
    gar = b.setdefault("garrison", [])
    if aid == mod.MOCK_AID:
        m["state"] = ST_WORKING
        if mid not in gar:
            gar.append(mid)
        if _int(b.get("last_accrue"), 0) == 0:
            b["last_accrue"] = int(now)
        if _int(b.get("hold_start"), 0) == 0:
            b["hold_start"] = int(now)
        st.audit("%s_building_reinforce" % pref, category="activities",
                 before={"building": b["id"], "garrison": len(gar) - (0 if mid in gar else 1)},
                 after={"building": b["id"], "garrison": len(gar)},
                 detail={"march_id": mid, "ts": int(now)})
        pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        return
    if aid == ea or (aid <= 0 and _int(b.get("control_aid"), 0) == 0):
        win = True
        battle_meta = None
        if aid == ea:
            win = bool(m.get("mass")) or _int(m.get("power"), MARCH_POWER) >= _int(b.get("def_power"), 0)
            if not m.get("mass"):
                # --- original client battle engine vs projected enemy garrison ---
                try:
                    import battle_stats as _bs
                    _team = _bs.strongest_heroes(st.data)
                    _seed = 940000 + (_int(b.get("id")) * 131 + _int(mid) * 7) % 100000
                    _duel = _bs.duel_with_power(st.data, _team, _int(b.get("def_power"), 0),
                                                max(1, _int(m.get("power"), MARCH_POWER)),
                                                seed=_seed, battle_type=2, limit_time=120000,
                                                battle_id=_int(mid), enemy_count=3)
                    if _duel is not None:
                        win = bool(_duel["win"])
                        _er = _duel["result"]
                        battle_meta = {
                            "engine": _duel["engine"], "seed": _seed, "win": bool(win),
                            "time": int(_er.get("battle_time") or 0),
                            "frames": int(_er.get("frames") or 0),
                            "timeout": bool(_er.get("is_timeout")),
                            "end_data": _er.get("end_data") or [],
                            "atk_rating": _duel["atk_rating"],
                            "enemy_rating": _duel["enemy_rating"],
                            "enemy_projected": True,
                        }
                except Exception:  # noqa: BLE001
                    battle_meta = None
        if not win:
            m["state"] = ST_RETURNING
            m["endtime"] = int(now) + max(1, _int(m.get("travel"), 1))
            st.audit("%s_building_battle_lost" % pref, category="activities",
                     before={"building": b["id"], "aid": aid},
                     after={"building": b["id"], "aid": aid, "result": "lose"},
                     detail={"march_id": mid, "def_power": _int(b.get("def_power")),
                             "battle": battle_meta, "ts": int(now)})
            pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
            return
        m["state"] = ST_WORKING
        if mid not in gar:
            gar.append(mid)
        if aid == ea:
            b["aid"] = 0
            b["side"] = 0
            b["def_power"] = 0
            b["scores"] = []
            st.audit("%s_building_battle_won" % pref, category="activities",
                     before={"building": b["id"], "aid": ea},
                     after={"building": b["id"], "aid": 0, "result": "win"},
                     detail={"march_id": mid, "mass": bool(m.get("mass")),
                             "battle": battle_meta, "ts": int(now),
                             "estimated": True})
        ctrl = _control_secs(mod, sw, _int(b.get("type")))
        b["control_aid"] = mod.MOCK_AID
        b["control_end"] = int(now) + ctrl
        b["state"] = 0
        b["time"] = b["control_end"]
        st.audit("%s_building_control_start" % pref, category="activities",
                 before={"building": b["id"], "control_end": 0},
                 after={"building": b["id"], "control_end": b["control_end"],
                        "control_secs": ctrl, "garrison": len(gar)},
                 detail={"march_id": mid, "ts": int(now)})
        pushes.append(mapobj_push(mod, sw, b, now))
        pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        return
    # building already under another control timer
    m["state"] = ST_RETURNING
    m["endtime"] = int(now) + max(1, _int(m.get("travel"), 1))


def accrue(mod, st, sw: dict, now: int, info: dict | None = None, out: list | None = None) -> list:
    """Advance arrivals, control timers, building production, crumbs, clinic
    completion and city-wall burn up to `now`. Appends pushes to `out`."""
    pushes = out if out is not None else []
    now = int(now)
    pref = mod.__name__
    objs = sw.get("objs")
    if not objs:
        return pushes
    changed = False
    last = _int(sw.get("battle_accrue_ts"), now)
    if last <= 0:
        sw["battle_accrue_ts"] = now
        last = now
    # 1) rallies finish preparing -> moving
    marches = sw.get("marches") or {}
    for mid_s, m in list(marches.items()):
        if not isinstance(m, dict):
            continue
        stt = _int(m.get("state"))
        if stt == ST_PREPARING and _int(m.get("prepare_end"), 0) and now >= _int(m.get("prepare_end")):
            m["state"] = ST_MOVING
            m["starttime"] = int(m.get("prepare_end"))
            m["endtime"] = max(_int(m.get("endtime"), now),
                               _int(m.get("prepare_end")) + max(1, _int(m.get("travel"), 1)))
            changed = True
            pushes.append(("notify_world_march_update", {"march": m, "kid": live_state.WORLD_KID}))
        if _int(m.get("state")) == ST_MOVING and now >= _int(m.get("endtime"), 0):
            changed = True
            _arrive_march(mod, st, sw, m, now, pushes)
    if _workshops_advance(mod, st, sw, now, pushes):
        changed = True
    # 2) control completion
    for b in objs.values():
        if not isinstance(b, dict):
            continue
        cend = _int(b.get("control_end"))
        if cend and now >= cend and _int(b.get("control_aid")) == mod.MOCK_AID and b.get("garrison"):
            old_aid = _int(b.get("aid"))
            ov = _int(b.get("overflow"))
            b["aid"] = mod.MOCK_AID
            b["side"] = 1
            b["state"] = 1
            b["uid"] = mod.MOCK_UID
            b["time"] = 0
            b["control_end"] = 0
            b["control_aid"] = 0
            b["hold_start"] = cend
            b["last_accrue"] = cend
            b["paid"] = 0
            b["def_power"] = 0
            if ov > 0:
                b["overflow"] = ov
                _scatter_crumbs(mod, st, sw, b, now, pushes)
            first = not any(_int(f.get("aid")) == mod.MOCK_AID for f in (b.get("first_occupy") or []))
            bonus = [0, 0]
            if first:
                bc = _bconf(mod, _int(b.get("type")))
                fi = bc.get("first_integral") or [0, 0]
                bonus = [_int(fi[0]), _int(fi[1])]
                b.setdefault("first_occupy", []).append({"aid": mod.MOCK_AID, "tag": True})
                sc = sw.setdefault("battle_score", {"1": 0, "2": 0})
                sc["1"] = _int(sc.get("1")) + bonus[0]
                sw["personal_score"] = _int(sw.get("personal_score")) + bonus[1]
                if _int(bonus[1]) > 0:
                    try:
                        import puzzle as _puzzle
                        _puzzle.on_event(st, "arsenal_points", _int(bonus[1]), now)
                    except Exception:  # noqa: BLE001
                        pass
            b["scores"] = [{"aid": mod.MOCK_AID, "score": 0}]
            changed = True
            st.audit("%s_building_captured" % pref, category="activities",
                     before={"building": b["id"], "aid": old_aid, "control_end": cend},
                     after={"building": b["id"], "aid": mod.MOCK_AID, "first": first,
                            "first_bonus": bonus, "battle_score": dict(sw.get("battle_score") or {})},
                     detail={"type": b["type"], "point": {"x": b["x"], "y": b["y"]},
                             "ts": now, "estimated": True})
            pushes.append(mapobj_push(mod, sw, b, now))
        elif cend and now >= cend and not b.get("garrison"):
            b["control_end"] = 0
            b["control_aid"] = 0
            b["state"] = 1 if _int(b.get("aid")) > 0 else 0
            changed = True
    # 3) production
    dt = now - last
    if dt > 0:
        changed = True
        sc = sw.setdefault("battle_score", {"1": 0, "2": 0})
        for b in objs.values():
            if not isinstance(b, dict):
                continue
            side = _int(b.get("side"))
            aid = _int(b.get("aid"))
            if aid <= 0 or side not in (1, 2):
                b["last_accrue"] = now
                continue
            if side == 1 and not b.get("garrison"):
                b["last_accrue"] = now
                continue
            if side == 2 and _int(b.get("def_power")) <= 0:
                b["last_accrue"] = now
                continue
            start = max(_int(b.get("last_accrue"), _int(b.get("hold_start"), last)),
                        _int(b.get("hold_start"), last), last)
            secs = now - start
            if secs <= 0:
                b["last_accrue"] = max(_int(b.get("last_accrue"), 0), now)
                continue
            bc = _bconf(mod, _int(b.get("type")))
            ci = bc.get("continued_integral") or [0, 0]
            ally_rate = _int(ci[0])
            per_rate = _int(ci[1]) if len(ci) > 1 else 0
            cap = _int(bc.get("continued_storage"))
            produced = ally_rate * secs
            paid = _int(b.get("paid"))
            direct_cap = max(0, cap - paid)
            direct = min(produced, direct_cap)
            rest = produced - direct
            b["paid"] = paid + direct
            to_score = direct + rest // 2
            b["overflow"] = _int(b.get("overflow")) + (rest - rest // 2)
            if side == 1:
                sc["1"] = _int(sc.get("1")) + to_score
                psp = bc.get("personal_points_speedup") or [1800, per_rate]
                hold_secs = now - _int(b.get("hold_start"), now)
                if len(psp) > 1 and hold_secs >= _int(psp[0]):
                    p_rate = _int(psp[1])
                else:
                    p_rate = per_rate
                ps_delta = p_rate * secs
                sw["personal_score"] = _int(sw.get("personal_score")) + ps_delta
                if ps_delta > 0:
                    try:
                        import puzzle as _puzzle
                        _puzzle.on_event(st, "arsenal_points", ps_delta, now)
                    except Exception:  # noqa: BLE001
                        pass
                sb = b.setdefault("scores", [])
                row = next((x for x in sb if _int(x.get("aid")) == mod.MOCK_AID), None)
                if row is None:
                    sb.append({"aid": mod.MOCK_AID, "score": to_score})
                else:
                    row["score"] = _int(row.get("score")) + to_score
            else:
                sc["2"] = _int(sc.get("2")) + to_score
                sb = b.setdefault("scores", [])
                row = next((x for x in sb if _int(x.get("aid")) == aid), None)
                if row is None:
                    sb.append({"aid": aid, "score": to_score})
                else:
                    row["score"] = _int(row.get("score")) + to_score
            b["last_accrue"] = now
        sw["battle_accrue_ts"] = now
    elif dt < 0:
        pass  # clock moved backwards (tests / replay): do not accrue negative
    # 4) crumbs expiry
    for cid in list((sw.get("crumbs") or {}).keys()):
        c = sw["crumbs"].get(cid)
        if not isinstance(c, dict):
            sw["crumbs"].pop(cid, None)
            continue
        if now > _int(c.get("expire"), now + 1):
            sw["crumbs"].pop(cid, None)
            changed = True
            pushes.append(("notify_%s_mapobj_del" % pref,
                           {"point": {"x": _int(c.get("x")), "y": _int(c.get("y"))}, "type": 30,
                            "battlefield_id": _battlefield_id(sw)}))
    # 5) clinic heal completion
    heal = sw.get("heal")
    if isinstance(heal, dict) and heal.get("pairs") and now >= _int(heal.get("finish_ts")):
        pairs = [[_int(k), _int(v)] for k, v in heal.get("pairs") or []]
        ht = sw.setdefault("healed_total", {})
        for sid, cnt in pairs:
            ht[str(sid)] = _int(ht.get(str(sid))) + cnt
        sw["heal"] = None
        changed = True
        st.audit("%s_hospital_heal_finish" % pref, category="hospital",
                 before={"finish_ts": _int(heal.get("finish_ts"))},
                 after={"healed": [{"k": k, "v": v} for k, v in pairs]},
                 detail={"ts": now, "free": bool(heal.get("free"))})
        pushes.append(("notify_%s_hospital_heal_finish" % pref,
                       {"soldiers": [{"k": k, "v": v} for k, v in pairs]}))
    # 6) city wall burn
    wall = sw.get("wall")
    if isinstance(wall, dict) and _int(wall.get("burn_end")) > 0:
        bstart = max(_int(wall.get("burn_start"), now), _int(wall.get("last_burn_ts"), _int(wall.get("burn_start"), now)))
        bend = min(now, _int(wall.get("burn_end")))
        if bend > bstart:
            dmg = int(_int(wall.get("burn_speed"), 533) * (bend - bstart) / 60.0)
            if dmg > 0:
                wall["wound"] = max(0, _int(wall.get("wound"), WALL_MAX) - dmg)
                changed = True
                pushes.append(("notify_%s_wall_update" % pref,
                               {"burn_data": _wall_burn_data(wall), "wound": _int(wall.get("wound"))}))
            wall["last_burn_ts"] = bend
        if now >= _int(wall.get("burn_end")):
            wall["burn_start"] = 0
            wall["burn_end"] = 0
            wall["burn_speed"] = _int(_mc(mod).get("burn_speed"), 533)
            changed = True
            pushes.append(("notify_%s_wall_update" % pref,
                           {"burn_data": {}, "wound": _int(wall.get("wound"))}))
    if changed:
        st.save()
    return pushes


def tick(mod, srv, conn, now: int | None = None) -> bool:
    now = mod._now() if now is None else int(now)
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        if not sw.get("in_war") or not sw.get("objs"):
            return False
        before = time.time()
        accrue(mod, st, sw, now, out=pushes)
        st.save()
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass
    return bool(pushes)


def on_exit(mod, st, sw: dict, now: int) -> bool:
    """Leaving the battlefield clears marches, garrisons and control timers."""
    changed = False
    sw["marches"] = {}
    sw["zombie_marches"] = []
    for b in (sw.get("objs") or {}).values():
        if isinstance(b, dict):
            if b.get("garrison") or b.get("control_end"):
                changed = True
            b["garrison"] = []
            b["control_aid"] = 0
            b["control_end"] = 0
            if _int(b.get("aid")) <= 0:
                b["state"] = 0
                b["time"] = 0
    sw["battle_accrue_ts"] = int(now)
    return changed


def enter_pushes(mod, sw: dict, now: int) -> list:
    pref = mod.__name__
    out = []
    bid = _battlefield_id(sw)
    for b in (sw.get("objs") or {}).values():
        out.append(("notify_%s_mapobj_add" % pref,
                    {"obj": mapobj_payload(mod, sw, b, now), "battlefield_id": bid}))
    for c in (sw.get("crumbs") or {}).values():
        out.append(("notify_%s_mapobj_add" % pref, {"obj": _crumb_payload(c), "battlefield_id": bid}))
    for w in (sw.get("workshops") or {}).values():
        out.append(("notify_%s_mapobj_add" % pref, {"obj": _workshop_payload(w), "battlefield_id": bid}))
    for m in list((sw.get("marches") or {}).values()) + list(sw.get("embassies") or []) + _zombie_attacks(sw):
        if isinstance(m, dict):
            out.append(("notify_world_march_add", {"march": m, "kid": live_state.WORLD_KID}))
    wall = sw.get("wall") or {}
    out.append(("notify_%s_wall_init" % pref,
                {"burn_data": _wall_burn_data(wall), "wound": _int(wall.get("wound"), WALL_MAX),
                 "fix_cd": _int(wall.get("fix_cd")), "burn_down_flag": False}))
    out.append(("notify_%s_hospital_init" % pref,
                {"heal_data": _heal_payload(sw.get("heal")),
                 "wound_soldiers": _pairs_positive(sw.get("wounded") or {})}))
    return out


# ---------------------------------------------------------------------------
# handlers (called with `mod` = arsenal_war / arsenal_league module)
# ---------------------------------------------------------------------------

def _make_march(mod, sw: dict, mtype: int, ep: dict, now: int) -> dict:
    mid = _int(sw.get("next_march"), 8200001)
    sw["next_march"] = mid + 1
    city = sw.get("city_point") or {"x": 512, "y": 512}
    dist = abs(_int(ep["x"]) - _int(city["x"])) + abs(_int(ep["y"]) - _int(city["y"]))
    travel = max(1, min(60, dist // 20))
    m = {"id": mid, "owner": mod.MOCK_UID, "type": mtype, "startpoint": dict(city),
         "endpoint": dict(ep), "starttime": int(now), "endtime": int(now) + travel,
         "state": ST_MOVING, "target_type": 0, "aid": mod.MOCK_AID, "battletime": 0,
         "power": MARCH_POWER, "travel": travel, "slaves": [], "kid": live_state.WORLD_KID,
         "world_kid": live_state.WORLD_KID}
    b = _building_at(sw, ep)
    if b is not None:
        tid = _int(b.get("id"))
        taid = _int(b.get("aid"))
        tside = _int(b.get("side"))
        if mtype == T_MASS_BUILDING:
            m["mass_arsenal_building"] = {"slaves": [], "targetid": tid, "invite_list": [],
                                          "target_aid": taid, "target_side": tside}
        elif mtype == T_RECON_BUILDING:
            m["recon_arsenal_building"] = {"targetid": tid}
        elif mtype == T_COLLECT_WORKSHOP:
            m["collect_weapon_workshop"] = {"refresh_id": tid, "target": tid,
                                            "target_aid": taid, "target_side": tside}
        else:
            m["atk_arsenal_building"] = {"targetid": tid}
    if b is None:
        wshop = (sw.get("workshops") or {}).get("%d,%d" % (_int(ep["x"]), _int(ep["y"])))
        if isinstance(wshop, dict):
            m["collect_weapon_workshop"] = {"refresh_id": _int(wshop.get("id")),
                                            "target": _int(wshop.get("id")),
                                            "target_aid": _int(wshop.get("aid")),
                                            "target_side": _int(wshop.get("side"))}
    m[mod.__name__] = True
    return m


def _add_garrison(b: dict, mid: int) -> None:
    gar = b.setdefault("garrison", [])
    if mid not in gar:
        gar.append(mid)


def _remove_from_garrisons(sw: dict, mid: int) -> None:
    for b in (sw.get("objs") or {}).values():
        if isinstance(b, dict) and isinstance(b.get("garrison"), list) and mid in b["garrison"]:
            b["garrison"].remove(mid)


def h_march(mod, srv, conn, req):
    now = mod._now()
    req = req or {}
    ep = req.get("endpoint") or {}
    ep = {"x": _int(ep.get("x")), "y": _int(ep.get("y"))}
    if not (1 <= ep["x"] <= 1023 and 1 <= ep["y"] <= 1023):
        return ok(code=mod.E_COND)
    mtype = _int(req.get("type"), 1)
    if mtype <= 0:
        return ok(code=mod.E_COND)
    extra = req.get("extra") if isinstance(req.get("extra"), dict) else {}
    prep_idx = _int(extra.get("prepare_time_index"))
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        if not sw.get("in_war"):
            return ok(code=mod.E_COND)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now, out=pushes)
        m = _make_march(mod, sw, mtype, ep, now)
        travel = max(1, _int(m.get("endtime"), now) - now)
        m["travel"] = travel
        if prep_idx > 0:
            pt = ((_cfgm(mod).get("mass") or {}).get("prepare_time") or [60, 120, 180, 300])
            idx = max(1, min(len(pt), prep_idx))
            prep_sec = _int(pt[idx - 1], 60)
            m["mass"] = True
            m["prepare_end"] = now + prep_sec
            m["state"] = ST_PREPARING
            m["endtime"] = now + prep_sec + travel
            m["invited"] = []
            m["extra_prepare_index"] = idx
            if "mass_arsenal_building" in m:
                m["mass_arsenal_building"]["invite_list"] = []
        sw.setdefault("marches", {})[str(m["id"])] = m
        st.save()
        st.audit("%s_march" % mod.__name__, category="activities",
                 before={"marches": len(sw["marches"]) - 1},
                 after={"march_id": m["id"], "endpoint": ep, "state": m["state"],
                        "endtime": m["endtime"], "mass": bool(m.get("mass"))},
                 detail={"type": mtype, "prep_idx": prep_idx, "travel": travel,
                         "season": sw.get("season"), "ts": now})
    pushes.append(("notify_world_march_add", {"march": m, "kid": live_state.WORLD_KID}))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, march_info=m)


def h_recall(mod, srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        _remove_from_garrisons(sw, mid)
        m = (sw.get("marches") or {}).pop(str(mid), None)
        if m is not None:
            st.save()
            st.audit("%s_march_recall" % mod.__name__, category="activities",
                     before={"march_id": mid, "state": _int(m.get("state"), ST_MOVING)},
                     after={"marches": len(sw["marches"])}, detail={"ts": now})
    if m is None:
        return ok(code=mod.E_COND)
    pushes.append(_march_del_push(mod, mid))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def _speedup_seconds(mod, itemid: int) -> int:
    meta = (_cfgm(mod).get("speedup_items") or {}).get(str(int(itemid)))
    return _int(meta.get("seconds")) if isinstance(meta, dict) else 0


def h_march_speedup(mod, srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    itemid = _int(req.get("itemid"))
    use_diamond = bool(req.get("use_diamond"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        m = _march(sw, mid)
        if not isinstance(m, dict) or _int(m.get("state"), ST_MOVING) != ST_MOVING:
            return ok(code=mod.E_COND)
        remaining = max(0, _int(m.get("endtime"), now) - now)
        if remaining <= 0:
            return ok(code=0, endtime=_int(m.get("endtime"), now))
        used = None
        secs = _speedup_seconds(mod, itemid) if itemid > 0 else 0
        if itemid > 0 and secs > 0 and st.item_count(itemid) >= 1:
            st.add_item(itemid, -1)
            used = "item"
            m["endtime"] = max(now, _int(m.get("endtime"), now) - secs)
            pushes.append(("notify_backpack_update", {"type": "del", "data": [{"id": itemid, "count": 1}]}))
        elif use_diamond:
            cost = max(1, (remaining + 59) // 60)
            if st.res(101) < cost:
                return ok(code=mod.E_ITEM)
            st.add_res(101, -cost)
            try:
                st.note_resource_reason(101, "%s_march_speedup_march_cost" % mod.__name__)
            except Exception:  # noqa: BLE001
                pass
            used = "diamond"
            m["endtime"] = now
            pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": 101, "count": cost}]}))
        else:
            return ok(code=mod.E_ITEM if itemid > 0 else mod.E_COND)
        st.audit("%s_march_speedup" % mod.__name__, category="activities",
                 before={"march_id": mid, "remaining": remaining},
                 after={"march_id": mid, "endtime": _int(m.get("endtime")), "used": used},
                 detail={"itemid": itemid, "item_seconds": secs, "use_diamond": use_diamond, "ts": now})
        if _int(m.get("endtime")) <= now:
            accrue(mod, st, sw, now, out=pushes)
        st.save()
        endtime = _int(m.get("endtime"), now)
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, endtime=endtime)


def h_march_off_work(mod, srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        m = _march(sw, mid)
        if not isinstance(m, dict) or _int(m.get("state"), ST_MOVING) != ST_WORKING:
            return ok(code=mod.E_COND)
        _remove_from_garrisons(sw, mid)
        sw["marches"].pop(str(mid), None)
        st.save()
        st.audit("%s_march_off_work" % mod.__name__, category="activities",
                 before={"march_id": mid, "state": ST_WORKING},
                 after={"marches": len(sw["marches"])}, detail={"ts": now})
    pushes.append(_march_del_push(mod, mid))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def _mass_march(sw: dict, mid: int):
    m = _march(sw, mid)
    return m if isinstance(m, dict) and m.get("mass") else None


def h_mass_master_detail(mod, srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    owner = _int(req.get("owner"), 0)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and owner != mod.MOCK_UID):
            return ok(code=mod.E_COND)
        details = [march_detail(mod, st, m)]
        for sm in (m.get("slaves") or []):
            if isinstance(sm, dict):
                details.append(march_detail(mod, st, sm))
        mx = _max_persons(mod)
    return ok(code=0, detail_list=details, max=mx)


def h_mass_invite(mod, srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    uids = sorted({_int(u) for u in (req.get("uids") or []) if _int(u) > 0})
    if not uids:
        return ok(code=mod.E_COND)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        m = _mass_march(sw, mid)
        if m is None or _int(m.get("state"), -1) != ST_PREPARING:
            return ok(code=mod.E_COND)
        members = set(mod._members(st))
        if any(u not in members for u in uids):
            return ok(code=mod.E_COND)
        limit = _max_persons(mod)
        before = list(m.get("invited") or [])
        merged = sorted(set(_int(x) for x in before) | set(uids))
        if len(merged) > limit:
            return ok(code=mod.E_COND)
        m["invited"] = merged
        if isinstance(m.get("mass_arsenal_building"), dict):
            m["mass_arsenal_building"]["invite_list"] = merged
        st.save()
        st.audit("%s_mass_invite" % mod.__name__, category="activities",
                 before={"march_id": mid, "invited": before},
                 after={"march_id": mid, "invited": merged},
                 detail={"uids": uids, "persons_max": limit, "ts": now})
    return ok(code=0)


def h_mass_cancel(mod, srv, conn, req):
    mid = _int((req or {}).get("id"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        m = _mass_march(sw, mid)
        if m is None or _int(m.get("state"), -1) != ST_PREPARING:
            return ok(code=mod.E_COND)
        sw["marches"].pop(str(mid), None)
        st.save()
        st.audit("%s_mass_prepare_cancel" % mod.__name__, category="activities",
                 before={"march_id": mid, "state": ST_PREPARING},
                 after={"marches": len(sw["marches"])}, detail={"ts": now})
    pushes.append(_march_del_push(mod, mid))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def h_march_detail(mod, srv, conn, req):
    mid = _int((req or {}).get("id"))
    sw = mod._state(srv.state)
    m = _march(sw, mid)
    return ok(code=0, detail=m if isinstance(m, dict) else {})


def _buff_map(mod, sw: dict, now: int) -> list[dict]:
    out = []
    for b in (sw.get("objs") or {}).values():
        if _int(b.get("aid")) == mod.MOCK_AID and _int(b.get("type")) == WAREHOUSE_TYPE \
                and b.get("garrison"):
            out += [{"k": 2001, "v": 1500}, {"k": 2002, "v": 1500}]
            break
    return out


def h_detail_player(mod, srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"))
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        m = _march(sw, mid)
        if m is None or (owner and _int(m.get("owner")) != owner):
            return ok(code=mod.E_COND)
        d = march_detail(mod, st, m)
        bm = _buff_map(mod, sw, now)
    return ok(code=0, detail=d, buff_map=bm)


def h_mass_detail_player(mod, srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"))
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and _int(m.get("owner")) != owner):
            return ok(code=mod.E_COND)
        details = [march_detail(mod, st, m)]
        for sm in (m.get("slaves") or []):
            if isinstance(sm, dict):
                details.append(march_detail(mod, st, sm))
        bm = _buff_map(mod, sw, now)
    return ok(code=0, detail_list=details, buff_map=bm)


def h_mass_detail_alliance(mod, srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("id"))
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        m = _mass_march(sw, mid)
        if m is None or (owner and _int(m.get("owner")) != owner):
            return ok(code=mod.E_COND)
        details = [march_detail(mod, st, m)]
        for sm in (m.get("slaves") or []):
            if isinstance(sm, dict):
                details.append(march_detail(mod, st, sm))
        cnt = 1000 * max(1, len(details))
        smax = 1000 * _max_persons(mod)
    return ok(code=0, detail_list=details, battle_info={}, soldier_count=cnt, soldier_max=smax)


def h_defense_detail_alliance(mod, srv, conn, req):
    pt = (req or {}).get("point") if isinstance((req or {}).get("point"), dict) else {}
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        b = _building_at(sw, {"x": _int(pt.get("x")), "y": _int(pt.get("y"))})
        if b is None:
            return ok(code=mod.E_COND)
        details = []
        for mid in (b.get("garrison") or []):
            m = _march(sw, mid)
            if m is not None:
                details.append(march_detail(mod, st, m))
        cnt = 1000 * len(details)
        smax = 1000 * _max_persons(mod)
    return ok(code=0, detail_list=details, battle_info={}, soldier_count=cnt, soldier_max=smax)


def h_map_info(mod, srv, conn, req):
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now)
        objs = [mapobj_payload(mod, sw, b, now) for b in (sw.get("objs") or {}).values()]
        objs += [_workshop_payload(w) for w in (sw.get("workshops") or {}).values()]
        objs += [_crumb_payload(c) for c in (sw.get("crumbs") or {}).values()]
        marchs = list((sw.get("marches") or {}).values()) + list(sw.get("embassies") or [])
        zombs = _zombie_attacks(sw)
    return ok(code=0, objs=objs, marchs=marchs, situation_info=[], alliance_situation={},
              zombie_marchs=zombs)


def h_stat_info(mod, srv, conn, req):
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now)
        pref_own = []
        for b in (sw.get("objs") or {}).values():
            if _int(b.get("aid")) == mod.MOCK_AID:
                pref_own.append({"id": _int(b.get("id")),
                                 "list": [{"uid": mod.MOCK_UID, "time": _int(b.get("hold_start"))}]})
        ea = enemy_aid(sw)
        rows = [
            {"side": 1, "aid": mod.MOCK_AID, "count": 1,
             "players": [{"uid": mod.MOCK_UID, "score": _int(sw.get("personal_score")), "time": now}],
             "buildings": pref_own},
            {"side": 2, "aid": ea, "count": 1, "players": [], "buildings": []},
        ]
    return ok(code=0, alliances=rows)


def h_call_zombie(mod, srv, conn, req):
    bid = _int((req or {}).get("id"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now, out=pushes)
        target = _building_by_id(sw, bid)
        camp = next((o for o in (sw.get("objs") or {}).values()
                     if _int(o.get("type")) == CAMP_TYPE), None)
        if target is None or camp is None:
            return ok(code=mod.E_COND)
        ea = enemy_aid(sw)
        if _int(camp.get("aid")) != mod.MOCK_AID or not camp.get("garrison"):
            return ok(code=mod.E_COND)
        if _int(target.get("aid")) != ea or _int(target.get("def_power")) <= 0:
            return ok(code=mod.E_COND)
        mc = _mc(mod)
        cd = mc.get("call_npc_expedition_cdtime") or [480, 480]
        cd_sec = _int(cd[0], 480) if isinstance(cd, (list, tuple)) else _int(cd, 480)
        last = _int(camp.get("call_zombie_time"), 0)
        if last and now < last + cd_sec:
            return ok(code=mod.E_COND)
        count = _int(camp.get("zombie_count"), 0) + 1
        hurts = mc.get("call_npc_hurt_percentage") or [1000, 2000, 3000, 4000, 5000]
        lvl = min(count, len(hurts)) - 1
        hurt_bp = _int(hurts[lvl], 1000)
        defp = _int(target.get("def_power"))
        dmg = defp * hurt_bp // 10000
        target["def_power"] = max(0, defp - dmg)
        bt = mc.get("call_npc_buff_time") or [300]
        dur = _int(bt[0], 300) if isinstance(bt, (list, tuple)) else _int(bt, 300)
        b1 = mc.get("call_npc_buff_1") or [2003]
        b2 = mc.get("call_npc_buff_2") or [2004]
        buffs = target.setdefault("buffs", [])
        for arr in (b1, b2):
            if arr:
                buffs.append({"id": _int(arr[0]), "value": {"value": _int(arr[1 + lvl]) if len(arr) > 1 + lvl else 1,
                                                            "time": now + dur}})
        zid = _int(sw.get("next_zombie"), 1)
        sw["next_zombie"] = zid + 1
        zm = {"id": zid, "owner": 0, "type": T_ZOMBIE_BUILDING, "startpoint": {"x": _int(camp.get("x")), "y": _int(camp.get("y"))},
              "endpoint": {"x": _int(target.get("x")), "y": _int(target.get("y"))},
              "starttime": now, "endtime": now, "state": ST_WORKING,
              "zombie_atk_building": {"wave": lvl + 1, "targetid": bid}, "kid": live_state.WORLD_KID}
        sw.setdefault("zombie_marches", []).append(zm)
        camp["call_zombie_time"] = now
        camp["zombie_count"] = count
        st.save()
        st.audit("%s_call_zombie" % mod.__name__, category="activities",
                 before={"target": bid, "def_power": defp, "zombie_count": count - 1},
                 after={"target": bid, "def_power": target["def_power"], "zombie_count": count},
                 detail={"wave": lvl + 1, "hurt_bp": hurt_bp, "damage": dmg, "cd": cd_sec,
                         "buff_seconds": dur, "ts": now, "estimated": True})
        pushes.append(mapobj_push(mod, sw, target, now))
        pushes.append(("notify_world_march_add", {"march": zm, "kid": live_state.WORLD_KID}))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def h_del_watch(mod, srv, conn, req):
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        before = bool(sw.get("watch"))
        sw["watch"] = False
        sw["watch_ts"] = now
        st.save()
        st.audit("%s_del_watch" % mod.__name__, category="activities",
                 before={"watch": before}, after={"watch": False}, detail={"ts": now})
    return ok(code=0)


def _mass_slave_repatriate(mod, srv, conn, req):
    req = req or {}
    owner = _int(req.get("owner"))
    sid = _int(req.get("id"))
    now = mod._now()
    st = srv.state
    removed = False
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        for m in (sw.get("marches") or {}).values():
            if not isinstance(m, dict) or not m.get("mass"):
                continue
            slaves = m.get("slaves") or []
            keep = []
            for sm in slaves:
                if isinstance(sm, dict) and _int(sm.get("id")) == sid and (not owner or _int(sm.get("owner")) == owner):
                    removed = True
                    if m.get("mass_arsenal_building") and isinstance(m["mass_arsenal_building"], dict):
                        sb = m["mass_arsenal_building"].get("slaves") or []
                        m["mass_arsenal_building"]["slaves"] = [
                            x for x in sb if not (isinstance(x, dict) and _int(x.get("id")) == sid)]
                else:
                    keep.append(sm)
            m["slaves"] = keep
        if not removed:
            # an invited (not yet joined) alliance member canceling during preparation
            for m in (sw.get("marches") or {}).values():
                if isinstance(m, dict) and m.get("mass") and _int(m.get("state"), -1) == ST_PREPARING:
                    inv = list(m.get("invited") or [])
                    if owner and owner in [_int(x) for x in inv]:
                        m["invited"] = [x for x in inv if _int(x) != owner]
                        if isinstance(m.get("mass_arsenal_building"), dict):
                            m["mass_arsenal_building"]["invite_list"] = list(m["invited"])
                        removed = True
                        break
        if not removed:
            return ok(code=mod.E_COND)
        st.save()
        st.audit("%s_mass_slave_repatriate" % mod.__name__, category="activities",
                 before={"owner": owner, "id": sid}, after={"removed": True},
                 detail={"ts": now})
    if removed:
        pushes = [_march_del_push(mod, sid, owner or None)]
        for name, payload in pushes:
            push(srv, conn, name, payload)
    return ok(code=0)


def h_occupy_repatriate(mod, srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    owner = _int(req.get("owner"), 0)
    now = mod._now()
    st = srv.state
    pushes = []
    removed = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        b = _building_at(sw, {"x": _int(pt.get("x")), "y": _int(pt.get("y"))})
        if b is None or _int(b.get("aid")) != mod.MOCK_AID:
            return ok(code=mod.E_COND)
        gar = list(b.get("garrison") or [])
        for mid in gar:
            m = _march(sw, mid)
            if m is None:
                b["garrison"].remove(mid)
                continue
            if owner and _int(m.get("owner")) != owner:
                continue
            b["garrison"].remove(mid)
            sw["marches"].pop(str(mid), None)
            removed.append((mid, _int(m.get("owner"))))
        if not removed:
            return ok(code=mod.E_COND)
        st.save()
        st.audit("%s_occupy_obj_repatriate" % mod.__name__, category="activities",
                 before={"building": b["id"], "garrison": len(gar)},
                 after={"building": b["id"], "garrison": len(b["garrison"]),
                        "removed": [x[0] for x in removed]},
                 detail={"owner": owner, "ts": now})
    for mid, own in removed:
        pushes.append(_march_del_push(mod, mid, own))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def h_occupy_change_captain(mod, srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    owner = _int(req.get("owner"), 0)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        b = _building_at(sw, {"x": _int(pt.get("x")), "y": _int(pt.get("y"))})
        if b is None or _int(b.get("aid")) != mod.MOCK_AID:
            return ok(code=mod.E_COND)
        if owner <= 0 or owner not in set(mod._members(st)):
            return ok(code=mod.E_COND)
        old = _int(b.get("uid"))
        if old == owner:
            return ok(code=mod.E_COND)
        b["uid"] = owner
        st.save()
        st.audit("%s_occupy_obj_change_captain" % mod.__name__, category="activities",
                 before={"building": b["id"], "captain": old},
                 after={"building": b["id"], "captain": owner},
                 detail={"ts": now})
    return ok(code=0)


def h_occupy_repatriate_all(mod, srv, conn, req):
    pt = (req or {}).get("point") if isinstance((req or {}).get("point"), dict) else {}
    now = mod._now()
    st = srv.state
    pushes = []
    removed = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        b = _building_at(sw, {"x": _int(pt.get("x")), "y": _int(pt.get("y"))})
        if b is None or _int(b.get("aid")) != mod.MOCK_AID:
            return ok(code=mod.E_COND)
        for mid in list(b.get("garrison") or []):
            m = _march(sw, mid)
            if m is None:
                continue
            sw["marches"].pop(str(mid), None)
            removed.append((mid, _int(m.get("owner"))))
        if not removed:
            return ok(code=mod.E_COND)
        before_n = len(b.get("garrison") or [])
        b["garrison"] = []
        st.save()
        st.audit("%s_occupy_obj_repatriate_all" % mod.__name__, category="activities",
                 before={"building": b["id"], "garrison": before_n},
                 after={"building": b["id"], "garrison": 0, "removed": [x[0] for x in removed]},
                 detail={"ts": now})
    for mid, own in removed:
        pushes.append(_march_del_push(mod, mid, own))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def h_occupy_repatriate_recall(mod, srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    owner = _int(req.get("owner"), 0)
    mid = _int(req.get("march_id"))
    now = mod._now()
    st = srv.state
    pushes = []
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now, out=pushes)
        m = _march(sw, mid)
        if m is None or _int(m.get("state")) != ST_MOVING:
            return ok(code=mod.E_COND)
        ep = m.get("endpoint") or {}
        if _int(ep.get("x")) != _int(pt.get("x")) or _int(ep.get("y")) != _int(pt.get("y")):
            return ok(code=mod.E_COND)
        if owner and _int(m.get("owner")) != owner:
            return ok(code=mod.E_COND)
        sw["marches"].pop(str(mid), None)
        st.save()
        st.audit("%s_occupy_obj_repatriate_recall" % mod.__name__, category="activities",
                 before={"march_id": mid, "state": ST_MOVING, "endpoint": ep},
                 after={"march_id": mid, "removed": True}, detail={"ts": now})
    pushes.append(_march_del_push(mod, mid, owner or None))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def _embassy_marches(sw: dict, uid: int) -> list[dict]:
    return [e for e in (sw.get("embassies") or [])
            if isinstance(e, dict) and (not uid or _int(e.get("owner")) == uid)]


def h_embassy_repatriation(mod, srv, conn, req):
    target = _int((req or {}).get("target_uid"), 0)
    now = mod._now()
    st = srv.state
    pushes = []
    removed = []
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        keep = []
        for e in (sw.get("embassies") or []):
            if isinstance(e, dict) and (not target or _int(e.get("owner")) == target):
                removed.append((_int(e.get("id")), _int(e.get("owner"))))
            else:
                keep.append(e)
        if not removed:
            return ok(code=mod.E_COND)
        sw["embassies"] = keep
        st.save()
        st.audit("%s_embassy_repatriation" % mod.__name__, category="activities",
                 before={"embassies": len(keep) + len(removed)},
                 after={"embassies": len(keep), "removed": [x[0] for x in removed]},
                 detail={"target_uid": target, "ts": now})
    for mid, own in removed:
        pushes.append(_march_del_push(mod, mid, own))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0)


def h_embassy_simple_info(mod, srv, conn, req):
    uid = _int((req or {}).get("uid"), 0)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        if uid in (0, mod.MOCK_UID):
            exist = len(_embassy_marches(sw, 0))
        else:
            exist = len(_embassy_marches(sw, uid))
        helped = False
    return ok(code=0, cap=EMBASSY_CAP, exist=exist, helped=helped)


def h_embassy_detail_list(mod, srv, conn, req):
    uid = _int((req or {}).get("uid"), 0)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        rows = _embassy_marches(sw, 0 if uid in (0, mod.MOCK_UID) else uid)
        details = [march_detail(mod, st, e) for e in rows]
    return ok(code=0, march_detail_list=details, cap=EMBASSY_CAP)


def h_building_defense_detail(mod, srv, conn, req):
    bid = _int((req or {}).get("id"))
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        accrue(mod, st, sw, now)
        b = _building_by_id(sw, bid)
        if b is None:
            return ok(code=mod.E_COND)
        details = []
        for mid in (b.get("garrison") or []):
            m = _march(sw, mid)
            if m is not None:
                details.append(march_detail(mod, st, m))
    return ok(code=0, marches=details)


def h_building_expression(mod, srv, conn, req):
    req = req or {}
    pt = req.get("point") if isinstance(req.get("point"), dict) else {}
    eid = _int(req.get("expression_id"), 0)
    if eid <= 0:
        return ok(code=mod.E_COND)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        b = _building_at(sw, {"x": _int(pt.get("x")), "y": _int(pt.get("y"))})
        if b is None:
            return ok(code=mod.E_COND)
        sw.setdefault("expressions", {})["b%d" % _int(b.get("id"))] = {"expression_id": eid, "ts": now}
        st.save()
        st.audit("%s_building_send_map_expression" % mod.__name__, category="activities",
                 before={"building": b["id"]}, after={"building": b["id"], "expression_id": eid},
                 detail={"ts": now})
    return ok(code=0, send_time=now)


def h_march_expression(mod, srv, conn, req):
    req = req or {}
    mid = _int(req.get("id"))
    eid = _int(req.get("expression_id"), 0)
    if eid <= 0:
        return ok(code=mod.E_COND)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        m = _march(sw, mid)
        if m is None:
            return ok(code=mod.E_COND)
        sw.setdefault("expressions", {})["m%d" % mid] = {"expression_id": eid, "ts": now}
        st.save()
        st.audit("%s_march_send_map_expression" % mod.__name__, category="activities",
                 before={"march_id": mid}, after={"march_id": mid, "expression_id": eid},
                 detail={"ts": now})
    return ok(code=0, send_time=now)


def h_like_mvp_watch(mod, srv, conn, req):
    req = req or {}
    watch = bool(req.get("watch"))
    lid = _int(req.get("lid", req.get("legion_id", 0)), 0)
    now = mod._now()
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        mw = sw.setdefault("mvp_watch", {})
        prev = bool(mw.get(str(lid)))
        mw[str(lid)] = watch
        st.save()
        st.audit("%s_like_mvp_watch" % mod.__name__, category="activities",
                 before={"lid": lid, "watch": prev}, after={"lid": lid, "watch": watch},
                 detail={"ts": now})
    return ok(code=0)


# --- battlefield clinic (hospital) ------------------------------------------

def _heal_soldier_cfg(sid: int):
    return (hospital_mod.config().get("soldiers") or {}).get(str(int(sid)))


def _wounded_changed(sw: dict, sids) -> list[dict]:
    w = sw.get("wounded") or {}
    return _pairs_changed({str(sid): _int(w.get(str(sid)), 0) for sid in sids})


def _complete_heal(mod, st, sw: dict, now: int) -> list[list[int]]:
    heal = sw.get("heal")
    if not isinstance(heal, dict) or not heal.get("pairs"):
        sw["heal"] = None
        return []
    pairs = [[_int(k), _int(v)] for k, v in heal["pairs"]]
    ht = sw.setdefault("healed_total", {})
    for sid, cnt in pairs:
        ht[str(sid)] = _int(ht.get(str(sid))) + cnt
    sw["heal"] = None
    return pairs


def h_hospital_heal(mod, srv, conn, req):
    req = req or {}
    sel = hospital_mod._req_pairs(req.get("soldiers"))
    immediate = bool(req.get("immediate"))
    is_free = bool(req.get("is_free"))
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    mc = _mc(mod)
    pushes = []
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now, out=pushes)
        if isinstance(sw.get("heal"), dict) and sw["heal"].get("pairs"):
            return ok(code=mod.E_COND)
        if not sel:
            return ok(code=mod.E_COND)
        wounded = sw.setdefault("wounded", {})
        for sid, cnt in sel:
            if not _heal_soldier_cfg(sid):
                return ok(code=mod.E_COND)
            if _int(wounded.get(str(sid)), 0) < cnt:
                return ok(code=mod.E_COND)
        total_cnt = sum(c for _, c in sel)
        base_time = sum(float(_heal_soldier_cfg(sid).get("treatment_time") or 0) * cnt for sid, cnt in sel)
        hspeed = _int(mc.get("hospital_speed"), 10000)
        total_time = max(1, int(math.floor(base_time * 10000.0 / (10000.0 + max(0, hspeed)))))
        costs: dict[int, int] = {}
        for sid, cnt in sel:
            for rid, per in (_heal_soldier_cfg(sid).get("cost_mh") or []):
                costs[_int(rid)] = costs.get(_int(rid), 0) + _int(per) * cnt
        hfree = _int(mc.get("hospital_free"), 1)
        free_used = _int(sw.get("free_heal_cnt"), 0)
        free_batch = bool(is_free and hfree > free_used and free_used == 0)
        if is_free and not free_batch:
            return ok(code=mod.E_COND)
        changed = _wounded_changed(sw, [sid for sid, _ in sel])
        spent = []
        before = {"wounded": {str(k): _int(v) for k, v in wounded.items()},
                  "free_heal_cnt": free_used}
        if immediate and not free_batch:
            tprice = float((hospital_mod.config().get("system") or {}).get("time_convert_price") or 0.2222222222222222)
            rfactor = float((hospital_mod.config().get("system") or {}).get("resource_convert_factor") or 0.0005)
            conv = (hospital_mod.config().get("system") or {}).get("resource_convert_price") or {}
            time_gems = int(math.ceil(total_time * tprice))
            missing_val = 0.0
            own_use = {}
            for rid, need in costs.items():
                have = st.res(rid)
                use = min(have, need)
                own_use[rid] = use
                miss = need - use
                if miss > 0:
                    missing_val += miss * float(conv.get(str(rid), 0) or 0)
            miss_gems = int(math.ceil(missing_val * rfactor)) if missing_val > 0 else 0
            total_gems = time_gems + miss_gems
            if st.res(101) < total_gems:
                return ok(code=mod.E_ITEM)
            for rid, use in own_use.items():
                if use > 0:
                    st.spend(rid, use)
                    try:
                        st.note_resource_reason(rid, "%s_hospital_heal_immediate" % pref)
                    except Exception:  # noqa: BLE001
                        pass
                    spent.append({"id": rid, "count": use})
            if total_gems > 0:
                st.spend(101, total_gems)
                try:
                    st.note_resource_reason(101, "%s_hospital_heal_immediate" % pref)
                except Exception:  # noqa: BLE001
                    pass
                spent.append({"id": 101, "count": total_gems})
            for sid, cnt in sel:
                left = _int(wounded.get(str(sid)), 0) - cnt
                if left > 0:
                    wounded[str(sid)] = left
                else:
                    wounded.pop(str(sid), None)
                ht = sw.setdefault("healed_total", {})
                ht[str(sid)] = _int(ht.get(str(sid))) + cnt
            changed = _wounded_changed(sw, [sid for sid, _ in sel])
            st.save()
            st.audit("%s_hospital_heal_immediate" % pref, category="hospital",
                     before=before,
                     after={"healed": [{"k": sid, "v": cnt} for sid, cnt in sel],
                            "wounded": {str(k): _int(v) for k, v in wounded.items()},
                            "free_heal_cnt": free_used},
                     detail={"total_time": total_time, "total_gems": total_gems,
                             "spent_res": spent, "free": False, "ts": now})
            for name, payload in pushes:
                push(srv, conn, name, payload)
            if spent:
                push(srv, conn, "notify_resource_update", {"type": "del", "data": spent})
            return ok(code=0, heal_data={}, wound_soldiers=changed, free_heal_cnt=free_used)
        if not free_batch:
            for rid, need in costs.items():
                if st.res(rid) < need:
                    return ok(code=mod.E_ITEM)
            for rid, need in costs.items():
                st.spend(rid, need)
                try:
                    st.note_resource_reason(rid, "%s_hospital_heal" % pref)
                except Exception:  # noqa: BLE001
                    pass
                spent.append({"id": rid, "count": need})
        else:
            costs = {}
            sw["free_heal_cnt"] = free_used + total_cnt
        for sid, cnt in sel:
            left = _int(wounded.get(str(sid)), 0) - cnt
            if left > 0:
                wounded[str(sid)] = left
            else:
                wounded.pop(str(sid), None)
        changed = _wounded_changed(sw, [sid for sid, _ in sel])
        heal = {"pairs": [[sid, cnt] for sid, cnt in sel], "finish_ts": now + total_time,
                "total_time": total_time, "cost": [[rid, need] for rid, need in costs.items()],
                "free": free_batch, "start_ts": now}
        sw["heal"] = heal
        st.save()
        st.audit("%s_hospital_heal_start" % pref, category="hospital", before=before,
                 after={"heal": _heal_payload(heal), "free_heal_cnt": _int(sw.get("free_heal_cnt"))},
                 detail={"resource_costs": [{"id": k, "count": v} for k, v in costs.items()],
                         "spent_res": spent, "free": free_batch, "ts": now})
        fhc = _int(sw.get("free_heal_cnt"))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    if spent:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": spent})
    return ok(code=0, heal_data=_heal_payload(heal), wound_soldiers=changed, free_heal_cnt=fhc)


def h_hospital_speed_up(mod, srv, conn, req):
    req = req or {}
    use_diamond = bool(req.get("use_diamond"))
    items = req.get("items") or []
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    pushes = []
    give_change = []
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now, out=pushes)
        heal = sw.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return ok(code=mod.E_COND)
        remaining = max(0, _int(heal.get("finish_ts")) - now)
        if remaining <= 0:
            pairs = _complete_heal(mod, st, sw, now)
            st.save()
            return ok(code=0, give_change=[])
        if use_diamond:
            tprice = float((hospital_mod.config().get("system") or {}).get("time_convert_price") or 0.2222222222222222)
            cost = int(math.ceil(remaining * tprice))
            if st.res(101) < cost:
                return ok(code=mod.E_ITEM, give_change=[])
            st.spend(101, cost)
            try:
                st.note_resource_reason(101, "%s_hospital_speed_up" % pref)
            except Exception:  # noqa: BLE001
                pass
            pairs = _complete_heal(mod, st, sw, now)
            st.save()
            st.audit("%s_hospital_speed_up" % pref, category="hospital",
                     before={"remaining": remaining, "finish_ts": _int(heal.get("finish_ts"))},
                     after={"healed": [{"k": k, "v": v} for k, v in pairs]},
                     detail={"cost_diamonds": cost, "used": "diamond", "ts": now})
            pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": 101, "count": cost}]}))
            pushes.append(("notify_%s_hospital_heal_finish" % pref,
                           {"soldiers": [{"k": k, "v": v} for k, v in pairs]}))
        else:
            wanted = hospital_mod._req_pairs(items)
            if not wanted:
                return ok(code=mod.E_COND)
            secs_total = 0
            for iid, cnt in wanted:
                s = _speedup_seconds(mod, iid)
                if s <= 0:
                    return ok(code=mod.E_COND)
                have = st.item_count(iid)
                if have < cnt:
                    return ok(code=mod.E_ITEM)
            need_secs = remaining
            used = []
            left_secs = need_secs
            for iid, cnt in wanted:
                s = _speedup_seconds(mod, iid)
                if left_secs <= 0:
                    give_change.append({"k": iid, "v": cnt})
                    continue
                need_cnt = min(cnt, int(math.ceil(left_secs / float(s))))
                if need_cnt > 0:
                    st.add_item(iid, -need_cnt)
                    used.append({"id": iid, "count": need_cnt})
                    left_secs = max(0, left_secs - need_cnt * s)
                    pushes.append(("notify_backpack_update",
                                   {"type": "del", "data": [{"id": iid, "count": need_cnt}]}))
                if need_cnt < cnt:
                    give_change.append({"k": iid, "v": cnt - need_cnt})
            applied = need_secs - left_secs
            new_finish = max(now, _int(heal.get("finish_ts")) - applied)
            heal["finish_ts"] = new_finish
            done = False
            pairs = []
            if new_finish <= now:
                pairs = _complete_heal(mod, st, sw, now)
                done = True
            st.save()
            st.audit("%s_hospital_speed_up" % pref, category="hospital",
                     before={"remaining": remaining, "finish_ts": _int(heal.get("finish_ts")) + applied},
                     after={"remaining": max(0, new_finish - now), "healed": [{"k": k, "v": v} for k, v in pairs]},
                     detail={"used_items": used, "applied_seconds": applied, "give_change": give_change,
                             "ts": now})
            if done:
                pushes.append(("notify_%s_hospital_heal_finish" % pref,
                               {"soldiers": [{"k": k, "v": v} for k, v in pairs]}))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, give_change=give_change)


def h_hospital_cancel(mod, srv, conn, req):
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now)
        heal = sw.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return ok(code=mod.E_COND, items=[], wound_soldiers=[])
        refund = []
        for rid, cnt in (heal.get("cost") or []):
            rid, cnt = _int(rid), _int(cnt)
            if cnt > 0:
                st.add_res(rid, cnt)
                try:
                    st.note_resource_reason(rid, "%s_hospital_cancel_refund" % pref)
                except Exception:  # noqa: BLE001
                    pass
                refund.append({"id": rid, "count": cnt})
        wounded = sw.setdefault("wounded", {})
        for sid, cnt in heal.get("pairs") or []:
            sid, cnt = _int(sid), _int(cnt)
            wounded[str(sid)] = _int(wounded.get(str(sid)), 0) + cnt
        sw["heal"] = None
        changed = _wounded_changed(sw, [int(k) for k in wounded.keys()])
        st.save()
        st.audit("%s_hospital_heal_cancel" % pref, category="hospital",
                 before={"heal": _heal_payload(heal)},
                 after={"refund": refund, "wounded": {str(k): _int(v) for k, v in wounded.items()}},
                 detail={"ts": now})
    if refund:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": refund})
    push(srv, conn, "notify_%s_hospital_wound_soldiers" % pref, {"wound_soldiers": changed})
    return ok(code=0, items=refund, wound_soldiers=changed)


def h_hospital_dismiss(mod, srv, conn, req):
    req = req or {}
    sid = _int(req.get("id"))
    cnt = _int(req.get("count"))
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        wounded = sw.setdefault("wounded", {})
        have = _int(wounded.get(str(sid)), 0)
        if sid <= 0 or cnt <= 0 or have < cnt or not _heal_soldier_cfg(sid):
            return ok(code=mod.E_COND, wound_soldiers=[])
        left = have - cnt
        if left > 0:
            wounded[str(sid)] = left
        else:
            wounded.pop(str(sid), None)
        changed = _wounded_changed(sw, [sid])
        st.save()
        st.audit("%s_hospital_wound_dismiss" % pref, category="hospital",
                 before={"sid": sid, "count": have}, after={"sid": sid, "count": left},
                 detail={"dismissed": cnt, "ts": now})
    push(srv, conn, "notify_%s_hospital_wound_soldiers" % pref, {"wound_soldiers": changed})
    return ok(code=0, wound_soldiers=changed)


# --- city wall --------------------------------------------------------------

def h_wall_outfire(mod, srv, conn, req):
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        wall = sw["wall"]
        if _int(wall.get("burn_end")) <= now:
            return ok(code=mod.E_COND)
        cost = _int(_mc(mod).get("outfire_cost"), 100)
        if st.res(101) < cost:
            return ok(code=mod.E_ITEM)
        if cost > 0:
            st.spend(101, cost)
            try:
                st.note_resource_reason(101, "%s_wall_outfire" % pref)
            except Exception:  # noqa: BLE001
                pass
        before = {"burn_start": _int(wall.get("burn_start")), "burn_end": _int(wall.get("burn_end"))}
        wall["burn_start"] = 0
        wall["burn_end"] = 0
        wall["last_burn_ts"] = now
        st.save()
        st.audit("%s_wall_outfire" % pref, category="activities", before=before,
                 after={"burn_end": 0, "wound": _int(wall.get("wound"))},
                 detail={"cost_diamonds": cost, "ts": now})
        wound = _int(wall.get("wound"))
    if cost > 0:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": [{"id": 101, "count": cost}]})
    push(srv, conn, "notify_%s_wall_update" % pref, {"burn_data": {}, "wound": wound})
    return ok(code=0, wound=wound)


def h_wall_fix(mod, srv, conn, req):
    now = mod._now()
    pref = mod.__name__
    st = srv.state
    with st.lock:
        sw = mod._state(st)
        ensure(mod, st, sw, now)
        accrue(mod, st, sw, now)
        wall = sw["wall"]
        if now < _int(wall.get("fix_cd"), 0):
            return ok(code=mod.E_COND)
        burning = _int(wall.get("burn_end")) > now
        if _int(wall.get("wound"), WALL_MAX) >= _int(wall.get("max_wound"), WALL_MAX) and not burning:
            return ok(code=mod.E_COND)
        mc = _mc(mod)
        fix_sec = _int(mc.get("fix_time"), 1800) or 1800
        before = {"wound": _int(wall.get("wound")), "burn_end": _int(wall.get("burn_end")),
                  "fix_cd": _int(wall.get("fix_cd"))}
        wall["wound"] = _int(wall.get("max_wound"), WALL_MAX)
        wall["burn_start"] = 0
        wall["burn_end"] = 0
        wall["last_burn_ts"] = now
        wall["fix_cd"] = now + fix_sec
        st.save()
        st.audit("%s_wall_fix_defense" % pref, category="activities", before=before,
                 after={"wound": wall["wound"], "fix_cd": wall["fix_cd"]},
                 detail={"fix_time": fix_sec, "ts": now})
        wound, fcd = wall["wound"], wall["fix_cd"]
    push(srv, conn, "notify_%s_wall_update" % pref,
         {"burn_data": {}, "wound": wound})
    return ok(code=0, wound=wound, fix_cd=fcd, burn_data={})


# ---------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------

_HANDLERS = (
    ("march", h_march),
    ("march_recall", h_recall),
    ("march_speedup", h_march_speedup),
    ("march_off_work", h_march_off_work),
    ("mass_master_detail", h_mass_master_detail),
    ("mass_invite", h_mass_invite),
    ("mass_prepare_cancel", h_mass_cancel),
    ("alliance_mass_prepare_cancel", h_mass_cancel),
    ("march_detail", h_march_detail),
    ("detail_4_player_situation", h_detail_player),
    ("mass_march_detail_4_player_situation", h_mass_detail_player),
    ("mass_march_detail_4_alliance_situation", h_mass_detail_alliance),
    ("defense_march_detail_4_alliance_situation", h_defense_detail_alliance),
    ("battlefield_map_info", h_map_info),
    ("battlefield_stat_info", h_stat_info),
    ("call_zombie", h_call_zombie),
    ("del_watch", h_del_watch),
    ("mass_slave_repatriate", _mass_slave_repatriate),
    ("mass_slave_alliance_repatriate", _mass_slave_repatriate),
    ("occupy_obj_repatriate", h_occupy_repatriate),
    ("occupy_obj_change_captain", h_occupy_change_captain),
    ("occupy_obj_repatriate_all", h_occupy_repatriate_all),
    ("occupy_obj_repatriate_recall", h_occupy_repatriate_recall),
    ("embassy_repatriation", h_embassy_repatriation),
    ("embassy_help_simple_info", h_embassy_simple_info),
    ("embassy_help_march_detail_list", h_embassy_detail_list),
    ("buidling_defense_detail", h_building_defense_detail),
    ("building_send_map_expression", h_building_expression),
    ("march_send_map_expression", h_march_expression),
    ("like_mvp_watch", h_like_mvp_watch),
    ("hospital_heal_soldier", h_hospital_heal),
    ("hospital_speed_up", h_hospital_speed_up),
    ("hospital_cancel_heal", h_hospital_cancel),
    ("hospital_wound_dismiss", h_hospital_dismiss),
    ("wall_outfire", h_wall_outfire),
    ("wall_fix_defense", h_wall_fix),
)


def register(mod) -> int:
    """Register all shared battlefield handlers on `mod` (module object)."""
    prefix = mod.__name__
    n = 0
    for suffix, fn in _HANDLERS:
        name = "req_%s_%s" % (prefix, suffix)

        def _make(f=fn, m=mod, nm=suffix):
            def _h(srv, conn, req):
                return f(m, srv, conn, req)
            _h.__name__ = "h_%s" % nm
            _h.__module__ = m.__name__
            return _h

        features.HANDLERS[name] = _make()
        n += 1
    return n
