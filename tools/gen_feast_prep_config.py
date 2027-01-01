"""Generate tools/feast_prep_config.json from client v1.35.46 configs.

Harvest Festival family: Thanksgiving Cooking (activity_type 2907, ids
2907001..2907004) with its paired Feast Preparation / Menu event
(activity_type 2906, ids 2906001..2906004).

Client sources (decompiled config + Lua evidence):
  * activity_prefab[2907001..2907004]: activity_type 2907, duration
    [604800, 0] = 7 days, calendar desc/names per theme.
  * activity_prefab[2906001..2906004]: activity_type 2906, duration
    [604800, 172800] = 7 days active + 2 days settlement.
  * thanksgiving_cook_config (BuildMeta defaults request_time 50,
    exchange_limit 1, countdown_remaining 0, quit_return_mail 10155,
    change_mail 10274, hint_mail 0, quit_reward_mail 10273): per activity
    use_item bag (620132/620169/620215/620259), gift_item ingredient list,
    additional_change_item [use_item, 100095, 1], show_give_person/alliance.
  * thanksgiving_cook_mail: 2907001 mails 10030 (change/quit reward/quit
    return).
  * thanksgiving_cook_food: 24 foods (6 per activity) with from_item_id
    ingredient costs, pointer_speed, spine, icon, valid_area_params,
    alignment, order.
  * thanksgiving_cook_ingredient: 48 ingredients (12 per activity) with
    give_person/give_alliance points and change_num 20 -> 100095 x1.
  * item_config: bag items use_type 2 + result_condition drop ids
    800719 (Gourmet Bag 620132), 800736 (Ingredient Bag 620169),
    800748 (Feast Bag 620215), 800755 (Aurora Gourmet Pack 620259);
    drop_conf rates give the random ingredient.
  * thanksgiving_menu_config (BuildMeta defaults alliance_reward_mail
    10202, alliancerank_num 50, daily_chest_point 2500, point 125000,
    person_reward_mail 10201, change_mail 10203, countdown_remaining
    21600, hint_mail 10204, personrank_num 200, daily_chest_reward_mail
    10205, daily_chest_reward [500220x2, 500240x3, 200104x1],
    preview_reward [100003x1]): per activity person_res/alliance_res,
    point_reward, preview_special_show, rank_show, overrides (2906002:
    point 0, preview_reward [], rank_show [302573,101]).
  * thanksgiving_menu_order (BuildMeta defaults activity_id 2906004,
    quality 5, person_point 40, alliance_point 40, limit 9999, order 6):
    24 dishes (6 per activity) with need [dish_item, 1] and name/desc.
  * thanksgiving_menu_food (BuildMeta defaults activity_id 2906004,
    change [100095, 4]): dish item id -> menu dish row id.
  * thanksgiving_menu_urgent (96 rows = 16 groups x 6 days) +
    thanksgiving_menu_urgent_random (101..104 -> activity, random weights
    over relative groups 1..4).
  * thanksgiving_menu_rank: 62 rows (person type 1 / alliance type 2
    rank bands + rewards + rewards_client).
  * mail_conf: life / subType for the mail templates above.
  * English client language table for names, descriptions and rule text.

Schedule (estimated): 28-day cycle anchored to the natural account opening
UTC midnight, offset 19 -> cycle days 20..26 active (cook + menu doing,
604800 s), menu settlement days 27..28 (172800 s); preview/forecast is the
first day of the active window (preview_end = start + 1 day); variant =
cycle_index % 4 -> 001..004 (Thanksgiving, Children's Day 2024,
Anniversary 2025, Music Festival 2025).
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

OUT = ROOT / "tools" / "feast_prep_config.json"
TMP = G.TMP_LUA

COOK_IDS = [2907001, 2907002, 2907003, 2907004]
MENU_IDS = [2906001, 2906002, 2906003, 2906004]
THEMES = ["thanksgiving", "children", "anniversary", "music"]

ERRORS = {
    11841: "err_thanksgiving_menu_no_dishes_conf",
    11842: "err_thanksgiving_menu_conf_err",
    11843: "err_thanksgiving_menu_no_alliance_id",
    11844: "err_thanksgiving_menu_already_take_daily_chest",
    11845: "err_thanksgiving_menu_not_enough_daily_integral",
    11846: "err_thanksgiving_menu_already_take_preview_reward",
    11847: "err_thanksgiving_menu_no_preview_reward",
    11901: "err_thanksgiving_cooking_conf_not_exist",
    11902: "err_thanksgiving_cooking_food_conf_not_exist",
    11903: "err_thanksgiving_cooking_type_error",
    11904: "err_thanksgiving_cooking_no_unlock_adept",
    11905: "err_thanksgiving_cooking_cost_conf_error",
    11906: "err_thanksgiving_cooking_exchange_in_progress",
    11907: "err_thanksgiving_cooking_exchange_no_alliance",
    11908: "err_thanksgiving_cooking_exchange_conf_not_exist",
    11909: "err_thanksgiving_cooking_exchange_no_in_progress",
    11910: "err_thanksgiving_cooking_exchange_no_finish",
    11911: "err_thanksgiving_cooking_already_submit_exchange",
    11912: "err_thanksgiving_cooking_exchange_no_exist",
    11913: "err_thanksgiving_cooking_exchange_self",
    11914: "err_thanksgiving_cooking_exchange_above_limit",
    11915: "err_thanksgiving_cooking_submit_nums_error",
    11916: "err_thanksgiving_cooking_submit_nums_above_limit",
    11917: "err_thanksgiving_cooking_apply_above_limit",
    11918: "err_thanksgiving_cooking_apply_nums_above_limit",
    11919: "err_thanksgiving_cooking_apply_no_in_progress",
    11920: "err_thanksgiving_cooking_apply_self",
    11921: "err_thanksgiving_cooking_apply_no_alliance",
    11922: "err_thanksgiving_cooking_apply_no_finish",
}

PROTOCOLS = {
    "req_thanksgiving_cooking_tiro": 15651,
    "req_thanksgiving_cooking_adept": 15652,
    "req_thanksgiving_cooking_submit_exchange": 15653,
    "req_thanksgiving_cooking_cancel_exchange": 15654,
    "req_thanksgiving_cooking_exchange": 15655,
    "req_thanksgiving_cooking_get_exchange": 15656,
    "req_thanksgiving_cooking_exchange_lst": 15657,
    "req_thanksgiving_cooking_watch_exchange_lst_nums": 15658,
    "req_thanksgiving_cooking_watch_exchange_lst_nums_rsp": 15659,
    "req_thanksgiving_cooking_apply_food": 15660,
    "req_thanksgiving_cooking_cancel_apply": 15661,
    "req_thanksgiving_cooking_give_food": 15662,
    "req_thanksgiving_cooking_get_apply_food": 15663,
    "req_thanksgiving_cooking_apply_food_lst": 15664,
    "req_thanksgiving_cooking_watch_apply_lst_nums": 15665,
    "req_thanksgiving_cooking_watch_apply_lst_nums_rsp": 15666,
    "notify_thanksgiving_cooking_info": 15670,
    "notify_thanksgiving_cooking_exchange_update": 15671,
    "notify_thanksgiving_cooking_exchange_lst_nums_update": 15672,
    "notify_thanksgiving_cooking_apply_update": 15673,
    "notify_thanksgiving_cooking_apply_lst_nums_update": 15674,
    "req_thanksgiving_menu_submit_dishes": 15621,
    "req_thanksgiving_menu_rank": 15622,
    "req_thanksgiving_menu_self_rank": 15623,
    "req_thanksgiving_menu_get_bind_alliance_info": 15624,
    "req_thanksgiving_menu_take_daily_chest": 15625,
    "req_thanksgiving_menu_take_preview_reward": 15626,
    "notify_thanksgiving_menu_activity_info": 15635,
    "notify_thanksgiving_menu_stage_change": 15636,
    "req_cheat_thanksgiving_menu_add_integral": 14016,
    "req_cheat_thanksgiving_menu_add_alliace_integral": 14017,
}

TEXT_KEYS = [
    "thanksgiving_cook_ui_06", "thanksgiving_cook_ui_08", "thanksgiving_cook_ui_09",
    "thanksgiving_cook_ui_10", "thanksgiving_cook_ui_11", "thanksgiving_cook_ui_35",
    "thanksgiving_cook_ui_42", "thanksgiving_cook_ui_43", "thanksgiving_cook_ui_47",
    "thanksgiving_cook_ui_49", "thanksgiving_cook_ui_52", "thanksgiving_cook_ui_57",
    "thanksgiving_cook_ui_61", "thanksgiving_cook_ui_62", "thanksgiving_cook_ui_66",
    "thanksgiving_cook_ui_72", "thanksgiving_cook_ui_82", "thanksgiving_cook_ui_87",
    "thanksgiving_cook_ui_88", "thanksgiving_cook_ui_95", "thanksgiving_cook_ui_103",
    "thanksgiving_cook_ui_108",
    "thanksgiving_menu_ui_20", "thanksgiving_menu_ui_21", "thanksgiving_menu_ui_22",
    "thanksgiving_menu_ui_23", "thanksgiving_menu_ui_24", "thanksgiving_menu_ui_25",
    "thanksgiving_menu_ui_26", "thanksgiving_menu_ui_30", "thanksgiving_menu_ui_31",
    "thanksgiving_menu_ui_32", "thanksgiving_menu_ui_36", "thanksgiving_menu_ui_40",
    "thanksgiving_menu_ui_41", "thanksgiving_menu_ui_42", "thanksgiving_menu_ui_43",
    "thanksgiving_menu_ui_44", "thanksgiving_menu_ui_47", "thanksgiving_menu_ui_49",
    "thanksgiving_menu_ui_50", "thanksgiving_menu_ui_52", "thanksgiving_menu_ui_54",
    "thanksgiving_menu_ui_55", "thanksgiving_menu_ui_56", "thanksgiving_menu_ui_57",
    "thanksgiving_menu_ui_60", "thanksgiving_menu_ui_68",
]


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            try:
                out.append([int(flat[i]), int(flat[i + 1])])
            except (TypeError, ValueError):
                continue
    return out


def _load(name: str):
    """Parse slotN tables + BuildMeta defaults; return (target_rows, refs, defaults)."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
    target = None
    defaults: dict = {}
    bm = re.search(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text)
    if bm:
        target = bm.group(1)
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], refs)
    if target is None:
        target = "slot2" if "slot2" in refs else "slot1"
    slot = refs.get(target)
    rows: list[tuple] = []
    if isinstance(slot, list):
        for i, v in enumerate(slot):
            if isinstance(v, dict):
                rows.append((i, v))
            elif isinstance(v, list) and not v:
                rows.append((i, {}))
    elif isinstance(slot, dict):
        for k, v in slot.items():
            if k == "_list":
                continue
            if isinstance(v, dict):
                rows.append((k, v))
            elif isinstance(v, list) and not v:
                rows.append((k, {}))
        for i, v in enumerate(slot.get("_list") or []):
            if isinstance(v, dict):
                rows.append(("_list%d" % i, v))
    for _, r in rows:
        if isinstance(r, dict):
            for dk, dv in defaults.items():
                if dk not in r or r[dk] is None:
                    r[dk] = json.loads(json.dumps(dv)) if isinstance(dv, (list, dict)) else dv
    return rows, refs, defaults


