"""Generate tools/guide_config.json from real client v1.35.46 configs.

Sources:
  * research/decomp/lua/game_define_moduleDefine_GuideDefine.lua
      GuideID (name -> id), GuideConfig (id -> max step)
  * game_config_default_systemconfig.lua: guide.survivor
      dead_survivor_index, guide_reward_hero, guide_sick_cure_time,
      guide_bed_survivor_arise_cd, init / health / sick survivor rows used by
      the new-player Survivors_Join guide (req_guide_come_survivor) and
      Plot_StoryLine step 8 (req_guide_dead_survivor).

Run:  python -X utf8 tools/gen_guide_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

OUT = ROOT / "tools" / "guide_config.json"
GUIDE_DEFINE = ROOT / "research" / "decomp" / "lua" / "game_define_moduleDefine_GuideDefine.lua"


def _balanced(text: str, pos: int) -> int:
    return G._balanced(text, pos)


def _block(text: str, key: str):
    m = re.search(r"(?m)^\t%s\s*=\s*\{" % re.escape(key), text)
    if not m:
        raise AssertionError("systemconfig key not found: " + key)
    pos = text.find("{", m.start())
    end = _balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {})


def parse_guide_define(text: str) -> dict:
    m = re.search(r"slot0\.GuideID = \{", text)
    assert m, "GuideID block not found"
    start = text.find("{", m.start())
    end = _balanced(text, start)
    ids = {}
    for line in text[start + 1:end].splitlines():
        mm = re.match(r"\s*(\w+)\s*=\s*(\d+)\s*,?", line)
        if mm:
            ids[mm.group(1)] = int(mm.group(2))
    assert len(ids) > 100, len(ids)

    m = re.search(r"slot0\.GuideConfig = \{", text)
    assert m, "GuideConfig block not found"
    start = text.find("{", m.start())
    end = _balanced(text, start)
    guides = {}
    for line in text[start + 1:end].splitlines():
        mm = re.match(r"\s*\[slot1\.GuideID\.(\w+)\]\s*=\s*(\d+)\s*,?", line)
        if mm:
            name, max_step = mm.group(1), int(mm.group(2))
            assert name in ids, name
            guides[ids[name]] = {"name": name, "max_step": max_step}
    return guides


def _rows(v) -> list[dict]:
    out = []
    if isinstance(v, dict):
        v = [v[k] for k in sorted(v, key=lambda x: int(x) if str(x).isdigit() else 0)]
    for row in v or []:
        if isinstance(row, dict):
            out.append({
                "img_id": int(row.get("img_id") or 0),
                "name_id": int(row.get("name_id") or 0),
                "bid": int(row.get("bid") or 0),
                "fid": int(row.get("fid") or 0),
            })
    return out


def main():
    define_text = GUIDE_DEFINE.read_text("utf-8", errors="replace")
    guides = parse_guide_define(define_text)
    existing = json.loads((ROOT / "tools" / "mock_guides.json").read_text("utf-8"))
    existing_int = {int(k): int(v) for k, v in existing.items()}
    derived = {int(k): int(v["max_step"]) for k, v in guides.items()}
    assert derived == existing_int, "GuideConfig differs from tools/mock_guides.json"
    assert len(guides) == 137, len(guides)

    sys_text = (G.TMP_LUA / "game_config_default_systemconfig.lua").read_text(
        "utf-8", errors="replace")
    guide = _block(sys_text, "guide")
    gs = guide.get("survivor") or {}
    init = _rows(gs.get("init"))
    health = _rows(gs.get("health"))
    sick = _rows(gs.get("sick"))
    cfg_new = json.loads((ROOT / "tools" / "new_player_config.json").read_text("utf-8"))
    assert init == cfg_new["starter_survivors"], (init, cfg_new["starter_survivors"])
    assert health == [
        {"img_id": 102, "name_id": 62, "bid": 308, "fid": 102},
        {"img_id": 103, "name_id": 63, "bid": 308, "fid": 102},
    ], health
    assert sick == [{"img_id": 101, "name_id": 61, "bid": 309, "fid": 101}], sick
    dead_index = int(gs.get("dead_survivor_index") or 0)
    assert 1 <= dead_index <= len(init), dead_index
    # The guide tree that actually runs on the client (Plot_StoryLine step 8,
    # Guide_Plot_StoryLine_8) waits for GUIDE_SURVIVOR_DEAD with
    # GuideHelper.ReqGuideDeadSurvivor("309;101;66;106").  The helper resolves
    # that string through SurvivorSubsystem.GetSidOnFid(bid, fid, nameId,
    # modelId) and sends req_guide_dead_survivor{sid=<that sid>}; when the
    # lookup returns nil it fires GUIDE_SURVIVOR_DEAD locally and no request
    # reaches the server.  The server must therefore accept the survivor
    # selected by this target (not blindly dead_survivor_index, which on the
    # client's own init table is a different row: index 4 = img 107/name 67).
    btree_name = "game_config_btree_guide_Guide_Plot_StoryLine_8"
    btree_path = ROOT / "research" / "decomp" / "lua" / (btree_name + ".lua")
    if not btree_path.exists():
        from ljd.tools import process_file, set_luajit_version
        set_luajit_version(21)
        process_file(str(ROOT / "research" / "luachunks" / (btree_name + ".ljbc")),
                     str(btree_path))
    btree_text = btree_path.read_text("utf-8", errors="replace")
    m = re.search(
        r'MsgId\s*=\s*"GUIDE_SURVIVOR_DEAD".*?FunctionName\s*=\s*"ReqGuideDeadSurvivor".*?ParamName\s*=\s*"(\d+);(\d+);(\d+);(\d+)"',
        btree_text, re.S)
    assert m, "Guide_Plot_StoryLine_8 dead-survivor target not found"
    dead_target = {
        "bid": int(m.group(1)), "fid": int(m.group(2)),
        "name_id": int(m.group(3)), "img_id": int(m.group(4)),
        "source": btree_name + " Guide_Wait_Action ParamName (bid;fid;nameId;modelId) -> GetSidOnFid",
    }
    assert any(r["bid"] == dead_target["bid"] and r["fid"] == dead_target["fid"]
               and r["name_id"] == dead_target["name_id"]
               and r["img_id"] == dead_target["img_id"] for r in init), dead_target
    out = {
        "meta": {
            "source": "client v1.35.46 GuideDefine (GuideID/GuideConfig) + systemconfig.guide.survivor",
            "generator": "tools/gen_guide_config.py",
        },
        "guides": {str(k): v for k, v in sorted(guides.items())},
        "guide_ids": {
            "Plot_StoryLine": 100101,
            "Survivors_Join": next((k for k, v in guides.items() if v["name"] == "Survivors_Join"), 0),
            "DoSnowThaw": next((k for k, v in guides.items() if v["name"] == "DoSnowThaw"), 0),
        },
        "survivor": {
            "dead_survivor_index": dead_index,
            "dead_target": dead_target,
            "guide_reward_hero": int(gs.get("guide_reward_hero") or 0),
            "guide_sick_cure_time": int(guide.get("guide_sick_cure_time") or 0),
            "guide_bed_survivor_arise_cd": int(guide.get("guide_bed_survivor_arise_cd") or 0),
            "init": init,
            "come_health": health,
            "come_sick": sick,
        },
    }
    assert out["guide_ids"] == {"Plot_StoryLine": 100101, "Survivors_Join": 200104, "DoSnowThaw": 200130}, out["guide_ids"]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "guides", len(guides))


if __name__ == "__main__":
    main()
