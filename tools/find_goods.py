"""Find Goods / FindingGame (activity_type 2967, main 2967001).

Config: tools/find_goods_config.json (tools/gen_find_goods_config.py).

Client evidence: FindingGameCtrl/Helper/Read/Data/TimeData/RankData,
FindingGameDefine, find_config/chapter/stage/level/map/map_item/grade/
two_config/two_reward/preview/rule/imag_rule/quick_chat/daliy_task,
basic_task_config category 46, item_config, errcode 40721..40790.

Solo core (2867001 / team 2968001 / level pass 2904008):
  * schedule (estimated): 28-day cycle offset 24 -> cycle days 25..27
    (259200 s = prefab duration) + 600 s grace; warzone_day = server day;
    stage band thresholds 1/83/225/323/701, active stage_id 1 of the band
    (chapters 101..110 / 201..210 / 301..310 / 401..410 / 501..510).
  * state: energy 814 (initial 20), chapters progress pool, active chapter,
    level scene, progress {progress_num, received_grade, received_infinite},
    daily tasks (category 46, UTC reset).
  * req_find_goods_start_chapter 20931: chapter in active group + unlocked
    (first of group or previous chapter pass_all), deducts cost_energy,
    starts chapter at level 1.
  * req_find_goods_scene_start 20932 {id, chapter_level}: requires started
    chapter (40724), no scene (40725), level == chapter_level (40723);
    targets = old_item_number sampled from the chapter pool + new items
    from new_item_number [difficulty, count] pairs (estimated); scene has a
    random xxx_key used by the client HMAC token.
  * req_find_goods_scene_time_begin 20950: stop_ts = now +
    level_challenge_time; second call -> 40739.
  * req_find_goods_scene_mark 20933: token must equal
    base64(hmac_sha1(xxx_key, "<item_id>&<time>")) else 40776 cheat; before
    begin -> 40738, after stop_ts -> 40727, punish -> 40728, all marked ->
    40772, wrong/unmarked item -> 40729 (every 2 wrong marks -> 4 s punish);
    marks target, daily task type 238 +1.
  * req_find_goods_scene_tip 20947: uses free_prompt (40779 when 0), one tip
    at a time (40734); sets tip_item_id.
  * req_find_goods_over_option 20946: option 0 = abandon/fail chapter
    (return_energy back to energy, chapter reset); option 1 = revive after
    time over (extra_time_cnt +1, stop_ts 0) else 40733.
  * req_find_goods_settle 20957: all targets marked else 40775; grants level
    show_rewards via experts._grant_pairs, adds chapter file_experience to
    progress_num; next level or chapter pass (file_rewards, pass_all).
  * rewards: progress_grade_reward 20945 (next grade stra_progress <=
    progress_num, else 40767/40766), progress_infinite_receive 20955
    (floor((progress_num - 76300) / 2800) count, infinite_rewards each,
    else 40768), task_reward 20951 (completed unclaimed tasks in
    quest_id_list), daily_score_reward 20944 (2-player daily score -> 40773
    without a team score).
  * req_find_goods_quick_pass 20960: quick_cost (814 + 620287) passes the
    started chapter directly (file_rewards + file_experience).
  * req_find_goods_exchange 20961: energy exchange [814,1,620287,5]:
    count energy for 5*count Dreambell 620287, limit exchange_limit 200
    (40787/40788, 51).
  * req_find_goods_quick_chat 20958, rank_info 20956 (single real account ->
    empty list, self_rank -1), update_find_goods_server_time 20959.
  * 2-player (team 2968001): no fake second player; create_room/match/join
    and room scene calls return explicit errors (40744/40736/40745/40762...)
    and challenge_records returns an empty list.
  * init_pushes read-only: notify_find_goods_act_info for 2967001, 2968001,
    2904008 + notify_find_goods_common for 2967001 during the window.
  * Expiry at real_end_ts: unclaimed completed daily tasks are mailed with
    task_mail_id 10335, history + find_goods_expire audit.

Legacy non-natural accounts delegate all requests to captured handlers.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "find_goods"
MAIN_ID = 2967001
TEAM_ID = 2968001
PASS_ID = 2904008
ACT_IDS = (MAIN_ID, TEAM_ID, PASS_ID)
D = 86400
ENERGY = 814
CURRENCY = 620287
EXP_RES = 813

# errors
E_ACTIVE = 40722
E_CONF = 40723
E_CH_NOT_START = 40724
E_CH_IN_SCENE = 40725
E_NO_SCENE = 40726
E_SCENE_OVER = 40727
E_PUNISH = 40728
E_NOT_TARGET = 40729
E_ALL_PASS = 40732
E_CANT_OVER = 40733
E_HAS_TIP = 40734
E_NO_TIP = 40735
E_NOT_BEGIN = 40738
E_HAS_BEGIN = 40739
E_DAILY = 40773
E_NOT_ENERGY = 40771
E_HAS_OVER = 40772
E_ALL_FOUND = 40775
E_CHEAT = 40776
E_NO_FREE_PROMPT = 40779
E_FAST_LOCKED = 40785
E_QUICK_COST = 40786
E_EX_REACH = 40787
E_EX_OVER = 40788
E_NOT_ALL_FOUND = 40775
E_GRADE_RECEIVED = 40766
E_GRADE_NOT_REACH = 40767
E_INF_EMPTY = 40768
E_NO_TASK = 40769
E_COND = 3503
E_ITEM = 51
# team mode (explicit errors: no fake second player)
E_MATCH_FAIL = 40736
E_MATCH_ERR = 40743
E_CREATE_ROOM = 40744
E_ROOM_NOT_EXIST = 40745
E_NOT_ROOM_MEMBER = 40749
E_ROOM_SCENE = 40762
E_TEAM_TYPE = 40783

# Requests still served during the 600 s grace window [end_ts, real_end_ts) so an
# in-progress single-player scene can be revived and settled (the client keeps
# the scene until activity close time = end_ts + duration[2]).
GRACE_OK = (
    "req_find_goods_scene_mark", "req_find_goods_scene_time_begin",
    "req_find_goods_scene_tip", "req_find_goods_over_option",
    "req_find_goods_settle",
)

REQ_NAMES = (
    "req_find_goods_start_chapter", "req_find_goods_scene_start", "req_find_goods_scene_mark",
    "req_find_goods_match", "req_find_goods_match_cancel", "req_find_goods_create_room",
    "req_find_goods_dissolve_room", "req_find_goods_room_ready", "req_find_goods_join_room",
    "req_find_goods_challenge_records", "req_find_goods_room_scene_start",
    "req_find_goods_room_scene_enter_confirm", "req_find_goods_room_scene_mark",
    "req_find_goods_daily_score_reward", "req_find_goods_progress_grade_reward",
    "req_find_goods_over_option", "req_find_goods_scene_tip", "req_find_goods_out_room",
    "req_find_goods_remove_room_member", "req_find_goods_scene_time_begin",
    "req_find_goods_task_reward", "req_find_goods_room_unready", "req_find_goods_room_enter",
    "req_find_goods_progress_infinite_receive", "req_find_goods_rank_info",
    "req_find_goods_settle", "req_find_goods_quick_chat", "req_update_find_goods_server_time",
    "req_find_goods_quick_pass", "req_find_goods_exchange", "req_find_goods_solo_enter",
)

_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_RNG = random.Random()
_CFG: dict | None = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "find_goods_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[find_goods] config load failed: %r" % (e,), flush=True)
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
        return default


def _natural(data: dict) -> bool:
    return bool(data.get("natural_start"))


def _uid(data: dict) -> int:
    return _int(data.get("uid"), 1)


def _utc_day(now: int) -> int:
    return int(now) // D


def _anchor(data: dict, now: int) -> int:
    created = _int(data.get("created"), now)
    return created - (created % D)


def _server_day(data: dict, now: int) -> int:
    return max(1, (int(now) - _anchor(data, now)) // D + 1)


def _chapters() -> dict:
    return config().get("chapters") or {}


def _levels() -> dict:
    return config().get("levels") or {}


def _level_for(chapter_id: int, front: int) -> dict | None:
    for lv in _levels().values():
        if _int(lv.get("belong_chapter")) == _int(chapter_id) and _int(lv.get("front_level")) == _int(front):
            return lv
    return None


def _chapter_levels(chapter_id: int) -> list[dict]:
    out = [lv for lv in _levels().values() if _int(lv.get("belong_chapter")) == _int(chapter_id)]
    out.sort(key=lambda x: _int(x.get("front_level")))
    return out


def _pairs_out(pairs) -> list[dict]:
    seen: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            if iid not in seen:
                seen[iid] = 0
                order.append(iid)
            seen[iid] += cnt
    return [{"id": iid, "count": seen[iid]} for iid in order]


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


def _append_mail_locked(data: dict, now: int, template_id: int, sub_type: int,
                        title: str, content: str, rewards: list[dict],
                        life: int = 0) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"] if isinstance(m, dict)), default=0)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(sub_type), "title": str(title),
        "content": str(content), "ts": int(now), "read": False, "collected": False,
        "rewards": [{"id": _int(r["id"]), "count": _int(r["count"])} for r in (rewards or [])
                    if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)), "mail_template_id": int(template_id),
    }
    mb["mails"].append(mail)
    return mail


def _grant_pairs(st, pairs, reason: str, pushes: list) -> tuple[list, list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return kv, res_add, bag_add


def _consume(st, iid: int, cnt: int, pushes: list) -> None:
    if cnt <= 0:
        return
    st.add_item(iid, -cnt)
    pushes.append(("notify_backpack_update",
                   {"type": "del", "data": [{"id": int(iid), "count": int(cnt)}]}))


def _energy(st) -> int:
    return max(0, _int(st.res(ENERGY), 0))


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle offset 24 -> cycle days 25..27 + 600 s grace."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "window": False, "grace": False, "start_ts": 0, "end_ts": 0,
        "real_end_ts": 0, "serial_no": 0, "cycle_index": 0, "cycle_start": 0,
        "warzone_day": 0, "stage_id": 0, "band_day": 0, "chapter_group": [],
        "chapter_map_ids": [], "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * D
    off = max(0, _int(sc.get("offset_days"), 24)) * D
    act_days = max(1, _int(sc.get("active_days"), 3)) * D
    grace = max(0, _int(sc.get("grace_seconds"), 600))
    if event_force.enabled(data):
        start, end, b = event_force.times(data, now)
        wday = _server_day(data, now)
        stages = config().get("stages") or []
        bands = sorted({_int(s.get("warzone_day")) for s in stages})
        band = bands[0] if bands else 1
        for bd in bands:
            if wday >= bd:
                band = bd
        row = None
        for s in stages:
            if _int(s.get("warzone_day")) == band and _int(s.get("stage_id")) == 1:
                row = s
                break
        if row is None:
            row = {"chapter_group": [], "chapter_map_id": []}
        return {
            "active": True, "window": True, "grace": False,
            "start_ts": start, "end_ts": end, "real_end_ts": end,
            "serial_no": 1, "cycle_index": 0, "cycle_start": b,
            "warzone_day": wday, "stage_id": _int(row.get("stage_id"), 1),
            "band_day": band,
            "chapter_group": [int(x) for x in (row.get("chapter_group") or [])],
            "chapter_map_ids": [int(x) for x in (row.get("chapter_map_id") or [])],
            "anchor": b,
        }
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    idx = (now - anchor) // cyc
    cycle_start = anchor + idx * cyc
    start = cycle_start + off
    end = start + act_days
    real_end = end + grace
    if not (start <= now < real_end):
        return empty
    wday = _server_day(data, now)
    stages = config().get("stages") or []
    bands = sorted({_int(s.get("warzone_day")) for s in stages})
    band = bands[0] if bands else 1
    for b in bands:
        if wday >= b:
            band = b
    row = None
    for s in stages:
        if _int(s.get("warzone_day")) == band and _int(s.get("stage_id")) == 1:
            row = s
            break
    if row is None:
        row = {"chapter_group": [], "chapter_map_id": []}
    return {
        "active": True, "window": start <= now < end, "grace": end <= now < real_end,
        "start_ts": start, "end_ts": end, "real_end_ts": real_end,
        "serial_no": idx + 1, "cycle_index": idx, "cycle_start": cycle_start,
        "warzone_day": wday, "stage_id": _int(row.get("stage_id"), 1), "band_day": band,
        "chapter_group": [int(x) for x in (row.get("chapter_group") or [])],
        "chapter_map_ids": [int(x) for x in (row.get("chapter_map_id") or [])],
        "anchor": anchor,
    }


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _root(data: dict, create: bool = False) -> dict | None:
    r = data.get(STATE_KEY)
    if not isinstance(r, dict) and create:
        r = {"current": None, "history": [], "updated_ts": 0}
        data[STATE_KEY] = r
    return r if isinstance(r, dict) else None


def _current(data: dict) -> dict | None:
    r = _root(data)
    cur = r.get("current") if r else None
    return cur if isinstance(cur, dict) and not cur.get("archived") else None


def _day_fields(cur: dict) -> None:
    cur.setdefault("energy", 20)
    cur.setdefault("active_chapter_id", 0)
    cur.setdefault("chapter", {"chapter_map": 0, "chapter_id": 0, "chapter_level": 0,
                               "chapter_started": False, "chapter_inf_items": [],
                               "chapter_pass_all": False, "scene": None})
    cur["chapter"].setdefault("scene", None)
    if _int(cur["chapter"].get("chapter_id")) <= 0 and cur.get("chapter_group"):
        cur["chapter"] = _initial_chapter(cur.get("chapter_group"), cur.get("chapter_map_ids"))
    cur.setdefault("chapters_progress", {})
    cur.setdefault("progress", {"progress_num": 0, "received_grade": 0, "received_infinite": 0})
    cur.setdefault("tasks", {"day_key": _int(cur.get("day_key"), 0), "progress": {}, "claimed": {}})
    cur["tasks"].setdefault("progress", {})
    cur["tasks"].setdefault("claimed", {})
    cur.setdefault("fast_mode", {"unlocked": False, "exchange_count": 0})
    cur.setdefault("match_info", {"double_find_num": 0, "daily_max_score": 0, "match_ts": 0,
                                  "received_daily_reward": 0, "room_map_id": 0, "room_level_id": 0,
                                  "last_creat_ts": 0})
    cur.setdefault("exchange_count", 0)
    cur.setdefault("stage_id", 1)


def _task_ids() -> list[int]:
    return [_int(t.get("id")) for t in (config().get("daily_tasks") or [])]


def _task_cfg(tid: int) -> dict | None:
    for t in config().get("daily_tasks") or []:
        if _int(t.get("id")) == _int(tid):
            return t
    return None


def _reset_tasks(cur: dict, day: int) -> None:
    prog = {}
    for tid in _task_ids():
        t = _task_cfg(tid) or {}
        prog[str(tid)] = 1 if _int(t.get("task_type")) == 105 else 0
    cur["tasks"] = {"day_key": int(day), "progress": prog, "claimed": {}}


def _task_wire(cur: dict) -> dict:
    prog = cur["tasks"].get("progress") or {}
    claimed = cur["tasks"].get("claimed") or {}
    return {
        "quests": [{"id": tid, "progress": _int(prog.get(str(tid)))} for tid in _task_ids()],
        "finish": [{"id": tid, "isgetaward": True} for tid in _task_ids() if claimed.get(str(tid))],
    }


def _progress_wire(cur: dict) -> dict:
    p = cur["progress"]
    return {"progress_num": _int(p.get("progress_num")), "received_grade": _int(p.get("received_grade")),
            "received_infinite": _int(p.get("received_infinite"))}


def _scene_wire(sc: dict | None) -> dict | None:
    if not isinstance(sc, dict):
        return None
    return {
        "target_items": [{"item_id": _int(t["item_id"]), "mark": bool(t.get("mark"))}
                         for t in (sc.get("target_items") or [])],
        "stop_ts": _int(sc.get("stop_ts")), "free_prompt": _int(sc.get("free_prompt")),
        "error_punish_ts": _int(sc.get("error_punish_ts")), "extra_time_cnt": _int(sc.get("extra_time_cnt")),
        "tip_item_id": _int(sc.get("tip_item_id")), "tip_cnt": _int(sc.get("tip_cnt")),
        "in_time_option": bool(sc.get("in_time_option")), "xxx_key": str(sc.get("xxx_key") or ""),
    }


def _chapter_wire(cur: dict) -> dict | None:
    ch = cur.get("chapter") or {}
    if _int(ch.get("chapter_id")) <= 0:
        return None
    out = {
        "chapter_map": _int(ch.get("chapter_map")), "chapter_id": _int(ch.get("chapter_id")),
        "chapter_level": _int(ch.get("chapter_level")), "chapter_started": bool(ch.get("chapter_started")),
        "chapter_inf_items": [int(x) for x in (ch.get("chapter_inf_items") or [])],
        "chapter_pass_all": bool(ch.get("chapter_pass_all")), "energy": _int(cur.get("energy")),
    }
    sc = _scene_wire(ch.get("scene"))
    if sc is not None:
        out["scene"] = sc
    return out


def _act_base(cur: dict | None, sch: dict, act_id: int) -> dict:
    return {
        "id": int(act_id), "start_ts": _int(sch["start_ts"]), "end_ts": _int(sch["end_ts"]),
        "serial_no": _int(sch["serial_no"]), "warzone_day": _int(sch["warzone_day"]),
        "stage_id": _int(sch["stage_id"], 1),
    }


def _common_payload(cur: dict, now: int) -> dict:
    out = {
        "id": MAIN_ID, "progress": _progress_wire(cur), "task": _task_wire(cur),
        "fast_mode": {"unlocked": bool(cur["fast_mode"].get("unlocked")),
                      "exchange_count": _int(cur["fast_mode"].get("exchange_count"))},
        "match_info": {"double_find_num": _int(cur["match_info"].get("double_find_num")),
                       "daily_max_score": _int(cur["match_info"].get("daily_max_score")),
                       "match_ts": _int(cur["match_info"].get("match_ts")),
                       "received_daily_reward": _int(cur["match_info"].get("received_daily_reward")),
                       "room_map_id": _int(cur["match_info"].get("room_map_id")),
                       "room_level_id": _int(cur["match_info"].get("room_level_id")),
                       "last_creat_ts": _int(cur["match_info"].get("last_creat_ts"))},
    }
    ch = _chapter_wire(cur)
    if ch is not None:
        out["chapter"] = ch
    return out


def _new_state(st, sch: dict, now: int) -> dict:
    cur = {
        "id": MAIN_ID, "start_ts": _int(sch["start_ts"]), "end_ts": _int(sch["end_ts"]),
        "real_end_ts": _int(sch["real_end_ts"]), "serial_no": _int(sch["serial_no"]),
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "day_key": _utc_day(now), "warzone_day": _int(sch["warzone_day"]),
        "stage_id": _int(sch["stage_id"], 1), "band_day": _int(sch["band_day"], 1),
        "chapter_group": [int(x) for x in sch["chapter_group"]],
        "chapter_map_ids": [int(x) for x in sch["chapter_map_ids"]],
        "energy": _int((config().get("config") or {}).get("energy_init_num", [814, 20])[1], 20),
        "active_chapter_id": 0,
        "chapter": _initial_chapter(sch["chapter_group"], sch["chapter_map_ids"]),
        "chapters_progress": {},
        "progress": {"progress_num": 0, "received_grade": 0, "received_infinite": 0},
        "tasks": {"day_key": _utc_day(now), "progress": {}, "claimed": {}},
        "fast_mode": {"unlocked": False, "exchange_count": 0},
        "match_info": {"double_find_num": 0, "daily_max_score": 0, "match_ts": 0,
                       "received_daily_reward": 0, "room_map_id": 0, "room_level_id": 0,
                       "last_creat_ts": 0},
        "exchange_count": 0, "created_ts": int(now), "updated_ts": int(now),
        "settled": False, "archived": False, "archive_reason": "",
    }
    _reset_tasks(cur, _utc_day(now))
    _day_fields(cur)
    init_energy = _int(cur.get("energy"), 20)
    if init_energy > 0:
        st.add_res(ENERGY, init_energy)
        st.note_resource_reason(ENERGY, "find_goods_energy_init")
    return cur


def _expire_locked(st, root: dict, cur: dict, now: int, pushes: list) -> None:
    _day_fields(cur)
    cfg = config().get("config") or {}
    # unclaimed completed daily tasks -> mail task_mail_id 10335
    mail_tpl = _int(cfg.get("task_mail_id"), 10335)
    pairs: list[list[int]] = []
    for tid in _task_ids():
        t = _task_cfg(tid) or {}
        prog = _int((cur["tasks"].get("progress") or {}).get(str(tid)))
        if prog >= max(1, _int(t.get("num"), 1)) and not (cur["tasks"].get("claimed") or {}).get(str(tid)):
            for r in t.get("reward") or []:
                pairs.append([_int(r[0]), _int(r[1])])
    mail_id = 0
    if pairs:
        mc = (config().get("mails") or {}).get(str(mail_tpl)) or {}
        m = _append_mail_locked(st.data, now, mail_tpl, _int(mc.get("sub_type"), 135),
                                "Find Goods Daily Tasks", "Unclaimed completed Find Goods daily task rewards.",
                                _pairs_out(pairs), _int(mc.get("life"), 0) or 604800)
        mail_id = _int(m.get("id"))
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
    cur["archived"] = True
    cur["archive_reason"] = "expired"
    cur["archived_ts"] = int(now)
    root.setdefault("history", []).append({
        "serial_no": _int(cur.get("serial_no")), "cycle_index": _int(cur.get("cycle_index")),
        "warzone_day": _int(cur.get("warzone_day")), "progress_num": _int(cur["progress"].get("progress_num")),
        "received_grade": _int(cur["progress"].get("received_grade")),
        "energy": _int(cur.get("energy")), "mail_id": mail_id, "reason": "expired",
        "archived_ts": int(now),
    })
    del root["history"][:-12]
    root["current"] = None
    st.audit("find_goods_expire", category="event", detail={
        "serial_no": _int(cur.get("serial_no")), "progress_num": _int(cur["progress"].get("progress_num")),
        "task_mail_id": mail_tpl, "task_mail_id_written": mail_id,
        "task_rewards": _pairs_out(pairs)})


def _maintain_locked(st, sch: dict, now: int, pushes: list) -> tuple[dict | None, bool]:
    data = st.data
    root = _root(data)
    cur = _current(data)
    changed = False
    if cur is not None:
        _day_fields(cur)
        if now >= _int(cur.get("real_end_ts")) or (sch["active"] and _int(sch["serial_no"]) != _int(cur.get("serial_no"))):
            _expire_locked(st, root, cur, now, pushes)
            cur = None
            changed = True
    if cur is None and sch["active"]:
        root = _root(data, create=True)
        cur = _new_state(st, sch, now)
        root["current"] = cur
        changed = True
        st.audit("find_goods_start", category="event", detail={
            "cycle_index": _int(cur["cycle_index"]), "serial_no": _int(cur["serial_no"]),
            "warzone_day": _int(cur["warzone_day"]), "stage_id": _int(cur["stage_id"]),
            "chapter_group": list(cur["chapter_group"]), "energy": _int(cur["energy"])})
        pushes.append(("notify_find_goods_act_info", {"id": MAIN_ID, "act_base": _act_base(cur, sch, MAIN_ID)}))
        pushes.append(("notify_find_goods_common", _common_payload(cur, now)))
    if cur is not None and not cur.get("archived"):
        day = _utc_day(now)
        if sch["window"] and _int(cur["tasks"].get("day_key")) != day:
            _reset_tasks(cur, day)
            cur["day_key"] = day
            changed = True
            st.audit("find_goods_day_reset", category="event", detail={"day": day, "serial_no": _int(cur.get("serial_no"))})
            pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "task": _task_wire(cur)}))
        if _check_fast_unlock(st, cur, pushes, now, sch):
            changed = True
    if changed and cur is not None:
        cur["updated_ts"] = int(now)
    return cur, changed


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init pushes: act info for 2967001/2968001/2904008 and the
    main common payload during the window (no state written)."""
    now = _now() if now is None else int(now)
    data = state.data
    if not _natural(data):
        return []
    sch = schedule(data, now)
    if not sch["active"]:
        return []
    data_cur = _current(data)
    if data_cur is not None and _int(data_cur.get("serial_no")) != _int(sch["serial_no"]):
        data_cur = None
    view = data_cur if data_cur is not None else _view_state(data, sch, now)
    out = []
    for aid in ACT_IDS:
        out.append(("notify_find_goods_act_info", {"id": aid, "act_base": _act_base(view, sch, aid)}))
    out.append(("notify_find_goods_common", _common_payload(view, now)))
    return out


