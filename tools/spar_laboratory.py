"""Spar Laboratory (FireCrystalLab) activity: activities 2602001..2602004.

Config: tools/spar_laboratory_config.json (gen_spar_laboratory_config.py) from
client v1.35.46:
  * activity_prefab 2602001..2602004: activity_type 2602, name spar_ui_01,
    duration [172800, 0] (48 h)
  * spar_laboratory_exchange: 23 rows (5/6/6/6 per phase) - token 720001 cost
    -> reward items, exchange_limit per phase
  * spar_laboratory_gift: 20 rows (5 per phase) - pay_type 1 token gifts
    (pay_id [101, 500]: 500 diamonds -> 1x 720001, limit 15) and pay_type 2
    cash gifts (real money; not handled, error 9951)
  * spar_laboratory_task: 2 quests per phase (task_type 137: num 5000000,
    jump [40031 Search_Resource, 102]; task_type 122: num 10, jump [40042
    RadarWeakGuide]; task_limit 5; reward 720001 x1 per completion)

Client protocol (FireCrystalLabCtrl / FireCrystalLabSubPanel / GetView):
  notify_spar_laboratory_activity {data{id,starttime,endtime,
      quests[{id,count,receive_count}], gifts[{id,count}], exchanges[{id,count}]}}
  notify_spar_laboratory_quest_update {quest{id,count,receive_count}}
  req_spar_laboratory_exchange {id,count} -> {code, exchange{id,count}}
  req_spar_laboratory_buy_gift_by_diamond {gift_id,count}
      -> {code, gift{id,count}}
  req_spar_laboratory_get_quest_reward {quest_id}
      -> {code, quest{id,count,receive_count}, rewards[]}
  client error codes: 9951 pay type error, 9952 gift limit, 9953 quest can not
  receive, 9954 exchange limit, 9955 gift not exist, 9956 laboratory not open;
  51 item not enough.

Server state data["spar_laboratory"] (one instance per phase, reset when the
phase changes):
  {activity_id, starttime, endtime,
   quests: {qid: {count, receive_count, acc}},
   gifts: {gid: purchased_count}, exchanges: {eid: exchanged_count}}

ESTIMATED parts (flagged in config["meta"]["estimated"]):
  * schedule: crystal era anchor = server day 155 (module 32 Crystal_4_To_5),
    then the four 48 h phases rotate in id order (the client only consumes the
    server-pushed start/end times; activity_prefab has no calendar anchor).
  * quest triggers: task_type 137 counts world-map gathering of the resource in
    jump[1] (meat 102) - num gathered = +1 unit; task_type 122 counts completed
    radar/intel events (1 event = +1 progress, num events = +1 unit), up to
    task_limit units.  Claiming (get_quest_reward) grants reward x available
    units and sets receive_count = count.

Legacy fixtures (no natural_start) delegate to the previous features_more
handlers.  Natural accounts before the anchor get 9956 (not open) with no
state/audit mutation.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

E_ITEM = 51
E_COND = 3503
E_GIFT_PAYTYPE = 9951
E_GIFT_LIMIT = 9952
E_QUEST_NOT_RECEIVE = 9953
E_EXCHANGE_LIMIT = 9954
E_GIFT_NOT_EXIST = 9955
E_LAB_NOT_OPEN = 9956

REQ_NAMES = (
    "req_spar_laboratory_exchange",
    "req_spar_laboratory_buy_gift_by_diamond",
    "req_spar_laboratory_get_quest_reward",
)
_CFG = None
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "spar_laboratory_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _now() -> int:
    return int(time.time())


def _res_ids() -> set[int]:
    try:
        return set(experts._res_ids())
    except Exception:  # noqa: BLE001
        return {101, 102, 103, 104, 105, 106, 107}


# ---------------------------------------------------------------------------
# schedule (estimated anchor / rotation)
# ---------------------------------------------------------------------------

def _open_mid(data: dict, now: int) -> int:
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or int(now)
    return int(created) - (int(created) % 86400)


def anchor_ts(data: dict, now: int | None = None) -> int:
    sch = config()["schedule"]
    now = _now() if now is None else int(now)
    # server day 1 starts at open_mid, so day N starts at open_mid + (N-1) days
    return _open_mid(data, now) + (_int(sch.get("anchor_day"), 155) - 1) * 86400


def current_activity(data: dict, now: int | None = None) -> dict | None:
    """Active phase: {id, starttime, endtime, index} or None before the anchor."""
    now = _now() if now is None else int(now)
    sch = config()["schedule"]
    phase = max(1, _int(sch.get("phase_seconds"), 172800))
    acts = [int(x) for x in (sch.get("activities") or [])]
    if not acts:
        return None
    if event_force.enabled(data):
        start, end, _b = event_force.times(data, now)
        return {"id": acts[0], "starttime": int(start), "endtime": int(end),
                "index": 0}
    anchor = anchor_ts(data, now)
    if now < anchor:
        return None
    idx = (now - anchor) // phase
    start = anchor + idx * phase
    aid = acts[idx % len(acts)]
    return {"id": aid, "starttime": int(start), "endtime": int(start + phase),
            "index": int(idx)}


def activity_cfg(aid: int) -> dict:
    return (config().get("activities") or {}).get(str(int(aid))) or {}


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _peek(data: dict, cur: dict | None) -> dict | None:
    if not cur:
        return None
    s = data.get("spar_laboratory")
    if not isinstance(s, dict):
        return None
    if _int(s.get("activity_id")) != cur["id"] or _int(s.get("starttime")) != cur["starttime"]:
        return None
    return s


def _fresh(cur: dict) -> dict:
    return {"activity_id": cur["id"], "starttime": cur["starttime"],
            "endtime": cur["endtime"], "quests": {}, "gifts": {}, "exchanges": {}}


def ensure_phase(data: dict, cur: dict) -> dict:
    s = _peek(data, cur)
    if s is None:
        s = _fresh(cur)
        data["spar_laboratory"] = s
    for f in ("quests", "gifts", "exchanges"):
        if not isinstance(s.get(f), dict):
            s[f] = {}
    return s


def _quest_state(s: dict | None, qid: int) -> dict:
    q = ((s or {}).get("quests") or {}).get(str(int(qid)))
    if not isinstance(q, dict):
        return {"count": 0, "receive_count": 0, "acc": 0}
    return {"count": _int(q.get("count")), "receive_count": _int(q.get("receive_count")),
            "acc": _int(q.get("acc"))}


def activity_payload(data: dict, now: int | None = None) -> dict | None:
    """notify_spar_laboratory_activity payload (read-only)."""
    now = _now() if now is None else int(now)
    cur = current_activity(data, now)
    if not cur:
        return None
    acfg = activity_cfg(cur["id"])
    s = _peek(data, cur)
    quests = []
    for qid in sorted((acfg.get("quests") or {}).keys(), key=lambda x: int(x)):
        qs = _quest_state(s, int(qid))
        quests.append({"id": int(qid), "count": qs["count"], "receive_count": qs["receive_count"]})
    gifts = [{"id": int(gid), "count": _int(((s or {}).get("gifts") or {}).get(str(int(gid))))}
             for gid in sorted((acfg.get("gifts") or {}).keys(), key=lambda x: int(x))]
    exchanges = [{"id": int(eid), "count": _int(((s or {}).get("exchanges") or {}).get(str(int(eid))))}
                 for eid in sorted((acfg.get("exchanges") or {}).keys(), key=lambda x: int(x))]
    return {"data": {"id": int(cur["id"]), "starttime": int(cur["starttime"]),
                     "endtime": int(cur["endtime"]), "quests": quests,
                     "gifts": gifts, "exchanges": exchanges}}


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Login push: notify_spar_laboratory_activity when a phase is active."""
    now = _now() if now is None else int(now)
    payload = activity_payload(state.data, now)
    if not payload:
        return []
    return [("notify_spar_laboratory_activity", payload)]


