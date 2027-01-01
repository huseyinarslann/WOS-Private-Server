"""Generate tools/battle_config.json from the client v1.35.46 battle engine data.

Sources (decompiled Lua chunks in %TEMP%/opencode/lua_tmp, see
research/luachunks game_module_scene_battle_logic_*):
  * battle_unit / battle_skill / battle_judge / battle_buff_instance
    battle_buff_type / battle_buff_define / battle_skill_group /
    battle_team_info / battle_team_formation / battle_summon
  * game_config_default_hero_config, hero_level, hero_star (hero + soldier
    base attributes / attack speed / move speed / range / skill ids)

The JSON stores the static defaults separately from each row's overrides
(`defaults` + `rows`) to keep the file compact; runtime merges defaults.
Run:  python -X utf8 tools/gen_battle_config.py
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
OUT = ROOT / "tools" / "battle_config.json"


def _slot_refs(text: str) -> dict:
    refs = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        nm = m.group(1)
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            try:
                refs[nm] = G._parse_table_value(text[pos + 1:end], refs)
            except Exception:
                pass
    return refs


def _find_rows_literal(text: str, refs: dict):
    # rows table passed to pairs({...}) (ConfigMeta generated tables)
    best = None
    for m in re.finditer(r"pairs\(\{", text):
        start = m.end() - 1
        try:
            end = G._balanced(text, start)
            tbl = G._parse_table_value(text[start + 1:end], refs)
        except Exception:
            continue
        if isinstance(tbl, dict) and (best is None or len(tbl) > len(best[0])):
            best = (tbl, m.start())
    if best and len(best[0]) > 3:
        return best[0]
    return None


def _find_return_literal(text: str, refs: dict):
    for m in re.finditer(r"(?m)^return\s*\{", text):
        start = text.find("{", m.start())
        try:
            end = G._balanced(text, start)
            return G._parse_table_value(text[start + 1:end], refs)
        except Exception:
            continue
    return None


def _dict_rows(tbl) -> dict:
    out = {}
    if isinstance(tbl, dict):
        for k, v in tbl.items():
            if str(k).isdigit():
                out[int(k)] = v if isinstance(v, dict) else (
                    {} if isinstance(v, list) and not v else v)
        anon = tbl.get("_list")
        if isinstance(anon, list):
            for i, v in enumerate(anon, 1):
                if i not in out:
                    out[i] = v if isinstance(v, dict) else {}
    elif isinstance(tbl, list):
        for i, v in enumerate(tbl, 1):
            if isinstance(v, dict):
                out[i] = v
    return out


def load_static(name: str, *, default_merge: bool = True, direct_return: bool = False):
    p = TMP / (name + ".lua")
    if not p.exists():
        p = TMP / ("game_module_scene_battle_logic_config_" + name + ".lua")
    text = p.read_text("utf-8", errors="replace")
    refs = _slot_refs(text)
    base = refs.get("slot0") if isinstance(refs.get("slot0"), dict) else {}
    if direct_return:
        rows_raw = _find_return_literal(text, refs)
        if rows_raw is None:
            raise SystemExit("no return table in %s" % name)
        rows = _dict_rows(rows_raw)
        return base, rows, rows_raw
    rows_raw = _find_rows_literal(text, refs)
    if rows_raw is None:
        raise SystemExit("no rows table in %s" % name)
    rows = _dict_rows(rows_raw)
    if default_merge and base:
        for k, v in list(rows.items()):
            if not isinstance(v, dict):
                rows[k] = {}
            merged = copy.deepcopy(base)
            merged.update(copy.deepcopy(v))
            rows[k] = merged
    return base, rows, rows_raw


def _norm(v):
    if isinstance(v, dict):
        return {str(k): _norm(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return v


def slim(defaults: dict, rows: dict) -> dict:
    """Store only non-default fields per row (rows merged at runtime)."""
    base = _norm(defaults) if isinstance(defaults, dict) else {}
    out = {}
    for k, v in rows.items():
        diffs = {}
        if isinstance(v, dict):
            for fk, fv in v.items():
                if fk in base and _norm(fv) == base[fk]:
                    continue
                diffs[fk] = fv
        out[str(k)] = diffs
    return {"defaults": base, "rows": out}


def hero_tables():
    hc = G.parse_lua_data("game_config_default_hero_config")["slot2"]
    hl = G.parse_lua_data("game_config_default_hero_level")["slot1"]
    hs_raw = G.parse_lua_data("game_config_default_hero_star")["slot1"]
    stars = [hs_raw.get(0) or {}]
    stars.extend([x for x in (hs_raw.get("_list") or []) if isinstance(x, dict)])
    level_keys = [
        "power", "troop_num", "pve_troop_num",
        *_prefixed("atk_", ("shields", "bikers", "snipers")),
        *_prefixed("def_", ("shields", "bikers", "snipers")),
        *_prefixed("hp_", ("shields", "bikers", "snipers")),
        *_prefixed("pve_troop_atk_", ("shields", "bikers", "snipers")),
        *_prefixed("pve_troop_def_", ("shields", "bikers", "snipers")),
        *_prefixed("pve_troop_hp_", ("shields", "bikers", "snipers")),
    ]
    levels = []
    for row in hl:
        if isinstance(row, dict):
            # hero_level ConfigMeta.BuildMeta default: pve_troop_num = 10 (rows 70+ omit it)
            d = {k: int(row.get(k) or 0) for k in level_keys}
            if row.get("pve_troop_num") is None:
                d["pve_troop_num"] = 10
            levels.append(d)
    star_keys = level_keys
    stars_slim = []
    for row in stars:
        if isinstance(row, dict):
            stars_slim.append({k: int(row.get(k) or 0) for k in star_keys})
    heroes = {}
    hfields = [
        "leader_type", "quality", "attack_speed", "speed", "attack_range",
        "pve_troop_attack_speed", "pve_troop_speed", "pve_troop_attack_range",
        "battle_soldier_id",
        "uplv_atk_ratio", "uplv_def_ratio", "uplv_hp_ratio",
        "uplv_soldier_atk_ratio", "uplv_soldier_def_ratio", "uplv_soldier_hp_ratio",
        "uplv_power_ratio", "star_power_ratio", "star_atk_ratio", "star_def_ratio",
        "star_hp_ratio", "star_soldier_atk_ratio", "star_soldier_def_ratio",
        "star_soldier_hp_ratio", "skill_normal", "skill_01", "skill_02",
        "skill_03", "skill_04", "skill_05", "skill_06",
    ]
    for hid, row in hc.items():
        if not str(hid).isdigit() or not isinstance(row, dict):
            continue
        d = {}
        for f in hfields:
            v = row.get(f)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                d[f] = int(v)
            elif isinstance(v, str) and v:
                d[f] = v
        d["skills"] = [int(row.get("skill_normal") or 0)] + [
            int(row.get(f) or 0) for f in
            ("skill_01", "skill_02", "skill_03", "skill_04", "skill_05", "skill_06")
            if int(row.get(f) or 0) > 0]
        heroes[str(int(hid))] = d
    return heroes, levels, stars_slim


def _prefixed(prefix: str, suffixes) -> list[str]:
    return [prefix + s for s in suffixes]


def main():
    unit_base, unit_rows, _ = load_static("battle_unit")
    skill_base, skill_rows, _ = load_static("battle_skill")
    judge_base, judge_rows, _ = load_static("battle_judge")
    bi_base, bi_rows, _ = load_static("battle_buff_instance")
    bd_base, bd_rows, _ = load_static("battle_buff_define")
    bt_base, bt_rows, _ = load_static("battle_buff_type")
    sg_base, sg_rows, sg_raw = load_static("battle_skill_group", default_merge=False,
                                           direct_return=True)
    ti_base, ti_rows, ti_raw = load_static("battle_team_info", default_merge=False,
                                           direct_return=True)
    tf_base, tf_rows, tf_raw = load_static("battle_team_formation", default_merge=False,
                                           direct_return=True)
    sm_base, sm_rows, _ = load_static("battle_summon")
    bl_base, bl_rows, _ = load_static("battle_bullet")
    heroes, levels, stars = hero_tables()
    # battle_logic_feature: logicId -> paramCount
    lf_text = (TMP / "game_module_scene_battle_logic_config_battle_logic_feature.lua").read_text("utf-8", errors="replace")
    logic_features = {}
    for m in re.finditer(r"\[(\d+)\] = \{([^{}]*)\}", lf_text):
        lid = int(m.group(1))
        pc = re.search(r"paramCount\s*=\s*(\d+)", m.group(2))
        logic_features[str(lid)] = int(pc.group(1)) if pc else 0
    # battle_team_formation actionRange (milimetre / fixed-point pair)
    action_range = []
    tf_all = None
    if isinstance(tf_raw, dict):
        ar = tf_raw.get("actionRange")
        if isinstance(ar, list):
            action_range = [x for x in ar if isinstance(x, (int, float))]

    # normalize empty lists for list-like fields
    def clean_rows(rows):
        out = {}
        for k, r in rows.items():
            if not isinstance(r, dict):
                continue
            d = {}
            for fk, fv in r.items():
                if fv is None:
                    continue
                d[fk] = fv
            out[k] = d
        return out

    unit_slim = slim(unit_base, clean_rows(unit_rows))
    skill_slim = slim(skill_base, clean_rows(skill_rows))
    judge_slim = slim(judge_base, clean_rows(judge_rows))
    bi_slim = slim(bi_base, clean_rows(bi_rows))
    bd_slim = slim(bd_base, clean_rows(bd_rows))
    # battle_buff_type: keyed by buff type id -> logic feature lists (no row default merge)
    bt_clean = {}
    bt_default = _norm(bt_base) if isinstance(bt_base, dict) else {}
    for k, v in bt_rows.items():
        if isinstance(v, dict):
            bt_clean[str(k)] = v
        elif isinstance(v, list):
            bt_clean[str(k)] = copy.deepcopy(bt_base) if isinstance(bt_base, dict) else {}
    # rows absent from the pairs table inherit the metatable defaults
    for tid in range(1, 121):
        bt_clean.setdefault(str(tid), copy.deepcopy(bt_default))
    sm_slim = slim(sm_base, clean_rows(sm_rows))
    bl_slim = slim(bl_base, clean_rows(bl_rows))

    # skill_group direct map (id -> {skills:[...]})
    sg = {}
    for k, v in (sg_raw.items() if isinstance(sg_raw, dict) else []):
        if str(k).isdigit() and isinstance(v, dict):
            sg[str(int(k))] = {"skills": [int(x) for x in (v.get("skills") or [])]}
    # team_info list index 1..
    ti = []
    if isinstance(ti_raw, dict):
        for i in range(1, 16):
            if isinstance(ti_raw.get(i), dict):
                ti.append(ti_raw[i])
    elif isinstance(ti_raw, list):
        ti = [x for x in ti_raw if isinstance(x, dict)]
    # team formation: team index 1..11 -> [total][pos] -> [x, z].
    # The client table entry is { group = {...}, <anon positions...> }; the
    # generic Lua literal parser stores anonymous entries under "_list".
    tf = {}
    entries = None
    if isinstance(tf_raw, dict) and isinstance(tf_raw.get("_list"), list):
        entries = tf_raw["_list"]
    elif isinstance(tf_raw, list):
        entries = tf_raw
    if entries:
        for i, e in enumerate(entries, 1):
            if isinstance(e, dict) and isinstance(e.get("_list"), list):
                tf[str(i)] = e["_list"]
            elif isinstance(e, list):
                tf[str(i)] = e

    out = {
        "meta": {
            "source": "client v1.35.46 battle logic configs + hero_config/hero_level/hero_star",
            "frame_delta_ms": 200,
            "unit": {"defaults": unit_slim["defaults"], "rows": unit_slim["rows"]},
            "skill": {"defaults": skill_slim["defaults"], "rows": skill_slim["rows"]},
            "judge": {"defaults": judge_slim["defaults"], "rows": judge_slim["rows"]},
            "buff_instance": {"defaults": bi_slim["defaults"], "rows": bi_slim["rows"]},
            "buff_define": {"defaults": bd_slim["defaults"], "rows": bd_slim["rows"]},
            "buff_type": {"defaults": bt_default, "rows": bt_clean},
            "summon": {"defaults": sm_slim["defaults"], "rows": sm_slim["rows"]},
            "bullet": {"defaults": bl_slim["defaults"], "rows": bl_slim["rows"]},
            "logic_feature": logic_features,
            "skill_group": sg,
            "team_info": ti,
            "team_formation": tf,
            "action_range": action_range,
        },
        "heroes": heroes,
        "hero_levels": levels,
        "hero_stars": stars,
        "counts": {
            "units": len(unit_slim["rows"]), "skills": len(skill_slim["rows"]),
            "judges": len(judge_slim["rows"]), "buff_instances": len(bi_slim["rows"]),
            "buff_defines": len(bd_slim["rows"]), "buff_types": len(bt_clean),
            "skill_groups": len(sg), "team_formations": len(tf),
            "bullets": len(bl_slim["rows"]), "logic_features": len(logic_features),
            "action_range": len(action_range),
            "heroes": len(heroes), "hero_levels": len(levels), "hero_stars": len(stars),
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("battle_config.json:", OUT.stat().st_size, "bytes", out["counts"])


if __name__ == "__main__":
    main()
