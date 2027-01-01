"""Real battle stat builder + client-wire battle_data helpers.

Bridges persisted game state/configs to the original client battle engine
(tools/battle_engine.py).  Every number comes from real client config tables
and the account's persisted state; anything inferred beyond the client formula
is marked ``estimated`` in the returned metadata / config docs.

Stat pipeline (client HeroData / HeroEquipData / HeroExclusiveEquipData):
  1. hero level (max(lev, training_lev), 1..80) + star (0..30):
       hero atk/def/hp = uplv ratios * hero_level stander + star ratios * hero_star stander
       soldier atk/def/hp = uplv_soldier ratios * pve_troop_* + star_soldier ratios * pve_troop_*
  2. worn hero gear (equipment.hero_gear entries with hid == hero id):
       levelAtk = floor(atk_ratio / 10000 * strength[slv].atk_<army>)
       (= HeroEquipData.CalEquipLevelAttrValue, CommonDefine.Divisor = 10000)
       talent (rlv/rstage) multiplies hero attrs by attr_percentage / 100 and
       soldier attrs by attr_percentage / 100 (DivisorPercent = 100).
  3. exclusive gear (hero.elv > 0): HeroExclusiveEquipData formula using
       exclusive[hid] ratios * exclusive_strength[elv].stats, plus exclusive
       pve skill at exclusive_strength[elv].pve_skill_level.
  4. skills: battle skill id = skill_id * 100 + lv (state hero.skills; lv 1..5).
  5. troop tech buffs: research.researched + alliance_science.active_bonuses
       (infantry/cavalry/archer + global atk/def/hp; value / 10000 = fraction).
       Applied to soldier stats only (AttributeHelper troop buffs).
  6. battle report soldier skills (Bölüm 84): soldier star comes from barrack
       building level 321/322/323 (CityRead.Build2PyrocrystalStep: lv<=30 -> 0,
       floor((lv-30)/5)); speciality/senior/fire-crystal ids come from
       soldiers_starlv + skill_config_mapping; report statistics adds active
       markers (count=1,value=0) because the client only renders soldier skills
       present there; member.ext_soldier_skills carries the real refine skill
       from refine_science.researched + refine_speciality (real ids).
  7. casualty conversion skills: Supremacy War skills 101/201/401 config
       show_position_increase/decrease + buff basis points drive signed
       battle_soldier_skill_change_info entries (type 1=dead, 2=wound,
       3=minor_wound; negative=decrease, positive=increase) at side scope
       (battle_side) or detail scope (formation.detail) without duplicating
       the same change across both scopes.

battle_troops_info wire format is nested (position_info -> unin_troops) as the
client protobuf schema requires; the game's C sprotocore flattens it on decode
into me[pid] = {hero=..., soldier=...}, and the battle logic consumes that flat
form.  battle_engine.py therefore takes the flat form (wire_to_flat).
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import battle_engine as BE

ROOT = Path(__file__).resolve().parent
DEFAULT_LIMIT_MS = 120000
ARMY_NAME = {1: "shields", 2: "bikers", 3: "snipers"}
ARMY_ATTR = {1: "infantry", 2: "cavalry", 3: "archer"}
SOLDIER_SKILL = {1: 100001, 2: 200001, 3: 300001}
MAX_HERO_LEVEL = 80
MAX_STAR_LV = 30
# hero_level ConfigMeta.BuildMeta default (rows 70..80 omit pve_troop_num)
DEFAULT_PVE_TROOP_NUM = 10

_CFG = {}


def _load(name: str) -> dict:
    if name not in _CFG:
        p = ROOT / name
        try:
            _CFG[name] = json.loads(p.read_text("utf-8")) if p.exists() else {}
        except Exception as e:  # noqa: BLE001
            print("[battle_stats] config %s load failed: %r" % (name, e), flush=True)
            _CFG[name] = {}
    return _CFG[name]


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return default


def hero_level_row(level: int) -> dict:
    rows = BE.get_config().hero_levels
    lv = max(1, min(MAX_HERO_LEVEL, _int(level, 1) or 1))
    if 1 <= lv <= len(rows):
        return rows[lv - 1]
    return rows[0] if rows else {}


def hero_star_row(star_lv: int) -> dict:
    rows = BE.get_config().hero_stars
    s = max(0, min(MAX_STAR_LV, _int(star_lv, 0)))
    if 0 <= s < len(rows):
        return rows[s]
    return rows[0] if rows else {}


def _army_of_hero(hcfg: dict) -> tuple[int, str]:
    lt = _int(hcfg.get("leader_type"), 1) or 1
    return lt, ARMY_NAME.get(lt, "shields")


def _army_of_soldier(sid: int) -> tuple[int, str]:
    t = (abs(_int(sid)) // 10000) or 1
    if t not in ARMY_NAME:
        t = 1
    return t, ARMY_NAME[t]


# ---------------------------------------------------------------------------
# soldier star / refine skill + casualty skill config model (Bölüm 84)
# ---------------------------------------------------------------------------
ARMY_BARRACK = {1: 321, 2: 322, 3: 323}
BUILDING_FIRE_CRYSTAL_LV = 30
BUILDING_FIRE_CRYSTAL_STEP = 5
# Client MailBattlePropertyItem skillType mapping (proto
# battle_soldier_skill_change_info.type):
#   1 = dead_count, 2 = wound_count, 3 = minor_wound_count.
SKILL_CHANGE_STAT = {1: "dead_count", 2: "wound_count", 3: "minor_wound_count"}
CITY_BATTLE_TYPES = (7, 301)          # BattleType.City, kvk_City
CAPITAL_SPIRE_BATTLE_TYPES = (801, 802)  # Supremacy_War_Guard, Supremacy_War_Palace
SOLDIER_SKILL_ACTIVE_COUNT = 1        # client renders passive soldier skills when count > 0


def _soldier_cfg() -> dict:
    return _load("soldier_skill_config.json")


def real_skill_id(skill_id: int) -> int:
    """SkillInfoRead.GetRealSkillId (skill_config_mapping)."""
    sid = _int(skill_id)
    mapping = _soldier_cfg().get("skill_config_mapping") or {}
    v = mapping.get(str(sid))
    return _int(v, sid) if v is not None else sid


def skill_mail_default_value(skill_id: int) -> int:
    """SkillInfoRead.GetSkillMailDefaultValue (skill_statistics.null_value)."""
    row = (_soldier_cfg().get("skill_statistics") or {}).get(str(_int(skill_id)))
    if isinstance(row, dict):
        return _int(row.get("null_value"), 1)
    return 1


def barrack_id_for_level(soldier_type: int) -> int:
    return ARMY_BARRACK.get(_int(soldier_type), 321)


def building_level(data: dict, bid: int) -> int:
    if not isinstance(data, dict):
        return 0
    b = (data.get("buildings") or {}).get(str(_int(bid)))
    if isinstance(b, dict):
        return max(0, _int(b.get("lv")))
    if isinstance(b, (list, tuple)) and b:
        return max(0, _int(b[0]))
    return 0


def barrack_star_for_level(bid: int, lv: int) -> int:
    """CityRead.Build2PyrocrystalStep(bid,lv): special_fire_crystal_level
    config override when present, else 0 for lv<=30 and floor((lv-30)/5)."""
    lv = _int(lv, 0)
    if lv <= 0:
        lv = 1
    bc = ((_soldier_cfg().get("build_fire_crystal") or {}).get(str(_int(bid))) or {})
    sp = _int((bc.get("special_fire_crystal_level") or {}).get(str(lv)))
    if sp > 0:
        return sp
    if lv <= BUILDING_FIRE_CRYSTAL_LV:
        return 0
    return (lv - BUILDING_FIRE_CRYSTAL_LV) // BUILDING_FIRE_CRYSTAL_STEP


def soldier_army_type(soldier_id: int) -> int:
    row = (_soldier_cfg().get("soldiers") or {}).get(str(_int(soldier_id)))
    if isinstance(row, dict):
        t = _int(row.get("soldier_type"))
        if t in (1, 2, 3):
            return t
    t = abs(_int(soldier_id)) // 10000
    return t if t in (1, 2, 3) else 1


def soldier_barrack_id(soldier_id: int) -> int:
    row = (_soldier_cfg().get("soldiers") or {}).get(str(_int(soldier_id)))
    if isinstance(row, dict) and _int(row.get("barrack_id")) > 0:
        return _int(row.get("barrack_id"))
    return barrack_id_for_level(soldier_army_type(soldier_id))


def star_for_soldier(data: dict, soldier_id: int) -> int:
    """BarrackCtrl.UpdateStarLv: barrack building level -> FC star 0..10."""
    return barrack_star_for_level(soldier_barrack_id(soldier_id),
                                  building_level(data, soldier_barrack_id(soldier_id)))


def soldier_star_row(soldier_id: int, star: int) -> dict:
    rows = (_soldier_cfg().get("soldier_star") or {}).get(str(_int(soldier_id))) or {}
    s = max(0, min(10, _int(star)))
    row = rows.get(str(s))
    if isinstance(row, dict):
        return row
    row = rows.get("0")
    return row if isinstance(row, dict) else {}


def soldier_speciality_skills(soldier_id: int, star: int) -> list[tuple[int, int]]:
    """(skill_id, lv) pairs from SoldierRead.Speciality / SeniorSpeciality /
    FireCrystalSpeciality(soldier_id, star) in config order."""
    row = soldier_star_row(soldier_id, star)
    out: list[tuple[int, int]] = []
    seen: dict[int, int] = {}
    for field in ("speciality", "senior_speciality", "fire_crystal_speciality_c"):
        arr = row.get(field) or []
        if not isinstance(arr, (list, tuple)):
            continue
        for i in range(0, len(arr) - 1, 2):
            sid = _int(arr[i]); lv = _int(arr[i + 1], 1) or 1
            if sid <= 0:
                continue
            if sid in seen:
                if lv > seen[sid]:
                    seen[sid] = lv
                    out = [(s, lv if s == sid else v) for s, v in out]
                continue
            seen[sid] = lv
            out.append((sid, lv))
    return out


def refine_researched_lv(data: dict, tid: int) -> int:
    if not isinstance(data, dict):
        return 0
    s = data.get("refine_science")
    if not isinstance(s, dict):
        return 0
    return max(0, _int((s.get("researched") or {}).get(str(_int(tid)))))


def refine_skill_for(data: dict, soldier_id: int, star: int | None = None) -> dict | None:
    """SoldierData.RefineSkillId / RefineSkillLv using persisted refine_science."""
    sid = _int(soldier_id)
    st = star_for_soldier(data, sid) if star is None else _int(star)
    row = soldier_star_row(sid, st)
    ref = row.get("refine_speciality") or []
    if not isinstance(ref, (list, tuple)) or len(ref) < 2:
        return None
    tid = _int(ref[0]); raw_skill = _int(ref[1])
    if tid <= 0 or raw_skill <= 0:
        return None
    lv = refine_researched_lv(data, tid)
    if lv <= 0:
        return None
    rcfg = _load("refine_science_config.json").get("refine") or {}
    tcfg = (rcfg.get("tech") or {}).get(str(tid)) or {}
    limit = _int(tcfg.get("limit_lv"))
    if limit > 0:
        lv = min(lv, limit)
    lcfg = (rcfg.get("levels") or {}).get(str(tid * 100 + lv))
    if not isinstance(lcfg, dict):
        return None
    vals = lcfg.get("value") or []
    skill_lv = _int(vals[0]) if isinstance(vals, (list, tuple)) and vals else 0
    if skill_lv <= 0:
        return None
    return {"id": real_skill_id(raw_skill), "lv": skill_lv, "raw_skill_id": raw_skill,
            "tech_id": tid, "tech_lv": lv}


def default_soldier_id(soldier_type: int) -> int:
    """Lowest-tier real soldier of an army type (10100 / 20100 / 30100)."""
    st = _int(soldier_type)
    best = None
    for sid_s, row in (_soldier_cfg().get("soldiers") or {}).items():
        if not isinstance(row, dict) or _int(row.get("soldier_type")) != st:
            continue
        key = (_int(row.get("lv"), 99), _int(sid_s))
        if best is None or key < best[0]:
            best = (key, _int(sid_s))
    return best[1] if best else (10000 * st + 100)


def player_soldier_meta(data: dict, soldier_ids: dict | None = None) -> dict:
    """Player's army_type -> {id, star} with star derived from persisted
    barrack building levels (321/322/323)."""
    out = {}
    for st in (1, 2, 3):
        ent = (soldier_ids or {}).get(str(st)) or {}
        sid = _int(ent.get("id")) or default_soldier_id(st)
        out[str(st)] = {"id": sid, "star": star_for_soldier(data, sid)}
    return out


def ext_soldier_skills_from_state(data: dict, soldier_ids: dict | None = None) -> list[dict]:
    """formation.ext_soldier_skills: real refine skill per army type.

    Wire structure is repeated slg_ext_soldier_skills_wrap (soldier_type,list);
    sproto decodes *slg_ext_soldier_skills_wrap() (auto-map) keyed by
    soldier_type.  Skills use GetRealSkillId(raw) and are emitted only when
    refine_science has researched the soldier's refine technology.
    """
    out: list[dict] = []
    for st in (1, 2, 3):
        ent = (soldier_ids or {}).get(str(st)) or {}
        sid = _int(ent.get("id")) or default_soldier_id(st)
        if sid <= 0:
            continue
        star = _int(ent.get("star")) if ent.get("star") is not None else star_for_soldier(data, sid)
        ref = refine_skill_for(data, sid, star)
        if not ref:
            continue
        out.append({"soldier_type": st, "list": [{"k": _int(ref["id"]), "v": _int(ref["lv"])}]})
    return out


def _combat_bonuses(data: dict) -> dict:
    """Active troop combat bonuses attr name -> value (value/10000 = fraction)."""
    out: dict[str, int] = {}

    # research (technology) buffs: 10101..10116 map to the same attribute names
    # as alliance tech buff_map.
    try:
        acfg = _load("alliance_tech_config.json")
        buff_map = acfg.get("buff_map") or {}
        rcfg = _load("research_config.json")
        techs = rcfg.get("tech") or {}
        levels = rcfg.get("levels") or {}
        researched = (data.get("research") or {}).get("researched") or {}
        for tid_s, lv_raw in researched.items():
            lv = _int(lv_raw)
            if lv <= 0:
                continue
            tid = _int(tid_s)
            t = techs.get(str(tid))
            if not isinstance(t, dict):
                continue
            bid = _int(t.get("add_type_vaule"))
            meta = buff_map.get(str(bid))
            if not isinstance(meta, dict) or meta.get("mode") != "boost":
                continue
            lcfg = levels.get("%d%d" % (tid, lv))
            if not isinstance(lcfg, dict):
                continue
            attr = str(meta.get("attr") or "")
            if attr:
                out[attr] = out.get(attr, 0) + _int(lcfg.get("value"))
    except Exception as e:  # noqa: BLE001
        print("[battle_stats] research bonuses failed: %r" % (e,), flush=True)

    try:
        import alliance_science as _as
        for k, v in (_as.active_bonuses(data) or {}).items():
            out[str(k)] = out.get(str(k), 0) + _int(v)
    except Exception:  # noqa: BLE001
        pass
    return out


def _gear_bonus(data: dict, hid: int, army_name: str) -> dict:
    """Hero equip + exclusive equip attribute bonus (Client HeroEquipData)."""
    out = {"atk": 0.0, "def": 0.0, "hp": 0.0,
           "satk": 0.0, "sdef": 0.0, "shp": 0.0,
           "items": []}
    eq = data.get("equipment") or {}
    gear = eq.get("hero_gear") or {}
    gcfg = _load("hero_gear_advanced_config.json")
    eq_rows = gcfg.get("equipment") or {}
    talents = gcfg.get("talent") or {}
    glevels = (_load("hero_gear_battle_config.json").get("levels") or [])
    if not glevels:
        return out
    max_idx = len(glevels) - 1

    for uid_s, g in gear.items():
        if not isinstance(g, dict):
            continue
        if _int(g.get("hid")) != int(hid):
            continue
        eid = _int(g.get("eid"))
        ecfg = eq_rows.get(str(eid))
        if not isinstance(ecfg, dict):
            continue
        arm_t = _int(ecfg.get("arm_type"), 1) or 1
        arm = ARMY_NAME.get(arm_t, "shields")
        slv = max(0, min(max_idx, _int(g.get("slv"))))
        row = glevels[slv]
        atk_ratio = _int(ecfg.get("atk_ratio"))
        def_ratio = _int(ecfg.get("def_ratio"))
        hp_ratio = _int(ecfg.get("hp_ratio"))
        l_atk = math.floor(atk_ratio / 10000.0 * _int(row.get("atk_" + arm)))
        l_def = math.floor(def_ratio / 10000.0 * _int(row.get("def_" + arm)))
        l_hp = math.floor(hp_ratio / 10000.0 * _int(row.get("hp_" + arm)))
        l_satk = math.floor(atk_ratio / 10000.0 * _int(row.get("atk_soldier_" + arm)))
        l_sdef = math.floor(def_ratio / 10000.0 * _int(row.get("def_soldier_" + arm)))
        l_shp = math.floor(hp_ratio / 10000.0 * _int(row.get("hp_soldier_" + arm)))
        rlv = _int(g.get("rlv"))
        rstage = _int(g.get("rstage"))
        tcfg = talents.get("%d-%d" % (rlv, rstage)) if (rlv > 0 or rstage > 0) else None
        pct = _int((tcfg or {}).get("attr_percentage")) if isinstance(tcfg, dict) else 0
        t_atk = math.floor(l_atk * pct / 100.0) if pct else 0
        t_def = math.floor(l_def * pct / 100.0) if pct else 0
        t_hp = math.floor(l_hp * pct / 100.0) if pct else 0
        t_satk = math.floor(l_satk * pct / 100.0) if pct else 0
        t_sdef = math.floor(l_sdef * pct / 100.0) if pct else 0
        t_shp = math.floor(l_shp * pct / 100.0) if pct else 0
        out["atk"] += l_atk + t_atk
        out["def"] += l_def + t_def
        out["hp"] += l_hp + t_hp
        out["satk"] += l_satk + t_satk
        out["sdef"] += l_sdef + t_sdef
        out["shp"] += l_shp + t_shp
        out["items"].append({"uid": _int(uid_s), "eid": eid, "slv": slv,
                             "rlv": rlv, "rstage": rstage, "talent_pct": pct})

    # exclusive gear (HeroExclusiveEquipData)
    heroes = data.get("heroes") or {}
    h = heroes.get(str(int(hid))) if isinstance(heroes.get(str(int(hid))), dict) else None
    elv = _int((h or {}).get("elv"))
    if elv > 0:
        ex = (gcfg.get("exclusive") or {}).get(str(int(hid)))
        lc = (gcfg.get("exclusive_strength") or {}).get(str(elv))
        if isinstance(ex, dict) and isinstance(lc, dict):
            stats = lc.get("stats") or {}
            out["atk"] += math.floor(_int(ex.get("atk_ratio")) / 10000.0 * _int(stats.get("atk_" + army_name)))
            out["def"] += math.floor(_int(ex.get("def_ratio")) / 10000.0 * _int(stats.get("def_" + army_name)))
            out["hp"] += math.floor(_int(ex.get("hp_ratio")) / 10000.0 * _int(stats.get("hp_" + army_name)))
            out["satk"] += math.floor(_int(ex.get("atk_ratio")) / 10000.0 * _int(stats.get("atk_soldier_" + army_name)))
            out["sdef"] += math.floor(_int(ex.get("def_ratio")) / 10000.0 * _int(stats.get("def_soldier_" + army_name)))
            out["shp"] += math.floor(_int(ex.get("hp_ratio")) / 10000.0 * _int(stats.get("hp_soldier_" + army_name)))
            out["exclusive"] = {"elv": elv, "pve_skill_id": _int(ex.get("pve_skill_id")),
                                "pve_skill_level": _int(lc.get("pve_skill_level"))}
    return out


def _hero_skill_indexes(data: dict, hid: int, hcfg: dict, gear: dict) -> list[int]:
    rows = (BE.get_config().raw.get("meta", {}).get("skill", {}).get("rows") or {})
    h = (data.get("heroes") or {}).get(str(int(hid)))
    out: list[int] = []
    if isinstance(h, dict) and isinstance(h.get("skills"), list) and h["skills"]:
        for sk in h["skills"]:
            if not isinstance(sk, dict):
                continue
            sid = _int(sk.get("id"))
            lv = max(1, min(5, _int(sk.get("lv"), 1) or 1))
            bid = sid * 100 + lv
            if sid > 0 and (str(bid) in rows or not rows) and bid not in out:
                out.append(bid)
    else:
        for sid in (hcfg.get("skills") or []):
            sid = _int(sid)
            bid = sid * 100 + 1
            if sid > 0 and str(bid) in rows and bid not in out:
                out.append(bid)
    ex = gear.get("exclusive") or {}
    psid = _int(ex.get("pve_skill_id"))
    plv = max(1, min(5, _int(ex.get("pve_skill_level"), 0)))
    if psid > 0 and plv > 0:
        bid = psid * 100 + plv
        if str(bid) in rows and bid not in out:
            out.append(bid)
    if not out:
        sid = _int(hcfg.get("skill_normal") or hcfg.get("skills", [0])[0] if hcfg.get("skills") else 0)
        if sid > 0:
            out.append(sid * 100 + 1)
    return out


def hero_battle_info(data: dict, hid: int, tech: dict | None = None) -> dict | None:
    """Build a single hero's flat battle_unit dict + breakdown metadata.

    Returns None if the hero is not owned or has no battle_config entry.
    Soldier stats returned in ``soldier`` are per-spawned-soldier-unit values
    (Client HeroData ``pve_troop_*``).
    """
    hid = _int(hid)
    if hid <= 0:
        return None
    cfg = BE.get_config()
    hcfg = cfg.heroes.get(str(hid))
    h = (data.get("heroes") or {}).get(str(hid))
    if not isinstance(hcfg, dict) or not isinstance(h, dict):
        return None
    lev_real = _int(h.get("lev"), 1) or 1
    train_lev = _int(h.get("training_lev"))
    eff_lev = max(lev_real, train_lev) if train_lev > 0 else lev_real
    eff_lev = max(1, min(MAX_HERO_LEVEL, eff_lev))
    star = max(0, min(MAX_STAR_LV, _int(h.get("star"))))
    lrow = hero_level_row(eff_lev)
    srow = hero_star_row(star)
    army_t, army = _army_of_hero(hcfg)

    def hratio(field):
        return _int(hcfg.get(field)) / 100.0

    # HeroData.CalAtrrValueByType
    atk = (hratio("uplv_atk_ratio") * _int(lrow.get("atk_" + army))
           + hratio("star_power_ratio") * _int(srow.get("atk_" + army)))
    def_ = (hratio("uplv_def_ratio") * _int(lrow.get("def_" + army))
            + hratio("star_def_ratio") * _int(srow.get("def_" + army)))
    hp = (hratio("uplv_hp_ratio") * _int(lrow.get("hp_" + army))
          + hratio("star_hp_ratio") * _int(srow.get("hp_" + army)))
    satk = (hratio("uplv_soldier_atk_ratio") * _int(lrow.get("pve_troop_atk_" + army))
            + hratio("star_soldier_atk_ratio") * _int(srow.get("pve_troop_atk_" + army)))
    sdef = (hratio("uplv_soldier_def_ratio") * _int(lrow.get("pve_troop_def_" + army))
            + hratio("star_soldier_def_ratio") * _int(srow.get("pve_troop_def_" + army)))
    shp = (hratio("uplv_soldier_hp_ratio") * _int(lrow.get("pve_troop_hp_" + army))
           + hratio("star_soldier_hp_ratio") * _int(srow.get("pve_troop_hp_" + army)))
    base = {"atk": atk, "def": def_, "hp": hp, "satk": satk, "sdef": sdef, "shp": shp}

    gear = _gear_bonus(data, hid, army)
    atk += gear["atk"]; def_ += gear["def"]; hp += gear["hp"]
    satk += gear["satk"]; sdef += gear["sdef"]; shp += gear["shp"]

    # troop tech buffs apply to soldier stats only
    if tech is None:
        tech = _combat_bonuses(data)
    arm_attr = ARMY_ATTR.get(army_t, "infantry")
    def factor(attr: str) -> float:
        v = _int(tech.get("%s_%s_increase" % (arm_attr, attr))) + _int(tech.get("soldier_%s_increase" % attr))
        return 1.0 + max(-9000, v) / 10000.0

    atk_f, def_f, hp_f = factor("atk"), factor("def"), factor("hp")
    satk *= atk_f; sdef *= def_f; shp *= hp_f

    # integer battle info fields (floor, fixed-point style)
    hero = {
        "cid": hid,
        "atk": max(1, math.floor(atk + 1e-9)),
        "def": max(0, math.floor(def_ + 1e-9)),
        "hp": max(1, math.floor(hp + 1e-9)),
        "atksp": _int(hcfg.get("attack_speed"), 1000) or 1000,
        "movesp": _int(hcfg.get("speed"), 2000) or 2000,
        "skills": _hero_skill_indexes(data, hid, hcfg, gear),
    }
    sid = _int(hcfg.get("battle_soldier_id"), 12001) or 12001
    num = _int(lrow.get("pve_troop_num"))
    if num <= 0:
        num = DEFAULT_PVE_TROOP_NUM
    num = max(0, min(10, num))
    soldier = {
        "cid": sid,
        "num": num,
        "atk": max(1, math.floor(satk + 1e-9)),
        "def": max(1, math.floor(sdef + 1e-9)),
        "hp": max(1, math.floor(shp + 1e-9)),
        "atksp": _int(hcfg.get("pve_troop_attack_speed"), 1000) or 1000,
        "movesp": _int(hcfg.get("pve_troop_speed"), 2000) or 2000,
        "skills": [SOLDIER_SKILL.get(army_t, 100001)],
    }
    return {
        "hid": hid, "level": eff_lev, "real_level": lev_real, "star": star,
        "army_type": army_t, "army": army, "pve_troop_num": num,
        "hero": hero, "soldier": soldier,
        "breakdown": {
            "base": {k: round(v, 3) for k, v in base.items()},
            "gear": {k: (round(v, 3) if isinstance(v, float) else v)
                     for k, v in gear.items() if k != "items"},
            "gear_items": gear.get("items") or [],
            "exclusive": gear.get("exclusive"),
            "tech_atk_factor": round(atk_f, 6),
            "tech_def_factor": round(def_f, 6),
            "tech_hp_factor": round(hp_f, 6),
        },
    }


def unit_from_hero(data: dict, hid: int, tech: dict | None = None,
                   soldier_override: dict | None = None) -> dict | None:
    """Entry for one formation slot: {'hero': ..., 'soldier': ...}."""
    info = hero_battle_info(data, hid, tech)
    if not info:
        return None
    entry = {"hero": copy.deepcopy(info["hero"]), "soldier": copy.deepcopy(info["soldier"])}
    if isinstance(soldier_override, dict):
        if "num" in soldier_override:
            entry["soldier"]["num"] = max(0, min(10, _int(soldier_override.get("num"))))
        for k in ("cid", "atk", "def", "hp", "atksp", "movesp"):
            if k in soldier_override and soldier_override[k] is not None:
                entry["soldier"][k] = _int(soldier_override[k])
    if entry["soldier"].get("num", 0) <= 0:
        entry.pop("soldier", None)
    return entry


def build_side(data: dict, hero_ids, tech: dict | None = None,
               soldiers: dict | None = None) -> dict:
    """Flat side map {slot_str: {hero, soldier}}. `hero_ids` may be list[5]
    (index+1 = position) or list of positive ids packed into slots 1..n.
    `soldiers` optionally maps slot int/str -> overrides dict."""
    if tech is None:
        tech = _combat_bonuses(data)
    arr = list(hero_ids or [])
    if len(arr) <= 5 and any(_int(h) <= 0 for h in arr) and len(arr) == 5:
        slots = [(i + 1, _int(h)) for i, h in enumerate(arr) if _int(h) > 0]
    else:
        slots = [(i + 1, _int(h)) for i, h in enumerate(arr) if _int(h) > 0][:5]
    out: dict = {}
    for slot, hid in slots:
        ov = None
        if isinstance(soldiers, dict):
            ov = soldiers.get(slot, soldiers.get(str(slot)))
        ent = unit_from_hero(data, hid, tech, ov)
        if ent:
            out[str(slot)] = ent
    return out


def to_wire(flat: dict) -> dict:
    """Flat battle_data -> proto battle_troops_info wire dict (nested)."""
    wire = {
        "seed": _int(flat.get("seed")),
        "limit_time": _int(flat.get("limit_time"), DEFAULT_LIMIT_MS) or DEFAULT_LIMIT_MS,
        "battle_type": _int(flat.get("battle_type"), 2),
        "id": _int(flat.get("id"), 0),
        "version": _int(flat.get("version"), 1) or 1,
        "me": {}, "enemy": {},
    }
    for side in ("me", "enemy"):
        src = flat.get(side) or {}
        for k, ent in src.items():
            if not isinstance(ent, dict) or not ent.get("hero"):
                continue
            pid = _int(k, 0) or (len(wire[side]) + 1)
            tr = {"hero": copy.deepcopy(ent["hero"])}
            if ent.get("soldier"):
                tr["soldier"] = copy.deepcopy(ent["soldier"])
            wire[side][str(pid)] = {"pid": pid, "unin_troops": tr}
    for extra in ("me_expert_effect_map", "enemy_expert_effect_map",
                  "me_expression_info", "enemy_expression_info"):
        if flat.get(extra):
            wire[extra] = copy.deepcopy(flat[extra])
    return wire


def wire_to_flat(wire: dict) -> dict:
    """Proto wire battle_troops_info (as stored/decoded flat or nested) -> flat."""
    flat = {
        "seed": _int(wire.get("seed")),
        "limit_time": _int(wire.get("limit_time"), DEFAULT_LIMIT_MS) or DEFAULT_LIMIT_MS,
        "battle_type": _int(wire.get("battle_type"), 2),
        "id": _int(wire.get("id"), 0),
        "version": _int(wire.get("version"), 1) or 1,
        "me": {}, "enemy": {},
    }
    for side in ("me", "enemy"):
        src = wire.get(side) or {}
        for k, v in src.items():
            if not isinstance(v, dict):
                continue
            if "unin_troops" in v:
                pid = _int(v.get("pid"), _int(k, 0)) or (len(flat[side]) + 1)
                tr = v.get("unin_troops") or {}
                ent = {}
                if tr.get("hero"):
                    ent["hero"] = copy.deepcopy(tr["hero"])
                if tr.get("soldier"):
                    ent["soldier"] = copy.deepcopy(tr["soldier"])
            else:
                pid = _int(k, 0) or (len(flat[side]) + 1)
                ent = copy.deepcopy(v)
            if ent.get("hero"):
                flat[side][str(pid)] = ent
    for extra in ("me_expert_effect_map", "enemy_expert_effect_map",
                  "me_expression_info", "enemy_expression_info"):
        if wire.get(extra):
            flat[extra] = copy.deepcopy(wire[extra])
    return flat


def make_battle(me_flat: dict, enemy_flat: dict, *, seed: int,
                battle_type: int = 2, limit_time: int = DEFAULT_LIMIT_MS,
                battle_id: int = 0, version: int = 1) -> dict:
    return {
        "seed": _int(seed),
        "limit_time": _int(limit_time, DEFAULT_LIMIT_MS) or DEFAULT_LIMIT_MS,
        "battle_type": _int(battle_type, 2),
        "id": _int(battle_id),
        "version": _int(version, 1) or 1,
        "me": me_flat or {},
        "enemy": enemy_flat or {},
    }


def simulate(flat: dict, **kw) -> dict:
    """Run the original client battle engine on flat battle data."""
    res = BE.run_battle(flat, **kw)
    return res


def pawn_status_from_result(result: dict) -> list[dict]:
    """battle pawn_status / endData list (unitIndex, remaining hp)."""
    out = []
    for e in result.get("end_data") or []:
        idx = _int(e.get("index"))
        hp = _int(e.get("hp"))
        if hp > 0:
            out.append({"index": idx, "hp": hp})
    return out




def tech_from_buff_pairs(pairs) -> dict:
    """Convert arena_slg robot buff_pairs [buff_id,value,...] to attr->value."""
    acfg = _load("alliance_tech_config.json")
    buff_map = acfg.get("buff_map") or {}
    out: dict = {}
    arr = list(pairs or [])
    for i in range(0, len(arr) - 1, 2):
        bid = _int(arr[i]); val = _int(arr[i + 1])
        if val == 0:
            continue
        meta = buff_map.get(str(bid))
        if not isinstance(meta, dict) or meta.get("mode") != "boost":
            continue
        attr = str(meta.get("attr") or "")
        if attr:
            out[attr] = out.get(attr, 0) + val
    return out


def _split_counts(total: int, parts: int) -> list[int]:
    total = max(0, _int(total)); parts = max(1, _int(parts))
    base = total // parts
    rem = total % parts
    return [base + (1 if i < rem else 0) for i in range(parts)]



def stage_enemy_side(stage_cfg: dict) -> dict:
    """Decode explore_config stage monster_info into a flat enemy side.

    monster_info groups of 4: [slot, hero_encoded, soldier_encoded, soldier_num]
    where encoded = unit_id * 100 + level (same as AdventureRead.UnitID/MonsterLv).
    Hero ids 50000..50073 use real hero_config/hero_level tables at the encoded
    level; pure monster unit ids (59000..59004) have no hero stat table in the
    client config, so their stats are a documented estimate derived from the
    stage monster_level (estimated=True in metadata).
    """
    if not isinstance(stage_cfg, dict):
        return {}
    mi = list(stage_cfg.get("monster_info") or [])
    mlv = max(1, _int(stage_cfg.get("monster_level"), 1))
    out: dict = {}
    for i in range(0, len(mi) - 3, 4):
        pos = _int(mi[i]) or (i // 4 + 1)
        hero_raw = _int(mi[i + 1]); sol_raw = _int(mi[i + 2]); sol_num = _int(mi[i + 3])
        if hero_raw <= 0:
            continue
        hid = hero_raw // 100
        lv = hero_raw % 100 or mlv
        lv = max(1, min(MAX_HERO_LEVEL, lv))
        pos = min(5, max(1, pos))
        if str(hid) in BE.get_config().heroes:
            fake = {"heroes": {str(hid): {"id": hid, "lev": lv, "star": 0,
                                          "training_lev": 0, "elv": 0}}}
            ent = unit_from_hero(fake, hid, {})
            if not ent:
                continue
            if sol_raw > 0 and sol_num > 0:
                st = (abs(sol_raw // 100) // 10000) or 1
                ent["soldier"]["cid"] = 12000 + (st if st in (1, 2, 3) else 1)
                ent["soldier"]["num"] = max(1, min(10, sol_num))
                ent["soldier"]["skills"] = [SOLDIER_SKILL.get(st, 100001)]
            else:
                ent.pop("soldier", None)
            out[str(pos)] = ent
        else:
            # estimated monster unit (no hero stat table): scale with stage level
            atk = 28 + 9 * lv
            def_ = 26 + 5 * lv
            hp = 900 + 750 * lv
            out[str(pos)] = {
                "hero": {"cid": hid, "atk": atk, "def": def_, "hp": hp,
                         "atksp": 1000, "movesp": 1500, "skills": [100001]},
                "_estimated_monster": True,
            }
    return out



def intel_enemy_side(event_cfg: dict) -> dict:
    """Estimated PvE enemy for a war-intel event from intel_config pve rows.

    intel_config.pve gives [monster_level, power] brackets; the client does not
    expose per-monster battle stats, so atk/def/hp are derived from
    monster_level/power (documented estimate, marked estimated in metadata).
    """
    cfg = _load("intel_config.json")
    pve = cfg.get("pve") or []
    pl = max(1, _int((event_cfg or {}).get("power_level"), 1))
    row = pve[min(pl - 1, len(pve) - 1)] if pve else {"monster_level": 5, "power": 75063}
    mlv = max(1, _int(row.get("monster_level"), 5))
    power = max(1000, _int(row.get("power"), 75063))
    atk = 12 + 4 * mlv
    def_ = 8 + 2 * mlv
    hp = max(200, int(power / 120))
    return {"1": {"hero": {"cid": 59002, "atk": atk, "def": def_, "hp": hp,
                           "atksp": 1000, "movesp": 1500, "skills": [100001]}}}

def stage_is_estimated(stage_cfg: dict) -> bool:
    mi = list((stage_cfg or {}).get("monster_info") or [])
    for i in range(0, len(mi) - 3, 4):
        raw = _int(mi[i + 1])
        if raw > 0 and str(raw // 100) not in BE.get_config().heroes:
            return True
    return False

def side_with_counts_alloc(data: dict, hero_pairs, counts: dict,
                           tech: dict | None = None) -> tuple[dict, list[dict]]:
    """Build flat side from hero pairs and total troop counts per army type.

    hero_pairs: [[pos, hid], ...] or list of hids.
    counts: {1: shield_total, 2: spear_total, 3: archer_total} or
            {"shield_count":..,"spear_count":..,"archer_count":..,"capacity":..}.
    Troops of a type are split evenly across heroes of that type (first
    heroes get the remainder). Each soldier entry gets
    num = min(10, count) spawned units and per-unit atk/def/hp scaled by
    count / num so the total squad attributes equal count * per-soldier stats.
    (Unit-group split is an estimated projection of persisted troop counts
    onto the client battle_troops_info num field, max 10 from team_formation.)

    Returns (side, alloc) where alloc lists the fielded soldier slots:
    [{"slot": engine team slot (1..5), "hid": hero id, "army": leader_type,
      "count": troop count in the slot, "num": spawned sub-units}].
    """
    cfg = BE.get_config()
    if tech is None:
        tech = _combat_bonuses(data)
    if isinstance(counts, dict) and "shield_count" in counts:
        ct = {1: _int(counts.get("shield_count")), 2: _int(counts.get("spear_count")),
              3: _int(counts.get("archer_count"))}
    else:
        ct = {1: _int((counts or {}).get(1) if isinstance(counts, dict) else 0),
              2: _int((counts or {}).get(2) if isinstance(counts, dict) else 0),
              3: _int((counts or {}).get(3) if isinstance(counts, dict) else 0)}

    pairs: list[tuple[int, int]] = []
    arr = list(hero_pairs or [])
    if arr and isinstance(arr[0], (list, tuple)):
        for p in arr:
            try:
                pos = _int(p[0]); hid = _int(p[1])
            except Exception:
                continue
            if hid > 0:
                pairs.append((pos if pos > 0 else len(pairs) + 1, hid))
    else:
        for i, h in enumerate(arr[:5], 1):
            hid = _int(h)
            if hid > 0:
                pairs.append((i, hid))
    if not pairs:
        return {}, []

    # group slots by army type
    by_type: dict[int, list[int]] = {1: [], 2: [], 3: []}
    valid: list[tuple[int, int, int]] = []
    for pos, hid in pairs:
        hcfg = cfg.heroes.get(str(hid))
        if not isinstance(hcfg, dict):
            continue
        lt = _int(hcfg.get("leader_type"), 1) or 1
        if lt not in by_type:
            lt = 1
        by_type[lt].append(len(valid))
        valid.append((pos, hid, lt))
    # distribute counts among heroes of the matching army type
    share_map: dict[int, int] = {}
    leftover = 0
    for t, idxs in by_type.items():
        cnt = ct.get(t, 0)
        if not idxs:
            leftover += cnt
            continue
        shares = _split_counts(cnt, len(idxs))
        for idx, c in zip(idxs, shares):
            share_map[idx] = c
    # Troops of a type with no matching hero in the formation are folded into
    # the first hero slot so the full allocated army still takes the field
    # (battle_troops_info allows only one soldier type per hero slot).
    if leftover > 0 and valid:
        share_map[0] = share_map.get(0, 0) + leftover

    out: dict = {}
    alloc_out: list[dict] = []
    for idx, (pos, hid, lt) in enumerate(valid):
        info = hero_battle_info(data, hid, tech)
        if not info:
            continue
        ent = {"hero": copy.deepcopy(info["hero"])}
        cnt = share_map.get(idx, 0)
        if cnt > 0:
            base_sol = info["soldier"]
            num = max(1, min(10, cnt))
            scale = float(cnt) / float(num)
            sol = copy.deepcopy(base_sol)
            sol["cid"] = 12000 + lt
            sol["num"] = num
            sol["atk"] = max(1, math.floor(sol["atk"] * scale + 1e-9))
            sol["def"] = max(1, math.floor(sol["def"] * scale + 1e-9))
            sol["hp"] = max(1, math.floor(sol["hp"] * scale + 1e-9))
            sol["skills"] = [SOLDIER_SKILL.get(lt, 100001)]
            ent["soldier"] = sol
            alloc_out.append({"slot": int(pos), "hid": int(hid), "army": int(lt),
                              "count": int(cnt), "num": int(num)})
        out[str(pos)] = ent
    return out, alloc_out


def side_with_counts(data: dict, hero_pairs, counts: dict, tech: dict | None = None) -> dict:
    """Build flat side from hero pairs and total troop counts per army type."""
    return side_with_counts_alloc(data, hero_pairs, counts, tech)[0]


def robot_side_slg_alloc(robot: dict) -> tuple[dict, list[dict]]:
    """Robot hero_groups/soldier_groups -> (flat side, slot allocation)."""
    if not isinstance(robot, dict):
        return {}, []
    hg = robot.get("hero_groups") or []
    sg = robot.get("soldier_groups") or []
    heroes: dict = {}
    pairs: list[list[int]] = []
    for i, g in enumerate(hg):
        if not isinstance(g, (list, tuple)) or len(g) < 3:
            continue
        hid = _int(g[0])
        if hid <= 0:
            continue
        star = _int(g[1]); lv = max(1, min(MAX_HERO_LEVEL, _int(g[2], 1) or 1))
        heroes[str(hid)] = {"id": hid, "lev": lv, "star": star, "training_lev": 0, "elv": 0}
        pairs.append([i + 1, hid])
    if not pairs:
        return {}, []
    counts = {1: 0, 2: 0, 3: 0}
    for g in sg:
        if not isinstance(g, (list, tuple)) or len(g) < 3:
            continue
        sid = _int(g[0]); cnt = _int(g[2])
        t = (abs(sid) // 10000) or 0
        if t in counts:
            counts[t] += max(0, cnt)
    fake = {"heroes": heroes}
    tech = tech_from_buff_pairs(robot.get("buff_pairs") or [])
    return side_with_counts_alloc(fake, pairs, counts, tech)


def robot_side_slg(robot: dict) -> dict:
    """Build flat side from arena_slg_config robot hero_groups/soldier_groups."""
    return robot_side_slg_alloc(robot)[0]

def side_from_specs(specs, tech: dict | None = None) -> dict:
    """Build a flat side from synthetic hero specs.

    specs: list of (hid, lv, star) or dicts {hid, lv, star, training_lev?}.
    Used for arena/robot defenders whose persisted state stores only
    [hero_id, star, level] triples (no gear/tech in robot data).
    """
    out: dict = {}
    for slot, sp in enumerate(specs or [], 1):
        if slot > 5:
            break
        if isinstance(sp, dict):
            hid = _int(sp.get("hid") or sp.get("id"))
            lv = max(1, min(MAX_HERO_LEVEL, _int(sp.get("lv") or sp.get("lev"), 1) or 1))
            star = max(0, min(MAX_STAR_LV, _int(sp.get("star"))))
            tl = _int(sp.get("training_lev"))
        else:
            try:
                hid = _int(sp[0]); lv = _int(sp[1], 1) or 1; star = _int(sp[2]); tl = 0
            except Exception:
                continue
        if hid <= 0 or str(hid) not in BE.get_config().heroes:
            continue
        fake = {"heroes": {str(hid): {"id": hid, "lev": lv, "star": star,
                                       "training_lev": tl, "elv": 0}}}
        ent = unit_from_hero(fake, hid, tech if tech is not None else {})
        if ent:
            out[str(slot)] = ent
    return out


def side_from_show_info(show_info, tech: dict | None = None) -> dict:
    """Arena robot config show_info [hero_id, star, level] triples -> side."""
    specs = []
    arr = list(show_info or [])
    for i in range(0, len(arr) - 2, 3):
        # show_info triples: [hero_id, star, level]
        specs.append((arr[i], arr[i + 2], arr[i + 1]))  # (hid, lv, star)
    return side_from_specs(specs, tech)


def side_rating(side: dict) -> int:
    """Deterministic side rating used to project power-only NPC targets."""
    total = 0
    for ent in (side or {}).values():
        if not isinstance(ent, dict) or not ent.get("hero"):
            continue
        h = ent["hero"]
        total += _int(h.get("atk")) * 3 + _int(h.get("def")) * 3 + _int(h.get("hp"))
        s = ent.get("soldier")
        if isinstance(s, dict):
            n = _int(s.get("num"))
            total += n * (_int(s.get("atk")) * 2 + _int(s.get("def")) * 2 + _int(s.get("hp")))
    return int(total)


def strongest_heroes(data: dict, limit: int = 5) -> list[int]:
    cfg = BE.get_config()
    tech = _combat_bonuses(data)
    rows = []
    for k, h in (data.get("heroes") or {}).items():
        if not isinstance(h, dict):
            continue
        hid = _int(h.get("id") or k)
        if str(hid) not in cfg.heroes:
            continue
        info = hero_battle_info(data, hid, tech)
        if not info:
            continue
        hh = info["hero"]; ss = info["soldier"]
        rating = hh["atk"] * 3 + hh["def"] * 3 + hh["hp"] + _int(ss.get("num")) * (
            ss["atk"] * 2 + ss["def"] * 2 + ss["hp"])
        rows.append((rating, _int(h.get("lev"), 1), _int(h.get("star")), hid))
    rows.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
    return [r[3] for r in rows[:limit]]


def enemy_side_from_rating(rating: int, count: int = 3, cid: int = 59002,
                           skills: list[int] | None = None, start_pos: int = 1) -> dict:
    """Build a flat enemy side whose side_rating equals `rating` (estimated).

    For NPC/building targets where server config only stores a scalar power,
    the engine still resolves the battle from concrete unit stats: rating is
    split across `count` units with atk = def = r/9, hp = r/3 per unit (so
    3*atk + 3*def + hp = r)."""
    n = max(1, min(5, _int(count, 3)))
    per = max(9, _int(rating) // n)
    x = max(1, per // 9)
    hp = max(1, per - 6 * x)
    out: dict = {}
    for i in range(n):
        pos = start_pos + i
        if pos > 5:
            break
        out[str(pos)] = {"hero": {
            "cid": _int(cid, 59002), "atk": x, "def": x, "hp": hp,
            "atksp": 1000, "movesp": 1500,
            "skills": list(skills) if skills else [100001],
        }}
    return out



def projected_army_side(rating: int, *, units: int = 3, soldier_num: int = 10,
                        hero_cid: int = 59002) -> dict:
    """Deterministic power-projected side for power-only combatants.

    Splits ``rating`` across ``units`` squads, each with a hero unit and a
    soldier group (``soldier_num`` sub-units, army types 1..3 cycled) so the
    side has real soldier slots for battle_report details.  ``side_rating``
    of the result is within rounding of ``rating`` (estimated projection for
    synthetic members without a persisted formation)."""
    r = max(9, _int(rating))
    n = max(1, min(5, _int(units, 3)))
    sn = max(1, min(10, _int(soldier_num, 10)))
    out: dict = {}
    base, rem = divmod(r, n)
    for i in range(n):
        budget = base + (1 if i < rem else 0)
        hero_b = max(9, int(budget * 0.4))
        sol_b = max(6 * sn, budget - hero_b)
        ha = max(1, hero_b // 9)
        hh = max(1, hero_b - 6 * ha)
        per = max(6, sol_b // sn)
        sa = max(1, per // 6)
        shp = max(1, per - 4 * sa)
        army = (i % 3) + 1
        out[str(i + 1)] = {
            "hero": {"cid": _int(hero_cid, 59002), "atk": ha, "def": ha, "hp": hh,
                     "atksp": 1000, "movesp": 2000, "skills": [100001]},
            "soldier": {"cid": 12000 + army, "num": sn,
                        "atk": sa, "def": sa, "hp": shp,
                        "atksp": 1000, "movesp": 2000,
                        "skills": [SOLDIER_SKILL.get(army, 100001)]},
        }
    return out


def mirror_enemy_side(template_side: dict, enemy_rating: int) -> dict:
    """Scale a copy of the player's formation to a target side_rating.

    Power-only NPC targets have no persisted formation in the client tables;
    mirroring the player's unit layout avoids single-unit stat distortion and
    lets the original engine resolve the fight from concrete scaled stats."""
    base_r = max(1, side_rating(template_side))
    scale = max(0.02, float(enemy_rating) / float(base_r))
    out: dict = {}
    for slot, ent in (template_side or {}).items():
        if not isinstance(ent, dict) or not ent.get("hero"):
            continue
        h = dict(ent["hero"])
        h["atk"] = max(1, int(round(_int(h.get("atk")) * scale)))
        h["def"] = max(1, int(round(_int(h.get("def")) * scale)))
        h["hp"] = max(1, int(round(_int(h.get("hp")) * scale)))
        ne = {"hero": h}
        s = ent.get("soldier")
        if isinstance(s, dict):
            ns = dict(s)
            ns["atk"] = max(1, int(round(_int(ns.get("atk")) * scale)))
            ns["def"] = max(1, int(round(_int(ns.get("def")) * scale)))
            ns["hp"] = max(1, int(round(_int(ns.get("hp")) * scale)))
            ne["soldier"] = ns
        out[str(slot)] = ne
    return out

def side_from_soldier_list_alloc(data: dict, hero_pairs, soldier_list,
                                 tech: dict | None = None) -> tuple[dict, list[dict]]:
    """Build flat side from hero pairs and a soldier list [{id,count}] / {sid:count}.

    Returns (side, alloc) where alloc is the per-slot allocation from
    side_with_counts_alloc."""
    counts = {1: 0, 2: 0, 3: 0}
    if isinstance(soldier_list, dict):
        items = []
        for k, v in soldier_list.items():
            if isinstance(v, dict):
                sid = _int(v.get("id") if v.get("id") is not None else k)
                cnt = _int(v.get("count"))
            else:
                sid = _int(k); cnt = _int(v)
            items.append((sid, cnt))
    else:
        items = []
        for it in (soldier_list or []):
            if isinstance(it, dict):
                items.append((_int(it.get("id")), _int(it.get("count"))))
            elif isinstance(it, (list, tuple)) and len(it) >= 2:
                items.append((_int(it[0]), _int(it[1])))
    for sid, cnt in items:
        if cnt <= 0 or sid <= 0:
            continue
        t = (sid // 10000) or 1
        if t in counts:
            counts[t] += cnt
    return side_with_counts_alloc(data, hero_pairs, counts, tech)


def side_from_soldier_list(data: dict, hero_pairs, soldier_list, tech: dict | None = None) -> dict:
    """Build flat side from hero pairs and a soldier list [{id,count}] / {sid:count}."""
    return side_from_soldier_list_alloc(data, hero_pairs, soldier_list, tech)[0]


def alloc_from_side(data: dict, side: dict) -> list[dict]:
    """Slot allocation of an already built flat side (for report side meta).

    Used when the side was built without explicit troop counts (build_side /
    unit_from_hero): each spawned soldier sub-unit = 1 troop (num troops)."""
    cfg = BE.get_config()
    out: list[dict] = []
    for k, ent in sorted((side or {}).items(), key=lambda kv: _int(kv[0])):
        if not isinstance(ent, dict):
            continue
        sol = ent.get("soldier")
        if not isinstance(sol, dict):
            continue
        num = _int(sol.get("num"))
        if num <= 0:
            continue
        hero = ent.get("hero") or {}
        hid = _int(hero.get("cid"))
        hcfg = cfg.heroes.get(str(hid)) or {}
        army = _int(hcfg.get("leader_type"), 1) or 1
        cid = _int(sol.get("cid"))
        if 12000 < cid < 13000:
            army = cid - 12000
        if army not in (1, 2, 3):
            army = 1
        out.append({"slot": _int(k), "hid": hid, "army": army,
                    "count": num, "num": num})
    return out


def duel_with_power(data: dict, hero_ids, enemy_power: int, player_power: int | None = None,
                    seed: int = 1, battle_type: int = 2, limit_time: int = 120000,
                    battle_id: int = 0, soldiers=None, tech: dict | None = None,
                    enemy_count: int = 3, enemy_cid: int = 59002,
                    enemy_skills: list[int] | None = None,
                    with_units: bool = False,
                    expert_effect_map: list | None = None) -> dict | None:
    """Engine duel between the player's real lineup and a power-projected NPC.

    If player_power > 0, enemy side_rating = player_side_rating * enemy_power /
    player_power (preserves the configured power ratio). Otherwise enemy_power
    is treated directly as a side_rating budget.  with_units=True returns the
    engine unit list + kill_events in result and the side allocations
    (atk_alloc / def_alloc) for battle report building.
    """
    if tech is None:
        tech = _combat_bonuses(data)
    if soldiers is not None:
        atk_side, atk_alloc = side_from_soldier_list_alloc(data, hero_ids, soldiers, tech)
    else:
        atk_side = build_side(data, hero_ids, tech)
        atk_alloc = alloc_from_side(data, atk_side)
    if not atk_side:
        return None
    if player_power and int(player_power) > 0:
        # 0.92 projection factor: equal configured power slightly favors the
        # player (power >= threshold rule); larger enemy power wins.
        enemy_rating = max(9, int(round(side_rating(atk_side) * float(enemy_power)
                                         / float(player_power) * 0.92)))
    else:
        enemy_rating = max(9, _int(enemy_power))
    def_side = mirror_enemy_side(atk_side, enemy_rating)
    flat = make_battle(atk_side, def_side, seed=seed, battle_type=battle_type,
                       limit_time=limit_time, battle_id=battle_id)
    if expert_effect_map is None:
        try:
            expert_effect_map = expert_effect_map_from_state(data)
        except Exception:  # noqa: BLE001
            expert_effect_map = None
    if expert_effect_map:
        flat["me_expert_effect_map"] = copy.deepcopy(expert_effect_map)
    eres = simulate(flat, with_units=with_units)
    return {
        "win": bool(eres["is_victory"]), "result": eres,
        "flat": flat, "wire": to_wire(flat),
        "enemy_rating": enemy_rating, "atk_rating": side_rating(atk_side),
        "engine": "original_v1.35.46", "enemy_projected": True,
        "atk_side": atk_side, "def_side": def_side,
        "atk_alloc": atk_alloc, "def_alloc": copy.deepcopy(atk_alloc),
    }

def team_power(data: dict, hero_ids, tech: dict | None = None) -> int:
    """Simple deterministic team rating from real built hero+soldier stats.

    hero_power = atk*3 + def*3 + hp + soldier_num*(satk*2 + sdef*2 + shp)
    (estimated ordering metric only; battle outcomes come from the engine)."""
    if tech is None:
        tech = _combat_bonuses(data)
    total = 0
    for hid in (hero_ids or []):
        info = hero_battle_info(data, _int(hid), tech)
        if not info:
            continue
        h, s = info["hero"], info["soldier"]
        total += h["atk"] * 3 + h["def"] * 3 + h["hp"]
        total += _int(s.get("num")) * (s["atk"] * 2 + s["def"] * 2 + s["hp"])
    return int(total)


# ---------------------------------------------------------------------------
# battle_report payload builder (battle_overview / battle_result / battle_side)
# ---------------------------------------------------------------------------

# Casualty split used for simulated battle report numbers (percent, sum 100):
# dead / severely wounded / lightly wounded.  Expedition Arena (arena_slg) is
# a zero-loss mode in game state, but its report still shows the simulated
# casualty breakdown; the exact server percentages are not in client tables.
# 35% dead is the only publicly documented casualty rate (official Combat FAQ
# for player-city battles); the remaining 65% is split 35% wounded / 30%
# lightly wounded (estimated).
REPORT_CASUALTY_SPLIT = (35, 35, 30)


def _split_casualties(n: int, pct=REPORT_CASUALTY_SPLIT) -> tuple[int, int, int]:
    """Deterministic largest-remainder split of n casualties into 3 buckets."""
    n = max(0, _int(n))
    if n <= 0:
        return (0, 0, 0)
    tot = sum(pct) or 1
    raw = [n * p / tot for p in pct]
    base = [int(x) for x in raw]
    rem = n - sum(base)
    order = sorted(range(len(pct)), key=lambda i: (-(raw[i] - base[i]), i))
    for i in order[:rem]:
        base[i] += 1
    return (base[0], base[1], base[2])


def _unit_power(u: dict, stat_weight: int) -> int:
    """Estimated unit power from engine unit stats (atk*w + def*w + maxhp)."""
    return (_int(round(float(u.get("atk") or 0))) * stat_weight
            + _int(round(float(u.get("def") or 0))) * stat_weight
            + _int(round(float(u.get("maxhp") or u.get("hp") or 0))))


def supremacy_skill_row(key) -> dict | None:
    """Client supremacy_war_skill row by skill_id (1..8) or config key
    (101..801)."""
    skills = _load("supremacy_config.json").get("skills") or {}
    if str(key) in skills and isinstance(skills[str(key)], dict):
        return skills[str(key)]
    kid = _int(key)
    for row in skills.values():
        if isinstance(row, dict) and (_int(row.get("config_id")) == kid
                                      or _int(row.get("skill_id")) == kid):
            return row
    return None


def active_supremacy_skill_bps(data: dict, now: int | None = None) -> dict:
    """Active Supremacy War alliance skill buff values from persisted state.

    Reads data["supremacy_war"]["buffs"] (skill_id/start/end/buff_id list);
    returns {skill_id: basis_points} for buffs active at ``now``.
    """
    if not isinstance(data, dict):
        return {}
    sw = data.get("supremacy_war")
    if not isinstance(sw, dict):
        return {}
    try:
        import time as _time
        now_i = int(now if now is not None else _time.time())
    except Exception:  # noqa: BLE001
        return {}
    out: dict[int, int] = {}
    for b in sw.get("buffs") or []:
        if not isinstance(b, dict):
            continue
        sid = _int(b.get("skill_id"))
        if sid <= 0:
            continue
        start = _int(b.get("start"), 0)
        end = _int(b.get("end"), 0)
        if start and start > now_i:
            continue
        if end and end <= now_i:
            continue
        vals = b.get("buff_id") or []
        bp = _int(vals[1]) if isinstance(vals, (list, tuple)) and len(vals) >= 2 else 0
        if bp > 0:
            out[sid] = bp
    return out


def supremacy_report_skill_changes(active_skills: dict | None, *, battletype: int,
                                   atk_won: bool, player_side: str = "atk") -> dict:
    """Casualty-conversion report effects from active Supremacy War skills.

    Real client config fields drive the types:
      * 101 Dragonblood Ward (show_position_decrease=2, buff [1,5000]):
        Capital/Spire (battletype 801/802) victory heals 50% severely injured
        -> reduce wound_count on the winning side (signed negative change).
      * 201 Dragonic Revival (show_position_decrease=1, buff [2,5000]):
        attacker's city-battle dead are converted to severely injured
        (dead_count -X, wound_count +X; proto type 1 / type 2).
      * 401 Wyrmbreath Hold (show_position_increase=1,
        show_position_decrease=2, buff [4,5000,5000]): when the active
        alliance is defending a city (player_side=def), enemy attacker
        dead_count +50% and defender wound_count -50%.
    active_skills maps skill_id/config_id -> basis points (active buff value).
    Returns {"atk": [effect...], "def": [effect...]} for build_report_payload.
    """
    changes: dict[str, list[dict]] = {"atk": [], "def": []}
    if not isinstance(active_skills, dict) or player_side not in ("atk", "def"):
        return changes
    for key, raw_bp in active_skills.items():
        row = supremacy_skill_row(key)
        if not isinstance(row, dict):
            continue
        cid = _int(row.get("config_id")) or _int(key)
        bp = _int(raw_bp)
        if bp <= 0:
            continue
        inc_t = _int(row.get("show_position_increase"))
        dec_t = _int(row.get("show_position_decrease"))
        if cid == 101:
            if battletype not in CAPITAL_SPIRE_BATTLE_TYPES or dec_t not in SKILL_CHANGE_STAT:
                continue
            won = bool(atk_won) if player_side == "atk" else (not bool(atk_won))
            if won and bp > 0:
                changes[player_side].append({
                    "skill_id": 101, "mode": "reduce",
                    "stat": SKILL_CHANGE_STAT[dec_t], "bp": min(10000, bp),
                    "type": dec_t, "scope": "side",
                })
        elif cid == 201:
            if battletype not in CITY_BATTLE_TYPES or player_side != "atk":
                continue
            if dec_t not in SKILL_CHANGE_STAT:
                continue
            # casualties saved from death become severely injured (wound type 2)
            changes["atk"].append({
                "skill_id": 201, "mode": "convert",
                "from": SKILL_CHANGE_STAT[dec_t], "to": SKILL_CHANGE_STAT[2],
                "bp": min(10000, bp), "from_type": dec_t, "to_type": 2,
                "scope": "detail",
            })
        elif cid == 401:
            if battletype not in CITY_BATTLE_TYPES or player_side != "def":
                continue
            if inc_t in SKILL_CHANGE_STAT:
                changes["atk"].append({
                    "skill_id": 401, "mode": "increase",
                    "stat": SKILL_CHANGE_STAT[inc_t], "bp": min(10000, bp),
                    "type": inc_t, "scope": "detail",
                })
            if dec_t in SKILL_CHANGE_STAT:
                changes["def"].append({
                    "skill_id": 401, "mode": "reduce",
                    "stat": SKILL_CHANGE_STAT[dec_t], "bp": min(10000, bp),
                    "type": dec_t, "scope": "detail",
                })
    return changes


def _apply_report_effects(buckets: dict, total_count: int, effects: list) -> dict:
    """Apply signed casualty-skill effects to one army bucket and return
    {type: {skill_id: signed_count}} (positive = stat increased, negative =
    stat reduced; matches client MailBattlePropertyCompItem tooltip logic)."""
    changes: dict[int, dict[int, int]] = {}
    for eff in effects or []:
        if not isinstance(eff, dict):
            continue
        mode = str(eff.get("mode") or "")
        skill = _int(eff.get("skill_id"))
        bp = max(0, min(10000, _int(eff.get("bp"))))
        if mode not in ("reduce", "increase", "convert") or skill <= 0 or bp <= 0:
            continue
        if mode in ("reduce", "increase"):
            stat = str(eff.get("stat") or "")
            typ = _int(eff.get("type"))
            if stat not in buckets or typ not in SKILL_CHANGE_STAT:
                continue
            before = max(0, _int(buckets.get(stat)))
            delta = before * bp // 10000
            if mode == "reduce":
                delta = min(delta, before)
                if delta <= 0:
                    continue
                buckets[stat] = before - delta
                signed = -delta
            else:
                if _int(total_count) > 0:
                    used = sum(max(0, _int(buckets.get(k))) for k in
                               ("dead_count", "wound_count", "minor_wound_count"))
                    avail = max(0, _int(total_count) - used)
                    delta = min(delta, avail)
                if delta <= 0:
                    continue
                buckets[stat] = before + delta
                signed = delta
            d = changes.setdefault(typ, {})
            d[skill] = d.get(skill, 0) + signed
        else:  # convert from one casualty bucket to another
            src = str(eff.get("from") or "")
            dst = str(eff.get("to") or "")
            st = _int(eff.get("from_type")); dt = _int(eff.get("to_type"))
            if src not in buckets or dst not in buckets:
                continue
            if st not in SKILL_CHANGE_STAT or dt not in SKILL_CHANGE_STAT:
                continue
            before = max(0, _int(buckets.get(src)))
            delta = min(before, before * bp // 10000)
            if delta <= 0:
                continue
            buckets[src] = before - delta
            buckets[dst] = max(0, _int(buckets.get(dst))) + delta
            ds = changes.setdefault(st, {})
            ds[skill] = ds.get(skill, 0) - delta
            dd = changes.setdefault(dt, {})
            dd[skill] = dd.get(skill, 0) + delta
    return changes


def _merge_skill_changes(dst: dict, src: dict) -> dict:
    for typ, smap in (src or {}).items():
        d = dst.setdefault(_int(typ), {})
        for skill, cnt in (smap or {}).items():
            d[_int(skill)] = d.get(_int(skill), 0) + _int(cnt)
    return dst


def format_skill_change_infos(changes: dict | None) -> list[dict]:
    """{type: {skill_id: signed_count}} -> proto battle_soldier_skill_change_info
    list (map keyed by type after sproto decode)."""
    out = []
    for typ in sorted(_int(k) for k in (changes or {})):
        if typ not in SKILL_CHANGE_STAT:
            continue
        smap = (changes or {}).get(typ) or (changes or {}).get(str(typ)) or {}
        items = [{"skill_id": _int(sk), "count": _int(cnt)}
                 for sk, cnt in sorted(((_int(k), _int(v)) for k, v in smap.items()))
                 if _int(sk) > 0 and _int(cnt) != 0]
        if items:
            out.append({"type": typ, "skill_infos": items})
    return out


def hero_recon_info(data: dict, hid: int, idx: int = 0) -> dict | None:
    """Persisted hero state -> proto recon_hero_info (report hero_list entry)."""
    hid = _int(hid)
    h = (data.get("heroes") or {}).get(str(hid))
    if not isinstance(h, dict):
        return None
    skills = []
    # HeroData.GetSkills: skill_normal has no skill_config entry (client
    # MailBattleDetailSkillInfoItem calls GetSkillConfig(k).skill_type
    # unguarded); recon_hero_info carries the upgradable skills from
    # hero_skill_config (skill_01..skill_06).
    hsc = ((_load("hero_skill_config.json").get("heroes") or {}).get(str(hid)) or {})
    allow = {_int(x.get("id")) for x in (hsc.get("skills") or [])
             if isinstance(x, dict) and _int(x.get("id")) > 0} or None
    for sk in h.get("skills") or []:
        if not isinstance(sk, dict):
            continue
        sid = _int(sk.get("id")); lv = _int(sk.get("lv"))
        if sid > 0 and (allow is None or sid in allow):
            skills.append({"k": sid, "v": lv})
    skills.sort(key=lambda p: p["k"])
    equip = []
    gear = ((data.get("equipment") or {}).get("hero_gear") or {})
    for uid_s, g in (gear.items() if isinstance(gear, dict) else []):
        if not isinstance(g, dict) or _int(g.get("hid")) != hid:
            continue
        equip.append({
            "uid": _int(g.get("uid") or uid_s), "eid": _int(g.get("eid")),
            "slv": _int(g.get("slv")), "exp": _int(g.get("exp")),
            "rlv": _int(g.get("rlv")), "sid": _int(g.get("sid")), "hid": hid,
            "chg": bool(g.get("chg")), "slv_ts": _int(g.get("slv_ts")),
            "rlv_ts": _int(g.get("rlv_ts")), "rstage": _int(g.get("rstage")),
        })
    equip.sort(key=lambda d: (d["sid"], d["uid"]))
    out = {
        "idx": _int(idx), "id": hid, "star": max(0, _int(h.get("star"))),
        "lv": max(1, _int(h.get("lev"), 1)), "arr_skill_lv": skills,
        "hero_equipment": {"skill": [], "equip_detail": equip},
        "training_lv": max(0, _int(h.get("training_lev"))),
    }
    elv = _int(h.get("elv"))
    if elv > 0:
        ex = ((_load("hero_gear_advanced_config.json").get("exclusive") or {}).get(str(hid)) or {})
        out["exclusive_equipemnt"] = {"id": _int(ex.get("exclusive_id"), hid), "elv": elv}
    return out


def expert_effect_map_from_state(data: dict) -> list[dict]:
    """Active state experts -> proto team_effect_map list for the extended
    battle_troops_info expert effect fields.

    Real state experts (level > 0) and their learned skills (lv > 0) are
    grouped under effect_type 1; the client table does not define the
    effect_type categories, so the single group is an estimated grouping."""
    out = []
    for k, e in (data.get("experts") or {}).items():
        if str(k) == "system" or not isinstance(e, dict):
            continue
        if _int(e.get("level")) <= 0:
            continue
        skills = []
        for skid, sk in (e.get("skills") or {}).items():
            if isinstance(sk, dict) and _int(sk.get("lv")) > 0:
                skills.append({"id": _int(sk.get("id") or skid),
                               "info": {"lv": _int(sk.get("lv"))}})
        if not skills:
            continue
        skills.sort(key=lambda s: s["id"])
        out.append({"expert_id": _int(e.get("id") or k), "skills": skills})
    out.sort(key=lambda x: x["expert_id"])
    if not out:
        return []
    return [{"effect_type": 1, "effect_map": out}]


def attach_expert_effect_map(flat: dict, data: dict) -> dict:
    """Set flat["me_expert_effect_map"] from active state experts (if any)."""
    try:
        em = expert_effect_map_from_state(data)
        if em:
            flat["me_expert_effect_map"] = em
    except Exception:  # noqa: BLE001
        pass
    return flat


def build_report_payload(*, battletype: int, seed: int, kid: int, atk_won: bool,
                         flat: dict, result: dict, atk_meta: dict, def_meta: dict,
                         point: dict | None = None,
                         skill_changes: dict | None = None) -> dict:
    """Build a full battle_report dict from an engine run.

    ``result`` must come from simulate(flat, with_units=True) so every unit's
    final hp and the engine kill_events (killer unitIndex, victim unitIndex)
    are available.  ``atk_meta`` / ``def_meta`` carry the side snapshots:

      player / member_id / heroes (recon_hero_info list) / experts /
      equipment_info / ext_soldier_skills (real refine skill wrappers) /
      buff / slots {slot: {hid, army, count}} / soldier_ids {army_type:
      {id, star}}

    Unit layout (client BLMain): unitIndex = teamIndex * 100 + teamPosIndex;
    teamIndex 1..5 = battle "me" (atk) slots, 6..10 = battle "enemy" (def)
    slots; teamPosIndex 1 = hero, 2..num+1 = spawned soldier sub-units.  Each
    soldier sub-unit stands for count/num troops (first count%num sub-units
    carry one extra troop).  Destroyed sub-units are battle casualties; they
    are split dead/wounded/lightly wounded by REPORT_CASUALTY_SPLIT, and kill
    counts are the victim sub-unit troop weights attributed through the
    engine's kill_events (estimated report projection, engine outcome exact).

    ``skill_changes`` (from supremacy_report_skill_changes or explicit
    effects) is {"atk": [effect...], "def": [...]}; each effect changes the
    dead/wound/minor buckets (reduce/increase/convert with basis points) and
    emits signed battle_soldier_skill_change_info entries at side scope
    (battle_side.skill_change_infos) or detail scope
    (battle_soldier_detail.skill_change_infos).  Soldier speciality/senior/
    fire-crystal skills from real soldier star config are added to statistics
    as active markers (count=1, value=0) so the client renders them.
    """
    point = point or {"x": 1, "y": 1}
    units = {}
    for u in (result.get("units") or []):
        if isinstance(u, dict):
            units[_int(u.get("index"))] = u
    kill_events = []
    for ev in (result.get("kill_events") or []):
        try:
            kill_events.append((int(ev[0]), int(ev[1])))
        except Exception:
            continue
    hcfg_all = BE.get_config().heroes

    def collect(flat_key, base_team, meta):
        fs = flat.get(flat_key) or {}
        slots_meta = meta.get("slots") or {}
        rows = []
        for s in range(1, 6):
            ent = fs.get(str(s))
            if not isinstance(ent, dict) or not ent.get("hero"):
                continue
            team = base_team + s - 1
            hcid = _int((ent.get("hero") or {}).get("cid"))
            hcfg = hcfg_all.get(str(hcid)) or {}
            army_hero = _int(hcfg.get("leader_type"), 1) or 1
            if army_hero not in (1, 2, 3):
                army_hero = 1
            sm = slots_meta.get(str(s)) or {}
            cnt = _int(sm.get("count"))
            army = _int(sm.get("army")) or army_hero
            if army not in (1, 2, 3):
                army = army_hero
            sol = ent.get("soldier")
            weights = {}
            if isinstance(sol, dict) and cnt > 0:
                num = max(1, min(10, _int(sol.get("num")) or 10))
                base_w, rem = divmod(cnt, num)
                for j in range(1, num + 1):
                    weights[j + 1] = base_w + (1 if j <= rem else 0)
            rows.append({"slot": s, "team": team, "army": army, "count": cnt,
                         "weights": weights})
        return rows

    atk_rows = collect("me", 1, atk_meta)
    def_rows = collect("enemy", 6, def_meta)
    skill_stats = result.get("skill_stats") or {}
    buff_stats = result.get("buff_stats") or {}

    def _statistics_for(flat_key, armies, meta):
        d = skill_stats.get(flat_key) or {}
        stats_map: dict[int, dict] = {}
        for sid_k in sorted(d.keys(), key=lambda x: _int(x)):
            v = d[sid_k] or {}
            cnt = _int(v.get("count"))
            val = _int(v.get("value"))
            if cnt <= 0 and val <= 0:
                continue
            stats_map[_int(sid_k)] = {"count": cnt, "value": val}
        # Soldier speciality / senior / fire-crystal skills: the client's
        # MailBattleDetailSkillInfoItem only lists them when their skill id
        # exists in statistics (count > 0).  Real ids/levels come from the
        # soldier star config; the client battle engine has no SLG passive
        # skill simulation, so count=1 is an active marker (estimated value 0).
        sids = meta.get("soldier_ids") or {}
        for army in armies or []:
            sd = sids.get(str(army)) or {}
            sid = _int(sd.get("id"))
            if sid <= 0:
                continue
            star = _int(sd.get("star"))
            for raw_skill, _lv in soldier_speciality_skills(sid, star):
                rs = real_skill_id(raw_skill)
                if rs <= 0 or rs in stats_map:
                    continue
                stats_map[rs] = {"count": SOLDIER_SKILL_ACTIVE_COUNT, "value": 0}
        if not stats_map:
            return []
        rows_s = [{"skillid": sid, "stat": stats_map[sid]}
                  for sid in sorted(stats_map)]
        return [{"stat_type": 1, "map": rows_s}]

    def _battle_buff_for(flat_key):
        d = buff_stats.get(flat_key) or {}
        out_b = []
        for st_k in sorted(d.keys(), key=lambda x: _int(x)):
            st = _int(st_k)
            if st not in (1, 2, 3):
                continue
            bl = []
            for bid_k, lv in (d[st_k] or {}).items():
                bid = _int(bid_k)
                if bid > 0:
                    bl.append({"id": bid, "lv": _int(lv)})
            bl.sort(key=lambda b: b["id"])
            if bl:
                out_b.append({"soldier_type": st, "buffs": bl})
        return out_b
    team_side = {}
    team_weights = {}
    for r in atk_rows:
        team_side[r["team"]] = "atk"
        if r["weights"]:
            team_weights[r["team"]] = r["weights"]
    for r in def_rows:
        team_side[r["team"]] = "def"
        if r["weights"]:
            team_weights[r["team"]] = r["weights"]

    kills_by_team: dict[int, int] = {}
    for killer, victim in kill_events:
        kt, vt = killer // 100, victim // 100
        ks, vs = team_side.get(kt), team_side.get(vt)
        if ks is None or vs is None or ks == vs:
            continue
        w = (team_weights.get(vt) or {}).get(victim % 100)
        if not w:
            continue  # hero victim: hero defeat is not a troop kill
        kills_by_team[kt] = kills_by_team.get(kt, 0) + int(w)

    def build_side(rows, meta, flat_key):
        side_key = "atk" if flat_key == "me" else "def"
        eff_all = (skill_changes or {}).get(side_key) or []
        if not isinstance(eff_all, list):
            eff_all = []
        side_effects = [e for e in eff_all if isinstance(e, dict)
                        and str(e.get("scope") or "side") == "side"]
        detail_effects = [e for e in eff_all if isinstance(e, dict)
                          and str(e.get("scope") or "side") == "detail"]
        groups: dict[int, dict] = {}
        member_loss_power = 0
        for r in rows:
            team, army, cnt, weights = r["team"], r["army"], r["count"], r["weights"]
            kills = int(kills_by_team.get(team, 0))
            hu = units.get(team * 100 + 1)
            if hu is not None and float(hu.get("hp") or 0) <= 0:
                member_loss_power += _unit_power(hu, 3)
            g = groups.get(army)
            if weights or kills > 0:
                if g is None:
                    g = groups[army] = {"count": 0, "kills": 0, "cas": 0, "power": 0}
                g["kills"] += kills
            if not weights:
                continue
            dead_troops = 0
            power_total = 0
            for pos, w in weights.items():
                u = units.get(team * 100 + pos)
                hp = 0.0 if u is None else float(u.get("hp") or 0)
                if hp <= 0:
                    dead_troops += int(w)
                if u is not None:
                    power_total += _unit_power(u, 2)
            g["count"] += int(cnt)
            g["cas"] += dead_troops
            g["power"] += power_total

        formation = []
        ov = {"count": 0, "kill_count": 0, "dead_count": 0, "wound_count": 0,
              "minor_wound_count": 0, "point": dict(point), "loss_power": 0}
        side_changes: dict = {}
        for army in sorted(groups.keys()):
            g = groups[army]
            sd = (meta.get("soldier_ids") or {}).get(str(army)) or {}
            dead, wound, minor = _split_casualties(g["cas"])
            buckets = {"dead_count": dead, "wound_count": wound,
                       "minor_wound_count": minor}
            sc = _apply_report_effects(buckets, g["count"], side_effects)
            _merge_skill_changes(side_changes, sc)
            dc = _apply_report_effects(buckets, g["count"], detail_effects)
            dead = _int(buckets.get("dead_count"))
            wound = _int(buckets.get("wound_count"))
            minor = _int(buckets.get("minor_wound_count"))
            loss_power = 0
            if g["count"] > 0 and g["cas"] > 0:
                loss_power = int(round(g["power"] * g["cas"] / float(g["count"])))
            detail = {
                "id": _int(sd.get("id")), "star": _int(sd.get("star")),
                "count": int(g["count"]), "kill_count": int(g["kills"]),
                "dead_count": dead, "wound_count": wound,
                "minor_wound_count": minor, "loss_power": loss_power,
                "skill_change_infos": format_skill_change_infos(dc),
            }
            formation.append({"soldier_type": army, "detail": [detail]})
            ov["count"] += int(g["count"])
            ov["kill_count"] += int(g["kills"])
            ov["dead_count"] += dead
            ov["wound_count"] += wound
            ov["minor_wound_count"] += minor
            ov["loss_power"] += loss_power
        ov["loss_power"] += int(member_loss_power)
        member = {
            "id": _int(meta.get("member_id")),
            "playerinfo": meta.get("player") or {},
            "formation": formation,
            "hero_list": meta.get("heroes") or [],
            "equipment_info": meta.get("equipment_info") or [],
            "loss_power": int(ov["loss_power"]),
            "expert_list": meta.get("experts") or [],
            "ext_soldier_skills": meta.get("ext_soldier_skills") or [],
        }
        armies = [a for a in sorted(groups.keys())
                  if _int(groups[a].get("count")) > 0]
        stats_out = _statistics_for(flat_key, armies, meta)
        if not stats_out:
            stats_out = meta.get("statistics") or []
        buffs_out = _battle_buff_for(flat_key)
        if not buffs_out:
            buffs_out = meta.get("battle_buff") or []
        side_change_list = format_skill_change_infos(side_changes)
        if not side_change_list:
            side_change_list = meta.get("skill_change_infos") or []
        side = {
            "formations": [member],
            "buff": meta.get("buff") or [],
            "buff_provider_idx": _int(meta.get("buff_provider_idx"), 1) or 1,
            "statistics": stats_out,
            "skill_change_infos": side_change_list,
            "battle_buff": buffs_out,
        }
        return side, ov

    atk_side, atk_ov = build_side(atk_rows, atk_meta, "me")
    def_side, def_ov = build_side(def_rows, def_meta, "enemy")
    return {
        "overview": {
            "result": 1 if atk_won else 2,
            "kid": _int(kid),
            "atk": atk_ov,
            "def": def_ov,
            "point": dict(point),
        },
        "result_data": {
            "battletype": _int(battletype),
            "randomseed": _int(seed),
            "atk": atk_side,
            "def": def_side,
        },
    }
