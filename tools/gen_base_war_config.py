# -*- coding: utf-8 -*-
"""Generate tools/base_war_config.json from client v1.35.46 Base War chunks.

Sources (decompiled client Lua chunks, ljd):
  * game_config_default_base_war_build       : 10 base configs (layout 1: 4
    bases, layout 2: 6 bases; level 1..3, guardian_level, troop_property
    [defender_star, defender_max_hp], guardian_extra_property
    [guardian_star, guardian_max_hp], troops_garrison_req, pre_build,
    destroy_reward)
  * game_config_default_base_war_config      : Castle Battle system config
    (player_castlelv 25, hp_show_limit 6, troops_num_limit 2,
    guardian_num_limit 1, troops_garrison_req 20/30, npc_troop 7600002,
    initial_attack_times 3, attack_times_recover [7200, 7],
    personal_matching_fraction 300000, battlefield_layout_condition [225, 3],
    fight_cd 5, set_guardian_req 5, task_list 7 ids, ...)
  * game_config_default_base_war_guardian_c  : 3 guardian tiers (level 3/2/1)
  * game_config_default_base_war_status_c    : 3 status decay rows
    (req 9000 -> dec 500, req 6000 -> dec 200, req 0 -> dec 0)
  * game_config_default_base_war_status      : 2 status icon rows
  * game_config_default_base_war_dan         : 16 rank/star rows
  * game_config_default_base_war_dan_c       : 6 grade rows
  * game_config_default_base_war_dan_reward  : grade/star reward rows (raw)
  * game_config_default_base_war_dan_reward_c: cross grade/star reward rows
  * game_config_default_base_war_init_dan    : 6 showcase->base_war dan map
  * game_config_default_base_war_soldiers_fly_c : 5 wounded/fly rows

`game_config_default_base_war_fight_points` uses a read-only metatable table
(Lua __index/__newindex) and its returned slot is not a plain data table;
it is intentionally NOT fabricated here (listed under meta.skipped).
Values not present in client config (enemy projected defender scaling etc.)
are marked in meta.estimated.

Run:  python -X utf8 tools/gen_base_war_config.py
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

OUT = ROOT / "tools" / "base_war_config.json"
CAND_DIRS = [
    ROOT / "research" / "decomp" / "lua",
    Path(r"C:\Users\swart\AppData\Local\Temp\opencode\lua_tmp"),
]


def _src_path(name: str) -> Path:
    for d in CAND_DIRS:
        p = d / (name + ".lua")
        if p.exists():
            return p
    raise FileNotFoundError(
        "missing decompiled chunk %s.lua; run tools/decompile_extra.py with "
        "%s using tools/python/python.exe" % (name, name))


def _parse_file(name: str, defaults_slot: str | None = None,
                list_slot: str | None = None) -> dict:
    text = _src_path(name).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        sname = m.group(1)
        pos = m.end()
        if pos >= len(text) or text[pos] != "{":
            continue
        end = G._balanced(text, pos)
        val = G._parse_table_value(text[pos + 1:end], refs)
        if isinstance(val, list):
            val = [{} if (isinstance(x, list) and not x) else x for x in val]
        refs[sname] = val
    if defaults_slot and list_slot:
        bm = re.search(r"ConfigMeta\.BuildMeta\(%s,\s*" % re.escape(defaults_slot), text)
        if bm:
            bpos = bm.end()
            bend = G._balanced(text, bpos)
            rest = text[bpos + 1:bend].strip()
            if rest in ("_G.Empty_Table", "Empty_Table"):
                defaults = {}
            else:
                defaults = G._parse_table_value(rest, refs)
            slot = refs.get(list_slot)
            vals = slot if isinstance(slot, list) else G._slot_values(slot)
            for ent in vals:
                if isinstance(ent, dict):
                    for k, v in (defaults or {}).items():
                        if k not in ent or ent[k] is None:
                            ent[k] = copy.deepcopy(v)
    return refs


def _parse_return_table(name: str):
    text = _src_path(name).read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^return\s*(\{)", text)
    if not m:
        raise ValueError("no return table in " + name)
    pos = m.start(1)
    end = G._balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {})


def _pairs(flat):
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([int(flat[i]), int(flat[i + 1])])
    return out


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def main():
    build_refs = _parse_file("game_config_default_base_war_build",
                             defaults_slot="slot2", list_slot="slot2")
    build_rows = build_refs.get("slot2") or []
    assert isinstance(build_rows, list) and len(build_rows) == 10, len(build_rows)

    bases = []
    layouts: dict = {}
    for idx, row in enumerate(build_rows, 1):
        assert isinstance(row, dict), idx
        layout_id = _int(row.get("layout_id"))
        serial = _int(row.get("serial_number"))
        level = _int(row.get("level"))
        tp = [int(x) for x in (row.get("troop_property") or [])]
        gp = [int(x) for x in (row.get("guardian_extra_property") or [])]
        entry = {
            "row": idx,
            "layout_id": layout_id,
            "serial_number": serial,
            "level": level,
            "guardian_level": _int(row.get("guardian_level")),
            "troops_garrison_req": _int(row.get("troops_garrison_req")),
            "pre_build": [int(x) for x in (row.get("pre_build") or [])],
            "troop_property": tp,
            "guardian_extra_property": gp,
            "defender_star": tp[0] if len(tp) > 0 else 0,
            "defender_max_hp": tp[1] if len(tp) > 1 else 0,
            "guardian_extra_star": gp[0] if len(gp) > 0 else 0,
            "guardian_extra_max_hp": gp[1] if len(gp) > 1 else 0,
            "destroy_reward": _pairs(row.get("destroy_reward") or []),
            "icons": {k: str(row.get(k) or "") for k in (
                "battle_log_icon_red", "battle_log_icon_blue",
                "build_reward_show_icon", "guardian_icon",
                "icon_good_blue", "icon_good_red",
                "icon_destroyed_blue", "icon_destroyed_red",
                "small_icon", "small_icon_blue")},
        }
        bases.append(entry)
        layouts.setdefault(str(layout_id), {})[str(serial)] = entry

    lay1 = layouts.get("1", {})
    lay2 = layouts.get("2", {})
    assert sorted(int(x) for x in lay1) == [1, 2, 3, 4], lay1.keys()
    assert sorted(int(x) for x in lay2) == [1, 2, 3, 4, 5, 6], lay2.keys()
    assert lay1["1"]["level"] == 3 and lay1["1"]["guardian_level"] == 3
    assert lay1["1"]["defender_star"] == 3 and lay1["1"]["defender_max_hp"] == 5
    assert lay1["1"]["guardian_extra_star"] == 3 and lay1["1"]["guardian_extra_max_hp"] == 1
    assert lay1["1"]["pre_build"] == [2, 3, 4]
    assert lay1["1"]["troops_garrison_req"] == 30
    assert lay1["2"]["level"] == 1 and lay1["2"]["troops_garrison_req"] == 30
    assert lay2["1"]["level"] == 3 and lay2["1"]["pre_build"] == [2, 3]
    assert lay2["2"]["level"] == 2 and lay2["2"]["troop_property"] == [2, 5]
    assert lay2["3"]["level"] == 2 and lay2["3"]["troop_property"] == [2, 5]
    assert lay2["4"]["level"] == 1 and lay2["4"]["serial_number"] == 4
    assert lay2["4"]["pre_build"] == [] and lay2["4"]["destroy_reward"] == [
        [100081, 2], [510027, 2], [200103, 2]]
    assert lay2["6"]["level"] == 1 and lay2["6"]["serial_number"] == 6

    cfg_refs = _parse_file("game_config_default_base_war_config")
    cfg_rows = cfg_refs.get("slot0") or []
    assert isinstance(cfg_rows, list) and len(cfg_rows) == 1
    config = cfg_rows[0]
    assert _int(config.get("player_castlelv")) == 25
    assert _int(config.get("hp_show_limit")) == 6
    assert _int(config.get("troops_num_limit")) == 2
    assert _int(config.get("guardian_num_limit")) == 1
    assert _int(config.get("npc_troop")) == 7600002
    assert _int(config.get("initial_attack_times")) == 3
    assert [int(x) for x in config.get("attack_times_recover") or []] == [7200, 7]
    assert _int(config.get("personal_matching_fraction")) == 300000
    assert [int(x) for x in config.get("battlefield_layout_condition") or []] == [225, 3]

    guardian_c = _parse_return_table("game_config_default_base_war_guardian_c")
    assert isinstance(guardian_c, list) and len(guardian_c) == 3
    assert [int(x.get("guardian_level")) for x in guardian_c] == [3, 2, 1]
    status_c = _parse_file("game_config_default_base_war_status_c").get("slot0") or []
    assert [int(x.get("status_per_decrease")) for x in status_c] == [500, 200, 0]
    assert [int(x.get("status_req")) for x in status_c] == [9000, 6000, 0]
    status = _parse_return_table("game_config_default_base_war_status")
    assert len(status) == 2

    dan_refs = _parse_file("game_config_default_base_war_dan",
                           defaults_slot="slot1", list_slot="slot1")
    dan = dan_refs.get("slot1") or []
    assert isinstance(dan, list) and len(dan) == 16
    for r in dan:
        if isinstance(r, dict):
            r["dan_up_award"] = _pairs(r.get("dan_up_award") or [])
    assert _int(dan[0].get("star")) == 1 and _int(dan[-1].get("star")) == 45
    assert _int(dan[-1].get("base_war_dan_c")) == 6

    dan_c_refs = _parse_file("game_config_default_base_war_dan_c",
                             defaults_slot="slot1", list_slot="slot1")
    dan_c = dan_c_refs.get("slot1") or []
    assert isinstance(dan_c, list) and len(dan_c) == 6
    assert all(isinstance(x, dict) and x.get("name") for x in dan_c)

    dr_refs = _parse_file("game_config_default_base_war_dan_reward")
    dr_slot = dr_refs.get("slot2") or []
    dan_reward = []
    if isinstance(dr_slot, list):
        for r in dr_slot:
            if isinstance(r, dict):
                rr = copy.deepcopy(r)
                rr["award"] = _pairs(rr.get("award") or [])
                dan_reward.append(rr)
    assert len(dan_reward) >= 40

    drc_refs = _parse_file("game_config_default_base_war_dan_reward_c",
                           defaults_slot="slot2", list_slot="slot2")
    drc_slot = drc_refs.get("slot2") or []
    dan_reward_c = []
    if isinstance(drc_slot, list):
        for r in drc_slot:
            if isinstance(r, dict):
                rr = copy.deepcopy(r)
                rr["award"] = _pairs(rr.get("award") or [])
                dan_reward_c.append(rr)
    assert len(dan_reward_c) == 18

    init_dan = _parse_file("game_config_default_base_war_init_dan").get("slot0") or []
    assert len(init_dan) == 6 and _int(init_dan[0].get("base_war_init_dan")) == 1
    fly = _parse_file("game_config_default_base_war_soldiers_fly_c").get("slot0") or []
    assert len(fly) == 5 and [int(x.get("wounded_soldiers_proportion")) for x in fly] == [
        0, 2000, 4000, 6000, 8000]

    out = {
        "meta": {
            "source": "client v1.35.46 luachunks game_config_default_base_war_*",
            "chunks": [
                "base_war_build", "base_war_config", "base_war_guardian_c",
                "base_war_status", "base_war_status_c", "base_war_dan",
                "base_war_dan_c", "base_war_dan_reward", "base_war_dan_reward_c",
                "base_war_init_dan", "base_war_soldiers_fly_c",
            ],
            "skipped": {
                "base_war_fight_points": "read-only metatable table (__index/__newindex); not a plain data table, no server formula extracted",
            },
            "estimated": {
                "enemy_projected_defenders": "matched enemy alliance members' formations are not persisted; each base gets max(1, guardian_level) projected defenders (1..3), team rating = player's best 3-hero/capacity-capped real team rating * (0.10 + 0.25 * base.level) (see base_war.py)",
                "kill_score": "computed from real engine enemy casualties (client fight_points table not extractable as plain data)",
                "attack_times": "initial_attack_times 3 + recovered min(7, floor((now-begin)/7200)) from base_war_config",
            },
        },
        "config": config,
        "layout": {
            "1": {"base_count": len(lay1), "base_ids": sorted(int(x) for x in lay1)},
            "2": {"base_count": len(lay2), "base_ids": sorted(int(x) for x in lay2)},
        },
        "bases": bases,
        "base_index": {str(lid): {str(k): int(v["row"]) for k, v in d.items()}
                       for lid, d in layouts.items()},
        "guardian_c": guardian_c,
        "status": status,
        "status_c": status_c,
        "dan": dan,
        "dan_c": dan_c,
        "dan_reward": dan_reward,
        "dan_reward_c": dan_reward_c,
        "init_dan": init_dan,
        "soldiers_fly_c": fly,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT, "bases", len(bases), "layouts",
          {k: len(v) for k, v in layouts.items()},
          "dan_reward", len(dan_reward), "dan_reward_c", len(dan_reward_c))


if __name__ == "__main__":
    main()
