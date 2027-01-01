"""Frostfire Mine / Frostfire War (client MineWar*, activity 2417001).

Config: tools/frostfire_war_config.json (gen_frostfire_war_config.py) from the
client v1.35.46 frostfire_war_* / mine_war_* tables:
  * activity_prefab[2417001] duration [86400, 0] (daily event day);
    frostfire_war_config[1]: stove_lv 16, battle_prepare_time 180,
    battle_keep_time 1620 (30-minute window), match_offset_time 600,
    box_unlock_time 1380 (Smelter opens at T+23:00), super_res_omen 10,
    vein_refresh_time [590,650,710,1190,1250,1310] (Outburst marks),
    drop_duration 240, relocation rules (initial cd 240, free cd 360,
    max 1 free, max 5 paid, move_cost_item [1..5]), march_counter_limit
    [10,1,11,1], activity_interval_time 7.
  * frostfire_war_time: 7 daily UTC slots [2,5,11,14,16,18,21]; sign-up opens
    600 s before each slot (apply = T-600), battle window [T, T+1800); the
    first 180 s is preparation (client MineWarMapHelper.IsFightWaiting), then
    1620 s of free play; the Smelter unlocks at T+1380.
  * 4 resources 1300001..3 (veins: guards 7210013..15, speed 8/16/32,
    threshold 3000/5000/9000, count 8640/17280/34560, dead_drop 4000/5000/
    6000), 1300004 (Vein Outburst 200/s, 4000); 15 monsters 7210001..12
    (Mine Patrols lv1/lv2, XP drop 75/150, recommendPower 315k..106.92M) and
    7210013..15 (Mine Guards).
  * 10 Frostfire Skills (two branches for slots 1..5, points
    [200,500,900,1500,2300]), 6 gather tasks (10k..150k), 40 gather rank
    rows (warzone_day bands 1-84 / 85-196 / 197-280 / 281+), 10 Smelter
    occupation rewards (100000..20000), 12 notices, 8 result detail rows,
    fixed Smelter at (115,115) 9x9 type 303, object sizes 301..305.

Schedule (estimated server cadence): activity_interval_time=7 is applied as
a 7-day cadence anchored at the server open day (data.created UTC midnight).
On an event day the 7 slots above are offered; every natural account with
Furnace >= 16 receives notify_frostfire_war_player_init at login (fresh
Furnace-1 accounts stay at the 56-push baseline).

Single-player state (no fake opponent Chiefs or NPC players are invented):
  * the map is 240x240 with the Smelter at (115,115) 9x9 and the client
    forbidden zone [109..129]^2 (MineWarScene.GetTerrainType); veins and Mine
    Patrols are deterministically placed in the level rings (3 copies of each
    of the 12 patrol rows -> 4050 XP available, enough for the 2300 XP cap)
    and 6 Vein Outbursts spawn at the config marks (create_time = mark,
    real spawn = mark + super_res_omen, expire = spawn + drop_duration).
  * marches: 801 pickup (no troop cost, separate counter limit 1), 802 attack
    patrol, 803 attack/collect vein, 804 Smelter, 805 Outburst collect.
    Travel speed = 4.0 * (1 + march_speed_extra_percent/100) cells/s, pickup
    uses march_pick_speed_extra_percent, skill 4 gives +25% (estimated base
    4.0 from the same config field convention as Brawl War).  General
    marches use 6 queues (world_march.march_max), Smelter 1, pickup 1.
  * battles are deterministic: formation power (soldiers by tier value +
    deployed heroes level/star) is compared with the NPC recommendPower;
    skill 9 (InTimeDamageValue) multiplies power by 1.66 while active;
    Kathy expert skill 70091 adds its configured percentage.  A lost battle
    injures the deployed heroes for hero_injured_time (300 s, reduced 30% by
    skill 8) and returns the squad; troops are unlimited and never die.
  * collecting freezes the configured collect speed at the start (plus skill
    7 +15%, active skill 10 +50%, Kathy 70092 gather bonus).  The working
    march's accrued amount is reported live via the march extra
    (sit_begin_time / collect_speed) for client DoingOrichalcos and is
    banked into score tag 1 (Collect) when the pile empties or the march is
    recalled/off_work; pickups bank into tag 3 (Pick).  Guard kills drop
    dead_drop Orichalcum as 4 nearby pickup piles lasting drop_duration.
  * score tags (MineWarDefine.ScoreTag): 1 Collect, 2 Skill (reserved),
    3 Pick, 4 CenterRank (Smelter occupation reward at settlement),
    5 SillProduceScore (skill 1, +60/min), 6 SkillAtkNPcScore (skill 2,
    +1500 per patrol kill), 7 SkillOccupySuccessScore (skill 5, +5000 on
    vein capture, 60 s cooldown), 8 SkillOccupyFailedScore (skill 6, +5000 on
    failed guard capture, 60 s cooldown), 9 ExpertTimedReward (Kathy 70094,
    +500*level per minute).  Skill 5/6 triggers are single-player estimates
    (no other Chiefs exist to attack); every trigger is limited by its 60 s
    cooldown and cannot be farmed by replaying the same action idly.
  * Smelter occupation time is ranked by held seconds * 1000; rank 1 receives
    occupation_rank reward (100000) added to tag 4 at settlement.  Settlement
    also mails the current warzone_day rank reward (frostfire_war_gather_rank),
    mails any completed but unclaimed gather task rewards, mails Kathy 70093/
    70094 threshold bonuses when final Orichalcum reaches 200000, stores a
    player_record history entry, pushes notify_frostfire_war_warzone_result
    and resets the daily XP/skills/tasks at UTC midnight (unclaimed task
    rewards are mailed before reset).

Legacy (non-natural) states delegate to the captured generic handlers.
"""
from __future__ import annotations

import copy
import json
import math
import time
from pathlib import Path

import event_force
import features
import live_state
from features import ok, push

_CFG = None
MOCK_UID = int(features.MOCK_UID)

# world_common_def.mapobj_type / march_type (verified by generator assertions)
TYPE_CITY = 1
TYPE_VEIN = 301
TYPE_BURST = 302
TYPE_CENTER = 303
TYPE_MONSTER = 304
TYPE_DROP = 305
MT_PICKUP = 801
MT_MONSTER = 802
MT_COLLECT = 803
MT_CENTER = 804
MT_BURST = 805

MARCH_MOVING = 2
MARCH_WORKING = 3
MARCH_RETURNING = 4

STATE_NONE = 0
STATE_REGISTERED = 1
STATE_FIGHT = 2
STATE_OVER = 3
STATE_REJECTED = 4

STAGE_APPLY = 1
STAGE_MATCH = 2
STAGE_PREPARE = 3
STAGE_BATTLE = 4
STAGE_RESULT = 5

SCORE_TAGS = tuple(range(1, 10))
TAG_COLLECT, TAG_SKILL, TAG_PICK, TAG_CENTER = 1, 2, 3, 4
TAG_PRODUCE, TAG_ATK_NPC, TAG_OCC_SUCCESS, TAG_OCC_FAILED, TAG_EXPERT = 5, 6, 7, 8, 9

MOVE_CITY_ITEM = 610104
EXPERT_MINE_WAR = 7009
MAX_HISTORY = 50
MAX_EVENTS = 2000
CATCHUP_GUARD = 4000

REQ_NAMES = (
    "req_frostfire_war_enter_warzone",
    "req_frostfire_war_map_info",
    "req_frostfire_war_move_city",
    "req_frostfire_war_del_watch",
    "req_frostfire_war_march",
    "req_frostfire_war_exit_warzone",
    "req_frostfire_war_player_record",
    "req_frostfire_war_march_recall",
    "req_frostfire_war_march_speedup",
    "req_frostfire_war_march_off_work",
    "req_frostfire_war_apply",
    "req_frostfire_war_score_rank",
    "req_frostfire_war_set_prefab",
    "req_frostfire_war_learn_skill",
    "req_frostfire_war_use_skill",
    "req_frostfire_war_center_rank",
    "req_frostfire_war_resource_info",
    "req_frostfire_war_search_monster",
    "req_frostfire_war_march_detail_4_player_situation",
    "req_frostfire_war_get_collect_reward",
    "req_frostfire_war_building_send_map_expression",
    "req_frostfire_war_march_send_map_expression",
    "req_frostfire_war_self_score_rank",
)
CHEAT_NAMES = (
    "req_cheat_create_frostfire_warzone",
    "req_cheat_frostfire_add_skill_point",
    "req_cheat_refresh_burst_res",
)
_ORIG = {n: features.HANDLERS.get(n) for n in (REQ_NAMES + CHEAT_NAMES)}

# ---------------------------------------------------------------------------
# config / small helpers
# ---------------------------------------------------------------------------


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "frostfire_war_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[frostfire_war] config load failed: %r" % (e,), flush=True)
            _CFG = {"config": {}, "times": [], "resources": {}, "monsters": {},
                    "skills": [], "skill_slots": [], "gather_tasks": [],
                    "gather_ranks": [], "occupation_ranks": [], "fixed_objects": [],
                    "objects": {}, "system": {}, "errors": {}, "speedup_items": {}}
    return _CFG


def _cfgc() -> dict:
    return config().get("config") or {}


def _errors() -> dict:
    return config().get("errors") or {}


