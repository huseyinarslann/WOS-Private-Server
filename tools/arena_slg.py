"""Arena SLG (client ArenaSlgCtrl, "expedition arena"): real config-driven
state, formation validation, matchmaking, ELO score, fights, rewards, daily
reset, ranking and audit/ledger persistence.

Config: tools/arena_slg_config.json (tools/gen_arena_slg_config.py) from
client v1.35.46 configs:
  * arena_slg_system_config[1]:
      free_challenge_times=5, opponent_front_count=3 / range 50,
      opponent_back_count=2 / range 100, default_score=1000,
      refresh_opponent_interval=2s, report_count_limit=50,
      battle_time_limit=1500, reward_mail_id [10056..10059],
      open_limit [11, 64]  -> LockConditionDefine BattleFieldDay=11, value 64
  * arena_slg_robot_atb: 150 slots, 141 robot configs (slots 123/125/128/
      131/133/134/142/145/148 empty), 5 fight tiers (1123/6302/19365/
      114744/419436), point 1000, hero/soldier/buff groups
  * arena_slg_expert: 7003/7004/7010
  * arena_explore_ranking_award: 50 rows (rank_type 1=daily local 9 rows,
    2=16, 3=9, 4=season local+cross 16 rows).  ArenaSlgHelper.GetRankAwardList
    uses type 1 for the daily list and type 4 for the season list in local
    mode; weekly settlement mails the matching type 4 award.
  * shared ArenaRead configs (same values as arena_config.json):
      daily reward: 5 challenges -> [109,100]+[560000,1] (mail 10425)
      buy challenge prices: 100/200/400/600/800 diamonds (5 slots/day)
      refresh prices: 0,0,0,5,10,20,30,40,50 diamonds
      fight rewards: arena_explore_award victory/lose by furnace level,
      800xxx drop_conf rolls
  * soldiers config: soldier_type 1=infantry(shield), 2=cavalry(spear),
      3=archer; free_weight used as per-soldier power weight
  * systemconfig.world_march.default_troop_limit = 500 (base troop capacity)

Natural gate: `open_limit = [11, 64]` is the client's real first-open
condition (`ArenaMainView.OpenHelpClick` checks
`LockConditionHelper.IsConditionCompleted(GRead.ArenaSlgRead.GetFirstOpenLimit())`;
LockConditionDefine.CONDITION_TYPE.BattleFieldDay = 11, and
`GetBattleFieldOpenDay() >= 64`).  With notify_game_init utc_offset=0 the
battlefield open day is the 1-based UTC-midnight server day
(unlock_module.server_day).  Natural accounts are locked (all 12
`req_arena_slg_*` -> 3503 with zero state/audit mutation, closed init push
with arena_type=1 so the regular explore arena UI stays active).  At server
day >= 64 the mode is chosen like the client:
  * ArenaCtrl.IsOpenCrossArena() = systemconfig.arena.cross_server_open_time
    (30) <= TimeUtil.DayCount(server open midnight UTC,
    ArenaHelper.GetSeasonEndTime() - 604800).  GetSeasonEndTime is next Monday
    00:00 UTC (plus one week only when the server opened on Saturday/Sunday
    and now is still the opening week).  Since SLG opens on day 64 >= 58 the
    cross condition is always met with open_time=30, so natural accounts
    enter directly as arena_type=4 / cross_groupid=1 (cross SLG); the 3/0
    local SLG fallback is kept for configurations where cross opens later.
  * notify_arena_slg_init carries the persisted base + arena_type/cross_groupid;
    mock_server's natural notify_arena_init carries the same mode so
    ArenaCtrl.UpdateArenaTypeInfo switches the client to the SLG UI.
  * tick pushes notify_arena_info_update + notify_arena_slg_init on unlock and
    on any later mode transition (e.g. local 3/0 -> cross 4/1 on a Monday).

Implemented mechanics:
  * state data["arena_slg"] (engine v2): base daily counters, score/score_time,
    robot_scores (config point defaults, zero-sum ELO K=20 from
    systemconfig.arena), players leaderboard (self + any future accounts),
    opponents (3 front + 2 back robots matched by score ranges), reports
    (limit 50), defence/attack formations, next_report, read_report_id.
  * formation validation: hero_ids position -> recruited hero (unique, max 5),
    soldier counts non-negative, <= owned idle soldiers per army type and
    total <= troop_limit (base systemconfig.world_march.default_troop_limit),
    capacity = sum counts.  Team power = sum(hero_level.power[effective level])
    (shared arena_config.json, training_lev applied) + sum(count * max
    free_weight of owned soldiers of that type).  No phantom heroes/soldiers.
  * fight: requires challenge times (free 5/day, bought stored in left_times),
    opponent must be in the current 5-opponent list (type 1 robot), validates
    formation, win iff atk_power >= robot.fight, zero-sum ELO, victory/lose
    reward from arena_explore_award by furnace level, ledger/audit, report
    stored, push resource/backpack updates.
  * buy/refresh challenge: exact config prices, diamond checks (51), audit,
    ledger reason; 2s refresh interval returns current list without charge.
  * daily reward: requires 5 completed challenges today, once/day, grants
    config reward via shared drop/resource mapping, audit.
  * rank_range: score desc / score_time asc / uid asc ranking; data row
    value = [score, score_time, defence power]; list_data rows.
  * get_defence_team_info: robot config hero_list/soldier_map/power; player
    defence formation with real state heroes/soldiers; fight runs the original
    engine (seed = report id, battle_type 5) and stores the full
    battle_report payload with the battle: overview counts (kills from engine
    kill_events, battle casualties from destroyed soldier sub-units),
    result_data atk/def battle_side (playerinfo, one battle_member with real
    hero_list recon info incl. gear/exclusive/skills, formation soldier
    details per army type, lord equipment_info, expert_list, member
    loss_power).  get_battle_data/get_share_battle_data encode that stored
    payload; battle_troops_info wire (battle_data) is kept for the engine.
  * weekly season settlement: state season_start = Monday 00:00 UTC of the
    current week (season_serial = week index, season_version increments on
    rollover). On the first ensure/tick/request after the Monday boundary the
    previous season is settled once: previous rank is read from the ELO
    leaderboard, the matching arena_explore_ranking_award rank_type 4 row is
    mailed (mail attachments; real resources 101/109 via mail_receive and bag
    items 302505/560011/500220/500200), then score resets to default_score,
    robot scores/players/opponents/reports reset, daily counters reset,
    season_history keeps the last 12 summaries and audit
    arena_slg_season_settle records rank/score/rewards. notify_new_mail_syn is
    pushed from tick while the settled mail is pending.
  * cross-server SLG mode (arena_type 4, cross_groupid 1): persisted
    arena_type/cross_groupid/mode_since; ArenaSlgHelper.GetRankAwardList daily
    rows are rank_type 3 (local uses 1), season rows stay rank_type 4.  Cross
    settlement uses the same rank_type 4 rows, but only ranks <=
    cross_server_mail_rank (500, estimated as the mail eligibility cutoff)
    receive the reward mail; higher ranks are archived without mail.  A mode
    change on Monday settles the old mode first and then activates the new
    mode without double reset; a mid-week mode change archives and resets
    (no mail). rank_range returns the state cross_groupid.  Single kingdom:
    cross_groupid=1 is the only group, no rival kingdoms/players are invented.

Documented limits (kept honest, not faked):
  * single-account state: leaderboard has self (rank 1); other real players
    are only supported if present in players map, no fake players are seeded.
    Season rank on a single-account server is therefore rank 1; multi-account
    rows in players map are ranked by the same ELO map before settlement.
  * troop_limit uses the config base (500) only; attribute/research/alliance
    bonuses to GetUpperLimitOfFight are not modelled yet.
  * Expedition Arena battles cause no real troop losses: fight_result and the
    report show the engine-simulated casualties, but state soldiers are never
    consumed/wounded (zero-loss mode).  The report casualty split (35% dead /
    35% wounded / 30% lightly wounded) and stat-based loss_power are
    estimated (35% death rate is the published player-city figure; the exact
    Expedition Arena table is not in client config).  Hero gear/star/skills
    and experts are used by the battle engine but are not in the ELO power
    formula yet (same as regular arena's hero_level-only power).
  * cross-server is a single real group (cross_groupid 1): no other real
    kingdoms/players exist on this server, so cross rank is still self rank 1
    and opponents are the same config robots.
  * regular explore arena cross-server mode (arena_type 2, explore rank
    types 3/4 settlement) is a separate subsystem and not changed here.
  * battle_report statistics/battle_buff are filled from the engine run:
    statistics = per-side skill cast count + direct judge damage/heal value
    (stat_type 1) plus active soldier speciality/senior/fire-crystal skills
    from real soldier star config (active markers count=1, value=0) so the
    client battle detail lists them; battle_buff = buffs actually applied to
    each side's soldier groups (soldier_type -> buff id/level).
    ext_soldier_skills = real refine skills from refine_science state (empty
    until researched); report formation star = barrack building level star
    (321/322/323).  skill_change_infos stays empty unless casualty skills
    are passed via Supremacy War active buffs.  battle_troops_info wire
    carries me_expert_effect_map from active state experts (extended proto
    fields; expression info stays empty - no expression state).
  * legacy non-natural fixtures delegate to the previous handlers unchanged.
"""
from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path

import features
import features_live  # noqa: F401  (keeps handler ownership patch order)
import arena as _arena
import live_state  # noqa: F401
from features import ok, push

MOCK_UID = int(features.MOCK_UID)
E_COND = 3503
E_ITEM = 51
STATE_KEY = "arena_slg"

REQ_NAMES = (
    "req_arena_slg_buy_challenge_times",
    "req_arena_slg_fight",
    "req_arena_slg_get_battle_data",
    "req_arena_slg_get_daily_reward",
    "req_arena_slg_get_defence_team_info",
    "req_arena_slg_get_formation_info",
    "req_arena_slg_get_opponent",
    "req_arena_slg_get_share_battle_data",
    "req_arena_slg_rank_range",
    "req_arena_slg_read_report",
    "req_arena_slg_refresh_opponent",
    "req_arena_slg_set_defence_formation",
)
# these five were previously intercepted by MockServer.on_req_* methods that
# delegated to features_live.arena_dispatch (legacy path).  Legacy fixtures
# keep that exact behaviour; natural accounts use this module.
_PREV_ON_REQ = frozenset((
    "req_arena_slg_refresh_opponent",
    "req_arena_slg_get_opponent",
    "req_arena_slg_get_formation_info",
    "req_arena_slg_fight",
    "req_arena_slg_get_battle_data",
))
_ORIG = {n: features.HANDLERS.get(n) for n in REQ_NAMES}
_CFG = None
_RNG = random.Random()


