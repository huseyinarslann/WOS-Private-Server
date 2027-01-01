"""Tundra Trek / Frontier Trek (client ExpertTravel system) - core.

Config: tools/expert_config.json["travel"] from client v1.35.46:
  expert_travel (normal 7000/3000 rates; costs 278x1 / 570310x1),
  normal_travel_resource (supplies: initial 30, +20/day at reset up to 100,
  manual +10 at 08:00/20:00 UTC, 4 gem buys x1000 for +5, newbie_expert 7001,
  auto_unlock 50, afk_unlock 100),
  expert_event 560, expert_segment 2412, segment_reward_group 102.

Implemented (real protocol):
  * notify_travel_info init, req_travel_info, req_travel_recv_energy,
    req_travel_buy_energy, req_travel_choice_expert
  * req_normal_travel (Tundra Trek): 1 Tundra Supply; first meet forces
    newbie_expert 7001; afterwards Tundra regular rate 7000 / expert rate 3000
    from expert_travel[1]; expert pool returns a met expert's next story event
    (50% estimated split) or a weighted type-1 expert event (rate field)
  * req_expert_travel (Frontier Trek): 1 x 570310; requires assigned known
    expert; returns next uncompleted story-progress event, else a weighted
    type-1 event for that expert
  * req_travel_finish_segment: strict current-segment/option validation,
    optional button cost, exact reward group (normal_reward_2/normal_reward
    and normal_impress from segment_reward_group) granted once, affinity via
    experts.add_travel_affinity (unlocks at 1000), event advance/finish,
    total_travel_cnt, per-event records
  * req_travel_record, req_travel_expert_memory, req_expert_travel_afk /
    normal / cancel -> 3503 (AFK/idle hooks and mini-games not implemented),
    req_travel_submit_checkpoint -> 3503.

Only dialogue-only events (every listed segment sp_games empty or Dialog=99)
are selected. Optional button branch targets (button_segment*) are not
followed; finishing the listed segment sequence ends the event. Segment costs
are charged when the chosen option carries button_cost*.

Documented limits:
  * Tundra expert-pool story vs type-1 split (50/50) is an estimate; regular
    vs expert category uses config expert_travel[1] rates (7000/3000).
  * Mini-games, AFK/idle hook, Endless Wayfarer pass, trek achievements and
    sp_trigger special event 7000103 at 60 travels are not implemented.
  * sp_reward/sp_impress equal normal_* for all 102 groups in this client build.
"""
from __future__ import annotations

import json
import math
import os
import random
import time
from pathlib import Path

import features
import experts
from features import ok, push

_CFG = None
_RNG = random.Random()
RES_ENERGY = 278
ITEM_FRONTIER = 570310
TT_NORMAL = 1
TT_EXPERT = 2
E_RECORD_PAGE = 40


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "expert_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8")).get("travel") or {}
        except Exception as e:  # noqa: BLE001
            print("[travel] config load failed: %r" % (e,), flush=True)
            _CFG = {}
    return _CFG


# Natural-start Tundra/Frontier Trek (client ExpertTravel system):
#   * ExpertTravelHelper.CheckTravelIsUnLock = UnlockHelper.CheckIsUnlock(
#     UnlockDefine.ModuleID.ExpertTravel = 44) -> unlock_module_config[44]
#     condition = BattleFieldDay >= 114 + Furnace (Stove) >= 25.
#       BattleFieldDay == 1-based server open day (UTC midnight anchor).
#   * ExpertTravelHelper.CheckIsUnLockExpertTravelModule additionally requires
#     guide ExpertTravel_Game_First (400039) step >= 1.
# Legacy fixtures stay unrestricted.
TRAVEL_GUIDE_ID = 400039


def natural_unlocked(data: dict, now: int | None = None) -> bool:
    if not data.get("natural_start"):
        return True
    try:
        import unlock_module as _um
        entry = (_um.config().get("modules") or {}).get("44")
        if not isinstance(entry, dict):
            return False
        if not _um.conditions_met(data, entry, int(now or time.time())):
            return False
        return _um.guide_step(data, TRAVEL_GUIDE_ID) >= 1
    except Exception as e:  # noqa: BLE001
        print("[travel gate] failed: %r" % (e,), flush=True)
        return False


def _events() -> dict:
    return config().get("events") or {}


def _segments() -> dict:
    return config().get("segments") or {}


def _reward_groups() -> dict:
    return config().get("reward_groups") or {}


def _energy_cfg() -> dict:
    return config().get("energy") or {}


def _type_cfg(tt: int) -> dict:
    return (config().get("types") or {}).get(str(int(tt))) or {}


def _now() -> int:
    return int(time.time())


def _day(ts) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(ts or 0)))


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


def _res_ids() -> set[int]:
    return set(int(x) for x in (experts.config().get("resource_ids") or []))


def _manual_point(now: int) -> int:
    """Most recent manual supply claim time point before/equal now (UTC)."""
    clocks = [int(h) for h in (_energy_cfg().get("manual_recover_clock") or [8, 20])]
    day_start = int(now) - (int(now) % 86400)
    cands = [day_start + h * 3600 for h in clocks]
    past = [c for c in cands if c <= int(now)]
    if past:
        return max(past)
    return max(cands) - 86400


def _sorted_events() -> list[dict]:
    evs = _events()
    return [evs[k] for k in sorted(evs, key=lambda x: int(x))]


def _simple_event_ids() -> set[int]:
    return set(int(x) for x in (config().get("simple_event_ids") or []))


def _adventure_event_ids() -> set[int]:
    return set(int(x) for x in (config().get("adventure_event_ids") or []))


def _minigame_event_ids() -> set[int]:
    ids = set(int(x) for x in (config().get("minigame_event_ids") or []))
    return ids or _adventure_event_ids()


def _selectable_event_ids() -> set[int]:
    """Dialogue-only events + (default) mini-game events with server checkpoint
    support (Adventure, Cooking, Punch, Festival/Normal Turntable).
    WOS_TRAVEL_ADVENTURE_EVENTS=0 restricts to the dialogue-only pool."""
    base = _simple_event_ids()
    if os.environ.get("WOS_TRAVEL_ADVENTURE_EVENTS", "1") == "0":
        return base
    return base | _minigame_event_ids()


def set_rng(rng: random.Random) -> None:
    """Test hook: replace the default RNG."""
    global _RNG
    _RNG = rng


# ---------------------------------------------------------------------------
# state / energy
# ---------------------------------------------------------------------------

def _root(data: dict) -> dict:
    root = data.get("travel")
    if not isinstance(root, dict):
        root = {}
        data["travel"] = root
    return root


def _sync_energy_res(st, energy: int) -> None:
    st.data.setdefault("resources", {})[str(RES_ENERGY)] = int(energy)


def _ensure_locked(st, now: int, audit: bool = True) -> bool:
    cfg = config()
    ecfg = _energy_cfg()
    data = st.data
    changed = False
    root = data.get("travel")
    if not isinstance(root, dict):
        root = {}
        data["travel"] = root
        changed = True
    today = _day(now)
    if not root.get("initialized"):
        root.clear()
        init_energy = _int(ecfg.get("unlock_resource"), 30)
        root.update({
            "initialized": True,
            "energy": init_energy,
            "recv_ts": 0,
            "buy_cnt": 0,
            "buy_day": today,
            "total_travel_cnt": 0,
            "cur_expert_id": 0,
            "normal_event": None,
            "expert_event": None,
            "met_experts": [],
            "story_done": {},
            "sp_trigger_done": [],
            "records": [],
            "next_record_idx": 1,
            "last_auto_day": today,
        })
        _sync_energy_res(st, init_energy)
        changed = True
        if audit:
            st.audit("travel_init", category="travel", after={"energy": init_energy},
                     detail={"unlock_resource": init_energy})
    defaults = {
        "energy": 0, "recv_ts": 0, "buy_cnt": 0, "buy_day": today, "total_travel_cnt": 0,
        "cur_expert_id": 0, "normal_event": None, "expert_event": None,
        "met_experts": [], "story_done": {}, "sp_trigger_done": [], "records": [],
        "next_record_idx": 1, "last_auto_day": today,
    }
    for k, dv in defaults.items():
        if k not in root:
            root[k] = dv
            changed = True
    if not isinstance(root.get("records"), list):
        root["records"] = []
        changed = True
    if not isinstance(root.get("story_done"), dict):
        root["story_done"] = {}
        changed = True
    if not isinstance(root.get("met_experts"), list):
        root["met_experts"] = []
        changed = True
    if not isinstance(root.get("sp_trigger_done"), list):
        root["sp_trigger_done"] = []
        changed = True
    root["sp_trigger_done"] = sorted({_int(x) for x in root["sp_trigger_done"] if _int(x) > 0})
    root["met_experts"] = sorted({_int(x) for x in root["met_experts"] if _int(x) > 0})
    # migrate earlier segment_idx event shape (if any) to the queue/branch shape
    for key in ("normal_event", "expert_event"):
        ev = root.get(key)
        if isinstance(ev, dict) and _int(ev.get("event_id")) > 0 and "queue" not in ev:
            ev_cfg = _events().get(str(_int(ev.get("event_id")))) or {}
            seg_ids = [_int(x) for x in (ev_cfg.get("segments") or [])]
            idx = max(1, _int(ev.get("segment_idx"), 1))
            done_map = ev.get("completed") if isinstance(ev.get("completed"), dict) else {}
            rows = []
            for sid in seg_ids[:idx - 1]:
                row = {"id": sid}
                meta = done_map.get(str(sid))
                if isinstance(meta, dict):
                    row.update(meta)
                rows.append(row)
            ev["completed_rows"] = rows
            ev["queue"] = seg_ids[idx - 1:]
            ev.pop("completed", None)
            ev.pop("segment_idx", None)
            changed = True
    # resources[278] mirrors travel energy (NormalExpertTravelCoin)
    if st.res(RES_ENERGY) != _int(root.get("energy")):
        _sync_energy_res(st, _int(root.get("energy")))
        changed = True
    # daily resets
    if root.get("buy_day") != today:
        root["buy_day"] = today
        root["buy_cnt"] = 0
        changed = True
    if root.get("last_auto_day") != today:
        before = _int(root.get("energy"))
        limit = _int(ecfg.get("limit"), 100)
        add = 0
        if before < limit:
            add = min(_int(ecfg.get("auto_recover_num"), 20), limit - before)
            root["energy"] = before + add
            _sync_energy_res(st, root["energy"])
            st.note_resource_reason(RES_ENERGY, "travel_daily_energy")
        root["last_auto_day"] = today
        changed = True
        if audit:
            st.audit("travel_daily_energy", category="travel",
                     before={"energy": before}, after={"energy": _int(root.get("energy")), "day": today},
                     detail={"add": add, "limit": limit})
    return changed


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        ch = _ensure_locked(st, now)
        root = _root(st.data)
        if _afk_state(root):
            adv = _advance_afk_locked(st, root, now, offline=True)
            if adv.get("steps") or adv.get("final"):
                ch = True
            if adv.get("final"):
                root["afk_login_payload"] = adv["final"]
                ch = True
        root = _root(st.data)
        try:
            import travel_achievements as _ta
            had = "expert_encounter_cnt" in root
            _ta._expert_encounters(st.data)
            if not had and "expert_encounter_cnt" in root:
                ch = True
        except Exception:  # noqa: BLE001
            pass
        if ch:
            st.save()
    return ch


def login_pushes(data: dict) -> list[tuple[str, dict]]:
    """Pending login-time travel pushes (AFK result settled during offline ensure)."""
    root = _root(data)
    payload = root.pop("afk_login_payload", None)
    if isinstance(payload, dict):
        return [("notify_travel_afk_info", payload)]
    return []


def _active_types(root: dict) -> list[int]:
    out = []
    if isinstance(root.get("normal_event"), dict):
        out.append(TT_NORMAL)
    if isinstance(root.get("expert_event"), dict):
        out.append(TT_EXPERT)
    return out


def push_payload(data: dict, now: int | None = None) -> dict:
    """notify_travel_info payload (state must already be ensured)."""
    root = _root(data)
    return {
        "energy": _int(root.get("energy")),
        "recv_ts": _int(root.get("recv_ts")),
        "buy_cnt": _int(root.get("buy_cnt")),
        "travel_types": _active_types(root),
        "total_travel_cnt": _int(root.get("total_travel_cnt")),
    }


def _set_energy_locked(st, root: dict, energy: int) -> None:
    root["energy"] = max(0, _int(energy))
    _sync_energy_res(st, root["energy"])


# ---------------------------------------------------------------------------
# event payloads / records
# ---------------------------------------------------------------------------

def _ev_state_key(tt: int) -> str:
    return "normal_event" if int(tt) == TT_NORMAL else "expert_event"


def _get_ev_state(root: dict, tt: int) -> dict | None:
    ev = root.get(_ev_state_key(tt))
    return ev if isinstance(ev, dict) and _int(ev.get("event_id")) > 0 else None


def _event_payload(ev_state: dict) -> dict | None:
    if not isinstance(ev_state, dict):
        return None
    ev_id = _int(ev_state.get("event_id"))
    ev_cfg = _events().get(str(ev_id))
    if not ev_cfg:
        return None
    done = [dict(r) for r in (ev_state.get("completed_rows") or []) if isinstance(r, dict)]
    queue = [_int(x) for x in (ev_state.get("queue") or []) if _int(x) > 0]
    cps_all = ev_state.get("checkpoints") or {}
    segs = done + []
    for sid in queue:
        row = {"id": sid}
        row.update(_mini_base_fields(sid, ev_state))
        cps = [_wire_checkpoint(c) for c in (cps_all.get(str(sid)) or []) if isinstance(c, dict)]
        if cps:
            row["checkpoint_list"] = cps
        segs.append(row)
    return {"id": ev_id, "segment_list": segs, "segment_idx": len(done) + 1}


