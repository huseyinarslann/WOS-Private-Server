"""Patch tools/shop_catalog.json with client store_item_sp_conf fields.

The base catalog (store_base_conf + store_item_sp_conf) stored conf_id, item_id,
price, currency, limit and table_id but dropped the per-purchase item count
(`count`, e.g. spar shop 1101: 10x 100081 -> 13x 100083) and the goods
availability conditions (`refresh_condition`).

Added fields:
  * count (default 1) on every catalog good matching a store_item_sp_conf row
  * refresh_condition (raw client flat list) ONLY for the crystal/spar store
    1101 goods (features_live evaluates it for natural accounts):
      110110101 []                -> always        (10x 100081 -> 13x 100083)
      110110102 [11, 9999]        -> day >= 9999   (unavailable)
      110110201 []                -> always        (5000 steel -> 1x 100083)
      110110202 [11, 9999]        -> unavailable
      110110301 [11, 9999]        -> unavailable
      110110401 [24, 1, 700]      -> server day 1..700
      110110402 [24, 701, 999999] -> server day >= 701

Run:  python -X utf8 tools/gen_shop_sp_fields.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

SPAR_STORE = "1101"


def _ensure_lua(name: str) -> None:
    dst = G.TMP_LUA / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    G.TMP_LUA.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))


def main():
    _ensure_lua("game_config_default_store_item_sp_conf")
    cfg = G.parse_lua_data("game_config_default_store_item_sp_conf").get("slot2") or {}
    items = {str(int(k)): v for k, v in cfg.items() if isinstance(v, dict)}
    p = ROOT / "tools" / "shop_catalog.json"
    cat = json.loads(p.read_text("utf-8"))
    n_count = 0
    n_cond = 0
    missing = 0
    for group in ("stores", "fixed"):
        for sid, goods in (cat.get(group) or {}).items():
            for g in goods:
                e = items.get(str(g.get("conf_id")))
                if e is None:
                    missing += 1
                    continue
                g["count"] = int(e.get("count") or 1)
                n_count += 1
                if str(sid) == SPAR_STORE:
                    rc = [int(x) for x in (e.get("refresh_condition") or [])]
                    g["refresh_condition"] = rc
                    n_cond += 1
    p.write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("patched %s: %d goods updated with count, %d spar goods with refresh_condition, %d without sp_conf row"
          % (p, n_count, n_cond, missing))
    for g in (cat.get("stores") or {}).get(SPAR_STORE, []):
        print("  %s -> item %s x%d  price %s %s  limit %s  cond %s"
              % (g["conf_id"], g["item_id"], g["count"], g["price"], g["currency"],
                 g.get("limit"), g.get("refresh_condition")))


if __name__ == "__main__":
    main()