def _view_state(data: dict, sch: dict, now: int) -> dict:
    cur = {
        "id": MAIN_ID, "start_ts": _int(sch["start_ts"]), "end_ts": _int(sch["end_ts"]),
        "real_end_ts": _int(sch["real_end_ts"]), "serial_no": _int(sch["serial_no"]),
        "cycle_index": _int(sch["cycle_index"]), "day_key": _utc_day(now),
        "warzone_day": _int(sch["warzone_day"]), "stage_id": _int(sch["stage_id"], 1),
        "chapter_group": [int(x) for x in sch["chapter_group"]],
        "chapter_map_ids": [int(x) for x in sch["chapter_map_ids"]],
        "energy": _int((config().get("config") or {}).get("energy_init_num", [814, 20])[1], 20),
        "active_chapter_id": 0,
        "chapter": _initial_chapter(sch["chapter_group"], sch["chapter_map_ids"]),
        "chapters_progress": {},
        "progress": {"progress_num": 0, "received_grade": 0, "received_infinite": 0},
        "tasks": {"day_key": _utc_day(now), "progress": {}, "claimed": {}},
        "fast_mode": {"unlocked": False, "exchange_count": 0},
        "match_info": {"double_find_num": 0, "daily_max_score": 0, "match_ts": 0,
                       "received_daily_reward": 0, "room_map_id": 0, "room_level_id": 0,
                       "last_creat_ts": 0},
        "exchange_count": 0,
    }
    _reset_tasks(cur, _utc_day(now))
    _day_fields(cur)
    return cur


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    now = _now() if now is None else int(now)
    if not _natural(data):
        return False
    sch = schedule(data, now)
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        cur, changed = _maintain_locked(st, sch, now, pushes)
        if changed:
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return changed


