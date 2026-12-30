"""Garden Guide activity + 7-day Home Sign (Daybreak Island) handlers.

Real client config: tools/garden_activity_config.json (gen_garden_activity_config.py)
  * garden_guide: unlock_lv [1,19] (Furnace 19 unlocks Daybreak Island),
    stage=3, award_time=86400, awards per stage
  * garden_signin: 7 daily rewards (7031x1, 118x2000, 7025x1, 118x2500,
    118x3000, 118x3500, 7016x1)
Building ids (7031/7025/7016) are stored in homeland pieces (warehouse),
resource 118 goes to resources via experts._grant_pairs.

Protocols:
  req_home_guide_collect_reward {stage} -> code
  notify_home_guide_info {info:{start_ts, collect_reward}}
  req_home_sign_get_reward {day} -> code
  req_home_sign_get_all_reward -> {code, rewards, received_mark}
  notify_home_sign_info {info:{start_ts,end_ts,last_sign_ts,sign_days,free_award_record}}
"""
from __future__ import annotations

import features
import homeland
from features import ok, push


def _push_rewards(srv, conn, res: dict):
    if res.get("res_add"):
        push(srv, conn, "notify_resource_update", {"type": "add", "data": res["res_add"]})
    if res.get("bag_add"):
        push(srv, conn, "notify_backpack_update", {"type": "add", "data": res["bag_add"]})
    if res.get("pieces"):
        push(srv, conn, "notify_homeland_warehouse_item_update",
             {"buildings": res["pieces"], "items": [], "skins": []})


def _push_guide(srv, conn, st, now=None):
    info = homeland.home_guide_info(st, now)
    if info is not None:
        push(srv, conn, "notify_home_guide_info", info)


def _push_sign(srv, conn, st, now=None):
    info = homeland.home_sign_info(st, now)
    if info is not None:
        push(srv, conn, "notify_home_sign_info", info)


@features.handler("req_home_guide_collect_reward")
def h_home_guide_collect(srv, conn, req):
    stage = int((req or {}).get("stage") or 0)
    res = homeland.home_guide_claim(srv.state, stage)
    if int(res.get("code") or 0) != 0:
        return ok(code=int(res.get("code") or 3503))
    _push_rewards(srv, conn, res)
    _push_guide(srv, conn, srv.state)
    return ok(code=0)


@features.handler("req_home_sign_get_reward")
def h_home_sign_get(srv, conn, req):
    day = int((req or {}).get("day") or 0)
    res = homeland.home_sign_claim(srv.state, day)
    if int(res.get("code") or 0) != 0:
        return ok(code=int(res.get("code") or 3503))
    _push_rewards(srv, conn, res)
    _push_sign(srv, conn, srv.state)
    return ok(code=0)


@features.handler("req_home_sign_get_all_reward")
def h_home_sign_get_all(srv, conn, req):
    res = homeland.home_sign_claim_all(srv.state)
    if int(res.get("code") or 0) != 0:
        return ok(code=int(res.get("code") or 3503))
    _push_rewards(srv, conn, res)
    _push_sign(srv, conn, srv.state)
    received = {}
    for day in res.get("days") or []:
        received[str(int(day))] = {
            "day": int(day),
            "receive_type": [{"k": 1, "v": True}],
        }
    return ok(code=0, rewards=res.get("rewards") or [], received_mark=received)
