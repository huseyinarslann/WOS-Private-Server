"""Generate tools/furnace20_pack.json: starting resources for a new account
to reach Furnace level 20 through the real build costs.

Server policy requested by the owner (01.01.2027): a newly opened natural
account starts with enough resources (food 102, wood 103, coal 104, iron 105)
to pay the real `build_levels.json` costs of Furnace 1 -> 20 AND every
prerequisite building level required along that path.  Nothing is free or
faked: the buildings still have to be queued/upgraded through the normal
`req_upgrade_building` flow with real costs, times and preconditions; the pack
only adds resources on top of `systemconfig.init_item`.

Computation:
  * start levels = the natural seed's starter buildings (301/308/309/332 at
    lv1; every other building absent = lv0);
  * ensure(301, 20): for each next level, first recursively ensure the
    level's `pre` = [bid, lv] (e.g. Furnace 20 needs building 325 lv19), then
    add that level's `cost` from tools/build_levels.json (real client config).
  * the pack total is the sum of all costs in that plan, per resource id.

Run:  python -X utf8 tools/gen_furnace20_pack.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_LEVELS = ROOT / "tools" / "build_levels.json"
OUT = ROOT / "tools" / "furnace20_pack.json"
TARGET_FURNACE_LV = 20
STARTER_LEVELS = {301: 1, 308: 1, 309: 1, 332: 1}


def main() -> None:
    data = json.loads(BUILD_LEVELS.read_text("utf-8"))
    buildings = data["buildings"]

    def row(bid: int, lv: int):
        b = buildings.get(str(bid)) or {}
        return (b.get("levels") or {}).get(str(lv))

    cur: dict[int, int] = defaultdict(int)
    for bid, lv in STARTER_LEVELS.items():
        cur[bid] = lv
    total: dict[int, int] = defaultdict(int)
    direct_furnace: dict[int, int] = defaultdict(int)
    plan: list[dict] = []

    def ensure(bid: int, target: int, depth: int = 0) -> None:
        if depth > 24:
            raise SystemExit("prerequisite recursion too deep at building %d" % bid)
        while cur[bid] < target:
            nxt = cur[bid] + 1
            r = row(bid, nxt)
            if r is None:
                raise SystemExit("missing build_levels row for building %d level %d" % (bid, nxt))
            pre = r.get("pre")
            pre_row = None
            if pre:
                pbid, plv = int(pre[0]), int(pre[1])
                pre_row = [pbid, plv]
                ensure(pbid, plv, depth + 1)
                if cur[pbid] < plv:
                    raise SystemExit("precondition not satisfied: %s" % (pre_row,))
            cost = {int(k): int(v) for k, v in (r.get("cost") or {}).items()}
            for k, v in cost.items():
                total[k] += v
                if bid == 301:
                    direct_furnace[k] += v
            cur[bid] = nxt
            plan.append({
                "bid": bid,
                "lv": nxt,
                "from": nxt - 1,
                "cost": {str(k): v for k, v in sorted(cost.items())},
                "time": int(r.get("time") or 0),
                "pre": pre_row,
            })

    ensure(301, TARGET_FURNACE_LV)
    assert cur[301] == TARGET_FURNACE_LV
    assert all(k in (102, 103, 104, 105) for k in total), sorted(total)
    assert len(plan) == 71, len(plan)
    plan_bids = Counter(p["bid"] for p in plan)
    assert dict(plan_bids) == {301: 19, 302: 1, 303: 3, 304: 5, 305: 6,
                               308: 1, 318: 1, 321: 7, 323: 9, 325: 19}, dict(plan_bids)
    # Every precondition in the final plan must be met by the plan's own
    # level sequence (validated in plan order; ensure() already enforced it).
    sim = defaultdict(int)
    for bid, lv in STARTER_LEVELS.items():
        sim[bid] = lv
    for p in plan:
        assert sim[p["bid"]] == p["from"], p
        if p["pre"]:
            assert sim[p["pre"][0]] >= p["pre"][1], p
        sim[p["bid"]] = p["lv"]
    assert sim[301] == TARGET_FURNACE_LV

    resource_names = {"102": "food", "103": "wood", "104": "coal", "105": "iron"}
    out = {
        "meta": {
            "source": "tools/build_levels.json (client v1.35.46 build config) recursive prerequisite closure",
            "generator": "tools/gen_furnace20_pack.py",
            "policy": "new natural accounts start with enough resources to pay the real costs of Furnace 1->20 "
                      "and every prerequisite building upgrade; resources are still spent by the normal "
                      "req_upgrade_building flow (real cost/time/preCond), nothing is auto-built",
            "target_furnace_lv": TARGET_FURNACE_LV,
            "starter_levels": {str(k): v for k, v in sorted(STARTER_LEVELS.items())},
            "resource_names": resource_names,
            "total_upgrades": len(plan),
            "total_time_sec": sum(p["time"] for p in plan),
            "upgrades_per_building": {str(k): v for k, v in sorted(plan_bids.items())},
        },
        "final_levels": {str(k): v for k, v in sorted(cur.items()) if v > 0},
        "total_cost": {str(k): v for k, v in sorted(total.items())},
        "furnace_direct_cost": {str(k): v for k, v in sorted(direct_furnace.items())},
        "plan": plan,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "upgrades", len(plan),
          "total", out["total_cost"], "furnace_direct", out["furnace_direct_cost"])


if __name__ == "__main__":
    main()