# mini-game types with server checkpoint support (SmallGameType):
#  1 DigTreasure, 2 PlaceMonster, 3 ClimbTower, 4 Adventure, 6 Cooking,
#  7 Fishing, 9 FortuneCard, 10 Festival Turntable, 12 Normal Turntable,
#  13 OpenBox/SelectBox, 14 Punch Guess
_MINI_TYPES = (1, 2, 3, 4, 6, 7, 9, 10, 12, 13, 14)
_BIN_CP_FIELDS = ("punch_guess_info", "select_box_info")


def _raw_bin(s):
    """Return the original raw bytes for a pysproto-decoded string (utf-8 or
    latin-1). Used for MessagePack 'param' fields so responses keep exact bytes."""
    if isinstance(s, (bytes, bytearray)):
        return bytes(s)
    if not isinstance(s, str):
        return s
    try:
        return s.encode("latin-1")
    except UnicodeEncodeError:
        return s.encode("utf-8")


def _mp_pack_map(mapping) -> str:
    """Minimal cmsgpack encoder for {str: int}; returns a latin-1 string whose
    raw bytes are the MessagePack payload (state-safe, JSON serializable)."""
    out = bytearray([0x80 | (len(mapping) & 0x0F)])
    for k, v in mapping.items():
        kb = str(k).encode("utf-8")
        if len(kb) < 32:
            out.append(0xA0 | len(kb))
        elif len(kb) < 256:
            out.extend((0xD9, len(kb)))
        else:
            out.extend((0xDA, (len(kb) >> 8) & 0xFF, len(kb) & 0xFF))
        out.extend(kb)
        iv = _int(v)
        if 0 <= iv < 128:
            out.append(iv)
        elif 0 <= iv < 256:
            out.extend((0xCC, iv))
        elif 0 <= iv < 65536:
            out.extend((0xCD, (iv >> 8) & 0xFF, iv & 0xFF))
        elif 0 <= iv < (1 << 32):
            out.extend((0xCE, (iv >> 24) & 0xFF, (iv >> 16) & 0xFF, (iv >> 8) & 0xFF, iv & 0xFF))
        elif -32 <= iv < 0:
            out.append(0x100 + iv)
        else:
            out.append(0xD3)
            out.extend(int(iv & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "big"))
    return bytes(out).decode("latin-1")


def _mp_unpack_map(data):
    """Minimal decoder for fixmap {str: int}; returns dict or None."""
    b = _raw_bin(data)
    if not isinstance(b, (bytes, bytearray)) or not b or (b[0] & 0xF0) != 0x80:
        return None
    n = b[0] & 0x0F
    pos = 1
    out = {}
    try:
        for _ in range(n):
            t = b[pos]; pos += 1
            if (t & 0xE0) == 0xA0:
                ln = t & 0x1F
            elif t == 0xD9:
                ln = b[pos]; pos += 1
            elif t == 0xDA:
                ln = (b[pos] << 8) | b[pos + 1]; pos += 2
            else:
                return None
            key = bytes(b[pos:pos + ln]).decode("utf-8", "replace"); pos += ln
            t = b[pos]; pos += 1
            if t < 0x80:
                val = t
            elif t >= 0xE0:
                val = t - 256
            elif t == 0xCC:
                val = b[pos]; pos += 1
            elif t == 0xCD:
                val = (b[pos] << 8) | b[pos + 1]; pos += 2
            elif t == 0xCE:
                val = int.from_bytes(b[pos:pos + 4], "big"); pos += 4
            elif t == 0xD3:
                val = int.from_bytes(b[pos:pos + 8], "big", signed=True); pos += 8
            else:
                return None
            out[key] = val
        return out
    except (IndexError, ValueError):
        return None


def _wire_checkpoint(cp: dict) -> dict:
    """Checkpoint dict ready for sproto encoding (binary params as raw bytes)."""
    out = {}
    for k, v in (cp or {}).items():
        if k in _BIN_CP_FIELDS and isinstance(v, dict):
            out[k] = {"param": _raw_bin(v.get("param") or b"")}
        elif isinstance(v, dict):
            out[k] = dict(v)
        else:
            out[k] = v
    return out


def _mini_state_get(ev_state, sid: int) -> dict:
    if not isinstance(ev_state, dict):
        return {}
    ms = ev_state.get("mini_state") or {}
    v = ms.get(str(_int(sid)))
    return v if isinstance(v, dict) else {}


def _mini_state(ev_state: dict, sid: int) -> dict:
    return ev_state.setdefault("mini_state", {}).setdefault(str(_int(sid)), {})


def _mini_base_fields(sid: int, ev_state=None) -> dict:
    """Base data fields required on travel_segment for client mini-game views."""
    seg = _segments().get(str(_int(sid))) or {}
    games = seg.get("sp_games") or []
    if not games:
        return {}
    gt = _int(games[0])
    level_id = _int(games[1]) if len(games) > 1 else 0
    if gt == 1:  # DigTreasure
        if ev_state is None:
            return {}
        ds = _dig_state(ev_state, sid, games, _int(ev_state.get("event_id")))
        if not ds:
            return {}
        return {"dig_treasure_info": {
            "level": _int(ds.get("level")),
            "chessboard": {
                "level_id": _int(ds.get("level_key")),
                "bricks": [{"key": b["key"], "id": b["id"], "hp": b["hp"]}
                           for b in ds["bricks"].values()],
                "treasures": [{"key": t["key"], "id": t["id"]}
                              for t in ds["treasures"] if t.get("found") and not t.get("got")],
            },
            "get_treasures": [_int(x) for x in (ds.get("got") or [])],
        }}
    if gt == 2:  # PlaceMonster (pumpkin)
        if ev_state is None:
            return {}
        ps = _pumpkin_state(ev_state, sid, games)
        return {"place_monster": {"total_hp": _int(ps.get("total_hp")),
                                  "level_id": _int(ps.get("level_id")),
                                  "remain_hp": _int(ps.get("remain_hp")),
                                  "free_count": _int(ps.get("free_count"))}}
    if gt == 10:  # festival turntable (ExpertTravelTurntableView reads data.level_id)
        return {"festival_turntable": {"level_id": level_id, "reward_slot_list": []}}
    if gt == 12:  # normal turntable
        return {"normal_turntable": {"level_id": level_id, "reward_slot_list": [], "param": ""}}
    if gt == 13:  # open box: param = cmsgpack({exchange_group = ...}), select_id = chosen box
        mst = _mini_state_get(ev_state, sid)
        param = _mp_pack_map({"exchange_group": _open_box_group(level_id)})
        return {"select_box": {"level_id": level_id, "select_id": _int(mst.get("box_select")),
                               "param": _raw_bin(param)}}
    if gt == 14:  # punch guess: result > 0 means the round is already finished
        mst = _mini_state_get(ev_state, sid)
        return {"punch_guess": {"level_id": level_id, "result": _int(mst.get("punch_result")),
                                "param": _raw_bin(mst.get("punch_param") or b"")}}
    if gt == 9:  # FortuneCard / Divination Room
        if ev_state is None:
            return {}
        fs = _fortune_state(ev_state, sid, level_id)
        if not fs.get("group_id"):
            return {}
        return {"fortune_card": {
            "level_id": level_id,
            "group_id": _int(fs.get("group_id")),
            "reward_pool": _kv_list({i + 1: idx for i, idx in enumerate(fs.get("reward_pool") or [])}),
            "geted_reward_pool": _kv_list(fs.get("geted") or {}),
            "geted_multiple": _kv_list(fs.get("geted_multiple") or {}),
            "geted_slot_seq": [{"k": i + 1, "v": _int(sl)}
                               for i, sl in enumerate(fs.get("geted_seq") or [])],
            "multiple": _int(fs.get("multiple")) or 1,
            "client_flag": bool(fs.get("client_flag")),
        }}
    return {}


def _turntable_cfg(kind: str) -> dict:
    return (config().get("turntable") or {}).get(kind) or {}


def _punch_cfg() -> dict:
    return config().get("punch") or {}


def _open_box_cfg() -> dict:
    return config().get("open_box") or {}


def _open_box_group(level_id: int) -> int:
    row = _open_box_cfg().get(str(_int(level_id))) or {}
    groups = [int(x) for x in (row.get("exchange_group") or [])]
    return groups[0] if groups else 1


def _climbtower_cfg() -> dict:
    return config().get("climbtower") or {}


def _fishing_cfg() -> dict:
    return config().get("fishing") or {}


def _fishing_tier(cfg: dict, count: int) -> int:
    """Fishing rating tier 1..3 from caught fish count vs config appraise
    thresholds ([5, 10]); inferred from config (documented estimated)."""
    ap = [_int(x) for x in (cfg.get("appraise") or [])]
    hi = ap[1] if len(ap) > 1 else 10
    lo = ap[0] if ap else 5
    return 3 if int(count) >= hi else (2 if int(count) >= lo else 1)


def _fortune_cfg() -> dict:
    return config().get("fortune_card") or {}


def _kv_list(d) -> list:
    """Convert {k: v} map to [{k, v}, ...] for sproto *pair_int_int() fields."""
    if isinstance(d, dict):
        items = sorted((_int(k), _int(v)) for k, v in d.items())
    else:
        items = [(_int(a), _int(b)) for a, b in (d or [])]
    return [{"k": k, "v": v} for k, v in items]


def _fortune_resolve(group_id: int, idx: int) -> dict | None:
    """Resolve a FortuneCard reward_pool entry: idx >= 10000 -> big prize
    (type 2 row of the group, final_reward); else the 1-based entry in
    travel_fortune_card_random_pool."""
    fc = _fortune_cfg()
    if _int(idx) >= 10000:
        rows = (fc.get("groups") or {}).get(str(_int(group_id))) or []
        row = next((r for r in rows if _int(r.get("type")) == 2), None)
        fr = ((row or {}).get("final_reward") or [])
        if not fr:
            return None
        return {"kind": "prize", "reward_type": 2,
                "reward": [_int(fr[0][0]), _int(fr[0][1])], "pool_idx": _int(idx)}
    row = (fc.get("pool") or {}).get(str(_int(idx)))
    if not row or not row.get("reward"):
        return None
    rw = row["reward"][0]
    return {"kind": "reward", "reward_type": _int(row.get("reward_type")),
            "reward": [_int(rw[0]), _int(rw[1])], "pool_idx": _int(idx)}


def _fortune_new_pool(group_id: int) -> list[int]:
    """Roll the 10-card FortuneCard pool: each card independently picks a
    travel_fortune_card_reward row (group_id, weighted by rate); type 2 ->
    big prize sentinel 10000+group; else a random random_pool entry (1..30)
    with the row's reward_group. Matches travel_fortune_card_conf.reward_show
    per-card odds (e.g. group 1: 6000/2300/900/630/170 per 10000)."""
    fc = _fortune_cfg()
    rows = [r for r in ((fc.get("groups") or {}).get(str(_int(group_id))) or [])
            if _int(r.get("rate")) > 0]
    pool = fc.get("pool") or {}
    prize_idx = 10000 + _int(group_id)
    out: list[int] = []
    for _ in range(10):
        row = _weighted_pick([(r, _int(r.get("rate"))) for r in rows], _RNG)
        if not row:
            continue
        if _int(row.get("type")) == 2:
            out.append(prize_idx)
        else:
            rg = _int(row.get("reward_group"))
            cands = sorted(_int(k) for k, v in pool.items()
                           if _int(v.get("reward_group")) == rg and (v.get("reward") or []))
            if cands:
                out.append(cands[min(len(cands) - 1, int(_RNG.random() * len(cands)))])
    return out


def _fortune_state(ev_state: dict, sid: int, level_id: int) -> dict:
    """FortuneCard state for the current segment (created on first access)."""
    mst = _mini_state(ev_state, sid)
    fs = mst.get("fortune")
    if not isinstance(fs, dict):
        lvl = (_fortune_cfg().get("levels") or {}).get(str(_int(level_id))) or {}
        grp = _int(lvl.get("group_id"))
        fs = {"level_id": _int(level_id), "group_id": grp,
              "times": max(1, _int(lvl.get("times")) or 5),
              "reward_pool": _fortune_new_pool(grp) if grp else [],
              "geted": {}, "geted_multiple": {}, "geted_seq": [],
              "multiple": 1, "client_flag": False}
        mst["fortune"] = fs
    return fs


def _dig_cfg() -> dict:
    return config().get("dig_treasure") or {}


def _dig_cell_list(size, fill) -> list:
    """Footprint offsets (dx, dy) from treasure_size [w,h] + row-major treasure_fill."""
    w, h = _int((size or [0, 0])[0]), _int((size or [0, 0])[1])
    out = []
    for j in range(h):
        for i in range(w):
            idx = i + j * w
            if idx < len(fill or []) and _int(fill[idx]) == 1:
                out.append((i, j))
    return out


def _dig_level_for(step: int, ev_id: int):
    """Deterministic travel_treasure_hunt level selection for a step (1..3):
    candidates sorted by key, picked by event id (no client event->level map)."""
    levels = _dig_cfg().get("levels") or {}
    cands = sorted((k for k, v in levels.items() if _int(v.get("level_step")) == _int(step)),
                   key=lambda x: int(x))
    if not cands:
        return None
    return cands[_int(ev_id) % len(cands)]


