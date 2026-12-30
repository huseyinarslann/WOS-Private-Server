"""Alliance technology (science) donations with real config costs.

Config: tools/alliance_tech_config.json (client alliance_science_detail/config:
278 levels keyed tid*10+level with need_donation_value, donate_cost,
cost_time, value, cost_alliance_resource).

Mechanics implemented:
  * one donation request pays the level's `donate_cost` (resources 102-105)
  * the donated amount is added as donation points for that level
  * reaching `need_donation_value` completes the level (science[tid] = level)
  * player contribution / weekly value grows by the donated points
  * diamond donation costs 50 gems (server setting; client config has no
    diamond amount) and adds one donate_cost worth of points
  * `cost_time` research timer and alliance-wide bonuses are not applied yet
    (documented, not faked).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MOCK_UID = 200217707
DIAMOND_DONATE_COST = 50

_CFG = None


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "alliance_tech_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[alliance-tech] config load failed: %r" % (e,), flush=True)
            _CFG = {"levels": {}, "techs": {}}
    return _CFG


def level_cfg(tid: int, level: int) -> dict | None:
    return (config().get("levels") or {}).get(str(int(tid) * 10 + int(level)))


def donate(st, tid: int, level: int, diamond: bool = False, now: int | None = None) -> dict:
    """Process one alliance science donation. Returns dict with code/points/..."""
    tid = int(tid or 0)
    lvl = int(level or 0)
    if tid <= 0:
        return {"code": 3503, "value": 0}
    with st.lock:
        a = st.alliance()
        if not isinstance(a, dict):
            return {"code": 3503, "value": 0}
        sci = a.setdefault("science", {})
        cur = int(sci.get(str(tid), 0) or 0)
        if lvl and lvl > cur + 1:
            return {"code": 3503, "value": 0}
        target = max(cur + 1, lvl) if lvl else cur + 1
        lvcfg = level_cfg(tid, target)
        if not lvcfg:
            return {"code": 3503, "value": 0, "reason": "max_level"}
        cost_pairs = [(int(i), int(c)) for i, c in (lvcfg.get("donate_cost") or [])]
        points = sum(c for _, c in cost_pairs) or 1
        if diamond:
            if not st.spend(101, DIAMOND_DONATE_COST):
                return {"code": 51, "value": 0}
        else:
            for iid, cnt in cost_pairs:
                if 101 <= iid <= 199:
                    if st.res(iid) < cnt:
                        return {"code": 51, "value": 0}
                elif st.item_count(iid) < cnt:
                    return {"code": 51, "value": 0}
            for iid, cnt in cost_pairs:
                if 101 <= iid <= 199:
                    st.spend(iid, cnt)
                    st.note_resource_reason(iid, "alliance_science_donate")
                else:
                    st.add_item(iid, -cnt)
        prog = a.setdefault("science_progress", {})
        key = str(tid * 10 + target)
        before = int(prog.get(key, 0) or 0)
        after = before + points
        need = int(lvcfg.get("need") or 0)
        completed = need > 0 and after >= need
        if completed:
            sci[str(tid)] = target
            prog.pop(key, None)
            after_final = 0
        else:
            prog[key] = after
            after_final = after
        contrib = a.setdefault("contribution", {})
        cur_pts = int(contrib.get(MOCK_UID, 0) or 0) + points
        contrib[MOCK_UID] = cur_pts
        a["science_points"] = int(a.get("science_points", 0) or 0) + points
        st.save()
        st.audit("alliance_science_donate", category="alliance",
                 before={"tid": tid, "level": cur, "progress": before},
                 after={"tid": tid, "level": target if completed else cur,
                        "progress": after_final, "contribution": cur_pts},
                 detail={"target_level": target, "donate_cost": cost_pairs,
                         "diamond": bool(diamond), "completed": completed, "need": need})
        return {"code": 0, "points": cur_pts, "completed": completed, "level": target,
                "progress": need if completed else after, "need": need, "tid": tid,
                "donated": points, "value": cur_pts}
