"""Online reward (req_receive_online_reward) with real config for natural start.

Config: tools/online_reward_config.json (gen_online_reward_config.py) from
client first_online_rewards (9 guaranteed drop rewards) + online_rewards
(cooldown schedule) + drop_conf.

Natural rule: claim #n of the day grants rewards[n] and starts a cooldown of
durations[n+1] seconds; after all rewards are claimed the next reward unlocks
at the next local day.  Legacy mid-game fixtures delegate to the previous
60s/2000-food-wood handler so old tests remain unchanged.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import features
from features import ok, push

_CFG = None
_ORIG = None  # set on import to the previous req_receive_online_reward handler


def config() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = json.loads((Path(__file__).resolve().parent / "online_reward_config.json")
                          .read_text("utf-8"))
    return _CFG


def _day_str(now: int) -> str:
    return time.strftime("%Y%m%d", time.gmtime(int(now)))


def _next_midnight(now: int) -> int:
    return (int(now) // 86400 + 1) * 86400


def state_view(data: dict, now: int | None = None) -> dict:
    now = int(now or time.time())
    o = data.get("online_reward") if isinstance(data.get("online_reward"), dict) else {}
    day = _day_str(now)
    if o.get("day") != day:
        claims = 0
        next_ts = 0
    else:
        claims = int(o.get("claims_today") or 0)
        next_ts = int(o.get("next_ts") or 0)
    return {
        "receive_start_time": next_ts if claims > 0 else 0,
        "day_count": claims,
        "reward_duration": 0,
    }


def init_push_payload(data: dict, now: int | None = None) -> dict:
    return {
        "online_reward": state_view(data, now),
        "spec_reward": {"receive_time": 0},
    }


def _natural_handler(srv, conn, req):
    st = srv.state
    now = int(time.time())
    cfg = config()
    rewards = cfg.get("rewards") or []
    durations = cfg.get("durations") or []
    pushes = []
    with st.lock:
        o = st.data.setdefault("online_reward", {})
        day = _day_str(now)
        if o.get("day") != day:
            o["day"] = day
            o["claims_today"] = 0
            o["next_ts"] = 0
        claims = int(o.get("claims_today") or 0)
        next_ts = int(o.get("next_ts") or 0)
        if claims >= len(rewards):
            return ok(code=0, online_reward=[], receive_start_time=_next_midnight(now),
                      reward_duration=0)
        if claims > 0 and now < next_ts:
            return ok(code=0, online_reward=[], receive_start_time=next_ts,
                      reward_duration=max(0, next_ts - now))
        rw = rewards[claims]
        iid, cnt = int(rw["item_id"]), int(rw["count"])
        if 101 <= iid <= 199:
            st.add_res(iid, cnt)
            st.note_resource_reason(iid, "online_reward")
            pushes.append(("notify_resource_update", {"type": "add", "data": [{"id": iid, "count": cnt}]}))
        else:
            st.add_item(iid, cnt)
            pushes.append(("notify_backpack_update", {"type": "add", "data": [{"id": iid, "count": cnt}]}))
        wait = int(durations[claims + 1]) if claims + 1 < len(durations) else 7200
        if wait <= 0:
            wait = 1
        o["claims_today"] = claims + 1
        o["claims"] = int(o.get("claims") or 0) + 1
        o["last_claim"] = now
        o["next_ts"] = now + wait
        st.save()
        st.audit("online_reward_claim", category="economy",
                 before={"claims_today": claims}, after={"claims_today": claims + 1,
                                                          "next_ts": o["next_ts"]},
                 detail={"reward": [{"id": iid, "count": cnt}], "drop_id": rw.get("drop_id"),
                         "cooldown": wait})
        try:
            import daily as _daily
            _daily.add_progress(st, "online_reward", 1, now)
        except Exception:  # noqa: BLE001
            pass
    for name, payload in pushes:
        push(srv, conn, name, payload)
    return ok(code=0, online_reward=[{"id": iid, "count": cnt}],
              receive_start_time=int(o["next_ts"]), reward_duration=wait)


def install(orig_handler):
    global _ORIG
    _ORIG = orig_handler

    def handler(srv, conn, req):
        if srv.state.data.get("natural_start"):
            return _natural_handler(srv, conn, req)
        return _ORIG(srv, conn, req)
    handler.__module__ = getattr(orig_handler, "__module__", handler.__module__)
    handler.__name__ = getattr(orig_handler, "__name__", "h_receive_online_reward")
    handler.__qualname__ = getattr(orig_handler, "__qualname__", handler.__name__)
    handler.__wrapped__ = orig_handler
    features.HANDLERS["req_receive_online_reward"] = handler
    return handler
