"""Gourmet Rally / Thanksgiving BP (activity 2909001, activity_type 2909).

Config: tools/thanksgiving_bp_config.json (gen_thanksgiving_bp_config.py).

Client evidence: CommonSpecialPassCheckCtrl / Read / Helper /
CommonSpecialPassCheckSubView / Item / RankSubView, activity_prefab[2909001]
("Gourmet Rally", thanksgiving_alliancebp_ui_02), English texts
thanksgiving_alliancebp_desc_01 (rules) + ui_01..09 + mail_01..03, proto
15681..15683 (requests), 15690..15692 (notifies), errcode 11871..11878.

Mechanics:
  * Points (integral): "Submit dishes in [Feast Preparations] to earn this
    event's Points, raise your level, and unlock rewards." -> feast_prep
    req_thanksgiving_menu_submit_dishes grants its personal integral
    (gain_p) 1:1 to this activity through feast_prep.SUBMIT_HOOKS.
  * 3 reward groups x 21 levels (integral_num 0, 3000, ..., 30000, 36000,
    ..., 90000). reward_group is chosen from thanksgiving_bp_group_condition
    (server_day 1 -> 1; 70 + city_lv 30 -> 2; 225 + city_lv 30 -> 3; city_lv
    is the Furnace level from building 301).
  * Tracks: type 1 = free (rewards01), type 2 = Fine Dining (rewards02,
    paid), type 3 = Gastronomic Delights (rewards03, paid). No payment
    provider exists, so types 2/3 are never unlocked in natural play
    (privilege_mark only ever reports id 1); purchase notifies are not
    emitted.
  * req_thanksgiving_bp_get_reward {id, stage} -> {code, receive_type
    [{k: type, v: true}]}; req_thanksgiving_bp_get_all_reward -> {code,
    rewards, received_mark}; claims grant through experts._grant_pairs
    (ledger thanksgiving_bp_reward) with audit.
  * req_thanksgiving_bp_alliance_member_rank: requires a real alliance (else
    11878 no_alliance); lists alliance members with points > 0 (single real
    account: only own contribution, no fake members).
  * Schedule (estimated, aligned with feast_prep): 28-day cycle anchored to
    the account opening UTC midnight, offset 19 -> cycle days 20..26
    (604800 s = activity_prefab BuildMeta duration [604800, 0]).
  * Expiry at end_ts: earned but unclaimed rewards are mailed with
    mail_bp 10149 (subType 149, 30 days) + archive history + audit
    thanksgiving_bp_expire; next window opens a new serial.
  * Reads are read-only at init: notify_thanksgiving_bp_info (during window).
  * Legacy non-natural accounts delegate to the captured thanksgiving family.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "thanksgiving_bp"
ACT_ID = 2909001
D = 86400

E_CONF = 11871
E_REPEAT_BUY = 11872
E_EMPTY_REWARD = 11873
E_ALREADY_GET = 11874
E_BUY_ORDER = 11875
E_BUY_GROUP = 11876
E_INTEGRAL = 11877
E_NO_ALLIANCE = 11878

REQ_NAMES = (
    "req_thanksgiving_bp_get_reward",
    "req_thanksgiving_bp_get_all_reward",
    "req_thanksgiving_bp_alliance_member_rank",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG: dict | None = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "thanksgiving_bp_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[thanksgiving_bp] config load failed: %r" % (e,), flush=True)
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


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    if not isinstance(b, dict):
        b = (data.get("buildings") or {}).get(301)
    return _int((b or {}).get("lv")) if isinstance(b, dict) else 0


def _cur_alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    return a if isinstance(a, dict) and a.get("aid") else None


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
                        title: str, content: str, rewards: list[dict], life: int = 0) -> dict:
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


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle anchored to account opening UTC midnight,
    offset 19 -> active cycle days 20..26 (604800 s = prefab duration)."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "start_ts": 0, "end_ts": 0, "real_end_ts": 0,
        "serial_no": 0, "cycle_index": 0, "cycle_start": 0, "server_day": 0, "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * D
    off = max(0, _int(sc.get("offset_days"), 19)) * D
    act = max(1, _int(sc.get("active_days"), 7)) * D
    grace = max(0, _int(sc.get("grace_seconds"), 0))
    if event_force.enabled(data):
        w = event_force.window(data, now)
        w["real_end_ts"] = w["end_ts"]
        w["server_day"] = _server_day(data, now)
        return w
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    idx = (now - anchor) // cyc
    cycle_start = anchor + idx * cyc
    start = cycle_start + off
    end = start + act
    real_end = end + grace
    if not (start <= now < real_end):
        return empty
    return {
        "active": True, "start_ts": start, "end_ts": end, "real_end_ts": real_end,
        "serial_no": idx + 1, "cycle_index": idx, "cycle_start": cycle_start,
        "server_day": _server_day(data, now), "anchor": anchor,
    }


# ---------------------------------------------------------------------------
# config helpers
# ---------------------------------------------------------------------------

def _rows() -> list[dict]:
    return list(config().get("reward") or [])


def _rows_for(group: int) -> list[dict]:
    g = _int(group, 1)
    return sorted([r for r in _rows() if _int(r.get("reward_group")) == g],
                  key=lambda r: _int(r.get("level")))


def _row_for(group: int, stage: int) -> dict | None:
    for r in _rows_for(group):
        if _int(r.get("level")) == _int(stage):
            return r
    return None


def reward_group_for(data: dict, now: int) -> int:
    """Pick the largest group_condition row whose server_day and city_lv
    (Furnace level) requirements are both satisfied; fallback first row."""
    rows = sorted(config().get("group_condition") or [], key=lambda r: _int(r.get("server_day")))
    sday = _server_day(data, now)
    flv = _furnace_lv(data)
    chosen = _int((rows[0] if rows else {}).get("reward_group"), 1)
    for r in rows:
        if _int(r.get("server_day")) <= sday and _int(r.get("city_lv")) <= flv:
            chosen = _int(r.get("reward_group"), chosen)
    return chosen


def _track_key(t: int) -> str:
    return str(int(t))


def _track_rewards(row: dict, t: int) -> list[list[int]]:
    key = {1: "rewards01", 2: "rewards02", 3: "rewards03"}.get(int(t))
    return [[_int(p[0]), _int(p[1])] for p in (row.get(key) or [])] if key else []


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
    cur.setdefault("integral", 0)
    cur.setdefault("contributions", {})
    rec = cur.setdefault("received", {})
    for t in ("1", "2", "3"):
        rec.setdefault(t, [])
    priv = cur.setdefault("privilege", {})
    priv.setdefault("2", False)
    priv.setdefault("3", False)
    cur.setdefault("group", 1)
    cur.setdefault("reward_group", 1)


def _rec_set(cur: dict, t: int) -> set[int]:
    return {_int(x) for x in ((cur.get("received") or {}).get(_track_key(t)) or [])}


def _mark_received(cur: dict, t: int, stage: int) -> None:
    lst = cur["received"].setdefault(_track_key(t), [])
    if _int(stage) not in {_int(x) for x in lst}:
        lst.append(_int(stage))
    cur["received"][_track_key(t)] = sorted({_int(x) for x in lst})


def _is_priv(cur: dict, t: int) -> bool:
    if int(t) == 1:
        return True
    return bool((cur.get("privilege") or {}).get(_track_key(t)))


def _seed_integral(data: dict, sch: dict) -> int:
    """Estimated seed: if the Harvest Festival menu already accumulated
    personal integral this cycle, start the BP with the same points."""
    try:
        import feast_prep as FP
        fp_cur = FP._current(data)
        if isinstance(fp_cur, dict) and _int(fp_cur.get("cycle_index")) == _int(sch["cycle_index"]):
            return max(0, _int((fp_cur.get("menu") or {}).get("integral")))
    except Exception:  # noqa: BLE001
        pass
    return 0


def _info_payload(cur: dict) -> dict:
    rm = []
    for t in (1, 2, 3):
        stages = sorted(_rec_set(cur, t))
        if stages:
            rm.append({"type": t, "value": [{"id": s, "value": True} for s in stages]})
    priv = [{"id": 1, "value": True}]
    if _is_priv(cur, 2):
        priv.append({"id": 2, "value": True})
    if _is_priv(cur, 3):
        priv.append({"id": 3, "value": True})
    return {
        "id": ACT_ID, "start_ts": _int(cur.get("start_ts")), "end_ts": _int(cur.get("end_ts")),
        "serial_no": _int(cur.get("serial_no")), "integral": _int(cur.get("integral")),
        "group": _int(cur.get("group"), 1), "reward_group": _int(cur.get("reward_group"), 1),
        "received_mark": rm, "privilege_mark": priv,
    }


def _new_state(st, sch: dict, now: int) -> dict:
    rg = reward_group_for(st.data, now)
    seed = _seed_integral(st.data, sch)
    contrib = {}
    if seed > 0:
        contrib[str(_uid(st.data))] = {"integral": seed, "time": int(now)}
    cur = {
        "id": ACT_ID, "start_ts": _int(sch["start_ts"]), "end_ts": _int(sch["end_ts"]),
        "real_end_ts": _int(sch["real_end_ts"]), "serial_no": _int(sch["serial_no"]),
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "group": _int((config().get("config") or {}).get("group"), 1),
        "bp_type": _int((config().get("config") or {}).get("bp_type")),
        "reward_group": rg, "server_day": _int(sch["server_day"]), "city_lv": _furnace_lv(st.data),
        "day_key": _utc_day(now), "integral": seed, "contributions": contrib,
        "received": {"1": [], "2": [], "3": []}, "privilege": {"2": False, "3": False},
        "created_ts": int(now), "updated_ts": int(now), "settled": False,
        "archived": False, "archive_reason": "",
    }
    return cur


def _unclaimed_pairs(cur: dict) -> tuple[list[list[int]], list[dict]]:
    """Earned but unclaimed rewards for all unlocked tracks (free + bought)."""
    integral = _int(cur.get("integral"))
    pairs: list[list[int]] = []
    detail: list[dict] = []
    for row in _rows_for(cur.get("reward_group")):
        if _int(row.get("integral_num")) > integral:
            continue
        stage = _int(row.get("level"))
        for t in (1, 2, 3):
            if not _is_priv(cur, t):
                continue
            if stage in _rec_set(cur, t):
                continue
            rp = _track_rewards(row, t)
            if not rp:
                continue
            pairs.extend(rp)
            detail.append({"stage": stage, "type": t, "rewards": _pairs_out(rp)})
    return pairs, detail


def _expire_locked(st, root: dict, cur: dict, now: int, pushes: list) -> None:
    _day_fields(cur)
    cfg = config().get("config") or {}
    mail_tpl = _int(cfg.get("mail_bp"), 10149)
    _pairs, detail = _unclaimed_pairs(cur)
    rewards = _pairs_out(_pairs)
    mail_id = 0
    if rewards:
        mc = (config().get("mails") or {}).get(str(mail_tpl)) or {}
        texts = config().get("texts") or {}
        title = texts.get("thanksgiving_alliancebp_mail_01") or "[Gourmet Rally] Reward Reissuance"
        body = texts.get("thanksgiving_alliancebp_mail_02") or \
            "Here are your earned but unclaimed rewards from the [Gourmet Rally] event:"
        m = _append_mail_locked(st.data, now, mail_tpl, _int(mc.get("sub_type"), 149),
                                title, body, rewards, _int(mc.get("life"), 0) or 2592000)
        mail_id = _int(m.get("id"))
        pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
    cur["settled"] = True
    cur["archived"] = True
    cur["archive_reason"] = "expired"
    cur["archived_ts"] = int(now)
    root.setdefault("history", []).append({
        "serial_no": _int(cur.get("serial_no")), "cycle_index": _int(cur.get("cycle_index")),
        "reward_group": _int(cur.get("reward_group")), "integral": _int(cur.get("integral")),
        "received": {k: sorted(_rec_set(cur, int(k))) for k in ("1", "2", "3")},
        "mail_id": mail_id, "mail_rewards": rewards, "reason": "expired", "archived_ts": int(now),
    })
    del root["history"][:-12]
    root["current"] = None
    st.audit("thanksgiving_bp_expire", category="event", detail={
        "activity_id": ACT_ID, "serial_no": _int(cur.get("serial_no")),
        "integral": _int(cur.get("integral")), "reward_group": _int(cur.get("reward_group")),
        "mail_id": mail_id, "task_mail_id": mail_tpl, "rewards": rewards,
        "unclaimed": detail})


def _maintain_locked(st, sch: dict, now: int, pushes: list) -> tuple[dict | None, bool]:
    data = st.data
    root = _root(data)
    cur = _current(data)
    changed = False
    if cur is not None:
        _day_fields(cur)
        if now >= _int(cur.get("real_end_ts")) or \
                (sch["active"] and _int(sch["serial_no"]) != _int(cur.get("serial_no"))):
            _expire_locked(st, root, cur, now, pushes)
            cur = None
            changed = True
    if cur is None and sch["active"]:
        root = _root(data, create=True)
        cur = _new_state(st, sch, now)
        root["current"] = cur
        changed = True
        st.audit("thanksgiving_bp_start", category="event", detail={
            "activity_id": ACT_ID, "cycle_index": _int(cur["cycle_index"]),
            "serial_no": _int(cur["serial_no"]), "reward_group": _int(cur["reward_group"]),
            "server_day": _int(cur["server_day"]), "city_lv": _int(cur["city_lv"]),
            "seed_integral": _int(cur["integral"])})
        pushes.append(("notify_thanksgiving_bp_info", {"info": _info_payload(cur)}))
    if cur is not None and not cur.get("archived"):
        day = _utc_day(now)
        if _int(cur.get("day_key")) != day:
            cur["day_key"] = day
            changed = True
    if changed and cur is not None:
        cur["updated_ts"] = int(now)
    return cur, changed


def _view_state(data: dict, sch: dict, now: int) -> dict:
    seed = _seed_integral(data, sch)
    return {
        "id": ACT_ID, "start_ts": sch["start_ts"], "end_ts": sch["end_ts"], "serial_no": sch["serial_no"],
        "group": _int((config().get("config") or {}).get("group"), 1),
        "reward_group": reward_group_for(data, now), "integral": seed,
        "received": {"1": [], "2": [], "3": []}, "privilege": {"2": False, "3": False},
        "contributions": {}, "archived": False,
    }


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init: notify_thanksgiving_bp_info during the window."""
    now = _now() if now is None else int(now)
    data = state.data
    if not _natural(data):
        return []
    sch = schedule(data, now)
    if not sch["active"]:
        return []
    cur = _current(data)
    if cur is not None and _int(cur.get("serial_no")) != _int(sch["serial_no"]):
        cur = None
    view = cur if cur is not None else _view_state(data, sch, now)
    return [("notify_thanksgiving_bp_info", {"info": _info_payload(view)})]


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
# feast_prep integration (points from submitting dishes)
# ---------------------------------------------------------------------------

