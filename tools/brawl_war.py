"""Brawl War / Wild Brawl (activity 2438001, activity_type 2438).

Config: tools/brawl_war_config.json (gen_brawl_war_config.py) from client
v1.35.46 Lua configs:
  * activity_prefab[2438001]: duration [172800, 86400] = 2 days Fight + 1 day
    Show; brawl_war_config[1]: level 25 (Furnace), battle_num 10, people_num
    10, battle_time 600, prepare_time 30, ready_time 30, building_control 10,
    move_times 1, move_recovery_time 30, burn_time 1800, burn_speed 533,
    fix_time 600, fix_value 240, outfire_cost 100, resource_refresh_time 60,
    resource_refresh_interval 60, resource_refresh_num 10,
    airdrop_refresh_time 120, airdrop_interval_time 120, match_open_time
    [2,4,9,11,14,16,19,21], march_counter_limit [25,1].
  * 4 fixed buildings (601 centre 7000/35, 602..604 2000/10), 3 supply zones,
    4 airdrop items (FireworkBullet 30000, FrozenBullet 10s/cool 20,
    FirstAidKit [30,500000], SmokeBomb 20s), 3 refresh lines, 80x80 grid.
  * 14 brawl_war_task rows (6 visible participation missions 1..6 matches
    with >0 points + 4 legacy close=1 rows 7..10; use 5/10/15 airdrop items;
    reach 25000 season points) and 28 brawl_war_achievement rows in 3 chains
    (season points [253,1], career points [253,3], career items used 242).
  * store 2401 currency 620288 Brawl Coin / Pioneer Badge.

Schedule (ESTIMATED): weekly Monday 00:00 UTC cycle -> Fight stage 1 from
Monday 00:00 UTC for 48h (2 Fight days) -> Show stage 2 Wednesday 00:00 UTC
for 24h -> finished until next Monday.  stage_start_list = [fight, show,
finished] (client GetBrawlStage: 1 Fight / 2 Show / 3 Finished).  Match
windows per Fight day use match_open_time hours (server UTC): 02-04, 09-11,
14-16, 19-21.  Official cadence is 4-weekly; the private server runs weekly
(prediction collapsed, same approach as Alliance Mobilization).

Eligibility: natural account + Furnace >= 25 + Hero Generation >= 3 (server
day thresholds from brawl_war_hero_generation: day 113 -> gen 3).

Single-player accommodation (ESTIMATED, deterministic per match serial):
  * matchmaking creates a 10 slot room with the player + 9 deterministic NPC
    chiefs; NPC tickets become ready staggered inside ready_time; if the
    player is ready at ready_time expiry the room starts (remaining NPCs
    forced ready), otherwise the room dissolves back to Idle.
  * the 9 NPCs live on the battlefield: march to buildings/crates/airdrops
    and raid the player city; their scores and ranks are simulated in real
    time by the same building/collect/airdrop rules as the player.
  * city spawn points ring the map; NPC power/hero generation derive from
    sha256(match serial, index) (mode 1 = same hero generation, mode 2 =
    cross generation); wall_defense_max = burn_speed * burn_time (959400).

State data["brawl_war"]:
  activity_id, cycle_start, serial_no, stage, fight_num, match (room),
  battle (battlefield), season {matches, items_used, points},
  career {points, items_used, best_match, best_kill, best_occupy,
  best_collect, best_airdrop}, task_claimed, ach_claimed, records,
  record_totals, last_result, last_likes, next_room_serial,
  next_match_serial, next_march_id, _pending, _sent_prog, _cycle_seen.

Handlers: 28 request endpoints + 10 cheat endpoints (natural rejects cheats
with 3503).  Legacy fixtures (no natural_start) delegate to features_more
generic handlers.  Rewards are granted through experts._grant_pairs (resource
ledger + backpack) and every mutation is saved and audited.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

ACTIVITY_ID = 2438001
ACTIVITY_TYPE = 2438
SHOP_ID = 2401
COIN_ITEM = 620288
HERO_GEN_MIN = 3
MAX_MARCHES_SELF = 4          # ESTIMATED concurrency limit for brawl marches
MAX_LIVE_BOXES = 30           # ESTIMATED live supply crate cap
MAX_LIVE_AIRDROPS = 4
ROOM_PAGE = 10
TIME_CONVERT_PRICE = 0.2222222222222222

REQ_NAMES = (
    "req_brawl_war_get_task_reward", "req_brawl_war_get_achievement_reward",
    "req_brawl_war_player_record", "req_brawl_war_match_request",
    "req_brawl_war_match_cancel", "req_brawl_war_match_ready",
    "req_brawl_war_enter_battlefield", "req_brawl_war_battlefield_map_info",
    "req_brawl_war_move_city", "req_brawl_war_march",
    "req_brawl_war_march_speedup", "req_brawl_war_march_recall",
    "req_brawl_war_march_off_work", "req_brawl_war_march_detail",
    "req_brawl_war_exit_battlefield", "req_brawl_war_del_watch",
    "req_brawl_war_wall_outfire", "req_brawl_war_wall_fix_defense",
    "req_brawl_war_detail_4_player_situation",
    "req_brawl_war_use_airdrop_item", "req_brawl_war_resource_info",
    "req_brawl_war_score_rank", "req_brawl_war_building_send_map_expression",
    "req_brawl_war_march_send_map_expression", "req_brawl_war_mvp_like",
    "req_brawl_war_hospital_heal_soldier",
    "req_brawl_war_hospital_speed_up", "req_brawl_war_hospital_cancel_heal",
    "req_cheat_event_brawl_war_finish", "req_cheat_event_brawl_war_use_item",
    "req_cheat_finish_brawl_war_task", "req_cheat_create_brawl_warzone",
    "req_cheat_enter_brawl_warzone", "req_cheat_brawl_war_add_airdrop",
    "req_cheat_brawl_war_match_request", "req_cheat_brawl_war_mail",
    "req_cheat_set_brawl_match_gen", "req_cheat_brawl_war_set_people_num",
)

_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CHAINS = None

NPC_NAMES = (
    "Bjorn", "Astrid", "Ragnar", "Freya", "Ivar", "Sigrid", "Leif", "Nadia",
    "Ulf", "Kara", "Torsten", "Ylva", "Hakon", "Revna", "Sten", "Ingrid",
)
SPAWN_POINTS = (
    (40, 8), (62, 14), (73, 34), (72, 56), (58, 72),
    (40, 74), (20, 70), (8, 52), (7, 32), (18, 14),
)


# ---------------------------------------------------------------------------
# config / small helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "brawl_war_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _cfg() -> dict:
    return config().get("config") or {}


def _err(name: str) -> int:
    return int((config().get("errors") or {}).get(name) or 3503)


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _now() -> int:
    return int(time.time())


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _uid(data: dict) -> int:
    return _int(data.get("uid") or features.MOCK_UID, features.MOCK_UID)


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    if not isinstance(b, dict):
        b = (data.get("buildings") or {}).get(301)
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _server_day(data: dict, now: int | None = None) -> int:
    try:
        import unlock_module
        return int(unlock_module.server_day(data, now))
    except Exception:  # noqa: BLE001
        now = _now() if now is None else int(now)
        created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
        mid = created - (created % 86400)
        return max(1, (now - mid) // 86400 + 1)


def _rng(*parts) -> random.Random:
    h = hashlib.sha256(("|".join(str(p) for p in parts)).encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def _weighted(rng: random.Random, weights: list[int]) -> int:
    total = sum(max(1, int(w)) for w in weights)
    r = rng.randrange(total)
    acc = 0
    for i, w in enumerate(weights):
        acc += max(1, int(w))
        if r < acc:
            return i
    return len(weights) - 1


def _pairs(raw) -> list[tuple[int, int]]:
    """Normalise sproto pair/map arrays into [(k, v), ...]."""
    out: list[tuple[int, int]] = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                kk = _int(v.get("k", v.get("id", k)))
                vv = _int(v.get("v", v.get("count", 0)))
            else:
                kk, vv = _int(k), _int(v)
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                kk = _int(it.get("k", it.get("id", 0)))
                vv = _int(it.get("v", it.get("count", 0)))
            elif isinstance(it, (list, tuple)) and len(it) >= 2:
                kk, vv = _int(it[0]), _int(it[1])
            else:
                continue
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    return out


def _pairs_proto(items: list[tuple[int, int]]) -> list[dict]:
    return [{"k": int(k), "v": int(v)} for k, v in items]


def _flat_pairs(flat) -> list[list[int]]:
    raw = list(flat or [])
    out = []
    for i in range(0, len(raw) - 1, 2):
        iid, cnt = _int(raw[i]), _int(raw[i + 1])
        if iid > 0 and cnt > 0:
            out.append([iid, cnt])
    return out


def _agg_pairs(pairs: list) -> list[list[int]]:
    agg: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        if isinstance(p, dict):
            iid, cnt = _int(p.get("k", p.get("id"))), _int(p.get("v", p.get("count")))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            iid, cnt = _int(p[0]), _int(p[1])
        else:
            continue
        if iid > 0 and cnt > 0:
            if iid not in agg:
                order.append(iid)
                agg[iid] = 0
            agg[iid] += cnt
    return [[iid, agg[iid]] for iid in order]


# ---------------------------------------------------------------------------
# schedule / eligibility
# ---------------------------------------------------------------------------

def hero_gen(data: dict, now: int | None = None) -> int:
    sd = _server_day(data, now)
    hg = config().get("hero_generation") or {}
    best_day, best_gen = 1, 1
    for k, v in hg.items():
        try:
            day = int(k)
        except (TypeError, ValueError):
            continue
        if day <= sd and day >= best_day:
            best_day = day
            best_gen = _int((v or {}).get("hero_generation"), 1)
    if event_force.enabled(data):
        return max(HERO_GEN_MIN, best_gen)
    return max(1, best_gen)


def cycle_for(now: int | None = None, data: dict | None = None) -> dict:
    """Weekly Monday 00:00 UTC cycle: Fight Mon 00:00 -> Wed 00:00 (48h),
    Show Wed 00:00 -> Thu 00:00 (24h), finished until next Monday."""
    now = _now() if now is None else int(now)
    if data is not None and event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        show = int(start) + 2 * 86400
        finish = int(start) + 3 * 86400
        return {
            "id": ACTIVITY_ID, "cycle_start": int(start), "cycle_end": int(end),
            "stage_ts": [int(start), show, finish],
            "fight_ts": int(start), "show_ts": show, "finish_ts": finish,
            "stage": 1, "serial_no": 1,
        }
    day = now - (now % 86400)
    wd = time.gmtime(now).tm_wday  # Mon=0 .. Sun=6
    monday = day - wd * 86400
    fight = monday
    show = monday + 2 * 86400
    end = monday + 3 * 86400
    stage = 1 if fight <= now < show else (2 if show <= now < end else 3)
    return {
        "id": ACTIVITY_ID, "cycle_start": int(monday),
        "cycle_end": int(monday + 7 * 86400),
        "stage_ts": [int(fight), int(show), int(end)],
        "fight_ts": int(fight), "show_ts": int(show), "finish_ts": int(end),
        "stage": int(stage), "serial_no": int(monday // (7 * 86400)),
    }


def match_windows(cyc: dict) -> list[tuple[int, int]]:
    """Absolute match windows for the two Fight days (server UTC hours)."""
    hours = list(_cfg().get("match_open_time") or [2, 4, 9, 11, 14, 16, 19, 21])
    out = []
    days = max(1, int((cyc["show_ts"] - cyc["fight_ts"]) // 86400))
    for d in range(days):
        base = cyc["fight_ts"] + d * 86400
        for i in range(0, len(hours) - 1, 2):
            out.append((int(base + hours[i] * 3600),
                        int(base + hours[i + 1] * 3600)))
    return out


def in_match_window(now: int, cyc: dict | None = None,
                    data: dict | None = None) -> bool:
    cyc = cyc or cycle_for(now, data)
    if cyc["stage"] != 1:
        return False
    for a, b in match_windows(cyc):
        if a <= now < b:
            return True
    return False


def eligible(data: dict, now: int | None = None) -> bool:
    if not _natural(data):
        return False
    if event_force.enabled(data):
        return True
    if _furnace_lv(data) < _int(_cfg().get("level"), 25):
        return False
    return hero_gen(data, now) >= HERO_GEN_MIN


def _open_stage(data: dict, now: int | None = None) -> bool:
    if not eligible(data, now):
        return False
    return cycle_for(now, data)["stage"] in (1, 2)


def store_open(data: dict, now: int | None = None) -> bool:
    """Brawl War shop 2401 (Brawl Coin 620288) is open while the weekly
    event is in Fight or Show stage and the natural account is eligible."""
    return _open_stage(data, now)


# ---------------------------------------------------------------------------
# state / rollover
# ---------------------------------------------------------------------------

def _blank_res() -> dict:
    return {"pushes": [], "res_add": [], "bag_add": [], "dirty": False}


def _new_state(cyc: dict, now: int, prev: dict | None = None) -> dict:
    prev = prev if isinstance(prev, dict) else {}
    career = dict(prev.get("career") or {}) if isinstance(prev.get("career"), dict) else {}
    career.setdefault("points", 0)
    career.setdefault("items_used", 0)
    career.setdefault("best_match", 0)
    career.setdefault("best_kill", 0)
    career.setdefault("best_occupy", 0)
    career.setdefault("best_collect", 0)
    career.setdefault("best_airdrop", 0)
    return {
        "activity_id": ACTIVITY_ID,
        "cycle_start": int(cyc["cycle_start"]),
        "serial_no": int(cyc["serial_no"]),
        "stage": int(cyc["stage"]),
        "fight_num": 0,
        "match": None,
        "battle": None,
        "season": {"matches": 0, "items_used": 0, "points": 0},
        "career": career,
        "task_claimed": {},
        "ach_claimed": dict(prev.get("ach_claimed") or {})
        if isinstance(prev.get("ach_claimed"), dict) else {},
        "records": list(prev.get("records") or [])[:50]
        if isinstance(prev.get("records"), list) else [],
        "record_totals": dict(prev.get("record_totals") or {})
        if isinstance(prev.get("record_totals"), dict) else
        {"count": 0, "first": 0, "rank_sum": 0},
        "last_result": None,
        "last_likes": [],
        "next_room_serial": _int(prev.get("next_room_serial"), 1) or 1,
        "next_match_serial": _int(prev.get("next_match_serial"), 1) or 1,
        "next_march_id": _int(prev.get("next_march_id"), 6000001) or 6000001,
        "_pending": [],
        "_sent_prog": {},
        "_cycle_seen": int(now),
    }


def _ensure_state_locked(st, now: int) -> tuple[dict, dict, bool]:
    data = st.data
    cyc = cycle_for(now, data)
    s = data.get("brawl_war")
    if not isinstance(s, dict):
        s = _new_state(cyc, now)
        data["brawl_war"] = s
        try:
            st.audit("brawl_war_state_create", category="event",
                     after={"cycle_start": s["cycle_start"],
                            "serial_no": s["serial_no"],
                            "stage": s["stage"]})
        except Exception:  # noqa: BLE001
            pass
        return s, cyc, True
    if _int(s.get("cycle_start")) != _int(cyc["cycle_start"]):
        old_cycle = s.get("cycle_start")
        # settle a leftover battle from the previous cycle before rollover
        b = s.get("battle")
        if isinstance(b, dict) and not b.get("finished"):
            res_tmp = _blank_res()
            _process_battle_locked(st, s, b, _int(b.get("endtime"), now), res_tmp)
            _finish_battle_locked(st, s, b, _int(b.get("endtime"), now),
                                  res_tmp, reason="rollover")
        s2 = _new_state(cyc, now, prev=s)
        s2["last_likes"] = []
        data["brawl_war"] = s2
        try:
            st.audit("brawl_war_cycle_rollover", category="event",
                     before={"cycle_start": old_cycle},
                     after={"cycle_start": s2["cycle_start"],
                            "serial_no": s2["serial_no"]})
        except Exception:  # noqa: BLE001
            pass
        return s2, cyc, True
    s["stage"] = int(cyc["stage"])
    s.setdefault("season", {"matches": 0, "items_used": 0, "points": 0})
    s.setdefault("career", {"points": 0, "items_used": 0, "best_match": 0,
                            "best_kill": 0, "best_occupy": 0, "best_collect": 0,
                            "best_airdrop": 0})
    for k in ("matches", "items_used", "points"):
        s["season"].setdefault(k, 0)
    for k in ("points", "items_used", "best_match", "best_kill", "best_occupy",
              "best_collect", "best_airdrop"):
        s["career"].setdefault(k, 0)
    s.setdefault("task_claimed", {})
    s.setdefault("ach_claimed", {})
    s.setdefault("records", [])
    s.setdefault("record_totals", {"count": 0, "first": 0, "rank_sum": 0})
    s.setdefault("_pending", [])
    s.setdefault("_sent_prog", {})
    s.setdefault("next_room_serial", 1)
    s.setdefault("next_match_serial", 1)
    s.setdefault("next_march_id", 6000001)
    return s, cyc, False


def _queue(s: dict, name: str, payload: dict) -> None:
    s.setdefault("_pending", []).append({"name": name, "data": payload})


def _take_pending(s: dict) -> list[tuple[str, dict]]:
    out = []
    for row in s.pop("_pending", []) or []:
        if isinstance(row, dict) and row.get("name"):
            out.append((str(row["name"]), row.get("data") or {}))
    return out


def _emit(srv, conn, res: dict) -> None:
    for name, data in res.get("pushes") or []:
        push(srv, conn, name, data)
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update",
             {"type": "add", "data": res["res_add"]})
    if res.get("res_del"):
        push(srv, conn, "notify_resource_update",
             {"type": "del", "data": res["res_del"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update",
             {"type": "add", "data": res["bag_add"]})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update",
             {"type": "del", "data": res["bag_del"]})


# ---------------------------------------------------------------------------
# rewards / tasks / achievements
# ---------------------------------------------------------------------------

def _grant_locked(st, s: dict, flat, reason: str, res: dict) -> list[dict]:
    pairs = _agg_pairs(_flat_pairs(flat))
    if not pairs:
        return []
    out, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    res.setdefault("res_add", []).extend(res_add or [])
    res.setdefault("bag_add", []).extend(bag_add or [])
    res["dirty"] = True
    return out


def _chains() -> list[list[str]]:
    global _CHAINS
    if _CHAINS is not None:
        return _CHAINS
    achs = config().get("achievements") or {}
    by_pre: dict[int, list[int]] = {}
    for k, row in achs.items():
        by_pre.setdefault(_int(row.get("pre_task")), []).append(int(k))
    chains = []
    for head in sorted(by_pre.get(0, [])):
        chain = []
        cur = head
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            chain.append(str(cur))
            child = achs.get(str(cur))
            # find next row whose pre_task == cur
            nxt = None
            for k, row in achs.items():
                if _int(row.get("pre_task")) == cur:
                    nxt = int(k)
                    break
            cur = nxt
        if chain:
            chains.append(chain)
    _CHAINS = chains
    return chains


def _task_progress(s: dict, tid: str) -> int:
    row = (config().get("tasks") or {}).get(str(tid))
    if not row:
        return 0
    num = _int(row.get("num"))
    ttype = _int(row.get("task_type"))
    cond = row.get("condition") or []
    season = s.get("season") or {}
    if ttype == 240:
        raw = _int(season.get("matches"))
    elif ttype == 242:
        raw = _int(season.get("items_used"))
    elif ttype == 241:
        sub = _int(cond[1]) if len(cond) >= 2 else 1
        raw = _int((s.get("career") or {}).get("points")) if sub == 3 else _int(season.get("points"))
    else:
        raw = 0
    return max(0, min(num, raw))


def _ach_raw(s: dict, row: dict) -> int:
    ttype = _int(row.get("task_type"))
    cond = row.get("condition") or []
    season = s.get("season") or {}
    career = s.get("career") or {}
    if ttype == 241:
        sub = _int(cond[1]) if len(cond) >= 2 else 1
        return max(0, _int(career.get("points")) if sub == 3 else _int(season.get("points")))
    if ttype == 242:
        return max(0, _int(career.get("items_used")))
    if ttype == 240:
        return max(0, _int(season.get("matches")))
    return 0


def _ach_head(s: dict) -> dict[str | None, tuple[str, int]]:
    """chain head -> (achievement id, capped progress) for unclaimed heads."""
    out = {}
    claimed = s.get("ach_claimed") or {}
    achs = config().get("achievements") or {}
    for chain in _chains():
        head = None
        for aid in chain:
            if aid not in claimed:
                head = aid
                break
        if head is None:
            continue
        row = achs.get(head)
        if not row:
            continue
        raw = _ach_raw(s, row)
        out[chain[0]] = (head, min(_int(row.get("num")), raw))
    return out


def _task_visible(row: dict) -> bool:
    # close==1 rows (1500006..1500009, 7..10 matches) are legacy hidden rows
    # excluded from the 10 mission award list (client filters close==0).
    return _int(row.get("close")) == 0


def _task_quests(s: dict) -> list[dict]:
    out = []
    claimed = s.get("task_claimed") or {}
    for tid in sorted((config().get("tasks") or {}), key=lambda x: int(x)):
        if str(tid) in claimed:
            continue
        row = (config().get("tasks") or {}).get(str(tid)) or {}
        if not _task_visible(row):
            continue
        prog = _task_progress(s, tid)
        if prog > 0:
            out.append({"id": int(tid), "progress": int(prog)})
    return out


def _task_finishs(s: dict) -> list[dict]:
    return [{"id": int(tid), "isgetaward": True}
            for tid in sorted((s.get("task_claimed") or {}), key=lambda x: int(x))]


def _ach_quests(s: dict) -> list[dict]:
    out = []
    for _root, (aid, prog) in _ach_head(s).items():
        if prog > 0:
            out.append({"id": int(aid), "progress": int(prog)})
    return out


def _ach_finishs(s: dict) -> list[dict]:
    out = []
    claimed = s.get("ach_claimed") or {}
    for chain in _chains():
        last = None
        for aid in chain:
            if aid in claimed:
                last = aid
        if last is not None:
            out.append({"id": int(last), "isgetaward": True})
    return out


def _push_progress_updates_locked(s: dict, res: dict) -> None:
    seen = s.setdefault("_sent_prog", {})
    claimed_t = s.get("task_claimed") or {}
    for tid in sorted((config().get("tasks") or {}), key=lambda x: int(x)):
        if str(tid) in claimed_t:
            continue
        row = (config().get("tasks") or {}).get(str(tid)) or {}
        if not _task_visible(row):
            continue
        prog = _task_progress(s, tid)
        key = "t:%s" % tid
        if _int(seen.get(key), -1) == prog:
            continue
        seen[key] = prog
        if prog > 0:
            res["pushes"].append(("notify_brawl_war_task_update", {
                "id": ACTIVITY_ID,
                "quest": {"id": int(tid), "progress": int(prog)},
            }))
    for _root, (aid, prog) in _ach_head(s).items():
        key = "a:%s" % aid
        if _int(seen.get(key), -1) == prog:
            continue
        seen[key] = prog
        res["pushes"].append(("notify_brawl_war_achievement_update", {
            "quest": {"id": int(aid), "progress": int(prog)},
        }))


# ---------------------------------------------------------------------------
# world objects / payload builders
# ---------------------------------------------------------------------------

def _cfg_fixed() -> dict[int, dict]:
    return {int(r["id"]): r for r in (config().get("fixed_obj") or [])}


def _build_size(btype: int) -> tuple[int, int]:
    row = (config().get("obj") or {}).get(str(int(btype))) or {}
    return max(1, _int(row.get("width"), 2)), max(1, _int(row.get("height"), 2))


def _building_rect(cfgrow: dict) -> tuple[int, int, int, int]:
    w, h = _build_size(int(cfgrow["type"]))
    cx, cy = _int(cfgrow["x"]), _int(cfgrow["y"])
    return (cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2)


def _in_building_footprint(x: int, y: int, margin: int = 0) -> bool:
    for row in _cfg_fixed().values():
        x1, y1, x2, y2 = _building_rect(row)
        if x1 - margin <= x <= x2 + margin and y1 - margin <= y <= y2 + margin:
            return True
    return False


def _sp_state(end_ts: int, uid: int, idx: int, start_ts: int,
              to_uid: int = 0) -> dict:
    return {
        "end_ts": int(end_ts),
        "origin_list": [{
            "uid": int(uid), "idx": int(idx), "start_ts": int(start_ts),
            "wound_map": [], "heal_map": [], "to_uid": int(to_uid),
        }],
    }


def _city_obj(b: dict, c: dict) -> dict:
    """world_mapobj payload for a brawl city (type 1 map_city)."""
    w = b["wall"] if c["uid"] == b["self_uid"] else None
    wall_max = _int((w or {}).get("wound_max"), 0) if w else 0
    wall_wound = _int((w or {}).get("wound"), 0) if w else 0
    mc = {
        "uid": int(c["uid"]), "lv": _int(c.get("lv"), 1),
        "nickName": str(c.get("nick") or ""), "aid": 0, "abbr": "",
        "kid": 1,
        "burn_starttime": _int(c.get("burn_start")),
        "burn_endtime": _int(c.get("burn_end")),
        "burn_type": _int(c.get("burn_type")),
        "burn_speed": float(c.get("burn_speed") or 0.0),
        "wall_wound": wall_wound, "wall_defense_max": wall_max,
        "brawl_war_hero_gen": _int(c.get("hero_gen"), 1),
    }
    if c.get("ice_until"):
        mc["brawl_war_ice_state"] = _sp_state(
            c["ice_until"], b["self_uid"], c.get("ice_idx", 1),
            c.get("ice_start", 0), c["uid"])
    if c.get("hide_until"):
        mc["brawl_war_hide_state"] = _sp_state(
            c["hide_until"], b["self_uid"], c.get("hide_idx", 1),
            c.get("hide_start", 0), c["uid"])
    if c.get("burn_end"):
        mc["brawl_war_bomb_state"] = _sp_state(
            c["burn_end"], c.get("burn_uid", c["uid"]), 1,
            c.get("burn_start", 0), c["uid"])
    return {"point": {"x": _int(c["x"]), "y": _int(c["y"])}, "type": 1,
            "map_city": mc}


def _building_obj(b: dict, bl: dict) -> dict:
    mb = {
        "id": _int(bl["id"]), "state": _int(bl.get("state"), 3),
        "time": _int(bl.get("time")), "uid": _int(bl.get("uid")),
        "hero_gen": _int(bl.get("hero_gen")), "score_begin": _int(bl.get("score_begin")),
        "first_occupy": [{"uid": _int(u.get("uid")), "tag": bool(u.get("tag", True))}
                         for u in (bl.get("first_occupy") or [])],
        "troop_limit": _int(bl.get("troop_limit")),
        "soldier_cnt": _int(bl.get("soldier_cnt")),
    }
    if bl.get("bomb_state"):
        mb["brawl_war_bomb_state"] = bl["bomb_state"]
    return {"point": {"x": _int(bl["x"]), "y": _int(bl["y"])},
            "type": _int(bl["type"]), "map_brawl_building": mb}


def _resource_obj(r: dict) -> dict:
    return {"point": {"x": _int(r["x"]), "y": _int(r["y"])}, "type": 605,
            "map_brawl_resource": {
                "id": 1, "uid": 0, "aid": 0, "march_id": 0, "kid": 0,
                "bomb_time": 0, "create_time": _int(r.get("create_time")),
            }}


def _airdrop_obj(a: dict) -> dict:
    return {"point": {"x": _int(a["x"]), "y": _int(a["y"])}, "type": 606,
            "map_brawl_airdrop": {"create_time": _int(a.get("create_time"))}}


def _all_mapobjs(b: dict) -> list[dict]:
    objs = [_city_obj(b, c) for c in b["cities"]]
    objs += [_building_obj(b, bl) for bl in b["buildings"]]
    objs += [_resource_obj(r) for r in b["resources"]]
    objs += [_airdrop_obj(a) for a in b["airdrops"]]
    return objs


def _burn_data(w: dict) -> dict:
    if _int(w.get("burn_end")) > _int(w.get("burn_start")):
        return {"starttime": _int(w["burn_start"]), "endtime": _int(w["burn_end"]),
                "speed": _int(round(float(w.get("burn_speed") or 0)))}
    return {"starttime": 0, "endtime": 0, "speed": 0}


def _march_proto(m: dict) -> dict:
    return {k: v for k, v in m.items()
            if not k.startswith("_") and k != "npc"}


def _who(s: dict) -> dict:
    return s


def _march_update_push(m: dict) -> tuple[str, dict]:
    return ("notify_brawl_war_march_update", {
        "id": _int(m["id"]), "owner": _int(m["owner"]),
        "type": _int(m.get("type")), "change": _march_proto(m), "del": {},
        "preset_expression": {},
    })


def _march_del_push(m: dict) -> tuple[str, dict]:
    return ("notify_brawl_war_march_del", {
        "id": _int(m["id"]), "owner": _int(m["owner"]),
        "type": _int(m.get("type")),
    })


# ---------------------------------------------------------------------------
# battle helpers
# ---------------------------------------------------------------------------

def _spawn_for(n: int) -> tuple[int, int]:
    return SPAWN_POINTS[int(n) % len(SPAWN_POINTS)]


def _travel_time(x1: int, y1: int, x2: int, y2: int, speed: float) -> int:
    dist = math.hypot(float(x2) - float(x1), float(y2) - float(y1))
    return max(2, int(math.ceil(dist / max(0.5, speed))))


def _player_power(data: dict) -> int:
    for k in ("power",):
        v = _int(data.get(k))
        if v > 0:
            return v
    try:
        import live_state
        return int(live_state.POWER)
    except Exception:  # noqa: BLE001
        return 5000000


def _soldier_ids(data: dict) -> list[int]:
    out = []
    sold = data.get("soldiers")
    if isinstance(sold, dict):
        for k, v in sold.items():
            if isinstance(v, dict):
                cnt = _int(v.get("count") or v.get("num"))
            else:
                cnt = _int(v)
            if cnt > 0 and str(k).isdigit():
                out.append(int(k))
    if not out:
        out = [10100]
    return sorted(out)


def _squad_from_req(req: dict, data: dict) -> tuple[dict, int, int]:
    f = req.get("formation") or {}
    sold = _pairs(f.get("soldier"))
    heroes = _pairs(f.get("hero_id"))
    if not sold:
        sid = _soldier_ids(data)[0]
        sold = [(sid, 1000)]
    cnt = sum(c for _s, c in sold)
    sl = {
        "id": 1,
        "soldier": [{"id": int(sid), "count": int(c)} for sid, c in sold],
        "hero_id": [{"k": int(k), "v": int(v)} for k, v in heroes],
    }
    first_sid = int(sold[0][0])
    return sl, max(1, cnt), first_sid


def _new_battle(st, s: dict, m: dict, now: int) -> dict:
    data = st.data
    cfg = _cfg()
    self_uid = _uid(data)
    self_gen = hero_gen(data, now)
    prep = _int(cfg.get("prepare_time"), 30)
    btime = _int(cfg.get("battle_time"), 600)
    start = int(now)
    end = start + btime
    bstart = start + prep
    serial = _int(s.get("next_match_serial"), 1) or 1
    s["next_match_serial"] = serial + 1
    mode = _int(m.get("mode"), 2)
    room_id = str(m.get("room_id") or "bw-%s-%s" % (s.get("serial_no"), serial))
    room_tickets = [t for t in (m.get("tickets") or []) if _int(t.get("uid")) != self_uid]
    base_power = max(1, _player_power(data))
    burn_speed = _int(cfg.get("burn_speed"), 533)
    burn_time = _int(cfg.get("burn_time"), 1800)
    wall_max = max(1, burn_speed * burn_time)  # 959400 (estimated wall pool)
    rng = _rng("spawn", s.get("serial_no"), serial, self_uid)
    self_slot = rng.randrange(len(SPAWN_POINTS))
    points = [SPAWN_POINTS[(self_slot + i) % len(SPAWN_POINTS)] for i in range(10)]
    nick = str(data.get("nickname") or "Chief")
    cities = []
    cities.append({
        "uid": self_uid, "nick": nick, "hero_gen": self_gen,
        "lv": max(1, _furnace_lv(data)), "npc": False,
        "x": points[0][0], "y": points[0][1],
        "ice_until": 0, "ice_cool_until": 0, "ice_start": 0, "ice_idx": 0,
        "hide_until": 0, "hide_start": 0, "hide_idx": 0,
        "burn_start": 0, "burn_end": 0, "burn_type": 0, "burn_speed": 0.0,
        "burn_uid": 0, "dead": False, "npc_next": 0, "_npc_index": -1,
        "_npc_count": 0, "power": base_power,
    })
    scores = {str(self_uid): {"kill": 0, "occupy": 0, "collect": 0,
                              "airdrop": 0, "last": start}}
    used_uids = {self_uid}
    for i in range(9):
        h = hashlib.sha256(("brawl:npc:%s:%s:%s" % (s.get("serial_no"), serial, i)).encode()).digest()
        uid = 8300000 + (int.from_bytes(h[:3], "big") % 900000)
        while uid in used_uids:
            uid += 1
        used_uids.add(uid)
        name = NPC_NAMES[(h[3] + i) % len(NPC_NAMES)] + str(10 + (h[4] % 89))
        if mode == 1:
            gen = self_gen
        else:
            gen = HERO_GEN_MIN + (h[5] % max(1, self_gen - HERO_GEN_MIN + 1))
        # NPC strength 0.35x..0.94x of the player's power (ESTIMATED solo tuning
        # so an active player can contest buildings; defender gets 1.15x)
        power = int(base_power * (0.35 + (h[6] % 60) / 100.0))
        pts = points[i + 1]
        cities.append({
            "uid": uid, "nick": name, "hero_gen": gen,
            "lv": 25 + (h[7] % 11), "npc": True,
            "x": pts[0], "y": pts[1],
            "ice_until": 0, "ice_cool_until": 0, "ice_start": 0, "ice_idx": 0,
            "hide_until": 0, "hide_start": 0, "hide_idx": 0,
            "burn_start": 0, "burn_end": 0, "burn_type": 0, "burn_speed": 0.0,
            "burn_uid": 0, "dead": False,
            "npc_next": bstart + 2 + (h[8] % 7), "_npc_index": i,
            "_npc_count": 0, "power": power,
        })
        scores[str(uid)] = {"kill": 0, "occupy": 0, "collect": 0,
                            "airdrop": 0, "last": start}
    buildings = []
    for row in config().get("fixed_obj") or []:
        buildings.append({
            "id": _int(row["id"]), "type": _int(row["type"]),
            "x": _int(row["x"]), "y": _int(row["y"]),
            "state": 3, "time": 0, "uid": 0, "hero_gen": 0,
            "score_begin": 0, "last_accrue": 0, "first_occupy": [],
            "troop_limit": 0, "soldier_cnt": 0, "bomb_state": None,
            "expression": None,
        })
    # initial airdrop item inventory: free_num for items with free_recover
    inv, free_ts = {}, {}
    for idx, row in enumerate(config().get("airdrop_item") or [], 1):
        free_n = _int(row.get("free_num"))
        inv[str(idx)] = free_n if free_n > 0 else 0
        fr = row.get("free_recover") or []
        if fr:
            free_ts[str(idx)] = start + _int(fr[0], 120)
        else:
            free_ts[str(idx)] = 0
    b = {
        "match_serial": serial, "mode": mode, "room_id": room_id,
        "starttime": start, "prepare": prep, "battle_time": btime,
        "battle_start": bstart, "endtime": end, "self_uid": self_uid,
        "hero_gen": self_gen, "chat_room_id": 700000 + (serial % 900000),
        "last_tick": start,
        "cities": cities, "buildings": buildings,
        "resources": [], "airdrops": [],
        "marches": {}, "next_res_id": 1, "next_airdrop_id": 1,
        "box_wave": 0, "airdrop_wave": 0,
        "scores": scores,
        "move_city_free": {"count": _int(cfg.get("move_times"), 1),
                           "next_calc_ts": start + _int(cfg.get("move_recovery_time"), 30)},
        "airdrop_inv": inv, "airdrop_free_ts": free_ts,
        "airdrop_cool_ts": {"1": 0, "2": 0, "3": 0, "4": 0},
        "items_used": 0,
        "wall": {"wound": wall_max, "wound_max": wall_max,
                 "burn_start": 0, "burn_end": 0, "burn_speed": 0,
                 "burn_type": 0, "fix_cd": 0, "last_accrue": start,
                 "burn_down": False},
        "hospital": {"wound": {}, "heal": None, "free_heal_cnt": 1},
        "continual": {"uid": 0, "cnt": 0},
        "expressions": [], "finished": False, "finished_ts": 0, "reason": "",
        "next_box_spawn": start + _int(cfg.get("resource_refresh_time"), 60),
        "next_airdrop_spawn": start + _int(cfg.get("airdrop_refresh_time"), 120),
    }
    return b


def _city(b: dict, uid: int) -> dict | None:
    for c in b["cities"]:
        if _int(c["uid"]) == int(uid):
            return c
    return None


def _self_city(b: dict) -> dict | None:
    return _city(b, b["self_uid"])


def _city_at(b: dict, x: int, y: int) -> dict | None:
    for c in b["cities"]:
        if _int(c["x"]) == int(x) and _int(c["y"]) == int(y):
            return c
    return None


def _building_at(b: dict, x: int, y: int) -> dict | None:
    for bl in b["buildings"]:
        if _int(bl["x"]) == int(x) and _int(bl["y"]) == int(y):
            return bl
    return None


def _building_by_id(b: dict, bid: int) -> dict | None:
    for bl in b["buildings"]:
        if _int(bl["id"]) == int(bid):
            return bl
    return None


def _res_at(b: dict, x: int, y: int) -> dict | None:
    for r in b["resources"]:
        if _int(r["x"]) == int(x) and _int(r["y"]) == int(y):
            return r
    return None


def _res_by_id(b: dict, rid: int) -> dict | None:
    for r in b["resources"]:
        if _int(r["id"]) == int(rid):
            return r
    return None


def _airdrop_by_id(b: dict, aid: int) -> dict | None:
    for a in b["airdrops"]:
        if _int(a["id"]) == int(aid):
            return a
    return None


def _airdrop_at(b: dict, x: int, y: int) -> dict | None:
    for a in b["airdrops"]:
        if _int(a["x"]) == int(x) and _int(a["y"]) == int(y):
            return a
    return None


def _score_row(b: dict, uid: int) -> dict:
    return b["scores"].setdefault(str(uid), {
        "kill": 0, "occupy": 0, "collect": 0, "airdrop": 0,
        "last": _int(b.get("starttime")),
    })


def _add_score(b: dict, uid: int, cat: str, pts: int, ts: int) -> None:
    if pts <= 0:
        return
    row = _score_row(b, uid)
    row[cat] = _int(row.get(cat)) + int(pts)
    row["last"] = int(ts)


def _self_total(b: dict) -> int:
    row = _score_row(b, b["self_uid"])
    return sum(_int(row.get(k)) for k in ("kill", "occupy", "collect", "airdrop"))


def _score_info_cell(row: dict) -> dict:
    return {
        "kill_score": _int(row.get("kill")),
        "occupy_score": _int(row.get("occupy")),
        "collect_score": _int(row.get("collect")),
        "airdrop_score": _int(row.get("airdrop")),
    }


def _rank_rows(b: dict) -> list[dict]:
    rows = []
    for uid_str, sc in b["scores"].items():
        uid = int(uid_str)
        total = sum(_int(sc.get(k)) for k in ("kill", "occupy", "collect", "airdrop"))
        c = _city(b, uid)
        rows.append({
            "uid": uid, "value": total, "score_info": _score_info_cell(sc),
            "hero_gen": _int((c or {}).get("hero_gen"), 1),
            "time": _int(sc.get("last")), "_last": _int(sc.get("last")),
        })
    rows.sort(key=lambda r: (-r["value"], r["_last"], r["uid"]))
    return rows


def _rank_cells(b: dict) -> list[dict]:
    return [{k: v for k, v in r.items() if not k.startswith("_")}
            for r in _rank_rows(b)]


def _accrue_locked(b: dict, t: int) -> bool:
    changed = False
    fixed = _cfg_fixed()
    for bl in b["buildings"]:
        if _int(bl.get("state")) == 4 and _int(bl.get("uid")) > 0:
            last = _int(bl.get("last_accrue"))
            if t > last:
                row = fixed.get(_int(bl["id"])) or {}
                pts = _int(row.get("control_score")) * (t - last)
                if pts > 0:
                    _add_score(b, _int(bl["uid"]), "occupy", pts, t)
                    changed = True
                bl["last_accrue"] = t
        else:
            bl["last_accrue"] = 0
    w = b["wall"]
    if _int(w.get("burn_end")) > 0:
        last = max(_int(w.get("last_accrue")), _int(w.get("burn_start")))
        upto = min(t, _int(w["burn_end"]))
        if upto > last:
            dmg = int(round(float(w.get("burn_speed") or 0) * (upto - last)))
            if dmg > 0:
                w["wound"] = max(0, _int(w["wound"]) - dmg)
                changed = True
                if _int(w["wound"]) <= 0:
                    w["burn_down"] = True
        if t >= _int(w["burn_end"]) and not w.get("burn_down"):
            w["burn_start"] = 0
            w["burn_end"] = 0
            w["burn_speed"] = 0
            w["burn_type"] = 0
    w["last_accrue"] = t
    return changed


def _point_clear(b: dict, x: int, y: int, allow_airdrop: bool = False) -> bool:
    if x < 1 or x > 78 or y < 1 or y > 78:
        return False
    if _in_building_footprint(x, y):
        return False
    for c in b["cities"]:
        if _int(c["x"]) == x and _int(c["y"]) == y:
            return False
    for r in b["resources"]:
        if _int(r["x"]) == x and _int(r["y"]) == y:
            return False
    if not allow_airdrop:
        for a in b["airdrops"]:
            if _int(a["x"]) == x and _int(a["y"]) == y:
                return False
    return True


def _spawn_boxes_locked(b: dict, t: int, res: dict) -> None:
    cfg = _cfg()
    zones = config().get("resource_refresh") or []
    num = _int(cfg.get("resource_refresh_num"), 10)
    wave = _int(b.get("box_wave"))
    b["box_wave"] = wave + 1
    if not zones:
        return
    room = max(0, MAX_LIVE_BOXES - len(b["resources"]))
    n = min(num, room)
    rng = _rng("box", b["match_serial"], wave)
    weights = [max(1, sum(_int(x) for x in (z.get("drop_conditions") or [1])))
               for z in zones]
    res_count = _int((config().get("resource") or [{}])[0].get("res_count"), 150)
    for _i in range(n):
        z = zones[_weighted(rng, weights)]
        rg = z.get("refresh_range") or [15, 15, 27, 27]
        x1, x2 = sorted((_int(rg[0]), _int(rg[2])))
        y1, y2 = sorted((_int(rg[1]), _int(rg[3])))
        x = y = 0
        for _try in range(30):
            cx = rng.randint(max(1, x1), min(78, x2))
            cy = rng.randint(max(1, y1), min(78, y2))
            if _point_clear(b, cx, cy):
                x, y = cx, cy
                break
        if not (x or y):
            continue
        rid = _int(b.get("next_res_id"), 1) or 1
        b["next_res_id"] = rid + 1
        r = {"id": rid, "x": x, "y": y, "res_count": res_count,
             "create_time": int(t), "collect_march": 0, "collect_owner": 0}
        b["resources"].append(r)
        res["pushes"].append(("notify_brawl_war_mapobj_add",
                              {"obj": _resource_obj(r)}))
    res["dirty"] = True


def _spawn_airdrop_locked(b: dict, t: int, res: dict) -> None:
    wave = _int(b.get("airdrop_wave"))
    b["airdrop_wave"] = wave + 1
    rng = _rng("airdrop", b["match_serial"], wave)
    x = y = 0
    for _try in range(30):
        cx = 42 + rng.randint(0, 8)
        cy = 42 + rng.randint(0, 8)
        if _point_clear(b, cx, cy, allow_airdrop=True):
            x, y = cx, cy
            break
    if not (x or y):
        return
    aid = _int(b.get("next_airdrop_id"), 1) or 1
    b["next_airdrop_id"] = aid + 1
    a = {"id": aid, "x": x, "y": y, "create_time": int(t)}
    b["airdrops"].append(a)
    if len(b["airdrops"]) > MAX_LIVE_AIRDROPS:
        old = b["airdrops"].pop(0)
        res["pushes"].append(("notify_brawl_war_mapobj_del", {
            "point": {"x": _int(old["x"]), "y": _int(old["y"])}, "type": 606}))
    res["pushes"].append(("notify_brawl_war_mapobj_add",
                          {"obj": _airdrop_obj(a)}))
    res["dirty"] = True


# ---------------------------------------------------------------------------
# battle simulation (event loop)
# ---------------------------------------------------------------------------

def _free_ts_map(b: dict) -> list[dict]:
    out = []
    for k in sorted((b.get("airdrop_free_ts") or {}), key=lambda x: int(x)):
        ts = _int(b["airdrop_free_ts"][k])
        if ts > 0:
            out.append({"k": int(k), "v": ts})
    return out


def _airdrop_items_proto(b: dict) -> list[dict]:
    out = []
    for k in sorted((b.get("airdrop_inv") or {}), key=lambda x: int(x)):
        out.append({"id": int(k), "count": _int(b["airdrop_inv"][k])})
    return out


def _enter_payload(b: dict) -> dict:
    c = _self_city(b)
    mf = b["move_city_free"]
    return {
        "city_point": {"x": _int(c["x"]), "y": _int(c["y"])},
        "starttime": _int(b["starttime"]), "endtime": _int(b["endtime"]),
        "move_city_free": {"count": _int(mf["count"]),
                           "next_calc_ts": _int(mf["next_calc_ts"]),
                           "move_num": _int(mf["count"])},
        "chat_room_id": _int(b["chat_room_id"]),
        "score": _self_total(b),
        "airdrop_item": _airdrop_items_proto(b),
        "airdrop_free_ts_map": _free_ts_map(b),
    }


def _heal_data_proto(heal: dict | None) -> dict | None:
    if not isinstance(heal, dict) or not heal.get("pairs"):
        return None
    return {
        "soldiers": [{"k": int(sid), "v": int(cnt)} for sid, cnt in heal["pairs"]],
        "finish_ts": _int(heal.get("finish_ts")),
        "total_time": _int(heal.get("total_time")),
    }


def _wound_pairs_map(wound: dict, only: list[int] | None = None) -> list[dict]:
    out = []
    keys = sorted(wound, key=lambda x: int(x))
    for sid in keys:
        if only is not None and int(sid) not in only:
            continue
        out.append({"k": int(sid), "v": _int(wound[sid])})
    return out


def _wound_self_locked(b: dict, count: int, res: dict, sid: int | None = None) -> None:
    if count <= 0:
        return
    h = b["hospital"]
    wmap = h.setdefault("wound", {})
    if sid is None:
        sk = sorted(wmap, key=lambda x: int(x))
        sid = int(sk[0]) if sk else 10100
    key = str(int(sid))
    wmap[key] = _int(wmap.get(key)) + int(count)
    res["pushes"].append(("notify_brawl_war_hospital_wound_soldiers", {
        "wound_soldiers": [{"k": int(key), "v": _int(wmap[key])}]}))
    res["dirty"] = True


def _burn_city_locked(c: dict, b: dict, t: int, uid: int) -> None:
    cfg = _cfg()
    dur = min(_int(cfg.get("burn_time"), 1800), _int(cfg.get("burn_time_max"), 172800))
    c["burn_start"] = int(t)
    c["burn_end"] = int(t + dur)
    c["burn_speed"] = float(_int(cfg.get("burn_speed"), 533))
    c["burn_type"] = 1
    c["burn_uid"] = int(uid)


def _city_power(b: dict, uid: int) -> int:
    c = _city(b, uid)
    p = _int((c or {}).get("power"))
    return p if p > 0 else 1


def _brawl_engine_duel(st, b: dict, m: dict, enemy_power: int, player_power: int,
                        seed_salt: int = 0):
    """Original battle engine duel from a brawl march's real squad."""
    try:
        import battle_stats as _bs
        sq = m.get("squad_list") or {}
        heroes = []
        for h in sq.get("hero_id") or []:
            if isinstance(h, dict):
                k = _int(h.get("k")); v = _int(h.get("v"))
                if v > 0:
                    heroes.append([k if k > 0 else len(heroes) + 1, v])
        soldiers = []
        for s in sq.get("soldier") or []:
            if isinstance(s, dict):
                sid = _int(s.get("id")); cnt = _int(s.get("count"))
                if sid > 0 and cnt > 0:
                    soldiers.append({"id": sid, "count": cnt})
        if not heroes:
            return None
        seed = 920000 + ((_int(m.get("id")) * 131 + _int(seed_salt)) % 100000)
        duel = _bs.duel_with_power(st.data, heroes, _int(enemy_power), max(1, _int(player_power)),
                                   seed=seed, battle_type=2, limit_time=120000,
                                   battle_id=_int(m.get("id")), soldiers=soldiers or None,
                                   enemy_count=3)
        if duel is None:
            return None
        er = duel["result"]
        meta = {
            "engine": duel["engine"], "seed": seed, "win": bool(duel["win"]),
            "time": int(er.get("battle_time") or 0),
            "frames": int(er.get("frames") or 0),
            "timeout": bool(er.get("is_timeout")),
            "end_data": er.get("end_data") or [],
            "atk_rating": duel["atk_rating"], "enemy_rating": duel["enemy_rating"],
            "enemy_projected": True,
        }
        m["_battle"] = meta
        return meta
    except Exception:  # noqa: BLE001
        return None


