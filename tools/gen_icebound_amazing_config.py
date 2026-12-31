"""Generate tools/icebound_amazing_config.json from client v1.35.46 Lua configs.

Hunt Treasure / Icebound Amazing = English "Frosty Fortune" 9-chest board
(activity 2415001, activity_type 2415; client UI prefix frozen_treasure_*).

Sources (client Lua chunks, decompiled into lua_tmp):
  * game_config_default_icebound_amazing_config: 20 warzone_day rows
    (1, 50, 113, 197, ... 1541), BuildMeta defaults: activity_id 2415001,
    refresh_num 90, refresh_free_time 3, gift_group 300070, lottery_num 60,
    lottery_item 620115 (Gems of Enigma), special_reward [620116, 100,
    100081, 100]. Row 1 overrides special_reward to [620116, 100].
  * game_config_default_icebound_amazing_lottery: 57 rows = 19 warzone_day
    groups x 3 box rows. BuildMeta defaults: box_type 3, activity_id
    2415001, warzone_day 1541, drop_id 800806, box_open box_bg_056,
    refresh_weigth 850, box_close box_bg_055. Group 1: box_type 1
    (weight 6750, drop 800801), box_type 2 (2400, 800802), box_type 3
    (850, 800803). From warzone_day 145 on: 800804 / 800805 / 800806
    (the extra 100081 fire-crystal outcomes). Row index 1..57 is the
    ice_chest.id sent to the client (GConfig.icebound_amazing_lottery[id]).
  * game_config_default_icebound_amazing_reward: 200 rows = 20 days x 10
    milestones (box_num 5, 10, 20, 30, 50, 100, 150, 200, 300, 500);
    BuildMeta defaults activity_id 2415001, box_num 500, warzone_day 1541,
    reward [620116, 200].
  * game_config_default_drop_conf[800801..800806]: rates triples
    (item_id, count, weight out of 10000) with show_num/probability_desc.
  * game_config_default_gift_config group 300070: 7 real-money packs
    3000701..3000707 (payment ids 110099..119999, 620115 x 120..6000).
  * game_config_default_systemconfig.icebound_amazing: mail_id 10118,
    brocast_num 100; systemconfig_client.hunt_treasure: record_limit 10,
    record_limit_first 50, move_speed 100, curve.hunt_treasure 11 points.
  * activity_prefab[2415001]: type 2415, name frozen_treasure_name_01,
    calendar_show_reward [500220, 100003, 200103], BuildMeta default
    duration [604800, 0] = 7 days.
  * game_proto_errcode: 10651 index_not_exist, 10652 chest_opened,
    10653 reward_had_gotten, 10654 progress_not_enough, 10655 progress_error.

Schedule (7-day duration from prefab BuildMeta default; cadence/offset
ESTIMATED): official/community guides describe a recurring event roughly
every 4 weeks (Frosty Fortune, 3-part series: Treasure Hunt Drill + chest
board + Emporium of Enigma).  We use a 28-day cycle anchored to server open
UTC midnight, active on
server days 16..22 (cycle_start + 15d .. +22d), eligibility Furnace >= 6
(official generic Help Center threshold; community guide says Lv.10+) and
server day >= 8 (keeps fresh F1/day1 at the 56-push baseline).  Earning
Gems of Enigma (620115) belongs to Treasure Hunt Drill / Frozen Soil pass
and real-money packs; it is outside this module.

Run:  python -X utf8 tools/gen_icebound_amazing_config.py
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
ACTIVITY_ID = 2415001
OUT = ROOT / "tools" / "icebound_amazing_config.json"


def parse_table(name: str):
    """Parse a config with slotN tables and optional ConfigMeta.BuildMeta."""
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
    return refs, defaults, text


def parse_return_table(name: str):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    m = re.search(r"return\s*\{", text)
    if not m:
        raise SystemExit("no return table in %s" % name)
    pos = text.find("{", m.start())
    end = G._balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {}), text


def rows_with_defaults(rows, defaults):
    out = []
    for r in rows:
        if isinstance(r, list) and len(r) == 0:
            r = {}
        if not isinstance(r, dict):
            continue
        row = json.loads(json.dumps(defaults)) if defaults else {}
        row.update(r)
        out.append(row)
    return out


def main_table(refs):
    for key in ("slot2", "slot1", "slot0"):
        if key in refs:
            return refs[key]
    raise SystemExit("no primary table")


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def main() -> None:
    # ---- icebound_amazing_config ----
    refs, defaults, _ = parse_table("game_config_default_icebound_amazing_config")
    cfg_rows = rows_with_defaults(main_table(refs), defaults)
    if len(cfg_rows) != 20:
        raise SystemExit("icebound config rows %d" % len(cfg_rows))
    if int(defaults.get("activity_id") or 0) != ACTIVITY_ID:
        raise SystemExit("config activity id mismatch")
    config_days = []
    for r in cfg_rows:
        config_days.append({
            "warzone_day": int(r["warzone_day"]),
            "calendar_show_reward": [int(x) for x in (r.get("calendar_show_reward") or [])],
            "special_reward": [int(x) for x in (r.get("special_reward") or [])],
            "activity_id": int(r.get("activity_id") or ACTIVITY_ID),
        })
    config_days.sort(key=lambda x: x["warzone_day"])
    base_cfg = {
        "activity_id": ACTIVITY_ID,
        "refresh_num": int(defaults["refresh_num"]),
        "refresh_free_time": int(defaults["refresh_free_time"]),
        "gift_group": int(defaults["gift_group"]),
        "lottery_num": int(defaults["lottery_num"]),
        "lottery_item": int(defaults["lottery_item"]),
        "special_reward": [int(x) for x in defaults["special_reward"]],
    }

    # ---- icebound_amazing_lottery ----
    refs, defaults, _ = parse_table("game_config_default_icebound_amazing_lottery")
    raw = list(main_table(refs).values()) if isinstance(main_table(refs), dict) else list(main_table(refs))
    lot_raw = rows_with_defaults(raw, defaults)
    lottery = []
    for idx, r in enumerate(lot_raw, 1):
        if int(r.get("activity_id") or 0) != ACTIVITY_ID:
            raise SystemExit("lottery activity mismatch at %d" % idx)
        lottery.append({
            "row_index": idx,
            "warzone_day": int(r["warzone_day"]),
            "box_type": int(r["box_type"]),
            "refresh_weight": int(r["refresh_weigth"]),
            "drop_id": int(r["drop_id"]),
            "box_open": str(r.get("box_open") or ""),
            "box_close": str(r.get("box_close") or ""),
            "activity_id": int(r["activity_id"]),
        })
    if len(lottery) != 57:
        raise SystemExit("lottery rows %d" % len(lottery))
    lot_groups: dict[int, list[dict]] = {}
    for row in lottery:
        lot_groups.setdefault(row["warzone_day"], []).append(row)
    for day, g in lot_groups.items():
        if len(g) != 3 or sorted(x["box_type"] for x in g) != [1, 2, 3]:
            raise SystemExit("bad lottery group %d: %r" % (day, g))
        if sum(x["refresh_weight"] for x in g) != 10000:
            raise SystemExit("lottery weights group %d sum != 10000" % day)
    lottery_days = []
    for day in sorted(lot_groups):
        g = lot_groups[day]
        lottery_days.append({
            "warzone_day": day,
            "rows": [{
                "row_index": x["row_index"], "box_type": x["box_type"],
                "refresh_weight": x["refresh_weight"], "drop_id": x["drop_id"],
            } for x in g],
        })

    # ---- icebound_amazing_reward ----
    refs, defaults, _ = parse_table("game_config_default_icebound_amazing_reward")
    rew_raw = rows_with_defaults(main_table(refs), defaults)
    if len(rew_raw) != 200:
        raise SystemExit("reward rows %d" % len(rew_raw))
    reward_days: dict[int, list[dict]] = {}
    for r in rew_raw:
        if int(r.get("activity_id") or 0) != ACTIVITY_ID:
            raise SystemExit("reward activity mismatch")
        rp = pairs(r.get("reward") or [])
        if len(rp) != 1:
            raise SystemExit("reward pair malformed %r" % (r.get("reward"),))
        reward_days.setdefault(int(r["warzone_day"]), []).append({
            "box_num": int(r["box_num"]),
            "reward": [int(rp[0][0]), int(rp[0][1])],
        })
    rewards_out = []
    for day in sorted(reward_days):
        ms = sorted(reward_days[day], key=lambda x: x["box_num"])
        nums = [x["box_num"] for x in ms]
        if nums != [5, 10, 20, 30, 50, 100, 150, 200, 300, 500]:
            raise SystemExit("reward milestones day %d: %r" % (day, nums))
        rewards_out.append({"warzone_day": day, "milestones": ms})
    if len(rewards_out) != 20:
        raise SystemExit("reward days %d" % len(rewards_out))

    # ---- drop_conf 800801..800806 ----
    refs, defaults, _ = parse_table("game_config_default_drop_conf")
    drop_tab = main_table(refs)
    drops = {}
    wanted = sorted({x["drop_id"] for x in lottery})
    for did in wanted:
        r = drop_tab.get(did)
        if not isinstance(r, dict):
            raise SystemExit("missing drop %d" % did)
        rates_flat = [int(x) for x in (r.get("rates") or [])]
        if len(rates_flat) % 3:
            raise SystemExit("drop %d rates not triples" % did)
        rates = []
        for i in range(0, len(rates_flat), 3):
            rates.append({"item": rates_flat[i], "count": rates_flat[i + 1],
                          "weight": rates_flat[i + 2]})
        wsum = sum(x["weight"] for x in rates)
        if wsum != 10000:
            raise SystemExit("drop %d weight sum %d" % (did, wsum))
        drops[str(did)] = {
            "drop_id": did,
            "rates": rates,
            "weight_sum": wsum,
            "show_num": list(r.get("show_num") or []),
            "probability_desc": list(r.get("probability_desc") or []),
            "get_desc": int(r.get("get_desc") or 0),
        }
    # attach box_type to drop ids from the first lottery group
    drop_box_type = {str(x["drop_id"]): x["box_type"] for x in lottery}
    for did, d in drops.items():
        d["box_type"] = drop_box_type.get(did)

    # ---- gift group 300070 ----
    refs, defaults, _ = parse_table("game_config_default_gift_config")
    gifts = []
    for gid, r in main_table(refs).items():
        if not isinstance(r, dict) or int(r.get("gift_group") or 0) != 300070:
            continue
        gifts.append({
            "id": int(gid),
            "gift_group": 300070,
            "gift_group_num": int(r.get("gift_group_num") or 1),
            "payment_id": int(r.get("payment_id") or 0),
            "purchase_type": int(r.get("purchase_type") or 0),
            "purchase_num": int(r.get("purchase_num") or 1),
            "gift_name": str(r.get("gift_name") or ""),
            "gift_reward": pairs(r.get("gift_reward") or []),
            "gift_show_reward": pairs(r.get("gift_show_reward") or []),
            "discount": list(r.get("discount") or []),
            "shop_menu_background": str(r.get("shop_menu_background") or ""),
        })
    gifts.sort(key=lambda x: x["id"])
    if len(gifts) != 7:
        raise SystemExit("gift group rows %d" % len(gifts))
    for g in gifts:
        if g["gift_reward"][:1] != [[620115, g["gift_reward"][0][1]]]:
            raise SystemExit("gift %d does not lead with 620115" % g["id"])

    # ---- system / prefab ----
    sysconf, _ = parse_return_table("game_config_default_systemconfig")
    sysclient, _ = parse_return_table("game_config_default_systemconfig_client")
    ice_sys = sysconf["icebound_amazing"]
    ht_cli = sysclient["hunt_treasure"]
    curve = (sysclient.get("curve") or {}).get("hunt_treasure") or []
    # Apply activity_prefab BuildMeta defaults (duration [604800, 0] = 7 days).
    prefabs = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    prefab = prefabs.get(ACTIVITY_ID) or prefabs.get(str(ACTIVITY_ID))
    if not prefab or prefab.get("duration") != [604800, 0]:
        raise SystemExit("activity_prefab 2415001 duration mismatch: %r" % (prefab,))
    prefab_out = json.loads(json.dumps(prefab))

    out = {
        "meta": {
            "source": "client v1.35.46 decompiled Lua configs (icebound_amazing_*, "
                      "drop_conf, gift_config, systemconfig*, activity_prefab)",
            "activity_id": ACTIVITY_ID,
            "activity_type": 2415,
            "client_name_key": "frozen_treasure_name_01",
            "english_name": "Frosty Fortune (Hunt Treasure / Frozen Treasure)",
            "schedule_estimated": True,
            "board_roll": "server_rolls_each_opened_chest_with_drop_rates",
            "gift_purchases_unmodeled": True,
            "treasure_hunt_drill_unmodeled": True,
            "notes": [
                "Client prefab 2415001 BuildMeta default duration is [604800,0] "
                "(7 days); ~28-day cycle / offset giving server days 16..22 are "
                "estimated from official + community guides.",
                "Eligibility: official Help Center generic requirement is Furnace "
                "Lv.6+ (community guide mentions Lv.10+); server day >= 8 is "
                "estimated to keep fresh F1/day1 accounts on the 56-push baseline.",
                "Currency 620115 (Gems of Enigma) comes from Treasure Hunt Drill "
                "(Frozen Soil pass) and real-money packs, which are not in this "
                "module; 1 chest = 60 Gems, refresh = 90 Gems after 3 free/day, "
                "empty board refresh is free and does not consume the daily free.",
                "9 chests per board; each unopened chest rarity is rolled from "
                "refresh_weight (Regular 67.5%, Exquisite 24%, Splendid 8.5%); "
                "opening rolls the drop_id rates (sum 10000).",
                "Chest milestones (box_num 5..500) are cumulative opened count "
                "in one event run; reward_got keyed by threshold.",
                "Big-prize winner feed records only exact single-item outcomes "
                "matching config special_reward pairs; no fake players.",
            ],
        },
        "schedule": {
            "cycle_days": 28, "active_days": 7, "offset_days": 15,
            "active_start_day": 16, "active_end_day": 22,
            "duration_sec": 7 * 86400, "furnace_min": 6, "min_server_day": 8,
            "estimated": True,
        },
        "system": {
            "mail_id": int(ice_sys["mail_id"]),
            "brocast_num": int(ice_sys["brocast_num"]),
            "record_limit": int(ht_cli["record_limit"]),
            "record_limit_first": int(ht_cli["record_limit_first"]),
            "move_speed": int(ht_cli["move_speed"]),
            "curve": curve,
        },
        "activity_prefab": prefab_out,
        "config": base_cfg,
        "config_days": config_days,
        "lottery": lottery,
        "lottery_days": lottery_days,
        "reward_days": rewards_out,
        "drops": drops,
        "gifts": gifts,
        "errors": {
            "10651": "index_not_exist",
            "10652": "chest_opened",
            "10653": "reward_had_gotten",
            "10654": "progress_not_enough",
            "10655": "progress_error",
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote", OUT.name, "bytes", OUT.stat().st_size)
    print("config_days", len(config_days), "lottery", len(lottery),
          "reward_days", len(rewards_out), "drops", len(drops),
          "gifts", len(gifts))
    print("config", base_cfg)
    print("sample lottery days", lottery_days[0], lottery_days[1])
    print("sample reward day1", rewards_out[0])
    print("drop 800801", drops["800801"]["rates"][:3], "sum", drops["800801"]["weight_sum"])
    print("gifts", [(g["id"], g["gift_reward"][0]) for g in gifts])
    print("system", out["system"])


if __name__ == "__main__":
    main()
