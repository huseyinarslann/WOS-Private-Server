"""Alliance chest / trap-score reward safety overrides.

Legacy features.h_alliance_chests granted unconditional free rewards
(+20 diamonds 101 and item 500000) for chest/trap/rank reward requests.
Alliance chest generation/config rewards are not modeled yet, so these
requests are explicitly rejected (3503) instead of granting free rewards;
state is never modified. `req_alliance_rank_get_rewards` is handled by
alliance_science.py (real donation rank rewards).
"""
from __future__ import annotations

import features

DENY = 3503


def _deny(srv, conn, req, extra: dict | None = None) -> dict:
    out = features.ok(code=DENY, rewards=[])
    if extra:
        out.update(extra)
    return out


@features.handler("req_alliance_receive_chest")
def h_alliance_receive_chest(srv, conn, req):
    # response has chest struct + optional trophy_received_count; merge defaults
    return _deny(srv, conn, req)


@features.handler("req_alliance_receive_chest_by_type")
def h_alliance_receive_chest_by_type(srv, conn, req):
    return _deny(srv, conn, req)


@features.handler("req_alliance_receive_chest_by_ids")
def h_alliance_receive_chest_by_ids(srv, conn, req):
    return _deny(srv, conn, req)


@features.handler("req_alliance_trap_get_personal_score_reward")
def h_alliance_trap_get_reward(srv, conn, req):
    return _deny(srv, conn, req)


@features.handler("req_alliance_trap_batch_get_personal_score_reward")
def h_alliance_trap_batch_get_reward(srv, conn, req):
    return _deny(srv, conn, req, {"rewarded_lst": []})
