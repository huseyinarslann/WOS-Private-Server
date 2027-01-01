"""Thanksgiving Feast / Alliance Feast (activity_type 2908, activities 2908001..2908004).

Config: tools/thanksgiving_feast_config.json (gen_thanksgiving_feast_config.py).

Client evidence: ThanksgivingCtrl / ThanksgivingRead / ThanksgivingHelper,
WorldAllianceFeastPopupView / WorldAllianceTablePopupView, MapAllianceFeastData,
MapDinnerTableData, ThanksgivingFeast_ActivityData, WorldMapAllianceFeastItem,
WorldMapAllianceTableItem, MapBanquetMarchData, MailHelper; configs:
activity_prefab 2908001..2908004 (type 2908), thanksgiving_feast_config
(sustain_time 3600), thanksgiving_feast (board_march_limit 6),
thanksgiving_feast_build (4 activities x 3 venues; index 1 Banquet Pavilion
rank 4-10, 2 Celebration Square rank 2-3, 3 Feastmaster's Hall rank 1;
alliance_build_id 9..14/20..25, alliance_building_conf limit_group 5
map_obj 42/43/44 unlock_condition [72, activity_id, rank_lo, rank_hi]),
thanksgiving_feast_gift (16 groups of 4 gifts, condition [23 OpenServerDay
| 24 BattleFieldDay, lo, hi] / default), thanksgiving_feast_gift_board
(72 gifts: payment_id, purchase_num, board [board_id, count], gift_reward_c),
thanksgiving_feast_board (36 boards: board_quality, drop_conf_id
800937..800940, luck_reward, name), thanksgiving_feast_system_board (37
rounds, send_time 1..3600 s after feast start, per build pairs
[board_id, count]), drop_conf 800937..800940 (weighted rates), mail_conf +
mail_content_2000000/4000000 (type 20 subType 111/112/144/145 & 130/131/
132/137; type 40 subType 32 seat reward, 33 snack reward), err
11931..11938, protocols 15701..15707 + notify 15711..15716,
req_world_search_table 5635, req_world_march 5701 (type 1001 to_a_banquet,
map_dinner_table 45).

Mechanics (natural accounts; legacy delegates to the previous handlers):
  * Schedule (estimated): 28-day cycle anchored to account opening UTC
    midnight, offset 25 d (cycle day 26 00:00 UTC); stage_ts = [day 26 00:00
    preview, day 27 00:00 open, day 28 00:00 display/doing, day 28 06:00
    end]; variant = cycle_index % 4 -> activity 2908001..2908004 paired with
    the same-index Harvest Festival menu (feast_prep 2906001..2906004).
  * Eligibility: the alliance's settled Harvest Festival menu run
    (feast_prep current, menu_id, alliance_id, alliance_integral > 0) ->
    single real alliance leaderboard rank 1 -> top 10 -> eligible, venue tier
    3 (Feastmaster's Hall). Otherwise rank -1 / not eligible (11932 on
    open/reserve).
  * Feast building: placed on the world map through the existing
    req_alliance_building_add (limit_group 5 event building; precheck in
    this module: activity Building stage, eligible rank in the build's
    ranking range, no other feast building for this activity), removed with
    req_alliance_building_remove only before the feast is opened/reserved or
    after it finished; auto-removed when the activity ends.
  * req_thanksgiving_feast_open {id}: begin the feast immediately (now).
  * req_thanksgiving_feast_reserve {id, time}: reserve/change a time inside
    the Building stage (time <= stage_ts[3]-1). Unreserved feasts auto-start
    at 23:59:00 = stage_ts[3]-60. Feasts last sustain_time 3600 s.
  * System rounds: at feast_start_ts + send_time the system serves tables
    from thanksgiving_feast_system_board for the venue build (uid 0, meal_id
    = board id, over_time = feast end). Extra Course tables come from gift
    purchases (apply_gift_purchase internal payment callback; no payment
    provider exists in natural play) -> notify_thanksgiving_feast_add_table,
    over_time = now + 24 h, listed in alliance.tables / req_tables.
  * Dining: req_world_march type 1001 (to_a_banquet) to a table coordinate
    (features_live.world_march_create branches to banquet_march()); on
    arrival the player is marked satiated on the table, a weighted drop
    from the board's drop_conf_id is rolled and mailed with the type-40
    subType-32 "Dining Gift" mail (40032), a dining record is stored and
    unread_record is set; the march then returns home.
  * req_world_search_table: nearest available table for the player.
  * req_thanksgiving_feast_list / tables / table_satiated_info /
    player_records / self_rank as in the client log & rank views.

World map objects: make_world_map_objs() calls map_objects() which returns
the map_alliance_feast object (type 42/43/44) while the feast building exists
and every unexpired map_dinner_table (type 45). Table expiry relies on
over_time + map refresh (client has no map_dinner_table delete keys).
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

import event_force
import features
from features import ok, push

STATE_KEY = "thanksgiving_feast"
ACT_TYPE = 2908
ACT_IDS = (2908001, 2908002, 2908003, 2908004)
MENU_IDS = (2906001, 2906002, 2906003, 2906004)
D = 86400

E_NOT_OPEN = 11931
E_RANK = 11932
E_ALREADY_OPEN = 11933
E_GIFT = 11934
E_NOT_IN_UIDS = 11935
E_TABLE = 11936
E_CONF = 11937
E_SOLD_OUT = 11938
E_COND = 3503

REQ_NAMES = (
    "req_thanksgiving_feast_open", "req_thanksgiving_feast_reserve", "req_thanksgiving_feast_list",
    "req_thanksgiving_feast_tables", "req_thanksgiving_feast_table_satiated_info",
    "req_thanksgiving_feast_player_records", "req_thanksgiving_feast_self_rank",
    "req_world_search_table",
)
_PREV = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG: dict | None = None
_RNG = random.Random()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def config() -> dict:
    global _CFG
    if _CFG is None:
        try:
            p = Path(__file__).resolve().parent / "thanksgiving_feast_config.json"
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[thanksgiving_feast] config load failed: %r" % (e,), flush=True)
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


def _uid() -> int:
    return int(features.MOCK_UID)


def _anchor(data: dict, now: int) -> int:
    created = _int(data.get("created"), now)
    return created - (created % D)


def _server_day(data: dict, now: int) -> int:
    return max(1, (int(now) - _anchor(data, now)) // D + 1)


def _alliance(data: dict) -> dict | None:
    a = data.get("alliance")
    if isinstance(a, dict) and _int(a.get("aid")) > 0:
        return a
    return None


def _member_rank(data: dict) -> int:
    a = _alliance(data)
    if not a:
        return 0
    uid = _uid()
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) == uid:
            return _int(m.get("rank"))
    if _int(a.get("leader")) == uid:
        return 5
    return 0


def _can_manage(data: dict) -> bool:
    """Alliance leaders / R4+ officers (permission thanksgiving_feast /
    dismantle_alliance_build)."""
    return _member_rank(data) >= 4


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


def _pairs_kv(pairs) -> list[dict]:
    """Flat [[k, v], ...] / dict -> [{k, v}, ...] for *pair_int_int() maps."""
    out = []
    if isinstance(pairs, dict):
        for k, v in pairs.items():
            out.append({"k": _int(k), "v": _int(v)})
        return out
    for p in pairs or []:
        out.append({"k": _int(p[0]), "v": _int(p[1])})
    return out


def _fmt_utc(ts: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(ts)))


def _render(text: str, subs: dict) -> str:
    s = str(text or "")
    for k, v in (subs or {}).items():
        s = s.replace("%{" + str(k) + "}", str(v))
    return s


def _board(board_id: int) -> dict:
    return (config().get("boards") or {}).get(str(_int(board_id))) or {}


def _build_row(activity_id: int, tier: int) -> dict:
    for b in (config().get("builds") or {}).values():
        if _int(b.get("activity_id")) == _int(activity_id) and _int(b.get("tier")) == _int(tier):
            return b
    return {}


def _build_by_bid(bid: int) -> dict:
    return (config().get("builds") or {}).get(str(_int(bid))) or {}


def _activity(aid: int) -> dict:
    return (config().get("activities") or {}).get(str(_int(aid))) or {}


def _sustain() -> int:
    return _int((config().get("config") or {}).get("sustain_time"), 3600)


def _march_limit() -> int:
    return _int((config().get("config") or {}).get("board_march_limit"), 6)


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------

def schedule(data: dict, now: int | None = None) -> dict:
    """Estimated 28-day cycle, offset 25 days (cycle day 26 00:00 UTC)."""
    now = _now() if now is None else int(now)
    empty = {
        "active": False, "start_ts": 0, "end_ts": 0, "stage_ts": [],
        "cycle_index": 0, "cycle_start": 0, "serial_no": 0, "variant": 0,
        "activity_id": 0, "menu_id": 0, "anchor": 0,
    }
    if not _natural(data):
        return empty
    sc = config().get("schedule") or {}
    cyc = max(1, _int(sc.get("cycle_days"), 28)) * D
    off = max(0, _int(sc.get("offset_days"), 25)) * D
    offs = [int(x) for x in (sc.get("stage_offsets") or [0, 86400, 172800, 194400])]
    if len(offs) != 4:
        offs = [0, 86400, 172800, 194400]
    if event_force.enabled(data):
        start, end, b = event_force.times(data, now)
        return {
            "active": True, "start_ts": start, "end_ts": end,
            "stage_ts": [start, start, end, end], "cycle_index": 0,
            "cycle_start": b, "serial_no": 1, "variant": 0,
            "activity_id": ACT_IDS[0], "menu_id": MENU_IDS[0], "anchor": b,
        }
    anchor = _anchor(data, now)
    if now < anchor:
        return empty
    idx = (now - anchor) // cyc
    cycle_start = anchor + idx * cyc
    base = cycle_start + off
    stage_ts = [base + o for o in offs]
    if not (stage_ts[0] <= now < stage_ts[3]):
        return empty
    variant = idx % 4
    return {
        "active": True, "start_ts": stage_ts[0], "end_ts": stage_ts[3],
        "stage_ts": stage_ts, "cycle_index": idx, "cycle_start": cycle_start,
        "serial_no": idx + 1, "variant": variant,
        "activity_id": ACT_IDS[variant], "menu_id": MENU_IDS[variant],
        "anchor": anchor,
    }


def stage_of(sch: dict, now: int) -> int:
    """1 = preview (prediction), 2 = open (building / reservation),
    3 = display (doing), 4 = finished/outside."""
    ts = sch.get("stage_ts") or []
    if not sch.get("active") or len(ts) < 4:
        return 4
    if ts[0] <= now < ts[1]:
        return 1
    if ts[1] <= now < ts[2]:
        return 2
    if ts[2] <= now < ts[3]:
        return 3
    return 4


# ---------------------------------------------------------------------------
# eligibility (Harvest Festival menu settlement in feast_prep)
# ---------------------------------------------------------------------------

def _menu_info(data: dict, menu_id: int) -> dict | None:
    fp = data.get("feast_prep")
    if not isinstance(fp, dict):
        return None
    cur = fp.get("current")
    if isinstance(cur, dict) and _int(cur.get("menu_id")) == _int(menu_id) and cur.get("settled"):
        m = cur.get("menu") or {}
        return {
            "menu_id": _int(menu_id), "settled": True,
            "alliance_id": _int(m.get("alliance_id")),
            "alliance_integral": _int(m.get("alliance_integral")),
            "alliance_name": str(m.get("alliance_name") or ""),
            "alliance_abbr": str(m.get("alliance_abbr") or ""),
        }
    return None


def _tier_for_rank(activity_id: int, rank: int) -> int:
    for b in (config().get("builds") or {}).values():
        if _int(b.get("activity_id")) != _int(activity_id):
            continue
        lo, hi = (b.get("ranking") or [0, 0])[0], (b.get("ranking") or [0, 0])[-1]
        if _int(lo) <= _int(rank) <= _int(hi):
            return _int(b.get("tier"))
    return 0


def _elig(data: dict, sch: dict, now: int) -> dict:
    """Eligibility of the current player's alliance for the active feast."""
    out = {"eligible": False, "rank": -1, "tier": 0, "aid": 0, "name": "", "abbr": "",
           "alliance_integral": 0, "menu_id": _int(sch.get("menu_id"))}
    a = _alliance(data)
    if not a or not sch.get("active"):
        return out
    mi = _menu_info(data, _int(sch.get("menu_id")))
    if not mi or mi["alliance_integral"] <= 0 or mi["alliance_id"] <= 0:
        return out
    if _int(a.get("aid")) != mi["alliance_id"]:
        return out
    # single real alliance on the private server: the qualified alliance is
    # rank 1 of the (one-entry) alliance leaderboard
    rank = 1
    tier = _tier_for_rank(_int(sch.get("activity_id")), rank)
    out.update({
        "eligible": tier > 0, "rank": rank, "tier": tier,
        "aid": _int(a.get("aid")), "name": str(a.get("name") or mi["alliance_name"]),
        "abbr": str(a.get("abbr") or mi["alliance_abbr"]),
        "alliance_integral": mi["alliance_integral"], "menu_id": mi["menu_id"],
    })
    return out


