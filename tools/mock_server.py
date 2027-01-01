"""Whiteout Survival 1.35.46 mock server (reverse-engineered TCP/sproto protocol).

Implements the game's main-socket wire protocol closely enough for a real
client (or tools/test_client.py) to log in and exercise PvP / world / arena
requests against a fake server.

Wire format (evidence: game_module_login_ServerProxy.lua Pack/Unpack,
engine_proto_sproto.lua, game_proto_sproto_extend.txt, game_module_login_ProtoHandler.txt):

  TCP stream  : [2-byte big-endian length][payload]           (ServerProxy.Pack/Unpack)
  payload     : sproto_pack( header || body )                (zero-packed 8-byte words)
  header      : sproto "package" struct
                  c2s.package on client->server, s2c.package on server->client
                  { type: protocol tag (requests/pushes only),
                    session: int (requests/responses only),
                    ud: { crypt_method: 1|2 } (optional) }
  body        : request / response struct of the protocol, encrypted when
                header.ud.crypt_method is present.

Crypto (game.proto.sproto_crypt):
  method 1 = XOR  : body[i] ^= key[i % len(key)] (key = loginauth secret_key)
  method 2 = RC4  : stateful PRGA, one KSA state per direction, shared across
                    all messages of a connection.
  Client encrypts outgoing requests listed in MsgMethod (48 names) with XOR
  and puts ud.crypt_method=1 in the header; other requests are plaintext.
  The server side (this mock) may encrypt responses/pushes with XOR or RC4 by
  adding ud.crypt_method to the response header.

Usage:
  tools\\python\\python.exe -X utf8 tools\\mock_server.py --port 19401
  tools\\python\\python.exe -X utf8 tools\\mock_server.py --port 19401 --crypt rc4
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

# When launched as a script (`python tools/mock_server.py`), lazy
# `import mock_server` calls inside feature modules must reuse this running
# module instance.  Without the alias Python executes the module a second time
# (under the name "mock_server"), re-running every install() call; e.g.
# unlock_module.install() would overwrite its legacy fallback with its own
# handler and recurse on req_unlock_module for legacy fixtures.
if __name__ == "__main__":
    sys.modules.setdefault("mock_server", sys.modules[__name__])

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pysproto  # noqa: E402
import features  # noqa: E402
import features_war  # noqa: E402,F401  (registers war/event handlers)
import features_live  # noqa: E402,F401  (live-client corrective handlers)
import features_gameplay  # noqa: E402,F401  (teleports/pets/online/opinion/item use)
import alliance_chests  # noqa: E402,F401  (block legacy free chest/trap rewards)
import legacy_cleanup  # noqa: E402,F401  (block legacy free hero/polar/achievement/build rewards)
import alliance_buildings  # noqa: E402,F401  (real alliance buildings state + science bonuses)
import radar  # noqa: E402,F401  (Lighthouse/War Intel radar: real config-driven state)
import alliance_duel  # noqa: E402,F401  (Alliance Duel: real config-driven weekly event)
import alliance_showdown  # noqa: E402,F401  (Alliance Showdown: real config-driven weekly championship)
import homeland  # noqa: E402,F401  (Daybreak Island / homeland: real config-driven state)
import supremacy  # noqa: E402,F401  (Supremacy War: real config-driven state)
import labyrinth  # noqa: E402,F401  (The Labyrinth / relic_adventure: full config-driven state)
import arsenal_league  # noqa: E402,F401  (Arsenal League: real config-driven state, first slice)
import arsenal_war  # noqa: E402,F401  (Arsenal War: real config-driven state, first slice)
import economy  # noqa: E402,F401  (city production / offline accrual / timer catch-up)
import research  # noqa: E402,F401  (technology tree: real cost/time, catch-up)
import refine_science  # noqa: E402,F401  (Firecrystal/Spar + Refine Science trees)
import spar_purify  # noqa: E402,F401  (Crystal Refining Lab 336: spar purify / super purify)
import spar_laboratory  # noqa: E402,F401  (Spar Laboratory activity 2602001..2602004)
import fire_crystal_leak  # noqa: E402,F401  (FireCrystalLeak / Flame and Fangs event 2705001)
import firecrystal_week  # noqa: E402,F401  (Firecrystal Science Week tasks 30311-30315)
import polar_expedition  # noqa: E402,F401  (Polar Expedition / Journey of Light 2937001)
import truck_escort  # noqa: E402,F401  (Tundra Trade Route / Truck Escort 2426001)
import mobilization  # noqa: E402,F401  (Alliance Mobilization 2300001)
import brawl_war  # noqa: E402,F401  (Brawl War / Wild Brawl 2438001)
import fortune_card  # noqa: E402,F401  (Mia's Fortune / Divination Room 2703001)
import infinite_box  # noqa: E402,F401  (Infinite Box activity 2510001, type 2510)
import red_packet  # noqa: E402,F401  (Red Packet / Lucky Pouch: 8 real reqs, config-driven)
import lost_treasurebox  # noqa: E402,F401  (Lost Treasurebox / FiveDaysRecharge 2706)
import balloon  # noqa: E402,F401  (Balloon / Dead Shot: permanent activity 2965001)
import souvenir  # noqa: E402,F401  (Souvenir / Birthday Card: backpack collectible cards + wishes)
import duck_market  # noqa: E402,F401  (Duck Market / Wander Theater: activity 2953001)
import icebound_amazing  # noqa: E402,F401  (Frosty Fortune / Hunt Treasure chest board 2415001)
import frozen_soil  # noqa: E402,F401  (Frozen Soil Pass / Treasure Hunt Drill 2416001)
import frozen_exchange  # noqa: E402,F401  (FrozenExchange / Emporium of Enigma 2702003)
import curious_shop  # noqa: E402,F401  (Curious Shop 2702009, Duck Market coin exchange; chains 2702003)
import target_integral  # noqa: E402,F401  (Target Integral / Development 2-day events, 2400001..2400018)
import thanksgiving_sign  # noqa: E402,F401  (Thanksgiving Seven Days / CommonSevenDays sign-in 2905001..2905004)
import festival_turntable  # noqa: E402,F401  (Festival Turntable 2951001..2951008, activity_type 2951)
import pitch_pot  # noqa: E402,F401  (Pitch Pot / Pot of Fortune 2436001/2436003, activity_type 2436)
import slot_matrix  # noqa: E402,F401  (Slot Matrix 2966002/2966004, activity_type 2966)
import magic_potion  # noqa: E402,F401  (Magic Potion / Slush Station 2439001, activity_type 2439)
import three_tiles  # noqa: E402,F401  (Three Tiles / Christmas & Marvelous Fantasia 2911001..2911003)
import matching_pairs  # noqa: E402,F401  (Snap Spree 2957002 + Sweet Dreams Shop 2702015; chains curious_shop)
import feast_prep  # noqa: E402,F401  (Harvest Festival Cooking 2907001..4 + Feast Preparation 2906001..4)
import find_goods  # noqa: E402,F401  (Find Goods / FindingGame 2967001 + team 2968001 + pass 2904008)
import thanksgiving_bp  # noqa: E402,F401  (Gourmet Rally / Thanksgiving BP 2909001)
import fourteen_sign  # noqa: E402,F401  (Sign-in & Earn It / Epic-7 Pass 3)
import twentyone_sign  # noqa: E402,F401  (Home & Beyond / Epic Pass 14)
import thanksgiving_feast  # noqa: E402,F401  (Thanksgiving Feast / Alliance Feast 2908)
import daily_activity  # noqa: E402,F401  (Vision of Dawn / Daily Task Activity 2414001/2414002)
import puzzle  # noqa: E402,F401  (Tundra Album / Puzzle: permanent collection feature)
import fort_war  # noqa: E402,F401  (Fortress / Fort War PivotFight 8-week season)
import triangle_war  # noqa: E402,F401  (Triangle War / Strongest Kingdom 2920001)
import frostfire_war  # noqa: E402,F401  (Frostfire Mine / MineWar 2417001)
import slg3_league  # noqa: E402,F401  (SLG 3 League / 3-Team Champion 2980001)
import lords_equipment  # noqa: E402,F401  (Chief Gear & Chief Charm: real config progression)
import heroes  # noqa: E402  (hero progression rules: shards, furnace level cap)
import hero_skills  # noqa: E402,F401  (hero skill upgrades: real manual item costs)
import daily  # noqa: E402,F401  (daily quests: config driven progress/rewards)
import explore  # noqa: E402,F401  (Explorer's Cabin stages + idle rewards)
import hero_gear  # noqa: E402,F401  (hero gear strengthening: real XP tables)
import hero_gear_advanced  # noqa: E402,F401  (Mastery Forging/talent recast + Exclusive Gear)
import pets  # noqa: E402,F401  (pet system: upgrade/break/refine/domestication/skills)
import pet_adventure  # noqa: E402,F401  (pet adventure: dispatch/rewards/alliance shares)
import hero_train  # noqa: E402,F401  (hero training camp / drill camp)
import arena as arena_mod  # noqa: E402,F401  (regular arena: robots, ELO, rewards, rank)
import arena_slg  # noqa: E402,F401  (Arena SLG: real config/state, opens server day 64)
import hospital  # noqa: E402,F401  (hospital wounded/heal queue, diamonds)
import vip  # noqa: E402,F401  (VIP daily exp/gifts/streak)
import experts  # noqa: E402,F401  (Dawn Academy: affinity, break, skills, drawings)
import travel  # noqa: E402,F401  (Tundra Trek / Frontier Trek travel system)
import alliance_science  # noqa: E402,F401  (alliance science research/donate/bonus + alliance help)
import travel_achievements  # noqa: E402,F401  (Tundra/Frontier expert achievements)
import capital_war  # noqa: E402,F401  (Capital War presidency/offices/skills/gifts: real state)
import base_war  # noqa: E402,F401  (Base War / Castle Battle: natural-start engine integration)
import furniture  # noqa: E402,F401  (city furniture create/upgrade: real client config costs/caps)
import alliance_core  # noqa: E402,F401  (natural-start alliance create/join/manage: real config)
import hero_recruit  # noqa: E402,F401  (natural-start hero unlock via real shard costs)
import world_cities  # noqa: E402,F401  (real-profile bot cities + player profile lookups)
import natural_cleanup  # noqa: E402,F401  (natural-start guards against legacy freebies/cheats)
import online_reward  # noqa: E402
online_reward.install(features.HANDLERS.get("req_receive_online_reward"))
import seven_sign  # noqa: E402
seven_sign.install()
import garden_activity  # noqa: E402,F401  (Garden Guide + 7-day Home Sign real handlers)
import guide  # noqa: E402  (natural-start in-game guide/tutorial state)
guide.install()
import snow_guide  # noqa: E402  (natural-start early snowstorm guide waves)
snow_guide.install()
import unlock_module  # noqa: E402  (natural-start menu/module unlock protocol)
unlock_module.install()
import live_state  # noqa: E402
from game_state import GameState  # noqa: E402

# ---------------------------------------------------------------------------
# Protocol constants (from decompiled game Luna: game.proto.sproto_crypt)
# ---------------------------------------------------------------------------

CRYPT_XOR = 1
CRYPT_RC4 = 2

# MsgMethod table from research/decomp/lua/game_proto_sproto_crypt.lua.
# The real client sets ud.crypt_method=1 (XOR) for these requests on the main
# socket (ProtoHandler.Pack: `(crypt_method or MsgMethod[msgName]) and not isSub`).
MSG_METHOD_XOR = frozenset({
    "req_chat_send_to_self", "req_chat_send_p2p",
    "req_chat_cross_capital_send_kingdom", "req_chat_send_kingdom",
    "req_chat_send_alliance", "req_chat_send_room", "req_chat_send_to_uids",
    "req_upgrade_building", "req_upgrade_furniture", "req_create_furniture",
    "req_begin_research", "req_research_speed_up",
    "req_research_complete_immediately", "req_barrack_train_soldier",
    "req_barrack_upgrade_soldier", "req_barrack_speed_up",
    "req_get_hang_up_reward", "req_receive_online_reward",
    "req_world_march", "req_world_map_search", "req_world_map_info",
    "req_get_chapterquest_award", "req_get_chapter_award",
    "req_get_dailyquest_award", "req_get_growthquest_award",
    "req_arena_fight", "req_intelligence_receive",
    "req_player_modify_name", "req_player_modify_image",
    "req_players_base_info", "req_players_base_info_with_permission",
    "req_player_detail_info", "req_player_other_record",
    "req_hospital_heal_soldier", "req_hospital_speed_up",
    "req_building_queue_speed", "req_queue_ask_for_help",
    "req_alliance_help_all", "req_save_client_data", "req_hero_upgrade",
    "req_hero_promote_star", "req_recruit_hero", "req_hero_search_times",
    "req_survivor_send_or_fired", "req_survivor_work_start",
    "req_vip_get_daily_free_gift", "req_homeland_like_homeland",
    "req_homeland_take_life_tree_coin",
})

MOCK_SERVER_ID = 1001
MOCK_UID = 200217707
DEFAULT_SECRET_KEY = b"WOS_MOCK_SECRET!"
CRYPT_MODES = ("mirror", "plain", "xor", "rc4")

c2s_proto: pysproto.Proto | None = None
s2c_proto: pysproto.Proto | None = None


def load_schemas() -> tuple[pysproto.Proto, pysproto.Proto]:
    """Parse the extracted c2s/s2c schemas once (cached)."""
    global c2s_proto, s2c_proto
    if c2s_proto is None or s2c_proto is None:
        c2s_proto = pysproto.Parser(
            (ROOT / "research" / "game_proto_game_proto_c2s.txt").read_text("utf8")
        ).parse()
        s2c_proto = pysproto.Parser(
            (ROOT / "research" / "game_proto_game_proto_s2c.txt").read_text("utf8")
        ).parse()
    return c2s_proto, s2c_proto


# ---------------------------------------------------------------------------
# Wire helpers
# ---------------------------------------------------------------------------

def build_frame(payload: bytes) -> bytes:
    """2-byte big-endian length prefix + payload (ServerProxy.Pack)."""
    if len(payload) > 0xFFFF:
        raise ValueError("frame too large for 2-byte length prefix")
    return len(payload).to_bytes(2, "big") + payload


def xor_bytes(data: bytes, key: bytes) -> bytes:
    return pysproto.xor_crypt(data, key)


# ---------------------------------------------------------------------------
# Sample payload builders (mock data shaped after the real schemas)
# ---------------------------------------------------------------------------

def make_login_response(secret_key: bytes, now: int) -> dict:
    return {
        "code": 0,
        "serverid": MOCK_SERVER_ID,
        "uid": MOCK_UID,
        "is_new": False,
        "is_first_role": True,
        "role_list": [{
            "abbr": "MOCK",
            "name": "MockKingdom",
            "stove_lv": 30,
            "kid": MOCK_SERVER_ID,
            "uid": MOCK_UID,
            "register_time": now - 86400,
            "power": live_state.POWER,
            "image": live_state.DEFAULT_IMAGE,
            "lan": "tr",
            "block_endtime": 0,
            "block_reason": 0,
            "total_recharge_amount": 0,
            "delete_end_time": 0,
        }],
        "server_list": {
            MOCK_SERVER_ID: {
                "id": MOCK_SERVER_ID,
                "name": "Mock-1001",
                "state": 1,
                "role_count": 1,
            },
        },
        "version_info": {"appVersion": "1.35.46", "resVersion": "1.35.46"},
        "server_ts": now,
        "secret_key": secret_key,
        "age_flag": 1,
        "is_agree_new_privacy_policy": True,
        "is_create_by_old_role": False,
        "show_privacy_policy": 0,
        "block_create_role_endtime": 0,
        "kid_verify_flag": False,
    }


def make_base_info(now: int, state=None) -> dict:
    """notify_base_info payload; reads nickname/image/power/furnace from state."""
    if state is not None:
        return live_state.base_info(state.data, now)
    return {
        "nickName": "Dave",
        "lv": 30,
        "exp": 123456,
        "uid": MOCK_UID,
        "power": live_state.POWER,
        "kid": live_state.WORLD_KID,
        "modify_name": False,
        "image": live_state.DEFAULT_IMAGE,
        "register_time": now - 86400,
        "fid": 1001,
        "login_day": 7,
        "total_offline_time": 3600,
        "stove_lv": 30,
        "power_map": {1: {"k": 1, "v": live_state.POWER}},
        "continuous_login_day": 3,
        "power_update_time": now,
        "today_online_time": 120,
        "init_kid": live_state.WORLD_KID,
        "init_kid_show": False,
    }


def make_user_alliance() -> dict:
    """Empty user_alliance profile (player is not in an alliance)."""
    return {
        "aid": 0,
        "first": True,
        "rank": 0,
        "invites": [],
        "applys": [],
        "donate": {"diamond_count": 0, "diamond_expired_time": 0, "resource_count": 0},
        "day_receive_time": 0,
        "week_receive_time": 0,
        "anonymity": False,
        "join_time": 0,
        "trap_time": 0,
        "fort_list": [],
        "auto_move_end": False,
        "diversion_permit": False,
    }


def make_hero(hero_id: int, now: int, lev: int = 30, star: int = 18) -> dict:
    """One owned hero (hero_config ids 50000..50073). star = star_lv (18 = 3 stars)."""
    skill_base = 500000 + (hero_id - 50000) * 10
    return {
        "id": hero_id,
        "lev": lev,
        "star": star,
        "skills": [{"id": skill_base, "lv": 1}, {"id": skill_base + 1, "lv": 1}],
        "recruit_ts": now - 86400,
        "hint": False,
        "elv": 0,
        "training_lev": 0,
    }


def make_heroes(now: int) -> list[dict]:
    # starter heroes: 50000 lumberjack, 50001 smith, 50002 blaster, 50003 hunter
    return [make_hero(hid, now) for hid in (50000, 50001, 50002, 50003)]


def make_guide_init(state=None) -> dict:
    """GuideCtrl.OnInitGuide payload.

    Natural-start accounts (data["natural_start"]) receive only the guide
    steps persisted on the server (empty on a fresh account), so the client's
    own GuideBTreeModule runs the real tutorial trees and syncs every step
    through req_guide_set_step (tools/guide.py).

    Legacy mid-game fixture: every guide from GConfig.GuideConfig is marked
    completed at its max step so the old city renders without the snow
    tutorial scene (kept for backwards compatibility with existing states).
    """
    if state is not None and state.data.get("natural_start"):
        import guide as guide_mod
        return guide_mod.init_push(state)
    path = ROOT / "tools" / "mock_guides.json"
    cfg = json.loads(path.read_text("utf-8"))
    return {"data": [{"id": int(gid), "step": int(step)} for gid, step in sorted(cfg.items(), key=lambda kv: int(kv[0]))]}


def make_shelter_info() -> dict:
    """notify_shelter_info: level-30 main village with the real building bids.

    The client builds one CityManager entity per entry in building_info
    (bids from buildinfo config + build<bid> config for the model name).
    With only the Furnace the city renders the furnace on an empty plot, so a
    realistic set of classic buildings is included.
    """
    furnace = {"bid": 301, "base": {"lv": 30, "status": 0, "furniture": []}, "qid": 0,
               "switch": 1, "overdrive": 0}
    info = {301: furnace}
    levels = {
        302: 30, 303: 30, 304: 30, 305: 30,  # sawmill, coal mine, ironworks, hunter cabin
        306: 10, 307: 10,                    # kitchen, infirmary
        308: 10, 309: 10, 310: 10, 311: 10, 312: 10, 313: 10, 314: 10, 315: 10,  # dorms
        316: 1, 318: 1, 319: 1, 320: 1,      # explorer cabin, heroes hall, law office, mailbox
        # 328 (Lighthouse) is intentionally omitted: with it in building_info the
        # client's city->world map transition hangs on the cloud screen after
        # req_world_kingdom_info (needs its own quest/bubble data we don't mock).
        326: 1, 327: 30, 329: 30, 330: 1, 331: 30, 332: 10,
        335: 1, 341: 1, 342: 1,
    }
    if os.environ.get("WOS_CITY_MODE", "full") == "furnace":
        levels = {}
    excl = os.environ.get("WOS_CITY_EXCLUDE", "")
    if excl:
        for b in excl.split(","):
            levels.pop(int(b), None)
    for bid, lv in levels.items():
        info[bid] = {"bid": bid, "base": {"lv": lv, "status": 0, "furniture": []}, "qid": 0}
    # Kitchen (306) must carry `foods` (CityCtrl.NotifyShelterInfo does
    # _foods = kitchen.foods; a missing array crashes CitySubsystem).
    if 306 in info:
        info[306]["foods"] = []
        info[306]["production_food_id"] = 0
    return {
        "building_info": [info[bid] for bid in sorted(info)],
        "city_map": 1,
    }


def maybe_soldier_pushes() -> list[tuple[str, dict]]:
    if os.environ.get("WOS_SOLDIER_INIT", "1") == "0":
        return []
    return [
        ("notify_soldier_init", {"formation": [], "soldier": [], "prefab": []}),
        ("notify_barrack_init", {"data": [], "first_infantry_train": False}),
    ]


def make_init_pushes(now: int, state=None) -> list[tuple[str, dict]]:
    """Login-time notifications generated from persistent GameState."""
    if state is None:
        from game_state import GameState
        state = GameState()
    live_state.ensure_seed(state)
    pets.ensure_state(state)
    pet_adventure.ensure_state(state, now)
    hero_train.ensure_state(state, now)
    arena_mod.ensure_state(state, now)
    hospital.ensure_state(state, now)
    vip.ensure_state(state, now)
    experts.ensure_state(state, now)
    travel.ensure_state(state, now)
    alliance_science.ensure_state(state, now)
    alliance_science.mark_login_init(state.data)
    radar.ensure_state(state, now)
    alliance_duel.ensure_state(state, now)
    alliance_showdown.ensure_state(state, now)
    homeland.ensure_state(state, now)
    supremacy.ensure_state(state, now)
    labyrinth.ensure_state(state, now)
    arsenal_league.ensure_state(state, now)
    arsenal_war.ensure_state(state, now)
    try:
        import heroes as _heroes_mod
        import hero_skills as _hero_skills_mod
        _heroes_mod.migrate_stars(state)
        _hero_skills_mod.ensure_state(state)
    except Exception as e:  # noqa: BLE001
        print("[hero migration] failed: %r" % (e,), flush=True)
    expert_quests_payload = travel_achievements.login_payload(state, now)
    data = state.data
    day = 86400
    zero = now - (now % day)
    natural = bool(data.get("natural_start"))
    open_ts = int(data.get("created") or data.get("new_player_seeded_ts") or now) if natural else now - 30 * day
    alliance_payload = {"player": live_state.user_alliance(data)}
    al = live_state.alliance_struct(data)
    if al:
        alliance_payload["alliance"] = al
    heroes = list(data.get("heroes", {}).values()) or make_heroes(now)
    cp = data.get("world", {}).get("city_point") or {"x": 512, "y": 512}
    adv = data.get("adventure", {})
    arena = data.get("arena", {})
    arena_base = arena.get("base") or make_arena_base(now)
    # Arena SLG: natural accounts get closed zeroed payload (arena_type=1)
    # until server day 64 (arena_slg open_limit [BattleFieldDay=11, 64]);
    # after that the persisted active base with the natural mode:
    # arena_type=4 / cross_groupid=1 (cross-server SLG) when the client's
    # IsOpenCrossArena condition is met (always with open_time=30 at day 64),
    # otherwise 3/0 local SLG.  Before day 64 the regular explore arena owns
    # notify_arena_init: arena_type=1/0 local explore until the client
    # IsOpenCrossArena() calendar opens, then arena_type=2/cross_groupid=1
    # cross-server explore (same formula; see arena.current_explore_mode).
    # notify_arena_init carries the active mode so ArenaCtrl.UpdateArenaTypeInfo
    # activates the correct arena UI in the client.  Legacy fixtures keep the
    # previous always-open payload (3/0) and notify_arena_init 1/0 unchanged.
    if natural:
        _arena_slg_payload = arena_slg.init_payload(data, now, state)
        _arena_payload = arena_mod.init_payload(data, now, state)
        if arena_slg.natural_unlocked(data, now):
            _arena_init_payload = {
                "base": _arena_payload["base"],
                "cross_groupid": int(_arena_slg_payload.get("cross_groupid", 0)),
                "arena_type": int(_arena_slg_payload.get("arena_type", 1)),
            }
        else:
            _arena_init_payload = {
                "base": _arena_payload["base"],
                "cross_groupid": int(_arena_payload.get("cross_groupid", 0)),
                "arena_type": int(_arena_payload.get("arena_type", 1)),
            }
    else:
        _arena_slg_payload = {
            "base": make_arena_slg_base(now),
            "cross_groupid": 0,
            "arena_type": 3,
        }
        _arena_init_payload = {
            "base": arena_base,
            "cross_groupid": 0,
            "arena_type": 1,
        }
    # Daybreak Island unlock (Furnace 19) + Garden Guide / 7-day Home Sign
    # init pushes are sent only when the island is unlocked.
    garden_pushes = []
    try:
        homeland.maybe_unlock(state, now)
        if (state.data.get("homeland") or {}).get("unlocked"):
            _gi = homeland.home_guide_info(state, now)
            _si = homeland.home_sign_info(state, now)
            if _gi:
                garden_pushes.append(("notify_home_guide_info", _gi))
            if _si:
                garden_pushes.append(("notify_home_sign_info", _si))
    except Exception as _e:  # noqa: BLE001
        print("[garden init] failed: %r" % (_e,), flush=True)
        garden_pushes = []
    # Early Snowstorm guide (natural accounts only): once wave 1/2 has started
    # (or finished), login reports the active/completed state to SnowGuideCtrl.
    snow_pushes = []
    try:
        _sp = snow_guide.init_payload(state, now)
        if _sp:
            snow_pushes.append(("notify_snow_guide_info", _sp))
    except Exception as _e:  # noqa: BLE001
        print("[snow guide init] failed: %r" % (_e,), flush=True)
        snow_pushes = []
    # Module unlock protocol: notify_unlock_module_info only once the account
    # has at least one persisted unlock (fresh natural init stays 56 pushes).
    unlock_pushes = []
    try:
        _up = unlock_module.init_payload(data)
        if _up:
            unlock_pushes.append(("notify_unlock_module_info", _up))
    except Exception as _e:  # noqa: BLE001
        print("[unlock module init] failed: %r" % (_e,), flush=True)
        unlock_pushes = []
    # Crystal sciences (Firecrystal/Spar + Refine): notify_<...>_all_research
    # pushes are added only for trees that have persisted state, so a fresh
    # natural account init stays at 56 pushes.
    crystal_pushes = []
    try:
        crystal_pushes = refine_science.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[crystal science init] failed: %r" % (_e,), flush=True)
        crystal_pushes = []
    # Spar Laboratory activity: notify_spar_laboratory_activity only while a
    # phase is active (crystal era, server day >= 155); fresh accounts stay 56.
    lab_pushes = []
    try:
        lab_pushes = spar_laboratory.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[spar laboratory init] failed: %r" % (_e,), flush=True)
        lab_pushes = []
    # FireCrystalLeak (Flame and Fangs) event: notify_spar_leak_info while a
    # weekly cycle is in preview/active/redeem (day 155+; fresh accounts 56).
    leak_pushes = []
    try:
        leak_pushes = fire_crystal_leak.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[fire crystal leak init] failed: %r" % (_e,), flush=True)
        leak_pushes = []
    # Firecrystal Science Week tasks: notify_firecrystal_quests once the natural
    # account has War Academy 337 lv >= 1 (fresh / locked accounts stay at 56).
    fcweek_pushes = []
    try:
        fcweek_pushes = firecrystal_week.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[firecrystal week init] failed: %r" % (_e,), flush=True)
        fcweek_pushes = []
    # Polar Expedition (Journey of Light, activity 2937001): notify info while
    # the estimated 6-day run is open (server days 7..12 in a 60-day cycle).
    polar_pushes = []
    try:
        polar_pushes = polar_expedition.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[polar expedition init] failed: %r" % (_e,), flush=True)
        polar_pushes = []
    # Tundra Trade Route / Truck Escort (2426001): notify_truck_escort_info while
    # the estimated weekly cycle is open and the activity is open (furnace >= 6).
    truck_pushes = []
    try:
        truck_pushes = truck_escort.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[truck escort init] failed: %r" % (_e,), flush=True)
        truck_pushes = []
    # Alliance Mobilization (2300001): notify_mobilization_init while the
    # natural account has Furnace >= 10 and a real alliance (read-only).
    mob_pushes = []
    try:
        mob_pushes = mobilization.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[mobilization init] failed: %r" % (_e,), flush=True)
        mob_pushes = []
    # Brawl War / Wild Brawl (2438001): notify_brawl_war_init + player_init
    # while natural + Furnace >= 25 + Hero Gen >= 3 and the estimated weekly
    # cycle is in Fight/Show stage (fresh/locked accounts stay unchanged).
    brawl_pushes = []
    try:
        brawl_pushes = brawl_war.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[brawl_war init] failed: %r" % (_e,), flush=True)
        brawl_pushes = []
    # Mia's Fortune / Divination Room (2703001): notify_fortune_card_init
    # while natural + Furnace >= 6 and the estimated Saturday-Monday 48h
    # window is open (fresh Furnace-1 accounts stay at the 56-push baseline).
    fortune_pushes = []
    try:
        fortune_pushes = fortune_card.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[fortune_card init] failed: %r" % (_e,), flush=True)
        fortune_pushes = []
    # Infinite Box (2510001): read-only notify_infinite_box_info while natural
    # + the estimated 28-day cycle 48h window (server days 3-4 of each cycle)
    # + a matching condition row; fresh day-1 accounts stay at 56 pushes.
    infinite_box_pushes = []
    try:
        infinite_box_pushes = infinite_box.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[infinite_box init] failed: %r" % (_e,), flush=True)
        infinite_box_pushes = []
    # Lost Treasurebox / FiveDaysRecharge (activity type 2706, prefab
    # 2706001/2706002): read-only notify_lost_treasure_info while natural +
    # the estimated 28-day cycle 7-day window (fresh day-1 stays at 56 pushes).
    ltb_pushes = []
    try:
        ltb_pushes = lost_treasurebox.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[lost_treasurebox init] failed: %r" % (_e,), flush=True)
        ltb_pushes = []
    # Balloon / Dead Shot (activity 2965001, permanent type 2965): read-only
    # notify_balloon_data for eligible natural accounts (Furnace >= 7 official;
    # server day >= 8 estimated).  Fresh Furnace-1 / day-1 accounts stay at the
    # 56-push baseline; eligible accounts get +1 push because the activity has
    # no client fetch request and stays hidden until BalloonData is init'd.
    balloon_pushes = []
    try:
        balloon_pushes = balloon.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[balloon init] failed: %r" % (_e,), flush=True)
        balloon_pushes = []
    # Souvenir / Birthday Card: read-only notify_souvenir_info only when the
    # natural account owns a souvenir card (630001..630020) or has persisted
    # souvenir records; fresh accounts stay at the 56-push baseline.
    souvenir_pushes = []
    try:
        souvenir_pushes = souvenir.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[souvenir init] failed: %r" % (_e,), flush=True)
        souvenir_pushes = []
    # Duck Market / Wander Theater (activity 2953001): read-only
    # notify_duck_market_act_info for eligible accounts during the estimated
    # 6-day window (server days 9..14 of each 28-day cycle; Furnace >= 6).
    duck_market_pushes = []
    try:
        duck_market_pushes = duck_market.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[duck_market init] failed: %r" % (_e,), flush=True)
        duck_market_pushes = []
    # Frosty Fortune / Hunt Treasure (activity 2415001): read-only
    # notify_icebound_amazing_info for eligible accounts during the estimated
    # 7-day window (server days 16..22 of each 28-day cycle; Furnace >= 6).
    icebound_pushes = []
    try:
        icebound_pushes = icebound_amazing.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[icebound_amazing init] failed: %r" % (_e,), flush=True)
        icebound_pushes = []
    # Frozen Soil Pass / Treasure Hunt Drill (activity 2416001): read-only
    # notify_frozen_soil_info for eligible accounts during the paired 7-day
    # Frosty Fortune window (server days 16..22; Furnace >= 6).
    frozen_soil_pushes = []
    try:
        frozen_soil_pushes = frozen_soil.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[frozen_soil init] failed: %r" % (_e,), flush=True)
        frozen_soil_pushes = []
    # FrozenExchange / Emporium of Enigma (activity 2702003): read-only
    # notify_value_exchange_init during the 8-day shop window (server days
    # 16..23, one extra day after the pass ends at day 24 00:00).
    frozen_exchange_pushes = []
    try:
        frozen_exchange_pushes = frozen_exchange.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[frozen_exchange init] failed: %r" % (_e,), flush=True)
        frozen_exchange_pushes = []
    # Curious Shop (activity 2702009, Duck Market coin shop): read-only
    # notify_value_exchange_init during the estimated 7-day window (server
    # days 9..15 of each 28-day cycle; Furnace >= 6 + day >= 8).
    curious_shop_pushes = []
    try:
        curious_shop_pushes = curious_shop.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[curious_shop init] failed: %r" % (_e,), flush=True)
        curious_shop_pushes = []
    # Target Integral / Development events (activity_type 2400, 2-day slots):
    # read-only notify_target_integral_info while a natural 2-day slot is
    # active (always active from server day 1; fresh day-1 account gets one
    # notify_target_integral_info in the login init batch).
    target_integral_pushes = []
    try:
        target_integral_pushes = target_integral.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[target_integral init] failed: %r" % (_e,), flush=True)
        target_integral_pushes = []
    # Thanksgiving Seven Days / CommonSevenDays sign-in (activity_type 2905):
    # read-only notify_thanksgiving_sign_info during the estimated 7-day
    # window (cycle days 2..8 of each 28-day cycle; fresh day-1 accounts stay
    # at the day-1 baseline without a sign-in push).
    thanksgiving_sign_pushes = []
    try:
        thanksgiving_sign_pushes = thanksgiving_sign.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[thanksgiving_sign init] failed: %r" % (_e,), flush=True)
        thanksgiving_sign_pushes = []
    # Festival Turntable (activity_type 2951, variants 2951001..2951008):
    # read-only notify_festival_turntable_info during the estimated 6-day
    # window (server days 23..28 of each 28-day cycle; day-1 stays baseline).
    festival_turntable_pushes = []
    try:
        festival_turntable_pushes = festival_turntable.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[festival_turntable init] failed: %r" % (_e,), flush=True)
        festival_turntable_pushes = []
    # Pitch Pot / Pot of Fortune (activity_type 2436, 2436001/2436003):
    # read-only notify_pitch_pot_info + notify_pitch_pot_task_info during the
    # estimated 7-day window (server days 22..28 of each 28-day cycle).
    pitch_pot_pushes = []
    try:
        pitch_pot_pushes = pitch_pot.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[pitch_pot init] failed: %r" % (_e,), flush=True)
        pitch_pot_pushes = []
    # Slot Matrix (activity_type 2966, 2966002/2966004):
    # read-only notify_slot_matrix_info during the estimated 7-day window
    # (server cycle days 8..14; day-1..7 accounts stay on baseline).
    slot_matrix_pushes = []
    try:
        slot_matrix_pushes = slot_matrix.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[slot_matrix init] failed: %r" % (_e,), flush=True)
        slot_matrix_pushes = []
    # Magic Potion / Slush Station (activity_type 2439, 2439001):
    # read-only notify_magic_potion_init during the estimated 3-day running
    # window (cycle days 12..14, Furnace >= 7).
    magic_potion_pushes = []
    try:
        magic_potion_pushes = magic_potion.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[magic_potion init] failed: %r" % (_e,), flush=True)
        magic_potion_pushes = []
    # Three Tiles / Christmas & Marvelous Fantasia (activity_type 2911,
    # 2911001..2911003): read-only notify_three_tiles_info in the estimated
    # 3-day window (cycle days 18..20, variant cycle_index % 3).
    three_tiles_pushes = []
    try:
        three_tiles_pushes = three_tiles.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[three_tiles init] failed: %r" % (_e,), flush=True)
        three_tiles_pushes = []
    # Matching Pairs / Snap Spree (activity 2957002, type 2957) and the
    # paired Sweet Dreams Shop ValueExchange (2702015): read-only
    # notify_matching_pairs_info + notify_value_exchange_init during the
    # estimated 28-day cycle window (event cycle days 19..25 + 600s grace,
    # shop days 19..26).
    matching_pairs_pushes = []
    try:
        matching_pairs_pushes = matching_pairs.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[matching_pairs init] failed: %r" % (_e,), flush=True)
        matching_pairs_pushes = []
    # Harvest Festival: Thanksgiving Cooking (2907001..2907004) +
    # Feast Preparation (2906001..2906004); read-only info pushes during the
    # estimated 28-day cycle window (cycle days 20..28; offset 19).
    feast_prep_pushes = []
    try:
        feast_prep_pushes = feast_prep.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[feast_prep init] failed: %r" % (_e,), flush=True)
        feast_prep_pushes = []
    # Find Goods / FindingGame (2967001 main + 2968001 team + 2904008 pass):
    # read-only act info + common pushes during the estimated 28-day cycle
    # window (cycle days 25..27 + 600 s grace; offset 24).
    find_goods_pushes = []
    try:
        find_goods_pushes = find_goods.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[find_goods init] failed: %r" % (_e,), flush=True)
        find_goods_pushes = []
    # Gourmet Rally / Thanksgiving BP (2909001): read-only info during the
    # estimated 7-day window aligned with Harvest Festival (cycle days 20..26)
    thanksgiving_bp_pushes = []
    try:
        thanksgiving_bp_pushes = thanksgiving_bp.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[thanksgiving_bp init] failed: %r" % (_e,), flush=True)
        thanksgiving_bp_pushes = []
    # Sign-in & Earn It / Epic-7 Pass (activity 3): read-only notify during the
    # estimated 14-day window (28-day cycle, cycle days 1..14).
    fourteen_sign_pushes = []
    try:
        fourteen_sign_pushes = fourteen_sign.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[fourteen_sign init] failed: %r" % (_e,), flush=True)
        fourteen_sign_pushes = []
    # Home & Beyond / Epic Pass (TwentyoneSign, activity 14): read-only notify
    # during the estimated one-shot window (server-open day 8 + 30 days,
    # Furnace 6 unlock).
    twentyone_sign_pushes = []
    try:
        twentyone_sign_pushes = twentyone_sign.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[twentyone_sign init] failed: %r" % (_e,), flush=True)
        twentyone_sign_pushes = []
    # Thanksgiving Feast / Alliance Feast (activity_type 2908, 2908001..4):
    # read-only notify_thanksgiving_feast_init during the estimated 28-day cycle
    # window (offset 25: cycle day 26 00:00 -> day 28 06:00 UTC).
    thanksgiving_feast_pushes = []
    try:
        thanksgiving_feast_pushes = thanksgiving_feast.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[thanksgiving_feast init] failed: %r" % (_e,), flush=True)
        thanksgiving_feast_pushes = []
    # Vision of Dawn / Daily Task Activity (2414001 early / 2414002 FC age):
    # read-only notify_daily_task_activity_info during the estimated 3-day
    # window (server days 2..4 of each 28-day cycle; fresh day-1 accounts stay
    # at the 56-push baseline).
    daily_activity_pushes = []
    try:
        daily_activity_pushes = daily_activity.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[daily_activity init] failed: %r" % (_e,), flush=True)
        daily_activity_pushes = []
    # Tundra Album / Puzzle: read-only full snapshot for natural accounts
    # that reached Furnace 10 + server day 10 + battlefield day 10.
    puzzle_pushes = []
    try:
        puzzle_pushes = puzzle.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[puzzle init] failed: %r" % (_e,), flush=True)
        puzzle_pushes = []
    # Fortress / Fort War (PivotFight): notify_fortwar_activity_init only for
    # natural accounts with a qualifying real alliance (level >= 4); fresh
    # Furnace-1 accounts stay at the 56-push baseline.
    fort_pushes = []
    try:
        fort_pushes = fort_war.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[fort_war init] failed: %r" % (_e,), flush=True)
        fort_pushes = []
    # Triangle War / Strongest Kingdom (activity 2920001): alliance activity
    # info is pushed at login only for natural accounts with a real alliance.
    triangle_pushes = []
    try:
        triangle_pushes = triangle_war.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[triangle_war init] failed: %r" % (_e,), flush=True)
        triangle_pushes = []
    # Frostfire Mine / Frostfire War (MineWar, activity 2417001): login push
    # only for natural accounts with Furnace >= 16 on an event day (fresh
    # Furnace-1 accounts stay at the 56-push baseline).
    frostfire_pushes = []
    try:
        frostfire_pushes = frostfire_war.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[frostfire_war init] failed: %r" % (_e,), flush=True)
        frostfire_pushes = []
    # SLG 3 League (2980001): init push only for natural accounts Furnace >= 30
    # (fresh Furnace-1 accounts keep the 56-push baseline).
    slg3_pushes = []
    try:
        slg3_pushes = slg3_league.init_pushes(state, now)
    except Exception as _e:  # noqa: BLE001
        print("[slg3_league init] failed: %r" % (_e,), flush=True)
        slg3_pushes = []
    try:
        _showdown_payloads = alliance_showdown.init_payloads(data, now)
    except Exception as _e:  # noqa: BLE001
        print("[showdown init] failed: %r" % (_e,), flush=True)
        _sd = data.get("alliance_showdown") or {}
        _showdown_payloads = {
            "kingdom": alliance_showdown.kingdom_activity_payload(_sd),
            "global": alliance_showdown.activity_payload(_sd, now),
            "grade": {"grade": int(_sd.get("stars") or 0),
                      "max_grade": int(_sd.get("max_stars") or 100)}}
    pushes = [
        # Guides MUST be the first init push: CityScene.InitManager (and
        # CityManager.OnCheckMistBubble) check GuideCtrl:CheckGuideStep(
        # DoSnowThaw, 2) as soon as SurvivorSubsystem is ready (shelter +
        # survivor + law + schedule pushes).  When guide_init arrived after
        # those, the city initialized with the snow/mist tutorial state and
        # replayed the DoSnowThaw ("snow melts") cutscene on every login.
        ("notify_guide_init", make_guide_init(state)),
        ("notify_base_info", make_base_info(now, state)),
        # PlayerCtrl:UpdateData (base_info) does not broadcast
        # NOTIFY_PLAYER_POWER_UPDATE, so the HUD power label only refreshes on
        # this push (otherwise it keeps its value from the previous session).
        ("notify_player_power_update", live_state.power_update(data, now)),
        ("notify_game_init", {
            "project_start_ts": open_ts,
            "servertime": now,
            "utc_offset": 0,
            "open_time": open_ts,
            "zero_time": zero,
            "logout_ts": now - 3600 if not natural else 0,
        }),
        ("notify_reward_info", online_reward.init_push_payload(data, now)),
        ("notify_sevensign_info", seven_sign.push_payload(data, now)),
        *snow_pushes,
        *unlock_pushes,
        ("notify_alliance_init", alliance_payload),
        ("notify_recover_resource_init", {"data": alliance_science.recover_list(data)
                                          + three_tiles.recover_init_list(data)}),
        ("notify_alliance_science_init", alliance_science.science_init_push(data, now)),
        ("notify_alliance_help_init", {"alliance_help": alliance_science.help_state_push(data)}),
        ("notify_alliance_building_simple_info", alliance_buildings.init_push(data, now)),
        ("notify_intelligence_info", radar.init_push(data, now)),
        ("notify_alliance_duel_info", alliance_duel.info_payload(state, now)),
        ("notify_alliance_duel_base_info", alliance_duel.base_info_payload(state)),
        ("notify_alliance_showdown_activity", {"activity": _showdown_payloads["kingdom"]}),
        ("notify_alliance_showdown_global_activity", {"activity": _showdown_payloads["global"]}),
        ("notify_relic_adventure_info", {"info": labyrinth.info_payload(state, now)}),
        ("notify_homeland_info", {"homeland_info": homeland.full_info_payload(state, now)}),
        *garden_pushes,
        ("notify_alliance_showdown_grade", _showdown_payloads["grade"]),
        ("notify_shelter_info", live_state.shelter_info(data)),
        ("notify_stove_info", {
            "switch": int(data.get("stove", {}).get("switch", 1)),
            "overdrive": int(data.get("stove", {}).get("overdrive", 0)),
        }),
        ("notify_world_player_init", {
            "city_point": cp,
            "march_info": [],
            "mass_master_marchs": [],
            "kingdom_count": 1,
            "world_extra_march": {"value": 0},
            "is_respawned": False,
            "war_ban_endtime": 0,
            "jump_kid": live_state.WORLD_KID,
            "last_jump_time": 0,
            "jump_free_count": 0,
            "free_reset_season": 0,
            "atk_share_cd": 0,
        }),
        ("notify_fog_data", features_live.fog_data_push()),
        ("notify_adventure_pve_info", {
            "adventure_pve_info": {
                "pass_checkpoint": int(adv.get("pass_checkpoint", 0)),
                "hang_start_time": int(adv.get("hang_start_time", 0)),
            },
        }),
        ("notify_hero_init", {"data": heroes}),
        ("notify_all_research", research.push_payload(data)),
        *crystal_pushes,
        *lab_pushes,
        *leak_pushes,
        *fcweek_pushes,
        *polar_pushes,
        *truck_pushes,
        *mob_pushes,
        *brawl_pushes,
        *fortune_pushes,
        *infinite_box_pushes,
        *ltb_pushes,
        *balloon_pushes,
        *souvenir_pushes,
        *duck_market_pushes,
        *icebound_pushes,
        *frozen_soil_pushes,
        *frozen_exchange_pushes,
        *curious_shop_pushes,
        *target_integral_pushes,
        *thanksgiving_sign_pushes,
        *festival_turntable_pushes,
        *pitch_pot_pushes,
        *slot_matrix_pushes,
        *magic_potion_pushes,
        *three_tiles_pushes,
        *matching_pairs_pushes,
        *feast_prep_pushes,
        *find_goods_pushes,
        *thanksgiving_bp_pushes,
        *fourteen_sign_pushes,
        *twentyone_sign_pushes,
        *thanksgiving_feast_pushes,
        *daily_activity_pushes,
        *puzzle_pushes,
        *fort_pushes,
        *triangle_pushes,
        *frostfire_pushes,
        *slg3_pushes,
        ("notify_dailyquests", daily.push_payload(data)),
        ("notify_pet_info", pets.pet_info_push(data)),
        ("notify_pet_ex_info", pets.pet_ex_push(data)),
        ("notify_pet_adventure_info", pet_adventure.push_payload(data)),
        ("notify_lords_equipment_info", live_state.lords_equipment_push(data)),
        ("notify_equipment_info", hero_gear.equipment_info_push(data)),
        ("notify_opinion_info", live_state.opinion_push(data)),
        ("notify_hero_training_init", hero_train.init_push(data, now)),
        ("notify_hero_search_data", features_live.hero_search_push(data, now)),
        ("notify_spar_info", spar_purify.push_payload(data, now)),
        ("notify_hospital_init", hospital.push_payload(data)),
        ("notify_vip_info", vip.vip_push(data)),
        ("notify_expert_info", experts.init_push(data)),
        ("notify_expert_quests", expert_quests_payload),
        ("notify_travel_info", travel.push_payload(data, now)),
        *travel.login_pushes(data),
        ("notify_backpack_init", {"data": live_state.backpack_list(data)}),
        ("notify_resource_init", {"data": live_state.resource_list(data)}),
        # NOTE: notify_produced_resource_init is disabled by default
        # (WOS_PRODUCED_INIT=1 re-enables it).  Field test on the real client
        # showed that BackpackCtrl.OnProducedResourceInit stores
        # produced_resource.count into its resDatas table (the same table the
        # HUD reads) - with our payload the HUD coal tile dropped to 0.  City
        # production is therefore credited into `resources` and synced with the
        # standard notify_resource_init / notify_resource_update pushes.
        *([] if os.environ.get("WOS_PRODUCED_INIT", "0") != "1" else [
            ("notify_produced_resource_init", {"data": live_state.produced_resource_list(data)}),
        ]),
        ("notify_survivor_info", live_state.survivors_push(data)),
        ("notify_schedule_update", {
            "qtime_id": 1, "start_time": now, "server_time": now,
        }),
        ("notify_law_info", {
            "law_info": {
                "law_time_info": [], "law_clear_cd_times": [],
                "last_clear_cd_time": 0,
            },
        }),
        ("notify_queue_info", {"queue_map": live_state.queue_list(data)}),
        ("notify_like_init", {"id_arr": [], "selected_map": []}),
        ("notify_chat_init", {
            "endpoint": "wss://192.0.2.1:13322",
            "endpoint_2_7_0": "wss://192.0.2.1:13322", "pid": 0, "token": "",
            "blocklist": [], "kingdom_rid": MOCK_SERVER_ID, "alliance_rid": live_state.MOCK_AID,
            "broadcast_local_kin_gid": 0, "cross_capital_war_rid": 0,
            "expression_map": [], "temporary_blocklist": [], "reddot_ts": 0,
            "broadcast_ts": 0, "p2p_his_del": [],
        }),
    ]
    if os.environ.get("WOS_SOLDIER_INIT", "1") != "0":
        pushes += [
            ("notify_soldier_init", live_state.soldier_push(data)),
            ("notify_barrack_init", live_state.barrack_push(data)),
        ]
    pushes += [
        # NOTE: notify_world_mapobjs is intentionally NOT pushed at init:
        # the client keys it by WorldMapCtrl's request session (uv1/uv2), and a
        # bogus session (0) makes WorldAllianceRangeMgr:SetTerritoryData call
        # math.floor(nil) every frame.  The push is sent right after each
        # req_world_map_info with the echoed body session instead.
        ("notify_arena_init", _arena_init_payload),
        ("notify_arena_slg_init", _arena_slg_payload),
        ("notify_capital_war_init", live_state.capital_init_push(data, now)),
        ("notify_world_boss_info", {
            "info": {
                "id": 1, "start_ts": now - 3600, "end_ts": now + 86400,
                "serial_no": 1, "stage": 1, "atk_num": 0, "quests": [],
                "finishs": [], "group": 1, "atk_max_points": 0,
            },
        }),
        ("notify_world_alliance_fort_info", {"info": [], "is_full": True}),
    ]
    _lab_recs = labyrinth.winning_records_payload(state)
    if _lab_recs:
        pushes.append(("notify_relic_adventure_winning_records", {"id": labyrinth.ACTIVITY_ID, "records": _lab_recs}))
    return pushes


_HERO_BATTLE_SKILLS = None


def _hero_battle_skills(hid: int) -> list[int]:
    """Valid battle_skill ids for a hero (normal skill lv1 = s*100+1,
    other skills lv5 = s*100+5). Falls back to the default attack skill."""
    global _HERO_BATTLE_SKILLS
    if _HERO_BATTLE_SKILLS is None:
        try:
            import json as _json
            p = ROOT / "tools" / "hero_skills.json"
            _HERO_BATTLE_SKILLS = _json.loads(p.read_text("utf-8")) if p.exists() else {}
        except Exception:  # noqa: BLE001
            _HERO_BATTLE_SKILLS = {}
    sids = _HERO_BATTLE_SKILLS.get(str(hid)) or []
    out = []
    normal = 500000 + (hid - 50000) * 10
    for s in sids[:4]:
        s = int(s)
        if s == normal:
            out.append(s * 100 + 1)
        else:
            out.append(s * 100 + 5)
    if not out:
        out = [normal * 100 + 1]
    return out


def make_battle_data(seed: int = 123456, version: int = 1, battle_type: int = 2,
                     me_win: bool = True, me_heroes=None, enemy_heroes=None) -> dict:
    """battle_troops_info with valid battle_unit ids (hero 50000..50073,
    soldiers 12001 infantry / 12002 lancer / 12003 marksman) and valid
    battle_skill ids; battle_type 2 = Arena, 1 = Adventure."""
    me_heroes = [int(h) for h in (me_heroes or [50000, 50001, 50002]) if int(h or 0) >= 50000] or [50000, 50001, 50002]
    enemy_heroes = [int(h) for h in (enemy_heroes or [50010, 50011, 50012]) if int(h or 0) >= 50000] or [50010, 50011, 50012]
    soldier_ids = [12001, 12002, 12003]
    soldier_skill = {12001: 100001, 12002: 200001, 12003: 300001}

    def hero(hid: int, strong: bool) -> dict:
        return {"cid": int(hid),
                "atk": 6200 if strong else 2600, "def": 3800 if strong else 1800,
                "hp": 82000 if strong else 26000,
                "atksp": 100, "movesp": 100,
                "skills": _hero_battle_skills(hid)}

    def soldier(cid: int, num: int, strong: bool) -> dict:
        return {"cid": int(cid), "num": int(num),
                "atk": 1800 if strong else 700, "def": 900 if strong else 400,
                "hp": 12000 if strong else 4200,
                "atksp": 100, "movesp": 100,
                "skills": [soldier_skill.get(int(cid), 100001)]}

    me_pos, enemy_pos = {}, {}
    for i, hid in enumerate(me_heroes[:5]):
        sid = soldier_ids[i % 3]
        me_pos[i + 1] = {"pid": i + 1, "unin_troops": {
            "hero": hero(hid, me_win), "soldier": soldier(sid, 2, me_win)}}
    for i, hid in enumerate(enemy_heroes[:5]):
        sid = soldier_ids[i % 3]
        enemy_pos[i + 1] = {"pid": i + 1, "unin_troops": {
            "hero": hero(hid, not me_win), "soldier": soldier(sid, 2, not me_win)}}
    return {
        "seed": int(seed), "limit_time": 60, "battle_type": int(battle_type),
        "me": me_pos, "enemy": enemy_pos,
        "id": 700001 + (int(seed) % 1000), "version": int(version),
    }


def make_arena_base(now: int) -> dict:
    return {
        "hero_array": [1001, 1002, 1003],
        "free_times_use": 1,
        "buy_times": 0,
        "left_times": 4,
        "last_reset_ts": now,
        "challenge_hero": [1001, 1002, 1003],
        "read_report_id": 681001,
        "refresh_opponent_times": 5,
        "refresh_opponent_ts": now,
        "daily_reward": False,
    }


def make_arena_report(report_id: int, win: bool, atk_id: int, def_id: int, now: int) -> dict:
    return {
        "id": report_id,
        "atk_id": atk_id,
        "atk_score_origin": 1500,
        "atk_score_new": 1520 if win else 1480,
        "def_type": 0,
        "def_id": def_id,
        "def_score_origin": 1500,
        "def_score_new": 1480 if win else 1520,
        "win": win,
        "revenged": False,
        "atk_attack_power": 30123456,
        "atk_defence_power": 28765432,
        "def_defence_power": 28765432,
        "time": now,
        "is_slg": False,
    }


WORLD_CENTER = (512, 512)


def make_arena_slg_base(now: int) -> dict:
    return {
        "free_times_use": 0,
        "buy_times": 0,
        "left_times": 5,
        "last_reset_ts": now,
        "read_report_id": 0,
        "refresh_opponent_times": 0,
        "refresh_opponent_ts": now,
        "daily_reward": False,
    }


# world_map_fixed_obj (config): id -> (type, x, y).  The state capital is
# fixed object 1 (type 20) at (597,597); major forts are ids 2-5 (type 21),
# middle forts ids 6-17 (type 22), towers 18-21 (type 24), minor forts
# 22-95 (fixed-object entries without "type"; world_map_stronghold ids).
WORLD_FIXED_OBJS = {
    1: (20, 597, 597),
    2: (21, 597, 800), 3: (21, 400, 597), 4: (21, 597, 400), 5: (21, 800, 597),
    6: (22, 237, 828), 7: (22, 237, 606), 8: (22, 237, 348), 9: (22, 366, 237),
    10: (22, 588, 237), 11: (22, 846, 237), 12: (22, 957, 348), 13: (22, 957, 606),
    14: (22, 957, 828), 15: (22, 846, 957), 16: (22, 606, 957), 17: (22, 366, 957),
    18: (24, 594, 594), 19: (24, 594, 604), 20: (24, 604, 594), 21: (24, 604, 604),
    22: (23, 588, 327), 23: (23, 816, 717), 24: (23, 387, 717), 25: (23, 387, 486),
    26: (23, 816, 486), 27: (23, 588, 867), 28: (23, 486, 867), 29: (23, 327, 567),
    30: (23, 768, 327),
}

# world_map_resource ids: 1250<res><level>; res 1=meat(102) 2=wood(103)
# 3=coal(104) 4=iron(105), level 1..9.
WORLD_RESOURCES = [
    (1250101, 518, 514), (1250201, 505, 516), (1250301, 516, 504), (1250401, 508, 508),
    (1250105, 524, 508), (1250204, 498, 514), (1250304, 522, 521), (1250405, 501, 505),
    (1250109, 529, 517), (1250209, 495, 509),
]

# world_map_monster (config) ids 7100001..7100030, type=1 (wild beasts):
# level 1..29 + 7100030 (lvl 0).  Placed around the city; the client resolves
# the beast prefab/avatar from world_map_monster[id] (npc_model / head).
WORLD_MONSTERS = [
    (7100001, 517, 509), (7100002, 506, 517), (7100003, 520, 516),
    (7100005, 504, 506), (7100009, 523, 504), (7100013, 500, 520),
    (7100021, 528, 522), (7100026, 496, 498), (7100030, 531, 499),
]


def make_world_map_objs(kid: int = None, now: int | None = None, state=None) -> list[dict]:
    """World-map objects around the player's city (512,512), using real
    client config ids so the client can resolve prefabs/icons.

    ``kid`` is the client's 1-based kingdom index (live_state.WORLD_KID = 1 for
    a single-kingdom state); the world scene keys every map object/march data
    manager by that value (GetReqMapRange args.kid / click picking).

    world_mapobj { point, type, id, <type-specific payload> }:
      type 1 city, 2 resource node (world_map_resource id), 3 wild beast
      (world_map_monster id), 20 state capital, 21/22/23 forts, 24 tower,
      101 icefield hunter boss, 105 world boss.
    """
    if kid is None:
        kid = live_state.WORLD_KID
    if now is None:
        now = int(time.time())
    cx, cy = WORLD_CENTER
    if state is not None:
        cp = (state.data.get("world") or {}).get("city_point") or {}
        try:
            cx, cy = int(cp.get("x", cx)), int(cp.get("y", cy))
        except (TypeError, ValueError):
            pass
    objs: list[dict] = []

    def add(x: int, y: int, otype: int, oid: int, key: str, payload: dict):
        objs.append({"point": {"x": x, "y": y}, "type": otype, "id": oid, key: payload})

    # player's own city (level follows the furnace building 301)
    city_lv = 30
    if state is not None:
        try:
            city_lv = int(((state.data.get("buildings") or {}).get("301") or {}).get("lv", 30) or 30)
        except (TypeError, ValueError):
            city_lv = 30
    add(cx, cy, 1, 1, "map_city", {
        "uid": MOCK_UID, "lv": city_lv, "nickName": "Dave", "aid": 0, "abbr": "MOCK", "kid": kid,
    })

    # random bot cities (state.world.bot_cities) for attack testing
    bots = ((state.data.get("world") or {}).get("bot_cities") if state is not None else None) or []
    for bi, bot in enumerate(bots):
        try:
            bx, by = int(bot["x"]), int(bot["y"])
            buid = int(bot.get("uid") or (200300000 + bi))
        except Exception:  # noqa: BLE001
            continue
        add(bx, by, 1, 1000 + bi, "map_city", {
            "uid": buid, "lv": int(bot.get("lv") or bot.get("furnace_lv") or 70),
            "nickName": str(bot.get("nick") or bot.get("nickName") or ("Chief%d" % (bi + 1))),
            "aid": int(bot.get("aid") or (30000 + bi)),
            "abbr": str(bot.get("abbr") or ("BOT%d" % (bi + 1))), "kid": kid,
            "office": int(bot.get("office") or 0),
        })

    # resource nodes (gather points) with real world_map_resource ids
    for i, (rid, x, y) in enumerate(WORLD_RESOURCES, start=1):
        add(x, y, 2, 2000 + i, "map_resource", {
            "id": rid, "uid": 0, "aid": 0, "march_id": 0, "kid": kid,
        })

    # wild beasts / monsters (real world_map_monster ids: north wolf, snow
    # leopard, white bear, mammoth ... resolved by the client from config)
    for i, (mid, x, y) in enumerate(WORLD_MONSTERS, start=1):
        add(x, y, 3, 3000 + i, "map_monster", {
            "id": mid, "atk_point": {"x": x, "y": y}, "win": False, "time": 0,
        })

    # fixed strongholds: state capital (id 1), major/middle/minor forts, towers
    for oid, (otype, x, y) in sorted(WORLD_FIXED_OBJS.items()):
        if otype == 20:
            cw = (state.data.get("capital_war") if state is not None else None) or {}
            occ = live_state.capital_occupant(state.data) if state is not None else {
                "aid": 0, "abbr": "", "name": "", "uid": 0, "nick": ""}
            cstate = int(cw.get("state") if cw.get("state") is not None else 4)
            cend = int(cw.get("endtime") or 0) or (now + 7 * 86400)
            occ_uid = int(occ.get("uid") or 0)
            add(x, y, 20, oid, "map_capital", {
                "id": oid, "state": cstate, "endtime": cend,
                "aid": int(occ.get("aid") or 0),
                "abbr": str(occ.get("abbr") or ""),
                "nick_name": str(occ.get("nick") or ""), "uids": [], "occupy_endtime": cend,
                "is_monster": False, "uid": occ_uid, "aname": str(occ.get("name") or ""),
                "flag": int(occ.get("flag") or 1), "flag_bg": int(occ.get("flag_bg") or 2),
                "lord_name": str(occ.get("nick") or ""), "def_kid": kid,
                "occupied_kid": kid, "lord_uid": occ_uid, "super_count": 0,
            })
        elif otype == 21:
            add(x, y, 21, oid, "map_major_fort", {"id": oid, "aid": 0, "state": 0, "uid": 0})
        elif otype == 22:
            add(x, y, 22, oid, "map_middle_fort", {"id": oid, "aid": 0, "state": 0, "uid": 0})
        elif otype == 23:
            add(x, y, 23, oid, "map_minor_fort", {"id": oid, "aid": 0, "state": 0, "uid": 0})
        elif otype == 24:
            towers = ((state.data.get("world") or {}).get("towers") if state is not None else None) or {}
            tw = towers.get(str(oid)) or {}
            tstate = int(tw.get("state") if tw.get("state") is not None else 0)
            tend = int(tw.get("endtime") or 0)
            taid = int(tw.get("aid") or 0)
            tuid = int(tw.get("uid") or 0)
            add(x, y, 24, oid, "map_tower", {
                "id": oid, "aid": taid, "abbr": str(tw.get("abbr") or ""), "state": tstate,
                "endtime": tend, "uids": [], "occupy_endtime": tend,
                "is_monster": False, "uid": tuid, "nick_name": str(tw.get("nick") or ""),
                "aname": str(tw.get("name") or ""), "flag": int(tw.get("flag") or 1),
                "flag_bg": int(tw.get("flag_bg") or 2), "lord_name": str(tw.get("nick") or ""),
                "def_kid": kid, "occupied_kid": kid, "lord_uid": tuid, "super_count": 0,
            })

    # world boss (world_boss config id 1) next to the city
    x, y = cx + 3, cy + 12
    add(x, y, 105, 1, "map_world_boss", {
        "id": 1, "end_ts": now + 3600, "atk_point": {"x": x, "y": y}, "time": 0,
        "win": False, "hp": 950000, "act_id": 1, "max_hp": 1000000,
    })

    # icefield hunter boss (icefield_hunter config)
    x, y = cx - 6, cy - 14
    add(x, y, 101, 1, "map_icefield_hunter_boss", {
        "id": 1, "atk_point": {"x": x, "y": y}, "win": False, "time": 0,
        "clear_ts": now + 3600, "owner_uid": 0, "aid": 0, "march_count": 0,
    })

    # Thanksgiving Feast (activity_type 2908): map_alliance_feast building
    # (types 42/43/44) and map_dinner_table tables (type 45)
    if state is not None:
        try:
            import thanksgiving_feast as _tf
            objs.extend(_tf.map_objects(state, now, kid))
        except Exception as _e:  # noqa: BLE001
            print("[thanksgiving_feast map] failed: %r" % (_e,), flush=True)
    return objs


def make_arena_opponents(now: int) -> list:
    out = []
    for i, (uid, name, power) in enumerate((
        (200217708, "MockEnemy1", 28123456),
        (200217709, "MockEnemy2", 27555123),
        (200217710, "MockEnemy3", 26999876),
    )):
        out.append({
            "type": 1,
            "id": uid,
            "scores": 1500 - i * 10,
            "player_info": {
                "nickName": name,
                "lv": 30,
                "uid": uid,
                "offline_time": 3600,
                "power": power,
                "image": 1,
                "vip": 5,
                "language": "tr",
                "kid": live_state.WORLD_KID,
                "fid": 1001,
                "stove_lv": 30,
            },
            "defence_power": power - 500000,
            "no_opponent_info": False,
        })
    return out


# ---------------------------------------------------------------------------
# Connection / server
# ---------------------------------------------------------------------------

class ConnState:
    def __init__(self, sock: socket.socket, addr, conn_id: int):
        self.sock = sock
        self.addr = addr
        self.conn_id = conn_id
        self.secret_key: bytes | None = None
        self.rc4_enc = None   # server -> client RC4 state (PRGA position)
        self.rc4_dec = None   # client -> server RC4 state
        self.last_req_method: int | None = None
        self.last_resp_method: int | None = None
        self.last_session: int | None = None
        self.last_proto: str = ""
        self.uid = 0
        # (tag, session) -> (encoded response frame, ts) for retransmit guard
        self.resp_cache: dict = {}


class MockServer:
    """Threaded TCP mock server speaking the Whiteout Survival sproto protocol."""

    def __init__(self, host: str = "127.0.0.1", port: int = 19401,
                 crypt_mode: str = "mirror", secret_key: bytes = DEFAULT_SECRET_KEY,
                 push_after_loaddata: bool = True, verbose: bool = True,
                 init_pushes: bool = True, init_delay: float = 0.35,
                 state_path: str | None = None, state: GameState | None = None,
                 natural_start: bool = False):
        if crypt_mode not in CRYPT_MODES:
            raise ValueError("crypt_mode must be one of %r" % (CRYPT_MODES,))
        self.c2s, self.s2c = load_schemas()
        self.state = state or GameState(state_path)
        self.natural_start = bool(natural_start)
        try:
            self.state.natural_start = self.natural_start
        except Exception:  # noqa: BLE001
            pass
        self._seed_state()
        self.host = host
        self.port = port
        self.crypt_mode = crypt_mode
        self.secret_key = secret_key
        self.push_after_loaddata = push_after_loaddata
        self.init_pushes = init_pushes
        self.init_delay = init_delay
        self.verbose = verbose
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._clients: list[ConnState] = []
        self._clients_lock = threading.Lock()
        self._deferred_pushes: dict[int, list[tuple[str, dict]]] = {}
        self._deferred_lock = threading.Lock()
        self._next_id = 0

    def defer_push(self, conn, name: str, data: dict):
        """Queue a push to be sent immediately after the current request's
        response frame (used when the client must process the response first,
        e.g. puzzle open-pack isNew checks)."""
        cid = getattr(conn, "conn_id", 0) or 0
        with self._deferred_lock:
            self._deferred_pushes.setdefault(cid, []).append((name, data))

    def _flush_deferred_pushes(self, conn):
        cid = getattr(conn, "conn_id", 0) or 0
        with self._deferred_lock:
            items = self._deferred_pushes.pop(cid, [])
        for name, data in items:
            try:
                self.send_push(conn, name, data)
            except Exception as e:  # noqa: BLE001
                try:
                    self.log("[deferred-push] %s failed: %r" % (name, e))
                except Exception:  # noqa: BLE001
                    pass

    def _seed_state(self):
        """Seed mutable state from the same data the init pushes announce.

        Natural new-player mode (CLI default) seeds a Furnace-lv1 starter
        village for a pristine state (tools/new_player_seed.py) and does NOT
        inject the legacy 4x level-30 starter heroes.  Existing states and the
        legacy in-memory test fixture keep the old mid-game seed.
        """
        now = int(time.time())
        import new_player_seed as _nps
        if self.natural_start and _nps.is_pristine(self.state.data):
            live_state.ensure_seed(self.state)
        else:
            self.state.seed_heroes(make_heroes(now))
            live_state.ensure_seed(self.state)

    # -- lifecycle --------------------------------------------------------
    def log(self, msg: str):
        if self.verbose:
            print("%s %s" % (time.strftime("%H:%M:%S"), msg), flush=True)

    def start(self) -> "MockServer":
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(8)
        sock.settimeout(0.2)
        self._sock = sock
        self.port = sock.getsockname()[1]
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, name="mock-accept", daemon=True)
        self._thread.start()
        self.log("[server] listening on %s:%d crypt=%s" % (self.host, self.port, self.crypt_mode))
        return self

    def stop(self):
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._clients_lock:
            clients = list(self._clients)
            self._clients.clear()
        for c in clients:
            try:
                c.sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def _accept_loop(self):
        while not self._stop.is_set() and self._sock is not None:
            try:
                sock, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            sock.settimeout(None)
            with self._clients_lock:
                self._next_id += 1
                conn = ConnState(sock, addr, self._next_id)
                self._clients.append(conn)
            t = threading.Thread(target=self._client_loop, args=(conn,),
                                 name="mock-client-%d" % conn.conn_id, daemon=True)
            t.start()

    def _client_loop(self, conn: ConnState):
        self.log("[conn %d] accepted %s:%s" % (conn.conn_id, conn.addr[0], conn.addr[1]))
        try:
            while not self._stop.is_set():
                frame = self._read_frame(conn.sock)
                if frame is None:
                    break
                self.process_payload(conn, frame)
        except OSError:
            pass
        except Exception as e:  # noqa: BLE001
            import traceback
            print("[conn %d] error: %r" % (conn.conn_id, e), flush=True)
            traceback.print_exc()
        finally:
            try:
                conn.sock.close()
            except OSError:
                pass
            with self._clients_lock:
                if conn in self._clients:
                    self._clients.remove(conn)
            self.log("[conn %d] closed" % conn.conn_id)

    def _read_frame(self, sock: socket.socket) -> bytes | None:
        hdr = self._recv_exact(sock, 2)
        if hdr is None:
            return None
        n = int.from_bytes(hdr, "big")
        if n == 0:
            return b""
        return self._recv_exact(sock, n)

    @staticmethod
    def _recv_exact(sock: socket.socket, n: int) -> bytes | None:
        buf = bytearray()
        while len(buf) < n:
            try:
                chunk = sock.recv(n - len(buf))
            except (ConnectionResetError, OSError):
                return None
            if not chunk:
                return None
            buf += chunk
        return bytes(buf)

    # -- packet processing ------------------------------------------------
    def _method_for(self, name: str, req_method: int | None) -> int | None:
        if name == "loginauth":
            return None  # secret_key is delivered inside this response
        mode = self.crypt_mode
        if mode == "plain":
            return None
        if mode == "xor":
            return CRYPT_XOR
        if mode == "rc4":
            return CRYPT_RC4
        return req_method  # mirror the request's crypt method

    def _build_body_frame(self, conn: ConnState, header: dict, plain_body: bytes,
                          method: int | None) -> tuple[bytes, int]:
        hdr_bytes = self.s2c.encode("package", header)
        total = len(hdr_bytes) + len(plain_body)
        if method is None:
            enc_body = plain_body
        elif method == CRYPT_XOR:
            enc_body = xor_bytes(plain_body, conn.secret_key)
        elif method == CRYPT_RC4:
            pad = (-total) % 8
            enc_body = pysproto.rc4_crypt_pad(plain_body, conn.rc4_enc, pad)
        else:
            raise pysproto.SprotoError("unknown crypt method %r" % (method,))
        payload = pysproto.sproto_pack(hdr_bytes + enc_body)
        return build_frame(payload), len(enc_body)

    def _send_body(self, conn: ConnState, header: dict, plain_body: bytes,
                   method: int | None) -> int:
        """Encode header, encrypt body per method, zero-pack and send the frame.

        For RC4 the encryption call also runs the PRGA through the 0..7 pad
        bytes that sproto_pack appends to the header+body stream: the real
        client decrypts the whole unpacked buffer in ONE crypt.Decrypt call
        (ud.crypt_length is not on the wire, so it is nil), so its stream
        state advances body_len + pad bytes. Advancing within the same call
        keeps the mock aligned with that quirky game RC4. XOR and plaintext
        frames need no alignment (the decoder ignores the trailing bytes).
        """
        frame, n = self._build_body_frame(conn, header, plain_body, method)
        conn.sock.sendall(frame)
        return n

    def process_payload(self, conn: ConnState, payload: bytes) -> dict:
        """Handle one unframed (zero-packed) packet. Returns a log record."""
        raw = pysproto.sproto_unpack(payload)
        hdr, used = self.c2s.decode("package", raw)
        content = raw[used:]          # ciphertext (or plain body) + zero padding
        ud = hdr.get("ud") or {}
        req_method = ud.get("crypt_method")
        tag = hdr.get("type")
        session = hdr.get("session")

        if tag is None:
            # Client response to a server push (this mock never sends requests
            # with a response type, only notifications), just log it.
            self.log("[conn %d] ignore client response session=%r len=%d"
                     % (conn.conn_id, session, len(content)))
            return {"kind": "RESPONSE", "session": session, "len": len(content)}

        proto = self.c2s.protocols_by_tag.get(tag)
        if proto is None:
            self.log("[conn %d] unknown protocol tag %r" % (conn.conn_id, tag))
            return {"kind": "UNKNOWN", "tag": tag}

        if req_method is not None and conn.secret_key is None:
            raise pysproto.SprotoError("encrypted request before loginauth")

        # Trial decrypt. XOR decrypts the trailing zero padding into key bytes
        # (harmless, decoder stops at the body end). RC4 must advance only by
        # the bytes the client actually encrypted (body length), so snapshot
        # the state, decrypt the whole padded buffer to find the body, then
        # commit body_len bytes of keystream.
        rc4_snapshot = None
        if req_method is None:
            plain_full = content
        elif req_method == CRYPT_XOR:
            plain_full = xor_bytes(content, conn.secret_key)
        elif req_method == CRYPT_RC4:
            if conn.rc4_dec is None:
                conn.rc4_dec = pysproto.rc4_ksa(conn.secret_key)
            rc4_snapshot = bytes(conn.rc4_dec)
            plain_full = pysproto.rc4_crypt(content, conn.rc4_dec)
        else:
            raise pysproto.SprotoError("unknown crypt method %r" % (req_method,))

        req_data: dict = {}
        body_len = 0          # protocols without a request type have an empty body
        if proto.request:
            req_data, body_len = self.c2s.decode(proto.request, plain_full)
            # sproto.pack/unpack rounds the frame up to 8-byte words, so the
            # body is followed by 0..7 bytes of zero padding (ignored by the
            # game decoder too).
            if body_len > len(content) or len(content) - body_len >= 8:
                raise pysproto.SprotoError(
                    "request body length mismatch: decoded %d of %d"
                    % (body_len, len(content)))
            if req_method is None and any(content[body_len:]):
                raise pysproto.SprotoError("non-zero trailing bytes on plaintext request")

        if req_method == CRYPT_RC4:
            # Commit exactly body_len bytes of keystream from the snapshot.
            st = bytearray(rc4_snapshot)
            pysproto.rc4_crypt(bytes(body_len), st)
            conn.rc4_dec = st

        body = content[:len(raw) - used]   # only for logging sizes
        conn.last_session = session
        conn.last_req_method = req_method
        conn.last_proto = proto.name
        self.log("[conn %d] REQUEST tag=%d %s session=%r crypt=%r body=%d bytes"
                 % (conn.conn_id, tag, proto.name, session, req_method, body_len))

        t0 = time.perf_counter()
        now = int(time.time())
        cache_key = (tag, session) if (tag is not None and session is not None) else None
        if cache_key is not None:
            hit = conn.resp_cache.get(cache_key)
            if hit is not None and now - int(hit[1]) <= 300:
                # Exact duplicate (same tag + session retransmitted): replay the
                # cached response frame without running the handler again, so a
                # retried reward/purchase request can never be applied twice.
                self.state.audit(
                    "duplicate_request", category="security",
                    detail={"proto": proto.name, "session": session,
                            "age_s": now - int(hit[1])},
                    ref="dup#c%d#s%s" % (conn.conn_id, session))
                try:
                    conn.sock.sendall(hit[0])
                except OSError:
                    pass
                self.log("[conn %d] DUPLICATE %s session=%r -> cached response re-sent"
                         % (conn.conn_id, proto.name, session))
                return {"kind": "DUPLICATE", "name": proto.name, "tag": tag,
                        "session": session}
            if len(conn.resp_cache) > 96:
                for k, _ in sorted(conn.resp_cache.items(), key=lambda kv: kv[1][1])[:48]:
                    conn.resp_cache.pop(k, None)

        self.state.set_request_context(proto.name, session, conn.conn_id)
        try:
            try:
                features_live.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[tick] failed: %r" % (e,))
            try:
                hospital.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[hospital tick] failed: %r" % (e,))
            try:
                experts.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[expert tick] failed: %r" % (e,))
            try:
                alliance_science.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[alliance_science tick] failed: %r" % (e,))
            try:
                radar.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[radar tick] failed: %r" % (e,))
            try:
                alliance_duel.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[alliance_duel tick] failed: %r" % (e,))
            try:
                alliance_showdown.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[alliance_showdown tick] failed: %r" % (e,))
            try:
                supremacy.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[supremacy tick] failed: %r" % (e,))
            try:
                travel.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[travel tick] failed: %r" % (e,))
            try:
                travel_achievements.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[travel achievements tick] failed: %r" % (e,))
            try:
                arsenal_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[arsenal_war tick] failed: %r" % (e,))
            try:
                arsenal_league.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[arsenal_league tick] failed: %r" % (e,))
            try:
                capital_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[capital_war tick] failed: %r" % (e,))

            try:
                snow_guide.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[snow_guide tick] failed: %r" % (e,))

            try:
                arena_mod.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[arena tick] failed: %r" % (e,))

            try:
                arena_slg.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[arena_slg tick] failed: %r" % (e,))

            try:
                refine_science.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[refine_science tick] failed: %r" % (e,))

            try:
                spar_laboratory.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[spar_laboratory tick] failed: %r" % (e,))

            try:
                fire_crystal_leak.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[fire_crystal_leak tick] failed: %r" % (e,))

            try:
                firecrystal_week.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[firecrystal_week tick] failed: %r" % (e,))

            try:
                polar_expedition.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[polar_expedition tick] failed: %r" % (e,))

            try:
                truck_escort.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[truck_escort tick] failed: %r" % (e,))

            try:
                mobilization.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[mobilization tick] failed: %r" % (e,))

            try:
                brawl_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[brawl_war tick] failed: %r" % (e,))

            try:
                fortune_card.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[fortune_card tick] failed: %r" % (e,))

            try:
                infinite_box.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[infinite_box tick] failed: %r" % (e,))

            try:
                red_packet.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[red_packet tick] failed: %r" % (e,))

            try:
                lost_treasurebox.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[lost_treasurebox tick] failed: %r" % (e,))

            try:
                balloon.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[balloon tick] failed: %r" % (e,))

            try:
                duck_market.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[duck_market tick] failed: %r" % (e,))

            try:
                icebound_amazing.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[icebound_amazing tick] failed: %r" % (e,))

            try:
                frozen_soil.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[frozen_soil tick] failed: %r" % (e,))

            try:
                frozen_exchange.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[frozen_exchange tick] failed: %r" % (e,))

            try:
                curious_shop.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[curious_shop tick] failed: %r" % (e,))

            try:
                target_integral.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[target_integral tick] failed: %r" % (e,))

            try:
                thanksgiving_sign.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[thanksgiving_sign tick] failed: %r" % (e,))

            try:
                festival_turntable.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[festival_turntable tick] failed: %r" % (e,))

            try:
                pitch_pot.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[pitch_pot tick] failed: %r" % (e,))

            try:
                slot_matrix.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[slot_matrix tick] failed: %r" % (e,))

            try:
                magic_potion.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[magic_potion tick] failed: %r" % (e,))

            try:
                three_tiles.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[three_tiles tick] failed: %r" % (e,))

            try:
                matching_pairs.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[matching_pairs tick] failed: %r" % (e,))

            try:
                feast_prep.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[feast_prep tick] failed: %r" % (e,))

            try:
                find_goods.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[find_goods tick] failed: %r" % (e,))

            try:
                thanksgiving_bp.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[thanksgiving_bp tick] failed: %r" % (e,))

            try:
                fourteen_sign.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[fourteen_sign tick] failed: %r" % (e,))

            try:
                twentyone_sign.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[twentyone_sign tick] failed: %r" % (e,))

            try:
                thanksgiving_feast.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[thanksgiving_feast tick] failed: %r" % (e,))

            try:
                daily_activity.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[daily_activity tick] failed: %r" % (e,))

            try:
                puzzle.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[puzzle tick] failed: %r" % (e,))

            try:
                fort_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[fort_war tick] failed: %r" % (e,))

            try:
                triangle_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[triangle_war tick] failed: %r" % (e,))

            try:
                frostfire_war.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[frostfire_war tick] failed: %r" % (e,))

            try:
                slg3_league.tick(self, conn, now)
            except Exception as e:  # noqa: BLE001
                self.log("[slg3_league tick] failed: %r" % (e,))

            try:
                if homeland.maybe_unlock(self.state, now):
                    self.send_push(conn, "notify_homeland_info", {
                        "homeland_info": homeland.full_info_payload(self.state, now)})
                    _gi = homeland.home_guide_info(self.state, now)
                    _si = homeland.home_sign_info(self.state, now)
                    if _gi:
                        self.send_push(conn, "notify_home_guide_info", _gi)
                    if _si:
                        self.send_push(conn, "notify_home_sign_info", _si)
            except Exception as e:  # noqa: BLE001
                self.log("[garden unlock] failed: %r" % (e,))

            natural = bool(self.state.data.get("natural_start"))
            if natural and (proto.name.startswith("req_cheat_") or "_cheat_" in proto.name):
                # natural-start accounts never get cheat/debug endpoints
                resp_data = {"code": 3503}
            else:
                handler = getattr(self, "on_" + proto.name, None)
                if handler is not None:
                    resp_data = handler(conn, req_data)
                else:
                    fh = features.HANDLERS.get(proto.name)
                    if fh is not None:
                        resp_data = fh(self, conn, req_data)
                    else:
                        resp_data = self._default_response(proto)

            if resp_data is None or proto.response is None:
                self.state.record_request(
                    proto.name, session, None,
                    (time.perf_counter() - t0) * 1000.0, conn.conn_id, now)
                return {"kind": "REQUEST", "name": proto.name, "tag": tag,
                        "request": req_data, "response": None}

            # Merge on top of the schema defaults so list/map and struct fields the
            # handler did not mention are still present (never nil in Lua).
            if isinstance(resp_data, dict):
                merged = self._default_response(proto)
                merged.update(resp_data)
                resp_data = merged

            # Context is no longer needed once the handler finished: clear it
            # BEFORE sending the response so a client/test thread reacting to
            # the response cannot race with a stale request context.
            self.state.clear_request_context()
            resp_body = self.c2s.encode(proto.response, resp_data)
            resp_method = self._method_for(proto.name, req_method)
            out_hdr: dict = {"session": session}
            if resp_method is not None:
                out_hdr["ud"] = {"crypt_method": resp_method}
            frame, _enc_len = self._build_body_frame(conn, out_hdr, resp_body, resp_method)
            conn.sock.sendall(frame)
            conn.last_resp_method = resp_method
            if cache_key is not None:
                conn.resp_cache[cache_key] = (frame, now)
            self.log("[conn %d] RESPONSE %s session=%r crypt=%r body=%d bytes"
                     % (conn.conn_id, proto.name, session, resp_method, len(resp_body)))
            code = resp_data.get("code") if isinstance(resp_data, dict) else None
            self.state.record_request(proto.name, session, code,
                                      (time.perf_counter() - t0) * 1000.0,
                                      conn.conn_id, now)
            self._flush_deferred_pushes(conn)
        finally:
            self.state.clear_request_context()

        if proto.name == "req_loaddata" and self.push_after_loaddata and not self.init_pushes:
            self.send_push(conn, "notify_base_info", make_base_info(int(time.time()), self.state))
            self.send_push(conn, "notify_player_power_update",
                           live_state.power_update(self.state.data, int(time.time())))

        if proto.name == "req_world_map_info":
            # Stream the world-map objects after the code=0 response.  The
            # `session` field in the body (NOT the transport header session) is
            # the key the client stored its requested x/y under in WorldMapCtrl
            # (uv1/uv2 tables); echoing the header session made uv2[nil] blow up
            # in WorldAllianceRangeMgr:SetTerritoryData.
            body_session = (req_data or {}).get("session") or 0
            # The client addresses world map data by the 1-based kingdom index
            # present in args[*].kid (GetReqMapRange -> GetKingdomID); echoing it
            # keeps the MapObjDataMgr key in sync with click picking (IsPick).
            req_kid = live_state.WORLD_KID
            try:
                args = (req_data or {}).get("args") or []
                if args and isinstance(args, list):
                    req_kid = int(args[0].get("kid") or req_kid)
            except Exception:  # noqa: BLE001
                pass
            self.log("[world] req_world_map_info session=%r kid=%r lod=%r" % (
                body_session, req_kid, (req_data or {}).get("lod")))
            self.send_push(conn, "notify_world_mapobjs", {
                "session": body_session,
                "datalist": make_world_map_objs(req_kid, int(time.time()), self.state),
                "end_flag": True,
                "kid": req_kid,
                "lod": int((req_data or {}).get("lod") or 0),
            })

        return {"kind": "REQUEST", "name": proto.name, "tag": tag,
                "request": req_data, "response": resp_data,
                "request_method": req_method, "response_method": resp_method}

    def send_push(self, conn: ConnState, name: str, data: dict,
                  method: int | None = None, explicit_method: bool = False):
        """Send a server->client notification (s2c protocol, type tag, no session)."""
        proto = self.s2c.get_protocol(name)
        if proto.request is None:
            raise pysproto.SprotoError("protocol %s has no push payload" % name)
        body = self.s2c.encode(proto.request, data)
        if explicit_method:
            m = method
        elif method is not None:
            m = method
        else:
            m = self._method_for(name, conn.last_resp_method)
        hdr: dict = {"type": proto.tag}
        if m is not None:
            hdr["ud"] = {"crypt_method": m}
        self._send_body(conn, hdr, body, m)
        self.log("[conn %d] PUSH %s tag=%d crypt=%r body=%d bytes"
                 % (conn.conn_id, name, proto.tag, m, len(body)))
        return m

    def send_push_notify_base_info(self, conn: ConnState, data: dict | None = None,
                                   method: int | None = None):
        return self.send_push(conn, "notify_base_info",
                              data if data is not None else make_base_info(int(time.time()), self.state),
                              method=method)

    # -- default response ---------------------------------------------------
    def _default_response(self, proto) -> dict:
        """Generic {code:0} response with every array/map field set to empty.

        The real client's Lua handlers iterate list fields directly
        (`for k, v in pairs(slot1.map_info)`), so leaving them absent makes
        the decoded table nil and throws. An empty sproto array decodes as an
        empty Lua table, which is what an unlucky real account would get.

        NOTE: non-array struct fields are deliberately NOT zero-filled here.
        Some of them are feature switches in the client (e.g. loginauth's
        `underage_info`): a zero-filled struct is truthy in Lua and opens the
        underage/parental popup with missing fields, throwing inside the
        view. Handlers that need a struct return it explicitly.
        """
        out: dict = {}
        if not proto.response:
            return out
        resp_type = self.c2s.get_type(proto.response)
        if "code" in resp_type.fields_by_name:
            out["code"] = 0
        for f in resp_type.fields:
            if f.array and f.name != "code":
                out[f.name] = []
        return out

    # -- request handlers (PvP / login / arena) ----------------------------
    def on_loginauth(self, conn: ConnState, req: dict) -> dict:
        now = int(time.time())
        conn.secret_key = self.secret_key
        # Client's CreateSecretKey() builds two identical post-KSA RC4 states
        # (key_rc4_enc / key_rc4_dec) as soon as secret_key is received.
        conn.rc4_enc = pysproto.rc4_ksa(self.secret_key)
        conn.rc4_dec = None
        conn.uid = MOCK_UID
        self.log("[conn %d] loginauth account=%r device=%r -> uid=%d secret_key=%s"
                 % (conn.conn_id, req.get("account"), req.get("device"), MOCK_UID,
                    self.secret_key.hex()))
        return make_login_response(self.secret_key, now)

    def on_req_loaddata(self, conn: ConnState, req: dict) -> dict:
        if self.init_pushes:
            for name, data in make_init_pushes(int(time.time()), self.state):
                self.send_push(conn, name, data)
            if self.init_delay > 0:
                time.sleep(self.init_delay)
        return {"code": 0}

    def on_req_alliance_init_data(self, conn: ConnState, req: dict) -> dict:
        live_state.ensure_seed(self.state)
        data = self.state.data
        out = {"code": 0, "player": live_state.user_alliance(data)}
        al = live_state.alliance_struct(data)
        if al:
            out["alliance"] = al
        return out

    def on_req_heartbeat(self, conn: ConnState, req: dict) -> dict:
        # Seconds, not milliseconds: HeartBeatCtrl.OnRes does
        # TimeUtil.SetServerTime(resp.time + (TimeUtil.MiliTime() - send)/2)
        # and TimeUtil.MiliTime() is tolua.gettime() (seconds).
        return {"time": int(time.time())}

    def on_req_world_map_info(self, conn: ConnState, req: dict) -> dict:
        # The real server answers with code=0 and then streams the objects of
        # the requested rectangle through notify_world_mapobjs (session echo,
        # sent after the response in process_payload).
        return {"code": 0}

    def on_req_world_kingdom_info(self, conn: ConnState, req: dict) -> dict:
        return {"code": 0, "count": 1, "merge_map": []}

    def on_req_world_map_fog(self, conn: ConnState, req: dict) -> dict:
        # fogid=0 -> kingdom fog fully cleared (whole world map visible).
        # world.fog.<kid> in state can override it with a nonzero fog id.
        kid = str(int((req or {}).get("kid") or MOCK_SERVER_ID))
        fogid = int((self.state.data.get("world", {}).get("fog") or {}).get(kid, 0) or 0)
        return {"code": 0, "fogid": fogid}

    def _find_mapobj(self, x: int, y: int, otype: int | None = None) -> dict | None:
        best, best_d = None, None
        for o in make_world_map_objs(live_state.WORLD_KID, int(time.time()), self.state):
            if otype is not None and o.get("type") != otype:
                continue
            p = o["point"]
            d = (p["x"] - x) ** 2 + (p["y"] - y) ** 2
            if best_d is None or d < best_d:
                best, best_d = o, d
        return best

    def on_req_world_mapobj(self, conn: ConnState, req: dict) -> dict:
        p = (req or {}).get("point") or {}
        obj = self._find_mapobj(int(p.get("x", 0)), int(p.get("y", 0)))
        return {"code": 0, "mapobj": obj} if obj else {"code": 0}

    def on_req_world_map_search(self, conn: ConnState, req: dict) -> dict:
        otype = (req or {}).get("mapobj_type")
        obj = self._find_mapobj(WORLD_CENTER[0], WORLD_CENTER[1],
                                int(otype) if otype not in (None, 0) else None)
        if obj is None:
            return {"code": 0, "point": {"x": WORLD_CENTER[0], "y": WORLD_CENTER[1]}, "is_create": False}
        return {"code": 0, "point": obj["point"], "is_create": False}

    def on_req_world_control_list(self, conn: ConnState, req: dict) -> dict:
        return {"code": 0, "list": []}

    def on_req_world_boss_get_boss_info(self, conn: ConnState, req: dict) -> dict:
        return {"code": 0, "boss_id": 1, "point": {"x": 515, "y": 524}, "revive_ts": 0}

    def on_req_pet_monster_search(self, conn: ConnState, req: dict) -> dict:
        return {"code": 0, "point": {"x": 517, "y": 509}}

    def on_req_icefield_hunter_spawn_monster(self, conn: ConnState, req: dict) -> dict:
        return {"code": 0, "boss_data": {
            "x": 506, "y": 498, "clear_ts": int(time.time()) + 3600, "id": 1,
        }}

    def on_req_world_march(self, conn: ConnState, req: dict) -> dict:
        return features_live.world_march_create(self, conn, req)

    def on_req_battle_by_key(self, conn: ConnState, req: dict) -> dict:
        return {
            "code": 0,
            "battle_data": make_battle_data(seed=123456, version=1),
            "operatedata": {
                0: {"key": 0, "value": {0: {"key": 0, "value": True}}},
                1: {"key": 1, "value": {0: {"key": 1, "value": False}}},
            },
            "atk_win": True,
            "pawn_status": [{"index": 0, "hp": 100}, {"index": 1, "hp": 60}],
        }

    def on_req_arena_refresh_opponent(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_refresh_opponent", req)

    def on_req_arena_get_opponent(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_get_opponent", req)

    def on_req_arena_fight(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_fight", req)

    def on_req_arena_report(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_report", req)

    def on_req_arena_get_battle_data(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_get_battle_data", req)

    # -- hero handlers ------------------------------------------------------
    def _find_hero(self, conn: ConnState, hero_id: int) -> dict:
        now = int(time.time())
        with self.state.lock:
            h = self.state.hero(hero_id)
            if h is None:
                h = make_hero(int(hero_id or 50000), now)
            self.state.data["heroes"][str(h["id"])] = h
            self.state.save()
            return h

    def on_req_recruit_hero(self, conn: ConnState, req: dict) -> dict:
        if self.state.data.get("natural_start"):
            return hero_recruit.recruit(self, conn, req)
        hid = int((req or {}).get("id") or 50000)
        return {"code": 0, "result": self._find_hero(conn, hid)}

    def on_req_hero_upgrade(self, conn: ConnState, req: dict) -> dict:
        hid = int((req or {}).get("id") or 50000)
        lev = int((req or {}).get("lev") or 0)
        res = heroes.upgrade_level(self.state, hid, lev)
        out = {"code": int(res.get("code") or 0)}
        h = res.get("hero")
        if int(res.get("code") or 0) == 0 and isinstance(h, dict):
            out["result"] = h
            if res.get("reason") != "no_change":
                self.send_push(conn, "notify_hero_update", {"data": h, "fragment_num": 0})
                xp = int(res.get("xp_cost") or 0)
                if xp > 0:
                    self.send_push(conn, "notify_resource_update", {
                        "type": "del", "data": [{"id": 107, "count": xp}]})
        return out

    def on_req_hero_promote_star(self, conn: ConnState, req: dict) -> dict:
        hid = int((req or {}).get("id") or 50000)
        res = heroes.promote_star(self.state, hid)
        out = {"code": int(res.get("code") or 0)}
        h = res.get("hero")
        if isinstance(h, dict) and int(res.get("code") or 0) == 0:
            out["result"] = h
            if res.get("reason") != "max_star":
                self.send_push(conn, "notify_hero_update", {"data": h, "fragment_num": 0})
        return out

    def on_req_hero_search_times(self, conn: ConnState, req: dict) -> dict:
        return features_live.hero_search_times(self, conn, req)

    # -- arena extra handlers ----------------------------------------------
    def on_req_arena_get_daily_reward(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_get_daily_reward", req)

    def on_req_arena_buy_challenge_times(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_buy_challenge_times", req)

    def on_req_arena_set_defence_heroes(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_set_defence_heroes", req)

    def on_req_arena_read_report(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_read_report", req)

    def on_req_arena_get_defence_team_info(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_get_defence_team_info", req)

    def on_req_arena_rank_range(self, conn: ConnState, req: dict) -> dict:
        return features_live.arena_dispatch(self, conn, "req_arena_rank_range", req)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_secret_key(text: str) -> bytes:
    try:
        b = bytes.fromhex(text)
        if b:
            return b
    except ValueError:
        pass
    return text.encode("utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Whiteout Survival 1.35.46 mock TCP server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=19401)
    ap.add_argument("--crypt", choices=CRYPT_MODES, default="mirror",
                    help="response/push encryption: mirror request, plain, xor (1), rc4 (2)")
    ap.add_argument("--secret-key", default=DEFAULT_SECRET_KEY.decode("ascii"),
                    help="secret_key returned by loginauth (hex or text)")
    ap.add_argument("--no-push-base-info", action="store_true",
                    help="do not push notify_base_info after req_loaddata")
    ap.add_argument("--no-init-pushes", action="store_true",
                    help="send only notify_base_info after the req_loaddata response "
                         "(old behaviour) instead of the init batch before it")
    ap.add_argument("--init-delay", type=float, default=0.35,
                    help="seconds to wait after the init push batch before answering req_loaddata")
    ap.add_argument("--state", default=os.environ.get("WOS_STATE", str(ROOT / "tools" / "mock_state.json")),
                    help="persistent game state JSON path (default tools/mock_state.json; empty = memory only)")
    ap.add_argument("--fresh-state", action="store_true",
                    help="delete the state file before starting")
    ap.add_argument("--midgame-start", action="store_true",
                    help="legacy playable furnace-22 starter village for a pristine "
                         "state (default: natural Furnace lv1 new-player start)")
    args = ap.parse_args(argv)

    state_path = args.state or None
    if args.fresh_state and state_path:
        try:
            os.remove(state_path)
        except OSError:
            pass
    server = MockServer(host=args.host, port=args.port, crypt_mode=args.crypt,
                        secret_key=parse_secret_key(args.secret_key),
                        push_after_loaddata=not args.no_push_base_info,
                        init_pushes=not args.no_init_pushes,
                        init_delay=args.init_delay,
                        state_path=state_path,
                        natural_start=not args.midgame_start)
    server.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[server] stopping...")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
