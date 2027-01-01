"""Generate tools/fourteen_sign_config.json from client v1.35.46 configs.

FourteenSign / "Sign-in & Earn It" + "Epic-7 Pass" (ActivityType/ActivityId 3).

Client evidence:
  * activity_prefab array entry 3 (pseudo activity id 3): activity_type 3,
    name key 14day_sign_in_ui_01 = "Sign-in & Earn It", icon
    activity_icon_3, priority 8, calendar_show_rule 0, duration [].
  * texts: 14day_sign_in_ui_01 "Sign-in & Earn It", ui_02 "Sign in everyday
    to receive loads of rewards!", ui_03 "Epic-7 Pass", ui_04 "No Epic-7 Pass
    purchases", btn_01 "Unlock Epic-7 Pass"; mail_title_010 "[Sign-in & Earn
    It] Event Reward", mail_text_012 "Here are your earned but unclaimed
    rewards from the [Sign-in & Earn It] event. Please remember to claim
    them."
  * systemconfig.fourteen_sign: mail_id 10024, day_count 7,
    fourteen_sign_receive_all 3.
  * fourteenday_config: 3 server indexes (5004001..5004003) with condition
    pairs [Stove, 30, OpenServerDay, 70] (5004002) and [Stove, 30,
    BattleFieldDay, 701] (5004003); 5004001 has no condition (fallback).
    BuildMeta: payment_id 190099, alliance_gift 90101, paid_rewards [].
    LockConditionDefine: 1 Stove (Furnace level), 10 OpenServerDay,
    11 BattleFieldDay.
  * fourteenday_sign_in: 21 rows = 3 server_index x 7 days (key server_index
    * 100 + day); reward_1 free track, reward_2 Epic-7 Pass track. BuildMeta
    (slot2) fills sparse rows with the last-row defaults (day 7 /
    server_index 5004003 / reward_1 [200302,1] / reward_2 [500200,5,
    500210,5]).
  * mail_conf 10024: life 1209600 (14 days), subType 24.
  * errors err_14day_*: 7501 not_open, 7502 exceed_sign_day, 7503
    already_get, 7504 conf_not_exist, 7505 reward_count_not_enough, 7506
    empty_reward, 7507 already_buy.
  * protocols: req_fourteen_sign_get_reward 9701 {day} -> {code};
    req_fourteen_sign_get_all_reward 9702 -> {code, rewards *item};
    notify_fourteen_sign_info 9731 {server_index, last_sign_ts, sign_days,
    free_award_record[], buy_award_record[], has_pay};
    notify_fourteen_purchase 9732 {}.

Schedule (estimated): 28-day cycle anchored to account creation UTC midnight,
active cycle days 17..28 (offset 16, 12 days; the sign-in track has 7 days -
day_count - leaving 5 spare days). The event must be available to old servers
too (server_index conditions require server day >= 70 / >= 701 and Stove 30),
so it repeats each 28-day cycle; server_index is chosen at each cycle start.
The offset keeps the day 1/2/4/5/7/8/15/16 init-push fixtures intact.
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
from gen_thanksgiving_bp_config import (  # noqa: E402
    _slot_table, _slot_defaults, _apply_defaults, _dict_entries, _pairs,
)

OUT = ROOT / "tools" / "fourteen_sign_config.json"
TMP = G.TMP_LUA
ACT_ID = 3

ERROR_CODES = {
    7501: "err_14day_sign_not_open",
    7502: "err_14day_sign_exceed_sign_day",
    7503: "err_14day_sign_already_get",
    7504: "err_14day_sign_conf_not_exist",
    7505: "err_14day_sign_reward_count_not_enough",
    7506: "err_14day_empty_reward",
    7507: "err_14day_already_buy",
}

PROTOCOLS = {
    "req_fourteen_sign_get_reward": 9701,
    "req_fourteen_sign_get_all_reward": 9702,
    "notify_fourteen_sign_info": 9731,
    "notify_fourteen_purchase": 9732,
}

CONDITION_TYPES = {"1": "Stove", "10": "OpenServerDay", "11": "BattleFieldDay"}

TEXT_KEYS = [
    "14day_sign_in_ui_01", "14day_sign_in_ui_02", "14day_sign_in_ui_03",
    "14day_sign_in_ui_04", "14day_sign_in_btn_01", "mail_title_010", "mail_text_012",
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


def build() -> dict:
    lang = LangEn()

    # ---- pseudo activity (activity_prefab array part, index 3) ------------
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    entries = prefab.get("_list") or []
    pr = entries[ACT_ID - 1] if len(entries) >= ACT_ID else {}
    assert pr, "activity_prefab array entry 3 missing"
    name_key = pr.get("activity_name")
    activity = {
        "id": ACT_ID, "activity_type": _int(pr.get("activity_type")),
        "name_key": name_key, "name_en": str(lang.get(name_key) or "").strip(),
        "activity_icon": pr.get("activity_icon"), "main_icon_id": _int(pr.get("main_icon_id")),
        "priority": _int(pr.get("priority")), "calendar_show_rule": _int(pr.get("calendar_show_rule")),
        "duration": [int(x) for x in (pr.get("duration") or [])],
    }
    assert activity["activity_type"] == 3 and activity["name_en"] == "Sign-in & Earn It"
    assert activity["activity_icon"] == "activity_icon_3"

    # ---- systemconfig.fourteen_sign ---------------------------------------
    sys_raw = G.parse_lua_data("game_config_default_systemconfig")
    sys_slot = sys_raw.get("slot1") or sys_raw.get("slot2") or sys_raw.get("slot0")
    if isinstance(sys_slot, str) or not isinstance(sys_slot, dict):
        # parse directly from the lua text as a fallback
        text = _read("game_config_default_systemconfig")
        i = text.find("fourteen_sign = {")
        assert i > 0
        m = re.search(r"fourteen_sign = \{([^}]*)\}", text[i:i + 400])
        body = "{" + m.group(1) + "}"
        fs = G._parse_table_value(body[1:-1], {})
    else:
        fs = sys_slot.get("fourteen_sign") or {}
    assert fs, "systemconfig.fourteen_sign missing"
    config = {
        "day_count": _int(fs.get("day_count"), 7),
        "mail_id": _int(fs.get("mail_id"), 10024),
        "receive_all": _int(fs.get("fourteen_sign_receive_all"), 3),
    }
    assert config == {"day_count": 7, "mail_id": 10024, "receive_all": 3}, config

    # ---- fourteenday_config variants (slot1 + BuildMeta defaults) ---------
    ctext = _read("game_config_default_fourteenday_config")
    cslot = _slot_table(ctext, "slot1")
    cdef = _slot_defaults(ctext, "slot1")
    centries = _dict_entries(cslot)
    _apply_defaults([v for _, v in centries], cdef)
    variants: dict[str, dict] = {}
    for k, v in centries:
        si = _int(k)
        cond = [int(x) for x in (v.get("condition") or [])]
        assert len(cond) % 2 == 0
        stamp = [str(x) for x in (v.get("stamp") or [])]
        variants[str(si)] = {
            "server_index": si, "condition": cond, "condition_pairs": [
                {"type": cond[i], "name": CONDITION_TYPES.get(str(cond[i]), ""), "value": cond[i + 1]}
                for i in range(0, len(cond), 2)],
            "stamp": stamp, "payment_id": _int(v.get("payment_id")),
            "alliance_gift": _int(v.get("alliance_gift")),
            "paid_rewards": _pairs(v.get("paid_rewards")),
        }
    assert sorted(variants) == ["5004001", "5004002", "5004003"], sorted(variants)
    assert variants["5004001"]["condition"] == [] and variants["5004001"]["stamp"] == ["1", "5226%"]
    assert variants["5004002"]["condition"] == [1, 30, 10, 70] and variants["5004002"]["stamp"] == ["1", "7111%"]
    assert variants["5004003"]["condition"] == [1, 30, 11, 701] and variants["5004003"]["stamp"] == ["1", "7616%"]
    assert all(v["payment_id"] == 190099 and v["alliance_gift"] == 90101 and v["paid_rewards"] == []
               for v in variants.values())

    # ---- fourteenday_sign_in (slot2 BuildMeta applied by parser) ----------
    sdata = G.parse_lua_data("game_config_default_fourteenday_sign_in")
    srows = sdata["slot2"]
    for si in ("5004001", "5004002", "5004003"):
        days: dict[str, dict] = {}
        for day in range(1, 8):
            key = int(si) * 100 + day
            r = srows.get(key) or srows.get(str(key)) or {}
            r1 = _pairs(r.get("reward_1"))
            r2 = _pairs(r.get("reward_2"))
            assert _int(r.get("day")) == day and _int(r.get("server_index")) == int(si), (si, day, r)
            assert r1 and r2, (si, day, r)
            days[str(day)] = {"day": day, "reward_1": r1, "reward_2": r2}
        assert len(days) == 7
        variants[si]["days"] = days
    v1 = variants["5004001"]["days"]
    v2 = variants["5004002"]["days"]
    v3 = variants["5004003"]["days"]
    assert v1["1"]["reward_1"] == [[100003, 1]] and v1["1"]["reward_2"] == [[100004, 1], [500220, 1]]
    assert v1["4"]["reward_1"] == [[100072, 1]] and v1["4"]["reward_2"] == [[500200, 5], [500210, 5]]
    assert v1["7"]["reward_1"] == [[500221, 1]] and v1["7"]["reward_2"] == [[500221, 1], [500220, 1]]
    assert v2["2"]["reward_2"] == [[200103, 1], [100081, 5]] and v2["4"]["reward_1"] == [[600021, 50]]
    assert v2["6"]["reward_1"] == [[200302, 1]] and v2["7"]["reward_1"] == [[600022, 1]]
    assert v3["2"]["reward_2"] == [[200103, 1], [100081, 7]] and v3["6"]["reward_2"] == [[200303, 1], [100081, 8]]
    assert v3["6"]["reward_1"] == [[200302, 1]] and v3["7"]["reward_2"] == [[600023, 2], [500220, 1]]

    # ---- mail 10024 -------------------------------------------------------
    mdata = G.parse_lua_data("game_config_default_mail_conf")
    mslot = mdata["slot1"]
    mr = mslot.get(config["mail_id"]) or mslot.get(str(config["mail_id"])) or {}
    assert mr, "mail_conf 10024 missing"
    texts = {k: str(lang.get(k) or "") for k in TEXT_KEYS}
    assert all(texts.values()), [k for k, v in texts.items() if not v]
    mails = {str(config["mail_id"]): {
        "life": _int(mr.get("life")), "sub_type": _int(mr.get("subType")),
        "title": texts["mail_title_010"], "content": texts["mail_text_012"],
    }}
    assert mails["10024"] == {"life": 1209600, "sub_type": 24,
                              "title": "[Sign-in & Earn It] Event Reward",
                              "content": "Here are your earned but unclaimed rewards from the [Sign-in & Earn It] event. Please remember to claim them."}

    # ---- errors (verified against errcode lua) ----------------------------
    elua = _read("game_proto_errcode")
    emap = {int(v): k for k, v in re.findall(r"(err_14day_[a-z0-9_]+) = (\d+)", elua)}
    assert emap == ERROR_CODES, (emap, ERROR_CODES)
    errors = {str(c): n for c, n in sorted(ERROR_CODES.items())}

    # ---- items ------------------------------------------------------------
    icslot = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_ids: set[int] = set()
    for v in variants.values():
        for d in v["days"].values():
            item_ids.update(p[0] for p in d["reward_1"])
            item_ids.update(p[0] for p in d["reward_2"])
    items = {}
    for iid in sorted(item_ids):
        ir = icslot.get(iid) or icslot.get(str(iid)) or {}
        nk = ir.get("name") or ("item_name_%d" % iid)
        items[str(iid)] = {"name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                           "in_item_config": bool(ir)}

    return {
        "activity": activity, "config": config, "variants": variants,
        "condition_types": CONDITION_TYPES, "mails": mails, "errors": errors,
        "protocols": PROTOCOLS, "items": items, "texts": texts,
        "schedule": {"cycle_days": 28, "offset_days": 16, "active_days": 12, "grace_seconds": 0},
        "sources": {
            "activity_prefab": "activity_prefab array entry 3 (activity_type 3, 14day_sign_in_ui_01)",
            "configs": "systemconfig.fourteen_sign, fourteenday_config, fourteenday_sign_in, mail_conf 10024, item_config",
            "client": "FourteenSignCtrl/Read/Helper, FourteenSignPanel/Item, LockConditionDefine (1 Stove, 10 OpenServerDay, 11 BattleFieldDay)",
            "schedule": "estimated: 28-day cycle offset 16 -> cycle days 17..28 (12 days); chosen to keep day 1/2/4/5/7/8/15/16 init-push fixtures; server_index chosen per cycle by Furnace level + server day",
        },
    }


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    n_days = sum(len(v["days"]) for v in cfg["variants"].values())
    print("wrote", OUT, len(out.encode("utf-8")), "bytes; variants", len(cfg["variants"]),
          "days", n_days, "items", len(cfg["items"]), "texts", len(cfg["texts"]),
          "errors", len(cfg["errors"]), "protocols", len(cfg["protocols"]))


if __name__ == "__main__":
    main()
