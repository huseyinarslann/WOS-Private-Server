"""Generate tools/spar_purify_config.json from the v1.35.46 client configs.

Crystal Refining Lab (building 336) "Spar Purify" system:
  * game_config_default_spar_purify_cnf     (9 daily purify tiers)
  * game_config_default_spar_super_purify_cnf (5 weekly brackets, max 100)
  * systemconfig.spar_purify:
        purify_condition       = [5, 336, 1]              (Crystal Refining Lab lv1)
        super_purify_condition = [5, 336, 1, 5, 301, 55, 32, 33]
                                 -> building 336 lv1 + Furnace lv55 + module 33
                                    (Crystal science module 33, BattleFieldDay 323)

ConfigMeta.BuildMeta(slot1, defaults) supplies the fields omitted by rows:
  condition = [32, 32]  (ModuleCompleted module 32 = Crystal_4_To_5, day 155)
  consume   = [102, 50000, 103, 50000, 104, 50000, 105, 50000]
  Rewards   = [100081, 1, 4000, 100081, 2, 3000, 100081, 3, 1500,
               100081, 4, 1000, 100081, 5, 500]   (item, amount, weight)

What is produced (tools/spar_purify_config.json):
  * purify rows: tier 1..9 -> consume {102..105}, condition [type, value],
    rewards [[item, amount, weight], ...]
  * super rows: number (20/40/60/80/100) -> consume {100081: n},
    rewards [[100082, amount, weight], ...]
  * conditions parsed into structured entries (building / module / day)
  * rules: daily max tiers 9, weekly super max 100, first super purify of the
    day 50 % cost discount (PurifyCtrl.GetSuperPurifyConsume / IsFirstTime)

Run:  python -X utf8 tools/gen_spar_purify_config.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_pet_config as G  # noqa: E402

TMP = G.TMP_LUA

CONFIGS = (
    "game_config_default_spar_purify_cnf",
    "game_config_default_spar_super_purify_cnf",
    "game_config_default_systemconfig",
)


def _ensure_lua(name: str) -> None:
    dst = TMP / (name + ".lua")
    if dst.exists():
        return
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = ROOT / "research" / "luachunks" / (name + ".ljbc")
    TMP.mkdir(parents=True, exist_ok=True)
    process_file(str(src), str(dst))


def pairs(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 1, 2):
            try:
                out.append([int(v[i]), int(v[i + 1])])
            except (TypeError, ValueError):
                pass
    return out


def triples(v) -> list[list[int]]:
    out = []
    if isinstance(v, list):
        for i in range(0, len(v) - 2, 3):
            try:
                out.append([int(v[i]), int(v[i + 1]), int(v[i + 2])])
            except (TypeError, ValueError):
                pass
    return out


def _buildmeta_defaults(name: str, target: str) -> dict:
    text = (TMP / (name + ".lua")).read_text("utf-8", errors="replace")
    m = re.search(r"ConfigMeta\.BuildMeta\(%s,\s*" % re.escape(target), text)
    if not m:
        return {}
    bpos = text.find("{", m.end())
    bend = G._balanced(text, bpos)
    return G._parse_table_value(text[bpos + 1:bend], {})


def _systemconfig_table(key: str) -> dict:
    text = (TMP / "game_config_default_systemconfig.lua").read_text("utf-8", errors="replace")
    m = re.search(r"(?m)^\t%s = \{" % re.escape(key), text)
    if not m:
        raise KeyError(key)
    ob = text.find("{", m.start())
    end = G._balanced(text, ob)
    return G._parse_table_value(text[ob + 1:end], {})


def parse_conditions(flat: list) -> list[list]:
    """Flat LockConditionHelper list -> structured conditions.
      type 5  (BuildingUnlock) -> [5, bid, lv]   (triple)
      type 11 (BattleFieldDay) -> [11, day]      (pair)
      type 32 (ModuleCompleted) -> [32, module]  (pair)
    Anything else raises (never silently ignored)."""
    out = []
    arr = [int(x) for x in (flat or [])]
    i = 0
    while i < len(arr):
        t = arr[i]
        if t == 5 and i + 2 < len(arr):
            out.append([5, arr[i + 1], arr[i + 2]])
            i += 3
        elif t in (11, 32) and i + 1 < len(arr):
            out.append([t, arr[i + 1]])
            i += 2
        else:
            raise SystemExit("unknown condition type %r at %d in %r" % (t, i, arr))
    return out


def main():
    for n in CONFIGS:
        _ensure_lua(n)
    defaults = _buildmeta_defaults("game_config_default_spar_purify_cnf", "slot1")
    raw_purify = G.parse_lua_data("game_config_default_spar_purify_cnf")["slot1"]
    if not isinstance(raw_purify, list) or len(raw_purify) != 9:
        raise SystemExit("unexpected purify rows: %r" % (len(raw_purify) if raw_purify else raw_purify,))
    purify = []
    for idx, row in enumerate(raw_purify, 1):
        number = int(row.get("number") or idx)
        consume_raw = row.get("consume") or defaults.get("consume")
        cond_raw = row.get("condition") or defaults.get("condition")
        rewards_raw = row.get("Rewards") or defaults.get("Rewards")
        consume = {str(a): int(b) for a, b in pairs(consume_raw)}
        rewards = triples(rewards_raw)
        cond = parse_conditions(cond_raw)
        if len(cond) != 1:
            raise SystemExit("row %d condition not a single entry: %r" % (number, cond))
        if not consume or not rewards:
            raise SystemExit("row %d missing consume/rewards" % number)
        purify.append({
            "tier": number,
            "consume": consume,
            "condition": cond[0],
            "rewards": rewards,
        })
    raw_super = G.parse_lua_data("game_config_default_spar_super_purify_cnf")["slot0"]
    if not isinstance(raw_super, list) or len(raw_super) != 5:
        raise SystemExit("unexpected super purify rows")
    sup = []
    for row in raw_super:
        consume = {str(a): int(b) for a, b in pairs(row.get("consume"))}
        rewards = triples(row.get("Rewards"))
        if not consume or not rewards:
            raise SystemExit("super row %r missing consume/rewards" % row.get("number"))
        sup.append({"number": int(row["number"]), "consume": consume, "rewards": rewards})
    sys_p = _systemconfig_table("spar_purify")
    p_cond = parse_conditions(sys_p.get("purify_condition"))
    s_cond = parse_conditions(sys_p.get("super_purify_condition"))
    if p_cond != [[5, 336, 1]]:
        raise SystemExit("unexpected purify_condition %r" % (p_cond,))
    if s_cond != [[5, 336, 1], [5, 301, 55], [32, 33]]:
        raise SystemExit("unexpected super_purify_condition %r" % (s_cond,))
    wsum = 0
    for r in purify:
        for it, amt, w in r["rewards"]:
            if it != 100081 or w <= 0 or amt <= 0:
                raise SystemExit("unexpected purify reward %r" % ([it, amt, w],))
            wsum += w
        if sum(w for _, _, w in r["rewards"]) != 10000:
            raise SystemExit("purify reward weights do not sum to 10000: %r" % (r["rewards"],))
    for r in sup:
        for it, amt, w in r["rewards"]:
            if it != 100082 or w <= 0 or amt <= 0:
                raise SystemExit("unexpected super reward %r" % ([it, amt, w],))
        if sum(w for _, _, w in r["rewards"]) != 10000:
            raise SystemExit("super reward weights do not sum to 10000: %r" % (r["rewards"],))
    out = {
        "meta": {
            "source": "Whiteout Survival 1.35.46 client Lua configs",
            "generator": "tools/gen_spar_purify_config.py",
            "building": 336,
            "defaults": {
                "condition": [int(x) for x in defaults.get("condition", [])],
                "consume": [int(x) for x in defaults.get("consume", [])],
                "rewards": triples(defaults.get("Rewards")),
            },
        },
        "conditions": {"purify": p_cond, "super_purify": s_cond},
        "purify": purify,
        "super": sup,
        "rules": {
            "purify_max_per_day": len(purify),
            "super_max_per_week": int(max(r["number"] for r in sup)),
            "super_first_day_discount_pct": 50,
            "super_currency_item": 100081,
            "super_reward_item": 100082,
        },
    }
    dst = ROOT / "tools" / "spar_purify_config.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote %s" % dst)
    print("  purify tiers:", len(purify), "conditions:", [r["condition"] for r in purify])
    print("  super brackets:", [(r["number"], r["consume"]) for r in sup])
    print("  gates: purify=%r super=%r" % (p_cond, s_cond))


if __name__ == "__main__":
    main()
