"""Generate tools/puzzle_config.json from client v1.35.46 Lua configs.

Tundra Album / Puzzle (permanent feature, `puzzle_config[1]`):

  * puzzle_config: unlock_condition [1,10,10,10] = Furnace 10,
    OpenServerDay 10, BattleFieldDay 10; currency 620261 (Recycle Tokens),
    request_num 3, give_num 5, use_limit 100, auto_puzzle 5, guide 200,
    gift_box [6270002,1, 6270003,5, 6270013,1], quit_alliance_mail 10325,
    auto_task 3, auto_tips 0, jump list, 5 emoji.
  * photo_theme_conf (16 themes): order, icon/name/task/banner keys,
    unlock_type 0 free / 1 LockCondition list (GardenGuideActivity [79],
    OpenServerWeekRange+Furnace+Building [49,4,99999, 1,19, 5,331,1],
    PetUnlock [73,55001], OpenServerDay [10,70], OpenServerWeekRange
    [49,12,999999], BattleFieldDay [11,225/323/365/274]), rewards,
    reward_buffs, rewards_attr.  Localized names from the client language
    table: 1 Rekindled Flames, 2 Song of Heroes, 3 Explore the World,
    4 Daybreak Island, 5 Tundra Alliance, 6 Battlefield Epic,
    7 Spectacular Adventures, 8 Divine Weapons, 9 The Labyrinth,
    10 Nature's Strength, 11 Crystalline Mysteries, 12 Ballad of Wind and
    Cold, 13 Infernal Power, 14 Prerogative of the Flame,
    15 Frostdragon Empire, 16 Kings of Combat.
  * puzzle_photo (144 = 16 themes x 9 scenes): simple_idx 1..9, model_id,
    order, reward pair, name/story/banner/icon keys.
  * puzzle_fragments (2211): photo_id, simple_idx, fragments_quality 1..5,
    order, rate 1, fragments_share 0 for 1-4 star (request/gift allowed) and
    1 for 5 star (not shareable), fragments_share_number [620261, 2/4/8/10]
    for 1-4 star, fragments_recycle_number [620261, 1/2/4/5/10], items list
    of packs that can drop it.
  * puzzle_box (68 = 17 pools x 4): pool photo_theme 0 = General,
    1..16 = Themed; type 1 ordinary pack (quality 3/4/5, num 4/5/6,
    normal_floors quality/weight pairs: Q5 [5,10,4,30,3,30,2,20,1,10],
    Q4 [4,10,3,20,2,40,1,30], Q3 [3,10,2,40,1,50]); type 2 Master Fragment
    (quality 5, num 1) guaranteed highest-star unowned fragment (highest-star
    owned when the pool is complete).
  * photo_album (95): fragment_progress thresholds 25..2211 (total fragment
    count), rewards_type 1 normal / 2 milestone, rewards flat pairs.
  * puzzle_photo_task (844): 55-59 tasks per theme, task_type, num, rule,
    des key, preconditions chain, task_unlock LockConditions, condition,
    jump, reward pair.
  * puzzle_shop (230101 group_condition [23,0,9999999999]), puzzle_shop_item
    (4): 6270003/60, 6270002/120, 6270001/250 (no limit), 6270004/2500
    limit_type 3 (monthly) limit_num 1; currency 620261.
  * puzzle_gift, puzzle_rule (8), puzzle_teach (8), puzzle_photo_model (16:
    9/12/15/18 tile templates, some with variant 4).
  * errcodes 40481..40546 (puzzle-specific validation/reward errors).

Run:  python -X utf8 tools/gen_puzzle_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
OUT = ROOT / "tools" / "puzzle_config.json"

THEME_NAMES_EN = {
    1: "Rekindled Flames", 2: "Song of Heroes", 3: "Explore the World",
    4: "Daybreak Island", 5: "Tundra Alliance", 6: "Battlefield Epic",
    7: "Spectacular Adventures", 8: "Divine Weapons", 9: "The Labyrinth",
    10: "Nature's Strength", 11: "Crystalline Mysteries",
    12: "Ballad of Wind and Cold", 13: "Infernal Power",
    14: "Prerogative of the Flame", 15: "Frostdragon Empire",
    16: "Kings of Combat",
}


def parse_config(name: str):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    refs = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
    defaults = {}
    bm = re.search(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text)
    if bm:
        bpos = bm.end()
        if bpos < len(text) and text[bpos] == "{":
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], refs)
    table = None
    for key in ("slot2", "slot1", "slot0"):
        if key in refs:
            table = refs[key]
            break
    return table, defaults, refs


def rows(name: str):
    table, defaults, _ = parse_config(name)
    out = []
    if isinstance(table, dict):
        for k, v in table.items():
            if not str(k).isdigit():
                continue
            if isinstance(v, list) and len(v) == 0:
                v = {}
            if not isinstance(v, dict):
                continue
            d = json.loads(json.dumps(defaults)) if defaults else {}
            d.update(v)
            out.append((int(k), d))
    elif isinstance(table, list):
        for i, v in enumerate(table):
            if isinstance(v, list) and len(v) == 0:
                v = {}
            if not isinstance(v, dict):
                continue
            d = json.loads(json.dumps(defaults)) if defaults else {}
            d.update(v)
            out.append((i + 1, d))
    return out, defaults


def int_list(v) -> list[int]:
    out = []
    if isinstance(v, list):
        for x in v:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                pass
    return out


def num_list(v) -> list:
    out = []
    if isinstance(v, list):
        for x in v:
            if isinstance(x, bool):
                continue
            if isinstance(x, (int, float)):
                out.append(x)
            else:
                try:
                    f = float(x)
                    out.append(int(f) if f.is_integer() else f)
                except (TypeError, ValueError):
                    pass
    return out


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def protos():
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import mock_server as ms  # noqa: E402
        c2s, s2c = ms.load_schemas()
        reqs = ["req_puzzle_unlock_photo", "req_puzzle_open_photo_box",
                "req_puzzle_get_task_reward", "req_puzzle_alliance_request_fragment",
                "req_puzzle_alliance_unrequest_fragment", "req_puzzle_alliance_give_fragment",
                "req_puzzle_get_progress_reward", "req_puzzle_get_theme_reward",
                "req_puzzle_alliance_receive_fragment", "req_puzzle_recycle_fragment",
                "req_puzzle_shop_buy_item", "req_puzzle_add_client_theme_map",
                "req_puzzle_alliance_receive_like"]
        notifs = ["notify_puzzle_item_info", "notify_puzzle_item_update",
                  "notify_puzzle_quest_info", "notify_puzzle_update_quest",
                  "notify_puzzle_alliance_fragment_info",
                  "notify_puzzle_update_alliance_fragment", "notify_puzzle_cnt_info",
                  "notify_puzzle_process_info", "notify_puzzle_process_update",
                  "notify_puzzle_shop_info"]
        return ({n: c2s.get_protocol(n).tag for n in reqs},
                {n: s2c.get_protocol(n).tag for n in notifs})
    except Exception:  # noqa: BLE001
        return {}, {}


def main() -> None:
    cfg_rows, _ = rows("game_config_default_puzzle_config")
    if len(cfg_rows) != 1:
        raise SystemExit("puzzle_config rows != 1")
    raw = cfg_rows[0][1]
    system = {
        "use_limit": int(raw.get("use_limit") or 100),
        "guide": int(raw.get("guide") or 200),
        "currency": int(raw.get("currency") or 620261),
        "auto_puzzle": int(raw.get("auto_puzzle") or 5),
        "give_num": int(raw.get("give_num") or 5),
        "auto_tips": int(raw.get("auto_tips") or 0),
        "auto_task": int(raw.get("auto_task") or 3),
        "request_num": int(raw.get("request_num") or 3),
        "quit_alliance_mail": int(raw.get("quit_alliance_mail") or 10325),
        "unlock_condition": int_list(raw.get("unlock_condition")),
        "jump": int_list(raw.get("jump")),
        "emoji": list(raw.get("emoji") or []),
        "gift_box": int_list(raw.get("gift_box")),
    }
    if system["currency"] != 620261 or system["unlock_condition"] != [1, 10, 10, 10]:
        raise SystemExit("unexpected puzzle_config core values: %r" % (system,))

    th_rows, _ = rows("game_config_default_photo_theme_conf")
    themes = {}
    for tid, r in th_rows:
        themes[str(tid)] = {
            "id": tid,
            "order": int(r.get("order") or tid),
            "name_key": str(r.get("photo_theme_name") or ""),
            "name_en": THEME_NAMES_EN.get(tid, ""),
            "icon": str(r.get("photo_theme_icon") or ""),
            "task_key": str(r.get("photo_theme_task") or ""),
            "banner": str(r.get("photo_theme_banner") or ""),
            "box_icon": str(r.get("photo_theme_box") or ""),
            "unlock_type": int(r.get("unlock_type") or 0),
            "unlock": int_list(r.get("unlock")),
            "unlock_desc": str(r.get("unlock_desc") or ""),
            "rewards": pairs(r.get("rewards")),
            "reward_buffs": pairs(r.get("reward_buffs")),
            "rewards_attr": num_list(r.get("rewards_attr")),
        }
    if len(themes) != 16:
        raise SystemExit("expected 16 themes, got %d" % len(themes))

    ph_rows, _ = rows("game_config_default_puzzle_photo")
    photos = {}
    for pid, r in ph_rows:
        item = {
            "id": pid,
            "photo_theme": int(r.get("photo_theme") or 0),
            "simple_idx": int(r.get("simple_idx") or 1),
            "model_id": int(r.get("model_id") or 0),
            "order": int(r.get("order") or 0),
            "reward": pairs(r.get("reward")),
            "name_key": str(r.get("name") or ""),
            "story_key": str(r.get("story") or ""),
            "banner": str(r.get("banner") or ""),
            "icon": str(r.get("icon") or ""),
            "vague_icon": str(r.get("vague_icon") or ""),
        }
        photos[str(pid)] = item
    if len(photos) != 144:
        raise SystemExit("expected 144 photos, got %d" % len(photos))
    # photo (theme, simple_idx) and photo parent theme lookup
    theme_photo = {}
    for p in photos.values():
        theme_photo.setdefault(p["photo_theme"], {})[p["simple_idx"]] = p["id"]
    if any(len(v) != 9 for v in theme_photo.values()) or len(theme_photo) != 16:
        raise SystemExit("each theme must have 9 photos")

    fr_rows, _ = rows("game_config_default_puzzle_fragments")
    fragments = {}
    for fid, r in fr_rows:
        pid = int(r.get("photo_id") or 0)
        if str(pid) not in photos:
            raise SystemExit("fragment %d references unknown photo %d" % (fid, pid))
        item = {
            "id": fid,
            "photo_id": pid,
            "photo_theme": int(photos[str(pid)]["photo_theme"]),
            "simple_idx": int(r.get("simple_idx") or 0),
            "quality": int(r.get("fragments_quality") or 0),
            "order": int(r.get("order") or 0),
            "rate": int(r.get("rate") or 1),
            "share_flag": int(r.get("fragments_share") or 0),
            "share_number": int_list(r.get("fragments_share_number")),
            "recycle_number": int_list(r.get("fragments_recycle_number")),
            "items": int_list(r.get("items")),
            "jumps": int_list(r.get("jumps")),
            "name_key": str(r.get("fragments_name") or ""),
        }
        fragments[str(fid)] = item
    if len(fragments) != 2211:
        raise SystemExit("expected 2211 fragments, got %d" % len(fragments))
    for f in fragments.values():
        if f["quality"] == 5:
            if f["share_flag"] != 1 or f["share_number"]:
                raise SystemExit("5-star fragment %d share semantics changed" % f["id"])
        else:
            if f["share_flag"] != 0 or len(f["share_number"]) != 2:
                raise SystemExit("1-4 star fragment %d share semantics changed" % f["id"])
        if f["recycle_number"][:1] != [620261]:
            raise SystemExit("fragment %d recycle currency changed" % f["id"])

    box_rows, _ = rows("game_config_default_puzzle_box")
    boxes = {}
    for bid, r in box_rows:
        item = {
            "id": bid,
            "type": int(r.get("type") or 1),
            "photo_theme": int(r.get("photo_theme") or 0),
            "quality": int(r.get("quality") or 0),
            "num": int(r.get("num") or 0),
            "order": int(r.get("order") or 0),
            "normal_floors": pairs(r.get("normal_floors")),
            "item_name_key": str(r.get("item_name") or ""),
            "item_desc_key": str(r.get("item_desc") or ""),
            "box_tips_key": str(r.get("box_tips") or ""),
            "item_icon": str(r.get("item_icon") or ""),
            "item_icon_big": str(r.get("item_icon_big") or ""),
            "item_icon_middle": str(r.get("item_icon_middle") or ""),
            "item_effect": str(r.get("item_effect") or ""),
        }
        boxes[str(bid)] = item
    if len(boxes) != 68:
        raise SystemExit("expected 68 boxes, got %d" % len(boxes))
    # sanity on box families
    for theme in range(0, 17):
        fam = [b for b in boxes.values() if b["photo_theme"] == theme]
        if len(fam) != 4:
            raise SystemExit("box family theme %d has %d rows" % (theme, len(fam)))
        types = sorted((b["type"], b["quality"], b["num"]) for b in fam)
        if types != [(1, 3, 4), (1, 4, 5), (1, 5, 6), (2, 5, 1)]:
            raise SystemExit("unexpected box family shapes for theme %d: %r" % (theme, types))

    album_rows, _ = rows("game_config_default_photo_album")
    album = []
    for idx, r in album_rows:
        album.append({
            "idx": idx, "fragment_progress": int(r.get("fragment_progress") or 0),
            "rewards_type": int(r.get("rewards_type") or 1),
            "rewards": pairs(r.get("rewards")),
        })
    if len(album) != 95 or album[-1]["fragment_progress"] != 2211:
        raise SystemExit("expected 95 album tiers ending at 2211")

    task_rows, task_defaults = rows("game_config_default_puzzle_photo_task")
    tasks = {}
    theme_tasks = {}
    for tid, r in task_rows:
        theme_id = int(r.get("photo_theme_conf") or 0)
        item = {
            "id": tid,
            "task_type": int(r.get("task_type") or 0),
            "num": int(float(r.get("num") or 1)),
            "rule": int(r.get("rule") or 1),
            "theme_id": theme_id,
            "pre": int(r.get("preconditions") or 0),
            "des_key": str(r.get("des") or ""),
            "condition": int_list(r.get("condition")),
            "task_unlock": int_list(r.get("task_unlock")),
            "jump": int_list(r.get("jump")),
            "jump_unlock": int_list(r.get("jump_unlock")),
            "reward": pairs(r.get("reward")),
            "category": int(r.get("category") or 0),
            "task_tips": int(r.get("task_tips") or 0),
            "task_tips_desc": str(r.get("task_tips_desc") or ""),
            "jump_unlock_desc": str(r.get("jump_unlock_desc") or ""),
        }
        tasks[str(tid)] = item
        theme_tasks.setdefault(theme_id, []).append(tid)
    if len(tasks) != 844:
        raise SystemExit("expected 844 tasks, got %d" % len(tasks))
    if sorted(theme_tasks) != list(range(1, 17)):
        raise SystemExit("unexpected task themes: %r" % sorted(theme_tasks))
    # task chain consistency: pre must be same theme and lower id
    for t in tasks.values():
        if t["pre"]:
            pre = tasks.get(str(t["pre"]))
            if not pre or pre["theme_id"] != t["theme_id"]:
                raise SystemExit("bad task precondition on %d" % t["id"])

    shop_rows, _ = rows("game_config_default_puzzle_shop")
    shop = {}
    for gid, r in shop_rows:
        shop[str(gid)] = {"group": gid, "group_condition": int_list(r.get("group_condition"))}
    si_rows, si_defaults = rows("game_config_default_puzzle_shop_item")
    shop_items = {}
    for idx, r in si_rows:
        shop_items[str(idx)] = {
            "idx": idx,
            "item_id": int(r.get("item_id") or 0),
            "price": int(r.get("price") or 0),
            "count": int(r.get("count") or 1),
            "currency": int(r.get("currency") or 620261),
            "group": int(r.get("group") or 0),
            "limit_type": int(r.get("limit_type") if r.get("limit_type") is not None else -1),
            "limit_num": int(r.get("limit_num") or 0),
            "order": int(r.get("order") or 0),
            "limit_des": str(r.get("limit_des") or ""),
            "limit_des_key": str(r.get("limit_des") or ""),
            "item_banner": str(r.get("item_banner") or ""),
            "tag_icon": str(r.get("tag_icon") or ""),
            "tag_discount": list(r.get("tag_discount") or []),
        }
    if len(shop_items) != 4 or 230101 not in [x["group"] for x in shop_items.values()]:
        raise SystemExit("unexpected puzzle shop item rows")
    if sorted((x["item_id"], x["price"], x["limit_type"], x["limit_num"]) for x in shop_items.values()) != [
            (6270001, 250, -1, 0), (6270002, 120, -1, 0),
            (6270003, 60, -1, 0), (6270004, 2500, 3, 1)]:
        raise SystemExit("puzzle shop prices/limits changed")

    gift_rows, _ = rows("game_config_default_puzzle_gift")
    gift = [int_list(r.get("gift")) for _, r in gift_rows]
    rule_rows, _ = rows("game_config_default_puzzle_rule")
    rules = [{"title_key": str(r.get("title") or ""), "desc_key": str(r.get("desc") or "")}
             for _, r in rule_rows]
    teach_rows, _ = rows("game_config_default_puzzle_teach")
    teach = [{"picture": str(r.get("picture") or ""), "desc_key": str(r.get("desc") or "")}
             for _, r in teach_rows]
    model_rows, _ = rows("game_config_default_puzzle_photo_model")
    photo_models = {}
    for mid, r in model_rows:
        photo_models[str(mid)] = {
            "id": mid, "model_name": str(r.get("model_name") or ""),
            "num_id": int(r.get("num_id") or 0),
            "adjacent": str(r.get("adjacent") or ""),
            "model_pic": str(r.get("model_pic") or ""),
            "offset": int(r.get("offset") or 0),
        }
    if not (len(shop) == 1 and gift and len(rules) == 8 and len(teach) == 8 and photo_models):
        raise SystemExit("puzzle auxiliary tables changed shape")

    req_tags, notif_tags = protos()
    out = {
        "meta": {
            "source": "client v1.35.46 Lua configs: puzzle_config, photo_theme_conf, puzzle_photo, puzzle_fragments, puzzle_box, photo_album, puzzle_photo_task, puzzle_shop, puzzle_shop_item, puzzle_gift, puzzle_rule, puzzle_teach, puzzle_photo_model",
            "feature": "Tundra Album / Puzzle",
            "currency": 620261,
            "box_families": "photo_theme 0 = General (can draw any unlocked theme); 1..16 = Themed; type 1 ordinary (Q3/Q4/Q5 = 4/5/6 fragments), type 2 Master Fragment (guaranteed highest-star unowned, 5-star duplicate when complete)",
            "fragment_sharing": "fragments_share=0 for 1-4 star means shareable (request/gift allowed); fragments_share=1 for 5 star means not shareable; share_number [620261,2/4/8/10] paid to giver; recycle_number [620261,1/2/4/5/10]",
            "task_semantics": {
                "101": "Own N heroes", "103": "Upgrade an Epic(cond 100,4)/Mythic(cond 100,5) hero to N-star",
                "105": "Log in for N days", "107": "Reach building level N (cond 200,bid: 301 Furnace, 321/322/323 camps, 337 War Academy)",
                "116": "Train N troops", "118": "Use Advanced(cond 250,1)/Epic(cond 250,2) Recruitment N times",
                "120": "Alliance contributions", "121": "Alliance helps", "122": "Spend N Alliance Tokens(110) / Crystallite Cores(610601 in Flame and Fangs)",
                "123": "Clear Exploration Stage cond[1]", "128": "Heal N injured soldiers", "132": "Unlock Helios Lancer/Infantry/Marksman",
                "134": "Finish N Intel missions", "137": "Gather N resources", "139": "Defeat N Beasts",
                "142": "Produce N resources in the City", "146": "Publish Chief Orders N times",
                "147": "Join N Polar Terror rallies", "152": "Reach Lv.cond[1] for any 1 Hero Gear piece",
                "154": "Kill or severely injure N troops", "160": "Call rally and hunt Polar Terror Lv.cond[1]+",
                "162": "Claim Alliance Chests N times", "168": "Upgrade N pets to Lv.cond[1]",
                "174": "Get N Fishing Points", "178": "Escort N trucks", "180": "Upgrade garden building cond[1] to Lv.N",
                "183": "Help care for Tree of Life N times", "192": "Place N Tyrant Predictions",
                "199": "Spend N Fuel in Snowbusters", "211": "Dispatch pets in Pet Adventure N times",
                "216": "Reach Daybreak Island Prosperity N", "217": "Own N types of Mythic decorations",
                "218": "Participate in building Alliance Banner N seconds", "219": "Participate in Bear Hunt N times",
                "220": "Obtain N Orichalcum from Frostfire Mine", "221": "Become President(cond 200,1) / Supreme President(cond 200,14)",
                "222": "Earn N Personal Points in Crazy Joe", "223": "Clear Mercenary Prestige N times",
                "224": "Earn N Personal Points in Alliance Mobilization", "225": "Win N Alliance Championships",
                "226": "Fight for a Facility N times", "227": "Fight for a Fortress/Stronghold N times",
                "228": "Selected as Combatant/Substitute for Foundry Battle N times", "229": "Sunfire Castle seasons",
                "230": "Highest Hero Gear Mastery Lv.cond[1] / own N(piece count) pieces at Mastery Lv.cond[1]",
                "231": "Chief Gear Total Power N", "232": "Chief Charm Total Power N",
                "233": "Own N Mythic Hero Gear pieces", "243": "State of Power medals", "244": "State of Power cross-state points",
                "245": "Alliance Showdown daily chests", "246": "Pet Power N", "247": "Fire Crystal Tech Power N",
                "248": "Fire Crystal Lore commissions", "249": "Crystal Lab super refinements", "250": "Frostwind Journey missions",
                "251": "Gather Dragonite in Frostdragon Tyrant", "252": "Defeat Frostdragon Escorts", "253": "Frostdragon Tyrant points",
                "254": "Become Frostdragon Tyrant", "255": "Selected for Tundra Arms League", "256": "Personal Arsenal Points",
                "257": "Achieve rank cond[1] or higher in Tundra Arms League", "258": "Clear Labyrinth stage cond[3]",
                "259": "Use pet skills N times", "260": "Standard refinements in Crystal Lab", "261": "Medals of Honor in King of Icefield",
                "265": "Use Match(cond 200,1)/Champion(cond 200,2) Stake N times", "266": "Tame N pets"},
            "task_semantics_source": "English client language table keys resolved by SDBM hash from game_languages_local_bin_en.ljbc",
            "task_support": {
                "live_state_types": [101, 103, 105, 107, 123, 152, 168, 180, 216, 230, 231, 232, 233, 247],
                "live_event_types": [116, 118, 120, 121, 122, 128, 134, 137, 139, 142, 178, 183, 211, 220, 221, 224, 225, 227, 249, 255, 256, 259, 260, 265, 266],
                "event_ready_types": [132, 146, 147, 154, 160, 162, 174, 192, 199, 218, 219, 222, 223, 226, 228, 229, 243, 244, 245, 248, 250, 251, 252, 253, 254, 261],
                "unsupported_types": {"217": "Mythic decoration type count (no server side decoration quality map)", "246": "Pet Power (no server side pet power formula yet)", "257": "Tundra Arms League rank (no player league rank state yet)", "258": "The Labyrinth stage (old climbtower module covers 4 floors, not the 54 puzzle stages)"},
                "wired_producers": {"178": "truck_escort._claim_truck_locked -> on_event(truck_escort, 1) per completed truck reward claim", "220": "frostfire_war._finish_collect_locked/_finalize_locked -> on_event(frostfire_orichalcum, accrued)", "221": "capital_war.sync_player_office office1 transition -> on_event(president, 1) (supreme_president office 14 cross-state seat has no real module yet)", "225": "alliance_showdown._finish_season applied alliance with final round 5 win -> on_event(championship_win, 1)", "227": "fort_war._simulate_battle_locked -> on_event(fortress_fight, 1) per simulated fort battle", "255": "arsenal_league.h_sign_up first signup of season -> on_event(arsenal_selected, 1)", "256": "arsenal_battle personal_score gains (first capture bonus + production accrual) -> on_event(arsenal_points, delta)", "259": "pets.use_skill -> on_event(pet_skill_use, len(applied))", "265": "arsenal_league.h_guess_winner -> on_event(match_stake, num); h_guess_champion -> on_event(champion_stake, num)"},
                "note": "live_state = computed from real persisted account state; live_event = counters fed by real server hooks (daily.add_progress, hero search, economy, GameState spends, pets, spar_purify, mobilization, homeland assist, plus the wired_producers modules); event_ready = counter bus + task semantics implemented, waiting for the corresponding event producer; unsupported = stay 0 (never fabricated)"},
            "unlock_condition_estimated": {"battlefield_day": "server_day used as battlefield day (no separate project anchor in state)"},
        },
        "system": system,
        "themes": themes,
        "theme_photo": {str(k): {str(idx): pid for idx, pid in v.items()} for k, v in theme_photo.items()},
        "photos": photos,
        "fragments": fragments,
        "boxes": boxes,
        "album": album,
        "tasks": tasks,
        "theme_tasks": {str(k): v for k, v in theme_tasks.items()},
        "shop": shop,
        "shop_items": shop_items,
        "gift": gift,
        "rules": rules,
        "teach": teach,
        "photo_models": photo_models,
        "errors": {
            "40481": "unlock_not_config", "40482": "unlock_finish", "40484": "unlock_not_exist",
            "40485": "unlock_fragment_not_enough", "40488": "item_not_config", "40491": "box_config_not_exist",
            "40492": "theme_lock", "40493": "all_theme_lock", "40494": "own_fragment",
            "40495": "request_fragment_err", "40496": "request_cnt_limit", "40497": "request_exist",
            "40498": "request_not_exist", "40500": "unrequest_gived", "40531": "receive_state_err",
            "40532": "give_not_enough", "40533": "give_fragment_err", "40534": "reward_process_err",
            "40535": "reward_gived", "40536": "shop_group_err", "40537": "shop_buy_count_limit",
            "40538": "recycle_not_enough", "40539": "request_not_share", "40540": "give_cnt_limit",
            "40541": "system_not_open", "40542": "add_photo_exist", "40543": "pre_task_not_reward",
            "40544": "record_not_exist", "40545": "record_not_match", "40546": "record_like_already",
            "51": "item_not_enough", "3503": "condition"},
        "protocols": {"requests": req_tags, "notifications": notif_tags},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("puzzle_config.json:", len(themes), "themes |", len(photos), "photos |", len(fragments),
          "fragments |", len(boxes), "boxes |", len(album), "album tiers |", len(tasks),
          "tasks |", len(shop_items), "shop items | req", len(req_tags), "notif", len(notif_tags))


if __name__ == "__main__":
    main()
