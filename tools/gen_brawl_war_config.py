"""Generate tools/brawl_war_config.json from client v1.35.46 Lua configs.

Brawl War / Wild Brawl (activity 2438001, activity_type 2438).

Sources (decompiled into lua_tmp; chunks under research/luachunks):
  * game_config_default_activity_prefab[2438001]: activity_type 2438,
    duration [172800, 86400] = 2 days Fight + 1 day Show.
  * brawl_war_config[1]: battle_num 10, level 25 (Furnace), people_num 10,
    battle_time 600, prepare_time 30, ready_time 30, burn_time 1800,
    burn_time_max 172800, burn_speed 533, fix_time 600, fix_value 240,
    outfire_cost 100, building_control 10, recover_def_rate 1,
    default_defense 0, move_times 1, move_recovery_time 30,
    resource_refresh_time 60, resource_refresh_interval 60,
    resource_refresh_num 10, airdrop_refresh_time 120,
    airdrop_interval_time 120, airdrop_refresh_num 12,
    march_speed_extra_percent 4, march_pick_speed_extra_percent 8,
    hospital_speed 10000, car_travel_time 12, advance_travel_time 1,
    match_open_time [2,4,9,11,14,16,19,21], match_open_time_ru
    [7,9,12,14,20,22], unready_limit [2,60,30,300], march_counter_limit
    [25,1], item_mail 220002, attack_building_mail 210063,
    resource_mail 220001, bomb_use_mail 210073, task_mail 10329.
  * brawl_war_fixed_obj (4 buildings: 601 centre first_control_score 7000 /
    control_score 35; 602/603/604 first 2000 / control 10; positions
    (37,37),(43,18),(18,43),(53,53)), brawl_war_obj (footprint widths).
  * brawl_war_area (80x80 grid), brawl_war_resource (res_count 150,
    speed 5), brawl_war_resource_refresh (3 zones + drop_conditions),
    brawl_war_refresh_line (3 supply truck lines), brawl_war_point_resource
    (type 4 collect 1/unit, type 5 airdrop 200/use), brawl_war_condition,
    brawl_war_hero_generation (server day -> hero gen), brawl_war_teach,
    brawl_war_terrain_client.
  * brawl_war_airdrop_item (4 items: 1 FireworkBullet free 1/recover 120s,
    effect 30000; 2 FrozenBullet cool 20, effect 10s; 3 FirstAidKit free 1,
    effect [30,500000]; 4 SmokeBomb effect 20s).
  * brawl_war_task (14 rows; 10 visible missions: 1500000..1500005 close 0
    participation 1..6 matches, 1500006..1500009 close 1 legacy 7..10;
    1500021..1500023 use 5/10/15 airdrop items; 1500031 reach 25000 season
    points) and brawl_war_achievement (28 rows, 3 chains: 253/3 10k..10M,
    242 20..800, 253/1 100k..10M).
  * soldiers basics (training_time/treatment_time) for brawl hospital heal
    time (explicit treatment_time when present, else training_time/2 est.).
  * speedup items (use_type 3..7, 30 real items) for march/hospital speedups.
  * brawl_war store 2401 catalog from tools/shop_catalog.json (cost currency
    620288 Brawl Coin / Pioneer Badge) when present.
  * error codes err_brawl_war_* + related errors from game_proto_errcode.

Run:  python -X utf8 tools/gen_brawl_war_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
import speedup_items as SI  # noqa: E402

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "brawl_war_config.json"

BRAWL_CONFIGS = (
    "brawl_war_config", "brawl_war_area", "brawl_war_obj",
    "brawl_war_resource", "brawl_war_resource_refresh",
    "brawl_war_point_resource", "brawl_war_condition",
    "brawl_war_fixed_obj", "brawl_war_refresh_line",
    "brawl_war_hero_generation", "brawl_war_teach",
    "brawl_war_terrain_client", "brawl_war_airdrop_item",
)
PLAIN_CONFIGS = (
    "game_config_default_activity_prefab",
    "game_config_default_soldiers",
    "game_config_default_brawl_war_task",
    "game_config_default_brawl_war_achievement",
) + tuple("game_config_default_" + n for n in BRAWL_CONFIGS)


def _ensure_lua(name: str) -> None:
    dst = TMP / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    TMP.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))


def _first_slot(d: dict):
    for k in sorted(d.keys()):
        if k.startswith("slot"):
            return k
    return None


def _parse_bm(name: str) -> tuple[str | None, object]:
    """parse_lua_data applies BuildMeta only to slot2; apply it to whichever
    slot the config's ConfigMeta.BuildMeta(...) targets (slot0/slot1 too)."""
    d = G.parse_lua_data(name, apply_buildmeta=True)
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
    m = re.search(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text)
    sk = _first_slot(d)
    if m:
        sk = m.group(1)
        bpos = m.end()
        defaults = {}
        if text[bpos:bpos + 1] == "{":
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], {})
        entries = G._slot_values(d.get(sk))
        for e in entries:
            for dk, dv in defaults.items():
                if dk not in e or e[dk] is None:
                    e[dk] = __import__("copy").deepcopy(dv)
    return sk, d.get(sk) if sk else d


def _errors() -> dict:
    _ensure_lua("game_proto_errcode")
    txt = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="ignore")
    out = {}
    for m in re.finditer(r"(err_[\w]*brawl[\w]*)\s*=\s*(\d+)", txt):
        out.setdefault(m.group(1), []).append(int(m.group(2)))
    flat = {}
    for name, vals in sorted(out.items(), key=lambda kv: min(kv[1])):
        flat[name] = min(vals)
    for extra in ("err_wall_fix_defense_on_cd", "err_world_brawl_war_lock",
                  "err_world_brawl_war_match_lock", "err_delete_role_in_brawl_war"):
        m = re.search(re.escape(extra) + r"\s*=\s*(\d+)", txt)
        if m:
            flat[extra] = int(m.group(1))
    return flat


