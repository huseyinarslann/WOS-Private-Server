"""World-map Chief's City attack battles (req_world_march type 2/100).

Natural-start marches targeting another Chief's City (world map object type 1
with uid != own uid; e.g. state.world.bot_cities entries) are resolved with
the original client battle engine (battletype 7 = MailDefine.BattleType.City):

  * attacker side = the real marching formation (heroes + soldier ids/counts)
    built with battle_stats.side_from_soldier_list_alloc; report meta carries
    real hero recon, barracks star, refine ext_soldier_skills and lords
    equipment/experts.
  * defender side = target city's garrison is not persisted in state, so it is
    projected from the target city level (same estimated formula as the prior
    world-march battle rating: arating * (0.45 + 0.03*lv), 3 units x 10
    soldiers) and marked enemy_projected in report meta/audit.
  * active Supremacy War alliance skills are read from
    data.supremacy_war.buffs; Build Report skill changes for battletype 7
    attacker (201 Dragonic Revival dead->wounded) are applied via
    battle_stats.supremacy_report_skill_changes.
  * build_report_payload produces the full battle_report; attacker casualties
    (dead/wounded/lightly wounded) are applied to the march squad from the
    report: dead are removed, severely wounded go to soldiers.wounded
    (Infirmary state + audit), lightly wounded stay in the squad and return on
    arrival.  The full report is persisted in world.battle_reports and sent as
    a structured Battle/atk_city mail (msgpack content.content.battle_result
    + cover param atk_uid/def_uid) so the client can render the original
    battle report UI.
"""
from __future__ import annotations

import base64
import time

import battle_stats as BS
import live_state

MAIL_TYPE_BATTLE = 30       # MailDefine.Mail_Type.Battle
MAIL_SUBTYPE_ATK_CITY = 1   # MailDefine.Mail_SubType.atk_city
CITY_BATTLE_TYPE = 7        # MailDefine.BattleType.City
REPORT_CAP = 60


def _int(v, d=0):
    try:
        if isinstance(v, bool):
            return int(v)
        return int(v)
    except (TypeError, ValueError):
        return d


def _squad_pairs(m: dict) -> tuple[list[list[int]], list[dict]]:
    sq = (m or {}).get("squad_list") or {}
    hlist: list[list[int]] = []
    for hh in sq.get("hero_id") or []:
        if not isinstance(hh, dict):
            continue
        hk = _int(hh.get("k") or hh.get("id") or 0)
        hv = _int(hh.get("v") or hh.get("hero_id") or 0)
        if hv > 0:
            hlist.append([hk if hk > 0 else len(hlist) + 1, hv])
    slist: list[dict] = []
    for ss in sq.get("soldier") or []:
        if not isinstance(ss, dict):
            continue
        sid = _int(ss.get("id") or 0)
        cnt = _int(ss.get("count") or 0)
        if sid > 0 and cnt > 0:
            slist.append({"id": sid, "count": cnt})
    return hlist, slist


def _army_of_soldier(sid: int) -> int:
    t = abs(_int(sid)) // 10000
    return t if t in (1, 2, 3) else 1


