"""Travel / Expert achievements (ExpertAchievement variety=35, Tundra/Frontier).

Config: tools/expert_config.json["travel"]["achievements"] generated from
game_config_default_basic_task_config (category 35, 363 tasks) +
game_config_default_expert_achievement (5 groups: 200/202/203/205/207).

Metrics (per task_type, sequential milestones per group):
  200 Go on X Trek Encounter(s)      -> travel.total_travel_cnt (Tundra+Frontier)
  202 Go on X Expert Encounter(s)    -> travel.expert_encounter_cnt (event expert_id > 0)
  203 Unlock X Expert(s)             -> experts with level >= 1
  205 Obtain X Affinity with Gifts   -> experts.gift_affinity_total (send_gift add)
  207 Learn for X hours              -> experts.learn_seconds_total // 3600

Protocol:
  notify_expert_quests {quests:*quest(id), finishs:*finishs()} init/after claim
  notify_update_expert_quest {quest} progress updates
  req_get_expert_quest_award {quest_id} -> grants real task rewards once
"""
from __future__ import annotations

import time

import features
import experts


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _cfg() -> dict:
    return (experts.config().get("travel") or {}).get("achievements") or {}


def _tasks() -> dict:
    return _cfg().get("tasks") or {}


def _types() -> list[int]:
    return [int(x) for x in (_cfg().get("task_types") or [200, 202, 203, 205, 207])]


def _tasks_of_type(tt: int) -> list[dict]:
    rows = [t for t in _tasks().values()
            if isinstance(t, dict) and _int(t.get("task_type")) == int(tt)]
    rows.sort(key=lambda t: _int(t.get("id")))
    return rows


def _travel_root(data: dict) -> dict:
    root = data.get("travel")
    if not isinstance(root, dict):
        root = {}
        data["travel"] = root
    return root


def _ach(data: dict) -> dict:
    root = _travel_root(data)
    ach = root.get("ach")
    if not isinstance(ach, dict):
        ach = {}
        root["ach"] = ach
    if not isinstance(ach.get("claimed"), dict):
        ach["claimed"] = {}
    return ach


def _expert_encounters(data: dict) -> int:
    root = _travel_root(data)
    if "expert_encounter_cnt" in root:
        return _int(root.get("expert_encounter_cnt"))
    # migration: count completed records whose event features an expert
    events = (experts.config().get("travel") or {}).get("events") or {}
    cnt = 0
    for rec in root.get("records") or []:
        if not isinstance(rec, dict):
            continue
        ev = events.get(str(_int(rec.get("event_id")))) or {}
        if _int(ev.get("expert_id")) > 0:
            cnt += 1
    root["expert_encounter_cnt"] = cnt
    return cnt


def metric(data: dict, tt: int) -> int:
    tt = _int(tt)
    if tt == 200:
        return _int(_travel_root(data).get("total_travel_cnt"))
    if tt == 202:
        return _expert_encounters(data)
    if tt == 203:
        eroot = experts._root(data)
        cfg = experts.config().get("experts") or {}
        n = 0
        for eid_s in cfg:
            rec = eroot.get(str(eid_s))
            if isinstance(rec, dict) and _int(rec.get("level")) >= 1:
                n += 1
        return n
    if tt == 205:
        return _int(experts._root(data).get("gift_affinity_total"))
    if tt == 207:
        return _int(experts._root(data).get("learn_seconds_total")) // 3600
    return 0


def progress(data: dict, tt: int) -> tuple[dict | None, int]:
    """Current unclaimed task for group tt and its clamped progress."""
    ach = _ach(data)
    claimed = ach.get("claimed") or {}
    m = metric(data, tt)
    for task in _tasks_of_type(tt):
        tid = _int(task.get("id"))
        if claimed.get(str(tid)):
            continue
        num = _int(task.get("num"))
        prog = min(num, max(0, m))
        return task, prog
    return None, 0


