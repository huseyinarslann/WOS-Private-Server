"""Mia's Fortune / Divination Room (Fortune Card, activity 2703001, type 2703).

Config: tools/fortune_card_config.json (gen_fortune_card_config.py) from client
v1.35.46 Lua configs:
  * activity_prefab[2703001]: duration [172800, 0] = 2 days.
  * systemconfig.fortune_card: cost_item 600029 (Fortune Token), number 2,
    resources_id 711, record_max_number 100, broadcast_number 50, mail 10034,
    first_grand_prize_probability [nil,nil,10,20,40,100].
  * systemconfig_client.fortune_card: record_limit 10, reward_number
    [3,2,1,1,1,1] (3 cards Pool I, 2 Pool II, 1 each Pool III..VI).
  * fortune_card_conf 8 calendar rows: group 1 (rows 1..2) and groups
    101..106 (rows 3..8).
  * fortune_card_ticket: opened count 0..9 -> draw cost 1/2/3/4/6/8/12/15/
    20/25 tokens, reset cost 15/14/13/10/6/5/4/3/2/1.
  * fortune_card_gift: daily free gift 600029 x1, 100013 x10, 100023 x10,
    100033 x2, 100043 x1.
  * fortune_card_extra_reward: per group token-spend boxes at 20/100/250/750.
  * fortune_card_choose_reward 28 wish rewards (id 10001..10028, 4 per
    group, item [id, count]).
  * fortune_card_random_pool 190 rows: stage pools keyed by
    (group, reward_group_c 1..6), rate_c sums 10000 per pool; reward_type 2
    rows are multipliers (2/3/4/5) that add together and apply to the next
    reward (used up afterwards).
  * fortune_card_reward 70 rows (10 per group): 9 side-reward stages + 1
    type=2 wish row; rate_c = wish position probability (sum 10000).
  * daily_integral_reward active_reward_client: 2703001 -> 600029 x1/1/1/
    2/2/5/10 at integral 40/80/120/160/215/270/325 (daily chest ticket hook).

Schedule (ESTIMATED; official cadence monthly 2 days): weekly Saturday
00:00 UTC -> Monday 00:00 UTC (48h open window, rest of week closed).
Version group (ESTIMATED): group 1 below Fire Crystal Age (Furnace < 31);
with Furnace >= 31 era thresholds [155,225,323,491,701,900] server days map
to groups 101..106.

State data["fortune_card"]:
  id, cycle_start, serial_no, start_ts, end_ts, version, grand_award_idx,
  reward_pool{card_pos: reward_idx}, geted_reward_pool, geted_multiple,
  multiple, cost_num, extra_reward{consume: True}, client_flag,
  daily_reward_ts, round_seq, records, next_record_id, watch_record_id,
  watch_until, last_npc_record_ts.

Handlers: 7 endpoints (restart/open/extra_reward/set_flag/get_daily_free_gift
/watch + rsp watch) + notify_fortune_card_init/reward_pool/winning_records.
Legacy (no natural_start) delegates to features_more.  Natural gate:
Furnace >= 6 plus the open Saturday-Monday window; otherwise 3503 with no
state/audit.  Rewards are granted through experts._grant_pairs (resource
ledger + backpack) and every mutation is saved and audited.  Daily integral
chests grant Fortune Tokens through fortune_card.on_daily_box (called from
daily.grant_boxes).
"""
from __future__ import annotations

import hashlib
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

ACTIVITY_ID = 2703001
ACTIVITY_TYPE = 2703
TICKET_ITEM = 600029
MIN_FURNACE = 6
CYCLE_DAYS = 7
OPEN_SECONDS = 172800
NPC_INTERVAL = 30
NPC_NAMES = ("Mia", "Ragnar", "Astrid", "Bjorn", "Freya", "Ivar", "Sigrid",
             "Leif", "Nadia", "Ulf", "Kara", "Ylva", "Hakon", "Revna")

REQ_NAMES = (
    "req_fortune_card_restart", "req_fortune_card_extra_reward",
    "req_fortune_card_open", "req_fortune_card_set_flag",
    "req_fortune_card_get_daily_free_gift",
    "watch_fortune_card_winning_info", "rsp_watch_fortune_card_winning_info",
)

