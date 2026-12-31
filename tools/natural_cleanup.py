"""Natural-start guards: block legacy freebies / out-of-era systems.

Only affects states with data["natural_start"] == True; legacy mid-game
fixtures delegate to the original handlers unchanged.  Imported last by
mock_server so wrappers see the final handler table.

Blocks / gates (all with real business error codes, no state mutation):
  * req_batch_use_item, req_recruitment_* (legacy free item/soldier grants)
  * req_strengthen_exclusive_equipment (legacy free exclusive-equipment
    upgrade; real config path not wired yet).  Chief Gear/Charm
    req_uplv_lords_equipment[_gem] are owned by lords_equipment.py with real
    config costs, Furnace 22/25 gates and server-day gates.
  * all req_alliance_* that are not owned by alliance_core while the natural
    account has no alliance -> err_alliance_player_not_join (1507)
  * pet system (systemconfig pet_open_condition = Furnace 18 + server day 25)
    -> 3503 while locked
  * hero training camp (systemconfig hero_train_camp condition = Furnace 13)
    -> 3503 while locked
  * homeland / Daybreak Island requests -> 3503 until homeland.unlocked
  * world map teleport / alliance mass actions before Furnace 7
    (systemconfig.world_city.unlock_world_map_lv) -> 3503; after that,
    teleports consume real items / wormhole free count / diamonds
  * supremacy rewards require actually holding the Supremacy office
  * req_wear_equipment only equips owned equipment (see features.py)
"""
from __future__ import annotations

import time

import features
import features_gameplay
import live_state
from features import ok

E_ITEM = 51
E_COND = 3503
E_ALLIANCE_NOT_JOIN = 1507
_UID = int(features.MOCK_UID)


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _natural(st) -> bool:
    return bool(st.data.get("natural_start"))


def _furnace_lv(st) -> int:
    return _int(((st.data.get("buildings") or {}).get("301") or {}).get("lv"))


