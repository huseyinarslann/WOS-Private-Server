"""Generate tools/target_integral_config.json from client v1.35.46 configs.

Target Integral / Development events (activity_type 2400, "2-day solo growth
events"): activity_prefab ids 2400001..2400016 and 2400018 (17 activities; no
prefab for 2400017).

Client sources:
  * activity_prefab[2400001..2400016, 2400018]: activity_type 2400,
    duration [172800, 0] = 2 days, priority 995, banner/icon/calendar fields,
    calendar_show_rule 1.  Localized names/descriptions resolved from the
    English client language table (game_languages_local_bin_en.ljbc):
      2400001 Plan your City / 2400002 Working Overtime / 2400003 Power Up /
      2400004 Defeat nearby beasts / 2400005 Brothers in Arms /
      2400006 Develop new tech / 2400007 War Preparation /
      2400008 City Development / 2400009 Grow your heroes /
      2400010 Stand of Arms / 2400011+2400012 Armament Competition /
      2400013+2400014 Officer Project / 2400015 Grow your heroes /
      2400016 Defeat nearby beasts / 2400018 Brothers in Arms.
  * target_activity_conf (raw list of 37 rows, BuildMeta defaults):
    warzone_day variants (1, 50, 113, 176, 225, 281, 323, 701), rewards group
    (1..18), rank_reward_limit, login_preview, integral task ids, show_reward,
    jump.  `conf_idx` keeps the 1-based raw index expected by the client
    (proto act_conf_id -> target_activity_conf[act_conf_id]).
  * target_integral_reward (218 raw rows, BuildMeta defaults): group 1..18,
    center_lv Furnace tier (max center_lv <= Furnace level), sort order,
    integral threshold, flat reward pairs.  `idx` is the 1-based raw index
    sent in target_integral_info.reward_conf_idx.
  * integral_activity_conf (BuildMeta defaults): 65 unique task ids referenced
    by the 37 activity rows; task_type/category/condition/num/reward/jump and
    localized integral_task_desc_N text.  Scoring: cumulative quantity x
    reward / num; description text confirms rates (e.g. 1 per Building/Tech
    power, 1 per minute of speedups, 15/50/125 per Rare/Epic/Mythic shard,
    800 per Essence Stone, 50 Hardened Alloy -> 28 or 216 points).
  * target_rank_reward (144 rows, 8 rank bands per stage 2400001..2400018;
    stage 2400017 has no prefab and is kept raw): ranking_floor..ranking ->
    rank_reward pairs, mailed at activity end for rank 1 when integral >=
    rank_reward_limit.
  * systemconfig.target_activity: rank_mail_id 10293, reward_mail_id 10010,
    mail_rank_num 10, foreshow_open_condition [1, 7] (Furnace >= 7),
    login_foreshow_activity_id [2400005, 2400018].
  * proto: req_target_integral_get_reward 10251 {id, stage} -> {code};
    req_target_integral_rank 10252 {id, all} -> {code, rank, rank_data,
    all_rank_data}; notify_target_integral_info 10281 {info};
    notify_target_integral_prepared 10282 {info};
    notify_target_integral_preview 10283 {id, start_ts};
    notify_target_integral_change_integral 10284 {id, integral};
    target_integral_info {id, start_ts, end_ts, integral,
    received[{id,value}], reward_conf_idx[], act_conf_id}.
  * errcodes: 8001 already_get, 8002 stage_reward_not_exist,
    8003 conf_not_exist, 8004 not_enough, 51 item_not_enough, 3503 generic.
  * item metadata for scoring hooks: hero shard item_type 1/2/3 =
    Rare/Epic/Mythic (500000..500249), exclusive widgets
    hero_gear_advanced_config.exclusive[*].cost_id, expert sigils item_type 6
    (except Common Sigil 570000), speedup item minutes/use_type from
    mobilization_config.speedups (3 construction, 4 training, 5 research,
    7 healing, 43 learning; use_type 6 general does not match type-specific
    tasks, Gem speedups excluded).

Schedule (ESTIMATED): 2-day slots anchored to the natural account's opening
UTC midnight; 17-activity rotation in config id order:
  2400001, 2400002, 2400003, 2400004, 2400005, 2400006, 2400007, 2400008,
  2400009, 2400010, 2400011, 2400013, 2400012, 2400014, 2400015, 2400016,
  2400018
(34-day cycle, every activity active for 2 days once per cycle).  Official
client config only has duration 2 days and warzone_day variants; exact
calendar days are not in the config (web guides: every two weeks, same order;
young-state days unconfirmed), so the rotation is explicitly estimated.
Preview (login_preview variants) is pushed once when the next slot starts
within 24h and Furnace >= 7 (estimated lead time).

Run:  python -X utf8 tools/gen_target_integral_config.py
"""
from __future__ import annotations

