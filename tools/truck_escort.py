"""Tundra Trade Route / Truck Escort (activity_type 2426, 2426001 solo).

Config: tools/truck_escort_config.json (gen_truck_escort_config.py) from
client v1.35.46:
  * activity_prefab[2426001]: name truck_escort_ui_1, duration
    [86400, 86400, 100800, 72000] = 4 stages (preview 24h, trade 24h, trade
    28h, end 20h = 4 days); open_condition [1,6] (furnace lv 6).
    activity_prefab[2426002] (alliance_duel_id 2425001 multi-server variant):
    duration [5x86400, 100800, 72000] = 7 days.  Config tables for both are
    in the JSON; the single-kingdom natural server schedules 2426001.
  * truck_escort_config: 4 dispatches per stage (initial_drive_number), 2
    driving slots (meanwhile_drive_umber), 4 plunders per stage
    (plunder_number), suffer_plunder_number per quality (2; UR 1), invite
    assist limit 1 per stage, assist_reward_limit 3, assist slots
    (assist_number 10), plunder list 8 trucks / 3s refresh cooldown
    (plunder_list_number / plunder_list_cd), be_plundered_interval 600s,
    out_end_time 14400s (departures stop 4h before the last trade stage
    ends), cost_item 600061 x1 (refresh voucher), special_reward 734,
    unlock [1,12] (furnace lv 12 for dispatch/plunder/support actions).
  * truck_escort_quality: quality 2=N 3=R 4=SR 5=SSR 6=UR (formation
    2001..2005, UR suffer_plunder_number 1).
  * truck_escort_random: 6 quality-weight rows; row index = min(6,
    refreshes_done + 1); row 6 = SSR 10000 (5 non-guaranteed refreshes).
  * truck_escort_diamond_cost: 100/200/300/400/500 diamonds (101) for the
    1st..5th+ diamond refresh of a truck.
  * truck_escort_basis_reward: per activity/quality resource reward
    (102 food, 103 wood, 104 coal, 105 iron) + special resource 734.
  * truck_escort_random_reward: per activity/reward-group/quality/server-day
    condition -> grid_number, drop_confirm [drop_id, guaranteed draws],
    drop_random [drop_id, weight,...]; each draw rolls drop_conf[drop_id]
    rates [item, count, weight,...]. The slot split (drop_confirm[1] draws
    from the confirmed drop + grid_number - that many weighted random drop
    ids) is ESTIMATED (server-side generation is not in client config).
  * truck_escort_assist_reward: 5 rewards for support records.
  * truck_escort_route: 820 routes {time seconds, route fixed-obj ids};
    world_map_fixed_obj gives route start point.
  * client error codes 12681..12709 (err_truck_escort_*).

State data["truck_escort"]:
  activity_id, serial_no, cycle_start, stage, group_id, counters with their
  stage tags (send/plunder/assist), last_plunder_time, last_refresh_list,
  trucks {slot: truck}, next_truck_id, my_unit, helper_locks, assist_jobs,
  assist_records, arrival_records, plunder_records, battles, npc_pool,
  npc_list, filter, week_guide_done, settled.

Truck lifecycle: stage 1 preview -> no trucks; stage 2 (first trade day) spawns
slot 1..2 trucks rolled on quality_random row 1 with real basis/random reward
items; refresh_truck_reward (free first, expert free, item 600061, then
diamonds 100..500) rerolls quality/rewards with the SSR pity row table;
dispatch happens through the real `req_world_march` (type 23 truck_escort,
extra.event_id=activity_id, extra.param1=truck_id, extra.param2=supporter uid)
-> creates a real world march type 23 with `truck_escort` sub-struct, locks the
supporter unit, pushes notify_truck_escort_send_truck_info + world march add.
tick() completes arrived trucks (notify_refresh_truck_escort_info + world march
del), runs deterministic NPC predator checks on the player's driving trucks
(ESTIMATED: 2 checkpoints at 1/3 and 2/3 travel, raider quality by sha256,
raider power = truck power * {N:.5,R:.7,SR:.9,SSR:1.1}; a win steals 50% ceil
of every remaining basis/random stack), prunes expired NPC trucks and
completes assist jobs. take_truck_reward grants remaining basis+random items,
writes an arrival record and spawns a fresh truck in the slot. Entering the
end stage (stage N) auto-claims any arrived and driving trucks with audit
truck_escort_auto_claim (the end-stage UI has no claim button; mail is not
modeled); the cycle end settles leftovers the same way.

Plunder: the plunder list is a deterministic NPC pool (ESTIMATED simulated
other players: quality from quality_random row 1, real route time/start from
truck_escort_route, rewards from the real reward tables, power = player's best
reference power * {N:.45,R:.65,SR:.85,SSR:1.1}); NPC trucks are pushed as real
world march type 23 (notify_world_march_add) so the client can jump to them and
plunder_fight resolves by comparing the player's formation power (hero config
power + auto soldier free weights, ESTIMATED) with the NPC power. A win steals
50% ceil of each remaining basis/random stack (ESTIMATED share), grants it
immediately, bumps plunder_count and records plunder_records + battle_report
binary; a loss costs nothing but the be_plundered_interval cooldown. Support:
alliance members exist only as the player in the single-player alliance, so
when the player has an alliance the support list exposes 3 deterministic
virtual alliance-mate units (ESTIMATED) plus the player's own issued unit;
NPC trucks of allied "players" may hire the player's free assisting unit,
locking it until arrival and then paying one truck_escort_assist_reward row
(round-robin, max assist_reward_limit per stage) as an assist record.

Schedule is ESTIMATED (client config has no calendar anchor): 7-day cycle on
UTC server days anchored at open day 3; active on 4 consecutive server days
(stage 1 preview, stage 2 trade, stage 3 trade (28h, departures stop 4h before
its end), stage 4 end 20h). Days 1-2 / 7 of each cycle are gaps. Fresh natural
day-1 accounts (furnace 1) get no init push (needs furnace >= 6).

Legacy fixtures (no natural_start) delegate every request to its previously
captured handler; legacy accounts receive no truck init pushes.
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import time
from pathlib import Path

import arena
import event_force
import experts
import features
import live_state
from features import ok, push

MOCK_UID = int(features.MOCK_UID)
WORLD_KID = int(live_state.WORLD_KID)
ACTIVITY_ID = 2426001
ACTIVITY_TYPE = 2426

E_ITEM = 51
E_COND = 3503

E_NOT_ENOUGH_COUNT = 12681
E_NOT_IN_STAGE = 12682
E_NO_CONFIG = 12683
E_NO_TRUCK = 12684
E_TRUCK_NOT_FINISH = 12685
E_PLUNDER_INDEX = 12686
E_BATTLE_TIMEOUT = 12687
E_FIGHT_SELF = 12688
E_BE_PLUNDERED_MAX = 12689
E_LIST_EMPTY = 12690
E_ASSIST_SELF = 12691
E_NOT_SAME_ALLIANCE = 12692
E_MAX_ASSISTED = 12693
E_PACK_BATTLE = 12694
E_NO_TRUCK_INFO = 12695
E_NO_RECORD = 12696
E_TOO_FREQUENT = 12697
E_TRUCK_NO_ASSIST = 12698
E_ASSIST_INFO_ERR = 12699
E_NOT_SAME_GROUP = 12700
E_NOT_SAME_ACTIVITY = 12701
E_BE_PLUNDERED_SOON = 12702
E_REPORT_NOT_EXIST = 12703
E_CANT_SEND = 12704
E_VISIT_FAIL = 12705
E_ALREADY_SENT = 12706
E_NO_ROUTE = 12707
E_FIGHT_TOO_SOON = 12709

REQ_NAMES = (
    "req_truck_escort_fliter_kingdom_self",
    "req_truck_escort_refresh_truck_reward",
    "req_truck_escort_take_truck_reward",
    "req_truck_escort_get_truck_record",
    "req_truck_escort_new_plunder_list",
    "req_truck_escort_plunder_fight",
    "req_truck_escort_plunder_records",
    "req_truck_escort_plunder_battle_report",
    "req_truck_escort_refresh_plunder_list",
    "req_truck_escort_issue_assisting_unit",
    "req_truck_escort_modify_assisting_unit",
    "req_truck_escort_withdraw_assisting_unit",
    "watch_truck_escort_assisting_unit_list",
    "rsp_truck_escort_assisting_unit_list",
    "req_truck_escort_get_assist_info",
    "req_truck_escort_get_assist_unit",
    "req_truck_escort_get_truck_assist_formation",
    "req_truck_escort_get_other_truck_info",
    "req_truck_escort_new_enemy_list",
    "req_truck_escort_refresh_enemy_list",
    "req_cheat_truck_escort_modify_truck_info",
    "req_cheat_truck_escort_get_assisting_unit",
)
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_ORIG_WORLD_DETAIL = features.HANDLERS.get("req_world_march_detail")
_CFG = None
_RNG = random.Random()
_CFG_ARENA = None
_CFG_EXPERT = None

NPC_NAMES = (
    "FrostWolf", "IceBear", "SnowFox", "TundraOwl", "GlacierLynx", "PolarHawk",
    "WhiteStag", "NorthWind", "RimeFalcon", "BorealMoose",
)
HELPER_NAMES = (("Bjorn", "BJR"), ("Astrid", "AST"), ("Rurik", "RUR"))
NPC_HERO_IDS = (50000, 50002, 50003, 50004, 50005)


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "truck_escort_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _arena_cfg() -> dict:
    global _CFG_ARENA
    if _CFG_ARENA is None:
        p = Path(__file__).resolve().parent / "arena_config.json"
        try:
            _CFG_ARENA = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _CFG_ARENA = {"hero_power": {}}
    return _CFG_ARENA


def _expert_cfg() -> dict:
    global _CFG_EXPERT
    if _CFG_EXPERT is None:
        p = Path(__file__).resolve().parent / "expert_config.json"
        try:
            _CFG_EXPERT = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _CFG_EXPERT = {"skills": {}}
    return _CFG_EXPERT


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _now() -> int:
    return int(time.time())


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _furnace_lv(data: dict) -> int:
    b = ((data.get("buildings") or {}).get("301") or {})
    return _int(b.get("lv"), 0) if isinstance(b, dict) else 0


def _alliance(data: dict) -> dict | None:
    al = data.get("alliance")
    if isinstance(al, dict) and _int(al.get("aid")) > 0:
        return al
    return None


def _nickname(data: dict) -> str:
    return str(data.get("nickname") or "Dave")


def _server_day(data: dict, ts: int) -> int:
    import unlock_module
    return int(unlock_module.server_day(data, int(ts)))


def activity_open(data: dict) -> bool:
    if event_force.enabled(data) and _natural(data):
        return True
    c = config()
    act = (c.get("activities") or {}).get(str(ACTIVITY_ID)) or {}
    return _furnace_lv(data) >= _int(act.get("open_furnace"), 6)


def unlocked(data: dict) -> bool:
    if event_force.enabled(data) and _natural(data):
        return True
    c = config()
    return _furnace_lv(data) >= _int((c.get("rules") or {}).get("unlock_furnace"), 12)


def _system() -> dict:
    return config().get("system") or {}


def _suffer_max(quality: int) -> int:
    q = (config().get("qualities") or {}).get(str(int(quality))) or {}
    return max(1, _int(q.get("suffer_plunder_number"), _int(_system().get("suffer_plunder_number"), 2)))


# ---------------------------------------------------------------------------
# schedule (estimated) + activity info
# ---------------------------------------------------------------------------

def activity_cycle(data: dict, now: int | None = None) -> dict | None:
    """Active Tundra Trade Route cycle/stage or None in a gap/before anchor."""
    now = _now() if now is None else int(now)
    cfg = config()
    sch = cfg.get("schedule") or {}
    aid = _int(sch.get("activity_id"), ACTIVITY_ID)
    act = (cfg.get("activities") or {}).get(str(aid)) or {}
    dur = [_int(x) for x in (act.get("duration") or [86400, 86400, 100800, 72000])]
    if event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        ts = [int(start), int(start) + 1, int(end), int(end), int(end)]
        return {
            "id": int(aid), "serial_no": 1, "start": int(start), "end": int(end),
            "stage": 2, "stage_ts": ts, "stage_count": len(dur),
            "cur_stage_end_ts": int(end), "duration": dur,
        }
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or int(now)
    open_mid = created - (created % 86400)
    anchor = open_mid + (_int(sch.get("anchor_day"), 3) - 1) * 86400
    if now < anchor:
        return None
    cycle_sec = max(1, _int(sch.get("cycle_days"), 7)) * 86400
    idx = (now - anchor) // cycle_sec
    start = anchor + idx * cycle_sec
    off = now - start
    total = sum(dur)
    if off >= total:
        return None
    ts = [int(start)]
    acc = 0
    stage = 1
    found = False
    for i, d in enumerate(dur):
        acc += d
        ts.append(int(start + acc))
        if not found and off < acc:
            stage = i + 1
            found = True
    return {
        "id": int(aid),
        "serial_no": int(idx) + 1,
        "start": int(start),
        "end": int(start + total),
        "stage": int(stage),
        "stage_ts": ts,
        "stage_count": len(dur),
        "cur_stage_end_ts": int(ts[stage]),
        "duration": dur,
    }


def is_ongoing(cyc: dict | None) -> bool:
    if not cyc:
        return False
    n = _int(cyc.get("stage_count"), 4)
    return 2 <= _int(cyc.get("stage")) <= n - 1


def departure_end_ts(cyc: dict) -> int:
    """UTC timestamp after which new dispatches are refused for this stage."""
    stage = _int(cyc.get("stage"))
    n = _int(cyc.get("stage_count"), 4)
    end = _int(cyc["stage_ts"][stage])
    if stage == n - 1:  # last ongoing stage: stop out_end_time before its end
        end -= _int(_system().get("out_end_time"), 14400)
    return end


def _group_for_day(data: dict, aid: int, day: int) -> int:
    rows = (config().get("groups") or {}).get(str(int(aid))) or []
    for r in rows:
        if _int(r.get("lo")) <= day <= _int(r.get("hi")):
            return _int(r.get("group"), 1)
    return 1


def _group_id(data: dict, aid: int, ts: int) -> int:
    return _group_for_day(data, aid, _server_day(data, ts))


def _random_reward_group(aid: int) -> int:
    rg = (config().get("rules") or {}).get("random_reward_group") or {}
    return _int(rg.get(str(int(aid))), 1)


# ---------------------------------------------------------------------------
# expert effects (expert 7008 Truck Escort)
# ---------------------------------------------------------------------------

def _expert_active_lv(st, sid: int) -> int:
    root = st.data.get("experts")
    if not isinstance(root, dict):
        return 0
    rec = root.get("7008")
    if not isinstance(rec, dict) or _int(rec.get("level")) < 1:
        return 0
    if _int(rec.get("unlock_ts")) <= 0 and _int(rec.get("favour")) <= 0 and _int(rec.get("break_lv")) <= 0:
        return 0
    sk = (rec.get("skills") or {}).get(str(int(sid))) or {}
    return _int(sk.get("lv"))


def _expert_effect(st, effect_id: int):
    cfg = _expert_cfg()
    skills = cfg.get("skills") or {}
    for sid in (7008, 70081, 70082, 70083, 70084):
        lv = _expert_active_lv(st, sid)
        if lv <= 0:
            continue
        row = (((skills.get(str(sid)) or {}).get("levels") or {}).get(str(lv))) or {}
        for entry in (row.get("sp_buffs") or []):
            if isinstance(entry, list) and entry and _int(entry[0]) == int(effect_id):
                return entry
    return None


def _expert_free_refresh(st) -> int:
    entry = _expert_effect(st, 39)  # TRUCK_ESCORT_FREE_REFRESH_TRUCK
    return max(0, _int(entry[1])) if entry else 0


def _expert_reduce_time(st) -> int:
    entry = _expert_effect(st, 38)  # TRUCK_ESCORT_REDUCE_MARCH_TIME basis points
    return max(0, min(9000, _int(entry[1]))) if entry else 0


def _expert_drive_bonus(st) -> int:
    entry = _expert_effect(st, 43)  # TRUCK_ESCORT_STAGE_DRIVE_COUNT
    return max(0, _int(entry[1])) if entry else 0


def _max_depart(st) -> int:
    return max(1, _int(_system().get("initial_drive_number"), 4)) + _expert_drive_bonus(st)


# ---------------------------------------------------------------------------
# pair helpers / proto builders
# ---------------------------------------------------------------------------

def _norm_pairs(raw) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                out.append((_int(v.get("k", k)), _int(v.get("v"))))
            else:
                out.append((_int(k), _int(v)))
    elif isinstance(raw, list):
        for x in raw:
            if isinstance(x, dict):
                if "k" in x or "v" in x:
                    out.append((_int(x.get("k")), _int(x.get("v"))))
                else:
                    pos = _int(x.get("pos"))
                    hid = _int(x.get("hid", x.get("id", x.get("hero_id"))))
                    if pos > 0 and hid > 0:
                        out.append((pos, hid))
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                out.append((_int(x[0]), _int(x[1])))
    return [(k, v) for k, v in out if k > 0 and v > 0]


def _pairs_to_proto(pairs) -> list[dict]:
    return [{"k": _int(k), "v": _int(v)} for k, v in pairs if _int(k) > 0 and _int(v) > 0]


def _owned_heroes(data: dict) -> set[int]:
    heroes = data.get("heroes") or {}
    out = set()
    for k, v in heroes.items():
        if isinstance(v, dict):
            hid = _int(v.get("id") or k)
            if hid > 0 and _int(v.get("lev"), 1) > 0:
                out.add(hid)
    return out


def _hero_struct(data: dict, hid: int) -> dict:
    h = (data.get("heroes") or {}).get(str(_int(hid))) or {}
    if not isinstance(h, dict):
        h = {}
    return {
        "id": _int(hid),
        "lev": max(1, _int(h.get("lev"), 1)),
        "star": _int(h.get("star")),
        "skills": h.get("skills") if isinstance(h.get("skills"), list) else [],
        "recruit_ts": _int(h.get("recruit_ts")),
        "hint": bool(h.get("hint")),
        "elv": _int(h.get("elv")),
        "training_lev": _int(h.get("training_lev")),
    }


def _npc_hero_full(data: dict, hid: int, lev: int, star: int = 5) -> dict:
    h = (data.get("heroes") or {}).get(str(_int(hid)))
    if isinstance(h, dict) and _int(h.get("lev"), 0) > 0:
        hs = dict(h)
        hs["id"] = _int(hid)
        return hs
    return {"id": _int(hid), "lev": max(1, _int(lev, 30)), "star": int(star),
            "skills": [], "recruit_ts": 0, "hint": False, "elv": 0,
            "training_lev": 0}


def _auto_soldiers(data: dict) -> tuple[list[dict], int]:
    """Auto-assigned troops estimate: highest free_weight soldier per type up
    to arena troop_limit (500). Returns ([battle_soldier...], power)."""
    try:
        import arena_slg
        stypes = arena_slg._soldier_types()
        limit = _int(arena_slg._troop_limit(data), 500)
    except Exception:  # noqa: BLE001
        stypes, limit = {}, 500
    idle = ((data.get("soldiers") or {}).get("idle") or {})
    best: dict[int, tuple[int, int, int]] = {}
    for sid_s, cnt in idle.items():
        c = _int(cnt)
        info = stypes.get(str(_int(sid_s)))
        if c <= 0 or not isinstance(info, dict):
            continue
        t = _int(info.get("type"))
        w = _int(info.get("free_weight"))
        if t <= 0:
            continue
        cur = best.get(t)
        if cur is None or w > cur[1]:
            best[t] = (_int(sid_s), w, c)
    left = limit
    out: list[dict] = []
    power = 0
    for t in sorted(best):
        sid, w, cnt = best[t]
        take = min(cnt, left)
        if take <= 0:
            continue
        left -= take
        out.append({"id": sid, "star": 0, "count": take})
        power += take * w
    return out, power


def _formation_power(data: dict, hero_pairs) -> int:
    power = 0
    for _pos, hid in hero_pairs:
        power += int(arena.hero_power(data, hid))
    _sol, sp = _auto_soldiers(data)
    return int(power + sp)


def _npc_hero_power(lev: int, hids) -> int:
    temp = {"heroes": {str(h): {"id": int(h), "lev": max(1, int(lev)), "star": 5} for h in hids}}
    return int(sum(arena.hero_power(temp, h) for h in hids))


# ---------------------------------------------------------------------------
# rewards from real client config
# ---------------------------------------------------------------------------

def _weighted_pick(weights, rng: random.Random) -> int:
    total = sum(max(0, _int(w)) for _k, w in weights)
    if total <= 0:
        return 0
    roll = rng.random() * total
    acc = 0
    for k, w in weights:
        w = max(0, _int(w))
        if w <= 0:
            continue
        acc += w
        if roll < acc:
            return _int(k)
    return _int(weights[-1][0])


def _roll_quality(refreshes_before: int, rng: random.Random | None = None) -> int:
    rows = config().get("quality_random") or []
    if not rows:
        return 2
    max_ssr = _int(config().get("max_ssr_refresh_count"), 6)
    idx = min(len(rows), max(1, min(max_ssr, int(refreshes_before) + 1))) - 1
    weights = [(p[0], p[1]) for p in rows[idx]]
    q = _weighted_pick(weights, rng or _RNG)
    return q if 2 <= q <= 6 else 2


def _basis_items(aid: int, quality: int) -> list[dict]:
    row = ((config().get("basis_rewards") or {}).get(str(int(aid))) or {}).get(str(int(quality)))
    if not row:
        return []
    out = []
    for iid, cnt in (row.get("items") or []):
        if _int(iid) > 0 and _int(cnt) > 0:
            out.append({"id": _int(iid), "count": _int(cnt)})
    return out


def _random_reward_row(aid: int, quality: int, day: int) -> dict | None:
    rg = str(_random_reward_group(aid))
    q = str(int(quality))
    rows = (((config().get("random_rewards") or {}).get(str(int(aid))) or {}).get(rg) or {}).get(q) or []
    for r in rows:
        if _int(r.get("lo")) <= int(day) <= _int(r.get("hi")):
            return r
    return None


def _draw_drop(drop_id: int, rng: random.Random) -> tuple[int, int]:
    rates = (config().get("drops") or {}).get(str(int(drop_id))) or []
    # rates entries are [item, count, weight]
    choices = []
    for r in rates:
        if len(r) >= 3:
            choices.append((r[0], r[2]))
    if not choices:
        return 0, 0
    total = sum(max(0, _int(w)) for _i, w in choices)
    if total <= 0:
        return 0, 0
    roll = rng.random() * total
    acc = 0
    for r in rates:
        if len(r) < 3:
            continue
        item, cnt, w = _int(r[0]), _int(r[1]), max(0, _int(r[2]))
        if w <= 0:
            continue
        acc += w
        if roll < acc:
            return item, cnt
    r = rates[-1]
    return _int(r[0]), _int(r[1])


def _gen_random_items(data: dict, aid: int, quality: int, now: int,
                      rng: random.Random | None = None) -> list[dict]:
    """Generate random reward items from truck_escort_random_reward + drop_conf.

    ESTIMATED split: draw `drop_confirm[1]` (2) items from the confirmed drop
    id, then `grid_number - 2` items from drop_random weighted drop ids; each
    item rolls drop_conf[drop_id].rates [item, count, weight].
    """
    rng = rng or _RNG
    day = _server_day(data, int(now))
    row = _random_reward_row(aid, quality, day)
    if not row:
        return []
    grid = max(1, _int(row.get("grid_number"), 5))
    conf = row.get("drop_confirm") or [0, 0]
    conf_id = _int(conf[0]) if len(conf) > 0 else 0
    conf_cnt = max(0, _int(conf[1])) if len(conf) > 1 else 0
    conf_cnt = min(conf_cnt, grid)
    totals: dict[int, int] = {}
    order: list[int] = []

    def add(item: int, cnt: int) -> None:
        if item <= 0 or cnt <= 0:
            return
        if item not in totals:
            order.append(item)
            totals[item] = 0
        totals[item] += cnt

    for _ in range(conf_cnt):
        add(*_draw_drop(conf_id, rng))
    drops_w = [(p[0], p[1]) for p in (row.get("drop_random") or []) if len(p) >= 2]
    for _ in range(grid - conf_cnt):
        did = _weighted_pick(drops_w, rng)
        add(*_draw_drop(did, rng))
    return [{"id": i, "count": totals[i]} for i in sorted(order)]


def _agg_items(pairs) -> list[dict]:
    totals: dict[int, int] = {}
    for iid, cnt in pairs:
        iid, cnt = _int(iid), _int(cnt)
        if iid > 0 and cnt > 0:
            totals[iid] = totals.get(iid, 0) + cnt
    return [{"id": i, "count": totals[i]} for i in sorted(totals)]


def _items_to_pairs(items) -> list[list[int]]:
    return [[_int(x.get("id")), _int(x.get("count"))] for x in (items or [])
            if isinstance(x, dict) and _int(x.get("id")) > 0 and _int(x.get("count")) > 0]


def _share_half(items) -> tuple[list[dict], list[dict]]:
    """Stolen (50% ceil per stack) and remaining stacks (ESTIMATED share)."""
    stolen, rem = [], []
    for it in items or []:
        iid, cnt = _int(it.get("id")), _int(it.get("count"))
        if iid <= 0 or cnt <= 0:
            continue
        take = (cnt + 1) // 2
        take = min(cnt, take)
        if take > 0:
            stolen.append({"id": iid, "count": take})
        if cnt - take > 0:
            rem.append({"id": iid, "count": cnt - take})
    return stolen, rem


def _merge_items(base, extra) -> list[dict]:
    totals: dict[int, int] = {}
    for it in list(base or []) + list(extra or []):
        iid, cnt = _int(it.get("id")), _int(it.get("count"))
        if iid > 0 and cnt > 0:
            totals[iid] = totals.get(iid, 0) + cnt
    return [{"id": i, "count": totals[i]} for i in sorted(totals)]


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _new_state(data: dict, cyc: dict, now: int) -> dict:
    aid = _int(cyc["id"])
    stage = _int(cyc["stage"])
    return {
        "activity_id": aid,
        "serial_no": _int(cyc["serial_no"]),
        "cycle_start": _int(cyc["start"]),
        "stage": stage,
        "group_id": _group_id(data, aid, cyc["start"]),
        "send_count": 0, "send_stage": stage,
        "plunder_count": 0, "plunder_stage": stage,
        "assist_count": 0, "assist_stage": stage,
        "last_plunder_time": 0,
        "last_refresh_list": 0,
        "last_refresh_enemy_list": 0,
        "trucks": {},
        "next_truck_id": 1001,
        "my_unit": None,
        "helper_locks": {},
        "assist_jobs": [],
        "assist_records": [],
        "assist_rewards_stage": stage,
        "assist_rewards_count": 0,
        "assist_reward_seq": 0,
        "arrival_records": [],
        "plunder_records": [],
        "battles": {},
        "next_record_id": 1,
        "npc_pool": {},
        "npc_list": [],
        "npc_enemy_list": [],
        "npc_march_seq": 7000001,
        "npc_truck_seq": 5000001,
        "npc_list_seq": 0,
        "filter": {"fliter": False, "enemy_fliter": False},
        "week_guide_done": False,
        "settled": False,
    }


def _make_truck(st, s: dict, slot_id: int, now: int, quality: int | None = None,
                rng: random.Random | None = None) -> dict:
    rng = rng or _RNG
    data = st.data
    aid = _int(s.get("activity_id"), ACTIVITY_ID)
    q = _int(quality) if quality else _roll_quality(0, rng)
    tid = _int(s.get("next_truck_id"), 1001)
    s["next_truck_id"] = tid + 1
    al = _alliance(data)
    t = {
        "slot_id": int(slot_id),
        "id": tid,
        "quality": q,
        "basis_reward_items": _basis_items(aid, q),
        "random_reward_items": _gen_random_items(data, aid, q, now, rng),
        "march_info": {},
        "is_finish": False,
        "diamond_count": 0,
        "formation": {},
        "assist_uid": 0,
        "plundered_basis_items": [],
        "plundered_random_items": [],
        "predator_infos": [],
        "random_count": 0,
        "be_plundered": 0,
        "formation_info": {},
        "aid": _int(al.get("aid")) if al else 0,
        "free_random_count": 0,
        "extra_reward_items": [],
        "take_back_reward_items_array": [],
        "expert_items_array": [],
        "expert_quality_drop_id": 0,
        # internal
        "power": 0,
        "raid_checks": 0,
        "last_plundered_time": 0,
    }
    return t


def _spawn_truck_locked(st, s: dict, slot_id: int, now: int, quality: int | None = None,
                        rng: random.Random | None = None) -> dict:
    t = _make_truck(st, s, slot_id, now, quality, rng)
    s["trucks"][str(int(slot_id))] = t
    return t


def _public_truck(t: dict) -> dict:
    return {
        "slot_id": _int(t.get("slot_id")),
        "id": _int(t.get("id")),
        "quality": _int(t.get("quality")),
        "basis_reward_items": copy.deepcopy(t.get("basis_reward_items") or []),
        "random_reward_items": copy.deepcopy(t.get("random_reward_items") or []),
        "march_info": copy.deepcopy(t.get("march_info") or {}),
        "is_finish": bool(t.get("is_finish")),
        "diamond_count": _int(t.get("diamond_count")),
        "formation": copy.deepcopy(t.get("formation") or {}),
        "assist_uid": _int(t.get("assist_uid")),
        "plundered_basis_items": copy.deepcopy(t.get("plundered_basis_items") or []),
        "plundered_random_items": copy.deepcopy(t.get("plundered_random_items") or []),
        "predator_infos": copy.deepcopy(t.get("predator_infos") or []),
        "random_count": _int(t.get("random_count")),
        "be_plundered": _int(t.get("be_plundered")),
        "formation_info": copy.deepcopy(t.get("formation_info") or {}),
        "aid": _int(t.get("aid")),
        "free_random_count": _int(t.get("free_random_count")),
        "extra_reward_items": [],
        "take_back_reward_items_array": [],
        "expert_items_array": [],
        "expert_quality_drop_id": _int(t.get("expert_quality_drop_id")),
    }


def _state_for_cycle(data: dict, cyc: dict) -> dict | None:
    s = data.get("truck_escort")
    if isinstance(s, dict) and _int(s.get("serial_no")) == _int(cyc["serial_no"]) \
            and _int(s.get("cycle_start")) == _int(cyc["start"]):
        return s
    return None


def _act_payload(data: dict, now: int, s: dict | None = None) -> dict | None:
    cyc = activity_cycle(data, now)
    if cyc is None:
        return None
    st_ = _state_for_cycle(data, cyc)
    if st_ is not None and s is None:
        s = st_
    if s is not None and (_int(s.get("serial_no")) != _int(cyc["serial_no"])
                          or _int(s.get("cycle_start")) != _int(cyc["start"])):
        s = None
    stage = _int(cyc["stage"])
    aid = _int(cyc["id"])
    if s is not None:
        gid = _int(s.get("group_id"), 1)
        send_stage = _int(s.get("send_stage"), stage)
        send_count = _int(s.get("send_count")) if send_stage == stage else 0
        pl_stage = _int(s.get("plunder_stage"), stage)
        pl_count = _int(s.get("plunder_count")) if pl_stage == stage else 0
        as_stage = _int(s.get("assist_stage"), stage)
        as_count = _int(s.get("assist_count")) if as_stage == stage else 0
        trucks = [_public_truck(t) for _k, t in sorted(
            (s.get("trucks") or {}).items(), key=lambda kv: _int(kv[0])) if isinstance(t, dict)]
        my_unit = s.get("my_unit")
        assist_issued = bool(my_unit) and _int(my_unit.get("stage")) == stage
        payload = {
            "base": {"id": aid, "serial_no": _int(cyc["serial_no"]),
                     "cur_stage_idx": stage, "stage_ts": list(cyc["stage_ts"])},
            "plunder_count": pl_count,
            "count_refresh_stage": pl_stage if pl_stage else stage,
            "truck_infos": trucks,
            "group_id": gid,
            "send_truck_info": {"stage_index": send_stage if send_stage else stage,
                                 "count": send_count},
            "enemy": [],
            "assist_info": {"stage_idx": as_stage if as_stage else stage,
                             "assisted_count": as_count},
            "last_refresh_list": _int(s.get("last_refresh_list")),
            "group_kids": [],
            "exist_assist": assist_issued,
            "is_finish_refresh_quality_guide": bool(s.get("week_guide_done")),
            "assisting_issued": assist_issued,
            "last_plunder_time": _int(s.get("last_plunder_time")),
            "last_refresh_enemy_list": _int(s.get("last_refresh_enemy_list")),
            "redpoint_info": [],
            "expert_total_take_truck_reward_count": 0,
            "expert_refresh_quality_count": 0,
        }
    else:
        payload = {
            "base": {"id": aid, "serial_no": _int(cyc["serial_no"]),
                     "cur_stage_idx": stage, "stage_ts": list(cyc["stage_ts"])},
            "plunder_count": 0,
            "count_refresh_stage": stage,
            "truck_infos": [],
            "group_id": _group_id(data, aid, cyc["start"]),
            "send_truck_info": {"stage_index": stage, "count": 0},
            "enemy": [],
            "assist_info": {"stage_idx": stage, "assisted_count": 0},
            "last_refresh_list": 0,
            "group_kids": [],
            "exist_assist": False,
            "is_finish_refresh_quality_guide": False,
            "assisting_issued": False,
            "last_plunder_time": 0,
            "last_refresh_enemy_list": 0,
            "redpoint_info": [],
            "expert_total_take_truck_reward_count": 0,
            "expert_refresh_quality_count": 0,
        }
    return payload


# ---------------------------------------------------------------------------
# alliance helpers / assisting units (simulated for single-player alliances)
# ---------------------------------------------------------------------------

def _ally_helpers(data: dict, s: dict | None, now: int) -> list[dict]:
    al = _alliance(data)
    if not al:
        return []
    aid = _int(al.get("aid"))
    abbr = str(al.get("abbr") or "ALLY")
    flv = _furnace_lv(data)
    lev = max(10, min(80, flv if flv > 0 else 30))
    locks = (s or {}).get("helper_locks") or {}
    out = []
    for i in range(3):
        uid = 200310001 + (aid % 1000) * 10 + i
        hids = [NPC_HERO_IDS[(i + j) % len(NPC_HERO_IDS)] for j in range(3)]
        hero_map = [{"pos": p + 1, "hid": hid} for p, hid in enumerate(hids)]
        power = _npc_hero_power(lev, hids) + 300 * 108
        lock = locks.get(str(uid))
        locked = isinstance(lock, dict) and _int(lock.get("finish_ts")) > int(now)
        out.append({
            "uid": uid,
            "name": HELPER_NAMES[i][0],
            "abbr": abbr,
            "aid": aid,
            "lev": lev,
            "hero_map": hero_map,
            "soldier_map": [{"id": 10100, "star": 0, "count": 100},
                            {"id": 20100, "star": 0, "count": 100},
                            {"id": 30100, "star": 0, "count": 100}],
            "power": int(power),
            "lock_uid": _int(lock.get("lock_uid")) if locked else 0,
            "finish_ts": _int(lock.get("finish_ts")) if locked else 0,
            "count": 0,
            "quality": 0,
        })
    return out


def _helper_unit_proto(h: dict) -> dict:
    return {
        "uid": _int(h["uid"]),
        "hero_map": [{"pos": int(e["pos"]), "hero": {
            "id": int(e["hid"]), "star": 5, "lev": int(h.get("lev", 30)), "training_lev": 0}}
            for e in (h.get("hero_map") or [])],
        "power": _int(h.get("power")),
        "lock_uid": _int(h.get("lock_uid")),
        "finish_ts": _int(h.get("finish_ts")),
        "count": _int(h.get("count")),
        "soldier_map": copy.deepcopy(h.get("soldier_map") or []),
        "quality": _int(h.get("quality")),
        "expert_info": [],
    }


def _helper_formation_proto(data: dict, h: dict) -> dict:
    return {
        "hero_map": [{"pos": int(e["pos"]),
                      "hero": _npc_hero_full(data, int(e["hid"]), int(h.get("lev", 30)), 5)}
                     for e in (h.get("hero_map") or [])],
        "soldier_map": copy.deepcopy(h.get("soldier_map") or []),
        "power": _int(h.get("power")),
    }


def _my_unit_proto(data: dict, unit: dict | None) -> dict:
    if not isinstance(unit, dict):
        return {}
    out_heroes = []
    for e in (unit.get("hero_map") or []):
        hid = _int(e.get("hid"))
        hs = _hero_struct(data, hid)
        out_heroes.append({"pos": _int(e.get("pos")), "hero": {
            "id": hid, "star": _int(hs.get("star")), "lev": _int(hs.get("lev"), 1),
            "training_lev": _int(hs.get("training_lev"))}})
    return {
        "uid": MOCK_UID,
        "hero_map": out_heroes,
        "power": _int(unit.get("power")),
        "lock_uid": _int(unit.get("lock_uid")),
        "finish_ts": _int(unit.get("finish_ts")),
        "count": _int(unit.get("count")),
        "soldier_map": copy.deepcopy(unit.get("soldier_map") or []),
        "quality": _int(unit.get("quality")),
        "expert_info": [],
    }


def _unit_power(data: dict, hero_pairs, soldier_map) -> int:
    power = _formation_power(data, hero_pairs)
    if not soldier_map:
        return power
    # _formation_power already adds auto troops; if explicit soldiers given use hero sum instead
    hero_sum = sum(int(arena.hero_power(data, hid)) for _p, hid in hero_pairs)
    sol_power = 0
    try:
        import arena_slg
        stypes = arena_slg._soldier_types()
        for s in soldier_map:
            info = stypes.get(str(_int(s.get("id")))) or {}
            sol_power += _int(s.get("count")) * _int(info.get("free_weight"))
    except Exception:  # noqa: BLE001
        sol_power = 0
    return int(hero_sum + sol_power)


def _current_my_unit(s: dict | None, stage: int) -> dict | None:
    if not isinstance(s, dict):
        return None
    u = s.get("my_unit")
    if isinstance(u, dict) and _int(u.get("stage")) == int(stage):
        return u
    return None


# ---------------------------------------------------------------------------
# NPC pool generation (simulated other players, ESTIMATED)
# ---------------------------------------------------------------------------

def _player_reference_power(st) -> int:
    data = st.data
    heroes = []
    for k, h in (data.get("heroes") or {}).items():
        if isinstance(h, dict):
            hid = _int(h.get("id") or k)
            if hid > 0:
                heroes.append((int(arena.hero_power(data, hid)), hid))
    heroes.sort(reverse=True)
    top = [(i + 1, hid) for i, (_p, hid) in enumerate(heroes[:3])]
    if not top:
        return 1000
    return max(1000, _formation_power(data, top))


def _npc_scale(quality: int) -> float:
    return {2: 0.45, 3: 0.65, 4: 0.85, 5: 1.10, 6: 1.30}.get(int(quality), 0.5)


def _npc_march_dict(data: dict, e: dict, group_id: int) -> dict:
    x, y = _int((e.get("startpoint") or {}).get("x")), _int((e.get("startpoint") or {}).get("y"))
    quality = _int(e.get("quality"), 2)
    fid = _int((((config().get("qualities") or {}).get(str(quality)) or {}).get("formation_id")), 2001)
    return {
        "id": _int(e["id"]),
        "owner": _int(e["uid"]),
        "startpoint": {"x": x, "y": y},
        "endpoint": {"x": x, "y": y},
        "move_startpoint": {"x": float(x), "y": float(y)},
        "move_endpoint": {"x": float(x), "y": float(y)},
        "move_split_segment": [],
        "starttime": _int(e["starttime"]),
        "endtime": _int(e["endtime"]),
        "state": 2,
        "type": 23,
        "squad_list": {
            "id": 1,
            "hero_id": [{"k": p, "v": hid} for p, hid in (e.get("hero_pairs") or [])],
            "soldier": [{"id": _int(s["id"]), "count": _int(s["count"]), "minor_wound": 0}
                        for s in (e.get("soldier_map") or [])],
        },
        "formationid": fid,
        "target_type": 0,
        "aid": _int(e.get("aid")),
        "battletime": 0,
        "kid": _int(e.get("kid"), WORLD_KID),
        "world_kid": WORLD_KID,
        "truck_escort": {
            "route_id": _int(e.get("route_id"), 1),
            "quality": quality,
            "start_time": _int(e["starttime"]),
            "end_time": _int(e["endtime"]),
            "start_point": {"x": x, "y": y},
            "be_plundered": _int(e.get("be_plundered")),
            "activity_id": _int(e.get("activity_id"), ACTIVITY_ID),
            "truck_id": _int(e.get("truck_id")),
        },
    }


def _npc_cover(e: dict) -> dict:
    return {
        "kid": _int(e.get("kid"), WORLD_KID),
        "uid": _int(e.get("uid")),
        "id": _int(e.get("id")),
        "quality": _int(e.get("quality"), 2),
        "abbr": str(e.get("abbr") or ""),
        "name": str(e.get("name") or ""),
        "endtime": _int(e.get("endtime")),
        "starttime": _int(e.get("starttime")),
        "route_id": _int(e.get("route_id"), 1),
        "startpoint": copy.deepcopy(e.get("startpoint") or {"x": 0, "y": 0}),
        "be_plundered": _int(e.get("be_plundered")),
        "owner_kid": _int(e.get("owner_kid"), WORLD_KID),
        "aid": _int(e.get("aid")),
    }


def _generate_npc_list_locked(st, s: dict, now: int, res: dict) -> None:
    """Create a fresh plunder list (8 simulated trucks) + matching world
    marches; clean up the previous list's marches first."""
    data = st.data
    aid = _int(s.get("activity_id"), ACTIVITY_ID)
    # delete previous NPC marches from client world map
    for old in s.get("npc_list") or []:
        if isinstance(old, dict):
            res["pushes"].append(("notify_world_march_del", {
                "id": _int(old.get("id")), "owner": _int(old.get("uid")),
                "type": 23, "kid": _int(old.get("kid"), WORLD_KID)}))
    s["npc_pool"] = {}
    s["npc_list"] = []
    seq = _int(s.get("npc_list_seq")) + 1
    s["npc_list_seq"] = seq
    rng = random.Random(90001 * _int(s.get("serial_no"), 1) + 131 * _int(s.get("stage"), 1) + 17 * seq)
    routes = config().get("routes") or []
    if not routes:
        return
    count = max(1, _int(_system().get("plunder_list_number"), 8))
    ref_power = _player_reference_power(st)
    al = _alliance(data)
    ally_aid = _int(al.get("aid")) if al else 0
    helpers = _ally_helpers(data, s, now)
    flv = _furnace_lv(data)
    lev = max(10, min(80, flv if flv > 0 else 30))
    day = _server_day(data, now)
    for i in range(count):
        mid = _int(s.get("npc_march_seq"), 7000001)
        s["npc_march_seq"] = mid + 1
        tid = _int(s.get("npc_truck_seq"), 5000001)
        s["npc_truck_seq"] = tid + 1
        q = _roll_quality(0, rng)
        ridx = rng.randrange(len(routes))
        route = routes[ridx]
        total = max(60, _int(route.get("time"), 3600))
        remain = rng.randint(max(300, total // 4), max(600, total - 300))
        endtime = int(now) + remain
        starttime = endtime - total
        hids = [NPC_HERO_IDS[(i + j) % len(NPC_HERO_IDS)] for j in range(3)]
        hero_pairs = [(p + 1, hid) for p, hid in enumerate(hids)]
        soldiers = [{"id": 10100, "star": 0, "count": 100},
                    {"id": 20100, "star": 0, "count": 100},
                    {"id": 30100, "star": 0, "count": 100}]
        # allied "player" entry 0 when alliance exists (can hire my unit)
        if ally_aid and i == 0 and helpers:
            uid = _int(helpers[0]["uid"])
            name, abbr, eaid = helpers[0]["name"], helpers[0]["abbr"], ally_aid
        else:
            uid = 200420000 + ((mid * 37) % 900000)
            name = NPC_NAMES[(mid + i) % len(NPC_NAMES)] + str((mid % 90) + 10)
            abbr = name[:3].upper()
            eaid = 10002 + (i % 5) * 7
        power = int(ref_power * _npc_scale(q) * (0.9 + 0.2 * rng.random()))
        e = {
            "id": mid,
            "truck_id": tid,
            "uid": uid,
            "kid": WORLD_KID,
            "owner_kid": WORLD_KID,
            "aid": eaid,
            "name": name,
            "abbr": abbr,
            "quality": q,
            "activity_id": aid,
            "route_id": ridx + 1,
            "startpoint": dict(route.get("start") or {"x": 0, "y": 0}),
            "starttime": starttime,
            "endtime": endtime,
            "total_time": total,
            "be_plundered": 0,
            "last_plundered_time": 0,
            "basis_reward_items": _basis_items(aid, q),
            "random_reward_items": _gen_random_items(data, aid, q, now, rng),
            "plundered_basis_items": [],
            "plundered_random_items": [],
            "predator_infos": [],
            "hero_pairs": hero_pairs,
            "soldier_map": soldiers,
            "hero_level": lev,
            "power": max(100, power),
            "assist_uid": 0,
            "uses_my_unit": False,
        }
        s["npc_pool"][str(mid)] = e
        s["npc_list"].append(_npc_cover(e))
    # my assisting unit hired by the allied NPC truck (if free & reward cap ok)
    unit = s.get("my_unit")
    if ally_aid and isinstance(unit, dict) and _int(unit.get("stage")) == _int(s.get("stage")):
        locked = _int(unit.get("lock_uid")) > 0 and _int(unit.get("finish_ts")) > int(now)
        _reset_assist_reward_stage(s, _int(s.get("stage")))
        can = (not locked) and _int(s.get("assist_rewards_count")) < _int(_system().get("assist_reward_limit"), 3)
        if can:
            pool = list(s["npc_pool"].values())
            target = next((e for e in pool if _int(e.get("aid")) == ally_aid), None)
            if target is not None:
                target["assist_uid"] = MOCK_UID
                target["uses_my_unit"] = True
                unit["lock_uid"] = _int(target["uid"])
                unit["finish_ts"] = _int(target["endtime"])
                job = {
                    "owner_uid": _int(target["uid"]),
                    "owner_name": str(target.get("name") or ""),
                    "kid": _int(target.get("kid"), WORLD_KID),
                    "truck_id": _int(target["truck_id"]),
                    "mid": _int(target["id"]),
                    "quality": _int(target.get("quality"), 2),
                    "endtime": _int(target["endtime"]),
                    "reward_index": _int(s.get("assist_reward_seq")),
                }
                s["assist_reward_seq"] = _int(s.get("assist_reward_seq")) + 1
                s["assist_jobs"].append(job)
                # lock shows on the cover? cover has no assist field; support
                # list / get_assist_unit reflect it.
    for e in s["npc_pool"].values():
        res["pushes"].append(("notify_world_march_add",
                              {"march": _npc_march_dict(data, e, _int(s.get("group_id"), 1)),
                               "kid": WORLD_KID}))


def _reset_assist_reward_stage(s: dict, stage: int) -> None:
    if _int(s.get("assist_rewards_stage")) != int(stage):
        s["assist_rewards_stage"] = int(stage)
        s["assist_rewards_count"] = 0


# ---------------------------------------------------------------------------
# shared sync / settlement / tick
# ---------------------------------------------------------------------------

def _grant(st, items, reason: str):
    pairs = _items_to_pairs(items)
    if not pairs:
        return [], [], []
    return experts._grant_pairs(st, pairs, reason)


def _merge_adds(rows) -> list:
    total: dict[int, int] = {}
    order: list[int] = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        iid, cnt = _int(r.get("id")), _int(r.get("count"))
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in total:
            order.append(iid)
            total[iid] = 0
        total[iid] += cnt
    return [{"id": i, "count": total[i]} for i in order]


def _push_grants(srv, conn, res_add, bag_add) -> None:
    res_add = _merge_adds(res_add)
    bag_add = _merge_adds(bag_add)
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def _emit(srv, conn, res: dict) -> None:
    for name, data in res.get("pushes") or []:
        push(srv, conn, name, data)
    _push_grants(srv, conn, res.get("res_add") or [], res.get("bag_add") or [])


def _assist_formation_for_truck(st, s: dict, truck: dict, now: int) -> dict:
    """truck_assist_formation_info for a truck with assist_uid (helper unit)."""
    au = _int(truck.get("assist_uid"))
    if au <= 0 or au == MOCK_UID:
        return {}
    for h in _ally_helpers(st.data, s, now):
        if _int(h["uid"]) == au:
            return _helper_formation_proto(st.data, h)
    return {}


def _trim_predators(truck: dict) -> None:
    infos = truck.get("predator_infos") or []
    if not infos:
        return
    wins = [x for x in infos if isinstance(x, dict) and x.get("success")]
    fails = [x for x in infos if isinstance(x, dict) and not x.get("success")]
    max_w = 6
    max_f = 6
    if len(wins) > max_w:
        wins = wins[-max_w:]
    if len(fails) > max_f:
        fails = fails[-max_f:]
    # keep chronological order of kept items
    kept_ids = {id(x) for x in wins + fails}
    truck["predator_infos"] = [x for x in infos if id(x) in kept_ids]


def _claim_truck_locked(st, s: dict, truck: dict, now: int, reason: str,
                        res: dict, audit_action: str) -> dict:
    """Grant remaining truck rewards, write arrival record, remove the truck
    and spawn a fresh one in the same slot (except in end stage)."""
    data = st.data
    aid = _int(s.get("activity_id"), ACTIVITY_ID)
    q = _int(truck.get("quality"), 2)
    basis = copy.deepcopy(truck.get("basis_reward_items") or [])
    rnd = copy.deepcopy(truck.get("random_reward_items") or [])
    grant_items = basis + rnd
    out, res_add, bag_add = _grant(st, grant_items, reason)
    res["res_add"].extend(res_add)
    res["bag_add"].extend(bag_add)
    mi = truck.get("march_info") or {}
    begin = _int(mi.get("begin_time")) if mi else _int(now)
    total = _int(mi.get("total_time")) if mi else 0
    end_time = (begin + total) if mi else _int(now)
    form_info = truck.get("formation_info") or _assist_formation_for_truck(st, s, truck, now)
    rec = {
        "id": _int(truck.get("id")),
        "begin_time": begin,
        "quality": q,
        "basis_reward_items": basis,
        "random_reward_items": rnd,
        "formation": copy.deepcopy(form_info) if isinstance(form_info, dict) else {},
        "assist_uid": _int(truck.get("assist_uid")),
        "predator_infos": copy.deepcopy(truck.get("predator_infos") or []),
        "plundered_basis_items": copy.deepcopy(truck.get("plundered_basis_items") or []),
        "plundered_random_items": copy.deepcopy(truck.get("plundered_random_items") or []),
        "end_time": end_time,
        "extra_reward_items": [],
        "take_back_reward_items_array": [],
        "expert_items_array": [],
        "expert_quality_drop_id": _int(truck.get("expert_quality_drop_id")),
    }
    recs = s.setdefault("arrival_records", [])
    recs.append(rec)
    if len(recs) > 50:
        del recs[:-50]
    slot_id = _int(truck.get("slot_id"), 1)
    s["trucks"].pop(str(slot_id), None)
    cyc = activity_cycle(data, now)
    stage = _int(s.get("stage"))
    nstage = _int((cyc or {}).get("stage_count"), 4)
    new_truck = None
    if cyc is not None and 2 <= stage <= nstage - 1:
        new_truck = _spawn_truck_locked(st, s, slot_id, now)
    st.audit(audit_action, category="truck_escort",
             before={"truck_id": _int(truck.get("id")), "slot_id": slot_id,
                     "quality": q, "basis": truck.get("basis_reward_items"),
                     "random": truck.get("random_reward_items")},
             after={"truck_id": _int(new_truck.get("id")) if new_truck else 0,
                    "granted": out, "record_id": rec["id"]},
             detail={"serial_no": _int(s.get("serial_no")), "stage": stage,
                     "assist_uid": _int(truck.get("assist_uid")),
                     "plundered": rec["plundered_basis_items"] + rec["plundered_random_items"]})
    try:
        import puzzle as _puzzle
        _puzzle.on_event(st, "truck_escort", 1, now)
    except Exception:  # noqa: BLE001
        pass
    return {"record": rec, "granted": out, "out": out, "basis": basis,
            "random": rnd, "new_truck": new_truck, "formation_info": form_info}


def _complete_assist_job_locked(st, s: dict, job: dict, now: int, res: dict) -> None:
    unit = s.get("my_unit")
    if isinstance(unit, dict):
        if _int(unit.get("lock_uid")) == _int(job.get("owner_uid")):
            unit["lock_uid"] = 0
            unit["finish_ts"] = 0
        unit["count"] = _int(unit.get("count")) + 1
    rows = config().get("assist_rewards") or []
    reward = rows[_int(job.get("reward_index")) % len(rows)] if rows else []
    items = [{"id": _int(p[0]), "count": _int(p[1])} for p in reward if len(p) >= 2]
    out, res_add, bag_add = _grant(st, items, "truck_escort_assist_reward")
    res["res_add"].extend(res_add)
    res["bag_add"].extend(bag_add)
    _reset_assist_reward_stage(s, _int(s.get("stage")))
    stage_job = _int(job.get("stage"), _int(s.get("stage")))
    if stage_job == _int(s.get("stage")):
        s["assist_rewards_count"] = _int(s.get("assist_rewards_count")) + 1
    rec = {
        "uid": _int(job.get("owner_uid")),
        "time": _int(now),
        "quality": _int(job.get("quality"), 2),
        "reward_items": items,
        "truck_id": _int(job.get("truck_id")),
        "kid": _int(job.get("kid"), WORLD_KID),
        "is_lose": False,
    }
    recs = s.setdefault("assist_records", [])
    recs.append(rec)
    if len(recs) > 50:
        del recs[:-50]
    res["changed"] = True
    st.audit("truck_escort_assist_reward", category="truck_escort",
             before={"job": copy.deepcopy(job), "assist_records": len(recs) - 1},
             after={"assist_records": len(recs), "record": rec},
             detail={"reward_index": _int(job.get("reward_index")),
                     "granted": out, "reason": "npc_alliance_truck_hired_unit"})


def _maybe_raid_locked(st, s: dict, truck: dict, now: int, res: dict) -> None:
    """Deterministic NPC predator checkpoints on my driving truck (ESTIMATED)."""
    mi = truck.get("march_info") or {}
    if not mi or truck.get("is_finish"):
        return
    total = max(1, _int(mi.get("total_time"), 1))
    begin = _int(mi.get("begin_time"), now)
    checks = _int(truck.get("raid_checks"))
    if checks >= 2:
        return
    check_ts = begin + total * (checks + 1) // 3
    if now < check_ts:
        return
    truck["raid_checks"] = checks + 1
    q = _int(truck.get("quality"), 2)
    if _int(truck.get("be_plundered")) >= _suffer_max(q):
        return
    cd = _int(_system().get("be_plundered_interval"), 600)
    if _int(truck.get("last_plundered_time")) > 0 and now < _int(truck.get("last_plundered_time")) + cd:
        return
    h = hashlib.sha256(("%s:%s:%s:%s" % (_int(mi.get("march_id")), checks,
                                       _int(s.get("serial_no")), _int(s.get("cycle_start")))).encode()).hexdigest()
    roll = int(h[:8], 16) % 10000
    if roll < 5000:
        rq = 2
    elif roll < 8500:
        rq = 3
    elif roll < 9500:
        rq = 4
    else:
        rq = 5
    rng = random.Random(int(h[8:16], 16))
    ref_power = _player_reference_power(st)
    raider_power = int(ref_power * _npc_scale(rq) * (0.9 + 0.2 * rng.random()))
    my_power = _int(truck.get("power"))
    success = raider_power > my_power and my_power > 0
    aid = _int(s.get("activity_id"), ACTIVITY_ID)
    hids = [NPC_HERO_IDS[(rq + j) % len(NPC_HERO_IDS)] for j in range(3)]
    lev = max(10, min(80, _furnace_lv(st.data) or 30))
    hero_map = [{"pos": p + 1,
                 "hero": _npc_hero_full(st.data, hid, lev, 5)} for p, hid in enumerate(hids)]
    stolen_b: list[dict] = []
    stolen_r: list[dict] = []
    if success:
        stolen_b, rem_b = _share_half(truck.get("basis_reward_items") or [])
        stolen_r, rem_r = _share_half(truck.get("random_reward_items") or [])
        truck["basis_reward_items"] = rem_b
        truck["random_reward_items"] = rem_r
        truck["plundered_basis_items"] = _merge_items(truck.get("plundered_basis_items") or [], stolen_b)
        truck["plundered_random_items"] = _merge_items(truck.get("plundered_random_items") or [], stolen_r)
        truck["be_plundered"] = _int(truck.get("be_plundered")) + 1
    truck["last_plundered_time"] = int(now)
    r_uid = 200430000 + (int(h[16:22], 16) % 500000)
    pi = {
        "uid": r_uid,
        "success": bool(success),
        "hero_map": hero_map,
        "power": raider_power,
        "id": r_uid,
        "time": int(now),
        "plundered_basis_items": stolen_b,
        "plundered_random_items": stolen_r,
        "kid": WORLD_KID,
        "take_back_reward_items": {},
        "expert_items": {},
    }
    infos = truck.setdefault("predator_infos", [])
    infos.append(pi)
    _trim_predators(truck)
    res["pushes"].append(("notify_truck_escort_truck_predator_info", {
        "activity_id": aid,
        "id": _int(truck.get("id")),
        "basis_reward_items": copy.deepcopy(truck.get("basis_reward_items") or []),
        "random_reward_items": copy.deepcopy(truck.get("random_reward_items") or []),
        "plundered_basis_items": copy.deepcopy(truck.get("plundered_basis_items") or []),
        "plundered_random_items": copy.deepcopy(truck.get("plundered_random_items") or []),
        "predator_info": pi,
        "be_plundered": _int(truck.get("be_plundered")),
        "take_back_reward_items_array": [],
        "expert_items_array": [],
    }))
    res["changed"] = True
    st.audit("truck_escort_be_plundered", category="truck_escort",
             before={"truck_id": _int(truck.get("id")), "be_plundered": _int(truck.get("be_plundered")) - (1 if success else 0)},
             after={"truck_id": _int(truck.get("id")),
                    "be_plundered": _int(truck.get("be_plundered")),
                    "basis": truck.get("basis_reward_items"),
                    "random": truck.get("random_reward_items")},
             detail={"success": bool(success), "raider_uid": r_uid,
                     "raider_quality": rq, "raider_power": raider_power,
                     "my_power": my_power, "stolen_basis": stolen_b,
                     "stolen_random": stolen_r, "stolen_granted": False,
                     "estimated": True, "checkpoint": checks})


def _finalize_old_cycle_locked(st, s: dict, now: int, res: dict, reason: str) -> None:
    """Claim all remaining trucks and finish jobs when the event closes."""
    data = st.data
    if s.get("settled"):
        return
    # complete pending assist jobs first
    jobs = list(s.get("assist_jobs") or [])
    s["assist_jobs"] = []
    for job in jobs:
        if isinstance(job, dict):
            _complete_assist_job_locked(st, s, job, now, res)
    granted_all = []
    removed = []
    for _slot, truck in list((s.get("trucks") or {}).items()):
        if not isinstance(truck, dict):
            continue
        mi = truck.get("march_info") or {}
        if mi and not truck.get("is_finish"):
            mid = _int(mi.get("march_id"))
            if mid:
                removed.append(mid)
                (st.data.get("world", {}).get("marches") or {}).pop(str(mid), None)
            truck["is_finish"] = True
        if (truck.get("basis_reward_items") or []) or (truck.get("random_reward_items") or []):
            out, res_add, bag_add = _grant(
                st, (truck.get("basis_reward_items") or []) + (truck.get("random_reward_items") or []),
                "truck_escort_cycle_settle")
            res["res_add"].extend(res_add)
            res["bag_add"].extend(bag_add)
            granted_all.extend(out)
    for mid in removed:
        res["pushes"].append(("notify_world_march_del", {
            "id": _int(mid), "owner": MOCK_UID, "type": 23, "kid": WORLD_KID}))
        res["pushes"].append(("notify_player_march_del", {
            "id": _int(mid), "type": 23, "ret_code": 0, "kid": WORLD_KID}))
    s["trucks"] = {}
    s["helper_locks"] = {}
    s["my_unit"] = None
    if s.get("npc_list"):
        for old in s.get("npc_list") or []:
            if isinstance(old, dict):
                res["pushes"].append(("notify_world_march_del", {
                    "id": _int(old.get("id")), "owner": _int(old.get("uid")),
                    "type": 23, "kid": _int(old.get("kid"), WORLD_KID)}))
    s["npc_pool"] = {}
    s["npc_list"] = []
    s["settled"] = True
    res["changed"] = True
    st.audit("truck_escort_cycle_settle", category="truck_escort",
             before={"serial_no": _int(s.get("serial_no")), "settled": False},
             after={"serial_no": _int(s.get("serial_no")), "settled": True},
             detail={"reason": reason, "granted": granted_all,
                     "removed_marches": removed})


def _auto_claim_trucks_locked(st, s: dict, now: int, res: dict, reason: str) -> None:
    """End stage / close: auto-claim all arrived or driving trucks."""
    data = st.data
    for _slot, truck in list((s.get("trucks") or {}).items()):
        if not isinstance(truck, dict):
            continue
        mi = truck.get("march_info") or {}
        if mi and not truck.get("is_finish"):
            mid = _int(mi.get("march_id"))
            truck["is_finish"] = True
            if mid:
                (st.data.get("world", {}).get("marches") or {}).pop(str(mid), None)
                res["pushes"].append(("notify_world_march_del", {
                    "id": _int(mid), "owner": MOCK_UID, "type": 23, "kid": WORLD_KID}))
                res["pushes"].append(("notify_player_march_del", {
                    "id": _int(mid), "type": 23, "ret_code": 0, "kid": WORLD_KID}))
        if (truck.get("basis_reward_items") or []) or (truck.get("random_reward_items") or []):
            _claim_truck_locked(st, s, truck, now, "truck_escort_auto_claim", res,
                                "truck_escort_auto_claim")
    # clear any leftover slots/trucks without reward
    for slot in list((s.get("trucks") or {}).keys()):
        if slot in s["trucks"]:
            s["trucks"].pop(slot, None)
    s["helper_locks"] = {k: v for k, v in (s.get("helper_locks") or {}).items()
                         if isinstance(v, dict) and _int(v.get("finish_ts")) > int(now)}
    res["changed"] = True


def _sync_locked(st, now: int) -> tuple[dict | None, dict | None, dict]:
    """Bring data['truck_escort'] in line with `now`: create/reset state,
    advance stages, spawn trucks, complete arrivals/raids/jobs, prune NPCs.
    Returns (cyc, state, res) where res collects pushes/grants/changed."""
    data = st.data
    res = {"changed": False, "full_push": False, "pushes": [],
           "res_add": [], "bag_add": []}
    cyc = activity_cycle(data, now)
    if cyc is None or not activity_open(data):
        s = data.get("truck_escort")
        if isinstance(s, dict) and not s.get("settled"):
            _finalize_old_cycle_locked(st, s, now, res, "cycle_end")
        if res["changed"]:
            st.save()
        return cyc, s if isinstance(s, dict) else None, res

    aid = _int(cyc["id"])
    stage = _int(cyc["stage"])
    nstage = _int(cyc["stage_count"], 4)
    s = data.get("truck_escort")
    if not isinstance(s, dict) or _int(s.get("serial_no")) != _int(cyc["serial_no"]) \
            or _int(s.get("cycle_start")) != _int(cyc["start"]) or _int(s.get("activity_id")) != aid:
        old = s if isinstance(s, dict) else None
        if isinstance(old, dict) and not old.get("settled"):
            _finalize_old_cycle_locked(st, old, now, res, "new_cycle")
        s = _new_state(data, cyc, now)
        data["truck_escort"] = s
        if 2 <= stage <= nstage - 1:
            for slot in range(1, _int(_system().get("meanwhile_drive_umber"), 2) + 1):
                _spawn_truck_locked(st, s, slot, now)
        res["changed"] = True
        res["full_push"] = True
        st.audit("truck_escort_cycle_start", category="truck_escort",
                 before={"serial_no": _int(old.get("serial_no")) if isinstance(old, dict) else 0,
                         "settled": bool(old.get("settled")) if isinstance(old, dict) else False},
                 after={"serial_no": _int(cyc["serial_no"]), "stage": stage,
                        "group_id": _int(s.get("group_id"), 1),
                        "trucks": [_int(t.get("id")) for t in s["trucks"].values()]},
                 detail={"activity_id": aid, "cycle_start": _int(cyc["start"]),
                         "cycle_end": _int(cyc["end"]), "estimated_schedule": True})
        st.save()
    else:
        old_stage = _int(s.get("stage"), stage)
        if old_stage != stage:
            if stage > old_stage:
                s["send_count"] = 0
                s["send_stage"] = stage
                s["plunder_count"] = 0
                s["plunder_stage"] = stage
                s["assist_count"] = 0
                s["assist_stage"] = stage
                s["stage"] = stage
                if stage == 2 and not s.get("trucks"):
                    for slot in range(1, _int(_system().get("meanwhile_drive_umber"), 2) + 1):
                        _spawn_truck_locked(st, s, slot, now)
                if stage >= nstage:
                    _auto_claim_trucks_locked(st, s, now, res, "end_stage")
                    s["my_unit"] = None
                st.audit("truck_escort_stage", category="truck_escort",
                         before={"stage": old_stage, "serial_no": _int(s.get("serial_no"))},
                         after={"stage": stage, "send_count": 0, "plunder_count": 0,
                                "assist_count": 0},
                         detail={"stage_change": True, "estimated_schedule": True})
                res["changed"] = True
                res["full_push"] = True
            else:
                s["stage"] = stage
        # per-stage reset of assist reward counter for job cap
        _reset_assist_reward_stage(s, stage)

    # --- assist jobs completion (also ages unit lock)
    jobs = list(s.get("assist_jobs") or [])
    remaining_jobs = []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        if _int(job.get("endtime")) <= int(now):
            _complete_assist_job_locked(st, s, job, now, res)
        else:
            remaining_jobs.append(job)
    if len(remaining_jobs) != len(jobs):
        s["assist_jobs"] = remaining_jobs
        res["changed"] = True

    # --- prune expired NPC trucks (also del from client world map)
    expired_ids = []
    expired_entries = []
    for mid_s, e in list((s.get("npc_pool") or {}).items()):
        if not isinstance(e, dict) or _int(e.get("endtime")) <= int(now):
            expired_ids.append(mid_s)
            if isinstance(e, dict):
                expired_entries.append(e)
    if expired_ids:
        for e in expired_entries:
            res["pushes"].append(("notify_world_march_del", {
                "id": _int(e.get("id")), "owner": _int(e.get("uid")),
                "type": 23, "kid": _int(e.get("kid"), WORLD_KID)}))
        s["npc_pool"] = {k: v for k, v in (s.get("npc_pool") or {}).items()
                         if k not in expired_ids}
        s["npc_list"] = [c for c in (s.get("npc_list") or [])
                         if isinstance(c, dict) and str(_int(c.get("id"))) not in expired_ids]
        res["changed"] = True

    # --- arrivals & raids for my trucks
    truck_updates = []
    for _slot, truck in list((s.get("trucks") or {}).items()):
        if not isinstance(truck, dict):
            continue
        mi = truck.get("march_info") or {}
        if not mi or truck.get("is_finish"):
            continue
        # predator checks first (handles both due checkpoints)
        for _ in range(2):
            if _int(truck.get("raid_checks")) >= 2:
                break
            total = max(1, _int(mi.get("total_time"), 1))
            begin = _int(mi.get("begin_time"), now)
            if now < begin + total * (_int(truck.get("raid_checks")) + 1) // 3:
                break
            _maybe_raid_locked(st, s, truck, now, res)
        end_ts = _int(mi.get("begin_time")) + _int(mi.get("total_time"))
        if now >= end_ts:
            truck["is_finish"] = True
            mid = _int(mi.get("march_id"))
            if mid:
                (st.data.get("world", {}).get("marches") or {}).pop(str(mid), None)
                res["pushes"].append(("notify_world_march_del", {
                    "id": mid, "owner": MOCK_UID, "type": 23, "kid": WORLD_KID}))
                res["pushes"].append(("notify_player_march_del", {
                    "id": mid, "type": 23, "ret_code": 0, "kid": WORLD_KID}))
            au = _int(truck.get("assist_uid"))
            if au:
                (s.get("helper_locks") or {}).pop(str(au), None)
            truck_updates.append(truck)
            res["changed"] = True
            st.audit("truck_escort_arrive", category="truck_escort",
                     before={"truck_id": _int(truck.get("id")), "is_finish": False},
                     after={"truck_id": _int(truck.get("id")), "is_finish": True,
                            "basis": truck.get("basis_reward_items"),
                            "random": truck.get("random_reward_items"),
                            "be_plundered": _int(truck.get("be_plundered"))},
                     detail={"serial_no": _int(s.get("serial_no")), "stage": stage,
                             "march_id": _int(mi.get("march_id")),
                             "plundered_basis": len(truck.get("plundered_basis_items") or []),
                             "plundered_random": len(truck.get("plundered_random_items") or [])})

    if res["changed"] or truck_updates:
        if truck_updates and not res["full_push"]:
            res["pushes"].append(("notify_refresh_truck_escort_info", {
                "activity_id": aid,
                "truck_infos": [_public_truck(t) for t in truck_updates],
                "expert_total_take_truck_reward_count": 0,
                "expert_refresh_quality_count": 0,
            }))
        if res["full_push"]:
            pl = _act_payload(data, now, s)
            if pl is not None:
                res["pushes"].append(("notify_truck_escort_info", pl))
        st.save()
    return cyc, s, res


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    if not _natural(st.data):
        return False
    now = _now() if now is None else int(now)
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
    _emit(srv, conn, res)
    return bool(res.get("changed"))


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init push while the estimated cycle is open and the activity
    is open for this account (furnace >= 6). Does not create state."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    if not _natural(data):
        return []
    if not activity_open(data):
        return []
    cyc = activity_cycle(data, now)
    if cyc is None:
        return []
    pl = _act_payload(data, now)
    if pl is None:
        return []
    return [("notify_truck_escort_info", pl)]


# ---------------------------------------------------------------------------
# battle report binary (minimal valid client battle_report)
# ---------------------------------------------------------------------------

def _recon_from_struct(h: dict, idx: int) -> dict:
    """Battle record hero struct (id/lev/star/skills/training_lev) ->
    report recon_hero_info entry (no gear stored in the struct)."""
    h = h if isinstance(h, dict) else {}
    skills = []
    for sk in (h.get("skills") or []):
        if isinstance(sk, dict):
            sid = _int(sk.get("id") or sk.get("k"))
            lv = _int(sk.get("lv") or sk.get("v"))
            if sid > 0:
                skills.append({"k": sid, "v": lv})
    skills.sort(key=lambda p: p["k"])
    return {
        "idx": int(idx), "id": _int(h.get("id")),
        "star": max(0, _int(h.get("star"))),
        "lv": max(1, _int(h.get("lev", h.get("level")), 1)),
        "arr_skill_lv": skills,
        "hero_equipment": {"skill": [], "equip_detail": []},
        "training_lv": max(0, _int(h.get("training_lev"))),
    }


def _report_meta_build(player: dict, member_id: int, heroes: list, experts: list,
                       equipment_info: list, alloc: list, soldier_ids: dict,
                       ext_soldier_skills: list | None = None) -> dict:
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {"player": player, "member_id": int(member_id), "heroes": heroes,
            "experts": experts, "equipment_info": equipment_info,
            "ext_soldier_skills": ext_soldier_skills or [], "buff": [], "slots": slots,
            "soldier_ids": soldier_ids}


def _build_plunder_report_payload(st, duel: dict, *, seed: int, win: bool,
                                  hero_pairs, sol, target_uid, target_name,
                                  target_abbr, target_kid, target_power,
                                  target_heroes, target_soldiers) -> dict | None:
    """Engine duel -> full battle_report payload (build_report_payload).

    atk side = the real attacking lineup + auto-assigned troops the engine
    fought with (hero_recon_info from state + alloc slots); def side = the
    power-projected escort guard mirror (same slot layout as the engine's
    mirror_enemy_side, target playerinfo / hero snapshot / soldier ids)."""
    try:
        import battle_stats as _bs
        import arena_slg as _ar
        data = st.data
        if not (duel.get("result") or {}).get("units"):
            return None
        a_heroes = []
        for pos, hid in hero_pairs or []:
            info = _bs.hero_recon_info(data, hid, idx=_int(pos))
            if info:
                a_heroes.append(info)
        a_heroes.sort(key=lambda h: h["idx"])
        al = _alliance(data) or {}
        atk_player = {
            "uid": MOCK_UID, "lv": max(1, _furnace_lv(data)),
            "nickName": _nickname(data),
            "image": _int(live_state.player_image(data)),
            "abbr": str(al.get("abbr") or ""),
            "power": _int(_formation_power(data, list(hero_pairs or []))),
            "custom_image": "", "skin_map": [], "kid": WORLD_KID,
        }
        a_sids = _bs.player_soldier_meta(data, _ar._soldier_id_map(data))
        a_meta = _report_meta_build(
            atk_player, 1, a_heroes, _ar._experts_battle_list(data),
            _ar._lords_equipment_report(data), duel.get("atk_alloc") or [],
            a_sids, _bs.ext_soldier_skills_from_state(data, a_sids))
        d_heroes = []
        for i, h in enumerate(target_heroes or [], 1):
            if isinstance(h, dict) and _int(h.get("id")) > 0:
                d_heroes.append(_recon_from_struct(h, i))
        d_soldier_ids = dict(_ar._soldier_id_map(data))
        for s in target_soldiers or []:
            if not isinstance(s, dict):
                continue
            sid = _int(s.get("id"))
            stype = (abs(sid) // 10000) or 0
            if stype in (1, 2, 3) and _int(s.get("count")) > 0:
                d_soldier_ids[str(stype)] = {"id": sid,
                                             "star": max(0, _int(s.get("star")))}
        d_player = {"uid": _int(target_uid), "lv": 30,
                    "nickName": str(target_name or ""), "image": 1001,
                    "abbr": str(target_abbr or ""), "power": _int(target_power),
                    "custom_image": "", "skin_map": [],
                    "kid": _int(target_kid, WORLD_KID)}
        d_meta = _report_meta_build(
            d_player, 1, d_heroes, [], [], duel.get("def_alloc") or [],
            d_soldier_ids)
        return _bs.build_report_payload(
            battletype=7, seed=_int(seed), kid=WORLD_KID, atk_won=bool(win),
            flat=duel.get("flat") or {}, result=duel.get("result") or {},
            atk_meta=a_meta, def_meta=d_meta)
    except Exception as e:  # noqa: BLE001
        try:
            print("[truck_escort report] payload build failed: %r" % (e,), flush=True)
        except Exception:  # noqa: BLE001
            pass
        return None


def _battle_report_payload(st, battle: dict) -> dict:
    rp = battle.get("report_payload")
    if isinstance(rp, dict) and rp.get("overview") and rp.get("result_data"):
        return rp

    def side(uid, name, abbr, kid, power, heroes, soldiers):
        formations = []
        if heroes or soldiers:
            formations.append({
                "id": 1,
                "playerinfo": {"uid": _int(uid), "lv": max(1, _furnace_lv(st.data)),
                               "nickName": str(name or ""), "abbr": str(abbr or ""),
                               "power": _int(power), "kid": _int(kid, WORLD_KID),
                               "image": 1001, "custom_image": "", "skin_map": []},
                "hero_list": [{"idx": i + 1, "id": _int(h.get("id")),
                               "star": _int(h.get("star"), 5),
                               "lv": _int(h.get("lev"), 1), "arr_skill_lv": []}
                              for i, h in enumerate(heroes or [])],
                "formation": [{"soldier_type": _int(s.get("id")),
                               "detail": []} for s in (soldiers or [])],
                "loss_power": 0,
            })
        return {"formations": formations, "buff": []}

    return {
        "overview": {
            "result": 1 if battle.get("win") else 2,
            "kid": WORLD_KID,
            "atk": {"count": len(battle.get("attacker_soldiers") or []), "kill_count": 0,
                    "dead_count": 0, "wound_count": 0, "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1}, "loss_power": 0},
            "def": {"count": len(battle.get("target_soldiers") or []), "kill_count": 0,
                    "dead_count": 0, "wound_count": 0, "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1}, "loss_power": 0},
            "point": {"x": 1, "y": 1},
        },
        "result_data": {
            "battletype": 7,
            "randomseed": _int(battle.get("id")),
            "atk": side(battle.get("attacker_uid", MOCK_UID), battle.get("attacker_name"),
                        battle.get("attacker_abbr"), WORLD_KID,
                        battle.get("attacker_power"), battle.get("attacker_heroes"),
                        battle.get("attacker_soldiers")),
            "def": side(battle.get("target_uid"), battle.get("target_name"),
                        battle.get("target_abbr"), battle.get("target_kid"),
                        battle.get("target_power"), battle.get("target_heroes"),
                        battle.get("target_soldiers")),
        },
    }


def _battle_report_bytes(srv, st, battle: dict) -> bytes:
    try:
        payload = _battle_report_payload(st, battle)
        return bytes(srv.c2s.encode("battle_report", payload))
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[truck_escort battle_report] encode failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return b""


# ---------------------------------------------------------------------------
# handlers helpers
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    orig = _ORIG.get(name)
    return orig(srv, conn, req) if orig is not None else ok()


def _natural_activity(srv, conn, req, find_id_key: str = "id"):
    """Validate natural activity id; returns (st, req, aid, err)."""
    st = srv.state
    req = req or {}
    aid = _int(req.get(find_id_key))
    if aid not in [int(k) for k in (config().get("activities") or {})]:
        return st, req, aid, ok(code=E_NO_CONFIG)
    return st, req, aid, None


def _find_truck(s: dict | None, truck_id: int) -> tuple[str | None, dict | None]:
    if not isinstance(s, dict):
        return None, None
    for slot, t in (s.get("trucks") or {}).items():
        if isinstance(t, dict) and _int(t.get("id")) == int(truck_id):
            return str(slot), t
    return None, None


def _active_cycle(data: dict, now: int, aid: int):
    cyc = activity_cycle(data, now)
    if cyc is None or _int(cyc["id"]) != int(aid):
        return None
    return cyc


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def h_fliter_kingdom_self(srv, conn, req):
    name = "req_truck_escort_fliter_kingdom_self"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st = srv.state
    req = req or {}
    now = _now()
    res = {"pushes": [], "res_add": [], "bag_add": []}
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if isinstance(s, dict) and cyc is not None:
            s["filter"] = {"fliter": bool(req.get("fliter")),
                           "enemy_fliter": bool(req.get("enemy_fliter"))}
            st.save()
            st.audit("truck_escort_filter", category="truck_escort",
                     before=None, after=dict(s["filter"]),
                     detail={"serial_no": _int(s.get("serial_no"))})
    _emit(srv, conn, res)
    return ok()


def h_refresh_truck_reward(srv, conn, req):
    name = "req_truck_escort_refresh_truck_reward"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if not unlocked(st.data):
            return ok(code=E_COND)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        truck_id = _int(req.get("truck_id"))
        slot, truck = _find_truck(s, truck_id)
        if truck is None or slot is None:
            return ok(code=E_NO_TRUCK)
        if truck.get("march_info") and not truck.get("is_finish"):
            return ok(code=E_ALREADY_SENT)
        if truck.get("is_finish"):
            return ok(code=E_CANT_SEND)
        use_diamond = bool(req.get("use_diamond"))
        expert_free = _expert_free_refresh(st)
        random_count = _int(truck.get("random_count"))
        free_used = _int(truck.get("free_random_count"))
        diamond_count = _int(truck.get("diamond_count"))
        before_counters = {"random_count": random_count,
                           "free_random_count": free_used,
                           "diamond_count": diamond_count}
        total_before = random_count + free_used
        is_free = (random_count == 0) or (free_used < expert_free)
        paid = "free"
        cost_desc = {}
        item_del = None
        res_del = None
        if use_diamond:
            costs = config().get("diamond_cost") or []
            if not costs:
                return ok(code=E_COND)
            idx = min(len(costs), diamond_count + 1) - 1
            cid, ccnt = _int(costs[idx][0]), _int(costs[idx][1])
            if cid != 101 or ccnt <= 0:
                return ok(code=E_COND)
            if st.res(101) < ccnt:
                return ok(code=51)
            st.spend(101, ccnt)
            st.note_resource_reason(101, "truck_escort_refresh")
            paid = "diamond"
            cost_desc = {"cost_id": 101, "cost": ccnt}
            res_del = [{"id": 101, "count": ccnt}]
            diamond_count += 1
            random_count += 1
        elif is_free:
            if random_count == 0:
                random_count = 1
            else:
                free_used += 1
            paid = "free"
            cost_desc = {"free": True, "expert_free": bool(expert_free)}
        else:
            ci = _system().get("cost_item") or [600061, 1]
            iid, cnt = _int(ci[0]), max(1, _int(ci[1]))
            if st.item_count(iid) < cnt:
                return ok(code=51)
            st.add_item(iid, -cnt)
            paid = "item"
            cost_desc = {"cost_id": iid, "cost": cnt}
            item_del = [{"id": iid, "count": cnt}]
            random_count += 1
        before_q = _int(truck.get("quality"))
        old_basis = copy.deepcopy(truck.get("basis_reward_items") or [])
        old_random = copy.deepcopy(truck.get("random_reward_items") or [])
        new_q = _roll_quality(total_before)
        truck["random_count"] = random_count
        truck["free_random_count"] = free_used
        truck["diamond_count"] = diamond_count
        truck["quality"] = new_q
        truck["basis_reward_items"] = _basis_items(aid, new_q)
        truck["random_reward_items"] = _gen_random_items(st.data, aid, new_q, now)
        guide_push = False
        if new_q >= 5 and not s.get("week_guide_done"):
            s["week_guide_done"] = True
            guide_push = True
        res["changed"] = True
        st.save()
        st.audit("truck_escort_refresh", category="truck_escort",
                 before={"truck_id": truck_id, "slot_id": _int(slot), "quality": before_q,
                         **before_counters},
                 after={"truck_id": truck_id, "quality": new_q,
                        "random_count": random_count, "free_random_count": free_used,
                        "diamond_count": diamond_count,
                        "basis": truck["basis_reward_items"],
                        "random": truck["random_reward_items"]},
                 detail={"serial_no": _int(s.get("serial_no")), "paid": paid,
                         "cost": cost_desc, "row": min(_int(config().get("max_ssr_refresh_count"), 6),
                                                       total_before + 1),
                         "before_basis": old_basis, "before_random": old_random})
        pub = _public_truck(truck)
    _emit(srv, conn, res)
    if item_del:
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": item_del})
    if res_del:
        push(srv, conn, "notify_resource_update", {"type": "del", "data": res_del})
    if guide_push:
        push(srv, conn, "notify_finish_refresh_quality_guide",
             {"activity_id": aid, "is_finish_refresh_quality_guide": True})
    return ok(truck_info=pub)


def h_take_truck_reward(srv, conn, req):
    name = "req_truck_escort_take_truck_reward"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if _int(cyc["stage"]) < 2:
            return ok(code=E_NOT_IN_STAGE)
        truck_id = _int(req.get("truck_id"))
        slot, truck = _find_truck(s, truck_id)
        if truck is None or slot is None:
            return ok(code=E_NO_TRUCK)
        if not truck.get("is_finish"):
            return ok(code=E_TRUCK_NOT_FINISH)
        out = _claim_truck_locked(st, s, truck, now, "truck_escort_take_reward", res,
                                  "truck_escort_take_reward")
        res["changed"] = True
        st.save()
        new_t = out["new_truck"]
        pub = _public_truck(new_t) if isinstance(new_t, dict) else {}
        result = {
            "basis_reward_items": out["basis"],
            "random_reward_items": out["random"],
            "truck_info": pub,
            "formation_info": out["formation_info"] if isinstance(out["formation_info"], dict) else {},
            "extra_reward_items": [],
            "take_back_reward_items": [],
            "expert_total_take_truck_reward_count": 0,
            "expert_refresh_quality_count": 0,
        }
    _emit(srv, conn, res)
    return ok(**result)


def h_get_truck_record(srv, conn, req):
    name = "req_truck_escort_get_truck_record"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        recs = copy.deepcopy((s or {}).get("arrival_records") or []) if isinstance(s, dict) and cyc else []
    _emit(srv, conn, res)
    return ok(record_infos=recs)


def _plunder_list(srv, conn, req, name, force_new: bool):
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if not unlocked(st.data):
            return ok(code=E_COND)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        cd = max(0, _int(_system().get("plunder_list_cd"), 3))
        last = _int(s.get("last_refresh_list"))
        within = last > 0 and now < last + cd
        if within and force_new:
            return ok(code=E_TOO_FREQUENT)
        if within and not force_new:
            return ok(trucks=copy.deepcopy(s.get("npc_list") or []), last_refresh_list=last)
        _generate_npc_list_locked(st, s, now, res)
        s["last_refresh_list"] = int(now)
        res["changed"] = True
        st.save()
        covers = copy.deepcopy(s.get("npc_list") or [])
        st.audit("truck_escort_refresh_list", category="truck_escort",
                 before={"last_refresh_list": last, "count": 0},
                 after={"last_refresh_list": int(now), "count": len(covers),
                        "npcs": [{"id": c["id"], "uid": c["uid"], "quality": c["quality"],
                                  "endtime": c["endtime"]} for c in covers]},
                 detail={"serial_no": _int(s.get("serial_no")),
                         "stage": _int(s.get("stage")), "new": bool(force_new)})
    _emit(srv, conn, res)
    return ok(trucks=covers, last_refresh_list=int(now))


def h_new_plunder_list(srv, conn, req):
    return _plunder_list(srv, conn, req, "req_truck_escort_new_plunder_list", True)


def h_refresh_plunder_list(srv, conn, req):
    return _plunder_list(srv, conn, req, "req_truck_escort_refresh_plunder_list", False)


def _enemy_list(srv, conn, req, name):
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        if isinstance(s, dict):
            s["last_refresh_enemy_list"] = int(now)
            s["npc_enemy_list"] = []
            res["changed"] = True
            st.save()
    _emit(srv, conn, res)
    # single-kingdom activity 2426001 has no cross-server enemy list
    return ok(trucks=[], last_refresh_enemy_list=int(now))


def h_new_enemy_list(srv, conn, req):
    return _enemy_list(srv, conn, req, "req_truck_escort_new_enemy_list")


def h_refresh_enemy_list(srv, conn, req):
    return _enemy_list(srv, conn, req, "req_truck_escort_refresh_enemy_list")


def _find_npc(s: dict | None, mid: int) -> dict | None:
    if not isinstance(s, dict):
        return None
    e = (s.get("npc_pool") or {}).get(str(int(mid)))
    return e if isinstance(e, dict) else None


def h_plunder_fight(srv, conn, req):
    name = "req_truck_escort_plunder_fight"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if not unlocked(st.data):
            return ok(code=E_COND)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        target_uid = _int(req.get("target_uid"))
        mid = _int(req.get("target_march_id"))
        target_kid = _int(req.get("target_kid"), WORLD_KID)
        if target_uid == MOCK_UID:
            return ok(code=E_FIGHT_SELF)
        e = _find_npc(s, mid)
        if e is None or _int(e.get("uid")) != target_uid or _int(e.get("kid"), WORLD_KID) != target_kid:
            return ok(code=E_PLUNDER_INDEX)
        if now >= _int(e.get("endtime")):
            return ok(code=E_PLUNDER_INDEX)
        stage = _int(cyc["stage"])
        pl_count = _int(s.get("plunder_count")) if _int(s.get("plunder_stage")) == stage else 0
        if pl_count >= _int(_system().get("plunder_number"), 4):
            return ok(code=E_NOT_ENOUGH_COUNT)
        if _int(s.get("last_plunder_time")) > now:
            return ok(code=E_FIGHT_TOO_SOON)
        if _int(e.get("be_plundered")) >= _suffer_max(_int(e.get("quality"), 2)):
            return ok(code=E_BE_PLUNDERED_MAX)
        cd = _int(_system().get("be_plundered_interval"), 600)
        if _int(e.get("last_plundered_time")) > 0 and now < _int(e.get("last_plundered_time")) + cd:
            return ok(code=E_BE_PLUNDERED_SOON)
        hero_pairs = _norm_pairs(req.get("map_heros"))
        owned = _owned_heroes(st.data)
        if not hero_pairs or any(hid not in owned for _p, hid in hero_pairs):
            return ok(code=E_COND)
        apower = _formation_power(st.data, hero_pairs)
        tpower = _int(e.get("power"))
        win = apower >= max(1, tpower)
        rid = _int(s.get("next_record_id"), 1)
        battle_meta = None
        report_payload = None
        sol, _sp = _auto_soldiers(st.data)
        # --- original client battle engine: real lineup + auto troops vs projected guard ---
        try:
            import battle_stats as _bs
            _arr = [0, 0, 0, 0, 0]
            for _pos, _hid in hero_pairs[:5]:
                if 1 <= _pos <= 5:
                    _arr[_pos - 1] = _hid
            _ids = [h for h in _arr if h > 0]
            _seed = 900000 + (rid % 100000)
            _duel = _bs.duel_with_power(st.data, _arr, max(1, tpower), max(1, apower),
                                        seed=_seed, battle_type=2, limit_time=120000,
                                        battle_id=rid, enemy_count=3,
                                        soldiers=(sol if sol else None),
                                        with_units=True)
            if _duel is not None:
                win = bool(_duel["win"])
                _er = _duel["result"]
                battle_meta = {
                    "engine": _duel["engine"], "seed": _seed, "win": bool(win),
                    "time": int(_er.get("battle_time") or 0),
                    "frames": int(_er.get("frames") or 0),
                    "timeout": bool(_er.get("is_timeout")),
                    "end_data": _er.get("end_data") or [],
                    "kill_events": len(_er.get("kill_events") or []),
                    "atk_rating": _duel["atk_rating"],
                    "enemy_rating": _duel["enemy_rating"],
                    "enemy_projected": True,
                }
                report_payload = _build_plunder_report_payload(
                    st, _duel, seed=_seed, win=win, hero_pairs=hero_pairs, sol=sol,
                    target_uid=target_uid, target_name=str(e.get("name") or ""),
                    target_abbr=str(e.get("abbr") or ""),
                    target_kid=_int(e.get("kid"), WORLD_KID), target_power=tpower,
                    target_heroes=[_npc_hero_full(st.data, hid,
                                                  _int(e.get("hero_level"), 30), 5)
                                   for _p, hid in (e.get("hero_pairs") or [])],
                    target_soldiers=e.get("soldier_map") or [])
        except Exception:  # noqa: BLE001
            battle_meta = None
        s["next_record_id"] = rid + 1
        stolen_b: list[dict] = []
        stolen_r: list[dict] = []
        grant_out: list = []
        before_target = {
            "uid": _int(e.get("uid")), "march_id": mid,
            "be_plundered": _int(e.get("be_plundered")),
            "basis": copy.deepcopy(e.get("basis_reward_items") or []),
            "random": copy.deepcopy(e.get("random_reward_items") or []),
        }
        before_pl_count = pl_count
        if win:
            stolen_b, rem_b = _share_half(e.get("basis_reward_items") or [])
            stolen_r, rem_r = _share_half(e.get("random_reward_items") or [])
            e["basis_reward_items"] = rem_b
            e["random_reward_items"] = rem_r
            e["plundered_basis_items"] = _merge_items(e.get("plundered_basis_items") or [], stolen_b)
            e["plundered_random_items"] = _merge_items(e.get("plundered_random_items") or [], stolen_r)
            e["be_plundered"] = _int(e.get("be_plundered")) + 1
            grant_out, res_add, bag_add = _grant(st, stolen_b + stolen_r, "truck_escort_plunder")
            res["res_add"].extend(res_add)
            res["bag_add"].extend(bag_add)
            pl_count += 1
            s["plunder_count"] = pl_count
            s["plunder_stage"] = stage
            s["last_plunder_time"] = int(now)
            all_b = copy.deepcopy(e.get("basis_reward_items") or [])
            all_r = copy.deepcopy(e.get("random_reward_items") or [])
            s.setdefault("plunder_records", []).append({
                "id": rid,
                "cover": {
                    "time": int(now),
                    "info": {"quality": _int(e.get("quality"), 2),
                             "kid": _int(e.get("kid"), WORLD_KID),
                             "abbr": str(e.get("abbr") or ""),
                             "name": str(e.get("name") or ""),
                             "truck_id": _int(e.get("truck_id")),
                             "uid": _int(e.get("uid"))},
                    "items": {"plundered_basis_items": stolen_b,
                              "plundered_random_items": stolen_r,
                              "expert_items": {}},
                    "take_back_reward_items": {},
                },
            })
            recs = s["plunder_records"]
            if len(recs) > 50:
                del recs[:-50]
        else:
            all_b = copy.deepcopy(e.get("basis_reward_items") or [])
            all_r = copy.deepcopy(e.get("random_reward_items") or [])
            s["last_plunder_time"] = int(now)
        e["last_plundered_time"] = int(now)
        # predator info recorded on the NPC truck (for detail views)
        hids = [hid for _p, hid in hero_pairs]
        pi = {
            "uid": MOCK_UID,
            "success": bool(win),
            "hero_map": [{"pos": p,
                          "hero": _hero_struct(st.data, hid)} for p, hid in hero_pairs],
            "power": apower,
            "id": rid,
            "time": int(now),
            "plundered_basis_items": stolen_b,
            "plundered_random_items": stolen_r,
            "kid": WORLD_KID,
            "take_back_reward_items": {},
            "expert_items": {},
        }
        e.setdefault("predator_infos", []).append(pi)
        battle = {
            "id": rid, "win": bool(win), "time": int(now),
            "report_payload": report_payload,
            "attacker_uid": MOCK_UID, "attacker_name": _nickname(st.data),
            "attacker_abbr": str((_alliance(st.data) or {}).get("abbr") or ""),
            "attacker_power": apower,
            "attacker_heroes": [_hero_struct(st.data, hid) for _p, hid in hero_pairs],
            "attacker_soldiers": sol,
            "target_uid": _int(e.get("uid")), "target_name": str(e.get("name") or ""),
            "target_abbr": str(e.get("abbr") or ""),
            "target_kid": _int(e.get("kid"), WORLD_KID),
            "target_power": tpower,
            "target_heroes": [_npc_hero_full(st.data, hid, _int(e.get("hero_level"), 30), 5)
                              for _p, hid in (e.get("hero_pairs") or [])],
            "target_soldiers": copy.deepcopy(e.get("soldier_map") or []),
            "quality": _int(e.get("quality"), 2),
        }
        s.setdefault("battles", {})[str(rid)] = battle
        if len(s["battles"]) > 100:
            for k in sorted(s["battles"], key=lambda x: _int(x))[:-100]:
                s["battles"].pop(k, None)
        res["changed"] = True
        st.save()
        st.audit("truck_escort_plunder_win" if win else "truck_escort_plunder_lose",
                 category="truck_escort",
                 before={"target": before_target, "plunder_count": before_pl_count},
                 after={"target": {"uid": target_uid, "march_id": mid,
                                   "be_plundered": _int(e.get("be_plundered")),
                                   "basis": all_b, "random": all_r},
                        "plunder_count": pl_count,
                        "plunder_records": len(s.get("plunder_records") or [])},
                 detail={"win": bool(win), "record_id": rid, "attacker_power": apower,
                         "target_power": tpower, "stolen_basis": stolen_b,
                         "stolen_random": stolen_r, "granted": grant_out,
                         "heroes": [{"k": p, "v": hid} for p, hid in hero_pairs],
                         "battle": battle_meta, "estimated": True})
        resp_items = {"plundered_basis_items": stolen_b,
                      "plundered_random_items": stolen_r, "expert_items": {}}
        pl_count_resp = pl_count
        pl_stage_resp = stage
        last_pt = _int(s.get("last_plunder_time"))
    _emit(srv, conn, res)
    return ok(win=bool(win), items=resp_items, plunder_count=pl_count_resp,
              count_refresh_stage=pl_stage_resp, last_plunder_time=last_pt,
              target_report_id=rid, take_back_reward_items={},
              expression={"type_id": 0, "expression_id": 0})


def h_plunder_records(srv, conn, req):
    name = "req_truck_escort_plunder_records"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        recs = copy.deepcopy((s or {}).get("plunder_records") or []) if isinstance(s, dict) and cyc else []
    _emit(srv, conn, res)
    return ok(records=recs)


def h_plunder_battle_report(srv, conn, req):
    name = "req_truck_escort_plunder_battle_report"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    rid = _int(req.get("record_id"))
    uid = _int(req.get("uid"))
    kid = _int(req.get("kid"), WORLD_KID)
    with st.lock:
        s = st.data.get("truck_escort")
        if not isinstance(s, dict):
            return ok(code=E_REPORT_NOT_EXIST)
        battle = (s.get("battles") or {}).get(str(rid))
        if not isinstance(battle, dict):
            return ok(code=E_REPORT_NOT_EXIST)
        if _int(battle.get("target_uid")) != uid or _int(battle.get("target_kid"), WORLD_KID) != kid:
            return ok(code=E_REPORT_NOT_EXIST)
        raw = _battle_report_bytes(srv, st, battle)
    if not raw:
        return ok(code=E_PACK_BATTLE)
    return ok(report=raw)


def _set_my_unit(srv, conn, req, mode: str):
    st = srv.state
    if not _natural(st.data):
        return _legacy("req_truck_escort_" + ("issue" if mode == "issue" else ("modify" if mode == "modify" else "withdraw")) + "_assisting_unit", srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if not unlocked(st.data):
            return ok(code=E_COND)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        if _alliance(st.data) is None:
            return ok(code=E_NOT_SAME_ALLIANCE)
        stage = _int(cyc["stage"])
        unit = _current_my_unit(s, stage)
        if mode == "withdraw":
            if unit is None:
                return ok(code=E_TRUCK_NO_ASSIST)
            if _int(unit.get("lock_uid")) > 0 and _int(unit.get("finish_ts")) > now:
                return ok(code=E_ASSIST_INFO_ERR)
            s["my_unit"] = None
            res["changed"] = True
            st.save()
            st.audit("truck_escort_withdraw_assist", category="truck_escort",
                     before={"unit": copy.deepcopy(unit)}, after={"unit": None},
                     detail={"serial_no": _int(s.get("serial_no")), "stage": stage})
            _emit(srv, conn, res)
            return ok()
        if mode == "issue" and unit is not None:
            return ok(code=E_ASSIST_INFO_ERR)
        if mode == "modify":
            if unit is None:
                return ok(code=E_TRUCK_NO_ASSIST)
            if _int(unit.get("lock_uid")) > 0 and _int(unit.get("finish_ts")) > now:
                return ok(code=E_ASSIST_INFO_ERR)
        pairs = _norm_pairs(req.get("hero_id"))
        if not pairs:
            return ok(code=E_COND)
        owned = _owned_heroes(st.data)
        if any(hid not in owned for _p, hid in pairs):
            return ok(code=E_COND)
        if len(pairs) > 5:
            return ok(code=E_COND)
        sol, _sp = _auto_soldiers(st.data)
        power = _unit_power(st.data, pairs, sol)
        old = copy.deepcopy(unit) if isinstance(unit, dict) else None
        if unit is None:
            unit = {"stage": stage, "count": 0, "lock_uid": 0, "finish_ts": 0, "quality": 0}
        unit.update({
            "stage": stage,
            "hero_map": [{"pos": p, "hid": hid} for p, hid in pairs],
            "soldier_map": sol,
            "power": int(power),
        })
        unit.setdefault("count", 0)
        unit.setdefault("lock_uid", 0)
        unit.setdefault("finish_ts", 0)
        unit.setdefault("quality", 0)
        s["my_unit"] = unit
        res["changed"] = True
        st.save()
        st.audit("truck_escort_issue_assist" if mode == "issue" else "truck_escort_modify_assist",
                 category="truck_escort",
                 before={"unit": old},
                 after={"unit": {"hero_map": unit["hero_map"], "power": unit["power"],
                                 "soldier_map": unit["soldier_map"]}},
                 detail={"serial_no": _int(s.get("serial_no")), "stage": stage,
                         "heroes": [{"pos": p, "hid": hid} for p, hid in pairs]})
        _emit(srv, conn, res)
    return ok()


def h_issue_assisting_unit(srv, conn, req):
    return _set_my_unit(srv, conn, req, "issue")


def h_modify_assisting_unit(srv, conn, req):
    return _set_my_unit(srv, conn, req, "modify")


def h_withdraw_assisting_unit(srv, conn, req):
    return _set_my_unit(srv, conn, req, "withdraw")


def h_watch_assisting_unit_list(srv, conn, req):
    name = "watch_truck_escort_assisting_unit_list"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        if _int(cyc["stage"]) >= _int(cyc["stage_count"], 4):
            return ok(code=E_NOT_IN_STAGE)
        if _alliance(st.data) is None:
            return ok(code=E_NOT_SAME_ALLIANCE)
        units = [_helper_unit_proto(h) for h in _ally_helpers(st.data, s, now)]
        unit = _current_my_unit(s, _int(cyc["stage"]))
        if isinstance(unit, dict):
            units.append(_my_unit_proto(st.data, unit))
        aid_now = _int(cyc["id"])
    _emit(srv, conn, res)
    push(srv, conn, "notify_truck_assisting_unit_list",
         {"is_full": True, "list": units})
    return {}


def h_rsp_assisting_unit_list(srv, conn, req):
    name = "rsp_truck_escort_assisting_unit_list"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    return {}


def h_get_assist_info(srv, conn, req):
    name = "req_truck_escort_get_assist_info"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        recs = copy.deepcopy((s or {}).get("assist_records") or []) if isinstance(s, dict) and cyc else []
    _emit(srv, conn, res)
    return ok(list=recs)


def h_get_assist_unit(srv, conn, req):
    name = "req_truck_escort_get_assist_unit"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        unit = None
        if isinstance(s, dict) and cyc is not None:
            unit = _current_my_unit(s, _int(cyc["stage"]))
        proto = _my_unit_proto(st.data, unit) if isinstance(unit, dict) else {}
    _emit(srv, conn, res)
    return ok(unit=proto)


def h_get_truck_assist_formation(srv, conn, req):
    name = "req_truck_escort_get_truck_assist_formation"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        tid = _int(req.get("truck_id"))
        _slot, truck = _find_truck(s, tid)
        if truck is None:
            return ok(code=E_NO_TRUCK)
        au = _int(truck.get("assist_uid"))
        if au <= 0 or au == MOCK_UID:
            return ok(code=E_TRUCK_NO_ASSIST)
        helper = next((h for h in _ally_helpers(st.data, s, now) if _int(h["uid"]) == au), None)
        if helper is None:
            return ok(code=E_TRUCK_NO_ASSIST)
        form = _helper_formation_proto(st.data, helper)
        nick = helper["name"]
    _emit(srv, conn, res)
    return ok(formation=form, nick=nick)


# ---------------------------------------------------------------------------
# truck detail (world_march_detail + get_other_truck_info)
# ---------------------------------------------------------------------------

def _pool_detail(st, s: dict, e: dict) -> dict:
    data = st.data
    gid = _int((s or {}).get("group_id"), 1)
    hero_map = [{"pos": p, "hero": _npc_hero_full(data, hid, _int(e.get("hero_level"), 30), 5)}
                for p, hid in (e.get("hero_pairs") or [])]
    return {
        "owner": _int(e.get("uid")),
        "id": _int(e.get("id")),
        "hero_map": hero_map,
        "soldier_map": copy.deepcopy(e.get("soldier_map") or []),
        "state": 2,
        "endtime": _int(e.get("endtime")),
        "starttime": _int(e.get("starttime")),
        "nickName": str(e.get("name") or ""),
        "abbr": str(e.get("abbr") or ""),
        "aid": _int(e.get("aid")),
        "persons_max": 1,
        "power": _int(e.get("power")),
        "troop_limit": 500,
        "mass_soldier_max_num": 0,
        "side": 0,
        "truck": {
            "quality": _int(e.get("quality"), 2),
            "last_plundered_time": _int(e.get("last_plundered_time")),
            "basis_reward_items": copy.deepcopy(e.get("basis_reward_items") or []),
            "random_reward_items": copy.deepcopy(e.get("random_reward_items") or []),
            "plundered_basis_items": copy.deepcopy(e.get("plundered_basis_items") or []),
            "plundered_random_items": copy.deepcopy(e.get("plundered_random_items") or []),
            "predator_infos": copy.deepcopy(e.get("predator_infos") or []),
            "activity_id": _int(e.get("activity_id"), ACTIVITY_ID),
            "group_id": gid,
            "assist_uid": _int(e.get("assist_uid")),
            "extra_reward_items": [],
            "take_back_reward_items_array": [],
            "expert_items_array": [],
            "expert_quality_drop_id": 0,
        },
    }


def _own_detail(st, s: dict, truck: dict) -> dict:
    data = st.data
    mi = truck.get("march_info") or {}
    hero_pairs = _norm_pairs((truck.get("formation") or {}).get("hero_id"))
    sol, _sp = _auto_soldiers(data)
    begin = _int(mi.get("begin_time"))
    total = _int(mi.get("total_time"))
    al = _alliance(data)
    return {
        "owner": MOCK_UID,
        "id": _int(mi.get("march_id")),
        "hero_map": [{"pos": p, "hero": _hero_struct(data, hid)} for p, hid in hero_pairs],
        "soldier_map": sol,
        "state": 2 if not truck.get("is_finish") else 0,
        "endtime": begin + total,
        "starttime": begin,
        "nickName": _nickname(data),
        "abbr": str(al.get("abbr") if al else ""),
        "aid": _int(truck.get("aid")),
        "persons_max": 1,
        "power": _int(truck.get("power")),
        "troop_limit": 500,
        "mass_soldier_max_num": 0,
        "side": 0,
        "truck": {
            "quality": _int(truck.get("quality"), 2),
            "last_plundered_time": _int(truck.get("last_plundered_time")),
            "basis_reward_items": copy.deepcopy(truck.get("basis_reward_items") or []),
            "random_reward_items": copy.deepcopy(truck.get("random_reward_items") or []),
            "plundered_basis_items": copy.deepcopy(truck.get("plundered_basis_items") or []),
            "plundered_random_items": copy.deepcopy(truck.get("plundered_random_items") or []),
            "predator_infos": copy.deepcopy(truck.get("predator_infos") or []),
            "activity_id": _int(s.get("activity_id"), ACTIVITY_ID),
            "group_id": _int(s.get("group_id"), 1),
            "assist_uid": _int(truck.get("assist_uid")),
            "extra_reward_items": [],
            "take_back_reward_items_array": [],
            "expert_items_array": [],
            "expert_quality_drop_id": _int(truck.get("expert_quality_drop_id")),
        },
    }


def _pool_truck_info(st, s: dict, e: dict) -> dict:
    data = st.data
    q = _int(e.get("quality"), 2)
    fid = _int((((config().get("qualities") or {}).get(str(q)) or {}).get("formation_id")), 2001)
    return {
        "slot_id": 0,
        "id": _int(e.get("truck_id")),
        "quality": q,
        "basis_reward_items": copy.deepcopy(e.get("basis_reward_items") or []),
        "random_reward_items": copy.deepcopy(e.get("random_reward_items") or []),
        "march_info": {
            "route_id": _int(e.get("route_id"), 1),
            "total_time": _int(e.get("total_time")),
            "march_id": _int(e.get("id")),
            "begin_time": _int(e.get("starttime")),
            "kid": _int(e.get("kid"), WORLD_KID),
            "start_point": copy.deepcopy(e.get("startpoint") or {"x": 0, "y": 0}),
            "old_total_time": _int(e.get("total_time")),
        },
        "is_finish": False,
        "diamond_count": 0,
        "formation": {
            "hero_id": [{"k": p, "v": hid} for p, hid in (e.get("hero_pairs") or [])],
            "soldier": [{"k": _int(sl["id"]), "v": _int(sl["count"])}
                        for sl in (e.get("soldier_map") or [])],
        },
        "assist_uid": _int(e.get("assist_uid")),
        "plundered_basis_items": copy.deepcopy(e.get("plundered_basis_items") or []),
        "plundered_random_items": copy.deepcopy(e.get("plundered_random_items") or []),
        "predator_infos": copy.deepcopy(e.get("predator_infos") or []),
        "random_count": 0,
        "be_plundered": _int(e.get("be_plundered")),
        "formation_info": {
            "hero_map": [{"pos": p, "hero": _npc_hero_full(data, hid, _int(e.get("hero_level"), 30), 5)}
                         for p, hid in (e.get("hero_pairs") or [])],
            "soldier_map": copy.deepcopy(e.get("soldier_map") or []),
            "power": _int(e.get("power")),
        },
        "aid": _int(e.get("aid")),
        "free_random_count": 0,
        "extra_reward_items": [],
        "take_back_reward_items_array": [],
        "expert_items_array": [],
        "expert_quality_drop_id": 0,
    }


def h_get_other_truck_info(srv, conn, req):
    name = "req_truck_escort_get_other_truck_info"
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    st, req, aid, err = _natural_activity(srv, conn, req)
    if err is not None:
        return err
    now = _now()
    uid = _int(req.get("uid"))
    tid = _int(req.get("truck_id"))
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not activity_open(st.data) or _active_cycle(st.data, now, aid) is None:
            return ok(code=E_NOT_IN_STAGE)
        info = None
        if uid == MOCK_UID:
            _slot, truck = _find_truck(s, tid)
            if truck is not None:
                info = _public_truck(truck)
        else:
            for e in (s.get("npc_pool") or {}).values():
                if isinstance(e, dict) and _int(e.get("truck_id")) == tid and _int(e.get("uid")) == uid:
                    info = _pool_truck_info(st, s, e)
                    break
        if info is None:
            return ok(code=E_VISIT_FAIL)
    _emit(srv, conn, res)
    return ok(truck_info=info)


def h_world_march_detail(srv, conn, req):
    name = "req_world_march_detail"
    st = srv.state
    if not _natural(st.data):
        return _ORIG_WORLD_DETAIL(srv, conn, req) if _ORIG_WORLD_DETAIL else ok(detail={})
    req = req or {}
    mid = _int(req.get("id"))
    owner = _int(req.get("owner"))
    now = _now()
    with st.lock:
        s = st.data.get("truck_escort")
        detail = None
        if isinstance(s, dict) and not s.get("settled"):
            if owner == MOCK_UID:
                for _slot, truck in (s.get("trucks") or {}).items():
                    if isinstance(truck, dict) and _int((truck.get("march_info") or {}).get("march_id")) == mid:
                        detail = _own_detail(st, s, truck)
                        break
            else:
                e = _find_npc(s, mid)
                if e is not None and _int(e.get("uid")) == owner:
                    detail = _pool_detail(st, s, e)
        if detail is None:
            return _ORIG_WORLD_DETAIL(srv, conn, req) if _ORIG_WORLD_DETAIL else ok(detail={})
    return ok(detail=detail)


def h_cheat_truck(srv, conn, req, name: str):
    if not _natural(srv.state.data):
        return _legacy(name, srv, conn, req)
    return ok(code=E_COND)


def h_cheat_modify(srv, conn, req):
    return h_cheat_truck(srv, conn, req, "req_cheat_truck_escort_modify_truck_info")


def h_cheat_assist(srv, conn, req):
    return h_cheat_truck(srv, conn, req, "req_cheat_truck_escort_get_assisting_unit")


# ---------------------------------------------------------------------------
# dispatch via req_world_march (type 23 truck_escort)
# ---------------------------------------------------------------------------

def dispatch(srv, conn, req):
    """Handle natural req_world_march with type=23 (truck_escort)."""
    st = srv.state
    req = req or {}
    now = _now()
    cyc = activity_cycle(st.data, now)
    if not activity_open(st.data) or cyc is None:
        return ok(code=E_NOT_IN_STAGE)
    if not unlocked(st.data):
        return ok(code=E_COND)
    if not is_ongoing(cyc):
        return ok(code=E_NOT_IN_STAGE)
    if now >= departure_end_ts(cyc):
        return ok(code=E_CANT_SEND)
    aid = _int(cyc["id"])
    extra = req.get("extra") or {}
    event_id = _int(extra.get("event_id"))
    if event_id not in [int(k) for k in (config().get("activities") or {})]:
        return ok(code=E_NO_CONFIG)
    if event_id != aid:
        return ok(code=E_NOT_SAME_ACTIVITY)
    truck_id = _int(extra.get("param1"))
    supporter_uid = _int(extra.get("param2"))
    stage = _int(cyc["stage"])
    with st.lock:
        cyc, s, res = _sync_locked(st, now)
        if not is_ongoing(cyc):
            return ok(code=E_NOT_IN_STAGE)
        slot, truck = _find_truck(s, truck_id)
        if truck is None or slot is None:
            return ok(code=E_NO_TRUCK)
        if truck.get("march_info") or truck.get("is_finish"):
            return ok(code=E_ALREADY_SENT)
        send_cnt = _int(s.get("send_count")) if _int(s.get("send_stage")) == stage else 0
        if send_cnt >= _max_depart(st):
            return ok(code=E_CANT_SEND)
        driving = [t for t in (s.get("trucks") or {}).values()
                   if isinstance(t, dict) and t.get("march_info") and not t.get("is_finish")]
        if len(driving) >= _int(_system().get("meanwhile_drive_umber"), 2):
            return ok(code=E_CANT_SEND)
        form = req.get("formation") or {}
        hero_pairs = _norm_pairs(form.get("hero_id"))
        if not hero_pairs:
            return ok(code=E_COND)
        formation_info = {}
        helper = None
        if supporter_uid:
            if supporter_uid == MOCK_UID:
                return ok(code=E_ASSIST_SELF)
            al = _alliance(st.data)
            if not al:
                return ok(code=E_NOT_SAME_ALLIANCE)
            helpers = _ally_helpers(st.data, s, now)
            helper = next((h for h in helpers if _int(h["uid"]) == supporter_uid), None)
            if helper is None:
                return ok(code=E_NOT_SAME_ALLIANCE)
            if _int(helper.get("lock_uid")) > 0 and _int(helper.get("finish_ts")) > now:
                return ok(code=E_ASSIST_INFO_ERR)
            assist_cnt = _int(s.get("assist_count")) if _int(s.get("assist_stage")) == stage else 0
            if assist_cnt >= _int(_system().get("invite_assist_number"), 1):
                return ok(code=E_MAX_ASSISTED)
            hero_pairs = [(_int(e["pos"]), _int(e["hid"])) for e in helper["hero_map"]]
            formation_info = _helper_formation_proto(st.data, helper)
            power = _int(helper.get("power"))
        else:
            owned = _owned_heroes(st.data)
            if any(hid not in owned for _p, hid in hero_pairs):
                return ok(code=E_COND)
            # hero cannot be in another driving truck of mine
            used = set()
            for t in driving:
                for _p, hid in _norm_pairs((t.get("formation") or {}).get("hero_id")):
                    used.add(hid)
            if any(hid in used for _p, hid in hero_pairs):
                return ok(code=E_CANT_SEND)
            power = _formation_power(st.data, hero_pairs)
        routes = config().get("routes") or []
        if not routes:
            return ok(code=E_NO_ROUTE)
        ridx = _RNG.randrange(len(routes))
        route = routes[ridx]
        base_time = max(60, _int(route.get("time"), 3600))
        red = _expert_reduce_time(st)
        total_time = max(60, base_time * (10000 - red) // 10000) if red else base_time
        w = st.data.setdefault("world", {})
        mid = max(_int(w.get("next_march_id"), 5752001), 5752001)
        w["next_march_id"] = mid + 1
        sp = dict(route.get("start") or {"x": 512, "y": 512})
        al = _alliance(st.data)
        q = _int(truck.get("quality"), 2)
        fid = _int((((config().get("qualities") or {}).get(str(q)) or {}).get("formation_id")), 2001)
        sol, _spw = _auto_soldiers(st.data)
        squad = {
            "id": 1,
            "hero_id": [{"k": p, "v": hid} for p, hid in hero_pairs],
            "soldier": [{"id": _int(x["id"]), "count": _int(x["count"]), "minor_wound": 0} for x in sol],
        }
        mi = {
            "route_id": ridx + 1,
            "total_time": int(total_time),
            "march_id": int(mid),
            "begin_time": int(now),
            "kid": WORLD_KID,
            "start_point": sp,
            "old_total_time": int(base_time),
        }
        march = {
            "id": int(mid), "owner": MOCK_UID, "startpoint": sp, "endpoint": sp,
            "move_startpoint": {"x": float(sp["x"]), "y": float(sp["y"])},
            "move_endpoint": {"x": float(sp["x"]), "y": float(sp["y"])},
            "move_split_segment": [],
            "starttime": int(now), "endtime": int(now + total_time),
            "state": 2, "type": 23, "squad_list": squad, "formationid": fid,
            "target_type": 0, "aid": _int(al.get("aid")) if al else 0,
            "battletime": 0, "kid": WORLD_KID, "world_kid": WORLD_KID,
            "truck_escort": {
                "route_id": ridx + 1, "quality": q, "start_time": int(now),
                "end_time": int(now + total_time), "start_point": sp,
                "be_plundered": _int(truck.get("be_plundered")),
                "activity_id": aid, "truck_id": _int(truck.get("id")),
            },
        }
        truck["march_info"] = mi
        truck["formation"] = {
            "hero_id": [{"k": p, "v": hid} for p, hid in hero_pairs],
            "soldier": [],
        }
        truck["formation_info"] = formation_info
        truck["assist_uid"] = int(supporter_uid)
        truck["power"] = int(power)
        truck["raid_checks"] = 0
        s["send_count"] = send_cnt + 1
        s["send_stage"] = stage
        if supporter_uid:
            assist_cnt = _int(s.get("assist_count")) if _int(s.get("assist_stage")) == stage else 0
            s["assist_count"] = assist_cnt + 1
            s["assist_stage"] = stage
            s.setdefault("helper_locks", {})[str(int(supporter_uid))] = {
                "lock_uid": MOCK_UID, "finish_ts": int(now + total_time)}
        w.setdefault("marches", {})[str(mid)] = march
        res["changed"] = True
        st.save()
        st.audit("truck_escort_dispatch", category="truck_escort",
                 before={"truck_id": _int(truck.get("id")), "slot_id": _int(slot),
                         "quality": q, "march": None},
                 after={"truck_id": _int(truck.get("id")), "march_id": int(mid),
                        "route_id": ridx + 1, "total_time": int(total_time),
                        "end_ts": int(now + total_time),
                        "assist_uid": int(supporter_uid)},
                 detail={"serial_no": _int(s.get("serial_no")), "stage": stage,
                         "send_count": _int(s["send_count"]),
                         "heroes": [{"k": p, "v": hid} for p, hid in hero_pairs],
                         "power": int(power), "supporter": bool(supporter_uid),
                         "reduce_time_bp": red, "estimated_power": True})
        send_info = {
            "activity_id": aid,
            "send_truck_info": {"stage_index": int(s["send_stage"]), "count": _int(s["send_count"])},
            "truck_id": _int(truck.get("id")),
            "march_info": copy.deepcopy(mi),
            "formation": copy.deepcopy(truck["formation"]),
            "assist_info": {"stage_idx": int(s.get("assist_stage") or stage),
                            "assisted_count": _int(s.get("assist_count")) if _int(s.get("assist_stage")) == stage else 0},
            "assist_uid": int(supporter_uid),
        }
    _emit(srv, conn, res)
    push(srv, conn, "notify_world_march_add", {"march": march, "kid": WORLD_KID})
    push(srv, conn, "notify_player_march_add", {"march": march, "kid": WORLD_KID})
    push(srv, conn, "notify_truck_escort_send_truck_info", send_info)
    return ok(march_info=march)


# ---------------------------------------------------------------------------
# install handlers
# ---------------------------------------------------------------------------

def install():
    mapping = {
        "req_truck_escort_fliter_kingdom_self": h_fliter_kingdom_self,
        "req_truck_escort_refresh_truck_reward": h_refresh_truck_reward,
        "req_truck_escort_take_truck_reward": h_take_truck_reward,
        "req_truck_escort_get_truck_record": h_get_truck_record,
        "req_truck_escort_new_plunder_list": h_new_plunder_list,
        "req_truck_escort_plunder_fight": h_plunder_fight,
        "req_truck_escort_plunder_records": h_plunder_records,
        "req_truck_escort_plunder_battle_report": h_plunder_battle_report,
        "req_truck_escort_refresh_plunder_list": h_refresh_plunder_list,
        "req_truck_escort_issue_assisting_unit": h_issue_assisting_unit,
        "req_truck_escort_modify_assisting_unit": h_modify_assisting_unit,
        "req_truck_escort_withdraw_assisting_unit": h_withdraw_assisting_unit,
        "watch_truck_escort_assisting_unit_list": h_watch_assisting_unit_list,
        "rsp_truck_escort_assisting_unit_list": h_rsp_assisting_unit_list,
        "req_truck_escort_get_assist_info": h_get_assist_info,
        "req_truck_escort_get_assist_unit": h_get_assist_unit,
        "req_truck_escort_get_truck_assist_formation": h_get_truck_assist_formation,
        "req_truck_escort_get_other_truck_info": h_get_other_truck_info,
        "req_truck_escort_new_enemy_list": h_new_enemy_list,
        "req_truck_escort_refresh_enemy_list": h_refresh_enemy_list,
        "req_cheat_truck_escort_modify_truck_info": h_cheat_modify,
        "req_cheat_truck_escort_get_assisting_unit": h_cheat_assist,
        "req_world_march_detail": h_world_march_detail,
    }
    for k, fn in mapping.items():
        features.HANDLERS[k] = fn


install()
