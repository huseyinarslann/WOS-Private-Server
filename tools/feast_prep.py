"""Harvest Festival: Thanksgiving Cooking (2907) + Feast Preparation (2906).

Config: tools/feast_prep_config.json (tools/gen_feast_prep_config.py).

Client evidence: ThanksgivingCookingCtrl/Helper/Read, ThanksgivingCookingInfo,
ThanksgivingFeastPreparationCtrl/Helper, ThanksgivingRead, ThanksgivingDefine,
thanksgiving_cook_config/food/ingredient/mail, thanksgiving_menu_config/food/
order/urgent/urgent_random/rank, activity_prefab 2906001..2906004 and
2907001..2907004, item_config/drop_conf (bag drops 800719/800736/800748/
800755), mail_conf, English language table.

Cooking (activity_type 2907, ids 2907001..2907004, 7-day window):
  * Bags (use_item 620132 / 620169 / 620215 / 620259) are opened through
    req_use_item: one random ingredient from drop 800719/800736/800748/800755.
  * req_thanksgiving_cooking_tiro 15651 {id, food_id, type}: type 1 =
    Success, 2 = Perfect. Consumes the food's from_item_id ingredient pairs
    from the backpack, grants 1 dish (fooditem_id); Perfect sets
    food_adept[food_id] (Quick Cook). type outside {1, 2} -> 11903.
  * req_thanksgiving_cooking_adept 15652 {id, food_id, nums}: requires
    food_adept (11904), consumes nums x from_item_id, grants nums dishes.
  * Ingredient trade: submit_exchange 15653 (holds sub_id x sub_num from the
    backpack, wants add_id x add_num; one active trade = exchange_limit),
    cancel_exchange 15654 (refund), exchange 15655 (take another owner's
    trade: pay add_id x add_num, receive sub_id x sub_num), get_exchange
    15656 (owner claims add_id x add_num; state COMPLETED), exchange_lst
    15657, watch_exchange_lst_nums 15658 / rsp 15659.
  * Ingredient requests: apply_food 15660 (daily budget = request_time 50,
    one active request, alliance required), cancel_apply 15661 (returns the
    used daily budget), give_food 15662 (donor pays food_id x nums, receives
    the ingredient's give_person / give_alliance Feast Points on the paired
    menu activity when bound), get_apply_food 15663 (claim received
    ingredients), apply_food_lst 15664, watch_apply_lst_nums 15665 / rsp.
  * Only one real account exists on this server: other owners' trades or
    requests only exist if another real account created them (no NPC rows).
  * End of cooking window (end_ts = start + 7 days): active trade refunded,
    bags -> 100095 x1 (additional_change_item), every change_num (20)
    leftover ingredients -> 100095 x1, mail change_mail (10030/10156/10274).

Feast Preparation / menu (activity_type 2906, ids 2906001..2906004, 7 days
active = 1 day Forecast + 6 days Doing, + 2 days Settlement):
  * notify_thanksgiving_menu_activity_info 15635 {activity_info} and
    notify_thanksgiving_menu_stage_change 15636 {id, type, alliance_id}.
  * req_thanksgiving_menu_submit_dishes 15621 {id, dishes_id, count}:
    during Doing only; dishes_id must be one of the activity's 6 dishes
    (menu_order row, need [dish item, 1]); consumes count dish items; points
    = person_point/alliance_point x count x urgent percent/100 (urgent menu
    of the doing day from the cycle's dishes_group_id); personal points
    always, alliance points only while still in the alliance bound at event
    start. Response {code, person_integral, alliance_integral,
    total_integral, time}.
  * req_thanksgiving_menu_take_daily_chest 15625: once per UTC day during
    Doing when daily_integral >= daily_chest_point (2500); reward
    daily_chest_reward sent with mail 10205 (daily_chest_reward_mail).
  * req_thanksgiving_menu_take_preview_reward 15626: Forecast stage only,
    once; preview_reward (empty for 2906002 -> 11847).
  * req_thanksgiving_menu_rank 15622 / self_rank 15623: single real account
    (rank 1 when points > 0); get_bind_alliance_info 15624.
  * Settlement (start_end_ts): leftover dishes -> 4 x 100095 each via mail
    10203; personal rank reward mail 10201 (rank 1 band of the activity),
    alliance rank reward mail 10202 when the bound alliance still matches.
  * Ending-soon hint mails (cook 10158 for 2907002, menu 10204) at
    countdown_remaining before end.

Schedule (estimated): 28-day cycle anchored to the natural account opening
UTC midnight; offset_days 19 -> cycle days 20..26 active (604800 s):
preview day 1 (start..start+1d), doing start+1d..start+7d, settlement
start+7d..start+9d; variant = cycle_index % 4.

Legacy non-natural accounts delegate every request to captured handlers.
"""
from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path

import event_force
import experts
import features
from features import ok, push

STATE_KEY = "feast_prep"
COOK_IDS = (2907001, 2907002, 2907003, 2907004)
MENU_IDS = (2906001, 2906002, 2906003, 2906004)
D = 86400
VOUCHER_CHEST = 100095

# cooking errors
E_CK_CONF = 11901
E_CK_FOOD = 11902
E_CK_TYPE = 11903
E_CK_ADEPT = 11904
E_CK_COST = 11905
E_EX_IN_PROGRESS = 11906
E_EX_NO_ALLIANCE = 11907
E_EX_CONF = 11908
E_EX_NO_IN_PROGRESS = 11909
E_EX_NO_FINISH = 11910
E_EX_ALREADY = 11911
E_EX_NO_EXIST = 11912
E_EX_SELF = 11913
E_EX_ABOVE_LIMIT = 11914
E_SUB_NUMS = 11915
E_SUB_NUMS_ABOVE = 11916
E_AP_ABOVE_LIMIT = 11917
E_AP_NUMS_ABOVE = 11918
E_AP_NO_IN_PROGRESS = 11919
E_AP_SELF = 11920
E_AP_NO_ALLIANCE = 11921
E_AP_NO_FINISH = 11922
# menu errors
E_MENU_CONF = 11841
E_MENU_ERR = 11842
E_NO_ALLIANCE_ID = 11843
E_DAILY_TAKEN = 11844
E_DAILY_NOT_ENOUGH = 11845
E_PREVIEW_TAKEN = 11846
E_NO_PREVIEW = 11847
# generic
E_COND = 3503
E_ITEM = 51

E_EXCHANGE_IN_PROGRESS = 1
E_EXCHANGE_COMPLETED = 2

COOK_REQ_NAMES = (
    "req_thanksgiving_cooking_tiro", "req_thanksgiving_cooking_adept",
    "req_thanksgiving_cooking_submit_exchange", "req_thanksgiving_cooking_cancel_exchange",
    "req_thanksgiving_cooking_exchange", "req_thanksgiving_cooking_get_exchange",
    "req_thanksgiving_cooking_exchange_lst", "req_thanksgiving_cooking_watch_exchange_lst_nums",
    "req_thanksgiving_cooking_watch_exchange_lst_nums_rsp", "req_thanksgiving_cooking_apply_food",
    "req_thanksgiving_cooking_cancel_apply", "req_thanksgiving_cooking_give_food",
    "req_thanksgiving_cooking_get_apply_food", "req_thanksgiving_cooking_apply_food_lst",
    "req_thanksgiving_cooking_watch_apply_lst_nums", "req_thanksgiving_cooking_watch_apply_lst_nums_rsp",
)
MENU_REQ_NAMES = (
    "req_thanksgiving_menu_submit_dishes", "req_thanksgiving_menu_rank",
    "req_thanksgiving_menu_self_rank", "req_thanksgiving_menu_get_bind_alliance_info",
    "req_thanksgiving_menu_take_daily_chest", "req_thanksgiving_menu_take_preview_reward",
)
CHEAT_REQ_NAMES = (
    "req_cheat_thanksgiving_menu_add_integral",
    "req_cheat_thanksgiving_menu_add_alliace_integral",
)

_PREV = {n: features.HANDLERS.get(n) for n in COOK_REQ_NAMES + MENU_REQ_NAMES + CHEAT_REQ_NAMES}
_RNG = random.Random()
_CFG: dict | None = None
# Other modules (e.g. thanksgiving_bp Gourmet Rally) register callbacks here to
# observe successful menu submit_dishes: hook(st, pushes, now, gain_p, menu_id).
SUBMIT_HOOKS: list = []


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "feast_prep_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[feast_prep] config load failed: %r" % (e,), flush=True)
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


def _utc_day_start(now: int) -> int:
    return (int(now) // D) * D


def _anchor(data: dict, now: int) -> int:
    created = _int(data.get("created"), now)
    return created - (created % D)


def _cur_alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    return a if isinstance(a, dict) and a.get("aid") else None


def _cook_act(aid: int) -> dict | None:
    return (config().get("cooking", {}).get("activities") or {}).get(str(aid))


def _menu_var(aid: int) -> dict | None:
    return (config().get("menu", {}).get("variants") or {}).get(str(aid))


def _mail_cfg(mid: int) -> dict:
    return (config().get("mails") or {}).get(str(mid)) or {}


def _text(key: str, default: str = "") -> str:
    return (config().get("texts") or {}).get(key) or default


def _item_name(iid: int) -> str:
    return (((config().get("items") or {}).get(str(iid)) or {}).get("name_en")) or str(iid)


def _fmt_time(ts: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(ts)))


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


