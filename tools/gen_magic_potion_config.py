"""Generate tools/magic_potion_config.json from client v1.35.46 configs.

Magic Potion is the solo Slush Station / Spectral Ice Shack mini-game
(activity_type 2439, activity id 2439001):
  * Help Molly arrange Jam Gloops in the correct hidden order for each
    order/stage.  Each placed Jam Gloop costs 1 Vivid Jam (620516); a full
    placement is submitted and checked; correct positions stay locked and
    wrong positions are returned with per-slot feedback.  Standard orders
    are levels 1..30; Special Orders start at level 31 (special_level=1)
    and repeat indefinitely with a chosen Vivid Jam / Vivid Voucher
    multiplier (1x / 2x / 5x).

Client sources (decompiled Lua v1.35.46):
  * activity_prefab[2439001]: activity_type 2439, name magic_potion_title_02
    "Slush Station", desc magic_potion_ui_34, duration [259200, 86400]
    (3-day running phase + 1-day Shaved Ice Stall display phase),
    open_condiftion [1, 7] (Furnace >= 7), show_currency [620517],
    main_icon_id 444, calendar_show_rule 1, activity_icon
    activity_icon_2439001.  Related activities: MagicPotionTask 35
    (magic_potion_title_03 "Daily Missions"), MagicPotionExchange 2702010
    (magic_potion_title_04 "Shaved Ice Stall"), MagicPotionPassCheck 2904009
    (magic_potion_title_05 "Vivid Winter Party").
  * magic_potion_config[2439001]: itemid 620516 (Vivid Jam), currencyid
    620517 (Vivid Voucher), delay_time 600 (game view grace after activity
    end), hint_count 1, multiplier [1, 2, 5], multiplier_condition
    [0, 60, 150] (2x needs >=60 Jams, 5x needs >=150 Jams), multiplier
    list is filtered by current Jam count), task_id_group
    [1319644..1319647], gift_group_id [300335..300341], store_activity_id
    2702010, bp_activity_id 2904009, bp_point_res 910, bp_point 100,
    daily_task_activity_id 35, reward_mail 10368, daily_reward_mail 10367.
  * magic_potion_level: 31 rows; rows 1..30 special_level=0, row 31
    special_level=1 (BuildMeta default actually says special_level=0 is
    default and row 31 overrides 1).
  * magic_potion_level_reward (BuildMeta defaults applied): 186 rows = 6
    condition groups x 31 levels.  All groups share the same reward ladder
    (level_reward 1500,1800,2400,3000,4500,5200,5200, then 6300 for levels
    8..20, 9000 for 21..30, 10000 for level 31) in Vivid Vouchers x
    multiplier.
  * magic_potion_cost: 78 rows = 6 groups x 13 total-consumption tiers
    (complete_count 50/100/150/200/250/300/400/500/600/700/800/900/1000).
    Rewards differ by group (group 1: 600022x30, 200104x4, 600047x3,
    510000x30, 200104x30, 600047x9, 510000x30, 200104x30, 600047x9,
    510000x30, 200104x50, 600047x15, 510000x50; higher groups escalate to
    100081 Fire Crystal and more copies).
  * magic_potion_cost_group / magic_potion_level_reward_group: group ids
    are server-day thresholds 1, 70, 155, 225, 323, 449 with conditions
    [23,1,69], [10,70], [24,155,224], [24,225,322], [24,323,448],
    [24,449,99999].  Group is chosen from event start server day.
  * magic_potion_warzone: 6 warzone_day rows 1/70/155/225/323/449;
    calendar_show_reward default [620517, 100081, 510000, 600047], row 1
    [620517, 510000, 600047].
  * magic_potion_chess: 6 Jam Gloop color appearances red, pink, yellow,
    green, blue, purple (color ids 1..6 in init_data).
  * magic_potion_survivors_talk: one row with disappear_timex 0.5,
    disappear_timey 0.15, talk_group (3 keys) and avatar_group (33 pics).
  * basic_task_config category 49 (MagicPotion Daily Missions): 1319644
    type 160 Polar Terror hunt num 1 -> 620516x10; 1319645 type 120
    Alliance Contribution num 5 -> 620516x10; 1319646 type 158 Troop
    Power num 30000 -> 620516x15; 1319647 type 164 Make any payment num 1
    -> 620516x25.  Daily tasks reset at 00:00 UTC (rules text
    magic_potion_des_01 / magic_potion_ui_24).
  * MagicPotionCtrl / Helper / GameMainView / SubPanel / SpecialMulItem /
    WallItem: protocol semantics below; magic_potion_des_01 contains the
    complete official [How to Play], [Tally Rules], [Progress & Stages],
    [Special Order Stages] text.  Vivid Jam and Vivid Vouchers are kept
    when the event ends (not recycled).  magic_potion_des_02 rule 3: earned
    but unclaimed daily task rewards are sent via Mail at the daily reset or
    event end; mail_conf 10367 (life 1209600, subType 367) / 10368 (life
    1209600, subType 368) and the English client string "Daily Missions have
    reset. Your earned but unclaimed rewards have been sent to your Backpack."
    are captured under "mail".

Protocols:
  * req_magic_potion_start 21031 {id, mul} -> {code, level}
  * req_magic_potion_submit 21032 {id, seq[*integer]} ->
      {code, result, next_level, process_val}
  * req_magic_potion_task_reward 21033 {id, task_id} -> {code}
  * req_magic_potion_process_reward 21034 {id, process} -> {code}
  * req_magic_potion_give_up 21035 {id} -> {code}
  * notify_magic_potion_init 21031 {id, level_id, level_mul, process_val,
      process_rewarded, task_info, level_group, cost_group,
      stage_start_list[3] = [start, activity_end, display_end]}
  * notify_magic_potion_task_update 21032 {id, quest{id, progress}}
  * Errors from game_proto_errcode.lua: 41051 level_init_err, 41052
    level_not_start, 41053 submit_seq_len_err, 41054 submit_seq_err,
    41055 submit_seq_right_pos_err, 41056 process_rewarded, 41057
    process_reward_not_found, 41058 process_val_not_enough, 41059
    level_mul_not_match, 41060 out_of_time, 41061 not_unlock, 41062
    not_init, 41063 level_not_special_level, 41064 level_item_not_enough.

State generation (ESTIMATED where server-only):
  * Client config carries no puzzle layouts/targets.  Server generates per
    level: N distinct Jam Gloop colors 1..6 (init_data = platform source
    positions 1..N); hidden target is a permutation of the same colors
    (not identical to init_data).  N inferred from reward tiers:
    levels 1..7 -> 3, 8..20 -> 4, 21..30 -> 5, 31+ -> 6.  Feedback compares
    color at seq[slot] against target[slot].
  * Schedule (ESTIMATED): 28-day cycle anchored to natural account opening
    UTC midnight; offset 11 days, running 3 days (server cycle days
    12..14, 259200 s), display/Shaved Ice Stall stage 1 day (day 15),
    delay/grace 600 s after running end for an in-progress game submit.
    Group = largest server-day threshold <= event start server day among
    [1, 70, 155, 225, 323, 449].  Event locked until Furnace 7
    (activity_prefab open_condiftion [1,7]).

Run:  python -X utf8 tools/gen_magic_potion_config.py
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

OUT = ROOT / "tools" / "magic_potion_config.json"
TMP = G.TMP_LUA
ACTIVITY_ID = 2439001
ACTIVITY_TYPE = 2439
GROUPS = [1, 70, 155, 225, 323, 449]
TASKS = [1319644, 1319645, 1319646, 1319647]
MULTIPLIERS = [1, 2, 5]
MULTIPLIER_CONDITIONS = [0, 60, 150]
ERRORS = {
    41051: "magic_potion_level_init_err",
    41052: "magic_potion_level_not_start",
    41053: "magic_potion_level_submit_seq_len_err",
    41054: "magic_potion_level_submit_seq_err",
    41055: "magic_potion_level_submit_seq_right_pos_err",
    41056: "magic_potion_process_rewarded",
    41057: "magic_potion_process_reward_not_found",
    41058: "magic_potion_process_val_not_enough",
    41059: "magic_potion_level_mul_not_match",
    41060: "magic_potion_out_of_time",
    41061: "magic_potion_not_unlock",
    41062: "magic_potion_not_init",
    41063: "magic_potion_level_not_special_level",
    41064: "magic_potion_level_item_not_enough",
}
GENERIC_ERRORS = {7401: "activity_not_exist", 7410: "activity_not_open", 3503: "condition_not_enough_level"}
PROTOCOLS = {
    "req_magic_potion_start": 21031,
    "req_magic_potion_submit": 21032,
    "req_magic_potion_task_reward": 21033,
    "req_magic_potion_process_reward": 21034,
    "req_magic_potion_give_up": 21035,
    "notify_magic_potion_init": 21031,
    "notify_magic_potion_task_update": 21032,
}


def _parse_cfg(full: str) -> dict:
    """Parse decompiled Lua data with ConfigMeta.BuildMeta defaults per row."""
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


def _item_name(row: dict, lang: LangEn) -> tuple[str, str]:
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


def _group_condition_table(refs: dict) -> dict[int, dict]:
    slot = refs["slot0"]
    out: dict[int, dict] = {}
    if isinstance(slot, dict):
        for k, v in slot.items():
            if k == "_list":
                for i, e in enumerate(v, 1):
                    if isinstance(e, dict):
                        out[i] = e
            elif str(k).isdigit() and isinstance(v, dict):
                out[int(k)] = v
    return out


def _bottle_sizes() -> list[int]:
    # estimated mapping from reward tiers: 3 / 4 / 5 / 6 bottles
    return [3] * 7 + [4] * 13 + [5] * 10 + [6]


def main() -> None:
    lang = LangEn()
    prefab = _parse_cfg("activity_prefab").get("slot2") or {}
    pf = prefab.get(ACTIVITY_ID) or prefab.get(str(ACTIVITY_ID))
    assert isinstance(pf, dict), ACTIVITY_ID
    assert _int(pf.get("activity_type")) == ACTIVITY_TYPE
    assert [_int(x) for x in (pf.get("duration") or [])] == [259200, 86400]
    assert [_int(x) for x in (pf.get("open_condiftion") or [])] == [1, 7]
    assert [int(x) for x in (pf.get("show_currency") or [])] == [620517]
    name_key = str(pf.get("activity_name") or "")
    desc_key = str(pf.get("calendar_desc") or "")
    assert lang.get(name_key) == "Slush Station"
    assert lang.get(desc_key) == "Help Molly craft spectacular shaved ice desserts!"

    conf_refs = _parse_cfg("magic_potion_config")
    conf = conf_refs["slot0"][ACTIVITY_ID]
    assert _int(conf["itemid"]) == 620516 and _int(conf["currencyid"]) == 620517
    assert _int(conf["delay_time"]) == 600 and _int(conf["hint_count"]) == 1
    assert [int(x) for x in conf["multiplier"]] == MULTIPLIERS
    assert [int(x) for x in conf["multiplier_condition"]] == MULTIPLIER_CONDITIONS
    assert [_int(x) for x in conf["task_id_group"]] == TASKS
    assert [_int(x) for x in conf["lock_condtiion"]] == [1, 7]
    assert _int(conf["store_activity_id"]) == 2702010
    assert _int(conf["bp_activity_id"]) == 2904009
    assert _int(conf["bp_point_res"]) == 910 and _int(conf["bp_point"]) == 100
    assert _int(conf["reward_mail"]) == 10368 and _int(conf["daily_reward_mail"]) == 10367

    levels_raw = _parse_cfg("magic_potion_level")["slot1"]
    assert len(levels_raw) == 31
    levels = []
    for idx, row in enumerate(levels_raw, 1):
        sp = _int(row.get("special_level"))
        assert sp == (1 if idx == 31 else 0), (idx, row)
        levels.append({"level_id": idx, "special_level": sp,
                       "bottle_count": _bottle_sizes()[idx - 1],
                       "is_special": idx >= 31})

    # --- level rewards (186 rows -> group x 31)
    lr_raw = _parse_cfg("magic_potion_level_reward")["slot1"]
    assert len(lr_raw) == 186, len(lr_raw)
    lr_by_group: dict[int, dict[int, int]] = defaultdict(dict)
    for row in lr_raw:
        gid, lid = _int(row.get("condition_group")), _int(row.get("level_id"))
        val = _int(row.get("level_reward"))
        assert gid in GROUPS and 1 <= lid <= 31 and val > 0 and lid not in lr_by_group[gid], row
        lr_by_group[gid][lid] = val
    ladder = [1500, 1800, 2400, 3000, 4500, 5200, 5200] + [6300] * 13 + [9000] * 10 + [10000]
    assert len(ladder) == 31
    for gid in GROUPS:
        assert sorted(lr_by_group[gid]) == list(range(1, 32)), gid
        assert [lr_by_group[gid][i] for i in range(1, 32)] == ladder, gid
    level_rewards = {str(gid): [{"level_id": i, "level_reward": lr_by_group[gid][i]}
                                for i in range(1, 32)] for gid in GROUPS}

    # --- total consumption rewards (78 rows -> group x 13)
    cost_raw = _parse_cfg("magic_potion_cost")["slot2"]
    assert len(cost_raw) == 78, len(cost_raw)
    cost_by_group: dict[int, list[dict]] = defaultdict(list)
    for row in cost_raw:
        gid, cnt = _int(row.get("condition_group")), _int(row.get("complete_count"))
        rw = _pairs(row.get("reward"))
        assert gid in GROUPS and cnt in (50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 800, 900, 1000), row
        assert len(rw) == 1 and rw[0][0] > 0 and rw[0][1] > 0, row
        cost_by_group[gid].append({"complete_count": cnt, "reward": rw[0]})
    counts = [50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 800, 900, 1000]
    for gid in GROUPS:
        rows = sorted(cost_by_group[gid], key=lambda r: r["complete_count"])
        assert [r["complete_count"] for r in rows] == counts, gid
        cost_by_group[gid] = rows
    assert [r["reward"] for r in cost_by_group[1]] == [
        [600022, 30], [200104, 4], [600047, 3], [510000, 30], [200104, 30],
        [600047, 9], [510000, 30], [200104, 30], [600047, 9], [510000, 30],
        [200104, 50], [600047, 15], [510000, 50]]
    assert [r["reward"] for r in cost_by_group[449]] == [
        [600022, 96], [100081, 40], [600047, 6], [510000, 96], [100081, 240],
        [600047, 18], [510000, 96], [100081, 240], [600047, 18], [510000, 96],
        [100081, 400], [600047, 30], [510000, 160]]
    process_rewards = {str(gid): cost_by_group[gid] for gid in GROUPS}

    cost_cond = _group_condition_table(_parse_cfg("magic_potion_cost_group"))
    lr_cond = _group_condition_table(_parse_cfg("magic_potion_level_reward_group"))
    assert sorted(cost_cond) == GROUPS and sorted(lr_cond) == GROUPS
    for gid in GROUPS:
        cc = [int(x) for x in cost_cond[gid]["condition"]]
        lc = [int(x) for x in lr_cond[gid]["condition"]]
        if cc == lc:
            continue
        assert gid == 449 and cc[:2] == lc[:2] and cc[2] >= 99999 and lc[2] >= 99999, (gid, cc, lc)
    assert [int(x) for x in cost_cond[1]["condition"]] == [23, 1, 69]
    assert [int(x) for x in cost_cond[70]["condition"]] == [10, 70]
    assert [int(x) for x in cost_cond[155]["condition"]] == [24, 155, 224]
    assert [int(x) for x in cost_cond[449]["condition"]] == [24, 449, 999999]
    assert [int(x) for x in lr_cond[449]["condition"]] == [24, 449, 99999]
    group_conditions = {str(gid): {"condition": [int(x) for x in cost_cond[gid]["condition"]]}
                        for gid in GROUPS}

    # --- warzone calendar, chess colors, survivor talk
    wz_raw = _parse_cfg("magic_potion_warzone")["slot1"]
    assert len(wz_raw) == 6 and [_int(r["warzone_day"]) for r in wz_raw] == GROUPS
    warzone_rows = []
    for i, r in enumerate(wz_raw):
        rw = [int(x) for x in r["calendar_show_reward"]]
        assert rw == ([620517, 510000, 600047] if i == 0 else [620517, 100081, 510000, 600047]), r
        assert _int(r["activity_id"]) == ACTIVITY_ID
        warzone_rows.append({"warzone_day": _int(r["warzone_day"]),
                             "activity_id": ACTIVITY_ID, "calendar_show_reward": rw})
    chess = [{"color_id": i + 1, "appearance": str(r["appearance"])}
             for i, r in enumerate(_parse_cfg("magic_potion_chess")["slot0"])]
    assert chess == [{"color_id": 1, "appearance": "red"}, {"color_id": 2, "appearance": "pink"},
                     {"color_id": 3, "appearance": "yellow"}, {"color_id": 4, "appearance": "green"},
                     {"color_id": 5, "appearance": "blue"}, {"color_id": 6, "appearance": "purple"}]
    talk_raw = _parse_cfg("magic_potion_survivors_talk")["slot0"][0]
    assert abs(float(talk_raw["disappear_timex"]) - 0.5) < 1e-9
    assert abs(float(talk_raw["disappear_timey"]) - 0.15) < 1e-9
    talk_keys = [x for x in str(talk_raw["talk_group"]).split(";") if x]
    avatar_keys = [x for x in str(talk_raw["avatar_group"]).split(";") if x]
    assert len(talk_keys) == 3 and len(avatar_keys) == 33, (talk_keys, len(avatar_keys))
    talk_strings = [lang.get(k) for k in talk_keys]
    assert all(talk_strings), talk_keys

    # --- tasks (category 49)
    tasks_cfg = G.parse_lua_data("game_config_default_basic_task_config",
                                 apply_buildmeta=True)["slot2"]
    tasks = {}
    for tid in TASKS:
        row = tasks_cfg.get(tid) or tasks_cfg.get(str(tid))
        assert isinstance(row, dict), tid
        rw = _pairs(row.get("reward"))
        assert len(rw) == 1 and rw[0][0] == 620516 and rw[0][1] > 0, (tid, row)
        des_key = str(row.get("des") or "")
        tasks[str(tid)] = {
            "id": tid, "task_type": _int(row["task_type"]), "category": _int(row["category"]),
            "num": max(1, _int(row.get("num"), 1)), "des_key": des_key,
            "des_en": lang.get(des_key) or "", "reward": rw[0],
            "jump": [_int(x) for x in (row.get("jump") or [])],
            "rule": _int(row.get("rule")),
        }
    assert [tasks[str(t)]["task_type"] for t in TASKS] == [160, 120, 158, 164]
    assert [tasks[str(t)]["num"] for t in TASKS] == [1, 5, 30000, 1]
    assert [tasks[str(t)]["reward"] for t in TASKS] == [[620516, 10], [620516, 10],
                                                        [620516, 15], [620516, 25]]
    assert all(tasks[str(t)]["category"] == 49 for t in TASKS)
    task_hooks = {"1319644": "defeat_polar_terror", "1319645": "alliance_donate",
                  "1319646": "troop_power", "1319647": None}

    # --- mail templates for unclaimed daily task rewards (magic_potion_des_02 rule 3:
    # "All earned but unclaimed rewards will be sent via Mail at the daily reset or
    # when the event ends.").  mail_conf[10367/10368] carries life + subType.
    mail_conf_text = (TMP / "game_config_default_mail_conf.lua").read_text("utf-8", errors="replace")
    mail_rows = {}
    for mid in (10367, 10368):
        mm = re.search(r"\[%d\]\s*=\s*\{([^{}]*)\}" % mid, mail_conf_text)
        assert mm, mid
        body = mm.group(1)
        ml = re.search(r"life\s*=\s*(\d+)", body)
        ms = re.search(r"subType\s*=\s*(\d+)", body)
        assert ml and ms, (mid, body)
        mail_rows[str(mid)] = {"life": int(ml.group(1)), "sub_type": int(ms.group(1))}
    assert mail_rows["10367"] == {"life": 1209600, "sub_type": 367}
    assert mail_rows["10368"] == {"life": 1209600, "sub_type": 368}

    # --- strings / rule text
    strings = {}
    prefixes = ("magic_potion_ui_", "magic_potion_tips_", "magic_potion_title_",
                "magic_potion_btn_", "magic_potion_des_")
    for pre in prefixes:
        for i in range(1, 80):
            for key in (pre + str(i), pre + "%02d" % i):
                v = lang.get(key)
                if v is not None:
                    strings[key] = v
    assert strings["magic_potion_title_01"] == "Spectral Ice Shack"
    assert strings["magic_potion_title_02"] == "Slush Station"
    assert strings["magic_potion_des_01"].startswith("[How to Play]")
    assert "2X Multiplier: [Vivid Jam] ≥ 60" in strings["magic_potion_des_01"]
    assert "5X Multiplier: [Vivid Jam] ≥ 150" in strings["magic_potion_des_01"]
    assert "Vivid Vouchers" in strings["magic_potion_ui_18"]
    reset_text = ("Daily Missions have reset. Your earned but unclaimed rewards have been "
                  "sent to your Backpack.")
    assert any(s == reset_text for s in lang.strings), "daily reset mail text missing"
    mail_cfg = {
        "daily_reset_mail_id": 10367, "event_end_mail_id": 10368,
        "daily_life": mail_rows["10367"]["life"],
        "daily_sub_type": mail_rows["10367"]["sub_type"],
        "event_life": mail_rows["10368"]["life"],
        "event_sub_type": mail_rows["10368"]["sub_type"],
        "daily_title": strings["magic_potion_title_03"],
        "daily_content": reset_text,
        "event_title": strings["magic_potion_title_02"],
        "event_content": "Unclaimed Slush Station daily mission rewards.",
        "rule_evidence": "magic_potion_des_02 rule 3: All earned but unclaimed rewards will be "
                         "sent via Mail at the daily reset or when the event ends; mail_conf "
                         "10367 (life 1209600, subType 367) and 10368 (life 1209600, subType 368); "
                         "English client string 'Daily Missions have reset. Your earned but "
                         "unclaimed rewards have been sent to your Backpack.'",
        "estimated": {"event_content": "descriptive English text; exact client mail body key "
                                       "for the event-end mail is not exposed by the config"},
    }

    # --- item names
    item_cfg = G.parse_lua_data("game_config_default_item_config",
                                apply_buildmeta=True)["slot2"]
    used_ids = {620516, 620517, 600022, 200104, 600047, 510000, 100081}
    for rows in process_rewards.values():
        for r in rows:
            used_ids.add(r["reward"][0])
    for t in tasks.values():
        used_ids.add(t["reward"][0])
    item_names = {}
    for iid in sorted(used_ids):
        it = item_cfg.get(iid) or item_cfg.get(str(iid)) or {}
        nk, en = _item_name(it, lang)
        assert nk and en and not en.startswith("item_name_"), (iid, nk, en)
        item_names[str(iid)] = {
            "name_key": nk, "name_en": en, "icon": str(it.get("icon") or ""),
            "quality": _int(it.get("quality")), "use_type": _int(it.get("use_type")),
            "tag_type": _int(it.get("tag_type")), "expired": _int(it.get("expired")),
        }
    assert item_names["620516"]["name_en"] == "Vivid Jam"
    assert item_names["620517"]["name_en"] == "Vivid Voucher"
    assert item_names["600022"]["name_en"] == "Polishing Solution"
    assert item_names["200104"]["name_en"] == "3h General Speedup"
    assert item_names["600047"]["name_en"] == "Advanced Wild Mark"
    assert item_names["510000"]["name_en"] == "Chief Gear Materials Chest"
    assert item_names["100081"]["name_en"] == "Fire Crystal"

    # --- real error codes from the client error table (if available)
    err_path = TMP / "game_proto_errcode.lua"
    if err_path.exists():
        et = err_path.read_text("utf-8", errors="replace")
        found = {m.group(1): int(m.group(2))
                 for m in re.finditer(r"(err_[A-Za-z0-9_]+)\s*=\s*(\d+)", et)}
        for code, name in ERRORS.items():
            assert found.get("err_" + name) == code, (code, name, found.get("err_" + name))
        for code, name in GENERIC_ERRORS.items():
            assert found.get("err_" + name) == code, (code, name, found.get("err_" + name))

    # --- troop power table for task type 158
    mob_cfg = json.loads((ROOT / "tools" / "mobilization_config.json").read_text("utf-8"))
    troop_power = {str(int(k)): int(v) for k, v in (mob_cfg.get("troop_power") or {}).items()}
    assert troop_power.get("10100") == 3 and len(troop_power) >= 30, len(troop_power)

    schedule = {
        "cycle_days": 28, "offset_days": 11, "active_days": 3, "display_days": 1,
        "grace_seconds": 600, "variants": [ACTIVITY_ID], "estimated": True,
        "group_thresholds": GROUPS,
        "rule": "28-day cycle anchored to natural account opening UTC midnight; active cycle "
                "days 12..14 (offset 11, 3 days = prefab duration 259200 s), display/Shaved Ice "
                "Stall day 15 (86400 s), delay/grace 600 s after running end for an in-progress "
                "game submit; locked until Furnace 7 (open_condiftion [1,7]); group = largest "
                "server-day threshold [1,70,155,225,323,449] <= event start server day.",
    }
    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2439001], magic_potion_config, "
                      "magic_potion_level (31), magic_potion_level_reward (186), "
                      "magic_potion_cost (78), magic_potion_cost_group / level_reward_group, "
                      "magic_potion_warzone, magic_potion_chess, magic_potion_survivors_talk, "
                      "basic_task_config category 49 (1319644..1319647), item_config, English "
                      "language table, MagicPotionCtrl/Helper/GameMainView/SubPanel/SpecialMulItem/"
                      "WallItem, game_proto_errcode",
            "generator": "tools/gen_magic_potion_config.py",
            "feature": "Magic Potion / Slush Station / Spectral Ice Shack (activity_type 2439, "
                       "activity 2439001, special level 31+)",
            "protocols": PROTOCOLS,
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): v for k, v in sorted(GENERIC_ERRORS.items())},
            "estimated": {
                "puzzle_generation": "client config defines no layouts/targets; server generates "
                                     "init_data (N distinct colors 1..6 from magic_potion_chess) and "
                                     "hidden target permutation (not identical to init_data); "
                                     "N per level: 1..7 -> 3, 8..20 -> 4, 21..30 -> 5, 31+ -> 6 "
                                     "(inferred from reward tiers)",
                "schedule": schedule,
                "group_selection": "cost_group/level_group = largest threshold [1,70,155,225,323,449] "
                                   "<= event start server day (conditions [23,1,69], [10,70], "
                                   "[24,155,224] etc.; type 23/24 day ranges and type 10 day>=70 "
                                   "treated as threshold brackets)",
                "process_val": "cumulative Vivid Jam spent (cost of newly placed Jam Gloops per "
                               "checked round); total-consumption reward thresholds 50..1000",
                "grace": "activity closes at start+259200 (stage_start_list index 2); game view "
                         "closes at activity_end + delay_time 600 (GetGameEndTime); in-progress "
                         "level submit/give_up accepted during that 600 s",
            },
            "mechanics": {
                "start": "req_magic_potion_start {id,mul}: normal levels mul must be 1 (else 41063); "
                         "special level (level>=31) mul in [1,2,5], resuming with a different mul -> "
                         "41059, new special start requires item count >= multiplier_condition "
                         "[0,60,150] else 41064; new start generates puzzle and sets level_mul",
                "submit": "seq length must equal N (41053); seq must be permutation of 1..N "
                          "(41054); previously correct slots must keep their source (41055); "
                          "repeating a color previously marked incorrect at a slot -> 41054; "
                          "cost = (N - locked_correct) * level_mul Vivid Jam (41064 if insufficient); "
                          "result position_data slot -> [source_pos, 1/0] against hidden target; "
                          "all correct completes level, grants level_reward[min(level,31)] * mul "
                          "Vivid Vouchers; next normal level <31 auto-starts (level_mul=1) and "
                          "returns next_level; level 30 -> 31 special and special -> next level "
                          ">=32 require new start (level_mul=0, no next_level)",
                "process_reward": "req_magic_potion_process_reward {id, process}: process must be a "
                                  "complete_count in current cost_group (41057), not claimed "
                                  "(41056), process_val >= process (41058); grants reward pair",
                "task_reward": "req_magic_potion_task_reward {id, task_id}: category 49 daily "
                               "tasks; complete + unclaimed required (3503 otherwise); grants "
                               "620516 reward; reset at 00:00 UTC (notify_magic_potion_init push "
                               "carries reset tasks on tick/request day rollover)",
                "give_up": "req_magic_potion_give_up {id}: only special level (>=31) else 41063; "
                           "requires started level (41052); clears special stage progress and "
                           "level_mul=0 so another multiplier can be chosen; spent Vivid Jams not "
                           "refunded (magic_potion_tips_21 abandon confirmation)",
                "task_mail": "completed but unclaimed daily task rewards (progress >= num, not "
                             "claimed) are combined into one reward mail at UTC daily reset "
                             "(mail_conf 10367, subType 367) and at event end/expiry (mail_conf "
                             "10368, subType 368); mailed tasks are marked finished and can no "
                             "longer be claimed directly; rewards are collected via req_mail_receive",
                "hooks": "type 160 defeat_polar_terror (daily.add_progress), type 120 "
                         "alliance_donate (daily.add_progress), type 158 troop power "
                         "(barrack training completion -> on_troops_trained), type 164 payment "
                         "has no provider hook and stays incomplete",
                "expiry": "after end + 600 s tick archives current to history + audit "
                          "magic_potion_expire; Vivid Jam and Vivid Vouchers are kept (not "
                          "recycled per magic_potion_des_01 rule 6 and item descriptions)",
            },
        },
        "schedule": schedule,
        "system": {
            "activity_type": ACTIVITY_TYPE, "activity_id": ACTIVITY_ID,
            "item_id": 620516, "currency_id": 620517, "delay_time": 600, "hint_count": 1,
            "open_condition": [1, 7], "min_furnace": 7,
            "duration": [259200, 86400], "active_seconds": 259200, "display_seconds": 86400,
            "grace_seconds": 600, "multiplier": MULTIPLIERS,
            "multiplier_condition": MULTIPLIER_CONDITIONS,
            "task_id_group": TASKS, "gift_group_id": [_int(x) for x in conf["gift_group_id"]],
            "store_activity_id": 2702010, "bp_activity_id": 2904009,
            "bp_point_res": 910, "bp_point": 100, "daily_task_activity_id": 35,
            "reward_mail": 10368, "daily_reward_mail": 10367,
            "normal_level_count": 30, "first_special_level": 31, "level_count": 31,
            "group_thresholds": GROUPS, "group_conditions": group_conditions,
            "bottle_sizes": {"1-7": 3, "8-20": 4, "21-30": 5, "31+": 6},
            "color_ids": [1, 2, 3, 4, 5, 6],
            "special_level_start": 31,
            "errors": {str(k): {"name": v, "code": k} for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): {"name": v, "code": k} for k, v in sorted(GENERIC_ERRORS.items())},
            "protocols": PROTOCOLS,
        },
        "activity": {
            "id": ACTIVITY_ID, "activity_type": ACTIVITY_TYPE,
            "name_key": name_key, "name_en": lang.get(name_key) or "",
            "desc_key": desc_key, "desc_en": lang.get(desc_key) or "",
            "duration": [_int(x) for x in pf.get("duration") or []],
            "open_condition": [_int(x) for x in pf.get("open_condiftion") or []],
            "show_currency": [_int(x) for x in pf.get("show_currency") or []],
            "main_icon_id": _int(pf.get("main_icon_id")),
            "calendar_show_rule": _int(pf.get("calendar_show_rule")),
            "calendar_color": str(pf.get("calendar_color") or ""),
            "activity_icon": str(pf.get("activity_icon") or ""),
            "priority": _int(pf.get("priority")),
        },
        "levels": levels,
        "level_rewards": level_rewards,
        "process_rewards": process_rewards,
        "warzone_rows": warzone_rows,
        "chess": chess,
        "survivors_talk": {"disappear_timex": float(talk_raw["disappear_timex"]),
                           "disappear_timey": float(talk_raw["disappear_timey"]),
                           "talk_keys": talk_keys, "talk_en": talk_strings,
                           "avatar_keys": avatar_keys},
        "tasks": tasks, "task_hooks": task_hooks, "mail": mail_cfg,
        "item_names": item_names, "strings": strings, "troop_power": troop_power,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print(" levels", len(levels), "level_rewards", sum(len(v) for v in level_rewards.values()),
          "process_rewards", sum(len(v) for v in process_rewards.values()),
          "warzone", len(warzone_rows), "tasks", len(tasks), "items", len(item_names),
          "strings", len(strings), "troop_power", len(troop_power))
    print(" bottle sizes", [(l["level_id"], l["bottle_count"], l["level_reward"] if False else "")
                            for l in levels[:3]], "...", levels[-1])


if __name__ == "__main__":
    main()