def _server_day(st) -> int:
    # UTC-midnight anchor (notify_game_init utc_offset=0), same as
    # unlock_module.server_day / client TimeUtil.GetSeverOpenDay.
    now = int(time.time())
    created = _int(st.data.get("created") or st.data.get("new_player_seeded_ts") or now) or now
    open_mid = created - (created % 86400)
    return max(1, (now - open_mid) // 86400 + 1)


def _pet_unlocked(st) -> bool:
    # systemconfig.pet_system.pet_open_condition = [1, 18, 10, 25]
    return _furnace_lv(st) >= 18 and _server_day(st) >= 25


def _homeland_unlocked(st) -> bool:
    hm = st.data.get("homeland")
    return isinstance(hm, dict) and bool(hm.get("unlocked"))


def _wrap(name: str, gate) -> None:
    orig = features.HANDLERS.get(name)
    if orig is None:
        return

    def handler(srv, conn, req):
        if not _natural(srv.state):
            return orig(srv, conn, req)
        res = gate(srv, conn, req, orig)
        return res
    # keep ownership introspection stable (tests / docs check handler module)
    handler.__module__ = getattr(orig, "__module__", handler.__module__)
    handler.__name__ = getattr(orig, "__name__", name)
    handler.__qualname__ = getattr(orig, "__qualname__", handler.__name__)
    handler.__wrapped__ = orig
    features.HANDLERS[name] = handler


def _deny_cond(srv, conn, req, orig):
    return ok(code=E_COND)


def _deny_cond_or_orig(srv, conn, req, orig):
    return ok(code=E_COND)


def _gate_alliance_no_member(srv, conn, req, orig):
    if srv.state.alliance() is None:
        return ok(code=E_ALLIANCE_NOT_JOIN)
    return orig(srv, conn, req)


def _gate_pet(srv, conn, req, orig):
    if not _pet_unlocked(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


def _gate_homeland(srv, conn, req, orig):
    if not _homeland_unlocked(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


def _gate_hero_train(srv, conn, req, orig):
    if _furnace_lv(srv.state) < 13:
        return ok(code=E_COND)
    return orig(srv, conn, req)


def _hospital_open(st) -> bool:
    try:
        import hospital as _hospital
        return _hospital.natural_unlocked(st.data)
    except Exception as e:  # noqa: BLE001
        print("[hospital gate] failed: %r" % (e,), flush=True)
        return False


def _gate_hospital(srv, conn, req, orig):
    if not _hospital_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


def _gate_supremacy_reward(srv, conn, req, orig):
    sw = srv.state.data.get("supremacy_war") or {}
    offices = sw.get("offices") if isinstance(sw.get("offices"), dict) else {}
    if _int(offices.get("1")) != _UID:
        return ok(code=E_COND)
    return orig(srv, conn, req)


def _gate_world_alliance(srv, conn, req, orig):
    if _furnace_lv(srv.state) < 7 or srv.state.alliance() is None:
        return ok(code=E_COND)
    return orig(srv, conn, req)


# --- hard denies for legacy free grants -----------------------------------
for _name in (
    "req_batch_use_item",
    "req_recruitment_collect_soldier", "req_recruitment_recruit_soldier",
    "req_recruitment_dismiss_soldier", "req_recruitment_refresh",
    "req_strengthen_exclusive_equipment",
):
    _wrap(_name, _deny_cond)

# --- alliance endpoints without an alliance --------------------------------
for _name, _h in list(features.HANDLERS.items()):
    if _name.startswith("req_alliance_") and getattr(_h, "__module__", "") != "alliance_core":
        _wrap(_name, _gate_alliance_no_member)
    elif _name.startswith("req_alliances_"):
        _wrap(_name, _gate_alliance_no_member)

# --- hospital (Infirmary building 331, build_levels pre [301,10]) -----------
for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") == "hospital" and _name.startswith("req_hospital_"):
        _wrap(_name, _gate_hospital)

# --- pets (Furnace 18 + open day 25) ---------------------------------------
for _name in list(features.HANDLERS):
    if _name.startswith(("req_pet_", "req_domestication_")):
        _wrap(_name, _gate_pet)

# --- hero training camp (Furnace 13) ---------------------------------------
for _name in list(features.HANDLERS):
    if _name.startswith(("req_hero_train_", "req_hero_training_")):
        _wrap(_name, _gate_hero_train)

# --- homeland / Daybreak Island --------------------------------------------
for _name in list(features.HANDLERS):
    if _name.startswith("req_homeland_"):
        _wrap(_name, _gate_homeland)

# --- Supremacy king rewards require real office ownership -------------------
for _name in ("req_supremacy_war_get_president_reward",
              "req_supremacy_war_shop_get_free_gift"):
    _wrap(_name, _gate_supremacy_reward)

# --- alliance mass / world actions before Furnace 7 -------------------------
for _name in list(features.HANDLERS):
    if _name.startswith("req_world_alliance_"):
        _wrap(_name, _gate_world_alliance)


# --- teleports: unlock at Furnace 7, consume real items/diamonds ------------
def _world_unlocked(st) -> bool:
    return _furnace_lv(st) >= 7


def _consume_backpack(st, item_id: int, cnt: int = 1) -> bool:
    if st.item_count(str(item_id)) < cnt:
        return False
    st.add_item(str(item_id), -cnt)
    return True


def _teleport_handler(item_id: int):
    def _gate(srv, conn, req, orig):
        st = srv.state
        if not _world_unlocked(st):
            return ok(code=E_COND)
        pt = (req or {}).get("point")
        if not isinstance(pt, dict) or "x" not in pt or "y" not in pt:
            return ok(code=E_COND)
        with st.lock:
            if not _consume_backpack(st, item_id, 1):
                return ok(code=E_ITEM)
            st.save()
            st.audit("world_teleport", category="world",
                     before={"item": item_id, "count": st.item_count(str(item_id)) + 1},
                     after={"item": item_id, "count": st.item_count(str(item_id)),
                            "target": {"x": _int(pt.get("x")), "y": _int(pt.get("y"))}},
                     detail={"proto": "teleport", "item_consumed": [item_id, 1]})
        return orig(srv, conn, req)
    return _gate


def _random_teleport(srv, conn, req, orig):
    st = srv.state
    if not _world_unlocked(st):
        return ok(code=E_COND)
    with st.lock:
        if not _consume_backpack(st, "610101", 1):
            return ok(code=E_ITEM)
        st.save()
        st.audit("world_teleport", category="world",
                 before={"item": 610101, "count": st.item_count("610101") + 1},
                 after={"item": 610101, "count": st.item_count("610101")},
                 detail={"proto": "random_teleport", "item_consumed": [610101, 1]})
    return orig(srv, conn, req)


def _wormhole_teleport(srv, conn, req, orig):
    st = srv.state
    if not _world_unlocked(st):
        return ok(code=E_COND)
    with st.lock:
        misc = st.data.setdefault("misc", {})
        left = _int(misc.get("wormhole_free_left"), 3)
        if left > 0:
            misc["wormhole_free_left"] = left - 1
            detail = {"free_left": left - 1, "diamond_cost": 0}
        else:
            if st.res(101) < 100:
                return ok(code=E_ITEM)
            st.spend(101, 100)
            st.note_resource_reason(101, "wormhole_jump")
            detail = {"free_left": 0, "diamond_cost": 100}
        st.save()
        st.audit("world_teleport", category="world", before={"wormhole_free_left": left},
                 after=detail, detail={"proto": "wormhole_jump"})
    return orig(srv, conn, req)


def _gohome_teleport(srv, conn, req, orig):
    st = srv.state
    if not _world_unlocked(st):
        return ok(code=E_COND)
    with st.lock:
        if not _consume_backpack(st, "610103", 1):
            return ok(code=E_ITEM)
        st.save()
        st.audit("world_teleport", category="world",
                 before={"item": 610103, "count": st.item_count("610103") + 1},
                 after={"item": 610103, "count": st.item_count("610103")},
                 detail={"proto": "gohome", "item_consumed": [610103, 1]})
    return orig(srv, conn, req)


_wrap("req_world_move_city", _teleport_handler(610104))
_wrap("req_world_random_move_city", _random_teleport)
_wrap("req_world_wormhole_jumping_random", _wormhole_teleport)
_wrap("req_world_wormhole_jumping_to_point", _wormhole_teleport)
_wrap("req_world_gohome_to_point", _gohome_teleport)


# ---------------------------------------------------------------------------
# Capital War (Sunfire Castle): client config systemconfig.capital_war
#   first_open_day=53, first_show_day=604800, first_start_hour=12,
#   start_week_day=6 (Saturday, Mon=1..Sun=7), start_hour=12, war_fight_time=18000.
# Natural accounts are gated until the activity opens (server day 53) and a
# real phase exists (idle state 0 before the first battle / no president);
# capital_war.tick() starts the weekly fight window and the existing world
# battle flow finalizes it.  Legacy fixtures are untouched.
# ---------------------------------------------------------------------------
def _capital_war_open(st) -> bool:
    try:
        import capital_war as _cap
        return _cap.natural_requests_open(st.data, int(time.time()))
    except Exception as e:  # noqa: BLE001
        print("[capital_war gate] failed: %r" % (e,), flush=True)
        return False


def _gate_capital_war(srv, conn, req, orig):
    if not _capital_war_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


for _name in list(features.HANDLERS):
    if _name.startswith("req_capital_war_"):
        _wrap(_name, _gate_capital_war)


# ---------------------------------------------------------------------------
# Alliance Duel: client activity_prefab[2425001].open_condiftion = [1, 6]
# (Furnace >= 6) and the event is alliance-based -> natural accounts also need
# a real data.alliance (alliance_core).  Before that all req_alliance_duel_*
# return err_activity_not_open (12606) with no state/audit mutation.  The
# module's init payload/tick/on_progress are gated in alliance_duel.py as well.
# ---------------------------------------------------------------------------
DUEL_E_NOT_OPEN = 12606


def _alliance_duel_open(st) -> bool:
    try:
        import alliance_duel as _duel
        return _duel.natural_unlocked(st.data)
    except Exception as e:  # noqa: BLE001
        print("[alliance_duel gate] failed: %r" % (e,), flush=True)
        return False


def _gate_alliance_duel(srv, conn, req, orig):
    if not _alliance_duel_open(srv.state):
        return ok(code=DUEL_E_NOT_OPEN)
    return orig(srv, conn, req)


for _name in list(features.HANDLERS):
    if _name.startswith("req_alliance_duel_"):
        _wrap(_name, _gate_alliance_duel)


# ---------------------------------------------------------------------------
# Tundra/Frontier Trek (client ExpertTravel, module 44):
#   unlock_module_config[44] = BattleFieldDay >= 114 (server open day) AND
#   Furnace >= 25; plus guide ExpertTravel_Game_First (400039) step >= 1.
# Before that all travel_* request handlers return 3503 (no state/audit).
# ---------------------------------------------------------------------------
def _travel_open(st) -> bool:
    try:
        import travel as _travel
        return _travel.natural_unlocked(st.data, int(time.time()))
    except Exception as e:  # noqa: BLE001
        print("[travel gate] failed: %r" % (e,), flush=True)
        return False


def _gate_travel(srv, conn, req, orig):
    if not _travel_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") == "travel" and _name.startswith("req_"):
        _wrap(_name, _gate_travel)


# ---------------------------------------------------------------------------
# Arsenal League / Arsenal War: client arsenal_league / arsenalwar
# match_config.player_castlelv = 16 (Furnace >= 16) and alliance-based events
# (ArsenalWarHelper.GetArsenalWarActivityTabState / IsUnlockLegion,
# ArsenalLeagueCompetitionHelper.IsCanJoinCompetition / IsUnlockLegion).
# Natural accounts need Furnace >= 16 AND a real data.alliance; before that all
# arsenal_league / arsenal_war handlers (including spectator/guess/cheat-free
# request endpoints) return 3503 with no state/audit mutation.
# ---------------------------------------------------------------------------
def _arsenal_open(st) -> bool:
    try:
        import arsenal_league as _al
        import arsenal_war as _aw
        return bool(_al.natural_unlocked(st.data)) and bool(_aw.natural_unlocked(st.data))
    except Exception as e:  # noqa: BLE001
        print("[arsenal gate] failed: %r" % (e,), flush=True)
        return False


def _gate_arsenal(srv, conn, req, orig):
    if not _arsenal_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") in ("arsenal_league", "arsenal_war") and _name.startswith("req_"):
        _wrap(_name, _gate_arsenal)


# ---------------------------------------------------------------------------
# Alliance Showdown (client AllianceWarCtrl / showdown_config[1].player_level
# = 10): enrollment/UI requires Furnace >= 10 (AllianceWarHelper.GetRedPointEnroll)
# and a real alliance (AllianceCtrl.IsPlayerInAlliance).  Natural accounts get
# closed activity init pushes (endtime 0 -> IsOpenActivity false) and every
# req_alliance_showdown_* returns 3503 until Furnace >= 10 + data.alliance;
# tick stays silent and announces the active season once per cycle on unlock.
# ---------------------------------------------------------------------------
def _showdown_open(st) -> bool:
    try:
        import alliance_showdown as _sd
        return _sd.natural_unlocked(st.data)
    except Exception as e:  # noqa: BLE001
        print("[showdown gate] failed: %r" % (e,), flush=True)
        return False


def _gate_showdown(srv, conn, req, orig):
    if not _showdown_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") == "alliance_showdown" and _name.startswith("req_alliance_showdown_"):
        _wrap(_name, _gate_showdown)


# ---------------------------------------------------------------------------
# Arena SLG: client arena_slg_system_config[1].open_limit = [11, 64] ->
# LockConditionDefine BattleFieldDay (server open day) >= 64.  Before that all
# 12 req_arena_slg_* return 3503 with no state/audit mutation; the module
# itself also gates dispatch and sends closed init pushes (arena_type 1).
# ---------------------------------------------------------------------------
def _arena_slg_open(st) -> bool:
    try:
        import arena_slg as _aslg
        return _aslg.natural_unlocked(st.data, int(time.time()))
    except Exception as e:  # noqa: BLE001
        print("[arena_slg gate] failed: %r" % (e,), flush=True)
        return False


def _gate_arena_slg(srv, conn, req, orig):
    if not _arena_slg_open(srv.state):
        return ok(code=E_COND)
    return orig(srv, conn, req)


for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") == "arena_slg" and _name.startswith("req_arena_slg_"):
        _wrap(_name, _gate_arena_slg)

# --- generic features_more mock-event handlers are not real mechanics ------
# All handlers still owned by features_more are legacy generic family
# bookkeeping (fake scores/claims/records).  Natural accounts get 3503 instead
# of fabricated success.  Protocols with real config modules (arena, travel,
# pets, experts, events, ...) are owned by those modules and stay available.
for _name, _h in list(features.HANDLERS.items()):
    if getattr(_h, "__module__", "") == "features_more":
        _wrap(_name, _deny_cond)