# ---------------------------------------------------------------------------
# request dispatch
# ---------------------------------------------------------------------------

def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev is not None else ok(code=E_COND)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        cur, changed = _maintain_locked(st, sch, now, pushes)
        resp = ok(code=E_ACTIVE)
        mut = False
        if name == "req_update_find_goods_server_time":
            # request carries only sign (no activity id); response {time}
            resp = {"time": int(now)}
        elif cur is not None:
            if _int((req or {}).get("id")) != MAIN_ID:
                resp = ok(code=E_CONF)
            elif not sch["window"] and not (sch["grace"] and name in GRACE_OK):
                resp = ok(code=E_ACTIVE)
            else:
                resp, mut = fn(st, cur, now, req or {}, pushes, sch)
                if mut and _check_fast_unlock(st, cur, pushes, now, sch):
                    changed = True
        if changed or mut:
            if cur is not None:
                cur["updated_ts"] = int(now)
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _initial_chapter(group, maps) -> dict:
    group = [int(x) for x in (group or [])]
    maps = [int(x) for x in (maps or [])]
    if not group:
        return {"chapter_map": 0, "chapter_id": 0, "chapter_level": 0,
                "chapter_started": False, "chapter_inf_items": [],
                "chapter_pass_all": False, "scene": None}
    return {"chapter_map": maps[0] if maps else group[0], "chapter_id": group[0],
            "chapter_level": 1, "chapter_started": False, "chapter_inf_items": [],
            "chapter_pass_all": False, "scene": None}