def _apply_building_attack_locked(st, b: dict, uid: int, m: dict,
                                  bid: int, t: int, res: dict,
                                  self_attack: bool = False) -> None:
    bl = _building_by_id(b, bid)
    if bl is None:
        return
    cfg = _cfg()
    ctrl = _int(cfg.get("building_control"), 10)
    cur_uid = _int(bl.get("uid"))
    cur_state = _int(bl.get("state"))
    if cur_uid == int(uid) and cur_state in (4, 5):
        return
    was_other = cur_uid > 0 and cur_uid != int(uid)
    cnt = _int(m.get("_squad_cnt"), 0)
    if was_other and cur_state in (4, 5):
        if cur_state == 4:
            _accrue_locked(b, t)
        # defender holds an advantage (estimated 1.15x); loser is repelled
        rng = _rng("bldbattle", b["match_serial"], bid, int(uid), cur_uid, t)
        atk_pow = _city_power(b, uid)
        def_pow = _city_power(b, cur_uid) * 1.15
        _meta = None
        if self_attack:
            _meta = _brawl_engine_duel(st, b, m, def_pow, atk_pow, _int(bid) * 7 + _int(cur_uid))
            if _meta is not None:
                atk_pow = max(1, _int(m.get("_squad_cnt")) * 0 + atk_pow)
        if _meta is not None:
            lost = not bool(_meta["win"])
        else:
            lost = atk_pow * rng.uniform(0.85, 1.15) < def_pow
        if lost:
            if self_attack:
                wound = max(1, int(cnt * rng.uniform(0.04, 0.09)))
                _wound_self_locked(b, min(350, wound), res, m.get("_sid"))
                res["pushes"].append(("notify_brawl_war_score_update", {
                    "score": _self_total(b)}))
            res["dirty"] = True
            return
    city = _city(b, uid)
    gen = _int((city or {}).get("hero_gen"), 1)
    bl["state"] = 5
    bl["uid"] = int(uid)
    bl["hero_gen"] = gen
    bl["time"] = int(t + ctrl)
    bl["score_begin"] = 0
    bl["last_accrue"] = 0
    bl["troop_limit"] = max(3000, cnt)
    bl["soldier_cnt"] = cnt if cnt > 0 else 1000
    res["pushes"].append(("notify_brawl_war_mapobj_update", {
        "point": {"x": _int(bl["x"]), "y": _int(bl["y"])},
        "type": _int(bl["type"]), "change": _building_obj(b, bl), "del": {},
    }))
    res["dirty"] = True
    if self_attack:
        rng = _rng("atkb", b["match_serial"], uid, bid, t)
        wound = max(1, int(cnt * (rng.uniform(0.03, 0.06) if was_other else rng.uniform(0.01, 0.03))))
        _wound_self_locked(b, min(300, wound), res, m.get("_sid"))