def _load_return_table(name: str) -> list:
    """Parse a config file whose entire body is `return { ... }`."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^return\s*\{", text)
    if not m:
        return []
    pos = text.find("{", m.start())
    end = G._balanced(text, pos)
    val = G._parse_table_value(text[pos + 1:end], {})
    return [v for v in (val.values() if isinstance(val, dict) else val) if isinstance(v, dict)]


def _clean_str(s) -> str:
    return str(s or "").replace("\r", "").strip()


def build() -> dict:
    lang = LangEn()

    # ---------------- activity_prefab
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    p_cook = {}
    p_menu = {}
    for i, aid in enumerate(COOK_IDS):
        r = prefab.get(aid)
        if not isinstance(r, dict):
            raise SystemExit("activity_prefab missing %s" % aid)
        nk, dk = r.get("activity_name"), r.get("calendar_desc")
        p_cook[aid] = {
            "variant": i, "theme": THEMES[i], "id": aid,
            "activity_type": _int(r.get("activity_type")), "name_key": nk,
            "name_en": _clean_str(lang.get(nk)), "desc_key": dk,
            "desc_en": _clean_str(lang.get(dk)),
            "activity_icon": r.get("activity_icon"), "main_icon_id": _int(r.get("main_icon_id")),
            "priority": _int(r.get("priority")), "duration": [int(x) for x in (r.get("duration") or [])],
            "calendar_show_rule": _int(r.get("calendar_show_rule")),
            "calendar_color": r.get("calendar_color"),
            "calendar_show_reward": [int(x) for x in (r.get("calendar_show_reward") or [])],
            "func_des": _int(r.get("func_des")),
        }
        if p_cook[aid]["activity_type"] != 2907:
            raise SystemExit("prefab type mismatch cook %s" % p_cook[aid]["activity_type"])
        if p_cook[aid]["duration"] != [604800, 0]:
            raise SystemExit("cook duration unexpected %r" % p_cook[aid]["duration"])
    for i, aid in enumerate(MENU_IDS):
        r = prefab.get(aid)
        if not isinstance(r, dict):
            raise SystemExit("activity_prefab missing %s" % aid)
        nk, dk = r.get("activity_name"), r.get("calendar_desc")
        p_menu[aid] = {
            "variant": i, "theme": THEMES[i], "id": aid,
            "activity_type": _int(r.get("activity_type")), "name_key": nk,
            "name_en": _clean_str(lang.get(nk)), "desc_key": dk,
            "desc_en": _clean_str(lang.get(dk)),
            "activity_icon": r.get("activity_icon"), "main_icon_id": _int(r.get("main_icon_id")),
            "priority": _int(r.get("priority")), "duration": [int(x) for x in (r.get("duration") or [])],
            "calendar_show_rule": _int(r.get("calendar_show_rule")),
            "calendar_color": r.get("calendar_color"),
            "calendar_show_reward": [int(x) for x in (r.get("calendar_show_reward") or [])],
            "func_des": _int(r.get("func_des")),
        }
        if p_menu[aid]["activity_type"] != 2906 or p_menu[aid]["duration"] != [604800, 172800]:
            raise SystemExit("prefab mismatch menu %s: %r / %r" % (aid, p_menu[aid]["activity_type"], p_menu[aid]["duration"]))

    # ---------------- item config / drops / resource names
    items_raw = G.parse_lua_data("game_config_default_item_config")["slot2"]
    drops_raw = G.parse_lua_data("game_config_default_drop_conf")["slot2"]

    # ---------------- thanksgiving_cook_config
    cook_rows, _ref, cook_defaults = _load("game_config_default_thanksgiving_cook_config")
    cook_cfg = {_int(r.get("activity_id")): r for _, r in cook_rows}
    if sorted(cook_cfg) != COOK_IDS:
        raise SystemExit("cook config ids mismatch %r" % sorted(cook_cfg))
    cook_mail_rows = _load_return_table("game_config_default_thanksgiving_cook_mail")
    cook_mail = {_int(r.get("activity_id")): r for r in cook_mail_rows}

    # ---------------- foods / ingredients
    food_rows, _fref, _fd = _load("game_config_default_thanksgiving_cook_food")
    ing_rows, _iref, _idf = _load("game_config_default_thanksgiving_cook_ingredient")
    if len(food_rows) != 24 or len(ing_rows) != 48:
        raise SystemExit("foods/ingredients count %d/%d" % (len(food_rows), len(ing_rows)))

    cooking = {}
    for aid in COOK_IDS:
        row = cook_cfg[aid]
        mail_cfg = cook_mail.get(aid) or {}
        use_item = _int(row.get("use_item"))
        gift_pairs = _pairs(row.get("gift_item"))
        if not gift_pairs:
            raise SystemExit("gift_item %s empty" % aid)
        add_change = [_int(x) for x in (row.get("additional_change_item") or [])]
        if len(add_change) != 3 or add_change[0] != use_item or add_change[1] != 100095 or add_change[2] != 1:
            raise SystemExit("additional_change_item mismatch %s: %r" % (aid, add_change))
        item_row = items_raw.get(use_item) or {}
        rc = item_row.get("result_condition") or []
        drop_id = _int(rc[0]) if rc else 0
        drop_row = drops_raw.get(drop_id) or {}
        flat = drop_row.get("rates") or []
        drop_pairs = []
        for i in range(0, len(flat) - 2, 3):
            try:
                drop_pairs.append([int(flat[i]), int(flat[i + 1]), int(flat[i + 2])])
            except (TypeError, ValueError):
                continue
        if len(drop_pairs) != 12 or any(p[1] != 1 or p[2] <= 0 for p in drop_pairs):
            raise SystemExit("bag drop unexpected for %s (%d): %r" % (aid, drop_id, drop_pairs))
        ingredients = []
        for _, ir in sorted(ing_rows, key=lambda kv: _int(kv[1].get("order"))):
            if _int(ir.get("activity_id")) != aid:
                continue
            change = [_int(x) for x in (ir.get("change") or [])]
            if len(change) != 2 or change[0] != 100095:
                raise SystemExit("ingredient change mismatch %r" % change)
            ingredients.append({
                "ingredient_item_id": _int(ir.get("ingredient_item_id")),
                "order": _int(ir.get("order")),
                "give_person": [_int(ir["give_person"][0]), _int(ir["give_person"][1])],
                "give_alliance": [_int(ir["give_alliance"][0]), _int(ir["give_alliance"][1])],
                "change_num": _int(ir.get("change_num")),
                "change": change,
            })
        foods = []
        for _, fr in sorted(food_rows, key=lambda kv: _int(kv[1].get("order"))):
            if _int(fr.get("activity_id")) != aid:
                continue
            cost = _pairs(fr.get("from_item_id"))
            if len(cost) != 3:
                raise SystemExit("food cost pairs %r" % cost)
            foods.append({
                "fooditem_id": _int(fr.get("fooditem_id")),
                "order": _int(fr.get("order")),
                "pointer_speed": _int(fr.get("pointer_speed")),
                "spine": fr.get("spine"),
                "icon_big": fr.get("icon_big"),
                "from_item_id": cost,
                "valid_area_params": [int(x) for x in (fr.get("valid_area_params") or [])],
                "alignment": _int(fr.get("alignment")),
                "alignment_offset": _int(fr.get("alignment_offset")),
                "sp_effect": bool(fr.get("sp_effect")),
            })
        if len(ingredients) != 12 or len(foods) != 6:
            raise SystemExit("activity %s ingredients %d foods %d" % (aid, len(ingredients), len(foods)))
        ing_ids = {x["ingredient_item_id"] for x in ingredients}
        for f in foods:
            for iid, _n in f["from_item_id"]:
                if iid not in ing_ids:
                    raise SystemExit("food %s uses foreign ingredient %s" % (f["fooditem_id"], iid))
        gift_ids = [g[0] for g in gift_pairs]
        if not set(gift_ids) <= ing_ids:
            raise SystemExit("gift_item has non-ingredient for %s" % aid)
        cfg = {
            "use_item": use_item, "use_item_icon": row.get("use_item_icon"),
            "reward_icon": row.get("reward_icon") or "",
            "additional_change_item": add_change,
            "gift_item": gift_pairs,
            "show_give_person": [_int(row["show_give_person"][0]), _int(row["show_give_person"][1])],
            "show_give_alliance": [_int(row["show_give_alliance"][0]), _int(row["show_give_alliance"][1])],
            "request_time": _int(row.get("request_time")),
            "exchange_limit": _int(row.get("exchange_limit")),
            "countdown_remaining": _int(row.get("countdown_remaining")),
            "change_mail": _int(row.get("change_mail")),
            "hint_mail": _int(row.get("hint_mail")),
            "quit_reward_mail": _int(row.get("quit_reward_mail")),
            "quit_return_mail": _int(row.get("quit_return_mail")),
            "food_change_100095": 4,
        }
        if mail_cfg:
            for k_src, k_dst in (("change_mail", "change_mail"), ("quit_reward_mail", "quit_reward_mail"),
                                 ("quit_return_mail", "quit_return_mail")):
                if _int(mail_cfg.get(k_src)):
                    cfg[k_dst] = _int(mail_cfg.get(k_src))
        cooking[str(aid)] = {
            "id": aid, "activity_type": 2907, "variant": p_cook[aid]["variant"],
            "theme": THEMES[p_cook[aid]["variant"]], "prefab": p_cook[aid],
            "config": cfg,
            "bag_drop": {"id": drop_id, "rates": drop_pairs},
            "foods": foods, "ingredients": ingredients,
        }

    # ---------------- menu config / dishes
    mcfg_rows, _mref, mcfg_defaults = _load("game_config_default_thanksgiving_menu_config")
    mcfg = {_int(r.get("activity_id")): r for _, r in mcfg_rows}
    if sorted(mcfg) != MENU_IDS:
        raise SystemExit("menu config ids mismatch %r" % sorted(mcfg))
    order_rows, _oref, _od = _load("game_config_default_thanksgiving_menu_order")
    mfood_rows, _mfref, mfood_defaults = _load("game_config_default_thanksgiving_menu_food")
    if len(order_rows) != 24 or len(mfood_rows) != 24:
        raise SystemExit("menu order/food rows %d/%d" % (len(order_rows), len(mfood_rows)))
    dish_change = [_int(x) for x in (mfood_defaults.get("change") or [])]
    if dish_change != [100095, 4]:
        raise SystemExit("menu_food change default mismatch %r" % dish_change)
    food_to_menu = {}
    for key, r in mfood_rows:
        did = _int(key)
        food_to_menu[_int(r.get("fooditem_id"))] = did
        if _int(r.get("activity_id")) != _int(mcfg_rows[0][1].get("activity_id")) and _int(r.get("activity_id")) != 2906004:
            # rows without activity_id inherit 2906004
            pass
    for did in range(1004001, 1004007):
        pass

    # urgent
    urgent_rows, _uref, _ud = _load("game_config_default_thanksgiving_menu_urgent")
    urgent_random_raw = G.parse_lua_data("game_config_default_thanksgiving_menu_urgent_random")["slot0"]
    if len(urgent_rows) != 96:
        raise SystemExit("urgent rows %d" % len(urgent_rows))

    # rank
    rank_rows, _rref, _rd = _load("game_config_default_thanksgiving_menu_rank")
    if len(rank_rows) != 62:
        raise SystemExit("rank rows %d" % len(rank_rows))

    menus = {}
    for i, aid in enumerate(MENU_IDS):
        row = mcfg[aid]
        cook_id = COOK_IDS[i]
        # dishes for this activity from menu_order
        dishes = []
        for did, r in sorted(order_rows, key=lambda kv: (_int(kv[1].get("order")), _int(kv[0]))):
            act = _int(r.get("activity_id"))
            if act != aid:
                continue
            need = _pairs(r.get("need"))
            if len(need) != 1:
                raise SystemExit("dish need %r" % need)
            food_id = need[0][0]
            if food_to_menu.get(food_id) != _int(did):
                raise SystemExit("menu food map mismatch dish %s food %s -> %r" % (did, food_id, food_to_menu.get(food_id)))
            nk, dk = r.get("name"), r.get("desc")
            dishes.append({
                "dishes_id": _int(did), "fooditem_id": food_id,
                "menu_food_row": food_to_menu[food_id],
                "order": _int(r.get("order")), "name_key": nk,
                "name_en": _clean_str(lang.get(nk) or (items_raw.get(food_id, {}) or {}).get("name")),
                "desc_key": dk, "desc_en": _clean_str(lang.get(dk)),
                "icon": r.get("icon"), "need": need,
                "person_point": _int(r.get("person_point")),
                "alliance_point": _int(r.get("alliance_point")),
                "limit": _int(r.get("limit")), "quality": _int(r.get("quality")),
            })
        if len(dishes) != 6:
            raise SystemExit("activity %s dishes %d" % (aid, len(dishes)))
        dish_ids = {d["dishes_id"] for d in dishes}
        food_ids = {d["fooditem_id"] for d in dishes}
        # verify dishes == cook activity food ids
        cook_food_ids = {f["fooditem_id"] for f in cooking[str(cook_id)]["foods"]}
        if food_ids != cook_food_ids:
            raise SystemExit("menu %s dishes food ids != cook %s foods: %r vs %r" % (aid, cook_id, food_ids, cook_food_ids))
        # urgent groups for this activity: rows whose dish ids belong to this activity
        groups: dict[int, dict] = {}
        for _, ur in urgent_rows:
            pairs = _pairs(ur.get("urgent_menu"))
            if pairs and pairs[0][0] in dish_ids:
                g = _int(ur.get("group"))
                d = _int(ur.get("day"))
                groups.setdefault(g, {})[d] = pairs
        if len(groups) != 4 or any(sorted(days) != [1, 2, 3, 4, 5, 6] for days in groups.values()):
            raise SystemExit("urgent groups for %s: %r" % (aid, {g: sorted(d) for g, d in groups.items()}))
        base_group = min(groups)
        for g in groups:
            if g not in range(base_group, base_group + 4):
                raise SystemExit("urgent group numbering gap %r" % sorted(groups))
        ur_row = None
        for k, v in (urgent_random_raw.items() if isinstance(urgent_random_raw, dict) else []):
            if isinstance(v, dict) and _int(v.get("activity_id")) == aid:
                ur_row = {"key": _int(k), "activity_id": aid, "base_group": base_group,
                          "random": _pairs(v.get("random"))}
        if not ur_row or sum(w for _, w in ur_row["random"]) != 10000:
            raise SystemExit("urgent random missing for %s: %r" % (aid, ur_row))
        # rank rows
        person, alliance = [], []
        for rid, rr in rank_rows:
            if _int(rr.get("activity_id")) != aid:
                continue
            sec = [int(x) for x in (rr.get("ranking_section") or [])]
            if len(sec) != 2:
                raise SystemExit("rank section %r" % sec)
            ent = {"id": _int(rid), "band": sec,
                   "rewards": _pairs(rr.get("rewards")),
                   "rewards_client": _pairs(rr.get("rewards_client"))}
            if _int(rr.get("type")) == 1:
                person.append(ent)
            elif _int(rr.get("type")) == 2:
                alliance.append(ent)
            else:
                raise SystemExit("rank type %r" % rr.get("type"))
        person.sort(key=lambda e: e["band"][0])
        alliance.sort(key=lambda e: e["band"][0])
        if not person or not alliance:
            raise SystemExit("rank bands for %s p=%d a=%d" % (aid, len(person), len(alliance)))
        pnum, anum = _int(row.get("personrank_num")), _int(row.get("alliancerank_num"))
        if not (person[-1]["band"][1] == pnum
                or (person[-1]["band"][1] == 999 and not person[-1]["rewards"])):
            raise SystemExit("rank band end mismatch %s person %r vs %r" % (aid, person[-1]["band"], pnum))
        if alliance[-1]["band"][1] != anum:
            raise SystemExit("rank band end mismatch %s alliance %r vs %r" % (aid, alliance[-1]["band"], anum))
        prev = None
        for e in person:
            if prev is not None and e["band"][0] != prev + 1:
                raise SystemExit("person rank band gap %s: %r -> %r" % (aid, prev, e["band"]))
            prev = e["band"][1]
        prev = None
        for e in alliance:
            if prev is not None and e["band"][0] != prev + 1:
                raise SystemExit("alliance rank band gap %s: %r -> %r" % (aid, prev, e["band"]))
            prev = e["band"][1]
        cfg = {
            "person_res": _int(row.get("person_res")), "alliance_res": _int(row.get("alliance_res")),
            "point": _int(row.get("point")), "point_reward": row.get("point_reward") or "",
            "preview_special_show": [int(x) for x in (row.get("preview_special_show") or [])],
            "rank_show": [int(x) for x in (row.get("rank_show") or [])],
            "preview_reward": _pairs(row.get("preview_reward")),
            "daily_chest_point": _int(row.get("daily_chest_point")),
            "daily_chest_reward": _pairs(row.get("daily_chest_reward")),
            "daily_chest_reward_mail": _int(row.get("daily_chest_reward_mail")),
            "person_reward_mail": _int(row.get("person_reward_mail")),
            "alliance_reward_mail": _int(row.get("alliance_reward_mail")),
            "change_mail": _int(row.get("change_mail")),
            "hint_mail": _int(row.get("hint_mail")),
            "personrank_num": _int(row.get("personrank_num")),
            "alliancerank_num": _int(row.get("alliancerank_num")),
            "countdown_remaining": _int(row.get("countdown_remaining")),
            "dish_change": dish_change,
        }
        if cfg["daily_chest_point"] != 2500 or cfg["person_reward_mail"] != 10201 \
                or cfg["alliance_reward_mail"] != 10202 or cfg["change_mail"] != 10203 \
                or cfg["hint_mail"] != 10204 or cfg["daily_chest_reward_mail"] != 10205:
            raise SystemExit("menu defaults mismatch %s: %r" % (aid, cfg))
        # urgency lookup summary: group -> day -> {dish: percent}
        menus[str(aid)] = {
            "id": aid, "activity_type": 2906, "variant": i, "theme": THEMES[i],
            "cook_id": cook_id, "prefab": p_menu[aid], "config": cfg,
            "dishes": dishes,
            "urgent_groups": {str(g): {str(d): v for d, v in sorted(days.items())} for g, days in sorted(groups.items())},
            "urgent_random": ur_row,
            "rank": {"person": person, "alliance": alliance},
        }

    # ---------------- mails
    mail_raw = G.parse_lua_data("game_config_default_mail_conf")["slot1"]
    mail_ids = sorted({10030, 10154, 10155, 10156, 10158, 10201, 10202, 10203, 10204, 10205, 10273, 10274})
    mails = {}
    for mid in mail_ids:
        rr = mail_raw.get(mid)
        if not isinstance(rr, dict):
            raise SystemExit("mail_conf missing %d" % mid)
        mails[str(mid)] = {"id": mid, "life": _int(rr.get("life")), "sub_type": _int(rr.get("subType"))}

    # ---------------- items
    item_ids = set()
    for cid in COOK_IDS:
        c = cooking[str(cid)]
        item_ids.add(c["config"]["use_item"])
        item_ids.update(f["fooditem_id"] for f in c["foods"])
        item_ids.update(i["ingredient_item_id"] for i in c["ingredients"])
    for mid in MENU_IDS:
        mc = menus[str(mid)]["config"]
        for rw in (mc["daily_chest_reward"], mc["preview_reward"]):
            item_ids.update(p[0] for p in rw)
        for band in menus[str(mid)]["rank"]["person"] + menus[str(mid)]["rank"]["alliance"]:
            item_ids.update(p[0] for p in band["rewards"])
    item_ids.update({100003, 100095, 200303, 200403, 200203, 500220, 500240, 200104})
    items = {}
    for iid in sorted(item_ids):
        ir = items_raw.get(iid) or {}
        nk = ir.get("name") or ("item_name_%d" % iid)
        nm = _clean_str(lang.get(nk)) or _clean_str(lang.get("item_name_%d" % iid))
        if nk and "||" in str(nk):
            base, num = str(nk).split("||", 1)
            tmpl = _clean_str(lang.get(base)) or ""
            nm = tmpl.replace("%<1>", num).replace("%{num1}", num).replace("%{num}", num) or nm
        if not nm or "%<" in nm:
            nm = _clean_str(lang.get("resource_name_%d" % iid)) or nm
        if iid == 101:
            nm = _clean_str(lang.get("resource_name_101")) or "Gems"
        items[str(iid)] = {"id": iid, "name_key": nk, "name_en": nm,
                           "desc_en": _clean_str(lang.get("item_desc_%d" % iid))[:400] if iid >= 620000 else "",
                           "icon": ir.get("icon"),
                           "use_type": _int(ir.get("use_type"))}

    texts = {}
    for k in TEXT_KEYS:
        v = lang.get(k)
        if v:
            texts[k] = _clean_str(v) if False else str(v).replace("\r", "").strip()

    cfg = {
        "meta": {
            "source": "client v1.35.46 configs (activity_prefab, thanksgiving_cook_config, thanksgiving_cook_food, thanksgiving_cook_ingredient, thanksgiving_cook_mail, thanksgiving_menu_config, thanksgiving_menu_food, thanksgiving_menu_order, thanksgiving_menu_urgent, thanksgiving_menu_urgent_random, thanksgiving_menu_rank, drop_conf, mail_conf, item_config) + English language table + ThanksgivingCookingCtrl/Helper/Read, ThanksgivingFeastPreparationCtrl/Helper/Read, ThanksgivingRead, ThanksgivingDefine Lua",
            "generator": "tools/gen_feast_prep_config.py",
            "feature": "Harvest Festival: Thanksgiving Cooking (activity_type 2907, 2907001..2907004) + Feast Preparation / Menu (activity_type 2906, 2906001..2906004)",
            "schedule_estimated": {
                "cycle_days": 28, "offset_days": 19, "active_days": 7,
                "preview_days": 1, "settlement_days": 2,
                "rule": "28-day cycle anchored to the natural account opening UTC midnight; offset 19 -> cycle days 20..26 active (604800 s; preview/forecast = first day, preview_end = start + 86400, doing until start + 7d), menu settlement days 27..28 (172800 s); variant = cycle_index % 4 -> 001..004 (thanksgiving, children, anniversary, music). Chosen to avoid day 1..8 and 16 init-push fixtures of existing tests.",
            },
            "urgent_rule": "dishes_group_id chosen per cycle from the activity urgent_random row (absolute group numbers with weights, e.g. 101 -> groups 1..4); urgent menu day = floor((utc_day(now) - utc_day(preview_start_ts)) / 86400) + 1 (client helper formula), clamped 1..6; an urgent dish multiplies both person and alliance points by percent/100 (25%).",
            "cook_rule": "tiro (beginner): type 1 success / 2 perfect; consumes from_item_id from backpack, grants 1 dish, perfect unlocks food_adept (Quick Cook); adept: requires food_adept, consumes nums x from_item_id, grants nums dishes. Ingredients come from opening bag items (use_item) which roll drop_conf tables. Conversion at end: bag -> 100095 x1, 20 ingredients -> 100095 x1, dish -> 100095 x4 (menu_food BuildMeta change).",
            "social_rule": "ingredient trade / request pools are persistent per activity; a single real account can create and cancel its own trade/request, while other accounts' entries only exist if another real account played (no NPC/fake entries).",
        },
        "errors": {str(k): v for k, v in sorted(ERRORS.items())},
        "protocols": PROTOCOLS,
        "schedule": {"cycle_days": 28, "offset_days": 19, "active_days": 7, "preview_days": 1, "settlement_days": 2},
        "cooking": {"ids": COOK_IDS, "activities": cooking},
        "menu": {"ids": MENU_IDS, "variants": menus},
        "mails": mails,
        "items": items,
        "texts": texts,
    }
    return cfg


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    ncook = len(cfg["cooking"]["activities"])
    nmenu = len(cfg["menu"]["variants"])
    nfood = sum(len(a["foods"]) for a in cfg["cooking"]["activities"].values())
    ning = sum(len(a["ingredients"]) for a in cfg["cooking"]["activities"].values())
    ndish = sum(len(m["dishes"]) for m in cfg["menu"]["variants"].values())
    nrank = sum(len(m["rank"]["person"]) + len(m["rank"]["alliance"]) for m in cfg["menu"]["variants"].values())
    print("wrote", OUT, len(out), "bytes; cook", ncook, "menu", nmenu, "foods", nfood,
          "ingredients", ning, "dishes", ndish, "rank", nrank, "items", len(cfg["items"]),
          "texts", len(cfg["texts"]))


if __name__ == "__main__":
    main()