def _advance_chapter(cur: dict, cid: int) -> dict:
    """Mark chapter cid passed and move to the next chapter of the stage group
    (or set chapter_pass_all when the last chapter of the group passed)."""
    prog = cur["chapters_progress"].setdefault(
        str(cid), {"pool": [], "pass_all": False, "levels_done": 0})
    prog["pass_all"] = True
    group = [int(x) for x in (cur.get("chapter_group") or [])]
    maps = [int(x) for x in (cur.get("chapter_map_ids") or [])]
    idx = group.index(int(cid)) if int(cid) in group else -1
    cur["active_chapter_id"] = 0
    if 0 <= idx < len(group) - 1:
        nidx = idx + 1
        nxt = group[nidx]
        nprog = cur["chapters_progress"].setdefault(
            str(nxt), {"pool": [], "pass_all": False, "levels_done": 0})
        cur["chapter"] = {
            "chapter_map": maps[nidx] if nidx < len(maps) else nxt,
            "chapter_id": nxt, "chapter_level": 1, "chapter_started": False,
            "chapter_inf_items": [int(x) for x in (nprog.get("pool") or [])],
            "chapter_pass_all": False, "scene": None,
        }
        return {"next_chapter": nxt, "chapter_pass_all": False}
    cur["chapter"] = {
        "chapter_map": maps[idx] if 0 <= idx < len(maps) else int(cid),
        "chapter_id": int(cid), "chapter_level": 1, "chapter_started": False,
        "chapter_inf_items": [], "chapter_pass_all": True, "scene": None,
    }
    return {"next_chapter": 0, "chapter_pass_all": True}


def _check_fast_unlock(st, cur: dict, pushes: list, now: int, sch: dict | None = None) -> bool:
    """Estimated unlock: fast_mode_condition[0] (5) chapters passed in the
    current stage group."""
    fm = cur.setdefault("fast_mode", {"unlocked": False, "exchange_count": 0})
    if fm.get("unlocked"):
        return False
    cond = (config().get("config") or {}).get("fast_mode_condition") or [5, 12]
    need = max(1, _int(cond[0] if cond else 5, 5))
    group = [int(x) for x in (cur.get("chapter_group") or [])]
    prog = cur.get("chapters_progress") or {}
    passed = sum(1 for cid in group if (prog.get(str(cid)) or {}).get("pass_all"))
    if passed < need:
        return False
    fm["unlocked"] = True
    st.audit("find_goods_fast_unlock", category="event", detail={
        "activity_id": MAIN_ID, "passed_chapters": passed, "need": need,
        "condition": list(cond)[:2], "unlocked_ts": int(now),
        "estimated": "fast_mode_condition[0] chapters passed in the stage group"})
    if sch is None or sch.get("active"):
        pushes.append(("notify_find_goods_common", {
            "id": MAIN_ID,
            "fast_mode": {"unlocked": True, "exchange_count": _int(fm.get("exchange_count"))}}))
    return True


