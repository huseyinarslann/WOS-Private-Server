"""Live game-state helpers shared by mock_server, features_live and tests.

Keeps the mock server's login-time pushes and runtime timers aligned with the
persistent GameState (alliance, VIP, survivors, furniture workstations,
soldier stacks, building queues, arena, adventure, world marches).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MOCK_UID = 200217707
MOCK_SERVER_ID = 1001
MOCK_AID = 10001
ALLIANCE_NAME = "MockLegion"
# The client's world scene addresses kingdoms by their 1-based index in
# WorldMapHelper._maps (GetKingdomID / GetReqMapRange args.kid), NOT by the
# server id.  With kingdom_count=1 every world object/march must use kid=1,
# otherwise clicks (IsPick) look in an empty per-kid data manager.
WORLD_KID = 1
# Player power shown in the HUD / profile / rankings (50 trillion) and the
# default figure (avatar) id from player_image_conf (1001 = male chief; 1002 =
# female chief; 1003..1083 = hero figures owned via hero 17 conditions).
POWER = 50_000_000_000_000
DEFAULT_IMAGE = 1001
ALL_HERO_IDS = tuple(range(50000, 50074))
# Max chief gear (lords_equipment_config: strength_level 54 / star 3 / t_level 6)
LORDS_EQUIP_MAX = {1: 10540, 2: 20540, 3: 30540, 4: 40540, 5: 50540, 6: 60540}
PET_IDS = tuple(range(55001, 55016))
PET_MAX_LV = 150
PET_MAX_BREAK = 14
# Default enemy alliance occupying the Sunfire Castle during war (so the
# player's alliance can attack and capture it).
ENEMY_OCCUPANT = {
    "aid": 10002, "abbr": "RGN", "name": "RagnarLegion",
    "uid": 200217708, "nick": "Ragnar", "flag": 3, "flag_bg": 4,
}

# Building levels seeded for a playable mid-game village (furnace 22 so that
# config-driven upgrades/costs/prerequisites from tools/build_levels.json are
# reachable with the starter resources).  Levels follow the real game rule
# "other buildings <= furnace level".
DEFAULT_LEVELS = {
    301: 22,
    302: 21, 303: 21, 304: 21, 305: 21,
    306: 10, 307: 10,
    308: 10, 309: 10, 310: 10, 311: 10, 312: 10, 313: 10, 314: 10, 315: 10,
    316: 1, 318: 1, 319: 1, 320: 1,
    321: 20, 322: 20, 323: 20, 324: 20, 325: 21,
    326: 1, 327: 20, 329: 20, 330: 1, 331: 20, 332: 10,
    335: 1, 341: 1, 342: 1,
}
# Decorative buildings that the client requires extra quest/bubble data for.
# With these in building_info (or city entity list) the client's city->world
# transition hangs on the cloud loading screen after req_world_kingdom_info
# (see make_shelter_info comment in mock_server.py). Never seed them.
EXCLUDED_BUILDINGS = (317, 328, 333, 334, 336, 337, 338, 339, 340)
BUILDINGS_REV = 2

# Furniture config ids used by the city (fid -> (type, is_station)).
FURNITURE_INFO = {
    101: (1, False), 102: (1, False), 103: (2, False), 104: (3, False),
    105: (4, False), 106: (5, False), 107: (6, False), 108: (7, False), 109: (8, False),
    201: (9, True), 202: (9, True), 203: (9, True), 204: (10, False),
    205: (11, False), 206: (11, False), 208: (12, False), 209: (13, False),
    210: (14, False), 211: (15, False), 212: (16, False), 213: (17, False),
    214: (54, True), 215: (55, True), 216: (56, True),
    301: (18, True), 302: (18, True), 303: (18, True), 304: (18, True),
    305: (18, True), 306: (18, True), 307: (19, False), 308: (20, False),
    309: (21, False), 310: (22, False), 311: (23, False),
    312: (57, True), 313: (58, True), 314: (59, True),
    401: (24, True), 402: (24, True), 403: (24, True), 404: (24, True),
    405: (24, True), 406: (24, True), 407: (25, False), 408: (26, False),
    409: (27, False), 410: (28, False), 411: (29, False), 412: (51, True),
    501: (30, True), 502: (30, True), 503: (30, True), 504: (30, True),
    505: (30, True), 506: (30, True), 507: (31, False), 508: (32, False),
    509: (33, False), 510: (34, False), 511: (35, False), 512: (52, True),
    601: (0, True), 602: (0, True), 603: (0, True), 604: (0, True),
    605: (0, True), 607: (37, False), 608: (38, False), 609: (39, False),
    610: (40, False), 611: (41, False), 612: (53, True),
    701: (42, True), 702: (43, False), 703: (43, False), 704: (43, False),
    705: (43, False), 706: (43, False), 707: (43, False), 708: (44, False),
    709: (45, False), 710: (46, False), 711: (47, False), 712: (48, False),
}

# building bid -> level -> [(conf_fid, furniture_lv)] (from game_config_default_buildXXX)
FURNITURE_TEMPLATES = {
    302: {30: [(401, 40), (402, 40), (403, 40), (404, 40), (405, 40), (406, 40),
               (407, 20), (408, 20), (409, 20), (410, 20), (411, 20)],
          10: [(401, 20), (402, 20), (403, 20), (404, 20), (405, 20), (406, 20),
               (407, 20), (408, 20), (409, 20), (410, 20), (411, 20)],
          1: [(401, 2)]},
    303: {30: [(501, 40), (502, 40), (503, 40), (504, 40), (505, 40), (506, 40),
               (507, 20), (508, 20), (509, 20), (510, 20), (512, 20)],
          10: [(501, 20), (502, 20), (503, 20), (504, 20), (505, 20), (506, 20),
               (507, 20), (508, 20), (509, 20), (510, 20), (512, 20)],
          1: [(501, 2)]},
    304: {30: [(601, 40), (602, 40), (603, 40), (604, 40), (605, 40), (606, 40),
               (607, 20), (608, 20), (609, 20), (610, 20), (611, 20)],
          10: [(601, 20), (602, 20), (603, 20), (604, 20), (605, 20), (606, 20),
               (607, 20), (608, 20), (609, 20), (610, 20), (611, 20)],
          1: [(601, 2)]},
    305: {30: [(301, 40), (302, 40), (303, 40), (304, 40), (305, 40), (306, 40),
               (307, 20), (308, 20), (309, 20), (310, 20), (311, 20)],
          10: [(301, 20), (302, 20), (303, 20), (304, 20), (305, 20), (306, 20),
               (307, 20), (308, 20), (309, 20), (310, 20), (311, 20)],
          1: [(301, 2)]},
    306: {10: [(201, 20), (202, 20), (203, 20), (205, 20), (206, 20),
               (208, 20), (209, 20), (210, 20), (211, 20), (212, 20), (213, 20)],
          1: [(201, 2), (205, 2), (208, 2)]},
    307: {10: [(701, 20), (702, 20), (703, 20), (704, 20), (705, 20), (706, 20),
               (707, 20), (708, 20), (709, 20), (710, 20), (711, 20), (712, 20)],
          1: [(701, 2), (702, 2), (703, 2)]},
}
for _bid in range(308, 316):
    FURNITURE_TEMPLATES[_bid] = {
        10: [(101, 20), (102, 20), (103, 20), (104, 20), (105, 20), (108, 20),
             (109, 20), (106, 20), (107, 20)],
        1: [(101, 2), (103, 2)],
    }

KITCHEN_FOODS = [101] * 20
DEFAULT_SOLDIERS = {11000: 500, 21000: 500, 31000: 500}


def _now() -> int:
    return int(time.time())


def template_for(bid: int, lv: int) -> list[tuple[int, int]]:
    table = FURNITURE_TEMPLATES.get(int(bid))
    if not table:
        return []
    keys = sorted(k for k in table if k <= max(1, int(lv)))
    if not keys:
        return list(table[min(table)])
    return list(table[keys[-1]])


def default_alliance(now: int | None = None) -> dict:
    now = now or _now()
    return {
        "aid": MOCK_AID, "name": ALLIANCE_NAME, "abbr": "MCKL",
        "flag": [1], "flag_bg": [2], "lv": 5, "exp": 1000, "public": True,
        "notice": "Welcome to %s!" % ALLIANCE_NAME,
        "manifesto": "Whiteout Survival mock alliance", "language": 1,
        "leader": MOCK_UID, "leader_name": "Dave", "join_time": now,
        "members": [{
            "uid": MOCK_UID, "name": "Dave", "rank": 5, "power": POWER,
            "kill_num": 0, "online": True, "join_time": now, "lv": 30,
            "image": DEFAULT_IMAGE, "last_online": now, "week_donate": 0, "total_donate": 0,
            "aid": MOCK_AID,
        }],
        "helps": [], "science": {}, "buildings": [], "chests": [],
        "trap": {"donate": 0, "score": 0}, "applys": [], "invites": [],
    }


def default_queues() -> dict:
    return {
        "next_qid": 2,
        "map": {
            "1": {
                "qid": 1,
                "base": {"qtype": 1, "purchased_endtime": -1, "first_activion": False},
                "status": 1, "end_time": 0, "total_time": 0, "help_id": 0,
                "bid": 0, "target_lv": 0, "base_lv": 0,
            },
        },
    }


_VALID_SURVIVOR_IMG_IDS = list(range(1, 16)) + [17]


def _seed_survivors(now: int) -> list[dict]:
    # 16 survivors = 2 per dorm (conf 101/102 bed furniture)
    out = []
    sid = 1
    for bid in range(308, 316):
        for conf in (101, 102):
            if sid > 16:
                break
            bed_fid = bid * 1_000_000 + conf
            img_id = _VALID_SURVIVOR_IMG_IDS[sid - 1]
            out.append({
                "sid": sid, "status": 0, "fid_source": bed_fid, "fid_work": 0,
                "fid_ibed": 0, "cure_end_time": 0, "img_id": img_id, "name_id": sid,
                "total_cure_time": 0, "is_sick": False,
                "birth": now - (22 + (sid % 15)) * 365 * 86400,
                "occupation": 0,
            })
            sid += 1
    return out


def _furniture_entry(bid: int, conf: int, lv: int, sid_list: list[int] | None = None) -> dict:
    ftype, _station = FURNITURE_INFO.get(conf, (0, False))
    return {
        "fid": bid * 1_000_000 + conf,
        "base": {"conf_fid": conf, "type": ftype, "lv": lv},
        "work_endtime": 0, "remaining_mti": 0,
        "sid_list": list(sid_list or []), "output_after_buff": 0,
    }


def sync_furniture(data: dict) -> None:
    """Rebuild building furniture lists + sid assignments from survivors.

    Natural-start states keep ONLY furniture actually created in state (client
    CheckNewFurniture adds not-yet-created placeholders at level 0 from
    build<bid> furnitureinfo caps); the legacy mid-game fixture keeps the old
    template sync so existing tests/live state are unchanged.
    """
    survivors = data.get("survivors") or []
    by_bed: dict[int, list[int]] = {}
    by_work: dict[int, list[int]] = {}
    for s in survivors:
        if int(s.get("fid_source") or 0):
            by_bed.setdefault(int(s["fid_source"]), []).append(int(s["sid"]))
        if int(s.get("fid_work") or 0):
            by_work.setdefault(int(s["fid_work"]), []).append(int(s["sid"]))
    if data.get("natural_start"):
        for bid_s, b in data.get("buildings", {}).items():
            bid = int(bid_s)
            out = []
            for f in b.get("furniture") or []:
                if not isinstance(f, dict):
                    continue
                base = f.get("base") if isinstance(f.get("base"), dict) else {}
                conf = int(base.get("conf_fid") or f.get("conf_fid") or 0)
                fid = int(f.get("fid") or 0)
                if conf <= 0 and fid > 0:
                    conf = fid % 1_000_000
                if conf <= 0:
                    continue
                if fid <= 0:
                    fid = bid * 1_000_000 + conf
                lv = int(base.get("lv") if base.get("lv") is not None else f.get("lv", 1) or 1)
                ftype = int(base.get("type") if base.get("type") is not None
                            else FURNITURE_INFO.get(conf, (0, False))[0])
                sids = by_bed.get(fid, []) if conf in (101, 102) and 308 <= bid <= 315 else []
                if FURNITURE_INFO.get(conf, (0, False))[1]:
                    sids = (sids or []) + by_work.get(fid, [])
                entry = _furniture_entry(bid, conf, lv, sids)
                entry["base"]["type"] = ftype
                entry["work_endtime"] = int(f.get("work_endtime") or 0)
                entry["remaining_mti"] = int(f.get("remaining_mti") or 0)
                entry["output_after_buff"] = int(f.get("output_after_buff") or 0)
                out.append(entry)
            b["furniture"] = out
        return
    for bid_s, b in data.get("buildings", {}).items():
        bid = int(bid_s)
        lv = int(b.get("lv", 0))
        furn = []
        for conf, flv in template_for(bid, lv):
            fid = bid * 1_000_000 + conf
            sids = by_bed.get(fid, []) if conf in (101, 102) and 308 <= bid <= 315 else []
            if FURNITURE_INFO.get(conf, (0, False))[1]:
                sids = (sids or []) + by_work.get(fid, [])
            furn.append(_furniture_entry(bid, conf, flv, sids))
        b["furniture"] = furn


def ensure_seed(state) -> None:
    """Idempotently initialise live-only state sections (state lock held by caller or safe).

    Two seed modes:
      * natural new-player start (natural_start mode + pristine state, CLI
        default): Furnace lv1 starter village from tools/new_player_config.json
        (see tools/new_player_seed.py).
      * legacy mid-game fixture (in-memory unit tests / --midgame-start /
        existing live states): playable furnace-22 village.
    Existing states with buildings are never re-seeded in natural mode.
    """
    with state.lock:
        d = state.data
        now = _now()
        # natural new-player seed (only for pristine state + natural_start flag)
        try:
            import new_player_seed as _nps
            if not d.get("natural_start") and bool(getattr(state, "natural_start", False)) \
                    and _nps.is_pristine(d):
                _nps.seed_new_player(state, now)
        except Exception as e:  # noqa: BLE001
            print("[new_player_seed] failed: %r" % (e,), flush=True)
        # Start-pack policy: existing natural accounts created before the
        # Furnace-20 resource pack get it once (idempotent via data["furnace20_pack"]).
        try:
            import new_player_seed as _nps_pack
            if d.get("natural_start"):
                _nps_pack.ensure_start_pack(state)
        except Exception as e:  # noqa: BLE001
            print("[furnace20_start_pack] failed: %r" % (e,), flush=True)
        natural = bool(d.get("natural_start"))
        if natural and not d.get("capital_war_natural_seed"):
            # Natural accounts start with no president/occupation; Capital War
            # opens on server day 53 (client systemconfig.capital_war).
            try:
                import capital_war as _cap_nat
                _cap_nat.seed_natural_idle(d)
            except Exception as e:  # noqa: BLE001
                print("[capital_war natural seed] failed: %r" % (e,), flush=True)
        if not natural and not state.alliance():
            d["alliance"] = default_alliance(now)
        if not natural:
            # buildings defaults (legacy mid-game fixture)
            blds = d.setdefault("buildings", {})
            for bid, lv in DEFAULT_LEVELS.items():
                if str(bid) not in blds:
                    blds[str(bid)] = {"lv": lv, "status": 0, "qid": 0, "furniture": []}
            for bid in EXCLUDED_BUILDINGS:
                blds.pop(str(bid), None)
            if int(d.get("buildings_rev") or 0) < BUILDINGS_REV:
                # one-time migration: re-seed a playable mid-game city and top up
                # starter resources so config-driven upgrade costs are reachable
                for bid, lv in DEFAULT_LEVELS.items():
                    blds[str(bid)] = {"lv": lv, "status": 0, "qid": 0, "furniture": []}
                res = d.setdefault("resources", {})
                for rid in ("102", "103", "104", "105"):
                    res[rid] = max(int(res.get(rid, 0)), 120_000_000)
                d["queues"] = default_queues()
                d["buildings_rev"] = BUILDINGS_REV
        blds = d.setdefault("buildings", {})
        cur_surv = d.get("survivors") or []
        if not natural:
            if (not cur_surv) or any(int(s.get("img_id", 0)) not in _VALID_SURVIVOR_IMG_IDS
                                     for s in cur_surv if isinstance(s, dict)):
                d["survivors"] = _seed_survivors(now)
            elif len(cur_surv) > 32:
                d["survivors"] = cur_surv[:32]
        elif len(cur_surv) > 32:
            d["survivors"] = cur_surv[:32]
        # soldiers: seed only when empty (never for natural start)
        sold = d.setdefault("soldiers", {})
        sold.setdefault("idle", {})
        sold.setdefault("wounded", {})
        sold.setdefault("training", {})
        if not natural and not sold["idle"] and not sold["wounded"] and not sold["training"]:
            sold["idle"] = {str(k): int(v) for k, v in DEFAULT_SOLDIERS.items()}
        # queues
        q = d.get("queues")
        if not isinstance(q, dict) or "map" not in q:
            d["queues"] = default_queues()
        else:
            for qid, entry in list(q["map"].items()):
                entry.setdefault("bid", 0)
                entry.setdefault("target_lv", 0)
                entry.setdefault("base_lv", 0)
                entry.setdefault("status", 1)
                entry.setdefault("base", {"qtype": 1, "purchased_endtime": -1,
                                          "first_activion": False})
        # arena
        d.setdefault("arena", {
            "base": {
                "hero_array": [50000], "free_times_use": 0,
                "buy_times": 0, "left_times": 5, "last_reset_ts": now,
                "challenge_hero": [50000], "read_report_id": 0,
                "refresh_opponent_times": 5, "refresh_opponent_ts": now,
                "daily_reward": False,
            },
            "rank": 120, "reports": [], "next_report": 681001,
            "defence_heroes": [50000],
            "opponent_refresh_ts": now, "daily_claimed": False,
        })
        # adventure PVE
        d.setdefault("adventure", {"pass_checkpoint": 0, "hang_start_time": 0,
                                   "checkpoints": {}})
        # VIP sanity
        v = d.setdefault("vip", {})
        v.setdefault("vip_lv", 0 if natural else 5)
        v.setdefault("vip_exp", 0 if natural else 1200)
        v.setdefault("vip_active_endtime", 0)
        v.setdefault("get_daily_exp_ts", 0)
        v.setdefault("get_daily_gift_ts", 0)
        v.setdefault("uncollected_daily_gift", [])
        v.setdefault("vip_init_time", now)
        v.setdefault("vip_upgrade_time", 0 if natural else now - 10 * 86400)
        v.setdefault("frozen", {"state": 0, "frozen_day": 0, "cd_start_ts": 0})
        # world marches container
        w = d.setdefault("world", {})
        w.setdefault("marches", {})
        w.setdefault("city_point", {"x": 512, "y": 512})
        # chat counters
        c = d.setdefault("chat", {})
        c.setdefault("messages", [])
        c.setdefault("next_mid", 1)
        # hero recruitment (search) state + one-time starter keys so item-cost
        # draws are testable; free_search_times regenerates 1/300s up to 5.
        hs = d.setdefault("hero_search", {})
        if "free_fresh_ts" not in hs:
            hs["free_fresh_ts"] = now
            hs["free_search_times"] = max(int(hs.get("free_search_times") or 0), 5)
        hs.setdefault("total_score", 0)
        hs.setdefault("search_time", {})
        hs.setdefault("draw_seq", 0)
        hs.setdefault("epic_free_ts", 0)
        hs.setdefault("first_rewards", {})
        if not natural and not hs.get("starter_granted"):
            bp = d.setdefault("backpack", {})
            bp["600001"] = int(bp.get("600001", 0)) + 10
            bp["600002"] = int(bp.get("600002", 0)) + 3
            hs["starter_granted"] = True
        # produced resources accumulator
        d.setdefault("produced_resources", {})
        # profile avatar/figure id (player_image_conf); 1001 = default chief
        misc = d.setdefault("misc", {})
        if not misc.get("image"):
            misc["image"] = DEFAULT_IMAGE
        sync_furniture(d)
        state.save()


# ---------------------------------------------------------------------------
# data builders for pushes
# ---------------------------------------------------------------------------

def player_image(data: dict) -> int:
    """Current figure/avatar id (player_image_conf) from state (default 1001)."""
    try:
        return int((data.get("misc") or {}).get("image") or DEFAULT_IMAGE)
    except (TypeError, ValueError):
        return DEFAULT_IMAGE


_BUILD_POWER_CFG = None
_SOLDIER_TIER_POWER = [3, 3, 5, 8, 12, 18, 25, 35, 50, 70, 100, 178]


def compute_power(data: dict) -> int:
    """Player power derived from current progress: buildings (client config
    per-level power), heroes (level + stars), soldiers by tier, chief gear."""
    global _BUILD_POWER_CFG
    total = 0
    try:
        if _BUILD_POWER_CFG is None:
            p = Path(__file__).resolve().parent / "build_levels.json"
            _BUILD_POWER_CFG = json.loads(p.read_text("utf-8")).get("buildings", {}) if p.exists() else {}
        for bid, b in (data.get("buildings") or {}).items():
            lv = str(int((b or {}).get("lv", 0) or 0))
            lvcfg = ((_BUILD_POWER_CFG.get(str(bid)) or {}).get("levels") or {}).get(lv) or {}
            total += int(lvcfg.get("power") or 0)
    except Exception:  # noqa: BLE001
        pass
    for h in (data.get("heroes") or {}).values():
        if isinstance(h, dict):
            total += int(h.get("lev", 1) or 1) * 1200 + int(h.get("star", 0) or 0) * 10000
    sci_bonus: dict = {}
    try:
        import alliance_science as _as
        sci_bonus = _as.active_bonuses(data)
    except Exception:  # noqa: BLE001
        sci_bonus = {}
    troop_attrs = {
        1: ("infantry_atk_increase", "infantry_def_increase",
            "infantry_dmg_increase", "infantry_hp_increase"),
        2: ("cavalry_atk_increase", "cavalry_def_increase",
            "cavalry_dmg_increase", "cavalry_hp_increase"),
        3: ("archer_atk_increase", "archer_def_increase",
            "archer_dmg_increase", "archer_hp_increase"),
    }
    global_attrs = ("soldier_atk_increase", "soldier_def_increase",
                    "soldier_dmg_increase", "soldier_hp_increase")
    for sid, cnt in ((data.get("soldiers") or {}).get("idle") or {}).items():
        try:
            sid_i = int(sid)
            tier = (sid_i // 100) % 100
            tier = max(1, min(12, tier if tier else 12))
            # alliance science combat bonuses: buff value_type 3 -> value/100 = %
            # (client FormatAttr displays value/100 as percent; fraction=value/10000)
            stype = sid_i // 10000
            keys = troop_attrs.get(stype, ()) + global_attrs
            pct = sum(int(sci_bonus.get(k, 0) or 0) for k in keys) / 10000.0
            factor = 1.0 + max(0.0, pct)
            total += int(round(int(cnt) * _SOLDIER_TIER_POWER[tier - 1] * factor))
        except Exception:  # noqa: BLE001
            pass
    eq = data.get("equipment") or {}
    if data.get("natural_start"):
        try:
            import lords_equipment as _le
            total += _le.combat_power(data)
        except Exception:  # noqa: BLE001
            pass
    else:
        total += len(eq.get("lords") or {}) * 250000
    total += len(eq.get("hero_gear") or {}) * 20000
    try:
        import refine_science as _rs
        total += _rs.combat_power(data)
    except Exception:  # noqa: BLE001
        pass
    return int(total) if total > 0 else POWER


def base_info(data: dict, now: int | None = None) -> dict:
    """notify_base_info / req_player_modify_image.result payload from state."""
    now = now or _now()
    misc = data.get("misc") or {}
    power = int(misc.get("power") or compute_power(data))
    furnace = 30
    try:
        furnace = int(((data.get("buildings") or {}).get("301") or {}).get("lv", 30) or 30)
    except (TypeError, ValueError):
        pass
    natural = bool(data.get("natural_start"))
    lv = int(furnace if natural else (misc.get("lv") or 30))
    created = int(data.get("created") or data.get("new_player_seeded_ts") or (now - 86400))
    return {
        "nickName": data.get("nickname", "Dave"),
        "lv": lv,
        "exp": 0 if natural else 123456,
        "uid": MOCK_UID,
        "power": power,
        "kid": WORLD_KID,
        "modify_name": bool(misc.get("modify_name", False)),
        "image": player_image(data),
        "register_time": created if natural else int(data.get("created") or (now - 86400)),
        "fid": 1001,
        "login_day": 1 if natural else 7,
        "total_offline_time": 0 if natural else 3600,
        "stove_lv": furnace,
        "power_map": {1: {"k": 1, "v": power}},
        "continuous_login_day": 1 if natural else 3,
        "power_update_time": now,
        "today_online_time": 0 if natural else 120,
        "init_kid": WORLD_KID,
        "init_kid_show": False,
        "office": int(data.get("office") or 0),
        "appoint_time": int(data.get("appoint_time") or 0),
        "appointer_office": int(data.get("appointer_office") or 0),
        "appointer_uid": int(data.get("appointer_uid") or 0),
        "ban_modify_name_end_time": 0,
        "is_rolling_server": False,
        "is_migrate_server": False,
        "buff_office": int(data.get("buff_office") or 0),
        "max_continuous_login_day": 1 if natural else 3,
        "sp_war_office": int((data.get("misc") or {}).get("sp_war_office") or 0),
    }


def power_update(data: dict, now: int | None = None) -> dict:
    """notify_player_power_update payload (updates the HUD power label live)."""
    now = now or _now()
    misc = data.get("misc") or {}
    power = int(misc.get("power") or compute_power(data))
    return {"power": power, "power_map": {1: {"k": 1, "v": power}},
            "power_update_time": now}


def pet_push(data: dict) -> dict:
    pets = data.get("pets") or {}
    out = []
    for k, p in sorted(pets.items(), key=lambda kv: int(kv[0])):
        if not isinstance(p, dict):
            continue
        out.append({
            "id": int(p.get("id") or k), "lv": int(p.get("lv", 1)),
            "break_lv": int(p.get("break_lv", 0)),
            "attr": list(p.get("attr") or []), "wash_attr": list(p.get("wash_attr") or []),
            "is_unlock": bool(p.get("is_unlock", True)),
            "pet_domestication_info": p.get("pet_domestication_info") or {
                "type": 1, "last_time": 0, "count": 0, "value": 0, "total_count": 0},
        })
    return {"info": out}


def pet_ex_push(data: dict) -> dict:
    return {"info": {"play_time": 0, "play_nums": 0,
                     "show_pet_id": int((data.get("misc") or {}).get("pet_show") or 55001),
                     "skill_event_info": [], "use_skill_info": [],
                     "is_get_upgrade_item": True, "wash_count": 0}}


def lords_equipment_push(data: dict) -> dict:
    if data.get("natural_start"):
        # Natural accounts: real config progression state (read-only, defaults
        # merged for parts not yet persisted).  Legacy fixtures keep the old
        # max-level payload below.
        try:
            import lords_equipment as _le
            return _le.push_payload(data)
        except Exception:  # noqa: BLE001
            pass
    eq = data.get("equipment") or {}
    lords = eq.get("lords") or {}
    items = []
    for pid in range(1, 7):
        cur = lords.get(str(pid)) or {}
        items.append({"e_pid": pid, "lords_equipment": {
            "equipid": int(cur.get("equip_id") or LORDS_EQUIP_MAX.get(pid, 1000 + pid * 1000)),
            "gems": {}}})
    return {"lords_equipments": items, "equip_show": bool(eq.get("lords_show", True))}


def opinion_ensure(data: dict) -> dict:
    op = data.setdefault("opinion", {})
    op.setdefault("satisfaction", 60)
    op.setdefault("max_satisfaction", 60)
    op.setdefault("last_max_satisfaction", 60)
    op.setdefault("satisfaction_history", [60, 60, 60])
    op.setdefault("next_id", 100)
    if "opinion_list" not in op:
        op["opinion_list"] = [
            {"id": 1, "type": 1, "sid": 1, "img_id": 1, "name_id": 1, "content_id": 1,
             "is_anonymity": False, "choice_id": 0, "select_id": 0},
            {"id": 2, "type": 2, "sid": 2, "img_id": 1, "name_id": 1, "content_id": 2,
             "is_anonymity": False, "choice_id": 0, "select_id": 0},
        ]
    return op


def opinion_push(data: dict) -> dict:
    op = opinion_ensure(data)
    return {
        "opinion_list": list(op.get("opinion_list") or []),
        "emergency_opinion_list": list(op.get("emergency_opinion_list") or []),
        "satisfaction": int(op.get("satisfaction", 0)),
        "max_satisfaction": int(op.get("max_satisfaction", 0)),
        "emergency_end_cd": 0,
        "last_max_satisfaction": int(op.get("last_max_satisfaction", 0)),
        "satisfaction_history": list(op.get("satisfaction_history") or []),
    }


def shelter_info(data: dict) -> dict:
    now = _now()
    sync_furniture(data)
    out = []
    for bid_s, b in sorted(data.get("buildings", {}).items(), key=lambda kv: int(kv[0])):
        bid = int(bid_s)
        lv = int(b.get("lv", 0))
        if lv <= 0:
            continue
        status = int(b.get("status", 0))
        qid = int(b.get("qid", 0)) if status else 0
        entry = {
            "bid": bid,
            "base": {"lv": lv, "status": status, "furniture": b.get("furniture", [])},
            "qid": qid,
        }
        if bid == 301:
            stove = data.get("stove", {})
            entry["switch"] = int(stove.get("switch", 1))
            entry["overdrive"] = int(stove.get("overdrive", 0))
        if bid == 306:
            entry["foods"] = list(KITCHEN_FOODS)
            entry["production_food_id"] = 0
        out.append(entry)
    return {"building_info": out, "city_map": 1}


def survivors_push(data: dict) -> dict:
    return {
        "survivor_list": [dict(s) for s in data.get("survivors", [])],
        "riot_data": {},
        "guide_selected": True,
    }


def resource_list(data: dict) -> list[dict]:
    return [{"id": int(k), "count": int(v)} for k, v in data.get("resources", {}).items()
            if int(v) != 0 or int(k) in (101, 102, 103, 104, 105)]


def produced_resource_list(data: dict) -> list[dict]:
    """notify_produced_resource_init / _update payload (produced_resource
    array).  ``count`` mirrors the player's resource total for that id because
    the client stores it in the same resDatas table shown in the HUD."""
    pr = data.get("produced_resources") or {}
    res = data.get("resources") or {}
    out = []
    for rid in sorted(pr, key=lambda x: (str(x).isdigit(), str(x))):
        ent = pr[rid]
        if not isinstance(ent, dict):
            continue
        stations = []
        for w in (ent.get("workstations") or {}).values():
            if not isinstance(w, dict):
                continue
            stations.append({
                "fid": int(w.get("fid") or 0),
                "ti_unit": int(w.get("ti_unit") or 0),
                "remaining_mti": int(w.get("remaining_mti") or 0),
                "output_after_buff": int(w.get("output_after_buff") or 0),
            })
        try:
            count = int(res.get(str(rid), ent.get("count") or 0))
        except (TypeError, ValueError):
            count = int(ent.get("count") or 0)
        out.append({"id": int(ent.get("id") or rid), "count": count,
                    "workstations": stations})
    return out


def backpack_list(data: dict) -> list[dict]:
    return [{"id": int(k), "count": int(v)} for k, v in data.get("backpack", {}).items()
            if int(v) > 0]


def soldier_push(data: dict) -> dict:
    idle = data.get("soldiers", {}).get("idle", {})
    soldiers = [{"id": int(k), "count": int(v)} for k, v in idle.items() if int(v) > 0]
    return {"formation": [], "soldier": soldiers, "prefab": [], "auto_join_prefab": {}}


def barrack_push(data: dict) -> dict:
    training = data.get("soldiers", {}).get("training", {})
    items = []
    for bid, tr in training.items():
        if not isinstance(tr, dict):
            continue
        items.append({
            "bid": int(tr.get("bid") or bid),
            "soldier_id": int(tr.get("soldier_id") or 0),
            "soldier_num": int(tr.get("soldier_num") or 0),
            "finish_ts": int(tr.get("finish_ts") or 0),
            "total_time": int(tr.get("total_time") or 0),
            "from_soldier_id": int(tr.get("from_soldier_id") or 0),
            "qid": int(tr.get("qid") or 0),
        })
    return {"data": items, "first_infantry_train": False}


def queue_list(data: dict) -> list[dict]:
    qmap = data.get("queues", {}).get("map", {})
    out = []
    for q in qmap.values():
        base = q.get("base") or {}
        out.append({
            "qid": int(q.get("qid", 0)),
            "base": {
                "qtype": int(base.get("qtype", 1)),
                "purchased_endtime": int(base.get("purchased_endtime", -1)),
                "first_activion": bool(base.get("first_activion", False)),
            },
            "status": int(q.get("status", 1)),
            "end_time": int(q.get("end_time", 0)),
            "total_time": int(q.get("total_time", 0)),
            "help_id": int(q.get("help_id", 0)),
        })
    return out


def vip_push(data: dict) -> dict:
    v = data.get("vip", {})
    return {
        "vip_lv": int(v.get("vip_lv", 0)),
        "vip_exp": int(v.get("vip_exp", 0)),
        "vip_active_endtime": int(v.get("vip_active_endtime", 0)),
        "get_daily_exp_ts": int(v.get("get_daily_exp_ts", 0)),
        "get_daily_gift_ts": int(v.get("get_daily_gift_ts", 0)),
        "uncollected_daily_gift": list(v.get("uncollected_daily_gift", [])),
        "vip_init_time": int(v.get("vip_init_time", 0)),
        "vip_upgrade_time": int(v.get("vip_upgrade_time", 0)),
        "frozen": dict(v.get("frozen") or {"state": 0, "frozen_day": 0, "cd_start_ts": 0}),
    }


def alliance_resource_items(a: dict) -> list[dict]:
    """Alliance resource map (id->count) as *item() wire entries.

    proto `.alliance.resource` / `notify_alliance_resource_update.resource` is
    `*item()` (sproto auto-map: client decodes to {id: count})."""
    res = a.get("resources") if isinstance(a, dict) else None
    if not isinstance(res, dict):
        return []
    out = []
    for k, v in res.items():
        try:
            out.append({"id": int(k), "count": int(v or 0)})
        except (TypeError, ValueError):
            continue
    out.sort(key=lambda x: x["id"])
    return out


def alliance_member_max(data: dict) -> int:
    """Alliance member cap: systemconfig.alliance.member_count (50) + science
    alliance_member_count bonus (4001/4007/4013, flat value)."""
    bonus = 0
    try:
        import alliance_science
        bonus = int(alliance_science.bonus(data, "alliance_member_count"))
    except Exception:  # noqa: BLE001
        bonus = 0
    return 50 + max(0, bonus)


def user_donate_info(a: dict | None) -> dict:
    """user_alliance.donate: today's diamond/resource donation counters."""
    meta = (a or {}).get("science_meta") if isinstance(a, dict) else None
    if not isinstance(meta, dict):
        return {"diamond_count": 0, "diamond_expired_time": 0, "resource_count": 0}
    return {
        "diamond_count": int(meta.get("diamond_count") or 0),
        "diamond_expired_time": int(meta.get("diamond_expired_time") or 0),
        "resource_count": int(meta.get("donate_day") or 0),
    }


