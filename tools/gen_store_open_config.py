"""Generate tools/store_open_config.json from client v1.35.46 store configs.

Why: on a fresh natural account the client sends req_shop_info_array for every
non-fixed store id in store_conf (StoreCtrl.EnterGame).  For each returned info
StoreInfo.Init (game/module/logic/module/store/StoreInfo.lua) runs

    if GRead.StoreRead:GetStoreConf(storeId) then
        _fresgCostCfs = conf.reset_cost
    end

and StoreHelper.GetRefreshGoodsPrice reads #storeInfo._fresgCostCfs without a
nil guard.  StoreRead.GetStoreConf(storeId) only returns a row from
store_base_conf (store_type == storeId) whose LockCondition condition is
completed; for a locked store (e.g. 801 Vendor, condition [1,5] = Furnace 5, on
a Furnace 1 account; 701 VIP [1,5]; 601 Mysterious [1,15]) it returns nil, so
sending an info entry for that store made the client throw
"attempt to get length of field '_fresgCostCfs' (a nil value)" from
GetRedPointVendor (StoreHelper.lua) for every red-point tick.

This config lists, per store id, every store_base_conf LockCondition row
(descending order, like the client) so the server can omit locked stores from
req_shop_info_array (official server never inits a store whose conf is nil).
Special/module-gated stores keep their module gates (1101/2401/2601/3401).

Sources (client v1.35.46):
  * game_config_default_store_base_conf.lua (63 rows, store_type 101..3401)
  * game_config_default_store_conf.lua (is_fixed rows; SPECIAL_STORE_ID_DEFINE
    from StoreDefine.lua: 1601 DRESS_UP, 2801 LORD_SKIN, 3101 GARDEN_GIFT)
  * game_helper_LockConditionHelper.lua: type 1 Stove (Furnace lv >= value),
    2 VIP (vip_lv >= value), 5 BuildingUnlock (building bid lv >= value),
    10 OpenServerDay (server day >= value), 11 BattleFieldDay (BFD >= value),
    39 Timestamp (server_time >= value), 49 OpenServerWeekRange
    (start_week <= server week <= end_week).

Run:  python -X utf8 tools/gen_store_open_config.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

OUT = ROOT / "tools" / "store_open_config.json"


def _int_list(v) -> list[int]:
    out: list[int] = []
    if isinstance(v, (list, tuple)):
        for x in v:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                pass
    return out


def _parse_cond(flat: list[int]) -> list[dict]:
    """Split a flat LockCondition array into typed condition chunks."""
    out: list[dict] = []
    i = 0
    while i < len(flat):
        t = flat[i]
        if t in (1, 2, 10, 11, 39):
            if i + 1 >= len(flat):
                raise SystemExit("truncated condition type %d in %r" % (t, flat))
            out.append({"type": t, "value": flat[i + 1]})
            i += 2
        elif t == 5:
            if i + 2 >= len(flat):
                raise SystemExit("truncated building condition in %r" % (flat,))
            out.append({"type": 5, "bid": flat[i + 1], "lv": flat[i + 2]})
            i += 3
        elif t == 49:
            if i + 2 >= len(flat):
                raise SystemExit("truncated week range in %r" % (flat,))
            out.append({"type": 49, "start": flat[i + 1], "end": flat[i + 2]})
            i += 3
        else:
            raise SystemExit("unsupported LockCondition type %d in %r" % (t, flat))
    return out


def main() -> None:
    base = G.parse_lua_data("game_config_default_store_base_conf", apply_buildmeta=True)
    sc = G.parse_lua_data("game_config_default_store_conf", apply_buildmeta=False)
    rows = []
    for k, v in (base.get("slot2") or {}).items():
        if not isinstance(v, dict):
            continue
        cond = _int_list(v.get("condition"))
        rows.append({
            "key": int(k) if str(k).isdigit() else str(k),
            "store_type": int(v.get("store_type") or 0),
            "order": int(v.get("order") or 0),
            "condition": cond,
            "parsed": _parse_cond(cond),
            "reset_type": int(v.get("reset_type") if v.get("reset_type") is not None else -1),
            "reset_cost": _int_list(v.get("reset_cost")),
        })
    assert len(rows) == 63, len(rows)
    stores: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r["store_type"], -r["order"])):
        s = stores.setdefault(str(r["store_type"]), {"conditions": [], "rows": []})
        s["conditions"].append(r["condition"])
        s["rows"].append({
            "key": r["key"], "order": r["order"], "condition": r["condition"],
            "parsed": r["parsed"], "reset_type": r["reset_type"],
            "reset_cost_len": len(r["reset_cost"]),
        })
    fixed = []
    for sid, v in (sc.get("slot2") or {}).items():
        if isinstance(v, dict) and int(v.get("is_fixed") or 0) == 1:
            fixed.append(int(sid))
    fixed = sorted(set(fixed))
    assert fixed == [201, 1601, 2801, 3101], fixed
    out = {
        "meta": {
            "source": "client v1.35.46 store_base_conf (63 rows) + store_conf is_fixed + StoreDefine special stores",
            "generator": "tools/gen_store_open_config.py",
            "rule": "store is initialized by the client only when StoreRead.GetStoreConf(storeId) returns a "
                    "store_base_conf row (store_type == storeId) whose LockCondition condition is completed; "
                    "otherwise _fresgCostCfs stays nil and StoreHelper.GetRefreshGoodsPrice throws",
            "lock_condition_types": {
                "1": "Stove (Furnace level >= value)",
                "2": "VIP (vip_lv >= value)",
                "5": "BuildingUnlock [5, bid, lv]",
                "10": "OpenServerDay (server day >= value)",
                "11": "BattleFieldDay (battlefield day >= value; server day used as BFD)",
                "39": "Timestamp (server_time >= value)",
                "49": "OpenServerWeekRange [49, start_week, end_week]",
            },
        },
        "stores": stores,
        "fixed_store_ids": fixed,
        "special_store_ids": [1601, 2801, 3101],
        "module_gated_store_ids": [1101, 2401, 2601, 3401],
        "store_801_vendor_condition": stores["801"]["conditions"][0],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("wrote", OUT, OUT.stat().st_size, "stores", len(stores), "fixed", fixed,
          "801", out["store_801_vendor_condition"])


if __name__ == "__main__":
    main()
