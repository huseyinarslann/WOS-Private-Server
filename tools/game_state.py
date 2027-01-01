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
        # Capital War office held by the player (base_info.office; 1 = president)
        "office": 0, "appoint_time": 0, "appointer_office": 0, "appointer_uid": 0,
        "buff_office": 0,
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
        # --- war / event state (stateful feature handlers, see tools/features_war.py)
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
            "manifesto": "Mock kingdom", "manifesto_ts": 0, "manifesto_like_id": 0,
            "office_mode": 0, "office_mode_ts": 0,
            "my_office": 0, "applications": {}, "appointments": {}, "bids": {}, "banned": [],
            "orders": {}, "candidates": {}, "auto_agree_map": {},
            "buff_ts": 0, "buff_office": 0, "dominance": 1000,
            "skills": {}, "skills_used": {}, "skill_records": [], "skill_next_id": 1,
            "gifts": {"sent": {}, "uids": []}, "gift_records": [], "gift_next_id": 1,
            "schedule_tasks": {}, "next_task": 1,
            "kingdom_name": "MockKingdom", "kingdom_flag": 1,
            "modify_name_count": 0, "modify_name_ts": 0,
            "goal_claims": [], "receive_reward_ts": 0, "elected_uid": 200217707,
            "history": [], "auto_agree": False,
            "appoint_records": [], "last_office_ts": {},
            "buffs": {}, "war_bans": {},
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
        "homeland": {           # Daybreak Island (homeland.py real state)
            "unlocked": True, "buildings": {}, "next_id": 1, "extra_prosperity": 0,
            "coins": 0, "wood": 0, "pieces": {}, "like_count": 0, "daily_like_time": 0,
            "assist": [], "assist_record": [], "be_like_record": [], "skins": {},
            "shop_bought": {}, "shop_refresh_ts": 0, "prosperity_tasks": [],
            "token_ts": 0, "life_tree_ts": 0, "recovered": [], "visited": [],
        },
        "relic_adventure": {    # The Labyrinth (relic_adventure_* real state; see tools/labyrinth.py)
            "conf_id": 0, "group": 0, "start_ts": 0, "end_ts": 0, "version": 0,
            "floor": 1, "max_floor": 1,
            "floor_data": {"floor": 1, "big_reward": None, "open_grids": {}, "is_open": False},
            "is_auto": False, "draws": 0, "task_day": "", "quests": {}, "finishs": {},
            "open_acc_box": [], "free_gift_ts": 0, "free_gift_day": "", "free_day": "",
            "winning_records": [], "next_record": 0, "schema": 2,
        },
        "activities": {},       # event/activity engine: id(str) -> {score, claimed, progress, ...}
        # generic stateful families (tools/features_more.py): claims/plays/cheats/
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
    """Game state with SQLite persistence (snapshot + ledger + audit log).

    ``path`` is the legacy JSON mirror path (``tools/mock_state.json``).  When
    a path is given, the authoritative data lives in a sibling SQLite
    database (``mock_state.db``, override with ``WOS_DB_PATH``); the JSON file
    is kept in sync atomically for compatibility with admin tools.  If the
    JSON file was edited externally while the server was stopped (mtime newer
    than the last mirror write) it is imported back into the database.

    With ``path=None`` everything stays in memory (unit tests).
    Set ``WOS_DB=0`` to disable SQLite completely and use JSON only.
    """

    DEFAULT_UID = 200217707

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else None
        self.lock = threading.RLock()
        self._db_lock = threading.RLock()
        self.db = None
        self.backup_dir: Path | None = None
        self.backup_interval = 0
        self.backup_keep = 30
        self._rev = 0
        self._current_ref = ""
        self._ctx: dict = {}
        self._resource_reasons: dict[str, str] = {}
        self._last_backup_ts = 0.0
        now = int(time.time())
        self.data = _default_data(now)
        if self.path is not None:
            self._init_store(now)
        self._last_saved_resources = {
            str(k): int(v) for k, v in (self.data.get("resources") or {}).items()
            if isinstance(v, (int, float))
        }

    # -- persistence wiring ------------------------------------------------
    def _init_store(self, now: int):
        if os.environ.get("WOS_DB", "1") == "0":
            # legacy JSON-only mode
            if self.path and self.path.exists():
                try:
                    loaded = json.loads(self.path.read_text("utf-8"))
                    if isinstance(loaded, dict):
                        self._merge(self.data, loaded)
                except Exception as e:  # noqa: BLE001
                    print("[state] could not load %s: %r" % (self.path, e), flush=True)
            return
        try:
            import game_db
        except Exception as e:  # noqa: BLE001
            print("[state] SQLite backend unavailable (%r); JSON only" % (e,), flush=True)
            if self.path and self.path.exists():
                try:
                    loaded = json.loads(self.path.read_text("utf-8"))
                    if isinstance(loaded, dict):
                        self._merge(self.data, loaded)
                except Exception:  # noqa: BLE001
                    pass
            return
        db_path = Path(os.environ.get("WOS_DB_PATH") or self.path.with_suffix(".db"))
        try:
            self.db = game_db.GameDB(db_path)
        except Exception as e:  # noqa: BLE001
            print("[state] could not open SQLite DB %s: %r; JSON only" % (db_path, e), flush=True)
            self.db = None
            if self.path.exists():
                try:
                    loaded = json.loads(self.path.read_text("utf-8"))
                    if isinstance(loaded, dict):
                        self._merge(self.data, loaded)
                except Exception:  # noqa: BLE001
                    pass
            return
        self.backup_dir = Path(os.environ.get("WOS_BACKUP_DIR") or (self.path.parent / "backups_auto"))
        try:
            self.backup_interval = int(os.environ.get("WOS_BACKUP_INTERVAL", "600") or 0)
        except ValueError:
            self.backup_interval = 600
        try:
            self.backup_keep = int(os.environ.get("WOS_BACKUP_KEEP", "30") or 30)
        except ValueError:
            self.backup_keep = 30

        db_loaded = self.db.load_snapshot()
        json_data, json_mtime = None, None
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text("utf-8"))
                if isinstance(raw, dict):
                    json_data = raw
                    json_mtime = self.path.stat().st_mtime
            except Exception as e:  # noqa: BLE001
                print("[state] could not load %s: %r" % (self.path, e), flush=True)
        try:
            mirrored_mtime = float(self.db.get_meta("json_mtime") or 0)
        except ValueError:
            mirrored_mtime = 0.0

        source = None
        if db_loaded is not None:
            self.data = db_loaded[0]
            self._rev = int(db_loaded[2])
            if json_data is not None and json_mtime and json_mtime > mirrored_mtime + 1.5:
                self._merge(self.data, json_data)
                source = "json_newer_than_db"
        elif json_data is not None:
            self._merge(self.data, json_data)
            source = "json_import"

        if source:
            # persist the imported state as a new revision and record why
            self._rev = self.db.save_snapshot(
                self.data, [], self._build_import_audits(source), self._player_row(now),
                "db_import", now, rev=self._rev + 1,
                meta_updates={"json_mtime": "%.6f" % (json_mtime or time.time())},
            )

    def _build_import_audits(self, source: str) -> list[dict]:
        return [{
            "action": "state_import", "category": "system",
            "detail": {"source": source, "path": str(self.path),
                       "rev": self._rev + 1},
        }]

    def close(self):
        with self._db_lock:
            if self.db is not None:
                self.db.close()
                self.db = None

    # -- context helpers ---------------------------------------------------
    def set_request_context(self, proto: str, session=None, conn_id: int = 0):
        now = int(time.time())
        self._ctx = {"proto": str(proto or ""), "session": session,
                     "conn_id": int(conn_id or 0), "ts": now}
        if proto:
            self._current_ref = "%s#c%s#s%s" % (proto, conn_id, session)
        else:
            self._current_ref = ""

    def clear_request_context(self):
        self._ctx = {}
        self._current_ref = ""

    def note_resource_reason(self, res_id, reason: str):
        """Attach a semantic reason to the next ledger entries of a resource."""
        self._resource_reasons[str(res_id)] = str(reason)

    def _default_reason(self) -> str:
        proto = (self._ctx or {}).get("proto") or ""
        return proto or "system"

    def _ref(self) -> str:
        return self._current_ref or "system"

    # -- audit / request logging ------------------------------------------
    def audit(self, action: str, category: str = "game", before=None, after=None,
              detail=None, result: str = "ok", ref: str | None = None):
        """Record an important action in the audit log (immediate, own tx)."""
        if self.db is None:
            return
        uid = int(self.data.get("uid") or self.DEFAULT_UID)
        try:
            self.db.add_audit(int(time.time()), uid, action, category, before, after,
                              result, detail, ref if ref is not None else self._ref())
        except Exception as e:  # noqa: BLE001
            print("[audit] failed: %r" % (e,), flush=True)

    def record_request(self, proto: str, session, code, ms: float,
                       conn_id: int = 0, ts: int | None = None, ref: str = ""):
        if self.db is None:
            return
        uid = int(self.data.get("uid") or self.DEFAULT_UID)
        try:
            self.db.log_request(int(ts or time.time()), uid, conn_id, proto, session, code, ms, ref)
        except Exception as e:  # noqa: BLE001
            print("[reqlog] failed: %r" % (e,), flush=True)

    def ledger_history(self, limit: int = 50, res_id=None) -> list[dict]:
        return self.db.ledger(limit, res_id) if self.db is not None else []

    def audit_history(self, limit: int = 50, action=None) -> list[dict]:
        return self.db.audit(limit, action) if self.db is not None else []

    def request_history(self, limit: int = 50, proto=None) -> list[dict]:
        return self.db.requests(limit, proto) if self.db is not None else []

    def db_stats(self) -> dict:
        return self.db.stats() if self.db is not None else {}

    # -- state persistence -------------------------------------------------
    def _player_row(self, now: int | None = None) -> dict:
        d = self.data
        now = now or int(time.time())
        power = 0
        try:
            import live_state
            power = int(live_state.compute_power(d))
        except Exception:  # noqa: BLE001
            try:
                power = int((d.get("misc") or {}).get("power") or 0)
            except Exception:  # noqa: BLE001
                power = 0
        lv = 0
        try:
            lv = int(((d.get("buildings") or {}).get("301") or {}).get("lv") or 0)
        except Exception:  # noqa: BLE001
            lv = 0
        return {
            "uid": int(d.get("uid") or self.DEFAULT_UID),
            "nickname": d.get("nickname") or "",
            "power": power,
            "furnace_lv": lv,
            "created_ts": int(d.get("created") or now),
        }

    def _resource_changes(self, now: int) -> list[dict]:
        cur = {}
        for k, v in (self.data.get("resources") or {}).items():
            try:
                cur[str(k)] = int(v)
            except (TypeError, ValueError):
                continue
        keys = set(cur) | set(self._last_saved_resources)
        changes = []
        ref = self._ref()
        for key in sorted(keys, key=lambda x: (len(x), x)):
            before = int(self._last_saved_resources.get(key, 0))
            after = int(cur.get(key, 0))
            if before == after:
                continue
            reason = self._resource_reasons.get(key) or self._default_reason()
            changes.append({"ts": now, "res_id": key, "delta": after - before,
                            "before": before, "after": after, "reason": reason, "ref": ref})
        return changes

    def _write_json_mirror(self) -> float:
        if self.path is None:
            return 0.0
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.path)
        try:
            return self.path.stat().st_mtime
        except OSError:
            return time.time()

    def save(self):
        with self._db_lock, self.lock:
            now = int(time.time())
            if self.db is None:
                if self.path is not None:
                    self._write_json_mirror()
                return
            changes = self._resource_changes(now)
            self._resource_reasons.clear()
            json_mtime = self._write_json_mirror() if self.path is not None else 0.0
            self._rev += 1
            meta = {"json_mtime": "%.6f" % json_mtime} if self.path is not None else None
            self._rev = self.db.save_snapshot(
                self.data, changes, [], self._player_row(now), self._ref(), now,
                rev=self._rev, meta_updates=meta,
            )
            self._last_saved_resources = {
                str(k): int(v) for k, v in (self.data.get("resources") or {}).items()
                if isinstance(v, (int, float))
            }
            self._maybe_backup(now)

    def _maybe_backup(self, now: int):
        if self.db is None or self.backup_dir is None or self.backup_interval <= 0:
            return
        if self._last_backup_ts and now - self._last_backup_ts < self.backup_interval:
            return
        self._last_backup_ts = now
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
            db_dest = self.backup_dir / ("state_%s.db" % stamp)
            size = self.db.backup_to(db_dest)
            if self.path is not None and self.path.exists():
                import shutil
                shutil.copy2(self.path, self.backup_dir / ("state_%s.json" % stamp))
            self.db.log_backup(now, str(db_dest), int(size), "auto")
            files = sorted(self.backup_dir.glob("state_*.db"))
            keep = max(1, int(self.backup_keep or 30))
            for old in files[:-keep]:
                for ext in (".db", ".json"):
                    p = old.with_suffix(ext)
                    try:
                        p.unlink()
                    except OSError:
                        pass
        except Exception as e:  # noqa: BLE001
            print("[backup] failed: %r" % (e,), flush=True)

    @staticmethod
    def _merge(base: dict, extra: dict):
        for k, v in extra.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict) and not (
                    k in ("resources", "backpack", "buildings", "heroes", "soldiers",
                          "pets", "experts", "research", "world", "events")):
                GameState._merge(base[k], v)
            else:
                base[k] = v

    def reset(self):
        with self.lock:
            self.data = _default_data(int(time.time()))
            self._last_saved_resources = {
                str(k): int(v) for k, v in (self.data.get("resources") or {}).items()
                if isinstance(v, (int, float))
            }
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
        if key == "101" and n > 0 and self.data.get("natural_start"):
            try:
                import mobilization as _mob
                _mob.on_gems_spent(self, int(n))
            except Exception:  # noqa: BLE001
                pass
        if n > 0 and self.data.get("natural_start"):
            try:
                import puzzle as _puzzle
                _puzzle.on_item_consumed(self, int(rid), int(n))
            except Exception:  # noqa: BLE001
                pass
        return True

    # -- backpack ----------------------------------------------------------
    def item_count(self, iid) -> int:
        return int(self.data["backpack"].get(str(iid), 0))

    def add_item(self, iid, n: int) -> int:
        key = str(iid)
        cur = int(self.data["backpack"].get(key, 0)) + int(n)
        if cur <= 0:
            self.data["backpack"].pop(key, None)
            out = max(cur, 0)
        else:
            self.data["backpack"][key] = cur
            out = cur
        if int(n) < 0 and self.data.get("natural_start"):
            try:
                import mobilization as _mob
                _mob.on_item_used(self, int(iid), -int(n))
                _mob.on_speedup(self, int(iid), -int(n))
            except Exception:  # noqa: BLE001
                pass
            try:
                import slg3_league as _slg3
                _slg3.on_speedup_item(self, int(iid), -int(n))
            except Exception:  # noqa: BLE001
                pass
            try:
                import frozen_soil as _frozen_soil
                _frozen_soil.on_speedup_item(self, int(iid), -int(n))
            except Exception:  # noqa: BLE001
                pass
            try:
                import puzzle as _puzzle
                _puzzle.on_item_consumed(self, int(iid), -int(n))
            except Exception:  # noqa: BLE001
                pass
            try:
                import target_integral as _ti
                _ti.on_item_used(self, int(iid), -int(n))
                _ti.on_speedup(self, int(iid), -int(n))
            except Exception:  # noqa: BLE001
                pass
        return out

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
