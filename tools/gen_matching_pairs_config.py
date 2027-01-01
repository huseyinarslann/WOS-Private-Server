"""Generate tools/matching_pairs_config.json from client v1.35.46 configs.

Matching Pairs / Snap Spree (activity 2957002, activity_type 2957,
"Valentine2027MatchingPairs") and its paired Sweet Dreams Shop
(activity 2702015, activity_type 2702 ValueExchange).

Client sources (decompiled config + Lua evidence):
  * activity_prefab[2957002]: activity_type 2957, priority 9999,
    activity_name matching_pairs_ui_40 ("Snap Spree"), calendar_desc
    matching_pairs_ui_42, main_icon_id 527, icon activity_icon_2957002,
    duration [604800, 600] = 7-day event + 10-minute grace, calendar reward
    [500240, 510000, 600025, 600024].
  * activity_prefab[2702015]: activity_type 2702, priority 9997,
    activity_name valentine27_store_title_01 ("Sweet Dreams Shop"),
    calendar_desc valentine27_store_des_01, main_icon_id 527,
    ending_reminder_item 620308, ending_reminder_seconds [43200],
    duration [691200, 0] = 8 days, calendar reward [304647, 7152, 303575,
    306594].
  * matching_pairs_config: clear_points 15, match_points 2, lucky_points 2,
    recycle_points 1, collection_target 50, auto_unlock 10, default_ticket 3,
    default_num 9, coin 620308, ticket [620307,1], combo_reward
    [1/5, 2/10, 3/25, 4/50, 5/100, 6/200, 7/400, 8/850], special_show
    [620308, 800], gift_group 300387..300393, gift_free [620307,1, 100013,10,
    100023,10, 100032,20, 100042,5], gear_type 1..9 (gear_type 1 = Lucky
    Macaron, BuildMeta default 2 for the other eight gear icons).
  * matching_pairs_random (117 rows, BuildMeta activity_id 2957002, points
    24, reward [620308,850]): rows 1..117.  Non-empty reward rows encode a
    Snap count P from combo_reward with points = 9 + P + 2*L where L is the
    Lucky Macaron reveal count (e.g. P=1 base 10, L=0..3 -> 10/12/14/16;
    P=8 base 17, L=3..15 -> 23..47).  Empty-reward rows are the three
    Jackpot outcomes: 42 = nine Lucky Macarons, 26 = nine different
    macarons, 24 = nine identical non-lucky macarons.  The row table contains
    66 unique (P,L) pairs + 3 Jackpot outcomes; duplicate rows 70..117 are
    alternate indices for those same outcomes.
  * matching_pairs_explanation / matching_pairs_interation (6 rows, condition
    ranges [1..69], [70..154], [155..224], [225..322], [323..448],
    [449..999999]): matching_pairs_random weights `probability` (P=0..8,
    sum 100000; P=0 = Jackpot 1.996%), `lucky` (L=0..15, sum 100000),
    `super_lucky` [5000,25000,70000] (card-flip reward icon 1/2/3 weights,
    shown by RuleView as 5.000% / 25.000% / 70.000%).
  * matching_pairs_extra_reward (14 cumulative Sweet Voucher tiers):
    5/10/15/20/25/30/50/70/100/150/200/250/400/720 -> rewards below.
  * matching_pairs_card_reward (3 icons): icon 1 -> 620308 x3000, icon 2 ->
    x1500, icon 3 -> x600.
  * basic_task_config (category 54, active task_groups 106..110):
    1319769..1319772 type 273 "Trigger %{n1} Lucky Macarons" nums
    5/20/40/70 -> 620308 x250 each; 1319773..1319776 type 277 "Complete
    %{n1} Snap Match(es)" nums 5/20/35/60 -> 500240 x3 / 500220 x3 /
    500240 x5 / 500220 x5.
  * drop_conf 801703..801708: Sweetheart Chest loot tables (one item per
    chest; rates are triples [item_id, count, weight], weight sum 10000).
  * mail_conf: 10409 (life 1209600, subType 409 daily task reward reissue),
    10410 (life 1209600, subType 410 event reward reissue), 10411 (life
    1209600, subType 411 ticket usage/consume reward), 10116 (life 2592000,
    subType 116 shop leftover conversion).
  * good_value_conf (7 rows for activity 2702015): groups 201501..201507,
    effective days [1, 50, 70, 155, 225, 323, 449], currency 620308,
    inherited defaults mail 10116 and item_exchange [100112, 1].
    good_value: 136 rows for groups 201501..201507 (16,16,18,21,21,22,22),
    limit_type 1 (daily) 14 rows / limit_type 0 (event) 122 rows, table 1
    only, currency 620308; limit_buy conditions [67,dress,75,item].
  * item_config: 620307 Sweet Voucher (converts after event end to 100095
    10K Secured Resource Supply Chest), 620308 Rose Badge (converts after
    shop end to 100112 1K Meat (Secured)), 100095, 100112.

Schedule (ESTIMATED; client config has no calendar): 28-day cycle anchored
to the natural account opening UTC midnight, offset 18 days -> event active
cycle days 19..25 (604800 s) with 600 s grace (cycle day 26 00:00..00:10);
Sweet Dreams Shop stays open 8 days, cycle days 19..26 (691200 s, one extra
day like other paired shops).  Chosen so cycle days 1/2/7/8/9/16 (used by
existing regression fixtures) stay untouched.  interation_idx/drop_id are
selected from the server-day condition ranges (1..69, 70..154, ...).

Outcome generation (estimated): sample P from the probability weights
(P=0 -> Jackpot), then L among the available rows for that P using the
lucky weights, then a row index among rows with that (P,L).  For every
non-Jackpot (P,L) the generator precomputes a canonical round sequence of
lucky/normal piece symbols (0 = Lucky Macaron, 1..8 = normal types 2..9):
each resolve step pairs floor(count/2) pairs and refills one piece per
pair; the final round produces no pair.  Runtime permutes normal symbols,
expands and shuffles each round and mirrors the client Sequence:
Lucky rule -> AllDiff/AllSame (Jackpot, enter_card) -> Pair rule; points =
9 + P + 2*L, or 15 + 9 + 2*L for Jackpot (L=9/1/0 -> 42/26/24).

Run: python -X utf8 tools/gen_matching_pairs_config.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402
from gen_target_integral_config import LangEn  # noqa: E402
from gen_three_tiles_config import _parse_cfg  # noqa: E402

OUT = ROOT / "tools" / "matching_pairs_config.json"
ACTIVITY_ID = 2957002
SHOP_ID = 2702015
CURRENCY = 620308
TICKET = 620307
CARD_REWARD_ICONS = (1, 2, 3)
CARD_REWARD_AMOUNTS = {1: 3000, 2: 1500, 3: 600}
ERRORS = {
    41501: "matching_pairs_score_not_enough",
    41502: "matching_pairs_card_ongoing",
    41503: "matching_pairs_card_not_done",
    41504: "matching_pairs_card_pos_invalid",
    41505: "matching_pairs_has_receive_rewards",
    41506: "matching_pairs_consume_claim_not_reward",
}
GENERIC_ERRORS = {3503: "generic_condition_not_met", 51: "item_not_enough",
                  8701: "exchange_num_over"}
PROTOCOLS = {
    "req_matching_pairs_start": 21266,
    "req_matching_pairs_box_claim": 21267,
    "req_matching_pairs_task_claim": 21268,
    "req_matching_pairs_consume_claim": 21269,
    "req_matching_pairs_task_watch": 21270,
    "req_matching_pairs_task_watch_rsp": 21271,
    "req_matching_pairs_guide_finish": 21272,
    "req_matching_pairs_card_flip": 21274,
    "req_matching_pairs_card_claim": 21275,
    "req_matching_pairs_record": 21276,
    "req_matching_pairs_summary": 21277,
    "req_matching_pairs_free_reward": 21278,
    "req_matching_pairs_get_kingdom_records": 21279,
    "notify_matching_pairs_info": 21266,
    "notify_matching_pairs_task_update": 21267,
    "notify_matching_pairs_task_reddot": 21268,
    "req_cheat_matching_pairs_next_card": 14324,
    "req_cheat_matching_pairs_cycle": 14320,
    "req_cheat_matching_pairs_next_match": 14327,
    "req_cheat_matching_pairs_next_same": 14328,
    "req_cheat_matching_pairs_next_clear": 14329,
    "req_value_exchange_exchange": 10801,
    "req_value_exchange_free_exchange": 10802,
    "notify_value_exchange_init": 10826,
}
TEXT_KEYS = [
    "matching_pairs_ui_40", "matching_pairs_ui_42", "matching_pairs_ui_1",
    "matching_pairs_ui_7", "matching_pairs_ui_8", "matching_pairs_ui_9",
    "matching_pairs_ui_14", "matching_pairs_ui_15", "matching_pairs_ui_16",
    "matching_pairs_ui_33", "matching_pairs_ui_34", "matching_pairs_ui_35",
    "matching_pairs_ui_38", "matching_pairs_ui_39", "matching_pairs_ui_48",
    "matching_pairs_ui_49", "matching_pairs_ui_50", "matching_pairs_ui_51",
    "matching_pairs_ui_52", "matching_pairs_ui_53", "matching_pairs_ui_54",
    "matching_pairs_ui_55", "matching_pairs_ui_58", "matching_pairs_ui_59",
    "matching_pairs_ui_60", "matching_pairs_ui_62", "matching_pairs_ui_63",
    "matching_pairs_ui_64", "matching_pairs_ui_65", "matching_pairs_ui_66",
    "matching_pairs_ui_67", "matching_pairs_ui_68", "matching_pairs_ui_82",
    "matching_pairs_ui_83", "matching_pairs_des_2", "matching_pairs_des_3",
    "matching_pairs_des_4", "matching_pairs_des_5", "matching_pairs_des_6",
    "matching_pairs_des_21", "matching_pairs_des_22", "matching_pairs_des_23",
    "matching_pairs_des_24", "matching_pairs_des_27", "matching_pairs_des_28",
    "matching_pairs_tips_25", "matching_pairs_tips_26",
    "matching_pairs_mail_43", "matching_pairs_mail_44",
    "matching_pairs_mail_45", "matching_pairs_mail_46",
    "matching_pairs_mail_47", "valentine27_store_title_01",
    "valentine27_store_des_01", "valentine27_bp_title_01",
    "valentine27_bp_des_01",
]
ITEM_IDS = [
    620307, 620308, 100095, 100112, 302987, 600020, 7152, 510000, 510001,
    500240, 500220, 500231, 200103, 200104, 100003, 100004, 100092, 100081,
    100013, 100023, 100032, 100042, 600023, 600024, 600025, 600021, 600022,
    200102, 200302, 200303, 101, 102, 103, 104, 105, 106, 107,
]


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == "":
            return default
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def pairs(flat) -> list[list[int]]:
    return [[_int(p[0]), _int(p[1])] for p in G.pairs(flat or [])
            if _int(p[0]) > 0 and _int(p[1]) > 0]


def _pick(d: dict, key):
    if key in d:
        return d[key]
    if str(key) in d:
        return d[str(key)]
    return None


def _prefab(pid: int) -> dict:
    pf = G.parse_lua_data("game_config_default_activity_prefab",
                          apply_buildmeta=True)["slot2"]
    row = _pick(pf, pid)
    assert isinstance(row, dict), pid
    return row


# ---------------------------------------------------------------------------
# canonical pattern search for every (snap_count, lucky_count) in the rows
# ---------------------------------------------------------------------------

def _multisets(n: int, k: int = 9):
    if k == 1:
        yield (n,)
        return
    for i in range(n + 1):
        for rest in _multisets(n - i, k - 1):
            yield (i,) + rest


_ADDS = {n: list(_multisets(n)) for n in range(1, 5)}


def _resolve(cnt):
    p = sum(c // 2 for c in cnt)
    left = tuple(c % 2 for c in cnt)
    return p, left


def find_pattern(pt: int, lt: int):
    """Return a canonical list of count vectors (round1 sum 9, later rounds
    sum = pairs of previous round) resolving to exactly pt pairs and lt lucky
    reveals, ending with a zero-pair round."""
    init = []
    for c in _multisets(9):
        dis = sum(1 for x in c if x)
        if dis in (1, 9):
            continue
        if c[0] > lt:
            continue
        p, left = _resolve(c)
        if p <= 0 or p > pt:
            continue
        init.append((c, p, left, c[0]))
    init.sort(key=lambda x: (x[3], x[1], x[0]))
    seen = set()

    def dfs(rounds, left, pending, P, L):
        if P > pt or L > lt:
            return None
        if pending == 0:
            return list(rounds) if (P == pt and L == lt) else None
        if P == pt:
            need_l = lt - L
            for add in _ADDS.get(pending, []):
                if add[0] != need_l:
                    continue
                if any(add[i] + left[i] >= 2 for i in range(9)):
                    continue
                return list(rounds) + [add]
            return None
        key = (left, pending, P, L)
        if key in seen:
            return None
        seen.add(key)
        for add in _ADDS.get(pending, []):
            nl = L + add[0]
            if nl > lt:
                continue
            cnt = tuple(left[i] + add[i] for i in range(9))
            np, nleft = _resolve(cnt)
            nP = P + np
            if nP > pt:
                continue
            if np == 0 and (nP != pt or nl != lt):
                continue
            rounds.append(add)
            r = dfs(rounds, nleft, np, nP, nl)
            if r is not None:
                return r
            rounds.pop()
        return None

    for c, p, left, l in init:
        r = dfs([c], left, p, p, l)
        if r is not None:
            return r
    return None


def _pattern_symbols(count_vec: tuple[int, ...]) -> list[int]:
    out = []
    for sym, cnt in enumerate(count_vec):
        out.extend([sym] * cnt)
    return out


def _encode_pattern(pat) -> list[list[int]]:
    return [_pattern_symbols(c) for c in pat]


def simulate_show_detail(show_detail) -> dict:
    """Exact Python mirror of the client MatchingPairs rules for a
    show_detail array (gear types 1..9, 1 = Lucky Macaron)."""
    board = []
    lucky = match = clear = same = 0
    for ri, step in enumerate(show_detail):
        board.extend(int(x) for x in step)
        # LuckyColorRule (type 1 pieces are counted once when revealed; a
        # piece that remains from an earlier round is not counted again)
        revealed = [int(x) for x in step]
        lucky += sum(1 for x in revealed if x == 1)
        if ri == 0 and len(board) == 9:
            distinct = len(set(board))
            if distinct == 9:
                clear += 1
                return {"lucky_num": lucky, "match_num": match,
                        "clear_num": clear, "same_num": same,
                        "enter_card": True, "points": 15 + 9 + 2 * lucky,
                        "remaining": 9}
            if distinct == 1:
                same += 1
                return {"lucky_num": lucky, "match_num": match,
                        "clear_num": clear, "same_num": same,
                        "enter_card": True, "points": 15 + 9 + 2 * lucky,
                        "remaining": 9}
        counts = Counter(board)
        pairs_n = sum(c // 2 for c in counts.values())
        match += pairs_n
        new_board = []
        for t, c in counts.items():
            if c % 2:
                new_board.append(t)
        board = new_board
        if pairs_n > 0 and ri == len(show_detail) - 1:
            raise AssertionError("final round must not produce pairs")
    remaining = len(board)
    points = 2 * lucky + 2 * match + remaining
    return {"lucky_num": lucky, "match_num": match, "clear_num": clear,
            "same_num": same, "enter_card": False, "points": points,
            "remaining": remaining}


def main() -> None:
    lang = LangEn()
    cfg = {
        "meta": {
            "source": "client v1.35.46 configs (activity_prefab, matching_pairs_* "
                      "configs, basic_task_config, drop_conf, gift_config, mail_conf, "
                      "item_config, good_value_conf, good_value) + MatchingPairsCtrl/"
                      "Read/Helper/GameData + MatchingPairsGameLogic/Rules/FSM Lua",
            "generator": "tools/gen_matching_pairs_config.py",
            "feature": "Matching Pairs / Snap Spree (activity_type 2957, activity "
                       "2957002) + Sweet Dreams Shop (ValueExchange 2702015)",
            "schedule_estimated": {
                "cycle_days": 28, "offset_days": 18, "event_days": 7,
                "grace_seconds": 600, "shop_days": 8,
                "rule": "28-day cycle anchored to opening UTC midnight; event "
                        "cycle days 19..25 + 600s grace; Sweet Dreams Shop cycle "
                        "days 19..26 (8 days, one extra day); chosen to avoid "
                        "day 1/2/7/8/9/16 fixtures of existing tests",
            },
            "outcome_rule": "P (snap count) sampled from matching_pairs_explanation."
                            "probability (sum 100000, P=0 is Jackpot); L sampled "
                            "from lucky weights among rows available for P; row "
                            "index picked among rows with that (P,L); show_detail "
                            "built from precomputed canonical round patterns. "
                            "Estimated server RNG (client config has no RNG/layout "
                            "tables).",
            "card_flip_rule": "On Jackpot enter_card=true; card reward icon 1/2/3 "
                              "is chosen with super_lucky weights [5000,25000,"
                              "70000]; each flip reveals the next icon from a "
                              "7-card sequence (otherA, otherB, W, otherA, "
                              "otherB, W, W) so the chosen icon reaches 3 first "
                              "and finish occurs on flip 7. Estimated.",
            "point_conversion": "62 tickets -> 100095 x1 at event expiry; 620308 "
                                "Rose Badges -> 100112 x1 at shop close.",
        },
        "errors": {str(k): v for k, v in ERRORS.items()},
        "generic_errors": {str(k): v for k, v in GENERIC_ERRORS.items()},
        "protocols": PROTOCOLS,
    }

    # ---------------- prefabs / activity config ----------------
    pf_event = _prefab(ACTIVITY_ID)
    pf_shop = _prefab(SHOP_ID)
    cfg["activity"] = {
        "id": ACTIVITY_ID, "activity_type": _int(pf_event.get("activity_type")),
        "name_key": str(pf_event.get("activity_name") or ""),
        "name_en": lang.get(str(pf_event.get("activity_name") or "")) or "",
        "desc_key": str(pf_event.get("calendar_desc") or ""),
        "desc_en": lang.get(str(pf_event.get("calendar_desc") or "")) or "",
        "icon": str(pf_event.get("activity_icon") or ""),
        "main_icon_id": _int(pf_event.get("main_icon_id")),
        "priority": _int(pf_event.get("priority")),
        "calendar_color": str(pf_event.get("calendar_color") or ""),
        "calendar_show_reward": [_int(x) for x in (pf_event.get("calendar_show_reward") or [])],
        "duration": [_int(x) for x in (pf_event.get("duration") or [])],
    }
    assert cfg["activity"]["activity_type"] == 2957
    assert cfg["activity"]["duration"] == [604800, 600]
    assert cfg["activity"]["name_en"] == "Snap Spree"
    cfg["shop_activity"] = {
        "id": SHOP_ID, "activity_type": _int(pf_shop.get("activity_type")),
        "name_key": str(pf_shop.get("activity_name") or ""),
        "name_en": lang.get(str(pf_shop.get("activity_name") or "")) or "",
        "desc_key": str(pf_shop.get("calendar_desc") or ""),
        "desc_en": lang.get(str(pf_shop.get("calendar_desc") or "")) or "",
        "icon": str(pf_shop.get("activity_icon") or ""),
        "banner": str(pf_shop.get("banner") or ""),
        "main_icon_id": _int(pf_shop.get("main_icon_id")),
        "priority": _int(pf_shop.get("priority")),
        "func_des": _int(pf_shop.get("func_des")),
        "calendar_color": str(pf_shop.get("calendar_color") or ""),
        "calendar_show_reward": [_int(x) for x in (pf_shop.get("calendar_show_reward") or [])],
        "ending_reminder_item": _int(pf_shop.get("ending_reminder_item")),
        "ending_reminder_seconds": [_int(x) for x in (pf_shop.get("ending_reminder_seconds") or [])],
        "duration": [_int(x) for x in (pf_shop.get("duration") or [])],
    }
    assert cfg["shop_activity"]["activity_type"] == 2702
    assert cfg["shop_activity"]["duration"] == [691200, 0]
    assert cfg["shop_activity"]["ending_reminder_item"] == CURRENCY

    # ---------------- matching_pairs_config / gear ----------------
    mp_conf_raw = _parse_cfg("matching_pairs_config")["slot0"]
    assert isinstance(mp_conf_raw, list) and len(mp_conf_raw) == 1
    mp = mp_conf_raw[0]
    gear = _parse_cfg("matching_pairs_gear_type")["slot1"]
    assert len(gear) == 9
    assert [(_int(g.get("gear_type"))) for g in gear] == [1] + [2] * 8
    cfg["config"] = {
        "activity_id": _int(mp.get("activity_id")),
        "clear_points": _int(mp.get("clear_points")),
        "match_points": _int(mp.get("match_points")),
        "lucky_points": _int(mp.get("lucky_points")),
        "recycle_points": _int(mp.get("recycle_points")),
        "collection_target": _int(mp.get("collection_target")),
        "auto_unlock": _int(mp.get("auto_unlock")),
        "default_ticket": _int(mp.get("default_ticket")),
        "default_num": _int(mp.get("default_num")),
        "coin": _int(mp.get("coin")),
        "ticket": [_int(x) for x in (mp.get("ticket") or [])],
        "combo_reward": [_int(x) for x in (mp.get("combo_reward") or [])],
        "special_show": [_int(x) for x in (mp.get("special_show") or [])],
        "gift_group": [_int(x) for x in (mp.get("gift_group") or [])],
        "gift_free": [_int(x) for x in (mp.get("gift_free") or [])],
        "gear_type": [_int(x) for x in (mp.get("gear_type") or [])],
    }
    assert cfg["config"]["clear_points"] == 15
    assert cfg["config"]["match_points"] == 2 and cfg["config"]["lucky_points"] == 2
    assert cfg["config"]["recycle_points"] == 1 and cfg["config"]["collection_target"] == 50
    assert cfg["config"]["default_ticket"] == 3 and cfg["config"]["default_num"] == 9
    assert cfg["config"]["coin"] == CURRENCY and cfg["config"]["ticket"] == [TICKET, 1]
    assert cfg["config"]["gift_group"] == list(range(300387, 300394))
    assert cfg["config"]["gift_free"] == [620307, 1, 100013, 10, 100023, 10, 100032, 20, 100042, 5]

    # combo_reward is flat [combo_cnt, item_id, count]
    flat = [_int(x) for x in cfg["config"]["combo_reward"]]
    assert flat == [1, 620308, 5, 2, 620308, 10, 3, 620308, 25, 4, 620308, 50,
                    5, 620308, 100, 6, 620308, 200, 7, 620308, 400, 8, 620308, 850]
    combo_reward = {}
    for i in range(0, len(flat), 3):
        assert flat[i + 1] == CURRENCY
        combo_reward[flat[i + 2]] = flat[i]  # coin reward count -> combo count P

    # ---------------- interations / explanations ----------------
    def _cond_range(cond):
        c = [_int(x) for x in (cond or [])]
        assert len(c) == 3, c
        return [c[1], c[2]]

    inter_raw = _parse_cfg("matching_pairs_interation")["slot1"]
    expl_raw = _parse_cfg("matching_pairs_explanation")["slot1"]
    assert len(inter_raw) == 6 and len(expl_raw) == 6
    interations = []
    for idx, (ir, er) in enumerate(zip(inter_raw, expl_raw), 1):
        rng = _cond_range(ir.get("condition"))
        assert _cond_range(er.get("condition")) == rng
        prob_flat = [_int(x) for x in (er.get("probability") or [])]
        lucky_flat = [_int(x) for x in (er.get("lucky") or [])]
        assert len(prob_flat) % 2 == 0 and len(lucky_flat) % 2 == 0
        assert sum(prob_flat[1::2]) == 100000
        assert sum(lucky_flat[1::2]) == 100000
        interations.append({
            "idx": idx, "range": rng,
            "drop_id": _int(ir.get("drop_id")),
            "calendar_show": [_int(x) for x in (ir.get("calendar_show") or [])],
            "task": [_int(x) for x in (ir.get("task") or [])],
            "task2": [_int(x) for x in (ir.get("task2") or [])],
            "probability": [[_int(prob_flat[j]), _int(prob_flat[j + 1])]
                            for j in range(0, len(prob_flat), 2)],
            "lucky": [[_int(lucky_flat[j]), _int(lucky_flat[j + 1])]
                      for j in range(0, len(lucky_flat), 2)],
            "super_lucky": [_int(x) for x in (er.get("super_lucky") or [])],
        })
    assert [x["range"] for x in interations] == [[1, 69], [70, 154], [155, 224],
                                                 [225, 322], [323, 448], [449, 999999]]
    assert [x["drop_id"] for x in interations] == list(range(801703, 801709))
    assert all(x["super_lucky"] == [5000, 25000, 70000] for x in interations)
    assert all(x["probability"] == interations[0]["probability"] for x in interations)
    assert all(x["lucky"] == interations[0]["lucky"] for x in interations)
    assert all(x["task"] == [1319769, 1319770, 1319771, 1319772] for x in interations)
    assert all(x["task2"] == [1319773, 1319774, 1319775, 1319776] for x in interations)
    cfg["interations"] = interations
    cfg["probability"] = interations[0]["probability"]
    cfg["lucky"] = interations[0]["lucky"]
    cfg["super_lucky"] = interations[0]["super_lucky"]

    # ---------------- random rows -> outcomes + patterns ----------------
    rand_raw = _parse_cfg("matching_pairs_random")["slot2"]
    assert len(rand_raw) == 117
    random_rows = []
    targets = set()
    for idx, row in enumerate(rand_raw, 1):
        points = _int(row.get("points"), 24)
        reward = pairs(row.get("reward") or [])
        if reward:
            assert len(reward) == 1 and reward[0][0] == CURRENCY
            coin = reward[0][1]
            assert coin in combo_reward, (idx, coin)
            P = combo_reward[coin]
            assert points >= 9 + P and (points - (9 + P)) % 2 == 0, (idx, points, P)
            L = (points - (9 + P)) // 2
            out = {
                "index": idx, "kind": "normal", "points": points,
                "match_num": P, "lucky_num": L, "clear_num": 0, "same_num": 0,
                "enter_card": False, "coin_reward": coin,
                "pattern_key": "%d,%d" % (P, L),
            }
            targets.add((P, L))
        else:
            if points == 42:
                kind, lucky, match, clear, same = "jackpot_all_lucky", 9, 0, 0, 1
            elif points == 26:
                kind, lucky, match, clear, same = "jackpot_all_diff", 1, 0, 1, 0
            elif points == 24:
                kind, lucky, match, clear, same = "jackpot_all_same", 0, 0, 0, 1
            else:
                raise AssertionError("unknown jackpot row %d %d" % (idx, points))
            out = {
                "index": idx, "kind": "jackpot", "jackpot_kind": kind,
                "points": points, "match_num": match, "lucky_num": lucky,
                "clear_num": clear, "same_num": same, "enter_card": True,
                "coin_reward": 0, "pattern_key": kind.removeprefix("jackpot_"),
            }
        random_rows.append(out)
    cfg["random_rows"] = random_rows
    cfg["card_reward"] = {
        str(_int(r.get("icon"))): {"icon": _int(r.get("icon")),
                                   "reward_pairs": pairs(r.get("reward") or [])}
        for r in _parse_cfg("matching_pairs_card_reward")["slot1"]
    }
    for icon, amt in CARD_REWARD_AMOUNTS.items():
        assert cfg["card_reward"][str(icon)]["reward_pairs"] == [[CURRENCY, amt]]

    patterns = {}
    for P, L in sorted(targets):
        pat = find_pattern(P, L)
        if pat is None:
            raise SystemExit("no canonical pattern for P=%d L=%d" % (P, L))
        patterns["%d,%d" % (P, L)] = _encode_pattern(pat)
    patterns["all_lucky"] = [[0] * 9]
    patterns["all_diff"] = [[0, 1, 2, 3, 4, 5, 6, 7, 8]]
    patterns["all_same"] = [[1] * 9]
    cfg["patterns"] = patterns
    # verify every row through the client-rule mirror
    for row in random_rows:
        pat = patterns[row["pattern_key"]]
        sim = simulate_show_detail([[1 if s == 0 else s + 1 for s in rd] for rd in pat])
        assert sim["lucky_num"] == row["lucky_num"], row
        assert sim["match_num"] == row["match_num"], row
        assert sim["clear_num"] == row["clear_num"], row
        assert sim["same_num"] == row["same_num"], row
        assert sim["enter_card"] == row["enter_card"], row
        assert sim["points"] == row["points"], (row, sim)
    # pattern sanity for all diff/all same/lucky jackpots via actual gear types
    assert simulate_show_detail([[1] * 9])["points"] == 42
    assert simulate_show_detail([list(range(1, 10))])["points"] == 26
    assert simulate_show_detail([[2] * 9])["points"] == 24
    print("patterns", len(patterns), "unique targets", len(targets))

    # ---------------- extra rewards / gifts / chests ----------------
    extra_raw = _parse_cfg("matching_pairs_extra_reward")["slot1"]
    assert len(extra_raw) == 14
    extra = []
    for row in extra_raw:
        extra.append({
            "consume": _int(row.get("consume")),
            "reward_pairs": pairs(row.get("reward") or []),
            "special_tag": _int(row.get("special_tag")),
        })
    assert [r["consume"] for r in extra] == [5, 10, 15, 20, 25, 30, 50, 70, 100, 150, 200, 250, 400, 720]
    assert extra[-1]["special_tag"] == 1 and extra[-1]["reward_pairs"] == [[7152, 10]]
    cfg["extra_rewards"] = extra

    # chest drop tables
    drop = G.parse_lua_data("game_config_default_drop_conf", apply_buildmeta=True)["slot2"]
    chests = {}
    for did in range(801703, 801709):
        row = _pick(drop, did)
        assert isinstance(row, dict), did
        flat = [_int(x) for x in (row.get("rates") or [])]
        assert len(flat) % 3 == 0
        rates = [[flat[i], flat[i + 1], flat[i + 2]] for i in range(0, len(flat), 3)]
        assert all(r[0] > 0 and r[1] > 0 and r[2] > 0 for r in rates)
        assert sum(r[2] for r in rates) == 10000, did
        chests[str(did)] = {"id": did, "rates": rates, "currency": CURRENCY}
    cfg["chests"] = chests

    # ---------------- tasks ----------------
    tasks_all = G.parse_lua_data("game_config_default_basic_task_config",
                                 apply_buildmeta=True)["slot2"]
    tasks = []
    for tid in [1319769, 1319770, 1319771, 1319772,
                1319773, 1319774, 1319775, 1319776]:
        t = _pick(tasks_all, tid)
        assert isinstance(t, dict), tid
        ttype = _int(t.get("task_type"))
        chain = "lucky" if ttype == 273 else ("rounds" if ttype == 277 else "")
        assert chain, (tid, ttype)
        des_key = str(t.get("des") or "")
        tasks.append({
            "id": tid, "task_type": ttype, "category": _int(t.get("category")),
            "chain": chain, "num": _int(t.get("num")),
            "des_key": des_key, "des_en": lang.get(des_key) or "",
            "reward_pairs": pairs(t.get("reward") or []),
        })
    assert [t["num"] for t in tasks if t["chain"] == "lucky"] == [5, 20, 40, 70]
    assert [t["num"] for t in tasks if t["chain"] == "rounds"] == [5, 20, 35, 60]
    assert all(t["reward_pairs"] == [[620308, 250]] for t in tasks if t["chain"] == "lucky")
    assert [t["reward_pairs"] for t in tasks if t["chain"] == "rounds"] == [
        [[500240, 3]], [[500220, 3]], [[500240, 5]], [[500220, 5]]]
    cfg["tasks"] = tasks

    # ---------------- gifts (paid packs: advertised only) ----------------
    gift_cfg = G.parse_lua_data("game_config_default_gift_config",
                                apply_buildmeta=True)["slot2"]
    gifts = []
    for group in cfg["config"]["gift_group"]:
        hit = None
        for gid, g in gift_cfg.items():
            if isinstance(g, dict) and _int(g.get("gift_group")) == group:
                hit = (int(gid), g)
                break
        assert hit, group
        gid, g = hit
        name_key = str(g.get("gift_name") or "")
        gifts.append({
            "id": gid, "gift_group": group, "gift_name_key": name_key,
            "gift_name_en": lang.get(name_key) or "",
            "payment_id": _int(g.get("payment_id")),
            "purchase_type": _int(g.get("purchase_type")),
            "gift_reward_pairs": pairs(g.get("gift_reward") or []),
            "gift_show_reward_pairs": pairs(g.get("gift_show_reward") or []),
        })
    assert [g["gift_group"] for g in gifts] == list(range(300387, 300394))
    assert all(any(p[0] == TICKET for p in g["gift_reward_pairs"]) for g in gifts)
    cfg["gifts"] = gifts

    # ---------------- mails / items / texts ----------------
    mails_raw = G.parse_lua_data("game_config_default_mail_conf",
                                 apply_buildmeta=False)["slot1"]
    mail_ids = {"daily_task": 10409, "event_reward": 10410,
                "consume_usage": 10411, "shop_convert": 10116}
    mails = {}
    for key, mid in mail_ids.items():
        row = _pick(mails_raw, mid)
        assert isinstance(row, dict), mid
        mails[key] = {"id": mid, "life": _int(row.get("life")),
                      "sub_type": _int(row.get("subType"))}
    assert mails["daily_task"] == {"id": 10409, "life": 1209600, "sub_type": 409}
    assert mails["event_reward"] == {"id": 10410, "life": 1209600, "sub_type": 410}
    assert mails["consume_usage"] == {"id": 10411, "life": 1209600, "sub_type": 411}
    assert mails["shop_convert"] == {"id": 10116, "life": 2592000, "sub_type": 116}
    cfg["mails"] = mails

    items_raw = G.parse_lua_data("game_config_default_item_config",
                                 apply_buildmeta=True)["slot2"]
    item_names = {}
    for iid in sorted(set(ITEM_IDS) | {p[0] for c in chests.values() for p in c["rates"]}):
        row = _pick(items_raw, iid)
        if not isinstance(row, dict):
            continue
        nk = str(row.get("name") or "")
        dk = str(row.get("desc") or "")
        nk_base = nk.split("||")[0].replace("item_name_", "")
        # names with parameter substitutions resolve a few known labels
        name_en = lang.get(nk)
        if not name_en:
            name_en = lang.get(nk_base) or ""
        if "100001" in nk or "100011" in nk:
            pass
        item_names[str(iid)] = {
            "name_key": nk, "name_en": name_en,
            "desc_key": dk, "desc_en": lang.get(dk.split("||")[0]) or "",
            "icon": str(row.get("icon") or ""),
        }
    # explicit resolved names for parameterised/known items used in tests/docs
    manual = {
        "620307": "Sweet Voucher", "620308": "Rose Badge",
        "100095": "10K Secured Resource Supply Chest",
        "100112": "1K Meat (Secured)", "100081": "Fire Crystal",
        "100092": "10K Resource Supply Chest", "100003": "100 Gems",
        "100004": "1,000 Gems", "100013": "10K Meat", "100023": "10K Wood",
        "100032": "1K Coal", "100042": "1K Iron", "101": "Gems",
        "102": "Food", "103": "Wood", "104": "Coal", "105": "Iron",
        "106": "Fire Crystal", "107": "Hero EXP",
    }
    for iid, name in manual.items():
        item_names.setdefault(iid, {"name_key": "", "name_en": "", "desc_key": "", "desc_en": "", "icon": ""})
        item_names[iid]["name_en"] = name
    cfg["items"] = item_names
    cfg["texts"] = {k: (lang.get(k) or "") for k in TEXT_KEYS}

    # ---------------- Sweet Dreams Shop (2702015) ----------------
    gv_conf = G.parse_lua_data("game_config_default_good_value_conf",
                               apply_buildmeta=True)["slot2"]
    versions = []
    for k, v in gv_conf.items():
        if not isinstance(v, dict) or _int(v.get("activity_id")) != SHOP_ID:
            continue
        ot, st = _int(v.get("open_time")), _int(v.get("sever_time"))
        eff = max(ot, st) if ot > 0 else st
        versions.append({
            "conf_id": int(k), "group": _int(v.get("group")),
            "open_time": ot, "sever_time": st, "effective_day": eff,
            "currency": _int(v.get("currency")), "mail": _int(v.get("mail")),
            "item_exchange": [_int(x) for x in (v.get("item_exchange") or [])],
            "activity_icon": str(v.get("activity_icon") or ""),
        })
    versions.sort(key=lambda x: (x["effective_day"], x["group"]))
    assert [v["group"] for v in versions] == [201501, 201502, 201503, 201504,
                                              201505, 201506, 201507]
    assert [v["effective_day"] for v in versions] == [1, 50, 70, 155, 225, 323, 449]
    assert all(v["currency"] == CURRENCY and v["mail"] == 10116
               and v["item_exchange"] == [100112, 1] for v in versions)

    gv = G.parse_lua_data("game_config_default_good_value",
                          apply_buildmeta=True)["slot2"]
    goods = []
    for k, v in gv.items():
        if not isinstance(v, dict):
            continue
        grp = _int(v.get("group"))
        if grp not in range(201501, 201508):
            continue
        row = {
            "idx": int(k), "group": grp, "order": _int(v.get("order"), 1),
            "table": _int(v.get("table"), 1), "item_id": _int(v.get("item_id")),
            "item_num": max(1, _int(v.get("item_num"), 1)),
            "price": _int(v.get("price")), "currency": _int(v.get("currency")),
            "limit_num": _int(v.get("limit_num")), "limit_type": _int(v.get("limit_type"), 0),
            "limit_des": str(v.get("limit_des") or ""),
            "limit_buy": [_int(x) for x in (v.get("limit_buy") or [])],
            "item_banner": str(v.get("item_banner") or ""),
            "tag_icon": str(v.get("tag_icon") or ""),
            "tag_discount": list(v.get("tag_discount") or []),
        }
        assert row["table"] == 1 and row["currency"] == CURRENCY
        assert row["price"] > 0 and row["limit_num"] > 0 and row["item_id"] > 0
        assert row["limit_type"] in (0, 1)
        assert len(row["limit_buy"]) % 2 == 0
        goods.append(row)
    goods.sort(key=lambda r: (r["group"], r["order"], r["idx"]))
    assert len(goods) == 136, len(goods)
    sizes = Counter(g["group"] for g in goods)
    assert dict(sizes) == {201501: 16, 201502: 16, 201503: 18, 201504: 21,
                           201505: 21, 201506: 22, 201507: 22}, dict(sizes)
    lt = Counter(g["limit_type"] for g in goods)
    assert dict(lt) == {0: 122, 1: 14}, dict(lt)
    assert sum(1 for g in goods if g["limit_buy"]) == 21
    cfg["shop"] = {
        "id": SHOP_ID, "activity_type": 2702, "currency": CURRENCY,
        "mail_id": 10116, "mail_life": 2592000, "mail_sub_type": 116,
        "item_exchange": [100112, 1], "item_id": 100112, "exchange_rate": 1,
        "versions": versions, "goods": goods,
    }

    out = json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(out, "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes; rows", len(random_rows),
          "targets", len(targets), "patterns", len(patterns),
          "extra", len(extra), "tasks", len(tasks), "gifts", len(gifts),
          "chests", len(chests), "shop_versions", len(versions),
          "shop_goods", len(goods), "shop_limit_type", dict(lt))


if __name__ == "__main__":
    main()