def _start_return_locked(b: dict, m: dict, t: int) -> None:
    m["state"] = 4
    m["_phase"] = "returning"
    back = max(2, _int(m.get("_travel"), 2))
    m["_evt"] = int(t + back)
    m["endtime"] = int(t + back)
    # returning march: starttime marks return start (client animates backwards)
    m["starttime"] = int(t)


def _settle_collect_locked(st, b: dict, m: dict, t: int, res: dict,
                           finish: bool = False) -> None:
    col = m.get("_collect")
    if not isinstance(col, dict):
        return
    r = _res_by_id(b, col["rid"])
    elapsed = max(0, int(t) - _int(col["start"]))
    units = min(_int(col["total"]), int(_int(col["speed"]) * elapsed))
    if finish:
        units = _int(col["total"])
    delta = max(0, units - _int(col.get("done")))
    if delta > 0:
        col["done"] = _int(col.get("done")) + delta
        _add_score(b, _int(m["owner"]), "collect", delta, t)
        if r is not None:
            r["res_count"] = max(0, _int(col["total"]) - _int(col["done"]))
        res["dirty"] = True
    if _int(col.get("done")) >= _int(col["total"]) or finish:
        if r is not None:
            if _int(r.get("collect_march")) == _int(m["id"]):
                try:
                    b["resources"].remove(r)
                except ValueError:
                    pass
                res["pushes"].append(("notify_brawl_war_mapobj_del", {
                    "point": {"x": _int(r["x"]), "y": _int(r["y"])},
                    "type": 605}))
        m["_collect"] = None
        _start_return_locked(b, m, t)


