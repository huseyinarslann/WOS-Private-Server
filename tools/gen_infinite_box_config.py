"""Generate tools/infinite_box_config.json from client v1.35.46 Lua configs.

Sources:
  * activity_prefab[2510001] : activity_type 2510, infinite_box_01,
                               duration [172800, 0] = 2 days (48h)
  * infinite_box_main        : 18 rows = 6 server-day groups x 3 Furnace
                               bands (StoveLevelRange [25,min,max]):
                                 server group 1: OpenServerDayRange [23,1,69]
                                 group 2: [91,70,154]
                                 group 3: BattleFieldDayRange [24,155,224]
                                 group 4: [24,225,322]
                                 group 5: [24,323,490]
                                 group 6: BuildMeta defaults [24,491,999999]
                               Furnace 0-21 -> reward_group pair [a,b] per group;
                               Furnace 22-29 -> [3,4]; Furnace 30+ -> [5,6],
                               [7,8], [9,10], [11,12], [13,14], [15,16].
  * infinite_box_gift        : 496 rows = 16 reward groups x 31 orders.
                               Each group: FPFFP... pattern = 21 free gifts
                               (recharge_idx 0) and 10 paid gifts
                               (recharge_idx 4800000..4800159) interleaved at
                               orders 2,5,8,11,14,17,20,23,26,29.  Gift rewards
                               are [item, count] pairs; paid rows also carry
                               alliance_gift levels (90101..90105).
  * infinite_box_recharge    : 160 recharge_idx -> payment_id rows (empty table
                               rows use BuildMeta default payment_id 109999);
                               activity_id 2510001.
  * game_proto_errcode       : 9901 conf_not_exist, 9902 not_free_reward,
                               9903 recharge_id_not_match, 9904 already_buy,
                               9905 group_not_exist, 9906
                               cur_order_cannot_change.

Schedule (ESTIMATED; activity_prefab only defines the 48h duration):
  every 28 days anchored to the server open UTC midnight; active window is
  cycle_start + 2 days .. +4 days (server days 3-4 of each 28-day cycle,
  window 172800s), serial_no = cycle index + 1.  Changing reward group is
  only allowed before the first order is claimed (cur_order == 1 and no
  paid purchase mark), otherwise err_infinite_box_cur_order_cannot_change
  (9906).  Paid gifts require the real-money recharge flow (payment_id) which
  has no client game protocol / payment provider in this server; internal
  helper apply_paid_order validates config and fulfillment for future payment
  integration, while the client request path only claims free orders.

Run:  python -X utf8 tools/gen_infinite_box_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA
ACTIVITY_ID = 2510001


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def main() -> None:
    ap = G.parse_lua_data("game_config_default_activity_prefab")["slot2"]
    act = ap.get(ACTIVITY_ID) or ap.get(str(ACTIVITY_ID))
    if not isinstance(act, dict):
        raise SystemExit("activity_prefab[%d] missing" % ACTIVITY_ID)
    dur = [int(x) for x in (act.get("duration") or [])]
    if dur != [172800, 0] or int(act.get("activity_type") or 0) != 2510:
        raise SystemExit("unexpected activity_prefab row: %r" % (act,))

    main_d = G.parse_lua_data("game_config_default_infinite_box_main")["slot2"]
    raw_rows = []
    if isinstance(main_d.get("_list"), list):
        raw_rows.extend(main_d["_list"])
    for k, v in main_d.items():
        if isinstance(v, dict) and str(k).isdigit():
            raw_rows.append(v)
    main_rows = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        sc = [int(x) for x in (r.get("server_condition") or [])]
        pc = [int(x) for x in (r.get("personal_condition") or [])]
        rg = [int(x) for x in (r.get("reward_group") or [])]
        if len(sc) != 3 or len(pc) != 3 or len(rg) != 2:
            raise SystemExit("bad infinite_box_main row: %r" % (r,))
        main_rows.append({
            "server_condition_group": int(r.get("server_condition_group") or 0),
            "server_condition": sc,
            "personal_condition": pc,
            "reward_group": rg,
            "activity_id": int(r.get("activity_id") or ACTIVITY_ID),
        })
    if len(main_rows) != 18:
        raise SystemExit("expected 18 infinite_box_main rows, got %d" % len(main_rows))
    if sorted(set(r["reward_group"][0] for r in main_rows)) != list(range(1, 17, 2)):
        raise SystemExit("unexpected reward groups: %r" % (main_rows,))
    if any(r["personal_condition"][0] != 25 for r in main_rows):
        raise SystemExit("unexpected personal condition type")
    if any(r["activity_id"] != ACTIVITY_ID for r in main_rows):
        raise SystemExit("unexpected activity id in main rows")

    raw_gifts = G.parse_lua_data("game_config_default_infinite_box_gift")["slot2"]
    gifts: dict[str, dict[str, dict]] = {}
    for r in raw_gifts:
        if not isinstance(r, dict):
            continue
        rg = int(r.get("reward_group") or 0)
        order = int(r.get("gift_order") or 0)
        if rg <= 0 or order <= 0:
            continue
        rc = int(r.get("recharge_idx") or 0)
        row = {
            "order": order,
            "reward_group": rg,
            "price": int(r.get("ori_diamonds_price") or 0),
            "recharge_idx": rc,
            "alliance_gift": int(r.get("alliance_gift") or 0),
            "reward": pairs(r.get("gift_reward") or []),
            "free": rc == 0,
        }
        if not row["reward"]:
            raise SystemExit("empty gift reward at group %d order %d" % (rg, order))
        gifts.setdefault(str(rg), {})[str(order)] = row
    if sorted(int(k) for k in gifts) != list(range(1, 17)):
        raise SystemExit("unexpected gift groups %r" % sorted(gifts))
    for rg, rows in gifts.items():
        if sorted(int(k) for k in rows) != list(range(1, 32)):
            raise SystemExit("group %s orders mismatch" % rg)
        seq = "".join("F" if rows[str(i)]["free"] else "P" for i in range(1, 32))
        if seq != "FPFFPFFPFFPFFPFFPFFPFFPFFPFFPFF":
            raise SystemExit("group %s free/paid pattern %s" % (rg, seq))

    raw_rc = G.parse_lua_data("game_config_default_infinite_box_recharge")["slot1"]
    default_pid = 109999
    recharge = {}
    for k, v in raw_rc.items():
        if not str(int(k)).isdigit() and not isinstance(k, int):
            continue
        rid = int(k)
        if not (4800000 <= rid <= 4800159):
            continue
        v = v if isinstance(v, dict) else {}
        recharge[str(rid)] = {
            "recharge_idx": rid,
            "payment_id": int(v.get("payment_id") or default_pid),
            "activity_id": ACTIVITY_ID,
        }
    if len(recharge) != 160:
        raise SystemExit("expected 160 recharge rows, got %d" % len(recharge))
    refs = {int(r["recharge_idx"]) for rows in gifts.values()
            for r in rows.values() if r["recharge_idx"] > 0}
    missing = sorted(refs - {int(k) for k in recharge})
    if missing:
        raise SystemExit("gift recharge_idx missing in recharge table: %r" % missing)

    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    err_names = ("err_infinite_box_conf_not_exist",
                 "err_infinite_box_not_free_reward",
                 "err_infinite_box_recharge_id_not_match",
                 "err_infinite_box_already_buy",
                 "err_infinite_box_group_not_exist",
                 "err_infinite_box_cur_order_cannot_change")
    errors = {}
    for n in err_names:
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(n), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % n)
        errors[n] = int(m.group(1))
    if list(errors.values()) != [9901, 9902, 9903, 9904, 9905, 9906]:
        raise SystemExit("unexpected infinite_box errors: %r" % errors)

    out = {
        "meta": {
            "source": "client activity_prefab[2510001] + infinite_box_main + "
                      "infinite_box_gift + infinite_box_recharge + game_proto_errcode "
                      "(v1.35.46)",
            "activity_id": ACTIVITY_ID,
            "activity_type": 2510,
            "activity_name": str(act.get("activity_name") or ""),
            "duration": dur,
            "schedule_estimated": True,
            "rules": [
                "activity window: 28-day cycle anchored to server open UTC midnight; "
                "open window = cycle_start + 172800s .. +345600s (48h, server days "
                "3-4 of each cycle); serial_no = cycle index + 1 (ESTIMATED schedule)",
                "main_conditions: 6 server-day groups x 3 Furnace bands (StoveLevelRange "
                "[25,min,max]): server day 1-69 / 70-154 / 155-224 / 225-322 / 323-490 / "
                "491+; Furnace 0-21, 22-29, 30+ -> reward_group pair",
                "state: cur_order starts at 1; reward_group defaults to the first id of "
                "the matching reward_group pair; reward_group_arr is the pair; "
                "buy_gift_mark records paid purchases only (free claims advance cur_order)",
                "get_reward: claims current order gift only when recharge_idx==0 (free); "
                "paid order -> 9902 err_infinite_box_not_free_reward; missing order conf "
                "-> 9901; grants gift_reward via resource ledger+backpack, advances "
                "cur_order and pushes notify_infinite_box_info + resource/backpack updates",
                "change_group: group must be in reward_group_arr (else 9905); only allowed "
                "while cur_order==1 and no paid purchase (else 9906); pushes updated info",
                "paid gifts need the real-money payment_id flow (no client req/payment "
                "provider here); internal apply_paid_order validates recharge_idx/current "
                "order and grants the gift for future payment integration, not exposed to "
                "the client protocol",
            ],
        },
        "activity": {
            "id": ACTIVITY_ID,
            "type": int(act.get("activity_type") or 2510),
            "name": str(act.get("activity_name") or ""),
            "duration": dur,
            "open_seconds": 172800,
        },
        "schedule": {
            "cycle_seconds": 2419200,
            "open_offset_seconds": 172800,
            "open_seconds": 172800,
            "anchor": "server_open_utc_midnight",
            "estimated": True,
        },
        "main_conditions": main_rows,
        "gifts": gifts,
        "recharge": recharge,
        "default_payment_id": default_pid,
        "errors": errors,
    }
    dst = ROOT / "tools" / "infinite_box_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("infinite_box_config.json: main rows", len(main_rows),
          "| gift groups", len(gifts), "| gifts",
          sum(len(v) for v in gifts.values()), "| recharge", len(recharge),
          "| errors", errors)


if __name__ == "__main__":
    main()