def _chapter_idx(cur: dict, chapter_id: int) -> int:
    group = cur.get("chapter_group") or []
    try:
        return [int(x) for x in group].index(_int(chapter_id))
    except ValueError:
        return -1


def _chapter_map_for(cur: dict, chapter_id: int) -> int:
    idx = _chapter_idx(cur, chapter_id)
    maps = cur.get("chapter_map_ids") or []
    if 0 <= idx < len(maps):
        return _int(maps[idx])
    return _int(chapter_id)


def _chapter_unlocked(cur: dict, chapter_id: int) -> bool:
    idx = _chapter_idx(cur, chapter_id)
    if idx < 0:
        return False
    if idx == 0:
        return True
    group = [int(x) for x in cur["chapter_group"]]
    prev = cur.get("chapters_progress", {}).get(str(group[idx - 1])) or {}
    return bool(prev.get("pass_all"))


def _bump_task(st, cur: dict, task_type: int, delta: int, pushes: list, now: int) -> None:
    for tid in _task_ids():
        t = _task_cfg(tid) or {}
        if _int(t.get("task_type")) != int(task_type):
            continue
        if (cur["tasks"].get("claimed") or {}).get(str(tid)):
            continue
        prog = cur["tasks"]["progress"]
        old = _int(prog.get(str(tid)))
        new = min(max(1, _int(t.get("num"), 1)), old + int(delta))
        if new != old:
            prog[str(tid)] = new
            pushes.append(("notify_find_goods_task_update", {"id": MAIN_ID, "quest": {"id": tid, "progress": new}}))


def _hmac_token(key: str, item_id: int, t: int) -> str:
    msg = ("%d&%d" % (int(item_id), int(t))).encode()
    digest = hmac.new(str(key).encode(), msg, hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def _scene_bundle(sc: dict) -> dict:
    return {"target_items": [{"item_id": _int(t["item_id"]), "mark": bool(t.get("mark"))}
                             for t in (sc.get("target_items") or [])],
            "free_prompt": _int(sc.get("free_prompt")), "extra_time_cnt": _int(sc.get("extra_time_cnt")),
            "tip_item_id": _int(sc.get("tip_item_id")), "tip_cnt": _int(sc.get("tip_cnt"))}


def _sample(rng, seq: list, k: int) -> list:
    seq = list(seq)
    if k <= 0 or not seq:
        return []
    if k >= len(seq):
        out = list(seq)
        rng.shuffle(out)
        return out
    return rng.sample(seq, k)


def _build_scene_targets(st, cur: dict, chapter_id: int, level: dict) -> tuple[list[dict], list[int]]:
    rng = _RNG
    maps = config().get("maps") or {}
    map_id = _chapter_map_for(cur, chapter_id)
    map_resource = _int((maps.get(str(map_id)) or {}).get("map_resource"))
    pool = [int(x) for x in ((cur["chapters_progress"].get(str(chapter_id)) or {}).get("pool") or [])]
    old_pool = list(pool)
    old_n = _int(level.get("old_item_number"))
    old_pick = _sample(rng, old_pool, old_n) if old_pool else []
    if len(old_pick) < old_n and old_pool:
        # pool exhausted: allow reuse with replacement
        while len(old_pick) < old_n:
            old_pick.append(old_pool[rng.randrange(len(old_pool))])
    mi = ((config().get("map_items") or {}).get(str(map_resource)) or {})
    new_picks: list[int] = []
    for diff, cnt in (level.get("new_item_number") or []):
        cand = [int(x) for x in (mi.get(str(_int(diff))) or []) if int(x) not in pool and int(x) not in new_picks]
        if not cand:
            # keep targets unique even when the map pool is exhausted
            cand = [int(x) for x in (mi.get(str(_int(diff))) or [])
                    if int(x) not in new_picks and int(x) not in old_pick]
        if not cand:
            cand = [int(x) for x in (mi.get(str(_int(diff))) or []) if int(x) not in new_picks]
        if not cand:
            cand = [int(x) for x in (mi.get(str(_int(diff))) or [])]
        pick = _sample(rng, cand, _int(cnt))
        while len(pick) < _int(cnt) and cand:
            pick.append(cand[rng.randrange(len(cand))])
        new_picks.extend(pick)
    targets_ids = old_pick + new_picks
    rng.shuffle(targets_ids)
    new_pool = pool + [x for x in new_picks if x not in pool]
    targets = [{"item_id": int(iid), "mark": False} for iid in targets_ids]
    return targets, new_pool


# ---------------------------------------------------------------------------
# solo handlers
# ---------------------------------------------------------------------------

def _start_chapter(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    # chapter_id may be omitted by the wire schema (proto request declares only
    # id): fall back to the current chapter of the state.
    cid = _int(req.get("chapter_id")) or _int(ch.get("chapter_id"))
    if cid not in [int(x) for x in (cur.get("chapter_group") or [])]:
        return ok(code=E_CONF), False
    if not _chapter_unlocked(cur, cid):
        return ok(code=E_CONF), False
    if ch.get("chapter_pass_all"):
        return ok(code=E_ALL_PASS), False
    if _int(ch.get("chapter_id")) != cid:
        return ok(code=E_CONF), False
    if ch.get("chapter_started"):
        return ok(code=40721), False
    cfg = _chapters().get(str(cid)) or {}
    cost = _int(cfg.get("cost_energy"))
    if _energy(st) < cost:
        return ok(code=E_NOT_ENERGY), False
    st.add_res(ENERGY, -cost)
    pushes.append(("notify_resource_update",
                   {"type": "del", "data": [{"id": ENERGY, "count": cost}]}))
    prog = cur["chapters_progress"].setdefault(str(cid), {"pool": [], "pass_all": False, "levels_done": 0})
    cur["active_chapter_id"] = cid
    ch["chapter_started"] = True
    ch["chapter_level"] = 1
    ch["scene"] = None
    ch["chapter_inf_items"] = [int(x) for x in (prog.get("pool") or [])]
    cur["energy"] = _energy(st)
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "chapter": _chapter_wire(cur)}))
    st.audit("find_goods_start_chapter", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": cid, "chapter_map": _int(ch.get("chapter_map")),
        "cost_energy": cost, "energy": _energy(st)})
    return ok(), True


