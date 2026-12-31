"""Daybreak Island / homeland (req_homeland_*): real config-driven state.

Config: tools/homeland_config.json (gen_homeland_config.py; client v1.35.46
garden_config / garden_tree / garden_prosperity_task / garden_shop /
garden_token_shop_conf / garden_item / garden_build_7000..7108):
  rules (garden_config), tree (5), prosperity_tasks (6 thresholds + rewards),
  shop (94 rows: id, type, unlock_lv, selling_price, recycling_price,
  frequency, is_limit, is_max_lv), token_shop (101 x 200 gems every 259200s),
  items (8001..8006), buildings (93 bids -> levels {cost [iid,cnt] or [],
  reward [iid,cnt] or [], prosper, power, precond, res}).

State data["homeland"] (persisted in SQLite + JSON mirror):
  unlocked, buildings {id: {id, bid, level, point{x,y}, toward}}, next_id,
  extra_prosperity, coins, wood, pieces {bid: count}, shop_bought {id: count},
  shop_refresh_ts, prosperity_tasks [claimed task indexes], token_ts,
  life_tree_ts, like_count, daily_like_time, like_day, like_day_count,
  assist [], assist_record [], be_like_record [], visited [], skins {},
  recovered [disassembled buildings], store_bought (legacy mirror), etc.

Real rules (see config meta.rules):
  * prosperity = extra_prosperity + sum(placed levels[level].prosper)
  * place_building(bid, level, point, toward): level row must exist; point free;
    max 60 buildings; prosperity >= precond; pay level cost; grant level reward
    via experts._grant_pairs; audit homeland_place_building
  * upgrade_building type 1 (point): next level exists; prosperity >= precond;
    pay cost (118 hero exp is resource 118; other ids backpack items); grant
    reward; audit homeland_upgrade_building
  * move_building: src -> dst free; disassemble type 2: map building ->
    recovered list; recovery: recovered -> map; type 1: warehouse pieces ->
    coins at shop recycling_price
  * prosperity tasks: real thresholds/rewards from garden_prosperity_task,
    once per index, audit homeland_prosperity_task
  * shop buy: unlock_lv <= furnace lv; price = selling_price * count; weekly
    limit frequency per shop_refresh_time; 8000+ -> backpack item, 7000+ ->
    pieces[bid]; sell pieces: coins += recycling_price * count (only > 0)
  * life tree coin: 160 coins / hour (garden_coin_speed 40 * tree_lattice 4,
    estimated) capped 24h, min interval 60s
  * token shop weekly free gift: 101 x 200 gems every tag_time (259200s)

Real config systems added in the same module:
  * notify_homeland_info full snapshot push at login (map_info / warehouse_info /
    store_info / assist_info / like_info / prosperity_task_info / token_shop_info)
  * open_box (bid 7056): consumes the chest building, grants levels[level].award
    via experts._grant_pairs + audit homeland_open_box
  * exchange_universal_piece {count, bid}: building meta enable_shard +
    shard_value [chip_id, rate]; consumes count*rate chips -> adds count level-1
    building copies to pieces[bid] (warehouse building_infos)
  * skin_item_exchange {item_id, count}: scene material item (8003..8006)
    shard_value [8002, 10] -> consumes count*10 universal scene chips (8002),
    grants count material; first material copy unlocks its scene skin at level 1
    (consumes 1 material, estimated; documented in config meta.estimated)
  * skin_upgrade {skin_id, immediate}: owned scene skin (warehouse_skins) next
    level synthesis_cost + upgrade_cost; immediate or timed (cost_time seconds;
    ensure finalizes elapsed upgrades); audit homeland_skin_upgrade[_start]
  * skin_upgrade_speed_up {skin_id, use_diamond, items}: diamond cost =
    ceil(remaining_seconds * systemconfig.time_convert_price), resource 101;
    finishes the upgrade (no end_time in response).  Item path: speedup items
    from config speedup_items (client item_config use_type 3..7 / use_way 1,
    seconds = result_condition[0], 30 items 200101..200506); greedy ascending
    consumption until remaining covered (overshoot wasted, extra counts
    untouched, flagged estimated); partial -> end_time reduced + audit
    homeland_skin_speed_up; finish -> homeland_skin_upgrade_finish reason
    item_speed_up
  * set_skin {scene_id=map_index, skin_id}: skin must exist, map_index match,
    default or owned (warehouse_skins level > 0); audit homeland_set_skin

Still denied with 3503 (no config-backed model yet, never free-granted): NPC
chopping wood (save/commit npc wood), logging cabin tree collection, logging
site (sawmill) crew/coins.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import features
import experts
from features import ok, push

_CFG = None
_GARDEN_CFG = None
MOCK_UID = 200217707
MOCK_AID = 10001
E_COND = 3503
E_ITEM = 51
MAX_BUILDINGS = 60
LIFE_TREE_COINS_PER_HOUR = 160
LIFE_TREE_MIN_INTERVAL = 60
LIFE_TREE_CAP_SEC = 86400
TREE_TOTAL = 12            # estimated total trees on the island (no client layout table)


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "homeland_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[homeland] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


def garden_config() -> dict:
    """garden_activity_config.json: unlock condition + guide + sign-in rewards."""
    global _GARDEN_CFG
    if _GARDEN_CFG is None:
        p = Path(__file__).resolve().parent / "garden_activity_config.json"
        try:
            _GARDEN_CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[homeland] garden config load failed: %r" % (e,), flush=True)
            _GARDEN_CFG = {}
    return _GARDEN_CFG


def _furnace_lv(data: dict) -> int:
    return _int(((data.get("buildings") or {}).get("301") or {}).get("lv"), 0)


def garden_unlock_met(data: dict) -> bool:
    cond = (garden_config() or {}).get("unlock_condition") or {}
    if _int(cond.get("type")) == 1:
        return _furnace_lv(data) >= _int(cond.get("value"), 19)
    return False


def _init_garden_activity_fields(hm: dict, now: int) -> bool:
    changed = False
    if _int(hm.get("garden_start_ts"), 0) <= 0:
        hm["garden_start_ts"] = int(now)
        changed = True
    if _int(hm.get("home_sign_start_ts"), 0) <= 0:
        hm["home_sign_start_ts"] = int(now)
        changed = True
    if _int(hm.get("home_sign_end_ts"), 0) <= 0:
        days = _int((garden_config().get("sign") or {}).get("duration_days"), 7) or 7
        hm["home_sign_end_ts"] = _int(hm["home_sign_start_ts"]) + days * 86400
        changed = True
    if not isinstance(hm.get("garden_claimed"), list):
        hm["garden_claimed"] = []
        changed = True
    if not isinstance(hm.get("home_sign_claimed"), list):
        hm["home_sign_claimed"] = []
        changed = True
    return changed


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _rules() -> dict:
    return config().get("rules") or {}


def _shop_cfg(iid: int) -> dict | None:
    r = (config().get("shop") or {}).get(str(_int(iid)))
    return r if isinstance(r, dict) else None


def _building_cfg(bid: int) -> dict | None:
    r = (config().get("buildings") or {}).get(str(_int(bid)))
    return r if isinstance(r, dict) else None


def _level_cfg(bid: int, level: int) -> dict | None:
    b = _building_cfg(bid)
    if not b:
        return None
    r = (b.get("levels") or {}).get(str(_int(level)))
    return r if isinstance(r, dict) else None


def _ptask_rows() -> list:
    return config().get("prosperity_tasks") or []


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _hm(st) -> dict:
    hm = st.data.get("homeland")
    if not isinstance(hm, dict):
        hm = {}
        st.data["homeland"] = hm
    return hm


def _point(p) -> dict | None:
    if not isinstance(p, dict):
        return None
    if "x" not in p or "y" not in p:
        return None
    return {"x": _int(p.get("x")), "y": _int(p.get("y"))}


def ensure_state(st, now: int | None = None) -> bool:
    """Normalise/migrate data["homeland"] to the real schema (idempotent)."""
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        hm = _hm(st)
        defaults = {"unlocked": not bool(st.data.get("natural_start")),
                    "buildings": {}, "next_id": 1, "coins": 0, "wood": 0,
                    "pieces": {}, "shop_bought": {}, "shop_refresh_ts": 0, "token_ts": 0,
                    "life_tree_ts": now, "like_count": 0, "daily_like_time": 0, "like_day": "",
                    "like_day_count": 0, "assist": [], "assist_record": [], "be_like_record": [],
                    "visited": [], "skins": {}, "recovered": [], "store_bought": {},
                    "warehouse_skins": {}, "max_prosperity": 0, "assist_update_ts": 0}
        for k, dv in defaults.items():
            if k not in hm or (hm[k] is None and isinstance(dv, (dict, list))):
                hm[k] = dv
                changed = True
        if not isinstance(hm.get("buildings"), dict):
            hm["buildings"] = {}
            changed = True
        if not isinstance(hm.get("pieces"), dict):
            hm["pieces"] = {}
            changed = True
        # legacy mock "prosperity" becomes extra_prosperity (kept once; the
        # default loader may pre-fill extra_prosperity=0 next to legacy prosperity)
        if _int(hm.get("extra_prosperity"), 0) == 0 and _int(hm.get("prosperity"), 0) > 0 and not hm["buildings"]:
            hm["extra_prosperity"] = _int(hm.get("prosperity"))
            hm["prosperity"] = 0
            changed = True
        elif "extra_prosperity" not in hm:
            hm["extra_prosperity"] = 0
            changed = True
        pt = hm.get("prosperity_tasks")
        if isinstance(pt, dict):
            hm["prosperity_tasks"] = sorted({_int(k) for k in pt.keys() if _int(k) > 0})
            changed = True
        elif not isinstance(pt, list):
            hm["prosperity_tasks"] = []
            changed = True
        for k, b in list(hm["buildings"].items()):
            if not isinstance(b, dict):
                hm["buildings"].pop(k, None)
                changed = True
                continue
            bid = _int(b.get("bid"), _int(k))
            pt2 = _point(b.get("point")) or {"x": 0, "y": 0}
            nb = {"id": _int(b.get("id"), bid), "bid": bid, "level": max(1, _int(b.get("level"), 1)),
                  "point": pt2, "toward": _int(b.get("toward"))}
            if bid == 7001:
                lc = b.get("log_cabin") if isinstance(b.get("log_cabin"), dict) else {}
                nb["log_cabin"] = _norm_cabin_state(lc, now)
            elif bid == 7082:
                ls = b.get("log_site") if isinstance(b.get("log_site"), dict) else {}
                nb["log_site"] = _norm_site_state(ls, now)
            if nb != b:
                hm["buildings"][k] = nb
                changed = True
            if _int(nb["id"]) >= _int(hm.get("next_id"), 1):
                hm["next_id"] = _int(nb["id"]) + 1
        ids = {str(k) for k in hm["buildings"]}
        if str(hm.get("next_id", 1)) in ids:
            hm["next_id"] = max([_int(k) for k in hm["buildings"]] + [0]) + 1
            changed = True
        if _int(hm.get("life_tree_ts"), 0) <= 0:
            hm["life_tree_ts"] = now
            changed = True
        if not isinstance(hm.get("skins"), dict):
            hm["skins"] = {}
            changed = True
        if not isinstance(hm.get("warehouse_skins"), dict):
            hm["warehouse_skins"] = {}
            changed = True
        # normalise owned scene skins and finalize elapsed timed upgrades
        finished = []
        for k in list(hm["warehouse_skins"].keys()):
            e = hm["warehouse_skins"].get(k)
            if not isinstance(e, dict):
                hm["warehouse_skins"].pop(k, None)
                changed = True
                continue
            sid = _int(e.get("id"), _int(k))
            lv = max(1, _int(e.get("level"), 1))
            st_ts = max(0, _int(e.get("start_time"), 0))
            en_ts = max(0, _int(e.get("end_time"), 0))
            ne = {"id": sid, "level": lv}
            if st_ts:
                ne["start_time"] = st_ts
            if en_ts:
                ne["end_time"] = en_ts
            if en_ts and now >= en_ts:
                ne["level"] = lv + 1
                ne.pop("start_time", None)
                ne.pop("end_time", None)
                hm["warehouse_skins"][k] = ne
                finished.append((sid, lv, ne["level"]))
                changed = True
            elif ne != e:
                hm["warehouse_skins"][k] = ne
                changed = True
        for sid, old_lv, new_lv in finished:
            st.audit("homeland_skin_upgrade_finish", category="homeland",
                     before={"skin_id": sid, "level": old_lv},
                     after={"skin_id": sid, "level": new_lv},
                     detail={"ts": now, "finalized_by": "ensure_state"})
        # Garden Guide unlock (client garden_guide[1].unlock_lv = [1, 19]):
        # Daybreak Island unlocks when the Furnace reaches level 19.
        if not hm.get("unlocked") and garden_unlock_met(st.data):
            hm["unlocked"] = True
            _init_garden_activity_fields(hm, now)
            changed = True
            st.audit("homeland_unlock", category="homeland",
                     before={"unlocked": False, "furnace_lv": _furnace_lv(st.data)},
                     after={"unlocked": True, "garden_start_ts": hm["garden_start_ts"],
                            "home_sign_start_ts": hm["home_sign_start_ts"],
                            "home_sign_end_ts": hm["home_sign_end_ts"]},
                     detail={"source": "garden_guide.unlock_lv=[1,19]",
                             "natural": bool(st.data.get("natural_start"))})
        cur_pros = prosperity(hm)
        if cur_pros > _int(hm.get("max_prosperity"), 0):
            hm["max_prosperity"] = cur_pros
            changed = True
        if changed:
            st.save()
    return changed


def buildings_list(hm: dict) -> list:
    return sorted((dict(b) for b in (hm.get("buildings") or {}).values() if isinstance(b, dict)),
                  key=lambda b: _int(b.get("id")))


def prosperity(hm: dict) -> int:
    total = max(0, _int(hm.get("extra_prosperity"), 0))
    for b in (hm.get("buildings") or {}).values():
        if isinstance(b, dict):
            row = _level_cfg(_int(b.get("bid")), _int(b.get("level"), 1)) or {}
            total += _int(row.get("prosper"))
    skin_cfgs = ((config().get("scenes") or {}).get("skins") or {})
    for e in (hm.get("warehouse_skins") or {}).values():
        if not isinstance(e, dict):
            continue
        sc = skin_cfgs.get(str(_int(e.get("id")))) or {}
        lv = (sc.get("levels") or {}).get(str(_int(e.get("level")))) or {}
        total += _int(lv.get("prosper"))
    return total


def furnace_lv(data: dict) -> int:
    b = ((data.get("buildings") or {}).get("301") or {})
    return _int(b.get("lv"), 30)


def _by_point(hm: dict, pt: dict) -> dict | None:
    for b in (hm.get("buildings") or {}).values():
        if isinstance(b, dict) and _point(b.get("point")) == pt:
            return b
    return None


def _grant(st, pairs, reason: str):
    pp = [(int(a), int(b)) for a, b in pairs if int(a) > 0 and int(b) > 0]
    if not pp:
        return [], [], []
    return experts._grant_pairs(st, pp, reason)


def _pay(st, iid: int, cnt: int) -> bool:
    if iid <= 0 or cnt <= 0:
        return True
    if iid in experts._res_ids():
        if st.res(iid) < cnt:
            return False
        st.add_res(iid, -cnt)
        st.note_resource_reason(iid, "homeland_cost")
        return True
    if st.item_count(iid) < cnt:
        return False
    st.add_item(iid, -cnt)
    return True


def _refund(st, iid: int, cnt: int) -> None:
    if iid <= 0 or cnt <= 0:
        return
    if iid in experts._res_ids():
        st.add_res(iid, cnt)
        st.note_resource_reason(iid, "homeland_refund")
    else:
        st.add_item(iid, cnt)


def _can_pay(st, iid: int, cnt: int) -> bool:
    if iid <= 0 or cnt <= 0:
        return True
    if iid in experts._res_ids():
        return st.res(iid) >= cnt
    return st.item_count(iid) >= cnt


def _reward_pushes(res_add, bag_add) -> list:
    out = []
    if res_add:
        out.append(("notify_resource_update", {"type": "add", "data": res_add}))
    if bag_add:
        out.append(("notify_backpack_update", {"type": "add", "data": bag_add}))
    return out


def _flush(srv, conn, pushes) -> None:
    for name, payload in pushes or []:
        push(srv, conn, name, payload)


def map_building_infos(hm: dict) -> list:
    out = []
    for b in buildings_list(hm):
        d = {"bid": _int(b["bid"]), "level": _int(b["level"]), "point": dict(b["point"]),
             "toward": _int(b.get("toward"))}
        bid = _int(b["bid"])
        if bid == 7001:
            lc = b.get("log_cabin") if isinstance(b.get("log_cabin"), dict) else {}
            d["logging_cabin_info"] = {
                "cur_value": _int(lc.get("cur_value"), 0),
                "npc_wood_infos": [{"id": _int(nid), "value": _int(val)}
                                   for nid, val in sorted((lc.get("npc_wood") or {}).items(),
                                                          key=lambda kv: _int(kv[0])) if _int(val) > 0],
            }
        elif bid == 7082:
            ls = b.get("log_site") if isinstance(b.get("log_site"), dict) else {}
            d["logging_site_info"] = {"cur_value": _int(ls.get("cur_value"), 0)}
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# tree map (garden_tree levels/life) + chest drops (7056) ? estimated layout
# ---------------------------------------------------------------------------

def _h(*vals) -> int:
    x = 0x811C9DC5
    for v in vals:
        if isinstance(v, str):
            for b in v.encode("utf-8"):
                x ^= b
                x = (x * 0x01000193) & 0xFFFFFFFF
            continue
        v = int(v) & 0xFFFFFFFF
        for shift in (0, 8, 16, 24):
            x ^= (v >> shift) & 0xFF
            x = (x * 0x01000193) & 0xFFFFFFFF
    return x


def _tree_life_for(level: int) -> int:
    for r in (config().get("tree") or []):
        if _int(r.get("tree_lv")) == int(level):
            return max(1, _int(r.get("tree_life"), 360))
    return 360


def _ensure_trees(hm: dict) -> dict:
    if not isinstance(hm.get("trees"), dict):
        hm["trees"] = {}
    if not _int(hm.get("next_tree"), 0):
        hm["next_tree"] = 1 + max([_int(t.get("index"), 0) for t in hm["trees"].values()
                                   if isinstance(t, dict)] or [0])
    return hm["trees"]


def _tree_level_for(hm: dict, pt: dict) -> int:
    rows = sorted((r for r in (config().get("tree") or []) if _int(r.get("tree_lv")) > 0),
                  key=lambda r: _int(r.get("tree_lv")))
    if not rows:
        return 1
    seed = _int(hm.get("created"), 7919) or 7919
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    return _int(rows[_h(seed, x, y, "tree_lv") % len(rows)].get("tree_lv"), 1)


def _tree_at(hm: dict, pt: dict, create: bool = True) -> dict | None:
    trees = _ensure_trees(hm)
    x, y = _int(pt.get("x")), _int(pt.get("y"))
    key = "%d,%d" % (x, y)
    t = trees.get(key)
    if isinstance(t, dict):
        return t
    if not create:
        return None
    lv = _tree_level_for(hm, pt)
    life = _tree_life_for(lv)
    t = {"index": _int(hm.get("next_tree"), 1), "x": x, "y": y, "level": lv,
         "life": life, "value": 0, "felled": False, "chest_id": 0}
    trees[key] = t
    hm["next_tree"] = t["index"] + 1
    return t


def _all_trees_felled(hm: dict) -> bool:
    trees = [t for t in (hm.get("trees") or {}).values() if isinstance(t, dict)]
    return len(trees) >= TREE_TOTAL and all(t.get("felled") for t in trees)


def _fell_tree(st, hm: dict, t: dict, now: int) -> dict:
    """Mark a tree felled, record the open space and drop a 7056 chest there."""
    if t.get("felled"):
        return {"felled": False, "chest_id": _int(t.get("chest_id"), 0)}
    t["felled"] = True
    t["fell_ts"] = int(now)
    pt = {"x": _int(t["x"]), "y": _int(t["y"])}
    chest_id = 0
    if _by_point(hm, pt) is None:
        seed = _int(hm.get("created"), 7919) or 7919
        lv = 1 + (_h(seed, pt["x"], pt["y"], "chest") % 5)
        nid = _int(hm.get("next_id"), 1)
        hm.setdefault("buildings", {})[str(nid)] = {
            "id": nid, "bid": 7056, "level": lv, "point": pt, "toward": 0}
        hm["next_id"] = nid + 1
        chest_id = nid
        t["chest_id"] = nid
    st.audit("homeland_tree_felled_chest", category="homeland",
             before={"tree_index": _int(t["index"]), "felled": False},
             after={"tree_index": _int(t["index"]), "felled": True,
                    "chest_building_id": chest_id},
             detail={"point": pt, "level": _int(t["level"]), "life": _int(t["life"]),
                     "value": _int(t["value"]), "chest_building_id": chest_id, "ts": int(now)})
    return {"felled": True, "chest_id": chest_id}


def _enter_payload(st, now: int | None = None) -> dict:
    hm = _hm(st)
    now = _now() if now is None else int(now)
    if settle_logging(hm, now):
        st.save()
    tshop = config().get("token_shop") or {}
    trees = sorted((t for t in (hm.get("trees") or {}).values() if isinstance(t, dict)),
                   key=lambda t: _int(t.get("index")))
    fell_tree_infos = [{"point": {"x": _int(t["x"]), "y": _int(t["y"])},
                        "value": _int(t.get("value"))}
                       for t in trees if not t.get("felled") and _int(t.get("value")) > 0][:100]
    open_space_infos = [{"id": _int(t.get("index")), "value": _int(t.get("life"))}
                        for t in trees if t.get("felled")][:200]
    return {"building_infos": map_building_infos(hm), "open_space_infos": open_space_infos,
            "fell_tree_infos": fell_tree_infos,
            "is_fell_all_tree": bool(hm.get("fell_all_tree")), "last_record_time": _int(hm.get("last_record_time")),
            "garden_token_last_goods_unlock_ts": _int(hm.get("token_ts")) + _int(tshop.get("tag_time"), 259200)}


# ---------------------------------------------------------------------------
# building operations
# ---------------------------------------------------------------------------

def place_building(st, bid: int, level: int, pt: dict | None, toward: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    bid, level = _int(bid), max(1, _int(level, 1))
    pt = _point(pt)
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    row = _level_cfg(bid, level)
    if row is None:
        return {"code": E_COND, "reason": "unknown_building_or_level", "bid": bid, "level": level}
    with st.lock:
        hm = _hm(st)
        bs = hm.setdefault("buildings", {})
        if len(bs) >= MAX_BUILDINGS:
            return {"code": E_COND, "reason": "max_buildings"}
        if _by_point(hm, pt) is not None:
            return {"code": E_COND, "reason": "pos_occupied", "point": pt}
        if prosperity(hm) < _int(row.get("precond")):
            return {"code": E_COND, "reason": "prosperity_too_low", "need": _int(row.get("precond")),
                    "have": prosperity(hm)}
        cost = row.get("cost") or []
        ci, cc = (_int(cost[0]), _int(cost[1])) if len(cost) >= 2 else (0, 0)
        if not _can_pay(st, ci, cc):
            return {"code": E_ITEM, "reason": "cost_not_enough", "item": ci, "need": cc,
                    "have": (st.res(ci) if ci in experts._res_ids() else st.item_count(ci)) if ci else 0}
        _pay(st, ci, cc)
        rew = [tuple(row.get("reward") or [])] if row.get("reward") else []
        out, res_add, bag_add = _grant(st, rew, "homeland_place_reward")
        nid = _int(hm.get("next_id"), 1)
        b = {"id": nid, "bid": bid, "level": level, "point": pt, "toward": _int(toward)}
        if bid == 7001:
            b["log_cabin"] = _new_cabin_state(now)
        elif bid == 7082:
            b["log_site"] = _new_site_state(now)
        bs[str(nid)] = b
        hm["next_id"] = nid + 1
        st.save()
        st.audit("homeland_place_building", category="homeland",
                 before={"buildings": len(bs) - 1, "prosperity": prosperity(hm) - _int(row.get("prosper"))},
                 after={"building": b, "prosperity": prosperity(hm)},
                 detail={"cost": cost, "reward": out, "target": now})
        pushes = _reward_pushes(res_add, bag_add)
        return {"code": 0, "building": b, "pushes": pushes, "reward": out,
                "prosperity": prosperity(hm)}


def upgrade_building(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    rtype = _int((req or {}).get("type"), 1)
    if rtype != 1:
        return {"code": E_COND, "reason": "warehouse_not_modeled"}
    pt = _point((req or {}).get("point"))
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    with st.lock:
        hm = _hm(st)
        b = _by_point(hm, pt)
        if b is None:
            return {"code": E_COND, "reason": "building_not_found", "point": pt}
        cur = _int(b.get("level"), 1)
        nxt = cur + 1
        row = _level_cfg(_int(b.get("bid")), nxt)
        if row is None:
            return {"code": E_COND, "reason": "max_level", "level": cur}
        if prosperity(hm) < _int(row.get("precond")):
            return {"code": E_COND, "reason": "prosperity_too_low", "need": _int(row.get("precond")),
                    "have": prosperity(hm)}
        cost = row.get("cost") or []
        ci, cc = (_int(cost[0]), _int(cost[1])) if len(cost) >= 2 else (0, 0)
        if not _can_pay(st, ci, cc):
            return {"code": E_ITEM, "reason": "cost_not_enough", "item": ci, "need": cc,
                    "have": (st.res(ci) if ci in experts._res_ids() else st.item_count(ci)) if ci else 0}
        _pay(st, ci, cc)
        rew = [tuple(row.get("reward") or [])] if row.get("reward") else []
        out, res_add, bag_add = _grant(st, rew, "homeland_upgrade_reward")
        b["level"] = nxt
        st.save()
        st.audit("homeland_upgrade_building", category="homeland",
                 before={"id": b["id"], "bid": b["bid"], "level": cur},
                 after={"id": b["id"], "bid": b["bid"], "level": nxt},
                 detail={"cost": cost, "reward": out, "precond": _int(row.get("precond")), "ts": now})
        return {"code": 0, "building": dict(b), "pushes": _reward_pushes(res_add, bag_add), "reward": out}


def move_buildings(st, point_infos, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    infos = [x for x in (point_infos or []) if isinstance(x, dict)]
    with st.lock:
        hm = _hm(st)
        moves = []
        for info in infos:
            src = _point(info.get("src_point"))
            dst = _point(info.get("dst_point"))
            if src is None or dst is None:
                return {"code": E_COND, "reason": "bad_point"}
            b = _by_point(hm, src)
            if b is None:
                return {"code": E_COND, "reason": "building_not_found", "point": src}
            other = _by_point(hm, dst)
            if other is not None and other is not b:
                return {"code": E_COND, "reason": "dst_occupied", "point": dst}
            moves.append((b, src, dst, _int(info.get("dst_toward"), _int(b.get("toward")))))
        for b, src, dst, tw in moves:
            b["point"] = dst
            b["toward"] = tw
        st.save()
        st.audit("homeland_move_building", category="homeland",
                 before={"moves": len(moves)},
                 after={"buildings": [{"id": b["id"], "point": b["point"]} for b, _, _, _ in moves]},
                 detail={"count": len(moves), "ts": now})
        return {"code": 0}


def disassemble_building(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    rtype = _int(req.get("type"), 2)
    with st.lock:
        hm = _hm(st)
        if rtype == 2:
            pt = _point(req.get("point"))
            b = _by_point(hm, pt) if pt else None
            if b is None:
                return {"code": E_COND, "reason": "building_not_found"}
            hm["buildings"].pop(str(b["id"]), None)
            rec = dict(b, ts=now)
            hm.setdefault("recovered", []).append(rec)
            st.save()
            st.audit("homeland_disassemble_building", category="homeland",
                     before={"building": dict(b), "prosperity": prosperity(hm)},
                     after={"prosperity": prosperity(hm), "recovered": len(hm["recovered"])},
                     detail={"type": 2, "ts": now})
            return {"code": 0, "building_infos": [{"point": dict(b["point"]), "coin_count": 0}]}
        # type 1: warehouse pieces -> coins at shop recycling price
        bid, cnt = _int(req.get("bid")), max(1, _int(req.get("count"), 1))
        have = _int((hm.get("pieces") or {}).get(str(bid)))
        if have < cnt:
            return {"code": E_COND, "reason": "piece_not_enough", "bid": bid, "have": have}
        row = _shop_cfg(bid) or {}
        price = _int(row.get("recycling_price"))
        if price <= 0:
            return {"code": E_COND, "reason": "not_recyclable", "bid": bid}
        left = have - cnt
        if left > 0:
            hm["pieces"][str(bid)] = left
        else:
            hm["pieces"].pop(str(bid), None)
        gain = price * cnt
        hm["coins"] = _int(hm.get("coins")) + gain
        st.save()
        st.audit("homeland_disassemble_piece", category="homeland",
                 before={"bid": bid, "pieces": have, "coins": _int(hm.get("coins")) - gain},
                 after={"bid": bid, "pieces": left, "coins": _int(hm.get("coins"))},
                 detail={"type": 1, "count": cnt, "unit_price": price, "gain": gain, "ts": now})
        return {"code": 0, "building_infos": [], "coin_count": gain}


def repair_building(st, req: dict) -> dict:
    pt = _point((req or {}).get("point"))
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    with st.lock:
        hm = _hm(st)
        b = _by_point(hm, pt)
        if b is None:
            return {"code": E_COND, "reason": "building_not_found"}
        return {"code": 0, "repaired": False}  # no damage state tracked


def recovery_building(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    pts = [_point(p) for p in ((req or {}).get("points") or [])]
    pts = [p for p in pts if p is not None]
    with st.lock:
        hm = _hm(st)
        recs = hm.setdefault("recovered", [])
        out = []
        for p in pts:
            idx = next((i for i, r in enumerate(recs) if _point(r.get("point")) == p), -1)
            if idx < 0:
                continue
            r = recs[idx]
            if _by_point(hm, p) is not None:
                continue
            nid = _int(hm.get("next_id"), 1)
            b = {"id": nid, "bid": _int(r.get("bid"), 1), "level": max(1, _int(r.get("level"), 1)),
                 "point": p, "toward": _int(r.get("toward"))}
            if _level_cfg(b["bid"], b["level"]) is None:
                continue
            recs.pop(idx)
            hm["buildings"][str(nid)] = b
            hm["next_id"] = nid + 1
            out.append({"point": p, "coin_count": 0})
        if out:
            st.save()
            st.audit("homeland_recovery_building", category="homeland",
                     before={"recovered": len(recs) + len(out)},
                     after={"recovered": len(recs), "buildings": len(hm["buildings"])},
                     detail={"restored": [x["point"] for x in out], "ts": now})
        return {"code": 0 if out else E_COND, "building_infos": out}


# ---------------------------------------------------------------------------
# rewards / economy
# ---------------------------------------------------------------------------

def claim_prosperity_task(st, index: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    index = _int(index)
    rows = _ptask_rows()
    row = next((r for r in rows if _int(r.get("index")) == index), None)
    if row is None:
        return {"code": E_COND, "reason": "unknown_task", "index": index}
    with st.lock:
        hm = _hm(st)
        claimed = [_int(x) for x in (hm.get("prosperity_tasks") or [])]
        if index in claimed:
            return {"code": E_COND, "reason": "already_claimed", "index": index}
        have = prosperity(hm)
        if have < _int(row.get("req")):
            return {"code": E_COND, "reason": "prosperity_too_low", "need": _int(row.get("req")), "have": have}
        out, res_add, bag_add = _grant(st, row.get("reward") or [], "homeland_prosperity_task")
        claimed.append(index)
        hm["prosperity_tasks"] = sorted(set(claimed))
        st.save()
        st.audit("homeland_prosperity_task", category="homeland",
                 before={"index": index, "claimed": len(claimed) - 1, "prosperity": have},
                 after={"index": index, "claimed": len(claimed)},
                 detail={"req": _int(row.get("req")), "reward": out, "ts": now})
        return {"code": 0, "index": index, "pushes": _reward_pushes(res_add, bag_add), "reward": out}


def take_life_tree_coin(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        hm = _hm(st)
        last = _int(hm.get("life_tree_ts"), now)
        elapsed = max(0, now - last)
        if elapsed < LIFE_TREE_MIN_INTERVAL:
            return {"code": 0, "add_coin": 0, "elapsed": elapsed}
        eff = min(elapsed, LIFE_TREE_CAP_SEC)
        add = int(eff * LIFE_TREE_COINS_PER_HOUR / 3600)
        if add <= 0:
            return {"code": 0, "add_coin": 0, "elapsed": elapsed}
        before = _int(hm.get("coins"))
        hm["coins"] = before + add
        hm["life_tree_ts"] = last + int(add * 3600 / LIFE_TREE_COINS_PER_HOUR)
        st.save()
        st.audit("homeland_life_tree_coin", category="homeland",
                 before={"coins": before, "life_tree_ts": last}, after={"coins": hm["coins"], "life_tree_ts": hm["life_tree_ts"]},
                 detail={"add_coin": add, "elapsed": elapsed, "rate_per_hour": LIFE_TREE_COINS_PER_HOUR, "ts": now})
        return {"code": 0, "add_coin": add}


def _refresh_shop(hm: dict, now: int) -> int:
    period = _int(_rules().get("shop_refresh_time"), 604800) or 604800
    start = (int(now) // period) * period
    if _int(hm.get("shop_refresh_ts"), 0) != start:
        hm["shop_refresh_ts"] = start
        hm["shop_bought"] = {}
    return start + period


def buy_store_item(st, item, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    if isinstance(item, dict):
        iid, cnt = _int(item.get("id")), max(1, _int(item.get("count"), 1))
    else:
        iid, cnt = _int(item), 1
    row = _shop_cfg(iid)
    if row is None:
        return {"code": E_COND, "reason": "unknown_item", "id": iid}
    with st.lock:
        hm = _hm(st)
        limit_ts = _refresh_shop(hm, now)
        if _int(row.get("unlock_lv")) > furnace_lv(st.data):
            return {"code": E_COND, "reason": "furnace_level_too_low", "need": _int(row.get("unlock_lv"))}
        price = _int(row.get("selling_price"))
        if price <= 0:
            return {"code": E_COND, "reason": "not_for_sale", "id": iid}
        freq = _int(row.get("frequency"))
        bought = _int((hm.get("shop_bought") or {}).get(str(iid)))
        if freq > 0 and bought + cnt > freq:
            return {"code": E_COND, "reason": "weekly_limit", "id": iid, "limit": freq, "bought": bought}
        total = price * cnt
        coins = _int(hm.get("coins"))
        if coins < total:
            return {"code": E_ITEM, "reason": "coins_not_enough", "need": total, "have": coins}
        hm["coins"] = coins - total
        hm.setdefault("shop_bought", {})[str(iid)] = bought + cnt
        bag_add = []
        pieces_added = 0
        unlocked = None
        if iid >= 8000:
            st.add_item(iid, cnt)
            unlocked = _maybe_unlock_skin(st, hm, iid, now)
            added = cnt - (1 if unlocked else 0)
            if added > 0:
                bag_add.append({"id": iid, "count": added})
        else:
            pieces = hm.setdefault("pieces", {})
            pieces[str(iid)] = _int(pieces.get(str(iid))) + cnt
            pieces_added = cnt
        if prosperity(hm) > _int(hm.get("max_prosperity"), 0):
            hm["max_prosperity"] = prosperity(hm)
        st.save()
        st.audit("homeland_buy_store_item", category="homeland",
                 before={"id": iid, "coins": coins, "bought": bought},
                 after={"id": iid, "coins": hm["coins"], "bought": bought + cnt,
                        "pieces": pieces_added, "bag": (cnt - (1 if unlocked else 0)) if iid >= 8000 else 0},
                 detail={"count": cnt, "unit_price": price, "total": total, "limit": freq,
                         "limit_update_time": limit_ts, "unlocked_skin": unlocked, "ts": now})
        pushes = [("notify_backpack_update", {"type": "add", "data": bag_add})] if bag_add else []
        if iid >= 8000 or pieces_added:
            pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
        return {"code": 0, "limit_update_time": limit_ts, "pushes": pushes, "cost": total,
                "unlocked_skin": unlocked}


def sell_store_item(st, info, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    info = info if isinstance(info, dict) else {}
    bid = _int(info.get("bid"))
    cnt = max(1, _int(info.get("count"), 1))
    row = _shop_cfg(bid)
    if row is None:
        return {"code": E_COND, "reason": "unknown_item", "bid": bid}
    price = _int(row.get("recycling_price"))
    if price <= 0:
        return {"code": E_COND, "reason": "not_recyclable", "bid": bid}
    with st.lock:
        hm = _hm(st)
        have = _int((hm.get("pieces") or {}).get(str(bid)))
        if have < cnt:
            return {"code": E_COND, "reason": "piece_not_enough", "bid": bid, "have": have}
        left = have - cnt
        if left > 0:
            hm["pieces"][str(bid)] = left
        else:
            hm["pieces"].pop(str(bid), None)
        before = _int(hm.get("coins"))
        gain = price * cnt
        hm["coins"] = before + gain
        st.save()
        st.audit("homeland_sell_store_item", category="homeland",
                 before={"bid": bid, "pieces": have, "coins": before},
                 after={"bid": bid, "pieces": left, "coins": hm["coins"]},
                 detail={"count": cnt, "unit_price": price, "gain": gain, "ts": now})
        return {"code": 0, "gain": gain, "coins": hm["coins"]}


def claim_token_weekly(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    ts = config().get("token_shop") or {}
    reward_id = _int(ts.get("weekly_free_reward"), 101)
    reward_cnt = _int(ts.get("weekly_free_num"), 200)
    cd = _int(ts.get("tag_time"), 259200)
    with st.lock:
        hm = _hm(st)
        last = _int(hm.get("token_ts"), 0)
        if last > 0 and now < last + cd:
            return {"code": E_COND, "reason": "cooldown", "next_ts": last + cd}
        st.add_res(reward_id, reward_cnt)
        st.note_resource_reason(reward_id, "homeland_token_shop")
        hm["token_ts"] = now
        st.save()
        st.audit("homeland_token_shop", category="homeland",
                 before={"token_ts": last, "resource": reward_id},
                 after={"token_ts": now},
                 detail={"reward": [{"k": reward_id, "v": reward_cnt}], "cooldown": cd, "ts": now})
        return {"code": 0, "pushes": [("notify_resource_update",
                                       {"type": "add", "data": [{"id": reward_id, "count": reward_cnt}]})]}


# ---------------------------------------------------------------------------
# handlers (override every features_war homeland mock; no free rewards)
# ---------------------------------------------------------------------------

@features.handler("req_homeland_enter_homeland")
def h_enter(srv, conn, req):
    now = _now()
    ensure_state(srv.state, now)
    _flush(srv, conn, [])
    return ok(code=0, **_enter_payload(srv.state, now))


@features.handler("req_homeland_exit_homeland")
def h_exit(srv, conn, req):
    return ok(code=0)


@features.handler("req_homeland_save_offline_npc_wood")
def h_save_offline(srv, conn, req):
    # client-reported offline NPC wood values are NOT trusted; the server
    # accrues its own offline production from config (off_line_value 5000)
    now = _now()
    st = srv.state
    ensure_state(st, now)
    with st.lock:
        hm = _hm(st)
        before = {str(b.get("id")): _int((b.get("log_cabin") or {}).get("cur_value"))
                  for b in hm.get("buildings", {}).values() if _int(b.get("bid")) == 7001}
        p = _enter_payload(st, now)
        after = {str(b.get("id")): _int((b.get("log_cabin") or {}).get("cur_value"))
                 for b in hm.get("buildings", {}).values() if _int(b.get("bid")) == 7001}
        reported = len((req or {}).get("npc_fell_wood_infos") or [])
        st.audit("homeland_save_offline_npc_wood", category="homeland",
                 before={"cabin_wood": before}, after={"cabin_wood": after},
                 detail={"reported_infos_ignored": reported, "client_values_trusted": False, "ts": now})
    p.pop("garden_token_last_goods_unlock_ts", None)
    p.pop("last_record_time", None)
    return ok(code=0, **p)


@features.handler("req_homeland_place_building")
def h_place(srv, conn, req):
    req = req or {}
    res = place_building(srv.state, _int(req.get("bid")), _int(req.get("level"), 1),
                         req.get("point"), _int(req.get("toward")))
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_move_building")
def h_move(srv, conn, req):
    res = move_buildings(srv.state, (req or {}).get("point_infos") or [])
    return ok(code=_int(res["code"]))


@features.handler("req_homeland_upgrade_building")
def h_upgrade(srv, conn, req):
    res = upgrade_building(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_disassemble_building")
def h_disassemble(srv, conn, req):
    res = disassemble_building(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    infos = res.get("building_infos") or []
    return ok(code=0, building_infos=infos)


@features.handler("req_homeland_repair_building")
def h_repair(srv, conn, req):
    res = repair_building(srv.state, req or {})
    return ok(code=_int(res["code"]))


@features.handler("req_homeland_recovery_building")
def h_recovery(srv, conn, req):
    res = recovery_building(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    return ok(code=0, building_infos=res.get("building_infos") or [])


@features.handler("req_homeland_prosperity_task_reward")
def h_prosperity_task(srv, conn, req):
    req = req or {}
    idx = _int(req.get("task_id", req.get("id", req.get("index"))))
    res = claim_prosperity_task(srv.state, idx)
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_prosperity_task_all_reward")
def h_prosperity_all(srv, conn, req):
    st = srv.state
    done = []
    pushes = []
    for row in _ptask_rows():
        res = claim_prosperity_task(st, _int(row.get("index")))
        if res["code"] == 0:
            done.append(_int(row.get("index")))
            pushes += res.get("pushes") or []
    _flush(srv, conn, pushes)
    return ok(code=0, reward_tasks=[{"k": int(i), "v": True} for i in done])


@features.handler("req_homeland_take_life_tree_coin")
def h_life_tree(srv, conn, req):
    res = take_life_tree_coin(srv.state)
    return ok(code=_int(res["code"]), add_coin=_int(res.get("add_coin")))


@features.handler("req_homeland_buy_store_item")
def h_buy_store(srv, conn, req):
    res = buy_store_item(srv.state, (req or {}).get("item"))
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0, limit_update_time=_int(res.get("limit_update_time")))


@features.handler("req_homeland_sell_store_item")
def h_sell_store(srv, conn, req):
    res = sell_store_item(srv.state, (req or {}).get("building_info"))
    return ok(code=_int(res["code"]))


@features.handler("req_homeland_token_shop_weekly_recv")
def h_token_weekly(srv, conn, req):
    res = claim_token_weekly(srv.state)
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_visit_other_homeland")
def h_visit(srv, conn, req):
    req = req or {}
    st = srv.state
    uid = _int(req.get("uid"))
    with st.lock:
        hm = _hm(st)
        if uid and uid not in hm.setdefault("visited", []):
            hm["visited"].append(uid)
            st.save()
        p = prosperity(hm)
    return ok(code=0, homeland_info={"uid": uid, "prosperity": p}, is_like=False)


@features.handler("req_homeland_assist")
def h_assist(srv, conn, req):
    now = _now()
    uid = _int((req or {}).get("uid"))
    st = srv.state
    with st.lock:
        hm = _hm(st)
        rec = {"uid": uid, "coin": 0, "time": now, "ts": now}
        hm.setdefault("assist", []).append({"uid": uid, "ts": now})
        hm.setdefault("assist_record", []).append(rec)
        hm["assist_record"] = hm["assist_record"][-100:]
        try:
            import puzzle as _puzzle
            _puzzle.on_event(st, "tree_help", 1, now)
        except Exception:  # noqa: BLE001
            pass
        st.save()
        n = len(hm["assist"])
    return ok(code=0, assist_info={"uid": uid, "coin": 0, "time": now},
              self_assist_info={"last_update_time": now, "assist_count": 0,
                                "assisted_count": n, "last_assisted_time": now})


@features.handler("req_homeland_get_assist_record")
def h_assist_record(srv, conn, req):
    hm = _hm(srv.state)
    rows = [{"uid": _int(r.get("uid")), "coin": _int(r.get("coin")),
             "time": _int(r.get("time", r.get("ts")))} for r in (hm.get("assist_record") or [])]
    return ok(code=0, assist_record_infos=rows)


@features.handler("req_homeland_player_homeland_info")
def h_player_info(srv, conn, req):
    hm = _hm(srv.state)
    uids = [_int(u) for u in ((req or {}).get("uids") or [])]
    out = [{"uid": u, "life_tree_level": 1, "total_belike_count": _int(hm.get("like_count"))} for u in uids]
    return ok(code=0, player_homeland_infos=out)


@features.handler("req_homeland_like_homeland")
def h_like(srv, conn, req):
    req = req or {}
    now = _now()
    day = time.strftime("%Y%m%d", time.localtime(now))
    st = srv.state
    with st.lock:
        hm = _hm(st)
        if hm.get("like_day") != day:
            hm["like_day"] = day
            hm["like_day_count"] = 0
        limit = _int(_rules().get("like_day_num_limit"), 100)
        if req.get("like"):
            if _int(hm.get("like_day_count")) >= limit:
                return ok(code=E_COND)
            hm["like_day_count"] = _int(hm.get("like_day_count")) + 1
            hm["like_count"] = _int(hm.get("like_count")) + 1
            hm.setdefault("be_like_record", []).append({"uid": _int(req.get("uid")), "time": now})
            hm["be_like_record"] = hm["be_like_record"][-300:]
        hm["daily_like_time"] = now
        st.save()
        return ok(code=0, daily_like_time=now, daily_like_count=_int(hm.get("like_day_count")))


@features.handler("req_homeland_get_belike_record")
def h_belike_record(srv, conn, req):
    hm = _hm(srv.state)
    rows = [{"uid": _int(r.get("uid")), "time": _int(r.get("time"))} for r in (hm.get("be_like_record") or [])]
    return ok(code=0, belike_record_infos=rows)


# ---------------------------------------------------------------------------
# warehouse snapshot / notify_homeland_info / open_box / pieces / skins
# ---------------------------------------------------------------------------

def _garden_item_ids() -> list[int]:
    return sorted(_int(k) for k in (config().get("items") or {}).keys())


def _scene_cfg() -> dict:
    return (config().get("scenes") or {}).get("scene_config") or {}


def _skin_cfgs() -> dict:
    return (config().get("scenes") or {}).get("skins") or {}


def _scene_skin_for_item(item_id: int) -> int:
    for sid, sc in _skin_cfgs().items():
        if _int(sc.get("index_item")) == _int(item_id):
            return _int(sid)
    return 0


def _warehouse_items(st, hm, include_zero: bool = False) -> list[dict]:
    out = []
    for iid in _garden_item_ids():
        cnt = st.item_count(iid)
        if cnt > 0 or include_zero:
            out.append({"id": int(iid), "count": int(cnt)})
    return out


def _warehouse_buildings(hm: dict) -> list[dict]:
    out = []
    for bid_s, cnt in sorted((hm.get("pieces") or {}).items(), key=lambda kv: _int(kv[0])):
        c = _int(cnt)
        if c > 0:
            out.append({"bid": _int(bid_s), "level": 1, "count": c})
    return out


def _warehouse_skins(hm: dict) -> list[dict]:
    out = []
    for sid_s, e in sorted((hm.get("warehouse_skins") or {}).items(), key=lambda kv: _int(kv[0])):
        if not isinstance(e, dict):
            continue
        row = {"id": _int(e.get("id"), _int(sid_s)), "level": _int(e.get("level"), 1)}
        if _int(e.get("start_time"), 0) > 0:
            row["start_time"] = _int(e.get("start_time"))
        if _int(e.get("end_time"), 0) > 0:
            row["end_time"] = _int(e.get("end_time"))
        out.append(row)
    return out


def _warehouse_update_payload(st, hm: dict) -> dict:
    return {"buildings": _warehouse_buildings(hm),
            "items": _warehouse_items(st, hm, include_zero=True),
            "skins": _warehouse_skins(hm)}


def _default_skins_by_map() -> dict[int, int]:
    out = {}
    for sid, sc in _scene_cfg().items():
        if sc.get("is_default"):
            out.setdefault(_int(sc.get("map_index")), _int(sid))
    return out


def _current_skin(hm: dict, map_index: int, default_sid: int) -> int:
    sel = _int((hm.get("skins") or {}).get(str(map_index)))
    if sel:
        sc = _scene_cfg().get(str(sel))
        if sc and _int(sc.get("map_index")) == map_index:
            if sc.get("is_default"):
                return sel
            ent = (hm.get("warehouse_skins") or {}).get(str(sel))
            if isinstance(ent, dict) and _int(ent.get("level"), 0) > 0:
                return sel
    return default_sid


def _shop_next_limit(hm: dict, now: int) -> tuple[int, dict]:
    period = _int(_rules().get("shop_refresh_time"), 604800) or 604800
    start = (int(now) // period) * period
    bought = hm.get("shop_bought") or {} if _int(hm.get("shop_refresh_ts"), 0) == start else {}
    return start + period, bought


def _base_homeland_info(st, hm: dict, now: int) -> dict:
    defaults = _default_skins_by_map()
    map_skins = [{"scene_id": mi, "skin_id": _current_skin(hm, mi, defaults[mi])}
                 for mi in sorted(defaults)]
    next_limit, bought = _shop_next_limit(hm, now)
    limit_infos = [{"id": _int(iid), "count": _int(cnt), "limit_update_time": next_limit}
                   for iid, cnt in bought.items() if _int(cnt) > 0]
    day = time.strftime("%Y%m%d", time.localtime(now))
    daily_like_count = _int(hm.get("like_day_count")) if hm.get("like_day") == day else 0
    assist_rows = hm.get("assist_record") or []
    last_assist = max([_int(r.get("time", r.get("ts"))) for r in assist_rows if isinstance(r, dict)] + [0])
    cur_pros = prosperity(hm)
    tshop = config().get("token_shop") or {}
    return {
        "warehouse_info": {
            "building_infos": _warehouse_buildings(hm),
            "item_infos": _warehouse_items(st, hm, include_zero=False),
            "skin_infos": _warehouse_skins(hm),
        },
        "map_info": {
            "building_infos": map_building_infos(hm),
            "open_space_infos": [],
            "skin_infos": map_skins,
            "life_tree_info": {"cur_value": 0, "last_recovery_time": _int(hm.get("life_tree_ts"), now)},
            "logging_cabin_info": {"cur_value": _int(hm.get("logging_cabin_wood"), 0), "npc_wood_infos": []},
            "fell_tree_infos": [],
            "is_fell_all_tree": bool(hm.get("fell_all_tree")),
        },
        "store_info": {"limit_update_time": next_limit, "limit_buy_item_infos": limit_infos},
        "assist_info": {
            "last_update_time": _int(hm.get("assist_update_ts"), last_assist),
            "assist_count": len(hm.get("assist") or []),
            "assisted_count": len(assist_rows),
            "last_assisted_time": last_assist,
        },
        "unlock": bool(hm.get("unlocked", True)),
        "like_info": {
            "total_belike_count": _int(hm.get("like_count"), 0),
            "daily_like_time": _int(hm.get("daily_like_time"), 0),
            "daily_like_count": daily_like_count,
            "is_self_like": False,
        },
        "max_prosperity_value": max(cur_pros, _int(hm.get("max_prosperity"), 0)),
        "prosperity_task_info": {
            "reward_tasks": [{"k": _int(x), "v": True} for x in (hm.get("prosperity_tasks") or [])],
        },
        "token_shop_info": {"last_recv_ts": _int(hm.get("token_ts"), 0)},
    }


def full_info_payload(st, now: int | None = None) -> dict:
    """Full homeland_info snapshot for notify_homeland_info (login push)."""
    now = _now() if now is None else int(now)
    with st.lock:
        ensure_state(st, now)
        hm = _hm(st)
        settled = settle_logging(hm, now)
        info = _base_homeland_info(st, hm, now)
        cur = prosperity(hm)
        dirty = settled
        if cur > _int(hm.get("max_prosperity"), 0):
            hm["max_prosperity"] = cur
            info["max_prosperity_value"] = cur
            dirty = True
        if dirty:
            st.save()
        return info


def maybe_unlock(st, now: int | None = None) -> bool:
    """Unlock Daybreak Island when the Furnace reaches the config level.

    Returns True only on the locked -> unlocked transition.
    """
    now = _now() if now is None else int(now)
    with st.lock:
        hm = _hm(st)
        if hm.get("unlocked") or not garden_unlock_met(st.data):
            return False
        ensure_state(st, now)
        return bool(_hm(st).get("unlocked"))


def garden_activity_ensure(st, now: int | None = None) -> dict | None:
    """Ensure Garden Guide + 7-day Home Sign activity fields for an unlocked island."""
    now = _now() if now is None else int(now)
    with st.lock:
        ensure_state(st, now)
        hm = _hm(st)
        if not hm.get("unlocked"):
            return None
        if _init_garden_activity_fields(hm, now):
            st.save()
        return hm


def _home_sign_days(hm: dict, now: int) -> int:
    start = _int(hm.get("home_sign_start_ts"), 0)
    if start <= 0 or now < start:
        return 0
    days = _int((garden_config().get("sign") or {}).get("duration_days"), 7) or 7
    return min(days, 1 + (int(now) - start) // 86400)


def home_guide_info(st, now: int | None = None) -> dict | None:
    """Payload for notify_home_guide_info (None while the island is locked)."""
    now = _now() if now is None else int(now)
    hm = garden_activity_ensure(st, now)
    if hm is None:
        return None
    claimed = sorted({_int(x) for x in (hm.get("garden_claimed") or []) if _int(x) > 0})
    return {
        "info": {
            "start_ts": _int(hm.get("garden_start_ts"), now),
            "collect_reward": [{"k": stage, "v": True} for stage in claimed],
        }
    }


def home_sign_info(st, now: int | None = None) -> dict | None:
    """Payload for notify_home_sign_info (None while the island is locked)."""
    now = _now() if now is None else int(now)
    hm = garden_activity_ensure(st, now)
    if hm is None:
        return None
    claimed = sorted({_int(x) for x in (hm.get("home_sign_claimed") or [])
                      if 1 <= _int(x) <= 7})
    return {
        "info": {
            "start_ts": _int(hm.get("home_sign_start_ts"), now),
            "end_ts": _int(hm.get("home_sign_end_ts"), now + 7 * 86400),
            "last_sign_ts": _int(hm.get("last_sign_ts"), 0),
            "sign_days": _home_sign_days(hm, now),
            "free_award_record": claimed,
        }
    }


def home_guide_claim(st, stage: int, now: int | None = None) -> dict:
    """Claim one Garden Guide stage reward when its real-time gate elapsed."""
    now = _now() if now is None else int(now)
    stage = _int(stage)
    gcfg = garden_config().get("guide") or {}
    stages = _int(gcfg.get("stage"), 3) or 3
    award_time = _int(gcfg.get("award_time"), 86400) or 86400
    awards = gcfg.get("awards") or []
    with st.lock:
        hm = garden_activity_ensure(st, now)
        if hm is None:
            return {"code": E_COND, "reason": "homeland_locked"}
        if stage < 1 or stage > stages:
            return {"code": E_COND, "reason": "bad_stage"}
        claimed = [_int(x) for x in (hm.get("garden_claimed") or [])]
        if stage in claimed:
            return {"code": E_COND, "reason": "already_claimed"}
        start = _int(hm.get("garden_start_ts"), now)
        if int(now) - start < award_time * stage:
            return {"code": E_COND, "reason": "time_not_reached",
                    "remain_ts": start + award_time * stage}
        pairs = awards[stage - 1] if stage - 1 < len(awards) else []
        out, res_add, bag_add = _grant(st, pairs, "garden_guide_reward") if pairs else ([], [], [])
        claimed.append(stage)
        hm["garden_claimed"] = sorted(set(claimed))
        st.save()
        st.audit("garden_guide_reward", category="homeland",
                 before={"stage": stage, "claimed": False},
                 after={"stage": stage, "claimed": True,
                        "start_ts": start, "elapsed": int(now) - start},
                 detail={"reward": pairs, "award_time": award_time})
        return {"code": 0, "stage": stage, "reward": [{"id": a, "count": b} for a, b in pairs],
                "res_add": res_add, "bag_add": bag_add}


def _grant_home_sign_day(st, hm: dict, day: int, now: int) -> tuple[list, list, list, list]:
    """Grant one Home Sign day reward. Returns (rewards, res_add, bag_add, pieces)."""
    rows = {_int(r.get("day")): r for r in ((garden_config().get("sign") or {}).get("days") or [])}
    row = rows.get(day)
    if not row:
        return [], [], [], []
    iid, cnt = _int(row.get("item_id")), _int(row.get("count"))
    rewards = [{"id": iid, "count": cnt}]
    if str(iid) in (config().get("buildings") or {}):
        pieces = hm.setdefault("pieces", {})
        pieces[str(iid)] = _int(pieces.get(str(iid)), 0) + cnt
        return rewards, [], [], [{"bid": iid, "level": 1,
                                  "count": _int(pieces.get(str(iid)), 0)}]
    out, res_add, bag_add = _grant(st, [(iid, cnt)], "home_sign_reward")
    return rewards, res_add, bag_add, []


def home_sign_claim(st, day: int, now: int | None = None) -> dict:
    """Claim one day of the 7-day Home Sign event."""
    now = _now() if now is None else int(now)
    day = _int(day)
    with st.lock:
        hm = garden_activity_ensure(st, now)
        if hm is None:
            return {"code": E_COND, "reason": "homeland_locked"}
        start = _int(hm.get("home_sign_start_ts"), 0)
        end = _int(hm.get("home_sign_end_ts"), 0)
        if not (start <= int(now) < end):
            return {"code": E_COND, "reason": "activity_closed"}
        if day < 1 or day > 7:
            return {"code": E_COND, "reason": "bad_day"}
        if day > _home_sign_days(hm, now):
            return {"code": E_COND, "reason": "day_locked"}
        claimed = [_int(x) for x in (hm.get("home_sign_claimed") or [])]
        if day in claimed:
            return {"code": E_COND, "reason": "already_claimed"}
        rewards, res_add, bag_add, pieces = _grant_home_sign_day(st, hm, day, now)
        if not rewards:
            return {"code": E_COND, "reason": "no_reward_config"}
        claimed.append(day)
        hm["home_sign_claimed"] = sorted(set(claimed))
        hm["last_sign_ts"] = now
        st.save()
        st.audit("home_sign_reward", category="homeland",
                 before={"day": day, "claimed": False},
                 after={"day": day, "claimed": True, "last_sign_ts": now},
                 detail={"reward": rewards, "sign_days": _home_sign_days(hm, now)})
        return {"code": 0, "rewards": rewards, "res_add": res_add, "bag_add": bag_add,
                "pieces": pieces, "sign_days": _home_sign_days(hm, now)}


def home_sign_claim_all(st, now: int | None = None) -> dict:
    """Claim every unlocked unclaimed Home Sign day in one request."""
    now = _now() if now is None else int(now)
    with st.lock:
        hm = garden_activity_ensure(st, now)
        if hm is None:
            return {"code": E_COND, "reason": "homeland_locked"}
        start = _int(hm.get("home_sign_start_ts"), 0)
        end = _int(hm.get("home_sign_end_ts"), 0)
        if not (start <= int(now) < end):
            return {"code": E_COND, "reason": "activity_closed"}
        claimed = [_int(x) for x in (hm.get("home_sign_claimed") or [])]
        days = _home_sign_days(hm, now)
        reward_map, res_map, bag_map, piece_map = {}, {}, {}, {}
        granted_days = []
        for day in range(1, days + 1):
            if day in claimed:
                continue
            rw, ra, ba, pc = _grant_home_sign_day(st, hm, day, now)
            if not rw:
                continue
            granted_days.append(day)
            claimed.append(day)
            for it in rw:
                iid = _int(it.get("id"))
                reward_map[iid] = reward_map.get(iid, 0) + _int(it.get("count"))
            for it in ra:
                iid = _int(it.get("id"))
                res_map[iid] = res_map.get(iid, 0) + _int(it.get("count"))
            for it in ba:
                iid = _int(it.get("id"))
                bag_map[iid] = bag_map.get(iid, 0) + _int(it.get("count"))
            for it in pc:
                bid = _int(it.get("bid"))
                piece_map[bid] = {"bid": bid, "level": _int(it.get("level"), 1),
                                  "count": _int(it.get("count"))}
        if not granted_days:
            return {"code": 0, "rewards": [], "days": [],
                    "res_add": [], "bag_add": [], "pieces": []}
        all_rewards = [{"id": k, "count": v} for k, v in reward_map.items()]
        res_add = [{"id": k, "count": v} for k, v in res_map.items()]
        bag_add = [{"id": k, "count": v} for k, v in bag_map.items()]
        pieces = list(piece_map.values())
        hm["home_sign_claimed"] = sorted(set(claimed))
        hm["last_sign_ts"] = now
        st.save()
        st.audit("home_sign_reward_all", category="homeland", before={},
                 after={"days": granted_days, "last_sign_ts": now},
                 detail={"rewards": all_rewards, "sign_days": days})
        return {"code": 0, "rewards": all_rewards, "days": granted_days,
                "res_add": res_add, "bag_add": bag_add, "pieces": pieces}


def _maybe_unlock_skin(st, hm: dict, item_id: int, now: int) -> dict | None:
    """First copy of a scene material (8003..8006) unlocks its scene skin at lvl 1 (estimated)."""
    sid = _scene_skin_for_item(item_id)
    if not sid:
        return None
    ws = hm.setdefault("warehouse_skins", {})
    if str(sid) in ws or st.item_count(item_id) < 1:
        return None
    st.add_item(item_id, -1)
    entry = {"id": sid, "level": 1}
    ws[str(sid)] = entry
    cur = prosperity(hm)
    if cur > _int(hm.get("max_prosperity"), 0):
        hm["max_prosperity"] = cur
    st.audit("homeland_skin_unlock", category="homeland",
             before={"skin_id": sid, "owned": False, "material": item_id},
             after={"skin_id": sid, "owned": True, "level": 1},
             detail={"consumed_item": item_id, "consumed_count": 1, "prosperity": cur,
                     "estimated": True, "ts": now})
    return entry


def open_box(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    pt = _point(req.get("point"))
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    with st.lock:
        hm = _hm(st)
        b = _by_point(hm, pt)
        if b is None:
            return {"code": E_COND, "reason": "building_not_found", "point": pt}
        if _int(b.get("bid")) != 7056:
            return {"code": E_COND, "reason": "not_treasure_box", "bid": _int(b.get("bid"))}
        lv = _int(b.get("level"), 1)
        row = _level_cfg(7056, lv) or {}
        award = [(int(a), int(cnt)) for a, cnt in (row.get("award") or []) if int(a) > 0 and int(cnt) > 0]
        if not award:
            return {"code": E_COND, "reason": "no_award"}
        pros_before = prosperity(hm)
        removed = hm["buildings"].pop(str(b["id"]), None)
        out, res_add, bag_add = _grant(st, award, "homeland_open_box")
        st.save()
        st.audit("homeland_open_box", category="homeland",
                 before={"building": dict(b), "buildings": len(hm["buildings"]) + 1,
                         "prosperity": pros_before},
                 after={"buildings": len(hm["buildings"]), "prosperity": prosperity(hm)},
                 detail={"bid": 7056, "level": lv, "award": out, "removed": bool(removed), "ts": now})
        return {"code": 0, "pushes": _reward_pushes(res_add, bag_add) + [
                    ("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm))],
                "reward": out}


def exchange_universal_piece(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    cnt = _int(req.get("count"))
    bid = _int(req.get("bid"))
    if cnt <= 0:
        return {"code": E_COND, "reason": "bad_count"}
    bcfg = _building_cfg(bid)
    sv = (bcfg or {}).get("shard_value") or []
    if not bcfg or not bcfg.get("enable_shard") or len(sv) < 2:
        return {"code": E_COND, "reason": "not_shard_building", "bid": bid}
    chip, rate = _int(sv[0]), _int(sv[1])
    if chip <= 0 or rate <= 0:
        return {"code": E_COND, "reason": "bad_shard_value", "bid": bid}
    total = cnt * rate
    with st.lock:
        hm = _hm(st)
        have = st.res(chip) if chip in experts._res_ids() else st.item_count(chip)
        if have < total:
            return {"code": E_ITEM, "reason": "chip_not_enough", "item": chip,
                    "need": total, "have": have}
        _pay(st, chip, total)
        pieces = hm.setdefault("pieces", {})
        before = _int(pieces.get(str(bid)))
        pieces[str(bid)] = before + cnt
        st.save()
        st.audit("homeland_exchange_universal_piece", category="homeland",
                 before={"bid": bid, "pieces": before, "chip": chip, "chip_count": have},
                 after={"bid": bid, "pieces": before + cnt, "chip_count": have - total},
                 detail={"count": cnt, "rate": rate, "cost_total": total, "ts": now})
        pushes = []
        if chip in experts._res_ids():
            pushes.append(("notify_resource_update", {"type": "del", "data": [{"id": chip, "count": total}]}))
        else:
            pushes.append(("notify_backpack_update", {"type": "del", "data": [{"id": chip, "count": total}]}))
        pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
        return {"code": 0, "pushes": pushes, "pieces": before + cnt, "cost_total": total}


def skin_item_exchange(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    item_id = _int(req.get("item_id"))
    cnt = _int(req.get("count"))
    if item_id <= 0 or cnt <= 0:
        return {"code": E_COND, "reason": "bad_count"}
    sid = _scene_skin_for_item(item_id)
    if not sid:
        return {"code": E_COND, "reason": "not_scene_material", "item_id": item_id}
    icfg = (config().get("items") or {}).get(str(item_id)) or {}
    sv = icfg.get("shard_value") or []
    if not sv:
        return {"code": E_COND, "reason": "no_shard_value", "item_id": item_id}
    chip, rate = _int(sv[0][0]), _int(sv[0][1])
    if chip <= 0 or rate <= 0:
        return {"code": E_COND, "reason": "bad_shard_value", "item_id": item_id}
    total = cnt * rate
    with st.lock:
        hm = _hm(st)
        have = st.res(chip) if chip in experts._res_ids() else st.item_count(chip)
        if have < total:
            return {"code": E_ITEM, "reason": "chip_not_enough", "item": chip,
                    "need": total, "have": have}
        before_item = st.item_count(item_id)
        _pay(st, chip, total)
        st.add_item(item_id, cnt)
        unlocked = None
        if str(sid) not in (hm.get("warehouse_skins") or {}):
            unlocked = _maybe_unlock_skin(st, hm, item_id, now)
        after_item = st.item_count(item_id)
        st.save()
        st.audit("homeland_skin_item_exchange", category="homeland",
                 before={"item_id": item_id, "count": before_item, "chip": chip, "chip_count": have},
                 after={"item_id": item_id, "count": after_item, "chip_count": have - total,
                        "unlocked_skin": unlocked},
                 detail={"count": cnt, "rate": rate, "cost_total": total,
                         "skin_id": sid, "ts": now})
        pushes = [("notify_backpack_update", {"type": "del", "data": [{"id": chip, "count": total}]}),
                  ("notify_backpack_update", {"type": "add", "data": [{"id": item_id, "count": cnt}]}),
                  ("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm))]
        return {"code": 0, "pushes": pushes, "unlocked_skin": unlocked, "item_count": after_item}


def _finish_skin_upgrade(st, hm: dict, ent: dict, now: int, reason: str, extra_detail: dict | None = None) -> dict:
    before_lv = _int(ent.get("level"), 1)
    ent["level"] = before_lv + 1
    ent.pop("start_time", None)
    ent.pop("end_time", None)
    cur = prosperity(hm)
    if cur > _int(hm.get("max_prosperity"), 0):
        hm["max_prosperity"] = cur
    detail = {"reason": reason, "ts": now}
    if extra_detail:
        detail.update(extra_detail)
    st.audit("homeland_skin_upgrade_finish", category="homeland",
             before={"skin_id": _int(ent.get("id")), "level": before_lv},
             after={"skin_id": _int(ent.get("id")), "level": ent["level"], "prosperity": cur},
             detail=detail)
    return {"level": ent["level"], "before_level": before_lv, "prosperity": cur}


def _consume_costs(st, pairs: list[tuple[int, int]]) -> tuple[list[dict], list[dict]]:
    """Pay cost pairs; returns (res_del, bag_del) notification lists."""
    res_del, bag_del = [], []
    for iid, cnt in pairs:
        if iid <= 0 or cnt <= 0:
            continue
        _pay(st, iid, cnt)
        if iid in experts._res_ids():
            res_del.append({"id": iid, "count": cnt})
        else:
            bag_del.append({"id": iid, "count": cnt})
    return res_del, bag_del


def _cost_pushes(res_del, bag_del) -> list:
    ps = []
    if res_del:
        ps.append(("notify_resource_update", {"type": "del", "data": res_del}))
    if bag_del:
        ps.append(("notify_backpack_update", {"type": "del", "data": bag_del}))
    return ps


def skin_upgrade(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    skin_id = _int(req.get("skin_id"))
    immediate = bool(req.get("immediate"))
    sc = _skin_cfgs().get(str(skin_id))
    if not sc:
        return {"code": E_COND, "reason": "not_skin", "skin_id": skin_id}
    with st.lock:
        hm = _hm(st)
        ent = (hm.get("warehouse_skins") or {}).get(str(skin_id))
        if not isinstance(ent, dict):
            return {"code": E_COND, "reason": "skin_not_owned", "skin_id": skin_id}
        if _int(ent.get("end_time"), 0) > 0:
            if now >= _int(ent["end_time"]):
                _finish_skin_upgrade(st, hm, ent, now, "elapsed_before_upgrade")
            else:
                return {"code": E_COND, "reason": "already_upgrading", "skin_id": skin_id,
                        "end_time": _int(ent["end_time"])}
        cur_lv = _int(ent.get("level"), 1)
        nxt = cur_lv + 1
        ncfg = (sc.get("levels") or {}).get(str(nxt))
        if not ncfg:
            return {"code": E_COND, "reason": "max_level", "skin_id": skin_id, "level": cur_lv}
        pairs = []
        syn = ncfg.get("synthesis_cost") or []
        if len(syn) >= 2:
            pairs.append((_int(syn[0]), _int(syn[1])))
        for p in (ncfg.get("upgrade_cost") or []):
            if len(p) >= 2:
                pairs.append((_int(p[0]), _int(p[1])))
        for iid, cnt in pairs:
            if not _can_pay(st, iid, cnt):
                have = st.res(iid) if iid in experts._res_ids() else st.item_count(iid)
                return {"code": E_ITEM, "reason": "cost_not_enough", "item": iid,
                        "need": cnt, "have": have}
        before_pros = prosperity(hm)
        res_del, bag_del = _consume_costs(st, pairs)
        cost_time = _int(ncfg.get("cost_time"), 0)
        pushes = _cost_pushes(res_del, bag_del)
        if immediate or cost_time <= 0:
            ent["level"] = nxt
            ent.pop("start_time", None)
            ent.pop("end_time", None)
            cur = prosperity(hm)
            if cur > _int(hm.get("max_prosperity"), 0):
                hm["max_prosperity"] = cur
            st.save()
            st.audit("homeland_skin_upgrade", category="homeland",
                     before={"skin_id": skin_id, "level": cur_lv, "prosperity": before_pros},
                     after={"skin_id": skin_id, "level": nxt, "prosperity": cur},
                     detail={"cost": pairs, "cost_time": cost_time, "immediate": True,
                             "map_index": _int(sc.get("map_index")), "ts": now})
            pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
            return {"code": 0, "pushes": pushes, "level": nxt, "start_time": now,
                    "end_time": now, "immediate": True}
        end_ts = now + cost_time
        ent["start_time"] = now
        ent["end_time"] = end_ts
        st.save()
        st.audit("homeland_skin_upgrade_start", category="homeland",
                 before={"skin_id": skin_id, "level": cur_lv, "prosperity": before_pros},
                 after={"skin_id": skin_id, "level": cur_lv, "end_time": end_ts},
                 detail={"cost": pairs, "cost_time": cost_time, "immediate": False,
                         "map_index": _int(sc.get("map_index")), "ts": now})
        pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
        return {"code": 0, "pushes": pushes, "level": cur_lv, "start_time": now, "end_time": end_ts}


def skin_speed_up(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    skin_id = _int(req.get("skin_id"))
    use_diamond = bool(req.get("use_diamond"))
    items = req.get("items") or []
    with st.lock:
        hm = _hm(st)
        ent = (hm.get("warehouse_skins") or {}).get(str(skin_id))
        if not isinstance(ent, dict):
            return {"code": E_COND, "reason": "skin_not_owned", "skin_id": skin_id}
        end_ts = _int(ent.get("end_time"), 0)
        if end_ts <= 0:
            return {"code": E_COND, "reason": "not_upgrading", "skin_id": skin_id}
        if end_ts <= now:
            fin = _finish_skin_upgrade(st, hm, ent, now, "elapsed_before_speed_up")
            st.save()
            return {"code": 0, "pushes": [("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm))],
                    "finished": True, "level": fin["level"]}
        if not use_diamond:
            if not items:
                return {"code": E_COND, "reason": "no_speedup_resource", "skin_id": skin_id}
            sp_cfg = config().get("speedup_items") or {}
            pool = []
            for it in items:
                if not isinstance(it, dict):
                    return {"code": E_COND, "reason": "bad_speedup_item", "skin_id": skin_id}
                iid, cnt = _int(it.get("id")), _int(it.get("count"))
                meta = sp_cfg.get(str(iid)) if iid > 0 else None
                if not isinstance(meta, dict) or cnt <= 0:
                    return {"code": E_COND, "reason": "unknown_speedup_item", "item": iid,
                            "skin_id": skin_id}
                have = st.item_count(iid)
                if have < cnt:
                    return {"code": E_ITEM, "reason": "speedup_item_not_enough", "item": iid,
                            "need": cnt, "have": have}
                pool.append((_int(meta.get("seconds")), iid, cnt))
            remain = end_ts - now
            used = []
            used_sec = 0
            for sec, iid, cnt in sorted(pool, key=lambda x: (x[0], x[1])):
                if sec <= 0 or used_sec >= remain:
                    continue
                need_n = min(cnt, (remain - used_sec + sec - 1) // sec)
                if need_n <= 0:
                    continue
                used.append((iid, need_n))
                used_sec += sec * need_n
            if not used:
                return {"code": E_COND, "reason": "no_speedup_item_used", "skin_id": skin_id}
            for iid, cnt in used:
                st.add_item(iid, -cnt)
            new_end = max(now, end_ts - used_sec)
            ent["end_time"] = new_end
            pushes = [("notify_backpack_update", {"type": "del",
                                                  "data": [{"id": i, "count": c} for i, c in used]})]
            meta_used = {"used_items": [{"id": i, "count": c} for i, c in used],
                         "used_seconds": used_sec, "remaining_seconds": remain,
                         "estimated": True, "speedup_items_source": "item_config use_type 3..7"}
            if new_end <= now:
                fin = _finish_skin_upgrade(st, hm, ent, now, "item_speed_up", meta_used)
                st.save()
                pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
                return {"code": 0, "pushes": pushes, "finished": True, "level": fin["level"],
                        "end_time": now, "used_items": meta_used["used_items"],
                        "used_seconds": used_sec, "give_change": []}
            cur_pros = prosperity(hm)
            if cur_pros > _int(hm.get("max_prosperity"), 0):
                hm["max_prosperity"] = cur_pros
            st.save()
            st.audit("homeland_skin_speed_up", category="homeland",
                     before={"skin_id": skin_id, "end_time": end_ts, "remaining": remain},
                     after={"skin_id": skin_id, "end_time": new_end, "remaining": new_end - now},
                     detail=dict(meta_used, finished=False, ts=now))
            pushes.append(("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm)))
            return {"code": 0, "pushes": pushes, "finished": False, "end_time": new_end,
                    "used_items": meta_used["used_items"], "used_seconds": used_sec,
                    "give_change": []}
        remain = end_ts - now
        price = float(config().get("time_convert_price") or 0.2222222222222222)
        need = max(1, int(math.ceil(remain * price)))
        if st.res(101) < need:
            return {"code": E_ITEM, "reason": "diamond_not_enough", "need": need, "have": st.res(101)}
        st.spend(101, need)
        st.note_resource_reason(101, "homeland_skin_speed_up")
        fin = _finish_skin_upgrade(st, hm, ent, now, "diamond_speed_up",
                                   {"diamonds": need, "remaining_seconds": remain, "price": price})
        st.save()
        pushes = [("notify_resource_update", {"type": "del", "data": [{"id": 101, "count": need}]}),
                  ("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm))]
        return {"code": 0, "pushes": pushes, "finished": True, "level": fin["level"],
                "diamonds": need, "remaining_seconds": remain}


@features.handler("req_homeland_set_skin")
def h_set_skin(srv, conn, req):
    req = req or {}
    now = _now()
    map_index = _int(req.get("scene_id"))
    skin_id = _int(req.get("skin_id"))
    st = srv.state
    with st.lock:
        hm = _hm(st)
        ensure_state(st, now)
        sc = _scene_cfg().get(str(skin_id))
        if not sc or _int(sc.get("map_index")) != map_index:
            return ok(code=E_COND)
        if not sc.get("is_default"):
            ent = (hm.get("warehouse_skins") or {}).get(str(skin_id))
            if not isinstance(ent, dict) or _int(ent.get("level"), 0) <= 0:
                return ok(code=E_COND)
        prev = _int((hm.get("skins") or {}).get(str(map_index)), 0)
        hm.setdefault("skins", {})[str(map_index)] = skin_id
        st.save()
        st.audit("homeland_set_skin", category="homeland",
                 before={"map_index": map_index, "skin_id": prev},
                 after={"map_index": map_index, "skin_id": skin_id},
                 detail={"is_default": bool(sc.get("is_default")),
                         "owned": bool(sc.get("is_default")) or str(skin_id) in (hm.get("warehouse_skins") or {}),
                         "ts": now})
    return ok(code=0)


@features.handler("req_homeland_open_box")
def h_open_box(srv, conn, req):
    res = open_box(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_exchange_universal_piece")
def h_exchange_piece(srv, conn, req):
    res = exchange_universal_piece(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_skin_item_exchange")
def h_skin_item_exchange(srv, conn, req):
    res = skin_item_exchange(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_skin_upgrade")
def h_skin_upgrade(srv, conn, req):
    res = skin_upgrade(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0, start_time=_int(res.get("start_time")), end_time=_int(res.get("end_time")))


@features.handler("req_homeland_skin_upgrade_speed_up")
def h_skin_speed_up(srv, conn, req):
    res = skin_speed_up(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    if res.get("end_time"):
        gc = res.get("give_change") or []
        return ok(code=0, end_time=_int(res["end_time"]),
                  give_change=[{"k": _int(a), "v": _int(b)} for a, b in gc])
    return ok(code=0)


# ---------------------------------------------------------------------------
# logging cabin (7001) + sawmill / timbermill (7082) + NPC wood
# ---------------------------------------------------------------------------

E_SAVE_WOOD = 15031       # err_homeland_save_npc_wood_value_error
E_CABIN_MISSING = 15032   # err_homeland_no_find_logging_cabin
E_NPC_WOOD = 15011        # err_homeland_npc_no_enough_wood
E_SITE_EMPTY = 15048      # err_homeland_logging_site_no_coin_can_take
E_HAVE_SITE = 15049       # err_homeland_have_logging_site


def _new_cabin_state(now: int) -> dict:
    return {"cur_value": 0, "npc_wood": {}, "npc_ts": {}, "known_npcs": [], "last_prod_ts": int(now)}


def _new_site_state(now: int) -> dict:
    return {"cur_value": 0, "frac": 0.0, "workers": {}, "last_ts": int(now)}


def _norm_cabin_state(lc: dict, now: int) -> dict:
    lc = lc if isinstance(lc, dict) else {}
    npc_wood = {}
    for k, v in (lc.get("npc_wood") or {}).items() if isinstance(lc.get("npc_wood"), dict) else []:
        val = _int(v)
        if val > 0:
            npc_wood[str(_int(k))] = val
    npc_ts = {}
    for k, v in (lc.get("npc_ts") or {}).items() if isinstance(lc.get("npc_ts"), dict) else []:
        tv = _int(v)
        if tv > 0:
            npc_ts[str(_int(k))] = tv
    return {
        "cur_value": max(0, _int(lc.get("cur_value"), 0)),
        "npc_wood": npc_wood,
        "npc_ts": npc_ts,
        "known_npcs": sorted({_int(x) for x in (lc.get("known_npcs") or []) if _int(x) > 0}),
        "last_prod_ts": _int(lc.get("last_prod_ts"), now) or now,
    }


def _norm_site_state(ls: dict, now: int) -> dict:
    ls = ls if isinstance(ls, dict) else {}
    workers = {}
    for k, v in (ls.get("workers") or {}).items() if isinstance(ls.get("workers"), dict) else []:
        nid = _int(k)
        if nid > 0:
            workers[str(nid)] = max(0, _int(v, now)) or now
    return {
        "cur_value": max(0, _int(ls.get("cur_value"), 0)),
        "frac": max(0.0, float(ls.get("frac") or 0.0)),
        "workers": workers,
        "last_ts": _int(ls.get("last_ts"), now) or now,
    }


def settle_logging(hm: dict, now: int) -> bool:
    """Accrue server-side lumber-camp wood (offline rate) and sawmill coins (cap)."""
    now = int(now)
    changed = False
    rules = _rules()
    off = _int(rules.get("off_line_value"), 5000)
    coin_speed = _int(rules.get("garden_coin_speed"), 40)
    for b in (hm.get("buildings") or {}).values():
        if not isinstance(b, dict):
            continue
        bid = _int(b.get("bid"))
        lv = max(1, _int(b.get("level"), 1))
        row = _level_cfg(bid, lv) or {}
        if bid == 7001:
            lc = _norm_cabin_state(b.get("log_cabin") or {}, now)
            b["log_cabin"] = lc
            last = _int(lc.get("last_prod_ts"), now)
            if now > last:
                if not hm.get("fell_all_tree"):
                    rate = _int(row.get("npc_num"), 1) * _int(row.get("npc_chop_speed"), 6) * off / 10000.0
                    cap = _int(row.get("build_max_weights"), 0)
                    gain = int((now - last) * rate)
                    if gain > 0 and cap > 0:
                        new = min(cap, _int(lc.get("cur_value"), 0) + gain)
                        if new != _int(lc.get("cur_value"), 0):
                            lc["cur_value"] = new
                            changed = True
                lc["last_prod_ts"] = now
                changed = True
        elif bid == 7082:
            ls = _norm_site_state(b.get("log_site") or {}, now)
            b["log_site"] = ls
            last = _int(ls.get("last_ts"), now)
            if now > last:
                nworkers = len(ls.get("workers") or {})
                if nworkers > 0:
                    cap = _int(row.get("store_limit"), 0) or _int(_building_cfg(7082).get("build_store_limit"), 2000)
                    raw = _int(ls.get("cur_value"), 0) + float(ls.get("frac") or 0.0) + nworkers * (coin_speed / 3600.0) * (now - last)
                    if raw >= cap:
                        new, frac = cap, 0.0
                    else:
                        new = int(raw)
                        frac = float(raw - new)
                    if new != _int(ls.get("cur_value"), 0) or abs(frac - float(ls.get("frac") or 0.0)) > 1e-9:
                        ls["cur_value"] = new
                        ls["frac"] = frac
                        changed = True
                ls["last_ts"] = now
                changed = True
    return changed


def _cabins(hm: dict) -> list[dict]:
    return [b for b in (hm.get("buildings") or {}).values()
            if isinstance(b, dict) and _int(b.get("bid")) == 7001]


def _nearest_cabin(hm: dict, pt: dict) -> dict | None:
    cs = _cabins(hm)
    if not cs:
        return None
    return min(cs, key=lambda b: abs(_int(b["point"]["x"]) - pt["x"]) + abs(_int(b["point"]["y"]) - pt["y"]))


def save_npc_wood(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    pt = _point(req.get("point"))
    npc_id = _int(req.get("npc_id"))
    value = _int(req.get("value"))
    if pt is None or npc_id <= 0:
        return {"code": E_SAVE_WOOD, "reason": "bad_request"}
    with st.lock:
        hm = _hm(st)
        settle_logging(hm, now)
        if hm.get("fell_all_tree"):
            return {"code": E_COND, "reason": "trees_cleared"}
        cabin = _nearest_cabin(hm, pt)
        if cabin is None:
            return {"code": E_CABIN_MISSING, "reason": "no_logging_cabin"}
        row = _level_cfg(7001, _int(cabin.get("level"), 1)) or {}
        maxw = _int(row.get("npc_max_weights"), 360)
        chop = max(1, _int(row.get("npc_chop_speed"), 6))
        lc = cabin.setdefault("log_cabin", _new_cabin_state(now))
        lc = _norm_cabin_state(lc, now)
        cabin["log_cabin"] = lc
        carried = _int(lc["npc_wood"].get(str(npc_id)), 0)
        if value <= 0 or value > maxw or carried + value > maxw:
            return {"code": E_SAVE_WOOD, "reason": "value_error", "value": value,
                    "carried": carried, "max": maxw}
        last_ts = _int(lc["npc_ts"].get(str(npc_id)), 0)
        wait = max(1, value // chop)
        if last_ts > 0 and now - last_ts < wait:
            return {"code": E_SAVE_WOOD, "reason": "rate_limit", "wait": wait,
                    "elapsed": now - last_ts}
        tree = _tree_at(hm, pt, True)
        if tree.get("felled"):
            return {"code": E_COND, "reason": "tree_felled", "tree_index": _int(tree.get("index"))}
        new_carried = carried + value
        lc["npc_wood"][str(npc_id)] = new_carried
        lc["npc_ts"][str(npc_id)] = now
        new_npc = npc_id not in lc["known_npcs"]
        if new_npc:
            lc["known_npcs"].append(npc_id)
            lc["known_npcs"].sort()
        tv_before = _int(tree.get("value"), 0)
        tree["value"] = tv_before + value
        fell_res = {"felled": False, "chest_id": 0}
        all_felled_now = False
        if _int(tree["value"]) >= _int(tree.get("life"), 1):
            fell_res = _fell_tree(st, hm, tree, now)
            if _all_trees_felled(hm) and not hm.get("fell_all_tree"):
                hm["fell_all_tree"] = True
                all_felled_now = True
                st.audit("homeland_all_trees_felled", category="homeland",
                         before={"fell_all_tree": False},
                         after={"fell_all_tree": True, "trees": len(hm.get("trees") or {})},
                         detail={"ts": now})
        st.save()
        st.audit("homeland_save_npc_wood", category="homeland",
                 before={"cabin_id": _int(cabin["id"]), "npc_id": npc_id, "carried": carried,
                         "tree_value": tv_before},
                 after={"cabin_id": _int(cabin["id"]), "npc_id": npc_id, "carried": new_carried,
                        "tree_value": _int(tree["value"]), "tree_felled": bool(tree.get("felled")),
                        "chest_building_id": _int(fell_res.get("chest_id"), 0)},
                 detail={"value": value, "tree_point": pt, "max": maxw, "rate_limit_s": wait,
                         "tree_index": _int(tree.get("index")), "tree_level": _int(tree.get("level")),
                         "tree_life": _int(tree.get("life")), "felled": bool(fell_res.get("felled")),
                         "chest_building_id": _int(fell_res.get("chest_id"), 0),
                         "all_trees_felled": all_felled_now, "ts": now})
        pushes = []
        if new_npc:
            pushes.append(("notify_homeland_logging_cabin_add_npc",
                           {"add_npc_ids": [npc_id], "point": dict(cabin["point"])}))
        return {"code": 0, "pushes": pushes, "carried": new_carried, "cabin_id": _int(cabin["id"]),
                "tree_felled": bool(fell_res.get("felled")),
                "chest_building_id": _int(fell_res.get("chest_id"), 0),
                "tree_value": _int(tree["value"]), "tree_life": _int(tree.get("life"))}


def commit_npc_wood(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    npc_id = _int(req.get("npc_id"))
    if npc_id <= 0:
        return {"code": E_NPC_WOOD, "reason": "npc_no_wood"}
    with st.lock:
        hm = _hm(st)
        settle_logging(hm, now)
        cabin = None
        for b in _cabins(hm):
            lc = b.get("log_cabin") or {}
            if str(npc_id) in (lc.get("npc_wood") or {}):
                cabin = b
                break
        if cabin is None:
            if not _cabins(hm):
                return {"code": E_CABIN_MISSING, "reason": "no_logging_cabin"}
            return {"code": E_NPC_WOOD, "reason": "npc_no_wood", "npc_id": npc_id}
        lc = _norm_cabin_state(cabin.get("log_cabin") or {}, now)
        cabin["log_cabin"] = lc
        val = _int(lc["npc_wood"].pop(str(npc_id), 0))
        if val <= 0:
            return {"code": E_NPC_WOOD, "reason": "npc_no_wood", "npc_id": npc_id}
        row = _level_cfg(7001, _int(cabin.get("level"), 1)) or {}
        cap = _int(row.get("build_max_weights"), 64800)
        cur = _int(lc.get("cur_value"), 0)
        new = min(cap, cur + val)
        overflow = cur + val - new
        lc["cur_value"] = new
        if overflow > 0:
            lc["npc_wood"][str(npc_id)] = overflow
        st.save()
        st.audit("homeland_commit_npc_wood", category="homeland",
                 before={"cabin_id": _int(cabin["id"]), "npc_id": npc_id, "cur_value": cur,
                         "npc_carried": val},
                 after={"cabin_id": _int(cabin["id"]), "cur_value": new, "npc_carried": overflow},
                 detail={"delivered": val - overflow, "overflow_kept": overflow, "cap": cap, "ts": now})
        return {"code": 0, "total_value": new, "delivered": val - overflow, "overflow": overflow}


def take_logging_cabin_tree(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    pt = _point((req or {}).get("point"))
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    with st.lock:
        hm = _hm(st)
        settle_logging(hm, now)
        b = _by_point(hm, pt)
        if b is None or _int(b.get("bid")) != 7001:
            return {"code": E_CABIN_MISSING, "reason": "no_logging_cabin"}
        lc = _norm_cabin_state(b.get("log_cabin") or {}, now)
        b["log_cabin"] = lc
        wood = _int(lc.get("cur_value"), 0)
        need = max(1, _int(((_rules().get("wood_value") or [720, 1])[0]), 720))
        if wood < need:
            return {"code": E_NPC_WOOD, "reason": "wood_below_threshold", "cur_value": wood, "need": need}
        coins = wood // need
        rem = wood % need
        before_coins = _int(hm.get("coins"), 0)
        lc["cur_value"] = rem
        hm["coins"] = before_coins + coins
        cur_pros = prosperity(hm)
        if cur_pros > _int(hm.get("max_prosperity"), 0):
            hm["max_prosperity"] = cur_pros
        st.save()
        st.audit("homeland_take_logging_cabin_tree", category="homeland",
                 before={"cabin_id": _int(b["id"]), "wood": wood, "coins": before_coins},
                 after={"cabin_id": _int(b["id"]), "wood": rem, "coins": hm["coins"]},
                 detail={"coin_count": coins, "wood_per_coin": need, "ts": now})
        return {"code": 0, "cur_value": rem, "coin_count": coins}


def take_logging_site(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        hm = _hm(st)
        if not hm.get("fell_all_tree"):
            return {"code": E_COND, "reason": "trees_not_cleared"}
        if any(_int(b.get("bid")) == 7082 for b in (hm.get("buildings") or {}).values()
               if isinstance(b, dict)) or _int((hm.get("pieces") or {}).get("7082")) > 0:
            return {"code": E_HAVE_SITE, "reason": "have_logging_site"}
        pieces = hm.setdefault("pieces", {})
        pieces["7082"] = 1
        st.save()
        st.audit("homeland_take_logging_site", category="homeland",
                 before={"sawmill_pieces": 0, "fell_all_tree": True},
                 after={"sawmill_pieces": 1, "fell_all_tree": True},
                 detail={"bid": 7082, "source": "all_trees_cleared", "ts": now})
        return {"code": 0, "pushes": [("notify_homeland_warehouse_item_update", _warehouse_update_payload(st, hm))]}


def logging_site_npc_opt(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    req = req or {}
    pt = _point(req.get("point"))
    npc_id = _int(req.get("npc_id"))
    opt_type = _int(req.get("opt_type"))
    if pt is None or npc_id <= 0 or opt_type not in (1, 2):
        return {"code": E_COND, "reason": "bad_request"}
    with st.lock:
        hm = _hm(st)
        settle_logging(hm, now)
        b = _by_point(hm, pt)
        if b is None or _int(b.get("bid")) != 7082:
            return {"code": E_COND, "reason": "logging_site_not_found"}
        ls = _norm_site_state(b.get("log_site") or {}, now)
        b["log_site"] = ls
        workers = ls["workers"]
        if opt_type == 1:
            row = _level_cfg(7082, _int(b.get("level"), 1)) or {}
            cap = _int(row.get("store_limit"), 0) or 2000
            if str(npc_id) not in workers and len(workers) >= 4:
                return {"code": E_COND, "reason": "workers_full", "max": 4}
            before_n = len(workers)
            workers[str(npc_id)] = now
            st.save()
            st.audit("homeland_logging_site_start_work", category="homeland",
                     before={"site_id": _int(b["id"]), "workers": before_n},
                     after={"site_id": _int(b["id"]), "workers": len(workers)},
                     detail={"npc_id": npc_id, "begin_time": now, "max_workers": 4,
                             "store_limit": cap, "ts": now})
            return {"code": 0, "npc_info": {"id": npc_id, "begin_time": now},
                    "workers": len(workers)}
        if str(npc_id) not in workers:
            return {"code": E_COND, "reason": "npc_not_working", "npc_id": npc_id}
        before_n = len(workers)
        workers.pop(str(npc_id), None)
        cur = _int(ls.get("cur_value"), 0)
        st.save()
        st.audit("homeland_logging_site_stop_work", category="homeland",
                 before={"site_id": _int(b["id"]), "workers": before_n},
                 after={"site_id": _int(b["id"]), "workers": len(workers), "cur_value": cur},
                 detail={"npc_id": npc_id, "cur_value": cur, "ts": now})
        return {"code": 0, "cur_value": cur, "workers": len(workers)}


def take_logging_site_coin(st, req: dict, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    pt = _point((req or {}).get("point"))
    if pt is None:
        return {"code": E_COND, "reason": "bad_point"}
    with st.lock:
        hm = _hm(st)
        settle_logging(hm, now)
        b = _by_point(hm, pt)
        if b is None or _int(b.get("bid")) != 7082:
            return {"code": E_COND, "reason": "logging_site_not_found"}
        ls = _norm_site_state(b.get("log_site") or {}, now)
        b["log_site"] = ls
        cur = _int(ls.get("cur_value"), 0)
        if cur <= 0:
            return {"code": E_SITE_EMPTY, "reason": "no_coin_can_take"}
        before_coins = _int(hm.get("coins"), 0)
        hm["coins"] = before_coins + cur
        ls["cur_value"] = 0
        ls["frac"] = 0.0
        ls["last_ts"] = now
        workers = ls["workers"]
        for nid in list(workers.keys()):
            workers[nid] = now
        cur_pros = prosperity(hm)
        if cur_pros > _int(hm.get("max_prosperity"), 0):
            hm["max_prosperity"] = cur_pros
        st.save()
        st.audit("homeland_take_logging_site_coin", category="homeland",
                 before={"site_id": _int(b["id"]), "cur_value": cur, "coins": before_coins},
                 after={"site_id": _int(b["id"]), "cur_value": 0, "coins": hm["coins"]},
                 detail={"coin_count": cur, "workers": len(workers), "ts": now})
        infos = [{"id": _int(nid), "begin_time": now}
                 for nid in sorted(workers.keys(), key=lambda x: _int(x))]
        return {"code": 0, "coin_count": cur, "npc_infos": infos}


@features.handler("req_homeland_save_npc_wood")
def h_save_npc_wood(srv, conn, req):
    res = save_npc_wood(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_commit_npc_wood")
def h_commit_npc_wood(srv, conn, req):
    res = commit_npc_wood(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    return ok(code=0, total_value=_int(res.get("total_value")))


@features.handler("req_homeland_take_logging_cabin_tree")
def h_take_cabin_tree(srv, conn, req):
    res = take_logging_cabin_tree(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    return ok(code=0, cur_value=_int(res.get("cur_value")), coin_count=_int(res.get("coin_count")))


@features.handler("req_homeland_take_logging_site")
def h_take_logging_site(srv, conn, req):
    res = take_logging_site(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    _flush(srv, conn, res.get("pushes"))
    return ok(code=0)


@features.handler("req_homeland_logging_site_npc_opt")
def h_logging_site_npc_opt(srv, conn, req):
    now = _now()
    res = logging_site_npc_opt(srv.state, req or {}, now)
    if res["code"] != 0:
        return ok(code=res["code"])
    req2 = req or {}
    if _int(req2.get("opt_type")) == 1 and res.get("npc_info"):
        ni = res["npc_info"]
        pt = _point(req2.get("point"))
        b = _by_point(_hm(srv.state), pt) if pt else None
        hm = _hm(srv.state)
        if b is not None:
            ls = b.get("log_site") or {}
            payload = {"point": pt, "cur_value": _int(ls.get("cur_value"), 0),
                       "npc_infos": [{"id": _int(k), "begin_time": _int(v)}
                                     for k, v in sorted((ls.get("workers") or {}).items(),
                                                        key=lambda kv: _int(kv[0]))]}
            push(srv, conn, "notify_homeland_logging_site_update_info", payload)
        return ok(code=0, npc_info=ni)
    return ok(code=0, cur_value=_int(res.get("cur_value")))


@features.handler("req_homeland_take_logging_site_coin")
def h_take_logging_site_coin(srv, conn, req):
    res = take_logging_site_coin(srv.state, req or {})
    if res["code"] != 0:
        return ok(code=res["code"])
    return ok(code=0, coin_count=_int(res.get("coin_count")), npc_infos=res.get("npc_infos") or [])



# --- cheat handlers (test/admin only) --------------------------------------

@features.handler("req_cheat_unlock_homeland")
def h_cheat_unlock(srv, conn, req):
    st = srv.state
    with st.lock:
        _hm(st)["unlocked"] = True
        st.save()
    return ok(code=0)


@features.handler("req_cheat_homeland_add_building")
def h_cheat_add(srv, conn, req):
    req = req or {}
    bid = _int(req.get("bid"), 7000)
    lv = max(1, _int(req.get("level"), 1))
    cnt = max(1, _int(req.get("count"), 1))
    row = _level_cfg(bid, lv)
    if row is None:
        return ok(code=E_COND)
    st = srv.state
    with st.lock:
        hm = _hm(st)
        added = 0
        for i in range(cnt):
            pt = None
            for k in range(0, 300):
                cand = {"x": 500 + i, "y": 500 + k}
                if _by_point(hm, cand) is None:
                    pt = cand
                    break
            if pt is None:
                break
            nid = _int(hm.get("next_id"), 1)
            hm["buildings"][str(nid)] = {"id": nid, "bid": bid, "level": lv, "point": pt, "toward": 0}
            hm["next_id"] = nid + 1
            added += 1
        if added:
            st.save()
            st.audit("homeland_cheat_add_building", category="homeland",
                     before={"count": len(hm["buildings"]) - added},
                     after={"count": len(hm["buildings"]), "prosperity": prosperity(hm)},
                     detail={"bid": bid, "level": lv, "added": added})
    return ok(code=0)


@features.handler("req_cheat_get_homeland_all_tree_info")
def h_cheat_all_tree_info(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = _hm(st)
        trees = sorted((hm.get("trees") or {}).values(), key=lambda t: _int(t.get("index")))
        infos = [{"point": {"x": _int(t["x"]), "y": _int(t["y"])},
                  "level": _int(t.get("level"), 1), "index": _int(t.get("index")),
                  "value": _int(t.get("value"))} for t in trees if isinstance(t, dict)]
    return ok(code=0, tree_infos=infos)


@features.handler("req_cheat_homeland_fell_all_tree")
def h_cheat_fell_all(srv, conn, req):
    st = srv.state
    now = _now()
    with st.lock:
        hm = _hm(st)
        for t in (hm.get("trees") or {}).values():
            if isinstance(t, dict) and not t.get("felled"):
                t["felled"] = True
                t["value"] = _int(t.get("life"), 0)
                t["fell_ts"] = now
        hm["fell_all_tree"] = True
        st.save()
    return ok(code=0)


@features.handler("req_cheat_homeland_set_fell_tree_check", "req_cheat_homeland_recovery_all_building")
def h_cheat_misc(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = _hm(st)
        hm["fell_all_tree"] = True
        if True:
            # recovery_all_building: restore every recovered building at free points
            recs = hm.get("recovered") or []
            restored = 0
            for r in list(recs):
                pt = _point(r.get("point")) or {"x": 0, "y": 0}
                if _by_point(hm, pt) is not None:
                    pt = {"x": 700 + restored, "y": 700}
                if _level_cfg(_int(r.get("bid")), _int(r.get("level"), 1)) is None:
                    continue
                nid = _int(hm.get("next_id"), 1)
                hm["buildings"][str(nid)] = {"id": nid, "bid": _int(r.get("bid")), "level": max(1, _int(r.get("level"), 1)),
                                              "point": pt, "toward": _int(r.get("toward"))}
                hm["next_id"] = nid + 1
                recs.remove(r)
                restored += 1
        st.save()
    return ok(code=0)


@features.handler("req_cheat_homeland_like_add_value")
def h_cheat_like(srv, conn, req):
    st = srv.state
    with st.lock:
        hm = _hm(st)
        hm["like_count"] = _int(hm.get("like_count")) + 10
        st.save()
    return ok(code=0)


_ = (MOCK_UID, MOCK_AID)
