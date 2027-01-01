"""Generate tools/thanksgiving_feast_config.json from client v1.35.46 configs.

Thanksgiving Feast / Alliance Feast (activity_type 2908, activity ids
2908001..2908004 = Thanksgiving / Children's Day / Anniversary / Music
Festival variants).

Client evidence:
  * activity_prefab 2908001..2908004: activity_type 2908, names
    thanksgiving_heast_ui_1 / anniversary_heast_ui_1 / musicday_heast_ui_1,
    slogan thanksgiving_heast_ui_71, icons activity_icon_2908001..4,
    main_icon_id 123/206/318/374, duration [86400,86400] / [86395,86400].
  * thanksgiving_feast_config (BuildMeta sustain_time 3600): one row per
    activity_id 2908001..2908004.
  * thanksgiving_feast: board_march_limit 6.
  * thanksgiving_feast_build: 12 rows = 4 activities x 3 venues
    (alliance_build_id 9/10/11, 12/13/14, 20/21/22, 23/24/25):
    index 1 = Banquet Pavilion (ranking [4,10]), index 2 = Celebration
    Square (ranking [2,3]), index 3 = Feastmaster's Hall (ranking [1]).
    alliance_building_conf gives map_obj 42/43/44 (= map_alliance_feast_1/2/3)
    and unlock_condition [72, activity_id, rank_lo, rank_hi] (type 72 =
    ActivityRankRange).
  * thanksgiving_feast_gift: 16 gift groups (activity_id, group = 4 gift ids,
    condition [23 OpenServerDayRange | 24 BattleFieldDayRange, lo, hi] or
    no condition; BuildMeta default activity_id 2908004 / condition
    [24,449,99999]).
  * thanksgiving_feast_gift_board: 72 gifts: payment_id, purchase_num,
    board = [board_id, count] (Extra Course tables added on purchase),
    gift_reward_c, discount, effect_quality, gift_name key.
  * thanksgiving_feast_board: 36 boards (ids 1..27 from the list part and
    30..38 explicit): prefab_name feast_01..20, board_quality 1..4, name key
    (thanksgiving_heast_ui_14..17 Rustic/Classic/Elegant/Lavish Table),
    des, order, prompt, drop_conf_id 800937..800940, luck_reward pairs.
  * thanksgiving_feast_system_board: 37 rounds (send_time 1..3600 seconds
    after feast start), per build key alliance_build_N = pairs
    [board_id, count, ...] -> tables served by the system at that time.
  * drop_conf 800937..800940: rates [item, count, weight, ...] (weighted pick).
  * mail_conf / mail_content_2000000 / mail_content_4000000:
      type 20 (Alliance) subType 111/112/144/145 (Thanksgiving) and
      130/131/132/137 (Children): feast start / reservation / change
      reservation / auto start; type 40 (Msg) subType 32 = seat (dining)
      reward, subType 33 = snack (Extra Course) reward.
      GetMailConfig(type, subType) = mail_conf[type*1000 + subType],
      mail content key = (type*1000 + subType) * 100 + 1.
  * err_thanksgiving_feast_*: 11931 not_in_open_time, 11932
    alliance_rank_not_reach, 11933 already_open, 11934 gift_not_exist,
    11935 not_in_uids, 11936 table_not_exist, 11937 conf_not_exist,
    11938 gift_sold_out.
  * protocols: req_thanksgiving_feast_open 15701, reserve 15702, list 15703,
    tables 15704, table_satiated_info 15705, player_records 15706,
    self_rank 15707; notify_thanksgiving_feast_init 15711, alliance 15712,
    add_table 15713, table_tink 15714, gift_buy 15715, unread_record 15716;
    req_world_search_table 5635; req_world_march 5701 (type 1001
    to_a_banquet; map_dinner_table map object type 45).

Schedule (estimated): 28-day cycle anchored to the natural account opening
UTC midnight, offset 25 days (cycle day 26 00:00 UTC); 4 stage timestamps:
  stage_ts[1] = cycle day 26 00:00 (preview / prediction)
  stage_ts[2] = cycle day 27 00:00 (open: place venue building + reserve)
  stage_ts[3] = cycle day 28 00:00 (display / doing; reservation deadline;
                 unreserved feasts auto-start at 23:59:00 = stage_ts[3]-60)
  stage_ts[4] = cycle day 28 06:00 (activity end; 6h display window)
variant = cycle_index % 4 -> activities 2908001..2908004 paired with the
same-index Harvest Festival menu 2906001..2906004 (feast_prep).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402
from gen_thanksgiving_bp_config import _pairs  # noqa: E402

OUT = ROOT / "tools" / "thanksgiving_feast_config.json"
TMP = G.TMP_LUA
ACT_IDS = [2908001, 2908002, 2908003, 2908004]
MENU_IDS = [2906001, 2906002, 2906003, 2906004]
BUILD_IDS = [9, 10, 11, 12, 13, 14, 20, 21, 22, 23, 24, 25]

ERROR_CODES = {
    11931: "err_thanksgiving_feast_not_in_open_time",
    11932: "err_thanksgiving_feast_alliance_rank_not_reach",
    11933: "err_thanksgiving_feast_already_open",
    11934: "err_thanksgiving_feast_gift_not_exist",
    11935: "err_thanksgiving_feast_not_in_uids",
    11936: "err_thanksgiving_feast_table_not_exist",
    11937: "err_thanksgiving_feast_conf_not_exist",
    11938: "err_thanksgiving_feast_gift_sold_out",
}

PROTOCOLS = {
    "req_thanksgiving_feast_open": 15701,
    "req_thanksgiving_feast_reserve": 15702,
    "req_thanksgiving_feast_list": 15703,
    "req_thanksgiving_feast_tables": 15704,
    "req_thanksgiving_feast_table_satiated_info": 15705,
    "req_thanksgiving_feast_player_records": 15706,
    "req_thanksgiving_feast_self_rank": 15707,
    "notify_thanksgiving_feast_init": 15711,
    "notify_thanksgiving_feast_alliance": 15712,
    "notify_thanksgiving_feast_add_table": 15713,
    "notify_thanksgiving_table_tink": 15714,
    "notify_thanksgiving_feast_gift_buy": 15715,
    "notify_thanksgiving_feast_unread_record": 15716,
    "req_world_search_table": 5635,
    "req_world_march": 5701,
}

MAIL_TEXT_KEYS = [
    "thanksgiving_heast_ui_70", "thanksgiving_heast_ui_72",
    "thanksgiving_heast_ui_73", "thanksgiving_heast_ui_74",
    "thanksgiving_heast_ui_75", "thanksgiving_heast_ui_76",
    "thanksgiving_heast_ui_78", "thanksgiving_heast_ui_79",
    "thanksgiving_heast_ui_80", "thanksgiving_heast_ui_116",
    "thanksgiving_heast_ui_117", "thanksgiving_heast_ui_119",
]

# (first_type, sub_type) -> mail_conf key = first*1000 + sub
MAIL_KEYS = [
    (20, 111), (20, 112), (20, 144), (20, 145),
    (20, 130), (20, 131), (20, 132), (20, 137),
    (40, 32), (40, 33),
]


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _read(name: str) -> str:
    return (TMP / (name + ".lua")).read_text("utf-8", errors="replace")


def _table_of(slot):
    """parse_lua_data returns per-slot dict/list; return the first numeric
    container (list or dict) of the chunk."""
    if isinstance(slot, list):
        return slot
    if isinstance(slot, dict):
        return slot
    return {}


def _num_dict(container) -> dict[int, dict]:
    out: dict[int, dict] = {}
    if isinstance(container, list):
        for i, r in enumerate(container, 1):
            if isinstance(r, dict):
                out[i] = r
        return out
    for k, r in (container or {}).items():
        if str(k).isdigit() and isinstance(r, dict):
            out[int(k)] = r
    return out


def build() -> dict:
    lang = LangEn()

    # ---- activity_prefab 2908001..2908004 --------------------------------
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    activities: dict[str, dict] = {}
    for aid in ACT_IDS:
        pr = prefab.get(aid) or prefab.get(str(aid)) or {}
        assert pr, "activity_prefab %d missing" % aid
        assert _int(pr.get("activity_type")) == 2908, (aid, pr.get("activity_type"))
        activities[str(aid)] = {
            "id": aid, "activity_type": 2908,
            "name_key": pr.get("activity_name"),
            "name_en": str(lang.get(pr.get("activity_name")) or "").strip(),
            "slogan_key": pr.get("slogan"),
            "activity_icon": pr.get("activity_icon"),
            "main_icon_id": _int(pr.get("main_icon_id")),
            "priority": _int(pr.get("priority")),
            "duration": [int(x) for x in (pr.get("duration") or [])],
            "calendar_color": pr.get("calendar_color"),
        }
    assert activities["2908001"]["name_en"] == "Harvest Festival"
    assert activities["2908001"]["activity_icon"] == "activity_icon_2908001"
    assert activities["2908001"]["duration"] == [86400, 86400]
    assert activities["2908002"]["activity_icon"] == "activity_icon_2908002"
    assert activities["2908003"]["activity_icon"] == "activity_icon_2908003"
    assert activities["2908004"]["activity_icon"] == "activity_icon_2908004"
    assert activities["2908001"]["slogan_key"] == "thanksgiving_heast_ui_71"

    # ---- thanksgiving_feast_config (BuildMeta sustain_time 3600) ----------
    fc_text = _read("game_config_default_thanksgiving_feast_config")
    assert "sustain_time = 3600" in fc_text
    fcfg = G.parse_lua_data("game_config_default_thanksgiving_feast_config")["slot1"]
    fcfg_ids = [_int(r.get("activity_id")) for r in fcfg if isinstance(r, dict)]
    assert fcfg_ids == ACT_IDS, fcfg_ids
    fcfg_out = {str(a): {"activity_id": a, "sustain_time": 3600} for a in ACT_IDS}

    # ---- thanksgiving_feast base ------------------------------------------
    base = G.parse_lua_data("game_config_default_thanksgiving_feast")["slot0"]
    assert isinstance(base, list) and base and _int(base[0].get("board_march_limit")) == 6
    board_march_limit = 6

    # ---- thanksgiving_feast_build (12 rows) -------------------------------
    ac_cfg = json.loads((ROOT / "tools" / "alliance_building_config.json").read_text("utf-8"))
    ab_conf = ac_cfg.get("conf") or {}
    brows = G.parse_lua_data("game_config_default_thanksgiving_feast_build")["slot2"]
    assert isinstance(brows, list) and len(brows) == 12, len(brows)
    builds: dict[str, dict] = {}
    per_act: dict[int, int] = {}
    for r in brows:
        bid = _int(r.get("alliance_build_id"))
        aid = _int(r.get("activity_id"))
        assert bid in BUILD_IDS and aid in ACT_IDS, (bid, aid)
        per_act[aid] = per_act.get(aid, 0) + 1
        tier = per_act[aid]
        cond = ab_conf.get(str(bid)) or {}
        raw_rank = [_int(x) for x in (r.get("ranking") or [])]
        assert raw_rank, (bid, r.get("ranking"))
        ranking = [raw_rank[0], raw_rank[-1]]
        assert _int(cond.get("map_obj")) == 41 + tier, (bid, tier, cond.get("map_obj"))
        assert _int(cond.get("limit_group")) == 5
        assert _int(cond.get("type_quantity")) == 0
        uc = [_int(x) for x in (cond.get("unlock_condition") or [])]
        assert uc == [72, aid, ranking[0], ranking[1]], (bid, uc, ranking)
        builds[str(bid)] = {
            "alliance_build_id": bid, "activity_id": aid, "tier": tier,
            "map_obj": _int(cond.get("map_obj")),
            "name_key": r.get("name"),
            "name_en": str(lang.get(r.get("name")) or "").strip(),
            "des_key": r.get("des"), "des_en": str(lang.get(r.get("des")) or "").strip(),
            "ranking": ranking,
            "alliance_build_id_conf": bid,
            "board_number": [_int(x) for x in (r.get("board_number") or [])],
            "faq_board": [_int(x) for x in (r.get("faq_board") or [])],
            "reward_show": [_int(x) for x in (r.get("reward_show") or [])],
            "prefab_bg": r.get("build_bg"),
            "feast_banner": r.get("feast_banner"),
            "max_hp": _int(cond.get("max_hp"), 999999),
        }
    assert per_act == {a: 3 for a in ACT_IDS}, per_act
    for a in ACT_IDS:
        tiers = sorted((b for b in builds.values() if b["activity_id"] == a), key=lambda x: x["tier"])
        assert [t["ranking"] for t in tiers] == [[4, 10], [2, 3], [1, 1]], (a, [t["ranking"] for t in tiers])
    assert builds["9"]["name_en"] == "Banquet Pavilion"
    assert builds["10"]["name_en"] == "Celebration Square"
    assert builds["11"]["name_en"] == "Feastmaster's Hall"
    assert builds["9"]["map_obj"] == 42 and builds["10"]["map_obj"] == 43 and builds["11"]["map_obj"] == 44

    # ---- thanksgiving_feast_gift (16 groups, BuildMeta defaults) ----------
    gtext = _read("game_config_default_thanksgiving_feast_gift")
    m = re.search(r"ConfigMeta\.BuildMeta\(slot2, \{(.*?)\}\)", gtext, re.S)
    assert m, "gift BuildMeta missing"
    bm = m.group(1)
    da = re.search(r"activity_id = (\d+)", bm)
    dc = re.search(r"condition = \{\s*(\d+),\s*(\d+),\s*(\d+)", bm)
    assert da and dc and int(da.group(1)) == 2908004
    default_cond = [int(dc.group(1)), int(dc.group(2)), int(dc.group(3))]
    assert default_cond == [24, 449, 99999], default_cond
    grows = G.parse_lua_data("game_config_default_thanksgiving_feast_gift")["slot2"]
    assert isinstance(grows, list) and len(grows) == 16, len(grows)
    gift_groups: list[dict] = []
    for i, r in enumerate(grows, 1):
        aid = _int(r.get("activity_id"), 0) or 2908004
        cond = [_int(x) for x in (r.get("condition") or [])] or list(default_cond)
        grp = [_int(x) for x in (r.get("group") or [])]
        assert len(grp) == 4 and cond[0] in (23, 24) and len(cond) == 3, (i, grp, cond)
        gift_groups.append({"idx": i, "activity_id": aid, "group": grp, "condition": cond})
    assert [g["group"][0] for g in gift_groups] == [
        290800101, 290800105, 290800109, 290800113, 290800117,
        290800209, 290800301, 290800305, 290800309, 290800313, 290800317,
        290800401, 290800405, 290800409, 290800413, 290800417]
    assert gift_groups[0]["condition"] == [24, 1, 154]
    assert gift_groups[5]["condition"] == [23, 251, 999999]
    assert gift_groups[15]["activity_id"] == 2908004 and gift_groups[15]["condition"] == [24, 449, 99999]

    # ---- thanksgiving_feast_gift_board (72 gifts) -------------------------
    gbraw = G.parse_lua_data("game_config_default_thanksgiving_feast_gift_board")["slot2"]
    gbd = _num_dict(gbraw)
    assert len(gbd) == 72, len(gbd)
    gift_board: dict[str, dict] = {}
    for gid, r in sorted(gbd.items()):
        brd = [_int(x) for x in (r.get("board") or [])]
        assert len(brd) == 2 and brd[0] > 0 and brd[1] > 0, (gid, brd)
        gift_board[str(gid)] = {
            "gift_id": gid, "board": brd,
            "payment_id": _int(r.get("payment_id")),
            "purchase_num": _int(r.get("purchase_num"), 1),
            "gift_name_key": r.get("gift_name"),
            "gift_name_en": str(lang.get(r.get("gift_name")) or "").strip(),
            "effect_quality": _int(r.get("effect_quality")),
            "discount": [str(x) for x in (r.get("discount") or [])],
            "gift_reward_c": _pairs(r.get("gift_reward_c")),
        }
    assert gift_board["290800101"]["board"] == [6, 1]
    assert gift_board["290800101"]["payment_id"] == 110499 and gift_board["290800101"]["purchase_num"] == 5
    assert gift_board["290800102"]["board"] == [7, 1]
    assert gift_board["290800103"]["board"] == [8, 1]
    assert gift_board["290800104"]["board"] == [8, 2]
    all_group_gifts = [g for gg in gift_groups for g in gg["group"]]
    assert all(str(g) in gift_board for g in all_group_gifts), "gift group id missing in gift_board"

    # ---- thanksgiving_feast_board (36 boards) -----------------------------
    braw = G.parse_lua_data("game_config_default_thanksgiving_feast_board")["slot2"]
    boards: dict[int, dict] = {}
    lst = braw.get("_list") or []
    for i, r in enumerate(lst, 1):
        boards[i] = r
    for k, r in braw.items():
        if str(k).isdigit():
            boards[int(k)] = r
    assert len(boards) == 36 and sorted(boards) == list(range(1, 28)) + list(range(30, 39)), sorted(boards)
    boards_out: dict[str, dict] = {}
    for bid, r in sorted(boards.items()):
        rates = r.get("luck_reward") or []
        boards_out[str(bid)] = {
            "board_id": bid,
            "name_key": r.get("name"),
            "name_en": str(lang.get(r.get("name")) or "").strip(),
            "des_key": r.get("des"),
            "board_quality": _int(r.get("board_quality")),
            "drop_conf_id": _int(r.get("drop_conf_id")),
            "luck_reward": _pairs(rates),
            "prefab_name": r.get("prefab_name"),
            "order": _int(r.get("order")),
            "prompt": str(r.get("prompt") or ""),
        }
    assert boards_out["1"]["name_en"] == "Rustic Table" and boards_out["1"]["board_quality"] == 1
    assert boards_out["2"]["name_en"] == "Classic Table" and boards_out["2"]["board_quality"] == 2
    assert boards_out["3"]["name_en"] == "Elegant Table" and boards_out["3"]["board_quality"] == 3
    assert boards_out["4"]["name_en"] == "Lavish Table" and boards_out["4"]["board_quality"] == 4
    assert boards_out["6"]["prefab_name"] == "feast_02" and boards_out["8"]["board_quality"] == 4
    assert all(boards_out[str(i)]["drop_conf_id"] in (800937, 800938, 800939, 800940)
               for i in list(range(1, 10)))

    # ---- thanksgiving_feast_system_board (37 rounds) ----------------------
    srows = G.parse_lua_data("game_config_default_thanksgiving_feast_system_board")["slot2"]
    assert isinstance(srows, list) and len(srows) == 37, len(srows)
    sys_board: list[dict] = []
    for i, r in enumerate(srows):
        per: dict[str, list] = {}
        for bid in BUILD_IDS:
            v = r.get("alliance_build_%d" % bid)
            if v:
                pairs = [_int(x) for x in v]
                assert len(pairs) % 2 == 0
                per[str(bid)] = [[pairs[j], pairs[j + 1]] for j in range(0, len(pairs), 2)]
        sys_board.append({"round": i + 1, "send_time": _int(r.get("send_time")), "builds": per})
    assert sys_board[0]["send_time"] == 1 and sys_board[0]["builds"]["11"] == [[9, 3]]
    assert sys_board[36]["send_time"] == 3600 and sys_board[36]["builds"]["11"] == [[1, 1], [2, 2], [3, 1], [4, 1]]
    assert [x["send_time"] for x in sys_board] == sorted(x["send_time"] for x in sys_board)

    # ---- drop_conf 800937..800940 -----------------------------------------
    dconf = G.parse_lua_data("game_config_default_drop_conf")["slot2"]
    drops: dict[str, dict] = {}
    for did in (800937, 800938, 800939, 800940):
        r = dconf.get(did) or dconf.get(str(did)) or {}
        assert r, "drop_conf %d missing" % did
        flat = [_int(x) for x in (r.get("rates") or [])]
        assert len(flat) % 3 == 0 and flat, (did, flat)
        rates = [[flat[j], flat[j + 1], flat[j + 2]] for j in range(0, len(flat), 3)]
        assert sum(x[2] for x in rates) == 10000, (did, sum(x[2] for x in rates))
        drops[str(did)] = {"drop_id": did, "rates": rates, "type": _int(r.get("type"))}
    assert drops["800937"]["rates"][0] == [500240, 1, 200]

    # ---- mails -------------------------------------------------------------
    mconf = G.parse_lua_data("game_config_default_mail_conf")["slot1"]
    mc20 = G.parse_lua_data("game_config_default_mail_content_2000000").get("slot2") or {}
    mc40 = G.parse_lua_data("game_config_default_mail_content_4000000").get("slot2") or {}
    mails: dict[str, dict] = {}
    for first, sub in MAIL_KEYS:
        tpl = first * 1000 + sub
        cr = mconf.get(tpl) or mconf.get(str(tpl)) or {}
        assert cr, "mail_conf %d missing" % tpl
        assert _int(cr.get("subType")) == sub and _int(cr.get("type")) == first, (tpl, cr)
        cont_src = mc20 if first == 20 else mc40
        key = tpl * 100 + 1
        cont = cont_src.get(key) or cont_src.get(str(key)) or {}
        assert cont, "mail_content %d missing" % key
        assert _int(cont.get("subType")) == sub, (key, cont.get("subType"))
        tk, ck = cont.get("title"), cont.get("cdes1")
        mails[str(sub)] = {
            "template_id": tpl, "first_type": first, "sub_type": sub,
            "life": _int(cr.get("life")),
            "content_key": key, "title_key": tk, "text_key": ck,
            "title_en": str(lang.get(tk) or ""), "text_en": str(lang.get(ck) or ""),
        }
    assert mails["111"]["template_id"] == 20111 and mails["111"]["title_key"] == "thanksgiving_heast_ui_70"
    assert mails["112"]["template_id"] == 20112 and mails["112"]["text_key"] == "thanksgiving_heast_ui_75"
    assert mails["144"]["template_id"] == 20144 and mails["112"]["life"] == 0 and mails["144"]["life"] == 604800
    assert mails["130"]["template_id"] == 20130 and mails["130"]["text_key"] == "thanksgiving_heast_ui_116"
    assert mails["32"]["template_id"] == 40032 and mails["32"]["first_type"] == 40
    assert mails["32"]["title_key"] == "thanksgiving_heast_ui_76"
    assert mails["32"]["text_key"] == "thanksgiving_heast_ui_78"
    assert mails["33"]["template_id"] == 40033 and mails["33"]["text_key"] == "thanksgiving_heast_ui_80"
    assert all(v["title_en"] and v["text_en"] for v in mails.values())

    # ---- errors ------------------------------------------------------------
    elua = _read("game_proto_errcode")
    emap = {int(v): k for k, v in re.findall(r"(err_thanksgiving_feast_[a-z0-9_]+) = (\d+)", elua)}
    assert emap == ERROR_CODES, (emap, ERROR_CODES)
    errors = {str(c): n for c, n in sorted(ERROR_CODES.items())}

    # ---- texts -------------------------------------------------------------
    text_keys = set(MAIL_TEXT_KEYS)
    for b in builds.values():
        text_keys.add(b["name_key"]); text_keys.add(b["des_key"])
    for v in boards_out.values():
        text_keys.add(v["name_key"])
    for aid in ACT_IDS:
        text_keys.add(activities[str(aid)]["name_key"])
    text_keys.update({"thanksgiving_heast_ui_1", "thanksgiving_heast_ui_71",
                      "thanksgiving_heast_ui_10", "thanksgiving_heast_ui_22",
                      "thanksgiving_heast_ui_50", "thanksgiving_heast_ui_52",
                      "thanksgiving_heast_ui_61", "thanksgiving_heast_ui_63",
                      "thanksgiving_heast_ui_114"})
    texts = {k: str(lang.get(k) or "") for k in sorted(text_keys)}
    assert all(texts.values()), [k for k, v in texts.items() if not v]
    assert texts["thanksgiving_heast_ui_3"] == "Banquet Pavilion"
    assert texts["thanksgiving_heast_ui_5"] == "Feastmaster's Hall"
    assert texts["thanksgiving_heast_ui_10"].startswith("The top <color=#bf6c12>10</color> Alliances")

    # ---- items -------------------------------------------------------------
    icslot = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_ids: set[int] = set()
    for d in drops.values():
        for iid, _cnt, _w in d["rates"]:
            item_ids.add(iid)
    for v in boards_out.values():
        item_ids.update(p[0] for p in v["luck_reward"])
    item_ids.update([510001, 510003, 510000, 500220, 500240])
    items: dict[str, dict] = {}
    for iid in sorted(item_ids):
        ir = icslot.get(iid) or icslot.get(str(iid)) or {}
        nk = ir.get("name") or ("item_name_%d" % iid)
        items[str(iid)] = {"name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                           "in_item_config": bool(ir), "use_type": _int(ir.get("use_type"))}
    assert items["500240"]["name_en"] == "Essence Stones"
    assert items["200103"]["name_en"] == "1h General Speedup"
    assert items["500220"]["name_en"] == "Mythic General Hero Shard"
    assert items["600024"]["name_en"] == "Charm Design"

    return {
        "activities": {str(a): activities[str(a)] for a in ACT_IDS},
        "menu_ids": {str(a): m for a, m in zip(ACT_IDS, MENU_IDS)},
        "feast_config": fcfg_out,
        "config": {"board_march_limit": board_march_limit, "sustain_time": 3600},
        "builds": builds,
        "gift_groups": gift_groups,
        "gift_board": gift_board,
        "boards": boards_out,
        "system_board": sys_board,
        "drops": drops,
        "mails": mails,
        "errors": errors,
        "protocols": PROTOCOLS,
        "items": items,
        "texts": texts,
        "schedule": {
            "cycle_days": 28, "offset_days": 25,
            "stage_offsets": [0, 86400, 172800, 172800 + 21600],
            "auto_start_before_stage3_sec": 60,
            "extra_table_seconds": 86400,
            "estimated": True,
        },
        "sources": {
            "configs": "activity_prefab 2908001..4, thanksgiving_feast_config, thanksgiving_feast, thanksgiving_feast_build, thanksgiving_feast_gift, thanksgiving_feast_gift_board, thanksgiving_feast_board, thanksgiving_feast_system_board, drop_conf 800937..800940, mail_conf + mail_content_2000000/4000000, errcode err_thanksgiving_feast_*",
            "client": "ThanksgivingCtrl / ThanksgivingRead / ThanksgivingHelper, WorldAllianceTablePopupView, MapAllianceFeastData, MapDinnerTableData, ThanksgivingFeast_ActivityData, WorldMapAllianceFeastItem, MapBanquetMarchData, MailHelper",
            "schedule": "estimated: 28-day cycle offset 25 (cycle day 26 00:00 UTC) -> stage_ts [day26 00:00 preview, day27 00:00 open, day28 00:00 display/doing, day28 06:00 end]; variant = cycle_index % 4 paired with menu 2906001..2906004; default unreserved start 23:59:00 = stage_ts[3]-60; system rounds from system_board send_time seconds after feast start; extra courses last up to 24h",
        },
    }


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    print("wrote", OUT, len(out.encode("utf-8")), "bytes; activities", len(cfg["activities"]),
          "builds", len(cfg["builds"]), "gift_groups", len(cfg["gift_groups"]),
          "gifts", len(cfg["gift_board"]), "boards", len(cfg["boards"]),
          "system_rounds", len(cfg["system_board"]), "drops", len(cfg["drops"]),
          "mails", len(cfg["mails"]), "errors", len(cfg["errors"]),
          "protocols", len(cfg["protocols"]), "items", len(cfg["items"]),
          "texts", len(cfg["texts"]))


if __name__ == "__main__":
    main()
