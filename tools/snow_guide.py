"""Natural-start early Snowstorm guide (notify_snow_guide_info + reward claim).

Real client configs: tools/snow_guide_config.json (gen_snow_guide_config.py)
  * snowstorm_comming wave 1: snow_type 5 (countdown 3600s, storm 720s),
    next_id 2, trigger = guide SnowStormFirst (200131) step >= 1,
    tasks 1350003 (wood stock 10000, estimated from jump building 302) and
    1350001 (Furnace lv 5); success 102x4000,103x4000,104x1200,
    fail 102x2000,103x2000,104x600.
  * snowstorm_comming wave 2: snow_type 6 (countdown 86400s, storm 720s),
    next_id 0, trigger = Furnace lv >= 6, tasks 1350006 (coal stock 200000,
    estimated from jump building 303) and 1350004 (Furnace lv 8);
    success/fail 500220x5,500200x20,600002x2,100072x20.

Client protocol (GuideCtrl/SnowGuideCtrl/SnowQuestView):
  * notify_snow_guide_info {system_finish, snow_guide{id, trigger_time,
    snow_time, quests[{id, progress}], manual_getaward}} -> sets active wave,
    countdown target = trigger_time + countdown, snow arrival = snow_time.
    id=0 clears the active snow guide.
  * notify_update_snowquest {quest{id, progress}} -> HUD quest progress.
  * notify_system_finish_update {system_finish} -> popup button refresh.
  * notify_snow_end {id, manual_getaward, quest_finish} -> quest_finish=false
    makes the client ask for sick survivors (storm hit).
  * req_get_snow_guide_reward (no args) -> claim success reward when all tasks
    reached; client opens the reward popup from success_reward config.

State data["snow_guide"] (persisted, audited):
  active, phase (coming/storm/idle), trigger_time, snow_time, end_time,
  quests {task_id: progress}, claimed, quest_finish, storm_notified,
  finished [wave ids], system_finish, last_result.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
E_COND = 3503
_ORIG = {}
NATURAL_WAVES = (1, 2)


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((Path(__file__).resolve().parent / "snow_guide_config.json")
                          .read_text("utf-8"))
    return _CFG


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def quest_progress(data: dict, task_id: int) -> int:
    cfg = config()
    t = cfg["tasks"].get(str(int(task_id)))
    if not isinstance(t, dict):
        return 0
    target = _int(t.get("target"), _int(t.get("num")))
    kind = t.get("kind")
    if kind == "furnace_level":
        return max(0, min(_furnace_lv(data), target))
    if kind == "resource_stock":
        rid = str(_int(t.get("resource_id")))
        cur = _int((data.get("resources") or {}).get(rid), 0)
        return max(0, min(cur, target))
    return 0


def _normalize(s: dict) -> None:
    s["active"] = _int(s.get("active"))
    s["phase"] = str(s.get("phase") or "idle")
    s["trigger_time"] = _int(s.get("trigger_time"))
    s["snow_time"] = _int(s.get("snow_time"))
    s["end_time"] = _int(s.get("end_time"))
    q = s.get("quests") if isinstance(s.get("quests"), dict) else {}
    s["quests"] = {str(_int(k)): _int(v) for k, v in q.items() if _int(k) > 0}
    s["claimed"] = bool(s.get("claimed"))
    s["claimed_ts"] = _int(s.get("claimed_ts"))
    s["quest_finish"] = bool(s.get("quest_finish"))
    s["storm_notified"] = bool(s.get("storm_notified"))
    s["storm_safe"] = bool(s.get("storm_safe"))
    fin = s.get("finished") if isinstance(s.get("finished"), list) else []
    s["finished"] = sorted(set(_int(x) for x in fin if _int(x) in NATURAL_WAVES))
    s["system_finish"] = bool(s.get("system_finish"))
    s.setdefault("last_result", None)


def _new_state() -> dict:
    s = {
        "active": 0, "phase": "idle", "trigger_time": 0, "snow_time": 0,
        "end_time": 0, "quests": {}, "claimed": False, "claimed_ts": 0,
        "quest_finish": False, "storm_notified": False, "storm_safe": False,
        "finished": [], "system_finish": False, "last_result": None,
    }
    _normalize(s)
    return s


def _guide_payload(s: dict) -> dict:
    active = _int(s.get("active"))
    if active in NATURAL_WAVES:
        row = config()["comming"][str(active)]
        quests = []
        for tid in row["tasks"]:
            quests.append({"id": int(tid),
                           "progress": _int((s.get("quests") or {}).get(str(int(tid))), 0)})
        return {
            "id": active,
            "trigger_time": _int(s.get("trigger_time")),
            "snow_time": _int(s.get("snow_time")),
            "quests": quests,
            "manual_getaward": 1 if s.get("claimed") else 0,
        }
    return {"id": 0, "trigger_time": 0, "snow_time": 0, "quests": [],
            "manual_getaward": 0}


def info_payload(s: dict) -> dict:
    return {"system_finish": bool(s.get("system_finish")),
            "snow_guide": _guide_payload(s)}


def _grant_rewards(st, pairs: list, reason: str, events: list) -> list[dict]:
    added = []
    res_push, bag_push = [], []
    for iid, cnt in pairs:
        iid, cnt = int(iid), int(cnt)
        if cnt <= 0:
            continue
        if 101 <= iid <= 199:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, reason)
            res_push.append({"id": iid, "count": cnt})
        else:
            st.add_item(iid, cnt)
            bag_push.append({"id": iid, "count": cnt})
        added.append({"id": iid, "count": cnt})
    if res_push:
        events.append(("notify_resource_update", {"type": "add", "data": res_push}))
    if bag_push:
        events.append(("notify_backpack_update", {"type": "add", "data": bag_push}))
    return added


def _start(st, s: dict, gid: int, now: int, events: list) -> None:
    cfg = config()
    row = cfg["comming"][str(gid)]
    storm = cfg["snowstorm"][str(_int(row["snow_type"]))]
    cd = _int(storm.get("count_down"))
    dur = _int(storm.get("time"), 720)
    s["active"] = int(gid)
    s["phase"] = "coming"
    s["trigger_time"] = int(now)
    s["snow_time"] = int(now) + cd
    s["end_time"] = int(now) + cd + dur
    s["claimed"] = False
    s["claimed_ts"] = 0
    s["quest_finish"] = False
    s["storm_notified"] = False
    s["storm_safe"] = False
    s["quests"] = {}
    s["storm_duration"] = dur
    s["count_down"] = cd
    for tid in row["tasks"]:
        s["quests"][str(int(tid))] = quest_progress(st.data, int(tid))
    events.append(("notify_snow_guide_info", info_payload(s)))
    st.audit("snow_guide_start", category="events", before={},
             after={"id": int(gid), "trigger_time": s["trigger_time"],
                    "snow_time": s["snow_time"], "end_time": s["end_time"]},
             detail={"snow_type": _int(row["snow_type"]), "count_down": cd,
                     "duration": dur, "tasks": list(row["tasks"])})


def _finish(st, s: dict, now: int, events: list, outcome: str) -> None:
    cfg = config()
    gid = _int(s.get("active"))
    row = cfg["comming"].get(str(gid)) or {}
    fin = list(s.get("finished") or [])
    if gid and gid not in fin:
        fin.append(gid)
    s["finished"] = sorted(set(fin))
    was_sys = bool(s.get("system_finish"))
    s["active"] = 0
    s["phase"] = "idle"
    s["trigger_time"] = 0
    s["snow_time"] = 0
    s["end_time"] = 0
    s["claimed"] = False
    s["claimed_ts"] = 0
    s["quests"] = {}
    s["quest_finish"] = False
    s["storm_notified"] = False
    s["storm_safe"] = False
    s["last_result"] = {"id": gid, "outcome": outcome, "ts": int(now)}
    if _int(row.get("next_id"), 0) == 0 and gid in NATURAL_WAVES:
        s["system_finish"] = True
    events.append(("notify_snow_guide_info", info_payload(s)))
    if s["system_finish"] and not was_sys:
        events.append(("notify_system_finish_update", {"system_finish": True}))


def evolve_locked(st, now: int):
    """Advance the snow guide by wall clock + real city state.

    Caller holds st.lock.  Returns (events, changed); events are
    (notify_name, payload) tuples to push to the client.
    """
    events: list = []
    data = st.data
    if not data.get("natural_start"):
        return events, False
    cfg = config()
    comming, tasks_cfg = cfg["comming"], cfg["tasks"]
    raw = data.get("snow_guide")
    attached = isinstance(raw, dict)
    s = raw if attached else _new_state()
    _normalize(s)
    changed = False

    steps_raw = ((data.get("guide") or {}).get("steps") or {})
    steps = {}
    for k, v in steps_raw.items():
        steps[_int(k)] = _int(v)
    furnace = _furnace_lv(data)
    active = _int(s.get("active"))
    if active and (str(active) not in comming or active in s["finished"]):
        s["active"] = 0
        s["phase"] = "idle"
        active = 0
        changed = True

    if not active:
        start_id = 0
        if 1 not in s["finished"] and steps.get(200131, 0) >= 1:
            start_id = 1
        elif 1 in s["finished"] and 2 not in s["finished"] and furnace >= 6:
            start_id = 2
        if not start_id:
            if changed and attached:
                st.save()
            return events, changed
        if not attached:
            data["snow_guide"] = s
            attached = True
        _start(st, s, start_id, now, events)
        return events, True

    row = comming[str(active)]
    old_finish = bool(s.get("quest_finish"))
    all_done = True
    for tid in row["tasks"]:
        tid = int(tid)
        tcfg = tasks_cfg[str(tid)]
        num = _int(tcfg.get("num"), _int(tcfg.get("target")))
        p = quest_progress(data, tid)
        if _int((s["quests"]).get(str(tid)), -1) != p:
            s["quests"][str(tid)] = p
            changed = True
            events.append(("notify_update_snowquest",
                           {"quest": {"id": tid, "progress": p}}))
        if p < num:
            all_done = False
    if bool(all_done) != old_finish:
        s["quest_finish"] = bool(all_done)
        changed = True
        events.append(("notify_system_finish_update",
                       {"system_finish": bool(s.get("system_finish"))}))
        st.audit("snow_guide_quests_done" if all_done else "snow_guide_quests_undone",
                 category="events",
                 before={"id": active, "quest_finish": old_finish},
                 after={"id": active, "quest_finish": bool(all_done)},
                 detail={"quests": dict(s["quests"])})

    # Reward claim recorded by req_get_snow_guide_reward: complete on next tick
    # (response must reach the client first so SnowQuestView can open the popup).
    if s.get("claimed"):
        st.audit("snow_guide_complete", category="events",
                 before={"id": active, "finished": False},
                 after={"id": active, "finished": True, "outcome": "claimed"},
                 detail={"quests": dict(s["quests"])})
        _finish(st, s, now, events, "claimed")
        return events, True

    phase = s.get("phase") or "coming"
    if phase == "coming" and now >= _int(s.get("snow_time")):
        s["phase"] = "storm"
        changed = True
        if s.get("quest_finish"):
            s["storm_safe"] = True
            events.append(("notify_snow_guide_info", info_payload(s)))
        else:
            s["storm_safe"] = False
            s["storm_notified"] = True
            events.append(("notify_snow_end",
                           {"id": active, "manual_getaward": 0, "quest_finish": False}))
            events.append(("notify_snow_guide_info", info_payload(s)))
            st.audit("snow_guide_storm_hit", category="events",
                     before={"id": active, "phase": "coming"},
                     after={"id": active, "phase": "storm"},
                     detail={"quests": dict(s["quests"])})
        phase = "storm"

    if phase == "storm" and now >= _int(s.get("end_time")):
        if s.get("quest_finish"):
            granted = _grant_rewards(st, row["success_reward"],
                                     "snow_guide_success", events)
            st.audit("snow_guide_auto_success", category="events",
                     before={"id": active, "claimed": False, "finished": False},
                     after={"id": active, "claimed": True, "finished": True},
                     detail={"rewards": granted, "outcome": "auto_success"})
            _finish(st, s, now, events, "auto_success")
        else:
            if not s.get("storm_notified"):
                events.append(("notify_snow_end",
                               {"id": active, "manual_getaward": 0, "quest_finish": False}))
            granted = _grant_rewards(st, row["fail_reward"],
                                     "snow_guide_fail", events)
            st.audit("snow_guide_fail", category="events",
                     before={"id": active, "quest_finish": False, "finished": False},
                     after={"id": active, "finished": True, "outcome": "fail"},
                     detail={"rewards": granted, "quests": dict(s["quests"])})
            _finish(st, s, now, events, "fail")
        return events, True

    return events, changed


def sync_state(state, now: int | None = None):
    """Evolve without network pushes (login/init path)."""
    now = int(time.time()) if now is None else int(now)
    events, changed = [], False
    if not state.data.get("natural_start"):
        return events
    with state.lock:
        events, changed = evolve_locked(state, now)
        if changed:
            state.save()
    return events


def init_payload(state, now: int | None = None):
    """notify_snow_guide_info init push (only once the event has started)."""
    if not state.data.get("natural_start"):
        return None
    sync_state(state, now)
    s = state.data.get("snow_guide")
    if isinstance(s, dict):
        return info_payload(s)
    return None


def tick(srv, conn, now: int) -> None:
    st = srv.state
    if not st.data.get("natural_start"):
        return
    events, changed = [], False
    with st.lock:
        events, changed = evolve_locked(st, int(now))
        if changed:
            st.save()
    for name, payload in events:
        push(srv, conn, name, payload)


def h_get_snow_guide_reward(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _ORIG["req_get_snow_guide_reward"](srv, conn, req)
    now = int(time.time())
    pushes = []
    with st.lock:
        # The dispatch tick has already evolved timers/quests before this
        # handler.  Do not start the next wave here: its notify_snow_guide_info
        # is emitted by the next tick before the client's next request.
        s = st.data.get("snow_guide")
        if not isinstance(s, dict):
            return ok(code=E_COND)
        _normalize(s)
        active = _int(s.get("active"))
        task_ids = [int(x) for x in config()["comming"].get(str(active), {}).get("tasks", [])]
        all_done = bool(task_ids) and all(
            quest_progress(st.data, tid) >= _int(config()["tasks"][str(tid)]["num"])
            for tid in task_ids)
        if (active not in NATURAL_WAVES or active in (s.get("finished") or [])
                or s.get("claimed") or not all_done):
            return ok(code=E_COND)
        # keep quest_finish in sync even if tick had not run (direct call)
        s["quest_finish"] = True
        row = config()["comming"][str(active)]
        granted = _grant_rewards(st, row["success_reward"], "snow_guide_reward", pushes)
        s["claimed"] = True
        s["claimed_ts"] = now
        st.save()
        st.audit("snow_guide_reward", category="events",
                 before={"id": active, "claimed": False, "quest_finish": True},
                 after={"id": active, "claimed": True},
                 detail={"rewards": granted, "manual": True})
    for name, data in pushes:
        push(srv, conn, name, data)
    return ok()


def install():
    cur = features.HANDLERS.get("req_get_snow_guide_reward")
    if cur is not None and cur is not h_get_snow_guide_reward:
        _ORIG["req_get_snow_guide_reward"] = cur
    features.HANDLERS["req_get_snow_guide_reward"] = h_get_snow_guide_reward