def user_alliance(data: dict) -> dict:
    a = data.get("alliance")
    if not a:
        return {
            "aid": 0, "first": not bool(data.get("alliance_ever_joined")), "rank": 0,
            "invites": [], "applys": [int(x) for x in (data.get("alliance_applies") or [])],
            "donate": {"diamond_count": 0, "diamond_expired_time": 0, "resource_count": 0},
            "day_receive_time": 0, "week_receive_time": 0, "anonymity": False,
            "join_time": 0, "trap_time": 0, "fort_list": [], "auto_move_end": False,
            "diversion_permit": False,
        }
    meta = a.get("science_meta") if isinstance(a.get("science_meta"), dict) else {}
    rank = 5
    for m in a.get("members") or []:
        if isinstance(m, dict) and int(m.get("uid") or 0) == MOCK_UID:
            rank = int(m.get("rank") or 5)
            break
    return {
        "aid": int(a["aid"]), "first": False, "rank": rank, "invites": [], "applys": [],
        "donate": user_donate_info(a),
        "day_receive_time": int(meta.get("day_receive_time") or 0),
        "week_receive_time": int(meta.get("week_receive_time") or 0),
        "anonymity": False,
        "join_time": int(a.get("join_time", _now())), "trap_time": 0,
        "fort_list": [], "auto_move_end": False, "diversion_permit": False,
    }


