"""Target Integral / Development events (activity_type 2400).

Config: tools/target_integral_config.json (tools/gen_target_integral_config.py)
from the real client configs:
  * activity_prefab 2400001..2400016 + 2400018 (17 events, duration 172800s =
    2 days): Plan your City, Working Overtime, Power Up, Defeat nearby beasts,
    Brothers in Arms, Develop new tech, War Preparation, City Development,
    Grow your heroes, Stand of Arms, Armament Competition (2400011/2400012),
    Officer Project (2400013/2400014), Grow your heroes alt (2400015),
    Defeat nearby beasts alt (2400016), Brothers in Arms alt (2400018).
  * target_activity_conf: 37 warzone_day variants (1, 50, 113, 176, 225, 281,
    323, 701), each with rewards group, rank_reward_limit, login_preview and
    the integral task id list.  conf_idx is the 1-based raw row index sent as
    act_conf_id (client DevelopmentRead.GetActivityConfig indexes the array).
  * target_integral_reward: 218 rows grouped 1..18 with center_lv Furnace
    tiers (highest center_lv <= Furnace level), sort, integral threshold and
    flat reward pairs.  reward_conf_idx carries the 1-based raw row indices.
  * integral_activity_conf: 65 referenced tasks (task_type/condition/num/
    reward) with English descriptions decoded from the client language table.
    Scoring: cumulative quantity * reward // num per task; examples from the
    decoded descriptions: 1 per Building Power, 1 per Tech Power, 1 per minute
    of speedups, 15/50/125 per Rare/Epic/Mythic hero shard, 800 per Essence
    Stone, 50 Hardened Alloy -> 28 (or 216) points, 1 per troop trained at its
    level rate, 3 per point of Chief Gear score, 5 per point of Chief Charm
    score, 800 per Essence Stone, 1500 per Refined Fire Crystal used for a
    building/research.
  * target_rank_reward: stage = activity id, 8 rank bands; only one real
    account exists, so rank = 1 when integral > 0.  At event end, if integral
    >= rank_reward_limit, the rank 1 reward is mailed (mail template 10293,
    claimed through req_mail_receive, 30-day deadline estimated).
  * systemconfig.target_activity: rank_mail_id 10293, reward_mail_id 10010,
    mail_rank_num 10, foreshow_open_condition [1, 7] (Furnace >= 7),
    login_foreshow_activity_id [2400005, 2400018].

Protocols:
  * req_target_integral_get_reward 10251 {id, stage} -> {code}
    errors 8001 already_get / 8002 stage_reward_not_exist /
    8003 conf_not_exist / 8004 not_enough (client game_proto_errcode).
  * req_target_integral_rank 10252 {id, all} -> {code, rank, rank_data,
    all_rank_data}.  rank_data = {key: uid, value: [integral, updated_ts]}.
  * notify_target_integral_info 10281 {info} (login init, read-only)
  * notify_target_integral_prepared 10282 {info} (new slot starts)
  * notify_target_integral_preview 10283 {id, start_ts} (one-time when the
    next slot activity has login_preview=1, within 24h of start, Furnace>=7)
  * notify_target_integral_change_integral 10284 {id, integral} (tick flush
    whenever stored integral differs from the last pushed value)

Schedule (ESTIMATED, see config meta): 2-day slots anchored at the natural
account opening UTC midnight, 17-activity rotation in config id order (34-day
cycle).  Variants are chosen with the server day at slot start (highest
warzone_day <= start day); reward tiers are locked at event start from the
Furnace level then.

Rules / hooks:
  * State data["target_integral"] = {current{...}, preview{...}, history[],
    updated_ts}.  Inactive/closed slots never create state except archiving the
    previous current; non-natural accounts keep the legacy handlers.
  * Hooks write through the active slot only and audit target_integral_score
    (ledger note: item/speedup hooks are fired by GameState.add_item negative
    deltas, so the underlying consume operation keeps its own ledger/audit):
      - GameState.add_item -> on_item_used(item id/count) + on_speedup
      - features_live._pay_cost(purpose="building") -> on_refined_fc(100082)
      - refine_science._pay -> on_refined_fc(100082, "research")
      - features_live._finish_building_queue -> on_building_power
      - research._finish_due -> on_tech_power
      - features_live._finish_barrack_training -> on_troops_trained
      - daily.add_progress -> on_progress(defeat_beast / defeat_polar_terror)
      - lords_equipment._notify_score_delta -> on_equip_score_delta /
        on_gem_score_delta
  * Type 154 (Defeat or Severely Injure Lv. N Troops) requires enemy player
    troop casualties; the server has no other real players, so the hook
    on_enemy_casualties(levels_counts) is exposed but no fake NPC enemy troops
    are invented.  Type 999 is a rule notice (description of promotion point
    differences) and is not scored as a separate task; promotions score
    train-level differences in on_troops_trained.
  * Type 158/159 promotion: training a new troop gives its troop power /
    train-level points; promoting from the previous tier gives the power
    difference / train-level point difference (type 999 description).
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import experts
import features
import live_state
from features import ok, push

_CFG = None
_IR_BY_IDX: dict[int, dict] | None = None
_MOB_CFG = None
_REQ_NAMES = ("req_target_integral_get_reward", "req_target_integral_rank")
_ORIG = {n: features.HANDLERS.get(n) for n in _REQ_NAMES}
E_ALREADY = 8001
E_STAGE = 8002
E_CONF = 8003
E_NOT_ENOUGH = 8004
E_ITEM = 51
E_COND = 3503
RANK_MAIL_LIFE = 30 * 86400  # estimated mail deadline


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "target_integral_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[target_integral] config load failed: %r" % (e,), flush=True)
            _CFG = {"meta": {}, "schedule": {}, "system": {}, "activities": {},
                    "tasks": {}, "integral_rewards": [], "rank_rewards": {},
                    "item_rules": {}}
    return _CFG


def _ir_by_idx() -> dict[int, dict]:
    global _IR_BY_IDX
    if _IR_BY_IDX is None:
        _IR_BY_IDX = {int(r["idx"]): r for r in (config().get("integral_rewards") or [])}
    return _IR_BY_IDX


def _mob_cfg() -> dict:
    global _MOB_CFG
    if _MOB_CFG is None:
        try:
            p = Path(__file__).resolve().parent / "mobilization_config.json"
            _MOB_CFG = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _MOB_CFG = {}
    return _MOB_CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def _natural(data: dict) -> bool:
    return bool((data or {}).get("natural_start"))


def _activity(aid: int) -> dict | None:
    a = (config().get("activities") or {}).get(str(int(aid)))
    return a if isinstance(a, dict) else None


def _variant_tasks(activity: dict, variant: dict) -> list[dict]:
    out = []
    tasks = config().get("tasks") or {}
    for tid in variant.get("integral") or []:
        t = tasks.get(str(int(tid)))
        if isinstance(t, dict):
            out.append(t)
    return out


def _furnace(data: dict) -> int:
    b = ((data or {}).get("buildings") or {}).get("301")
    return _int((b or {}).get("lv")) if isinstance(b, dict) else 0


def _anchor(data: dict, now: int) -> int:
    created = _int((data or {}).get("created")
                   or (data or {}).get("new_player_seeded_ts") or now, now) or now
    return created - (created % 86400)


def server_day(data: dict, now: int | None = None) -> int:
    now = _now() if now is None else int(now)
    anchor = _anchor(data, now)
    return max(1, (int(now) - anchor) // 86400 + 1)


def select_variant(aid: int, day: int) -> dict | None:
    act = _activity(aid)
    if not act:
        return None
    rows = [v for v in act.get("variants") or [] if _int(v.get("warzone_day"), 1) <= int(day)]
    if not rows:
        rows = list(act.get("variants") or [])
    if not rows:
        return None
    # highest warzone_day; tie -> latest raw conf_idx (matches client intent)
    return max(rows, key=lambda v: (_int(v.get("warzone_day"), 1), _int(v.get("conf_idx"))))


def select_reward_rows(group: int, furnace_lv: int) -> list[dict]:
    rows = [r for r in (config().get("integral_rewards") or []) if _int(r.get("group")) == int(group)]
    if not rows:
        return []
    levels = sorted({_int(r.get("center_lv")) for r in rows})
    eligible = [x for x in levels if x <= int(furnace_lv)]
    tier = max(eligible) if eligible else min(levels)
    picked = [r for r in rows if _int(r.get("center_lv")) == tier]
    picked.sort(key=lambda r: (_int(r.get("sort")), _int(r.get("idx"))))
    return picked


def _slot_at(data: dict, idx: int) -> dict | None:
    sched = config().get("schedule") or {}
    cycle = [int(x) for x in (sched.get("cycle") or [])]
    if not cycle:
        return None
    slot_sec = max(3600, _int(sched.get("slot_seconds"), 172800))
    anchor = _anchor(data, _now())
    pos = int(idx) % len(cycle)
    aid = int(cycle[pos])
    start = anchor + int(idx) * slot_sec
    return {
        "id": aid,
        "slot_index": int(idx),
        "cycle_index": int(idx) // len(cycle),
        "start_ts": int(start),
        "end_ts": int(start + slot_sec),
        "start_day": int((start - anchor) // 86400 + 1),
        "slot_seconds": slot_sec,
    }


def schedule(data: dict, now: int | None = None) -> dict:
    """Active 2-day slot for a natural account (estimated 17-slot rotation)."""
    now = _now() if now is None else int(now)
    if not _natural(data):
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0,
                "slot_index": -1, "cycle_index": 0, "start_day": 0}
    sched = config().get("schedule") or {}
    slot_sec = max(3600, _int(sched.get("slot_seconds"), 172800))
    anchor = _anchor(data, now)
    if int(now) < anchor:
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0,
                "slot_index": -1, "cycle_index": 0, "start_day": 0}
    idx = (int(now) - anchor) // slot_sec
    slot = _slot_at(data, int(idx))
    if not slot or not _activity(slot["id"]):
        return {"active": False, "id": 0, "start_ts": 0, "end_ts": 0,
                "slot_index": -1, "cycle_index": 0, "start_day": 0}
    slot["active"] = bool(slot["start_ts"] <= int(now) < slot["end_ts"])
    slot["anchor"] = int(anchor)
    return slot


def _next_slot(data: dict, now: int) -> dict | None:
    sch = schedule(data, now)
    if not sch.get("active"):
        return None
    return _slot_at(data, int(sch["slot_index"]) + 1)


# ---------------------------------------------------------------------------
# state / payloads
# ---------------------------------------------------------------------------

def _root(data: dict) -> dict | None:
    r = data.get("target_integral")
    return r if isinstance(r, dict) else None


def _ensure_root(data: dict) -> dict:
    r = data.get("target_integral")
    if not isinstance(r, dict):
        r = {"current": None, "preview": None, "history": [], "updated_ts": 0}
        data["target_integral"] = r
    if not isinstance(r.get("history"), list):
        r["history"] = []
    r.setdefault("preview", None)
    r.setdefault("current", None)
    return r


def _new_current(data: dict, sch: dict, now: int) -> dict:
    aid = int(sch["id"])
    var = select_variant(aid, int(sch["start_day"])) or {}
    rows = select_reward_rows(_int(var.get("rewards")), _furnace(data))
    return {
        "id": aid,
        "slot_start": int(sch["start_ts"]),
        "start_ts": int(sch["start_ts"]),
        "end_ts": int(sch["end_ts"]),
        "start_day": int(sch["start_day"]),
        "conf_idx": _int(var.get("conf_idx")),
        "warzone_day": _int(var.get("warzone_day"), 1),
        "rewards_group": _int(var.get("rewards")),
        "rank_reward_limit": _int(var.get("rank_reward_limit")),
        "login_preview": _int(var.get("login_preview")),
        "reward_conf_idx": [int(r["idx"]) for r in rows],
        "furnace_tier": _furnace(data),
        "integral": 0,
        "pushed_integral": 0,
        "received": {},
        "task_acc": {},
        "task_bonus": {},
        "task_points": {},
        "claims": [],
        "created_ts": int(now),
        "updated_ts": int(now),
        "archived": False,
    }


def _matches(cur: dict | None, sch: dict) -> bool:
    return bool(isinstance(cur, dict) and not cur.get("archived")
                and _int(cur.get("id")) == _int(sch.get("id"))
                and _int(cur.get("slot_start")) == _int(sch.get("start_ts")))


def _info_payload(cur: dict) -> dict:
    received = []
    for k, v in sorted((cur.get("received") or {}).items(), key=lambda kv: _int(kv[0])):
        if v:
            received.append({"id": _int(k), "value": True})
    return {
        "id": _int(cur.get("id")),
        "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")),
        "integral": _int(cur.get("integral")),
        "received": received,
        "reward_conf_idx": [_int(x) for x in (cur.get("reward_conf_idx") or [])],
        "act_conf_id": _int(cur.get("conf_idx")),
    }


def _readonly_info(data: dict, now: int) -> dict | None:
    sch = schedule(data, now)
    if not sch.get("active") or not _activity(_int(sch["id"])):
        return None
    root = _root(data)
    cur = root.get("current") if root else None
    if _matches(cur, sch):
        return _info_payload(cur)
    return _info_payload(_new_current(data, sch, now))


def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only notify_target_integral_info while a natural slot is active."""
    data = state.data if hasattr(state, "data") else state
    now = _now() if now is None else int(now)
    info = _readonly_info(data, now)
    if not info:
        return []
    return [("notify_target_integral_info", {"info": info})]


