"""Real-profile world bot cities + player profile lookup endpoints.

56 Crystal-Age bot villages (8 bot alliances x 7 cities) are generated from real
client configs and persisted in ``state.world.bot_cities``.  Each entry is a
full profile (heroes + skills + gear, lords gear/charms, T12 troops, VIP,
alliance identity, avatar, furnace level and config-derived power), not a
label-only placeholder.  The same profile drives:

  * world map ``map_city`` objects (uid/lv/nickName/aid/abbr/kid/office)
  * ``req_players_base_info`` / ``req_player_detail_info`` /
    ``req_player_info_by_name`` / ``req_players_info_by_key`` lookups
  * scouting reports (real target details stored in ``world.scouted``)
  * city attack battles (defender side + recon meta built from the profile)
  * Sunfire Castle enemy occupant profile (uid 200217708 "Ragnar")
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import features_live
import live_state
from features import MOCK_UID, ok, push

VERSION = 2
DEFAULT_COUNT = 56
BOT_UID_BASE = 200300101
RAGNAR_UID = 200217708

TOOLS = Path(__file__).resolve().parent
_CFG: dict = {}


def _load(name: str):
    if name not in _CFG:
        _CFG[name] = json.loads((TOOLS / name).read_text("utf-8"))
    return _CFG[name]


ALLIANCES = [
    {"aid": 10002, "abbr": "RGN", "name": "RagnarLegion", "flag": 3, "flag_bg": 4},
    {"aid": 10003, "abbr": "FRW", "name": "FrostWolves", "flag": 1, "flag_bg": 2},
    {"aid": 10004, "abbr": "SNG", "name": "SnowGuard", "flag": 2, "flag_bg": 1},
    {"aid": 10005, "abbr": "IRB", "name": "IronBears", "flag": 5, "flag_bg": 6},
    {"aid": 10006, "abbr": "AUR", "name": "AuroraLegion", "flag": 4, "flag_bg": 7},
    {"aid": 10007, "abbr": "TDK", "name": "TundraKings", "flag": 7, "flag_bg": 3},
    {"aid": 10008, "abbr": "GLE", "name": "GlacierElite", "flag": 8, "flag_bg": 5},
    {"aid": 10009, "abbr": "CRY", "name": "CrystalOrder", "flag": 6, "flag_bg": 8},
]

NAMES = [
    "Ragnar", "Kuzey", "FrostBane", "Ayaz", "Bora", "Zeynep", "Mert", "Deniz",
    "Kaan", "Elif", "Selin", "Emre", "Aslan", "Yildiz", "Burak", "Cem",
    "Derya", "Efe", "Gokhan", "Hakan", "Irem", "Kerem", "Leyla", "Murat",
    "Nazli", "Onur", "Pelin", "Serkan", "Tugce", "Umit", "Volkan", "Yaren",
    "Ziya", "Arda", "Beren", "Cinar", "Duru", "Ege", "Fidan", "Gizem",
    "Hazal", "Ilker", "Jale", "Kaya", "Lale", "Metin", "Nisan", "Ozan",
    "Pinar", "Ruzgar", "Sena", "Tarik", "Umut", "Vildan", "Yasin", "Zeren",
]


def _int(v, d=0):
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return d


def _build_cfg() -> dict:
    return _load("build_levels.json").get("buildings") or {}


def _battle_heroes() -> dict:
    return _load("battle_config.json").get("heroes") or {}


def _hero_skill_ids(hid: int) -> list[int]:
    hs = _load("hero_skills.json").get(str(int(hid)))
    if isinstance(hs, list):
        return [int(x) for x in hs if _int(x) > 0]
    hc = (_load("hero_skill_config.json").get("heroes") or {}).get(str(int(hid))) or {}
    out = []
    if hc.get("normal"):
        out.append(int(hc["normal"]))
    for s in hc.get("skills") or []:
        if isinstance(s, dict) and _int(s.get("id")) > 0:
            out.append(int(s["id"]))
    return out


def _gear_choice() -> dict:
    """(arm_type, part, quality) -> (eid, strength_limit)."""
    adv = _load("hero_gear_advanced_config.json").get("equipment") or {}
    gcfg = _load("hero_gear_config.json").get("equipment") or {}
    out = {}
    for eid_s, row in adv.items():
        key = (int(row.get("arm_type") or 0), int(row.get("part") or 0), int(row.get("quality") or 0))
        out[key] = (int(eid_s), int((gcfg.get(eid_s) or {}).get("limit") or row.get("limit") or 60))
    return out


def _lords_tables() -> dict:
    cfg = _load("lords_equipment_config.json")
    by_part: dict[int, list] = {p: [] for p in range(1, 7)}
    for eid_s, row in (cfg.get("equip") or {}).items():
        if isinstance(row, dict):
            by_part.setdefault(int(row.get("part") or 0), []).append((
                int(row.get("strength_level") or 0),
                int(row.get("level_stage") or 0),
                int(eid_s)))
    for p in by_part:
        by_part[p].sort()
    gem_by_type: dict[int, list] = {}
    for gid_s, row in (cfg.get("gem") or {}).items():
        if isinstance(row, dict):
            gem_by_type.setdefault(int(row.get("gem_type") or 0), []).append((
                int(row.get("strength_level") or 0),
                int(row.get("level_stage") or 0),
                int(gid_s)))
    for t in gem_by_type:
        gem_by_type[t].sort()
    parts = {int(k): v for k, v in (cfg.get("parts") or {}).items() if isinstance(v, dict)}
    return {"equip": by_part, "gem": gem_by_type, "parts": parts}


def _pick_lords(level: int, lords_strength: int, gem_strength: int) -> tuple[dict, dict]:
    tbl = _lords_tables()
    lords = {}
    for pid in range(1, 7):
        rows = [r for r in tbl["equip"].get(pid, []) if r[0] <= lords_strength]
        if not rows:
            rows = tbl["equip"].get(pid, [])[:1]
        eid = rows[-1][2] if rows else 0
        if eid:
            lords[str(pid)] = {"e_pid": pid, "equip_id": eid}
    gems = {}
    for pid in range(1, 7):
        gtype = int((tbl["parts"].get(pid) or {}).get("gem_type") or 1)
        rows = [r for r in tbl["gem"].get(gtype, []) if r[0] <= gem_strength]
        if not rows:
            rows = tbl["gem"].get(gtype, [])[:1]
        gid = rows[-1][2] if rows else 0
        if gid:
            for gpid in (1, 2, 3):
                gems["%d:%d" % (pid, gpid)] = {"e_pid": pid, "g_pid": gpid, "gem_id": gid}
    return lords, gems


def _avoid_cells() -> set[tuple[int, int]]:
    avoid = {(512, 512), (597, 597)}
    try:
        import mock_server as ms
        avoid.update((int(x), int(y)) for _rid, x, y in ms.WORLD_RESOURCES)
        avoid.update((int(x), int(y)) for _mid, x, y in ms.WORLD_MONSTERS)
        for _oid, ent in ms.WORLD_FIXED_OBJS.items():
            avoid.add((int(ent[1]), int(ent[2])))
    except Exception:
        pass
    return avoid


def _positions(count: int) -> list[tuple[int, int]]:
    """Alliance-column layout near the kingdom center, no occupied cells."""
    avoid = _avoid_cells()
    per = [count // len(ALLIANCES) + (1 if i < count % len(ALLIANCES) else 0)
           for i in range(len(ALLIANCES))]
    rng = random.Random(20270102)
    out: list[tuple[int, int]] = []
    used: set[tuple[int, int]] = set()
    for aidx, n in enumerate(per):
        bx = 350 + aidx * 28
        for row in range(n):
            by = 364 + row * 24 + (6 if aidx % 2 else 0)
            spot = None
            for attempt in range(80):
                dx = rng.randint(-4, 4)
                dy = rng.randint(-4, 4)
                x, y = bx + dx, by + dy
                if not (1 <= x <= 1022 and 1 <= y <= 1022):
                    continue
                if (x, y) in used or (x, y) in avoid:
                    continue
                spot = (x, y)
                break
            if spot is None:
                for dx in range(-10, 11):
                    for dy in range(-10, 11):
                        x, y = bx + dx, by + dy
                        if (x, y) not in used and (x, y) not in avoid and 1 <= x <= 1022 and 1 <= y <= 1022:
                            spot = (x, y)
                            break
                    if spot:
                        break
            spot = spot or (bx, by)
            used.add(spot)
            out.append(spot)
    return out


def _soldier_counts(lv: int, rng: random.Random, special: bool = False) -> dict[str, int]:
    if special:
        n = 11000
        return {"11200": n, "21200": n, "31200": n}
    base = 5600 + max(0, lv - 35) * 230
    out = {}
    for sid in (11200, 21200, 31200):
        n = int(base * rng.uniform(0.86, 1.14))
        out[str(sid)] = max(3000, int(n // 100) * 100)
    return out


def _generate_bot(bi: int, uid: int, x: int, y: int, alliance: dict, nick: str,
                  lv: int, now: int, rng: random.Random, special: bool = False) -> dict:
    bheroes = _battle_heroes()
    pools = {1: [], 2: [], 3: []}
    all_strong = []
    for hs, h in bheroes.items():
        hid = _int(hs)
        lt = _int(h.get("leader_type"), 1)
        q = _int(h.get("quality"), 3)
        if hid >= 50009 and lt in pools and q >= 5:
            pools[lt].append(hid)
            all_strong.append(hid)
    for t in pools:
        pools[t].sort()
    all_strong.sort()
    chosen = []
    for t in (1, 2, 3):
        pool = pools[t] or all_strong
        chosen.append(rng.choice(pool))
    others = [h for h in all_strong if h not in chosen]
    rng.shuffle(others)
    chosen.extend(others[:2])
    # keep unique while preserving 5 slots
    seen = set()
    hero_ids = []
    for hid in chosen:
        if hid not in seen:
            seen.add(hid)
            hero_ids.append(hid)
    for hid in all_strong:
        if len(hero_ids) >= 5:
            break
        if hid not in seen:
            seen.add(hid)
            hero_ids.append(hid)

    adv = _load("hero_gear_advanced_config.json")
    excl = adv.get("exclusive") or {}
    gear_pick = _gear_choice()
    heroes: dict[str, dict] = {}
    hero_gear: dict[str, dict] = {}
    for idx, hid in enumerate(hero_ids[:5]):
        hcfg = bheroes[str(hid)]
        lt = _int(hcfg.get("leader_type"), 1)
        if special:
            lev, star = 80, 30
        else:
            lev = max(40, min(80, lv + rng.randint(-3, 5)))
            star = max(12, min(30, 12 + (lv - 35) * 18 // 45 + rng.randint(-2, 2)))
        elv = 0
        if str(hid) in excl and (special or lv >= 55):
            elv = 10 if special else rng.randint(3, 10)
        skills = [{"id": sid, "lv": 5} for sid in _hero_skill_ids(hid)]
        heroes[str(hid)] = {
            "id": hid, "lev": lev, "star": star, "skills": skills,
            "recruit_ts": now - rng.randint(5, 80) * 86400, "hint": False,
            "elv": elv, "training_lev": 0,
        }
        quality = 5 if (special or lv >= 50) else 4
        for sid in (1, 2, 3, 4):
            eid, limit = gear_pick.get((lt, sid, quality)) or gear_pick.get((lt, sid, 5)) or (0, 0)
            if eid <= 0:
                continue
            slv = limit if special else min(limit, max(20, 25 + (lv - 35) * 3))
            rlv = 20 if special else max(0, min(20, (lv - 40) // 2))
            guid = 100000 + bi * 100 + idx * 10 + sid
            hero_gear[str(guid)] = {
                "uid": guid, "eid": int(eid), "sid": sid, "hid": int(hid),
                "lv": 0, "slv": int(slv), "exp": 0, "rlv": int(rlv),
                "rstage": 0, "chg": False, "slv_ts": 0, "rlv_ts": 0,
            }
    if special:
        lords_s, gem_s = 54, 18
    else:
        # average residents stop short of the final lord/gem tier; Ragnar
        # (the capital occupant leader) holds the fully maxed tier.
        lords_s = max(0, min(49, (lv - 35) * 49 // 45 + rng.randint(-3, 2)))
        gem_s = max(0, min(16, (lv - 35) * 16 // 45 + rng.randint(-1, 1)))
    lords, gems = _pick_lords(lv, lords_s, gem_s)
    troops = _soldier_counts(lv, rng, special=special)
    # VIP: realistic Crystal-Age range, Ragnar max.
    vip_lv = 12 if special else max(6, min(12, 6 + (lv - 35) * 6 // 45 + rng.randint(-1, 1)))
    vip_cfg = (_load("hospital_vip_config.json").get("vip") or {})
    vip_exp = int(((vip_cfg.get("levels") or {}).get(str(vip_lv)) or {}).get("vip_exp") or 0)
    vip_exp += 0 if special else rng.randint(1000, 200000)
    image = 1014 if special else rng.choice([1001, 1002, 1003, 1004, 1010, 1014, 1020, 1025, 1030, 1036, 1042, 1050, 1060])
    bot = {
        "uid": int(uid), "kid": live_state.WORLD_KID, "x": int(x), "y": int(y),
        "nick": str(nick), "nickName": str(nick),
        "aid": int(alliance["aid"]), "abbr": str(alliance["abbr"]),
        "alliance_name": str(alliance["name"]),
        "alliance": {"aid": int(alliance["aid"]), "abbr": str(alliance["abbr"]),
                     "name": str(alliance["name"]), "flag": int(alliance["flag"]),
                     "flag_bg": int(alliance["flag_bg"])},
        "flag": int(alliance["flag"]), "flag_bg": int(alliance["flag_bg"]),
        "lv": int(lv), "stove_lv": int(lv), "furnace_lv": int(lv),
        "image": int(image), "vip": int(vip_lv), "vip_exp": int(vip_exp),
        "vip_active": True, "vip_expire_ts": now + 30 * 86400,
        "language": "tr" if bi % 3 else "en", "office": 0, "appoint_time": 0,
        "buff_office": 0, "sp_war_office": 0, "power_update_time": now - rng.randint(0, 1800),
        "created_ts": now - (60 + lv) * 86400, "last_online": now - rng.randint(20, 3600),
        "alliance_rank": 5 if special or (bi % 7 == 0) else rng.randint(2, 4),
        "heroes": heroes, "hero_formation": [[i + 1, hid] for i, hid in enumerate(hero_ids[:5])],
        "hero_gear": hero_gear, "lords": lords, "lords_gems": gems,
        "troops": troops, "lords_strength_level": int(lords_s),
        "gem_strength_level": int(gem_s),
        "profile_version": VERSION, "special": bool(special),
    }
    bot["power"] = int(_compute_bot_power(bot))
    return bot


def _bot_state(bot: dict) -> dict:
    """Compact real state view used by live_state.compute_power / battle_stats."""
    lv = _int(bot.get("furnace_lv") or bot.get("lv") or 30)
    buildings = {}
    for bid, conf in _build_cfg().items():
        buildings[str(bid)] = {"lv": max(1, min(lv, _int(conf.get("max_lv"), 1)))}
    heroes = bot.get("heroes") if isinstance(bot.get("heroes"), dict) else {}
    troops = bot.get("troops") if isinstance(bot.get("troops"), dict) else {}
    return {
        "natural_start": True,
        "buildings": buildings,
        "heroes": heroes,
        "soldiers": {"idle": troops, "wounded": {}},
        "equipment": {
            "hero_gear": bot.get("hero_gear") or {},
            "lords": bot.get("lords") or {},
            "lords_gems": bot.get("lords_gems") or {},
            "lords_show": True,
        },
        "research": {"researched": {}},
        "spar_science": {"researched": {}, "done": {}, "researching": {}},
        "refine_science": {"researched": {}, "done": {}, "researching": {}},
        "misc": {"image": _int(bot.get("image"), 1001)},
        "alliance": None,
    }


def _compute_bot_power(bot: dict) -> int:
    try:
        return int(live_state.compute_power(_bot_state(bot)))
    except Exception:
        return 0


def generate_bot_cities(count: int = DEFAULT_COUNT, now: int | None = None) -> list[dict]:
    now = int(now or time.time())
    count = max(1, min(60, int(count)))
    positions = _positions(count)
    per = [count // len(ALLIANCES) + (1 if i < count % len(ALLIANCES) else 0)
           for i in range(len(ALLIANCES))]
    out = []
    next_uid = BOT_UID_BASE
    bi = 0
    for aidx, n in enumerate(per):
        alliance = ALLIANCES[aidx]
        for row in range(n):
            if bi >= count:
                break
            if bi == 0:
                uid = RAGNAR_UID
                nick = "Ragnar"
                special = True
            else:
                while next_uid in (MOCK_UID, RAGNAR_UID):
                    next_uid += 1
                uid = next_uid
                next_uid += 1
                nick = NAMES[bi] if bi < len(NAMES) else "Chief%d" % (bi + 1)
                special = False
            rng = random.Random(900000 + bi * 7919)
            if special:
                lv = 80
            else:
                lv = rng.randint(36, 80)
            x, y = positions[bi]
            out.append(_generate_bot(bi, uid, x, y, alliance, nick, lv, now, rng, special=special))
            bi += 1
    return out


def _alliance_summaries(bots: list[dict]) -> list[dict]:
    out = []
    for a in ALLIANCES:
        members = [b for b in bots if int(b.get("aid") or 0) == int(a["aid"])]
        if not members:
            continue
        leader = max(members, key=lambda b: int(b.get("power") or 0))
        out.append({
            "aid": int(a["aid"]), "name": a["name"], "abbr": a["abbr"],
            "flag": int(a["flag"]), "flag_bg": int(a["flag_bg"]),
            "language": 1, "member_count": len(members),
            "leader_uid": int(leader["uid"]), "leader_name": leader["nick"],
            "power": int(sum(int(b.get("power") or 0) for b in members)),
            "avg_power": int(sum(int(b.get("power") or 0) for b in members) // max(1, len(members))),
            "bot": True,
        })
    return out


def ensure_bot_cities(st, count: int = DEFAULT_COUNT, now: int | None = None,
                      force: bool = False) -> dict:
    """Create/refresh real-profile bot cities in state.world.bot_cities."""
    now = int(now or time.time())
    count = max(50, min(60, int(count or DEFAULT_COUNT)))
    with st.lock:
        w = st.data.setdefault("world", {})
        old = w.get("bot_cities") if isinstance(w.get("bot_cities"), list) else []
        rich = bool(old) and all(isinstance(b, dict) and b.get("profile_version") == VERSION
                                 and isinstance(b.get("heroes"), dict) and b.get("troops")
                                 for b in old)
        if rich and not force and len(old) in range(50, 61):
            bots = old
        else:
            bots = generate_bot_cities(count, now)
            w["bot_cities"] = bots
            w["bot_profile_version"] = VERSION
            w["bot_alliances"] = _alliance_summaries(bots)
            st.save()
            st.audit("world_bots_seed", category="world", before={"count": len(old)},
                     after={"count": len(bots)}, detail=_bot_summary(bots))
        w["bot_alliances"] = w.get("bot_alliances") or _alliance_summaries(bots)
        summary = _bot_summary(bots)
    return summary


def _bot_summary(bots: list[dict]) -> dict:
    powers = [int(b.get("power") or 0) for b in bots]
    return {
        "count": len(bots),
        "version": VERSION,
        "crystal_age": True,
        "furnace_min": min((int(b.get("furnace_lv") or 0) for b in bots), default=0),
        "furnace_max": max((int(b.get("furnace_lv") or 0) for b in bots), default=0),
        "power_min": min(powers, default=0),
        "power_max": max(powers, default=0),
        "power_avg": int(sum(powers) // max(1, len(powers))),
        "alliances": len({int(b.get("aid") or 0) for b in bots}),
        "ragnar_uid": RAGNAR_UID,
        "sample": [{"uid": b["uid"], "nick": b["nick"], "lv": b["furnace_lv"],
                    "power": b["power"], "aid": b["aid"], "abbr": b["abbr"],
                    "heroes": len(b.get("heroes") or {}),
                    "troops": sum(int(v) for v in (b.get("troops") or {}).values())}
                   for b in bots[:3]],
    }


def bots(data: dict) -> list[dict]:
    w = data.get("world") or {}
    arr = w.get("bot_cities") if isinstance(w.get("bot_cities"), list) else []
    return [b for b in arr if isinstance(b, dict) and int(b.get("uid") or 0) > 0]


def find_bot(data: dict, uid: int) -> dict | None:
    uid = _int(uid)
    if uid <= 0:
        return None
    for b in bots(data):
        if _int(b.get("uid")) == uid:
            return b
    return None


def find_bot_by_name(data: dict, name: str) -> dict | None:
    key = str(name or "").strip().lower()
    if not key:
        return None
    for b in bots(data):
        if str(b.get("nick") or "").strip().lower() == key:
            return b
    return None


def find_bot_at(data: dict, x: int, y: int) -> dict | None:
    x, y = _int(x), _int(y)
    for b in bots(data):
        if _int(b.get("x")) == x and _int(b.get("y")) == y:
            return b
    return None


def bots_for_alliance(data: dict, aid: int) -> list[dict]:
    aid = _int(aid)
    return [b for b in bots(data) if _int(b.get("aid")) == aid]


def bot_battle_state(bot: dict) -> dict:
    return _bot_state(bot)


def bot_hero_pairs(bot: dict) -> list[list[int]]:
    out = []
    for row in bot.get("hero_formation") or []:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            pos, hid = _int(row[0]), _int(row[1])
            if hid > 0:
                out.append([pos if pos > 0 else len(out) + 1, hid])
    if not out:
        out = [[i + 1, _int(hid)] for i, hid in enumerate((bot.get("heroes") or {}).keys())][:5]
    return out


def bot_soldier_list(bot: dict) -> list[dict]:
    return [{"id": _int(sid), "count": _int(cnt)}
            for sid, cnt in sorted((bot.get("troops") or {}).items(), key=lambda kv: _int(kv[0]))
            if _int(sid) > 0 and _int(cnt) > 0]


def bot_troop_total(bot: dict) -> int:
    return sum(_int(v) for v in (bot.get("troops") or {}).values())


def refresh_bot_power(bot: dict) -> int:
    bot["power"] = int(_compute_bot_power(bot))
    return int(bot["power"])


def apply_bot_casualties(st, bot: dict, payload: dict, now: int) -> dict:
    """Reduce a bot city's persisted troops/power from report defender losses."""
    rd = ((payload or {}).get("result_data") or {}).get("def") or {}
    details: dict[int, dict] = {}
    for fm in (rd.get("formations") or [])[:1]:
        for form in fm.get("formation") or []:
            army = _int(form.get("soldier_type") or 0)
            for det in form.get("detail") or []:
                rec = details.setdefault(army, {"dead": 0, "wound": 0, "minor": 0})
                rec["dead"] += max(0, _int(det.get("dead_count")))
                rec["wound"] += max(0, _int(det.get("wound_count")))
                rec["minor"] += max(0, _int(det.get("minor_wound_count")))
    troops = bot.setdefault("troops", {})
    losses = {}
    for sid_s, cnt_s in list(troops.items()):
        sid = _int(sid_s)
        cnt = _int(cnt_s)
        if sid <= 0 or cnt <= 0:
            continue
        army = (abs(sid) // 10000) or 1
        det = details.get(army)
        if not det:
            continue
        loss = min(cnt, int(det.get("dead") or 0) + int(det.get("wound") or 0) + int(det.get("minor") or 0) // 2)
        if loss > 0:
            troops[sid_s] = cnt - loss
            losses[sid_s] = loss
    old_power = _int(bot.get("power"))
    old_total = bot_troop_total(bot) + sum(losses.values())
    new_power = refresh_bot_power(bot)
    bot["power_update_time"] = int(now)
    bot["last_battle_ts"] = int(now)
    try:
        st.audit("world_bot_casualties", category="world",
                 before={"uid": bot["uid"], "power": old_power, "troops_total": old_total},
                 after={"uid": bot["uid"], "power": new_power,
                        "troops_total": bot_troop_total(bot)},
                 detail={"losses": losses, "target_uid": bot["uid"]})
    except Exception:
        pass
    return {"losses": losses, "old_power": old_power, "new_power": new_power,
            "troops_total": bot_troop_total(bot)}


def _self_base(st) -> dict:
    data = st.data
    now = int(time.time())
    power = _int((data.get("misc") or {}).get("power")) or int(live_state.compute_power(data))
    a = data.get("alliance") or {}
    return {
        "uid": MOCK_UID, "nickName": str(data.get("nickname") or "Dave"),
        "lv": int(st.building_level(301) or 30),
        "offline_time": 0, "power": power,
        "alliance": {"aid": _int(a.get("aid"), 0), "abbr": str(a.get("abbr") or ""),
                     "name": str(a.get("name") or "")} if a else
                    {"aid": 0, "abbr": "", "name": ""},
        "image": live_state.player_image(data), "vip": _int((data.get("vip") or {}).get("vip_lv")),
        "language": "tr", "kid": live_state.WORLD_KID, "fid": 0,
        "stove_lv": int(st.building_level(301) or 30), "upload_image": "",
        "equipedskin": [], "vip_show_in_chat": 0, "is_vip_active": True,
        "vip_expire_ts": _int((data.get("vip") or {}).get("vip_active_endtime")) or (now + 86400),
        "power_update_time": now, "office": _int(data.get("office")),
        "appoint_time": _int(data.get("appoint_time")), "ban_module_flag": 0,
        "ban_endtime": 0, "buff_office": _int(data.get("buff_office")),
        "sp_war_office": 0, "sp_war_ap_ts": 0, "activity_power_map": [],
        "is_del_role": False,
    }


def _self_detail(st) -> dict:
    base = _self_base(st)
    base.update({
        "battle_record": [], "lords_equipments": [], "lords_equip_show": True,
        "life_tree_level": 0, "glory": {}, "mood": {}, "init_kid": 0,
        "init_kid_show": False, "earth_update_skins": [],
        "earth_update_skin_group_infos": [], "showcase_lv": 0,
        "showcase_allow_show": False, "showcase_point": 0,
        "showcase_show_state": 0, "social_gift_send_lv": 0,
        "social_gift_recv_gifts": [],
    })
    return base


def bot_base_profile(bot: dict) -> dict:
    a = bot.get("alliance") or {}
    return {
        "uid": _int(bot.get("uid")), "nickName": str(bot.get("nick") or bot.get("nickName") or ""),
        "lv": _int(bot.get("furnace_lv") or bot.get("lv") or 30),
        "offline_time": max(0, int(time.time()) - _int(bot.get("last_online"))),
        "power": _int(bot.get("power")),
        "alliance": {"aid": _int(a.get("aid") or bot.get("aid")),
                     "abbr": str(a.get("abbr") or bot.get("abbr") or ""),
                     "name": str(a.get("name") or bot.get("alliance_name") or "")},
        "image": _int(bot.get("image"), 1001), "vip": _int(bot.get("vip"), 1),
        "language": str(bot.get("language") or "tr"), "kid": _int(bot.get("kid"), live_state.WORLD_KID),
        "fid": 0, "stove_lv": _int(bot.get("stove_lv") or bot.get("furnace_lv") or bot.get("lv") or 30),
        "upload_image": "", "equipedskin": [], "vip_show_in_chat": 0,
        "is_vip_active": bool(bot.get("vip_active", True)),
        "vip_expire_ts": _int(bot.get("vip_expire_ts")),
        "power_update_time": _int(bot.get("power_update_time")),
        "office": _int(bot.get("office")), "appoint_time": _int(bot.get("appoint_time")),
        "ban_module_flag": 0, "ban_endtime": 0,
        "buff_office": _int(bot.get("buff_office")),
        "sp_war_office": _int(bot.get("sp_war_office")), "sp_war_ap_ts": 0,
        "activity_power_map": [], "is_del_role": False,
    }


def bot_detail_profile(bot: dict) -> dict:
    base = bot_base_profile(bot)
    # player_detail has no offline_time/fid? keep shared fields; schema filters extras
    base.update({
        "battle_record": [],
        "lords_equipments": [], "lords_equip_show": True,
        "life_tree_level": 0, "glory": {}, "mood": {}, "init_kid": 0,
        "init_kid_show": False, "earth_update_skins": [],
        "earth_update_skin_group_infos": [], "showcase_lv": 0,
        "showcase_allow_show": False, "showcase_point": 0,
        "showcase_show_state": 0, "social_gift_send_lv": 0,
        "social_gift_recv_gifts": [],
    })
    return base


def scout_summary(bot: dict) -> dict:
    heroes = []
    for pos, hid in bot_hero_pairs(bot):
        h = (bot.get("heroes") or {}).get(str(hid)) or {}
        heroes.append({"pos": pos, "hid": hid, "lev": _int(h.get("lev")), "star": _int(h.get("star")),
                       "elv": _int(h.get("elv"))})
    troops = {str(k): _int(v) for k, v in (bot.get("troops") or {}).items()}
    return {
        "uid": _int(bot.get("uid")), "nick": bot.get("nick"),
        "furnace_lv": _int(bot.get("furnace_lv") or bot.get("lv")),
        "power": _int(bot.get("power")), "vip": _int(bot.get("vip")),
        "aid": _int(bot.get("aid")), "abbr": bot.get("abbr"),
        "alliance_name": bot.get("alliance_name"),
        "heroes": heroes, "troops": troops, "troops_total": bot_troop_total(bot),
        "lords_strength_level": _int(bot.get("lords_strength_level")),
        "gem_strength_level": _int(bot.get("gem_strength_level")),
    }


def scout_report_text(bot: dict) -> str:
    s = scout_summary(bot)
    lines = [
        "Oyuncu: %s (UID %d)" % (s["nick"], s["uid"]),
        "Güç: %s   Fırın: %d   VIP: %d" % (format(s["power"], ","), s["furnace_lv"], s["vip"]),
        "İttifak: [%s] %s (AID %d)" % (s["abbr"], s["alliance_name"], s["aid"]),
        "Kahramanlar: " + ", ".join("%d(lv%d/★%d%s)" % (
            h["hid"], h["lev"], h["star"], "/elv%d" % h["elv"] if h["elv"] else "") for h in s["heroes"]),
        "Askerler: " + ", ".join("%s=%s" % (k, format(v, ",")) for k, v in sorted(s["troops"].items())) +
        " (toplam %s)" % format(s["troops_total"], ","),
        "Chief Gear sv%d / Charm sv%d" % (s["lords_strength_level"], s["gem_strength_level"]),
    ]
    return "\n".join(lines)


def build_scout_mail(srv, st, data: dict) -> dict:
    """Create a real scout report mail for a bot city target."""
    import features as _feat
    uid = _int((data or {}).get("target_uid"))
    bot = find_bot(st.data, uid)
    now = int(time.time())
    if not bot:
        # non-bot target: keep the previous generic scout mail content
        return {}
    text = scout_report_text(bot)
    x, y = int(bot.get("x") or 0), int(bot.get("y") or 0)
    before = len((st.data.get("mail") or {}).get("mails") or [])
    mid = _feat.add_mail(
        srv, title="Gözetleme Raporu - %s" % bot.get("nick"),
        content="X:%d Y:%d bölgesi gözetlendi.\n%s" % (x, y, text),
        rewards=[])
    cover = None
    mails = (st.data.get("mail") or {}).get("mails") or []
    if mails:
        cover = _feat._mail_cover(mails[-1])
    w = st.data.setdefault("world", {})
    scouted = w.setdefault("scouted", {})
    scouted[str(uid)] = dict(scout_summary(bot), ts=now, mail_id=mid)
    try:
        st.audit("world_scout_city", category="world", before={"target_uid": uid},
                 after={"mail_id": mid, "scouted_uid": uid},
                 detail={"target": scout_summary(bot), "mail_id": mid,
                         "profile_version": VERSION})
    except Exception:
        pass
    return {"mail_id": mid, "cover": cover, "text": text}


# ---------------------------------------------------------------------------
# player profile request handlers (override generic self-only handlers)
# ---------------------------------------------------------------------------

def features_handler(*names):
    import features

    def deco(fn):
        for n in names:
            features.HANDLERS[n] = fn
            features.GENERIC.discard(n)
        return fn
    return deco


def _register():
    @features_handler("req_players_base_info", "req_players_base_info_with_permission")
    def h_players_base(srv, conn, req):
        st = srv.state
        uids = [int(x) for x in ((req or {}).get("uids") or []) if _int(x) > 0]
        if not uids:
            return ok(result=[_self_base(st)], overload=0)
        out = []
        for uid in uids:
            if uid == MOCK_UID:
                out.append(_self_base(st))
                continue
            bot = find_bot(st.data, uid)
            if bot:
                out.append(bot_base_profile(bot))
        return ok(result=out, overload=0)

    @features_handler("req_players_info_from_kingdoms")
    def h_players_from_kingdoms(srv, conn, req):
        st = srv.state
        name = str((req or {}).get("name") or "").strip()
        out = []
        if name:
            if name.lower() == str(st.data.get("nickname") or "").strip().lower():
                out.append(_self_base(st))
            bot = find_bot_by_name(st.data, name)
            if bot:
                out.append(bot_base_profile(bot))
        elif not (req or {}).get("kids"):
            out = [bot_base_profile(b) for b in bots(st.data)]
        return ok(result=out)

    @features_handler("req_players_info_by_key")
    def h_players_by_key(srv, conn, req):
        st = srv.state
        key = str((req or {}).get("key") or "").strip().lower()
        out = []
        if key:
            if key in (str(MOCK_UID), str(st.data.get("nickname") or "").strip().lower()):
                out.append(_self_base(st))
            for b in bots(st.data):
                if key in (str(b.get("uid")), str(b.get("nick") or "").lower(),
                           str(b.get("abbr") or "").lower()):
                    out.append(bot_base_profile(b))
        return ok(result=out)

    @features_handler("req_player_detail_info")
    def h_player_detail(srv, conn, req):
        st = srv.state
        uid = _int((req or {}).get("uid"))
        if uid in (0, MOCK_UID):
            return ok(result=_self_detail(st))
        bot = find_bot(st.data, uid)
        if bot:
            return ok(result=bot_detail_profile(bot))
        return ok(code=3503, result={})

    @features_handler("req_player_info_by_name")
    def h_player_by_name(srv, conn, req):
        st = srv.state
        name = str((req or {}).get("name") or "").strip()
        if name and name.lower() == str(st.data.get("nickname") or "").strip().lower():
            return ok(result=_self_detail(st))
        bot = find_bot_by_name(st.data, name)
        if bot:
            return ok(result=bot_detail_profile(bot))
        return ok(code=3503, result={})

    @features_handler("req_player_info_by_fid")
    def h_player_by_fid(srv, conn, req):
        st = srv.state
        fid = _int((req or {}).get("fid"))
        for b in bots(st.data):
            if _int(b.get("uid")) == fid or str(b.get("nick") or "").lower() == str(fid).lower():
                return ok(result=bot_base_profile(b))
        if fid in (0, MOCK_UID):
            return ok(result=_self_base(st))
        return ok(code=3503)

    @features_handler("req_world_mapobj")
    def h_world_mapobj(srv, conn, req):
        st = srv.state
        pt = (req or {}).get("point") or {}
        x, y = _int(pt.get("x")), _int(pt.get("y"))
        try:
            import mock_server as ms
            kid = _int((req or {}).get("kid"), live_state.WORLD_KID) or live_state.WORLD_KID
            objs = ms.make_world_map_objs(kid, int(time.time()), st)
            for o in objs:
                op = o.get("point") or {}
                if _int(op.get("x")) == x and _int(op.get("y")) == y:
                    return ok(mapobj=o)
        except Exception:
            pass
        return ok(code=3503)


_register()

# add scouted summary to bot map when modules import this file (used by tests)
def init_bots_if_missing(st, now: int | None = None) -> dict:
    return ensure_bot_cities(st, DEFAULT_COUNT, now=now)
