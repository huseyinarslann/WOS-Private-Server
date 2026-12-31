"""Natural-start in-game guide/tutorial state + survivor story requests.

Real client configs (tools/guide_config.json, gen_guide_config.py):
  * GuideDefine GuideConfig: 137 guides -> max step (client checks
    _guideData[id] >= step; GetRunningStep = stored + 1).
  * systemconfig.guide.survivor: init/health/sick survivor rows,
    dead_survivor_index=4, guide_sick_cure_time=360, guide_reward_hero=50006.

Legacy fixture keeps its previous behaviour (notify_guide_init all guides at
max step + original features_more handlers).  Natural-start accounts
(data["natural_start"]=True) start with an empty guide data list, exactly like
a fresh account: the client's own GuideBTreeModule evaluates the real tutorial
trees and reports finished steps through req_guide_set_step.

State data["guide"]:
  steps: {guide_id(str): completed_step(int)}   persisted, monotonic
  come_done: bool, come_option: int             Survivors_Join (200104)
  dead_done: bool, dead_sid: int                Plot_StoryLine step 8 (100101)

Handlers (natural only):
  req_guide_set_step      validate id/step (+1 progression, max step), persist
  req_guide_come_survivor option 1=accept all (2 healthy + 1 sick),
                          2=healthy only, 3=reject all; requires the real
                          bed 308/102 (FurnitureCreated trigger of the guide)
  req_guide_dead_survivor remove the survivor targeted by the client guide
                          tree during Plot_StoryLine step 8 (stored step ==
                          7; Guide_Plot_StoryLine_8 ParamName 309;101;66;106 ->
                          GetSidOnFid(bid,fid,nameId,modelId) survivor)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
E_COND = 3503
_ORIG = {}


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((Path(__file__).resolve().parent / "guide_config.json")
                          .read_text("utf-8"))
    return _CFG


def _guides() -> dict[int, int]:
    return {int(k): int(v["max_step"]) for k, v in config()["guides"].items()}


def _now() -> int:
    return int(time.time())


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def ensure_state(data: dict) -> dict:
    g = data.get("guide")
    if not isinstance(g, dict):
        g = {}
        data["guide"] = g
    raw = g.get("steps") if isinstance(g.get("steps"), dict) else {}
    steps = {}
    guides = _guides()
    for k, v in raw.items():
        gid, step = _int(k), _int(v)
        if gid in guides and 1 <= step <= guides[gid]:
            steps[str(gid)] = step
    g["steps"] = steps
    g.setdefault("come_done", False)
    g.setdefault("come_option", 0)
    g.setdefault("dead_done", False)
    g.setdefault("dead_sid", 0)
    return g


def init_push(st) -> dict:
    """notify_guide_init payload: only completed steps (empty for fresh natural)."""
    with st.lock:
        g = ensure_state(st.data)
        rows = [{"id": int(gid), "step": int(step)}
                for gid, step in sorted(g["steps"].items(), key=lambda kv: int(kv[0]))]
    return {"data": rows}


def _find_survivor(data: dict, sid: int):
    for s in data.get("survivors") or []:
        if isinstance(s, dict) and _int(s.get("sid")) == int(sid):
            return s
    return None


def _furniture_created(data: dict, bid: int, conf: int) -> bool:
    b = (data.get("buildings") or {}).get(str(int(bid)))
    if not isinstance(b, dict):
        return False
    for f in b.get("furniture") or []:
        if not isinstance(f, dict):
            continue
        base = f.get("base") if isinstance(f.get("base"), dict) else {}
        cf = _int(base.get("conf_fid"))
        if not cf and _int(f.get("fid")) >= 1_000_000:
            cf = _int(f.get("fid")) % 1_000_000
        if cf == int(conf) and _int(base.get("lv")) > 0:
            return True
    return False


def _new_survivor(sid: int, row: dict, now: int, sick: bool, cure_s: int) -> dict:
    return {
        "sid": int(sid),
        "status": 2 if sick else 0,
        "fid_source": _int(row.get("bid")) * 1_000_000 + _int(row.get("fid")),
        "fid_work": 0,
        "fid_ibed": 0,
        "cure_end_time": (int(now) + int(cure_s)) if sick else 0,
        "img_id": _int(row.get("img_id")),
        "name_id": _int(row.get("name_id")),
        "total_cure_time": int(cure_s) if sick else 0,
        "is_sick": bool(sick),
        "birth": int(now) - (22 + (int(sid) % 15)) * 365 * 86400,
        "occupation": 0,
    }


def _strip_furniture_sid(data: dict, sid: int) -> None:
    for b in (data.get("buildings") or {}).values():
        if not isinstance(b, dict):
            continue
        for f in b.get("furniture") or []:
            if not isinstance(f, dict):
                continue
            sl = f.get("sid_list")
            if isinstance(sl, list) and int(sid) in [_int(x) for x in sl]:
                f["sid_list"] = [x for x in sl if _int(x) != int(sid)]


def h_guide_set_step(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _ORIG["req_guide_set_step"](srv, conn, req)
    req = req or {}
    gid, step = _int(req.get("id")), _int(req.get("step"))
    # Wire schema req_guide_set_step.request only carries {id, step}; the
    # client's optional fakeEnd flag never reaches the server (sproto drops
    # it), so every valid request is a normal step sync (idempotent).
    guides = _guides()
    if gid not in guides or step < 1 or step > guides[gid]:
        return ok(code=E_COND)
    err = 0
    changed = False
    with st.lock:
        g = ensure_state(st.data)
        steps = g["steps"]
        cur = _int(steps.get(str(gid)), 0)
        if step == cur:
            return ok()  # duplicate delivery: idempotent success
        if step != cur + 1:
            err = E_COND
        else:
            steps[str(gid)] = step
            changed = True
            st.save()
            st.audit("guide_step", category="guide",
                     before={"id": gid, "step": cur},
                     after={"id": gid, "step": step,
                            "name": config()["guides"][str(gid)]["name"]})
    if err:
        return ok(code=err)
    return ok()


def h_guide_come_survivor(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _ORIG["req_guide_come_survivor"](srv, conn, req)
    option = _int((req or {}).get("option"))
    if option not in (1, 2, 3):
        return ok(code=E_COND)
    scfg = config()["survivor"]
    join_id = config()["guide_ids"]["Survivors_Join"]
    new_rows = []
    added = []
    err = 0
    with st.lock:
        g = ensure_state(st.data)
        cur = _int(g["steps"].get(str(join_id)), 0)
        if cur >= 1:
            return ok(code=E_COND)  # guide already finished
        if g.get("come_done"):
            return ok()  # idempotent retry before the step completion arrived
        # Real trigger of Guide_Survivors_Join_1: FurnitureCreated(308;102)
        if not _furniture_created(st.data, 308, 102):
            return ok(code=E_COND)
        rows = []
        if option == 1:
            rows.extend((r, False) for r in scfg["come_health"])
            rows.extend((r, True) for r in scfg["come_sick"])
        elif option == 2:
            rows.extend((r, False) for r in scfg["come_health"])
        now = _now()
        sid = max([_int(s.get("sid")) for s in (st.data.get("survivors") or [])
                   if isinstance(s, dict)] + [0])
        for row, sick in rows:
            sid += 1
            srow = _new_survivor(sid, row, now, sick, _int(scfg.get("guide_sick_cure_time")))
            st.data.setdefault("survivors", []).append(srow)
            added.append(srow)
            new_rows.append(dict(srow))
        g["come_done"] = True
        g["come_option"] = option
        st.save()
        st.audit("guide_come_survivor", category="guide", before={},
                 after={"option": option, "sids": [r["sid"] for r in added]},
                 detail={"guide": join_id, "furniture": "308;102"})
    if new_rows:
        push(srv, conn, "notify_survivor_add", {"survivor_list": new_rows})
    return ok()


def h_guide_dead_survivor(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        return _ORIG["req_guide_dead_survivor"](srv, conn, req)
    sid = _int((req or {}).get("sid"))
    plot_id = config()["guide_ids"]["Plot_StoryLine"]
    scfg = config()["survivor"]
    # The client's Guide_Plot_StoryLine_8 node calls
    # GuideHelper.ReqGuideDeadSurvivor("309;101;66;106"), which resolves the
    # sid through SurvivorSubsystem.GetSidOnFid(bid, fid, nameId, modelId) and
    # sends that sid.  It is NOT dead_survivor_index (that points at a
    # different init row on the client's own table); validate the exact
    # survivor the guide tree targets.
    dead_row = scfg.get("dead_target") or scfg["init"][int(scfg["dead_survivor_index"]) - 1]
    err = 0
    with st.lock:
        g = ensure_state(st.data)
        cur = _int(g["steps"].get(str(plot_id)), 0)
        if cur not in (7, 8):
            return ok(code=E_COND)
        if g.get("dead_done"):
            if _int(g.get("dead_sid")) == sid:
                return ok()
            return ok(code=E_COND)
        s = _find_survivor(st.data, sid)
        if s is None:
            return ok(code=E_COND)
        dead_bed = _int(dead_row["bid"]) * 1_000_000 + _int(dead_row["fid"])
        if (_int(s.get("img_id")) != _int(dead_row["img_id"])
                or _int(s.get("name_id")) != _int(dead_row["name_id"])
                or _int(s.get("fid_source")) != dead_bed):
            return ok(code=E_COND)
        st.data["survivors"] = [x for x in st.data.get("survivors") or []
                                if not (isinstance(x, dict) and _int(x.get("sid")) == sid)]
        _strip_furniture_sid(st.data, sid)
        g["dead_done"] = True
        g["dead_sid"] = sid
        st.save()
        st.audit("guide_dead_survivor", category="guide",
                 before={"sid": sid, "survivors": len(st.data["survivors"]) + 1},
                 after={"sid": sid, "survivors": len(st.data["survivors"])},
                 detail={"guide": plot_id, "step": 8})
    if err:
        return ok(code=err)
    return ok()


def install():
    for name in ("req_guide_set_step", "req_guide_come_survivor",
                 "req_guide_dead_survivor"):
        if name not in _ORIG:
            _ORIG[name] = features.HANDLERS.get(name)
    features.HANDLERS["req_guide_set_step"] = h_guide_set_step
    features.HANDLERS["req_guide_come_survivor"] = h_guide_come_survivor
    features.HANDLERS["req_guide_dead_survivor"] = h_guide_dead_survivor