# ---------------------------------------------------------------------------
# mail helpers / archive
# ---------------------------------------------------------------------------

def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, title: str, content: str,
                        rewards: list[dict], deadline: int,
                        extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {"id": mid, "type": 1, "second_type": 0, "title": str(title),
            "content": str(content), "ts": int(now), "read": False,
            "collected": False, "rewards": copy.deepcopy(rewards or []),
            "deadline": int(deadline)}
    if extra:
        mail.update(copy.deepcopy(extra))
    mb["mails"].append(mail)
    return mail


def _mail_cover(m: dict) -> dict:
    return {
        "mailid": _int(m.get("id")), "isread": 1 if m.get("read") else 0,
        "send_time": _int(m.get("ts", _now())), "first_type": _int(m.get("type", 1)),
        "second_type": _int(m.get("second_type", 0) or 0),
        "attach_statue": 1 if m.get("rewards") else 0, "param": b"",
        "deadline": _int(m.get("deadline", 0)),
        "iscollect": 1 if m.get("collected") else 0, "attach_deadline": 0,
        "mailid_new": "",
    }


def _rank_row(stage: int, rank: int) -> dict | None:
    for row in (config().get("rank_rewards") or {}).get(str(int(stage))) or []:
        if _int(row.get("ranking_floor"), 1) <= int(rank) <= _int(row.get("ranking")):
            return row
    return None


