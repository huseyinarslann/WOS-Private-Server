"""Admin helpers for the Whiteout Survival mock server state (offline edits).

Run ONLY while mock_server is stopped (the running server keeps GameState in
memory and saves over the file on every request):

    tools\\python\\python.exe -X utf8 tools\\admin_actions.py furnace-max
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py full-village [soldiers_per_type]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py account-max [core|all]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py world-bots [count] [force]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py teleport-items
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py capital-war-start [seconds] [capture_finish_sec]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py alliance-one-tap [on|off]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py avatar <figure_id>
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py capital-war-fight [seconds]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py capital-war-protected [seconds]
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py set-building <bid> <lv>
    tools\\python\\python.exe -X utf8 tools\\admin_actions.py status
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import game_state  # noqa: E402
import live_state  # noqa: E402

STATE_PATH = ROOT / "tools" / "mock_state.json"
BUILD_LEVELS = ROOT / "tools" / "build_levels.json"
HERO_SKILLS = ROOT / "tools" / "hero_skills.json"


def _load() -> game_state.GameState:
    st = game_state.GameState(STATE_PATH)
    live_state.ensure_seed(st)
    return st


def _build_cfg() -> dict:
    try:
        return json.loads(BUILD_LEVELS.read_text("utf-8")).get("buildings", {})
    except Exception:  # noqa: BLE001
        return {}


def _hero_skills() -> dict:
    try:
        return json.loads(HERO_SKILLS.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def furnace_max(st) -> None:
    with st.lock:
        b = st.data.setdefault("buildings", {}).setdefault(
            "301", {"lv": 1, "status": 0, "qid": 0, "furniture": []})
        b["lv"] = 80  # build301 max level (FC10, city_building_firecrystal_furnace_10)
        b["status"] = 0
        b["qid"] = 0
        live_state.sync_furniture(st.data)
        st.save()
    print("furnace 301 -> lv", st.building_level(301))


def full_village(st, soldiers: int = 50_000_000) -> None:
    """Max every building (client config max_lv), 50M T12 troops per branch,
    all 74 heroes lvl 80 / 5 stars / skill lv 5, valid default avatar."""
    now = int(time.time())
    cfg = _build_cfg()
    skills_map = _hero_skills()
    with st.lock:
        blds = st.data.setdefault("buildings", {})
        for bid_s, b in blds.items():
            conf = cfg.get(str(bid_s)) or {}
            mx = int(conf.get("max_lv") or 80)
            b["lv"] = mx
            b["status"] = 0
            b["qid"] = 0
        q = st.data.get("queues")
        if isinstance(q, dict):
            q["map"] = {}
        live_state.sync_furniture(st.data)

        sold = st.data.setdefault("soldiers", {})
        sold["idle"] = {
            "11200": int(soldiers),  # T12 infantry (piyade)
            "21200": int(soldiers),  # T12 lancer  (mizrakci)
            "31200": int(soldiers),  # T12 marksman (nisanci)
        }
        sold["wounded"] = {}
        sold["training"] = {}

        heroes = st.data.setdefault("heroes", {})
        for hid in range(50000, 50074):
            sids = skills_map.get(str(hid)) or [
                500000 + (hid - 50000) * 10 + i for i in range(6)]
            sids = [int(s) for s in sids if int(s) > 0]
            heroes[str(hid)] = {
                "id": hid, "lev": 80, "star": 30,
                "skills": [{"id": sid, "lv": 5} for sid in sids],
                "recruit_ts": now - 86400, "hint": False, "elv": 0, "training_lev": 0,
            }

        misc = st.data.setdefault("misc", {})
        if not misc.get("image"):
            misc["image"] = live_state.DEFAULT_IMAGE
        st.save()
    b301 = st.building_level(301)
    print("full village: %d buildings maxed (furnace=%s), soldiers T12 11200/21200/31200=%s each, "
          "heroes=%d lvl80/5*, image=%s" % (len(blds), b301, f"{soldiers:,}", len(heroes), misc.get("image")))


def gameplay_max(st) -> None:
    """Max pets (all 15: lv 150 / break 14), chief gear (lords equipment 1..6
    max), opinion/satisfaction seed and cheap shop extras."""
    now = int(time.time())
    with st.lock:
        pets = st.data.setdefault("pets", {})
        for pid in range(55001, 55016):
            pets[str(pid)] = {
                "id": pid, "lv": 150, "break_lv": 14, "attr": [], "wash_attr": [],
                "is_unlock": True,
                "pet_domestication_info": {"type": 1, "last_time": now,
                                           "count": 5, "value": 100, "total_count": 5},
            }
        st.data.setdefault("misc", {})["pet_show"] = 55001
        eq = st.data.setdefault("equipment", {})
        eq["lords"] = {str(pid): {"e_pid": pid, "lv": 100, "stage": 10,
                                  "equip_id": maxid}
                       for pid, maxid in live_state.LORDS_EQUIP_MAX.items()}
        eq["lords_show"] = True
        # fill survivor capacity to 32 (HUD 16/32 -> 32/32)
        surv = st.data.setdefault("survivors", [])
        sid_next = max([int(s.get("sid", 0)) for s in surv if isinstance(s, dict)] or [0]) + 1
        imgs = list(range(1, 16)) + [17]
        while len(surv) < 32:
            sid = sid_next
            sid_next += 1
            base = dict(surv[(sid - 1) % max(1, len(surv))]) if surv else {}
            base.update({"sid": sid, "status": 0, "fid_work": 0, "fid_ibed": 0,
                         "cure_end_time": 0, "total_cure_time": 0, "is_sick": False,
                         "img_id": imgs[(sid - 1) % len(imgs)], "name_id": sid,
                         "birth": now - (22 + (sid % 15)) * 365 * 86400})
            if not base.get("fid_source"):
                base["fid_source"] = 308000101
            surv.append(base)
        # 10 random bot cities for attack testing
        bots = []
        names = ["Frosty", "BearClaw", "IcePick", "WolfPack", "SnowFox",
                 "Tundra", "Glacier", "Blizzard", "Polaris", "Yeti"]
        for i in range(10):
            bots.append({"uid": 200300010 + i, "aid": 30010 + i,
                         "abbr": "BOT%d" % (i + 1), "nick": names[i],
                         "lv": 60 + (i % 4) * 5,
                         "x": 498 + (i % 5) * 7, "y": 500 + (i // 5) * 17})
        st.data.setdefault("world", {})["bot_cities"] = bots
        live_state.opinion_ensure(st.data)
        op = st.data["opinion"]
        op["satisfaction"] = 100
        op["max_satisfaction"] = 100
        op["last_max_satisfaction"] = 100
        op["satisfaction_history"] = [100, 100, 100]
        if not op.get("opinion_list"):
            op["opinion_list"] = [
                {"id": 1, "type": 1, "sid": 1, "img_id": 1, "name_id": 1, "content_id": 1,
                 "is_anonymity": False, "choice_id": 0, "select_id": 0},
                {"id": 2, "type": 2, "sid": 2, "img_id": 1, "name_id": 1, "content_id": 2,
                 "is_anonymity": False, "choice_id": 0, "select_id": 0},
            ]
        st.save()
    print("gameplay-max: pets=%d lv150/break14, lords_equipment=%s, satisfaction=100, opinion letters=%d" % (
        len(pets), live_state.LORDS_EQUIP_MAX, len(op.get("opinion_list") or [])))


def avatar(st, fid: int) -> None:
    if fid <= 0 or not (1001 <= fid <= 1099):
        fid = live_state.DEFAULT_IMAGE
    with st.lock:
        st.data.setdefault("misc", {})["image"] = int(fid)
        st.save()
    print("avatar image ->", fid)


def capital_phase(st, phase: int, duration: int) -> None:
    now = int(time.time())
    with st.lock:
        cw = st.data.setdefault("capital_war", {})
        cw["state"] = phase
        cw["show_state"] = phase
        if duration:
            cw["endtime"] = now + duration
            cw["show_endtime"] = cw["endtime"]
            cw["term_end_ts"] = cw["endtime"]
        cw["is_winner"] = (phase == 4)
        if phase == 3:
            cw.setdefault("goal_points", 520000)
            # enemy alliance holds the castle at war start so the player can
            # attack & capture it (same rule as features_live.set_capital_war_phase)
            cw["occupant"] = dict(live_state.ENEMY_OCCUPANT)
            cw["occupied_at"] = now
            cw["war_log"] = []
        elif phase == 4:
            cw.pop("occupant", None)
        st.save()
    names = {0: "idle", 1: "warning", 2: "prepare", 3: "fight", 4: "protected", 5: "cross"}
    print("capital_war state=%s(%s) endtime=%s (%+ds from now) occupant=%s" % (
        phase, names.get(phase, "?"), cw.get("endtime"), duration,
        cw.get("occupant")))


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    st = _load()
    cmd = argv[0]
    if cmd == "furnace-max":
        furnace_max(st)
    elif cmd == "full-village":
        full_village(st, int(argv[1]) if len(argv) > 1 else 50_000_000)
    elif cmd == "gameplay-max":
        gameplay_max(st)
    elif cmd == "account-max":
        import account_max
        packs = not (len(argv) > 1 and argv[1] == "core")
        summary = account_max.apply_account_max(st, packs=packs)
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    elif cmd == "world-bots":
        import world_cities
        count = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else 56
        force = "force" in [str(x).lower() for x in argv[1:]]
        summary = world_cities.ensure_bot_cities(st, count=count, force=force)
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    elif cmd == "teleport-items":
        with st.lock:
            bag = st.data.setdefault("backpack", {})
            before = {k: int(bag.get(k) or 0) for k in ("610101", "610102", "610103", "610104")}
            for iid in ("610101", "610102", "610103", "610104"):
                bag[iid] = max(int(bag.get(iid) or 0), 1_000_000_000)
            st.save()
            st.audit("account_max_teleport_items", category="world",
                     before=before,
                     after={k: int(bag.get(k) or 0) for k in ("610101", "610102", "610103", "610104")},
                     detail={"items": [610101, 610102, 610103, 610104],
                             "reason": "world move/random/gohome/wormhole teleport items"})
        print("teleport items ->", {k: bag[k] for k in ("610101", "610102", "610103", "610104")})
    elif cmd == "capital-war-start":
        import capital_war
        dur = int(argv[1]) if len(argv) > 1 else 18000
        finish = int(argv[2]) if len(argv) > 2 else 120
        summary = capital_war.start_admin_war(st, duration=dur, capture_finish_sec=finish)
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    elif cmd == "alliance-one-tap":
        val = True if len(argv) < 2 else str(argv[1]).lower() in ("on", "1", "true", "enable")
        with st.lock:
            before = bool(st.data.get("alliance_autocreate_on_check"))
            st.data["alliance_autocreate_on_check"] = val
            st.save()
            st.audit("alliance_one_tap_setting", category="alliance",
                     before={"enabled": before}, after={"enabled": val},
                     detail={"note": "successful req_alliance_check_name creates the alliance when no alliance exists; workaround for disabled first-tap create button"})
        print("alliance_autocreate_on_check ->", val)
    elif cmd == "avatar" and len(argv) >= 2:
        avatar(st, int(argv[1]))
    elif cmd == "capital-war-fight":
        capital_phase(st, 3, int(argv[1]) if len(argv) > 1 else 18000)
    elif cmd == "capital-war-protected":
        capital_phase(st, 4, int(argv[1]) if len(argv) > 1 else 7 * 86400)
    elif cmd == "set-building" and len(argv) >= 3:
        bid, lv = int(argv[1]), int(argv[2])
        with st.lock:
            b = st.data.setdefault("buildings", {}).setdefault(
                str(bid), {"lv": 1, "status": 0, "qid": 0, "furniture": []})
            b["lv"] = lv
            b["status"] = 0
            b["qid"] = 0
            live_state.sync_furniture(st.data)
            st.save()
        print("building", bid, "-> lv", lv)
    elif cmd == "status":
        cw = st.data.get("capital_war", {})
        sold = st.data.get("soldiers", {}).get("idle", {})
        print("furnace 301 lv:", st.building_level(301))
        print("capital_war:", {k: cw.get(k) for k in ("state", "show_state", "endtime", "show_endtime", "is_winner", "president_uid", "occupant")})
        print("buildings:", len(st.data.get("buildings", {})), "levels:",
              {k: v.get("lv") for k, v in sorted(st.data.get("buildings", {}).items(), key=lambda kv: int(kv[0]))})
        print("soldiers idle:", sold)
        print("heroes:", len(st.data.get("heroes", {})),
              "sample:", {k: (v.get("lev"), v.get("star")) for k, v in list(st.data.get("heroes", {}).items())[:3]})
        print("misc:", st.data.get("misc"))
        print("power:", live_state.POWER)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