def _gift_group_idx(activity_id: int, server_day: int) -> int:
    groups = config().get("gift_groups") or []
    for g in groups:
        if _int(g.get("activity_id")) != _int(activity_id):
            continue
        cond = g.get("condition") or []
        if len(cond) < 3:
            continue
        ctype, lo, hi = _int(cond[0]), _int(cond[1]), _int(cond[2])
        if ctype in (23, 24) and lo <= server_day <= hi:
            return _int(g.get("idx"), 0)
    return 0


def _gift_group(idx: int) -> dict:
    for g in config().get("gift_groups") or []:
        if _int(g.get("idx")) == _int(idx):
            return g
    return {}


# ---------------------------------------------------------------------------
# mail helpers
# ---------------------------------------------------------------------------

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


def _append_mail_locked(data: dict, now: int, template_id: int, first_type: int,
                        sub_type: int, title: str, content: str,
                        rewards: list[dict] | None = None, life: int = 0) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"] if isinstance(m, dict)), default=0)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": int(first_type), "second_type": int(sub_type),
        "title": str(title), "content": str(content), "ts": int(now),
        "read": False, "collected": False,
        "rewards": [{"id": _int(r["id"]), "count": _int(r["count"])} for r in (rewards or [])
                    if _int(r.get("count")) > 0],
        "deadline": int(now) + max(0, _int(life)), "mail_template_id": int(template_id),
    }
    mb["mails"].append(mail)
    return mail