def _grant_random_airdrop_locked(st, s: dict, b: dict, t: int, res: dict) -> int:
    rng = _rng("pick", b["match_serial"], _int(b.get("next_airdrop_id")), t)
    itype = 1 + rng.randrange(4)
    key = str(itype)
    inv = b.setdefault("airdrop_inv", {})
    inv[key] = _int(inv.get(key)) + 1
    res["pushes"].append(("notify_brawl_war_airdrop_item_update", {
        "item_type": itype, "count": _int(inv[key]),
        "airdrop_free_ts_map": _free_ts_map(b), "is_pickup": True,
    }))
    res["dirty"] = True
    return itype


def _apply_npc_raid_locked(st, b: dict, npc_uid: int, t: int, res: dict) -> None:
    selfc = _self_city(b)
    if selfc is None or selfc.get("dead"):
        return
    if t >= _int(b["endtime"]):
        return
    if t < _int(selfc.get("hide_until")):
        return
    cfg = _cfg()
    npc = _city(b, npc_uid)
    base_power = max(1, _player_power(st.data))
    ratio = max(0.3, min(1.5, float((npc or {}).get("power") or base_power) / base_power))
    rng = _rng("raid", b["match_serial"], npc_uid, t)
    wall = b["wall"]
    if _int(wall.get("burn_end")) <= t:
        # initial hit + burning (burn_speed per second, burn_time cap)
        hit = int(_int(cfg.get("burn_speed"), 533) * (1 + ratio))
        wall["wound"] = max(0, _int(wall["wound"]) - hit)
        if _int(wall["wound"]) <= 0:
            wall["burn_down"] = True
        _burn_city_locked(selfc, b, t, npc_uid)
        wall["burn_start"] = int(t)
        wall["burn_end"] = int(t + min(_int(cfg.get("burn_time"), 1800),
                                       _int(cfg.get("burn_time_max"), 172800)))
        wall["burn_speed"] = float(_int(cfg.get("burn_speed"), 533))
        wall["burn_type"] = 1
        wall["last_accrue"] = int(t)
    wounds = 15 + rng.randint(0, 35)
    _wound_self_locked(b, wounds, res, _soldier_ids(st.data)[0])
    c = _self_city(b)
    res["pushes"].append(("notify_brawl_war_mapobj_update", {
        "point": {"x": _int(c["x"]), "y": _int(c["y"])}, "type": 1,
        "change": _city_obj(b, c), "del": {},
    }))
    res["pushes"].append(("notify_brawl_war_wall_update", {
        "burn_data": _burn_data(wall), "wound": _int(wall["wound"]),
    }))
    res["pushes"].append(("notify_brawl_war_battlefield_city_update", {
        "point": {"x": _int(c["x"]), "y": _int(c["y"])},
        "be_atk": True, "burn_down": _int(wall["wound"]) <= 0,
    }))
    res["dirty"] = True


def _apply_self_city_attack_locked(st, b: dict, m: dict, t: int,
                                   res: dict) -> None:
    target = _city(b, _int(m.get("_target_uid")))
    if target is None or _int(target["uid"]) == b["self_uid"]:
        return
    if t < _int(target.get("hide_until")):
        return
    base = max(1, _player_power(st.data))
    rng = _rng("cityatk", b["match_serial"], m["id"], t)
    atk = base
    dff = max(1, _int(target.get("power"), base))
    win = atk * rng.uniform(0.85, 1.15) >= dff
    _meta = _brawl_engine_duel(st, b, m, dff, atk, _int(target.get("uid")))
    if _meta is not None:
        win = bool(_meta["win"])
    kills = rng.randint(250, 600) if win else rng.randint(60, 180)
    _add_score(b, b["self_uid"], "kill", kills, t)
    cnt = _int(m.get("_squad_cnt"), 1000)
    wound = max(1, int(cnt * (rng.uniform(0.03, 0.08) if win else rng.uniform(0.08, 0.16))))
    _wound_self_locked(b, min(400, wound), res, m.get("_sid"))
    if win:
        _burn_city_locked(target, b, t, b["self_uid"])
        res["pushes"].append(("notify_brawl_war_mapobj_update", {
            "point": {"x": _int(target["x"]), "y": _int(target["y"])},
            "type": 1, "change": _city_obj(b, target), "del": {},
        }))
        ct = b.setdefault("continual", {"uid": 0, "cnt": 0})
        if _int(ct.get("uid")) == b["self_uid"]:
            ct["cnt"] = _int(ct.get("cnt")) + 1
        else:
            ct["uid"] = b["self_uid"]
            ct["cnt"] = 1
        res["pushes"].append(("notify_brawl_war_continual_kill", {
            "uid": b["self_uid"], "kill_cnt": _int(ct["cnt"])}))
    res["pushes"].append(("notify_brawl_war_score_update", {
        "score": _self_total(b)}))
    res["dirty"] = True


def _make_npc_march_locked(st, s: dict, b: dict, city: dict, t: int,
                           arrival: int, mtype: int, endpoint: tuple[int, int],
                           target_type: int, kind: str, target_id: str,
                           extra: dict) -> dict:
    s_next = _int(s.get("next_march_id"), 6000001) or 6000001
    s["next_march_id"] = s_next + 1
    m = {
        "id": s_next, "owner": _int(city["uid"]),
        "startpoint": {"x": _int(city["x"]), "y": _int(city["y"])},
        "endpoint": {"x": int(endpoint[0]), "y": int(endpoint[1])},
        "move_startpoint": {"x": float(city["x"]), "y": float(city["y"])},
        "move_endpoint": {"x": float(endpoint[0]), "y": float(endpoint[1])},
        "starttime": int(t), "endtime": int(arrival), "move_split_segment": [],
        "state": 2, "type": int(mtype), "formationid": 1,
        "target_type": int(target_type), "aid": 0, "battletime": 0,
        "kid": 1, "world_kid": 1,
        "_npc": True, "_target_kind": kind, "_target_id": str(target_id),
        "_evt": int(arrival), "_travel": max(2, int(arrival) - int(t)),
        "_picked": False, "_squad_cnt": 0, "_sid": 0,
    }
    m.update(extra or {})
    b["marches"][str(m["id"])] = m
    return m


def _npc_act_locked(st, s: dict, b: dict, city: dict, t: int, res: dict) -> None:
    cfg = _cfg()
    speed = 4.0 * (1.0 + _int(cfg.get("march_speed_extra_percent"), 4) / 100.0)
    idx = _int(city.get("_npc_index"), 0)
    cnt = _int(city.get("_npc_count"), 0)
    city["_npc_count"] = cnt + 1
    rng = _rng("npcact", b["match_serial"], idx, cnt)
    if t < _int(b["battle_start"]):
        city["npc_next"] = _int(b["battle_start"]) + rng.randint(1, 5)
        return
    if t >= _int(b["endtime"]) - 4:
        city["npc_next"] = _int(b["endtime"]) + 9999
        return
    roll = rng.random()
    selfc = _self_city(b)
    can_raid = (selfc is not None and not selfc.get("dead")
                and t >= _int(selfc.get("hide_until"))
                and _int(b["wall"].get("wound")) > 0)
    if roll < 0.06 and can_raid:
        travel = _travel_time(city["x"], city["y"], selfc["x"], selfc["y"], speed)
        arrival = int(t + travel)
        m = _make_npc_march_locked(
            st, s, b, city, t, arrival, 2, (selfc["x"], selfc["y"]), 1,
            "raid", str(selfc["uid"]),
            {"atk_city": {"target": _int(selfc["uid"]), "target_aid": 0,
                          "target_side": 0}})
        res["pushes"].append(("notify_brawl_war_march_add",
                              {"march": _march_proto(m)}))
        city["npc_next"] = arrival + rng.randint(8, 15)
        res["dirty"] = True
        return
    cands, weights = [], []
    for bl in b["buildings"]:
        if _int(bl.get("uid")) == _int(city["uid"]) and _int(bl.get("state")) in (4, 5):
            continue
        cands.append(bl)
        weights.append(4 if _int(bl["type"]) == 601 else 2)
    if roll < 0.62 and cands:
        bl = cands[_weighted(rng, weights)]
        travel = _travel_time(city["x"], city["y"], bl["x"], bl["y"], speed)
        arrival = int(t + travel)
        m = _make_npc_march_locked(
            st, s, b, city, t, arrival, 1401, (bl["x"], bl["y"]),
            _int(bl["type"]), "building", str(bl["id"]),
            {"brawl_war_atk_building": {"targetid": _int(bl["id"])}})
        res["pushes"].append(("notify_brawl_war_march_add",
                              {"march": _march_proto(m)}))
        city["npc_next"] = (arrival + _int(cfg.get("building_control"), 10)
                            + rng.randint(4, 10))
        res["dirty"] = True
        return
    crates = [r for r in b["resources"] if not _int(r.get("collect_march"))]
    if roll < 0.88 and crates:
        r = crates[rng.randrange(len(crates))]
        travel = _travel_time(city["x"], city["y"], r["x"], r["y"], speed)
        arrival = int(t + travel)
        m = _make_npc_march_locked(
            st, s, b, city, t, arrival, 1403, (r["x"], r["y"]), 605,
            "resource", str(r["id"]),
            {"brawl_war_collect_resource": {"refresh_id": 1, "target": _int(r["id"]),
                                            "target_aid": 0, "target_side": 0}})
        res["pushes"].append(("notify_brawl_war_march_add",
                              {"march": _march_proto(m)}))
        city["npc_next"] = arrival + rng.randint(6, 12)
        res["dirty"] = True
        return
    if b["airdrops"]:
        a = b["airdrops"][rng.randrange(len(b["airdrops"]))]
        travel = _travel_time(city["x"], city["y"], a["x"], a["y"], speed)
        arrival = int(t + travel)
        m = _make_npc_march_locked(st, s, b, city, t, arrival, 1405,
                                   (a["x"], a["y"]), 606, "airdrop",
                                   str(a["id"]), {})
        res["pushes"].append(("notify_brawl_war_march_add",
                              {"march": _march_proto(m)}))
        city["npc_next"] = arrival + rng.randint(8, 14)
        res["dirty"] = True
        return
    city["npc_next"] = int(t + rng.randint(2, 5))


def _process_march_event_locked(st, s: dict, b: dict, key: str, m: dict,
                                t: int, res: dict) -> None:
    owner = _int(m["owner"])
    if m.get("_npc"):
        b["marches"].pop(key, None)
        res["pushes"].append(_march_del_push(m))
        res["dirty"] = True
        kind = m.get("_target_kind")
        if kind == "building":
            _apply_building_attack_locked(st, b, owner, m,
                                          _int(m.get("_target_id")), t, res)
        elif kind == "resource":
            r = _res_by_id(b, _int(m.get("_target_id")))
            if r is not None and not _int(r.get("collect_march")):
                pts = _int(r.get("res_count"), 0)
                _add_score(b, owner, "collect", pts, t)
                try:
                    b["resources"].remove(r)
                except ValueError:
                    pass
                res["pushes"].append(("notify_brawl_war_mapobj_del", {
                    "point": {"x": _int(r["x"]), "y": _int(r["y"])},
                    "type": 605}))
        elif kind == "airdrop":
            a = _airdrop_by_id(b, _int(m.get("_target_id")))
            if a is not None:
                try:
                    b["airdrops"].remove(a)
                except ValueError:
                    pass
                res["pushes"].append(("notify_brawl_war_mapobj_del", {
                    "point": {"x": _int(a["x"]), "y": _int(a["y"])},
                    "type": 606}))
                _add_score(b, owner, "airdrop", 200, t)
        elif kind == "raid":
            _apply_npc_raid_locked(st, b, owner, t, res)
        return
    mtype = _int(m.get("type"))
    state = _int(m.get("state"), 2)
    if state == 3 and mtype == 1403:
        _settle_collect_locked(st, b, m, t, res, finish=True)
        res["pushes"].append(_march_update_push(m))
        return
    if state == 4:
        b["marches"].pop(key, None)
        res["pushes"].append(_march_del_push(m))
        res["dirty"] = True
        if m.get("_picked") and m.get("_target_kind") == "airdrop":
            _grant_random_airdrop_locked(st, s, b, t, res)
            try:
                st.audit("brawl_war_airdrop_pickup", category="event",
                         detail={"match": b["match_serial"], "ts": t})
            except Exception:  # noqa: BLE001
                pass
        return
    kind = m.get("_target_kind")
    if kind == "building":
        if mtype == 1401:
            _apply_building_attack_locked(st, b, owner, m,
                                          _int(m.get("_target_id")), t, res,
                                          self_attack=(owner == b["self_uid"]))
        _start_return_locked(b, m, t)
        res["pushes"].append(_march_update_push(m))
    elif kind == "resource":
        if mtype == 1403:
            r = _res_by_id(b, _int(m.get("_target_id")))
            if r is None or _int(r.get("collect_march")):
                _start_return_locked(b, m, t)
                res["pushes"].append(_march_update_push(m))
            else:
                speed = _int((config().get("resource") or [{}])[0].get("speed"), 5)
                total = max(1, _int(r.get("res_count"), 150))
                total_time = max(1, int(math.ceil(total / float(max(1, speed)))))
                m["state"] = 3
                m["_collect"] = {"rid": _int(r["id"]), "start": int(t),
                                 "total": total, "speed": max(1, speed), "done": 0}
                m["_evt"] = int(t + total_time)
                m["endtime"] = int(t + total_time)
                r["collect_march"] = _int(m["id"])
                r["collect_owner"] = owner
                res["pushes"].append(_march_update_push(m))
        else:
            _start_return_locked(b, m, t)
            res["pushes"].append(_march_update_push(m))
    elif kind == "airdrop":
        a = _airdrop_by_id(b, _int(m.get("_target_id")))
        if a is not None:
            try:
                b["airdrops"].remove(a)
            except ValueError:
                pass
            res["pushes"].append(("notify_brawl_war_mapobj_del", {
                "point": {"x": _int(a["x"]), "y": _int(a["y"])}, "type": 606}))
            m["_picked"] = True
        _start_return_locked(b, m, t)
        res["pushes"].append(_march_update_push(m))
    elif kind == "city":
        _apply_self_city_attack_locked(st, b, m, t, res)
        _start_return_locked(b, m, t)
        res["pushes"].append(_march_update_push(m))
    else:
        _start_return_locked(b, m, t)
        res["pushes"].append(_march_update_push(m))
    res["dirty"] = True