def _scene_start(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    if not ch.get("chapter_started") or _int(ch.get("chapter_id")) <= 0:
        return ok(code=E_CH_NOT_START), False
    if isinstance(ch.get("scene"), dict):
        return ok(code=E_CH_IN_SCENE), False
    lvl = _int(req.get("chapter_level")) or _int(ch.get("chapter_level"))
    if lvl != _int(ch.get("chapter_level")):
        return ok(code=E_CONF), False
    cid = _int(ch.get("chapter_id"))
    level = _level_for(cid, lvl)
    if not level:
        return ok(code=E_CONF), False
    targets, new_pool = _build_scene_targets(st, cur, cid, level)
    prog = cur["chapters_progress"].setdefault(str(cid), {"pool": [], "pass_all": False, "levels_done": 0})
    prog["pool"] = new_pool
    ch["chapter_inf_items"] = list(new_pool)
    key = "".join("%02x" % _RNG.randrange(256) for _ in range(16))
    scene = {
        "target_items": targets, "stop_ts": 0, "free_prompt": _int(level.get("free_prompt")),
        "error_punish_ts": 0, "extra_time_cnt": 0, "tip_item_id": 0, "tip_cnt": 0,
        "in_time_option": False, "xxx_key": key, "level_cfg_id": _int(level.get("id")),
        "wrong_clicks": 0, "begin_ts": 0, "created_ts": int(now),
    }
    ch["scene"] = scene
    cur["energy"] = _energy(st)
    st.audit("find_goods_scene_start", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": cid, "chapter_level": lvl,
        "level_cfg_id": _int(level.get("id")), "targets": [t["item_id"] for t in targets],
        "pool_size": len(new_pool), "free_prompt": _int(scene["free_prompt"]),
        "challenge_time": _int(level.get("level_challenge_time"))})
    return ok(scene=_scene_wire(scene)), True


def _scene_time_begin(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    sc = ch.get("scene")
    if not isinstance(sc, dict):
        return ok(code=E_NO_SCENE), False
    if _int(sc.get("stop_ts")) != 0:
        return ok(code=E_HAS_BEGIN), False
    level = _levels().get(str(_int(sc.get("level_cfg_id")))) or {}
    stop = int(now) + max(1, _int(level.get("level_challenge_time"), 60))
    sc["stop_ts"] = stop
    sc["begin_ts"] = int(now)
    sc["in_time_option"] = False
    st.audit("find_goods_scene_time_begin", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": _int(ch.get("chapter_id")),
        "chapter_level": _int(ch.get("chapter_level")), "stop_ts": stop,
        "challenge_time": max(1, _int(level.get("level_challenge_time"), 60))})
    return ok(stop_ts=stop, server_time=int(now)), True


def _find_target(sc: dict, item_id: int) -> dict | None:
    for t in sc.get("target_items") or []:
        if _int(t.get("item_id")) == _int(item_id):
            return t
    return None


def _scene_mark(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    sc = ch.get("scene")
    if not isinstance(sc, dict):
        return ok(code=E_NO_SCENE), False
    bundle = _scene_bundle(sc)
    if _int(sc.get("stop_ts")) == 0:
        return dict(ok(code=E_NOT_BEGIN), **bundle), False
    if all(t.get("mark") for t in (sc.get("target_items") or [])):
        return dict(ok(code=E_HAS_OVER), **bundle), False
    if int(now) >= _int(sc.get("stop_ts")):
        return dict(ok(code=E_SCENE_OVER), **bundle), False
    if _int(sc.get("error_punish_ts")) > int(now):
        return dict(ok(code=E_PUNISH), **bundle), False
    item_id, tm = _int(req.get("item_id")), _int(req.get("time"))
    token = str(req.get("token") or "")
    expected = _hmac_token(str(sc.get("xxx_key") or ""), item_id, tm)
    if not hmac.compare_digest(token, expected):
        st.audit("find_goods_cheat", category="event", detail={
            "activity_id": MAIN_ID, "item_id": item_id, "reason": "mark_token_mismatch"})
        return dict(ok(code=E_CHEAT), **bundle, server_time=int(now)), False
    tgt = _find_target(sc, item_id)
    if tgt is None or tgt.get("mark"):
        sc["wrong_clicks"] = _int(sc.get("wrong_clicks")) + 1
        punish = False
        cond = (config().get("config") or {}).get("error_punish_condition") or [2, 4]
        every, secs = max(1, _int(cond[0], 2)), max(1, _int(cond[1], 4))
        if sc["wrong_clicks"] >= every:
            sc["wrong_clicks"] = 0
            sc["error_punish_ts"] = int(now) + secs
            punish = True
        st.audit("find_goods_scene_mark_wrong", category="event", detail={
            "activity_id": MAIN_ID, "item_id": item_id, "punish": punish,
            "error_punish_ts": _int(sc.get("error_punish_ts"))})
        return dict(ok(code=E_NOT_TARGET), **_scene_bundle(sc), server_time=int(now)), True
    tgt["mark"] = True
    sc["wrong_clicks"] = 0
    if _int(sc.get("tip_item_id")) == item_id:
        sc["tip_item_id"] = 0
    done = sum(1 for t in sc["target_items"] if t.get("mark"))
    _bump_task(st, cur, 238, 1, pushes, now)
    st.audit("find_goods_scene_mark", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": _int(ch.get("chapter_id")),
        "chapter_level": _int(ch.get("chapter_level")), "item_id": item_id,
        "found": done, "total": len(sc.get("target_items") or [])})
    return dict(ok(code=0), **_scene_bundle(sc), server_time=int(now)), True


def _scene_tip(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    sc = ch.get("scene")
    if not isinstance(sc, dict):
        return ok(code=E_NO_SCENE), False
    item_id = _int(req.get("item_id"))
    tgt = _find_target(sc, item_id)
    if tgt is None or tgt.get("mark"):
        return ok(code=E_NOT_TARGET), False
    tip = _int(sc.get("tip_item_id"))
    if tip > 0:
        old = _find_target(sc, tip)
        if old is not None and not old.get("mark"):
            return ok(code=E_HAS_TIP), False
    if _int(sc.get("free_prompt")) <= 0:
        return ok(code=E_NO_FREE_PROMPT), False
    sc["free_prompt"] = _int(sc.get("free_prompt")) - 1
    sc["tip_item_id"] = item_id
    sc["tip_cnt"] = _int(sc.get("tip_cnt")) + 1
    st.audit("find_goods_scene_tip", category="event", detail={
        "activity_id": MAIN_ID, "item_id": item_id, "free_prompt": _int(sc["free_prompt"]),
        "tip_cnt": _int(sc["tip_cnt"])})
    return ok(), True


def _over_option(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    sc = ch.get("scene")
    if not isinstance(sc, dict):
        return ok(code=E_NO_SCENE), False
    option = _int(req.get("option"))
    cid = _int(ch.get("chapter_id"))
    if option == 0:
        cfg = _chapters().get(str(cid)) or {}
        ret = _int(cfg.get("return_energy"))
        if ret > 0:
            st.add_res(ENERGY, ret)
            pushes.append(("notify_resource_update", {"type": "add", "data": [{"id": ENERGY, "count": ret}]}))
        ch["chapter_started"] = False
        ch["chapter_level"] = 1
        ch["scene"] = None
        cur["active_chapter_id"] = 0
        cur["energy"] = _energy(st)
        pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "chapter": _chapter_wire(cur)}))
        st.audit("find_goods_over_option", category="event", detail={
            "activity_id": MAIN_ID, "option": 0, "chapter_id": cid,
            "return_energy": ret, "energy": _energy(st)})
        return ok(stop_ts=0, extra_time_cnt=0, chapter=_chapter_wire(cur), free_prompt=0), True
    if option == 1:
        if _int(sc.get("stop_ts")) == 0 or int(now) < _int(sc.get("stop_ts")):
            return ok(code=E_CANT_OVER), False
        sc["extra_time_cnt"] = _int(sc.get("extra_time_cnt")) + 1
        sc["stop_ts"] = 0
        sc["error_punish_ts"] = 0
        st.audit("find_goods_over_option", category="event", detail={
            "activity_id": MAIN_ID, "option": 1, "chapter_id": cid,
            "extra_time_cnt": _int(sc["extra_time_cnt"])})
        return ok(stop_ts=0, extra_time_cnt=_int(sc["extra_time_cnt"]),
                  chapter=_chapter_wire(cur), free_prompt=_int(sc.get("free_prompt"))), True
    return ok(code=E_CANT_OVER), False


