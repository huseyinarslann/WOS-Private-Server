"""Generate tools/three_tiles_config.json from client v1.35.46 configs.

Three Tiles ("Christmas Fantasia" / "Marvelous Fantasia", activity_type 2911,
activities 2911001..2911003) is a solo layered tile-matching event:
  * Tap topmost tiles into a 7-slot elimination zone; three identical tiles
    auto-eliminate; clear every tile to pass a stage.
  * Each challenge costs 1 recover resource (214 Marvelous Bell for 2911001,
    215 Marvelous Cocoa for 2911002/2911003); start with 6, +1 every 2 hours
    up to 10 (purchases uncapped, recover_attr_conf defaults max 10 cd 7200
    recover 1).  Resources 214/215 are in resource_conf.
  * 20 standard stages + final "The Grand Challenge" (stage 21) per activity,
    mapped to global level indices 1..21 / 22..42 / 43..63.  Stage configs
    carry cards_pile, cards_group (card id, count; every count multiple of 3),
    countable_cards (extra tiles at systemconfig.three_tiles.countable_pos
    added to layers 1..count), free_items, challenge_cost and reward.
  * Items 620154 Remove (Shift first 3 elimination-zone tiles to the storage
    zone, max 4 layers at back_pos), 620155 Withdraw (return last clicked tile
    to its original layer/key), 620156 Reconstruct (reshuffle remaining board
    card ids).  Free uses per stage come from level free_items; afterwards one
    backpack item is consumed per use.
  * Progress rewards at 1/3/5/10/15/16/18/20 stages cleared (special_reward 1
    at 15 = 306505 emote + 500220x2).  Ranking is by stages cleared; local
    single-player rank 1 when progress >= 1 (top 200 eligible, desc_02).
  * 5 permanent tasks (task groups 106..110 -> basic_task_config 1314006..
    1314010, category 18): 172 challenge stage x1; 171 eliminate 90/180/360
    tiles; 173 use any item x5.
  * Gift packs (3 per server-day/furnace bracket, groups 300093..300113) are
    paid shop packs handled by gift/payment endpoints; the event only exposes
    eligible groups through gift_group_arr.
  * End of event: in-progress stage settles result=3 and refunds the entry
    cost (ret_item); unclaimed milestone and completed-unclaimed task rewards
    are mailed with reward_mail (10166/10191, life 604800, subType 166/191);
    rank 1 reward is mailed with rank_reward_mail 10167 (life 604800,
    subType 167).  2911001 uses resource 214/rank group 1; 2911002/2911003 use
    resource 215/rank group 2.

Protocols (game_proto):
  * req_three_tiles_get_quest_reward 15781 {id, quest_id} -> {code}
  * req_three_tiles_get_progress_reward 15782 {id, progress} -> {code}
  * req_three_tiles_get_rank_info 15783 {id} -> {code, list_data, self_rank,
      self_rank_data}
  * req_three_tiles_start_level 15784 {id, level} -> {code, level_info}
  * req_three_tiles_over_level 15785 {id} -> {code}
  * req_three_tiles_level_use_item 15786 {id, item_id} -> {code}
  * req_three_tiles_level_click_gray 15787 {id, layer, key} -> {code}
  * req_three_tiles_get_level_info 15788 {id} -> {code, level_info}
  * notify_three_tiles_info 15810 {info, is_start_level}
  * notify_three_tiles_quest_upadte 15811 {id, quest{id, progress}}  (client
    spelling "upadte" is intentional)
  * notify_three_tiles_level_settlement 15812 {result 1 success/2 fail/3
    activity over, rank, progress, clear_card_nums, reward_card, ret_item, id,
    is_first, level, next_challenge_level}
  * notify_three_tiles_level_info 15813 {id, level_info}
  * notify_three_tiles_task_info 15814 {id, task_info}

Error codes (game_proto_errcode.lua): 12001 conf_not_exist, 12002
progress_not_enough, 12003 already_get_progress_reward, 12004
progress_reward_conf_not_exist, 12005 level_not_start, 12006
level_conf_not_exist, 12007 not_pass_previous_level, 12008
generate_level_fail, 12009 level_in_progress, 12010 level_click_gray_fail,
12011 level_item_not_exist, 12012 level_item_effect_not_exist, 12013
level_use_remove_fail, 12014 level_use_recall_fail, 12015
level_use_refresh_fail, 12016 level_not_repeat_challenge, 12017
click_fail_select_max, 12018 click_fail_cheat, 12019 click_rank_id_error,
12020 back_reach_max_card_nums, 12021 click_fail_key_not_exist, 12022
start_level_error; generic 3503 invalid/incomplete/claimed task.

Auto-map wire forms (client sprotocore: *Struct() empty parens -> keyed map
of first field -> second field):
  * info.pass_level / received_progress_reward: [{k, v:true}]
  * info.task_info.quests: [{id, progress}]; finishs: [{id, isgetaward}]
  * level_info.level_data: [{layer, data:[{key, id}]}] (layers 1..N, empty
    layers must stay present so client ipairs/get layer indices stay aligned)
  * level_info.use_free_items: [{k: item_id, v: used_count}]
  * settlement.reward_card: [{k: card_id, v: triples_cleared}]
  * select_data / back_data are regular arrays of {key, id, layer, index}.

Schedule (ESTIMATED; client config has no calendar): 28-day cycle anchored to
the natural account opening UTC midnight, offset 17 days -> active server
cycle days 18..20 (259200 s = prefab duration), no grace/display phase;
variant = cycle_index % 3 -> 2911001, 2911002, 2911003 (84-day supercycle).

Run: python -X utf8 tools/gen_three_tiles_config.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402

OUT = ROOT / "tools" / "three_tiles_config.json"
TMP = G.TMP_LUA
ACTIVITY_TYPE = 2911
ACTIVITY_IDS = [2911001, 2911002, 2911003]
ACTIVE_LEVEL_OFFSETS = {2911001: 0, 2911002: 21, 2911003: 42}
TASK_GROUPS = [106, 107, 108, 109, 110]
INACTIVE_TASK_GROUPS = [101, 102, 103, 104, 105]
ITEM_MOVE, ITEM_BACK, ITEM_REFRESH = 620154, 620155, 620156
RECOVER_IDS = [214, 215]
INITIAL_COUNT = 6
MAX_SELECT = 7
ERRORS = {
    12001: "conf_not_exist",
    12002: "progress_not_enough",
    12003: "already_get_progress_reward",
    12004: "progress_reward_conf_not_exist",
    12005: "level_not_start",
    12006: "level_conf_not_exist",
    12007: "not_pass_previous_level",
    12008: "generate_level_fail",
    12009: "level_in_progress",
    12010: "level_click_gray_fail",
    12011: "level_item_not_exist",
    12012: "level_item_effect_not_exist",
    12013: "level_use_remove_fail",
    12014: "level_use_recall_fail",
    12015: "level_use_refresh_fail",
    12016: "level_not_repeat_challenge",
    12017: "click_fail_select_max",
    12018: "click_fail_cheat",
    12019: "click_rank_id_error",
    12020: "back_reach_max_card_nums",
    12021: "click_fail_key_not_exist",
    12022: "start_level_error",
}
GENERIC_ERRORS = {3503: "condition_not_enough_level"}
PROTOCOLS = {
    "req_three_tiles_get_quest_reward": 15781,
    "req_three_tiles_get_progress_reward": 15782,
    "req_three_tiles_get_rank_info": 15783,
    "req_three_tiles_start_level": 15784,
    "req_three_tiles_over_level": 15785,
    "req_three_tiles_level_use_item": 15786,
    "req_three_tiles_level_click_gray": 15787,
    "req_three_tiles_get_level_info": 15788,
    "notify_three_tiles_info": 15810,
    "notify_three_tiles_quest_upadte": 15811,
    "notify_three_tiles_level_settlement": 15812,
    "notify_three_tiles_level_info": 15813,
    "notify_three_tiles_task_info": 15814,
}
TASK_TYPES = {172: "challenge_stage", 171: "eliminate_tiles", 173: "use_item"}


def _parse_cfg(full: str) -> dict:
    """Parse decompiled Lua data, applying ConfigMeta.BuildMeta defaults
    (including empty {} rows and mixed list/dict slots) per row."""
    text = (TMP / ("game_config_default_" + full + ".lua")).read_text("utf-8", errors="replace")
    refs: dict = {}
    for m in re.finditer(r"(?m)^(slot\d+) = ", text):
        pos = m.end()
        if pos < len(text) and text[pos] == "{":
            end = G._balanced(text, pos)
            refs[m.group(1)] = G._parse_table_value(text[pos + 1:end], refs)
    for bm in re.finditer(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text):
        tname = bm.group(1)
        bpos = bm.end()
        rest = text[bpos:]
        if rest.startswith("_G.Empty_Table"):
            defaults = {}
        else:
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], refs)
        target = refs[tname]
        entries: list[dict] = []
        if isinstance(target, list):
            for i, e in enumerate(target):
                if isinstance(e, list) and not e:
                    target[i] = {}
                    entries.append(target[i])
                elif isinstance(e, dict):
                    entries.append(e)
        elif isinstance(target, dict):
            sub = [v for k, v in target.items() if k != "_list" and isinstance(v, dict)]
            if sub or "_list" in target:
                for k, v in list(target.items()):
                    if k == "_list":
                        continue
                    if isinstance(v, list) and not v:
                        target[k] = {}
                        entries.append(target[k])
                    elif isinstance(v, dict):
                        entries.append(v)
                for e in target.get("_list", []):
                    if isinstance(e, dict):
                        entries.append(e)
            else:
                entries.append(target)
        for e in entries:
            for dk, dv in defaults.items():
                if dk not in e or e[dk] is None:
                    e[dk] = copy.deepcopy(dv)
    return refs


def _parse_direct(full: str) -> dict:
    """Parse a config file that is a bare `return { ... }` table."""
    text = (TMP / ("game_config_default_" + full + ".lua")).read_text("utf-8", errors="replace")
    pos = text.index("{", text.index("return"))
    end = G._balanced(text, pos)
    return G._parse_table_value(text[pos + 1:end], {})


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return int(default)
        return int(v)
    except (TypeError, ValueError):
        return int(default)


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            out.append([_int(flat[i]), _int(flat[i + 1])])
    return out


def _item_name(row: dict, lang: LangEn) -> tuple[str, str]:
    nk = str((row or {}).get("name") or "")
    if "||" in nk:
        key, arg = nk.split("||", 1)
        tmpl = lang.get(key) or key
        digits = arg.replace(",", "")
        try:
            shown = format(int(digits), ",")
        except ValueError:
            shown = arg
        return nk, tmpl.replace("%<1>", shown)
    return nk, (lang.get(nk) or nk) if nk else ""


def _mail_row(mid: int) -> dict:
    text = (TMP / "game_config_default_mail_conf.lua").read_text("utf-8", errors="replace")
    m = re.search(r"\[%d\]\s*=\s*\{([^{}]*)\}" % mid, text)
    assert m, mid
    body = m.group(1)
    ml = re.search(r"life\s*=\s*(\d+)", body)
    ms = re.search(r"subType\s*=\s*(\d+)", body)
    assert ml and ms, (mid, body)
    return {"life": int(ml.group(1)), "sub_type": int(ms.group(1))}


def _required_nesting(pile_layers: list[int], positions: dict[int, set]) -> int:
    total = sum(len(v) for v in positions.values())
    assert total == sum(pile_layers), "position count mismatch"
    assert len(pile_layers) == len(positions)
    return total


def main() -> None:
    lang = LangEn()
    prefab_refs = _parse_cfg("activity_prefab")
    prefab = None
    for v in prefab_refs.values():
        if isinstance(v, dict) and (ACTIVITY_IDS[0] in v or str(ACTIVITY_IDS[0]) in v):
            prefab = v
            break
    assert prefab is not None, "activity_prefab missing three tiles ids"
    syscfg = _parse_direct("systemconfig")
    grid = syscfg["three_tiles"]
    assert grid["back_max_cards_num"] == 4 and grid["cheating_detection"] == 5
    assert grid["countable_pos"] == [{"x": 2, "y": -1}, {"x": 12, "y": -1}]
    assert grid["back_pos"] == [{"x": 5, "y": 17}, {"x": 7, "y": 17}, {"x": 9, "y": 17}]
    assert grid["map_scale"] == {"row": 20, "col": 20} and grid["origin_pos"] == {"x": 0, "y": -2}

    # --- activity configs (3)
    cfg_rows = _parse_cfg("three_tiles_config")["slot1"]
    assert len(cfg_rows) == 3
    cfgs = {_int(r["activity_id"]): r for r in cfg_rows}
    assert sorted(cfgs) == ACTIVITY_IDS
    c1, c2, c3 = cfgs[2911001], cfgs[2911002], cfgs[2911003]
    assert _int(c1["recover_res"]) == 214 and c1["recover_res_initial"] == [214, 6]
    assert _int(c2["recover_res"]) == 215 and c2["recover_res_initial"] == [215, 6]
    assert _int(c3["recover_res"]) == 215 and c3["recover_res_initial"] == [215, 6]
    assert c1["max_stage"] == [998, 21] and c2["max_stage"] == [998, 42] and c3["max_stage"] == [998, 63]
    assert _int(c1["rank_reward_group"]) == 1 and _int(c2["rank_reward_group"]) == 2 and _int(c3["rank_reward_group"]) == 2
    assert _int(c1["reward_mail"]) == 10166 and _int(c2["reward_mail"]) == 10191 and _int(c3["reward_mail"]) == 10191
    assert all(_int(r["rank_reward_mail"]) == 10167 for r in cfg_rows)
    assert all(r["task_groups"] == TASK_GROUPS for r in cfg_rows)
    assert _int(c1["active_num"]) == 3000 and _int(c2["active_num"]) == 2000 and _int(c3["active_num"]) == 2000
    assert all(_int(r["active_num_min"]) == 5000 for r in cfg_rows)
    assert all(r["rank_reward_show"] == [500220, 117, 101] for r in cfg_rows)
    assert all(str(r["reward_group_name"]) == "threetiles_gift_05" for r in cfg_rows)
    assert c3["frame_color"] == [255, 245, 213] and c1["frame_color"] == [] and c2["frame_color"] == []

    recover_conf = _parse_cfg("recover_attr_conf")["slot2"]
    # BuildMeta defaults for recover_attr_conf: max 10, cd 7200, recover 1.
    assert recover_conf[214] == {"max": 10, "cd": 7200, "recover": 1, "properties": []}
    assert recover_conf[215] == {"max": 10, "cd": 7200, "recover": 1, "properties": []}
    resource_conf = _parse_cfg("resource_conf")["slot2"]
    assert str(resource_conf[214]["name"]) == "resource_name_214"
    assert str(resource_conf[215]["name"]) == "resource_name_215"

    # --- activities metadata + prefab strings
    activities: dict[str, dict] = {}
    for aid in ACTIVITY_IDS:
        row = prefab.get(aid) or prefab.get(str(aid))
        assert isinstance(row, dict), aid
        assert _int(row["activity_type"]) == ACTIVITY_TYPE
        assert [_int(x) for x in row["duration"]] == [259200, 0]
        name_key, desc_key = str(row["activity_name"]), str(row["calendar_desc"])
        name_en, desc_en = lang.get(name_key), lang.get(desc_key)
        assert name_en and desc_en, (aid, name_key, desc_key)
        activities[str(aid)] = {
            "id": aid, "activity_type": ACTIVITY_TYPE,
            "name_key": name_key, "name_en": name_en,
            "desc_key": desc_key, "desc_en": desc_en,
            "priority": _int(row.get("priority")),
            "main_icon_id": _int(row.get("main_icon_id")),
            "calendar_color": str(row.get("calendar_color") or ""),
            "activity_icon": str(row.get("activity_icon") or ""),
            "func_des": _int(row.get("func_des")),
            "duration": [_int(x) for x in row["duration"]],
            "calendar_show_rule": _int(row.get("calendar_show_rule")),
            "calendar_show_reward": [_int(x) for x in (row.get("calendar_show_reward") or [])],
            "slogan": str(row.get("slogan") or ""),
        }
    assert activities["2911001"]["name_en"] == "Christmas Fantasia"
    assert activities["2911002"]["name_en"] == "Marvelous Fantasia"
    assert activities["2911003"]["name_en"] == "Marvelous Fantasia"
    assert all(a["desc_en"] == "Harness your insight and imagination for bountiful rewards."
               for a in activities.values())
    assert activities["2911001"]["priority"] == 993 and activities["2911002"]["priority"] == 996
    assert activities["2911001"]["main_icon_id"] == 310 and activities["2911002"]["main_icon_id"] == 123
    assert activities["2911001"]["calendar_color"] == "calendar_bg_006"
    assert activities["2911001"]["calendar_show_reward"] == [500220, 620151, 101]
    assert activities["2911002"]["calendar_show_reward"] == [500220, 306505, 101]
    assert all(a["calendar_show_rule"] == 2 for a in activities.values())

    # --- piles (20 ids, 156 layer rows)
    piles_raw = _parse_cfg("three_tiles_pile")["slot2"]
    assert len(piles_raw) == 156
    piles: dict[str, list[list[list[int]]]] = {}
    p_by: dict[int, list[dict]] = defaultdict(list)
    for row in piles_raw:
        p_by[_int(row["id"])].append(row)
    assert sorted(p_by) == list(range(1, 21))
    pile_layers: dict[int, list[int]] = {}
    for pid in sorted(p_by):
        rows = sorted(p_by[pid], key=lambda r: _int(r["layer"]))
        assert [_int(r["layer"]) for r in rows] == list(range(1, len(rows) + 1)), pid
        layers_out: list[list[list[int]]] = []
        for r in rows:
            c = r.get("coordinate") or []
            assert len(c) % 2 == 0 and len(c) > 0, (pid, r["layer"])
            pts = []
            seen_in_layer = set()
            for i in range(0, len(c), 2):
                x, y = _int(c[i]), _int(c[i + 1])
                assert (x, y) not in seen_in_layer, (pid, r["layer"], x, y)
                assert 0 <= x <= 20 and 0 <= y <= 20, (pid, x, y)
                pts.append([x, y])
                seen_in_layer.add((x, y))
            layers_out.append(pts)
        piles[str(pid)] = layers_out
        pile_layers[pid] = [len(layer) for layer in layers_out]

    # --- cards (23)
    cards_raw = _parse_cfg("three_tiles_card")["slot1"]
    assert len(cards_raw) == 23
    cards = [{"card_id": i + 1, "icon": str(r.get("icon") or "")} for i, r in enumerate(cards_raw)]
    assert all(c["icon"].startswith("christmas_icon_icecube_") for c in cards)

    # --- level rows (63) + BuildMeta defaults
    levels_raw = _parse_cfg("three_tiles_level")["slot2"]
    assert len(levels_raw) == 63
    levels: dict[str, dict] = {}
    counts_by_activity = Counter()
    for idx, row in enumerate(levels_raw, 1):
        aid = _int(row["activity_id"])
        assert aid in ACTIVITY_IDS
        assert idx == ACTIVE_LEVEL_OFFSETS[aid] + counts_by_activity[aid] + 1
        counts_by_activity[aid] += 1
        pid = _int(row["cards_pile"])
        assert 1 <= pid <= 20
        cc = [_int(x) for x in (row.get("countable_cards") or [])]
        assert len(cc) in (0, 2) and all(0 <= x <= 20 for x in cc)
        # compute generated board position counts and validate totals
        pos: dict[int, set] = {li + 1: set() for li in range(len(piles[str(pid)]))}
        for li, layer in enumerate(piles[str(pid)], 1):
            for x, y in layer:
                pos[li].add((int(x), int(y)))
        for ci, cnt in enumerate(cc, 1):
            cp = grid["countable_pos"][ci - 1]
            for layer in range(1, cnt + 1):
                pos.setdefault(layer, set()).add((_int(cp["x"]), _int(cp["y"])))
        groups = _pairs(row.get("cards_group"))
        assert groups and all(1 <= iid <= 23 and cnt > 0 and cnt % 3 == 0 for iid, cnt in groups), (idx, groups)
        board_total = sum(len(v) for v in pos.values())
        assert board_total == sum(cnt for _, cnt in groups), (idx, board_total, groups)
        assert len({iid for iid, _ in groups}) == len(groups), (idx, groups)
        free_items = _pairs(row.get("free_items"))
        assert all(iid in (ITEM_MOVE, ITEM_BACK, ITEM_REFRESH) and cnt > 0 for iid, cnt in free_items), (idx, free_items)
        cost = [_int(x) for x in (row.get("challenge_cost") or [])]
        assert cost == [_int(cfgs[aid]["recover_res"]), 1], (idx, cost)
        reward = _pairs(row.get("reward"))
        assert reward, idx
        prev = [_int(x) for x in (row.get("previous_level") or [])]
        nxt = _int(row["next_level"])
        lo = ACTIVE_LEVEL_OFFSETS[aid] + 1
        hi = ACTIVE_LEVEL_OFFSETS[aid] + 21
        assert lo <= nxt <= hi, (idx, nxt)
        assert all(lo <= p <= hi for p in prev), (idx, prev)
        levels[str(idx)] = {
            "index": idx, "activity_id": aid, "cards_pile": pid,
            "next_level": nxt, "previous_level": prev,
            "is_repeat": _int(row["is_repeat"]), "name_type": _int(row["name_type"]),
            "countable_cards": cc, "free_items": free_items,
            "challenge_cost": cost, "reward": reward,
            "cards_group": groups, "bgm": str(row.get("bgm") or ""),
        }
    assert counts_by_activity == {2911001: 21, 2911002: 21, 2911003: 21}
    # first levels and cycles
    assert levels["1"]["previous_level"] == [] and levels["1"]["next_level"] == 2
    assert levels["22"]["previous_level"] == [] and levels["22"]["activity_id"] == 2911002
    assert levels["43"]["previous_level"] == [] and levels["43"]["activity_id"] == 2911003
    assert levels["20"]["next_level"] == 16 and levels["21"]["next_level"] == 21 and levels["21"]["name_type"] == 1
    assert levels["41"]["next_level"] == 37 and levels["42"]["next_level"] == 42 and levels["42"]["name_type"] == 1
    assert levels["62"]["next_level"] == 58 and levels["63"]["next_level"] == 63 and levels["63"]["name_type"] == 1
    assert levels["1"]["reward"] == [[ITEM_MOVE, 1], [ITEM_BACK, 1], [ITEM_REFRESH, 1]]
    assert levels["1"]["free_items"] == [] and levels["6"]["free_items"] == [[ITEM_REFRESH, 1]]
    assert levels["7"]["free_items"] == [[ITEM_MOVE, 1]]
    assert levels["8"]["free_items"] == [[ITEM_MOVE, 1], [ITEM_BACK, 1], [ITEM_REFRESH, 1]]
    assert levels["20"]["cards_pile"] == 20 and levels["20"]["countable_cards"] == [7, 7]
    assert levels["2"]["reward"] == [[101, 10], [200102, 10], [100092, 10]]
    assert levels["16"]["reward"] == [[101, 100], [200103, 3], [100092, 10]]

    # --- progress rewards (24 = 3 x 8 with BuildMeta default row 20)
    prog_raw = _parse_cfg("three_tiles_progress_reward")["slot2"]
    assert len(prog_raw) == 24
    prog_by: dict[int, list[dict]] = defaultdict(list)
    for row in prog_raw:
        aid = _int(row["activity_id"])
        assert aid in ACTIVITY_IDS
        prog_by[aid].append({"progress": _int(row["progress"]),
                             "special_reward": _int(row["special_reward"]),
                             "reward": _pairs(row.get("reward"))})
    thresholds = [1, 3, 5, 10, 15, 16, 18, 20]
    expect_prog = [
        (1, 0, [[100003, 1], [200102, 12]]),
        (3, 0, [[ITEM_BACK, 1], [200102, 24]]),
        (5, 0, [[ITEM_REFRESH, 1], [200103, 5]]),
        (10, 0, [[ITEM_MOVE, 1], [200103, 7]]),
        (15, 1, [[306505, 1], [500220, 2]]),
        (16, 0, [[500220, 2], [500240, 2]]),
        (18, 0, [[500220, 3], [500240, 3]]),
        (20, 0, [[500220, 3], [500240, 5]]),
    ]
    for aid in ACTIVITY_IDS:
        rows = prog_by[aid]
        assert [r["progress"] for r in rows] == thresholds, (aid, rows)
        assert [(r["progress"], r["special_reward"], r["reward"]) for r in rows] == expect_prog, aid

    # --- rank rewards (16 = 2 groups x 8 brackets)
    rank_raw = _parse_cfg("three_tiles_rank_reward")["slot2"]
    assert len(rank_raw) == 16
    rank_rewards: dict[str, list[dict]] = {"1": [], "2": []}
    for row in rank_raw:
        grp = _int(row["rank_group"])
        rk = [_int(x) for x in (row.get("rank") or [])]
        rw = _pairs(row.get("reward"))
        assert grp in (1, 2) and rk and len(rw) > 0
        rank_rewards[str(grp)].append({"rank": rk, "reward": rw})
    brackets = [[1], [2], [3], [4, 5], [6, 10], [11, 25], [26, 50], [51, 200]]
    for grp in ("1", "2"):
        assert [r["rank"] for r in rank_rewards[grp]] == brackets, grp
    r1_rewards = [
        [[500220, 20], [117, 600], [101, 5000], [200103, 10], [200303, 10]],
        [[500220, 12], [117, 500], [101, 3000], [200103, 7], [200303, 7]],
        [[500220, 10], [117, 400], [101, 2000], [200103, 6], [200303, 6]],
        [[500220, 8], [117, 350], [101, 1500], [200103, 5], [200303, 5]],
        [[500220, 5], [117, 300], [101, 1000], [200103, 4], [200303, 4]],
        [[117, 250], [101, 600], [200103, 3], [200303, 3]],
        [[117, 200], [101, 400], [200103, 2], [200303, 2]],
        [[117, 150], [101, 200], [200103, 1], [200303, 1]],
    ]
    for grp in ("1", "2"):
        assert [r["reward"] for r in rank_rewards[grp]] == r1_rewards, grp

    # --- gift packs (21 rows = 3 activities x 7 server-day/furnace brackets)
    gift_raw = _parse_cfg("three_tiles_gift")["slot2"]
    assert len(gift_raw) == 21
    gift_by: dict[int, list[dict]] = defaultdict(list)
    all_gift_ids: set[int] = set()
    for row in gift_raw:
        aid = _int(row["activity_id"])
        c1 = [_int(x) for x in (row.get("condition_1") or [])]
        c2 = [_int(x) for x in (row.get("condition_2") or [])]
        gg = [_int(x) for x in (row.get("gift_group") or [])]
        assert aid in ACTIVITY_IDS and len(c1) == 2 and len(gg) == 3
        gift_by[aid].append({"condition_1": c1, "condition_2": c2, "gift_group": gg})
        all_gift_ids.update(gg)
    assert sorted(all_gift_ids) == list(range(300093, 300114)), sorted(all_gift_ids)
    exp_gifts = [
        ([1, 69], [1, 0], [300095, 300093, 300094]),
        ([70, 99999], [25, 0, 29], [300098, 300096, 300097]),
        ([70, 147], [1, 30], [300101, 300099, 300100]),
        ([148, 224], [1, 30], [300104, 300102, 300103]),
        ([225, 322], [1, 30], [300107, 300105, 300106]),
        ([323, 483], [1, 30], [300110, 300108, 300109]),
        ([484, 99999], [1, 30], [300113, 300111, 300112]),
    ]
    for aid in ACTIVITY_IDS:
        rows = gift_by[aid]
        assert [(r["condition_1"], r["condition_2"], r["gift_group"]) for r in rows] == exp_gifts, aid

    # --- task groups + basic_task_config
    tg_raw = _parse_cfg("three_tiles_task_group")["slot0"]
    tg = {_int(r["task_group"]): [_int(x) for x in r["task_list"]] for r in tg_raw}
    assert sorted(tg) == list(range(101, 111))
    assert [tg[g] for g in TASK_GROUPS] == [[1314006], [1314007], [1314008], [1314009], [1314010]]
    assert [tg[g] for g in INACTIVE_TASK_GROUPS] == [[1314001], [1314002], [1314003], [1314004], [1314005]]
    tasks_refs = _parse_cfg("basic_task_config")
    task_map = None
    for v in tasks_refs.values():
        if isinstance(v, dict) and 1314001 in v:
            task_map = v
            break
    assert task_map is not None
    tasks: dict[str, dict] = {}
    for g in TASK_GROUPS + INACTIVE_TASK_GROUPS:
        for tid in tg[g]:
            row = task_map.get(tid) or task_map.get(str(tid))
            assert isinstance(row, dict), tid
            rw = _pairs(row.get("reward"))
            des_key = str(row.get("des") or "")
            tasks[str(tid)] = {
                "id": tid, "task_type": _int(row["task_type"]), "category": _int(row["category"]),
                "num": max(1, _int(row.get("num"), 1)), "des_key": des_key,
                "des_en": lang.get(des_key) or "", "reward": rw,
                "jump": [_int(x) for x in (row.get("jump") or [])],
                "rule": _int(row.get("rule")), "task_group": g,
                "active": g in TASK_GROUPS,
            }
    active_tasks = [str(tg[g][0]) for g in TASK_GROUPS]
    assert [tasks[t]["task_type"] for t in active_tasks] == [172, 171, 171, 171, 173]
    assert [tasks[t]["num"] for t in active_tasks] == [1, 90, 180, 360, 5]
    assert [tasks[t]["reward"] for t in active_tasks] == [
        [[100003, 2], [200302, 5]], [[100003, 3], [200302, 10]],
        [[100003, 5], [200302, 20]], [[100004, 1], [117, 20]], [[500240, 1], [117, 30]]]
    assert all(tasks[t]["category"] == 18 for t in active_tasks)
    assert tasks["1314006"]["des_en"] == "Challenge %{n1} stage(s)"
    assert tasks["1314007"]["des_en"] == "Eliminate %{n1} tiles"
    assert tasks["1314010"]["des_en"] == "Use any item %{n1} times"
    assert tasks["1314001"]["task_type"] == 172 and tasks["1314001"]["active"] is False
    assert [tasks[t]["task_type"] for t in ("1314001", "1314002", "1314003", "1314004", "1314005")] == [172, 171, 171, 171, 173]

    # --- strings
    strings: dict[str, str] = {}
    for pre in ("threetiles_ui_", "threetiles_desc_", "threetiles_tips_", "threetiles_task_desc_",
                "threetiles_name_", "threetiles_btn_", "threetiles_rule_", "threetiles_faq_"):
        for i in range(1, 140):
            for key in (pre + str(i), pre + "%02d" % i):
                v = lang.get(key)
                if v is not None:
                    strings[key] = v
    assert len(strings) == 63, len(strings)
    assert strings["threetiles_desc_01"].startswith("1. Tap the topmost tile")
    assert "three tiles with the same pattern" in strings["threetiles_desc_01"]
    assert "Each challenge costs 1 Marvel Power, and 1 is restored every 2 hours" in strings["threetiles_desc_01"]
    assert "Ranking rewards will be given to the top 200 Chiefs" in strings["threetiles_desc_02"]
    assert strings["threetiles_desc_04"].startswith("The result of this challenge will not be counted")
    assert strings["threetiles_desc_05"].startswith("The event has ended")
    assert "The elimination zone is full" in strings["threetiles_desc_06"]
    assert strings["threetiles_desc_08"].startswith("Cancel the current challenge")
    assert "Christmas Fantasia" in strings["threetiles_desc_09"]
    assert "Marvelous Fantasia" in strings["threetiles_desc_14"]
    assert strings["threetiles_ui_01"] == "Christmas Fantasia"
    assert strings["threetiles_name_02"] == "Marvelous Fantasia"
    assert strings["threetiles_ui_34"] == "The Grand Challenge"
    assert strings["threetiles_tips_03"].startswith("Free items obtained")
    assert strings["threetiles_task_desc_04"] == "Storage Zone can only stack up to 4 layers"

    # --- errors + protocols
    et = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    found = {m.group(2): int(m.group(3)) for m in
             re.finditer(r"(err_three_tiles_([A-Za-z0-9_]+))\s*=\s*(\d+)", et)}
    assert {k: v for k, v in found.items() if 12001 <= v <= 12022} == {v: k for k, v in ERRORS.items()}, found
    for code, name in GENERIC_ERRORS.items():
        assert re.search(r"err_%s\s*=\s*%d" % (name, code), et), (code, name)
    for name, tag in PROTOCOLS.items():
        assert ("\t%s\t%d\n" % (name, tag)) in (ROOT / "tools" / "refsproto" / "protocols.tsv").read_text("utf-8"), (name, tag)

    # --- mail config
    mails = {}
    for mid in (10166, 10167, 10191):
        mails[str(mid)] = _mail_row(mid)
    assert mails["10166"] == {"life": 604800, "sub_type": 166}
    assert mails["10167"] == {"life": 604800, "sub_type": 167}
    assert mails["10191"] == {"life": 604800, "sub_type": 191}

    # --- item / resource names
    item_cfg = _parse_cfg("item_config")["slot2"]
    used_ids = {ITEM_MOVE, ITEM_BACK, ITEM_REFRESH, 620151, 306505, 100003, 100004, 100092,
                200102, 200103, 200302, 200303, 500220, 500240, 101, 117, 214, 215}
    for rws in rank_rewards.values():
        for r in rws:
            used_ids.update(p[0] for p in r["reward"])
    for rows in prog_by.values():
        for r in rows:
            used_ids.update(p[0] for p in r["reward"])
    for lv in levels.values():
        used_ids.update(p[0] for p in lv["reward"])
        used_ids.update(p[0] for p in lv["free_items"])
    for t in tasks.values():
        used_ids.update(p[0] for p in t["reward"])
    item_names = {}
    for iid in sorted(used_ids):
        row = resource_conf.get(iid) or resource_conf.get(str(iid))
        nk, en = "", ""
        if isinstance(row, dict) and row.get("name"):
            nk = str(row["name"])
            en = lang.get(nk) or ""
        if not en:
            row = item_cfg.get(iid) or item_cfg.get(str(iid)) or {}
            nk, en = _item_name(row, lang)
        assert en and not en.startswith(("item_name_", "resource_name_")), (iid, nk, en)
        item_names[str(iid)] = {"name_key": nk, "name_en": en,
                                "source": "resource_conf" if isinstance(resource_conf.get(iid), dict) else "item_config"}
    assert item_names["214"]["name_en"] == "Marvelous Bell"
    assert item_names["215"]["name_en"] == "Marvelous Cocoa"
    assert item_names["620154"]["name_en"] == "Marvelous Tile: Remove"
    assert item_names["620155"]["name_en"] == "Marvelous Tile: Withdraw"
    assert item_names["620156"]["name_en"] == "Marvelous Tile: Reconstruct"
    assert item_names["100003"]["name_en"] == "100 Gems"
    assert item_names["100004"]["name_en"] == "1,000 Gems"
    assert item_names["620151"]["name_en"] == "Wintertide Trophies"
    assert item_names["101"]["name_en"] == "Gems" and item_names["117"]["name_en"] == "Skin Token"
    assert item_names["306505"]["name_en"] == "Action Emote: Where are we?"

    # --- activity assembled config
    for aid in ACTIVITY_IDS:
        cfg = cfgs[aid]
        lo = ACTIVE_LEVEL_OFFSETS[aid] + 1
        hi = lo + 20
        act = activities[str(aid)]
        act["config"] = {
            "activity_id": aid, "task_groups": [_int(x) for x in cfg["task_groups"]],
            "recover_res": _int(cfg["recover_res"]),
            "recover_res_initial": [_int(x) for x in cfg["recover_res_initial"]],
            "max_stage": [_int(x) for x in cfg["max_stage"]],
            "rank_reward_group": _int(cfg["rank_reward_group"]),
            "reward_mail": _int(cfg["reward_mail"]), "rank_reward_mail": _int(cfg["rank_reward_mail"]),
            "reward_group_name": str(cfg["reward_group_name"]),
            "task_icon": str(cfg["task_icon"]), "frame_color": [_int(x) for x in cfg["frame_color"]],
            "active_num": _int(cfg["active_num"]), "active_num_min": _int(cfg["active_num_min"]),
            "rank_reward_show": [_int(x) for x in cfg["rank_reward_show"]],
        }
        act["first_level"] = lo
        act["final_level"] = hi
        act["levels"] = list(range(lo, hi + 1))
        act["progress_rewards"] = copy.deepcopy(prog_by[aid])
        act["rank_reward_group"] = _int(cfg["rank_reward_group"])
        act["gifts"] = copy.deepcopy(gift_by[aid])
        act["tasks"] = [str(tg[g][0]) for g in cfg["task_groups"]]
        act["texts"] = {
            "unclaimed": strings["threetiles_desc_09"] if aid == 2911001 else strings["threetiles_desc_14"],
            "milestone_reissue": strings["threetiles_desc_03"] if aid == 2911001 else strings["threetiles_desc_13"],
            "grand_challenge": strings["threetiles_ui_34"],
            "unranked": strings["threetiles_ui_07"],
        }
        act["mail"] = {
            "milestone_mail": _int(cfg["reward_mail"]),
            "rank_mail": _int(cfg["rank_reward_mail"]),
            "milestone": copy.deepcopy(mails[str(_int(cfg["reward_mail"]))]),
            "rank": copy.deepcopy(mails[str(_int(cfg["rank_reward_mail"]))]),
        }
        assert act["config"]["max_stage"][1] == hi
        assert act["config"]["recover_res_initial"] == [act["config"]["recover_res"], INITIAL_COUNT]

    schedule = {
        "cycle_days": 28, "offset_days": 17, "active_days": 3,
        "variants": ACTIVITY_IDS, "estimated": True,
        "rule": "28-day cycle anchored to natural account opening UTC midnight; offset 17 "
                "-> active server cycle days 18..20 (3 days = 259200 s prefab duration, no "
                "grace/display phase); variant = cycle_index % 3 -> 2911001 (cycle 0), "
                "2911002 (cycle 1), 2911003 (cycle 2), repeating every 84 days.  Single-player "
                "local ranking: progress >= 1 -> rank 1; gift bracket from elapsed server day "
                "pair condition_1 plus LockCondition condition_2 (Furnace thresholds).",
    }

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2911001..2911003], three_tiles_config, "
                      "three_tiles_level (63), three_tiles_pile (156), three_tiles_card (23), "
                      "three_tiles_gift (21), three_tiles_progress_reward (24), three_tiles_rank_reward "
                      "(16), three_tiles_task_group (10), systemconfig.three_tiles, recover_attr_conf, "
                      "resource_conf, basic_task_config (1314001..1314010), mail_conf, item_config, "
                      "English language table, ThreeTilesCtrl/Read/Helper/View/StartView/FailView/"
                      "EndSuccessPopupView/EndFailPopupView/RankView/GiftView/GiftItem/SubPanel, "
                      "LockConditionHelper, game_proto_errcode",
            "generator": "tools/gen_three_tiles_config.py",
            "feature": "Three Tiles / Christmas Fantasia & Marvelous Fantasia (activity_type 2911, "
                       "2911001..2911003)",
            "protocols": PROTOCOLS,
            "errors": {str(k): v for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): v for k, v in sorted(GENERIC_ERRORS.items())},
            "estimated": {
                "schedule": schedule,
                "level_generation": "client config defines positions (pile + countable_pos) and card "
                                    "multiset (cards_group) but no shuffle/layout RNG; server shuffles "
                                    "triple blocks and within-layer click order to guarantee a solvable "
                                    "board (higher layers always clickable first; three same card ids "
                                    "per triple).",
                "grand_challenge": "levels 20/41/62 config next_level loops to 16/37/58; the final "
                                   "level 21/42/63 (name_type=1 'The Grand Challenge', next_level self) "
                                   "is routed once on the first clear of 20/41/62 when the final level "
                                   "has not been passed yet; later pre-final clears use config next_level.",
                "reward_card": "settlement reward_card maps card id -> number of triples eliminated "
                               "(reward times); clear_card_nums is eliminated tiles.",
                "rank": "single real account only (no fake players): progress >= 1 -> local personal "
                        "rank 1 (top 200 eligible per desc_02), progress 0 -> unranked (-1); rank 1 "
                        "reward mailed at event end; active_num/active_num_min bracket sizing ignored.",
                "gift_groups": "condition_1 is an elapsed server-day pair [min,max]; condition_2 is a "
                               "LockCondition array (1=Stove >=v, 25=StoveLevelRange min..max, "
                               "70=NotInTheScene always true). Gifts require payment/gift endpoints "
                               "and are only advertised via gift_group_arr.",
                "expiry_mail": "unclaimed milestone rewards + completed-unclaimed task rewards are "
                               "combined into one mail using reward_mail (10166/10191); rank 1 reward "
                               "uses rank_reward_mail 10167; mail bodies use threetiles_desc_09/14.",
                "recover_initial": "at each new activity cycle the event recover resource (214/215) is "
                                   "topped up to the configured initial 6 when below 6; recovery 1 per "
                                   "7200 s up to max 10 uses recover_attr_conf BuildMeta defaults; "
                                   "resources mirror stays in sync with data['recover'].",
            },
            "mechanics": {
                "click_gray": "req_three_tiles_level_click_gray {id, layer, key}: requires level in "
                              "progress (12005), existing tile (12021), not covered by any tile in a "
                              "higher layer within dx,dy in [-1,1] (12010), elimination zone < 7 "
                              "(12017). Tile moves to select_data grouped after the last same id, "
                              "index + 1, appended to back_data; three same ids auto-eliminate "
                              "(select entries removed, back_data cleared, cleared triples +1, "
                              "clear_card_nums +3, task 171 +3). Board empty + select empty -> "
                              "settlement result 1.",
                "use_item": "req_three_tiles_level_use_item {id, item_id}: 620154 Remove (first up "
                            "to 3 select tiles moved to storage back_pos keys in the first layer "
                            "lacking each key, new layer appended if needed; rejected 12013 when "
                            "select empty, 12020 when layer 4 already has a back_pos key = storage "
                            "zone max 4 layers), 620155 Withdraw (last back_data tile returns to its "
                            "original layer/key, removed from select_data; 12014 when empty), 620156 "
                            "Reconstruct (reshuffles board card ids in place, keeps select_data, "
                            "clears back_data, pushes notify_three_tiles_level_info; 12015 when "
                            "board empty).  Free uses from level free_items first; afterwards one "
                            "backpack item is consumed (12011 if none); use_free_items[item_id] "
                            "increments on every use; task 173 +1.  Unknown item -> 12011.",
                "start": "req_three_tiles_start_level {id, level}: 12006 unknown level, 12009 level "
                         "in progress, 12007 previous_level not passed / non-current challenge "
                         "level, 12022 not enough recover resource or other start error, 12008 "
                         "generation failure.  Consumes recover_res x1 (resources + recover entity + "
                         "push resource del / recover update), task 172 +1, generates board, clears "
                         "select/back/use_free/cleared.",
                "over_level": "req_three_tiles_over_level {id}: requires level in progress else "
                              "12005; clears the level attempt, pushes notify_three_tiles_level_"
                              "settlement result 2 (fail) keeping progress and challenge_level; "
                              "entry cost is not refunded.",
                "progress_reward": "req_three_tiles_get_progress_reward {id, progress}: 12004 not "
                                   "a configured threshold, 12003 already received, 12002 progress "
                                   "not enough; grants reward pairs via experts._grant_pairs.",
                "task_reward": "req_three_tiles_get_quest_reward {id, quest_id}: active task group "
                               "only, complete + unclaimed else 3503; grants pair reward, marks "
                               "task_finishs[quest_id]=True.",
                "rank_info": "req_three_tiles_get_rank_info {id}: returns list_data of rank_data "
                             "entries (rank_type 1, rank 1, totoal_num 1, value [progress, ts]), "
                             "self_rank 1 and self_rank_data when progress >= 1 else empty list, "
                             "self_rank -1 and zero self_rank_data.",
                "end": "tick after end_ts settles an in-progress level result 3 (ActOver) and "
                       "refunds the entry cost via ret_item; archives current to history with "
                       "three_tiles_expire audit; mails unclaimed milestone/task rewards and rank "
                       "reward.  Remaining recover resource tokens stay in data['recover'] and "
                       "continue recovering.",
            },
        },
        "schedule": schedule,
        "system": {
            "activity_type": ACTIVITY_TYPE, "activity_ids": ACTIVITY_IDS,
            "duration": [259200, 0], "max_progress": 998,
            "grid": grid, "max_select": MAX_SELECT,
            "items": {"move": ITEM_MOVE, "back": ITEM_BACK, "refresh": ITEM_REFRESH},
            "recover": {
                "resources": RECOVER_IDS, "initial_count": INITIAL_COUNT,
                "attr_conf": {"214": recover_conf[214], "215": recover_conf[215]},
                "defaults": {"max": 10, "cd": 7200, "recover": 1},
                "names": {"214": item_names["214"]["name_en"], "215": item_names["215"]["name_en"]},
            },
            "task_groups": {str(k): v for k, v in sorted(tg.items())},
            "errors": {str(k): {"name": v, "code": k} for k, v in sorted(ERRORS.items())},
            "generic_errors": {str(k): {"name": v, "code": k} for k, v in sorted(GENERIC_ERRORS.items())},
            "protocols": PROTOCOLS, "mail": mails,
            "strings": strings,
        },
        "activities": activities,
        "levels": levels,
        "piles": piles,
        "cards": cards,
        "progress_rewards": {str(aid): copy.deepcopy(prog_by[aid]) for aid in ACTIVITY_IDS},
        "rank_rewards": rank_rewards,
        "gifts": {str(aid): copy.deepcopy(gift_by[aid]) for aid in ACTIVITY_IDS},
        "tasks": tasks,
        "item_names": item_names,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print(" activities", len(activities), "levels", len(levels), "piles", len(piles),
          "cards", len(cards), "tasks", len(tasks), "items", len(item_names),
          "strings", len(strings), "errors", len(ERRORS) + len(GENERIC_ERRORS),
          "protocols", len(PROTOCOLS))
    print(" progress rows", sum(len(v) for v in prog_by.values()),
          "rank rows", sum(len(v) for v in rank_rewards.values()),
          "gift rows", sum(len(v) for v in gift_by.values()))


if __name__ == "__main__":
    main()