def _process_battle_locked(st, s: dict, b: dict, now: int, res: dict) -> None:
    """Advance the deterministic battlefield simulation up to `now` (capped at
    endtime) processing events in chronological order."""
    end_b = _int(b["endtime"])
    upto = min(int(now), end_b)
    guard = 0
    last_t = _int(b.get("starttime"), upto)
    while guard < 20000:
        guard += 1
        cand = []
        nbs = _int(b.get("next_box_spawn"))
        if 0 < nbs < end_b:
            cand.append(nbs)
        nas = _int(b.get("next_airdrop_spawn"))
        if 0 < nas < end_b:
            cand.append(nas)
        for bl in b["buildings"]:
            if _int(bl.get("state")) == 5 and 0 < _int(bl.get("time")):
                cand.append(_int(bl["time"]))
        for m in b["marches"].values():
            ev = _int(m.get("_evt"))
            if ev > 0:
                cand.append(ev)
        for c in b["cities"]:
            if c.get("npc") and not c.get("dead"):
                nx = _int(c.get("npc_next"))
                if nx > 0:
                    cand.append(nx)
        if not cand:
            break
        t_ev = min(cand)
        if t_ev > upto:
            break
        if t_ev < last_t:
            t_ev = last_t
        _accrue_locked(b, t_ev)
        last_t = t_ev
        # spawn boxes
        nbs = _int(b.get("next_box_spawn"))
        if 0 < nbs < end_b and nbs <= t_ev:
            _spawn_boxes_locked(b, nbs, res)
            b["next_box_spawn"] = nbs + max(1, _int(_cfg().get("resource_refresh_interval"), 60))
        nas = _int(b.get("next_airdrop_spawn"))
        if 0 < nas < end_b and nas <= t_ev:
            _spawn_airdrop_locked(b, nas, res)
            b["next_airdrop_spawn"] = nas + max(1, _int(_cfg().get("airdrop_interval_time"), 120))
        # building control completions
        for bl in b["buildings"]:
            if _int(bl.get("state")) == 5 and 0 < _int(bl.get("time")) <= t_ev:
                uid = _int(bl.get("uid"))
                if uid > 0:
                    fo = bl.setdefault("first_occupy", [])
                    if not any(_int(x.get("uid")) == uid for x in fo):
                        fo.append({"uid": uid, "tag": True})
                        row = _cfg_fixed().get(_int(bl["id"])) or {}
                        bonus = _int(row.get("first_control_score"))
                        _add_score(b, uid, "occupy", bonus, t_ev)
                bl["state"] = 4
                bl["time"] = 0
                bl["score_begin"] = int(t_ev)
                bl["last_accrue"] = int(t_ev)
                res["pushes"].append(("notify_brawl_war_mapobj_update", {
                    "point": {"x": _int(bl["x"]), "y": _int(bl["y"])},
                    "type": _int(bl["type"]), "change": _building_obj(b, bl),
                    "del": {},
                }))
                res["dirty"] = True
        # marches
        for key in list(b["marches"].keys()):
            m = b["marches"].get(key)
            if not isinstance(m, dict):
                continue
            if _int(m.get("_evt")) <= t_ev:
                _process_march_event_locked(st, s, b, key, m, t_ev, res)
        # NPC decisions
        for c in b["cities"]:
            if c.get("npc") and not c.get("dead") and _int(c.get("npc_next")) <= t_ev:
                _npc_act_locked(st, s, b, c, t_ev, res)
        if b["wall"].get("burn_down"):
            b["wall"]["wound"] = 0
            b["_burn_down"] = True
            break
    if upto > last_t:
        _accrue_locked(b, upto)
    b["last_tick"] = upto


def _refill_self_airdrop_locked(b: dict, now: int, res: dict) -> None:
    items = config().get("airdrop_item") or []
    inv = b.setdefault("airdrop_inv", {})
    fts = b.setdefault("airdrop_free_ts", {})
    changed_types = []
    for idx, row in enumerate(items, 1):
        key = str(idx)
        fr = row.get("free_recover") or []
        if not fr:
            continue
        interval = max(1, _int(fr[0], 120))
        step = max(1, _int(fr[1], 1))
        free_n = max(1, _int(row.get("free_num"), 1))
        ts = _int(fts.get(key))
        if ts <= 0:
            ts = int(now) + interval
            fts[key] = ts
            continue
        loops = 0
        while ts <= now and loops < 50:
            loops += 1
            if _int(inv.get(key)) < free_n:
                inv[key] = min(free_n, _int(inv.get(key)) + step)
                changed_types.append(idx)
            ts += interval
        if loops >= 50:
            ts = int(now) + interval
        fts[key] = ts
    for idx in changed_types:
        res["pushes"].append(("notify_brawl_war_airdrop_item_update", {
            "item_type": int(idx), "count": _int(inv.get(str(idx))),
            "airdrop_free_ts_map": _free_ts_map(b), "is_pickup": False,
        }))
        res["dirty"] = True


def _refill_move_city_locked(b: dict, now: int, res: dict) -> None:
    mf = b.setdefault("move_city_free", {"count": 0, "next_calc_ts": 0})
    times = max(1, _int(_cfg().get("move_times"), 1))
    rec = max(1, _int(_cfg().get("move_recovery_time"), 30))
    ts = _int(mf.get("next_calc_ts"))
    if ts <= 0:
        mf["next_calc_ts"] = int(now) + rec
        return
    if now < ts:
        return
    if _int(mf.get("count")) < times:
        mf["count"] = times
        mf["next_calc_ts"] = int(now) + rec
        res["pushes"].append(("notify_brawl_war_move_city_free", {
            "count": _int(mf["count"]), "next_calc_ts": _int(mf["next_calc_ts"])}))
    else:
        mf["next_calc_ts"] = int(now) + rec
    res["dirty"] = True


def _tick_hospital_locked(st, b: dict, now: int, res: dict) -> None:
    h = b["hospital"]
    heal = h.get("heal")
    if isinstance(heal, dict) and heal.get("pairs") and now >= _int(heal.get("finish_ts")):
        pairs = [[int(sid), int(cnt)] for sid, cnt in heal["pairs"]]
        h["heal"] = None
        res["pushes"].append(("notify_brawl_war_hospital_heal_finish", {
            "soldiers": [{"k": sid, "v": cnt} for sid, cnt in pairs]}))
        res["dirty"] = True


def _finish_battle_locked(st, s: dict, b: dict, now: int, res: dict,
                          reason: str = "time") -> None:
    if b.get("finished"):
        return
    b["finished"] = True
    finish_ts = _int(b["endtime"]) if reason in ("time", "rollover") else int(now)
    b["finished_ts"] = finish_ts
    b["reason"] = reason
    rows = _rank_rows(b)
    self_uid = b["self_uid"]
    self_rank = 1
    for i, r in enumerate(rows, 1):
        if _int(r["uid"]) == self_uid:
            self_rank = i
            break
    rank_cells = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    self_row = _score_row(b, self_uid)
    career = s["career"]
    self_total = sum(_int(self_row.get(k)) for k in ("kill", "occupy", "collect", "airdrop"))
    cats = (("kill", "best_kill"), ("occupy", "best_occupy"),
            ("collect", "best_collect"), ("airdrop", "best_airdrop"))
    record_flags = {}
    new_total = self_total > _int(career.get("best_match"))
    if new_total:
        career["best_match"] = self_total
    for ck, bk in cats:
        val = _int(self_row.get(ck))
        flag = val > _int(career.get(bk))
        if flag:
            career[bk] = val
        record_flags[ck] = flag
    # MVPs: 1 total, 2 occupy, 3 collect, 4 airdrop
    mvps = []
    for mtype, ck in ((1, None), (2, "occupy"), (3, "collect"), (4, "airdrop")):
        if ck is None:
            best = rows[0]
            val = _int(best["value"])
            uid = _int(best["uid"])
        else:
            best = max(rows, key=lambda r: (_int(r["score_info"].get(ck + "_score")),
                                            -r["uid"]))
            val = _int(best["score_info"].get(ck + "_score"))
            uid = _int(best["uid"])
        c = _city(b, uid)
        mvps.append({"type": mtype, "uid": uid,
                     "hero_gen": _int((c or {}).get("hero_gen"), 1),
                     "score": val})
    player_data = {
        "total_score": {"value": self_total, "is_new_record": bool(new_total)},
        "kill_score": {"value": _int(self_row.get("kill")),
                       "is_new_record": bool(record_flags["kill"])},
        "occupy_score": {"value": _int(self_row.get("occupy")),
                         "is_new_record": bool(record_flags["occupy"])},
        "collect_score": {"value": _int(self_row.get("collect")),
                          "is_new_record": bool(record_flags["collect"])},
        "airdrop_score": {"value": _int(self_row.get("airdrop")),
                          "is_new_record": bool(record_flags["airdrop"])},
    }
    result = {
        "self_rank": int(self_rank), "rank_data": rank_cells,
        "player_data": player_data, "mvps": mvps,
        "match_mode": _int(b.get("mode"), 2),
        "enter_ts": _int(b.get("starttime")), "finished_ts": int(finish_ts),
        "reason": reason,
    }
    # record cell uses score_detail map: 1 total, 2 kill, 3 occupy, 4 collect, 5 airdrop
    rec_rank = []
    for r in rows:
        si = r["score_info"]
        rec_rank.append({
            "uid": _int(r["uid"]), "hero_gen": _int(r["hero_gen"]),
            "score_detail": [
                {"k": 1, "v": _int(r["value"])},
                {"k": 2, "v": _int(si.get("kill_score"))},
                {"k": 3, "v": _int(si.get("occupy_score"))},
                {"k": 4, "v": _int(si.get("collect_score"))},
                {"k": 5, "v": _int(si.get("airdrop_score"))},
            ],
        })
    record = {
        "enter_ts": _int(b.get("starttime")), "self_rank": int(self_rank),
        "self_score": int(self_total), "rank_data": rec_rank,
        "mode": _int(b.get("mode"), 2),
    }
    s.setdefault("records", []).insert(0, record)
    del s["records"][50:]
    tot = s.setdefault("record_totals", {"count": 0, "first": 0, "rank_sum": 0})
    tot["count"] = _int(tot.get("count")) + 1
    if self_rank == 1:
        tot["first"] = _int(tot.get("first")) + 1
    tot["rank_sum"] = _int(tot.get("rank_sum")) + int(self_rank)
    # season / career points
    season = s["season"]
    season["points"] = _int(season.get("points")) + self_total
    career["points"] = _int(career.get("points")) + self_total
    if self_total > 0:
        season["matches"] = _int(season.get("matches")) + 1
    s["last_result"] = {
        "self_rank": int(self_rank), "rank_data": rank_cells,
        "player_data": player_data, "mvps": mvps,
        "match_mode": _int(b.get("mode"), 2), "enter_ts": _int(b.get("starttime")),
        "reason": reason,
    }
    s["last_likes"] = []
    s["battle"] = None
    res["pushes"].append(("notify_brawl_war_battlefield_result", {
        "self_rank": int(self_rank), "rank_data": rank_cells,
        "player_data": player_data, "mvps": mvps,
        "match_mode": _int(b.get("mode"), 2),
    }))
    # NOTE: notify_brawl_war_hospital_reset (17558) has no payload in the
    # schema; the client resets hospital state on battlefield_result itself.
    res["pushes"].append(("notify_brawl_war_player_init", {
        "state": 0, "chat_room_id": 0, "battle_cd_ts": 0}))
    _push_progress_updates_locked(s, res)
    res["dirty"] = True
    try:
        st.audit("brawl_war_battle_finish", category="event",
                 after={"self_rank": int(self_rank), "self_score": int(self_total),
                        "mvps": mvps},
                 detail={"match_serial": b.get("match_serial"), "mode": b.get("mode"),
                         "reason": reason, "players": len(rows),
                         "season_points": season["points"],
                         "career_points": career["points"]})
    except Exception:  # noqa: BLE001
        pass


def _advance_battle_locked(st, s: dict, now: int, res: dict) -> dict | None:
    b = s.get("battle")
    if not isinstance(b, dict) or b.get("finished"):
        return None
    old_total = _self_total(b)
    _process_battle_locked(st, s, b, now, res)
    _refill_self_airdrop_locked(b, now, res)
    _refill_move_city_locked(b, now, res)
    _tick_hospital_locked(st, b, now, res)
    if _self_total(b) != old_total:
        res["pushes"].append(("notify_brawl_war_score_update",
                              {"score": _self_total(b)}))
    if b["wall"].get("burn_down"):
        b["_burn_down"] = True
        selfc = _self_city(b)
        if selfc is not None and not selfc.get("dead"):
            selfc["dead"] = True
            res["pushes"].append(("notify_brawl_war_battlefield_city_update", {
                "point": {"x": _int(selfc["x"]), "y": _int(selfc["y"])},
                "be_atk": True, "burn_down": True}))
    if b.get("_burn_down") or now >= _int(b["endtime"]):
        _finish_battle_locked(st, s, b, now, res,
                              reason="burn_down" if b.get("_burn_down") else "time")
        return None
    return b


# ---------------------------------------------------------------------------
# room / match flow
# ---------------------------------------------------------------------------

def _match_info_payload(mode: int, state: int, no_ready: int = 0,
                        create_time: int = 0, room_limit: int = 10,
                        cd_begin: int = 0) -> dict:
    return {
        "match_state": int(state), "no_ready_count": int(no_ready),
        "no_ready_cd_begin_time": int(cd_begin),
        "ticket_create_time": int(create_time),
        "match_mode": int(mode), "room_limit": int(room_limit),
    }


def _room_info_payload(m: dict) -> dict:
    return {
        "id": str(m.get("room_id") or ""),
        "tickets": [{"uid": _int(t["uid"]), "ready": bool(t.get("ready"))}
                    for t in (m.get("tickets") or [])],
        "create_time": _int(m.get("create_time")),
        "wait_ready_begin": _int(m.get("wait_ready_begin")),
        "room_limit": _int(m.get("room_limit"), 10),
    }


def _ticket_state_str(m: dict) -> int:
    if not isinstance(m, dict):
        return 1
    return _int(m.get("state"), 1)


def _advance_room_locked(st, s: dict, now: int, res: dict) -> bool:
    m = s.get("match")
    if not isinstance(m, dict) or _int(m.get("state")) != 3:
        return False
    if isinstance(s.get("battle"), dict) and not s["battle"].get("finished"):
        return False
    cyc = cycle_for(now, st.data)
    changed = False
    if cyc["stage"] != 1 or not in_match_window(now, cyc):
        s["match"] = None
        res["pushes"].append(("notify_brawl_war_match_info",
                              _match_info_payload(_int(m.get("mode"), 2), 1,
                                                  create_time=now,
                                                  room_limit=_int(m.get("room_limit"), 10))))
        res["dirty"] = True
        return True
    tickets = m.get("tickets") or []
    for tk in tickets:
        if tk.get("npc") and not tk.get("ready") and now >= _int(tk.get("ready_at")):
            tk["ready"] = True
            changed = True
    ready_cnt = sum(1 for tk in tickets if tk.get("ready"))
    self_tk = next((tk for tk in tickets if not tk.get("npc")), None)
    me_ready = bool(self_tk and self_tk.get("ready"))
    if changed:
        res["pushes"].append(("notify_brawl_war_room_info", _room_info_payload(m)))
        res["pushes"].append(("notify_brawl_war_match_info",
                              _match_info_payload(_int(m.get("mode"), 2), 3,
                                                  no_ready=len(tickets) - ready_cnt,
                                                  create_time=_int(m.get("create_time")),
                                                  room_limit=_int(m.get("room_limit"), 10))))
        res["dirty"] = True
    if ready_cnt == len(tickets) and tickets:
        _start_battle_locked(st, s, now, res)
        return True
    timeout = _int(m.get("wait_ready_begin")) + max(1, _int(_cfg().get("ready_time"), 30))
    if now >= timeout:
        if me_ready:
            for tk in tickets:
                tk["ready"] = True
            res["pushes"].append(("notify_brawl_war_room_info", _room_info_payload(m)))
            res["dirty"] = True
            _start_battle_locked(st, s, now, res)
            return True
        mode = _int(m.get("mode"), 2)
        rl = _int(m.get("room_limit"), 10)
        s["match"] = None
        res["pushes"].append(("notify_brawl_war_match_info",
                              _match_info_payload(mode, 1, create_time=now, room_limit=rl)))
        res["dirty"] = True
        try:
            st.audit("brawl_war_room_expired", category="event",
                     detail={"room_id": m.get("room_id"), "mode": mode})
        except Exception:  # noqa: BLE001
            pass
        return True
    return changed


def _start_battle_locked(st, s: dict, now: int, res: dict) -> None:
    m = s.get("match") or {}
    cfg = _cfg()
    b = _new_battle(st, s, m, now)
    s["battle"] = b
    s["match"] = None
    s["fight_num"] = _int(s.get("fight_num")) + 1
    res["pushes"].append(("notify_brawl_war_enter_battlefield", _enter_payload(b)))
    res["pushes"].append(("notify_brawl_war_battlefield_map_init_info", {
        "objs": _all_mapobjs(b), "marchs": []}))
    res["pushes"].append(("notify_brawl_war_wall_init", {
        "burn_data": _burn_data(b["wall"]),
        "wound": _int(b["wall"]["wound"]),
        "fix_cd": 0, "burn_down_flag": False,
    }))
    res["pushes"].append(("notify_brawl_war_hospital_init",
                          {"wound_soldiers": []}))
    res["pushes"].append(("notify_brawl_war_player_init", {
        "state": 1, "chat_room_id": _int(b["chat_room_id"]),
        "battle_cd_ts": _int(b["endtime"]),
    }))
    res["pushes"].append(("notify_brawl_war_match_info",
                          _match_info_payload(_int(b["mode"]), 1,
                                              create_time=now,
                                              room_limit=_int(cfg.get("people_num"), 10))))
    res["dirty"] = True
    try:
        st.audit("brawl_war_enter_battlefield", category="event",
                 after={"match_serial": b["match_serial"],
                        "starttime": b["starttime"], "endtime": b["endtime"],
                        "fight_num": s["fight_num"]},
                 detail={"room_id": m.get("room_id"), "mode": b["mode"],
                         "npc_count": 9})
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# handler plumbing
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok()


def _gate(srv, now: int) -> str:
    data = srv.state.data
    if not _natural(data):
        return "legacy"
    if not eligible(data, now):
        return "not_ready"
    return "ok"


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    now = _now()
    gate = _gate(srv, now)
    if gate == "legacy":
        return _legacy(name, srv, conn, req)
    if gate == "not_ready":
        return ok(code=_err("err_brawl_war_act_stage_err"))
    res = _blank_res()
    with st.lock:
        s, cyc, changed = _ensure_state_locked(st, now)
        mutated = bool(changed)
        _advance_room_locked(st, s, now, res)
        _advance_battle_locked(st, s, now, res)
        if res.get("dirty"):
            mutated = True
        resp, m2 = fn(st, s, cyc, now, req or {}, res)
        mutated = mutated or bool(m2) or bool(res.get("dirty"))
        pend = _take_pending(s)
        if pend:
            res["pushes"].extend(pend)
            mutated = True
        if mutated or res["pushes"] or res.get("res_add") or res.get("bag_add"):
            st.save()
    _emit(srv, conn, res)
    return resp