def _settle(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    sc = ch.get("scene")
    if not isinstance(sc, dict):
        return ok(code=E_NO_SCENE), False
    if not all(t.get("mark") for t in (sc.get("target_items") or [])):
        return ok(code=E_NOT_ALL_FOUND), False
    if _int(sc.get("stop_ts")) != 0 and int(now) >= _int(sc.get("stop_ts")):
        return dict(ok(code=E_SCENE_OVER), **_scene_bundle(sc)), False
    cid = _int(ch.get("chapter_id"))
    lvl = _int(ch.get("chapter_level"))
    level = _levels().get(str(_int(sc.get("level_cfg_id")))) or _level_for(cid, lvl)
    if not level:
        return ok(code=E_CONF), False
    cfg = _chapters().get(str(cid)) or {}
    prog = cur["chapters_progress"].setdefault(str(cid), {"pool": [], "pass_all": False, "levels_done": 0})
    pairs = [[int(p[0]), int(p[1])] for p in (level.get("show_rewards") or [])]
    level_rewards = _pairs_out(pairs)
    _grant_pairs(st, pairs, "find_goods_level_reward", pushes)
    exp = _int(cfg.get("file_experience"))
    cur["progress"]["progress_num"] = _int(cur["progress"].get("progress_num")) + exp
    prog["levels_done"] = max(_int(prog.get("levels_done")), lvl)
    nxt = _level_for(cid, lvl + 1)
    chapter_pass_all = False
    file_rewards: list[dict] = []
    next_chapter = 0
    if nxt is not None:
        ch["chapter_level"] = lvl + 1
    else:
        fpairs = [[int(p[0]), int(p[1])] for p in (cfg.get("file_rewards") or [])]
        file_rewards = _pairs_out(fpairs)
        _grant_pairs(st, fpairs, "find_goods_chapter_reward", pushes)
        adv = _advance_chapter(cur, cid)
        next_chapter = adv["next_chapter"]
        chapter_pass_all = adv["chapter_pass_all"]
        ch = cur["chapter"]
    ch["scene"] = None
    cur["energy"] = _energy(st)
    pushes.append(("notify_find_goods_progress_num", {"progress_num": _int(cur["progress"].get("progress_num"))}))
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "progress": _progress_wire(cur),
                                                 "chapter": _chapter_wire(cur)}))
    st.audit("find_goods_settle", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": cid, "chapter_level": lvl,
        "level_cfg_id": _int(level.get("id")), "prompt_cnt": _int(req.get("prompt_cnt")),
        "level_rewards": level_rewards, "experience": exp,
        "progress_num": _int(cur["progress"].get("progress_num")),
        "chapter_pass_all": chapter_pass_all, "next_chapter": next_chapter,
        "next_level": _int((nxt or {}).get("front_level")) or 0,
        "file_rewards": file_rewards, "ledger_reason": "find_goods_level_reward"})
    return ok(chapter=_chapter_wire(cur), pass_level=True), True


def _progress_grade_reward(st, cur, now, req, pushes, sch):
    """Claim ALL unclaimed grade rewards whose stra_progress <= progress_num
    (client: ReqFindGoodsProgressGradeAllReward / find_grade 35 rows)."""
    p = cur["progress"]
    prog = _int(p.get("progress_num"))
    grades = config().get("grades") or []
    received = _int(p.get("received_grade"))
    claimed: list[int] = []
    pairs: list[list[int]] = []
    top = received
    for g in grades:
        gnum = _int(g.get("grade"))
        if gnum <= received:
            continue
        if _int(g.get("stra_progress")) > prog:
            break
        claimed.append(gnum)
        top = gnum
        for r in g.get("rewards") or []:
            pairs.append([_int(r[0]), _int(r[1])])
    if not claimed:
        if received >= len(grades):
            return ok(code=E_GRADE_RECEIVED), False
        return ok(code=E_GRADE_NOT_REACH), False
    _grant_pairs(st, pairs, "find_goods_grade_reward", pushes)
    p["received_grade"] = top
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "progress": _progress_wire(cur)}))
    top_row = next((g for g in grades if _int(g.get("grade")) == top), {})
    st.audit("find_goods_grade_reward", category="event", detail={
        "activity_id": MAIN_ID, "grades": claimed, "grade": top,
        "received_grade": top, "stra_progress": _int(top_row.get("stra_progress")),
        "progress_num": prog, "rewards": _pairs_out(pairs),
        "ledger_reason": "find_goods_grade_reward"})
    return ok(received_grade=top), True


def _progress_infinite_receive(st, cur, now, req, pushes, sch):
    p = cur["progress"]
    prog = _int(p.get("progress_num"))
    grades = config().get("grades") or []
    max_total = _int(grades[-1].get("stra_progress")) if grades else 0
    ex = max(1, _int((config().get("config") or {}).get("ex_point"), 2800))
    avail = (prog - max_total) // ex if prog >= max_total else 0
    received = _int(p.get("received_infinite"))
    if avail <= received:
        return ok(code=E_INF_EMPTY), False
    n = avail - received
    base = [[int(x) for x in _pair] for _pair in _flat_pairs((config().get("config") or {}).get("infinite_rewards"))]
    pairs = [[iid, cnt * n] for iid, cnt in base]
    _grant_pairs(st, pairs, "find_goods_infinite_reward", pushes)
    p["received_infinite"] = avail
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "progress": _progress_wire(cur)}))
    st.audit("find_goods_infinite_reward", category="event", detail={
        "activity_id": MAIN_ID, "received_infinite": avail, "new_count": n,
        "progress_num": prog, "rewards": _pairs_out(pairs), "ledger_reason": "find_goods_infinite_reward"})
    return ok(received_infinite=avail, rewards=_pairs_out(pairs)), True


def _flat_pairs(flat) -> list:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([flat[i], flat[i + 1]])
    return out


def _task_reward(st, cur, now, req, pushes, sch):
    ids = [_int(x) for x in (req.get("quest_id_list") or [])]
    valid = set(_task_ids())
    prog = cur["tasks"].get("progress") or {}
    claimed = cur["tasks"].setdefault("claimed", {})
    claimed_now: list[int] = []
    pairs: list[list[int]] = []
    for qid in ids:
        if qid not in valid or claimed.get(str(qid)):
            continue
        t = _task_cfg(qid) or {}
        if _int(prog.get(str(qid))) < max(1, _int(t.get("num"), 1)):
            continue
        for r in t.get("reward") or []:
            pairs.append([_int(r[0]), _int(r[1])])
        claimed_now.append(qid)
    if not claimed_now:
        return ok(code=E_NO_TASK), False
    for qid in claimed_now:
        claimed[str(qid)] = True
    energy_before = _int(cur.get("energy"))
    rewards = _pairs_out(pairs)
    _grant_pairs(st, pairs, "find_goods_task_reward", pushes)
    cur["energy"] = _energy(st)
    if cur["energy"] != energy_before:
        pushes.append(("notify_find_goods_energy", {"id": MAIN_ID, "energy": cur["energy"]}))
    st.audit("find_goods_task_reward", category="event", detail={
        "activity_id": MAIN_ID, "quest_ids": claimed_now, "rewards": rewards,
        "energy": cur["energy"], "ledger_reason": "find_goods_task_reward"})
    return ok(result=claimed_now), True


