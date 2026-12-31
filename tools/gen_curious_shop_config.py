"""Generate tools/curious_shop_config.json from client v1.35.46 configs.

Curious Shop (activity 2702009, activity_type 2702, ValueExchange family) is
the Duck Market / Wander Theater (2953001) coin shop: it spends 620295 Duck
Coins obtained from Duck Market on goods listed in good_value for groups
5001..5008.

Client sources:
  * activity_prefab[2702009]: activity_type 2702, activity_name
    duckmarket_ui_41, calendar_desc duckmarket_ui_48, func_des 275,
    ending_reminder_item 620295, ending_reminder_seconds [43200],
    calendar_show_rule 1, calendar_show_reward [510001,600025,600024,600023],
    main_icon_id 447.  No `duration` field -> prefab BuildMeta default
    duration [604800, 0] = 7 days (one extra day after the 6-day Duck Market
    event; same pattern as FrozenExchange 8 days vs 7-day pass).
  * good_value_conf (8 rows for activity_id 2702009): groups 5001..5008 with
    open_time / sever_time: 5001(1), 5002(50), 5003(50, sever_time 70),
    5004(113), 5005(155), 5006(225), 5007(323), 5008(449); all currency
    620295, mail 10376, item_exchange [100001, 1], jump_activity [40036,2953],
    activity_icon activity_icon_2955001.  A row qualifies when server day >=
    open_time and server day >= sever_time (sever_time 0 = none); the
    qualifying row with the highest effective day (max(open_time,
    sever_time)) is the active version.
  * good_value (127 rows across groups 5001..5008; group counts 13, 13, 14,
    17, 17, 17, 18, 18): all table 1 (no table 2 free exchange / table 3
    daily box rows), currency 620295, no limit_buy, limit_type 0 (event
    total) 119 rows / limit_type 1 (UTC daily) 8 rows, item_num default 1.
  * item_config[620295]: expired 1, use_type 0, jump_id [40036,2702,2702009]
    (event coin, not directly consumable).  item_config[100001]: leftover
    conversion item (use_type 1, result_condition [101, 1] -> 1 gem per
    item).  mail_conf[10376]: life 1209600 (14 days), subType 376.
  * proto: req_value_exchange_exchange 10801 {id, idx, count} -> {code};
    req_value_exchange_free_exchange 10802 {id, idx} -> {code};
    notify_value_exchange_init 10826 {ve_info{id, preview_ts, start_ts,
    end_ts, exchange_data[*pair_int_int], version, is_free_exchange}}.
  * errcode: 8701 exchange_num_over, 51 item_not_enough, 3503 generic.

Schedule (ESTIMATED): paired with Duck Market 2953001 (28-day cycle anchored
to server open UTC midnight, active server days 9..14, Furnace >= 6 +
server day >= 8); the shop stays open 7 days, server days 9..15 (one extra
day after Duck Market ends).  Leftover 620295 converts at shop close to item
100001 x amount ([100001,1], 1:1) via mail template 10376.

Run:  python -X utf8 tools/gen_curious_shop_config.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

OUT = ROOT / "tools" / "curious_shop_config.json"
ACTIVITY_ID = 2702009
CURRENCY = 620295
GROUPS = list(range(5001, 5009))
EXPECTED_GROUP_SIZES = {5001: 13, 5002: 13, 5003: 14, 5004: 17,
                        5005: 17, 5006: 17, 5007: 18, 5008: 18}


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    return G.pairs(flat)


def main() -> None:
    prefab = G.parse_lua_data("game_config_default_activity_prefab", apply_buildmeta=False)["slot2"]
    pf = prefab.get(ACTIVITY_ID) or prefab.get(str(ACTIVITY_ID))
    assert pf and _int(pf.get("activity_type")) == 2702, pf
    assert _int(pf.get("ending_reminder_item")) == CURRENCY
    assert [_int(x) for x in (pf.get("ending_reminder_seconds") or [])] == [43200]
    assert not pf.get("duration"), "2702009 relies on prefab BuildMeta default duration"
    activity = {
        "id": ACTIVITY_ID,
        "activity_type": 2702,
        "name_key": str(pf.get("activity_name") or ""),
        "desc_key": str(pf.get("calendar_desc") or ""),
        "icon": str(pf.get("activity_icon") or ""),
        "main_icon_id": _int(pf.get("main_icon_id")),
        "func_des": _int(pf.get("func_des")),
        "priority": _int(pf.get("priority")),
        "calendar_show_rule": _int(pf.get("calendar_show_rule")),
        "calendar_show_reward": [_int(x) for x in (pf.get("calendar_show_reward") or [])],
        "ending_reminder_item": _int(pf.get("ending_reminder_item")),
        "ending_reminder_seconds": [_int(x) for x in (pf.get("ending_reminder_seconds") or [])],
        "duration": [604800, 0],
        "duration_source": "activity_prefab BuildMeta default duration [604800,0] (no explicit duration on 2702009)",
        "estimated_extra_day": "shop open 7 days = Duck Market 6-day event + 1 extra day (days 9..15)",
    }

    conf = G.parse_lua_data("game_config_default_good_value_conf", apply_buildmeta=True)["slot2"]
    crows = [(int(k), v) for k, v in conf.items()
             if isinstance(v, dict) and _int(v.get("activity_id")) == ACTIVITY_ID]
    assert len(crows) == 8, len(crows)
    versions = []
    for k, v in sorted(crows, key=lambda kv: kv[1].get("group")):
        grp = _int(v.get("group"))
        ot, st = _int(v.get("open_time")), _int(v.get("sever_time"))
        eff = max(ot, st) if ot > 0 else st
        versions.append({
            "conf_id": k, "group": grp, "open_time": ot, "sever_time": st,
            "effective_day": int(eff),
            "currency": _int(v.get("currency")),
            "mail": _int(v.get("mail")),
            "item_exchange": [_int(x) for x in (v.get("item_exchange") or [])],
            "jump_activity": [_int(x) for x in (v.get("jump_activity") or [])],
            "activity_icon": str(v.get("activity_icon") or ""),
        })
    assert [x["group"] for x in versions] == GROUPS, versions
    assert [x["effective_day"] for x in versions] == [1, 50, 70, 113, 155, 225, 323, 449], versions
    assert all(x["currency"] == CURRENCY and x["mail"] == 10376
               and x["item_exchange"] == [100001, 1]
               and x["jump_activity"] == [40036, 2953] for x in versions), versions

    gv = G.parse_lua_data("game_config_default_good_value", apply_buildmeta=True)["slot2"]
    goods = []
    for k, v in gv.items():
        if not isinstance(v, dict):
            continue
        grp = _int(v.get("group"))
        if grp not in GROUPS:
            continue
        idx = _int(k)
        assert idx > 0 and str(idx) == str(k), k
        item_id = _int(v.get("item_id"))
        assert item_id > 0, (k, v)
        row = {
            "idx": idx, "group": grp,
            "order": _int(v.get("order"), idx % 1000),
            "table": _int(v.get("table"), 1),
            "item_id": item_id,
            "item_num": max(1, _int(v.get("item_num"), 1)),
            "price": _int(v.get("price")),
            "currency": _int(v.get("currency"), CURRENCY),
            "limit_num": _int(v.get("limit_num")),
            "limit_type": _int(v.get("limit_type"), 0),
            "limit_des": str(v.get("limit_des") or ""),
            "limit_buy": [_int(x) for x in (v.get("limit_buy") or [])],
            "item_banner": str(v.get("item_banner") or ""),
            "tag_icon": str(v.get("tag_icon") or ""),
            "tag_discount": list(v.get("tag_discount") or []),
        }
        assert row["table"] == 1 and row["currency"] == CURRENCY
        assert row["price"] > 0 and row["limit_num"] > 0
        assert row["limit_type"] in (0, 1)
        assert row["limit_buy"] == []
        goods.append(row)
    assert len(goods) == 127, len(goods)
    sizes = Counter(g["group"] for g in goods)
    assert dict(sizes) == EXPECTED_GROUP_SIZES, dict(sizes)
    lt = Counter(g["limit_type"] for g in goods)
    assert dict(lt) == {0: 119, 1: 8}, dict(lt)

    items = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=True)["slot2"]
    coin = items.get(CURRENCY) or items.get(str(CURRENCY))
    ex_item = items.get(100001) or items.get("100001")
    assert coin and _int(coin.get("jump_id") and coin["jump_id"][0]) == 40036
    assert ex_item and [_int(x) for x in (ex_item.get("result_condition") or [])] == [101, 1]
    mail = None
    mails = G.parse_lua_data("game_config_default_mail_conf", apply_buildmeta=False)
    for v in mails.values():
        if isinstance(v, dict) and (10376 in v or "10376" in v):
            mail = v.get(10376) or v.get("10376")
            break
    assert mail, "mail_conf[10376] missing"

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2702009], good_value_conf (activity 2702009), "
                      "good_value groups 5001..5008, item_config 620295/100001, mail_conf[10376]",
            "generator": "tools/gen_curious_shop_config.py",
            "feature": "Curious Shop (Duck Market / Wander Theater coin shop, ValueExchange type 2702)",
            "schedule_estimated": {
                "cycle_days": 28, "offset_days": 8, "active_days": 7,
                "min_furnace": 6, "min_server_day": 8,
                "rule": "same 28-day cycle as Duck Market 2953001 (server days 9..14, 6 days); the shop "
                        "stays open 7 days (server days 9..15, one extra day) matching prefab default "
                        "duration 604800 and ending_reminder_seconds [43200]",
            },
            "version_rule": "qualifying good_value_conf row: server_day >= open_time and server_day >= "
                            "sever_time (sever_time 0 ignored); active version = qualifying row with the "
                            "highest max(open_time, sever_time), so 5001 days 1..49, 5002 days 50..69, "
                            "5003 days 70..112, 5004 days 113..154, 5005 days 155..224, 5006 days 225..322, "
                            "5007 days 323..448, 5008 days 449+",
            "exchange_rule": "620295 Duck Coins (from Duck Market 2953001 gacha/milestones) are spent on "
                             "good_value rows of the active version; limit_type 0 = event/version total, "
                             "limit_type 1 = daily reset at 00:00 UTC; no table 2/3 rows for 2702009",
            "exchange_item": {"id": 100001, "name_key": str(ex_item.get("name") or ""),
                              "desc_key": str(ex_item.get("desc") or ""),
                              "icon": str(ex_item.get("icon") or ""),
                              "result_condition": [101, 1]},
            "coin_item": {"id": CURRENCY, "name_key": str(coin.get("name") or ""),
                          "desc_key": str(coin.get("desc") or ""),
                          "icon": str(coin.get("icon") or ""), "expired": _int(coin.get("expired")),
                          "jump_id": [_int(x) for x in (coin.get("jump_id") or [])]},
            "expiry_rule": "at shop close leftover 620295 is removed and mailed as item 100001 x leftover "
                           "(item_exchange [100001,1] on every version, 1:1) via mail template 10376 "
                           "(life 1209600 = 14 days, subType 376)",
        },
        "schedule": {"cycle_days": 28, "offset_days": 8, "active_days": 7,
                     "furnace_min": 6, "min_server_day": 8, "estimated": True},
        "activity": activity,
        "system": {"currency": CURRENCY, "mail_id": 10376,
                   "mail_life": _int(mail.get("life"), 1209600),
                   "mail_subType": _int(mail.get("subType"), 376),
                   "item_exchange": [100001, 1], "item_id": 100001, "exchange_rate": 1},
        "versions": versions,
        "goods": goods,
        "errors": {"generic": 3503, "item_not_enough": 51, "exchange_num_over": 8701},
        "protocols": {"req_value_exchange_exchange": 10801,
                      "req_value_exchange_free_exchange": 10802,
                      "notify_value_exchange_init": 10826},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "versions", len(versions), "goods", len(goods),
          "groups", dict(sizes), "limit_type", dict(lt))


if __name__ == "__main__":
    main()