def add_integral_from_feast(st, pushes: list, now: int, gain_p: int,
                            menu_act_id: int = 0) -> bool:
    """Called from feast_prep submit_dishes hook (lock held by caller).
    Adds the personal points earned by the submitted dishes 1:1 to the
    Gourmet Rally integral and pushes notify_thanksgiving_bp_integral_update."""
    data = st.data
    if not _natural(data):
        return False
    cur = _current(data)
    if cur is None or cur.get("archived"):
        return False
    if not (_int(cur.get("start_ts")) <= int(now) < _int(cur.get("end_ts"))):
        return False
    gain = _int(gain_p)
    if gain <= 0:
        return False
    uid = _uid(data)
    before = _int(cur.get("integral"))
    cur["integral"] = before + gain
    c = cur.setdefault("contributions", {}).setdefault(
        str(uid), {"integral": 0, "time": int(now)})
    c["integral"] = _int(c.get("integral")) + gain
    c["time"] = int(now)
    cur["updated_ts"] = int(now)
    pushes.append(("notify_thanksgiving_bp_integral_update",
                   {"id": ACT_ID, "integral": _int(cur["integral"])}))
    st.audit("thanksgiving_bp_integral", category="event", before={"integral": before},
             after={"integral": _int(cur["integral"])},
             detail={"activity_id": ACT_ID, "uid": uid, "gain": gain,
                     "integral": _int(cur["integral"]), "source": "feast_prep_submit_dishes",
                     "menu_activity_id": _int(menu_act_id)})
    return True