# ---------------------------------------------------------------------------
# matchmaking handlers
# ---------------------------------------------------------------------------

@features.handler("req_brawl_war_match_request")
def h_match_request(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        cfg = _cfg()
        data = st.data
        if _furnace_lv(data) < _int(cfg.get("level"), 25) \
                and not event_force.enabled(data):
            return ok(code=_err("err_brawl_war_match_level_not_enough")), False
        if hero_gen(data, now) < HERO_GEN_MIN:
            return ok(code=_err("err_brawl_war_match_level_not_enough")), False
        if cyc["stage"] != 1:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        if not in_match_window(now, cyc):
            return ok(code=_err("err_brawl_war_not_in_match_hour")), False
        if isinstance(s.get("battle"), dict) and not s["battle"].get("finished"):
            return ok(code=_err("err_brawl_war_in_battlefield")), False
        m = s.get("match")
        if isinstance(m, dict) and _int(m.get("state")) == 3:
            return ok(code=_err("err_brawl_war_match_state_not_none")), False
        if _int(s.get("fight_num")) >= _int(cfg.get("battle_num"), 10):
            return ok(code=_err("err_brawl_war_battle_more_than_limit")), False
        mode = _int(req.get("mode"), 0)
        if mode not in (1, 2):
            return ok(code=_err("err_brawl_war_match_mode_error")), False
        self_uid = _uid(data)
        room_serial = _int(s.get("next_room_serial"), 1) or 1
        s["next_room_serial"] = room_serial + 1
        room_limit = max(1, _int(cfg.get("people_num"), 10))
        ready_time = max(1, _int(cfg.get("ready_time"), 30))
        rid = "bw-%s-%s" % (s.get("serial_no"), room_serial)
        tickets = [{"uid": self_uid, "ready": False, "npc": False,
                    "ready_at": 0}]
        used = {self_uid}
        for i in range(room_limit - 1):
            h = hashlib.sha256(("brawl:room:%s:%s:%s" % (
                s.get("serial_no"), room_serial, i)).encode()).digest()
            uid = 8300000 + (int.from_bytes(h[:3], "big") % 900000)
            while uid in used:
                uid += 1
            used.add(uid)
            rng = _rng("ready", s.get("serial_no"), room_serial, i)
            ready_at = now + 2 + rng.randrange(max(1, ready_time - 4))
            tickets.append({"uid": uid, "ready": False, "npc": True,
                            "ready_at": int(ready_at)})
        s["match"] = {
            "state": 3, "mode": mode, "room_id": rid,
            "room_serial": room_serial, "create_time": int(now),
            "wait_ready_begin": int(now), "room_limit": room_limit,
            "tickets": tickets,
        }
        m = s["match"]
        res["pushes"].append(("notify_brawl_war_match_info",
                              _match_info_payload(mode, 3, no_ready=len(tickets),
                                                  create_time=now,
                                                  room_limit=room_limit)))
        res["pushes"].append(("notify_brawl_war_room_info", _room_info_payload(m)))
        try:
            st.audit("brawl_war_match_request", category="event",
                     after={"room_id": rid, "mode": mode, "tickets": len(tickets)},
                     detail={"room_serial": room_serial, "room_limit": room_limit})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_match_request", req, fn)


@features.handler("req_brawl_war_match_ready")
def h_match_ready(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        m = s.get("match")
        if not isinstance(m, dict) or _int(m.get("state")) != 3:
            return ok(code=_err("err_brawl_war_match_state_not_in_the_room")), False
        tk = next((t for t in (m.get("tickets") or []) if not t.get("npc")), None)
        if tk is None:
            return ok(code=_err("err_brawl_war_ticket_not_found")), False
        if tk.get("ready"):
            return ok(code=_err("err_brawl_war_ticket_already_ready")), False
        tk["ready"] = True
        res["pushes"].append(("notify_brawl_war_room_info", _room_info_payload(m)))
        _advance_room_locked(st, s, now, res)
        try:
            st.audit("brawl_war_match_ready", category="event",
                     detail={"room_id": m.get("room_id"), "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_match_ready", req, fn)


@features.handler("req_brawl_war_match_cancel")
def h_match_cancel(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if isinstance(s.get("battle"), dict) and not s["battle"].get("finished"):
            return ok(code=_err("err_brawl_war_in_battlefield")), False
        m = s.get("match")
        if not isinstance(m, dict) or _int(m.get("state")) != 3:
            return ok(code=_err("err_brawl_war_match_state_is_none")), False
        s["match"] = None
        res["pushes"].append(("notify_brawl_war_match_info",
                              _match_info_payload(_int(m.get("mode"), 2), 1,
                                                  create_time=now,
                                                  room_limit=_int(m.get("room_limit"), 10))))
        try:
            st.audit("brawl_war_match_cancel", category="event",
                     detail={"room_id": m.get("room_id"), "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_match_cancel", req, fn)


# ---------------------------------------------------------------------------
# battlefield info
# ---------------------------------------------------------------------------

@features.handler("req_brawl_war_enter_battlefield")
def h_enter_battlefield(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_no_battlefield_id")), False
        out = {"code": 0}
        out.update(_enter_payload(b))
        return out, False
    return _run(srv, conn, "req_brawl_war_enter_battlefield", req, fn)


@features.handler("req_brawl_war_battlefield_map_info")
def h_battlefield_map_info(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_no_battlefield_id")), False
        res["pushes"].append(("notify_brawl_war_battlefield_map_init_info", {
            "objs": _all_mapobjs(b),
            "marchs": [_march_proto(m) for m in b["marches"].values()],
        }))
        return ok(), False
    return _run(srv, conn, "req_brawl_war_battlefield_map_info", req, fn)


@features.handler("req_brawl_war_move_city")
def h_move_city(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        point = req.get("point") or {}
        x, y = _int(point.get("x"), -1), _int(point.get("y"), -1)
        if not _point_clear(b, x, y):
            return ok(code=_err("err_brawl_war_can_not_move_city")), False
        mf = b["move_city_free"]
        times = max(1, _int(_cfg().get("move_times"), 1))
        if _int(mf.get("count")) < times and now >= _int(mf.get("next_calc_ts")):
            mf["count"] = times
            mf["next_calc_ts"] = now + max(1, _int(_cfg().get("move_recovery_time"), 30))
            res["pushes"].append(("notify_brawl_war_move_city_free", {
                "count": _int(mf["count"]), "next_calc_ts": _int(mf["next_calc_ts"])}))
        if _int(mf.get("count")) <= 0:
            return ok(code=_err("err_brawl_war_move_city_item_not_enough")), False
        selfc = _self_city(b)
        old_x, old_y = _int(selfc["x"]), _int(selfc["y"])
        selfc["x"], selfc["y"] = int(x), int(y)
        mf["count"] = _int(mf["count"]) - 1
        if _int(mf.get("next_calc_ts")) <= now:
            mf["next_calc_ts"] = now + max(1, _int(_cfg().get("move_recovery_time"), 30))
        res["pushes"].append(("notify_brawl_war_move_city_free", {
            "count": _int(mf["count"]), "next_calc_ts": _int(mf["next_calc_ts"])}))
        res["pushes"].append(("notify_brawl_war_mapobj_del", {
            "point": {"x": old_x, "y": old_y}, "type": 1}))
        res["pushes"].append(("notify_brawl_war_mapobj_add",
                              {"obj": _city_obj(b, selfc)}))
        res["pushes"].append(("notify_brawl_war_battlefield_city_update", {
            "point": {"x": int(x), "y": int(y)}, "be_atk": False,
            "burn_down": False}))
        try:
            st.audit("brawl_war_move_city", category="event",
                     before={"x": old_x, "y": old_y},
                     after={"x": int(x), "y": int(y),
                            "move_city_free": _int(mf["count"])},
                     detail={"match_serial": b["match_serial"], "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return ok(point={"x": int(x), "y": int(y)}, move_num=_int(mf["count"])), True
    return _run(srv, conn, "req_brawl_war_move_city", req, fn)


# ---------------------------------------------------------------------------
# marches
# ---------------------------------------------------------------------------

@features.handler("req_brawl_war_march")
def h_march(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        if now < _int(b["battle_start"]):
            return ok(code=_err("err_brawl_war_battle_preparing")), False
        if now >= _int(b["endtime"]):
            return ok(code=_err("err_brawl_war_battlefield_closed")), False
        selfc = _self_city(b)
        if now < _int(selfc.get("ice_until")):
            return ok(code=_err("err_brawl_war_airdrop_in_ice")), False
        mtype = _int(req.get("type"))
        ep = req.get("endpoint") or {}
        ex, ey = _int(ep.get("x"), -1), _int(ep.get("y"), -1)
        self_uid = b["self_uid"]
        kind, target_id, target_uid, target_type = "", "", 0, 0
        extra: dict = {}
        if mtype in (1401, 1402):
            bl = _building_at(b, ex, ey)
            if bl is None:
                return ok(code=_err("err_brawl_war_building_id_error")), False
            if mtype == 1401 and _int(bl.get("uid")) == self_uid and _int(bl.get("state")) in (4, 5):
                return ok(code=3503), False
            kind, target_id, target_type = "building", str(_int(bl["id"])), _int(bl["type"])
            if mtype == 1401:
                extra["brawl_war_atk_building"] = {"targetid": _int(bl["id"])}
            else:
                extra["brawl_war_recon_building"] = {
                    "targetid": _int(bl["id"]), "target_aid": 0, "target_side": 0}
        elif mtype in (1403, 1404):
            r = _res_at(b, ex, ey)
            if r is None:
                return ok(code=_err("err_brawl_war_not_found_resource")), False
            kind, target_id, target_type = "resource", str(_int(r["id"])), 605
            key = ("brawl_war_collect_resource" if mtype == 1403
                   else "brawl_war_recon_resource")
            extra[key] = {"refresh_id": 1, "target": _int(r["id"]),
                          "target_aid": 0, "target_side": 0}
        elif mtype in (1405, 25):
            a = _airdrop_at(b, ex, ey)
            if a is None:
                return ok(code=_err("err_brawl_war_airdrop_target_empty")), False
            for mm in b["marches"].values():
                if _int(mm.get("owner")) == self_uid and not mm.get("_npc") \
                        and _int(mm.get("type")) in (1405, 25):
                    return ok(code=3503), False
            kind, target_id, target_type = "airdrop", str(_int(a["id"])), 606
        elif mtype in (2, 100, 1):
            tc = _city_at(b, ex, ey)
            if tc is None or _int(tc["uid"]) == self_uid:
                return ok(code=_err("err_brawl_war_not_found_player")), False
            if now < _int(tc.get("hide_until")):
                return ok(code=_err("err_brawl_war_airdrop_target_hide")), False
            target_uid = _int(tc["uid"])
            target_type = 1
            if mtype == 1:
                kind, target_id = "city_recon", str(target_uid)
                extra["recon_city"] = {"target": target_uid, "target_aid": 0,
                                       "target_side": 0}
            else:
                kind, target_id = "city", str(target_uid)
                extra["atk_city"] = {"target": target_uid, "target_aid": 0,
                                     "target_side": 0}
        else:
            return ok(code=3503), False
        active_self = [mm for mm in b["marches"].values()
                       if _int(mm.get("owner")) == self_uid and not mm.get("_npc")]
        if len(active_self) >= MAX_MARCHES_SELF:
            return ok(code=3503), False
        cfg = _cfg()
        speed = 4.0 * (1.0 + _int(cfg.get("march_speed_extra_percent"), 4) / 100.0)
        travel = _travel_time(selfc["x"], selfc["y"], ex, ey, speed)
        squad_list, squad_cnt, sid = _squad_from_req(req, st.data)
        mid = _int(s.get("next_march_id"), 6000001) or 6000001
        s["next_march_id"] = mid + 1
        m = {
            "id": mid, "owner": self_uid,
            "startpoint": {"x": _int(selfc["x"]), "y": _int(selfc["y"])},
            "endpoint": {"x": int(ex), "y": int(ey)},
            "move_startpoint": {"x": float(selfc["x"]), "y": float(selfc["y"])},
            "move_endpoint": {"x": float(ex), "y": float(ey)},
            "starttime": int(now), "endtime": int(now + travel),
            "move_split_segment": [], "state": 2, "type": int(mtype),
            "squad_list": squad_list, "formationid": 1,
            "target_type": int(target_type), "aid": 0, "battletime": 0,
            "kid": 1, "world_kid": 1,
            "_npc": False, "_target_kind": kind, "_target_id": target_id,
            "_target_uid": target_uid, "_evt": int(now + travel),
            "_travel": travel, "_picked": False, "_squad_cnt": squad_cnt,
            "_sid": sid,
        }
        m.update(extra)
        b["marches"][str(mid)] = m
        proto = _march_proto(m)
        res["pushes"].append(("notify_brawl_war_march_add", {"march": proto}))
        try:
            st.audit("brawl_war_march_start", category="event",
                     after={"march_id": mid, "type": int(mtype),
                            "endpoint": {"x": int(ex), "y": int(ey)},
                            "endtime": int(now + travel), "squad": squad_cnt},
                     detail={"kind": kind, "target_id": target_id,
                             "match_serial": b["match_serial"]})
        except Exception:  # noqa: BLE001
            pass
        return ok(march_info=proto), True
    return _run(srv, conn, "req_brawl_war_march", req, fn)


def _self_march(b: dict, mid: int) -> dict | None:
    m = (b.get("marches") or {}).get(str(int(mid)))
    if isinstance(m, dict) and not m.get("_npc") and _int(m.get("owner")) == b["self_uid"]:
        return m
    for mm in (b.get("marches") or {}).values():
        if isinstance(mm, dict) and _int(mm.get("id")) == int(mid) \
                and not mm.get("_npc") and _int(mm.get("owner")) == b["self_uid"]:
            return mm
    return None


@features.handler("req_brawl_war_march_speedup")
def h_march_speedup(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        mid = _int(req.get("id"))
        m = _self_march(b, mid)
        if m is None:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        remaining = max(0, _int(m.get("_evt")) - now)
        if remaining <= 0:
            return ok(endtime=_int(m.get("_evt"), now)), False
        itemid = _int(req.get("itemid"))
        use_diamond = bool(req.get("use_diamond"))
        used = None
        if itemid > 0:
            meta = (config().get("speedup_items") or {}).get(str(itemid)) or {}
            secs = _int(meta.get("seconds"))
            if secs <= 0:
                return ok(code=_err("err_brawl_war_act_stage_err")), False
            if st.item_count(itemid) < 1:
                return ok(code=_err("err_brawl_war_march_speedup_item_not_enough")), False
            st.add_item(itemid, -1)
            res.setdefault("bag_del", []).append({"id": itemid, "count": 1})
            used = "item"
            m["_evt"] = max(now, _int(m["_evt"]) - secs)
            m["endtime"] = _int(m["_evt"])
        elif use_diamond:
            cost = max(1, int((remaining + 59) // 60))
            if not st.spend(101, cost):
                return ok(code=51), False
            try:
                st.note_resource_reason(101, "brawl_war_march_speedup")
            except Exception:  # noqa: BLE001
                pass
            res.setdefault("res_del", []).append({"id": 101, "count": cost})
            used = "diamond"
            m["_evt"] = now
            m["endtime"] = now
        else:
            return ok(code=3503), False
        res["pushes"].append(_march_update_push(m))
        if _int(m["_evt"]) <= now:
            _process_battle_locked(st, s, b, now, res)
        try:
            st.audit("brawl_war_march_speedup", category="event",
                     before={"march_id": mid, "remaining": remaining},
                     after={"endtime": _int(m.get("_evt")), "used": used},
                     detail={"itemid": itemid, "use_diamond": use_diamond})
        except Exception:  # noqa: BLE001
            pass
        return ok(endtime=_int(m.get("_evt"), now)), True
    return _run(srv, conn, "req_brawl_war_march_speedup", req, fn)


def _recall_march_locked(st, b: dict, m: dict, now: int, res: dict) -> None:
    if _int(m.get("state")) == 3:
        _settle_collect_locked(st, b, m, now, res, finish=False)
        if _int(m.get("state")) == 4:
            res["pushes"].append(_march_update_push(m))
            return
        col = m.get("_collect") or {}
        r = _res_by_id(b, _int(col.get("rid"))) if col else None
        if r is not None and _int(r.get("collect_march")) == _int(m["id"]):
            r["collect_march"] = 0
            r["collect_owner"] = 0
        m["_collect"] = None
    selfc = _self_city(b)
    ep = m.get("endpoint") or {"x": selfc["x"], "y": selfc["y"]}
    speed = 4.0 * (1.0 + _int(_cfg().get("march_speed_extra_percent"), 4) / 100.0)
    m["state"] = 4
    m["_phase"] = "returning"
    back = max(2, _travel_time(ep.get("x", selfc["x"]), ep.get("y", selfc["y"]),
                               selfc["x"], selfc["y"], speed))
    m["_evt"] = int(now + back)
    m["endtime"] = int(now + back)
    m["starttime"] = int(now)
    res["pushes"].append(_march_update_push(m))


@features.handler("req_brawl_war_march_recall")
def h_march_recall(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        m = _self_march(b, _int(req.get("id")))
        if m is None:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        _recall_march_locked(st, b, m, now, res)
        try:
            st.audit("brawl_war_march_recall", category="event",
                     detail={"march_id": _int(m["id"]), "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_march_recall", req, fn)


@features.handler("req_brawl_war_march_off_work")
def h_march_off_work(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        m = _self_march(b, _int(req.get("id")))
        if m is None or _int(m.get("state")) != 3:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        _recall_march_locked(st, b, m, now, res)
        try:
            st.audit("brawl_war_march_off_work", category="event",
                     detail={"march_id": _int(m["id"]), "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_march_off_work", req, fn)


def _march_detail(b: dict, mid: int, owner: int = 0) -> dict | None:
    m = (b.get("marches") or {}).get(str(int(mid)))
    if not isinstance(m, dict):
        for mm in (b.get("marches") or {}).values():
            if isinstance(mm, dict) and _int(mm.get("id")) == int(mid):
                if owner and _int(mm.get("owner")) != int(owner):
                    continue
                m = mm
                break
    if not isinstance(m, dict):
        return None
    uid = _int(m.get("owner"))
    city = _city(b, uid)
    squad = m.get("squad_list") or {}
    soldier_map = []
    for srec in squad.get("soldier") or []:
        soldier_map.append({"id": _int(srec.get("id")),
                            "count": _int(srec.get("count"))})
    if not soldier_map and m.get("_npc"):
        h = hashlib.sha256(("brawl:detail:%s:%s" % (b["match_serial"], uid)).encode()).digest()
        cnt = 800 + int.from_bytes(h[:2], "big") % 4000
        soldier_map = [{"id": 10900 + (h[2] % 3), "count": cnt}]
    if not soldier_map:
        soldier_map = [{"id": 10100, "count": 1000}]
    total = sum(_int(x.get("count")) for x in soldier_map)
    power = _int((city or {}).get("power"), _player_power({}))
    return {
        "owner": uid, "id": _int(m["id"]),
        "hero_map": [], "soldier_map": soldier_map,
        "state": _int(m.get("state"), 2), "endtime": _int(m.get("endtime")),
        "starttime": _int(m.get("starttime")),
        "nickName": str((city or {}).get("nick") or "Chief"), "abbr": "",
        "aid": 0, "persons_max": 1, "power": power,
        "troop_limit": max(total, 1000), "mass_soldier_max_num": total,
    }


@features.handler("req_brawl_war_march_detail")
def h_march_detail(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        d = _march_detail(b, _int(req.get("id")), _int(req.get("owner")))
        if d is None:
            return ok(code=_err("err_brawl_war_req_timeout")), False
        return ok(detail=d), False
    return _run(srv, conn, "req_brawl_war_march_detail", req, fn)


@features.handler("req_brawl_war_detail_4_player_situation")
def h_detail_4_player_situation(srv, conn, req):
    def run(req):
        def fn(st, s, cyc, now, req, res):
            b = s.get("battle")
            if not isinstance(b, dict) or b.get("finished"):
                return ok(code=_err("err_brawl_war_not_on_battlefield")), False
            d = _march_detail(b, _int(req.get("id")), _int(req.get("owner")))
            if d is None:
                return ok(code=_err("err_brawl_war_req_timeout")), False
            return ok(detail=d, buff_map=[]), False
        return _run(srv, conn, "req_brawl_war_detail_4_player_situation", req, fn)
    return run(req)


@features.handler("req_brawl_war_exit_battlefield")
def h_exit_battlefield(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_already_exit_battlefield")), False
        _finish_battle_locked(st, s, b, now, res, reason="exit")
        return ok(state=0), True
    return _run(srv, conn, "req_brawl_war_exit_battlefield", req, fn)


@features.handler("req_brawl_war_del_watch")
def h_del_watch(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        return ok(), False
    return _run(srv, conn, "req_brawl_war_del_watch", req, fn)


# ---------------------------------------------------------------------------
# wall
# ---------------------------------------------------------------------------

@features.handler("req_brawl_war_wall_outfire")
def h_wall_outfire(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        w = b["wall"]
        if _int(w.get("burn_end")) <= now:
            return ok(wound=_int(w["wound"])), False
        cost = max(1, _int(_cfg().get("outfire_cost"), 100))
        if not st.spend(101, cost):
            return ok(code=51), False
        try:
            st.note_resource_reason(101, "brawl_war_wall_outfire")
        except Exception:  # noqa: BLE001
            pass
        res.setdefault("res_del", []).append({"id": 101, "count": cost})
        w["burn_start"] = 0
        w["burn_end"] = 0
        w["burn_speed"] = 0
        w["burn_type"] = 0
        w["last_accrue"] = now
        res["pushes"].append(("notify_brawl_war_wall_update", {
            "burn_data": _burn_data(w), "wound": _int(w["wound"])}))
        try:
            st.audit("brawl_war_wall_outfire", category="event",
                     after={"wound": _int(w["wound"])},
                     detail={"cost_diamonds": cost})
        except Exception:  # noqa: BLE001
            pass
        return ok(wound=_int(w["wound"])), True
    return _run(srv, conn, "req_brawl_war_wall_outfire", req, fn)


@features.handler("req_brawl_war_wall_fix_defense")
def h_wall_fix_defense(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        w = b["wall"]
        if now < _int(w.get("fix_cd")):
            return ok(code=_err("err_wall_fix_defense_on_cd")), False
        cfg = _cfg()
        add = max(1, _int(cfg.get("fix_value"), 240))
        w["wound"] = min(_int(w["wound_max"]), _int(w["wound"]) + add)
        w["fix_cd"] = now + max(1, _int(cfg.get("fix_time"), 600))
        res["pushes"].append(("notify_brawl_war_wall_update", {
            "burn_data": _burn_data(w), "wound": _int(w["wound"])}))
        try:
            st.audit("brawl_war_wall_fix_defense", category="event",
                     after={"wound": _int(w["wound"]), "fix_cd": _int(w["fix_cd"])},
                     detail={"added": add})
        except Exception:  # noqa: BLE001
            pass
        return ok(wound=_int(w["wound"]), fix_cd=_int(w["fix_cd"]),
                  burn_data=_burn_data(w)), True
    return _run(srv, conn, "req_brawl_war_wall_fix_defense", req, fn)


# ---------------------------------------------------------------------------
# airdrop items / resource info / expressions
# ---------------------------------------------------------------------------

def _item_conf(itype: int) -> dict | None:
    items = config().get("airdrop_item") or []
    if 1 <= itype <= len(items):
        return items[itype - 1]
    return None


@features.handler("req_brawl_war_use_airdrop_item")
def h_use_airdrop_item(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        if now < _int(b["battle_start"]):
            return ok(code=_err("err_brawl_war_battle_preparing")), False
        if now >= _int(b["endtime"]):
            return ok(code=_err("err_brawl_war_battlefield_closed")), False
        itype = _int(req.get("type"))
        row = _item_conf(itype)
        if row is None:
            return ok(code=_err("err_brawl_war_airdrop_item_type_err")), False
        inv = b.setdefault("airdrop_inv", {})
        key = str(itype)
        if _int(inv.get(key)) <= 0:
            return ok(code=_err("err_brawl_war_airdrop_not_enough")), False
        point = req.get("point") or {}
        x, y = _int(point.get("x"), -1), _int(point.get("y"), -1)
        selfc = _self_city(b)
        self_uid = b["self_uid"]
        effect = list(row.get("item_effect") or [])
        cool_ts = 0
        target_desc = {}
        if itype == 1:  # FireworkBullet: enemy city or enemy controlled building
            tc = _city_at(b, x, y)
            if tc is not None:
                if _int(tc["uid"]) == self_uid:
                    return ok(code=_err("err_brawl_war_airdrop_bomb_owner_self")), False
                if now < _int(tc.get("hide_until")):
                    return ok(code=_err("err_brawl_war_airdrop_in_hide")), False
                _burn_city_locked(tc, b, now, self_uid)
                res["pushes"].append(("notify_brawl_war_mapobj_update", {
                    "point": {"x": _int(tc["x"]), "y": _int(tc["y"])},
                    "type": 1, "change": _city_obj(b, tc), "del": {}}))
                target_desc = {"kind": "city", "uid": _int(tc["uid"])}
            else:
                bl = _building_at(b, x, y)
                if bl is None or _int(bl.get("uid")) <= 0:
                    return ok(code=_err("err_brawl_war_airdrop_target_err")), False
                if _int(bl.get("uid")) == self_uid:
                    return ok(code=_err("err_brawl_war_airdrop_bomb_owner_self")), False
                dur = max(1, min(_int(effect[0], 30000), max(1, _int(b["endtime"]) - now)))
                bl["bomb_state"] = _sp_state(
                    now + dur, self_uid,
                    _int(b.get("next_res_id"), 1), now, _int(bl.get("uid")))
                res["pushes"].append(("notify_brawl_war_mapobj_update", {
                    "point": {"x": _int(bl["x"]), "y": _int(bl["y"])},
                    "type": _int(bl["type"]), "change": _building_obj(b, bl),
                    "del": {}}))
                target_desc = {"kind": "building", "id": _int(bl["id"]),
                               "duration_hint": int(dur)}
        elif itype == 2:  # FrozenBullet: enemy city
            cool_cfg = max(0, _int(row.get("cool_time"), 20))
            g_cool = _int((b.get("airdrop_cool_ts") or {}).get("2"))
            if g_cool > now:
                return ok(code=_err("err_brawl_war_airdrop_ice_cool_time"),
                          cool_ts=g_cool), False
            tc = _city_at(b, x, y)
            if tc is None or _int(tc["uid"]) == self_uid:
                return ok(code=_err("err_brawl_war_airdrop_target_type_err")), False
            if now < _int(tc.get("hide_until")):
                return ok(code=_err("err_brawl_war_airdrop_target_hide")), False
            if now < _int(tc.get("ice_until")):
                return ok(code=_err("err_brawl_war_airdrop_in_ice")), False
            if now < _int(tc.get("ice_cool_until")):
                return ok(code=_err("err_brawl_war_airdrop_ice_cool_time"),
                          cool_ts=_int(tc["ice_cool_until"])), False
            freeze = max(1, _int(effect[0], 10))
            tc["ice_until"] = now + freeze
            tc["ice_start"] = now
            tc["ice_idx"] = _int(tc.get("ice_idx")) + 1
            tc["ice_cool_until"] = now + freeze + cool_cfg
            res["pushes"].append(("notify_brawl_war_mapobj_update", {
                "point": {"x": _int(tc["x"]), "y": _int(tc["y"])},
                "type": 1, "change": _city_obj(b, tc), "del": {}}))
            b.setdefault("airdrop_cool_ts", {})["2"] = now + cool_cfg
            cool_ts = now + cool_cfg
            target_desc = {"kind": "city", "uid": _int(tc["uid"]), "freeze": freeze}
        elif itype == 3:  # FirstAidKit: own city (or own building)
            tc = _city_at(b, x, y)
            bl = _building_at(b, x, y) if tc is None else None
            own_ok = (tc is not None and _int(tc["uid"]) == self_uid) or \
                     (bl is not None and _int(bl.get("uid")) == self_uid)
            if not own_ok:
                return ok(code=_err("err_brawl_war_airdrop_target_type_err")), False
            h = b["hospital"]
            wmap = h.setdefault("wound", {})
            total = sum(_int(v) for v in wmap.values() if _int(v) > 0)
            if total <= 0:
                return ok(code=_err("err_brawl_war_airdrop_heal_not_wound")), False
            pct = _int(effect[0], 30) if effect else 30
            cap = _int(effect[1], 500000) if len(effect) > 1 else 500000
            heal_n = max(1, min(total, (total * pct) // 100, cap))
            left = heal_n
            changed = []
            for sid in sorted(wmap, key=lambda v: int(v)):
                if left <= 0:
                    break
                cur = _int(wmap.get(sid))
                if cur <= 0:
                    continue
                take = min(cur, left)
                wmap[sid] = cur - take
                left -= take
                changed.append({"k": int(sid), "v": _int(wmap[sid])})
            res["pushes"].append(("notify_brawl_war_hospital_wound_soldiers", {
                "wound_soldiers": changed}))
            target_desc = {"kind": "self_heal", "healed": int(heal_n)}
        else:  # SmokeBomb: own city -> hidden
            tc = _city_at(b, x, y)
            if tc is None or _int(tc["uid"]) != self_uid:
                return ok(code=_err("err_brawl_war_airdrop_target_type_err")), False
            hide = max(1, _int(effect[0] if effect else 20, 20))
            tc["hide_until"] = now + hide
            tc["hide_start"] = now
            tc["hide_idx"] = _int(tc.get("hide_idx")) + 1
            res["pushes"].append(("notify_brawl_war_mapobj_update", {
                "point": {"x": _int(tc["x"]), "y": _int(tc["y"])},
                "type": 1, "change": _city_obj(b, tc), "del": {}}))
            target_desc = {"kind": "self_hide", "seconds": int(hide)}
        inv[key] = _int(inv.get(key)) - 1
        b["items_used"] = _int(b.get("items_used")) + 1
        s["season"]["items_used"] = _int(s["season"].get("items_used")) + 1
        s["career"]["items_used"] = _int(s["career"].get("items_used")) + 1
        # airdrop score rule: point_resource type 5 (200 per use)
        pts = 0
        for pr in config().get("point_resource") or []:
            if _int(pr.get("type")) == 5:
                param = pr.get("param") or [1]
                pts = _int(pr.get("points")) * max(1, _int(param[0], 1))
                break
        if pts <= 0:
            pts = 200
        _add_score(b, self_uid, "airdrop", pts, now)
        res["pushes"].append(("notify_brawl_war_airdrop_item_update", {
            "item_type": itype, "count": _int(inv.get(key)),
            "airdrop_free_ts_map": _free_ts_map(b), "is_pickup": False}))
        res["pushes"].append(("notify_brawl_war_score_update", {
            "score": _self_total(b)}))
        _push_progress_updates_locked(s, res)
        try:
            st.audit("brawl_war_use_airdrop_item", category="event",
                     before={"count": _int(inv.get(key)) + 1},
                     after={"count": _int(inv.get(key)), "airdrop_score": _int(_score_row(b, self_uid).get("airdrop"))},
                     detail={"type": itype, "point": {"x": x, "y": y},
                             "target": target_desc, "items_used": b["items_used"],
                             "match_serial": b["match_serial"]})
        except Exception:  # noqa: BLE001
            pass
        return ok(cool_ts=int(cool_ts)), True
    return _run(srv, conn, "req_brawl_war_use_airdrop_item", req, fn)


@features.handler("req_brawl_war_resource_info")
def h_resource_info(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        point = req.get("point") or {}
        r = _res_at(b, _int(point.get("x"), -1), _int(point.get("y"), -1))
        if r is None:
            return ok(code=_err("err_brawl_war_not_found_resource")), False
        begin, finish = 0, 0
        m = (b.get("marches") or {}).get(str(_int(r.get("collect_march"))))
        if isinstance(m, dict) and _int(m.get("state")) == 3:
            col = m.get("_collect") or {}
            begin = _int(col.get("start"))
            finish = _int(m.get("_evt"))
        return ok(res_count=_int(r.get("res_count")), collect_begin_time=begin,
                  collect_finish_time=finish), False
    return _run(srv, conn, "req_brawl_war_resource_info", req, fn)


@features.handler("req_brawl_war_score_rank")
def h_score_rank(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(rank_data=[]), False
        return ok(rank_data=_rank_cells(b)), False
    return _run(srv, conn, "req_brawl_war_score_rank", req, fn)


@features.handler("req_brawl_war_building_send_map_expression")
def h_building_expression(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        point = req.get("point") or {}
        bl = _building_at(b, _int(point.get("x"), -1), _int(point.get("y"), -1))
        if bl is None:
            return ok(code=_err("err_brawl_war_building_id_error")), False
        expr = int(req.get("expression_id") or 0)
        bl["expression"] = {"uid": b["self_uid"], "expression_id": expr, "ts": now}
        res["pushes"].append(("notify_brawl_war_mapobj_update", {
            "point": {"x": _int(bl["x"]), "y": _int(bl["y"])},
            "type": _int(bl["type"]), "change": _building_obj(b, bl), "del": {}}))
        try:
            st.audit("brawl_war_building_expression", category="event",
                     detail={"building": bl["id"], "expression_id": expr})
        except Exception:  # noqa: BLE001
            pass
        return ok(send_time=int(now)), True
    return _run(srv, conn, "req_brawl_war_building_send_map_expression", req, fn)


@features.handler("req_brawl_war_march_send_map_expression")
def h_march_expression(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        m = _self_march(b, _int(req.get("id")))
        if m is None:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        expr = int(req.get("expression_id") or 0)
        res["pushes"].append(("notify_brawl_war_march_update", {
            "id": _int(m["id"]), "owner": _int(m["owner"]), "type": _int(m.get("type")),
            "change": {}, "del": {},
            "preset_expression": {"id": expr, "time": int(now),
                                  "target_pos": m.get("endpoint") or {"x": 0, "y": 0},
                                  "target_mapobj_type": _int(m.get("target_type"))},
        }))
        try:
            st.audit("brawl_war_march_expression", category="event",
                     detail={"march_id": _int(m["id"]), "expression_id": expr})
        except Exception:  # noqa: BLE001
            pass
        return ok(send_time=int(now)), True
    return _run(srv, conn, "req_brawl_war_march_send_map_expression", req, fn)


@features.handler("req_brawl_war_mvp_like")
def h_mvp_like(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        lr = s.get("last_result")
        if not isinstance(lr, dict) or not lr.get("mvps"):
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        mtype = _int(req.get("mvp_type"))
        mvp = next((m for m in lr["mvps"] if _int(m.get("type")) == mtype), None)
        if mvp is None:
            return ok(code=_err("err_brawl_war_like_not_mvp_player")), False
        if _int(mvp.get("uid")) == b_self_uid(st):
            return ok(code=_err("err_brawl_war_like_self")), False
        likes = s.setdefault("last_likes", [])
        if mtype in likes:
            return ok(code=_err("err_brawl_war_like_single_limit")), False
        likes.append(mtype)
        try:
            st.audit("brawl_war_mvp_like", category="event",
                     detail={"mvp_type": mtype, "uid": _int(mvp.get("uid")),
                             "enter_ts": lr.get("enter_ts")})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_mvp_like", req, fn)


def b_self_uid(st) -> int:
    return _uid(st.data)


# ---------------------------------------------------------------------------
# tasks / achievements / records
# ---------------------------------------------------------------------------

@features.handler("req_brawl_war_get_task_reward")
def h_get_task_reward(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        tid = _int(req.get("task_id"))
        rid = _int(req.get("id"))
        if rid and rid != ACTIVITY_ID:
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        row = (config().get("tasks") or {}).get(str(tid))
        if not row or not _task_visible(row):
            return ok(code=_err("err_brawl_war_not_achievement_obj")), False
        if str(tid) in (s.get("task_claimed") or {}):
            return ok(code=3503), False
        prog = _task_progress(s, str(tid))
        if prog < _int(row.get("num")):
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        s.setdefault("task_claimed", {})[str(tid)] = True
        s.get("_sent_prog", {}).pop("t:%s" % tid, None)
        out = _grant_locked(st, s, row.get("reward"), "brawl_war_task_reward", res)
        try:
            st.audit("brawl_war_task_reward", category="event",
                     after={"task_id": tid, "reward": out},
                     detail={"progress": prog, "cycle_start": s["cycle_start"]})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_get_task_reward", req, fn)


@features.handler("req_brawl_war_get_achievement_reward")
def h_get_achievement_reward(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        aid = _int(req.get("id"))
        row = (config().get("achievements") or {}).get(str(aid))
        if not row:
            return ok(code=_err("err_brawl_war_not_achievement_obj")), False
        claimed = s.setdefault("ach_claimed", {})
        if str(aid) in claimed:
            return ok(code=3503), False
        heads = {v[0]: root for root, v in _ach_head(s).items()}
        if heads.get(str(aid)) is None:
            return ok(code=3503), False
        raw = _ach_raw(s, row)
        if raw < _int(row.get("num")):
            return ok(code=_err("err_brawl_war_act_stage_err")), False
        claimed[str(aid)] = True
        s.get("_sent_prog", {}).pop("a:%s" % aid, None)
        out = _grant_locked(st, s, row.get("reward"), "brawl_war_achievement_reward", res)
        # notify next chain head progress
        head_after = _ach_head(s)
        root = heads.get(str(aid))
        if root in head_after:
            nxt_id, nxt_prog = head_after[root]
            res["pushes"].append(("notify_brawl_war_achievement_update", {
                "quest": {"id": int(nxt_id), "progress": int(nxt_prog)}}))
            s.setdefault("_sent_prog", {})["a:%s" % nxt_id] = int(nxt_prog)
        try:
            st.audit("brawl_war_achievement_reward", category="event",
                     after={"achievement_id": aid, "reward": out},
                     detail={"raw_progress": raw})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_brawl_war_get_achievement_reward", req, fn)


@features.handler("req_brawl_war_player_record")
def h_player_record(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        index = max(1, _int(req.get("index"), 1))
        recs = list(s.get("records") or [])
        page = recs[index - 1: index - 1 + ROOM_PAGE]
        tot = s.get("record_totals") or {}
        if not tot:
            cnt = len(recs)
            first = sum(1 for r in recs if _int(r.get("self_rank")) == 1)
            rsum = sum(_int(r.get("self_rank")) for r in recs)
            tot = {"count": cnt, "first": first, "rank_sum": rsum}
        return ok(total_count=_int(tot.get("count")), first_count=_int(tot.get("first")),
                  total_rank=_int(tot.get("rank_sum")), records=page), False
    return _run(srv, conn, "req_brawl_war_player_record", req, fn)


# ---------------------------------------------------------------------------
# hospital
# ---------------------------------------------------------------------------

def _treatment_time(sid: int) -> int:
    row = (config().get("soldiers") or {}).get(str(int(sid))) or {}
    return max(1, _int(row.get("treatment_time"), 6))


def _heal_total_time(pairs: list[tuple[int, int]]) -> int:
    factor = float(_int(_cfg().get("hospital_speed"), 10000)) / 10000.0
    if factor <= 0:
        factor = 1.0
    total = 0.0
    cnt_total = 0
    for sid, cnt in pairs:
        total += _treatment_time(sid) * cnt / factor
        cnt_total += cnt
    t = int(math.floor(total))
    if cnt_total > 0 and t < 1:
        t = 1
    return t


def _apply_wound_sub_locked(st, b: dict, pairs: list[tuple[int, int]]) -> list[dict]:
    h = b["hospital"]
    wmap = h.setdefault("wound", {})
    changed = []
    for sid, cnt in pairs:
        cur = _int(wmap.get(str(sid)))
        nv = max(0, cur - cnt)
        if nv > 0:
            wmap[str(sid)] = nv
        else:
            wmap.pop(str(sid), None)
        changed.append({"k": int(sid), "v": int(nv)})
    return changed


def _apply_wound_add_locked(b: dict, pairs: list[tuple[int, int]]) -> list[dict]:
    h = b["hospital"]
    wmap = h.setdefault("wound", {})
    changed = []
    for sid, cnt in pairs:
        key = str(int(sid))
        wmap[key] = _int(wmap.get(key)) + int(cnt)
        changed.append({"k": int(sid), "v": _int(wmap[key])})
    return changed


@features.handler("req_brawl_war_hospital_heal_soldier")
def h_hospital_heal_soldier(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        pairs = _pairs(req.get("soldiers"))
        if not pairs:
            return ok(code=3503), False
        h = b["hospital"]
        if isinstance(h.get("heal"), dict) and h["heal"].get("pairs"):
            return ok(code=3503), False
        wmap = h.setdefault("wound", {})
        for sid, cnt in pairs:
            if _int(wmap.get(str(sid))) < cnt:
                return ok(code=3503), False
        immediate = bool(req.get("immediate"))
        total_time = _heal_total_time(pairs)
        free_cnt = _int(h.get("free_heal_cnt"))
        cost = 0
        if immediate:
            if free_cnt > 0:
                h["free_heal_cnt"] = free_cnt - 1
            else:
                cost = max(1, int(math.ceil(total_time * TIME_CONVERT_PRICE)))
                if not st.spend(101, cost):
                    return ok(code=51), False
                try:
                    st.note_resource_reason(101, "brawl_war_hospital_heal_immediate")
                except Exception:  # noqa: BLE001
                    pass
                res.setdefault("res_del", []).append({"id": 101, "count": cost})
            changed = _apply_wound_sub_locked(st, b, pairs)
            res["pushes"].append(("notify_brawl_war_hospital_heal_finish", {
                "soldiers": [{"k": sid, "v": cnt} for sid, cnt in pairs]}))
            heal_data = None
        else:
            changed = _apply_wound_sub_locked(st, b, pairs)
            h["heal"] = {"pairs": [[int(sid), int(cnt)] for sid, cnt in pairs],
                         "finish_ts": int(now + total_time),
                         "total_time": int(total_time)}
            heal_data = _heal_data_proto(h["heal"])
            res["pushes"].append(("notify_brawl_war_hospital_heal_data_update", {
                "heal_data": heal_data}))
        try:
            st.audit("brawl_war_hospital_heal", category="event",
                     before={"wound": {str(k): v for k, v in wmap.items()}},
                     after={"wound": {str(k): v for k, v in wmap.items()},
                            "immediate": immediate, "total_time": total_time},
                     detail={"soldiers": [{"k": sid, "v": cnt} for sid, cnt in pairs],
                             "diamond_cost": cost,
                             "free_heal_cnt": _int(h.get("free_heal_cnt"))})
        except Exception:  # noqa: BLE001
            pass
        return ok(heal_data=heal_data, wound_soldiers=changed,
                  free_heal_cnt=_int(h.get("free_heal_cnt"))), True
    return _run(srv, conn, "req_brawl_war_hospital_heal_soldier", req, fn)


def _complete_heal_locked(st, b: dict, res: dict) -> None:
    h = b["hospital"]
    heal = h.get("heal")
    if not isinstance(heal, dict) or not heal.get("pairs"):
        h["heal"] = None
        return
    pairs = [[int(sid), int(cnt)] for sid, cnt in heal["pairs"]]
    h["heal"] = None
    res["pushes"].append(("notify_brawl_war_hospital_heal_finish", {
        "soldiers": [{"k": sid, "v": cnt} for sid, cnt in pairs]}))
    res["dirty"] = True


@features.handler("req_brawl_war_hospital_speed_up")
def h_hospital_speed_up(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        h = b["hospital"]
        heal = h.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return ok(code=3503), False
        remaining = max(0, _int(heal.get("finish_ts")) - now)
        if remaining <= 0:
            _complete_heal_locked(st, b, res)
            return ok(give_change=[]), True
        use_diamond = bool(req.get("use_diamond"))
        items = req.get("items") or []
        give_change: list[dict] = []
        used_desc = []
        if use_diamond:
            cost = max(1, int(math.ceil(remaining * TIME_CONVERT_PRICE)))
            if not st.spend(101, cost):
                return ok(code=51), False
            try:
                st.note_resource_reason(101, "brawl_war_hospital_speed_up")
            except Exception:  # noqa: BLE001
                pass
            res.setdefault("res_del", []).append({"id": 101, "count": cost})
            heal["finish_ts"] = now
            used_desc.append({"diamond": cost})
            _complete_heal_locked(st, b, res)
        else:
            clean = []
            for it in items:
                iid = _int((it or {}).get("id"))
                cnt = _int((it or {}).get("count"))
                if iid <= 0 or cnt <= 0:
                    continue
                meta = (config().get("speedup_items") or {}).get(str(iid)) or {}
                secs = _int(meta.get("seconds"))
                if secs <= 0:
                    return ok(code=3503), False
                if st.item_count(iid) < cnt:
                    return ok(code=51), False
                clean.append((iid, cnt, secs))
            if not clean:
                return ok(code=51), False
            total_secs = 0
            for iid, cnt, secs in clean:
                st.add_item(iid, -cnt)
                res.setdefault("bag_del", []).append({"id": iid, "count": cnt})
                total_secs += secs * cnt
                give_change.append({"k": iid, "v": st.item_count(iid)})
                used_desc.append({"item": iid, "count": cnt, "seconds": secs * cnt})
            heal["finish_ts"] = max(now, _int(heal.get("finish_ts")) - total_secs)
            if _int(heal["finish_ts"]) <= now:
                _complete_heal_locked(st, b, res)
            else:
                res["pushes"].append(("notify_brawl_war_hospital_heal_speed_up", {
                    "heal_data": _heal_data_proto(heal)}))
        try:
            st.audit("brawl_war_hospital_speed_up", category="event",
                     before={"remaining": remaining},
                     after={"finish_ts": _int((h.get("heal") or {}).get("finish_ts", now))},
                     detail={"use_diamond": use_diamond, "used": used_desc})
        except Exception:  # noqa: BLE001
            pass
        return ok(give_change=give_change), True
    return _run(srv, conn, "req_brawl_war_hospital_speed_up", req, fn)


@features.handler("req_brawl_war_hospital_cancel_heal")
def h_hospital_cancel_heal(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        b = s.get("battle")
        if not isinstance(b, dict) or b.get("finished"):
            return ok(code=_err("err_brawl_war_not_on_battlefield")), False
        h = b["hospital"]
        heal = h.get("heal")
        if not isinstance(heal, dict) or not heal.get("pairs"):
            return ok(code=3503), False
        pairs = [(int(a), int(c)) for a, c in heal["pairs"]]
        changed = _apply_wound_add_locked(b, pairs)
        h["heal"] = None
        res["pushes"].append(("notify_brawl_war_hospital_init", {
            "wound_soldiers": changed}))
        try:
            st.audit("brawl_war_hospital_cancel_heal", category="event",
                     after={"wound": changed},
                     detail={"soldiers": [{"k": sid, "v": cnt} for sid, cnt in pairs]})
        except Exception:  # noqa: BLE001
            pass
        return ok(items=[], wound_soldiers=changed), True
    return _run(srv, conn, "req_brawl_war_hospital_cancel_heal", req, fn)


# ---------------------------------------------------------------------------
# cheat endpoints (natural -> 3503, legacy delegated)
# ---------------------------------------------------------------------------

def _cheat(name, srv, conn, req):
    st = srv.state
    if not _natural(st.data):
        return _legacy(name, srv, conn, req)
    return ok(code=3503)


@features.handler("req_cheat_event_brawl_war_finish")
def h_cheat_finish(srv, conn, req):
    return _cheat("req_cheat_event_brawl_war_finish", srv, conn, req)


@features.handler("req_cheat_event_brawl_war_use_item")
def h_cheat_use_item(srv, conn, req):
    return _cheat("req_cheat_event_brawl_war_use_item", srv, conn, req)


@features.handler("req_cheat_finish_brawl_war_task")
def h_cheat_finish_task(srv, conn, req):
    return _cheat("req_cheat_finish_brawl_war_task", srv, conn, req)


@features.handler("req_cheat_create_brawl_warzone")
def h_cheat_create_warzone(srv, conn, req):
    return _cheat("req_cheat_create_brawl_warzone", srv, conn, req)


@features.handler("req_cheat_enter_brawl_warzone")
def h_cheat_enter_warzone(srv, conn, req):
    return _cheat("req_cheat_enter_brawl_warzone", srv, conn, req)


@features.handler("req_cheat_brawl_war_add_airdrop")
def h_cheat_add_airdrop(srv, conn, req):
    return _cheat("req_cheat_brawl_war_add_airdrop", srv, conn, req)


@features.handler("req_cheat_brawl_war_match_request")
def h_cheat_match_request(srv, conn, req):
    return _cheat("req_cheat_brawl_war_match_request", srv, conn, req)


@features.handler("req_cheat_brawl_war_mail")
def h_cheat_mail(srv, conn, req):
    return _cheat("req_cheat_brawl_war_mail", srv, conn, req)


@features.handler("req_cheat_set_brawl_match_gen")
def h_cheat_set_gen(srv, conn, req):
    return _cheat("req_cheat_set_brawl_match_gen", srv, conn, req)


@features.handler("req_cheat_brawl_war_set_people_num")
def h_cheat_set_people(srv, conn, req):
    return _cheat("req_cheat_brawl_war_set_people_num", srv, conn, req)


# ---------------------------------------------------------------------------
# init push / tick
# ---------------------------------------------------------------------------

def _init_payload(s: dict | None, data: dict, cyc: dict, now: int) -> dict:
    s = s if isinstance(s, dict) else _new_state(cyc, now)
    act = {
        "id": ACTIVITY_ID,
        "stage_start_list": [int(x) for x in cyc["stage_ts"]],
        "fight_num": _int(s.get("fight_num")),
    }
    return {
        "act_info": act,
        "task_info": {"quests": _task_quests(s), "finishs": _task_finishs(s)},
        "achievement_info": {"quests": _ach_quests(s),
                             "finishs": _ach_finishs(s)},
    }


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init pushes while the natural account is eligible
    (Furnace >= 25 and Hero Generation >= 3) and the weekly event is in its
    Fight or Show stage."""
    data = state.data if hasattr(state, "data") else state
    if not eligible(data, now):
        return []
    now = _now() if now is None else int(now)
    cyc = cycle_for(now, data)
    if cyc["stage"] not in (1, 2):
        return []
    existing = data.get("brawl_war")
    s = None
    if isinstance(existing, dict) and _int(existing.get("cycle_start")) == _int(cyc["cycle_start"]):
        s = existing
    elif isinstance(existing, dict):
        # read-only preview of the new cycle keeps career/achievements/records
        s = _new_state(cyc, now, prev=existing)
    init = _init_payload(s, data, cyc, now)
    b = (s or {}).get("battle") if isinstance(s, dict) else None
    in_battle = isinstance(b, dict) and not b.get("finished")
    pinit = {
        "state": 1 if in_battle else 0,
        "chat_room_id": _int((b or {}).get("chat_room_id")) if in_battle else 0,
        "battle_cd_ts": _int((b or {}).get("endtime")) if in_battle else 0,
    }
    return [("notify_brawl_war_init", init),
            ("notify_brawl_war_player_init", pinit)]


def tick(srv, conn, now: int | None = None) -> bool:
    """Room countdowns/readiness, battlefield simulation, airdrop free refills,
    hospital finish, cycle rollover and pending progress pushes.  Time uses
    _now() (tests patch _now)."""
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    cur = _now()
    existing = data.get("brawl_war")
    if not isinstance(existing, dict) and not eligible(data, cur):
        return False
    res = _blank_res()
    with st.lock:
        if not eligible(data, cur):
            # account lost eligibility (e.g. state rolled): just flush pending
            if isinstance(existing, dict):
                res["pushes"].extend(_take_pending(existing))
        else:
            s, cyc, changed = _ensure_state_locked(st, cur)
            mutated = bool(changed)
            if _advance_room_locked(st, s, cur, res):
                mutated = True
            _advance_battle_locked(st, s, cur, res)
            if res.get("dirty"):
                mutated = True
            pend = _take_pending(s)
            if pend:
                res["pushes"].extend(pend)
                mutated = True
            if mutated or res["pushes"] or res.get("res_add") or res.get("bag_add"):
                st.save()
    _emit(srv, conn, res)
    return bool(res["pushes"] or res.get("res_add") or res.get("bag_add")
                or res.get("dirty"))
