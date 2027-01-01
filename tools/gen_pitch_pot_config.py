"""Generate tools/pitch_pot_config.json from client v1.35.46 configs.

Pitch Pot / Pot of Fortune (activity_type 2436) is a solo festival mini-game
with two themed variants:
  * 2436001 PitchPot (pitchpot_ui_01 "Pot of Fortune", priority 994)
  * 2436003 PitchPot_MidAutumn2026 (Mid-Autumn 2026 variant, main icon 481,
    seasonal task rewards include 620281 Lantern of Blessings)

Client sources:
  * activity_prefab[2436001/2436003]: activity_type 2436, name
    pitchpot_ui_01, calendar_desc pitchpot_ui_56, duration [604800, 600]
    (7-day event + 10-minute settlement window), calendar_show_rule 2.
  * pitchpot_config (BuildMeta defaults): ticket_item 960 (Pot Tickets),
    ticket_num 2, advancedbottle_appear 3, normal/advanced hit score rules
    (normal mouth 100, normal handle 150, golden mouth 150, golden handle
    200; First Hit 300, Final Hit 200, Hit Streak 100, Precision Streak 200,
    Perfect Round 350), reward_mail 10327/105017, daily_reward_mail
    10339/105018.
  * pitchpot_warzone: one row per activity (warzone_day 1,
    calendar_show_reward).
  * pitchpot_level: 2 levels (difficulty_group 1000 / 2000,
    normalbottle_count 8, advancedbottle_appear_count 3, ruler_move_speed
    1.47).  Server-perfect score = 300+200+200*(8+3-1)+350+150*8+200*3 =
    4650.
  * pitchpot_level_reward (BuildMeta defaults): 4 score tiers per activity
    (0 / 1000 / 1500 / 2500, warzone_group 1), flat item/resource pairs
    (117 Skin Token, 200103/200104 speedups, 100114/100124 items).
  * pitchpot_level_pot (4 difficulty rows: ruler / golden pot hit lengths)
    and pitchpot_level_difficulty (16 rows: per-bottle-order distance
    weights) are stored for evidence; the mini-game physics run client-side.
  * pitchpot_task + basic_task_config: 13 tasks per activity.
    Daily (group type 1, UTC reset): 1319520/1319537 "Log in" (type 105,
    num 1, reward 960x2 + [620281x1 for 2436003]) and 1319521/1319538
    "Finish 1 round today" (type 262, num 1, reward 960x1 + [620281x1]).
    Seasonal (group type 2): 263 "Earn N points in total" (3000/10000/
    30000/60000) and 264 achievement counters:
      condition [264, 3] First Hit x3
      condition [264, 6] Final Hit x3
      condition [264, 8] Hit Streak (4) or Precision Streak (5):
                          x3 / x10 / x30
      condition [264, 7] Perfect Round: x3 / x10
    Rewards are flat pairs (620281 for 2436003 plus gems 101, speedups,
    shards).
  * Define.AchieveType: 1 Hit, 2 PerfectHit, 3 FirstBottleHit, 4 ContinueHit,
    5 ContinuePerfectHit, 6 LastBottleHit, 7 AllBottleHit.  Client
    PitchPotGame is authoritative for the mini-game outcome and sends
    score, achieve map, n_normal, n_advance in req_pitch_pot_settle.
  * Proto: req_pitch_pot_start 20901 {id} -> {code};
    req_pitch_pot_settle 20902 {id, score, achieve[*pair_int_int],
    n_normal, n_advance} -> {code, main_data};
    req_pitch_pot_task_reward 20903 {id, task_id} -> {code};
    notify_pitch_pot_info 20925 {id, info}; notify_pitch_pot_ticket 20926
    {id, ticket}; notify_pitch_pot_task_update 20927 {id, quest};
    notify_pitch_pot_task_info 20928 {id, task}.
  * Errors: 40701 no_ticket, 40702 not_active, 40703 over_delay_time,
    40704 not_start, 40705 settle_score_max, 40706 settle_achieve,
    40707 config_not_exist, 40708 achieve_not_complete,
    40709 achieve_reward_received, 40710 not_task_component.

Schedule (ESTIMATED): client config has no calendar.  28-day cycle anchored
to the natural account opening UTC midnight, offset 21 days, active 7 days
(server days 22..28, the same final festival week as Festival Turntable
days 23..28; settles until +600 s).  Variant rotates cycle_index % 2 in
order 2436001, 2436003 (56-day supercycle).  Warzone reward group is 1.

Run:  python -X utf8 tools/gen_pitch_pot_config.py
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

OUT = ROOT / "tools" / "pitch_pot_config.json"
ACTIVITY_IDS = [2436001, 2436003]
VARIANTS = {2436001: "PitchPot", 2436003: "PitchPot_MidAutumn2026"}
ACHIEVE_TYPES = {
    1: "Hit", 2: "PerfectHit", 3: "FirstBottleHit", 4: "ContinueHit",
    5: "ContinuePerfectHit", 6: "LastBottleHit", 7: "AllBottleHit",
}
ACHIEVE_COND_ALIASES = {8: [4, 5]}
ERRORS = {
    40701: "no_ticket",
    40702: "not_active",
    40703: "over_delay_time",
    40704: "not_start",
    40705: "settle_score_max",
    40706: "settle_achieve",
    40707: "config_not_exist",
    40708: "achieve_not_complete",
    40709: "achieve_reward_received",
    40710: "not_task_component",
}
PROTOCOLS = {
    "req_pitch_pot_start": 20901,
    "req_pitch_pot_settle": 20902,
    "req_pitch_pot_task_reward": 20903,
    "notify_pitch_pot_info": 20925,
    "notify_pitch_pot_ticket": 20926,
    "notify_pitch_pot_task_update": 20927,
    "notify_pitch_pot_task_info": 20928,
}
SCORE_KEYS = (
    "initial_hit_score", "final_hit_score", "combo_hit_score",
    "combo_precision_hit_score", "all_hit_score",
    "normalbottle_normalhit_score", "normalbottle_precisionhit_score",
    "advancedbottle_normalhit_score", "advancedbottle_precisionhit_score",
    "advancedbottle_appear", "ticket_item", "ticket_num",
)


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    return [[_int(p[0]), _int(p[1])] for p in G.pairs(flat or [])
            if _int(p[0]) > 0 and _int(p[1]) > 0]


def _load_any(name: str) -> dict:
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
        try:
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        except Exception:
            defaults = {}
        if isinstance(defaults, dict):
            s = refs.get(nm)
            if isinstance(s, dict):
                for k, v in list(s.items()):
                    if isinstance(v, list) and not v:
                        s[k] = {}
            if isinstance(s, list):
                s = [{} if (isinstance(x, list) and not x) else x for x in s]
                refs[nm] = s
            entries = []
            if isinstance(s, list):
                entries = [x for x in s if isinstance(x, dict)]
            elif isinstance(s, dict):
                entries = [v for v in s.values() if isinstance(v, dict)]
                if isinstance(s.get("_list"), list):
                    entries += [x for x in s["_list"] if isinstance(x, dict)]
            for entry in entries:
                for dk, dv in defaults.items():
                    if dk not in entry or entry[dk] is None:
                        entry[dk] = copy.deepcopy(dv)
    return refs


def _list_rows(refs: dict, slot: str) -> list[tuple[int, dict]]:
    s = refs.get(slot)
    if isinstance(s, list):
        return [(i, x) for i, x in enumerate(s, 1) if isinstance(x, dict)]
    if isinstance(s, dict):
        out = []
        for i, x in enumerate(s.get("_list") or [], 1):
            if isinstance(x, dict):
                out.append((i, x))
        for k, v in s.items():
            if k != "_list" and isinstance(v, dict):
                out.append((_int(k), v))
        return out
    return []


def main() -> None:
    lang = LangEn()
    prefab = G.parse_lua_data("game_config_default_activity_prefab",
                              apply_buildmeta=True)["slot2"]

    conf_raw = _load_any("game_config_default_pitchpot_config")["slot1"]
    assert sorted(int(k) for k in conf_raw) == ACTIVITY_IDS
    conf = {int(k): v for k, v in conf_raw.items()}
    base_conf = {k: conf[ACTIVITY_IDS[0]][k] for k in SCORE_KEYS}
    for aid in ACTIVITY_IDS[1:]:
        assert {k: conf[aid][k] for k in SCORE_KEYS} == base_conf, aid
    assert _int(base_conf["ticket_item"]) == 960 and _int(base_conf["ticket_num"]) == 2
    assert _int(base_conf["advancedbottle_appear"]) == 3

    warzone_rows = [dict(v) for _, v in _list_rows(
        _load_any("game_config_default_pitchpot_warzone"), "slot1")]
    assert len(warzone_rows) == 2
    wz_by_activity = {_int(r["activity_id"]): r for r in warzone_rows}
    assert sorted(wz_by_activity) == ACTIVITY_IDS
    assert all(_int(r.get("warzone_day"), 1) == 1 for r in warzone_rows)

    level_rows = [dict(v) for _, v in _list_rows(
        _load_any("game_config_default_pitchpot_level"), "slot1")]
    assert len(level_rows) == 2
    levels = {}
    for idx, row in enumerate(level_rows, 1):
        normal = _int(row.get("normalbottle_count"), 8)
        adv = _int(row.get("advancedbottle_appear_count"), 3)
        perfect_score = (_int(base_conf["initial_hit_score"])
                         + _int(base_conf["final_hit_score"])
                         + _int(base_conf["combo_precision_hit_score"]) * (normal + adv - 1)
                         + _int(base_conf["all_hit_score"])
                         + _int(base_conf["normalbottle_precisionhit_score"]) * normal
                         + _int(base_conf["advancedbottle_precisionhit_score"]) * adv)
        levels[str(idx)] = {
            "level": idx,
            "difficulty_group": _int(row.get("difficulty_group")),
            "normalbottle_count": normal,
            "advancedbottle_appear_count": adv,
            "ruler_move_speed": row.get("ruler_move_speed"),
            "perfect_score": perfect_score,
            "max_hits": normal + adv,
            "max_achieve": {
                "1": normal + adv, "2": normal + adv, "3": 1,
                "4": max(0, normal + adv - 1), "5": max(0, normal + adv - 1),
                "6": 1, "7": 1,
            },
        }
    assert levels["1"]["difficulty_group"] == 1000 and levels["2"]["difficulty_group"] == 2000
    assert levels["1"]["perfect_score"] == 4650 and levels["2"]["perfect_score"] == 4650

    reward_rows = [dict(v) for _, v in _list_rows(
        _load_any("game_config_default_pitchpot_level_reward"), "slot2")]
    level_rewards: dict[str, list[dict]] = {}
    for row in reward_rows:
        aid = _int(row.get("activity_id"))
        assert aid in ACTIVITY_IDS, row
        assert _int(row.get("warzone_group"), 1) == 1
        level_rewards.setdefault(str(aid), []).append({
            "reward_score": _int(row.get("reward_score")),
            "warzone_group": _int(row.get("warzone_group"), 1),
            "reward": _pairs(row.get("reward")),
        })
    for aid in ACTIVITY_IDS:
        rows = sorted(level_rewards[str(aid)], key=lambda r: r["reward_score"])
        assert [r["reward_score"] for r in rows] == [0, 1000, 1500, 2500], (aid, rows)
        assert all(r["reward"] for r in rows), (aid, rows)

    task_groups = _list_rows(_load_any("game_config_default_pitchpot_task"), "slot1")
    assert len(task_groups) == 4
    basic = G.parse_lua_data("game_config_default_basic_task_config",
                             apply_buildmeta=True)["slot2"]
    task_ids_by_activity: dict[int, list[int]] = {}
    task_group_type: dict[int, int] = {}
    for _, row in task_groups:
        aid = _int(row.get("activity_id"))
        gtype = _int(row.get("task_type"))
        assert aid in ACTIVITY_IDS and gtype in (1, 2), row
        for tid in [_int(x) for x in row.get("task_group") or []]:
            assert tid > 0 and tid not in task_group_type
            task_ids_by_activity.setdefault(aid, []).append(tid)
            task_group_type[tid] = gtype
    assert sorted(task_ids_by_activity[2436001]) == [1319520, 1319521] + list(range(1319522, 1319533))
    assert sorted(task_ids_by_activity[2436003]) == [1319537, 1319538] + list(range(1319539, 1319550))
    tasks: dict[str, dict] = {}
    for aid, tids in task_ids_by_activity.items():
        for tid in tids:
            row = basic.get(tid) or basic.get(str(tid))
            assert row, tid
            rw = _pairs(row.get("reward"))
            assert rw, (tid, row)
            tasks[str(tid)] = {
                "id": tid, "activity_id": aid,
                "group_type": task_group_type[tid],
                "group": "daily" if task_group_type[tid] == 1 else "seasonal",
                "task_type": _int(row.get("task_type")),
                "num": max(1, _int(row.get("num"), 1)),
                "des_key": str(row.get("des") or ""),
                "des_en": lang.get(str(row.get("des") or "")),
                "reward": rw,
                "condition": [_int(x) for x in (row.get("condition") or [])],
                "jump": [_int(x) for x in (row.get("jump") or [])],
                "category": _int(row.get("category")),
                "rule": _int(row.get("rule")),
            }
    assert Counter((t["activity_id"], t["group_type"], t["task_type"]) for t in tasks.values()) == {
        (2436001, 1, 105): 1, (2436001, 1, 262): 1, (2436001, 2, 263): 4,
        (2436001, 2, 264): 7, (2436003, 1, 105): 1, (2436003, 1, 262): 1,
        (2436003, 2, 263): 4, (2436003, 2, 264): 7,
    }
    # Validate achievement condition mapping and rewards.
    cond_counts = Counter()
    for t in tasks.values():
        if t["task_type"] == 264:
            assert len(t["condition"]) == 2 and t["condition"][0] == 264, t
            ctype = t["condition"][1]
            assert ctype in (3, 6, 7, 8), t
            cond_counts[(t["activity_id"], ctype, t["num"])] += 1
    assert all(v == 1 for v in cond_counts.values()) and len(cond_counts) == 14, cond_counts

    activities = {}
    for aid in ACTIVITY_IDS:
        pf = prefab.get(aid) or prefab.get(str(aid))
        assert pf and _int(pf.get("activity_type")) == 2436, (aid, pf)
        dur = [_int(x) for x in (pf.get("duration") or [])]
        assert dur == [604800, 600], (aid, dur)
        name_key = str(pf.get("activity_name") or "")
        desc_key = str(pf.get("calendar_desc") or "")
        assert name_key == "pitchpot_ui_01" and desc_key == "pitchpot_ui_56"
        wz = wz_by_activity[aid]
        activities[str(aid)] = {
            "id": aid,
            "variant": VARIANTS[aid],
            "activity_type": 2436,
            "name_key": name_key,
            "name_en": lang.get(name_key),
            "desc_key": desc_key,
            "desc_en": lang.get(desc_key),
            "duration": dur,
            "active_seconds": dur[0],
            "settle_seconds": dur[1],
            "priority": _int(pf.get("priority")),
            "main_icon_id": _int(pf.get("main_icon_id")),
            "activity_icon": str(pf.get("activity_icon") or ""),
            "calendar_show_rule": _int(pf.get("calendar_show_rule")),
            "show_currency": [_int(x) for x in (pf.get("show_currency") or [])],
            "warzone_group": 1,
            "warzone_day": _int(wz.get("warzone_day"), 1),
            "calendar_show_reward": [_int(x) for x in (wz.get("calendar_show_reward") or [])],
            "ticket_item": _int(conf[aid].get("ticket_item"), 960),
            "ticket_num": _int(conf[aid].get("ticket_num"), 2),
            "reward_mail": _int(conf[aid].get("reward_mail")),
            "daily_reward_mail": _int(conf[aid].get("daily_reward_mail")),
            "score_rules": {k: _int(conf[aid].get(k)) for k in SCORE_KEYS},
            "daily_task_ids": [t for t in task_ids_by_activity[aid]
                               if task_group_type[t] == 1],
            "seasonal_task_ids": [t for t in task_ids_by_activity[aid]
                                  if task_group_type[t] == 2],
            "level_rewards": level_rewards[str(aid)],
        }

    # evidence-only physics tables
    pot_rows = []
    for _, row in _list_rows(_load_any("game_config_default_pitchpot_level_pot"), "slot0"):
        pot_rows.append({k: _int(row.get(k)) for k in (
            "ruler_normalhit_length", "ruler_precisionhit_length",
            "advcbtl_normalhit_length", "advcbtl_precisionhit_length")})
    assert len(pot_rows) == 4
    diff_rows = []
    for _, row in _list_rows(_load_any("game_config_default_pitchpot_level_difficulty"), "slot1"):
        diff_rows.append({
            "difficulty_group": _int(row.get("difficulty_group")),
            "bottle_order": _int(row.get("bottle_order")),
            "distance_weight": [_int(x) for x in (row.get("distance_weight") or [])],
        })
    assert len(diff_rows) == 16

    res = G.parse_lua_data("game_config_default_resource_conf",
                           apply_buildmeta=True).get("slot2") or {}
    items = G.parse_lua_data("game_config_default_item_config",
                             apply_buildmeta=True)["slot2"]
    names = {}
    for rid in (960, 101, 117):
        rr = res.get(rid) or res.get(str(rid)) or {}
        nk = str(rr.get("name") or "")
        names[str(rid)] = {"kind": "resource", "name_key": nk, "name_en": lang.get(nk)}
    assert names["960"]["name_en"] == "Pot Tickets" and names["101"]["name_en"] == "Gems"
    assert names["117"]["name_en"] == "Skin Token"
    used_items = {200103, 200104, 100114, 100124, 620281}
    for rows in level_rewards.values():
        for r in rows:
            for iid, _ in r["reward"]:
                if str(iid) not in names:
                    used_items.add(iid)
    for t in tasks.values():
        for iid, _ in t["reward"]:
            if str(iid) not in names:
                used_items.add(iid)
    for iid in sorted(used_items):
        it = items.get(iid) or items.get(str(iid)) or {}
        nk = str(it.get("name") or "")
        names[str(iid)] = {"kind": "item", "name_key": nk,
                           "name_en": lang.get(nk),
                           "icon": str(it.get("icon") or ""),
                           "use_type": _int(it.get("use_type"))}

    achievement_names = {}
    for t, name in ACHIEVE_TYPES.items():
        k = "pitchpot_ui_%02d" % {3: 8, 4: 9, 5: 10, 6: 11, 7: 12}.get(t, 0)
        achievement_names[str(t)] = {
            "name": name, "name_key": k if t >= 3 else "",
            "name_en": lang.get(k) if t >= 3 else name,
        }
    assert achievement_names["3"]["name_en"] == "First Hit"
    assert achievement_names["4"]["name_en"] == "Hit Streak"
    assert achievement_names["5"]["name_en"] == "Precision Streak"
    assert achievement_names["6"]["name_en"] == "Final Hit"
    assert achievement_names["7"]["name_en"] == "Perfect Round"

    schedule = {
        "cycle_days": 28,
        "offset_days": 21,
        "active_days": 7,
        "settle_seconds": 600,
        "variants": ACTIVITY_IDS,
        "estimated": True,
        "rule": "28-day cycle anchored to natural account opening UTC midnight; offset 21 -> "
                "active server days 22..28 (7 days = prefab duration[0] 604800), settle grace "
                "600 s (duration[1]); variant = cycle_index % 2 in order 2436001, 2436003 "
                "(56-day supercycle)",
    }

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2436001/2436003], pitchpot_config, "
                      "pitchpot_warzone, pitchpot_level, pitchpot_level_difficulty (16), "
                      "pitchpot_level_pot (4), pitchpot_level_reward (8), pitchpot_task, "
                      "basic_task_config (26 tasks), resource_conf 960/101/117, item_config, "
                      "Define.PitchPotDefine.AchieveType, game_proto",
            "generator": "tools/gen_pitch_pot_config.py",
            "feature": "Pitch Pot / Pot of Fortune (activity_type 2436, 2 seasonal variants)",
            "achievement_types": ACHIEVE_TYPES,
            "condition_aliases": ACHIEVE_COND_ALIASES,
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "protocols": PROTOCOLS,
            "mechanics": {
                "tickets": "Pot Tickets (resource 960). Initial ticket_num=2 top-up at event "
                           "start (estimated; config ticket_num=2); daily login task +2 and "
                           "daily finish-round task +1 accumulate through the event; start "
                           "costs 1 ticket and sets started=true; resume does not charge again.",
                "round": "client PitchPotGame runs 8 normal arrows plus up to 3 golden-pot "
                         "throws (every 3 consecutive handle shots / precision streak). "
                         "Settle sends score, achieve(type->count), n_normal, n_advance. "
                         "Server validates score == 100*n_normal + 150*n_advance + "
                         "50*PerfectHit + 300*FirstHit + 100*HitStreak + 200*PrecisionStreak "
                         "+ 200*FinalHit + 350*PerfectRound and achievement caps, requires "
                         "Hit+PerfectHit == n_normal+n_advance, 0<=n_normal<=8, "
                         "0<=n_advance<=3, 0<=score<=perfect_score(level)=4650.",
                "settle": "finish round: started=false, level=min(level+1, 2) (last level "
                          "repeats), max_score=max, history[type]+=achieve[type], "
                          "total_score+=score, daily finish-round task +1, season tasks "
                          "recomputed, round reward granted immediately from "
                          "pitchpot_level_reward (highest threshold <= score) via "
                          "experts._grant_pairs reason pitch_pot_round_reward.",
                "tasks": "daily (group_type 1) reset at 00:00 UTC: login (type 105, num 1) and "
                         "finish 1 round today (type 262, num 1); seasonal (group_type 2): "
                         "total points type 263 (3000/10000/30000/60000) and achievement "
                         "counter type 264 condition [264, c]: c3 First Hit, c6 Final Hit, "
                         "c8 = c4+c5 Hit/Precision Streak, c7 Perfect Round. Claim validates "
                         "task membership (40710), claimed (40709) and completion (40708).",
                "ticket_sync": "state main_data.ticket mirrors resource 960 count; task "
                               "rewards adding 960 update ticket and push "
                               "notify_pitch_pot_ticket; start spends 1 ticket/resource 960.",
                "schedule": schedule,
            },
            "schedule_estimated": schedule,
        },
        "schedule": schedule,
        "system": {
            "activity_type": 2436,
            "ticket_item": 960,
            "ticket_num": 2,
            "settle_seconds": 600,
            "warzone_group": 1,
            "perfect_score": 4650,
            "score_rules": {k: _int(v) for k, v in base_conf.items()},
            "achievement_types": ACHIEVE_TYPES,
            "condition_aliases": ACHIEVE_COND_ALIASES,
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "protocols": PROTOCOLS,
        },
        "activities": activities,
        "levels": levels,
        "level_rewards": level_rewards,
        "tasks": tasks,
        "achievements": achievement_names,
        "pot_levels": pot_rows,
        "level_difficulty": diff_rows,
        "names": names,
        "errors": {str(k): {"name": v, "code": k} for k, v in sorted(ERRORS.items())},
        "protocols": PROTOCOLS,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "activities", len(activities),
          "levels", len(levels), "reward_tiers", {k: len(v) for k, v in level_rewards.items()},
          "tasks", len(tasks), "pot_levels", len(pot_rows),
          "difficulty_rows", len(diff_rows), "names", len(names))


if __name__ == "__main__":
    main()