def _daggers():
    """Return the bag item -> (cook activity id, drop id) map from config."""
    out = {}
    for aid, act in (config().get("cooking", {}).get("activities") or {}).items():
        out[_int(act["config"]["use_item"])] = (_int(aid), _int(act["bag_drop"]["id"]))
    return out


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle, offset 19: active cycle days 20..26 (604800 s),
    menu settlement days 27..28 (172800 s); variant = cycle_index % 4."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "window": False, "forecast": False, "doing": False,
        "settlement": False, "cook_active": False, "menu_active": False,
        "start_ts": 0, "preview_end_ts": 0, "end_ts": 0, "final_end_ts": 0,
        "cycle_index": 0, "cycle_start": 0, "serial_no": 0, "variant": 0,
        "theme": "", "cook_id": 0, "menu_id": 0, "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * D
    off = max(0, _int(sc.get("offset_days"), 19)) * D
    act_days = max(1, _int(sc.get("active_days"), 7)) * D
    prev_days = max(0, _int(sc.get("preview_days"), 1)) * D
    settle_days = max(0, _int(sc.get("settlement_days"), 2)) * D
    if event_force.enabled(data):
        start, end, b = event_force.times(data, now, lead=prev_days + 3600,
                                          span=event_force.SPAN)
        preview_end = start + prev_days
        return {
            "active": True, "window": True, "forecast": False, "doing": True,
            "settlement": False, "cook_active": True, "menu_active": True,
            "start_ts": start, "preview_end_ts": preview_end, "end_ts": end,
            "final_end_ts": end + settle_days, "cycle_index": 0,
            "cycle_start": start, "serial_no": 1, "variant": 0,
            "theme": "thanksgiving", "cook_id": COOK_IDS[0],
            "menu_id": MENU_IDS[0], "anchor": b,
        }
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    idx = (now - anchor) // cyc
    cycle_start = anchor + idx * cyc
    start = cycle_start + off
    preview_end = start + prev_days
    end = start + act_days
    final_end = end + settle_days
    if not (start <= now < final_end):
        return empty
    variant = idx % 4
    return {
        "active": True, "window": start <= now < end,
        "forecast": start <= now < preview_end, "doing": preview_end <= now < end,
        "settlement": end <= now < final_end,
        "cook_active": start <= now < end, "menu_active": start <= now < end,
        "start_ts": start, "preview_end_ts": preview_end, "end_ts": end,
        "final_end_ts": final_end, "cycle_index": idx, "cycle_start": cycle_start,
        "serial_no": idx + 1, "variant": variant, "theme": ("thanksgiving", "children", "anniversary", "music")[variant],
        "cook_id": COOK_IDS[variant], "menu_id": MENU_IDS[variant], "anchor": anchor,
    }


def _stage_type(sch: dict) -> int:
    if sch.get("forecast"):
        return 1
    if sch.get("doing"):
        return 2
    if sch.get("settlement"):
        return 3
    return 0


def _doing_day(preview_start: int, now: int) -> int:
    """Client helper formula: floor((ZeroTime(now) - ZeroTime(preview_start)) / 86400) + 1."""
    return (int(now) // D) - (int(preview_start) // D) + 1


def _urgent_percent(menu_cfg: dict, group: int, day: int, dishes_id: int) -> int:
    groups = menu_cfg.get("urgent_groups") or {}
    day_rows = ((groups.get(str(group)) or {}).get(str(day))) or []
    for did, pct in day_rows:
        if _int(did) == _int(dishes_id):
            return _int(pct)
    return 100


def _choose_urgent_group(data: dict, cook_id_or_menu_id: int, cycle_index: int) -> int:
    """Deterministic per (uid, cycle, menu activity) draw from urgent_random."""
    for mid, var in (config().get("menu", {}).get("variants") or {}).items():
        if _int(mid) == _int(cook_id_or_menu_id):
            ur = var.get("urgent_random") or {}
            base = _int(ur.get("base_group"), 1)
            weights = ur.get("random") or []
            total = sum(_int(w) for _, w in weights)
            if total <= 0:
                return base
            rng = random.Random((_uid(data) * 1000003) ^ (int(cycle_index) * 7919) ^ 0x5EED)
            r = rng.randrange(total)
            acc = 0
            valid = {base + i for i in range(4)}
            for val, w in weights:
                acc += _int(w)
                if r < acc:
                    g = _int(val)
                    return g if g in valid else base
            return base
    return 1


# ---------------------------------------------------------------------------
# state access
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
    """Ensure cook/menu sub dicts exist (state created by earlier builds)."""
    cur.setdefault("cook", {})
    cur.setdefault("menu", {})
    c = cur["cook"]
    c.setdefault("food_adept", {})
    c.setdefault("exchange", None)
    c.setdefault("apply", None)
    c.setdefault("exchange_next_id", 1)
    c.setdefault("apply_next_id", 1)
    c.setdefault("apply_nums", 0)
    c.setdefault("last_refresh_ts", _utc_day_start(_int(cur.get("created_ts"), 0)))
    c.setdefault("pool", {})
    c.setdefault("cooked", {})
    c.setdefault("cook_count", 0)
    c.setdefault("perfect_count", 0)
    c.setdefault("fast_count", 0)
    c.setdefault("hint_sent", False)
    m = cur["menu"]
    m.setdefault("integral", 0)
    m.setdefault("alliance_integral", 0)
    m.setdefault("daily_integral", 0)
    m.setdefault("daily_key", _int(cur.get("day_key"), 0))
    m.setdefault("take_daily_chest", False)
    m.setdefault("alliance_id", 0)
    m.setdefault("alliance_name", "")
    m.setdefault("alliance_abbr", "")
    m.setdefault("dishes_group_id", 1)
    m.setdefault("take_preview_reward", False)
    m.setdefault("submitted", {})
    m.setdefault("submit_count", 0)
    m.setdefault("last_submit_ts", 0)
    m.setdefault("hint_sent", False)
    m.setdefault("rank_mails", [])
    m.setdefault("change_mail_id", 0)
    m.setdefault("settled", False)


def _new_state_locked(st, sch: dict, now: int) -> dict:
    data = st.data
    uid = _uid(data)
    a = _cur_alliance(data)
    aid_now = _int((a or {}).get("aid"))
    group = _choose_urgent_group(data, sch["menu_id"], sch["cycle_index"])
    day = _utc_day(now)
    cur = {
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "serial_no": _int(sch["serial_no"]), "variant": _int(sch["variant"]),
        "theme": sch["theme"], "cook_id": _int(sch["cook_id"]), "menu_id": _int(sch["menu_id"]),
        "start_ts": _int(sch["start_ts"]), "preview_end_ts": _int(sch["preview_end_ts"]),
        "end_ts": _int(sch["end_ts"]), "final_end_ts": _int(sch["final_end_ts"]),
        "day_key": day, "created_ts": int(now), "updated_ts": int(now),
        "stage_type": _stage_type(sch),
        "settled": False, "settle_ts": 0, "archived": False, "archive_reason": "",
        "cook": {
            "last_alliance_id": aid_now, "food_adept": {}, "exchange": None, "apply": None,
            "exchange_next_id": 1, "apply_next_id": 1, "apply_nums": 0,
            "last_refresh_ts": day * D, "pool": {}, "apply_pool": {},
            "cooked": {}, "cook_count": 0, "perfect_count": 0, "fast_count": 0,
            "hint_sent": False, "end_mail_id": 0, "exchange_refunded": 0,
        },
        "menu": {
            "integral": 0, "alliance_integral": 0, "daily_integral": 0, "daily_key": day,
            "take_daily_chest": False, "alliance_id": aid_now,
            "alliance_name": str((a or {}).get("name") or ""),
            "alliance_abbr": str((a or {}).get("abbr") or ""),
            "dishes_group_id": int(group), "take_preview_reward": False,
            "submitted": {}, "submit_count": 0, "last_submit_ts": 0,
            "hint_sent": False, "rank_mails": [], "change_mail_id": 0, "settled": False,
        },
    }
    _day_fields(cur)
    return cur


# ---------------------------------------------------------------------------
# payloads
# ---------------------------------------------------------------------------

def _self_exchange_dict(ex: dict) -> dict:
    return {
        "exchange_state": _int(ex.get("state"), E_EXCHANGE_IN_PROGRESS),
        "sub_id": _int(ex.get("sub_id")), "sub_num": _int(ex.get("sub_num")),
        "add_id": _int(ex.get("add_id")), "add_num": _int(ex.get("add_num")),
        "exchange_uid": _int(ex.get("exchange_uid")),
    }


def _apply_food_dict(ap: dict) -> dict:
    return {
        "nums": _int(ap.get("nums")), "food_id": _int(ap.get("food_id")),
        "state": _int(ap.get("state"), 1), "give_uid": _int(ap.get("give_uid")),
    }


def _cook_info_payload(cur: dict, now: int) -> dict:
    _day_fields(cur)
    c = cur["cook"]
    adept = [{"k": _int(fid), "v": True} for fid in sorted(c.get("food_adept") or {}, key=lambda x: _int(x))
             if (c.get("food_adept") or {}).get(fid)]
    ex_info = []
    ex = c.get("exchange")
    if isinstance(ex, dict) and _int(ex.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        ex_info.append({"exchange_id": _int(ex.get("exchange_id")), "info": _self_exchange_dict(ex)})
    ap_info = []
    ap = c.get("apply")
    if isinstance(ap, dict) and _int(ap.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        ap_info.append({"apply_id": _int(ap.get("apply_id")), "info": _apply_food_dict(ap)})
    last_ref = _int(c.get("last_refresh_ts"), 0)
    apply_nums = _int(c.get("apply_nums"), 0) if _utc_day(last_ref or now) == _utc_day(now) else 0
    return {
        "id": _int(cur.get("cook_id")), "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")), "serial_no": _int(cur.get("serial_no"), 1),
        "food_adept": adept, "exchange_info": ex_info,
        "apply_nums": apply_nums, "last_refresh_ts": last_ref,
        "apply_info": ap_info,
    }


def _menu_info_payload(cur: dict, now: int) -> dict:
    _day_fields(cur)
    m = cur["menu"]
    sch_stage = 3 if now >= _int(cur.get("end_ts")) else (
        1 if now < _int(cur.get("preview_end_ts")) else 2)
    return {
        "preview_start_ts": _int(cur.get("start_ts")),
        "preview_end_ts": _int(cur.get("preview_end_ts")),
        "start_end_ts": _int(cur.get("end_ts")),
        "final_end_ts": _int(cur.get("final_end_ts")),
        "id": _int(cur.get("menu_id")), "integral": _int(m.get("integral")),
        "stage_type": int(sch_stage),
        "alliance_id": _int(m.get("alliance_id")),
        "daily_integral": _int(m.get("daily_integral")),
        "take_daily_chest": bool(m.get("take_daily_chest")),
        "dishes_group_id": _int(m.get("dishes_group_id"), 1),
        "take_preview_reward": bool(m.get("take_preview_reward")),
    }


def _readonly_view(data: dict, sch: dict, now: int) -> dict:
    """Build a non-persisted current-like view for read-only init pushes."""
    uid = _uid(data)
    a = _cur_alliance(data)
    aid_now = _int((a or {}).get("aid"))
    group = _choose_urgent_group(data, sch["menu_id"], sch["cycle_index"])
    day = _utc_day(now)
    cur = {
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "serial_no": _int(sch["serial_no"]), "variant": _int(sch["variant"]),
        "theme": sch["theme"], "cook_id": _int(sch["cook_id"]), "menu_id": _int(sch["menu_id"]),
        "start_ts": _int(sch["start_ts"]), "preview_end_ts": _int(sch["preview_end_ts"]),
        "end_ts": _int(sch["end_ts"]), "final_end_ts": _int(sch["final_end_ts"]),
        "day_key": day, "created_ts": int(now), "updated_ts": int(now), "settled": False,
        "stage_type": _stage_type(sch),
        "cook": {"food_adept": {}, "exchange": None, "apply": None, "apply_nums": 0,
                 "last_refresh_ts": day * D, "pool": {}, "apply_pool": {}},
        "menu": {"integral": 0, "alliance_integral": 0, "daily_integral": 0, "daily_key": day,
                 "take_daily_chest": False, "alliance_id": aid_now,
                 "alliance_name": str((a or {}).get("name") or ""),
                 "alliance_abbr": str((a or {}).get("abbr") or ""),
                 "dishes_group_id": int(group), "take_preview_reward": False,
                 "submitted": {}, "submit_count": 0, "last_submit_ts": 0, "hint_sent": False,
                 "rank_mails": [], "change_mail_id": 0, "settled": False},
    }
    _day_fields(cur)
    return cur


# ---------------------------------------------------------------------------
# init / tick
# ---------------------------------------------------------------------------

def init_pushes(state, now: int | None = None) -> list[tuple[str, dict]]:
    """Read-only init pushes: notify_thanksgiving_cooking_info during the
    7-day cooking window and notify_thanksgiving_menu_activity_info during
    active + settlement days. Never writes state."""
    now = _now() if now is None else int(now)
    data = state.data
    if not _natural(data):
        return []
    sch = schedule(data, now)
    if not sch["active"]:
        return []
    cur = _current(data)
    if cur is not None and (_int(cur.get("cycle_index")) != sch["cycle_index"]
                            or now >= _int(cur.get("final_end_ts"))):
        cur = None
    view = cur if cur is not None else _readonly_view(data, sch, now)
    out = []
    if sch["window"]:
        out.append(("notify_thanksgiving_cooking_info", {"info": _cook_info_payload(view, now)}))
    out.append(("notify_thanksgiving_menu_activity_info", {"activity_info": _menu_info_payload(view, now)}))
    return out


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


def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"] if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, template_id: int, sub_type: int,
                        title: str, content: str, rewards: list[dict],
                        life: int = 0, extra: dict | None = None) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": 1, "second_type": int(sub_type),
        "title": str(title), "content": str(content), "ts": int(now),
        "read": False, "collected": False,
        "rewards": [{"id": _int(r["id"]), "count": _int(r["count"])} for r in (rewards or [])
                    if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)),
        "mail_template_id": int(template_id),
    }
    if extra:
        mail.update(copy.deepcopy(extra))
    mb["mails"].append(mail)
    return mail


