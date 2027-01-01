"""Alliance Mobilization (activity 2300001, activity_type 2300).

Config: tools/mobilization_config.json (gen_mobilization_config.py) from client
v1.35.46 Lua configs:
  * activity_prefab[2300001]: league_name_1, duration [518400, 86400]
    (6 active days Monday-Saturday UTC + 1 settlement day Sunday).
  * systemconfig.mobilization_conf: player_level 10, alliance_count 15,
    refresh_time 1800 (open board), buy_cost [0,50,50,50,200,200,200,1000,
    1000,1000] (up to 10 extra accepts/day), receive_count 9, optional_itemid
    510028 (Custom Mission Voucher), personal_position {count 2, refresh_time
    [120,300], cd_pay_cost [101,500]}, unlimited_goal 200, unlimited_reward
    [801211], activity_end_time 60, special_count 10, mobilization_milestone.
  * mobilization_grade (5 leagues; public_task_position 14/17/20; promote_rank,
    downgrade_rank, promote_alliance_score, downgrade_alliance_score).
  * mobilization_score_lv (27 thresholds 0..120000).
  * mobilization_task_config (9 rows; category 1 public, 2 personal_normal,
    3 personal_high; weak_range by player.week_count (server open week) and
    weak_1..weak_6 by server weekday Mon=1..Sat=6).
  * mobilization_task_detail (2310 rows) task types: 122 use item (200 item
    id / 250 item_type 3 hero shard, 6 expert sigil), 133 speedup minutes
    (250 category 1 build/use_type3, 2 research/use_type5, 3 training/
    use_type4, 5 treatment/use_type7, [] any), 135 payment score, 139 defeat
    monster, 150 Chief Gear score (EquipScoreUp), 151 Chief Charm score
    (GemScoreUp), 156 Polar Terror, 157 top-up pack, 158 trained troop power,
    166 world gather resources, 167 pet awakening points, 275 Fire Crystal
    Points (100081=10, 100082=150, 100083=5), 282 Chief Gear/Charm material
    points (203 item, unit, points triples).
  * mobilization_milestone (456 rows = 4 groups x 5 grades x 18..27 levels;
    received bitmask 1=alliance reward, 2=personal reward), personal_rank
    (30 rows) and alliance_rank (28 rows) rewards, gift_config (18
    real-money gifts), shop_config (store 3401 currency 630300).
  * error codes 8401..8426.

Schedule (ESTIMATED): weekly cycle Monday 00:00 UTC -> Sunday 00:00 UTC
active (6 days) -> Sunday settlement (activity stage 4) -> Monday end;
stage_ts = [monday, monday, monday+6d, monday+7d] (prediction collapsed;
official cadence is every 4 weeks, private server runs weekly).  Single
player accommodation (ESTIMATED): a real alliance with aid>0 joins
automatically even with fewer than 15 real members; alliance.score sums the
real members' scores (the player) and the 20-alliance league bracket is
filled with 19 deterministic NPC alliances (scores 800..6499) for rank,
promotion and demotion.

State data["mobilization"]:
  activity_id, cycle_start, serial_no, stage, settled, settled_ts,
  alliance {grade, grade_old, max_grade, score, is_join, positions,
            receive_list, group_id, rank},
  player {score, count, quest, received, positions, day_data, aid,
          buy_count, group_id, unlimited_reward_count, week_count, gifts,
          gift_group_id, score_reward_lst, finished_count, mat_acc},
  roll_seq, last_settlement, _pending, _day_seen.

Handlers: 16 request endpoints + 4 cheat endpoints (natural rejects cheats).
Legacy fixtures (no natural_start) delegate to features_more handlers.
Rewards are granted through experts._grant_pairs (resource ledger + backpack)
and every mutation is saved and audited.
"""
from __future__ import annotations

import bisect
import hashlib
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

ACTIVITY_ID = 2300001
ACTIVITY_TYPE = 2300
COIN_ITEM = 630300
OPTIONAL_ITEM = 510028
SHOP_ID = 3401
WORLD_KID = 1
BRACKET_SIZE = 20

REQ_NAMES = (
    "req_mobilization_get_quest", "req_mobilization_get_personal_quest",
    "req_mobilization_give_up_quest", "req_mobilization_get_quest_reward",
    "req_mobilization_refresh_personal_quest", "req_mobilization_refresh_quest",
    "req_mobilization_get_milestone_reward", "req_mobilization_buy_count",
    "req_mobilization_alliance_rank_list", "req_mobilization_player_rank_list",
    "req_mobilization_open_info", "req_mobilization_batch_get_milestone",
    "req_mobilization_refresh_personal_quest_immediately",
    "req_mobilization_get_unlimited_reward", "req_mobilization_pick_personal_quest",
    "req_mobilization_get_score_reward",
    "req_cheat_mobilization_next_stage", "req_cheat_mobilization_add_score",
    "req_cheat_mobilization_set_grade", "req_cheat_mobilization_refresh_quest",
)

_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "mobilization_config.json"
        _CFG = __import__("json").loads(p.read_text("utf-8"))
    return _CFG


def _conf() -> dict:
    return config().get("conf") or {}


def _err(name: str) -> int:
    return int((config().get("errors") or {}).get(name) or 3503)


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


def _uid(data: dict) -> int:
    return _int(data.get("uid") or features.MOCK_UID)


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    if not isinstance(b, dict):
        b = (data.get("buildings") or {}).get(301)
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    if isinstance(a, dict) and _int(a.get("aid")) > 0:
        return a
    return None


def _alliance_aid(data: dict) -> int:
    a = _alliance(data)
    return _int(a.get("aid")) if a else 0