def _dig_state(ev_state: dict, sid: int, games: list, ev_id: int) -> dict | None:
    """DigTreasure state for the current segment (created on first access).
    Board/bricks/treasure footprints come from client config; treasure anchors
    are placed deterministically (seeded by the level key) on diggable bricks
    without overlap (server-side placement model, documented estimated)."""
    mst = _mini_state(ev_state, sid)
    ds = mst.get("dig")
    if isinstance(ds, dict):
        return ds
    step = _int(games[1]) if len(games) > 1 else 0
    key = _dig_level_for(step, ev_id)
    if not key:
        return None
    cfg = _dig_cfg()
    lvl = (cfg.get("levels") or {}).get(key) or {}
    board_id = _int(lvl.get("game_board"))
    board = (cfg.get("boards") or {}).get(str(board_id)) or {}
    sz = board.get("size") or [0, 0]
    w, h = _int(sz[0]), _int(sz[1])
    brick_cfg = cfg.get("bricks") or {}
    bricks: dict = {}
    cells: list = []
    for idx, bid in enumerate(board.get("bricks") or []):
        x = idx % w + 1
        y = idx // w + 1
        ck = 1000 * x + y
        bc = brick_cfg.get(str(_int(bid))) or {}
        bricks[str(ck)] = {"key": ck, "id": _int(bid), "hp": _int(bc.get("hp")),
                           "brick_type": _int(bc.get("brick_type", 1))}
        cells.append((x, y, ck))
    treasures_cfg = cfg.get("treasures") or {}
    rng = random.Random(int(key) * 7919 + 17)
    placed: list = []
    used: set = set()
    for tid in (lvl.get("treasure_id") or []):
        tcfg = treasures_cfg.get(str(_int(tid))) or {}
        offsets = _dig_cell_list(tcfg.get("size"), tcfg.get("fill"))
        cands = []
        for (x, y, _k) in cells:
            fk = []
            ok = True
            for dx, dy in offsets:
                cx, cy = x + dx, y + dy
                if cx < 1 or cx > w or cy < 1 or cy > h:
                    ok = False
                    break
                ck = 1000 * cx + cy
                b = bricks.get(str(ck))
                if b is None or b["brick_type"] != 1 or b["hp"] <= 0 or ck in used:
                    ok = False
                    break
                fk.append(ck)
            if ok and fk:
                cands.append((x, y, fk))
        if not cands:
            return None
        x, y, fk = cands[rng.randrange(len(cands))]
        used.update(fk)
        placed.append({"key": 1000 * x + y, "id": _int(tid), "cells": fk,
                       "found": False, "got": False})
    ds = {"level_key": int(key), "level_step": step, "board_id": board_id,
          "w": w, "h": h, "level": _int(lvl.get("level_step")),
          "bricks": bricks, "treasures": placed, "got": [], "done": False}
    mst["dig"] = ds
    return ds


# PlaceMonster (SmallGameType 2) - server-side model. The client config
# (travel_place_config) only carries cosmetics; HP / damage / rewards are
# server-side in the real game, so the values live in
# expert_config.json["travel"]["place_monster"]["model"] marked estimated:
#   total_hp = base_hp + hp_per_level * level_id, hit_damage per pound,
#   hit_reward granted on every pound, kill_reward on the killing pound.
def _place_cfg() -> dict:
    return config().get("place_monster") or {}


def _pm_model() -> dict:
    m = _place_cfg().get("model") or {}
    return {
        "base_hp": _int(m.get("base_hp")) or 100,
        "hp_per_level": _int(m.get("hp_per_level")) or 20,
        "hit_damage": _int(m.get("hit_damage")) or 20,
        "hit_reward": [[_int(a), _int(b)] for a, b in (m.get("hit_reward") or [[570300, 5]])],
        "kill_reward": [[_int(a), _int(b)] for a, b in (m.get("kill_reward") or [[570300, 20], [570202, 1]])],
        "free_count": _int(m.get("free_count")),
    }


def _pumpkin_state(ev_state: dict, sid: int, games: list) -> dict:
    """PlaceMonster state for the segment (created on first access)."""
    mst = _mini_state(ev_state, sid)
    ps = mst.get("pumpkin")
    if not isinstance(ps, dict):
        level = _int(games[1]) if len(games) > 1 else 1
        m = _pm_model()
        hp = m["base_hp"] + m["hp_per_level"] * max(1, level)
        ps = {"level_id": level, "total_hp": hp, "remain_hp": hp, "hits": 0,
              "done": False, "free_count": m["free_count"]}
        mst["pumpkin"] = ps
    return ps