def _mail_pairs(pairs: list) -> list[dict]:
    out = []
    for p in pairs or []:
        if isinstance(p, dict):
            iid, cnt = _int(p.get("id")), _int(p.get("count"))
        else:
            iid, cnt = _int(p[0] if len(p) > 0 else 0), _int(p[1] if len(p) > 1 else 0)
        if iid > 0 and cnt > 0:
            out.append({"id": iid, "count": cnt})
    return out


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str) -> list[tuple[str, dict]]:
    pushes: list[tuple[str, dict]] = []
    integral = _int(cur.get("integral"))
    rank = 1 if integral > 0 else 0
    rank_mail_id = 0
    limit = _int(cur.get("rank_reward_limit"))
    if rank == 1 and integral >= limit:
        row = _rank_row(_int(cur.get("id")), 1)
        if row:
            rewards = _mail_pairs(row.get("rank_reward") or [])
            rank_mail_id_sys = _int((config().get("system") or {}).get("rank_mail_id"), 10293)
            mail = _append_mail_locked(
                st.data, now, "Development Event Rank Reward",
                "Your Development event rank reward has arrived.",
                rewards, int(now) + RANK_MAIL_LIFE,
                {"target_integral_rank": True,
                 "mail_template_id": rank_mail_id_sys,
                 "activity_id": _int(cur.get("id")),
                 "rank": 1, "integral": integral})
            rank_mail_id = _int(mail.get("id"))
            pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(mail)}))
            st.audit("target_integral_rank_mail", category="event",
                     before={"integral": integral, "rank_reward_limit": limit},
                     after={"mail_id": rank_mail_id, "rank": 1, "rewards": rewards},
                     detail={"activity_id": _int(cur.get("id")),
                             "mail_template_id": rank_mail_id_sys,
                             "rank": 1, "integral": integral,
                             "rank_band": [row.get("ranking_floor"), row.get("ranking")],
                             "reason": reason})
    summary = {
        "id": _int(cur.get("id")), "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")), "start_day": _int(cur.get("start_day")),
        "rewards_group": _int(cur.get("rewards_group")),
        "conf_idx": _int(cur.get("conf_idx")),
        "integral": integral, "rank": rank,
        "received": sorted(_int(k) for k, v in (cur.get("received") or {}).items() if v),
        "task_points": {str(k): _int(v) for k, v in (cur.get("task_points") or {}).items()},
        "rank_mail_id": rank_mail_id,
        "archived_ts": int(now), "reason": str(reason),
    }
    cur["archived"] = True
    cur["updated_ts"] = int(now)
    hist = root.setdefault("history", [])
    hist.append(summary)
    del hist[:-6]
    st.audit("target_integral_expire", category="event",
             before={"archived": False, "integral": integral},
             after={"archived": True, "rank": rank, "rank_mail_id": rank_mail_id},
             detail={"activity_id": _int(cur.get("id")),
                     "integral": integral, "rank_reward_limit": limit,
                     "received": summary["received"], "reason": reason})
    return pushes


