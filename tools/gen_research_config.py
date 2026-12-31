"""Generate research_config.json from the client technology config chunk.

Source: research/luachunks/game_config_default_technology_detail_config.ljbc
        (decompiled with the bundled ljd in tools/python) + technology_config
        for names/limit levels.

Output: tools/research_config.json
  { "tech": { "1001": {"name": "technology_name1001||I", "type": 1, "limit_lv": N} },
    "levels": { "10011": {"tid": 1001, "level": 1, "cost_time": 2,
                          "cost": {"102": 2700, ...}, "preconditions": [[5,329,1], ...],
                          "value": ..., "add_combat": ...} } }

Precondition triples (type, id, level) observed in the client config:
  type 5  -> building id (e.g. 329 = Research Center) must be >= level
  type 14 -> technology id must be researched to >= level
Anything else is kept in the JSON and treated as unmet by the server until its
meaning is verified (never silently ignored).

Run:  python tools/gen_research_config.py
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNKS = ROOT / "research" / "luachunks"


def _decompile(name: str, out_dir: Path) -> str:
    from ljd.tools import process_file, set_luajit_version
    set_luajit_version(21)
    src = CHUNKS / (name + ".ljbc")
    dst = out_dir / (name + ".lua")
    process_file(str(src), str(dst))
    return dst.read_text("utf-8", errors="replace")


def _lua_table_to_literal(text: str) -> str:
    """Convert the simple data-only Lua literal into JSON-ish text.

    The decompiled config contains only tables, numbers, strings, booleans and
    ``slot1.dupN`` references (resolved by the caller).
    """
    return text


def _parse_slot_assignments(lua: str) -> dict[str, dict]:
    """Evaluate ``slotN = { ... }`` data tables into Python objects."""
    vals: dict[str, dict] = {}

    def ref_value(token: str):
        token = token.strip()
        if token.startswith("slot") and ".dup" in token:
            slot, name = token.split(".", 1)
            return vals[slot][name]
        if token in ("true", "false"):
            return token == "true"
        if token.startswith('"') and token.endswith('"'):
            return token[1:-1]
        try:
            return int(token)
        except ValueError:
            return float(token)

    # find each top-level assignment "slotN = {"
    for m in re.finditer(r"(?m)^(slot\d+) = \{\n", lua):
        slot = m.group(1)
        i = m.end() - 2  # position of the opening '{'
        depth = 0
        j = i
        while j < len(lua):
            ch = lua[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        body = lua[i + 1:j]
        vals[slot] = _parse_entries(body, ref_value, vals)
    return vals


def _parse_entries(body: str, ref_value, vals) -> dict:
    out: dict = {}
    i = 0
    n = len(body)
    # tokenizer that respects nested braces
    while i < n:
        # skip whitespace/commas
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        # key
        if body[i] == "[":
            k_end = body.index("]", i)
            key = int(body[i + 1:k_end].strip())
            i = k_end + 1
            while i < n and body[i] in " \t":
                i += 1
            assert body[i] == "=", body[i:i + 30]
            i += 1
        else:
            m = re.match(r"([A-Za-z_]\w*)\s*=", body[i:])
            if not m:
                raise ValueError("cannot parse key at: " + body[i:i + 40])
            key = m.group(1)
            i += m.end()
        while i < n and body[i] in " \t":
            i += 1
        if body[i] == "{":
            depth = 0
            j = i
            while j < n:
                if body[j] == "{":
                    depth += 1
                elif body[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            inner = body[i + 1:j]
            i = j + 1
            # decide array vs map
            if re.match(r"\s*(\[[^\]]+\]|[A-Za-z_]\w*)\s*=", inner):
                out[key] = _parse_entries(inner, ref_value, vals)
            else:
                items = _split_top(inner)
                out[key] = [_parse_scalar(t, ref_value) for t in items if t.strip() != ""]
        else:
            # scalar up to comma/newline at depth 0
            j = i
            while j < n and body[j] not in ",\n":
                j += 1
            out[key] = _parse_scalar(body[i:j], ref_value)
            i = j + 1
    return out


def _split_top(s: str) -> list[str]:
    parts, buf, depth = [], [], 0
    for ch in s:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _parse_scalar(tok: str, ref_value):
    tok = tok.strip()
    if not tok:
        return None
    if tok in ("true", "false"):
        return tok == "true"
    if tok.startswith('"'):
        return tok.strip('"')
    if tok.startswith("slot") and "." in tok:
        return ref_value(tok)
    try:
        return int(tok)
    except ValueError:
        try:
            return float(tok)
        except ValueError:
            return tok


def main():
    with tempfile.TemporaryDirectory() as td:
        tdir = Path(td)
        detail_lua = _decompile("game_config_default_technology_detail_config", tdir)
        tech_lua = _decompile("game_config_default_technology_config", tdir)
    vals = _parse_slot_assignments(detail_lua)
    tech_vals = _parse_slot_assignments(tech_lua)
    levels_raw = vals.get("slot2") or {}
    # technology_config stores its rows in slot1 (legacy slot2 fallback kept)
    tech_raw = tech_vals.get("slot2") or tech_vals.get("slot1") or {}
    levels = {}
    pre_types = {}
    for k, v in levels_raw.items():
        if not isinstance(v, dict):
            continue
        prec = v.get("precondition")
        pre_list = []
        if isinstance(prec, list):
            for i in range(0, len(prec) - 2, 3):
                t, ident, lv = int(prec[i]), int(prec[i + 1]), int(prec[i + 2])
                pre_list.append([t, ident, lv])
                pre_types[t] = pre_types.get(t, 0) + 1
        cost_items = v.get("cost_item")
        cost = {}
        unknown_cost = []
        if isinstance(cost_items, list):
            for i in range(0, len(cost_items) - 1, 2):
                iid, amt = int(cost_items[i]), int(cost_items[i + 1])
                cost[str(iid)] = cost.get(str(iid), 0) + amt
        elif isinstance(cost_items, dict):
            for iid, amt in cost_items.items():
                cost[str(iid)] = int(amt)
        if cost_items is not None and not isinstance(cost_items, (list, dict)):
            unknown_cost.append(cost_items)
        tid = int(v.get("technology_id") or (str(k)[:-1]))
        lv = int(v.get("technology_level") or (str(k)[-1]))
        levels[str(k)] = {
            "tid": tid, "level": lv,
            "cost_time": int(v.get("cost_time") or 0),
            "cost": cost,
            "preconditions": pre_list,
            "value": v.get("value", 0),
            "add_combat": v.get("add_combat", 0),
            "unknown_cost": unknown_cost,
        }
    tech = {}
    for k, v in tech_raw.items():
        if isinstance(v, dict):
            tech[str(k)] = {
                "name": v.get("name", ""),
                "type": v.get("technology_type", 0),
                "limit_lv": v.get("limit_lv"),
                "add_type_vaule": int(v.get("add_type_vaule") or 0),
            }
    # game_helper_AttributeHelper:
    #   [10506] = { troop_limit_increase = { value = 10506 } }
    # technology_config.add_type_vaule == 10506 contributes the researched
    # level's technology_detail_config.value as flat troop_limit_increase.
    troop_tech_ids = sorted(int(k) for k, v in tech.items()
                            if int(v.get("add_type_vaule") or 0) == 10506)
    out = {
        "meta": {
            "source": "client game_config_default_technology_detail_config.ljbc / technology_config.ljbc (v1.35.46), decompiled with ljd",
            "tid_lev_rule": "tid_lev = tid * 10 + level (last decimal digit = level)",
            "precondition_types": {str(k): v for k, v in sorted(pre_types.items())},
            "known_precondition_types": {"5": "building id >= level", "14": "technology id >= level"},
            "troop_limit_buff_type": 10506,
            "troop_limit_buff_source": "game_helper_AttributeHelper buff map [10506] = {troop_limit_increase = {value = 10506}}; GetTroopLimit base default_troop_limit 500 + troop_limit_increase.value (boost/reduce not in research)",
            "troop_limit_tech_ids": troop_tech_ids,
            "troop_limit_rule": "research troop_limit_increase = sum(value of the current researched level for techs with add_type_vaule 10506); base = systemconfig.world_march.default_troop_limit (500)",
        },
        "tech": tech,
        "levels": levels,
    }
    (ROOT / "tools" / "research_config.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("research_config.json:", len(levels), "levels,", len(tech), "techs; precondition types:",
          {k: v for k, v in sorted(pre_types.items())},
          "troop_limit_techs:", troop_tech_ids)
    bad = [k for k, v in levels.items() if v["unknown_cost"]]
    print("unknown cost entries:", len(bad), bad[:5])
    # sample
    for k in list(levels)[:3]:
        print(" ", k, levels[k])


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "tools" / "python"))
    main()
