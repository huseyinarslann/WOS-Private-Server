# -*- coding: utf-8 -*-
"""Base War / Castle Battle (req_base_war_*) — natural-start engine integration.

Config: tools/base_war_config.json (gen_base_war_config.py; client v1.35.46
base_war_build/config/guardian_c/status_c/dan...).

Natural-start state (data["base_war"]) reuses the persisted mock dict and adds
lazily:
  * troops {"1"|"2": {troop_index, base_id, hero_ids[3], soldier_setting
    {shield_count, spear_count, archer_count, capacity}, power, dispatched,
    garrison_base_id, garrison_ts, attack_used, attack_begin_ts}}
  * guardians {"<base_id>": {uid, troop_index, ts}}, guardian_logs [],
    operation_logs []
  * enemy_bases {"<layout>_<aid>_<base_id>": {layout_id, aid, base_id,
    defenders: [{uid, troop_index, power, projected_rating, is_guardian,
    max_hp, hp, state, soldier_setting, ...}]}}  (projected enemy teams)
  * reports [{id, cover, payload, battlefield_id, share_key, atk_won,
    stars_changed}], next_report, last_result, score
  * in_battlefield, match_aid (enemy alliance aid; defaults own+10000 when
    legacy placeholder equals own aid)

Real rules implemented:
  * set_troop: troop_index 1/2, base_id in current layout, base_id locked once
    set, exactly 3 distinct recruited heroes not used by the other troop,
    soldier counts non-negative, total > 0, total <= capacity <= real troop
    limit, per-type counts <= owned idle soldiers; power from the real engine
    side rating of the formation; audit base_war_set_troop.
  * dispatch_troop: configured/valid troop, base_id matches troop base,
    base in layout; marks dispatched/garrison_base_id; audit.
  * attack_base (fight_type 1 normal / 2 practice): validates real attacker
    formation, target enemy base/defender (alive, 1-based power rank), runs
    the original engine (battletype 31 Base_War) vs enemy base defender
    (projected enemy team) with real attacker heroes/gear/skills/soldiers +
    expert_effect_map, builds full battle_report (statistics/battle_buff from
    engine) and stores it; normal attacks update defender HP (1 per victory;
    hp<=0 kills team, base destroyed at 0 alive), defender state decay from
    base_war_status_c on defeat, base stars from troop_property /
    guardian_extra_property, attack usage from initial_attack_times +
    recovered attack_times_recover, kill_score from real enemy casualties,
    last_result and audit base_war_attack_base.  Practice leaves persistent
    base/defender state and attack counters unchanged.
  * report endpoints: get_my_reports / get_base_reports /
    get_alliance_reports return real covers; get_report_detail /
    get_alliance_report_detail / share_report_detail encode the stored full
    battle_report payload to binary content.

Non-natural states (legacy fixtures / smoke) delegate to the previous
features_war handlers unchanged.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import features
import live_state
from features import ok, push

_CFG = None
MOCK_UID = 200217707
MOCK_AID = 10001
E_COND = 3503
BASE_WAR_BATTLE_TYPE = 31
MAX_REPORTS = 100
GUARDIAN_TOP_N = 5

_NAMES = (
    "req_base_war_set_troop", "req_base_war_dispatch_troop",
    "req_base_war_relocate_troops", "req_base_war_set_guardian",
    "req_base_war_get_guardian_details", "req_base_war_get_guardian_logs",
    "req_base_war_guardians_detail", "req_base_war_attack_base",
    "req_base_war_base_detail", "req_base_war_get_base_troops",
    "req_base_war_get_garrison_threshold", "req_base_war_get_troop_detail",
    "req_base_war_get_defense_formation",
    "req_base_war_get_self_troop_formation",
    "req_base_war_get_my_reports", "req_base_war_get_base_reports",
    "req_base_war_get_alliance_reports", "req_base_war_get_report_detail",
    "req_base_war_get_alliance_report_detail",
    "req_base_war_share_report_detail",
    "req_base_war_get_last_battlefield_result",
    "req_base_war_get_operation_logs", "req_base_war_get_match_status",
    "req_base_war_enter_battlefield", "req_base_war_exit_battlefield",
    "req_base_war_mvp_rank_list", "req_base_war_like_mvp",
    "req_base_war_rank", "req_base_war_get_prepare_invite_uids",
    "req_base_war_send_prepare_invite",
)


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def _hash(*vals) -> int:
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


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "base_war_config.json"
        _CFG = json.loads(p.read_text("utf-8"))
    return _CFG


def _natural(st) -> bool:
    return bool(isinstance(getattr(st, "data", None), dict)
                and st.data.get("natural_start"))


def _bw(st) -> dict:
    bw = st.data.get("base_war")
    if not isinstance(bw, dict):
        bw = {}
        st.data["base_war"] = bw
    for k, dv in (("in_battlefield", False), ("stage", 1), ("layout_id", 1),
                  ("grade", 1), ("score", 0), ("troops", {}),
                  ("base_troops", {}), ("guardian", None), ("reports", []),
                  ("next_report", 1), ("last_result", {}), ("is_match", True),
                  ("match_aid", MOCK_AID), ("mvp_likes", 0),
                  ("guardians", {}), ("guardian_logs", []),
                  ("operation_logs", [])):
        if k not in bw or bw[k] is None and k in ("troops", "reports", "guardians"):
            bw[k] = copy.deepcopy(dv)
    return bw


def _own_aid(st) -> int:
    al = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return _int(al.get("aid"), MOCK_AID) or MOCK_AID


def _own_abbr(st) -> str:
    al = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return str(al.get("abbr") or "")


def _own_name(st) -> str:
    al = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    return str(al.get("name") or "")


def _enemy_aid(st, bw) -> int:
    own = _own_aid(st)
    aid = _int(bw.get("enemy_aid"), 0)
    if aid <= 0:
        ma = _int(bw.get("match_aid"), 0)
        aid = ma if (ma > 0 and ma != own) else (own + 10000)
        bw["enemy_aid"] = aid
    return aid


def _layout_id(st, bw) -> int:
    lid = _int(bw.get("layout_id"), 1) or 1
    if str(lid) not in (config().get("layout") or {}):
        lid = 1
    return lid


def _base_row(layout_id: int, base_id: int) -> dict | None:
    idx = ((config().get("base_index") or {}).get(str(int(layout_id))) or {}).get(str(int(base_id)))
    if idx is None:
        return None
    try:
        return config()["bases"][int(idx) - 1]
    except Exception:  # noqa: BLE001
        return None


def _base_ids(layout_id: int) -> list[int]:
    lay = (config().get("layout") or {}).get(str(int(layout_id))) or {}
    return [int(x) for x in (lay.get("base_ids") or [])]


def _owned_idle_counts(data: dict) -> dict:
    counts = {1: 0, 2: 0, 3: 0}
    idle = ((data.get("soldiers") or {}).get("idle") or {})
    for sid_s, c in idle.items():
        sid = _int(sid_s)
        t = sid // 10000
        if t in counts and _int(c) > 0:
            counts[t] += _int(c)
    return counts


def _troop_limit(data: dict) -> int:
    try:
        import research
        return max(1, int(research.troop_limit(data, base=500)))
    except Exception:  # noqa: BLE001
        return 500


def _int_list(raw) -> list[int]:
    if isinstance(raw, (list, tuple)):
        return [_int(x) for x in raw]
    if isinstance(raw, dict):
        out = []
        for v in raw.values():
            if isinstance(v, dict):
                out.append(_int(v.get("v", v.get("uid", 0))))
            else:
                out.append(_int(v))
        return out
    if raw is None:
        return []
    return [_int(raw)]


def _troop_ref(raw) -> dict:
    if isinstance(raw, dict):
        return {"uid": _int(raw.get("uid", raw.get("k", 0))),
                "troop_index": _int(raw.get("troop_index", raw.get("v", 0)))}
    return {"uid": 0, "troop_index": 0}


def _soldier_setting(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    out = {
        "shield_count": _int(raw.get("shield_count"), 0),
        "spear_count": _int(raw.get("spear_count"), 0),
        "archer_count": _int(raw.get("archer_count"), 0),
        "capacity": _int(raw.get("capacity"), 0),
    }
    if any(out[k] < 0 for k in ("shield_count", "spear_count", "archer_count", "capacity")):
        return None
    return out


def _validate_troop(st, bw, idx: int, *, base_id: int, hero_ids_raw, soldier_raw,
                    ignore_existing_lock: bool = False):
    """Return (error_str|None, normalized dict)."""
    if idx not in (1, 2):
        return "bad_troop_index", {}
    layout = _layout_id(st, bw)
    if _base_row(layout, base_id) is None:
        return "bad_base_id", {}
    troops = bw.get("troops") if isinstance(bw.get("troops"), dict) else {}
    old = troops.get(str(idx)) if isinstance(troops.get(str(idx)), dict) else {}
    if (not ignore_existing_lock and _int(old.get("base_id"), 0) > 0
            and _int(old.get("base_id")) != base_id):
        return "base_locked", {}
    heroes = _int_list(hero_ids_raw)
    if len(heroes) != 3 or any(h <= 0 for h in heroes):
        return "need_3_heroes", {}
    if len(set(heroes)) != 3:
        return "duplicate_hero", {}
    recruited = set()
    for k, h in (st.data.get("heroes") or {}).items():
        if isinstance(h, dict):
            recruited.add(_int(h.get("id") or k))
    if any(h not in recruited for h in heroes):
        return "hero_not_recruited", {}
    other = troops.get(str(3 - idx)) if isinstance(troops.get(str(3 - idx)), dict) else {}
    other_heroes = set(_int_list(other.get("hero_ids"))) if other else set()
    if other_heroes and any(h in other_heroes for h in heroes):
        return "hero_used_other_troop", {}
    setting = _soldier_setting(soldier_raw)
    if setting is None:
        return "bad_soldier_setting", {}
    total = setting["shield_count"] + setting["spear_count"] + setting["archer_count"]
    if total <= 0:
        return "zero_soldiers", {}
    if setting["capacity"] <= 0 or total > setting["capacity"]:
        return "capacity_too_small", {}
    if setting["capacity"] > _troop_limit(st.data):
        return "capacity_over_limit", {}
    owned = _owned_idle_counts(st.data)
    other_setting = other.get("soldier_setting") if isinstance(other, dict) else None
    for t, key in ((1, "shield_count"), (2, "spear_count"), (3, "archer_count")):
        used_other = _int(other_setting.get(key)) if isinstance(other_setting, dict) else 0
        if setting[key] + used_other > owned.get(t, 0):
            return "soldier_not_enough", {}
    pairs = [[i + 1, h] for i, h in enumerate(heroes)]
    counts = {1: setting["shield_count"], 2: setting["spear_count"],
              3: setting["archer_count"]}
    import battle_stats as _bs
    side, alloc = _bs.side_with_counts_alloc(st.data, pairs, counts)
    if not side:
        return "side_build_failed", {}
    power = _int(_bs.side_rating(side))
    return None, {"hero_ids": heroes, "soldier_setting": setting,
                  "power": power, "pairs": pairs, "counts": counts}


def _configured_troop(st, bw, idx: int):
    """Validate stored troop against current state; return (err, troop, side,
    alloc, form)."""
    troops = bw.get("troops") if isinstance(bw.get("troops"), dict) else {}
    t = troops.get(str(idx))
    if not isinstance(t, dict) or not t.get("hero_ids"):
        return "troop_not_set", None, None, None, None
    err, d = _validate_troop(
        st, bw, idx, base_id=_int(t.get("base_id")),
        hero_ids_raw=t.get("hero_ids"), soldier_raw=t.get("soldier_setting"),
        ignore_existing_lock=True)
    if err:
        return err, None, None, None, None
    import battle_stats as _bs
    side, alloc = _bs.side_with_counts_alloc(st.data, d["pairs"], d["counts"])
    if not side:
        return "side_build_failed", None, None, None, None
    form = {"hero_ids": d["pairs"], "counts": d["counts"],
            "power": _int(_bs.side_rating(side))}
    return None, t, side, alloc, form


def _audit(st, action: str, before=None, after=None, detail=None):
    if st is None or getattr(st, "db", None) is None:
        return
    try:
        st.audit(action, category="base_war", before=before or {},
                 after=after or {}, detail=detail or {})
    except Exception:  # noqa: BLE001
        pass


def _save(st):
    try:
        st.save()
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# base state helpers (own real troops + projected enemy defenders)
# ---------------------------------------------------------------------------

def _team_counts_for_limit(owned: dict, limit: int) -> dict:
    """Cap owned idle per-type counts to the real troop limit (max team
    capacity) preserving proportions across the three army types."""
    owned = {t: max(0, _int((owned or {}).get(t))) for t in (1, 2, 3)}
    total = sum(owned.values())
    cap = max(1, _int(limit, 500))
    if total <= cap:
        return owned
    out = {}
    used = 0
    for t in (1, 2, 3):
        c = owned[t] * cap // total
        out[t] = c
        used += c
    rem = cap - used
    for t in sorted((1, 2, 3), key=lambda x: (-owned[x], x)):
        if rem <= 0:
            break
        if out[t] < owned[t]:
            out[t] += 1
            rem -= 1
    return out


def _best_team_rating(st) -> int:
    import battle_stats as _bs
    data = st.data
    heroes = _bs.strongest_heroes(data, limit=3)
    counts = _team_counts_for_limit(_owned_idle_counts(data), _troop_limit(data))
    if heroes:
        pairs = [[i + 1, h] for i, h in enumerate(heroes)]
        side, _alloc = _bs.side_with_counts_alloc(data, pairs, counts)
        if side:
            r = _int(_bs.side_rating(side))
            if r > 0:
                return r
    try:
        return max(9, _int(live_state.compute_power(data)) // 10)
    except Exception:  # noqa: BLE001
        return 1000


def _make_enemy_base(st, bw, layout_id: int, aid: int, base_id: int, row: dict) -> dict:
    import battle_stats as _bs
    layout_id = int(layout_id)
    aid = int(aid)
    base_id = int(base_id)
    target_rating = max(9, int(round(_best_team_rating(st) * (0.10 + 0.25 * _int(row.get("level"), 1)))))
    projected = _bs.projected_army_side(target_rating, units=3, soldier_num=10, hero_cid=59002)
    power = _int(_bs.side_rating(projected))
    n = max(1, min(3, _int(row.get("guardian_level"), 1)))
    def_max = _int(row.get("defender_max_hp"), 5)
    guard_extra = _int(row.get("guardian_extra_max_hp"), 1)
    uid_base = (aid % 100000) * 1000 + base_id * 10
    defenders = []
    ts = _now()
    for idx in range(1, n + 1):
        is_g = (idx == 1)
        max_hp = def_max + (guard_extra if is_g else 0)
        defenders.append({
            "uid": uid_base + idx, "troop_index": idx, "base_id": base_id,
            "aid": aid, "power": power, "projected_rating": target_rating,
            "hero_ids": [],
            "soldier_setting": {"shield_count": 10, "spear_count": 10,
                                "archer_count": 10, "capacity": 30},
            "is_guardian": is_g, "max_hp": max_hp, "hp": max_hp,
            "state": 10000, "garrison_ts": ts - idx, "projected": True,
        })
    return {"key": "%d_%d_%d" % (layout_id, aid, base_id),
            "layout_id": layout_id, "aid": aid, "base_id": base_id,
            "row": _int(row.get("row"), 0), "defenders": defenders,
            "target_rating": target_rating, "projected": True}


def _enemy_base(st, bw, base_id: int) -> dict | None:
    layout = _layout_id(st, bw)
    row = _base_row(layout, base_id)
    if row is None:
        return None
    aid = _enemy_aid(st, bw)
    eb = bw.get("enemy_bases")
    if not isinstance(eb, dict):
        eb = {}
        bw["enemy_bases"] = eb
    key = "%d_%d_%d" % (layout, aid, int(base_id))
    base = eb.get(key)
    if not isinstance(base, dict):
        base = _make_enemy_base(st, bw, layout, aid, int(base_id), row)
        eb[key] = base
    return base


def _own_base_defenders(st, bw, base_id: int) -> list[dict]:
    layout = _layout_id(st, bw)
    row = _base_row(layout, base_id)
    if row is None:
        return []
    troops = bw.get("troops") if isinstance(bw.get("troops"), dict) else {}
    guardians = bw.get("guardians") if isinstance(bw.get("guardians"), dict) else {}
    gref = guardians.get(str(int(base_id))) if isinstance(guardians.get(str(int(base_id))), dict) else {}
    out = []
    for idx in (1, 2):
        t = troops.get(str(idx))
        if not isinstance(t, dict) or not t.get("dispatched"):
            continue
        if _int(t.get("garrison_base_id")) != int(base_id):
            continue
        is_g = (_int(gref.get("uid"), MOCK_UID) == MOCK_UID
                and _int(gref.get("troop_index")) == idx)
        max_hp = _int(row.get("defender_max_hp"), 5) + (
            _int(row.get("guardian_extra_max_hp"), 1) if is_g else 0)
        out.append({
            "uid": MOCK_UID, "troop_index": idx, "base_id": int(base_id),
            "aid": _own_aid(st), "power": _int(t.get("power")),
            "hero_ids": _int_list(t.get("hero_ids")),
            "soldier_setting": copy.deepcopy(t.get("soldier_setting") or {}),
            "is_guardian": is_g, "max_hp": max_hp, "hp": max_hp,
            "state": 10000, "garrison_ts": _int(t.get("garrison_ts")),
            "projected": False,
        })
    out.sort(key=lambda d: (-_int(d.get("power")), _int(d.get("troop_index"))))
    for i, d in enumerate(out, 1):
        d["march_idx"] = i
    return out


def _enemy_base_defenders_sorted(base: dict) -> list[dict]:
    ds = [d for d in (base.get("defenders") or []) if isinstance(d, dict)]
    ds.sort(key=lambda d: (-_int(d.get("power")), _int(d.get("troop_index"))))
    for i, d in enumerate(ds, 1):
        d["_rank"] = i
    return ds


def _base_stars(row: dict, defenders: list[dict]) -> int:
    total = 0
    for d in defenders:
        if _int(d.get("hp"), 0) <= 0:
            continue
        if d.get("is_guardian"):
            total += _int(row.get("defender_star"), 0) + _int(row.get("guardian_extra_star"), 0)
        else:
            total += _int(row.get("defender_star"), 0)
    return total


def _all_defenders(st, bw, aid: int, base_id: int):
    """Return (row, defenders) for own/enemy base or (None, [])."""
    layout = _layout_id(st, bw)
    row = _base_row(layout, base_id)
    if row is None:
        return None, []
    own = _own_aid(st)
    enemy = _enemy_aid(st, bw)
    if aid == own:
        return row, _own_base_defenders(st, bw, base_id)
    if aid == enemy:
        base = _enemy_base(st, bw, base_id)
        return row, (_enemy_base_defenders_sorted(base) if base else [])
    return None, []


def _hero_map_for_ids(st, hero_ids) -> list[dict]:
    heroes = st.data.get("heroes") or {}
    out = []
    for pos, hid in enumerate(_int_list(hero_ids), 1):
        hd = heroes.get(str(hid))
        if not isinstance(hd, dict):
            continue
        out.append({"pos": pos, "hero": {
            "id": int(hid), "lev": max(1, _int(hd.get("lev"), 1)),
            "star": _int(hd.get("star")), "skills": [],
            "elv": _int(hd.get("elv")),
            "training_lev": _int(hd.get("training_lev"))}})
    return out


def _soldier_map_for_setting(st, setting, default_counts: bool = False) -> list[dict]:
    setting = setting if isinstance(setting, dict) else {}
    best = {}
    idle = ((st.data.get("soldiers") or {}).get("idle") or {})
    for sid_s, cnt in idle.items():
        sid = _int(sid_s)
        t = sid // 10000
        if t in (1, 2, 3) and _int(cnt) > 0 and sid > best.get(t, 0):
            best[t] = sid
    out = []
    for t, key in ((1, "shield_count"), (2, "spear_count"), (3, "archer_count")):
        c = _int(setting.get(key)) if setting else 0
        if default_counts and c <= 0:
            c = 10
        if c > 0:
            out.append({"id": int(best.get(t, 10000 * t + 100)), "star": 0, "count": c})
    return out


def _troop_detail_payload(st, *, uid: int, troop_index: int, power: int,
                          hero_ids, setting, projected: bool = False) -> dict:
    if projected:
        hero_map = []
        soldier_map = _soldier_map_for_setting(st, setting, default_counts=True)
    else:
        hero_map = _hero_map_for_ids(st, hero_ids)
        soldier_map = _soldier_map_for_setting(st, setting)
    return {
        "troop_ref": {"uid": _int(uid), "troop_index": _int(troop_index)},
        "power": _int(power),
        "hero_map": hero_map,
        "soldier_map": soldier_map,
    }


def _defense_troop_payload(row: dict, d: dict) -> dict:
    return {
        "troop_ref": {"uid": _int(d.get("uid")), "troop_index": _int(d.get("troop_index"))},
        "power": _int(d.get("power")),
        "hero_ids": _int_list(d.get("hero_ids")),
        "soldier_setting": copy.deepcopy(d.get("soldier_setting") or {}),
    }


def _status_dec(cur: int) -> int:
    cur = _int(cur)
    for r in (config().get("status_c") or []):
        if _int(r.get("status_req")) < cur:
            return _int(r.get("status_per_decrease"))
    rows = config().get("status_c") or []
    return _int(rows[-1].get("status_per_decrease")) if rows else 0


def _attack_available(t: dict, now: int) -> tuple[int, int]:
    cfg = config().get("config") or {}
    initial = _int(cfg.get("initial_attack_times"), 3)
    rec = list(cfg.get("attack_times_recover") or [7200, 7])
    interval = max(1, _int(rec[0], 7200) if len(rec) > 0 else 7200)
    max_rec = max(0, _int(rec[1], 7) if len(rec) > 1 else 7)
    begin = _int(t.get("attack_begin_ts"), 0)
    if begin <= 0:
        begin = now
        t["attack_begin_ts"] = begin
    used = _int(t.get("attack_used"), 0)
    recovered = min(max_rec, max(0, (int(now) - begin) // interval))
    return max(0, initial + recovered - used), used


def _report_items(bw: dict) -> list[dict]:
    rows = []
    for r in (bw.get("reports") or []):
        if not isinstance(r, dict):
            continue
        cov = r.get("cover")
        pay = r.get("payload")
        if isinstance(cov, dict) and isinstance(pay, dict):
            rows.append(r)
    rows.sort(key=lambda r: -_int(r.get("id")))
    return rows


def _find_report(bw: dict, rid: int) -> dict | None:
    for r in _report_items(bw):
        if _int(r.get("id")) == int(rid):
            return r
    return None


def _encode_report(srv, payload: dict) -> bytes:
    try:
        raw = srv.c2s.encode("battle_report", payload)
        return bytes(raw)
    except Exception as e:  # noqa: BLE001
        try:
            print("[base_war] battle_report encode failed: %r" % (e,), flush=True)
        except Exception:  # noqa: BLE001
            pass
        return b""


def _projected_meta(st, aid: int, side: dict, alloc: list, power: int) -> dict:
    import arena_slg as _aslg
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    sids = {str(t): {"id": _aslg._default_soldier_id(t), "star": 0} for t in (1, 2, 3)}
    return {
        "player": {"uid": 0, "lv": 30, "nickName": "", "image": 0,
                   "abbr": "", "power": _int(power), "custom_image": "",
                   "skin_map": [], "kid": 0},
        "member_id": _int(aid), "heroes": [], "experts": [],
        "equipment_info": [], "ext_soldier_skills": [], "buff": [],
        "slots": slots, "soldier_ids": sids,
    }


def _enemy_defender_side(st, d: dict):
    import battle_stats as _bs
    score = _int(d.get("projected_rating"), 0)
    side = _bs.projected_army_side(max(9, score), units=3, soldier_num=10, hero_cid=59002)
    alloc = _bs.alloc_from_side(st.data, side)
    return side, alloc, _int(_bs.side_rating(side))


def _alliance_star_totals(st, bw) -> tuple[int, int, int, int]:
    layout = _layout_id(st, bw)
    own_stars = 0
    enemy_stars = 0
    own_power = 0
    enemy_power = 0
    for bid in _base_ids(layout):
        row = _base_row(layout, bid)
        if not row:
            continue
        od = _own_base_defenders(st, bw, bid)
        own_stars += _base_stars(row, od)
        own_power += sum(_int(x.get("power")) for x in od if _int(x.get("hp")) > 0)
        eb = _enemy_base(st, bw, bid)
        ed = eb.get("defenders") if isinstance(eb, dict) else []
        enemy_stars += _base_stars(row, ed or [])
        enemy_power += sum(_int(x.get("power")) for x in (ed or [])
                           if _int(x.get("hp")) > 0)
    return own_stars, enemy_stars, own_power, enemy_power


def _build_last_result(st, bw, *, atk_won: bool, kill_score: int, report_id: int,
                       own_stars: int, enemy_stars: int, own_power: int,
                       enemy_power: int, star_before: int, star_after: int) -> dict:
    own_aid = _own_aid(st)
    enemy_aid = _enemy_aid(st, bw)
    al = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
    grade = _int(bw.get("grade"), 1)
    result = {
        "is_win": 2 if atk_won else 3,
        "mvps": [{"uid": MOCK_UID, "aid": own_aid, "abbr": _own_abbr(st),
                  "type": 1, "val": _int(kill_score),
                  "self_like_count": _int(bw.get("mvp_likes"), 0)}],
        "alliances": {
            str(own_aid): {"aid": own_aid, "kid": int(live_state.WORLD_KID),
                           "name": _own_name(st), "abbr": _own_abbr(st),
                           "flag": _int(al.get("flag"), 0),
                           "flag_bg": _int(al.get("flag_bg"), 0),
                           "star": _int(own_stars), "old_grade": grade,
                           "grade": grade, "old_star": _int(own_stars),
                           "power": _int(own_power)},
            str(enemy_aid): {"aid": enemy_aid, "kid": 0, "name": "",
                             "abbr": "", "flag": 0, "flag_bg": 0,
                             "star": _int(enemy_stars), "old_grade": grade,
                             "grade": grade, "old_star": _int(enemy_stars),
                             "power": _int(enemy_power)},
        },
        "self_data": [
            {"type": 1, "val": _int(kill_score), "is_new_record": False},
            {"type": 3, "val": 1 if atk_won else 0, "is_new_record": False},
        ],
        "has_troop": any(isinstance(t, dict) and t.get("hero_ids")
                         for t in (bw.get("troops") or {}).values()),
        "report_id": _int(report_id),
        "score": _int(bw.get("score"), 0),
        "star_before": _int(star_before),
        "star_after": _int(star_after),
    }
    return result


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _reg(*names):
    def deco(fn):
        for n in names:
            old = features.HANDLERS.get(n)

            def make(old=old, fn=fn):
                def h(srv, conn, req):
                    if not _natural(srv.state):
                        if old is not None:
                            return old(srv, conn, req)
                        return ok(code=E_COND)
                    return fn(srv, conn, req)
                h.__name__ = fn.__name__
                return h
            features.handler(n)(make())
        return fn
    return deco


@_reg("req_base_war_set_troop")
def h_set_troop(srv, conn, req):
    req = req or {}
    st = srv.state
    idx = _int(req.get("troop_index"), 0)
    base_id = _int(req.get("base_id"), 0)
    with st.lock:
        bw = _bw(st)
        err, d = _validate_troop(st, bw, idx, base_id=base_id,
                                 hero_ids_raw=req.get("hero_ids"),
                                 soldier_raw=req.get("soldier_setting"))
        if err:
            return ok(code=E_COND)
        troops = bw.get("troops") if isinstance(bw.get("troops"), dict) else {}
        if not isinstance(bw.get("troops"), dict):
            bw["troops"] = troops
        old = troops.get(str(idx)) if isinstance(troops.get(str(idx)), dict) else {}
        same_base = _int(old.get("base_id")) == base_id
        t = {
            "troop_index": idx, "base_id": base_id,
            "hero_ids": d["hero_ids"],
            "soldier_setting": dict(d["soldier_setting"]),
            "power": d["power"],
            "dispatched": bool(old.get("dispatched")) if same_base else False,
            "garrison_base_id": _int(old.get("garrison_base_id"), 0) if same_base else 0,
            "garrison_ts": _int(old.get("garrison_ts"), 0) if same_base else 0,
            "attack_used": _int(old.get("attack_used"), 0) if same_base else 0,
            "attack_begin_ts": _int(old.get("attack_begin_ts"), 0) if same_base else 0,
        }
        troops[str(idx)] = t
        _save(st)
        _audit(st, "base_war_set_troop",
               before={"troop_index": idx, "base_id": _int(old.get("base_id")),
                       "hero_ids": _int_list(old.get("hero_ids"))},
               after={"troop_index": idx, "base_id": base_id,
                      "hero_ids": d["hero_ids"], "soldier_setting": d["soldier_setting"],
                      "power": d["power"]},
               detail={"layout_id": _layout_id(st, bw), "ts": _now()})
    return ok(code=0)


@_reg("req_base_war_dispatch_troop")
def h_dispatch_troop(srv, conn, req):
    req = req or {}
    st = srv.state
    idx = _int(req.get("troop_index"), 0)
    base_id = _int(req.get("base_id"), 0)
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        if _base_row(layout, base_id) is None:
            return ok(code=E_COND)
        err, t, side, alloc, form = _configured_troop(st, bw, idx)
        if err or not t:
            return ok(code=E_COND)
        if _int(t.get("base_id")) != base_id:
            return ok(code=E_COND)
        old = {"dispatched": bool(t.get("dispatched")),
               "garrison_base_id": _int(t.get("garrison_base_id"))}
        t["dispatched"] = True
        t["garrison_base_id"] = base_id
        t["garrison_ts"] = _now()
        t["power"] = form["power"]
        _save(st)
        _audit(st, "base_war_dispatch_troop", before=old,
               after={"dispatched": True, "garrison_base_id": base_id,
                      "power": t["power"]},
               detail={"troop_index": idx, "base_id": base_id, "ts": _now()})
    return ok(code=0)


@_reg("req_base_war_relocate_troops")
def h_relocate_troops(srv, conn, req):
    req = req or {}
    st = srv.state
    target = _int(req.get("target_base_id"), 0)
    refs = req.get("troop_refs") or []
    if isinstance(refs, dict):
        refs = list(refs.values())
    if not isinstance(refs, list) or not refs:
        return ok(code=E_COND)
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        row = _base_row(layout, target)
        if row is None:
            return ok(code=E_COND)
        parsed = [_troop_ref(r) for r in refs]
        for r in parsed:
            if _int(r.get("uid")) != MOCK_UID or _int(r.get("troop_index")) not in (1, 2):
                return ok(code=E_COND)
        done = []
        for r in parsed:
            idx = _int(r.get("troop_index"))
            err, t, side, alloc, form = _configured_troop(st, bw, idx)
            if err or not t:
                return ok(code=E_COND)
            done.append((idx, t, form))
        logs = bw.get("operation_logs")
        if not isinstance(logs, list):
            logs = []
            bw["operation_logs"] = logs
        for idx, t, form in done:
            from_base = _int(t.get("garrison_base_id"), 0)
            t["base_id"] = target
            t["garrison_base_id"] = target
            t["dispatched"] = True
            t["garrison_ts"] = _now()
            t["power"] = form["power"]
            logs.append({
                "troop_ref": {"uid": MOCK_UID, "troop_index": idx},
                "from_base_id": from_base, "to_base_id": target,
                "operator_uid": MOCK_UID, "ts": _now(),
                "operator_name": str(st.data.get("nickname") or ""),
                "target_name": str(st.data.get("nickname") or ""),
            })
        del logs[:-100]
        _save(st)
        _audit(st, "base_war_relocate_troops", after={"target_base_id": target,
                                                      "troops": [x[0] for x in done]},
               detail={"ts": _now()})
    return ok(code=0)


@_reg("req_base_war_set_guardian")
def h_set_guardian(srv, conn, req):
    req = req or {}
    st = srv.state
    base_id = _int(req.get("base_id"), 0)
    ref = _troop_ref(req.get("troop_ref"))
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        row = _base_row(layout, base_id)
        if row is None:
            return ok(code=E_COND)
        defenders = _own_base_defenders(st, bw, base_id)
        if not defenders:
            return ok(code=E_COND)
        target = next((d for d in defenders
                       if _int(d.get("uid")) == _int(ref.get("uid"))
                       and _int(d.get("troop_index")) == _int(ref.get("troop_index"))), None)
        if target is None:
            return ok(code=E_COND)
        top = defenders[:max(1, min(GUARDIAN_TOP_N, len(defenders)))]
        if not any(d is target for d in top):
            return ok(code=E_COND)
        guardians = bw.get("guardians")
        if not isinstance(guardians, dict):
            guardians = {}
            bw["guardians"] = guardians
        prev = guardians.get(str(base_id)) if isinstance(guardians.get(str(base_id)), dict) else None
        guardians[str(base_id)] = {"uid": _int(ref.get("uid")),
                                   "troop_index": _int(ref.get("troop_index")),
                                   "ts": _now()}
        glogs = bw.get("guardian_logs")
        if not isinstance(glogs, list):
            glogs = []
            bw["guardian_logs"] = glogs
        glogs.append({
            "base_id": base_id,
            "troop_ref": {"uid": _int(ref.get("uid")),
                          "troop_index": _int(ref.get("troop_index"))},
            "prev_troop_ref": {"uid": _int(prev.get("uid")) if prev else 0,
                               "troop_index": _int(prev.get("troop_index")) if prev else 0},
            "operator_uid": MOCK_UID,
            "operator_name": str(st.data.get("nickname") or ""),
            "target_name": str(st.data.get("nickname") or ""),
            "prev_target_name": str(st.data.get("nickname") or "") if prev else "",
            "ts": _now(), "type": 2 if prev else 1, "prev_base_id": 0,
        })
        del glogs[:-100]
        _save(st)
        _audit(st, "base_war_set_guardian", before=prev or {},
               after=dict(guardians[str(base_id)]),
               detail={"base_id": base_id, "ts": _now()})
    return ok(code=0)


@_reg("req_base_war_attack_base")
def h_attack_base(srv, conn, req):
    req = req or {}
    st = srv.state
    now = _now()
    idx = _int(req.get("troop_index"), 0)
    target_aid = _int(req.get("aid"), 0)
    base_id = _int(req.get("base_id"), 0)
    march_idx = _int(req.get("march_idx"), 0)
    fight_type = _int(req.get("fight_type"), 1) or 1
    if fight_type not in (1, 2):
        return ok(code=E_COND)
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        row = _base_row(layout, base_id)
        if row is None:
            return ok(code=E_COND)
        own_aid = _own_aid(st)
        enemy_aid = _enemy_aid(st, bw)
        if target_aid != enemy_aid or target_aid == own_aid:
            return ok(code=E_COND)
        err, t, atk_side, atk_alloc, atk_form = _configured_troop(st, bw, idx)
        if err or not t or not atk_side:
            return ok(code=E_COND)
        base = _enemy_base(st, bw, base_id)
        if not isinstance(base, dict):
            return ok(code=E_COND)
        defenders = _enemy_base_defenders_sorted(base)
        alive = [d for d in defenders if _int(d.get("hp"), 0) > 0]
        if not alive or march_idx <= 0:
            return ok(code=E_COND)
        alive_ranked = []
        for j, d in enumerate(alive, 1):
            dd = dict(d)
            dd["_rank"] = j
            alive_ranked.append(dd)
        if march_idx > len(alive_ranked):
            return ok(code=E_COND)
        raw_target = next((d for d in defenders if _int(d.get("troop_index")) == _int(alive_ranked[march_idx - 1].get("troop_index"))), None)
        if raw_target is None:
            return ok(code=E_COND)
        # attack usage (normal only)
        if fight_type == 1:
            avail, used = _attack_available(t, now)
            if avail <= 0:
                return ok(code=E_COND)
        rid = _int(bw.get("next_report"), 1) or 1
        seed = 310000000 + (_hash(enemy_aid, layout, base_id, march_idx, rid) % 99000000)
        def_side, def_alloc, def_power = _enemy_defender_side(st, raw_target)
        import battle_stats as _bs
        import arena_slg as _aslg
        flat = _bs.make_battle(
            atk_side, def_side, seed=seed, battle_type=BASE_WAR_BATTLE_TYPE,
            limit_time=120000, battle_id=rid,
            version=_int((st.data.get("misc") or {}).get("client_version"), 1) or 1)
        _bs.attach_expert_effect_map(flat, st.data)
        eres = _bs.simulate(flat, with_units=True)
        atk_won = bool(eres.get("is_victory"))
        atk_power = _int(atk_form["power"])
        atk_meta = _aslg._player_report_meta(
            st, {"hero_ids": atk_form["hero_ids"]}, atk_alloc, atk_power)
        def_meta = _projected_meta(st, enemy_aid, def_side, def_alloc, def_power)
        payload = _bs.build_report_payload(
            battletype=BASE_WAR_BATTLE_TYPE, seed=seed,
            kid=int(live_state.WORLD_KID), atk_won=atk_won, flat=flat,
            result=eres, atk_meta=atk_meta, def_meta=def_meta)
        ov = payload.get("overview") or {}
        atk_ov = ov.get("atk") or {}
        def_ov = ov.get("def") or {}
        atk_cas = (_int(atk_ov.get("dead_count")) + _int(atk_ov.get("wound_count"))
                   + _int(atk_ov.get("minor_wound_count")))
        def_cas = (_int(def_ov.get("dead_count")) + _int(def_ov.get("wound_count"))
                   + _int(def_ov.get("minor_wound_count")))
        kill_score = _int(def_cas)
        battlefield_id = "bw_%d_%d" % (layout, enemy_aid)
        def_state_before = _int(raw_target.get("state"), 10000)
        def_hp_before = _int(raw_target.get("hp"), 0)
        star_before = _base_stars(row, base.get("defenders") or [])
        dec_state = 0
        cur_state = def_state_before
        cur_hp = def_hp_before
        if fight_type == 1:
            if atk_won:
                cur_hp = max(0, def_hp_before - 1)
                raw_target["hp"] = cur_hp
                t["attack_used"] = _int(t.get("attack_used"), 0) + 1
            else:
                dec_state = _status_dec(def_state_before)
                cur_state = max(0, def_state_before - dec_state)
                raw_target["state"] = cur_state
                t["attack_used"] = _int(t.get("attack_used"), 0) + 1
        star_after = _base_stars(row, base.get("defenders") or [])
        stars_changed = star_before != star_after
        cover = {
            "report_ts": now, "base_id": base_id,
            "atk_uid": MOCK_UID, "atk_troop_index": idx,
            "atk_power": atk_power, "atk_aid": own_aid,
            "atk_abbr": _own_abbr(st),
            "def_uid": _int(raw_target.get("uid")),
            "def_troop_index": _int(raw_target.get("troop_index")),
            "def_power": _int(raw_target.get("power")),
            "def_aid": enemy_aid, "def_abbr": "",
            "atk_win": bool(atk_won),
            "star_before": int(star_before) if stars_changed else 0,
            "star_after": int(star_after) if stars_changed else 0,
            "state_before": 0 if atk_won else int(def_state_before),
            "state_after": int(cur_state) if not atk_won else 0,
            "hp_after": int(cur_hp) if atk_won else int(cur_hp),
            "fight_type": int(fight_type),
            "battlefield_id": battlefield_id,
        }
        reports = bw.get("reports")
        if not isinstance(reports, list):
            reports = []
            bw["reports"] = reports
        reports.append({
            "id": rid, "cover": cover, "payload": payload,
            "battlefield_id": battlefield_id, "share_key": str(rid),
            "atk_won": bool(atk_won), "stars_changed": bool(stars_changed),
            "seed": seed, "battletype": BASE_WAR_BATTLE_TYPE,
            "ts": now,
        })
        # keep newest 100 natural reports (do not drop legacy marker entries until cap)
        if len(reports) > MAX_REPORTS:
            del reports[:-MAX_REPORTS]
        bw["next_report"] = rid + 1
        if fight_type == 1:
            bw["score"] = _int(bw.get("score"), 0) + kill_score
        own_stars, enemy_stars, own_power, enemy_power = _alliance_star_totals(st, bw)
        bw["last_result"] = _build_last_result(
            st, bw, atk_won=atk_won, kill_score=kill_score, report_id=rid,
            own_stars=own_stars, enemy_stars=enemy_stars,
            own_power=own_power, enemy_power=enemy_power,
            star_before=star_before, star_after=star_after)
        atk_cnt = _int(t.get("attack_used"), 0)
        _save(st)
        _audit(st, "base_war_attack_base",
               before={"report_id": rid, "def_index": march_idx,
                       "hp": def_hp_before, "state": def_state_before,
                       "stars": star_before,
                       "attack_used": atk_cnt - (1 if fight_type == 1 else 0)},
               after={"hp": cur_hp, "state": cur_state, "stars": star_after,
                      "attack_used": atk_cnt, "score": _int(bw.get("score"), 0)},
               detail={"engine": "original_v1.35.46", "battletype": BASE_WAR_BATTLE_TYPE,
                       "seed": seed, "report_id": rid, "atk_won": atk_won,
                       "fight_type": fight_type, "kill_score": kill_score,
                       "atk_casualties": atk_cas, "def_casualties": def_cas,
                       "frames": _int(eres.get("frames")),
                       "battle_time": _int(eres.get("battle_time")),
                       "base_id": base_id, "layout_id": layout,
                       "enemy_aid": enemy_aid, "ts": now})
    return ok(code=0, troop_index=idx,
              battle_result={
                  "ret": 1 if atk_won else 2,
                  "atk": {"wound_cnt": atk_cas, "kill_score": kill_score,
                          "cur_hp": 0, "dec_state": 0, "cur_state": 0},
                  "def": {"wound_cnt": def_cas, "kill_score": 0,
                          "cur_hp": cur_hp, "dec_state": dec_state,
                          "cur_state": cur_state},
              },
              battle_report_id=rid, atk_cnt=atk_cnt,
              battle_report_cover=cover)


@_reg("req_base_war_base_detail")
def h_base_detail(srv, conn, req):
    req = req or {}
    st = srv.state
    aid = _int(req.get("aid"), 0)
    base_id = _int(req.get("base_id"), 0)
    with st.lock:
        bw = _bw(st)
        row, defenders = _all_defenders(st, bw, aid, base_id)
        if row is None:
            return ok(code=E_COND)
        alive = [d for d in defenders if _int(d.get("hp"), 0) > 0]
        troops = [_defense_troop_payload(row, d) for d in alive]
    return ok(code=0, troops=troops)


@_reg("req_base_war_get_base_troops")
def h_get_base_troops(srv, conn, req):
    req = req or {}
    st = srv.state
    ids = _int_list(req.get("base_ids"))
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        if not ids:
            ids = _base_ids(layout)
        rows = []
        for bid in ids:
            if _base_row(layout, bid) is None:
                return ok(code=E_COND)
            defs = _own_base_defenders(st, bw, bid)
            troops = [{
                "troop_ref": {"uid": _int(d.get("uid")),
                              "troop_index": _int(d.get("troop_index"))},
                "power": _int(d.get("power")),
                "garrison_ts": _int(d.get("garrison_ts")),
            } for d in defs if _int(d.get("hp"), 0) > 0]
            rows.append({"base_id": bid, "troops": troops})
    return ok(code=0, list=rows)


@_reg("req_base_war_get_garrison_threshold")
def h_get_garrison_threshold(srv, conn, req):
    req = req or {}
    st = srv.state
    ids = _int_list(req.get("base_ids"))
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        if not ids:
            ids = _base_ids(layout)
        rows = []
        for bid in ids:
            row = _base_row(layout, bid)
            if row is None:
                return ok(code=E_COND)
            defs = [d for d in _own_base_defenders(st, bw, bid)
                    if _int(d.get("hp"), 0) > 0]
            req_n = max(1, _int(row.get("troops_garrison_req"), 20))
            threshold = _int(defs[req_n - 1].get("power")) if len(defs) >= req_n else 0
            rows.append({"base_id": bid, "threshold_power": threshold})
    return ok(code=0, list=rows)


@_reg("req_base_war_get_troop_detail")
def h_get_troop_detail(srv, conn, req):
    req = req or {}
    st = srv.state
    base_id = _int(req.get("base_id"), 0)
    ref = _troop_ref(req.get("troop_ref"))
    with st.lock:
        bw = _bw(st)
        row, defenders = _all_defenders(st, bw, _own_aid(st), base_id)
        d = next((x for x in defenders
                  if _int(x.get("uid")) == _int(ref.get("uid"))
                  and _int(x.get("troop_index")) == _int(ref.get("troop_index"))), None)
        if d is None:
            row, defenders = _all_defenders(st, bw, _enemy_aid(st, bw), base_id)
            d = next((x for x in defenders
                      if _int(x.get("uid")) == _int(ref.get("uid"))
                      and _int(x.get("troop_index")) == _int(ref.get("troop_index"))), None)
        if d is None:
            return ok(code=E_COND)
        detail = _troop_detail_payload(
            st, uid=_int(d.get("uid")), troop_index=_int(d.get("troop_index")),
            power=_int(d.get("power")), hero_ids=d.get("hero_ids"),
            setting=d.get("soldier_setting"),
            projected=bool(d.get("projected")))
    return ok(code=0, detail=detail)


@_reg("req_base_war_get_defense_formation")
def h_get_defense_formation(srv, conn, req):
    req = req or {}
    st = srv.state
    aid = _int(req.get("aid"), 0)
    base_id = _int(req.get("base_id"), 0)
    march_idx = _int(req.get("march_idx"), 0)
    with st.lock:
        bw = _bw(st)
        row, defenders = _all_defenders(st, bw, aid, base_id)
        if row is None or march_idx <= 0:
            return ok(code=E_COND)
        alive = [d for d in defenders if _int(d.get("hp"), 0) > 0]
        if march_idx > len(alive):
            return ok(code=E_COND)
        d = alive[march_idx - 1]
        detail = _troop_detail_payload(
            st, uid=_int(d.get("uid")), troop_index=_int(d.get("troop_index")),
            power=_int(d.get("power")), hero_ids=d.get("hero_ids"),
            setting=d.get("soldier_setting"),
            projected=bool(d.get("projected")))
    return ok(code=0, detail=detail)


@_reg("req_base_war_get_self_troop_formation")
def h_get_self_troop_formation(srv, conn, req):
    req = req or {}
    st = srv.state
    idx = _int(req.get("troop_index"), 0)
    with st.lock:
        bw = _bw(st)
        err, t, side, alloc, form = _configured_troop(st, bw, idx)
        if err or not t:
            return ok(code=E_COND)
        detail = _troop_detail_payload(
            st, uid=MOCK_UID, troop_index=idx, power=_int(form["power"]),
            hero_ids=t.get("hero_ids"), setting=t.get("soldier_setting"))
    return ok(code=0, detail=detail)


@_reg("req_base_war_get_guardian_details")
def h_get_guardian_details(srv, conn, req):
    req = req or {}
    st = srv.state
    ids = _int_list(req.get("base_ids"))
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        if not ids:
            ids = _base_ids(layout)
        guardians = bw.get("guardians") if isinstance(bw.get("guardians"), dict) else {}
        rows = []
        for bid in ids:
            if _base_row(layout, bid) is None:
                return ok(code=E_COND)
            defs = [d for d in _own_base_defenders(st, bw, bid)
                    if _int(d.get("hp"), 0) > 0]
            gref = guardians.get(str(bid)) if isinstance(guardians.get(str(bid)), dict) else None
            gd = None
            if gref:
                for rank, d in enumerate(defs, 1):
                    if (_int(d.get("uid")) == _int(gref.get("uid"))
                            and _int(d.get("troop_index")) == _int(gref.get("troop_index"))):
                        gd = {"troop_ref": {"uid": _int(d.get("uid")),
                                            "troop_index": _int(d.get("troop_index"))},
                              "power": _int(d.get("power")), "rank": rank}
                        break
            row = {"base_id": bid}
            if gd is not None:
                row["detail"] = gd
            rows.append(row)
    return ok(code=0, list=rows)


@_reg("req_base_war_get_guardian_logs")
def h_get_guardian_logs(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        logs = list(bw.get("guardian_logs") or [])
    logs = list(reversed(logs))[:100]
    return ok(code=0, logs=logs)


@_reg("req_base_war_guardians_detail")
def h_guardians_detail(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        infos = []
        own_aid = _own_aid(st)
        own_guardians = []
        for bid in _base_ids(layout):
            row, defs = _all_defenders(st, bw, own_aid, bid)
            if not row:
                continue
            gd = next((d for d in defs if d.get("is_guardian")
                       and _int(d.get("hp"), 0) > 0 and _int(d.get("uid")) == MOCK_UID), None)
            if gd:
                own_guardians.append({"bid": bid,
                                      "guardian": _defense_troop_payload(row, gd)})
        if own_guardians:
            infos.append({"aid": own_aid, "guardians": own_guardians})
        enemy_aid = _enemy_aid(st, bw)
        eg = []
        for bid in _base_ids(layout):
            row, defs = _all_defenders(st, bw, enemy_aid, bid)
            if not row:
                continue
            gd = next((d for d in defs if d.get("is_guardian")
                       and _int(d.get("hp"), 0) > 0), None)
            if gd:
                eg.append({"bid": bid, "guardian": _defense_troop_payload(row, gd)})
        if eg:
            infos.append({"aid": enemy_aid, "guardians": eg})
    return ok(code=0, infos=infos)


@_reg("req_base_war_get_my_reports")
def h_get_my_reports(srv, conn, req):
    req = req or {}
    st = srv.state
    idx = _int(req.get("troop_index"), 0)
    with st.lock:
        bw = _bw(st)
        items = []
        for r in _report_items(bw):
            cov = r.get("cover") or {}
            if ((_int(cov.get("atk_uid")) == MOCK_UID and _int(cov.get("atk_troop_index")) == idx)
                    or (_int(cov.get("def_uid")) == MOCK_UID
                        and _int(cov.get("def_troop_index")) == idx)):
                items.append({"id": _int(r.get("id")), "cover": copy.deepcopy(cov)})
                if len(items) >= 100:
                    break
    return ok(code=0, list=items)


@_reg("req_base_war_get_base_reports")
def h_get_base_reports(srv, conn, req):
    req = req or {}
    st = srv.state
    base_id = _int(req.get("base_id"), 0)
    aid = _int(req.get("aid"), 0)
    now = _now()
    with st.lock:
        bw = _bw(st)
        layout = _layout_id(st, bw)
        if _base_row(layout, base_id) is None:
            return ok(code=E_COND)
        items = []
        for r in _report_items(bw):
            cov = r.get("cover") or {}
            owner_aid = _int(cov.get("def_aid")) if cov.get("atk_uid") == MOCK_UID else _int(cov.get("atk_aid"))
            if _int(cov.get("base_id")) == base_id and owner_aid == aid:
                items.append({"id": _int(r.get("id")), "cover": copy.deepcopy(cov)})
                if len(items) >= 100:
                    break
    return ok(code=0, list=items)


@_reg("req_base_war_get_alliance_reports")
def h_get_alliance_reports(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        items = []
        for r in _report_items(bw):
            if not r.get("stars_changed"):
                continue
            items.append({"id": _int(r.get("id")),
                          "cover": copy.deepcopy(r.get("cover"))})
            if len(items) >= 100:
                break
    return ok(code=0, list=items)


def _report_detail_response(srv, st, rid: int):
    with st.lock:
        bw = _bw(st)
        rep = _find_report(bw, rid)
        if rep is None:
            return ok(code=E_COND)
        raw = _encode_report(srv, rep.get("payload") or {})
        if not raw:
            return ok(code=E_COND)
        return ok(code=0, id=int(rid), content=raw,
                  battlefield_id=str(rep.get("battlefield_id") or ""))


@_reg("req_base_war_get_report_detail")
def h_get_report_detail(srv, conn, req):
    return _report_detail_response(srv, srv.state, _int((req or {}).get("report_id")))


@_reg("req_base_war_get_alliance_report_detail")
def h_get_alliance_report_detail(srv, conn, req):
    return _report_detail_response(srv, srv.state, _int((req or {}).get("report_id")))


@_reg("req_base_war_share_report_detail")
def h_share_report_detail(srv, conn, req):
    key = (req or {}).get("share_key")
    if isinstance(key, (bytes, bytearray)):
        key = key.decode("utf-8", "ignore")
    key = str(key or "").strip()
    if not key:
        return ok(code=E_COND)
    rid = _int(key, -1)
    if rid < 0:
        if key.startswith("bw_") and key[3:].isdigit():
            rid = _int(key[3:])
        elif key.startswith("base_war:") and key[9:].isdigit():
            rid = _int(key[9:])
    if rid < 0:
        return ok(code=E_COND)
    with srv.state.lock:
        bw = _bw(srv.state)
        rep = _find_report(bw, rid)
        if rep is None:
            return ok(code=E_COND)
        raw = _encode_report(srv, rep.get("payload") or {})
        if not raw:
            return ok(code=E_COND)
    return ok(code=0, detail=raw)


@_reg("req_base_war_get_last_battlefield_result")
def h_get_last_battlefield_result(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        result = copy.deepcopy(bw.get("last_result") or {})
    return ok(code=0, result=result)


@_reg("req_base_war_get_operation_logs")
def h_get_operation_logs(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        logs = list(bw.get("operation_logs") or [])
    logs = list(reversed(logs))[:100]
    return ok(code=0, logs=logs)


@_reg("req_base_war_get_match_status")
def h_get_match_status(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        return ok(code=0, aid=_own_aid(st),
                  is_can=bool(bw.get("is_match", True)),
                  is_match=bool(bw.get("is_match", True)))


@_reg("req_base_war_enter_battlefield")
def h_enter_battlefield(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        bw["in_battlefield"] = True
        _save(st)
        _audit(st, "base_war_enter_battlefield", after={"in_battlefield": True},
               detail={"ts": _now()})
    return ok(code=0)


@_reg("req_base_war_exit_battlefield")
def h_exit_battlefield(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        bw["in_battlefield"] = False
        _save(st)
        _audit(st, "base_war_exit_battlefield", after={"in_battlefield": False},
               detail={"ts": _now()})
    return ok(code=0)


@_reg("req_base_war_mvp_rank_list")
def h_mvp_rank_list(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        totals = {}
        for r in _report_items(bw):
            cov = r.get("cover") or {}
            if _int(cov.get("fight_type"), 1) != 1:
                continue
            # kill score is stored in last_result? use report audit-like sum from payload def casualties
            pay = r.get("payload") or {}
            def_ov = ((pay.get("overview") or {}).get("def") or {})
            ks = (_int(def_ov.get("dead_count")) + _int(def_ov.get("wound_count"))
                  + _int(def_ov.get("minor_wound_count")))
            uid = _int(cov.get("atk_uid"))
            totals[uid] = totals.get(uid, 0) + ks
        rows = []
        for rank, (uid, val) in enumerate(sorted(totals.items(), key=lambda kv: (-kv[1], kv[0])), 1):
            rows.append({"rank": rank, "value": _int(val), "uid": uid})
        self_row = next((r for r in rows if r["uid"] == MOCK_UID), None)
    return ok(code=0, list_data=rows, self_rank_data=self_row or {})


@_reg("req_base_war_like_mvp")
def h_like_mvp(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        bw["mvp_likes"] = _int(bw.get("mvp_likes"), 0) + 1
        _save(st)
        _audit(st, "base_war_like_mvp", after={"mvp_likes": bw["mvp_likes"]},
               detail={"type": _int((req or {}).get("mvp_type")), "ts": _now()})
    return ok(code=0)


@_reg("req_base_war_rank")
def h_rank(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        aid = _own_aid(st)
        score = _int(bw.get("score"), 0)
        grade = _int(bw.get("grade"), 1)
        row = {"key": aid, "value": [score, grade]}
        return ok(code=0, list_data=[row], self_rank=1, self_rank_data=row)


@_reg("req_base_war_get_prepare_invite_uids")
def h_get_prepare_invite_uids(srv, conn, req):
    st = srv.state
    with st.lock:
        bw = _bw(st)
        al = st.data.get("alliance") if isinstance(st.data.get("alliance"), dict) else {}
        uids = []
        for m in (al.get("members") or []):
            if isinstance(m, dict):
                u = _int(m.get("uid"))
                if u and u != MOCK_UID:
                    uids.append(u)
        return ok(code=0, uids=uids)


@_reg("req_base_war_send_prepare_invite")
def h_send_prepare_invite(srv, conn, req):
    st = srv.state
    uids = _int_list((req or {}).get("uids"))[:100]
    with st.lock:
        bw = _bw(st)
        bw["prepare_invite"] = uids
        _save(st)
        _audit(st, "base_war_send_prepare_invite", after={"uids": len(uids)},
               detail={"ts": _now()})
    return ok(code=0)


# keep a lookup for tests/tools
HANDLED = _NAMES
