"""Generate tools/lords_equipment_config.json from client v1.35.46 configs.

Chief Gear (lords equipment) and Chief Charm (lords equipment gems).

Sources (decompiled into lua_tmp; chunks under research/luachunks):
  * game_config_default_lords_equipment_config.lua (slot2 BuildMeta rows):
    906 rows, ids 1000..60540, 6 parts x 151 rows; part p rows start at
    p*1000+... (part 1: 1000,1001,...; part 6: 6000,...). Each row has
    part, strength_level (0..54), level_stage (0..4 inside a strength level;
    the client's GetNextLordEquipmentId walks rows of the same strength level
    in ascending id order, then the next strength level), t_level, quality,
    star, score, combat, cost (item pairs) and open_condition
    [11,176] (BattleFieldDay >= 176) or [11,365] (>= 365).
  * game_config_default_lords_gem_config.lua (slot2 BuildMeta rows):
    228 rows = 3 gem types x 76 rows (type 1 ids 100..1180, type 2 ids
    200..2180, type 3 ids 300..3180), strength_level 0..18, level_stage
    stages inside strength level, cost pairs 600024/600025/600026 and
    open_condition [11,281] or [11,533].
  * game_config_default_lords_equipment_gem.lua (slot1 list + BuildMeta
    defaults default_gem_id=300, gem_type=3 on rows 5/6): 6 equipment parts
    mapping default_equipment_id, default_gem_id and gem_type
    (parts 1/2 -> 200/type 2, parts 3/4 -> 100/type 1, parts 5/6 -> 300/type 3).
  * game_config_default_systemconfig.lua .lords_equipment:
    equip_open_condition [1,22] (Stove/Furnace 22),
    function_show_condition [1,20] (Furnace 20),
    gem_open_condition [1,25] (Furnace 25),
    equip_strength_item [600021,600022,600023],
    gem_strength_item [600024,600025,600026].
  * game_define_moduleDefine_LordEquipmentDefine.lua:
    EquipmentCount=6, GemCountPerEquip=3, DefaultEquipMaxId=10000,
    DefaultGemMaxId=1000, GemMaxStage=9.
  * game_proto_errcode.lua: err_lords_equip_lev_more_lev=323,
    err_not_lords_equip_lev_more_lev=324, err_not_lords_gem_lv_reach_lv=322,
    err_gem_lev_condtion_not_match=8103.

`next` on every row is the exact client GetNextLordEquipmentId /
GetNextLordGemId progression target (same id at max).

Run:  python -X utf8 tools/gen_lords_equipment_config.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "lords_equipment_config.json"

NEEDED = (
    "game_config_default_lords_equipment_config",
    "game_config_default_lords_gem_config",
    "game_config_default_lords_equipment_gem",
    "game_config_default_systemconfig",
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


def _parse_return_table(name: str) -> dict:
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    i = text.find("return {")
    if i < 0:
        i = text.find("{")
    pos = text.find("{", i)
    end = G._balanced(text, pos)
    tbl = G._parse_table_value(text[pos + 1:end], {})
    return tbl if isinstance(tbl, dict) else {}


def _parse_slot1_bm(name: str) -> list:
    """Parse slot1 list and apply ConfigMeta.BuildMeta(slot1, defaults)."""
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^slot1 = ", text)
    assert m, name
    pos = m.end()
    end = G._balanced(text, pos)
    val = G._parse_table_value(text[pos + 1:end], {})
    bm = re.search(r"ConfigMeta\.BuildMeta\(slot1,\s*", text)
    if bm:
        bpos = bm.end()
        bend = G._balanced(text, bpos)
        defaults = G._parse_table_value(text[bpos + 1:bend], {})
        for row in G._slot_values(val):
            for k, v in defaults.items():
                if k not in row or row[k] is None:
                    row[k] = v
    return G._slot_values(val)


def _int(v, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _cond(v) -> list[int]:
    if not isinstance(v, list):
        return []
    return [_int(x) for x in v if isinstance(x, (int, float, str))]


def _cost(v) -> list[int]:
    if not isinstance(v, list) or not v:
        return []
    assert len(v) % 2 == 0, "odd cost pair list: %r" % (v,)
    return [_int(x) for x in v]


def _rows(val) -> list[tuple[int, dict]]:
    out = []
    if isinstance(val, dict):
        for k, v in val.items():
            if k in ("_list", "dup1", "dup2", "dup3", "dup4"):
                continue
            if isinstance(v, dict):
                out.append((_int(k), v))
    return out


def main() -> None:
    for n in NEEDED:
        _ensure_lua(n)

    eq_raw = dict(_rows(G.parse_lua_data(
        "game_config_default_lords_equipment_config", apply_buildmeta=True).get("slot2")))
    gem_raw = dict(_rows(G.parse_lua_data(
        "game_config_default_lords_gem_config", apply_buildmeta=True).get("slot2")))
    assert len(eq_raw) == 906, len(eq_raw)
    assert len(gem_raw) == 228, len(gem_raw)

    parts_raw = _parse_slot1_bm("game_config_default_lords_equipment_gem")
    assert len(parts_raw) == 6, len(parts_raw)
    parts: dict[str, dict] = {}
    for i, row in enumerate(parts_raw, 1):
        parts[str(i)] = {
            "pid": i,
            "default_equipment_id": _int(row.get("default_equipment_id")),
            "default_gem_id": _int(row.get("default_gem_id")),
            "gem_type": _int(row.get("gem_type")),
            "silhouette": str(row.get("silhouette") or ""),
        }
    assert [parts[str(i)]["gem_type"] for i in range(1, 7)] == [2, 2, 1, 1, 3, 3]
    assert [parts[str(i)]["default_gem_id"] for i in range(1, 7)] == [200, 200, 100, 100, 300, 300]
    assert [parts[str(i)]["default_equipment_id"] for i in range(1, 7)] == [
        1000, 2000, 3000, 4000, 5000, 6000]

    # --- equipment rows -------------------------------------------------
    eq: dict[str, dict] = {}
    by_part: dict[int, list[tuple[int, dict]]] = defaultdict(list)
    for eid, r in eq_raw.items():
        part = _int(r.get("part"))
        assert 1 <= part <= 6, (eid, part)
        row = {
            "part": part,
            "strength_level": _int(r.get("strength_level")),
            "level_stage": _int(r.get("level_stage")),
            "t_level": _int(r.get("t_level")),
            "quality": _int(r.get("quality")),
            "star": _int(r.get("star")),
            "score": _int(r.get("score")),
            "combat": _int(r.get("combat")),
            "cost": _cost(r.get("cost")),
            "open_condition": _cond(r.get("open_condition")),
            "next": eid,
        }
        eq[str(eid)] = row
        by_part[part].append((eid, row))
    for part, arr in by_part.items():
        assert len(arr) == 151, (part, len(arr))
        arr.sort(key=lambda x: (x[1]["strength_level"], x[0]))
        for (a_id, a), (b_id, b) in zip(arr, arr[1:]):
            if a["strength_level"] == b["strength_level"]:
                assert b["level_stage"] > a["level_stage"], (part, a_id, b_id)
            a["next"] = b_id

    # --- gem rows -------------------------------------------------------
    gem: dict[str, dict] = {}
    by_type: dict[int, list[tuple[int, dict]]] = defaultdict(list)
    for gid, r in gem_raw.items():
        gt = _int(r.get("gem_type"))
        assert gt in (1, 2, 3), (gid, gt)
        row = {
            "gem_type": gt,
            "strength_level": _int(r.get("strength_level")),
            "level_stage": _int(r.get("level_stage")),
            "quality": _int(r.get("quality")),
            "score": _int(r.get("score")),
            "combat": _int(r.get("combat")),
            "cost": _cost(r.get("cost")),
            "open_condition": _cond(r.get("open_condition")),
            "next": gid,
        }
        gem[str(gid)] = row
        by_type[gt].append((gid, row))
    for gt, arr in by_type.items():
        assert len(arr) == 76, (gt, len(arr))
        arr.sort(key=lambda x: (x[1]["strength_level"], x[0]))
        for (a_id, a), (b_id, b) in zip(arr, arr[1:]):
            if a["strength_level"] == b["strength_level"]:
                assert b["level_stage"] > a["level_stage"], (gt, a_id, b_id)
            a["next"] = b_id

    syscfg = _parse_return_table("game_config_default_systemconfig")
    sys_le = syscfg.get("lords_equipment") or {}
    assert sys_le.get("equip_open_condition") == [1, 22]
    assert sys_le.get("function_show_condition") == [1, 20]
    assert sys_le.get("gem_open_condition") == [1, 25]
    assert sys_le.get("equip_strength_item") == [600021, 600022, 600023]
    assert sys_le.get("gem_strength_item") == [600024, 600025, 600026]

    day_gates = {
        "equip": defaultdict(int),
        "gem": defaultdict(int),
    }
    for row in eq.values():
        c = row["open_condition"]
        if c:
            assert c[0] == 11 and len(c) == 2, c
            day_gates["equip"][str(c[1])] += 1
    for row in gem.values():
        c = row["open_condition"]
        if c:
            assert c[0] == 11 and len(c) == 2, c
            day_gates["gem"][str(c[1])] += 1
    assert dict(day_gates["equip"]) == {"176": 504, "365": 240}, dict(day_gates["equip"])
    assert dict(day_gates["gem"]) == {"281": 75, "533": 54}, dict(day_gates["gem"])

    out = {
        "meta": {
            "source": "client v1.35.46 lords_equipment_config / lords_gem_config / "
                      "lords_equipment_gem / systemconfig.lords_equipment / LordEquipmentDefine",
            "equip_rows": len(eq),
            "gem_rows": len(gem),
            "parts": 6,
            "gem_slots_per_equip": 3,
            "equip_per_part": 151,
            "gems_per_type": 76,
            "gem_types": [1, 2, 3],
            "equip_max_by_part": {str(p): max(i for i, _ in arr) for p, arr in by_part.items()},
            "gem_max_by_type": {str(t): max(i for i, _ in arr) for t, arr in by_type.items()},
            "day_gates": {
                "equip": dict(sorted(day_gates["equip"].items(), key=lambda kv: int(kv[0]))),
                "gem": dict(sorted(day_gates["gem"].items(), key=lambda kv: int(kv[0]))),
            },
            "errors": {
                "err_not_lords_gem_lv_reach_lv": 322,
                "err_lords_equip_lev_more_lev": 323,
                "err_not_lords_equip_lev_more_lev": 324,
                "err_gem_lev_condtion_not_match": 8103,
            },
        },
        "system": {
            "equip_open_condition": [int(x) for x in sys_le["equip_open_condition"]],
            "function_show_condition": [int(x) for x in sys_le["function_show_condition"]],
            "gem_open_condition": [int(x) for x in sys_le["gem_open_condition"]],
            "equip_strength_item": [int(x) for x in sys_le["equip_strength_item"]],
            "gem_strength_item": [int(x) for x in sys_le["gem_strength_item"]],
        },
        "parts": parts,
        "equip": eq,
        "gem": gem,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print("wrote", OUT.name, OUT.stat().st_size, "bytes")
    print("equip rows", len(eq), "gem rows", len(gem), "parts", len(parts))
    print("equip day gates", dict(day_gates["equip"]), "gem day gates", dict(day_gates["gem"]))
    print("sample equip 1000->", eq["1000"]["next"], "1001->", eq["1001"]["next"],
          "1042->", eq["1042"]["next"], "10424->", eq["10424"]["next"],
          "10540->", eq["10540"]["next"])
    print("sample gem 200->", gem["200"]["next"], "201->", gem["201"]["next"],
          "1043->", gem["1043"]["next"], "105->", gem["105"]["next"],
          "1154->", gem["1154"]["next"], "116->", gem["116"]["next"],
          "1168->", gem["1168"]["next"], "1180->", gem["1180"]["next"])


if __name__ == "__main__":
    main()