def _send_template_mail(st, pushes: list, now: int, template_id: int, title: str,
                        content: str, pairs: list, extra: dict | None = None) -> dict | None:
    if _int(template_id) <= 0:
        return None
    mc = _mail_cfg(template_id)
    rewards = _pairs_out(pairs)
    m = _append_mail_locked(st.data, now, template_id, _int(mc.get("sub_type")),
                            title, content, rewards, _int(mc.get("life")), extra)
    pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
    return m


def _grant_pairs(st, pairs, reason: str, pushes: list) -> tuple[list, list, list]:
    kv, res_add, bag_add = experts._grant_pairs(st, pairs, reason)
    if res_add:
        pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return kv, res_add, bag_add


def _consume_items(st, pairs, pushes: list) -> None:
    totals: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            if iid not in totals:
                totals[iid] = 0
                order.append(iid)
            totals[iid] += cnt
    for iid in order:
        st.add_item(iid, -totals[iid])
    if order:
        pushes.append(("notify_backpack_update",
                       {"type": "del", "data": [{"id": iid, "count": totals[iid]} for iid in order]}))


def _has_items(st, pairs) -> bool:
    need: dict[int, int] = {}
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            need[iid] = need.get(iid, 0) + cnt
    return all(st.item_count(iid) >= n for iid, n in need.items())


def _menu_title(cur: dict, cook_title: bool = False) -> str:
    if cook_title:
        act = _cook_act(_int(cur.get("cook_id"))) or {}
    else:
        act = _menu_var(_int(cur.get("menu_id"))) or {}
    return str(((act.get("prefab") or {}).get("name_en")) or "")


