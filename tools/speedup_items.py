"""Client speedup items (real durations) shared by builders/runtime configs.

Source: game_config_default_item_config slot2 rows with use_type 3..7 and
use_way containing 1 (use from backpack); duration in seconds is
result_condition[0] (60, 300, 3600, 10800, 28800, 86400). 30 items:
200101..200506 (5 item families x 6 tiers).
"""
from __future__ import annotations

import gen_pet_config as G


def extract() -> dict:
    rows = (G.parse_lua_data("game_config_default_item_config").get("slot2") or {})
    out = {}
    for k, r in rows.items():
        if not isinstance(r, dict):
            continue
        if int(r.get("use_type") or 0) not in (3, 4, 5, 6, 7):
            continue
        if 1 not in [int(x) for x in (r.get("use_way") or [])]:
            continue
        rc = r.get("result_condition") or []
        secs = int(rc[0]) if rc and isinstance(rc[0], (int, float)) and int(rc[0]) > 0 else 0
        if secs > 0:
            out[str(int(k))] = {"seconds": secs, "use_type": int(r.get("use_type"))}
    assert len(out) == 30 and out["200101"]["seconds"] == 60 and out["200506"]["seconds"] == 86400
    return out