def _build_atk_meta(st, hlist, slist, alloc, power: int) -> dict:
    import arena_slg as _aslg
    data = st.data
    heroes = []
    for pos, hid in hlist:
        info = BS.hero_recon_info(data, hid, idx=pos)
        if info:
            heroes.append(info)
    heroes.sort(key=lambda h: h["idx"])
    # dominant real soldier id per army type (matches squad composition)
    by_type: dict[int, dict[int, int]] = {}
    for it in slist:
        sid = it["id"]; cnt = it["count"]
        by_type.setdefault(_army_of_soldier(sid), {})
        by_type[_army_of_soldier(sid)][sid] = by_type[_army_of_soldier(sid)].get(sid, 0) + cnt
    sids = {}
    for t in (1, 2, 3):
        bucket = by_type.get(t) or {}
        if bucket:
            sid = sorted(bucket.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        else:
            sid = BS.default_soldier_id(t)
        sids[str(t)] = {"id": sid}
    sids = BS.player_soldier_meta(data, sids)
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {
        "player": _aslg._report_playerinfo(st, power),
        "member_id": live_state.MOCK_UID,
        "heroes": heroes,
        "experts": _aslg._experts_battle_list(data),
        "equipment_info": _aslg._lords_equipment_report(data),
        "ext_soldier_skills": BS.ext_soldier_skills_from_state(data, sids),
        "buff": [],
        "slots": slots,
        "soldier_ids": sids,
    }


def _build_def_meta(st, tinfo: dict, alloc, rating: int) -> dict:
    uid = _int(tinfo.get("uid"))
    # projected defender garrison is estimate: default soldier ids, star 0
    sids = {str(t): {"id": BS.default_soldier_id(t), "star": 0} for t in (1, 2, 3)}
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {
        "player": {
            "uid": uid, "lv": max(1, _int(tinfo.get("lv"), 30)),
            "nickName": str(tinfo.get("nickName") or tinfo.get("nick") or ""),
            "image": _int(tinfo.get("image"), 1001), "abbr": str(tinfo.get("abbr") or ""),
            "power": _int(rating), "custom_image": "", "skin_map": [],
            "aid": _int(tinfo.get("aid")), "kid": _int(tinfo.get("kid"), live_state.WORLD_KID),
        },
        "member_id": uid,
        "heroes": [],
        "experts": [],
        "equipment_info": [],
        "ext_soldier_skills": [],
        "buff": [],
        "slots": slots,
        "soldier_ids": sids,
    }


def _build_def_meta_bot(bot: dict, bot_state: dict, alloc, rating: int) -> dict:
    """Persisted real bot profile -> defender report/recon meta."""
    import arena_slg as _aslg
    import world_cities as WC
    uid = _int(bot.get("uid"))
    heroes = []
    for pos, hid in WC.bot_hero_pairs(bot):
        info = BS.hero_recon_info(bot_state, hid, idx=pos)
        if info:
            heroes.append(info)
    heroes.sort(key=lambda h: h["idx"])
    by_type: dict[int, dict[int, int]] = {}
    for it in WC.bot_soldier_list(bot):
        sid, cnt = _int(it.get("id")), _int(it.get("count"))
        if sid > 0 and cnt > 0:
            by_type.setdefault(_army_of_soldier(sid), {})
            by_type[_army_of_soldier(sid)][sid] = by_type[_army_of_soldier(sid)].get(sid, 0) + cnt
    sids = {}
    for t in (1, 2, 3):
        bucket = by_type.get(t) or {}
        sid = sorted(bucket.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if bucket else BS.default_soldier_id(t)
        sids[str(t)] = {"id": sid}
    sids = BS.player_soldier_meta(bot_state, sids)
    slots = {}
    for a in alloc or []:
        slots[str(_int(a.get("slot")))] = {"hid": _int(a.get("hid")),
                                           "army": _int(a.get("army")),
                                           "count": _int(a.get("count"))}
    return {
        "player": {
            "uid": uid, "lv": max(1, _int(bot.get("furnace_lv") or bot.get("lv"), 30)),
            "nickName": str(bot.get("nick") or bot.get("nickName") or ""),
            "image": _int(bot.get("image"), 1001), "abbr": str(bot.get("abbr") or ""),
            "power": _int(bot.get("power") or rating), "custom_image": "", "skin_map": [],
            "aid": _int(bot.get("aid")), "kid": _int(bot.get("kid"), live_state.WORLD_KID),
        },
        "member_id": uid,
        "heroes": heroes,
        "experts": [],
        "equipment_info": _aslg._lords_equipment_report(bot_state),
        "ext_soldier_skills": BS.ext_soldier_skills_from_state(bot_state, sids),
        "buff": [],
        "slots": slots,
        "soldier_ids": sids,
    }


def _weighted_alloc(weights: list[int], total: int) -> list[int]:
    ws = [max(0, _int(w)) for w in (weights or [])]
    tot = sum(ws)
    total = max(0, min(_int(total), tot))
    if total <= 0 or tot <= 0:
        return [0] * len(ws)
    raw = [total * w / float(tot) for w in ws]
    out = [int(x) for x in raw]
    rem = total - sum(out)
    order = sorted(range(len(ws)), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[:rem]:
        out[i] += 1
    return out


def apply_attacker_casualties(st, m: dict, payload: dict, now: int,
                              report_id: int) -> dict:
    """Apply report attacker casualties to march squad + Infirmary state."""
    data = st.data
    formations = (((payload.get("result_data") or {}).get("atk") or {})
                  .get("formations") or [])
    details: dict[int, dict] = {}
    if formations:
        for form in formations[0].get("formation") or []:
            army = _int(form.get("soldier_type") or 0)
            for det in form.get("detail") or []:
                rec = details.setdefault(army, {"dead": 0, "wound": 0, "minor": 0})
                rec["dead"] += max(0, _int(det.get("dead_count")))
                rec["wound"] += max(0, _int(det.get("wound_count")))
                rec["minor"] += max(0, _int(det.get("minor_wound_count")))
    squad = (m.get("squad_list") or {}).get("soldier") or []
    entries = []
    for idx, sq in enumerate(squad):
        if not isinstance(sq, dict):
            continue
        sid = _int(sq.get("id")); cnt = _int(sq.get("count"))
        if sid > 0 and cnt > 0:
            entries.append((idx, sid, _army_of_soldier(sid), cnt))
    by_army: dict[int, list[tuple[int, int, int, int]]] = {}
    for e in entries:
        by_army.setdefault(e[2], []).append(e)
    dead_total = wound_total = minor_total = 0
    dead_by: dict[int, int] = {}
    wound_by: dict[int, int] = {}
    minor_by: dict[int, int] = {}
    for army, det in details.items():
        group = by_army.get(army) or []
        if not group:
            continue
        total = sum(x[3] for x in group)
        dead = min(_int(det.get("dead")), total)
        alloc_d = _weighted_alloc([x[3] for x in group], dead)
        remain = [x[3] - a for x, a in zip(group, alloc_d)]
        wound = min(_int(det.get("wound")), sum(remain))
        alloc_w = _weighted_alloc(remain, wound)
        remain2 = [r - w for r, w in zip(remain, alloc_w)]
        minor = min(_int(det.get("minor")), sum(remain2))
        alloc_m = _weighted_alloc(remain2, minor)
        for (idx, sid, _a, _c), dd, ww, mm in zip(group, alloc_d, alloc_w, alloc_m):
            sq = squad[idx]
            if dd:
                dead_by[sid] = dead_by.get(sid, 0) + dd
                dead_total += dd
            if ww:
                wound_by[sid] = wound_by.get(sid, 0) + ww
                wound_total += ww
            if mm:
                minor_by[sid] = minor_by.get(sid, 0) + mm
                minor_total += mm
            sq["count"] = max(0, _int(sq.get("count")) - dd - ww)
            if mm:
                sq["minor_wound"] = _int(sq.get("minor_wound")) + mm
    # drop destroyed/evacuated entries; lightly wounded stay in squad
    if isinstance(squad, list):
        squad[:] = [sq for sq in squad
                    if isinstance(sq, dict) and _int(sq.get("count")) > 0]
    if wound_by:
        wmap = data.setdefault("soldiers", {}).setdefault("wounded", {})
        before_w = {str(k): _int(v) for k, v in wmap.items() if _int(v) > 0}
        for sid, cnt in wound_by.items():
            wmap[str(sid)] = _int(wmap.get(str(sid))) + cnt
        after_w = {str(k): _int(v) for k, v in wmap.items() if _int(v) > 0}
        try:
            st.audit("hospital_wound", category="hospital",
                     before={"wounded": before_w}, after={"wounded": after_w},
                     detail={"march_id": _int(m.get("id")), "source": "world_city_battle",
                             "report_id": _int(report_id), "wounded": wound_total})
        except Exception:  # noqa: BLE001
            pass
    return {
        "dead": dead_total, "wound": wound_total, "minor_wound": minor_total,
        "dead_by": dead_by, "wound_by": wound_by, "minor_by": minor_by,
        "wounded_pairs": [{"k": k, "v": v} for k, v in sorted(wound_by.items())],
        "dead_pairs": [{"k": k, "v": v} for k, v in sorted(dead_by.items())],
    }


def _add_battle_mail_locked(srv, st, payload: dict, target_uid: int,
                            now: int) -> tuple[int, dict]:
    raw = b""
    try:
        if srv is not None and getattr(srv, "c2s", None) is not None:
            raw = bytes(srv.c2s.encode("battle_report", payload))
    except Exception:  # noqa: BLE001
        raw = b""
    # JSON-safe state: raw battle_report bytes are base64-encoded in state and
    # decoded back to msgpack binary in req_mail_detail_info.
    content_obj = {"content": {
        "battle_result_b64": base64.b64encode(raw).decode("ascii")}}
    cover_param = {
        "atk_uid": live_state.MOCK_UID, "def_uid": _int(target_uid),
        "atk_hero_gen": 0, "def_hero_gen": 0, "battlefield_id": "",
    }
    mail = st.data.setdefault("mail", {})
    mails = mail.setdefault("mails", [])
    mid = _int(mail.get("next_id"), 1) or 1
    mail["next_id"] = mid + 1
    rec = {
        "id": mid, "type": MAIL_TYPE_BATTLE, "second_type": MAIL_SUBTYPE_ATK_CITY,
        "title": "", "content": "", "ts": int(now), "read": False,
        "collected": False, "rewards": [], "deadline": 0,
        "content_obj": content_obj, "cover_param": cover_param,
    }
    mails.append(rec)
    try:
        import features as _feat
        cover = _feat._mail_cover(rec)
    except Exception:  # noqa: BLE001
        cover = {}
    return mid, cover


def resolve_city_march(srv, st, m: dict, now: int, march_events: list,
                       target: dict | None = None, capital: bool = False) -> dict | None:
    """Resolve one completed atk_city / atk_capital march (state 3 -> battle).

    City targets: if the target uid is one of the persisted bot profiles in
    state.world.bot_cities, the defender side + report meta + casualties come
    from that real profile (enemy_projected=False).  Unknown targets retain the
    legacy level-projected defender fallback.
    Capital target: occupant alliance's leader profile (RagnarLegion Ragnar
    when the castle is enemy-held) is used as the real defender.
    """
    import world_cities as WC
    data = st.data
    kind = "atk_capital" if capital else "atk_city"
    if capital:
        occ = live_state.capital_occupant(data)
        target_uid = _int(occ.get("uid"))
        tinfo = {
            "uid": target_uid, "aid": _int(occ.get("aid")),
            "abbr": str(occ.get("abbr") or ""), "nickName": str(occ.get("nick") or ""),
            "nick": str(occ.get("nick") or ""), "lv": 80,
            "kid": live_state.WORLD_KID, "image": 1014, "capital": True,
        }
        bot = WC.find_bot(data, target_uid)
        if bot:
            tinfo.update({"lv": _int(bot.get("furnace_lv") or bot.get("lv"), 80),
                          "nickName": str(bot.get("nick") or tinfo["nickName"]),
                          "nick": str(bot.get("nick") or tinfo["nick"]),
                          "abbr": str(bot.get("abbr") or tinfo["abbr"]),
                          "aid": _int(bot.get("aid")), "image": _int(bot.get("image"), 1014)})
    else:
        tinfo = m.get("_target_city")
        if not isinstance(tinfo, dict) or _int(tinfo.get("uid")) <= 0:
            tinfo = {}
            if isinstance(target, dict):
                tinfo = dict(target)
                for v in target.values():
                    if isinstance(v, dict):
                        tinfo = dict(v)
                        break
        target_uid = _int(tinfo.get("uid"))
        bot = WC.find_bot(data, target_uid)
        if bot:
            tinfo.update({"lv": _int(bot.get("furnace_lv") or bot.get("lv"), 30),
                          "nickName": str(bot.get("nick") or tinfo.get("nickName") or ""),
                          "aid": _int(bot.get("aid")), "abbr": str(bot.get("abbr") or ""),
                          "image": _int(bot.get("image"), 1001)})
    if target_uid <= 0 or target_uid == live_state.MOCK_UID:
        # no valid other-Chief target (validation normally blocks this)
        m["battleresult"] = 2
        m["_battle"] = {"engine": "original_v1.35.46", "win": False,
                        "error": "no_valid_target"}
        return {"win": False, "report_id": 0, "reason": "no_valid_target"}

    hlist, slist = _squad_pairs(m)
    if not hlist or not slist:
        m["battleresult"] = 2
        m["_battle"] = {"engine": "original_v1.35.46", "win": False,
                        "error": "empty_formation"}
        return {"win": False, "report_id": 0, "reason": "empty_formation"}
    atk_side, atk_alloc = BS.side_from_soldier_list_alloc(data, hlist, slist)
    if not atk_side:
        m["battleresult"] = 2
        m["_battle"] = {"engine": "original_v1.35.46", "win": False,
                        "error": "attacker_side_empty"}
        return {"win": False, "report_id": 0, "reason": "attacker_side_empty"}
    arating = max(1, BS.side_rating(atk_side))
    enemy_projected = True
    defender_profile = "projected"
    bot_state = None
    if bot is not None:
        bot_state = WC.bot_battle_state(bot)
        def_side, def_alloc = BS.side_from_soldier_list_alloc(
            bot_state, WC.bot_hero_pairs(bot), WC.bot_soldier_list(bot))
        if def_side:
            enemy_rating = max(1, BS.side_rating(def_side))
            enemy_projected = False
            defender_profile = "bot_profile"
        else:
            bot = None
    if bot is None or enemy_projected:
        tlv = max(1, min(80, _int(tinfo.get("lv"), 30) or 30))
        enemy_rating = max(100, int(arating * (0.45 + 0.03 * tlv)))
        def_side = BS.projected_army_side(enemy_rating, units=3, soldier_num=10,
                                          hero_cid=59002)
        def_alloc = BS.alloc_from_side(data, def_side)
    atk_meta = _build_atk_meta(st, hlist, slist, atk_alloc, arating)
    def_meta = (_build_def_meta_bot(bot, bot_state, def_alloc, enemy_rating)
                if defender_profile == "bot_profile"
                else _build_def_meta(st, tinfo, def_alloc, enemy_rating))
    mid_b = _int(m.get("id"))
    seed = 960000 + ((mid_b * 131 + CITY_BATTLE_TYPE * 7) % 100000)
    version = _int((data.get("misc") or {}).get("client_version"), 1) or 1
    flat = BS.make_battle(atk_side, def_side, seed=seed,
                          battle_type=CITY_BATTLE_TYPE, limit_time=120000,
                          battle_id=mid_b, version=version)
    BS.attach_expert_effect_map(flat, data)
    eres = BS.simulate(flat, with_units=True)
    win = bool(eres.get("is_victory"))
    active = BS.active_supremacy_skill_bps(data, now)
    skill_changes = BS.supremacy_report_skill_changes(
        active, battletype=CITY_BATTLE_TYPE, atk_won=win, player_side="atk")
    point = {"x": _int((m.get("endpoint") or {}).get("x")),
             "y": _int((m.get("endpoint") or {}).get("y"))}
    payload = BS.build_report_payload(
        battletype=CITY_BATTLE_TYPE, seed=seed, kid=int(live_state.WORLD_KID),
        atk_won=win, flat=flat, result=eres, atk_meta=atk_meta, def_meta=def_meta,
        point=point, skill_changes=skill_changes)
    try:
        battle_wire = BS.to_wire(flat)
    except Exception:  # noqa: BLE001
        battle_wire = None
    cas = apply_attacker_casualties(st, m, payload, now, mid_b)
    bot_cas = (WC.apply_bot_casualties(st, bot, payload, now)
               if defender_profile == "bot_profile" and bot is not None else None)
    report_id = mid_b
    w = data.setdefault("world", {})
    reports = w.get("battle_reports")
    if not isinstance(reports, dict):
        reports = {}
        w["battle_reports"] = reports
    rd = payload.get("result_data") or {}
    sci = {
        "atk": list(((rd.get("atk") or {}).get("skill_change_infos") or [])),
        "def": list(((rd.get("def") or {}).get("skill_change_infos") or [])),
    }
    detail_sci = {}
    for side_key in ("atk", "def"):
        merged = {}
        for fm in (((rd.get(side_key) or {}).get("formations") or [])[:1]):
            for form in fm.get("formation") or []:
                for det in form.get("detail") or []:
                    for e in det.get("skill_change_infos") or []:
                        tp = _int(e.get("type"))
                        if tp not in (1, 2, 3):
                            continue
                        for si in e.get("skill_infos") or []:
                            sid = _int(si.get("skill_id")); cnt = _int(si.get("count"))
                            if sid > 0 and cnt:
                                merged.setdefault(tp, {})
                                merged[tp][sid] = merged[tp].get(sid, 0) + cnt
        detail_sci[side_key] = BS.format_skill_change_infos(merged)
    engine_meta = {
        "engine": "original_v1.35.46", "seed": seed, "win": win,
        "time": _int(eres.get("battle_time")), "frames": _int(eres.get("frames")),
        "timeout": bool(eres.get("is_timeout")),
        "end_data": eres.get("end_data") or [],
        "atk_rating": arating, "enemy_rating": enemy_rating,
        "enemy_projected": bool(enemy_projected), "battletype": CITY_BATTLE_TYPE,
        "defender_profile": defender_profile, "bot_uid": _int(bot.get("uid")) if bot else 0,
        "bot_casualties": bot_cas, "target_kind": kind,
        "report_id": report_id,
        "skill_bp": {str(k): int(v) for k, v in active.items()},
        "skill_change_infos": sci,
        "detail_skill_change_infos": detail_sci,
    }
    entry = {
        "id": report_id, "battle_id": mid_b, "kind": kind,
        "battletype": CITY_BATTLE_TYPE, "seed": seed, "win": win, "ts": int(now),
        "report_payload": payload, "battle_wire": battle_wire,
        "target": dict(tinfo), "casualties": {
            "dead": cas["dead"], "wound": cas["wound"],
            "minor_wound": cas["minor_wound"],
            "wounded_pairs": cas["wounded_pairs"],
        },
        "meta": engine_meta,
    }
    reports[str(report_id)] = entry
    if len(reports) > REPORT_CAP:
        for k in sorted(reports, key=lambda kk: _int((reports.get(kk) or {}).get("ts")))[:len(reports) - REPORT_CAP]:
            reports.pop(k, None)
    mail_id, cover = _add_battle_mail_locked(srv, st, payload, target_uid, now)
    m["battleresult"] = 1 if win else 2
    m["_battle"] = engine_meta
    battle_info = {"report_id": report_id, "mail_id": mail_id, "win": win,
                   "skill_change_infos": sci, "casualties": entry["casualties"],
                   "defender_profile": defender_profile,
                   "enemy_projected": bool(enemy_projected)}
    m["_capital_battle" if capital else "_city_battle"] = battle_info
    if cas["wounded_pairs"]:
        march_events.append(("wounded", mid_b, cas["wounded_pairs"]))
    march_events.append(("battle_mail_city", mid_b,
                         {"mail_id": mail_id, "cover": cover}))
    if win:
        # preserve existing natural world-battle victory reward flow
        st.add_res(101, 5)
        st.add_res(102, 200)
        st.add_res(103, 200)
        st.note_resource_reason(101, "world_battle")
        st.note_resource_reason(102, "world_battle")
        st.note_resource_reason(103, "world_battle")
        march_events.append(("resource", mid_b, [
            {"id": 101, "count": 5}, {"id": 102, "count": 200},
            {"id": 103, "count": 200}]))
        try:
            import mobilization as _mob
            _mob.on_monster_kill(st, 2, now)
        except Exception:  # noqa: BLE001
            pass
        try:
            import frozen_soil as _fs
            _fs.on_monster_kill(st, 2, now)
        except Exception:  # noqa: BLE001
            pass
    try:
        st.audit("world_battle_capital" if capital else "world_battle_city", category="world",
                 before={"march_id": mid_b, "type": _int(m.get("type")),
                         "target_uid": target_uid, "wounded": 0},
                 after={"win": win, "battleresult": m["battleresult"],
                        "report_id": report_id, "mail_id": mail_id,
                        "defender_profile": defender_profile,
                        "enemy_projected": bool(enemy_projected),
                        "bot_uid": _int(bot.get("uid")) if bot else 0,
                        "bot_casualties": bot_cas,
                        "casualties": {"dead": cas["dead"], "wound": cas["wound"],
                                       "minor_wound": cas["minor_wound"]}},
                 detail={"seed": seed, "battletype": CITY_BATTLE_TYPE,
                         "engine": "original_v1.35.46",
                         "target_kind": kind,
                         "enemy_projected": bool(enemy_projected),
                         "defender_profile": defender_profile,
                         "defender_bot_uid": _int(bot.get("uid")) if bot else 0,
                         "bot_casualties": bot_cas,
                         "atk_rating": arating, "enemy_rating": enemy_rating,
                         "target_city": {k: tinfo.get(k) for k in
                                         ("uid", "aid", "abbr", "nickName", "lv", "kid")},
                         "target_point": point,
                         "skill_bp": {str(k): int(v) for k, v in active.items()},
                         "skill_change_infos": sci,
                         "detail_skill_change_infos": detail_sci,
                         "casualties": {"dead": cas["dead"], "wound": cas["wound"],
                                        "minor_wound": cas["minor_wound"]},
                         "time": _int(eres.get("battle_time")),
                         "frames": _int(eres.get("frames"))})
    except Exception:  # noqa: BLE001
        pass
    return {"win": win, "report_id": report_id, "payload": payload,
            "engine_meta": engine_meta, "casualties": cas, "mail_id": mail_id,
            "defender_profile": defender_profile, "enemy_projected": bool(enemy_projected),
            "bot_casualties": bot_cas}
