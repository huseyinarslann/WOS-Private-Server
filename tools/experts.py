"""Dawn Academy / Experts: unlock via affinity, gifts, break (classes), skills
(research / books / speedup / cancel), drawings, story reward, sigil exchange,
active skills (loyalty tags + daily barrack soldiers).

Config: tools/expert_config.json (tools/gen_expert_config.py) built from client
expert_config / expert_level / expert_class / expert_skill / expert_drawing /
expert_drawing_level / expert_system_config / expert_rate / item_config and
cross-checked against MIT data/chief/experts.json (see meta in config).

State under data["experts"]:
  "system": {server_day, debut_shown}
  "<expert_id>": {id, favour, level, break_lv, room_unlocked, story_rewarded,
                  unlock_ts, drawing_lv, skills: {"<skill_id>": {id, lv, exp,
                  end_ts, learn_time, effects: [{id, last_refresh_time}]}}}
  Talents (type=1) have lv == break_lv; learned skills (type=2) are 0 when locked,
  become 1 automatically when their level-1 condition is met, then gain cumulative
  exp from research sessions and levels via books (570300).

Documented limits:
  * Tundra Trek is not implemented; every expert whose release_day <=
    system.server_day can be gifted directly. release_day comes from
    expert_rate.condition type 11. Default server_day=155 (env WOS_EXPERT_DAY at
    first init) makes the four Gen-1 experts (Cyrille/Agnes/Holger/Romulus)
    available in the private server; raise it to 400 for all 11.
  * Research speedup items (use_diamond=false) have no extracted duration mapping
    and are rejected with 3503 without consuming anything; diamond speedup works.
  * Active skills implemented: 14 RECRUITMENT_LOYALTY (610110 x level, once/day)
    and 18 DAILY_TAKE_BARRACK_SOLDIER (highest non-fire-crystal soldier of camp
    bid=param1, once/day). Effect 6 INTELLIGENCE and other active effects return
    3503 until their reward systems are wired.
  * expert achievements/quests are pushed empty (no fake rewards);
    req_get_expert_quest_award returns 3503.
  * passive expert buffs / drawing / skill bonuses are computed by the client
    from the authoritative state but are not yet applied to server-side combat
    or production formulas.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import time
from pathlib import Path

import features
from features import ok, push

MOCK_UID = features.MOCK_UID
_CFG = None
_TROOPS = None
_CAMP_BY_BID = {
    321: ("infantry", 1),
    322: ("lancer", 2),
    323: ("marksman", 3),
}


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "expert_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[experts] config load failed: %r" % (e,), flush=True)
            _CFG = {"experts": {}, "levels": {}, "classes": {}, "skills": {}, "drawings": {},
                    "drawing_levels": {}, "drawing_max_level": {}, "system": {}, "gifts": {},
                    "items": {}, "resource_ids": []}
    return _CFG


def _troops() -> dict:
    global _TROOPS
    if _TROOPS is None:
        p = Path(__file__).resolve().parent / "troops_config.json"
        try:
            _TROOPS = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            _TROOPS = {}
    return _TROOPS


def _now() -> int:
    return int(time.time())


def _day(ts) -> str:
    ts = int(ts or 0)
    if ts <= 0:
        return ""
    return time.strftime("%Y%m%d", time.gmtime(ts))


def _same_day(a, b) -> bool:
    da = _day(a)
    return da != "" and da == _day(b)


def _res_ids() -> set[int]:
    return set(int(x) for x in (config().get("resource_ids") or []))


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


def _expert_cfg(eid) -> dict | None:
    return (config().get("experts") or {}).get(str(_int(eid)))


def _level_cfg(eid, lv) -> dict | None:
    return ((config().get("levels") or {}).get(str(_int(eid))) or {}).get(str(_int(lv)))


def _class_cfg(eid, cls) -> dict | None:
    return ((config().get("classes") or {}).get(str(_int(eid))) or {}).get(str(_int(cls)))


def _max_class(eid) -> int:
    return max((int(k) for k in ((config().get("classes") or {}).get(str(_int(eid))) or {})), default=0)


def _skill_cfg(sid) -> dict | None:
    return (config().get("skills") or {}).get(str(_int(sid)))


def _skill_lv_cfg(sid, lv) -> dict | None:
    sc = _skill_cfg(sid)
    if not sc:
        return None
    return (sc.get("levels") or {}).get(str(_int(lv)))


def _skill_max_level(sid) -> int:
    return int((_skill_cfg(sid) or {}).get("max_level") or 0)


def _skill_max_exp(sid) -> int:
    sc = _skill_cfg(sid)
    if not sc:
        return 0
    last = (sc.get("levels") or {}).get(str(sc.get("max_level") or 0)) or {}
    return _int(last.get("exp_need"))


def _system_cfg() -> dict:
    return config().get("system") or {}


def _gift_map() -> dict[int, int]:
    out = {}
    for k, v in (config().get("gifts") or {}).items():
        if isinstance(v, dict):
            out[_int(v.get("item") or k)] = _int(v.get("affinity"))
    return out


# ---------------------------------------------------------------------------
# state helpers
# ---------------------------------------------------------------------------

def _root(data: dict) -> dict:
    root = data.get("experts")
    if not isinstance(root, dict):
        root = {}
        data["experts"] = root
    return root


def _system(data: dict) -> dict:
    root = _root(data)
    sysd = root.get("system")
    if not isinstance(sysd, dict):
        sysd = {}
    if "server_day" not in sysd:
        try:
            env_day = int(os.environ.get("WOS_EXPERT_DAY", "155"))
        except ValueError:
            env_day = 155
        sysd["server_day"] = max(0, env_day)
    if not isinstance(sysd.get("debut_shown"), dict):
        sysd["debut_shown"] = {}
    root["system"] = sysd
    return sysd


def server_day(data: dict) -> int:
    return max(0, _int(_system(data).get("server_day")))


def _num_keys(root: dict) -> list[int]:
    return sorted(int(k) for k in root.keys() if str(k).isdigit())


def _new_skill(sid: int) -> dict:
    return {"id": int(sid), "lv": 0, "exp": 0, "end_ts": 0, "learn_time": 0, "effects": []}


def _new_expert(eid: int) -> dict:
    ec = _expert_cfg(eid) or {}
    sids = [int(ec.get("talent_id") or 0)] + [int(x) for x in (ec.get("skill_ids") or [])]
    return {
        "id": int(eid), "favour": 0, "level": 0, "break_lv": 0,
        "room_unlocked": False, "story_rewarded": False, "unlock_ts": 0,
        "drawing_lv": 0,
        "skills": {str(sid): _new_skill(sid) for sid in sids if sid > 0},
    }


def _calc_level(eid: int, favour: int, break_lv: int) -> int:
    if break_lv <= 0 or favour < 1:
        return 0
    levels = (config().get("levels") or {}).get(str(int(eid))) or {}
    best = 0
    for lv_s, row in levels.items():
        lv = int(lv_s)
        if _int(row.get("need_expect_impress")) <= favour and _int(row.get("need_class")) <= break_lv:
            if lv > best:
                best = lv
    return best


def _class_full_favour(eid: int, break_lv: int) -> int:
    """Current class full-favour threshold (client GetExpertCurClassFullFavour)."""
    full = _max_class(eid)
    idx = min(max(break_lv, 0) + 1, full) if break_lv > 0 else 1
    cc = _class_cfg(eid, idx) or {}
    max_lv = _int(cc.get("need_expect_level"), 1)
    return _int((_level_cfg(eid, max_lv) or {}).get("need_expect_impress"))


def _regular_skills(eid: int) -> list[int]:
    ec = _expert_cfg(eid) or {}
    return [int(x) for x in (ec.get("skill_ids") or [])]


def _all_skills(eid: int) -> list[int]:
    ec = _expert_cfg(eid) or {}
    return [int(ec.get("talent_id") or 0)] + [int(x) for x in (ec.get("skill_ids") or [])]


def _totals(eid: int, rec: dict) -> tuple[int, int]:
    total_lv, total_exp = 0, 0
    for sid in _regular_skills(eid):
        sk = (rec.get("skills") or {}).get(str(sid)) or {}
        total_lv += _int(sk.get("lv"))
        total_exp += _int(sk.get("exp"))
    return total_lv, total_exp


def _cond_ok(eid: int, cond, rec: dict, data: dict) -> bool:
    """Evaluate LockCondition arrays used by expert configs."""
    if not cond:
        return True
    cond = [_int(x) for x in cond]
    root = data.get("experts") or {}
    sysd = root.get("system") or {}

    def other(exp_id):
        return root.get(str(_int(exp_id))) if isinstance(root.get(str(_int(exp_id))), dict) else None

    def unlocked_count():
        return sum(1 for k in _num_keys(root) if _int((root.get(str(k)) or {}).get("level")) > 0)

    def any_level(n):
        return any(_int((root.get(str(k)) or {}).get("level")) >= n for k in _num_keys(root))

    def total_exp_all():
        t = 0
        for k in _num_keys(root):
            rr = root.get(str(k))
            if isinstance(rr, dict):
                t += _totals(k, rr)[1]
        return t

    i = 0
    try:
        while i < len(cond):
            ctype = cond[i]
            if ctype == 101:  # TargetExpertLevel [101, expert, level]
                rr = other(cond[i + 1])
                if not rr or _int(rr.get("level")) < cond[i + 2]:
                    return False
                i += 3
            elif ctype == 102:  # TargetExpertBreakLv [102, expert, class]
                rr = other(cond[i + 1])
                if not rr or _int(rr.get("break_lv")) < cond[i + 2]:
                    return False
                i += 3
            elif ctype == 103:  # ExpertSkill [103, expert, skill, level]
                rr = other(cond[i + 1])
                sk = ((rr or {}).get("skills") or {}).get(str(cond[i + 2])) or {}
                if not rr or _int(sk.get("lv")) < cond[i + 3]:
                    return False
                i += 4
            elif ctype == 106:  # ExpertLevel (any expert) [106, level]
                if not any_level(cond[i + 1]):
                    return False
                i += 2
            elif ctype == 107:  # TargetExpertSkillTotalLevel [107, expert, n]
                rr = other(cond[i + 1])
                if not rr or _totals(cond[i + 1], rr)[0] < cond[i + 2]:
                    return False
                i += 3
            elif ctype == 118:  # ExpertSkillTotalExp [118, n]
                if total_exp_all() < cond[i + 1]:
                    return False
                i += 2
            elif ctype == 131:  # UnlockExpertCount [131, n]
                if unlocked_count() < cond[i + 1]:
                    return False
                i += 2
            elif ctype == 11:  # BattleFieldDay (server day) [11, day]
                if _int(sysd.get("server_day")) < cond[i + 1]:
                    return False
                i += 2
            else:
                return False
        return True
    except (IndexError, TypeError, ValueError):
        return False


def _sync_talent(eid: int, rec: dict) -> bool:
    ec = _expert_cfg(eid) or {}
    tid = _int(ec.get("talent_id"))
    if tid <= 0:
        return False
    sk = (rec.get("skills") or {}).get(str(tid))
    if not isinstance(sk, dict):
        sk = _new_skill(tid)
        rec.setdefault("skills", {})[str(tid)] = sk
    bl = _int(rec.get("break_lv"))
    before = (sk.get("lv"), sk.get("exp"), sk.get("end_ts"), sk.get("learn_time"))
    sk["lv"] = bl
    sk["exp"] = 0
    sk["end_ts"] = 0
    sk["learn_time"] = 0
    return (bl, 0, 0, 0) != before


def _unlock_eligible_skills(eid: int, rec: dict, data: dict) -> list[int]:
    """Auto-set learned skills to lv1 when their level-1 lock condition is met."""
    out = []
    if _int(rec.get("level")) <= 0:
        return out
    for sid in _regular_skills(eid):
        sk = (rec.get("skills") or {}).get(str(sid))
        if not isinstance(sk, dict) or _int(sk.get("lv")) > 0:
            continue
        lvl1 = _skill_lv_cfg(sid, 1) or {}
        if _cond_ok(eid, lvl1.get("condition"), rec, data):
            sk["lv"] = 1
            sk["exp"] = 0
            sk["end_ts"] = 0
            sk["learn_time"] = 0
            out.append(sid)
    return out


def _effect_find(sk: dict, effect_id: int) -> dict | None:
    for e in sk.get("effects") or []:
        if isinstance(e, dict) and _int(e.get("id")) == int(effect_id):
            return e
    return None


def _effects_push(sk: dict) -> list[dict]:
    out = []
    for e in sorted((sk.get("effects") or []), key=lambda x: _int(x.get("id"))):
        if isinstance(e, dict) and _int(e.get("id")) > 0:
            out.append({"id": _int(e.get("id")), "last_refresh_time": _int(e.get("last_refresh_time"))})
    return out


def _skill_push(eid: int, rec: dict, sid: int) -> dict:
    sk = (rec.get("skills") or {}).get(str(sid)) or _new_skill(sid)
    return {
        "id": int(sid), "lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
        "end_ts": _int(sk.get("end_ts")), "learn_time": _int(sk.get("learn_time")),
        "effects": _effects_push(sk),
    }


def _expert_push(eid: int, rec: dict) -> dict:
    # Send only skills with lv > 0: the client constructs every configured skill
    # at lv 0 in ExpertData.ctor and applies server entries via UpdateSkill.
    skills = []
    for sid in _all_skills(eid):
        sk = (rec.get("skills") or {}).get(str(sid)) or {}
        if _int(sk.get("lv")) > 0:
            skills.append(_skill_push(eid, rec, sid))
    return {
        "id": int(eid), "favour": _int(rec.get("favour")), "level": _int(rec.get("level")),
        "break_lv": _int(rec.get("break_lv")), "room_unlocked": bool(rec.get("room_unlocked")),
        "story_rewarded": bool(rec.get("story_rewarded")), "unlock_ts": _int(rec.get("unlock_ts")),
        "drawing_lv": _int(rec.get("drawing_lv")),
        "skills": skills,
    }


def _finish_skill_locked(st, eid: int, sid: int, rec: dict, sk: dict, now: int,
                         offline: bool, completed: list | None) -> int:
    before = {"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
              "end_ts": _int(sk.get("end_ts")), "learn_time": _int(sk.get("learn_time"))}
    rate = _int(_system_cfg().get("learning_exp"), 1) or 1
    max_exp = _skill_max_exp(sid)
    gain = min(max(0, max_exp - _int(sk.get("exp"))), _int(sk.get("learn_time")) * rate)
    if _int(before.get("learn_time")) > 0:
        eroot = _root(st.data)
        eroot["learn_seconds_total"] = _int(eroot.get("learn_seconds_total")) + _int(before["learn_time"])
    sk["exp"] = _int(sk.get("exp")) + gain
    sk["end_ts"] = 0
    sk["learn_time"] = 0
    sk["lv"] = _int(sk.get("lv"))
    st.audit("expert_skill_finish", category="expert",
             before=before, after={"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                                   "end_ts": 0, "learn_time": 0},
             detail={"expert_id": int(eid), "skill_id": int(sid), "offline": bool(offline),
                     "exp_gain": gain})
    if completed is not None:
        completed.append((int(eid), int(sid)))
    return gain


def _ensure_locked(st, now: int, offline: bool, completed: list | None) -> bool:
    """Normalise/migrate expert state, complete due learning. Caller saves."""
    data = st.data
    changed = False
    root = data.get("experts")
    if not isinstance(root, dict):
        root = {}
        data["experts"] = root
        changed = True
    if not isinstance(root.get("system"), dict) or "server_day" not in root.get("system"):
        _system(data)
        changed = True
    elif not isinstance(root["system"].get("debut_shown"), dict):
        root["system"]["debut_shown"] = {}
        changed = True

    for eid_s, ec in sorted((config().get("experts") or {}).items(), key=lambda kv: int(kv[0])):
        eid = int(eid_s)
        rec = root.get(eid_s)
        if not isinstance(rec, dict):
            root[eid_s] = _new_expert(eid)
            rec = root[eid_s]
            changed = True
        # ---- migrate / defaults ----
        legacy_room = rec.get("room") in (1, True)
        defaults = {
            "id": eid, "favour": 0, "level": 0, "break_lv": 0,
            "room_unlocked": False, "story_rewarded": False,
            "unlock_ts": 0, "drawing_lv": 0,
        }
        for k, dv in defaults.items():
            if k not in rec:
                rec[k] = dv
                changed = True
        if legacy_room and not rec.get("room_unlocked"):
            # legacy state used room=1 for unlocked rooms
            rec["room_unlocked"] = True
            changed = True
        rec["id"] = eid
        for k in ("favour", "level", "break_lv", "unlock_ts", "drawing_lv"):
            nv = max(0, _int(rec.get(k)))
            if nv != rec.get(k):
                rec[k] = nv
                changed = True
        for k in ("room_unlocked", "story_rewarded"):
            bv = bool(rec.get(k))
            if bv != rec.get(k):
                rec[k] = bv
                changed = True
        if not isinstance(rec.get("skills"), dict):
            old = rec.get("skills")
            conv = {}
            if isinstance(old, list):
                for s in old:
                    if isinstance(s, dict) and _int(s.get("id")) > 0:
                        conv[str(_int(s["id"]))] = {
                            "id": _int(s["id"]), "lv": _int(s.get("lv")),
                            "exp": _int(s.get("exp")), "end_ts": _int(s.get("end_ts")),
                            "learn_time": _int(s.get("learn_time")),
                            "effects": copy.deepcopy(s.get("effects") or []),
                        }
            rec["skills"] = conv
            changed = True
        for sid in _all_skills(eid):
            sk = rec["skills"].get(str(sid))
            if not isinstance(sk, dict):
                rec["skills"][str(sid)] = _new_skill(sid)
                changed = True
                continue
            for k, dv in (("id", sid), ("lv", 0), ("exp", 0), ("end_ts", 0), ("learn_time", 0)):
                if k not in sk:
                    sk[k] = dv
                    changed = True
            if not isinstance(sk.get("effects"), list):
                sk["effects"] = []
                changed = True
            for k in ("id", "lv", "exp", "end_ts", "learn_time"):
                nv = max(0, _int(sk.get(k)))
                if nv != sk.get(k):
                    sk[k] = nv
                    changed = True
        # legacy / first unlock from stored favour
        if _int(rec.get("favour")) > 0 and _int(rec.get("break_lv")) <= 0:
            if _int(rec.get("favour")) >= _int(ec.get("unlock_impress"), 1000):
                rec["break_lv"] = 1
                if _int(rec.get("unlock_ts")) <= 0:
                    rec["unlock_ts"] = now
                changed = True
        bl = _int(rec.get("break_lv"))
        if bl > _max_class(eid):
            bl = _max_class(eid)
            rec["break_lv"] = bl
            changed = True
        if _sync_talent(eid, rec):
            changed = True
        new_lv = _calc_level(eid, _int(rec.get("favour")), _int(rec.get("break_lv")))
        if new_lv != _int(rec.get("level")):
            rec["level"] = new_lv
            changed = True
        if rec["level"] > 0:
            if _unlock_eligible_skills(eid, rec, data):
                changed = True
        # active research
        for sid_s, sk in (rec.get("skills") or {}).items():
            if not isinstance(sk, dict):
                continue
            sid = _int(sid_s)
            if _int(sk.get("end_ts")) <= 0:
                if _int(sk.get("learn_time")) != 0:
                    sk["learn_time"] = 0
                    changed = True
                continue
            if rec["level"] <= 0 or _int(sk.get("lv")) <= 0 or _skill_cfg(sid) is None:
                sk["end_ts"] = 0
                sk["learn_time"] = 0
                changed = True
                continue
            if _int(sk.get("end_ts")) <= now:
                _finish_skill_locked(st, eid, sid, rec, sk, now, offline, completed)
                changed = True
    return changed


def ensure_state(st, now: int | None = None) -> bool:
    now = _now() if now is None else int(now)
    with st.lock:
        ch = _ensure_locked(st, now, offline=True, completed=[])
        if ch:
            st.save()
    return ch


def tick(srv, conn, now: int | None = None) -> bool:
    """Complete due skill learning sessions; push updated skill infos."""
    now = _now() if now is None else int(now)
    st = srv.state
    completed: list = []
    payloads = []
    with st.lock:
        ch = _ensure_locked(st, now, offline=False, completed=completed)
        if ch:
            st.save()
        root = _root(st.data)
        for eid, sid in completed:
            rec = root.get(str(eid)) or {}
            if _skill_cfg(sid):
                payloads.append((eid, _skill_push(eid, rec, sid)))
    for eid, sk_info in payloads:
        try:
            push(srv, conn, "notify_update_expert_skill_info",
                 {"expert_id": int(eid), "skill_info": sk_info})
        except Exception:  # noqa: BLE001
            pass
    return bool(completed)


def init_push(data: dict) -> dict:
    root = _root(data)
    out = []
    for eid_s in sorted((config().get("experts") or {}), key=lambda x: int(x)):
        eid = int(eid_s)
        rec = root.get(eid_s)
        if not isinstance(rec, dict):
            rec = _new_expert(eid)
        out.append(_expert_push(eid, rec))
    return {"experts": out}


def push_payload(data: dict) -> dict:
    return init_push(data)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _req_pairs(v) -> list[tuple[int, int]]:
    out = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, dict):
                kk = _int(x.get("k", x.get("id", k)))
                vv = _int(x.get("v", x.get("count", 0)))
            else:
                kk, vv = _int(k), _int(x)
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    elif isinstance(v, (list, tuple)):
        for x in v:
            if isinstance(x, dict):
                kk = _int(x.get("k", x.get("id", 0)))
                vv = _int(x.get("v", x.get("count", 0)))
            elif isinstance(x, (list, tuple)) and len(x) >= 2:
                kk, vv = _int(x[0]), _int(x[1])
            else:
                continue
            if kk > 0 and vv > 0:
                out.append((kk, vv))
    agg: dict[int, int] = {}
    order = []
    for k, v in out:
        if k not in agg:
            agg[k] = 0
            order.append(k)
        agg[k] += v
    return [(k, agg[k]) for k in order]


def _bag_del(st, items: dict[int, int], reason: str | None = None) -> list[dict]:
    out = []
    for iid, cnt in sorted(items.items()):
        if cnt > 0:
            st.add_item(iid, -int(cnt))
            out.append({"id": int(iid), "count": int(cnt)})
    return out


def _grant_pairs(st, pairs: list, reason: str):
    res_add, bag_add, out = [], [], []
    rid_set = _res_ids()
    totals: dict[int, int] = {}
    order = []
    for p in pairs or []:
        iid, cnt = _int(p[0] if not isinstance(p, dict) else p.get("id")), _int(p[1] if not isinstance(p, dict) else p.get("count"))
        if cnt <= 0:
            continue
        if iid in rid_set:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, reason)
            res_add.append({"id": iid, "count": cnt})
        else:
            st.add_item(iid, cnt)
            bag_add.append({"id": iid, "count": cnt})
        if iid not in totals:
            order.append(iid)
            totals[iid] = 0
        totals[iid] += cnt
    for iid in order:
        out.append({"k": iid, "v": totals[iid]})
    return out, res_add, bag_add


def _get_rec(st, eid: int) -> dict | None:
    root = _root(st.data)
    rec = root.get(str(int(eid)))
    return rec if isinstance(rec, dict) else None


def _get_skill(st, eid: int, sid: int) -> tuple[dict | None, dict | None]:
    rec = _get_rec(st, eid)
    if not rec:
        return None, None
    sk = (rec.get("skills") or {}).get(str(int(sid)))
    return rec, (sk if isinstance(sk, dict) else None)


def _skill_belongs(eid: int, sid: int) -> bool:
    return int(sid) in _all_skills(eid)


# ---------------------------------------------------------------------------
# expert operations
# ---------------------------------------------------------------------------

def send_gift(st, eid: int, items, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if server_day(st.data) < _int(ec.get("release_day")):
            return {"code": 3503, "reason": "expert_day_locked",
                    "release_day": _int(ec.get("release_day")),
                    "server_day": server_day(st.data)}
        pairs = _req_pairs(items)
        if not pairs:
            return {"code": 3503, "reason": "empty_items"}
        gm = _gift_map()
        for iid, _ in pairs:
            if iid not in gm:
                return {"code": 3503, "reason": "not_gift_item", "item": iid}
        for iid, cnt in pairs:
            if st.item_count(iid) < cnt:
                return {"code": 51, "reason": "not_enough_item", "item": iid,
                        "need": cnt, "have": st.item_count(iid)}
        add = sum(gm[iid] * cnt for iid, cnt in pairs)
        cur = _int(rec.get("favour"))
        cap = _class_full_favour(eid, _int(rec.get("break_lv")))
        if cur >= cap:
            return {"code": 3503, "reason": "favour_full", "favour": cur, "cap": cap}
        # Client gift slider uses ceil((cap - favour) / item_value) for one gift
        # type at a time, so the last gift may overshoot the class cap by up to
        # item_value - 1. Allow that, but reject arbitrarily large batches.
        max_val = max(gm[iid] for iid, _ in pairs)
        if add > (cap - cur) + max_val - 1:
            return {"code": 3503, "reason": "favour_exceeds_cap", "favour": cur,
                    "add": add, "cap": cap, "max_allowed": (cap - cur) + max_val - 1}
        before = {"favour": cur, "level": _int(rec.get("level")),
                  "break_lv": _int(rec.get("break_lv")), "room_unlocked": bool(rec.get("room_unlocked"))}
        bag_del = _bag_del(st, {iid: cnt for iid, cnt in pairs})
        rec["favour"] = cur + add
        unlocked_now = False
        if _int(rec.get("break_lv")) <= 0 and rec["favour"] >= _int(ec.get("unlock_impress"), 1000):
            rec["break_lv"] = 1
            rec["unlock_ts"] = now
            rec["room_unlocked"] = False
            unlocked_now = True
        _sync_talent(eid, rec)
        rec["level"] = _calc_level(eid, rec["favour"], _int(rec.get("break_lv")))
        newly = _unlock_eligible_skills(eid, rec, st.data) if _int(rec.get("level")) > 0 else []
        eroot = _root(st.data)
        eroot["gift_affinity_total"] = _int(eroot.get("gift_affinity_total")) + add
        st.save()
        st.audit("expert_send_gift", category="expert", before=before,
                 after={"favour": rec["favour"], "level": rec["level"],
                        "break_lv": _int(rec.get("break_lv")), "room_unlocked": bool(rec.get("room_unlocked")),
                        "unlocked": unlocked_now, "new_skills": newly},
                 detail={"expert_id": eid, "items": [{"id": i, "count": c} for i, c in pairs],
                         "add_favour": add})
        return {"code": 0, "expert": _expert_push(eid, rec), "bag_del": bag_del,
                "unlocked": unlocked_now, "new_skills": newly,
                "level_up": _int(rec.get("level")) > _int(before.get("level")),
                "add_favour": add, "favour": rec["favour"], "level": _int(rec.get("level"))}


def add_travel_affinity(st, eid: int, amount: int, now: int | None = None,
                        event_id: int = 0) -> dict:
    """Grant affinity from a Tundra/Frontier Trek segment reward group.

    Uses the same join/level/cap rules as gifts: while the current class cap is
    not yet reached the gain is clamped to the cap; once reached, further travel
    affinity adds nothing until the player breaks the relationship class.
    """
    now = _now() if now is None else int(now)
    eid, amount, event_id = _int(eid), max(0, _int(amount)), _int(event_id)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if not rec:
            return {"code": 3503, "reason": "unknown_expert"}
        old_favour = _int(rec.get("favour"))
        old_lv = _int(rec.get("level"))
        cap = _class_full_favour(eid, _int(rec.get("break_lv")))
        if amount <= 0 or old_favour >= cap:
            new_favour = old_favour
        else:
            new_favour = min(cap, old_favour + amount)
        applied = new_favour - old_favour
        if applied <= 0:
            return {"code": 0, "add_favour": 0, "favour": old_favour,
                    "old_favour": old_favour, "old_lv": old_lv, "new_lv": old_lv,
                    "unlocked": False, "new_skills": [], "expert": None}
        rec["favour"] = new_favour
        unlocked_now = False
        if _int(rec.get("break_lv")) <= 0 and new_favour >= _int(ec.get("unlock_impress"), 1000):
            rec["break_lv"] = 1
            rec["unlock_ts"] = now
            rec["room_unlocked"] = False
            unlocked_now = True
        _sync_talent(eid, rec)
        rec["level"] = _calc_level(eid, new_favour, _int(rec.get("break_lv")))
        newly = _unlock_eligible_skills(eid, rec, st.data) if _int(rec.get("level")) > 0 else []
        new_lv = _int(rec.get("level"))
        st.save()
        st.audit("expert_travel_affinity", category="expert",
                 before={"favour": old_favour, "level": old_lv,
                         "break_lv": 0 if unlocked_now else _int(rec.get("break_lv"))},
                 after={"favour": new_favour, "level": new_lv,
                        "break_lv": _int(rec.get("break_lv")), "unlocked": unlocked_now,
                        "new_skills": newly},
                 detail={"expert_id": eid, "event_id": event_id,
                         "requested": amount, "applied": applied, "cap": cap,
                         "unlocked": bool(unlocked_now)})
        return {"code": 0, "add_favour": applied, "favour": new_favour,
                "old_favour": old_favour, "old_lv": old_lv, "new_lv": new_lv,
                "unlocked": unlocked_now, "new_skills": newly,
                "expert": _expert_push(eid, rec)}


def unlock_room(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        if not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if _int(rec.get("level")) <= 0:
            return {"code": 3503, "reason": "expert_locked"}
        if rec.get("room_unlocked"):
            return {"code": 0, "already": True, "expert": _expert_push(eid, rec), "changed": False}
        rec["room_unlocked"] = True
        st.save()
        st.audit("expert_room_unlock", category="expert", before={"room_unlocked": False},
                 after={"room_unlocked": True}, detail={"expert_id": eid})
        return {"code": 0, "already": False, "changed": True, "expert": _expert_push(eid, rec)}


def claim_story(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if _int(rec.get("level")) <= 0:
            return {"code": 3503, "reason": "expert_locked"}
        if rec.get("story_rewarded"):
            return {"code": 3503, "reason": "story_already_claimed"}
        granted, res_add, bag_add = _grant_pairs(st, ec.get("story_reward") or [], "expert_story_reward")
        rec["story_rewarded"] = True
        st.save()
        st.audit("expert_story_reward", category="expert", before={"story_rewarded": False},
                 after={"story_rewarded": True, "gems": st.res(101)},
                 detail={"expert_id": eid, "rewards": granted})
        return {"code": 0, "expert": _expert_push(eid, rec), "rewards": granted,
                "res_add": res_add, "bag_add": bag_add}


def exchange_debris(st, eid: int, count: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, count = _int(eid), _int(count)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if _int(rec.get("level")) <= 0:
            return {"code": 3503, "reason": "expert_locked"}
        if count <= 0 or count > 10_000_000:
            return {"code": 3503, "reason": "bad_count"}
        src, dst = _int(ec.get("exchange_cost")), _int(ec.get("state_up_item"))
        have = st.item_count(src)
        if have < count:
            return {"code": 51, "reason": "not_enough_item", "item": src, "need": count, "have": have}
        st.add_item(src, -count)
        st.add_item(dst, count)
        st.save()
        st.audit("expert_debris_exchange", category="expert",
                 before={str(src): have, str(dst): st.item_count(dst) - count},
                 after={str(src): st.item_count(src), str(dst): st.item_count(dst)},
                 detail={"expert_id": eid, "from": src, "to": dst, "count": count})
        return {"code": 0, "bag_del": [{"id": src, "count": count}],
                "bag_add": [{"id": dst, "count": count}], "count": count}


def break_expert(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if _int(rec.get("level")) <= 0:
            return {"code": 3503, "reason": "expert_locked"}
        bl = _int(rec.get("break_lv"))
        full = _max_class(eid)
        if bl >= full:
            return {"code": 3503, "reason": "full_break"}
        nxt = bl + 1
        cc = _class_cfg(eid, nxt) or {}
        need_lv = _int(cc.get("need_expect_level"))
        if _int(rec.get("level")) < need_lv:
            return {"code": 3503, "reason": "level_requirement", "need_level": need_lv,
                    "level": _int(rec.get("level"))}
        item = _int(ec.get("state_up_item"))
        cost = _int(cc.get("debris_cost"))
        have = st.item_count(item)
        if have < cost:
            return {"code": 51, "reason": "not_enough_item", "item": item, "need": cost, "have": have}
        before = {"break_lv": bl, "level": _int(rec.get("level")), "talent_lv": bl,
                  "item": have}
        if cost > 0:
            st.add_item(item, -cost)
        rec["break_lv"] = nxt
        _sync_talent(eid, rec)
        # A class break raises the reachable level cap; stored favour (including a
        # last-gift overshoot) may immediately satisfy higher level thresholds.
        rec["level"] = _calc_level(eid, _int(rec.get("favour")), nxt)
        newly = _unlock_eligible_skills(eid, rec, st.data)
        st.save()
        st.audit("expert_break", category="expert", before=before,
                 after={"break_lv": nxt, "talent_lv": nxt, "item": st.item_count(item),
                        "level": _int(rec.get("level")), "new_skills": newly},
                 detail={"expert_id": eid, "class": nxt, "cost_item": item, "cost": cost})
        return {"code": 0, "expert": _expert_push(eid, rec),
                "bag_del": ([{"id": item, "count": cost}] if cost > 0 else []),
                "new_skills": newly, "break_lv": nxt, "class": nxt}


# ---------------------------------------------------------------------------
# drawings
# ---------------------------------------------------------------------------

def _drawing_tab_ok(eid: int, rec: dict, data: dict) -> bool:
    ec = _expert_cfg(eid) or {}
    return _cond_ok(eid, ec.get("drawing_condition"), rec, data)


def drawing_lv_up(st, eid: int, count: int = 1, onekey: bool = False, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, count = _int(eid), _int(count)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        ec = _expert_cfg(eid)
        if not ec:
            return {"code": 3503, "reason": "unknown_expert"}
        rec = _get_rec(st, eid)
        if _int(rec.get("level")) <= 0:
            return {"code": 3503, "reason": "expert_locked"}
        if not _drawing_tab_ok(eid, rec, st.data):
            return {"code": 3503, "reason": "drawing_locked", "condition": ec.get("drawing_condition")}
        if count <= 0:
            return {"code": 3503, "reason": "bad_count"}
        dtype = _int(ec.get("drawing_type"), 1)
        max_lv = _int((config().get("drawing_max_level") or {}).get(str(dtype)))
        cur = _int(rec.get("drawing_lv"))
        if cur >= max_lv:
            return {"code": 3503, "reason": "drawing_full"}
        if cur + count > max_lv:
            return {"code": 3503, "reason": "drawing_exceeds_max", "count": count,
                    "remain": max_lv - cur}
        rows = (config().get("drawing_levels") or {}).get(str(dtype)) or {}
        total_cost = 0
        for lv in range(cur + 1, cur + count + 1):
            row = rows.get(str(lv))
            if not row:
                return {"code": 3503, "reason": "drawing_config_missing", "level": lv}
            total_cost += _int(row.get("cost"))
        item = _int(ec.get("state_up_item"))
        have = st.item_count(item)
        if have < total_cost:
            return {"code": 51, "reason": "not_enough_item", "item": item,
                    "need": total_cost, "have": have}
        before = {"drawing_lv": cur, "item": have}
        if total_cost > 0:
            st.add_item(item, -total_cost)
        rec["drawing_lv"] = cur + count
        st.save()
        st.audit("expert_drawing_lv_up", category="expert", before=before,
                 after={"drawing_lv": cur + count, "item": st.item_count(item)},
                 detail={"expert_id": eid, "count": count, "onekey": bool(onekey),
                         "type": dtype, "cost_item": item, "cost": total_cost})
        return {"code": 0, "expert": _expert_push(eid, rec),
                "bag_del": ([{"id": item, "count": total_cost}] if total_cost > 0 else []),
                "drawing_lv": cur + count, "count": count}


# ---------------------------------------------------------------------------
# skills: research / speedup / cancel / level up
# ---------------------------------------------------------------------------

def _learning_choice(time_type: int) -> dict | None:
    for c in (_system_cfg().get("learning_choices") or []):
        if _int(c.get("idx")) == int(time_type):
            return c
    return None


def _active_learning(data: dict, now: int, exclude: tuple[int, int] | None = None) -> tuple[int, int] | None:
    root = _root(data)
    for eid in _num_keys(root):
        rec = root.get(str(eid)) or {}
        for sid_s, sk in (rec.get("skills") or {}).items():
            if not isinstance(sk, dict):
                continue
            sid = _int(sid_s)
            if exclude is not None and (eid, sid) == exclude:
                continue
            if _int(sk.get("end_ts")) > now:
                return eid, sid
    return None


def skill_research(st, eid: int, sid: int, time_type: int, use_diamond: bool = False,
                   now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, sid, time_type = _int(eid), _int(sid), _int(time_type)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        if not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        rec, sk = _get_skill(st, eid, sid)
        if not rec or not sk or not _skill_belongs(eid, sid):
            return {"code": 3503, "reason": "unknown_skill"}
        sc = _skill_cfg(sid) or {}
        if _int(sc.get("type")) != 2:
            return {"code": 3503, "reason": "talent_not_researchable"}
        if _int(rec.get("level")) <= 0 or _int(sk.get("lv")) <= 0:
            return {"code": 3503, "reason": "skill_locked"}
        max_lv = _skill_max_level(sid)
        max_exp = _skill_max_exp(sid)
        if _int(sk.get("lv")) >= max_lv or _int(sk.get("exp")) >= max_exp:
            return {"code": 3503, "reason": "skill_exp_full"}
        active = _active_learning(st.data, now)
        if active is not None:
            return {"code": 3503, "reason": "already_learning",
                    "expert_id": active[0], "skill_id": active[1]}
        choice = _learning_choice(time_type)
        if not choice:
            return {"code": 3503, "reason": "bad_time_type"}
        if not _cond_ok(eid, choice.get("lock"), rec, st.data):
            return {"code": 3503, "reason": "time_type_locked", "lock": choice.get("lock")}
        rate = _int(_system_cfg().get("learning_exp"), 1) or 1
        remain_exp = max(0, max_exp - _int(sk.get("exp")))
        if remain_exp <= 0:
            return {"code": 3503, "reason": "skill_exp_full"}
        need_sec = int(math.ceil(remain_exp / float(rate)))
        actual = min(_int(choice.get("time")), need_sec)
        if actual <= 0:
            return {"code": 3503, "reason": "zero_learn_time"}
        gain = min(remain_exp, int(actual * rate))
        before = {"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                  "end_ts": _int(sk.get("end_ts")), "learn_time": _int(sk.get("learn_time"))}
        if use_diamond:
            price = float(_system_cfg().get("time_convert_price") or 0.2222222222222222)
            gems = int(math.ceil(actual * price))
            have = st.res(101)
            if have < gems:
                return {"code": 51, "reason": "not_enough_diamonds", "rid": 101,
                        "need": gems, "have": have}
            if gems > 0:
                st.spend(101, gems)
                st.note_resource_reason(101, "expert_skill_research")
            sk["exp"] = _int(sk.get("exp")) + gain
            sk["end_ts"] = 0
            sk["learn_time"] = 0
            eroot = _root(st.data)
            eroot["learn_seconds_total"] = _int(eroot.get("learn_seconds_total")) + actual
            st.save()
            st.audit("expert_skill_research", category="expert", before=before,
                     after={"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                            "end_ts": 0, "learn_time": 0},
                     detail={"expert_id": eid, "skill_id": sid, "time_type": time_type,
                             "use_diamond": True, "duration": actual, "exp_gain": gain,
                             "diamonds": gems})
            return {"code": 0, "skill": _skill_push(eid, rec, sid),
                    "res_del": ([{"id": 101, "count": gems}] if gems > 0 else []),
                    "gems": gems, "duration": actual, "exp_gain": gain, "use_diamond": True}
        sk["end_ts"] = now + actual
        sk["learn_time"] = actual
        st.save()
        st.audit("expert_skill_research", category="expert", before=before,
                 after={"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                        "end_ts": sk["end_ts"], "learn_time": actual},
                 detail={"expert_id": eid, "skill_id": sid, "time_type": time_type,
                         "use_diamond": False, "duration": actual})
        return {"code": 0, "skill": _skill_push(eid, rec, sid), "res_del": [],
                "duration": actual, "use_diamond": False, "end_ts": sk["end_ts"]}


def skill_speedup(st, eid: int, sid: int, use_diamond: bool, items=None,
                  now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, sid = _int(eid), _int(sid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        rec, sk = _get_skill(st, eid, sid)
        if not rec or not sk or not _skill_belongs(eid, sid) or not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_skill"}
        if _int(sk.get("end_ts")) <= now:
            return {"code": 3503, "reason": "not_learning"}
        if not use_diamond:
            # Learning-speedup item durations are not extracted/mapped yet; do not
            # silently consume items or fake progress.
            return {"code": 3503, "reason": "speedup_item_unmapped"}
        remaining = max(1, _int(sk.get("end_ts")) - now)
        price = float(_system_cfg().get("time_convert_price") or 0.2222222222222222)
        gems = int(math.ceil(remaining * price))
        have = st.res(101)
        if have < gems:
            return {"code": 51, "reason": "not_enough_diamonds", "rid": 101,
                    "need": gems, "have": have}
        before = {"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                  "end_ts": _int(sk.get("end_ts")), "learn_time": _int(sk.get("learn_time"))}
        if gems > 0:
            st.spend(101, gems)
            st.note_resource_reason(101, "expert_skill_speedup")
        rate = _int(_system_cfg().get("learning_exp"), 1) or 1
        max_exp = _skill_max_exp(sid)
        gain = min(max(0, max_exp - _int(sk.get("exp"))), _int(sk.get("learn_time")) * rate)
        if _int(before.get("learn_time")) > 0:
            eroot = _root(st.data)
            eroot["learn_seconds_total"] = _int(eroot.get("learn_seconds_total")) + _int(before["learn_time"])
        sk["exp"] = _int(sk.get("exp")) + gain
        sk["end_ts"] = 0
        sk["learn_time"] = 0
        st.save()
        st.audit("expert_skill_speedup", category="expert", before=before,
                 after={"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                        "end_ts": 0, "learn_time": 0},
                 detail={"expert_id": eid, "skill_id": sid, "use_diamond": True,
                         "remaining": remaining, "diamonds": gems, "exp_gain": gain})
        return {"code": 0, "skill": _skill_push(eid, rec, sid),
                "res_del": ([{"id": 101, "count": gems}] if gems > 0 else []),
                "give_change": [], "gems": gems, "exp_gain": gain, "finished": True}


def skill_cancel(st, eid: int, sid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, sid = _int(eid), _int(sid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        rec, sk = _get_skill(st, eid, sid)
        if not rec or not sk or not _skill_belongs(eid, sid) or not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_skill"}
        if _int(sk.get("end_ts")) <= now:
            return {"code": 3503, "reason": "not_learning"}
        before = {"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                  "end_ts": _int(sk.get("end_ts")), "learn_time": _int(sk.get("learn_time"))}
        sk["end_ts"] = 0
        sk["learn_time"] = 0
        st.save()
        st.audit("expert_skill_cancel", category="expert", before=before,
                 after={"lv": _int(sk.get("lv")), "exp": _int(sk.get("exp")),
                        "end_ts": 0, "learn_time": 0},
                 detail={"expert_id": eid, "skill_id": sid})
        return {"code": 0, "skill": _skill_push(eid, rec, sid)}


def skill_lv_up(st, eid: int, sid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, sid = _int(eid), _int(sid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        if not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        rec, sk = _get_skill(st, eid, sid)
        if not rec or not sk or not _skill_belongs(eid, sid):
            return {"code": 3503, "reason": "unknown_skill"}
        sc = _skill_cfg(sid) or {}
        if _int(sc.get("type")) != 2:
            return {"code": 3503, "reason": "talent_not_upgradable"}
        lv = _int(sk.get("lv"))
        if lv <= 0:
            return {"code": 3503, "reason": "skill_locked"}
        max_lv = _skill_max_level(sid)
        if lv >= max_lv:
            return {"code": 3503, "reason": "skill_max_level"}
        nxt_cfg = _skill_lv_cfg(sid, lv + 1)
        if not nxt_cfg:
            return {"code": 3503, "reason": "skill_level_config_missing"}
        need_exp = _int(nxt_cfg.get("exp_need"))
        if _int(sk.get("exp")) < need_exp:
            return {"code": 3503, "reason": "exp_not_enough", "need_exp": need_exp,
                    "exp": _int(sk.get("exp"))}
        if not _cond_ok(eid, nxt_cfg.get("condition"), rec, st.data):
            return {"code": 3503, "reason": "condition_locked",
                    "condition": nxt_cfg.get("condition")}
        cost_pairs = _req_pairs(nxt_cfg.get("cost") or [])
        for iid, cnt in cost_pairs:
            if st.item_count(iid) < cnt:
                return {"code": 51, "reason": "not_enough_item", "item": iid,
                        "need": cnt, "have": st.item_count(iid)}
        before = {"lv": lv, "exp": _int(sk.get("exp"))}
        bag_del = _bag_del(st, {iid: cnt for iid, cnt in cost_pairs})
        sk["lv"] = lv + 1
        st.save()
        st.audit("expert_skill_lv_up", category="expert", before=before,
                 after={"lv": lv + 1, "exp": _int(sk.get("exp"))},
                 detail={"expert_id": eid, "skill_id": sid,
                         "cost": [{"id": i, "count": c} for i, c in cost_pairs]})
        return {"code": 0, "skill": _skill_push(eid, rec, sid),
                "bag_del": bag_del, "lv": lv + 1}


# ---------------------------------------------------------------------------
# active skills (req_use_expert_skill)
# ---------------------------------------------------------------------------

def _skill_active_effect(sid: int, lv: int, effect_type: int) -> list | None:
    cfg = _skill_lv_cfg(sid, lv) or {}
    for entry in (cfg.get("sp_buffs") or []):
        if _int(entry[0]) == int(effect_type):
            return entry
    return None


def _highest_soldier_for_camp(st, bid: int) -> int:
    info = _CAMP_BY_BID.get(int(bid))
    if not info:
        return 0
    tname, prefix = info
    b = st.building(int(bid))
    if not isinstance(b, dict) or _int(b.get("lv")) <= 0:
        return 0
    camp_lv = _int(b.get("lv"))
    types = _troops().get("types") or {}
    tiers = (types.get(tname) or {}).get("tiers") or {}
    best_tier, best_sid = 0, 0
    for t_s, row in tiers.items():
        t = _int(t_s)
        if t <= 0 or t > 10:  # T11/T12 need Fire Crystal unlocks (not modelled)
            continue
        if _int(row.get("unlock_camp_level"), 999) <= camp_lv:
            if t > best_tier:
                best_tier = t
                best_sid = _int(row.get("sid")) or (prefix * 10000 + t * 100)
    return best_sid


def use_expert_skill(st, eid: int, sid: int, effect_type: int = 0, param1: int = 0,
                     now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid, sid, effect_type, param1 = _int(eid), _int(sid), _int(effect_type), _int(param1)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        if not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        rec, sk = _get_skill(st, eid, sid)
        if not rec or not sk or not _skill_belongs(eid, sid):
            return {"code": 3503, "reason": "unknown_skill"}
        if _int(rec.get("level")) <= 0 or _int(sk.get("lv")) <= 0:
            return {"code": 3503, "reason": "skill_locked"}
        lv = _int(sk.get("lv"))
        cfg = _skill_lv_cfg(sid, lv) or {}
        active_entries = {}
        for entry in (cfg.get("sp_buffs") or []):
            if entry and _int(entry[0]) in (14, 18):
                active_entries[_int(entry[0])] = entry
        if effect_type == 0:
            targets = list(active_entries.keys())
            if not targets:
                return {"code": 3503, "reason": "no_active_effect"}
        else:
            targets = [effect_type]
        # Plan and validate every requested effect before mutating anything.
        plan = []
        for et in targets:
            entry = active_entries.get(et)
            if not entry:
                return {"code": 3503, "reason": "unsupported_effect", "effect_type": et}
            eff = _effect_find(sk, et)
            if eff and _same_day(eff.get("last_refresh_time"), now):
                return {"code": 3503, "reason": "already_used_today", "effect_type": et}
            params = entry[1:]
            cnt = _int(params[0]) if params else 0
            if cnt <= 0:
                return {"code": 3503, "reason": "bad_effect_param"}
            if et == 14:  # RECRUITMENT_LOYALTY -> bag item 610110 x value
                plan.append({"et": 14, "cnt": cnt})
            elif et == 18:  # DAILY_TAKE_BARRACK_SOLDIER -> soldiers for camp bid param1
                if param1 not in _CAMP_BY_BID:
                    return {"code": 3503, "reason": "bad_barrack_bid", "param1": param1}
                soldier_id = _highest_soldier_for_camp(st, param1)
                if soldier_id <= 0:
                    return {"code": 3503, "reason": "no_unlocked_soldier", "bid": param1}
                plan.append({"et": 18, "cnt": cnt, "soldier_id": soldier_id})
        before = {"lv": lv, "effects": _effects_push(sk)}
        effects_out, bag_add, soldier_add, changes = [], [], [], []
        if not isinstance(sk.get("effects"), list):
            sk["effects"] = []
        for p in plan:
            et, cnt = p["et"], p["cnt"]
            eff = _effect_find(sk, et)
            if eff is None:
                eff = {"id": et, "last_refresh_time": now}
                sk["effects"].append(eff)
            else:
                eff["last_refresh_time"] = now
            if et == 14:
                st.add_item(610110, cnt)
                bag_add.append({"id": 610110, "count": cnt})
                effects_out.append({"id": et, "last_refresh_time": now,
                                    "recruitment_loyalty_info": {"count": cnt}})
                changes.append({"effect": et, "loyalty": cnt})
            elif et == 18:
                soldier_id = p["soldier_id"]
                sold = st.data.setdefault("soldiers", {})
                idle = sold.setdefault("idle", {})
                idle[str(soldier_id)] = _int(idle.get(str(soldier_id))) + cnt
                soldier_add.append({"id": soldier_id, "count": cnt})
                effects_out.append({"id": et, "last_refresh_time": now,
                                    "barrack_soldier_info": {"soldier_id": soldier_id,
                                                             "soldier_count": cnt}})
                changes.append({"effect": et, "barrack_bid": param1,
                                "soldier_id": soldier_id, "soldier_count": cnt})
        st.save()
        st.audit("expert_use_skill", category="expert",
                 before=before, after={"lv": lv, "effects": _effects_push(sk)},
                 detail={"expert_id": eid, "skill_id": sid, "effect_type": effect_type,
                         "param1": param1, "changes": changes})
        return {"code": 0, "effects": effects_out,
                "skill": _skill_push(eid, rec, sid),
                "bag_add": bag_add, "soldier_add": soldier_add}


def mark_debut_shown(st, eid: int, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    eid = _int(eid)
    with st.lock:
        _ensure_locked(st, now, offline=True, completed=[])
        if not _expert_cfg(eid):
            return {"code": 3503, "reason": "unknown_expert"}
        shown = _system(st.data).setdefault("debut_shown", {})
        if not isinstance(shown, dict):
            shown = {}
            _system(st.data)["debut_shown"] = shown
        if shown.get(str(eid)) != now:
            shown[str(eid)] = now
            st.save()
        return {"code": 0}


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------

def _eid(req) -> int:
    req = req or {}
    return _int(req.get("expert_id", req.get("id", 0)))


def _sid(req) -> int:
    req = req or {}
    return _int(req.get("skill_id", req.get("id", 0)))


def _emit(srv, conn, res: dict) -> None:
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
    if res.get("res_del"):
        push(srv, conn, "notify_resource_update", {"type": "del", "data": res["res_del"]})
    if res.get("bag_del"):
        push(srv, conn, "notify_backpack_update", {"type": "del", "data": res["bag_del"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    if res.get("soldier_add"):
        push(srv, conn, "notify_soldier_update", {"type": "add", "data": res["soldier_add"]})
    if res.get("skill"):
        # skill pushes need expert_id; caller normalises into _skill_ctx
        ctx = res.get("_skill_ctx") or {}
        push(srv, conn, "notify_update_expert_skill_info",
             {"expert_id": _int(ctx.get("expert_id")), "skill_info": res["skill"]})
    if res.get("expert"):
        push(srv, conn, "notify_update_expert_info", {"expert": res["expert"]})


def _with_ctx(res: dict, eid: int) -> dict:
    if res.get("skill"):
        res["_skill_ctx"] = {"expert_id": int(eid)}
    return res


@features.handler("req_expert_unlock_room")
def h_expert_unlock_room(srv, conn, req):
    res = unlock_room(srv.state, _eid(req))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    if res.get("changed", True):
        _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_send_gift")
def h_expert_send_gift(srv, conn, req):
    res = send_gift(srv.state, _eid(req), (req or {}).get("items"))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_break")
def h_expert_break(srv, conn, req):
    res = break_expert(srv.state, _eid(req))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_story")
def h_expert_story(srv, conn, req):
    res = claim_story(srv.state, _eid(req))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_skill_research")
def h_expert_skill_research(srv, conn, req):
    req = req or {}
    eid = _eid(req)
    res = skill_research(srv.state, eid, _sid(req), _int(req.get("time_type") or 1),
                         bool(req.get("use_diamond")))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, _with_ctx(res, eid))
    return ok()


@features.handler("req_expert_skill_research_speedup")
def h_expert_skill_research_speedup(srv, conn, req):
    req = req or {}
    eid = _eid(req)
    res = skill_speedup(srv.state, eid, _sid(req), bool(req.get("use_diamond")),
                        req.get("items"))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, _with_ctx(res, eid))
    return ok(give_change=res.get("give_change") or [])


@features.handler("req_expert_skill_cancel_research")
def h_expert_skill_cancel_research(srv, conn, req):
    eid = _eid(req)
    res = skill_cancel(srv.state, eid, _sid(req))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, _with_ctx(res, eid))
    return ok()


@features.handler("req_expert_skill_lv_up")
def h_expert_skill_lv_up(srv, conn, req):
    eid = _eid(req)
    res = skill_lv_up(srv.state, eid, _sid(req))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, _with_ctx(res, eid))
    return ok()


@features.handler("req_expert_drawing_lv_up")
def h_expert_drawing_lv_up(srv, conn, req):
    res = drawing_lv_up(srv.state, _eid(req), 1, False)
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_drawing_onekey_lv_up")
def h_expert_drawing_onekey_lv_up(srv, conn, req):
    res = drawing_lv_up(srv.state, _eid(req), _int((req or {}).get("cnt") or 0), True)
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_debris_exchange")
def h_expert_debris_exchange(srv, conn, req):
    req = req or {}
    res = exchange_debris(srv.state, _eid(req), _int(req.get("count") or 0))
    if res.get("code") != 0:
        return ok(code=res.get("code"))
    _emit(srv, conn, res)
    return ok()


@features.handler("req_expert_debut_shown")
def h_expert_debut_shown(srv, conn, req):
    res = mark_debut_shown(srv.state, _eid(req))
    return ok(code=res.get("code") or 0)


@features.handler("req_get_expert_quest_award")
def h_expert_quest_award(srv, conn, req):
    # Quests are not wired yet; never grant a fake reward.
    return ok(code=3503)


@features.handler("req_use_expert_skill")
def h_use_expert_skill(srv, conn, req):
    req = req or {}
    eid = _eid(req)
    res = use_expert_skill(srv.state, eid, _sid(req), _int(req.get("effect_type") or 0),
                           _int(req.get("param1") or 0))
    if res.get("code") != 0:
        return ok(code=res.get("code"), effects=[], skill_info={})
    _emit(srv, conn, _with_ctx(res, eid))
    return ok(effects=res.get("effects") or [], skill_info=res.get("skill") or {})
