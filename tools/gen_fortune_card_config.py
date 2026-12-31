"""Generate tools/fortune_card_config.json from client v1.35.46 Lua configs.

Fortune Card / Divination Room (Mia's Fortune Hut) - activity 2703001, type
2703 (DivinationRoom).

Sources (decompiled into lua_tmp; chunks under research/luachunks):
  * activity_prefab[2703001]: activity_name fortune_card_ui_1, type 2703,
    duration [172800, 0] (2 days).
  * systemconfig.fortune_card: cost_item 600029 (Fortune Token), times 3,
    times_super 9, number 2, resources_id 711, record_max_number 100,
    broadcast_number 50, mail 10034, first_grand_prize_probability
    [nil,nil,10,20,40,100].
  * systemconfig_client.fortune_card: record_limit 10, move_speed 100,
    reward_number [3,2,1,1,1,1] (3 cards Pool I, 2 Pool II, 1 each III-VI).
  * fortune_card_conf (8 rows, slot2 BuildMeta defaults group=1,
    calendar_show=[100081,500240,200103,100004]): calendar_id 1..8 ->
    group 1 (rows 1..2) and groups 101..106 (rows 3..8).
  * fortune_card_ticket: opened count 0..9 -> draw cost 1/2/3/4/6/8/12/15/
    20/25 tokens; reset cost 15/14/13/10/6/5/4/3/2/1; row 10 -> 0/0.
  * fortune_card_gift: free daily gift 600029 x1, 100013 x10, 100023 x10,
    100033 x2, 100043 x1.
  * fortune_card_extra_reward (28 rows, slot2 BuildMeta defaults group=106,
    consume=750, reward=[600029,12,200203,1,200303,1]): per group 4 boxes
    at consumed tokens 20/100/250/750.
  * fortune_card_choose_reward (28 rows, slot1 BuildMeta defaults
    group=106, sort=4, item=[500240,18]): 4 wish rewards per group id
    10001..10028 (item [id, count]).
  * fortune_card_random_pool (190 rows, slot2 BuildMeta defaults
    reward_group=101, reward_group_c=1, rate_c=488, reward_type=1,
    rate=100, reward=[200104,1], group=[101..106]): stage pools keyed by
    (group, reward_group_c 1..6), rate_c sums 10000 per pool; reward_type 2
    rows hold multiplier reward [2/3/4/5].
  * fortune_card_reward (70 rows, slot1 BuildMeta defaults slot=10,
    reward_group=101, reward_group_c=1, type=1, group=106, rate=767,
    rate_c=767): 10 card positions per group; type 1 rows describe side
    reward stages (3+2+1+1+1+1), the type 2 row (reward_group_c 0) is the
    wish slot; rate_c sums 10000 per group = wish position probability.
  * daily_integral_reward active_reward_client: entries [activity_id,item,
    count,...]; activity 2703001 -> 600029 x1/1/1/2/2/5 at integral
    40/80/120/160/215/270.
  * errors: err_fortune_card_already_get = 10151.

Run:  python -X utf8 tools/gen_fortune_card_config.py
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

TMP = G.TMP_LUA
OUT = Path(__file__).resolve().parent / "fortune_card_config.json"

NEEDED = (
    "game_config_default_activity_prefab",
    "game_config_default_systemconfig",
    "game_config_default_systemconfig_client",
    "game_config_default_fortune_card_conf",
    "game_config_default_fortune_card_ticket",
    "game_config_default_fortune_card_gift",
    "game_config_default_fortune_card_extra_reward",
    "game_config_default_fortune_card_choose_reward",
    "game_config_default_fortune_card_random_pool",
    "game_config_default_fortune_card_reward",
    "game_config_default_daily_integral_reward",
    "game_proto_errcode",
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


def _parse_bm(name: str):
    """parse_lua_data applies BuildMeta only to slot2; apply it to whichever
    slot ConfigMeta.BuildMeta(...) targets (slot0/slot1 too)."""
    d = G.parse_lua_data(name, apply_buildmeta=True)
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="ignore")
    m = re.search(r"ConfigMeta\.BuildMeta\((slot\d+),\s*", text)
    sk = None
    for k in sorted(d.keys()):
        if k.startswith("slot"):
            sk = k
            break
    if m:
        sk = m.group(1)
        bpos = m.end()
        defaults = {}
        if text[bpos:bpos + 1] == "{":
            bend = G._balanced(text, bpos)
            defaults = G._parse_table_value(text[bpos + 1:bend], {})
        for e in G._slot_values(d.get(sk)):
            for dk, dv in defaults.items():
                if dk not in e or e[dk] is None:
                    e[dk] = copy.deepcopy(dv)
    return sk, d.get(sk) if sk else d


def _parse_return_table(name: str) -> dict:
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    i = text.find("return {")
    if i < 0:
        i = text.find("{")
    pos = text.find("{", i)
    end = G._balanced(text, pos)
    tbl = G._parse_table_value(text[pos + 1:end], {})
    return tbl if isinstance(tbl, dict) else {}


def _pairs(flat) -> list[list[int]]:
    out = []
    if isinstance(flat, list):
        for i in range(0, len(flat) - 1, 2):
            try:
                out.append([int(flat[i]), int(flat[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def _rows(val) -> list:
    if isinstance(val, list):
        return [r for r in val if isinstance(r, dict)]
    if isinstance(val, dict):
        out = [r for k, r in val.items() if k != "_list" and isinstance(r, dict)]
        out += [r for r in (val.get("_list") or []) if isinstance(r, dict)]
        return out
    return []


def main() -> None:
    for n in NEEDED:
        _ensure_lua(n)

    act = G.parse_lua_data("game_config_default_activity_prefab", apply_buildmeta=False)
    act_row = None
    for k, v in act.items():
        if isinstance(v, dict):
            r = v.get("2703001") or v.get(2703001)
            if isinstance(r, dict):
                act_row = r
                break
    assert isinstance(act_row, dict) and act_row.get("activity_type") == 2703

    syscfg = _parse_return_table("game_config_default_systemconfig")
    fc_sys = syscfg.get("fortune_card") or {}
    assert int(fc_sys.get("cost_item") or 0) == 600029
    cli = _parse_return_table("game_config_default_systemconfig_client")
    fc_cli = cli.get("fortune_card") or {}
    assert fc_cli.get("reward_number") == [3, 2, 1, 1, 1, 1]

    # fortune_card_conf
    sk, conf_val = _parse_bm("game_config_default_fortune_card_conf")
    conf_rows = _rows(conf_val)
    conf = []
    for r in conf_rows:
        conf.append({
            "calendar_id": int(r.get("calendar_id") or 0),
            "group": int(r.get("group") or 1),
            "calendar_show": [int(x) for x in (r.get("calendar_show") or [])],
        })
    assert len(conf) == 8 and [c["group"] for c in conf] == [1, 1, 101, 102, 103, 104, 105, 106]

    # fortune_card_ticket
    sk, tk_val = _parse_bm("game_config_default_fortune_card_ticket")
    tickets = {}
    if isinstance(tk_val, dict):
        for k, v in tk_val.items():
            if k == "_list" or not isinstance(v, dict):
                continue
            tickets[str(int(k))] = {
                "draw": int(v.get("draw_card_consume") or 0),
                "reset": int(v.get("reset_card_consume") or 0),
            }
        for i, v in enumerate(tk_val.get("_list") or [], 1):
            if isinstance(v, dict):
                tickets[str(i)] = {
                    "draw": int(v.get("draw_card_consume") or 0),
                    "reset": int(v.get("reset_card_consume") or 0),
                }
    assert tickets["0"] == {"draw": 1, "reset": 15}
    assert tickets["9"] == {"draw": 25, "reset": 1}
    assert tickets["10"] == {"draw": 0, "reset": 0}
    assert [tickets[str(i)]["draw"] for i in range(10)] == [1, 2, 3, 4, 6, 8, 12, 15, 20, 25]
    assert [tickets[str(i)]["reset"] for i in range(10)] == [15, 14, 13, 10, 6, 5, 4, 3, 2, 1]

    # fortune_card_gift
    sk, gift_val = _parse_bm("game_config_default_fortune_card_gift")
    gift_rows = _rows(gift_val)
    gift = {
        "gift_ids": [int(x) for x in (gift_rows[0].get("gift") or [])],
        "free_gift": _pairs(gift_rows[0].get("free_gift") or []),
    }
    assert [600029, 1] in gift["free_gift"] and [100013, 10] in gift["free_gift"]

    # fortune_card_extra_reward
    sk, extra_val = _parse_bm("game_config_default_fortune_card_extra_reward")
    extra = {}
    for r in _rows(extra_val):
        g = str(int(r.get("group") or 1))
        extra.setdefault(g, []).append({
            "consume": int(r.get("consume") or 0),
            "reward": _pairs(r.get("reward") or []),
        })
    for g in extra:
        extra[g].sort(key=lambda x: x["consume"])
    assert [x["consume"] for x in extra["1"]] == [20, 100, 250, 750]
    assert extra["1"][0]["reward"] == [[600029, 5], [200202, 1], [200302, 1]]
    assert extra["101"][3]["reward"] == [[100081, 100], [200104, 4]]

    # fortune_card_choose_reward
    sk, ch_val = _parse_bm("game_config_default_fortune_card_choose_reward")
    choose = {}
    if isinstance(ch_val, dict):
        for k, r in ch_val.items():
            if k == "_list" or not isinstance(r, dict):
                continue
            choose[str(int(k))] = {
                "group": int(r.get("group") or 1),
                "sort": int(r.get("sort") or 0),
                "item": _pairs(r.get("item") or [])[0],
            }
    assert len(choose) == 28 and choose["10001"] == {"group": 1, "sort": 1, "item": [500240, 12]}
    assert choose["10028"] == {"group": 106, "sort": 4, "item": [100004, 40]}

    # fortune_card_random_pool
    sk, pool_val = _parse_bm("game_config_default_fortune_card_random_pool")
    pool_rows = _rows(pool_val)
    random_pool = []
    for i, r in enumerate(pool_rows, 1):
        rw = r.get("reward")
        random_pool.append({
            "id": i,
            "group": [int(x) for x in (r.get("group") or [])],
            "reward_group": int(r.get("reward_group") or 0),
            "reward_group_c": int(r.get("reward_group_c") or 0),
            "reward_type": int(r.get("reward_type") or 1),
            "reward": [int(x) for x in rw] if isinstance(rw, list) else [],
            "rate": float(r.get("rate") or 0),
            "rate_c": float(r.get("rate_c") or 0),
        })
    assert len(random_pool) == 190
    assert random_pool[0]["reward"] == [500240, 2] and random_pool[0]["rate_c"] == 159
    assert random_pool[62]["reward_type"] == 2 and random_pool[62]["reward"] == [3]
    assert random_pool[63]["reward_type"] == 2 and random_pool[63]["reward"] == [2]

    # fortune_card_reward
    sk, rw_val = _parse_bm("game_config_default_fortune_card_reward")
    reward_rows = _rows(rw_val)
    reward = []
    for r in reward_rows:
        reward.append({
            "group": int(r.get("group") or 0),
            "slot": int(r.get("slot") or 0),
            "reward_group": int(r.get("reward_group") or 0),
            "reward_group_c": int(r.get("reward_group_c") or 0),
            "type": int(r.get("type") or 1),
            "rate": float(r.get("rate") or 0),
            "rate_c": float(r.get("rate_c") or 0),
        })
    assert len(reward) == 70
    for g in (1, 101, 106):
        rows = [r for r in reward if r["group"] == g]
        assert len(rows) == 10 and round(sum(r["rate_c"] for r in rows)) == 10000
        assert sorted(r["slot"] for r in rows) == list(range(1, 11))
        assert sum(1 for r in rows if r["type"] == 2) == 1

    # daily_integral_reward active_reward_client ticket grants
    sk, daily_val = _parse_bm("game_config_default_daily_integral_reward")
    daily_tickets = {}
    if isinstance(daily_val, dict):
        for k, r in daily_val.items():
            if k == "_list" or not isinstance(r, dict) or int(r.get("centerlv") or 0) != 1:
                continue
            arr = r.get("active_reward_client") or []
            for i in range(0, len(arr) - 2, 3):
                if int(arr[i]) == 2703001 and int(arr[i + 1]) == 600029:
                    daily_tickets[str(int(r.get("integral") or 0))] = int(arr[i + 2])
    assert daily_tickets == {"40": 1, "80": 1, "120": 1, "160": 2, "215": 2,
                             "270": 5, "325": 10}, daily_tickets

    errs = {}
    errtxt = (TMP / "game_proto_errcode.lua").read_text("utf-8", errors="ignore")
    m = re.search(r"err_fortune_card_already_get\s*=\s*(\d+)", errtxt)
    if m:
        errs["fortune_card_already_get"] = int(m.group(1))
    assert errs.get("fortune_card_already_get") == 10151

    out = {
        "activity": {
            "id": 2703001, "type": 2703,
            "duration": [int(x) for x in (act_row.get("duration") or [172800, 0])],
            "name": act_row.get("activity_name"),
        },
        "system": {
            "cost_item": int(fc_sys.get("cost_item") or 600029),
            "times": int(fc_sys.get("times") or 3),
            "times_super": int(fc_sys.get("times_super") or 9),
            "number": int(fc_sys.get("number") or 2),
            "resources_id": int(fc_sys.get("resources_id") or 711),
            "record_max_number": int(fc_sys.get("record_max_number") or 100),
            "broadcast_number": int(fc_sys.get("broadcast_number") or 50),
            "mail": int(fc_sys.get("mail") or 10034),
        },
        "client": {"record_limit": int(fc_cli.get("record_limit") or 10),
                   "move_speed": int(fc_cli.get("move_speed") or 100),
                   "reward_number": [int(x) for x in fc_cli.get("reward_number") or []]},
        "conf": conf,
        "tickets": tickets,
        "gift": gift,
        "extra_reward": extra,
        "choose_reward": choose,
        "random_pool": random_pool,
        "reward": reward,
        "daily_box_tickets": daily_tickets,
        "errors": errs,
        "version_policy": {
            "fc_furnace_lv": 31, "pre_fire_day": 155,
            "era_days": [155, 225, 323, 491, 701, 900],
            "era_groups": [101, 102, 103, 104, 105, 106],
        },
        "schedule_estimated": {"kind": "weekly_saturday_00_utc_48h", "days": 7, "open_seconds": 172800},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes; choose", len(choose),
          "pool", len(random_pool), "reward", len(reward), "extra groups", len(extra))


if __name__ == "__main__":
    main()
