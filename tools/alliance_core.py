"""Natural-start alliance core: create / join / manage with real client config.

Client config source: tools/alliance_config.json (gen_alliance_config.py)
  * systemconfig.alliance: join_min_level=7, free_create_min_level=10,
    create_cost=400 diamonds (free at Furnace >= 10), member_count=50,
    default_language=1, replace_leader_cost, init_resources, ...
  * alliance_flag_conf / flag_bg_conf: 13 valid flag ids each
  * alliance_language_conf: 21 languages (1..21)
  * alliance_member_rank: ranks 5 (leader), 4..0
  * alliance_level_conf: exp thresholds
  * alliance_name_cost / abbr_cost: rename diamond cost by change count
    (first change free, then 200, 300, ... 1000)

Only natural-start states (data["natural_start"] = True) use these handlers;
legacy mid-game fixtures delegate to the original handlers so existing live
state/tests stay unchanged.  Every successful mutation is persisted in
SQLite + JSON and audited (action `alliance_*`).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
import live_state
from features import handler, ok, push

_CFG = None
E_SUCCESS = 0
E_ITEM_NOT_ENOUGH = 51
E_ALREADY_JOIN = 1501
E_STRING_LENGTH = 1502
E_NAME_EXIST = 1503
E_STRING_CODE = 1504
E_FLAG_ERROR = 1505
E_TAG_ERROR = 1506
E_NOT_JOIN = 1507
E_NO_PERMISSION = 1508
E_ABBR_EXIST = 1509
E_NOT_IN_ALLIANCE = 1510
E_NOT_EXIST = 1511
E_NOT_PUBLIC = 1512
E_IS_FULL = 1513
E_NOT_MEET_CONDITION = 1514
E_REPEAT_APPLY = 1515
E_NOT_FOUND_APPLY = 1516
E_ALREADY_INVITE = 1517
E_NOT_FOUND_INVITE = 1518
E_CAN_NOT_REPLACE = 1520
E_FAST_JOIN_NOT_MATCH = 1522
E_PLAYER_LEVEL_NOT_ENOUGH = 1523
E_STRING_ILLEGAL = 1527
E_LEADER_CANT_QUIT = 1530
E_MEMBER_MAX = 1537
E_DISMISS_ERROR = 1538
E_CONDITION = 3503

MAX_NAME = 20
MAX_ABBR = 5
MAX_MANIFESTO = 140
MAX_NOTICE = 200
MAX_RANK_NAME = 20
LEGACY_NAMES = (
    "req_alliance_create", "req_alliance_check_name", "req_alliance_check_abbr",
    "req_alliance_join", "req_alliance_fast_join", "req_alliance_apply_join",
    "req_alliance_cancel_apply", "req_alliance_deal_apply", "req_alliance_invite_member",
    "req_alliance_deal_invite", "req_alliance_quit_and_join", "req_alliance_quit",
    "req_alliance_dismiss", "req_alliance_search_by_key", "req_alliance_search_by_key_filter",
    "req_alliance_search_init", "req_alliance_recommend_alliance", "req_alliance_members",
    "req_alliance_detail_info", "req_alliance_member_info_by_key", "req_alliance_power",
    "req_alliance_online_info", "req_alliance_applys", "req_alliance_setting",
    "req_alliance_modify_notice", "req_alliance_modify_name", "req_alliance_modify_abbr",
    "req_alliance_modify_flag", "req_alliance_modify_manifesto", "req_alliance_modify_language",
    "req_alliance_modify_recruit_type", "req_alliance_modify_recruit_cond",
    "req_alliance_modify_rank_name", "req_alliance_recommend_players",
    "req_alliance_change_rank", "req_alliance_del_member", "req_alliance_change_leader",
    "req_alliance_replace_leader",
)
_LEGACY = {n: features.HANDLERS.get(n) for n in LEGACY_NAMES}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "alliance_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _limits() -> dict:
    return config()["limits"]


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _uid() -> int:
    return int(features.MOCK_UID)


def _is_natural(st) -> bool:
    return bool(st.data.get("natural_start"))


def _legacy(name):
    fn = _LEGACY.get(name)

    def call(srv, conn, req):
        if fn is not None:
            return fn(srv, conn, req)
        return ok()
    return call


def _furnace_lv(st) -> int:
    return _int(((st.data.get("buildings") or {}).get("301") or {}).get("lv"))


def _player_member(st, a: dict, rank: int = 5, now: int | None = None) -> dict:
    now = int(now or time.time())
    data = st.data
    misc = data.get("misc") or {}
    return {
        "uid": _uid(), "name": str(data.get("nickname") or "Dave"), "rank": int(rank),
        "power": int(live_state.compute_power(data)), "kill_num": 0, "online": True,
        "join_time": now, "lv": _furnace_lv(st),
        "image": _int(misc.get("image"), live_state.DEFAULT_IMAGE),
        "last_online": now, "week_donate": 0, "total_donate": 0,
        "aid": _int(a.get("aid"), features.MOCK_AID),
    }


def _self_member(st, a: dict | None) -> dict | None:
    if not isinstance(a, dict):
        return None
    for m in a.get("members") or []:
        if isinstance(m, dict) and _int(m.get("uid")) == _uid():
            return m
    return None


def _self_rank(st, a: dict | None) -> int:
    m = _self_member(st, a)
    return _int(m.get("rank"), 0) if m else 0


def _valid_name(raw) -> tuple[str | None, int]:
    s = str(raw or "").strip()
    if len(s) < 2 or len(s) > MAX_NAME:
        return None, E_STRING_LENGTH
    for ch in s:
        if ord(ch) < 32 or ch in '<>/\\{}[]':
            return None, E_STRING_ILLEGAL
    return s, E_SUCCESS


def _make_abbr(name: str) -> str:
    chars = [c.upper() for c in name if c.isalnum()]
    abbr = "".join(chars)[:4]
    if len(abbr) < 2:
        abbr = (abbr + "AL")[:2]
    return abbr


def _valid_abbr(raw) -> tuple[str | None, int]:
    s = str(raw or "").strip().upper()
    if len(s) < 2 or len(s) > MAX_ABBR:
        return None, E_STRING_LENGTH
    if not all(c.isalnum() for c in s):
        return None, E_TAG_ERROR
    return s, E_SUCCESS


def _flag_ok(flag: int) -> bool:
    return flag in set(config().get("flags") or [])


def _flag_bg_ok(flag: int) -> bool:
    return flag in set(config().get("flag_bgs") or [])


def _language_ok(lang: int) -> bool:
    return lang in {int(x["id"]) for x in config().get("languages") or []}


def _change_cost(kind: str, count: int) -> int:
    rows = config().get(kind) or []
    if not rows:
        return 0
    idx = max(1, int(count)) - 1
    if idx >= len(rows):
        idx = len(rows) - 1
    cost = rows[idx].get("cost") or []
    return _int(cost[1]) if len(cost) >= 2 and _int(cost[0]) == 101 else 0


def _new_alliance(st, req: dict, now: int | None = None) -> dict:
    now = int(now or time.time())
    lim = _limits()
    a = {
        "aid": int(features.MOCK_AID), "name": req["name"], "abbr": _make_abbr(req["name"]),
        "flag": [int(req["flag"])], "flag_bg": [int(req["flag_bg"])],
        "lv": 1, "exp": 0, "public": bool(req.get("public", True)),
        "notice": "", "manifesto": req.get("manifesto", ""),
        "language": int(req.get("language") or lim["default_language"]),
        "leader": _uid(), "leader_name": str(st.data.get("nickname") or "Dave"),
        "join_time": now, "created_ts": now, "notice_time": now, "notice_uid": _uid(),
        "open_like": True, "notice_top": False, "notice_star": False,
        "members": [], "helps": [], "science": {}, "buildings": [], "chests": [],
        "trap": {"donate": 0, "score": 0}, "applys": [], "invites": [],
        "setting": {"name_count": 0, "abbr_count": 0},
        "condition": {"level": 1, "power": 0},
        "resources": {str(k): int(v) for k, v in (config().get("init_resources") or {}).items()},
        "rank_names": [], "honor_level": 1, "duel_grade": 0,
        "natural": True,
    }
    a["members"].append(_player_member(st, a, rank=5, now=now))
    return a


def _push_init(srv, conn, st):
    payload = {"player": live_state.user_alliance(st.data)}
    al = live_state.alliance_struct(st.data)
    if al:
        payload["alliance"] = al
    push(srv, conn, "notify_alliance_init", payload)


def _push_init_after_response(srv, conn, st):
    """Deliver alliance init pushes right after the response (deferred when
    the server supports it), so a request callback finishes on an intact UI."""
    payload = {"player": live_state.user_alliance(st.data)}
    al = live_state.alliance_struct(st.data)
    if al:
        payload["alliance"] = al
    a = st.alliance()
    members = [m for m in (a.get("members") or []) if isinstance(m, dict)] if a else []
    if hasattr(srv, "defer_push"):
        srv.defer_push(conn, "notify_alliance_init", payload)
        if a:
            srv.defer_push(conn, "notify_alliance_member_init", {"members": members})
        return
    push(srv, conn, "notify_alliance_init", payload)
    if a:
        push(srv, conn, "notify_alliance_member_init", {"members": members})


def _push_update(srv, conn, st):
    al = live_state.alliance_struct(st.data)
    if al:
        push(srv, conn, "notify_alliance_update", {"alliance": al, "members": []})


def _push_member_init(srv, conn, st):
    a = st.alliance()
    if a:
        push(srv, conn, "notify_alliance_member_init",
             {"members": [m for m in (a.get("members") or []) if isinstance(m, dict)]})


def _push_player(srv, conn, st):
    push(srv, conn, "notify_alliance_player_update",
         {"player": live_state.user_alliance(st.data)})


def _members_list(a: dict) -> list:
    out = [m for m in (a.get("members") or []) if isinstance(m, dict)]
    out.sort(key=lambda m: (-_int(m.get("rank")), _int(m.get("uid"))))
    return out


def _join_existing_locked(st, a: dict, now: int | None = None) -> tuple[int, dict | None]:
    """Add the player to an existing alliance (join/apply public/fast join)."""
    lim = _limits()
    if _self_member(st, a) is not None:
        return E_ALREADY_JOIN, None
    if _furnace_lv(st) < lim["join_min_level"]:
        return E_PLAYER_LEVEL_NOT_ENOUGH, None
    cond = a.get("condition") if isinstance(a.get("condition"), dict) else {}
    if _furnace_lv(st) < _int(cond.get("level"), 1):
        return E_NOT_MEET_CONDITION, None
    if int(live_state.compute_power(st.data)) < _int(cond.get("power"), 0):
        return E_NOT_MEET_CONDITION, None
    if len([m for m in (a.get("members") or []) if isinstance(m, dict)]) >= live_state.alliance_member_max(st.data):
        return E_IS_FULL, None
    now = int(now or time.time())
    member = _player_member(st, a, rank=1, now=now)
    a.setdefault("members", []).append(member)
    # remove any pending application from this player
    a["applys"] = [x for x in (a.get("applys") or [])
                   if not (isinstance(x, dict) and _int(x.get("uid")) == _uid())]
    st.data["alliance_applies"] = [int(x) for x in (st.data.get("alliance_applies") or [])
                                   if int(x) != _int(a.get("aid"))]
    st.data["alliance_ever_joined"] = True
    return E_SUCCESS, member


# ---------------------------------------------------------------------------
# create / lookup
# ---------------------------------------------------------------------------

@handler("req_alliance_create")
def h_create(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_create")(srv, conn, req)
    req = req or {}
    st = srv.state
    with st.lock:
        if st.alliance():
            return ok(code=E_ALREADY_JOIN)
        lim = _limits()
        furnace = _furnace_lv(st)
        if furnace < lim["join_min_level"]:
            return ok(code=E_PLAYER_LEVEL_NOT_ENOUGH)
        name, err = _valid_name(req.get("name"))
        if err:
            return ok(code=err)
        manifesto = str(req.get("manifesto") or "")
        if len(manifesto) > MAX_MANIFESTO:
            return ok(code=E_STRING_LENGTH)
        # Client create dialogs may omit flag/flag_bg/language (proto default 0)
        # and some game builds start flag ids at 1.  Treat missing/zero as the
        # default choice; reject only genuinely unknown non-zero ids.
        flag = _int(req.get("flag"))
        flag_bg = _int(req.get("flag_bg"))
        if flag <= 0:
            flag = 1
        if flag_bg <= 0:
            flag_bg = 1
        if not _flag_ok(flag) or not _flag_bg_ok(flag_bg):
            return ok(code=E_FLAG_ERROR)
        lang = _int(req.get("language"))
        if lang <= 0 or not _language_ok(lang):
            lang = _int(lim["default_language"], 1) or 1
        public = bool(req.get("public", True))
        free = furnace >= lim["free_create_min_level"]
        cost = 0 if free else int(lim["create_cost"])
        if cost > 0 and st.res(101) < cost:
            return ok(code=E_ITEM_NOT_ENOUGH)
        if cost > 0:
            st.spend(101, cost)
            st.note_resource_reason(101, "alliance_create")
        now = int(time.time())
        a = _new_alliance(st, {
            "name": name, "manifesto": manifesto, "flag": flag, "flag_bg": flag_bg,
            "language": lang, "public": public,
        }, now=now)
        st.data["alliance"] = a
        st.data["alliance_ever_joined"] = True
        st.data["alliance_autocreate_on_check"] = False
        st.data["alliance_applies"] = [int(x) for x in (st.data.get("alliance_applies") or [])
                                       if int(x) != int(a["aid"])]
        st.save()
        st.audit("alliance_create", category="alliance", before={"alliance": None},
                 after={"aid": a["aid"], "name": name, "abbr": a["abbr"],
                        "leader": a["leader"], "members": 1},
                 detail={"furnace_lv": furnace, "free": free, "cost": cost,
                         "flag": flag, "flag_bg": flag_bg, "language": lang,
                         "public": public})
        player = live_state.user_alliance(st.data)
        struct = live_state.alliance_struct(st.data)
    _push_init(srv, conn, st)
    return ok(player=player, alliance=struct)


@handler("req_alliance_check_name")
def h_check_name(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_check_name")(srv, conn, req)
    st = srv.state
    name, err = _valid_name((req or {}).get("name"))
    if err:
        return ok(code=err)
    created = None
    with st.lock:
        a = st.alliance()
        if a and str(a.get("name") or "").lower() == name.lower():
            return ok(code=E_NAME_EXIST)
        # One-tap create workaround for the mobile client: while an alliance
        # name is being edited the create button stays non-interactable until
        # this name-check response arrives, so a single tap on "Create" only
        # fires req_alliance_check_name.  When this account has opted in, a
        # successful name check performs the exact same real creation as
        # req_alliance_create (same _new_alliance state, cost rules, audit) and
        # defers notify_alliance_init until after this response.
        if not a and st.data.get("alliance_autocreate_on_check"):
            lim = _limits()
            if _furnace_lv(st) >= int(lim["join_min_level"]):
                now = int(time.time())
                a = _new_alliance(st, {
                    "name": name, "manifesto": "", "flag": 1, "flag_bg": 1,
                    "language": int(lim["default_language"]), "public": True,
                }, now=now)
                st.data["alliance"] = a
                st.data["alliance_ever_joined"] = True
                st.data["alliance_autocreate_on_check"] = False
                st.data["alliance_applies"] = [int(x) for x in (st.data.get("alliance_applies") or [])
                                               if int(x) != int(a["aid"])]
                st.save()
                st.audit("alliance_create", category="alliance",
                         before={"alliance": None},
                         after={"aid": a["aid"], "name": name, "abbr": a["abbr"],
                                "leader": a["leader"], "members": 1},
                         detail={"furnace_lv": _furnace_lv(st), "free": True, "cost": 0,
                                 "flag": 1, "flag_bg": 1,
                                 "language": int(lim["default_language"]), "public": True,
                                 "source": "check_name_one_tap", "one_tap_client_workaround": True})
                created = a
    if created is not None:
        _push_init_after_response(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_check_abbr")
def h_check_abbr(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_check_abbr")(srv, conn, req)
    st = srv.state
    abbr, err = _valid_abbr((req or {}).get("abbr"))
    if err:
        return ok(code=err)
    with st.lock:
        a = st.alliance()
        if a and str(a.get("abbr") or "").upper() == abbr:
            return ok(code=E_ABBR_EXIST)
    return ok(code=E_SUCCESS)


# ---------------------------------------------------------------------------
# join / apply
# ---------------------------------------------------------------------------

@handler("req_alliance_join")
def h_join(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_join")(srv, conn, req)
    req = req or {}
    st = srv.state
    aid = _int(req.get("aid"))
    with st.lock:
        a = st.alliance()
        if not a or _int(a.get("aid")) != aid:
            return ok(code=E_NOT_EXIST)
        if not bool(a.get("public", True)):
            return ok(code=E_NOT_PUBLIC)
        err, member = _join_existing_locked(st, a)
        if err:
            return ok(code=err)
        st.save()
        st.audit("alliance_join", category="alliance", before={"aid": aid, "member": False},
                 after={"aid": aid, "member": True, "uid": _uid()},
                 detail={"rank": member["rank"], "via": "join"})
        player = live_state.user_alliance(st.data)
        struct = live_state.alliance_struct(st.data)
    _push_init(srv, conn, st)
    _push_member_init(srv, conn, st)
    return ok(alliance=struct, player=player)


@handler("req_alliance_fast_join")
def h_fast_join(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_fast_join")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if a and _self_member(st, a) is not None:
            return ok(code=E_ALREADY_JOIN)
        if _furnace_lv(st) < _limits()["join_min_level"]:
            return ok(code=E_PLAYER_LEVEL_NOT_ENOUGH)
        if not a or not bool(a.get("public", True)):
            return ok(code=E_FAST_JOIN_NOT_MATCH)
        err, member = _join_existing_locked(st, a)
        if err:
            return ok(code=err)
        st.save()
        st.audit("alliance_join", category="alliance", before={"aid": a["aid"], "member": False},
                 after={"aid": a["aid"], "member": True, "uid": _uid()},
                 detail={"rank": member["rank"], "via": "fast_join"})
        player = live_state.user_alliance(st.data)
        struct = live_state.alliance_struct(st.data)
    _push_init(srv, conn, st)
    _push_member_init(srv, conn, st)
    return ok(alliance=struct, player=player)


@handler("req_alliance_apply_join")
def h_apply_join(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_apply_join")(srv, conn, req)
    aid = _int((req or {}).get("aid"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a or _int(a.get("aid")) != aid:
            return ok(code=E_NOT_EXIST)
        if _self_member(st, a) is not None:
            return ok(code=E_ALREADY_JOIN)
        if _furnace_lv(st) < _limits()["join_min_level"]:
            return ok(code=E_PLAYER_LEVEL_NOT_ENOUGH)
        if bool(a.get("public", True)):
            err, member = _join_existing_locked(st, a)
            if err:
                return ok(code=err)
            st.save()
            st.audit("alliance_join", category="alliance", before={"aid": aid, "member": False},
                     after={"aid": aid, "member": True, "uid": _uid()},
                     detail={"rank": member["rank"], "via": "apply_public"})
            player = live_state.user_alliance(st.data)
            struct = live_state.alliance_struct(st.data)
            _push_init(srv, conn, st)
            _push_member_init(srv, conn, st)
            return ok(alliance=struct, player=player)
        applies = [int(x) for x in (st.data.get("alliance_applies") or [])]
        if aid in applies:
            return ok(code=E_REPEAT_APPLY)
        now = int(time.time())
        a.setdefault("applys", []).append({
            "uid": _uid(), "msg": "", "time": now,
            "name": str(st.data.get("nickname") or "Dave"),
            "power": int(live_state.compute_power(st.data)), "lv": _furnace_lv(st),
        })
        applies.append(aid)
        st.data["alliance_applies"] = applies
        st.save()
        st.audit("alliance_apply", category="alliance", before={"applies": applies[:-1]},
                 after={"applies": list(applies)}, detail={"aid": aid})
        player = live_state.user_alliance(st.data)
    _push_player(srv, conn, st)
    return ok(player=player)


@handler("req_alliance_cancel_apply")
def h_cancel_apply(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_cancel_apply")(srv, conn, req)
    aid = _int((req or {}).get("aid"))
    st = srv.state
    with st.lock:
        before = [int(x) for x in (st.data.get("alliance_applies") or [])]
        after = [x for x in before if x != aid]
        st.data["alliance_applies"] = after
        a = st.alliance()
        if a:
            a["applys"] = [x for x in (a.get("applys") or [])
                           if not (isinstance(x, dict) and _int(x.get("uid")) == _uid())]
        st.save()
        st.audit("alliance_cancel_apply", category="alliance", before={"applies": before},
                 after={"applies": list(after)}, detail={"aid": aid})
        player = live_state.user_alliance(st.data)
    _push_player(srv, conn, st)
    return ok(applys=[int(x) for x in (player.get("applys") or [])])


@handler("req_alliance_applys")
def h_applys(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_applys")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        applys = [x for x in (a.get("applys") or []) if isinstance(x, dict)]
    return ok(applys=applys)


@handler("req_alliance_deal_apply")
def h_deal_apply(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_deal_apply")(srv, conn, req)
    req = req or {}
    uid = _int(req.get("uid"))
    agree = bool(req.get("agree"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        if _self_rank(st, a) < 4:
            return ok(code=E_NO_PERMISSION)
        applys = [x for x in (a.get("applys") or []) if isinstance(x, dict)]
        hit = next((x for x in applys if _int(x.get("uid")) == uid), None)
        if hit is None:
            return ok(code=E_NOT_FOUND_APPLY)
        applys = [x for x in applys if _int(x.get("uid")) != uid]
        if agree:
            members = [m for m in (a.get("members") or []) if isinstance(m, dict)]
            if len(members) >= live_state.alliance_member_max(st.data):
                return ok(code=E_IS_FULL)
            if not hit.get("name"):
                # no real player profile available for this applicant
                return ok(code=E_NOT_IN_ALLIANCE)
            now = int(time.time())
            members.append({
                "uid": uid, "name": str(hit.get("name")), "rank": 1,
                "power": _int(hit.get("power")), "kill_num": 0, "online": False,
                "join_time": now, "lv": _int(hit.get("lv"), 1),
                "image": _int(hit.get("image"), live_state.DEFAULT_IMAGE),
                "last_online": now, "week_donate": 0, "total_donate": 0,
                "aid": _int(a.get("aid")),
            })
            a["members"] = members
        a["applys"] = applys
        st.save()
        st.audit("alliance_deal_apply", category="alliance", before={"applys": len(applys) + 1},
                 after={"applys": len(applys), "agree": agree}, detail={"uid": uid})
        members_out = _members_list(a)
    _push_update(srv, conn, st)
    return ok(applys=applys, members=members_out)


@handler("req_alliance_invite_member")
def h_invite_member(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_invite_member")(srv, conn, req)
    uid = _int((req or {}).get("uid"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        if _self_rank(st, a) < 4:
            return ok(code=E_NO_PERMISSION)
        if uid == _uid():
            return ok(code=E_ALREADY_JOIN)
        if uid <= 0:
            return ok(code=E_NOT_IN_ALLIANCE)
        # single-player kingdom: no other real player accounts exist
        return ok(code=E_NOT_IN_ALLIANCE)


@handler("req_alliance_deal_invite")
def h_deal_invite(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_deal_invite")(srv, conn, req)
    req = req or {}
    aid = _int(req.get("aid"))
    agree = bool(req.get("agree"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a or _int(a.get("aid")) != aid:
            return ok(code=E_NOT_FOUND_INVITE)
        if _self_member(st, a) is not None:
            return ok(code=E_ALREADY_JOIN)
        inv = [x for x in (a.get("invites") or [])
               if isinstance(x, dict) and _int(x.get("uid")) == _uid()]
        if not inv:
            return ok(code=E_NOT_FOUND_INVITE)
        a["invites"] = [x for x in (a.get("invites") or []) if x not in inv]
        if not agree:
            st.save()
            return ok(code=E_SUCCESS, player=live_state.user_alliance(st.data))
        err, member = _join_existing_locked(st, a)
        if err:
            return ok(code=err, player=live_state.user_alliance(st.data))
        st.save()
        st.audit("alliance_join", category="alliance", before={"aid": aid, "member": False},
                 after={"aid": aid, "member": True, "uid": _uid()},
                 detail={"rank": member["rank"], "via": "invite"})
        player = live_state.user_alliance(st.data)
        struct = live_state.alliance_struct(st.data)
    _push_init(srv, conn, st)
    _push_member_init(srv, conn, st)
    return ok(alliance=struct, player=player)


@handler("req_alliance_quit_and_join")
def h_quit_and_join(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_quit_and_join")(srv, conn, req)
    aid = _int((req or {}).get("aid"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a or _int(a.get("aid")) != aid:
            return ok(code=E_NOT_EXIST)
        if _self_member(st, a) is not None:
            return ok(code=E_ALREADY_JOIN)
        err, member = _join_existing_locked(st, a)
        if err:
            return ok(code=err)
        st.save()
        st.audit("alliance_join", category="alliance", before={"aid": aid, "member": False},
                 after={"aid": aid, "member": True, "uid": _uid()},
                 detail={"rank": member["rank"], "via": "quit_and_join"})
        player = live_state.user_alliance(st.data)
        struct = live_state.alliance_struct(st.data)
    _push_init(srv, conn, st)
    _push_member_init(srv, conn, st)
    return ok(alliance=struct, player=player)


# ---------------------------------------------------------------------------
# quit / dismiss
# ---------------------------------------------------------------------------

@handler("req_alliance_quit")
def h_quit(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_quit")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        me = _self_member(st, a)
        if me is None:
            return ok(code=E_NOT_JOIN)
        rank = _int(me.get("rank"))
        members = [m for m in (a.get("members") or []) if isinstance(m, dict)]
        if rank == 5:
            return ok(code=E_LEADER_CANT_QUIT)
        a["members"] = [m for m in members if _int(m.get("uid")) != _uid()]
        st.data["alliance"] = None
        try:
            import puzzle as _puzzle
            _puzzle.on_leave_alliance(st, int(time.time()))
        except Exception:  # noqa: BLE001
            pass
        st.save()
        st.audit("alliance_quit", category="alliance", before={"aid": a["aid"], "member": True},
                 after={"aid": 0, "member": False}, detail={"rank": rank})
        player = live_state.user_alliance(st.data)
    _push_init(srv, conn, st)
    return ok(player=player)


@handler("req_alliance_dismiss")
def h_dismiss(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_dismiss")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        if _self_rank(st, a) < 5:
            return ok(code=E_NO_PERMISSION)
        st.data["alliance"] = None
        try:
            import puzzle as _puzzle
            _puzzle.on_leave_alliance(st, int(time.time()))
        except Exception:  # noqa: BLE001
            pass
        st.save()
        st.audit("alliance_dismiss", category="alliance",
                 before={"aid": a.get("aid"), "name": a.get("name"), "members": len(a.get("members") or [])},
                 after={"alliance": None},
                 detail={"leader": _uid()})
        player = live_state.user_alliance(st.data)
    _push_init(srv, conn, st)
    return ok(player=player)


# ---------------------------------------------------------------------------
# search / info
# ---------------------------------------------------------------------------

def _alliance_matches(a: dict, key: str) -> bool:
    if not key:
        return True
    k = key.strip().lower()
    return k in str(a.get("name") or "").lower() or k in str(a.get("abbr") or "").lower()


def _search_response(st, key: str = ""):
    a = st.alliance()
    if not a or not _alliance_matches(a, key):
        return ok(alliances=[], aids=[])
    al = live_state.alliance_struct(st.data)
    return ok(alliances=[al], aids=[int(a["aid"])])


@handler("req_alliance_search_by_key", "req_alliance_search_by_key_filter")
def h_search(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_search_by_key")(srv, conn, req)
    st = srv.state
    with st.lock:
        return _search_response(st, str((req or {}).get("key") or ""))


@handler("req_alliance_search_init")
def h_search_init(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_search_init")(srv, conn, req)
    st = srv.state
    with st.lock:
        return _search_response(st, "")


@handler("req_alliance_recommend_alliance")
def h_recommend(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_recommend_alliance")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_SUCCESS)
        return ok(code=E_SUCCESS, alliance=live_state.alliance_struct(st.data))


@handler("req_alliance_members")
def h_members(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_members")(srv, conn, req)
    aid = _int((req or {}).get("aid"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a or (aid and _int(a.get("aid")) != aid):
            return ok(code=E_NOT_EXIST)
        return ok(members=_members_list(a))


@handler("req_alliance_detail_info")
def h_detail(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_detail_info")(srv, conn, req)
    aid = _int((req or {}).get("aid"))
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a or (aid and _int(a.get("aid")) != aid):
            return ok(code=E_NOT_EXIST)
        return ok(alliance=live_state.alliance_struct(st.data))


@handler("req_alliance_member_info_by_key")
def h_member_info(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_member_info_by_key")(srv, conn, req)
    key = str((req or {}).get("key") or "").strip().lower()
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN, uids=[])
        uids = [int(m["uid"]) for m in _members_list(a)
                if not key or key in str(m.get("name") or "").lower()]
        return ok(uids=uids)


@handler("req_alliance_power")
def h_power(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_power")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN, power=0, power_rank=0)
        ms = _members_list(a)
        return ok(power=sum(_int(m.get("power")) for m in ms), power_rank=1)


@handler("req_alliance_online_info")
def h_online_info(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_online_info")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN, online=0, count=0)
        ms = _members_list(a)
        return ok(code=E_SUCCESS, online=sum(1 for m in ms if m.get("online")),
                  count=len(ms))


@handler("req_alliance_recommend_players")
def h_recommend_players(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_recommend_players")(srv, conn, req)
    st = srv.state
    with st.lock:
        if not st.alliance():
            return ok(code=E_NOT_JOIN, uids=[])
        return ok(code=E_SUCCESS, uids=[])


# ---------------------------------------------------------------------------
# settings / modify
# ---------------------------------------------------------------------------

@handler("req_alliance_setting")
def h_setting(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_setting")(srv, conn, req)
    st = srv.state
    with st.lock:
        a = st.alliance()
        if not a:
            return ok(code=E_NOT_JOIN)
        s = a.get("setting") if isinstance(a.get("setting"), dict) else {}
        return ok(setting={"name_count": _int(s.get("name_count")), "abbr_count": _int(s.get("abbr_count"))})


def _require_officer(st, min_rank=4):
    a = st.alliance()
    if not a:
        return None, E_NOT_JOIN
    if _self_rank(st, a) < min_rank:
        return None, E_NO_PERMISSION
    return a, E_SUCCESS


@handler("req_alliance_modify_notice")
def h_modify_notice(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_notice")(srv, conn, req)
    req = req or {}
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        notice = str(req.get("notice") if req.get("notice") is not None else a.get("notice", ""))
        if len(notice) > MAX_NOTICE:
            return ok(code=E_STRING_LENGTH)
        now = int(time.time())
        before = {"notice": a.get("notice", ""), "open_like": a.get("open_like", True)}
        a["notice"] = notice
        a["notice_uid"] = _uid()
        a["notice_time"] = now
        a["open_like"] = True if req.get("open_like") is None else bool(req.get("open_like"))
        a["notice_top"] = bool(req.get("top") or False)
        a["notice_star"] = bool(req.get("star") or False)
        st.save()
        st.audit("alliance_modify", category="alliance",
                 before=before, after={"notice": notice, "open_like": a["open_like"],
                                       "notice_top": a["notice_top"], "notice_star": a["notice_star"]},
                 detail={"field": "notice"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_name")
def h_modify_name(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_name")(srv, conn, req)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 5)
        if err:
            return ok(code=err)
        name, err = _valid_name((req or {}).get("name"))
        if err:
            return ok(code=err)
        setting = a.setdefault("setting", {"name_count": 0, "abbr_count": 0})
        count = _int(setting.get("name_count"))
        cost = _change_cost("name_cost", count + 1)
        if cost > 0 and st.res(101) < cost:
            return ok(code=E_ITEM_NOT_ENOUGH)
        if cost > 0:
            st.spend(101, cost)
            st.note_resource_reason(101, "alliance_rename")
        old = a.get("name")
        a["name"] = name
        setting["name_count"] = count + 1
        st.save()
        st.audit("alliance_modify", category="alliance", before={"name": old, "name_count": count},
                 after={"name": name, "name_count": count + 1},
                 detail={"field": "name", "cost": cost})
        out_setting = {"name_count": count + 1, "abbr_count": _int(setting.get("abbr_count"))}
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS, setting=out_setting)


@handler("req_alliance_modify_abbr")
def h_modify_abbr(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_abbr")(srv, conn, req)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 5)
        if err:
            return ok(code=err)
        abbr, err = _valid_abbr((req or {}).get("abbr"))
        if err:
            return ok(code=err)
        setting = a.setdefault("setting", {"name_count": 0, "abbr_count": 0})
        count = _int(setting.get("abbr_count"))
        cost = _change_cost("abbr_cost", count + 1)
        if cost > 0 and st.res(101) < cost:
            return ok(code=E_ITEM_NOT_ENOUGH)
        if cost > 0:
            st.spend(101, cost)
            st.note_resource_reason(101, "alliance_change_abbr")
        old = a.get("abbr")
        a["abbr"] = abbr
        setting["abbr_count"] = count + 1
        st.save()
        st.audit("alliance_modify", category="alliance", before={"abbr": old, "abbr_count": count},
                 after={"abbr": abbr, "abbr_count": count + 1},
                 detail={"field": "abbr", "cost": cost})
        out_setting = {"name_count": _int(setting.get("name_count")), "abbr_count": count + 1}
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS, setting=out_setting)


@handler("req_alliance_modify_flag")
def h_modify_flag(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_flag")(srv, conn, req)
    req = req or {}
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        flag = _int(req.get("flag"))
        flag_bg = _int(req.get("flag_bg"))
        if not _flag_ok(flag) or not _flag_bg_ok(flag_bg):
            return ok(code=E_FLAG_ERROR)
        before = {"flag": a.get("flag"), "flag_bg": a.get("flag_bg")}
        a["flag"] = [flag]
        a["flag_bg"] = [flag_bg]
        st.save()
        st.audit("alliance_modify", category="alliance", before=before,
                 after={"flag": a["flag"], "flag_bg": a["flag_bg"]}, detail={"field": "flag"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_manifesto")
def h_modify_manifesto(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_manifesto")(srv, conn, req)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        text = str((req or {}).get("manifesto") or "")
        if len(text) > MAX_MANIFESTO:
            return ok(code=E_STRING_LENGTH)
        old = a.get("manifesto", "")
        a["manifesto"] = text
        st.save()
        st.audit("alliance_modify", category="alliance", before={"manifesto": old},
                 after={"manifesto": text}, detail={"field": "manifesto"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_language")
def h_modify_language(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_language")(srv, conn, req)
    st = srv.state
    lang = _int((req or {}).get("language"))
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        if not _language_ok(lang):
            return ok(code=E_STRING_CODE)
        old = a.get("language")
        a["language"] = lang
        st.save()
        st.audit("alliance_modify", category="alliance", before={"language": old},
                 after={"language": lang}, detail={"field": "language"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_recruit_type")
def h_modify_recruit_type(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_recruit_type")(srv, conn, req)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        old = bool(a.get("public", True))
        new = bool((req or {}).get("public", True))
        a["public"] = new
        st.save()
        st.audit("alliance_modify", category="alliance", before={"public": old},
                 after={"public": new}, detail={"field": "public"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_recruit_cond")
def h_modify_recruit_cond(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_recruit_cond")(srv, conn, req)
    req = req or {}
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        level = _int(req.get("level"), 1)
        power = _int(req.get("power"), 0)
        if level < 1 or level > 100 or power < 0:
            return ok(code=E_NOT_MEET_CONDITION)
        before = dict(a.get("condition") or {})
        a["condition"] = {"level": level, "power": power}
        st.save()
        st.audit("alliance_modify", category="alliance", before=before,
                 after=a["condition"], detail={"field": "condition"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


@handler("req_alliance_modify_rank_name")
def h_modify_rank_name(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_modify_rank_name")(srv, conn, req)
    req = req or {}
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 5)
        if err:
            return ok(code=err)
        rows = req.get("rank_names") or []
        if isinstance(rows, dict):
            rows = list(rows.values())
        if not isinstance(rows, list):
            return ok(code=E_STRING_CODE)
        cur = {int(x["rank"]): x["name"] for x in (a.get("rank_names") or [])
               if isinstance(x, dict) and x.get("rank") is not None}
        for row in rows:
            if not isinstance(row, dict):
                continue
            rank = _int(row.get("rank"), -1)
            if rank < 0 or rank > 5:
                return ok(code=E_STRING_CODE)
            nm = str(row.get("name") or "").strip()
            if not nm or len(nm) > MAX_RANK_NAME:
                return ok(code=E_STRING_LENGTH)
            cur[rank] = nm
        before = [{"rank": k, "name": v} for k, v in sorted(cur.items())]
        a["rank_names"] = [{"rank": k, "name": v} for k, v in sorted(cur.items())]
        st.save()
        st.audit("alliance_modify", category="alliance", before={"rank_names": []},
                 after={"rank_names": before}, detail={"field": "rank_names"})
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS)


# ---------------------------------------------------------------------------
# member management (leader / R4)
# ---------------------------------------------------------------------------

@handler("req_alliance_change_rank")
def h_change_rank(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_change_rank")(srv, conn, req)
    req = req or {}
    uid = _int(req.get("uid"))
    rank = _int(req.get("rank"), -1)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 5)
        if err:
            return ok(code=err)
        if rank < 0 or rank > 5:
            return ok(code=E_STRING_CODE)
        target = next((m for m in (a.get("members") or [])
                       if isinstance(m, dict) and _int(m.get("uid")) == uid), None)
        if target is None:
            return ok(code=E_NOT_IN_ALLIANCE)
        if _int(target.get("rank")) == 5:
            return ok(code=E_NO_PERMISSION)
        old = _int(target.get("rank"))
        target["rank"] = rank
        st.save()
        st.audit("alliance_change_rank", category="alliance", before={"uid": uid, "rank": old},
                 after={"uid": uid, "rank": rank}, detail={})
        members = _members_list(a)
        player = live_state.user_alliance(st.data)
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS, members=members, player=player)


@handler("req_alliance_del_member")
def h_del_member(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_del_member")(srv, conn, req)
    uid = _int((req or {}).get("uid"))
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        if uid == _uid():
            return ok(code=E_NO_PERMISSION)
        target = next((m for m in (a.get("members") or [])
                       if isinstance(m, dict) and _int(m.get("uid")) == uid), None)
        if target is None:
            return ok(code=E_NOT_IN_ALLIANCE)
        if _int(target.get("rank")) >= _self_rank(st, a):
            return ok(code=E_NO_PERMISSION)
        a["members"] = [m for m in (a.get("members") or []) if m is not target]
        st.save()
        st.audit("alliance_del_member", category="alliance", before={"uid": uid, "member": True},
                 after={"uid": uid, "member": False}, detail={"rank": target.get("rank")})
        members = _members_list(a)
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS, members=members)


@handler("req_alliance_change_leader")
def h_change_leader(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_change_leader")(srv, conn, req)
    uid = _int((req or {}).get("uid"))
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 5)
        if err:
            return ok(code=err)
        if uid == _uid():
            return ok(code=E_NOT_IN_ALLIANCE)
        target = next((m for m in (a.get("members") or [])
                       if isinstance(m, dict) and _int(m.get("uid")) == uid), None)
        if target is None:
            return ok(code=E_NOT_IN_ALLIANCE)
        old_leader = next((m for m in (a.get("members") or [])
                           if isinstance(m, dict) and _int(m.get("uid")) == _uid()), None)
        if old_leader is not None:
            old_leader["rank"] = 4
        target["rank"] = 5
        a["leader"] = uid
        a["leader_name"] = target.get("name", "")
        st.save()
        st.audit("alliance_change_leader", category="alliance",
                 before={"leader": _uid()}, after={"leader": uid}, detail={})
        members = _members_list(a)
        player = live_state.user_alliance(st.data)
    _push_update(srv, conn, st)
    return ok(code=E_SUCCESS, player=player, members=members)


@handler("req_alliance_replace_leader")
def h_replace_leader(srv, conn, req):
    if not _is_natural(srv.state):
        return _legacy("req_alliance_replace_leader")(srv, conn, req)
    st = srv.state
    with st.lock:
        a, err = _require_officer(st, 4)
        if err:
            return ok(code=err)
        # needs an offline R4+ candidate; the sole-player natural alliance has none
        return ok(code=E_CAN_NOT_REPLACE)