def _quick_pass(st, cur, now, req, pushes, sch):
    ch = cur["chapter"]
    if not ch.get("chapter_started") or _int(ch.get("chapter_id")) <= 0:
        return ok(code=E_CH_NOT_START), False
    if isinstance(ch.get("scene"), dict):
        return ok(code=E_CH_IN_SCENE), False
    if not cur["fast_mode"].get("unlocked"):
        return ok(code=E_FAST_LOCKED), False
    cid = _int(ch.get("chapter_id"))
    cfg = _chapters().get(str(cid)) or {}
    qc = [[_int(p[0]), _int(p[1])] for p in (cfg.get("quick_cost") or [])]
    for iid, cnt in qc:
        if iid == ENERGY:
            if _energy(st) < cnt:
                return ok(code=E_QUICK_COST), False
        elif st.item_count(iid) < cnt:
            return ok(code=E_QUICK_COST), False
    for iid, cnt in qc:
        if iid == ENERGY:
            st.add_res(ENERGY, -cnt)
            pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": ENERGY, "count": cnt}]}))
        else:
            _consume(st, iid, cnt, pushes)
    fpairs = [[int(p[0]), int(p[1])] for p in (cfg.get("file_rewards") or [])]
    _grant_pairs(st, fpairs, "find_goods_quick_pass", pushes)
    exp = _int(cfg.get("file_experience"))
    cur["progress"]["progress_num"] = _int(cur["progress"].get("progress_num")) + exp
    prog = cur["chapters_progress"].setdefault(str(cid), {"pool": [], "pass_all": False, "levels_done": 0})
    nlevels = len(_chapter_levels(cid))
    prog["levels_done"] = max(_int(prog.get("levels_done")), nlevels)
    adv = _advance_chapter(cur, cid)
    cur["energy"] = _energy(st)
    pushes.append(("notify_find_goods_progress_num", {"progress_num": _int(cur["progress"].get("progress_num"))}))
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "progress": _progress_wire(cur),
                                                 "chapter": _chapter_wire(cur)}))
    st.audit("find_goods_quick_pass", category="event", detail={
        "activity_id": MAIN_ID, "chapter_id": cid, "quick_cost": _pairs_out(qc),
        "file_rewards": _pairs_out(fpairs), "experience": exp, "energy": _energy(st),
        "progress_num": _int(cur["progress"].get("progress_num")),
        "next_chapter": adv["next_chapter"], "chapter_pass_all": adv["chapter_pass_all"],
        "ledger_reason": "find_goods_quick_pass"})
    return ok(chapter=_chapter_wire(cur)), True


def _exchange(st, cur, now, req, pushes, sch):
    """Energy -> Dreambell exchange: energy_exchange_currency [814,1,620287,5]:
    per count consume 1 energy (814) and grant 5 Dreambell (620287); the
    period limit exchange_limit (200) counts against fast_mode.exchange_count."""
    cfg = config().get("config") or {}
    ex = cfg.get("energy_exchange_currency") or [ENERGY, 1, CURRENCY, 5]
    cost_e, gain_c = max(1, _int(ex[1], 1)), max(1, _int(ex[3], 5))
    limit = max(1, _int(cfg.get("exchange_limit"), 200))
    count = _int(req.get("count"))
    fm = cur["fast_mode"]
    used = _int(fm.get("exchange_count"))
    if count <= 0:
        return ok(code=E_EX_OVER), False
    if used >= limit:
        return ok(code=E_EX_REACH), False
    if used + count > limit:
        return ok(code=E_EX_OVER), False
    cost = count * cost_e
    if _energy(st) < cost:
        return ok(code=E_NOT_ENERGY), False
    st.add_res(ENERGY, -cost)
    pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": ENERGY, "count": cost}]}))
    gain = count * gain_c
    st.add_item(CURRENCY, gain)
    pushes.append(("notify_backpack_update", {"type": "add", "data": [{"id": CURRENCY, "count": gain}]}))
    used += count
    fm["exchange_count"] = used
    cur["exchange_count"] = used
    cur["energy"] = _energy(st)
    pushes.append(("notify_find_goods_energy", {"id": MAIN_ID, "energy": _energy(st)}))
    pushes.append(("notify_find_goods_common", {"id": MAIN_ID, "fast_mode": {
        "unlocked": bool(fm.get("unlocked")), "exchange_count": used}}))
    st.audit("find_goods_exchange", category="event", detail={
        "activity_id": MAIN_ID, "count": count, "energy_cost": cost, "currency_gain": gain,
        "item_id": CURRENCY, "energy": _energy(st), "exchange_count": used,
        "ledger_reason": "find_goods_exchange"})
    return ok(energy=_energy(st), exchange_count=used), True


def _quick_chat(st, cur, now, req, pushes, sch):
    chat_id = _int(req.get("chat_id"))
    if chat_id <= 0:
        return ok(code=E_CONF), False
    st.audit("find_goods_quick_chat", category="event", detail={"activity_id": MAIN_ID, "chat_id": chat_id})
    pushes.append(("notify_find_goods_quick_chat", {"chat_id": chat_id, "sender": _uid(st.data)}))
    return ok(), True


def _rank_info(st, cur, now, req, pushes, sch):
    return ok(rank_info={"rank_list": [], "self_data": {"team_id": "", "score": 0}, "self_rank": -1},
              general_detail=[]), False


def _daily_score_reward(st, cur, now, req, pushes, sch):
    # daily score belongs to the 2-player mode; single real account has no team score
    return ok(code=E_DAILY), False


def _server_time(st, cur, now, req, pushes, sch):
    return {"time": int(now)}, False


# 2-player mode: no fake opponents; explicit errors
def _team_err(code: int):
    def _fn(st, cur, now, req, pushes, sch):
        return ok(code=code), False
    return _fn


def _challenge_records(st, cur, now, req, pushes, sch):
    return ok(records=[]), False


# ---------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------

_HANDLERS = {
    "req_find_goods_start_chapter": _start_chapter,
    "req_find_goods_scene_start": _scene_start,
    "req_find_goods_scene_time_begin": _scene_time_begin,
    "req_find_goods_scene_mark": _scene_mark,
    "req_find_goods_scene_tip": _scene_tip,
    "req_find_goods_over_option": _over_option,
    "req_find_goods_settle": _settle,
    "req_find_goods_progress_grade_reward": _progress_grade_reward,
    "req_find_goods_progress_infinite_receive": _progress_infinite_receive,
    "req_find_goods_task_reward": _task_reward,
    "req_find_goods_quick_pass": _quick_pass,
    "req_find_goods_exchange": _exchange,
    "req_find_goods_quick_chat": _quick_chat,
    "req_find_goods_rank_info": _rank_info,
    "req_find_goods_daily_score_reward": _daily_score_reward,
    "req_update_find_goods_server_time": _server_time,
    "req_find_goods_match": _team_err(E_MATCH_FAIL),
    "req_find_goods_match_cancel": _team_err(E_MATCH_ERR),
    "req_find_goods_create_room": _team_err(E_CREATE_ROOM),
    "req_find_goods_dissolve_room": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_room_ready": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_room_unready": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_join_room": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_out_room": _team_err(E_NOT_ROOM_MEMBER),
    "req_find_goods_remove_room_member": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_room_enter": _team_err(E_ROOM_NOT_EXIST),
    "req_find_goods_room_scene_start": _team_err(E_ROOM_SCENE),
    "req_find_goods_room_scene_enter_confirm": _team_err(E_ROOM_SCENE),
    "req_find_goods_room_scene_mark": _team_err(E_ROOM_SCENE),
    "req_find_goods_solo_enter": _team_err(E_TEAM_TYPE),
    "req_find_goods_challenge_records": _challenge_records,
}


def _mk(name: str):
    fn = _HANDLERS[name]

    def _h(srv, conn, req):
        return _run(srv, conn, name, req, fn)
    _h.__name__ = "h_" + name[len("req_"):]
    return _h


for _n in REQ_NAMES:
    features.HANDLERS[_n] = _mk(_n)
    features.GENERIC.discard(_n)
