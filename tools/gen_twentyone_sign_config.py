"""Generate tools/twentyone_sign_config.json from client v1.35.46 configs.

TwentyoneSign / "Home & Beyond" + "Home & Beyond Epic Pass"
(ActivityType/ActivityId 14, activity_prefab array entry 14).

Client evidence:
  * activity_prefab entry 14: activity_type 14, name twentyone_signin_ui_01 =
    "Home & Beyond", slogan twentyone_signin_ui_02 = "Log in daily and fight
    alongside your heroes!", icon activity_icon_14, banner activity_banner_14,
    priority 9, main_icon_id 2, calendar_show_rule 0, duration [],
    func_des 330 (illustrate_config[330] title/desc).
  * systemconfig.twentyone_sign: server_open_day 8, day_count 21,
    twentyone_sign_unlock 6, mail_id 10139, fourteen_sign_receive_all 3,
    day_duration 30. Sibling systemconfig.activity.function_open_conditon =
    [1, 6] (LockConditionDefine 1 = Stove / Furnace level 6).
  * twentyone_config: server_index 4002721 -> payment_id 190499,
    stamp ["1", "4500%"], no paid_rewards (BuildMeta _G.Empty_Table).
  * twentyone_signin: 21 rows keyed server_index * 100 + day
    (400272101..400272121); reward_1 free track, reward_2 Epic Pass track;
    BuildMeta defaults: type_1 1, type_2 1, server_index 4002721,
    reward_1 [500029,10], reward_2 [500027,10,101,100].
    Days 1/4/7 free reward_1 are HEAVY hero cards 50028/50027/50029
    (IDSection 50000..51999 -> IDType.Hero -> hero_config: Jasser, Seo-yoon,
    Lumak Bokan); the paid track grants their shards (500028/500027/500029)
    and resources/items. Hero duplicates convert per hero_config
    recruit_return ([shard, 10]).
  * mail_conf 10139: life 2592000 (30 days), subType 139; mail_content_0
    [1013901] title twentyone_signin_mail_01 = "[Home & Beyond] Event
    Rewards", cdes1 twentyone_signin_mail_03.
  * errors err_21day_*: 11501 not_open, 11502 exceed_sign_day, 11503
    already_get, 11504 conf_not_exist, 11505 reward_count_not_enough, 11506
    empty_reward, 11507 already_buy.
  * protocols: req_sign_21day_get_reward 15301 {day} -> {code};
    req_sign_21day_get_all_reward 15302 {} -> {code, rewards *item};
    notify_sign_21day_info 15311 {server_index, last_sign_ts, sign_days,
    free_award_record[], buy_award_record[], has_pay, start_ts};
    notify_sign_21day_purchase 15312 {};
    req_cheat_unlock_sign_21day 14005 {} -> {code} (GM cheat only).
  * TwentyoneSignCtrl: GetEndTs = start_ts + day_duration * 86400;
    GetFreeRewardState / GetEpicRewardState; OnRespGetReward marks free/paid
    records per day; OnRespGetAllReward loops 1..day_count and claims every
    eligible day; Panel shows Receive All when claimable days >=
    fourteen_sign_receive_all (3); PayCtrl purchase shows item preview
    (twentyone_signin_ui_03) and calls PayCtrl:Buy(conf, server_index).

Schedule (estimated, see config meta): window anchored to the server-open
day: start_ts = server day 8 00:00 UTC (server_open_day 8; matches the
client field comment "activity start time (0:00 on the opening day)"), window
length = day_duration 30 days (client end_ts formula). Sign-in track has
day_count 21 days. twentyone_sign_unlock 6 is read as the Furnace (Stove)
level needed to open the event (same 6 as systemconfig.activity
.function_open_conditon [1, 6]); a single server_index 4002721.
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

OUT = ROOT / "tools" / "twentyone_sign_config.json"
TMP = G.TMP_LUA
ACT_ID = 14
SERVER_INDEX = 4002721

ERROR_CODES = {
    11501: "err_21day_sign_not_open",
    11502: "err_21day_sign_exceed_sign_day",
    11503: "err_21day_sign_already_get",
    11504: "err_21day_sign_conf_not_exist",
    11505: "err_21day_sign_reward_count_not_enough",
    11506: "err_21day_empty_reward",
    11507: "err_21day_sign_already_buy",
}

PROTOCOLS = {
    "req_sign_21day_get_reward": 15301,
    "req_sign_21day_get_all_reward": 15302,
    "notify_sign_21day_info": 15311,
    "notify_sign_21day_purchase": 15312,
    "req_cheat_unlock_sign_21day": 14005,
}

TEXT_KEYS = [
    "twentyone_signin_ui_01", "twentyone_signin_ui_02", "twentyone_signin_ui_03",
    "twentyone_signin_desc_01", "twentyone_signin_mail_01", "twentyone_signin_mail_03",
]
ERROR_TEXT_KEYS = [f"err_21day_sign_{c}" for c in range(11501, 11507)]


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


def build() -> dict:
    lang = LangEn()

    # ---- activity_prefab entry 14 ------------------------------------------
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    pr = prefab.get(ACT_ID) or prefab.get(str(ACT_ID)) or {}
    assert pr, "activity_prefab entry 14 missing"
    name_key = pr.get("activity_name")
    slogan_key = pr.get("slogan")
    activity = {
        "id": ACT_ID, "activity_type": _int(pr.get("activity_type")),
        "name_key": name_key, "name_en": str(lang.get(name_key) or "").strip(),
        "slogan_key": slogan_key, "slogan_en": str(lang.get(slogan_key) or "").strip(),
        "activity_icon": pr.get("activity_icon"), "banner": pr.get("banner"),
        "main_icon_id": _int(pr.get("main_icon_id")),
        "priority": _int(pr.get("priority")),
        "calendar_show_rule": _int(pr.get("calendar_show_rule")),
        "func_des": _int(pr.get("func_des")),
        "duration": [int(x) for x in (pr.get("duration") or [])],
    }
    assert activity["activity_type"] == 14
    assert activity["name_key"] == "twentyone_signin_ui_01"
    assert activity["name_en"] == "Home & Beyond"
    assert activity["activity_icon"] == "activity_icon_14"
    assert activity["banner"] == "activity_banner_14"
    assert activity["priority"] == 9 and activity["main_icon_id"] == 2
    assert activity["calendar_show_rule"] == 0 and activity["duration"] == []
    assert activity["func_des"] == 330
    assert activity["slogan_en"] == "Log in daily and fight alongside your heroes!"

    # ---- systemconfig.twentyone_sign ---------------------------------------
    text = _read("game_config_default_systemconfig")
    m = re.search(r"twentyone_sign = \{([^}]*)\}", text, re.S)
    assert m, "systemconfig.twentyone_sign missing"
    fs = G._parse_table_value(m.group(1), {}) if hasattr(G, "_parse_table_value") else {}
    if not fs:
        fs = {}
        for part in m.group(1).replace("\n", " ").split(","):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                fs[k.strip()] = _int(v.strip(), v.strip())
    config = {
        "server_open_day": _int(fs.get("server_open_day"), 8),
        "day_count": _int(fs.get("day_count"), 21),
        "day_duration": _int(fs.get("day_duration"), 30),
        "unlock_furnace": _int(fs.get("twentyone_sign_unlock"), 6),
        "mail_id": _int(fs.get("mail_id"), 10139),
        "receive_all": _int(fs.get("fourteen_sign_receive_all"), 3),
    }
    assert config == {"server_open_day": 8, "day_count": 21, "day_duration": 30,
                      "unlock_furnace": 6, "mail_id": 10139, "receive_all": 3}, config
    am = re.search(r"\n\tactivity = \{\s*function_open_conditon = \{\s*(\d+),\s*(\d+)\s*\}", text)
    act_cond = [int(am.group(1)), int(am.group(2))] if am else []
    assert act_cond == [1, 6], act_cond

    # ---- twentyone_config (single server_index 4002721) --------------------
    cdata = G.parse_lua_data("game_config_default_twentyone_config")
    cslot = cdata.get("slot0") or cdata.get("slot1") or cdata.get("slot2") or {}
    centry = cslot.get(SERVER_INDEX) or cslot.get(str(SERVER_INDEX)) or {}
    assert centry, "twentyone_config 4002721 missing"
    stamp = [str(x) for x in (centry.get("stamp") or [])]
    variant = {
        "server_index": SERVER_INDEX,
        "payment_id": _int(centry.get("payment_id")),
        "stamp": stamp,
        "paid_rewards": _pairs(centry.get("paid_rewards")),
    }
    assert len(cslot) == 1 and variant["payment_id"] == 190499
    assert stamp == ["1", "4500%"] and variant["paid_rewards"] == []

    # ---- twentyone_signin (21 rows; BuildMeta defaults already applied) -----
    sdata = G.parse_lua_data("game_config_default_twentyone_signin")
    srows = sdata["slot2"]
    assert len(srows) == 21, len(srows)
    days: dict[str, dict] = {}
    for day in range(1, 22):
        key = SERVER_INDEX * 100 + day
        r = srows.get(key) or srows.get(str(key)) or {}
        assert _int(r.get("day")) == day, (day, r)
        assert _int(r.get("server_index")) == SERVER_INDEX, (day, r)
        r1 = _pairs(r.get("reward_1"))
        r2 = _pairs(r.get("reward_2"))
        assert r1 and r2, (day, r)
        days[str(day)] = {
            "day": day, "type_1": _int(r.get("type_1"), 1), "type_2": _int(r.get("type_2"), 1),
            "reward_1": r1, "reward_2": r2,
        }
    variant["days"] = days
    variants = {str(SERVER_INDEX): variant}
    # spot checks against the raw client table (BuildMeta defaults included)
    assert days["1"]["reward_1"] == [[50028, 1]] and days["1"]["reward_2"] == [[500028, 10], [306501, 1]]
    assert days["1"]["type_1"] == 2 and days["1"]["type_2"] == 1
    assert days["2"]["reward_1"] == [[500028, 10]] and days["2"]["reward_2"] == [[500028, 10], [101, 100]]
    assert days["2"]["type_1"] == 1
    assert days["4"]["reward_1"] == [[50027, 1]] and days["4"]["reward_2"] == [[500027, 10], [101, 100]]
    assert days["7"]["reward_1"] == [[50029, 1]] and days["7"]["reward_2"] == [[500029, 10], [500201, 20]]
    assert days["11"]["reward_2"] == [[500027, 20], [500220, 1]]
    assert days["18"]["reward_1"] == [[500029, 10]] and days["18"]["reward_2"] == [[500029, 30], [101, 500]]
    assert days["19"]["reward_1"] == [[500028, 15]] and days["19"]["reward_2"] == [[500028, 40], [500211, 10]]
    assert days["20"]["reward_1"] == [[500027, 15]] and days["20"]["reward_2"] == [[500027, 40], [101, 500]]
    assert days["21"]["reward_1"] == [[500029, 15]] and days["21"]["reward_2"] == [[500029, 40], [500220, 1]]
    assert all(d["type_2"] == 1 for d in days.values())

    # ---- mail 10139 --------------------------------------------------------
    mconf = G.parse_lua_data("game_config_default_mail_conf")["slot1"]
    mr = mconf.get(10139) or mconf.get("10139") or {}
    assert mr, "mail_conf 10139 missing"
    texts = {k: str(lang.get(k) or "") for k in TEXT_KEYS}
    assert all(texts.values()), [k for k, v in texts.items() if not v]
    err_texts = {k: str(lang.get(k) or "") for k in ERROR_TEXT_KEYS}
    assert texts["twentyone_signin_ui_01"] == "Home & Beyond"
    assert texts["twentyone_signin_ui_03"] == "Unlock the Home & Beyond Epic Pass."
    assert texts["twentyone_signin_mail_01"] == "[Home & Beyond] Event Rewards"
    assert texts["twentyone_signin_mail_03"] == \
        "Here are your earned but unclaimed rewards from the [Home & Beyond] event."
    assert texts["twentyone_signin_desc_01"].startswith("1. Keep signing in during the event")
    mails = {"10139": {
        "life": _int(mr.get("life")), "sub_type": _int(mr.get("subType")),
        "title": texts["twentyone_signin_mail_01"], "content": texts["twentyone_signin_mail_03"],
    }}
    assert mails["10139"]["life"] == 2592000 and mails["10139"]["sub_type"] == 139
    mc = G.parse_lua_data("game_config_default_mail_content_0")["slot2"]
    mcr = mc.get(1013901) or mc.get("1013901") or {}
    assert mcr.get("title") == "twentyone_signin_mail_01"
    assert mcr.get("cdes1") == "twentyone_signin_mail_03" and _int(mcr.get("subType")) == 139

    # ---- errors (verified against errcode lua) -----------------------------
    elua = _read("game_proto_errcode")
    emap = {int(v): k for k, v in re.findall(r"(err_21day_[a-z0-9_]+) = (\d+)", elua)}
    assert emap == ERROR_CODES, (emap, ERROR_CODES)
    errors = {str(c): n for c, n in sorted(ERROR_CODES.items())}

    # ---- items (hero cards / resources / items) ----------------------------
    hc = G.parse_lua_data("game_config_default_hero_config")["slot2"]
    icslot = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_ids: set[int] = set()
    for d in days.values():
        for field in ("reward_1", "reward_2"):
            item_ids.update(int(p[0]) for p in d[field])
    assert item_ids == {101, 50027, 50028, 50029, 306501, 500027, 500028, 500029,
                        500201, 500211, 500220}, sorted(item_ids)
    items: dict[str, dict] = {}
    for iid in sorted(item_ids):
        if 50000 <= iid <= 51999:  # IDSection Hero range
            hr = hc.get(iid) or hc.get(str(iid)) or {}
            nk = hr.get("name") or ("hero_name_%d" % iid)
            rr = hr.get("recruit_return") or []
            items[str(iid)] = {
                "kind": "hero", "name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                "in_hero_config": bool(hr), "quality": _int(hr.get("quality")),
                "shard_item": 500000 + (iid - 50000),
                "duplicate_return": [int(rr[0]), int(rr[1])] if len(rr) >= 2 else [],
            }
        elif 101 <= iid <= 199:  # IDSection Res range
            nk = "resource_name_%d" % iid
            items[str(iid)] = {
                "kind": "resource", "name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                "in_item_config": False,
            }
        else:
            ir = icslot.get(iid) or icslot.get(str(iid)) or {}
            nk = ir.get("name") or ("item_name_%d" % iid)
            items[str(iid)] = {
                "kind": "item", "name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                "in_item_config": bool(ir),
            }
    assert items["50028"]["name_en"] == "Jasser" and items["50028"]["duplicate_return"] == [500028, 10]
    assert items["50027"]["name_en"] == "Seo-yoon" and items["50027"]["duplicate_return"] == [500027, 10]
    assert items["50029"]["name_en"] == "Lumak Bokan" and items["50029"]["duplicate_return"] == [500029, 10]
    assert items["101"]["kind"] == "resource" and items["101"]["name_en"] == "Gems"
    assert items["306501"]["name_en"] == "Action Emote: Tears"
    assert items["500028"]["name_en"] == "Jasser Shard"

    return {
        "activity": activity, "config": config,
        "activity_open_condition": act_cond,
        "variants": variants, "mails": mails, "errors": errors,
        "protocols": PROTOCOLS, "items": items,
        "texts": texts, "error_texts": err_texts,
        "schedule": {
            "anchor": "server-open day (account created UTC midnight = server day 1 00:00)",
            "server_open_day": 8, "unlock_furnace": 6,
            "day_duration": 30, "day_count": 21,
            "estimated": True,
        },
        "sources": {
            "activity_prefab": "activity_prefab entry 14 (activity_type 14, twentyone_signin_ui_01 Home & Beyond)",
            "configs": "systemconfig.twentyone_sign, systemconfig.activity.function_open_conditon, twentyone_config, twentyone_signin, mail_conf 10139, mail_content_0 1013901, hero_config, item_config",
            "client": "TwentyoneSignCtrl/Read/Helper, TwentyoneSignPanel/Item, ActivityDefine, LockConditionDefine (149 TwentyoneSignCanBuy), ItemDefine IDSection",
            "schedule": "estimated: window = server-open day 8 00:00 UTC + day_duration 30 days (client end_ts = start_ts + day_duration*86400); unlock_furnace 6 = twentyone_sign_unlock / systemconfig.activity.function_open_conditon [1 Stove, 6]; one-shot per account, no repeat config",
        },
    }


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    print("wrote", OUT, len(out.encode("utf-8")), "bytes; variants", len(cfg["variants"]),
          "days", sum(len(v["days"]) for v in cfg["variants"].values()),
          "items", len(cfg["items"]), "texts", len(cfg["texts"]) + len(cfg["error_texts"]),
          "errors", len(cfg["errors"]), "protocols", len(cfg["protocols"]))


if __name__ == "__main__":
    main()
