"""Generate tools/soldier_skill_config.json from client v1.35.46 configs.

Sources (research/luachunks -> TMP lua_tmp via ljd):
  * game_config_default_soldiers / _soldiers_starlv
      soldier basics (type, barrack_id, lv) + star rows keyed by
      soldier_id + starlv (0..10): speciality, senior_speciality,
      fire_crystal_speciality_c, refine_speciality.
  * game_config_default_skill_config_mapping / _skill_statistics
      GetRealSkillId mapping + GetSkillMailDefaultValue null_value.
  * game_config_default_systemconfig_client
      fire_crystal_speciality (FC star skill unlock/show config + barracks).
  * game_config_default_build321/322/323
      barrack star_lv per building level (validated against
      CityHelper.BuldingLv2PyrocrystalStep: lv<=30 -> 0,
      floor((lv-30)/5) otherwise; special_fire_crystal_level override
      supported by CityRead.Build2PyrocrystalStep is kept if present).
  * game_config_default_supremacy_war_skill is generated into
      tools/supremacy_config.json by gen_supremacy_config.py.

Run:  python -X utf8 tools/gen_soldier_skill_config.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = Path(r"C:\Users\swart\AppData\Local\Temp\opencode\lua_tmp")
CHUNKS = ROOT / "research" / "luachunks"
OUT = ROOT / "tools" / "soldier_skill_config.json"

CONFIGS = (
    "game_config_default_soldiers",
    "game_config_default_soldiers_starlv",
    "game_config_default_skill_config_mapping",
    "game_config_default_skill_statistics",
    "game_config_default_systemconfig_client",
    "game_config_default_build321",
    "game_config_default_build322",
    "game_config_default_build323",
)

# CityDefine.BuildingFireCrystalLv / CityDefine.BuildingFireCrystalStep
BUILDING_FIRE_CRYSTAL_LV = 30
BUILDING_FIRE_CRYSTAL_STEP = 5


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


def _parse_slots(name: str) -> tuple[dict, str]:
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        slot = m.group(1)
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        refs[slot] = G._parse_table_value(text[pos + 1:end], refs)
    # ConfigMeta defaults (slot2 maps/lists and slot1 maps such as
    # skill_config_mapping / skill_statistics)
    for slot in ("slot1", "slot2"):
        root = refs.get(slot)
        if not isinstance(root, dict):
            continue
        bm = re.search(r"ConfigMeta\.BuildMeta\(%s,\s*" % slot, text)
        if not bm:
            continue
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        for key, val in list(root.items()):
            if isinstance(val, list) and not val:
                root[key] = {}
                val = root[key]
            if isinstance(val, dict):
                for dk, dv in defaults.items():
                    if dk not in val or val[dk] is None:
                        val[dk] = copy.deepcopy(dv)
    return refs, text


def _parse_return_table(name: str) -> dict:
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    m = re.search(r"return\s*\{", text)
    if not m:
        raise SystemExit("return table not found in %s" % name)
    start = text.find("{", m.start())
    end = G._balanced(text, start)
    return G._parse_table_value(text[start + 1:end], {})


def _pairs(val) -> list[list[int]]:
    out = []
    if isinstance(val, (list, tuple)):
        for i in range(0, len(val) - 1, 2):
            try:
                out.append([int(val[i]), int(val[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def main():
    for n in CONFIGS:
        _ensure_lua(n)

    # --- soldier basics + star rows -------------------------------------
    soldiers_raw = G.parse_lua_data("game_config_default_soldiers").get("slot2") or {}
    soldiers = {}
    for sid_raw, row in soldiers_raw.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(sid_raw)
        except (TypeError, ValueError):
            continue
        soldiers[str(sid)] = {
            "id": sid,
            "soldier_type": int(row.get("soldier_type") or 0),
            "barrack_id": int(row.get("barrack_id") or 0),
            "lv": int(row.get("lv") or 0),
            "barrack_level": int(row.get("barrack_level") or 0),
            "quality": int(row.get("quality") or 0),
            "condition": [int(x) for x in (row.get("condition") or [])],
            "show_condition": [int(x) for x in (row.get("show_condition") or [])],
        }
    assert len(soldiers) == 36, len(soldiers)
    assert soldiers["10100"]["barrack_id"] == 321
    assert soldiers["20100"]["barrack_id"] == 322
    assert soldiers["30100"]["barrack_id"] == 323
    assert soldiers["11200"]["condition"] == [10006, 1]

    starlv_raw = G.parse_lua_data("game_config_default_soldiers_starlv").get("slot2") or {}
    soldier_star: dict[str, dict[str, dict]] = {}
    for key_raw, row in starlv_raw.items():
        if not isinstance(row, dict):
            continue
        try:
            key = int(key_raw)
        except (TypeError, ValueError):
            continue
        star = int(row.get("starlv") or 0)
        sid = key - star
        if str(sid) not in soldiers:
            continue  # monster_ids (1240100 etc) are not trainable soldiers
        base = soldiers[str(sid)]
        assert star == 0 or str(sid + star) == str(key)
        rec = {
            "soldier_id": sid,
            "starlv": star,
            "soldier_type": int(row.get("soldier_type") or base["soldier_type"]),
            "lv": int(row.get("lv") or base["lv"]),
            "power": int(row.get("power") or 0),
            "c_attack": int(row.get("c_attack") or 0),
            "c_defense": int(row.get("c_defense") or 0),
            "c_life": int(row.get("c_life") or 0),
            "c_lethality": int(row.get("c_lethality") or 0),
            "speciality": [int(x) for x in (row.get("speciality") or [])],
            "senior_speciality": [int(x) for x in (row.get("senior_speciality") or [])],
            "fire_crystal_speciality": [int(x) for x in (row.get("fire_crystal_speciality") or [])],
            "fire_crystal_speciality_c": [int(x) for x in (row.get("fire_crystal_speciality_c") or [])],
            "refine_speciality": [int(x) for x in (row.get("refine_speciality") or [])],
        }
        soldier_star.setdefault(str(sid), {})[str(star)] = rec
    assert len(soldier_star) == 36, len(soldier_star)
    for sid in soldiers:
        stars = soldier_star.get(sid) or {}
        assert sorted(int(s) for s in stars) == list(range(11)), (sid, sorted(stars))
    assert soldier_star["11200"]["0"]["speciality"] == [90001, 1]
    assert soldier_star["11200"]["0"]["senior_speciality"] == [90002, 1]
    assert soldier_star["11200"]["0"]["fire_crystal_speciality_c"] == []
    assert soldier_star["11200"]["3"]["fire_crystal_speciality_c"] == [90007, 1]
    assert soldier_star["11200"]["8"]["fire_crystal_speciality_c"] == [90007, 2, 90010, 1]
    assert soldier_star["21200"]["10"]["refine_speciality"] == [11011, 90016, 90017]
    assert soldier_star["31200"]["0"]["refine_speciality"] == [12011, 90018]

    # --- skill_config_mapping + skill_statistics ------------------------
    map_refs, _ = _parse_slots("game_config_default_skill_config_mapping")
    mapping = {}
    for raw_id, row in (map_refs.get("slot1") or {}).items():
        if not isinstance(row, dict):
            continue
        raw = int(raw_id)
        mapping[str(raw)] = int(row.get("mapping_skill_id") or raw)
    assert len(mapping) >= 40
    assert mapping["90011"] == 90007
    assert mapping["90013"] == 90009
    assert mapping["90017"] == 90016
    assert mapping["5001541"] == 500154
    assert mapping["5007061"] == 500706 and mapping["5007062"] == 500706

    stat_refs, _ = _parse_slots("game_config_default_skill_statistics")
    skill_statistics = {}
    for sid_raw, row in (stat_refs.get("slot1") or {}).items():
        if not isinstance(row, dict):
            continue
        sid = int(sid_raw)
        skill_statistics[str(sid)] = {"null_value": int(row.get("null_value", 1))}
    assert len(skill_statistics) == 194, len(skill_statistics)
    for sid in (500304, 500405, 500495, 500606, 500616):
        assert skill_statistics[str(sid)]["null_value"] == 0, sid
    assert skill_statistics["500044"]["null_value"] == 1

    # --- systemconfig_client.fire_crystal_speciality --------------------
    sysclient = _parse_return_table("game_config_default_systemconfig_client")
    fcs_raw = sysclient.get("fire_crystal_speciality") or {}
    fcs = {
        "speciality": {
            str(int(k)): [int(v[0]), str(v[1]), int(v[2]), str(v[3])]
            if isinstance(v, (list, tuple)) and len(v) >= 4 else v
            for k, v in (fcs_raw.get("speciality") or {}).items()
        },
        "build": {
            str(int(k)): [str(x) for x in (v or [])]
            for k, v in (fcs_raw.get("build") or {}).items()
        },
        "unlocked_show": [int(x) for x in (fcs_raw.get("unlocked_show") or [])],
        "show_icon_lv": [int(x) for x in (fcs_raw.get("show_icon_lv") or [])],
    }
    assert sorted(fcs["speciality"]) == ["90007", "90008", "90009", "90010", "90012", "90013"]
    assert sorted(fcs["build"]) == ["321", "322", "323"]
    assert fcs["unlocked_show"] == [3, 8] and fcs["show_icon_lv"] == [0, 5]

    # --- build321/322/323 barrack star_lv + CityHelper formula ----------
    build_fire_crystal = {}
    for bid in (321, 322, 323):
        rows = G.parse_lua_data("game_config_default_build%d" % bid).get("slot2") or []
        star_by_lv = {}
        special_by_lv = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            lv = int(row.get("blv") or 0)
            if lv <= 0:
                continue
            star = int(row.get("star_lv") or 0)
            calc = 0 if lv <= BUILDING_FIRE_CRYSTAL_LV else (
                (lv - BUILDING_FIRE_CRYSTAL_LV) // BUILDING_FIRE_CRYSTAL_STEP)
            assert star == calc, (bid, lv, star, calc)
            star_by_lv[str(lv)] = star
            sp = int(row.get("special_fire_crystal_level") or 0)
            if sp > 0:
                special_by_lv[str(lv)] = sp
        assert len(star_by_lv) == 80, (bid, len(star_by_lv))
        build_fire_crystal[str(bid)] = {
            "star_lv": star_by_lv,
            "special_fire_crystal_level": special_by_lv,
        }

    cfg = {
        "meta": {
            "source": "client v1.35.46: soldiers, soldiers_starlv, skill_config_mapping, "
                      "skill_statistics, systemconfig_client.fire_crystal_speciality, "
                      "build321/322/323",
            "barrack_building_fire_crystal_lv": BUILDING_FIRE_CRYSTAL_LV,
            "barrack_building_fire_crystal_step": BUILDING_FIRE_CRYSTAL_STEP,
            "star_rule": "BarrackCtrl.UpdateStarLv -> CityHelper.BuldingLv2PyrocrystalStep("
                         "barrack_level): special_fire_crystal_level config override else "
                         "0 for lv<=30, floor((lv-30)/5) for lv>30",
            "refine_rule": "SoldierData.RefineSkillId = GetRealSkillId(refine_speciality[2]); "
                           "RefineSkillLv = RefineScienceRead.GetTechnologyVaule("
                           "tid*100 + researched_lv)[1] when refine_science.researched[tid]>0",
            "feedback_rule": "statistics skillid is mapped by SkillInfoRead.GetRealSkillId; "
                             "missing hero skills use skill_statistics.null_value "
                             "(GetSkillMailDefaultValue)",
            "passive_soldier_stats_note": "speciality/senior/fire_crystal_c skills are added to "
                                          "battle_report statistics as active markers (count=1, "
                                          "value=0) because the client only renders them when "
                                          "present in statistics; SLG passive trigger counts are "
                                          "not simulated by the client battle engine (estimated)",

            "soldier_count": len(soldiers),
            "soldier_star_row_count": sum(len(v) for v in soldier_star.values()),
            "mapping_count": len(mapping),
            "skill_statistics_count": len(skill_statistics),
        },
        "soldiers": soldiers,
        "soldier_star": soldier_star,
        "skill_config_mapping": mapping,
        "skill_statistics": skill_statistics,
        "fire_crystal_speciality": fcs,
        "build_fire_crystal": build_fire_crystal,
    }
    text = json.dumps(cfg, ensure_ascii=False, indent=1, sort_keys=True)
    OUT.write_text(text, encoding="utf-8")
    h = hashlib.sha256(OUT.read_bytes()).hexdigest()
    print("wrote %s (%d bytes, sha256 %s)" % (OUT.name, len(text.encode("utf-8")), h))
    print("soldiers %d stars %d mapping %d statistics %d" % (
        len(soldiers), cfg["meta"]["soldier_star_row_count"], len(mapping), len(skill_statistics)))


if __name__ == "__main__":
    main()