def alliance_struct(data: dict) -> dict | None:
    a = data.get("alliance")
    if not a:
        return None
    now = _now()
    if a.get("natural"):
        members = [m for m in (a.get("members") or []) if isinstance(m, dict)]
        leader = int(a.get("leader") or MOCK_UID)
        leader_m = next((m for m in members if int(m.get("uid") or 0) == leader), {})
        cond = a.get("condition") if isinstance(a.get("condition"), dict) else {}
        return {
            "aid": int(a["aid"]), "name": a.get("name", ""),
            "abbr": a.get("abbr", ""),
            "flag": a.get("flag", [1]) if isinstance(a.get("flag"), list) else [a.get("flag", 1)],
            "flag_bg": a.get("flag_bg", [1]) if isinstance(a.get("flag_bg"), list) else [a.get("flag_bg", 1)],
            "lv": int(a.get("lv", 1) or 1), "exp": int(a.get("exp", 0) or 0),
            "public": bool(a.get("public", True)),
            "count": max(1, len(members)),
            "notice": a.get("notice", ""), "manifesto": a.get("manifesto", ""),
            "condition": {"level": int(cond.get("level") or 1), "power": int(cond.get("power") or 0)},
            "language": int(a.get("language") or 1),
            "leader": leader, "leader_name": leader_m.get("name") or data.get("nickname", "Dave"),
            "power": sum(int(m.get("power") or 0) for m in members), "power_rank": 1,
            "notice_uid": int(a.get("notice_uid") or leader),
            "apply_num": len(a.get("applys") or []),
            "member_max": alliance_member_max(data), "resource": alliance_resource_items(a),
            "resource_produce": [], "notice_time": int(a.get("notice_time") or a.get("created_ts") or now),
            "active_time": now, "honor_level": int(a.get("honor_level") or 1),
            "duel_grade": int(a.get("duel_grade") or 0),
        }
    return {
        "aid": int(a["aid"]), "name": a.get("name", ALLIANCE_NAME),
        "abbr": a.get("abbr", "MCKL"),
        "flag": a.get("flag", [1]) if isinstance(a.get("flag"), list) else [a.get("flag", 1)],
        "flag_bg": a.get("flag_bg", [1]) if isinstance(a.get("flag_bg"), list) else [a.get("flag_bg", 1)],
        "lv": int(a.get("lv", 1)), "exp": int(a.get("exp", 0)),
        "public": bool(a.get("public", True)),
        "count": max(1, len(a.get("members", [])) or 1),
        "notice": a.get("notice", "Mock alliance"),
        "manifesto": a.get("manifesto", "Whiteout mock"),
        "condition": {"level": 1, "power": 0},
        "language": int(a.get("language", 1)),
        "leader": MOCK_UID, "leader_name": data.get("nickname", "Dave"),
        "power": POWER, "power_rank": 1, "notice_uid": MOCK_UID,
        "apply_num": 0, "member_max": alliance_member_max(data), "resource": alliance_resource_items(a),
        "resource_produce": [], "notice_time": now, "active_time": now,
        "honor_level": 1, "duel_grade": 0,
    }


