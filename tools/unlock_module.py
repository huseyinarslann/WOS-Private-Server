"""Natural-start module unlock protocol (req_unlock_module / notify_unlock_module_info).

Real client config: tools/unlock_config.json (gen_unlock_config.py) from
client v1.35.46 unlock_module_config + UnlockDefine.ModuleID +
LockConditionDefine.

Client flow (UnlockCtrl/UnlockRead):
  * EnterGame / condition changes evaluate unlock_module_config[module].condition
    locally; when completed and autoUnlock==1 (or the player confirms a manual
    unlock, autoUnlock==0) the client sends req_unlock_module {module}.
  * Login notify_unlock_module_info {module_unlocked:[...]} marks persisted
    server-side unlocks.

Server (natural accounts):
  * validates the module id against the 45 real rows and re-checks every
    condition against server state, so a crafted request cannot unlock a
    module early:
      stove            furnace (building 301) level >= value
      building_unlock  building <bid> level >= lv
      open_server_day  server open day (1 + days since account creation) >= day
      guide_step       persisted natural guide step >= step
      battlefield_day  TimeUtil.GetBattleFieldOpenDay == 1-based server open
                       day (UTC midnight anchor) >= day
  * persists data["unlocked_modules"] (sorted unique ints), audit module_unlock,
    idempotent on repeats; unmet/unknown -> 3503.
  * notify_unlock_module_info is added to login init pushes only when the
    account already has persisted unlocks (fresh natural init stays 56 pushes).
  * legacy fixture keeps the previous features_more handler (delegation).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok

_CFG = None
E_COND = 3503
_ORIG = {}


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((Path(__file__).resolve().parent / "unlock_config.json")
                          .read_text("utf-8"))
    return _CFG


def _int(v, default=0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def server_day(data: dict, now: int | None = None) -> int:
    """1-based server open day: client TimeUtil.GetSeverOpenDay() =
    floor((now - ZeroTime(serverOpen)) / 86400) + 1; ZeroTime is UTC midnight
    (notify_game_init utc_offset=0).  TimeUtil.GetBattleFieldOpenDay() reduces
    to the same value (GetBattleFieldOpenTime = ZeroTime(serverOpen))."""
    now = int(time.time()) if now is None else int(now)
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    open_mid = int(created) - (int(created) % 86400)
    return max(1, (int(now) - open_mid) // 86400 + 1)


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _building_lv(data: dict, bid: int) -> int:
    b = (data.get("buildings") or {}).get(str(int(bid)))
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def _guide_step(data: dict, gid: int) -> int:
    steps = ((data.get("guide") or {}).get("steps") or {})
    for k, v in steps.items():
        if _int(k) == int(gid):
            return _int(v)
    return 0


def guide_step(data: dict, gid: int) -> int:
    return _guide_step(data, gid)


def check_condition(data: dict, cond: dict, now: int) -> bool:
    kind = cond.get("kind")
    if kind == "stove":
        return _furnace_lv(data) >= _int(cond.get("value"))
    if kind == "building_unlock":
        return _building_lv(data, _int(cond.get("bid"))) >= _int(cond.get("lv"))
    if kind == "open_server_day":
        return server_day(data, now) >= _int(cond.get("day"))
    if kind == "battlefield_day":
        return server_day(data, now) >= _int(cond.get("day"))
    if kind == "guide_step":
        return _guide_step(data, _int(cond.get("guide_id"))) >= _int(cond.get("step"))
    # any future unknown condition is treated as locked.
    return False


def conditions_met(data: dict, entry: dict, now: int) -> bool:
    conds = entry.get("conditions") or []
    if not conds:
        return False
    return all(check_condition(data, c, now) for c in conds)


def unlocked_list(data: dict) -> list[int]:
    raw = data.get("unlocked_modules")
    if not isinstance(raw, list):
        return []
    mods = config()["modules"]
    return sorted(set(_int(x) for x in raw if str(_int(x)) in mods))


def is_unlocked(data: dict, module_id: int) -> bool:
    return int(module_id) in unlocked_list(data)


def init_payload(data: dict) -> dict | None:
    if not data.get("natural_start"):
        return None
    mods = unlocked_list(data)
    if not mods:
        return None
    return {"module_unlocked": mods}


def h_unlock_module(srv, conn, req):
    st = srv.state
    if not st.data.get("natural_start"):
        orig = _ORIG.get("req_unlock_module")
        if orig is None or orig is h_unlock_module:
            return ok()
        return orig(srv, conn, req)
    mid = _int((req or {}).get("module"))
    entry = config()["modules"].get(str(mid))
    if not isinstance(entry, dict):
        return ok(code=E_COND)
    now = int(time.time())
    with st.lock:
        cur = unlocked_list(st.data)
        if mid in cur:
            if st.data.get("unlocked_modules") != cur:
                st.data["unlocked_modules"] = cur
                st.save()
            return ok()
        if not conditions_met(st.data, entry, now):
            return ok(code=E_COND)
        cur = sorted(set(cur + [mid]))
        st.data["unlocked_modules"] = cur
        st.save()
        st.audit("module_unlock", category="unlock",
                 before={"module": mid, "unlocked": False},
                 after={"module": mid, "unlocked": True, "unlocked_modules": cur},
                 detail={"name": entry.get("name") or "",
                         "auto_unlock": bool(entry.get("auto_unlock")),
                         "conditions": entry.get("conditions") or [],
                         "server_day": server_day(st.data, now),
                         "furnace_lv": _furnace_lv(st.data)})
    return ok()


def install():
    cur = features.HANDLERS.get("req_unlock_module")
    if cur is not None and cur is not h_unlock_module:
        _ORIG["req_unlock_module"] = cur
    features.HANDLERS["req_unlock_module"] = h_unlock_module
