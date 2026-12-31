"""Generate tools/truck_escort_config.json from client v1.35.46 Lua configs.

Sources (Tundra Trade Route / Truck Escort, activity_type 2426):
  * game_config_default_activity_prefab[2426001/2426002]:
      duration 2426001 = [86400, 86400, 100800, 72000] (4 stages: preview
      24h, trade 24h, trade 28h, end 20h = 4 days); 2426002 = [5x86400,
      100800, 72000] (7 stages = 7 days); open_condition [1,6] (furnace lv 6)
  * game_config_default_truck_escort_config: 2426001 solo, 2426002 ties
      alliance_duel_id 2425001; ConfigMeta defaults: invite_assist_number 1,
      assist_number 10, suffer_plunder_number 2, plunder_number 4,
      out_end_time 14400, assist_reward_limit 3, plunder_list_cd 3,
      plunder_list_number 8, initial_drive_number 4, be_plundered_interval
      600, meanwhile_drive_umber 2, special_reward 734, unlock [1,12]
      (furnace lv 12), cost_item [600061,1]
  * truck_escort_quality (6 rows; index = quality: 2=N .. 6=UR, UR has
      suffer_plunder_number 1, formation_id 2001..2005)
  * truck_escort_random: 6 quality-weight rows (row 6 = SSR 10000)
  * truck_escort_diamond_cost: 5 rows 100/200/300/400/500 diamonds (101)
  * truck_escort_basis_reward: metatable table (8 loop rows + base row);
      activity 2426001/2426002 x quality 2..5 -> reward (102/103/104/105)
      + special_reward (734)
  * truck_escort_random_reward: metatable table (52 loop rows + base row);
      activity/group/quality/server-day(condition [24,lo,hi]) -> grid_number,
      drop_confirm [drop_id, count], drop_random [drop_id, weight,...]
  * drop_conf entries 800975..801000: rates [item, count, weight,...]
  * truck_escort_assist_reward: 5 rows
  * truck_escort_group: preview calendar reward_c by activity/group/server day
  * truck_escort_defeat (display rows)
  * truck_escort_route: 820 routes {time seconds, route [fixed obj ids]};
      world_map_fixed_obj[obj_id] gives x,y (route start point)

Client config contains no calendar anchor (schedule is estimated, see module).
Run:  python -X utf8 tools/gen_truck_escort_config.py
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
OUT = Path(__file__).resolve().parent / "truck_escort_config.json"

LOOP_CONFIGS = (
    "game_config_default_truck_escort_basis_reward",
    "game_config_default_truck_escort_random_reward",
)
PLAIN_CONFIGS = (
    "game_config_default_activity_prefab",
    "game_config_default_truck_escort_config",
    "game_config_default_truck_escort_group",
    "game_config_default_truck_escort_quality",
    "game_config_default_truck_escort_random",
    "game_config_default_truck_escort_diamond_cost",
    "game_config_default_truck_escort_assist_reward",
    "game_config_default_truck_escort_defeat",
    "game_config_default_truck_escort_route",
    "game_config_default_world_map_fixed_obj",
    "game_config_default_drop_conf",
    "game_proto_errcode",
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


def loop_rows(name: str) -> list:
    """Parse the `for slot14, slot15 in pairs({ ... }) do` row list."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    i = text.find("in pairs({")
    if i < 0:
        return []
    p = text.find("{", i)
    end = G._balanced(text, p)
    refs = G.parse_lua_data(name, apply_buildmeta=False)
    rows = G._parse_table_value(text[p + 1:end], refs)
    if not isinstance(rows, list):
        rows = list(rows.values()) if isinstance(rows, dict) else []
    return [r if isinstance(r, dict) else {} for r in rows]


def pairs_flat(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            out.append([int(v[i]), int(v[i + 1])])
    return out


def main() -> None:
    for n in LOOP_CONFIGS + PLAIN_CONFIGS:
        _ensure_lua(n)

    # ------------------------------------------------------------ activity
    prefab = G.parse_lua_data("game_config_default_activity_prefab", apply_buildmeta=False)
    plist = prefab.get("slot2")
    activities = {}
    for aid in (2426001, 2426002):
        e = (plist or {}).get(aid) or (plist or {}).get(str(aid))
        if not isinstance(e, dict):
            raise SystemExit("activity_prefab[%d] missing" % aid)
        oc = e.get("open_condiftion") or [1, 6]
        activities[str(aid)] = {
            "id": aid,
            "type": int(e.get("activity_type") or 2426),
            "name": e.get("activity_name") or "truck_escort_ui_1",
            "slogan": e.get("slogan") or "",
            "duration": [int(x) for x in (e.get("duration") or [])],
            "open_condition": [int(x) for x in oc],
            "open_furnace": int(oc[1]) if len(oc) >= 2 else 6,
            "calendar_rewards": [int(x) for x in (e.get("calendar_show_reward") or [])],
        }

    # ------------------------------------------------------------ config
    system = {
        "invite_assist_number": 1,
        "assist_number": 10,
        "suffer_plunder_number": 2,
        "plunder_number": 4,
        "out_end_time": 14400,
        "assist_reward_limit": 3,
        "plunder_list_cd": 3,
        "plunder_list_number": 8,
        "initial_drive_number": 4,
        "be_plundered_interval": 600,
        "meanwhile_drive_umber": 2,
        "special_reward": 734,
        "unlock": [1, 12],
        "cost_item": [600061, 1],
    }
    raw_cfg = G.parse_lua_data("game_config_default_truck_escort_config")["slot1"]
    cfg_map = {}
    for row in raw_cfg:
        merged = copy.deepcopy(system)
        merged.update(row)
        aid = str(int(row["activity_id"]))
        merged["unlock"] = [int(x) for x in merged.get("unlock") or system["unlock"]]
        merged["cost_item"] = [int(x) for x in merged.get("cost_item") or system["cost_item"]]
        cfg_map[aid] = merged

    # ------------------------------------------------------------ qualities
    qrows = G.parse_lua_data("game_config_default_truck_escort_quality")["slot2"]
    qualities = {}
    for q in range(2, 7):
        r = qrows[q - 1]
        qualities[str(q)] = {
            "quality": q,
            "name": r.get("name"),
            "des": r.get("des"),
            "formation_id": int(r.get("formation_id")),
            "suffer_plunder_number": int(r.get("suffer_plunder_number", 2)),
            "world_icon": r.get("world_icon"),
            "static_truck_icon": r.get("static_truck_icon"),
            "info_icon": r.get("info_icon"),
            "flat_icon": r.get("flat_icon"),
            "map_flat_icon": r.get("map_flat_icon"),
            "chat_icon": r.get("chat_icon"),
        }

    # ------------------------------------------------------------ quality random
    qrand = []
    for row in G.parse_lua_data("game_config_default_truck_escort_random")["slot0"]:
        qrand.append([[int(x[0]), int(x[1])] for x in pairs_flat(row.get("quality_random"))])
    max_ssr = None
    for idx, weights in enumerate(qrand, start=1):
        for q, w in weights:
            if q == 5 and w >= 10000:
                max_ssr = idx
                break
        if max_ssr:
            break

    # ------------------------------------------------------------ diamond cost
    diamond_cost = []
    for row in G.parse_lua_data("game_config_default_truck_escort_diamond_cost")["slot0"]:
        diamond_cost.append([int(x) for x in row["cost"]])

    # ------------------------------------------------------------ basis reward
    basis_raw = G.parse_lua_data("game_config_default_truck_escort_basis_reward", apply_buildmeta=False)
    base_basis = basis_raw["slot0"]
    base_basis = {
        "activity_id": int(base_basis.get("activity_id", 2426002)),
        "quality": int(base_basis.get("quality", 5)),
        "condition": base_basis.get("condition") or [24, 0, 999999],
        "special_reward": pairs_flat(base_basis.get("special_reward")),
        "reward": pairs_flat(base_basis.get("reward")),
    }
    basis_rows = []
    for row in loop_rows("game_config_default_truck_escort_basis_reward"):
        e = copy.deepcopy(base_basis)
        if "activity_id" in row:
            e["activity_id"] = int(row["activity_id"])
        if "quality" in row:
            e["quality"] = int(row["quality"])
        if "condition" in row:
            e["condition"] = row["condition"]
        if "special_reward" in row:
            e["special_reward"] = pairs_flat(row["special_reward"])
        if "reward" in row:
            e["reward"] = pairs_flat(row["reward"])
        basis_rows.append(e)
    basis = {}
    for e in basis_rows:
        aid = str(e["activity_id"])
        q = str(e["quality"])
        spec = e["special_reward"][0] if e["special_reward"] else [system["special_reward"], 0]
        items = list(e["reward"])
        if spec and int(spec[1]) > 0:
            items.append([int(spec[0]), int(spec[1])])
        basis.setdefault(aid, {})[q] = {
            "condition": [int(x) for x in e["condition"]],
            "special_reward": [int(spec[0]), int(spec[1])],
            "reward": e["reward"],
            "items": items,
        }

    # ------------------------------------------------------------ random reward
    rr_raw = G.parse_lua_data("game_config_default_truck_escort_random_reward", apply_buildmeta=False)
    b = rr_raw["slot0"]
    base_rr = {
        "activity_id": int(b.get("activity_id", 2426002)),
        "quality": int(b.get("quality", 5)),
        "group": int(b.get("group", 1)),
        "grid_number": int(b.get("grid_number", 8)),
        "condition": b.get("condition") or [24, 22, 24],
        "drop_confirm": [int(b["drop_confirm"][0]), int(b["drop_confirm"][1])],
        "drop_random": pairs_flat(b.get("drop_random")),
    }
    rr_effective = []
    for row in loop_rows("game_config_default_truck_escort_random_reward"):
        e = copy.deepcopy(base_rr)
        for k in ("activity_id", "quality", "group", "grid_number"):
            if k in row:
                e[k] = int(row[k])
        if "condition" in row:
            e["condition"] = row["condition"]
        if "drop_confirm" in row:
            e["drop_confirm"] = [int(row["drop_confirm"][0]), int(row["drop_confirm"][1])]
        if "drop_random" in row:
            e["drop_random"] = pairs_flat(row["drop_random"])
        rr_effective.append(e)
    random_rewards = {}
    for e in rr_effective:
        cond = [int(x) for x in e["condition"]]
        lo, hi = (cond[1], cond[2]) if len(cond) >= 3 else (0, 9999999)
        aid = str(e["activity_id"])
        grp = str(e["group"])
        q = str(e["quality"])
        lst = random_rewards.setdefault(aid, {}).setdefault(grp, {}).setdefault(q, [])
        # replace duplicates or overlapping identical ranges
        lst = [x for x in lst if not (x["lo"] == lo and x["hi"] == hi)]
        lst.append({
            "lo": int(lo), "hi": int(hi),
            "grid_number": int(e["grid_number"]),
            "drop_confirm": e["drop_confirm"],
            "drop_random": e["drop_random"],
        })
        lst.sort(key=lambda x: (x["lo"], x["hi"]))
        random_rewards[aid][grp][q] = lst

    # ------------------------------------------------------------ drops
    drop_all = G.parse_lua_data("game_config_default_drop_conf").get("slot2") or {}
    drops = {}
    for did in range(800975, 801001):
        e = drop_all.get(did) or drop_all.get(str(did))
        if not isinstance(e, dict):
            raise SystemExit("drop_conf[%d] missing" % did)
        drops[str(did)] = [[int(x[0]), int(x[1]), int(x[2])]
                           for x in pairs_flat3(e.get("rates") or [])]

    # ------------------------------------------------------------ assist reward
    assist = []
    for row in G.parse_lua_data("game_config_default_truck_escort_assist_reward")["slot1"]:
        assist.append(pairs_flat(row.get("reward")))

    # ------------------------------------------------------------ groups
    group_rows = G.parse_lua_data("game_config_default_truck_escort_group")["slot2"]
    groups = {}
    for row in group_rows:
        if not isinstance(row, dict):
            continue
        aid = str(int(row["activity_id"]))
        cond = row.get("condition_1") or [24, 0, 999999]
        groups.setdefault(aid, []).append({
            "group": int(row.get("group", 1)),
            "lo": int(cond[1]), "hi": int(cond[2]),
            "reward_c": [int(x) for x in (row.get("reward_c") or [])],
        })
    for aid in groups:
        groups[aid].sort(key=lambda x: (x["group"], x["lo"]))

    # ------------------------------------------------------------ defeat (display)
    defeat = []
    for row in G.parse_lua_data("game_config_default_truck_escort_defeat")["slot0"]:
        defeat.append({
            "string": row.get("string"), "icon": row.get("icon"),
            "unlock": [int(x) for x in (row.get("unlock") or [])],
            "jump_config_id": [int(x) for x in (row.get("jump_config_id") or [])],
        })

    # ------------------------------------------------------------ routes
    fixed = G.parse_lua_data("game_config_default_world_map_fixed_obj", apply_buildmeta=False)["slot1"]
    routes_raw = G.parse_lua_data("game_config_default_truck_escort_route")["slot1"]
    default_route_time = 12439  # ConfigMeta.BuildMeta(slot1, {time = 12439})
    routes = []
    for r in routes_raw:
        rl = r.get("route") or []
        so = int(rl[0]) if rl else 0
        f = fixed[so - 1] if 0 < so <= len(fixed) else {}
        routes.append({
            "time": int(r.get("time") or default_route_time),
            "start_obj": so,
            "end_obj": int(rl[-1]) if rl else 0,
            "start": {"x": int(f.get("x") or 0), "y": int(f.get("y") or 0)},
            "points": len(rl),
        })

    # ------------------------------------------------------------ error codes
    err_txt = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="ignore")
    error_codes = {}
    for m in re.finditer(r"(err_truck_escort_[a-z0-9_]+)\s*=\s*(\d+)", err_txt):
        name, val = m.group(1), int(m.group(2))
        error_codes[name.replace("err_truck_escort_", "")] = val

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2426001/2426002] + truck_escort_* + drop_conf + world_map_fixed_obj + errcode (decompiled game_config_default_*)",
            "activity_type": 2426,
            "estimated": ["schedule", "group_selection", "random_reward_slots",
                          "plunder_share", "npc_pool", "power", "assist_simulation"],
            "note": "Schedule has no client calendar anchor; single-kingdom server runs 2426001 on an estimated weekly cycle (anchor server day 3, 7-day cycle, 4 active days from prefab durations). 2426002 is the multi-server / alliance-duel variant (alliance_duel_id 2425001): config tables are included, not scheduled on this single-kingdom server.",
        },
        "activities": activities,
        "system": system,
        "config": cfg_map,
        "qualities": qualities,
        "quality_random": qrand,
        "max_ssr_refresh_count": max_ssr or 6,
        "diamond_cost": diamond_cost,
        "basis_rewards": basis,
        "random_rewards": random_rewards,
        "drops": drops,
        "assist_rewards": assist,
        "groups": groups,
        "defeat": defeat,
        "routes": routes,
        "schedule": {
            "estimated": True,
            "activity_id": 2426001,
            "cycle_days": 7,
            "anchor_day": 3,
            "active_days": 4,
            "note": "UTC server-day weekly cycle: active on server days (anchor_day-1 .. +3) -> 4 consecutive server days; stages from activity_prefab[2426001].duration [86400, 86400, 100800, 72000] = preview day 1, trade days 2-3 (last trade day is 28h, departures stop out_end_time=4h before its end), end stage 20h closing at day boundary.",
        },
        "rules": {
            "unlock_furnace": 12,
            "open_furnace": 6,
            "unlock_condition": [1, 12],
            "open_condition": [1, 6],
            "random_reward_group": {"2426001": 1, "2426002": 2},
            "max_plunder_records": 50,
            "max_predator_win_records": 6,
            "max_predator_failed_records": 6,
            "predator_detail_expiration_seconds": 5,
            "reward_type": {"TRUCK_REWARD": 1, "PLUNDER_REWARD": 2},
        },
        "error_codes": error_codes,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print("activities", list(activities), "routes", len(routes),
          "basis", {k: list(v) for k, v in basis.items()},
          "random", {k: {g: {q: len(v) for q, v in qm.items()} for g, qm in gm.items()} for k, gm in random_rewards.items()},
          "drops", len(drops), "groups", {k: len(v) for k, v in groups.items()},
          "errors", len(error_codes), "max_ssr", max_ssr)


def pairs_flat3(v) -> list:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 2, 3):
            out.append([v[i], v[i + 1], v[i + 2]])
    return out


if __name__ == "__main__":
    main()
