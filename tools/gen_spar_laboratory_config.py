"""Generate tools/spar_laboratory_config.json from the v1.35.46 client configs.

Spar Laboratory (FireCrystalLab) activity, activity_type 2602:
  * activities 2602001..2602004 (activity_prefab: activity_type 2602,
    activity_name spar_ui_01, duration [172800, 0] -> 48 h each)
  * game_config_default_spar_laboratory_exchange (23 rows, 5/6/6/6 per phase):
    id, activity_id, exchange_consume [token 720001, cost], exchange_reward
    flat pairs, exchange_limit
  * game_config_default_spar_laboratory_gift (20 rows, 5 per phase):
    pay_type 1 = token/diamond gift (pay_id [101, 500] -> 1x 720001, limit 15),
    pay_type 2 = cash gift (pay_id = pay tier id 110499.., not handled by the
    server), reward [720001, n], limit, gift_name
  * game_config_default_spar_laboratory_task (8 rows, 2 per phase):
    task_type 137 (num 5000000, jump [40031 (Search_Resource), 102], reward
    720001 x1, task_limit 5) and task_type 122 (num 10, condition [200, 201],
    jump [40042 (RadarWeakGuide)], reward 720001 x1, task_limit 5)

Schedule (documented as ESTIMATED): the client only shows the server-pushed
start/end times (FireCrystalLabCtrl._OnSyncActivityInit) and activity_prefab
has no calendar anchor.  Server rule used here: the crystal era starts on
server day 155 (unlock_module_config[32] Crystal_4_To_5 = BattleFieldDay 155),
then the four 48 h phases rotate in id order (2602001 -> 2602002 -> 2602003 ->
2602004 -> ...), each phase lasting duration[0] = 172800 s.

Quest triggers (ESTIMATED, server-side): the client never evaluates the tasks,
it only displays the server-pushed count/receive_count.  Triggers are derived
from the config hints:
  * task_type 137: jump [40031 Search_Resource, 102 meat] and num 5000000 ->
    progress from world-map resource gathering of that resource id
    (num gathered = +1 unit, up to task_limit units).
  * task_type 122: jump [40042 RadarWeakGuide], num 10, condition [200,201] ->
    progress from completed radar/intel events (+1 per completed event, num
    events = +1 unit, up to task_limit units).

Run:  python -X utf8 tools/gen_spar_laboratory_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_IDS = [2602001, 2602002, 2602003, 2602004]
CONFIGS = (
    "game_config_default_spar_laboratory_exchange",
    "game_config_default_spar_laboratory_gift",
    "game_config_default_spar_laboratory_task",
    "game_config_default_activity_prefab",
    "game_config_default_unlock_module_config",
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


def main():
    for n in CONFIGS:
        _ensure_lua(n)
    activities = {str(a): {"id": a, "type": 2602, "name": "spar_ui_01",
                           "quests": {}, "gifts": {}, "exchanges": {}} for a in ACTIVITY_IDS}

    # ---- exchange rows
    ex = G.parse_lua_data("game_config_default_spar_laboratory_exchange").get("slot2") or []
    for row in ex:
        act = str(int(row.get("activity_id") or 0))
        if act not in activities:
            raise SystemExit("exchange row for unknown activity %r" % act)
        consume = {str(a): int(b) for a, b in pairs(row.get("exchange_consume"))}
        reward = pairs(row.get("exchange_reward"))
        eid = int(row["id"])
        limit = int(row.get("exchange_limit") or 0)
        if not consume or not reward or limit <= 0:
            raise SystemExit("exchange row %s incomplete: %r" % (eid, row))
        activities[act]["exchanges"][str(eid)] = {
            "id": eid,
            "name": str(row.get("exchange_reward_name") or ""),
            "consume": consume,
            "reward": reward,
            "limit": limit,
        }

    # ---- gift rows
    gifts = G.parse_lua_data("game_config_default_spar_laboratory_gift").get("slot2") or {}
    for gid, row in gifts.items():
        if not isinstance(row, dict):
            continue
        act = str(int(row.get("activity_id") or 0))
        if act not in activities:
            raise SystemExit("gift row %s for unknown activity %r" % (gid, act))
        pay_id = _ints(row.get("pay_id"))
        reward = pairs(row.get("reward"))
        pay_type = int(row.get("pay_type") or 0)
        limit = int(row.get("limit") or 0)
        if ((pay_type == 1 and len(pay_id) < 2) or (pay_type == 2 and len(pay_id) < 1)
                or not reward or limit <= 0):
            raise SystemExit("gift row %s incomplete: %r" % (gid, row))
        activities[act]["gifts"][str(int(gid))] = {
            "id": int(gid),
            "pay_type": pay_type,
            "pay_id": pay_id,
            "reward": reward,
            "limit": limit,
            "name": str(row.get("gift_name") or ""),
        }

    # ---- quest (task) rows
    tasks = G.parse_lua_data("game_config_default_spar_laboratory_task").get("slot2") or {}
    for qid, row in tasks.items():
        if not isinstance(row, dict):
            continue
        act = str(int(row.get("activity_id") or 0))
        if act not in activities:
            raise SystemExit("task row %s for unknown activity %r" % (qid, act))
        if row.get("task_type") is None:
            raise SystemExit("task row %s without task_type" % qid)
        reward = pairs(row.get("reward"))
        if not reward:
            raise SystemExit("task row %s without reward" % qid)
        activities[act]["quests"][str(int(qid))] = {
            "id": int(qid),
            "task_type": int(row["task_type"]),
            "num": int(row.get("num") or 0),
            "task_limit": int(row.get("task_limit") or 5),
            "rule": int(row.get("rule") or 0),
            "condition": _ints(row.get("condition")),
            "jump": _ints(row.get("jump")),
            "reward": reward,
            "des": str(row.get("des") or ""),
            "icon": str(row.get("icon") or ""),
        }

    # ---- activity prefab (type / duration)
    prefab = G.parse_lua_data("game_config_default_activity_prefab").get("slot2") or {}
    phase_seconds = None
    for a in ACTIVITY_IDS:
        row = prefab.get(str(a)) or prefab.get(a) or {}
        if int(row.get("activity_type") or 0) != 2602:
            raise SystemExit("activity %s is not type 2602: %r" % (a, row.get("activity_type")))
        dur = row.get("duration") or []
        if not dur or int(dur[0]) <= 0:
            raise SystemExit("activity %s has no duration" % a)
        if phase_seconds is None:
            phase_seconds = int(dur[0])
        elif int(dur[0]) != phase_seconds:
            raise SystemExit("activity durations differ: %r vs %r" % (phase_seconds, dur[0]))
        activities[str(a)]["name"] = str(row.get("activity_name") or "spar_ui_01")

    # ---- anchor: unlock module 32 (Crystal_4_To_5) BattleFieldDay
    anchor_day = 155
    try:
        unlock = G.parse_lua_data("game_config_default_unlock_module_config")
        urows = unlock.get("slot2") or unlock.get("slot1") or {}
        for k, v in (urows.items() if isinstance(urows, dict) else []):
            if str(k) == "32" and isinstance(v, dict):
                raw = _ints(v.get("condition"))
                if len(raw) >= 2 and raw[0] == 11 and raw[1] > 0:
                    anchor_day = raw[1]
                    break
    except Exception:  # noqa: BLE001
        anchor_day = 155
    if anchor_day != 155:
        raise SystemExit("unexpected module 32 anchor day %r (expected 155)" % anchor_day)

    # ---- integrity checks
    token = 720001
    for act, a in activities.items():
        n_ex = len(a["exchanges"])
        n_gift = len(a["gifts"])
        n_q = len(a["quests"])
        if n_q != 2 or n_gift != 5 or n_ex < 5:
            raise SystemExit("activity %s incomplete: %d quests, %d gifts, %d exchanges" % (act, n_q, n_gift, n_ex))
        for g in a["gifts"].values():
            if g["pay_type"] not in (1, 2):
                raise SystemExit("gift %s bad pay_type" % g["id"])
            if g["pay_type"] == 1 and g["pay_id"][0] != 101:
                raise SystemExit("token gift %s not priced in diamonds: %r" % (g["id"], g["pay_id"]))
            if g["reward"][0][0] != token:
                raise SystemExit("gift %s reward is not token: %r" % (g["id"], g["reward"]))
        for e in a["exchanges"].values():
            if list(e["consume"].keys()) != [str(token)]:
                raise SystemExit("exchange %s consume is not token: %r" % (e["id"], e["consume"]))
        for q in a["quests"].values():
            if q["reward"][0][0] != token:
                raise SystemExit("quest %s reward is not token: %r" % (q["id"], q["reward"]))

    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client Lua configs",
            "generator": "tools/gen_spar_laboratory_config.py",
            "activity_type": 2602,
            "estimated": ["schedule", "quest_task_type_137", "quest_task_type_122"],
        },
        "schedule": {
            "type": "cycle",
            "anchor_day": anchor_day,
            "phase_seconds": phase_seconds,
            "activities": ACTIVITY_IDS,
            "estimated": True,
            "note": "crystal era starts server day 155 (module 32); four 48h phases rotate in id order",
        },
        "activities": activities,
        "rules": {
            "token_item": token,
            "diamond_id": 101,
            "quest_triggers": {
                "137": {"trigger": "world_gather_resource", "resource_from_jump": 1,
                        "estimated": True, "note": "jump [40031 Search_Resource, 102] -> gather of that resource id"},
                "122": {"trigger": "intel_event_complete", "estimated": True,
                        "note": "jump [40042 RadarWeakGuide] -> completed radar/intel events"},
            },
        },
    }
    dst = ROOT / "tools" / "spar_laboratory_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    print("  schedule: anchor day %d, phase %d s, order %r" % (anchor_day, phase_seconds, ACTIVITY_IDS))
    for act in ACTIVITY_IDS:
        a = activities[str(act)]
        print("  %d: quests=%r gifts=%d exchanges=%d" % (
            act, sorted(int(k) for k in a["quests"]), len(a["gifts"]), len(a["exchanges"])))
        for q in a["quests"].values():
            print("      quest %d type=%d num=%d limit=%d cond=%r jump=%r reward=%r" % (
                q["id"], q["task_type"], q["num"], q["task_limit"], q["condition"], q["jump"], q["reward"]))
        tok = [g for g in a["gifts"].values() if g["pay_type"] == 1]
        print("      token gift: %r" % ([(g["id"], g["pay_id"], g["reward"], g["limit"]) for g in tok],))


def gid_int(v):
    return int(v)


if __name__ == "__main__":
    main()
