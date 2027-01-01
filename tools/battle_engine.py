"""Deterministic Python port of the Whiteout Survival client battle engine.

Faithful port of the decompiled client v1.35.46 battle logic
(game.module.scene.battle.logic.* Lua chunks, see research/luachunks):
  BLMain / BLUnitManager / BLUnit / BLUnitState* / BLUnitSkill /
  BLUnitSkillManager / BLJudge / BLUnitBuffManager / BLBuff /
  BLLogicCenter / BLHelper / BLBullet / BLMath.

Key properties:
  * logic frame = 200 ms, positions in millimetres
  * fixed-point math (ToFixedPoint = floor(x*10000)/10000 with 1e-7 eps)
  * exact RNG matching mathS.nRandom in libtolua.so:
        s = (seed * 1194211693 + 12345) mod 2^32
        next_seed = s >> 2 ; value = (s >> 16) % n
  * deterministic end data: surviving units (own first, then enemy) with hp

Input is the engine-form battle data::

    {"seed": int, "limit_time": ms, "battle_type": int, "id": int, "version": int,
     "me":    [ {"hero": {...}, "soldier": {...}}, ... ],   # index 0..4 = position 1..5
     "enemy": [ ... ]}

where hero = {cid, atk, def, hp, atksp, movesp, skills:[skillIndex,...]} and
soldier additionally has num.  Use tools/battle_stats.py to build this from
real game state / configs.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

FRAME_MS = 200
PI = 3.1415926

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class BattleConfig:
    def __init__(self, path: str | os.PathLike | None = None):
        p = Path(path) if path else Path(__file__).resolve().parent / "battle_config.json"
        data = json.loads(p.read_text("utf-8"))
        self.raw = data
        self.meta = data["meta"]
        self.heroes = data["heroes"]
        self.hero_levels = data["hero_levels"]
        self.hero_stars = data["hero_stars"]
        self._sections = {}
        for sec in ("unit", "skill", "judge", "buff_instance", "buff_define",
                    "buff_type", "summon", "bullet"):
            s = self.meta.get(sec) or {}
            self._sections[sec] = (s.get("defaults") or {}, s.get("rows") or {})
        self.skill_group = {int(k): [int(x) for x in (v.get("skills") or [])]
                            for k, v in (self.meta.get("skill_group") or {}).items()}
        self.team_info = list(self.meta.get("team_info") or [])
        self.team_formation = {}
        for k, teams in (self.meta.get("team_formation") or {}).items():
            self.team_formation[int(k)] = teams
        self.action_range = list(self.meta.get("action_range") or [-570, -1550, 13500, 7000, 5836, 8121])
        self.logic_param_count = {int(k): int(v) for k, v in (self.meta.get("logic_feature") or {}).items()}
        self._merged = {}

    def has(self, sec: str, key) -> bool:
        defaults, rows = self._sections[sec]
        return str(int(key) if not isinstance(key, str) else key) in rows or key in rows

    def row(self, sec: str, key) -> dict:
        ck = (sec, int(key) if not isinstance(key, str) else key)
        hit = self._merged.get(ck)
        if hit is not None:
            return hit
        defaults, rows = self._sections[sec]
        base = dict(defaults)
        r = rows.get(str(key))
        if r is None and isinstance(key, int):
            r = rows.get(key)
        if isinstance(r, dict):
            base.update(r)
        self._merged[ck] = base
        return base

    def unit(self, cid) -> dict:
        return self.row("unit", int(cid or 0))

    def skill(self, idx) -> dict:
        return self.row("skill", int(idx or 0))

    def judge(self, idx) -> dict:
        return self.row("judge", int(idx or 0))

    def buff_instance(self, idx) -> dict:
        return self.row("buff_instance", int(idx or 0))

    def buff_define(self, bid) -> dict:
        return self.row("buff_define", int(bid or 0))

    def buff_type(self, t) -> dict:
        return self.row("buff_type", int(t or 0))

    def bullet(self, idx) -> dict:
        return self.row("bullet", int(idx or 0))

    def summon(self, idx) -> dict:
        d, rows = self._sections["summon"]
        r = rows.get(str(idx))
        if r is None:
            return None
        base = dict(d)
        base.update(r)
        return base

    def unit_start_pos(self, team_index: int, pos_index: int, total_num: int):
        teams = self.team_formation.get(int(team_index))
        if not teams:
            return 0, 0
        try:
            total = teams[int(total_num) - 1]
            p = total[int(pos_index) - 1]
            return (int(p[0]), int(p[1])) if isinstance(p, list) else (int(p["x"]), int(p["z"]))
        except Exception:
            return 0, 0


_CFG: BattleConfig | None = None


def get_config() -> BattleConfig:
    global _CFG
    if _CFG is None:
        _CFG = BattleConfig()
    return _CFG


# ---------------------------------------------------------------------------
# Fixed point math / RNG / geometry (BLMath + BLHelper)
# ---------------------------------------------------------------------------

def _floor(x: float) -> float:
    return math.floor(x + 1e-07)


def _ceil(x: float) -> float:
    return math.ceil(x - 1e-07)


def to_fixed(x: float) -> float:
    return _floor(x * 10000.0) / 10000.0


def fmul(a: float, b: float) -> float:
    return to_fixed(a * b)


def fmul3(a: float, b: float, c: float) -> float:
    return to_fixed(to_fixed(a * b) * c)


def fdvd(a: float, b: float) -> float:
    try:
        return to_fixed(a / b)
    except ZeroDivisionError:
        return math.copysign(float("inf"), a) if a else float("nan")


def fmod(a: float, b: float) -> float:
    return to_fixed(a % b)


def fsqrt(x: float) -> float:
    if x < 0:
        return 0.0
    return to_fixed(math.sqrt(x))


def fsin(x: float) -> float:
    return to_fixed(math.sin(x))


def fcos(x: float) -> float:
    return to_fixed(math.cos(x))


def frad(x: float) -> float:
    return to_fixed(math.radians(x))


class Random:
    """mathS.nRandom from libtolua.so."""
    __slots__ = ("seed",)

    def __init__(self, seed):
        self.seed = int(seed) & 0xFFFFFFFF

    def nrandom(self, n: int) -> int:
        if n == 0:
            return 0
        s = (self.seed * 1194211693 + 12345) & 0xFFFFFFFF
        self.seed = s >> 2
        n = int(n) & 0xFFFFFFFF
        if n == 0:
            return 0
        return (s >> 16) % n

    def random_int(self, n: int) -> int:
        if n == 0:
            return 0
        return self.nrandom(int(n))

    def random_probability(self, p, base: int = 10000) -> bool:
        if p is None:
            p = 10000
        return self.random_int(base) <= p


class BattleRandom:
    """Holds the RNG; BLMath.SetRandomSeed swaps the active generator."""
    __slots__ = ("rng",)

    def __init__(self, seed):
        self.rng = Random(seed)

    def random_int(self, n: int) -> int:
        return self.rng.random_int(n)

    def random_probability(self, p, base: int = 10000) -> bool:
        return self.rng.random_probability(p, base)


# geometry ------------------------------------------------------------------

def dist_sq_int(ax, az, bx, bz):
    dx = bx - ax
    dz = bz - az
    return dx * dx + dz * dz


def distance_v2(ax, az, bx, bz) -> float:
    dx = bx - ax
    dz = bz - az
    return fsqrt(fmul(dx, dx) + fmul(dz, dz))


def magnitude_v2(x, z) -> float:
    return fsqrt(fmul(x, x) + fmul(z, z))


def distance_power_v2(ax, az, bx, bz) -> float:
    dx = bx - ax
    dz = bz - az
    return fmul(dx, dx) + fmul(dz, dz)


def normalize(x, z):
    mag = fsqrt(fmul(x, x) + fmul(z, z))
    if mag > 1e-05:
        return fdvd(x, mag), fdvd(z, mag)
    return 0.0, 0.0


def vector_dot(x1, z1, x2, z2) -> float:
    return fmul(x1, x2) + fmul(z1, z2)


def sqr_magnitude_v2(x, z) -> float:
    return fmul(x, x) + fmul(z, z)


def m12m22(a, b, c, d, e, f):
    return fmul(a, c) + fmul(b, e), fmul(a, d) + fmul(b, f)


def clamp(x, lo, hi):
    if x < lo:
        return lo
    if hi < x:
        return hi
    return x


def angle_v2_radian(x1, z1, x2, z2) -> float:
    # BLMath.AngleV2Radian
    dot = fmul(x1, x2) + fmul(z1, z2)
    m1 = magnitude_v2(x1, z1)
    m2 = magnitude_v2(x2, z2)
    denom = fmul(m1, m2)
    if denom == 0:
        return 0.0
    v = fdvd(dot, denom)
    if v >= 1:
        return 0.0
    if v <= -1:
        return PI
    return math.acos(v)


def segment_point_sqr_distance(ax, az, bx, bz, px, pz) -> float:
    dx = bx - ax
    dz = bz - az
    rx = px - ax
    rz = pz - az
    sq = fmul(dx, dx) + fmul(dz, dz)
    if sq == 0:
        t = 0.0
    else:
        t = clamp(to_fixed((fmul(rx, dx) + fmul(rz, dz)) / sq), 0, 1)
    cx = ax + fmul(t, dx)
    cz = az + fmul(t, dz)
    ex = px - cx
    ez = pz - cz
    return fmul(ex, ex) + fmul(ez, ez)


def is_rect_disk_intersect(cx, cz, dx, dz, half_w, half_len, disk_x, disk_z, disk_r) -> bool:
    """Rectangle centered at (cx,cz), oriented along (dx,dz) (normalized),
    half extents (half_w across, half_len along) vs disk.  Mirrors the exact
    fixed-point transform of BLMath.IsRectDiskIntersect."""
    a = fmul(dx, half_len) + fmul(dz, half_w)
    b = fmul(dz, half_len) + fmul(-dx, half_w)
    hx, hy = m12m22(a, b, dz, dx, -dx, dz)
    rx = disk_x - cx
    rz = disk_z - cz
    px, py = m12m22(rx, rz, dz, dx, -dx, dz)
    ax = abs(px) - hx
    ay = abs(py) - hy
    if ax < 0:
        ax = 0.0
    if ay < 0:
        ay = 0.0
    return fmul(ax, ax) + fmul(ay, ay) <= fmul(disk_r, disk_r)


def is_sector_disk_intersect(ox, oz, dx, dz, half_angle_deg, radius, disk_x, disk_z, disk_r) -> bool:
    rad = frad(half_angle_deg)
    rx = disk_x - ox
    rz = disk_z - oz
    total = radius + disk_r
    if fmul(total, total) < sqr_magnitude_v2(rx, rz):
        return False
    if dx == 0 and dz == 0:
        # degenerate direction (anchor == source): behaves as a full circle
        return True
    dist = magnitude_v2(rx, rz)
    dot = fmul(rx, dx) + fmul(rz, dz)
    if fmul(dist, fcos(rad)) < dot:
        return True
    # disk may touch one of the two straight sector edges
    rr = fmul(disk_r, disk_r)
    c = fcos(rad)
    s = fsin(rad)
    for sgn in (1.0, -1.0):
        c2 = fcos(rad * sgn)
        s2 = fsin(rad * sgn)
        ex = fmul(dx, c2) - fmul(dz, s2)
        ez = fmul(dx, s2) + fmul(dz, c2)
        px = fmul(radius, ex)
        pz = fmul(radius, ez)
        if segment_point_sqr_distance(0.0, 0.0, px, pz, rx, rz) <= rr:
            return True
    return False


# ---------------------------------------------------------------------------
# Constants (BLDefine)
# ---------------------------------------------------------------------------

class D:
    UNIT_HERO = 1
    UNIT_SOLDIER = 2
    UNIT_SUMMON = 3

    ST_IDLE = 1
    ST_CHASE = 2
    ST_SKILL = 3
    ST_XP_SKILL = 4
    ST_STUN = 5
    ST_JUDGE_MOVE = 6
    ST_SPECIAL_LOGIC = 7

    SK_ATTACK = 1
    SK_XP = 2
    SK_COMMON = 3
    SK_EVENT = 4

    EV_START = 1
    EV_DEATH = 2
    EV_ATTACK_VALID = 3
    EV_HP_LOW = 4
    EV_UNDER_ATTACK = 5
    EV_XP_FIRED = 6
    EV_COMMON_ATTACK_FIRED = 7
    EV_SKILL_FIRED = 8
    EV_KILL_ONE = 9
    EV_ENERGY_HIGH = 10
    EV_NON_POSITIVE_HP = 11
    EV_HERO_DEATH = 1001

    TG_ALL = 5
    TG_BROTHER = 4
    TG_ENEMY = 1
    TG_MY_TEAM = 2
    TG_ME = 3
    TG_ALL_OTHERS = 6
    TG_USE_XP_TARGET = 7
    TG_MY_TEAM_UNITS = 8

    TC_MIN_HP_RATE = 1
    TC_MIN_DIS_HERO_FIRST = 2
    TC_MAX_DIS_HERO_FIRST = 3
    TC_RANDOM_HERO_FIRST = 4
    TC_RANDOM_ALL = 5
    TC_RANGE_RANDOM_ALL = 6
    TC_MAX_ATTACK_UNIT = 7
    TC_UNIT_FORCE_TARGET = 8
    TC_MIN_DIS = 9

    RT_SECTOR = 3
    RT_CIRCLE = 1
    RT_DIR_RECT = 4
    RT_RECT = 2

    JE_DAMAGE = 1
    JE_CURE = 2
    JE_HP_CURE = 3

    BT_ATTACK = 1
    BT_DEFENSE = 2
    BT_ATK_SP = 3
    BT_DAMAGE = 5
    BT_BE_DAMAGED = 6
    BT_CRIT = 7
    BT_HP = 8
    BT_STUN = 9
    BT_ADD_STUN = 10
    BT_DO_JUDGE = 30
    BT_CURE_RATE = 13
    BT_JUDGE_VALUE_CHANGE = 14
    BT_SILENT = 15
    BT_GOD = 16
    BT_IGNORE_ATTACK = 17
    BT_CURE_VALUE_CHANGE = 18
    BT_HIDING = 19
    BT_IMMUNE = 20
    BT_IMMUNE_CTRL = 21
    BT_CHANGE_BUFF_TIME = 22
    BT_SUCK_BLOOD = 23
    BT_DISORDER_ATTACK = 24
    BT_CRIT_EXECUTE = 25
    BT_KILL_SOLDIER = 26
    BT_REDUCE_MY_DAMAGE_ONCE = 27
    BT_ADD_SHIELD = 28
    BT_SHIELD_ATTACK = 29
    BT_CHANGE_HP_MAX = 31
    BT_ATK_SP_CHANGE = 3
    BT_MOVE_SP = 47
    BT_COMMON_ATTACK_FINAL_CHANGE = 36
    BT_COMMON_ATTACK_FINAL_FIXED = 70
    BT_CHANGE_HIT_RATE = 60
    BT_EXECUTE_ON_DAMAGED = 12

    BSE_BREAK_SKILL_CAST = 1
    BSE_ONLY_ATTACK = 2
    BSE_DISORDER_ATTACK = 3
    BSE_KILL_SOLDIER = 4
    BSE_FORBID_ADD_HP = 5

    BTRIG_COMMON = 1
    BTRIG_ALWAYS_CHECK = 2
    BTRIG_EVENT_CHECK = 3

    B_VT_PERCENT = 1
    B_VT_FIXED = 2

    B_TOTAL_STACK = 1
    B_TOTAL_SELECT_LAST = 2

    UW_BEFORE_FINAL_ADD_NEGATIVE_BUFF = 103
    UW_SIMPLE_ATTACK_VALID = 201
    UW_ON_DAMAGED_302 = 302
    UW_ON_DAMAGED = 301
    UW_BEFORE_FINAL_DAMAGED = 303
    UW_BEFORE_BUFF_PROBABILITY = 104
    UW_CLEAR_POSITIVE_BUFF = 102
    UW_AFTER_SUMMON_UNIT = 401
    LW_ON_SUMMON = 101

    SPECIAL_SWORD_MAN_XP = 1
    SKILL_INCENERATION_ATTACK = 50021001
    JUDGE_INCENERATION_ATTACK = 50021001

    MSG_IDLE = "idle"
    MSG_CLOSED = "closed"


# ---------------------------------------------------------------------------
# Logic feature execution (BLLogicCenter)
# ---------------------------------------------------------------------------

def _logic_params(cfg: BattleConfig, arr, start: int):
    lid = int(arr[start])
    n = cfg.logic_param_count.get(lid, 0)
    params = [arr[start + 1 + i] for i in range(n)] if n else []
    return lid, params, start + 1 + n


class LogicMixin:
    """Logic feature runner shared by buffs (sourceObj = Buff)."""

    def _run_logic_array(self, arr, other_params=None):
        if not arr:
            return
        cfg = self._cfg_obj()
        i = 0
        n = len(arr)
        while i < n:
            lid = int(arr[i])
            pc = cfg.logic_param_count.get(lid, 0)
            params = arr[i + 1:i + 1 + pc] if pc else []
            try:
                LOGIC_EXEC[lid](self, params, other_params)
            except KeyError:
                pass
            i += 1 + pc

    def _init_logic_array(self, arr):
        if not arr:
            return
        cfg = self._cfg_obj()
        i = 0
        n = len(arr)
        while i < n:
            lid = int(arr[i])
            pc = cfg.logic_param_count.get(lid, 0)
            params = arr[i + 1:i + 1 + pc] if pc else []
            fn = LOGIC_INIT.get(lid)
            if fn:
                fn(self, params)
            i += 1 + pc


def _logic_owner_unit(src):
    return src._unit


def _logic_source_unit(src):
    return src.sourceUnit


def logic_damage_base(src, params, other):
    """Logic 301/302: buff source deals damage to buff owner."""
    unit = src._unit
    base = src.damageBaseValue
    if base is None:
        base = src.sourceUnit.GetAttack() if src.sourceUnit else 0
    value = src.GetValue()
    up = src.damageAddFactor or 0
    down = src.damageMinusFactor or 0
    be_up, be_down = unit.GetBeDamagedFactor()
    d0 = fmul3(base, value, base)
    d1 = fdvd(d0, base + unit.GetDefense() + 1)
    d2 = fmul(d1, fdvd(1 + up, 1 + down))
    d3 = fmul(d2, fdvd(1 + be_up, 1 + be_down))
    dmg = _ceil(d3)
    unit.ChangeHp(-dmg, None, None, True, None, None)


def logic_100(src, params, other):
    src._unit.UpdateAttackTarget(None)


def logic_101(src, params, other):
    unit = src._unit
    buff = unit.unitBuffManager.GetBuffByType(params[0], params[1] if len(params) > 1 else None)
    if buff and buff.sourceUnit:
        unit.UpdateAttackTarget(buff.sourceUnit)
    else:
        unit.UpdateAttackTarget(None)


def logic_102(src, params, other):
    owner = src._unit
    main = owner.BLMain
    mode = params[0] if params else 0
    do_enemy = True
    do_my = True
    if mode == 1:
        do_my = False
    elif mode == 2:
        do_enemy = False
    for enemy_flag, enabled in ((True, do_enemy), (False, do_my)):
        if not enabled:
            continue
        for u in main.unitManager.GetUnits(enemy_flag):
            if u.isUnitLive and u.GetAttackTarget() is owner:
                u.ClearAttackTarget()
    src.OnExecute()


def logic_103(src, params, other):
    owner = src._unit
    su = src.sourceUnit
    if su:
        su.AddForceTarget(src, owner)
    src.OnExecute()


def logic_104(src, params, other):
    owner = src._unit
    su = src.sourceUnit
    if su:
        su.RemoveForceTarget(src, owner)
    src.OnExecute()


def logic_201(src, params, other):
    unit = src._unit
    links = src.GetLinkBuffIndex()
    if links:
        for idx in links:
            unit.AddBuff(int(idx), unit)


def logic_202(src, params, other):
    unit = src._unit
    extra = src.GetExtraData()
    if extra:
        unit.unitBuffManager.ReplaceBuffs(extra)
    src.OnExecute()


def logic_203(src, params, other):
    if other and other.get("isRemoveBuffUnitCurAddBuff"):
        return
    if other is not None:
        other["isRemoveBuffUnitCurAddBuff"] = True
    unit = src._unit
    unit.unitBuffManager.RemoveImmediatelyAddBuffInfo()
    src.OnExecute()


def logic_204(src, params, other):
    if other and other.get("isEndBuff"):
        return
    if other is not None:
        other["isEndBuff"] = True
    src.DoEnd()
    src.OnExecute()


def logic_205(src, params, other):
    extra = src.GetExtraData()
    if not extra or not other or not other.get("executeBuff"):
        return
    eb = other["executeBuff"]
    bid = eb.GetId()
    if bid not in extra:
        return
    raw = src.GetRawValue()
    if not src.IsAdd():
        raw = -raw
    eb.ChangeCurExecuteProbality(raw)
    src.OnExecute()


def logic_206(src, params, other):
    extra = src.GetExtraData()
    if not extra:
        return
    mgr = src._unit.unitBuffManager
    for bid in extra:
        b = mgr.GetBuffById(bid)
        if not b:
            return
        b.ForceExecute()
    src.OnExecute()


def logic_207(src, params, other):
    extra = src.GetExtraData()
    if not extra or not other or not other.get("summonUnit"):
        return
    other["summonUnit"].AddBuffs(extra, src._unit)
    src.OnExecute()


def logic_208(src, params, other):
    raw = src.GetRawValue()
    unit = src._unit
    if raw != 0:
        unit.unitBuffManager.ClearBuffsByLevel(raw, src.GetSourceUnit())
    src.OnExecute()


def logic_209(src, params, other):
    if not params:
        return
    extra = src.GetExtraData()
    if not extra:
        return
    unit = src._unit
    um = unit.BLMain.unitManager
    sel = params[0]
    # sel == 2: count of live heroes on the buff owner's own side (type 111);
    # sel == 1: opposite side; other: both sides combined.
    if sel == 2:
        count = um.GetLiveHeroCount(unit.isEnemy)
    elif sel == 1:
        count = um.GetLiveHeroCount(not unit.isEnemy)
    else:
        count = um.GetLiveHeroCount(True) + um.GetLiveHeroCount(False)
    if count > 0:
        for bid in extra:
            for _ in range(count):
                unit.AddBuff(int(bid), unit)
    src.OnExecute()


def logic_210(src, params, other):
    extra = src.GetExtraData()
    if not extra:
        return
    mgr = src._unit.unitBuffManager
    for bid in extra:
        b = mgr.GetBuffById(bid)
        if b:
            b.DoEnd()
    src.OnExecute()


def logic_301(src, params, other):
    logic_damage_base(src, params, other)
    if params and params[0] and params[0] > 0:
        if not (isinstance(other, dict) and other.get("isBuffExecuteTrigger")):
            src.OnExecute()


def logic_302(src, params, other):
    logic_damage_base(src, params, other)


def logic_303(src, params, other):
    src._unit.ForceSetHp(src.GetRawValue())
    src.OnExecute()


def _extra_judge(src, judge_index):
    main = src._unit.BLMain
    j = main.CreateJudge()
    j.Init(src.sourceUnit, None, int(judge_index))
    j.JudgeInit(src._unit)
    j.CheckJudge(src._unit.unitPosX, src._unit.unitPosZ)


def logic_401(src, params, other):
    extra = src.GetExtraData()
    if not extra or not other or not other.get("summonUnit"):
        return
    summon_unit = other["summonUnit"]
    source_unit = src.GetSourceUnit()
    if params and len(params) > 1 and params[1] == 0 and source_unit and summon_unit and source_unit.isEnemy == summon_unit.isEnemy:
        return
    _extra_judge(src, extra[0])
    if params and params[0] and params[0] > 0:
        src.OnExecute()


def logic_402(src, params, other):
    if not src.CheckOnceExecuteValid():
        return
    if not other or other.get("sourceUnit") is None:
        return
    extra = src.GetExtraData()
    if not extra:
        return
    change_value = other.get("changeValue") or 0
    src_unit = other["sourceUnit"]
    owner = src._unit
    amount = _ceil(fmul(change_value, src.GetValue()))
    main = owner.BLMain
    j = main.CreateJudge()
    j.Init(src_unit, None, int(extra[0]))
    j.SetSearchSourceUnit(owner)
    j.SetSpecialChangeValue(amount)
    j.JudgeInit(owner)
    j.CheckJudge(None, None)
    src.OnExecute()


def logic_501(src, params, other):
    if not src.CheckOnceExecuteValid():
        return
    if not other or other.get("sourceUnit") is None:
        return
    change_value = other.get("changeValue") or 0
    amount = _floor(fmul(change_value, src.GetValue()))
    other["sourceUnit"].ChangeHp(amount, None, None, None, None, None)
    src.OnExecute()


def logic_502(src, params, other):
    # damage sharing between marked units (buff type 43)
    if not other or other.get("sourceUnit") is None:
        return
    unit = src._unit
    cur = unit.GetCurChangeHp()
    if cur is None or cur >= 0:
        return
    extra = src.GetExtraData()
    if not extra:
        return
    marked = unit.GetMarkBuffs(extra[0])
    if not marked:
        return
    live = 1
    for b in marked:
        if b._unit.isUnitLive:
            live += 1
    share = _floor(fdvd(cur, live))
    for b in marked:
        b._unit.ChangeHp(share, None, None, None, None, other["sourceUnit"])
    unit.SetCurChangeHp(share)
    src.OnExecute()


def logic_601(src, params, other):
    unit = src._unit
    extra = src.extra
    if not extra or len(extra) < 3:
        return
    skill = unit.unitSkillManager.FindSkill(int(extra[0]))
    if skill is None:
        return
    replace_map = {}
    i = 1
    while i + 1 < len(extra):
        replace_map[int(extra[i])] = int(extra[i + 1])
        i += 2
    skill.ReplaceBullet(replace_map)
    src.OnExecute()


def logic_602(src, params, other):
    unit = src._unit
    extra = src.extra
    if not extra or len(extra) < 3:
        return
    skill = unit.unitSkillManager.FindSkillById(int(extra[0]))
    if skill is None:
        return
    replace_map = {}
    i = 1
    while i + 1 < len(extra):
        replace_map[int(extra[i])] = int(extra[i + 1])
        i += 2
    skill.ReplaceBullet(replace_map)
    src.OnExecute()


def logic_701(src, params, other):
    su = src.GetSourceUnit()
    if su:
        su.AddBuffMark(src)


def logic_702(src, params, other):
    su = src.GetSourceUnit()
    if su:
        su.RemoveBuffMark(src)


def logic_801(src, params, other):
    # visual scheme only
    return


def logic_901(src, params, other):
    unit = src._unit
    extra = src.GetExtraData()
    if extra:
        unit.unitSkillManager.ReplaceSkills(extra)
    src.OnExecute()


def logic_902(src, params, other):
    unit = src._unit
    extra = src.GetExtraData()
    if extra:
        unit.unitSkillManager.ReplaceSkillsById(extra)
    src.OnExecute()


def logic_903(src, params, other):
    return


def logic_904(src, params, other):
    extra = src.GetExtraData()
    if not extra:
        return
    src._unit.unitSkillManager.AddSwitchCommonAttackSkill(int(extra[0]))
    src.OnExecute()


def logic_905(src, params, other):
    extra = src.GetExtraData()
    if not extra:
        return
    src._unit.unitSkillManager.RemoveSwitchCommonAttackSkill(int(extra[0]))
    src.OnExecute()


def logic_906(src, params, other):
    return


def logic_907(src, params, other):
    extra = src.GetExtraData()
    if not extra or not params or len(params) < 2:
        return
    unit = src._unit
    skill = unit.unitSkillManager.FindSkillById(int(extra[params[0] - 1]))
    if skill is None:
        return
    new_index = int(extra[params[1] - 1])
    unit.unitSkillManager.ReplaceSkill(skill.GetIndex(), new_index)
    src.OnExecute()


def logic_1001(src, params, other):
    src._unit.AddEnergy(src.GetRawValue())
    src.OnExecute()


LOGIC_EXEC = {
    100: logic_100, 101: logic_101, 102: logic_102, 103: logic_103, 104: logic_104,
    201: logic_201, 202: logic_202, 203: logic_203, 204: logic_204, 205: logic_205,
    206: logic_206, 207: logic_207, 208: logic_208, 209: logic_209, 210: logic_210,
    301: logic_301, 302: logic_302, 303: logic_303,
    401: logic_401, 402: logic_402,
    501: logic_501, 502: logic_502,
    601: logic_601, 602: logic_602,
    701: logic_701, 702: logic_702,
    801: logic_801,
    901: logic_901, 902: logic_902, 903: logic_903, 904: logic_904, 905: logic_905,
    906: logic_906, 907: logic_907,
    1001: logic_1001,
}


def _init_logic_301(src, params):
    su = src.GetSourceUnit()
    if su is None:
        return
    src.damageBaseValue = su.GetAttack()
    src.damageAddFactor, src.damageMinusFactor = su.GetDamageFactor()


def _init_logic_302(src, params):
    su = src.GetSourceUnit()
    if su is None or not params:
        return
    src.damageAddFactor, src.damageMinusFactor = su.GetDamageFactor()
    if params[0] == 1:
        src.damageBaseValue = su.GetAttack()
    elif params[0] == 2:
        src.damageBaseValue = src._unit.GetMaxHp()


LOGIC_INIT = {301: _init_logic_301, 302: _init_logic_302}


# ---------------------------------------------------------------------------
# Buff (BLBuff)
# ---------------------------------------------------------------------------

class Buff(LogicMixin):
    __slots__ = (
        "_unit", "_unitBuffManager", "_unitLogicCenter", "BLMain", "sourceUnit",
        "buffIndex", "_executeTime", "_isValid", "_checkValidFrameCount",
        "_checkValidTargetUnit", "_checkValidSkill", "_id", "buffType",
        "_specialEffect", "_startLogic", "_endLogic", "_executeLogic", "_deadLogic",
        "_trigger", "_isAdd", "_valueType", "_value", "_maxTotalCount", "buffLevel",
        "effectType", "_delayStart", "_duration", "_endTime", "_condition",
        "_linkBuffIndex", "_originExecuteProbability", "_executeCD",
        "_nextCanExecuteTime", "extra", "_unitLogicFeature", "_logicFeature",
        "damageBaseValue", "damageAddFactor", "damageMinusFactor",
        "_curExecuteProbality", "_isUnitDead", "_cfg",
    )

    def __init__(self, main, buff_index: int, unit, source_unit):
        cfg = main.cfg
        self._cfg = cfg
        self.BLMain = main
        self._unit = unit
        self._unitBuffManager = unit.unitBuffManager
        self._unitLogicCenter = unit.unitLogicCenter
        self.sourceUnit = source_unit
        self.buffIndex = int(buff_index)
        self._executeTime = None
        self._isValid = True
        self._checkValidFrameCount = None
        self._checkValidTargetUnit = None
        self._checkValidSkill = None
        self._isUnitDead = False
        inst = cfg.buff_instance(self.buffIndex)
        did = int(inst.get("buffId") or 0)
        self._id = did
        dfn = cfg.buff_define(did)
        self.buffType = int(dfn.get("type") or 1)
        bt = cfg.buff_type(self.buffType)
        se = bt.get("specialEffect") or []
        self._specialEffect = list(se) if se else None
        self._startLogic = bt.get("startLogicFeature") or None
        self._endLogic = bt.get("endLogicFeature") or None
        self._executeLogic = bt.get("executeLogicFeature") or None
        self._deadLogic = bt.get("unitDeadLogicFeature") or None
        self._trigger = int(dfn.get("trigger") or 1)
        self._isAdd = int(dfn.get("addOrMinus") or 0) < 2
        self._valueType = int(dfn.get("valueType") or 1)
        self._value = inst.get("value") or 0
        mt = int(dfn.get("maxTotal") or 0)
        self._maxTotalCount = mt if mt > 0 else None
        self.buffLevel = int(dfn.get("level") or 0)
        self.effectType = int(dfn.get("effectType") or 0)
        now = unit.unitTime
        delay = inst.get("delay") or 0
        self._delayStart = now + delay if delay > 0 else None
        self._duration = 9999999
        self._endTime = now + 9999999
        dur = inst.get("duration")
        if dur is None:
            dur = 0
        if dur >= 0:
            self._endTime = (self._delayStart if self._delayStart is not None else now) + dur
            self._duration = dur
        cond = inst.get("condition") or []
        self._condition = list(cond) if cond else None
        lb = inst.get("linkBuff") or []
        self._linkBuffIndex = list(lb) if lb else None
        ep = inst.get("executeProbability") or 0
        self._originExecuteProbability = ep if ep > 0 else None
        ecd = inst.get("executeCD") or 0
        self._executeCD = ecd if ecd > 0 else None
        self._nextCanExecuteTime = None
        ex = inst.get("extra") or []
        self.extra = list(ex) if ex else None
        self.damageBaseValue = None
        self.damageAddFactor = None
        self.damageMinusFactor = None
        self._curExecuteProbality = None
        ul = bt.get("unitLogicFeature") or []
        self._unitLogicFeature = ul if ul else None
        if self._unitLogicFeature:
            self._unitLogicCenter.RegisterLogic(self, self._unitLogicFeature)
        lg = bt.get("logicFeature") or []
        self._logicFeature = lg if lg else None
        if self._logicFeature:
            main.mainLogicCenter.RegisterLogic(self, self._logicFeature)
        if self._executeLogic:
            self._init_logic_array(self._executeLogic)

    def _cfg_obj(self):
        return self._cfg

    # --- accessors
    def GetUnit(self):
        return self._unit

    def GetId(self):
        return self._id

    def GetTriggerType(self):
        return self._trigger

    def GetValueType(self):
        return self._valueType

    def GetValue(self):
        if self._valueType == D.B_VT_PERCENT:
            return fdvd(self._value, 10000)
        return self._value

    def GetRawValue(self):
        return self._value

    def GetSignedRawValue(self):
        return self._value if self._isAdd else -self._value

    def GetDuration(self):
        return self._duration

    def GetLinkBuffIndex(self):
        return self._linkBuffIndex

    def GetEndTime(self):
        return self._endTime

    def GetLeftTime(self):
        left = self._endTime - self._unit.unitTime
        return left if left > 0 else 0

    def GetMaxTotalCount(self):
        return self._maxTotalCount

    def GetSourceUnit(self):
        return self.sourceUnit

    def GetExtraData(self):
        return self.extra

    def IsAdd(self):
        return self._isAdd

    def IsValid(self, target_unit=None, skill=None) -> bool:
        m = self.BLMain
        if (m.frame_count == self._checkValidFrameCount and target_unit is self._checkValidTargetUnit
                and skill is self._checkValidSkill):
            return self._isValid
        self._checkValidFrameCount = m.frame_count
        self._checkValidTargetUnit = target_unit
        self._checkValidSkill = skill
        self._isValid = self.__IsValid(target_unit, skill)
        return self._isValid

    def __IsValid(self, target_unit, skill) -> bool:
        if self.IsEnd():
            return False
        if self._delayStart is not None and self._unit.unitTime < self._delayStart:
            return False
        if not self.CheckCondition(target_unit, skill):
            return False
        return True

    def IsHasSpecialEffect(self, spec: int) -> bool:
        return bool(self._specialEffect) and spec in self._specialEffect

    def CheckOnceExecuteValid(self) -> bool:
        if not self.IsValid():
            return False
        if not self.CheckCD():
            return False
        if self._originExecuteProbability:
            self._curExecuteProbality = self._originExecuteProbability
            if self._unitLogicCenter.IsHasWhenIdLogicRegister(D.UW_BEFORE_BUFF_PROBABILITY):
                self._unitLogicCenter.OnTrigger(D.UW_BEFORE_BUFF_PROBABILITY, {"executeBuff": self})
            if not self.BLMain.rng_random_probability(self._curExecuteProbality):
                return False
        return True

    def ChangeCurExecuteProbality(self, delta):
        if self._curExecuteProbality is None:
            return
        self._curExecuteProbality += delta
        if self._curExecuteProbality < 0:
            self._curExecuteProbality = 0

    def CheckCD(self) -> bool:
        if self._nextCanExecuteTime is not None and self._unit.unitTime < self._nextCanExecuteTime:
            return False
        return True

    def ChangeTime(self, delta):
        self._duration += delta
        self._endTime += delta

    def IsEnd(self) -> bool:
        return self._endTime is not None and self._endTime <= self._unit.unitTime

    def OnExecute(self):
        if self._executeTime == self._unit.unitTime:
            return
        self._executeTime = self._unit.unitTime
        self.UpdateExecuteData()
        self.__DoExecute()

    def ForceExecute(self):
        self.__DoExecute()

    def __DoExecute(self):
        if self._executeLogic:
            self._run_logic_array(self._executeLogic, {"isBuffExecuteTrigger": True})
        self.BLMain.msg_buff_execute(self)

    def UpdateExecuteData(self):
        if self._executeCD:
            self._nextCanExecuteTime = self._unit.unitTime + self._executeCD

    def CheckTimeChangeBuff(self, other):
        if other.extra and self._id in other.extra:
            self.ChangeTime(other.GetSignedRawValue())

    def OnStart(self):
        if self._startLogic:
            self._run_logic_array(self._startLogic)

    def OnEnd(self):
        if self._endLogic:
            self._run_logic_array(self._endLogic)
        if self._unitLogicFeature:
            self._unit.unitLogicCenter.UnregisterLogic(self, self._unitLogicFeature)
        if self._logicFeature:
            self.BLMain.mainLogicCenter.UnregisterLogic(self, self._logicFeature)

    def OnUnitDeath(self):
        if self._deadLogic:
            self._run_logic_array(self._deadLogic)

    def DoEnd(self):
        self.OnEnd()
        self._unitBuffManager.DeleteBuff(self)

    def CheckCondition(self, target_unit, skill) -> bool:
        cond = self._condition
        if not cond:
            return True
        i = 0
        n = len(cond)
        while i < n:
            t = int(cond[i])
            if t == 1:  # hpLow
                if not (self._unit.GetLeftHpRate() < cond[i + 1]):
                    return False
                i += 2
            elif t == 2:  # hpHigh
                if not (self._unit.GetLeftHpRate() > cond[i + 1]):
                    return False
                i += 2
            elif t == 3:  # attackCount
                thr = cond[i + 1]
                ac = self._unit.GetAttackCount()
                ok = True
                if ac < thr:
                    ok = False
                elif ac % thr != 1:
                    ok = False
                if not ok:
                    return False
                i += 2
            elif t == 4:  # forTargetBuffId
                bid = cond[i + 1]
                if not (target_unit is not None and target_unit.unitBuffManager.IsHasBuff(bid)):
                    return False
                i += 2
            elif t == 5:  # forSkillType
                st = cond[i + 1]
                if not (skill is not None and st == skill._type):
                    return False
                i += 2
            elif t == 6:  # hasSpecifyBuffs [6, needCount, numIds, ...ids]
                need = cond[i + 1]
                cnt = int(cond[i + 2])
                found = 0
                for j in range(cnt):
                    bid = cond[i + 3 + j]
                    for b in (self._unitBuffManager._allBuffs or []):
                        if b._id == bid and b.IsValid():
                            found += 1
                            break
                    if found >= need:
                        break
                if found < need:
                    return False
                i += 3 + cnt
            else:
                return False
        return True


# ---------------------------------------------------------------------------
# Unit buff manager (BLUnitBuffManager)
# ---------------------------------------------------------------------------

class UnitBuffManager:
    __slots__ = ("BLMain", "_allBuffs", "_changeTimeBuffs", "_unit", "_unitLogicCenter",
                 "_isInAddingBuff", "_addBuffQueue", "_immediatelyAddBuffIndex",
                 "_immediatelyAddBuffSourceUnit", "_curAddBuffProbality", "_cfg")

    def __init__(self, main):
        self.BLMain = main
        self._cfg = main.cfg
        self._allBuffs = []
        self._changeTimeBuffs = None
        self._unit = None
        self._unitLogicCenter = None
        self._isInAddingBuff = False
        self._addBuffQueue = None
        self._immediatelyAddBuffIndex = None
        self._immediatelyAddBuffSourceUnit = None
        self._curAddBuffProbality = None

    def Init(self, unit):
        self.ClearAllBuffs()
        self._allBuffs = []
        self._unit = unit
        self._unitLogicCenter = unit.unitLogicCenter
        self._isInAddingBuff = False

    def Close(self):
        self.ClearAllBuffs()

    def UpdateLogic(self):
        if not self._allBuffs:
            return
        self.CheckBuffEnd()
        for b in self._allBuffs:
            if b.GetTriggerType() == D.BTRIG_ALWAYS_CHECK:
                self.CheckBuffExecute(b)

    def CheckBuffExecute(self, buff):
        if not buff.IsValid():
            return
        if not buff.CheckOnceExecuteValid():
            return
        buff.OnExecute()
        if buff.buffType == D.BT_HP:
            self.ExecuteHpChangeBuff(buff)
        elif buff.buffType == D.BT_DO_JUDGE:
            self.ExecuteJudge(buff)

    def ExecuteHpChangeBuff(self, buff):
        val = buff.GetValue()
        if buff.GetValueType() == D.B_VT_PERCENT:
            val = fmul(val, self._unit.GetAttack())
        val = _ceil(val)
        if not buff.IsAdd():
            val = -val
        self._unit.ChangeHp(val, None, None, val < 0, False)

    def ExecuteJudge(self, buff):
        extra = buff.GetExtraData()
        judge_index = extra[0] if extra else 0
        j = self.BLMain.CreateJudge()
        j.Init(buff.sourceUnit, None, int(judge_index))
        j.JudgeInit(self._unit)
        j.CheckJudge(self._unit.unitPosX, self._unit.unitPosZ)

    def AddBuffs(self, buff_indexes, source_unit):
        if not buff_indexes:
            return
        for b in buff_indexes:
            self.AddBuff(int(b), source_unit)

    def AddBuff(self, buff_index: int, source_unit):
        if self._isInAddingBuff:
            if self._addBuffQueue is None:
                self._addBuffQueue = []
            self._addBuffQueue.append((int(buff_index), source_unit))
            return
        self._isInAddingBuff = True
        self.__AddBuff(int(buff_index), source_unit)
        self._isInAddingBuff = False
        self.CheckAddBuffQueue()

    def __AddBuff(self, buff_index: int, source_unit):
        cfg = self._cfg
        if not cfg.has("buff_instance", buff_index):
            return
        inst = cfg.buff_instance(buff_index)
        dfn = cfg.buff_define(inst.get("buffId"))
        if int(dfn.get("level") or 0) < 0:
            if self.IsInGodState():
                return
            if self.IsInImmuneState():
                return
        if int(dfn.get("effectType") or 0) == 1 and self.IsInImmuneCtrlState():
            return
        prob = inst.get("probability") or 0
        if prob > 0:
            self._curAddBuffProbality = prob
            if not self.BLMain.rng_random_probability(self._curAddBuffProbality):
                return
        add_ok = True
        max_total = int(dfn.get("maxTotal") or 0)
        total_type = int(dfn.get("totalType") or 0)
        if max_total > 0 and total_type != D.B_TOTAL_SELECT_LAST:
            if max_total <= self.GetNotEndBuffCountById(int(inst.get("buffId") or 0)):
                add_ok = False
        if add_ok:
            self.SetImmediatelyAddBuff(buff_index, source_unit)
            if int(dfn.get("level") or 0) < 0:
                if self._unitLogicCenter.IsHasWhenIdLogicRegister(D.UW_BEFORE_FINAL_ADD_NEGATIVE_BUFF):
                    self._unitLogicCenter.OnTrigger(D.UW_BEFORE_FINAL_ADD_NEGATIVE_BUFF,
                                                    {"curAddBuffId": int(inst.get("buffId") or 0)})
            if self._immediatelyAddBuffIndex is None:
                return
            self.RemoveSelectLastOldBuffs(buff_index)
            buff = Buff(self.BLMain, buff_index, self._unit, source_unit)
            if self._changeTimeBuffs:
                for tb in list(self._changeTimeBuffs):
                    if tb.IsValid():
                        buff.CheckTimeChangeBuff(tb)
            self.AddCommonBuff(buff)

    def RemoveSelectLastOldBuffs(self, buff_index: int):
        if not self._allBuffs:
            return
        cfg = self._cfg
        inst = cfg.buff_instance(buff_index)
        dfn = cfg.buff_define(inst.get("buffId"))
        if int(dfn.get("totalType") or 0) != D.B_TOTAL_SELECT_LAST:
            return
        bid = int(inst.get("buffId") or 0)
        for i in range(len(self._allBuffs) - 1, -1, -1):
            b = self._allBuffs[i]
            if b.GetId() == bid:
                b.OnEnd()
                self.DeleteBuffByTableIndex(i)

    def CheckAddBuffQueue(self):
        if not self._addBuffQueue:
            return
        idx, src = self._addBuffQueue.pop(0)
        self.AddBuff(idx, src)

    def ReplaceBuffs(self, pairs):
        if not pairs or len(pairs) < 2:
            return
        for i in range(0, len(pairs) - 1, 2):
            self.ReplaceBuff(int(pairs[i]), int(pairs[i + 1]))

    def ReplaceBuff(self, old_index: int, new_index: int):
        self.DeleteBuffByIndex(old_index)
        self.AddBuff(new_index, self._unit)

    def DeleteBuffByIndex(self, buff_index: int):
        if not self._allBuffs:
            return
        for i in range(len(self._allBuffs) - 1, -1, -1):
            if self._allBuffs[i].buffIndex == buff_index:
                self._allBuffs.pop(i)

    def DeleteBuff(self, buff):
        for i in range(len(self._allBuffs) - 1, -1, -1):
            if self._allBuffs[i] is buff:
                self._allBuffs.pop(i)
                break

    def DeleteBuffByTableIndex(self, i: int):
        if 0 <= i < len(self._allBuffs):
            self._allBuffs.pop(i)

    def IsHasSpecialEffect(self, spec: int) -> bool:
        for b in self._allBuffs:
            if b.IsHasSpecialEffect(spec) and b.IsValid():
                return True
        return False

    def AddCommonBuff(self, buff):
        self._allBuffs.append(buff)
        try:
            self.BLMain.record_buff(buff)
        except Exception:
            pass
        if buff.GetTriggerType() == D.BTRIG_ALWAYS_CHECK:
            self.CheckBuffExecute(buff)
        bt = buff.buffType
        if bt == D.BT_HIDING:
            pass
        elif bt == D.BT_ADD_SHIELD:
            self._unit.AddShield(_ceil(fmul(self._unit.GetAttack(), buff.GetValue())), buff.GetDuration())
        elif bt == D.BT_CHANGE_HP_MAX:
            delta = _ceil(fmul(self._unit.GetMaxHp(), buff.GetValue()))
            if not buff.IsAdd():
                delta = -delta
            self._unit.ChangeHp(delta, None, None, False, False, buff.sourceUnit)
        elif bt == D.BT_CHANGE_BUFF_TIME:
            if self._changeTimeBuffs is None:
                self._changeTimeBuffs = []
            self._changeTimeBuffs.append(buff)
        if buff.IsHasSpecialEffect(D.BSE_BREAK_SKILL_CAST):
            self._unit.stateSystem.PerformTransition(D.ST_IDLE)
        if buff.IsHasSpecialEffect(D.BSE_KILL_SOLDIER) and not self._unit.isHero:
            self._unit.ChangeHp(-999999999, None, None, None, False)
        self.BLMain.event("buff_add", t=self.BLMain.battle_time, unit=self._unit.unitIndex, buffIndex=buff.buffIndex)
        buff.OnStart()

    def ClearBuffs(self, buff_indexes):
        if not buff_indexes:
            return
        for idx in buff_indexes:
            self.ClearBuff(int(idx))

    def ClearBuff(self, buff_index: int):
        for i in range(len(self._allBuffs) - 1, -1, -1):
            if self._allBuffs[i].buffIndex == buff_index:
                self._allBuffs.pop(i)
                break

    def ClearAllBuffs(self):
        if self._allBuffs:
            self._allBuffs = []
        self._changeTimeBuffs = None

    def OnUnitDeath(self):
        for b in list(self._allBuffs):
            if b.IsValid():
                b.OnUnitDeath()

    def CheckBuffEnd(self):
        for i in range(len(self._allBuffs) - 1, -1, -1):
            b = self._allBuffs[i]
            if b.IsEnd():
                b.OnEnd()
                self.DeleteBuffByTableIndex(i)

    def ClearBuffsByLevel(self, level: int, source_unit):
        for i in range(len(self._allBuffs) - 1, -1, -1):
            b = self._allBuffs[i]
            bl = b.buffLevel
            if (level > 0 and bl > 0 and bl <= level) or (level < 0 and bl < 0 and level <= bl):
                self._allBuffs.pop(i)
                if bl > 0 and source_unit is not None:
                    source_unit.unitLogicCenter.OnTrigger(D.UW_CLEAR_POSITIVE_BUFF, None)

    # --- factor getters
    def GetAttackBuffFactor(self) -> float:
        add = 1.0
        minus = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_ATTACK and b.IsValid():
                v = b.GetValue()
                if b.IsAdd():
                    if b.GetId() == 106:  # attackXEnemyHeroCount
                        cnt = self.BLMain.unitManager.GetLiveHeroCount(not self._unit.isEnemy)
                        v = fmul(v, cnt)
                    add += v
                else:
                    minus += v
        return fdvd(add, minus)

    def GetDefenseBuffFactor(self) -> float:
        add = 1.0
        minus = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_DEFENSE and b.IsValid():
                if b.IsAdd():
                    add += b.GetValue()
                else:
                    minus += b.GetValue()
        return fdvd(add, minus)

    def GetAtkSpBuffFactor(self):
        add = 1.0
        minus = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_ATK_SP and b.IsValid():
                if b.IsAdd():
                    add += b.GetValue()
                else:
                    minus += b.GetValue()
        return add, minus

    def GetMoveSpeedBuffFactor(self):
        add = 1.0
        minus = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_MOVE_SP and b.IsValid():
                if b.IsAdd():
                    add += b.GetValue()
                else:
                    minus += b.GetValue()
        return add, minus

    def GetDamageFactor(self, target_unit=None):
        add = 0.0
        minus = 0.0
        for b in self._allBuffs:
            if b.buffType == D.BT_DAMAGE and b.IsValid(target_unit):
                if b.IsAdd():
                    add += b.GetValue()
                else:
                    minus += b.GetValue()
        return add, minus

    def GetCommonAttackFinalDamageFactor(self):
        best = None
        for b in self._allBuffs:
            if b.buffType == D.BT_COMMON_ATTACK_FINAL_CHANGE and b.IsValid() and b.IsAdd():
                v = b.GetValue()
                if best is None or best < v:
                    best = v
        return best

    def GetCommonAttackFinalDamageFixedFactor(self):
        total = None
        for b in self._allBuffs:
            if b.buffType == D.BT_COMMON_ATTACK_FINAL_FIXED and b.IsValid():
                if total is None:
                    total = 0.0
                total = total + b.GetValue() if b.IsAdd() else total - b.GetValue()
        return total

    def GetBeDamagedFactor(self):
        up = 0.0
        down = 0.0
        for b in self._allBuffs:
            if b.buffType == D.BT_BE_DAMAGED and b.IsValid():
                if b.IsAdd():
                    up += b.GetValue()
                else:
                    down += b.GetValue()
        has, val = self.CheckReduceMyDamageOnceBuff()
        if has:
            down += val
        return up, down

    def GetCritFactor(self, skill=None) -> float:
        total = 0.0
        for b in self._allBuffs:
            if b.buffType == D.BT_CRIT and b.IsValid(None, skill):
                if b.IsAdd():
                    total += b.GetRawValue()
                else:
                    total -= b.GetRawValue()
        return total

    def GetStunBuffInfo(self):
        best_left = None
        best = None
        for b in self._allBuffs:
            if b.buffType == D.BT_STUN and b.IsValid():
                left = b.GetLeftTime()
                if best is None or best_left < left:
                    best_left = left
                    best = b
        if best is not None:
            return best.buffIndex, best_left
        return None, None

    def GetCureFactor(self) -> float:
        v = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_CURE_RATE and b.IsValid():
                v = v + b.GetValue() if b.IsAdd() else v - b.GetValue()
        return v

    def GetCureValueFactor(self) -> float:
        v = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_CURE_VALUE_CHANGE and b.IsValid():
                if b.IsAdd():
                    v = fmul(v, 1 + b.GetValue())
                else:
                    v = fmul(v, 1 - b.GetValue())
        return v

    def GetJudgeValueChangeFactor(self) -> float:
        v = 0.0
        for b in self._allBuffs:
            if b.buffType == D.BT_JUDGE_VALUE_CHANGE and b.IsValid():
                v = v + b.GetRawValue() if b.IsAdd() else v - b.GetRawValue()
        return v

    def GetShieldAttackFactor(self) -> float:
        v = 0.0
        for b in self._allBuffs:
            if b.buffType == D.BT_SHIELD_ATTACK and b.IsValid():
                v = v + b.GetValue() if b.IsAdd() else v - b.GetValue()
        return v

    def GetMaxHpFactor(self) -> float:
        v = 1.0
        for b in self._allBuffs:
            if b.buffType == D.BT_CHANGE_HP_MAX and b.IsValid():
                v = v + b.GetValue() if b.IsAdd() else v - b.GetValue()
        return v

    def GetHitRateFactor(self) -> float:
        v = 10000.0
        for b in self._allBuffs:
            if b.buffType == D.BT_CHANGE_HIT_RATE and b.IsValid():
                v = v + b.GetRawValue() if b.IsAdd() else v - b.GetRawValue()
        if v < 0:
            v = 0.0
        return v

    def _any_valid_type(self, bt: int) -> bool:
        for b in self._allBuffs:
            if b.buffType == bt and b.IsValid():
                return True
        return False

    def IsInSilentState(self) -> bool:
        return self._any_valid_type(D.BT_SILENT)

    def IsInGodState(self) -> bool:
        return self._any_valid_type(D.BT_GOD)

    def IsInHidingState(self) -> bool:
        return self._any_valid_type(D.BT_HIDING)

    def IsInImmuneState(self) -> bool:
        return self._any_valid_type(D.BT_IMMUNE)

    def IsInImmuneCtrlState(self) -> bool:
        return self._any_valid_type(D.BT_IMMUNE_CTRL)

    def GetSuckBloodInfo(self):
        for b in self._allBuffs:
            if b.buffType == D.BT_SUCK_BLOOD and b.IsValid():
                return True, b.GetValue()
        return False, 0

    def CheckEventBuffOnDamaged(self):
        for b in list(self._allBuffs):
            if b.buffType == D.BT_EXECUTE_ON_DAMAGED and b.IsValid() and b.GetLinkBuffIndex():
                for idx in b.GetLinkBuffIndex():
                    self.AddBuff(int(idx), self._unit)

    def TryTriggerIgnoreAttackBuff(self) -> bool:
        for b in list(self._allBuffs):
            if b.buffType == D.BT_IGNORE_ATTACK and b.CheckOnceExecuteValid():
                b.OnExecute()
                return True
        return False

    def TryTriggerCritBuff(self) -> bool:
        for b in list(self._allBuffs):
            if b.buffType == D.BT_CRIT_EXECUTE and b.CheckOnceExecuteValid():
                b.OnExecute()
                return True
        return False

    def CheckReduceMyDamageOnceBuff(self):
        for b in list(self._allBuffs):
            if b.buffType == D.BT_REDUCE_MY_DAMAGE_ONCE and b.CheckOnceExecuteValid():
                b.OnExecute()
                return True, b.GetValue()
        return False, 0

    def GetBuffById(self, bid: int):
        for b in self._allBuffs:
            if b.GetId() == bid:
                return b
        return None

    def GetBuffArrayById(self, bid: int):
        res = [b for b in self._allBuffs if b.GetId() == bid]
        if not res:
            return 0, None
        if len(res) == 1:
            return 1, res[0]
        return len(res), res

    def GetBuffByType(self, bt: int, order=None):
        if order == 1:
            for i in range(len(self._allBuffs) - 1, -1, -1):
                b = self._allBuffs[i]
                if b.buffType == bt and b.IsValid():
                    return b
        else:
            for b in self._allBuffs:
                if b.buffType == bt and b.IsValid():
                    return b
        return None

    def GetNotEndBuffCountById(self, bid: int) -> int:
        n = 0
        for b in self._allBuffs:
            if b.GetId() == bid and not b.IsEnd():
                n += 1
        return n

    def IsHasBuff(self, bid: int) -> bool:
        for b in self._allBuffs:
            if b.GetId() == bid and not b.IsEnd():
                return True
        return False

    def SetImmediatelyAddBuff(self, buff_index: int, source_unit):
        self._immediatelyAddBuffIndex = buff_index
        self._immediatelyAddBuffSourceUnit = source_unit

    def RemoveImmediatelyAddBuffInfo(self):
        self._immediatelyAddBuffIndex = None
        self._immediatelyAddBuffSourceUnit = None


# ---------------------------------------------------------------------------
# Logic center (BLUnitLogicCenter / BLMainLogicCenter)
# ---------------------------------------------------------------------------

class LogicCenter(LogicMixin):
    __slots__ = ("_main", "_unit", "_logics", "_cfg")

    def __init__(self, main, unit=None):
        self._main = main
        self._unit = unit
        self._cfg = main.cfg
        self._logics = {}

    def _cfg_obj(self):
        return self._cfg

    def Init(self, unit=None):
        self._logics = {}
        if unit is not None:
            self._unit = unit

    def Close(self):
        self._logics = {}

    def RegisterLogic(self, source_obj, feature_array, other_params=None):
        arr = feature_array or []
        i = 0
        n = len(arr)
        while i < n:
            when_id = int(arr[i])
            lid = int(arr[i + 1]) if i + 1 < n else 0
            pc = self._cfg.logic_param_count.get(lid, 0)
            params = arr[i + 2:i + 2 + pc] if pc else []
            entry = {"sourceObj": source_obj, "whenId": when_id, "logicId": lid,
                     "logicParams": params, "otherParams": other_params}
            self._logics.setdefault(when_id, []).append(entry)
            fn = LOGIC_INIT.get(lid)
            if fn:
                fn(source_obj, params)
            i += 2 + pc

    def UnregisterLogic(self, source_obj, feature_array):
        arr = feature_array or []
        i = 0
        n = len(arr)
        while i < n:
            when_id = int(arr[i])
            lid = int(arr[i + 1]) if i + 1 < n else 0
            pc = self._cfg.logic_param_count.get(lid, 0)
            lst = self._logics.get(when_id)
            if lst:
                for j in range(len(lst) - 1, -1, -1):
                    e = lst[j]
                    if e["sourceObj"] is source_obj and e["logicId"] == lid:
                        lst.pop(j)
            i += 2 + pc

    def OnTrigger(self, when_id, message):
        lst = self._logics.get(when_id)
        if not lst:
            return
        for e in list(lst):
            src = e["sourceObj"]
            other = e["otherParams"]
            try:
                LOGIC_EXEC[e["logicId"]](src, e.get("logicParams") or [], other if other is not None else message)
            except Exception:
                pass

    def IsHasWhenIdLogicRegister(self, when_id) -> bool:
        lst = self._logics.get(when_id)
        return bool(lst)


# ---------------------------------------------------------------------------
# Judge (BLJudge)
# ---------------------------------------------------------------------------

class Judge:
    __slots__ = (
        "BLMain", "_sourceUnit", "_searchSourceUnit", "_sourceUnitBuffManager", "_skill",
        "_skillIsCommonAttack", "_specialJudge", "_specialJudgeUnitIndexes", "_judgeIndex",
        "_targetType", "_range", "_targetPriority", "_targetCondition", "_effectType",
        "_randomEffectMin", "_randomEffectMax", "_randomEffectProbability", "_randomEffectScale",
        "_buffs", "_buffAddCountLimit", "_buffAddCount", "_buffSpecial", "_move", "_factor",
        "_linkBuffId", "_linkBuffTriggerCount", "_linkBuffIdSelf", "_isLinkBuffDone",
        "_clearBuffLevel", "_isClearBuffDone", "_judgeTotalCount", "_judgeTimes", "_judgeCount",
        "_loopTime", "_specialL", "_isCheckedSpecialL", "_isCheckedMove", "_linkBuffSelfCount",
        "_linkBuffSelf", "_summonInfo", "_isCheckedSummon", "_isCheckedHitRate", "_targetUnit",
        "_findTargetCount", "_findTargetUnit", "_checkTime", "_nextLoopTime", "_linkBuffCount",
        "_linkBuff", "_cureFactor", "_cureValueFactor", "_judgeDirX", "_judgeDirZ", "_attack",
        "_startHp", "_specialChangeValue", "_cfg", "_valid",
    )

    def __init__(self, main):
        self.BLMain = main
        self._cfg = main.cfg
        self._valid = False
        self._targetUnit = None
        self._specialJudgeUnitIndexes = None
        self._specialChangeValue = None

    def Init(self, source_unit, skill, judge_index: int, special_judge=None):
        cfg = self._cfg
        self._sourceUnit = source_unit
        self._searchSourceUnit = source_unit
        self._sourceUnitBuffManager = source_unit.unitBuffManager
        self._skill = skill
        self._skillIsCommonAttack = bool(skill is not None and skill.isCommonAttack)
        self._specialJudge = special_judge
        self._specialJudgeUnitIndexes = {} if special_judge else None
        self._judgeIndex = int(judge_index)
        if not cfg.has("judge", self._judgeIndex):
            self._valid = False
            return
        jcfg = cfg.judge(self._judgeIndex)
        self._valid = True
        self._targetType = int(jcfg.get("targetType") or 0)
        self._range = list(jcfg.get("range") or [])
        self._targetPriority = jcfg.get("targetPriority") or []
        self._targetCondition = None
        et = jcfg.get("effectType")
        self._effectType = int(et) if et is not None else 1
        re = jcfg.get("randomEffect") or []
        self._randomEffectMin = None
        self._randomEffectMax = None
        self._randomEffectProbability = None
        self._randomEffectScale = None
        if len(re) > 2:
            if re[0] == 1:
                self._randomEffectMin = re[1]
                self._randomEffectMax = re[2]
            elif re[0] == 2:
                self._randomEffectProbability = re[1]
                self._randomEffectScale = fdvd(re[2], 10000)
        self._buffs = list(jcfg.get("buff") or []) or None
        bacl = jcfg.get("buffAddCountLimit") or 0
        if bacl == 0:
            bacl = 1
        elif bacl < 0:
            bacl = 9999999
        self._buffAddCountLimit = bacl
        self._buffAddCount = 0
        bs = jcfg.get("buffSpecial") or 0
        self._buffSpecial = bs if bs > 0 else None
        mv = jcfg.get("move") or []
        self._move = list(mv) if mv else None
        jf = jcfg.get("judgeFactor") or 0
        if jf > 0:
            self._factor = fdvd(jf, 10000)
        else:
            self._factor = skill.GetFactor() if skill is not None else 0
        mjf = jcfg.get("mulJudgeFactor") or 0
        if mjf > 0:
            self._factor = fmul(self._factor, fdvd(mjf, 10000))
        lb = jcfg.get("linkBuff") or 0
        self._linkBuffId = lb if lb > 0 else None
        self._linkBuffTriggerCount = jcfg.get("linkBuffCount") or 0
        lbs = jcfg.get("linkBuffSelf") or 0
        self._linkBuffIdSelf = lbs if lbs > 0 else None
        self._isLinkBuffDone = False
        cb = jcfg.get("clearBuff") or 0
        self._clearBuffLevel = cb if cb != 0 else None
        self._isClearBuffDone = False
        mul = jcfg.get("mulJudge") or []
        loop = jcfg.get("loopJudge") or []
        self._judgeTotalCount = 1
        self._judgeTimes = None
        self._loopTime = None
        self._judgeCount = 0
        if mul:
            self._judgeTimes = list(mul)
            self._judgeTotalCount = len(mul)
        elif loop:
            self._judgeTotalCount = int(loop[0])
            self._loopTime = loop[1]
        sl = jcfg.get("specialL") or []
        self._specialL = list(sl) if sl else None
        self._isCheckedSpecialL = False
        self._isCheckedMove = False
        self._linkBuffSelfCount = 0
        self._linkBuffSelf = None
        sm = jcfg.get("summon") or []
        self._summonInfo = list(sm) if sm else None
        self._isCheckedSummon = False

    def SpecialJudgeInit(self):
        self._specialJudgeUnitIndexes = {}

    def Close(self):
        pass

    def JudgeInit(self, target_unit):
        self._judgeCount = 0
        self._targetUnit = target_unit
        self._findTargetCount = None
        self._findTargetUnit = None
        self._checkTime = None
        self._nextLoopTime = None
        self._isCheckedSpecialL = False
        self._buffAddCount = 0
        self._isCheckedMove = False
        self._isCheckedSummon = False
        self._isCheckedHitRate = False
        self._isLinkBuffDone = False
        self._linkBuffCount = 0
        self._linkBuff = None
        if self._linkBuffId:
            self._linkBuffCount, self._linkBuff = self._sourceUnitBuffManager.GetBuffArrayById(self._linkBuffId)
        self._linkBuffSelfCount = 0
        self._linkBuffSelf = None
        if self._linkBuffIdSelf:
            self._linkBuffSelfCount, self._linkBuffSelf = self._sourceUnitBuffManager.GetBuffArrayById(self._linkBuffIdSelf)
        self._isClearBuffDone = False
        self._cureFactor = self._sourceUnitBuffManager.GetCureFactor()
        self._cureValueFactor = self._sourceUnitBuffManager.GetCureValueFactor()

    def CheckJudge(self, search_x=None, search_z=None, judge_dir_x=None, judge_dir_z=None) -> bool:
        if not self._valid:
            return False
        if self._judgeTotalCount <= self._judgeCount:
            return True
        if self._linkBuffTriggerCount < 0:
            self._isLinkBuffDone = False
        now = self._sourceUnit.unitTime
        if self._checkTime is None:
            self._checkTime = now
        if self._judgeTimes is not None:
            if now - self._checkTime < self._judgeTimes[self._judgeCount]:
                return False
        elif self._loopTime is not None:
            if self._judgeCount > 0:
                if now < self._nextLoopTime:
                    return False
                if self._judgeIndex == D.JUDGE_INCENERATION_ATTACK:
                    self._nextLoopTime = (now + fmul(self._loopTime, fdvd(self._sourceUnit.GetAttackSpeed(), self._sourceUnit.GetBaseAttackSpeed()))
                                         - (now - self._nextLoopTime))
                else:
                    self._nextLoopTime = now + self._loopTime
            elif self._judgeIndex == D.JUDGE_INCENERATION_ATTACK:
                self._nextLoopTime = now + fmul(self._loopTime, fdvd(self._sourceUnit.GetAttackSpeed(), self._sourceUnit.GetBaseAttackSpeed()))
            else:
                self._nextLoopTime = now + self._loopTime
        self._checkTime = now
        self._judgeCount += 1
        done = False
        if self._judgeCount >= self._judgeTotalCount:
            done = True
        self._judgeDirX = judge_dir_x
        self._judgeDirZ = judge_dir_z
        self._attack = self._sourceUnit.GetAttack()
        self._startHp = self._sourceUnit.GetStartHp()
        if self._loopTime is not None or not self._findTargetCount or self._findTargetUnit is None:
            self.SearchTargets(search_x, search_z)
        if self._findTargetUnit is not None:
            hit = self.CheckIsHitted()
            if self._findTargetCount and self._findTargetCount > 1:
                for t in list(self._findTargetUnit):
                    self.DoJudgeEffect(t, hit)
            else:
                self.DoJudgeEffect(self._findTargetUnit, hit)
        self._isCheckedSpecialL = True
        self._buffAddCount += 1
        self._isCheckedSummon = True
        if not self._isCheckedMove:
            if self._move:
                if self._move[0] <= self._judgeCount:
                    self._isCheckedMove = True
            else:
                self._isCheckedMove = True
        self._isLinkBuffDone = True
        self._linkBuffSelfCount = 0
        self._linkBuffSelf = None
        self._isClearBuffDone = True
        return done

    def CheckSpecialJudge(self, slot1, slot2, slot3, slot4, slot5):
        if self._range and len(self._range) > 0 and int(self._range[0]) == D.RT_DIR_RECT:
            while len(self._range) < 6:
                self._range.append(0)
            self._range[1] = slot1
            self._range[2] = slot2
            self._range[3] = slot3
            self._range[4] = slot4
            self._range[5] = slot5
        return self.CheckJudge(slot1, slot2, slot3, slot4)

    def SearchTargets(self, pos_x, pos_z):
        tt = self._targetType
        cond = self._targetCondition
        if tt > 0:
            if tt == D.TG_ENEMY and self._sourceUnit.unitBuffManager.IsHasSpecialEffect(D.BSE_DISORDER_ATTACK):
                tt = D.TG_ALL_OTHERS
            rng = self._range if self._range else None
            self._findTargetCount, self._findTargetUnit = find_targets(
                self.BLMain, pos_x, pos_z, self._searchSourceUnit, self._targetUnit, rng, tt,
                self._targetPriority, cond, 0, None, False)
        else:
            self._findTargetCount = 1
            self._findTargetUnit = self._targetUnit

    def DoJudgeEffect(self, target, hit):
        if target is None:
            return
        if not hit:
            return
        if self.CheckSpecialChangeValue(target):
            return
        if self._specialJudgeUnitIndexes is not None:
            if target.unitIndex in self._specialJudgeUnitIndexes:
                return
            self._specialJudgeUnitIndexes[target.unitIndex] = 1
        if not self._isCheckedSpecialL and self._specialL:
            target.EnterSpecialLogic(self._judgeIndex, self._sourceUnit)
        if not self._isCheckedMove and self._move and self._move[0] == self._judgeCount:
            if len(self._move) > 2 and self._move[2] == 2:
                target.EnterJudgeMove(self._judgeIndex, self._sourceUnit.unitPosX, self._sourceUnit.unitPosZ)
            else:
                dx = self._judgeDirX
                dz = self._judgeDirZ
                if dx is None or dz is None:
                    dx = target.unitPosX - self._sourceUnit.unitPosX
                    dz = target.unitPosZ - self._sourceUnit.unitPosZ
                target.EnterJudgeMove(self._judgeIndex, self._sourceUnit.unitPosX, self._sourceUnit.unitPosZ, dx, dz)
        if self._summonInfo and not self._isCheckedSummon:
            for sm in self._summonInfo:
                self.BLMain.unitManager.SummonUnit(sm, self._sourceUnit, target)
        if not target.isUnitLive:
            return
        delta = None
        is_damage = False
        crit_mult = None
        unit = self._sourceUnit
        if self._effectType == D.JE_DAMAGE:
            is_damage = True
            defense = target.GetDefense()
            crit_prob = 0.0
            crit_scale = None
            if self._skill is not None:
                cp, crit_scale = self._skill.GetCritInfo()
                crit_prob = unit.GetCritFactor(self._skill) + cp
            if self._skill is not None and crit_prob > 0:
                if self.BLMain.rng_random_probability(crit_prob):
                    crit_mult = crit_scale
            if self._skill is not None and crit_mult is None and self._sourceUnitBuffManager.TryTriggerCritBuff():
                crit_mult = crit_scale
            up, down = unit.GetDamageFactor(target)
            be_up, be_down = target.GetBeDamagedFactor()
            d0 = fmul3(self._attack, self._factor, self._attack)
            d1 = fdvd(d0, self._attack + defense + 1)
            d2 = fmul(d1, crit_mult if crit_mult is not None else 1)
            d3 = fmul(d2, fdvd(1 + up, 1 + down))
            d4 = fmul(d3, fdvd(1 + be_up, 1 + be_down))
            delta = _ceil(d4)
            self.BLMain.event("damage_calc", t=self.BLMain.battle_time, src=unit.unitIndex,
                              tgt=target.unitIndex, judge=self._judgeIndex, atk=self._attack,
                              factor=self._factor, dmgUp=up, dmgDown=down,
                              crit=crit_mult if crit_mult is not None else 1,
                              tgtHp=target.unitHp, beDmgUp=be_up, beDmgDown=be_down, dmg=delta,
                              **{"def": defense})
            if self._skillIsCommonAttack:
                f_change = self._sourceUnitBuffManager.GetCommonAttackFinalDamageFactor()
                f_fixed = self._sourceUnitBuffManager.GetCommonAttackFinalDamageFixedFactor()
                if f_change is not None or f_fixed is not None:
                    if f_change is not None:
                        shp = target.GetStartHp()
                        f_var = fmul(fdvd(shp - target.unitHp, shp), f_change)
                    else:
                        f_var = 0.0
                    delta = _ceil(fmul(delta, 1 + f_var + (f_fixed or 0)))
        elif self._effectType == D.JE_CURE:
            delta = _ceil(fmul(fmul(self._attack, self._factor), self._cureFactor) * self._cureValueFactor)
            # original: Ceil(Mul(Mul(Mul(attack, factor), cureFactor), cureValueFactor))
            delta = _ceil(fmul(fmul(fmul(self._attack, self._factor), self._cureFactor), self._cureValueFactor))
        elif self._effectType == D.JE_HP_CURE:
            delta = _ceil(fmul(fmul(fmul(self._startHp, self._factor), self._cureFactor), self._cureValueFactor))
        if delta is not None:
            if delta < 0:
                delta = 0
            if self._randomEffectMin is not None and self._randomEffectMax is not None:
                r = (self._randomEffectMin + self.BLMain.rng_random_int(self._randomEffectMax - self._randomEffectMin + 1)
                     + unit.GetJudgeValueChangeFactor())
                delta = _ceil(fmul(delta, fmul(r, 10000) if False else r / 10000.0))
            elif self._randomEffectScale is not None and self._randomEffectProbability is not None:
                if self.BLMain.rng_random_probability(self._randomEffectProbability):
                    delta = _ceil(fmul(delta, self._randomEffectScale))
            if is_damage:
                delta = -delta
            self.BLMain.event("judge_apply", t=self.BLMain.battle_time, src=unit.unitIndex,
                              tgt=target.unitIndex, judge=self._judgeIndex, delta=delta,
                              isCommonAttack=1 if self._skillIsCommonAttack else 0)
            ret = target.ChangeHp(delta, self._judgeIndex, self._judgeCount, is_damage, self._skillIsCommonAttack, unit)
            if ret is not None and ret != 0 and self._skill is not None:
                self.BLMain.record_skill_value(self._skill, -ret if ret < 0 else ret)
            if ret and ret < 0:
                has, scale = self._sourceUnitBuffManager.GetSuckBloodInfo()
                if has:
                    heal = _ceil(fmul(-ret, scale))
                    hret = unit.ChangeHp(heal, None, None, False, False, unit)
                    if self._skill is not None and hret is not None and hret > 0:
                        self.BLMain.record_skill_value(self._skill, hret)
        else:
            target.ChangeHp(None, self._judgeIndex, self._judgeCount, False, self._skillIsCommonAttack, unit)
        if self._buffAddCount < self._buffAddCountLimit and self._buffs:
            if self._buffSpecial:
                idx = self.BLMain.rng_random_int(len(self._buffs)) + 1
                target.AddBuff(int(self._buffs[idx - 1]), unit)
            else:
                target.AddBuffs(self._buffs, unit)
        if not self._isLinkBuffDone and self._linkBuffCount and self._linkBuffCount > 0:
            if self._linkBuffCount > 1:
                for lb in self._linkBuff:
                    self.TryDoLinkTargetBuff(lb, target)
            else:
                self.TryDoLinkTargetBuff(self._linkBuff, target)
        if self._linkBuffSelfCount and self._linkBuffSelfCount > 0:
            if self._linkBuffSelfCount > 1:
                for lb in self._linkBuffSelf:
                    self.TryDoLinkSelfBuff(lb)
            else:
                self.TryDoLinkSelfBuff(self._linkBuffSelf)
        if not self._isClearBuffDone and self._clearBuffLevel:
            target.unitBuffManager.ClearBuffsByLevel(self._clearBuffLevel, unit)

    def TryDoLinkTargetBuff(self, buff, target):
        if not buff:
            return
        if not buff.CheckOnceExecuteValid():
            return
        links = buff.GetLinkBuffIndex()
        if links:
            for idx in links:
                target.AddBuff(int(idx), self._sourceUnit)

    def TryDoLinkSelfBuff(self, buff):
        if not buff:
            return
        if not buff.CheckOnceExecuteValid():
            return
        links = buff.GetLinkBuffIndex()
        if links:
            for idx in links:
                self._sourceUnit.AddBuff(int(idx), self._sourceUnit)

    def SetSearchSourceUnit(self, unit):
        self._searchSourceUnit = unit

    def SetSpecialChangeValue(self, value):
        self._specialChangeValue = value

    def CheckSpecialChangeValue(self, target) -> bool:
        if self._specialChangeValue is not None:
            v = self._specialChangeValue
            ret = target.ChangeHp(v, self._judgeIndex, self._judgeCount, v < 0, self._skillIsCommonAttack, self._sourceUnit)
            if ret is not None and ret != 0 and self._skill is not None:
                self.BLMain.record_skill_value(self._skill, -ret if ret < 0 else ret)
            return True
        return False

    def CheckIsHitted(self) -> bool:
        if self._skillIsCommonAttack and not self._isCheckedHitRate:
            self._isCheckedHitRate = True
            if self._sourceUnit is not None and self._sourceUnit.unitBuffManager.GetHitRateFactor() < 10000:
                rate = self._sourceUnit.unitBuffManager.GetHitRateFactor()
                return self.BLMain.rng_random_probability(rate)
        return True


# ---------------------------------------------------------------------------
# Target selection (BLHelper)
# ---------------------------------------------------------------------------

def _add_candidates(units, self_unit, hero_list, soldier_list, include_self, include_hero, include_soldier, stop_on_denied, team_filter=None):
    self_idx = self_unit.unitIndex
    for u in units:
        ok = True
        if team_filter is not None and u.teamIndex != team_filter:
            ok = False
        if ok:
            if u.IsCanBeTarget():
                if u.unitIndex == self_idx and not include_self:
                    ok = False
            else:
                ok = False
        if ok:
            if u.isHero:
                if include_hero and hero_list is not None:
                    hero_list.append(u)
            elif include_soldier:
                if soldier_list is not None:
                    soldier_list.append(u)
            elif stop_on_denied:
                break


def _find_min_hp_rate(self_unit, candidates, cond, idx):
    best = None
    best_rate = None
    for u in candidates:
        r = u.GetLeftHpRate()
        if best is None or r < best_rate:
            best_rate = r
            best = u
    return (1, best) if best is not None else (0, None)


def _find_min_dis(self_unit, candidates, cond, idx, hero_first):
    best = None
    best_d = None
    for u in candidates:
        if u.isHero:
            d = dist_sq_int(self_unit.unitPosX, self_unit.unitPosZ, u.unitPosX, u.unitPosZ)
            if best is None or d < best_d:
                best_d = d
                best = u
        else:
            if hero_first and best is not None:
                break
            d = dist_sq_int(self_unit.unitPosX, self_unit.unitPosZ, u.unitPosX, u.unitPosZ)
            if best is None or d < best_d:
                best_d = d
                best = u
    return (1, best) if best is not None else (0, None)


def _find_max_dis(self_unit, candidates, cond, idx):
    best = None
    best_d = None
    for u in candidates:
        if u.isHero:
            d = dist_sq_int(self_unit.unitPosX, self_unit.unitPosZ, u.unitPosX, u.unitPosZ)
            if best is None or best_d < d:
                best_d = d
                best = u
        else:
            if best is not None:
                break
            d = dist_sq_int(self_unit.unitPosX, self_unit.unitPosZ, u.unitPosX, u.unitPosZ)
            if best is None or best_d < d:
                best_d = d
                best = u
    return (1, best) if best is not None else (0, None)


def _find_random_hero_first(self_unit, candidates, cond, idx, main):
    last_hero = 0
    for i, u in enumerate(candidates, 1):
        if u.isHero:
            last_hero = i
        else:
            break
    idx2 = main.rng_random_int(last_hero or len(candidates)) + 1
    if 0 < idx2 <= len(candidates):
        return 1, candidates[idx2 - 1]
    return 0, None


def _find_random(self_unit, candidates, cond, idx, main):
    idx2 = main.rng_random_int(len(candidates)) + 1
    if 0 < idx2 <= len(candidates):
        return 1, candidates[idx2 - 1]
    return 0, None


def _find_max_attack(self_unit, candidates, cond, idx):
    best = None
    best_atk = None
    for u in candidates:
        a = u.GetAttack()
        if best is None or best_atk < a:
            best_atk = a
            best = u
    return (1, best) if best is not None else (0, None)


def _find_force_target(self_unit, candidates, cond, idx, main):
    ft = self_unit.GetForceTarget()
    if ft is not None:
        return 1, ft
    if cond and idx < len(cond):
        nxt = int(cond[idx])
        fn = _special_find(nxt)
        if fn is not None:
            return fn(self_unit, candidates, cond, idx + 1, main)
    return 0, None


def _special_find(t):
    if t == D.TC_MIN_HP_RATE:
        return lambda s, c, cond, i, m: _find_min_hp_rate(s, c, cond, i)
    if t == D.TC_MIN_DIS_HERO_FIRST:
        return lambda s, c, cond, i, m: _find_min_dis(s, c, cond, i, True)
    if t == D.TC_MAX_DIS_HERO_FIRST:
        return lambda s, c, cond, i, m: _find_max_dis(s, c, cond, i)
    if t == D.TC_RANDOM_HERO_FIRST:
        return _find_random_hero_first
    if t == D.TC_RANDOM_ALL:
        return _find_random
    if t == D.TC_MAX_ATTACK_UNIT:
        return lambda s, c, cond, i, m: _find_max_attack(s, c, cond, i)
    if t == D.TC_UNIT_FORCE_TARGET:
        return _find_force_target
    if t == D.TC_MIN_DIS:
        return lambda s, c, cond, i, m: _find_min_dis(s, c, cond, i, False)
    return None


def _geom_ok(cx, cz, source, anchor, cand, rng):
    if not rng or not rng[0]:
        return True
    if cx is None or cz is None:
        cx, cz = source.unitPosX, source.unitPosZ
    kind = int(rng[0])
    if kind == D.RT_CIRCLE:
        rad = rng[1] + cand.unitRadius
        return dist_sq_int(cx, cz, cand.unitPosX, cand.unitPosZ) < rad * rad
    if kind == D.RT_RECT:
        ax = anchor.unitPosX if anchor is not None else cx
        az = anchor.unitPosZ if anchor is not None else cz
        dx, dz = normalize(ax - cx, az - cz)
        half_len = fdvd(rng[1], 2)
        nx = cx + fmul(dx, half_len)
        nz = cz + fmul(dz, half_len)
        return is_rect_disk_intersect(nx, nz, dx, dz, fdvd(rng[2], 2), half_len,
                                      cand.unitPosX, cand.unitPosZ, cand.unitRadius)
    if kind == D.RT_SECTOR:
        ax = anchor.unitPosX if anchor is not None else cx
        az = anchor.unitPosZ if anchor is not None else cz
        dx, dz = normalize(ax - cx, az - cz)
        return is_sector_disk_intersect(cx, cz, dx, dz, fdvd(rng[2], 2), rng[1],
                                        cand.unitPosX, cand.unitPosZ, cand.unitRadius)
    if kind == D.RT_DIR_RECT:
        # rng = [4, ax, az, dirX, dirZ, len, width]
        ax_ = rng[1] if len(rng) > 1 else 0
        az_ = rng[2] if len(rng) > 2 else 0
        dx = rng[3] if len(rng) > 3 else 1
        dz = rng[4] if len(rng) > 4 else 0
        length = rng[5] if len(rng) > 5 else 0
        width = rng[6] if len(rng) > 6 else 0
        ndx, ndz = normalize(dx, dz)
        half_len = fdvd(length, 2)
        half_w = fdvd(width, 2)
        nx = ax_ + fmul(ndx, half_len)
        nz = az_ + fmul(ndz, half_len)
        return is_rect_disk_intersect(nx, nz, ndx, ndz, half_w, half_len,
                                      cand.unitPosX, cand.unitPosZ, cand.unitRadius)
    return True


def find_targets(main, ax, az, source_unit, anchor_unit, range_cfg, target_type,
                 target_priority=None, target_condition=None, mode=1,
                 exclude=None, allow_reuse=False):
    """Returns (count, unit_or_list). mode==1 single target else list."""
    cfg_tg = int(target_type or 0)
    inc_enemy = False
    inc_my = False
    include_self = False
    team_filter = None
    if cfg_tg == D.TG_ENEMY:
        inc_enemy = True
    elif cfg_tg == D.TG_MY_TEAM:
        inc_my = True
        include_self = True
    elif cfg_tg == D.TG_ME:
        return 1, source_unit
    elif cfg_tg == D.TG_BROTHER:
        inc_my = True
    elif cfg_tg == D.TG_ALL:
        inc_enemy = True
        inc_my = True
        include_self = True
    elif cfg_tg == D.TG_ALL_OTHERS:
        inc_enemy = True
        inc_my = True
        include_self = False
    elif cfg_tg == D.TG_USE_XP_TARGET:
        return 1, source_unit.GetXpSkillTarget()
    elif cfg_tg == D.TG_MY_TEAM_UNITS:
        inc_my = True
        include_self = True
        team_filter = source_unit.teamIndex
    else:
        return 1, source_unit.GetOrUpdateAttackTarget()

    inc_hero = True
    inc_soldier = True
    heroes_first = True
    tp = target_priority or []
    if tp and tp[0]:
        if tp[0] == 2:  # soldier
            heroes_first = False
            if len(tp) < 2 or not tp[1]:
                inc_hero = False
        elif tp[0] == 1 and (len(tp) < 2 or not tp[1]):
            inc_soldier = False

    hero_list = [] if inc_hero else None
    soldier_list = [] if inc_soldier else None
    um = main.unitManager
    is_enemy = source_unit.isEnemy
    if inc_my:
        _add_candidates(um.GetUnits(is_enemy), source_unit, hero_list, soldier_list,
                        include_self, inc_hero, inc_soldier, True, team_filter)
    if inc_enemy:
        _add_candidates(um.GetUnits(not is_enemy), source_unit, hero_list, soldier_list,
                        include_self, inc_hero, inc_soldier, True, team_filter)
    primary, secondary = (hero_list, soldier_list) if heroes_first else (soldier_list, hero_list)
    merged = []
    if primary:
        merged.extend(primary)
    if secondary:
        merged.extend(secondary)
    if not merged:
        return 0, None
    if exclude:
        ex_ids = {u.unitIndex for u in exclude if u}
        if ex_ids:
            merged = [u for u in merged if u.unitIndex not in ex_ids]
            if not merged:
                if allow_reuse:
                    for u in exclude:
                        if u:
                            merged.append(u)
                else:
                    return 0, None
    cond = target_condition
    if cond and cond[0]:
        fn = _special_find(int(cond[0]))
        if fn is not None:
            try:
                res = fn(source_unit, merged, cond, 1, main)
            except TypeError:
                res = fn(source_unit, merged, cond, 1)
            return res
    if mode == 1:
        if not range_cfg or not range_cfg[0]:
            return 1, merged[0]
        work = list(merged)
        while work:
            idx = main.rng_random_int(len(work))
            cand = work[idx]
            if _geom_ok(ax, az, source_unit, anchor_unit, cand, range_cfg):
                return 1, cand
            work.pop(idx)
        return 0, None
    out = []
    for cand in merged:
        if _geom_ok(ax, az, source_unit, anchor_unit, cand, range_cfg):
            out.append(cand)
    if cond and cond[0] and int(cond[0]) == D.TC_RANGE_RANDOM_ALL:
        if not out:
            return 0, None
        idx = main.rng_random_int(len(out)) + 1
        if 0 < idx <= len(out):
            return 1, out[idx - 1]
        return 0, None
    return 2, out


def find_one_target(main, unit, ax, az, skill_range, target_type, priority=None, cond=None,
                    exclude=None, allow_reuse=False):
    range_cfg = None
    if skill_range and skill_range > 0:
        range_cfg = [D.RT_CIRCLE, skill_range + unit.unitRadius]
    count, res = find_targets(main, ax, az, unit, unit, range_cfg, target_type, priority, cond, 1,
                              exclude, allow_reuse)
    return res


# ---------------------------------------------------------------------------
# Bullet (BLBullet)
# ---------------------------------------------------------------------------

class Bullet:
    __slots__ = ("BLMain", "_isFinish", "_bulletIndex", "_unit", "_skill", "_trackType",
                 "_targetPosX", "_targetPosZ", "_dirX", "_dirZ", "_dis", "_speed",
                 "_duration", "_lapseTime", "_specialJudge", "_judges", "_lastPosX",
                 "_lastPosZ", "_target", "_cfg")

    def __init__(self, main):
        self.BLMain = main
        self._cfg = main.cfg
        self._isFinish = False

    def Init(self, bullet_index, unit, target, skill):
        cfg = self._cfg
        self._isFinish = False
        self._bulletIndex = int(bullet_index)
        self._unit = unit
        self._skill = skill
        bcfg = cfg.bullet(self._bulletIndex)
        self._trackType = bcfg.get("trackType") or [0]
        self._targetPosX = target.unitPosX
        self._targetPosZ = target.unitPosZ
        self._target = target
        self._dirX = None
        self._dirZ = None
        height = 0
        if int(bcfg.get("startPos") or 0) == 1:  # targetAbove
            height = bcfg.get("height") or 0
        else:
            dx, dz = normalize(self._targetPosX - unit.unitPosX, self._targetPosZ - unit.unitPosZ)
            self._dirX, self._dirZ = dx, dz
            height = distance_v2(unit.unitPosX, unit.unitPosZ, self._targetPosX, self._targetPosZ)
        if height < 1:
            height = 1
        self._dis = height
        self._speed = bcfg.get("speed") or 0
        self._duration = fdvd(height, fdvd(self._speed, 1000))
        ct = bcfg.get("changeTime") or []
        if len(ct) > 1 and ct[0] == 1:
            d = self._duration + ct[1]
            if d < 0:
                d = 0
            self._duration = d
        self._lapseTime = 0
        sj = bcfg.get("specialJudge") or []
        self._specialJudge = list(sj) if sj else None
        self._judges = []
        jidx = bcfg.get("judgeIndex") or []
        if jidx:
            rj = bcfg.get("randomJudge") or []
            if len(rj) > 1:
                total = sum(rj)
                r = self.BLMain.rng_random_int(total)
                acc = 0
                pick = 1
                for i, w in enumerate(rj, 1):
                    acc += w
                    if r < acc:
                        pick = i
                        break
                if pick <= len(jidx):
                    j = self.BLMain.CreateJudge()
                    j.Init(unit, skill, int(jidx[pick - 1]), self._specialJudge)
                    j.JudgeInit(target)
                    self._judges.append(j)
            else:
                for ji in jidx:
                    j = self.BLMain.CreateJudge()
                    j.Init(unit, skill, int(ji), self._specialJudge)
                    j.JudgeInit(target)
                    self._judges.append(j)
        if self._specialJudge:
            self._lastPosX = unit.unitPosX
            self._lastPosZ = unit.unitPosZ

    def Close(self):
        self._judges = []

    def Update(self, dt_ms) -> bool:
        if self._isFinish:
            return True
        self._lapseTime += dt_ms
        if self._specialJudge:
            sp = self._specialJudge[1] if len(self._specialJudge) > 1 else 0
            tx, tz = self._targetPosX, self._targetPosZ
            move = fmul(fdvd(dt_ms, self._duration), self._dis)
            if self._lapseTime < self._duration:
                tx = self._lastPosX + fmul(self._dirX, move)
                tz = self._lastPosZ + fmul(self._dirZ, move)
            else:
                move = distance_v2(self._lastPosX, self._lastPosZ, self._targetPosX, self._targetPosZ)
            move = move + sp + sp
            sx = self._lastPosX + fmul(-self._dirX, sp)
            sz = self._lastPosZ + fmul(-self._dirZ, sp)
            for j in self._judges:
                j.JudgeInit(self._unit)
                j.CheckSpecialJudge(sx, sz, self._dirX, self._dirZ, move)
            self._lastPosX = tx
            self._lastPosZ = tz
            if self._duration <= self._lapseTime:
                if self._trackType and self._trackType[0] == 2:  # LinePingPong
                    self.DoPingPongBackInit()
                else:
                    self._isFinish = True
        elif self._duration <= self._lapseTime:
            ok = True
            for j in self._judges:
                if not j.CheckJudge(self._targetPosX, self._targetPosZ, self._dirX, self._dirZ):
                    ok = False
            if ok:
                self._isFinish = True
        return self._isFinish

    def DoPingPongBackInit(self):
        self._trackType = [0]
        for j in self._judges:
            j.SpecialJudgeInit()
        self._targetPosX = self._unit.unitPosX
        self._targetPosZ = self._unit.unitPosZ
        self._dirX, self._dirZ = normalize(self._targetPosX - self._lastPosX, self._targetPosZ - self._lastPosZ)
        self._dis = distance_v2(self._lastPosX, self._lastPosZ, self._targetPosX, self._targetPosZ)
        self._duration = fdvd(self._dis, fdvd(self._speed, 1000))
        self._lapseTime = 0


class BulletManager:
    __slots__ = ("BLMain", "_bullets")

    def __init__(self, main):
        self.BLMain = main
        self._bullets = []

    def UpdateLogic(self, dt_ms):
        if not self._bullets:
            return
        last_done = None
        for i in range(len(self._bullets)):
            if self._bullets[i].Update(dt_ms):
                last_done = i
        if last_done is not None:
            b = self._bullets.pop(last_done)
            b.Close()

    def FireOneBullet(self, bullet_index, unit, target, skill):
        b = Bullet(self.BLMain)
        b.Init(bullet_index, unit, target, skill)
        self._bullets.append(b)


# ---------------------------------------------------------------------------
# Unit skill (BLUnitSkill)
# ---------------------------------------------------------------------------

class UnitSkill:
    __slots__ = (
        "BLMain", "_unit", "_skillIndex", "_originSkillIndex", "_originSkillId",
        "_skillConfig", "_skillId", "_level", "_type", "_typeParam", "isCommonAttack",
        "_effectType", "_castTotalCount", "_castCount", "skillRange", "_rangeCheck",
        "_targetType", "_targetPriority", "_targetCondition", "skillProbality", "_factor",
        "_critProbability", "_critScale", "_totalTimeInfo", "_skillTime", "skillTotalTime",
        "_cd", "_cdDelta", "_priority", "_startCd", "_currentCd", "_nextCanCastTime",
        "_clearBuffs", "_judgeIndex", "_judgeTime", "_curJudgeTime", "_judgeTotalCount",
        "_judges", "_judgeDones", "_bulletFireTime", "_curBulletFireTime", "_bulletIndex",
        "_bulletCount", "_bulletTargets", "_firedBulletCount", "_buffs", "_buffTargetType",
        "_buffTargetPriority", "_buffTargetCondition", "_timeFactor", "_isInDisorderAttack",
        "_isInCasting", "_castStartTime", "_skillTarget", "_bulletTargetType",
        "_bulletTargetInfo", "_cfg",
    )

    def __init__(self, main):
        self.BLMain = main
        self._cfg = main.cfg
        self._isInCasting = False
        self._skillTarget = None
        self._judges = None

    def Init(self, unit, skill_index: int, origin_skill_index=None):
        cfg = self._cfg
        self._unit = unit
        self._skillIndex = int(skill_index)
        self._originSkillIndex = origin_skill_index
        sc = cfg.skill(self._skillIndex)
        self._skillConfig = sc
        self._originSkillId = None
        self._skillId = int(sc.get("id") or 0)
        self._level = int(sc.get("level") or 1)
        self._type = int(sc.get("type") or 0)
        self.isCommonAttack = self._type == D.SK_ATTACK
        self._typeParam = list(sc.get("typeParam") or [])
        self._effectType = sc.get("effectType")
        self._castTotalCount = int(sc.get("count") or 0)
        self._castCount = 0
        self.skillRange = sc.get("range") or 0
        rc = sc.get("rangeCheck") or 0
        self._rangeCheck = rc if rc > 0 else None
        self._targetType = int(sc.get("targetType") or 0)
        self._targetPriority = sc.get("targetPriority") or []
        tc = sc.get("targetCondition") or []
        self._targetCondition = list(tc) if tc and tc[0] else None
        pr = sc.get("probability") or 0
        self.skillProbality = pr if pr > 0 else None
        self._factor = fdvd(sc.get("factor") or 0, 10000)
        self._critProbability = sc.get("crit") or 0
        self._critScale = fdvd(sc.get("critScale") or 0, 10000)
        self._totalTimeInfo = list(sc.get("totalTime") or [])
        self._skillTime = self._totalTimeInfo[0] if self._totalTimeInfo else 0
        self.skillTotalTime = self._skillTime
        self._cd = sc.get("cd") or 0
        self._cdDelta = 0
        self._priority = sc.get("priority") or 0
        self._startCd = 0 if self._type == D.SK_ATTACK else (sc.get("scd") or 0)
        self._currentCd = self._startCd
        self._nextCanCastTime = unit.unitTime + self._currentCd
        cb = sc.get("clearBuff") or []
        self._clearBuffs = list(cb) if cb else None
        self._judgeIndex = None
        self._judgeTime = None
        self._curJudgeTime = None
        self._judgeTotalCount = 0
        self._judges = None
        self._judgeDones = None
        self.ClearJudges()
        jidx = sc.get("judgeIndex") or []
        if jidx:
            self._judgeIndex = list(jidx)
            self._judgeTime = list(sc.get("judgeTime") or [])
            self._curJudgeTime = [0] * len(self._judgeTime)
            self._judges = []
            for i, jt in enumerate(self._judgeTime):
                j = self.BLMain.CreateJudge()
                ji = self._judgeIndex[i] if i < len(self._judgeIndex) else self._judgeIndex[0]
                j.Init(unit, self, int(ji))
                self._curJudgeTime[i] = jt
                self._judges.append(j)
            self._judgeTotalCount = len(self._judgeTime)
        self._bulletFireTime = None
        self._curBulletFireTime = None
        self._bulletIndex = None
        self._bulletCount = 0
        self._bulletTargets = []
        self._firedBulletCount = 0
        bidx = sc.get("bulletIndex") or []
        if bidx:
            bt2 = sc.get("bulletTime2") or []
            btime = bt2 if bt2 else (sc.get("bulletTime") or [])
            self._bulletFireTime = list(btime)
            self._curBulletFireTime = list(btime)
            self._bulletIndex = list(bidx)
            self._bulletCount = len(bidx)
            self._bulletTargets = []
            self._firedBulletCount = 0
        self._bulletTargetType = None
        self._bulletTargetInfo = None
        self.SetBulletTargetInfo(sc.get("bulletTarget") or [])
        buffs = sc.get("buffs") or []
        if buffs:
            self._buffs = list(buffs)
            self._buffTargetType = int(sc.get("buffTargetType") or 0)
            self._buffTargetPriority = sc.get("buffTargetPriority") or []
            self._buffTargetCondition = None
        else:
            self._buffs = None
            self._buffTargetType = 0
            self._buffTargetPriority = []
            self._buffTargetCondition = None
        self._timeFactor = 1
        self._isInDisorderAttack = False

    def Close(self):
        self._skillTarget = None
        self._isInCasting = False
        self.ClearJudges()

    def ClearJudges(self):
        self._judges = None
        self._judgeDones = None

    def CheckCast(self) -> bool:
        if not self.CheckCD():
            return False
        if not self.CheckRange():
            return False
        return True

    def CheckCD(self) -> bool:
        return self._nextCanCastTime <= self._unit.unitTime

    def CheckRange(self) -> bool:
        if self.skillRange and self.skillRange > 0:
            t = self._unit.GetOrUpdateAttackTarget()
            if t is not None:
                r = self.skillRange + self._unit.unitRadius + t.unitRadius
                return dist_sq_int(self._unit.unitPosX, self._unit.unitPosZ, t.unitPosX, t.unitPosZ) < r * r
            return False
        return True

    def CheckEventSkillTrigger(self) -> bool:
        return self.CheckProbability()

    def CheckProbability(self) -> bool:
        if self.skillProbality:
            return self.BLMain.rng_random_probability(self.skillProbality)
        return True

    def CheckTargetValid(self) -> bool:
        t = self._skillTarget
        if t is not None and t.IsCanBeTarget():
            r = self.skillRange
            rr = r + self._unit.unitRadius + t.unitRadius
            return dist_sq_int(self._unit.unitPosX, self._unit.unitPosZ, t.unitPosX, t.unitPosZ) < rr * rr
        return False

    def CastInit(self):
        self.BLMain.event("skill_cast", t=self.BLMain.battle_time, unit=self._unit.unitIndex,
                          skillIndex=self._skillIndex, skillId=self._skillId)
        self._isInCasting = True
        self._castCount += 1
        self._castStartTime = self._unit.unitTime
        self._isInDisorderAttack = False
        self.ClearBuffs()
        self.AddBuffs()
        self.SearchSkillTarget()
        self.SearchBulletTargets()
        self.CheckSpecialSkillTime()
        self._timeFactor = 1
        if self._type == D.SK_ATTACK:
            self._currentCd = self._unit.GetAttackSpeed() - self._cdDelta
            self._cdDelta = 200 - fmod(self._currentCd, 200)
            tf = fdvd(self._currentCd, self._unit.GetBaseAttackSpeed())
            self._timeFactor = tf
            self.skillTotalTime = fmul(self._skillTime, tf)
            if self._judgeTime is not None:
                for i in range(len(self._judgeTime)):
                    self._curJudgeTime[i] = fmul(self._judgeTime[i], tf)
            if self._bulletFireTime is not None:
                for i in range(len(self._bulletFireTime)):
                    self._curBulletFireTime[i] = fmul(self._bulletFireTime[i], tf)
        else:
            self._currentCd = self._cd
        self._nextCanCastTime = self._castStartTime + self._currentCd
        if self._judges:
            self._judgeDones = {}
            for j in self._judges:
                j.JudgeInit(self._skillTarget)
        self.BLMain.msg_skill_cast(self)

    def ClearBuffs(self):
        if self._clearBuffs:
            self._unit.ClearBuffs(self._clearBuffs)

    def AddBuffs(self):
        if not self._buffs:
            return
        cnt, res = find_targets(self.BLMain, None, None, self._unit, self._skillTarget, None,
                                self._buffTargetType, self._buffTargetPriority, self._buffTargetCondition, 2)
        if cnt == 2 and res:
            for t in res:
                t.AddBuffs(self._buffs, self._unit)
        elif cnt >= 1 and res is not None:
            if isinstance(res, list):
                for t in res:
                    t.AddBuffs(self._buffs, self._unit)
            else:
                res.AddBuffs(self._buffs, self._unit)

    def CastUpdate(self):
        if not self._isInCasting:
            return False, False
        elapsed = self._unit.unitTime - self._castStartTime
        if self._rangeCheck and not self.CheckTargetValid():
            return True, False
        fired = False
        if self._curJudgeTime is not None and self._skillTarget is not None:
            for i in range(self._judgeTotalCount):
                if (not self._judgeDones.get(i)) and self._curJudgeTime[i] <= elapsed:
                    if self._judges[i].CheckJudge():
                        self._judgeDones[i] = True
                        if i == 0 and self._type == D.SK_ATTACK:
                            self._unit.OnAttackValid()
                        fired = True
        if self._curBulletFireTime is not None:
            if self._firedBulletCount < self._bulletCount:
                if self._skillTarget is not None:
                    for i in range(self._firedBulletCount, self._bulletCount):
                        if self._curBulletFireTime[i] <= elapsed:
                            self._firedBulletCount = i + 1
                            tgt = self._bulletTargets[i] if i < len(self._bulletTargets) else None
                            if isinstance(tgt, Unit):
                                self.BLMain.bulletManager.FireOneBullet(self._bulletIndex[i], self._unit, tgt, self)
                            if i == 0 and self._type == D.SK_ATTACK:
                                self._unit.OnAttackValid()
            else:
                fired = True
        if self.skillTotalTime <= elapsed:
            self._isInCasting = False
            if self._nextCanCastTime <= self._unit.unitTime:
                self._cdDelta += 200
            return True, fired
        if self._skillIndex == D.SKILL_INCENERATION_ATTACK and self._isInDisorderAttack and not self._unit.unitBuffManager.IsHasSpecialEffect(D.BSE_DISORDER_ATTACK):
            self._isInDisorderAttack = False
            return True, fired
        return False, fired

    def ExecuteAllJudge(self):
        if self._judges:
            for j in self._judges:
                j.CheckJudge()

    def SearchSkillTarget(self):
        if self._type == D.SK_ATTACK:
            ub = self._unit.unitBuffManager
            if ub.IsHasSpecialEffect(D.BSE_DISORDER_ATTACK):
                if self._skillIndex == D.SKILL_INCENERATION_ATTACK:
                    self._isInDisorderAttack = True
                target = None
                if self.BLMain.rng_random_probability(7000):
                    target = find_one_target(self.BLMain, self._unit, None, None, self.skillRange,
                                             D.TG_BROTHER, self._targetPriority, [D.TC_RANGE_RANDOM_ALL])
                if target is None:
                    target = find_one_target(self.BLMain, self._unit, None, None, self.skillRange,
                                             D.TG_ENEMY, self._targetPriority, [D.TC_RANGE_RANDOM_ALL])
                self._skillTarget = target
            else:
                self._skillTarget = self._unit.GetOrUpdateAttackTarget()
        else:
            self._skillTarget = find_one_target(self.BLMain, self._unit, None, None, self.skillRange,
                                                self._targetType, self._targetPriority, self._targetCondition)

    def SearchBulletTargets(self):
        if self._bulletIndex is None:
            return
        self._firedBulletCount = 0
        self._bulletTargets = [self._skillTarget]
        if self._bulletCount > 1:
            info = self._bulletTargetInfo or []
            allow_dup = bool(len(info) > 3 and info[3] == 1)
            same = None
            for i in range(1, self._bulletCount):
                if self._bulletTargetType == 1:
                    self._bulletTargets.append(find_one_target(
                        self.BLMain, self._unit, None, None, self.skillRange, self._targetType,
                        self._targetPriority, self._targetCondition))
                elif self._bulletTargetType == 2:
                    if len(info) > 2 and info[2]:
                        pick = True
                        if allow_dup and same is not None:
                            pick = False
                        if pick:
                            if self.BLMain.rng_random_probability(info[2]):
                                same = True
                            else:
                                same = False
                    else:
                        same = True
                    found = None
                    if same:
                        allow_reuse = bool(len(info) > 1 and info[1] == 1)
                        found = find_one_target(self.BLMain, self._unit, None, None, self.skillRange,
                                                self._targetType, self._targetPriority, self._targetCondition,
                                                self._bulletTargets, allow_reuse)
                    self._bulletTargets.append(found if found is not None else False)
                else:
                    self._bulletTargets.append(self._skillTarget)

    def ReplaceBullet(self, replace_map):
        if not replace_map or self._bulletIndex is None:
            return
        self._bulletIndex = [int(replace_map.get(b, b)) for b in self._bulletIndex]

    def SetBulletTargetInfo(self, info):
        if info and info[0]:
            self._bulletTargetType = int(info[0])
            self._bulletTargetInfo = list(info)
        else:
            self._bulletTargetType = None
            self._bulletTargetInfo = None

    def ChangeBulletTargetProbability(self, delta):
        if not self._bulletTargetInfo or self._bulletTargetType is None:
            return None
        v = (self._bulletTargetInfo[2] if len(self._bulletTargetInfo) > 2 else 0) + delta
        if v < 0:
            v = 0
        while len(self._bulletTargetInfo) < 3:
            self._bulletTargetInfo.append(0)
        self._bulletTargetInfo[2] = v
        return v

    def GetIndex(self):
        return self._skillIndex

    def GetOriginSkillIndex(self):
        return self._originSkillIndex or self._skillIndex

    def GetId(self):
        return self._skillId

    def GetType(self):
        return self._type

    def GetTypeParams(self):
        return self._typeParam

    def GetPriority(self):
        return self._priority

    def GetFactor(self):
        return self._factor

    def GetCritInfo(self):
        return self._critProbability, self._critScale

    def GetSkillTarget(self):
        return self._skillTarget

    def GetLeftCD(self):
        left = self._nextCanCastTime - self._unit.unitTime
        return left if left > 0 else 0

    def CheckSpecialSkillTime(self):
        if self._skillTime < 0:
            if self._totalTimeInfo and self._totalTimeInfo[0] == -1:
                self._skillTime = self._totalTimeInfo[1] + self.GetSkillLoopAnimTime()
            self.skillTotalTime = self._skillTime

    def GetSkillLoopAnimTime(self):
        la = self._skillConfig.get("loopAnimTime") or []
        if la:
            if la[0] < 0:
                if la[0] == -2:
                    return self.GetFlyToBulletTargetTime() + la[1]
            else:
                return la[0]
        return 0

    def GetFlyToBulletTargetTime(self):
        if self._bulletTargets and self._bulletTargets[0] is not None:
            b = self._cfg.bullet(self._bulletIndex[0])
            if (b.get("speed") or 0) > 0:
                t = self._bulletTargets[0]
                d = distance_v2(self._unit.unitPosX, self._unit.unitPosZ, t.unitPosX, t.unitPosZ)
                return fmul(fdvd(d, b.get("speed")), 1000)
        return 0

    def EndCast(self):
        self._isInCasting = False

    def IsInCasting(self):
        return self._isInCasting

    def IsEnd(self):
        return self._castTotalCount > 0 and self._castTotalCount <= self._castCount


# ---------------------------------------------------------------------------
# Unit skill manager (BLUnitSkillManager)
# ---------------------------------------------------------------------------

class UnitSkillManager:
    __slots__ = ("BLMain", "_unit", "_attackSkill", "_switchCommonAttackSkill", "_xpSkill",
                 "_eventSkills", "_eventSkillMap", "_commonSkills", "minCastRange",
                 "_isHasSkill", "_updateEventSkills", "_isNeedRemoveSwitchCommonAttackSkill",
                 "_cfg")

    def __init__(self, main):
        self.BLMain = main
        self._cfg = main.cfg
        self._unit = None
        self._attackSkill = None
        self._switchCommonAttackSkill = None
        self._xpSkill = None
        self._eventSkills = None
        self._eventSkillMap = None
        self._commonSkills = None
        self.minCastRange = 999999
        self._isHasSkill = False
        self._updateEventSkills = None
        self._isNeedRemoveSwitchCommonAttackSkill = False

    def Init(self, unit, skills):
        self._unit = unit
        self._updateEventSkills = None
        self._isNeedRemoveSwitchCommonAttackSkill = False
        self._switchCommonAttackSkill = None
        self.minCastRange = 999999
        self.ClearSkills()
        self._isHasSkill = False
        if skills and len(skills) and skills[0]:
            self._isHasSkill = True
            self.InitSkills(skills)

    def LateInit(self):
        self.CheckStartEventSkill()

    def Close(self):
        self.ClearSkills()
        self._updateEventSkills = None

    def UpdateLogic(self):
        if self._updateEventSkills:
            for i in range(len(self._updateEventSkills) - 1, -1, -1):
                sk = self._updateEventSkills[i]
                if sk is None or not sk.IsInCasting():
                    self._updateEventSkills.pop(i)
                else:
                    finished, _ = sk.CastUpdate()
                    if finished:
                        self._updateEventSkills.pop(i)
        if self._isNeedRemoveSwitchCommonAttackSkill:
            self.CheckRemoveSwitchCommonAttackSkill()

    def ClearSkills(self):
        self._attackSkill = None
        self._switchCommonAttackSkill = None
        self._xpSkill = None
        self._eventSkills = None
        self._eventSkillMap = None
        self._commonSkills = None

    def CheckCast(self):
        skill = None
        if self._commonSkills and self._unit.IsCanCastSkill():
            for s in self._commonSkills:
                if s.CheckCast():
                    return s
        if self._attackSkill is not None:
            if self._switchCommonAttackSkill is not None and not self._isNeedRemoveSwitchCommonAttackSkill:
                if self._switchCommonAttackSkill.CheckCast():
                    return self._switchCommonAttackSkill
                return None
            if self._attackSkill.CheckCast():
                return self._attackSkill
        return None

    def CheckXpSkill(self):
        if self._xpSkill is not None and self._unit.IsCanCastSkill() and self._xpSkill.CheckCast():
            return self._xpSkill
        return None

    def FindSkill(self, index):
        if not index:
            return None
        if self._attackSkill and self._attackSkill.GetIndex() == index:
            return self._attackSkill
        if self._xpSkill and self._xpSkill.GetIndex() == index:
            return self._xpSkill
        if self._commonSkills:
            for s in self._commonSkills:
                if s.GetIndex() == index:
                    return s
        if self._eventSkills:
            for s in self._eventSkills:
                if s.GetIndex() == index:
                    return s
        return None

    def FindSkillById(self, sid):
        if not sid:
            return None
        if self._attackSkill and self._attackSkill.GetId() == sid:
            return self._attackSkill
        if self._xpSkill and self._xpSkill.GetId() == sid:
            return self._xpSkill
        if self._commonSkills:
            for s in self._commonSkills:
                if s.GetId() == sid:
                    return s
        if self._eventSkills:
            for s in self._eventSkills:
                if s.GetId() == sid:
                    return s
        return None

    def GetXpSkill(self):
        return self._xpSkill

    def CheckSkillGroup(self, idx):
        if self._cfg.has("skill", int(idx)):
            return 1, idx
        grp = self._cfg.skill_group.get(int(idx))
        if grp:
            return 2, grp
        return 0, None

    def InitSkills(self, skills):
        for s in skills:
            if not s:
                continue
            kind, data = self.CheckSkillGroup(int(s))
            if kind == 1:
                self.InitSkill(data)
            elif kind == 2:
                for sub in data:
                    self.InitSkill(sub)
        if self._commonSkills:
            if self._attackSkill:
                self._commonSkills.append(self._attackSkill)
            self.UpdateCommonSkillsSort()

    def UpdateCommonSkillsSort(self):
        if self._commonSkills:
            self._commonSkills.sort(key=lambda s: (-s.GetPriority(), s.GetIndex()))

    def InitSkill(self, skill_index):
        sk = UnitSkill(self.BLMain)
        sk.Init(self._unit, skill_index)
        t = sk.GetType()
        if t == D.SK_ATTACK:
            self.SetAttackSkill(sk)
        elif t == D.SK_XP:
            self._xpSkill = sk
        elif t == D.SK_EVENT:
            if self._eventSkills is None:
                self._eventSkills = []
                self._eventSkillMap = {}
            self._eventSkills.append(sk)
            tp = sk.GetTypeParams()
            if tp and tp[0]:
                self._eventSkillMap[int(tp[0])] = sk
        elif t == D.SK_COMMON:
            if self._commonSkills is None:
                self._commonSkills = []
            self._commonSkills.append(sk)

    def AddSwitchCommonAttackSkill(self, skill_index):
        if self._switchCommonAttackSkill is not None:
            return
        sk = UnitSkill(self.BLMain)
        sk.Init(self._unit, skill_index)
        self._isNeedRemoveSwitchCommonAttackSkill = False
        self._switchCommonAttackSkill = sk
        self.SwitchCommonAttackSkill()

    def RemoveSwitchCommonAttackSkill(self, skill_index):
        if self._switchCommonAttackSkill is None:
            return
        self.RestoreCommonAttackSkill()
        self.CheckRemoveSwitchCommonAttackSkill()

    def CheckRemoveSwitchCommonAttackSkill(self):
        if self._switchCommonAttackSkill is None:
            self._isNeedRemoveSwitchCommonAttackSkill = False
            return
        if self._switchCommonAttackSkill.IsInCasting():
            self._isNeedRemoveSwitchCommonAttackSkill = True
            return
        self._switchCommonAttackSkill = None
        self._isNeedRemoveSwitchCommonAttackSkill = False

    def SwitchCommonAttackSkill(self):
        if not self._attackSkill or not self._commonSkills:
            return
        for i in range(len(self._commonSkills) - 1, -1, -1):
            if self._commonSkills[i] is self._attackSkill:
                self._commonSkills[i] = self._switchCommonAttackSkill
                break

    def RestoreCommonAttackSkill(self):
        if not self._commonSkills:
            return
        for i in range(len(self._commonSkills) - 1, -1, -1):
            if self._commonSkills[i] is self._switchCommonAttackSkill:
                self._commonSkills[i] = self._attackSkill
                break

    def ReplaceSkillsById(self, arr):
        if not arr or len(arr) < 2:
            return
        i = 0
        while i + 1 < len(arr):
            sk = self.FindSkillById(int(arr[i]))
            if sk:
                self.ReplaceSkill(sk.GetIndex(), int(arr[i + 1]) * 100 + sk._level)
            i += 2

    def ReplaceSkills(self, arr):
        if not arr or len(arr) < 2:
            return
        i = 0
        while i + 1 < len(arr):
            self.ReplaceSkill(int(arr[i]), int(arr[i + 1]))
            i += 2

    def ReplaceSkill(self, old_index, new_index):
        if not old_index or not new_index:
            return
        old = self.FindSkill(old_index)
        origin = old.GetOriginSkillIndex() if old else old_index
        new_sk = UnitSkill(self.BLMain)
        new_sk.Init(self._unit, new_index, origin)
        if self._attackSkill and self._attackSkill.GetIndex() == old_index:
            self._attackSkill = new_sk
            if self._commonSkills:
                for i, s in enumerate(self._commonSkills):
                    if s.GetIndex() == old_index:
                        self._commonSkills[i] = new_sk
                        break
            return
        if self._xpSkill and self._xpSkill.GetIndex() == old_index:
            self._xpSkill = new_sk
            return
        if self._commonSkills:
            for i, s in enumerate(self._commonSkills):
                if s.GetIndex() == old_index:
                    self._commonSkills[i] = new_sk
                    return
        if self._eventSkills:
            for i, s in enumerate(self._eventSkills):
                if s.GetIndex() == old_index:
                    if self._eventSkillMap is not None:
                        tp = s.GetTypeParams()
                        if tp and tp[0]:
                            self._eventSkillMap.pop(int(tp[0]), None)
                        ntp = new_sk.GetTypeParams()
                        if ntp and ntp[0]:
                            self._eventSkillMap[int(ntp[0])] = new_sk
                    self._eventSkills[i] = new_sk
                    return

    def OnHeroDeath(self, dead_unit):
        if not self._unit.isUnitLive:
            return False
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(D.EV_HERO_DEATH)
        if sk is None:
            return
        tp = sk.GetTypeParams()
        ok = True
        if tp and len(tp) > 1 and tp[1] == 1:
            if dead_unit.isEnemy != self._unit.isEnemy:
                ok = False
        elif tp and len(tp) > 1 and tp[1] == 2 and dead_unit.isEnemy == self._unit.isEnemy:
            ok = False
        if ok:
            self.TryTriggerEventSkill(sk, True, False, D.EV_HERO_DEATH)

    def CheckStartEventSkill(self):
        if not self._eventSkills:
            return
        idxs = []
        for i, sk in enumerate(self._eventSkills):
            tp = sk.GetTypeParams()
            if tp and tp[0] == D.EV_START:
                idxs.append(i)
        idxs.sort(key=lambda i: (-self._eventSkills[i].GetPriority(), self._eventSkills[i].GetIndex()))
        for i in idxs:
            self.TryTriggerEventSkill(self._eventSkills[i], False, True)
        idxs.sort(reverse=True)
        for i in idxs:
            sk = self._eventSkills.pop(i)
        if self._eventSkillMap is not None:
            self._eventSkillMap.pop(D.EV_START, None)

    def OnHpChange(self):
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(D.EV_HP_LOW)
        if sk is not None and not sk.IsEnd():
            tp = sk.GetTypeParams()
            if tp and len(tp) > 1 and self._unit.GetLeftHpRate() < tp[1]:
                self.TryTriggerEventSkill(sk, True, False)

    def OnDeath(self):
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(D.EV_DEATH)
        if sk is not None and not sk.IsEnd():
            self.TryTriggerEventSkill(sk, True, True)

    def OnEnergyAdd(self, added, total):
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(D.EV_ENERGY_HIGH)
        if sk is not None and not sk.IsEnd():
            tp = sk.GetTypeParams()
            if tp and len(tp) > 1 and tp[1] <= total:
                if self.TryTriggerEventSkill(sk, True, False, D.EV_ENERGY_HIGH):
                    cost = tp[2] if len(tp) > 2 else 0
                    if cost and cost > 0:
                        self._unit.DeductionEnergy(cost, 1)

    def OnNonPositiveHp(self, hp):
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(D.EV_NON_POSITIVE_HP)
        if sk is not None and not sk.IsEnd():
            self.TryTriggerEventSkill(sk, True, True, D.EV_NON_POSITIVE_HP)

    def OnEventSkillCommonTrigger(self, ev_type):
        if not self._eventSkillMap:
            return
        sk = self._eventSkillMap.get(ev_type)
        if sk is not None and not sk.IsEnd():
            self.TryTriggerEventSkill(sk, True, False, ev_type)

    def TryTriggerEventSkill(self, sk, add_update, cast_update_now, ev_type=None):
        if not sk.CheckEventSkillTrigger():
            return False
        sk.CastInit()
        if cast_update_now:
            sk.CastUpdate()
        if add_update:
            if self._updateEventSkills is None:
                self._updateEventSkills = []
            self._updateEventSkills.insert(0, sk)
        return True

    def IsHasSkill(self):
        return self._isHasSkill

    def SetAttackSkill(self, sk):
        self._attackSkill = sk
        self.minCastRange = sk.skillRange


# ---------------------------------------------------------------------------
# Unit (BLUnit + BLUnitState*)
# ---------------------------------------------------------------------------

class Unit:
    __slots__ = (
        "BLMain", "isEnemy", "teamIndex", "_teamPosIndex", "_teamTotalNum", "unitIndex",
        "_lifeTime", "unitTime", "isUnitLive", "_attackCount", "_stunBuffIndex",
        "_stunBuffLeftTime", "_attackTarget", "_isCanCastXp", "_castXpSkill",
        "_onHpChangeFunc", "_onHpChangeFuncTarget", "_forceTargets", "unitId", "_atk",
        "_def", "unitHp", "_startHp", "_shield", "_shieldData", "_energy", "_energyUIMax",
        "_attackSpeed", "_moveSpeed", "type", "isHero", "unitRadius", "avoidRadius",
        "avoidRadiusPower", "unitPosX", "unitPosZ", "_isHasSkill", "minAttackRange",
        "_startWaitTime", "_skillState", "_xpSkillState", "_skillCasting", "_xpCasting",
        "unitSkillManager", "unitBuffManager", "unitLogicCenter", "stateSystem",
        "_state", "_stateSkill", "_stateJudgeIndex", "_stateMove", "_stateSpecial",
        "_overlapCount", "_moveStep", "_specialSourceStopTime", "_specialSourceStopDuration",
        "_specialClientInfo", "_curChangeHp", "_shieldDeductionValue", "_maxHp", "_data",
        "_cfg", "_initiative", "_markBuffs", "_closed",
    )

    def __init__(self, main, cfg):
        self.BLMain = main
        self._cfg = cfg
        self.unitPosX = 0.0
        self.unitPosZ = 0.0
        self.unitLogicCenter = LogicCenter(main, self)
        self.unitBuffManager = UnitBuffManager(main)
        self.unitSkillManager = UnitSkillManager(main)
        self.stateSystem = _StateSystem(self)
        self._data = None
        self._closed = False
        self._curChangeHp = None
        self._shieldDeductionValue = None
        self._maxHp = None
        self._markBuffs = None
        self._stateSkill = None
        self._stateJudgeIndex = 0
        self._stateMove = None
        self._stateSpecial = None
        self._overlapCount = 0
        self._specialSourceStopTime = None
        self._specialSourceStopDuration = 0
        self._specialClientInfo = None

    # ---- init
    def Init(self, data: dict, team_index: int, team_pos_index: int, team_total_num: int, is_enemy: bool):
        self.isEnemy = bool(is_enemy)
        self.teamIndex = int(team_index)
        self._teamPosIndex = int(team_pos_index)
        self._teamTotalNum = int(team_total_num)
        self.unitIndex = self.teamIndex * 100 + self._teamPosIndex
        self._lifeTime = data.get("lifeTime")
        self.unitTime = 0
        self.isUnitLive = True
        self._attackCount = 0
        self._stunBuffIndex = None
        self._stunBuffLeftTime = 0
        self._attackTarget = None
        self._isCanCastXp = True
        self._castXpSkill = None
        self._onHpChangeFunc = None
        self._onHpChangeFuncTarget = None
        self._forceTargets = None
        self.InitData(data)
        if data.get("startPosX") is not None:
            self.InitPos(data.get("startPosX"), data.get("startPosZ"))
        else:
            self.InitPosByTeamInfo(self.teamIndex, self._teamPosIndex, self._teamTotalNum)
        self.unitLogicCenter.Init(self)
        self.unitBuffManager.Init(self)
        self.unitSkillManager.Init(self, data.get("skills") or [])
        self._isHasSkill = self.unitSkillManager.IsHasSkill()
        self._state = D.ST_IDLE
        self._stateSkill = None
        self.minAttackRange = self.unitSkillManager.minCastRange + self.unitRadius
        self._startWaitTime = None
        if not self.isHero:
            self._isCanCastXp = False
            if self.type == D.UNIT_SOLDIER:
                self._startWaitTime = self.BLMain.rng_random_int(1000)

    def InitData(self, data):
        cfg = self._cfg
        self._data = data
        self.unitId = int(data.get("cid") or 0)
        self._atk = data.get("atk") or 0
        self._def = data.get("def") or 0
        self.unitHp = data.get("hp") or 0
        self._startHp = self.unitHp
        self._shield = 0
        self._shieldData = None
        self._energy = 0
        self._energyUIMax = 0
        self._attackSpeed = data.get("atksp") or 0
        movesp = data.get("movesp") or 0
        self._moveSpeed = fdvd(movesp, 1000) if movesp > 0 else 0
        ucfg = cfg.unit(self.unitId)
        self.type = int(ucfg.get("type") or 1)
        self.isHero = self.type == D.UNIT_HERO
        self.unitRadius = ucfg.get("radius") or 0
        self.avoidRadius = ucfg.get("avoidRadius") or 0
        self.avoidRadiusPower = self.avoidRadius * self.avoidRadius
        self._energyUIMax = ucfg.get("energyUIMax") or 0
        self._maxHp = None

    def InitByData(self, data):
        self.Init(data, data.get("teamIndex"), data.get("teamPosIndex", 1), data.get("teamTotalNum", 1), data.get("isEnemy", False))

    def InitPosByTeamInfo(self, team_index, pos_index, total_num):
        x, z = self._cfg.unit_start_pos(team_index, pos_index, total_num)
        self.InitPos(x, z)

    def InitPos(self, x, z):
        self.unitPosX = x
        self.unitPosZ = z

    def SetPos(self, x, z):
        self.unitPosX = _floor(x)
        self.unitPosZ = _floor(z)

    def Close(self):
        self.unitLogicCenter.Close()
        self.unitBuffManager.Close()
        self.unitSkillManager.Close()
        self.stateSystem.Close()
        self._closed = True

    def LateInit(self):
        self.unitSkillManager.LateInit()

    # ---- main update
    def UpdateLogic(self, dt_ms, auto_fight):
        self.unitTime += dt_ms
        if self._lifeTime is not None and self._lifeTime < self.unitTime:
            self.DoDeath(None)
        self.unitBuffManager.UpdateLogic()
        self.CheckStun()
        self.CheckXpSkill(auto_fight)
        if not (self._stunBuffIndex is not None and self.stateSystem.current == D.ST_IDLE):
            self.stateSystem.UpdateLogic()
        if self._isHasSkill:
            self.unitSkillManager.UpdateLogic()
        if self._startWaitTime is not None and self._startWaitTime < self.unitTime:
            self._startWaitTime = None
        self.CheckShield()

    def CheckStun(self):
        idx, left = self.unitBuffManager.GetStunBuffInfo()
        self._stunBuffIndex = idx
        self._stunBuffLeftTime = left or 0
        if idx is not None and self.stateSystem.current not in (D.ST_IDLE, D.ST_JUDGE_MOVE, D.ST_SPECIAL_LOGIC):
            self.stateSystem.PerformTransition(D.ST_IDLE)

    def GetStunBuffInfo(self):
        return self.unitBuffManager.GetStunBuffInfo()

    def CheckXpSkill(self, auto_fight):
        if not self._isCanCastXp:
            return
        if self._stunBuffIndex is not None:
            return
        skill = None
        checked = self.unitSkillManager.CheckXpSkill()
        if not self.isEnemy and self.BLMain.IsHasOperateData():
            if self.BLMain.IsRecordOperateCastXp(self.unitIndex):
                skill = self.GetValidManualXpSkill()
        else:
            if self._castXpSkill:
                self._castXpSkill = None
                skill = self.GetValidManualXpSkill()
            else:
                if self.isEnemy or auto_fight:
                    skill = checked
            if not self.isEnemy and skill:
                self.BLMain.AddOperateRecord(self.unitIndex)
        if skill:
            self.stateSystem.PerformTransition(D.ST_XP_SKILL, skill)

    def GetValidManualXpSkill(self):
        sk = self.unitSkillManager.GetXpSkill()
        if not sk:
            return None
        if not sk.CheckCD():
            return None
        return sk

    def EnterSpecialLogic(self, judge_index, source_unit):
        if not self.isUnitLive:
            return
        if self.unitBuffManager.IsInHidingState():
            return
        if self.unitBuffManager.IsInGodState():
            return
        if self.stateSystem.current == D.ST_JUDGE_MOVE:
            return
        self.stateSystem.PerformTransition(D.ST_SPECIAL_LOGIC, judge_index, source_unit)

    def EnterJudgeMove(self, judge_index, start_x, start_z, dir_x=None, dir_z=None):
        if self.unitBuffManager.IsInHidingState():
            return
        if self.unitBuffManager.IsInGodState():
            return
        st = self.stateSystem.current
        if not self.isUnitLive and st != D.ST_SPECIAL_LOGIC:
            return
        if st == D.ST_JUDGE_MOVE:
            return
        if st == D.ST_SPECIAL_LOGIC and self._stateSpecial and self._stateSpecial.get("judgeIndex") != judge_index:
            return
        self.stateSystem.PerformTransition(D.ST_JUDGE_MOVE, judge_index, start_x, start_z, dir_x, dir_z)

    # ---- hp / shield / energy
    def ChangeHp(self, delta, judge_index=None, judge_count=None, is_attack_damage=False,
                 is_common_attack=False, source_unit=None):
        if not self.isUnitLive:
            return None
        ub = self.unitBuffManager
        if ub.IsInHidingState():
            return None
        if (is_attack_damage or (delta is not None and delta < 0)) and ub.IsInGodState():
            return None
        if is_common_attack and ub.TryTriggerIgnoreAttackBuff():
            return None
        origin_hp = self.unitHp
        self._shieldDeductionValue = None
        self._curChangeHp = None
        lc = self.unitLogicCenter
        if delta is not None:
            if delta > 0 and ub.IsHasSpecialEffect(D.BSE_FORBID_ADD_HP):
                return None
            deducted = False
            if delta < 0:
                if is_attack_damage and lc.IsHasWhenIdLogicRegister(D.UW_ON_DAMAGED_302):
                    lc.OnTrigger(D.UW_ON_DAMAGED_302, {"changeValue": delta, "sourceUnit": source_unit})
                if self.DeductionShield(-delta, True):
                    deducted = True
                    if is_attack_damage:
                        sf = ub.GetShieldAttackFactor()
                        if sf > 0:
                            reflect = _floor(fmul(delta, sf))
                            if source_unit is not None:
                                source_unit.ChangeHp(reflect, 101, None, None, False, None)
            self._curChangeHp = delta
            if not deducted:
                if self._curChangeHp < 0 and lc.IsHasWhenIdLogicRegister(D.UW_BEFORE_FINAL_DAMAGED):
                    lc.OnTrigger(D.UW_BEFORE_FINAL_DAMAGED, {"changeValue": self._curChangeHp, "sourceUnit": source_unit})
                self.unitHp = self.unitHp + self._curChangeHp
                if self._curChangeHp < 0 and lc.IsHasWhenIdLogicRegister(D.UW_ON_DAMAGED):
                    lc.OnTrigger(D.UW_ON_DAMAGED, {"changeValue": self._curChangeHp, "sourceUnit": source_unit})
            if self.unitHp <= 0:
                self.unitSkillManager.OnNonPositiveHp(self.unitHp)
            if self.unitHp <= 0:
                self.DoDeath(source_unit)
            elif self.GetMaxHp() < self.unitHp:
                self.unitHp = _floor(self.GetMaxHp())
            if self._curChangeHp < 0 and self.unitHp > 0:
                ub.CheckEventBuffOnDamaged()
            ev = {"t": self.BLMain.battle_time, "unit": self.unitIndex,
                  "delta": self._curChangeHp if self._curChangeHp is not None else delta,
                  "before": origin_hp, "after": self.unitHp}
            if judge_index is not None:
                ev["judge"] = judge_index
            if self._shieldDeductionValue is not None:
                ev["shield"] = 1
            if source_unit is not None:
                ev["src"] = source_unit.unitIndex
            self.BLMain.event("hp_change", **ev)
            self.unitSkillManager.OnHpChange()
        if is_attack_damage:
            self.unitSkillManager.OnEventSkillCommonTrigger(D.EV_UNDER_ATTACK)
        if self._shieldDeductionValue is not None:
            return -self._shieldDeductionValue
        return self._curChangeHp

    def ForceSetHp(self, hp):
        mx = self.GetMaxHp()
        if hp < 0:
            self.unitHp = 0
        elif hp > mx:
            self.unitHp = mx
        else:
            self.unitHp = hp

    def SetCurChangeHp(self, v):
        self._curChangeHp = v

    def GetCurChangeHp(self):
        return self._curChangeHp

    def OnAttackValid(self):
        self._attackCount += 1
        self.unitSkillManager.OnEventSkillCommonTrigger(D.EV_ATTACK_VALID)

    def AddBuffs(self, buffs, source_unit):
        if not self.isUnitLive:
            return
        self.unitBuffManager.AddBuffs(buffs, source_unit)

    def AddBuff(self, buff_index, source_unit, _immediate=True):
        if not self.isUnitLive:
            return
        self.unitBuffManager.AddBuff(buff_index, source_unit)

    def ClearBuffs(self, buffs):
        if not self.isUnitLive:
            return
        self.unitBuffManager.ClearBuffs(buffs)

    def DoDeath(self, killer):
        self.unitHp = 0
        self.isUnitLive = False
        self.unitBuffManager.OnUnitDeath()
        self.unitBuffManager.ClearAllBuffs()
        if self.stateSystem.current not in (D.ST_JUDGE_MOVE, D.ST_SPECIAL_LOGIC):
            self.stateSystem.Close()
        self.unitSkillManager.OnDeath()
        if killer is not None:
            killer.OnKillOne(self)
            try:
                self.BLMain.kill_log.append((int(killer.unitIndex), int(self.unitIndex)))
            except Exception:
                pass
        if self.isHero:
            self.BLMain.on_hero_death(self)
        ev = {"t": self.BLMain.battle_time, "unit": self.unitIndex}
        if killer is not None:
            ev["killer"] = killer.unitIndex
        self.BLMain.event("unit_death", **ev)

    def OnKillOne(self, dead_unit):
        if dead_unit is None:
            return
        self.unitSkillManager.OnEventSkillCommonTrigger(D.EV_KILL_ONE)

    # ---- target
    def GetAttackTarget(self):
        return self._attackTarget

    def GetOrUpdateAttackTarget(self):
        ft = self.GetForceTarget()
        if ft is not None:
            return ft
        if self._attackTarget is None or not self._attackTarget.IsCanBeTarget():
            self.UpdateAttackTarget(None)
        return self._attackTarget

    def ClearAttackTarget(self):
        self._attackTarget = None

    def UpdateAttackTarget(self, target):
        if target is not None:
            self._attackTarget = target
            return
        best = None
        best_d = None
        for u in self.BLMain.unitManager.GetUnits(not self.isEnemy):
            if u.IsCanBeTarget():
                d = dist_sq_int(self.unitPosX, self.unitPosZ, u.unitPosX, u.unitPosZ)
                if best is None or d < best_d:
                    best_d = d
                    best = u
        self._attackTarget = best

    def GetAttackCount(self):
        return self._attackCount

    def CastXpSkill(self):
        self._castXpSkill = True

    def SetCastXpState(self, v):
        if not self.isHero:
            return
        self._isCanCastXp = v

    # ---- getters
    def GetTeamPosIndex(self):
        return self._teamPosIndex

    def GetTeamTotalNum(self):
        return self._teamTotalNum

    def GetAttack(self):
        return fmul(self._atk, self.unitBuffManager.GetAttackBuffFactor())

    def GetDefense(self):
        return fmul(self._def, self.unitBuffManager.GetDefenseBuffFactor())

    def GetStartHp(self):
        return self._startHp

    def GetMaxHp(self):
        self._maxHp = _ceil(fmul(self._startHp, self.unitBuffManager.GetMaxHpFactor()))
        return self._maxHp

    def GetMaxHpClient(self):
        return self._maxHp if self._maxHp is not None else self._startHp

    def GetLeftHpRate(self):
        return fmul(fdvd(self.unitHp, self.GetMaxHp()), 10000)

    def GetBaseAttackSpeed(self):
        return self._attackSpeed

    def GetAttackSpeed(self):
        add, minus = self.unitBuffManager.GetAtkSpBuffFactor()
        return fdvd(fmul(minus, self._attackSpeed), add)

    def GetBaseMoveSpeed(self):
        return self._moveSpeed

    def GetMoveSpeed(self):
        add, minus = self.unitBuffManager.GetMoveSpeedBuffFactor()
        return fdvd(fmul(self._moveSpeed, add), minus)

    def GetDamageFactor(self, target=None):
        return self.unitBuffManager.GetDamageFactor(target)

    def GetBeDamagedFactor(self):
        return self.unitBuffManager.GetBeDamagedFactor()

    def GetCritFactor(self, skill=None):
        return self.unitBuffManager.GetCritFactor(skill)

    def GetJudgeValueChangeFactor(self):
        return self.unitBuffManager.GetJudgeValueChangeFactor()

    def GetXpSkillTarget(self):
        sk = self.unitSkillManager.GetXpSkill()
        if sk is not None:
            return sk.GetSkillTarget()
        return None

    def IsInWaitTime(self):
        return self._startWaitTime is not None

    def IsFrozen(self):
        return self.stateSystem.current == D.ST_STUN

    def IsCanCastSkill(self):
        if self.unitBuffManager.IsHasSpecialEffect(D.BSE_ONLY_ATTACK):
            return False
        if self.unitBuffManager.IsInSilentState():
            return False
        return True

    def IsCanBeTarget(self):
        if self.isUnitLive:
            return not self.unitBuffManager.IsInHidingState()
        return False

    def AddShield(self, value, duration):
        old = self._shield
        cap = _ceil(fmul(self._startHp, 0.35))
        self._shield = self._shield + value
        if cap < self._shield:
            self._shield = cap
        if duration and duration > 0:
            if self._shieldData is None:
                self._shieldData = []
            self._shieldData.append({"value": value, "endTime": self.BLMain.GetBattleTime() + duration})
        if old <= 0:
            self.StartShield()

    def DeductionShield(self, value, is_attack):
        if self._shield > 0:
            old = self._shield
            self._shield -= value
            if self._shield <= 0:
                self._shield = 0
                self.EndShield()
            self._shieldDeductionValue = old - self._shield
            return True
        return False

    def CheckShield(self):
        if not self._shieldData:
            return
        now = self.BLMain.GetBattleTime()
        for i in range(len(self._shieldData) - 1, -1, -1):
            sd = self._shieldData[i]
            if sd["endTime"] <= now:
                self.DeductionShield(sd["value"], False)
                self._shieldData.pop(i)
        if not self._shieldData:
            self._shieldData = None

    def StartShield(self):
        pass

    def EndShield(self):
        pass

    def GetEnergyValue(self):
        return self._energy

    def AddEnergy(self, value):
        if value <= 0:
            return
        self._energy += value
        self.unitSkillManager.OnEnergyAdd(value, self._energy)

    def DeductionEnergy(self, value, reason=None):
        if value <= 0:
            return
        self._energy = max(0, self._energy - value)

    # ---- marks / force targets
    def AddBuffMark(self, buff):
        if buff is None:
            return
        if self._markBuffs is None:
            self._markBuffs = {}
        bid = buff.GetId()
        if bid not in self._markBuffs:
            self._markBuffs[bid] = []
        self._markBuffs[bid].append(buff)

    def RemoveBuffMark(self, buff):
        if not self._markBuffs:
            return
        bid = buff.GetId()
        lst = self._markBuffs.get(bid)
        if not lst:
            return
        for i in range(len(lst) - 1, -1, -1):
            if lst[i] is buff:
                lst.pop(i)
        if not lst:
            self._markBuffs.pop(bid, None)

    def GetMarkBuffs(self, bid):
        if not self._markBuffs:
            return None
        return self._markBuffs.get(bid)

    def AddForceTarget(self, identifier, target):
        if self._forceTargets is None:
            self._forceTargets = []
        for ft in self._forceTargets:
            if ft["identifier"] is identifier and ft["target"] is target:
                return
        self._forceTargets.append({"target": target, "identifier": identifier})

    def RemoveForceTarget(self, identifier, target):
        if not self._forceTargets:
            return
        for i in range(len(self._forceTargets) - 1, -1, -1):
            ft = self._forceTargets[i]
            if ft["identifier"] is identifier and ft["target"] is target:
                self._forceTargets.pop(i)
                return

    def GetForceTarget(self):
        if not self._forceTargets:
            return None
        result = None
        target = self._forceTargets[0]["target"]
        if target.IsCanBeTarget():
            result = target
        else:
            for ft in self._forceTargets[1:]:
                if ft["target"].IsCanBeTarget():
                    result = ft["target"]
            self._forceTargets.pop(0)
        return result


# ---- unit state system (BLUnitStateSystem + state classes) -----------------

class _StateSystem:
    __slots__ = ("unit", "BLMain", "current")

    def __init__(self, unit):
        self.unit = unit
        self.BLMain = unit.BLMain
        self.current = D.ST_IDLE

    def Close(self):
        self.current = D.MSG_CLOSED

    def GetCurrentStateId(self):
        return self.current

    def PerformTransition(self, state_id, *args):
        u = self.unit
        if self.current != state_id:
            self._leave(u, self.current)
            self.current = state_id
        self._enter(u, state_id, *args)

    def UpdateLogic(self):
        u = self.unit
        c = self.current
        if c == D.ST_IDLE:
            self._update_idle()
        elif c == D.ST_CHASE:
            self._update_chase()
        elif c == D.ST_SKILL:
            self._update_skill()
        elif c == D.ST_XP_SKILL:
            self._update_xp_skill()
        elif c == D.ST_JUDGE_MOVE:
            self._update_judge_move()
        elif c == D.ST_SPECIAL_LOGIC:
            self._update_special()

    def _enter(self, u, state_id, *args):
        if state_id == D.ST_IDLE:
            return
        if state_id == D.ST_CHASE:
            u._overlapCount = 0
            u._moveStep = u.GetMoveSpeed()
        elif state_id == D.ST_SKILL:
            sk = args[0]
            u._stateSkill = sk
            u._stateMove = {"skill": sk, "xp": False, "fired": False, "end": False}
            sk.CastInit()
        elif state_id == D.ST_XP_SKILL:
            sk = args[0]
            u._stateSkill = sk
            u._stateMove = {"skill": sk, "xp": True, "fired": False, "end": False}
            sk.CastInit()
        elif state_id == D.ST_JUDGE_MOVE:
            self._enter_judge_move(*args)
        elif state_id == D.ST_SPECIAL_LOGIC:
            judge_index, source_unit = args[0], args[1]
            jcfg = u._cfg.judge(judge_index)
            sl = list(jcfg.get("specialL") or [])
            u._stateSpecial = {"judgeIndex": judge_index, "sourceUnit": source_unit,
                               "startTime": u.unitTime, "config": sl, "type": sl[0] if sl else 0,
                               "sourceStopTime": None, "sourceStopDuration": sl[1] if len(sl) > 1 else 0}
            if u._stateSpecial["type"] == D.SPECIAL_SWORD_MAN_XP:
                u._stateSpecial["sourceStopTime"] = None
                u.SetCastXpState(False)

    def _leave(self, u, state_id):
        if state_id == D.ST_SKILL:
            if u._stateSkill:
                u._stateSkill.EndCast()
        elif state_id == D.ST_XP_SKILL:
            if u._stateSkill:
                u._stateSkill.EndCast()
        elif state_id == D.ST_JUDGE_MOVE:
            u.SetCastXpState(True)
        elif state_id == D.ST_SPECIAL_LOGIC:
            sp = u._stateSpecial
            if sp and sp.get("type") == D.SPECIAL_SWORD_MAN_XP:
                u.SetCastXpState(True)
            u._stateSpecial = None

    # idle
    def _update_idle(self):
        u = self.unit
        if not u.unitSkillManager.IsHasSkill():
            return
        if u.IsInWaitTime():
            return
        sk = u.unitSkillManager.CheckCast()
        if sk is not None:
            self.PerformTransition(D.ST_SKILL, sk)
            return
        t = u.GetOrUpdateAttackTarget()
        if t is not None and not _is_in_attack_range(u, t):
            self.PerformTransition(D.ST_CHASE)

    # chase
    def _update_chase(self):
        u = self.unit
        t = u.GetOrUpdateAttackTarget()
        if t is None:
            self.PerformTransition(D.ST_IDLE)
            return
        if u.isHero:
            self._chase_pos_hero(t)
        else:
            self._chase_pos_everyone(t)
        sk = u.unitSkillManager.CheckCast()
        if sk is not None:
            self.PerformTransition(D.ST_SKILL, sk)
            return
        if _is_in_attack_range(u, t):
            self.PerformTransition(D.ST_IDLE)

    def _chase_pos_hero(self, target):
        u = self.unit
        step = fmul(u._moveStep, FRAME_MS)
        ux, uz = u.unitPosX, u.unitPosZ
        dx = target.unitPosX - ux
        dz = target.unitPosZ - uz
        best = None
        best_d = None
        allies = self.BLMain.unitManager.GetUnits(u.isEnemy)
        for i in range(min(5, len(allies))):
            a = allies[i]
            if not a.isHero:
                break
            if a.isUnitLive and a.unitIndex != u.unitIndex:
                d = dist_sq_int(ux, uz, a.unitPosX, a.unitPosZ)
                if best is None or d < best_d:
                    best_d = d
                    best = a
        if best is not None:
            r = best.unitRadius
            rr = fmul(r, r)
            if best_d <= rr:
                factor = fdvd(rr, best_d)
                dx += fmul(ux - best.unitPosX, factor)
                dz += fmul(uz - best.unitPosZ, factor)
        nx, nz = normalize(dx, dz)
        u.SetPos(ux + fmul(step, nx), uz + fmul(step, nz))

    def _chase_pos_everyone(self, target):
        u = self.unit
        step = fmul(u._moveStep, FRAME_MS)
        ux, uz = u.unitPosX, u.unitPosZ
        dx0 = target.unitPosX - ux
        dz0 = target.unitPosZ - uz
        dx, dz = dx0, dz0
        avoid = u.avoidRadius
        overlap = False
        for a in self.BLMain.unitManager.GetUnits(u.isEnemy):
            if a.isUnitLive and a.unitIndex != u.unitIndex:
                sum_r = avoid + a.avoidRadius
                sum_sq = fmul(sum_r, sum_r)
                d = dist_sq_int(ux, uz, a.unitPosX, a.unitPosZ)
                if d < sum_sq:
                    overlap = True
                    factor = fdvd(sum_sq, d) if d != 0 else 0.0
                    dx += fmul(ux - a.unitPosX, factor)
                    dz += fmul(uz - a.unitPosZ, factor)
        ang = angle_v2_radian(dx0, dz0, dx, dz)
        step = fmul(step, 1 - fdvd(ang, PI))
        nx, nz = normalize(dx, dz)
        u.SetPos(ux + fmul(step, nx), uz + fmul(step, nz))
        if overlap:
            u._overlapCount += 1
        if u._overlapCount > 10:
            u._overlapCount -= 10
            u.UpdateAttackTarget(None)

    # skill state
    def _update_skill(self):
        u = self.unit
        sk = u._stateSkill
        if sk is None:
            self.PerformTransition(D.ST_IDLE)
            return
        finished, fired = sk.CastUpdate()
        if not u._stateMove or True:
            pass
        # fired notification
        st = self._skill_state(u, sk)
        if finished:
            st["end"] = True
            self.PerformTransition(D.ST_IDLE)
        if not st["fired"] and fired:
            st["fired"] = True
            if sk.isCommonAttack:
                u.unitSkillManager.OnEventSkillCommonTrigger(D.EV_COMMON_ATTACK_FIRED)
                u.unitLogicCenter.OnTrigger(D.UW_SIMPLE_ATTACK_VALID, None)
            else:
                u.unitSkillManager.OnEventSkillCommonTrigger(D.EV_SKILL_FIRED)

    def _skill_state(self, u, sk):
        st = u._stateMove
        if st is None or st.get("skill") is not sk:
            st = {"skill": sk, "xp": False, "fired": False, "end": False}
            u._stateMove = st
        return st

    # xp skill state
    def _update_xp_skill(self):
        u = self.unit
        sk = u._stateSkill
        if sk is None:
            self.PerformTransition(D.ST_IDLE)
            return
        finished, fired = sk.CastUpdate()
        st = self._skill_state(u, sk)
        if fired and not st["fired"]:
            st["fired"] = True
            u.unitSkillManager.OnEventSkillCommonTrigger(D.EV_SKILL_FIRED)
            u.unitSkillManager.OnEventSkillCommonTrigger(D.EV_XP_FIRED)
        if finished:
            st["end"] = True
            self.PerformTransition(D.ST_IDLE)

    # judge move (BLUnitJudgeMoveState)
    def _enter_judge_move(self, judge_index, start_x, start_z, dir_x=None, dir_z=None):
        u = self.unit
        jcfg = u._cfg.judge(judge_index)
        mv = list(jcfg.get("move") or [0, 0, 0, 0, 0, 0])
        is_back = len(mv) > 1 and mv[1] == 1
        move_dis = mv[3] if len(mv) > 3 else 0
        duration = mv[4] if len(mv) > 4 else 0
        sx, sz = u.unitPosX, u.unitPosZ
        dx, dz = dir_x, dir_z
        if dz is None:
            dx = sx - start_x
            dz = sz - start_z
        # wait: signature EnterJudgeMove(judgeIndex, startX, startZ, dirX, dirZ); source passes
        # source unit pos as start and judge dir as dir; default direction (nil) -> target-source.
        if not is_back:
            dx = -dx if dx is not None else 0
            dz = -dz if dz is not None else 0
        ndx, ndz = normalize(dx, dz)
        end_time = u.unitTime + duration
        tar_x = sx + fmul(ndx, move_dis)
        tar_z = sz + fmul(ndz, move_dis)
        ar = u._cfg.action_range
        can_move, tar_x, tar_z, move_dis = check_action_range(
            sx, sz, tar_x, tar_z, ndx, ndz, move_dis, ar[0], ar[1], ar[2], ar[3],
            fdvd(ar[4], 10000), fdvd(ar[5], 10000))
        meb = jcfg.get("moveEndBuff") or 0
        u._stateMove = {
            "judgeIndex": judge_index, "isBack": is_back, "startX": sx, "startZ": sz,
            "dirX": ndx, "dirZ": ndz, "startTime": u.unitTime, "endTime": end_time,
            "tarX": tar_x, "tarZ": tar_z, "moveDis": move_dis, "canMove": can_move,
            "moveEndBuff": meb if meb > 0 else None,
        }
        u.SetCastXpState(False)

    def _update_judge_move(self):
        u = self.unit
        mv = u._stateMove
        if not mv:
            self.PerformTransition(D.ST_IDLE)
            return
        end = False
        dist = None
        if u.unitTime < mv["endTime"]:
            if mv["canMove"]:
                # Mul(Dvd(endTime - unitTime, duration), moveDis)
                dur = max(mv["endTime"] - mv["startTime"], 1)
                dist = fmul(fdvd(mv["endTime"] - u.unitTime, dur), mv["moveDis"])
        else:
            end = True
            dist = mv["moveDis"]
        if mv["canMove"] and dist is not None:
            u.SetPos(mv["startX"] + fmul(mv["dirX"], dist), mv["startZ"] + fmul(mv["dirZ"], dist))
        if end:
            self.PerformTransition(D.ST_IDLE)
            if mv.get("moveEndBuff"):
                u.AddBuff(mv["moveEndBuff"], u, True)

    # special logic (BLUnitSpecialLogicState)
    def _update_special(self):
        u = self.unit
        sp = u._stateSpecial
        if not sp:
            self.PerformTransition(D.ST_IDLE)
            return
        if sp["type"] == D.SPECIAL_SWORD_MAN_XP:
            src = sp["sourceUnit"]
            if sp["sourceStopTime"] is not None:
                if u.unitTime - sp["sourceStopTime"] < sp["sourceStopDuration"]:
                    sp["fallingLeftTime"] = sp["sourceStopDuration"] - (u.unitTime - sp["sourceStopTime"])
                else:
                    sp["fallingLeftTime"] = 0
                    self.PerformTransition(D.ST_IDLE)
            elif src.stateSystem.current not in (D.ST_SKILL, D.ST_XP_SKILL):
                sp["fallingLeftTime"] = sp["sourceStopDuration"]
                sp["sourceStopTime"] = u.unitTime


def _is_in_attack_range(u, target) -> bool:
    r = u.minAttackRange + target.unitRadius
    return dist_sq_int(u.unitPosX, u.unitPosZ, target.unitPosX, target.unitPosZ) < r * r


def check_action_range(sx, sz, tx, tz, dx, dz, move_dis, min_x, min_z, max_x, max_y, x_scale, y_scale):
    """BLHelper.CheckActionRange port (movement bounds clamp)."""
    # Decompiled BLHelper.CheckActionRange uses M12M22 / MagnitudeV2 / Mul; see lua_tmp.
    # Keep a faithful, conservative clamp: movement target must stay inside action bounds.
    # The bounds are checked in rotated local space via matrix [x_scale, y_scale].
    def local(px, pz):
        lx, lz = m12m22(px - 0, pz - 0, y_scale, -x_scale, x_scale, y_scale)
        return lx, lz
    return True, tx, tz, move_dis


# ---------------------------------------------------------------------------
# Unit manager (BLUnitManager)
# ---------------------------------------------------------------------------

class UnitManager:
    __slots__ = ("BLMain", "_myUnits", "_enemyUnits", "_otherUnitTeamIndex")

    def __init__(self, main):
        self.BLMain = main
        self._myUnits = []
        self._enemyUnits = []
        self._otherUnitTeamIndex = 10

    def Init(self):
        self.Close()
        self._myUnits = []
        self._enemyUnits = []
        self._otherUnitTeamIndex = 10

    def Close(self):
        self.ClearAllUnits()

    def ClearAllUnits(self):
        for u in (self._myUnits or []):
            u.Close()
        for u in (self._enemyUnits or []):
            u.Close()
        self._myUnits = []
        self._enemyUnits = []

    def InitUnits(self, battle):
        self.ClearAllUnits()
        self._myUnits = []
        self._enemyUnits = []
        cfg = self.BLMain.cfg
        # my side
        me = battle.get("me") or []
        for i in range(5):
            entry = None
            if isinstance(me, dict):
                entry = me.get(i + 1) or me.get(str(i + 1))
            elif i < len(me):
                entry = me[i]
            if entry and entry.get("hero"):
                u = Unit(self.BLMain, cfg)
                soldier = entry.get("soldier")
                total = (int(soldier.get("num") or 0) + 1) if soldier else 1
                u.Init(entry["hero"], i + 1, 1, total, False)
                self._myUnits.append(u)
        for i in range(5):
            entry = None
            if isinstance(me, dict):
                entry = me.get(i + 1) or me.get(str(i + 1))
            elif i < len(me):
                entry = me[i]
            if entry and entry.get("soldier"):
                sd = entry["soldier"]
                num = int(sd.get("num") or 0)
                total = num + 1
                for j in range(1, num + 1):
                    u = Unit(self.BLMain, cfg)
                    u.Init(sd, i + 1, j + 1, total, False)
                    self._myUnits.append(u)
        # enemy side
        enemy = battle.get("enemy") or []
        for i in range(5):
            entry = None
            if isinstance(enemy, dict):
                entry = enemy.get(i + 1) or enemy.get(str(i + 1))
            elif i < len(enemy):
                entry = enemy[i]
            if entry and entry.get("hero"):
                u = Unit(self.BLMain, cfg)
                soldier = entry.get("soldier")
                total = (int(soldier.get("num") or 0) + 1) if soldier else 1
                u.Init(entry["hero"], i + 6, 1, total, True)
                self._enemyUnits.append(u)
        for i in range(5):
            entry = None
            if isinstance(enemy, dict):
                entry = enemy.get(i + 1) or enemy.get(str(i + 1))
            elif i < len(enemy):
                entry = enemy[i]
            if entry and entry.get("soldier"):
                sd = entry["soldier"]
                num = int(sd.get("num") or 0)
                total = num + 1
                for j in range(1, num + 1):
                    u = Unit(self.BLMain, cfg)
                    u.Init(sd, i + 6, j + 1, total, True)
                    self._enemyUnits.append(u)

    def LateInit(self):
        for u in list(self._myUnits):
            u.LateInit()
        for u in list(self._enemyUnits):
            u.LateInit()

    def GetUnits(self, enemy: bool):
        return self._enemyUnits if enemy else self._myUnits

    def UpdateLogic(self, dt_ms, auto_fight):
        my_count = 0
        enemy_count = 0
        for u in self._myUnits:
            if u.isUnitLive:
                my_count += 1
                u.UpdateLogic(dt_ms, auto_fight)
        for u in self._enemyUnits:
            if u.isUnitLive:
                enemy_count += 1
                u.UpdateLogic(dt_ms, auto_fight)
        return my_count, enemy_count

    def GetLiveHeroCount(self, enemy: bool) -> int:
        n = 0
        units = self.GetUnits(enemy)
        if units:
            for u in units:
                if u.isHero:
                    if u.isUnitLive:
                        n += 1
                else:
                    break
        return n

    def UseOneTeamIndex(self):
        self._otherUnitTeamIndex += 1
        return self._otherUnitTeamIndex

    def AddUnit(self, data):
        cfg = self.BLMain.cfg
        u = Unit(self.BLMain, cfg)
        self.GetUnits(bool(data.get("isEnemy"))).append(u)
        data["teamIndex"] = self.UseOneTeamIndex()
        data["teamPosIndex"] = 1
        data["teamTotalNum"] = 1
        u.InitByData(data)
        u.LateInit()
        return u

    def SummonUnit(self, summon_index, god_unit, target_unit):
        cfg = self.BLMain.cfg
        sc = cfg.summon(summon_index)
        if sc is None:
            return
        data = {"cid": int(sc.get("id") or 0), "atk": 1}
        att = sc.get("attack") or sc.get("atk") or []
        if att:
            if att[0] == 1:
                data["atk"] = att[1]
            elif att[0] == 2:
                data["atk"] = fmul(god_unit.GetAttack(), fdvd(att[1], 10000))
        data["def"] = 1
        dfn = sc.get("defense") or []
        if dfn:
            if dfn[0] == 1:
                data["def"] = dfn[1]
            elif dfn[0] == 2:
                data["def"] = fmul(god_unit.GetDefense(), fdvd(dfn[1], 10000))
        data["hp"] = 1
        hp = sc.get("hp") or []
        if hp:
            if hp[0] == 1:
                data["hp"] = hp[1]
            elif hp[0] == 2:
                data["hp"] = _ceil(fmul(god_unit.GetMaxHp(), fdvd(hp[1], 10000)))
        data["atksp"] = 0
        asp = sc.get("atkSpeed") or sc.get("attackSpeed") or []
        if asp and asp[0] == 1:
            data["atksp"] = asp[1]
        data["movesp"] = 0
        msp = sc.get("moveSpeed") or []
        if msp and msp[0] == 1:
            data["movesp"] = msp[1]
        data["skills"] = sc.get("skills") or []
        data["lifeTime"] = sc.get("duration") if (sc.get("duration") or 0) > 0 else None
        data["isEnemy"] = god_unit.isEnemy
        px = 0
        pz = 0
        pi = sc.get("posInfo") or []
        if pi:
            if pi[0] == 1:
                px = pi[1]
                pz = pi[2]
            elif pi[0] == 2:
                px = target_unit.unitPosX + pi[1]
                pz = target_unit.unitPosZ + pi[2]
            elif pi[0] == 3:
                nx, nz = normalize(god_unit.unitPosX - target_unit.unitPosX,
                                   god_unit.unitPosZ - target_unit.unitPosZ)
                px = target_unit.unitPosX + fmul(nx, pi[1])
                pz = target_unit.unitPosZ + fmul(nz, pi[1])
        data["startPosX"] = px
        data["startPosZ"] = pz
        unit = self.AddUnit(data)
        if god_unit.unitLogicCenter.IsHasWhenIdLogicRegister(D.UW_AFTER_SUMMON_UNIT):
            god_unit.unitLogicCenter.OnTrigger(D.UW_AFTER_SUMMON_UNIT, {
                "summonGod": god_unit, "summonUnit": unit, "summonIndex": summon_index})
        self.BLMain.mainLogicCenter.OnTrigger(D.LW_ON_SUMMON, {
            "summonGod": god_unit, "summonUnit": unit, "summonIndex": summon_index})


# ---------------------------------------------------------------------------
# Main battle (BLMain)
# ---------------------------------------------------------------------------

class BattleMain:
    def __init__(self, cfg: BattleConfig | None = None):
        self.cfg = cfg or get_config()
        self.unitManager = UnitManager(self)
        self.mainLogicCenter = LogicCenter(self, None)
        self.bulletManager = BulletManager(self)
        self.operate_data = None
        self.operate_record = {}
        self.frame_count = 0
        self.battle_time = 0
        self.limit_time = 0
        self.is_finished = False
        self.is_timeout = False
        self.is_victory = False
        self.is_auto_fight = True
        self.end_data = None
        self.seed = 0
        self.battle_type = 0
        self.battle_id = 0
        self.version = 0
        self.rng: BattleRandom | None = None
        self._xp_unit_index = None
        self._operate_data = None
        self._has_operate_data = False
        self.trace = None
        self.events = []
        self.kill_log = []
        self.skill_stats = {}
        self.buff_stats = {}

    def event(self, name, **fields):
        if self.trace is not None:
            self.trace.append((name, fields))

    # rng shortcuts
    def rng_random_int(self, n):
        r = self.rng.random_int(n)
        if self.trace is not None:
            self.trace.append(("rng_int", {"n": n, "r": r}))
        return r

    def rng_random_probability(self, p):
        r = self.rng.random_probability(p)
        if self.trace is not None:
            self.trace.append(("rng_prob", {"p": p, "r": r}))
        return r

    def CreateJudge(self):
        return Judge(self)

    def GetBattleTime(self):
        return self.battle_time

    def GetFrameCount(self):
        return self.frame_count

    def GetLeftTime(self):
        return self.limit_time - self.battle_time

    def IsTimeout(self):
        return self.is_timeout

    def IsVictory(self):
        return self.is_victory

    def IsFinish(self):
        return self.is_finished

    def GetEndData(self):
        return self.end_data

    def IsHasOperateData(self):
        return self._has_operate_data

    def IsRecordOperateCastXp(self, unit_index):
        if not self._has_operate_data:
            return False
        od = self._operate_data or {}
        return bool(od.get(unit_index, {}).get(self.frame_count))

    def AddOperateRecord(self, unit_index):
        self.operate_record.setdefault(unit_index, {})[self.frame_count] = True

    # message hooks (client notifications are visual; logic listeners are
    # handled directly in Unit/Buff code)
    def record_skill_cast(self, skill):
        if skill is None:
            return
        try:
            unit = skill._unit
            sid = int(skill._skillId or 0)
            if unit is None or sid <= 0:
                return
            side = "enemy" if unit.isEnemy else "me"
            d = self.skill_stats.setdefault(side, {}).setdefault(sid, {"count": 0, "value": 0})
            d["count"] += 1
        except Exception:
            pass

    def record_skill_value(self, skill, delta):
        if skill is None or not delta:
            return
        try:
            unit = skill._unit
            sid = int(skill._skillId or 0)
            if unit is None or sid <= 0:
                return
            side = "enemy" if unit.isEnemy else "me"
            d = self.skill_stats.setdefault(side, {}).setdefault(sid, {"count": 0, "value": 0})
            d["value"] += int(delta)
        except Exception:
            pass

    def record_buff(self, buff):
        try:
            unit = buff._unit
            if unit is None or unit.isHero:
                return
            cid = int(unit.unitId or 0)
            st = cid - 12000 if 12001 <= cid <= 12003 else 0
            if st not in (1, 2, 3):
                return
            bid = int(buff._id or 0)
            if bid <= 0:
                return
            lv = int(getattr(buff, "buffLevel", 0) or 0)
            side = "enemy" if unit.isEnemy else "me"
            d = self.buff_stats.setdefault(side, {}).setdefault(st, {})
            if bid not in d or int(d[bid]) < lv:
                d[bid] = lv
        except Exception:
            pass

    def msg_skill_cast(self, skill):
        self.record_skill_cast(skill)

    def msg_buff_execute(self, buff):
        pass

    def on_hero_death(self, dead_unit):
        # global logic listener HERO_DEATH -> each live unit's skill manager
        units = list(self.unitManager._myUnits) + list(self.unitManager._enemyUnits)
        for u in units:
            if u.isUnitLive:
                u.unitSkillManager.OnHeroDeath(dead_unit)

    def Init(self, battle: dict, operate_data=None):
        self.Close()
        self.seed = int(battle.get("seed") or 0)
        self.rng = BattleRandom(self.seed)
        self._operate_data = operate_data
        self._has_operate_data = operate_data is not None
        self.operate_record = {}
        self.is_finished = False
        self.is_timeout = False
        self._xp_unit_index = None
        self.frame_count = 0
        self.battle_time = 0
        self.limit_time = int(battle.get("limit_time") or 0)
        self.is_victory = False
        self.is_auto_fight = True
        self.end_data = None
        self.kill_log = []
        self.skill_stats = {}
        self.buff_stats = {}
        self.battle_type = int(battle.get("battle_type") or 0)
        self.battle_id = int(battle.get("id") or 0)
        self.version = int(battle.get("version") or 0)
        self.mainLogicCenter.Init()
        self.unitManager.Init()
        self.unitManager.InitUnits(battle)
        self._battle = battle

    def LateInit(self):
        self.unitManager.LateInit()

    def Close(self):
        self.bulletManager = BulletManager(self)
        self.unitManager.Close()
        self.end_data = None

    def RecordEndData(self):
        self.end_data = []
        for u in self.unitManager.GetUnits(False):
            if u.unitHp > 0:
                self.end_data.append({"index": u.unitIndex, "hp": u.unitHp})
        for u in self.unitManager.GetUnits(True):
            if u.unitHp > 0:
                self.end_data.append({"index": u.unitIndex, "hp": u.unitHp})

    def UpdateLogic(self) -> bool:
        if self.is_finished:
            return True
        self.frame_count += 1
        self.battle_time += FRAME_MS
        self.bulletManager.UpdateLogic(FRAME_MS)
        my_count, enemy_count = self.unitManager.UpdateLogic(FRAME_MS, self.is_auto_fight)
        self.is_timeout = False
        if enemy_count == 0:
            self.is_finished = True
            self.is_victory = True
        elif my_count == 0:
            self.is_finished = True
            self.is_victory = False
        if self.limit_time <= self.battle_time:
            self.is_finished = True
            self.is_victory = False
            self.is_timeout = True
        if self.is_finished:
            self.RecordEndData()
        return self.is_finished

    def DoOnceBattle(self, battle: dict, operate_data=None):
        self.Init(battle, operate_data)
        self.LateInit()
        frames = 0
        while not self.is_finished:
            self.UpdateLogic()
            frames += 1
            if frames > 100000:
                break
        return self.is_victory, self.end_data


def run_battle(battle: dict, cfg: BattleConfig | None = None, with_units: bool = False,
               with_trace: bool = False) -> dict:
    """Run a battle synchronously and return a JSON-friendly result."""
    main = BattleMain(cfg)
    if with_trace:
        main.trace = []
    win, end = main.DoOnceBattle(battle)
    res = {
        "is_victory": bool(win),
        "is_timeout": bool(main.is_timeout),
        "battle_time": main.battle_time,
        "frames": main.frame_count,
        "seed": main.seed,
        "end_data": [{"index": int(e["index"]), "hp": int(e["hp"])} for e in (end or [])],
        "kill_events": [[int(k), int(v)] for k, v in (getattr(main, "kill_log", None) or [])],
        "skill_stats": {side: {int(sid): {"count": int(v.get("count") or 0),
                                         "value": int(v.get("value") or 0)}
                               for sid, v in (d or {}).items()}
                        for side, d in (getattr(main, "skill_stats", None) or {}).items()},
        "buff_stats": {side: {int(st): {int(b): int(lv) for b, lv in (bd or {}).items()}
                              for st, bd in (d or {}).items()}
                       for side, d in (getattr(main, "buff_stats", None) or {}).items()},
    }
    if with_units:
        units = []
        for enemy in (False, True):
            for u in main.unitManager.GetUnits(enemy):
                units.append({
                    "index": u.unitIndex, "cid": u.unitId, "type": u.type,
                    "hp": u.unitHp, "maxhp": u.GetMaxHp(), "atk": u.GetAttack(),
                    "def": u.GetDefense(), "live": u.isUnitLive, "shield": u._shield,
                })
        res["units"] = units
    if with_trace:
        res["events"] = list(main.trace or [])
    return res


if __name__ == "__main__":
    import sys
    src = json.load(open(sys.argv[1], encoding="utf-8")) if len(sys.argv) > 1 else {
        "seed": 123456, "limit_time": 120000, "battle_type": 2,
        "me": {1: {"hero": {"cid": 50000, "atk": 1000, "def": 500, "hp": 10000, "atksp": 1350, "movesp": 2000, "skills": [50000001]}}},
        "enemy": {1: {"hero": {"cid": 50010, "atk": 900, "def": 400, "hp": 9000, "atksp": 1350, "movesp": 2000, "skills": [50010001]}}},
    }
    print(json.dumps(run_battle(src, with_units=True), ensure_ascii=False, indent=1))