def _err(name: str, default: int = 3503) -> int:
    return int(_errors().get(name) or default)


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        if isinstance(v, float):
            return int(v)
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _fl(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _uid(data: dict) -> int:
    return _int(data.get("uid") or features.MOCK_UID, features.MOCK_UID)


def _nick(data: dict) -> str:
    return str(data.get("nickname") or "Dave")


def _alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    return a if isinstance(a, dict) and _int(a.get("aid")) > 0 else None


def _aid(data: dict) -> int:
    a = _alliance(data)
    return _int(a.get("aid")) if a else 0


def _abbr(data: dict) -> str:
    a = _alliance(data)
    return str(a.get("abbr") or "") if a else ""


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    if not isinstance(b, dict):
        b = (data.get("buildings") or {}).get(301)
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _stove_lv() -> int:
    return max(1, _int(_cfgc().get("stove_lv"), 16))


def _bag(data: dict) -> str:
    return str(features.MOCK_UID)


def _server_day(data: dict, now: int) -> int:
    try:
        import unlock_module
        return int(unlock_module.server_day(data, now))
    except Exception:  # noqa: BLE001
        created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
        mid = created - (created % 86400)
        return max(1, (int(now) - mid) // 86400 + 1)


def _open_midnight(data: dict, now: int) -> int:
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    return int(created) - (int(created) % 86400)


def _event_interval() -> int:
    return max(1, _int(_cfgc().get("activity_interval_time"), 7))


def _is_event_day(data: dict, now: int) -> bool:
    if event_force.enabled(data) and _natural(data):
        return True
    day = int(now) - (int(now) % 86400)
    open_mid = _open_midnight(data, now)
    diff = (day - open_mid) // 86400
    return diff >= 0 and (diff % _event_interval()) == 0


def _slots(day_start: int) -> dict[int, dict]:
    out = {}
    for t in (config().get("times") or []):
        idx = _int(t.get("index"))
        out[idx] = {
            "index": idx, "start_hour": _int(t.get("start_hour")),
            "apply_ts": int(day_start) + _int(t.get("apply_offset")),
            "match_ts": int(day_start) + _int(t.get("match_offset")),
            "end_ts": int(day_start) + _int(t.get("end_offset")),
        }
    return out


def _slot(day_start: int, idx: int) -> dict | None:
    return _slots(day_start).get(_int(idx))


def _time_apply_index(day_start: int, now: int) -> int:
    """First slot whose apply window has not opened yet (client UpdateTimeIndex)."""
    for idx in sorted(_slots(day_start)):
        if now < _slots(day_start)[idx]["apply_ts"]:
            return idx
    return 0


def _resource(rid) -> dict | None:
    return (config().get("resources") or {}).get(str(_int(rid)))


def _monster(mid) -> dict | None:
    return (config().get("monsters") or {}).get(str(_int(mid)))


def _skill(sid) -> dict | None:
    sid = _int(sid)
    for s in (config().get("skills") or []):
        if _int(s.get("id")) == sid:
            return s
    return None


def _skill_slot_need(slot: int) -> int:
    for row in (config().get("skill_slots") or []):
        if _int(row.get("slot")) == _int(slot):
            return _int(row.get("point"))
    return 0


def _obj_size(typ: int) -> tuple[int, int]:
    row = (config().get("objects") or {}).get(str(_int(typ))) or {}
    return max(1, _int(row.get("width"), 1)), max(1, _int(row.get("height"), 1))


def _center_fixed() -> dict:
    rows = config().get("fixed_objects") or []
    return rows[0] if rows else {"id": 1, "x": 115, "y": 115, "type": 303,
                                 "occupy_rewards": [100000, 80000, 60000, 55000, 50000,
                                                    40000, 35000, 30000, 25000, 20000]}


def _key(x, y) -> str:
    return "%d,%d" % (_int(x), _int(y))


def _pt(x, y) -> dict:
    return {"x": _int(x), "y": _int(y)}


def _ptd(x, y) -> dict:
    return {"x": float(x), "y": float(y)}


def _mxp(lt: int) -> int:
    """MSec helper for logs only (client-server times stay in seconds)."""
    return int(lt) * 1000


def _add_event(fw: dict, name: str, data: dict) -> None:
    ev = fw.setdefault("events", [])
    ev.append({"name": str(name), "data": data})
    if len(ev) > MAX_EVENTS:
        del ev[: len(ev) - MAX_EVENTS]


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts")), "first_type": _int(m.get("type"), 1),
        "second_type": _int(m.get("second_type"), 0),
        "attach_statue": 1 if m.get("rewards") else 0,
        "deadline": _int(m.get("deadline")), "iscollect": 0,
        "attach_deadline": 0, "mailid_new": "",
    }


def _add_mail_locked(st, fw: dict, data: dict, now: int, title: str, content: str,
                     rewards: list[dict] | None = None, second_type: int = 0) -> dict | None:
    reward_list = [dict(r) for r in (rewards or []) if _int(r.get("count")) > 0]
    if not reward_list:
        return None
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {"id": mid, "type": 1, "second_type": int(second_type),
            "title": str(title), "content": str(content), "ts": int(now),
            "read": False, "collected": False, "rewards": reward_list, "deadline": 0}
    mb["mails"].append(mail)
    _add_event(fw, "notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)})
    return mail


def _pairs_to_rewards(pairs) -> list[dict]:
    totals: dict[int, int] = {}
    order = []
    for p in pairs or []:
        try:
            iid, cnt = _int(p[0]), _int(p[1])
        except Exception:  # noqa: BLE001
            continue
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": iid, "count": totals[iid]} for iid in order]


def _pairs_map(pairs) -> dict[int, int]:
    out = {}
    for p in pairs or []:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            out[_int(p[0])] = _int(p[1])
    return out


def _grant_pairs_locked(st, fw: dict, pairs, reason: str) -> tuple[list[dict], list[dict]]:
    """Grant config reward pairs: resource ids -> resources+ledger, else backpack."""
    try:
        import experts
        out, res_add, bag_add = experts._grant_pairs(st, list(pairs or []), reason)
    except Exception:  # noqa: BLE001
        out, res_add, bag_add = [], [], []
    if res_add:
        _add_event(fw, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        _add_event(fw, "notify_backpack_update", {"type": "add", "data": bag_add})
    return res_add, bag_add


# ---------------------------------------------------------------------------
# Kathy expert bonuses (config values from tools/expert_config.json)
# ---------------------------------------------------------------------------


def _kathy_record(data: dict) -> dict | None:
    root = data.get("experts")
    if not isinstance(root, dict):
        return None
    rec = root.get(str(EXPERT_MINE_WAR))
    if not isinstance(rec, dict):
        return None
    return rec


def _kathy_level(data: dict) -> int:
    rec = _kathy_record(data)
    return _int(rec.get("level")) if rec else 0


def _kathy_skill_lv(data: dict, sid: int) -> int:
    if _kathy_level(data) <= 0:
        return 0
    rec = _kathy_record(data) or {}
    sk = (rec.get("skills") or {}).get(str(_int(sid)))
    return _int(sk.get("lv")) if isinstance(sk, dict) else 0


def _kathy_sp(data: dict, sid: int, effect: int) -> list[list[int]]:
    """Return the level's sp_buffs params for (skill,effect); params exclude code."""
    lv = _kathy_skill_lv(data, sid)
    if lv <= 0:
        return []
    try:
        import experts
        cfg = (experts.config().get("skills") or {}).get(str(_int(sid))) or {}
        row = (cfg.get("levels") or {}).get(str(lv)) or {}
        out = []
        for b in (row.get("sp_buffs") or []):
            if isinstance(b, list) and b and _int(b[0]) == int(effect):
                out.append([_int(x) for x in b[1:]])
        return out
    except Exception:  # noqa: BLE001
        return []


def _kathy_kill_xp_bonus(data: dict) -> float:
    """70092 code 45/10506 param is XP bonus basis points (5000=+50%, +50%/lv)."""
    for prm in _kathy_sp(data, 70092, 45):
        if prm and prm[0] == 10506 and len(prm) >= 2:
            return max(0.0, prm[1] / 10000.0)
    return 0.0


def _kathy_gather_bonus(data: dict) -> float:
    """70092 code 47: 600 -> +6% gathering speed (basis points)."""
    for prm in _kathy_sp(data, 70092, 47):
        if prm:
            return max(0.0, prm[0] / 10000.0)
    return 0.0


def _kathy_battle_bonus(data: dict) -> float:
    """70091 code 46: 500 -> +5% battle power (basis points, estimated)."""
    for prm in _kathy_sp(data, 70091, 46):
        if prm:
            return max(0.0, prm[0] / 10000.0)
    return 0.0


def _kathy_per_min(data: dict) -> int:
    """70094 code 49: flat Orichalcum earned per minute (500*level)."""
    total = 0
    for prm in _kathy_sp(data, 70094, 49):
        if prm:
            total += max(0, prm[0])
    return total


def _kathy_threshold_rewards(data: dict, total_value: int) -> tuple[int, list[dict]]:
    """70093/70094 code 48 [threshold,item,count]: mail bonus at threshold."""
    if _kathy_level(data) <= 0 or total_value <= 0:
        return 200000, []
    threshold = 200000
    out: dict[int, int] = {}
    order = []
    seen_threshold = False
    for sid in (70093, 70094):
        for prm in _kathy_sp(data, sid, 48):
            if len(prm) >= 3:
                th, item, cnt = prm[0], prm[1], prm[2]
                threshold = th
                seen_threshold = True
                if total_value >= th and item > 0 and cnt > 0:
                    if item not in out:
                        order.append(item)
                        out[item] = 0
                    out[item] += cnt
    if not seen_threshold:
        return threshold, []
    return threshold, [{"id": i, "count": out[i]} for i in order]


def _expert_info_payload(data: dict) -> dict | None:
    rec = _kathy_record(data)
    if not rec or _kathy_level(data) <= 0:
        return None
    skills = []
    for sid_s, sk in sorted((rec.get("skills") or {}).items(), key=lambda kv: _int(kv[0])):
        if not isinstance(sk, dict):
            continue
        lv = _int(sk.get("lv"))
        if lv > 0:
            skills.append({"k": _int(sid_s), "v": lv})
    if not skills:
        return None
    return {"id": EXPERT_MINE_WAR, "lv": _kathy_level(data), "skills": skills}


# ---------------------------------------------------------------------------
# day / warzone state shape
# ---------------------------------------------------------------------------


def _new_fw(data: dict, now: int) -> dict:
    day_start = int(now) - (int(now) % 86400)
    return {
        "version": 1,
        "day_start": int(day_start),
        "serial_no": int(day_start // 86400),
        "event_day": _is_event_day(data, now),
        "sign_up_index": 0, "sign_up_ts": 0,
        "entered": False, "enter_ts": 0,
        "rejected_index": 0,
        "score": 0, "gotten": {},
        "skill_point": 0, "skill_slots": {}, "skill1_learn_ts": 0,
        "hero_injured": {},
        "formation_prefabs": {},
        "history": [],
        "battle_no": 0,
        "last_result": None,
        "warzone": None,
        "events": [],
    }


def _ensure_fw_shape(fw: dict, data: dict, now: int) -> bool:
    changed = False
    day_start = int(now) - (int(now) % 86400)
    defaults = {
        "version": 1, "day_start": day_start, "serial_no": day_start // 86400,
        "event_day": _is_event_day(data, now),
        "sign_up_index": 0, "sign_up_ts": 0, "entered": False, "enter_ts": 0,
        "rejected_index": 0, "score": 0, "gotten": {}, "skill_point": 0,
        "skill_slots": {}, "skill1_learn_ts": 0, "hero_injured": {},
        "formation_prefabs": {}, "history": [], "battle_no": 0,
        "last_result": None, "warzone": None, "events": [],
    }
    for k, v in defaults.items():
        if k not in fw or fw[k] is None and k not in ("last_result", "warzone"):
            fw[k] = copy.deepcopy(v)
            changed = True
    if not isinstance(fw.get("gotten"), dict):
        fw["gotten"] = {}
        changed = True
    if not isinstance(fw.get("skill_slots"), dict):
        fw["skill_slots"] = {}
        changed = True
    if not isinstance(fw.get("hero_injured"), dict):
        fw["hero_injured"] = {}
        changed = True
    if not isinstance(fw.get("formation_prefabs"), dict):
        fw["formation_prefabs"] = {}
        changed = True
    if not isinstance(fw.get("history"), list):
        fw["history"] = []
        changed = True
    if not isinstance(fw.get("events"), list):
        fw["events"] = []
        changed = True
    if fw.get("warzone") is not None and not isinstance(fw.get("warzone"), dict):
        fw["warzone"] = None
        changed = True
    return changed


def _empty_score() -> dict:
    return {str(t): 0 for t in SCORE_TAGS}


def _wz_shape(wz: dict, data: dict, now: int) -> None:
    defaults = {
        "city_point": _pt(200, 200),
        "free_next_ts": 0, "move_num": 0,
        "entered": False, "in_warzone": False, "enter_ts": 0,
        "next_march_id": 1, "next_burst_i": 0,
        "marches": {}, "veins": {}, "monsters": {}, "bursts": {}, "drops": {},
        "burst_spots": [],
        "score": _empty_score(),
        "skill_point": 0, "skill_slots": {}, "skill_learn_ts": {},
        "hero_injured": {}, "gotten": {},
        "center_hold": {"uid": 0, "seconds": 0},
        "skill_cd": {"occ_success": 0, "occ_fail": 0},
        "settled": False, "result": None,
        "next_obj_id": 1,
    }
    for k, v in defaults.items():
        if k not in wz:
            wz[k] = copy.deepcopy(v)
    if not isinstance(wz.get("score"), dict):
        wz["score"] = _empty_score()
    for t in SCORE_TAGS:
        wz["score"].setdefault(str(t), 0)
    for k in ("veins", "monsters", "bursts", "drops", "marches", "skill_slots",
              "skill_learn_ts", "hero_injured"):
        if not isinstance(wz.get(k), dict):
            wz[k] = {}
    if not isinstance(wz.get("center"), dict):
        fx = _center_fixed()
        wz["center"] = {"key": _key(fx["x"], fx["y"]), "id": _int(fx.get("id"), 1),
                        "x": _int(fx["x"]), "y": _int(fx["y"]), "uid": 0, "march_id": 0,
                        "begin_time": 0, "recover_ts": 0, "abbr": "", "nick_name": "",
                        "stand_time": 0}


def _warzone(fw: dict) -> dict | None:
    wz = fw.get("warzone") if isinstance(fw, dict) else None
    return wz if isinstance(wz, dict) else None


# ---------------------------------------------------------------------------
# map generation (deterministic, 240x240, forbidden [109..129]^2)
# ---------------------------------------------------------------------------


def _rect_for(x: int, y: int, w: int, h: int) -> tuple[int, int, int, int]:
    return (int(x), int(y), int(x) + int(w) - 1, int(y) + int(h) - 1)


def _rect_overlap(a, b, pad: int = 0) -> bool:
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def _rect_forbidden(r) -> bool:
    fz = (config().get("system") or {}).get("forbidden_zone") or [109, 109, 129, 129]
    return not (r[2] < fz[0] or r[0] > fz[2] or r[3] < fz[1] or r[1] > fz[3])


def _map_dims() -> tuple[int, int]:
    ms = (config().get("system") or {}).get("map_size") or [240, 240]
    return _int(ms[0], 240), _int(ms[1], 240)


def _find_spot(occupied: list, w: int, h: int, rmin: float, rmax: float, seed: int,
               pad: int = 2) -> tuple[int, int]:
    mw, mh = _map_dims()
    cx, cy = _center_fixed()["x"], _center_fixed()["y"]
    cxw, cyw = cx + 4.0, cy + 4.0
    for attempt in range(900):
        # deterministic golden-angle ring placement with a gentle radial sweep
        ang = (seed * 2.399963229728653 + attempt * 2.399963229728653) % (2 * math.pi)
        frac = ((seed * 37 + attempt * 17) % 100) / 100.0
        rr = rmin + (rmax - rmin) * frac
        x = int(round(cxw + math.cos(ang) * rr - w / 2.0))
        y = int(round(cyw + math.sin(ang) * rr - h / 2.0))
        if x < 3 or y < 3 or x + w > mw - 3 or y + h > mh - 3:
            continue
        r = _rect_for(x, y, w, h)
        if _rect_forbidden(r):
            continue
        if any(_rect_overlap(r, o, pad) for o in occupied):
            continue
        return x, y
    # exhaustive deterministic fallback (should not be needed at this density)
    for y in range(4, mh - h - 4, 3):
        for x in range(4, mw - w - 4, 3):
            r = _rect_for(x, y, w, h)
            if _rect_forbidden(r) or any(_rect_overlap(r, o, pad) for o in occupied):
                continue
            return x, y
    raise RuntimeError("frostfire map: no free position for %dx%d" % (w, h))


def _build_map(wz: dict, data: dict, now: int) -> None:
    fx = _center_fixed()
    mw, mh = _map_dims()
    cx, cy = _int(fx["x"]), _int(fx["y"])
    cw, ch = _obj_size(TYPE_CENTER)
    city = wz["city_point"]
    cw2, ch2 = _obj_size(TYPE_CITY)
    occupied = [_rect_for(cx, cy, cw, ch), _rect_for(city["x"], city["y"], cw2, ch2)]
    # keep the city spawn surroundings clear
    occupied.append(_rect_for(city["x"] - 3, city["y"] - 3, cw2 + 6, ch2 + 6))
    reserves = []
    # reserve 6 Outburst positions (4x4) first so the ring stays clear for them
    burst_sizes = _obj_size(TYPE_BURST)
    burst_plan = [
        (42, 50), (58, 66), (72, 82), (84, 94), (50, 60), (66, 78),
    ]
    seed = 101
    for rmin, rmax in burst_plan:
        x, y = _find_spot(occupied, burst_sizes[0], burst_sizes[1], rmin, rmax, seed, pad=3)
        occupied.append(_rect_for(x, y, burst_sizes[0], burst_sizes[1]))
        reserves.append(_pt(x, y))
        seed += 7
    wz["burst_spots"] = reserves

    # veins: level 3 inner ring, level 2 middle, level 1 outer
    vein_plan = [
        ("1300003", 6, 17.0, 27.0),
        ("1300002", 12, 30.0, 52.0),
        ("1300001", 18, 55.0, 95.0),
    ]
    vsize = _obj_size(TYPE_VEIN)
    seed = 1
    for rid_s, count, rmin, rmax in vein_plan:
        rc = _resource(rid_s) or {}
        for _i in range(count):
            x, y = _find_spot(occupied, vsize[0], vsize[1], rmin, rmax, seed, pad=2)
            occupied.append(_rect_for(x, y, vsize[0], vsize[1]))
            key = _key(x, y)
            wz["veins"][key] = {
                "key": key, "point": _pt(x, y), "id": _int(rid_s),
                "monster_id": _int(rc.get("monster_id")),
                "count": _int(rc.get("res_count")), "total": _int(rc.get("res_count")),
                "monster_dead": False, "uid": 0, "march_id": 0, "recover_ts": 0,
                "atk_point": {}, "win": False, "time": 0, "abbr": "", "nick_name": "",
            }
            seed += 1

    # patrols: 3 copies of every frostfire_war_monster row (12 rows -> 36)
    msize = _obj_size(TYPE_MONSTER)
    monsters = config().get("monsters") or {}
    seed = 100
    for mid_s in sorted(monsters, key=lambda x: _int(x)):
        mid = _int(mid_s)
        if not (7210001 <= mid <= 7210012):
            continue
        rc = monsters[mid_s]
        lvl2 = _int(rc.get("level")) >= 2
        rmin, rmax = (30.0, 55.0) if lvl2 else (56.0, 96.0)
        for _copy in range(3):
            x, y = _find_spot(occupied, msize[0], msize[1], rmin, rmax, seed, pad=2)
            occupied.append(_rect_for(x, y, msize[0], msize[1]))
            key = _key(x, y)
            wz["monsters"][key] = {
                "key": key, "point": _pt(x, y), "id": mid, "alive": True,
                "win": False, "time": 0, "atk_point": {},
            }
            seed += 1

    wz["center"] = {
        "key": _key(cx, cy), "id": _int(fx.get("id"), 1), "x": cx, "y": cy,
        "uid": 0, "march_id": 0, "begin_time": 0, "recover_ts": 0,
        "abbr": "", "nick_name": "", "stand_time": 0,
    }
    # burst schedule: warn at start + vein_refresh_time, real spawn +10s,
    # real expiry + drop_duration
    omen = _int(_cfgc().get("super_res_omen"), 10)
    dur = _int(_cfgc().get("drop_duration"), 240)
    marks = [_int(x) for x in (_cfgc().get("vein_refresh_time") or [])]
    sched = []
    for i, mark in enumerate(marks):
        if i >= len(reserves):
            break
        warn_ts = _int(wz.get("start")) + mark
        spawn_ts = warn_ts + omen
        sched.append({
            "index": i, "warn_ts": warn_ts, "spawn_ts": spawn_ts,
            "expire_ts": spawn_ts + dur, "point": dict(reserves[i]),
        })
    wz["burst_schedule"] = sched


# ---------------------------------------------------------------------------
# payload builders: objects, formations, marches
# ---------------------------------------------------------------------------


def _city_payload(data: dict, wz: dict) -> dict:
    c = wz.get("city_point") or _pt(200, 200)
    return {
        "point": _pt(c["x"], c["y"]), "type": TYPE_CITY,
        "id": _uid(data),
        "map_city": {
            "uid": _uid(data), "lv": max(1, _furnace_lv(data)),
            "nickName": _nick(data), "aid": _aid(data), "abbr": _abbr(data),
            "burn_endtime": 0, "smoke_endtime": 0, "shield_endtime": 0,
            "cur_help_num": 0, "equiped_skin": [], "kid": live_state.WORLD_KID,
            "protect": False,
        },
    }


def _vein_payload(v: dict) -> dict:
    mp = dict(v)
    return {
        "point": _pt(mp["point"]["x"], mp["point"]["y"]), "type": TYPE_VEIN,
        "map_frostfire_resource": {
            "id": _int(mp.get("id")), "uid": _int(mp.get("uid")),
            "march_id": _int(mp.get("march_id")),
            "recover_ts": _int(mp.get("recover_ts")),
            "monster_dead": bool(mp.get("monster_dead")),
            "atk_point": dict(mp.get("atk_point") or {}),
            "win": bool(mp.get("win")), "time": _int(mp.get("time")),
            "abbr": str(mp.get("abbr") or ""),
            "nick_name": str(mp.get("nick_name") or ""),
        },
    }


def _burst_payload(b: dict) -> dict:
    return {
        "point": _pt(b["point"]["x"], b["point"]["y"]), "type": TYPE_BURST,
        "map_frostfire_burst_res": {
            "uid": _int(b.get("uid")), "march_id": _int(b.get("march_id")),
            "count": _int(b.get("count")),
            "create_time": _int(b.get("create_time")),
            "recover_ts": _int(b.get("recover_ts")),
            "abbr": str(b.get("abbr") or ""),
            "nick_name": str(b.get("nick_name") or ""),
        },
    }


def _center_payload(c: dict) -> dict:
    return {
        "point": _pt(c["x"], c["y"]), "type": TYPE_CENTER,
        "map_frostfire_center": {
            "uid": _int(c.get("uid")), "march_id": _int(c.get("march_id")),
            "begin_time": _int(c.get("begin_time")),
            "recover_ts": _int(c.get("recover_ts")),
            "abbr": str(c.get("abbr") or ""),
            "nick_name": str(c.get("nick_name") or ""),
            "stand_time": _int(c.get("stand_time")),
        },
    }


def _monster_payload(m: dict) -> dict:
    return {
        "point": _pt(m["point"]["x"], m["point"]["y"]), "type": TYPE_MONSTER,
        "map_frostfire_monster": {
            "id": _int(m.get("id")),
            "atk_point": dict(m.get("atk_point") or {}),
            "win": bool(m.get("win")), "time": _int(m.get("time")),
        },
    }


def _drop_payload(d: dict) -> dict:
    return {
        "point": _pt(d["point"]["x"], d["point"]["y"]), "type": TYPE_DROP,
        "id": _int(d.get("id"), 0),
        "map_frostfire_sub_res": {
            "count": _int(d.get("count")),
            "create_time": _int(d.get("create_time")),
            "parent_pos": _pt((d.get("parent_pos") or {}).get("x"),
                              (d.get("parent_pos") or {}).get("y")),
        },
    }


def _map_objects(wz: dict, data: dict, now: int) -> list[dict]:
    objs = [_city_payload(data, wz), _center_payload(wz["center"])]
    for key in sorted(wz.get("veins") or {}, key=lambda k: (wz["veins"][k]["point"]["y"],
                                                             wz["veins"][k]["point"]["x"])):
        objs.append(_vein_payload(wz["veins"][key]))
    for key in sorted(wz.get("monsters") or {}, key=lambda k: (wz["monsters"][k]["point"]["y"],
                                                                wz["monsters"][k]["point"]["x"])):
        m = wz["monsters"][key]
        if m.get("alive", True):
            objs.append(_monster_payload(m))
    for key in sorted(wz.get("bursts") or {}, key=lambda k: (wz["bursts"][k]["point"]["y"],
                                                             wz["bursts"][k]["point"]["x"])):
        b = wz["bursts"][key]
        if now >= _int(b.get("create_time")) and _int(b.get("count")) > 0:
            objs.append(_burst_payload(b))
    for key in sorted(wz.get("drops") or {}, key=lambda k: (wz["drops"][k]["point"]["y"],
                                                            wz["drops"][k]["point"]["x"])):
        d = wz["drops"][key]
        if not d.get("expired"):
            objs.append(_drop_payload(d))
    return objs


def _ev_obj_add(fw: dict, obj: dict) -> None:
    _add_event(fw, "notify_frostfire_war_mapobj_add", {"obj": obj})


def _ev_obj_update(fw: dict, obj: dict) -> None:
    _add_event(fw, "notify_frostfire_war_mapobj_update",
               {"point": _pt(obj["point"]["x"], obj["point"]["y"]),
                "change": obj, "del": {}, "type": _int(obj.get("type"))})


def _ev_obj_del(fw: dict, point: dict, typ: int) -> None:
    _add_event(fw, "notify_frostfire_war_mapobj_del",
               {"point": _pt(point["x"], point["y"]), "type": _int(typ)})


def _formation_empty(fid: int = 0) -> dict:
    return {"id": _int(fid), "soldier": [], "hero_id": []}


def _formation_copy(form: dict | None) -> dict:
    if not isinstance(form, dict):
        return _formation_empty(0)
    return {
        "id": _int(form.get("id")),
        "soldier": [{"id": _int(s.get("id")), "count": _int(s.get("count")),
                     "minor_wound": _int(s.get("minor_wound"))}
                    for s in (form.get("soldier") or []) if isinstance(s, dict)],
        "hero_id": [{"k": _int(h.get("k")), "v": _int(h.get("v"))}
                    for h in (form.get("hero_id") or []) if isinstance(h, dict)],
    }


def _ev_formation(fw: dict, fid: int, form: dict | None) -> None:
    if _int(fid) <= 0:
        return
    _add_event(fw, "notify_frostfire_formation_update",
               {"id": _int(fid),
                "formation": _formation_copy(form) if form else _formation_empty(_int(fid))})


def _ev_march_self_update(fw: dict, wz: dict, m: dict) -> None:
    payload = _march_payload(wz, m)
    _add_event(fw, "notify_frostfire_war_self_march_update",
               {"id": _int(m.get("id")), "type": _int(m.get("type")),
                "change": payload, "ret_code": 0, "del": {}})
    _add_event(fw, "notify_frostfire_situation_info_up",
               {"marches": [_situation_payload(wz, m)]})


def _ev_march_add(fw: dict, wz: dict, m: dict) -> None:
    _add_event(fw, "notify_frostfire_war_march_add",
               {"march": _march_payload(wz, m), "kid": live_state.WORLD_KID})
    _add_event(fw, "notify_frostfire_situation_info_add",
               {"marches": [_situation_payload(wz, m)]})


def _ev_march_del(fw: dict, wz: dict, m: dict, mid: int | None = None) -> None:
    mid = _int(mid if mid is not None else m.get("id"))
    mtype = _int(m.get("type"))
    _add_event(fw, "notify_frostfire_war_self_march_del",
               {"id": mid, "type": mtype, "ret_code": 0})
    _add_event(fw, "notify_frostfire_situation_info_del",
               {"id_arr": [mid], "is_working": _int(m.get("state")) == MARCH_WORKING})


def _situation_payload(wz: dict, m: dict) -> dict:
    return {
        "id": _int(m.get("id")), "march": _march_payload(wz, m),
        "lv": max(1, _int(wz.get("furnace_lv"), 30)),
        "power": _int(m.get("power")),
    }


def _march_payload(wz: dict, m: dict) -> dict:
    state = _int(m.get("state"))
    origin = m.get("origin_point") or wz.get("city_point") or _pt(200, 200)
    target = m.get("target_point") or origin
    city = wz.get("city_point") or _pt(200, 200)
    if state == MARCH_RETURNING:
        begin_pos, end_pos = target, city
        sb, se = _pt(target["x"] + 1, target["y"] + 1), _pt(city["x"] + 1, city["y"] + 1)
    else:
        begin_pos, end_pos = origin, target
        sb, se = _pt(origin["x"] + 1, origin["y"] + 1), _pt(target["x"] + 1, target["y"] + 1)
    form = _formation_copy(m.get("formation")) if _int(m.get("formation_id")) > 0 else _formation_empty(0)
    out = {
        "id": _int(m.get("id")), "owner": _int(wz.get("uid")),
        "startpoint": _pt(begin_pos["x"], begin_pos["y"]),
        "endpoint": _pt(end_pos["x"], end_pos["y"]),
        "move_startpoint": _ptd(sb["x"], sb["y"]),
        "move_endpoint": _ptd(se["x"], se["y"]),
        "starttime": _int(m.get("starttime")), "endtime": _int(m.get("endtime")),
        "move_split_segment": [], "state": state, "type": _int(m.get("type")),
        "squad_list": form, "formationid": _int(m.get("formation_id")),
        "target_type": _int(m.get("target_type")),
        "aid": _int(wz.get("aid")),
        "battletime": _int(m.get("battletime")), "battleresult": _int(m.get("battleresult")),
        "equiped_skin": [], "kid": live_state.WORLD_KID, "world_kid": live_state.WORLD_KID,
        "power": _int(m.get("power")), "origin_power": _int(m.get("power")),
        "side": 0, "camp": 0,
    }
    mtype = _int(m.get("type"))
    if mtype == MT_MONSTER:
        out["frostfire_war_atk_monster"] = {"monster_id": _int(m.get("target_id"))}
    elif mtype in (MT_COLLECT, MT_BURST):
        col = m.get("collect") or {}
        out["frostfire_war_collect"] = {
            "resource_id": _int(col.get("resource_id")),
            "monster_dead": bool(col.get("monster_dead")),
            "collect_speed": _int(col.get("collect_speed")),
            "sit_begin_time": _int(col.get("sit_begin_time")),
        }
    elif mtype == MT_CENTER:
        out["frostfire_war_atk_center"] = {"targetid": _int(m.get("target_id"), 1)}
    expr = m.get("map_expression")
    if isinstance(expr, dict) and _int(expr.get("expression_id")) > 0:
        out["map_expression"] = {"expression_id": _int(expr.get("expression_id")),
                                 "expression_time": _int(expr.get("expression_time"))}
    return out


# ---------------------------------------------------------------------------
# score helpers
# ---------------------------------------------------------------------------


def _queue_score(fw: dict, wz: dict, tag: int, value: int) -> None:
    tag = _int(tag)
    if tag <= 0:
        return
    value = max(0, _int(value))
    scores = wz.setdefault("score", _empty_score())
    key = str(tag)
    old = _int(scores.get(key))
    if old == value:
        return
    scores[key] = value
    _add_event(fw, "notify_frostfire_score", {"tag": tag, "score": value})


def _add_tag(fw: dict, wz: dict, tag: int, delta: int) -> int:
    delta = _int(delta)
    if delta == 0:
        return _int((wz.get("score") or {}).get(str(_int(tag))))
    cur = _int((wz.get("score") or {}).get(str(_int(tag))))
    new = max(0, cur + delta)
    _queue_score(fw, wz, tag, new)
    return new


def _sync_passive_tags(fw: dict, wz: dict, data: dict, cap_now: int) -> bool:
    """Add passive per-minute tags up to cap_now (skill 1 tag 5, Kathy tag 9)."""
    cap = min(_int(cap_now), _int(wz.get("end")))
    action_start = _int(wz.get("action_start"), _int(wz.get("start")) + 180)
    if cap <= action_start:
        return False
    changed = False
    scores = wz.setdefault("score", _empty_score())
    # skill 1: GetResByMin returns effects[2] (60 per minute); count from
    # the moment the skill was learned (or action start if learned earlier).
    slot1 = (wz.get("skill_slots") or {}).get("1")
    if isinstance(slot1, dict) and _int(slot1.get("id")) == 1:
        sk = _skill(1) or {}
        per_min = _int((sk.get("effects") or [0, 60])[1], 60)
        learned = _int((wz.get("skill_learn_ts") or {}).get("1"))
        start = max(action_start, learned if learned > 0 else action_start)
        if cap > start:
            target = int((cap - start) // 60) * per_min
            cur = _int(scores.get("5"))
            if target > cur:
                _queue_score(fw, wz, TAG_PRODUCE, target)
                changed = True
    # Kathy expert 70094: +500*level per minute (tag 9)
    per_min = _kathy_per_min(data)
    if per_min > 0:
        target = int((cap - action_start) // 60) * per_min
        cur = _int(scores.get("9"))
        if target > cur:
            _queue_score(fw, wz, TAG_EXPERT, target)
            changed = True
    return changed


def _working_accrued(m: dict, now: int) -> int:
    if _int(m.get("state")) != MARCH_WORKING:
        return 0
    if _int(m.get("type")) not in (MT_COLLECT, MT_BURST):
        return 0
    total = _int(m.get("collect_total"))
    speed = _int((m.get("collect") or {}).get("collect_speed"))
    begin = _int((m.get("collect") or {}).get("sit_begin_time"))
    if total <= 0 or speed <= 0 or begin <= 0:
        return 0
    sec = max(0, _int(now) - begin)
    return min(total, sec * speed)


def _total_banked(wz: dict) -> int:
    scores = wz.get("score") or {}
    # tag 2 is reserved (no client result_detail row) and stays 0
    return sum(max(0, _int(v)) for k, v in scores.items() if str(k) != "2")


def _self_value_now(fw: dict, wz: dict, data: dict, now: int) -> int:
    _sync_passive_tags(fw, wz, data, now)
    total = _total_banked(wz)
    for m in (wz.get("marches") or {}).values():
        if isinstance(m, dict):
            total += _working_accrued(m, now)
    return int(total)


def _type_value_payload(wz: dict) -> list[dict]:
    scores = wz.get("score") or {}
    return [{"k": t, "v": _int(scores.get(str(t)))} for t in SCORE_TAGS]


# ---------------------------------------------------------------------------
# skill / expert effect helpers
# ---------------------------------------------------------------------------


def _skill_learned(fw: dict, sid: int) -> bool:
    for v in (fw.get("skill_slots") or {}).values():
        if isinstance(v, dict) and _int(v.get("id")) == int(sid):
            return True
    return False


def _skill_active(slotmap: dict, sid: int, now: int) -> bool:
    for v in (slotmap or {}).values():
        if isinstance(v, dict) and _int(v.get("id")) == int(sid):
            cast = _int(v.get("time"))
            sk = _skill(sid) or {}
            eff = sk.get("effects") or []
            dur = _int(eff[0], 60) if eff else 60
            return cast > 0 and cast <= _int(now) <= cast + dur
    return False


def _skill_cd_remaining(slotmap: dict, sid: int, now: int) -> int:
    for v in (slotmap or {}).values():
        if isinstance(v, dict) and _int(v.get("id")) == int(sid):
            cast = _int(v.get("time"))
            if cast <= 0:
                return 0
            sk = _skill(sid) or {}
            eff = sk.get("effects") or []
            cd = _int(eff[2], 300) if len(eff) > 2 else 300
            return max(0, cast + cd - _int(now))
    return 0


def _res_speed_percent(fw: dict, wz: dict, t: int) -> int:
    pct = 0
    if _skill_learned(fw, 7):
        pct += _int(((_skill(7) or {}).get("effects") or [15])[0], 15)
    if _skill_active(wz.get("skill_slots") or {}, 10, t):
        eff = (_skill(10) or {}).get("effects") or [60, 50, 300]
        pct += _int(eff[1], 50)
    return pct


def _collect_speed(fw: dict, wz: dict, data: dict, rid: int, t: int) -> int:
    rc = _resource(rid) or {}
    base = max(1, _int(rc.get("speed"), 1))
    pct = _res_speed_percent(fw, wz, t) + _kathy_gather_bonus(data) * 100.0
    return max(1, int(math.ceil(base * (1.0 + pct / 100.0))))


def _troop_capacity(data: dict, fw: dict) -> int:
    world = ((config().get("system") or {}).get("world_march") or {})
    cap = _int(world.get("default_troop_limit"), 500)
    # base 500 + completed research troop_limit_increase (tech 10506) and the
    # Frostfire War tier-3 skill capacity bonus; other buff sources are not
    # fabricated.
    try:
        import research
        cap = research.troop_limit(data, base=cap)
    except Exception:  # noqa: BLE001
        pass
    if _skill_learned(fw, 3):
        eff = (_skill(3) or {}).get("effects") or [12000]
        cap += _int(eff[0], 12000)
    return max(500, cap)


def _soldier_tier_power(sid: int) -> int:
    tier = (int(sid) // 100) % 100
    if tier <= 0:
        tier = 12
    tier = max(1, min(12, tier))
    return int(live_state._SOLDIER_TIER_POWER[tier - 1])


def _soldier_id_valid(sid: int) -> bool:
    sid = int(sid)
    if sid <= 0:
        return False
    stype = sid // 10000
    tier = (sid // 100) % 100
    lvl = sid % 100
    return stype in (1, 2, 3) and 1 <= tier <= 12 and lvl == 0


def _formation_power(data: dict, fw: dict, wz: dict, m: dict, t: int) -> int:
    form = m.get("formation") or _formation_empty(0)
    total = 0
    for s in form.get("soldier") or []:
        total += _int(s.get("count")) * _soldier_tier_power(_int(s.get("id")))
    heroes = data.get("heroes") or {}
    for h in form.get("hero_id") or []:
        hid = _int(h.get("v"))
        hd = heroes.get(str(hid)) if isinstance(heroes, dict) else None
        if not isinstance(hd, dict):
            continue
        total += max(1, _int(hd.get("lev"), 1)) * 1200 + _int(hd.get("star")) * 10000
    if total <= 0:
        return 0
    mult = 1.0
    if _skill_active(wz.get("skill_slots") or {}, 9, t):
        eff = (_skill(9) or {}).get("effects") or [60, 66, 300, 60]
        mult += _int(eff[1], 66) / 100.0
    mult += _kathy_battle_bonus(data)
    return int(total * mult)


def _injure_heroes(fw: dict, wz: dict, data: dict, m: dict, t: int) -> list[dict]:
    form = m.get("formation") or {}
    if not form.get("hero_id"):
        return []
    cfg = _cfgc()
    base = _int(cfg.get("hero_injured_time"), 300)
    if _skill_learned(fw, 8):
        eff = (_skill(8) or {}).get("effects") or [30]
        red = _int(eff[0], 30)
        # skill 8 reduces the recovery time (estimated: percentage of 300s)
        recover = max(1, int(round(base * (1.0 - red / 100.0))))
    else:
        recover = base
    end = _int(t) + recover
    out = []
    for h in form.get("hero_id") or []:
        hid = _int(h.get("v"))
        if hid > 0:
            fw.setdefault("hero_injured", {})[str(hid)] = end
            wz.setdefault("hero_injured", {})[str(hid)] = end
            out.append({"k": hid, "v": end})
    if out:
        _add_event(fw, "notify_frostfire_hero_injured", {"hero_injured": out})
    return out


def _cleanup_injured(fw: dict, wz: dict, now: int) -> None:
    for store in (fw.get("hero_injured") or {}, wz.get("hero_injured") or {}):
        for k in list(store.keys()):
            if _int(store.get(k)) <= _int(now):
                store.pop(k, None)


# ---------------------------------------------------------------------------
# travel / formation helpers
# ---------------------------------------------------------------------------


def _base_move_speed(mtype: int) -> float:
    cfg = _cfgc()
    if _int(mtype) == MT_PICKUP:
        pct = _int(cfg.get("march_pick_speed_extra_percent"), 4)
    else:
        pct = _int(cfg.get("march_speed_extra_percent"), 1)
    # Base 4.0 cells/s is the same convention used by Brawl War for the same
    # config field; the Mine map is 240x240 so a cross-map march stays ~30-70s.
    return 4.0 * (1.0 + pct / 100.0)


def _travel_time(fw: dict, src: dict, dst: dict, mtype: int, t: int) -> int:
    speed = _base_move_speed(mtype)
    if _int(mtype) != MT_PICKUP and _skill_learned(fw, 4):
        eff = (_skill(4) or {}).get("effects") or [25]
        speed *= 1.0 + _int(eff[0], 25) / 100.0
    dist = math.hypot(float(_int(dst["x"]) - _int(src["x"])),
                      float(_int(dst["y"]) - _int(src["y"])))
    return max(2, int(math.ceil(dist / max(0.5, speed))))


def _alloc_fid(wz: dict) -> int:
    used = {_int(m.get("formation_id")) for m in (wz.get("marches") or {}).values()
            if isinstance(m, dict) and _int(m.get("formation_id")) > 0}
    for fid in range(1, 33):
        if fid not in used:
            return fid
    return max(used, default=0) + 1


def _parse_pair_list(raw) -> list[tuple[int, int]]:
    out = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            out.append((_int(k), _int(v)))
    elif isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, dict):
                out.append((_int(item.get("k", item.get("pos", 0))),
                            _int(item.get("v", item.get("value", 0)))))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append((_int(item[0]), _int(item[1])))
    return out


def _active_hero_ids(wz: dict, exclude_mid: int = 0) -> set[int]:
    out = set()
    for mid_s, m in (wz.get("marches") or {}).items():
        if not isinstance(m, dict) or _int(m.get("id")) == _int(exclude_mid):
            continue
        for h in (m.get("formation") or {}).get("hero_id") or []:
            hid = _int(h.get("v"))
            if hid > 0:
                out.add(hid)
    return out


def _validate_formation_locked(data: dict, fw: dict, wz: dict, raw, now: int,
                               need_troops: bool = True) -> tuple[dict | None, int]:
    raw = raw if isinstance(raw, dict) else {}
    heroes = _parse_pair_list(raw.get("hero_id"))
    soldiers = _parse_pair_list(raw.get("soldier"))
    if not need_troops and not heroes and not all(c <= 0 for _s, c in soldiers):
        # pickup ignores formation; caller won't request validation
        pass
    cap = _troop_capacity(data, fw)
    total_soldiers = 0
    hero_map = (data.get("heroes") or {})
    used_heroes = _active_hero_ids(wz)
    seen_hero = set()
    out_heroes = []
    for pos, hid in heroes:
        if hid <= 0 or _int(pos) < 0:
            continue
        if hid in seen_hero:
            return None, 3503
        if not isinstance(hero_map.get(str(hid)), dict):
            return None, 3503
        rec_ts = _int((fw.get("hero_injured") or {}).get(str(hid)))
        if rec_ts > int(now):
            return None, _err("err_frostfire_war_hero_injured", 10722)
        if hid in used_heroes:
            return None, 3503
        seen_hero.add(hid)
        out_heroes.append({"k": _int(pos), "v": hid})
    out_soldiers = []
    seen_sid = set()
    for sid, cnt in soldiers:
        if sid <= 0 or cnt <= 0:
            continue
        if not _soldier_id_valid(sid) or sid in seen_sid:
            return None, 3503
        seen_sid.add(sid)
        total_soldiers += cnt
        out_soldiers.append({"id": sid, "count": cnt, "minor_wound": 0})
    if total_soldiers > cap:
        return None, 3503
    if need_troops and (total_soldiers <= 0 or not out_soldiers):
        return None, 3503
    if not out_heroes and need_troops:
        # WOS allows marches with soldiers only in some views, but Frostfire
        # expedition always sends at least one hero; keep it permissive and
        # only require a real formation.
        pass
    fid = _alloc_fid(wz)
    form = {"id": fid, "soldier": out_soldiers, "hero_id": out_heroes}
    return form, 0


def _find_self_march(wz: dict, mid) -> dict | None:
    m = (wz.get("marches") or {}).get(str(_int(mid)))
    return m if isinstance(m, dict) else None


def _count_active(wz: dict, pred) -> int:
    return sum(1 for m in (wz.get("marches") or {}).values()
               if isinstance(m, dict) and not m.get("_returned") and pred(m))


def _march_limit_error(wz: dict, mtype: int) -> int:
    """Return error code when a new march of mtype would exceed queue limits."""
    if _int(mtype) == MT_PICKUP:
        if _count_active(wz, lambda m: _int(m.get("type")) == MT_PICKUP) >= 1:
            return 3503
        return 0
    if _int(mtype) == MT_CENTER:
        if _count_active(wz, lambda m: _int(m.get("type")) == MT_CENTER) >= 1:
            return 3503
    world = ((config().get("system") or {}).get("world_march") or {})
    general_max = max(1, _int(world.get("march_max"), 6))
    general_active = _count_active(wz, lambda m: _int(m.get("type")) != MT_PICKUP)
    if general_active >= general_max:
        return 3503
    return 0


# ---------------------------------------------------------------------------
# map object mutations
# ---------------------------------------------------------------------------


def _release_target_locked(fw: dict, wz: dict, m: dict, t: int, reason: str) -> None:
    """Detach a working march from its target, keeping remaining resources."""
    if _int(m.get("state")) != MARCH_WORKING:
        return
    t = _int(t)
    mtype = _int(m.get("type"))
    key = m.get("target_key")
    uid = _int(wz.get("uid"))
    city = wz.get("city_point") or _pt(200, 200)
    if mtype == MT_COLLECT:
        v = (wz.get("veins") or {}).get(key or "")
        if isinstance(v, dict):
            used = _working_accrued(m, t)
            remaining = max(0, _int(m.get("collect_total")) - used)
            v["count"] = remaining
            v["uid"] = 0
            v["march_id"] = 0
            v["abbr"] = ""
            v["nick_name"] = ""
            v["win"] = False
            v["recover_ts"] = 0
            if remaining <= 0:
                wz["veins"].pop(key, None)
                _ev_obj_del(fw, v["point"], TYPE_VEIN)
            else:
                _ev_obj_update(fw, _vein_payload(v))
    elif mtype == MT_BURST:
        b = (wz.get("bursts") or {}).get(key or "")
        if isinstance(b, dict):
            used = _working_accrued(m, t)
            remaining = max(0, _int(m.get("collect_total")) - used)
            b["count"] = remaining
            b["uid"] = 0
            b["march_id"] = 0
            b["abbr"] = ""
            b["nick_name"] = ""
            b["recover_ts"] = 0
            if remaining <= 0 or t >= _int(b.get("expire_ts")):
                wz["bursts"].pop(key, None)
                _ev_obj_del(fw, b["point"], TYPE_BURST)
            else:
                _ev_obj_update(fw, _burst_payload(b))
    elif mtype == MT_CENTER:
        c = wz.get("center") or {}
        if _int(c.get("march_id")) == _int(m.get("id")):
            c["uid"] = 0
            c["march_id"] = 0
            c["begin_time"] = 0
            c["abbr"] = ""
            c["nick_name"] = ""
            c["stand_time"] = 0
            c["recover_ts"] = 0
            _ev_obj_update(fw, _center_payload(c))
    # keep collect extra informative for the returning march
    if mtype in (MT_COLLECT, MT_BURST) and isinstance(m.get("collect"), dict):
        m["collect"]["collect_speed"] = 0
        m["collect"]["sit_begin_time"] = 0
        m["collect"]["monster_dead"] = True


def _start_return_locked(fw: dict, wz: dict, m: dict, t: int, return_sec: int | None = None,
                        from_point: dict | None = None) -> None:
    t = _int(t)
    city = wz.get("city_point") or _pt(200, 200)
    target = m.get("target_point") or from_point or city
    sec = max(2, _int(return_sec if return_sec is not None else m.get("travel_sec"), 2))
    m["state"] = MARCH_RETURNING
    m["return_from"] = _pt(target["x"], target["y"])
    m["starttime"] = t
    m["endtime"] = t + sec
    m["travel_sec"] = sec
    m["deplete_ts"] = 0


def _finish_collect_locked(st, fw: dict, wz: dict, data: dict, m: dict, t: int,
                           depleted: bool) -> None:
    """Bank accumulated Orichalcum and send a working collect march home."""
    t = _int(t)
    accrued = _working_accrued(m, t)
    if depleted:
        accrued = _int(m.get("collect_total"))
    mtype = _int(m.get("type"))
    key = m.get("target_key")
    uid = _int(wz.get("uid"))
    if mtype == MT_COLLECT:
        v = (wz.get("veins") or {}).get(key or "")
        if isinstance(v, dict):
            remaining = 0 if depleted else max(0, _int(m.get("collect_total")) - accrued)
            v["count"] = remaining
            v["uid"] = 0
            v["march_id"] = 0
            v["abbr"] = ""
            v["nick_name"] = ""
            v["win"] = False
            v["recover_ts"] = 0
            if remaining <= 0:
                wz["veins"].pop(key, None)
                _ev_obj_del(fw, v["point"], TYPE_VEIN)
            else:
                _ev_obj_update(fw, _vein_payload(v))
    elif mtype == MT_BURST:
        b = (wz.get("bursts") or {}).get(key or "")
        if isinstance(b, dict):
            remaining = 0 if depleted else max(0, _int(m.get("collect_total")) - accrued)
            b["count"] = remaining
            b["uid"] = 0
            b["march_id"] = 0
            b["abbr"] = ""
            b["nick_name"] = ""
            b["recover_ts"] = 0
            if remaining <= 0:
                wz["bursts"].pop(key, None)
                _ev_obj_del(fw, b["point"], TYPE_BURST)
            else:
                _ev_obj_update(fw, _burst_payload(b))
    if accrued > 0:
        _add_tag(fw, wz, TAG_COLLECT, accrued)
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "frostfire_orichalcum", accrued, t)
        except Exception:  # noqa: BLE001
            pass
    m["collect_banked"] = _int(m.get("collect_banked")) + accrued
    m["collect_total"] = 0
    if isinstance(m.get("collect"), dict):
        m["collect"]["collect_speed"] = 0
        m["collect"]["sit_begin_time"] = 0
        m["collect"]["monster_dead"] = True
    _start_return_locked(fw, wz, m, t)
    _ev_march_self_update(fw, wz, m)
    st.audit("frostfire_war_collect_bank", category="event", before={},
             after={"march": _int(m.get("id")), "amount": accrued,
                    "tag": TAG_COLLECT, "value": _int((wz.get("score") or {}).get("1"))},
             detail={"depleted": bool(depleted), "type": mtype})


def _spawn_dead_drops_locked(fw: dict, wz: dict, v: dict, t: int) -> list[dict]:
    """Spawn dead_drop Orichalcum piles around a defeated vein guard."""
    rc = _resource(_int(v.get("id"))) or {}
    total = _int(rc.get("dead_drop"))
    if total <= 0:
        return []
    dur = _int(_cfgc().get("drop_duration"), 240)
    mw, mh = _map_dims()
    candidates = [(2, 0), (-2, 0), (0, 2), (0, -2), (3, 2), (-3, -2),
                  (2, 3), (-2, -3), (4, 0), (0, 4)]
    base_x, base_y = _int(v["point"]["x"]), _int(v["point"]["y"])
    taken = set((wz.get("drops") or {}).keys()) | set((wz.get("veins") or {}).keys()) | \
        set((wz.get("monsters") or {}).keys()) | set((wz.get("bursts") or {}).keys())
    taken.add(_key(wz["center"]["x"], wz["center"]["y"]))
    spots = []
    for dx, dy in candidates:
        x, y = base_x + dx, base_y + dy
        if x < 2 or y < 2 or x >= mw - 2 or y >= mh - 2:
            continue
        r = _rect_for(x, y, 1, 1)
        if _rect_forbidden(r) or _key(x, y) in taken:
            continue
        spots.append((x, y))
        taken.add(_key(x, y))
        if len(spots) >= 4:
            break
    if not spots:
        spots = [(base_x, base_y)]
    parts = []
    n = len(spots)
    base_cnt = total // n
    rem = total % n
    for i, (x, y) in enumerate(spots):
        cnt = base_cnt + (1 if i < rem else 0)
        if cnt <= 0:
            continue
        key = _key(x, y)
        d = {"key": key, "point": _pt(x, y), "count": cnt,
             "total": cnt, "create_time": _int(t), "expire_ts": _int(t) + dur,
             "parent_pos": _pt(base_x, base_y), "expired": False}
        wz.setdefault("drops", {})[key] = d
        _ev_obj_add(fw, _drop_payload(d))
        parts.append(d)
    return parts


def _occupy_center_locked(st, fw: dict, wz: dict, data: dict, m: dict, t: int) -> bool:
    t = _int(t)
    c = wz.get("center")
    if not isinstance(c, dict) or _int(c.get("uid")) not in (0, _int(wz.get("uid"))):
        return False
    uid = _int(wz.get("uid"))
    c["uid"] = uid
    c["march_id"] = _int(m.get("id"))
    c["begin_time"] = t
    c["abbr"] = _abbr(data)
    c["nick_name"] = _nick(data)
    c["stand_time"] = 0
    c["recover_ts"] = 0
    m["state"] = MARCH_WORKING
    m["collect"] = {}
    m["battletime"] = 0
    _ev_obj_update(fw, _center_payload(c))
    _ev_march_self_update(fw, wz, m)
    _occ_skill_reward(fw, wz, m, True, t)
    return True


def _occ_skill_reward(fw: dict, wz: dict, m: dict, success: bool, t: int) -> None:
    """Tier-3 skills: id5 +5000 on successful capture (tag 7), id6 +5000 on
    failed capture (tag 8), each with the config's 60 s cooldown (estimated
    single-player trigger; no other Chiefs exist to attack)."""
    sid = 5 if success else 6
    if not _skill_learned(fw, sid):
        return
    sk = _skill(sid) or {}
    eff = sk.get("effects") or [5000, 60]
    amount = _int(eff[0], 5000)
    cd = _int(eff[1], 60) if len(eff) > 1 else 60
    cds = wz.setdefault("skill_cd", {"occ_success": 0, "occ_fail": 0})
    key = "occ_success" if success else "occ_fail"
    if _int(t) < _int(cds.get(key)) + cd:
        return
    cds[key] = _int(t)
    _add_tag(fw, wz, TAG_OCC_SUCCESS if success else TAG_OCC_FAILED, amount)


def _start_collect_locked(st, fw: dict, wz: dict, data: dict, m: dict, target: dict,
                          rid: int, t: int, is_burst: bool) -> None:
    t = _int(t)
    uid = _int(wz.get("uid"))
    cs = _collect_speed(fw, wz, data, rid, t)
    total = max(0, _int(target.get("count")))
    if is_burst:
        target["uid"] = uid
        target["march_id"] = _int(m.get("id"))
        target["abbr"] = _abbr(data)
        target["nick_name"] = _nick(data)
        target["recover_ts"] = 0
        target["create_time"] = _int(target.get("create_time"))
        _ev_obj_update(fw, _burst_payload(target))
    else:
        target["uid"] = uid
        target["march_id"] = _int(m.get("id"))
        target["abbr"] = _abbr(data)
        target["nick_name"] = _nick(data)
        target["monster_dead"] = True
        target["win"] = True
        target["time"] = t
        target["atk_point"] = _pt((m.get("origin_point") or {}).get("x", 0),
                                  (m.get("origin_point") or {}).get("y", 0))
        target["recover_ts"] = 0
        _ev_obj_update(fw, _vein_payload(target))
    m["state"] = MARCH_WORKING
    m["collect_total"] = total
    m["collect"] = {"resource_id": _int(rid), "monster_dead": True,
                    "collect_speed": cs, "sit_begin_time": t}
    m["deplete_ts"] = t + int(math.ceil(total / float(max(1, cs)))) if total > 0 else t
    m["battletime"] = 0
    _ev_march_self_update(fw, wz, m)


def _engine_frostfire_duel(data: dict, m: dict, my_power: int, target_power: int,
                            seed_base: int) -> tuple[bool, dict | None]:
    """Resolve a Frostfire march battle with the original client engine.

    Uses the march's real hero/soldier formation vs a power-projected NPC
    side (config only stores recommendPower / soldier count)."""
    try:
        import battle_stats as _bs
        form = m.get("formation") or {}
        heroes = []
        for h in form.get("hero_id") or []:
            if isinstance(h, dict):
                k = _int(h.get("k")); v = _int(h.get("v"))
            else:
                continue
            if v > 0:
                heroes.append([k if k > 0 else len(heroes) + 1, v])
        soldiers = []
        for s in form.get("soldier") or []:
            if isinstance(s, dict):
                sid = _int(s.get("id") if s.get("id") is not None else s.get("k"))
                cnt = _int(s.get("count") if s.get("count") is not None else s.get("v"))
                if sid > 0 and cnt > 0:
                    soldiers.append({"id": sid, "count": cnt})
        if not heroes:
            return True, None
        seed = 880000 + (_int(seed_base) % 100000)
        duel = _bs.duel_with_power(data, heroes, _int(target_power), max(1, _int(my_power)),
                                   seed=seed, battle_type=2, limit_time=120000,
                                   battle_id=_int(m.get("id")), soldiers=soldiers,
                                   enemy_count=3)
        if duel is None:
            return my_power >= target_power > 0, None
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
        return bool(duel["win"]), meta
    except Exception:  # noqa: BLE001
        return my_power >= target_power > 0, None


def _resolve_arrival_locked(st, fw: dict, wz: dict, data: dict, m: dict, t: int) -> None:
    t = _int(t)
    mtype = _int(m.get("type"))
    key = m.get("target_key") or ""
    uid = _int(wz.get("uid"))
    origin = m.get("origin_point") or wz.get("city_point") or _pt(200, 200)
    if mtype == MT_PICKUP:
        d = (wz.get("drops") or {}).get(key)
        if isinstance(d, dict) and not d.get("expired") and _int(t) < _int(d.get("expire_ts")):
            amt = max(0, _int(d.get("count")))
            wz["drops"].pop(key, None)
            _ev_obj_del(fw, d["point"], TYPE_DROP)
            if amt > 0:
                _add_tag(fw, wz, TAG_PICK, amt)
            st.audit("frostfire_war_pickup", category="event", before={},
                     after={"march": _int(m.get("id")), "amount": amt,
                            "tag": TAG_PICK, "value": _int((wz.get("score") or {}).get("3"))},
                     detail={"point": d.get("point")})
        # pickup squad returns immediately (no working state)
        _start_return_locked(fw, wz, m, t)
        _ev_march_self_update(fw, wz, m)
        return

    if mtype == MT_MONSTER:
        mon = (wz.get("monsters") or {}).get(key)
        if not isinstance(mon, dict) or not mon.get("alive", True):
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        mc = _monster(_int(mon.get("id"))) or {}
        target_power = _int(mc.get("recommendPower"))
        my_power = _formation_power(data, fw, wz, m, t)
        win, battle_meta = _engine_frostfire_duel(data, m, my_power, target_power,
                                                  _int(mon.get("id")) * 131 + _int(m.get("id")))
        mon["win"] = bool(win)
        mon["time"] = t
        mon["atk_point"] = _pt(origin["x"], origin["y"])
        _ev_obj_update(fw, _monster_payload(mon))
        m["battletime"] = t
        m["battleresult"] = 1 if win else 2
        if win:
            mon["alive"] = False
            wz["monsters"].pop(key, None)
            _ev_obj_del(fw, mon["point"], TYPE_MONSTER)
            base_xp = _int(mc.get("dropid"))
            xp = int(math.ceil(base_xp * (1.0 + _kathy_kill_xp_bonus(data)))) if base_xp > 0 else 0
            if xp > 0:
                fw["skill_point"] = _int(fw.get("skill_point")) + xp
                wz["skill_point"] = _int(fw.get("skill_point"))
                _add_event(fw, "notify_frostfire_skill_point_update",
                           {"skill_point": _int(fw.get("skill_point"))})
            if _skill_learned(fw, 2):
                eff = (_skill(2) or {}).get("effects") or [1500]
                _add_tag(fw, wz, TAG_ATK_NPC, _int(eff[0], 1500))
            st.audit("frostfire_war_patrol_battle", category="event", before={},
                     after={"win": True, "march": _int(m.get("id")),
                            "monster": _int(mon.get("id")), "xp": xp,
                            "skill_point": _int(fw.get("skill_point"))},
                     detail={"power": my_power, "target_power": target_power,
                             "battle": battle_meta})
        else:
            _injure_heroes(fw, wz, data, m, t)
            _occ_skill_reward(fw, wz, m, False, t)
            st.audit("frostfire_war_patrol_battle", category="event", before={},
                     after={"win": False, "march": _int(m.get("id")),
                            "monster": _int(mon.get("id")), "xp": 0},
                     detail={"power": my_power, "target_power": target_power,
                             "battle": battle_meta})
        _start_return_locked(fw, wz, m, t)
        _ev_march_self_update(fw, wz, m)
        return

    if mtype == MT_COLLECT:
        v = (wz.get("veins") or {}).get(key)
        if not isinstance(v, dict):
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        # target occupied (single-player: own other march) -> return
        if _int(v.get("uid")) not in (0, uid) or (
                _int(v.get("march_id")) > 0 and _int(v.get("march_id")) != _int(m.get("id"))):
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        if not v.get("monster_dead"):
            mid = _int(v.get("monster_id"))
            mc = _monster(mid) or {}
            target_power = _int(mc.get("recommendPower"))
            my_power = _formation_power(data, fw, wz, m, t)
            win, battle_meta = _engine_frostfire_duel(data, m, my_power, target_power,
                                                      _int(mid) * 137 + _int(m.get("id")))
            v["win"] = bool(win)
            v["time"] = t
            v["atk_point"] = _pt(origin["x"], origin["y"])
            m["battletime"] = t
            m["battleresult"] = 1 if win else 2
            if not win:
                _ev_obj_update(fw, _vein_payload(v))
                _injure_heroes(fw, wz, data, m, t)
                # a failed capture counts as a failed occupation (skill 6)
                _occ_skill_reward(fw, wz, m, False, t)
                st.audit("frostfire_war_vein_battle", category="event", before={},
                         after={"win": False, "march": _int(m.get("id")),
                                "vein": key, "guard": mid, "xp": 0},
                         detail={"power": my_power, "target_power": target_power,
                                 "battle": battle_meta})
                _start_return_locked(fw, wz, m, t)
                _ev_march_self_update(fw, wz, m)
                return
            v["monster_dead"] = True
            drops = _spawn_dead_drops_locked(fw, wz, v, t)
            _occ_skill_reward(fw, wz, m, True, t)
            st.audit("frostfire_war_vein_battle", category="event", before={},
                     after={"win": True, "march": _int(m.get("id")), "vein": key,
                            "guard": mid, "xp": 0,
                            "drops": [{"point": d["point"], "count": d["count"]} for d in drops]},
                     detail={"power": my_power, "target_power": target_power,
                             "battle": battle_meta})
            _start_collect_locked(st, fw, wz, data, m, v, _int(v.get("id")), t, False)
            return
        # unguarded, free vein -> occupy and start collecting
        _occ_skill_reward(fw, wz, m, True, t)
        _start_collect_locked(st, fw, wz, data, m, v, _int(v.get("id")), t, False)
        return

    if mtype == MT_BURST:
        b = (wz.get("bursts") or {}).get(key)
        if not isinstance(b, dict) or t < _int(b.get("spawn_ts")) or t >= _int(b.get("expire_ts")) \
                or _int(b.get("count")) <= 0:
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        if _int(b.get("uid")) not in (0, uid) or (
                _int(b.get("march_id")) > 0 and _int(b.get("march_id")) != _int(m.get("id"))):
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        _start_collect_locked(st, fw, wz, data, m, b, 1300004, t, True)
        return

    if mtype == MT_CENTER:
        c = wz.get("center") or {}
        unlock = _int(wz.get("start")) + _int(_cfgc().get("box_unlock_time"), 1380)
        if t < unlock:
            _start_return_locked(fw, wz, m, t)
            _ev_march_self_update(fw, wz, m)
            return
        if _int(c.get("uid")) in (0, uid):
            if _int(c.get("uid")) == uid and _int(c.get("march_id")) != _int(m.get("id")):
                _start_return_locked(fw, wz, m, t)
                _ev_march_self_update(fw, wz, m)
                return
            _occupy_center_locked(st, fw, wz, data, m, t)
            st.audit("frostfire_war_center_occupy", category="event", before={},
                     after={"march": _int(m.get("id")), "begin_time": t})
            return
        # another occupant (never in single-player): return without reward
        _start_return_locked(fw, wz, m, t)
        _ev_march_self_update(fw, wz, m)
        return
    _start_return_locked(fw, wz, m, t)
    _ev_march_self_update(fw, wz, m)


def _arrive_home_locked(st, fw: dict, wz: dict, m: dict, t: int) -> None:
    mid = _int(m.get("id"))
    wz.get("marches", {}).pop(str(mid), None)
    _ev_march_del(fw, wz, m, mid)
    fid = _int(m.get("formation_id"))
    if fid > 0:
        _ev_formation(fw, fid, None)
    st.audit("frostfire_war_march_home", category="event", before={},
             after={"march": mid, "type": _int(m.get("type")), "ts": _int(t)})


def _cleanup_expired_drops_locked(st, fw: dict, wz: dict, t: int) -> None:
    for key in list((wz.get("drops") or {}).keys()):
        d = wz["drops"].get(key)
        if isinstance(d, dict) and _int(t) >= _int(d.get("expire_ts")):
            wz["drops"].pop(key, None)
            _ev_obj_del(fw, d["point"], TYPE_DROP)


# ---------------------------------------------------------------------------
# advance / settlement
# ---------------------------------------------------------------------------


def _burst_expire_guard(wz: dict, key: str) -> bool:
    b = (wz.get("bursts") or {}).get(key)
    if not isinstance(b, dict):
        return False
    if _int(b.get("march_id")) > 0:
        m = _find_self_march(wz, b.get("march_id"))
        if isinstance(m, dict) and _int(m.get("state")) == MARCH_WORKING:
            return False
    return True


def _advance_locked(st, fw: dict, wz: dict, data: dict, now: int,
                    notify_result: bool = True, force_end: bool = False) -> bool:
    """Event-driven simulation up to min(now, end); settles at the end."""
    if not isinstance(wz, dict) or wz.get("settled"):
        return False
    now = _int(now)
    end = _int(wz.get("end"))
    target = min(now, end)
    start = _int(wz.get("start"))
    if target < start:
        return False
    changed = False
    guard = 0
    while guard < CATCHUP_GUARD:
        guard += 1
        cand: list[tuple[int, int, str, object]] = []
        # burst warnings
        sched = wz.get("burst_schedule") or []
        bi = _int(wz.get("next_burst_i"))
        if bi < len(sched):
            row = sched[bi]
            if _int(row.get("warn_ts")) <= target:
                cand.append((_int(row["warn_ts"]), 0, "burst_warn", bi))
        # march events
        for mid_s, m in list((wz.get("marches") or {}).items()):
            if not isinstance(m, dict):
                continue
            stt = _int(m.get("state"))
            if stt in (MARCH_MOVING, MARCH_RETURNING):
                t = _int(m.get("endtime"))
                if t <= target:
                    cand.append((t, 1, "march_home" if stt == MARCH_RETURNING else "march_arrive",
                                 _int(m.get("id"))))
            elif stt == MARCH_WORKING and _int(m.get("type")) in (MT_COLLECT, MT_BURST):
                t = _int(m.get("deplete_ts"))
                if t <= 0:
                    cs = _int((m.get("collect") or {}).get("collect_speed"))
                    tot = _int(m.get("collect_total"))
                    t = _int((m.get("collect") or {}).get("sit_begin_time")) + int(math.ceil(tot / float(max(1, cs)))) if tot > 0 and cs > 0 else 10 ** 12
                    m["deplete_ts"] = t
                if t <= target:
                    cand.append((t, 1, "march_deplete", _int(m.get("id"))))
        # drops expiry
        for key, d in list((wz.get("drops") or {}).items()):
            if isinstance(d, dict) and _int(d.get("expire_ts")) <= target:
                cand.append((_int(d["expire_ts"]), 2, "drop_expire", key))
        # bursts expiry
        for key, b in list((wz.get("bursts") or {}).items()):
            if isinstance(b, dict) and _int(b.get("expire_ts")) <= target:
                cand.append((_int(b["expire_ts"]), 3, "burst_expire", key))
        if not cand:
            break
        cand.sort(key=lambda x: (x[0], x[1], _int(x[3]) if not isinstance(x[3], str) else 0))
        t, _prio, kind, arg = cand[0]
        if kind == "burst_warn":
            row = sched[arg]
            wz["next_burst_i"] = _int(arg) + 1
            pt = row["point"]
            key = _key(pt["x"], pt["y"])
            warn_ts = _int(row["warn_ts"])
            rc = _resource(1300004) or {}
            b = {
                "key": key, "point": _pt(pt["x"], pt["y"]),
                "id": 1300004, "count": _int(rc.get("res_count"), 4000),
                "total": _int(rc.get("res_count"), 4000),
                "create_time": warn_ts, "spawn_ts": _int(row["spawn_ts"]),
                "expire_ts": _int(row["expire_ts"]),
                "uid": 0, "march_id": 0, "recover_ts": 0,
                "abbr": "", "nick_name": "",
            }
            wz.setdefault("bursts", {})[key] = b
            _ev_obj_add(fw, _burst_payload(b))
            changed = True
            continue
        if kind == "march_arrive":
            m = _find_self_march(wz, arg)
            if isinstance(m, dict) and _int(m.get("state")) == MARCH_MOVING:
                _resolve_arrival_locked(st, fw, wz, data, m, t)
                changed = True
            continue
        if kind == "march_home":
            m = _find_self_march(wz, arg)
            if isinstance(m, dict) and _int(m.get("state")) == MARCH_RETURNING:
                _arrive_home_locked(st, fw, wz, m, t)
                changed = True
            continue
        if kind == "march_deplete":
            m = _find_self_march(wz, arg)
            if isinstance(m, dict) and _int(m.get("state")) == MARCH_WORKING:
                _finish_collect_locked(st, fw, wz, data, m, t, depleted=True)
                changed = True
            continue
        if kind == "drop_expire":
            d = (wz.get("drops") or {}).pop(arg, None)
            if isinstance(d, dict):
                _ev_obj_del(fw, d["point"], TYPE_DROP)
                changed = True
            continue
        if kind == "burst_expire":
            if _burst_expire_guard(wz, arg):
                b = (wz.get("bursts") or {}).pop(arg, None)
                if isinstance(b, dict):
                    _ev_obj_del(fw, b["point"], TYPE_BURST)
                    changed = True
            continue
    if _sync_passive_tags(fw, wz, data, target):
        changed = True
    if target >= end and not wz.get("settled"):
        _finalize_locked(st, fw, wz, data, end, notify_result=notify_result)
        changed = True
    return changed


def _rank_row_for_day(day: int, rank: int) -> dict | None:
    rows = config().get("gather_ranks") or []
    day = max(1, _int(day, 1))
    rank = max(1, _int(rank, 1))
    bucket = [r for r in rows if _int((r.get("warzone_day") or [0, 0])[0]) <= day
              <= _int((r.get("warzone_day") or [0, 0])[-1])]
    if not bucket:
        bucket = rows
    for r in bucket:
        rr = r.get("rank") or [0, 0]
        lo, hi = _int(rr[0]), _int(rr[-1])
        if lo <= rank <= hi:
            return r
    return bucket[-1] if bucket else None


def _finalize_locked(st, fw: dict, wz: dict, data: dict, t: int,
                     notify_result: bool = True) -> dict | None:
    """Settle the warzone at its end: bank work, rank Smelter, mail rewards."""
    if wz.get("settled"):
        return wz.get("result")
    t = _int(t)
    end = _int(wz.get("end"))
    _sync_passive_tags(fw, wz, data, end)
    uid = _int(wz.get("uid"))
    # 1) bank all still-working gather marches at end
    for m in list((wz.get("marches") or {}).values()):
        if not isinstance(m, dict) or _int(m.get("state")) != MARCH_WORKING:
            continue
        if _int(m.get("type")) in (MT_COLLECT, MT_BURST):
            accrued = _working_accrued(m, end)
            if accrued > 0:
                _add_tag(fw, wz, TAG_COLLECT, accrued)
                try:
                    import puzzle as _puzzle
                    _puzzle.on_event(st, "frostfire_orichalcum", accrued, end)
                except Exception:  # noqa: BLE001
                    pass
                m["collect_banked"] = _int(m.get("collect_banked")) + accrued
            m["collect_total"] = 0
            if isinstance(m.get("collect"), dict):
                m["collect"]["collect_speed"] = 0
                m["collect"]["sit_begin_time"] = 0
        elif _int(m.get("type")) == MT_CENTER:
            c = wz.get("center") or {}
            if _int(c.get("uid")) == uid and _int(c.get("march_id")) == _int(m.get("id")) \
                    and _int(c.get("begin_time")) > 0:
                held = max(0, end - _int(c.get("begin_time")))
                hold = wz.setdefault("center_hold", {"uid": 0, "seconds": 0})
                hold["uid"] = uid
                hold["seconds"] = _int(hold.get("seconds")) + held
                c["uid"] = 0
                c["march_id"] = 0
                c["begin_time"] = 0
                c["abbr"] = ""
                c["nick_name"] = ""
                c["stand_time"] = 0
                _ev_obj_update(fw, _center_payload(c))
                _ev_march_self_update(fw, wz, m)
    # 2) Smelter ranking: only real participants (local Chief)
    hold = wz.get("center_hold") or {"uid": 0, "seconds": 0}
    held_seconds = max(0, _int(hold.get("seconds")))
    center_score = held_seconds * 1000
    center_rank = 0
    center_rank_data = []
    self_center_value = 0
    if held_seconds > 0 and _int(hold.get("uid")) == uid:
        center_rank = 1
        self_center_value = center_score
        occ_rows = config().get("occupation_ranks") or []
        reward = _int(occ_rows[0].get("rewards")) if occ_rows else 100000
        _add_tag(fw, wz, TAG_CENTER, reward)
        center_rank_data = [{"uid": uid, "value": center_score,
                             "score_info": _type_value_payload(wz)}]
    # 3) final score / rank among real participants
    total_value = _total_banked(wz)
    main_rank = 1 if total_value > 0 else 0
    expert_info = _expert_info_payload(data)
    rank_cells = []
    if main_rank > 0:
        cell = {"uid": uid, "value": total_value,
                "score_info": _type_value_payload(wz)}
        if expert_info:
            cell["expert_info"] = expert_info
        rank_cells = [cell]
    center_cells = []
    if center_rank > 0:
        cc = {"uid": uid, "value": self_center_value,
              "score_info": _type_value_payload(wz)}
        if expert_info:
            cc["expert_info"] = expert_info
        center_cells = [cc]
    type_value = _type_value_payload(wz)
    result = {
        "rank": main_rank, "self_value": total_value,
        "rank_data": rank_cells, "state": STATE_OVER,
        "center_rank_data": center_cells,
        "self_center_rank": center_rank, "self_center_value": self_center_value,
        "self_type_value": type_value,
    }
    if expert_info:
        result["self_expert_info"] = expert_info
    # 4) mails: rank reward, unclaimed gather task rewards, Kathy threshold
    day = _server_day(data, t)
    rank_row = _rank_row_for_day(day, main_rank) if main_rank > 0 else None
    if rank_row:
        rewards = _pairs_to_rewards(rank_row.get("rewards") or [])
        mail = _add_mail_locked(
            st, fw, data, t, "Frostfire Mine Rank Rewards",
            "Frostfire Mine battlefield rank %d reward (Orichalcum %d)." % (main_rank, total_value),
            rewards, second_type=122)
        if mail:
            st.audit("frostfire_war_rank_reward_mail", category="event", before={},
                     after={"mail": mail["id"], "rank": main_rank, "day": day,
                            "rewards": mail["rewards"]})
    # Gathering mission rewards stay claimable from the event panel until the
    # event day ends (client task progress uses _data.score = settlement total);
    # _reset_day_locked mails any still unclaimed completed missions.
    th, expert_rewards = _kathy_threshold_rewards(data, total_value)
    if expert_rewards:
        mail = _add_mail_locked(
            st, fw, data, t, "Kathy's Frostfire Mine Bonus",
            "Extra rewards from Kathy for obtaining %d Orichalcum." % total_value,
            expert_rewards, second_type=373)
        if mail:
            st.audit("frostfire_war_expert_reward_mail", category="event", before={},
                     after={"mail": mail["id"], "threshold": th,
                            "rewards": mail["rewards"]})
    # 5) history + result
    fw["battle_no"] = _int(fw.get("battle_no")) + 1
    hist = fw.setdefault("history", [])
    hist.append({
        "enter_ts": _int(wz.get("enter_ts")), "warzone_no": _int(fw.get("battle_no")),
        "rank": main_rank, "self_value": total_value,
        "rank_data": [{"uid": uid, "value": total_value}] if main_rank > 0 else [],
        "type_value": type_value, "center_rank": center_rank,
        "center_value": self_center_value, "ts": t,
    })
    if len(hist) > MAX_HISTORY:
        del hist[: len(hist) - MAX_HISTORY]
    fw["score"] = total_value
    wz["settled"] = True
    wz["in_warzone"] = False
    wz["result"] = result
    fw["last_result"] = result
    if notify_result:
        _add_event(fw, "notify_frostfire_war_warzone_result", result)
    st.audit("frostfire_war_settle", category="event", before={},
             after={"rank": main_rank, "self_value": total_value,
                    "center_rank": center_rank, "center_value": self_center_value,
                    "history": _int(fw.get("battle_no"))},
             detail={"type_value": type_value, "warzone_day": day,
                     "mail_count": sum(1 for _m in (data.get("mail") or {}).get("mails") or [])})
    return result


def _fw_state(fw: dict, now: int) -> int:
    idx = _int(fw.get("sign_up_index"))
    if idx <= 0:
        return STATE_NONE
    if _int(fw.get("rejected_index")) == idx:
        return STATE_REJECTED
    slot = _slot(_int(fw.get("day_start")), idx)
    if not slot:
        return STATE_NONE
    wz = _warzone(fw)
    if wz and not wz.get("settled"):
        if _int(wz.get("start")) <= int(now) < _int(wz.get("end")):
            return STATE_FIGHT if (fw.get("entered") or wz.get("in_warzone")) else STATE_REGISTERED
    if int(now) >= _int(slot["end_ts"]):
        return STATE_OVER
    if wz and wz.get("settled"):
        return STATE_OVER
    return STATE_REGISTERED


def _mail_unclaimed_tasks_locked(st, fw: dict, data: dict, now: int) -> dict | None:
    """Mail completed but unclaimed gathering mission rewards at event end."""
    score = _int(fw.get("score"))
    gotten = fw.get("gotten") if isinstance(fw.get("gotten"), dict) else {}
    pairs: list[list[int]] = []
    for task in (config().get("gather_tasks") or []):
        idx = _int(task.get("idx"))
        if score >= _int(task.get("progress")) and not gotten.get(str(idx)):
            pairs.extend([[_int(p[0]), _int(p[1])] for p in (task.get("rewards") or [])
                          if isinstance(p, (list, tuple)) and len(p) >= 2])
            gotten[str(idx)] = True
    rewards = _pairs_to_rewards(pairs)
    if not rewards:
        return None
    fw["gotten"] = gotten
    mail = _add_mail_locked(
        st, fw, data, now, "Frostfire Mine Gathering Rewards",
        "Unclaimed gathering mission rewards from Frostfire Mine.",
        rewards, second_type=123)
    if mail:
        st.audit("frostfire_war_gather_reward_mail", category="event", before={},
                 after={"mail": mail["id"], "rewards": mail["rewards"], "score": score})
    return mail


def _reset_day_locked(st, fw: dict, data: dict, day_start: int, now: int) -> None:
    old = _int(fw.get("day_start"))
    # Event end: completed-but-unclaimed gathering mission rewards are mailed
    # before daily XP/tasks/score reset.
    _mail_unclaimed_tasks_locked(st, fw, data, now)
    fw["day_start"] = int(day_start)
    fw["serial_no"] = int(day_start // 86400)
    fw["event_day"] = _is_event_day(data, now)
    fw["sign_up_index"] = 0
    fw["sign_up_ts"] = 0
    fw["entered"] = False
    fw["enter_ts"] = 0
    fw["rejected_index"] = 0
    fw["score"] = 0
    fw["gotten"] = {}
    fw["skill_point"] = 0
    fw["skill_slots"] = {}
    fw["skill1_learn_ts"] = 0
    fw["hero_injured"] = {}
    fw["warzone"] = None
    fw["last_result"] = None
    st.audit("frostfire_war_day_reset", category="event",
             before={"day_start": old}, after={"day_start": int(day_start),
                                               "event_day": bool(fw["event_day"])},
             detail={"reset": ["sign_up", "entered", "score", "gotten", "skill_point",
                               "skill_slots", "hero_injured", "warzone"]})
    if fw.get("event_day") and (_furnace_lv(data) >= _stove_lv()
                                or event_force.enabled(data)):
        _add_event(fw, "notify_frostfire_war_player_init",
                   _player_init_payload(fw, data, now))


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        data = st.data
        day_start = now - (now % 86400)
        fw = data.get("frostfire_war")
        if not isinstance(fw, dict):
            fw = _new_fw(data, now)
            data["frostfire_war"] = fw
            changed = True
            st.audit("frostfire_war_state_init", category="event", before={},
                     after={"day_start": day_start, "event_day": bool(fw["event_day"])})
            if fw.get("event_day") and (_furnace_lv(data) >= _stove_lv()
                                        or event_force.enabled(data)):
                _add_event(fw, "notify_frostfire_war_player_init",
                           _player_init_payload(fw, data, now))
        else:
            if _ensure_fw_shape(fw, data, now):
                changed = True
            if _int(fw.get("day_start")) != day_start:
                # settle yesterday's battle at its own end first (no live result push),
                # then reset the daily state (XP, skills, tasks, signup).
                wz = _warzone(fw)
                if wz and not wz.get("settled"):
                    _advance_locked(st, fw, wz, data, _int(wz.get("end")),
                                    notify_result=False)
                _reset_day_locked(st, fw, data, day_start, now)
                changed = True
        wz = _warzone(fw)
        if wz and not wz.get("settled"):
            if _tick_free_reloc_locked(fw, wz, now):
                changed = True
            if _advance_locked(st, fw, wz, data, now, notify_result=True):
                changed = True
        if changed:
            st.save()
    return changed


# ---------------------------------------------------------------------------
# payloads: player init / enter / world march detail
# ---------------------------------------------------------------------------


def _formation_prefabs_payload(fw: dict) -> list[dict]:
    prefabs = fw.get("formation_prefabs") or {}
    n = len((config().get("system") or {}).get("formation_unlock") or []) or 12
    out = []
    for i in range(1, n + 1):
        row = prefabs.get(str(i))
        if isinstance(row, dict) and (row.get("hero_id") or row.get("soldier")):
            out.append({"id": i, "prefab": _prefab_payload(row)})
        else:
            out.append({"id": i, "prefab": {"hero_id": [], "soldier": [],
                                            "formation_name": "", "formation_rate": []}})
    return out


def _prefab_payload(row: dict) -> dict:
    heroes = _parse_pair_list(row.get("hero_id"))
    soldiers = _parse_pair_list(row.get("soldier"))
    rate = _parse_pair_list(row.get("formation_rate"))
    return {
        "hero_id": [{"k": k, "v": v} for k, v in heroes],
        "soldier": [{"k": k, "v": v} for k, v in soldiers],
        "formation_name": str(row.get("formation_name") or ""),
        "formation_rate": [{"k": k, "v": v} for k, v in rate],
    }


def _skill_slots_payload(slots: dict) -> list[dict]:
    out = []
    for slot_s, val in sorted((slots or {}).items(), key=lambda kv: _int(kv[0])):
        if not isinstance(val, dict) or _int(val.get("id")) <= 0:
            continue
        out.append({"slot": _int(slot_s),
                    "value": {"id": _int(val.get("id")), "time": _int(val.get("time"))}})
    return out


def _player_init_payload(fw: dict, data: dict, now: int) -> dict:
    day_start = int(now) - (int(now) % 86400)
    idx = _int(fw.get("sign_up_index"))
    slot = _slot(_int(fw.get("day_start")), idx) if idx > 0 else None
    act = {
        "id": 2417001, "start_ts": day_start, "end_ts": day_start + 86400,
        "serial_no": _int(fw.get("serial_no")),
        "sign_up_index": idx, "sign_up_ts": _int(fw.get("sign_up_ts")),
        "entered": bool(fw.get("entered")),
    }
    gotten = [{"idx": i, "tag": bool((fw.get("gotten") or {}).get(str(i)))}
              for i in range(1, len(config().get("gather_tasks") or []) + 1)]
    return {
        "state": _fw_state(fw, now),
        "act_info": act,
        "formation_prefab": _formation_prefabs_payload(fw),
        "score": _int(fw.get("score")),
        "gotten": gotten,
        "chat_room_id": 0,
    }


def _move_city_free_payload(fw: dict, wz: dict, now: int, t: int | None = None) -> dict:
    t = _int(now) if t is None else _int(t)
    cf = _cfgc()
    maxc = max(1, _int(cf.get("relocation_free_max_count"), 1))
    init_cd = _int(cf.get("relocation_initial_cd"), 240)
    free_cd = _int(cf.get("relocation_free_cd"), 360)
    nxt = _int(wz.get("free_next_ts"))
    # While waiting for the next free relocation count == 0; when no timer is
    # pending the full free allowance is available.
    if nxt > t:
        return {"count": 0, "next_calc_ts": nxt, "move_num": _int(wz.get("move_num"))}
    return {"count": maxc, "next_calc_ts": 0, "move_num": _int(wz.get("move_num"))}


def _tick_free_reloc_locked(fw: dict, wz: dict, now: int) -> bool:
    """Release a pending free relocation when its cooldown expires."""
    nxt = _int(wz.get("free_next_ts"))
    if nxt > 0 and now >= nxt:
        wz["free_next_ts"] = 0
        wz["move_num"] = 0
        _add_event(fw, "notify_frostfire_war_move_city_free",
                   {"count": max(1, _int(_cfgc().get("relocation_free_max_count"), 1)),
                    "next_calc_ts": 0})
        return True
    return False


def _enter_response_locked(fw: dict, wz: dict, data: dict, now: int) -> dict:
    wz["furnace_lv"] = max(1, _furnace_lv(data))
    uid = _int(wz.get("uid"))
    _cleanup_injured(fw, wz, now)
    marches = []
    for m in sorted((wz.get("marches") or {}).values(), key=lambda x: _int(x.get("id"))):
        if isinstance(m, dict):
            marches.append(_march_payload(wz, m))
    forms = []
    for m in sorted((wz.get("marches") or {}).values(), key=lambda x: _int(x.get("id"))):
        if isinstance(m, dict) and _int(m.get("formation_id")) > 0:
            forms.append(_formation_copy(m.get("formation")))
    injured = [{"k": _int(k), "v": _int(v)} for k, v in
               sorted((fw.get("hero_injured") or {}).items(), key=lambda kv: _int(kv[0]))
               if _int(v) > int(now)]
    scores = [{"tag": t, "count": _int((wz.get("score") or {}).get(str(t)))}
              for t in SCORE_TAGS if _int((wz.get("score") or {}).get(str(t))) > 0]
    return {
        "code": 0,
        "city_point": _pt(wz["city_point"]["x"], wz["city_point"]["y"]),
        "starttime": _int(wz.get("start")), "endtime": _int(wz.get("end")),
        "move_city_free": _move_city_free_payload(fw, wz, now),
        "chat_room_id": 0,
        "state": STATE_FIGHT,
        "marchs": marches,
        "player_num": 1,
        "hero_injured": injured,
        "formation_map": forms,
        "skill_point": _int(fw.get("skill_point")),
        "skill_slots": _skill_slots_payload(fw.get("skill_slots")),
        "score": scores,
    }


def _world_march_detail_payload(wz: dict, data: dict, m: dict, now: int) -> dict:
    form = _formation_copy(m.get("formation"))
    hero_map = []
    heroes = data.get("heroes") or {}
    for h in form.get("hero_id") or []:
        hid = _int(h.get("v"))
        hd = heroes.get(str(hid)) if isinstance(heroes, dict) else None
        if not isinstance(hd, dict):
            continue
        hero_map.append({"pos": _int(h.get("k")),
                         "hero": {"id": hid, "lev": _int(hd.get("lev"), 1),
                                  "star": _int(hd.get("star")), "skills": [],
                                  "elv": _int(hd.get("elv")), "training_lev": 0}})
    soldier_map = [{"id": _int(s.get("id")), "star": 0,
                    "count": _int(s.get("count")) + _int(s.get("minor_wound"))}
                   for s in form.get("soldier") or []]
    return {
        "owner": _int(wz.get("uid")), "id": _int(m.get("id")),
        "hero_map": hero_map, "soldier_map": soldier_map,
        "state": _int(m.get("state")), "endtime": _int(m.get("endtime")),
        "starttime": _int(m.get("starttime")), "nickName": _nick(data),
        "abbr": _abbr(data), "aid": _aid(data), "persons_max": 1,
        "power": _int(m.get("power")),
        "troop_limit": _troop_capacity(data, {"skill_slots": {}}),
        "mass_soldier_max_num": 0,
    }


def _situation_list(wz: dict) -> list[dict]:
    out = []
    for m in sorted((wz.get("marches") or {}).values(), key=lambda x: _int(x.get("id"))):
        if isinstance(m, dict):
            out.append(_situation_payload(wz, m))
    return out


def _flush_free_reloc(fw: dict, wz: dict, now: int) -> None:
    _tick_free_reloc_locked(fw, wz, now)


# ---------------------------------------------------------------------------
# warzone setup / access helpers
# ---------------------------------------------------------------------------


def _new_warzone_locked(st, fw: dict, data: dict, idx: int, slot: dict, now: int) -> dict:
    cf = _cfgc()
    prep = _int(cf.get("battle_prepare_time"), 180)
    spawn = ((config().get("system") or {}).get("city_spawn") or [200, 200])
    init_cd = _int(cf.get("relocation_initial_cd"), 240)
    wz = {
        "uid": _int(data.get("uid") or features.MOCK_UID),
        "aid": _aid(data),
        "slot_index": _int(idx),
        "start": _int(slot["match_ts"]), "end": _int(slot["end_ts"]),
        "apply_start": _int(slot["apply_ts"]),
        "action_start": _int(slot["match_ts"]) + prep,
        "city_point": _pt(_int(spawn[0]), _int(spawn[1])),
        "free_next_ts": _int(slot["match_ts"]) + init_cd,
        "move_num": 0,
        "entered": False, "in_warzone": False, "enter_ts": 0,
        "next_march_id": 1, "next_burst_i": 0, "next_obj_id": 1,
        "marches": {}, "veins": {}, "monsters": {}, "bursts": {}, "drops": {},
        "burst_spots": [], "burst_schedule": [],
        "score": _empty_score(),
        "skill_point": _int(fw.get("skill_point")),
        "skill_slots": copy.deepcopy(fw.get("skill_slots") or {}),
        "skill_learn_ts": {},
        "hero_injured": {k: _int(v) for k, v in (fw.get("hero_injured") or {}).items()
                         if _int(v) > _int(now)},
        "gotten": dict(fw.get("gotten") or {}),
        "center_hold": {"uid": 0, "seconds": 0},
        "skill_cd": {"occ_success": 0, "occ_fail": 0},
        "settled": False, "result": None,
        "furnace_lv": max(1, _furnace_lv(data)),
    }
    if _int(fw.get("skill1_learn_ts")) > 0:
        wz["skill_learn_ts"]["1"] = _int(fw.get("skill1_learn_ts"))
    if _int(wz["free_next_ts"]) <= _int(now):
        wz["free_next_ts"] = 0
    _build_map(wz, data, now)
    _wz_shape(wz, data, now)
    fw["warzone"] = wz
    st.audit("frostfire_war_warzone_init", category="event", before={},
             after={"slot": _int(idx), "start": _int(wz["start"]), "end": _int(wz["end"])},
             detail={"veins": len(wz["veins"]), "monsters": len(wz["monsters"]),
                     "bursts": len(wz["burst_schedule"]), "city": wz["city_point"],
                     "center": [wz["center"]["x"], wz["center"]["y"]]})
    return wz


def _active_wz_locked(fw: dict, need_in: bool = True) -> dict | None:
    wz = _warzone(fw)
    if not wz or wz.get("settled"):
        return None
    if need_in and not wz.get("in_warzone"):
        return None
    return wz


def _warzone_phase_locked(wz: dict, now: int) -> str:
    t = _int(now)
    if t < _int(wz.get("start")):
        return "before"
    if t < _int(wz.get("action_start")):
        return "preparing"
    if t < _int(wz.get("end")):
        return "battle"
    return "ended"


def _march_time_error_locked(wz: dict, now: int) -> int:
    t = _int(now)
    if t < _int(wz.get("start")) or t >= _int(wz.get("end")):
        return _err("err_frostfire_war_not_fight", 10715)
    if t <= _int(wz.get("action_start")):
        return _err("err_frostfire_war_battle_preparing", 10718)
    return 0


def _object_at_locked(wz: dict, key: str, typ: int | None = None):
    """Return (kind, obj, point, type_id) for a map coordinate."""
    if typ in (None, TYPE_VEIN) and key in (wz.get("veins") or {}):
        v = wz["veins"][key]
        return "vein", v, v["point"], TYPE_VEIN
    if typ in (None, TYPE_BURST) and key in (wz.get("bursts") or {}):
        b = wz["bursts"][key]
        return "burst", b, b["point"], TYPE_BURST
    if typ in (None, TYPE_CENTER):
        c = wz.get("center") or {}
        if key == _key(c.get("x"), c.get("y")):
            return "center", c, _pt(c["x"], c["y"]), TYPE_CENTER
    if typ in (None, TYPE_MONSTER) and key in (wz.get("monsters") or {}):
        m = wz["monsters"][key]
        return "monster", m, m["point"], TYPE_MONSTER
    if typ in (None, TYPE_DROP) and key in (wz.get("drops") or {}):
        d = wz["drops"][key]
        return "drop", d, d["point"], TYPE_DROP
    c = wz.get("city_point") or {}
    if typ in (None, TYPE_CITY) and key == _key(c.get("x"), c.get("y")):
        return "city", c, c, TYPE_CITY
    return None


def _obj_payload_for(kind: str, obj: dict, wz: dict, data: dict) -> dict:
    if kind == "vein":
        return _vein_payload(obj)
    if kind == "burst":
        return _burst_payload(obj)
    if kind == "center":
        return _center_payload(obj)
    if kind == "monster":
        return _monster_payload(obj)
    if kind == "drop":
        return _drop_payload(obj)
    return _city_payload(data, wz)


def _attach_expression(payload: dict, expr) -> dict:
    if isinstance(expr, dict) and _int(expr.get("expression_id")) > 0:
        payload["map_expression"] = {
            "expression_id": _int(expr.get("expression_id")),
            "expression_time": _int(expr.get("expression_time")),
        }
    return payload


def _city_spot_free_locked(wz: dict, x: int, y: int) -> bool:
    mw, mh = _map_dims()
    cw, ch = _obj_size(TYPE_CITY)
    cur = wz.get("city_point") or {}
    if x == _int(cur.get("x")) and y == _int(cur.get("y")):
        return False
    if x < 1 or y < 1 or x + cw > mw - 1 or y + ch > mh - 1:
        return False
    r = _rect_for(x, y, cw, ch)
    if _rect_forbidden(r):
        return False
    blocked = []
    c = wz.get("center") or {}
    cs = _obj_size(TYPE_CENTER)
    blocked.append(_rect_for(c.get("x", 0), c.get("y", 0), cs[0], cs[1]))
    vs = _obj_size(TYPE_VEIN)
    for v in (wz.get("veins") or {}).values():
        blocked.append(_rect_for(v["point"]["x"], v["point"]["y"], vs[0], vs[1]))
    ms = _obj_size(TYPE_MONSTER)
    for m in (wz.get("monsters") or {}).values():
        blocked.append(_rect_for(m["point"]["x"], m["point"]["y"], ms[0], ms[1]))
    bs = _obj_size(TYPE_BURST)
    for b in (wz.get("bursts") or {}).values():
        blocked.append(_rect_for(b["point"]["x"], b["point"]["y"], bs[0], bs[1]))
    ss = _obj_size(TYPE_DROP)
    for d in (wz.get("drops") or {}).values():
        blocked.append(_rect_for(d["point"]["x"], d["point"]["y"], ss[0], ss[1]))
    # reserve future Outburst spawn areas so the city never sits under one
    for sp in (wz.get("burst_spots") or []):
        blocked.append(_rect_for(sp["x"], sp["y"], bs[0], bs[1]))
    for br in blocked:
        if _rect_overlap(r, br):
            return False
    return True


# ---------------------------------------------------------------------------
# request handlers
# ---------------------------------------------------------------------------


def _h_apply(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    idx = _int((req or {}).get("index"))
    if not _is_event_day(data, now):
        return ok(code=_err("err_frostfire_war_time_expired", 10725))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        # One Frostfire Mine battle per day: once a warzone was created for a
        # slot (active or settled) or the account entered a battle, later
        # slots cannot be signed up for (err_frostfire_war_warzone_entered).
        if _warzone(fw) is not None or fw.get("entered"):
            return ok(code=_err("err_frostfire_war_warzone_entered", 10724))
        if _time_apply_index(_int(fw["day_start"]), now) <= 0:
            return ok(code=_err("err_frostfire_war_time_expired", 10725))
        slot = _slot(_int(fw["day_start"]), idx)
        if not slot:
            st.audit("frostfire_war_apply", category="event", before={},
                     after={"code": _err("err_frostfire_war_time_index_not_exist", 10721)},
                     detail={"index": idx}, result="reject")
            return ok(code=_err("err_frostfire_war_time_index_not_exist", 10721))
        if now >= _int(slot["end_ts"]):
            return ok(code=_err("err_frostfire_war_time_expired", 10725))
        # Registration for a slot locks when its 10-minute application window
        # opens (slot.apply_ts = match_ts - match_offset_time).
        if now >= _int(slot["apply_ts"]) or idx < _time_apply_index(_int(fw["day_start"]), now):
            return ok(code=_err("err_frostfire_war_sign_up_locked", 10723))
        if _furnace_lv(data) < _stove_lv() and not event_force.enabled(data):
            return ok(code=_err("err_frostfire_war_stove_lv_limit", 10727))
        before = {"sign_up_index": _int(fw.get("sign_up_index")),
                  "sign_up_ts": _int(fw.get("sign_up_ts"))}
        fw["sign_up_index"] = idx
        fw["sign_up_ts"] = int(now)
        fw["rejected_index"] = 0
        st.save()
        st.audit("frostfire_war_apply", category="event", before=before,
                 after={"sign_up_index": idx, "sign_up_ts": int(now)},
                 detail={"match_ts": _int(slot["match_ts"]), "apply_ts": _int(slot["apply_ts"]),
                         "end_ts": _int(slot["end_ts"]),
                         "changed": _int(before["sign_up_index"]) not in (0, idx)})
    return ok(code=0)


def _h_enter_warzone(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    if not _is_event_day(data, now):
        return ok(code=_err("err_frostfire_war_not_sign_up", 10720))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        idx = _int(fw.get("sign_up_index"))
        slot = _slot(_int(fw["day_start"]), idx) if idx > 0 else None
        if not slot:
            return ok(code=_err("err_frostfire_war_not_sign_up", 10720))
        if _furnace_lv(data) < _stove_lv() and not event_force.enabled(data):
            return ok(code=_err("err_frostfire_war_stove_lv_limit", 10727))
        if _int(fw.get("rejected_index")) == idx:
            return ok(code=_err("err_frostfire_war_enter_match_fail", 10716))
        if now < _int(slot["match_ts"]):
            return ok(code=_err("err_frostfire_war_enter_illegal_time", 10717))
        wz = _warzone(fw)
        if wz and wz.get("settled"):
            return ok(code=_err("err_frostfire_war_time_expired", 10725))
        if now >= _int(slot["end_ts"]):
            if not wz:
                fw["rejected_index"] = idx
                st.save()
                st.audit("frostfire_war_enter_rejected", category="event", before={},
                         after={"sign_up_index": idx, "code": 10716},
                         detail={"reason": "missed_slot"}, result="reject")
                return ok(code=_err("err_frostfire_war_enter_match_fail", 10716))
            return ok(code=_err("err_frostfire_war_time_expired", 10725))
        first_enter = False
        if not wz:
            if _int(slot["match_ts"]) > int(now) or int(now) >= _int(slot["end_ts"]):
                return ok(code=_err("err_frostfire_war_enter_illegal_time", 10717))
            wz = _new_warzone_locked(st, fw, data, idx, slot, now)
            first_enter = True
        elif _int(wz.get("slot_index")) != idx:
            return ok(code=_err("err_frostfire_war_no_zone_id", 10714))
        if not wz.get("entered"):
            wz["entered"] = True
            wz["enter_ts"] = int(now)
            first_enter = True
        wz["in_warzone"] = True
        wz["furnace_lv"] = max(1, _furnace_lv(data))
        fw["entered"] = True
        if _int(fw.get("enter_ts")) <= 0:
            fw["enter_ts"] = int(now)
        fw["hero_injured"] = {k: _int(v) for k, v in (wz.get("hero_injured") or {}).items()
                              if _int(v) > now}
        _cleanup_injured(fw, wz, now)
        resp = _enter_response_locked(fw, wz, data, now)
        _add_event(fw, "notify_frostfire_situation_info",
                   {"situation_info": _situation_list(wz), "is_end": True, "is_start": True})
        _add_event(fw, "notify_frostfire_war_player_num", {"player_num": 1})
        st.save()
        st.audit("frostfire_war_enter_warzone", category="event",
                 before={"entered": not first_enter},
                 after={"entered": True, "state": STATE_FIGHT,
                        "stage": _warzone_phase_locked(wz, now)},
                 detail={"slot": idx, "start": _int(wz["start"]), "end": _int(wz["end"]),
                         "first_enter": first_enter, "marches": len(wz.get("marches") or {})})
        return resp


def _h_map_info(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    session = _int((req or {}).get("session"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        datalist = _map_objects(wz, data, now)
        marches = []
        for m in sorted((wz.get("marches") or {}).values(), key=lambda x: _int(x.get("id"))):
            if isinstance(m, dict):
                marches.append(_march_payload(wz, m))
        _add_event(fw, "notify_frostfire_war_mapobjs",
                   {"session": session, "datalist": datalist, "end_flag": True})
        _add_event(fw, "notify_frostfire_war_marchs",
                   {"session": session, "datalist": marches, "end_flag": True,
                    "dellist": []})
        st.save()
        st.audit("frostfire_war_map_info", category="event", before={},
                 after={"session": session}, detail={"objects": len(datalist),
                                                     "marches": len(marches)})
    return ok(code=0)


def _h_del_watch(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
    return ok(code=0)


def _h_exit_warzone(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_exit_warzone_fail", 10713))
        wz["in_warzone"] = False
        st.save()
        st.audit("frostfire_war_exit_warzone", category="event",
                 before={"in_warzone": True}, after={"in_warzone": False},
                 detail={"slot": _int(wz.get("slot_index"))})
    return ok(code=0, state=0)


def _h_move_city(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    p = req.get("point") or {}
    x, y = _int(p.get("x"), -1), _int(p.get("y"), -1)
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        terr = _march_time_error_locked(wz, now)
        if terr:
            return ok(code=terr)
        if not _city_spot_free_locked(wz, x, y):
            return ok(code=3503)
        cf = _cfgc()
        free = _move_city_free_payload(fw, wz, now)
        old_city = dict(wz["city_point"])
        used_free = False
        cost = 0
        move_num = _int(wz.get("move_num"))
        if _int(free.get("count")) > 0:
            used_free = True
            wz["free_next_ts"] = int(now) + _int(cf.get("relocation_free_cd"), 360)
            wz["move_num"] = 0
            move_num = 0
        else:
            max_paid = _int(cf.get("relocation_max_num"), 5)
            costs = [_int(v) for v in (cf.get("move_cost_item") or [1, 2, 3, 4, 5])]
            if move_num >= max_paid:
                return ok(code=_err("err_frostfire_war_move_city_num_limit", 10711))
            cost = costs[min(move_num, len(costs) - 1)] if costs else 1
            if st.item_count(MOVE_CITY_ITEM) < cost:
                return ok(code=51)
            st.add_item(MOVE_CITY_ITEM, -cost)
            move_num += 1
            wz["move_num"] = move_num
        old_point = _pt(old_city["x"], old_city["y"])
        wz["city_point"] = _pt(x, y)
        # old city marker must be removed from the client's coordinate keyed map
        _ev_obj_del(fw, old_point, TYPE_CITY)
        _ev_obj_add(fw, _city_payload(data, wz))
        if used_free:
            _add_event(fw, "notify_frostfire_war_move_city_free",
                       {"count": 0, "next_calc_ts": _int(wz["free_next_ts"])})
        # a marching-away hero's destination follows the city for future returns
        st.save()
        st.audit("frostfire_war_move_city", category="event",
                 before={"point": old_point, "move_num": _int(free.get("move_num"))},
                 after={"point": _pt(x, y), "move_num": move_num},
                 detail={"free": used_free, "item_cost": cost,
                         "item_left": st.item_count(MOVE_CITY_ITEM),
                         "free_next_ts": _int(wz.get("free_next_ts"))})
    return ok(code=0, point=_pt(x, y), move_num=move_num)


def _h_march(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    mtype = _int(req.get("type"))
    ep = req.get("endpoint") or {}
    px, py = _int(ep.get("x"), -1), _int(ep.get("y"), -1)
    key = _key(px, py)
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        terr = _march_time_error_locked(wz, now)
        if terr:
            return ok(code=terr)
        if mtype not in (MT_PICKUP, MT_MONSTER, MT_COLLECT, MT_CENTER, MT_BURST):
            return ok(code=_err("err_frostfire_war_map_target_type_error", 11002))
        target_point = None
        target_type = 0
        target_id = 0
        target_obj = None
        target_kind = ""
        if mtype == MT_PICKUP:
            d = (wz.get("drops") or {}).get(key)
            if not isinstance(d, dict) or d.get("expired") or now >= _int(d.get("expire_ts")):
                return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
            target_obj, target_point, target_type, target_kind = d, d["point"], TYPE_DROP, "drop"
        elif mtype == MT_MONSTER:
            mon = (wz.get("monsters") or {}).get(key)
            if not isinstance(mon, dict) or not mon.get("alive", True):
                return ok(code=_err("err_frostfire_war_map_target_not_ready", 11004)
                          if isinstance(mon, dict) else _err("err_frostfire_war_map_target_not_exist", 11001))
            target_obj, target_point, target_type, target_kind = mon, mon["point"], TYPE_MONSTER, "monster"
            target_id = _int(mon.get("id"))
            extra = req.get("extra") or {}
            mid_x = _int(extra.get("monsterid"))
            if mid_x and mid_x != target_id:
                return ok(code=_err("err_frostfire_war_map_target_type_error", 11002))
        elif mtype == MT_COLLECT:
            v = (wz.get("veins") or {}).get(key)
            if not isinstance(v, dict):
                return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
            if _int(v.get("uid")) not in (0, _int(wz.get("uid"))) or (
                    _int(v.get("march_id")) > 0 and _int(v.get("march_id")) != _int(wz.get("uid"))):
                return ok(code=3503)
            if _int(v.get("uid")) == _int(wz.get("uid")) and _int(v.get("march_id")) > 0:
                return ok(code=3503)
            target_obj, target_point, target_type, target_kind = v, v["point"], TYPE_VEIN, "vein"
            target_id = _int(v.get("id"))
        elif mtype == MT_BURST:
            b = (wz.get("bursts") or {}).get(key)
            if not isinstance(b, dict) or _int(b.get("count")) <= 0 or now >= _int(b.get("expire_ts")):
                return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
            if now < _int(b.get("spawn_ts")):
                return ok(code=_err("err_frostfire_war_map_target_not_ready", 11004))
            if _int(b.get("uid")) > 0:
                return ok(code=3503)
            target_obj, target_point, target_type, target_kind = b, b["point"], TYPE_BURST, "burst"
            target_id = 1300004
        elif mtype == MT_CENTER:
            c = wz.get("center") or {}
            if key != _key(c.get("x"), c.get("y")):
                return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
            if now < _int(wz.get("start")) + _int(_cfgc().get("box_unlock_time"), 1380):
                return ok(code=_err("err_frostfire_war_map_target_not_ready", 11004))
            if _int(c.get("uid")) not in (0, _int(wz.get("uid"))):
                return ok(code=3503)
            if _int(c.get("uid")) == _int(wz.get("uid")) and _int(c.get("march_id")) > 0:
                return ok(code=3503)
            target_obj, target_point, target_type, target_kind = c, _pt(c["x"], c["y"]), TYPE_CENTER, "center"
            target_id = 1
        lim = _march_limit_error(wz, mtype)
        if lim:
            return ok(code=lim)
        form = _formation_empty(0)
        fid = 0
        if mtype != MT_PICKUP:
            form, ferr = _validate_formation_locked(data, fw, wz, req.get("formation"), now,
                                                    need_troops=True)
            if ferr:
                return ok(code=ferr)
            fid = _int(form["id"])
        power = _formation_power(data, fw, wz, {"formation": form}, now) if mtype != MT_PICKUP else 0
        city = wz.get("city_point") or _pt(200, 200)
        travel = _travel_time(fw, city, target_point, mtype, now)
        mid = _int(wz.get("next_march_id"), 1)
        wz["next_march_id"] = mid + 1
        collect = {}
        if mtype == MT_COLLECT:
            collect = {"resource_id": target_id, "monster_dead": bool(target_obj.get("monster_dead")),
                       "collect_speed": 0, "sit_begin_time": 0}
        elif mtype == MT_BURST:
            collect = {"resource_id": 1300004, "monster_dead": True,
                       "collect_speed": 0, "sit_begin_time": 0}
        m = {
            "id": mid, "type": mtype, "state": MARCH_MOVING,
            "origin_point": _pt(city["x"], city["y"]),
            "target_point": _pt(target_point["x"], target_point["y"]),
            "target_key": key, "target_kind": target_kind,
            "target_type": target_type, "target_id": _int(target_id),
            "starttime": int(now), "endtime": int(now) + int(travel),
            "travel_sec": int(travel),
            "formation": form, "formation_id": fid, "power": int(power),
            "collect": collect, "collect_total": 0, "deplete_ts": 0,
            "battletime": 0, "battleresult": 0, "map_expression": None,
            "origin_power": int(power),
        }
        wz.setdefault("marches", {})[str(mid)] = m
        _ev_march_add(fw, wz, m)
        if fid > 0:
            _ev_formation(fw, fid, form)
        st.save()
        st.audit("frostfire_war_march_start", category="event", before={},
                 after={"march": mid, "type": mtype, "target": _pt(target_point["x"], target_point["y"]),
                        "endtime": _int(m["endtime"]), "formation": fid},
                 detail={"target_kind": target_kind, "target_id": _int(target_id),
                         "travel": int(travel), "power": int(power),
                         "target_type": target_type})
        resp = ok(code=0, march_info=_march_payload(wz, m))
    return resp


def _march_ctx_locked(st, data: dict, now: int, need_in: bool = True):
    fw = data.get("frostfire_war")
    if not isinstance(fw, dict):
        return None, None
    wz = _active_wz_locked(fw, need_in=need_in)
    return fw, wz


def _h_march_recall(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    mid = _int((req or {}).get("id"))
    with st.lock:
        ensure_state(st, now)
        fw, wz = _march_ctx_locked(st, data, now, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        m = _find_self_march(wz, mid)
        if not m:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        state = _int(m.get("state"))
        if state == MARCH_RETURNING:
            return ok(code=3503)
        if state == MARCH_WORKING:
            mtype = _int(m.get("type"))
            accrued_before = _working_accrued(m, now)
            if mtype == MT_CENTER:
                c = wz.get("center") or {}
                if _int(c.get("uid")) == _int(wz.get("uid")) and _int(c.get("march_id")) == mid \
                        and _int(c.get("begin_time")) > 0:
                    held = max(0, _int(now) - _int(c.get("begin_time")))
                    hold = wz.setdefault("center_hold", {"uid": 0, "seconds": 0})
                    hold["uid"] = _int(wz.get("uid"))
                    hold["seconds"] = _int(hold.get("seconds")) + held
                    c["uid"] = 0
                    c["march_id"] = 0
                    c["begin_time"] = 0
                    c["abbr"] = ""
                    c["nick_name"] = ""
                    c["stand_time"] = 0
                    c["recover_ts"] = 0
                    _ev_obj_update(fw, _center_payload(c))
            else:
                _release_target_locked(fw, wz, m, now, "recall")
                # bank accrued gather and send the squad home
                if mtype in (MT_COLLECT, MT_BURST):
                    # _release_target_locked kept collect_total and reset extra; bank
                    # the amount accrued up to the recall moment.
                    acc = min(_int(m.get("collect_total")), accrued_before)
                    if acc > 0:
                        _add_tag(fw, wz, TAG_COLLECT, acc)
                    m["collect_banked"] = _int(m.get("collect_banked")) + acc
                    m["collect_total"] = 0
            _start_return_locked(fw, wz, m, now)
            _ev_march_self_update(fw, wz, m)
            st.audit("frostfire_war_march_recall", category="event", before={"state": state},
                     after={"march": mid, "state": MARCH_RETURNING,
                            "endtime": _int(m.get("endtime"))},
                     detail={"was_working": True, "banked": int(accrued_before)})
        else:
            # recalling an outbound march turns it around from its current progress
            elapsed = max(0, min(_int(now) - _int(m.get("starttime")),
                                 max(0, _int(m.get("endtime")) - _int(m.get("starttime")))))
            back = max(2, elapsed)
            _start_return_locked(fw, wz, m, now, return_sec=back)
            _ev_march_self_update(fw, wz, m)
            st.audit("frostfire_war_march_recall", category="event", before={"state": state},
                     after={"march": mid, "state": MARCH_RETURNING,
                            "endtime": _int(m.get("endtime"))},
                     detail={"was_working": False, "elapsed": elapsed})
        st.save()
    return ok(code=0)


def _h_march_off_work(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    mid = _int((req or {}).get("id"))
    with st.lock:
        ensure_state(st, now)
        fw, wz = _march_ctx_locked(st, data, now, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        m = _find_self_march(wz, mid)
        if not m or _int(m.get("state")) != MARCH_WORKING:
            return ok(code=3503)
        mtype = _int(m.get("type"))
        accrued_before = _working_accrued(m, now)
        key = m.get("target_key")
        if mtype in (MT_COLLECT, MT_BURST):
            _finish_collect_locked(st, fw, wz, data, m, now, depleted=False)
        elif mtype == MT_CENTER:
            c = wz.get("center") or {}
            if _int(c.get("uid")) == _int(wz.get("uid")) and _int(c.get("march_id")) == mid \
                    and _int(c.get("begin_time")) > 0:
                held = max(0, _int(now) - _int(c.get("begin_time")))
                hold = wz.setdefault("center_hold", {"uid": 0, "seconds": 0})
                hold["uid"] = _int(wz.get("uid"))
                hold["seconds"] = _int(hold.get("seconds")) + held
                c["uid"] = 0
                c["march_id"] = 0
                c["begin_time"] = 0
                c["abbr"] = ""
                c["nick_name"] = ""
                c["stand_time"] = 0
                c["recover_ts"] = 0
                _ev_obj_update(fw, _center_payload(c))
            _start_return_locked(fw, wz, m, now)
            _ev_march_self_update(fw, wz, m)
        else:
            _start_return_locked(fw, wz, m, now)
            _ev_march_self_update(fw, wz, m)
        st.save()
        st.audit("frostfire_war_march_off_work", category="event",
                 before={"state": MARCH_WORKING},
                 after={"march": mid, "state": MARCH_RETURNING,
                        "endtime": _int(m.get("endtime"))},
                 detail={"type": mtype, "accrued": int(accrued_before), "target": key})
    return ok(code=0)


def _h_march_speedup(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    mid = _int(req.get("id"))
    itemid = _int(req.get("itemid"))
    use_diamond = bool(req.get("use_diamond"))
    with st.lock:
        ensure_state(st, now)
        fw, wz = _march_ctx_locked(st, data, now, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        m = _find_self_march(wz, mid)
        if not m or _int(m.get("state")) not in (MARCH_MOVING, MARCH_RETURNING):
            return ok(code=3503)
        end = _int(m.get("endtime"))
        if end <= int(now):
            return ok(code=0, endtime=end)
        new_end = end
        detail = {}
        if use_diamond:
            # estimated fallback: 5 diamonds per started minute of travel
            remain = end - int(now)
            cost = max(1, int(math.ceil(remain / 60.0)) * 5)
            if not st.spend(101, cost):
                return ok(code=51)
            st.note_resource_reason(101, "frostfire_war_march_speedup")
            new_end = int(now)
            detail = {"use_diamond": True, "diamond_cost": cost}
        else:
            items = config().get("speedup_items") or {}
            row = items.get(str(itemid))
            if not isinstance(row, dict) or _int(row.get("seconds")) <= 0:
                return ok(code=51)
            if st.item_count(itemid) < 1:
                return ok(code=51)
            st.add_item(itemid, -1)
            secs = _int(row.get("seconds"))
            new_end = max(int(now), end - secs)
            detail = {"item": itemid, "seconds": secs}
        m["endtime"] = int(new_end)
        arrival_end = int(new_end)
        if new_end <= int(now):
            # arrival is due immediately: let the event loop resolve it
            _advance_locked(st, fw, wz, data, int(now), notify_result=True)
        else:
            _ev_march_self_update(fw, wz, m)
        st.save()
        st.audit("frostfire_war_march_speedup", category="event",
                 before={"march": mid, "endtime": end},
                 after={"march": mid, "endtime": arrival_end},
                 detail=detail)
    return ok(code=0, endtime=arrival_end)


def _h_score_rank(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        uid = _uid(data)
        wz = _warzone(fw)
        if wz and not wz.get("settled"):
            total = _self_value_now(fw, wz, data, now)
        else:
            total = _int(fw.get("score"))
        rank = 1 if total > 0 else 0
        rows = [{"uid": uid, "value": total}] if rank > 0 else []
        return ok(code=0, rank=rank, self_value=total, rank_data=rows)


def _h_self_score_rank(srv, conn, name, req) -> dict:
    r = _h_score_rank(srv, conn, name, req)
    return ok(code=r.get("code", 0), rank=r.get("rank", 0),
              self_value=r.get("self_value", 0))


def _center_standings_locked(fw: dict, wz: dict | None, data: dict, now: int) -> tuple[int, int, dict, list]:
    """Return (self_rank, self_score, on_chair, rank_rows) for the Smelter."""
    uid = _uid(data)
    empty_chair: dict = {}
    if isinstance(wz, dict) and not wz.get("settled"):
        c = wz.get("center") or {}
        held = 0
        if _int(c.get("uid")) == uid and _int(c.get("begin_time")) > 0:
            held += max(0, min(int(now), _int(wz.get("end"))) - _int(c.get("begin_time")))
        hold = wz.get("center_hold") or {}
        if _int(hold.get("uid")) == uid:
            held += max(0, _int(hold.get("seconds")))
        score = held * 1000
        chair = ({"uid": _int(c.get("uid")), "begin_time": _int(c.get("begin_time"))}
                 if _int(c.get("uid")) > 0 and _int(c.get("begin_time")) > 0 else {})
        if score > 0:
            rows = [{"uid": uid, "score": score, "rank": 1}]
            return 1, score, chair, rows
        return 0, 0, chair, []
    # settled or no active battle: last result exposes the center standings
    res = (wz or {}).get("result") if isinstance(wz, dict) else None
    if not isinstance(res, dict):
        res = fw.get("last_result") if isinstance(fw.get("last_result"), dict) else {}
    rows = []
    for i, cell in enumerate(res.get("center_rank_data") or [], 1):
        rows.append({"uid": _int(cell.get("uid")), "score": _int(cell.get("value")), "rank": i})
    self_row = next((r for r in rows if _int(r["uid"]) == uid), None)
    if not self_row:
        return 0, 0, empty_chair, rows
    return _int(self_row["rank"]), _int(self_row["score"]), empty_chair, rows


def _h_center_rank(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        uid = _uid(data)
        wz = _warzone(fw)
        if wz and not wz.get("settled"):
            _advance_locked(st, fw, wz, data, now, notify_result=True)
        wz = _warzone(fw)
        rank, score, chair, rows = _center_standings_locked(fw, wz, data, now)
        return ok(code=0, rank=rows, on_chair=chair,
                  self={"uid": uid, "score": _int(score), "rank": _int(rank)})


def _h_resource_info(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    p = (req or {}).get("point") or {}
    key = _key(p.get("x"), p.get("y"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=False)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        hit = _object_at_locked(wz, key, None)
        if not hit:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        kind, obj, _pt_, typ = hit
        uid = _int(wz.get("uid"))
        if kind == "vein":
            rid = _int(obj.get("id"))
            rc = _resource(rid) or {}
            base_speed = max(1, _int(rc.get("speed"), 1))
            m = _find_self_march(wz, obj.get("march_id"))
            if isinstance(m, dict) and _int(m.get("state")) == MARCH_WORKING \
                    and _int(obj.get("uid")) == uid:
                col = m.get("collect") or {}
                spd = max(1, _int(col.get("collect_speed"), base_speed))
                begin = _int(col.get("sit_begin_time"))
                total = _int(m.get("collect_total"))
                used = _working_accrued(m, now)
                remain = max(0, total - used)
                finish = begin + int(math.ceil(total / float(spd))) if total > 0 else 0
                return ok(code=0, res_count=remain, collect_begin_time=begin,
                          collect_speed=spd, collect_finish_time=finish,
                          collect_speed_add=0)
            eff = _collect_speed(fw, wz, data, rid, now)
            return ok(code=0, res_count=_int(obj.get("count")),
                      collect_begin_time=0, collect_speed=eff,
                      collect_finish_time=0, collect_speed_add=0)
        if kind == "burst":
            rid = 1300004
            rc = _resource(rid) or {}
            base_speed = max(1, _int(rc.get("speed"), 200))
            if now < _int(obj.get("spawn_ts")):
                return ok(code=_err("err_frostfire_war_map_target_not_ready", 11004))
            m = _find_self_march(wz, obj.get("march_id"))
            if isinstance(m, dict) and _int(m.get("state")) == MARCH_WORKING \
                    and _int(obj.get("uid")) == uid:
                col = m.get("collect") or {}
                spd = max(1, _int(col.get("collect_speed"), base_speed))
                begin = _int(col.get("sit_begin_time"))
                total = _int(m.get("collect_total"))
                used = _working_accrued(m, now)
                remain = max(0, total - used)
                finish = begin + int(math.ceil(total / float(spd))) if total > 0 else 0
                return ok(code=0, res_count=remain, collect_begin_time=begin,
                          collect_speed=spd, collect_finish_time=finish,
                          collect_speed_add=0)
            eff = _collect_speed(fw, wz, data, rid, now)
            return ok(code=0, res_count=_int(obj.get("count")),
                      collect_begin_time=0, collect_speed=eff,
                      collect_finish_time=0, collect_speed_add=0)
        return ok(code=_err("err_frostfire_war_map_target_type_error", 11002))


def _h_search_monster(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=False)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        c = wz.get("city_point") or _pt(200, 200)
        best = None
        for mon in (wz.get("monsters") or {}).values():
            if not isinstance(mon, dict) or not mon.get("alive", True):
                continue
            p = mon["point"]
            d = (p["x"] - c["x"]) ** 2 + (p["y"] - c["y"]) ** 2
            key = (d, p["y"], p["x"])
            if best is None or key < best[0]:
                best = (key, mon)
        if not best:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        mon = best[1]
        st.audit("frostfire_war_search_monster", category="event", before={},
                 after={"point": _pt(mon["point"]["x"], mon["point"]["y"])},
                 detail={"monster": _int(mon.get("id"))})
        return ok(code=0, point=_pt(mon["point"]["x"], mon["point"]["y"]))


def _h_march_detail_situation(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    owner = _int(req.get("owner"))
    mid = _int(req.get("id"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=False)
        if not wz or owner != _int(wz.get("uid")):
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        m = _find_self_march(wz, mid)
        if not m:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        return ok(code=0, detail=_world_march_detail_payload(wz, data, m, now), buff_map=[])


def _h_player_record(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        hist = list(fw.get("history") or [])
        rows = []
        for h in reversed(hist):
            if not isinstance(h, dict):
                continue
            rows.append({
                "enter_ts": _int(h.get("enter_ts")),
                "warzone_no": _int(h.get("warzone_no")),
                "rank": _int(h.get("rank")),
                "self_value": _int(h.get("self_value")),
                "rank_data": [{"uid": _int(r.get("uid")), "value": _int(r.get("value"))}
                              for r in (h.get("rank_data") or []) if isinstance(r, dict)],
            })
        return ok(code=0, records=rows)


def _h_get_collect_reward(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    idx = _int((req or {}).get("idx"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        tasks = config().get("gather_tasks") or []
        task = next((t for t in tasks if _int(t.get("idx")) == idx), None)
        if not task:
            return ok(code=_err("err_frostfire_war_collect_reward_index_error", 10747))
        if (fw.get("gotten") or {}).get(str(idx)):
            return ok(code=_err("err_frostfire_war_collect_reward_had_gotten", 10746))
        score = _int(fw.get("score"))
        progress = _int(task.get("progress"))
        if score < progress:
            return ok(code=_err("err_frostfire_war_score_not_enough", 10748))
        _grant_pairs_locked(st, fw, task.get("rewards") or [], "frostfire_war_gather_task")
        fw.setdefault("gotten", {})[str(idx)] = True
        wz = _warzone(fw)
        if isinstance(wz, dict):
            wz.setdefault("gotten", {})[str(idx)] = True
        st.save()
        st.audit("frostfire_war_gather_claim", category="event", before={"gotten": False},
                 after={"idx": idx, "gotten": True, "score": score},
                 detail={"progress": progress, "rewards": task.get("rewards") or []})
    return ok(code=0)


def _h_set_prefab(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    raw = ((req or {}).get("prefab") or {})
    pid = _int(raw.get("id"))
    pref = raw.get("prefab") if isinstance(raw.get("prefab"), dict) else {}
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        n = len((config().get("system") or {}).get("formation_unlock") or []) or 12
        if pid < 1 or pid > n:
            return ok(code=3503)
        heroes = _parse_pair_list(pref.get("hero_id"))
        soldiers = _parse_pair_list(pref.get("soldier"))
        rates = _parse_pair_list(pref.get("formation_rate"))
        if any(hid <= 0 or not isinstance((data.get("heroes") or {}).get(str(hid)), dict)
               for _pos, hid in heroes if hid != 0):
            return ok(code=3503)
        if any(sid <= 0 or cnt <= 0 or not _soldier_id_valid(sid) for sid, cnt in soldiers):
            return ok(code=3503)
        row = {
            "hero_id": [[_int(k), _int(v)] for k, v in heroes if _int(v) >= 0],
            "soldier": [[_int(k), _int(v)] for k, v in soldiers if _int(v) > 0],
            "formation_name": str(pref.get("formation_name") or ""),
            "formation_rate": [[_int(k), _int(v)] for k, v in rates],
        }
        fw.setdefault("formation_prefabs", {})[str(pid)] = row
        st.save()
        st.audit("frostfire_war_set_prefab", category="event", before={},
                 after={"prefab": pid, "heroes": len(row["hero_id"]),
                        "soldiers": len(row["soldier"])})
    return ok(code=0)


def _h_learn_skill(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    sid = _int((req or {}).get("skillid"))
    if not _is_event_day(data, now):
        return ok(code=_err("err_frostfire_war_time_expired", 10725))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        sk = _skill(sid)
        if not sk:
            return ok(code=3503)
        slot = _int(sk.get("slot"))
        need = _skill_slot_need(slot)
        slots = fw.setdefault("skill_slots", {})
        if _int(fw.get("skill_point")) < need:
            return ok(code=_err("err_frostfire_war_slot_locked", 10741))
        if isinstance(slots.get(str(slot)), dict) and _int(slots[str(slot)].get("id")) > 0:
            return ok(code=_err("err_frostfire_war_slot_exist_skill", 10742))
        slots[str(slot)] = {"id": sid, "time": 0}
        if sid == 1:
            fw["skill1_learn_ts"] = int(now)
        wz = _warzone(fw)
        if isinstance(wz, dict) and not wz.get("settled"):
            wz.setdefault("skill_slots", {})[str(slot)] = {"id": sid, "time": 0}
            wz.setdefault("skill_learn_ts", {})
            if sid == 1:
                wz["skill_learn_ts"]["1"] = int(now)
        st.save()
        st.audit("frostfire_war_learn_skill", category="event",
                 before={"slot": slot, "skill": 0},
                 after={"slot": slot, "skill": sid},
                 detail={"need": need, "skill_point": _int(fw.get("skill_point")),
                         "effects": sk.get("effects") or []})
        return ok(code=0, skill={"id": sid, "time": 0}, slot=slot)


def _use_skill_update_collectors(st, fw: dict, wz: dict, data: dict, now: int) -> None:
    """Skill 10 (+gather speed) was just activated: re-base working marches."""
    for m in (wz.get("marches") or {}).values():
        if not isinstance(m, dict) or _int(m.get("state")) != MARCH_WORKING:
            continue
        if _int(m.get("type")) not in (MT_COLLECT, MT_BURST):
            continue
        old_speed = _int((m.get("collect") or {}).get("collect_speed"))
        old_begin = _int((m.get("collect") or {}).get("sit_begin_time"))
        total = _int(m.get("collect_total"))
        if old_speed <= 0 or old_begin <= 0 or total <= 0:
            continue
        accrued = min(total, max(0, int(now) - old_begin) * old_speed)
        rid = _int((m.get("collect") or {}).get("resource_id"))
        new_speed = _collect_speed(fw, wz, data, rid, now)
        if new_speed <= old_speed:
            continue
        new_begin = int(now) - int(accrued // max(1, new_speed))
        m["collect"]["collect_speed"] = new_speed
        m["collect"]["sit_begin_time"] = new_begin
        m["deplete_ts"] = new_begin + int(math.ceil(total / float(max(1, new_speed))))
        _ev_march_self_update(fw, wz, m)


def _h_use_skill(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    slot = _int((req or {}).get("slot"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _warzone(fw)
        if not wz or wz.get("settled"):
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        if not wz.get("in_warzone"):
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        t = _int(now)
        if t < _int(wz.get("start")) or t >= _int(wz.get("end")):
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        if t <= _int(wz.get("action_start")):
            return ok(code=_err("err_frostfire_war_battle_preparing", 10718))
        if slot != 5:
            return ok(code=_err("err_frostfire_war_skill_can_not_use", 10743))
        sv = (fw.get("skill_slots") or {}).get("5")
        sid = _int(sv.get("id")) if isinstance(sv, dict) else 0
        if sid not in (9, 10):
            return ok(code=_err("err_frostfire_war_slot_not_exist_skill", 10744))
        old = _int(sv.get("time")) if isinstance(sv, dict) else 0
        sk = _skill(sid) or {}
        eff = sk.get("effects") or []
        cd = _int(eff[2], 300) if len(eff) > 2 else 300
        if old > 0 and t < old + cd:
            return ok(code=_err("err_frostfire_war_skill_cd", 10745))
        val = {"id": sid, "time": int(now)}
        fw.setdefault("skill_slots", {})["5"] = dict(val)
        wz.setdefault("skill_slots", {})["5"] = dict(val)
        if sid == 10:
            _use_skill_update_collectors(st, fw, wz, data, now)
        st.save()
        st.audit("frostfire_war_use_skill", category="event",
                 before={"slot": 5, "skill": sid, "time": old},
                 after={"slot": 5, "skill": sid, "time": int(now)},
                 detail={"cooldown": cd, "effects": eff})
        return ok(code=0, skill=val)


def _h_building_send_map_expression(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    p = req.get("point") or {}
    eid = _int(req.get("expression_id"))
    key = _key(p.get("x"), p.get("y"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        if eid <= 0:
            return ok(code=3503)
        hit = _object_at_locked(wz, key, None)
        if not hit:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        kind, obj, _point, typ = hit
        expr = {"expression_id": int(eid), "expression_time": int(now)}
        if kind == "city":
            wz["city_expression"] = expr
        else:
            obj["map_expression"] = expr
        payload = _obj_payload_for(kind, obj, wz, data)
        _attach_expression(payload, expr)
        _ev_obj_update(fw, payload)
        st.save()
        st.audit("frostfire_war_building_expression", category="event", before={},
                 after={"point": _pt(p["x"], p["y"]), "type": typ, "expression": eid})
    return ok(code=0, send_time=int(now))


def _h_march_send_map_expression(srv, conn, name, req) -> dict:
    st = srv.state
    data = st.data
    now = _now()
    req = req or {}
    mid = _int(req.get("id"))
    eid = _int(req.get("expression_id"))
    with st.lock:
        ensure_state(st, now)
        fw = data["frostfire_war"]
        wz = _active_wz_locked(fw, need_in=True)
        if not wz:
            return ok(code=_err("err_frostfire_war_not_fight", 10715))
        if eid <= 0:
            return ok(code=3503)
        m = _find_self_march(wz, mid)
        if not m:
            return ok(code=_err("err_frostfire_war_map_target_not_exist", 11001))
        m["map_expression"] = {"expression_id": int(eid), "expression_time": int(now)}
        _ev_march_self_update(fw, wz, m)
        st.save()
        st.audit("frostfire_war_march_expression", category="event", before={},
                 after={"march": mid, "expression": eid})
    return ok(code=0, send_time=int(now))


# ---------------------------------------------------------------------------
# init pushes / flush / tick / dispatch
# ---------------------------------------------------------------------------


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """notify_frostfire_war_player_init on event days for natural accounts
    with Furnace >= 16 (stove_lv); fresh Furnace-1 accounts keep the baseline."""
    data = state.data if hasattr(state, "data") else state
    if not isinstance(data, dict) or not _natural(data):
        return []
    if _furnace_lv(data) < _stove_lv() and not event_force.enabled(data):
        return []
    now = _now() if now is None else int(now)
    if not _is_event_day(data, now):
        # still settle/roll any old warzone so rewards are mailed on time
        if hasattr(state, "lock") and isinstance(data.get("frostfire_war"), dict):
            try:
                ensure_state(state, now)
            except Exception as e:  # noqa: BLE001
                print("[frostfire_war init] ensure failed: %r" % (e,), flush=True)
        return []
    if hasattr(state, "lock"):
        try:
            ensure_state(state, now)
        except Exception as e:  # noqa: BLE001
            print("[frostfire_war init] ensure failed: %r" % (e,), flush=True)
            return []
    fw = data.get("frostfire_war")
    if not isinstance(fw, dict):
        return []
    # the init push below is the fresh payload; drop any duplicate queued event
    fw["events"] = [ev for ev in (fw.get("events") or [])
                    if not (isinstance(ev, dict) and ev.get("name") == "notify_frostfire_war_player_init")]
    payload = _player_init_payload(fw, data, now)
    return [("notify_frostfire_war_player_init", payload)]


def flush_events(srv, conn, st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        fw = st.data.get("frostfire_war")
        if not isinstance(fw, dict):
            return False
        events = fw.get("events")
        if not isinstance(events, list) or not events:
            return False
        fw["events"] = []
        # push the day/score/skill snapshots before unlocking; payloads were
        # fully built when the events were queued.
        st.save()
    sent = False
    for ev in events:
        if not isinstance(ev, dict) or not ev.get("name"):
            continue
        push(srv, conn, str(ev["name"]), ev.get("data") or {})
        sent = True
    return sent


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    now = _now() if now is None else int(now)
    if not _natural(data):
        return False
    fw = data.get("frostfire_war")
    if _furnace_lv(data) < _stove_lv() and not isinstance(fw, dict) \
            and not event_force.enabled(data):
        return False
    if not isinstance(fw, dict) and not _is_event_day(data, now):
        return False
    try:
        ensure_state(st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[frostfire_war tick] ensure failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False
    try:
        return flush_events(srv, conn, st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[frostfire_war tick] flush failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False


def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    if name in CHEAT_NAMES:
        return ok(code=0)
    return ok(code=3503)


def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    if name in CHEAT_NAMES:
        return ok(code=3503)
    if _furnace_lv(data) < _stove_lv() and not event_force.enabled(data):
        return ok(code=_err("err_frostfire_war_stove_lv_limit", 10727))
    try:
        if name == "req_frostfire_war_apply":
            res = _h_apply(srv, conn, name, req)
        elif name == "req_frostfire_war_enter_warzone":
            res = _h_enter_warzone(srv, conn, name, req)
        elif name == "req_frostfire_war_map_info":
            res = _h_map_info(srv, conn, name, req)
        elif name == "req_frostfire_war_del_watch":
            res = _h_del_watch(srv, conn, name, req)
        elif name == "req_frostfire_war_move_city":
            res = _h_move_city(srv, conn, name, req)
        elif name == "req_frostfire_war_march":
            res = _h_march(srv, conn, name, req)
        elif name == "req_frostfire_war_exit_warzone":
            res = _h_exit_warzone(srv, conn, name, req)
        elif name == "req_frostfire_war_player_record":
            res = _h_player_record(srv, conn, name, req)
        elif name == "req_frostfire_war_march_recall":
            res = _h_march_recall(srv, conn, name, req)
        elif name == "req_frostfire_war_march_speedup":
            res = _h_march_speedup(srv, conn, name, req)
        elif name == "req_frostfire_war_march_off_work":
            res = _h_march_off_work(srv, conn, name, req)
        elif name == "req_frostfire_war_score_rank":
            res = _h_score_rank(srv, conn, name, req)
        elif name == "req_frostfire_war_set_prefab":
            res = _h_set_prefab(srv, conn, name, req)
        elif name == "req_frostfire_war_learn_skill":
            res = _h_learn_skill(srv, conn, name, req)
        elif name == "req_frostfire_war_use_skill":
            res = _h_use_skill(srv, conn, name, req)
        elif name == "req_frostfire_war_center_rank":
            res = _h_center_rank(srv, conn, name, req)
        elif name == "req_frostfire_war_resource_info":
            res = _h_resource_info(srv, conn, name, req)
        elif name == "req_frostfire_war_search_monster":
            res = _h_search_monster(srv, conn, name, req)
        elif name == "req_frostfire_war_march_detail_4_player_situation":
            res = _h_march_detail_situation(srv, conn, name, req)
        elif name == "req_frostfire_war_get_collect_reward":
            res = _h_get_collect_reward(srv, conn, name, req)
        elif name == "req_frostfire_war_building_send_map_expression":
            res = _h_building_send_map_expression(srv, conn, name, req)
        elif name == "req_frostfire_war_march_send_map_expression":
            res = _h_march_send_map_expression(srv, conn, name, req)
        elif name == "req_frostfire_war_self_score_rank":
            res = _h_self_score_rank(srv, conn, name, req)
        else:
            res = ok(code=3503)
    finally:
        try:
            flush_events(srv, conn, st, now)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[frostfire_war flush] failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass
    return res


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in (REQ_NAMES + CHEAT_NAMES):
    if _n in features.HANDLERS or _n in _ORIG or _n.startswith("req_frostfire_war_") \
            or _n in CHEAT_NAMES:
        features.HANDLERS[_n] = _make_handler(_n)
