"""Matching Pairs / Snap Spree (2957002) + Sweet Dreams Shop (2702015).

Config: tools/matching_pairs_config.json (tools/gen_matching_pairs_config.py).
Client evidence: MatchingPairsCtrl/Read/Helper/GameData, MatchingPairsGameLogic,
rules (LuckyColorRule -> AllDiffOrSameRule -> PairRule), FSM, views, ResultView,
CardFlipMainView, Config tables (matching_pairs_*, basic_task_config, drop_conf,
gift_config, mail_conf, good_value_conf/good_value, activity_prefab).

Event (activity_type 2957, id 2957002 "Snap Spree"):
  * schedule (estimated): 28-day cycle anchored to opening UTC midnight,
    offset 18 days -> event cycle days 19..25 (604800 s) + 600 s grace;
    Sweet Dreams Shop (2702015) is open 8 days, cycle days 19..26.
  * A round costs 1 Sweet Voucher 620307 (config ticket [620307,1]); players
    receive default_ticket=3 at event start (estimated) and 1 more per UTC
    day from req_matching_pairs_free_reward (gift_free).
  * req_matching_pairs_start 21266: chooses a row from the 117-row
    matching_pairs_random table (estimated sampling: P by probability weights,
    L by lucky weights among rows available for P), builds show_detail from
    canonical round patterns (permuted normal gear types 2..9, type 1 = Lucky
    Macaron), produces the 12-field result, deducts 1 ticket, adds
    ticket_consume +1, game_count +1, points += row.points, updates daily task
    counters (lucky += lucky_num, rounds += 1), grants combo reward 620308 x
    row.coin_reward, writes a record and audit + SQLite.  Non-Jackpot record
    is complete immediately.  Jackpot (enter_card=true, clear_num/same_num):
    stores result_cache + active card_flip state, card_total_num +=1; record
    waits for card claim.
  * req_matching_pairs_card_flip 21274 {id, position 1..9}: reveals the next
    icon from the stored 7-card sequence for the chosen reward icon (chosen
    with super_lucky weights 5000/25000/70000; finish on 7th flip).  Errors:
    41504 invalid/duplicate/already finished position, 3503 no active card.
  * req_matching_pairs_card_claim 21275: requires finished card flip (41503
    not done), grants card_reward[icon] (620308 x3000/1500/600), completes
    the pending Jackpot record, clears result_cache; repeat -> 41505
    has_receive_rewards.  Starting while an unclaimed card flip exists -> 41502
    card_ongoing.
  * req_matching_pairs_box_claim 21267: every 50 Marvel Points (points) opens
    one Sweetheart Chest; claims floor(points/50) chests at once, deducts
    50*count from points, rolls one item per chest from the active
    interation drop_id (801703..801708, rates weight sum 10000), returns
    rewards + remaining points; insufficient points -> 41501.
  * req_matching_pairs_extra consume reward: req_matching_pairs_consume_claim
    21269 grants all tiers in (claimed_consume, ticket_consume], sets
    claimed_consume=ticket_consume; no tier -> 41506.
  * Daily tasks (category 54; chains: 1319769..1319772 type 273 lucky x
    5/20/40/70, 1319773..1319776 type 277 rounds x 5/20/35/60): both chains
    use cumulative daily counters; req_matching_pairs_task_claim 21268 claims
    a completed unclaimed tier (otherwise 3503).  req_matching_pairs_task_watch
    21270 pushes full task info; task_watch_rsp 21271 acknowledges; an
    unacknowledged watcher is dropped on the next change.  At UTC day rollover
    completed-unclaimed task rewards are mailed with template 10409 (subType
    409, +14d) and counters reset.
  * req_matching_pairs_record 21276 (last 50 newest-first base/reward),
    req_matching_pairs_summary 21277 (cumulative rewards), req_matching_pairs_
    get_kingdom_records 21279 (only real own Jackpot records; no fake players).
  * req_matching_pairs_free_reward 21278: once per UTC day grants gift_free
    (620307 x1 + resource items) and returns free_reward_ts.
  * req_matching_pairs_guide_finish 21272: sets guide_done once; repeat 41505.
  * Event expiry (real_end_ts = end_ts + 600): in-progress card flip reward,
    unclaimed Sweetheart Chest rolls, and unused Sweet Vouchers (converted to
    100095 x count, 1:1 per item_desc) are combined into mail 10410 (subType
    410, +14d); unclaimed ticket-usage/consume tiers go to mail 10411 (subType
    411, +14d); completed-unclaimed daily tasks go to mail 10409 (subType 409);
    history + audit + SQLite.  Rose Badges 620308 stay for the shop.

Sweet Dreams Shop (activity_type 2702, id 2702015 "Sweet Dreams Shop"):
  * spends 620308 on good_value groups 201501..201507 (effective server days
    1/50/70/155/225/323/449); 136 goods (limit_type 1 daily 14 rows / 0 event
    122 rows; 21 limit_buy rows with LockCondition 67 HaveDressUp / 75
    HaveItem, any condition completed locks the row as in frozen_exchange).
  * generic ValueExchange protos 10801/10802 + notify_value_exchange_init
    10826.  Our handlers chain to curious_shop/frozen_exchange for other ids
    and non-natural accounts.  Error 8701 over limit, 51 insufficient 620308,
    3503 for closed/wrong id/unknown/limit_buy-owned/count<=0; 10802 free
    exchange has no table 2 rows -> 3503.
  * At shop close (cycle day 27 00:00) leftover 620308 is removed and mailed
    with template 10116 (life 2592000, subType 116) as 100112 x count
    (good_value_conf item_exchange [100112,1]); also runs without shop state.

Read-only init_pushes emits notify_matching_pairs_info during the window
(main window or grace with existing state) and notify_value_exchange_init
while the shop is open.  Legacy (non-natural) accounts delegate matching-pairs
requests (including cheats) to captured legacy handlers; natural cheat
requests return 3503 without touching old legacy state.
"""
from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path

import curious_shop  # noqa: F401  installs the 2702009 handler we chain to
import event_force
import experts
import features
from features import ok, push

STATE_KEY = "matching_pairs"
SHOP_KEY = "matching_pairs_shop"
ACTIVITY_ID = 2957002
SHOP_ID = 2702015
TICKET = 620307
COIN = 620308
VOUCHER_CHEST = 100095
SHOP_CONVERT_ITEM = 100112

E_SCORE = 41501
E_CARD_ONGOING = 41502
E_CARD_NOT_DONE = 41503
E_CARD_POS = 41504
E_HAS_REWARD = 41505
E_CONSUME_EMPTY = 41506
E_COND = 3503
E_ITEM = 51
E_NUM_OVER = 8701

EVENT_REQ_NAMES = (
    "req_matching_pairs_start",
    "req_matching_pairs_box_claim",
    "req_matching_pairs_task_claim",
    "req_matching_pairs_consume_claim",
    "req_matching_pairs_task_watch",
    "req_matching_pairs_task_watch_rsp",
    "req_matching_pairs_guide_finish",
    "req_matching_pairs_card_flip",
    "req_matching_pairs_card_claim",
    "req_matching_pairs_record",
    "req_matching_pairs_summary",
    "req_matching_pairs_free_reward",
    "req_matching_pairs_get_kingdom_records",
)
CHEAT_REQ_NAMES = (
    "req_cheat_matching_pairs_next_card",
    "req_cheat_matching_pairs_cycle",
    "req_cheat_matching_pairs_next_match",
    "req_cheat_matching_pairs_next_same",
    "req_cheat_matching_pairs_next_clear",
)
SHOP_REQ_NAMES = ("req_value_exchange_exchange", "req_value_exchange_free_exchange")
_PREV = {n: features.HANDLERS.get(n)
         for n in EVENT_REQ_NAMES + CHEAT_REQ_NAMES + SHOP_REQ_NAMES}

_CFG = None
_RNG = random.Random()


# ---------------------------------------------------------------------------
# config / basic helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "matching_pairs_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[matching_pairs] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _anchor(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return int(created - (created % 86400))


