"""Generate tools/thanksgiving_sign_config.json from client v1.35.46 configs.

Thanksgiving Seven Days / CommonSevenDays sign-in family (activity_type 2905):
  * activity_prefab[2905001..2905004] (BuildMeta prefab defaults apply:
    duration [604800,0] = 7 days, calendar_show_rule 2, etc.):
      2905001 Harvest Messages  (thanksgivingday_sign_ui_01 / _ui_07)
      2905002 Holiday Greetings  (festival_sign_ui_01 / festival_sign_txt_01)
      2905003 Colorful Greetings (festival_sign_ui_03 / festival_sign_txt_02)
      2905004 Colorful Greetings (festival_sign_ui_03 / festival_sign_txt_02)
  * thanksgivingday_sign (BuildMeta defaults day=7, server_index=290500401,
    reward_1=[500220,1], reward_2=[]): 7 days for each server_index
    290500101..290500401 (activity_id 2905001..2905004 x 100 + 1), each day
    has flat reward_1 (free) and reward_2 (paid) item pairs.  The 292400101
    rows belong to GardenSign (handled by garden_activity.py) and are skipped.
  * thanksgivingday_config (slot1 + BuildMeta defaults alliance_gift 0,
    item_1 620201, item_2 100095, payment_id 190099, condition [], stamp
    ["1","9374%"]; per activity overrides: 290500101 item_1 620132, stamp
    ["1","4646%"]; 290500301 stamp ["1","4586%"]):
    paid-track pass config (item_1/item_2/payment_id/stamp/condition).
  * CommonSevenDaysCtrl / CommonSevenDaysHelper / CommonSevenDaysRead:
    sign_days = unlocked days (free reward claimable when day <= sign_days),
    has_pay unlocks paid reward_2 track, free_award_record / buy_award_record
    lists claimed days, last_sign_ts, serial_no, server_index.
    Proto:
      req_thanksgiving_sign_get_reward 15601 {id, day} ->
        {code, received_mark[{day, receive_type[{k,v}]}]}
      req_thanksgiving_sign_get_all_reward 15602 {id} -> {code, rewards[{id,count}],
        received_mark[{day, receive_type[{k,v}]}]}
      notify_thanksgiving_sign_info 15610 {info{id, start_ts, end_ts,
        serial_no, server_index, last_sign_ts, sign_days,
        free_award_record[], buy_award_record[], has_pay}}
      notify_thanksgiving_sign_purchase 15611 {id}
    Errors (game_proto_errcode): 11821 not_open, 11822 exceed_sign_day,
      11823 already_get, 11824 conf_not_exist, 11825 reward_count_not_enough,
      11826 empty_reward, 11827 repeat_purchase, 11828 buy_server_index_error.
    Reward types: 1 = free, 2 = paid (ordinary purchase).

Schedule (ESTIMATED): client config has no calendar/open day for the four
seasonal variants (real events follow calendar holidays).  Server schedule:
28-day cycle anchored to the natural account opening UTC midnight, sign-in
active cycle days 2..8 (offset 1 day, 7 days = prefab duration) and variant
selected by cycle_index % 4 in order 2905001, 2905002, 2905003, 2905004
(112-day supercycle).  Day 1 of the event unlocks sign_days=1, each UTC day
adds one up to 7.  Payment provider is absent, so has_pay stays false for
natural accounts (paid track verified only with a state fixture).

Run:  python -X utf8 tools/gen_thanksgiving_sign_config.py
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

TMP = G.TMP_LUA
OUT = ROOT / "tools" / "thanksgiving_sign_config.json"
ACTIVITY_IDS = [2905001, 2905002, 2905003, 2905004]
CYCLE_ORDER = [2905001, 2905002, 2905003, 2905004]
SIGN_DAYS = 7
DURATION = 604800


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    return [[_int(p[0]), _int(p[1])] for p in G.pairs(flat) if _int(p[1]) > 0]


def _parse_slot1_with_buildmeta(name: str, slot: str = "slot1"):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    refs = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
    defaults = {}
    bm = re.search(r"ConfigMeta\.BuildMeta\(" + re.escape(slot) + r",\s*", text)
    if bm:
        pos = bm.end()
        end = G._balanced(text, pos)
        defaults = G._parse_table_value(text[pos + 1:end], refs)
    rows = refs.get(slot) or {}
    if isinstance(rows, list):
        rows = {i + 1: r for i, r in enumerate(rows) if isinstance(r, dict)}
    out = {}
    for k, row in rows.items():
        if not isinstance(row, dict):
            continue
        merged = dict(defaults)
        merged.update(row)
        out[str(k)] = merged
    return out, defaults


def main() -> None:
    lang = LangEn()
    prefabs = G.parse_lua_data("game_config_default_activity_prefab",
                               apply_buildmeta=True)["slot2"]
    # raw apply_buildmeta targets slot2 only; prefab file uses slot2 -> list/dict
    if isinstance(prefabs, list):
        prefabs = {int(r.get("id") or i + 1): r for i, r in enumerate(prefabs) if isinstance(r, dict)}
    # parse prefab raw slot2 by activity key without defaults; defaults are known
    raw_pf = G.parse_lua_data("game_config_default_activity_prefab", apply_buildmeta=False)["slot2"]
    pf_defaults = {
        "calendar_show_rule": 2, "activity_type": 2975, "calendar_desc": "",
        "ending_reminder_item": 0, "main_icon_id": 2, "activity_name": "recharge_ui_06",
        "location_rule": 0, "calendar_color": "", "activity_icon": "activity_icon_297500102",
        "slogan": "", "func_des": 0, "priority": 999, "banner": "", "always_jump": 0,
        "show_cumulative_recharge": 0, "preview_banner": "", "duration": [DURATION, 0],
        "duration_ru": [], "open_condiftion": [], "show_currency": [],
        "show_currency_hide_add": [], "calendar_show_reward": [], "ending_reminder_seconds": [],
    }

    # thanksgivingday_config (slot1 + BuildMeta defaults)
    pay_rows, pay_defaults = _parse_slot1_with_buildmeta(
        "game_config_default_thanksgivingday_config", "slot1")
    assert _int(pay_defaults.get("payment_id")) == 190099, pay_defaults
    assert _int(pay_defaults.get("item_1")) == 620201 and _int(pay_defaults.get("item_2")) == 100095

    # thanksgivingday_sign (slot2 BuildMeta defaults)
    sign_rows = G.parse_lua_data("game_config_default_thanksgivingday_sign", apply_buildmeta=True)["slot2"]
    by_index: dict[int, dict[int, dict]] = {}
    for row in sign_rows:
        if not isinstance(row, dict):
            continue
        si = _int(row.get("server_index"))
        if si not in {aid * 100 + 1 for aid in ACTIVITY_IDS}:
            continue  # 292400101 GardenSign rows handled by garden_activity
        day = _int(row.get("day"))
        by_index.setdefault(si, {})[day] = row

    activities = {}
    for aid in ACTIVITY_IDS:
        si = aid * 100 + 1
        raw = raw_pf.get(aid) or raw_pf.get(str(aid))
        assert isinstance(raw, dict), aid
        pf = dict(pf_defaults)
        pf.update(raw)
        assert _int(pf.get("activity_type")) == 2905, (aid, pf.get("activity_type"))
        assert [_int(x) for x in (pf.get("duration") or [])] == [DURATION, 0], (aid, pf.get("duration"))
        pay = pay_rows.get(str(si))
        assert isinstance(pay, dict), (aid, si)
        assert _int(pay.get("activity_id")) == aid, (aid, pay.get("activity_id"))
        days = []
        for day in range(1, SIGN_DAYS + 1):
            row = by_index.get(si, {}).get(day)
            assert isinstance(row, dict), (si, day)
            assert _int(row.get("server_index")) == si and _int(row.get("day")) == day
            r1 = _pairs(row.get("reward_1") or [])
            r2 = _pairs(row.get("reward_2") or [])
            assert r1, (si, day, "empty reward_1")
            days.append({"day": day, "reward_1": r1, "reward_2": r2})
        assert all(d["reward_2"] for d in days), (aid, "paid reward empty")
        name_key = str(pf.get("activity_name") or "")
        desc_key = str(pf.get("calendar_desc") or "")
        activities[str(aid)] = {
            "id": aid,
            "activity_type": 2905,
            "server_index": si,
            "name_key": name_key,
            "name_en": lang.get(name_key) or "",
            "desc_key": desc_key,
            "desc_en": lang.get(desc_key) or "",
            "activity_icon": str(pf.get("activity_icon") or ""),
            "main_icon_id": _int(pf.get("main_icon_id")),
            "priority": _int(pf.get("priority")),
            "func_des": _int(pf.get("func_des")),
            "calendar_color": str(pf.get("calendar_color") or ""),
            "location_rule": _int(pf.get("location_rule")),
            "calendar_show_rule": _int(pf.get("calendar_show_rule")),
            "duration": [_int(x) for x in pf.get("duration")],
            "calendar_show_reward": [_int(x) for x in (pf.get("calendar_show_reward") or [])],
            "pay": {
                "conf_index": si,
                "activity_id": aid,
                "item_1": _int(pay.get("item_1")),
                "item_2": _int(pay.get("item_2")),
                "payment_id": _int(pay.get("payment_id")),
                "alliance_gift": _int(pay.get("alliance_gift")),
                "stamp": [str(x) for x in (pay.get("stamp") or [])],
                "condition": list(pay.get("condition") or []),
            },
            "days": days,
        }

    # shared item name lookup for documentation / client sanity (32 items used)
    item_ids = sorted({p[0] for a in activities.values() for d in a["days"]
                       for p in (d["reward_1"] + d["reward_2"])})
    items_cfg = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=True)["slot2"]
    item_names = {}
    for iid in item_ids:
        row = items_cfg.get(iid) or items_cfg.get(str(iid)) or {}
        nk = str(row.get("name") or "")
        item_names[str(iid)] = {"name_key": nk, "name_en": lang.get(nk) or nk,
                                "icon": str(row.get("icon") or "")}

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2905001..2905004] + BuildMeta defaults, "
                      "thanksgivingday_sign (server_index 290500101..290500401, BuildMeta defaults), "
                      "thanksgivingday_config (slot1 + BuildMeta defaults), item_config, "
                      "English language table, CommonSevenDaysCtrl/Helper/Read, game_proto_errcode",
            "generator": "tools/gen_thanksgiving_sign_config.py",
            "feature": "Thanksgiving Seven Days / CommonSevenDays 7-day sign-in (activity_type 2905)",
            "schedule_estimated": {
                "cycle_days": 28, "offset_days": 1, "active_days": 7,
                "variants": CYCLE_ORDER,
                "rule": "28-day cycle anchored to natural account opening UTC midnight; sign-in active "
                        "cycle days 2..8 (offset 1 day, 7 days = prefab duration [604800,0]); variant = "
                        "variants[cycle_index % 4] (112-day supercycle). Client config has no calendar; "
                        "real events are seasonal holiday sign-ins, so cycle/variant mapping is estimated.",
            },
            "sign_days_rule": "sign_days = min(7, floor((now - start_ts)/86400) + 1) while active; one "
                              "day unlocks at each 00:00 UTC; last_sign_ts = start_ts + (sign_days-1)*86400",
            "claim_rule": "free reward_1 claimable when day <= sign_days and not in free_award_record; "
                          "paid reward_2 claimable only when has_pay and day <= sign_days and not in "
                          "buy_award_record; req_thanksgiving_sign_get_reward claims all unclaimed "
                          "eligible types for that day and returns received_mark; get_all claims every "
                          "unclaimed eligible day 1..sign_days",
            "payment_rule": "paid track requires the client payment flow (PayCtrl/payment_id 190099). "
                            "No payment provider exists in this server, so has_pay stays false for "
                            "natural accounts and notify_thanksgiving_sign_purchase 15611 is not sent; "
                            "paid claim code path is verified with a state fixture only.",
            "errors": {"not_open": 11821, "exceed_sign_day": 11822, "already_get": 11823,
                       "conf_not_exist": 11824, "reward_count_not_enough": 11825,
                       "empty_reward": 11826, "repeat_purchase": 11827,
                       "buy_server_index_error": 11828},
            "reward_types": {"free": 1, "paid": 2},
        },
        "schedule": {"cycle_days": 28, "offset_days": 1, "active_days": 7,
                     "variants": CYCLE_ORDER, "estimated": True},
        "system": {
            "reward_types": {"free": 1, "paid": 2},
            "payment_id": 190099,
            "errors": {"not_open": 11821, "exceed_sign_day": 11822, "already_get": 11823,
                       "conf_not_exist": 11824, "reward_count_not_enough": 11825,
                       "empty_reward": 11826, "repeat_purchase": 11827,
                       "buy_server_index_error": 11828},
            "protocols": {"req_thanksgiving_sign_get_reward": 15601,
                          "req_thanksgiving_sign_get_all_reward": 15602,
                          "notify_thanksgiving_sign_info": 15610,
                          "notify_thanksgiving_sign_purchase": 15611},
        },
        "activities": activities,
        "item_names": item_names,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "activities", len(activities),
          "days", sum(len(a["days"]) for a in activities.values()),
          "items", len(item_names))
    for aid in CYCLE_ORDER:
        a = activities[str(aid)]
        print(" ", aid, a["name_en"], "|", a["desc_en"], "| server_index", a["server_index"],
              "| day1", a["days"][0]["reward_1"], a["days"][0]["reward_2"])


if __name__ == "__main__":
    main()
