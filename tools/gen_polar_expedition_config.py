"""Generate tools/polar_expedition_config.json from the v1.35.46 client configs.

Polar Expedition ("Journey of Light", activity 2937001, type 2937):
  * activity_prefab[2937001]: name polarExpedition_title_01, duration
    [432000, 86400] = 5 days exploration + 1 day treasure collection, calendar
    show reward [500220, 510001, 200103]
  * polar_expedition_config[2937001]: mail 10241, mail_recyle 10242,
    speedup_time 3600, speedup_item 700020, queue_gift 3001951,
    speedup_confirm 300, gift_group [3001901..3001941], gift_free [700020,1],
    gift_free_name polarExpeditionGift_name_01, auto_explore_set [1.2,0.5,1]
  * polar_expedition_queue (4 rows): unlock [1] (free/auto team 1),
    [2,2000] and [2,10000] (diamonds), [3,700021] (pay pack; helper maps the
    pay value to config.queue_gift); expedition_time 28800 (8 h) all rows
  * polar_expedition_reward_box (6 groups, server_condition [2,lo,hi] = server
    open day range): box 1 [0,49], 2 [50,154], 3 [155,224], 4 [225,322],
    5 [323,448], 6 [449,99999]; expedition_reward 801207 (flight drop)
  * polar_expedition_gift (5 rows): gift_group id 1..5 by server open day:
    1 [0,154], 2 [155,224], 3 [225,322], 4 [323,448], 5 [449,99999] with
    queue_gift 3001951/3002431/3002491/3002551/3002611 and gift_group lists
  * polar_expedition_chest_reward (24 rows = 6 groups x chests, group 6 has
    no 700019): 700016 reward 100003x2+500230x5+200102x10, combine [3,801205];
    700017 reward 100003x5+500231x2+200103x2, combine [3,801206];
    700018 reward 500220x2+510001x2+200103x2 (no combine);
    700019 reward 500220x10+510001x10+200103x10 (groups 1..5, no combine)
  * polar_expedition_times_reward (84 rows = 6 groups x 14 thresholds
    3/10/20/30/50/70/100/150/200/270/420/570/720/900)
  * drop_conf 801205 -> 700017 x1 (10000), 801206 -> 700018 x1 (7500) /
    700019 x1 (2500), 801207 (flight chest) -> 700016 x1 (9000) /
    700017 x1 (1000) = 90% Common / 10% Premium

Client protocol (PolarExpeditionCtrl / ExploreSubView / BoxSubView):
  notify_polar_expedition_info {info pe_act_info}
  notify_polar_expedition_update {team_info pe_team_info}
  req_polar_expedition_unlock / start / start_all / speed_up / speed_up_all /
  get_chest / get_all_chest / get_times_reward / merge_chest / get_daily_reward
  (tags 20301..20310)
  client error codes 16651..16663:
    16651 conf_not_exist, 16652 unlocked, 16653 prev_locked, 16654 locked,
    16655 not_idle, 16656 not_working, 16657 not_finish, 16658 times_not_enough,
    16659 not_enough_combine_fail, 16660 receive_same_day, 16661 received,
    16662 stage_err, 16663 speed_up_finish.
  QueueState: Normal=0, Exploring=1, CanReceive=2, NotUnlock=-1.
  Team 1 unlock type 1 (NoCost) is auto-unlocked in the initial info (UI has
  no click branch for NoCost); teams 2/3 cost 2000/10000 diamonds; team 4 is a
  real-money pack and cannot be unlocked through the game protocol (3503).
  Flights take 8 h (28800 s); one Pocket Watch (700020) removes 3600 s.
  Explorations only start in the exploration stage (stage 2); the collection
  stage (stage 3, final 86400 s) still allows opening/merging chests and
  claiming rewards but blocks unlock/start/speed_up/daily free watch.
  get_chest moves the rolled Radiance chest (700016 Common 90% / 700017
  Premium 10%) from team item_map to the backpack; treasure chests are opened
  with req_use_item (item ids 700016..700019, use_type 38) using the active
  group's chest_reward; merge_chest 3x700016 -> 1x700017 (drop 801205) and
  3x700017 -> 700018 (75%) or 700019 (25%) (drop 801206).
  Daily free reward: grant_free [700020,1] once per UTC day while in stage 2.
  Times reward: threshold = completed exploration count act.num; receive_set
  map prevents duplicate claims.
  At event end all remaining Radiance chest items (backpack + unclaimed team
  chests + in-flight completed) are auto-opened with the cycle's group rewards
  and removed (audit polar_expedition_settle); unopened watches stay in bag.

Schedule (ESTIMATED, flagged in config meta.estimated): the client config has
no calendar anchor for Polar Expedition ("irregular event" in guides).  Server
rule: 60-day cycle anchored at server day 7; days 7..11 = 5-day exploration
(432000 s, stage 2), day 12 = 1-day treasure collection (86400 s, stage 3),
then 54 days gap.  Total open window 518400 s; stage 2 -> 3 at start+432000.

Run:  python -X utf8 tools/gen_polar_expedition_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_ID = 2937001
CONFIGS = (
    "game_config_default_polar_expedition_config",
    "game_config_default_polar_expedition_queue",
    "game_config_default_polar_expedition_reward_box",
    "game_config_default_polar_expedition_gift",
    "game_config_default_polar_expedition_chest_reward",
    "game_config_default_polar_expedition_times_reward",
    "game_config_default_activity_prefab",
    "game_config_default_drop_conf",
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


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def _ints(v) -> list[int]:
    out = []
    for x in (v or []):
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            pass
    return out


def _rows(d, *keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            return list(v.values())
    return []


def main():
    for n in CONFIGS:
        _ensure_lua(n)

    # ---- activity prefab
    prefab = G.parse_lua_data("game_config_default_activity_prefab").get("slot2") or {}
    p = prefab.get(str(ACTIVITY_ID)) or prefab.get(ACTIVITY_ID) or {}
    if int(p.get("activity_type") or 0) != 2937:
        raise SystemExit("activity %s type is not 2937: %r" % (ACTIVITY_ID, p.get("activity_type")))
    dur = _ints(p.get("duration"))
    if dur[:2] != [432000, 86400]:
        raise SystemExit("unexpected polar duration: %r" % (dur,))
    activity = {
        "id": ACTIVITY_ID, "type": 2937,
        "name": str(p.get("activity_name") or "polarExpedition_title_01"),
        "duration": dur[:2],
        "calendar_show_reward": _ints(p.get("calendar_show_reward")),
    }

    # ---- main config
    mc = G.parse_lua_data("game_config_default_polar_expedition_config").get("slot0") or {}
    m = mc.get(str(ACTIVITY_ID)) or mc.get(ACTIVITY_ID) or {}
    if not m:
        raise SystemExit("polar_expedition_config missing %s" % ACTIVITY_ID)
    main_cfg = {
        "activity_id": ACTIVITY_ID,
        "mail": int(m.get("mail") or 0),
        "mail_recyle": int(m.get("mail_recyle") or 0),
        "speedup_time": int(m.get("speedup_time") or 3600),
        "speedup_item": int(m.get("speedup_item") or 700020),
        "speedup_confirm": int(m.get("speedup_confirm") or 0),
        "queue_gift": int(m.get("queue_gift") or 0),
        "gift_group": _ints(m.get("gift_group")),
        "gift_free": _ints(m.get("gift_free")),
        "gift_free_name": str(m.get("gift_free_name") or ""),
        "auto_explore_set": m.get("auto_explore_set") or [],
    }
    if (main_cfg["speedup_item"] != 700020 or main_cfg["speedup_time"] != 3600
            or main_cfg["gift_free"] != [700020, 1]
            or main_cfg["queue_gift"] != 3001951 or main_cfg["mail"] != 10241
            or main_cfg["mail_recyle"] != 10242):
        raise SystemExit("polar main config changed: %r" % (main_cfg,))

    # ---- queue
    qraw = _rows(G.parse_lua_data("game_config_default_polar_expedition_queue"), "slot1")
    queue = []
    if len(qraw) != 4:
        raise SystemExit("unexpected polar queue rows: %r" % (len(qraw),))
    for i, r in enumerate(qraw, 1):
        unlock = _ints(r.get("unlock"))
        if not unlock:
            raise SystemExit("queue %s missing unlock" % i)
        utype = unlock[0]
        uval = unlock[1] if len(unlock) > 1 else 0
        mapped = main_cfg["queue_gift"] if utype == 3 else uval
        # ConfigMeta.BuildMeta default expedition_time = 28800 is not merged
        # by parse_lua_data for these rows.
        queue.append({
            "team_id": i, "unlock_type": utype, "unlock_value": mapped,
            "raw_value": uval,
            "expedition_time": int(r.get("expedition_time") or 28800),
        })
    if [(q["team_id"], q["unlock_type"], q["unlock_value"]) for q in queue] != [
            (1, 1, 0), (2, 2, 2000), (3, 2, 10000), (4, 3, 3001951)]:
        raise SystemExit("polar queue values changed: %r" % (queue,))
    if any(q["expedition_time"] != 28800 for q in queue):
        raise SystemExit("polar expedition_time changed")

    # ---- reward boxes
    rb_raw = _rows(G.parse_lua_data("game_config_default_polar_expedition_reward_box"), "slot1")
    reward_boxes = []
    for r in rb_raw:
        cond = _ints(r.get("server_condition"))
        # ConfigMeta.BuildMeta defaults: expedition_reward 801207,
        # activity_id 2937001 (not merged by parse_lua_data).
        reward_boxes.append({
            "reward_box": int(r.get("reward_box") or 0),
            "condition": cond[:3],
            "expedition_reward": int(r.get("expedition_reward") or 801207),
            "activity_id": int(r.get("activity_id") or ACTIVITY_ID),
        })
    if [(b["reward_box"], b["condition"], b["expedition_reward"]) for b in reward_boxes] != [
            (1, [2, 0, 49], 801207), (2, [2, 50, 154], 801207), (3, [2, 155, 224], 801207),
            (4, [2, 225, 322], 801207), (5, [2, 323, 448], 801207), (6, [2, 449, 99999], 801207)]:
        raise SystemExit("polar reward_box changed: %r" % (reward_boxes,))

    # ---- gift rows
    gf_raw = _rows(G.parse_lua_data("game_config_default_polar_expedition_gift"), "slot1")
    gifts = []
    for r in gf_raw:
        gifts.append({
            "gift_group": int(r.get("reward_box") or 0),
            "condition": _ints(r.get("server_condition"))[:3],
            "queue_gift": int(r.get("queue_gift") or 0),
            "gift_group_ids": _ints(r.get("gift_group")),
            "activity_id": int(r.get("activity_id") or ACTIVITY_ID),
        })
    if [(g["gift_group"], g["condition"], g["queue_gift"]) for g in gifts] != [
            (1, [2, 0, 154], 3001951), (2, [2, 155, 224], 3002431),
            (3, [2, 225, 322], 3002491), (4, [2, 323, 448], 3002551),
            (5, [2, 449, 99999], 3002611)]:
        raise SystemExit("polar gift rows changed: %r" % (gifts,))

    # ---- chest rewards
    cr_raw = _rows(G.parse_lua_data("game_config_default_polar_expedition_chest_reward"), "slot2")
    chests: dict = {}
    for r in cr_raw:
        if not isinstance(r, dict):
            continue
        g = str(int(r.get("reward_box") or 0))
        cid = int(r.get("chest_id") or 0)
        rw = pairs(r.get("chest_reward"))
        combine = _ints(r.get("expedition_combine"))
        if not g or not cid or not rw:
            raise SystemExit("bad chest row: %r" % (r,))
        chests.setdefault(g, {})[str(cid)] = {
            "chest_id": cid, "reward": rw,
            "combine": [combine[0], combine[1]] if len(combine) >= 2 else [],
        }
    if sorted(int(k) for k in chests) != list(range(1, 7)):
        raise SystemExit("chest reward groups changed: %r" % (sorted(chests),))
    if sorted(int(x) for x in chests["1"]) != [700016, 700017, 700018, 700019]:
        raise SystemExit("group1 chest ids changed: %r" % (sorted(chests["1"]),))
    if sorted(int(x) for x in chests["6"]) != [700016, 700017, 700018]:
        raise SystemExit("group6 chest ids changed: %r" % (sorted(chests["6"]),))
    if (chests["1"]["700016"]["reward"] != [[100003, 2], [500230, 5], [200102, 10]]
            or chests["1"]["700016"]["combine"] != [3, 801205]
            or chests["1"]["700017"]["reward"] != [[100003, 5], [500231, 2], [200103, 2]]
            or chests["1"]["700017"]["combine"] != [3, 801206]
            or chests["1"]["700018"]["reward"] != [[500220, 2], [510001, 2], [200103, 2]]
            or chests["1"]["700018"]["combine"] != []
            or chests["1"]["700019"]["reward"] != [[500220, 10], [510001, 10], [200103, 10]]):
        raise SystemExit("chest key rows changed")

    # ---- times rewards
    tr_raw = _rows(G.parse_lua_data("game_config_default_polar_expedition_times_reward"), "slot2")
    times: dict = {}
    for r in tr_raw:
        if not isinstance(r, dict):
            continue
        g = str(int(r.get("reward_box") or 0))
        tm = int(r.get("times") or 0)
        rw = pairs(r.get("reward"))
        if not g or not tm or not rw:
            raise SystemExit("bad times reward row: %r" % (r,))
        times.setdefault(g, {})[str(tm)] = {"times": tm, "reward": rw}
    if sorted(int(k) for k in times) != list(range(1, 7)):
        raise SystemExit("times reward groups changed")
    exp_times = [3, 10, 20, 30, 50, 70, 100, 150, 200, 270, 420, 570, 720, 900]
    for g in times:
        if [times[g][str(t)]["times"] for t in sorted(times[g], key=int)] != exp_times:
            raise SystemExit("times thresholds changed for group %s" % g)
    if times["1"]["3"]["reward"] != [[200103, 2]] or times["1"]["900"]["reward"] != [[510001, 160]]:
        raise SystemExit("times reward key rows changed")

    # ---- drops
    dc = G.parse_lua_data("game_config_default_drop_conf").get("slot2") or {}
    drops = {}
    for did in (801205, 801206, 801207):
        row = dc.get(str(did)) or dc.get(did) or {}
        rates = _ints(row.get("rates"))
        if len(rates) < 3 or len(rates) % 3 != 0:
            raise SystemExit("bad drop %s: %r" % (did, row))
        parsed = [[rates[i], rates[i + 1], rates[i + 2]] for i in range(0, len(rates), 3)]
        drops[str(did)] = parsed
    if (drops["801205"] != [[700017, 1, 10000]]
            or drops["801206"] != [[700018, 1, 7500], [700019, 1, 2500]]
            or drops["801207"] != [[700016, 1, 9000], [700017, 1, 1000]]):
        raise SystemExit("drop rates changed: %r" % (drops,))

    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client configs (polar_expedition_* + activity_prefab + drop_conf)",
            "generator": "tools/gen_polar_expedition_config.py",
            "activity_type": 2937,
            "estimated": ["schedule"],
        },
        "activity": activity,
        "main": main_cfg,
        "queue": queue,
        "reward_boxes": reward_boxes,
        "gifts": gifts,
        "chests": chests,
        "times_rewards": times,
        "drops": drops,
        "schedule": {
            "anchor_day": 7,
            "cycle_days": 60,
            "explore_seconds": 432000,
            "collect_seconds": 86400,
            "estimated": True,
            "note": ("60-day cycle anchored at server day 7: 5-day exploration (432000s, stage 2) "
                     "+ 1-day treasure collection (86400s, stage 3) + 54-day gap; client config has no calendar anchor"),
        },
        "rules": {
            "activity_id": ACTIVITY_ID,
            "auto_unlock_team": 1,
            "explore_seconds": 432000,
            "collect_seconds": 86400,
            "stage_explore": 2,
            "stage_collect": 3,
            "chest_ids": [700016, 700017, 700018, 700019],
            "flight_drop": 801207,
            "premium_chest": 700017,
            "common_chest": 700016,
            "speedup_item": 700020,
            "speedup_time": 3600,
            "daily_free": [700020, 1],
            "merge_drops": {"700016": 801205, "700017": 801206},
            "errors": {
                "conf_not_exist": 16651, "unlocked": 16652, "prev_locked": 16653,
                "locked": 16654, "not_idle": 16655, "not_working": 16656,
                "not_finish": 16657, "times_not_enough": 16658,
                "combine_fail": 16659, "receive_same_day": 16660,
                "received": 16661, "stage_err": 16662, "speed_up_finish": 16663,
            },
            "pay_team_unlock": "real-money pack queue_gift; not available in game protocol -> 3503",
            "settlement": "at end_ts auto-open all leftover chests 700016..700019 (backpack, team item_map, in-flight) with cycle group rewards; watches stay in backpack",
        },
    }
    dst = ROOT / "tools" / "polar_expedition_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    print("  activity:", activity)
    print("  queue:", queue)
    print("  reward boxes:", [(b["reward_box"], b["condition"]) for b in reward_boxes])
    print("  gifts:", [(g["gift_group"], g["condition"]) for g in gifts])
    print("  chest groups:", {k: len(v) for k, v in sorted(chests.items(), key=lambda kv: int(kv[0]))})
    print("  times thresholds:", exp_times)
    print("  drops:", drops)


if __name__ == "__main__":
    main()
