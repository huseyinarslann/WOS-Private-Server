"""Generate tools/refine_science_config.json from the v1.35.46 client configs.

Covers BOTH crystal-science trees that share the client's single
QueueDefine.QueueType.FirecrystalScience (8) research queue:

  * spar   = FirecrystalScience (module 37, T11 soldiers)
      game_config_default_firecrystal_technology_config  (30 techs)
      game_config_default_firecrystal_technology_conf    (264 level rows)
      game_config_default_firecrystal_technology_tree    (30 rows, 3 categories)
      systemconfig.spar_science.stop_research_return = 50
      systemconfig.spar_science.fire_science_open_day = [11, 225]  (day 225)
      unlock_module_config module 37 raw_condition [1, 35, 11, 225] (Furnace 35)
  * refine = RefineScience (module 45, T12 soldiers)
      game_config_default_refine_technology_config       (69 techs)
      game_config_default_refine_technology_conf         (1662 level rows)
      game_config_default_refine_technology_tree         (54 rows, 3 categories)
      game_config_default_refine_technology_system[1]:
        stop_refine_research_return = 50
        refine_science_open_day = [11, 701, 1, 35]  (day 701 + Furnace 35)

Level row ids are tid*100 + level (e.g. 1000101 = tech 10001 lv 1) and match
the client's RefineScienceCtrl:GetTechnologyIdAndLv(tid_lev) / config keys.
cost_item is a flat {id, amount} pair list:
  * 102 meat / 103 wood / 104 coal / 105 iron (ResDefine resources)
  * 106 steel component (ResDefine.COMPONET, stored in resources on this server)
  * 100082 Firecrystal_Refine, 100083 Firecrystal_Particle (backpack items)
precondition triples (type, id, level):
  * 5  -> building (337 = WarCollege) level
  * 14 -> technology level; for refine rows the client resolves the id in
          refine first and falls back to firecrystal (spar) techs
          (RefineScienceHelper.IsConditionSatisfy -> FirecrystalScienceHelper)

Diamond / speed-up rules (client code):
  * ResHelper.GetCostDiamondByTime: ceil(seconds * time_convert_price)
    (systemconfig.time_convert_price = 0.2222222222222222)
  * RefineScienceHelper.GetResearchNeedDiamond(tech, false):
      time + missing non-steel items priced by ResHelper.GetCostDiamondByRes
      (Resource_Convert_Price * resource_convert_factor=0.0005)
      + missing item 500007 * 15 diamonds
  * speed-up items: CommonItemAccelerateHelper maps FirecrystalScientific to
    Scientific -> item_use[5].items (200401..200406); Common items
    item_use[6].items (200101..200106); each item gives result_condition[1]
    seconds.

Run:  python -X utf8 tools/gen_refine_science_config.py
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
CHUNKS = ROOT / "research" / "luachunks"

CONFIGS = (
    "game_config_default_firecrystal_technology_config",
    "game_config_default_firecrystal_technology_conf",
    "game_config_default_firecrystal_technology_tree",
    "game_config_default_refine_technology_config",
    "game_config_default_refine_technology_conf",
    "game_config_default_refine_technology_tree",
    "game_config_default_refine_technology_system",
    "game_config_default_item_config",
    "game_config_default_item_use",
    "game_config_default_systemconfig",
)


def _ensure_lua(name: str) -> None:
    dst = TMP / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = CHUNKS / (name + ".ljbc")
    if not src.exists():
        raise SystemExit("missing client chunk %s" % src)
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


def triples(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 2, 3):
            try:
                out.append([int(v[i]), int(v[i + 1]), int(v[i + 2])])
            except (TypeError, ValueError):
                pass
    return out


def _systemconfig_table(key: str) -> dict:
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^\t%s = \{" % re.escape(key), text)
    if not m:
        raise KeyError(key)
    ob = text.find("{", m.start())
    end = G._balanced(text, ob)
    return G._parse_table_value(text[ob + 1:end], {})


def _systemconfig_numeric_table(key: str) -> dict:
    """Parse ``[102.0] = 1`` style tables (float literal keys are not handled
    by the generic table parser, so read them directly)."""
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^\t%s = \{" % re.escape(key), text)
    if not m:
        raise KeyError(key)
    ob = text.find("{", m.start())
    end = G._balanced(text, ob)
    body = text[ob + 1:end]
    out = {}
    for km in re.finditer(r"\[(\d+)(?:\.0)?\]\s*=\s*([0-9]+(?:\.[0-9]+)?)", body):
        out[str(int(km.group(1)))] = float(km.group(2))
    if not out:
        raise SystemExit("numeric table %s parsed empty" % key)
    return out


def _systemconfig_scalar(key: str):
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^\t%s = ([^\n,]+)," % re.escape(key), text)
    if not m:
        raise KeyError(key)
    raw = m.group(1).strip()
    try:
        return int(raw)
    except ValueError:
        return float(raw)


def _build_tree(slot2: list) -> list[dict]:
    out = []
    for row in slot2 or []:
        if not isinstance(row, dict):
            continue
        out.append({
            "rank": int(row.get("rank") or 0),
            "category": int(row.get("category") or 0),
            "technology_id": [int(x) for x in (row.get("technology_id") or [])],
            "line_num": [int(x) for x in (row.get("line_num") or [])],
        })
    return out


def _build_tree_section(prefix: str) -> dict:
    tech_ref = G.parse_lua_data("game_config_default_%s_technology_config" % prefix)
    conf_ref = G.parse_lua_data("game_config_default_%s_technology_conf" % prefix)
    tree_ref = G.parse_lua_data("game_config_default_%s_technology_tree" % prefix)
    raw_tech = tech_ref.get("slot2") or {}
    raw_conf = conf_ref.get("slot2") or {}
    raw_tree = tree_ref.get("slot2") or []
    tech = {}
    for tid, t in raw_tech.items():
        if not isinstance(t, dict):
            continue
        tech[str(int(tid))] = {
            "name": str(t.get("name") or ""),
            "list_name": str(t.get("list_name") or ""),
            "desc": str(t.get("desc") or ""),
            "add_desc": str(t.get("add_desc") or ""),
            "icon": str(t.get("icon") or ""),
            "type": int(t.get("technology_type") or 0),
            "if_weapon": int(t.get("if_weapon") or 0),
            "add_type": int(t.get("add_type") or 0),
            "add_values": [int(x) for x in (t.get("add_type_vaule") or [])],
            "limit_lv": int(t.get("limit_lv") or 0),
            "is_show_list_name": int(t.get("is_show_list_name") or 0),
        }
    levels = {}
    for key, row in raw_conf.items():
        if not isinstance(row, dict):
            continue
        tid_lev = int(key)
        cost = {}
        for iid, amt in pairs(row.get("cost_item")):
            cost[str(iid)] = cost.get(str(iid), 0) + int(amt)
        levels[str(tid_lev)] = {
            "id": tid_lev,
            "tid": int(row.get("technology_id") or 0),
            "lev": int(row.get("technology_level") or 0),
            "cost_time": int(row.get("cost_time") or 0),
            "cost": cost,
            "preconditions": triples(row.get("precondition")),
            "value": [int(x) for x in (row.get("value") or [])],
            "add_combat": int(row.get("add_combat") or 0),
        }
    # integrity: tid_lev == tid*100 + lev, tech limits and rows agree
    for tl, row in levels.items():
        if int(tl) != int(row["tid"]) * 100 + int(row["lev"]):
            raise SystemExit("tid_lev mismatch %s" % tl)
        if str(row["tid"]) not in tech:
            raise SystemExit("level %s references unknown tech %s" % (tl, row["tid"]))
    for tid, t in tech.items():
        rows = [r for r in levels.values() if int(r["tid"]) == int(tid)]
        lvs = sorted(int(r["lev"]) for r in rows)
        if lvs != list(range(1, int(t["limit_lv"]) + 1)):
            raise SystemExit("tech %s levels %r != 1..limit_lv %d" % (tid, lvs, t["limit_lv"]))
    return {"tech": tech, "levels": levels, "tree": _build_tree(raw_tree)}


def _speedup_items(item_cfg: dict, item_use: dict) -> dict:
    out = {}
    # ItemUseType.GET_SCIENCE_SPEED = 5, GET_COMMON_SPEED = 6
    for use_type in (5, 6):
        row = item_use.get(use_type) or {}
        items = {}
        for iid in row.get("items") or []:
            ic = item_cfg.get(int(iid)) or item_cfg.get(str(int(iid)))
            if not isinstance(ic, dict):
                continue
            rc = ic.get("result_condition") or []
            secs = int(rc[0]) if rc else 0
            if secs > 0:
                items[str(int(iid))] = secs
        out[str(use_type)] = items
    return out


def main():
    for n in CONFIGS:
        _ensure_lua(n)

    refine_sys = G.parse_lua_data("game_config_default_refine_technology_system")
    rbase = (refine_sys.get("slot0") or [{}])[0]
    refine_open = [int(x) for x in (rbase.get("refine_science_open_day") or [])]
    refine_stop = int(rbase.get("stop_refine_research_return") or 0)
    spar_sys = _systemconfig_table("spar_science")
    spar_open_raw = [int(x) for x in (spar_sys.get("fire_science_open_day") or [])]
    spar_stop = int(spar_sys.get("stop_research_return") or 0)
    if refine_open != [11, 701, 1, 35]:
        raise SystemExit("unexpected refine_science_open_day %r" % (refine_open,))
    if spar_open_raw != [11, 225]:
        raise SystemExit("unexpected fire_science_open_day %r" % (spar_open_raw,))
    if refine_stop != 50 or spar_stop != 50:
        raise SystemExit("unexpected stop return %r / %r" % (refine_stop, spar_stop))

    item_cfg_raw = G.parse_lua_data("game_config_default_item_config").get("slot2") or {}
    item_cfg = {}
    for k, v in item_cfg_raw.items():
        try:
            item_cfg[int(k)] = v
        except (TypeError, ValueError):
            pass
    item_use_raw = G.parse_lua_data("game_config_default_item_use").get("slot1") or {}
    item_use = {}
    for k, v in item_use_raw.items():
        try:
            item_use[int(k)] = v
        except (TypeError, ValueError):
            pass

    spar = _build_tree_section("firecrystal")
    refine = _build_tree_section("refine")
    # unlock_module_config module 37 = Furnace 35 + day 225; module 45 = day 701 + F35
    spar["open"] = {"furnace": 35, "day": spar_open_raw[1]}
    spar["stop_return"] = spar_stop
    spar["name"] = "FirecrystalScience"
    refine["open"] = {"furnace": refine_open[3], "day": refine_open[1]}
    refine["stop_return"] = refine_stop
    refine["name"] = "RefineScience"

    rules = {
        "time_convert_price": float(_systemconfig_scalar("time_convert_price")),
        "resource_convert_factor": float(_systemconfig_scalar("resource_convert_factor")),
        "resource_convert_price": _systemconfig_numeric_table("resource_convert_price"),
        "steel_group": [106, 100082, 100083],
        "steel_item_diamond": 15,
        "diamond_id": 101,
        "speedup_items": _speedup_items(item_cfg, item_use),
        "speedup_use_types": [5, 6],
        "resource_ids": [102, 103, 104, 105, 106],
    }
    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client Lua configs",
            "generator": "tools/gen_refine_science_config.py",
            "shared_queue": "QueueDefine.QueueType.FirecrystalScience = 8",
            "diamond_special_item": {"id": 500007, "diamonds_each": 15},
        },
        "rules": rules,
        "spar": spar,
        "refine": refine,
    }
    dst = ROOT / "tools" / "refine_science_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    for kind in ("spar", "refine"):
        sec = out[kind]
        n_cost_time = sum(1 for r in sec["levels"].values() if int(r["cost_time"]) > 0)
        print("  %-6s techs=%d levels=%d (timed=%d) tree=%d open=%r stop=%d%%"
              % (kind, len(sec["tech"]), len(sec["levels"]), n_cost_time,
                 len(sec["tree"]), sec["open"], sec["stop_return"]))
    print("  rules: time_price=%r res_factor=%r res_price=%r speedup=%r"
          % (rules["time_convert_price"], rules["resource_convert_factor"],
             rules["resource_convert_price"], rules["speedup_items"]))


if __name__ == "__main__":
    main()
