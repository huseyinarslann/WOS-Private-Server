"""Generate tools/firecrystal_week_config.json from the v1.35.46 client configs.

Firecrystal Science Week (FirecrystalScienceTaskCtrl, "Firecrystal Week"):
  * firecrystal_mission_config: integral_id 277, lock_condition [5, 337, 1]
    (BuildingUnlock: building 337 War Academy level >= 1)
  * firecrystal_mission_group (4 rows, order 1..4):
      group 1: condition [225, 322], gift 300279
      group 2: condition [323, 9999], gift 300280
      group 3: condition [323, 700], condition_2 [39, 1776643200], gift 300280
      group 4: condition [701, 99999], condition_2 [39, 1776643200], gift 300350
    condition_2 type 39 = Timestamp (client LockConditionHelper: ts < server_time).
    Client selects the first row in descending order whose Monday-zero
    BattleFieldOpenDay is inside condition and condition_2 is met (fallback
    1, 0 when none matches).
  * firecrystal_mission_progress: 16 rows (array ids 1..16) in 4 groups x 4
    chest rows, integral thresholds 2/4/6/8, rewards 100083 or 106 steel.
  * firecrystal_mission_reward: 36 rows = 4 groups x 9 task ids 1319412..1319420:
      reward (free): [277 x1, 100083 x 10/13/13/18]
      extra_reward (paid): [100083 x same, 106 x 4000/6000/12000/8000]
  * basic_task_config 1319412..1319420 (category 33 FirecrystalScienceWeekTask):
      1319412-1319414 task_type 105 num 1/3/5   (cumulative login days)
      1319415-1319417 task_type 134 num 10/20/40 (intel missions)
      1319418-1319420 task_type 160 num 5/15/30  (Polar Terrors defeated)
    (task type meanings match the Japanese Fire Crystal Deep Exploration guide:
     cumulative login 1/3/5 days, 10/20/40 intel missions, 5/15/30 Polar Terrors)
  * client error codes: 40171 err_firecrystal_repeat_purchase,
    40172 err_firecrystal_already_rewarded, 40173 err_firecrystal_no_rewarded_chest;
    generic 901 err_quest_unfinish and 3503 for locked/invalid.

Protocol (FirecrystalScienceTaskCtrl + FirecrystalScienceWeekTask*View):
  notify_firecrystal_quests {quests *quest(id), finishs *firecrystal_quest_reward(id),
      integral, rewarded_chest_ids[], is_pay}
  notify_update_firecrystal_quest {quest{id, progress}}
  notify_update_firecrystal_integral {integral}
  req_get_firecrystal_quest_award {quest_ids[]}
      -> {code, reward_types *pair_int_int(), finish_infos *firecrystal_quest_reward(id)}
     reward_types maps task_id -> 0 (free+paid claimed together), 1 (free only),
     2 (paid only).
  req_get_firecrystal_chest_award {} -> {code, rewarded_chest_ids[]}
     claims all reachable unclaimed chests of the active group and returns the
     newly rewarded chest ids.

Weekly reset: Monday 00:00 UTC (client NextMondayZeroTime / TimeUtil.MondayZeroTime,
server utc_offset 0).  The weekly paid gift (gift_id per group) is a real-money
purchase through PayCtrl/GiftCtrl; there is no game protocol for it, so is_pay
stays false (paid extra rewards are stored/claimable if is_pay is ever set).

Run:  python -X utf8 tools/gen_firecrystal_week_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
CONFIGS = (
    "game_config_default_firecrystal_mission_config",
    "game_config_default_firecrystal_mission_group",
    "game_config_default_firecrystal_mission_progress",
    "game_config_default_firecrystal_mission_reward",
    "game_config_default_basic_task_config",
)


def _ensure_lua(name: str) -> None:
    dst = TMP / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    TMP.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def _ints(v) -> list[int]:
    out = []
    for x in (v or []):
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            pass
    return out


def main():
    for n in CONFIGS:
        _ensure_lua(n)

    # ---- mission config
    mc_raw = G.parse_lua_data("game_config_default_firecrystal_mission_config")
    mrows = mc_raw.get("slot0") or []
    if len(mrows) != 1:
        raise SystemExit("unexpected firecrystal_mission_config: %r" % (mrows,))
    m0 = mrows[0]
    integral_id = int(m0.get("integral_id") or 0)
    lock = _ints(m0.get("lock_condition"))
    if integral_id != 277 or lock != [5, 337, 1]:
        raise SystemExit("unexpected mission config: %r" % (m0,))

    # ---- groups
    gr_raw = G.parse_lua_data("game_config_default_firecrystal_mission_group").get("slot2") or []
    groups = []
    for r in gr_raw:
        cond = _ints(r.get("condition"))
        c2 = _ints(r.get("condition_2"))
        groups.append({
            "group_id": int(r.get("group_id") or 0),
            "order": int(r.get("order") or 0),
            "gift_id": int(r.get("gift_id") or 0),
            "condition": cond,
            "condition_2": c2,
        })
    if sorted((g["group_id"], g["order"]) for g in groups) != [(1, 1), (2, 2), (3, 3), (4, 4)]:
        raise SystemExit("unexpected mission groups: %r" % (groups,))
    by_g = {g["group_id"]: g for g in groups}
    if (by_g[1]["condition"] != [225, 322] or by_g[1]["gift_id"] != 300279
            or by_g[2]["condition"] != [323, 9999] or by_g[2]["gift_id"] != 300280
            or by_g[3]["condition"] != [323, 700] or by_g[3]["condition_2"] != [39, 1776643200]
            or by_g[3]["gift_id"] != 300280
            or by_g[4]["condition"] != [701, 99999] or by_g[4]["condition_2"] != [39, 1776643200]
            or by_g[4]["gift_id"] != 300350):
        raise SystemExit("mission group values changed: %r" % (groups,))

    # ---- progress chests (array ids 1..16)
    pr_raw = G.parse_lua_data("game_config_default_firecrystal_mission_progress").get("slot2") or []
    if len(pr_raw) != 16:
        raise SystemExit("unexpected mission_progress rows: %r" % (len(pr_raw),))
    progress: dict = {}
    for i, r in enumerate(pr_raw, 1):
        rp = pairs(r.get("reward"))
        if len(rp) != 1:
            raise SystemExit("bad progress reward row %s: %r" % (i, r))
        progress[str(i)] = {
            "id": i,
            "group_id": int(r.get("progress_reward_group") or 0),
            "integral": int(r.get("integral") or 0),
            "reward": rp[0],
        }
    if [progress[str(i)]["group_id"] for i in range(1, 17)] != [1] * 4 + [2] * 4 + [3] * 4 + [4] * 4:
        raise SystemExit("progress group layout changed")
    if [progress[str(i)]["integral"] for i in range(1, 17)] != [2, 4, 6, 8] * 4:
        raise SystemExit("progress integral thresholds changed")
    if progress["1"]["reward"] != [100083, 20] or progress["2"]["reward"] != [106, 10000]:
        raise SystemExit("progress reward 1/2 changed: %r %r" % (progress["1"], progress["2"]))

    # ---- mission rewards
    rw_raw = G.parse_lua_data("game_config_default_firecrystal_mission_reward").get("slot2") or []
    if len(rw_raw) != 36:
        raise SystemExit("unexpected mission_reward rows: %r" % (len(rw_raw),))
    rewards: dict = {}
    for r in rw_raw:
        gid = int(r.get("group_id") or 0)
        tid = int(r.get("task_id") or 0)
        free = pairs(r.get("reward"))
        extra = pairs(r.get("extra_reward"))
        if not free or not extra:
            raise SystemExit("empty recipe reward row: %r" % (r,))
        rewards.setdefault(str(gid), {})[str(tid)] = {
            "group_id": gid, "task_id": tid, "reward": free, "extra_reward": extra,
        }
    for gid in range(1, 5):
        if sorted(int(k) for k in rewards[str(gid)]) != list(range(1319412, 1319421)):
            raise SystemExit("reward task ids changed for group %s" % gid)
    if (rewards["1"]["1319412"]["reward"] != [[277, 1], [100083, 10]]
            or rewards["1"]["1319412"]["extra_reward"] != [[100083, 10], [106, 4000]]
            or rewards["1"]["1319414"]["extra_reward"] != [[100083, 10], [106, 8000]]
            or rewards["4"]["1319412"]["reward"] != [[277, 1], [100083, 18]]
            or rewards["4"]["1319414"]["extra_reward"] != [[100083, 18], [106, 16000]]):
        raise SystemExit("mission reward key rows changed")

    # ---- tasks (basic_task_config category 33)
    bt = G.parse_lua_data("game_config_default_basic_task_config").get("slot2") or {}
    tasks: dict = {}
    for tid in range(1319412, 1319421):
        r = bt.get(tid) or bt.get(str(tid))
        if not isinstance(r, dict):
            raise SystemExit("basic_task_config missing %s" % tid)
        if int(r.get("category") or 0) != 33:
            raise SystemExit("task %s category != 33: %r" % (tid, r))
        tasks[str(tid)] = {
            "id": tid,
            "task_type": int(r.get("task_type") or 0),
            "num": int(r.get("num") or 1),
            "des": str(r.get("des") or ""),
            "jump": _ints(r.get("jump")),
            "category": 33,
        }
    exp = {1319412: (105, 1), 1319413: (105, 3), 1319414: (105, 5),
           1319415: (134, 10), 1319416: (134, 20), 1319417: (134, 40),
           1319418: (160, 5), 1319419: (160, 15), 1319420: (160, 30)}
    for tid, (tt, num) in exp.items():
        t = tasks[str(tid)]
        if (t["task_type"], t["num"]) != (tt, num):
            raise SystemExit("task %s changed: %r" % (tid, t))
    if tasks["1319415"]["jump"] != [40042] or tasks["1319418"]["jump"] != [40028]:
        raise SystemExit("task jump targets changed")

    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client configs (firecrystal_mission_* + basic_task_config)",
            "generator": "tools/gen_firecrystal_week_config.py",
            "estimated": ["login_day_activity_rule"],
            "task_types": {
                "105": "login_days",
                "134": "intel_mission",
                "160": "defeat_polar_terror",
            },
            "note": ("task type meanings confirmed by the 9 tasks / 3 tiers and the "
                     "Japanese Fire Crystal Deep Exploration guide (cumulative login 1/3/5 days, "
                     "10/20/40 intel missions, 5/15/30 Polar Terrors); login days are counted on "
                     "the first server request of each UTC day (estimated nuance)"),
        },
        "mission": {"integral_id": integral_id, "lock": {"type": 5, "bid": 337, "lv": 1}},
        "groups": sorted(groups, key=lambda g: g["order"]),
        "tasks": tasks,
        "rewards": rewards,
        "progress": progress,
        "rules": {
            "reset": "monday_00_00_utc",
            "group_day_basis": "server_open_day_at_monday_00_00_utc",
            "condition_2_timestamp_type": 39,
            "task_types": {105: "login_days", 134: "intel_mission", 160: "defeat_polar_terror"},
            "integral_id": integral_id,
            "free_integral_item": 277,
            "paid_gift_handled": False,
            "error_already_rewarded": 40172,
            "error_no_rewarded_chest": 40173,
            "error_quest_unfinish": 901,
            "error_locked_or_invalid": 3503,
        },
    }
    dst = ROOT / "tools" / "firecrystal_week_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    print("  mission:", out["mission"])
    print("  groups:", [(g["group_id"], g["order"], g["condition"], g["condition_2"], g["gift_id"]) for g in out["groups"]])
    print("  tasks:", [(t["id"], t["task_type"], t["num"]) for t in out["tasks"].values()])
    print("  progress rows:", len(progress), "reward rows:", sum(len(v) for v in rewards.values()))
    print("  group1 1319412:", rewards["1"]["1319412"], "group4 1319414 extra:", rewards["4"]["1319414"]["extra_reward"])


if __name__ == "__main__":
    main()
