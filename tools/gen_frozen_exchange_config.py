"""Generate tools/frozen_exchange_config.json from client v1.35.46 Lua configs.

FrozenExchange (activity 2702003, activity_type 2702) is the Emporium of
Enigma / Frozen Soil exchange shop: it spends Frosty Fortune's 620116
(Thorns of Enigma, obtained from chests and Frozen Soil pass) on items in
good_value / good_value_conf.

Client sources (decompiled into lua_tmp):
  * activity_prefab[2702003]: type 2702, calendar_show_rule 1,
    ending_reminder_item 620116, main_icon_id 43, activity_name
    frozen_soil_store_001, duration [691200,0] = 8 days, ending_reminder_seconds
    [43200], calendar_show_reward [500240,302508,302703,500220].
  * good_value_conf (BuildMeta defaults: currency 620116, activity_id 2702003,
    mail 10116, open_time 50, item_exchange [100092,1], activity_icon
    activity_icon_2702005): 21 rows for activity 2702003, groups/versions
    1001..1021 with open_time thresholds:
      1001:1, 1002:89, 1003:145, 1004:173, 1005:229, 1006:313, 1007:397,
      1008:481, 1009:565, 1010:617, 1011:701, 1012:785, 1013:901, 1014:985,
      1015:1037, 1016:1121, 1017:1205, 1018:1289, 1019:1373, 1020:1457,
      1021:1541.
    Server picks the version (group) whose open_time <= server day is latest
    (ValueExchangeCtrl.GetData().version); Read.GetActivityConfig(id,version)
    and Read.GetGoodsIndexs(version) then serve good_value rows with
    group==version and table==1.
  * good_value (BuildMeta defaults item_id 500220, item_num 1, price 10,
    order 1, limit_num 1, limit_type 0, currency 620116, table 1,
    item_banner activities_bg_exchange_006, limit_des gift_ui_02):
    groups 1001..1021 contain 313 rows total (group 1001: 13 rows, groups
    1002..1021: 15 rows each), all table 1 (normal goods; no table 2 free
    diamond exchange or table 3 daily box for 2702003).
    Group 1001 examples: 100101 500240 price 5 limit 5 limit_type 1 (daily);
    100102 302508 price 1500 limit 1 limit_buy [67,6000060,75,302508];
    100104 302703 price 420; 100105 302704 price 280; 100114 600020x500
    price 10 limit 30; 100106 501004 price 10 limit 200; 100107 500220 price
    10 limit 10; 100108 501001 price 300 limit 2; 100111 resource 115x1000
    price 5 limit 200; 100112 510019 price 5 limit 200; 100113 600047 price
    20 limit 100; 100109 200103 price 1 limit 25; 100110 100093 price 1 limit
    99999.  limit_buy entries are LockCondition conditions
    [67, dress_id, 75, item_id]: 67 HaveDressUp (forever dress), 75 HaveItem
    (item count > 0); client marks the item HasOwn if ANY condition is met.
    limit_type 1 = daily purchase counter reset at UTC midnight
    (ValueExchangeCtrl.OnNewDay).
  * good_value_conf.mail = 10116 (mail_conf[10116] exists, life 2592000) and
    item_exchange = [100092, 1]: when the shop closes leftover 620116 is
    removed and mailed as item 100092 at 1x per currency (official Help
    Center: only Thorns of Enigma are reclaimed; unused Thorns convert into
    resources at event end).  item_config[100092] use_type 2 result_condition
    [800046] (10K resource chest drop table).  mail_conf[10116] exists.
  * proto: req_value_exchange_exchange 10801 {id,idx,count} -> {code};
    req_value_exchange_free_exchange 10802 {id,idx} -> {code};
    notify_value_exchange_init 10826 {ve_info:value_exchange{id,preview_ts,
    start_ts,end_ts,exchange_data:*pair_int_int(),version,is_free_exchange}}.
  * errcode: 8701 exchange_num_over, 51 item_not_enough, 3503 generic.

Schedule (ESTIMATED offset, duration client-confirmed): paired with Frosty
Fortune 2415001 / Frozen Soil pass 2416001 28-day cycle (offset 15 days);
main event runs server days 16..22 (7 days) and the shop stays open 8 days
(server days 16..23, cycle_start+15d .. +23d), matching prefab duration
691200s and guides saying Emporium stays one extra day.  Furnace >= 6 +
server day >= 8 keeps fresh F1/day1 accounts on the 56-push baseline.

Run:  python -X utf8 tools/gen_frozen_exchange_config.py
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
ACTIVITY_ID = 2702003
CURRENCY = 620116
OUT = ROOT / "tools" / "frozen_exchange_config.json"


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
    rows = []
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
            rows.append((int(k), d))
    elif isinstance(table, list):
        for i, v in enumerate(table):
            if isinstance(v, list) and len(v) == 0:
                v = {}
            if not isinstance(v, dict):
                continue
            d = json.loads(json.dumps(defaults)) if defaults else {}
            d.update(v)
            rows.append((i + 1, d))
    return rows, defaults, refs


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def int_list(v) -> list[int]:
    out = []
    if isinstance(v, list):
        for x in v:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                pass
    return out


def main() -> None:
    # ---- good_value_conf rows for 2702003 ----
    conf_rows, conf_defaults, _ = parse_config("game_config_default_good_value_conf")
    versions = []
    for idx, r in conf_rows:
        if int(r.get("activity_id") or 0) != ACTIVITY_ID:
            continue
        if int(r.get("currency") or 0) != CURRENCY:
            raise SystemExit("version currency mismatch: %r" % (r.get("currency"),))
        versions.append({
            "index": int(idx),
            "group": int(r["group"]),
            "open_time": int(r.get("open_time") or 0),
            "activity_id": ACTIVITY_ID,
            "currency": int(r.get("currency") or CURRENCY),
            "mail": int(r.get("mail") or 0),
            "item_exchange": int_list(r.get("item_exchange") or []),
            "activity_icon": str(r.get("activity_icon") or ""),
            "hero": int(r.get("hero") or 0),
            "secend_group": int_list(r.get("secend_group") or []),
            "gift": int_list(r.get("gift") or []),
            "calendar_preview_reward": int_list(r.get("calendar_preview_reward") or []),
        })
    versions.sort(key=lambda v: int(v["open_time"]))
    if len(versions) != 21:
        raise SystemExit("expected 21 versions, got %d" % len(versions))
    if [v["group"] for v in versions] != list(range(1001, 1022)):
        raise SystemExit("unexpected version groups: %r" % [v["group"] for v in versions])
    if [v["open_time"] for v in versions] != [1, 89, 145, 173, 229, 313, 397, 481, 565,
                                             617, 701, 785, 901, 985, 1037, 1121, 1205,
                                             1289, 1373, 1457, 1541]:
        raise SystemExit("unexpected open_time ladder")
    if any(v["item_exchange"] != [100092, 1] or v["mail"] != 10116 for v in versions):
        raise SystemExit("unexpected item_exchange/mail in good_value_conf")
    groups = {v["group"] for v in versions}

    # ---- good_value goods rows for these groups ----
    goods_rows, goods_defaults, _ = parse_config("game_config_default_good_value")
    goods = []
    for idx, r in goods_rows:
        if int(r.get("group") or 0) not in groups:
            continue
        if int(r.get("currency") or 0) != CURRENCY or int(r.get("table") or 0) != 1:
            raise SystemExit("unexpected goods row %d: %r" % (idx, r))
        goods.append({
            "idx": int(idx),
            "group": int(r["group"]),
            "table": int(r.get("table") or 1),
            "item_id": int(r.get("item_id") or 0),
            "item_num": int(r.get("item_num") or 1),
            "price": int(r.get("price") or 0),
            "currency": int(r.get("currency") or CURRENCY),
            "limit_num": int(r.get("limit_num") or 0),
            "limit_type": int(r.get("limit_type") or 0),
            "limit_buy": int_list(r.get("limit_buy") or []),
            "order": int(r.get("order") or 1),
            "limit_des": str(r.get("limit_des") or ""),
            "limit_tips": str(r.get("limit_tips") or ""),
            "item_banner": str(r.get("item_banner") or ""),
            "tag_icon": str(r.get("tag_icon") or ""),
            "tag_tips": str(r.get("tag_tips") or ""),
            "tag_discount": list(r.get("tag_discount") or []),
            "extra_item": int_list(r.get("extra_item") or []),
        })
    goods.sort(key=lambda g: (g["group"], g["order"], g["idx"]))
    per_group = {g: [x for x in goods if x["group"] == g] for g in sorted(groups)}
    if len(goods) != 313:
        raise SystemExit("expected 313 goods rows, got %d" % len(goods))
    if len(per_group[1001]) != 13 or any(len(per_group[g]) != 15 for g in range(1002, 1022)):
        raise SystemExit("unexpected goods row counts per group")
    # sanity checks on group 1001 key rows
    by_idx = {g["idx"]: g for g in goods}
    if (by_idx[100101]["item_id"], by_idx[100101]["price"], by_idx[100101]["limit_num"],
            by_idx[100101]["limit_type"]) != (500240, 5, 5, 1):
        raise SystemExit("100101 mismatch")
    if (by_idx[100102]["item_id"], by_idx[100102]["price"], by_idx[100102]["limit_num"],
            by_idx[100102]["limit_buy"]) != (302508, 1500, 1, [67, 6000060, 75, 302508]):
        raise SystemExit("100102 mismatch")
    if (by_idx[100111]["item_id"], by_idx[100111]["item_num"], by_idx[100111]["price"]) != (115, 1000, 5):
        raise SystemExit("100111 mismatch")
    if (by_idx[100110]["item_id"], by_idx[100110]["price"], by_idx[100110]["limit_num"]) != (100093, 1, 99999):
        raise SystemExit("100110 mismatch")
    if (by_idx[102106]["item_id"], by_idx[102112]["item_num"]) != (501045, 1600):
        raise SystemExit("1021 rows mismatch")

    # ---- prefab, mail config, item exchange ----
    prefabs = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    prefab = json.loads(json.dumps(prefabs.get(ACTIVITY_ID) or prefabs.get(str(ACTIVITY_ID))))
    if prefab.get("activity_type") != 2702 or prefab.get("duration") != [691200, 0] \
            or prefab.get("ending_reminder_item") != CURRENCY:
        raise SystemExit("activity_prefab 2702003 mismatch: %r" % (prefab,))
    mail_rows, _md, _ = parse_config("game_config_default_mail_conf")
    mail_conf = next((r for i, r in mail_rows if i == 10116), None)
    if not mail_conf:
        raise SystemExit("mail_conf 10116 missing")
    items = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=False)["slot2"]
    conv_item = items.get("100092") or items.get(100092)
    if not conv_item:
        raise SystemExit("item 100092 missing")

    sys_conf = G.parse_lua_data("game_config_default_systemconfig", apply_buildmeta=False)
    sys_root = sys_conf.get("slot1") or sys_conf.get("slot0") or sys_conf

    out = {
        "meta": {
            "source": "client v1.35.46 Lua configs (good_value, good_value_conf, activity_prefab, "
                      "mail_conf, item_config) + ValueExchangeCtrl/Helper/Read Lua logic",
            "activity_id": ACTIVITY_ID,
            "activity_type": 2702,
            "client_name_key": "frozen_soil_store_001",
            "english_name": "Emporium of Enigma / Frozen Soil Exchange",
            "paired_activity_ids": [2415001, 2416001],
            "currency": CURRENCY,
            "currency_name": "Thorns of Enigma",
            "schedule_estimated": True,
            "duration_evidence": "activity_prefab[2702003].duration = [691200, 0] (8 days), ending_reminder_seconds [43200], ending_reminder_item 620116",
            "version_rule": "latest good_value_conf row for activity 2702003 with open_time <= server day (groups 1001..1021)",
            "leftover_rule": "at shop close leftover 620116 is removed and mailed with mail template 10116 as item 100092 x leftover (item_exchange [100092,1])",
            "limit_buy_rule": "LockCondition [67,dress_id,75,item_id]: 67 HaveDressUp (forever dress), 75 HaveItem (backpack count>0); HasOwn if ANY condition true -> non-buyable",
            "daily_limit_rule": "limit_type 1 goods reset exchange_data[idx] at UTC day change (ValueExchangeCtrl.OnNewDay); limit_type 0 persists for the event cycle",
            "unmodeled": ["free diamond exchange (table 2) and daily box (table 3) do not exist for 2702003; other 2702 activities are outside this module"],
            "notes": [
                "21 versions/groups 1001..1021 (313 goods rows) are client config; version selected by server day open_time.",
                "Shop window is 8 server days (cycle_start+15d..+23d = server days 16..23) so it stays open one extra day after Frosty Fortune / Frozen Soil pass end at day23 00:00; prefab duration 8 days, offset/cadence estimated.",
                "Leftover 620116 conversion happens at shop expiry tick (day24 00:00) or when a new cycle replaces an archived/expired state; mail 10116 cover pushed via notify_new_mail_syn and rewards collected through normal mail claim.",
                "Eligibility Furnace >= 6 + server day >= 8 keeps fresh F1/day1 accounts on the 56-push baseline.",
                "limit_buy in this client server has no dress-up equip system; HaveDressUp is approximated by backpack ownership of the paired item/dress id; all four limit_buy rows also list HaveItem on the direct item so ownership check is sufficient in practice.",
            ],
        },
        "schedule": {
            "cycle_days": 28, "offset_days": 15, "active_days": 8,
            "start_day": 16, "end_day": 23, "duration_sec": 691200,
            "furnace_min": 6, "min_server_day": 8, "estimated": True,
            "paired_activity_id": 2415001,
        },
        "prefab": prefab,
        "versions": versions,
        "goods": goods,
        "system": {
            "currency": CURRENCY,
            "mail_id": 10116,
            "mail_life": int(mail_conf.get("life") or 2592000),
            "item_exchange": [100092, 1],
            "conversion_item_use_type": int(conv_item.get("use_type") or 0),
        },
        "errors": {"8701": "exchange_num_over", "51": "item_not_enough", "3503": "condition"},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote", OUT.name, "bytes", OUT.stat().st_size)
    print("versions", len(versions), "open_times", [v["open_time"] for v in versions])
    print("goods", len(goods), "per_group", {g: len(per_group[g]) for g in (1001, 1002, 1021)})
    print("prefab", prefab.get("activity_name"), prefab.get("duration"), prefab.get("ending_reminder_seconds"))
    print("system", out["system"])
    print("g1001 idx/items", [(g["idx"], g["item_id"], g["item_num"], g["price"], g["limit_num"], g["limit_type"]) for g in per_group[1001]])


if __name__ == "__main__":
    main()