def tick(srv, conn, now: int | None = None) -> bool:
    """Announce/initialise the active phase (and every new phase) once."""
    st = srv.state
    now = _now() if now is None else int(now)
    cur = current_activity(st.data, now)
    if not cur:
        return False
    if _peek(st.data, cur) is not None:
        return False
    with st.lock:
        s = ensure_phase(st.data, cur)
        st.save()
        st.audit("spar_laboratory_phase_start", category="laboratory",
                 after={"activity_id": cur["id"], "starttime": cur["starttime"],
                        "endtime": cur["endtime"]},
                 detail={"phase_index": cur["index"], "estimated_schedule": True})
        payload = activity_payload(st.data, now)
    if payload:
        push(srv, conn, "notify_spar_laboratory_activity", payload)
    return True


# ---------------------------------------------------------------------------
# quest progress hooks (estimated triggers)
# ---------------------------------------------------------------------------

def _add_progress(st, task_type: int, amount: int, now: int, res_id: int | None = None) -> list[dict]:
    if not st.data.get("natural_start") or _int(amount) <= 0:
        return []
    cur = current_activity(st.data, now)
    if not cur:
        return []
    acfg = activity_cfg(cur["id"])
    qcfgs = acfg.get("quests") or {}
    if not any(_int(q.get("task_type")) == int(task_type) for q in qcfgs.values()):
        return []
    updates = []
    with st.lock:
        s = _peek(st.data, cur)
        if s is None:
            s = ensure_phase(st.data, cur)
        dirty = False
        for qid, qcfg in sorted(qcfgs.items(), key=lambda kv: int(kv[0])):
            if _int(qcfg.get("task_type")) != int(task_type):
                continue
            if int(task_type) == 137:
                jump = qcfg.get("jump") or []
                if len(jump) >= 2 and int(jump[1]) != int(res_id or 0):
                    continue
            limit = max(0, _int(qcfg.get("task_limit")))
            num = max(1, _int(qcfg.get("num")))
            qs = s["quests"].setdefault(str(int(qid)), {"count": 0, "receive_count": 0, "acc": 0})
            if _int(qs.get("count")) >= limit:
                continue
            qs["acc"] = _int(qs.get("acc")) + int(amount)
            dirty = True
            gained = 0
            while _int(qs["acc"]) >= num and _int(qs["count"]) < limit:
                qs["acc"] = _int(qs["acc"]) - num
                qs["count"] = _int(qs["count"]) + 1
                gained += 1
            if gained:
                updates.append({"quest": {"id": int(qid), "count": _int(qs["count"]),
                                          "receive_count": _int(qs["receive_count"])}})
                st.audit("spar_laboratory_quest_progress", category="laboratory",
                         before={"id": int(qid), "count": _int(qs["count"]) - gained},
                         after={"id": int(qid), "count": _int(qs["count"])},
                         detail={"activity_id": cur["id"], "task_type": int(task_type),
                                 "acc": _int(qs["acc"]), "num": num, "task_limit": limit,
                                 "estimated_trigger": True})
        if dirty:
            st.save()
    return updates