def _climbtower_simulate(level_id: int) -> dict | None:
    """Deterministic ClimbTower battle simulation for travel mini-game (type 3).

    The client sends no params and replays the returned `climbtower_info`
    (`round_result`) in its battle scene, then shows `is_win`. Travel
    ClimbTower uses fixed config teams (`travel_climbtower_tower`: player team
    690001 vs monster team 690002..690005). Model (estimated, documented):
    compare `climbtower_monster_team.power`; winner keeps
    round(count * |P-E| / P) soldiers per type (min 1), loser 0.
    All 28 travel ClimbTower events have identical win/lose branches."""
    cfg = _climbtower_cfg()
    lvl = (cfg.get("levels") or {}).get(str(_int(level_id))) or {}
    teams = cfg.get("teams") or {}
    pt = teams.get(str((lvl.get("player_team_id") or [0])[0])) or {}
    p_power = _int(pt.get("power"))
    cur_sold = [[_int(s), _int(c)] for s, c in (pt.get("soldiers") or []) if _int(c) > 0]
    cur_power = p_power
    en_ids = [_int(x) for x in (lvl.get("monster_team_id") or []) if _int(x) > 0]
    if cur_power <= 0 or not cur_sold or not en_ids:
        return None
    rounds: list[dict] = []
    is_win = False
    for fi, etid in enumerate(en_ids, 1):
        et = teams.get(str(etid)) or {}
        e_power = _int(et.get("power"))
        e_sold = [[_int(s), _int(c)] for s, c in (et.get("soldiers") or []) if _int(c) > 0]
        if cur_power <= 0 or not cur_sold or not e_sold or e_power <= 0:
            return None
        # --- original client battle engine decision (power-projected teams) ---
        _win = cur_power > e_power
        try:
            import battle_stats as _bs
            _ps = _bs.enemy_side_from_rating(max(9, cur_power // 10000), count=3,
                                             cid=59002, skills=[100001])
            _es = _bs.enemy_side_from_rating(max(9, e_power // 10000), count=3,
                                             cid=59002, skills=[100001])
            if _ps and _es:
                _seed = 720000 + ((_int(level_id) * 131 + fi * 17 + len(rounds) * 7) % 99999)
                _flat = _bs.make_battle(_ps, _es, seed=_seed, battle_type=2,
                                        limit_time=120000, battle_id=_seed)
                _er = _bs.simulate(_flat)
                _win = bool(_er.get("is_victory"))
        except Exception:  # noqa: BLE001
            _win = cur_power > e_power
        if _win:
            frac = max(0.0, (cur_power - e_power)) / float(cur_power) if cur_power > 0 else 0.0
            frac = max(0.05, min(0.999, frac)) if cur_power != e_power else 0.5
            cur_sold = [[s, max(1, int(round(c * frac)))] for s, c in cur_sold if c > 0]
            rounds.append({
                "ret": 1,
                "atk": {"formation_id": 1, "soldier_info": [{"k": s, "v": c} for s, c in cur_sold]},
                "def": {"formation_id": fi, "soldier_info": [{"k": s, "v": 0} for s, _ in e_sold]},
            })
            cur_power = int(round(cur_power * frac))
            is_win = True
        else:
            frac = (e_power - cur_power) / float(e_power)
            e_surv = [[s, max(1, int(round(c * frac)))] for s, c in e_sold if c > 0]
            rounds.append({
                "ret": 2,
                "atk": {"formation_id": 1, "soldier_info": [{"k": s, "v": 0} for s, _ in cur_sold]},
                "def": {"formation_id": fi, "soldier_info": [{"k": s, "v": c} for s, c in e_surv]},
            })
            is_win = False
            cur_power = 0
            break
    return {"is_win": bool(is_win), "round_result": rounds}


def _turntable_roll(kind: str, level_id: int) -> dict:
    """Weighted slot roll for a turntable level (config reward_group rates)."""
    cfg = _turntable_cfg(kind)
    lvl = (cfg.get("levels") or {}).get(str(_int(level_id))) or {}
    grp = _int(lvl.get("group_id"))
    rows = [r for r in (cfg.get("rewards") or [])
            if _int(r.get("reward_group")) == grp and _int(r.get("rate")) > 0
            and (r.get("reward") or [])]
    if not lvl or not rows:
        return {"level": lvl, "group_id": grp, "slot": 0, "row": None, "rows": rows}
    slot = _int(_weighted_pick([(_int(r.get("slot")), _int(r.get("rate"))) for r in rows], _RNG))
    row = next((r for r in rows if _int(r.get("slot")) == slot), None)
    return {"level": lvl, "group_id": grp, "slot": slot, "row": row, "rows": rows}


def _mini_checkpoint_locked(st, ev_state: dict, sid: int, gtype: int, games: list,
                            param, now: int) -> dict:
    """Validate + store one mini-game checkpoint (caller holds st.lock and saves).
    Returns {code:0, checkpoint, level_id} or an error {code, reason}."""
    cps_all = ev_state.setdefault("checkpoints", {})
    cps = cps_all.setdefault(str(int(sid)), [])
    ms = _mini_state(ev_state, sid)
    level_id = _int(games[1]) if len(games) > 1 else 0
    param = param if isinstance(param, dict) else {}

    if gtype == 1:  # DigTreasure: dig a brick cell by key (1000*x + y)
        di = param.get("dig_treasure_info")
        if not isinstance(di, dict):
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        cell_key = _int(di.get("key"))
        ds = _dig_state(ev_state, sid, games, _int(ev_state.get("event_id")))
        if not ds:
            return {"code": 3503, "reason": "dig_config_missing"}
        if ds.get("done"):
            return {"code": 40208, "reason": "dig_level_finished"}
        b = ds["bricks"].get(str(cell_key))
        if b is None or _int(b.get("brick_type")) != 1:
            return {"code": 3503, "reason": "bad_dig_cell"}
        if _int(b.get("hp")) <= 0:
            return {"code": 3503, "reason": "brick_already_dug"}
        b["hp"] = _int(b["hp"]) - 1
        dcp = {"key": cell_key,
               "update_brick": {"key": cell_key, "id": _int(b["id"]), "hp": _int(b["hp"])}}
        if b["hp"] <= 0:
            # brick removed: treasure interaction on this cell
            for t in ds["treasures"]:
                if t.get("got") or cell_key not in (t.get("cells") or []):
                    continue
                if cell_key == _int(t.get("key")):
                    # anchor cell dug out: collect the treasure
                    if not t.get("found"):
                        t["found"] = True
                        dcp["find_treasure"] = {"key": _int(t["key"]), "id": _int(t["id"])}
                    t["got"] = True
                    t["found"] = False
                    ds["got"].append(_int(t["id"]))
                    dcp["treasure"] = {"key": _int(t["key"]), "id": _int(t["id"])}
                elif not t.get("found"):
                    # non-anchor footprint cell: reveal (find) the treasure position
                    t["found"] = True
                    dcp["find_treasure"] = {"key": _int(t["key"]), "id": _int(t["id"])}
        if len(ds["got"]) >= max(1, len(ds["treasures"])):
            ds["done"] = True
            dcp["option"] = 1
        cp = {"dig_treasure_info": dcp}
    elif gtype == 2:  # PlaceMonster: one pound per request (no request param)
        m = _pm_model()
        ps = _pumpkin_state(ev_state, sid, games)
        if ps.get("done") or _int(ps.get("remain_hp")) <= 0:
            return {"code": 40214, "reason": "place_monster_hp_zero"}
        hp_before = _int(ps.get("remain_hp"))
        dmg = min(m["hit_damage"], hp_before)
        rem = hp_before - dmg
        ps["remain_hp"] = rem
        ps["hits"] = _int(ps.get("hits")) + 1
        hit_rw = [{"k": _int(a), "v": _int(b)} for a, b in m["hit_reward"]]
        kill_rw: list = []
        if rem <= 0:
            ps["done"] = True
            kill_rw = [{"k": _int(a), "v": _int(b)} for a, b in m["kill_reward"]]
        cp = {"place_monster_info": {"remain_hp": rem, "damage": dmg,
                                      "rewards": hit_rw, "kill_reward": kill_rw}}
        # keep only the latest hit: on re-entry the client reads
        # checkPointData[1].remain_hp / kill_reward
        cps_all[str(sid)] = [cp]
        grant = [[r["k"], r["v"]] for r in (hit_rw + kill_rw)]
        return {"code": 0, "checkpoint": cp, "level_id": _int(ps.get("level_id")),
                "grant": grant}
    elif gtype == 3:  # ClimbTower: server-simulated battle replay (no request param)
        sim = _climbtower_simulate(level_id)
        if not sim:
            return {"code": 3503, "reason": "climb_config_missing"}
        if cps:
            return {"code": 40208, "reason": "checkpoint_already_submitted"}
        cp = {"climbtower_info": sim}
    elif gtype == 9:  # FortuneCard / Divination Room: shuffle flag + open card by slot
        fc_in = param.get("fortune_card")
        if not isinstance(fc_in, dict):
            return {"code": 40204, "reason": "fortune_card_param_error"}
        lvl = (_fortune_cfg().get("levels") or {}).get(str(level_id))
        if not lvl:
            return {"code": 40205, "reason": "fortune_card_group_error"}
        fs = _fortune_state(ev_state, sid, level_id)
        if "flag" in fc_in:
            # shuffle request: hide the preview; no checkpoint is stored
            fs["client_flag"] = bool(fc_in.get("flag"))
            cp = {"fortune_card_info": {"multiple": _int(fs.get("multiple")) or 1,
                                        "reward_pool_idx": 0}}
            return {"code": 0, "checkpoint": cp, "level_id": level_id}
        if "slot" not in fc_in:
            return {"code": 40204, "reason": "fortune_card_param_error"}
        slot = _int(fc_in.get("slot"))
        if slot < 1 or slot > 10:
            return {"code": 40204, "reason": "fortune_card_param_error"}
        if not fs.get("client_flag"):
            return {"code": 40210, "reason": "fortune_card_pool_info_err"}
        if str(slot) in (fs.get("geted") or {}):
            return {"code": 40207, "reason": "fortune_card_pos_repeat"}
        times = max(1, _int(fs.get("times")) or 5)
        if len(fs.get("geted") or {}) >= times:
            return {"code": 40206, "reason": "fortune_card_num_limit"}
        if not (fs.get("reward_pool") or []) or not fs.get("group_id"):
            return {"code": 40210, "reason": "fortune_card_pool_empty"}
        idx = _int(fs["reward_pool"].pop(0))
        res = _fortune_resolve(_int(fs.get("group_id")), idx)
        if not res:
            return {"code": 40220, "reason": "fortune_card_pool_slot_err"}
        cur_mult = max(1, _int(fs.get("multiple")) or 1)
        fs.setdefault("geted", {})[str(slot)] = idx
        fs.setdefault("geted_multiple", {})[str(slot)] = cur_mult
        fs.setdefault("geted_seq", []).append(slot)
        # multiplier cards (random_pool reward_type != 1) accumulate and apply
        # to the next card only; normal rewards and the big prize reset it
        # (the travel pool has reward_type 1 only, so multiple stays 1)
        if res.get("kind") == "reward" and _int(res.get("reward_type")) != 1:
            nxt_mult = cur_mult + _int(res["reward"][0])
        else:
            nxt_mult = 1
        fs["multiple"] = nxt_mult
        cp = {"fortune_card_info": {"multiple": nxt_mult, "reward_pool_idx": idx}}
    elif gtype == 7:  # Fishing: client reports items/max_depth; server validates + rewards
        fi = param.get("fishing_info")
        if not isinstance(fi, dict):
            return {"code": 40202, "reason": "fishing_param_error"}
        cfg = _fishing_cfg().get(str(level_id))
        if not cfg:
            return {"code": 40216, "reason": "fishing_not_travel_level"}
        if _int(fi.get("level_id")) != level_id:
            return {"code": 40202, "reason": "fishing_level_mismatch"}
        try:
            depth = float(fi.get("max_depth"))
        except (TypeError, ValueError):
            return {"code": 40202, "reason": "fishing_param_error"}
        if depth < 0 or depth > _int(cfg.get("max_depth")):
            return {"code": 40219, "reason": "fishing_depth_error"}
        items_in = fi.get("items")
        if items_in is None:
            items_in = []
        if not isinstance(items_in, list):
            return {"code": 40202, "reason": "fishing_param_error"}
        allowed = set(_int(x) for x in (cfg.get("fish") or []))
        items = []
        for it in items_in:
            iid = _int(it.get("id") if isinstance(it, dict) else it)
            if iid <= 0 or iid not in allowed:
                return {"code": 40202, "reason": "fishing_bad_item", "item": iid}
            items.append({"id": iid})
        if len(items) > _int(cfg.get("max_fish")):
            return {"code": 40218, "reason": "fishing_count_error"}
        if cps:
            return {"code": 40208, "reason": "checkpoint_already_submitted"}
        tier = _fishing_tier(cfg, len(items))
        rewards = [{"k": _int(p[0]), "v": _int(p[1])}
                   for p in ((cfg.get("rewards") or {}).get(str(tier)) or [])]
        cp = {"fishing_info": {"level_id": level_id, "items": items,
                               "max_depth": int(round(depth)), "rewards": rewards}}
    elif gtype == 4:  # Adventure: client battle result (explore.py model)
        ap = param.get("adventure_pve")
        if not isinstance(ap, dict) or "is_win" not in ap:
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        cp = {"adventure_pve": {"is_win": bool(ap.get("is_win"))}}
    elif gtype == 6:  # Cooking QTE result: 1 perfect / 2 success / 3 failed
        ci = param.get("cooking_info")
        if not isinstance(ci, dict):
            return {"code": 40201, "reason": "bad_checkpoint_param"}
        option = _int(ci.get("option"))
        if option not in (1, 2, 3):
            return {"code": 40201, "reason": "bad_checkpoint_param"}
        if cps:
            return {"code": 40208, "reason": "checkpoint_already_submitted"}
        cp = {"cooking_info": {"angle": _int(ci.get("angle")), "option": option}}
    elif gtype == 10:  # Festival turntable: request has no param; server rolls slot
        lvl = (_turntable_cfg("festival").get("levels") or {}).get(str(level_id))
        if not lvl:
            return {"code": 40211, "reason": "turntable_group_error"}
        times = max(1, _int(lvl.get("times")) or 1)
        if len([c for c in cps if "festival_turntable_info" in c]) >= times:
            return {"code": 40212, "reason": "turntable_num_limit"}
        roll = _turntable_roll("festival", level_id)
        if not roll.get("row"):
            return {"code": 40211, "reason": "turntable_group_error"}
        cp = {"festival_turntable_info": {"slot": _int(roll["slot"])}}
    elif gtype == 12:  # Normal turntable: request normal_turntable_info={}; server rolls slot
        if param and not isinstance(param.get("normal_turntable_info"), dict):
            return {"code": 40265, "reason": "normal_turntable_param_error"}
        lvl = (_turntable_cfg("normal").get("levels") or {}).get(str(level_id))
        if not lvl:
            return {"code": 40265, "reason": "turntable_group_error"}
        times = max(1, _int(lvl.get("times")) or 1)
        if len([c for c in cps if "normal_turntable_info" in c]) >= times:
            return {"code": 40264, "reason": "turntable_num_limit"}
        roll = _turntable_roll("normal", level_id)
        if not roll.get("row"):
            return {"code": 40265, "reason": "turntable_group_error"}
        cp = {"normal_turntable_info": {"slot": _int(roll["slot"])}}
    elif gtype == 13:  # OpenBox: client picks a box id (1..3) once
        si = param.get("select_box_info")
        if not isinstance(si, dict):
            return {"code": 40267, "reason": "select_box_param_error"}
        sel = _int(si.get("select_id"))
        if not _open_box_cfg().get(str(level_id)):
            return {"code": 40266, "reason": "select_box_conf_error"}
        if sel not in (1, 2, 3):
            return {"code": 40267, "reason": "select_box_param_error"}
        if _int(ms.get("box_select")) or cps:
            return {"code": 40268, "reason": "select_box_selected"}
        ms["box_select"] = sel
        cp = {"select_box_info": {"param": _mp_pack_map({"select_id": sel})}}
    elif gtype == 14:  # Punch guess: single round; result 1 win / 2 tie / 3 lose
        pg = param.get("punch_guess_info")
        if not isinstance(pg, dict):
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        result = _int(pg.get("result"))
        if result not in (1, 2, 3):
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        pstr = pg.get("param")
        if not isinstance(pstr, (str, bytes, bytearray)):
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        unpacked = _mp_unpack_map(pstr)
        if not unpacked or _int(unpacked.get("player_gesture")) not in (1, 2, 3):
            return {"code": 3503, "reason": "bad_checkpoint_param"}
        if not _punch_cfg().get(str(level_id)):
            return {"code": 40270, "reason": "punch_conf_error"}
        if _int(ms.get("punch_result")) or cps:
            return {"code": 40269, "reason": "punch_guess_finished"}
        if isinstance(pstr, (bytes, bytearray)):
            pstr = bytes(pstr).decode("latin-1")
        ms["punch_result"] = result
        ms["punch_param"] = pstr
        cp = {"punch_guess_info": {"param": pstr}}
    else:
        return {"code": 3503, "reason": "minigame_unsupported", "game_type": gtype}

    cps.append(cp)
    return {"code": 0, "checkpoint": cp, "level_id": level_id}


def _mini_game_rewards(ev_state: dict, sid: int, gtype: int, games: list,
                       mini_option: int) -> tuple[list, dict]:
    """Compute mini-game reward pairs (granted once by finish_segment) from the
    stored checkpoints/selection and the client config tables."""
    cps = (ev_state.get("checkpoints") or {}).get(str(sid)) or []
    ms = _mini_state_get(ev_state, sid)
    level_id = _int(games[1]) if len(games) > 1 else 0
    pairs: list = []
    info: dict = {"level_id": level_id, "game_type": gtype}
    if gtype in (10, 12):
        kind = "festival" if gtype == 10 else "normal"
        field = "festival_turntable_info" if gtype == 10 else "normal_turntable_info"
        cfg = _turntable_cfg(kind)
        lvl = (cfg.get("levels") or {}).get(str(level_id)) or {}
        grp = _int(lvl.get("group_id"))
        by_slot = {_int(r.get("slot")): r for r in (cfg.get("rewards") or [])
                   if _int(r.get("reward_group")) == grp and (r.get("reward") or [])}
        slots = []
        for cp in cps:
            if not isinstance(cp, dict):
                continue
            slot = _int((cp.get(field) or {}).get("slot"))
            if slot <= 0:
                continue
            slots.append(slot)
            row = by_slot.get(slot)
            if row:
                for it in row.get("reward") or []:
                    pairs.append([_int(it[0]), _int(it[1])])
        info.update({"kind": kind, "group_id": grp, "slots": slots})
    elif gtype == 13:
        row = _open_box_cfg().get(str(level_id)) or {}
        sel = _int(ms.get("box_select") or mini_option)
        for it in ((row.get("rewards") or {}).get(str(sel)) or []):
            pairs.append([_int(it[0]), _int(it[1])])
        info["select_id"] = sel
    elif gtype == 14:
        row = _punch_cfg().get(str(level_id)) or {}
        res = _int(ms.get("punch_result") or mini_option)
        for it in ((row.get("rewards") or {}).get(str(res)) or []):
            pairs.append([_int(it[0]), _int(it[1])])
        info["result"] = res
    elif gtype == 7:
        fcfg = _fishing_cfg().get(str(level_id)) or {}
        tier = _int(mini_option) or 1
        for it in ((fcfg.get("rewards") or {}).get(str(tier)) or []):
            pairs.append([_int(it[0]), _int(it[1])])
        info["tier"] = tier
    elif gtype == 9:
        fs = _mini_state_get(ev_state, sid).get("fortune") or {}
        grp = _int(fs.get("group_id"))
        total: dict = {}
        order: list = []
        cards = []
        for slot_s, idx in sorted((fs.get("geted") or {}).items(), key=lambda kv: _int(kv[0])):
            res = _fortune_resolve(grp, _int(idx))
            if not res:
                continue
            mult = max(1, _int((fs.get("geted_multiple") or {}).get(slot_s)) or 1)
            iid, cnt = _int(res["reward"][0]), _int(res["reward"][1]) * mult
            cards.append({"slot": _int(slot_s), "idx": _int(idx), "id": iid,
                          "count": cnt, "multiple": mult, "kind": res["kind"]})
            if iid not in total:
                order.append(iid)
                total[iid] = 0
            total[iid] += cnt
        pairs = [[iid, total[iid]] for iid in order]
        info.update({"group_id": grp, "opened": len(fs.get("geted") or {}), "cards": cards})
    return pairs, info


def _make_ev_state(st, root: dict, tt: int, ev_id: int, now: int) -> dict:
    ev_cfg = _events().get(str(ev_id)) or {}
    idx = _int(root.get("next_record_idx"), 1)
    root["next_record_idx"] = idx + 1
    rec = {
        "idx": idx, "event_id": int(ev_id), "travel_type": int(tt),
        "expert_id": _int(ev_cfg.get("expert_id")), "segments": [],
        "started_ts": int(now),
    }
    root.setdefault("records", []).append(rec)
    ev_state = {
        "event_id": int(ev_id),
        "queue": [_int(x) for x in (ev_cfg.get("segments") or [])],
        "completed_rows": [], "record_idx": idx,
    }
    root[_ev_state_key(tt)] = ev_state
    return ev_state


def _find_record(root: dict, idx: int) -> dict | None:
    for r in root.get("records") or []:
        if isinstance(r, dict) and _int(r.get("idx")) == int(idx):
            return r
    return None


# ---------------------------------------------------------------------------
# event selection
# ---------------------------------------------------------------------------

def _released_experts(data: dict) -> list[int]:
    sday = experts.server_day(data)
    out = []
    for eid_s, ec in (experts.config().get("experts") or {}).items():
        if sday >= _int(ec.get("release_day")):
            out.append(_int(eid_s))
    return sorted(out)


def _eval_expert(data: dict, eid: int) -> dict | None:
    rec = (data.get("experts") or {}).get(str(int(eid)))
    return rec if isinstance(rec, dict) else None


def _is_met(data: dict, root: dict, eid: int) -> bool:
    rec = _eval_expert(data, eid)
    if rec and _int(rec.get("level")) > 0:
        return True
    if rec and _int(rec.get("favour")) > 0:
        return True
    return int(eid) in set(_int(x) for x in root.get("met_experts") or [])


def _met_experts(data: dict, root: dict) -> list[int]:
    out = set(_int(x) for x in root.get("met_experts") or [])
    for eid in _released_experts(data):
        rec = _eval_expert(data, eid) or {}
        if _int(rec.get("favour")) > 0 or _int(rec.get("level")) > 0:
            out.add(int(eid))
    return sorted(out)


def _weighted_pick(items: list, rng: random.Random):
    if not items:
        return None
    total = sum(max(0.0, float(w)) for _, w in items)
    if total <= 0:
        return items[0][0]
    r = rng.random() * total
    acc = 0.0
    for it, w in items:
        acc += max(0.0, float(w))
        if r < acc:
            return it
    return items[-1][0]


def _type1_for_expert(eid: int) -> list[dict]:
    simple = _selectable_event_ids()
    out = []
    for ev in _events().values():
        if int(ev.get("id")) not in simple:
            continue
        if int(ev.get("type") or 0) != 1 or _int(ev.get("expert_id")) != int(eid):
            continue
        if _int(ev.get("rate")) > 0:
            out.append(ev)
    return sorted(out, key=lambda e: int(e["id"]))


def _regular_events() -> list[dict]:
    simple = _selectable_event_ids()
    out = []
    for ev in _events().values():
        if int(ev.get("id")) not in simple:
            continue
        if int(ev.get("type") or 0) != 1 or _int(ev.get("expert_id")) != 0:
            continue
        if _int(ev.get("rate")) > 0:
            out.append(ev)
    return sorted(out, key=lambda e: int(e["id"]))


def _story_events(eid: int) -> list[dict]:
    simple = _selectable_event_ids()
    out = []
    for ev in _events().values():
        if int(ev.get("id")) not in simple:
            continue
        if _int(ev.get("expert_id")) != int(eid):
            continue
        if ev.get("progress") is not None:
            out.append(ev)
    return sorted(out, key=lambda e: (int(e.get("progress") or 0), int(e["id"])))


def _done_story(root: dict, eid: int) -> set[int]:
    sd = root.get("story_done") if isinstance(root.get("story_done"), dict) else {}
    return set(int(x) for x in (sd.get(str(int(eid))) or []))


def _next_story(root: dict, eid: int) -> dict | None:
    done = _done_story(root, eid)
    for ev in _story_events(eid):
        if int(ev["id"]) not in done:
            return ev
    return None


def _pick_weighted_type1(evs: list[dict], rng: random.Random) -> dict | None:
    return _weighted_pick([(ev, max(1, _int(ev.get("rate")))) for ev in evs], rng)


def _expert_pool(data: dict, eid: int, rng: random.Random) -> dict | None:
    return _pick_weighted_type1(_type1_for_expert(eid), rng)


def pick_normal_event(data: dict, root: dict, now: int, rng: random.Random | None = None) -> tuple[dict | None, str]:
    """Choose a Tundra Trek event. Returns (event_cfg, reason)."""
    rng = rng or _RNG
    ecfg = _energy_cfg()
    released = _released_experts(data)
    rel_set = set(released)
    newbie = _int(ecfg.get("newbie_expert"), 7001)
    met = [eid for eid in _met_experts(data, root) if eid in rel_set]
    # First contact: force the configured newbie expert (7001)
    if not met and newbie in rel_set:
        ev = _expert_pool(data, newbie, rng)
        if ev:
            return ev, "newbie"
    # sp_trigger [60, 7000103]: one-time event after 60 completed Treks
    trig = ecfg.get("sp_trigger") or []
    if len(trig) >= 2:
        trig_cnt, trig_ev = _int(trig[0]), _int(trig[1])
        done = set(_int(x) for x in (root.get("sp_trigger_done") or []))
        if trig_cnt > 0 and trig_ev > 0 and _int(root.get("total_travel_cnt")) >= trig_cnt \
                and trig_ev not in done and trig_ev in _simple_event_ids():
            tev = _events().get(str(trig_ev))
            if tev:
                return tev, "sp_trigger"
    tcfg = _type_cfg(TT_NORMAL)
    rr = max(0, _int(tcfg.get("regular_events_rate"), 7000))
    er = max(0, _int(tcfg.get("expert_events_rate"), 3000))
    cat = _weighted_pick([("regular", rr), ("expert", er)], rng) if (rr + er) > 0 else "regular"
    if cat == "regular":
        pool = _regular_events()
        ev = _pick_weighted_type1(pool, rng)
        if ev:
            return ev, "regular"
    # expert category
    story_candidates = []
    for eid in met:
        nxt = _next_story(root, eid)
        if nxt:
            story_candidates.append(nxt)
    # Estimated 50/50 between story-progress and type-1 expert random events.
    if story_candidates and rng.random() < 0.5:
        return rng.choice(sorted(story_candidates, key=lambda e: int(e["id"]))), "expert_story"
    weights = []
    for eid in released:
        pool = _type1_for_expert(eid)
        if pool:
            weights.append((eid, sum(max(1, _int(e.get("rate"))) for e in pool)))
    if weights:
        eid = _weighted_pick(weights, rng)
        ev = _expert_pool(data, eid, rng)
        if ev:
            return ev, "expert_random"
    # fallbacks
    for eid in met:
        nxt = _next_story(root, eid)
        if nxt:
            return nxt, "expert_story"
    ev = _pick_weighted_type1(_regular_events(), rng)
    if ev:
        return ev, "regular"
    return None, "none"


def pick_expert_event(data: dict, root: dict, eid: int, rng: random.Random | None = None) -> tuple[dict | None, str]:
    """Frontier Trek: next story event for assigned expert, else weighted type-1."""
    rng = rng or _RNG
    nxt = _next_story(root, eid)
    if nxt:
        return nxt, "story"
    ev = _expert_pool(data, eid, rng)
    if ev:
        return ev, "random"
    return None, "none"


# ---------------------------------------------------------------------------
# operations
# ---------------------------------------------------------------------------

def travel_info(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        before = st.res(RES_ENERGY)
        ch = _ensure_locked(st, now)
        if ch:
            st.save()
        root = _root(st.data)
        energy = _int(root.get("energy"))
        added = max(0, st.res(RES_ENERGY) - before) if ch else 0
        out = {
            "code": 0, "energy": energy, "recv_ts": _int(root.get("recv_ts")),
            "buy_cnt": _int(root.get("buy_cnt")), "cur_expert_id": _int(root.get("cur_expert_id")),
            "energy_added": added,
        }
        ne = _event_payload(_get_ev_state(root, TT_NORMAL))
        ee = _event_payload(_get_ev_state(root, TT_EXPERT))
        if ne is not None:
            out["normal_event"] = ne
        if ee is not None:
            out["expert_event"] = ee
        return out


def recv_energy(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        before_res = st.res(RES_ENERGY)
        _ensure_locked(st, now)
        root = _root(st.data)
        point = _manual_point(now)
        if _int(root.get("recv_ts")) >= point:
            return {"code": 3503, "reason": "manual_energy_already_claimed", "energy": _int(root.get("energy"))}
        add = _int(_energy_cfg().get("manual_recover_num"), 10)
        old_energy = _int(root.get("energy"))
        st.note_resource_reason(RES_ENERGY, "travel_recv_energy")
        _set_energy_locked(st, root, old_energy + add)
        root["recv_ts"] = now
        st.save()
        st.audit("travel_recv_energy", category="travel", before={"energy": before_res, "recv_ts": 0},
                 after={"energy": _int(root.get("energy")), "recv_ts": now},
                 detail={"add": add, "point": point, "daily_auto_added": max(0, old_energy - before_res)})
        delta = _int(root.get("energy")) - before_res
        return {"code": 0, "energy": _int(root.get("energy")), "add": add,
                "res_add": ([{"id": RES_ENERGY, "count": delta}] if delta > 0 else [])}


def buy_energy(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    ecfg = _energy_cfg()
    cost = ecfg.get("buy_cost") or [[101, 1000]]
    reward = ecfg.get("buy_reward") or [[RES_ENERGY, 5]]
    cid, ccost = _int(cost[0][0]), _int(cost[0][1])
    rid, rcnt = _int(reward[0][0]), _int(reward[0][1])
    with st.lock:
        before_res = st.res(RES_ENERGY)
        _ensure_locked(st, now)
        root = _root(st.data)
        limit_times = _int(ecfg.get("buy_times"), 4)
        if _int(root.get("buy_cnt")) >= limit_times:
            return {"code": 3503, "reason": "buy_limit", "energy": _int(root.get("energy"))}
        if st.res(cid) < ccost:
            return {"code": 51, "reason": "not_enough_diamonds", "energy": _int(root.get("energy"))}
        st.spend(cid, ccost)
        st.note_resource_reason(cid, "travel_buy_energy")
        st.note_resource_reason(RES_ENERGY, "travel_buy_energy")
        old_energy = _int(root.get("energy"))
        root["buy_cnt"] = _int(root.get("buy_cnt")) + 1
        _set_energy_locked(st, root, old_energy + rcnt)
        st.save()
        st.audit("travel_buy_energy", category="travel",
                 before={"energy": before_res, "buy_cnt": _int(root.get("buy_cnt")) - 1},
                 after={"energy": _int(root.get("energy")), "buy_cnt": _int(root.get("buy_cnt"))},
                 detail={"cost": [{"id": cid, "count": ccost}], "reward": [{"id": rid, "count": rcnt}]})
        total_add = _int(root.get("energy")) - before_res
        return {"code": 0, "energy": _int(root.get("energy")),
                "res_del": [{"id": cid, "count": ccost}],
                "res_add": ([{"id": RES_ENERGY, "count": total_add}] if total_add > 0 else [])}


def choice_expert(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        if not experts._expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        if eid not in _released_experts(st.data):
            return {"code": 3503, "reason": "expert_day_locked"}
        if not _is_met(st.data, root, eid):
            return {"code": 3503, "reason": "expert_not_met"}
        before = _int(root.get("cur_expert_id"))
        root["cur_expert_id"] = eid
        st.save()
        st.audit("travel_choice_expert", category="travel", before={"cur_expert_id": before},
                 after={"cur_expert_id": eid}, detail={"expert_id": eid})
        return {"code": 0, "cur_expert_id": eid}


def start_travel(st, tt: int, now: int | None = None, rng: random.Random | None = None) -> dict:
    now = _now() if now is None else int(now)
    tt = _int(tt)
    rng = rng or _RNG
    with st.lock:
        before_energy = st.res(RES_ENERGY)
        _ensure_locked(st, now)
        root = _root(st.data)
        if tt not in (TT_NORMAL, TT_EXPERT):
            return {"code": 3503, "reason": "bad_travel_type"}
        if _get_ev_state(root, tt) is not None:
            return {"code": 3503, "reason": "already_traveling", "travel_type": tt}
        res_del, bag_del = [], []
        extra = {}
        if tt == TT_NORMAL:
            tcost = (_type_cfg(TT_NORMAL).get("travel_cost") or [[RES_ENERGY, 1]])[0]
            cid, ccnt = _int(tcost[0]), _int(tcost[1])
            if cid != RES_ENERGY:
                return {"code": 3503, "reason": "bad_energy_config"}
            if _int(root.get("energy")) < ccnt:
                return {"code": 51, "reason": "not_enough_energy", "energy": _int(root.get("energy"))}
            ev_cfg, reason = pick_normal_event(st.data, root, now, rng)
            if not ev_cfg:
                return {"code": 3503, "reason": "no_event_available"}
            st.note_resource_reason(RES_ENERGY, "travel_start")
            _set_energy_locked(st, root, _int(root.get("energy")) - ccnt)
            res_del.append({"id": RES_ENERGY, "count": ccnt})
            extra = {"energy": _int(root.get("energy")), "pick_reason": reason}
        else:
            eid = _int(root.get("cur_expert_id"))
            if eid <= 0 or not experts._expert_cfg(eid):
                return {"code": 3503, "reason": "no_assigned_expert"}
            if eid not in _released_experts(st.data):
                return {"code": 3503, "reason": "expert_day_locked"}
            if not _is_met(st.data, root, eid):
                return {"code": 3503, "reason": "expert_not_met"}
            unlock = _type_cfg(TT_EXPERT).get("unlock") or []
            need_total = _int(unlock[1]) if len(unlock) >= 2 else 0
            if need_total > 0 and _int(root.get("total_travel_cnt")) < need_total:
                return {"code": 3503, "reason": "frontier_locked", "need": need_total,
                        "total_travel_cnt": _int(root.get("total_travel_cnt"))}
            tcost = (_type_cfg(TT_EXPERT).get("travel_cost") or [[ITEM_FRONTIER, 1]])[0]
            iid, icnt = _int(tcost[0]), _int(tcost[1])
            if st.item_count(iid) < icnt:
                return {"code": 51, "reason": "not_enough_travel_coin", "item": iid,
                        "need": icnt, "have": st.item_count(iid)}
            ev_cfg, reason = pick_expert_event(st.data, root, eid, rng)
            if not ev_cfg:
                return {"code": 3503, "reason": "no_event_available"}
            st.add_item(iid, -icnt)
            bag_del.append({"id": iid, "count": icnt})
            extra = {"expert_id": eid, "pick_reason": reason}
        ev_id = _int(ev_cfg.get("id"))
        ev_state = _make_ev_state(st, root, tt, ev_id, now)
        st.save()
        st.audit("travel_start", category="travel",
                 before={"energy": before_energy, "travel_type": tt},
                 after={"energy": _int(root.get("energy")), "travel_type": tt, "event_id": ev_id},
                 detail={"event_id": ev_id, "expert_id": _int(ev_cfg.get("expert_id")),
                         "pick_reason": extra.get("pick_reason"), "cost_res": res_del, "cost_items": bag_del})
        out = {"code": 0, "event": _event_payload(ev_state), "res_del": res_del, "bag_del": bag_del}
        out.update(extra)
        return out


def _visible_buttons(seg_cfg: dict) -> list[dict]:
    texts = list(seg_cfg.get("button_texts") or ["", "", ""])
    costs = list(seg_cfg.get("button_costs") or [[], [], []])
    out = []
    for raw in range(3):
        if raw < len(texts) and str(texts[raw] or ""):
            out.append({"raw": raw, "cost": costs[raw] if raw < len(costs) else []})
    return out


def _count_item_like(st, iid: int) -> int:
    return st.res(iid) if int(iid) in _res_ids() else st.item_count(iid)


def _spend_item_like(st, iid: int, cnt: int, reason: str) -> None:
    if int(iid) in _res_ids():
        st.spend(iid, cnt)
        st.note_resource_reason(iid, reason)
    else:
        st.add_item(iid, -cnt)


def _grant_pairs(st, flat_pairs) -> tuple[list[dict], list[dict], list[dict]]:
    """Grant flat [id,count,...] or [[id,count],...] rewards; returns response pairs + pushes."""
    if not flat_pairs:
        return [], [], []
    if isinstance(flat_pairs, list) and flat_pairs and isinstance(flat_pairs[0], (list, tuple)):
        pp = [[_int(a), _int(b)] for a, b in flat_pairs]
    else:
        pp = []
        arr = list(flat_pairs)
        for i in range(0, len(arr) - 1, 2):
            pp.append([_int(arr[i]), _int(arr[i + 1])])
    return experts._grant_pairs(st, pp, "expert_travel_reward")


def finish_segment(st, tt: int, segment_id: int, option: int = 0, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    tt, segment_id, option = _int(tt), _int(segment_id), _int(option)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        if tt not in (TT_NORMAL, TT_EXPERT):
            return {"code": 3503, "reason": "bad_travel_type"}
        ev_state = _get_ev_state(root, tt)
        if ev_state is None:
            return {"code": 3503, "reason": "no_active_event"}
        ev_id = _int(ev_state.get("event_id"))
        ev_cfg = _events().get(str(ev_id))
        if not ev_cfg:
            return {"code": 3503, "reason": "event_config_missing"}
        queue = [_int(x) for x in (ev_state.get("queue") or []) if _int(x) > 0]
        if not queue:
            return {"code": 3503, "reason": "event_queue_empty"}
        idx = len(ev_state.get("completed_rows") or []) + 1
        cur_sid = queue[0]
        if segment_id != cur_sid:
            return {"code": 3503, "reason": "not_current_segment", "expected": cur_sid, "got": segment_id}
        seg_cfg = _segments().get(str(cur_sid))
        if not seg_cfg:
            return {"code": 3503, "reason": "segment_config_missing"}
        seg_games = seg_cfg.get("sp_games") or []
        game_type = _int(seg_games[0]) if seg_games else 0
        is_mini = game_type not in (0, 99)
        mini_win = None
        mini_option = 0
        if is_mini:
            if game_type not in _MINI_TYPES:
                return {"code": 3503, "reason": "minigame_unsupported", "game_type": game_type}
            cp_list = ((ev_state.get("checkpoints") or {}).get(str(cur_sid)) or [])
            if not cp_list:
                return {"code": 3503, "reason": "checkpoint_required"}
            last_cp = cp_list[-1] if isinstance(cp_list[-1], dict) else {}
            if game_type == 1:  # DigTreasure: completed only when the last dig carried `option`
                di = last_cp.get("dig_treasure_info") if isinstance(last_cp, dict) else None
                if not isinstance(di, dict) or "option" not in di:
                    return {"code": 3503, "reason": "dig_treasure_not_finished"}
                mini_win = True
            elif game_type == 2:  # PlaceMonster: monster must be killed (remain_hp <= 0)
                ps = _mini_state_get(ev_state, cur_sid).get("pumpkin") or {}
                if not ps.get("done") or _int(ps.get("remain_hp")) > 0:
                    return {"code": 3503, "reason": "place_monster_not_finished"}
                mini_win = True
            elif game_type == 4:
                mini_win = bool((last_cp.get("adventure_pve") or {}).get("is_win"))
            elif game_type == 3:  # ClimbTower: server-simulated result stored in checkpoint
                ci = last_cp.get("climbtower_info")
                if not isinstance(ci, dict) or "is_win" not in ci:
                    return {"code": 3503, "reason": "bad_checkpoint"}
                mini_win = bool(ci.get("is_win"))
            elif game_type == 6:  # Cooking: option 1 perfect / 2 success / 3 failed
                mini_option = _int((last_cp.get("cooking_info") or {}).get("option"))
                if mini_option not in (1, 2, 3):
                    return {"code": 3503, "reason": "bad_checkpoint"}
            elif game_type == 7:  # Fishing: tier 1..3 from caught fish count vs appraise
                fi = last_cp.get("fishing_info")
                if not isinstance(fi, dict):
                    return {"code": 3503, "reason": "bad_checkpoint"}
                fcfg = _fishing_cfg().get(str(_int(seg_games[1]) if len(seg_games) > 1 else 0)) or {}
                mini_option = _fishing_tier(fcfg, len(fi.get("items") or []))
            elif game_type == 9:  # FortuneCard: all `times` cards must be opened
                fs = _mini_state_get(ev_state, cur_sid).get("fortune") or {}
                if len(fs.get("geted") or {}) < max(1, _int(fs.get("times")) or 5):
                    return {"code": 3503, "reason": "fortune_card_not_finished"}
                mini_option = 1
            elif game_type == 14:  # Punch guess: result 1 win / 2 tie / 3 lose
                mini_option = _int(_mini_state_get(ev_state, cur_sid).get("punch_result"))
                if mini_option not in (1, 2, 3):
                    return {"code": 3503, "reason": "bad_checkpoint"}
            elif game_type == 13:  # OpenBox: selected box id 1..3
                mini_option = _int(_mini_state_get(ev_state, cur_sid).get("box_select"))
                if mini_option not in (1, 2, 3):
                    return {"code": 3503, "reason": "bad_checkpoint"}
        # option validation (compact button list matches client GetButtonInfosBySegmentID)
        buttons = _visible_buttons(seg_cfg)
        chosen_raw = -1
        if is_mini:
            option = 0
        elif buttons:
            if option < 1 or option > len(buttons):
                return {"code": 3503, "reason": "bad_option", "options": len(buttons)}
            chosen_raw = int(buttons[option - 1]["raw"])
        else:
            option = 0
        eid = _int(ev_cfg.get("expert_id"))
        ex_rec = _eval_expert(st.data, eid) if eid > 0 else None
        cur_favour = _int((ex_rec or {}).get("favour"))
        cur_lv = _int((ex_rec or {}).get("level"))

        before = {"event_id": ev_id, "segment_idx": idx, "segment_id": cur_sid,
                  "favour": cur_favour, "level": cur_lv, "total_travel_cnt": _int(root.get("total_travel_cnt"))}
        # cost of chosen option
        cost_del = []
        if chosen_raw >= 0:
            cps = buttons[option - 1]["cost"] or []
            # button_cost is a single flat pair [item,count] in config
            if isinstance(cps, list) and len(cps) >= 2 and not isinstance(cps[0], (list, tuple)):
                pairs = [[_int(cps[0]), _int(cps[1])]]
            else:
                pairs = [[_int(a), _int(b)] for a, b in (cps or [])]
            for iid, cnt in pairs:
                if cnt <= 0 or iid <= 0:
                    continue
                have = _count_item_like(st, iid)
                if have < cnt:
                    return {"code": 51, "reason": "not_enough_option_cost", "item": iid,
                            "need": cnt, "have": have}
        if chosen_raw >= 0:
            cps = buttons[option - 1]["cost"] or []
            if isinstance(cps, list) and len(cps) >= 2 and not isinstance(cps[0], (list, tuple)):
                pairs = [[_int(cps[0]), _int(cps[1])]]
            else:
                pairs = [[_int(a), _int(b)] for a, b in (cps or [])]
            for iid, cnt in pairs:
                if cnt <= 0 or iid <= 0:
                    continue
                _spend_item_like(st, iid, cnt, "expert_travel_option")
                cost_del.append({"id": iid, "count": cnt})

        # exact reward group
        rg_id = _int(seg_cfg.get("reward_group"))
        rg = (_reward_groups().get(str(rg_id)) if rg_id else None) or {}
        impress = _int(rg.get("impress_2")) or _int(rg.get("impress"))
        reward_pairs = rg.get("reward_2") or rg.get("reward") or []
        rewards_out, res_add, bag_add = _grant_pairs(st, reward_pairs)
        # mini-game rewards (turntable spins / chosen box / punch result) granted once here
        game_rewards_out: list = []
        game_info: dict = {}
        if is_mini:
            game_reward_pairs, game_info = _mini_game_rewards(ev_state, cur_sid, game_type,
                                                               seg_games, mini_option)
            game_rewards_out, gr_res, gr_bag = _grant_pairs(st, game_reward_pairs)
            if gr_res:
                res_add = list(res_add or []) + gr_res
            if gr_bag:
                bag_add = list(bag_add or []) + gr_bag
        add_favour = 0
        favour = cur_favour
        old_lv, new_lv = cur_lv, cur_lv
        expert_push = None
        unlocked = False
        aff = None
        if impress > 0 and eid > 0 and ex_rec is not None:
            aff = experts.add_travel_affinity(st, eid, impress, now, event_id=ev_id)
            if aff.get("code") == 0:
                add_favour = _int(aff.get("add_favour"))
                favour = _int(aff.get("favour"))
                old_lv = _int(aff.get("old_lv"))
                new_lv = _int(aff.get("new_lv"))
                unlocked = bool(aff.get("unlocked"))
                expert_push = aff.get("expert")
            else:
                # Should not happen (expert exists); keep segment completable but no affinity.
                add_favour = 0
        if is_mini:
            if game_type in (1, 2, 3, 4):
                row_option = 1 if mini_win else 2
            elif game_type in (6, 7, 9, 13, 14):
                row_option = int(mini_option)
            else:  # turntables: completed
                row_option = 1
        else:
            row_option = int(option) if chosen_raw >= 0 else 0
        row = {
            "id": int(cur_sid),
            "option": int(row_option),
            "rewards": rewards_out,
            "add_favour": int(add_favour), "favour": int(favour),
            "old_lv": int(old_lv), "new_lv": int(new_lv),
        }
        done_rows = ev_state.setdefault("completed_rows", [])
        done_rows.append(dict(row))
        done_ids = {_int(r.get("id")) for r in done_rows if isinstance(r, dict)}
        # history record segment
        rec = _find_record(root, _int(ev_state.get("record_idx")))
        if rec is not None:
            rec.setdefault("segments", []).append(dict(row))
            if _int(rec.get("expert_id")) <= 0 and eid > 0:
                rec["expert_id"] = eid
        # follow the chosen option's button_segment chain; otherwise continue queue
        queue_after = queue[1:]
        branch = []
        if is_mini:
            bss = seg_cfg.get("button_segments") or []
            bidx = 0
            if game_type in (1, 2, 3, 4):  # DigTreasure/PlaceMonster/ClimbTower/Adventure: win -> 0, lose -> 1
                bidx = 0 if mini_win else 1
            elif game_type in (6, 7, 14):  # Cooking option / Fishing tier / Punch result -> branch option-1
                bidx = mini_option - 1
            # turntables/OpenBox: success path is branch 0 (usually empty = event continues)
            if bidx < len(bss):
                branch = [_int(x) for x in (bss[bidx] or []) if _int(x) > 0]
            elif bss:
                branch = [_int(x) for x in (bss[0] or []) if _int(x) > 0]
            # consume the checkpoint(s) / mini-game selection for this segment
            (ev_state.get("checkpoints") or {}).pop(str(cur_sid), None)
            (ev_state.get("mini_state") or {}).pop(str(cur_sid), None)
        elif chosen_raw >= 0:
            bss = seg_cfg.get("button_segments") or []
            if chosen_raw < len(bss):
                branch = [_int(x) for x in (bss[chosen_raw] or []) if _int(x) > 0]
        # guard against accidental loops to an already completed segment
        branch = [x for x in branch if x not in done_ids]
        new_queue = branch + queue_after
        ev_state["queue"] = new_queue
        finished = len(new_queue) == 0
        if finished:
            root[_ev_state_key(tt)] = None
            root["total_travel_cnt"] = _int(root.get("total_travel_cnt")) + 1
            if _int(ev_cfg.get("expert_id")) > 0:
                root["expert_encounter_cnt"] = _int(root.get("expert_encounter_cnt")) + 1
            if eid > 0 and experts._expert_cfg(eid):
                met = set(_int(x) for x in (root.get("met_experts") or []))
                met.add(int(eid))
                root["met_experts"] = sorted(met)
                if ev_cfg.get("progress") is not None:
                    sd = root.setdefault("story_done", {})
                    done = set(_int(x) for x in (sd.get(str(eid)) or []))
                    done.add(int(ev_id))
                    sd[str(eid)] = sorted(done)
            trig = _energy_cfg().get("sp_trigger") or []
            if len(trig) >= 2 and int(ev_id) == _int(trig[1]):
                sd = set(_int(x) for x in (root.get("sp_trigger_done") or []))
                sd.add(int(ev_id))
                root["sp_trigger_done"] = sorted(sd)
            cur_event = None
        else:
            cur_event = _event_payload(ev_state)
        st.save()
        st.audit("travel_finish_segment", category="travel", before=before,
                 after={"segment_idx": idx + 1, "finished": finished, "favour": favour,
                        "level": new_lv, "total_travel_cnt": _int(root.get("total_travel_cnt"))},
                 detail={"travel_type": tt, "event_id": ev_id, "segment_id": cur_sid,
                         "option": row["option"], "reward_group": rg_id, "rewards": rewards_out,
                         "game_type": game_type, "game_rewards": game_rewards_out,
                         "game_info": game_info, "mini_option": mini_option,
                         "impress_config": impress, "add_favour": add_favour, "unlocked": unlocked,
                         "cost_del": cost_del, "expert_id": eid,
                         "next_segments": new_queue, "expert_left": cur_event is not None})
        return {
            "code": 0, "rewards": rewards_out, "add_favour": int(add_favour),
            "favour": int(favour), "old_lv": int(old_lv), "new_lv": int(new_lv),
            "cur_event": cur_event, "game_rewards": game_rewards_out, "finished": finished,
            "res_add": res_add, "bag_add": bag_add, "cost_del": cost_del,
            "expert": expert_push, "unlocked": unlocked, "event_id": ev_id,
            "segment_id": cur_sid, "expert_id": eid,
            "mini_win": mini_win, "mini_option": mini_option, "game_type": game_type,
        }


def _record_payload(rec: dict) -> dict:
    segs = []
    for s in rec.get("segments") or []:
        segs.append({
            "id": _int(s.get("id")), "option": _int(s.get("option")),
            "rewards": s.get("rewards") or [],
            "add_favour": _int(s.get("add_favour")), "favour": _int(s.get("favour")),
            "old_lv": _int(s.get("old_lv")), "new_lv": _int(s.get("new_lv")),
        })
    return {"idx": _int(rec.get("idx")), "event_id": _int(rec.get("event_id")), "seqment_list": segs}


def get_records(st, tt: int, start_idx: int = 0, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    tt, start_idx = _int(tt), _int(start_idx)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        recs = [r for r in (root.get("records") or [])
                if isinstance(r, dict) and _int(r.get("travel_type")) == tt and (r.get("segments") or [])]
        if start_idx > 0:
            recs = [r for r in recs if _int(r.get("idx")) >= start_idx]
        page = recs[:E_RECORD_PAGE]
        out = [_record_payload(r) for r in page]
        is_eof = len(recs) <= len(page)
        next_idx = (_int(page[-1]["idx"]) + 1) if page and not is_eof else 0
        return {"code": 0, "travel_type": tt, "records": out, "is_eof": is_eof,
                "next_idx": next_idx}


def get_expert_memory(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        events = []
        for r in root.get("records") or []:
            if not isinstance(r, dict) or not (r.get("segments") or []):
                continue
            ev_cfg = _events().get(str(_int(r.get("event_id")))) or {}
            if _int(ev_cfg.get("expert_id")) != eid:
                continue
            payload = _record_payload(r)
            events.append({"id": _int(r.get("event_id")), "idx": _int(r.get("idx")),
                           "segment_list": payload["seqment_list"]})
        return {"code": 0, "event_list": events}


# ---------------------------------------------------------------------------
# AFK / idle hooks (req_normal_travel_afk, req_expert_travel_afk, cancel)
# ---------------------------------------------------------------------------

def _afk_state(root: dict) -> dict | None:
    afk = root.get("afk")
    return afk if isinstance(afk, dict) else None


def _afk_interval() -> int:
    return max(1, _int((config().get("energy") or {}).get("afk_interval"), 5))


def _afk_record_rewards(acc: dict, rewards) -> None:
    for p in rewards or []:
        if isinstance(p, dict):
            k, v = _int(p.get("k", p.get("id"))), _int(p.get("v", p.get("count")))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            k, v = _int(p[0]), _int(p[1])
        else:
            continue
        if k > 0 and v > 0:
            acc[str(k)] = _int(acc.get(str(k))) + v


def start_afk(st, tt: int, expert_id: int = 0, cnt: int = 1, now: int | None = None) -> dict:
    """Start AFK travel (unlocked at total_travel_cnt >= afk_unlock=100).
    Each step (afk_interval=5s) runs a real dialogue-only event to completion
    (start_travel + finish_segment, real costs/rewards), calls are ticked."""
    now = _now() if now is None else int(now)
    tt, expert_id, cnt = _int(tt), _int(expert_id), _int(cnt)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        if tt not in (TT_NORMAL, TT_EXPERT):
            return {"code": 3503, "reason": "bad_travel_type"}
        if _afk_state(root):
            return {"code": 3503, "reason": "afk_active"}
        if _get_ev_state(root, tt) is not None:
            return {"code": 3503, "reason": "already_traveling"}
        afk_unlock = _int((config().get("energy") or {}).get("afk_unlock"), 100)
        if _int(root.get("total_travel_cnt")) < afk_unlock:
            return {"code": 3503, "reason": "afk_locked", "need": afk_unlock,
                    "total_travel_cnt": _int(root.get("total_travel_cnt"))}
        if cnt <= 0 or cnt > 1000:
            return {"code": 3503, "reason": "bad_cnt"}
        expert_info = None
        if tt == TT_NORMAL:
            tcost = (_type_cfg(TT_NORMAL).get("travel_cost") or [[RES_ENERGY, 1]])[0]
            cid, ccnt = _int(tcost[0]), _int(tcost[1])
            if cid != RES_ENERGY:
                return {"code": 3503, "reason": "bad_energy_config"}
            if _int(root.get("energy")) < ccnt:
                return {"code": 51, "reason": "not_enough_energy", "energy": _int(root.get("energy"))}
        else:
            eid = expert_id or _int(root.get("cur_expert_id"))
            if eid <= 0 or not experts._expert_cfg(eid):
                return {"code": 3503, "reason": "no_assigned_expert"}
            if eid not in _released_experts(st.data):
                return {"code": 3503, "reason": "expert_day_locked"}
            if not _is_met(st.data, root, eid):
                return {"code": 3503, "reason": "expert_not_met"}
            tcost = (_type_cfg(TT_EXPERT).get("travel_cost") or [[ITEM_FRONTIER, 1]])[0]
            iid, icnt = _int(tcost[0]), _int(tcost[1])
            if st.item_count(iid) < icnt:
                return {"code": 51, "reason": "not_enough_travel_coin", "item": iid,
                        "need": icnt, "have": st.item_count(iid)}
            rec = _eval_expert(st.data, eid) or {}
            expert_info = {"id": eid, "add_favour": 0, "favour": _int(rec.get("favour")),
                           "new_lv": _int(rec.get("level"))}
            root["cur_expert_id"] = eid
        interval = _afk_interval()
        root["afk"] = {
            "travel_type": tt, "total": cnt, "done": 0,
            "next_ts": int(now) + interval, "rewards": {},
            "expert": expert_info, "expert_id": _int((expert_info or {}).get("id")),
            "started": int(now),
        }
        st.save()
        st.audit("travel_afk_start", category="travel", before={"afk": None},
                 after={"travel_type": tt, "total": cnt, "next_ts": int(now) + interval},
                 detail={"expert": expert_info, "interval": interval,
                         "total_travel_cnt": _int(root.get("total_travel_cnt"))})
        return {"code": 0, "travel_type": tt, "cnt": cnt, "interval": interval}


def _finalize_afk_locked(st, root: dict, is_login: bool = False) -> dict:
    afk = _afk_state(root) or {}
    tt = _int(afk.get("travel_type"))
    done = _int(afk.get("done"))
    rewards = [{"k": _int(k), "v": _int(v)}
               for k, v in sorted((afk.get("rewards") or {}).items(), key=lambda kv: _int(kv[0]))
               if _int(v) > 0]
    expert_reward = []
    ex = afk.get("expert")
    if isinstance(ex, dict) and _int(ex.get("id")) > 0:
        expert_reward = [{"id": _int(ex["id"]), "add_favour": _int(ex.get("add_favour")),
                          "favour": _int(ex.get("favour")), "new_lv": _int(ex.get("new_lv"))}]
    payload = {
        "travel_type": tt, "travel_cnt": done, "rewards": rewards,
        "expert_reward": expert_reward, "is_login": bool(is_login),
        "expert_skill_rewards": [],
    }
    root.pop("afk", None)
    root["afk_last_result"] = {"ts": _now(), "travel_type": tt, "travel_cnt": done,
                               "rewards": rewards, "is_login": bool(is_login)}
    st.audit("travel_afk_finish", category="travel",
             before={"travel_type": tt, "total": _int(afk.get("total")), "done": done},
             after={"travel_cnt": done, "rewards": rewards, "expert_reward": expert_reward},
             detail={"is_login": bool(is_login), "stop_reason": afk.get("_stop_reason")})
    return payload


def _auto_run_one_travel(st, root: dict, tt: int, now: int) -> dict:
    res = start_travel(st, tt, now=now)
    if res.get("code") != 0:
        return {"ok": False, "reason": res.get("reason"), "code": res.get("code")}
    ev_state = _get_ev_state(root, tt)
    if ev_state is None:
        return {"ok": False, "reason": "no_event_after_start", "code": 3503}
    acc: dict = {}
    extra_items: list[dict] = []
    add_favour = 0
    favour = 0
    new_lv = 0
    guard = 0
    while _get_ev_state(root, tt) is not None and guard < 100:
        guard += 1
        ev_state = _get_ev_state(root, tt)
        queue = [_int(x) for x in (ev_state.get("queue") or []) if _int(x) > 0]
        if not queue:
            break
        sid = queue[0]
        seg_cfg = _segments().get(str(sid)) or {}
        buttons = _visible_buttons(seg_cfg)
        opt = 0
        if buttons:
            opt = 1
            for bi, b in enumerate(buttons, 1):
                cps = b.get("cost") or []
                if isinstance(cps, list) and len(cps) >= 2 and not isinstance(cps[0], (list, tuple)):
                    pairs = [[_int(cps[0]), _int(cps[1])]]
                else:
                    pairs = [[_int(x), _int(y)] for x, y in (cps or [])]
                affordable = all(cnt <= 0 or iid <= 0 or _count_item_like(st, iid) >= cnt
                                 for iid, cnt in pairs)
                if affordable:
                    opt = bi
                    break
        seg_games = seg_cfg.get("sp_games") or []
        sg_type = _int(seg_games[0]) if seg_games else 0
        if sg_type not in (0, 99):
            if sg_type not in _MINI_TYPES:
                root.pop(_ev_state_key(tt), None)
                return {"ok": True, "rewards": acc, "add_favour": add_favour,
                        "favour": favour, "new_lv": new_lv,
                        "minigame_unsupported": sg_type}
            # AFK auto-play mini-games (server checkpoint simulation, documented
            # estimates): Adventure -> loss (auto battle AI), Cooking -> success
            # (option 2), Punch -> weighted win/tie/lose config rates with
            # gesture 1, OpenBox -> box 1, Turntables -> real weighted roll(s).
            ev_state = _get_ev_state(root, tt) or {}
            if sg_type == 9:
                # FortuneCard: shuffle then open slots 1..times (config times=5)
                lvl_id = _int(seg_games[1]) if len(seg_games) > 1 else 0
                lvl = (_fortune_cfg().get("levels") or {}).get(str(lvl_id)) or {}
                n_times = max(1, _int(lvl.get("times")) or 5)
                _mini_checkpoint_locked(st, ev_state, sid, 9, seg_games,
                                        {"fortune_card": {"flag": True}}, now)
                for slot_i in range(1, n_times + 1):
                    rcp = _mini_checkpoint_locked(st, ev_state, sid, 9, seg_games,
                                                  {"fortune_card": {"slot": slot_i}}, now)
                    if rcp.get("code") != 0:
                        break
            elif sg_type == 2:
                # PlaceMonster: pound until the monster dies (remain_hp <= 0);
                # per-hit + kill rewards are granted at each hit (estimated model)
                guard_pm = 0
                while guard_pm < 40:
                    guard_pm += 1
                    rcp = _mini_checkpoint_locked(st, ev_state, sid, 2, seg_games, {}, now)
                    if rcp.get("code") != 0:
                        break
                    if rcp.get("grant"):
                        g_out, _ra, _ba = _grant_pairs(st, rcp["grant"])
                        _afk_record_rewards(acc, g_out)
                    pm_cp = ((rcp.get("checkpoint") or {}).get("place_monster_info") or {})
                    if _int(pm_cp.get("remain_hp")) <= 0:
                        break
            elif sg_type == 1:
                # DigTreasure: dig every footprint cell (non-anchor first, anchor
                # last) of each treasure in order until the level completes
                ds = _dig_state(ev_state, sid, seg_games, _int(ev_state.get("event_id")))
                if ds:
                    for t in ds.get("treasures") or []:
                        anchor = _int(t.get("key"))
                        keys = [k for k in (t.get("cells") or []) if k != anchor] + [anchor]
                        for k in keys:
                            guard_dig = 0
                            while guard_dig < 5:
                                guard_dig += 1
                                b = ds["bricks"].get(str(_int(k))) or {}
                                if _int(b.get("hp")) <= 0:
                                    break
                                rcp = _mini_checkpoint_locked(
                                    st, ev_state, sid, 1, seg_games,
                                    {"dig_treasure_info": {"key": _int(k)}}, now)
                                if rcp.get("code") != 0:
                                    break
            else:
                if sg_type == 4:
                    cparam = {"adventure_pve": {"is_win": False}}
                elif sg_type == 6:
                    cparam = {"cooking_info": {"angle": 0, "option": 2}}
                elif sg_type == 14:
                    lvl_id = _int(seg_games[1]) if len(seg_games) > 1 else 1
                    pc = _punch_cfg().get(str(lvl_id)) or {}
                    wr, tr = _int(pc.get("win_rate")), _int(pc.get("tie_rate"))
                    tot = max(1, wr + tr + _int(pc.get("lose_rate")))
                    x = _RNG.random() * tot
                    result = 1 if x < wr else (2 if x < wr + tr else 3)
                    cparam = {"punch_guess_info": {
                        "result": result, "param": _mp_pack_map({"player_gesture": 1})}}
                elif sg_type == 13:
                    cparam = {"select_box_info": {"select_id": 1}}
                elif sg_type == 12:
                    cparam = {"normal_turntable_info": {}}
                elif sg_type == 7:  # Fishing auto: tier 2 (appraise[0] fish, max depth)
                    lvl_id = _int(seg_games[1]) if len(seg_games) > 1 else 0
                    fcfg = _fishing_cfg().get(str(lvl_id)) or {}
                    ap = [_int(x) for x in (fcfg.get("appraise") or [5, 10])]
                    nfish = ap[0] if ap else 5
                    fid = _int((fcfg.get("fish") or [0])[0])
                    cparam = {"fishing_info": {"level_id": lvl_id,
                                               "items": [{"id": fid}] * nfish,
                                               "max_depth": _int(fcfg.get("max_depth"))}}
                else:  # ClimbTower (3) / festival turntable (10): request carries no params
                    cparam = {}
                guard_cp = 0
                while guard_cp < 10:
                    guard_cp += 1
                    rcp = _mini_checkpoint_locked(st, ev_state, sid, sg_type, seg_games,
                                                  cparam, now)
                    if rcp.get("code") != 0:
                        break
                    if sg_type not in (10, 12):
                        break  # turntables roll until the config 'times' limit
        r = finish_segment(st, tt, sid, opt, now=now)
        if r.get("code") != 0:
            # defensive: drop the stuck event so AFK does not loop forever
            root.pop(_ev_state_key(tt), None)
            return {"ok": True, "rewards": acc, "add_favour": add_favour,
                    "favour": favour, "new_lv": new_lv, "segment_error": r}
        _afk_record_rewards(acc, r.get("rewards") or [])
        _afk_record_rewards(acc, r.get("game_rewards") or [])
        for b in (r.get("bag_add") or []):
            _afk_record_rewards(acc, [b])
            extra_items.append(b)
        add_favour += _int(r.get("add_favour"))
        favour = _int(r.get("favour"))
        new_lv = _int(r.get("new_lv"))
        if r.get("finished"):
            break
    return {"ok": True, "rewards": acc, "add_favour": add_favour,
            "favour": favour, "new_lv": new_lv, "extra_items": extra_items}


def _advance_afk_locked(st, root: dict, now: int, offline: bool = False) -> dict:
    afk = _afk_state(root)
    if not afk:
        return {"steps": 0, "infos": [], "final": None}
    tt = _int(afk.get("travel_type"))
    total = _int(afk.get("total"))
    done = _int(afk.get("done"))
    interval = _afk_interval()
    infos: list[dict] = []
    steps = 0
    changed = False
    while done < total and _int(afk.get("next_ts")) <= int(now):
        step_ts = _int(afk.get("next_ts"))
        run = _auto_run_one_travel(st, root, tt, step_ts)
        if not run.get("ok"):
            afk["_stop_reason"] = run.get("reason") or "step_failed"
            break
        steps += 1
        done += 1
        afk["done"] = done
        _afk_record_rewards(afk.setdefault("rewards", {}), list((run.get("rewards") or {}).items()))
        # _afk_record_rewards handles k/v dicts; convert accumulated pair dict
        if tt == TT_EXPERT:
            ex = afk.get("expert")
            if isinstance(ex, dict):
                ex["add_favour"] = _int(ex.get("add_favour")) + _int(run.get("add_favour"))
                ex["favour"] = _int(run.get("favour"))
                ex["new_lv"] = _int(run.get("new_lv"))
        infos.append({"energy": _int(root.get("energy")),
                      "total_travel_cnt": _int(root.get("total_travel_cnt"))})
        afk["next_ts"] = step_ts + interval
        changed = True
    final = None
    if done >= total or afk.get("_stop_reason") is not None:
        final = _finalize_afk_locked(st, root, is_login=bool(offline))
        changed = True
    if changed:
        st.save()
    return {"steps": steps, "infos": infos, "final": final}


def cancel_afk(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        if not _afk_state(root):
            return {"code": 3503, "reason": "no_afk"}
        payload = _finalize_afk_locked(st, root, is_login=False)
        st.save()
        return {"code": 0, "afk_info": payload}


def tick(srv, conn, now: int | None = None) -> bool:
    """Advance AFK travel steps; push notify_travel_info_update per step and
    notify_travel_afk_info when the AFK session finishes."""
    now = _now() if now is None else int(now)
    st = srv.state
    pushes: list[tuple[str, dict]] = []
    with st.lock:
        if _ensure_locked(st, now):
            st.save()
        root = _root(st.data)
        if _afk_state(root):
            adv = _advance_afk_locked(st, root, now, offline=False)
            for info in adv.get("infos") or []:
                pushes.append(("notify_travel_info_update", info))
            if adv.get("final"):
                pushes.append(("notify_travel_afk_info", adv["final"]))
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return bool(pushes)


def submit_checkpoint(st, tt: int, segment_id: int, param, now: int | None = None) -> dict:
    """Validate and store a mini-game checkpoint for the current segment.

    Supported SmallGameType checkpoints (server-side validation + state):
      4  Adventure        param.adventure_pve.is_win (client battle result)
      6  Cooking          param.cooking_info.{angle, option 1 perfect/2 success/3 fail}
      10 Festival Turntable  param optional; server rolls a weighted slot
      12 Normal Turntable    param.normal_turntable_info={}; server rolls a slot
      13 OpenBox          param.select_box_info.select_id 1..3 (chosen once)
      14 Punch Guess      param.punch_guess_info.{result 1 win/2 tie/3 lose,
                          param=cmsgpack({player_gesture=1..3})}
    Checkpoints are echoed in the response and stored on the event; completion
    happens in finish_segment (branches + mini-game rewards granted once)."""
    now = _now() if now is None else int(now)
    tt, segment_id = _int(tt), _int(segment_id)
    with st.lock:
        _ensure_locked(st, now)
        root = _root(st.data)
        ev_state = _get_ev_state(root, tt)
        if ev_state is None:
            return {"code": 3503, "reason": "no_active_event"}
        queue = [_int(x) for x in (ev_state.get("queue") or []) if _int(x) > 0]
        if not queue or queue[0] != segment_id:
            return {"code": 3503, "reason": "not_current_segment",
                    "expected": queue[0] if queue else 0}
        seg_cfg = _segments().get(str(segment_id)) or {}
        games = seg_cfg.get("sp_games") or []
        gtype = _int(games[0]) if games else 0
        if gtype not in _MINI_TYPES:
            return {"code": 3503, "reason": "minigame_unsupported", "game_type": gtype}
        before_n = len((ev_state.get("checkpoints") or {}).get(str(segment_id)) or [])
        res = _mini_checkpoint_locked(st, ev_state, segment_id, gtype, games, param, now)
        if res.get("code") != 0:
            return res
        grant_out: list = []
        res_add: list = []
        bag_add: list = []
        if res.get("grant"):
            grant_out, res_add, bag_add = _grant_pairs(st, res["grant"])
        st.save()
        cp = res["checkpoint"]
        lst = (ev_state.get("checkpoints") or {}).get(str(segment_id)) or []
        st.audit("travel_submit_checkpoint", category="travel",
                 before={"event_id": _int(ev_state.get("event_id")),
                         "segment_id": segment_id, "checkpoints": before_n},
                 after=cp,
                 detail={"travel_type": tt, "game_type": gtype, "index": len(lst),
                         "game_param": res.get("level_id",
                                               _int(games[1]) if len(games) > 1 else 0),
                         "granted": grant_out})
        out = {"code": 0, "checkpoint": cp}
        if res_add:
            out["res_add"] = res_add
        if bag_add:
            out["bag_add"] = bag_add
        return out


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _emit(srv, conn, res: dict) -> None:
    if res.get("res_del"):
        push(srv, conn, "notify_resource_update", {"type": "del", "data": res["res_del"]})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": res["bag_del"]})
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    if res.get("expert"):
        push(srv, conn, "notify_update_expert_info", {"expert": res["expert"]})


@features.handler("req_travel_info")
def h_travel_info(srv, conn, req):
    res = travel_info(srv.state)
    if res.get("energy_added"):
        push(srv, conn, "notify_resource_update",
             {"type": "add", "data": [{"id": RES_ENERGY, "count": int(res["energy_added"])}]})
    out = {k: v for k, v in res.items() if k != "energy_added"}
    return out


@features.handler("req_travel_recv_energy")
def h_travel_recv_energy(srv, conn, req):
    res = recv_energy(srv.state)
    if res.get("code") != 0:
        return ok(code=res.get("code", 51), energy=res.get("energy", 0))
    _emit(srv, conn, res)
    return ok(energy=res.get("energy", 0))


@features.handler("req_travel_buy_energy")
def h_travel_buy_energy(srv, conn, req):
    res = buy_energy(srv.state)
    if res.get("code") != 0:
        return ok(code=res.get("code", 51), energy=res.get("energy", 0))
    _emit(srv, conn, res)
    return ok(energy=res.get("energy", 0))


@features.handler("req_travel_choice_expert")
def h_travel_choice_expert(srv, conn, req):
    res = choice_expert(srv.state, _int((req or {}).get("expert_id")))
    return ok(code=res.get("code", 0))


@features.handler("req_normal_travel")
def h_normal_travel(srv, conn, req):
    res = start_travel(srv.state, TT_NORMAL)
    if res.get("code") != 0:
        return ok(code=res.get("code", 51))
    _emit(srv, conn, res)
    return ok(event=res["event"])


@features.handler("req_expert_travel")
def h_expert_travel(srv, conn, req):
    res = start_travel(srv.state, TT_EXPERT)
    if res.get("code") != 0:
        return ok(code=res.get("code", 51))
    _emit(srv, conn, res)
    return ok(event=res["event"])


@features.handler("req_travel_finish_segment")
def h_travel_finish_segment(srv, conn, req):
    req = req or {}
    res = finish_segment(srv.state, _int(req.get("travel_type")), _int(req.get("segment_id")),
                         _int(req.get("option")))
    if res.get("code") != 0:
        return ok(code=res.get("code", 51))
    _emit(srv, conn, res)
    out = {
        "rewards": res.get("rewards") or [], "add_favour": _int(res.get("add_favour")),
        "favour": _int(res.get("favour")), "old_lv": _int(res.get("old_lv")),
        "new_lv": _int(res.get("new_lv")), "game_rewards": res.get("game_rewards") or [],
    }
    if res.get("cur_event") is not None:
        out["cur_event"] = res["cur_event"]
    return out


@features.handler("req_travel_record")
def h_travel_record(srv, conn, req):
    req = req or {}
    res = get_records(srv.state, _int(req.get("travel_type")), _int(req.get("start_idx")))
    return {"code": 0, "travel_type": res.get("travel_type", 0),
            "records": res.get("records") or [], "is_eof": bool(res.get("is_eof"))}


@features.handler("req_travel_expert_memory")
def h_travel_expert_memory(srv, conn, req):
    res = get_expert_memory(srv.state, _int((req or {}).get("expert_id")))
    return {"code": 0, "event_list": res.get("event_list") or []}


@features.handler("req_travel_submit_checkpoint")
def h_travel_submit_checkpoint(srv, conn, req):
    req = req or {}
    res = submit_checkpoint(srv.state, _int(req.get("travel_type")),
                            _int(req.get("segment_id")), req.get("param"))
    if int(res.get("code") or 0) == 0 and res.get("checkpoint") is not None:
        if res.get("res_add") or res.get("bag_add"):
            _emit(srv, conn, res)
        # binary msgpack params go out as raw bytes
        return ok(code=0, checkpoint=_wire_checkpoint(res["checkpoint"]))
    # no `checkpoint` field on errors: client views check code / nil checkpoint
    return ok(code=int(res.get("code") or 3503))


@features.handler("req_normal_travel_afk")
def h_travel_normal_afk(srv, conn, req):
    res = start_afk(srv.state, TT_NORMAL, 0, _int((req or {}).get("cnt")))
    return ok(code=int(res.get("code") or 0))


@features.handler("req_expert_travel_afk")
def h_travel_expert_afk(srv, conn, req):
    req = req or {}
    res = start_afk(srv.state, TT_EXPERT, _int(req.get("expert_id")), _int(req.get("cnt")))
    return ok(code=int(res.get("code") or 0))


@features.handler("req_cancel_travel_afk")
def h_travel_cancel_afk(srv, conn, req):
    res = cancel_afk(srv.state)
    if res.get("code") == 0 and res.get("afk_info"):
        push(srv, conn, "notify_travel_afk_info", res["afk_info"])
    return ok(code=int(res.get("code") or 0))


@features.handler("req_travel_atk_info_noted")
def h_travel_atk_info_noted(srv, conn, req):
    return ok()
