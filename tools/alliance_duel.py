"""Alliance Duel (req_alliance_duel_*): real config-driven weekly alliance event.

Config: tools/alliance_duel_config.json (gen_alliance_duel_config.py; client
v1.35.46 alliance_duel_* + activity_prefab[2425001].duration).

Schedule (estimated anchoring, config["meta"]["estimated"]):
  * 8-day cycle anchored at Monday 2026-01-05 00:00 local time.
  * stage_ts = 8 timestamps built from activity duration
    [86400, 86400, 86400, 86400, 86400, 129600, 129600]:
      stage 1 = Advance (no scoring)
      stage 2..7 = Stage1..Stage6 (battle stages; index = stage - 1 = 1..6)
  * warzone_day = days since state created + 1; cycle group 1 (day 1..75)
    or 2 (day 76+).

State data["alliance_duel"]:
  cycle_start, stage, group, warzone_day, grade, max_grade, opponent
  {aid, name, grade}, player {score, received_box, stove_lv, counters,
  scores}, settlements {stage_idx: {result, my, opp, mvp, ts}},
  stage_rewards ["cycle:stage"], settlement (last cycle settlement),
  history [duel_data...], likes {stage: count}, _dirty.

Scoring (estimated, config meta.estimated.scoring): real game actions are
forwarded from daily.add_progress hooks (recruit_hero, train_*, gather_*)
plus research / build_upgrade / gear_strengthen hooks; per-stage caps.

Rewards: personal boxes from alliance_duel_stage_integral (regular rows,
if_expert=false: 100/25000/50000/87500/125000); stage result reward
(alliance_duel_stage_result[group][1|2]) granted once per stage when the
stage is settled; cycle reward (alliance_duel_cycle_result[group][result])
granted at cycle settlement. All via experts._grant_pairs (ledger + pushes)
and recorded in audit. NPC members / opponent scores are deterministic
simulations (estimated).
"""
from __future__ import annotations

import bisect
import json
import time
from pathlib import Path

import features
import experts
from features import ok, push

_CFG = None
AID = 2425001
MOCK_UID = 200217707
MOCK_AID = 10001
WORLD_KID = 1
NPC_MEMBERS = 20
E_NO_BOX = 12601
E_SCORE = 12602
E_ALREADY = 12603
E_BOX_NOT_EXIST = 12604
E_NOT_SETTLE = 12605
E_NOT_OPEN = 12606
E_NOT_IN_NORMAL = 12614
E_STAGE_NOT_MATCH = 12611
E_LIKE_LIMIT = 12620
E_ACTIVITY = 12609
_ANCHOR = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "alliance_duel_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[alliance_duel] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


# Natural-start Alliance Duel opening condition:
#   client activity_prefab[2425001].open_condiftion = [1, 6] -> Stove (Furnace)
#   level >= 6 (ActivityHelper.IsShowConditionOK / LockConditionHelper).
# The event is alliance-based (AllianceDuelCtrl.GetAlliance().target.aid); a
# natural account without a real alliance has no valid duel alliance, so all
# duel requests/scores/tick stay closed until Furnace >= 6 AND data.alliance
# exists (created/joined via alliance_core).  Legacy fixtures are untouched.
DUEL_OPEN_FURNACE_LV = 6


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def natural_unlocked(data: dict) -> bool:
    if not data.get("natural_start"):
        return True
    al = data.get("alliance")
    has_alliance = isinstance(al, dict) and _int(al.get("aid")) > 0
    return _furnace_lv(data) >= DUEL_OPEN_FURNACE_LV and has_alliance


def closed_info_payload(st, now: int | None = None) -> dict:
    """Pre-open natural payload: no active duel (empty stage_ts -> IsOpen false)
    and is_can=false; no fabricated NPC alliance/opponent."""
    now = _now() if now is None else int(now)
    return {
        "activity": {"id": 0, "stage_ts": [], "group": 0,
                     "warzone_day": warzone_day(st.data, now), "stage": 0},
        "alliance": {"is_can": False, "is_bye": False, "grade": 0,
                     "target": {"kid": 0, "aid": 0, "grade": 0}},
        "player": {"aid": 0, "is_bye": False},
        "player_stage": {"score": 0, "received_box": [],
                         "stove_lv": _furnace_lv(st.data)},
        "settlement": [], "like_mvp": [],
    }


def _cfg() -> dict:
    return config().get("config") or {}


def _dur() -> list:
    return [_int(x) for x in (_cfg().get("duration") or [86400] * 5 + [129600, 129600])]


def cycle_sec() -> int:
    return sum(_dur())


def _natural_anchor(data) -> int | None:
    if isinstance(data, dict) and data.get("natural_start"):
        created = _int(data.get("created") or data.get("new_player_seeded_ts"), 0)
        if created > 0:
            lt = time.localtime(created)
            return int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
    return None


def anchor_ts(data=None) -> int:
    na = _natural_anchor(data)
    if na is not None:
        return na
    global _ANCHOR
    if _ANCHOR is None:
        _ANCHOR = int(time.mktime((2026, 1, 5, 0, 0, 0, 0, 0, -1)))
    return _ANCHOR


