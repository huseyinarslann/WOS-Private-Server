"""Fortress / Fort War (PivotFight, alliance stronghold season).

Config: tools/fort_war_config.json (gen_fort_war_config.py) from client
v1.35.46:
  * systemconfig.fort_war_conf: phase_num=8, start_week_day=2 (Mon=1 ->
    Tuesday), apply_rank=4, apply_alliance_lv=4, time_num=3, fight_time=
    21600, distribute_time_limit=86400, record_limit=200, dispense_rank=4,
    integrals {21:2, 22:1}, mail ids 20055..20059.
  * systemconfig.fort_pro: control_duration=1800 (30 min hold),
    fight_duration=7200 (2 h battle window).
  * fort_war_battle_time: 5 UTC start hours [3, 9, 13, 14, 17].
  * fort_war_fort_reward: ids 2..17: 4 strongholds (type 21, open_phase 4,
    season points 2) + 12 fortresses (type 22, open_phase 1, points 1);
    drop pools 800501 first, 800502 occupation, 800503 warrior treasure
    (40/1 per fortress, 100/2 per stronghold), 800504 control reward.
  * fort_war_building: 19 groups x 16 forts -> Phaethon NPC ids.
  * fort_war_goal: 25 contribution rows (type 1 flat; type 2/3 ladder
    N=1..12 -> 1,1,2,3,4,5,7,9,11,13,15,17).
  * fort_war_season_goal_reward: 10 point ranges (1 .. 88+) rewards.
  * fort_special_reward: 19 groups x 16 forts x 8 phases ->
    special_reward [item,total], special_reward_limit [item,per-member].
  * monster powers for every NPC, drop_conf rates 800501..800504.

Weekly schedule (server choice flagged estimated in config meta; client
config only fixes start_week_day=2, the 5 battle hours and durations):
  * Monday 00:00-24:00 UTC PREDICTION (stage 1)
  * Tuesday 00:00 -> Friday 00:00 UTC SIGN_UP (stage 2)
  * Friday 00:00 -> Saturday 00:00 UTC FIGHT (stage 3); each fort battle
    starts at its chosen UTC hour and lasts fort_pro.fight_duration (7200 s)
  * Saturday 00:00 -> Monday 00:00 UTC PROTECT/settlement (stage 4)
  * 8 weekly phases = one season; season changes Monday 00:00 UTC.
  * index = phase for season 1 (strongholds open at phase 4), max(4, phase)
    for later seasons (community rule: strongholds open around week 4 of the
    first season and every later season).

State data["fort_war"] keeps season/phase/week/stage, fort owners, applied
times, per-fort battles, distributable reward pools, allocation records,
member contribution goals, occupy history (period based), war records,
season points, season history and pending UI events.  All real state is
persisted through GameState (SQLite + JSON) and audited.

Rewards:
  * first capture win: first_treasure + occupation_treasure drops; every win:
    control_reward drop; distributable fort.rewards (current phase special
    reward pool) + fort.warrior_rewards (warrior treasure boxes).
  * req_fortwar_dispense_rewards (R4+, owner alliance, settlement window):
    allocates either the special reward item (total pool + per-member cap)
    or warrior treasure boxes (40/100 total, 1/2 per member), never mixed
    (8310); 8305 not enough, 8306 over limit, 8304 nothing to distribute,
    8313 outside dispense time, 8303 not owner, 8315 not member.
  * at each phase end the sum of integrals for owned forts is added to the
    alliance season goal; after phase 8 the matching season_goal_reward row is
    mailed (resources/items via mail; natural req_mail_receive routes
    resources to resources + ledger) and forts reset to Phaethon mercenaries.

Legacy (non-natural) states delegate to the captured previous handlers.
Fresh natural accounts without a real alliance (or alliance level < 4) get
8312/8315/8302 and no state; init push is only added for qualified alliances
so the 56-push fresh-account baseline is unchanged.
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import time
from pathlib import Path

import event_force
import features
import live_state
from features import ok, push

_CFG = None
MOCK_UID = int(features.MOCK_UID)

STAGE_NOT_OPEN = 0
STAGE_PREDICTION = 1
STAGE_SIGN_UP = 2
STAGE_FIGHT = 3
STAGE_PROTECT = 4

FORT_NOT_START = 0
FORT_PREPARATION = 1
FORT_FIGHT = 2
FORT_PROTECT = 3

# real errcode names from game_proto_errcode / client RedPacket-style flow
E_NOT_MEMBER = 8315
E_ALLIANCE_NOT_ALLOW = 8301
E_ALLIANCE_LEVEL = 8302
E_NOT_OCCUPY = 8303
E_CANNOT_DISTRIBUTE = 8304
E_DISTRIBUTE_NOT_ENOUGH = 8305
E_DISTRIBUTE_OVER_LIMIT = 8306
E_NOT_APPLY_STAGE = 8307
E_CANNOT_CANCEL_AUTO = 8308
E_FORT_NOT_OPEN = 8309
E_DISPENSE_MIX = 8310
E_DISPENSE_FAIL = 8312
E_NOT_DISPENSE_TIME = 8313
E_COND = 3503

# Single-player NPC scaling for Phaethon mercenaries (ESTIMATED): real
# monster_power values (10.5M minor, 53M stronghold) assume a full 20+ member
# alliance rallying; a solo alliance fights the same NPC at 15% strength.
SOLO_NPC_SCALE = 0.15

REQ_NAMES = (
    "req_fortwar_apply_fort",
    "req_fortwar_cancel_apply_fort",
    "req_fortwar_dispense_rewards",
    "req_fortwar_season_goal_rank",
    "req_fortwar_alliance_reward_record",
    "req_fortwar_occupy_history",
    "req_fortwar_alliance_reward_record_by_fort",
    "req_watch_fortwar_fort_info",
    "req_rsp_fortwar_fort_info",
    "req_fortwar_apply_data",
    "req_fortwar_goal_data",
    "req_fortwar_war_record",
    "req_world_fort_pro_fight_members",
    "req_cheat_fortwar_next_stage",
    "req_cheat_fortwar_occupy_fort",
    "req_cheat_fortwar_fight_start",
)
CHEAT_NAMES = frozenset((
    "req_cheat_fortwar_next_stage", "req_cheat_fortwar_occupy_fort",
    "req_cheat_fortwar_fight_start"))
RANK4_NAMES = frozenset((
    "req_fortwar_apply_fort", "req_fortwar_cancel_apply_fort",
    "req_fortwar_dispense_rewards"))
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_SPECIAL_IDX: dict | None = None
_MONSTER_BY_GROUP_FORT: dict | None = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "fort_war_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[fort_war] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "system": {}, "fort_pro": {}, "battle_times": [],
                    "forts": {}, "buildings": [], "goals": [],
                    "season_goal_rewards": [], "special_rewards": [],
                    "monsters": {}, "drops": {}}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return int(default)


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _sys() -> dict:
    return config().get("system") or {}


def _phase_count() -> int:
    return max(1, _int(_sys().get("phase_num"), 8))


def _start_week_day() -> int:
    # Mon=1; client config fort_war_conf.start_week_day=2 -> Tuesday
    return min(7, max(1, _int(_sys().get("start_week_day"), 2)))


def _forts() -> dict:
    return config().get("forts") or {}


def _fort_cfg(fid) -> dict | None:
    r = _forts().get(str(_int(fid)))
    return r if isinstance(r, dict) else None


def _special_idx() -> dict:
    global _SPECIAL_IDX
    if _SPECIAL_IDX is None:
        idx = {}
        for row in config().get("special_rewards") or []:
            if isinstance(row, dict):
                idx[(int(row.get("group_id") or 0), int(row.get("id") or 0),
                     int(row.get("phase") or 0))] = row
        _SPECIAL_IDX = idx
    return _SPECIAL_IDX


def _special_row(group: int, fid: int, phase: int) -> dict | None:
    idx = _special_idx()
    row = idx.get((int(group), int(fid), int(phase)))
    if row is None:
        row = idx.get((1, int(fid), int(phase)))
    return row


def _npc_by_group_fort() -> dict:
    global _MONSTER_BY_GROUP_FORT
    if _MONSTER_BY_GROUP_FORT is None:
        idx = {}
        for row in config().get("buildings") or []:
            if isinstance(row, dict):
                idx[(int(row.get("group_id") or 0), int(row.get("build_id") or 0))] = row
        _MONSTER_BY_GROUP_FORT = idx
    return _MONSTER_BY_GROUP_FORT


def _building(group: int, fid: int) -> dict | None:
    return _npc_by_group_fort().get((int(group), int(fid)))


def _monster_power(group: int, fid: int) -> int:
    b = _building(group, fid) or {}
    npc = b.get("npc") or 0
    m = (config().get("monsters") or {}).get(str(npc)) or {}
    return _int(m.get("monster_power"))


def _rng(*parts):
    h = hashlib.sha256(":".join(str(x) for x in parts).encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def _week_monday(ts: int) -> int:
    day = int(ts) // 86400
    return (day - ((day + 3) % 7)) * 86400


def _alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    return a if isinstance(a, dict) and _int(a.get("aid")) > 0 else None


def _uid(data: dict) -> int:
    return _int(data.get("uid") or MOCK_UID, MOCK_UID)


def _self_member(data: dict) -> dict | None:
    a = _alliance(data)
    if not a:
        return None
    uid = _uid(data)
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) == uid:
            return m
    return None


def _self_rank(data: dict) -> int:
    m = _self_member(data)
    return _int(m.get("rank")) if m else 0


def _alliance_level(data: dict) -> int:
    a = _alliance(data)
    return _int(a.get("lv"), 1) if a else 0


def _alliance_base(data: dict) -> dict:
    al = live_state.alliance_struct(data) or {}
    flag = al.get("flag") if isinstance(al.get("flag"), list) else [al.get("flag") or 1]
    flag_bg = al.get("flag_bg") if isinstance(al.get("flag_bg"), list) else [al.get("flag_bg") or 1]
    return {
        "aid": _int(al.get("aid")), "name": str(al.get("name") or ""),
        "abbr": str(al.get("abbr") or ""), "flag": [_int(x, 1) for x in flag],
        "flag_bg": [_int(x, 1) for x in flag_bg],
        "leader": _int(al.get("leader")), "leader_name": str(al.get("leader_name") or ""),
        "count": _int(al.get("count"), 1), "language": _int(al.get("language"), 1),
        "power_rank": _int(al.get("power_rank"), 0), "power": _int(al.get("power"), 0),
    }


def _access_error(data: dict, need_rank: bool = False) -> int:
    if _self_member(data) is None:
        return E_NOT_MEMBER
    if _alliance_level(data) < _int(_sys().get("apply_alliance_lv"), 4):
        return E_ALLIANCE_LEVEL
    if need_rank and _self_rank(data) < _int(_sys().get("apply_rank"), 4):
        return E_ALLIANCE_NOT_ALLOW
    return 0


def timeline(data: dict, now: int | None = None) -> dict:
    """Computed weekly season/phase timeline anchored at the account/server
    opening week (Monday 00:00 UTC).  See module docstring (estimated)."""
    now = _now() if now is None else int(now)
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    anchor = _week_monday(created)
    week_idx = max(0, (now - anchor) // 604800)
    week_start = anchor + week_idx * 604800
    phases = _phase_count()
    season = week_idx // phases + 1
    phase = week_idx % phases + 1
    # start_week_day=2 (Mon=1) -> Sign-Up opens Tuesday 00:00 UTC
    tue = week_start + (_start_week_day() - 1) * 86400
    fri = week_start + 4 * 86400
    sat = week_start + 5 * 86400
    next_mon = week_start + 7 * 86400
    if now < tue:
        stage, stage_start, end_time = STAGE_PREDICTION, week_start, tue
    elif now < fri:
        stage, stage_start, end_time = STAGE_SIGN_UP, tue, fri
    elif now < sat:
        stage, stage_start, end_time = STAGE_FIGHT, fri, sat
    else:
        stage, stage_start, end_time = STAGE_PROTECT, sat, next_mon
    protect_end = next_mon if stage in (STAGE_FIGHT, STAGE_PROTECT) else 0
    index = phase if season == 1 else max(4, phase)
    return {
        "anchor": anchor, "week_idx": week_idx, "week_start": week_start,
        "season": season, "phase": phase, "stage": stage,
        "stage_start": stage_start, "end_time": end_time, "tue": tue,
        "fri": fri, "sat": sat, "next_mon": next_mon,
        "protect_endtime": protect_end, "index": index,
        "period": (season - 1) * phases + phase,
        "season_start": anchor + ((season - 1) * phases) * 604800,
    }


def _goal_points(goal_type: int, n: int) -> int:
    n = max(1, _int(n, 1))
    for row in config().get("goals") or []:
        if _int(row.get("type")) != int(goal_type):
            continue
        p = row.get("param") or []
        if goal_type == 1:
            return _int(row.get("points"), 1)
        if len(p) >= 2 and _int(p[0]) == 1 and _int(p[1]) == n:
            return _int(row.get("points"), 1)
    return 1


def season_reward_for_points(points: int) -> dict | None:
    points = _int(points)
    for row in config().get("season_goal_rewards") or []:
        rng = row.get("range") or []
        if not rng:
            continue
        lo = _int(rng[0])
        hi = _int(rng[1]) if len(rng) > 1 else None
        if points >= lo and (hi is None or points <= hi):
            return row
    return None


def _flat_pairs(pairs, width: int = 2) -> list[list[int]]:
    out = []
    if isinstance(pairs, list):
        for i in range(0, len(pairs) - width + 1, width):
            out.append([_int(pairs[i]), _int(pairs[i + 1])])
    return out


def _goal_for(data: dict) -> int:
    a = _alliance(data)
    fw = data.get("fort_war") or {}
    if not a:
        return 0
    return _int((fw.get("season_goal") or {}).get(str(_int(a.get("aid")))))


# ---------------------------------------------------------------------------
# events / mail helpers
# ---------------------------------------------------------------------------

def _event(fw: dict, kind: str, **kw) -> None:
    ev = {"kind": kind}
    ev.update(kw)
    lst = fw.setdefault("events", [])
    if not isinstance(lst, list):
        lst = []
        fw["events"] = lst
    if ev not in lst:
        lst.append(ev)


def _queue_grant_events(fw: dict, grant: dict) -> None:
    if grant.get("res_add"):
        _event(fw, "resource", data=grant["res_add"])
    if grant.get("bag_add"):
        _event(fw, "backpack", data=grant["bag_add"])


def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, title: str, content: str,
                        rewards: list[dict], mtype: int = 1, deadline: int = 0,
                        extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": int(mtype), "title": str(title),
        "content": str(content), "ts": int(now), "read": False,
        "collected": False, "rewards": list(rewards or []),
        "deadline": int(deadline),
    }
    if extra:
        mail.update(extra)
    mb["mails"].append(mail)
    return mail


def _grant_pairs_locked(st, pairs, reason: str, rng) -> dict:
    """Resolve 800xxx drop ids via fort config drops then grant through
    experts._grant_pairs (resources -> resources + ledger, items -> backpack)."""
    drops = config().get("drops") or {}
    resolved: list[list[int]] = []
    for pair in pairs or []:
        try:
            iid, cnt = _int(pair[0]), _int(pair[1])
        except Exception:  # noqa: BLE001
            continue
        if cnt <= 0 or iid <= 0:
            continue
        d = drops.get(str(iid))
        if isinstance(d, dict) and d.get("rates"):
            rates = [[_int(x[0]), _int(x[1]), _int(x[2])] for x in d["rates"]
                     if isinstance(x, (list, tuple)) and len(x) >= 3]
            total = sum(r[2] for r in rates)
            for _ in range(cnt):
                roll = rng.randrange(total) if total > 0 else 0
                acc = 0
                pick = rates[-1]
                for r in rates:
                    acc += r[2]
                    if roll < acc:
                        pick = r
                        break
                resolved.append([pick[0], pick[1]])
        else:
            resolved.append([iid, cnt])
    # try experts._grant_pairs; fall back to direct state mutation if needed
    try:
        import experts as _experts
        out, res_add, bag_add = _experts._grant_pairs(st, resolved, reason)
    except Exception:  # noqa: BLE001
        out, res_add, bag_add = [], [], []
        rid_set = set()
        try:
            import experts as _experts
            rid_set = _experts._res_ids()
        except Exception:  # noqa: BLE001
            rid_set = set()
        for iid, cnt in resolved:
            if iid in rid_set:
                st.add_res(iid, cnt)
                st.note_resource_reason(iid, reason)
                res_add.append({"id": iid, "count": cnt})
            else:
                st.add_item(iid, cnt)
                bag_add.append({"id": iid, "count": cnt})
    return {"out": out, "res_add": res_add, "bag_add": bag_add,
            "resolved": resolved}


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _new_state(tl: dict, data: dict) -> dict:
    forts = {}
    for fid in _forts():
        forts[str(fid)] = {
            "owner": None, "rewards": [], "warrior_rewards": [],
            "alloc": {}, "alloc_phase": 0, "last_times": [],
            "owned_since_period": 0,
        }
    return {
        "engine": "v1", "group_id": 1,
        "season": tl["season"], "phase": tl["phase"],
        "season_start": tl["season_start"], "week_start": tl["week_start"],
        "stage": tl["stage"], "auto_prepared": False, "schedule_built": False,
        "forts": forts, "apply": {}, "battles": {},
        "season_goal": {}, "member_goal": {}, "member_joined": {},
        "goal_counts": {}, "reward_records": [], "occupy_history": {},
        "war_records": {}, "season_history": [],
        "last_phase_settle": None, "events": [],
    }


def _ensure_shape(fw: dict, tl: dict) -> bool:
    changed = False
    defaults = {
        "engine": "v1", "group_id": 1, "season": tl["season"],
        "phase": tl["phase"], "season_start": tl["season_start"],
        "week_start": tl["week_start"], "stage": tl["stage"],
        "auto_prepared": False, "schedule_built": False,
        "forts": {}, "apply": {}, "battles": {}, "season_goal": {},
        "member_goal": {}, "member_joined": {}, "goal_counts": {},
        "reward_records": [], "occupy_history": {}, "war_records": {},
        "season_history": [], "last_phase_settle": None, "events": [],
    }
    for k, v in defaults.items():
        if k not in fw or (isinstance(v, (dict, list)) and not isinstance(fw.get(k), type(v))):
            fw[k] = copy.deepcopy(v)
            changed = True
    for fid in _forts():
        row = fw["forts"].get(str(fid))
        if not isinstance(row, dict):
            row = {"owner": None, "rewards": [], "warrior_rewards": [],
                   "alloc": {}, "alloc_phase": 0, "last_times": [],
                   "owned_since_period": 0}
            fw["forts"][str(fid)] = row
            changed = True
        for k, v in (("owner", None), ("rewards", []), ("warrior_rewards", []),
                     ("alloc", {}), ("alloc_phase", 0), ("last_times", []),
                     ("owned_since_period", 0)):
            if k not in row or (isinstance(v, (dict, list)) and not isinstance(row.get(k), type(v))):
                row[k] = copy.deepcopy(v)
                changed = True
    return changed


def _period(fw: dict) -> int:
    return (_int(fw.get("season"), 1) - 1) * _phase_count() + _int(fw.get("phase"), 1)


def _phase_open_index(fw: dict) -> int:
    season = _int(fw.get("season"), 1)
    phase = _int(fw.get("phase"), 1)
    return phase if season == 1 else max(4, phase)


def _fort_open(fw: dict, fid: int) -> bool:
    cfg = _fort_cfg(fid)
    return bool(cfg and _int(cfg.get("open_phase"), 1) <= _phase_open_index(fw))


def _prepare_auto_locked(st, fw: dict, data: dict, tl: dict, now: int) -> None:
    a = _alliance(data)
    if not a:
        fw["auto_prepared"] = True
        return
    aid = _int(a.get("aid"))
    abbr = str(a.get("abbr") or "")
    name = str(a.get("name") or "")
    time_num = _int(_sys().get("time_num"), 3)
    slots_n = max(1, len(config().get("battle_times") or []))
    default_times = list(range(1, min(time_num, slots_n) + 1))
    auto_ids = []
    for fid_s, fort in (fw.get("forts") or {}).items():
        fid = _int(fid_s)
        owner = fort.get("owner")
        if not (isinstance(owner, dict) and _int(owner.get("aid")) == aid):
            continue
        if not _fort_open(fw, fid):
            continue
        if str(fid) in fw["apply"]:
            continue
        times = sorted(set(_int(x) for x in (fort.get("last_times") or [])
                           if 1 <= _int(x) <= slots_n))
        if len(times) != time_num:
            times = list(default_times)
        fw["apply"][str(fid)] = {
            "times": times, "auto": True, "aid": aid, "abbr": abbr, "name": name,
        }
        auto_ids.append(fid)
    fw["auto_prepared"] = True
    if auto_ids:
        st.audit("fort_war_auto_apply", category="event",
                 before={}, after={"fort_ids": auto_ids},
                 detail={"phase": fw.get("phase"), "times": time_num})
        _event(fw, "all_forts")


def _build_schedule_locked(st, fw: dict, data: dict, tl: dict, now: int) -> None:
    battle_times = config().get("battle_times") or []
    fight_duration = _int((config().get("fort_pro") or {}).get("fight_duration"), 7200)
    fri = _int(fw.get("week_start")) + 4 * 86400
    battles = {}
    for fid_s, app in (fw.get("apply") or {}).items():
        fid = _int(fid_s)
        times = sorted(_int(x) for x in (app.get("times") or []))
        if not times or not _fort_open(fw, fid):
            continue
        slot = times[0]
        if slot < 1 or slot > len(battle_times):
            continue
        hour = _int((battle_times[slot - 1] or {}).get("start_hour"), 0)
        start = fri + hour * 3600
        end = start + fight_duration
        battles[str(fid)] = {
            "slot": slot, "hour": hour, "start_ts": start, "end_ts": end,
            "simulated": False, "won": False, "first_capture": False,
        }
    fw["battles"] = battles
    fw["schedule_built"] = True
    st.audit("fort_war_schedule_built", category="event", before={},
             after={"battles": {k: {"slot": v["slot"], "start": v["start_ts"],
                                    "end": v["end_ts"]} for k, v in battles.items()}},
             detail={"phase": fw.get("phase"), "matchmaking": "earliest selected slot (single-alliance estimated)"})
    _event(fw, "all_forts")


def _merge_grants(dst: dict, src: dict) -> None:
    for k in ("res_add", "bag_add"):
        for row in src.get(k) or []:
            dst.setdefault(k, []).append(row)


def _member_goal_add(fw: dict, fid: int, uid: int, kind: str) -> int:
    gc = fw["goal_counts"].setdefault(str(fid), {})
    cnt = _int(gc.get(kind)) + 1
    gc[kind] = cnt
    pts = _goal_points(2 if kind == "offense" else 3, min(12, cnt))
    mg = fw["member_goal"].setdefault(str(fid), {})
    mg[str(uid)] = _int(mg.get(str(uid))) + pts
    fw["member_joined"].setdefault(str(fid), {})[str(uid)] = True
    return pts


def _simulate_battle_locked(st, fw: dict, data: dict, fid: int, b: dict,
                            now: int, tl: dict) -> dict:
    cfg = _fort_cfg(fid) or {}
    fort = fw["forts"].setdefault(str(fid), {})
    app = fw["apply"].get(str(fid)) or {}
    aid = _int(app.get("aid"))
    abbr = str(app.get("abbr") or "")
    aname = str(app.get("name") or "")
    uid = _uid(data)
    owner_before = copy.deepcopy(fort.get("owner")) if isinstance(fort.get("owner"), dict) else None
    owned_before = bool(owner_before and _int(owner_before.get("aid")) == aid)
    power = _int(live_state.compute_power(data))
    npc_power = _monster_power(_int(fw.get("group_id"), 1), fid)
    npc_eff = int(npc_power * SOLO_NPC_SCALE)
    battle_meta = None
    if owned_before:
        # already our fort; no Phaethon NPC to defeat (defense win)
        win = True
    else:
        win = power >= npc_eff and npc_eff > 0
        # --- original client battle engine: strongest lineup vs projected NPC ---
        try:
            import battle_stats as _bs
            _team = _bs.strongest_heroes(data)
            _seed = 700000 + _int(fid) * 1000 + _int(fw.get("season"), 1) * 37 + _int(fw.get("phase"), 1)
            _duel = _bs.duel_with_power(data, _team, npc_eff, power, seed=_seed,
                                        battle_type=2, limit_time=120000,
                                        battle_id=_int(fid), enemy_count=3)
            if _duel is not None:
                win = bool(_duel["win"])
                _er = _duel["result"]
                battle_meta = {
                    "engine": _duel["engine"], "seed": _seed, "win": bool(win),
                    "time": int(_er.get("battle_time") or 0),
                    "frames": int(_er.get("frames") or 0),
                    "timeout": bool(_er.get("is_timeout")),
                    "end_data": _er.get("end_data") or [],
                    "atk_rating": _duel["atk_rating"],
                    "enemy_rating": _duel["enemy_rating"],
                    "enemy_projected": True,
                }
        except Exception:  # noqa: BLE001
            battle_meta = None
    # if no alliance snapshot (should not happen for applied), skip
    period = _period(fw)
    b["simulated"] = True
    b["won"] = bool(win)
    b["first_capture"] = bool(win and not owned_before)
    b["npc_power"] = npc_power
    b["npc_effective"] = npc_eff
    b["player_power"] = power
    if battle_meta is not None:
        b["battle"] = battle_meta
    b["resolved_ts"] = int(now)
    fw["member_joined"].setdefault(str(fid), {})[str(uid)] = True
    player = str(data.get("nickname") or "Governor")
    atk = {"uid": uid, "name": player, "aname": aname, "abbr": abbr, "aid": aid}
    grant = {"res_add": [], "bag_add": []}
    rec_type = 4 if (win and owned_before) else (1 if (win and owner_before is None) else (2 if win else 3))
    rec = {"type": rec_type, "atk": atk, "time": int(now)}
    if not win and owner_before:
        rec["def"] = {"uid": 0, "name": str(owner_before.get("name") or ""),
                      "aname": str(owner_before.get("name") or ""),
                      "abbr": str(owner_before.get("abbr") or ""),
                      "aid": _int(owner_before.get("aid"))}
    wrecs = fw["war_records"].setdefault(str(fid), {})
    plist = wrecs.setdefault(str(period), [])
    if not isinstance(plist, list):
        plist = []
        wrecs[str(period)] = plist
    plist.append({"index": len(plist) + 1, "value": rec})
    # cap history size per fort / war record periods
    if len(wrecs) > 64:
        for old in sorted(wrecs, key=lambda x: _int(x))[:-64]:
            wrecs.pop(old, None)
    goal_pts = 0
    reward_desc = []
    if win:
        fort["owner"] = {"aid": aid, "abbr": abbr, "name": aname}
        fort["owned_since_period"] = period
        occ = fw["occupy_history"].setdefault(str(fid), {})
        if not isinstance(occ, dict):
            occ = {}
            fw["occupy_history"][str(fid)] = occ
        occ[str(period)] = {"index": period, "alliance": _alliance_base(data), "time": int(now)}
        if len(occ) > 160:
            for old in sorted(occ, key=lambda x: _int(x))[:-160]:
                occ.pop(old, None)
        # direct drops: first occupation rewards + occupation/control rewards
        pairs: list[list[int]] = []
        if not owned_before:
            if cfg.get("first_treasure") and _int(cfg.get("first_treasure_num")) > 0:
                pairs.append([cfg["first_treasure"], cfg["first_treasure_num"]])
            if cfg.get("occupation_treasure") and _int(cfg.get("occupation_treasure_num")) > 0:
                pairs.append([cfg["occupation_treasure"], cfg["occupation_treasure_num"]])
        if cfg.get("control_reward") and _int(cfg.get("control_reward_num")) > 0:
            pairs.append([cfg["control_reward"], cfg["control_reward_num"]])
        if pairs:
            rng = _rng("fort_war_battle", fw.get("season"), fw.get("phase"), fid, uid, now)
            g = _grant_pairs_locked(st, pairs, "fort_war_battle", rng)
            _merge_grants(grant, g)
            reward_desc.append({"drops": pairs, "granted": g.get("resolved")})
        # distributable pools for this phase
        sp = _special_row(_int(fw.get("group_id"), 1), fid, _int(fw.get("phase"), 1))
        if sp and len(sp.get("special_reward") or []) >= 2:
            fort["rewards"] = [{"id": _int(sp["special_reward"][0]),
                                "count": _int(sp["special_reward"][1])}]
        else:
            fort["rewards"] = []
        if cfg.get("warriors_treasure") and _int(cfg.get("warriors_treasure_num")) > 0:
            fort["warrior_rewards"] = [{"id": _int(cfg["warriors_treasure"]),
                                        "count": _int(cfg["warriors_treasure_num"])}]
        else:
            fort["warrior_rewards"] = []
        fort["alloc"] = {}
        fort["alloc_phase"] = period
        goal_pts = _member_goal_add(fw, fid, uid, "defense" if owned_before else "offense")
    _queue_grant_events(fw, grant)
    _event(fw, "fort_info", fid=fid)
    st.audit(
        "fort_war_battle_resolved", category="event",
        before={"fort_id": fid, "owner": owner_before, "power": power},
        after={"fort_id": fid, "owner": fort.get("owner"), "won": bool(win),
               "first_capture": bool(b["first_capture"]), "goal": goal_pts},
        detail={"season": fw.get("season"), "phase": fw.get("phase"),
                "period": period, "slot": b.get("slot"), "hour": b.get("hour"),
                "npc_power": npc_power, "npc_effective": npc_eff,
                "solo_npc_scale": SOLO_NPC_SCALE, "rewards": reward_desc,
                "war_record_type": rec_type, "reward_record_type": rec_type})
    try:
        import puzzle as _puzzle
        _puzzle.on_event(st, "fortress_fight", 1, now)
    except Exception:  # noqa: BLE001
        pass
    return grant


def _simulate_due_locked(st, fw: dict, data: dict, now: int, tl: dict) -> bool:
    changed = False
    for fid_s, b in list((fw.get("battles") or {}).items()):
        if not isinstance(b, dict) or b.get("simulated"):
            continue
        if now >= _int(b.get("end_ts")):
            _simulate_battle_locked(st, fw, data, _int(fid_s), b, now, tl)
            changed = True
    return changed


def _finalize_old_phase_locked(st, fw: dict, data: dict, now: int, tl: dict) -> bool:
    """Simulate any due old battles then add cumulative season points for the
    forts the alliance owns at the end of the stored phase."""
    old_season, old_phase = _int(fw.get("season"), 1), _int(fw.get("phase"), 1)
    # Offline catch-up: if the service was not visited during the old phase's
    # sign-up/fight windows, prepare auto applications / schedules for that
    # old phase before simulating its battles and awarding season points.
    old_week = _int(fw.get("week_start"))
    old_tl = dict(tl)
    old_tl.update({
        "week_start": old_week, "fri": old_week + 4 * 86400,
        "sat": old_week + 5 * 86400, "next_mon": old_week + 7 * 86400,
        "season": old_season, "phase": old_phase,
    })
    if not fw.get("auto_prepared"):
        _prepare_auto_locked(st, fw, data, old_tl, now)
    if not fw.get("schedule_built") and fw.get("apply"):
        _build_schedule_locked(st, fw, data, old_tl, now)
    changed = _simulate_due_locked(st, fw, data, now, old_tl)
    a = _alliance(data)
    if not a:
        return changed
    aid = _int(a.get("aid"))
    integrals = _sys().get("integrals") or {}
    pts = 0
    owned = []
    for fid_s, fort in (fw.get("forts") or {}).items():
        owner = fort.get("owner") if isinstance(fort, dict) else None
        if isinstance(owner, dict) and _int(owner.get("aid")) == aid:
            cfg = _fort_cfg(fid_s) or {}
            p = _int(integrals.get(str(cfg.get("type"))) if isinstance(integrals, dict) else 0)
            if p <= 0:
                p = _int(cfg.get("goal"), 0)
            pts += p
            owned.append(_int(fid_s))
    sg = fw.setdefault("season_goal", {})
    old_goal = _int(sg.get(str(aid)))
    new_goal = old_goal + pts
    sg[str(aid)] = new_goal
    fw["last_phase_settle"] = {
        "season": old_season, "phase": old_phase, "points": pts,
        "goal": new_goal, "forts": owned, "ts": int(now),
    }
    st.audit("fort_war_phase_settle", category="event",
             before={"season": old_season, "phase": old_phase, "goal": old_goal},
             after={"season": old_season, "phase": old_phase, "goal": new_goal},
             detail={"points": pts, "forts": owned, "integrals": integrals})
    _event(fw, "goal")
    return True


def _settle_season_locked(st, fw: dict, data: dict, now: int, tl: dict) -> None:
    old_season = _int(fw.get("season"), 1)
    a = _alliance(data)
    points = _goal_for(data)
    row = season_reward_for_points(points) if points > 0 else None
    rewards = [{"id": i, "count": c} for i, c in (row.get("rewards") or [])] if row else []
    mail_id = 0
    if rewards:
        mail = _append_mail_locked(
            data, now, "Fortress Season Reward",
            "Fortress season %d reward (%d season points)." % (old_season, points),
            rewards, deadline=now + 30 * 86400,
            extra={"fort_war_season": True, "season": old_season, "goal": points})
        mail_id = _int(mail.get("id"))
        _event(fw, "mail", mid=mail_id)
    hist = fw.setdefault("season_history", [])
    hist.append({
        "season": old_season, "goal": points, "range": (row or {}).get("range"),
        "rewards": rewards, "mail_id": mail_id, "settled_ts": int(now),
        "group_id": _int(fw.get("group_id"), 1),
    })
    del hist[:-8]
    st.audit("fort_war_season_settle", category="event",
             before={"season": old_season, "goal": points},
             after={"next_season": old_season + 1, "goal": 0, "mail_id": mail_id},
             detail={"range": (row or {}).get("range"), "rewards": rewards})
    # season reset: buildings return to Phaethon mercenaries
    for fort in (fw.get("forts") or {}).values():
        if not isinstance(fort, dict):
            continue
        fort["owner"] = None
        fort["rewards"] = []
        fort["warrior_rewards"] = []
        fort["alloc"] = {}
        fort["alloc_phase"] = 0
        fort["last_times"] = []
        fort["owned_since_period"] = 0
    fw["season_goal"] = {}
    fw["member_goal"] = {}
    fw["member_joined"] = {}
    fw["goal_counts"] = {}
    fw["reward_records"] = []
    fw["last_phase_settle"] = None


def _reset_for_phase_locked(st, fw: dict, data: dict, tl: dict, now: int) -> None:
    new_season = _int(tl.get("season")) != _int(fw.get("season"))
    old_season = _int(fw.get("season"), 1)
    old_phase = _int(fw.get("phase"), 1)
    if not new_season:
        # same-season phase rollover: rewards from previous phase expire
        for fort in (fw.get("forts") or {}).values():
            if isinstance(fort, dict):
                fort["rewards"] = []
                fort["warrior_rewards"] = []
                fort["alloc"] = {}
                fort["alloc_phase"] = 0
        fw["member_joined"] = {}
    fw["season"] = _int(tl["season"])
    fw["phase"] = _int(tl["phase"])
    fw["season_start"] = _int(tl["season_start"])
    fw["week_start"] = _int(tl["week_start"])
    fw["stage"] = _int(tl["stage"])
    fw["auto_prepared"] = False
    fw["schedule_built"] = False
    fw["apply"] = {}
    fw["battles"] = {}
    st.audit("fort_war_season_start" if new_season else "fort_war_phase_start",
             category="event",
             before={"season": old_season, "phase": old_phase},
             after={"season": fw["season"], "phase": fw["phase"],
                    "index": _phase_open_index(fw)},
             detail={"period": _period(fw), "ts": int(now)})
    _event(fw, "activity")
    _event(fw, "all_forts")


def _week_timeline(base: dict, week_start: int, season: int, phase: int,
                   stage: int = STAGE_SIGN_UP) -> dict:
    """Timeline dict for a historical/next week inside offline catch-up."""
    ws = int(week_start)
    phases = _phase_count()
    day = max(1, _start_week_day()) - 1
    fri = ws + 4 * 86400
    sat = ws + 5 * 86400
    nmon = ws + 7 * 86400
    out = dict(base)
    out.update({
        "week_start": ws,
        "week_idx": max(0, (ws - _int(base.get("anchor"))) // 604800),
        "season": int(season), "phase": int(phase), "stage": int(stage),
        "stage_start": ws, "end_time": nmon,
        "tue": ws + day * 86400, "fri": fri, "sat": sat, "next_mon": nmon,
        "protect_endtime": nmon if int(stage) in (STAGE_FIGHT, STAGE_PROTECT) else 0,
        "index": int(phase) if int(season) == 1 else max(4, int(phase)),
        "period": (int(season) - 1) * phases + int(phase),
        "season_start": _int(base.get("anchor")) + ((int(season) - 1) * phases) * 604800,
    })
    return out


# Hard safety limit for offline week-by-week catch-up (~11.5 years).
_MAX_CATCHUP_WEEKS = 600


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    tl = timeline(st.data, now)
    changed = False
    with st.lock:
        data = st.data
        fw = data.get("fort_war")
        if not isinstance(fw, dict):
            fw = _new_state(tl, data)
            data["fort_war"] = fw
            changed = True
            st.audit("fort_war_init", category="event", before={},
                     after={"season": fw["season"], "phase": fw["phase"]},
                     detail={"group_id": fw["group_id"], "ts": int(now)})
        if _ensure_shape(fw, tl):
            changed = True
        # Offline progression: roll every missed week one at a time so phases
        # (auto applications, scheduled battles, defense wins, season points,
        # season settlement mail) are processed even if the account was away
        # for multiple weeks/seasons.
        cur_week = _int(tl["week_start"])
        phases = _phase_count()
        guard = 0
        while _int(fw.get("week_start")) < cur_week and guard < _MAX_CATCHUP_WEEKS:
            guard += 1
            old_ws = _int(fw.get("week_start"))
            old_season = _int(fw.get("season"), 2)
            old_phase = _int(fw.get("phase"), 2)
            _finalize_old_phase_locked(st, fw, data, now, tl)
            next_ws = old_ws + 7 * 86400
            if old_phase >= phases:
                _settle_season_locked(st, fw, data, now, tl)
                next_season, next_phase = old_season + 1, 1
            else:
                next_season, next_phase = old_season, old_phase + 1
            lands_current = next_ws >= cur_week
            next_tl = _week_timeline(
                tl, cur_week if lands_current else next_ws,
                next_season, next_phase,
                stage=_int(tl["stage"]) if lands_current else STAGE_SIGN_UP)
            _reset_for_phase_locked(st, fw, data, next_tl, now)
            changed = True
            if not lands_current:
                # Complete the missed week immediately: owned forts auto-apply,
                # slots become battles, and every due battle resolves now.
                _prepare_auto_locked(st, fw, data, next_tl, now)
                _build_schedule_locked(st, fw, data, next_tl, now)
                _simulate_due_locked(st, fw, data, now, next_tl)
        if _int(fw.get("week_start")) < cur_week:
            # Safety cap reached: fast-forward the stale timeline without
            # inventing rewards for the remaining skipped weeks.
            next_tl = _week_timeline(tl, cur_week, _int(tl["season"]),
                                     _int(tl["phase"]), stage=_int(tl["stage"]))
            _reset_for_phase_locked(st, fw, data, next_tl, now)
            changed = True
        if _int(fw.get("stage")) != _int(tl["stage"]):
            fw["stage"] = _int(tl["stage"])
            changed = True
            _event(fw, "activity")
        if _int(tl["stage"]) >= STAGE_SIGN_UP and not fw.get("auto_prepared"):
            _prepare_auto_locked(st, fw, data, tl, now)
            changed = True
        if _int(tl["stage"]) >= STAGE_FIGHT and not fw.get("schedule_built"):
            _build_schedule_locked(st, fw, data, tl, now)
            changed = True
        if _simulate_due_locked(st, fw, data, now, tl):
            changed = True
        if changed:
            st.save()
    return changed


# ---------------------------------------------------------------------------
# payloads
# ---------------------------------------------------------------------------

def activity_payload(fw: dict, data: dict, now: int) -> dict:
    tl = timeline(data, now)
    return {
        "season": _int(tl["season"]), "phase": _int(tl["phase"]),
        "stage": _int(tl["stage"]), "end_time": _int(tl["end_time"]),
        "index": _int(tl["index"]),
        "protect_endtime": _int(tl["protect_endtime"]),
        "group_id": _int(fw.get("group_id"), 1),
    }


def _fort_state(fw: dict, fid: int, now: int, tl: dict) -> tuple[int, int, int, int]:
    """Return (state, end_time, settle_begin_ts, applied)."""
    fid_s = str(fid)
    app = (fw.get("apply") or {}).get(fid_s)
    if not isinstance(app, dict):
        return FORT_NOT_START, 0, 0, 0
    b = (fw.get("battles") or {}).get(fid_s)
    fort = (fw.get("forts") or {}).get(fid_s) or {}
    if not isinstance(b, dict):
        # sign-up before scheduling: battle day is Friday 00:00 UTC
        return FORT_PREPARATION, _int(tl["fri"]), 0, 1
    start, end = _int(b.get("start_ts")), _int(b.get("end_ts"))
    if now < start:
        return FORT_PREPARATION, start, 0, 1
    if now < end:
        return FORT_FIGHT, end, 0, 1
    has_rewards = bool(fort.get("rewards") or fort.get("warrior_rewards"))
    return FORT_PROTECT, _int(tl["protect_endtime"]) or _int(tl["next_mon"]), (end if has_rewards else 0), 1


def fort_payload(fw: dict, data: dict, fid: int, now: int, tl: dict | None = None) -> dict:
    fid = _int(fid)
    tl = tl or timeline(data, now)
    fort = (fw.get("forts") or {}).get(str(fid)) or {}
    app = (fw.get("apply") or {}).get(str(fid)) or {}
    state, end_time, settle_begin, applied = _fort_state(fw, fid, now, tl)
    out = {
        "id": fid, "state": state,
        "times": [_int(x) for x in (app.get("times") or [])],
        "end_time": _int(end_time),
        "auto_apply": bool(app.get("auto")) if applied else False,
        "applied": bool(applied),
        "settle_begin_ts": _int(settle_begin),
    }
    owner = fort.get("owner")
    if isinstance(owner, dict) and _int(owner.get("aid")) > 0:
        out["owner"] = {"aid": _int(owner.get("aid")),
                        "abbr": str(owner.get("abbr") or ""),
                        "name": str(owner.get("name") or "")}
    rw = [{"id": _int(x.get("id")), "count": _int(x.get("count"))}
          for x in (fort.get("rewards") or []) if isinstance(x, dict) and _int(x.get("count")) > 0]
    ww = [{"id": _int(x.get("id")), "count": _int(x.get("count"))}
          for x in (fort.get("warrior_rewards") or []) if isinstance(x, dict) and _int(x.get("count")) > 0]
    out["rewards"] = rw
    out["warrior_rewards"] = ww
    return out


def apply_data_list(fw: dict) -> list[dict]:
    out = []
    for fid_s in sorted((fw.get("apply") or {}), key=lambda x: _int(x)):
        app = fw["apply"].get(fid_s) or {}
        if not _fort_cfg(fid_s):
            continue
        out.append({"id": _int(fid_s), "times": [_int(x) for x in (app.get("times") or [])]})
    return out


def init_payload(data: dict, now: int, state=None) -> dict:
    if state is not None:
        try:
            ensure_state(state, now)
        except Exception as e:  # noqa: BLE001
            print("[fort_war init] ensure failed: %r" % (e,), flush=True)
    fw = data.get("fort_war") if isinstance(data.get("fort_war"), dict) else {}
    tl = timeline(data, now)
    activity = activity_payload(fw, data, now)
    payload = {
        "activity": activity, "goal": _goal_for(data),
        "apply_data": apply_data_list(fw) if fw else [],
    }
    return payload


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """notify_fortwar_activity_init for natural accounts with a qualifying
    real alliance (level >= apply_alliance_lv), otherwise no push (keeps the
    56-push fresh natural baseline)."""
    data = state.data if hasattr(state, "data") else state
    if not _natural(data):
        return []
    if _access_error(data) != 0 and not event_force.enabled(data):
        return []
    now = _now() if now is None else int(now)
    if hasattr(state, "data"):
        try:
            ensure_state(state, now)
        except Exception as e:  # noqa: BLE001
            print("[fort_war init_pushes] failed: %r" % (e,), flush=True)
    return [("notify_fortwar_activity_init", init_payload(data, now))]


# ---------------------------------------------------------------------------
# flush events
# ---------------------------------------------------------------------------

def flush_events(srv, conn, st, now: int | None = None) -> bool:
    data = st.data
    now = _now() if now is None else int(now)
    with st.lock:
        fw = data.get("fort_war")
        if not isinstance(fw, dict):
            return False
        events = fw.get("events")
        if not isinstance(events, list) or not events:
            return False
        fw["events"] = []
        st.save()
    tl = timeline(data, now)
    sent = False
    for ev in events:
        kind = ev.get("kind")
        try:
            if kind == "activity":
                push(srv, conn, "notify_fortwar_activity_update",
                     {"activity": activity_payload(fw, data, now)})
                sent = True
            elif kind == "all_forts":
                push(srv, conn, "notify_all_fortwar_forts_info", {
                    "forts": [fort_payload(fw, data, _int(fid), now, tl)
                              for fid in sorted(_forts(), key=lambda x: _int(x))],
                    "goal": _goal_for(data)})
                sent = True
            elif kind == "fort_apply":
                fid = _int(ev.get("fid"))
                if _fort_cfg(fid):
                    push(srv, conn, "notify_fortwar_alliance_apply_update",
                         {"fort": fort_payload(fw, data, fid, now, tl)})
                    sent = True
            elif kind == "fort_del":
                fid = _int(ev.get("fid"))
                push(srv, conn, "notify_fortwar_alliance_apply_update",
                     {"del_fort_id": fid})
                sent = True
            elif kind == "fort_info":
                fid = _int(ev.get("fid"))
                if _fort_cfg(fid):
                    push(srv, conn, "notify_fortwar_fortinfo_update",
                         {"fort": fort_payload(fw, data, fid, now, tl)})
                    sent = True
            elif kind == "goal":
                push(srv, conn, "notify_fortwar_alliance_goal_update",
                     {"goal": _goal_for(data)})
                sent = True
            elif kind == "mail":
                mid = _int(ev.get("mid"))
                mail = next((m for m in (data.get("mail", {}).get("mails") or [])
                             if isinstance(m, dict) and _int(m.get("id")) == mid), None)
                if isinstance(mail, dict):
                    push(srv, conn, "notify_new_mail_syn",
                         {"mail_cover_info": features._mail_cover(mail)})
                    sent = True
            elif kind == "resource" and ev.get("data"):
                push(srv, conn, "notify_resource_update",
                     {"type": "add", "data": ev.get("data") or []})
                sent = True
            elif kind == "backpack" and ev.get("data"):
                push(srv, conn, "notify_backpack_update",
                     {"type": "add", "data": ev.get("data") or []})
                sent = True
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[fort_war push] %s failed: %r" % (kind, e))
            except Exception:  # noqa: BLE001
                pass
    return sent


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _valid_times(raw) -> list[int] | None:
    if not isinstance(raw, (list, tuple)):
        return None
    times = []
    for x in raw:
        try:
            times.append(int(x))
        except (TypeError, ValueError):
            return None
    time_num = _int(_sys().get("time_num"), 3)
    slots_n = len(config().get("battle_times") or [])
    if len(times) != time_num or len(set(times)) != time_num:
        return None
    if any(t < 1 or t > slots_n for t in times):
        return None
    return sorted(times)


def _manual_type_count(fw: dict, ftype: int) -> int:
    n = 0
    for fid_s, app in (fw.get("apply") or {}).items():
        if isinstance(app, dict) and not app.get("auto"):
            cfg = _fort_cfg(fid_s) or {}
            if _int(cfg.get("type")) == int(ftype):
                n += 1
    return n


def _h_apply_fort(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    times = _valid_times((req or {}).get("times"))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        tl = timeline(data, now)
        if _int(fw.get("stage")) != STAGE_SIGN_UP:
            return ok(code=E_NOT_APPLY_STAGE)
        cfg = _fort_cfg(fid)
        if not cfg:
            return ok(code=E_COND)
        if not _fort_open(fw, fid):
            return ok(code=E_FORT_NOT_OPEN)
        if times is None:
            return ok(code=E_COND)
        fid_s = str(fid)
        existing = (fw.get("apply") or {}).get(fid_s)
        if isinstance(existing, dict) and existing.get("auto"):
            return ok(code=E_CANNOT_CANCEL_AUTO)
        if not isinstance(existing, dict):
            ftype = _int(cfg.get("type"))
            if _manual_type_count(fw, ftype) >= 1:
                return ok(code=E_ALLIANCE_NOT_ALLOW)
            if len([1 for a in (fw.get("apply") or {}).values()
                    if isinstance(a, dict) and not a.get("auto")]) >= 2:
                return ok(code=E_ALLIANCE_NOT_ALLOW)
        a = _alliance(data) or {}
        aid, abbr, aname = _int(a.get("aid")), str(a.get("abbr") or ""), str(a.get("name") or "")
        before = copy.deepcopy(existing) if isinstance(existing, dict) else None
        fw["apply"][fid_s] = {"times": times, "auto": False, "aid": aid,
                              "abbr": abbr, "name": aname}
        fort = fw["forts"].setdefault(fid_s, {})
        fort["last_times"] = list(times)
        st.save()
        st.audit("fort_war_apply_fort", category="event",
                 before={"applied": bool(existing), "times": (before or {}).get("times")},
                 after={"id": fid, "times": times, "type": _int(cfg.get("type"))},
                 detail={"phase": fw.get("phase"), "auto": False})
        _event(fw, "fort_apply", fid=fid)
    return ok()


def _h_cancel_apply(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        if _int(fw.get("stage")) != STAGE_SIGN_UP:
            return ok(code=E_NOT_APPLY_STAGE)
        app = (fw.get("apply") or {}).get(str(fid))
        if not isinstance(app, dict):
            return ok(code=E_COND)
        if app.get("auto"):
            return ok(code=E_CANNOT_CANCEL_AUTO)
        before = copy.deepcopy(app)
        fw["apply"].pop(str(fid), None)
        st.save()
        st.audit("fort_war_cancel_apply_fort", category="event",
                 before={"id": fid, "times": before.get("times")}, after={"applied": False},
                 detail={"phase": fw.get("phase")})
        _event(fw, "fort_del", fid=fid)
    return ok()


def _parse_dispense(req: dict) -> list[tuple[int, int, int]] | None:
    """Accept pysproto decoded maps and Lua-style maps; return [(uid,item,cnt)].
    Returns None on malformed input; mixed item ids are returned then rejected."""
    raw = (req or {}).get("data")
    rows = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            uid = _int((v or {}).get("uid") if isinstance(v, dict) else 0) or _int(k)
            rewards = (v or {}).get("rewards") if isinstance(v, dict) else None
            rows.append((uid, rewards))
    elif isinstance(raw, list):
        for v in raw:
            if not isinstance(v, dict):
                continue
            uid = _int(v.get("uid"))
            rows.append((uid, v.get("rewards")))
    out = []
    for uid, rewards in rows:
        if uid <= 0:
            return None
        pairs = []
        if isinstance(rewards, dict):
            for k, v in rewards.items():
                if isinstance(v, dict):
                    iid = _int(v.get("id") or k)
                    cnt = _int(v.get("count"))
                else:
                    iid = _int(v.get("id") if isinstance(v, dict) else k)
                    cnt = _int(v)
                if iid > 0 and cnt > 0:
                    pairs.append((iid, cnt))
        elif isinstance(rewards, list):
            for v in rewards:
                if not isinstance(v, dict):
                    continue
                iid, cnt = _int(v.get("id")), _int(v.get("count"))
                if iid > 0 and cnt > 0:
                    pairs.append((iid, cnt))
        for iid, cnt in pairs:
            out.append((uid, iid, cnt))
    return out or None


def _pool_find(pool: list, iid: int) -> dict | None:
    for row in pool or []:
        if isinstance(row, dict) and _int(row.get("id")) == int(iid) and _int(row.get("count")) > 0:
            return row
    return None


def _pool_consume(pool: list, iid: int, cnt: int) -> None:
    row = _pool_find(pool, iid)
    if not row:
        return
    row["count"] = _int(row.get("count")) - int(cnt)
    if row["count"] <= 0:
        pool[:] = [r for r in pool if r is not row]


def _h_dispense_rewards(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    parsed = _parse_dispense(req)
    a = _alliance(data) or {}
    aid = _int(a.get("aid"))
    uid_self = _uid(data)
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        if not _fort_cfg(fid):
            return ok(code=E_COND)
        fort = fw["forts"].get(str(fid)) or {}
        owner = fort.get("owner")
        if not (isinstance(owner, dict) and _int(owner.get("aid")) == aid):
            return ok(code=E_NOT_OCCUPY)
        tl = timeline(data, now)
        b = (fw.get("battles") or {}).get(str(fid)) or {}
        settle_begin = _int(b.get("end_ts"))
        deadline = min(settle_begin + _int(_sys().get("distribute_time_limit"), 86400),
                       _int(tl["next_mon"]) - 86400)
        if settle_begin <= 0 or now < settle_begin or now >= deadline:
            return ok(code=E_NOT_DISPENSE_TIME)
        if not (fort.get("rewards") or fort.get("warrior_rewards")):
            return ok(code=E_CANNOT_DISTRIBUTE)
        if not parsed:
            return ok(code=E_DISPENSE_FAIL)
        item_ids = {iid for _u, iid, _c in parsed}
        if len(item_ids) != 1:
            return ok(code=E_DISPENSE_MIX)
        iid = next(iter(item_ids))
        sp = _special_row(_int(fw.get("group_id"), 1), fid, _int(fw.get("phase"), 1)) or {}
        sp_item = _int((sp.get("special_reward") or [0, 0])[0])
        sp_total = _int((sp.get("special_reward") or [0, 0])[1])
        sp_cap = _int((sp.get("special_reward_limit") or [0, 0])[1])
        cfg = _fort_cfg(fid) or {}
        w_item = _int(cfg.get("warriors_treasure"))
        w_cap = _int(cfg.get("warriors_ceiling"), 1)
        if iid == sp_item and sp_item > 0:
            pool = fort.get("rewards") or []
            cap = sp_cap
        elif iid == w_item and w_item > 0:
            pool = fort.get("warrior_rewards") or []
            cap = w_cap
        else:
            return ok(code=E_DISPENSE_FAIL)
        # members only
        members = {_int(m.get("uid")) for m in (a.get("members") or []) if isinstance(m, dict)}
        for u, _i, _c in parsed:
            # single-player state only has the local account's inventory; never
            # credit another member's allocation into this player's bags.
            if u not in members or int(u) != int(uid_self):
                return ok(code=E_NOT_MEMBER)
        # aggregate by uid
        per_uid: dict[int, int] = {}
        for u, _i, c in parsed:
            per_uid[u] = per_uid.get(u, 0) + c
        total = sum(per_uid.values())
        row = _pool_find(pool, iid)
        remain = _int(row.get("count")) if row else 0
        if total <= 0:
            return ok(code=E_DISPENSE_FAIL)
        if total > remain:
            return ok(code=E_DISTRIBUTE_NOT_ENOUGH)
        alloc = fort.setdefault("alloc", {})
        if not isinstance(alloc, dict):
            alloc = {}
            fort["alloc"] = alloc
        for u, c in per_uid.items():
            cur = _int((alloc.get(str(u)) or {}).get(str(iid)))
            if cur + c > cap:
                return ok(code=E_DISTRIBUTE_OVER_LIMIT)
        # apply allocation
        _pool_consume(pool, iid, total)
        grants = {"res_add": [], "bag_add": []}
        records = []
        for u, c in sorted(per_uid.items()):
            ua = alloc.setdefault(str(u), {})
            ua[str(iid)] = _int(ua.get(str(iid))) + c
            rng = _rng("fort_war_dispense", fw.get("season"), fw.get("phase"),
                       fid, u, iid, now, c)
            g = _grant_pairs_locked(st, [[iid, c]], "fort_war_dispense", rng)
            _merge_grants(grants, g)
            rec = {
                "to_uid": int(u), "assigner": int(uid_self),
                "assigner_rank": _self_rank(data), "assign_ts": int(now),
                "assign_reward": [{"id": iid, "count": c}],
                "fort_id": int(fid), "period": _period(fw),
            }
            records.append(rec)
        rl = fw.setdefault("reward_records", [])
        rl.extend(records)
        cap_rec = max(20, _int(_sys().get("record_limit"), 200))
        if len(rl) > cap_rec:
            del rl[:-cap_rec]
        st.save()
        st.audit("fort_war_dispense_rewards", category="event",
                 before={"fort_id": fid, "pool_remaining": remain},
                 after={"fort_id": fid, "pool_remaining": remain - total},
                 detail={"item_id": iid, "total": total, "allocations": per_uid,
                         "per_member_cap": cap, "grants": grants.get("resolved"),
                         "reward_kind": "special" if iid == sp_item else "warrior",
                         "period": _period(fw)})
        _queue_grant_events(fw, grants)
        _event(fw, "fort_info", fid=fid)
    return ok()


def _h_season_goal_rank(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        a = _alliance(data) or {}
        aid = _int(a.get("aid"))
        goals = []
        for k, v in (fw.get("season_goal") or {}).items():
            goals.append({"aid": _int(k), "goal": _int(v)})
        if aid and not any(g["aid"] == aid for g in goals):
            goals.append({"aid": aid, "goal": 0})
        goals.sort(key=lambda g: (-_int(g["goal"]), _int(g["aid"])))
        alliances = [_alliance_base(data)] if aid else []
        return ok(goals=goals, alliances=alliances)


def _h_reward_record(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        records = []
        for r in reversed(fw.get("reward_records") or []):
            if not isinstance(r, dict):
                continue
            records.append({
                "to_uid": _int(r.get("to_uid")), "assigner": _int(r.get("assigner")),
                "assigner_rank": _int(r.get("assigner_rank")),
                "assign_ts": _int(r.get("assign_ts")),
                "assign_reward": [{"id": _int(x.get("id")), "count": _int(x.get("count"))}
                                  for x in (r.get("assign_reward") or [])
                                  if isinstance(x, dict)],
            })
        return ok(data=records)


def _h_reward_record_by_fort(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        fort = fw["forts"].get(str(fid)) or {}
        alloc = fort.get("alloc") if isinstance(fort.get("alloc"), dict) else {}
        records = []
        for uid_s, items in alloc.items():
            if not isinstance(items, dict):
                continue
            rows = [{"id": _int(i), "count": _int(c)} for i, c in items.items() if _int(c) > 0]
            if rows:
                records.append({"uid": _int(uid_s), "value": rows})
        goal_rows = []
        mg = fw.get("member_goal", {}).get(str(fid), {})
        members = (_alliance(data) or {}).get("members") or []
        uids = sorted({_int(m.get("uid")) for m in members if isinstance(m, dict)} |
                      {_int(u) for u in (mg or {})})
        for u in uids:
            goal_rows.append({"uid": u, "goal": _int((mg or {}).get(str(u)))})
        return ok(data=records, goal_data=goal_rows)


def _h_goal_data(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        mg = fw.get("member_goal", {}).get(str(fid), {}) or {}
        joined = fw.get("member_joined", {}).get(str(fid), {}) or {}
        members = (_alliance(data) or {}).get("members") or []
        uids = sorted({_int(m.get("uid")) for m in members if isinstance(m, dict)} |
                      {_int(u) for u in mg} | {_int(u) for u in joined})
        old, new = [], []
        for u in uids:
            goal = _int(mg.get(str(u)))
            is_join = bool(joined.get(str(u))) or (str(fid) in (fw.get("apply") or {}) and u == _uid(data))
            old.append({"uid": u, "goal": goal})
            new.append({"uid": u, "value": {"goal": goal, "is_join": bool(is_join)}})
        return ok(goal_data=old, new_goal_data=new)


def _h_occupy_history(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    try:
        start_index = _int((req or {}).get("start_index"))
        num = _int((req or {}).get("num"), 20)
    except Exception:  # noqa: BLE001
        start_index, num = 0, 20
    num = max(1, min(num or 20, 100))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        hist = (fw.get("occupy_history") or {}).get(str(fid)) or {}
        entries = {}
        for k, v in hist.items():
            if isinstance(v, dict) and _int(v.get("index")):
                entries[_int(v["index"])] = v
        max_index = max(entries) if entries else 0
        if max_index <= 0:
            return ok(data=[], max_index=0)
        hi = start_index if start_index > 0 else max_index
        hi = min(hi, max_index)
        # Client PivotFightCtrl.FortwarOccupyHistoryRsp computes its lower
        # bound as max(1, (start_index or max_index) - num) and indexes the
        # received map directly by period number, so match that range.
        lo = max(1, hi - num)
        rows = []
        for idx in sorted(entries):
            if lo <= idx <= hi:
                v = entries[idx]
                rows.append({"index": idx, "value": {
                    "alliance": v.get("alliance") or {}, "time": _int(v.get("time"))}})
        return ok(data=rows, max_index=max_index)


def _h_war_record(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    fid = _int((req or {}).get("id"))
    start_index = _int((req or {}).get("start_index"))
    num = _int((req or {}).get("num"), 20) or 20
    num = max(1, min(num, _int(_sys().get("record_limit"), 200)))
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        period = _period(fw)
        all_recs = ((fw.get("war_records") or {}).get(str(fid)) or {}).get(str(period)) or []
        by_index = {}
        for r in all_recs:
            if isinstance(r, dict) and _int(r.get("index")) > 0:
                by_index[_int(r["index"])] = r
        if not by_index:
            return ok(data=[])
        max_idx = max(by_index)
        hi = start_index if start_index > 0 else max_idx
        hi = min(hi, max_idx)
        lo = max(1, hi - num + 1)
        # latest first (index descending), new_index..start_index range
        rows = []
        for idx in range(hi, lo - 1, -1):
            r = by_index.get(idx)
            if not isinstance(r, dict):
                continue
            val = copy.deepcopy(r.get("value") or {})
            atk = val.get("atk")
            if isinstance(atk, dict):
                val["atk"] = {"uid": _int(atk.get("uid")), "name": str(atk.get("name") or ""),
                              "aname": str(atk.get("aname") or ""),
                              "abbr": str(atk.get("abbr") or ""), "aid": _int(atk.get("aid"))}
            dfn = val.get("def")
            if isinstance(dfn, dict):
                val["def"] = {"uid": _int(dfn.get("uid")), "name": str(dfn.get("name") or ""),
                              "aname": str(dfn.get("aname") or ""),
                              "abbr": str(dfn.get("abbr") or ""), "aid": _int(dfn.get("aid"))}
            else:
                val.pop("def", None)
            rows.append({"index": _int(r.get("index")), "value": val})
        return ok(data=rows)


def _h_fight_members(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    raw = (req or {}).get("fort_ids") or []
    fids = []
    for x in raw:
        try:
            fids.append(int(x))
        except (TypeError, ValueError):
            pass
    uid = _uid(data)
    members = []
    with st.lock:
        ensure_state(st, now)
        fw = data["fort_war"]
        for fid in fids:
            if not _fort_cfg(fid):
                continue
            app = (fw.get("apply") or {}).get(str(fid))
            if not isinstance(app, dict):
                continue
            # only members present at battle start (single-player: self)
            b = (fw.get("battles") or {}).get(str(fid)) or {}
            if b and _int(b.get("start_ts")) > 0 and _int(app.get("aid")) != _int((_alliance(data) or {}).get("aid")):
                continue
            members.append({"fort_id": fid, "uid_set": [{"uid": uid, "b": True}]})
        return ok(members=members)


def _h_watch_fort_info(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = st.data["fort_war"]
        _event(fw, "activity")
        _event(fw, "all_forts")
        st.save()
    return ok()


def _h_rsp_fort_info(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    now = _now()
    with st.lock:
        ensure_state(st, now)
        return ok()


def _h_apply_data(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = st.data["fort_war"]
        return ok(apply_data=apply_data_list(fw))


# ---------------------------------------------------------------------------
# dispatch / registration
# ---------------------------------------------------------------------------

def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is None:
        return ok(code=E_COND)
    return fn(srv, conn, req)


def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    if name in CHEAT_NAMES:
        return ok(code=E_COND)
    need_rank = name in RANK4_NAMES
    err = _access_error(data, need_rank=need_rank)
    if err:
        # every fortwar endpoint has a code field except rank_range-style;
        # all REQ_NAMES responses here include code 0.
        return ok(code=err)
    try:
        if name == "req_fortwar_apply_fort":
            res = _h_apply_fort(srv, conn, name, req)
        elif name == "req_fortwar_cancel_apply_fort":
            res = _h_cancel_apply(srv, conn, name, req)
        elif name == "req_fortwar_dispense_rewards":
            res = _h_dispense_rewards(srv, conn, name, req)
        elif name == "req_fortwar_season_goal_rank":
            res = _h_season_goal_rank(srv, conn, name, req)
        elif name == "req_fortwar_alliance_reward_record":
            res = _h_reward_record(srv, conn, name, req)
        elif name == "req_fortwar_alliance_reward_record_by_fort":
            res = _h_reward_record_by_fort(srv, conn, name, req)
        elif name == "req_fortwar_occupy_history":
            res = _h_occupy_history(srv, conn, name, req)
        elif name == "req_fortwar_goal_data":
            res = _h_goal_data(srv, conn, name, req)
        elif name == "req_fortwar_war_record":
            res = _h_war_record(srv, conn, name, req)
        elif name == "req_world_fort_pro_fight_members":
            res = _h_fight_members(srv, conn, name, req)
        elif name == "req_watch_fortwar_fort_info":
            res = _h_watch_fort_info(srv, conn, name, req)
        elif name == "req_rsp_fortwar_fort_info":
            res = _h_rsp_fort_info(srv, conn, name, req)
        elif name == "req_fortwar_apply_data":
            res = _h_apply_data(srv, conn, name, req)
        else:
            res = ok(code=E_COND)
    finally:
        try:
            flush_events(srv, conn, st, now)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[fort_war flush] failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass
    return res


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    if _access_error(data) != 0:
        return False
    now = _now() if now is None else int(now)
    try:
        ensure_state(st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[fort_war tick] ensure failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False
    try:
        return flush_events(srv, conn, st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[fort_war tick] flush failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in REQ_NAMES:
    if _n in features.HANDLERS or _n in _ORIG or _n.startswith("req_fortwar_") or _n == "req_world_fort_pro_fight_members":
        features.HANDLERS[_n] = _make_handler(_n)