def our_occupant(data: dict) -> dict:
    """Our alliance as a Sunfire Castle occupant entry."""
    a = data.get("alliance") or default_alliance()
    return {"aid": int(a.get("aid", MOCK_AID)), "abbr": a.get("abbr", "MCKL"),
            "name": a.get("name", ALLIANCE_NAME), "uid": MOCK_UID,
            "nick": data.get("nickname", "Dave"), "flag": 1, "flag_bg": 2}


def capital_occupant(data: dict) -> dict:
    """Current holder of the Sunfire Castle (data.capital_war.occupant) or our alliance."""
    cw = data.get("capital_war") or {}
    occ = cw.get("occupant")
    if isinstance(occ, dict) and occ.get("aid"):
        return occ
    return our_occupant(data)


def _capital_office_map(cw: dict) -> dict:
    """appointments {office: {uid,time}} -> sproto auto-map office -> office_cell."""
    out = {}
    for k, v in (cw.get("appointments") or {}).items():
        office = int(k) if str(k).lstrip("-").isdigit() else 0
        if office <= 0:
            continue
        if isinstance(v, dict):
            uid = int(v.get("uid") or 0)
            ts = int(v.get("time") if v.get("time") is not None else v.get("ts") or 0)
        else:
            uid, ts = int(v or 0), 0
        if uid > 0:
            out[office] = {"office": office, "value": {"uid": uid, "time": ts}}
    return out