import bisect
import copy
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
OUT = ROOT / "tools" / "target_integral_config.json"
ACTIVITY_IDS = list(range(2400001, 2400017)) + [2400018]
CYCLE = [2400001, 2400002, 2400003, 2400004, 2400005, 2400006, 2400007,
         2400008, 2400009, 2400010, 2400011, 2400013, 2400012, 2400014,
         2400015, 2400016, 2400018]
SLOT_SECONDS = 172800


class LangEn:
    """English client language table lookup (FNV-1a sorted hash -> SDBM check).

    The .ljbc string is a CFGS binary table: 24-byte header, hash entries
    (fnv1a(key), sdbm(key)) sorted by fnv1a, offset array (n+1 u32), string
    data.  The array index links the hash entry to the string index.
    """

    def __init__(self) -> None:
        raw = (ROOT / "research" / "luachunks" /
               "game_languages_local_bin_en.ljbc").read_bytes()
        off = raw.find(b"CFGS")
        if off < 0:
            raise RuntimeError("language table CFGS magic missing")
        b = raw[off:]
        self.n = struct.unpack_from("<I", b, 8)[0]
        hb, ob, sb = 32, 295752, struct.unpack_from("<I", b, 20)[0]
        # offsets start at header field 16 (295752), string data at field 20
        ob = struct.unpack_from("<I", b, 16)[0]
        self.entries = [struct.unpack_from("<II", b, hb + 8 * i)
                        for i in range(self.n)]
        self.firsts = [a for a, _ in self.entries]
        self.offsets = [struct.unpack_from("<I", b, ob + 4 * i)[0]
                        for i in range(self.n + 1)]
        self.strings = [b[sb + self.offsets[i]:sb + self.offsets[i + 1]]
                        .decode("utf-8", "replace") for i in range(self.n)]
        self.cache: dict[str, str | None] = {}

    @staticmethod
    def fnv(s: str) -> int:
        h = 2166136261
        for c in s.encode("utf-8"):
            h = ((h ^ c) * 16777619) & 0xFFFFFFFF
        return h

    @staticmethod
    def sdbm(s: str) -> int:
        h = 0
        for c in s.encode("utf-8"):
            h = (c + (h << 6) + (h << 16) - h) & 0xFFFFFFFF
        return h

    def get(self, key: str) -> str | None:
        if key in self.cache:
            return self.cache[key]
        h = self.fnv(key)
        i = bisect.bisect_left(self.firsts, h)
        val = None
        if i < self.n and self.firsts[i] == h and self.entries[i][1] == self.sdbm(key):
            val = self.strings[i]
        self.cache[key] = val
        return val


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def _pairs(flat) -> list[list[int]]:
    return G.pairs(flat)


def _system_table(key: str) -> dict:
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    p = text.find("{")
    root = G._parse_table_value(text[p + 1:G._balanced(text, p)], {})
    return root.get(key) or {}


def _kind(task: dict) -> str:
    tt = _int(task.get("task_type"))
    cond = [int(x) for x in (task.get("condition") or [])]
    if tt == 125:
        return "building_power" if cond[-1] == 5 else ("tech_power" if cond[-1] == 4 else "power_other")
    if tt == 133:
        return {1: "speedup_construction", 2: "speedup_research", 3: "speedup_training",
                4: "speedup_healing", 5: "speedup_expert_learning"}.get(
                    cond[1] if len(cond) > 1 else 0, "speedup_other")
    if tt == 158:
        return "troop_power"
    if tt == 159:
        return "train_level:%d" % (cond[1] if len(cond) > 1 else 0)
    if tt == 139:
        return "defeat_beast"
    if tt == 160:
        return "defeat_polar_terror"
    if tt == 154:
        return "enemy_casualties_level:%d" % (cond[1] if len(cond) > 1 else 0)
    if tt == 271:
        return "refined_fc_building"
    if tt == 272:
        return "refined_fc_research"
    if tt == 150:
        return "chief_gear_score"
    if tt == 151:
        return "chief_charm_score"
    if tt == 999:
        return "rule_only"
    if tt == 122:
        if len(cond) >= 2 and cond[0] == 200:
            return "use_item:%d" % cond[1]
        if len(cond) >= 2 and cond[0] == 250:
            return {1: "rare_shard", 2: "epic_shard", 3: "mythic_shard",
                    4: "exclusive_widget", 6: "expert_sigil"}.get(cond[1], "use_other")
    return "unsupported"