_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_IDX = None


# ---------------------------------------------------------------------------
# config / helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "fortune_card_config.json"
        _CFG = __import__("json").loads(p.read_text("utf-8"))
    return _CFG


def _sys() -> dict:
    return config().get("system") or {}


def _err(name: str, default: int = 3503) -> int:
    return int((config().get("errors") or {}).get(name) or default)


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


def _pairs_list(mapping: dict) -> list[dict]:
    out = []
    for k in sorted(mapping, key=lambda x: int(x)):
        out.append({"k": int(k), "v": mapping[k]})
    return out


def _flat_pairs(flat) -> list[list[int]]:
    raw = list(flat or [])
    out = []
    for i in range(0, len(raw) - 1, 2):
        iid, cnt = _int(raw[i]), _int(raw[i + 1])
        if iid > 0 and cnt > 0:
            out.append([iid, cnt])
    return out


def _indexes() -> dict:
    global _IDX
    if _IDX is not None:
        return _IDX
    cfg = config()
    pool_by: dict[tuple[int, int], list[dict]] = {}
    for row in cfg.get("random_pool") or []:
        for g in row.get("group") or []:
            pool_by.setdefault((int(g), int(row.get("reward_group_c") or 0)), []).append(row)
    reward_by: dict[int, list[dict]] = {}
    for row in cfg.get("reward") or []:
        reward_by.setdefault(int(row.get("group") or 0), []).append(row)
    choose_by: dict[int, list[str]] = {}
    for cid, row in (cfg.get("choose_reward") or {}).items():
        choose_by.setdefault(int(row.get("group") or 0), []).append(str(cid))
    for g in choose_by:
        choose_by[g].sort(key=lambda cid: (int(cfg["choose_reward"][cid]["sort"]), int(cid)))
    extra_by: dict[int, list[dict]] = {}
    for g, rows in (cfg.get("extra_reward") or {}).items():
        extra_by[int(g)] = list(rows)
    _IDX = {"pool_by": pool_by, "reward_by": reward_by,
            "choose_by": choose_by, "extra_by": extra_by}
    return _IDX


def _weighted_pick(rng: random.Random, rows: list[dict], key: str = "rate_c") -> dict:
    total = 0.0
    for r in rows:
        total += max(0.0001, float(r.get(key) or 0))
    x = rng.random() * total
    acc = 0.0
    for r in rows:
        acc += max(0.0001, float(r.get(key) or 0))
        if x <= acc:
            return r
    return rows[-1]


# ---------------------------------------------------------------------------
# schedule / eligibility / version
# ---------------------------------------------------------------------------

