"""Generate tools/thanksgiving_bp_config.json from client v1.35.46 configs.

Gourmet Rally / Thanksgiving BP (activity 2909001, activity_type 2909).

Client evidence:
  * activity_prefab[2909001]: type 2909, priority 1099, name key
    thanksgiving_alliancebp_ui_02 = "Gourmet Rally", desc key
    thanksgiving_alliancebp_desc_04 = "Hustle up and cook more dishes for
    your alliance!", icon activity_icon_2909001, calendar_show_reward
    [306510, 500220, 101] (BuildMeta calendar_show_rule 2).
  * thanksgiving_alliancebp_desc_01 (English language table):
      "1. Submit dishes in [Feast Preparations] to earn this event's Points,
       raise your level, and unlock rewards.
       2. [Fine Dining] and [Gastronomic Delights] can be purchased to unlock
       their respective reward tracks. They cannot be purchased after the
       event ends.
       3. Unclaimed rewards will be mailed to you after the event.
       4. Each pack can only be purchased once during the event."
    -> integral = personal points earned by submit_dishes in the Harvest
       Festival Feast Preparation menu (2906); tracks 2/3 are paid.
  * thanksgivng_bp_config[2909001]: group 1, bp_type 0, ex_point 0,
    currency_id 0, mail_bp 10149, mail_quit 10148, reward_num_show_button 5,
    jump [40056, 2906, 2906001] (Feast Preparation menu).
  * thanksgiving_bp_reward: 63 rows = 3 reward groups x 21 levels; integral
    thresholds 0, 3000, ..., 30000, 36000, ..., 90000; rewards01 (free /
    Ordinary Meal), rewards02 (Fine Dining, type 2), rewards03 (Gastronomic
    Delights, type 3). BuildMeta(slot2, <last row>) fills sparse rows.
  * thanksgiving_bp_group_condition: reward_group 1 (server_day 1, city_lv 0),
    reward_group 2 (server_day 70, city_lv 30), reward_group 3 (server_day
    225, city_lv 30); BuildMeta {group 1, war_zone_day 0, city_lv 30}.
  * thanksgiving_bp_gear: 290900101 payment_id 190499 type 2;
    290900102 payment_id 190999 type 3 (paid, no payment provider).
    BuildMeta {group 1, activity_id 2909001, get_now []}.
  * thanksgiving_bp_gear_client: 2909001001/002/003 types 1/2/3
    (Ordinary Meal / Fine Dining / Gastronomic Delights icons+names;
    default discount ["1","3214%"], type 3 discount ["1","4000%"]).
  * mail_conf 10148 (subType 148, 30 d) / 10149 (subType 149, 30 d).
  * errcode 11871..11878 err_thanksgiving_bp_*; protocols 15681..15683
    (req) and 15690..15692 (notify).

Schedule (estimated): activity_prefab[2909001] has no explicit duration; the
prefab BuildMeta default duration [604800, 0] = 7 days applies. The Gourmet
Rally is earned by Feast Preparation submissions, so the window follows the
Harvest Festival cycle used by feast_prep.py: 28-day cycle, offset 19, active
cycle days 20..26 (7 days, start = menu forecast start, end = menu Doing end
where submissions stop), serial_no = cycle_index + 1.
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

OUT = ROOT / "tools" / "thanksgiving_bp_config.json"
TMP = G.TMP_LUA
ACT_ID = 2909001

ERROR_CODES = {
    11871: "conf_not_exist",
    11872: "repeat_purchase",
    11873: "empty_reward",
    11874: "already_get",
    11875: "buy_fail_order_error",
    11876: "buy_fail_group_error",
    11877: "integral_not_enough",
    11878: "no_alliance",
}

PROTOCOLS = {
    "req_thanksgiving_bp_get_reward": 15681,
    "req_thanksgiving_bp_get_all_reward": 15682,
    "req_thanksgiving_bp_alliance_member_rank": 15683,
    "notify_thanksgiving_bp_info": 15690,
    "notify_thanksgiving_bp_purchase": 15691,
    "notify_thanksgiving_bp_integral_update": 15692,
}

TEXT_KEYS = [
    "thanksgiving_alliancebp_ui_01", "thanksgiving_alliancebp_ui_02",
    "thanksgiving_alliancebp_ui_03", "thanksgiving_alliancebp_ui_04",
    "thanksgiving_alliancebp_ui_05", "thanksgiving_alliancebp_ui_06",
    "thanksgiving_alliancebp_ui_07", "thanksgiving_alliancebp_ui_08",
    "thanksgiving_alliancebp_ui_09", "thanksgiving_alliancebp_desc_01",
    "thanksgiving_alliancebp_desc_02", "thanksgiving_alliancebp_desc_03",
    "thanksgiving_alliancebp_desc_04", "thanksgiving_alliancebp_desc_05",
    "thanksgiving_alliancebp_mail_01", "thanksgiving_alliancebp_mail_02",
    "thanksgiving_alliancebp_mail_03",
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


def _pairs(flat) -> list[list[int]]:
    out: list[list[int]] = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            try:
                out.append([int(flat[i]), int(flat[i + 1])])
            except (TypeError, ValueError):
                continue
    return out


def _pairs_out(pairs) -> list[dict]:
    seen: dict[int, int] = {}
    order: list[int] = []
    for p in pairs or []:
        iid, cnt = _int(p[0]), _int(p[1])
        if iid > 0 and cnt > 0:
            if iid not in seen:
                seen[iid] = 0
                order.append(iid)
            seen[iid] += cnt
    return [{"id": iid, "count": seen[iid]} for iid in order]


def _read(name: str) -> str:
    return (TMP / (name + ".lua")).read_text("utf-8", errors="replace")


def _slot_table(text: str, slot: str) -> dict | list:
    """Parse `<slot> = { ... }` (handles float keys like [2909001001.0])."""
    m = re.search(r"(?m)^" + re.escape(slot) + r" = \{", text)
    if not m:
        raise AssertionError("slot not found: " + slot)
    pos = text.index("{", m.start())
    end = G._balanced(text, pos)
    body = text[pos:end + 1]
    body = re.sub(r"\[(\d+)\.0\]", r"[\1]", body)
    return G._parse_table_value(body[1:-1], {})


def _slot_defaults(text: str, slot: str) -> dict:
    m = re.search(r"ConfigMeta\.BuildMeta\(" + re.escape(slot) + r",\s*", text)
    if not m:
        return {}
    pos = text.index("{", m.end())
    end = G._balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {})


def _apply_defaults(entries, defaults: dict) -> None:
    if not defaults:
        return
    for e in entries:
        if isinstance(e, dict):
            for k, v in defaults.items():
                if k not in e or e[k] is None:
                    e[k] = json.loads(json.dumps(v))


def _dict_entries(slot) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    if isinstance(slot, dict):
        for k, v in slot.items():
            if k == "_list":
                continue
            if isinstance(v, dict):
                out.append((str(k), v))
    elif isinstance(slot, list):
        for i, v in enumerate(slot):
            if isinstance(v, dict):
                out.append((str(i), v))
    return out


def build() -> dict:
    lang = LangEn()
    prefab = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    pr = prefab.get(ACT_ID) or {}
    assert pr, "activity_prefab 2909001 missing"
    name_key, desc_key = pr.get("activity_name"), pr.get("calendar_desc")
    activity = {
        "id": ACT_ID, "activity_type": _int(pr.get("activity_type")),
        "name_key": name_key, "name_en": str(lang.get(name_key) or "").strip(),
        "desc_key": desc_key, "desc_en": str(lang.get(desc_key) or "").strip(),
        "activity_icon": pr.get("activity_icon"), "main_icon_id": _int(pr.get("main_icon_id")),
        "calendar_color": pr.get("calendar_color"), "func_des": _int(pr.get("func_des")),
        "priority": _int(pr.get("priority")), "calendar_show_rule": _int(pr.get("calendar_show_rule"), 2),
        "calendar_show_reward": [int(x) for x in (pr.get("calendar_show_reward") or [])],
        "duration": [int(x) for x in (pr.get("duration") or [])],
    }
    assert activity["activity_type"] == 2909 and activity["name_en"] == "Gourmet Rally"
    assert activity["desc_en"] == "Hustle up and cook more dishes for your alliance!"
    assert activity["duration"] == [604800, 0], activity["duration"]

    # ---- config row -------------------------------------------------------
    cfg_raw = G.parse_lua_data("game_config_default_thanksgiving_bp_config")["slot0"]
    rows = [r for r in cfg_raw if isinstance(r, dict)] if isinstance(cfg_raw, list) else []
    cfg = next((r for r in rows if _int(r.get("activity_id")) == ACT_ID), None)
    assert cfg, "thanksgiving_bp_config 2909001 missing"
    config = {
        "activity_id": ACT_ID, "group": _int(cfg.get("group"), 1), "bp_type": _int(cfg.get("bp_type")),
        "ex_point": _int(cfg.get("ex_point")), "currency_id": _int(cfg.get("currency_id")),
        "mail_bp": _int(cfg.get("mail_bp"), 10149), "mail_quit": _int(cfg.get("mail_quit"), 10148),
        "reward_num_show_button": _int(cfg.get("reward_num_show_button"), 5),
        "infinite_rewards": [int(x) for x in (cfg.get("infinite_rewards") or [])],
        "jump": [int(x) for x in (cfg.get("jump") or [])],
    }
    assert config["jump"] == [40056, 2906, 2906001] and config["group"] == 1
    assert config["mail_bp"] == 10149 and config["mail_quit"] == 10148 and config["ex_point"] == 0

    # ---- rewards ----------------------------------------------------------
    rtext = _read("game_config_default_thanksgiving_bp_reward")
    rdata = G.parse_lua_data("game_config_default_thanksgiving_bp_reward")
    rrows = [r for r in rdata["slot2"] if isinstance(r, dict)]
    assert len(rrows) == 63, len(rrows)
    reward = []
    for r in rrows:
        row = {
            "reward_group": _int(r.get("reward_group")), "level": _int(r.get("level")),
            "integral_num": _int(r.get("integral_num")), "type": _int(r.get("type"), 1),
            "rewards01": _pairs(r.get("rewards01")), "rewards02": _pairs(r.get("rewards02")),
            "rewards03": _pairs(r.get("rewards03")),
        }
        assert row["reward_group"] in (1, 2, 3) and 1 <= row["level"] <= 21
        assert row["rewards03"], row
        reward.append(row)
    thresholds = [0, 3000, 6000, 9000, 12000, 15000, 18000, 21000, 24000, 27000, 30000,
                  36000, 42000, 48000, 54000, 60000, 66000, 72000, 78000, 84000, 90000]
    for g in (1, 2, 3):
        gr = [r for r in reward if r["reward_group"] == g]
        assert [r["level"] for r in gr] == list(range(1, 22)), g
        assert [r["integral_num"] for r in gr] == thresholds, g
        assert all(r["rewards01"] and r["rewards02"] for r in gr), g
    assert "type = 1" in rtext and "integral_num = 90000" in rtext

    # ---- gear (paid packs) ------------------------------------------------
    gtext = _read("game_config_default_thanksgiving_bp_gear")
    gslot = _slot_table(gtext, "slot1")
    gdef = _slot_defaults(gtext, "slot1")
    gentries = _dict_entries(gslot)
    _apply_defaults([v for _, v in gentries], gdef)
    gear = {}
    for k, v in gentries:
        assert _int(v.get("type")) in (2, 3)
        gear[str(_int(k))] = {
            "index": _int(k), "activity_id": _int(v.get("activity_id"), ACT_ID),
            "group": _int(v.get("group"), 1), "type": _int(v.get("type")),
            "payment_id": _int(v.get("payment_id")),
            "get_now": [int(x) for x in (v.get("get_now") or [])],
        }
    assert sorted(gear) == ["290900101", "290900102"], sorted(gear)
    assert gear["290900101"]["payment_id"] == 190499 and gear["290900101"]["type"] == 2
    assert gear["290900102"]["payment_id"] == 190999 and gear["290900102"]["type"] == 3

    # ---- gear_client (UI track metadata) ----------------------------------
    ctext = _read("game_config_default_thanksgiving_bp_gear_client")
    cslot = _slot_table(ctext, "slot1")
    cdef = _slot_defaults(ctext, "slot1")
    centries = _dict_entries(cslot)
    _apply_defaults([v for _, v in centries], cdef)
    gear_client = {}
    for k, v in centries:
        t = _int(v.get("type"))
        gname = str(v.get("gear_name") or "")
        disc = v.get("discount") or []
        gear_client[str(t)] = {
            "index": _int(k), "activity_id": _int(v.get("activity_id"), ACT_ID), "type": t,
            "gear_icon": str(v.get("gear_icon") or ""), "gear_name": gname,
            "gear_name_en": str(lang.get(gname) or "").strip(),
            "discount": [str(x) for x in (disc if isinstance(disc, list) else [])],
        }
    assert sorted(gear_client) == ["1", "2", "3"], sorted(gear_client)
    assert gear_client["1"]["gear_name_en"] == "Ordinary Meal"
    assert gear_client["2"]["gear_name_en"] == "Fine Dining"
    assert gear_client["3"]["gear_name_en"] == "Gastronomic Delights"
    assert gear_client["3"]["discount"] == ["1", "4000%"] and gear_client["2"]["discount"] == ["1", "3214%"]
    assert all(_int(v["index"]) // 1000 == ACT_ID for v in gear_client.values()), gear_client

    # ---- group conditions -------------------------------------------------
    qtext = _read("game_config_default_thanksgiving_bp_group_condition")
    qslot = _slot_table(qtext, "slot1")
    qdef = _slot_defaults(qtext, "slot1")
    qrows = [v for _, v in _dict_entries(qslot)] if isinstance(qslot, dict) else [v for v in qslot if isinstance(v, dict)]
    _apply_defaults(qrows, qdef)
    group_condition = []
    for v in qrows:
        group_condition.append({
            "reward_group": _int(v.get("reward_group")), "server_day": _int(v.get("server_day")),
            "city_lv": _int(v.get("city_lv")), "group": _int(v.get("group"), 1),
            "war_zone_day": _int(v.get("war_zone_day")),
        })
    group_condition.sort(key=lambda x: x["server_day"])
    assert [(r["server_day"], r["reward_group"], r["city_lv"]) for r in group_condition] == [
        (1, 1, 0), (70, 2, 30), (225, 3, 30)], group_condition

    # ---- mails ------------------------------------------------------------
    mdata = G.parse_lua_data("game_config_default_mail_conf")
    mslot = mdata["slot1"]
    mails = {}
    for mid in (config["mail_quit"], config["mail_bp"]):
        mr = mslot.get(mid) or mslot.get(str(mid)) or {}
        assert mr, "mail_conf %d missing" % mid
        mails[str(mid)] = {"life": _int(mr.get("life")), "sub_type": _int(mr.get("subType"))}
    assert mails["10148"] == {"life": 2592000, "sub_type": 148}
    assert mails["10149"] == {"life": 2592000, "sub_type": 149}

    # ---- errors (verified against errcode lua) ----------------------------
    elua = _read("game_proto_errcode")
    emap = {int(v): k for k, v in re.findall(r"err_thanksgiving_bp_([a-z0-9_]+) = (\d+)", elua)}
    for code, name in ERROR_CODES.items():
        assert emap.get(code) == name, (code, name, emap.get(code))
    assert len([c for c in emap if c not in ERROR_CODES]) == 0, emap
    errors = {str(c): "err_thanksgiving_bp_" + n for c, n in sorted(ERROR_CODES.items())}

    # ---- items ------------------------------------------------------------
    icslot = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_ids: set[int] = set(activity["calendar_show_reward"])
    for r in reward:
        for k in ("rewards01", "rewards02", "rewards03"):
            item_ids.update(p[0] for p in r[k])
    items = {}
    for iid in sorted(item_ids):
        ir = icslot.get(iid) or icslot.get(str(iid)) or {}
        nk = ir.get("name") or ("item_name_%d" % iid)
        items[str(iid)] = {"name_key": nk, "name_en": str(lang.get(nk) or "").strip(),
                           "in_item_config": bool(ir)}

    texts = {k: str(lang.get(k) or "") for k in TEXT_KEYS}
    assert all(texts.values()), [k for k, v in texts.items() if not v]
    assert "Submit dishes in" in texts["thanksgiving_alliancebp_desc_01"]

    return {
        "activity": activity, "config": config, "reward": reward, "gear": gear,
        "gear_client": gear_client, "group_condition": group_condition, "mails": mails,
        "errors": errors, "protocols": PROTOCOLS, "items": items, "texts": texts,
        "schedule": {"cycle_days": 28, "offset_days": 19, "active_days": 7, "grace_seconds": 0},
        "sources": {
            "activity_prefab": "activity_prefab[2909001]",
            "configs": "thanksgiving_bp_config/reward/gear/gear_client/group_condition, mail_conf 10148/10149",
            "client": "CommonSpecialPassCheckCtrl/Read/Helper, CommonSpecialPassCheckSubView/Item/RankSubView, English language table",
            "integral_source": "thanksgiving_alliancebp_desc_01: submit dishes in Feast Preparations -> event points (feast_prep menu submit_dishes gain_p 1:1)",
            "schedule": "estimated: 28-day cycle offset 19 -> cycle days 20..26 = 604800 s (activity_prefab BuildMeta duration [604800, 0]), aligned with feast_prep menu forecast start .. Doing end",
        },
    }


def main() -> None:
    cfg = build()
    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    print("wrote", OUT, len(out.encode("utf-8")), "bytes; rewards", len(cfg["reward"]),
          "gear", len(cfg["gear"]), "groups", len(cfg["group_condition"]),
          "items", len(cfg["items"]), "texts", len(cfg["texts"]),
          "errors", len(cfg["errors"]), "protocols", len(cfg["protocols"]))


if __name__ == "__main__":
    main()