def _settle_locked(st, cur: dict, now: int, pushes: list) -> bool:
    """Settle the cycle at end_ts: refund active trade, convert leftovers,
    send rank reward mails. Idempotent."""
    if cur.get("settled"):
        return False
    _day_fields(cur)
    data = st.data
    cook_act = _cook_act(_int(cur.get("cook_id"))) or {}
    ccfg = cook_act.get("config") or {}
    menu_act = _menu_var(_int(cur.get("menu_id"))) or {}
    mcfg = menu_act.get("config") or {}
    c = cur["cook"]
    m = cur["menu"]
    uid = _uid(data)
    cook_name = _menu_title(cur, cook_title=True)
    menu_name = _menu_title(cur, cook_title=False)

    # ---- cooking: refund / convert
    ex = c.get("exchange")
    if isinstance(ex, dict) and _int(ex.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        pairs = [[_int(ex.get("sub_id")), _int(ex.get("sub_num"))]]
        if pairs:
            st.add_item(pairs[0][0], pairs[0][1])
            pushes.append(("notify_backpack_update",
                           {"type": "add", "data": [{"id": pairs[0][0], "count": pairs[0][1]}]}))
            c["exchange_refunded"] = pairs[0][1]
        c["exchange"] = None
        c["pool"] = {k: v for k, v in (c.get("pool") or {}).items()
                     if not (isinstance(v, dict) and _int(v.get("owner")) == uid and _int(v.get("exchange_id")) == _int(ex.get("exchange_id")))}
        st.audit("feast_prep_exchange_refund", category="event", detail={"activity_id": _int(cur.get("cook_id")),
                 "exchange_id": _int(ex.get("exchange_id")), "sub_id": _int(ex.get("sub_id")),
                 "sub_num": _int(ex.get("sub_num")), "reason": "event_end"})
    ap = c.get("apply")
    if isinstance(ap, dict):
        c["apply"] = None
        c["apply_pool"] = {k: v for k, v in (c.get("apply_pool") or {}).items()
                           if not (isinstance(v, dict) and _int(v.get("owner")) == uid)}
    conv: dict[int, int] = {}
    use_item = _int(ccfg.get("use_item"))
    add_change = [int(x) for x in (ccfg.get("additional_change_item") or [])]
    if use_item and add_change and _int(add_change[1]) > 0:
        have = st.item_count(use_item)
        if have > 0:
            st.add_item(use_item, -have)
            conv[_int(add_change[1])] = conv.get(_int(add_change[1]), 0) + have * _int(add_change[2])
    ing_conv = 0
    for ing in cook_act.get("ingredients") or []:
        iid, cn = _int(ing.get("ingredient_item_id")), max(1, _int(ing.get("change_num"), 20))
        ch = ing.get("change") or [VOUCHER_CHEST, 1]
        have = st.item_count(iid)
        n = have // cn
        if n > 0:
            st.add_item(iid, -(n * cn))
            conv[_int(ch[0])] = conv.get(_int(ch[0]), 0) + n * _int(ch[1])
            ing_conv += n
    c_pairs = [[iid, cnt] for iid, cnt in conv.items() if cnt > 0]
    if c_pairs:
        cmail = _int(ccfg.get("change_mail"))
        content = _text("thanksgiving_cook_ui_52",
                        "This event has ended. Your leftover event items were converted into the following rewards. Be sure to claim them from your Backpack!")
        mail = _send_template_mail(st, pushes, now, cmail,
                                   "[%s] Event Items Converted" % cook_name, content, c_pairs,
                                   {"kind": "feast_prep_cook_convert", "activity_id": _int(cur.get("cook_id"))})
        c["end_mail_id"] = _int((mail or {}).get("id"))
        st.audit("feast_prep_cook_convert", category="event", detail={
            "activity_id": _int(cur.get("cook_id")), "rewards": _pairs_out(c_pairs),
            "ingredient_units": ing_conv, "mail_template_id": cmail,
            "mail_id": _int((mail or {}).get("id"))})

    # ---- menu: leftover dishes -> 4 x 100095 per dish (change_mail 10203)
    dish_change = [int(x) for x in (mcfg.get("dish_change") or [VOUCHER_CHEST, 4])]
    dishes_conv = 0
    for f in cook_act.get("foods") or []:
        fid = _int(f.get("fooditem_id"))
        have = st.item_count(fid)
        if have > 0:
            st.add_item(fid, -have)
            dishes_conv += have
    if dishes_conv > 0:
        mpairs = [[_int(dish_change[0]), dishes_conv * _int(dish_change[1])]]
        mmail = _int(mcfg.get("change_mail"))
        content = _text("thanksgiving_menu_ui_54",
                        "This event has ended. Your leftover event items were converted into the following rewards. Be sure to claim them from your Backpack!")
        mail = _send_template_mail(st, pushes, now, mmail,
                                   "[%s] Event Items Converted" % menu_name, content, mpairs,
                                   {"kind": "feast_prep_menu_convert", "activity_id": _int(cur.get("menu_id"))})
        m["change_mail_id"] = _int((mail or {}).get("id"))
        st.audit("feast_prep_menu_convert", category="event", detail={
            "activity_id": _int(cur.get("menu_id")), "dishes": dishes_conv,
            "rewards": _pairs_out(mpairs), "mail_template_id": mmail,
            "mail_id": _int((mail or {}).get("id"))})

    # ---- rank reward mails (single real account / single real alliance -> rank 1)
    a_now = _cur_alliance(data)
    aid_now = _int((a_now or {}).get("aid"))
    person_band = None
    if _int(m.get("integral")) > 0:
        for band in (menu_act.get("rank") or {}).get("person") or []:
            lo, hi = band["band"][0], band["band"][1]
            if _int(lo) <= 1 <= _int(hi) and band.get("rewards"):
                person_band = band
                break
    if person_band:
        pairs = [[int(p[0]), int(p[1])] for p in person_band["rewards"]]
        body_t = _text("thanksgiving_menu_ui_49",
                       "Well done on your mighty performance in the [%{activity_name}] event, in which you ranked No. %{num}. Your Ranking Rewards are attached, please be sure to claim them!")
        body = body_t.replace("%{activity_name}", menu_name).replace("%{num}", "1")
        mail = _send_template_mail(st, pushes, now, _int(mcfg.get("person_reward_mail")),
                                   "[%s] Personal Ranking Rewards" % menu_name, body, pairs,
                                   {"kind": "feast_prep_person_rank", "activity_id": _int(cur.get("menu_id")), "rank": 1})
        m["rank_mails"].append({"kind": "person", "rank": 1, "mail_id": _int((mail or {}).get("id")),
                                "rewards": _pairs_out(pairs)})
        st.audit("feast_prep_rank_mail", category="event", detail={
            "activity_id": _int(cur.get("menu_id")), "kind": "person", "rank": 1,
            "band": person_band["band"], "rewards": _pairs_out(pairs),
            "mail_template_id": _int(mcfg.get("person_reward_mail")),
            "mail_id": _int((mail or {}).get("id"))})
    alliance_band = None
    if _int(m.get("alliance_integral")) > 0 and _int(m.get("alliance_id")) > 0 and aid_now == _int(m.get("alliance_id")):
        for band in (menu_act.get("rank") or {}).get("alliance") or []:
            lo, hi = band["band"][0], band["band"][1]
            if _int(lo) <= 1 <= _int(hi) and band.get("rewards"):
                alliance_band = band
                break
    if alliance_band:
        pairs = [[int(p[0]), int(p[1])] for p in alliance_band["rewards"]]
        body_t = _text("thanksgiving_menu_ui_52",
                       "Congratulations on your alliance's mighty no. %{num} ranking in the [%{activity_name}] event. Your Ranking Rewards are attached, please be sure to claim them!")
        body = body_t.replace("%{activity_name}", menu_name).replace("%{num}", "1")
        mail = _send_template_mail(st, pushes, now, _int(mcfg.get("alliance_reward_mail")),
                                   "[%s] Alliance Ranking Rewards" % menu_name, body, pairs,
                                   {"kind": "feast_prep_alliance_rank", "activity_id": _int(cur.get("menu_id")), "rank": 1})
        m["rank_mails"].append({"kind": "alliance", "rank": 1, "mail_id": _int((mail or {}).get("id")),
                                "rewards": _pairs_out(pairs)})
        st.audit("feast_prep_rank_mail", category="event", detail={
            "activity_id": _int(cur.get("menu_id")), "kind": "alliance", "rank": 1,
            "alliance_id": _int(m.get("alliance_id")), "band": alliance_band["band"],
            "rewards": _pairs_out(pairs), "mail_template_id": _int(mcfg.get("alliance_reward_mail")),
            "mail_id": _int((mail or {}).get("id"))})

    cur["settled"] = True
    cur["settle_ts"] = int(now)
    m["settled"] = True
    st.audit("feast_prep_settle", category="event", detail={
        "cycle_index": _int(cur.get("cycle_index")), "cook_id": _int(cur.get("cook_id")),
        "menu_id": _int(cur.get("menu_id")), "integral": _int(m.get("integral")),
        "alliance_integral": _int(m.get("alliance_integral")),
        "dishes_converted": dishes_conv, "rank_mails": list(m.get("rank_mails") or [])})
    return True


def _archive_locked(st, root: dict, cur: dict, now: int, reason: str) -> None:
    cur["archived"] = True
    cur["archive_reason"] = reason
    cur["archived_ts"] = int(now)
    cur["updated_ts"] = int(now)
    m = cur.get("menu") or {}
    c = cur.get("cook") or {}
    root.setdefault("history", []).append({
        "cycle_index": _int(cur.get("cycle_index")), "serial_no": _int(cur.get("serial_no")),
        "variant": _int(cur.get("variant")), "cook_id": _int(cur.get("cook_id")),
        "menu_id": _int(cur.get("menu_id")), "start_ts": _int(cur.get("start_ts")),
        "end_ts": _int(cur.get("end_ts")), "final_end_ts": _int(cur.get("final_end_ts")),
        "integral": _int(m.get("integral")), "alliance_integral": _int(m.get("alliance_integral")),
        "cook_count": _int(c.get("cook_count")), "submit_count": _int(m.get("submit_count")),
        "rank_mails": list(m.get("rank_mails") or []), "reason": reason,
        "archived_ts": int(now),
    })
    del root["history"][:-12]
    root["current"] = None
    st.audit("feast_prep_archive", category="event", detail={
        "cycle_index": _int(cur.get("cycle_index")), "reason": reason,
        "integral": _int(m.get("integral")), "cook_count": _int(c.get("cook_count"))})


def _check_stage_locked(st, cur: dict, now: int, pushes: list) -> bool:
    new_stage = 3 if now >= _int(cur.get("end_ts")) else (
        1 if now < _int(cur.get("preview_end_ts")) else 2)
    if _int(cur.get("stage_type"), new_stage) == new_stage:
        return False
    old_stage = _int(cur.get("stage_type"), new_stage)
    cur["stage_type"] = new_stage
    _day_fields(cur)
    pushes.append(("notify_thanksgiving_menu_stage_change", {
        "id": _int(cur.get("menu_id")), "type": new_stage,
        "alliance_id": _int(cur["menu"].get("alliance_id"))}))
    pushes.append(("notify_thanksgiving_menu_activity_info", {"activity_info": _menu_info_payload(cur, now)}))
    st.audit("feast_prep_stage_change", category="event", before={"stage_type": old_stage},
             after={"stage_type": new_stage}, detail={"activity_id": _int(cur.get("menu_id")),
                                                      "day": _doing_day(_int(cur.get("start_ts")), now)})
    return True


def _roll_day_locked(st, cur: dict, now: int, pushes: list) -> bool:
    _day_fields(cur)
    day = _utc_day(now)
    if _int(cur.get("day_key")) == day:
        return False
    cur["day_key"] = day
    c, m = cur["cook"], cur["menu"]
    c["apply_nums"] = 0
    c["last_refresh_ts"] = day * D
    m["daily_integral"] = 0
    m["take_daily_chest"] = False
    m["daily_key"] = day
    st.audit("feast_prep_day_reset", category="event", detail={
        "day": day, "cycle_index": _int(cur.get("cycle_index"))})
    return True


def _maybe_hints_locked(st, cur: dict, now: int, pushes: list) -> bool:
    changed = False
    _day_fields(cur)
    c, m = cur["cook"], cur["menu"]
    end = _int(cur.get("end_ts"))
    if now >= end:
        return False
    cook_act = _cook_act(_int(cur.get("cook_id"))) or {}
    ccfg = cook_act.get("config") or {}
    cd = _int(ccfg.get("countdown_remaining"))
    if not c.get("hint_sent") and cd > 0 and _int(ccfg.get("hint_mail")) > 0 and now >= end - cd:
        name = _menu_title(cur, cook_title=True)
        bag = _item_name(_int(ccfg.get("use_item")))
        body_t = _text("thanksgiving_cook_ui_95",
                       "Honored Chief [%{activity_name}] is ending at %{time} (UTC). Be sure to cook with all [%{item_name1}] before the end of the event, after which each %{item_name2} will be converted into 10K Secured Resource Supply Chest *1.")
        body = (body_t.replace("%{activity_name}", name).replace("%{time}", _fmt_time(end))
                .replace("%{item_name1}", bag).replace("%{item_name2}", bag))
        mail = _send_template_mail(st, pushes, now, _int(ccfg.get("hint_mail")),
                                   "[%s] Ending Soon" % name, body, [], {"kind": "feast_prep_cook_hint"})
        c["hint_sent"] = True
        changed = True
        st.audit("feast_prep_hint_mail", category="event", detail={
            "activity_id": _int(cur.get("cook_id")), "kind": "cook",
            "mail_template_id": _int(ccfg.get("hint_mail")), "mail_id": _int((mail or {}).get("id"))})
    menu_act = _menu_var(_int(cur.get("menu_id"))) or {}
    mcfg = menu_act.get("config") or {}
    cd = _int(mcfg.get("countdown_remaining"))
    if not m.get("hint_sent") and cd > 0 and _int(mcfg.get("hint_mail")) > 0 and now >= end - cd:
        name = _menu_title(cur, cook_title=False)
        body_t = _text("thanksgiving_menu_ui_57",
                       "Honored Chief [%{activity_name}] is ending at %{time} (UTC). Be sure to submit all dishes by the end of the event. Each leftover Ingredient and Ingredient Pack will be converted into a 10K Secured Resource Supply Chest and 4 10K Secured Resource Supply Chests per Dish.")
        body = body_t.replace("%{activity_name}", name).replace("%{time}", _fmt_time(end))
        mail = _send_template_mail(st, pushes, now, _int(mcfg.get("hint_mail")),
                                   "[%s] Ending Soon" % name, body, [], {"kind": "feast_prep_menu_hint"})
        m["hint_sent"] = True
        changed = True
        st.audit("feast_prep_hint_mail", category="event", detail={
            "activity_id": _int(cur.get("menu_id")), "kind": "menu",
            "mail_template_id": _int(mcfg.get("hint_mail")), "mail_id": _int((mail or {}).get("id"))})
    return changed


def _alliance_changed_locked(st, cur: dict, now: int, pushes: list) -> bool:
    """If the player leaves/changes alliance: refund held trade/request and
    drop alliance points eligibility for the bound alliance (client strings
    cook_ui_50/51)."""
    _day_fields(cur)
    c = cur["cook"]
    a = _cur_alliance(st.data)
    aid_now = _int((a or {}).get("aid"))
    if _int(c.get("last_alliance_id"), 0) == aid_now:
        return False
    c["last_alliance_id"] = aid_now
    changed = False
    ex = c.get("exchange")
    if isinstance(ex, dict) and _int(ex.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        iid, cnt = _int(ex.get("sub_id")), _int(ex.get("sub_num"))
        st.add_item(iid, cnt)
        pushes.append(("notify_backpack_update", {"type": "add", "data": [{"id": iid, "count": cnt}]}))
        c["pool"] = {k: v for k, v in (c.get("pool") or {}).items()
                     if not (isinstance(v, dict) and _int(v.get("owner")) == _uid(st.data)
                             and _int(v.get("exchange_id")) == _int(ex.get("exchange_id")))}
        c["exchange"] = None
        changed = True
        st.audit("feast_prep_exchange_refund", category="event", detail={
            "activity_id": _int(cur.get("cook_id")), "exchange_id": _int(ex.get("exchange_id")),
            "sub_id": iid, "sub_num": cnt, "reason": "alliance_changed"})
    ap = c.get("apply")
    if isinstance(ap, dict):
        c["apply_pool"] = {k: v for k, v in (c.get("apply_pool") or {}).items()
                           if not (isinstance(v, dict) and _int(v.get("owner")) == _uid(st.data))}
        c["apply"] = None
        changed = True
    if changed:
        st.audit("feast_prep_alliance_left", category="event", detail={
            "activity_id": _int(cur.get("cook_id")), "alliance_id": aid_now})
        if _int(cur.get("start_ts")) <= now < _int(cur.get("end_ts")):
            pushes.append(("notify_thanksgiving_cooking_info", {"info": _cook_info_payload(cur, now)}))
    return changed


def tick(srv, conn, now: int | None = None) -> bool:
    st = srv.state
    data = st.data
    now = _now() if now is None else int(now)
    if not _natural(data):
        return False
    sch = schedule(data, now)
    pushes: list[tuple[str, dict]] = []
    changed = False
    with st.lock:
        root = _root(data)
        cur = _current(data)
        if cur is not None:
            _day_fields(cur)
            if now >= _int(cur.get("end_ts")) and not cur.get("settled"):
                if _settle_locked(st, cur, now, pushes):
                    changed = True
            if now >= _int(cur.get("final_end_ts")):
                reason = "ended"
                if sch["active"] and _int(sch["serial_no"]) != _int(cur.get("serial_no")):
                    # the player returned straight into a later cycle's window
                    reason = "new_cycle"
                _archive_locked(st, root, cur, now, reason)
                cur = None
                changed = True
        if cur is None and sch["active"]:
            root = _root(data, create=True)
            cur = _new_state_locked(st, sch, now)
            root["current"] = cur
            changed = True
            st.audit("feast_prep_start", category="event", detail={
                "cycle_index": _int(cur["cycle_index"]), "variant": _int(cur["variant"]),
                "cook_id": _int(cur["cook_id"]), "menu_id": _int(cur["menu_id"]),
                "start_ts": _int(cur["start_ts"]), "end_ts": _int(cur["end_ts"]),
                "final_end_ts": _int(cur["final_end_ts"]),
                "dishes_group_id": _int(cur["menu"]["dishes_group_id"]),
                "alliance_id": _int(cur["menu"]["alliance_id"]),
                "day": _doing_day(_int(cur["start_ts"]), now)})
            if now >= _int(cur.get("end_ts")):
                if _settle_locked(st, cur, now, pushes):
                    changed = True
            else:
                if _int(cur.get("start_ts")) <= now < _int(cur.get("end_ts")):
                    pushes.append(("notify_thanksgiving_cooking_info", {"info": _cook_info_payload(cur, now)}))
                pushes.append(("notify_thanksgiving_menu_activity_info", {"activity_info": _menu_info_payload(cur, now)}))
        if cur is not None and not cur.get("archived"):
            rolled = _roll_day_locked(st, cur, now, pushes)
            if rolled:
                changed = True
            stage_changed = _check_stage_locked(st, cur, now, pushes)
            if stage_changed:
                changed = True
            if rolled and _int(cur.get("start_ts")) <= now < _int(cur.get("end_ts")):
                pushes.append(("notify_thanksgiving_cooking_info", {"info": _cook_info_payload(cur, now)}))
                if not stage_changed:
                    pushes.append(("notify_thanksgiving_menu_activity_info", {"activity_info": _menu_info_payload(cur, now)}))
            if _alliance_changed_locked(st, cur, now, pushes):
                changed = True
            if now < _int(cur.get("end_ts")) and _maybe_hints_locked(st, cur, now, pushes):
                changed = True
            if now >= _int(cur.get("end_ts")) and not cur.get("settled"):
                if _settle_locked(st, cur, now, pushes):
                    changed = True
            if changed:
                cur["updated_ts"] = int(now)
        if changed:
            if root is None:
                root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception as e:  # noqa: BLE001
            try:
                srv.log("[feast_prep push] %s failed: %r" % (name, e))
            except Exception:  # noqa: BLE001
                pass
    return changed


# ---------------------------------------------------------------------------
# bag opening (req_use_item hook)
# ---------------------------------------------------------------------------

def _roll_bag(drop_id: int) -> list[int]:
    row = None
    for act in (config().get("cooking", {}).get("activities") or {}).values():
        bd = act.get("bag_drop") or {}
        if _int(bd.get("id")) == _int(drop_id):
            row = bd
            break
    if not row:
        return []
    rates = row.get("rates") or []
    total = sum(_int(r[2]) for r in rates)
    if total <= 0:
        return []
    pick = _RNG.randrange(total)
    acc = 0
    for iid, cnt, w in rates:
        acc += _int(w)
        if pick < acc:
            return [_int(iid), _int(cnt)]
    return [_int(rates[-1][0]), _int(rates[-1][1])]


def _open_bag(srv, conn, req) -> dict:
    st = srv.state
    data = st.data
    iid = _int((req or {}).get("id"))
    cnt = max(1, _int((req or {}).get("count"), 1))
    bags = _daggers()
    if iid not in bags:
        return ok(code=E_COND, result=[])
    act_id, drop_id = bags[iid]
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        cur = _current(data)
        sch = schedule(data, now)
        if cur is None or _int(cur.get("cook_id")) != act_id or not sch.get("cook_active") \
                or _int(cur.get("cycle_index")) != _int(sch.get("cycle_index")):
            return ok(code=E_COND, result=[])
        have = st.item_count(iid)
        if have <= 0:
            return ok(code=0, result=[])
        use = min(have, cnt)
        rolls: dict[int, int] = {}
        order: list[int] = []
        for _ in range(use):
            r = _roll_bag(drop_id)
            if not r:
                continue
            if r[0] not in rolls:
                rolls[r[0]] = 0
                order.append(r[0])
            rolls[r[0]] += r[1]
        if not order:
            return ok(code=E_COND, result=[])
        st.add_item(iid, -use)
        pairs = [[k, rolls[k]] for k in order]
        kv, res_add, bag_add = experts._grant_pairs(st, pairs, "feast_prep_open_bag")
        _day_fields(cur)
        c = cur["cook"]
        for k in order:
            c["cooked"].setdefault("opened", {})
            c["cooked"]["opened"][str(k)] = _int(c["cooked"]["opened"].get(str(k))) + rolls[k]
        cur["updated_ts"] = int(now)
        _root(data)["updated_ts"] = int(now)
        st.save()
        st.audit("feast_prep_open_bag", category="event", before={"item_id": iid, "count": have},
                 after={"item_id": iid, "count": have - use},
                 detail={"activity_id": act_id, "drop_id": drop_id, "bags": use,
                         "rewards": _pairs_out(pairs)})
        pushes.append(("notify_backpack_update", {"type": "del", "data": [{"id": iid, "count": use}]}))
        if res_add:
            pushes.append(("notify_resource_update", {"type": "add", "data": res_add}))
        if bag_add:
            pushes.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass
    return ok(result=_pairs_out(pairs))


# ---------------------------------------------------------------------------
# cooking request handlers
# ---------------------------------------------------------------------------

def _cook_ctx(st, req, now):
    """Return (cur, act, err) for cooking requests during the active window."""
    data = st.data
    aid = _int((req or {}).get("id"))
    cur = _current(data)
    if cur is None or _int(cur.get("cook_id")) != aid:
        return None, None, E_CK_CONF
    if not (_int(cur.get("start_ts")) <= now < _int(cur.get("end_ts"))):
        return None, None, E_CK_CONF
    act = _cook_act(aid)
    if not act:
        return None, None, E_CK_CONF
    _day_fields(cur)
    return cur, act, 0


def _roll_day_inline(st, cur, now, pushes=None) -> bool:
    day = _utc_day(now)
    if _int(cur.get("day_key")) == day:
        return False
    return _roll_day_locked(st, cur, now, [])


def _food_row(act: dict, food_id: int) -> dict | None:
    for f in act.get("foods") or []:
        if _int(f.get("fooditem_id")) == _int(food_id):
            return f
    return None


def _ing_row(act: dict, item_id: int) -> dict | None:
    for g in act.get("ingredients") or []:
        if _int(g.get("ingredient_item_id")) == _int(item_id):
            return g
    return None


def _cost_pairs(food: dict, mult: int = 1) -> list[list[int]]:
    return [[_int(p[0]), _int(p[1]) * max(1, int(mult))] for p in (food.get("from_item_id") or [])]


def _run_cook(srv, conn, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        return ok(code=E_COND)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        changed = False
        root = _root(data)
        cur = _current(data)
        sch = schedule(data, now)
        if cur is None and sch["active"]:
            root = _root(data, create=True)
            cur = _new_state_locked(st, sch, now)
            root["current"] = cur
            changed = True
            st.audit("feast_prep_start", category="event", detail={
                "cycle_index": _int(cur["cycle_index"]), "variant": _int(cur["variant"]),
                "cook_id": _int(cur["cook_id"]), "menu_id": _int(cur["menu_id"]),
                "start_ts": _int(cur["start_ts"]), "end_ts": _int(cur["end_ts"]),
                "final_end_ts": _int(cur["final_end_ts"]),
                "dishes_group_id": _int(cur["menu"]["dishes_group_id"]),
                "alliance_id": _int(cur["menu"]["alliance_id"]),
                "day": _doing_day(_int(cur["start_ts"]), now)})
        resp = ok(code=E_CK_CONF)
        if cur is not None:
            _day_fields(cur)
            if _roll_day_inline(st, cur, now, pushes):
                changed = True
            if _alliance_changed_locked(st, cur, now, pushes):
                changed = True
            if _int((req or {}).get("id")) == _int(cur.get("cook_id")) \
                    and _int(cur.get("start_ts")) <= now < _int(cur.get("end_ts")):
                resp, mutated = fn(st, cur, now, req or {}, pushes, act_ctx=sch)
                if mutated:
                    cur["updated_ts"] = int(now)
                    changed = True
        if changed:
            root = root or _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass
    return resp


def _tiro_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    food = _food_row(act, _int(req.get("food_id")))
    if not food:
        return ok(code=E_CK_FOOD), False
    typ = _int(req.get("type"))
    if typ not in (1, 2):
        return ok(code=E_CK_TYPE), False
    cost = _cost_pairs(food, 1)
    if not _has_items(st, cost):
        return ok(code=E_CK_COST), False
    _consume_items(st, cost, pushes)
    fid = _int(food.get("fooditem_id"))
    _grant_pairs(st, [[fid, 1]], "feast_prep_cook_food", pushes)
    c = cur["cook"]
    c["cook_count"] = _int(c.get("cook_count")) + 1
    c["cooked"][str(fid)] = _int(c["cooked"].get(str(fid))) + 1
    unlocked = False
    if typ == 2:
        c["perfect_count"] = _int(c.get("perfect_count")) + 1
        if not c["food_adept"].get(str(fid)):
            c["food_adept"][str(fid)] = True
            unlocked = True
    st.audit("feast_prep_cook_tiro", category="event",
             before={"count": st.item_count(fid) - 1, "adept": bool(c["food_adept"].get(str(fid)))},
             after={"count": st.item_count(fid), "adept": bool(c["food_adept"].get(str(fid)))},
             detail={"activity_id": _int(req.get("id")), "food_id": fid, "type": typ,
                     "cost": _pairs_out(cost), "adept_unlocked": unlocked,
                     "ledger_reason": "feast_prep_cook_food"})
    return ok(), True


def _adept_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    food = _food_row(act, _int(req.get("food_id")))
    if not food:
        return ok(code=E_CK_FOOD), False
    nums = _int(req.get("nums"))
    if nums <= 0 or nums > 999:
        return ok(code=E_SUB_NUMS), False
    fid = _int(food.get("fooditem_id"))
    c = cur["cook"]
    if not c["food_adept"].get(str(fid)):
        return ok(code=E_CK_ADEPT), False
    cost = _cost_pairs(food, nums)
    if not _has_items(st, cost):
        return ok(code=E_CK_COST), False
    _consume_items(st, cost, pushes)
    _grant_pairs(st, [[fid, nums]], "feast_prep_cook_food", pushes)
    c["cook_count"] = _int(c.get("cook_count")) + nums
    c["fast_count"] = _int(c.get("fast_count")) + nums
    c["cooked"][str(fid)] = _int(c["cooked"].get(str(fid))) + nums
    st.audit("feast_prep_cook_adept", category="event",
             detail={"activity_id": _int(req.get("id")), "food_id": fid, "nums": nums,
                     "cost": _pairs_out(cost), "ledger_reason": "feast_prep_cook_food"})
    return ok(), True


def _submit_exchange_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    a = _cur_alliance(st.data)
    if not a:
        return ok(code=E_EX_NO_ALLIANCE), False
    sub_id, sub_num = _int(req.get("sub_id")), _int(req.get("sub_num"))
    add_id, add_num = _int(req.get("add_id")), _int(req.get("add_num"))
    g_sub, g_add = _ing_row(act, sub_id), _ing_row(act, add_id)
    if not g_sub or not g_add or sub_id == add_id:
        return ok(code=E_EX_CONF), False
    if sub_num <= 0 or add_num <= 0:
        return ok(code=E_SUB_NUMS), False
    limit_n = max(1, _int(g_sub.get("change_num"), 20))
    limit_a = max(1, _int(g_add.get("change_num"), 20))
    if sub_num > limit_n or add_num > limit_a:
        return ok(code=E_SUB_NUMS_ABOVE), False
    ex = c.get("exchange")
    if isinstance(ex, dict) and _int(ex.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_EX_ALREADY), False
    actual_limit = max(1, _int((act.get("config") or {}).get("exchange_limit"), 1))
    active_mine = sum(1 for v in (c.get("pool") or {}).values()
                      if isinstance(v, dict) and _int(v.get("owner")) == _uid(st.data)
                      and _int(v.get("state"), 1) == E_EXCHANGE_IN_PROGRESS)
    if active_mine >= actual_limit:
        return ok(code=E_EX_ABOVE_LIMIT), False
    if st.item_count(sub_id) < sub_num:
        return ok(code=E_ITEM), False
    _consume_items(st, [[sub_id, sub_num]], pushes)
    ex_id = _int(c.get("exchange_next_id"), 1)
    c["exchange_next_id"] = ex_id + 1
    entry = {"exchange_id": ex_id, "owner": _uid(st.data), "state": E_EXCHANGE_IN_PROGRESS,
             "sub_id": sub_id, "sub_num": sub_num, "add_id": add_id, "add_num": add_num,
             "exchange_uid": 0, "created_ts": int(now)}
    c["exchange"] = entry
    c.setdefault("pool", {})[str(ex_id)] = copy.deepcopy(entry)
    pushes.append(("notify_thanksgiving_cooking_exchange_update", {
        "id": _int(req.get("id")), "exchange_id": ex_id, "exchange_info": _self_exchange_dict(entry)}))
    st.audit("feast_prep_submit_exchange", category="event", detail={
        "activity_id": _int(req.get("id")), "exchange_id": ex_id, "sub_id": sub_id,
        "sub_num": sub_num, "add_id": add_id, "add_num": add_num})
    return ok(exchange_id=ex_id, exchange_info=_self_exchange_dict(entry)), True


def _cancel_exchange_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    ex_id = _int(req.get("exchange_id"))
    ex = c.get("exchange")
    if not isinstance(ex, dict) or _int(ex.get("exchange_id")) != ex_id:
        pool = (c.get("pool") or {}).get(str(ex_id))
        if isinstance(pool, dict) and _int(pool.get("owner")) == _uid(st.data) and _int(pool.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
            ex = pool
        else:
            return ok(code=E_EX_NO_EXIST), False
    if _int(ex.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_EX_NO_IN_PROGRESS), False
    iid, cnt = _int(ex.get("sub_id")), _int(ex.get("sub_num"))
    st.add_item(iid, cnt)
    pushes.append(("notify_backpack_update", {"type": "add", "data": [{"id": iid, "count": cnt}]}))
    c["pool"] = {k: v for k, v in (c.get("pool") or {}).items()
                 if not (isinstance(v, dict) and _int(v.get("exchange_id")) == ex_id)}
    if isinstance(c.get("exchange"), dict) and _int(c["exchange"].get("exchange_id")) == ex_id:
        c["exchange"] = None
    st.audit("feast_prep_cancel_exchange", category="event", detail={
        "activity_id": _int(req.get("id")), "exchange_id": ex_id, "refund_id": iid, "refund_num": cnt})
    return ok(), True


def _exchange_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    owner, ex_id = _int(req.get("owner")), _int(req.get("exchange_id"))
    entry = (c.get("pool") or {}).get(str(ex_id))
    if not isinstance(entry, dict) or _int(entry.get("owner")) != owner:
        return ok(code=E_EX_NO_EXIST), False
    if owner == _uid(st.data):
        return ok(code=E_EX_SELF), False
    if _int(entry.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_EX_IN_PROGRESS), False
    add_id, add_num = _int(entry.get("add_id")), _int(entry.get("add_num"))
    sub_id, sub_num = _int(entry.get("sub_id")), _int(entry.get("sub_num"))
    if st.item_count(add_id) < add_num:
        return ok(code=E_ITEM), False
    _consume_items(st, [[add_id, add_num]], pushes)
    pushes.append(("notify_backpack_update", {"type": "add", "data": [{"id": sub_id, "count": sub_num}]}))
    st.add_item(sub_id, sub_num)
    entry["state"] = E_EXCHANGE_COMPLETED
    entry["exchange_uid"] = _uid(st.data)
    entry["completed_ts"] = int(now)
    st.audit("feast_prep_exchange_take", category="event", detail={
        "activity_id": _int(req.get("id")), "exchange_id": ex_id, "owner": owner,
        "give_id": add_id, "give_num": add_num, "get_id": sub_id, "get_num": sub_num})
    return ok(), True


def _get_exchange_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    ex_id = _int(req.get("exchange_id"))
    ex = c.get("exchange")
    if not isinstance(ex, dict) or _int(ex.get("exchange_id")) != ex_id:
        return ok(code=E_EX_NO_EXIST), False
    if _int(ex.get("state"), 1) != E_EXCHANGE_COMPLETED:
        return ok(code=E_EX_NO_FINISH), False
    iid, cnt = _int(ex.get("add_id")), _int(ex.get("add_num"))
    _grant_pairs(st, [[iid, cnt]], "feast_prep_exchange_get", pushes)
    c["pool"] = {k: v for k, v in (c.get("pool") or {}).items()
                 if not (isinstance(v, dict) and _int(v.get("exchange_id")) == ex_id)}
    c["exchange"] = None
    st.audit("feast_prep_get_exchange", category="event", detail={
        "activity_id": _int(req.get("id")), "exchange_id": ex_id, "get_id": iid, "get_num": cnt,
        "exchange_uid": _int(ex.get("exchange_uid"))})
    return ok(), True


def _exchange_lst_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    by_owner: dict[int, list[dict]] = {}
    for key in sorted((cur["cook"].get("pool") or {}), key=lambda x: _int(x)):
        e = (cur["cook"]["pool"]).get(key)
        if not isinstance(e, dict) or _int(e.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
            continue
        by_owner.setdefault(_int(e.get("owner")), []).append({
            "exchange_id": _int(e.get("exchange_id")),
            "info": {"sub_id": _int(e.get("sub_id")), "sub_num": _int(e.get("sub_num")),
                     "add_id": _int(e.get("add_id")), "add_num": _int(e.get("add_num"))}})
    lst = [{"owner": o, "info": items} for o, items in by_owner.items()]
    return ok(lst=lst), False


def _apply_food_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    a = _cur_alliance(st.data)
    if not a:
        return ok(code=E_AP_NO_ALLIANCE), False
    food_id, nums = _int(req.get("food_id")), _int(req.get("nums"))
    ing = _ing_row(act, food_id)
    if not ing:
        return ok(code=E_EX_CONF), False
    if nums <= 0:
        return ok(code=E_SUB_NUMS), False
    ap = c.get("apply")
    if isinstance(ap, dict) and _int(ap.get("state"), 1) == E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_AP_ABOVE_LIMIT), False
    max_daily = max(0, _int((act.get("config") or {}).get("request_time"), 50))
    # daily budget resets at UTC midnight
    if _utc_day(_int(c.get("last_refresh_ts"), 0)) != _utc_day(now):
        c["apply_nums"] = 0
        c["last_refresh_ts"] = _utc_day_start(now)
    used = _int(c.get("apply_nums"))
    if used + nums > max_daily:
        return ok(code=E_AP_NUMS_ABOVE), False
    ap_id = _int(c.get("apply_next_id"), 1)
    c["apply_next_id"] = ap_id + 1
    entry = {"apply_id": ap_id, "owner": _uid(st.data), "food_id": food_id, "nums": nums,
             "state": E_EXCHANGE_IN_PROGRESS, "give_uid": 0, "created_ts": int(now)}
    c["apply"] = entry
    c.setdefault("apply_pool", {})[str(ap_id)] = copy.deepcopy(entry)
    c["apply_nums"] = used + nums
    c["last_refresh_ts"] = _utc_day_start(now)
    st.audit("feast_prep_apply_food", category="event", detail={
        "activity_id": _int(req.get("id")), "apply_id": ap_id, "food_id": food_id,
        "nums": nums, "apply_nums": c["apply_nums"], "daily_limit": max_daily})
    return ok(apply_id=ap_id, apply_nums=c["apply_nums"], apply_food=_apply_food_dict(entry),
              last_refresh_ts=c["last_refresh_ts"]), True


def _cancel_apply_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    ap_id = _int(req.get("apply_id"))
    ap = c.get("apply")
    if not isinstance(ap, dict) or _int(ap.get("apply_id")) != ap_id:
        return ok(code=E_AP_NO_IN_PROGRESS), False
    if _int(ap.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_AP_NO_IN_PROGRESS), False
    c["apply_pool"] = {k: v for k, v in (c.get("apply_pool") or {}).items()
                       if not (isinstance(v, dict) and _int(v.get("apply_id")) == ap_id)}
    c["apply"] = None
    c["apply_nums"] = max(0, _int(c.get("apply_nums")) - _int(ap.get("nums")))
    c["last_refresh_ts"] = _utc_day_start(now) if _utc_day(_int(c.get("last_refresh_ts"), 0)) == _utc_day(now) else _int(c.get("last_refresh_ts"))
    st.audit("feast_prep_cancel_apply", category="event", detail={
        "activity_id": _int(req.get("id")), "apply_id": ap_id, "refund": _int(ap.get("nums")),
        "apply_nums": c["apply_nums"]})
    return ok(apply_nums=c["apply_nums"], last_refresh_ts=_int(c.get("last_refresh_ts"))), True


def _give_food_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    a = _cur_alliance(st.data)
    if not a:
        return ok(code=E_AP_NO_ALLIANCE), False
    owner, ap_id = _int(req.get("owner")), _int(req.get("apply_id"))
    entry = (c.get("apply_pool") or {}).get(str(ap_id))
    if not isinstance(entry, dict) or _int(entry.get("owner")) != owner:
        return ok(code=E_AP_NO_IN_PROGRESS), False
    if owner == _uid(st.data):
        return ok(code=E_AP_SELF), False
    if _int(entry.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
        return ok(code=E_AP_NO_IN_PROGRESS), False
    food_id, nums = _int(entry.get("food_id")), _int(entry.get("nums"))
    if st.item_count(food_id) < nums:
        return ok(code=E_ITEM), False
    _consume_items(st, [[food_id, nums]], pushes)
    entry["state"] = E_EXCHANGE_COMPLETED
    entry["give_uid"] = _uid(st.data)
    entry["gave_ts"] = int(now)
    # donation reward: personal (and alliance when bound) Feast Points
    ing = _ing_row(act, food_id) or {}
    gp = ing.get("give_person") or (act.get("config") or {}).get("show_give_person") or [0, 0]
    ga = ing.get("give_alliance") or (act.get("config") or {}).get("show_give_alliance") or [0, 0]
    m = cur["menu"]
    if _int(m.get("daily_key")) != _utc_day(now):
        m["daily_key"] = _utc_day(now)
        m["daily_integral"] = 0
        m["take_daily_chest"] = False
    p_pts = max(0, _int(gp[1]))
    a_pts = max(0, _int(ga[1]))
    m["integral"] = _int(m.get("integral")) + p_pts
    m["daily_integral"] = _int(m.get("daily_integral")) + p_pts
    aid_now = _int((a or {}).get("aid"))
    alliance_ok = _int(m.get("alliance_id")) > 0 and _int(m.get("alliance_id")) == aid_now
    if alliance_ok:
        m["alliance_integral"] = _int(m.get("alliance_integral")) + a_pts
    st.audit("feast_prep_give_food", category="event", detail={
        "activity_id": _int(req.get("id")), "apply_id": ap_id, "owner": owner,
        "food_id": food_id, "nums": nums, "person_points": p_pts,
        "alliance_points": a_pts if alliance_ok else 0, "person_res": _int(gp[0]),
        "alliance_res": _int(ga[0])})
    return ok(), True


def _get_apply_food_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    c = cur["cook"]
    ap_id = _int(req.get("apply_id"))
    ap = c.get("apply")
    if not isinstance(ap, dict) or _int(ap.get("apply_id")) != ap_id:
        return ok(code=E_EX_NO_EXIST), False
    if _int(ap.get("state"), 1) != E_EXCHANGE_COMPLETED:
        return ok(code=E_AP_NO_FINISH), False
    food_id, nums = _int(ap.get("food_id")), _int(ap.get("nums"))
    _grant_pairs(st, [[food_id, nums]], "feast_prep_apply_get", pushes)
    c["apply_pool"] = {k: v for k, v in (c.get("apply_pool") or {}).items()
                       if not (isinstance(v, dict) and _int(v.get("apply_id")) == ap_id)}
    c["apply"] = None
    st.audit("feast_prep_get_apply_food", category="event", detail={
        "activity_id": _int(req.get("id")), "apply_id": ap_id, "food_id": food_id,
        "nums": nums, "give_uid": _int(ap.get("give_uid")),
        "ledger_reason": "feast_prep_apply_get"})
    return ok(), True


def _apply_lst_fn(st, cur, now, req, pushes, act_ctx=None):
    act = _cook_act(_int(req.get("id")))
    if not act:
        return ok(code=E_CK_CONF), False
    by_owner: dict[int, list[dict]] = {}
    for key in sorted((cur["cook"].get("apply_pool") or {}), key=lambda x: _int(x)):
        e = (cur["cook"]["apply_pool"]).get(key)
        if not isinstance(e, dict) or _int(e.get("state"), 1) != E_EXCHANGE_IN_PROGRESS:
            continue
        by_owner.setdefault(_int(e.get("owner")), []).append({
            "apply_id": _int(e.get("apply_id")),
            "info": {"nums": _int(e.get("nums")), "food_id": _int(e.get("food_id"))}})
    lst = [{"owner": o, "info": items} for o, items in by_owner.items()]
    return ok(lst=lst), False


def _empty_fn(st, cur, now, req, pushes, act_ctx=None):
    return {}, False


# ---------------------------------------------------------------------------
# menu request handlers
# ---------------------------------------------------------------------------

def _menu_ctx(st, req, now):
    data = st.data
    aid = _int((req or {}).get("id"))
    cur = _current(data)
    if cur is None or _int(cur.get("menu_id")) != aid:
        return None, None, E_MENU_ERR
    if not (_int(cur.get("start_ts")) <= now < _int(cur.get("final_end_ts"))):
        return None, None, E_MENU_ERR
    act = _menu_var(aid)
    if not act:
        return None, None, E_MENU_ERR
    _day_fields(cur)
    return cur, act, 0


def _run_menu(srv, conn, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        return ok(code=E_COND)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        changed = False
        root = _root(data)
        cur = _current(data)
        sch = schedule(data, now)
        if cur is None and sch["active"]:
            root = _root(data, create=True)
            cur = _new_state_locked(st, sch, now)
            root["current"] = cur
            changed = True
            st.audit("feast_prep_start", category="event", detail={
                "cycle_index": _int(cur["cycle_index"]), "variant": _int(cur["variant"]),
                "cook_id": _int(cur["cook_id"]), "menu_id": _int(cur["menu_id"]),
                "start_ts": _int(cur["start_ts"]), "end_ts": _int(cur["end_ts"]),
                "final_end_ts": _int(cur["final_end_ts"]),
                "dishes_group_id": _int(cur["menu"]["dishes_group_id"]),
                "alliance_id": _int(cur["menu"]["alliance_id"]),
                "day": _doing_day(_int(cur["start_ts"]), now)})
        resp = ok(code=E_MENU_ERR)
        if cur is not None:
            _day_fields(cur)
            if _roll_day_inline(st, cur, now, pushes):
                changed = True
            if _int((req or {}).get("id")) == _int(cur.get("menu_id")) \
                    and _int(cur.get("start_ts")) <= now < _int(cur.get("final_end_ts")):
                resp, mutated = fn(st, cur, now, req or {}, pushes, act_ctx=sch)
                if mutated:
                    cur["updated_ts"] = int(now)
                    changed = True
        if changed:
            root = root or _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    for name, payload in pushes:
        try:
            push(srv, conn, name, payload)
        except Exception:  # noqa: BLE001
            pass
    return resp


def _dish_row(act: dict, dishes_id: int) -> dict | None:
    for d in act.get("dishes") or []:
        if _int(d.get("dishes_id")) == _int(dishes_id):
            return d
    return None


def _submit_dishes_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    menu_act = _menu_var(aid)
    if not menu_act:
        return ok(code=E_MENU_ERR), False
    if not (_int(cur.get("preview_end_ts")) <= now < _int(cur.get("end_ts"))):
        return ok(code=E_COND), False
    dish = _dish_row(menu_act, _int(req.get("dishes_id")))
    if not dish:
        return ok(code=E_MENU_CONF), False
    count = _int(req.get("count"))
    if count <= 0:
        return ok(code=E_COND), False
    limit = max(0, _int(dish.get("limit"), 9999))
    if limit and count > limit:
        return ok(code=E_COND), False
    food_id = _int((dish.get("need") or [[0, 0]])[0][0])
    if st.item_count(food_id) < count:
        return ok(code=E_ITEM), False
    m = cur["menu"]
    if _int(m.get("daily_key")) != _utc_day(now):
        m["daily_key"] = _utc_day(now)
        m["daily_integral"] = 0
        m["take_daily_chest"] = False
    day = max(1, min(6, _doing_day(_int(cur.get("start_ts")), now)))
    group = _int(m.get("dishes_group_id"), 1)
    pct = _urgent_percent(menu_act, group, day, _int(dish.get("dishes_id")))
    urgent = pct != 100
    gain_p = (_int(dish.get("person_point")) * count * pct) // 100
    gain_a = (_int(dish.get("alliance_point")) * count * pct) // 100
    _consume_items(st, [[food_id, count]], pushes)
    a = _cur_alliance(st.data)
    aid_now = _int((a or {}).get("aid"))
    alliance_ok = _int(m.get("alliance_id")) > 0 and _int(m.get("alliance_id")) == aid_now
    before = {"integral": _int(m.get("integral")), "alliance_integral": _int(m.get("alliance_integral")),
              "daily_integral": _int(m.get("daily_integral")), "count": st.item_count(food_id) + count}
    m["integral"] = _int(m.get("integral")) + gain_p
    m["daily_integral"] = _int(m.get("daily_integral")) + gain_p
    if alliance_ok:
        m["alliance_integral"] = _int(m.get("alliance_integral")) + gain_a
    m["submitted"][str(_int(dish.get("dishes_id")))] = _int(m["submitted"].get(str(_int(dish.get("dishes_id"))))) + count
    m["submit_count"] = _int(m.get("submit_count")) + count
    m["last_submit_ts"] = int(now)
    st.audit("feast_prep_submit_dishes", category="event", before=before,
             after={"integral": _int(m.get("integral")), "alliance_integral": _int(m.get("alliance_integral")),
                    "daily_integral": _int(m.get("daily_integral")), "count": st.item_count(food_id)},
             detail={"activity_id": aid, "dishes_id": _int(dish.get("dishes_id")), "food_id": food_id,
                     "count": count, "day": day, "group": group, "percent": pct, "urgent": urgent,
                     "person_points": gain_p, "alliance_points": gain_a if alliance_ok else 0,
                     "alliance_ok": bool(alliance_ok)})
    for _hook in SUBMIT_HOOKS:
        try:
            _hook(st, pushes, now, gain_p, aid)
        except Exception as _e:  # noqa: BLE001
            print("[feast_prep] submit hook failed: %r" % (_e,), flush=True)
    return ok(person_integral=gain_p, alliance_integral=gain_a if alliance_ok else 0,
              total_integral=_int(m.get("integral")), time=int(now)), True


def _take_daily_chest_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    menu_act = _menu_var(aid)
    if not menu_act:
        return ok(code=E_MENU_ERR), False
    if not (_int(cur.get("preview_end_ts")) <= now < _int(cur.get("end_ts"))):
        return ok(code=E_COND), False
    m = cur["menu"]
    if _int(m.get("daily_key")) != _utc_day(now):
        m["daily_key"] = _utc_day(now)
        m["daily_integral"] = 0
        m["take_daily_chest"] = False
    if m.get("take_daily_chest"):
        return ok(code=E_DAILY_TAKEN), False
    cfg = menu_act.get("config") or {}
    need = _int(cfg.get("daily_chest_point"), 2500)
    if _int(m.get("daily_integral")) < need:
        return ok(code=E_DAILY_NOT_ENOUGH), False
    pairs = [[int(p[0]), int(p[1])] for p in (cfg.get("daily_chest_reward") or [])]
    name = _menu_title(cur, cook_title=False)
    body_t = _text("thanksgiving_menu_ui_41",
                   "Submit Dishes daily to receive %{num} Personal Dining Points and rewards for that day.")
    mail = _send_template_mail(st, pushes, now, _int(cfg.get("daily_chest_reward_mail")),
                               "[%s] Daily Rewards" % name, body_t.replace("%{num}", str(need)), pairs,
                               {"kind": "feast_prep_daily_chest", "activity_id": aid})
    m["take_daily_chest"] = True
    st.audit("feast_prep_daily_chest", category="event", detail={
        "activity_id": aid, "day": _utc_day(now), "daily_integral": _int(m.get("daily_integral")),
        "rewards": _pairs_out(pairs), "mail_template_id": _int(cfg.get("daily_chest_reward_mail")),
        "mail_id": _int((mail or {}).get("id"))})
    return ok(), True


def _take_preview_reward_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    menu_act = _menu_var(aid)
    if not menu_act:
        return ok(code=E_MENU_ERR), False
    if not (_int(cur.get("start_ts")) <= now < _int(cur.get("preview_end_ts"))):
        return ok(code=E_NO_PREVIEW), False
    m = cur["menu"]
    if m.get("take_preview_reward"):
        return ok(code=E_PREVIEW_TAKEN), False
    cfg = menu_act.get("config") or {}
    pairs = [[int(p[0]), int(p[1])] for p in (cfg.get("preview_reward") or [])]
    if not pairs:
        return ok(code=E_NO_PREVIEW), False
    _grant_pairs(st, pairs, "feast_prep_preview_reward", pushes)
    m["take_preview_reward"] = True
    st.audit("feast_prep_preview_reward", category="event", detail={
        "activity_id": aid, "rewards": _pairs_out(pairs),
        "ledger_reason": "feast_prep_preview_reward"})
    return ok(), True


def _rank_for(menu_act: dict, integral: int, alliance_integral: int, aid: int, uid: int,
              last_ts: int) -> list[dict]:
    person = {"type": 1, "list_data": [], "self_rank": -1,
              "self_rank_data": {"key": uid, "value": [0, 0]}}
    if integral > 0:
        person["list_data"] = [{"key": uid, "value": [int(integral), int(last_ts)]}]
        person["self_rank"] = 1
        person["self_rank_data"] = {"key": uid, "value": [int(integral), int(last_ts)]}
    alliance = {"type": 2, "list_data": [], "self_rank": -1,
                "self_rank_data": {"key": 0, "value": [0, 0]}}
    if alliance_integral > 0 and aid > 0:
        alliance["list_data"] = [{"key": int(aid), "value": [int(alliance_integral), int(last_ts)]}]
        alliance["self_rank"] = 1
        alliance["self_rank_data"] = {"key": int(aid), "value": [int(alliance_integral), int(last_ts)]}
    return [person, alliance]


def _rank_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    menu_act = _menu_var(aid)
    if not menu_act:
        return ok(code=E_MENU_ERR), False
    rtype = _int(req.get("type"))
    if rtype not in (0, 1, 2):
        return ok(code=E_MENU_ERR), False
    m = cur["menu"]
    infos = _rank_for(menu_act, _int(m.get("integral")), _int(m.get("alliance_integral")),
                      _int(m.get("alliance_id")), _uid(st.data), _int(m.get("last_submit_ts")))
    if rtype == 1:
        infos = [infos[0]]
    elif rtype == 2:
        infos = [infos[1]]
    return ok(rank_infos=infos), False


def _self_rank_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    menu_act = _menu_var(aid)
    if not menu_act:
        return ok(code=E_MENU_ERR), False
    m = cur["menu"]
    infos = _rank_for(menu_act, _int(m.get("integral")), _int(m.get("alliance_integral")),
                      _int(m.get("alliance_id")), _uid(st.data), _int(m.get("last_submit_ts")))
    p, al = infos
    return ok(person_rank=p["self_rank"], person_rank_data=p["self_rank_data"],
              alliance_rank=al["self_rank"], alliance_rank_data=al["self_rank_data"]), False


def _bind_alliance_fn(st, cur, now, req, pushes, act_ctx=None):
    aid = _int(req.get("id"))
    if not _menu_var(aid):
        return ok(code=E_MENU_ERR), False
    m = cur["menu"]
    if _int(m.get("alliance_id")) <= 0:
        return ok(code=E_NO_ALLIANCE_ID), False
    return ok(alliance_name=str(m.get("alliance_name") or ""),
              abbr=str(m.get("alliance_abbr") or "")), False


# ---------------------------------------------------------------------------
# registrations / legacy delegation
# ---------------------------------------------------------------------------

_COOK_FNS = {
    "req_thanksgiving_cooking_tiro": _tiro_fn,
    "req_thanksgiving_cooking_adept": _adept_fn,
    "req_thanksgiving_cooking_submit_exchange": _submit_exchange_fn,
    "req_thanksgiving_cooking_cancel_exchange": _cancel_exchange_fn,
    "req_thanksgiving_cooking_exchange": _exchange_fn,
    "req_thanksgiving_cooking_get_exchange": _get_exchange_fn,
    "req_thanksgiving_cooking_exchange_lst": _exchange_lst_fn,
    "req_thanksgiving_cooking_watch_exchange_lst_nums": _empty_fn,
    "req_thanksgiving_cooking_watch_exchange_lst_nums_rsp": _empty_fn,
    "req_thanksgiving_cooking_apply_food": _apply_food_fn,
    "req_thanksgiving_cooking_cancel_apply": _cancel_apply_fn,
    "req_thanksgiving_cooking_give_food": _give_food_fn,
    "req_thanksgiving_cooking_get_apply_food": _get_apply_food_fn,
    "req_thanksgiving_cooking_apply_food_lst": _apply_lst_fn,
    "req_thanksgiving_cooking_watch_apply_lst_nums": _empty_fn,
    "req_thanksgiving_cooking_watch_apply_lst_nums_rsp": _empty_fn,
}
_MENU_FNS = {
    "req_thanksgiving_menu_submit_dishes": _submit_dishes_fn,
    "req_thanksgiving_menu_rank": _rank_fn,
    "req_thanksgiving_menu_self_rank": _self_rank_fn,
    "req_thanksgiving_menu_get_bind_alliance_info": _bind_alliance_fn,
    "req_thanksgiving_menu_take_daily_chest": _take_daily_chest_fn,
    "req_thanksgiving_menu_take_preview_reward": _take_preview_reward_fn,
}


def _legacy(name: str, srv, conn, req):
    fn = _PREV.get(name)
    if fn is not None:
        return fn(srv, conn, req)
    return ok(code=E_COND)


def _mk_handler(name: str, runner):
    fn = (_COOK_FNS if runner == "cook" else _MENU_FNS).get(name)
    if name in CHEAT_REQ_NAMES:
        def _h(srv, conn, req):
            if _natural(srv.state.data):
                return ok(code=E_COND)
            return _legacy(name, srv, conn, req)
    else:
        def _h(srv, conn, req):
            if not _natural(srv.state.data):
                return _legacy(name, srv, conn, req)
            return _run_cook(srv, conn, req, fn) if runner == "cook" else _run_menu(srv, conn, req, fn)
    _h.__name__ = "h_" + name[len("req_"):]
    return _h


for _n in COOK_REQ_NAMES:
    features.HANDLERS[_n] = _mk_handler(_n, "cook")
    features.GENERIC.discard(_n)
for _n in MENU_REQ_NAMES:
    features.HANDLERS[_n] = _mk_handler(_n, "menu")
    features.GENERIC.discard(_n)
for _n in CHEAT_REQ_NAMES:
    features.HANDLERS[_n] = _mk_handler(_n, "cheat")
    features.GENERIC.discard(_n)


# ---------------------------------------------------------------------------
# req_use_item hook: opening Harvest Festival bags
# ---------------------------------------------------------------------------

def _install_use_item_hook():
    prev = features.HANDLERS.get("req_use_item")
    bags = {620132, 620169, 620215, 620259}

    def h_use_item_feast(srv, conn, req):
        data = srv.state.data
        iid = _int((req or {}).get("id"))
        if _natural(data) and iid in bags:
            return _open_bag(srv, conn, req)
        if prev is not None:
            return prev(srv, conn, req)
        return ok(result=[])

    # keep the guard-chain markers of the wrapped handlers visible to callers
    for _attr in ("_icebound_guard", "_red_packet_guard", "_souvenir_guard", "_duck_market_guard"):
        if getattr(prev, _attr, False):
            setattr(h_use_item_feast, _attr, True)
    h_use_item_feast._feast_prep_bag_hook = True
    features.HANDLERS["req_use_item"] = h_use_item_feast
    features.GENERIC.discard("req_use_item")


_install_use_item_hook()
