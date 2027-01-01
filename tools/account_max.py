"""Offline account-maximization helper for Whiteout Survival state.

Applies real client-config maxima and drives the same server modules/ledgers
that normal gameplay uses.  Run only while mock_server is stopped (the running
server keeps GameState in memory and overwrites the file/database on requests).

Covered:
  * every building in build_levels.json -> max_lv, Furnace 80, furniture sync
  * every research tech -> max level (done + researched)
  * Firecrystal/Spar and Refine science -> every tech max level
  * all 74 heroes -> lv 80, star 30, skills lv 5, exclusive gear max, hero
    training 80; quality-5 max-strengthened/talented gear for all 3 troop arms
  * Chief Gear (lords equipment) and Chief Charms (lords gems) -> max config ids
  * VIP 12 + active window, resources/backpack, VIP daily gift
  * pets -> per-quality max level/break, max wash attrs, passive + active skills
  * experts -> max class/level/drawing, skills max, room, story reward grant
  * survivors 32, satisfaction 100, all unlock modules
  * paid passes/packs -> real purchase hooks/entitlements + real reward claims:
      FourteenSign (Epic-7), TwentyoneSign (Home & Beyond), Thanksgiving Sign,
      Thanksgiving BP, Frozen Soil, Lost Treasurebox, Infinite Box,
      Firecrystal Week, Spar Laboratory gifts, Fire Crystal Leak store,
      Polar Expedition teams/rewards, limited Shop goods.
  * T12 troops 50M per branch and computed player power.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import game_state
import live_state

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
MAX_RES = 999_999_999_999
MAX_BAG = 1_000_000_000
TROOPS_T12 = 50_000_000


class AdminSrv:
    """Minimal server shim used to call feature handlers while offline."""

    def __init__(self, state):
        self.state = state
        self.pushes = []

    def log(self, msg):
        return None

    def send_push(self, conn, name, data):
        self.pushes.append((name, data))


def _load_json(name: str) -> dict:
    return json.loads((TOOLS / name).read_text("utf-8"))


def _audit(st, action: str, **kw):
    st.audit(action, **kw)


def _cap(st, name: str, result, detail: dict | None = None):
    """Record a pack/pass entitlement or purchase in the audit log."""
    _audit(st, name, category="event",
           after={"code": int((result or {}).get("code", 0))},
           detail=detail or {})


def _max_core(st, now: int) -> dict:
    """Buildings, research, sciences, heroes/gear, lords gear, VIP, resources."""
    out: dict = {}
    data = st.data

    # ---- buildings -------------------------------------------------------
    build_cfg = _load_json("build_levels.json").get("buildings") or {}
    blds = data.setdefault("buildings", {})
    for bid_s, conf in build_cfg.items():
        mx = max(1, int(conf.get("max_lv") or 1))
        b = blds.setdefault(str(bid_s), {"lv": 1, "status": 0, "qid": 0, "furniture": []})
        b["lv"] = mx
        b["status"] = 0
        b["qid"] = 0
        if not isinstance(b.get("furniture"), list):
            b["furniture"] = []
    q = data.get("queues")
    if isinstance(q, dict):
        q["map"] = {}
    live_state.sync_furniture(data)
    out["buildings"] = len(blds)
    out["furnace_lv"] = int((blds.get("301") or {}).get("lv") or 0)

    # ---- research --------------------------------------------------------
    rcfg = _load_json("research_config.json")
    max_lv: dict[int, int] = {}
    for row in (rcfg.get("levels") or {}).values():
        if isinstance(row, dict):
            tid, lev = int(row.get("tid") or 0), int(row.get("level") or 0)
            if tid > 0:
                max_lv[tid] = max(max_lv.get(tid, 0), lev)
    data["research"] = {
        "researched": {str(t): lv for t, lv in sorted(max_lv.items())},
        "done": {str(k): 1 for k in (rcfg.get("levels") or {}).keys()},
        "active": {},
        "researching": {},
    }
    out["research_techs"] = len(max_lv)
    out["research_levels"] = len(rcfg.get("levels") or {})

    # ---- Firecrystal/Spar + Refine science ------------------------------
    scfg = _load_json("refine_science_config.json")
    for kind, key in (("spar", "spar_science"), ("refine", "refine_science")):
        sec = scfg.get(kind) or {}
        rows = sec.get("levels") or {}
        mlv: dict[int, int] = {}
        for row in rows.values():
            if isinstance(row, dict):
                tid, lev = int(row.get("tid") or 0), int(row.get("level") or 0)
                if tid > 0:
                    mlv[tid] = max(mlv.get(tid, 0), lev)
        data[key] = {
            "researched": {str(t): lv for t, lv in sorted(mlv.items())},
            "researching": {},
            "done": {str(k): 1 for k in rows.keys()},
        }
        out[key + "_techs"] = len(mlv)

    # ---- heroes, exclusive gear, hero gear -------------------------------
    hcfg = _load_json("hero_skill_config.json").get("heroes") or {}
    hsks = _load_json("hero_skills.json")
    bcfg = _load_json("battle_config.json").get("heroes") or {}
    adv = _load_json("hero_gear_advanced_config.json")
    max_elv = max((int(k) for k in (adv.get("exclusive_strength") or {})), default=0)
    gear_cfg = adv.get("equipment") or {}
    hero_ids = sorted(int(k) for k in bcfg.keys())
    heroes = data.setdefault("heroes", {})
    for hid in hero_ids:
        hc = hcfg.get(str(hid)) or {}
        sids = [int(s.get("id") or 0) for s in (hc.get("skills") or []) if isinstance(s, dict)]
        if not sids:
            sids = [int(x) for x in (hsks.get(str(hid)) or [])]
        existing = heroes.get(str(hid)) if isinstance(heroes.get(str(hid)), dict) else {}
        recruit_ts = int(existing.get("recruit_ts") or (now - 86400))
        hero = {
            "id": hid, "lev": 80, "star": 30,
            "skills": [{"id": int(sid), "lv": 5} for sid in sids if int(sid) > 0],
            "recruit_ts": recruit_ts, "hint": False,
            "elv": max_elv if str(hid) in (adv.get("exclusive") or {}) else 0,
            "training_lev": 80,
        }
        heroes[str(hid)] = hero
    out["heroes"] = len(heroes)

    # hero gear: 4 slots per hero, quality 5, matching hero leader_type arm.
    gear_map = data.setdefault("equipment", {}).setdefault("hero_gear", {})
    by_slot = {}
    for uid_s, g in gear_map.items():
        if isinstance(g, dict) and int(g.get("hid") or 0) > 0:
            key = (int(g.get("hid")), int(g.get("sid") or 0))
            by_slot.setdefault(key, []).append(uid_s)
    next_uid = int(data["equipment"].get("next_uid") or 9001)
    max_slv = max((int(k) for k in (_load_json("hero_gear_config.json").get("levels") or {})), default=200)
    max_rlv = max((int(k.split("-")[0]) for k in (adv.get("talent") or {})), default=20)
    worn = 0
    for hid in hero_ids:
        lt = int((bcfg.get(str(hid)) or {}).get("leader_type") or 1)
        for part in (1, 2, 3, 4):
            eid = next((int(ek) for ek, ev in gear_cfg.items()
                        if int(ev.get("arm_type") or 0) == lt
                        and int(ev.get("part") or 0) == part
                        and int(ev.get("quality") or 0) == 5), 0)
            if eid <= 0:
                continue
            cand = by_slot.get((hid, part)) or []
            uid_s = cand[0] if cand else None
            if uid_s is None:
                while str(next_uid) in gear_map:
                    next_uid += 1
                uid_s = str(next_uid)
                next_uid += 1
                gear_map[uid_s] = {"uid": int(uid_s)}
            g = gear_map[uid_s]
            g.update({
                "uid": int(uid_s), "eid": eid, "sid": part, "hid": hid,
                "lv": int((gear_map[uid_s] or {}).get("lv") or 0),
                "slv": max_slv, "exp": 0, "rlv": max_rlv, "rstage": 0,
                "chg": False, "slv_ts": 0, "rlv_ts": 0,
            })
            worn += 1
            for extra_uid in cand[1:]:
                gear_map[extra_uid]["hid"] = 0
    data["equipment"]["next_uid"] = max(next_uid, int(data["equipment"].get("next_uid") or 9001))
    # max gear bag (quality 5 and material pieces) for completeness
    common = data["equipment"].setdefault("common_gear", {})
    for eid_s, ev in gear_cfg.items():
        if int(ev.get("quality") or 0) == 5:
            common[eid_s] = max(int(common.get(eid_s) or 0), 99)
    out["hero_gear_worn"] = worn

    # ---- Chief Gear (lords equipment) + Chief Charms (gems) --------------
    lcfg = _load_json("lords_equipment_config.json")
    lords = data["equipment"].setdefault("lords", {})
    lords_gems = data["equipment"].setdefault("lords_gems", {})
    for pid_s in (lcfg.get("parts") or {}).keys():
        pid = int(pid_s)
        rows = [v for v in (lcfg.get("equip") or {}).values()
                if isinstance(v, dict) and int(v.get("part") or 0) == pid]
        if rows:
            best_key = max(((int(k), v) for k, v in (lcfg.get("equip") or {}).items()
                            if isinstance(v, dict) and int(v.get("part") or 0) == pid),
                           key=lambda kv: (int(kv[1].get("strength_level") or 0),
                                           int(kv[1].get("level_stage") or 0),
                                           int(kv[1].get("quality") or 0),
                                           kv[0]))[0]
            lords[str(pid)] = {"e_pid": pid, "equip_id": best_key}
        gtype = int(((lcfg.get("parts") or {}).get(pid_s) or {}).get("gem_type") or 0)
        grows = [v for v in (lcfg.get("gem") or {}).values()
                 if isinstance(v, dict) and int(v.get("gem_type") or 0) == gtype]
        if grows:
            bestg = max(grows, key=lambda r: (int(r.get("strength_level") or 0),
                                              int(r.get("level_stage") or 0), int(r.get("quality") or 0)))
            bestg_key = next(int(k) for k, v in (lcfg.get("gem") or {}).items() if v is bestg)
            for gpid in (1, 2, 3):
                lords_gems["%d:%d" % (pid, gpid)] = {
                    "e_pid": pid, "g_pid": gpid, "gem_id": bestg_key}
    data["equipment"]["lords_show"] = True

    # ---- pets ------------------------------------------------------------
    import pets as P
    pcfg = P.config()
    pets = data.setdefault("pets", {})
    active_pet_skills = []
    for pid_s, pc in (pcfg.get("pets") or {}).items():
        pid = int(pid_s)
        q = int(pc.get("quality") or 1)
        mx = P.max_level(q)
        mb = max((int(k) for k in ((pcfg.get("awakening") or {}).get(str(q)) or {})), default=0)
        tier = P.wash_tier(int(pc.get("wash_group_id") or 0), mx)
        cap = int((tier or {}).get("attr_upper_num") or 0)
        attrs = [{"id": int(a), "value": cap} for a in (pc.get("wash_attrs") or [])]
        pets[pid_s] = {
            "id": pid, "lv": mx, "break_lv": mb, "attr": attrs, "wash_attr": [],
            "is_unlock": True,
            "pet_domestication_info": {"type": int((pc.get("domestication_stage") or [1])[0]),
                                       "last_time": now, "count": 5, "value": 100,
                                       "total_count": 5},
        }
        tid = int(pc.get("skill_talent_id") or 0)
        sc = P.skill_cfg(tid, mb) or {}
        if tid > 0 and int(sc.get("skill_type") or 0) != 3:
            active_pet_skills.append(tid)
    misc = data.setdefault("misc", {})
    misc["pet_show"] = max((int(k) for k in pets), default=0)
    P.ensure_state(st, now)
    P.claim_initial(st)
    if active_pet_skills:
        P.use_skill(st, active_pet_skills, now)
    out["pets"] = len(pets)
    out["pet_active_skills"] = len(active_pet_skills)

    # ---- experts ---------------------------------------------------------
    import experts as E
    ecfg = E.config()
    eroot = data.setdefault("experts", {})
    eroot.setdefault("system", {"server_day": 155, "debut_shown": {}})
    for eid_s, ec in (ecfg.get("experts") or {}).items():
        eid = int(eid_s)
        max_class = E._max_class(eid)
        fav = E._class_full_favour(eid, max_class)
        rec = eroot.get(str(eid))
        if not isinstance(rec, dict):
            rec = E._new_expert(eid)
            eroot[str(eid)] = rec
        rec["favour"] = max(fav, int(rec.get("favour") or 0))
        rec["break_lv"] = max_class
        rec["level"] = E._calc_level(eid, rec["favour"], max_class)
        rec["unlock_ts"] = int(rec.get("unlock_ts") or (now - 86400))
        rec["drawing_lv"] = E._int((ecfg.get("drawing_max_level") or {}).get(str(ec.get("drawing_type") or 1)))
        skills = {}
        for sid in E._all_skills(eid):
            sc = E._skill_cfg(sid) or {}
            if int(sc.get("type") or 0) == 1:
                lv = max_class
            else:
                lv = int(sc.get("max_level") or 0)
            skills[str(sid)] = {"id": sid, "lv": lv, "exp": 0, "end_ts": 0,
                                "learn_time": 0, "effects": []}
        rec["skills"] = skills
        before_unlocked = bool(rec.get("room_unlocked"))
        rec["room_unlocked"] = False
        rec["story_rewarded"] = bool(rec.get("story_rewarded"))
        if not rec["story_rewarded"]:
            res = E.claim_story(st, eid, now)
            if int(res.get("code", 0)) != 0:
                rec["story_rewarded"] = True
        if not before_unlocked:
            E.unlock_room(st, eid, now)
        else:
            rec["room_unlocked"] = True
    out["experts"] = len(ecfg.get("experts") or {})

    # ---- VIP -------------------------------------------------------------
    import vip as V
    vcfg = V.config()
    max_vip = int(vcfg.get("max_level") or 12)
    vrow = (vcfg.get("levels") or {}).get(str(max_vip)) or {}
    v = data.setdefault("vip", {})
    v["vip_lv"] = max_vip
    v["vip_exp"] = max(int(vrow.get("vip_exp") or 0), int(v.get("vip_exp") or 0))
    v["vip_active_endtime"] = now + 10 * 365 * 86400
    v["vip_init_time"] = int(v.get("vip_init_time") or now)
    v["vip_upgrade_time"] = now
    V.ensure_state(st, now)
    gift_res = V.claim_daily_gift(st, max_vip, now)
    out["vip_lv"] = max_vip
    out["vip_daily_gift_code"] = int(gift_res.get("code", 0))

    # ---- survivors / satisfaction / unlock modules ----------------------
    surv = data.setdefault("survivors", [])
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
    live_state.opinion_ensure(data)
    op = data["opinion"]
    op["satisfaction"] = 100
    op["max_satisfaction"] = 100
    op["last_max_satisfaction"] = 100
    op["satisfaction_history"] = [100, 100, 100]
    try:
        ucfg = _load_json("unlock_config.json").get("modules") or {}
        data["unlocked_modules"] = sorted({int(k) for k in ucfg.keys()} |
                                          {int(x) for x in data.get("unlocked_modules") or []})
    except Exception:
        pass

    # ---- resources + backpack -------------------------------------------
    res = data.setdefault("resources", {})
    core_rids = {str(x) for x in list(range(101, 108)) + [109, 110, 111, 112, 113, 116, 117, 119,
                                                           121, 122, 214, 278, 813, 814, 960]}
    rids = set(str(k) for k in res.keys()) | core_rids
    rids.discard("714")  # Frozen Soil pass points: claimed through its own module
    rids.discard("277")  # Firecrystal week integral: state-owned, not a free pool
    for rid in sorted(rids):
        old = int(res.get(rid) or 0)
        if old < MAX_RES:
            st.add_res(rid, MAX_RES - old)
        st.note_resource_reason(rid, "account_max")
    out["resources"] = len(res)

    bag = data.setdefault("backpack", {})
    item_ids = {int(k) for k in bag.keys() if str(k).isdigit()}
    item_ids.update(range(500000, 500074))              # hero shards
    item_ids.update({500200, 500201, 500202, 500210, 500211, 500212,
                     500220, 500230, 500231, 500240, 500250})
    item_ids.update({600043, 600044, 600045, 600046, 600047})
    item_ids.update({720001, 700020,
                     610101, 610102, 610103, 610104,
                     610601, 620001, 620115, 620116, 620192, 620191,
                     620288, 620300, 630051, 630300, 700024, 700025,
                     700032, 700101, 610002})
    # expert upgrade / drawing items and exclusive cost ids
    for ec in (ecfg.get("experts") or {}).values():
        for k in ("state_up_item", "exchange_cost"):
            if int(ec.get(k) or 0) > 0:
                item_ids.add(int(ec[k]))
    for ex in (adv.get("exclusive") or {}).values():
        if int(ex.get("cost_id") or 0) > 0:
            item_ids.add(int(ex["cost_id"]))
    # speedups + pet marks + q5 common gear
    try:
        import refine_science as RS
        for iid in (RS._speedup_items() or {}):
            item_ids.add(int(iid))
    except Exception:
        pass
    item_ids.update(int(k) for k in common.keys() if str(k).isdigit())
    # shop currencies (bag currencies only)
    try:
        cat = _load_json("shop_catalog.json")
        for grp in ("stores", "fixed"):
            for rows in (cat.get(grp) or {}).values():
                for row in rows or []:
                    cur = int(row.get("currency") or 0)
                    if cur > 0:
                        item_ids.add(cur)
    except Exception:
        pass
    for iid in sorted(item_ids):
        have = int(bag.get(str(iid)) or 0)
        if have < MAX_BAG:
            st.add_item(iid, MAX_BAG - have)
    # remove resource-like ids accidentally stored in bag
    for rid in core_rids:
        bag.pop(rid, None)
    for rid in ("714", "277"):
        bag.pop(rid, None)
    out["backpack_items"] = len(bag)

    # ---- troops + power marker ------------------------------------------
    sold = data.setdefault("soldiers", {})
    sold["idle"] = {"11200": TROOPS_T12, "21200": TROOPS_T12, "31200": TROOPS_T12}
    sold["wounded"] = {}
    sold["training"] = {}
    sold["heal"] = {}
    misc.pop("power", None)  # live_state.compute_power derives the real total
    _audit(st, "account_max_core", category="admin",
           before={"furnace_lv": 15, "resources": 13},
           after={"furnace_lv": out["furnace_lv"], "buildings": out["buildings"],
                  "heroes": out["heroes"], "hero_gear_worn": worn,
                  "pets": out["pets"], "experts": out["experts"],
                  "vip_lv": max_vip, "troops_t12_each": TROOPS_T12},
           detail={"source": "client configs + real state schema",
                   "fixes": ["furnace 80", "all buildings max_lv", "all research/refine/spar max",
                             "74 heroes lv80/star30/skill5/exclusive", "q5 max gear 4 slots/hero",
                             "lords equipment+gems max", "pets max per quality", "experts max",
                             "vip12 active 10y", "resources/backpack max", "T12 troops"]})
    st.save()
    return out


# ---------------------------------------------------------------------------
# paid passes / packs
# ---------------------------------------------------------------------------

def _max_sign_passes(st, now: int, srv) -> dict:
    out = {}
    import fourteen_sign as F
    import twentyone_sign as T
    import features

    for mod, name, day_count, pay_fn in (
            (F, "fourteen_sign", 7, F.apply_purchase),
            (T, "twentyone_sign", 21, T.apply_purchase)):
        pushes = []
        sch = mod.schedule(st.data, now)
        if not sch.get("active"):
            out[name] = {"skipped": "not_active"}
            continue
        with st.lock:
            cur, _changed = mod._maintain_locked(st, sch, now, pushes)
            if not isinstance(cur, dict):
                out[name] = {"skipped": "no_state"}
                continue
            dc = max(1, int(((mod.config().get("config") or {}).get("day_count")) or day_count))
            res_pay = None
            if not cur.get("has_pay"):
                res_pay = pay_fn(st, now, pushes)
                _cap(st, name + "_purchase", res_pay, {
                    "activity_id": mod.ACT_ID, "payment_flow": "offline_admin_entitlement",
                    "server_index": cur.get("server_index"), "has_pay": True})
            old_sd = int(cur.get("sign_days") or 0)
            if old_sd < dc:
                cur["sign_days"] = dc
                cur["last_sign_ts"] = int(now)
                _audit(st, name + "_fill_sign_days", category="event",
                       before={"sign_days": old_sd}, after={"sign_days": dc},
                       detail={"activity_id": mod.ACT_ID, "days": dc,
                               "source": "offline_admin_entitlement"})
            claimed_days = []
            codes = []
            for day in range(1, dc + 1):
                resp, mut = mod._get_reward(st, cur, now, {"day": day}, pushes, sch)
                codes.append(int(resp.get("code", 0)))
                if mut:
                    claimed_days.append(day)
            cur["updated_ts"] = int(now)
            st.save()
            out[name] = {"purchased": bool(cur.get("has_pay")),
                         "pay_code": None if res_pay is None else int(res_pay.get("code", 0)),
                         "sign_days": int(cur.get("sign_days") or 0),
                         "claimed_days": len(claimed_days),
                         "free_count": len(cur.get("free_award_record") or []),
                         "paid_count": len(cur.get("buy_award_record") or [])}
    return out


def _max_thanksgiving_sign(st, now: int, srv) -> dict:
    import thanksgiving_sign as TS
    sch = TS.schedule(st.data, now)
    if not sch.get("active"):
        return {"skipped": "not_active"}
    with st.lock:
        cur, _ch, _events = TS._ensure_locked(st, sch, now)
        aid = int(cur.get("id") or sch.get("id"))
        if not cur.get("has_pay"):
            cur["has_pay"] = True
            cur["updated_ts"] = int(now)
            _audit(st, "thanksgiving_sign_purchase", category="event",
                   before={"has_pay": False}, after={"has_pay": True},
                   detail={"activity_id": aid, "server_index": cur.get("server_index"),
                           "payment_flow": "offline_admin_entitlement", "track": "paid"})
        max_days = max(1, int(((TS.config().get("schedule") or {}).get("active_days")) or 7))
        if int(cur.get("sign_days") or 0) < max_days:
            old = int(cur.get("sign_days") or 0)
            cur["sign_days"] = max_days
            cur["last_sign_ts"] = int(sch["start_ts"]) + (max_days - 1) * 86400
            cur["day_key"] = TS._utc_day(now)
            _audit(st, "thanksgiving_sign_fill_sign_days", category="event",
                   before={"sign_days": old}, after={"sign_days": max_days},
                   detail={"activity_id": aid, "days": max_days})
        st.save()
    resp = TS.h_get_all(srv, None, {"id": aid})
    return {"purchased": True, "code": int(resp.get("code", 0)),
            "sign_days": max_days,
            "free_count": len(cur.get("free_award_record") or []),
            "paid_count": len(cur.get("buy_award_record") or [])}


def _max_thanksgiving_bp(st, now: int, srv) -> dict:
    import thanksgiving_bp as TB
    sch = TB.schedule(st.data, now)
    if not sch.get("active"):
        return {"skipped": "not_active"}
    pushes = []
    with st.lock:
        cur, _changed = TB._maintain_locked(st, sch, now, pushes)
        if not isinstance(cur, dict):
            return {"skipped": "no_state"}
        priv = cur.setdefault("privilege", {})
        bought = []
        for t in ("2", "3"):
            if not priv.get(t):
                priv[t] = True
                bought.append(int(t))
        if bought:
            _audit(st, "thanksgiving_bp_purchase", category="event",
                   before={"privilege": {k: False for k in ("2", "3") if int(k) in bought}},
                   after={"privilege": {"2": bool(priv.get("2")), "3": bool(priv.get("3"))}},
                   detail={"activity_id": TB.ACT_ID, "tracks": bought,
                           "payment_flow": "offline_admin_entitlement"})
        rows = TB._rows_for(cur.get("reward_group"))
        mx = max((int(r.get("integral_num") or 0) for r in rows), default=0)
        old = int(cur.get("integral") or 0)
        if mx > old:
            cur["integral"] = mx
            _audit(st, "thanksgiving_bp_fill_integral", category="event",
                   before={"integral": old}, after={"integral": mx},
                   detail={"activity_id": TB.ACT_ID, "reward_group": cur.get("reward_group")})
        uid_self = int(st.data.get("uid") or 0) or int(game_state.GameState.DEFAULT_UID)
        cur.setdefault("contributions", {})[str(uid_self)] = {
            "integral": int(cur.get("integral") or 0), "time": int(now)}
        cur["updated_ts"] = int(now)
        st.save()
    resp = TB.features.HANDLERS["req_thanksgiving_bp_get_all_reward"](srv, None, {"id": TB.ACT_ID})
    return {"purchased": True, "code": int(resp.get("code", 0)),
            "integral": int(cur.get("integral") or 0),
            "received": {k: len(v) for k, v in (cur.get("received") or {}).items()}}


def _max_frozen_soil(st, now: int, srv) -> dict:
    import frozen_soil as FS
    if not FS.active_now(st.data, now):
        return {"skipped": "not_active"}
    with st.lock:
        s, _synced, _events = FS._sync_locked(st, now)
        if not s.get("buy"):
            s["buy"] = True
            s["updated_ts"] = int(now)
            _audit(st, "frozen_soil_purchase", category="event",
                   before={"buy": False}, after={"buy": True},
                   detail={"activity_id": FS.ACTIVITY_ID,
                           "payment_flow": "offline_admin_entitlement",
                           "note": "frozen_soil_buy flag documented in module (payment 190499 not in protocol)"})
        st.save()
    # claim every task at 2x (buy track) through the real handler
    tg = FS._task_group()
    task_claimed = 0
    for tid in tg.get("task_list") or []:
        task = FS._task_by_id(int(tid)) or {}
        num = max(1, int(task.get("num") or 1))
        with st.lock:
            s = FS._state(st.data)
            s.setdefault("quests", {})[str(int(tid))] = num
        resp = FS.h_task_reward(srv, None, {"id": FS.ACTIVITY_ID, "task_id": int(tid)})
        if int(resp.get("code", -1)) == 0:
            task_claimed += 1
    # make sure the pass point pool reaches the highest normal reward stage
    max_stage = max((int(r.get("integral") or 0) for r in FS._reward_rows()), default=0)
    with st.lock:
        score = int(st.res(FS.POINT_RES))
        if score < max_stage:
            st.add_res(FS.POINT_RES, max_stage - score)
            st.note_resource_reason(FS.POINT_RES, "account_max_frozen_soil_points")
            st.save()
    resp = FS.h_all_reward(srv, None, {"id": FS.ACTIVITY_ID})
    with st.lock:
        s = FS._state(st.data) or {}
        return {"purchased": bool(s.get("buy")), "tasks_claimed": task_claimed,
                "code": int(resp.get("code", 0)), "score": int(st.res(FS.POINT_RES)),
                "free_received": len(s.get("free_received") or {}),
                "paid_received": len(s.get("paid_received") or {}),
                "extra_reward_count": int(s.get("extra_reward_count") or 0)}


def _max_lost_treasurebox(st, now: int, srv) -> dict:
    import lost_treasurebox as LT
    cyc = LT.cycle_for(st.data, now)
    if not cyc["open"]:
        return {"skipped": "not_active"}
    activity_id = int(cyc["activity_id"])
    group = int(cyc["group"])
    gift_ids = [int(x) for x in LT._gift_unlock(group)]
    bought = []
    skipped = []
    for idx, gid in enumerate(gift_ids):
        # gifts unlock one per day; purchase each at its real unlock timestamp
        ts = int(cyc["start_ts"]) + idx * 86400
        ts = max(int(now), ts) if idx == 0 else ts
        res = LT.apply_purchase(st, gid, activity_id, None, ts)
        if int(res.get("code", -1)) == 0:
            bought.append({"gift_id": gid, "payment_id": res.get("payment_id"),
                           "price": res.get("price"), "ts": ts})
            # pushes intentionally not emitted offline
        else:
            skipped.append({"gift_id": gid, "code": res.get("code"), "reason": res.get("reason")})
    # select the grand reward with the largest item count, then claim via handler
    with st.lock:
        s = LT._ensure_state_locked(st, now, cyc)[0]
        gp = LT._grand(int(s.get("group_id") or group)) or {}
        ids = [int(x) for x in (gp.get("reward_item_ids") or [])]
        best_item = int(s.get("select_grand_reward_id") or 0)
        if 500220 in ids:
            best_item = 500220  # mythic hero shard bundle (default selection)
        elif ids and best_item not in ids:
            best_item = ids[0]
        if int(s.get("updated_ts") or 0) > int(now):
            s["updated_ts"] = int(now)
        st.save()
    grand = LT.h_get_grand_reward(srv, None, {"id": activity_id, "item_id": best_item})
    with st.lock:
        s = st.data.get(LT.STATE_KEY) or {}
        return {"purchased": len(bought), "skipped": skipped,
                "grand_item": best_item, "grand_code": int(grand.get("code", 0)),
                "receive_grand_reward": int(s.get("receive_grand_reward") or 0)}


def _max_infinite_box(st, now: int, srv) -> dict:
    import infinite_box as IB
    cyc = IB.cycle_for(st.data, now)
    if not cyc["open"]:
        return {"skipped": "not_active"}
    arr = IB.groups_for(st.data, now) or []
    if not arr:
        return {"skipped": "no_group"}
    paid = free = errors = 0
    with st.lock:
        s, _cyc, _ = IB._ensure_state_locked(st, now)
    guard = 0
    while s is not None and guard < 64:
        guard += 1
        rg = int(s.get("reward_group") or 0)
        order = int(s.get("cur_order") or 1)
        row = IB._gift_row(rg, order)
        if not row:
            break
        if row.get("free"):
            resp = IB.h_get_reward(srv, None, {"id": IB.ACTIVITY_ID})
            if int(resp.get("code", -1)) == 0:
                free += 1
            else:
                errors += 1
                break
        else:
            ridx = int(row.get("recharge_idx") or 0)
            res = IB.apply_paid_order(st, ridx, IB.ACTIVITY_ID, now)
            if int(res.get("code", -1)) == 0:
                paid += 1
            else:
                errors += 1
                break
        with st.lock:
            s = IB._ensure_state_locked(st, now)[0]
    with st.lock:
        s = st.data.get(IB.STATE_KEY) or {}
        return {"reward_group": int(s.get("reward_group") or 0),
                "paid_orders": paid, "free_orders": free, "errors": errors,
                "buy_gift_mark": len([v for v in (s.get("buy_gift_mark") or {}).values() if v]),
                "cur_order": int(s.get("cur_order") or 1)}


def _max_firecrystal_week(st, now: int, srv) -> dict:
    import firecrystal_week as FW
    if not FW.unlocked(st.data):
        return {"skipped": "locked"}
    with st.lock:
        s, _reset = FW._ensure_locked(st, now)
        if not s.get("is_pay"):
            s["is_pay"] = True
            _audit(st, "firecrystal_week_purchase", category="firecrystal_week",
                   before={"is_pay": False}, after={"is_pay": True},
                   detail={"week_start": FW.week_start(now),
                           "payment_flow": "offline_admin_entitlement",
                           "note": "firecrystal_week paid_gift_handled=false; is_pay unlocks real paid track"})
        group = FW.current_group(st.data, now)
        gid = int(group.get("group_id") or 1)
        tasks = FW.active_tasks(gid)
        today = now // 86400
        if today not in [int(x) for x in s.get("login_days") or []]:
            s.setdefault("login_days", []).append(today)
        for t in tasks:
            s.setdefault("progress", {})[str(int(t["id"]))] = max(
                int((s.get("progress") or {}).get(str(int(t["id"]))) or 0), int(t.get("num") or 1))
        s["updated_ts"] = int(now)
        st.save()
    qids = [int(t["id"]) for t in tasks]
    qresp = FW.h_req_get_firecrystal_quest_award(srv, None, {"quest_ids": qids})
    chest_ids = []
    for _ in range(6):
        cresp = FW.h_req_get_firecrystal_chest_award(srv, None, {})
        ids = [int(x) for x in (cresp.get("rewarded_chest_ids") or [])]
        if not ids:
            break
        chest_ids.extend(ids)
    with st.lock:
        s = st.data.get("firecrystal_week") or {}
        return {"is_pay": bool(s.get("is_pay")), "group": gid,
                "quest_code": int(qresp.get("code", 0)),
                "quests_claimed": len(s.get("finishs") or {}),
                "integral": int(s.get("integral") or 0),
                "chests": chest_ids}


def _max_spar_laboratory(st, now: int, srv) -> dict:
    import spar_laboratory as SL
    import experts as E
    cur = SL.current_activity(st.data, now)
    if not cur:
        return {"skipped": "not_active"}
    acfg = SL.activity_cfg(cur["id"])
    gifts = acfg.get("gifts") or {}
    # 1) diamond-purchasable gift through the real handler
    diamond_bought = []
    with st.lock:
        s = SL.ensure_phase(st.data, cur)
    for gid_s, gcfg in gifts.items():
        gid = int(gid_s)
        limit = int(gcfg.get("limit") or 0)
        have = int((s.get("gifts") or {}).get(str(gid)) or 0)
        cnt = max(0, limit - have) if limit > 0 else 0
        if cnt <= 0:
            continue
        if int(gcfg.get("pay_type") or 0) == 1:
            resp = SL.h_spar_laboratory_buy_gift_by_diamond(
                srv, None, {"gift_id": gid, "count": cnt})
            if int(resp.get("code", -1)) == 0:
                diamond_bought.append(gid)
        elif int(gcfg.get("pay_type") or 0) == 2:
            # real-money gift: no payment provider, fulfill configured gift via
            # admin entitlement + real reward grant/ledger + audit.
            with st.lock:
                s = SL.ensure_phase(st.data, cur)
                have = int((s.get("gifts") or {}).get(str(gid)) or 0)
                cnt = max(0, limit - have)
                if cnt <= 0:
                    continue
                g0 = int((gcfg.get("reward") or [[0, 0]])[0][1] or 0)
                pairs = [[int(iid), int(amt) * cnt] for iid, amt in (gcfg.get("reward") or [])]
                out, res_add, bag_add = E._grant_pairs(st, pairs, "spar_laboratory_gift")
                s.setdefault("gifts", {})[str(gid)] = have + cnt
                st.save()
                _audit(st, "spar_laboratory_gift_purchase", category="laboratory",
                       before={"id": gid, "count": have},
                       after={"id": gid, "count": have + cnt},
                       detail={"activity_id": cur["id"], "pay_type": 2,
                               "pay_id": gcfg.get("pay_id"), "count": cnt,
                               "rewards": out, "payment_flow": "offline_admin_entitlement"})
    # 2) quests: fill task progress to the per-phase task_limit and claim real rewards
    quests_claimed = 0
    for qid_s, qcfg in (acfg.get("quests") or {}).items():
        with st.lock:
            s = SL.ensure_phase(st.data, cur)
            limit = max(1, int(qcfg.get("task_limit") or 1))
            q = s.setdefault("quests", {}).setdefault(str(int(qid_s)), {"count": 0, "receive_count": 0, "acc": 0})
            if int(q.get("count") or 0) < limit:
                q["count"] = limit
                st.save()
        resp = SL.h_spar_laboratory_get_quest_reward(srv, None, {"quest_id": int(qid_s)})
        if int(resp.get("code", -1)) == 0:
            quests_claimed += 1
    # 3) exchanges: buy every exchange row up to its limit with real handler
    exchanged = []
    for eid_s, ecfg in (acfg.get("exchanges") or {}).items():
        eid = int(eid_s)
        limit = int(ecfg.get("limit") or 0)
        with st.lock:
            s = SL.ensure_phase(st.data, cur)
            have = int((s.get("exchanges") or {}).get(str(eid)) or 0)
            cnt = max(0, limit - have) if limit > 0 else 0
            # ensure consumed currencies are available in inventory
            for tid in (ecfg.get("consume") or {}).keys():
                tid_i = int(tid)
                if str(tid_i) in (st.data.get("resources") or {}):
                    need = int((ecfg.get("consume") or {}).get(tid) or 0) * max(1, cnt)
                    if st.res(tid_i) < need:
                        st.add_res(tid_i, need - st.res(tid_i) + 1000000)
                else:
                    need = int((ecfg.get("consume") or {}).get(tid) or 0) * max(1, cnt)
                    if st.item_count(tid_i) < need:
                        st.add_item(tid_i, need - st.item_count(tid_i) + 1000000)
            st.save()
        if cnt > 0:
            resp = SL.h_spar_laboratory_exchange(srv, None, {"id": eid, "count": cnt})
            exchanged.append({"id": eid, "count": cnt, "code": int(resp.get("code", 0))})
    with st.lock:
        s = st.data.get("spar_laboratory") or {}
        return {"activity_id": cur["id"], "diamond_bought": diamond_bought,
                "quests_claimed": quests_claimed, "exchanged": exchanged,
                "gift_marks": s.get("gifts"), "exchanges": s.get("exchanges")}


def _max_fire_crystal_leak(st, now: int, srv) -> dict:
    import fire_crystal_leak as FL
    cyc = FL.current_cycle(st.data, now)
    if not cyc or int(cyc.get("stage_idx") or 0) not in (2, 3):
        return {"skipped": "not_active"}
    tid, table = FL.store_table(st.data, start=cyc["start"])
    if not table:
        return {"skipped": "no_table"}
    with st.lock:
        s = FL.ensure_cycle(st.data, cyc)
        for scfg in table.values():
            cur_item = int(scfg.get("currency") or 610601)
            # ensure currency is available
            with_cur = int(s.get("buy_info", {}).get(str(scfg.get("index"))) or 0)
            need = int(scfg.get("price") or 0) * max(1, int(scfg.get("limit") or 0) - with_cur)
            if cur_item in (st.data.get("resources") or {}):
                if st.res(cur_item) < need:
                    st.add_res(cur_item, need - st.res(cur_item) + 1000000)
            else:
                if st.item_count(cur_item) < need:
                    st.add_item(cur_item, need - st.item_count(cur_item) + 1000000)
        st.save()
    bought = []
    for idx_s, scfg in table.items():
        with st.lock:
            s = FL.ensure_cycle(st.data, cyc)
            have = int((s.get("buy_info") or {}).get(str(int(idx_s))) or 0)
            cnt = max(0, int(scfg.get("limit") or 0) - have)
        if cnt <= 0:
            continue
        resp = FL.h_req_spar_leak_buy(srv, None, {"activity_id": FL.config()["rules"]["activity_id"],
                                                   "index": int(idx_s), "count": cnt})
        bought.append({"index": int(idx_s), "count": cnt, "code": int(resp.get("code", 0))})
    with st.lock:
        s = FL.ensure_cycle(st.data, cyc)
        return {"table_id": int(tid), "bought": bought,
                "buy_info": dict(s.get("buy_info") or {})}


def _max_polar_expedition(st, now: int, srv) -> dict:
    import polar_expedition as PE
    import features
    cyc = PE.activity_cycle(st.data, now)
    if not cyc or int(cyc.get("stage") or 0) != 2:
        return {"skipped": "not_active"}
    # unlock team 2/3 through the real protocol (diamond costs), team 4 is the
    # cash queue pack: admin entitlement + real state/audit.
    unlock_codes = {}
    for team_id in (2, 3):
        resp = PE.h_unlock(srv, None, {"id": PE.config()["activity"]["id"], "team_id": team_id})
        unlock_codes[str(team_id)] = int(resp.get("code", 0))
    team4_added = False
    with st.lock:
        s, _ = PE._ensure_locked(st, cyc)
        if "4" not in (s.get("teams") or {}):
            s["teams"]["4"] = {"id": 4, "state": 0, "end_ts": 0, "item_map": {}}
            team4_added = True
        st.save()
        if team4_added:
            _audit(st, "polar_expedition_team4_purchase", category="polar",
                   before={"teams": [1, 2, 3]}, after={"team_id": 4},
                   detail={"activity_id": PE.config()["activity"]["id"],
                           "gift_group_id": 3001951,
                           "payment_flow": "offline_admin_entitlement",
                           "note": "team 4 is the real-money queue_gift pack (no client purchase protocol)"})
    # Run enough real 8h expeditions (speedups with Pocket Watch) to reach the
    # highest times-reward milestone (900). 4 teams -> 225 cycles.
    target_num = max((int(k) for k in ((PE.config().get("times_rewards") or {}).get(str(s.get("group") or 1)) or {})), default=900)
    cycles = (target_num + 3) // 4
    ok_cycles = 0
    for _ in range(cycles):
        r1 = PE.h_start_all(srv, None, {"id": PE.config()["activity"]["id"], "auto": True})
        if int(r1.get("code", -1)) != 0:
            break
        r2 = PE.h_speed_up_all(srv, None, {"id": PE.config()["activity"]["id"], "auto": True})
        if int(r2.get("code", -1)) != 0:
            break
        r3 = PE.h_get_all_chest(srv, None, {"id": PE.config()["activity"]["id"], "auto": True})
        if int(r3.get("code", -1)) != 0:
            break
        ok_cycles += 1
    claimed_times = []
    for key in sorted(((PE.config().get("times_rewards") or {}).get(str(s.get("group") or 1)) or {}).keys(), key=lambda x: int(x)):
        resp = PE.h_get_times_reward(srv, None, {"id": PE.config()["activity"]["id"], "times": int(key)})
        if int(resp.get("code", -1)) == 0:
            claimed_times.append(int(key))
    # open every Radiance chest received via the real chest-open flow
    opened = []
    for chest_id in (700016, 700017, 700018, 700019):
        with st.lock:
            have = st.item_count(chest_id)
        if have > 0:
            resp = PE.open_chest(srv, None, {"id": chest_id, "count": have})
            opened.append({"id": chest_id, "count": have, "result": len(resp.get("result") or [])})
    with st.lock:
        s2 = PE._peek(st.data, cyc) or {}
        return {"teams": sorted(int(k) for k in (s2.get("teams") or {})),
                "unlock_codes": unlock_codes, "team4_added": team4_added,
                "cycles": ok_cycles, "num": int(s2.get("num") or 0),
                "times_claimed": len(claimed_times), "chests_opened": opened}


def _max_shop_limited(st, now: int, srv) -> dict:
    import features_live as FL
    cat = FL._shop_catalog()
    srv_sh = AdminSrv(st)
    bought = 0
    skipped = 0
    stores = 0
    for grp in ("fixed", "stores"):
        for sid_s, rows in (cat.get(grp) or {}).items():
            sid = int(sid_s)
            if FL._shop_natural_locked(st, sid, now) or FL._store_base_locked(st, sid, now):
                skipped += 1
                continue
            stores += 1
            for it in rows or []:
                gid = int(it.get("conf_id") or 0)
                limit = int(it.get("limit") or 0)
                if gid <= 0 or limit <= 0:
                    continue
                if not FL._shop_cond_ok(st.data, it.get("refresh_condition"), now):
                    continue
                key = "%s:%s" % (sid, gid)
                have = int((st.data.setdefault("shop", {}).setdefault("buys", {})).get(key) or 0)
                cnt = limit - have
                if cnt <= 0:
                    continue
                cur = int(it.get("currency") or 0)
                need = int(it.get("price") or 0) * cnt
                if cur > 0 and need > 0:
                    with st.lock:
                        if str(cur) in (st.data.get("resources") or {}):
                            if st.res(cur) < need:
                                st.add_res(cur, need - st.res(cur) + 1000000000)
                        else:
                            if st.item_count(cur) < need:
                                st.add_item(cur, need - st.item_count(cur) + 1000000000)
                        st.save()
                resp = FL.h_shop_buy(srv_sh, None, {"shop_id": sid, "goods_id": gid, "count": cnt})
                if int(resp.get("code", -1)) == 0:
                    bought += 1
                else:
                    skipped += 1
    with st.lock:
        return {"limited_goods_bought": bought, "stores": stores,
                "skipped": skipped, "buy_records": len(st.data.get("shop", {}).get("buys") or {})}


def _max_packs(st, now: int, srv) -> dict:
    out = {}
    steps = [
        ("sign_passes", _max_sign_passes),
        ("thanksgiving_sign", _max_thanksgiving_sign),
        ("thanksgiving_bp", _max_thanksgiving_bp),
        ("frozen_soil", _max_frozen_soil),
        ("lost_treasurebox", _max_lost_treasurebox),
        ("infinite_box", _max_infinite_box),
        ("firecrystal_week", _max_firecrystal_week),
        ("spar_laboratory", _max_spar_laboratory),
        ("fire_crystal_leak", _max_fire_crystal_leak),
        ("polar_expedition", _max_polar_expedition),
        ("shop_limited", _max_shop_limited),
    ]
    for name, fn in steps:
        try:
            out[name] = fn(st, now, srv)
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": repr(e)}
            try:
                st.audit("account_max_step_error", category="admin",
                         detail={"step": name, "error": repr(e)}, result="error")
            except Exception:
                pass
    return out


def _topup_after_packs(st) -> dict:
    """Re-max resources/items spent by pack purchases/claims (not Freeze pass pts)."""
    res = st.data.setdefault("resources", {})
    n_res = 0
    for rid in list(res.keys()):
        if str(rid) in ("714", "277"):
            continue
        old = int(res.get(rid) or 0)
        if old < MAX_RES:
            st.add_res(rid, MAX_RES - old)
            n_res += 1
        st.note_resource_reason(rid, "account_max_topup")
    bag = st.data.setdefault("backpack", {})
    n_bag = 0
    for iid in list(bag.keys()):
        if str(iid) in ("714", "277"):
            continue
        old = int(bag.get(iid) or 0)
        if old < MAX_BAG:
            st.add_item(int(iid), MAX_BAG - old)
            n_bag += 1
    st.save()
    return {"resources": n_res, "items": n_bag}


def apply_account_max(st, now: int | None = None, packs: bool = True) -> dict:
    """Apply core maxima + all pack/pass purchases/claims to a GameState.

    Returns a JSON-safe summary; every mutation is saved and audited.
    """
    now = int(now or time.time())
    srv = AdminSrv(st)
    with st.lock:
        summary = {"ts": now, "uid": st.data.get("uid")}
        summary["core"] = _max_core(st, now)
        if packs:
            summary["packs"] = _max_packs(st, now, srv)
            summary["topup"] = _topup_after_packs(st)
        st.data.get("misc", {}).pop("power", None)
        try:
            summary["power"] = int(live_state.compute_power(st.data))
        except Exception:
            summary["power"] = None
        st.audit("account_max_complete", category="admin",
                 after={"power": summary["power"],
                        "furnace_lv": int(st.building_level(301))},
                 detail={"version": 1, "packs": bool(packs)})
        st.save()
    return summary
