"""Generate tools/festival_turntable_config.json from client v1.35.46 configs.

Festival Turntable (activity_type 2951) is a seasonal spin-the-wheel event
with 8 themed activity ids sharing one rule set:
  2951001 FestivalTurntable (base), 2951002 Anniversary, 2951003 SportsMeet,
  2951004 WhiteBear, 2951005 Halloween, 2951006 WorldCup2026,
  2951007 Thanksgiving, 2951008 MusicFestival.

Client sources:
  * activity_prefab[2951001..2951008]: activity_type 2951, activity_name
    festival_turntable_ui_01, calendar_desc festival_turntable_ui_02,
    duration [432000, 86400] = 5-day draw/task stage + 1-day shop stage,
    show_currency [620213].
  * festival_turntable_config (BuildMeta on slot1): per activity
    lucky_roll_cost 100, currency 620212 (Wish Voucher), currency_shop
    620213 (Dream Mark), roll_num [1, 10, 20, 50], 13 task ids
    (1319381..1319411), gift_group 400843..400847, daily free gift
    gift_free = 620212 x1, 100013 x10, 100023 x10, 100032 x20,
    100042 x5.
  * festival_turntable_group (BuildMeta on slot2; 72 rows): maps an activity
    + warzone_day range (condition [flag, from, to] or [flag, from]) to
    reward_group, shop_group and progress_reward_group.  The 8 activities
    differ in rows; e.g. base uses reward groups 7/1/2... and shop groups
    1/2/3/13/16.
  * festival_turntable_reward (84 rows = 7 reward groups x 12 wheel slots):
    rate weights sum to 10000 per group; slots 1, 4, 7, 10 are
    mark_effect_a/s = 1 (the lucky pool, total weight 200) and pay Dream
    Marks; the other slots pay items.
  * festival_turntable_progress (21 rows = 3 progress groups x 7 tiers):
    complete_count thresholds 10/30/70/200/400/600/1000 and rewards.
  * festival_turntable_shop (150 rows, explicit indices 133..282, 15 shop
    groups 1..6 + 10..18): price in 620213, limit_type 0 = event total,
    limit_type 1 = UTC daily reset, limit_num, item_id/item_num; no
    limit_buy (lock condition) rows.
  * basic_task_config[1319381..1319411]: 13 tasks (category 31):
    105 login days x3 (reward 620212), 141 Arena Challenge x3 (reward
    620213), 160 Polar Terror hunt x3 (reward 620212), 134 Intel Mission x4
    (reward 620212).
  * item_config: 620212 Wish Voucher, 620213 Dream Mark.  Both are non-expiring
    event tokens; the client defines no leftover conversion mail for this
    event.
  * Proto (game_proto): req_festival_turntable_normal_roll 20641 {id, count}
    -> {code, slot_list[], reward[{id, reward[{id,count}]}]};
    req_festival_turntable_lucky_roll 20642 {id} -> {code, slot,
    reward[{id,count}]}; req_festival_turntable_process_reward 20643 {id}
    -> {code, reward[{id,count}]}; req_festival_turntable_task_reward 20644
    {id, task_id} -> {code}; req_festival_turntable_shop_buy 20645 {id,
    index, num} -> {code}; req_festival_turntable_free_gift 20646 {id} ->
    {code, last_free_gift_ts}; notify_festival_turntable_info 20647 {info};
    notify_festival_turntable_task_update 20648 {id, quest{id, progress}}.
  * Errors: festival_turntable 16921..16940 (stage, count, activity, item
    cost, reward group, reward, lucky cost, lucky not enough, process group,
    process reward, free gift today/not/fail, shop item not exist/group/
    limit/currency/cost/num, process group).

Schedule (ESTIMATED): the client config carries no calendar, so the event
runs in a 28-day cycle anchored to the natural account opening UTC midnight:
offset 22 days, active 6 days (5-day stage 1 + 1-day stage 2 shop), i.e.
server days 23..28 of every cycle.  This follows the existing monthly
sequence (Duck Market/Curious Shop 9..15, Frozen Soil/Icebound 16..22).
The active variant rotates cycle_index % 8 in order 2951001..2951008
(224-day supercycle).  The group row is locked at event start from the
account's server day (warzone-day ranges 1..49, 50..69, 70..112, 113..154,
155..224, 225..280, 281..322, 323..448, 449+).

Run:  python -X utf8 tools/gen_festival_turntable_config.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402

OUT = ROOT / "tools" / "festival_turntable_config.json"
ACTIVITY_IDS = [2951001, 2951002, 2951003, 2951004,
                2951005, 2951006, 2951007, 2951008]
VARIANT_NAMES = {
    2951001: "FestivalTurntable",
    2951002: "Anniversary",
    2951003: "SportsMeet",
    2951004: "WhiteBear",
    2951005: "Halloween",
    2951006: "WorldCup2026",
    2951007: "Thanksgiving",
    2951008: "MusicFestival",
}
TASK_IDS = [1319381, 1319382, 1319383, 1319397, 1319398, 1319399,
            1319405, 1319406, 1319407, 1319408, 1319409, 1319410, 1319411]
CURRENCY = 620212
SHOP_CURRENCY = 620213
STAGE1_SECONDS = 432000
STAGE2_SECONDS = 86400
ERRORS = {
    16921: "stage_err",
    16922: "count_err",
    16923: "activity_err",
    16924: "item_cost_err",
    16925: "reward_group_err",
    16926: "reward_err",
    16927: "lucky_cost_err",
    16928: "lucky_not_enough",
    16929: "not_process_group",
    16930: "process_reward_err",
    16931: "free_gift_today",
    16932: "not_free_gift",
    16933: "free_gift_fail",
    16934: "shop_item_not_exist",
    16935: "shop_item_group_err",
    16936: "shop_item_limit",
    16937: "shop_currency_not_enough",
    16938: "shop_currency_cost_fail",
    16939: "shop_item_num_err",
    16940: "process_group_err",
}


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _pairs(flat) -> list[list[int]]:
    return [[_int(p[0]), _int(p[1])] for p in G.pairs(flat or [])
            if _int(p[0]) > 0 and _int(p[1]) > 0]


def _load_any(name: str) -> dict:
    """Load a decompiled config and apply BuildMeta to whichever slot it
    targets (slot1 or slot2), preserving explicit numeric keys and turning
    empty ``{}`` list entries into dicts before defaults are injected."""
    text = (G.TMP_LUA / (name + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
    bm = re.search(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text)
    if bm:
        nm = bm.group(1)
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        s = refs.get(nm)
        if isinstance(s, list):
            s = [{} if (isinstance(x, list) and not x) else x for x in s]
            refs[nm] = s
        entries = []
        if isinstance(s, list):
            entries = [x for x in s if isinstance(x, dict)]
        elif isinstance(s, dict):
            entries = [v for v in s.values() if isinstance(v, dict)]
        for entry in entries:
            for dk, dv in defaults.items():
                if dk not in entry or entry[dk] is None:
                    entry[dk] = copy.deepcopy(dv)
    return refs


def _condition_range(cond) -> tuple[int, int, int]:
    c = [_int(x) for x in (cond or [])]
    assert len(c) in (2, 3), c
    lo = c[1]
    hi = c[2] if len(c) == 3 else 100000
    assert lo >= 1 and hi >= lo, c
    return c[0], lo, hi


def main() -> None:
    lang = LangEn()
    prefab = G.parse_lua_data("game_config_default_activity_prefab",
                              apply_buildmeta=True)["slot2"]
    conf = _load_any("game_config_default_festival_turntable_config")["slot1"]
    assert isinstance(conf, list) and len(conf) == 8, len(conf)
    conf_by_id = {_int(r.get("activity_id")): r for r in conf}
    assert sorted(conf_by_id) == ACTIVITY_IDS, sorted(conf_by_id)

    # All 8 config rows share one rule set apart from activity_id.
    base = {k: v for k, v in conf_by_id[ACTIVITY_IDS[0]].items()
            if k != "activity_id"}
    for aid in ACTIVITY_IDS[1:]:
        row = {k: v for k, v in conf_by_id[aid].items() if k != "activity_id"}
        assert row == base, (aid, row, base)
    for key in ("lucky_roll_cost", "currency", "currency_shop",
                "roll_num", "task_list", "gift_group", "gift_free"):
        assert key in base, key

    gift_free_flat = [_int(x) for x in base["gift_free"]]
    gift_free = _pairs(gift_free_flat)
    roll_num = [_int(x) for x in base["roll_num"]]
    task_list = [_int(x) for x in base["task_list"]]
    assert roll_num == [1, 10, 20, 50]
    assert task_list == TASK_IDS
    assert gift_free == [[620212, 1], [100013, 10], [100023, 10],
                         [100032, 20], [100042, 5]], gift_free
    assert _int(base["lucky_roll_cost"]) == 100
    assert _int(base["currency"]) == CURRENCY
    assert _int(base["currency_shop"]) == SHOP_CURRENCY
    assert [_int(x) for x in base["gift_group"]] == [400843, 400844, 400845,
                                                     400846, 400847]

    activities: dict[str, dict] = {}
    for aid in ACTIVITY_IDS:
        pf = prefab.get(aid) or prefab.get(str(aid))
        assert pf and _int(pf.get("activity_type")) == 2951, (aid, pf)
        dur = [_int(x) for x in (pf.get("duration") or [])]
        assert dur == [STAGE1_SECONDS, STAGE2_SECONDS], (aid, dur)
        name_key = str(pf.get("activity_name") or "")
        desc_key = str(pf.get("calendar_desc") or "")
        assert name_key == "festival_turntable_ui_01"
        assert desc_key == "festival_turntable_ui_02"
        activities[str(aid)] = {
            "id": aid,
            "activity_type": 2951,
            "variant": VARIANT_NAMES[aid],
            "name_key": name_key,
            "name_en": lang.get(name_key),
            "desc_key": desc_key,
            "desc_en": lang.get(desc_key),
            "icon": str(pf.get("activity_icon") or ""),
            "main_icon_id": _int(pf.get("main_icon_id")),
            "priority": _int(pf.get("priority")),
            "func_des": _int(pf.get("func_des")),
            "show_currency": [_int(x) for x in (pf.get("show_currency") or [])],
            "duration": dur,
            "stage1_seconds": dur[0],
            "stage2_seconds": dur[1],
            "lucky_roll_cost": _int(base["lucky_roll_cost"]),
            "currency": _int(base["currency"]),
            "shop_currency": _int(base["currency_shop"]),
            "roll_num": roll_num,
            "task_ids": task_list,
            "gift_group": [_int(x) for x in base["gift_group"]],
            "gift_free": gift_free,
            "gift_free_flat": gift_free_flat,
        }
    assert len({a["func_des"] for a in activities.values()}) >= 5

    # --- group rows (activity + warzone day ranges -> reward/shop/progress)
    group_raw = _load_any("game_config_default_festival_turntable_group")["slot2"]
    assert isinstance(group_raw, list) and len(group_raw) == 72, len(group_raw)
    group_rows = []
    for idx, row in enumerate(group_raw, 1):
        assert isinstance(row, dict), (idx, row)
        aid = _int(row.get("activity_id"))
        assert aid in ACTIVITY_IDS, (idx, aid)
        cflag, lo, hi = _condition_range(row.get("condition"))
        rg, sg, pg = (_int(row.get("reward_group")),
                      _int(row.get("shop_group")),
                      _int(row.get("progress_reward_group")))
        assert rg > 0 and sg > 0 and pg > 0, (idx, row)
        group_rows.append({
            "idx": idx, "activity_id": aid,
            "condition": [_int(x) for x in row["condition"]],
            "condition_flag": cflag, "warzone_from": lo, "warzone_to": hi,
            "reward_group": rg, "shop_group": sg, "progress_reward_group": pg,
            "calendar_reward_show": [_int(x) for x in
                                     (row.get("calendar_reward_show") or [])],
        })
    assert len(group_rows) == 72
    # Every activity has one contiguous range covering server day 1..infinity.
    ranges_by_activity = {}
    for aid in ACTIVITY_IDS:
        rows = sorted([r for r in group_rows if r["activity_id"] == aid],
                      key=lambda r: r["warzone_from"])
        expect = 1
        for r in rows:
            assert r["warzone_from"] == expect, (aid, expect, r)
            expect = r["warzone_to"] + 1
        assert expect > 449, (aid, expect)
        ranges_by_activity[str(aid)] = rows

    # --- wheel reward rows
    reward_raw = _load_any("game_config_default_festival_turntable_reward")["slot2"]
    assert isinstance(reward_raw, list) and len(reward_raw) == 84
    rewards: dict[str, list[dict]] = {}
    for row in reward_raw:
        rg = _int(row.get("reward_group"))
        slot = _int(row.get("slot"))
        rw = _pairs(row.get("reward"))
        assert rg >= 1 and 1 <= slot <= 12 and len(rw) == 1, row
        reward = [row.get("reward")[0], row.get("reward")[1]]
        rad = _int(row.get("rate"))
        assert rad > 0, row
        rewards.setdefault(str(rg), []).append({
            "slot": slot, "reward_group": rg,
            "type": _int(row.get("type")),
            "rate": rad, "order": _int(row.get("order")),
            "mark_effect_a": _int(row.get("mark_effect_a")),
            "mark_effect_s": _int(row.get("mark_effect_s")),
            "reward": [_int(reward[0]), _int(reward[1])],
        })
    assert sorted(rewards) == [str(x) for x in range(1, 8)], sorted(rewards)
    for rg, rows in rewards.items():
        rows.sort(key=lambda r: r["slot"])
        assert [r["slot"] for r in rows] == list(range(1, 13)), rg
        assert sum(r["rate"] for r in rows) == 10000, rg
        lucky = [r for r in rows
                 if r["mark_effect_a"] == 1 or r["mark_effect_s"] == 1]
        assert [r["slot"] for r in lucky] == [1, 4, 7, 10], (rg, lucky)
        assert sum(r["rate"] for r in lucky) == 200, rg

    # --- progress reward rows
    prog_raw = _load_any("game_config_default_festival_turntable_progress")["slot2"]
    assert isinstance(prog_raw, list) and len(prog_raw) == 21
    progress: dict[str, list[dict]] = {}
    for row in prog_raw:
        pg = _int(row.get("progress_reward_group"))
        rw = _pairs(row.get("reward"))
        assert len(rw) == 1, row
        progress.setdefault(str(pg), []).append({
            "times": _int(row.get("times")),
            "scale": row.get("scale"),
            "reward": rw[0],
        })
    assert sorted(progress) == ["1", "2", "3"]
    for pg, rows in progress.items():
        rows.sort(key=lambda r: r["times"])
        assert [r["times"] for r in rows] == [10, 30, 70, 200, 400, 600, 1000], (pg, rows)
        for r in rows:
            assert _int(r["reward"][0]) > 0 and _int(r["reward"][1]) > 0, r

    # --- shop rows (explicit numeric keys)
    shop_raw = _load_any("game_config_default_festival_turntable_shop")["slot2"]
    assert isinstance(shop_raw, dict), type(shop_raw)
    shop: dict[str, dict] = {}
    for k, row in shop_raw.items():
        if not str(k).isdigit():
            continue
        idx = _int(k)
        if not isinstance(row, dict):
            continue
        item_id, item_num = _int(row.get("item_id")), _int(row.get("item_num"), 1)
        price, limit = _int(row.get("price")), _int(row.get("limit_num"))
        limit_type = _int(row.get("limit_type"), 0)
        assert item_id > 0 and item_num > 0 and price > 0 and limit > 0, (idx, row)
        assert limit_type in (0, 1), (idx, limit_type)
        assert _int(row.get("currency")) == SHOP_CURRENCY, (idx, row)
        assert not (row.get("limit_buy") or []), (idx, row)
        shop[str(idx)] = {
            "idx": idx, "group": _int(row.get("group")),
            "order": _int(row.get("order")),
            "item_id": item_id, "item_num": item_num,
            "price": price, "currency": _int(row.get("currency")),
            "limit_type": limit_type, "limit_num": limit,
            "limit_des": str(row.get("limit_des") or ""),
            "item_banner": str(row.get("item_banner") or ""),
            "tag_icon": str(row.get("tag_icon") or ""),
            "tag_discount": list(row.get("tag_discount") or []),
        }
    assert len(shop) == 150, len(shop)
    assert sorted(int(k) for k in shop) == list(range(133, 283))
    shop_groups = sorted({r["group"] for r in shop.values()})
    assert shop_groups == [1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14, 15, 16, 17, 18], shop_groups
    assert {g: sum(1 for r in shop.values() if r["group"] == g)
            for g in shop_groups} == {
        1: 1, 2: 4, 3: 4, 4: 1, 5: 4, 6: 4, 10: 1, 11: 4, 12: 4,
        13: 20, 14: 20, 15: 20, 16: 21, 17: 21, 18: 21}
    lt = Counter(r["limit_type"] for r in shop.values())
    assert dict(lt) == {0: 144, 1: 6}, dict(lt)
    # All referenced shop groups must exist for every activity + range.
    for r in group_rows:
        assert any(x["group"] == r["shop_group"] for x in shop.values()), r
        assert str(r["reward_group"]) in rewards, r
        assert str(r["progress_reward_group"]) in progress, r

    # --- tasks (basic_task_config, category 31)
    tasks_all = G.parse_lua_data("game_config_default_basic_task_config",
                                 apply_buildmeta=True)["slot2"]
    tasks: dict[str, dict] = {}
    for tid in TASK_IDS:
        row = tasks_all.get(tid) or tasks_all.get(str(tid))
        assert row, tid
        rw = _pairs(row.get("reward"))
        assert len(rw) == 1, (tid, row)
        tasks[str(tid)] = {
            "id": tid, "task_type": _int(row.get("task_type")),
            "category": _int(row.get("category")),
            "num": max(1, _int(row.get("num"), 1)),
            "des_key": str(row.get("des") or ""),
            "des_en": lang.get(str(row.get("des") or "")),
            "reward": rw[0],
            "jump": [_int(x) for x in (row.get("jump") or [])],
            "condition": list(row.get("condition") or []),
            "rule": _int(row.get("rule")),
        }
    types = Counter(t["task_type"] for t in tasks.values())
    assert dict(types) == {105: 3, 141: 3, 160: 3, 134: 4}, dict(types)
    assert all(t["category"] == 31 for t in tasks.values())

    # --- item names for ids referenced by the event
    items = G.parse_lua_data("game_config_default_item_config",
                             apply_buildmeta=True)["slot2"]
    used_ids = {CURRENCY, SHOP_CURRENCY}
    used_ids.update(i for pair in gift_free for i in (pair[0],))
    used_ids.update(t["reward"][0] for t in tasks.values())
    for rows in rewards.values():
        used_ids.update(r["reward"][0] for r in rows)
    for rows in progress.values():
        used_ids.update(r["reward"][0] for r in rows)
    used_ids.update(r["item_id"] for r in shop.values())
    item_names = {}
    for iid in sorted(used_ids):
        it = items.get(iid) or items.get(str(iid))
        if isinstance(it, dict):
            nk = str(it.get("name") or "")
            item_names[str(iid)] = {
                "name_key": nk, "name_en": lang.get(nk),
                "icon": str(it.get("icon") or ""),
                "use_type": _int(it.get("use_type")),
                "expired": _int(it.get("expired")),
            }
    assert "620212" in item_names and "620213" in item_names
    assert "Wish Voucher" in (item_names["620212"]["name_en"] or "")
    assert "Dream Mark" in (item_names["620213"]["name_en"] or "")

    schedule = {
        "cycle_days": 28,
        "offset_days": 22,
        "active_days": 6,
        "stage1_days": 5,
        "stage2_days": 1,
        "variants": ACTIVITY_IDS,
        "estimated": True,
        "rule": "28-day cycle anchored to natural account opening UTC midnight; active days 23..28 "
                "(offset 22, 6 days = prefab duration 432000+86400 split into 5-day stage 1 and "
                "1-day stage 2); variant = cycle_index % 8 in order 2951001..2951008 "
                "(224-day supercycle); group row selected at start from the server-day condition range",
    }

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2951001..2951008], festival_turntable_config, "
                      "festival_turntable_group (72 rows), festival_turntable_reward (84 rows), "
                      "festival_turntable_progress (21 rows), festival_turntable_shop (150 rows), "
                      "basic_task_config[1319381..1319411], item_config 620212/620213, game_proto",
            "generator": "tools/gen_festival_turntable_config.py",
            "feature": "Festival Turntable (activity_type 2951, 8 themed variants)",
            "protocols": {
                "req_festival_turntable_normal_roll": 20641,
                "req_festival_turntable_lucky_roll": 20642,
                "req_festival_turntable_process_reward": 20643,
                "req_festival_turntable_task_reward": 20644,
                "req_festival_turntable_shop_buy": 20645,
                "req_festival_turntable_free_gift": 20646,
                "notify_festival_turntable_info": 20647,
                "notify_festival_turntable_task_update": 20648,
            },
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "mechanics": {
                "normal_roll": "cost = count Wish Vouchers (620212), count in roll_num [1,10,20,50]; "
                               "count independent weighted picks over the 12 wheel slots "
                               "(rate sums to 10000); lucky_value += count; process_value += count; "
                               "all slot rewards granted and pushed",
                "lucky_roll": "cost = lucky_roll_cost 100 lucky_value; picks one slot from the lucky "
                              "pool (mark_effect_a==1 or mark_effect_s==1: slots 1,4,7,10; weights "
                              "rate, sum 200); process_value += 1; reward granted and pushed",
                "process_reward": "claims the next progress tier (process_rewarded index + 1) when "
                                  "process_value >= times; response carries that tier's reward; "
                                  "claimable only in stage 1",
                "task_reward": "13 tasks from basic_task_config category 31; progress is cumulative "
                               "for the event; type 105 = distinct login days in the event, 141 = "
                               "Arena Challenge fights (daily hook arena_fight), 160 = Polar Terror "
                               "hunts (daily hook defeat_polar_terror), 134 = Intel Missions (daily "
                               "hook intel_mission)",
                "free_gift": "once per UTC day during stage 1: gift_free = 620212 x1, 100013 x10, "
                             "100023 x10, 100032 x20, 100042 x5; last_free_gift_ts updated",
                "shop": "spend Dream Marks (620213) on shop_group rows: price per bundle, item_num "
                        "per bundle, limit_num bundles total; limit_type 0 = event total, 1 = UTC "
                        "daily reset; num bundles granted; no limit_buy rows",
                "stage": "stage_start_list = [start_ts, start_ts+432000, end_ts]; cur_stage 1 for "
                         "the 5-day draw/task/gift phase, 2 for the final 1-day shop phase; shop "
                         "stays open through both stages; tokens 620212/620213 do not expire and "
                         "are not converted at close",
            },
            "schedule_estimated": schedule,
        },
        "schedule": schedule,
        "system": {
            "activity_type": 2951,
            "currency": CURRENCY,
            "shop_currency": SHOP_CURRENCY,
            "lucky_roll_cost": 100,
            "lucky_pool_slots": [1, 4, 7, 10],
            "lucky_weights_total": 200,
            "normal_weights_total": 10000,
            "stage1_seconds": STAGE1_SECONDS,
            "stage2_seconds": STAGE2_SECONDS,
            "max_roll_count": 50,
        },
        "activities": activities,
        "group_rows": group_rows,
        "ranges_by_activity": ranges_by_activity,
        "rewards": rewards,
        "progress": progress,
        "shop": shop,
        "shop_groups": shop_groups,
        "tasks": tasks,
        "item_names": item_names,
        "errors": {str(k): {"name": v, "code": k} for k, v in sorted(ERRORS.items())},
        "protocols": {
            "req_festival_turntable_normal_roll": 20641,
            "req_festival_turntable_lucky_roll": 20642,
            "req_festival_turntable_process_reward": 20643,
            "req_festival_turntable_task_reward": 20644,
            "req_festival_turntable_shop_buy": 20645,
            "req_festival_turntable_free_gift": 20646,
            "notify_festival_turntable_info": 20647,
            "notify_festival_turntable_task_update": 20648,
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size,
          "activities", len(activities), "groups", len(group_rows),
          "reward_groups", len(rewards), "reward_rows", sum(len(v) for v in rewards.values()),
          "progress_groups", len(progress), "progress_rows", sum(len(v) for v in progress.values()),
          "shop_rows", len(shop), "shop_groups", len(shop_groups),
          "tasks", len(tasks), "types", dict(types), "item_names", len(item_names))


if __name__ == "__main__":
    main()
