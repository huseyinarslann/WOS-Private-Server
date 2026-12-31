"""Generate tools/frozen_soil_config.json from client v1.35.46 Lua configs.

Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, activity_type 2416)
is the 7-day free/paid pass paired with Frosty Fortune / Hunt Treasure
(2415001): its tasks grant the Frosty Fortune currency 620115 (Gems of
Enigma, 30 per task) and 714 (FrozenSoilItem pass points), and its milestone
track also pays 620116 (Thorns of Enigma).

Client sources (decompiled chunks under lua_tmp):
  * activity_prefab[2416001]: type 2416, activity_name frozen_soil_bp_001,
    calendar_show_reward [101,620115,500220,610002], BuildMeta default
    duration [604800,0] = 7 days. activity_prefab[2702003] (exchange shop,
    type 2702, duration [691200,0] = 8 days, ending_reminder_item 620116) is
    recorded as unmodeled shop metadata.
  * frozen_soil_bp_config[2416001]: mail_bp 10114, alliance_gift 90101,
    payment_id 190499, group 1, ex_point 500, currency_id 714, mail_task
    10115, rewards [101,100,200103,1] (repeatable special reward), paid_rewards
    [], stamp ["1","3944%"].
  * frozen_soil_bp_group[1]: group 1, reward_group 1, task_group 1, banner
    frozensoil_single_bg_005, condition [11,1], calendar_show_reward
    [101,620115,500220,610002].
  * frozen_soil_bp_reward: 20 rows integral 200..4000 step 200; each row has
    free rewards01 and paid rewards02 as flat [item,count,...] lists, with
    BuildMeta defaults reward_group 1, rewards01 [620115,60], rewards02
    [500220,2,620115,60]. Row 1 paid [101,50,620115,120]; rows 5/10/15 use
    defaults; row 20 (4000) free [500220,1] paid [500220,2,620115,60].
    Read.GetFSRewardConfig appends a repeatable 21st "special" entry with
    rewards01 = base.rewards and integral = 4000 + (floor(max(0,score-4000)/
    ex_point)+1)*ex_point; Helper/Ctrl treat it as claimable once per 500
    points beyond 4000 (first at 4500, then 5000, ...): available extra
    claims = floor(max(0, score - 4000) / 500), extra_reward_count tracks
    claimed count; get_extra_reward grants base.rewards x newly claimed.
  * frozen_soil_task[1]: task_group 1, reward_multiple 2, task_list
    [1317101..1317106], show_rewards [714,510006,620115,100073].
    Tasks from basic_task_config (BuildMeta defaults rule 1, num 1, ...):
      1317101 type 106 num 1   reward [714x200, 620115x30, 200102x10]  recruit hero
      1317102 type 133 num 1000 reward [714x100, 620115x30, 510006x1, 200102x20] speedup minutes (any)
      1317103 type 139 num 10  reward [714x100, 620115x30, 200302x10]  any world monster kill
      1317104 type 118 num 2   reward [714x100, 620115x30, 200402x10]  recruit hero
      1317105 type 134 num 5   reward [714x100, 100073x1, 100092x2]    intel missions
      1317106 type 158 num 30000 reward [714x100, 500230x5, 100092x2] troop power (train/promote)
    Hooks cross-checked with existing verified hooks: type 106/118 -> recruit_hero
    (daily_config hooks), type 134 -> intel_mission, type 133 -> speedup
    item minutes (mobilization.on_speedup), type 139 -> monster kill mtype
    3/25/101 (mobilization.on_monster_kill), type 158 -> troop power via
    troops_config.json power table (mobilization.on_troop_trained).
  * item_config speedup items: use_type 3/4/5/6/7/43, minutes = resources_num
    (or result_condition[0]//60) -> 36 speedup items; only used for task 133.
  * troops_config.json: soldier sid -> power (10100=3 etc.) for task 158.
  * systemconfig.frozen_soil_bp.frozen_soil_bp_receive_all = 5 (one-key
    button requires 5 claimable rewards on client).
  * errcode: 10621 bp_not_exist, 10622 bp_conf_not_exist, 10623
    integral_not_enough, 10624 repeat_purchase, 10625 task_not_complete,
    10626 task_reward_already_get, 10627 task_not_exist.
  * proto: req_frozen_soil_get_bp_reward 13201, get_all_reward 13202,
    get_extra_reward 13203, get_task_reward 13204; notify_frozen_soil_info
    13231, purchase 13232, task_update 13233, integral_update 13234,
    task_info 13235.

Schedule (ESTIMATED cadence, 7 days confirmed by prefab): same 28-day cycle
as Frosty Fortune/Hunt Treasure (2415001), anchored to server open UTC
midnight, active server days 16..22 (cycle_start + 15d .. +22d); Furnace >= 6
+ server day >= 8; fresh F1/day1 accounts keep the 56-push baseline.
payment_id 190499 (paid pass) is real money and not purchasable without a
payment provider; buy stays false naturally (no fake unlock).

Run:  python -X utf8 tools/gen_frozen_soil_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_ID = 2416001
EXCHANGE_ID = 2702003
OUT = ROOT / "tools" / "frozen_soil_config.json"


def parse_slots(name: str):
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
    return refs, defaults, text


def apply_rows(rows, defaults):
    out = []
    for r in rows:
        if isinstance(r, list) and len(r) == 0:
            r = {}
        if not isinstance(r, dict):
            continue
        d = json.loads(json.dumps(defaults)) if defaults else {}
        d.update(r)
        out.append(d)
    return out


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def main() -> None:
    # ---- base config ----
    refs, _df, _ = parse_slots("game_config_default_frozen_soil_bp_config")
    base_tab = refs.get("slot0") or refs.get("slot1")
    base_raw = base_tab.get(ACTIVITY_ID) or base_tab.get(str(ACTIVITY_ID))
    if not isinstance(base_raw, dict):
        raise SystemExit("frozen_soil_bp_config missing 2416001")
    base = json.loads(json.dumps(base_raw))
    if int(base.get("currency_id") or 0) != 714 or int(base.get("ex_point") or 0) != 500:
        raise SystemExit("base config currency/ex_point mismatch")

    # ---- group config ----
    refs, _df, _ = parse_slots("game_config_default_frozen_soil_bp_group")
    gtab = refs.get("slot0") or refs.get("slot1")
    groups = list(gtab.values()) if isinstance(gtab, dict) else list(gtab)
    group = next((g for g in groups if isinstance(g, dict)
                  and int(g.get("group") or 0) == int(base.get("group") or 1)), None)
    if not group:
        raise SystemExit("bp group 1 missing")

    # ---- reward track ----
    refs, defaults, _ = parse_slots("game_config_default_frozen_soil_bp_reward")
    main_tab = refs.get("slot2") or refs.get("slot1")
    raw_rows = list(main_tab.values()) if isinstance(main_tab, dict) else list(main_tab)
    rows = apply_rows(raw_rows, defaults)
    rewards = []
    for idx, r in enumerate(rows, 1):
        if int(r.get("reward_group") or 0) != int(group.get("reward_group") or 1):
            raise SystemExit("reward group mismatch at %d" % idx)
        rewards.append({
            "stage": idx,
            "integral": int(r["integral"]),
            "rewards01": pairs(r.get("rewards01") or []),
            "rewards02": pairs(r.get("rewards02") or []),
        })
    if len(rewards) != 20:
        raise SystemExit("reward rows %d" % len(rewards))
    if [x["integral"] for x in rewards] != [200 * (i + 1) for i in range(20)]:
        raise SystemExit("unexpected integral ladder")
    base_integral = rewards[-1]["integral"]
    step = int(base.get("ex_point") or 500)
    special = {
        "stage": len(rewards) + 1,
        "base_integral": base_integral,
        "step": step,
        "first_claim_score": base_integral + step,
        "rewards": pairs(base.get("rewards") or []),
        "rule": "extra claims available = floor(max(0, score - base_integral) / step); "
                "extra_reward_count tracks claimed; client Read/Helper/Ctrl",
    }

    # ---- task group and basic_task_config ----
    refs, _df, _ = parse_slots("game_config_default_frozen_soil_task")
    ttab = refs.get("slot0") or refs.get("slot1")
    tgroups = list(ttab.values()) if isinstance(ttab, dict) else list(ttab)
    tgroup = next((g for g in tgroups if isinstance(g, dict)
                   and int(g.get("task_group") or 0) == int(group.get("task_group") or 1)), None)
    if not tgroup:
        raise SystemExit("task group missing")
    task_ids = [int(x) for x in (tgroup.get("task_list") or [])]
    basic = G.parse_lua_data("game_config_default_basic_task_config")["slot2"]
    task_hooks = {
        106: {"hook": "recruit_hero", "metric": "events",
              "evidence": "daily_config hooks type:106 -> recruit_hero"},
        118: {"hook": "recruit_hero", "metric": "events",
              "evidence": "gen_daily_config type:118 -> recruit_hero (recruit 2 heroes)"},
        134: {"hook": "intel_mission", "metric": "events",
              "evidence": "daily_config hooks type:134 -> intel_mission"},
        133: {"hook": "speedup_minutes", "metric": "minutes",
              "evidence": "mobilization.on_speedup task type 133 -> speedup item minutes (empty condition = any speedup use_type 3/4/5/6/7/43)"},
        139: {"hook": "monster_kill", "metric": "kills",
              "evidence": "mobilization.on_monster_kill task type 139 -> any monster mtype 3/25/101 +1"},
        158: {"hook": "troop_power", "metric": "power",
              "evidence": "mobilization.on_troop_trained task type 158 -> troop_power[sid] * count"},
    }
    tasks = []
    for tid in task_ids:
        r = basic.get(tid) or basic.get(str(tid))
        if not isinstance(r, dict):
            raise SystemExit("basic_task_config missing %d" % tid)
        tt = int(r.get("task_type") or 0)
        h = task_hooks.get(tt)
        if not h:
            raise SystemExit("task %d unverified type %d" % (tid, tt))
        tasks.append({
            "id": tid,
            "task_type": tt,
            "num": int(r.get("num") or 1),
            "des": str(r.get("des") or ""),
            "category": int(r.get("category") or 0),
            "reward": pairs(r.get("reward") or []),
            "condition": list(r.get("condition") or []),
            "jump": list(r.get("jump") or []),
            "hook": h["hook"],
            "metric": h["metric"],
            "hook_evidence": h["evidence"],
        })
    if [t["id"] for t in tasks] != [1317101, 1317102, 1317103, 1317104, 1317105, 1317106]:
        raise SystemExit("unexpected task ids")
    if [t["task_type"] for t in tasks] != [106, 133, 139, 118, 134, 158]:
        raise SystemExit("unexpected task types")

    # ---- speedups (item_config) ----
    items = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=False)["slot2"]
    speedups = {}
    for iid, r in items.items():
        if not isinstance(r, dict):
            continue
        ut = int(r.get("use_type") or 0)
        if ut not in (3, 4, 5, 6, 7, 43):
            continue
        mins = int(r.get("resources_num") or 0)
        if mins <= 0:
            rc = r.get("result_condition") or []
            if rc and isinstance(rc[0], (int, float)):
                mins = int(rc[0]) // 60
        if mins > 0:
            speedups[str(int(iid))] = {"use_type": ut, "minutes": mins}
    if len(speedups) < 30 or speedups.get("200203", {}).get("minutes") != 60:
        raise SystemExit("speedup table incomplete")

    # ---- troop power from troops_config.json ----
    troop_cfg = json.loads((ROOT / "tools" / "troops_config.json").read_text("utf-8"))
    troop_power = {}
    for grp in (troop_cfg.get("types") or {}).values():
        for tier, row in (grp.get("tiers") or {}).items():
            sid = int(row.get("sid") or 0)
            if sid:
                troop_power[str(sid)] = int(row.get("power") or 0)
    if troop_power.get("10100") != 3:
        raise SystemExit("troop_power 10100 != 3")

    # ---- system / prefabs ----
    systemconfig = G.parse_lua_data("game_config_default_systemconfig", apply_buildmeta=False)
    sys_root = systemconfig.get("slot1") or systemconfig.get("slot0") or systemconfig
    fs_sys = sys_root.get("frozen_soil_bp") if isinstance(sys_root, dict) else None
    receive_all = int((fs_sys or {}).get("frozen_soil_bp_receive_all") or 5)
    prefabs = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    prefab = json.loads(json.dumps(prefabs.get(ACTIVITY_ID) or prefabs.get(str(ACTIVITY_ID))))
    exchange_prefab = json.loads(json.dumps(prefabs.get(EXCHANGE_ID) or prefabs.get(str(EXCHANGE_ID))))
    if prefab.get("duration") != [604800, 0]:
        raise SystemExit("prefab 2416001 duration %r" % (prefab.get("duration"),))

    out = {
        "meta": {
            "source": "client v1.35.46 Lua configs (frozen_soil_bp_*, frozen_soil_task, "
                      "basic_task_config, item_config speedups, troops_config, systemconfig, activity_prefab) + Lua flaw logic",
            "activity_id": ACTIVITY_ID,
            "activity_type": 2416,
            "client_name_key": "frozen_soil_bp_001",
            "english_name": "Frozen Soil Pass / Treasure Hunt Drill (Frosty Fortune part 1)",
            "partner_activity_id": 2415001,
            "schedule_estimated": True,
            "payment_unmodeled": True,
            "shop_prefab_unmodeled": True,
            "duration_evidence": "activity_prefab[2416001].duration = [604800, 0] (7 days, BuildMeta default)",
            "extra_reward_rule": "available = floor(max(0, score - 4000) / 500); first extra reward at 4500; base rewards [101x100, 200103x1] each",
            "task_multiplier_rule": "reward_multiple=2: bought pass claims 2x in one click (count=2) or remaining 1x after free claim; unbought first claim count=1; reward x count granted and received_count += count",
            "notes": [
                "620115 (Gems of Enigma) comes from task rewards (30 per first/free/double claim) and paid/free pass milestone rewards; 620116 (Thorns of Enigma) comes from pass milestone rewards (20/30/50/100/200/60).",
                "Pass points 714 are a resource (resource_conf[714]); task rewards grant 714; state.integral mirrors resources[714]; leftover 714 is cleared when the event expires / new cycle starts.",
                "paid pass payment_id 190499 and 5 alliance gift / 700 gems etc. are real-money; no payment provider -> buy stays false, paid track stays locked honestly.",
                "2702003 (frozen soil exchange shop, 8 days) is not modeled; 620116 spending shop is outside this module.",
                "schedule cadence/offset shares Frosty Fortune 2415001 window: 28-day cycle, server days 16..22, Furnace>=6 + day>=8; prefab duration 7 days.",
            ],
        },
        "schedule": {
            "cycle_days": 28, "active_days": 7, "offset_days": 15,
            "active_start_day": 16, "active_end_day": 22,
            "duration_sec": 604800, "furnace_min": 6, "min_server_day": 8,
            "estimated": True,
            "paired_activity_id": 2415001,
        },
        "base": base,
        "group": group,
        "rewards": rewards,
        "special": special,
        "task_group": {
            "task_group": int(tgroup["task_group"]),
            "reward_multiple": int(tgroup.get("reward_multiple") or 2),
            "task_list": task_ids,
            "show_rewards": [int(x) for x in (tgroup.get("show_rewards") or [])],
        },
        "tasks": tasks,
        "speedups": speedups,
        "troop_power": troop_power,
        "system": {"frozen_soil_bp_receive_all": receive_all},
        "activity_prefab": prefab,
        "exchange_prefab": exchange_prefab,
        "errors": {
            "10621": "bp_not_exist",
            "10622": "bp_conf_not_exist",
            "10623": "integral_not_enough",
            "10624": "repeat_purchase",
            "10625": "task_not_complete",
            "10626": "task_reward_already_get",
            "10627": "task_not_exist",
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote", OUT.name, "bytes", OUT.stat().st_size)
    print("base", base)
    print("rewards", len(rewards), "first", rewards[0], "last", rewards[-1])
    print("special", special)
    print("tasks", [(t["id"], t["task_type"], t["num"], t["hook"], t["reward"]) for t in tasks])
    print("speedups", len(speedups), "troop_power", len(troop_power), "receive_all", receive_all)
    print("prefab duration", prefab.get("duration"), "exchange duration", exchange_prefab.get("duration"))


if __name__ == "__main__":
    main()