def _capital_skill_map(cw: dict) -> dict:
    """president_data.skill_info_map: map id -> {use_count, use_time}.

    Client CapitalWarPresidentSkillItem._OnBtnImmediateUseClick dereferences
    presidentData:GetSkillData(skillId).use_time without a nil guard, so the
    real server sends an entry for EVERY local (office_type 1) skill even when
    it has never been used (use_count=0, use_time=0). Without those defaults
    clicking an immediate-use skill raises a Lua exception.
    """
    out = {}
    try:
        import capital_war
        for sid_s, row in (capital_war.config().get("skills") or {}).items():
            if int(row.get("office_type") or 0) == 1:
                sid = int(sid_s)
                out[sid] = {"id": sid, "value": {"use_count": 0, "use_time": 0}}
    except Exception:  # noqa: BLE001
        pass
    for k, v in (cw.get("skills") or {}).items():
        sid = int(k) if str(k).lstrip("-").isdigit() else 0
        if sid <= 0 or not isinstance(v, dict):
            continue
        out[sid] = {"id": sid, "value": {
            "use_count": int(v.get("use_count") or 0),
            "use_time": int(v.get("use_time") or 0),
        }}
    return out


def _capital_gift_data(cw: dict) -> dict:
    gifts = cw.get("gifts") if isinstance(cw.get("gifts"), dict) else {}
    uid_set = {}
    for u in gifts.get("uids") or []:
        try:
            uid = int(u)
        except (TypeError, ValueError):
            continue
        if uid > 0:
            uid_set[uid] = {"uid": uid, "flag": True}
    gift_map = {}
    for g, n in (gifts.get("sent") or {}).items():
        try:
            gid, cnt = int(g), int(n)
        except (TypeError, ValueError):
            continue
        if gid > 0 and cnt > 0:
            gift_map[gid] = {"giftid": gid, "num": cnt}
    return {"uid_set": uid_set, "gift_map": gift_map}


