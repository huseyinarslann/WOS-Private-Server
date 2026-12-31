"""Generate tools/daily_activity_config.json from client v1.35.46 configs.

Daily Task Activity (Vision of Dawn) — activities 2414001 (early states) and
2414002 (Fire Crystal Age mission set).  Client sources:

  * activity_prefab[2414001] / [2414002]: activity_type 2414, duration
    [259200, 0] = 3 days, activity_name daily_activity_name_01, calendar_desc
    daily_task_ui_3, func_des 40, calendar_show_reward [500220, 610002, 200104]
    (2414001) / [500220, 100081, 610002] (2414002).
  * daily_activity_task (slot0 list): {activity_id, task_list}:
      2414001 -> 1316000..1316009, 2414002 -> 1316100..1316109.
  * basic_task_config rows for those 20 task ids: task_type, category 12,
    num, des, reward (flat [id,count] pairs), jump, rule, condition,
    preconditions.  Reward pair id 712 = Hope (resource_conf[712], also
    systemconfig.daily_target_activity.act_id_to_resouce [2414001]=712,
    [2414002]=712); other pairs are side rewards.
      - 139 Defeat N Beasts (num 5 / 15)
      - 160 Rally N Polar Terrors (num 3 / 10; jump [40028])
      - 137 Gather N resources (num 3,000,000 / 10,000,000)
      - 158 Gain N troop power from training (2414001: 50k/100k/150k; jump
        [40025, 321]; troop power from troops_config.json)
      - 118 Use Advanced (condition [250,1], num 10) / Epic (condition
        [250,2], num 10 / 30) Recruitment (2414002 only)
      - 164 Buy any pack (jump [40052], hope 20; real-money, no payment
        provider -> stays 0, never auto-completed)
  * daily_activity_reward (slot1 list + ConfigMeta.BuildMeta defaults
    integration=110, activity_id=2414002, box_open=box_bg_010,
    box_close=box_bg_009): 10 rows = 5 chests per activity at thresholds
    10, 30, 50, 80, 110 with noraml_reward flat pairs.
  * systemconfig.daily_target_activity: mail_id 10077.
  * proto: req_daily_task_activity_get_task_reward 12921 {id,task_id},
    req_daily_task_activity_get_integral_reward 12922 {id,integral} (the
    client's idx field is dropped by sproto), notify_daily_task_activity_info
    12931 {info{id,start_ts,end_ts,received_reward[{id,value}],
    quests[{id,progress}], finishs[{id,isgetaward}], integral}},
    notify_daily_task_activity_task_update 12932 {id,quest{id,progress}},
    notify_daily_task_activity_integral_update 12933 {id,integral}.

Run:  python -X utf8 tools/gen_daily_activity_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

OUT = ROOT / "tools" / "daily_activity_config.json"
ACTIVITIES = (2414001, 2414002)
POINT_RES = 712
CHEST_THRESHOLDS = [10, 30, 50, 80, 110]

TASK_SUPPORT = {
    "139": {"metric": "defeat_beast",
            "source": "daily.add_progress('defeat_beast') from features_live world monster victory (mtype 3/25/101)"},
    "160": {"metric": "defeat_polar_terror",
            "source": "daily.add_progress('defeat_polar_terror') from features_live Polar Terror victory"},
    "137": {"metric": "gather_total",
            "source": "daily.add_progress('gather_<resource_id>') numeric gather hooks summed per day"},
    "158": {"metric": "train_power",
            "source": "features_live._finish_barrack_training -> daily_activity.on_troops_trained(sid,count) * troops_config power"},
    "118": {"metric": "recruit_advanced|recruit_epic",
            "source": "condition [250,1]=Advanced / [250,2]=Epic; daily.add_progress('recruit_advanced'/'recruit_epic') from hero_search_times"},
    "164": {"metric": None,
            "source": "real-money purchase task (jump 40052) - no payment provider exists; stays 0 and is never auto-completed"},
}


def pairs(flat) -> list[list[int]]:
    return G.pairs(flat)


def split_reward(flat) -> tuple[int, list[list[int]]]:
    hope = 0
    items = []
    for iid, cnt in pairs(flat):
        if iid == POINT_RES:
            hope += cnt
        else:
            items.append([iid, cnt])
    return hope, items


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def main() -> None:
    prefab = G.parse_lua_data("game_config_default_activity_prefab", apply_buildmeta=False)["slot2"]
    dat = G.parse_lua_data("game_config_default_daily_activity_task", apply_buildmeta=False)["slot0"]
    task_lists = {int(r["activity_id"]): [int(x) for x in r["task_list"]] for r in dat}
    assert task_lists == {
        2414001: list(range(1316000, 1316010)),
        2414002: list(range(1316100, 1316110)),
    }, task_lists

    basic = G.parse_lua_data("game_config_default_basic_task_config", apply_buildmeta=True)["slot2"]

    reward_rows = G.parse_lua_data("game_config_default_daily_activity_reward", apply_buildmeta=False)["slot1"]
    defaults = {"integration": 110, "activity_id": 2414002,
                "box_open": "box_bg_010", "box_close": "box_bg_009"}
    rewards_by_act: dict[int, list[dict]] = {a: [] for a in ACTIVITIES}
    for raw in reward_rows:
        row = dict(defaults)
        row.update({k: v for k, v in raw.items() if v is not None})
        act = int(row["activity_id"])
        assert act in rewards_by_act, row
        rewards_by_act[act].append({
            "integration": int(row["integration"]),
            "noraml_reward": pairs(row.get("noraml_reward")),
            "box_open": str(row["box_open"]),
            "box_close": str(row["box_close"]),
        })
    for act, rows in rewards_by_act.items():
        assert [r["integration"] for r in rows] == CHEST_THRESHOLDS, (act, rows)

    res_conf = G.parse_lua_data("game_config_default_resource_conf", apply_buildmeta=False)["slot2"]
    res712 = res_conf.get(POINT_RES) or res_conf.get(str(POINT_RES))
    assert res712, "resource_conf[712] missing"
    mail_conf = G.parse_lua_data("game_config_default_mail_conf", apply_buildmeta=False)
    mail77 = None
    for k, v in mail_conf.items():
        if isinstance(v, dict) and (10077 in v or "10077" in v):
            mail77 = v.get(10077) or v.get("10077")
            break
    assert mail77, "mail_conf[10077] missing"

    activities = {}
    for act in ACTIVITIES:
        pf = prefab.get(act) or prefab.get(str(act))
        assert pf and int(pf.get("activity_type") or 0) == 2414, pf
        assert [int(x) for x in pf.get("duration") or []] == [259200, 0], pf
        tasks = []
        for tid in task_lists[act]:
            row = basic.get(tid) or basic.get(str(tid))
            assert row, "missing basic_task_config row %d" % tid
            ttype = int(row.get("task_type") or 0)
            num = int(row.get("num") or 1)
            hope, items = split_reward(row.get("reward"))
            cond = [int(x) for x in (row.get("condition") or [])]
            if ttype == 139:
                metric = "defeat_beast"
            elif ttype == 160:
                metric = "defeat_polar_terror"
            elif ttype == 137:
                metric = "gather_total"
            elif ttype == 158:
                metric = "train_power"
            elif ttype == 118:
                assert cond and cond[0] == 250 and cond[1] in (1, 2), (tid, cond)
                metric = "recruit_advanced" if cond[1] == 1 else "recruit_epic"
            elif ttype == 164:
                metric = None  # real-money purchase: no payment provider
            else:
                raise SystemExit("unexpected task type %d for %d" % (ttype, tid))
            tasks.append({
                "id": tid,
                "task_type": ttype,
                "category": int(row.get("category") or 0),
                "num": num,
                "des": str(row.get("des") or ""),
                "reward": pairs(row.get("reward")),
                "hope": int(hope),
                "items": items,
                "jump": [int(x) for x in (row.get("jump") or [])],
                "rule": int(row.get("rule") or 0),
                "condition": cond,
                "preconditions": [int(x) for x in (row.get("preconditions") or [])],
                "metric": metric,
            })
        # sanity: early set has 158 (troop power), FC set has 118 (recruit); both have paid 164
        types = [t["task_type"] for t in tasks]
        if act == 2414001:
            assert types == [139, 139, 160, 160, 137, 137, 158, 158, 158, 164], types
        else:
            assert types == [139, 139, 160, 160, 137, 137, 118, 118, 118, 164], types
        assert [t["hope"] for t in tasks] == [2, 4, 2, 4, 2, 4, 2, 4, 10, 20], (act, [t["hope"] for t in tasks])
        assert sum(t["hope"] for t in tasks if t["metric"] is not None) == 34
        assert sum(t["hope"] for t in tasks) == 54
        activities[str(act)] = {
            "id": act,
            "name_key": str(pf.get("activity_name") or ""),
            "desc_key": str(pf.get("calendar_desc") or pf.get("slogan") or ""),
            "slogan_key": str(pf.get("slogan") or ""),
            "icon": str(pf.get("activity_icon") or ""),
            "banner": str(pf.get("banner") or ""),
            "priority": int(pf.get("priority") or 0),
            "func_des": int(pf.get("func_des") or 0),
            "location_rule": int(pf.get("location_rule") or 0),
            "duration": [int(x) for x in pf.get("duration") or []],
            "calendar_show_reward": [int(x) for x in (pf.get("calendar_show_reward") or [])],
            "tasks": tasks,
            "rewards": sorted(rewards_by_act[act], key=lambda r: r["integration"]),
        }

    # Troop power per soldier id (task type 158 = gained troop power).
    troops = json.loads((ROOT / "tools" / "troops_config.json").read_text("utf-8"))
    troop_power = {}
    for tname, t in (troops.get("types") or {}).items():
        for tier, row in (t.get("tiers") or {}).items():
            sid, pw = int(row.get("sid") or 0), int(row.get("power") or 0)
            if sid > 0 and pw > 0:
                troop_power[str(sid)] = pw
    assert troop_power, "troops_config power table empty"

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2414001/2414002], daily_activity_task, "
                      "daily_activity_reward, basic_task_config[1316000..1316009/1316100..1316109], "
                      "resource_conf[712], systemconfig.daily_target_activity, proto tags 12921/12922/12931..12933",
            "generator": "tools/gen_daily_activity_config.py",
            "feature": "Vision of Dawn / Daily Task Activity (early 2414001, Fire Crystal Age 2414002)",
            "point_resource": POINT_RES,
            "hope_rule": "flat reward pairs: id 712 = Hope (event integral, accumulates over the 3-day event, "
                         "never spent, not added to resources/backpack); other pairs are side rewards granted on claim",
            "daily_reset_rule": "task progress and claimed-task flags reset at 00:00 UTC; Hope (integral) and "
                                "claimed chest flags persist for the whole 3-day event",
            "chest_thresholds": CHEST_THRESHOLDS,
            "auto_complete_rule": "progress = min(today_metric, task.num); tasks of the same metric share the "
                                  "daily counter so a higher target also completes lower ones in the line",
            "task_types": {
                "139": "Defeat 5/15 Beasts", "160": "Rally 3/10 Polar Terrors",
                "137": "Gather 3,000,000/10,000,000 resources", "158": "Gain 50k/100k/150k troop power",
                "118": "Use Advanced Recruitment 10 / Epic Recruitment 10 and 30", "164": "Buy any pack (paid, 20 Hope)",
            },
            "task_support": TASK_SUPPORT,
            "schedule_estimated": {
                "cycle_days": 28,
                "active_from_day": 2,
                "active_days": 3,
                "fc_variant_start_day": 113,
                "cycle_formula": "server_day=unlock_module.server_day(data,now); day_in_cycle=(server_day-1)%28+1; "
                                 "active when 2<=day_in_cycle<=4 (days 2-4, 30-32, 58-60, ...); start_ts = UTC "
                                 "midnight of server day 2 of the cycle; end_ts = start_ts + 259200",
                "variant_rule": "activity 2414002 (Fire Crystal Age recruitment missions) when the event start "
                                "server day >= 113 (guides: recruitment missions appear between day 100 and 113 "
                                "of the state), otherwise 2414001 (early mission set)",
                "evidence": "activity_prefab duration [259200,0] = 3 days (client-confirmed); daily task reset and "
                            "3-day duration from official Help Center/guides; cadence is 'occasional/monthly, no "
                            "fixed date' -> 28-day cycle / days 2-4 / day-113 variant boundary are estimated",
            },
        },
        "activities": activities,
        "point_resource": {
            "id": POINT_RES,
            "name_key": str(res712.get("name") or ""),
            "desc_key": str(res712.get("describe") or ""),
            "icon": str(res712.get("icon1") or res712.get("icon2") or ""),
            "quality": int(res712.get("quality") or 0),
        },
        "mail_id": 10077,
        "mail": {"id": 10077, "life": int(mail77.get("life") or 0), "subType": int(mail77.get("subType") or 0)},
        "troop_power": troop_power,
        "errors": {"generic": 3503},
        "protocols": {
            "req_daily_task_activity_get_task_reward": 12921,
            "req_daily_task_activity_get_integral_reward": 12922,
            "notify_daily_task_activity_info": 12931,
            "notify_daily_task_activity_task_update": 12932,
            "notify_daily_task_activity_integral_update": 12933,
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "activities", list(activities),
          "tasks", {k: len(v["tasks"]) for k, v in activities.items()},
          "rewards", {k: [r["integration"] for r in v["rewards"]] for k, v in activities.items()},
          "troop_power", len(troop_power))


if __name__ == "__main__":
    main()
