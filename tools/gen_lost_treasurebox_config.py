"""Generate tools/lost_treasurebox_config.json from client v1.35.46 Lua configs.

Sources (client Lua chunks, decompiled into lua_tmp / %TEMP%\\opencode):
  * game_config_default_activity_prefab[2706001/2706002]:
      activity_type 2706 (FiveDaysRecharge), activity_name "lost_treasurebox_ui_1",
      calendar_desc/slogan "lost_treasurebox_ui_2", func_des 45,
      duration [518400, 0] = 6 days for 2706001 and [604800, 0] = 7 days for
      2706002 (BuildMeta default), calendar_show_reward [500240,600024,
      200105,100004].
  * game_config_default_lost_treasurebox: 7 rows (group 8..14):
      group 8  activity 2706001 condition_1 [24,1,999999]    (fallback)
      group 9  activity 2706002 [23,1,69]                     (server days 1-69)
      group 10 activity 2706002 [91,70,154]                   (70-154)
      group 11 activity 2706002 [24,155,224]                  (155-224)
      group 12 activity 2706002 [24,225,322]                  (225-322)
      group 13 activity 2706002 [24,323,448]                  (323-448)
      group 14 activity 2706002 [24,449,999999]               (449+)
      calendar_show [500220,510001,500231,500240] for groups 8/9 and
      [100081,500220,510001,500240] default for groups 10..14.
  * game_config_default_lost_treasurebox_conf: 1 row condition [3000000]
      (client GetRewardOrder uses order_2 when total recharge >= condition[1];
      in these groups order_1 and order_2 are identical).
  * game_config_default_lost_treasurebox_gift: 14 rows x 5 daily_gift_unlock
      gift ids.  Activity group id indexes this table (groups 8..14 ->
      rows 8..14, e.g. group 9 = 4011841..4011881).
  * game_config_default_lost_treasurebox_grand_prix: 14 rows indexed by group;
      rows 8..14 carry reward (choice pool of [item,count] pairs), reissue_reward
      (first reward pair; used by server as unclaimed grand-prize mail fallback),
      order_1/order_2 (UI cycling order indexes).
  * game_config_default_gift_config: 35 referenced gift rows for groups 8..14:
      payment_id 110499, gift_reward / gift_show_reward [item,count] pairs,
      discount, alliance_gift (90101), gift_group.
  * game_config_default_payment_config[110499]: price 4.99, cents 499,
      google/ios/primer product com.gof.whiteoutsurvival.gem05.
  * game_config_default_drop_conf[800601]: systemconfig.lost_treasurebox.day_gift
      daily free chest: 10 weighted [item,count,weight] entries (weights sum
      10000; probabilities 10/10/2/12/12/12/12/10/10/10%).
  * systemconfig.lost_treasurebox: mail_id 10079, day_gift 800601.
  * game_proto_errcode: 10501 already_get, 10502 conf_not_exist, 10503
      gift_first.

Schedule (ESTIMATED; not present in client config):
  every 28 days anchored to server open UTC midnight; active window starts at
  cycle_start + 7 days (server day 8) and lasts the matched activity prefab's
  duration (7 days for 2706002, 6 days for fallback 2706001).  Group is fixed
  at the window start using the client conditions (iterating rows in order and
  keeping the last matching row so the specific day-range groups override the
  group-8 fallback).  serial_no = cycle index + 1.

Premium purchases require the real-money payment flow (gift_config.payment_id
110499).  No client purchase request exists in the game protocol, so the
client path can claim the daily free reward and set/claim the grand reward once
the five gift packs are marked purchased; server-side apply_purchase() is an
internal fulfillment hook for a future payment integration (validated by
tests, not exposed to clients).

Run:  python -X utf8 tools/gen_lost_treasurebox_config.py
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
CYCLE_SECONDS = 28 * 86400
OPEN_OFFSET_SECONDS = 7 * 86400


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
    activities = {}
    for aid in (2706001, 2706002):
        act = ap.get(aid) or ap.get(str(aid))
        if not isinstance(act, dict):
            raise SystemExit("activity_prefab[%d] missing" % aid)
        dur = [int(x) for x in (act.get("duration") or [])]
        if int(act.get("activity_type") or 0) != 2706 or len(dur) < 2:
            raise SystemExit("unexpected activity_prefab[%d]: %r" % (aid, act))
        activities[str(aid)] = {
            "id": aid,
            "type": int(act.get("activity_type") or 2706),
            "name": str(act.get("activity_name") or ""),
            "duration": dur,
            "open_seconds": int(dur[0]),
            "func_des": int(act.get("func_des") or 0),
            "calendar_desc": str(act.get("calendar_desc") or ""),
            "calendar_color": str(act.get("calendar_color") or ""),
            "calendar_show_reward": [int(x) for x in (act.get("calendar_show_reward") or [])],
            "priority": int(act.get("priority") or 0),
        }
    if (activities["2706001"]["open_seconds"] != 518400
            or activities["2706002"]["open_seconds"] != 604800
            or activities["2706002"]["name"] != "lost_treasurebox_ui_1"):
        raise SystemExit("unexpected activity durations/names: %r" % activities)

    raw_groups = G.parse_lua_data("game_config_default_lost_treasurebox")["slot2"]
    groups = []
    for r in raw_groups:
        if not isinstance(r, dict):
            continue
        cond = [int(x) for x in (r.get("condition_1") or [])]
        if len(cond) != 3:
            raise SystemExit("bad lost_treasurebox condition: %r" % (r,))
        groups.append({
            "group": int(r.get("group") or 0),
            "activity_prefab_id": int(r.get("activity_prefab_id") or 0),
            "condition_1": cond,
            "calendar_show": [int(x) for x in (r.get("calendar_show") or [])],
        })
    if [g["group"] for g in groups] != list(range(8, 15)):
        raise SystemExit("unexpected groups: %r" % groups)
    expected_cond = {8: (24, 1, 999999), 9: (23, 1, 69), 10: (91, 70, 154),
                     11: (24, 155, 224), 12: (24, 225, 322),
                     13: (24, 323, 448), 14: (24, 449, 999999)}
    for g in groups:
        if tuple(g["condition_1"]) != expected_cond[g["group"]]:
            raise SystemExit("condition mismatch group %s: %r" % (g["group"], g))
        exp_prefab = 2706001 if g["group"] == 8 else 2706002
        if g["activity_prefab_id"] != exp_prefab:
            raise SystemExit("prefab mismatch group %s" % g["group"])

    conf = G.parse_lua_data("game_config_default_lost_treasurebox_conf")["slot0"]
    if not isinstance(conf, list) or len(conf) != 1:
        raise SystemExit("unexpected lost_treasurebox_conf: %r" % (conf,))
    conf_condition = [int(x) for x in (conf[0].get("condition") or [])]
    if conf_condition != [3000000]:
        raise SystemExit("unexpected conf condition: %r" % (conf_condition,))

    raw_gift_unlock = G.parse_lua_data("game_config_default_lost_treasurebox_gift")["slot0"]
    if not isinstance(raw_gift_unlock, list) or len(raw_gift_unlock) != 14:
        raise SystemExit("expected 14 lost_treasurebox_gift rows")
    gift_unlock = {}
    for idx, row in enumerate(raw_gift_unlock, 1):
        ids = [int(x) for x in (row.get("daily_gift_unlock") or [])]
        if len(ids) != 5:
            raise SystemExit("daily_gift_unlock row %d has %d ids" % (idx, len(ids)))
        gift_unlock[str(idx)] = ids

    raw_gp = G.parse_lua_data("game_config_default_lost_treasurebox_grand_prix")["slot2"]
    if not isinstance(raw_gp, list) or len(raw_gp) != 14:
        raise SystemExit("expected 14 grand_prix rows, got %r" % (len(raw_gp),))
    grand = {}
    for gi in range(8, 15):
        r = raw_gp[gi - 1]
        if not isinstance(r, dict):
            raise SystemExit("grand_prix row %d missing defaults: %r" % (gi, r))
        rew = pairs(r.get("reward") or [])
        reissue = pairs(r.get("reissue_reward") or [])
        if not rew or not reissue:
            raise SystemExit("grand_prix row %d empty reward/reissue" % gi)
        ids = [p[0] for p in rew]
        if len(set(ids)) != len(ids):
            raise SystemExit("grand_prix row %d duplicate reward item ids %r" % (gi, ids))
        if reissue[0] != rew[0]:
            raise SystemExit("grand_prix row %d reissue != first reward: %r vs %r"
                             % (gi, reissue[0], rew[0]))
        o1 = [int(x) for x in (r.get("order_1") or [])]
        o2 = [int(x) for x in (r.get("order_2") or [])]
        if not o1 or not o2 or o1 != o2:
            raise SystemExit("grand_prix row %d unexpected orders" % gi)
        grand[str(gi)] = {
            "group": gi,
            "reward": rew,
            "reward_item_ids": ids,
            "reissue_reward": reissue,
            "order_1": o1,
            "order_2": o2,
        }
    if grand["8"]["reward"] != [[500220, 40], [200103, 120], [510001, 35],
                               [500231, 70], [500240, 35], [600020, 10000]]:
        raise SystemExit("group 8 grand reward mismatch")
    if grand["14"]["reward"][0] != [100081, 500] or grand["14"]["reissue_reward"] != [[100081, 500]]:
        raise SystemExit("group 14 grand reward mismatch")

    gift_cfg = G.parse_lua_data("game_config_default_gift_config")["slot2"]
    pay_cfg = G.parse_lua_data("game_config_default_payment_config")["slot2"]
    used_gifts = []
    for gi in range(8, 15):
        used_gifts.extend(gift_unlock[str(gi)])
    if len(used_gifts) != 35 or len(set(used_gifts)) != 35:
        raise SystemExit("expected 35 unique used gift ids")
    gift_packs = {}
    for gid in used_gifts:
        row = gift_cfg.get(gid) or gift_cfg.get(str(gid))
        if not isinstance(row, dict):
            raise SystemExit("gift_config[%d] missing" % gid)
        pid = int(row.get("payment_id") or 0)
        prow = pay_cfg.get(pid) or pay_cfg.get(str(pid))
        if not isinstance(prow, dict):
            raise SystemExit("payment_config[%d] missing" % pid)
        gr = pairs(row.get("gift_reward") or [])
        gsr = pairs(row.get("gift_show_reward") or [])
        if not gr:
            raise SystemExit("gift_config[%d] empty gift_reward" % gid)
        gift_packs[str(gid)] = {
            "gift_id": gid,
            "gift_group": int(row.get("gift_group") or 0),
            "payment_id": pid,
            "price": float(prow.get("price") or 0),
            "cents": int(prow.get("cents") or 0),
            "product": str(prow.get("google_payment") or prow.get("ios_payment") or ""),
            "gift_name": str(row.get("gift_name") or ""),
            "gift_reward": gr,
            "gift_show_reward": gsr,
            "discount": list(row.get("discount") or []),
            "alliance_gift": int(row.get("alliance_gift") or 0),
            "purchase_num": int(row.get("purchase_num") or 1),
        }
    if any(g["payment_id"] != 110499 or g["cents"] != 499
           for g in gift_packs.values()):
        raise SystemExit("unexpected gift payment data")
    if gift_packs["4011841"]["gift_reward"][0] != [101, 2500]:
        raise SystemExit("gift 4011841 reward mismatch: %r"
                         % (gift_packs["4011841"]["gift_reward"],))

    drop_all = G.parse_lua_data("game_config_default_drop_conf")
    def find_drop(obj, did):
        if isinstance(obj, dict):
            for key in (did, str(did)):
                if key in obj and isinstance(obj[key], dict):
                    return obj[key]
            for v in obj.values():
                got = find_drop(v, did)
                if got is not None:
                    return got
        return None
    drop = find_drop(drop_all, 800601)
    if not isinstance(drop, dict):
        raise SystemExit("drop_conf[800601] missing")
    rates = [int(x) for x in (drop.get("rates") or [])]
    if len(rates) % 3 or len(rates) != 30:
        raise SystemExit("unexpected drop 800601 rates length %d" % len(rates))
    entries = []
    for i in range(0, len(rates), 3):
        entries.append({"item": int(rates[i]), "count": int(rates[i + 1]),
                        "weight": int(rates[i + 2])})
    if sum(e["weight"] for e in entries) != 10000:
        raise SystemExit("drop 800601 weights do not sum to 10000")
    if [e["weight"] for e in entries] != [1000, 1000, 200, 1200, 1200,
                                          1200, 1200, 1000, 1000, 1000]:
        raise SystemExit("unexpected drop 800601 weights: %r" % entries)
    if entries[-1]["item"] != 100002 or entries[-1]["count"] != 5:
        raise SystemExit("drop 800601 last entry mismatch")

    sys_text = (TMP / "game_config_default_systemconfig.lua").read_text(
        "utf-8", errors="replace")
    pos = sys_text.find("return {")
    if pos < 0:
        raise SystemExit("systemconfig return table missing")
    bpos = sys_text.find("{", pos)
    bend = G._balanced(sys_text, bpos)
    sys_raw = G._parse_table_value(sys_text[bpos + 1:bend], {})
    ltb_sys = sys_raw.get("lost_treasurebox") if isinstance(sys_raw, dict) else None
    if not isinstance(ltb_sys, dict) or int(ltb_sys.get("mail_id") or 0) != 10079 \
            or int(ltb_sys.get("day_gift") or 0) != 800601:
        raise SystemExit("systemconfig.lost_treasurebox mismatch: %r" % (ltb_sys,))

    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    err_names = ("err_lost_treasurebox_already_get",
                 "err_lost_treasurebox_conf_not_exist",
                 "err_lost_treasurebox_gift_first")
    errors = {}
    for n in err_names:
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(n), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % n)
        errors[n] = int(m.group(1))
    if list(errors.values()) != [10501, 10502, 10503]:
        raise SystemExit("unexpected errors: %r" % errors)

    out = {
        "meta": {
            "source": "client activity_prefab[2706001/2706002] + "
                      "lost_treasurebox + lost_treasurebox_conf + "
                      "lost_treasurebox_gift + lost_treasurebox_grand_prix + "
                      "gift_config + payment_config[110499] + drop_conf[800601] "
                      "+ systemconfig.lost_treasurebox + game_proto_errcode "
                      "(v1.35.46)",
            "schedule_estimated": True,
            "rules": [
                "activity type 2706 (FiveDaysRecharge), name "
                "lost_treasurebox_ui_1; prefab 2706001 duration 6 days, "
                "prefab 2706002 duration 7 days",
                "groups 8..14 conditions: specific server-day groups 9..14 "
                "(1-69, 70-154, 155-224, 225-322, 323-448, 449+) override the "
                "group-8 BattleFieldDay fallback; group fixed at event start",
                "5 daily gift tabs unlock at start_ts + (day-1)*86400 for "
                "day 1..5; all 5 packs must be purchased before grand reward; "
                "per-tab gift id from lost_treasurebox_gift[group]",
                "daily free reward: once per UTC day while open from drop "
                "800601 weighted entries (sum weights 10000)",
                "grand reward: choose one item id from grand_prix[group].reward "
                "via set_grand_idx, then claim it once after all 5 gifts are "
                "purchased; selected pair count is granted",
                "unclaimed grand reward after event end for an eligible "
                "(all 5 gifts bought) state: server mails grand_prix[group]."
                "reissue_reward using systemconfig.lost_treasurebox.mail_id "
                "10079 (reissue semantics ESTIMATED)",
                "premium gift purchase needs real-money payment_id 110499 "
                "(4.99 USD); no client purchase protocol exists here, so "
                "internal apply_purchase() is the future payment hook and is "
                "not exposed to clients",
                "ESTIMATED schedule: 28-day cycle anchored to server open UTC "
                "midnight; active window starts cycle_start + 7 days (server "
                "day 8) and lasts the group's prefab duration; serial = cycle+1",
            ],
        },
        "schedule": {
            "cycle_seconds": CYCLE_SECONDS,
            "open_offset_seconds": OPEN_OFFSET_SECONDS,
            "estimated": True,
        },
        "system": {"mail_id": int(ltb_sys["mail_id"]),
                   "day_gift": int(ltb_sys["day_gift"])},
        "conf": {"condition": conf_condition},
        "activity_prefabs": activities,
        "groups": groups,
        "gift_unlock": gift_unlock,
        "gift_packs": gift_packs,
        "grand_prix": grand,
        "drop": {"id": 800601, "get_desc": int(drop.get("get_desc") or 0),
                 "entries": entries, "total_weight": 10000},
        "errors": errors,
    }
    p = ROOT / "tools" / "lost_treasurebox_config.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote %s: prefabs=%d groups=%d gift_unlock=%d gift_packs=%d "
          "grand_prix=%d drop_entries=%d errors=%r"
          % (p, len(activities), len(groups), len(gift_unlock),
             len(gift_packs), len(grand), len(entries), errors))


if __name__ == "__main__":
    main()