def capital_buff_office(cw: dict) -> int:
    """Active office-buff id for notify_capital_war_init.buff_office.

    Client CapitalWarHelper.GetOfficeBuffValue replaces the president office 1
    with GetPresidentBuffOfficeId() (Lua: 0 is truthy, so it does NOT fall
    back to 1) and then reads CapitalWarRead.GetOfficeConfig(id).attrs; sending
    0 crashes loading with 'attempt to index a nil value'. Default to 1
    (president office) whenever no valid positive office buff is stored.
    """
    bid = int(cw.get("buff_office") or 0)
    return bid if 1 <= bid <= 7 else 1


def capital_buff_map(cw: dict, now: int | None = None) -> dict:
    """active president skill buffs -> sproto auto-map id -> buff_cell."""
    now = now or _now()
    out = {}
    for k, b in (cw.get("buffs") or {}).items():
        if not isinstance(b, dict):
            continue
        try:
            bid = int(k)
        except (TypeError, ValueError):
            continue
        if bid > 0 and int(b.get("endtime") or 0) > now:
            out[bid] = {"id": bid, "value": {
                "value": int(b.get("value") or 0),
                "starttime": int(b.get("starttime") or 0),
                "endtime": int(b.get("endtime") or 0),
            }}
    return out


def capital_president_data(data: dict, now: int | None = None) -> dict:
    now = now or _now()
    cw = data.get("capital_war") or {}
    occ = capital_occupant(data)
    return {
        "office_map": _capital_office_map(cw),
        "dominance": int(cw.get("dominance", 1000)),
        "skill_info_map": _capital_skill_map(cw),
        "gift_data": _capital_gift_data(cw),
        "uid": int(occ.get("uid", MOCK_UID)), "abbr": occ.get("abbr", "MCKL"),
        "nickName": cw.get("president_name") or occ.get("nick", data.get("nickname", "Dave")),
        "image": DEFAULT_IMAGE,
        "aid": int(occ.get("aid", MOCK_AID)),
        "manifesto": cw.get("manifesto", "Mock kingdom"),
        "term": int(cw.get("term", 1)),
        "kingdom_name": cw.get("kingdom_name", "MockKingdom"),
        "kingdom_flag": int(cw.get("kingdom_flag", 1)),
        "modify_manifesto_ts": int(cw.get("manifesto_ts", 0)),
        "modify_name_ts": int(cw.get("modify_name_ts", 0)), "kid": WORLD_KID, "vassal_kid": 0,
        "aname": occ.get("name", ALLIANCE_NAME),
        "modify_name_count": int(cw.get("modify_name_count", 0)),
        "manifesto_like_id": int(cw.get("manifesto_like_id", 0)),
        "office_mode": int(cw.get("office_mode", 0)),
        "office_mode_ts": int(cw.get("office_mode_ts", 0)),
        "is_cross_mode": False,
    }