def on_resource_gathered(st, res_id: int, amount: int, now: int | None = None) -> list[dict]:
    """World-map gather completion hook (task_type 137, jump resource id)."""
    return _add_progress(st, 137, _int(amount), _int(now or _now()), res_id=_int(res_id))


def on_intel_event(st, now: int | None = None, count: int = 1) -> list[dict]:
    """Radar/intel event completion hook (task_type 122)."""
    return _add_progress(st, 122, _int(count), _int(now or _now()))


# ---------------------------------------------------------------------------
# helpers for reward / currency movement
# ---------------------------------------------------------------------------

def _push_grant(srv, conn, res_add, bag_add):
    if res_add:
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res_add})
    if bag_add:
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": bag_add})


def _pay_from_inventory(st, iid: int, need: int) -> dict:
    """Deduct need>0 from resources or backpack; returns the push descriptor."""
    if iid in _res_ids():
        st.spend(iid, need)
        st.note_resource_reason(iid, "spar_laboratory")
        return {"kind": "res", "id": int(iid), "count": need}
    st.add_item(str(iid), -need)
    return {"kind": "bag", "id": int(iid), "count": need}


def _push_paid(srv, conn, paid):
    if paid["kind"] == "res":
        push(srv, conn, "notify_resource_update",
             {"type": "del", "data": [{"id": paid["id"], "count": paid["count"]}]})
    else:
        push(srv, conn, "notify_backpack_update",
             {"type": "del", "data": [{"id": paid["id"], "count": paid["count"]}]})