def _ensure_locked(st, sch: dict, now: int) -> tuple[dict, bool, list[str], list[tuple[str, dict]]]:
    """Return (current, changed, events, extra_pushes); archives previous."""
    data = st.data
    root = _ensure_root(data)
    cur = root.get("current")
    if _matches(cur, sch):
        # lazy normalization for older/partial state
        cur.setdefault("received", {})
        cur.setdefault("task_acc", {})
        cur.setdefault("task_bonus", {})
        cur.setdefault("task_points", {})
        cur.setdefault("claims", [])
        return cur, False, [], []
    pushes: list[tuple[str, dict]] = []
    if isinstance(cur, dict) and not cur.get("archived"):
        pushes.extend(_archive_locked(st, root, cur, now, "new_slot"))
    new_cur = _new_current(data, sch, now)
    root["current"] = new_cur
    root["updated_ts"] = int(now)
    st.audit("target_integral_start", category="event",
             after={"activity_id": _int(new_cur["id"]),
                    "start_ts": _int(new_cur["start_ts"]),
                    "end_ts": _int(new_cur["end_ts"]),
                    "conf_idx": _int(new_cur["conf_idx"]),
                    "rewards_group": _int(new_cur["rewards_group"]),
                    "reward_conf_idx": list(new_cur["reward_conf_idx"]),
                    "rank_reward_limit": _int(new_cur["rank_reward_limit"])},
             detail={"activity_id": _int(new_cur["id"]),
                     "start_day": _int(new_cur["start_day"]),
                     "furnace_tier": _int(new_cur["furnace_tier"])})
    return new_cur, True, ["full"], pushes


