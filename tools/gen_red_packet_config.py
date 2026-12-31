"""Generate tools/red_packet_config.json from client v1.35.46 Lua configs.

Sources (client Lua chunks in tools/../lua_tmp / %TEMP%\\opencode\\lua_tmp):
  * red_packet_config  : 1 global row -> text_limit=28, text_limit_02=15,
                         refresh=1s, save_time=604800 (7d data retention),
                         compensate_mail/auto_reward_mail/without_alliance_mail,
                         refresh_lst_max=10, gift_limit = [1,10, 2,200, 3,5,
                         4,10, 5,10] (daily receive limit per red_packet_type),
                         collect_limit = [1,10] (LockCondition type 1 = Stove /
                         Furnace >= 10 to claim world-channel packets).
  * red_packet_reward  : 25 rows keyed 1..25.  Each row: red_packet_type
                         (1 Normal, 2 Vvip, 3 Furnace, 4 Birthday, 5 VipMonthly),
                         item (item id consumed on send), reward (total gems of
                         the support pool), times (claim slots), single_reward_limit
                         [min,max] per share, valid_time=86400 (24h claim window),
                         limit_send_world (0 = can share to world, 1 = cannot),
                         order/desc/desc_group/default_blessing/cover_blessing/
                         chat_tips, type=1 (RandomDiamond), reward_resource=101,
                         guarant/original (raw client fields kept as-is).
  * item_config        : 25 items with use_type=39 (RED_PACKET); each maps
                         result_condition[1] -> red_packet_reward id 1..25.
  * red_packet_chat    : 15 rows (birthday chat descriptions)
  * red_packet_desc    : 12 rule description rows (desc_group / condition)
  * game_proto_errcode : 18 red packet errors 16871..16888 + err_item_not_enough
                         (51) + err_item_can_not_use (52).

Rules derived from config + official item text (item descriptions 620209 /
620260 etc.):
  * Sending consumes 1 red packet item and publishes a packet to the alliance
    chat channel; when limit_send_world == 0 it is also published to world
    (world_index).  World packets require Furnace >= 10 (collect_limit[1]) to
    claim; the sender gets one direct pouch reward in single_reward_limit that
    is NOT counted toward the daily receive limit (official rule 4).
  * A packet has `times` claim slots and a support pool of `reward` gems
    (reward_resource); every successful claim receives a random share inside
    single_reward_limit, and the last claim receives the exact remaining pool,
    so the sum of claims equals `reward` and every share stays in range.
  * Daily receive limit is per red_packet_type (gift_limit), shared between
    alliance and world channels, reset at UTC midnight; sender reward is not
    counted.
  * Packets expire after valid_time (24h) and data is retained save_time (7d).
  * refresh is client/server rate limited by `refresh` seconds per channel.

Not decoded / estimated (honest limits):
  * guarant / original are raw client fields; their server-side bonus-pouch
    formula (official text mentions "Bonus Lucky Pouches ... 50% chance") is
    not recoverable from the client config alone, so it is kept but not wired.
  * The profanity filter has no client table; check_content enforces length
    (Unicode code points) and rejects control characters only.

Run:  python -X utf8 tools/gen_red_packet_config.py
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

ERROR_NAMES = (
    "err_red_packet_content_length_error",   # 16871
    "err_red_packet_content_illegal",        # 16872
    "err_red_packet_no_alliance",            # 16873
    "err_red_packet_jump_not_send_world",    # 16874
    "err_red_packet_conf_not_exist",         # 16875
    "err_red_packet_get_limit",              # 16876
    "err_red_packet_refresh_cd_limit",       # 16877
    "err_red_packet_not_exist",              # 16878
    "err_red_packet_already_get",            # 16879
    "err_red_packet_is_expire",              # 16880
    "err_red_packet_already_get_finish",     # 16881
    "err_red_packet_aid_error",              # 16882
    "err_red_packet_no_send_world",          # 16883
    "err_red_packet_generate_fail",          # 16884
    "err_red_packet_create_fail",            # 16885
    "err_red_packet_repeat_index",           # 16886
    "err_red_packet_not_get_self",           # 16887
    "err_red_packet_limit_send_world",       # 16888
    "err_item_not_enough",                   # 51
    "err_item_can_not_use",                  # 52
)


def main() -> None:
    raw_cfg = G.parse_lua_data("game_config_default_red_packet_config")["slot0"]
    if isinstance(raw_cfg, list):
        raw_cfg = raw_cfg[0]
    if not isinstance(raw_cfg, dict):
        raise SystemExit("red_packet_config global row missing")
    gift_limit_raw = [int(x) for x in (raw_cfg.get("gift_limit") or [])]
    if len(gift_limit_raw) % 2:
        raise SystemExit("odd gift_limit: %r" % (gift_limit_raw,))
    gift_limit = {str(gift_limit_raw[i]): int(gift_limit_raw[i + 1])
                  for i in range(0, len(gift_limit_raw), 2)}
    collect_limit = [int(x) for x in (raw_cfg.get("collect_limit") or [])]

    rows = G.parse_lua_data("game_config_default_red_packet_reward")["slot2"]
    if not isinstance(rows, list) or len(rows) != 25:
        raise SystemExit("expected 25 red_packet_reward rows, got %r" % (
            len(rows) if isinstance(rows, list) else type(rows),))

    item_cfg = G.parse_lua_data("game_config_default_item_config")["slot2"]
    item_rows = {}
    for iid, r in item_cfg.items():
        if not isinstance(r, dict) or int(r.get("use_type") or 0) != 39:
            continue
        rc = r.get("result_condition") or []
        if not isinstance(rc, list) or len(rc) != 1:
            raise SystemExit("red packet item %s bad result_condition %r" % (iid, rc))
        item_rows[int(iid)] = {
            "id": int(iid),
            "config_id": int(rc[0]),
            "name": str(r.get("name") or ""),
            "desc": str(r.get("desc") or ""),
            "icon": str(r.get("icon") or ""),
            "quality": int(r.get("quality") or 0),
            "order": int(r.get("order") or 0),
            "use_type": int(r.get("use_type") or 0),
            "use_limit": int(r.get("use_limit") or 0),
        }
    if len(item_rows) != 25:
        raise SystemExit("expected 25 use_type=39 items, got %d" % len(item_rows))

    rewards = {}
    by_item = {}
    for idx, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            raise SystemExit("bad reward row %d" % idx)
        iid = int(r.get("item") or 0)
        lim = [int(x) for x in (r.get("single_reward_limit") or [])]
        if len(lim) != 2 or lim[0] <= 0 or lim[0] > lim[1]:
            raise SystemExit("row %d bad single_reward_limit %r" % (idx, lim))
        total = int(r.get("reward") or 0)
        times = int(r.get("times") or 0)
        if total <= 0 or times <= 0:
            raise SystemExit("row %d bad reward/times" % idx)
        if not (times * lim[0] <= total <= times * lim[1]):
            raise SystemExit("row %d pool %d outside %d x [%d,%d]"
                             % (idx, total, times, lim[0], lim[1]))
        if iid not in item_rows or item_rows[iid]["config_id"] != idx:
            raise SystemExit("row %d item %d not mapped back to config %d"
                             % (idx, iid, idx))
        if iid in by_item:
            raise SystemExit("duplicate item %d" % iid)
        by_item[iid] = idx
        rewards[str(idx)] = {
            "id": idx,
            "red_packet_type": int(r.get("red_packet_type") or 0),
            "type": int(r.get("type") or 0),
            "item": iid,
            "reward": total,
            "reward_resource": int(r.get("reward_resource") or 0),
            "times": times,
            "single_reward_limit": lim,
            "valid_time": int(r.get("valid_time") or 0),
            "limit_send_world": int(r.get("limit_send_world") or 0),
            "order": int(r.get("order") or 0),
            "desc": int(r.get("desc") or 0),
            "desc_group": int(r.get("desc_group") or 0),
            "default_blessing": str(r.get("default_blessing") or ""),
            "cover_blessing": str(r.get("cover_blessing") or ""),
            "chat_tips": [int(x) for x in (r.get("chat_tips") or [])],
            "guarant": int(r.get("guarant") or 0),
            "original": int(r.get("original") or 0),
        }
    if set(int(x["config_id"]) for x in item_rows.values()) != set(range(1, 26)):
        raise SystemExit("item_config result_condition does not cover 1..25")

    types = {"Normal": 1, "Vvip": 2, "Furnace": 3, "Birthday": 4,
             "VipMonthly": 5, "BestZoneNew": 6}
    blocked = [6]
    expected_type_counts = {1: 1, 2: 1, 3: 20, 4: 2, 5: 1}
    got_counts = {}
    for row in rewards.values():
        got_counts[row["red_packet_type"]] = got_counts.get(row["red_packet_type"], 0) + 1
    if got_counts != expected_type_counts:
        raise SystemExit("unexpected red packet type counts %r" % got_counts)
    if [rewards["1"]["reward"], rewards["1"]["times"], rewards["1"]["single_reward_limit"],
            rewards["1"]["valid_time"], rewards["1"]["limit_send_world"]] != \
            [20000, 10, [500, 5000], 86400, 0]:
        raise SystemExit("row 1 mismatch")
    if [rewards["2"]["reward"], rewards["2"]["times"], rewards["2"]["single_reward_limit"],
            rewards["2"]["limit_send_world"]] != [300000, 100, [800, 8000], 0]:
        raise SystemExit("row 2 mismatch")
    if [rewards["3"]["reward"], rewards["3"]["times"], rewards["3"]["single_reward_limit"],
            rewards["3"]["limit_send_world"]] != [5000, 10, [50, 1250], 1]:
        raise SystemExit("row 3 mismatch")
    if [rewards["22"]["reward"], rewards["22"]["times"],
            rewards["22"]["single_reward_limit"], rewards["22"]["limit_send_world"]] != \
            [20000, 20, [200, 2000], 1]:
        raise SystemExit("row 22 mismatch")
    if [rewards["24"]["reward"], rewards["24"]["times"],
            rewards["24"]["single_reward_limit"], rewards["24"]["limit_send_world"]] != \
            [20000, 10, [500, 5000], 0]:
        raise SystemExit("row 24 mismatch")
    if [rewards["25"]["item"], rewards["25"]["red_packet_type"],
            rewards["25"]["reward"], rewards["25"]["times"]] != [620306, 4, 20000, 20]:
        raise SystemExit("row 25 mismatch")

    chat = G.parse_lua_data("game_config_default_red_packet_chat")["slot0"]
    desc = G.parse_lua_data("game_config_default_red_packet_desc")["slot1"]
    if not isinstance(chat, list) or len(chat) != 15:
        raise SystemExit("expected 15 red_packet_chat rows")
    if not isinstance(desc, list) or len(desc) != 12:
        raise SystemExit("expected 12 red_packet_desc rows")

    err_text = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="replace")
    errors = {}
    for name in ERROR_NAMES:
        m = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(name), err_text)
        if not m:
            raise SystemExit("errcode missing: %s" % name)
        errors[name] = int(m.group(1))
    if [errors[n] for n in ERROR_NAMES[:18]] != list(range(16871, 16889)):
        raise SystemExit("unexpected red packet error ids: %r" % errors)
    if errors["err_item_not_enough"] != 51 or errors["err_item_can_not_use"] != 52:
        raise SystemExit("unexpected item error ids")

    out = {
        "meta": {
            "source": "client red_packet_config + red_packet_reward + item_config"
                      "(use_type=39) + red_packet_chat + red_packet_desc + "
                      "game_proto_errcode (v1.35.46)",
            "schedule_estimated": False,
            "rules": [
                "25 config rows across types 1 Normal / 2 Vvip / 3 Furnace / "
                "4 Birthday / 5 VipMonthly (6 BestZoneNew is blocked client-side, "
                "no reward row exists)",
                "send consumes 1 item (item_config.result_condition[1] -> config id), "
                "publishes alliance packet (index) and, when limit_send_world==0 and "
                "is_send_world, a world alias (world_index)",
                "sender direct pouch reward: random in single_reward_limit, resource "
                "reward_resource, NOT counted toward daily receive limit",
                "claim pool: reward split across times slots, each claim in "
                "single_reward_limit, last claim gets exact remainder; sum == reward",
                "daily receive limit per red_packet_type from gift_limit, shared by "
                "alliance + world, UTC midnight reset; sender bonus excluded",
                "world channel claim requires Furnace >= collect_limit[1] (10); "
                "packet valid_time=86400s claim window, save_time=604800s retention",
                "refresh cooldown = refresh seconds per channel; text max = text_limit "
                "(28) Unicode code points (special-language limit 15 is client locale "
                "specific; server enforces the general 28)",
                "estimated: profanity filter has no client table -> control characters "
                "rejected as illegal; guarant/original raw fields are not wired "
                "(bonus-pouch 50% formula is not recoverable from client config)",
            ],
        },
        "global": {
            "compensate_mail": int(raw_cfg.get("compensate_mail") or 0),
            "auto_reward_mail": int(raw_cfg.get("auto_reward_mail") or 0),
            "without_alliance_mail": int(raw_cfg.get("without_alliance_mail") or 0),
            "text_limit": int(raw_cfg.get("text_limit") or 0),
            "text_limit_02": int(raw_cfg.get("text_limit_02") or 0),
            "text_limit_02_language": list(raw_cfg.get("text_limit_02_language") or []),
            "refresh": int(raw_cfg.get("refresh") or 0),
            "save_time": int(raw_cfg.get("save_time") or 0),
            "refresh_lst_max": int(raw_cfg.get("refresh_lst_max") or 0),
            "gift_limit": gift_limit,
            "collect_limit": collect_limit,
        },
        "types": types,
        "blocked_types": blocked,
        "records": {
            "record_expire_time": 172800,
            "world_channel_red_packet_expire_time": 60,
            "like_from_uid": 111,
        },
        "rewards": rewards,
        "items": {str(k): v for k, v in sorted(item_rows.items())},
        "chat": chat,
        "desc": desc,
        "errors": errors,
    }
    out_path = ROOT / "tools" / "red_packet_config.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print("wrote %s: rewards=%d items=%d types=%r gift_limit=%r collect_limit=%r"
          % (out_path, len(rewards), len(item_rows), got_counts, gift_limit,
             collect_limit))
    print("errors: %d" % len(errors))


if __name__ == "__main__":
    main()
