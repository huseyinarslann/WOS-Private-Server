"""Persistent game state for the Whiteout Survival mock server.

Holds all player/world data the mock server mutates across requests
(buildings, resources, heroes, soldiers, alliance, mail, ...).  Stored as a
single JSON file when ``path`` is given; otherwise lives in memory (tests).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path


def _default_data(now: int) -> dict:
    return {
        "version": 1,
        "created": now,
        "uid": 0,
        "nickname": "Dave",
        "resources": {
            "102": 50000000,   # meat / food
            "103": 50000000,   # wood
            "104": 50000000,   # coal
            "105": 50000000,   # iron
            "101": 999999,     # diamonds (gems)
            "100101": 999999,  # speedup / generic token pool
        },
        "backpack": {},        # item_id(str) -> count
        "buildings": {},       # bid(str) -> {lv, status, qid, furniture:[{fid, conf_fid, lv}]}
        "stove": {"switch": 1, "overdrive": 0, "production_food_id": 0, "foods": []},
        "heroes": {},          # hero_id(str) -> hero struct
        "hero_search": {"free_search_times": 0, "total_score": 0},
        "soldiers": {
            "idle": {},        # soldier_id(str) -> count
            "wounded": {},     # soldier_id(str) -> count
            "training": {},    # bid(str) -> barrack struct
            "heal": None,      # {soldiers:{}, finish_ts, total_time}
            "prefabs": [],
            "auto_join_prefab": None,
        },
        "research": {"done": {}, "active": {}},
        "world": {
            "city_point": {"x": 512, "y": 512},
            "next_march_id": 5752001,
            "marches": {},      # str(id) -> march struct
            "mass": {},         # str(id) -> rally (mass) data
            "occupied": {},
            "monsters_dead": {},
            "scouted": {},
            "fog": {},
        },
        "alliance": None,
        "mail": {"next_id": 1, "mails": []},
        "friends": {"friends": [], "applications": [], "aliases": {}},
        "chat": {"messages": [], "token": "MOCK_CHAT_TOKEN", "blocked": []},
        "quests": {"achievements": {}, "chapters": {}, "daily": {}},
        "sign": {"days": 0, "last": 0},
        "vip": {
            "vip_lv": 5, "vip_exp": 1200, "vip_active_endtime": 0,
            "get_daily_exp_ts": 0, "get_daily_gift_ts": 0,
            "uncollected_daily_gift": [],
            "vip_init_time": now - 30 * 86400, "vip_upgrade_time": now - 10 * 86400,
            "frozen": {"state": 0, "frozen_day": 0, "cd_start_ts": 0},
        },
        "pets": {},            # pet_id(str) -> {id, lv, star, skill_lv, ...}
        "pet_adventure": {},
        "experts": {},         # expert_id(str) -> {id, lv, room, skills, ...}
        "equipment": {          # hero gear + chief (lords) gear/charm
            "hero_gear": {},    # uid -> {uid, eid, sid, hid, lv, ...}
            "next_uid": 9001,
            "lords": {},        # e_pid -> {e_pid, lv, stage, ...}
            "lords_gems": {},   # g_pid -> {g_pid, e_pid, lv, stage}  (Chief Charm = lords equipment gem)
            "lords_show": [],
        },
        # --- war / event state (stateful feature handlers, see features_war.py)
        "cross_capital": {      # SvS - State of Power / Cross Capital War
            "stage": 1, "big_stage": 1, "emblem": 0, "score": 0, "arms_race": 0,
            "task_progress": {}, "claimed_goals": [], "claimed_emblem": [],
            "fight_result": 0, "winner_uid": 0, "medkit": 0, "revive_help": 0,
            "match_list": [{"kid": 1001, "score": 0}], "rank": 1,
        },
        "most_lords": {"stage": 1, "score": 0, "task_progress": {}, "claimed": [], "rank": 1},
        "supremacy_war": {
            "in_war": False, "stage": 1, "points": 0, "alliance_points": 0, "dominance": 0,
            "skills": {}, "skill_records": [], "feast_open": {}, "feast_reserved": [],
            "guess": {}, "box_claimed": [], "manifesto": "", "appointments": {},
            "rank_reward_claimed": [], "task_progress": {}, "marches": {}, "next_march": 5800001,
            "gift_records": [],
        },
        "capital_war": {
            "state": 2, "endtime": 0, "president_uid": 200217707, "president_name": "Dave",
            "manifesto": "Mock kingdom", "manifesto_ts": 0, "office_mode": 0, "office_mode_ts": 0,
            "my_office": 0, "applications": {}, "appointments": {}, "bids": {}, "banned": [],
            "buff_ts": 0, "skills_used": {}, "gift_records": [], "schedule_tasks": {},
            "next_task": 1, "kingdom_name": "MockKingdom", "kingdom_flag": 1,
            "goal_claims": [], "receive_reward_ts": 0, "elected_uid": 200217707,
            "history": [], "auto_agree": False, "skill_records": [],
        },
        "base_war": {           # Castle Battle
            "in_battlefield": False, "stage": 1, "layout_id": 1, "grade": 1, "score": 0,
            "troops": {}, "base_troops": {}, "guardian": None, "prepare_invite": [],
            "task_progress": {}, "claimed_tasks": [], "mvp_likes": 0, "reports": [],
            "history": [], "is_match": True, "match_aid": 10001, "defense_formation": {},
            "self_formation": {}, "last_result": {}, "rewards_claimed": [], "next_report": 1,
        },
        "alliance_showdown": {
            "stage": 1, "grade": 1, "type": 0, "applied": False, "formation": [],
            "player": {}, "list": {}, "order": [], "invited": [], "score": 0, "rank": 1,
            "records": [], "warzone_rank": 1, "group": {},
        },
        "alliance_duel": {
            "stage": 1, "score": 0, "alliance_score": 0, "opponent_score": 0, "boxes": [],
            "history": [], "stage_results": {}, "allowed": [10001], "likes": 0, "group": {},
        },
        "homeland": {           # Daybreak Island
            "unlocked": True, "buildings": {}, "next_id": 1, "prosperity": 120,
            "coins": 5000, "wood": 2000, "like_count": 1, "daily_like_time": 0,
            "assist": [], "assist_record": [], "skins": {}, "store_bought": {},
            "prosperity_tasks": {}, "box_opened": 0, "life_tree_ts": 0, "logging_ts": 0,
            "npc_wood": {}, "be_like_record": [], "visited": [], "skins_progress": {},
        },
        "relic_adventure": {    # The Labyrinth (relic_adventure_* config/endpoints)
            "floor": 1, "max_floor": 1, "floors": {}, "auto": False, "free_gift_ts": 0,
            "tasks": {}, "selected": [], "boxes": [], "draws": 0,
        },
        "activities": {},       # event/activity engine: id(str) -> {score, claimed, progress, ...}
        # generic stateful families (features_more.py): claims/plays/cheats/
        # ranks/actions for seasonal events, rewards, trade, shop, decorations, ...
        "families": {},
        "minigames": {          # seasonal mini games (Tundra Games family etc.)
            "matching_pairs": {}, "three_tiles": {}, "magic_potion": {}, "pitch_pot": {},
            "pachinko": {}, "slot_matrix": {}, "pound_pumpkin": {}, "dig_treasure": {},
            "knock_door": {}, "snow_clean": {}, "find_goods": {}, "fishing": {}, "trial_game": {},
            "thanksgiving": {}, "piece_merge": {},
        },
        "shop": {"buys": {}},
        "events": {"claimed": {}, "scores": {}, "progress": {}},
        "climbtower": {"floor": 1, "max_floor": 1, "sweep_ts": 0, "chest_claimed": []},
        "settings": {},
        "survivor": {"save": {}, "law_point": 0},
        "misc": {},
    }


class GameState:
    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else None
        self.lock = threading.RLock()
        self.data = _default_data(int(time.time()))
        if self.path and self.path.exists():
            try:
                loaded = json.loads(self.path.read_text("utf-8"))
                if isinstance(loaded, dict):
                    self._merge(self.data, loaded)
            except Exception as e:  # noqa: BLE001
                print("[state] could not load %s: %r" % (self.path, e), flush=True)

    @staticmethod
    def _merge(base: dict, extra: dict):
        for k, v in extra.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict) and not (
                    k in ("resources", "backpack", "buildings", "heroes", "soldiers",
                          "pets", "experts", "research", "world", "events")):
                GameState._merge(base[k], v)
            else:
                base[k] = v

    # -- persistence -------------------------------------------------------
    def save(self):
        if not self.path:
            return
        try:
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.path)
        except Exception as e:  # noqa: BLE001
            print("[state] save failed: %r" % (e,), flush=True)

    def reset(self):
        with self.lock:
            self.data = _default_data(int(time.time()))
            self.save()

    # -- resources ---------------------------------------------------------
    def res(self, rid) -> int:
        return int(self.data["resources"].get(str(rid), 0))

    def add_res(self, rid, n: int) -> int:
        key = str(rid)
        cur = int(self.data["resources"].get(key, 0)) + int(n)
        self.data["resources"][key] = cur
        return cur

    def spend(self, rid, n: int) -> bool:
        key = str(rid)
        cur = int(self.data["resources"].get(key, 0))
        if cur < n:
            return False
        self.data["resources"][key] = cur - n
        return True

    # -- backpack ----------------------------------------------------------
    def item_count(self, iid) -> int:
        return int(self.data["backpack"].get(str(iid), 0))

    def add_item(self, iid, n: int) -> int:
        key = str(iid)
        cur = int(self.data["backpack"].get(key, 0)) + int(n)
        if cur <= 0:
            self.data["backpack"].pop(key, None)
            return max(cur, 0)
        self.data["backpack"][key] = cur
        return cur

    # -- buildings ---------------------------------------------------------
    def building(self, bid) -> dict | None:
        return self.data["buildings"].get(str(bid))

    def building_level(self, bid) -> int:
        b = self.building(bid)
        return int(b.get("lv", 0)) if b else 0

    def seed_buildings(self, building_info: list[dict]):
        """Seed from notify_shelter_info entries when buildings are empty."""
        if self.data["buildings"]:
            return
        for e in building_info:
            bid = str(e["bid"])
            base = e.get("base") or {}
            self.data["buildings"][bid] = {
                "lv": int(base.get("lv", 1)),
                "status": int(base.get("status", 0)),
                "qid": int(e.get("qid", 0)),
                "furniture": [],
            }

    def set_building_level(self, bid, lv: int):
        b = self.building(bid)
        if b is None:
            b = {"lv": 0, "status": 0, "qid": 0, "furniture": []}
            self.data["buildings"][str(bid)] = b
        b["lv"] = int(lv)
        b["status"] = 0
        b["qid"] = 0

    # -- heroes ------------------------------------------------------------
    def hero(self, hid) -> dict | None:
        return self.data["heroes"].get(str(hid))

    def seed_heroes(self, heroes: list[dict]):
        if self.data["heroes"]:
            return
        for h in heroes:
            self.data["heroes"][str(h["id"])] = dict(h)

    # -- soldiers ----------------------------------------------------------
    def add_soldier(self, sid, n: int):
        key = str(sid)
        cur = int(self.data["soldiers"]["idle"].get(key, 0)) + int(n)
        if cur <= 0:
            self.data["soldiers"]["idle"].pop(key, None)
        else:
            self.data["soldiers"]["idle"][key] = cur

    def add_wounded(self, sid, n: int):
        key = str(sid)
        cur = int(self.data["soldiers"]["wounded"].get(key, 0)) + int(n)
        if cur <= 0:
            self.data["soldiers"]["wounded"].pop(key, None)
        else:
            self.data["soldiers"]["wounded"][key] = cur

    # -- world -------------------------------------------------------------
    def city_point(self) -> dict:
        return dict(self.data["world"]["city_point"])

    def set_city_point(self, x: int, y: int):
        self.data["world"]["city_point"] = {"x": int(x), "y": int(y)}

    # -- alliance ----------------------------------------------------------
    def alliance(self) -> dict | None:
        return self.data.get("alliance")
