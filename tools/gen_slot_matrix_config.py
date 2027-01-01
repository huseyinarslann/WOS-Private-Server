"""Generate tools/slot_matrix_config.json from client v1.35.46 configs.

Slot Matrix (activity_type 2966, EasterFestivalSlotMatrix) is a solo
luck-based 5x5 number matrix event with two themed activities sharing the
same rule set:
  * 2966002 Easter Egg Wonderland (config key slot_matrix_*, draw item
    620283 Easter Egg Gift Box, token 620284 Fantasy Coin).  Prefab:
    activity_type 2966, duration [604800] = 7 days, main_icon 430,
    ending reminder item 620283 / 43200 s.
  * 2966004 Mysteries of Numbers (MidAutumn variant, config key
    midautumn_slot_matrix_*, draw item 620281 Lantern of Blessings, token
    620299 Plenilune Badge, main_icon 481, ending reminder 620281).

Client sources read from the decompiled Lua cache:
  * activity_prefab[2966002, 2966004]
  * slot_matrix_conf (BuildMeta defaults): per activity draw_item, token_id,
    draw_cost 1, fixed_rate_0 0, fixed_rate_1 200, fixed_rate_2 120
    (Easter) / 180 (MidAutumn), item_recycle {100095, 1}.
  * slot_matrix_group (BuildMeta defaults activity_id 2966004 for groups
    13..18): 12 rows.  Groups 1..6 belong to 2966002, groups 13..18 to
    2966004.  calendar_reward_show [token, 500220, 500240, 510001] and
    pool_des_0/1/2 [3, 5, 2] (pool slot counts per level).
  * slot_matrix_progress: 132 rows = 12 groups x 11 tiers.  Tier counts
    5/10/30/60/100/200/350/500/650/800/1000; rewards alternate draw item
    (5/25/50/100/150/250) and event token (500/1000/2500/5000/10000).
    The row index (1..132) is the `id` used by gain_times_reward.idx and
    times_rewards[k].
  * slot_matrix_reward_line: 360 rows = 12 groups x 3 levels x 10 line
    slots (1..5 rows, 7..11 columns) mapping each line slot to a pool_id.
  * slot_matrix_random_pool_line: 900 weighted rows.  Each pool has 7..9
    reward choices whose rate weights sum to 100000.  Reward is a flat
    pair (item id, count).  Row index 1..900 is the `idx` stored in
    slot_matrix_line.idx and resolved by the client through
    GetSlotMatrixRandomPoolLineConfig(idx).reward.
  * slot_matrix_random_pool_jackpot (BuildMeta defaults rate 100000,
    group_id 18, level_c 3): 36 rows = 12 groups x 3 levels, one jackpot
    per (group, level).  Reward is a flat array of 3 pairs.  Row index
    1..36 is slot_matrix_jackpot.idx.
    slot_matrix_reward_jackpot repeats the (group, level, index) ->
    pool_id mapping (indices 1..18 and 37..54) and is cross-checked.
  * basic_task_config: 8 daily tasks per activity (16 total):
    type 270 "Encounter N Centennial Matrixes in total" (nums 1, 2) and
    type 269 "Complete N Paths in total" (nums 10/25/40/65/80/120).
    Rewards: 500220 x3, 620284/620299 x250, 500240 x3/x5, 500220 x5.
  * item_config + English language table for names and UI/rule strings.

Mechanics derived from the client logic (SlotMatrixCtrl, BaseData,
SessionData, MainSubPanel, RulePopup, RecordItem):
  * A round starts with 25 distinct random numbers from 1..50 placed in
    the 5x5 matrix (key = 1000*x + y, x/y = 1..5).  Drawing a number costs
    draw_cost of the activity draw item; each number 1..50 can be drawn
    once per round.  A draw probe (times 1..5) opens up to 5 boxes and
    stops early when the matrix becomes fully lit (unused boxes refunded).
  * Horizontal lines are slots 1..5 (rows y), vertical lines are slots
    7..11 (columns x=5..1; LineToNumberKey[7]=5001 .. [11]=1001).
    Completing a line marks it rewarded and grants its line reward.
    Three rewarded lines unlock the round jackpot (UnLockJackpotCount 3);
    the player claims it with gain_jackpot.
  * Reset requires jackpot.rewarded.  Next round level:
      level 1 Common -> upgrade to 2 Centennial with probability
        min(lines, 10) * fixed_rate_1 / 10000 (2% per path, max 20%);
      level 2 Centennial -> upgrade to 3 Millennial with probability
        min(lines, 10) * fixed_rate_2 / 10000 (1.2% Easter / 1.8% MidAutumn
        per path, max 12% / 18%);
      otherwise (and always after level 3) -> Common (level 1).
    `round` starts at 1 and increments on every reset.
  * acc_times counts all completed paths (lines) across rounds and unlocks
    the group's progress rows (5..1000).  reward_records aggregate line +
    jackpot rewards per level and count resets into each level for the
    My History popup.
  * Daily tasks reset at 00:00 UTC (notify_slot_matrix_task).
    notify_slot_matrix_info carries the full info + task snapshot.
    Broadcast records only use the local player's real entries
    (Millennial trigger/high-value events); no NPC records are fabricated.
  * Errors: 40841 draw_item_not_enough, 40842 insufficient_line_count,
    40843 already_claimed, 40844 jackpot_not_rewarded, 40845
    times_not_enough, 40846 draw_full; 7410 activity_not_open, 7411
    activity_id_not_exist.

Schedule (ESTIMATED): client config carries no calendar.  28-day cycle
anchored to the natural account's opening UTC midnight; offset_days 7,
active_days 7 (server cycle days 8..14, duration 604800 s, no settle
window).  Variant alternates cycle_index % 2 over [2966002, 2966004]
(56-day supercycle).  Reward group row: 6 server-age tiers
(day thresholds 1/30/60/90/150/225), mapped to group 1..6 for 2966002 and
13..18 for 2966004; locked when the event starts.

Run:  python -X utf8 tools/gen_slot_matrix_config.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402

OUT = ROOT / "tools" / "slot_matrix_config.json"
TMP = G.TMP_LUA
ACTIVITY_IDS = [2966002, 2966004]
VARIANTS = {2966002: "EasterFestivalSlotMatrix", 2966004: "MidAutumnFestivalSlotMatrixCN"}
LINE_SLOTS = [1, 2, 3, 4, 5, 7, 8, 9, 10, 11]
LEVELS = [1, 2, 3]
PROGRESS_COUNTS = [5, 10, 30, 60, 100, 200, 350, 500, 650, 800, 1000]
GROUP_THRESHOLDS = [1, 30, 60, 90, 150, 225]
ERRORS = {
    40841: "slot_matrix_draw_item_not_enough",
    40842: "slot_matrix_insufficient_line_count",
    40843: "slot_matrix_already_claimed",
    40844: "slot_matrix_jackpot_not_rewarded",
    40845: "slot_matrix_times_not_enough",
    40846: "slot_matrix_draw_full",
}
GENERIC_ERRORS = {
    7410: "activity_not_open",
    7411: "activity_id_not_exist",
    3503: "condition_not_enough_level",
}
PROTOCOLS = {
    "req_slot_matrix_draw": 30722,
    "req_slot_matrix_gain_times_reward": 30723,
    "req_slot_matrix_gain_jackpot": 30724,
    "req_slot_matrix_reset": 30725,
    "req_slot_matrix_watch_record_info": 30726,
    "rsp_slot_matrix_watch_records": 30727,
    "req_slot_matrix_task_reward": 30729,
    "notify_slot_matrix_info": 30721,
    "notify_slot_matrix_broadcast_records": 30728,
    "notify_slot_matrix_task_update": 30730,
    "notify_slot_matrix_task": 30331,
}
NOTIFIES = ["notify_slot_matrix_info", "notify_slot_matrix_broadcast_records",
            "notify_slot_matrix_task_update", "notify_slot_matrix_task"]


def _parse_cfg(full: str) -> dict:
    """Parse a decompiled Lua data file including ConfigMeta.BuildMeta defaults.

    Defaults are applied to every table row (empty `{}` rows inherit all
    defaults, matching ConfigMeta's metatable lookup in the client loader).
    """
    text = (TMP / ("game_config_default_" + full + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    for bm in re.finditer(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text):
        tname = bm.group(1)
        bpos = bm.end()
        rest = text[bpos:]
        if rest.startswith("_G.Empty_Table"):
            defaults = {}
        else:
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        target = refs[tname]
        entries: list[dict] = []
        if isinstance(target, list):
            for i, e in enumerate(target):
                if isinstance(e, list) and not e:
                    target[i] = {}
                    entries.append(target[i])
                elif isinstance(e, dict):
                    entries.append(e)
        elif isinstance(target, dict):
            sub = [v for k, v in target.items() if k != "_list" and isinstance(v, dict)]
            if sub or "_list" in target:
                for k, v in list(target.items()):
                    if k == "_list":
                        continue
                    if isinstance(v, list) and not v:
                        target[k] = {}
                        entries.append(target[k])
                    elif isinstance(v, dict):
                        entries.append(v)
                for e in target.get("_list", []):
                    if isinstance(e, dict):
                        entries.append(e)
            else:
                entries.append(target)
        for e in entries:
            for dk, dv in defaults.items():
                if dk not in e or e[dk] is None:
                    e[dk] = copy.deepcopy(dv)
    return refs


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([int(flat[i]), int(flat[i + 1])])
    return out


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return int(default)
        return int(v)
    except (TypeError, ValueError):
        return int(default)


def _flat_pairs(pairs: list[list[int]]) -> list[int]:
    out: list[int] = []
    for p in pairs:
        out.extend([int(p[0]), int(p[1])])
    return out


def _item_name(row: dict, lang: LangEn) -> tuple[str, str]:
    """Resolve item_config.name; templates use `key||arg` with %<1>."""
    nk = str((row or {}).get("name") or "")
    if "||" in nk:
        key, arg = nk.split("||", 1)
        tmpl = lang.get(key) or key
        digits = arg.replace(",", "")
        try:
            shown = format(int(digits), ",")
        except ValueError:
            shown = arg
        return nk, tmpl.replace("%<1>", shown)
    return nk, (lang.get(nk) or nk) if nk else ""


def main() -> None:
    lang = LangEn()
    conf = _parse_cfg("slot_matrix_conf")["slot1"]
    groups_raw = _parse_cfg("slot_matrix_group")["slot2"]
    tasks_raw = _parse_cfg("slot_matrix_task")["slot0"]
    prog_raw = _parse_cfg("slot_matrix_progress")["slot2"]
    pool_raw = _parse_cfg("slot_matrix_random_pool_line")["slot2"]
    jack_raw = _parse_cfg("slot_matrix_random_pool_jackpot")["slot1"]
    rline = _parse_cfg("slot_matrix_reward_line")["slot1"]
    rjack = _parse_cfg("slot_matrix_reward_jackpot")["slot1"]
    prefab_refs = _parse_cfg("activity_prefab")
    prefab_rows = prefab_refs.get("slot2") or {}

    # --- activities from conf + prefab
    assert len(conf) == 2 and [c["activity_id"] for c in conf] == ACTIVITY_IDS
    conf_by = {int(c["activity_id"]): c for c in conf}
    for c in conf:
        assert _int(c["draw_cost"]) == 1 and _int(c["fixed_rate_0"]) == 0 \
            and _int(c["fixed_rate_1"]) == 200, c
        assert c["item_recycle"] == [100095, 1], c
    assert conf_by[2966002]["fixed_rate_2"] == 120
    assert conf_by[2966004]["fixed_rate_2"] == 180
    assert conf_by[2966002]["draw_item"] == 620283 and conf_by[2966002]["token_id"] == 620284
    assert conf_by[2966004]["draw_item"] == 620281 and conf_by[2966004]["token_id"] == 620299

    activities = {}
    for aid in ACTIVITY_IDS:
        raw = prefab_rows.get(aid) or prefab_rows.get(str(aid))
        assert isinstance(raw, dict), aid
        assert _int(raw.get("activity_type")) == 2966, (aid, raw.get("activity_type"))
        assert [_int(x) for x in raw.get("duration")] == [604800], (aid, raw.get("duration"))
        name_key = str(raw.get("activity_name") or "")
        desc_key = str(raw.get("calendar_desc") or "")
        c = conf_by[aid]
        mid = aid == 2966004
        activities[str(aid)] = {
            "id": aid,
            "variant": VARIANTS[aid],
            "activity_type": 2966,
            "name_key": name_key,
            "name_en": lang.get(name_key) or "",
            "desc_key": desc_key,
            "desc_en": lang.get(desc_key) or "",
            "rules_key": "midautumn_slot_matrix_3" if mid else "slot_matrix_3",
            "rules_en": lang.get("midautumn_slot_matrix_3" if mid else "slot_matrix_3") or "",
            "activity_icon": str(raw.get("activity_icon") or ""),
            "main_icon_id": _int(raw.get("main_icon_id")),
            "priority": _int(raw.get("priority")),
            "calendar_color": str(raw.get("calendar_color") or ""),
            "ending_reminder_item": _int(raw.get("ending_reminder_item")),
            "ending_reminder_seconds": _int((raw.get("ending_reminder_seconds") or [0])[0]),
            "show_currency": [_int(x) for x in (raw.get("show_currency") or [])],
            "duration": [_int(x) for x in raw.get("duration") or []],
            "draw_item": _int(c["draw_item"]),
            "draw_cost": _int(c["draw_cost"]),
            "token_id": _int(c["token_id"]),
            "fixed_rate_0": _int(c["fixed_rate_0"]),
            "fixed_rate_1": _int(c["fixed_rate_1"]),
            "fixed_rate_2": _int(c["fixed_rate_2"]),
            "item_recycle": [_int(x) for x in c["item_recycle"]],
            "group_ids": sorted(_int(g["group_id"]) for g in groups_raw
                                if _int(g["activity_id"]) == aid),
        }
    assert activities["2966002"]["name_en"] == "Easter Egg Wonderland"
    assert activities["2966004"]["name_en"] == "Mysteries of Numbers"
    assert activities["2966002"]["desc_en"].startswith("Explore the wonders")
    assert activities["2966004"]["desc_en"].startswith("Dive into the wonders")
    assert activities["2966002"]["group_ids"] == [1, 2, 3, 4, 5, 6]
    assert activities["2966004"]["group_ids"] == [13, 14, 15, 16, 17, 18]
    assert "2%" in activities["2966002"]["rules_en"] and "1.2%" in activities["2966002"]["rules_en"]
    assert "1.8%" in activities["2966004"]["rules_en"]

    # --- groups
    groups = {}
    group_activity = {}
    for g in groups_raw:
        gid = _int(g["group_id"])
        aid = _int(g["activity_id"])
        assert str(gid) not in groups and aid in ACTIVITY_IDS, g
        assert g.get("pool_des_0") == [3, 5, 2] and g.get("pool_des_1") == [3, 5, 2] \
            and g.get("pool_des_2") == [3, 5, 2], g
        assert [int(x) for x in g["calendar_reward_show"]] == [
            conf_by[aid]["token_id"], 500220, 500240, 510001]
        groups[str(gid)] = {
            "group_id": gid,
            "activity_id": aid,
            "calendar_reward_show": [int(x) for x in g["calendar_reward_show"]],
            "pool_des": {"1": [3, 5, 2], "2": [3, 5, 2], "3": [3, 5, 2]},
        }
        group_activity[gid] = aid
    assert len(groups) == 12
    for aid in ACTIVITY_IDS:
        assert sum(1 for gid, a in group_activity.items() if a == aid) == 6

    # --- progress (132 rows; row index 1..132 is the claim id)
    assert len(prog_raw) == 132, len(prog_raw)
    progress = {str(i): [] for i in range(1, 7)} | {str(i): [] for i in range(13, 19)}
    progress_by_group_level = defaultdict(list)
    seen_progress = defaultdict(list)
    for idx, row in enumerate(prog_raw, 1):
        gid = _int(row.get("group_id"))
        assert str(gid) in progress
        rw = _pairs(row.get("reward"))
        assert len(rw) == 1 and rw[0][0] > 0 and rw[0][1] > 0, (idx, row)
        rec = {"idx": idx, "group_id": gid, "count": _int(row.get("count")),
               "reward": rw[0]}
        progress[str(gid)].append(rec)
        seen_progress[gid].append(rec)
    for gid_s, rows in progress.items():
        assert [r["count"] for r in rows] == PROGRESS_COUNTS, (gid_s, [r["count"] for r in rows])
        assert [r["idx"] for r in rows] == list(range(min(r["idx"] for r in rows),
                                                       min(r["idx"] for r in rows) + 11)), gid_s
        aid = group_activity[int(gid_s)]
        draw_item = activities[str(aid)]["draw_item"]
        token = activities[str(aid)]["token_id"]
        for i, r in enumerate(rows):
            iid, cnt = r["reward"]
            if i % 2 == 0:
                assert iid == draw_item and cnt == [5, 25, 50, 100, 150, 250][i // 2], r
            else:
                assert iid == token and cnt == [500, 1000, 2500, 5000, 10000][i // 2], r
    # Ordered index blocks: groups 1..6 rows 1..66, groups 13..18 rows 67..132
    for gi, gid in enumerate([1, 2, 3, 4, 5, 6, 13, 14, 15, 16, 17, 18]):
        assert [r["idx"] for r in progress[str(gid)]] == list(range(gi * 11 + 1, gi * 11 + 12))

    # --- line slot -> pool mapping (360 rows)
    assert len(rline) == 360, len(rline)
    slot_pools: dict[str, dict[str, dict[str, int]]] = {
        str(gid): {str(lv): {} for lv in LEVELS} for gid in groups
    }
    for row in rline:
        gid, lv, slot, pool_id = (_int(row["group_id"]), _int(row["level"]),
                                  _int(row["slot"]), _int(row["pool_id"]))
        assert str(gid) in groups and lv in LEVELS and slot in LINE_SLOTS, row
        assert int(slot_pools[str(gid)][str(lv)].get(str(slot), pool_id)) == pool_id, row
        slot_pools[str(gid)][str(lv)][str(slot)] = pool_id
    for gid_s in slot_pools:
        for lv in LEVELS:
            assert sorted(int(k) for k in slot_pools[gid_s][str(lv)]) == LINE_SLOTS, (gid_s, lv)
            assert len(slot_pools[gid_s][str(lv)]) == 10

    # --- line pools (900 rows)
    assert len(pool_raw) == 900, len(pool_raw)
    line_pools: dict[str, dict] = {}
    for idx, row in enumerate(pool_raw, 1):
        pid = _int(row["pool_id"])
        gid, lv, label = _int(row["group_id"]), _int(row["level_c"]), _int(row["label_id"])
        rate = _int(row["rate"])
        rw = _pairs(row.get("reward"))
        assert str(gid) in groups and lv in LEVELS and label in (1, 2, 3), (idx, row)
        assert rate > 0 and len(rw) == 1, (idx, row)
        rec = line_pools.setdefault(str(pid), {
            "pool_id": pid, "group_id": gid, "level": lv, "label_id": label,
            "choices": [],
        })
        assert rec["group_id"] == gid and rec["level"] == lv and rec["label_id"] == label, (idx, row)
        rec["choices"].append({"idx": idx, "rate": rate, "reward": rw[0]})
    assert len(line_pools) == 108, len(line_pools)
    for pid_s, pool in line_pools.items():
        assert sum(c["rate"] for c in pool["choices"]) == 100000, (pid_s, pool)
        assert len(pool["choices"]) in (7, 8, 9), (pid_s, len(pool["choices"]))
    for gid_s in slot_pools:
        for lv in LEVELS:
            for slot_s, pid in slot_pools[gid_s][str(lv)].items():
                pool = line_pools.get(str(pid))
                assert pool and pool["group_id"] == int(gid_s) and pool["level"] == int(lv), \
                    (gid_s, lv, slot_s, pid)
            labels = [line_pools[str(pid)]["label_id"]
                      for pid in slot_pools[gid_s][str(lv)].values()]
            assert sorted(Counter(labels).items()) == [(1, 3), (2, 5), (3, 2)], (gid_s, lv, labels)

    # --- jackpots (36 rows)
    assert len(jack_raw) == 36, len(jack_raw)
    jackpot_rows = []
    jack_seen = set()
    for idx, row in enumerate(jack_raw, 1):
        gid, lv = _int(row["group_id"]), _int(row["level_c"])
        rw = _pairs(row.get("reward"))
        assert str(gid) in groups and lv in LEVELS and (gid, lv) not in jack_seen, (idx, row)
        assert _int(row["rate"]) == 100000 and len(rw) == 3, (idx, row)
        jackpot_rows.append({
            "idx": idx, "group_id": gid, "level": lv,
            "pool_id": _int(row["pool_id"]), "rate": _int(row["rate"]),
            "reward": rw,
        })
        jack_seen.add((gid, lv))
    assert len(jack_seen) == 36 and len(jackpot_rows) == 36
    # cross-check slot_matrix_reward_jackpot pool ids (sparse indices 1..18, 37..54)
    rjack_rows = []
    for k, v in rjack.items():
        if k == "_list":
            for i, e in enumerate(v, 1):
                rjack_rows.append((i, e))
        else:
            rjack_rows.append((int(k), v))
    assert len(rjack_rows) == 36, len(rjack_rows)
    rjack_map = {(_int(e["group_id"]), _int(e["level"])): _int(e["pool_id"])
                 for _, e in rjack_rows}
    assert rjack_map == {(r["group_id"], r["level"]): r["pool_id"] for r in jackpot_rows}

    # --- tasks
    tasks_cfg = G.parse_lua_data("game_config_default_basic_task_config",
                                 apply_buildmeta=True)["slot2"]
    assert len(tasks_raw) == 2
    task_groups = {}
    tasks = {}
    for tg in tasks_raw:
        aid = _int(tg["activity_id"])
        tids = [_int(x) for x in tg["task_group"]]
        assert aid in ACTIVITY_IDS and len(tids) == 8 and aid not in task_groups
        task_groups[str(aid)] = tids
        for tid in tids:
            row = tasks_cfg.get(tid) or tasks_cfg.get(str(tid))
            assert isinstance(row, dict), (aid, tid)
            rw = _pairs(row.get("reward"))
            assert len(rw) == 1 and rw[0][0] > 0 and rw[0][1] > 0, (tid, row)
            rec = {
                "id": tid, "activity_id": aid, "task_type": _int(row["task_type"]),
                "category": _int(row.get("category")), "num": max(1, _int(row.get("num"), 1)),
                "des_key": str(row.get("des") or ""),
                "des_en": lang.get(str(row.get("des") or "")) or "",
                "reward": rw[0], "rule": _int(row.get("rule")),
                "jump": [_int(x) for x in (row.get("jump") or [])],
                "condition": [_int(x) for x in (row.get("condition") or [])],
            }
            tasks[str(tid)] = rec
    assert len(tasks) == 16
    expect_tasks = {
        2966002: [1319760, 1319730, 1319731, 1319732, 1319733, 1319734, 1319735, 1319736],
        2966004: [1319752, 1319753, 1319754, 1319755, 1319756, 1319757, 1319758, 1319759],
    }
    assert task_groups == {str(k): v for k, v in expect_tasks.items()}
    for aid in ACTIVITY_IDS:
        tids = expect_tasks[aid]
        assert [tasks[str(t)]["num"] for t in tids] == [1, 2, 10, 25, 40, 65, 80, 120], aid
        assert [tasks[str(t)]["task_type"] for t in tids] == [270, 270, 269, 269, 269, 269, 269, 269]
        assert all(tasks[str(t)]["category"] == 53 for t in tids)
    assert tasks["1319760"]["reward"] == [500220, 3] and tasks["1319730"]["reward"] == [620284, 250]
    assert tasks["1319732"]["reward"] == [500240, 3] and tasks["1319735"]["reward"] == [500240, 5]
    assert tasks["1319736"]["reward"] == [500220, 5]
    assert tasks["1319752"]["reward"] == [500220, 3] and tasks["1319753"]["reward"] == [620299, 250]
    assert tasks["1319758"]["reward"] == [500240, 5] and tasks["1319759"]["reward"] == [500220, 5]
    assert tasks["1319760"]["des_en"] == "Encounter %{n1} Centennial Matrixes in total"
    assert tasks["1319731"]["des_en"] == "Complete %{n1} Paths in total"

    # --- item names (all referenced ids)
    item_cfg = G.parse_lua_data("game_config_default_item_config",
                                apply_buildmeta=True)["slot2"]
    used_ids = set()
    for act in activities.values():
        used_ids.update([act["draw_item"], act["token_id"], act["item_recycle"][0]])
        used_ids.update(act["show_currency"])
    used_ids.update([500220, 500240, 510001])
    for rows in progress.values():
        used_ids.add(rows[0]["reward"][0])
        used_ids.add(rows[1]["reward"][0])
    for pool in line_pools.values():
        for c in pool["choices"]:
            used_ids.add(c["reward"][0])
    for row in jackpot_rows:
        used_ids.update(p[0] for p in row["reward"])
    for t in tasks.values():
        used_ids.add(t["reward"][0])
    item_names = {}
    for iid in sorted(used_ids):
        it = item_cfg.get(iid) or item_cfg.get(str(iid)) or {}
        nk, en = _item_name(it, lang)
        assert nk and en and not en.startswith("item_name_"), (iid, nk, en)
        item_names[str(iid)] = {
            "name_key": nk, "name_en": en,
            "icon": str(it.get("icon") or ""),
            "quality": _int(it.get("quality")),
            "use_type": _int(it.get("use_type")),
            "tag_type": _int(it.get("tag_type")),
            "expired": _int(it.get("expired")),
        }
    assert item_names["620283"]["name_en"] == "Easter Egg Gift Box"
    assert item_names["620284"]["name_en"] == "Fantasy Coin"
    assert item_names["620281"]["name_en"] == "Lantern of Blessings"
    assert item_names["620299"]["name_en"] == "Plenilune Badge"
    assert item_names["100003"]["name_en"] == "100 Gems"
    assert item_names["100004"]["name_en"] == "1,000 Gems"
    assert item_names["100095"]["name_en"] == "10K Secured Resource Supply Chest"
    assert item_names["500220"]["name_en"] == "Mythic General Hero Shard"

    # --- UI/rule/localized strings (key -> English text)
    strings = {}
    for pre in ("slot_matrix_", "midautumn_slot_matrix_"):
        for i in range(1, 60):
            v = lang.get(pre + str(i))
            if v:
                strings[pre + str(i)] = v
    for k in ("slot_matrix_task_desc_01", "slot_matrix_task_desc_02"):
        v = lang.get(k)
        if v:
            strings[k] = v
    assert strings["slot_matrix_1"] == "Easter Egg Wonderland"
    assert strings["midautumn_slot_matrix_1"] == "Mysteries of Numbers"
    assert strings["slot_matrix_8"] == "Common Matrix"
    assert strings["slot_matrix_7"] == "Centennial Matrix"
    assert strings["slot_matrix_6"] == "Millennial Matrix"

    schedule = {
        "cycle_days": 28, "offset_days": 7, "active_days": 7,
        "variants": ACTIVITY_IDS, "estimated": True,
        "group_day_thresholds": GROUP_THRESHOLDS,
        "rule": "28-day cycle anchored to natural account opening UTC midnight; active cycle days "
                "8..14 (offset 7 days, 7 days = prefab duration 604800 s, no settle window); "
                "variant = variants[cycle_index % 2] in order 2966002, 2966004 (56-day supercycle); "
                "group tier selected at event start from server day thresholds "
                "1/30/60/90/150/225 -> groups 1..6 (2966002) or 13..18 (2966004).",
    }

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2966002,2966004], slot_matrix_conf, "
                      "slot_matrix_group, slot_matrix_progress, slot_matrix_reward_line, "
                      "slot_matrix_random_pool_line, slot_matrix_random_pool_jackpot, "
                      "slot_matrix_reward_jackpot, slot_matrix_task, basic_task_config, "
                      "item_config, English language table, SlotMatrix Ctrl/BaseData/SessionData/"
                      "MainSubPanel/RulePopup, game_proto + errcode",
            "generator": "tools/gen_slot_matrix_config.py",
            "feature": "Slot Matrix / Easter Egg Wonderland + Mysteries of Numbers "
                       "(activity_type 2966, activities 2966002 & 2966004)",
            "protocols": PROTOCOLS,
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): v for k, v in sorted(GENERIC_ERRORS.items())},
            "mechanics": {
                "matrix": "5x5 matrix keyed 1000*x+y (x,y 1..5); 25 distinct random numbers from "
                          "1..50; drawn_set holds numbers already drawn; each number 1..50 drawn "
                          "at most once per round",
                "lines": "row slots 1..5 (y=1..5, keys 1000*x+y x=1..5) and column slots 7..11 "
                         "(x=5..1, keys 1000*x+y y=1..5); ten line slots 1..5,7..11; line reward "
                         "idx points into slot_matrix_random_pool_line (1..900), chosen weighted "
                         "by rate per pool; completing a line grants its reward immediately and "
                         "increments acc_times",
                "draw": "req_slot_matrix_draw times 1..5 costs times*draw_cost (1) draw item; "
                        "draws uniform random numbers from remaining 1..50 one by one; stops early "
                        "if all 25 matrix cells become lit and refunds unused boxes (response times "
                        "= actually drawn); draw_full 40846 when matrix already fully lit; "
                        "draw_item_not_enough 40841 when inventory insufficient; each newly completed "
                        "line is returned in lines[] and its reward granted via experts._grant_pairs",
                "jackpot": "unlocked when rewarded lines in the round >= 3; gain_jackpot rejects "
                           "insufficient_line_count 40842 / already_claimed 40843; grants the "
                           "round's jackpot row (3 reward pairs) and marks jackpot.rewarded",
                "reset": "requires jackpot.rewarded (else 40844); upgrade probabilities use "
                         "fixed_rate_1 (level 1, 2.00% per path, max 20%) and fixed_rate_2 (level 2, "
                         "1.20% Easter / 1.80% MidAutumn per path, max 12%/18%) in basis points; "
                         "level 3 always returns to level 1; round increments; reward_records count "
                         "increments for the entered level; encounter-centennial task (270) counts "
                         "new rounds whose level is 2",
                "times_rewards": "progress rows 11 per group at acc_times 5..1000; gain_times_reward "
                                 "idx = global progress row id (1..132); guards 40845 not enough "
                                 "times, 40843 already claimed; reward granted and idx recorded in "
                                 "times_rewards",
                "tasks": "8 daily tasks per activity: type 269 paths completed today, type 270 "
                         "Centennial matrices encountered today; reset at 00:00 UTC; batch "
                         "task_reward returns claimed task ids in result[]",
                "recycle": "unused draw item converted at event end into item_recycle[0] (100095 "
                           "10K Secured Resource Supply Chest) x count * item_recycle[1] (1)",
                "broadcast": "local-only broadcast records (no fake players); Millennial Matrix "
                             "trigger records level 3 with item_id 0; returned on "
                             "watch_record_info when record_id < new record_id",
            },
        },
        "schedule": schedule,
        "system": {
            "activity_type": 2966,
            "matrix_size": 25,
            "max_number": 50,
            "rows": 5, "cols": 5,
            "line_count": 10,
            "line_slots": LINE_SLOTS,
            "row_line_slots": [1, 2, 3, 4, 5],
            "col_line_slots": [7, 8, 9, 10, 11],
            "line_to_number_key": {"1": 1001, "2": 1002, "3": 1003, "4": 1004, "5": 1005,
                                   "7": 5001, "8": 4001, "9": 3001, "10": 2001, "11": 1001},
            "unlock_jackpot_count": 3,
            "max_one_time_draw": 5,
            "can_auto_draw_round": 3,
            "max_record_count": 50,
            "max_broadcast_records": 50,
            "levels": {"1": "Common Matrix", "2": "Centennial Matrix", "3": "Millennial Matrix"},
            "rate_unit": "basis_point_per_path_x100 (fixed_rate_1=200 -> 2.00% per path)",
            "max_upgrade_paths": 10,
            "groups": sorted(groups.values(), key=lambda g: g["group_id"]),
            "group_day_thresholds": GROUP_THRESHOLDS,
            "day_reset_utc_hour": 0,
            "errors": {str(k): {"name": v, "code": k} for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): {"name": v, "code": k} for k, v in sorted(GENERIC_ERRORS.items())},
            "protocols": PROTOCOLS,
            "notifies": NOTIFIES,
        },
        "activities": activities,
        "groups": groups,
        "slot_pools": slot_pools,
        "line_pools": line_pools,
        "jackpot_rows": jackpot_rows,
        "progress": progress,
        "tasks": tasks,
        "task_groups": task_groups,
        "item_names": item_names,
        "strings": strings,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print(" activities", len(activities), "groups", len(groups), "line_pools", len(line_pools),
          "line_choices", sum(len(p["choices"]) for p in line_pools.values()),
          "jackpot_rows", len(jackpot_rows), "progress_rows", sum(len(v) for v in progress.values()),
          "tasks", len(tasks), "items", len(item_names), "strings", len(strings))
    for aid in ACTIVITY_IDS:
        a = activities[str(aid)]
        print(" ", aid, a["variant"], "|", a["name_en"], "| draw", a["draw_item"],
              "token", a["token_id"], "rates",
              [a["fixed_rate_0"], a["fixed_rate_1"], a["fixed_rate_2"]],
              "groups", a["group_ids"], "tasks", task_groups[str(aid)])


if __name__ == "__main__":
    main()