def server_day(data: dict, now: int | None = None) -> int:
    now = _now() if now is None else int(now)
    return max(1, (int(now) - _anchor(data, now)) // 86400 + 1)


def _utc_day(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def _same_day(a: int, b: int) -> bool:
    return _utc_day(int(a)) == _utc_day(int(b))


def _shuffle(rng, seq):
    for i in range(len(seq) - 1, 0, -1):
        j = rng.randrange(i + 1)
        seq[i], seq[j] = seq[j], seq[i]
    return seq


def _cfg_event() -> dict:
    return config().get("activity") or {}


def _cfg_sys() -> dict:
    return config().get("config") or {}


def _cfg_texts() -> dict:
    return config().get("texts") or {}


def _cfg_mails() -> dict:
    return config().get("mails") or {}


def _cfg_shop() -> dict:
    return config().get("shop") or {}


def _random_rows() -> list[dict]:
    return config().get("random_rows") or []


def _row_by_index(idx: int) -> dict | None:
    rows = _random_rows()
    if 1 <= int(idx) <= len(rows):
        return rows[int(idx) - 1]
    return None


def _tasks() -> list[dict]:
    return config().get("tasks") or []


def _task(tid: int) -> dict | None:
    for t in _tasks():
        if _int(t.get("id")) == int(tid):
            return t
    return None


def _interations() -> list[dict]:
    return config().get("interations") or []


def _inter_row_by_idx(idx: int) -> dict:
    rows = _interations()
    for r in rows:
        if _int(r.get("idx")) == int(idx):
            return r
    return rows[0] if rows else {"idx": 1, "drop_id": 801703, "task": [], "task2": []}


def _interation_for_day(day: int) -> dict:
    rows = _interations()
    for r in rows:
        lo, hi = (r.get("range") or [1, 999999])[:2]
        if _int(lo) <= int(day) <= _int(hi):
            return r
    return rows[-1] if rows else {"idx": 1, "drop_id": 801703, "task": [], "task2": []}


def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day schedule; event cycle days 19..25 + 600s grace,
    Sweet Dreams Shop cycle days 19..26 (8 days)."""
    now = _now() if now is None else int(now)
    empty = {
        "id": ACTIVITY_ID, "shop_id": SHOP_ID, "active": False, "window": False,
        "grace": False, "shop_open": False, "start_ts": 0, "end_ts": 0,
        "real_end_ts": 0, "grace_seconds": 600, "shop_end_ts": 0,
        "cycle_index": 0, "cycle_start": 0, "serial_no": 0, "start_day": 0,
        "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = (config().get("meta") or {}).get("schedule_estimated") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * 86400
    off = max(0, _int(sc.get("offset_days"), 18)) * 86400
    ev_days = max(1, _int(sc.get("event_days"), 7)) * 86400
    grace = max(0, _int(sc.get("grace_seconds"), 600))
    shop_days = max(1, _int(sc.get("shop_days"), 8)) * 86400
    if event_force.enabled(data):
        w = event_force.window(data, now, id=ACTIVITY_ID, shop_id=SHOP_ID)
        en = int(w["end_ts"])
        w.update({"window": True, "grace": False, "shop_open": True,
                  "real_end_ts": en, "grace_seconds": int(grace),
                  "shop_end_ts": en})
        return w
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return empty
    idx = (int(now) - anchor) // cyc
    cycle_start = anchor + idx * cyc
    start = cycle_start + off
    end = start + ev_days
    real_end = end + grace
    shop_end = start + shop_days
    return {
        "id": ACTIVITY_ID, "shop_id": SHOP_ID,
        "active": bool(start <= int(now) < end),
        "window": bool(start <= int(now) < real_end),
        "grace": bool(end <= int(now) < real_end),
        "shop_open": bool(start <= int(now) < shop_end),
        "start_ts": int(start), "end_ts": int(end),
        "real_end_ts": int(real_end), "grace_seconds": int(grace),
        "shop_end_ts": int(shop_end),
        "cycle_index": int(idx), "cycle_start": int(cycle_start),
        "serial_no": int(idx + 1), "start_day": int((start - anchor) // 86400 + 1),
        "anchor": int(anchor),
    }


# ---------------------------------------------------------------------------
# state / wire builders
# ---------------------------------------------------------------------------

def _ensure_root(data: dict) -> dict:
    r = data.get(STATE_KEY)
    if not isinstance(r, dict) or r.get("_mp") != 1:
        r = {"_mp": 1, "current": None, "history": [], "updated_ts": 0}
        data[STATE_KEY] = r
    if not isinstance(r.get("history"), list):
        r["history"] = []
    r.setdefault("current", None)
    return r


def _new_view_current(data: dict, sch: dict, now: int) -> dict:
    inter = _interation_for_day(server_day(data, now))
    return {
        "id": ACTIVITY_ID, "cycle_start": int(sch["cycle_start"]),
        "start_ts": int(sch["start_ts"]), "end_ts": int(sch["end_ts"]),
        "real_end_ts": int(sch["real_end_ts"]),
        "grace_seconds": int(sch["grace_seconds"]),
        "serial_no": int(sch["serial_no"]), "cycle_index": int(sch["cycle_index"]),
        "start_day": int(sch["start_day"]), "anchor": int(sch["anchor"]),
        "interation_idx": _int(inter.get("idx"), 1),
        "drop_id": _int(inter.get("drop_id"), 801703),
        "points": 0, "game_count": 0, "ticket_consume": 0, "claimed_consume": 0,
        "chests_claimed": 0, "guide_done": False, "free_reward_ts": 0,
        "card_total_num": 0, "card_flip": None, "result_cache": None,
        "day_key": _utc_day(now),
        "task_progress": {"lucky": 0, "rounds": 0}, "task_claimed": {},
        "task_reddot": False, "task_watching": False, "task_watch_pending": False,
        "records": [], "summary": {}, "history": [],
        "initial_tickets_granted": False, "daily_reset_count": 0,
        "archived": False, "created_ts": int(now), "updated_ts": int(now),
    }


def _active_task_ids(inter: dict) -> set[int]:
    return {_int(x) for x in (inter.get("task") or []) + (inter.get("task2") or [])}


def _task_info(cur: dict, inter: dict) -> dict:
    active = _active_task_ids(inter)
    quests = []
    finishs = []
    prog = cur.get("task_progress") or {}
    claimed = cur.get("task_claimed") or {}
    for task in _tasks():
        tid = _int(task.get("id"))
        if tid not in active:
            continue
        if claimed.get(str(tid)):
            finishs.append({"id": tid, "isgetaward": True})
            continue
        raw = _int(prog.get(task.get("chain")), 0)
        quests.append({"id": tid, "progress": min(raw, max(1, _int(task.get("num"), 1)))})
    return {"quests": quests, "finishs": finishs}


def _task_reddot(cur: dict, inter: dict) -> bool:
    active = _active_task_ids(inter)
    prog = cur.get("task_progress") or {}
    claimed = cur.get("task_claimed") or {}
    for task in _tasks():
        tid = _int(task.get("id"))
        if tid not in active or claimed.get(str(tid)):
            continue
        if _int(prog.get(task.get("chain")), 0) >= max(1, _int(task.get("num"), 1)):
            return True
    return False


def _info_payload(cur: dict, data: dict, now: int) -> dict:
    inter = _inter_row_by_idx(_int(cur.get("interation_idx"), 1))
    p = {
        "id": ACTIVITY_ID,
        "points": _int(cur.get("points")),
        "game_count": _int(cur.get("game_count")),
        "ticket_consume": _int(cur.get("ticket_consume")),
        "claimed_consume": _int(cur.get("claimed_consume")),
        "stage_ts": [_int(cur.get("start_ts")), _int(cur.get("end_ts")),
                     _int(cur.get("real_end_ts"))],
        "task_reddot": bool(_task_reddot(cur, inter)),
        "interation_idx": _int(inter.get("idx"), 1),
        "guide_done": bool(cur.get("guide_done")),
        "free_reward_ts": _int(cur.get("free_reward_ts")),
        "card_total_num": _int(cur.get("card_total_num")),
        "card_flipped_finished": False,
    }
    cf = cur.get("card_flip")
    if isinstance(cf, dict) and not cf.get("claimed"):
        cards = cf.get("cards") or {}
        p["card_flipped"] = [{"k": _int(k), "v": _int(v)}
                             for k, v in sorted(cards.items(), key=lambda kv: _int(kv[0]))]
        p["card_flipped_finished"] = bool(cf.get("finished"))
        if isinstance(cur.get("result_cache"), dict):
            p["result_cache"] = copy.deepcopy(cur["result_cache"])
    return p


def _rewards_from_pairs(pairs) -> list[dict]:
    totals: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": iid, "count": totals[iid]} for iid in order]


def _summary_items(cur: dict) -> list[dict]:
    sm = cur.get("summary") or {}
    return [{"id": iid, "count": _int(sm[key])}
            for key in sorted(sm.keys(), key=lambda x: _int(x))
            for iid in (_int(key),) if _int(sm[key]) > 0]


def _add_summary_pairs(cur: dict, pairs) -> None:
    sm = cur.setdefault("summary", {})
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            sm[str(iid)] = _int(sm.get(str(iid))) + cnt


def _add_summary_rewards(cur: dict, rewards) -> None:
    sm = cur.setdefault("summary", {})
    for r in rewards or []:
        iid, cnt = _int(r.get("id")), _int(r.get("count"))
        if iid > 0 and cnt > 0:
            sm[str(iid)] = _int(sm.get(str(iid))) + cnt


def _grant_locked(st, pairs, reason: str, pushes: list) -> tuple[list, list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return kv, res_add, bag_add


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts")), "first_type": _int(m.get("type"), 1),
        "second_type": _int(m.get("second_type"), 0),
        "attach_statue": 1 if m.get("rewards") else 0, "param": b"",
        "deadline": _int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0,
        "attach_deadline": 0, "mailid_new": "",
    }


def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, template_id: int, sub_type: int,
                        title: str, content: str, rewards: list[dict],
                        life: int = 0, extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(sub_type),
        "title": str(title), "content": str(content), "ts": int(now),
        "read": False, "collected": False,
        "rewards": [{"id": _int(r.get("id")), "count": _int(r.get("count"))}
                    for r in (rewards or []) if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)),
        "mail_template_id": int(template_id),
    }
    if extra:
        mail.update(copy.deepcopy(extra))
    mb["mails"].append(mail)
    return mail


# ---------------------------------------------------------------------------
# outcome generation
# ---------------------------------------------------------------------------

def _choose_row_index() -> int:
    """Estimated sampling: P from probability weights (P=0 -> Jackpot), then
    L from lucky weights among rows available for P, then row index among
    rows with that (P,L)."""
    rows = _random_rows()
    if not rows:
        return 1
    prob = config().get("probability") or []
    total = sum(_int(w) for _, w in prob)
    r = _RNG.randrange(max(1, total))
    pick_p = 0
    acc = 0
    for p, w in prob:
        acc += _int(w)
        if r < acc:
            pick_p = _int(p)
            break
    if pick_p == 0:
        jack = [row for row in rows if row.get("kind") == "jackpot"]
        # one row per Jackpot subtype (42/26/24), picked uniformly
        uniq = []
        seen = set()
        for row in jack:
            if row.get("points") not in seen:
                seen.add(row.get("points"))
                uniq.append(row)
        return _int(_RNG.choice(uniq)["index"]) if uniq else 1
    cands = [row for row in rows if row.get("kind") == "normal"
             and _int(row.get("match_num")) == pick_p]
    if not cands:
        return 1
    lucky_weights = {_int(l): _int(w) for l, w in (config().get("lucky") or [])}
    by_l: dict[int, list[dict]] = {}
    for row in cands:
        by_l.setdefault(_int(row.get("lucky_num")), []).append(row)
    ls = sorted(by_l.keys())
    weights = [max(0, lucky_weights.get(l, 1)) for l in ls]
    if sum(weights) <= 0:
        weights = [1] * len(ls)
    rr = _RNG.randrange(sum(weights))
    pick_l = ls[0]
    acc = 0
    for l, w in zip(ls, weights):
        acc += w
        if rr < acc:
            pick_l = l
            break
    return _int(_RNG.choice(by_l[pick_l])["index"])


def _choose_card_reward_icon() -> int:
    weights = [_int(x) for x in (config().get("super_lucky") or [5000, 25000, 70000])]
    if len(weights) != 3 or sum(weights) <= 0:
        weights = [5000, 25000, 70000]
    r = _RNG.randrange(sum(weights))
    acc = 0
    for idx, w in enumerate(weights, 1):
        acc += w
        if r < acc:
            return idx
    return 3


def _wire_show_detail(show_detail: list[list[int]]) -> list[dict]:
    """Wire form for show_detail (*pair_int_intarray() auto-map): list of
    {k: round index 1..N, v: gear type array}; the client decodes it into
    show_detail[round].  Keys stay consecutive from 1 so #show_detail works."""
    return [{"k": i + 1, "v": [int(x) for x in arr]}
            for i, arr in enumerate(show_detail)]


def _norm_show_detail(raw) -> list[list[int]]:
    """Normalise show_detail from wire auto-map list / dict to plain arrays."""
    if isinstance(raw, dict):
        items = sorted(((int(e.get("k", k)), e.get("v") if isinstance(e, dict) else e)
                        for k, e in raw.items()), key=lambda kv: kv[0])
        return [[_int(x) for x in (v or [])] for _, v in items]
    out = []
    for i, e in enumerate(raw or [], 1):
        if isinstance(e, dict):
            out.append([_int(x) for x in (e.get("v") or [])])
        elif isinstance(e, (list, tuple)):
            out.append([_int(x) for x in e])
    return out


def _build_show_detail(row: dict) -> list[list[int]]:
    key = str(row.get("pattern_key") or "")
    pat = (config().get("patterns") or {}).get(key) or []
    out: list[list[int]] = []
    if row.get("kind") == "jackpot":
        if key == "all_lucky":
            arr = [1] * 9
        elif key == "all_diff":
            arr = list(range(1, 10))
        else:  # all_same: one identical non-lucky gear type
            arr = [_RNG.randint(2, 9)] * 9
        _shuffle(_RNG, arr)
        return [arr]
    perm = list(range(1, 9))
    _shuffle(_RNG, perm)
    for rd in pat:
        arr = []
        for sym in rd:
            sym = _int(sym)
            if sym == 0:
                arr.append(1)
            else:
                arr.append(perm[(sym - 1) % 8] + 1)  # 2..9
        _shuffle(_RNG, arr)
        out.append(arr)
    return out


def simulate_show_detail(show_detail) -> dict:
    """Python mirror of the client rule resolver (tests / validation)."""
    board: list[int] = []
    lucky = match = clear = same = 0
    for ri, step in enumerate(show_detail):
        revealed = [_int(x) for x in step]
        board.extend(revealed)
        lucky += sum(1 for x in revealed if x == 1)
        if ri == 0 and len(board) == 9:
            distinct = len({x for x in board})
            if distinct == 9:
                clear += 1
                return {"lucky_num": lucky, "match_num": match,
                        "clear_num": clear, "same_num": same,
                        "enter_card": True, "points": 15 + 9 + 2 * lucky,
                        "remaining": 9}
            if distinct == 1:
                same += 1
                return {"lucky_num": lucky, "match_num": match,
                        "clear_num": clear, "same_num": same,
                        "enter_card": True, "points": 15 + 9 + 2 * lucky,
                        "remaining": 9}
        counts: dict[int, int] = {}
        for t in board:
            counts[t] = counts.get(t, 0) + 1
        pairs_n = sum(c // 2 for c in counts.values())
        match += pairs_n
        board = [t for t, c in counts.items() if c % 2]
        if pairs_n > 0 and ri == len(show_detail) - 1:
            raise AssertionError("final round produced pairs")
    remaining = len(board)
    return {"lucky_num": lucky, "match_num": match, "clear_num": clear,
            "same_num": same, "enter_card": False,
            "points": 2 * lucky + 2 * match + remaining,
            "remaining": remaining}


def _roll_chest_locked(drop_id: int) -> list[int]:
    chests = config().get("chests") or {}
    chest = chests.get(str(_int(drop_id)))
    if not chest:
        return [100092, 1]  # defensive fallback (should never happen)
    rates = chest.get("rates") or []
    total = sum(_int(r[2]) for r in rates)
    r = _RNG.randrange(max(1, total))
    acc = 0
    for rate in rates:
        acc += _int(rate[2])
        if r < acc:
            return [_int(rate[0]), _int(rate[1])]
    rate = rates[-1]
    return [_int(rate[0]), _int(rate[1])]


# ---------------------------------------------------------------------------
# task notifications / daily rollover / event maintenance
# ---------------------------------------------------------------------------

def _notify_task_locked(cur: dict, inter: dict, pushes: list) -> None:
    red = _task_reddot(cur, inter)
    if bool(cur.get("task_reddot")) != red:
        cur["task_reddot"] = red
        pushes.append(("notify_matching_pairs_task_reddot",
                       {"id": ACTIVITY_ID, "task_reddot": red}))
    if cur.get("task_watching"):
        if cur.get("task_watch_pending"):
            # previous update was not acknowledged: stop watching
            cur["task_watching"] = False
            cur["task_watch_pending"] = False
        else:
            pushes.append(("notify_matching_pairs_task_update",
                           {"id": ACTIVITY_ID, "task_info": _task_info(cur, inter)}))
            cur["task_watch_pending"] = True


def _mail_daily_tasks_locked(st, cur: dict, inter: dict, now: int,
                             pushes: list, reason: str) -> dict | None:
    active = _active_task_ids(inter)
    prog = cur.get("task_progress") or {}
    claimed = cur.setdefault("task_claimed", {})
    pairs: list[list[int]] = []
    tids: list[int] = []
    for task in _tasks():
        tid = _int(task.get("id"))
        if tid not in active or claimed.get(str(tid)):
            continue
        if _int(prog.get(task.get("chain")), 0) >= max(1, _int(task.get("num"), 1)):
            pairs.extend([[p[0], p[1]] for p in (task.get("reward_pairs") or [])])
            claimed[str(tid)] = True
            tids.append(tid)
    if not pairs:
        return None
    rewards = _rewards_from_pairs(pairs)
    mc = _cfg_mails().get("daily_task") or {"id": 10409, "life": 1209600, "sub_type": 409}
    texts = _cfg_texts()
    mail = _append_mail_locked(
        st.data, now, _int(mc.get("id"), 10409), _int(mc.get("sub_type"), 409),
        texts.get("matching_pairs_mail_43") or "[Snap Spree] Mission Reward Reissued",
        texts.get("matching_pairs_mail_44") or "Unclaimed Daily Mission Rewards.",
        rewards, _int(mc.get("life"), 1209600),
        {"activity_id": ACTIVITY_ID, "reason": reason, "tasks": tids})
    _add_summary_rewards(cur, rewards)
    pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
    st.audit("matching_pairs_task_mail", category="event",
             before={"tasks_claimed": {k: True for k in claimed if k not in
                                       {str(t) for t in tids}}},
             after={"mail_id": _int(mail.get("id")), "tasks": tids,
                    "rewards": rewards},
             detail={"activity_id": ACTIVITY_ID, "template_id": _int(mc.get("id"), 10409),
                     "sub_type": _int(mc.get("sub_type"), 409), "reason": reason,
                     "tasks": tids, "rewards": rewards,
                     "ledger_reason": "matching_pairs_task_mail"})
    return mail


def _roll_day_locked(st, cur: dict, inter: dict, now: int, pushes: list) -> bool:
    today = _utc_day(now)
    if cur.get("day_key") == today:
        return False
    before_day = cur.get("day_key")
    _mail_daily_tasks_locked(st, cur, inter, now, pushes, "daily_reset")
    cur["day_key"] = today
    cur["task_progress"] = {"lucky": 0, "rounds": 0}
    cur["task_claimed"] = {}
    cur["task_watching"] = False
    cur["task_watch_pending"] = False
    cur["task_reddot"] = False
    cur["daily_reset_count"] = _int(cur.get("daily_reset_count")) + 1
    pushes.append(("notify_matching_pairs_task_reddot",
                   {"id": ACTIVITY_ID, "task_reddot": False}))
    st.audit("matching_pairs_day_reset", category="event",
             before={"day_key": before_day},
             after={"day_key": today, "task_progress": dict(cur["task_progress"])},
             detail={"activity_id": ACTIVITY_ID, "daily_reset_count":
                     _int(cur.get("daily_reset_count"))})
    return True


def _grant_initial_tickets_locked(st, cur: dict, now: int, pushes: list) -> None:
    if cur.get("initial_tickets_granted"):
        return
    n = max(0, _int(_cfg_sys().get("default_ticket"), 3))
    cur["initial_tickets_granted"] = True
    if n <= 0:
        return
    st.add_item(TICKET, n)
    pushes.append(("notify_backpack_update",
                   {"type": "add", "data": [{"id": TICKET, "count": n}]}))
    st.audit("matching_pairs_initial_tickets", category="event",
             before={"ticket_count": st.item_count(TICKET) - n},
             after={"ticket_count": st.item_count(TICKET), "granted": n},
             detail={"activity_id": ACTIVITY_ID, "item_id": TICKET, "count": n,
                     "estimated": True})


def _new_current_locked(st, sch: dict, now: int, pushes: list) -> dict:
    data = st.data
    cur = _new_view_current(data, sch, now)
    _grant_initial_tickets_locked(st, cur, now, pushes)
    st.audit("matching_pairs_activity_start", category="event",
             after={"activity_id": ACTIVITY_ID, "serial_no": _int(cur["serial_no"]),
                    "start_ts": _int(cur["start_ts"]), "end_ts": _int(cur["end_ts"]),
                    "real_end_ts": _int(cur["real_end_ts"]),
                    "interation_idx": _int(cur["interation_idx"]),
                    "drop_id": _int(cur["drop_id"])},
             detail={"activity_id": ACTIVITY_ID, "cycle_index": _int(cur["cycle_index"]),
                     "cycle_start": _int(cur["cycle_start"]),
                     "start_day": _int(cur["start_day"]),
                     "grace_seconds": _int(cur["grace_seconds"])})
    return cur


def _active_card(cur: dict) -> dict | None:
    cf = cur.get("card_flip")
    if isinstance(cf, dict) and not cf.get("claimed"):
        return cf
    return None


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str,
                    pushes: list) -> dict:
    data = st.data
    inter = _inter_row_by_idx(_int(cur.get("interation_idx"), 1))
    texts = _cfg_texts()
    mails = _cfg_mails()
    summary: dict = {"id": ACTIVITY_ID, "cycle_start": _int(cur.get("cycle_start")),
                     "serial_no": _int(cur.get("serial_no")),
                     "archived_ts": int(now), "reason": reason}
    # 1) in-progress / finished unclaimed card flip reward -> event reward mail
    event_pairs: list[list[int]] = []
    card_reward_info = None
    cf = _active_card(cur)
    if cf is not None:
        w = _int(cf.get("reward_icon"))
        if w not in (1, 2, 3):
            w = _choose_card_reward_icon()
        cr = (config().get("card_reward") or {}).get(str(w)) or {}
        rp = cr.get("reward_pairs") or []
        event_pairs.extend([[p[0], p[1]] for p in rp])
        card_reward_info = {"icon": w, "reward_pairs": rp, "auto_mailed": True}
        # finalize pending record
        rec_seq = _int(cf.get("record_seq"))
        for rec in cur.get("records") or []:
            if _int(rec.get("seq")) == rec_seq:
                _merge_record_reward(rec, _rewards_from_pairs(rp))
                rec["card_claimed"] = True
                break
        cf["claimed"] = True
        cf["auto_mailed"] = True
        cur["result_cache"] = None
    # 2) unclaimed Sweetheart Chests from current points
    points = _int(cur.get("points"))
    target = max(1, _int(_cfg_sys().get("collection_target"), 50))
    chest_count = points // target
    chest_pairs: list[list[int]] = []
    if chest_count > 0:
        for _ in range(chest_count):
            chest_pairs.append(_roll_chest_locked(_int(cur.get("drop_id"), 801703)))
        cur["points"] = points - chest_count * target
        cur["chests_claimed"] = _int(cur.get("chests_claimed")) + chest_count
        event_pairs.extend(chest_pairs)
    # 3) unused Sweet Vouchers -> 10K Secured Resource Supply Chest (100095)
    have_ticket = _int(st.item_count(TICKET))
    voucher_pairs: list[list[int]] = []
    if have_ticket > 0:
        st.add_item(TICKET, -have_ticket)
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": TICKET, "count": have_ticket}]}))
        voucher_pairs = [[VOUCHER_CHEST, have_ticket]]
        event_pairs.extend(voucher_pairs)
    event_mail_id = 0
    event_rewards: list[dict] = []
    if event_pairs:
        event_rewards = _rewards_from_pairs(event_pairs)
        mc = mails.get("event_reward") or {"id": 10410, "life": 1209600, "sub_type": 410}
        mail = _append_mail_locked(
            data, now, _int(mc.get("id"), 10410), _int(mc.get("sub_type"), 410),
            texts.get("matching_pairs_mail_45") or "[Snap Spree] Reward Reissued",
            texts.get("matching_pairs_mail_46") or "The event has ended; unclaimed rewards were sent.",
            event_rewards, _int(mc.get("life"), 1209600),
            {"activity_id": ACTIVITY_ID, "reason": "event_end",
             "card_reward": card_reward_info, "chests": chest_count,
             "vouchers_converted": have_ticket})
        event_mail_id = _int(mail.get("id"))
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
        _add_summary_pairs(cur, event_pairs)
        st.audit("matching_pairs_reward_mail", category="event", before={},
                 after={"mail_id": event_mail_id, "rewards": event_rewards,
                        "card_reward": card_reward_info, "chests": chest_count,
                        "vouchers_converted": have_ticket},
                 detail={"activity_id": ACTIVITY_ID,
                         "template_id": _int(mc.get("id"), 10410),
                         "sub_type": _int(mc.get("sub_type"), 410),
                         "chest_pairs": chest_pairs,
                         "card_reward": card_reward_info,
                         "voucher_pairs": voucher_pairs,
                         "ledger_reason": "matching_pairs_reward_mail"})
    # 4) unclaimed cumulative Sweet Voucher usage (consume) tiers -> mail 10411
    consume_pairs: list[list[int]] = []
    consume_tiers: list[int] = []
    claimed_consume = _int(cur.get("claimed_consume"))
    ticket_consume = _int(cur.get("ticket_consume"))
    for row in config().get("extra_rewards") or []:
        consume = _int(row.get("consume"))
        if claimed_consume < consume <= ticket_consume:
            consume_tiers.append(consume)
            consume_pairs.extend([[p[0], p[1]] for p in (row.get("reward_pairs") or [])])
    consume_mail_id = 0
    consume_rewards: list[dict] = []
    if consume_pairs:
        consume_rewards = _rewards_from_pairs(consume_pairs)
        mc = mails.get("consume_usage") or {"id": 10411, "life": 1209600, "sub_type": 411}
        mail = _append_mail_locked(
            data, now, _int(mc.get("id"), 10411), _int(mc.get("sub_type"), 411),
            texts.get("matching_pairs_mail_47") or "Total Sweet Voucher Usage Reward",
            texts.get("matching_pairs_mail_46") or "The event has ended; unclaimed rewards were sent.",
            consume_rewards, _int(mc.get("life"), 1209600),
            {"activity_id": ACTIVITY_ID, "reason": "event_end",
             "consume_tiers": consume_tiers})
        consume_mail_id = _int(mail.get("id"))
        cur["claimed_consume"] = ticket_consume
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
        _add_summary_pairs(cur, consume_pairs)
        st.audit("matching_pairs_consume_mail", category="event", before={},
                 after={"mail_id": consume_mail_id, "tiers": consume_tiers,
                        "rewards": consume_rewards},
                 detail={"activity_id": ACTIVITY_ID,
                         "template_id": _int(mc.get("id"), 10411),
                         "sub_type": _int(mc.get("sub_type"), 411),
                         "claimed_consume_after": ticket_consume,
                         "ledger_reason": "matching_pairs_consume_mail"})
    # 5) current day's completed-unclaimed daily tasks -> mail 10409
    daily_mail = _mail_daily_tasks_locked(st, cur, inter, now, pushes, "event_end")
    daily_mail_id = _int(daily_mail.get("id")) if daily_mail else 0
    # 6) archive summary / history
    cur["task_watching"] = False
    cur["task_watch_pending"] = False
    cur["archived"] = True
    cur["archived_ts"] = int(now)
    cur["archive_reason"] = str(reason)
    cur["updated_ts"] = int(now)
    summary.update({
        "points_left": _int(cur.get("points")),
        "game_count": _int(cur.get("game_count")),
        "ticket_consume": _int(cur.get("ticket_consume")),
        "claimed_consume": _int(cur.get("claimed_consume")),
        "card_reward": card_reward_info,
        "chests_mailed": chest_count,
        "vouchers_converted": have_ticket,
        "event_mail_id": event_mail_id, "event_rewards": event_rewards,
        "consume_mail_id": consume_mail_id, "consume_rewards": consume_rewards,
        "daily_mail_id": daily_mail_id,
        "summary": _summary_items(cur),
    })
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-8]
    root["updated_ts"] = int(now)
    st.audit("matching_pairs_expire", category="event",
             before={"archived": False, "cycle_start": _int(cur.get("cycle_start")),
                     "points": points, "ticket_consume": ticket_consume},
             after={"archived": True, "event_mail_id": event_mail_id,
                    "consume_mail_id": consume_mail_id,
                    "daily_mail_id": daily_mail_id, "mail_count": int(bool(event_mail_id))
                    + int(bool(consume_mail_id)) + int(bool(daily_mail_id))},
             detail={"activity_id": ACTIVITY_ID, "reason": reason,
                     "summary": copy.deepcopy(summary),
                     "ledger_reason": "matching_pairs_expire"})
    return summary


def _merge_record_reward(rec: dict, items: list[dict]) -> None:
    rw = rec.setdefault("reward", [])
    by_id = {_int(x.get("id")): x for x in rw if isinstance(x, dict)}
    for it in items or []:
        iid, cnt = _int(it.get("id")), _int(it.get("count"))
        if iid <= 0 or cnt <= 0:
            continue
        if iid in by_id:
            by_id[iid]["count"] = _int(by_id[iid].get("count")) + cnt
        else:
            row = {"id": iid, "count": cnt}
            rw.append(row)
            by_id[iid] = row


def _maintain_event_locked(st, now: int, pushes: list,
                           emit_info: bool = True) -> tuple[dict | None, bool]:
    data = st.data
    sch = schedule(data, now)
    r0 = data.get(STATE_KEY)
    root = r0 if isinstance(r0, dict) and r0.get("_mp") == 1 else None
    cur = root.get("current") if (root is not None and isinstance(root.get("current"), dict)) else None
    changed = False
    if root is None and not sch.get("active"):
        return None, False
    # gap to a new active cycle while old state is still unarchived
    if cur is not None and not cur.get("archived") and sch.get("active") \
            and _int(cur.get("cycle_start")) != _int(sch.get("cycle_start")):
        _archive_locked(st, root, cur, now, "new_cycle", pushes)
        changed = True
    # archive an existing state that has reached real_end_ts
    if cur is not None and not cur.get("archived") \
            and int(now) >= _int(cur.get("real_end_ts"), 0) > 0:
        _archive_locked(st, root, cur, now, "ended", pushes)
        changed = True
    # create a new state only inside the main 7-day window
    if sch.get("active") and (cur is None or cur.get("archived")
                              or _int(cur.get("cycle_start")) != _int(sch.get("cycle_start"))):
        if root is None:
            root = _ensure_root(data)
        cur = _new_current_locked(st, sch, now, pushes)
        root["current"] = cur
        changed = True
        if emit_info:
            pushes.append(("notify_matching_pairs_info", _info_payload(cur, data, now)))
    if isinstance(cur, dict) and not cur.get("archived") \
            and _int(cur.get("cycle_start")) == _int(sch.get("cycle_start")) \
            and int(now) < _int(cur.get("real_end_ts"), 0):
        inter = _interation_for_day(server_day(data, now))
        if _roll_day_locked(st, cur, inter, now, pushes):
            changed = True
        if _int(cur.get("interation_idx")) != _int(inter.get("idx")) \
                or _int(cur.get("drop_id")) != _int(inter.get("drop_id")):
            cur["interation_idx"] = _int(inter.get("idx"), 1)
            cur["drop_id"] = _int(inter.get("drop_id"), 801703)
            changed = True
    if changed and isinstance(cur, dict) and not cur.get("archived"):
        cur["updated_ts"] = int(now)
    return cur, changed


# ---------------------------------------------------------------------------
# event handlers (fn(st, cur, now, req, pushes) -> (resp, mutated))
# ---------------------------------------------------------------------------

def _start_fn(st, cur, now, req, pushes):
    if int(now) >= _int(cur.get("end_ts")):
        return ok(code=E_COND), False
    if _active_card(cur) is not None:
        return ok(code=E_CARD_ONGOING), False
    cost_pair = _cfg_sys().get("ticket") or [TICKET, 1]
    ticket_id, cost = _int(cost_pair[0], TICKET), max(1, _int(cost_pair[1], 1))
    if _int(st.item_count(ticket_id)) < cost:
        return ok(code=E_ITEM), False
    idx = _choose_row_index()
    row = _row_by_index(idx)
    if not row:
        return ok(code=E_COND), False
    show = _wire_show_detail(_build_show_detail(row))
    result = {
        "random_index": int(idx), "show_detail": show,
        "enter_card": bool(row.get("enter_card")),
        "lucky_num": _int(row.get("lucky_num")),
        "match_num": _int(row.get("match_num")),
        "clear_num": _int(row.get("clear_num")),
        "same_num": _int(row.get("same_num")),
    }
    before = {"points": _int(cur.get("points")),
              "ticket_consume": _int(cur.get("ticket_consume")),
              "game_count": _int(cur.get("game_count")),
              "ticket_count": _int(st.item_count(ticket_id)),
              "task_progress": dict(cur.get("task_progress") or {})}
    # cost + counters
    st.add_item(ticket_id, -cost)
    pushes.append(("notify_backpack_update",
                   {"type": "del", "data": [{"id": ticket_id, "count": cost}]}))
    cur["ticket_consume"] = _int(cur.get("ticket_consume")) + cost
    cur["game_count"] = _int(cur.get("game_count")) + 1
    cur["points"] = _int(cur.get("points")) + _int(row.get("points"))
    tp = cur.setdefault("task_progress", {"lucky": 0, "rounds": 0})
    tp["lucky"] = _int(tp.get("lucky")) + _int(row.get("lucky_num"))
    tp["rounds"] = _int(tp.get("rounds")) + 1
    # combo reward
    row_rewards: list[dict] = []
    coin_reward = _int(row.get("coin_reward"))
    if coin_reward > 0:
        rp = [[COIN, coin_reward]]
        _grant_locked(st, rp, "matching_pairs_combo_reward", pushes)
        _add_summary_pairs(cur, rp)
        row_rewards = _rewards_from_pairs(rp)
    seq = _int(cur.get("game_count"))
    rec = {
        "base": [int(now), _int(row.get("lucky_num")), _int(row.get("match_num")),
                 _int(row.get("clear_num")), _int(row.get("same_num")),
                 _int(row.get("points"))],
        "reward": [dict(x) for x in row_rewards],
        "jackpot": bool(row.get("enter_card")),
        "card_claimed": not bool(row.get("enter_card")),
        "seq": seq, "row_index": int(idx),
    }
    recs = cur.setdefault("records", [])
    recs.append(rec)
    del recs[:-50]
    card_info = None
    if row.get("enter_card"):
        w = _choose_card_reward_icon()
        others = [i for i in (1, 2, 3) if i != w]
        seq_icons = [others[0], others[1], w, others[0], others[1], w, w]
        cur["result_cache"] = copy.deepcopy(result)
        cur["card_flip"] = {
            "cards": {}, "finished": False, "reward_icon": int(w),
            "seq_icons": seq_icons, "seq_idx": 0, "claimed": False,
            "record_seq": seq, "created_ts": int(now),
        }
        cur["card_total_num"] = _int(cur.get("card_total_num")) + 1
        card_info = {"reward_icon": int(w)}
    else:
        cur["card_flip"] = None
        cur["result_cache"] = None
    inter = _inter_row_by_idx(_int(cur.get("interation_idx"), 1))
    _notify_task_locked(cur, inter, pushes)
    after = {"points": _int(cur.get("points")),
             "ticket_consume": _int(cur.get("ticket_consume")),
             "game_count": _int(cur.get("game_count")),
             "ticket_count": _int(st.item_count(ticket_id)),
             "task_progress": dict(cur.get("task_progress") or {}),
             "record_seq": seq, "card_reward_icon": _int((card_info or {}).get("reward_icon"))}
    st.audit("matching_pairs_start", category="event", before=before, after=after,
             detail={"activity_id": ACTIVITY_ID, "row_index": int(idx),
                     "kind": row.get("kind"),
                     "points_awarded": _int(row.get("points")),
                     "lucky_num": _int(row.get("lucky_num")),
                     "match_num": _int(row.get("match_num")),
                     "clear_num": _int(row.get("clear_num")),
                     "same_num": _int(row.get("same_num")),
                     "enter_card": bool(row.get("enter_card")),
                     "coin_reward": coin_reward,
                     "record_seq": seq, "result": copy.deepcopy(result),
                     "ledger_reason": "matching_pairs_start"})
    return ok(code=0, result=result), True


def _card_flip_fn(st, cur, now, req, pushes):
    cf = cur.get("card_flip")
    if not isinstance(cf, dict):
        return ok(code=E_COND), False
    if cf.get("claimed"):
        return ok(code=E_HAS_REWARD), False
    if cf.get("finished"):
        return ok(code=E_CARD_POS), False
    pos = _int(req.get("position"))
    if pos < 1 or pos > 9:
        return ok(code=E_CARD_POS), False
    cards = cf.setdefault("cards", {})
    if str(pos) in cards:
        return ok(code=E_CARD_POS), False
    seq = cf.get("seq_icons") or []
    idx = _int(cf.get("seq_idx"))
    if idx >= len(seq) or not seq:
        return ok(code=E_CARD_POS), False
    icon = _int(seq[idx])
    cf["seq_idx"] = idx + 1
    cards[str(pos)] = icon
    counts = {i: 0 for i in (1, 2, 3)}
    for v in cards.values():
        v = _int(v)
        counts[v] = counts.get(v, 0) + 1
    finished = any(c >= 3 for c in counts.values())
    cf["finished"] = bool(finished)
    st.audit("matching_pairs_card_flip", category="event",
             before={"seq_idx": idx, "cards_count": len(cards) - 1,
                     "finished": False},
             after={"seq_idx": _int(cf["seq_idx"]), "cards_count": len(cards),
                    "finished": bool(finished), "position": int(pos)},
             detail={"activity_id": ACTIVITY_ID, "position": int(pos),
                     "icon": int(icon), "reward_icon": _int(cf.get("reward_icon")),
                     "finished": bool(finished)})
    return ok(code=0, icon=icon, finished=bool(finished)), True


def _card_claim_fn(st, cur, now, req, pushes):
    cf = cur.get("card_flip")
    if not isinstance(cf, dict):
        return ok(code=E_COND), False
    if cf.get("claimed"):
        return ok(code=E_HAS_REWARD), False
    if not cf.get("finished"):
        return ok(code=E_CARD_NOT_DONE), False
    w = _int(cf.get("reward_icon"))
    if w not in (1, 2, 3):
        # derive from the completed cards if needed
        counts = {1: 0, 2: 0, 3: 0}
        for v in (cf.get("cards") or {}).values():
            counts[_int(v)] = counts.get(_int(v), 0) + 1
        w = max(counts, key=lambda k: counts[k])
    cr = (config().get("card_reward") or {}).get(str(w)) or {}
    rp = [[_int(p[0]), _int(p[1])] for p in (cr.get("reward_pairs") or [])]
    if not rp:
        return ok(code=E_COND), False
    rewards = _rewards_from_pairs(rp)
    _grant_locked(st, rp, "matching_pairs_card_reward", pushes)
    _add_summary_pairs(cur, rp)
    rec_seq = _int(cf.get("record_seq"))
    for rec in cur.get("records") or []:
        if _int(rec.get("seq")) == rec_seq:
            _merge_record_reward(rec, rewards)
            rec["card_claimed"] = True
            break
    cf["claimed"] = True
    cur["result_cache"] = None
    st.audit("matching_pairs_card_claim", category="event",
             before={"icon": int(w), "claimed": False,
                     "record_seq": rec_seq},
             after={"icon": int(w), "claimed": True, "record_seq": rec_seq,
                    "rewards": rewards},
             detail={"activity_id": ACTIVITY_ID, "icon": int(w),
                     "reward_pairs": rp, "rewards": rewards,
                     "record_seq": rec_seq,
                     "ledger_reason": "matching_pairs_card_reward"})
    return ok(code=0, rewards=rewards), True


def _box_claim_fn(st, cur, now, req, pushes):
    target = max(1, _int(_cfg_sys().get("collection_target"), 50))
    points = _int(cur.get("points"))
    count = points // target
    if count <= 0:
        return ok(code=E_SCORE), False
    pairs: list[list[int]] = []
    drop_id = _int(cur.get("drop_id"), 801703)
    for _ in range(count):
        pairs.append(_roll_chest_locked(drop_id))
    rewards = _rewards_from_pairs(pairs)
    before = {"points": points, "chests_claimed": _int(cur.get("chests_claimed"))}
    cur["points"] = points - count * target
    cur["chests_claimed"] = _int(cur.get("chests_claimed")) + count
    _grant_locked(st, pairs, "matching_pairs_chest", pushes)
    _add_summary_pairs(cur, pairs)
    st.audit("matching_pairs_box_claim", category="event", before=before,
             after={"points": _int(cur["points"]),
                    "chests_claimed": _int(cur["chests_claimed"]),
                    "chests_opened": int(count)},
             detail={"activity_id": ACTIVITY_ID, "drop_id": drop_id,
                     "chests": int(count), "rewards": rewards,
                     "points_after": _int(cur["points"]),
                     "ledger_reason": "matching_pairs_chest"})
    return ok(code=0, rewards=rewards, points=_int(cur["points"])), True


def _task_claim_fn(st, cur, now, req, pushes):
    tid = _int(req.get("task_id"))
    task = _task(tid)
    inter = _inter_row_by_idx(_int(cur.get("interation_idx"), 1))
    if not task or tid not in _active_task_ids(inter):
        return ok(code=E_COND), False
    claimed = cur.setdefault("task_claimed", {})
    if claimed.get(str(tid)):
        return ok(code=E_COND), False
    raw = _int((cur.get("task_progress") or {}).get(task.get("chain")), 0)
    num = max(1, _int(task.get("num"), 1))
    if raw < num:
        return ok(code=E_COND), False
    rp = [[p[0], p[1]] for p in (task.get("reward_pairs") or [])]
    rewards = _rewards_from_pairs(rp)
    _grant_locked(st, rp, "matching_pairs_task_reward", pushes)
    _add_summary_pairs(cur, rp)
    claimed[str(tid)] = True
    _notify_task_locked(cur, inter, pushes)
    st.audit("matching_pairs_task_claim", category="event",
             before={"task_id": int(tid), "raw": raw, "num": num, "claimed": False},
             after={"task_id": int(tid), "raw": raw, "num": num, "claimed": True},
             detail={"activity_id": ACTIVITY_ID, "task_id": int(tid),
                     "task_type": _int(task.get("task_type")),
                     "chain": task.get("chain"), "num": num, "rewards": rewards,
                     "ledger_reason": "matching_pairs_task_reward"})
    return ok(code=0), True


def _consume_claim_fn(st, cur, now, req, pushes):
    claimed = _int(cur.get("claimed_consume"))
    progress = _int(cur.get("ticket_consume"))
    pairs: list[list[int]] = []
    tiers: list[int] = []
    for row in config().get("extra_rewards") or []:
        consume = _int(row.get("consume"))
        if claimed < consume <= progress:
            tiers.append(consume)
            pairs.extend([[p[0], p[1]] for p in (row.get("reward_pairs") or [])])
    if not pairs:
        return ok(code=E_CONSUME_EMPTY), False
    rewards = _rewards_from_pairs(pairs)
    _grant_locked(st, pairs, "matching_pairs_consume_reward", pushes)
    _add_summary_pairs(cur, pairs)
    cur["claimed_consume"] = progress
    st.audit("matching_pairs_consume_claim", category="event",
             before={"claimed_consume": claimed, "ticket_consume": progress},
             after={"claimed_consume": progress, "ticket_consume": progress},
             detail={"activity_id": ACTIVITY_ID, "tiers": tiers,
                     "rewards": rewards,
                     "ledger_reason": "matching_pairs_consume_reward"})
    return ok(code=0), True


def _free_reward_fn(st, cur, now, req, pushes):
    last = _int(cur.get("free_reward_ts"))
    if last > 0 and _same_day(last, now):
        return ok(code=E_COND), False
    flat = [_int(x) for x in (_cfg_sys().get("gift_free") or [])]
    rp = [[flat[i], flat[i + 1]] for i in range(0, len(flat) - 1, 2)
          if flat[i] > 0 and flat[i + 1] > 0]
    if not rp:
        return ok(code=E_COND), False
    rewards = _rewards_from_pairs(rp)
    _grant_locked(st, rp, "matching_pairs_free_reward", pushes)
    _add_summary_pairs(cur, rp)
    cur["free_reward_ts"] = int(now)
    st.audit("matching_pairs_free_reward", category="event",
             before={"free_reward_ts": last},
             after={"free_reward_ts": int(now), "rewards": rewards},
             detail={"activity_id": ACTIVITY_ID, "rewards": rewards,
                     "ledger_reason": "matching_pairs_free_reward"})
    return ok(code=0, free_reward_ts=int(now)), True


def _guide_finish_fn(st, cur, now, req, pushes):
    if cur.get("guide_done"):
        return ok(code=E_HAS_REWARD), False
    cur["guide_done"] = True
    st.audit("matching_pairs_guide_finish", category="event",
             before={"guide_done": False}, after={"guide_done": True},
             detail={"activity_id": ACTIVITY_ID})
    return ok(code=0), True


def _task_watch_fn(st, cur, now, req, pushes):
    inter = _inter_row_by_idx(_int(cur.get("interation_idx"), 1))
    cur["task_watching"] = True
    cur["task_watch_pending"] = False
    pushes.append(("notify_matching_pairs_task_update",
                   {"id": ACTIVITY_ID, "task_info": _task_info(cur, inter)}))
    cur["task_watch_pending"] = True
    red = _task_reddot(cur, inter)
    cur["task_reddot"] = red
    pushes.append(("notify_matching_pairs_task_reddot",
                   {"id": ACTIVITY_ID, "task_reddot": red}))
    return {}, True


def _task_watch_rsp_fn(st, cur, now, req, pushes):
    if cur.get("task_watching"):
        cur["task_watch_pending"] = False
    return {}, True


def _records_for_wire(cur: dict) -> list[dict]:
    recs = cur.get("records") or []
    ordered = sorted(recs, key=lambda r: (_int((r.get("base") or [0])[0]),
                                          _int(r.get("seq"))), reverse=True)
    return [{"base": [_int(x) for x in (r.get("base") or [])],
             "reward": [{"id": _int(x.get("id")), "count": _int(x.get("count"))}
                        for x in (r.get("reward") or [])]}
            for r in ordered[:50]]


def _record_fn(st, cur, now, req, pushes):
    return ok(code=0, records=_records_for_wire(cur)), False


def _summary_fn(st, cur, now, req, pushes):
    return ok(code=0, rewards=_summary_items(cur)), False


def _kingdom_records_fn(st, cur, now, req, pushes):
    data = st.data
    nick = str(data.get("nickname") or "")
    al = data.get("alliance")
    abbr = str(al.get("abbr") or "") if isinstance(al, dict) else ""
    out = []
    for rec in cur.get("records") or []:
        if not rec.get("jackpot"):
            continue
        if not rec.get("card_claimed"):
            continue
        base = rec.get("base") or [0]
        amount = 0
        for it in rec.get("reward") or []:
            if _int(it.get("id")) == COIN:
                amount += _int(it.get("count"))
        if amount <= 0:
            continue
        out.append((_int(base[0]), _int(rec.get("seq")),
                    {"nick_name": nick, "abbr": abbr, "item_id": COIN,
                     "num": amount, "ts": _int(base[0])}))
    out.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return ok(code=0, records=[x[2] for x in out[:50]]), False


_EVENT_FNS = {
    "req_matching_pairs_start": (_start_fn, False),
    "req_matching_pairs_box_claim": (_box_claim_fn, True),
    "req_matching_pairs_task_claim": (_task_claim_fn, True),
    "req_matching_pairs_consume_claim": (_consume_claim_fn, True),
    "req_matching_pairs_task_watch": (_task_watch_fn, True),
    "req_matching_pairs_task_watch_rsp": (_task_watch_rsp_fn, True),
    "req_matching_pairs_guide_finish": (_guide_finish_fn, True),
    "req_matching_pairs_card_flip": (_card_flip_fn, True),
    "req_matching_pairs_card_claim": (_card_claim_fn, True),
    "req_matching_pairs_record": (_record_fn, True),
    "req_matching_pairs_summary": (_summary_fn, True),
    "req_matching_pairs_free_reward": (_free_reward_fn, True),
    "req_matching_pairs_get_kingdom_records": (_kingdom_records_fn, True),
}


# ---------------------------------------------------------------------------
# Sweet Dreams Shop (ValueExchange 2702015)
# ---------------------------------------------------------------------------

def _shop_versions() -> list[dict]:
    return _cfg_shop().get("versions") or []


def _shop_goods() -> list[dict]:
    return _cfg_shop().get("goods") or []


def _shop_version_for_day(day: int) -> dict:
    rows = _shop_versions()
    pick = None
    for v in rows:
        if _int(v.get("effective_day"), 1) <= int(day):
            pick = v
    return pick or (rows[0] if rows else {"group": 201501, "currency": COIN})


def _shop_goods_row(version: int, idx: int, table: int = 1) -> dict | None:
    for g in _shop_goods():
        if _int(g.get("group")) == int(version) and _int(g.get("idx")) == int(idx) \
                and _int(g.get("table"), 1) == int(table):
            return g
    return None


def _shop_goods_for_group(group: int) -> list[dict]:
    return [g for g in _shop_goods() if _int(g.get("group")) == int(group)]


def _shop_state(data: dict) -> dict | None:
    s = data.get(SHOP_KEY)
    return s if isinstance(s, dict) else None


def _new_shop_state(data: dict, sch: dict, now: int) -> dict:
    version = _int(_shop_version_for_day(server_day(data, now)).get("group"), 201501)
    return {
        "id": SHOP_ID, "cycle_start": int(sch["cycle_start"]),
        "start_ts": int(sch["start_ts"]), "end_ts": int(sch["shop_end_ts"]),
        "preview_ts": int(sch["start_ts"]), "serial_no": int(sch["serial_no"]),
        "version": version, "exchange_data": {}, "is_free_exchange": False,
        "day_key": _utc_day(now), "claims": [], "history": [], "archived": False,
        "conversion_mail_id": 0, "converted_amount": 0, "converted_currency": 0,
        "created_ts": int(now), "updated_ts": int(now),
    }


def _ve_info_payload(s: dict) -> dict:
    ex = []
    for k, v in sorted((s.get("exchange_data") or {}).items(), key=lambda kv: _int(kv[0])):
        if _int(v) > 0:
            ex.append({"k": _int(k), "v": _int(v)})
    return {
        "id": SHOP_ID,
        "preview_ts": _int(s.get("preview_ts"), _int(s.get("start_ts"))),
        "start_ts": _int(s.get("start_ts")),
        "end_ts": _int(s.get("end_ts")),
        "exchange_data": ex,
        "version": _int(s.get("version"), 201501),
        "is_free_exchange": bool(s.get("is_free_exchange")),
    }


def _shop_summary(s: dict) -> dict:
    return {
        "cycle_start": _int(s.get("cycle_start")),
        "serial_no": _int(s.get("serial_no")),
        "version": _int(s.get("version")),
        "exchange_data": {str(k): _int(v) for k, v in (s.get("exchange_data") or {}).items()
                          if _int(v) > 0},
        "is_free_exchange": bool(s.get("is_free_exchange")),
        "conversion_mail_id": _int(s.get("conversion_mail_id")),
        "converted_amount": _int(s.get("converted_amount")),
        "converted_currency": _int(s.get("converted_currency")),
        "archived_ts": _int(s.get("updated_ts")),
    }


def _shop_reset_daily_limits(s: dict) -> bool:
    changed = False
    ex = s.get("exchange_data") or {}
    for g in _shop_goods_for_group(_int(s.get("version"), 201501)):
        if _int(g.get("limit_type")) == 1:
            key = str(_int(g.get("idx")))
            if key in ex:
                ex.pop(key, None)
                changed = True
    return changed


def _shop_convert_leftover_locked(st, now: int, cycle_start: int,
                                  reason: str, pushes: list | None = None) -> dict | None:
    have = _int(st.item_count(COIN))
    if have <= 0:
        return None
    sysc = _cfg_shop()
    ex = sysc.get("item_exchange") or [SHOP_CONVERT_ITEM, 1]
    item_id = _int(ex[0] if len(ex) > 0 else SHOP_CONVERT_ITEM, SHOP_CONVERT_ITEM)
    rate = max(1, _int(ex[1] if len(ex) > 1 else 1, 1))
    amount = have * rate
    mail_id = _int(sysc.get("mail_id"), 10116)
    life = _int(sysc.get("mail_life"), 2592000)
    sub_type = _int(sysc.get("mail_sub_type"), 116)
    st.add_item(COIN, -have)
    if pushes is not None:
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": COIN, "count": have}]}))
    rewards = [{"id": item_id, "count": amount}]
    mail = _append_mail_locked(
        st.data, now, mail_id, sub_type,
        "Sweet Dreams Shop Leftover Conversion",
        "Unused Rose Badges from the Sweet Dreams Shop were converted into items after the shop closed.",
        rewards, max(0, life),
        {"matching_pairs_shop_conversion": True, "mail_template_id": mail_id,
         "converted_currency": COIN, "converted_count": have,
         "converted_cycle_start": int(cycle_start),
         "conversion_reason": reason})
    st.audit("matching_pairs_shop_convert_mail", category="event",
             before={"currency": COIN, "item_count": have},
             after={"currency": COIN, "item_count": 0,
                    "mail_id": _int(mail.get("id")), "rewards": rewards},
             detail={"act_id": SHOP_ID, "mail_template_id": mail_id,
                     "sub_type": sub_type, "rate": [item_id, rate],
                     "cycle_start": int(cycle_start), "reason": reason,
                     "ledger_reason": "matching_pairs_shop_convert"})
    return mail


def _shop_archive_locked(st, s: dict, now: int, mail: dict | None,
                         reason: str) -> None:
    s["archived"] = True
    s["updated_ts"] = int(now)
    if mail:
        s["conversion_mail_id"] = _int(mail.get("id"))
        s["converted_amount"] = _int((mail.get("rewards") or [{}])[0].get("count"))
        s["converted_currency"] = _int(COIN)
    s["history"] = (s.get("history") or [])[-7:] + [_shop_summary(s)]
    st.audit("matching_pairs_shop_expire", category="event",
             before={"archived": False, "version": _int(s.get("version"))},
             after={"archived": True, "conversion_mail_id": _int(s.get("conversion_mail_id")),
                    "converted_amount": _int(s.get("converted_amount")),
                    "converted_currency": COIN},
             detail={"act_id": SHOP_ID, "cycle_start": _int(s.get("cycle_start")),
                     "version": _int(s.get("version")),
                     "exchange_data": dict(s.get("exchange_data") or {}),
                     "conversion_mail_id": _int(s.get("conversion_mail_id")),
                     "reason": reason})


def _shop_last_ended_start(data: dict, now: int) -> int | None:
    sc = (config().get("meta") or {}).get("schedule_estimated") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * 86400
    off = max(0, _int(sc.get("offset_days"), 18)) * 86400
    shop_days = max(1, _int(sc.get("shop_days"), 8)) * 86400
    anchor = _anchor(data, now)
    first_start = anchor + off
    if int(now) < first_start + shop_days:
        return None
    idx = (int(now) - first_start) // cyc
    start = first_start + idx * cyc
    if int(now) < start + shop_days:
        return None
    return int(start)


def _sync_shop_locked(st, now: int, pushes: list, emit_info: bool = True
                      ) -> tuple[dict | None, bool]:
    data = st.data
    sch = schedule(data, now)
    s = _shop_state(data)
    changed = False
    ve_dirty = False
    open_now = bool(sch.get("shop_open"))
    # archive/convert an expired existing state first
    if isinstance(s, dict) and not s.get("archived") and int(now) >= _int(s.get("end_ts"), 0) > 0:
        mail = _shop_convert_leftover_locked(st, now, _int(s.get("cycle_start")), "shop_expire", pushes)
        _shop_archive_locked(st, s, now, mail, "shop_expire")
        if mail:
            pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
        changed = True
    # a state from an older cycle while a new shop window is active
    if isinstance(s, dict) and not s.get("archived") and open_now \
            and _int(s.get("cycle_start")) != _int(sch.get("cycle_start")):
        mail = _shop_convert_leftover_locked(st, now, _int(s.get("cycle_start")), "shop_new_cycle", pushes)
        _shop_archive_locked(st, s, now, mail, "shop_new_cycle")
        if mail:
            pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
        changed = True
    if open_now and (not isinstance(s, dict) or s.get("archived")
                     or _int(s.get("cycle_start")) != _int(sch.get("cycle_start"))):
        s = _new_shop_state(data, sch, now)
        data[SHOP_KEY] = s
        changed = True
        st.audit("matching_pairs_shop_start", category="event",
                 after={"act_id": SHOP_ID, "serial_no": _int(s["serial_no"]),
                        "version": _int(s["version"]),
                        "start_ts": _int(s["start_ts"]), "end_ts": _int(s["end_ts"])},
                 detail={"act_id": SHOP_ID, "cycle_index": _int(sch["cycle_index"]),
                         "cycle_start": _int(sch["cycle_start"]),
                         "start_day": _int(sch["start_day"])})
        ve_dirty = True
    if open_now and isinstance(s, dict) and not s.get("archived") \
            and _int(s.get("cycle_start")) == _int(sch.get("cycle_start")):
        ver = _int(_shop_version_for_day(server_day(data, now)).get("group"), 201501)
        if _int(s.get("version")) != ver:
            s["version"] = ver
            s["exchange_data"] = {}
            s["is_free_exchange"] = False
            changed = True
            st.audit("matching_pairs_shop_version_change", category="event",
                     after={"version": ver, "cycle_start": _int(s.get("cycle_start"))},
                     detail={"act_id": SHOP_ID, "server_day": server_day(data, now)})
            ve_dirty = True
        today = _utc_day(now)
        if s.get("day_key") != today:
            s["day_key"] = today
            if _shop_reset_daily_limits(s):
                changed = True
            ve_dirty = True
        if _int(s.get("end_ts")) != _int(sch.get("shop_end_ts")):
            s["end_ts"] = _int(sch.get("shop_end_ts"))
            changed = True
        if changed:
            s["updated_ts"] = int(now)
    elif not open_now:
        # no state ever created: still convert leftover Rose Badges at close
        ended = _shop_last_ended_start(data, now)
        if ended is not None and _int(st.item_count(COIN)) > 0 \
                and not (isinstance(s, dict) and not s.get("archived")):
            mail = _shop_convert_leftover_locked(st, now, ended, "shop_expire_no_state", pushes)
            if mail:
                pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
                st.audit("matching_pairs_shop_expire", category="event",
                         after={"archived": True, "conversion_mail_id": _int(mail.get("id"))},
                         detail={"act_id": SHOP_ID, "cycle_start": int(ended),
                                 "conversion_mail_id": _int(mail.get("id")),
                                 "reason": "shop_expire_no_state"})
                changed = True
    if ve_dirty and emit_info and isinstance(s, dict) and not s.get("archived"):
        pushes.append(("notify_value_exchange_init", {"ve_info": _ve_info_payload(s)}))
    return s if (isinstance(s, dict) and not s.get("archived")) else None, changed


def _readonly_shop_ve_info(data: dict, now: int, sch: dict) -> dict:
    s = _shop_state(data)
    if not isinstance(s, dict) or s.get("archived") \
            or _int(s.get("cycle_start")) != _int(sch.get("cycle_start")):
        view = _new_shop_state(data, sch, now)
        return _ve_info_payload(view)
    view = copy.deepcopy(s)
    ver = _int(_shop_version_for_day(server_day(data, now)).get("group"), 201501)
    if _int(view.get("version")) != ver:
        view["version"] = ver
        view["exchange_data"] = {}
        view["is_free_exchange"] = False
    if view.get("day_key") != _utc_day(now):
        view["day_key"] = _utc_day(now)
        _shop_reset_daily_limits(view)
    return _ve_info_payload(view)


def _owned_dress(st, dress_id: int) -> bool:
    did = _int(dress_id)
    if did <= 0:
        return False
    if _int(st.item_count(did)) > 0:
        return True
    for key in ("skins", "dress", "dress_up", "dressup"):
        v = st.data.get(key)
        if isinstance(v, dict) and (str(did) in v or did in v):
            return True
        if isinstance(v, list) and did in [_int(x) for x in v
                                           if not isinstance(x, (dict, list))]:
            return True
    return False


def _limit_buy_completed(st, cond: list) -> bool:
    arr = [_int(x) for x in (cond or [])]
    pos = 0
    while pos < len(arr):
        typ = arr[pos]
        if typ in (67, 75):
            if pos + 1 >= len(arr):
                break
            pid = arr[pos + 1]
            hit = _owned_dress(st, pid) if typ == 67 else (_int(st.item_count(pid)) > 0)
            if hit:
                return True
            pos += 2
        else:
            break
    return False


def _exchange_fn(st, s, now, req, pushes):
    count = _int(req.get("count"), 0)
    idx = _int(req.get("idx"))
    if count <= 0:
        return ok(code=E_COND), False, []
    version = _int(s.get("version"), 201501)
    row = _shop_goods_row(version, idx, 1)
    if row is None:
        return ok(code=E_COND), False, []
    if _limit_buy_completed(st, row.get("limit_buy") or []):
        return ok(code=E_COND), False, []
    ex = s.setdefault("exchange_data", {})
    key = str(idx)
    used = _int(ex.get(key), 0)
    limit = _int(row.get("limit_num"), 0)
    remain = limit - used
    if remain <= 0 or count > remain:
        return ok(code=E_NUM_OVER), False, []
    currency = _int(row.get("currency"), COIN)
    price = _int(row.get("price"), 0)
    cost = price * count
    have = _int(st.item_count(currency))
    if have < cost:
        return ok(code=E_ITEM), False, []
    before = {"idx": idx, "version": version, "exchange_times": used,
              "currency": currency, "item_count": have,
              "is_free_exchange": bool(s.get("is_free_exchange"))}
    if cost > 0:
        st.add_item(currency, -cost)
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": currency, "count": cost}]}))
    item_id = _int(row.get("item_id"))
    item_num = max(1, _int(row.get("item_num"), 1))
    total_item = item_num * count
    _grant_locked(st, [[item_id, total_item]], "matching_pairs_shop_buy", pushes)
    ex[key] = used + count
    claims = s.setdefault("claims", [])
    claims.append({"type": "exchange", "idx": idx, "count": count,
                   "version": version, "currency": currency, "cost": cost,
                   "item_id": item_id, "item_num": item_num,
                   "total_item": total_item, "ts": int(now)})
    del claims[:-200]
    st.audit("matching_pairs_shop_buy", category="event", before=before,
             after={"idx": idx, "exchange_times": used + count,
                    "currency": currency, "item_count": st.item_count(currency),
                    "version": version},
             detail={"act_id": SHOP_ID, "version": version, "idx": idx,
                     "count": count, "currency": currency, "price": price,
                     "cost": cost, "item_id": item_id, "item_num": item_num,
                     "total_item": total_item, "rewards":
                     [{"id": item_id, "count": total_item}],
                     "limit_num": limit, "limit_type": _int(row.get("limit_type")),
                     "ledger_reason": "matching_pairs_shop_buy"})
    return ok(code=0), True, []


def _free_exchange_fn(st, s, now, req, pushes):
    # good_value has table 1 only for 2702015: no table 2 free exchange rows
    return ok(code=E_COND), False, []


# ---------------------------------------------------------------------------
# emit / handlers / legacy delegation
# ---------------------------------------------------------------------------

def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[matching_pairs push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass


def _legacy(name: str, srv, conn, req):
    fn = _PREV.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok(code=E_COND)


def _run_event(srv, conn, name: str, req, allow_grace: bool):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    req = req or {}
    if _int(req.get("id")) != ACTIVITY_ID:
        return ok(code=E_COND)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    resp = ok(code=E_COND)
    changed = False
    with st.lock:
        cur, ch = _maintain_event_locked(st, now, pushes, emit_info=True)
        changed = changed or ch
        if isinstance(cur, dict) and not cur.get("archived"):
            in_main = _int(cur.get("start_ts")) <= now < _int(cur.get("end_ts"))
            in_grace = _int(cur.get("end_ts")) <= now < _int(cur.get("real_end_ts"))
            if in_main or (allow_grace and in_grace):
                fn = _EVENT_FNS[name][0]
                resp, mutated = fn(st, cur, now, req, pushes)
                if mutated:
                    cur["updated_ts"] = int(now)
                    changed = True
            else:
                resp = ok(code=E_COND)
        if changed:
            _ensure_root(data)["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _run_shop(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data) or _int((req or {}).get("id")) != SHOP_ID:
        return _legacy(name, srv, conn, req)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        if not sch.get("shop_open"):
            resp = ok(code=E_COND)
            changed = False
        else:
            s, changed = _sync_shop_locked(st, now, pushes, emit_info=True)
            if isinstance(s, dict) and not s.get("archived"):
                resp, mutated, extra = fn(st, s, now, req or {}, pushes)
                pushes.extend(extra or [])
                if mutated or changed:
                    s["updated_ts"] = int(now)
                    changed = True
            else:
                resp = ok(code=E_COND)
        if changed:
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _mk_event_handler(name: str, allow_grace: bool):
    def _h(srv, conn, req):
        return _run_event(srv, conn, name, req, allow_grace)
    _h.__name__ = "h_" + name[len("req_"):]
    return _h


def _mk_cheat_handler(name: str):
    def _h(srv, conn, req):
        if _natural(srv.state.data):
            return ok(code=E_COND)
        return _legacy(name, srv, conn, req)
    _h.__name__ = "h_" + name[len("req_"):]
    return _h


h_start = features.handler("req_matching_pairs_start")(
    _mk_event_handler("req_matching_pairs_start", False))
h_box_claim = features.handler("req_matching_pairs_box_claim")(
    _mk_event_handler("req_matching_pairs_box_claim", True))
h_task_claim = features.handler("req_matching_pairs_task_claim")(
    _mk_event_handler("req_matching_pairs_task_claim", True))
h_consume_claim = features.handler("req_matching_pairs_consume_claim")(
    _mk_event_handler("req_matching_pairs_consume_claim", True))
h_task_watch = features.handler("req_matching_pairs_task_watch")(
    _mk_event_handler("req_matching_pairs_task_watch", True))
h_task_watch_rsp = features.handler("req_matching_pairs_task_watch_rsp")(
    _mk_event_handler("req_matching_pairs_task_watch_rsp", True))
h_guide_finish = features.handler("req_matching_pairs_guide_finish")(
    _mk_event_handler("req_matching_pairs_guide_finish", True))
h_card_flip = features.handler("req_matching_pairs_card_flip")(
    _mk_event_handler("req_matching_pairs_card_flip", True))
h_card_claim = features.handler("req_matching_pairs_card_claim")(
    _mk_event_handler("req_matching_pairs_card_claim", True))
h_record = features.handler("req_matching_pairs_record")(
    _mk_event_handler("req_matching_pairs_record", True))
h_summary = features.handler("req_matching_pairs_summary")(
    _mk_event_handler("req_matching_pairs_summary", True))
h_free_reward = features.handler("req_matching_pairs_free_reward")(
    _mk_event_handler("req_matching_pairs_free_reward", True))
h_kingdom_records = features.handler("req_matching_pairs_get_kingdom_records")(
    _mk_event_handler("req_matching_pairs_get_kingdom_records", True))

for _cname in CHEAT_REQ_NAMES:
    globals()["h_" + _cname[len("req_"):]] = features.handler(_cname)(
        _mk_cheat_handler(_cname))


@features.handler("req_value_exchange_exchange")
def h_exchange(srv, conn, req):
    return _run_shop(srv, conn, "req_value_exchange_exchange", req, _exchange_fn)


@features.handler("req_value_exchange_free_exchange")
def h_free_exchange(srv, conn, req):
    return _run_shop(srv, conn, "req_value_exchange_free_exchange", req, _free_exchange_fn)


# ---------------------------------------------------------------------------
# login init / tick
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only login pushes: notify_matching_pairs_info (main window or
    grace with existing state) and notify_value_exchange_init (2702015)."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    if not _natural(data):
        return []
    sch = schedule(data, now)
    out: list[tuple[str, dict]] = []
    root = data.get(STATE_KEY) if isinstance(data.get(STATE_KEY), dict) else None
    cur = root.get("current") if isinstance(root, dict) else None
    existing = (isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("cycle_start")) == _int(sch.get("cycle_start")))
    if sch.get("active") or (sch.get("grace") and existing):
        if existing:
            view = copy.deepcopy(cur)
            inter = _interation_for_day(server_day(data, now))
            view["interation_idx"] = _int(inter.get("idx"), 1)
            view["drop_id"] = _int(inter.get("drop_id"), 801703)
            if view.get("day_key") != _utc_day(now):
                # read-only day rollover view: reset daily task view
                view["day_key"] = _utc_day(now)
                view["task_progress"] = {"lucky": 0, "rounds": 0}
                view["task_claimed"] = {}
                view["task_reddot"] = False
                view["task_watching"] = False
                view["task_watch_pending"] = False
        else:
            view = _new_view_current(data, sch, now)
        if view.get("archived"):
            view["archived"] = False
        out.append(("notify_matching_pairs_info", _info_payload(view, data, now)))
    if sch.get("shop_open"):
        out.append(("notify_value_exchange_init",
                    {"ve_info": _readonly_shop_ve_info(data, now, sch)}))
    return out


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    proto_now = str((getattr(st, "_ctx", None) or {}).get("proto") or "")
    is_login = proto_now in ("req_loaddata", "loginauth")
    saved = False
    with st.lock:
        cur, ch = _maintain_event_locked(st, now, pushes, emit_info=not is_login)
        if ch:
            changed = True
        s, schg = _sync_shop_locked(st, now, pushes, emit_info=not is_login)
        if schg:
            changed = True
        if changed:
            _ensure_root(data)["updated_ts"] = int(now)
            st.save()
            saved = True
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return bool(changed or pushes)