def cycle_start_for(now: int, data=None) -> int:
    a = anchor_ts(data)
    cs = cycle_sec()
    return a + ((int(now) - a) // cs) * cs


def stage_ts(cs: int) -> list:
    ts = [int(cs)]
    acc = int(cs)
    for d in _dur():
        acc += int(d)
        ts.append(acc)
    return ts


def stage_for(now: int, ts: list) -> int:
    n = bisect.bisect_right(ts, int(now))
    return max(1, min(7, n))


def warzone_day(data: dict, now: int) -> int:
    created = _int(data.get("created"), int(now))
    if created <= 0:
        created = int(now)
    return max(1, (int(now) - created) // 86400 + 1)


def group_for_day(wd: int) -> int:
    for g in (config().get("groups") or []):
        if _int(g.get("day_min"), 1) <= int(wd) <= _int(g.get("day_max"), 9999999):
            return _int(g.get("group"), 1)
    return 1


def _furnace_lv(data: dict) -> int:
    b = ((data.get("buildings") or {}).get("301") or {})
    return max(1, _int(b.get("lv"), 30))


# ---------------------------------------------------------------------------
# deterministic simulation helpers (estimated)
# ---------------------------------------------------------------------------

def _h(*vals) -> int:
    x = 0x811C9DC5
    for v in vals:
        v = int(v) & 0xFFFFFFFF
        for shift in (0, 8, 16, 24):
            x ^= (v >> shift) & 0xFF
            x = (x * 0x01000193) & 0xFFFFFFFF
    return x


def member_uids() -> list:
    return [200218000 + i for i in range(1, NPC_MEMBERS + 1)]


def member_name(uid: int) -> str:
    uid = _int(uid)
    if uid == MOCK_UID:
        return "Chief"
    return "Chief%02d" % (uid - 200218000)


def member_abbr(uid: int) -> str:
    return "MOCK" if _int(uid) == MOCK_UID else "NPC"


def npc_scores(cs: int, stage_idx: int, grade: int = 1) -> dict:
    mult = 0.75 + 0.07 * int(stage_idx) + 0.03 * max(0, int(grade) - 1)
    out = {}
    for i, uid in enumerate(member_uids()):
        h = _h(cs, stage_idx, i + 1, 77)
        out[uid] = int((4000 + (h % 22001)) * mult)
    return out


def npc_total(cs: int, stage_idx: int, grade: int = 1) -> int:
    return sum(npc_scores(cs, stage_idx, grade).values())


def opponent_for(cs: int, group: int, grade: int) -> dict:
    h = _h(cs, group, 4242)
    aid = 9100000 + (h % 90000)
    names = ("Rival Legion", "Frost Company", "Iron Banner", "Northwind Pact", "Glacier Guard")
    return {"aid": aid, "name": names[h % len(names)], "grade": int(grade)}


def opp_stage_score(cs: int, stage_idx: int, aid: int, grade: int = 1) -> int:
    h = _h(cs, stage_idx, aid, 999)
    return 55000 + (h % 95001) + int(stage_idx) * 6000 + max(0, int(grade) - 1) * 3000


def opp_scores(cs: int, stage_idx: int, aid: int, grade: int = 1) -> dict:
    total = opp_stage_score(cs, stage_idx, aid, grade)
    weights = []
    for i in range(NPC_MEMBERS):
        weights.append(500 + (_h(cs, stage_idx, aid, i + 1) % 1501))
    sw = sum(weights) or 1
    out = {}
    acc = 0
    uids = [910000000 + (aid % 1000) * 100 + i for i in range(1, NPC_MEMBERS + 1)]
    for i, uid in enumerate(uids):
        if i == len(uids) - 1:
            sc = max(0, total - acc)
        else:
            sc = int(total * weights[i] / sw)
        acc += sc
        out[uid] = sc
    return out


def opp_member_total(cs: int, aid: int, grade: int = 1) -> dict:
    out: dict = {}
    for stg in range(1, 7):
        for uid, sc in opp_scores(cs, stg, aid, grade).items():
            out[uid] = out.get(uid, 0) + sc
    return out


def npc_member_total(cs: int, grade: int = 1) -> dict:
    out: dict = {}
    for stg in range(1, 7):
        for uid, sc in npc_scores(cs, stg, grade).items():
            out[uid] = out.get(uid, 0) + sc
    return out


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _st(st) -> dict:
    return st.data["alliance_duel"]


def _opponent_of(s: dict) -> dict:
    o = s.get("opponent")
    return o if isinstance(o, dict) else {"aid": 9100000, "name": "Rival Legion", "grade": 1}


def _battle_stage_now(s: dict) -> int:
    """Current battle stage index 1..6, or 0 when not in a battle stage."""
    stg = _int(s.get("stage"), 1)
    return stg - 1 if 2 <= stg <= 7 else 0


def _act_stage_to_idx(stage, s: dict) -> int:
    """Convert an activity stage (2..7) from client requests to battle index 1..6."""
    idx = _int(stage) - 1
    if 1 <= idx <= 6:
        return idx
    return _battle_stage_now(s) or 1


def _start_cycle(s: dict, data: dict, cs: int, now: int) -> None:
    hist = s.get("history") or []
    grade = max(1, _int(s.get("grade"), 1))
    max_grade = max(1, _int(s.get("max_grade"), 10))
    wd = warzone_day(data, now)
    group = group_for_day(wd)
    s.clear()
    s.update({
        "activity_id": AID, "cycle_start": int(cs), "group": group, "warzone_day": wd,
        "grade": grade, "max_grade": max_grade,
        "opponent": opponent_for(cs, group, grade),
        "stage": stage_for(now, stage_ts(cs)),
        "player": {"score": 0, "received_box": {}, "stove_lv": _furnace_lv(data),
                   "counters": {}, "scores": {}},
        "settlements": {}, "stage_rewards": [], "settlement": None,
        "history": hist, "likes": {}, "last_tick": int(now), "_dirty": False,
    })
    na = _natural_anchor(data)
    if na is not None:
        s["_anchor"] = int(na)


def _reset_player_stage(s: dict, data: dict, now: int) -> None:
    p = s.get("player") if isinstance(s.get("player"), dict) else {}
    s["player"] = {"score": 0, "received_box": {}, "stove_lv": _furnace_lv(data),
                   "counters": {}, "scores": p.get("scores") or {}}


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        s = st.data.get("alliance_duel")
        if not isinstance(s, dict) or not s.get("cycle_start"):
            s = {}
            st.data["alliance_duel"] = s
            _start_cycle(s, st.data, cycle_start_for(now, st.data), now)
            st.save()
        return True


def _reward_pushes(res_add, bag_add) -> list:
    out = []
    if res_add:
        out.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        out.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out


def _victory_points() -> list:
    rows = config().get("victory_integral") or []
    out = [0] * 7
    for r in rows:
        idx = _int(r.get("stage"))
        if 1 <= idx <= 6:
            out[idx] = _int(r.get("victory_integral"), 2)
    return out


def stage_scores(s: dict, stage_idx: int) -> tuple:
    """(personal_score, npc_total, my_alliance_total, opp_total) for stage_idx 1..6."""
    cs = _int(s["cycle_start"])
    grade = _int(s.get("grade"), 1)
    player = s.get("player") or {}
    live_idx = _battle_stage_now(s)
    if int(stage_idx) == live_idx:
        pscore = _int(player.get("score"), 0)
    else:
        pscore = _int((player.get("scores") or {}).get(str(int(stage_idx))), 0)
    npc = npc_total(cs, stage_idx, grade)
    opp = opp_stage_score(cs, stage_idx, _int(_opponent_of(s).get("aid")), grade)
    return pscore, npc, pscore + npc, opp


def stage_result_of(s: dict, stage_idx: int) -> dict:
    """Result for a battle stage 1..6: recorded if settled, else computed live."""
    rec = (s.get("settlements") or {}).get(str(int(stage_idx)))
    ps, npc, my_total, opp = stage_scores(s, stage_idx)
    if isinstance(rec, dict):
        res = _int(rec.get("result"), 3)
        return {"result": res, "my": _int(rec.get("my"), my_total), "opp": _int(rec.get("opp"), opp),
                "mvp": _int(rec.get("mvp")), "settled": True}
    res = 1 if my_total > opp else (2 if my_total < opp else 3)
    mvp = _mvp_for(s, stage_idx, ps)
    return {"result": res, "my": my_total, "opp": opp, "mvp": mvp, "settled": False}


def _mvp_for(s: dict, stage_idx: int, pscore: int) -> int:
    npc = npc_scores(_int(s["cycle_start"]), stage_idx, _int(s.get("grade"), 1))
    best_uid, best_sc = 0, -1
    for uid, sc in npc.items():
        if sc > best_sc:
            best_uid, best_sc = uid, sc
    if pscore >= best_sc and pscore > 0:
        return MOCK_UID
    return best_uid


def _finalize_stage(st, s: dict, stage_idx: int, now: int) -> list:
    pushes: list = []
    player = s.setdefault("player", {})
    scores = player.setdefault("scores", {})
    if str(stage_idx) not in scores:
        scores[str(stage_idx)] = _int(player.get("score"), 0)
    info = stage_result_of(s, stage_idx)
    res = int(info["result"])
    s.setdefault("settlements", {})[str(stage_idx)] = {
        "result": res, "my": int(info["my"]), "opp": int(info["opp"]),
        "mvp": int(info["mvp"]), "ts": int(now),
    }
    key = "%d:%d" % (_int(s["cycle_start"]), int(stage_idx))
    if key not in (s.get("stage_rewards") or []):
        g = str(_int(s.get("group"), 1))
        cfg = config().get("stage_result") or {}
        row = ((cfg.get(g) or {}).get(str(1 if res == 1 else 2))) or {}
        out, res_add, bag_add = experts._grant_pairs(st, row.get("reward") or [], "alliance_duel_stage_reward")
        s.setdefault("stage_rewards", []).append(key)
        st.save()
        st.audit("alliance_duel_stage_settle", category="alliance",
                 before={"stage": stage_idx, "result": res},
                 after={"my": info["my"], "opp": info["opp"], "mvp": info["mvp"]},
                 detail={"cycle_start": _int(s["cycle_start"]), "group": _int(s.get("group"), 1),
                         "reward": out, "score": scores.get(str(stage_idx))})
        pushes += _reward_pushes(res_add, bag_add)
    return pushes


def _settle_cycle(st, s: dict, now: int) -> list:
    pushes: list = []
    cs = _int(s["cycle_start"])
    group = str(_int(s.get("group"), 1))
    vp = _victory_points()
    my_pts, opp_pts = 0, 0
    for stg in range(1, 7):
        rec = (s.get("settlements") or {}).get(str(stg))
        if isinstance(rec, dict):
            res = _int(rec.get("result"), 3)
            if res == 1:
                my_pts += vp[stg]
            elif res == 2:
                opp_pts += vp[stg]
    cres = 1 if my_pts > opp_pts else (2 if my_pts < opp_pts else 3)
    old_grade = max(1, _int(s.get("grade"), 1))
    max_grade = max(1, _int(s.get("max_grade"), 10))
    if cres == 1:
        new_grade = min(max_grade, old_grade + 1)
    elif cres == 2:
        new_grade = max(1, old_grade - 1)
    else:
        new_grade = old_grade
    change = new_grade - old_grade
    rows = ((config().get("cycle_result") or {}).get(group) or {}).get(str(cres)) or []
    row = None
    for r in rows:
        if _int(r.get("star_min"), 1) <= new_grade <= _int(r.get("star_max"), 999999):
            row = r
            break
    if row is None and rows:
        row = rows[0]
    out, res_add, bag_add = experts._grant_pairs(st, (row or {}).get("reward") or [], "alliance_duel_cycle_reward")
    settlement = {"aid": MOCK_AID,
                  "settle": {"score": int(my_pts), "is_win": cres == 1,
                             "grade": int(new_grade), "change": int(change)}}
    hist_entry = {
        "ts": int(cs) + cycle_sec(),
        "content": {
            "res": int(cres),
            "alliance": {"aid": MOCK_AID, "score": int(my_pts), "kid": WORLD_KID,
                         "name": "MockLegion", "abbr": "MOCK", "flag": [], "flag_bg": []},
            "opponent": {**_opponent_of(s), "score": int(opp_pts), "kid": WORLD_KID,
                         "abbr": "RIV", "flag": [], "flag_bg": []},
        },
        "mvp": _cycle_mvp(s),
    }
    hist = s.get("history") or []
    hist.insert(0, hist_entry)
    s["history"] = hist[:20]
    s["settlement"] = settlement
    s["grade"] = new_grade
    s["max_grade"] = max_grade
    s["likes"] = {}
    st.save()
    st.audit("alliance_duel_cycle_settle", category="alliance",
             before={"cycle_start": cs, "grade": old_grade},
             after={"grade": new_grade, "result": cres, "my_points": my_pts, "opp_points": opp_pts},
             detail={"group": _int(s.get("group"), 1), "change": change, "reward": out,
                     "settlements": s.get("settlements") or {}})
    pushes += _reward_pushes(res_add, bag_add)
    pushes.append(("notify_alliance_duel_settlement", {"id": AID, "settlement": [settlement]}))
    pushes.append(("notify_alliance_duel_base_info", {"grade": int(new_grade), "max_grade": int(max_grade)}))
    return pushes


def _cycle_mvp(s: dict) -> dict:
    cs = _int(s["cycle_start"])
    grade = _int(s.get("grade"), 1)
    totals = npc_member_total(cs, grade)
    player = s.get("player") or {}
    ptotal = sum(_int(v) for v in (player.get("scores") or {}).values())
    if _battle_stage_now(s):
        ptotal += _int(player.get("score"), 0)
    best_uid, best_sc = MOCK_UID if ptotal > 0 else 0, ptotal
    for uid, sc in totals.items():
        if sc > best_sc:
            best_uid, best_sc = uid, sc
    return {"uid": int(best_uid), "name": member_name(best_uid), "abbr": member_abbr(best_uid)}


def sync(st, now: int | None = None) -> list:
    """Apply schedule transitions; returns protocol pushes to deliver."""
    now = _now() if now is None else int(now)
    pushes: list = []
    with st.lock:
        s = st.data.get("alliance_duel")
        if not isinstance(s, dict) or not s.get("cycle_start"):
            s = {}
            st.data["alliance_duel"] = s
            _start_cycle(s, st.data, cycle_start_for(now, st.data), now)
            st.save()
            return []
        cs = cycle_start_for(now, st.data)
        old_cs = _int(s["cycle_start"])
        cur = stage_for(now, stage_ts(cs))
        changed = False
        if cs > old_cs:
            old_stage = _int(s.get("stage"), 1)
            if 2 <= old_stage <= 7:
                pushes += _finalize_stage(st, s, old_stage - 1, now)
            # any other unsettled stages of old cycle: settle without live score (0 personal)
            for stg in range(1, 7):
                if str(stg) not in (s.get("settlements") or {}):
                    pushes += _finalize_stage(st, s, stg, now)
            pushes += _settle_cycle(st, s, now)
            _start_cycle(s, st.data, cs, now)
            changed = True
            pushes.append(("notify_alliance_duel_info", info_payload(st, now)))
            pushes.append(("notify_alliance_duel_stage_start",
                           {"id": AID, "stage": _int(s["stage"]), "stove_lv": _int(s["player"].get("stove_lv"), 30)}))
        elif cs < old_cs:
            # clock moved backwards: clamp silently to the stored cycle's stage
            pass
        elif cur != _int(s.get("stage"), 1):
            old_stage = _int(s.get("stage"), 1)
            if cur > old_stage:
                for stg in range(old_stage, cur):
                    if 2 <= stg <= 7:
                        pushes += _finalize_stage(st, s, stg - 1, now)
                s["stage"] = cur
                _reset_player_stage(s, st.data, now)
                changed = True
                pushes.append(("notify_alliance_duel_stage_start",
                               {"id": AID, "stage": cur, "stove_lv": _int(s["player"].get("stove_lv"), 30)}))
            else:
                s["stage"] = cur
                changed = True
        s["last_tick"] = now
        if changed:
            st.save()
    return pushes


def _flush(srv, conn, pushes: list) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def _take_pending(st) -> list:
    s = st.data.get("alliance_duel") or {}
    pend = s.pop("_pending", None)
    if not pend:
        return []
    st.save()
    return [(x[0], x[1]) for x in pend if isinstance(x, (list, tuple)) and len(x) == 2]


def tick(srv, conn, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    st = srv.state
    if not natural_unlocked(st.data):
        return False
    pushes = sync(st, now)
    pushes = _take_pending(st) + pushes
    s = st.data.get("alliance_duel") or {}
    if st.data.get("natural_start"):
        cs = _int(s.get("cycle_start"), 0)
        if _int(s.get("_natural_announced_cycle"), -1) != cs:
            with st.lock:
                _st(st)["_natural_announced_cycle"] = cs
                st.save()
            pushes = [("notify_alliance_duel_info", info_payload(st, now)),
                      ("notify_alliance_duel_base_info", base_info_payload(st))] + pushes
    if s.get("_dirty") and _battle_stage_now(s):
        pushes.append(("notify_alliance_duel_user_score_update",
                       {"id": AID, "stage": _int(s.get("stage"), 1), "score": _int((s.get("player") or {}).get("score"), 0)}))
        s["_dirty"] = False
    elif s.get("_dirty"):
        s["_dirty"] = False
    if pushes:
        _flush(srv, conn, pushes)
        return True
    return False


# ---------------------------------------------------------------------------
# payloads
# ---------------------------------------------------------------------------

def _pair_map(d: dict, bool_values: bool = False) -> list:
    out = []
    for k in sorted((d or {}).keys(), key=lambda x: int(x)):
        v = d[k]
        out.append({"k": int(k), "v": bool(v) if bool_values else _int(v)})
    return out


def info_payload(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    if not natural_unlocked(st.data):
        return closed_info_payload(st, now)
    s = _st(st)
    cs = _int(s["cycle_start"])
    p = s.get("player") or {}
    opp = _opponent_of(s)
    return {
        "activity": {"id": AID, "stage_ts": stage_ts(cs), "group": _int(s.get("group"), 1),
                     "warzone_day": warzone_day(st.data, now), "stage": _int(s.get("stage"), 1)},
        "alliance": {"is_can": True, "is_bye": False, "grade": _int(s.get("grade"), 1),
                     "target": {"kid": WORLD_KID, "aid": _int(opp.get("aid")),
                                "grade": _int(opp.get("grade"), _int(s.get("grade"), 1))}},
        "player": {"aid": MOCK_AID, "is_bye": False},
        "player_stage": {"score": _int(p.get("score"), 0),
                         "received_box": _pair_map(p.get("received_box") or {}, True),
                         "stove_lv": _int(p.get("stove_lv"), 30)},
        "settlement": [s["settlement"]] if s.get("settlement") else [],
        "like_mvp": _pair_map(s.get("likes") or {}),
    }


def base_info_payload(st) -> dict:
    if not natural_unlocked(st.data):
        return {"grade": 0, "max_grade": 0}
    s = _st(st)
    return {"grade": _int(s.get("grade"), 1), "max_grade": _int(s.get("max_grade"), 10)}


# ---------------------------------------------------------------------------
# scoring hooks
# ---------------------------------------------------------------------------

def _scoring_rules() -> dict:
    est = ((config().get("meta") or {}).get("estimated") or {})
    return est.get("scoring") or {}


def _match_rule(hook: str):
    rules = _scoring_rules()
    if hook in rules:
        return hook, rules[hook]
    for pre in ("train_", "gather_"):
        if hook.startswith(pre) and pre in rules:
            return pre, rules[pre]
    return None, None


def on_progress(st, hook: str, amount: int, now: int | None = None) -> int:
    """Called from daily.add_progress for real game actions; adds duel points."""
    if not natural_unlocked(st.data):
        return 0
    now = _now() if now is None else int(now)
    try:
        amount = int(amount or 0)
    except (TypeError, ValueError):
        return 0
    if amount <= 0:
        return 0
    key, rule = _match_rule(str(hook or ""))
    if not rule:
        return 0
    points = float(_int(rule.get("points"), 0))
    per = str(rule.get("per") or "call")
    if per == "1000 resources":
        pts = points * amount / 1000.0
    elif per == "soldier":
        pts = points * amount
    else:
        pts = points
    pts = int(pts)
    if pts <= 0:
        return 0
    sp = sync(st, now)
    with st.lock:
        s = st.data.get("alliance_duel")
        if not isinstance(s, dict) or not _battle_stage_now(s):
            return 0
        if sp:
            s.setdefault("_pending", []).extend([[n, p] for n, p in sp])
        p = s.setdefault("player", {})
        counters = p.setdefault("counters", {})
        used = _int(counters.get(key), 0)
        cap = _int(rule.get("cap"), 0)
        add = min(pts, max(0, cap - used)) if cap > 0 else pts
        if add <= 0:
            return 0
        before = _int(p.get("score"), 0)
        counters[key] = used + add
        p["score"] = before + add
        s["_dirty"] = True
        st.save()
        st.audit("alliance_duel_score", category="alliance",
                 before={"stage": _int(s.get("stage"), 1), "score": before},
                 after={"stage": _int(s.get("stage"), 1), "score": p["score"]},
                 detail={"hook": str(hook), "amount": amount, "rule": key, "points": add,
                         "rule_total": counters[key], "cap": cap})
        return add


# ---------------------------------------------------------------------------
# box rewards
# ---------------------------------------------------------------------------

def box_rows(group: int, stage_idx: int, expert: bool = False) -> list:
    rows = (((config().get("stage_integral") or {}).get(str(int(group))) or {}).get(str(int(stage_idx))) or [])
    return [r for r in rows if bool(r.get("if_expert")) == bool(expert)]


def claim_box(st, stage: int, score: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    stage, score = _int(stage), _int(score)
    with st.lock:
        sync(st, now)
        s = _st(st)
        live = _battle_stage_now(s)
        if live <= 0:
            return {"code": E_NOT_IN_NORMAL}
        if stage != _int(s.get("stage"), 1):
            return {"code": E_STAGE_NOT_MATCH}
        rows = box_rows(_int(s.get("group"), 1), live, False)
        row = next((r for r in rows if _int(r.get("integral")) == score), None)
        if row is None:
            return {"code": E_BOX_NOT_EXIST}
        p = s["player"]
        rec = p.setdefault("received_box", {})
        if rec.get(str(score)):
            return {"code": E_ALREADY}
        if _int(p.get("score"), 0) < score:
            return {"code": E_SCORE}
        out, res_add, bag_add = experts._grant_pairs(st, row.get("reward") or [], "alliance_duel_box_reward")
        rec[str(score)] = True
        st.save()
        st.audit("alliance_duel_box_reward", category="alliance",
                 before={"stage": stage, "score": _int(p.get("score"), 0), "received": sorted(rec.keys())},
                 after={"received": sorted(rec.keys())},
                 detail={"integral": score, "reward": out, "stage_idx": live})
        return {"code": 0, "rewards": out, "res_add": res_add, "bag_add": bag_add, "score": score}


def claim_all_boxes(st, stage: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    stage = _int(stage)
    with st.lock:
        sync(st, now)
        s = _st(st)
        live = _battle_stage_now(s)
        if live <= 0:
            return {"code": E_NOT_IN_NORMAL}
        if stage != _int(s.get("stage"), 1):
            return {"code": E_STAGE_NOT_MATCH}
        p = s["player"]
        rec = p.setdefault("received_box", {})
        pscore = _int(p.get("score"), 0)
        rows = box_rows(_int(s.get("group"), 1), live, False)
        pairs: list = []
        claimed: list = []
        for r in rows:
            sc = _int(r.get("integral"))
            if sc <= pscore and not rec.get(str(sc)):
                pairs.extend((_int(a), _int(b)) for a, b in (r.get("reward") or []))
                rec[str(sc)] = True
                claimed.append(sc)
        if not claimed:
            return {"code": E_NO_BOX, "reason": "no_box"}
        out, res_add, bag_add = experts._grant_pairs(st, pairs, "alliance_duel_box_reward")
        st.save()
        st.audit("alliance_duel_box_reward", category="alliance",
                 before={"stage": stage, "score": pscore, "received": sorted(set(rec.keys()) - {str(x) for x in claimed})},
                 after={"received": sorted(rec.keys())},
                 detail={"integral": claimed, "reward": out, "one_key": True, "stage_idx": live})
        return {"code": 0, "rewards": out, "res_add": res_add, "bag_add": bag_add,
                "claimed": claimed, "player_stage": player_stage_payload(s)}


def player_stage_payload(s: dict) -> dict:
    p = s.get("player") or {}
    return {"score": _int(p.get("score"), 0),
            "received_box": _pair_map(p.get("received_box") or {}, True),
            "stove_lv": _int(p.get("stove_lv"), 30)}


# ---------------------------------------------------------------------------
# handlers (override the canned features_war @wh alliance duel handlers)
# ---------------------------------------------------------------------------

def _flush_sync(srv, conn, now: int) -> None:
    st = srv.state
    pushes = _take_pending(st) + sync(st, now)
    _flush(srv, conn, pushes)


def _emit_rewards(srv, conn, res: dict) -> None:
    _flush(srv, conn, _reward_pushes(res.get("res_add") or [], res.get("bag_add") or []))


@features.handler("req_alliance_duel_get_box_reward")
def h_get_box(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    res = claim_box(st, req.get("stage"), req.get("score"), now)
    if res["code"] == 0:
        _emit_rewards(srv, conn, res)
    return ok(code=_int(res["code"]))


@features.handler("req_alliance_duel_get_all_box_reward")
def h_get_all_box(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    res = claim_all_boxes(st, req.get("stage"), now)
    if res["code"] != 0:
        return ok(code=_int(res["code"]))
    _emit_rewards(srv, conn, res)
    return ok(code=0, rewards=[{"id": x["k"], "count": x["v"]} for x in res["rewards"]],
              player_stage=res["player_stage"])


@features.handler("req_alliance_duel_show_info")
def h_show_info(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(st)
    stage_idx = _act_stage_to_idx(req.get("stage"), s)
    my_aid = MOCK_AID
    opp_aid = _int(_opponent_of(s).get("aid"))
    ps, npc, my_total, opp = stage_scores(s, stage_idx)
    entries = [{"aid": my_aid, "stage_score": int(my_total)}, {"aid": opp_aid, "stage_score": int(opp)}]
    # filler alliances in the group (estimated) for the group ranking view
    cs = _int(s["cycle_start"])
    grade = _int(s.get("grade"), 1)
    for i in range(int(((config().get("meta") or {}).get("estimated") or {}).get("filler_alliances", 18))):
        faid = 9200000 + i
        fsc = 55000 + (_h(cs, stage_idx, faid, 31) % 95001) + stage_idx * 6000
        entries.append({"aid": faid, "stage_score": int(fsc)})
    # user rank inside own alliance for that stage
    mem = npc_scores(cs, stage_idx, grade)
    if int(stage_idx) == _battle_stage_now(s):
        mem[MOCK_UID] = ps
    rank = 1 + sum(1 for sc in mem.values() if sc > ps)
    return ok(code=0, alliance=entries, user_rank=int(rank))


@features.handler("req_alliance_duel_group_info")
def h_group_info(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    cs = _int(s["cycle_start"])
    my_aid = MOCK_AID
    opp_aid = _int(_opponent_of(s).get("aid"))
    vp = _victory_points()
    my_pts, opp_pts = 0, 0
    # client maps stage_result_info by `stage` (activity stage 2..7 = battle index + 1)
    sri = []
    for stg in range(1, 7):
        info = stage_result_of(s, stg)
        if info["settled"]:
            res = int(info["result"])
            if res == 1:
                my_pts += vp[stg]
            elif res == 2:
                opp_pts += vp[stg]
            winner = my_aid if res == 1 else (opp_aid if res == 2 else 0)
            sri.append({"stage": stg + 1, "result": {"aid": int(winner), "mvp": int(info["mvp"])}})
        else:
            sri.append({"stage": stg + 1})
    score_settle = [{"aid": my_aid, "score": int(my_pts)}, {"aid": opp_aid, "score": int(opp_pts)}]
    for i in range(int(((config().get("meta") or {}).get("estimated") or {}).get("filler_alliances", 18))):
        faid = 9200000 + i
        fsc = _int((_h(cs, faid, 61) % 12)) + 1
        score_settle.append({"aid": faid, "score": int(fsc)})
    return ok(code=0, group_info={"score_settle": score_settle, "stage_result_info": sri})


@features.handler("req_alliance_duel_user_score_record")
def h_user_score_record(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    stage_idx = _act_stage_to_idx(req.get("stage"), s)
    ps, _npc, _my, _opp = stage_scores(s, stage_idx)
    mem = dict(npc_scores(_int(s["cycle_start"]), stage_idx, _int(s.get("grade"), 1)))
    if stage_idx == _battle_stage_now(s):
        mem[MOCK_UID] = ps
    lst = [{"uid": int(uid), "score": int(sc), "is_exit": False} for uid, sc in mem.items()]
    return ok(code=0, lst=lst)


@features.handler("req_alliance_duel_user_score_rank")
def h_user_score_rank(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    cs = _int(s["cycle_start"])
    grade = _int(s.get("grade"), 1)
    totals = npc_member_total(cs, grade)
    p = s.get("player") or {}
    ptotal = sum(_int(v) for v in (p.get("scores") or {}).values())
    if _battle_stage_now(s):
        ptotal += _int(p.get("score"), 0)
    totals[MOCK_UID] = ptotal
    lst = []
    for uid, sc in totals.items():
        lst.append({"uid": int(uid), "value": [int(sc), 0, 1], "is_exit": False})
    return ok(code=0, lst=lst)


@features.handler("req_alliance_duel_settlement_info")
def h_settlement_info(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    return ok(code=0, settlement=[s["settlement"]] if s.get("settlement") else [])


@features.handler("req_alliance_duel_get_player_total_score")
def h_total_score(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    total = 0
    for stg in range(1, 7):
        ps, _npc, my_total, _opp = stage_scores(s, stg)
        total += ps if stg == _battle_stage_now(s) else _int((s.get("player", {}).get("scores") or {}).get(str(stg)), 0)
    a_total = 0
    for stg in range(1, 7):
        _ps, _npc, my_total, _opp = stage_scores(s, stg)
        a_total += my_total
    return ok(code=0, score=int(total), alliance_score=int(a_total))


@features.handler("req_alliance_duel_get_history")
def h_history(srv, conn, req):
    req = req or {}
    now = _now()
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    hist = list(s.get("history") or [])
    idx = max(0, _int(req.get("idx")))
    size = max(1, min(50, _int(req.get("size")) or 10))
    return ok(code=0, list=hist[idx:idx + size])


@features.handler("req_alliance_duel_allowed_alliance")
def h_allowed(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    return ok(code=0, aids=[MOCK_AID, _int(_opponent_of(s).get("aid"))])


@features.handler("req_alliance_duel_opponent_stage_score")
def h_opp_stage_score(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    stage_idx = _act_stage_to_idx(req.get("stage"), s)
    aid = _int(_opponent_of(s).get("aid"))
    mem = opp_scores(_int(s["cycle_start"]), stage_idx, aid, _int(s.get("grade"), 1))
    lst = [{"uid": int(uid), "score": int(sc), "is_exit": False} for uid, sc in mem.items()]
    return ok(code=0, lst=lst)


@features.handler("req_alliance_duel_opponent_score_rank")
def h_opp_score_rank(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    aid = _int(_opponent_of(s).get("aid"))
    totals = opp_member_total(_int(s["cycle_start"]), aid, _int(s.get("grade"), 1))
    lst = [{"uid": int(uid), "value": [int(sc), 0, 1], "is_exit": False} for uid, sc in totals.items()]
    return ok(code=0, lst=lst)


@features.handler("req_alliance_duel_get_all_stage_score")
def h_all_stage_score(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    lst, opp_lst = [], []
    for stg in range(1, 7):
        ps, _npc, my_total, opp = stage_scores(s, stg)
        lst.append({"stage": stg, "score": int(my_total)})
        opp_lst.append({"stage": stg, "score": int(opp)})
    return ok(code=0, lst=lst, opponent_lst=opp_lst)


@features.handler("req_alliance_duel_get_stage_result")
def h_stage_result(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    _flush_sync(srv, conn, now)
    s = _st(srv.state)
    stage_idx = _int(req.get("stage"))
    if stage_idx < 1 or stage_idx > 6:
        return ok(code=E_STAGE_NOT_MATCH)
    info = stage_result_of(s, stage_idx)
    if not info["settled"]:
        return ok(code=E_NOT_SETTLE)
    res = int(info["result"])
    my_aid = MOCK_AID
    opp_aid = _int(_opponent_of(s).get("aid"))
    mvp_uid = int(info["mvp"])
    # result_info: aid -> score map on the client (list of {aid, score} on the wire)
    result_info = [{"aid": my_aid, "score": int(info["my"])}, {"aid": opp_aid, "score": int(info["opp"])}]
    return ok(code=0, res=res, mvp={"uid": mvp_uid, "name": member_name(mvp_uid), "abbr": member_abbr(mvp_uid)},
              result_info=result_info)


@features.handler("req_alliance_duel_like_mvp")
def h_like_mvp(srv, conn, req):
    req = req or {}
    now = _now()
    if _int(req.get("id"), AID) != AID:
        return ok(code=E_ACTIVITY)
    stage = _int(req.get("stage"))
    # client sends the battle stage index (activity stage - 1, 1..6)
    if stage < 1 or stage > 6:
        return ok(code=E_STAGE_NOT_MATCH)
    _flush_sync(srv, conn, now)
    st = srv.state
    with st.lock:
        s = _st(st)
        if stage >= (_battle_stage_now(s) or 0):
            # only completed stages can be liked
            if not stage_result_of(s, stage)["settled"]:
                return ok(code=E_NOT_SETTLE)
        likes = s.setdefault("likes", {})
        cur = _int(likes.get(str(stage)), 0)
        limit = _int(_cfg().get("like_limit"), 3)
        if cur >= limit:
            return ok(code=E_LIKE_LIMIT)
        likes[str(stage)] = cur + 1
        st.save()
    return ok(code=0)


@features.handler("req_cheat_alliance_duel_add_score")
def h_cheat_add_score(srv, conn, req):
    req = req or {}
    now = _now()
    sc = _int(req.get("score"))
    st = srv.state
    _flush_sync(srv, conn, now)
    with st.lock:
        s = _st(st)
        if not _battle_stage_now(s) or sc <= 0:
            return ok(code=E_STAGE_NOT_MATCH if sc > 0 else 3503)
        p = s["player"]
        before = _int(p.get("score"), 0)
        p["score"] = before + sc
        s["_dirty"] = True
        st.save()
        st.audit("alliance_duel_cheat_add_score", category="alliance",
                 before={"score": before}, after={"score": p["score"]}, detail={"add": sc, "stage": s["stage"]})
    _flush(srv, conn, [("notify_alliance_duel_user_score_update",
                        {"id": AID, "stage": _int(s.get("stage"), 1), "score": _int(p.get("score"), 0)})])
    return ok(code=0)


@features.handler("req_cheat_alliance_duel_set_grade")
def h_cheat_set_grade(srv, conn, req):
    req = req or {}
    now = _now()
    st = srv.state
    _flush_sync(srv, conn, now)
    with st.lock:
        s = _st(st)
        g = max(1, min(_int(s.get("max_grade"), 10), _int(req.get("grade"), 1)))
        before = _int(s.get("grade"), 1)
        s["grade"] = g
        st.save()
        st.audit("alliance_duel_cheat_set_grade", category="alliance",
                 before={"grade": before}, after={"grade": g})
    _flush(srv, conn, [("notify_alliance_duel_base_info",
                        {"grade": g, "max_grade": _int(s.get("max_grade"), 10)})])
    return ok(code=0)
