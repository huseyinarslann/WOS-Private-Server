"""Generate tools/duck_market_config.json from client v1.35.46 Lua configs.

Duck Market = "Wander Theater" (activity ids 2953001 main / 2954001 tasks /
2702009 exchange shop; activity types 2953 / 2954 / 2702).

Sources (client Lua chunks, decompiled into lua_tmp):
  * activity_prefab[2953001]: type 2953, name duckmarket_ui_7, duration
    [518400,0] = 6 days, calendar_show_rule 1; [2954001]: type 2954, name
    duckmarket_ui_39, duration 6 days; [2702009]: type 2702, name
    duckmarket_ui_41 (exchange shop, ending_reminder_item 620295).
  * duckmarket_config[1]: activity_id 2953001, protect_num 3, sp_protect 5,
    second_protect_num 2, mail 10358, recycle_mail 10359, banner
    duckmarket_ui_34, gacha_use flat list mapping floor 1..7 -> item 620289
    cost 5, 7, 20, 30, 50, 90, 120 (Talisman of Ice).
  * duckmarket_gift: 5 real-money gift ids 3003291..3003331.
  * duckmarket_extra_reward: 21 rows (array index 1..21), group 1,
    condition [24,1,999999], consume 100,200,500,800..5900, reward 620295
    (Wonderstar Coins) 1000/2000/3000/9000... (BuildMeta default
    reward [620295,9000]).
  * duckmarket_gacha: 120 rows across groups 3..18 (interation group[2]
    normal odd group 7 rows priority 1..7; group[4] special/astral even
    group 8 rows priority 1..8 with default priority 7 reward_group
    [137,138,139] and group 18). Each row's reward_group lists reward_id
    values available on that floor:
      group 3 rows: 1:[19], 2:[18], 3:[16,17], 4:[13,14,15],
      5:[10,11,12], 6:[7,8,9], 7:[4,5,6]; group 4 adds 8:[1,2,3].
  * duckmarket_reward: 374 rows list (index 1..374; implicit array index is
    the value stored in proto floor_infos.reward_list); rows carry reward_id
    1..152, weight (default 100) and detail [item,count] (BuildMeta default
    reward_id 150, weight 100, detail [620295,50]). Multiple rows with the
    same reward_id are weighted detail variants; e.g. reward_id 19 = 50
    coins, 18 = 500, 16 = 2500, 13 = 9500, 10 = 20000, 7 = 28000,
    4 = 56000, 1 = 120000 (group 3/4 floors 1..8).
  * duckmarket_interation: 8 rows (BuildMeta defaults activity_id 2953001,
    task_activity_id 2954001, task [1319640,1319641,1319642,1319643],
    calendar_show [510000,600025,600024]); conditions/group bands:
      [24,1,49] -> [1,3,2,4]; [132,50,69] -> [1,5,2,6];
      [91,70,112] -> [1,7,2,8]; [24,113,154] -> [1,9,2,10];
      [24,155,224] -> [1,11,2,12]; [24,225,322] -> [1,13,2,14];
      [24,323,448] -> [1,15,2,16]; [24,449,999999] -> [1,17,2,18].
  * duckmarket_instruction (rule_type probabilities in per-ten-thousand):
      rule_type 1 first paid roll: +1 80%, +2 19.5%, +3 0.5%;
      rule_type 4 regular/free exploration: +1 19.4%, +2 0.59%, +3 0.01%,
        -1 70%, -2 10%;
      rule_type 2 later protected exploration: +1 24%, +2 5.9%, +3 0.1%,
        -1 60%, -2 10% (negative blocked by Talisman protection);
      rule_type 3 stars on normal Floor 7: 1..5 = 72/14/8/4/2%.
  * duckmarket_tips: 6 UI guide images; basic_task_config 1319640..1319643
    (category 48): 160 Polar Terror kill num 1 reward 620289x5;
    120 alliance donate num 5 reward 620289x5; 158 train troop num 30000
    reward 620289x10; 164 payment num 1 reward 620289x20.
  * game_proto_errcode: 40901 item_gacha_only, 40902 top_floor_cant_gacha,
    40903 down_effect, 40904 floor_not_exist, 40905 reward_not_exist,
    40906 reward_not_get, 40907 task_not_found, 40908 no_extra_reward.
  * client proto: req_duck_market_gacha 21001, req_duck_market_reward 21002,
    req_duck_market_get_quest_award 21003, req_duck_market_get_cost_award
    21004, req_duck_market_records 21005; notifies
    notify_duck_market_act_info 21021, notify_update_duck_market_quest 21022.

Schedule (ESTIMATED): official help says "server must reach a certain level
of progress and your Furnace must be Lv. 6 or above"; client prefab only
gives the 6-day duration.  We use a 28-day cycle anchored to server open UTC
midnight, active 6 days starting cycle_start + 8 days (server days 9..14),
eligibility Furnace >= 6 + server day >= 8.

Run:  python -X utf8 tools/gen_duck_market_config.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_ID = 2953001
TASK_ACTIVITY_ID = 2954001
EXCHANGE_ACTIVITY_ID = 2702009


def parse_lua(name: str):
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
    if table is None:
        raise SystemExit("no config table in %s" % name)
    rows = list(table.values()) if isinstance(table, dict) else list(table)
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


def apply_defaults(rows, defaults):
    out = []
    for r in rows:
        if isinstance(r, list) and len(r) == 0:
            r = {}  # Lua empty table parsed as [] by the generic helper
        if not isinstance(r, dict):
            continue
        row = json.loads(json.dumps(defaults)) if defaults else {}
        row.update(r)
        out.append(row)
    return out


def main() -> None:
    # ---- main config ----
    rows, _d, _r = parse_lua("game_config_default_duckmarket_config")
    if len(rows) != 1:
        raise SystemExit("duckmarket_config rows %d" % len(rows))
    mc = rows[0]
    if int(mc.get("activity_id") or 0) != ACTIVITY_ID:
        raise SystemExit("duckmarket_config activity_id mismatch")
    gu = [int(x) for x in (mc.get("gacha_use") or [])]
    if len(gu) != 21:
        raise SystemExit("gacha_use length %d" % len(gu))
    costs = {}
    for i in range(0, len(gu), 3):
        if gu[i + 1] != 620289:
            raise SystemExit("gacha_use item %r" % (gu[i + 1],))
        costs[str(gu[i])] = {"floor": gu[i], "item": gu[i + 1], "cost": gu[i + 2]}
    if sorted(int(k) for k in costs) != [1, 2, 3, 4, 5, 6, 7] \
            or [costs[str(f)]["cost"] for f in range(1, 8)] != [5, 7, 20, 30, 50, 90, 120]:
        raise SystemExit("gacha_use costs unexpected: %r" % (costs,))
    cfg = {
        "activity_id": ACTIVITY_ID,
        "task_activity_id": TASK_ACTIVITY_ID,
        "exchange_activity_id": EXCHANGE_ACTIVITY_ID,
        "protect_num": int(mc.get("protect_num") or 0),
        "sp_protect": int(mc.get("sp_protect") or 0),
        "second_protect_num": int(mc.get("second_protect_num") or 0),
        "mail": int(mc.get("mail") or 0),
        "recycle_mail": int(mc.get("recycle_mail") or 0),
        "banner": str(mc.get("banner") or ""),
        "gacha_use": costs,
    }
    if (cfg["protect_num"], cfg["sp_protect"], cfg["second_protect_num"],
            cfg["mail"], cfg["recycle_mail"]) != (3, 5, 2, 10358, 10359):
        raise SystemExit("duckmarket_config scalars unexpected: %r" % (cfg,))

    # ---- gift packs ----
    grows, _d, _r = parse_lua("game_config_default_duckmarket_gift")
    gifts = []
    for r in grows:
        if int(r.get("activity_id") or 0) == ACTIVITY_ID:
            gifts = [int(x) for x in (r.get("gift") or [])]
    if gifts != [3003291, 3003301, 3003311, 3003321, 3003331]:
        raise SystemExit("duckmarket_gift unexpected: %r" % (gifts,))

    # ---- extra reward ----
    erows, edef, _r = parse_lua("game_config_default_duckmarket_extra_reward")
    erows = apply_defaults(erows, edef)
    extra = []
    for idx, r in enumerate(erows, 1):
        rw = pairs(r.get("reward") or [])
        if int(r.get("activity_id") or 0) != ACTIVITY_ID or len(rw) != 1:
            raise SystemExit("bad extra_reward row %r" % (r,))
        extra.append({"index": idx, "consume": int(r.get("consume") or 0),
                      "reward": rw[0], "group": int(r.get("group") or 0),
                      "condition": [int(x) for x in (r.get("condition") or [])]})
    if [x["consume"] for x in extra] != [100, 200, 500] + list(range(800, 6000, 300)):
        raise SystemExit("extra_reward thresholds unexpected")
    if extra[0]["reward"] != [620295, 1000] or extra[1]["reward"] != [620295, 2000] \
            or extra[2]["reward"] != [620295, 3000] \
            or any(x["reward"] != [620295, 9000] for x in extra[3:]) \
            or any(x["group"] != 1 for x in extra):
        raise SystemExit("extra_reward rewards unexpected: %r" % (extra,))

    # ---- rewards ----
    rrows, rdef, _r = parse_lua("game_config_default_duckmarket_reward")
    rrows = apply_defaults(rrows, rdef)
    reward_rows = []
    for idx, r in enumerate(rrows, 1):
        det = pairs(r.get("detail") or [])
        if len(det) != 1:
            raise SystemExit("bad reward detail row %d: %r" % (idx, r))
        reward_rows.append({"index": idx, "reward_id": int(r.get("reward_id") or 0),
                            "weight": int(r.get("weight") or 0),
                            "item": det[0][0], "count": det[0][1]})
    if len(reward_rows) != 374:
        raise SystemExit("reward rows %d" % len(reward_rows))
    by_rid = OrderedDict()
    for rr in reward_rows:
        by_rid.setdefault(rr["reward_id"], []).append(rr)
    rids = sorted(by_rid)
    if rids != list(range(1, 153)):
        raise SystemExit("reward_id set unexpected")
    if any(rr["weight"] <= 0 or rr["count"] <= 0 for rr in reward_rows):
        raise SystemExit("non-positive reward weight/count")
    # verify default coin ladder rows (single-variant reward ids)
    coin_expect = {19: 50, 18: 500, 16: 2500, 13: 9500, 10: 20000,
                   7: 28000, 4: 56000, 1: 120000}
    for rid, coins in coin_expect.items():
        variants = by_rid[rid]
        if len(variants) != 1 or variants[0]["item"] != 620295 \
                or variants[0]["count"] != coins:
            raise SystemExit("coin reward %d unexpected: %r" % (rid, variants))
    # verify item row spreads (rid 17 floor3, 14/15 floor4 etc.)
    if len(by_rid[17]) != 5 or len(by_rid[14]) != 4 or len(by_rid[15]) != 4:
        raise SystemExit("item reward variants unexpected")

    # ---- gacha groups ----
    grows, gdef, _r = parse_lua("game_config_default_duckmarket_gacha")
    grows = apply_defaults(grows, gdef)
    gacha = {}
    for r in grows:
        grp = int(r.get("group") or 0)
        if int(r.get("activity_id") or 0) != ACTIVITY_ID:
            raise SystemExit("gacha activity mismatch: %r" % (r,))
        rws = [int(x) for x in (r.get("reward_group") or [])]
        if not rws or any(x not in by_rid for x in rws):
            raise SystemExit("bad gacha reward_group: %r" % (r,))
        gacha.setdefault(grp, []).append(
            {"group": grp, "priority": int(r.get("priority") or 0),
             "reward_group": rws})
    if sorted(gacha) != list(range(3, 19)):
        raise SystemExit("gacha groups unexpected: %r" % (sorted(gacha),))
    for grp in sorted(gacha):
        rows_g = sorted(gacha[grp], key=lambda x: x["priority"])
        want_n = 7 if grp % 2 == 1 else 8
        if [x["priority"] for x in rows_g] != list(range(1, want_n + 1)):
            raise SystemExit("gacha group %d priorities %r"
                             % (grp, [x["priority"] for x in rows_g]))
        gacha[grp] = rows_g
    if gacha[3][0]["reward_group"] != [19] or gacha[3][6]["reward_group"] != [4, 5, 6] \
            or gacha[4][7]["reward_group"] != [1, 2, 3] \
            or gacha[4][0]["reward_group"] != [19]:
        raise SystemExit("gacha group 3/4 rules unexpected")

    # ---- interaction bands ----
    irows, idef, _r = parse_lua("game_config_default_duckmarket_interation")
    irows = apply_defaults(irows, idef)
    inter = []
    for idx, r in enumerate(irows, 1):
        cond = [int(x) for x in (r.get("condition") or [])]
        grp = [int(x) for x in (r.get("group") or [])]
        task = [int(x) for x in (r.get("task") or [])]
        if len(cond) != 3 or len(grp) != 4 or int(r.get("activity_id") or 0) != ACTIVITY_ID \
                or int(r.get("task_activity_id") or 0) != TASK_ACTIVITY_ID:
            raise SystemExit("bad interation row %r" % (r,))
        inter.append({"index": idx, "condition": cond, "group": grp,
                      "normal_group": grp[1], "special_group": grp[3],
                      "extra_group": grp[0], "task": task,
                      "calendar_show": [int(x) for x in (r.get("calendar_show") or [])]})
    if [x["condition"] for x in inter] != [
            [24, 1, 49], [132, 50, 69], [91, 70, 112], [24, 113, 154],
            [24, 155, 224], [24, 225, 322], [24, 323, 448], [24, 449, 999999]]:
        raise SystemExit("interation conditions unexpected")
    if [x["group"] for x in inter] != [
            [1, 3, 2, 4], [1, 5, 2, 6], [1, 7, 2, 8], [1, 9, 2, 10],
            [1, 11, 2, 12], [1, 13, 2, 14], [1, 15, 2, 16], [1, 17, 2, 18]]:
        raise SystemExit("interation groups unexpected")
    if any(x["task"] != [1319640, 1319641, 1319642, 1319643] for x in inter):
        raise SystemExit("interation task lists unexpected")

    # ---- instruction probabilities ----
    srows, sdef, _r = parse_lua("game_config_default_duckmarket_instruction")
    srows = apply_defaults(srows, sdef)
    rule_rows = {}
    for r in srows:
        rt = int(r.get("rule_type") or 0)
        prob = str(r.get("probability") or "0%").strip().rstrip("%")
        w = int(round(float(prob) * 100))
        text = str(r.get("text") or "")
        eff = 0
        if "duckmarket_ui_43||" in text:
            eff = int(text.rsplit("||", 1)[1])
        elif "duckmarket_ui_44||" in text:
            eff = 3 + int(text.rsplit("||", 1)[1])  # 4=-1, 5=-2
        elif "duckmarket_ui_58||" in text:
            eff = int(text.rsplit("||", 1)[1])      # stars 1..5
        rule_rows.setdefault(rt, []).append({"effect": eff, "weight": w})
    for rt in rule_rows:
        # rule 1 has no negative; rule 3 all rows carry text
        if rt in (1, 2, 4):
            rule_rows[rt].sort(key=lambda x: x["effect"])
        else:
            rule_rows[rt].sort(key=lambda x: x["effect"])
    want = {1: [(1, 8000), (2, 1950), (3, 50)],
            4: [(1, 1940), (2, 59), (3, 1), (4, 7000), (5, 1000)],
            2: [(1, 2400), (2, 590), (3, 10), (4, 6000), (5, 1000)],
            3: [(1, 7200), (2, 1400), (3, 800), (4, 400), (5, 200)]}
    rules_out = {}
    for rt, exp in want.items():
        got = [(x["effect"], x["weight"]) for x in rule_rows.get(rt, [])]
        if got != exp or sum(w for _, w in got) != 10000:
            raise SystemExit("instruction rule %d unexpected: %r" % (rt, got))
        rules_out[str(rt)] = rule_rows[rt]

    # ---- tips ----
    tips, _d, _r = parse_lua("game_config_default_duckmarket_tips")
    if len(tips) != 6 or not all(t.get("tips_text") and t.get("tips_image") for t in tips):
        raise SystemExit("duckmarket_tips unexpected")

    # ---- tasks ----
    bt = G.parse_lua_data("game_config_default_basic_task_config")["slot2"]
    tasks = []
    for tid in inter[0]["task"]:
        r = bt.get(tid) or bt.get(str(tid))
        if not isinstance(r, dict) or int(r.get("category") or 0) != 48:
            raise SystemExit("basic_task_config %d missing" % tid)
        tasks.append({"id": tid, "task_type": int(r.get("task_type") or 0),
                      "num": int(r.get("num") or 1),
                      "reward": pairs(r.get("reward") or []),
                      "jump": [int(x) for x in (r.get("jump") or [])],
                      "des": str(r.get("des") or "")})
    if [(t["task_type"], t["num"]) for t in tasks] != [(160, 1), (120, 5), (158, 30000), (164, 1)] \
            or [t["reward"] for t in tasks] != [[[620289, 5]], [[620289, 5]],
                                               [[620289, 10]], [[620289, 20]]]:
        raise SystemExit("duck_market tasks unexpected: %r" % (tasks,))

    # ---- activity prefabs ----
    ap_rows, _ad, _ar = parse_lua("game_config_default_activity_prefab")
    ap_map = {}
    for r in ap_rows:
        pass
    # activity_prefab rows are numeric-keyed; parse_lua returned values only,
    # so read the specific raw blocks from disk for exact ids.
    ap_text = (TMP / "game_config_default_activity_prefab.lua").read_text("utf-8", errors="replace")
    ap_refs = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", ap_text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(ap_text) and ap_text[pos] == "{":
            end = G._balanced(ap_text, pos)
            ap_refs[nm] = G._parse_table_value(ap_text[pos + 1:end], ap_refs)
    ap_table = None
    for v in ap_refs.values():
        if isinstance(v, dict) and ACTIVITY_ID in v:
            ap_table = v
            break
    if ap_table is None:
        raise SystemExit("activity_prefab table with 2953001 not found")
    for aid, exp_type, exp_name in (
            (ACTIVITY_ID, 2953, "duckmarket_ui_7"),
            (TASK_ACTIVITY_ID, 2954, "duckmarket_ui_39"),
            (EXCHANGE_ACTIVITY_ID, 2702, "duckmarket_ui_41")):
        row = ap_table.get(aid)
        if not isinstance(row, dict):
            raise SystemExit("activity_prefab[%d] missing" % aid)
        if int(row.get("activity_type") or 0) != exp_type \
                or row.get("activity_name") != exp_name:
            raise SystemExit("activity_prefab[%d] unexpected: %r" % (aid, row))
        ap_map[str(aid)] = {
            "id": aid, "activity_type": exp_type,
            "activity_name": exp_name,
            "duration": [int(x) for x in (row.get("duration") or [])],
            "calendar_show_rule": int(row.get("calendar_show_rule") or 0),
            "func_des": int(row.get("func_des") or 0),
            "calendar_show_reward": [int(x) for x in (row.get("calendar_show_reward") or [])],
            "ending_reminder_item": int(row.get("ending_reminder_item") or 0),
        }
    if ap_map["2953001"]["duration"] != [518400, 0] \
            or ap_map["2954001"]["duration"] != [518400, 0]:
        raise SystemExit("duck activity duration unexpected: %r" % (ap_map,))

    # ---- errors ----
    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    err_names = ["err_duck_market_item_gacha_only", "err_duck_market_top_floor_cant_gacha",
                 "err_duck_market_down_effect", "err_duck_market_floor_not_exist",
                 "err_duck_market_reward_not_exist", "err_duck_market_reward_not_get",
                 "err_duck_market_task_not_found", "err_duck_market_no_extra_reward"]
    errors = {}
    for n in err_names:
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(n), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % n)
        errors[n] = int(m.group(1))
    if [errors[n] for n in err_names] != list(range(40901, 40909)):
        raise SystemExit("duckmarket error codes unexpected: %r" % (errors,))

    out = {
        "meta": {
            "source": "client duckmarket_* configs + basic_task_config 1319640..1319643 + "
                      "activity_prefab 2953001/2954001/2702009 + game_proto_errcode 40901..40908 "
                      "+ c2s/s2c req 21001..21005 / notify 21021..21022 (v1.35.46)",
            "schedule_estimated": True,
            "rules": [
                "activity 2953001 (type 2953, duckmarket_ui_7) duration 6 days [518400,0]; "
                "task activity 2954001 (type 2954); exchange shop 2702009 (type 2702)",
                "ESTIMATED schedule: 28-day cycle anchored server open UTC midnight, "
                "active cycle_start+8 days .. +14 days (server days 9..14, 6 days); "
                "eligibility Furnace >= 6 (official Help Center) + server day >= 8",
                "normal group = interation.group[2] (odd 3..17, 7 floors priority 1..7); "
                "special/astral group = group[4] (even 4..18, 8 floors incl priority 8)",
                "floor_infos: for current group floor f, gacha row priority f gives "
                "reward_group reward_ids; each reward_id selects one reward row by weight; "
                "floor_infos[f-1].reward_list stores the 1-based duckmarket_reward row indexes "
                "(e.g. floor1 [19]->50 coins, floor2 [18]->500, floor3 [16,17], ... "
                "floor8 [1,2,3] -> 120000 coins + 2 item options)",
                "Talisman of Ice item 620289; costs by current floor 5/7/20/30/50/90/120; "
                "regular (free) gacha_type 1 only from floor >= 2, item/protected gacha_type 2 "
                "always; first roll of a round (reward_flag 0, floor 1) is forced protected "
                "and guaranteed ascent with rule_type 1 (80/19.5/0.5%)",
                "later protected roll rule_type 2 (24/5.9/0.1% ascend, 60/10% descend blocked "
                "by protection); regular roll rule_type 4 (19.4/0.59/0.01% ascend, 70/10% "
                "descend -> is_down ends round at lower floor); landing on normal floor 7 "
                "rolls 1..5 stars rule_type 3 (72/14/8/4/2%), total_star capped 5",
                "protect_num 3 = blocked descents before next protected roll is guaranteed "
                "ascend (protect_num field exposed as 3 - used stacks); sp_protect 5 used as "
                "star requirement for Astral; second_protect_num 2 preserved (semantics not "
                "recoverable -> not used); protect stacks reset on ascent/round reset",
                "reward claim takes reward_idx 1..len(current floor reward_list) of current "
                "floor, grants selected reward row via experts._grant_pairs (ledger "
                "duck_market_reward), ends round: floor=1,is_down=false,reward_flag=0, "
                "regenerates floor_infos; if normal round ended with total_star >= 5 -> "
                "enter Astral (group_type 2, 8 floors, stars cleared); after any Astral "
                "round reward claim -> return to normal group (7 floors)",
                "extra reward milestones: duckmarket_extra_reward index 1..21 consume "
                "100..5900; cost_item_cnt accumulates Talisman of Ice spent; get_cost_award "
                "grants all unclaimed consume<=cost_item_cnt (620295 coins) and returns "
                "rewarded_idx_lst",
                "daily tasks 1319640..1319643 (category 48) reset UTC day: 160 Polar Terror "
                "(defeat_polar_terror hook), 120 alliance donate x5 (alliance_donate hook), "
                "158 train 30000 (train_321/322/323 hooks; amount follows existing daily "
                "hook soldier-count convention, ESTIMATED vs client troop-power wording), "
                "164 payment x1 has no free/unpaid hook (real payment only)",
                "req_use_item guard: 620289/620295 are not consumable via req_use_item "
                "(not fake chests); tick archives expired cycles and pushes daily task "
                "refresh + quest progress updates",
            ],
            "reward_regen_estimated": True,
            "protection_mapping_estimated": True,
            "task_158_amount_estimated": True,
            "recycle_mail_unmodeled": True,
        },
        "schedule": {"cycle_days": 28, "active_days": 6, "offset_days": 8,
                     "min_furnace": 6, "min_server_day": 8, "estimated": True},
        "activity_prefabs": ap_map,
        "config": cfg,
        "gifts": gifts,
        "extra_rewards": extra,
        "rewards": reward_rows,
        "gacha": {str(k): v for k, v in sorted(gacha.items())},
        "interations": inter,
        "instructions": rules_out,
        "tasks": tasks,
        "tips": [{"text": t.get("tips_text"), "image": t.get("tips_image")} for t in tips],
        "errors": errors,
    }
    p = ROOT / "tools" / "duck_market_config.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote %s: reward_rows=%d reward_ids=%d gacha_groups=%d interations=%d "
          "extra=%d tasks=%d errors=%r"
          % (p, len(reward_rows), len(by_rid), len(gacha), len(inter),
             len(extra), len(tasks), errors))


if __name__ == "__main__":
    main()