def _feast_hook(st, pushes, now, gain_p, menu_act_id) -> None:
    add_integral_from_feast(st, pushes, now, gain_p, menu_act_id)


def _register_hooks() -> None:
    try:
        import feast_prep
        hooks = getattr(feast_prep, "SUBMIT_HOOKS", None)
        if hooks is not None and _feast_hook not in hooks:
            hooks.append(_feast_hook)
    except Exception as e:  # noqa: BLE001
        print("[thanksgiving_bp] hook registration failed: %r" % (e,), flush=True)


# ---------------------------------------------------------------------------
# request dispatch
# ---------------------------------------------------------------------------

def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev is not None else ok(code=E_CONF)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        cur, changed = _maintain_locked(st, sch, now, pushes)
        resp = ok(code=E_CONF)
        mut = False
        if cur is not None:
            if _int((req or {}).get("id")) != ACT_ID:
                resp = ok(code=E_CONF)
            elif not sch["active"]:
                resp = ok(code=E_CONF)
            else:
                resp, mut = fn(st, cur, now, req or {}, pushes, sch)
        if changed or mut:
            if cur is not None:
                cur["updated_ts"] = int(now)
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


def _grant(st, pairs: list[list[int]], pushes: list) -> tuple[list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, "thanksgiving_bp_reward")
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return res_add, bag_add