def config() -> dict:
    global _CFG
    if _CFG is None:
        p = Path(__file__).resolve().parent / "arena_slg_config.json"
        try:
            _CFG = json.loads(p.read_text("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("[arena_slg] config load failed: %r" % (e,), flush=True)
            _CFG = {"system": {}, "open_condition": {}, "robots": {},
                    "experts": [], "daily_reward": {}, "buy_prices": [],
                    "refresh_prices": [], "soldier_types": {},
                    "empty_robot_ids": [], "troop_limit_base": 500}
    return _CFG


def _now() -> int:
    return int(time.time())


def _int(v, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return int(default)


def _day(ts) -> str:
    return time.strftime("%Y%m%d", time.gmtime(_int(ts)))


def _sys() -> dict:
    return config().get("system") or {}


def _arena_sys() -> dict:
    return (_arena.config().get("system") or {})


def _robots() -> dict:
    return config().get("robots") or {}


def _soldier_types() -> dict:
    return config().get("soldier_types") or {}


def _cross_cfg() -> dict:
    return config().get("cross_server") or {}


ARENA_TYPE_LOCKED = 1
ARENA_TYPE_LOCAL_SLG = 3
ARENA_TYPE_CROSS_SLG = 4


def server_day(data: dict, now: int | None = None) -> int:
    """1-based server open day with UTC midnight anchor (utc_offset=0)."""
    now = _now() if now is None else int(now)
    created = _int(data.get("created") or data.get("new_player_seeded_ts"), now) or now
    open_mid = created - (created % 86400)
    return max(1, (now - open_mid) // 86400 + 1)


def _furnace_lv(data: dict) -> int:
    b = (data.get("buildings") or {}).get("301")
    return _int(b.get("lv")) if isinstance(b, dict) else 0


def natural_unlocked(data: dict, now: int | None = None) -> bool:
    """Client `arena_slg_system_config[1].open_limit = [11, 64]`:
    BattleFieldDay (condition type 11) >= 64 == server open day >= 64.
    Legacy fixtures keep the previous always-available behaviour."""
    if not data.get("natural_start"):
        return True
    oc = config().get("open_condition") or {}
    lim = oc.get("open_limit") or _sys().get("open_limit") or []
    ctype = _int(oc.get("condition_type"), _int(lim[0]) if len(lim) > 0 else -1)
    val = _int(oc.get("value"), _int(lim[1]) if len(lim) > 1 else 0)
    if ctype in (10, 11):  # OpenServerDay / BattleFieldDay (same UTC-day anchor)
        return server_day(data, now) >= val
    if ctype == 1:  # Stove (Furnace) fallback if config ever changes
        return _furnace_lv(data) >= val
    return False


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------

def _default_base(now: int) -> dict:
    return {
        "free_times_use": 0, "buy_times": 0, "left_times": 0,
        "last_reset_ts": int(now), "read_report_id": 0,
        "refresh_opponent_times": 0, "refresh_opponent_ts": 0,
        "daily_reward": False,
    }


def _closed_payload(now: int) -> dict:
    """Locked natural init: zeroed base and arena_type=1 so the client keeps
    the explore-arena type until local SLG opens on server day 64."""
    b = _default_base(now)
    return {"base": b, "cross_groupid": 0, "arena_type": 1}


def base_out(a: dict) -> dict:
    b = copy.deepcopy(a.get("base") or {})
    for k in ("free_times_use", "buy_times", "left_times", "last_reset_ts",
              "read_report_id", "refresh_opponent_times", "refresh_opponent_ts"):
        b[k] = _int(b.get(k))
    b["daily_reward"] = bool(b.get("daily_reward") or False)
    return b


def _reset_daily(a: dict, now: int) -> None:
    base = a.setdefault("base", {})
    base["free_times_use"] = 0
    base["buy_times"] = 0
    base["left_times"] = 0
    base["last_reset_ts"] = int(now)
    base["refresh_opponent_times"] = 0
    base["refresh_opponent_ts"] = 0
    base["daily_reward"] = False


def _sync_self_player(data: dict, a: dict, now: int) -> dict:
    p = a.setdefault("players", {}).setdefault(str(MOCK_UID), {})
    p["uid"] = MOCK_UID
    p.setdefault("nickName", str(data.get("nickname") or "Governor"))
    p["score"] = _int(a.get("score"), _int(_sys().get("default_score"), 1000))
    p["score_time"] = _int(a.get("score_time"), now)
    form = a.get("defence_formation")
    if isinstance(form, dict) and form.get("hero_ids"):
        p["power"] = _formation_power(data, form)
    else:
        p.setdefault("power", 0)
    return p


WEEK_SECONDS = 604800


def week_start(ts) -> int:
    """Monday 00:00 UTC of the week containing ts (client ArenaHelper.
    GetSeasonEndTime / GetSeasonMondayZeroTime week boundary)."""
    ts = _int(ts)
    day = ts // 86400
    monday_day = day - ((day + 3) % 7)  # 1970-01-01 was Thursday (3)
    return monday_day * 86400


def season_serial(ts) -> int:
    return week_start(ts) // WEEK_SECONDS


def _cross_open_time_days() -> int:
    val = _int(_cross_cfg().get("open_time_days"), 0)
    if val <= 0:
        val = _int((config().get("shared_arena") or {}).get("cross_server_open_time"), 30)
    return max(1, val)


def _cross_group_id() -> int:
    return max(1, _int(_cross_cfg().get("group_id"), 1))


def _cross_mail_rank_limit() -> int:
    val = _int(_cross_cfg().get("mail_rank_limit"), 0)
    if val <= 0:
        val = _int(_sys().get("cross_server_mail_rank"),
                   _int((config().get("shared_arena") or {}).get("cross_server_mail_rank"), 500))
    return max(0, val or 500)


def _open_ts(data: dict, now: int) -> int:
    created = _int(data.get("created") or data.get("new_player_seeded_ts") or now, now)
    return created or now


def _lua_wday(ts: int) -> int:
    """os.date('!*t', ts).wday: Sunday=1, Monday=2, ..., Saturday=7."""
    return int((ts // 86400 + 4) % 7) + 1


def is_open_weekend_week(now: int, open_ts: int) -> bool:
    """Client ArenaHelper.IsOpenWeekendWeek: server opened on Sunday (wday 1)
    or Saturday (wday 7) and now is still in the opening week."""
    return _lua_wday(open_ts) in (1, 7) and week_start(now) == week_start(open_ts)


def season_end_time(now: int, open_ts: int) -> int:
    """Client ArenaHelper.GetSeasonEndTime: next Monday 00:00 UTC, extended by
    one week while IsOpenWeekendWeek() holds."""
    nxt = week_start(now) + WEEK_SECONDS
    if is_open_weekend_week(now, open_ts):
        nxt += WEEK_SECONDS
    return nxt


def cross_open_day_count(data: dict, now: int | None = None) -> int:
    """TimeUtil.DayCount(GetSeverOpenTime(), GetSeasonEndTime() - 604800):
    1-based day count from UTC midnight of the server open date to the season
    Monday (opening weekend week resolves to the following Monday)."""
    now = _now() if now is None else int(now)
    open_ts = _open_ts(data, now)
    open_mid = open_ts - (open_ts % 86400)
    target = season_end_time(now, open_ts) - WEEK_SECONDS
    return int((target - open_mid) // 86400) + 1


def cross_server_unlocked(data: dict, now: int | None = None) -> bool:
    """Client ArenaCtrl.IsOpenCrossArena:
    cross_server_open_time <= DayCount(ServerOpenTime, GetSeasonEndTime() - 604800)."""
    if not data.get("natural_start"):
        return True  # legacy fixtures stay on their previous behaviour
    now = _now() if now is None else int(now)
    return cross_open_day_count(data, now) >= _cross_open_time_days()


def current_mode(data: dict, now: int | None = None) -> tuple[int, int]:
    """(arena_type, cross_groupid) for the current time.
    1/0 locked before BattleFieldDay 64; 4/1 cross-server SLG once both
    BattleFieldDay >= 64 and SystemConfig.arena.cross_server_open_time are met;
    3/0 local SLG fallback if cross-server is not open yet."""
    now = _now() if now is None else int(now)
    if not data.get("natural_start"):
        return ARENA_TYPE_LOCAL_SLG, 0  # legacy fixture payload stays 3/0
    if not natural_unlocked(data, now):
        return ARENA_TYPE_LOCKED, 0
    if cross_server_unlocked(data, now):
        return ARENA_TYPE_CROSS_SLG, _cross_group_id()
    return ARENA_TYPE_LOCAL_SLG, 0


def client_mode(data: dict, now: int | None = None) -> dict:
    t, g = current_mode(data, now)
    return {"arena_type": int(t), "cross_groupid": int(g)}


def daily_rank_type(arena_type: int | None = None) -> int:
    sr = config().get("season_rule") or {}
    if _int(arena_type) == ARENA_TYPE_CROSS_SLG:
        return _int(sr.get("cross_daily_rank_type"), 3)
    return _int(sr.get("local_daily_rank_type"), 1)


def _season_rank_type(arena_type: int | None = None) -> int:
    sr = config().get("season_rule") or {}
    if _int(arena_type) == ARENA_TYPE_CROSS_SLG:
        return _int(sr.get("cross_season_rank_type"), 4)
    return _int(sr.get("local_season_rank_type"), 4)


def rank_award_rows(rank_type: int) -> list[dict]:
    return [r for r in (config().get("rank_awards") or [])
            if isinstance(r, dict) and _int(r.get("rank_type")) == _int(rank_type)]


def daily_rank_awards(arena_type: int | None = None) -> list[dict]:
    """ArenaSlgHelper.GetRankAwardList daily tab: rank_type 1 local,
    rank_type 3 cross-server SLG."""
    return rank_award_rows(daily_rank_type(arena_type))


def season_rank_awards(arena_type: int | None = None) -> list[dict]:
    rt = _season_rank_type(arena_type)
    return rank_award_rows(rt)


def season_reward_for_rank(rank: int, arena_type: int | None = None) -> dict | None:
    rank = max(1, _int(rank, 1))
    rows = season_rank_awards(arena_type)
    for row in rows:
        rng = row.get("ranking") or []
        if len(rng) >= 2 and _int(rng[0]) <= rank <= _int(rng[1]):
            return row
    return rows[-1] if rows else None


def _mail_box_locked(data: dict) -> dict:
    mb = data.setdefault("mail", {})
    if not isinstance(mb.get("mails"), list):
        mb["mails"] = []
    if _int(mb.get("next_id")) <= 0:
        mb["next_id"] = 1 + max((_int(m.get("id")) for m in mb["mails"]
                                 if isinstance(m, dict)), default=0)
    return mb


def _append_mail_locked(data: dict, now: int, title: str, content: str,
                        rewards: list[dict], mtype: int = 1,
                        deadline: int = 0) -> dict:
    mb = _mail_box_locked(data)
    mid = _int(mb.get("next_id"), 1)
    mb["next_id"] = mid + 1
    mail = {
        "id": mid, "type": int(mtype), "title": str(title),
        "content": str(content), "ts": int(now), "read": False,
        "collected": False, "rewards": list(rewards or []),
        "deadline": int(deadline),
    }
    mb["mails"].append(mail)
    return mail


def _settle_season_locked(st, a: dict, data: dict, now: int) -> dict | None:
    """Settle the previous SLG season once after Monday 00:00 UTC.

    Rank is taken from the current ELO leaderboard (before reset), the matching
    arena_explore_ranking_award row is determined by the season's arena_type
    (local SLG: type 4; cross-server SLG: type 4) and mailed.  In cross-server
    mode the config cross_server_mail_rank (500) caps the ranks that receive a
    reward mail; higher ranks still archive the season summary without mail.
    Then score/robot scores/players/opponents/reports reset for the new week.
    Returns the summary dict (with "mail") when a rollover happened, else None.
    """
    prev_start = _int(a.get("season_start"))
    new_start = week_start(now)
    if prev_start <= 0:
        a["season_start"] = new_start
        a["season_serial"] = season_serial(new_start)
        a.setdefault("season_version", 0)
        a.setdefault("season_history", [])
        return None
    if new_start <= prev_start:
        return None
    mode_type = _int(a.get("arena_type"), ARENA_TYPE_LOCAL_SLG)
    cross_gid = _int(a.get("cross_groupid"), 0)
    default_point = _int(_sys().get("default_score"), 1000)
    rm = _rank_map(a)
    prev_rank = _int(rm.get(MOCK_UID), 0)
    if prev_rank <= 0:
        prev_rank = 1
    prev_score = _int(a.get("score"), default_point)
    prev_players = len([p for p in (a.get("players") or {}).values()
                        if isinstance(p, dict)])
    prev_reports = len(a.get("reports") or [])
    row = season_reward_for_rank(prev_rank, mode_type) or {
        "ranking": [prev_rank, prev_rank], "award": []}
    attachments = [{"id": _int(p[0]), "count": _int(p[1])}
                   for p in (row.get("award") or [])
                   if isinstance(p, (list, tuple)) and len(p) >= 2]
    rt = _season_rank_type(mode_type)
    cross_limit = _cross_mail_rank_limit() if mode_type == ARENA_TYPE_CROSS_SLG else 0
    mail_eligible = not (mode_type == ARENA_TYPE_CROSS_SLG
                         and prev_rank > cross_limit)
    mail = None
    if mail_eligible:
        mail = _append_mail_locked(
            data, now, "Arena Season Reward",
            "Arena Expedition season rank %d reward." % prev_rank,
            attachments, mtype=1, deadline=now + 30 * 86400)
        mail["season_start"] = prev_start
        mail["season_serial"] = season_serial(prev_start)
        mail["rank"] = prev_rank
        mail["arena_slg_season"] = True
        mail["arena_type"] = mode_type
        mail["cross_groupid"] = cross_gid
    mail_id = _int(mail["id"]) if isinstance(mail, dict) else 0
    summary = {
        "season_start": prev_start, "season_end": new_start,
        "season_serial": season_serial(prev_start), "rank": prev_rank,
        "score": prev_score, "players": prev_players,
        "reports": prev_reports,
        "rank_type": rt, "ranking": list(row.get("ranking") or []),
        "rewards": copy.deepcopy(attachments) if mail_eligible else [],
        "config_rewards": copy.deepcopy(attachments),
        "mail_id": mail_id, "mail_eligible": bool(mail_eligible),
        "arena_type": mode_type, "cross_groupid": cross_gid,
        "cross_mail_limit": cross_limit,
        "settled_ts": int(now),
    }
    hist = a.get("season_history")
    if not isinstance(hist, list):
        hist = []
        a["season_history"] = hist
    hist.append(summary)
    del hist[:-12]
    # reset season state for the new week (keep the mode fields)
    a["season_start"] = new_start
    a["season_serial"] = season_serial(new_start)
    a["season_version"] = _int(a.get("season_version")) + 1
    a["score"] = default_point
    a["score_time"] = int(now)
    a["robot_scores"] = {str(rid): _int(r.get("point"), default_point)
                         for rid, r in _robots().items()}
    a["players"] = {}
    a["opponents"] = []
    a["reports"] = []
    _reset_daily(a, now)
    a["base"]["read_report_id"] = 0
    _sync_self_player(data, a, now)
    a["last_season_mail_id"] = mail_id
    if mail_eligible and mail_id:
        a["_pending_season_mail_id"] = mail_id
    st.audit(
        "arena_slg_season_settle", category="arena_slg",
        before={"season_start": prev_start, "rank": prev_rank,
                "score": prev_score, "players": prev_players,
                "arena_type": mode_type, "cross_groupid": cross_gid},
        after={"season_start": new_start, "score": default_point, "rank": 1,
               "mail_id": mail_id, "arena_type": mode_type,
               "cross_groupid": cross_gid,
               "season_serial": season_serial(new_start)},
        detail={"rank_type": rt, "ranking": summary["ranking"],
                "rewards": attachments, "mail_eligible": bool(mail_eligible),
                "cross_mail_limit": cross_limit, "arena_type": mode_type,
                "cross_groupid": cross_gid,
                "mail_template_ids":
                [int(x) for x in (_sys().get("reward_mail_id") or [])]})
    return summary


def _reset_for_mode_switch_locked(st, a: dict, data: dict, now: int,
                                  cur_type: int, cur_gid: int,
                                  summary: dict | None = None) -> None:
    """Archive the old mode week and activate the new mode's season.

    Client ArenaCtrl.UpdateArenaTypeInfo invalidates the season when arena_type
    or cross_groupid changes.  When the switch coincides with the Monday
    season rollover, `_settle_season_locked` has already settled and reset the
    state (summary not None): the settlement summary is archived and the new
    week's state is kept without a second reset.  Otherwise (mid-week switch)
    the interrupted state is archived and reset for the new mode, with no
    reward mail (weekly settlement handles completed seasons)."""
    mode_hist = a.get("mode_history")
    if not isinstance(mode_hist, list):
        mode_hist = []
        a["mode_history"] = mode_hist
    default_point = _int(_sys().get("default_score"), 1000)
    from_type = _int(a.get("arena_type"))
    from_gid = _int(a.get("cross_groupid"))
    if isinstance(summary, dict):
        archive = {
            "season_start": _int(summary.get("season_start")),
            "score": _int(summary.get("score"), default_point),
            "rank": _int(summary.get("rank")),
            "players": _int(summary.get("players")),
            "reports": _int(summary.get("reports")),
            "settled": True,
            "settlement_mail_id": _int(summary.get("mail_id")),
            "settlement_rank_type": _int(summary.get("rank_type")),
            "settlement_rewards": summary.get("rewards") or [],
        }
    else:
        rm = _rank_map(a)
        archive = {
            "season_start": _int(a.get("season_start")),
            "score": _int(a.get("score"), default_point),
            "rank": _int(rm.get(MOCK_UID), 0),
            "players": len([p for p in (a.get("players") or {}).values()
                            if isinstance(p, dict)]),
            "reports": len(a.get("reports") or []),
            "settled": False,
        }
    archive.update({
        "ts": int(now),
        "from_type": from_type, "from_cross_groupid": from_gid,
        "to_type": int(cur_type), "to_cross_groupid": int(cur_gid),
    })
    mode_hist.append(archive)
    del mode_hist[:-12]
    a["arena_type"] = int(cur_type)
    a["cross_groupid"] = int(cur_gid)
    a["mode_since"] = int(now)
    ws = week_start(now)
    if not isinstance(summary, dict):
        a["season_start"] = ws
        a["season_serial"] = season_serial(ws)
        a["season_version"] = _int(a.get("season_version")) + 1
        a["score"] = default_point
        a["score_time"] = int(now)
        a["robot_scores"] = {str(rid): _int(r.get("point"), default_point)
                             for rid, r in _robots().items()}
        a["players"] = {}
        a["opponents"] = []
        a["reports"] = []
        _reset_daily(a, now)
        a["base"]["read_report_id"] = 0
        _sync_self_player(data, a, now)
    st.audit(
        "arena_slg_mode_switch", category="arena_slg",
        before={"arena_type": from_type, "cross_groupid": from_gid,
                "score": archive["score"]},
        after={"arena_type": int(cur_type), "cross_groupid": int(cur_gid),
               "score": _int(a.get("score"), default_point),
               "season_start": _int(a.get("season_start"), ws),
               "season_version": _int(a.get("season_version"))},
        detail={"archive": archive, "now": int(now),
                "coincided_with_settlement": isinstance(summary, dict)})


def ensure_state(st, now: int | None = None) -> bool:
    """Create/migrate data['arena_slg'] (engine v2) and apply daily reset."""
    now = _now() if now is None else int(now)
    changed = False
    with st.lock:
        data = st.data
        a = data.get(STATE_KEY)
        cur_type, cur_gid = current_mode(data, now)
        created = not isinstance(a, dict)
        if created:
            a = {}
            data[STATE_KEY] = a
            changed = True
        if a.get("engine") != "v2":
            prev = {"engine": a.get("engine"), "score": a.get("score")}
            base = a.get("base") if isinstance(a.get("base"), dict) else {}
            a.clear()
            a.update({
                "engine": "v2",
                "base": _default_base(now),
                "score": int(_int(base.get("score"), _int(_sys().get("default_score"), 1000))),
                "score_time": now,
                "season_version": 0,
                "season_start": week_start(now),
                "season_serial": season_serial(now),
                "season_history": [],
                "last_season_mail_id": 0,
                "_pending_season_mail_id": 0,
                "arena_type": int(cur_type),
                "cross_groupid": int(cur_gid),
                "mode_since": int(now),
                "mode_history": [],
                "opponents": [],
                "reports": [],
                "next_report": 781001,
                "robot_scores": {},
                "players": {},
                "defence_formation": None,
                "attack_formation": None,
            })
            changed = True
            st.audit("arena_slg_init", category="arena_slg",
                     before=prev, after={"engine": "v2", "score": a["score"],
                                         "arena_type": int(cur_type),
                                         "cross_groupid": int(cur_gid)},
                     detail={"open_day": server_day(data, now),
                             "robots": len(_robots()),
                             "arena_type": int(cur_type),
                             "cross_groupid": int(cur_gid)})
        base = a.get("base")
        if not isinstance(base, dict):
            base = _default_base(now)
            a["base"] = base
            changed = True
        for k, v in _default_base(now).items():
            if k not in base:
                base[k] = v
                changed = True
        for k, v in (("score", _int(_sys().get("default_score"), 1000)),
                     ("score_time", now), ("season_version", 0),
                     ("season_start", week_start(now)),
                     ("season_serial", season_serial(now)),
                     ("season_history", []), ("last_season_mail_id", 0),
                     ("_pending_season_mail_id", 0), ("mode_history", []),
                     ("opponents", []), ("reports", []), ("next_report", 781001),
                     ("robot_scores", {}), ("players", {})):
            if k not in a or (isinstance(v, (list, dict)) and not isinstance(a.get(k), type(v))):
                a[k] = copy.deepcopy(v) if isinstance(v, (list, dict)) else v
                changed = True
        # engine v2 states created before cross-server support were local SLG
        if "arena_type" not in a or a.get("arena_type") is None:
            a["arena_type"] = ARENA_TYPE_LOCAL_SLG
            a["cross_groupid"] = 0
            a["mode_since"] = int(now)
            changed = True
        if "cross_groupid" not in a or a.get("cross_groupid") is None:
            a["cross_groupid"] = 0
            changed = True
        summary = _settle_season_locked(st, a, data, now)
        if summary is not None:
            changed = True
        if (_int(a.get("arena_type")) != int(cur_type)
                or _int(a.get("cross_groupid")) != int(cur_gid)):
            _reset_for_mode_switch_locked(st, a, data, now, cur_type, cur_gid,
                                          summary=summary)
            changed = True
        rs = a.setdefault("robot_scores", {})
        default_point = _int(_sys().get("default_score"), 1000)
        for rid, r in _robots().items():
            if rid not in rs:
                rs[rid] = _int(r.get("point"), default_point)
                changed = True
        if _day(base.get("last_reset_ts")) != _day(now):
            _reset_daily(a, now)
            changed = True
            st.audit("arena_slg_daily_reset", category="arena_slg",
                     before={"day": _day(base.get("last_reset_ts"))},
                     after={"day": _day(now)}, detail={"score_kept": a.get("score")})
        _sync_self_player(data, a, now)
        if changed:
            st.save()
    return changed


def _ensure(st, now: int) -> dict:
    a = st.data.get(STATE_KEY)
    cur_type, cur_gid = current_mode(st.data, now)
    if (not isinstance(a, dict) or a.get("engine") != "v2"
            or "season_start" not in a
            or _int(a.get("arena_type")) != cur_type
            or _int(a.get("cross_groupid")) != cur_gid
            or _day((a.get("base") or {}).get("last_reset_ts")) != _day(now)
            or week_start(now) != _int(a.get("season_start"))):
        ensure_state(st, now)
        a = st.data[STATE_KEY]
    else:
        _sync_self_player(st.data, a, now)
    return a


def init_payload(data: dict, now: int | None = None, state=None) -> dict | None:
    """notify_arena_slg_init payload.  Returns None for legacy fixtures
    (mock_server keeps the previous legacy payload for them)."""
    if not data.get("natural_start"):
        return None
    now = _now() if now is None else int(now)
    if not natural_unlocked(data, now):
        return _closed_payload(now)
    if state is not None:
        try:
            ensure_state(state, now)
            a = state.data.get(STATE_KEY) or {}
            if not a.get("_natural_announced_open"):
                with state.lock:
                    a["_natural_announced_open"] = True
                    state.save()
        except Exception as e:  # noqa: BLE001
            print("[arena_slg init] failed: %r" % (e,), flush=True)
    a = data.get(STATE_KEY)
    if isinstance(a, dict) and a.get("engine") == "v2":
        base = base_out(a)
        mode = {"arena_type": _int(a.get("arena_type"), ARENA_TYPE_LOCAL_SLG),
                "cross_groupid": _int(a.get("cross_groupid"), 0)}
        if mode["arena_type"] <= 0:
            mode = client_mode(data, now)
    else:
        base = _default_base(now)
        mode = client_mode(data, now)
    return {"base": base, "cross_groupid": mode["cross_groupid"],
            "arena_type": mode["arena_type"]}


def tick(srv, conn, now: int | None = None) -> bool:
    """Natural unlock/mode-change transition while online (push
    notify_arena_info_update + notify_arena_slg_init once per transition);
    also settles weekly seasons via ensure_state and pushes notify_new_mail_syn
    for a pending season reward mail."""
    st = srv.state
    if not st.data.get("natural_start"):
        return False
    now = _now() if now is None else int(now)
    if not natural_unlocked(st.data, now):
        return False
    a = st.data.get(STATE_KEY)
    cur_type, cur_gid = current_mode(st.data, now)
    was_announced = isinstance(a, dict) and bool(a.get("_natural_announced_open"))
    prev_mode = ((_int(a.get("arena_type"), ARENA_TYPE_LOCAL_SLG),
                  _int(a.get("cross_groupid"))) if isinstance(a, dict) else None)
    need_unlock = (not was_announced) or prev_mode != (cur_type, cur_gid)
    ensure_state(st, now)
    a = st.data[STATE_KEY]
    pushed = False
    if need_unlock:
        with st.lock:
            a["_natural_announced_open"] = True
            st.save()
        payload = init_payload(st.data, now)
        push(srv, conn, "notify_arena_info_update",
             {"cross_groupid": int(cur_gid), "arena_type": int(cur_type)})
        push(srv, conn, "notify_arena_slg_init", payload)
        pushed = True
    mid = _int(a.get("_pending_season_mail_id"))
    if mid:
        mail = None
        with st.lock:
            a["_pending_season_mail_id"] = 0
            st.save()
            mail = next((m for m in (st.data.get("mail", {}).get("mails") or [])
                         if isinstance(m, dict) and _int(m.get("id")) == mid), None)
        if isinstance(mail, dict):
            push(srv, conn, "notify_new_mail_syn",
                 {"mail_cover_info": features._mail_cover(mail)})
            pushed = True
    return pushed


def _rank_map(a: dict) -> dict[int, int]:
    players = [p for p in (a.get("players") or {}).values() if isinstance(p, dict)]
    players.sort(key=lambda p: (-_int(p.get("score")), _int(p.get("score_time")),
                                _int(p.get("uid"))))
    return {_int(p.get("uid")): i + 1 for i, p in enumerate(players)}


def rank_of(a: dict, uid: int = MOCK_UID) -> int:
    return int(_rank_map(a).get(int(uid), 0))


# ---------------------------------------------------------------------------
# formation / power
# ---------------------------------------------------------------------------

def _normalize_pairs(raw) -> tuple[list[list[int]], bool]:
    """Decode pair_int_int request (pysproto map key->{k,v} or list). Returns
    ([[k,v],...] sorted, duplicate_position_flag)."""
    items: list[tuple[int, int]] = []
    dup = False
    seen_k = set()
    if isinstance(raw, dict):
        for k, val in raw.items():
            if isinstance(val, dict):
                kk = _int(val.get("k", k), -999)
                vv = _int(val.get("v"), 0)
            else:
                kk = _int(k, -999)
                vv = _int(val, 0)
            if kk in seen_k:
                dup = True
            seen_k.add(kk)
            items.append((kk, vv))
    elif isinstance(raw, list):
        for i, val in enumerate(raw, 1):
            if isinstance(val, dict):
                kk = _int(val.get("k", i), -999)
                vv = _int(val.get("v"), 0)
            elif isinstance(val, (list, tuple)) and len(val) >= 2:
                kk = _int(val[0], -999)
                vv = _int(val[1], 0)
            else:
                continue
            if kk in seen_k:
                dup = True
            seen_k.add(kk)
            items.append((kk, vv))
    items.sort()
    return [[int(k), int(v)] for k, v in items], dup


def _hero_ids_wire(pairs) -> list[dict]:
    return [{"k": _int(p[0]), "v": _int(p[1])} for p in (pairs or [])]


def _troop_limit(data: dict) -> int:
    # base world_march.default_troop_limit (500) + completed research
    # troop_limit_increase (technology add_type_vaule 10506, see research.py)
    base = max(1, _int(config().get("troop_limit_base"), 500))
    try:
        import research
        return research.troop_limit(data, base=base)
    except Exception:  # noqa: BLE001
        return base


def _owned_soldier_stats(data: dict) -> tuple[dict[int, int], dict[int, int]]:
    """(owned counts by army type, max free_weight by army type)."""
    counts = {1: 0, 2: 0, 3: 0}
    weights = {1: 0, 2: 0, 3: 0}
    idle = ((data.get("soldiers") or {}).get("idle") or {})
    stypes = _soldier_types()
    for sid, cnt in idle.items():
        c = _int(cnt)
        if c <= 0:
            continue
        info = stypes.get(str(_int(sid)))
        if not isinstance(info, dict):
            continue
        t = _int(info.get("type"))
        if t not in counts:
            continue
        counts[t] += c
        w = _int(info.get("free_weight"))
        if w > weights[t]:
            weights[t] = w
    return counts, weights


def _validate_formation(data: dict, hero_raw, soldier_raw) -> dict:
    pairs, dup = _normalize_pairs(hero_raw)
    if dup:
        return {"code": E_COND, "reason": "duplicate_hero_position"}
    if len(pairs) > 5:
        return {"code": E_COND, "reason": "too_many_heroes"}
    hero_ids = []
    positions = set()
    recruited = set()
    for k, h in (data.get("heroes") or {}).items():
        if isinstance(h, dict):
            recruited.add(_int(h.get("id") or k))
    for k, hid in pairs:
        if k < 0 or k > 5:
            return {"code": E_COND, "reason": "bad_hero_position", "pos": k}
        if k in positions:
            return {"code": E_COND, "reason": "duplicate_hero_position"}
        positions.add(k)
        if hid <= 0 or hid not in recruited:
            return {"code": E_COND, "reason": "hero_not_recruited", "hero": hid}
        if hid in hero_ids:
            return {"code": E_COND, "reason": "duplicate_hero", "hero": hid}
        hero_ids.append(hid)
    if not hero_ids:
        return {"code": E_COND, "reason": "empty_heroes"}
    sol = soldier_raw if isinstance(soldier_raw, dict) else {}
    counts = {
        "shield_count": _int(sol.get("shield_count")),
        "spear_count": _int(sol.get("spear_count")),
        "archer_count": _int(sol.get("archer_count")),
    }
    if any(v < 0 for v in counts.values()):
        return {"code": E_COND, "reason": "negative_soldier_count"}
    total = sum(counts.values())
    limit = _troop_limit(data)
    if total > limit:
        return {"code": E_COND, "reason": "over_troop_limit", "total": total, "limit": limit}
    owned, _weights = _owned_soldier_stats(data)
    if counts["shield_count"] > owned[1] or counts["spear_count"] > owned[2] \
            or counts["archer_count"] > owned[3]:
        return {"code": E_COND, "reason": "soldier_not_enough", "owned": owned,
                "requested": counts}
    counts["capacity"] = total
    form = {"hero_ids": pairs, "soldier_setting": counts}
    return {"code": 0, "form": form}


def _formation_power(data: dict, form: dict | None) -> int:
    if not isinstance(form, dict):
        return 0
    pairs = form.get("hero_ids") or []
    # canonical state stores [[k, heroId], ...]; accept {k:{k,v}} as well
    if isinstance(pairs, dict):
        norm, _ = _normalize_pairs(pairs)
    else:
        norm = pairs
    power = 0
    for p in norm or []:
        try:
            hid = _int(p[1])
        except Exception:  # noqa: BLE001
            continue
        power += _arena.hero_power(data, hid)
    sol = form.get("soldier_setting") or {}
    _owned, weights = _owned_soldier_stats(data)
    for key, typ in (("shield_count", 1), ("spear_count", 2), ("archer_count", 3)):
        cnt = _int(sol.get(key))
        if cnt > 0:
            power += cnt * _int(weights.get(typ))
    return int(power)


def _formation_detail(data: dict, form: dict | None) -> dict:
    if not isinstance(form, dict) or not form.get("hero_ids"):
        return {}
    sol = form.get("soldier_setting") or {}
    counts = {"shield_count": _int(sol.get("shield_count")),
              "spear_count": _int(sol.get("spear_count")),
              "archer_count": _int(sol.get("archer_count"))}
    counts["capacity"] = sum(counts.values())
    return {"hero_ids": _hero_ids_wire(form.get("hero_ids") or []),
            "soldier_setting": counts,
            "power": _formation_power(data, form)}


# ---------------------------------------------------------------------------
# matchmaking / ELO
# ---------------------------------------------------------------------------

def _valid_robot_ids() -> list[int]:
    return sorted(_int(k) for k in _robots().keys())


def _robot_score(a: dict, rid: int) -> int:
    rs = a.setdefault("robot_scores", {})
    r = _robots().get(str(int(rid))) or {}
    return _int(rs.get(str(int(rid))), _int(r.get("point"), _int(_sys().get("default_score"), 1000)))


def _opponent_row(a: dict, rid: int) -> dict:
    r = _robots().get(str(int(rid)))
    if not isinstance(r, dict):
        return {}
    return {"type": 1, "id": int(rid), "scores": _robot_score(a, rid),
            "defence_power": _int(r.get("fight")), "no_opponent_info": False}


def _gen_opponents(a: dict, now: int, rng) -> list[dict]:
    sysc = _sys()
    ids = _valid_robot_ids()
    if not ids:
        return []
    my = _int(a.get("score"), _int(sysc.get("default_score"), 1000))
    front_n = max(0, _int(sysc.get("opponent_front_count"), 3))
    back_n = max(0, _int(sysc.get("opponent_back_count"), 2))
    front_r = max(0, _int(sysc.get("opponent_front_range"), 50))
    back_r = max(0, _int(sysc.get("opponent_back_range"), 100))
    scores = {rid: _robot_score(a, rid) for rid in ids}
    front = [rid for rid in ids if my <= scores[rid] <= my + front_r]
    picked: list[int] = []
    if front:
        k = min(front_n, len(front))
        picked.extend(rng.sample(front, k))
    back = [rid for rid in ids if rid not in picked and my - back_r <= scores[rid] <= my]
    need_back = back_n
    if back and need_back > 0:
        k = min(need_back, len(back))
        picked.extend(rng.sample(back, k))
    total_need = front_n + back_n
    if len(picked) < total_need:
        rest = [rid for rid in ids if rid not in picked]
        rest.sort(key=lambda r: (abs(scores[r] - my), r))
        pool = rest[:max(total_need - len(picked), min(len(rest), total_need))] or rest
        need = min(total_need - len(picked), len(pool))
        if need > 0:
            picked.extend(rng.sample(pool, need))
    return [_opponent_row(a, rid) for rid in picked[:total_need] if rid in scores]


def _get_opponents(st, a: dict, now: int, rng=None) -> list[dict]:
    opp = a.get("opponents")
    if not isinstance(opp, list) or not opp:
        opp = _gen_opponents(a, now, rng or _RNG)
        a["opponents"] = opp
        st.save()
    return [dict(x) for x in opp if isinstance(x, dict)]


def _elo_delta(my_score: int, opp_score: int, win: bool) -> int:
    k = _int(_arena_sys().get("elo_k_value"), 20)
    expected = 1.0 / (1.0 + 10.0 ** ((int(opp_score) - int(my_score)) / 400.0))
    val = k * ((1.0 if win else 0.0) - expected)
    return int(val + 0.5) if val >= 0 else -int(-val + 0.5)


# ---------------------------------------------------------------------------
# actions
# ---------------------------------------------------------------------------

def buy_challenge(st, times: int = 1, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    n = _int(times, 1)
    prices = config().get("buy_prices") or []
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        done = _int(base.get("buy_times"))
        if n < 1:
            return {"code": E_COND, "reason": "bad_times"}
        if done + n > len(prices):
            return {"code": E_COND, "reason": "max_buy", "buy_times": done,
                    "max": len(prices)}
        total = sum(_int(x) for x in prices[done:done + n])
        if st.res(101) < total:
            return {"code": E_ITEM, "reason": "not_enough_diamonds",
                    "need": total, "have": st.res(101)}
        before = {"buy_times": done, "left_times": _int(base.get("left_times"))}
        st.spend(101, total)
        st.note_resource_reason(101, "arena_slg_buy_challenge")
        base["buy_times"] = done + n
        base["left_times"] = _int(base.get("left_times")) + n
        st.save()
        st.audit("arena_slg_buy_challenge", category="arena_slg",
                 before=before,
                 after={"buy_times": base["buy_times"],
                        "left_times": base["left_times"]},
                 detail={"count": n, "cost_diamonds": total,
                         "arena_type": _int(a.get("arena_type")),
                         "cross_groupid": _int(a.get("cross_groupid"))})
        return {"code": 0, "base": base_out(a),
                "spent_res": [{"id": 101, "count": total}]}


def refresh_opponents(st, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    prices = config().get("refresh_prices") or [0]
    interval = _int(_sys().get("refresh_opponent_interval"), 2)
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        if not a.get("opponents"):
            a["opponents"] = _gen_opponents(a, now, rng)
        count = _int(base.get("refresh_opponent_times"))
        last_ts = _int(base.get("refresh_opponent_ts"))
        if last_ts and now - last_ts < interval:
            return {"code": 0, "opponents": [dict(x) for x in a["opponents"]],
                    "refresh_opponent_times": count,
                    "refresh_opponent_ts": last_ts, "too_frequent": True}
        price = _int(prices[min(count, len(prices) - 1)]) if prices else 0
        if price > 0 and st.res(101) < price:
            return {"code": E_ITEM, "reason": "not_enough_diamonds",
                    "need": price, "have": st.res(101)}
        before = {"refresh_opponent_times": count, "refresh_opponent_ts": last_ts,
                  "opponents": [o.get("id") for o in a.get("opponents") or []]}
        if price > 0:
            st.spend(101, price)
            st.note_resource_reason(101, "arena_slg_refresh_opponent")
        opp = _gen_opponents(a, now, rng)
        a["opponents"] = opp
        base["refresh_opponent_times"] = count + 1
        base["refresh_opponent_ts"] = now
        st.save()
        st.audit("arena_slg_refresh_opponent", category="arena_slg",
                 before=before,
                 after={"refresh_opponent_times": count + 1,
                        "refresh_opponent_ts": now,
                        "opponents": [o.get("id") for o in opp]},
                 detail={"cost_diamonds": price,
                         "arena_type": _int(a.get("arena_type")),
                         "cross_groupid": _int(a.get("cross_groupid"))})
        return {"code": 0, "opponents": [dict(x) for x in opp],
                "refresh_opponent_times": count + 1,
                "refresh_opponent_ts": now, "too_frequent": False,
                "spent_res": ([{"id": 101, "count": price}] if price > 0 else [])}


def set_defence(st, hero_raw, soldier_raw, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        a = _ensure(st, now)
        res = _validate_formation(st.data, hero_raw, soldier_raw)
        if res["code"] != 0:
            return res
        form = res["form"]
        before = {"defence_formation": copy.deepcopy(a.get("defence_formation")),
                  "power": _formation_power(st.data, a.get("defence_formation"))}
        a["defence_formation"] = form
        sp = a["players"].get(str(MOCK_UID))
        power = _formation_power(st.data, form)
        if isinstance(sp, dict):
            sp["power"] = power
        st.save()
        st.audit("arena_slg_set_defence", category="arena_slg",
                 before=before, after={"defence_formation": copy.deepcopy(form),
                                       "power": power})
        return {"code": 0, "troop_limit": _troop_limit(st.data), "power": power}


def _alliance_abbr(data: dict) -> str:
    al = data.get("alliance") or {}
    if isinstance(al, dict):
        for k in ("abbr", "short_name", "tag", "name"):
            v = al.get(k)
            if v:
                return str(v)
    return ""


def _default_soldier_id(stype: int) -> int:
    """Lowest-tier real soldier id of an army type (arena_slg soldier_types)."""
    best = None
    for sid_s, info in _soldier_types().items():
        if not isinstance(info, dict) or _int(info.get("type")) != int(stype):
            continue
        key = (_int(info.get("lv"), 99), _int(sid_s))
        if best is None or key < best[0]:
            best = (key, _int(sid_s))
    return best[1] if best else 0


def _soldier_id_map(data: dict) -> dict:
    """army type (1..3) -> real soldier {id, star} for the report formation.

    Highest-tier owned idle soldier of the type (same rule as
    get_defence_team_info / _soldier_entries_for_type); when none is owned the
    lowest config tier id of the army type is used so hero-only slots still
    have a real soldier id for their kill rows.  star is derived from the
    barrack building level (321/322/323) via CityRead.Build2PyrocrystalStep."""
    import battle_stats as _bs
    out = {}
    for stype in (1, 2, 3):
        ents = _soldier_entries_for_type(data, stype, 1)
        sid = _int(ents[0]["id"]) if ents else 0
        sid = sid or _default_soldier_id(stype)
        out[str(stype)] = {"id": sid, "star": _bs.star_for_soldier(data, sid)}
    return out


def _report_playerinfo(st, power: int, uid: int | None = None,
                       nick: str | None = None) -> dict:
    data = st.data
    return {
        "uid": _int(MOCK_UID if uid is None else uid),
        "lv": max(1, _furnace_lv(data)),
        "nickName": str(nick if nick is not None else (data.get("nickname") or "Governor")),
        "image": _int(live_state.player_image(data)),
        "abbr": _alliance_abbr(data),
        "power": _int(power),
        "custom_image": "",
        "skin_map": [],
        "kid": int(live_state.WORLD_KID),
    }


def _experts_battle_list(data: dict) -> list[dict]:
    out = []
    for k, e in (data.get("experts") or {}).items():
        if k == "system" or not isinstance(e, dict):
            continue
        lvl = _int(e.get("level"))
        if lvl <= 0:
            continue
        skills = []
        for skid, sk in (e.get("skills") or {}).items():
            if isinstance(sk, dict) and _int(sk.get("lv")) > 0:
                skills.append({"k": _int(sk.get("id") or skid), "v": _int(sk.get("lv"))})
        skills.sort(key=lambda p: p["k"])
        out.append({"id": _int(e.get("id") or k), "level": lvl,
                    "break_lv": _int(e.get("break_lv")), "skills": skills})
    out.sort(key=lambda x: x["id"])
    return out


def _lords_equipment_report(data: dict) -> list[dict]:
    try:
        import lords_equipment as _le
        items = (_le.push_payload(data) or {}).get("lords_equipments") or []
        return [x for x in items if isinstance(x, dict)]
    except Exception as e:  # noqa: BLE001
        print("[arena_slg report] lords equipment failed: %r" % (e,), flush=True)
        return []


def _player_report_meta(st, form: dict, alloc: list, power: int, *,
                        uid: int | None = None, nick: str | None = None) -> dict:
    import battle_stats as _bs
    data = st.data
    heroes = []
    for p in (form or {}).get("hero_ids") or []:
        try:
            pos, hid = _int(p[0]), _int(p[1])
        except Exception:
            continue
        info = _bs.hero_recon_info(data, hid, idx=pos)
        if info:
            heroes.append(info)
    heroes.sort(key=lambda h: h["idx"])
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    soldier_ids = _bs.player_soldier_meta(data, _soldier_id_map(data))
    ext_skills = _bs.ext_soldier_skills_from_state(data, soldier_ids)
    return {
        "player": _report_playerinfo(st, power, uid=uid, nick=nick),
        "member_id": _int(MOCK_UID if uid is None else uid),
        "heroes": heroes,
        "experts": _experts_battle_list(data),
        "equipment_info": _lords_equipment_report(data),
        "ext_soldier_skills": ext_skills,
        "buff": [],
        "slots": slots,
        "soldier_ids": soldier_ids,
    }


def _robot_report_meta(robot: dict, alloc: list, power: int) -> dict:
    heroes = []
    lvmax = 1
    for i, g in enumerate(robot.get("hero_groups") or [], 1):
        if not isinstance(g, (list, tuple)) or len(g) < 3:
            continue
        hid, star = _int(g[0]), _int(g[1])
        lv = max(1, _int(g[2], 1))
        lvmax = max(lvmax, lv)
        heroes.append({
            "idx": i, "id": hid, "star": star, "lv": lv,
            "arr_skill_lv": [],
            "hero_equipment": {"skill": [], "equip_detail": []},
            "training_lv": 0,
        })
    soldier_ids = {}
    for g in robot.get("soldier_groups") or []:
        if not isinstance(g, (list, tuple)) or len(g) < 3:
            continue
        sid = _int(g[0]); stype = (abs(sid) // 10000) or 0
        if stype in (1, 2, 3) and str(stype) not in soldier_ids:
            soldier_ids[str(stype)] = {"id": sid, "star": _int(g[1])}
    for stype in (1, 2, 3):
        soldier_ids.setdefault(str(stype), {"id": _default_soldier_id(stype), "star": 0})
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {
        "player": {"uid": 0, "lv": lvmax, "nickName": "", "image": 0, "abbr": "",
                   "power": _int(power), "custom_image": "", "skin_map": [], "kid": 0},
        "member_id": _int(robot.get("id")),
        "heroes": heroes,
        "experts": [],
        "equipment_info": [],
        "ext_soldier_skills": [],
        "buff": [],
        "slots": slots,
        "soldier_ids": soldier_ids,
    }


def _report_battle_payload(st, report: dict) -> dict:
    """Full battle_report body stored with the engine fight (falls back to a
    minimal valid body for reports without a stored payload)."""
    rid = _int(report.get("id"))
    win = bool(report.get("win"))
    a = st.data.get(STATE_KEY) if isinstance(st.data, dict) else None
    if isinstance(a, dict):
        b = (a.get("battles") or {}).get(str(rid))
        if isinstance(b, dict) and isinstance(b.get("report_payload"), dict):
            return b["report_payload"]
    return {
        "overview": {
            "result": 1 if win else 2,
            "kid": int(live_state.WORLD_KID),
            "atk": {"count": _int(report.get("atk_total_soldier_count")),
                    "kill_count": 0, "dead_count": 0, "wound_count": 0,
                    "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1},
                    "loss_power": 0},
            "def": {"count": _int(report.get("def_total_soldier_count")),
                    "kill_count": 0, "dead_count": 0, "wound_count": 0,
                    "minor_wound_count": 0,
                    "point": {"x": 1, "y": 1},
                    "loss_power": 0},
        },
        "result_data": {
            "battletype": 5,
            "randomseed": rid,
        },
    }


def get_battle_data_bytes(srv, report: dict) -> bytes:
    payload = _report_battle_payload(srv.state, report)
    try:
        return bytes(srv.c2s.encode("battle_report", payload))
    except Exception as e:  # noqa: BLE001
        print("[arena_slg battle_report] encode failed: %r" % (e,), flush=True)
        return b""


def fight(st, req: dict, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    req = req or {}
    otype = _int(req.get("opponent_type"))
    oid = _int(req.get("opponent_id"))
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        sysc = _sys()
        free_used = _int(base.get("free_times_use"))
        left = _int(base.get("left_times"))
        free_max = _int(sysc.get("free_challenge_times"), 5)
        if free_used >= free_max and left <= 0:
            return {"code": E_COND, "reason": "no_challenge_times"}
        fres = _validate_formation(st.data, req.get("hero_ids"),
                                   req.get("soldier_setting"))
        if fres["code"] != 0:
            return fres
        atk_form = fres["form"]
        atk_power = _formation_power(st.data, atk_form)
        if atk_power <= 0:
            return {"code": E_COND, "reason": "zero_power"}
        if not a.get("opponents"):
            a["opponents"] = _gen_opponents(a, now, rng)
        opp_list = a.get("opponents") or []
        if otype == 1:
            if str(oid) not in _robots():
                return {"code": E_COND, "reason": "robot_not_found"}
            if not any(_int(o.get("type"), 1) == 1 and _int(o.get("id")) == oid
                       for o in opp_list if isinstance(o, dict)):
                return {"code": E_COND, "reason": "not_in_opponent_list"}
            robot = _robots()[str(oid)]
            opp_score = _robot_score(a, oid)
            def_power = _int(robot.get("fight"))
            def_total = sum(_int(g[2]) for g in (robot.get("soldier_groups") or [])
                            if isinstance(g, list) and len(g) >= 3)
        elif otype == 0:
            p = (a.get("players") or {}).get(str(oid))
            if oid == MOCK_UID or not isinstance(p, dict) or not p.get("defence_formation"):
                return {"code": E_COND, "reason": "opponent_not_found"}
            opp_score = _int(p.get("score"), _int(sysc.get("default_score"), 1000))
            def_form = p.get("defence_formation")
            def_power = _formation_power(st.data, def_form)
            sol = def_form.get("soldier_setting") or {}
            def_total = sum(_int(sol.get(k)) for k in
                            ("shield_count", "spear_count", "archer_count"))
        else:
            return {"code": E_COND, "reason": "bad_opponent_type"}
        # --- original client battle engine (v1.35.46 logic port) ---
        import battle_stats as _bs
        rid = _int(a.get("next_report"), 781001)
        atk_side, atk_alloc = _bs.side_with_counts_alloc(
            st.data, atk_form.get("hero_ids"), atk_form.get("soldier_setting"))
        if otype == 1:
            def_side, def_alloc = _bs.robot_side_slg_alloc(robot)
        else:
            def_side, def_alloc = _bs.side_with_counts_alloc(
                st.data, (def_form or {}).get("hero_ids"),
                (def_form or {}).get("soldier_setting"))
        engine_used = bool(atk_side and def_side)
        engine_meta = None
        battle_wire = None
        report_payload = None
        if engine_used:
            flat = _bs.make_battle(
                atk_side, def_side, seed=rid, battle_type=5,
                limit_time=120000, battle_id=rid,
                version=int((st.data.get("misc") or {}).get("client_version") or 1))
            _bs.attach_expert_effect_map(flat, st.data)
            eres = _bs.simulate(flat, with_units=True)
            win = bool(eres["is_victory"])
            battle_wire = _bs.to_wire(flat)
            atk_meta = _player_report_meta(st, atk_form, atk_alloc, atk_power)
            if otype == 1:
                def_meta = _robot_report_meta(robot, def_alloc, def_power)
            else:
                def_meta = _player_report_meta(
                    st, def_form or {}, def_alloc, def_power, uid=oid,
                    nick=str((p or {}).get("nickName") or ""))
            try:
                report_payload = _bs.build_report_payload(
                    battletype=5, seed=rid, kid=int(live_state.WORLD_KID),
                    atk_won=win, flat=flat, result=eres,
                    atk_meta=atk_meta, def_meta=def_meta)
            except Exception as e:  # noqa: BLE001
                print("[arena_slg report] payload build failed: %r" % (e,), flush=True)
                report_payload = None
            ov = (report_payload or {}).get("overview") or {}
            engine_meta = {
                "engine": "original_v1.35.46", "seed": rid,
                "time": int(eres.get("battle_time") or 0),
                "frames": int(eres.get("frames") or 0),
                "timeout": bool(eres.get("is_timeout")),
                "end_data": eres.get("end_data") or [],
                "kill_events": len(eres.get("kill_events") or []),
                "casualties": {
                    "atk": {"kill": _int((ov.get("atk") or {}).get("kill_count")),
                            "dead": _int((ov.get("atk") or {}).get("dead_count")),
                            "wound": _int((ov.get("atk") or {}).get("wound_count")),
                            "minor_wound": _int((ov.get("atk") or {}).get("minor_wound_count"))},
                    "def": {"kill": _int((ov.get("def") or {}).get("kill_count")),
                            "dead": _int((ov.get("def") or {}).get("dead_count")),
                            "wound": _int((ov.get("def") or {}).get("wound_count")),
                            "minor_wound": _int((ov.get("def") or {}).get("minor_wound_count"))},
                },
            }
        else:
            win = atk_power >= def_power
        my_old = _int(a.get("score"), _int(sysc.get("default_score"), 1000))
        delta = _elo_delta(my_old, opp_score, win)
        my_new = max(0, my_old + delta)
        opp_new = max(0, opp_score - delta)
        rank_old = rank_of(a, MOCK_UID)
        # consume challenge time
        if free_used < free_max:
            base["free_times_use"] = free_used + 1
        else:
            base["left_times"] = left - 1
        # score + ELO
        a["score"] = my_new
        a["score_time"] = now
        if otype == 1:
            a.setdefault("robot_scores", {})[str(oid)] = opp_new
            for o in opp_list:
                if isinstance(o, dict) and _int(o.get("id")) == oid and _int(o.get("type"), 1) == 1:
                    o["scores"] = opp_new
        else:
            p = a["players"][str(oid)]
            p["score"] = opp_new
            p["score_time"] = now
        # reward from real arena_explore_award by furnace level
        row = _arena.award_for_level(_furnace_lv(st.data))
        pairs = row.get("victory_award" if win else "lose_award") or []
        granted = _arena.grant_pairs(st, pairs, "arena_slg_fight_%s" % ("win" if win else "lose"), rng)
        # report
        a["next_report"] = rid + 1
        revenged = False
        req_rid = _int(req.get("report_id"))
        if req_rid:
            for rep in a.get("reports") or []:
                if isinstance(rep, dict) and _int(rep.get("id")) == req_rid:
                    rep["revenged"] = True
                    revenged = True
                    break
        atk_sols = atk_form.get("soldier_setting") or {}
        atk_total = sum(_int(atk_sols.get(k)) for k in
                        ("shield_count", "spear_count", "archer_count"))
        report = {
            "id": rid, "atk_id": MOCK_UID, "atk_score_origin": my_old,
            "atk_score_new": my_new, "def_type": otype, "def_id": oid,
            "def_score_origin": opp_score, "def_score_new": opp_new,
            "win": bool(win), "revenged": False,
            "atk_attack_power": int(atk_power),
            "atk_defence_power": _formation_power(st.data, a.get("defence_formation")),
            "def_defence_power": int(def_power), "time": now, "is_slg": True,
        }
        a["attack_formation"] = copy.deepcopy(atk_form)
        sp = a["players"].get(str(MOCK_UID))
        if isinstance(sp, dict):
            sp["score"] = my_new
            sp["score_time"] = now
        rank_new = rank_of(a, MOCK_UID)
        reports = a.setdefault("reports", [])
        reports.append(report)
        limit = max(1, _int(sysc.get("report_count_limit"), 50))
        if len(reports) > limit:
            del reports[:-limit]
        battles = a.setdefault("battles", {})
        battles[str(rid)] = {
            "id": rid, "battle_data": battle_wire, "win": bool(win),
            "engine": engine_meta, "atk_power": int(atk_power),
            "def_power": int(def_power),
            "report_payload": report_payload,
        }
        keep_ids = {str(_int(r.get("id"))) for r in reports if isinstance(r, dict)}
        for stale in [k for k in battles if k not in keep_ids]:
            battles.pop(stale, None)
        st.save()
        st.audit("arena_slg_fight", category="arena_slg",
                 before={"score": my_old, "rank": rank_old,
                         "robot_score": opp_score if otype == 1 else None,
                         "free_times_use": free_used, "left_times": left},
                 after={"score": my_new, "rank": rank_new,
                        "robot_score": opp_new if otype == 1 else None,
                        "free_times_use": _int(base.get("free_times_use")),
                        "left_times": _int(base.get("left_times")),
                        "report_id": rid, "win": bool(win)},
                 detail={"opponent_type": otype, "opponent_id": oid,
                         "atk_power": atk_power, "def_power": def_power,
                         "arena_type": _int(a.get("arena_type")),
                         "cross_groupid": _int(a.get("cross_groupid")),
                         "rewards": granted.get("rewards"),
                         "revenge": revenged, "battle": engine_meta})
        base_copy = base_out(a)
        report_copy = copy.deepcopy(report)
        ov = (report_payload or {}).get("overview") or {}
        atk_ov = ov.get("atk") or {}
        def_ov = ov.get("def") or {}
        if report_payload:
            atk_total_out = _int(atk_ov.get("count"), atk_total)
            def_total_out = _int(def_ov.get("count"), def_total)
            atk_wound_out = (_int(atk_ov.get("dead_count")) + _int(atk_ov.get("wound_count"))
                             + _int(atk_ov.get("minor_wound_count")))
            def_wound_out = (_int(def_ov.get("dead_count")) + _int(def_ov.get("wound_count"))
                             + _int(def_ov.get("minor_wound_count")))
        else:
            atk_total_out, def_total_out = atk_total, def_total
            atk_wound_out = def_wound_out = 0
        fight_result = {
            "win": bool(win),
            "atk_total_soldier_count": atk_total_out,
            "atk_wound_soldier_count": atk_wound_out,
            "def_total_soldier_count": def_total_out,
            "def_wound_soldier_count": def_wound_out,
            "atk_expression_info": [],
            "def_expression_info": [],
        }
        return {"code": 0, "base": base_copy, "report": report_copy,
                "rank_old": rank_old, "rank_new": rank_new,
                "fight_result": fight_result,
                "rewards": granted.get("rewards") or [],
                "res_add": granted.get("res_add") or [],
                "bag_add": granted.get("bag_add") or [],
                "equip_add": granted.get("equip_add") or []}


def get_daily_reward(st, now: int | None = None, rng=None) -> dict:
    now = _now() if now is None else int(now)
    rng = rng if rng is not None else _RNG
    cfg = config().get("daily_reward") or {}
    with st.lock:
        a = _ensure(st, now)
        base = a["base"]
        need = _int(cfg.get("times"), 5)
        done_times = (_int(base.get("free_times_use")) + _int(base.get("buy_times"))
                      - _int(base.get("left_times")))
        if base.get("daily_reward"):
            return {"code": E_COND, "reason": "already_claimed", "base": base_out(a)}
        if done_times < need:
            return {"code": E_COND, "reason": "not_completed", "done": done_times,
                    "need": need, "base": base_out(a)}
        granted = _arena.grant_pairs(st, cfg.get("reward") or [], "arena_slg_daily_reward", rng)
        base["daily_reward"] = True
        st.save()
        st.audit("arena_slg_daily_reward", category="arena_slg",
                 before={"daily_reward": False, "done_times": done_times},
                 after={"daily_reward": True, "done_times": done_times},
                 detail={"rewards": granted.get("rewards"),
                         "details": granted.get("details"),
                         "arena_type": _int(a.get("arena_type")),
                         "cross_groupid": _int(a.get("cross_groupid"))})
        return {"code": 0, "base": base_out(a), "rewards": granted.get("rewards") or [],
                "res_add": granted.get("res_add") or [],
                "bag_add": granted.get("bag_add") or [],
                "equip_add": granted.get("equip_add") or []}


def rank_range(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        a = _ensure(st, now)
        rm = _rank_map(a)
        players = sorted((p for p in (a.get("players") or {}).values() if isinstance(p, dict)),
                         key=lambda p: rm.get(_int(p.get("uid")), 999999))
        rows = []
        for p in players:
            rows.append({"key": _int(p.get("uid")),
                         "value": [_int(p.get("score")), _int(p.get("score_time")),
                                   _int(p.get("power"))]})
        mine = next((r for r in rows if r["key"] == MOCK_UID),
                    {"key": MOCK_UID,
                     "value": [_int(a.get("score")), _int(a.get("score_time")), 0]})
        return {"list_data": rows, "data": mine,
                "rank": int(rm.get(MOCK_UID, 0)),
                "cross_groupid": _int(a.get("cross_groupid"), 0)}


def formation_info(st, now: int | None = None) -> dict:
    now = _now() if now is None else int(now)
    with st.lock:
        a = _ensure(st, now)
        attack = _formation_detail(st.data, a.get("attack_formation"))
        defence = _formation_detail(st.data, a.get("defence_formation"))
        return {"attack_formation": attack, "defence_formation": defence,
                "troop_limit": _troop_limit(st.data)}


def _soldier_entries_for_type(data: dict, stype: int, count: int) -> list[dict]:
    """Highest-tier owned idle soldier of `stype` (matches client
    ArenaSlgHelper.GetSoldierDic -> max unlocked soldier of that type)."""
    if count <= 0:
        return []
    idle = ((data.get("soldiers") or {}).get("idle") or {})
    stypes = _soldier_types()
    best = None
    for sid, c in idle.items():
        if _int(c) <= 0:
            continue
        info = stypes.get(str(_int(sid)))
        if not isinstance(info, dict) or _int(info.get("type")) != int(stype):
            continue
        key = (_int(info.get("lv")), _int(info.get("quality")), _int(sid))
        if best is None or key > best[0]:
            best = (key, _int(sid))
    if best is None:
        return []
    sid = best[1]
    return [{"id": sid, "star": 0, "count": int(count)}]


def defence_team(st, uid: int, now: int | None = None) -> dict:
    uid = _int(uid)
    now = _now() if now is None else int(now)
    robots = _robots()
    if str(uid) in robots:
        r = robots[str(uid)]
        hero_list = []
        for i, g in enumerate(r.get("hero_groups") or [], 1):
            if len(g) >= 3:
                hero_list.append({"idx": i, "id": _int(g[0]), "star": _int(g[1]),
                                  "lv": _int(g[2]), "training_lv": 0})
        soldier_map = [{"id": _int(g[0]), "star": _int(g[1]), "count": _int(g[2])}
                       for g in (r.get("soldier_groups") or [])
                       if isinstance(g, list) and len(g) >= 3]
        return {"code": 0, "hero_list": hero_list, "soldier_map": soldier_map,
                "expert_list": [], "power": _int(r.get("fight"))}
    with st.lock:
        a = _ensure(st, now)
        if uid == MOCK_UID:
            form = a.get("defence_formation")
            if not isinstance(form, dict):
                return {"code": 0, "hero_list": [], "soldier_map": [],
                        "expert_list": [], "power": 0}
            hero_list = []
            for pos, hid in form.get("hero_ids") or []:
                h = (st.data.get("heroes") or {}).get(str(_int(hid)))
                if not isinstance(h, dict):
                    continue
                hero_list.append({
                    "idx": _int(pos), "id": _int(hid),
                    "star": _int(h.get("star")), "lv": _int(h.get("lev"), 1),
                    "training_lv": _int(h.get("training_lev")), "arr_skill_lv": [],
                })
            sol = form.get("soldier_setting") or {}
            soldier_map = []
            soldier_map += _soldier_entries_for_type(st.data, 1, _int(sol.get("shield_count")))
            soldier_map += _soldier_entries_for_type(st.data, 2, _int(sol.get("spear_count")))
            soldier_map += _soldier_entries_for_type(st.data, 3, _int(sol.get("archer_count")))
            return {"code": 0, "hero_list": hero_list, "soldier_map": soldier_map,
                    "expert_list": [], "power": _formation_power(st.data, form)}
        p = (a.get("players") or {}).get(str(uid))
        if not isinstance(p, dict):
            return {"code": E_COND, "reason": "player_not_found"}
        return {"code": E_COND, "reason": "player_not_found"}


# ---------------------------------------------------------------------------
# dispatch / handler registration
# ---------------------------------------------------------------------------

def dispatch(srv, conn, name: str, req: dict) -> dict:
    st = srv.state
    req = req or {}
    now = _now()
    if not st.data.get("natural_start"):
        # legacy fixtures keep the previous handlers byte-for-byte
        if name in _PREV_ON_REQ:
            return _arena._LEGACY_DISPATCH(srv, conn, name, req)
        orig = _ORIG.get(name)
        return orig(srv, conn, req) if orig is not None else ok(code=E_COND)
    if not natural_unlocked(st.data, now):
        return ok(code=E_COND)
    if name == "req_arena_slg_get_opponent":
        with st.lock:
            a = _ensure(st, now)
            opp = _get_opponents(st, a, now)
        return ok(opponents=opp)
    if name == "req_arena_slg_refresh_opponent":
        res = refresh_opponents(st, now)
        if res["code"] != 0:
            return ok(code=res["code"],
                      refresh_opponent_times=_int((st.data.get(STATE_KEY) or {}).get("base", {}).get("refresh_opponent_times")),
                      refresh_opponent_ts=_int((st.data.get(STATE_KEY) or {}).get("base", {}).get("refresh_opponent_ts")))
        if res.get("spent_res"):
            push(srv, conn, "notify_resource_update",
                 {"type": "del", "data": res["spent_res"]})
        return ok(opponents=res["opponents"],
                  refresh_opponent_times=res["refresh_opponent_times"],
                  refresh_opponent_ts=res["refresh_opponent_ts"])
    if name == "req_arena_slg_get_formation_info":
        res = formation_info(st, now)
        return ok(attack_formation=res["attack_formation"],
                  defence_formation=res["defence_formation"],
                  troop_limit=res["troop_limit"])
    if name == "req_arena_slg_set_defence_formation":
        res = set_defence(st, req.get("hero_ids"), req.get("soldier_setting"), now)
        if res["code"] != 0:
            return ok(code=res["code"])
        return ok(troop_limit=res["troop_limit"], power=res["power"])
    if name == "req_arena_slg_get_defence_team_info":
        res = defence_team(st, req.get("uid"), now)
        if res["code"] != 0:
            return ok(code=res["code"])
        return ok(hero_list=res["hero_list"], soldier_map=res["soldier_map"],
                  expert_list=res["expert_list"], power=res["power"])
    if name == "req_arena_slg_fight":
        res = fight(st, req, now)
        if res["code"] != 0:
            return ok(code=res["code"])
        if res.get("res_add"):
            push(srv, conn, "notify_resource_update",
                 {"type": "add", "data": res["res_add"]})
        if res.get("bag_add"):
            push(srv, conn, "notify_backpack_update",
                 {"type": "add", "data": res["bag_add"]})
        if res.get("equip_add"):
            push(srv, conn, "notify_equipment_update",
                 {"equip_common": res["equip_add"], "equip_detail_change": []})
        return ok(base=res["base"], report=res["report"],
                  rank_old=res["rank_old"], rank_new=res["rank_new"],
                  fight_result=res["fight_result"], rewards=res["rewards"],
                  reward_expert_effect_map=[])
    if name == "req_arena_slg_get_battle_data":
        rid = _int(req.get("report_id"))
        with st.lock:
            a = _ensure(st, now)
            rep = next((r for r in a.get("reports") or []
                        if isinstance(r, dict) and _int(r.get("id")) == rid), None)
        if not isinstance(rep, dict):
            return ok(code=E_COND)
        return ok(battle_data=get_battle_data_bytes(srv, rep))
    if name == "req_arena_slg_read_report":
        rid = _int(req.get("report_id"))
        with st.lock:
            a = _ensure(st, now)
            before = _int(a["base"].get("read_report_id"))
            a["base"]["read_report_id"] = rid
            st.save()
            st.audit("arena_slg_read_report", category="arena_slg",
                     before={"read_report_id": before},
                     after={"read_report_id": rid})
        return ok()
    if name == "req_arena_slg_get_daily_reward":
        res = get_daily_reward(st, now)
        if res["code"] != 0:
            return ok(code=res["code"], base=res.get("base") or {})
        if res.get("res_add"):
            push(srv, conn, "notify_resource_update",
                 {"type": "add", "data": res["res_add"]})
        if res.get("bag_add"):
            push(srv, conn, "notify_backpack_update",
                 {"type": "add", "data": res["bag_add"]})
        if res.get("equip_add"):
            push(srv, conn, "notify_equipment_update",
                 {"equip_common": res["equip_add"], "equip_detail_change": []})
        return ok(base=res["base"])
    if name == "req_arena_slg_get_share_battle_data":
        key = req.get("share_key")
        rid = _int(key)
        with st.lock:
            a = _ensure(st, now)
            rep = next((r for r in a.get("reports") or []
                        if isinstance(r, dict) and _int(r.get("id")) == rid), None)
        if not isinstance(rep, dict):
            return ok(code=E_COND)
        return ok(battle_data=get_battle_data_bytes(srv, rep),
                  atk_attack_power=_int(rep.get("atk_attack_power")),
                  def_defence_power=_int(rep.get("def_defence_power")),
                  battle_ts=_int(rep.get("time")))
    if name == "req_arena_slg_buy_challenge_times":
        res = buy_challenge(st, req.get("buy_times"), now)
        if res["code"] != 0:
            return ok(code=res["code"])
        if res.get("spent_res"):
            push(srv, conn, "notify_resource_update",
                 {"type": "del", "data": res["spent_res"]})
        return ok(base=res["base"])
    if name == "req_arena_slg_rank_range":
        # response schema has no `code` field; locked gate yields empty body
        return rank_range(st, now)
    return ok(code=E_COND)


def _make_handler(name: str):
    def h(srv, conn, req):
        return dispatch(srv, conn, name, req)
    h.__name__ = "h_" + name
    h.__qualname__ = h.__name__
    return h


for _n in REQ_NAMES:
    if _n in features.HANDLERS or _n in _ORIG:
        features.HANDLERS[_n] = _make_handler(_n)