def capital_pre_open_push(data: dict, now: int | None = None) -> dict:
    """Natural account before Capital War opens (state 0, no president).

    Client notification fields are kept schema-complete; office/skill/gift maps
    are empty and buff_office=1 avoids the client GetOfficeConfig(0) crash.
    """
    return {
        "state": 0, "endtime": 0,
        "president_data": {
            "office_map": {}, "dominance": 0,
            "skill_info_map": _capital_skill_map({}),
            "gift_data": {"uid_set": {}, "gift_map": {}},
            "uid": 0, "abbr": "", "nickName": "",
            "image": DEFAULT_IMAGE, "aid": 0, "manifesto": "", "term": 1,
            "kingdom_name": "", "kingdom_flag": 1, "modify_manifesto_ts": 0,
            "modify_name_ts": 0, "kid": WORLD_KID, "vassal_kid": 0, "aname": "",
            "modify_name_count": 0, "manifesto_like_id": 0,
            "office_mode": 0, "office_mode_ts": 0, "is_cross_mode": False,
        },
        "is_winner": False, "elect_endtime": 0,
        "show_state": 0, "show_endtime": 0, "is_first": True,
        "buff_map": {}, "president": 0, "is_cross_mode": False,
        "vassal_kid": 0, "buff_office": 1, "buff_change_ts": 0, "group": 1,
        "ban_office_apply": [], "ban_apply": False,
        "office_mode": 0, "office_mode_ts": 0, "apply_slot": [],
        "term_info": {"term_start_ts": 0, "term_end_ts": 0},
    }


