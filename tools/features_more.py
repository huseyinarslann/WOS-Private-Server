"""Stateful engine for the remaining event / seasonal / reward / trade /
shop / decoration / speedup / alliance-war protocol families (part 3).

Every req_* protocol that is not already implemented by ``features.py``,
``features_war.py`` or ``mock_server.MockServer.on_req_*`` is registered here
with a handler that mutates persistent GameState under
``state.data["families"][<family>]`` (plus dedicated state for speedups,
shop info arrays, alliance buildings, skin collection, ...).

Families with dedicated semantics (tests assert concrete state):
  alliance_arsenal, mobilization, truck_escort, skin, shop_info,
  duck_market, refine_science, spar_science, speedups, alliance_buildings,
  monopoly, linkage_monopoly, balloon, festival, fortune_card, icebound,
  recharge, red_packet, thanksgiving, snow_clean, piece_merge, puzzle,
  fes, back_event.

Other families use the table-driven engine:
  - claim/award/chest/free-gift protocols -> deduplicated claim log + items
  - dice/roll/gacha/draw/lottery protocols -> deterministic plays + score
  - cheat protocols -> numeric/flag state mutations + cheat log
  - rank queries -> self rank snapshot
  - everything else -> counters / action log / score
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

import features
import live_state
from features import MOCK_AID, MOCK_SERVER_ID, MOCK_UID, ok

UPDATED: set[str] = set()
_SKIP = object()


def _now() -> int:
    return int(time.time())


# ---------------------------------------------------------------------------
# schema-aware responses (only known response fields, coerced to field type)
# ---------------------------------------------------------------------------

def _coerce_scalar(f, v):
    kind = f.kind
    if kind == "integer":
        if isinstance(v, bool):
            return int(v)
        if isinstance(v, (int, float)):
            return int(v)
        if isinstance(v, str):
            try:
                return int(v)
            except ValueError:
                return _SKIP
        return _SKIP
    if kind == "boolean":
        if isinstance(v, (bool, int, float)):
            return bool(v)
        if isinstance(v, str):
            return v not in ("", "0", "false", "False", "no")
        return _SKIP
    if kind == "string":
        return v if isinstance(v, str) else str(v)
    if kind == "binary":
        if isinstance(v, (bytes, bytearray)):
            return bytes(v)
        if isinstance(v, str):
            return v.encode("utf-8")
        return _SKIP
    if kind == "double":
        try:
            return float(v)
        except (TypeError, ValueError):
            return _SKIP
    if kind == "struct":
        if not isinstance(v, dict):
            return _SKIP
        out = {}
        if f.subtype is not None:
            for sf in f.subtype.fields:
                if sf.name in v:
                    cv = _coerce_value(sf, v[sf.name])
                    if cv is not _SKIP:
                        out[sf.name] = cv
        return out if out else _SKIP
    return _SKIP


def _coerce_value(f, v):
    if isinstance(v, (bytes, bytearray)) and f.kind not in ("binary", "string"):
        return _SKIP
    if f.array:
        if isinstance(v, dict):
            items = list(v.values())
        elif isinstance(v, (list, tuple)):
            items = list(v)
        else:
            return _SKIP
        out = []
        for it in items:
            cv = _coerce_scalar(f, it)
            if cv is _SKIP:
                return _SKIP
            out.append(cv)
        return out
    return _coerce_scalar(f, v)


def _safe_rsp(srv, name: str, fields: dict | None = None) -> dict:
    out = {"code": 0}
    if not fields:
        return out
    if "__code__" in fields:
        out["code"] = int(fields.get("__code__") or 0)
    try:
        c2s = srv.c2s
        proto = c2s.get_protocol(name)
        if proto is None or not proto.response:
            return out
        resp = c2s.get_type(proto.response)
    except Exception:  # noqa: BLE001
        return out
    for f in resp.fields:
        if f.name == "code" or f.name not in fields:
            continue
        cv = _coerce_value(f, fields[f.name])
        if cv is not _SKIP:
            out[f.name] = cv
    return out


# ---------------------------------------------------------------------------
# family state helpers
# ---------------------------------------------------------------------------

def _families(st) -> dict:
    return st.data.setdefault("families", {})


def _fam(st, fid: str) -> dict:
    f = _families(st).setdefault(fid, {})
    f.setdefault("ops", 0)
    f.setdefault("score", 0)
    f.setdefault("level", 1)
    f.setdefault("stage", 1)
    f.setdefault("claims", [])
    f.setdefault("claim_log", [])
    f.setdefault("records", [])
    f.setdefault("flags", {})
    f.setdefault("values", {})
    f.setdefault("counters", {})
    f.setdefault("log", [])
    return f


def _num(req: dict, *keys, default: int = 0) -> int:
    for k in keys:
        if k in req and req[k] is not None:
            v = req[k]
            if isinstance(v, bool):
                return int(v)
            if isinstance(v, (int, float)):
                return int(v)
            if isinstance(v, str):
                try:
                    return int(v)
                except ValueError:
                    continue
    return default


def _claim_key(name: str, req: dict) -> str:
    parts = []
    for k in sorted(req or {}):
        v = (req or {})[k]
        if isinstance(v, (int, float, bool, str)):
            parts.append("%s=%s" % (k, v))
    return name + ("|" + ",".join(parts) if parts else "")


def _claim(st, f: dict, name: str, req: dict, now: int, score_add: int = 10,
           key: str | None = None) -> bool:
    k = key or _claim_key(name, req)
    claims = f.setdefault("claims", [])
    if k in claims:
        return False
    claims.append(k)
    f["score"] = int(f.get("score", 0)) + score_add
    clog = f.setdefault("claim_log", [])
    clog.append({"proto": name, "key": k, "ts": now})
    if len(clog) > 100:
        del clog[:-100]
    # No unearned currency is granted here: these generic family endpoints only
    # track claim state until their real progression/reward tables are wired.
    try:
        st.audit("family_claim_no_reward", category="event",
                 detail={"family": f.get("name"), "proto": name, "key": k})
    except Exception:  # noqa: BLE001
        pass
    return True


def _roll(name: str, n: int) -> int:
    h = hashlib.sha256(("%s:%d:%d" % (name, n, MOCK_UID)).encode("utf-8")).digest()
    return 1 + (int.from_bytes(h[:2], "big") % 6)


# ---------------------------------------------------------------------------
# family routing
# ---------------------------------------------------------------------------

_RULES: list[tuple[str, str]] = [
    (r"^req_(?:cheat_)?alliance_arsenal|^req_(?:cheat_)?arsenal_(?:war|league)|^req_(?:cheat_)?arsenal_league",
     "alliance_arsenal"),
    (r"^req_(?:cheat_)?arsenal_", "arsenal"),
    (r"^req_(?:cheat_)?mobilization", "mobilization"),
    (r"^req_(?:cheat_)?alliance_trap", "alliance_trap"),
    (r"^req_(?:cheat_)?frostfire", "frostfire_war"),
    (r"^req_(?:cheat_)?(?:event_)?brawl_war", "brawl_war"),
    (r"^req_(?:cheat_)?find_goods", "find_goods"),
    (r"^req_(?:cheat_)?truck_escort", "truck_escort"),
    (r"^req_(?:cheat_)?triangle_war|^req_alliance_triangle", "triangle_war"),
    (r"^req_(?:cheat_)?fortwar", "fortwar"),
    (r"^req_(?:cheat_)?slg_3_league", "slg_3_league"),
    (r"^req_spectator_", "spectator"),
    (r"^req_(?:cheat_)?alliance_supremacy_war", "alliance_supremacy"),
    (r"^req_(?:cheat_)?icebound", "icebound"),
    (r"^req_(?:cheat_)?anniv", "anniv"),
    (r"^req_(?:cheat_)?balloon", "balloon"),
    (r"^req_(?:cheat_)?duck_?market", "duck_market"),
    (r"^req_(?:cheat_)?fes_", "fes"),
    (r"^req_(?:cheat_)?festival", "festival"),
    (r"^req_(?:cheat_)?fortune_card", "fortune_card"),
    (r"^req_(?:cheat_)?frozen", "frozen"),
    (r"^req_(?:cheat_)?linkage_monopoly", "linkage_monopoly"),
    (r"^req_(?:cheat_)?monopoly", "monopoly"),
    (r"^req_(?:cheat_)?piece_merge", "piece_merge"),
    (r"^req_(?:cheat_)?puzzle", "puzzle"),
    (r"^req_(?:cheat_)?ramadan", "ramadan"),
    (r"^req_(?:cheat_)?recharge", "recharge"),
    (r"^req_(?:cheat_)?red_packet", "red_packet"),
    (r"^req_(?:cheat_)?thanksgiving", "thanksgiving"),
    (r"^req_(?:cheat_)?back_|^req_cheat_start_back|^req_cheat_end_back", "back_event"),
    (r"^req_(?:cheat_)?cumulative", "cumulative"),
    (r"^req_fourteen", "fourteen"),
    (r"^req_(?:get_)?home_", "home_sign"),
    (r"^req_look_for_npc", "look_npc"),
    (r"^req_(?:cheat_)?lost_treasure", "lost_treasure"),
    (r"^req_(?:cheat_)?merge_milestone|^req_cheat_start_merge_milestone", "merge_milestone"),
    (r"^req_(?:cheat_)?new_server_sprint", "new_server_sprint"),
    (r"^req_(?:cheat_)?new_soldier_bp", "new_soldier_bp"),
    (r"^req_(?:cheat_)?paid_sprint", "paid_sprint"),
    (r"^req_(?:cheat_)?privilege_bp", "privilege_bp"),
    (r"^req_(?:cheat_)?general_bp", "general_bp"),
    (r"^req_gift_message", "gift_message"),
    (r"^req_infinite_box", "infinite_box"),
    (r"^req_interactive_act", "interactive_act"),
    (r"^req_(?:cheat_)?snow_", "snow_clean"),
    (r"^req_souvenir", "souvenir"),
    (r"^req_version_up", "version_up"),
    (r"^req_advertising", "advertising"),
    (r"^req_battle_pass", "battle_pass"),
    (r"^req_card_bp", "card_bp"),
    (r"^req_continuous_recharge", "continuous_recharge"),
    (r"^req_month_card", "month_card"),
    (r"^req_optional_gift_pack", "optional_gift_pack"),
    (r"^req_pick_one_gift", "pick_one_gift"),
    (r"^req_get_personal_7days", "personal_7days"),
    (r"^req_(?:get_)?sevenday|^req_get_festival_sevendays|^req_get_sevenday", "sevenday"),
    (r"^req_showcase", "showcase"),
    (r"^req_frost_star_shop", "frost_star_shop"),
    (r"^req_super_vip|^req_svip", "super_vip"),
    (r"^req_stove_skin_gift", "stove_skin_gift"),
    (r"^req_push_", "push_gift"),
    (r"^req_pet_adventure", "pet_adventure"),
    (r"^req_pet_recharge", "pet_recharge"),
    (r"^req_recruitment_", "recruitment"),
    (r"^req_skin_|^req_dress_", "skin"),
    (r"^req_shop_info_array", "shop_info"),
    (r"^req_refine_science", "refine_science"),
    (r"^req_spar_science", "spar_science"),
    (r"^req_refine_|^req_spar_", "spar"),
    (r"^req_get_|^req_receive_|^req_download_reward|^req_gain_anniv", "rewards"),
    (r"^req_(?:set_|settings_)", "settings"),
    (r"^req_cheat_", "cheats"),
    (r"^req_alliance_", "alliance_ops"),
    (r"^req_survivor_", "survivor_ops"),
    (r"^req_travel_|^req_normal_travel", "travel"),
    (r"^req_fog_", "fog"),
    (r"^req_embassy_", "embassy"),
    (r"^req_bulletin_board", "bulletin_board"),
    (r"^req_popularity", "popularity"),
    (r"^req_popular_star", "popular_star"),
    (r"^req_battle_", "battle_misc"),
    (r"^req_world_", "world_misc"),
]

_RULE_RX = [(re.compile(rx), fam) for rx, fam in _RULES]
_SPEEDUP_RX = re.compile(r"(speedup|speed_up|complete_immediately|_immediately)$")


def family_of(name: str) -> str:
    # speedups first: refine/spar science speedups, march/hospital speedups and
    # immediate refreshes are all handled by the dedicated speedup queue hook.
    if _SPEEDUP_RX.search(name):
        return "speedups"
    if name.startswith("req_cheat_alliance_building_") or name.startswith("req_alliance_building_"):
        return "alliance_buildings"
    if name.startswith("req_cheat_"):
        for key, fam in (
                ("festival", "festival"), ("frozen", "frozen"), ("fes_", "fes"),
                ("brawl_war", "brawl_war"), ("puzzle", "puzzle"), ("skin", "skin"),
                ("recharge", "recharge"), ("arsenal", "alliance_arsenal"),
                ("mobilization", "mobilization"), ("piece_merge", "piece_merge"),
                ("thanksgiving", "thanksgiving"), ("truck_escort", "truck_escort"),
                ("snow_clean", "snow_clean"), ("slg_3_league", "slg_3_league")):
            if key in name:
                return fam
    for rx, fam in _RULE_RX:
        if rx.search(name):
            return fam
    tail = name[4:] if name.startswith("req_") else name
    if tail.startswith("cheat_"):
        tail = tail[6:]
    tok = tail.split("_", 1)[0]
    return (tok or "misc") + "_ops"


# ---------------------------------------------------------------------------
# classification + generic table-driven operations
# ---------------------------------------------------------------------------

_QUERY_ENDINGS = (
    "_info", "_infos", "_list", "_records", "_record", "_history", "_detail",
    "_detail_list", "_exist", "_summary", "_report", "_reports", "_panel",
    "_tables", "_formation", "_formations", "_notice", "_watch", "_watch_rsp",
    "_rsp", "_brief", "_content", "_score", "_points", "_quest", "_quests",
    "_state", "_config", "_data", "_cfg", "_status", "_chats", "_teams",
    "_record_infos", "_bullet_chats", "_winning_info", "_apply_list",
    "_invite_list", "_team_detail", "_other_team_info", "_bind_alliance_info",
)
_CLAIM_WORDS = (
    "reward", "reaward", "award", "claim", "_open_chest", "_open_box",
    "open_photo_box", "free_gift", "free_reward", "get_free_box", "take_daily_chest",
    "preview_reward", "acc_box", "get_reward", "get_all_reward", "buy_free_gift",
)
_PLAY_WORDS = ("dice", "roll", "gacha", "draw", "lottery", "hit")

_CHEAT_RE = re.compile(r"(^req_cheat_|_cheat$|_cheat_)")


def _classify(name: str) -> str:
    if _CHEAT_RE.search(name):
        return "cheat"
    if name.endswith(_QUERY_ENDINGS) or name.endswith("_rsp"):
        return "query"
    if any(w in name for w in _CLAIM_WORDS):
        return "claim"
    if "rank" in name:
        return "rank"
    if any(w in name for w in _PLAY_WORDS):
        return "play"
    if name.endswith("_get_quest") or name.endswith("_get_personal_quest") or "_get_" in name:
        return "query"
    if ("start" in name or "begin" in name or "open_activity" in name
            or "enter_" in name or "_enter" in name):
        return "start"
    return "action"


def _cheat_op(name: str, st, f: dict, req: dict, now: int) -> dict:
    f["cheats"] = int(f.get("cheats", 0)) + 1
    scalars = {k: v for k, v in (req or {}).items()
               if isinstance(v, (int, float, bool, str))}
    cargs = f.setdefault("cheat_args", [])
    cargs.append({"proto": name, "args": scalars, "ts": now})
    if len(cargs) > 50:
        del cargs[:-50]
    if "next_stage" in name:
        f["stage"] = int(f.get("stage", 1)) + 1
    if "winning" in name or name.endswith("_win"):
        f.setdefault("flags", {})["winning"] = True
    for k, v in scalars.items():
        if isinstance(v, bool):
            iv = int(v)
        elif isinstance(v, (int, float)):
            iv = int(v)
        else:
            continue
        kl = k.lower()
        if kl in ("grade", "max_rank", "rank") and ("set" in name or "grade" in name):
            f["grade"] = iv
            f["level"] = max(1, iv)
            if kl == "rank" or "rank" in name:
                f["rank_value"] = iv
        elif kl == "stage" and ("set" in name or "stage" in name):
            f["stage"] = max(1, iv)
        elif kl in ("score", "points", "integral", "exp", "add_score", "add_integral",
                    "add_points", "add_exp", "add_glory", "add_popularity",
                    "add_diamond", "num", "count", "value", "progress"):
            if "set" in name and "add" not in name and kl in ("score", "points", "progress"):
                f["score"] = iv
            else:
                f["score"] = max(0, int(f.get("score", 0)) + abs(iv))
    if any(w in name for w in ("start", "open", "finish", "over", "timeup", "reset")):
        f.setdefault("flags", {})[name] = True
        f["event_ts"] = now
    return {"score": int(f.get("score", 0)), "rank": int(f.get("rank_value", 1))}


def _generic_op(name: str, st, f: dict, req: dict, now: int) -> dict:
    op = _classify(name)
    if op == "cheat":
        return _cheat_op(name, st, f, req, now)
    if op == "query":
        f["queries"] = int(f.get("queries", 0)) + 1
        return {}
    if op == "claim":
        _claim(st, f, name, req, now)
        return {"score": int(f.get("score", 0)), "value": int(f.get("score", 0))}
    if op == "rank":
        f["rank_queries"] = int(f.get("rank_queries", 0)) + 1
        sc = int(f.get("score", 0))
        return {"rank": 1, "self_rank": 1, "player_rank": 1, "score": sc, "value": sc}
    if op == "play":
        f["plays"] = int(f.get("plays", 0)) + 1
        roll = _roll(name, f["plays"])
        f["last_roll"] = roll
        f["score"] = int(f.get("score", 0)) + roll
        rec = f.setdefault("records", [])
        rec.append({"proto": name, "roll": roll, "ts": now})
        if len(rec) > 100:
            del rec[:-100]
        sc = int(f.get("score", 0))
        return {"point": roll, "points": roll, "roll": roll, "dice_point": roll,
                "result": roll, "value": roll, "multiple": 1, "score": sc,
                "total_points": sc, "count": f["plays"]}
    if op == "start":
        f["flags"]["active"] = True
        f["started_ts"] = now
        f["counters"]["starts"] = int(f["counters"].get("starts", 0)) + 1
        if name.endswith("_open_activity"):
            f["flags"]["activity_open"] = True
        return {}
    # action / default: every call records work and increments score
    f["counters"]["actions"] = int(f["counters"].get("actions", 0)) + 1
    f["score"] = int(f.get("score", 0)) + 5
    rec = f.setdefault("records", [])
    rec.append({"proto": name, "ts": now})
    if len(rec) > 100:
        del rec[:-100]
    for k, v in (req or {}).items():
        if isinstance(v, (int, float, bool, str)) and len(f["values"]) < 200:
            f["values"][k] = v
    return {}


# ---------------------------------------------------------------------------
# dedicated family hooks
# ---------------------------------------------------------------------------

def _hook_truck(name: str, st, f: dict, req: dict, now: int) -> dict:
    truck = f.setdefault("truck", {"id": 1001, "quality": 1, "refresh_count": 0})
    if name.endswith("refresh_truck_reward"):
        truck["refresh_count"] = int(truck.get("refresh_count", 0)) + 1
        truck["id"] = int(truck.get("id", 1001)) + 1
        truck["quality"] = min(5, int(truck.get("quality", 1)) + 1)
        f["refreshes"] = int(f.get("refreshes", 0)) + 1
        return {"truck_info": {"slot_id": 0, "id": truck["id"], "quality": truck["quality"],
                               "is_finish": False, "diamond_count": 0}}
    if name.endswith("take_truck_reward"):
        key = "take:%s:%s" % (req.get("id", 0), req.get("truck_id", 0))
        if _claim(st, f, name, req, now, score_add=100, key=key):
            f["trucks_taken"] = int(f.get("trucks_taken", 0)) + 1
            rec = f.setdefault("truck_records", [])
            rec.append({"id": _num(req, "id", "truck_id", default=1001),
                        "begin_time": now, "quality": int(truck.get("quality", 1))})
        return {}
    if name.endswith("plunder_fight"):
        plunders = f.setdefault("plunders", [])
        plunders.append({"target_uid": _num(req, "target_uid", default=200217708),
                         "target_kid": _num(req, "target_kid", default=live_state.WORLD_KID),
                         "ts": now, "win": True})
        f["score"] = int(f.get("score", 0)) + 50
        f["last_plunder_time"] = now
        return {"win": True, "plunder_count": len(plunders), "count_refresh_stage": 0,
                "last_plunder_time": now, "target_report_id": len(plunders)}
    if name.endswith(("issue_assisting_unit", "modify_assisting_unit")):
        f["assist_unit"] = {"id": _num(req, "id", default=0),
                            "hero_id": req.get("hero_id") or {}}
        f["assist_issued"] = int(f.get("assist_issued", 0)) + 1
        return {}
    if name.endswith("withdraw_assisting_unit"):
        f["assist_unit"] = {}
        f.pop("assist_issued", None)
        f["assist_issued"] = 0
        f["assist_withdrawn"] = int(f.get("assist_withdrawn", 0)) + 1
        return {}
    if name.endswith(("new_plunder_list", "refresh_plunder_list", "new_enemy_list",
                      "refresh_enemy_list")):
        f["refresh_count"] = int(f.get("refresh_count", 0)) + 1
        f["last_refresh_ts"] = now
        return {}
    if name.endswith("fliter_kingdom_self"):
        f["values"]["filter_kingdom_self"] = req.get("fliter")
        f["values"]["filter_enemy"] = req.get("enemy_fliter")
        f["filters_set"] = int(f.get("filters_set", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_mobilization(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        if "add_score" in name:
            val = _num(req, "score", "value", default=0)
            f["score"] = int(f.get("score", 0)) + max(0, val)
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {"score": int(f["score"]), "rank": 1}
        if "set_grade" in name:
            g = _num(req, "grade", default=1)
            f["grade"] = g
            f["level"] = max(1, g)
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {}
        if "next_stage" in name:
            f["stage"] = int(f.get("stage", 1)) + 1
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {}
        if "refresh_quest" in name:
            f["refresh_count"] = int(f.get("refresh_count", 0)) + 1
            f["quests"] = {"0": {"id": int(f["refresh_count"]) + 1, "pos": 0, "progress": 0}}
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {}
        return _generic_op(name, st, f, req, now)
    tail = name.replace("req_mobilization_", "")
    if tail == "open_info":
        f["info_opened"] = int(f.get("info_opened", 0)) + 1
        return {"player_rank": 1, "rank": 1}
    if tail in ("get_quest", "get_personal_quest"):
        qs = f.setdefault("quests" if tail == "get_quest" else "personal_quests", {})
        pos = _num(req, "pos", default=0)
        q = qs.setdefault(str(pos), {"id": len(qs) + 1, "progress": 0, "pos": pos,
                                     "endtime": now + 86400, "starttime": now})
        f["quest_queries"] = int(f.get("quest_queries", 0)) + 1
        return {"quest": q, "count": len(qs)}
    if tail in ("refresh_quest", "refresh_personal_quest", "refresh_personal_quest_immediately"):
        f["refresh_count"] = int(f.get("refresh_count", 0)) + 1
        pos = _num(req, "pos", default=0)
        f["quests"] = {"0": {"id": int(f["refresh_count"]) + 1, "pos": pos, "progress": 0}}
        f["last_refresh_ts"] = now
        return {}
    if tail == "pick_personal_quest":
        pos = _num(req, "pos", "id", "index", default=1)
        f["picked"] = pos
        f.setdefault("personal_quests", {})[str(pos)] = {"id": pos, "progress": 0, "pos": pos}
        return {}
    if tail == "give_up_quest":
        f["given_up"] = int(f.get("given_up", 0)) + 1
        return {}
    if tail == "buy_count":
        cnt = max(1, _num(req, "count", default=1))
        f["buy_count"] = int(f.get("buy_count", 0)) + cnt
        return {"count": int(f["buy_count"]), "buy_count": int(f["buy_count"])}
    if tail == "get_quest_reward":
        _claim(st, f, name, req, now, score_add=100)
        return {"score": int(f.get("score", 0)), "rank": 1, "pos": 0}
    if tail == "get_milestone_reward":
        _claim(st, f, name, req, now, score_add=50)
        ms = f.setdefault("milestones", [])
        idx = _num(req, "index", "id", default=0)
        if idx not in ms:
            ms.append(idx)
        return {"value": int(f.get("score", 0))}
    if tail == "batch_get_milestone":
        _claim(st, f, name, req, now, score_add=50)
        f["batch_milestone_calls"] = int(f.get("batch_milestone_calls", 0)) + 1
        return {}
    if tail == "get_unlimited_reward":
        if _claim(st, f, name, req, now, score_add=100):
            f["unlimited_claimed"] = int(f.get("unlimited_claimed", 0)) + 1
        return {}
    if tail == "get_score_reward":
        f.setdefault("score_rewards", [])
        idx = _num(req, "id", "score", "index", default=0)
        if idx not in f["score_rewards"]:
            f["score_rewards"].append(idx)
        f["score"] = int(f.get("score", 0)) + 5
        return {"score_reward_lst": [idx], "reward": {}}
    if "rank_list" in tail:
        f["rank_queries"] = int(f.get("rank_queries", 0)) + 1
        return {"rank": 1, "player_rank": 1, "score": int(f.get("score", 0))}
    return _generic_op(name, st, f, req, now)


def _hook_alliance_arsenal(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if name.endswith("sign_up"):
        f["signed_up"] = True
        f["sign_up_ts"] = now
        f.setdefault("signups", []).append(
            {"indexes": list(req.get("indexes") or []), "legion": req.get("legion", 0),
             "ts": now})
        return {}
    if name.endswith("_vote"):
        f.setdefault("votes", []).append(
            {"id": _num(req, "id", default=0),
             "indexes": list(req.get("indexes") or []), "ts": now})
        return {}
    if name.endswith("_vote_notice"):
        f["notice_queries"] = int(f.get("notice_queries", 0)) + 1
        return {}
    if name.endswith("ask_for_battle"):
        f["flags"]["ask_for_battle"] = True
        f.setdefault("records", []).append({"proto": name, "ts": now})
        return {}
    if name.endswith("forbid_for_battle"):
        f["flags"]["forbid_for_battle"] = True
        return {}
    if name.endswith(("_dispatch", "_onekey_dispatch", "_dispatch_operator")):
        f.setdefault("dispatched", []).append(
            {"fights": list(req.get("fights") or []),
             "substitutes": list(req.get("substitutes") or []),
             "legion": req.get("legion", 0), "ts": now})
        f["score"] = int(f.get("score", 0)) + 100
        return {}
    if name.endswith("power_strike_score"):
        val = _num(req, "score", "value", "power_strike_score", default=0)
        if not val:
            val = 100
        f["power_strike_score"] = int(f.get("power_strike_score", 0)) + val
        f["score"] = int(f.get("score", 0)) + val
        return {"score": int(f["score"]), "value": int(f["power_strike_score"])}
    if name.endswith(("send_vote_mail", "send_request_mail")):
        f["mails_sent"] = int(f.get("mails_sent", 0)) + 1
        return {}
    if name.endswith("login_weekly"):
        f["weekly_login_ts"] = now
        f["weekly_logins"] = int(f.get("weekly_logins", 0)) + 1
        return {}
    if name.endswith("get_history"):
        f["history_queries"] = int(f.get("history_queries", 0)) + 1
        f.setdefault("history", []).append({"proto": name, "ts": now, "args": {
            k: v for k, v in req.items() if isinstance(v, (int, str, bool))}})
        return {}
    if name.endswith("get_show_info"):
        f["show_info_queries"] = int(f.get("show_info_queries", 0)) + 1
        return {"infos": []}
    if name.endswith("get_participant_uids"):
        return {"uids": [MOCK_UID]}
    if name.endswith("allowed_alliance"):
        return {"aids": [MOCK_AID]}
    if "win_rate" in name or name.endswith("score_rank"):
        f["rank_queries"] = int(f.get("rank_queries", 0)) + 1
        sc = int(f.get("score", 0))
        return {"rank": 1, "self_rank": 1, "score": sc}
    if name.endswith("_records"):
        f["record_queries"] = int(f.get("record_queries", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_skin(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("skin_equip") or name.endswith("dress_equip"):
        sid = _num(req, "id", default=0)
        theme = _num(req, "theme", default=0)
        f.setdefault("equipped", {})[str(sid)] = {"id": sid, "theme": theme, "ts": now}
        f.setdefault("equip_history", []).append({"id": sid, "theme": theme, "ts": now})
        return {"expire_ts": 0}
    if name.endswith("get_condition_activity_skin"):
        f["condition_queries"] = int(f.get("condition_queries", 0)) + 1
        return {"show_skins": [], "sale_type_skins": []}
    if name.endswith("set_march_skin"):
        f["march_skins"] = [int(x) for x in (req.get("ids") or [])
                            if isinstance(x, (int, float, str)) and str(x).lstrip("-").isdigit()]
        f["march_select_type"] = _num(req, "select_type", default=0)
        return {}
    if name.endswith("auto_use_and_equip"):
        f.setdefault("auto_uses", []).append(
            {"skin_item_id": _num(req, "skin_item_id", default=0),
             "equip_skin_ids": list(req.get("equip_skin_ids") or []), "ts": now})
        sid = _num(req, "skin_item_id", default=0)
        if sid:
            f.setdefault("equipped", {})[str(sid)] = {"id": sid, "theme": 0, "auto": True, "ts": now}
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_duck_market(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("gacha") or "duck_market_gacha" in name:
        f["plays"] = int(f.get("plays", 0)) + 1
        f["floor"] = int(f.get("floor", 1)) + 1
        f["effect"] = 1 + (f["plays"] % 3)
        f["star"] = int(f.get("star", 0)) + f["effect"]
        f["is_down"] = (f["plays"] % 5 == 0)
        f["is_protect"] = True
        f["protect_num"] = 1
        f["cost"] = int(f.get("cost", 0)) + 1
        f["score"] = int(f.get("score", 0)) + f["effect"] * 10
        rec = f.setdefault("records", [])
        rec.append({"proto": name, "floor": f["floor"], "star": f["star"], "ts": now})
        return {"effect": f["effect"], "floor": f["floor"], "is_down": f["is_down"],
                "is_protect": f["is_protect"], "protect_num": f["protect_num"],
                "star": f["star"], "cost_item_cnt": 1}
    if name.endswith("_reward"):
        _claim(st, f, name, req, now, score_add=100)
        f["rewards_claimed"] = int(f.get("rewards_claimed", 0)) + 1
        return {"market_info": {"floor": int(f.get("floor", 1)),
                                "is_down": bool(f.get("is_down", False)),
                                "protect_num": int(f.get("protect_num", 1))}}
    if name.endswith("get_quest_award"):
        if _claim(st, f, name, req, now, score_add=50):
            f.setdefault("quest_awards", []).append(_num(req, "id", "idx", default=0))
        return {}
    if name.endswith("get_cost_award"):
        if _claim(st, f, name, req, now, score_add=50):
            f.setdefault("cost_awards", []).append(_num(req, "id", "cost", default=0))
        return {}
    if name.endswith("records"):
        f["record_queries"] = int(f.get("record_queries", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_shop_info(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("shop_info_array"):
        arr = req.get("arr_id") or []
        if not isinstance(arr, list):
            arr = [arr]
        shop = st.data.setdefault("shop", {})
        shop["info_array_ids"] = arr
        shop["info_array_calls"] = int(shop.get("info_array_calls", 0)) + 1
        return {"map_info": []}
    return _generic_op(name, st, f, req, now)


def _hook_science(branch: str):
    def hook(name: str, st, f: dict, req: dict, now: int) -> dict:
        if _CHEAT_RE.search(name):
            if "finish_all" in name or "max" in name or "reset" in name:
                f["cheats"] = int(f.get("cheats", 0)) + 1
                f["flags"][name] = True
                f["completed"] = int(f.get("completed", 0)) + 1
                return {}
            return _generic_op(name, st, f, req, now)
        if name.endswith("begin_research"):
            tid = _num(req, "tid_lev", "id", "science_id", "tech_id", default=1)
            qid = _num(req, "qid", default=0)
            f.setdefault("active", {})[str(tid)] = {
                "id": tid, "qid": qid, "start_ts": now, "endtime": now + 3600,
                "cost_time": 3600}
            f["begun"] = int(f.get("begun", 0)) + 1
            return {"researchinfo": {"endtime": now + 3600, "qid": qid, "cost_time": 3600}}
        if name.endswith("research_stop"):
            act = f.setdefault("active", {})
            if act:
                k = sorted(act)[0]
                f.setdefault("stopped", []).append(act.pop(k))
            f["stop_count"] = int(f.get("stop_count", 0)) + 1
            return {}
        if "research_complete_immediately" in name or name.endswith("complete_immediately"):
            act = f.setdefault("active", {})
            done = f.setdefault("done", {})
            for k, v in list(act.items()):
                lv = int(done.get(k, 0)) + 1
                done[k] = lv
                v["completed_ts"] = now
                f.setdefault("completion_log", []).append(
                    {"id": v.get("id"), "lv": lv, "ts": now})
            act.clear()
            f["completed"] = int(f.get("completed", 0)) + 1
            return {}
        if "research_speed_up" in name or name.endswith("speed_up"):
            secs = max(1, _num(req, "time", "second", "seconds", "count", default=600))
            f["speedups"] = int(f.get("speedups", 0)) + 1
            f["seconds_saved"] = int(f.get("seconds_saved", 0)) + secs
            act = f.setdefault("active", {})
            for v in act.values():
                v["endtime"] = min(int(v.get("endtime", now)), now)
                v["sped_up"] = True
            return {"give_change": []}
        return _generic_op(name, st, f, req, now)
    return hook


def _hook_speedups(name: str, st, f: dict, req: dict, now: int) -> dict:
    kind = ("march" if "march" in name else
            "research" if "research" in name else
            "hospital" if "hospital" in name else
            "battle" if "battle" in name else
            "immediate" if ("immediately" in name or "complete_immediately" in name) else "other")
    secs = max(1, _num(req, "time", "second", "seconds", "speed_time", "count", default=60))
    if st.res(100101) > 0:
        st.spend(100101, 1)
        f["consumed_speedup_items"] = int(f.get("consumed_speedup_items", 0)) + 1
    elif st.item_count(100101) > 0:
        st.add_item(100101, -1)
        f["consumed_speedup_items"] = int(f.get("consumed_speedup_items", 0)) + 1
    f["count"] = int(f.get("count", 0)) + 1
    f["seconds_saved"] = int(f.get("seconds_saved", 0)) + secs
    by_kind = f.setdefault("by_kind", {})
    by_kind[kind] = int(by_kind.get(kind, 0)) + 1
    ev = f.setdefault("events", [])
    ev.append({"proto": name, "kind": kind, "ts": now, "seconds": secs,
               "id": _num(req, "id", "tid_lev", default=0)})
    if len(ev) > 100:
        del ev[:-100]
    resp: dict = {"ts": now, "finish_ts": now, "endtime": now, "use_count": f["count"],
                  "speedup_count": f["count"]}
    if kind == "march":
        mid = _num(req, "id", default=0)
        march = st.data.get("world", {}).get("marches", {}).get(str(mid))
        if isinstance(march, dict):
            march["endtime"] = now
            march["state"] = 3
            march["sped_up"] = True
            resp["endtime"] = now
        f["march_speedups"] = int(f.get("march_speedups", 0)) + 1
    elif kind == "research":
        # refine/spar science branches have their own queue
        for br in ("refine_science", "spar_science"):
            if name.startswith("req_" + br) or ("_" + br) in name:
                sf = _fam(st, br)
                if "complete_immediately" in name:
                    act = sf.setdefault("active", {})
                    done = sf.setdefault("done", {})
                    for k in list(act):
                        done[k] = int(done.get(k, 0)) + 1
                    act.clear()
                    sf["completed"] = int(sf.get("completed", 0)) + 1
                else:
                    sf["speedups"] = int(sf.get("speedups", 0)) + 1
                    for v in sf.setdefault("active", {}).values():
                        v["endtime"] = now
                        v["sped_up"] = True
                sf["ops"] = int(sf.get("ops", 0)) + 1
        act = st.data.get("research", {}).get("active")
        if isinstance(act, dict) and act:
            if "complete_immediately" in name:
                done = st.data["research"].setdefault("done", {})
                for k in list(act):
                    done[k] = int(done.get(k, 0)) + 1
                act.clear()
            else:
                for v in act.values():
                    if isinstance(v, dict):
                        v["endtime"] = now
        f["research_speedups"] = int(f.get("research_speedups", 0)) + 1
    elif kind == "hospital":
        heal = st.data.get("soldiers", {}).get("heal")
        if isinstance(heal, dict):
            heal["finish_ts"] = now
            heal["sped_up"] = True
        f["hospital_speedups"] = int(f.get("hospital_speedups", 0)) + 1
    elif "refresh_personal_quest_immediately" in name:
        mf = _fam(st, "mobilization")
        mf["refresh_count"] = int(mf.get("refresh_count", 0)) + 1
        mf["last_refresh_ts"] = now
        f["immediate_refreshes"] = int(f.get("immediate_refreshes", 0)) + 1
    elif kind == "battle":
        f["battle_speedups"] = int(f.get("battle_speedups", 0)) + 1
    else:
        f["other_speedups"] = int(f.get("other_speedups", 0)) + 1
    return resp


def _hook_alliance_buildings(name: str, st, f: dict, req: dict, now: int) -> dict:
    f.setdefault("buildings", [])
    f.setdefault("next_id", 1)
    if name.endswith("alliance_building_add"):
        x, y = _num(req, "x", default=597), _num(req, "y", default=597)
        bid = _num(req, "bid", default=0)
        ent = {"id": f["next_id"], "x": x, "y": y, "bid": bid, "hp": 1000, "lv": 1, "ts": now}
        f["next_id"] += 1
        f["buildings"].append(ent)
        a = st.alliance()
        if isinstance(a, dict):
            a.setdefault("buildings", []).append(dict(ent))
        return {}
    if name.endswith("alliance_building_change_hp"):
        x, y, hp = _num(req, "x", default=0), _num(req, "y", default=0), _num(req, "hp", default=0)
        target = next((b for b in f["buildings"] if b["x"] == x and b["y"] == y),
                      f["buildings"][0] if f["buildings"] else None)
        if target is not None:
            target["hp"] = max(0, hp if hp else int(target.get("hp", 1000)) - 100)
        f.setdefault("hp_changes", []).append({"x": x, "y": y, "hp": hp, "ts": now})
        return {}
    if name.endswith("alliance_building_remove"):
        x, y = _num(req, "x", default=0), _num(req, "y", default=0)
        idx = next((i for i, b in enumerate(f["buildings"])
                    if b["x"] == x and b["y"] == y), len(f["buildings"]) - 1)
        if 0 <= idx < len(f["buildings"]):
            rem = f["buildings"].pop(idx)
            f.setdefault("removed", []).append(rem)
        return {}
    if name.endswith("alliance_building_merge"):
        f["merges"] = int(f.get("merges", 0)) + 1
        f["merged"] = True
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_monopoly(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if "dice" in name or name.endswith("_play_free"):
        f["plays"] = int(f.get("plays", 0)) + 1
        roll = _roll(name, f["plays"])
        f["last_roll"] = roll
        f["points"] = int(f.get("points", 0)) + roll
        f["position"] = int(f.get("position", 0)) + roll
        f["score"] = int(f.get("score", 0)) + roll
        if name.endswith("_play_free"):
            f["free_plays"] = int(f.get("free_plays", 0)) + 1
        return {"cheque_id": roll, "total_points": int(f["points"]),
                "free_play_time": max(0, 3 - int(f.get("free_plays", 0)))}
    if any(w in name for w in ("get_reward", "get_boss_reward", "claim_teammate_gift",
                               "free_gift", "record_reward_id")):
        _claim(st, f, name, req, now, score_add=100)
        f["points"] = int(f.get("points", 0)) + 100
        return {}
    if any(w in name for w in ("apply_team", "accept_invite", "accept_apply",
                               "reject_apply", "kick_member", "quit_team")):
        team = f.setdefault("team", {"members": [MOCK_UID], "applies": []})
        if "apply_team" in name:
            f.setdefault("applies", []).append(MOCK_UID)
        elif "accept_apply" in name:
            f.setdefault("applies", []).append(MOCK_UID)
        elif "quit_team" in name:
            team["members"] = []
            team["left"] = True
        elif "kick_member" in name:
            team["kicked"] = _num(req, "uid", default=0)
        else:
            f.setdefault("invites", []).append(MOCK_UID)
        f["team_ops"] = int(f.get("team_ops", 0)) + 1
        return {}
    if "get_team_detail" in name or "get_other_team_info" in name:
        f["team_queries"] = int(f.get("team_queries", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_balloon(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if name.endswith("start_level"):
        f["flags"]["active"] = True
        f["started"] = int(f.get("started", 0)) + 1
        f["level"] = _num(req, "type", default=1) or int(f.get("level", 1))
        f["free_times"] = max(0, 3 - int(f.get("started", 0)))
        return {"free_times": f["free_times"]}
    if name.endswith("_hit"):
        f["hits"] = int(f.get("hits", 0)) + 1
        pt = _roll(name, f["hits"])
        f["last_point"] = pt
        f["score"] = int(f.get("score", 0)) + pt
        return {"point": pt}
    if name.endswith("sign_reward") or name.endswith("sign_reward_all"):
        _claim(st, f, name, req, now, score_add=20)
        f["signs"] = int(f.get("signs", 0)) + 1
        return {}
    if "coin_exchange" in name:
        f["coins_exchanged"] = int(f.get("coins_exchanged", 0)) + 1
        f["score"] = int(f.get("score", 0)) + 10
        return {}
    if name.endswith("_panel"):
        f["panel_queries"] = int(f.get("panel_queries", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_festival(name: str, st, f: dict, req: dict, now: int) -> dict:
    if "turntable_normal_roll" in name or "turntable_lucky_roll" in name:
        f["plays"] = int(f.get("plays", 0)) + 1
        roll = _roll(name, f["plays"])
        f["last_roll"] = roll
        f["score"] = int(f.get("score", 0)) + roll
        f["records"].append({"proto": name, "roll": roll, "ts": now})
        return {"slot_list": [roll]}
    if name.endswith("shop_buy"):
        # paid festival shop: no payment/token config wired -> deny, never grant free items
        f["shop_buys_denied"] = int(f.get("shop_buys_denied", 0)) + 1
        try:
            st.audit("family_shop_denied", category="event",
                     detail={"family": f.get("name"), "proto": name, "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return {"__code__": 3503}
    if name.endswith(("process_reward", "task_reward", "free_gift")):
        _claim(st, f, name, req, now, score_add=100)
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_fortune_card(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("_open"):
        idx = _num(req, "card_idx", "idx", default=1)
        f["open_count"] = int(f.get("open_count", 0)) + 1
        f.setdefault("opened", []).append(idx)
        f.setdefault("flags", {})["card_%d" % idx] = True
        f["score"] = int(f.get("score", 0)) + 10
        return {"idx": idx, "multiple": 1}
    if name.endswith("_restart"):
        f["restart_count"] = int(f.get("restart_count", 0)) + 1
        f["opened"] = []
        return {}
    if name.endswith("set_flag"):
        idx = _num(req, "idx", "flag", "card_idx", "id", default=0)
        f.setdefault("flags", {})["flag_%d" % idx] = True
        f["flags_set"] = int(f.get("flags_set", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_icebound(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("amazing_open_chest"):
        ids = req.get("ids") or []
        _claim(st, f, name, req, now, score_add=10 + 5 * len(ids))
        f["chests_opened"] = int(f.get("chests_opened", 0)) + max(1, len(ids))
        return {"chest_progress": int(f.get("chests_opened", 0))}
    if name.endswith("amazing_refresh"):
        f["refresh_count"] = int(f.get("refresh_count", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_recharge(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if name.endswith("lottery_draw"):
        f["plays"] = int(f.get("plays", 0)) + 1
        roll = _roll(name, f["plays"])
        f["last_roll"] = roll
        f["score"] = int(f.get("score", 0)) + roll
        return {"grid_seq": [roll]}
    if name.endswith("shop_buy_item"):
        # paid recharge shop: no payment wired -> deny, never grant free items
        f["shop_buys_denied"] = int(f.get("shop_buys_denied", 0)) + 1
        try:
            st.audit("family_shop_denied", category="event",
                     detail={"family": f.get("name"), "proto": name, "ts": now})
        except Exception:  # noqa: BLE001
            pass
        return {"__code__": 3503}
    if name.endswith("by_token"):
        f.setdefault("tokens", []).append(_num(req, "id", default=0))
        f["recharged"] = int(f.get("recharged", 0)) + 1
        f["score"] = int(f.get("score", 0)) + 100
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_red_packet(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("_send"):
        f["sent"] = int(f.get("sent", 0)) + 1
        pid = 1000 + f["sent"]
        pkt = {"id": pid, "index": "idx_%d" % pid, "world_index": "w_%d" % pid, "ts": now}
        f.setdefault("packets", []).append(pkt)
        return {"id": pid, "index": pkt["index"], "world_index": pkt["world_index"]}
    if name.endswith("_get"):
        if _claim(st, f, name, req, now, score_add=50):
            f["received"] = int(f.get("received", 0)) + 1
        return {"reward": [{"id": 500000, "count": 1}]}
    if name.endswith("_refresh"):
        f["refresh_count"] = int(f.get("refresh_count", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_thanksgiving(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        val = _num(req, "integral", "num", "count", "value", "add_integral", default=0) or 1
        if "add_alliace_integral" in name:
            f["alliance_integral"] = int(f.get("alliance_integral", 0)) + abs(val)
        else:
            f["person_integral"] = int(f.get("person_integral", 0)) + abs(val)
        f["cheats"] = int(f.get("cheats", 0)) + 1
        return {}
    if name.endswith("menu_submit_dishes"):
        inc = max(1, _num(req, "count", "dishes_id", default=1)) * 10
        f["person_integral"] = int(f.get("person_integral", 0)) + inc
        f["alliance_integral"] = int(f.get("alliance_integral", 0)) + inc
        f["total_integral"] = int(f.get("person_integral", 0)) + int(f.get("alliance_integral", 0))
        f["score"] = int(f.get("score", 0)) + inc
        return {"person_integral": f["person_integral"],
                "alliance_integral": f["alliance_integral"],
                "total_integral": f["total_integral"], "time": now}
    if name.endswith(("feast_open", "feast_reserve")):
        f.setdefault("feast_tables", []).append({"id": _num(req, "id", default=0), "ts": now})
        return {}
    if "cooking_" in name and any(w in name for w in (
            "tiro", "adept", "submit_exchange", "cancel_exchange", "cooking_exchange",
            "give_food", "apply_food", "cancel_apply")):
        key = name.replace("req_thanksgiving_", "")
        cnt = f.setdefault("cooking", {})
        cnt[key] = int(cnt.get(key, 0)) + 1
        f["score"] = int(f.get("score", 0)) + 10
        return {}
    if name.endswith(("sign_get_reward", "sign_get_all_reward")):
        _claim(st, f, name, req, now, score_add=20)
        f["signs"] = int(f.get("signs", 0)) + 1
        return {"received_mark": [{"day": _num(req, "day", default=1), "receive_type": 0}]}
    return _generic_op(name, st, f, req, now)


def _hook_snow_clean(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if name.endswith("snow_clean_start"):
        mission = _num(req, "mission", default=1)
        f["mission"] = mission
        f["flags"]["active"] = True
        f["started"] = int(f.get("started", 0)) + 1
        return {"mission": {"map_id": mission}}
    if name.endswith("snow_clean_over"):
        mission = _num(req, "mission", default=f.get("mission", 1))
        f["flags"]["active"] = False
        f["clears"] = int(f.get("clears", 0)) + 1
        f["score"] = int(f.get("score", 0)) + 100
        f.setdefault("records", []).append({"mission": mission, "ts": now})
        return {"sdk_resp_data": ""}
    if name.endswith("snow_clean_save"):
        f["saves"] = int(f.get("saves", 0)) + 1
        return {}
    if name.endswith("snow_clean_equipment_upgrade"):
        idx = str(_num(req, "index", default=0))
        eq = f.setdefault("equipment", {})
        eq[idx] = int(eq.get(idx, 0)) + 1
        return {}
    if name.endswith("snow_clean_task"):
        tid = _num(req, "task_id", default=0)
        f.setdefault("tasks", {})[str(tid)] = True
        return {"task_ids": sorted(int(x) for x in f["tasks"])}
    return _generic_op(name, st, f, req, now)


def _hook_piece_merge(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        if "add_stars" in name:
            f["stars"] = int(f.get("stars", 0)) + max(1, _num(req, "star", "stars", "count", default=1))
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {}
        return _generic_op(name, st, f, req, now)
    if "claim_" in name:
        _claim(st, f, name, req, now, score_add=50)
        if "star_reward" in name:
            f["stars"] = int(f.get("stars", 0)) + 1
        f.setdefault("claimed_rewards", []).append(
            _num(req, "piece_id", "id", "reward_id", "idx", default=0))
        return {}
    if name.endswith(("generate_main", "generate_branch")):
        f["generated"] = int(f.get("generated", 0)) + 1
        board = f.setdefault("board", {})
        board["generator"] = _num(req, "grid_id", default=0) or 1
        return {"board_update": {}}
    if "use_piece" in name or "drag_piece" in name or "warehouse_take" in name:
        f["piece_ops"] = int(f.get("piece_ops", 0)) + 1
        f.setdefault("used_pieces", []).append(_num(req, "grid_id", "piece_id", default=0))
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_puzzle(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        return _generic_op(name, st, f, req, now)
    if name.endswith("unlock_photo"):
        f.setdefault("photos", []).append(_num(req, "id", default=0))
        f["progress"] = int(f.get("progress", 0)) + 1
        return {}
    if name.endswith("open_photo_box"):
        cnt = max(1, _num(req, "count", default=1))
        f["boxes_opened"] = int(f.get("boxes_opened", 0)) + cnt
        f["score"] = int(f.get("score", 0)) + 10 * cnt
        return {"map": {}}
    if name.endswith(("alliance_give_fragment", "alliance_request_fragment",
                      "alliance_unrequest_fragment", "alliance_receive_fragment",
                      "recycle_fragment")):
        fr = f.setdefault("fragments", {})
        fid = str(_num(req, "fragment_id", "id", default=0))
        if "recycle" in name or "give" in name:
            fr[fid] = max(0, int(fr.get(fid, 0)) - 1)
        else:
            fr[fid] = int(fr.get(fid, 0)) + 1
        f.setdefault("fragment_ops", []).append({"proto": name, "fid": fid, "ts": now})
        return {}
    if name.endswith("shop_buy_item"):
        f["shop_buys"] = int(f.get("shop_buys", 0)) + 1
        return {}
    if name.endswith(("alliance_receive_like", "add_client_theme_map")):
        f["likes"] = int(f.get("likes", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_fes(name: str, st, f: dict, req: dict, now: int) -> dict:
    if _CHEAT_RE.search(name):
        if "add_integral" in name:
            val = _num(req, "integral", "num", "add_integral", "value", default=1)
            f["integral"] = int(f.get("integral", 0)) + abs(val)
            f["score"] = int(f.get("score", 0)) + abs(val)
            f["cheats"] = int(f.get("cheats", 0)) + 1
            return {}
        return _generic_op(name, st, f, req, now)
    if name.endswith("bp_donate_item"):
        f["donated"] = int(f.get("donated", 0)) + 1
        f["score"] = int(f.get("score", 0)) + 50
        f["integral"] = int(f.get("integral", 0)) + 50
        return {"num": int(f["donated"])}
    if name.endswith("bp_rank"):
        f["rank_queries"] = int(f.get("rank_queries", 0)) + 1
        return {"rank": 1, "score": int(f.get("score", 0))}
    return _generic_op(name, st, f, req, now)


def _hook_back_event(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith("sign_in_one_click_award") or name.endswith("sign_in_getaward_byday"):
        _claim(st, f, name, req, now, score_add=20)
        f["sign_days"] = int(f.get("sign_days", 0)) + 1
        return {"award_success_list": [int(f["sign_days"])]}
    if name.endswith("guide_finish"):
        f["guide_done"] = True
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_home_sign(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith(("sign_get_reward", "sign_get_all_reward")):
        _claim(st, f, name, req, now, score_add=20)
        f["sign_days"] = int(f.get("sign_days", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


def _hook_recruitment(name: str, st, f: dict, req: dict, now: int) -> dict:
    if name.endswith(("collect_soldier", "recruit_soldier")):
        sid = _num(req, "soldier_id", "id", default=10100)
        cnt = max(1, _num(req, "count", "num", "soldier_num", default=1))
        st.add_soldier(sid, cnt)
        f["collected"] = int(f.get("collected", 0)) + cnt
        f["score"] = int(f.get("score", 0)) + 10
        return {}
    if name.endswith("dismiss"):
        f["dismissed"] = int(f.get("dismissed", 0)) + 1
        return {}
    return _generic_op(name, st, f, req, now)


SPECIAL = {
    "truck_escort": _hook_truck,
    "mobilization": _hook_mobilization,
    "alliance_arsenal": _hook_alliance_arsenal,
    "skin": _hook_skin,
    "duck_market": _hook_duck_market,
    "shop_info": _hook_shop_info,
    "refine_science": _hook_science("refine_science"),
    "spar_science": _hook_science("spar_science"),
    "speedups": _hook_speedups,
    "alliance_buildings": _hook_alliance_buildings,
    "monopoly": _hook_monopoly,
    "linkage_monopoly": _hook_monopoly,
    "balloon": _hook_balloon,
    "festival": _hook_festival,
    "fortune_card": _hook_fortune_card,
    "icebound": _hook_icebound,
    "recharge": _hook_recharge,
    "red_packet": _hook_red_packet,
    "thanksgiving": _hook_thanksgiving,
    "snow_clean": _hook_snow_clean,
    "piece_merge": _hook_piece_merge,
    "puzzle": _hook_puzzle,
    "fes": _hook_fes,
    "back_event": _hook_back_event,
    "home_sign": _hook_home_sign,
    "recruitment": _hook_recruitment,
}


# ---------------------------------------------------------------------------
# handler factory + registration
# ---------------------------------------------------------------------------

def _make_handler(name: str, fam: str):
    hook = SPECIAL.get(fam)

    def h(srv, conn, req):
        st = srv.state
        req = req or {}
        now = _now()
        with st.lock:
            f = _fam(st, fam)
            f["ops"] = int(f.get("ops", 0)) + 1
            f["last"] = name
            if hook is not None:
                rsp = hook(name, st, f, req, now) or {}
            else:
                rsp = _generic_op(name, st, f, req, now) or {}
            log = f.setdefault("log", [])
            log.append({"proto": name, "ts": now})
            if len(log) > 60:
                del log[:-60]
            st.save()
        return _safe_rsp(srv, name, rsp)

    h.__name__ = "h_more_" + name
    return h


def _catalog_req_names() -> list[str]:
    p = Path(__file__).resolve().parent.parent / "research" / "endpoints_catalog.json"
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    return [e.get("name", "") for e in data.get("endpoints", [])
            if e.get("kind") == "c2s" and str(e.get("name", "")).startswith("req_")]


def _register_all():
    names = set(features.GENERIC) | set(_catalog_req_names())
    for name in sorted(names):
        if name in features.HANDLERS and name not in features.GENERIC:
            continue
        fam = family_of(name)
        features.HANDLERS[name] = _make_handler(name, fam)
        UPDATED.add(name)
    features.GENERIC.difference_update(UPDATED)


_register_all()
