"""Client arsenal battlefield tables shared by Arsenal War & Arsenal League.

Sources (client v1.35.46, lua_tmp):
  * game_config_default_arsenalwar_building (slot2, 11 buildings):
      type 201 Imperial Foundry (1), 202 Prototype Site (2),
      203 Repair Facility (4), 204 Munitions Warehouse (1),
      205 Mercenary Camp (1), 206 Transit Station (1), 207 Boiler Room (1)
      fields: x, y, open (seconds after battle start), control_time (120s),
      first_integral [alliance, personal] one-off first-control bonus,
      continued_integral [alliance, personal] points per second while held,
      continued_storage (direct payout capacity before overflow split),
      personal_points_speedup [hold_seconds, personal_per_second_after],
      buff / buff_value / buff_show, build_name, prefab_name.
  * game_config_default_arsenal_war_battlefield_map_obj (slot1):
      map object footprint per type (default 3x3; 201 6x6, 202 4x4,
      208 2x2, 209/210 1x1, 5 1x1).
  * game_config_default_arsenal_war_battlefield_mass (slot1 + ConfigMeta):
      persons_max 5, marchers_persons 1, prepare_time [60, 120, 180, 300].
"""
from __future__ import annotations

import gen_pet_config as G


def extract() -> dict:
    rows = G.parse_lua_data("game_config_default_arsenalwar_building").get("slot2") or []
    buildings = []
    for i, r in enumerate(rows, start=1):
        if not isinstance(r, dict):
            continue
        buildings.append({
            "id": i,
            "type": int(r.get("type") or 0),
            "x": int(r.get("x") or 0),
            "y": int(r.get("y") or 0),
            "open": int(r.get("open") or 0),
            "control_time": int(r.get("control_time") or 120),
            "first_integral": [int(x) for x in (r.get("first_integral") or [0, 0])],
            "continued_integral": [int(x) for x in (r.get("continued_integral") or [0, 0])],
            "continued_storage": int(r.get("continued_storage") or 0),
            "personal_points_speedup": [int(x) for x in (r.get("personal_points_speedup") or [1800, 0])],
            "buff": [int(x) for x in (r.get("buff") or [])],
            "buff_value": [str(x) for x in (r.get("buff_value") or [])],
            "buff_show": str(r.get("buff_show") or ""),
            "name": str(r.get("build_name") or ""),
            "prefab": str(r.get("prefab_name") or ""),
        })
    assert len(buildings) == 11
    by_type: dict[int, list[dict]] = {}
    for b in buildings:
        by_type.setdefault(b["type"], []).append(b)
    assert sorted(by_type) == [201, 202, 203, 204, 205, 206, 207]
    assert [len(by_type[t]) for t in (201, 202, 203, 204, 205, 206, 207)] == [1, 2, 4, 1, 1, 1, 1]
    b201 = by_type[201][0]
    assert b201["first_integral"] == [9000, 4500] and b201["continued_integral"] == [30, 15]
    assert b201["open"] == 900 and b201["control_time"] == 120 and b201["continued_storage"] == 6000
    assert b201["personal_points_speedup"] == [1800, 30]
    assert by_type[202][0]["first_integral"] == [6000, 3000] and by_type[202][0]["continued_integral"] == [20, 10]
    assert by_type[203][0]["first_integral"] == [3000, 1500] and by_type[203][0]["continued_integral"] == [10, 5]
    assert by_type[204][0]["buff"] == [4, 2001, 1, 4, 2002, 1] and by_type[204][0]["open"] == 900
    assert by_type[205][0]["open"] == 900 and by_type[206][0]["buff"] == [3, 5000]
    assert by_type[207][0]["buff"] == [2, 5000] and by_type[207][0]["open"] == 180

    mo_raw = G.parse_lua_data("game_config_default_arsenal_war_battlefield_map_obj").get("slot1") or {}
    map_obj = {"default": {"width": 3, "height": 3}}
    for k, v in mo_raw.items():
        if k == "_list" or not isinstance(v, dict) or not v.get("width"):
            continue
        map_obj[str(int(k))] = {"width": int(v["width"]), "height": int(v["height"])}
    assert map_obj["201"] == {"width": 6, "height": 6} and map_obj["202"] == {"width": 4, "height": 4}
    assert map_obj["208"] == {"width": 2, "height": 2} and map_obj["209"] == {"width": 1, "height": 1}

    mass = {"persons_max": 5, "marchers_persons": 1, "prepare_time": [60, 120, 180, 300]}
    # Arsenal Supplies crumb lifetime / weapon workshop waves: no client config
    # table -> web Foundry Battle guides (two waves ~15:00 & 20:00, ~4,800 points
    # per workshop); flagged estimated.
    workshop = {"waves": [{"at": 900, "count": 4, "points": 4800},
                          {"at": 1200, "count": 4, "points": 4800}],
                "collect_sec": 60, "lifetime_sec": 900,
                "estimated": True,
                "source": "web Foundry Battle guides (wosguru/wostools): 2 waves, ~4,800 pts each"}
    return {"buildings": buildings, "map_obj": map_obj, "mass": mass, "workshop": workshop}


if __name__ == "__main__":
    import json
    print(json.dumps(extract(), ensure_ascii=False)[:1200])