def _soldiers() -> dict:
    d = G.parse_lua_data("game_config_default_soldiers", apply_buildmeta=False)
    rows = None
    for k, v in d.items():
        if k.startswith("slot") and isinstance(v, dict) and len(v) > 20:
            rows = v
            break
    out = {}
    if isinstance(rows, dict):
        for k, r in rows.items():
            if not isinstance(r, dict):
                continue
            sid = int(k)
            if sid <= 0:
                continue
            tt = int(r.get("training_time") or 0)
            tr = r.get("treatment_time")
            if tr is not None:
                out[str(sid)] = {"training_time": tt, "treatment_time": int(tr),
                                 "treatment_estimated": False}
            else:
                out[str(sid)] = {"training_time": tt,
                                 "treatment_time": max(1, (tt + 1) // 2),
                                 "treatment_estimated": True}
    return out


def _shop() -> list:
    p = Path(__file__).resolve().parent / "shop_catalog.json"
    if not p.exists():
        return []
    try:
        cat = json.loads(p.read_text("utf-8"))
        return list((cat.get("stores") or {}).get("2401") or [])
    except Exception:  # noqa: BLE001
        return []


def main() -> None:
    for n in PLAIN_CONFIGS:
        _ensure_lua(n)
    act = G.parse_lua_data("game_config_default_activity_prefab",
                           apply_buildmeta=False)
    act_row = None
    for k, v in act.items():
        if isinstance(v, dict):
            act_row = v.get("2438001") or v.get(2438001)
            if isinstance(act_row, dict):
                break
    assert isinstance(act_row, dict), "activity_prefab 2438001 missing"

    conf: dict = {}
    for n in BRAWL_CONFIGS:
        _sk, val = _parse_bm("game_config_default_" + n)
        conf[n] = val
    cfg = conf["brawl_war_config"]
    if isinstance(cfg, list):
        cfg = cfg[0]
    conf["brawl_war_config"] = cfg

    fixed = []
    raw_fixed = conf["brawl_war_fixed_obj"]
    if isinstance(raw_fixed, dict):
        rows = [v for k, v in raw_fixed.items() if k != "_list" and isinstance(v, dict)]
        rows += [v for v in (raw_fixed.get("_list") or []) if isinstance(v, dict)]
        raw_fixed = rows
    for i, row in enumerate(raw_fixed or [], 1):
        r = dict(row)
        r["id"] = i
        fixed.append(r)
    conf["brawl_war_fixed_obj"] = fixed

    # hero_generation: index-1 row lands in _list, other server-day keys are
    # numeric strings -> normalise to {"1": {"hero_generation": 1}, "50": ...}
    hg_raw = conf["brawl_war_hero_generation"] or {}
    hg = {}
    for i, row in enumerate(hg_raw.get("_list") or [] if isinstance(hg_raw, dict) else [], 1):
        if isinstance(row, dict):
            hg[str(i)] = row
    if isinstance(hg_raw, dict):
        for k, v in hg_raw.items():
            if k == "_list" or not isinstance(v, dict):
                continue
            hg[str(int(k))] = v
    conf["brawl_war_hero_generation"] = hg

    # obj / condition maps: drop parser helper keys, keep numeric ids
    for k in ("brawl_war_obj", "brawl_war_condition"):
        v = conf.get(k)
        if isinstance(v, dict):
            conf[k] = {str(kk): vv for kk, vv in v.items()
                       if kk != "_list" and isinstance(vv, dict)}

    # rows are dicts keyed by task id (skip ConfigMeta dup placeholders)
    tmap, amap = {}, {}
    td = G.parse_lua_data("game_config_default_brawl_war_task")
    tsrc = td.get("slot2") or {}
    for k, r in tsrc.items():
        if str(k).startswith("dup") or not isinstance(r, dict):
            continue
        tmap[str(int(k))] = r
    ad = G.parse_lua_data("game_config_default_brawl_war_achievement")
    asrc = ad.get("slot2") or {}
    for k, r in asrc.items():
        if str(k).startswith("dup") or not isinstance(r, dict):
            continue
        amap[str(int(k))] = r
    assert len(tmap) == 14 and len(amap) == 28, (len(tmap), len(amap))

    out = {
        "activity": act_row,
        "config": cfg,
        "obj": conf["brawl_war_obj"],
        "area": conf["brawl_war_area"],
        "resource": conf["brawl_war_resource"],
        "resource_refresh": conf["brawl_war_resource_refresh"],
        "point_resource": conf["brawl_war_point_resource"],
        "conditions": conf["brawl_war_condition"],
        "fixed_obj": fixed,
        "refresh_line": conf["brawl_war_refresh_line"],
        "hero_generation": conf["brawl_war_hero_generation"],
        "teach": conf["brawl_war_teach"],
        "terrain": conf["brawl_war_terrain_client"],
        "airdrop_item": conf["brawl_war_airdrop_item"],
        "tasks": tmap,
        "achievements": amap,
        "soldiers": _soldiers(),
        "speedup_items": SI.extract(),
        "shop": {"id": 2401, "currency": 620288, "goods": _shop()},
        "errors": _errors(),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes; tasks", len(tmap),
          "achievements", len(amap), "shop", len(out["shop"]["goods"]),
          "errors", len(out["errors"]), "fixed", len(fixed))


if __name__ == "__main__":
    main()