def capital_init_push(data: dict, now: int | None = None) -> dict:
    now = now or _now()
    cw = data.get("capital_war") or {}
    if data.get("natural_start") and int(cw.get("state") if cw.get("state") is not None else 0) == 0:
        return capital_pre_open_push(data, now)
    a = data.get("alliance") or default_alliance(now)
    state = int(cw.get("state") if cw.get("state") is not None else 4)
    endtime = int(cw.get("endtime") or 0) or (now + 7 * 86400)
    show_state = cw.get("show_state")
    show_state = state if show_state is None else int(show_state)
    show_endtime = int(cw.get("show_endtime") or 0) or endtime
    term_start = int(cw.get("term_start_ts") or (now - 3600))
    term_end = int(cw.get("term_end_ts") or (now + 7 * 86400))
    occ = capital_occupant(data)
    return {
        "state": state,
        "endtime": endtime,
        "president_data": capital_president_data(data, now),
        "is_winner": bool(cw.get("is_winner", state == 4)),
        "elect_endtime": int(cw.get("elect_endtime") or 0),
        "show_state": show_state,
        "show_endtime": show_endtime,
        "is_first": False,
        "buff_map": capital_buff_map(cw, now),
        "president": int(occ.get("uid", MOCK_UID)), "is_cross_mode": False,
        "vassal_kid": 0, "buff_office": capital_buff_office(cw),
        "buff_change_ts": int(cw.get("buff_ts", 0)), "group": 1,
        "ban_office_apply": [int(u) for u in (cw.get("banned") or []) if int(u or 0) > 0],
        "ban_apply": bool(MOCK_UID in [int(u) for u in (cw.get("banned") or []) if int(u or 0) > 0]),
        "office_mode": int(cw.get("office_mode", 0)),
        "office_mode_ts": int(cw.get("office_mode_ts", 0)),
        "apply_slot": [],
        "term_info": {"term_start_ts": term_start, "term_end_ts": term_end},
    }
