"""Generate tools/fire_crystal_leak_config.json from the v1.35.46 client configs.

FireCrystalLeak ("Flame and Fangs") event, activity_type 2705, activity 2705001:
  * activity_prefab[2705001]: activity_type 2705, activity_name
    flame_and_fangs_ui_01, duration [172800, 86400], ending_reminder_seconds 43200
  * intel_event_config (8 rows, table_id 1..8): condition [type, value]
    (10 = OpenServerDay, 11 = BattleFieldDay), currency 610601, activity_id
    2705001, event_additional_rewards [610601, 1], event_expired_item_exchange,
    calendar_rewards, mail 10069
  * intel_event_store (76 rows): index -> {table_id, item_id [id, count], price,
    limit_num, currency}; grouped per table_id (tables 2..8)
  * intel_event_refresh[2705001]: radar pool override while the event is ACTIVE
    (quest_num 999, quality_rate [5, 10000], type_num [11, 2, 2] -> 2 leak
    intel events of type 11, upgrade_require 0, no specify list)

Client code (FireCrystalLeakCtrl / RadarRead / FireCrystalLeak*SubPanel):
  * notify_spar_leak_info {base{id, serial_no, cur_stage_idx, stage_ts[]},
    buy_info[{id,count}], table_id}
  * STAGE: PREVIEW=1, ACTIVE=2, REDEEM=3, END=4; client advances the stage when
    stage_ts[cur_stage_idx + 1] <= now, so stage_ts = [cycle start, preview end,
    active end, redeem end]
  * req_spar_leak_buy {activity_id, index, count} -> {code} (shop open in ACTIVE
    and REDEEM; stock = limit_num - bought; batch max = min(stock, floor(have/price)))
  * error codes: err_spar_leak_locked = 10202, err_spar_leak_not_enough_count = 10201
  * store table chosen by server day: RadarRead.GetActivityEventConfigByWarZoneDays
    scans intel_event_config rows in reverse key order and returns the first row
    whose condition is met (day >= value) -> highest table_id whose threshold is
    reached: 3 (<155), 4 (155), 5 (225), 6 (323), 7 (491), 8 (701); rows 1/2
    ([10,70], [11,330]) are shadowed by rows 3/6.

Schedule (documented as ESTIMATED): the client only uses the server-pushed
stage_ts; there is no calendar anchor in the client config.  Server rule:
weekly 604800 s cycle anchored at crystal era start (server day 155, module 32);
within each cycle PREVIEW = 43200 s (ending_reminder_seconds), ACTIVE = 172800 s
(duration[0]), REDEEM = 86400 s (duration[1]), remainder = gap (END, no push).
The shop table is selected once per cycle from the cycle start day (highest
table_id whose condition is met); leftover currency at cycle end is converted
with the selected row's event_expired_item_exchange pair.

Run:  python -X utf8 tools/gen_fire_crystal_leak_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_ID = 2705001
CONFIGS = (
    "game_config_default_intel_event_config",
    "game_config_default_intel_event_store",
    "game_config_default_intel_event_refresh",
    "game_config_default_activity_prefab",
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

    # ---- intel_event_config (event rows / tables)
    raw_cfg = G.parse_lua_data("game_config_default_intel_event_config").get("slot2") or []
    events = []
    for row in raw_cfg:
        events.append({
            "table_id": int(row.get("table_id") or 0),
            "condition": _ints(row.get("condition")),
            "currency": int(row.get("currency") or 0),
            "activity_id": int(row.get("activity_id") or 0),
            "additional_rewards": pairs(row.get("event_additional_rewards")),
            "expired_exchange": pairs(row.get("event_expired_item_exchange")),
            "calendar_rewards": _ints(row.get("calendar_rewards")),
            "mail": int(row.get("mail") or 0),
        })
    if len(events) != 8 or [e["table_id"] for e in events] != list(range(1, 9)):
        raise SystemExit("unexpected intel_event_config rows: %r" % ([e["table_id"] for e in events],))
    for e in events:
        if e["activity_id"] != ACTIVITY_ID or e["currency"] != 610601 or e["additional_rewards"] != [[610601, 1]]:
            raise SystemExit("unexpected intel_event_config row: %r" % (e,))
        if e["condition"][0] not in (10, 11):
            raise SystemExit("unexpected condition type in %r" % (e,))

    # ---- intel_event_store grouped by table_id
    raw_store = G.parse_lua_data("game_config_default_intel_event_store").get("slot2") or {}
    store: dict = {}
    for idx, row in raw_store.items():
        if not isinstance(row, dict):
            continue
        if int(row.get("activity_id") or 0) not in (0, ACTIVITY_ID):
            raise SystemExit("store row %r for unexpected activity" % idx)
        tid = str(int(row.get("table_id") or 0))
        item = row.get("item_id") or []
        if len(item) < 2 or int(row.get("currency") or 0) != 610601:
            raise SystemExit("store row %r incomplete: %r" % (idx, row))
        store.setdefault(tid, {})[str(int(idx))] = {
            "index": int(idx),
            "item": [int(item[0]), int(item[1])],
            "price": int(row.get("price") or 0),
            "limit": int(row.get("limit_num") or 0),
            "currency": int(row.get("currency") or 0),
        }
    if sorted(store.keys(), key=int) != [str(x) for x in range(2, 9)]:
        raise SystemExit("unexpected store tables: %r" % (sorted(store.keys()),))
    for tid, rows in store.items():
        if not rows or any(r["price"] <= 0 or r["limit"] <= 0 for r in rows.values()):
            raise SystemExit("store table %s has invalid rows" % tid)
    # key rewards used by the crystal chain
    if store["5"].get("402", {}).get("item") != [100083, 8] or store["5"]["402"]["price"] != 3:
        raise SystemExit("table 5 row 402 (100083 x8 / 3) not found")
    if store["6"].get("503", {}).get("item") != [100082, 1] or store["6"]["503"]["price"] != 20:
        raise SystemExit("table 6 row 503 (100082 x1 / 20) not found")

    # ---- intel_event_refresh (radar pool override)
    raw_ref = G.parse_lua_data("game_config_default_intel_event_refresh").get("slot0") or []
    refresh = {}
    for row in raw_ref:
        aid = str(int(row.get("activity_id") or 0))
        refresh[aid] = {
            "activity_id": int(aid),
            "quest_num": int(row.get("quest_num") or 0),
            "quality_rate": _ints(row.get("quality_rate")),
            "type_num": _ints(row.get("type_num")),
            "upgrade_require": int(row.get("upgrade_require") or 0),
            "upgrade_specify": _ints(row.get("upgrade_specify")),
        }
    r = refresh.get(str(ACTIVITY_ID))
    if not r or r["type_num"] != [11, 2, 2] or r["quality_rate"] != [5, 10000]:
        raise SystemExit("unexpected intel_event_refresh row: %r" % (r,))

    # ---- activity_prefab
    prefab = G.parse_lua_data("game_config_default_activity_prefab").get("slot2") or {}
    p = prefab.get(str(ACTIVITY_ID)) or prefab.get(ACTIVITY_ID) or {}
    if int(p.get("activity_type") or 0) != 2705:
        raise SystemExit("activity %s type is not 2705: %r" % (ACTIVITY_ID, p.get("activity_type")))
    dur = _ints(p.get("duration"))
    ending = _ints(p.get("ending_reminder_seconds"))
    if len(dur) < 2 or dur[0] <= 0 or dur[1] <= 0:
        raise SystemExit("unexpected activity duration %r" % (dur,))
    if not ending:
        raise SystemExit("activity %s has no ending_reminder_seconds" % ACTIVITY_ID)
    activity = {
        "id": ACTIVITY_ID,
        "type": 2705,
        "name": str(p.get("activity_name") or "flame_and_fangs_ui_01"),
        "duration": dur[:2],
        "ending_reminder_seconds": ending[0],
        "calendar_rewards": _ints(p.get("calendar_show_reward")),
    }

    # ---- type 11 events in the parsed intel config (radar pool)
    ic_p = ROOT / "tools" / "intel_config.json"
    type11 = []
    if ic_p.exists():
        ic = json.loads(ic_p.read_text("utf-8"))
        type11 = sorted(int(k) for k, v in (ic.get("events") or {}).items()
                        if int(v.get("type") or 0) == 11)
    if len(type11) != 10:
        raise SystemExit("expected 10 type-11 intel events, got %r" % (len(type11),))

    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client Lua configs",
            "generator": "tools/gen_fire_crystal_leak_config.py",
            "activity_type": 2705,
            "estimated": ["schedule"],
        },
        "activity": activity,
        "schedule": {
            "anchor_day": 155,
            "cycle_seconds": 604800,
            "preview_seconds": ending[0],
            "active_seconds": dur[0],
            "redeem_seconds": dur[1],
            "estimated": True,
            "note": "weekly cycle anchored at crystal era day 155 (module 32): preview 12h, active 48h, redeem 24h, gap 84h",
        },
        "events": events,
        "store": store,
        "refresh": refresh,
        "rules": {
            "activity_id": ACTIVITY_ID,
            "currency_item": 610601,
            "leak_event_type": 11,
            "leak_event_ids": type11,
            "additional_rewards": [[610601, 1]],
            "store_tables": sorted(int(k) for k in store.keys()),
        },
    }
    dst = ROOT / "tools" / "fire_crystal_leak_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    print("  activity:", activity)
    print("  schedule:", out["schedule"])
    print("  event tables:", [(e["table_id"], e["condition"], e["currency"]) for e in events])
    print("  store rows per table:", {k: len(v) for k, v in sorted(store.items(), key=lambda kv: int(kv[0]))})
    print("  refresh:", r)
    print("  type-11 intel event ids:", type11)


if __name__ == "__main__":
    main()
