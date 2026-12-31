"""Generate tools/souvenir_config.json from client v1.35.46 Lua configs.

Sources (client Lua chunks, decompiled into lua_tmp):
  * game_config_default_souvenir: numeric-keyed table of 20 souvenir card
    items 630001..630020 with BuildMeta defaults:
      card_title "card_title_01", desc_titile "souvenir_title_01",
      desc_sign "hero_name_50012", desc_txt "souvenir_desc_01",
      Npc_photo "birthdaycard_bg_007", type 2023, red_packet 0,
      reward_1 = 100004x1 + 510001x10 + 500220x2 + 200105x1,
      reward_2 = 100004x2 + 510001x20 + 500220x2 + 200105x1,
      reward_3 = 100004x3 + 510001x30 + 500220x2 + 200105x1.
    Rows overriding defaults:
      630002 type 2024, card_title_02, desc_sign hero_name_50006,
      desc_txt souvenir_desc_02
      630003 type 2025, card_title_03, desc_sign hero_name_50011,
      desc_txt souvenir_desc_03
      630004 type 2026, card_title_04, desc_sign hero_name_50009,
      desc_txt souvenir_desc_04, red_packet 620285 (birthday cake 2026)
      630005 type 2027, card_title_05, desc_txt souvenir_desc_05,
      red_packet 620306 (birthday cake 2027)
    Empty rows 630006..630020 inherit all BuildMeta defaults (type 2023).
  * game_config_default_item_config: items 630001..630020 use_type 31
    (ItemUseType.SOUVENIR), quality 5, use_limit 0, use_way [7],
    item_type 0, result_condition [] (not consumed via req_use_item; client
    BackpackHelper opens BirthdayCardView directly).
  * game_proto_errcode: 16701 err_souvenir_not_exist, 16702
    err_souvenir_not_get_reward, 16703 err_souvenir_already_get_reward.
  * game_proto_game_proto_c2s/s2c:
      req_souvenir_get_reward 20371 {item_id,index[1-3]} -> {code}
      req_souvenir_get_birthday_wish 20372 {item_id} ->
        {code, lst:[{uid,wish_id,name,abbr}]}
      notify_souvenir_info 20391 {info:{reward_info:[
        {item_id, reward_info:[{index,is_get}]}]}}
  * tools/red_packet_config.json: items 620285 config_id 22 and 620306
    config_id 25 are red_packet_type 4 birthday red packets with
    chat_tips [1..15]; red_packet_chat has 15 entries
    souvenir_chat_01..souvenir_chat_15 -> wish_id 1..15.

Client flow (BackpackCtrl.lua / BirthdayCardView.lua /
BirthdayWishRecordView.lua):
  * Souvenir cards live in the backpack (use_type 31) and are not consumed.
  * BirthdayCardView shows 3 boxes; tapping an unclaimed box sends
    req_souvenir_get_reward(item_id, index); rewards come from
    souvenir[item_id].reward_<index>.
  * Boxes 1..3 are independent one-time claims per item id; state is
    reward_info[item_id][index] = true and is pushed at login via
    notify_souvenir_info.
  * For cards with red_packet (630004/630005), the cake button opens the
    red packet item; the wish record view sends
    req_souvenir_get_birthday_wish(item_id) and lists birthday_wish rows.

Run:  python -X utf8 tools/gen_souvenir_config.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ITEM_IDS = list(range(630001, 630021))


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def parse_souvenir_table():
    text = (TMP / "game_config_default_souvenir.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^slot1\s*=\s*\{", text)
    if not m:
        raise SystemExit("souvenir slot1 table not found")
    start = text.find("{", m.start())
    end = G._balanced(text, start)
    body = text[start + 1:end]
    row_map = {}
    pos = 0
    while True:
        rm = re.search(r"\[(\d+)\]\s*=\s*\{", body[pos:])
        if not rm:
            break
        iid = int(rm.group(1))
        brace = pos + rm.end() - 1
        rend = G._balanced(body, brace)
        kv = G._parse_table_value(body[brace + 1:rend], {})
        row_map[iid] = kv if isinstance(kv, dict) else {}
        pos = rend + 1
    bm = re.search(r"ConfigMeta\.BuildMeta\(slot1,\s*", text)
    if not bm:
        raise SystemExit("souvenir BuildMeta defaults not found")
    bpos = text.find("{", bm.end())
    bend = G._balanced(text, bpos)
    defaults = G._parse_table_value(text[bpos + 1:bend], {})
    if not isinstance(defaults, dict) or not defaults:
        raise SystemExit("souvenir BuildMeta defaults empty")
    return row_map, defaults


def main() -> None:
    row_map, defaults = parse_souvenir_table()
    if sorted(row_map) != ITEM_IDS:
        raise SystemExit("souvenir rows mismatch: %r" % (sorted(row_map),))
    # cross-check birthday red packet ids from red_packet_config.json
    rp_path = ROOT / "tools" / "red_packet_config.json"
    rp_cfg = json.loads(rp_path.read_text("utf-8"))
    rp_items = rp_cfg.get("items") or {}
    rp_rewards = rp_cfg.get("rewards") or {}
    for cake_id, exp_cfg_id in ((620285, 22), (620306, 25)):
        it = rp_items.get(str(cake_id)) or rp_items.get(cake_id)
        rew = rp_rewards.get(str(exp_cfg_id)) or rp_rewards.get(exp_cfg_id)
        if not it or int(it.get("use_type") or 0) != 39:
            raise SystemExit("red_packet item %d missing/use_type!=39" % cake_id)
        if not rew or int(rew.get("red_packet_type") or 0) != 4 \
                or int(rew.get("item") or 0) != cake_id \
                or [int(x) for x in (rew.get("chat_tips") or [])] != list(range(1, 16)):
            raise SystemExit("red_packet birthday row %d unexpected: %r" % (exp_cfg_id, rew))
    chat = rp_cfg.get("chat") or []
    if len(chat) != 15 or chat[0].get("chat_desc") != "souvenir_chat_01" \
            or chat[-1].get("chat_desc") != "souvenir_chat_15":
        raise SystemExit("red_packet_chat mismatch: %r" % (chat,))

    items = OrderedDict()
    for iid in ITEM_IDS:
        row = dict(defaults)
        row.update(row_map.get(iid) or {})
        rewards = {}
        for idx in (1, 2, 3):
            rewards[str(idx)] = pairs(row.get("reward_%d" % idx) or [])
            if not rewards[str(idx)]:
                raise SystemExit("souvenir %d reward_%d empty" % (iid, idx))
        rp_item = int(row.get("red_packet") or 0)
        rp_cfg_id = 0
        rp_type = 0
        if rp_item:
            ri = rp_items.get(str(rp_item)) or {}
            rp_cfg_id = int(ri.get("config_id") or 0)
            rr = rp_rewards.get(str(rp_cfg_id)) or {}
            rp_type = int(rr.get("red_packet_type") or 0)
            if rp_type != 4:
                raise SystemExit("souvenir %d red_packet %d not type 4" % (iid, rp_item))
        items[str(iid)] = {
            "item_id": iid,
            "type": int(row.get("type") or 0),
            "card_title": str(row.get("card_title") or ""),
            "desc_titile": str(row.get("desc_titile") or ""),
            "desc_sign": str(row.get("desc_sign") or ""),
            "desc_txt": str(row.get("desc_txt") or ""),
            "npc_photo": str(row.get("Npc_photo") or ""),
            "red_packet": rp_item,
            "red_packet_config_id": rp_cfg_id,
            "red_packet_type": rp_type,
            "rewards": rewards,
        }
    # exact checks against client table
    d1 = [[100004, 1], [510001, 10], [500220, 2], [200105, 1]]
    d2 = [[100004, 2], [510001, 20], [500220, 2], [200105, 1]]
    d3 = [[100004, 3], [510001, 30], [500220, 2], [200105, 1]]
    for iid in ITEM_IDS:
        it = items[str(iid)]
        if it["rewards"] != {"1": d1, "2": d2, "3": d3}:
            raise SystemExit("souvenir %d rewards differ from BuildMeta defaults" % iid)
    if (items["630001"]["type"], items["630001"]["card_title"],
            items["630001"]["desc_sign"], items["630001"]["red_packet"]) != \
            (2023, "card_title_01", "hero_name_50012", 0):
        raise SystemExit("souvenir 630001 defaults mismatch: %r" % (items["630001"],))
    if (items["630002"]["type"], items["630002"]["card_title"],
            items["630002"]["desc_sign"]) != (2024, "card_title_02", "hero_name_50006"):
        raise SystemExit("souvenir 630002 mismatch")
    if (items["630003"]["type"], items["630003"]["card_title"],
            items["630003"]["desc_sign"]) != (2025, "card_title_03", "hero_name_50011"):
        raise SystemExit("souvenir 630003 mismatch")
    if (items["630004"]["type"], items["630004"]["red_packet"],
            items["630004"]["red_packet_config_id"],
            items["630004"]["red_packet_type"]) != (2026, 620285, 22, 4):
        raise SystemExit("souvenir 630004 mismatch: %r" % (items["630004"],))
    if (items["630005"]["type"], items["630005"]["red_packet"],
            items["630005"]["red_packet_config_id"],
            items["630005"]["red_packet_type"]) != (2027, 620306, 25, 4):
        raise SystemExit("souvenir 630005 mismatch: %r" % (items["630005"],))
    for iid in [630001, 630006, 630010, 630020]:
        if items[str(iid)]["red_packet"] != 0 or items[str(iid)]["type"] != 2023:
            raise SystemExit("souvenir %d default type drift" % iid)

    # item_config cross-check
    itc = G.parse_lua_data("game_config_default_item_config")
    it_rows = itc.get("slot2") if isinstance(itc, dict) else itc
    for iid in ITEM_IDS:
        r = it_rows.get(iid) or it_rows.get(str(iid)) or {}
        if int(r.get("use_type") or 0) != 31 or int(r.get("quality") or 0) != 5 \
                or int(r.get("use_limit") or 0) != 0:
            raise SystemExit("item_config %d unexpected: %r" % (iid, r))
        if [int(x) for x in (r.get("use_way") or [])] != [7] \
                or (r.get("result_condition") or []) != []:
            raise SystemExit("item_config %d use_way/result mismatch: %r" % (iid, r))

    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    errors = {}
    for name in ("err_souvenir_not_exist", "err_souvenir_not_get_reward",
                 "err_souvenir_already_get_reward"):
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(name), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % name)
        errors[name] = int(m.group(1))
    if errors != {"err_souvenir_not_exist": 16701,
                  "err_souvenir_not_get_reward": 16702,
                  "err_souvenir_already_get_reward": 16703}:
        raise SystemExit("souvenir errcodes unexpected: %r" % (errors,))

    wishes = OrderedDict((str(i), str(chat[i - 1]["chat_desc"]))
                         for i in range(1, 16))
    out = {
        "meta": {
            "source": "client game_config_default_souvenir + item_config "
                      "(630001..630020) + game_proto_errcode 16701..16703 + "
                      "c2s/s2c req_souvenir_get_reward 20371 / "
                      "req_souvenir_get_birthday_wish 20372 / "
                      "notify_souvenir_info 20391 + red_packet_config "
                      "(birthday red packets 22/25 type 4, chat 1..15)",
            "rules": [
                "20 souvenir cards 630001..630020; BuildMeta defaults apply "
                "to empty rows 630006..630020 (type 2023, default card text, "
                "red_packet 0, reward_1/2/3 defaults)",
                "items are backpack collectibles (item_config use_type 31 "
                "SOUVENIR, quality 5, use_limit 0, use_way [7], "
                "result_condition []); card is NOT consumed when opening boxes",
                "3 independent reward boxes per card item: "
                "req_souvenir_get_reward(item_id, index 1..3); each box is "
                "one-time per item id and grants reward_<index> item pairs "
                "(all current rewards are backpack items, no resources)",
                "errors: 16701 souvenir_not_exist (unknown item / invalid "
                "box index), 16702 souvenir_not_get_reward (card item not "
                "owned in backpack), 16703 souvenir_already_get_reward",
                "claims persist in souvenir reward_info; notify_souvenir_info "
                "is pushed when the player owns a souvenir card or has claims "
                "(reward_info entry per claimed item: [{index,is_get:true}])",
                "630004 (type 2026) red_packet 620285 -> red packet row 22; "
                "630005 (type 2027) red_packet 620306 -> row 25; both are "
                "party type 4 birthday red packets with chat_tips 1..15 "
                "(souvenir_chat_01..15); req_souvenir_get_birthday_wish "
                "returns birthday_wish rows for that card",
            ],
            "birthday_wish_estimated": True,
            "notes": [
                "Birthday wish records come from other real players claiming "
                "the owner's birthday cake red packet; with a single real "
                "account no other-player claims exist, so natural solo play "
                "returns an empty list. record_birthday_wish() is the "
                "internal multi-user/future hook (no fake NPC wishes).",
                "req_use_item on a souvenir card is rejected with 52 "
                "(err_item_can_not_use) on natural accounts because client "
                "opens the card view directly and the card must not be "
                "consumed as a generic chest.",
            ],
        },
        "items": items,
        "item_use": {
            "use_type": 31,
            "ids": ITEM_IDS,
            "quality": 5,
            "use_limit": 0,
            "use_way": [7],
        },
        "wishes": wishes,
        "errors": errors,
    }
    p = ROOT / "tools" / "souvenir_config.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote %s: items=%d wishes=%d errors=%r"
          % (p, len(items), len(wishes), errors))


if __name__ == "__main__":
    main()
