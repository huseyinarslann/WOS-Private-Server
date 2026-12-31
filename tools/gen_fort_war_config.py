"""Generate tools/fort_war_config.json from client v1.35.46 Lua configs.

Fortress / Fort War (PivotFight, "middle stronghold"):
  * systemconfig.fort_war_conf: phase_num=8, start_week_day=2 (Mon=1 ->
    Tuesday), record_limit=200, distribute_time_limit=86400, apply_rank=4,
    apply_alliance_lv=4, fight_time=21600, time_num=3, terrain_level [10,10],
    integrals {21:2, 22:1}, mail ids 20055..20059, dispense_rank=4,
    season/apply/occupy/warrior/special mail templates.
  * systemconfig.fort_pro: control_duration=1800 (30 min continuous hold),
    fight_duration=7200 (2 h battle window).
  * fort_war_battle_time: 5 preferred battle slots, start_hour
    [3, 9, 13, 14, 17] UTC.
  * fort_war_fort_reward: fort ids 2..17 (4 strongholds type 21 = major fort
    open_phase 4; 12 fortresses type 22 = middle fort open_phase 1), dropped
    reward ids 800501..800504 and counts (first/occupation/control treasure,
    warriors treasure 40/1 for fortress, 100/2 stronghold), goal points.
  * fort_war_building: 19 groups x 16 forts (Npc mercenary ids).
  * fort_war_goal: 25 point rows: type 1 flat [100,60] default 1 point,
    type 2/3 param [1,N] N=1..12 -> points [1,1,2,3,4,5,7,9,11,13,15,17].
  * fort_war_season_goal_reward: 10 ranges (1,2-4,5-7,8-15,16-29,30-42,
    43-55,56-71,72-87,88+) with reward pairs.
  * fort_special_reward: 2432 rows = 19 groups x 16 forts x 8 phases:
    special_reward [item,total], special_reward_limit [item,per_member_cap].
  * monster: monster_power for every NPC referenced by fort_war_building.
  * drop_conf 800501..800504 rates [item,count,weight].

Run:  python -X utf8 tools/gen_fort_war_config.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "fort_war_config.json"

NEEDED = (
    "game_config_default_fort_war_battle_time",
    "game_config_default_fort_war_building",
    "game_config_default_fort_war_fort_reward",
    "game_config_default_fort_war_goal",
    "game_config_default_fort_war_season_goal_reward",
    "game_config_default_fort_special_reward",
    "game_config_default_systemconfig",
    "game_config_default_monster",
    "game_config_default_drop_conf",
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


def _parse(name: str) -> dict:
    """Parse every top-level slotN = {...} plus ConfigMeta.BuildMeta defaults."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    for m in re.finditer(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text):
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        defaults = G._parse_table_value(text[pos + 1:end], refs)
        if not isinstance(defaults, dict) or not defaults:
            continue
        for row in G._slot_values(refs.get(m.group(1))):
            for dk, dv in defaults.items():
                if dk not in row or row[dk] is None:
                    row[dk] = copy.deepcopy(dv)
    return refs


def _sys_block(text: str, key: str) -> dict:
    m = re.search(r"(?m)^\t%s = \{" % re.escape(key), text)
    if not m:
        raise KeyError(key)
    pos = text.find("{", m.start())
    end = G._balanced(text, pos)
    val = G._parse_table_value(text[pos + 1:end], {})
    return val if isinstance(val, dict) else {}