# ---------------------------------------------------------------------------
# handlers (natural accounts only; legacy delegates to features_more)
# ---------------------------------------------------------------------------

def h_spar_laboratory_exchange(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_laboratory_exchange")
        return orig(srv, conn, req) if orig is not None else ok()
    req = req or {}
    now = _now()
    cur = current_activity(st.data, now)
    if not cur:
        return ok(code=E_LAB_NOT_OPEN)
    eid = _int(req.get("id"))
    cnt = _int(req.get("count"), 1)
    if eid <= 0 or cnt <= 0:
        return ok(code=E_COND)
    ecfg = (activity_cfg(cur["id"]).get("exchanges") or {}).get(str(eid))
    if not isinstance(ecfg, dict):
        return ok(code=E_COND)
    limit = _int(ecfg.get("limit"))
    consume = {str(int(k)): _int(v) for k, v in (ecfg.get("consume") or {}).items()}
    token = _int(config()["rules"].get("token_item"), 720001)
    with st.lock:
        s = ensure_phase(st.data, cur)
        bought = _int((s.get("exchanges") or {}).get(str(eid)))
        if limit > 0 and bought + cnt > limit:
            return ok(code=E_EXCHANGE_LIMIT)
        need = sum(v * cnt for v in consume.values())
        for tid, cost in consume.items():
            if st.item_count(tid) < cost * cnt:
                return ok(code=E_ITEM)
        paid = _pay_from_inventory(st, token, need)
        reward_pairs = [[int(iid), int(amt) * cnt] for iid, amt in (ecfg.get("reward") or [])]
        out, res_add, bag_add = experts._grant_pairs(st, reward_pairs, "spar_laboratory_exchange")
        s["exchanges"][str(eid)] = bought + cnt
        st.save()
        st.audit("spar_laboratory_exchange", category="laboratory",
                 before={"id": eid, "count": bought},
                 after={"id": eid, "count": bought + cnt},
                 detail={"activity_id": cur["id"], "consume": {token: need},
                         "rewards": out})
        new_count = bought + cnt
    _push_paid(srv, conn, paid)
    _push_grant(srv, conn, res_add, bag_add)
    return ok(exchange={"id": eid, "count": new_count})


def h_spar_laboratory_buy_gift_by_diamond(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_laboratory_buy_gift_by_diamond")
        return orig(srv, conn, req) if orig is not None else ok()
    req = req or {}
    now = _now()
    cur = current_activity(st.data, now)
    if not cur:
        return ok(code=E_LAB_NOT_OPEN)
    gid = _int(req.get("gift_id"))
    cnt = _int(req.get("count"), 1)
    gcfg = (activity_cfg(cur["id"]).get("gifts") or {}).get(str(gid))
    if not isinstance(gcfg, dict):
        return ok(code=E_GIFT_NOT_EXIST)
    if _int(gcfg.get("pay_type")) != 1:
        return ok(code=E_GIFT_PAYTYPE)  # cash-only gift (pay_type 2)
    if cnt <= 0:
        return ok(code=E_COND)
    pay_id = gcfg.get("pay_id") or []
    if len(pay_id) < 2:
        return ok(code=E_GIFT_PAYTYPE)
    cur_id, price = _int(pay_id[0]), _int(pay_id[1])
    limit = _int(gcfg.get("limit"))
    with st.lock:
        s = ensure_phase(st.data, cur)
        bought = _int((s.get("gifts") or {}).get(str(gid)))
        if limit > 0 and bought + cnt > limit:
            return ok(code=E_GIFT_LIMIT)
        need = price * cnt
        if cur_id in _res_ids():
            if st.res(str(cur_id)) < need:
                return ok(code=E_ITEM)
        elif st.item_count(str(cur_id)) < need:
            return ok(code=E_ITEM)
        paid = _pay_from_inventory(st, cur_id, need)
        reward_pairs = [[int(iid), int(amt) * cnt] for iid, amt in (gcfg.get("reward") or [])]
        out, res_add, bag_add = experts._grant_pairs(st, reward_pairs, "spar_laboratory_gift")
        s["gifts"][str(gid)] = bought + cnt
        st.save()
        st.audit("spar_laboratory_gift_buy", category="laboratory",
                 before={"id": gid, "count": bought},
                 after={"id": gid, "count": bought + cnt},
                 detail={"activity_id": cur["id"], "pay_id": [cur_id, need],
                         "rewards": out})
        new_count = bought + cnt
    _push_paid(srv, conn, paid)
    _push_grant(srv, conn, res_add, bag_add)
    return ok(gift={"id": gid, "count": new_count})


def h_spar_laboratory_get_quest_reward(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_spar_laboratory_get_quest_reward")
        return orig(srv, conn, req) if orig is not None else ok()
    req = req or {}
    now = _now()
    cur = current_activity(st.data, now)
    if not cur:
        return ok(code=E_LAB_NOT_OPEN)
    qid = _int(req.get("quest_id"))
    qcfg = (activity_cfg(cur["id"]).get("quests") or {}).get(str(qid))
    if not isinstance(qcfg, dict):
        return ok(code=E_COND)
    with st.lock:
        s = ensure_phase(st.data, cur)
        qs = s["quests"].setdefault(str(qid), {"count": 0, "receive_count": 0, "acc": 0})
        claimable = _int(qs.get("count")) - _int(qs.get("receive_count"))
        if claimable <= 0:
            return ok(code=E_QUEST_NOT_RECEIVE)
        before_recv = _int(qs.get("receive_count"))
        reward_pairs = [[int(iid), int(amt) * claimable] for iid, amt in (qcfg.get("reward") or [])]
        out, res_add, bag_add = experts._grant_pairs(st, reward_pairs, "spar_laboratory_quest")
        qs["receive_count"] = _int(qs.get("count"))
        st.save()
        st.audit("spar_laboratory_quest_reward", category="laboratory",
                 before={"id": qid, "receive_count": before_recv},
                 after={"id": qid, "receive_count": _int(qs["receive_count"]),
                        "count": _int(qs["count"])},
                 detail={"activity_id": cur["id"], "claimable": claimable, "rewards": out})
        quest = {"id": int(qid), "count": _int(qs["count"]),
                 "receive_count": _int(qs["receive_count"])}
    _push_grant(srv, conn, res_add, bag_add)
    return ok(quest=quest, rewards=out)


def install():
    features.HANDLERS["req_spar_laboratory_exchange"] = h_spar_laboratory_exchange
    features.HANDLERS["req_spar_laboratory_buy_gift_by_diamond"] = h_spar_laboratory_buy_gift_by_diamond
    features.HANDLERS["req_spar_laboratory_get_quest_reward"] = h_spar_laboratory_get_quest_reward


install()