def cycle_for(now: int | None = None, data: dict | None = None) -> dict:
    """Weekly Saturday 00:00 UTC anchor, open for 48h (estimated)."""
    now = _now() if now is None else int(now)
    if data is not None and event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        return {"id": ACTIVITY_ID, "start": int(start), "end": int(end),
                "cycle_start": int(start), "cycle_end": int(end),
                "open": True, "serial_no": 1}
    day = now - (now % 86400)
    wd = time.gmtime(now).tm_wday  # Mon=0 .. Sun=6
    sat = day - ((wd - 5) % 7) * 86400
    end = sat + OPEN_SECONDS
    return {
        "id": ACTIVITY_ID, "start": int(sat), "end": int(end),
        "cycle_start": int(sat), "cycle_end": int(sat + CYCLE_DAYS * 86400),
        "open": bool(sat <= now < end),
        "serial_no": int(sat // (CYCLE_DAYS * 86400)),
    }


def eligible(data: dict, now: int | None = None) -> bool:
    if not _natural(data):
        return False
    if event_force.enabled(data):
        return True
    return _furnace_lv(data) >= MIN_FURNACE


def version_for(data: dict, now: int | None = None) -> int:
    """Wish-reward group (1 or 101..106).  Group 1 below Fire Crystal Age
    (Furnace < 31); Furnace >= 31 uses server-day era thresholds."""
    pol = config().get("version_policy") or {}
    if _furnace_lv(data) < _int(pol.get("fc_furnace_lv"), 31):
        return 1
    sd = _server_day(data, now)
    groups = pol.get("era_groups") or [101]
    grp = _int(groups[0], 101)
    for day, g in zip(pol.get("era_days") or [], groups):
        if sd >= _int(day):
            grp = _int(g, grp)
    return grp


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _blank_res() -> dict:
    return {"pushes": [], "res_add": [], "bag_add": [], "bag_del": [], "dirty": False}


def _new_state(data: dict, cyc: dict, now: int, prev: dict | None = None) -> dict:
    version = version_for(data, now)
    prev = prev if isinstance(prev, dict) else {}
    return {
        "id": ACTIVITY_ID, "cycle_start": int(cyc["cycle_start"]),
        "serial_no": int(cyc["serial_no"]), "start_ts": int(cyc["start"]),
        "end_ts": int(cyc["end"]), "version": int(version),
        "grand_award_idx": 0, "reward_pool": {}, "geted_reward_pool": {},
        "geted_multiple": {}, "multiple": 1, "cost_num": 0,
        "extra_reward": {}, "client_flag": False, "daily_reward_ts": 0,
        "round_seq": 0, "records": [], "watch_record_id": 0,
        "watch_until": 0, "last_npc_record_ts": int(now),
        "next_record_id": max(1, _int(prev.get("next_record_id"), 1)),
        "_pending": [],
    }


def _ensure_state_locked(st, now: int) -> tuple[dict, dict, bool]:
    data = st.data
    cyc = cycle_for(now, data)
    s = data.get("fortune_card")
    if not isinstance(s, dict):
        s = _new_state(data, cyc, now)
        data["fortune_card"] = s
        try:
            st.audit("fortune_card_state_create", category="event",
                     after={"cycle_start": s["cycle_start"], "version": s["version"]})
        except Exception:  # noqa: BLE001
            pass
        return s, cyc, True
    if _int(s.get("cycle_start")) != _int(cyc["cycle_start"]):
        s2 = _new_state(data, cyc, now, prev=s)
        data["fortune_card"] = s2
        try:
            st.audit("fortune_card_cycle_rollover", category="event",
                     before={"cycle_start": s.get("cycle_start")},
                     after={"cycle_start": s2["cycle_start"], "version": s2["version"]})
        except Exception:  # noqa: BLE001
            pass
        return s2, cyc, True
    return s, cyc, False


def _fc_info(s: dict) -> dict:
    return {
        "id": ACTIVITY_ID, "start_ts": _int(s.get("start_ts")),
        "end_ts": _int(s.get("end_ts")), "version": _int(s.get("version"), 1),
        "reward_pool": _pairs_list({k: _int(v) for k, v in (s.get("reward_pool") or {}).items()}),
        "geted_reward_pool": _pairs_list({k: _int(v) for k, v in (s.get("geted_reward_pool") or {}).items()}),
        "multiple": _int(s.get("multiple"), 1),
        "cost_num": _int(s.get("cost_num")),
        "extra_reward": [{"k": int(k), "v": True} for k in
                         sorted((s.get("extra_reward") or {}), key=lambda x: int(x))
                         if s["extra_reward"][k]],
        "client_flag": bool(s.get("client_flag")),
        "daily_reward_ts": _int(s.get("daily_reward_ts")),
        "geted_multiple": _pairs_list({k: _int(v) for k, v in (s.get("geted_multiple") or {}).items()}),
    }


# ---------------------------------------------------------------------------
# pool building
# ---------------------------------------------------------------------------

def _build_pool_locked(s: dict, rng: random.Random) -> dict:
    """Build the 10-card board: wish at a weighted position (fortune_card_
    reward rate_c), 9 side rewards = reward_number [3,2,1,1,1,1] from stage
    pools (random_pool weighted by rate_c)."""
    cfg = config()
    idx = _indexes()
    version = _int(s.get("version"), 1)
    wish = _int(s.get("grand_award_idx"))
    rows = idx["reward_by"].get(version) or []
    if not rows:
        raise ValueError("fortune_card reward rows missing for group %r" % version)
    wish_row = _weighted_pick(rng, rows, "rate_c")
    wish_pos = _int(wish_row.get("slot"), 1)
    if wish_pos < 1 or wish_pos > 10:
        wish_pos = 1
    counts = cfg.get("client", {}).get("reward_number") or [3, 2, 1, 1, 1, 1]
    stage_rows = idx["reward_by"].get(version) or []
    # stage order/counts from config reward_number (3,2,1,1,1,1)
    side: list[int] = []
    for stage, cnt in enumerate(counts, 1):
        pool = idx["pool_by"].get((version, stage)) or []
        if not pool:
            raise ValueError("fortune_card pool missing group=%r stage=%r" % (version, stage))
        for _ in range(int(cnt)):
            row = _weighted_pick(rng, pool, "rate_c")
            side.append(int(row["id"]))
    # ensure exactly 9 side rewards (if reward_number differs, pad/trim)
    while len(side) < 9:
        pool = idx["pool_by"].get((version, 1)) or []
        side.append(int(_weighted_pick(rng, pool, "rate_c")["id"]))
    side = side[:9]
    rng.shuffle(side)
    positions = [p for p in range(1, 11) if p != wish_pos]
    pool = {str(wish_pos): int(wish)}
    for pos, rid in zip(positions, side):
        pool[str(pos)] = int(rid)
    return {str(k): int(pool[str(k)]) for k in range(1, 11)}


def _ticket_row(opened: int) -> dict:
    return (config().get("tickets") or {}).get(str(int(opened))) or {"draw": 0, "reset": 0}


def _grant_locked(st, res: dict, flat_pairs, reason: str) -> list[dict]:
    pairs = _flat_pairs(flat_pairs) if flat_pairs and all(
        isinstance(x, (int, float)) for x in flat_pairs) else list(flat_pairs or [])
    if not pairs:
        return []
    out, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    res["res_add"].extend(res_add or [])
    res["bag_add"].extend(bag_add or [])
    res["dirty"] = True
    return out


# ---------------------------------------------------------------------------
# handler plumbing
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok()


def _emit(srv, conn, res: dict) -> None:
    for name, data in res.get("pushes") or []:
        push(srv, conn, name, data)
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": res["bag_del"]})


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    now = _now()
    data = st.data
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    cyc = cycle_for(now, data)
    if not eligible(data, now) or not cyc["open"]:
        return ok(code=3503)
    res = _blank_res()
    with st.lock:
        s, cyc2, changed = _ensure_state_locked(st, now)
        mutated = bool(changed)
        resp, m2 = fn(st, s, cyc2, now, req or {}, res)
        mutated = mutated or bool(m2) or bool(res.get("dirty"))
        if mutated or res["pushes"] or res["res_add"] or res["bag_add"] or res["bag_del"]:
            st.save()
    _emit(srv, conn, res)
    return resp


def _id_ok(req: dict) -> bool:
    rid = _int((req or {}).get("id"))
    return rid in (0, ACTIVITY_ID)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

@features.handler("req_fortune_card_restart")
def h_restart(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=3503), False
        ga = _int(req.get("grand_award_idx"))
        row = (config().get("choose_reward") or {}).get(str(ga))
        if not row or _int(row.get("group")) != _int(s.get("version"), 1):
            return ok(code=3503), False
        opened = len(s.get("geted_reward_pool") or {})
        first = not (s.get("reward_pool") or s.get("geted_reward_pool"))
        have_prize = any(_int(v) >= 10000 for v in (s.get("geted_reward_pool") or {}).values())
        cost = 0 if (first or have_prize) else _int(_ticket_row(opened).get("reset"))
        if cost > 0:
            if st.item_count(TICKET_ITEM) < cost:
                return ok(code=51), False
            st.add_item(TICKET_ITEM, -cost)
            res["bag_del"].append({"id": TICKET_ITEM, "count": cost})
        s["grand_award_idx"] = int(ga)
        s["cost_num"] = _int(s.get("cost_num")) + cost
        s["round_seq"] = _int(s.get("round_seq")) + 1
        rng = _rng("fortune_pool", cyc["start"], s.get("serial_no"), s["round_seq"],
                   _uid(st.data), now, ga)
        pool = _build_pool_locked(s, rng)
        s["reward_pool"] = pool
        s["geted_reward_pool"] = {}
        s["geted_multiple"] = {}
        s["multiple"] = 1
        s["client_flag"] = False
        res["pushes"].append(("notify_fortune_card_reward_pool", {
            "reward_pool": _pairs_list(pool)}))
        try:
            st.audit("fortune_card_restart", category="event",
                     before={"opened": opened, "have_prize": have_prize, "cost_num": _int(s["cost_num"]) - cost},
                     after={"grand_award_idx": int(ga), "version": _int(s.get("version"), 1),
                            "round_seq": s["round_seq"], "cost_num": _int(s["cost_num"]),
                            "pool": pool},
                     detail={"cost_tickets": cost, "first_set": bool(first)})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_fortune_card_restart", req, fn)


@features.handler("req_fortune_card_open")
def h_open(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=3503), False
        card = _int(req.get("card_idx"))
        if card < 1 or card > 10:
            return ok(code=3503), False
        key = str(card)
        pool = s.get("reward_pool") or {}
        if not pool or key not in pool or key in (s.get("geted_reward_pool") or {}):
            return ok(code=3503), False
        opened = len(s.get("geted_reward_pool") or {})
        if opened >= 10:
            return ok(code=3503), False
        cost = _int(_ticket_row(opened).get("draw"))
        if st.item_count(TICKET_ITEM) < cost:
            return ok(code=51), False
        if cost > 0:
            st.add_item(TICKET_ITEM, -cost)
            res["bag_del"].append({"id": TICKET_ITEM, "count": cost})
            s["cost_num"] = _int(s.get("cost_num")) + cost
        idx_val = _int(pool.pop(key))
        old_mult = max(1, _int(s.get("multiple"), 1))
        new_mult = 1
        reward_desc = None
        grant = None
        if idx_val >= 10000:
            row = (config().get("choose_reward") or {}).get(str(idx_val))
            if not row:
                pool[key] = idx_val
                return ok(code=3503), False
            iid, base = _int(row["item"][0]), _int(row["item"][1])
            cnt = max(1, base * old_mult)
            grant = [iid, cnt]
            reward_desc = {"kind": "wish", "item_id": iid, "base": base,
                           "count": cnt, "multiple": old_mult}
            new_mult = 1
        else:
            rows = config().get("random_pool") or []
            if idx_val < 1 or idx_val > len(rows):
                pool[key] = idx_val
                return ok(code=3503), False
            row = rows[idx_val - 1]
            if _int(row.get("reward_type"), 1) == 2:
                m = _int((row.get("reward") or [0])[0])
                if m <= 0:
                    m = 2
                new_mult = m if old_mult == 1 else old_mult + m
                reward_desc = {"kind": "multiplier", "add": m,
                               "old": old_mult, "new": new_mult}
            else:
                rw = row.get("reward") or [0, 0]
                iid, base = _int(rw[0]), _int(rw[1]) if len(rw) > 1 else 1
                cnt = max(1, base * old_mult)
                grant = [iid, cnt]
                reward_desc = {"kind": "item", "item_id": iid, "base": base,
                               "count": cnt, "multiple": old_mult}
                new_mult = 1
        if grant:
            _grant_locked(st, res, [grant], "fortune_card_open_reward")
        s.setdefault("geted_reward_pool", {})[key] = idx_val
        s.setdefault("geted_multiple", {})[key] = old_mult
        s["multiple"] = new_mult
        record = None
        if idx_val >= 10000 and reward_desc:
            abbr = ""
            try:
                ab = ((st.data.get("alliance") or {}).get("abbr") or "")
                abbr = str(ab)
            except Exception:  # noqa: BLE001
                abbr = ""
            rid = max(1, _int(s.get("next_record_id"), 1))
            s["next_record_id"] = rid + 1
            record = {
                "uid": _uid(st.data), "item_id": _int(reward_desc["item_id"]),
                "item_count": _int(reward_desc["count"]), "open_num": opened + 1,
                "multiple": old_mult, "record_ts": int(now), "record_id": rid,
                "nick_name": str(st.data.get("nickname") or "Chief"), "abbr": abbr,
            }
            recs = s.setdefault("records", [])
            recs.insert(0, record)
            max_rec = max(10, _int(_sys().get("record_max_number"), 100))
            del recs[max_rec:]
            res["pushes"].append(("notify_fortune_card_winning_records", {
                "id": ACTIVITY_ID, "records": [record]}))
        try:
            st.audit("fortune_card_open", category="event",
                     before={"card_idx": card, "opened": opened, "multiple": old_mult,
                             "cost_num": _int(s.get("cost_num")) - cost},
                     after={"idx": idx_val, "multiple": new_mult,
                            "cost_num": _int(s.get("cost_num")),
                            "geted": len(s["geted_reward_pool"])},
                     detail={"cost_tickets": cost, "reward": reward_desc,
                             "wish": bool(idx_val >= 10000),
                             "record_id": record["record_id"] if record else 0})
        except Exception:  # noqa: BLE001
            pass
        return ok(idx=idx_val, multiple=new_mult), True
    return _run(srv, conn, "req_fortune_card_open", req, fn)


@features.handler("req_fortune_card_extra_reward")
def h_extra_reward(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=3503), False
        consume = _int(req.get("cost_num"))
        rows = _indexes()["extra_by"].get(_int(s.get("version"), 1)) or []
        row = next((x for x in rows if _int(x.get("consume")) == consume), None)
        if row is None:
            return ok(code=3503), False
        claimed = s.setdefault("extra_reward", {})
        if claimed.get(str(consume)):
            return ok(code=_err("fortune_card_already_get", 10151)), False
        if _int(s.get("cost_num")) < consume:
            return ok(code=3503), False
        claimed[str(consume)] = True
        pairs = [[_int(x[0]), _int(x[1])] for x in (row.get("reward") or [])]
        out = _grant_locked(st, res, pairs, "fortune_card_extra_reward")
        try:
            st.audit("fortune_card_extra_reward", category="event",
                     after={"consume": consume, "reward": out},
                     detail={"cost_num": _int(s.get("cost_num")),
                             "version": _int(s.get("version"), 1)})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_fortune_card_extra_reward", req, fn)


@features.handler("req_fortune_card_set_flag")
def h_set_flag(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=3503), False
        flag = bool(req.get("flag"))
        s["client_flag"] = flag
        try:
            st.audit("fortune_card_set_flag", category="event",
                     detail={"flag": flag, "client_flag": flag})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_fortune_card_set_flag", req, fn)


@features.handler("req_fortune_card_get_daily_free_gift")
def h_daily_free_gift(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(code=3503), False
        day = int(now) // 86400
        last = _int(s.get("daily_reward_ts"))
        if last > 0 and int(last) // 86400 == day:
            return ok(code=_err("fortune_card_already_get", 10151)), False
        gift = config().get("gift") or {}
        pairs = [[_int(x[0]), _int(x[1])] for x in (gift.get("free_gift") or [])]
        out = _grant_locked(st, res, pairs, "fortune_card_daily_gift")
        s["daily_reward_ts"] = int(now)
        try:
            st.audit("fortune_card_daily_gift", category="event",
                     before={"daily_reward_ts": last},
                     after={"daily_reward_ts": int(now), "reward": out})
        except Exception:  # noqa: BLE001
            pass
        return ok(), True
    return _run(srv, conn, "req_fortune_card_get_daily_free_gift", req, fn)


@features.handler("watch_fortune_card_winning_info")
def h_watch(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(), False
        after = _int(req.get("record_id"))
        s["watch_record_id"] = after
        s["watch_until"] = int(now) + 300
        recs = [r for r in (s.get("records") or []) if _int(r.get("record_id")) > after]
        recs.sort(key=lambda r: _int(r.get("record_id")))
        limit = max(1, _int(config().get("client", {}).get("record_limit"), 10))
        recs = recs[-limit:]
        if recs:
            res["pushes"].append(("notify_fortune_card_winning_records", {
                "id": ACTIVITY_ID, "records": recs}))
        return ok(), True
    return _run(srv, conn, "watch_fortune_card_winning_info", req, fn)


@features.handler("rsp_watch_fortune_card_winning_info")
def h_rsp_watch(srv, conn, req):
    def fn(st, s, cyc, now, req, res):
        if not _id_ok(req):
            return ok(), False
        s["watch_until"] = int(now) + 300
        return ok(), True
    return _run(srv, conn, "rsp_watch_fortune_card_winning_info", req, fn)


# ---------------------------------------------------------------------------
# init push / tick / daily chest hook
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_fortune_card_init while the natural account is
    eligible (Furnace >= 6) and the Saturday-Monday window is open."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    if not eligible(data, now):
        return []
    cyc = cycle_for(now, data)
    if not cyc["open"]:
        return []
    existing = data.get("fortune_card")
    if isinstance(existing, dict) and _int(existing.get("cycle_start")) == _int(cyc["cycle_start"]):
        s = existing
    else:
        s = _new_state(data, cyc, now, prev=existing if isinstance(existing, dict) else None)
    return [("notify_fortune_card_init", {"fc_info": _fc_info(s)})]


def _npc_record_locked(st, s, now: int) -> dict:
    version = _int(s.get("version"), 1)
    choices = _indexes()["choose_by"].get(version) or []
    rid = max(1, _int(s.get("next_record_id"), 1))
    s["next_record_id"] = rid + 1
    rng = _rng("fortune_npc_rec", s.get("cycle_start"), rid, int(now) // NPC_INTERVAL)
    cid = choices[rng.randrange(len(choices))] if choices else "10001"
    row = (config().get("choose_reward") or {}).get(cid) or {"item": [500240, 12]}
    base = _int(row["item"][1])
    mult = 1 if rng.random() < 0.72 else (2 if rng.random() < 0.6 else 3)
    uid = 8400000 + (rid * 7919 + int(s.get("serial_no") or 0) * 104729) % 500000
    if uid == _uid(st.data):
        uid += 1
    return {
        "uid": int(uid), "item_id": _int(row["item"][0]),
        "item_count": base * mult, "open_num": 1 + rng.randrange(10),
        "multiple": mult, "record_ts": int(now), "record_id": rid,
        "nick_name": NPC_NAMES[rng.randrange(len(NPC_NAMES))], "abbr": "",
    }


def tick(srv, conn, now: int | None = None) -> bool:
    """Periodic NPC winning-record feed while the event window is open and a
    client is watching (watch_fortune_card_winning_info / rsp).  Time uses
    _now() (tests patch)."""
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    cur = _now()
    if not eligible(data, cur):
        return False
    cyc = cycle_for(cur, data)
    if not cyc["open"]:
        return False
    res = _blank_res()
    with st.lock:
        s, _c, changed = _ensure_state_locked(st, cur)
        mutated = bool(changed)
        last = _int(s.get("last_npc_record_ts"))
        if _int(s.get("watch_until")) > cur and cur - last >= NPC_INTERVAL:
            rec = _npc_record_locked(st, s, cur + 1)
            recs = s.setdefault("records", [])
            recs.insert(0, rec)
            max_rec = max(10, _int(_sys().get("record_max_number"), 100))
            del recs[max_rec:]
            s["last_npc_record_ts"] = int(cur)
            res["pushes"].append(("notify_fortune_card_winning_records", {
                "id": ACTIVITY_ID, "records": [rec]}))
            mutated = True
        if mutated:
            st.save()
    _emit(srv, conn, res)
    return bool(res["pushes"])


def on_daily_box(st, box: dict, now: int | None = None) -> int:
    """Hook called from daily.grant_boxes: an active Fortune Card event pays
    Fortune Tokens (600029) per daily integral chest per active_reward_client
    (40->1, 80->1, 120->1, 160->2, 215->2, 270->5, 325->10)."""
    data = st.data
    if not _natural(data):
        return 0
    now = _now() if now is None else int(now)
    if not eligible(data, now) or not cycle_for(now, data)["open"]:
        return 0
    integral = _int((box or {}).get("integral"))
    cnt = _int((config().get("daily_box_tickets") or {}).get(str(integral)))
    if cnt <= 0:
        return 0
    st.add_item(TICKET_ITEM, cnt)
    try:
        st.audit("fortune_card_daily_box_ticket", category="event",
                 before={"tickets": st.item_count(TICKET_ITEM) - cnt},
                 after={"tickets": st.item_count(TICKET_ITEM)},
                 detail={"integral": integral, "count": cnt,
                         "box_id": _int((box or {}).get("id"))})
    except Exception:  # noqa: BLE001
        pass
    return cnt