def snapshot(data: dict, touch: bool = True) -> dict:
    """notify_expert_quests payload: progress for current task per group and
    finishs list for claimed tasks (all earlier tasks)."""
    ach = _ach(data)
    claimed = ach.get("claimed") or {}
    quests = []
    finishs = []
    last = {}
    for tt in _types():
        for task in _tasks_of_type(tt):
            tid = _int(task.get("id"))
            if claimed.get(str(tid)):
                finishs.append({"id": tid, "isgetaward": True})
                continue
            num = _int(task.get("num"))
            prog = min(num, max(0, metric(data, tt)))
            if prog > 0:
                quests.append({"id": tid, "progress": prog})
                last[str(tid)] = prog
            break
    if touch:
        ach["last_push"] = last
    return {"quests": quests, "finishs": finishs}


def login_payload(state, now: int | None = None) -> dict:
    with state.lock:
        _expert_encounters(state.data)
        payload = snapshot(state.data, touch=True)
        state.save()
        return payload


def collect_updates(data: dict) -> list[dict]:
    ach = _ach(data)
    last = ach.get("last_push") if isinstance(ach.get("last_push"), dict) else {}
    out = []
    for tt in _types():
        task, prog = progress(data, tt)
        if not task or prog <= 0:
            continue
        tid = str(_int(task.get("id")))
        if _int(last.get(tid), -1) != prog:
            out.append({"id": _int(task.get("id")), "progress": prog})
    return out


def mark_pushed(data: dict, quests: list[dict]) -> None:
    ach = _ach(data)
    last = ach.setdefault("last_push", {})
    for q in quests:
        last[str(_int(q.get("id")))] = _int(q.get("progress"))


def tick(srv, conn, now: int | None = None) -> bool:
    """Push notify_update_expert_quest for progress changes since last push."""
    st = srv.state
    quests = []
    with st.lock:
        _expert_encounters(st.data)
        quests = collect_updates(st.data)
        if quests:
            mark_pushed(st.data, quests)
            st.save()
    for q in quests:
        features.push(srv, conn, "notify_update_expert_quest", {"quest": q})
    return bool(quests)


def claim(st, quest_id: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    quest_id = _int(quest_id)
    with st.lock:
        data = st.data
        _expert_encounters(data)
        task = _tasks().get(str(quest_id))
        if not task or quest_id <= 0:
            return {"code": 3503, "reason": "unknown_quest"}
        tt = _int(task.get("task_type"))
        cur_task, prog = progress(data, tt)
        if not cur_task or _int(cur_task.get("id")) != quest_id:
            return {"code": 3503, "reason": "not_current_quest"}
        num = _int(task.get("num"))
        if prog < num:
            return {"code": 3503, "reason": "not_complete", "progress": prog, "need": num}
        ach = _ach(data)
        claimed = ach.setdefault("claimed", {})
        if claimed.get(str(quest_id)):
            return {"code": 3503, "reason": "already_claimed"}
        pairs = [[_int(i), _int(c)] for i, c in (task.get("rewards") or []) if _int(c) > 0]
        out, res_add, bag_add = experts._grant_pairs(st, pairs, "expert_quest_reward")
        claimed[str(quest_id)] = True
        payload = snapshot(data, touch=True)
        st.save()
        st.audit("expert_quest_award", category="travel",
                 before={"quest_id": quest_id, "task_type": tt, "progress": prog, "num": num},
                 after={"quest_id": quest_id, "claimed": True, "rewards": out},
                 detail={"rewards": pairs, "task_type": tt,
                         "des": task.get("des"), "metric": metric(data, tt)})
        return {"code": 0, "rewards": out, "res_add": res_add, "bag_add": bag_add,
                "payload": payload}


@features.handler("req_get_expert_quest_award")
def h_get_expert_quest_award(srv, conn, req):
    res = claim(srv.state, _int((req or {}).get("quest_id")))
    if _int(res.get("code")) != 0:
        return features.ok(code=_int(res.get("code")))
    if res.get("res_add"):
        features.push(srv, conn, "notify_resource_update",
                      {"type": "add", "data": res["res_add"]})
    if res.get("bag_add"):
        features.push(srv, conn, "notify_backpack_update",
                      {"type": "add", "data": res["bag_add"]})
    if res.get("payload"):
        features.push(srv, conn, "notify_expert_quests", res["payload"])
    return features.ok(code=0)