def _get_reward(st, cur, now, req, pushes, sch):
    stage = _int(req.get("stage"))
    row = _row_for(cur.get("reward_group"), stage)
    if row is None:
        return ok(code=E_CONF), False
    integral = _int(cur.get("integral"))
    if integral < _int(row.get("integral_num")):
        return ok(code=E_INTEGRAL), False
    # Determine claimable tracks for this stage.
    claimable: list[tuple[int, list[list[int]]]] = []
    any_reward = False
    allowed_any = False
    for t in (1, 2, 3):
        rp = _track_rewards(row, t)
        if rp:
            any_reward = True
        if not _is_priv(cur, t) or not rp:
            continue
        allowed_any = True
        if stage in _rec_set(cur, t):
            continue
        claimable.append((t, rp))
    if not claimable:
        if not any_reward or not allowed_any:
            return ok(code=E_EMPTY_REWARD), False
        return ok(code=E_ALREADY_GET), False
    pairs: list[list[int]] = []
    for t, rp in claimable:
        pairs.extend(rp)
        _mark_received(cur, t, stage)
    _grant(st, pairs, pushes)
    receive_type = [{"k": t, "v": True} for t, _ in claimable]
    st.audit("thanksgiving_bp_get_reward", category="event", detail={
        "activity_id": ACT_ID, "stage": stage, "level": _int(row.get("level")),
        "integral": integral, "integral_num": _int(row.get("integral_num")),
        "reward_group": _int(cur.get("reward_group")), "types": [t for t, _ in claimable],
        "rewards": _pairs_out(pairs), "ledger_reason": "thanksgiving_bp_reward"})
    return ok(receive_type=receive_type), True