def _send_mail(st, now: int, sub: str, subs: dict, rewards: list[dict] | None,
               pushes: list) -> dict | None:
    mc = (config().get("mails") or {}).get(str(sub))
    if not mc:
        return None
    title = _render(mc.get("title_en"), subs)
    body = _render(mc.get("text_en"), subs)
    life = _int(mc.get("life"), 0)
    if life <= 0 and _int(mc.get("first_type")) == 40:
        life = 2592000  # estimated 30d for player mails without mail_conf life
    m = _append_mail_locked(st.data, now, _int(mc.get("template_id")),
                            _int(mc.get("first_type"), 10), _int(mc.get("sub_type")),
                            title, body, rewards, life)
    pushes.append(("notify_new_mail_syn", {"mail_cover_info": _mail_cover(m)}))
    return m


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
    cur.setdefault("gift_group_idx", 0)
    cur.setdefault("buy_count", {})
    f = cur.setdefault("feast", {})
    f.setdefault("tier", 0)
    f.setdefault("can_join", False)
    f.setdefault("building", None)
    f.setdefault("opened", False)
    f.setdefault("reserve_ts", 0)
    f.setdefault("feast_start_ts", 0)
    f.setdefault("feast_finish", False)
    f.setdefault("round", 0)
    f.setdefault("next_table_id", 900001)
    f.setdefault("tables", [])
    f.setdefault("extra_tables", [])
    f.setdefault("records", [])
    f.setdefault("unread_record", False)
    f.setdefault("tink", False)


def _new_state(st, sch: dict, now: int) -> dict:
    aid_act = _int(sch["activity_id"])
    return {
        "id": aid_act, "activity_type": ACT_TYPE, "variant": _int(sch["variant"]),
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "serial_no": _int(sch["serial_no"]), "start_ts": _int(sch["stage_ts"][0]),
        "end_ts": _int(sch["stage_ts"][3]), "stage_ts": list(sch["stage_ts"]),
        "day_key": int(now) // D, "created_ts": int(now), "updated_ts": int(now),
        "archived": False, "archive_reason": "",
        "gift_group_idx": _gift_group_idx(aid_act, _server_day(st.data, now)),
        "buy_count": {},
        "feast": {
            "tier": 0, "can_join": False, "building": None,
            "opened": False, "reserve_ts": 0, "feast_start_ts": 0, "feast_finish": False,
            "round": 0, "next_table_id": 900001,
            "tables": [], "extra_tables": [], "records": [], "unread_record": False,
            "tink": False,
        },
    }


def _view_state(data: dict, sch: dict, now: int) -> dict:
    aid_act = _int(sch["activity_id"])
    gidx = _gift_group_idx(aid_act, _server_day(data, now))
    return {
        "id": aid_act, "activity_type": ACT_TYPE, "variant": _int(sch["variant"]),
        "cycle_index": _int(sch["cycle_index"]), "cycle_start": _int(sch["cycle_start"]),
        "serial_no": _int(sch["serial_no"]), "start_ts": _int(sch["stage_ts"][0]),
        "end_ts": _int(sch["stage_ts"][3]), "stage_ts": list(sch["stage_ts"]),
        "gift_group_idx": gidx, "buy_count": {},
        "feast": {"tier": 0, "can_join": False, "building": None, "opened": False,
                  "reserve_ts": 0, "feast_start_ts": 0, "feast_finish": False,
                  "round": 0, "tables": [], "extra_tables": [], "records": [],
                  "unread_record": False, "tink": False},
    }


def _activity_payload(cur: dict) -> dict:
    return {
        "id": _int(cur.get("id")),
        "stage_ts": [_int(x) for x in (cur.get("stage_ts") or [])],
        "serial_no": _int(cur.get("serial_no")),
        "buy_count": _pairs_kv(cur.get("buy_count") or {}),
        "gift_group_idx": _int(cur.get("gift_group_idx")),
        "unread_record": bool((cur.get("feast") or {}).get("unread_record")),
    }


def _alliance_diff(cur: dict, data: dict, sch: dict, now: int, fields=None) -> dict:
    f = cur.get("feast") or {}
    elig = _elig(data, sch, now)
    snap: dict = {}
    if elig["eligible"]:
        snap["id"] = _int(elig["tier"])
    snap["can_join"] = bool(elig["eligible"])
    t = _int(f.get("feast_start_ts")) or _int(f.get("reserve_ts"))
    snap["time"] = t
    b = f.get("building")
    if isinstance(b, dict) and b:
        snap["point"] = {"x": _int(b.get("x")), "y": _int(b.get("y"))}
    snap["tables"] = [{"uid": _int(t2.get("uid")), "table_id": _int(t2.get("table_id")),
                       "meal_id": _int(t2.get("meal_id"))}
                      for t2 in (f.get("extra_tables") or [])]
    if fields is not None:
        snap = {k: v for k, v in snap.items() if k in fields}
    return {"id": _int(cur.get("id")), "alliance": snap, "del": {}}


# ---------------------------------------------------------------------------
# world map objects
# ---------------------------------------------------------------------------

def _table_obj_dict(cur: dict, t: dict, now: int, kid: int) -> dict:
    f = cur.get("feast") or {}
    uid = _uid()
    pname, abbr, aname = "", "", ""
    satiated = t.get("satiated") or {}
    inv = [{"uid": uid, "b": True}] if _satiated_entry(t, uid) is None else []
    sat_list = [{"uid": _int(k), "b": True} for k in satiated.keys()]
    p = t.get("pname")
    if p:
        pname = str(p)
    a = t.get("abbr")
    if a:
        abbr = str(a)
    an = t.get("aname")
    if an:
        aname = str(an)
    b = f.get("building") or {}
    parent = {"x": _int(b.get("x")), "y": _int(b.get("y"))}
    payload = {
        "aid": _int(t.get("aid")), "invitation": inv, "satiated": sat_list,
        "over_time": _int(t.get("over_time")), "pname": pname, "abbr": abbr,
        "aname": aname, "parent_point": parent, "cfg_id": _int(t.get("meal_id")),
        "id": _int(t.get("table_id")), "uid": _int(t.get("uid")),
        "gift_id": _int(t.get("gift_id")),
    }
    return {
        "point": {"x": _int(t.get("x")), "y": _int(t.get("y"))},
        "type": 45, "id": _int(t.get("table_id")),
        "map_dinner_table": payload,
    }


def _feast_obj_dict(cur: dict, now: int, kid: int) -> dict:
    f = cur.get("feast") or {}
    b = f.get("building") or {}
    bid = _int(b.get("bid"))
    row = _build_by_bid(bid)
    aid_own = 0
    abbr = ""
    data = None  # noqa: F841
    payload = {
        "aid": _int(f.get("aid")), "id": _int(b.get("id")),
        "build_finish": True, "build_start_ts": _int(b.get("placed_ts")),
        "build_finish_ts": _int(b.get("placed_ts")),
        "hp": 999999.0, "conf_id": bid, "abbr": str(f.get("alliance_abbr") or ""),
        "max_hp": 999999, "occupy_order": 0, "flag": 1, "flag_bg": 1,
        "act_info": {"feast_start_ts": _int(f.get("feast_start_ts")) or None,
                     "reserve_ts": _int(f.get("reserve_ts")) or None},
        "round": _int(f.get("round")), "feast_finish": bool(f.get("feast_finish")),
        "table_gift_id": 0, "table_host_name": "",
    }
    if not f.get("reserve_ts"):
        payload["act_info"].pop("reserve_ts", None)
    if not f.get("feast_start_ts"):
        payload["act_info"].pop("feast_start_ts", None)
    return {
        "point": {"x": _int(b.get("x")), "y": _int(b.get("y"))},
        "type": _int(row.get("map_obj"), 44), "id": _int(b.get("id")),
        "map_alliance_feast": payload,
    }


