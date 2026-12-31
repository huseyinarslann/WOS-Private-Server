"""Generate tools/balloon_config.json from client v1.35.46 Lua configs.

Sources (client Lua chunks, decompiled into lua_tmp):
  * activity_prefab[2965001]: activity_type 2965, activity_name "balloon_ui_1",
    duration [863913600] (~9999 days, permanent), priority 2,
    calendar_show_rule 0.
  * balloon_conf: 5 groups (1..5); defaults activity=2965001,
    times_if_infinite=true, sign_time=1209600 (14 days), num_super=9999,
    chest_level_super=4, num=4, chest_level=4.
  * balloon_point: 6 point rows; point 1 = Key (type 1, multiple_num 0),
    point 2 = Up (type 2, multiple_num 0), points 3..6 = Add (type 3,
    multiple_num 1 each; BuildMeta defaults).
  * balloon_stage_type: stage types 0 Free cost [700050,0], 1 Normal
    [700050,1], 2 Boss [700050,5] (activity 2965001).
  * balloon_daily_sign: 60 rows = 5 groups x 12 days real [item,count] reward
    lists (e.g. day 1 = 700050x1, day 7 = 700050x1+500220x1, day 12 =
    700050x2+500240x1+510001x1).
  * balloon_reward: 20 rows = 5 groups x 4 chest levels; each maps
    (group, chest_level) -> drop id (group1 1001001..1001004,
    group5 1005001..1005004; BuildMeta defaults group 5 / chest_level 4).
  * balloon_drop: 250 drop rows for the 20 drop ids; each drop id has 10..14
    weighted entries whose `rates` sum to 10000; `if_super_reward` marks the
    "lucky" high-tier entries (6% / 13.5% / 29% / 62.5% total super weight
    for chest levels 1..4).
  * balloon_extra_reward: 20 milestones consume 5,10,30,60,...,1000 with
    reward pairs; BuildMeta default activity=2965001, reward=[600047,2].
  * balloon_stage: 8 raw rows (type 0/1, rate weights 10000 per type,
    point_get [a,b]) kept raw as `stage_table`; the client never reads this
    table and its server-side semantics are not documented by the client Lua
    (see estimated notes below).
  * systemconfig.balloon: max_balloon_idx 12, loop_sign_day 14,
    max_sign_day 12, max_level_record_num 100, key_num 2, max_box_level 4,
    coin_id2num {2965001: [700050, 10]}.
  * game_proto_errcode: 40501 cost_not_enough, 40502 free_not_enough,
    40503 reward_already_get, 40504 level_not_in_time, 40505
    level_repeat_click, 40506 level_repeat_start, 40507 level_not_in_level.

Client constants from game_define_moduleDefine_BalloonDefine +
game_read_BalloonRead + BalloonData:
  * 12 targets per stage, 2 Keys (point 1) end the stage
    (key_num=2), 2 Upgrade Points (point 2) raise chest level by 1
    (chest_level max 4, need_up=2), every Add point (3..6) adds
    multiple_num (1) to chest_num (starts at 1).
  * Base points per stage type: Free 1, Normal 1, Boss 5 (Boss grants 5x
    final rewards); first-ever attempt free_times=1 (official help).
  * Reward roll: (chest_num) weighted rolls from the drop id for
    (group, chest_level); super entries naturally included in rates/10000.
    The notify rewards list carries base counts; the client multiplies by
    basePoint for Boss display/fly and the server grants basePoint * count.
  * RewardType Normal=0, Big=1 when chest_num>=num(4) and
    chest_level>=chest_level(4), Super=2 when chest_num>=num_super(9999) and
    chest_level>=chest_level_super(4) (unreachable with 12 targets).
  * Exchange coins: systemconfig coin_id2num[activity] = [item 700050, 10]
    -> each spent Shot Token adds 10 accumulate_coin_num; milestone thresholds
    are balloon_extra_reward.consume (5..1000). Free attempts add 0.

Estimated / researched choices:
  * Group progression: 14-day sign loop anchored to server open UTC midnight
    via systemconfig.loop_sign_day; group = min(5, 1 + loop_index)
    (sign_time 1209600 == 14 days in every balloon_conf row); sign_day =
    min(day_in_loop, max_sign_day=12); rewarded_day resets each loop; when a
    new group starts the client panel flag resets so the new-reward popup can
    be requested (req_balloon_panel).
  * Target board layout: official Dead Shot rules state every 12-target board
    contains 2 Keys, 6 Upgrade Points and 4 Point Boosts (+1); the client
    BalloonData applies exactly these counts.  Boost point ids 3,4,5,6 all
    have identical multiple_num=1 in the client config; one of each is placed
    and the 12 positions are shuffled server-side.  `balloon_stage` raw rows
    are preserved in the config but not wired because the client contains no
    reader for that table and its server-side point_get meaning is unknown
    (documented honestly instead of invented).

Run:  python -X utf8 tools/gen_balloon_config.py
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
ACTIVITY_ID = 2965001


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def parse_slot1_with_defaults(name: str, slot: str = "slot1"):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    refs = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
    table = refs.get(slot)
    if table is None:
        raise SystemExit("%s %s missing" % (name, slot))
    bm = re.search(r"ConfigMeta\.BuildMeta\(%s,\s*" % re.escape(slot), text)
    defaults = {}
    if bm:
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], refs)
    entries = table if isinstance(table, list) else list(table.values())
    for e in entries:
        if isinstance(e, dict):
            for dk, dv in defaults.items():
                if dk not in e or e[dk] is None:
                    e[dk] = json.loads(json.dumps(dv))
    return refs, table, entries


def main() -> None:
    ap = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    act = ap.get(ACTIVITY_ID) or ap.get(str(ACTIVITY_ID))
    if not isinstance(act, dict) or int(act.get("activity_type") or 0) != 2965:
        raise SystemExit("activity_prefab[2965001] missing/odd: %r" % (act,))
    dur = [int(x) for x in (act.get("duration") or [])]
    if dur != [863913600] or act.get("activity_name") != "balloon_ui_1":
        raise SystemExit("unexpected balloon activity_prefab: %r" % (act,))

    _, _, conf_rows = parse_slot1_with_defaults("game_config_default_balloon_conf")
    conf = []
    for r in conf_rows:
        if int(r.get("activity") or 0) != ACTIVITY_ID:
            raise SystemExit("balloon_conf activity mismatch: %r" % (r,))
        conf.append({
            "group": int(r.get("group") or 0),
            "activity": ACTIVITY_ID,
            "times_if_infinite": bool(r.get("times_if_infinite")),
            "sign_time": int(r.get("sign_time") or 0),
            "num_super": int(r.get("num_super") or 0),
            "chest_level_super": int(r.get("chest_level_super") or 0),
            "num": int(r.get("num") or 0),
            "chest_level": int(r.get("chest_level") or 0),
        })
    if [x["group"] for x in conf] != [1, 2, 3, 4, 5] \
            or any(x["sign_time"] != 1209600 for x in conf):
        raise SystemExit("unexpected balloon_conf: %r" % (conf,))

    _, _, point_rows = parse_slot1_with_defaults("game_config_default_balloon_point")
    points = OrderedDict()
    for r in point_rows:
        pid = int(r.get("point") or 0)
        points[str(pid)] = {
            "point": pid,
            "type": int(r.get("type") or 0),
            "multiple_num": int(r.get("multiple_num") or 0),
            "activity": int(r.get("activity") or 0),
            "point_prefab": str(r.get("point_prefab") or ""),
            "point_name": str(r.get("point_name") or ""),
            "point_dec": str(r.get("point_dec") or ""),
        }
    if sorted(points) != [str(i) for i in range(1, 7)] \
            or points["1"]["type"] != 1 or points["2"]["type"] != 2 \
            or any(points[str(i)]["multiple_num"] != 1 for i in range(3, 7)):
        raise SystemExit("unexpected balloon_point: %r" % (points,))

    _, _, stage_type_rows = parse_slot1_with_defaults("game_config_default_balloon_stage_type")
    stage_types = OrderedDict()
    for r in stage_type_rows:
        t = int(r.get("type") or 0)
        cost = [int(x) for x in (r.get("cost") or [])]
        if len(cost) != 2 or int(r.get("activity") or 0) != ACTIVITY_ID:
            raise SystemExit("bad balloon_stage_type row: %r" % (r,))
        stage_types[str(t)] = {"type": t, "cost_item": cost[0], "cost_num": cost[1],
                               "activity": ACTIVITY_ID}
    if (stage_types["0"]["cost_num"], stage_types["1"]["cost_num"],
            stage_types["2"]["cost_num"]) != (0, 1, 5) \
            or any(stage_types[str(t)]["cost_item"] != 700050 for t in (0, 1, 2)):
        raise SystemExit("unexpected balloon_stage_type costs: %r" % (stage_types,))

    sign_raw = G.parse_lua_data("game_config_default_balloon_daily_sign")["slot2"]
    sign = OrderedDict()
    for grp in range(1, 6):
        sign[str(grp)] = {}
    for r in sign_raw:
        grp = int(r.get("group") or 0)
        day = int(r.get("day") or 0)
        if grp not in range(1, 6) or day not in range(1, 13):
            raise SystemExit("bad balloon_daily_sign row: %r" % (r,))
        sign[str(grp)][str(day)] = {
            "day": day,
            "reward": pairs(r.get("reward") or []),
        }
    for grp in range(1, 6):
        if sorted(sign[str(grp)], key=int) != [str(i) for i in range(1, 13)] \
                or not sign[str(grp)]["1"]["reward"] \
                or not sign[str(grp)]["12"]["reward"]:
            raise SystemExit("balloon_daily_sign group %d incomplete" % grp)
    if sign["1"]["1"]["reward"] != [[700050, 1]] \
            or sign["1"]["6"]["reward"] != [[115, 300]] \
            or sign["1"]["12"]["reward"] != [[700050, 2], [500240, 1], [510001, 1]]:
        raise SystemExit("balloon_daily_sign reward mismatch: %r" % (sign["1"],))

    _, _, reward_rows = parse_slot1_with_defaults("game_config_default_balloon_reward")
    reward_map = OrderedDict()
    for r in reward_rows:
        grp = int(r.get("group") or 0)
        lvl = int(r.get("chest_level") or 0)
        key = "%d:%d" % (grp, lvl)
        if grp not in range(1, 6) or lvl not in range(1, 5):
            raise SystemExit("bad balloon_reward row: %r" % (r,))
        if key in reward_map:
            raise SystemExit("duplicate balloon_reward %s" % key)
        reward_map[key] = {
            "group": grp, "chest_level": lvl,
            "reward": int(r.get("reward") or 0),
            "chest_name": str(r.get("chest_name") or ""),
            "chest_img": str(r.get("chest_img") or ""),
            "activity": int(r.get("activity") or 0),
        }
    if len(reward_map) != 20 or reward_map["1:1"]["reward"] != 1001001 \
            or reward_map["5:4"]["reward"] != 1005004 \
            or reward_map["1:4"]["chest_level"] != 4:
        raise SystemExit("unexpected balloon_reward map: %r" % (reward_map,))

    drop_raw = G.parse_lua_data("game_config_default_balloon_drop")["slot2"]
    drops = OrderedDict()
    for r in drop_raw:
        did = int(r.get("drop_id") or 0)
        it = pairs(r.get("item") or [])
        if did <= 0 or len(it) != 1:
            raise SystemExit("bad balloon_drop row: %r" % (r,))
        drops.setdefault(str(did), []).append({
            "item": it[0][0], "count": it[0][1],
            "rates": int(r.get("rates") or 0),
            "if_super_reward": bool(r.get("if_super_reward")),
            "activity": int(r.get("activity") or 0),
        })
    if sorted(drops) != sorted(str(x["reward"]) for x in reward_map.values()):
        raise SystemExit("balloon_drop ids do not match balloon_reward ids")
    drop_meta = {}
    for did, lst in drops.items():
        total = sum(x["rates"] for x in lst)
        super_w = sum(x["rates"] for x in lst if x["if_super_reward"])
        if total != 10000:
            raise SystemExit("balloon_drop %s rates sum %d" % (did, total))
        drop_meta[did] = {"total_rate": total, "super_rate": super_w,
                          "entries": lst}
    if drop_meta["1001001"]["super_rate"] != 600 \
            or drop_meta["1001004"]["super_rate"] != 6250 \
            or drop_meta["1005001"]["super_rate"] != 600:
        raise SystemExit("unexpected balloon_drop super rates")

    _, _, extra_rows = parse_slot1_with_defaults("game_config_default_balloon_extra_reward")
    extra = []
    for r in extra_rows:
        rw = pairs(r.get("reward") or [])
        if int(r.get("activity") or 0) != ACTIVITY_ID or not rw:
            raise SystemExit("bad balloon_extra_reward row: %r" % (r,))
        extra.append({"consume": int(r.get("consume") or 0),
                      "reward": rw, "activity": ACTIVITY_ID})
    extra.sort(key=lambda x: x["consume"])
    if [x["consume"] for x in extra] != [5, 10, 30, 60, 90, 120, 150, 180, 210,
                                         240, 270, 300, 360, 420, 480, 540, 600,
                                         700, 800, 1000]:
        raise SystemExit("unexpected extra reward thresholds: %r"
                         % ([x["consume"] for x in extra],))
    if extra[9]["reward"] != [[600047, 2]] or extra[11]["reward"] != [[600047, 2]]:
        raise SystemExit("default reward for 240/300 mismatch: %r"
                         % (extra[9:12],))

    # balloon_stage is a server-only raw table (8 rows, defaults from slot0)
    stage_text = (TMP / "game_config_default_balloon_stage.lua").read_text("utf-8")
    pos = stage_text.find("in pairs({")
    bpos = stage_text.find("{", pos) if pos >= 0 else -1
    if bpos < 0:
        raise SystemExit("balloon_stage rows not found")
    bend = G._balanced(stage_text, bpos)
    stage_rows = G._parse_table_value(stage_text[bpos + 1:bend], {})
    if not isinstance(stage_rows, list):
        stage_rows = list(stage_rows.values())
    stage_defaults = {"rate": 2000, "activity": ACTIVITY_ID, "type": 1}
    stage_table = []
    for r in stage_rows:
        if not isinstance(r, dict):
            raise SystemExit("bad balloon_stage row: %r" % (r,))
        pg = [int(x) for x in (r.get("point_get") or [])]
        stage_table.append({
            "rate": int(r.get("rate", stage_defaults["rate"])),
            "activity": int(r.get("activity", stage_defaults["activity"])),
            "type": int(r.get("type", stage_defaults["type"])),
            "point_get": pg,
        })
    if len(stage_table) != 8 \
            or sum(r["rate"] for r in stage_table if r["type"] == 0) != 10000 \
            or sum(r["rate"] for r in stage_table if r["type"] == 1) != 10000:
        raise SystemExit("unexpected balloon_stage table: %r" % (stage_table,))

    sys_text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    spos = sys_text.find("return {")
    sb = sys_text.find("{", spos)
    se = G._balanced(sys_text, sb)
    sys_raw = G._parse_table_value(sys_text[sb + 1:se], {})
    bsys = sys_raw.get("balloon") if isinstance(sys_raw, dict) else None
    if not isinstance(bsys, dict):
        raise SystemExit("systemconfig.balloon missing")
    coin_map = {}
    for k, v in (bsys.get("coin_id2num") or {}).items():
        try:
            key = str(int(float(k)))
        except (TypeError, ValueError):
            continue
        vv = [int(x) for x in (v or [])]
        if len(vv) >= 2:
            coin_map[key] = {"item": vv[0], "num": vv[1]}
    if coin_map.get("2965001") != {"item": 700050, "num": 10}:
        raise SystemExit("unexpected coin_id2num: %r" % (coin_map,))
    sys_balloon = {
        "max_balloon_idx": int(bsys.get("max_balloon_idx") or 0),
        "loop_sign_day": int(bsys.get("loop_sign_day") or 0),
        "max_sign_day": int(bsys.get("max_sign_day") or 0),
        "max_level_record_num": int(bsys.get("max_level_record_num") or 0),
        "key_num": int(bsys.get("key_num") or 0),
        "max_box_level": int(bsys.get("max_box_level") or 0),
        "coin_id2num": coin_map,
    }
    if (sys_balloon["max_balloon_idx"], sys_balloon["loop_sign_day"],
            sys_balloon["max_sign_day"], sys_balloon["max_level_record_num"],
            sys_balloon["key_num"], sys_balloon["max_box_level"]) != (12, 14, 12, 100, 2, 4):
        raise SystemExit("unexpected systemconfig.balloon: %r" % (sys_balloon,))

    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    err_names = ["err_balloon_level_cost_not_enough", "err_balloon_level_free_not_enough",
                 "err_balloon_level_reward_already_get", "err_balloon_level_not_in_time",
                 "err_balloon_level_repeat_click", "err_balloon_level_repeat_start",
                 "err_balloon_level_not_in_level"]
    errors = {}
    for n in err_names:
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(n), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % n)
        errors[n] = int(m.group(1))
    if [errors[n] for n in err_names] != list(range(40501, 40508)):
        raise SystemExit("unexpected balloon error ids: %r" % errors)

    out = {
        "meta": {
            "source": "client activity_prefab[2965001] + balloon_conf + "
                      "balloon_point + balloon_stage_type + balloon_daily_sign + "
                      "balloon_reward + balloon_drop + balloon_extra_reward + "
                      "balloon_stage + systemconfig.balloon + BalloonDefine/"
                      "BalloonRead/BalloonData + game_proto_errcode (v1.35.46)",
            "schedule_estimated": True,
            "rules": [
                "activity 2965001 permanent (activity_prefab duration 863913600, "
                "times_if_infinite true, end_time 0); first-ever attempt free_times=1",
                "eligibility: Furnace >= 7 (official Help Center 'Why don't I have "
                "the event?'); server day >= 8 (ESTIMATED: Help Center only says "
                "'server open for a certain number of days')",
                "12 targets per stage: 2 Keys (point 1) end the stage; 6 Upgrade "
                "Points (point 2, need_up 2 -> chest_level+1, max 4); 4 Point "
                "Boosts (points 3..6, each multiple_num 1 -> chest_num+1; chest_num "
                "starts 1)",
                "stage costs from balloon_stage_type: Free 0 (uses free_times), "
                "Normal 1x700050, Boss 5x700050; basePoint Free1/Normal1/Boss5; "
                "Boss grants basePoint x final reward counts",
                "chest reward drop id from balloon_reward[group][chest_level]; "
                "chest_num weighted rolls (rates sum 10000, super entries included); "
                "notify rewards carry base counts, grants carry basePoint*count",
                "Big reward if chest_num>=4 and chest_level>=4; Super if "
                "chest_num>=9999 and chest_level>=4 (unreachable with 12 targets)",
                "exchange: coin_id2num[2965001]=[700050,10] -> each spent paid token "
                "adds 10 accumulate_coin_num; free adds 0; milestone thresholds "
                "5..1000 from balloon_extra_reward",
                "ESTIMATED group/sign loop: 14-day server-wide cycle anchored "
                "to UTC midnight of server day 8 (first eligible day; "
                "loop_sign_day=14, sign_time=1209600), so the first cycle "
                "starts at sign_day 1 / group 1; group=min(5, cycle_index+1); "
                "sign_day=min(day_in_cycle, max_sign_day=12); rewarded_day "
                "resets each cycle; req_balloon_panel sets panel=true for "
                "group>1 new-reward popup",
                "ESTIMATED board layout: official Dead Shot rules give fixed "
                "2 keys + 6 upgrades + 4 boosts; client BalloonData applies the "
                "same counters; boosts 3..6 are mechanically identical (all +1) "
                "and one of each is shuffled with the rest",
                "balloon_stage raw 8 rows (type 0/1, rate weights 10000/type, "
                "point_get pairs) preserved as stage_table; client has no reader "
                "and server-side semantics are unknown -> not used for board "
                "generation (documented, not invented)",
            ],
        },
        "activity": {
            "id": ACTIVITY_ID,
            "type": int(act.get("activity_type") or 2965),
            "name": str(act.get("activity_name") or ""),
            "duration": dur,
            "priority": int(act.get("priority") or 0),
            "calendar_show_rule": int(act.get("calendar_show_rule") or 0),
            "permanent": True,
        },
        "client_constants": {
            "max_balloon_idx": 12, "point_cnt": 12, "need_key": 2, "need_up": 2,
            "chest_cnt": 4, "base_point": {"0": 1, "1": 1, "2": 5},
            "stage_type": {"Free": 0, "Normal": 1, "Boss": 2},
            "chest_level": {"Green": 1, "Blue": 2, "Purple": 3, "Orange": 4},
            "reward_type": {"Normal": 0, "Big": 1, "Super": 2},
            "level_point_type": {"None": -1, "Key": 1, "Up": 2,
                                 "Add1": 3, "Add2": 4, "Add3": 5, "Add4": 6},
            "coin_tip_num": 10,
        },
        "conf": conf,
        "points": points,
        "stage_types": stage_types,
        "sign": sign,
        "rewards": reward_map,
        "drops": drop_meta,
        "extra_rewards": extra,
        "stage_table": stage_table,
        "system": sys_balloon,
        "errors": errors,
    }
    p = ROOT / "tools" / "balloon_config.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote %s: conf=%d points=%d stage_types=%d sign_groups=%d "
          "rewards=%d drops=%d extra=%d stage_rows=%d errors=%r"
          % (p, len(conf), len(points), len(stage_types), len(sign),
             len(reward_map), len(drops), len(extra), len(stage_table), errors))


if __name__ == "__main__":
    main()