def _int(v, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _flat_pairs_simple(flat, out_drop: bool = False):
    if not isinstance(flat, list):
        return []
    out = []
    for i in range(0, len(flat) - 1, 2):
        out.append([_int(flat[i]), _int(flat[i + 1])])
    return out


def _norm_system(conf: dict) -> dict:
    """Normalize Lua map literals parsed by the generic table parser (e.g.
    integrals = {[21.0] = 2, [22.0] = 1} comes back as ["[21.0] = 2", ...])."""
    out = {k: conf.get(k) for k in sorted(conf)}
    for key in ("integrals", "occupy_reward_mail"):
        v = out.get(key)
        if isinstance(v, list):
            m = {}
            for item in v:
                if isinstance(item, str) and "=" in item:
                    k, val = item.split("=", 1)
                    kn = re.findall(r"\d+(?:\.\d+)?", k)
                    vn = re.findall(r"\d+(?:\.\d+)?", val)
                    if kn and vn:
                        m[str(int(float(kn[0])))] = int(float(vn[0]))
            out[key] = m
    return out


def main() -> None:
    for n in NEEDED:
        _ensure_lua(n)

    sys_text = (TMP / "game_config_default_systemconfig.lua").read_text(
        "utf-8", errors="ignore")
    war_conf = _sys_block(sys_text, "fort_war_conf")
    fort_pro = _sys_block(sys_text, "fort_pro")
    assert war_conf.get("phase_num") == 8 and war_conf.get("start_week_day") == 2
    assert war_conf.get("time_num") == 3 and war_conf.get("apply_rank") == 4
    assert war_conf.get("apply_alliance_lv") == 4
    assert fort_pro.get("control_duration") == 1800

    bt = _parse("game_config_default_fort_war_battle_time").get("slot0") or []
    battle_times = [{"start_hour": _int(r.get("start_hour")),
                     "start_hour_ru": _int(r.get("start_hour_ru"))}
                    for r in bt if isinstance(r, dict)]
    assert [x["start_hour"] for x in battle_times] == [3, 9, 13, 14, 17]

    fr = _parse("game_config_default_fort_war_fort_reward").get("slot2") or {}
    forts = {}
    for k, r in fr.items():
        if not isinstance(r, dict):
            continue
        fid = _int(k)
        forts[str(fid)] = {
            "id": fid,
            "type": _int(r.get("type")),
            "number": _int(r.get("number")),
            "open_phase": _int(r.get("open_phase"), 1),
            "map_id": [_int(x) for x in (r.get("map_id") or [])],
            "goal": _int(r.get("goal")),
            "first_treasure": _int(r.get("first_treasure")),
            "occupation_treasure": _int(r.get("occupation_treasure")),
            "control_reward": _int(r.get("control_reward")),
            "warriors_treasure": _int(r.get("warriors_treasure")),
            "first_treasure_num": _int(r.get("first_treasure_num")),
            "occupation_treasure_num": _int(r.get("occupation_treasure_num")),
            "control_reward_num": _int(r.get("control_reward_num")),
            "warriors_treasure_num": _int(r.get("warriors_treasure_num")),
            "warriors_ceiling": _int(r.get("warriors_ceiling")),
            "military_icon": str(r.get("military_icon") or ""),
            "prefabName": str(r.get("prefabName") or ""),
        }
    assert sorted(forts, key=int) == [str(i) for i in range(2, 18)]
    assert sum(1 for v in forts.values() if v["type"] == 21) == 4
    assert sum(1 for v in forts.values() if v["type"] == 22) == 12

    bg = _parse("game_config_default_fort_war_building").get("slot1") or []
    buildings = []
    npc_ids = set()
    for r in bg:
        if not isinstance(r, dict):
            continue
        row = {"group_id": _int(r.get("group_id")), "build_id": _int(r.get("build_id")),
               "npc": _int(r.get("npc")), "type": _int(r.get("type"))}
        buildings.append(row)
        npc_ids.add(row["npc"])
    assert len(buildings) == 304
    assert sorted(set(b["group_id"] for b in buildings)) == list(range(1, 20))
    for g in range(1, 20):
        ids = sorted(b["build_id"] for b in buildings if b["group_id"] == g)
        assert ids == list(range(2, 18)), (g, ids)

    goals_raw = _parse("game_config_default_fort_war_goal").get("slot2") or []
    goals = []
    for r in goals_raw:
        if not isinstance(r, dict):
            continue
        goals.append({"type": _int(r.get("type")), "param": [_int(x) for x in (r.get("param") or [])],
                      "points": _int(r.get("points"), 1)})
    assert len(goals) == 25
    type23 = [g["points"] for g in goals if g["type"] == 2]
    assert type23 == [1, 1, 2, 3, 4, 5, 7, 9, 11, 13, 15, 17], type23

    sgr = _parse("game_config_default_fort_war_season_goal_reward").get("slot2") or []
    season_rewards = []
    for r in sgr:
        if not isinstance(r, dict):
            continue
        season_rewards.append({
            "range": [_int(x) for x in (r.get("range") or [])],
            "rewards": _flat_pairs_simple(r.get("rewards") or []),
        })
    assert len(season_rewards) == 10 and season_rewards[0]["range"] == [1, 1]
    assert season_rewards[-1]["range"] == [88]

    sr = _parse("game_config_default_fort_special_reward").get("slot2") or []
    special = []
    for r in sr:
        if not isinstance(r, dict):
            continue
        special.append({
            "id": _int(r.get("id")), "group_id": _int(r.get("group_id")),
            "phase": _int(r.get("phase")),
            "special_reward": [_int(x) for x in (r.get("special_reward") or [])],
            "special_reward_limit": [_int(x) for x in (r.get("special_reward_limit") or [])],
            "calendar_show_reward": [_int(x) for x in (r.get("calendar_show_reward") or [])],
        })
    assert len(special) == 2432
    assert all(len(x["special_reward"]) == 2 and len(x["special_reward_limit"]) == 2
               for x in special)

    # monster powers for fort NPCs
    mon_text = (TMP / "game_config_default_monster.lua").read_text(
        "utf-8", errors="ignore")
    monsters = {}
    for npc in sorted(npc_ids):
        m = re.search(r"\[%d\] = \{" % npc, mon_text)
        if not m:
            raise SystemExit("monster %s not found" % npc)
        pos = mon_text.find("{", m.start())
        end = G._balanced(mon_text, pos)
        block = mon_text[pos + 1:end]
        pm = re.search(r"monster_power\s*=\s*(\d+)", block)
        monsters[str(npc)] = {"npc": npc,
                              "monster_power": _int(pm.group(1)) if pm else 0}
    assert len(monsters) == len(npc_ids)

    # drop_conf 800501..800504
    dc_text = (TMP / "game_config_default_drop_conf.lua").read_text(
        "utf-8", errors="ignore")
    drops = {}
    for did in (800501, 800502, 800503, 800504):
        m = re.search(r"\[%d\] = \{" % did, dc_text)
        if not m:
            raise SystemExit("drop %s not found" % did)
        pos = dc_text.find("{", m.start())
        end = G._balanced(dc_text, pos)
        block = dc_text[pos + 1:end]
        rm = re.search(r"rates\s*=\s*\{", block)
        rates = []
        if rm:
            rpos = block.find("{", rm.start())
            rend = G._balanced(block, rpos)
            nums = [_int(x) for x in re.findall(r"-?\d+", block[rpos + 1:rend])]
            for i in range(0, len(nums) - 2, 3):
                rates.append([nums[i], nums[i + 1], nums[i + 2]])
        nm = re.search(r'name\s*=\s*"([^"]*)"', block)
        drops[str(did)] = {"id": did, "name": nm.group(1) if nm else "",
                           "rates": rates}
    assert all(drops[str(d)]["rates"] for d in (800501, 800502, 800503, 800504))

    out = {
        "meta": {
            "source": "client v1.35.46 fort_war_* configs + systemconfig.fort_war_conf/"
                      "fort_pro + fort_special_reward + monster + drop_conf",
            "schedule_estimated": True,
            "phase_count": _int(war_conf.get("phase_num"), 8),
            "start_week_day": _int(war_conf.get("start_week_day"), 2),
            "time_num": _int(war_conf.get("time_num"), 3),
            "battle_times": [x["start_hour"] for x in battle_times],
            "notes": [
                "start_week_day=2 with Mon=1 means Sign-Up starts Tuesday 00:00 UTC",
                "client config has no explicit weekday for the fight; community rules and "
                "guides place battles on Friday at the 5 configured UTC hours",
                "forecast/preview window, sign-up end and protect boundaries are server "
                "schedule choices (estimated): Mon preview, Tue-Fri sign-up, Fri fight, "
                "Sat-Mon protect/settlement",
            ],
        },
        "system": _norm_system(war_conf),
        "fort_pro": {k: fort_pro.get(k) for k in sorted(fort_pro)},
        "battle_times": battle_times,
        "forts": forts,
        "buildings": buildings,
        "goals": goals,
        "season_goal_rewards": season_rewards,
        "special_rewards": special,
        "monsters": monsters,
        "drops": drops,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print("wrote", OUT.name, OUT.stat().st_size, "bytes; forts", len(forts),
          "buildings", len(buildings), "goals", len(goals),
          "season_rewards", len(season_rewards), "special", len(special),
          "monsters", len(monsters), "drops", len(drops))


if __name__ == "__main__":
    main()