def _get_all_reward(st, cur, now, req, pushes, sch):
    integral = _int(cur.get("integral"))
    rows = _rows_for(cur.get("reward_group"))
    if not rows:
        return ok(code=E_CONF), False
    pairs: list[list[int]] = []
    claimed: list[dict] = []
    allowed_any = False
    reachable_any = False
    for row in rows:
        if _int(row.get("integral_num")) > integral:
            continue
        reachable_any = True
        stage = _int(row.get("level"))
        for t in (1, 2, 3):
            rp = _track_rewards(row, t)
            if not rp:
                continue
            if not _is_priv(cur, t):
                continue
            allowed_any = True
            if stage in _rec_set(cur, t):
                continue
            pairs.extend(rp)
            _mark_received(cur, t, stage)
            claimed.append({"stage": stage, "type": t})
    if not claimed:
        if not reachable_any:
            return ok(code=E_INTEGRAL), False
        if not allowed_any:
            return ok(code=E_EMPTY_REWARD), False
        return ok(code=E_ALREADY_GET), False
    _grant(st, pairs, pushes)
    rewards = _pairs_out(pairs)
    st.audit("thanksgiving_bp_get_all_reward", category="event", detail={
        "activity_id": ACT_ID, "integral": integral, "reward_group": _int(cur.get("reward_group")),
        "claimed": claimed, "rewards": rewards, "ledger_reason": "thanksgiving_bp_reward"})
    return ok(rewards=rewards, received_mark=_info_payload(cur)["received_mark"]), True


def _alliance_member_rank(st, cur, now, req, pushes, sch):
    data = st.data
    a = _cur_alliance(data)
    if a is None:
        return ok(code=E_NO_ALLIANCE), False
    aid = _int(a.get("aid"))
    member_uids = {_int(m.get("uid")) for m in (a.get("members") or []) if isinstance(m, dict)}
    uid_self = _uid(data)
    if uid_self not in member_uids and _int(a.get("leader")) == uid_self:
        member_uids.add(uid_self)
    rank: list[dict] = []
    for k, c in (cur.get("contributions") or {}).items():
        u = _int(k)
        if u not in member_uids:
            continue
        val = _int((c or {}).get("integral"))
        if val <= 0:
            continue
        rank.append({"uid": u, "data": {"integral": val, "time": _int((c or {}).get("time"))}})
    rank.sort(key=lambda r: (-r["data"]["integral"], r["data"]["time"], r["uid"]))
    st.audit("thanksgiving_bp_rank", category="event", detail={
        "activity_id": ACT_ID, "alliance_id": aid, "members": len(rank),
        "rank_list": rank[:50]})
    return ok(rank_list=rank[:50]), False


# ---------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------

_HANDLERS = {
    "req_thanksgiving_bp_get_reward": _get_reward,
    "req_thanksgiving_bp_get_all_reward": _get_all_reward,
    "req_thanksgiving_bp_alliance_member_rank": _alliance_member_rank,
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

_register_hooks()