def server_day(data: dict, now: int | None = None) -> int:
    try:
        import unlock_module
        return int(unlock_module.server_day(data, now))
    except Exception:  # noqa: BLE001
        now = _now() if now is None else int(now)
        created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
        mid = created - (created % 86400)
        return max(1, (now - mid) // 86400 + 1)


def week_count(data: dict, now: int | None = None) -> int:
    return max(1, (server_day(data, now) - 1) // 7 + 1)


def _server_weekday(now: int) -> int:
    # Mon=1 .. Sat=6, Sun=7 (client TimeUtil.GetWeek)
    return time.gmtime(int(now)).tm_wday + 1


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def cycle_for(now: int | None = None, data: dict | None = None) -> dict:
    """Weekly Monday 00:00 UTC cycle; stage 3 activiting Mon-Sat, stage 4
    settlement Sunday (ts[4] = next Monday 00:00)."""
    now = _now() if now is None else int(now)
    if data is not None and event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        return {
            "id": ACTIVITY_ID, "serial_no": 1, "cycle_start": int(start),
            "cycle_end": int(end), "stage_ts": [int(start), int(start), int(end), int(end)],
            "stage": 3, "stage_count": 2,
        }
    day = now - (now % 86400)
    wd = time.gmtime(now).tm_wday  # Mon=0 .. Sun=6
    monday = day - wd * 86400
    ts = [monday, monday, monday + 6 * 86400, monday + 7 * 86400]
    stage = 3 if now < ts[2] else (4 if now < ts[3] else 1)
    return {
        "id": ACTIVITY_ID, "serial_no": int(monday // (7 * 86400)),
        "cycle_start": int(monday), "cycle_end": int(ts[3]),
        "stage_ts": ts, "stage": int(stage), "stage_count": 2,
    }


def activity_payload(cyc: dict) -> dict:
    return {"id": ACTIVITY_ID, "stage_ts": [int(x) for x in cyc["stage_ts"]]}


def natural_unlocked(data: dict) -> bool:
    if not _natural(data):
        return False
    if event_force.enabled(data):
        return True
    if _furnace_lv(data) < _int(_conf().get("player_level"), 10):
        return False
    return _alliance(data) is not None


def _alliance_has_self(data: dict) -> bool:
    """True when data.alliance is a real alliance roster containing the
    player (alliance_core create/join always adds the self member entry)."""
    a = _alliance(data)
    if not a:
        return False
    members = a.get("members")
    if not isinstance(members, list) or not members:
        return False
    uid = _uid(data)
    for m in members:
        if isinstance(m, dict) and _int(m.get("uid")) == uid:
            return True
    return False


def store_open(data: dict, now: int | None = None) -> bool:
    if not natural_unlocked(data):
        return False
    cyc = cycle_for(now, data)
    return cyc["stage"] in (3, 4)


# ---------------------------------------------------------------------------
# config helpers
# ---------------------------------------------------------------------------

def _grade_row(grade: int) -> dict:
    gs = config().get("grades") or []
    idx = max(1, min(len(gs), int(grade))) - 1
    return gs[idx] if gs else {
        "grade": 1, "public_task_position": 14, "promote_rank": 3,
        "downgrade_rank": 3, "promote_alliance_score": 7000,
        "downgrade_alliance_score": 0, "score_leve_max": 18,
    }


def _task(tid: int) -> dict:
    return (config().get("tasks") or {}).get(str(int(tid))) or {}


def _is_same_task(a: int, b: int) -> bool:
    if not a or not b:
        return False
    if int(a) == int(b):
        return True
    x, y = _task(a), _task(b)
    if not x or not y:
        return False
    return (x.get("type") == y.get("type") and x.get("num") == y.get("num")
            and x.get("score") == y.get("score")
            and list(x.get("condition") or []) == list(y.get("condition") or []))


def _score_lv(score: int) -> int:
    lv = config().get("score_lv") or []
    i = bisect.bisect_right(lv, int(score))
    return max(1, min(len(lv), i))


def _task_group(s: dict, category: int, now: int) -> int | None:
    wc = _int((s.get("player") or {}).get("week_count"), 1)
    wd = _server_weekday(now)
    weekday = wd if 1 <= wd <= 6 else 1
    for row in config().get("task_config") or []:
        if _int(row.get("category")) != int(category):
            continue
        wr = row.get("weak_range") or [19]
        lo = _int(wr[0]) if wr else 1
        hi = _int(wr[1]) if len(wr) > 1 else 9999999
        if lo <= wc <= hi:
            g = _int((row.get("weak") or {}).get(str(weekday)))
            if g:
                return g
    return None


def _rng(*parts) -> random.Random:
    key = "|".join(str(p) for p in parts).encode("utf-8")
    seed = int.from_bytes(hashlib.sha256(key).digest()[:8], "big")
    return random.Random(seed)


def _task_eligible_public(t: dict, furnace: int, grade: int) -> bool:
    return (_int(t.get("pubw")) > 0 and _int(t.get("get")) <= furnace
            and _int(t.get("pubc")) <= grade and _int(t.get("num")) > 0)


def _task_eligible_personal_base(t: dict, furnace: int, grade: int) -> bool:
    return (_int(t.get("optional")) == 0 and _int(t.get("pubw")) == 0
            and _int(t.get("get")) <= furnace and _int(t.get("pers")) <= furnace
            and _int(t.get("pubc")) <= grade and _int(t.get("num")) > 0)


def _task_eligible_optional(t: dict, furnace: int, grade: int) -> bool:
    return (int(t.get("optional") or 0) == 1
            and _int(t.get("get")) <= furnace and _int(t.get("pers")) <= furnace
            and _int(t.get("pubc")) <= grade and _int(t.get("num")) > 0)


def _group_tasks(group: int) -> list[tuple[int, dict]]:
    out = []
    for tid, t in (config().get("tasks") or {}).items():
        if _int(t.get("group")) == int(group):
            out.append((int(tid), t))
    out.sort(key=lambda x: x[0])
    return out


def _weighted_pick(cands: list[tuple[int, dict]], rng: random.Random) -> int:
    total = sum(max(1, _int(t.get("pubw"), 1)) for _, t in cands)
    if total <= 0:
        return 0
    r = rng.randrange(total)
    acc = 0
    for tid, t in cands:
        acc += max(1, _int(t.get("pubw"), 1))
        if r < acc:
            return tid
    return cands[-1][0]


def _roll_public_task(data: dict, grade: int, furnace: int, rng: random.Random,
                      avoid: list[int] | None = None) -> int:
    group = _task_group({"player": {"week_count": week_count(data)}}, 1,
                        _now())
    if not group:
        group = 1
    cands = [(tid, t) for tid, t in _group_tasks(group)
             if _task_eligible_public(t, furnace, grade)]
    if not cands:
        return 0
    avoid = [x for x in (avoid or []) if x]
    pool = [(tid, t) for tid, t in cands
            if not any(_is_same_task(tid, a) for a in avoid)]
    if not pool:
        pool = cands
    return _weighted_pick(pool, rng)


def _roll_personal_task(data: dict, s: dict, pos: int, now: int,
                        rng: random.Random, furnace: int | None = None,
                        grade: int | None = None) -> dict:
    """Roll a personal position task. Returns {"id": tid, "is_pick": False}."""
    p = s["player"]
    furnace = _furnace_lv(data) if furnace is None else int(furnace)
    grade = _int(s["alliance"].get("grade"), 1) if grade is None else int(grade)
    finish_high = False
    dd = p.get("day_data") or {}
    if _int(dd.get("time")) > 0:
        if (int(now) // 86400) == (_int(dd.get("time")) // 86400):
            finish_high = bool(dd.get("finish_high"))
    # IsPersonalHigh: false when finish_high or the OTHER slot holds a 200%
    # task (client Helper.IsPersonalHigh).
    is_high = not finish_high
    if is_high:
        positions = p.get("positions") or []
        for i, other in enumerate(positions, 1):
            if i == pos or not isinstance(other, dict):
                continue
            tid = _int(other.get("id"))
            t = _task(tid) if tid else {}
            if _int(t.get("show")) >= 200:
                is_high = False
                break
    category = 3 if is_high else 2
    group = _task_group(s, category, now)
    if not group:
        group = _task_group(s, 2, now) or 24
    cands = [(tid, t) for tid, t in _group_tasks(group)
             if _task_eligible_personal_base(t, furnace, grade)]
    if not cands and category == 3:
        # fallback to normal group when high group has no eligible tasks
        g2 = _task_group(s, 2, now) or 24
        cands = [(tid, t) for tid, t in _group_tasks(g2)
                 if _task_eligible_personal_base(t, furnace, grade)]
    if not cands:
        return {"id": 0}
    other_ids = []
    for i, other in enumerate(p.get("positions") or [], 1):
        if i != pos and isinstance(other, dict) and _int(other.get("id")):
            other_ids.append(_int(other.get("id")))
    pool = [(tid, t) for tid, t in cands
            if not any(_is_same_task(tid, o) for o in other_ids)]
    if not pool:
        pool = cands
    tid = pool[rng.randrange(len(pool))][0]
    return {"id": int(tid)}


def _initial_personal_positions(data: dict, cyc: dict, now: int) -> list[dict]:
    """Deterministic read-only initial personal positions (2 slots)."""
    s = {
        "alliance": {"grade": 1},
        "player": {
            "week_count": week_count(data, now), "positions": [],
            "day_data": {"time": now, "finish_high": False},
        },
    }
    uid = _uid(data)
    pos_list = []
    for pos in range(1, _int((_conf().get("personal_position") or {}).get("count"), 2) + 1):
        rng = _rng("init", cyc["cycle_start"], uid, pos)
        row = _roll_personal_task(data, s, pos, now, rng)
        row.setdefault("is_pick", False)
        pos_list.append(row)
        s["player"]["positions"].append(dict(row))
    return pos_list


# ---------------------------------------------------------------------------
# state helpers / proto builders
# ---------------------------------------------------------------------------

def _state(data: dict) -> dict | None:
    s = data.get("mobilization")
    return s if isinstance(s, dict) else None


def _pos_proto(p: dict | None) -> dict:
    p = p or {}
    d = {"id": _int(p.get("id"))}
    if _int(p.get("time")) > 0:
        d["time"] = _int(p.get("time"))
    if p.get("is_pick"):
        d["is_pick"] = True
    return d


def _quest_proto(q: dict | None) -> dict:
    q = q or {}
    d = {"id": _int(q.get("id")), "progress": _int(q.get("progress")),
         "endtime": _int(q.get("endtime")), "starttime": _int(q.get("starttime"))}
    if _int(q.get("pos")) > 0:
        d["pos"] = _int(q.get("pos"))
    return d


def _day_proto(dd: dict | None) -> dict:
    dd = dd or {}
    fm = []
    for k, v in sorted((dd.get("finish_map") or {}).items(), key=lambda kv: _int(kv[0])):
        if _int(v) > 0:
            fm.append({"k": _int(k), "v": _int(v)})
    return {"count": _int(dd.get("count")), "time": _int(dd.get("time")),
            "finish_map": fm, "finish_high": bool(dd.get("finish_high"))}


def _alliance_proto(s: dict) -> dict:
    a = s.get("alliance") or {}
    return {"grade": _int(a.get("grade"), 1), "score": _int(a.get("score")),
            "is_join": bool(a.get("is_join")), "grade_old": _int(a.get("grade_old"), 1),
            "max_grade": max(1, _int(a.get("max_grade"), 1))}


def _player_proto(s: dict) -> dict:
    p = s.get("player") or {}
    out = {
        "score": _int(p.get("score")), "count": _int(p.get("count")),
        "received": [{"k": _int(k), "v": _int(v)}
                     for k, v in sorted((p.get("received") or {}).items(),
                                        key=lambda kv: _int(kv[0]))],
        "positions": [_pos_proto(x) for x in (p.get("positions") or [])],
        "day_data": _day_proto(p.get("day_data")),
        "aid": _int(p.get("aid")),
        "buy_count": _int(p.get("buy_count")),
        "group_id": _int(p.get("group_id"), 1),
        "unlimited_reward_count": _int(p.get("unlimited_reward_count")),
        "week_count": _int(p.get("week_count"), 1),
        "gifts": list(p.get("gifts") or []),
        "gift_group_id": _int(p.get("gift_group_id"), 1),
        "score_reward_lst": [_int(x) for x in (p.get("score_reward_lst") or [])],
    }
    q = p.get("quest")
    if isinstance(q, dict) and _int(q.get("id")) > 0:
        out["quest"] = _quest_proto(q)
    return out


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
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
    if res.get("res_del"):
        push(srv, conn, "notify_resource_update", {"type": "del", "data": res["res_del"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": res["bag_del"]})


def _new_state(data: dict, cyc: dict, now: int, grade: int = 1,
               prev: dict | None = None) -> dict:
    conf = _conf()
    grade = max(1, min(len(config().get("grades") or [1, 2, 3, 4, 5]), int(grade or 1)))
    furnace = _furnace_lv(data)
    ppos_count = _int((conf.get("personal_position") or {}).get("count"), 2)
    s = {
        "activity_id": ACTIVITY_ID, "cycle_start": int(cyc["cycle_start"]),
        "serial_no": int(cyc["serial_no"]), "stage": int(cyc["stage"]),
        "settled": False, "settled_ts": 0, "roll_seq": 0,
        "alliance": {
            "grade": grade, "grade_old": grade,
            "max_grade": max(grade, _int((prev or {}).get("alliance", {}).get("max_grade"), 1)
                             if isinstance(prev, dict) else 1),
            "score": 0, "is_join": True, "positions": [], "receive_list": [],
            "group_id": 1, "rank": BRACKET_SIZE,
        },
        "player": {
            "score": 0, "count": 0, "quest": None, "received": {},
            "positions": [], "day_data": {"count": 0, "time": int(now),
                                           "finish_map": {}, "finish_high": False},
            "aid": _alliance_aid(data), "buy_count": 0, "group_id": 1,
            "unlimited_reward_count": 0, "week_count": week_count(data, now),
            "gifts": [], "gift_group_id": 1, "score_reward_lst": [],
            "finished_count": 0, "mat_acc": {},
        },
        "_pending": [], "_day_seen": int(now) // 86400,
    }
    rng = _rng("board", cyc["cycle_start"], _alliance_aid(data), grade, _uid(data))
    npos = _int(_grade_row(grade).get("public_task_position"), 14)
    used = []
    for _ in range(npos):
        tid = _roll_public_task(data, grade, furnace, rng, avoid=used)
        if tid:
            used.append(tid)
        s["alliance"]["positions"].append({"id": int(tid)})
    for pos in range(1, ppos_count + 1):
        rngp = _rng("init", cyc["cycle_start"], _uid(data), pos)
        row = _roll_personal_task(data, s, pos, now, rngp)
        row.setdefault("is_pick", False)
        s["player"]["positions"].append(row)
    # initial bracket rank
    s["alliance"]["rank"] = _bracket_rank(s["serial_no"], grade,
                                          _alliance_aid(data), 0)
    return s


def _npc_bracket(serial_no: int, grade: int) -> list[dict]:
    out = []
    n = BRACKET_SIZE - 1
    for i in range(n):
        h = int.from_bytes(hashlib.sha256(
            ("mobilization:%s:%s:%s" % (serial_no, grade, i)).encode()).digest()[:4], "big")
        out.append({"aid": 900001 + i, "score": 800 + (h % 5700),
                    "time": 0, "npc": True})
    return out


def _bracket(serial_no: int, grade: int, own_aid: int, own_score: int) -> tuple[list[dict], int]:
    rows = _npc_bracket(serial_no, grade)
    rows.append({"aid": int(own_aid), "score": int(own_score), "time": 0, "own": True})
    rows.sort(key=lambda r: (-int(r["score"]), int(r["aid"])))
    rank = BRACKET_SIZE
    for i, r in enumerate(rows, 1):
        if r.get("own"):
            rank = i
            break
    return rows, rank


def _bracket_rank(serial_no: int, grade: int, own_aid: int, own_score: int) -> int:
    return _bracket(serial_no, grade, own_aid, own_score)[1]


def _personal_rows(state: dict | None, data: dict) -> list[dict]:
    """Real alliance member entries for the personal ranking."""
    aid = _alliance_aid(data)
    conf = _conf()
    receive = _int(conf.get("receive_count"), 9)
    uid = _uid(data)
    out = []
    p = (state or {}).get("player") or {}
    a = _alliance(data) or {}
    members = [m for m in (a.get("members") or []) if isinstance(m, dict)]
    if not members:
        members = [{"uid": uid}]
    seen = set()
    for m in members:
        muid = _int(m.get("uid"))
        if not muid or muid in seen:
            continue
        seen.add(muid)
        if muid == uid:
            score = _int(p.get("score"))
            buy = _int(p.get("buy_count"))
            used = _int(p.get("count"))
            rem = max(0, receive + buy - used)
            fin = _int(p.get("finished_count"))
        else:
            score, rem, fin = 0, receive, 0
        out.append({"key": muid, "value": [score, rem, fin]})
    out.sort(key=lambda r: (-r["value"][0], r["key"]))
    return out


def _personal_rank_of(state: dict | None, data: dict, uid: int) -> int:
    rows = _personal_rows(state, data)
    for i, r in enumerate(rows, 1):
        if _int(r["key"]) == int(uid):
            return i
    return len(rows) or 1


def _eff_grade(s: dict) -> int:
    a = s.get("alliance") or {}
    if _int(s.get("stage")) == 4 and s.get("settled"):
        return _int(a.get("grade_old"), a.get("grade", 1))
    return _int(a.get("grade"), 1)


def _alliance_rank_list(s: dict) -> list[dict]:
    a = s.get("alliance") or {}
    rows, _rank = _bracket(s.get("serial_no", 0), _eff_grade(s),
                           _alliance_aid_for_state(s), _int(a.get("score")))
    return [{"key": _int(r["aid"]), "value": [_int(r["score"]), _int(r.get("time"))]}
            for r in rows]


def _alliance_aid_for_state(s: dict) -> int:
    return _int((s.get("player") or {}).get("aid")) or 10001


def _grant(st, pairs: list, reason: str) -> tuple[list, list, list]:
    clean = []
    agg = {}
    order = []
    raw = list(pairs or [])
    # config reward lists are flat [item, count, item, count, ...]; proto
    # reward fields are [[item, count], ...]
    if raw and all(isinstance(x, (int, float)) for x in raw):
        raw = [[raw[i], raw[i + 1]] for i in range(0, len(raw) - 1, 2)]
    for p in raw:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            iid, cnt = _int(p[0]), _int(p[1])
        elif isinstance(p, dict):
            iid, cnt = _int(p.get("k", p.get("id"))), _int(p.get("v", p.get("count")))
        else:
            continue
        if iid > 0 and cnt > 0:
            if iid not in agg:
                order.append(iid)
                agg[iid] = 0
            agg[iid] += cnt
    for iid in order:
        clean.append([iid, agg[iid]])
    if not clean:
        return [], [], []
    return experts._grant_pairs(st, clean, reason)


def _pairs_flat(pairs: list) -> list[dict]:
    out = []
    for p in pairs or []:
        if isinstance(p, dict):
            out.append({"k": _int(p.get("k", p.get("id"))),
                        "v": _int(p.get("v", p.get("count")))})
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            out.append({"k": _int(p[0]), "v": _int(p[1])})
    return out


def _record_grant(res: dict, out, res_add, bag_add) -> None:
    res.setdefault("res_add", []).extend(res_add or [])
    res.setdefault("bag_add", []).extend(bag_add or [])


# ---------------------------------------------------------------------------
# sync / tick / settlement
# ---------------------------------------------------------------------------

def _settle_locked(st, s: dict, now: int, res: dict) -> bool:
    """Settlement at Sunday 00:00: grant personal + alliance rank rewards,
    promote/demote league, set grade_old for the display phase."""
    if s.get("settled"):
        return False
    a = s.get("alliance") or {}
    p = s.get("player") or {}
    old_grade = max(1, _int(a.get("grade"), 1))
    score = _int(a.get("score"))
    s["alliance"]["rank"] = _bracket_rank(s.get("serial_no", 0), old_grade,
                                          _int(p.get("aid")) or 1, score)
    rank = _int(s["alliance"]["rank"])
    prank = _personal_rank_of(s, st.data, _uid(st.data))
    slv = _score_lv(score)
    # personal rank reward
    personal_reward: list = []
    for row in (config().get("personal_rank") or {}).get(str(old_grade)) or []:
        if _int(row.get("level_type")) != 1:
            continue
        if _int(row.get("rank")) < prank:
            continue
        if _int(row.get("alliance_score_level")) > slv:
            continue
        if _int(row.get("personal_score")) > _int(p.get("score")):
            continue
        personal_reward = [int(x) for x in (row.get("reward") or [])]
        break
    # alliance rank reward
    alliance_reward: list = []
    for row in (config().get("alliance_rank") or {}).get(str(old_grade)) or []:
        if _int(row.get("max_rank")) <= rank <= _int(row.get("min_rank")) \
                and _int(row.get("alliance_score_level")) <= slv:
            alliance_reward = [int(x) for x in (row.get("reward") or [])]
            break
    # league promotion / demotion
    gcfg = _grade_row(old_grade)
    ngrades = len(config().get("grades") or [1, 2, 3, 4, 5])
    promote = (old_grade < ngrades and rank <= _int(gcfg.get("promote_rank"), 3)
               and score >= _int(gcfg.get("promote_alliance_score"), 7000))
    dg_rank = _int(gcfg.get("downgrade_rank"), 0)
    dg_score = _int(gcfg.get("downgrade_alliance_score"), 0)
    demote = (old_grade > 1 and (
        (dg_rank > 0 and rank > BRACKET_SIZE - dg_rank)
        or (dg_score > 0 and score <= dg_score)))
    new_grade = old_grade + 1 if promote else (old_grade - 1 if demote else old_grade)
    new_grade = max(1, min(ngrades, new_grade))

    pairs = personal_reward + alliance_reward
    out, res_add, bag_add = _grant(st, pairs, "mobilization_settlement")
    _record_grant(res, out, res_add, bag_add)
    s["alliance"]["grade_old"] = old_grade
    s["alliance"]["grade"] = new_grade
    s["alliance"]["max_grade"] = max(_int(s["alliance"].get("max_grade"), 1), new_grade)
    s["settled"] = True
    s["settled_ts"] = int(now)
    s["last_settlement"] = {
        "cycle_start": _int(s.get("cycle_start")), "ts": int(now),
        "grade_old": old_grade, "grade": new_grade,
        "score": score, "rank": rank, "personal_rank": prank,
        "score_level": slv, "promote": bool(promote), "demote": bool(demote),
        "personal_reward": personal_reward, "alliance_reward": alliance_reward,
        "reward": [{"k": k, "v": v} for k, v in out],
    }
    st.audit("mobilization_settlement", category="mobilization",
             before={"grade": old_grade, "score": score},
             after={"grade": new_grade, "settled": True},
             detail={"rank": rank, "personal_rank": prank,
                     "personal_reward": personal_reward,
                     "alliance_reward": alliance_reward,
                     "promote": promote, "demote": demote})
    _queue(s, "notify_mobilization_activity_update", {"activity": activity_payload(cycle_for(now, st.data))})
    _queue(s, "notify_mobilization_alliance_init", {"alliance": _alliance_proto(s)})
    _queue(s, "notify_mobilization_score_update", {
        "score": score, "rank": rank, "uid": _uid(st.data)})
    return True


def _refresh_overdue_locked(st, s: dict, now: int, res: dict) -> bool:
    changed = False
    data = st.data
    furnace = _furnace_lv(data)
    a = s["alliance"]
    grade = _int(a.get("grade"), 1)
    for idx, pos in enumerate(a.get("positions") or []):
        if isinstance(pos, dict) and _int(pos.get("time")) > 0 and _int(pos.get("time")) <= now:
            s["roll_seq"] = _int(s.get("roll_seq")) + 1
            rng = _rng("public", s.get("cycle_start"), idx + 1, s["roll_seq"])
            used = [_int(x.get("id")) for j, x in enumerate(a["positions"])
                    if j != idx and isinstance(x, dict)]
            tid = _roll_public_task(data, grade, furnace, rng, avoid=used)
            pos["id"] = int(tid)
            pos.pop("time", None)
            res["pushes"].append(("notify_mobilization_position_update", {
                "pos": idx + 1, "position": _pos_proto(pos)}))
            changed = True
    p = s["player"]
    positions = p.get("positions") or []
    ppos_count = _int((_conf().get("personal_position") or {}).get("count"), 2)
    for idx in range(ppos_count):
        pos = positions[idx] if idx < len(positions) else None
        if not isinstance(pos, dict):
            continue
        if _int(pos.get("time")) > 0 and _int(pos.get("time")) <= now:
            s["roll_seq"] = _int(s.get("roll_seq")) + 1
            fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(idx + 1)))
            q = p.get("quest")
            occupied = isinstance(q, dict) and _int(q.get("pos")) == idx + 1 and _int(q.get("id")) > 0
            if fin >= len((_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]) or occupied:
                newp = {"id": 0}
            else:
                rng = _rng("personal", s.get("cycle_start"), idx + 1, s["roll_seq"])
                newp = _roll_personal_task(data, s, idx + 1, now, rng)
                newp.setdefault("is_pick", False)
            positions[idx] = newp
            res["pushes"].append(("notify_mobilization_personal_position_update", {
                "pos": idx + 1, "position": _pos_proto(newp)}))
            changed = True
    return changed


def _daily_reset_locked(st, s: dict, now: int, res: dict) -> bool:
    p = s["player"]
    dd = p.setdefault("day_data", {"count": 0, "time": int(now),
                                   "finish_map": {}, "finish_high": False})
    today = int(now) // 86400
    if _int(dd.get("time")) > 0 and _int(dd.get("time")) // 86400 == today:
        return False
    dd["count"] = 0
    dd["time"] = int(now)
    dd["finish_map"] = {}
    dd["finish_high"] = False
    # regenerate personal slots not occupied by an active personal quest
    data = st.data
    positions = p.get("positions") or []
    ppos_count = _int((_conf().get("personal_position") or {}).get("count"), 2)
    while len(positions) < ppos_count:
        positions.append({"id": 0})
    q = p.get("quest")
    for idx in range(ppos_count):
        occupied = isinstance(q, dict) and _int(q.get("pos")) == idx + 1 and _int(q.get("id")) > 0
        if occupied:
            continue
        s["roll_seq"] = _int(s.get("roll_seq")) + 1
        rng = _rng("daily", s.get("cycle_start"), today, idx + 1, s["roll_seq"])
        newp = _roll_personal_task(data, s, idx + 1, now, rng)
        newp.setdefault("is_pick", False)
        positions[idx] = newp
        res["pushes"].append(("notify_mobilization_personal_position_update", {
            "pos": idx + 1, "position": _pos_proto(newp)}))
    p["positions"] = positions
    s["_day_seen"] = today
    return True


def _sync_locked(st, cyc: dict, now: int, res: dict) -> dict:
    """Ensure state for the current cycle, settling old cycle if needed.
    Caller holds st.lock."""
    data = st.data
    prev = _state(data)
    s = prev if prev and _int(prev.get("cycle_start")) == _int(cyc["cycle_start"]) else None
    if s is None:
        grade = 1
        had_prev = bool(prev)
        if isinstance(prev, dict):
            old_cyc = cycle_for(_int(prev.get("cycle_start")) + 7 * 86400, st.data) if prev.get("cycle_start") else None
            # settle previous cycle if its settlement started before rollover
            old_start = _int(prev.get("cycle_start"))
            if old_start and now >= old_start + 6 * 86400 and not prev.get("settled"):
                tmp_cyc = cycle_for(old_start, st.data)
                tmp_cyc["stage_ts"] = [old_start, old_start, old_start + 6 * 86400,
                                       old_start + 7 * 86400]
                tmp_cyc["stage"] = 4
                _settle_locked(st, prev, now, res)
            grade = _int((prev.get("alliance") or {}).get("grade"), 1)
        s = _new_state(data, cyc, now, grade=grade, prev=prev)
        data["mobilization"] = s
        res["changed"] = True
        if had_prev:
            # live client crossing into new week needs full init
            res["pushes"].append(("notify_mobilization_activity_update",
                                  {"activity": activity_payload(cyc)}))
            res["pushes"].append(("notify_mobilization_init", {
                "activity": activity_payload(cyc),
                "alliance": _alliance_proto(s),
                "player": _player_proto(s),
            }))
    # keep alliance join / aid in sync for current cycle
    s.setdefault("alliance", {}).setdefault("positions", [])
    s.setdefault("player", {}).setdefault("positions", [])
    p = s["player"]
    if not _int(p.get("aid")):
        p["aid"] = _alliance_aid(data)
    s["stage"] = _int(cyc.get("stage"))
    if _int(cyc.get("stage")) == 4:
        if _settle_locked(st, s, now, res):
            res["changed"] = True
    else:
        s["alliance"]["rank"] = _bracket_rank(
            _int(s.get("serial_no")), _int(s["alliance"].get("grade"), 1),
            _int(p.get("aid")) or 1, _int(s["alliance"].get("score")))
    if _int(cyc.get("stage")) == 3:
        if _daily_reset_locked(st, s, now, res):
            res["changed"] = True
        if _refresh_overdue_locked(st, s, now, res):
            res["changed"] = True
    return s


def tick(srv, conn, now: int | None = None) -> bool:
    """Processes cycle rollover, Sunday settlement, daily reset, cooldown
    completion and pending progress pushes.  Time uses _now() (tests patch)."""
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    cur = _now()
    cyc = cycle_for(cur, data)
    if not natural_unlocked(data):
        # still flush pending if state exists (e.g. alliance left)
        res = {"changed": False, "pushes": [], "res_add": [], "bag_add": []}
        with st.lock:
            s = _state(data)
            if s:
                res["pushes"].extend(_take_pending(s))
        _emit(srv, conn, res)
        return False
    res = {"changed": False, "pushes": [], "res_add": [], "bag_add": []}
    with st.lock:
        s = _sync_locked(st, cyc, cur, res)
        res["pushes"].extend(_take_pending(s))
        if res.get("changed") or res["pushes"] or res["res_add"] or res["bag_add"]:
            st.save()
    _emit(srv, conn, res)
    return bool(res.get("changed") or res["pushes"] or res["res_add"] or res["bag_add"])


# ---------------------------------------------------------------------------
# init push (read-only)
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """notify_mobilization_init while the natural account is eligible
    (Furnace>=10 + real alliance) in an active/settlement stage.  Read-only:
    does not create state; initial personal positions are deterministic."""
    data = state.data if hasattr(state, "data") else state
    if (not natural_unlocked(data) or not _alliance_has_self(data)) \
            and not (event_force.enabled(data) and _natural(data)):
        return []
    now = _now() if now is None else int(now)
    cyc = cycle_for(now, data)
    if cyc["stage"] not in (3, 4):
        return []
    existing = _state(data)
    if isinstance(existing, dict) and _int(existing.get("cycle_start")) == _int(cyc["cycle_start"]):
        s = existing
    else:
        grade = _int(((existing or {}).get("alliance") or {}).get("grade"), 1) \
            if isinstance(existing, dict) else 1
        s = {
            "cycle_start": cyc["cycle_start"], "serial_no": cyc["serial_no"],
            "alliance": {"grade": grade, "grade_old": grade,
                         "max_grade": max(1, grade), "score": 0,
                         "is_join": True},
            "player": {
                "score": 0, "count": 0, "received": {}, "positions": [],
                "day_data": {"count": 0, "time": int(now), "finish_map": {},
                             "finish_high": False},
                "aid": _alliance_aid(data), "buy_count": 0, "group_id": 1,
                "unlimited_reward_count": 0, "week_count": week_count(data, now),
                "gifts": [], "gift_group_id": 1, "score_reward_lst": [],
                "finished_count": 0,
            },
        }
        ppos_count = _int((_conf().get("personal_position") or {}).get("count"), 2)
        for pos in range(1, ppos_count + 1):
            rngp = _rng("init", cyc["cycle_start"], _uid(data), pos)
            row = _roll_personal_task(data, s, pos, now, rngp)
            row.setdefault("is_pick", False)
            s["player"]["positions"].append(row)
    return [("notify_mobilization_init", {
        "activity": activity_payload(cyc),
        "alliance": _alliance_proto(s),
        "player": _player_proto(s),
    })]


# ---------------------------------------------------------------------------
# hooks (called by GameState / features_live / features_gameplay / pets)
# ---------------------------------------------------------------------------

def _active_quest_locked(st, now: int) -> tuple[dict | None, dict | None, dict | None]:
    data = st.data
    if not _natural(data):
        return None, None, None
    cyc = cycle_for(now, data)
    if cyc["stage"] != 3:
        return None, None, None
    s = _state(data)
    if not isinstance(s, dict) or _int(s.get("cycle_start")) != _int(cyc["cycle_start"]):
        return None, None, None
    q = (s.get("player") or {}).get("quest")
    if not isinstance(q, dict) or _int(q.get("id")) <= 0:
        return None, None, None
    t = _task(_int(q.get("id")))
    if not t or _int(q.get("progress")) >= _int(t.get("num")):
        return None, None, None
    return s, q, t


def _add_progress_locked(st, s: dict, q: dict, t: dict, delta: int,
                         now: int, reason: str) -> int:
    delta = int(delta or 0)
    if delta <= 0:
        return 0
    old = _int(q.get("progress"))
    new = min(_int(t.get("num")), old + delta)
    if new == old:
        return 0
    q["progress"] = new
    s["alliance"]["score"] = _int(s["alliance"].get("score")) + 0  # score added on claim
    _queue(s, "notify_mobilization_quest_update", {"quest": _quest_proto(q)})
    st.save()
    st.audit("mobilization_quest_progress", category="mobilization",
             before={"quest": _int(q.get("id")), "progress": old},
             after={"quest": _int(q.get("id")), "progress": new},
             detail={"delta": delta, "reason": reason, "num": _int(t.get("num"))})
    return new - old


def _task_matches_item(t: dict, item_id: int) -> str | None:
    typ = _int(t.get("type"))
    cond = t.get("condition") or []
    if typ == 122:
        if len(cond) >= 2 and _int(cond[0]) == 200 and _int(cond[1]) == int(item_id):
            return "item"
        if len(cond) >= 2 and _int(cond[0]) == 250:
            want = _int(cond[1])
            have = _int((config().get("item_types") or {}).get(str(int(item_id))))
            if want == have and want in (3, 6):
                return "category"
    if typ == 275:
        if str(int(item_id)) in (config().get("firecrystal_points") or {}):
            return "firecrystal"
    if typ == 282:
        if len(cond) >= 4 and _int(cond[0]) == 203:
            for i in range(0, len(cond) - 3, 4):
                if _int(cond[i]) == 203 and _int(cond[i + 1]) == int(item_id):
                    return "material"
    return None


def on_item_used(st, item_id: int, count: int, now: int | None = None) -> int:
    """Backpack item consumption hook (GameState.add_item negative delta)."""
    item_id, count = _int(item_id), _int(count)
    if item_id <= 0 or count <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t:
            return 0
        kind = _task_matches_item(t, item_id)
        if not kind:
            return 0
        delta = count
        if kind == "firecrystal":
            delta = count * _int((config().get("firecrystal_points") or {}).get(str(item_id)))
        elif kind == "material":
            cond = t.get("condition") or []
            gained = 0
            acc = s["player"].setdefault("mat_acc", {})
            for i in range(0, len(cond) - 3, 4):
                if _int(cond[i]) != 203 or _int(cond[i + 1]) != item_id:
                    continue
                unit = max(1, _int(cond[i + 2]))
                pts = _int(cond[i + 3])
                key = str(_int(t.get("type"))) + ":" + str(item_id) + ":" + str(unit)
                total = _int(acc.get(key)) + count
                units = total // unit
                acc[key] = total % unit
                gained += units * pts
            delta = gained
        return _add_progress_locked(st, s, q, t, delta, now, "item:%d" % item_id)


def on_speedup(st, item_id: int, count: int, now: int | None = None) -> int:
    """Speedup item consumption in minutes (task type 133)."""
    item_id, count = _int(item_id), _int(count)
    meta = (config().get("speedups") or {}).get(str(item_id))
    if not meta or count <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 133:
            return 0
        cond = t.get("condition") or []
        ut = _int(meta.get("use_type"))
        if cond:
            if _int(cond[0]) != 250:
                return 0
            cat_map = {1: 3, 2: 5, 3: 4, 5: 7}
            if ut != cat_map.get(_int(cond[1])):
                return 0
        else:
            if ut not in (3, 4, 5, 6, 7, 43):
                return 0
        minutes = _int(meta.get("minutes")) * count
        return _add_progress_locked(st, s, q, t, minutes, now, "speedup:%d" % item_id)


def on_gems_spent(st, amount: int, now: int | None = None) -> int:
    """Diamond (101) spend hook (task type 122 condition [200,101])."""
    amount = _int(amount)
    if amount <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 122:
            return 0
        cond = t.get("condition") or []
        if len(cond) < 2 or _int(cond[0]) != 200 or _int(cond[1]) != 101:
            return 0
        return _add_progress_locked(st, s, q, t, amount, now, "gems")


def on_gather(st, res_id: int, amount: int, now: int | None = None) -> int:
    """World map gather completion (task type 166)."""
    amount = _int(amount)
    if amount <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 166:
            return 0
        return _add_progress_locked(st, s, q, t, amount, now,
                                    "gather:%d" % _int(res_id))


def on_monster_kill(st, mtype: int, now: int | None = None) -> int:
    """World monster victory: type 139 any monster (mtype 3/25/101),
    type 156 Polar Terror (mtype 3, condition [151,1])."""
    now = _now()
    mt = _int(mtype)
    if mt not in (3, 25, 101):
        return 0
    total = 0
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t:
            return 0
        typ = _int(t.get("type"))
        if typ == 139:
            total += _add_progress_locked(st, s, q, t, 1, now, "monster:%d" % mt)
        elif typ == 156 and mt == 3:
            total += _add_progress_locked(st, s, q, t, 1, now, "polar_terror")
    return total


def on_troop_trained(st, sid: int, count: int, now: int | None = None) -> int:
    """Completed barrack training -> soldier power (task type 158)."""
    count = _int(count)
    if count <= 0:
        return 0
    power = _int((config().get("troop_power") or {}).get(str(_int(sid))))
    if power <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 158:
            return 0
        return _add_progress_locked(st, s, q, t, power * count, now,
                                    "troop_power:%d" % power)


def on_equip_score_delta(st, delta: int, now: int | None = None) -> int:
    """Chief Gear (lords equipment) score increase (task type 150)."""
    delta = _int(delta)
    if delta <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 150:
            return 0
        return _add_progress_locked(st, s, q, t, delta, now, "equip_score")


def on_gem_score_delta(st, delta: int, now: int | None = None) -> int:
    """Chief Charm (lords gems) score increase (task type 151)."""
    delta = _int(delta)
    if delta <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 151:
            return 0
        return _add_progress_locked(st, s, q, t, delta, now, "gem_score")


def on_pet_awake_delta(st, delta: int, now: int | None = None) -> int:
    """Pet awakening points increase (task type 167)."""
    delta = _int(delta)
    if delta <= 0:
        return 0
    now = _now()
    with st.lock:
        s, q, t = _active_quest_locked(st, now)
        if not t or _int(t.get("type")) != 167:
            return 0
        return _add_progress_locked(st, s, q, t, delta, now, "pet_awake")


def compute_equip_score(data: dict) -> int:
    total = 0
    scores = config().get("equip_score") or {}
    lords = ((data.get("equipment") or {}).get("lords") or {})
    for row in lords.values():
        if isinstance(row, dict):
            eid = _int(row.get("equip_id"))
            if eid:
                total += _int(scores.get(str(eid)))
    return total


def compute_gem_score(data: dict) -> int:
    total = 0
    scores = config().get("gem_score") or {}
    eq = data.get("equipment") or {}
    gems = eq.get("lords_gems") if isinstance(eq.get("lords_gems"), dict) else {}
    seen = set()
    for slot, val in gems.items():
        if isinstance(val, dict):
            cand = [val.get("gem_id"), val.get("id")]
        elif isinstance(val, (list, tuple)):
            cand = list(val)
        else:
            cand = [val]
        for g in cand:
            gid = _int(g)
            if gid > 0 and (slot, gid) not in seen:
                seen.add((slot, gid))
                total += _int(scores.get(str(gid)))
    return total


def pet_awake_score(data: dict) -> int:
    total = 0
    qmap = config().get("pet_quality") or {}
    amap = config().get("pet_awake") or {}
    for pid, rec in (data.get("pets") or {}).items():
        if not isinstance(rec, dict) or not rec.get("is_unlock", True):
            continue
        q = qmap.get(str(_int(rec.get("id") or pid)))
        bl = _int(rec.get("break_lv"))
        if q and bl > 0:
            total += _int(((amap.get(str(q)) or {}).get(str(bl))) or 0)
    return total


def _pet_awake_delta(data: dict, pid: int, old_break: int, new_break: int) -> int:
    q = (config().get("pet_quality") or {}).get(str(_int(pid)))
    if not q:
        return 0
    rows = (config().get("pet_awake") or {}).get(str(q)) or {}
    return max(0, _int(rows.get(str(new_break))) - _int(rows.get(str(old_break))))


# ---------------------------------------------------------------------------
# request helpers
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok()


def _base_ready(st, now: int, allow_settle: bool = False) -> tuple[int, dict]:
    """Returns (error_code, cyc) for natural activity state."""
    data = st.data
    if _furnace_lv(data) < _int(_conf().get("player_level"), 10):
        return _err("stove_level_limit"), {}
    if not _alliance(data):
        return _err("alliance_not_join"), {}
    cyc = cycle_for(now, data)
    if cyc["stage"] == 1 or (cyc["stage"] == 4 and not allow_settle):
        return _err("not_open"), cyc
    return 0, cyc


def _with_state(srv, conn, req, name: str, allow_settle: bool = False,
                mutate: bool = False):
    """Common wrapper: natural/legacy dispatch, lock + sync, returns
    (st, req, now, cyc, s, res, err_response)."""
    st = srv.state
    if not _natural(st.data):
        return st, req or {}, 0, None, None, None, _legacy(name, srv, conn, req)
    now = _now()
    req = req or {}
    code, cyc = _base_ready(st, now, allow_settle=allow_settle)
    if code:
        return st, req, now, cyc, None, None, ok(code=code)
    return st, req, now, cyc, None, {"pushes": [], "res_add": [], "bag_del": [],
                                     "res_del": [], "bag_add": []}, None


def _sync_in_handler(st, cyc, now, res) -> dict:
    return _sync_locked(st, cyc, now, res)


def _aid_ok(data: dict, s: dict) -> bool:
    pa = _int((s.get("player") or {}).get("aid"))
    cur = _alliance_aid(data)
    return bool(pa and cur and pa == cur)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

@features.handler("req_mobilization_open_info")
def h_open_info(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_open_info", allow_settle=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        a = s["alliance"]
        rank_rows, arank = _bracket(_int(s.get("serial_no")),
                                    _int(a.get("grade"), 1),
                                    _int(s["player"].get("aid")), _int(a.get("score")))
        s["alliance"]["rank"] = arank
        prank = _personal_rank_of(s, st.data, _uid(st.data))
        st.save()
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(positions=[_pos_proto(x) for x in s["alliance"].get("positions") or []],
              receive_list=[{"uid": _int(r.get("uid")), "id": _int(r.get("id")),
                             "time": _int(r.get("time"))}
                            for r in s["alliance"].get("receive_list") or []],
              player_rank=prank, rank=arank)


@features.handler("req_mobilization_get_quest")
def h_get_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_quest", mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        if isinstance(p.get("quest"), dict) and _int(p["quest"].get("id")) > 0:
            return ok(code=_err("quest_exist"))
        total = _int(_conf().get("receive_count"), 9) + _int(p.get("buy_count"))
        if _int(p.get("count")) >= total:
            return ok(code=_err("quest_count_not_enough"))
        positions = s["alliance"].get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        board = positions[pos - 1]
        tid = _int(board.get("id"))
        if tid <= 0 or _int(board.get("time")) > now:
            return ok(code=_err("pos_quest_not_exist"))
        rec = next((r for r in (s["alliance"].get("receive_list") or [])
                    if _int(r.get("id")) == tid), None)
        if rec is not None:
            return ok(code=_err("pos_quest_received"))
        t = _task(tid)
        if not t or _int(t.get("get")) > _furnace_lv(st.data) \
                or _int(t.get("pubc")) > _int(s["alliance"].get("grade"), 1):
            return ok(code=_err("not_reach_condition"))
        limit = _int(t.get("limit")) or 86400
        q = {"id": tid, "progress": 0, "endtime": now + limit,
             "starttime": now, "pos": 0}
        p["quest"] = q
        p["count"] = _int(p.get("count")) + 1
        now_receive = {"uid": _uid(st.data), "id": tid, "time": now}
        s["alliance"].setdefault("receive_list", []).append(now_receive)
        # accepted task moves out of the open board into in-progress state
        positions[pos - 1] = {"id": 0}
        st.save()
        st.audit("mobilization_get_quest", category="mobilization",
                 before={"count": _int(p.get("count")) - 1, "pos": pos},
                 after={"count": _int(p.get("count")), "quest": tid},
                 detail={"board_pos": pos, "task": tid})
        res["pushes"].append(("notify_mobilization_position_update", {
            "pos": pos, "position": _pos_proto(positions[pos - 1]),
            "receive_info": now_receive}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(quest=_quest_proto(q), count=_int(p.get("count")))


@features.handler("req_mobilization_get_personal_quest")
def h_get_personal_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_personal_quest", mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        if isinstance(p.get("quest"), dict) and _int(p["quest"].get("id")) > 0:
            return ok(code=_err("quest_exist"))
        total = _int(_conf().get("receive_count"), 9) + _int(p.get("buy_count"))
        if _int(p.get("count")) >= total:
            return ok(code=_err("quest_count_not_enough"))
        positions = p.get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        prow = positions[pos - 1]
        tid = _int(prow.get("id"))
        if tid <= 0 or _int(prow.get("time")) > now:
            return ok(code=_err("pos_quest_not_exist"))
        t = _task(tid)
        if not t:
            return ok(code=_err("pos_quest_not_exist"))
        if _int(t.get("get")) > _furnace_lv(st.data) \
                or _int(t.get("pers")) > _furnace_lv(st.data):
            return ok(code=_err("not_reach_condition"))
        fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(pos)))
        if fin >= len((_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]):
            return ok(code=_err("pos_in_day_cd"))
        limit = _int(t.get("limit")) or 86400
        q = {"id": tid, "progress": 0, "endtime": now + limit,
             "starttime": now, "pos": pos}
        p["quest"] = q
        p["count"] = _int(p.get("count")) + 1
        st.save()
        st.audit("mobilization_get_personal_quest", category="mobilization",
                 before={"count": _int(p.get("count")) - 1, "pos": pos},
                 after={"count": _int(p.get("count")), "quest": tid})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(quest=_quest_proto(q), count=_int(p.get("count")))


@features.handler("req_mobilization_pick_personal_quest")
def h_pick_personal_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_pick_personal_quest", mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    tid = _int(req.get("id"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        if isinstance(p.get("quest"), dict) and _int(p["quest"].get("id")) > 0:
            return ok(code=_err("quest_exist"))
        total = _int(_conf().get("receive_count"), 9) + _int(p.get("buy_count"))
        if _int(p.get("count")) >= total:
            return ok(code=_err("quest_count_not_enough"))
        positions = p.get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        prow = positions[pos - 1]
        if _int(prow.get("time")) > now:
            return ok(code=_err("pos_not_in_cd"))
        fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(pos)))
        if fin >= len((_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]):
            return ok(code=_err("pos_in_day_cd"))
        opt_item = _int(_conf().get("optional_itemid"), OPTIONAL_ITEM)
        if st.item_count(opt_item) < 1:
            return ok(code=51)
        t = _task(tid)
        if not t or _int(t.get("optional")) != 1:
            return ok(code=_err("pos_quest_not_optional"))
        # must belong to the eligible optional list of this slot's group
        old_show = _int(_task(_int(prow.get("id"))).get("show")) if _int(prow.get("id")) else 0
        # IsPersonalHigh check for the requested position with current board
        finish_high = False
        dd = p.get("day_data") or {}
        if _int(dd.get("time")) // 86400 == now // 86400:
            finish_high = bool(dd.get("finish_high"))
        is_high = not finish_high
        if is_high:
            for i, other in enumerate(positions, 1):
                if i == pos or not isinstance(other, dict):
                    continue
                tid_o = _int(other.get("id"))
                if tid_o and _int(_task(tid_o).get("show")) >= 200:
                    is_high = False
                    break
        grp = _task_group(s, 3 if is_high else 2, now) or (17 if is_high else 10)
        if _int(t.get("group")) != grp:
            return ok(code=_err("pos_quest_not_in_group"))
        if not _task_eligible_optional(t, _furnace_lv(st.data), _int(s["alliance"].get("grade"), 1)):
            return ok(code=_err("not_reach_condition"))
        if _is_same_task(tid, _int(prow.get("id"))):
            return ok(code=_err("pos_quest_not_optional"))
        item_before = st.item_count(opt_item)
        st.add_item(opt_item, -1)
        # generic add_item hook may progress an active quest; none active here
        newp = {"id": tid, "is_pick": True}
        positions[pos - 1] = newp
        limit = _int(t.get("limit")) or 86400
        q = {"id": tid, "progress": 0, "endtime": now + limit,
             "starttime": now, "pos": pos}
        p["quest"] = q
        p["count"] = _int(p.get("count")) + 1
        st.save()
        st.audit("mobilization_pick_personal_quest", category="mobilization",
                 before={"count": _int(p.get("count")) - 1, "pos": pos,
                         "item": item_before},
                 after={"count": _int(p.get("count")), "quest": tid,
                        "item": st.item_count(opt_item)},
                 detail={"voucher": opt_item, "previous_id": _int(prow.get("id"))})
        res["bag_del"].append({"id": opt_item, "count": 1})
        res["pushes"].append(("notify_mobilization_personal_position_update", {
            "pos": pos, "position": _pos_proto(newp)}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(quest=_quest_proto(q), count=_int(p.get("count")))


@features.handler("req_mobilization_get_quest_reward")
def h_get_quest_reward(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_quest_reward", mutate=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        q = p.get("quest")
        if not isinstance(q, dict) or _int(q.get("id")) <= 0:
            return ok(code=_err("not_get_quest"))
        if _int(req.get("id")) and _int(req.get("id")) != _int(q.get("id")):
            return ok(code=_err("not_get_quest"))
        t = _task(_int(q.get("id")))
        if not t:
            return ok(code=_err("not_get_quest"))
        if _int(q.get("progress")) < _int(t.get("num")):
            return ok(code=_err("quest_not_finish"))
        score_gain = _int(t.get("score"))
        qpos = _int(q.get("pos"))
        # personal vs public
        out_pos = {}
        out_pos_idx = 0
        if qpos > 0:
            positions = p.get("positions") or []
            if qpos < 1 or qpos > len(positions):
                return ok(code=_err("pos_quest_not_exist"))
            dd = p.setdefault("day_data", {"count": 0, "time": now,
                                           "finish_map": {}, "finish_high": False})
            fm = dd.setdefault("finish_map", {})
            fin = _int(fm.get(str(qpos))) + 1
            fm[str(qpos)] = fin
            if _int(t.get("show")) >= 200:
                dd["finish_high"] = True
            rtimes = (_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]
            cd = _int(rtimes[1] if fin >= 1 else rtimes[0], 300)
            newp = dict(positions[qpos - 1])
            newp["time"] = now + cd
            positions[qpos - 1] = newp
            out_pos = newp
            out_pos_idx = qpos
        else:
            # find board position still holding this task id (if any) or
            # replenish the first empty/taken slot; clear receive_list entry
            a = s["alliance"]
            rl = [r for r in (a.get("receive_list") or [])
                  if not (_int(r.get("uid")) == _uid(st.data) and _int(r.get("id")) == _int(q.get("id")))]
            a["receive_list"] = rl
            board_idx = 0
            for i, b in enumerate(a.get("positions") or []):
                if isinstance(b, dict) and _int(b.get("id")) == _int(q.get("id")):
                    board_idx = i + 1
                    break
            if board_idx == 0:
                for i, b in enumerate(a.get("positions") or []):
                    if isinstance(b, dict) and _int(b.get("id")) == 0:
                        board_idx = i + 1
                        break
            if board_idx == 0:
                board_idx = 1
            s["roll_seq"] = _int(s.get("roll_seq")) + 1
            rng = _rng("public", s.get("cycle_start"), board_idx, s["roll_seq"])
            used = [_int(x.get("id")) for j, x in enumerate(a.get("positions") or [])
                    if j != board_idx - 1]
            tid_new = _roll_public_task(st.data, _int(a.get("grade"), 1),
                                        _furnace_lv(st.data), rng, avoid=used)
            newb = {"id": tid_new}
            (a.get("positions") or [])[board_idx - 1] = newb
            res["pushes"].append(("notify_mobilization_position_update", {
                "pos": board_idx, "position": _pos_proto(newb)}))
            res["pushes"].append(("notify_mobilization_del_receive_info",
                                  {"uid": _uid(st.data)}))
        p["quest"] = None
        p["score"] = _int(p.get("score")) + score_gain
        p["finished_count"] = _int(p.get("finished_count")) + 1
        s["alliance"]["score"] = _int(s["alliance"].get("score")) + score_gain
        if score_gain > 0:
            try:
                import puzzle as _puzzle
                _puzzle.on_event(st, "mobilization_points", score_gain, now)
            except Exception:  # noqa: BLE001
                pass
        s["alliance"]["rank"] = _bracket_rank(
            _int(s.get("serial_no")), _int(s["alliance"].get("grade"), 1),
            _int(p.get("aid")), _int(s["alliance"].get("score")))
        # coin reward (item 630300, store currency) equal to score
        out, res_add, bag_add = _grant(st, [[COIN_ITEM, score_gain]] if score_gain > 0 else [],
                                       "mobilization_quest_reward")
        _record_grant(res, out, res_add, bag_add)
        prank = _personal_rank_of(s, st.data, _uid(st.data))
        st.save()
        st.audit("mobilization_quest_reward", category="mobilization",
                 before={"score": _int(p.get("score")) - score_gain,
                         "alliance_score": _int(s["alliance"].get("score")) - score_gain},
                 after={"score": _int(p.get("score")),
                        "alliance_score": _int(s["alliance"].get("score"))},
                 detail={"quest": _int(q.get("id")), "task_score": score_gain,
                         "coin": score_gain, "pos": qpos})
        res["pushes"].append(("notify_mobilization_score_update", {
            "score": _int(s["alliance"].get("score")),
            "rank": _int(s["alliance"].get("rank")), "uid": _uid(st.data)}))
        res["pushes"].append(("notify_mobilization_quest_update", {"quest": {}}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(score=_int(p.get("score")), rank=prank, pos=out_pos_idx,
              position=_pos_proto(out_pos) if qpos > 0 else {},
              day_data=_day_proto(p.get("day_data")))


@features.handler("req_mobilization_give_up_quest")
def h_give_up_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_give_up_quest", mutate=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        q = p.get("quest")
        if not isinstance(q, dict) or _int(q.get("id")) <= 0:
            return ok(code=_err("not_get_quest"))
        tid = _int(q.get("id"))
        qpos = _int(q.get("pos"))
        out_pos = {}
        out_idx = 0
        if qpos > 0:
            positions = p.get("positions") or []
            if 1 <= qpos <= len(positions):
                fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(qpos)))
                rtimes = (_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]
                cd = _int(rtimes[1] if fin >= 1 else rtimes[0], 120)
                newp = dict(positions[qpos - 1])
                newp["time"] = now + cd
                positions[qpos - 1] = newp
                out_pos = newp
                out_idx = qpos
                res["pushes"].append(("notify_mobilization_personal_position_update", {
                    "pos": qpos, "position": _pos_proto(newp)}))
        else:
            a = s["alliance"]
            a["receive_list"] = [r for r in (a.get("receive_list") or [])
                                 if not (_int(r.get("uid")) == _uid(st.data)
                                         and _int(r.get("id")) == tid)]
            board_idx = 0
            for i, b in enumerate(a.get("positions") or []):
                if isinstance(b, dict) and _int(b.get("id")) == 0:
                    board_idx = i + 1
                    break
            if board_idx == 0:
                board_idx = 1
            s["roll_seq"] = _int(s.get("roll_seq")) + 1
            rng = _rng("public", s.get("cycle_start"), board_idx, s["roll_seq"])
            used = [_int(x.get("id")) for j, x in enumerate(a.get("positions") or [])
                    if j != board_idx - 1]
            tid_new = _roll_public_task(st.data, _int(a.get("grade"), 1),
                                        _furnace_lv(st.data), rng, avoid=used)
            newb = {"id": tid_new}
            (a.get("positions") or [])[board_idx - 1] = newb
            res["pushes"].append(("notify_mobilization_position_update", {
                "pos": board_idx, "position": _pos_proto(newb)}))
            res["pushes"].append(("notify_mobilization_del_receive_info",
                                  {"uid": _uid(st.data)}))
        p["quest"] = None
        st.save()
        st.audit("mobilization_give_up_quest", category="mobilization",
                 before={"quest": tid, "pos": qpos}, after={"quest": 0},
                 detail={"count_used": _int(p.get("count"))})
        res["pushes"].append(("notify_mobilization_quest_update", {"quest": {}}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(pos=out_idx, position=_pos_proto(out_pos) if out_idx else {})


@features.handler("req_mobilization_refresh_quest")
def h_refresh_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_refresh_quest", mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        a = s["alliance"]
        positions = a.get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        board = positions[pos - 1]
        tid = _int(board.get("id"))
        if tid <= 0 or _int(board.get("time")) > now:
            return ok(code=_err("pos_quest_not_exist"))
        if any(_int(r.get("id")) == tid for r in (a.get("receive_list") or [])):
            return ok(code=_err("pos_quest_received"))
        board["time"] = now + _int(_conf().get("refresh_time"), 1800)
        st.save()
        st.audit("mobilization_refresh_quest", category="mobilization",
                 before={"pos": pos, "task": tid},
                 after={"pos": pos, "refresh_at": _int(board["time"])})
        res["pushes"].append(("notify_mobilization_position_update", {
            "pos": pos, "position": _pos_proto(board)}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok()


@features.handler("req_mobilization_refresh_personal_quest")
def h_refresh_personal_quest(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_refresh_personal_quest", mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        q = p.get("quest")
        if isinstance(q, dict) and _int(q.get("id")) > 0 and _int(q.get("pos")) == pos:
            return ok(code=_err("quest_exist"))
        positions = p.get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        prow = positions[pos - 1]
        if _int(prow.get("time")) > now:
            return ok(code=_err("pos_not_in_cd"))
        fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(pos)))
        rtimes = (_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]
        cd = _int(rtimes[1] if fin >= 1 else rtimes[0], 120)
        newp = dict(prow)
        newp["time"] = now + cd
        positions[pos - 1] = newp
        st.save()
        st.audit("mobilization_refresh_personal_quest", category="mobilization",
                 before={"pos": pos, "id": _int(prow.get("id"))},
                 after={"pos": pos, "refresh_at": int(newp["time"])})
        res["pushes"].append(("notify_mobilization_personal_position_update", {
            "pos": pos, "position": _pos_proto(newp)}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(position=_pos_proto(newp))


@features.handler("req_mobilization_refresh_personal_quest_immediately")
def h_refresh_personal_immediate(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_refresh_personal_quest_immediately",
        mutate=True)
    if err is not None:
        return err
    pos = _int(req.get("pos"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        positions = p.get("positions") or []
        if pos < 1 or pos > len(positions) or not isinstance(positions[pos - 1], dict):
            return ok(code=_err("pos_quest_not_exist"))
        prow = positions[pos - 1]
        ptime = _int(prow.get("time"))
        end_margin = _int(_conf().get("activity_end_time"), 60)
        if ptime <= now:
            return ok(code=_err("pos_not_in_cd"))
        if ptime - now <= end_margin:
            return ok(code=_err("pos_not_in_cd"))
        fin = _int((p.get("day_data") or {}).get("finish_map", {}).get(str(pos)))
        rtimes = (_conf().get("personal_position") or {}).get("refresh_time") or [120, 300]
        if fin >= len(rtimes):
            return ok(code=_err("pos_in_day_cd"))
        cost = (_conf().get("personal_position") or {}).get("cd_pay_cost") or [101, 500]
        rid, need = _int(cost[0], 101), _int(cost[1], 500)
        if st.res(rid) < need:
            return ok(code=51)
        st.spend(rid, need)
        st.note_resource_reason(rid, "mobilization_refresh_immediate")
        s["roll_seq"] = _int(s.get("roll_seq")) + 1
        rng = _rng("personal", s.get("cycle_start"), pos, s["roll_seq"])
        newp = _roll_personal_task(st.data, s, pos, now, rng)
        newp.setdefault("is_pick", False)
        positions[pos - 1] = newp
        st.save()
        st.audit("mobilization_refresh_immediate", category="mobilization",
                 before={"pos": pos, "id": _int(prow.get("id")),
                         "refresh_at": ptime},
                 after={"pos": pos, "id": _int(newp.get("id"))},
                 detail={"cost": [rid, need]})
        res["res_del"].append({"id": rid, "count": need})
        res["pushes"].append(("notify_mobilization_personal_position_update", {
            "pos": pos, "position": _pos_proto(newp)}))
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(position=_pos_proto(newp))


@features.handler("req_mobilization_buy_count")
def h_buy_count(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_buy_count", mutate=True)
    if err is not None:
        return err
    cnt = max(1, _int(req.get("count"), 1))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        dd = p.setdefault("day_data", {"count": 0, "time": now,
                                       "finish_map": {}, "finish_high": False})
        used_today = _int(dd.get("count")) if _int(dd.get("time")) // 86400 == now // 86400 else 0
        costs = [int(x) for x in (_conf().get("buy_cost") or [])]
        if used_today + cnt > len(costs):
            return ok(code=_err("over_day_buy_limit"))
        cost = sum(costs[used_today:used_today + cnt])
        if cost > 0 and st.res(101) < cost:
            return ok(code=51)
        if cost > 0:
            st.spend(101, cost)
            st.note_resource_reason(101, "mobilization_buy_count")
        dd["time"] = now if _int(dd.get("time")) // 86400 != now // 86400 else dd.get("time", now)
        dd["count"] = used_today + cnt
        p["buy_count"] = _int(p.get("buy_count")) + cnt
        st.save()
        st.audit("mobilization_buy_count", category="mobilization",
                 before={"buy_count": _int(p.get("buy_count")) - cnt,
                         "day_count": used_today},
                 after={"buy_count": _int(p.get("buy_count")),
                        "day_count": dd["count"]},
                 detail={"count": cnt, "diamond_cost": cost})
        if cost > 0:
            res["res_del"].append({"id": 101, "count": cost})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(count=_int(p.get("count")), day_data=_day_proto(dd),
              buy_count=_int(p.get("buy_count")))


@features.handler("req_mobilization_get_milestone_reward")
def h_get_milestone_reward(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_milestone_reward",
        allow_settle=True)
    if err is not None:
        return err
    index = _int(req.get("index"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        a, p = s["alliance"], s["player"]
        eff_grade = _int(a.get("grade_old"), a.get("grade", 1)) if _int(cyc.get("stage")) == 4 \
            else _int(a.get("grade"), 1)
        group = _int(p.get("group_id"), 1)
        rows = ((config().get("milestones") or {}).get(str(group)) or {}).get(str(eff_grade)) or []
        row = next((r for r in rows if _int(r.get("level")) == index), None)
        if not row:
            return ok(code=_err("not_milestone_reward"))
        received = p.setdefault("received", {})
        old_mask = _int(received.get(str(index)))
        new_mask = old_mask
        pairs: list = []
        if not (old_mask & 1) and _int(a.get("score")) >= _int(row.get("alliance_score")):
            new_mask |= 1
            pairs.extend(row.get("alliance_reward") or [])
        if not (old_mask & 2) and _int(a.get("score")) >= _int(row.get("alliance_score")) \
                and _int(p.get("score")) >= _int(row.get("personal_score")):
            new_mask |= 2
            pairs.extend(row.get("personal_reward") or [])
        if new_mask == old_mask:
            if _int(a.get("score")) < _int(row.get("alliance_score")):
                return ok(code=_err("alliance_score_not_enough"))
            return ok(code=_err("not_milestone_reward"))
        received[str(index)] = int(new_mask)
        out, res_add, bag_add = _grant(st, pairs, "mobilization_milestone_reward")
        _record_grant(res, out, res_add, bag_add)
        st.save()
        st.audit("mobilization_milestone_reward", category="mobilization",
                 before={"level": index, "received": old_mask},
                 after={"level": index, "received": new_mask},
                 detail={"reward": [{"k": k, "v": v} for k, v in out],
                         "group": group, "grade": eff_grade})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(value=int(new_mask), reward=_pairs_flat(out))


@features.handler("req_mobilization_batch_get_milestone")
def h_batch_get_milestone(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_batch_get_milestone",
        allow_settle=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        a, p = s["alliance"], s["player"]
        eff_grade = _int(a.get("grade_old"), a.get("grade", 1)) if _int(cyc.get("stage")) == 4 \
            else _int(a.get("grade"), 1)
        group = _int(p.get("group_id"), 1)
        rows = ((config().get("milestones") or {}).get(str(group)) or {}).get(str(eff_grade)) or []
        received = p.setdefault("received", {})
        all_pairs: list = []
        claimed_levels = []
        for row in rows:
            level = _int(row.get("level"))
            old_mask = _int(received.get(str(level)))
            new_mask = old_mask
            pairs: list = []
            if not (old_mask & 1) and _int(a.get("score")) >= _int(row.get("alliance_score")):
                new_mask |= 1
                pairs.extend(row.get("alliance_reward") or [])
            if not (old_mask & 2) and _int(a.get("score")) >= _int(row.get("alliance_score")) \
                    and _int(p.get("score")) >= _int(row.get("personal_score")):
                new_mask |= 2
                pairs.extend(row.get("personal_reward") or [])
            if new_mask != old_mask:
                received[str(level)] = int(new_mask)
                all_pairs.extend(pairs)
                claimed_levels.append({"k": level, "v": int(new_mask)})
        out, res_add, bag_add = _grant(st, all_pairs, "mobilization_milestone_reward")
        _record_grant(res, out, res_add, bag_add)
        st.save()
        if claimed_levels:
            st.audit("mobilization_batch_milestone", category="mobilization",
                     before={"claimed": len(claimed_levels)},
                     after={"received": len(received)},
                     detail={"levels": claimed_levels,
                             "reward": [{"k": k, "v": v} for k, v in out]})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(received=[{"k": _int(k), "v": _int(v)}
                        for k, v in sorted(received.items(), key=lambda kv: _int(kv[0]))],
              reward=_pairs_flat(out), count=0, score_reward_lst=[])


def _unlimited_progress(s: dict) -> tuple[bool, int, int]:
    """Returns (unlocked, progress_beyond_last_milestone, last_personal_score)."""
    a, p = s["alliance"], s["player"]
    eff_grade = _int(a.get("grade_old"), a.get("grade", 1)) if _int(s.get("stage")) == 4 \
        else _int(a.get("grade"), 1)
    group = _int(p.get("group_id"), 1)
    rows = ((config().get("milestones") or {}).get(str(group)) or {}).get(str(eff_grade)) or []
    goal = _int(_conf().get("unlimited_goal"), 200)
    last_ps = max([_int(r.get("personal_score")) for r in rows] or [0])
    count = _int(p.get("unlimited_reward_count"))
    prog = max(0, _int(p.get("score")) - last_ps - goal * count)
    return (_int(p.get("score")) >= last_ps + goal * (count + 1)), prog, goal


@features.handler("req_mobilization_get_unlimited_reward")
def h_get_unlimited_reward(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_unlimited_reward",
        allow_settle=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        unlocked, prog, goal = _unlimited_progress(s)
        if not unlocked or prog < goal:
            return ok(code=_err("alliance_score_not_enough"))
        drop_id = _int((_conf().get("unlimited_reward") or [801211])[0], 801211)
        rates = (((config().get("drop_unlimited") or {}).get(str(drop_id)) or {}).get("rates") or [])
        pairs: list = []
        if len(rates) >= 3:
            entries = [(int(rates[i]), int(rates[i + 1]), max(0, int(rates[i + 2])))
                       for i in range(0, len(rates) - 2, 3)]
            total = sum(w for _, _, w in entries)
            if total > 0:
                import secrets
                pick = secrets.randbelow(total)
                acc = 0
                for iid, cnt, w in entries:
                    acc += w
                    if pick < acc:
                        pairs = [[iid, cnt]]
                        break
        if not pairs and len(rates) >= 2:
            pairs = [[int(rates[0]), int(rates[1])]]
        p["unlimited_reward_count"] = _int(p.get("unlimited_reward_count")) + 1
        out, res_add, bag_add = _grant(st, pairs, "mobilization_unlimited_reward")
        _record_grant(res, out, res_add, bag_add)
        st.save()
        st.audit("mobilization_unlimited_reward", category="mobilization",
                 before={"unlimited_reward_count": _int(p["unlimited_reward_count"]) - 1},
                 after={"unlimited_reward_count": _int(p["unlimited_reward_count"])},
                 detail={"drop": drop_id, "reward": [{"k": k, "v": v} for k, v in out]})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(count=1, reward=_pairs_flat(out))


# ---- expert 7006 skill 70061 score reward chests ---------------------------

_SCORE_CHESTS = None


def _score_chests() -> list[dict]:
    """Parse expert skill 70061 level 10 sp_buff2 [31, 1500, it, cnt, ...,
    3000, ..., 5000, ...] into [{index, score, reward, skill_lv}]."""
    global _SCORE_CHESTS
    if _SCORE_CHESTS is not None:
        return _SCORE_CHESTS
    try:
        ex_cfg = __import__("json").loads(
            (Path(__file__).resolve().parent / "expert_config.json").read_text("utf-8"))
    except Exception:  # noqa: BLE001
        _SCORE_CHESTS = []
        return []
    skill = (ex_cfg.get("skills") or {}).get("70061") or {}
    levels = skill.get("levels") or {}
    chest_max = []
    threshold = {}

    def parse(flat):
        out = []
        if not flat or _int(flat[0]) != 31:
            return out
        vals = [int(x) for x in flat[1:]]
        for i in range(0, len(vals) - 4, 5):
            sc = vals[i]
            rw = [[vals[i + 1], vals[i + 2]], [vals[i + 3], vals[i + 4]]]
            out.append((sc, rw))
        return out

    for lv in range(1, 100):
        row = levels.get(str(lv))
        if not row:
            continue
        for entry in (row.get("sp_buffs") or []):
            cs = parse(entry)
            if len(cs) > len(chest_max):
                chest_max = cs
            for idx in range(1, len(cs) + 1):
                if idx not in threshold:
                    threshold[idx] = lv
    out = []
    for idx, (score, reward) in enumerate(chest_max, 1):
        out.append({"index": idx, "score": int(score), "reward": reward,
                    "skill_lv": int(threshold.get(idx, 1))})
    _SCORE_CHESTS = out
    return out


def _expert_skill_state(st) -> tuple[int, int]:
    """Returns (expert_unlocked 0/1, skill 70061 level)."""
    try:
        rec = experts._get_rec(st, 7006)
    except Exception:  # noqa: BLE001
        rec = ((st.data.get("experts") or {}).get("7006")
               if isinstance(st.data.get("experts"), dict) else None)
    if not isinstance(rec, dict) or _int(rec.get("level")) < 1:
        return 0, 0
    if _int(rec.get("unlock_ts")) <= 0 and _int(rec.get("favour")) <= 0 \
            and _int(rec.get("break_lv")) <= 0 and not (rec.get("skills") or {}):
        return 0, 0
    sk = (rec.get("skills") or {}).get("70061") or {}
    return 1, _int(sk.get("lv"))


@features.handler("req_mobilization_get_score_reward")
def h_get_score_reward(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_get_score_reward", allow_settle=True)
    if err is not None:
        return err
    cid = _int(req.get("id"))
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        p = s["player"]
        chests = _score_chests()
        chest = next((c for c in chests if _int(c["index"]) == cid), None)
        if chest is None:
            return ok(code=_err("not_reach_condition"))
        lst = [_int(x) for x in (p.get("score_reward_lst") or [])]
        if cid in lst:
            return ok(code=_err("score_reward_already_get"))
        unlocked, slv = _expert_skill_state(st)
        if not unlocked or slv < _int(chest.get("skill_lv")):
            return ok(code=_err("not_reach_condition"))
        if _int(p.get("score")) < _int(chest.get("score")):
            return ok(code=_err("score_reward_score_not_enough"))
        out, res_add, bag_add = _grant(st, chest["reward"],
                                       "mobilization_score_reward")
        _record_grant(res, out, res_add, bag_add)
        lst.append(int(cid))
        p["score_reward_lst"] = lst
        st.save()
        st.audit("mobilization_score_reward", category="mobilization",
                 before={"score_reward_lst": [x for x in lst if x != cid]},
                 after={"score_reward_lst": lst},
                 detail={"chest": cid, "score": _int(chest.get("score")),
                         "reward": [{"k": k, "v": v} for k, v in out]})
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(score_reward_lst=[int(cid)], reward=_pairs_flat(out))


# ---- rank lists ------------------------------------------------------------

@features.handler("req_mobilization_player_rank_list")
def h_player_rank_list(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_player_rank_list",
        allow_settle=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        rows = _personal_rows(s, st.data)
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(rank_list=rows)


@features.handler("req_mobilization_alliance_rank_list")
def h_alliance_rank_list(srv, conn, req):
    st, req, now, cyc, _s, res, err = _with_state(
        srv, conn, req, "req_mobilization_alliance_rank_list",
        allow_settle=True)
    if err is not None:
        return err
    with st.lock:
        s = _sync_in_handler(st, cyc, now, res)
        if not _aid_ok(st.data, s):
            return ok(code=_err("not_in_same_alliance"))
        rows = _alliance_rank_list(s)
        pend = _take_pending(s)
    res["pushes"].extend(pend)
    _emit(srv, conn, res)
    return ok(rank_list=rows)


# ---- cheat endpoints (natural -> 3503; legacy delegated) -------------------

def _cheat_blocked_or_legacy(name, srv, conn, req):
    st = srv.state
    if not _natural(st.data):
        return _legacy(name, srv, conn, req)
    return ok(code=3503)


@features.handler("req_cheat_mobilization_next_stage")
def h_cheat_next_stage(srv, conn, req):
    return _cheat_blocked_or_legacy("req_cheat_mobilization_next_stage", srv, conn, req)


@features.handler("req_cheat_mobilization_add_score")
def h_cheat_add_score(srv, conn, req):
    return _cheat_blocked_or_legacy("req_cheat_mobilization_add_score", srv, conn, req)


@features.handler("req_cheat_mobilization_set_grade")
def h_cheat_set_grade(srv, conn, req):
    return _cheat_blocked_or_legacy("req_cheat_mobilization_set_grade", srv, conn, req)


@features.handler("req_cheat_mobilization_refresh_quest")
def h_cheat_refresh_quest(srv, conn, req):
    return _cheat_blocked_or_legacy("req_cheat_mobilization_refresh_quest", srv, conn, req)