def map_objects(state, now: int | None = None, kid: int = 1) -> list[dict]:
    """World map objects for the active feast (called by make_world_map_objs)."""
    now = _now() if now is None else int(now)
    data = state.data
    if not _natural(data):
        return []
    cur = _current(data)
    if cur is None:
        return []
    f = cur.get("feast") or {}
    out: list[dict] = []
    if isinstance(f.get("building"), dict) and f["building"]:
        out.append(_feast_obj_dict(cur, now, kid))
    for t in f.get("tables") or []:
        if _int(t.get("over_time")) > now:
            out.append(_table_obj_dict(cur, t, now, kid))
    return out


# ---------------------------------------------------------------------------
# feast operations
# ---------------------------------------------------------------------------

def _venue_name(activity_id: int, tier: int) -> str:
    row = _build_row(activity_id, tier)
    return str(row.get("name_en") or "")


def _make_table(cur: dict, meal_id: int, uid: int, gift_id: int, now: int,
                over_time: int, pname: str = "", abbr: str = "", aname: str = "") -> dict:
    f = cur["feast"]
    tid = _int(f.get("next_table_id"), 900001)
    f["next_table_id"] = tid + 1
    b = f.get("building") or {}
    n = len(f.get("tables") or [])
    # deterministic ring positions around the feast building
    offs = [(2, 0), (-2, 0), (0, 2), (0, -2), (2, 2), (-2, -2), (2, -2), (-2, 2),
            (3, 1), (-3, -1), (1, 3), (-1, -3)]
    dx, dy = offs[n % len(offs)]
    ring = 1 + n // (len(offs) * 2)
    x = max(1, min(1023, _int(b.get("x"), 512) + dx * ring))
    y = max(1, min(1023, _int(b.get("y"), 512) + dy * ring))
    # avoid stacking exactly on the same cell as an existing table
    used = {(_int(t.get("x")), _int(t.get("y"))) for t in f.get("tables") or []}
    tries = 0
    while (x, y) in used and tries < 12:
        tries += 1
        x = max(1, min(1023, x + 1 + (tries % 3)))
        y = max(1, min(1023, y + (tries // 3)))
    t = {
        "table_id": tid, "meal_id": _int(meal_id), "uid": _int(uid), "gift_id": _int(gift_id),
        "aid": _int((_alliance_for_state(cur))), "x": x, "y": y,
        "created_ts": int(now), "over_time": int(over_time),
        "satiated": {}, "pname": str(pname), "abbr": str(abbr), "aname": str(aname),
    }
    f.setdefault("tables", []).append(t)
    return t


def _alliance_for_state(cur: dict) -> int:
    return _int(cur.get("_aid_hint")) or _int((cur.get("feast") or {}).get("aid"))


def _satiated_entry(table: dict, uid: int):
    sat = table.get("satiated") or {}
    if str(uid) in sat:
        return sat[str(uid)]
    if uid in sat:
        return sat[uid]
    return None


def _table_available_for(cur: dict, now: int, uid: int) -> list[dict]:
    out = []
    for t in (cur.get("feast") or {}).get("tables") or []:
        if _int(t.get("over_time")) <= now:
            continue
        if _satiated_entry(t, uid) is not None:
            continue
        out.append(t)
    return out


def _world_obj_push(cur: dict, now: int, table: dict | None = None,
                    feast: bool = False) -> tuple[str, dict]:
    kid = 1
    try:
        import live_state
        kid = live_state.WORLD_KID
    except Exception:  # noqa: BLE001
        pass
    if feast:
        obj = _feast_obj_dict(cur, now, kid)
    else:
        obj = _table_obj_dict(cur, table, now, kid)
    return ("notify_world_mapobj_update", {
        "point": obj["point"], "change": obj, "kid": kid,
        "type": _int(obj.get("type")), "lod": 0})


def _start_feast(st, cur: dict, data: dict, sch: dict, now: int, start_ts: int,
                 auto: bool, pushes: list) -> None:
    _day_fields(cur)
    f = cur["feast"]
    f["opened"] = True
    f["reserve_ts"] = 0
    f["feast_start_ts"] = int(start_ts)
    f["feast_finish"] = False
    pushes.append(("notify_thanksgiving_feast_alliance",
                   _alliance_diff(cur, data, sch, now, fields=("id", "can_join", "time"))))
    if f.get("building"):
        pushes.append(_world_obj_push(cur, now, feast=True))
    variant = _int(cur.get("variant"))
    children = _int(cur.get("id")) == 2908002
    if auto:
        sub = "137" if children else "145"
    else:
        sub = "130" if children else "111"
    subs = {
        "banquet": _venue_name(_int(cur.get("id")), _int(f.get("tier"))),
        "name": str(data.get("nickname") or ""),
        "player": str(data.get("nickname") or ""),
    }
    _send_mail(st, now, sub, subs, None, pushes)
    st.audit("thanksgiving_feast_begin", category="event", detail={
        "activity_id": _int(cur.get("id")), "tier": _int(f.get("tier")),
        "start_ts": int(start_ts), "auto": bool(auto), "round": _int(f.get("round"))})


def _archive_locked(st, root: dict, cur: dict, now: int, pushes: list) -> None:
    _day_fields(cur)
    f = cur["feast"]
    # remove the feast building from the alliance when the activity ends
    b = f.get("building")
    a = _alliance(st.data)
    if isinstance(b, dict) and b and a is not None:
        bs = a.get("buildings")
        if isinstance(bs, list):
            for i, x in enumerate(bs):
                if isinstance(x, dict) and _int(x.get("id")) == _int(b.get("id")):
                    bs.pop(i)
                    break
        try:
            import alliance_buildings as _ab
            pushes.append(("notify_alliance_building_remove", {
                "id": _int(b.get("id")), "redtip": 0, "flag_num": _ab.flag_count(a)}))
        except Exception:  # noqa: BLE001
            pass
    cur["archived"] = True
    cur["archive_reason"] = "ended"
    cur["archived_ts"] = int(now)
    root.setdefault("history", []).append({
        "id": _int(cur.get("id")), "serial_no": _int(cur.get("serial_no")),
        "cycle_index": _int(cur.get("cycle_index")), "tier": _int(f.get("tier")),
        "opened": bool(f.get("opened")), "feast_start_ts": _int(f.get("feast_start_ts")),
        "round": _int(f.get("round")), "feast_finish": bool(f.get("feast_finish")),
        "buy_count": {str(k): _int(v) for k, v in (cur.get("buy_count") or {}).items()},
        "extra_tables": len(f.get("extra_tables") or []),
        "records": len(f.get("records") or []),
        "reason": "ended", "archived_ts": int(now),
    })
    del root["history"][:-12]
    root["current"] = None
    st.audit("thanksgiving_feast_end", category="event", detail={
        "activity_id": _int(cur.get("id")), "serial_no": _int(cur.get("serial_no")),
        "tier": _int(f.get("tier")), "opened": bool(f.get("opened")),
        "feast_finish": bool(f.get("feast_finish")), "records": len(f.get("records") or [])})


def _maintain_locked(st, sch: dict, now: int, pushes: list) -> tuple[dict | None, bool]:
    data = st.data
    root = _root(data)
    cur = _current(data)
    changed = False
    if cur is not None:
        _day_fields(cur)
        if now >= _int(cur.get("end_ts")):
            _archive_locked(st, root, cur, now, pushes)
            cur = None
            changed = True
    if cur is None and sch["active"]:
        root = _root(data, create=True)
        cur = _new_state(st, sch, now)
        root["current"] = cur
        changed = True
        st.audit("thanksgiving_feast_start", category="event", detail={
            "activity_id": _int(cur["id"]), "variant": _int(cur["variant"]),
            "serial_no": _int(cur["serial_no"]), "stage_ts": list(cur["stage_ts"]),
            "gift_group_idx": _int(cur["gift_group_idx"]),
            "server_day": _server_day(data, now)})
        pushes.append(("notify_thanksgiving_feast_init", {"activity": _activity_payload(cur)}))
        pushes.append(("notify_thanksgiving_feast_alliance", _alliance_diff(cur, data, sch, now)))
    if cur is not None and not cur.get("archived"):
        _day_fields(cur)
        f = cur["feast"]
        elig = _elig(data, sch, now)
        can_join = bool(elig["eligible"])
        if can_join != bool(f.get("can_join")):
            f["can_join"] = can_join
            changed = True
            pushes.append(("notify_thanksgiving_feast_alliance",
                           _alliance_diff(cur, data, sch, now, fields=("id", "can_join"))))
        stage = stage_of(sch, now)
        # auto-start a reserved or default (23:59:00) feast
        if not f.get("opened") and stage in (2, 3):
            b = f.get("building")
            if isinstance(b, dict) and b and elig["eligible"] and \
                    _int(f.get("tier")) == _int(elig["tier"]):
                auto_before = _int((config().get("schedule") or {}).get("auto_start_before_stage3_sec"), 60)
                auto_ts = _int(sch["stage_ts"][2]) - auto_before
                reserve = _int(f.get("reserve_ts"))
                if reserve > 0 and now >= reserve:
                    _start_feast(st, cur, data, sch, now, reserve, True, pushes)
                    changed = True
                elif reserve <= 0 and now >= auto_ts:
                    _start_feast(st, cur, data, sch, now, auto_ts, True, pushes)
                    changed = True
        if f.get("opened") and not f.get("feast_finish"):
            start = _int(f.get("feast_start_ts"))
            sustain = _sustain()
            rows = config().get("system_board") or []
            bid = _int((f.get("building") or {}).get("bid"))
            while _int(f.get("round")) < len(rows) and \
                    now >= start + _int(rows[_int(f.get("round"))].get("send_time")):
                row = rows[_int(f.get("round"))]
                f["round"] = _int(f.get("round")) + 1
                changed = True
                pairs = (row.get("builds") or {}).get(str(bid)) or []
                for board_id, cnt in pairs:
                    for _ in range(max(0, _int(cnt))):
                        t = _make_table(cur, _int(board_id), 0, 0, now, start + sustain,
                                        abbr=str(f.get("alliance_abbr") or ""),
                                        aname=str(f.get("alliance_name") or ""))
                        t["aid"] = _int(f.get("aid"))
                        pushes.append(_world_obj_push(cur, now, table=t))
                st.audit("thanksgiving_feast_round", category="event", detail={
                    "activity_id": _int(cur.get("id")), "round": _int(f.get("round")),
                    "send_time": _int(row.get("send_time")),
                    "tables": _int(sum(_int(c) for _b, c in pairs))})
            if now >= start + sustain:
                f["feast_finish"] = True
                changed = True
                pushes.append(_world_obj_push(cur, now, feast=True))
                st.audit("thanksgiving_feast_finish", category="event", detail={
                    "activity_id": _int(cur.get("id")), "start_ts": start,
                    "round": _int(f.get("round")), "tables": len(f.get("tables") or [])})
        avail = bool(elig["eligible"] and f.get("opened") and not f.get("feast_finish")
                     and _table_available_for(cur, now, _uid()))
        if bool(f.get("tink")) != avail:
            f["tink"] = avail
            changed = True
            pushes.append(("notify_thanksgiving_table_tink", {"tink": avail}))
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
    """Read-only login init: notify_thanksgiving_feast_init during the active
    window (+ notify_thanksgiving_feast_alliance when the state exists)."""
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
    out = [("notify_thanksgiving_feast_init", {"activity": _activity_payload(view)})]
    if cur is not None:
        out.append(("notify_thanksgiving_feast_alliance", _alliance_diff(cur, data, sch, now)))
    return out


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
# alloy building integration (req_alliance_building_add/remove)
# ---------------------------------------------------------------------------

def building_precheck(st, row: dict, now: int) -> dict | None:
    """None = allowed; otherwise {"code", "reason"} (called under st.lock)."""
    data = st.data
    if not _natural(data):
        return {"code": E_COND, "reason": "type_not_match"}
    bid = _int(row.get("building_id"))
    brow = _build_by_bid(bid)
    if not brow:
        return {"code": E_COND, "reason": "type_not_match"}
    sch = schedule(data, now)
    if not sch["active"] or _int(brow.get("activity_id")) != _int(sch["activity_id"]):
        return {"code": E_COND, "reason": "feast_not_active"}
    if stage_of(sch, now) not in (2, 3):
        return {"code": E_COND, "reason": "feast_not_in_building_stage"}
    if not _can_manage(data):
        return {"code": E_COND, "reason": "permission"}
    elig = _elig(data, sch, now)
    if not elig["eligible"]:
        return {"code": E_RANK, "reason": "alliance_rank_not_reach"}
    if _int(elig["tier"]) != _int(brow.get("tier")):
        return {"code": E_RANK, "reason": "venue_tier_not_reach"}
    a = _alliance(data)
    if a is not None:
        for b in a.get("buildings") or []:
            if isinstance(b, dict) and _int(b.get("limit_group")) == 5 and \
                    _int(_build_by_bid(_int(b.get("bid"))).get("activity_id")) == _int(sch["activity_id"]):
                return {"code": E_RANK, "reason": "feast_building_exists"}
    cur = _current(data)
    if cur is not None:
        _day_fields(cur)
        f = cur["feast"]
        if f.get("opened") or _int(f.get("reserve_ts")) > 0:
            return {"code": E_ALREADY_OPEN, "reason": "feast_already_open"}
        if isinstance(f.get("building"), dict) and f["building"]:
            return {"code": E_RANK, "reason": "feast_building_exists"}
    return None


def on_building_placed(st, b: dict, now: int) -> list:
    """Bind the placed feast building to the current feast state (under lock)."""
    data = st.data
    brow = _build_by_bid(_int(b.get("bid")))
    if not brow:
        return []
    sch = schedule(data, now)
    cur = _current(data)
    if cur is None:
        return []
    _day_fields(cur)
    f = cur["feast"]
    elig = _elig(data, sch, now)
    a = _alliance(data)
    f["tier"] = _int(brow.get("tier"))
    f["aid"] = _int(a.get("aid")) if a else _int(elig.get("aid"))
    f["alliance_name"] = str(a.get("name") or "") if a else ""
    f["alliance_abbr"] = str(a.get("abbr") or "") if a else ""
    f["building"] = {"id": _int(b.get("id")), "bid": _int(b.get("bid")),
                     "x": _int(b.get("x")), "y": _int(b.get("y")),
                     "map_obj": _int(brow.get("map_obj")),
                     "placed_ts": int(now)}
    pushes = [("notify_thanksgiving_feast_alliance", _alliance_diff(cur, data, sch, now))]
    pushes.append(_world_obj_push(cur, now, feast=True))
    st.audit("thanksgiving_feast_building_set", category="event", detail={
        "activity_id": _int(cur.get("id")), "bid": _int(b.get("bid")),
        "tier": _int(f.get("tier")), "x": _int(b.get("x")), "y": _int(b.get("y")),
        "building_id": _int(b.get("id"))})
    return pushes


def building_precheck_remove(st, b: dict, now: int) -> dict | None:
    if _int(b.get("limit_group")) != 5:
        return None
    cur = _current(st.data)
    if cur is None:
        return None
    f = cur.get("feast") or {}
    if f.get("opened") or _int(f.get("feast_start_ts")) > 0:
        return {"code": E_ALREADY_OPEN, "reason": "feast_already_open"}
    return None


def on_building_removed(st, b: dict, now: int) -> list:
    if _int(b.get("limit_group")) != 5:
        return []
    data = st.data
    sch = schedule(data, now)
    cur = _current(data)
    if cur is None:
        return []
    _day_fields(cur)
    f = cur["feast"]
    if isinstance(f.get("building"), dict) and _int((f["building"] or {}).get("id")) == _int(b.get("id")):
        f["building"] = None
        f["reserve_ts"] = 0
        f["tier"] = 0
        st.audit("thanksgiving_feast_building_removed", category="event", detail={
            "activity_id": _int(cur.get("id")), "bid": _int(b.get("bid"))})
        return [("notify_thanksgiving_feast_alliance",
                 _alliance_diff(cur, data, sch, now, fields=("id", "can_join", "time")))]
    return []


# ---------------------------------------------------------------------------
# request handlers
# ---------------------------------------------------------------------------

def _feast_open(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    f = cur["feast"]
    if not _alliance(data):
        return ok(code=E_COND), False
    elig = _elig(data, sch, now)
    if not elig["eligible"]:
        return ok(code=E_RANK), False
    if stage_of(sch, now) != 2:
        return ok(code=E_NOT_OPEN), False
    if f.get("opened") or _int(f.get("reserve_ts")) > 0 or _int(f.get("feast_start_ts")) > 0:
        return ok(code=E_ALREADY_OPEN), False
    if not _can_manage(data):
        return ok(code=E_COND), False
    b = f.get("building")
    want_bid = _int(_build_row(_int(cur.get("id")), _int(elig["tier"])).get("alliance_build_id"))
    if not isinstance(b, dict) or not b or _int(b.get("bid")) != want_bid:
        return ok(code=E_COND), False
    f["tier"] = _int(elig["tier"])
    _start_feast(st, cur, data, sch, now, now, False, pushes)
    st.audit("thanksgiving_feast_open", category="event", detail={
        "activity_id": _int(cur.get("id")), "tier": _int(f.get("tier")),
        "start_ts": int(now), "building_id": _int(b.get("id"))})
    return ok(), True


def _feast_reserve(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    t = _int(req.get("time"))
    f = cur["feast"]
    if not _alliance(data):
        return ok(code=E_COND), False
    elig = _elig(data, sch, now)
    if not elig["eligible"]:
        return ok(code=E_RANK), False
    if stage_of(sch, now) != 2:
        return ok(code=E_NOT_OPEN), False
    if f.get("opened") or _int(f.get("feast_start_ts")) > 0:
        return ok(code=E_NOT_OPEN), False
    if t <= now or t > _int(sch["stage_ts"][2]) - 1:
        return ok(code=E_NOT_OPEN), False
    if not _can_manage(data):
        return ok(code=E_COND), False
    b = f.get("building")
    want_bid = _int(_build_row(_int(cur.get("id")), _int(elig["tier"])).get("alliance_build_id"))
    if not isinstance(b, dict) or not b or _int(b.get("bid")) != want_bid:
        return ok(code=E_COND), False
    old = _int(f.get("reserve_ts"))
    f["reserve_ts"] = int(t)
    f["tier"] = _int(elig["tier"])
    pushes.append(("notify_thanksgiving_feast_alliance",
                   _alliance_diff(cur, data, sch, now, fields=("id", "can_join", "time"))))
    children = _int(cur.get("id")) == 2908002
    if old > 0:
        sub = "132" if children else "144"
        subs = {"banquet": _venue_name(_int(cur.get("id")), _int(f.get("tier"))),
                "name": str(data.get("nickname") or ""),
                "timetype": "", "old_time": _fmt_utc(old), "time": _fmt_utc(t)}
    else:
        sub = "131" if children else "112"
        subs = {"banquet": _venue_name(_int(cur.get("id")), _int(f.get("tier"))),
                "name": str(data.get("nickname") or ""),
                "timetype": "", "time": _fmt_utc(t)}
    _send_mail(st, now, sub, subs, None, pushes)
    st.audit("thanksgiving_feast_reserve" if old <= 0 else "thanksgiving_feast_reserve_change",
             category="event", detail={
                 "activity_id": _int(cur.get("id")), "tier": _int(f.get("tier")),
                 "old_ts": old, "time": int(t)})
    return ok(), True


def _feast_list(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    elig = _elig(data, sch, now)
    f = cur["feast"]
    feasts = []
    if elig["eligible"]:
        t = _int(f.get("feast_start_ts")) or _int(f.get("reserve_ts"))
        if f.get("building") or t > 0:
            feasts.append({
                "aid": _int(elig["aid"]), "name": str(elig["name"]),
                "abbr": str(elig["abbr"]), "id": _int(elig["tier"]),
                "time": t, "rank": _int(elig["rank"]),
            })
    return ok(feasts=feasts), False


def _feast_tables(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    f = cur["feast"]
    a = _alliance(data)
    own_aid = _int(a.get("aid")) if a else 0
    req_aid = _int(req.get("aid"))
    tables = []
    if req_aid == 0 or req_aid == own_aid:
        tables = [{"uid": _int(t.get("uid")), "table_id": _int(t.get("table_id")),
                   "meal_id": _int(t.get("meal_id"))}
                  for t in (f.get("extra_tables") or [])]
    out = {"tables": tables}
    b = f.get("building")
    if isinstance(b, dict) and b and (req_aid == 0 or req_aid == own_aid):
        out["point"] = {"x": _int(b.get("x")), "y": _int(b.get("y"))}
    return ok(**out), False


def _feast_table_satiated_info(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    f = cur["feast"]
    a = _alliance(data)
    own_aid = _int(a.get("aid")) if a else 0
    req_aid = _int(req.get("aid"))
    tid = _int(req.get("table_id"))
    if req_aid and own_aid and req_aid != own_aid:
        return ok(code=E_TABLE), False
    table = None
    for t in f.get("tables") or []:
        if _int(t.get("table_id")) == tid:
            table = t
            break
    if table is None:
        return ok(code=E_TABLE), False
    sat = []
    for k, v in (table.get("satiated") or {}).items():
        sat.append({"uid": _int(k), "value": {
            "time": _int(v.get("time")), "reward": _pairs_kv(v.get("reward") or [])}})
    return ok(over_time=_int(table.get("over_time")), satiated=sat), False


def _feast_player_records(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    f = cur["feast"]
    records = [{"meal_id": _int(r.get("meal_id")), "uid": _int(r.get("uid")),
                "time": _int(r.get("time")), "reward": _pairs_kv(r.get("reward") or []),
                "aid": _int(r.get("aid"))}
               for r in (f.get("records") or [])]
    all_pairs: list[list[int]] = []
    for r in f.get("records") or []:
        all_pairs.extend([[p[0], p[1]] for p in (r.get("reward") or [])])
    unread_changed = bool(f.get("unread_record"))
    if unread_changed:
        f["unread_record"] = False
        pushes.append(("notify_thanksgiving_feast_unread_record",
                       {"id": _int(cur.get("id")), "unread_record": False}))
    return ok(records=records, rewards=_pairs_kv(all_pairs)), unread_changed


def _feast_self_rank(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    rid = _int(req.get("id")) or _int(cur.get("id"))
    if rid != _int(cur.get("id")):
        return ok(code=E_CONF), False
    elig = _elig(data, sch, now)
    if elig["eligible"]:
        rank = _int(elig["rank"])
        rdata = {"rank_type": 2, "rank": rank, "totoal_num": 1,
                 "value": [_int(elig["alliance_integral"]), int(now)]}
    else:
        rank = -1
        rdata = {"rank_type": 2, "rank": -1, "totoal_num": 0, "value": [0, 0]}
    return ok(alliance_rank=rank, alliance_rank_data=rdata), False


def _world_search_table(st, cur, now, req, pushes, sch, data):
    _day_fields(cur)
    elig = _elig(data, sch, now)
    f = cur["feast"]
    if not elig["eligible"] or not f.get("opened") or f.get("feast_finish"):
        return ok(), False
    avail = _table_available_for(cur, now, _uid())
    if not avail:
        return ok(), False
    b = f.get("building") or {}
    bx, by = _int(b.get("x"), 512), _int(b.get("y"), 512)
    t = min(avail, key=lambda x: abs(_int(x.get("x")) - bx) + abs(_int(x.get("y")) - by))
    return ok(point={"x": _int(t.get("x")), "y": _int(t.get("y"))}), False


def _run(srv, conn, name: str, req, fn):
    st = srv.state
    data = st.data
    if not _natural(data):
        prev = _PREV.get(name)
        return prev(srv, conn, req) if prev is not None else ok(code=E_NOT_OPEN)
    now = _now()
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        cur, changed = _maintain_locked(st, sch, now, pushes)
        resp = ok(code=E_NOT_OPEN)
        mut = False
        if cur is not None and sch["active"] and stage_of(sch, now) in (1, 2, 3):
            resp, mut = fn(st, cur, now, req or {}, pushes, sch, data)
        if changed or mut:
            root = _root(data, create=True)
            root["updated_ts"] = int(now)
            st.save()
    _emit(srv, conn, pushes)
    return resp


_HANDLERS = {
    "req_thanksgiving_feast_open": _feast_open,
    "req_thanksgiving_feast_reserve": _feast_reserve,
    "req_thanksgiving_feast_list": _feast_list,
    "req_thanksgiving_feast_tables": _feast_tables,
    "req_thanksgiving_feast_table_satiated_info": _feast_table_satiated_info,
    "req_thanksgiving_feast_player_records": _feast_player_records,
    "req_thanksgiving_feast_self_rank": _feast_self_rank,
    "req_world_search_table": _world_search_table,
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


# ---------------------------------------------------------------------------
# Extra Course gift purchase (internal payment callback, no provider in play)
# ---------------------------------------------------------------------------

def apply_gift_purchase(st, gift_id: int, now: int, pushes: list | None = None) -> dict:
    """Internal payment callback for an Extra Course gift (payment_id from
    gift_board). No payment provider exists in natural play; tests / a future
    payment integration call this under st.lock and save."""
    pushes = pushes if pushes is not None else []
    data = st.data
    now = int(now)
    gid = _int(gift_id)
    cur = _current(data)
    sch = schedule(data, now)
    if not _natural(data) or cur is None or not sch["active"]:
        return ok(code=E_NOT_OPEN)
    _day_fields(cur)
    f = cur["feast"]
    gb = (config().get("gift_board") or {}).get(str(gid))
    group = _gift_group(_int(cur.get("gift_group_idx")))
    if not gb or gid not in [_int(x) for x in (group.get("group") or [])]:
        return ok(code=E_GIFT)
    elig = _elig(data, sch, now)
    if not elig["eligible"] or not f.get("can_join"):
        return ok(code=E_NOT_IN_UIDS)
    start = _int(f.get("feast_start_ts"))
    sustain = _sustain()
    if not f.get("opened") or f.get("feast_finish") or start <= 0 or now >= start + sustain:
        return ok(code=E_NOT_OPEN)
    bc = cur.setdefault("buy_count", {})
    have = _int(bc.get(str(gid)))
    limit = _int(gb.get("purchase_num"), 1)
    if have >= limit:
        return ok(code=E_SOLD_OUT)
    bc[str(gid)] = have + 1
    board_id, n = gb["board"][0], gb["board"][1]
    extra = _int((config().get("schedule") or {}).get("extra_table_seconds"), 86400)
    uid = _uid()
    a = _alliance(data)
    new_tables = []
    for _ in range(max(0, _int(n))):
        t = _make_table(cur, _int(board_id), uid, gid, now, now + extra,
                        pname=str(data.get("nickname") or ""),
                        abbr=str(a.get("abbr") or "") if a else "",
                        aname=str(a.get("name") or "") if a else "")
        t["aid"] = _int(a.get("aid")) if a else 0
        new_tables.append(t)
        f.setdefault("extra_tables", []).append({
            "uid": uid, "table_id": _int(t.get("table_id")), "meal_id": _int(board_id)})
        pushes.append(_world_obj_push(cur, now, table=t))
    pushes.append(("notify_thanksgiving_feast_gift_buy", {
        "id": _int(cur.get("id")), "buy_count": _pairs_kv(bc)}))
    pushes.append(("notify_thanksgiving_feast_add_table", {
        "id": _int(cur.get("id")),
        "tables": [{"uid": uid, "table_id": _int(t.get("table_id")),
                    "meal_id": _int(t.get("meal_id"))} for t in new_tables],
        "giftid": gid}))
    st.audit("thanksgiving_feast_gift_purchase", category="event", detail={
        "activity_id": _int(cur.get("id")), "gift_id": gid,
        "payment_id": _int(gb.get("payment_id")), "board": [board_id, n],
        "buy_count": have + 1, "table_ids": [_int(t.get("table_id")) for t in new_tables]})
    return ok()


# ---------------------------------------------------------------------------
# banquet march (to_a_banquet 1001) hooks used by features_live
# ---------------------------------------------------------------------------

def banquet_march(srv, conn, req):
    """Natural req_world_march for type 1001 (to_a_banquet): dispatch a dining
    team to a map_dinner_table coordinate. No troops/formation are used."""
    st = srv.state
    data = st.data
    now = _now()
    endpoint = (req or {}).get("endpoint") or {}
    try:
        ex, ey = int(endpoint.get("x")), int(endpoint.get("y"))
    except (TypeError, ValueError):
        return ok(code=E_COND)
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        sch = schedule(data, now)
        cur, changed = _maintain_locked(st, sch, now, pushes)
        if cur is None or not sch["active"]:
            _emit(srv, conn, pushes)
            return ok(code=E_NOT_OPEN)
        _day_fields(cur)
        f = cur["feast"]
        elig = _elig(data, sch, now)
        if not elig["eligible"] or not f.get("can_join"):
            _emit(srv, conn, pushes)
            return ok(code=E_NOT_IN_UIDS)
        if not f.get("opened") or f.get("feast_finish"):
            _emit(srv, conn, pushes)
            return ok(code=E_NOT_OPEN)
        table = None
        for t in f.get("tables") or []:
            if _int(t.get("x")) == ex and _int(t.get("y")) == ey and _int(t.get("over_time")) > now:
                table = t
                break
        if table is None:
            _emit(srv, conn, pushes)
            return ok(code=E_TABLE)
        uid = _uid()
        if _satiated_entry(table, uid) is not None:
            _emit(srv, conn, pushes)
            return ok(code=E_COND)
        w = data.setdefault("world", {})
        marches = w.get("marches")
        if not isinstance(marches, dict):
            marches = w["marches"] = {}
        active = [m for m in marches.values() if isinstance(m, dict)
                  and _int(m.get("type")) == 1001 and _int(m.get("state")) in (2, 3)]
        if len(active) >= _march_limit():
            _emit(srv, conn, pushes)
            return ok(code=E_COND)
        if any(_int(m.get("_target_table_id")) == _int(table.get("table_id")) for m in active):
            _emit(srv, conn, pushes)
            return ok(code=E_COND)
        mid = _int(w.get("next_march_id"), 5752001)
        w["next_march_id"] = mid + 1
        cp = w.get("city_point") or {"x": 512, "y": 512}
        sx, sy = _int(cp.get("x"), 512), _int(cp.get("y"), 512)
        travel = 5
        try:
            import alliance_science as _as
            _f = _as.speed_factor(data, "march_move_speed")
            if _f > 1.0:
                travel = max(1, int(travel / _f))
        except Exception:  # noqa: BLE001
            pass
        try:
            import live_state
            kid = live_state.WORLD_KID
        except Exception:  # noqa: BLE001
            kid = 1
        march = {
            "id": mid, "owner": features.MOCK_UID,
            "startpoint": {"x": sx, "y": sy}, "endpoint": {"x": ex, "y": ey},
            "move_startpoint": {"x": float(sx), "y": float(sy)},
            "move_endpoint": {"x": float(ex), "y": float(ey)},
            "starttime": now, "endtime": now + travel, "move_split_segment": [],
            "state": 2, "type": 1001,
            "squad_list": {"id": 0, "hero_id": [], "soldier": []},
            "formationid": 1, "target_type": 45, "aid": 0, "battletime": 0,
            "kid": kid, "world_kid": kid, "_phase": "going",
            "_target_table_id": _int(table.get("table_id")), "_travel": travel,
            "_work_time": 3,
        }
        marches[str(mid)] = march
        st.save()
        st.audit("thanksgiving_feast_march_start", category="event", detail={
            "mid": mid, "table_id": _int(table.get("table_id")),
            "meal_id": _int(table.get("meal_id")), "endpoint": {"x": ex, "y": ey}})
    _emit(srv, conn, pushes)
    try:
        import features_live as _fl
        _fl._push_march_add(srv, conn, march)
    except Exception:  # noqa: BLE001
        pass
    return ok(march_info=march)


def arrive_banquet_march(st, m: dict, now: int) -> list[tuple[str, dict]]:
    """Called by features_live.tick when a to_a_banquet march reaches its
    table (under st.lock). Marks satiation, rolls the board drop and mails
    the seat reward; returns pushes for the tick flush loop."""
    pushes: list[tuple[str, dict]] = []
    data = st.data
    mtype = _int(m.get("type"))
    if mtype != 1001:
        return pushes
    cur = _current(data)
    if cur is None:
        m["to_a_banquet"] = {"rewards": []}
        return pushes
    _day_fields(cur)
    f = cur["feast"]
    uid = _uid()
    tid = _int(m.get("_target_table_id"))
    table = None
    for t in f.get("tables") or []:
        if _int(t.get("table_id")) == tid:
            table = t
            break
    rewards: list[dict] = []
    if table is not None and _int(table.get("over_time")) > now and _satiated_entry(table, uid) is None:
        board_id = _int(table.get("meal_id"))
        board = _board(board_id)
        drop = (config().get("drops") or {}).get(str(_int(board.get("drop_conf_id")))) or {}
        rates = drop.get("rates") or []
        total = sum(_int(r[2]) for r in rates)
        pick = None
        if total > 0:
            roll = _RNG.randrange(total)
            acc = 0
            for iid, cnt, w in rates:
                acc += _int(w)
                if roll < acc:
                    pick = (_int(iid), _int(cnt))
                    break
            if pick is None:
                pick = (_int(rates[-1][0]), _int(rates[-1][1]))
            rewards = [{"id": pick[0], "count": pick[1]}]
        table.setdefault("satiated", {})[str(uid)] = {
            "time": int(now), "reward": [[int(r_["id"]), int(r_["count"])] for r_ in rewards]}
        rec = {"meal_id": board_id, "uid": _int(table.get("uid")), "time": int(now),
               "reward": [[int(r_["id"]), int(r_["count"])] for r_ in rewards],
               "aid": _int(table.get("aid"))}
        f.setdefault("records", []).append(rec)
        f["unread_record"] = True
        if _int(table.get("uid")) > 0:
            # Extra Course table (ordered by a player): snack reward mail
            sub = "33"
            subs = {"board": str(board.get("name_en") or ""),
                    "player": str(table.get("pname") or "")}
        else:
            sub = "32"
            subs = {"board": str(board.get("name_en") or ""),
                    "player": str(data.get("nickname") or "")}
        mail = _send_mail(st, now, sub, subs, rewards, pushes)
        pushes.append(("notify_thanksgiving_feast_unread_record",
                       {"id": _int(cur.get("id")), "unread_record": True}))
        pushes.append(_world_obj_push(cur, now, table=table))
        st.audit("thanksgiving_feast_dine", category="event", detail={
            "activity_id": _int(cur.get("id")), "table_id": tid, "meal_id": board_id,
            "drop_conf_id": _int(board.get("drop_conf_id")), "rewards": rewards,
            "mail_id": _int((mail or {}).get("id")),
            "mail_template_id": _int((mail or {}).get("mail_template_id")),
            "extra_course": _int(table.get("uid")) > 0})
    m["to_a_banquet"] = {"rewards": rewards}
    if not rewards:
        st.audit("thanksgiving_feast_dine", category="event", detail={
            "activity_id": _int(cur.get("id")), "table_id": tid, "rewards": [],
            "reason": "table_unavailable"})
    return pushes
