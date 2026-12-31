"""Generate tools/triangle_war_config.json from client v1.35.46 configs.

Triangle War / Strongest Kingdom / Three Alliances War (activity 2920001,
type 2920).  Client config tables:
  * strongest_king_base_conf: group 1 rules (vote_time 172800, sign_up_time
    172800, matching_time 86400, match_time 86400; match_time_stage 5 stages
    [7200,43200,50400,68400,75600]; battle_time 5 start hours [3,9,13,14,17];
    matching_need_number 15, sign_up_max 4, vote_max 5, battle_quantity_limit
    30, substitute_quantity_limit 10, troop_num 3, player_castlelv 16,
    march_revive_time 60, march_revive_cost 600, fight_speed_up_cost [101,5000],
    group2_condition1 6 / group2_condition2 40, battle_stage_time, soldier_num,
    bye alliance/personal rewards, ...).
  * strongest_king_alliance_reward: 3 rank rows (1..3) flat reward pairs.
  * strongest_king_personal_reward: 7 rank rows (1..7) flat reward pairs.
  * strongest_king_exploits_reward: 30 rows (corps_rank 1..3, points_from
    range, reward pairs, group_id 1).
  * strongest_king_battle_condition: 4 admittance condition rows.
  * strongest_king_building / building_obj / custom_trianglewar_map_building
    / strongest_king_npc: 94 buildings + positions + NPC guardians.
  * strongest_king_map / guide / record / rules_explain.

Activity duration from activity_prefab[2920001] = [518400, 0] (6 days):
Vote 2d + SignUp 2d + Matching 1d + Fighting 1d.  The weekly Monday 00:00 UTC
anchor and the Sunday closed gap are server schedule choices (estimated; the
client only receives state_begin_ts/state_end_ts from the server).

Run:  python -X utf8 tools/gen_triangle_war_config.py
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
import speedup_items as SI  # noqa: E402

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "triangle_war_config.json"

NEEDED = (
    "game_config_default_strongest_king_base_conf",
    "game_config_default_strongest_king_alliance_reward",
    "game_config_default_strongest_king_personal_reward",
    "game_config_default_strongest_king_exploits_reward",
    "game_config_default_strongest_king_battle_condition",
    "game_config_default_strongest_king_battle_time",
    "game_config_default_strongest_king_building",
    "game_config_default_strongest_king_building_obj",
    "game_config_default_strongest_king_guide",
    "game_config_default_strongest_king_map",
    "game_config_default_strongest_king_npc",
    "game_config_default_strongest_king_record",
    "game_config_default_strongest_king_rules_explain",
    "game_config_custom_trianglewar_map_building",
    "game_config_default_triangle_war_edge",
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


def _parse_slots(name: str) -> tuple[dict, str]:
    """Parse top-level slotN = {...} and apply ConfigMeta.BuildMeta defaults."""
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
    return refs, text


def _parse_direct_return(name: str):
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
    m = re.search(r"(?m)^return\s*\{", text)
    if not m:
        raise ValueError("no return table in " + name)
    pos = text.find("{", m.start())
    end = G._balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {})


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([_int(flat[i]), _int(flat[i + 1])])
    return out


def _range(raw) -> list[int]:
    if isinstance(raw, list):
        return [_int(x) for x in raw]
    if raw is None:
        return []
    return [_int(raw)]


def _keyed_rows(tbl) -> list[dict]:
    """Numeric-keyed Lua table -> sorted list of rows (drops _list/noise)."""
    rows = []
    if isinstance(tbl, list):
        for i, r in enumerate(tbl, 1):
            if isinstance(r, dict):
                r = dict(r)
                r.setdefault("id", i)
                rows.append(r)
        return rows
    if isinstance(tbl, dict):
        # Lua array part (positional entries) is kept under "_list" by gen_pet_config.
        for i, r in enumerate(tbl.get("_list") or [], 1):
            if isinstance(r, dict):
                r = dict(r)
                r.setdefault("id", i)
                rows.append(r)
        for k, r in tbl.items():
            if k == "_list" or not isinstance(r, dict):
                continue
            kk = _int(k, 0)
            if kk <= 0:
                continue
            r = dict(r)
            r.setdefault("id", kk)
            rows.append(r)
    rows.sort(key=lambda r: _int(r.get("id")))
    return rows


def _clean_base(conf: dict) -> dict:
    out = {}
    for k in sorted(conf):
        v = conf[k]
        if k in ("match_bye_alliance_reward", "match_bye_personal_reward",
                 "fight_speed_up_cost"):
            out[k] = _pairs(v)
        elif k == "soldier_num":
            out[k] = [_int(x) for x in (v or [])]
        elif k in ("match_time_stage", "match_time_stage_ru", "battle_stage_time"):
            out[k] = [_int(x) for x in (v or [])]
        else:
            out[k] = v
    return out


def main() -> None:
    for n in NEEDED:
        _ensure_lua(n)

    refs, _ = _parse_slots("game_config_default_strongest_king_base_conf")
    base = _clean_base(G._slot_values(refs.get("slot0"))[0])
    assert base["group_id"] == 1
    assert base["vote_time"] == 172800 and base["sign_up_time"] == 172800
    assert base["matching_time"] == 86400 and base["match_time"] == 86400
    assert base["match_time_stage"] == [7200, 43200, 50400, 68400, 75600]
    assert base["matching_need_number"] == 15 and base["troop_num"] == 3
    assert base["battle_quantity_limit"] == 30 and base["substitute_quantity_limit"] == 10

    refs, _ = _parse_slots("game_config_default_strongest_king_alliance_reward")
    alliance_rewards = []
    for r in G._slot_values(refs.get("slot1")):
        alliance_rewards.append({
            "rank_range": _range(r.get("rank_range")),
            "rewards": _pairs(r.get("reward")),
            "group_id": _int(r.get("group_id"), 1),
            "activity_id": _int(r.get("activity_id"), 2920001),
        })
    assert len(alliance_rewards) == 3

    refs, _ = _parse_slots("game_config_default_strongest_king_personal_reward")
    personal_rewards = []
    for r in G._slot_values(refs.get("slot1")):
        personal_rewards.append({
            "rank_range": _range(r.get("rank_range")),
            "rewards": _pairs(r.get("reward")),
            "group_id": _int(r.get("group_id"), 1),
            "activity_id": _int(r.get("activity_id"), 2920001),
        })
    assert len(personal_rewards) == 7

    refs, _ = _parse_slots("game_config_default_strongest_king_exploits_reward")
    exploits = []
    for r in G._slot_values(refs.get("slot2")):
        exploits.append({
            "corps_rank": _int(r.get("corps_rank")),
            "group_id": _int(r.get("group_id"), 1),
            "points_from": _range(r.get("points_from")),
            "rewards": _pairs(r.get("reward")),
        })
    assert len(exploits) == 30 and {x["group_id"] for x in exploits} == {1, 24}
    assert {x["corps_rank"] for x in exploits} == {1, 2, 3}
    bye_alliance = base["match_bye_alliance_reward"]
    bye_personal = base["match_bye_personal_reward"]
    assert len(bye_alliance) == 7 and len(bye_personal) == 6

    refs, _ = _parse_slots("game_config_default_strongest_king_battle_condition")
    conditions = []
    for r in G._slot_values(refs.get("slot0")):
        conditions.append({
            "type": _int(r.get("type")),
            "tips": str(r.get("tips") or ""),
            "jump": [_int(x) for x in (r.get("jump") if isinstance(r.get("jump"), list) else [])],
        })
    assert len(conditions) == 4

    battle_times = _parse_direct_return("game_config_default_strongest_king_battle_time")
    battle_times = [{"start_hour": _int(r.get("start_hour"))} for r in battle_times if isinstance(r, dict)]
    assert [x["start_hour"] for x in battle_times] == [3, 9, 13, 14, 17]

    refs, _ = _parse_slots("game_config_default_strongest_king_building")
    buildings = []
    for r in _keyed_rows(refs.get("slot2")):
        b = {k: v for k, v in r.items() if not str(k).startswith("dup")}
        for k in ("id", "build_type", "build_type_client", "unlock_stage", "area_id",
                  "npc_id", "capture_goal", "extra_goal", "appointment",
                  "res_recover_addition", "fight_time"):
            if k in b:
                b[k] = _int(b[k])
        for k in ("buff_1", "buff_2", "buff_3", "buff_4", "buff_5"):
            if k in b:
                b[k] = [_int(x) for x in (b[k] if isinstance(b[k], list) else [])]
        buildings.append(b)
    assert len(buildings) == 94
    b1 = next(b for b in buildings if b["id"] == 1)
    assert b1["build_type"] == 402 and b1["capture_goal"] == 30

    refs, _ = _parse_slots("game_config_default_strongest_king_building_obj")
    objects = {}
    for k, r in (refs.get("slot1") or {}).items():
        if isinstance(r, dict):
            objects[str(_int(k))] = {
                "id": _int(k), "name": str(r.get("name") or ""),
                "icon": str(r.get("icon") or ""),
                "width": _int(r.get("width"), 4), "height": _int(r.get("height"), 4),
            }
    assert sorted(objects) == ["401", "402", "403", "404", "405"]

    refs, _ = _parse_slots("game_config_default_strongest_king_map")
    m = refs.get("slot0") or {}
    camps = []
    lst = m.get("_list") or []
    for i, r in enumerate(lst, 1):
        if isinstance(r, dict):
            camps.append({"id": i, "name": str(r.get("name") or "")})
    for k, r in m.items():
        if k == "_list" or not isinstance(r, dict):
            continue
        camps.append({"id": _int(k), "name": str(r.get("name") or "")})
    camps.sort(key=lambda x: x["id"])
    assert [c["id"] for c in camps] == [1, 2, 3, 5]

    refs, npc_text = _parse_slots("game_config_default_strongest_king_npc")
    # Empty `{}` rows parse as empty Lua arrays ([]); BuildMeta still fills
    # them with the defaults (group 2, 2.52M power) in the client.
    bm = re.search(r"ConfigMeta\.BuildMeta\(slot2,\s*", npc_text)
    if bm:
        pos = npc_text.find("{", bm.end() - 1)
        end = G._balanced(npc_text, pos)
        npc_defaults = G._parse_table_value(npc_text[pos + 1:end], refs)
        if isinstance(npc_defaults, dict):
            for k, v in list(refs["slot2"].items()):
                if k != "_list" and not isinstance(v, dict):
                    refs["slot2"][k] = copy.deepcopy(npc_defaults)
    npcs = {}
    for r in _keyed_rows(refs.get("slot2")):
        nid = _int(r.get("id"))
        if "monster_power" not in r or not r.get("name"):
            continue
        npcs[str(nid)] = {
            "id": nid, "name": str(r.get("name") or ""),
            "head": str(r.get("head") or ""),
            "monster_power": _int(r.get("monster_power")),
            "group": _int(r.get("group"), 2),
            "soldier": [_int(x) for x in (r.get("soldier") if isinstance(r.get("soldier"), list) else [])],
        }
    assert len(npcs) == 28 and all(v["monster_power"] > 0 for v in npcs.values())

    map_b = _parse_direct_return("game_config_custom_trianglewar_map_building")
    map_buildings = {}
    if isinstance(map_b, dict):
        # Lua array entry [1] is the center building (id 1); map entries carry
        # explicit ids (101..331).
        for i, r in enumerate(map_b.get("_list") or [], 1):
            if isinstance(r, dict) and isinstance(r.get("pos"), list):
                map_buildings[str(i)] = {
                    "id": i,
                    "pos": [float(x) for x in r["pos"] if isinstance(x, (int, float))],
                }
        for k, r in map_b.items():
            if k == "_list" or not isinstance(r, dict) or not isinstance(r.get("pos"), list):
                continue
            map_buildings[str(_int(k))] = {
                "id": _int(k),
                "pos": [float(x) for x in r["pos"] if isinstance(x, (int, float))],
            }
    assert len(map_buildings) == 94
    assert map_buildings["1"]["pos"] == [70.5, 0.0, 68.5]

    refs, _ = _parse_slots("game_config_default_triangle_war_edge")
    edges = {}
    for k, r in (refs.get("slot1") or {}).items():
        if isinstance(r, dict):
            edges[str(_int(k))] = {
                "road_id": _int(r.get("road_id"), _int(k)),
                # BuildMeta default: from=1, distance=60, cost_food=1500,
                # bidirect=1, type=false
                "from": _int(r.get("from"), 1),
                "to": _int(r.get("to")),
                "distance": _int(r.get("distance"), 60),
                "cost_food": _int(r.get("cost_food"), 1500),
                "type": bool(r.get("type")),
                "bidirect": _int(r.get("bidirect"), 0),
            }
    assert len(edges) == 126
    assert edges["1128"]["from"] == 1 and edges["1128"]["to"] == 128
    assert edges["1128"]["cost_food"] == 5500 and edges["1128"]["bidirect"] == 1
    assert edges["101108"]["from"] == 101 and edges["101108"]["distance"] == 90

    refs, _ = _parse_slots("game_config_default_strongest_king_guide")
    guide = []
    for r in G._slot_values(refs.get("slot1")):
        guide.append({k: (str(v) if isinstance(v, str) else v) for k, v in r.items()
                      if not str(k).startswith("dup")})
    assert len(guide) == 9

    refs, _ = _parse_slots("game_config_default_strongest_king_record")
    records_cfg = []
    for r in G._slot_values(refs.get("slot1")):
        records_cfg.append({"name": str(r.get("name") or ""),
                            "icon": str(r.get("icon") or ""),
                            "icon_bg": str(r.get("icon_bg") or "")})
    assert len(records_cfg) == 11

    refs, _ = _parse_slots("game_config_default_strongest_king_rules_explain")
    rules = []
    for r in G._slot_values(refs.get("slot1")):
        rules.append({k: v for k, v in r.items() if not str(k).startswith("dup")})
    assert len(rules) == 7

    out = {
        "meta": {
            "source": "client v1.35.46 strongest_king_* / triangle_war_edge / "
                      "custom_trianglewar_map_building + activity_prefab[2920001]",
            "activity_id": 2920001,
            "activity_type": 2920,
            "duration": [518400, 0],
            "schedule_estimated": True,
            "camp_names": [c["name"] for c in camps if c["id"] in (1, 2, 3)],
            "notes": [
                "activity_prefab[2920001].duration = [518400, 0] (6 days); "
                "vote_time 172800 + sign_up_time 172800 + matching_time 86400 + "
                "match_time 86400 = 518400 exactly",
                "server schedule (estimated): weekly Monday 00:00 UTC Vote 2d -> "
                "SignUp 2d -> Matching 1d -> Fighting 1d (Saturday) -> Sunday closed",
                "match_time_stage [7200,43200,50400,68400,75600] = battlefield start "
                "offset from Fighting day 00:00 UTC for selected slot 1..5",
                "single-player natural server: only one real alliance exists, so a "
                "signed-up legion is treated as bye (config match_bye_* rewards); "
                "matching_need_number 15 is relaxed for the solo alliance (estimated)",
            ],
        },
        "base": base,
        "battle_times": battle_times,
        "battle_conditions": conditions,
        "alliance_rewards": alliance_rewards,
        "personal_rewards": personal_rewards,
        "exploits_rewards": exploits,
        "buildings": buildings,
        "building_objects": objects,
        "map_buildings": map_buildings,
        "edges": edges,
        "map_camps": camps,
        "npcs": npcs,
        "guide": guide,
        "records": records_cfg,
        "rules": rules,
        # 30 client speedup items (200101..200506) with real durations used by
        # march_speedup (shared extraction from item_config use_type 3..7).
        "speedup_items": SI.extract(),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote triangle_war_config.json %d bytes; buildings %d positions %d edges %d npcs %d "
          "rewards A%d P%d E%d speedups %d" % (
              OUT.stat().st_size, len(buildings), len(map_buildings), len(edges), len(npcs),
              len(alliance_rewards), len(personal_rewards), len(exploits),
              len(out["speedup_items"])))


if __name__ == "__main__":
    main()