def _emit(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[target_integral push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass


def _proto_now(st) -> str:
    return str((getattr(st, "_ctx", None) or {}).get("proto") or "")


def tick(srv, conn, now: int | None = None) -> bool:
    """Slot start/archive, integral change flush and one-time preview."""
    st = srv.state
    data = st.data
    if not _natural(data):
        return False
    now = _now() if now is None else int(now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    with st.lock:
        sch = schedule(data, now)
        root = _root(data)
        cur = root.get("current") if root else None
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            if isinstance(cur, dict) and not cur.get("archived") \
                    and 0 < _int(cur.get("end_ts")) <= int(now):
                pushes.extend(_archive_locked(st, root, cur, now, "expired"))
                root["current"] = None
                st.save()
                changed = True
        else:
            cur, ch, events, extra = _ensure_locked(st, sch, now)
            root = _root(data) or _ensure_root(data)
            changed = changed or ch
            pushes.extend(extra)
            proto_now = _proto_now(st)
            is_login = proto_now in ("req_loaddata", "loginauth")
            pending_full = bool(events) or bool(root.pop("pending_full", False))
            if pending_full:
                if not is_login:
                    pushes.append(("notify_target_integral_prepared",
                                   {"info": _info_payload(cur)}))
                cur["pushed_integral"] = _int(cur.get("integral"))
                cur["updated_ts"] = int(now)
                st.save()
                changed = True
            elif _int(cur.get("integral")) != _int(cur.get("pushed_integral")):
                pushes.append(("notify_target_integral_change_integral",
                               {"id": _int(cur.get("id")),
                                "integral": _int(cur.get("integral"))}))
                cur["pushed_integral"] = _int(cur.get("integral"))
                cur["updated_ts"] = int(now)
                st.save()
                changed = True
            # one-time login_preview notification for the next slot
            if not is_login:
                sysc = config().get("system") or {}
                sched = config().get("schedule") or {}
                lead = max(0, _int(sched.get("preview_seconds"), 86400))
                min_furnace = _int(sysc.get("foreshow_min_furnace"), 7)
                end_ts = _int(sch.get("end_ts"))
                if now >= end_ts - lead and _furnace(data) >= min_furnace:
                    nxt = _next_slot(data, now)
                    if nxt and _activity(int(nxt["id"])):
                        nvar = select_variant(int(nxt["id"]), int(nxt["start_day"])) or {}
                        prev = root.get("preview") if isinstance(root.get("preview"), dict) else None
                        already = bool(prev and _int(prev.get("slot_start")) == end_ts
                                       and _int(prev.get("id")) == _int(nxt["id"]))
                        if _int(nvar.get("login_preview")) and not already:
                            root["preview"] = {
                                "id": int(nxt["id"]), "start_ts": int(nxt["start_ts"]),
                                "slot_start": int(end_ts), "sent_ts": int(now)}
                            root["updated_ts"] = int(now)
                            pushes.append(("notify_target_integral_preview",
                                           {"id": int(nxt["id"]),
                                            "start_ts": int(nxt["start_ts"])}))
                            st.audit("target_integral_preview", category="event",
                                     after={"id": int(nxt["id"]),
                                            "start_ts": int(nxt["start_ts"])},
                                     detail={"slot_start": int(end_ts),
                                             "furnace": _furnace(data)})
                            st.save()
                            changed = True
    if pushes:
        _emit(srv, conn, pushes)
        changed = True
    return changed


# ---------------------------------------------------------------------------
# scoring hooks
# ---------------------------------------------------------------------------

def _score_kinds(st, kind_map: dict[str, int], now: int | None = None,
                 source: str = "hook") -> int:
    """Add raw quantity per task kind to the active slot (cumulative formula)."""
    if not _natural(st.data):
        return 0
    clean = {str(k): _int(v) for k, v in (kind_map or {}).items() if _int(v) > 0}
    if not clean:
        return 0
    now = _now() if now is None else int(now)
    total = 0
    with st.lock:
        sch = schedule(st.data, now)
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            return 0
        cur, ch, events, _extra = _ensure_locked(st, sch, now)
        root = _ensure_root(st.data)
        changed = ch
        if events:
            root["pending_full"] = True
        var = select_variant(_int(sch["id"]), _int(sch["start_day"])) or {}
        before = _int(cur.get("integral"))
        detail = []
        for task in _variant_tasks(_activity(_int(sch["id"])) or {}, var):
            kind = str(task.get("kind") or "")
            qty = _int(clean.get(kind))
            if qty <= 0:
                continue
            tid = str(_int(task["id"]))
            num = max(1, _int(task.get("num"), 1))
            reward = max(0, _int(task.get("reward")))
            if reward <= 0:
                continue
            acc = _int((cur.get("task_acc") or {}).get(tid)) + qty
            old_pts = _int((cur.get("task_points") or {}).get(tid))
            new_pts = (acc * reward) // num
            delta = new_pts - old_pts
            if delta <= 0:
                continue
            cur.setdefault("task_acc", {})[tid] = acc
            cur.setdefault("task_points", {})[tid] = new_pts
            cur["integral"] = _int(cur.get("integral")) + delta
            total += delta
            detail.append({"task_id": _int(task["id"]), "kind": kind,
                           "quantity": qty, "acc": acc, "points": delta})
        if detail:
            cur["updated_ts"] = now
            root["updated_ts"] = now
            st.audit("target_integral_score", category="event",
                     before={"integral": before},
                     after={"integral": _int(cur.get("integral"))},
                     detail={"activity_id": _int(sch["id"]), "source": source,
                             "tasks": detail})
            st.save()
        elif changed:
            st.save()
    return total


def _score_train(st, sid: int, count: int, from_sid: int, now: int | None = None) -> int:
    """Type 159 train/promote level scoring with type-999 promotion delta rule."""
    if not _natural(st.data) or int(count) <= 0:
        return 0
    now = _now() if now is None else int(now)
    tier = (int(sid) // 100) % 100
    prev_tier = (int(from_sid) // 100) % 100 if int(from_sid) > 0 else 0
    total = 0
    with st.lock:
        sch = schedule(st.data, now)
        if not sch.get("active") or not _activity(_int(sch.get("id"))):
            return 0
        cur, ch, events, _extra = _ensure_locked(st, sch, now)
        root = _ensure_root(st.data)
        changed = ch
        if events:
            root["pending_full"] = True
        var = select_variant(_int(sch["id"]), _int(sch["start_day"])) or {}
        tasks = _variant_tasks(_activity(_int(sch["id"])) or {}, var)
        by_kind = {str(t.get("kind")): t for t in tasks}
        task = by_kind.get("train_level:%d" % tier)
        if not task:
            if changed:
                st.save()
            return 0
        tid = str(_int(task["id"]))
        num = max(1, _int(task.get("num"), 1))
        reward = max(0, _int(task.get("reward")))
        prev_task = by_kind.get("train_level:%d" % prev_tier) if prev_tier else None
        prev_reward = _int(prev_task.get("reward")) if prev_task else 0
        eff_reward = max(0, reward - prev_reward) if prev_tier else reward
        before = _int(cur.get("integral"))
        if eff_reward <= 0:
            if changed:
                st.save()
            return 0
        acc_old = _int((cur.get("task_acc") or {}).get(tid))
        bonus_old = _int((cur.setdefault("task_bonus", {})).get(tid))
        old_pts = _int((cur.get("task_points") or {}).get(tid))
        if prev_tier:
            # promotion difference rate (type 999 description): additive bonus,
            # normal trainee accumulation (task_acc) is unchanged.
            acc = acc_old
            bonus = bonus_old + (int(count) * eff_reward) // num
        else:
            acc = acc_old + int(count)
            bonus = bonus_old
        new_pts = (acc * reward) // num + bonus
        delta = new_pts - old_pts
        if delta <= 0:
            if changed:
                st.save()
            return 0
        cur.setdefault("task_acc", {})[tid] = acc
        cur.setdefault("task_bonus", {})[tid] = bonus
        cur.setdefault("task_points", {})[tid] = new_pts
        cur["integral"] = before + delta
        cur["updated_ts"] = now
        root["updated_ts"] = now
        st.audit("target_integral_score", category="event",
                 before={"integral": before},
                 after={"integral": _int(cur.get("integral"))},
                 detail={"activity_id": _int(sch["id"]), "source": "train:%d" % int(sid),
                         "tasks": [{"task_id": _int(task["id"]),
                                    "kind": str(task.get("kind")),
                                    "quantity": int(count), "acc": acc,
                                    "points": delta, "promoted_from": int(from_sid or 0),
                                    "effective_reward": eff_reward}]})
        st.save()
        total = delta
    return total


def _troop_power(sid: int) -> int:
    if int(sid) <= 0:
        return 0
    return _int((_mob_cfg().get("troop_power") or {}).get(str(int(sid))))


def on_building_power(st, delta: int, now: int | None = None) -> int:
    return _score_kinds(st, {"building_power": _int(delta)}, now, "building_power")


def on_tech_power(st, delta: int, now: int | None = None) -> int:
    return _score_kinds(st, {"tech_power": _int(delta)}, now, "tech_power")


def on_troop_power(st, delta: int, now: int | None = None) -> int:
    return _score_kinds(st, {"troop_power": _int(delta)}, now, "troop_power")


def on_troops_trained(st, sid: int, count: int, from_sid: int = 0,
                      now: int | None = None) -> int:
    """Barrack training/promotion completion (types 158 + 159)."""
    count = _int(count)
    if count <= 0 or not _natural(st.data):
        return 0
    sid_i, from_i = _int(sid), _int(from_sid)
    total = 0
    p_new = _troop_power(sid_i)
    p_old = _troop_power(from_i) if from_i else 0
    pdiff = (p_new - p_old) if from_i else p_new
    if pdiff > 0:
        total += on_troop_power(st, pdiff * count, now)
    total += _score_train(st, sid_i, count, from_i, now)
    return total


def on_item_used(st, item_id: int, count: int, now: int | None = None) -> int:
    """Backpack item consumption hook (GameState.add_item negative delta)."""
    iid, cnt = _int(item_id), _int(count)
    if iid <= 0 or cnt <= 0 or not _natural(st.data):
        return 0
    if iid == _int(((config().get("item_rules") or {}).get("refined_fire_crystal")), 100082):
        # purpose-specific hook on_refined_fc handles 271/272 (building vs research)
        return 0
    rules = config().get("item_rules") or {}
    kinds = {"use_item:%d" % iid: cnt}
    if iid in set(_int(x) for x in (rules.get("rare_shards") or [])):
        kinds["rare_shard"] = cnt
    elif iid in set(_int(x) for x in (rules.get("epic_shards") or [])):
        kinds["epic_shard"] = cnt
    elif iid in set(_int(x) for x in (rules.get("mythic_shards") or [])):
        kinds["mythic_shard"] = cnt
    elif iid in set(_int(x) for x in (rules.get("exclusive_widgets") or [])):
        kinds["exclusive_widget"] = cnt
    elif iid in set(_int(x) for x in (rules.get("expert_sigils") or [])):
        kinds["expert_sigil"] = cnt
    return _score_kinds(st, kinds, now, "item:%d" % iid)


def on_speedup(st, item_id: int, count: int, now: int | None = None) -> int:
    """Speedup item consumption -> minutes per type-specific task (type 133)."""
    iid, cnt = _int(item_id), _int(count)
    if iid <= 0 or cnt <= 0 or not _natural(st.data):
        return 0
    rules = config().get("item_rules") or {}
    meta = (rules.get("speedups") or {}).get(str(iid))
    if not isinstance(meta, dict):
        return 0
    ut = _int(meta.get("use_type"))
    kind = {3: "speedup_construction", 5: "speedup_research", 4: "speedup_training",
            7: "speedup_healing", 43: "speedup_expert_learning"}.get(ut)
    if not kind:
        return 0
    minutes = max(0, _int(meta.get("minutes"))) * cnt
    if minutes <= 0:
        return 0
    return _score_kinds(st, {kind: minutes}, now, "speedup:%d" % iid)


def on_refined_fc(st, count: int, purpose: str, now: int | None = None) -> int:
    """100082 Refined Fire Crystals spent on buildings (271) / research (272)."""
    cnt = _int(count)
    if cnt <= 0 or not _natural(st.data):
        return 0
    kind = "refined_fc_building" if str(purpose) == "building" else (
        "refined_fc_research" if str(purpose) == "research" else "")
    if not kind:
        return 0
    return _score_kinds(st, {kind: cnt}, now, "refined_fc:%s" % purpose)


def on_equip_score_delta(st, delta: int, now: int | None = None) -> int:
    return _score_kinds(st, {"chief_gear_score": _int(delta)}, now, "chief_gear_score")


def on_gem_score_delta(st, delta: int, now: int | None = None) -> int:
    return _score_kinds(st, {"chief_charm_score": _int(delta)}, now, "chief_charm_score")


def on_progress(st, hook: str, amount: int, now: int | None = None) -> int:
    """daily.add_progress hook: defeat_beast / defeat_polar_terror."""
    h = str(hook or "")
    amt = _int(amount)
    if amt <= 0 or not _natural(st.data):
        return 0
    if h in ("defeat_beast", "defeat_polar_terror"):
        return _score_kinds(st, {h: amt}, now, "daily:%s" % h)
    return 0


def on_enemy_casualties(st, levels_counts: dict, now: int | None = None) -> int:
    """Enemy Lv.N troop defeats/sever injuries (type 154; real PvP hook)."""
    if not _natural(st.data):
        return 0
    kind_map = {}
    for lv, cnt in (levels_counts or {}).items():
        lv_i, cnt_i = _int(lv), _int(cnt)
        if lv_i > 0 and cnt_i > 0:
            kind_map["enemy_casualties_level:%d" % lv_i] = cnt_i
    if not kind_map:
        return 0
    return _score_kinds(st, kind_map, now, "enemy_casualties")


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _fail_legacy(name: str, srv, conn, req):
    orig = _ORIG.get(name)
    return orig(srv, conn, req) if orig else ok(code=E_COND)


@features.handler("req_target_integral_get_reward")
def h_get_reward(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _fail_legacy("req_target_integral_get_reward", srv, conn, req)
    req = req or {}
    aid, stage = _int(req.get("id")), _int(req.get("stage"))
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        if not sch.get("active") or not _activity(aid) or _int(sch["id"]) != aid:
            return ok(code=E_CONF)
        cur, _ch, _events, _extra = _ensure_locked(st, sch, now)
        idxs = [_int(x) for x in (cur.get("reward_conf_idx") or [])]
        if stage < 1 or stage > len(idxs):
            return ok(code=E_STAGE)
        received = cur.setdefault("received", {})
        key = str(stage)
        if received.get(key):
            return ok(code=E_ALREADY)
        row = _ir_by_idx().get(idxs[stage - 1])
        if not row:
            return ok(code=E_CONF)
        threshold = _int(row.get("integral"))
        integral = _int(cur.get("integral"))
        if integral < threshold:
            return ok(code=E_NOT_ENOUGH)
        pairs = [list(p) for p in (row.get("reward") or [])]
        out_kv, res_add, bag_add = experts._grant_pairs(st, pairs, "target_integral_reward")
        received[key] = True
        claim = {"type": "stage", "stage": stage, "conf_idx": _int(row.get("idx")),
                 "threshold": threshold, "rewards": out_kv, "ts": int(now)}
        claims = cur.setdefault("claims", [])
        claims.append(claim)
        del claims[:-200]
        cur["updated_ts"] = now
        st.save()
        st.audit("target_integral_claim", category="event",
                 before={"integral": integral, "stage": stage, "received": False},
                 after={"integral": integral, "stage": stage, "received": True},
                 detail={"activity_id": aid, "stage": stage,
                         "reward_conf_idx": _int(row.get("idx")),
                         "threshold": threshold, "rewards": out_kv,
                         "res_add": res_add, "bag_add": bag_add,
                         "ledger_reason": "target_integral_reward",
                         "rewards_group": _int(row.get("group")),
                         "center_lv": _int(row.get("center_lv"))})
        if res_add:
            pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
        if bag_add:
            pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    _emit(srv, conn, pushes)
    return ok(code=0)


@features.handler("req_target_integral_rank")
def h_rank(srv, conn, req):
    st = srv.state
    data = st.data
    if not _natural(data):
        return _fail_legacy("req_target_integral_rank", srv, conn, req)
    req = req or {}
    aid = _int(req.get("id"))
    want_all = bool(req.get("all"))
    now = _now()
    with st.lock:
        sch = schedule(data, now)
        if not sch.get("active") or not _activity(aid) or _int(sch["id"]) != aid:
            return ok(code=E_CONF, rank=0, rank_data={"key": 0, "value": [0, 0]},
                      all_rank_data=[])
        cur, _ch, _events, _extra = _ensure_locked(st, sch, now)
        integral = _int(cur.get("integral"))
        uid = _int(data.get("uid")) or int(live_state.MOCK_UID)
        rank = 1 if integral > 0 else 0
        rd = {"key": uid, "value": [integral, _int(cur.get("updated_ts") or now)]}
        all_list = [rd] if (want_all and integral > 0) else []
    return ok(code=0, rank=rank, rank_data=rd, all_rank_data=all_list)