def _fmt_desc(text: str | None, task: dict) -> str:
    if not text:
        return ""
    cond = task.get("condition") or []
    n1 = _int(task.get("num"), 1)
    n2 = _int(cond[-1]) if cond else 0
    return (text.replace("%{n1}", str(n1)).replace("%{n2}", str(n2))
            .replace("%{num}", str(n1)))


def main() -> None:
    lang = LangEn()
    prefabs = G.parse_lua_data("game_config_default_activity_prefab",
                               apply_buildmeta=False)["slot2"]
    ta_raw = G.parse_lua_data("game_config_default_target_activity_conf",
                              apply_buildmeta=False)["slot2"]
    ta = G.parse_lua_data("game_config_default_target_activity_conf",
                          apply_buildmeta=True)["slot2"]
    assert len(ta) == 37 and len(ta_raw) == 37

    ic = G.parse_lua_data("game_config_default_integral_activity_conf",
                          apply_buildmeta=True)["slot2"]
    assert isinstance(ic, dict)
    ir = G.parse_lua_data("game_config_default_target_integral_reward",
                          apply_buildmeta=True)["slot2"]
    assert len(ir) == 218
    rr = G.parse_lua_data("game_config_default_target_rank_reward",
                          apply_buildmeta=True)["slot2"]
    assert len(rr) == 144

    # ---- tasks
    refs: set[int] = set()
    for row in ta:
        refs.update(int(x) for x in (row.get("integral") or []))
    tasks = {}
    for tid in sorted(refs):
        raw = ic.get(str(tid)) or ic.get(tid)
        assert isinstance(raw, dict), tid
        cond = [_int(x) for x in (raw.get("condition") or [])]
        des_key = str(raw.get("des") or "")
        desc = _fmt_desc(lang.get(des_key), raw)
        kind = _kind(raw)
        assert kind != "unsupported", (tid, raw)
        tasks[str(tid)] = {
            "id": tid, "task_type": _int(raw.get("task_type")),
            "category": _int(raw.get("category")),
            "condition": cond, "num": _int(raw.get("num"), 1),
            "reward": _int(raw.get("reward"), 1),
            "jump": [_int(x) for x in (raw.get("jump") or [])],
            "des_key": des_key, "desc_en": desc or "",
            "kind": kind,
        }
    assert len(tasks) == 65, len(tasks)

    # ---- activities
    activities = {}
    for aid in ACTIVITY_IDS:
        pf = prefabs.get(aid) or prefabs.get(str(aid))
        assert isinstance(pf, dict), aid
        assert _int(pf.get("activity_type")) == 2400
        assert [_int(x) for x in (pf.get("duration") or [])] == [SLOT_SECONDS, 0]
        variants = []
        for idx, row in enumerate(ta, 1):
            if _int(row.get("activity_id")) != aid:
                continue
            variants.append({
                "conf_idx": idx,
                "warzone_day": _int(row.get("warzone_day"), 1),
                "rewards": _int(row.get("rewards")),
                "rank_reward_limit": _int(row.get("rank_reward_limit")),
                "login_preview": _int(row.get("login_preview")),
                "desc_key": str(row.get("desc") or ""),
                "desc_en": lang.get(str(row.get("desc") or "")) or "",
                "integral": [_int(x) for x in (row.get("integral") or [])],
                "show_reward": [_int(x) for x in (row.get("show_reward") or [])],
                "jump": list(row.get("jump") or []),
            })
        assert variants, aid
        variants.sort(key=lambda v: (v["warzone_day"], v["conf_idx"]))
        name_key = str(pf.get("activity_name") or "")
        desc_key = str(pf.get("calendar_desc") or "")
        activities[str(aid)] = {
            "id": aid,
            "activity_type": 2400,
            "name_key": name_key,
            "name_en": lang.get(name_key) or "",
            "desc_key": desc_key,
            "desc_en": lang.get(desc_key) or "",
            "banner": str(pf.get("banner") or ""),
            "activity_icon": str(pf.get("activity_icon") or ""),
            "calendar_color": str(pf.get("calendar_color") or ""),
            "calendar_desc": str(pf.get("calendar_desc") or ""),
            "main_icon_id": _int(pf.get("main_icon_id")),
            "priority": _int(pf.get("priority")),
            "duration": [_int(x) for x in (pf.get("duration") or [])],
            "calendar_show_rule": _int(pf.get("calendar_show_rule")),
            "calendar_show_reward": [_int(x) for x in (pf.get("calendar_show_reward") or [])],
            "variants": variants,
        }
    assert len(activities) == 17
    assert 2400017 not in activities

    # ---- integral rewards
    integral_rewards = []
    by_group = defaultdict(list)
    for idx, row in enumerate(ir, 1):
        rr_row = {
            "idx": idx, "group": _int(row.get("group")),
            "sort": _int(row.get("sort")), "center_lv": _int(row.get("center_lv")),
            "integral": _int(row.get("integral")),
            "reward": _pairs(row.get("reward")),
        }
        integral_rewards.append(rr_row)
        by_group[rr_row["group"]].append(rr_row)
    groups = sorted(by_group)
    assert groups == list(range(1, 19)), groups
    for g, rows in by_group.items():
        rows.sort(key=lambda r: (r["center_lv"], r["sort"], r["idx"]))
    assert all(r["reward"] for r in integral_rewards)

    # ---- rank rewards
    rank_rewards = defaultdict(list)
    for row in rr:
        stage = _int(row.get("stage"))
        rank_rewards[str(stage)].append({
            "ranking": _int(row.get("ranking")),
            "ranking_floor": _int(row.get("ranking_floor")),
            "rank_reward": _pairs(row.get("rank_reward")),
        })
    for stage, rows in rank_rewards.items():
        rows.sort(key=lambda r: (r["ranking_floor"], r["ranking"]))
    assert sorted(int(x) for x in rank_rewards) == list(range(2400001, 2400019))
    for stage in rank_rewards:
        assert len(rank_rewards[stage]) == 8, stage

    # ---- systemconfig
    sys_ta = _system_table("target_activity")
    assert _int(sys_ta.get("rank_mail_id")) == 10293
    assert _int(sys_ta.get("reward_mail_id")) == 10010
    assert _int(sys_ta.get("mail_rank_num")) == 10
    assert [_int(x) for x in sys_ta.get("foreshow_open_condition")] == [1, 7]
    assert [_int(x) for x in sys_ta.get("login_foreshow_activity_id")] == [2400005, 2400018]

    # ---- item rules from client item_config + existing generated configs
    items = G.parse_lua_data("game_config_default_item_config", apply_buildmeta=True)["slot2"]
    rare, epic, mythic = [], [], []
    sigils = []
    for k, v in items.items():
        if not isinstance(v, dict) or not str(k).isdigit():
            continue
        iid = int(k)
        if 500000 <= iid < 500250 and _int(v.get("item_type")) in (1, 2, 3):
            {1: rare, 2: epic, 3: mythic}[_int(v.get("item_type"))].append(iid)
        if _int(v.get("item_type")) == 6 and str(v.get("name") or "").startswith("item_name_57"):
            sigils.append(iid)
    rare.sort(); epic.sort(); mythic.sort(); sigils.sort()
    assert rare and epic and mythic and sigils
    adv = json.loads((ROOT / "tools" / "hero_gear_advanced_config.json").read_text("utf-8"))
    widgets = sorted({_int(v.get("cost_id")) for v in (adv.get("exclusive") or {}).values()})
    assert widgets
    mob = json.loads((ROOT / "tools" / "mobilization_config.json").read_text("utf-8"))
    speedups = {str(k): {"use_type": _int(v.get("use_type")), "minutes": _int(v.get("minutes"))}
                for k, v in (mob.get("speedups") or {}).items()}
    assert len(speedups) == 36

    out = {
        "meta": {
            "source": "client v1.35.46 activity_prefab[2400001..2400016,2400018], "
                      "target_activity_conf (37 rows), target_integral_reward (218 rows), "
                      "target_rank_reward (144 rows), integral_activity_conf (65 referenced tasks), "
                      "systemconfig.target_activity, item_config + hero_gear_advanced_config + "
                      "mobilization_config speedups, English language table",
            "generator": "tools/gen_target_integral_config.py",
            "feature": "Target Integral / Development 2-day solo growth events (activity_type 2400)",
            "schedule_estimated": {
                "slot_seconds": SLOT_SECONDS, "cycle_days": 34, "cycle": CYCLE,
                "anchor": "natural account opening UTC midnight",
                "rule": "one 2-day activity per slot in config id order; all 17 prefab activities "
                        "appear once per 34-day cycle; exact official calendar days are not in the "
                        "client config (durations and warzone_day variants are real; rotation order "
                        "and preview lead time are estimated)",
                "preview_seconds": 86400,
                "preview_rule": "next slot activity with login_preview=1 variant -> one-time "
                                "notify_target_integral_preview when now >= end_ts - 86400 and "
                                "Furnace >= 7 (foreshow_open_condition [1,7])",
            },
            "variant_rule": "active row for activity id = matching warzone_day<=event start server day "
                            "with the highest warzone_day (tie: latest conf_idx); conf_idx is the "
                            "1-based raw target_activity_conf index sent as act_conf_id",
            "reward_tier_rule": "group = activity variant rewards; center_lv tier = highest row "
                                "center_lv <= current Furnace level (capped at event start); rows "
                                "sorted by sort; reward_conf_idx carries 1-based raw indices",
            "scoring_rule": "each task accumulates raw quantity during its active slot; task points "
                            "= floor(quantity * reward / num); integral = sum(task points); a task "
                            "with num 50 reward 28 gives 28 points per 50 units (proportional with "
                            "cumulative flooring); claim stages 1..N in reward_conf_idx order",
            "rank_rule": "single real account: rank 1 with score > 0; rank reward mailed at event "
                         "end only when integral >= variant rank_reward_limit using stage=activity id "
                         "rank band containing rank 1 (rank_mail_id 10293, 30-day deadline estimated)",
            "task_kinds": sorted({t["kind"] for t in tasks.values()}),
            "rule_only_tasks": [int(k) for k, t in tasks.items() if t["kind"] == "rule_only"],
        },
        "schedule": {
            "slot_seconds": SLOT_SECONDS,
            "cycle": CYCLE,
            "cycle_days": 34,
            "preview_seconds": 86400,
            "foreshow_min_furnace": 7,
            "estimated": True,
        },
        "system": {
            "rank_mail_id": 10293, "reward_mail_id": 10010, "mail_rank_num": 10,
            "foreshow_open_condition": [1, 7],
            "login_foreshow_activity_id": [2400005, 2400018],
            "foreshow_min_furnace": 7,
            "shard_rarity": {"1": "rare", "2": "epic", "3": "mythic"},
            "errors": {"success": 0, "already_get": 8001, "stage_reward_not_exist": 8002,
                       "conf_not_exist": 8003, "not_enough": 8004, "item_not_enough": 51,
                       "generic": 3503},
        },
        "protocols": {
            "req_target_integral_get_reward": 10251, "req_target_integral_rank": 10252,
            "notify_target_integral_info": 10281, "notify_target_integral_prepared": 10282,
            "notify_target_integral_preview": 10283,
            "notify_target_integral_change_integral": 10284,
        },
        "activities": activities,
        "tasks": tasks,
        "integral_rewards": integral_rewards,
        "rank_rewards": {k: rank_rewards[k] for k in sorted(rank_rewards)},
        "item_rules": {
            "rare_shards": rare, "epic_shards": epic, "mythic_shards": mythic,
            "exclusive_widgets": widgets, "expert_sigils": sigils,
            "common_sigil": 570000, "refined_fire_crystal": 100082,
            "speedups": speedups,
            "speedup_categories": {"speedup_construction": 3, "speedup_research": 5,
                                   "speedup_training": 4, "speedup_healing": 7,
                                   "speedup_expert_learning": 43},
        },
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "activities", len(activities),
          "variants", sum(len(a["variants"]) for a in activities.values()),
          "tasks", len(tasks), "integral_rewards", len(integral_rewards),
          "rank_stages", len(rank_rewards),
          "kinds", sorted({t["kind"] for t in tasks.values()}))
    for aid in CYCLE:
        a = activities[str(aid)]
        print(" ", aid, a["name_en"], "variants", [(v["conf_idx"], v["warzone_day"], v["rewards"]) for v in a["variants"]])


if __name__ == "__main__":
    main()
