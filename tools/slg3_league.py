"""SLG 3 League / 3-Team Champion (activity 2980001, type 2980).

Config: tools/slg3_league_config.json (gen_slg3_league_config.py) from the
client v1.35.46 slg_3_league_* tables:
  * activity_prefab[2980001] duration [86400, 172800, 86400, 86400, 126000,
    133200] = 8-day cycle (preview 1d, sign-up 2d, qualifiers 1d, knockout 1d,
    finals 35h, display 37h).
  * slg_3_league_config[1]: level_require 30 (Furnace), qualifiers_start
    43200, qualifiers_coolown 3600, qualifiers_max_round 10,
    qualifiers_defeat_times 3, qualifiers_battle_points [0.0015, 0.001,
    500000], battle_settlement_waiting_time 900, pre_war_deadline 60,
    eliminations_timeline [36000, 57600, 79200], finals_timeline [39600,
    82800, 126000], declaration_cd 300, hero_soldier_num 100000,
    like_num 3, like_reward [100003, 1], bet_item 700101, bet_mininum 1,
    bet_max 200, bet_limit 5, bet_interval 300, bet_close_waiting_time 46800,
    eliminations_bet_odds 2, finals_bet_odds 2, loss_return_rate 100 and
    the 10340..10393 mail template ids.
  * slg_3_league_match_plan: 63 matches. Stage 4 knockout: 8 groups x 7
    bracket matches (ids 1..56); stage 5 finals: group 1 ids 57..63.
    Match ids 10001..10010 are qualifier rounds 1..10 (id % 100 = round).
  * slg_3_league_pq_reward (10 rounds), rank_reward (7 rows, season
    1..9999), server_reward (5 rows), honor (2), process (7 nodes),
    war_group (26 groups, show_reward [302685, 7134, 7135]).
  * slg_3_league_task_group (2 server-day bands: day 0..224 and 225+),
    slg_3_league_task (70 tasks = 2 groups x 5 chains x 7 tiers; task types
    105 login days, 120 alliance donate count, 137 meat(102) gathered,
    160 Polar Terrors defeated, 133 speedup minutes).
  * 24 request endpoints + 7 cheat endpoints + 6 notify schemas.

Schedule (estimated anchor): 8-day cycle anchored at the server open UTC
midnight (data.created - created % 86400). Qualifier round r starts at
cycle_start + 259200 + 43200 + 3600*(r-1); knockout round r at
cycle_start + 345600 + eliminations_timeline[r-1]; finals round r at
cycle_start + 432000 + finals_timeline[r-1] (round 3 starts at the display
stage boundary). Matches settle battle_settlement_waiting_time (900 s) after
the round start. Formation edits are locked in [round_start - pre_war_deadline,
round_start + settlement_wait].

Single real account policy (no rival Chiefs / fake players are invented):
  * Furnace < 30 natural accounts get no login pushes/state (Furnace-1
    baseline preserved); requests return 3503 (apply returns 40946).
  * The local player applies during SignUp (stage 2) and can save 3
    formations (3 heroes + 3 soldier types; capacity = world_march
    default_troop_limit 500 + hero_soldier_num 100000 = 100500, client counts
    are proportionally scaled to this server capacity).
  * Each qualifier round the local player is the only side in its match
    (bye); at settlement the walkover is a win, awarding qualifier points
    min(500000, floor(power * 0.0015)) and a victory reward slot claimable
    through req_slg_3_league_get_all_qua_win_reward (config victory_reward,
    once per won round). With no valid saved formation the round is a
    forfeit loss: fail_num + 1, the round's pq_reward mail_defeat_reward is
    mailed, and at 3 losses out_stage = 3.
  * After qualifiers the applied player advances as rank 1 (seed 1, group 1
    in knockout; position 1 in finals) and plays the real bracket match plan
    [1, 5, 7] then [57, 61, 63] against absent sides = walkovers. Round 3 of
    the finals settles 15 min into the display stage, produces champion
    rank 1 and pushes notify_slg_3_league_champion_update. Empty formation at
    a knockout/finals round = forfeit (out_stage 4 or 5).
  * The 3v3 relay battle engine (`_simulate_game`) is used whenever a match
    has two real non-empty sides (e.g. in tests or future multi-account
    play): up to 5 rounds, loser formation eliminated, winner keeps reduced
    soldiers; qualifiers are a single game, knockout/finals best-of-3
    (win_his up to 3). It produces battle_result_overview and battle_report
    binaries for get_battle_result_overview / get_battle_report /
    share_report_detail. Each relay round report is the full engine-derived
    battle_report (battle_stats.build_report_payload from the engine units /
    kill_events of that round): overview counts/kills/casualties + result_data
    atk (blue) / def (red) battle_side built from the pre-round formation
    snapshots (hero_list id/star/lv/training_lv, soldier details with real
    soldier ids/counts/kills/casualties, playerinfo uid = blue_uid/red_uid,
    member id = formation id, battletype 7, randomseed = relay seed). The
    snapshots store no gear/skills/experts (the engine relay builds sides from
    hero id/lv/star/training_lv + soldier counts only), so report
    hero_equipment/arr_skill_lv/expert_list stay empty; casualty split
    (35/35/30) and stat-based loss_power are estimated. Solo bye matches have
    no battle reports (40961 / 40960) as expected by the client bye path.
  * Guess (bet) and champion like endpoints implement the complete config
    rules (bet_item 700101 stake, min 1 / max 200 per match, 5 matches,
    300 s cancel cooldown, odds 2, win mail second_type 341 / loss 342;
    like_limit 3 per user, like_reward 100003 x1, cannot like self 40976).
    In a single-account world there are no third-party matches to bet on and
    the local champion cannot like itself, so those panels stay empty by the
    real rules; no fake bettors or champions are created.

Persistence: data["slg3_league"] (cycle state, formations, matches,
battle reports, tasks, bets, events, history) in SQLite + JSON via GameState;
every mutation is audited, resource changes go to resource_ledger. Login
pushes: notify_slg_3_league_init (+ notify_slg_3_league_info_init while the
task window is open). Legacy (non-natural) states delegate to the previous
handlers.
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
WORLD_KID = int(getattr(live_state, "WORLD_KID", 1))
GID = 1
MAX_EVENTS = 160

STAGE_PREVIEW = 1
STAGE_SIGNUP = 2
STAGE_QUALIFIERS = 3
STAGE_KNOCKOUT = 4
STAGE_FINALS = 5
STAGE_DISPLAY = 6

QUAL_ROUNDS = 10
DECL_ROUNDS = 3
KO_MATCH_BY_ROUND = {1: 1, 2: 5, 3: 7}
FINAL_MATCH_BY_ROUND = {1: 57, 2: 61, 3: 63}

SIDE_BLUE = 1
SIDE_RED = 2

E_COND = 3503
E_ITEM = 51

REQ_NAMES = (
    "req_slg_3_league_apply",
    "req_slg_3_league_save_formation",
    "req_slg_3_league_set_manifesto",
    "req_slg_3_league_get_rank",
    "req_slg_3_league_get_match_info",
    "req_slg_3_league_schedule",
    "req_slg_3_league_check_manifesto",
    "req_slg_3_league_get_player_info",
    "req_slg_3_league_like",
    "req_slg_3_league_get_champion_info",
    "req_slg_3_league_get_match_result",
    "req_slg_3_league_get_battle_result_overview",
    "req_slg_3_league_get_battle_report",
    "req_slg_3_league_check_champion_manifesto",
    "req_slg_3_league_set_champion_manifesto",
    "req_slg_3_league_get_all_qua_win_reward",
    "req_slg_3_league_get_kids",
    "req_slg_3_league_share_report_detail",
    "req_slg_3_league_swap_formation",
    "req_slg_3_league_guess_add",
    "req_slg_3_league_guess_get_info",
    "req_slg_3_league_guess_get_history",
    "req_slg_3_league_get_task_reward",
    "req_slg_3_league_guess_cancel",
)
CHEAT_NAMES = (
    "req_cheat_slg_3_league_control_task",
    "req_cheat_slg_3_league_get_bye_account",
    "req_cheat_slg_3_league_start_activity",
    "req_cheat_send_slg_3_league_mail",
    "req_cheat_slg_3_league_apply",
    "req_cheat_slg_3_league_save_formation",
    "req_cheat_slg_3_league_battle",
)
_ORIG = {n: features.HANDLERS.get(n) for n in (REQ_NAMES + CHEAT_NAMES)}

BANNED_WORDS = ("fuck", "shit", "bitch", "nazi", "admin", "http://", "https://")


# ---------------------------------------------------------------------------
# config / small helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "slg3_league_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[slg3_league] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def _cfgc() -> dict:
    return config().get("config") or {}


def _sysc() -> dict:
    return config().get("system") or {}


def _err(name: str, default: int = E_COND) -> int:
    return _int((config().get("errors") or {}).get(name), default)


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if isinstance(v, str) and not v.strip():
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _natural(data) -> bool:
    return isinstance(data, dict) and bool(data.get("natural_start"))


def _uid(data) -> int:
    try:
        return int(data.get("uid") or MOCK_UID)
    except (TypeError, ValueError):
        return MOCK_UID


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _level_require() -> int:
    return max(1, _int(_cfgc().get("level_require"), 30))


def _anchor(data: dict, now: int) -> int:
    created = _int(data.get("created") or data.get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def _server_day(data: dict, now: int) -> int:
    anchor = _anchor(data, now)
    return max(1, (int(now) - anchor) // 86400 + 1)


def timeline(data: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    if event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        stage_ts = [int(start) + 1, int(end), int(end), int(end), int(end), int(end)]
        return {
            "anchor": int(start), "now": int(now), "cycle_sec": int(end) - int(start),
            "cycle_start": int(start), "cycle_end": int(end), "season": 1,
            "stage": STAGE_SIGNUP, "stage_start": stage_ts[0],
            "stage_end": stage_ts[1], "stage_ts": stage_ts,
        }
    meta = config().get("meta") or {}
    cycle_sec = max(1, _int(meta.get("cycle_seconds"), 691200))
    anchor = _anchor(data, now)
    if now < anchor:
        idx = 0
        cycle_start = anchor
    else:
        idx = (now - anchor) // cycle_sec
        cycle_start = anchor + idx * cycle_sec
    offsets = [int(x) for x in (meta.get("stage_end_offsets") or
                                [86400, 259200, 345600, 432000, 558000, 691200])]
    stage_ts = [cycle_start + x for x in offsets]
    stage = STAGE_DISPLAY
    for i, end in enumerate(stage_ts, 1):
        if now < end:
            stage = i
            break
    stage_start = cycle_start if stage == 1 else stage_ts[stage - 2]
    stage_end = stage_ts[stage - 1]
    return {
        "anchor": anchor, "now": now, "cycle_sec": cycle_sec,
        "cycle_start": cycle_start, "cycle_end": cycle_start + cycle_sec,
        "season": idx + 1, "stage": stage, "stage_start": stage_start,
        "stage_end": stage_end, "stage_ts": stage_ts,
    }


def _round_start(tl: dict, stage: int, rnd: int) -> int:
    c = tl["cycle_start"]
    cfg = _cfgc()
    if stage == STAGE_QUALIFIERS:
        return (c + 259200 + _int(cfg.get("qualifiers_start"), 43200)
                + _int(cfg.get("qualifiers_coolown"), 3600) * (rnd - 1))
    if stage == STAGE_KNOCKOUT:
        tl_arr = [int(x) for x in (cfg.get("eliminations_timeline") or [36000, 57600, 79200])]
        rnd = max(1, min(len(tl_arr), rnd))
        return c + 345600 + tl_arr[rnd - 1]
    if stage == STAGE_FINALS:
        tl_arr = [int(x) for x in (cfg.get("finals_timeline") or [39600, 82800, 126000])]
        rnd = max(1, min(len(tl_arr), rnd))
        return c + 432000 + tl_arr[rnd - 1]
    return c


def _settle_wait() -> int:
    return max(0, _int(_cfgc().get("battle_settlement_waiting_time"), 900))


def _formation_capacity() -> int:
    s = _sysc()
    return max(1, _int(s.get("default_troop_limit"), 500)
               + _int(s.get("hero_soldier_num"), 100000))


def _task_group_for(data: dict, now: int) -> int:
    day = _server_day(data, now)
    for row in config().get("task_groups") or []:
        cond = row.get("server_condition") or []
        if len(cond) >= 3 and _int(cond[0]) == 24:
            if _int(cond[1]) <= day <= _int(cond[2]):
                return _int(row.get("group_idx"), 1)
    groups = config().get("task_groups") or []
    return _int(groups[0].get("group_idx"), 1) if groups else 1


def _task_open(tl: dict) -> bool:
    return tl["stage"] >= STAGE_SIGNUP and tl["now"] < tl["cycle_end"]


def store_open(data: dict, now: int | None = None) -> bool:
    """Client Slg3LeagueStore_ActivityData: valid group + stage_ts[Prediction]
    (start of sign-up) <= now < stage_ts[Publish] (cycle end)."""
    if not _natural(data):
        return True  # legacy keeps the generic shop behaviour
    now = _now() if now is None else int(now)
    if _furnace_lv(data) < _level_require() and not event_force.enabled(data):
        return False
    tl = timeline(data, now)
    return tl["cycle_start"] + 86400 <= now < tl["cycle_end"]


# ---------------------------------------------------------------------------
# state shape / keys
# ---------------------------------------------------------------------------

def _new_state(tl: dict, data: dict) -> dict:
    now = tl["now"]
    return {
        "version": 1,
        "cycle_start": int(tl["cycle_start"]),
        "season": int(tl["season"]),
        "gid": GID,
        "applied": False,
        "apply_ts": 0,
        "reg_power": 0,
        "manifesto": "",
        "manifesto_ts": 0,
        "manifesto_ban_ts": 0,
        "formations": {},
        "formation_extra_skill": {},
        "score": 0,
        "wins": 0,
        "fail_num": 0,
        "out_stage": 0,
        "qua_result": None,
        "qual_rounds": {},
        "qual_done": False,
        "qualified": False,
        "ko_rounds": {},
        "ko_done": False,
        "in_finals": False,
        "final_rounds": {},
        "finals_done": False,
        "champion_uids": {},
        "champion_like": {},
        "champion_total_like": {},
        "champion_manifesto": "",
        "champion_manifesto_ts": 0,
        "champion_manifesto_ban_ts": 0,
        "champion_mail_sent": False,
        "task_group": _task_group_for(data, now),
        "task_announced": False,
        "tasks": {"progress": {}, "finishs": {}, "login_days": []},
        "bets": {},
        "participate_mail_sent": False,
        "ko1_mail_sent": False,
        "matches": {},
        "match_order": [],
        "match_winners": {},
        "events": [],
        "history": [],
        "last_event_season": int(tl["season"]),
    }


def _ensure_shape(fw: dict, data: dict, now: int) -> bool:
    changed = False
    defaults = {
        "version": 1, "gid": GID, "applied": False, "apply_ts": 0,
        "reg_power": 0, "manifesto": "", "manifesto_ts": 0,
        "manifesto_ban_ts": 0, "formations": {}, "formation_extra_skill": {},
        "score": 0, "wins": 0, "fail_num": 0, "out_stage": 0,
        "qua_result": None, "qual_rounds": {}, "qual_done": False,
        "qualified": False, "ko_rounds": {}, "ko_done": False,
        "in_finals": False, "final_rounds": {}, "finals_done": False,
        "champion_uids": {}, "champion_like": {}, "champion_total_like": {},
        "champion_manifesto": "", "champion_manifesto_ts": 0,
        "champion_manifesto_ban_ts": 0, "champion_mail_sent": False,
        "task_announced": False, "bets": {}, "participate_mail_sent": False,
        "ko1_mail_sent": False, "matches": {}, "match_order": [],
        "match_winners": {}, "events": [], "history": [],
    }
    for k, v in defaults.items():
        if k not in fw or fw.get(k) is None:
            fw[k] = copy.deepcopy(v)
            changed = True
    for k in ("formations", "formation_extra_skill", "qual_rounds", "ko_rounds",
              "final_rounds", "champion_uids", "champion_like",
              "champion_total_like", "bets", "matches", "match_winners"):
        if not isinstance(fw.get(k), dict):
            fw[k] = {}
            changed = True
    for k in ("match_order", "history"):
        if not isinstance(fw.get(k), list):
            fw[k] = []
            changed = True
    if not isinstance(fw.get("events"), list):
        fw["events"] = []
        changed = True
    tk = fw.get("tasks")
    if not isinstance(tk, dict):
        tk = {"progress": {}, "finishs": {}, "login_days": []}
        fw["tasks"] = tk
        changed = True
    for k, v in (("progress", {}), ("finishs", {}), ("login_days", [])):
        if not isinstance(tk.get(k), type(v)):
            tk[k] = copy.deepcopy(v)
            changed = True
    if not _int(fw.get("task_group")):
        fw["task_group"] = _task_group_for(data, now)
        changed = True
    return changed


def _add_event(fw: dict, name: str, data: dict) -> None:
    ev = fw.setdefault("events", [])
    ev.append({"name": str(name), "data": data})
    if len(ev) > MAX_EVENTS:
        del ev[: len(ev) - MAX_EVENTS]


# ---------------------------------------------------------------------------
# mail / rewards
# ---------------------------------------------------------------------------

def _mail_cover_no_param(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts")), "first_type": _int(m.get("type"), 1),
        "second_type": _int(m.get("second_type"), 0),
        "attach_statue": 1 if m.get("rewards") else 0,
        "deadline": _int(m.get("deadline")), "iscollect": 1 if m.get("collected") else 0,
        "attach_deadline": 0, "mailid_new": "",
    }


def _to_pairs(raw) -> list:
    if isinstance(raw, (list, tuple)) and raw and not isinstance(raw[0], (list, tuple, dict)):
        return [[_int(raw[i]), _int(raw[i + 1])] for i in range(0, len(raw) - 1, 2)]
    return list(raw or [])


def _pairs_to_rewards(pairs) -> list[dict]:
    totals: dict[int, int] = {}
    order: list[int] = []
    for p in _to_pairs(pairs):
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            iid, cnt = _int(p[0]), _int(p[1])
        elif isinstance(p, dict):
            iid, cnt = _int(p.get("id")), _int(p.get("count"))
        else:
            continue
        if iid <= 0 or cnt <= 0:
            continue
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    return [{"id": i, "count": totals[i]} for i in order]


def _add_mail_locked(st, fw: dict, data: dict, now: int, title: str, content: str,
                     rewards: list[dict] | None = None, second_type: int = 0,
                     allow_empty: bool = False) -> dict | None:
    rl = [dict(r) for r in (rewards or []) if _int(r.get("count")) > 0]
    if not rl and not allow_empty:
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
            "read": False, "collected": False, "rewards": rl, "deadline": 0}
    mb["mails"].append(mail)
    _add_event(fw, "notify_new_mail_syn",
               {"mail_cover_info": _mail_cover_no_param(mail)})
    return mail


def _grant_pairs_locked(st, fw: dict, pairs, reason: str):
    try:
        import experts as _exp
        out, res_add, bag_add = _exp._grant_pairs(st, _to_pairs(pairs), reason)
    except Exception:  # noqa: BLE001
        out, res_add, bag_add = [], [], []
    if res_add:
        _add_event(fw, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        _add_event(fw, "notify_backpack_update", {"type": "add", "data": bag_add})
    return out, res_add, bag_add


def _mail_pairs_locked(st, fw: dict, data: dict, now: int, title: str, content: str,
                       pairs, second_type: int, allow_empty: bool = False):
    rewards = _pairs_to_rewards(pairs)
    return _add_mail_locked(st, fw, data, now, title, content, rewards,
                            second_type=second_type, allow_empty=allow_empty)


# ---------------------------------------------------------------------------
# formations
# ---------------------------------------------------------------------------

def _norm_pairs(raw) -> tuple[list[list[int]], bool]:
    items: list[tuple[int, int]] = []
    dup = False
    seen = set()
    if isinstance(raw, dict):
        for k, val in raw.items():
            if isinstance(val, dict):
                kk = _int(val.get("k", k), -999)
                vv = _int(val.get("v"), 0)
            elif isinstance(val, (list, tuple)) and len(val) >= 2:
                kk, vv = _int(val[0], -999), _int(val[1], 0)
            else:
                kk, vv = _int(k, -999), _int(val, 0)
            if kk in seen:
                dup = True
            seen.add(kk)
            items.append((kk, vv))
    elif isinstance(raw, list):
        for i, val in enumerate(raw, 1):
            if isinstance(val, dict):
                kk = _int(val.get("k", val.get("pos", i)), -999)
                vv = _int(val.get("v", val.get("id", val.get("hero"))), 0)
            elif isinstance(val, (list, tuple)) and len(val) >= 2:
                kk, vv = _int(val[0], -999), _int(val[1], 0)
            else:
                continue
            if kk in seen:
                dup = True
            seen.add(kk)
            items.append((kk, vv))
    items.sort()
    return [[int(k), int(v)] for k, v in items], dup


def _hero_power(h: dict) -> int:
    lv = max(1, _int(h.get("lv"), 1))
    star = max(0, _int(h.get("star")))
    return lv * 1200 + star * 10000


def _soldier_tier_power(sid: int) -> int:
    tier = (int(sid) // 100) % 100
    tier = max(1, min(12, tier if tier else 12))
    arr = getattr(live_state, "_SOLDIER_TIER_POWER",
                  [3, 3, 5, 8, 12, 18, 25, 35, 50, 70, 100, 178])
    return _int(arr[tier - 1], 1)


def _formation_power_of(heroes: dict, soldier: dict) -> int:
    p = 0
    for h in (heroes or {}).values():
        if isinstance(h, dict):
            p += _hero_power(h)
    for sid, cnt in (soldier or {}).items():
        c = _int(cnt)
        if c > 0:
            p += c * _soldier_tier_power(_int(sid))
    return int(p)


def _form_is_empty(f: dict | None) -> bool:
    if not isinstance(f, dict):
        return True
    sol = f.get("soldier") or {}
    return sum(max(0, _int(v)) for v in sol.values()) <= 0


def _self_has_formation(fw: dict) -> bool:
    for f in (fw.get("formations") or {}).values():
        if isinstance(f, dict) and not _form_is_empty(f) and (f.get("heroes") or {}):
            return True
    return False


def _total_formation_power(fw: dict) -> int:
    total = 0
    for f in (fw.get("formations") or {}).values():
        if isinstance(f, dict) and not _form_is_empty(f):
            total += _int(f.get("power")) or _formation_power_of(
                f.get("heroes") or {}, f.get("soldier") or {})
    return int(total)


def _soldier_type_config() -> dict:
    try:
        import arena_slg as _ar
        return _ar._soldier_types() or {}
    except Exception:  # noqa: BLE001
        return {}


def _pick_soldier_id(data: dict, stype: int) -> int:
    """Highest owned idle soldier of stype (same rule as ArenaSlgHelper), else
    the highest unlocked by barrack camp level from the real soldiers config."""
    try:
        import arena_slg as _ar
        ents = _ar._soldier_entries_for_type(data, stype, 1)
        if ents:
            return _int(ents[0].get("id"))
    except Exception:  # noqa: BLE001
        pass
    stypes = _soldier_type_config()
    blds = data.get("buildings") or {}
    camp_lv = 0
    for bid in ("302", "303", "304"):
        b = blds.get(bid)
        if isinstance(b, dict):
            camp_lv = max(camp_lv, _int(b.get("lv")))
    cands = []
    for sid, info in stypes.items():
        if _int(info.get("type")) != int(stype):
            continue
        cands.append((_int(info.get("barrack_level")), _int(info.get("lv")),
                      _int(info.get("quality")), _int(sid)))
    if not cands:
        return int(stype) * 10000 + 100
    cands.sort()
    allowed = [c for c in cands if c[0] <= camp_lv]
    return (allowed[-1] if allowed else cands[0])[3]


def _scale_counts(counts: dict[int, int], target: int) -> dict[int, int]:
    total = sum(max(0, _int(v)) for v in counts.values())
    if total <= 0:
        return {k: 0 for k in counts}
    raw = {k: max(0, _int(v)) * target / float(total) for k, v in counts.items()}
    out = {k: int(math.floor(v)) for k, v in raw.items()}
    rem = int(target - sum(out.values()))
    order = sorted(counts.keys(), key=lambda k: (-(raw[k] - out[k]), k))
    i = 0
    while rem > 0 and order:
        out[order[i % len(order)]] += 1
        rem -= 1
        i += 1
    return out


def _prefab_build(form: dict | None) -> dict:
    if not isinstance(form, dict) or _form_is_empty(form):
        return {"hero_map": [], "soldier": []}
    heroes = form.get("heroes") or {}
    hero_map = []
    for pos in sorted(heroes.keys(), key=lambda x: _int(x)):
        h = heroes[pos]
        if isinstance(h, dict):
            hero_map.append({"pos": _int(pos), "hero": {
                "id": _int(h.get("id")), "star": _int(h.get("star")),
                "lv": _int(h.get("lv"), 1),
                "training_lv": _int(h.get("training_lv")),
            }})
    soldier = [{"k": _int(sid), "v": _int(cnt)}
               for sid, cnt in sorted((form.get("soldier") or {}).items(),
                                      key=lambda kv: _int(kv[0]))
               if _int(cnt) > 0]
    return {"hero_map": hero_map, "soldier": soldier}


def _formation_prefab_list(fw: dict, include_empty_all: bool = False) -> list[dict]:
    forms = fw.get("formations") or {}
    out = []
    for fid in (1, 2, 3):
        f = forms.get(str(fid))
        if f is not None and not _form_is_empty(f):
            out.append({"id": fid, "prefab": _prefab_build(f)})
        elif include_empty_all or f is not None:
            out.append({"id": fid, "prefab": {"hero_map": [], "soldier": []}})
    return out


def _formation_extra_skill_list(fw: dict) -> list[dict]:
    ex = fw.get("formation_extra_skill") or {}
    out = []
    for fid in (1, 2, 3):
        f = (fw.get("formations") or {}).get(str(fid))
        if not isinstance(f, dict) or _form_is_empty(f):
            continue
        m = ex.get(str(fid))
        if not isinstance(m, dict) or not m:
            continue
        ssm = []
        for stype, smap in sorted(m.items(), key=lambda kv: _int(kv[0])):
            if not isinstance(smap, dict) or not smap:
                continue
            ssm.append({"soldier_type": _int(stype),
                        "skill_map": [{"k": _int(k), "v": _int(v)}
                                      for k, v in sorted(smap.items(), key=lambda kv: _int(kv[0]))
                                      if _int(v) > 0]})
        if ssm:
            out.append({"id": fid, "soldier_skill_map": ssm})
    return out


def _form_power_map(fw: dict) -> list[dict]:
    forms = fw.get("formations") or {}
    out = []
    for fid in (1, 2, 3):
        f = forms.get(str(fid))
        pw = 0 if _form_is_empty(f) else (_int(f.get("power")) or
                                          _formation_power_of(f.get("heroes") or {},
                                                               f.get("soldier") or {}))
        out.append({"k": fid, "v": pw})
    return out


def _form_limit_map(fw: dict) -> list[dict]:
    forms = fw.get("formations") or {}
    cap = _formation_capacity()
    out = []
    for fid in (1, 2, 3):
        f = forms.get(str(fid))
        out.append({"k": fid, "v": 0 if _form_is_empty(f) else cap})
    return out


def _save_form_resp(fw: dict) -> dict:
    return ok(code=0, formation_power=_form_power_map(fw),
              troop_limit=_form_limit_map(fw),
              formation_extra_skill=_formation_extra_skill_list(fw),
              formation_prefab=_formation_prefab_list(fw, include_empty_all=True))


def _parse_save_entries(raw) -> list[tuple[int, dict]]:
    entries: list[tuple[int, dict]] = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if not isinstance(v, dict):
                continue
            fid = _int(v.get("id"), _int(k))
            pref = v.get("prefab") if isinstance(v.get("prefab"), dict) else v
            entries.append((fid, pref))
    elif isinstance(raw, list):
        for i, v in enumerate(raw, 1):
            if not isinstance(v, dict):
                continue
            fid = _int(v.get("id"), i)
            pref = v.get("prefab") if isinstance(v.get("prefab"), dict) else v
            entries.append((fid, pref))
    return entries


def _formation_locked(fw: dict, tl: dict, now: int) -> bool:
    stage = tl["stage"]
    if stage < STAGE_QUALIFIERS or stage > STAGE_FINALS:
        return False
    deadline = max(0, _int(_cfgc().get("pre_war_deadline"), 60))
    wait = _settle_wait()
    for st, rounds in ((STAGE_QUALIFIERS, QUAL_ROUNDS),
                       (STAGE_KNOCKOUT, DECL_ROUNDS),
                       (STAGE_FINALS, DECL_ROUNDS)):
        for r in range(1, rounds + 1):
            rs = _round_start(tl, st, r)
            if rs - deadline <= now < rs + wait:
                return True
    return False


def _hero_snapshot(data: dict, hid: int) -> dict | None:
    h = (data.get("heroes") or {}).get(str(int(hid)))
    if not isinstance(h, dict):
        return None
    return {
        "id": int(hid),
        "star": _int(h.get("star", h.get("star_lv"))),
        "lv": max(1, _int(h.get("lev", h.get("level")), 1)),
        "training_lv": _int(h.get("training_lev", h.get("training_lv"))),
    }


# ---------------------------------------------------------------------------
# tasks
# ---------------------------------------------------------------------------

def _tasks_cfg() -> dict:
    return config().get("tasks") or {}


def _group_tasks(group_idx: int) -> list[dict]:
    out = [t for t in _tasks_cfg().values()
           if _int(t.get("task_group")) == int(group_idx)]
    out.sort(key=lambda t: _int(t.get("id")))
    return out


def _task_by_id(tid: int) -> dict | None:
    return _tasks_cfg().get(str(int(tid)))


def _info_init_payload(fw: dict, data: dict, now: int) -> dict:
    tk = fw.get("tasks") or {}
    prog = tk.get("progress") or {}
    fin = tk.get("finishs") or {}
    gid = _int(fw.get("task_group"), 1)
    quests = []
    finishs = []
    for t in _group_tasks(gid):
        tid = _int(t.get("id"))
        p = _int(prog.get(str(tid)))
        if fin.get(str(tid)):
            finishs.append({"id": tid, "isgetaward": True})
        elif p > 0:
            quests.append({"id": tid, "progress": p})
    return {
        "season": _int(fw.get("season"), 1),
        "gid": GID,
        "task": {"group_idx": gid, "data": {"quests": quests, "finishs": finishs}},
    }


def _queue_task_update(fw: dict, tid: int, progress: int) -> None:
    _add_event(fw, "notify_slg_3_league_task_update",
               {"quest": {"id": int(tid), "progress": int(progress)}})


def _record_login_day_locked(st, fw: dict, data: dict, now: int) -> bool:
    tl = timeline(data, now)
    signup_start = tl["cycle_start"] + 86400
    if now < signup_start or now >= tl["cycle_end"]:
        return False
    day = int(now) // 86400
    tk = fw.setdefault("tasks", {"progress": {}, "finishs": {}, "login_days": []})
    days = tk.setdefault("login_days", [])
    days_i = sorted({_int(x) for x in days if _int(x) >= signup_start // 86400})
    if day in days_i:
        if days_i != days:
            tk["login_days"] = days_i
            st.save()
            return True
        return False
    days_i.append(day)
    days_i = sorted(set(days_i))
    tk["login_days"] = days_i
    changes = []
    if _task_open(tl):
        n = len(days_i)
        for t in _group_tasks(_int(fw.get("task_group"), 1)):
            if _int(t.get("task_type")) != 105:
                continue
            tid = _int(t.get("id"))
            if (tk.get("finishs") or {}).get(str(tid)):
                continue
            old = _int((tk.get("progress") or {}).get(str(tid)))
            new = min(_int(t.get("num"), 1), max(old, n))
            if new != old:
                tk.setdefault("progress", {})[str(tid)] = new
                _queue_task_update(fw, tid, new)
                changes.append({"id": tid, "progress": new})
    st.audit("slg3_league_login_day", category="slg3_league",
             before={"login_days": len(days_i) - 1},
             after={"login_days": len(days_i), "progress": changes},
             detail={"season": fw.get("season"), "utc_day": day})
    return True


def _task_hook_type(hook: str) -> int:
    return {
        "alliance_donate": 120, "donate": 120,
        "defeat_polar_terror": 160, "polar_terror": 160,
        "gather_resource": 137, "gather": 137,
        "speedup": 133,
    }.get(str(hook), 0)


def on_hook(st, hook: str, amount: int = 1, now: int | None = None,
            res_id: int | None = None) -> list[dict]:
    """External progress hook for SLG 3 League task types 120/137/160/133.
    Caller may hold no lock; returns list of {id, progress} changes."""
    amount = _int(amount)
    ttype = _task_hook_type(hook)
    if ttype <= 0 or amount <= 0:
        return []
    data = st.data
    if not _natural(data):
        return []
    now = _now() if now is None else int(now)
    if not isinstance(data.get("slg3_league"), dict) \
            and _furnace_lv(data) < _level_require() and not event_force.enabled(data):
        return []
    ensure_state(st, now)
    changes: list[dict] = []
    with st.lock:
        fw = data.get("slg3_league")
        if not isinstance(fw, dict):
            return []
        tl = timeline(data, now)
        if not _task_open(tl):
            return []
        tk = fw.setdefault("tasks", {"progress": {}, "finishs": {}, "login_days": []})
        for t in _group_tasks(_int(fw.get("task_group"), 1)):
            if _int(t.get("task_type")) != ttype:
                continue
            if ttype == 137 and res_id is not None:
                jump = t.get("jump") or []
                if len(jump) >= 2 and _int(jump[1]) != int(res_id):
                    continue
            tid = _int(t.get("id"))
            if (tk.get("finishs") or {}).get(str(tid)):
                continue
            old = _int((tk.get("progress") or {}).get(str(tid)))
            new = min(_int(t.get("num"), 1), old + amount)
            if new > old:
                tk.setdefault("progress", {})[str(tid)] = new
                _queue_task_update(fw, tid, new)
                changes.append({"id": tid, "progress": new})
        if changes:
            st.audit("slg3_league_task_progress", category="slg3_league",
                     before={"changes": []}, after={"changes": changes},
                     detail={"hook": hook, "task_type": ttype, "amount": amount,
                             "res_id": res_id, "season": fw.get("season")})
            st.save()
    return changes


def on_speedup_item(st, item_id: int, count: int, now: int | None = None) -> list[dict]:
    """Speedup item consumption hook (task type 133, minutes)."""
    if _int(count) <= 0:
        return []
    meta = None
    try:
        import mobilization as _mob
        meta = (_mob.config().get("speedups") or {}).get(str(_int(item_id)))
    except Exception:  # noqa: BLE001
        meta = None
    if not isinstance(meta, dict):
        return []
    if _int(meta.get("use_type")) not in (3, 4, 5, 6, 7, 43):
        return []
    minutes = _int(meta.get("minutes")) * _int(count)
    if minutes <= 0:
        return []
    return on_hook(st, "speedup", minutes, now=now)


# ---------------------------------------------------------------------------
# combat engine (deterministic 3v3 relay; used when two real sides exist)
# ---------------------------------------------------------------------------

def _copy_form_from_snapshot(f: dict) -> dict:
    heroes = copy.deepcopy(f.get("heroes") or {})
    soldier = {_int(k): _int(v) for k, v in (f.get("soldier") or {}).items()
               if _int(v) > 0}
    return {"id": _int(f.get("id")), "heroes": heroes, "soldier": soldier,
            "initial_power": _formation_power_of(heroes, soldier)}


def _cur_form_power(f: dict) -> int:
    return _formation_power_of(f.get("heroes") or {}, f.get("soldier") or {})


def _apply_relay_losses(win_f: dict, loser_power: int) -> None:
    wp = max(1, _cur_form_power(win_f))
    ratio = max(0.0, min(1.0, float(loser_power) / float(wp)))
    keep = max(0.05, 1.0 - ratio)
    sol = win_f.get("soldier") or {}
    new_sol = {}
    for sid, cnt in sol.items():
        c = _int(cnt)
        if c <= 0:
            continue
        nc = int(math.floor(c * keep))
        if nc < 1:
            nc = 1 if c > 0 and keep >= 0.05 else 0
        nc = min(c, max(0, nc))
        if nc > 0:
            new_sol[sid] = nc
    win_f["soldier"] = new_sol


def _soldier_info_list(soldier: dict) -> list[dict]:
    return [{"k": _int(sid), "v": _int(cnt)}
            for sid, cnt in sorted((soldier or {}).items(), key=lambda kv: _int(kv[0]))
            if _int(cnt) > 0]


def _default_relay_soldier_id(stype: int) -> int:
    """Lowest-tier real soldier id of an army type (arena soldier table)."""
    best = None
    for sid_s, info in (_soldier_type_config() or {}).items():
        if not isinstance(info, dict) or _int(info.get("type")) != int(stype):
            continue
        key = (_int(info.get("lv"), 99), _int(sid_s))
        if best is None or key < best[0]:
            best = (key, _int(sid_s))
    return best[1] if best else int(stype) * 10000 + 100


def _relay_report_meta(form: dict, uid: int, *, power: int = 0,
                       member_id: int = 0, name: str = "Dave",
                       abbr: str = "TST", lv: int = 30) -> dict:
    """Formation snapshot -> build_report_payload side meta.

    The relay snapshot stores hero id/star/lv/training_lv and soldier counts
    per type only (no gear/skills/experts); the report shows exactly the units
    the engine relay round fights with."""
    heroes = []
    for i, (_k, h) in enumerate(sorted((form.get("heroes") or {}).items(),
                                       key=lambda kv: _int(kv[0])), 1):
        if not isinstance(h, dict):
            continue
        hid = _int(h.get("id"))
        if hid <= 0:
            continue
        heroes.append({
            "idx": i, "id": hid, "star": max(0, _int(h.get("star"))),
            "lv": max(1, _int(h.get("lv"), 1)), "arr_skill_lv": [],
            "hero_equipment": {"skill": [], "equip_detail": []},
            "training_lv": max(0, _int(h.get("training_lv"))),
        })
    soldier_ids = {}
    for sid_s, cnt in (form.get("soldier") or {}).items():
        if _int(cnt) <= 0:
            continue
        sid = _int(sid_s); stype = (abs(sid) // 10000) or 0
        if stype in (1, 2, 3) and str(stype) not in soldier_ids:
            soldier_ids[str(stype)] = {"id": sid, "star": 0}
    for stype in (1, 2, 3):
        soldier_ids.setdefault(str(stype),
                               {"id": _default_relay_soldier_id(stype), "star": 0})
    return {
        "player": {"uid": _int(uid), "lv": max(1, _int(lv, 30)), "nickName": str(name),
                   "image": 1001, "abbr": str(abbr), "power": _int(power),
                   "custom_image": "", "skin_map": [], "kid": WORLD_KID},
        "member_id": _int(member_id),
        "heroes": heroes,
        "experts": [],
        "equipment_info": [],
        "ext_soldier_skills": [],
        "buff": [],
        "slots": {},
        "soldier_ids": soldier_ids,
    }


def _relay_meta_with_alloc(meta: dict, alloc) -> dict:
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    meta["slots"] = slots
    return meta


def _battle_report_payload(m: dict, game_idx: int, round_idx: int, rr: dict,
                           blue_uid: int, red_uid: int) -> dict:
    """Fallback minimal battle_report when the engine could not build a side."""
    seed = (_int(m.get("match_id")) * 1009 + game_idx * 97 + round_idx * 13) & 0x7FFFFFFF

    def side(uid: int, fid: int, soldiers: list) -> dict:
        return {
            "formations": [{
                "id": fid or 1,
                "playerinfo": {"uid": _int(uid), "lv": 30, "nickName": "Dave",
                               "abbr": "TST", "power": 0, "kid": WORLD_KID,
                               "image": 1001, "custom_image": "", "skin_map": []},
                "hero_list": [],
                "formation": [{"soldier_type": _int(s.get("k")), "detail": []}
                              for s in (soldiers or [])],
                "loss_power": 0,
            }],
            "buff": [],
        }

    blue = (rr.get("blue") or {})
    red = (rr.get("red") or {})
    return {
        "overview": {
            "result": _int(rr.get("ret"), 1), "kid": WORLD_KID,
            "atk": {"count": sum(_int(x.get("v")) for x in (blue.get("soldier_info") or [])),
                    "kill_count": 0, "dead_count": 0, "wound_count": 0,
                    "minor_wound_count": 0, "point": {"x": 1, "y": 1}, "loss_power": 0},
            "def": {"count": sum(_int(x.get("v")) for x in (red.get("soldier_info") or [])),
                    "kill_count": 0, "dead_count": 0, "wound_count": 0,
                    "minor_wound_count": 0, "point": {"x": 1, "y": 1}, "loss_power": 0},
            "point": {"x": 1, "y": 1},
        },
        "result_data": {
            "battletype": 7, "randomseed": seed,
            "atk": side(blue_uid, _int(blue.get("formation_id")),
                        blue.get("soldier_info") or []),
            "def": side(red_uid, _int(red.get("formation_id")),
                        red.get("soldier_info") or []),
        },
    }


def _engine_relay_round_ex(bf: dict, rf: dict, seed: int) -> dict | None:
    """Resolve one relay round with the original battle engine.

    Formation snapshots carry heroes {slot:{id,lv,star,training_lv}} and
    soldier {sid:count}; both sides are built with the real stat pipeline
    (side_from_soldier_list_alloc keeps the slot allocation for the report)
    and the winner is the engine's is_victory result.

    Returns {"winner": SIDE_BLUE/SIDE_RED, "seed", "flat", "result",
    "blue_alloc", "red_alloc", "engine": meta} or None when a side has no
    buildable units."""
    try:
        import battle_stats as _bs

        def side_of(f):
            heroes = f.get("heroes") or {}
            pairs = []
            fake_heroes = {}
            for i, (_k, h) in enumerate(heroes.items(), 1):
                if not isinstance(h, dict):
                    continue
                hid = _int(h.get("id"))
                if hid <= 0:
                    continue
                pairs.append([i, hid])
                fake_heroes[str(hid)] = {
                    "id": hid, "lev": max(1, _int(h.get("lv"), 1)),
                    "star": max(0, _int(h.get("star"))),
                    "training_lev": max(0, _int(h.get("training_lv"))),
                    "elv": 0}
            if not pairs:
                return {}, []
            soldiers = [{"id": _int(sid), "count": _int(cnt)}
                        for sid, cnt in (f.get("soldier") or {}).items() if _int(cnt) > 0]
            return _bs.side_from_soldier_list_alloc({"heroes": fake_heroes}, pairs, soldiers)

        bs_side, bs_alloc = side_of(bf)
        rs_side, rs_alloc = side_of(rf)
        if not bs_side or not rs_side:
            return None
        flat = _bs.make_battle(bs_side, rs_side, seed=seed, battle_type=7,
                               limit_time=120000, battle_id=seed % 100000)
        er = _bs.simulate(flat, with_units=True)
        return {
            "winner": SIDE_BLUE if er.get("is_victory") else SIDE_RED,
            "seed": seed, "flat": flat, "result": er,
            "blue_alloc": bs_alloc, "red_alloc": rs_alloc,
            "engine": {"engine": "original_v1.35.46", "seed": seed,
                       "time": int(er.get("battle_time") or 0),
                       "frames": int(er.get("frames") or 0),
                       "timeout": bool(er.get("is_timeout")),
                       "end_data": er.get("end_data") or [],
                       "kill_events": len(er.get("kill_events") or [])},
        }
    except Exception:  # noqa: BLE001
        return None


def _engine_relay_round(bf: dict, rf: dict, seed: int) -> int | None:
    """Backward-compatible wrapper: winner side or None."""
    res = _engine_relay_round_ex(bf, rf, seed)
    return res["winner"] if res else None


def _relay_round_report(match_id: int, game_idx: int, round_idx: int, seed: int,
                        blue_uid: int, red_uid: int, blue_won: bool,
                        bf_pre: dict, rf_pre: dict, bf_power: int, rf_power: int,
                        er: dict | None) -> dict:
    """Full battle_report for one relay round from the engine result and the
    pre-round formation snapshots; legacy minimal body if no engine round."""
    if er:
        try:
            import battle_stats as _bs
            bm = _relay_meta_with_alloc(
                _relay_report_meta(bf_pre, blue_uid, power=bf_power,
                                   member_id=_int(bf_pre.get("id"))),
                er.get("blue_alloc"))
            rm = _relay_meta_with_alloc(
                _relay_report_meta(rf_pre, red_uid, power=rf_power,
                                   member_id=_int(rf_pre.get("id"))),
                er.get("red_alloc"))
            return _bs.build_report_payload(
                battletype=7, seed=seed, kid=WORLD_KID, atk_won=bool(blue_won),
                flat=er["flat"], result=er["result"], atk_meta=bm, def_meta=rm)
        except Exception:  # noqa: BLE001
            pass
    rr = {"ret": SIDE_BLUE if blue_won else SIDE_RED,
          "blue": {"formation_id": _int(bf_pre.get("id")), "soldier_info": []},
          "red": {"formation_id": _int(rf_pre.get("id")), "soldier_info": []}}
    return _battle_report_payload({"match_id": match_id}, game_idx, round_idx, rr,
                                  blue_uid, red_uid)


def simulate_game(blue_forms: list[dict], red_forms: list[dict],
                  match_id: int = 1, game_idx: int = 1, start_ts: int = 0,
                  blue_uid: int = 0, red_uid: int = 0) -> dict:
    """One 3-formation relay game. Returns {winner, overview, reports}."""
    blue_forms = [dict(copy.deepcopy(f), id=(_int(f.get("id")) or i + 1))
                  for i, f in enumerate(blue_forms or []) if not _form_is_empty(f)]
    red_forms = [dict(copy.deepcopy(f), id=(_int(f.get("id")) or i + 1))
                 for i, f in enumerate(red_forms or []) if not _form_is_empty(f)]
    blues = [_copy_form_from_snapshot(f) for f in blue_forms]
    reds = [_copy_form_from_snapshot(f) for f in red_forms]
    blue_total = sum(f["initial_power"] for f in blues)
    red_total = sum(f["initial_power"] for f in reds)
    bi = ri = 0
    rounds = []
    round_reports = []
    m = {"match_id": match_id}
    max_rounds = max(1, min(5, len(blues) + len(reds) - 1))
    rnd = 1
    while rnd <= max_rounds and bi < len(blues) and ri < len(reds):
        bf = blues[bi]
        rf = reds[ri]
        bp = max(1, _cur_form_power(bf))
        rp = max(1, _cur_form_power(rf))
        _seed = 970000 + ((_int(match_id) * 1009 + _int(game_idx) * 97 + rnd * 13) & 0xFFFFF)
        _er = _engine_relay_round_ex(bf, rf, _seed)
        _eret = _er["winner"] if _er else None
        _blue_wins = (_eret == SIDE_BLUE) if _eret in (SIDE_BLUE, SIDE_RED) else (bp >= rp)
        # full engine report built from pre-round formations before losses apply
        round_reports.append(_relay_round_report(
            _int(match_id), _int(game_idx), rnd, _seed, _int(blue_uid), _int(red_uid),
            bool(_blue_wins), bf, rf, bp, rp, _er))
        if _blue_wins:
            ret = SIDE_BLUE
            loser_power = rp
            rf["soldier"] = {}
            _apply_relay_losses(bf, loser_power)
            b_info = _soldier_info_list(bf["soldier"])
            r_info = []
            ri += 1
        else:
            ret = SIDE_RED
            loser_power = bp
            bf["soldier"] = {}
            _apply_relay_losses(rf, loser_power)
            b_info = []
            r_info = _soldier_info_list(rf["soldier"])
            bi += 1
        rounds.append({
            "ret": ret,
            "blue": {"formation_id": bf["id"], "soldier_info": b_info},
            "red": {"formation_id": rf["id"], "soldier_info": r_info},
            "round_ts": int(start_ts) + (rnd - 1) * 60,
        })
        rnd += 1
    if bi >= len(blues) and ri < len(reds):
        winner = SIDE_RED
    elif ri >= len(reds) and bi < len(blues):
        winner = SIDE_BLUE
    else:
        # cap reached with both alive: compare remaining total power
        b_end = sum(_cur_form_power(f) for f in blues[bi:])
        r_end = sum(_cur_form_power(f) for f in reds[ri:])
        winner = SIDE_BLUE if b_end >= r_end else SIDE_RED
    blue_end = sum(_cur_form_power(f) for f in blues[bi:])
    red_end = sum(_cur_form_power(f) for f in reds[ri:])
    reports = {str(idx): rep for idx, rep in enumerate(round_reports, 1)}

    def wire_prefab(f: dict) -> dict:
        return {"id": f["id"], "prefab": _prefab_build(f)}

    overview = {
        "battle_result": {
            "blue_power": int(blue_total), "red_power": int(red_total),
            "round_result": rounds,
            "blue_power_end": int(blue_end), "red_power_end": int(red_end),
        },
        "formation_blue": [wire_prefab(f) for f in blue_forms
                           if not _form_is_empty(f)],
        "formation_red": [wire_prefab(f) for f in red_forms
                          if not _form_is_empty(f)],
        "formation_power_blue": [{"id": _int(f.get("id")),
                                  "power": _formation_power_of(f.get("heroes") or {},
                                                               f.get("soldier") or {})}
                                 for f in blue_forms if not _form_is_empty(f)],
        "formation_power_red": [{"id": _int(f.get("id")),
                                 "power": _formation_power_of(f.get("heroes") or {},
                                                              f.get("soldier") or {})}
                                for f in red_forms if not _form_is_empty(f)],
    }
    return {"winner": winner, "overview": overview, "reports": reports}


def _formations_list(fw: dict) -> list[dict]:
    forms = fw.get("formations") or {}
    out = []
    for fid in (1, 2, 3):
        f = forms.get(str(fid))
        if isinstance(f, dict) and not _form_is_empty(f):
            row = copy.deepcopy(f)
            row["id"] = fid
            out.append(row)
    return out


# ---------------------------------------------------------------------------
# match records / payloads
# ---------------------------------------------------------------------------

def _match_payload(m: dict) -> dict:
    out = {"match_id": _int(m.get("match_id"))}
    sides = []
    for s in m.get("sides") or []:
        if not isinstance(s, dict):
            continue
        sides.append({
            "side": _int(s.get("side")), "uid": _int(s.get("uid")),
            "power": _int(s.get("power")), "rank": _int(s.get("rank"), 1),
            "score": _int(s.get("score")), "score_add": _int(s.get("score_add")),
            "empty": bool(s.get("empty")),
        })
    out["sides"] = sides
    if m.get("settled"):
        out["win_side"] = _int(m.get("win_side"), SIDE_BLUE)
        out["win_his"] = [_int(x) for x in (m.get("win_his") or [])]
    return out


def _latest_match(fw: dict) -> dict | None:
    order = fw.get("match_order") or []
    for mid in reversed(order):
        m = (fw.get("matches") or {}).get(str(mid))
        if isinstance(m, dict):
            return m
    return None


def _find_match(fw: dict, mid: int) -> dict | None:
    m = (fw.get("matches") or {}).get(str(int(mid)))
    return m if isinstance(m, dict) else None


def _update_payload(fw: dict, data: dict, now: int, match: dict | None = None,
                    close_gid: int = 0) -> dict:
    tl = timeline(data, now)
    out = {"close_gid": int(close_gid)}
    if match is not None:
        out["match_info"] = _match_payload(match)
    out["fail_num"] = _int(fw.get("fail_num"))
    if _int(fw.get("out_stage")):
        out["out_stage"] = _int(fw.get("out_stage"))
    if isinstance(fw.get("qua_result"), dict):
        out["qua_result"] = {
            "rank": _int(fw["qua_result"].get("rank")),
            "score": _int(fw["qua_result"].get("score")),
        }
    return out


def _queue_update(fw: dict, data: dict, now: int, match: dict | None = None) -> None:
    _add_event(fw, "notify_slg_3_league_update",
               _update_payload(fw, data, now, match))


def _qual_points(power: int, win: bool) -> int:
    pts = _cfgc().get("qualifiers_battle_points") or [0.0015, 0.001, 500000]
    try:
        rate = float(pts[0] if win else pts[1])
        cap = int(float(pts[2]))
    except (TypeError, ValueError, IndexError):
        rate, cap = (0.0015 if win else 0.001), 500000
    return max(0, min(cap, int(float(max(0, _int(power))) * rate)))


def _guess_result_payload(b: dict) -> dict:
    return {
        "match_id": _int(b.get("match_id")), "side": _int(b.get("side")),
        "num": _int(b.get("num")), "profit": _int(b.get("profit")),
        "reward": bool(b.get("reward")), "bet_ts": _int(b.get("bet_ts")),
    }


def _guess_info_payload(fw: dict, m: dict) -> dict:
    mid = _int(m.get("match_id"))
    bet = (fw.get("bets") or {}).get(str(mid))
    pool_b = _int(bet.get("num")) if isinstance(bet, dict) and _int(bet.get("side")) == 1 else 0
    pool_r = _int(bet.get("num")) if isinstance(bet, dict) and _int(bet.get("side")) == 2 else 0
    return {
        "match_id": mid, "match": _match_payload(m),
        "attend_num": 1 if isinstance(bet, dict) else 0,
        "sides": [pool_b, pool_r],
    }


def _settle_bets_locked(st, fw: dict, data: dict, m: dict, now: int) -> None:
    mid = str(_int(m.get("match_id")))
    winner = _int(m.get("win_side"))
    odds = _int(_cfgc().get("finals_bet_odds" if _int(m.get("stage")) == STAGE_FINALS
                            else "eliminations_bet_odds"), 2)
    loss_rate = _int(_cfgc().get("loss_return_rate"), 100)
    bet_item = _int(_cfgc().get("bet_item"), 700101)
    for k, b in (fw.get("bets") or {}).items():
        if not isinstance(b, dict) or str(_int(b.get("match_id"))) != mid:
            continue
        if b.get("reward"):
            continue
        num = _int(b.get("num"))
        if _int(b.get("side")) == winner:
            payout = max(0, num * max(1, odds))
            profit = payout - num
            b["reward"] = True
            b["profit"] = profit
            b["settled_ts"] = int(now)
            b["payout"] = payout
            if payout > 0:
                _add_mail_locked(st, fw, data, now, "SLG 3 League Guess Win Reward",
                                 "Your SLG 3 League guess on match %s won. Payout: %d."
                                 % (mid, payout),
                                 [{"id": bet_item, "count": payout}], second_type=341)
        else:
            payout = max(0, int(round(num * max(0, 100 - loss_rate) / 100.0)))
            profit = payout - num
            b["reward"] = True
            b["profit"] = profit
            b["settled_ts"] = int(now)
            b["payout"] = payout
            if payout > 0:
                _add_mail_locked(st, fw, data, now, "SLG 3 League Guess Result",
                                 "Your SLG 3 League guess on match %s lost. Refund: %d."
                                 % (mid, payout),
                                 [{"id": bet_item, "count": payout}], second_type=342)
            else:
                _add_mail_locked(st, fw, data, now, "SLG 3 League Guess Result",
                                 "Your SLG 3 League guess on match %s lost." % mid,
                                 [], second_type=342, allow_empty=True)
        st.audit("slg3_league_guess_settle", category="slg3_league",
                 before={"match_id": _int(m.get("match_id"))},
                 after={"bet": _guess_result_payload(b)})
    st.save()


def _finish_qualifiers_locked(st, fw: dict, data: dict, now: int, reason: str) -> None:
    if fw.get("qual_done"):
        return
    if not fw.get("applied"):
        return
    fw["qual_done"] = True
    if not isinstance(fw.get("qua_result"), dict):
        fw["qua_result"] = {"rank": 1, "score": _int(fw.get("score"))}
    if _int(fw.get("out_stage")) != STAGE_QUALIFIERS:
        fw["qualified"] = True
        _mail_pairs_locked(
            st, fw, data, now, "SLG 3 League Top 64 Reward",
            "Reward for advancing from the qualifiers into the Top 64.",
            _cfgc().get("arena_64_victory_mail_reward") or [],
            second_type=370)
    else:
        _mail_pairs_locked(
            st, fw, data, now, "SLG 3 League Top 64 Failure Reward",
            "Consolation reward for being eliminated in the qualifiers.",
            _cfgc().get("arena_64_failure_mail_reward") or [],
            second_type=371)
    st.audit("slg3_league_qualifiers_finish", category="slg3_league",
             before={"score": _int(fw.get("score"))},
             after={"qua_result": fw.get("qua_result"),
                    "out_stage": _int(fw.get("out_stage")),
                    "qualified": bool(fw.get("qualified"))},
             detail={"reason": reason, "season": fw.get("season")})


def _settle_match_locked(st, fw: dict, data: dict, m: dict, now: int) -> bool:
    """Resolve an unsettled match: walkover for a single real side, or the
    deterministic 3v3 relay engine when both sides are real."""
    if m.get("settled"):
        return False
    sides = m.get("sides") or []
    real = [s for s in sides if not s.get("empty") and _int(s.get("uid")) > 0]
    m["settled"] = True
    m["settled_ts"] = int(now)
    games: dict = {}
    win_his: list[int] = []
    if len(real) <= 1:
        if not real:
            m["win_side"] = 0
            m["win_his"] = []
            m["bye"] = True
            winner_side = 0
        else:
            winner_side = _int(real[0].get("side"), SIDE_BLUE)
            m["win_side"] = winner_side
            m["win_his"] = [winner_side]
            m["bye"] = True
    else:
        fm = m.get("formations") or {}
        blue_forms = fm.get("1") or fm.get(1) or []
        red_forms = fm.get("2") or fm.get(2) or []
        if not blue_forms or not red_forms:
            # fall back to single-side walkover (never invent formations)
            winner_side = _int(real[0].get("side"), SIDE_BLUE)
            m["win_side"] = winner_side
            m["win_his"] = [winner_side]
            m["bye"] = True
        else:
            blue_uid = next((_int(s.get("uid")) for s in sides if _int(s.get("side")) == SIDE_BLUE), 0)
            red_uid = next((_int(s.get("uid")) for s in sides if _int(s.get("side")) == SIDE_RED), 0)
            max_games = 1 if _int(m.get("stage")) == STAGE_QUALIFIERS else 3
            need = 1 if max_games == 1 else 2
            wins = {SIDE_BLUE: 0, SIDE_RED: 0}
            for gi in range(1, max_games + 1):
                sim = simulate_game(blue_forms, red_forms, _int(m.get("match_id")),
                                    gi, _int(m.get("created_ts"), now),
                                    blue_uid, red_uid)
                games[str(gi)] = {"overview": sim["overview"],
                                  "reports": sim["reports"]}
                w = _int(sim["winner"])
                win_his.append(w)
                wins[w] = wins.get(w, 0) + 1
                if wins[w] >= need:
                    break
            winner_side = SIDE_BLUE if wins[SIDE_BLUE] >= wins[SIDE_RED] else SIDE_RED
            m["win_side"] = winner_side
            m["win_his"] = win_his
            m["bye"] = False
    m["games"] = games
    if winner_side:
        fw.setdefault("match_winners", {})[str(_int(m.get("match_id")))] = winner_side

    # self outcome
    self_side = next((s for s in sides if _int(s.get("uid")) == _uid(data)
                      and not s.get("empty")), None)
    if self_side is not None:
        sside = _int(self_side.get("side"), SIDE_BLUE)
        won = (winner_side == sside)
        gain = _qual_points(_int(self_side.get("power")), won) \
            if _int(m.get("stage")) == STAGE_QUALIFIERS else 0
        self_side["score_add"] = gain
        self_side["rank"] = 1
        self_side["score"] = _int(self_side.get("score"))
        if _int(m.get("stage")) == STAGE_QUALIFIERS:
            fw["score"] = _int(fw.get("score")) + gain
            qr = (fw.get("qual_rounds") or {}).get(str(_int(m.get("round"))), {})
            qr["status"] = "settled"
            qr["win"] = bool(won)
            qr["match_id"] = _int(m.get("match_id"))
            fw.setdefault("qual_rounds", {})[str(_int(m.get("round")))] = qr
            if won:
                fw["wins"] = _int(fw.get("wins")) + 1
            else:
                fw["fail_num"] = _int(fw.get("fail_num")) + 1
                fw.setdefault("qua_reward", {})[str(_int(m.get("match_id")))] = 2
                rnd = max(1, min(QUAL_ROUNDS, _int(m.get("round"))))
                pqr = (config().get("pq_rewards") or [])[rnd - 1]
                _mail_pairs_locked(st, fw, data, now,
                                   "SLG 3 League Qualifier Defeat Reward",
                                   "Qualifier round %d defeat reward." % rnd,
                                   pqr.get("mail_defeat_reward") or [],
                                   second_type=355)
                if _int(fw.get("fail_num")) >= _int(_cfgc().get("qualifiers_defeat_times"), 3):
                    if _int(fw.get("out_stage")) == 0:
                        fw["out_stage"] = STAGE_QUALIFIERS
                    _finish_qualifiers_locked(st, fw, data, now, "defeat_times")
        st.audit("slg3_league_match_settle", category="slg3_league",
                 before={"match_id": _int(m.get("match_id"))},
                 after={"win_side": winner_side, "win_his": win_his,
                        "by": bool(m.get("bye")), "score": _int(fw.get("score")),
                        "fail_num": _int(fw.get("fail_num")),
                        "out_stage": _int(fw.get("out_stage"))},
                 detail={"stage": _int(m.get("stage")), "round": _int(m.get("round"))})
    has_bets = any(isinstance(b, dict) and _int(b.get("match_id")) == _int(m.get("match_id"))
                   and not b.get("reward") for b in (fw.get("bets") or {}).values())
    if has_bets:
        _settle_bets_locked(st, fw, data, m, now)
    if self_side is not None:
        _queue_update(fw, data, now, m)
    return True


def _new_match_record(fw: dict, data: dict, stage: int, rnd: int, mid: int,
                      rs: int, ss: int) -> dict:
    power = _total_formation_power(fw)
    before = _int(fw.get("score"))
    m = {
        "match_id": int(mid), "stage": int(stage), "round": int(rnd),
        "created_ts": int(rs), "settle_ts": int(ss),
        "sides": [{"side": SIDE_BLUE, "uid": _uid(data), "power": int(power),
                   "rank": 1, "score": before, "score_add": 0, "empty": False}],
        "win_side": None, "win_his": [], "settled": False, "settled_ts": 0,
        "bye": True, "games": {}, "stage_round_key": str(rnd),
        "formations": {"1": _formations_list(fw), "2": []},
    }
    fw.setdefault("matches", {})[str(mid)] = m
    order = fw.setdefault("match_order", [])
    if int(mid) not in [_int(x) for x in order]:
        order.append(int(mid))
    return m


def _qual_match_id(rnd: int) -> int:
    base = _int(_sysc().get("qualifiers_match_base"), 100)
    return int(base) * 100 + int(rnd)


def _queue_update_for_match(fw: dict, data: dict, now: int, m: dict) -> None:
    _queue_update(fw, data, now, m)


def _advance_locked(st, fw: dict, data: dict, now: int, tl: dict) -> bool:
    changed = False
    wait = _settle_wait()
    c = tl["cycle_start"]
    self_uid = _uid(data)

    # ---------------- qualifiers ----------------
    stage3_end = c + 345600
    if fw.get("applied"):
        for rnd in range(1, QUAL_ROUNDS + 1):
            rs = _round_start(tl, STAGE_QUALIFIERS, rnd)
            ss = rs + wait
            if now < rs:
                break
            key = str(rnd)
            qr = (fw.get("qual_rounds") or {}).get(key)
            if qr is None:
                if _int(fw.get("out_stage")) == STAGE_QUALIFIERS or fw.get("qual_done"):
                    break
                if not _self_has_formation(fw):
                    fw.setdefault("qual_rounds", {})[key] = {
                        "status": "loss", "win": False, "match_id": 0,
                        "ts": int(rs)}
                    fw["fail_num"] = _int(fw.get("fail_num")) + 1
                    pqr = (config().get("pq_rewards") or [])[rnd - 1]
                    _mail_pairs_locked(st, fw, data, now,
                                       "SLG 3 League Qualifier Defeat Reward",
                                       "Qualifier round %d defeat reward." % rnd,
                                       pqr.get("mail_defeat_reward") or [],
                                       second_type=355)
                    if _int(fw.get("fail_num")) >= _int(_cfgc().get("qualifiers_defeat_times"), 3):
                        fw["out_stage"] = STAGE_QUALIFIERS
                        _add_mail_locked(st, fw, data, now,
                                         "SLG 3 League Qualifier Elimination",
                                         "You were eliminated from the qualifiers.",
                                         [], second_type=344, allow_empty=True)
                        _finish_qualifiers_locked(st, fw, data, now, "no_formation")
                    st.audit("slg3_league_qual_forfeit", category="slg3_league",
                             before={"round": rnd},
                             after={"fail_num": _int(fw.get("fail_num")),
                                    "out_stage": _int(fw.get("out_stage"))})
                    _queue_update(fw, data, now, _latest_match(fw))
                    changed = True
                    if _int(fw.get("out_stage")) == STAGE_QUALIFIERS:
                        break
                    continue
                mid = _qual_match_id(rnd)
                m = _new_match_record(fw, data, STAGE_QUALIFIERS, rnd, mid, rs, ss)
                fw.setdefault("qual_rounds", {})[key] = {
                    "status": "pending", "match_id": mid}
                if not fw.get("participate_mail_sent"):
                    fw["participate_mail_sent"] = True
                    _mail_pairs_locked(
                        st, fw, data, now, "SLG 3 League Qualifier Participation Reward",
                        "Qualifier participation reward.",
                        _cfgc().get("arena_qualifiers_participate_mail_reward") or [],
                        second_type=343)
                if now < ss:
                    _queue_update(fw, data, now, m)
                changed = True
                qr = fw["qual_rounds"][key]
            if qr and qr.get("status") == "pending":
                m = _find_match(fw, _int(qr.get("match_id")))
                if m and now >= ss:
                    if _settle_match_locked(st, fw, data, m, ss):
                        changed = True
                elif m and now >= rs and now < ss:
                    pass
        if now >= stage3_end and not fw.get("qual_done"):
            _finish_qualifiers_locked(st, fw, data, now, "stage_end")
            _queue_update(fw, data, now, _latest_match(fw))
            changed = True
    # ---------------- knockout ----------------
    stage4_end = c + 432000
    if fw.get("qualified") and _int(fw.get("out_stage")) not in (STAGE_KNOCKOUT, STAGE_FINALS):
        for rnd in range(1, DECL_ROUNDS + 1):
            rs = _round_start(tl, STAGE_KNOCKOUT, rnd)
            ss = rs + wait
            if now < rs:
                break
            key = str(rnd)
            kr = (fw.get("ko_rounds") or {}).get(key)
            if kr is None:
                if _int(fw.get("out_stage")) == STAGE_KNOCKOUT or fw.get("ko_done"):
                    break
                if not _self_has_formation(fw):
                    fw["out_stage"] = STAGE_KNOCKOUT
                    _queue_update(fw, data, now, _latest_match(fw))
                    st.audit("slg3_league_ko_forfeit", category="slg3_league",
                             before={"round": rnd},
                             after={"out_stage": STAGE_KNOCKOUT})
                    changed = True
                    break
                mid = KO_MATCH_BY_ROUND[rnd]
                m = _new_match_record(fw, data, STAGE_KNOCKOUT, rnd, mid, rs, ss)
                fw.setdefault("ko_rounds", {})[key] = {"status": "pending", "match_id": mid}
                if now < ss:
                    _queue_update(fw, data, now, m)
                changed = True
                kr = fw["ko_rounds"][key]
            if kr and kr.get("status") == "pending":
                m = _find_match(fw, _int(kr.get("match_id")))
                if m and now >= ss:
                    _settle_match_locked(st, fw, data, m, ss)
                    won = _int(m.get("win_side")) == SIDE_BLUE
                    kr["status"] = "settled"
                    kr["win"] = bool(won)
                    changed = True
                    if not won:
                        fw["out_stage"] = STAGE_KNOCKOUT
                        _queue_update(fw, data, now, m)
                        break
        if now >= stage4_end and not fw.get("ko_done") and \
                _int(fw.get("out_stage")) != STAGE_KNOCKOUT:
            fw["ko_done"] = True
            m7 = _find_match(fw, 7)
            if m7 and _int(m7.get("win_side")) == SIDE_BLUE:
                fw["in_finals"] = True
            else:
                fw["out_stage"] = STAGE_KNOCKOUT
            _queue_update(fw, data, now, _latest_match(fw))
            st.audit("slg3_league_knockout_finish", category="slg3_league",
                     before={}, after={"in_finals": bool(fw.get("in_finals")),
                                       "out_stage": _int(fw.get("out_stage"))})
            changed = True
    # ---------------- finals ----------------
    if fw.get("in_finals") and _int(fw.get("out_stage")) != STAGE_FINALS:
        for rnd in range(1, DECL_ROUNDS + 1):
            rs = _round_start(tl, STAGE_FINALS, rnd)
            ss = rs + wait
            if now < rs:
                break
            key = str(rnd)
            fr = (fw.get("final_rounds") or {}).get(key)
            if fr is None:
                if _int(fw.get("out_stage")) == STAGE_FINALS or fw.get("finals_done"):
                    break
                if not _self_has_formation(fw):
                    fw["out_stage"] = STAGE_FINALS
                    _queue_update(fw, data, now, _latest_match(fw))
                    st.audit("slg3_league_final_forfeit", category="slg3_league",
                             before={"round": rnd},
                             after={"out_stage": STAGE_FINALS})
                    changed = True
                    break
                mid = FINAL_MATCH_BY_ROUND[rnd]
                m = _new_match_record(fw, data, STAGE_FINALS, rnd, mid, rs, ss)
                fw.setdefault("final_rounds", {})[key] = {"status": "pending", "match_id": mid}
                if now < ss:
                    _queue_update(fw, data, now, m)
                changed = True
                fr = fw["final_rounds"][key]
            if fr and fr.get("status") == "pending":
                m = _find_match(fw, _int(fr.get("match_id")))
                if m and now >= ss:
                    _settle_match_locked(st, fw, data, m, ss)
                    won = _int(m.get("win_side")) == SIDE_BLUE
                    fr["status"] = "settled"
                    fr["win"] = bool(won)
                    changed = True
                    if rnd == DECL_ROUNDS and won:
                        if not fw.get("finals_done"):
                            fw["finals_done"] = True
                            fw["champion_uids"] = {"1": self_uid}
                            fw.setdefault("champion_like", {})
                            fw.setdefault("champion_total_like", {})
                            _add_event(fw, "notify_slg_3_league_champion_update",
                                       {"uids": [{"k": 1, "v": self_uid}]})
                            if not fw.get("champion_mail_sent"):
                                fw["champion_mail_sent"] = True
                                _add_mail_locked(
                                    st, fw, data, now, "SLG 3 League Champion",
                                    "Congratulations! You are the SLG 3 League champion.",
                                    [], second_type=354, allow_empty=True)
                            st.audit("slg3_league_champion", category="slg3_league",
                                     before={}, after={"uids": {"1": self_uid}})
                            _queue_update(fw, data, now, m)
                    elif not won:
                        fw["out_stage"] = STAGE_FINALS
                        _queue_update(fw, data, now, m)
                        break
    return changed


# ---------------------------------------------------------------------------
# rollover / ensure / payloads
# ---------------------------------------------------------------------------

def _mail_target_mails(data: dict) -> list:
    return (data.get("mail") or {}).get("mails") or []


def _rollover_locked(st, fw: dict, data: dict, now: int, tl: dict) -> dict:
    prev = {
        "season": _int(fw.get("season"), 1),
        "applied": bool(fw.get("applied")),
        "qualified": bool(fw.get("qualified")),
        "score": _int(fw.get("score")),
        "wins": _int(fw.get("wins")),
        "out_stage": _int(fw.get("out_stage")),
        "champion": fw.get("champion_uids") or {},
        "finished_ts": int(now),
    }
    new = _new_state(tl, data)
    new["formations"] = copy.deepcopy(fw.get("formations") or {})
    new["formation_extra_skill"] = copy.deepcopy(fw.get("formation_extra_skill") or {})
    hist = list(fw.get("history") or [])
    hist.append(prev)
    new["history"] = hist[-20:]
    data["slg3_league"] = new
    # season store limits reset (shop 2601: SLG 3 League store)
    shop = data.get("shop")
    if isinstance(shop, dict):
        buys = shop.get("buys")
        if isinstance(buys, dict):
            for k in [k for k in buys if str(k).startswith("2601:")]:
                buys.pop(k, None)
        fr = shop.get("first_refresh")
        if isinstance(fr, dict):
            fr.pop("2601", None)
    # personal rank reward mail (slg_3_league_rank_reward) for qualified ranks
    if prev["qualified"]:
        rank = 1 if prev["champion"].get("1") else 1
        row = None
        for r in config().get("rank_rewards") or []:
            rr = [_int(x) for x in (r.get("rank_range") or [])]
            if rr and rr[0] <= rank <= (rr[1] if len(rr) > 1 else rr[0]):
                row = r
                break
        if row:
            _mail_pairs_locked(
                st, new, data, now, "SLG 3 League Rank Reward",
                "Season %d final rank %d reward." % (prev["season"], rank),
                row.get("reward") or [], second_type=346)
            st.audit("slg3_league_rank_reward_mail", category="slg3_league",
                     before={}, after={"rank": rank, "season": prev["season"],
                                       "rewards": _pairs_to_rewards(row.get("reward") or [])})
    st.audit("slg3_league_season_rollover", category="slg3_league",
             before={"season": prev["season"]}, after=prev,
             detail={"new_season": _int(tl["season"])})
    # fresh init/info pushes for the new season (login replaces these anyway)
    events = list(new.get("events") or [])
    events.append({"name": "notify_slg_3_league_init",
                   "data": _init_payload(new, data, now)})
    if _task_open(tl):
        events.append({"name": "notify_slg_3_league_info_init",
                       "data": _info_init_payload(new, data, now)})
    new["events"] = events
    return new


def ensure_state(st, now: int | None = None) -> bool:
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        fw = data.get("slg3_league")
        if not isinstance(fw, dict) and _furnace_lv(data) < _level_require() \
                and not event_force.enabled(data):
            return False
        tl = timeline(data, now)
        if not isinstance(fw, dict):
            fw = _new_state(tl, data)
            data["slg3_league"] = fw
            st.audit("slg3_league_init", category="slg3_league",
                     before={}, after={"season": fw["season"],
                                       "cycle_start": fw["cycle_start"]})
            changed = True
        elif _int(fw.get("cycle_start")) != _int(tl["cycle_start"]):
            fw = _rollover_locked(st, fw, data, now, tl)
            changed = True
        if _ensure_shape(fw, data, now):
            changed = True
        tg = _task_group_for(data, now)
        if _int(fw.get("task_group")) != tg:
            fw["task_group"] = tg
            tk = fw.setdefault("tasks", {})
            tk["progress"] = {}
            tk["finishs"] = {}
            fw["task_announced"] = False
            if _task_open(tl):
                fw["task_announced"] = True
                _add_event(fw, "notify_slg_3_league_info_init",
                           _info_init_payload(fw, data, now))
            changed = True
        if _record_login_day_locked(st, fw, data, now):
            changed = True
        if _advance_locked(st, fw, data, now, tl):
            changed = True
        if _task_open(tl) and not fw.get("task_announced"):
            fw["task_announced"] = True
            _add_event(fw, "notify_slg_3_league_info_init",
                       _info_init_payload(fw, data, now))
            changed = True
        if changed:
            st.save()
    return changed


def _init_payload(fw: dict, data: dict, now: int) -> dict:
    tl = timeline(data, now)
    pl = {
        "start_ts": int(tl["cycle_start"]),
        "stage_ts": [int(x) for x in tl["stage_ts"]],
        "gid": GID,
        "season": _int(fw.get("season"), tl["season"]),
        "formation_prefab": _formation_prefab_list(fw),
        "is_apply": bool(fw.get("applied")),
        "manifesto": str(fw.get("manifesto") or ""),
        "manifesto_ts": _int(fw.get("manifesto_ts")),
        "gid_set": [{"k": GID, "v": True}],
        "out_stage": _int(fw.get("out_stage")),
        "reward_id": 1,
        "kids": [WORLD_KID],
        "fail_num": _int(fw.get("fail_num")),
        "qua_reward": [{"k": _int(k), "v": _int(v)}
                       for k, v in sorted((fw.get("qua_reward") or {}).items(),
                                          key=lambda kv: _int(kv[0]))],
        "match_result": [{"k": _int(k), "v": bool((fw.get("matches") or {})[str(k)].get("settled"))}
                         for k in (fw.get("match_order") or [])
                         if isinstance((fw.get("matches") or {}).get(str(k)), dict)],
        "match_result_map": [{"k": _int(k),
                              "v": _int((fw.get("matches") or {})[str(k)].get("win_side")) == SIDE_BLUE}
                             for k in (fw.get("match_order") or [])
                             if isinstance((fw.get("matches") or {}).get(str(k)), dict)
                             and (fw.get("matches") or {})[str(k)].get("settled")
                             and any(_int(s.get("uid")) == _uid(data)
                                     for s in ((fw.get("matches") or {})[str(k)].get("sides") or []))],
        "champion_like": [{"k": _int(k), "v": _int(v)}
                          for k, v in sorted((fw.get("champion_like") or {}).items(),
                                             key=lambda kv: _int(kv[0]))],
        "formation_power": _form_power_map(fw),
        "troop_limit": _form_limit_map(fw),
        "formation_extra_skill": _formation_extra_skill_list(fw),
    }
    mi = _latest_match(fw)
    if mi is not None:
        pl["match_info"] = _match_payload(mi)
    if isinstance(fw.get("qua_result"), dict):
        pl["qua_result"] = {"rank": _int(fw["qua_result"].get("rank")),
                            "score": _int(fw["qua_result"].get("score"))}
    cu = fw.get("champion_uids") or {}
    if cu:
        pl["champion_uids"] = [{"k": _int(k), "v": _int(v)}
                               for k, v in sorted(cu.items(), key=lambda kv: _int(kv[0]))]
    return pl


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    data = state.data if hasattr(state, "data") else state
    if not isinstance(data, dict) or not _natural(data):
        return []
    if _furnace_lv(data) < _level_require() and not event_force.enabled(data):
        return []
    now = _now() if now is None else int(now)
    if hasattr(state, "lock"):
        try:
            ensure_state(state, now)
        except Exception as e:  # noqa: BLE001
            print("[slg3_league init] ensure failed: %r" % (e,), flush=True)
            return []
    fw = data.get("slg3_league")
    if not isinstance(fw, dict):
        return []
    # login pushes carry the complete current state; drop queued event pushes
    if hasattr(state, "lock"):
        with state.lock:
            fw["events"] = []
            state.save()
    else:
        fw["events"] = []
    tl = timeline(data, now)
    pushes = [("notify_slg_3_league_init", _init_payload(fw, data, now))]
    if _task_open(tl):
        pushes.append(("notify_slg_3_league_info_init",
                       _info_init_payload(fw, data, now)))
    return pushes


def flush_events(srv, conn, st, now: int | None = None) -> bool:
    with st.lock:
        fw = st.data.get("slg3_league")
        if not isinstance(fw, dict):
            return False
        events = fw.get("events")
        if not isinstance(events, list) or not events:
            return False
        fw["events"] = []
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
    if not isinstance(data.get("slg3_league"), dict) \
            and _furnace_lv(data) < _level_require() and not event_force.enabled(data):
        return False
    try:
        ensure_state(st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[slg3_league tick] ensure failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False
    try:
        return flush_events(srv, conn, st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[slg3_league tick] flush failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return False


# ---------------------------------------------------------------------------
# request handlers
# ---------------------------------------------------------------------------

def _get_fw(st, data):
    return data.get("slg3_league") if isinstance(data.get("slg3_league"), dict) else None


def _h_apply(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        if _furnace_lv(data) < _level_require() and not event_force.enabled(data):
            return ok(code=_err("err_slg_3_league_level_not_enough", 40946))
        if tl["stage"] != STAGE_SIGNUP:
            return ok(code=_err("err_slg_3_league_stage_not_match", 40971))
        if fw.get("applied"):
            return ok(code=_err("err_slg_3_league_already_apply", 40970))
        before = {"applied": False, "reg_power": _int(fw.get("reg_power"))}
        fw["applied"] = True
        fw["apply_ts"] = int(now)
        fw["reg_power"] = _total_formation_power(fw)
        st.audit("slg3_league_apply", category="slg3_league", before=before,
                 after={"applied": True, "reg_power": fw["reg_power"]},
                 detail={"season": fw.get("season"), "apply_ts": int(now)})
        st.save()
        return ok(code=0)


def _h_save_formation(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        if _formation_locked(fw, tl, now):
            return ok(code=_err("err_slg_3_league_formation_locked", 40980))
        entries = _parse_save_entries((req or {}).get("formation_prefab"))
        if not entries:
            return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
        forms = copy.deepcopy(fw.get("formations") or {})
        touched = set()
        cap = _formation_capacity()
        for fid, pref in entries:
            if fid < 1 or fid > 3:
                return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            hp, dup_h = _norm_pairs(pref.get("hero_id"))
            if dup_h:
                return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            sol = pref.get("soldier_setting") if isinstance(pref.get("soldier_setting"), dict) else {}
            counts = {
                1: _int(sol.get("shield_count"), _int(sol.get("shield"))),
                2: _int(sol.get("spear_count"), _int(sol.get("spear"))),
                3: _int(sol.get("archer_count"), _int(sol.get("archer"))),
            }
            if any(v < 0 for v in counts.values()):
                return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            total = sum(counts.values())
            if "capacity" in sol:
                cap_client = _int(sol.get("capacity"), -1)
                if cap_client != total:
                    return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            hp_nz = [(k, v) for k, v in hp if v != 0]
            if total == 0 and not hp_nz:
                forms.pop(str(fid), None)
                touched.add(fid)
                continue
            if total <= 0 or len(hp_nz) != 3:
                return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            heroes = {}
            for pos, hid in hp_nz:
                if pos < 1 or pos > 3 or hid <= 0:
                    return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
                hs = _hero_snapshot(data, hid)
                if hs is None:
                    return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
                heroes[str(pos)] = hs
            if len(heroes) != 3:
                return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
            scaled = _scale_counts(counts, cap)
            soldier: dict[str, int] = {}
            for stype in (1, 2, 3):
                cnt = _int(scaled.get(stype))
                if cnt <= 0:
                    continue
                sid = _pick_soldier_id(data, stype)
                if sid <= 0:
                    return ok(code=E_COND)
                soldier[str(sid)] = _int(soldier.get(str(sid))) + cnt
            f = {"heroes": heroes, "soldier": soldier,
                 "power": _formation_power_of(heroes, soldier)}
            forms[str(fid)] = f
            touched.add(fid)
        # heroes must be unique across all 3 formations
        seen_h = {}
        for fid in (1, 2, 3):
            f = forms.get(str(fid))
            if not isinstance(f, dict):
                continue
            for pos, h in (f.get("heroes") or {}).items():
                hid = _int((h or {}).get("id"))
                if hid <= 0:
                    continue
                if hid in seen_h:
                    return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
                seen_h[hid] = (fid, pos)
        before = {"power": _form_power_map(fw), "fids": sorted(touched)}
        fw["formations"] = forms
        fw["formation_extra_skill"] = {}
        if fw.get("applied") and tl["stage"] <= STAGE_SIGNUP:
            fw["reg_power"] = _total_formation_power(fw)
        after = {"power": _form_power_map(fw)}
        st.audit("slg3_league_save_formation", category="slg3_league",
                 before=before, after=after,
                 detail={"fids": sorted(touched), "season": fw.get("season")})
        st.save()
        return _save_form_resp(fw)


def _h_swap_formation(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        if _formation_locked(fw, tl, now):
            return ok(code=_err("err_slg_3_league_formation_locked", 40980))
        a = _int((req or {}).get("formation_id_1"))
        b = _int((req or {}).get("formation_id_2"))
        if a < 1 or a > 3 or b < 1 or b > 3 or a == b:
            return ok(code=_err("err_slg_3_league_formation_pos_invalid", 40978))
        forms = copy.deepcopy(fw.get("formations") or {})
        fa = forms.pop(str(a), None)
        fb = forms.pop(str(b), None)
        if fb is not None:
            forms[str(a)] = fb
        if fa is not None:
            forms[str(b)] = fa
        before = {"power": _form_power_map(fw)}
        fw["formations"] = forms
        if fw.get("applied") and tl["stage"] <= STAGE_SIGNUP:
            fw["reg_power"] = _total_formation_power(fw)
        st.audit("slg3_league_swap_formation", category="slg3_league",
                 before=before, after={"power": _form_power_map(fw)},
                 detail={"a": a, "b": b, "season": fw.get("season")})
        st.save()
        return _save_form_resp(fw)


def _manifesto_check(text) -> int:
    t = str(text or "").strip()
    if len(t) < 3 or len(t) > 30:
        return _err("err_slg_3_league_manifesto_len_err", 40943)
    for ch in t:
        o = ord(ch)
        if o < 0x20 or o == 0x7F or ch in "\u200b\u200c\u200d\ufeff":
            return _err("err_slg_3_league_manifesto_character_err", 40944)
    low = t.lower()
    if any(w in low for w in BANNED_WORDS):
        return _err("err_slg_3_league_manifesto_illegal", 40945)
    return 0


def _h_check_manifesto(srv, conn, name, req):
    return ok(code=_manifesto_check((req or {}).get("manifesto")))


def _h_check_champion_manifesto(srv, conn, name, req):
    return ok(code=_manifesto_check((req or {}).get("manifesto")))


def _h_set_manifesto(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        if not fw.get("applied"):
            return ok(code=_err("err_slg_3_league_not_apply", 40956))
        ban_ts = _int(fw.get("manifesto_ban_ts"))
        if ban_ts > now:
            return ok(code=_err("err_slg_3_league_manifesto_ban_ts", 40948),
                      ban_ts=ban_ts)
        text = str((req or {}).get("manifesto") or "").strip()
        code = _manifesto_check(text)
        if code != 0:
            return ok(code=code)
        if text == str(fw.get("manifesto") or ""):
            return ok(code=_err("err_slg_3_league_manifesto_same", 40949))
        last = _int(fw.get("manifesto_ts"))
        if last and now - last < _int(_cfgc().get("declaration_cd"), 300):
            return ok(code=_err("err_slg_3_league_manifesto_cd", 40947))
        before = {"manifesto": fw.get("manifesto"), "manifesto_ts": last}
        fw["manifesto"] = text
        fw["manifesto_ts"] = int(now)
        st.audit("slg3_league_set_manifesto", category="slg3_league",
                 before=before, after={"manifesto": text, "manifesto_ts": int(now)})
        st.save()
        return ok(code=0, manifesto_ts=int(now))


def _h_set_champion_manifesto(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        if _int((fw.get("champion_uids") or {}).get("1")) != _uid(data) or \
                not (fw.get("champion_uids") or {}).get("1"):
            return ok(code=_err("err_slg_3_league_not_champion", 40968))
        tl = timeline(data, now)
        if tl["stage"] != STAGE_DISPLAY:
            return ok(code=_err("err_slg_3_league_not_in_display_stage", 40963))
        ban_ts = _int(fw.get("champion_manifesto_ban_ts"))
        if ban_ts > now:
            return ok(code=_err("err_slg_3_league_manifesto_ban_ts", 40948),
                      ban_ts=ban_ts)
        text = str((req or {}).get("manifesto") or "").strip()
        code = _manifesto_check(text)
        if code != 0:
            return ok(code=code)
        if text == str(fw.get("champion_manifesto") or ""):
            return ok(code=_err("err_slg_3_league_manifesto_same", 40949))
        last = _int(fw.get("champion_manifesto_ts"))
        if last and now - last < _int(_cfgc().get("declaration_cd"), 300):
            return ok(code=_err("err_slg_3_league_manifesto_cd", 40947))
        before = {"champion_manifesto": fw.get("champion_manifesto"),
                  "champion_manifesto_ts": last}
        fw["champion_manifesto"] = text
        fw["champion_manifesto_ts"] = int(now)
        st.audit("slg3_league_set_champion_manifesto", category="slg3_league",
                 before=before, after={"champion_manifesto": text,
                                       "champion_manifesto_ts": int(now)})
        st.save()
        return ok(code=0, manifesto_ts=int(now))


def _valid_gid(gid_raw) -> bool:
    gid = _int(gid_raw, GID)
    return gid in (0, GID)


def _h_get_rank(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_gid_err", 40974))
        rt = _int((req or {}).get("rank_type"), 1)
        if rt not in (1, 2):
            return ok(code=E_COND)
        if not fw.get("applied"):
            return ok(code=0, list_data=[], self_rank=-1)
        q_wins = 0
        total_wins = 0
        for mid in fw.get("match_order") or []:
            m = (fw.get("matches") or {}).get(str(mid))
            if not isinstance(m, dict) or not m.get("settled"):
                continue
            own = next((s for s in (m.get("sides") or [])
                        if _int(s.get("uid")) == _uid(data)), None)
            if own is None:
                continue
            won = _int(m.get("win_side")) == _int(own.get("side"))
            if won:
                total_wins += 1
                if _int(m.get("stage")) == STAGE_QUALIFIERS:
                    q_wins += 1
        power = _int(fw.get("reg_power")) or _total_formation_power(fw)
        val = [q_wins if rt == 1 else total_wins, _int(fw.get("score")), power]
        rd = {"key": _uid(data), "value": val}
        return ok(code=0, list_data=[rd], self_rank=1, self_rank_data=rd)


def _h_get_match_info(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_match_gid_err", 40937))
        mid = _int((req or {}).get("match_id"))
        m = _find_match(fw, mid)
        if m is None:
            return ok(code=_err("err_slg_3_league_match_not_found", 40932))
        return ok(code=0, match_info=_match_payload(m))


def _h_schedule(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_gid_err", 40974))
        stage = _int((req or {}).get("stage"))
        if stage not in (STAGE_KNOCKOUT, STAGE_FINALS):
            return ok(code=_err("err_slg_3_league_stage_not_match", 40971))
        pos_players = []
        if stage == STAGE_KNOCKOUT and fw.get("qualified"):
            pos_players.append({"pos": 1, "uid": _uid(data)})
        elif stage == STAGE_FINALS and fw.get("in_finals"):
            pos_players.append({"pos": 1, "uid": _uid(data)})
        results = []
        for row in config().get("match_plan") or []:
            if _int(row.get("stage")) != stage:
                continue
            mid = _int(row.get("id"))
            m = _find_match(fw, mid)
            if isinstance(m, dict) and m.get("settled"):
                w = _int((fw.get("match_winners") or {}).get(str(mid)),
                         _int(m.get("win_side")))
                if w in (SIDE_BLUE, SIDE_RED):
                    results.append({"match_id": mid, "winner": w})
        return ok(code=0, pos_players=pos_players, match_results=results)


def _h_get_player_info(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        uid = _int((req or {}).get("uid"))
        if uid not in (0, _uid(data)):
            return ok(code=_err("err_slg_3_league_player_not_found", 40958))
        power = _total_formation_power(fw) or _int(fw.get("reg_power"))
        return ok(code=0, power=power, manifesto=str(fw.get("manifesto") or ""),
                  init_kid=WORLD_KID)


def _champion_rank_maps(fw: dict) -> tuple[list[dict], list[dict]]:
    cu = fw.get("champion_uids") or {}
    like = fw.get("champion_like") or {}
    tot = fw.get("champion_total_like") or {}
    nums = []
    totals = []
    for k in sorted(cu.keys(), key=lambda x: _int(x)):
        rank = _int(k)
        nums.append({"k": rank, "v": _int(like.get(str(rank)))})
        totals.append({"k": rank, "v": _int(tot.get(str(rank)))})
    return nums, totals


def _h_get_champion_info(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_gid_err", 40974))
        cu = fw.get("champion_uids") or {}
        if not cu.get("1"):
            return ok(code=_err("err_slg_3_league_champion_not_set", 40975))
        uids = [{"k": _int(k), "v": _int(v)}
                for k, v in sorted(cu.items(), key=lambda kv: _int(kv[0]))]
        nums, totals = _champion_rank_maps(fw)
        total_wins = 0
        for mid in fw.get("match_order") or []:
            m = (fw.get("matches") or {}).get(str(mid))
            if isinstance(m, dict) and m.get("settled"):
                own = next((s for s in (m.get("sides") or [])
                            if _int(s.get("uid")) == _uid(data)), None)
                if own is not None and _int(m.get("win_side")) == _int(own.get("side")):
                    total_wins += 1
        win_nums = [{"k": _int(k), "v": total_wins if _int(v) == _uid(data) else 0}
                    for k, v in cu.items()]
        score_nums = [{"k": _int(k), "v": _int(fw.get("score"))} for k in cu.keys()]
        init_kids = [{"k": _int(k), "v": WORLD_KID} for k in cu.keys()]
        out = ok(code=0, uids=uids, nums=nums, total_nums=totals,
                 win_nums=win_nums, score_nums=score_nums, init_kids=init_kids)
        if fw.get("champion_manifesto"):
            out["manifesto"] = str(fw.get("champion_manifesto"))
        return out


def _h_like(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        # client IsCanOpenCompetitionPublish: publish window + champion set
        if not (tl["cycle_start"] + 558000 <= now < tl["cycle_end"]):
            return ok(code=_err("err_slg_3_league_not_in_display_stage", 40963))
        cu = fw.get("champion_uids") or {}
        if not cu.get("1"):
            return ok(code=_err("err_slg_3_league_like_champion_not_set", 40965))
        rank = _int((req or {}).get("rank"))
        if rank not in (1, 2, 3):
            return ok(code=_err("err_slg_3_league_like_remote_err", 40966))
        target = _int(cu.get(str(rank)))
        if target <= 0:
            return ok(code=_err("err_slg_3_league_like_data_query_err", 40967))
        if target == _uid(data):
            return ok(code=_err("err_slg_3_league_champion_like_self", 40976))
        like = fw.setdefault("champion_like", {})
        total_my = sum(_int(v) for v in like.values())
        limit = _int(_cfgc().get("like_num"), 3)
        if total_my >= limit:
            return ok(code=_err("err_slg_3_league_like_max_count", 40964))
        like[str(rank)] = _int(like.get(str(rank))) + 1
        tot = fw.setdefault("champion_total_like", {})
        tot[str(rank)] = _int(tot.get(str(rank))) + 1
        pairs = _cfgc().get("like_reward") or [100003, 1]
        flat = [pairs] if pairs and not isinstance(pairs[0], (list, tuple)) else pairs
        if isinstance(flat, list) and flat and isinstance(flat[0], (list, tuple)):
            grant = flat
        else:
            grant = [[_int(flat[0]), _int(flat[1])]]
        _grant_pairs_locked(st, fw, grant, "slg3_league_like_reward")
        nums, totals = _champion_rank_maps(fw)
        st.audit("slg3_league_like", category="slg3_league",
                 before={"likes": total_my}, after={"rank": rank, "likes": total_my + 1},
                 detail={"target_uid": target})
        st.save()
        return ok(code=0, nums=nums, total_nums=totals)


def _h_get_match_result(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        uid = _int((req or {}).get("uid"))
        if uid not in (0, _uid(data)):
            return ok(code=0, match_results=[])
        if (req or {}).get("gid") not in (None, 0) and not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_gid_err", 40974))
        order = [_int(x) for x in (fw.get("match_order") or [])]
        last = _int((req or {}).get("last_match_id"))
        if last:
            if last in order:
                order = order[order.index(last) + 1:]
            else:
                order = []
        out = []
        for mid in order:
            m = (fw.get("matches") or {}).get(str(mid))
            if isinstance(m, dict):
                out.append(_match_payload(m))
        return ok(code=0, match_results=out)


def _h_get_battle_result_overview(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_match_gid_err", 40937))
        mid = _int((req or {}).get("match_id"))
        m = _find_match(fw, mid)
        if m is None:
            return ok(code=_err("err_slg_3_league_match_not_found", 40932))
        gidx = _int((req or {}).get("game_idx"), 1)
        g = (m.get("games") or {}).get(str(gidx))
        ov = g.get("overview") if isinstance(g, dict) else None
        if not isinstance(ov, dict) or not ov:
            return ok(code=_err("err_slg_3_league_battle_report_overview_not_found", 40961))
        return ok(code=0, overview=ov)


def _encode_battle_report(srv, payload: dict) -> bytes:
    try:
        if hasattr(srv, "c2s"):
            return bytes(srv.c2s.encode("battle_report", payload))
        import mock_server as _ms
        c2s, _s2c = _ms.load_schemas()
        return bytes(c2s.encode("battle_report", payload))
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[slg3_league battle_report] encode failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
        return b""


def _report_payload(fw: dict, mid: int, gidx: int, ridx: int) -> dict | None:
    m = _find_match(fw, mid)
    if not isinstance(m, dict):
        return None
    g = (m.get("games") or {}).get(str(gidx))
    if not isinstance(g, dict):
        return None
    rep = (g.get("reports") or {}).get(str(ridx))
    return rep if isinstance(rep, dict) else None


def _h_get_battle_report(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        mid = _int((req or {}).get("match_id"))
        if _find_match(fw, mid) is None:
            return ok(code=_err("err_slg_3_league_match_not_found", 40932))
        gidx = _int((req or {}).get("game_idx"), 1)
        ridx = _int((req or {}).get("round_idx"), 1)
        rep = _report_payload(fw, mid, gidx, ridx)
        if rep is None:
            return ok(code=_err("err_slg_3_league_battle_report_not_found", 40960))
        detail = _encode_battle_report(srv, rep)
        if not detail:
            return ok(code=_err("err_slg_3_league_battle_report_not_found", 40960))
        return ok(code=0, detail=detail)


def _parse_share_key(key: str) -> tuple[int, int, int] | None:
    s = str(key or "").strip()
    if s.startswith("slg3:"):
        s = s[5:]
    parts = s.split(":")
    if len(parts) != 3:
        parts = s.split("_")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None


def _h_share_report_detail(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        parsed = _parse_share_key((req or {}).get("share_key"))
        if parsed is None:
            return ok(code=_err("err_slg_3_league_battle_report_not_shared", 40977))
        mid, gidx, ridx = parsed
        rep = _report_payload(fw, mid, gidx, ridx)
        if rep is None:
            return ok(code=_err("err_slg_3_league_battle_report_not_found", 40960))
        detail = _encode_battle_report(srv, rep)
        if not detail:
            return ok(code=_err("err_slg_3_league_battle_report_not_found", 40960))
        return ok(code=0, detail=detail)


def _h_get_all_qua_win_reward(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        if not fw.get("applied"):
            return ok(code=_err("err_slg_3_league_not_apply", 40956))
        tl = timeline(data, now)
        if tl["stage"] < STAGE_QUALIFIERS:
            return ok(code=_err("err_slg_3_league_stage_not_match", 40971))
        qr = fw.get("qua_reward") or {}
        won_rounds = []
        for rnd in range(1, QUAL_ROUNDS + 1):
            rec = (fw.get("qual_rounds") or {}).get(str(rnd))
            if not isinstance(rec, dict) or rec.get("status") != "settled" or not rec.get("win"):
                continue
            mid = _int(rec.get("match_id"))
            if _int(qr.get(str(mid))) == 1:
                continue
            won_rounds.append((rnd, mid))
        if not won_rounds:
            return ok(code=_err("err_slg_3_league_qualifiers_win_reward_already_get", 40973))
        merged: dict[int, int] = {}
        order: list[int] = []
        ids = []
        pqr_list = config().get("pq_rewards") or []
        for rnd, mid in won_rounds:
            row = pqr_list[rnd - 1] if 0 <= rnd - 1 < len(pqr_list) else {}
            for pid, cnt in row.get("victory_reward") or []:
                pid, cnt = _int(pid), _int(cnt)
                if pid <= 0 or cnt <= 0:
                    continue
                if pid not in merged:
                    order.append(pid)
                    merged[pid] = 0
                merged[pid] += cnt
            fw.setdefault("qua_reward", {})[str(mid)] = 1
            ids.append(mid)
        grant = [[pid, merged[pid]] for pid in order]
        _grant_pairs_locked(st, fw, grant, "slg3_league_qual_win_reward")
        st.audit("slg3_league_qual_win_reward", category="slg3_league",
                 before={"qua_reward": {str(m): _int((fw.get("qua_reward") or {}).get(str(m)))
                                        for m in ids}},
                 after={"claimed": ids, "reward": grant},
                 detail={"season": fw.get("season")})
        st.save()
        return ok(code=0,
                  reward=[{"k": pid, "v": merged[pid]} for pid in order],
                  match_id_set=[{"k": mid, "v": True} for mid in ids])


def _h_get_kids(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        if not _valid_gid((req or {}).get("gid")):
            return ok(code=_err("err_slg_3_league_gid_err", 40974))
        return ok(code=0, kids=[WORLD_KID])


def _h_get_task_reward(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        if not _task_open(tl):
            return ok(code=_err("err_slg_3_league_task_not_init", 40942))
        tid = _int((req or {}).get("task_id"))
        t = _task_by_id(tid)
        if not t or _int(t.get("task_group")) != _int(fw.get("task_group")):
            return ok(code=_err("err_slg_3_league_task_not_init", 40942))
        tk = fw.setdefault("tasks", {"progress": {}, "finishs": {}, "login_days": []})
        if (tk.get("finishs") or {}).get(str(tid)):
            return ok(code=E_COND)
        prog = _int((tk.get("progress") or {}).get(str(tid)))
        if prog < _int(t.get("num")):
            return ok(code=E_COND)
        pairs = t.get("reward") or []
        _grant_pairs_locked(st, fw, pairs, "slg3_league_task_reward")
        tk.setdefault("finishs", {})[str(tid)] = True
        st.audit("slg3_league_task_claim", category="slg3_league",
                 before={"progress": prog, "finishs": False},
                 after={"finishs": True, "reward": pairs},
                 detail={"task_id": tid, "season": fw.get("season")})
        st.save()
        return ok(code=0)


def _guess_open_for_bet(tl: dict, fw: dict) -> bool:
    return (STAGE_KNOCKOUT <= tl["stage"] <= STAGE_FINALS
            and tl["now"] < tl["cycle_start"] + 558000)


def _guess_eligible(fw: dict, tl: dict, now: int) -> list[dict]:
    out = []
    for mid in fw.get("match_order") or []:
        m = (fw.get("matches") or {}).get(str(mid))
        if not isinstance(m, dict):
            continue
        if _int(m.get("stage")) not in (STAGE_KNOCKOUT, STAGE_FINALS):
            continue
        if m.get("settled"):
            continue
        rs = _round_start(tl, _int(m.get("stage")), _int(m.get("round")))
        if now >= rs:
            continue
        real = [s for s in (m.get("sides") or [])
                if _int(s.get("uid")) > 0 and not s.get("empty")]
        if len(real) >= 2:
            out.append(m)
    return out


def _h_guess_get_info(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        ids = [_int(x) for x in ((req or {}).get("matches") or []) if _int(x) > 0]
        fw_matches = fw.get("matches") or {}
        if ids:
            infos = []
            for mid in ids:
                m = fw_matches.get(str(mid))
                if not isinstance(m, dict):
                    return ok(code=_err("err_slg_3_league_match_not_found", 40932))
                infos.append(_guess_info_payload(fw, m))
            self_info = [_guess_result_payload(b) for b in (fw.get("bets") or {}).values()
                         if isinstance(b, dict) and _int(b.get("match_id")) in ids]
        else:
            elig = _guess_eligible(fw, tl, now) if _guess_open_for_bet(tl, fw) else []
            infos = [_guess_info_payload(fw, m) for m in elig]
            self_info = [_guess_result_payload(b) for b in (fw.get("bets") or {}).values()
                         if isinstance(b, dict)]
        return ok(code=0, infos=infos, self_info=self_info)


def _h_guess_add(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        if not _guess_open_for_bet(tl, fw):
            return ok(code=_err("err_slg_3_league_guess_stage_err", 40938))
        mid = _int((req or {}).get("match_id"))
        m = _find_match(fw, mid)
        if m is None:
            return ok(code=_err("err_slg_3_league_match_not_found", 40932))
        side = _int((req or {}).get("side"))
        if side not in (SIDE_BLUE, SIDE_RED):
            return ok(code=_err("err_slg_3_league_guess_side_err", 40936))
        num = _int((req or {}).get("num"))
        gcfg = config().get("guess") or {}
        bmin = _int(gcfg.get("bet_mininum"), 1)
        bmax = _int(gcfg.get("bet_max"), 200)
        blimit = _int(gcfg.get("bet_limit"), 5)
        if num < bmin:
            return ok(code=_err("err_slg_3_league_guess_num_err", 40930))
        if num > bmax:
            return ok(code=_err("err_slg_3_league_guess_num_max", 40931))
        rs = _round_start(tl, _int(m.get("stage")), _int(m.get("round")))
        if now >= rs:
            return ok(code=_err("err_slg_3_league_guess_match_stage_err", 40934))
        if any(_int(s.get("uid")) == _uid(data) and _int(s.get("uid")) > 0
               for s in (m.get("sides") or [])):
            return ok(code=_err("err_slg_3_league_guess_self_err", 40940))
        real = [s for s in (m.get("sides") or [])
                if _int(s.get("uid")) > 0 and not s.get("empty")]
        if len(real) < 2:
            return ok(code=_err("err_slg_3_league_guess_remote_err", 40939))
        bets = fw.setdefault("bets", {})
        cur = bets.get(str(mid))
        if isinstance(cur, dict):
            if _int(cur.get("side")) != side:
                return ok(code=_err("err_slg_3_league_guess_side_err", 40936))
            if _int(cur.get("num")) + num > bmax:
                return ok(code=_err("err_slg_3_league_guess_num_max", 40931))
        else:
            active_n = sum(1 for b in bets.values()
                           if isinstance(b, dict) and not b.get("canceled"))
            if active_n >= blimit:
                return ok(code=_err("err_slg_3_league_guess_limit_reached", 40935))
        bet_item = _int(gcfg.get("bet_item"), 700101)
        need_bal = st.item_count(bet_item)
        if need_bal < num:
            return ok(code=E_ITEM)
        bal_before = need_bal
        st.add_item(bet_item, -num)
        if isinstance(cur, dict):
            cur["num"] = _int(cur.get("num")) + num
            cur["last_add_ts"] = int(now)
        else:
            cur = {"match_id": int(mid), "side": side, "num": int(num),
                   "profit": 0, "reward": False, "bet_ts": int(now),
                   "last_add_ts": int(now)}
            bets[str(mid)] = cur
        st.audit("slg3_league_guess_add", category="slg3_league",
                 before={"item": bet_item, "count": bal_before},
                 after={"item": bet_item, "count": bal_before - num,
                        "bet": _guess_result_payload(cur)},
                 detail={"match_id": mid, "side": side, "num": num})
        st.save()
        return ok(code=0, info=_guess_info_payload(fw, m))


def _h_guess_cancel(srv, conn, name, req):
    st = srv.state
    data = st.data
    now = _now()
    with st.lock:
        fw = _get_fw(st, data)
        tl = timeline(data, now)
        mid = _int((req or {}).get("match_id"))
        b = (fw.get("bets") or {}).get(str(mid))
        if not isinstance(b, dict) or b.get("reward"):
            return ok(code=_err("err_slg_3_league_guess_not_found", 40984))
        m = _find_match(fw, mid)
        if not isinstance(m, dict):
            return ok(code=_err("err_slg_3_league_match_not_found", 40932))
        rs = _round_start(tl, _int(m.get("stage")), _int(m.get("round")))
        if now >= rs:
            return ok(code=_err("err_slg_3_league_guess_cancel_match_started", 40982))
        if now - _int(b.get("bet_ts")) < _int(_cfgc().get("bet_interval"), 300):
            return ok(code=_err("err_slg_3_league_guess_cancel_cd", 40983))
        bet_item = _int((config().get("guess") or {}).get("bet_item"), 700101)
        num = _int(b.get("num"))
        bal_before = st.item_count(bet_item)
        st.add_item(bet_item, num)
        fw["bets"].pop(str(mid), None)
        st.audit("slg3_league_guess_cancel", category="slg3_league",
                 before={"bet": _guess_result_payload(b), "item": bet_item,
                         "count": bal_before},
                 after={"item": bet_item, "count": bal_before + num},
                 detail={"match_id": mid, "refund": num})
        st.save()
        return ok(code=0, info=_guess_info_payload(fw, m))


def _h_guess_get_history(srv, conn, name, req):
    st = srv.state
    data = st.data
    with st.lock:
        fw = _get_fw(st, data)
        rows = [b for b in (fw.get("bets") or {}).values() if isinstance(b, dict)]
        rows.sort(key=lambda b: (_int(b.get("match_id")), _int(b.get("bet_ts"))))
        return ok(code=0, infos=[_guess_result_payload(b) for b in rows])


_HANDLERS = {
    "req_slg_3_league_apply": _h_apply,
    "req_slg_3_league_save_formation": _h_save_formation,
    "req_slg_3_league_set_manifesto": _h_set_manifesto,
    "req_slg_3_league_get_rank": _h_get_rank,
    "req_slg_3_league_get_match_info": _h_get_match_info,
    "req_slg_3_league_schedule": _h_schedule,
    "req_slg_3_league_check_manifesto": _h_check_manifesto,
    "req_slg_3_league_get_player_info": _h_get_player_info,
    "req_slg_3_league_like": _h_like,
    "req_slg_3_league_get_champion_info": _h_get_champion_info,
    "req_slg_3_league_get_match_result": _h_get_match_result,
    "req_slg_3_league_get_battle_result_overview": _h_get_battle_result_overview,
    "req_slg_3_league_get_battle_report": _h_get_battle_report,
    "req_slg_3_league_check_champion_manifesto": _h_check_champion_manifesto,
    "req_slg_3_league_set_champion_manifesto": _h_set_champion_manifesto,
    "req_slg_3_league_get_all_qua_win_reward": _h_get_all_qua_win_reward,
    "req_slg_3_league_get_kids": _h_get_kids,
    "req_slg_3_league_share_report_detail": _h_share_report_detail,
    "req_slg_3_league_swap_formation": _h_swap_formation,
    "req_slg_3_league_guess_add": _h_guess_add,
    "req_slg_3_league_guess_get_info": _h_guess_get_info,
    "req_slg_3_league_guess_get_history": _h_guess_get_history,
    "req_slg_3_league_get_task_reward": _h_get_task_reward,
    "req_slg_3_league_guess_cancel": _h_guess_cancel,
}


def _legacy(name: str, srv, conn, req):
    fn = _ORIG.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    if name in CHEAT_NAMES:
        return ok(code=0)
    return ok(code=E_COND)


def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    data = st.data
    req = req or {}
    now = _now()
    if not _natural(data):
        return _legacy(name, srv, conn, req)
    if name in CHEAT_NAMES:
        return ok(code=E_COND)
    if _furnace_lv(data) < _level_require() and not event_force.enabled(data):
        if name == "req_slg_3_league_apply":
            return ok(code=_err("err_slg_3_league_level_not_enough", 40946))
        return ok(code=E_COND)
    try:
        ensure_state(st, now)
    except Exception as e:  # noqa: BLE001
        try:
            srv.log("[slg3_league ensure] failed: %r" % (e,))
        except Exception:  # noqa: BLE001
            pass
    try:
        if _get_fw(st, data) is None:
            return ok(code=E_COND)
        fn = _HANDLERS.get(name)
        if fn is None:
            return ok(code=E_COND)
        return fn(srv, conn, name, req)
    finally:
        try:
            flush_events(srv, conn, st, now)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[slg3_league flush] failed: %r" % (e,))
            except Exception:  # noqa: BLE001
                pass


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in (REQ_NAMES + CHEAT_NAMES):
    if _n in features.HANDLERS or _n in _ORIG or _n.startswith("req_slg_3_league_") \
            or _n in CHEAT_NAMES or _n.startswith("req_cheat_slg_3_league") \
            or _n == "req_cheat_send_slg_3_league_mail":
        features.HANDLERS[_n] = _make_handler(_n)
