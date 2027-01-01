[English](#whiteout-survival-private-server-13546) | [Türkçe](#whiteout-survival-özel-sunucu-13546)

# Whiteout Survival Private Server (1.35.46)

A **private game server** that implements the TCP/sproto protocol spoken by the
Whiteout Survival **1.35.46** client, which a real mobile client can connect to.
Instead of mock responses it runs on client config tables + persistent state +
a SQLite record/audit layer.

> **Note:** This project is unofficial; it has no connection to Century Games.
> It is intended for education, research and personal testing. See the
> [Legal Notice](#legal-notice) section for details.

---

## Features

- **Real protocol:** 2-byte length prefix + sproto packing over TCP, XOR (type 1)
  and RC4 (type 2) encryption, `loginauth` session key, a 56-part login push
  package (including `notify_reward_info` + `notify_sevensign_info`; 58 with the
  Garden Guide/Sign pushes once Daybreak Island unlocks).
- **Persistent state:** Primary record is SQLite (`tools/mock_state.db`, WAL) +
  an atomic JSON mirror (`tools/mock_state.json`). Resource changes are written
  to `resource_ledger`, important operations to `audit_log`, and all requests to
  `request_log`. If the same `(tag, session)` request is sent again, the cached
  response is replayed (double-reward protection).
- **City / economy:** Furnace, buildings, production and offline accrual,
  kitchen, research tree, build/research queues, speed-ups, item usage.
- **Heroes:** Recruitment, level, stars, skills, gear (hero + chief), blacksmith /
  master crafting, Hero Training Camp.
- **Army / hospital:** T1–T12 soldier training, dismissal, infirmary (wounds,
  healing time/diamonds, Supremacy Champions' Eve healing buff integration),
  ready troop presets (prefab).
- **World map:** Resource gathering, wild beast/city/stronghold attacks,
  scouting, march lifecycle, Sunfire Castle and Capital War.
- **Capital War (Presidency):** Kingdom name/flag/proclamation, president
  reward, gift (bounty) limits, 5 president skills (buff, war ban, city
  teleport, city search, tribute) + appointment queue, office
  assign/dismiss/queue/apply/buff, election and watch pushes — based on client
  config (`capital_war_*`, `capital_flag`, `systemconfig.capital_war`).
- **Alliance:** Create/join, help, science, facilities, chests, trap, alliance
  technology, Alliance Duel, Alliance Showdown.
- **Events / battles:** Supremacy War (guess, feast, king gift, shop, Champions'
  Eve, battlefield endpoints), Arsenal War & Arsenal League (building, occupy,
  embassy, clinic, wall, workshop, spectator), The Labyrinth (relic adventure),
  Daybreak Island (homeland), Tundra/Frontier Trek (travel), Radar/Lighthouse,
  VIP, pets, experts, arena (regular explore + cross-server explore + rank
  reward mail settlement), Polar Expedition, Tundra Trade Route / Truck
  Escort, Alliance Mobilization, Brawl War / Wild Brawl, Mia's Fortune /
  Divination Room, Chief Gear & Chief Charm (lords equipment / gems),
  Fortress / Fort War (PivotFight alliance stronghold season), Triangle War /
  Strongest Kingdom (activity 2920001, alliance activity layer + solo NPC
  warzone map), Frostfire Mine / Frostfire War (MineWar 2417001, 23 req +
  solo map/collect/Smelter/skills/Kathy expert), SLG 3 League /
  3-Team Champion (activity 2980001, 24 req + 8-day bracket/qualifiers,
  3v3 relay engine, tasks, guess/like, store 2601), Arena SLG cross-server
  (`arena_type=4`, `cross_groupid=1`, client `IsOpenCrossArena` calendar,
  rank_type 3/4 lists, rank<=500 cross season mail), regular explore Arena
  cross-server (`arena_type=2`, daily/weekly rank_type 1/3 + 2/4 mail),
  Infinite Box (activity 2510001, 16 reward groups x 31 free/paid gift
  orders, estimated 28-day cycle), Red Packet / Lucky Pouch (8 real
  protocols, 25 config rows, sender bonus, pool split, daily limits,
  alliance/world channels), Lost Treasurebox / FiveDaysRecharge (type 2706,
  7 server-day groups, 5 daily packs, grand prize choice pool, daily free
  drop 800601, reissue mail) and Balloon / Dead Shot (activity 2965001,
  permanent 12-target board, 5 groups x 14-day sign cycle, Free/Normal/Boss
  stages, weighted chests, exchange milestones), Souvenir / Birthday Card
  (20 backpack cards, 3 one-time reward boxes, birthday wish records) and
  research-based troop_limit (research techs 3014/3037/3057/3080/3100/3123,
  buff 10506), Duck Market / Wander Theater (activity 2953001, 7/8
  floors, gacha/protection/stars, 21 milestones, daily tasks), Hunt
  Treasure / Icebound Amazing — Frosty Fortune (activity 2415001, 9-chest
  board, 57 lottery rows, 10 milestones, real winner feed), Frozen Soil
  Pass / Treasure Hunt Drill (activity 2416001, free/paid pass, 6 real
  tasks granting 620115, details 714, extra rewards every 500 pts) and
  FrozenExchange / Emporium of Enigma (activity 2702003, 21 versions,
  313 goods rows, 620116 spending, leftover conversion mail 10116) and
  Tundra Album / Puzzle (permanent collection, 16 themes, 144 scenes, 2211
  fragments, 68 packs incl. Master, 95 album tiers, 844 tasks, shop 230101,
  13 handlers + 10 notifies, alliance fragment exchange).
- **Natural new player (Furnace 1):** In a new/empty state the account starts
  only with `build_Initialize` starting buildings (301/308/309/332),
  `systemconfig.init_item` resources/items, 4 guide survivors (2 beds) and 1
  starting hero (50006); `--midgame-start` is used for the legacy Furnace-22
  fixture.
- **Furnace-20 start pack (section 54):** New natural accounts additionally
  receive a one-time resource pack (food 102 +87,220,000, wood 103
  +89,097,090, coal 104 +18,029,270, iron 105 +4,431,610; diamonds 0 and Hero
  EXP 500 stay at `init_item`) computed by `tools/gen_furnace20_pack.py` →
  `tools/furnace20_pack.json` from the real `build_levels.json` costs of
  Furnace 1→20 plus every prerequisite building level (71 upgrades: 301×19,
  302×1, 303×3, 304×5, 305×6, 308×1, 318×1, 321×7, 323×9, 325×19; final levels
  301:20 325:19 323:9 321:7 305:6 304:5 303:3 308:2). The pack only grants
  resources: all 71 upgrades still cost/time/preCond through the normal
  `req_upgrade_building` flow (test walks all 71 and ends at Furnace 20 with
  exactly the init_item amounts left). `new_player_seed.seed_new_player`
  applies it and records `data["furnace20_pack"]`; existing natural accounts
  without the pack get it once via `new_player_seed.ensure_start_pack`
  (`live_state.ensure_seed`, audit `furnace20_start_pack`; legacy fixtures are
  untouched). Honest note: the existing Storehouse capacity rule caps city
  production at 0 while stocks exceed the lv1 capacity (100k), so passive
  production pauses until the pack is spent; quest/event rewards are
  unaffected and build times stay real-time. `test_natural_furnace20_pack.py`
  **14** checks; all 45 `test_natural_*.py` and the updated
  `test_new_player_start.py` (51), `test_furniture.py` (41) pass.
- **Nox emulator attempt (section 55):** The installed NoxPlayer 7.0.6.2
  default VM (`127.0.0.1:62001`, Android 7.1.2, root, abilist
  `x86,armeabi-v7a,armeabi`) cannot install the arm64-v8a-only game APK
  (`adb install-multiple com.gof.global.apk config.arm64_v8a.apk` ->
  `INSTALL_FAILED_NO_MATCHING_ABIS`, res=-113). A 64-bit Nox instance
  (Multi-Drive -> Android 9 64bit / Android 7 64bit, ROM download) is
  required. `tools/nox_setup.py` was added and verified on the 32-bit VM:
  it writes `/system/etc/hosts` (login/gateway/CDN domains -> PC IP) and the
  idempotent `iptables -t nat OUTPUT --dport 30101 DNAT <pc>:30101` rule;
  hosts_ok=True, iptables_ok=True and a `toybox nc` connection to
  `gof-login-formal-ga.centurygame.com:30101` reached the live server. Nox's
  bundled adb (v36) regenerated `~/.android/adbkey`, so the physical phone
  now shows `unauthorized` under platform-tools adb (RSA prompt on phone).
- **Vision of Dawn / Daily Task Activity (section 56):**
  `tools/daily_activity.py` + `tools/daily_activity_config.json` (generated by
  `tools/gen_daily_activity_config.py`): activities 2414001 (early mission
  set) and 2414002 (Fire Crystal Age set), activity_type 2414, prefab
  duration [259200,0] = 3 days, name daily_activity_name_01; 10 daily tasks
  per activity from daily_activity_task + basic_task_config (2414001:
  1316000..1316009 = Defeat Beasts 5/15, Polar Terror rallies 3/10, Gather
  3M/10M, troop power 50k/100k/150k, paid pack 1; 2414002: 1316100..1316109
  replaces the three training tasks with Advanced Recruitment 10 + Epic
  Recruitment 10/30), rewards flat pairs with id 712 = Hope (resource_conf
  712; systemconfig.daily_target_activity.act_id_to_resouce; mail 10077),
  other pairs = side items; daily_activity_reward 5 chests per activity at
  10/30/50/80/110 Hope (BuildMeta defaults integration 110, activity_id
  2414002, box_open box_bg_010, box_close box_bg_009; 2414001 rewards
  100003x3+610002x2 ... 501012x3+610002x10; 2414002 100004x1+610002x5 ...
  501012x3+610002x20). F2P Hope = 34/day (102 over 3 days); chest 110 needs
  the paid task (+20, no payment provider -> stays 0 and is never
  auto-completed; chest 110 handler verified with a fixture integral 110).
  Protocols: 12921 req_daily_task_activity_get_task_reward {id,task_id},
  12922 req_daily_task_activity_get_integral_reward {id,integral} (client idx
  is not in the sproto request), notifies 12931 info {info{id,start_ts,end_ts,
  received_reward[{id,value}],quests[{id,progress}],finishs[{id,isgetaward}],
  integral}}, 12932 task_update {id,quest{id,progress}}, 12933 integral_update
  {id,integral}. Mechanics: task progress/claims reset at 00:00 UTC while
  Hope and opened chests persist for the 3-day event; higher target in a line
  also completes lower ones (progress = min(today_counter, num)); real hooks:
  daily.add_progress defeat_beast / defeat_polar_terror / gather_<rid>
  (numeric sum -> gather_total) / recruit_advanced / recruit_epic, and
  features_live._finish_barrack_training -> on_troops_trained(sid,count) *
  troop_power (36 rows from troops_config.json). Claims grant side items via
  experts._grant_pairs (ledger reasons daily_task_reward /
  daily_task_integral_reward; audit daily_task_claim /
  daily_task_integral_reward), Hope stays in state (never backpack/resources),
  the integral update is deferred after the claim response via
  MockServer.defer_push. Estimated schedule: 28-day cycle, active server days
  2..4 (start_ts = UTC midnight of day 2 of the cycle, end_ts = +3 days),
  variant 2414002 when the event start server day >= 113; day-1 accounts stay
  at the 56-push baseline (day 2-4 = 57 pushes). init_pushes is read-only;
  tick creates the event (audit daily_task_activity_start), pushes info on
  non-loaddata requests, resets daily fields on UTC rollover (info push +
  audit daily_task_day_reset), flushes queued task updates and archives the
  ended cycle (audit daily_task_activity_expire). Legacy non-natural accounts
  keep the previous features.py handlers.
  `test_natural_daily_activity.py` **57** checks; all 46 `test_natural_*.py`
  pass (push counts updated for active day windows in infinite_box,
  lords_equipment, refine_science, truck_escort, unlock_module) plus smoke
  2088/2088 legacy + natural. Live server restarted as PID 19464; the live
  natural account (server day 1) opens the event automatically at UTC
  midnight (day 2).
- **Curious Shop (section 57):** `tools/curious_shop.py` +
  `tools/curious_shop_config.json` (generated by
  `tools/gen_curious_shop_config.py`): the Duck Market / Wander Theater coin
  shop (activity 2702009, activity_type 2702), activity_prefab name
  duckmarket_ui_41, ending_reminder_item 620295 with [43200], prefab BuildMeta
  default duration [604800,0] = 7 days. `good_value_conf` has 8 versions for
  2702009 (groups 5001..5008, open_time/sever_time → effective days 1, 50, 70,
  113, 155, 225, 323, 449; all currency 620295, mail 10376, item_exchange
  [100001,1], jump_activity [40036,2953]). `good_value` has 127 goods rows
  (group sizes 13/13/14/17/17/17/18/18), all table 1 with currency 620295 and
  empty limit_buy; 8 rows limit_type 1 (daily) and 119 limit_type 0 (event
  total), item_num defaults to 1. Protocols: req_value_exchange_exchange 10801
  {id, idx, count}, req_value_exchange_free_exchange 10802 (no table 2 rows →
  3503), notify_value_exchange_init 10826 (same ve_info shape as Frozen
  Exchange). Buy: price*count of 620295 is deducted (notify_backpack_update
  del), reward item_id*item_num*count goes through experts._grant_pairs
  (ledger curious_shop_buy + add pushes), exchange_data[idx] increments;
  count <= 0 / unknown idx / wrong version → 3503, limit exceeded → 8701,
  insufficient coins → 51; audit curious_shop_buy. Daily limit_type 1 rows
  reset at 00:00 UTC; event limits persist; a version switch mid-window
  resets exchange_data, pushes full init and audits
  curious_shop_version_change. Estimated schedule paired with Duck Market
  2953001: 28-day cycle, active server days 9..15 (one extra day matching the
  7-day prefab duration), Furnace >= 6 + server day >= 8 + natural. At shop
  close leftover 620295 is removed and mailed as item 100001 x leftover (1:1)
  via mail template 10376 (life 1209600 = 14 days), notify_new_mail_syn,
  audits curious_shop_convert_mail + curious_shop_expire, state archived with
  history; works even without prior shop state (shop_expire_no_state).
  Legacy accounts and id 2702003 delegate to frozen_exchange. Tests:
  `test_natural_curious_shop.py` **47** checks; 47/47 `test_natural_*.py`
  pass; smoke 2088/2088 legacy + natural. Live server restarted with the new
  code as PID 18908 (backup backups\20270101_curious_shop\).
- **Target Integral / Development events (section 58):**
  `tools/target_integral.py` + `tools/target_integral_config.json` (generated by
  `tools/gen_target_integral_config.py`): activity_type 2400, 17 prefab
  activities 2400001..2400016 + 2400018 (2-day duration [172800,0]; localized
  names/descriptions decoded from the English client language table:
  Plan your City, Working Overtime, Power Up, Defeat nearby beasts, Brothers
  in Arms, Develop new tech, War Preparation, City Development, Grow your
  heroes, Stand of Arms, Armament Competition 2400011/2400012, Officer
  Project 2400013/2400014, alts 2400015/2400016/2400018). target_activity_conf
  37 warzone_day variants (1/50/113/176/225/281/323/701; raw 1-based conf_idx
  sent as act_conf_id, rewards group, rank_reward_limit, login_preview);
  target_integral_reward 218 rows (18 groups, center_lv Furnace tier
  0/14/19/22/26/30, sort, integral threshold, reward pairs; raw idx sent in
  reward_conf_idx); integral_activity_conf 65 referenced tasks; target_rank_reward
  144 rows (18 stages × 8 rank bands). Protocols: req_target_integral_get_reward
  10251 {id, stage} (errors 8001 already_get / 8002 stage_reward_not_exist /
  8003 conf_not_exist / 8004 not_enough; rewards via experts._grant_pairs
  reason target_integral_reward + add pushes + audit target_integral_claim),
  req_target_integral_rank 10252 {id, all} (single real account: rank 1 when
  integral > 0, rank_data {key uid, value [integral, ts]}), notify info 10281
  (login init, read-only), prepared 10282, preview 10283, change_integral
  10284. Scoring floor(cumulative qty * reward / num) per active task:
  building/tech/troop power 1/pt, speedup minutes 1/pt (construction/research/
  training/expert learning; general/gem excluded), defeat beasts 1, Polar
  Terror 3, train level 1..12 (promotion scores the level difference), item
  use (shards rare/epic/mythic 15/50/125, widgets, non-common sigils, fire
  crystals, chief gear/charm materials, essence stones, book; 50 alloy -> 28
  or 216), refined fire crystals 1500 for building/research, chief gear score
  x3, chief charm score x5, enemy casualties Lv1..12 (hook ready; no real PvP
  opponent so this stays 0, no NPC troops invented). Hooks: GameState.add_item
  negative delta -> on_item_used + on_speedup, features_live._pay_cost
  (purpose building) and research._pay (research) -> on_refined_fc,
  _finish_building_queue -> on_building_power, research._finish_due ->
  on_tech_power, _finish_barrack_training -> on_troops_trained (power delta +
  train levels), daily.add_progress -> beast/polar, lords_equipment score
  deltas -> gear/charm. Estimated schedule: 2-day slots anchored to the natural
  account opening UTC midnight, 17-activity rotation in config id order
  (34-day cycle), variants chosen by slot start day, reward tier locked from
  Furnace level at slot start, one-time preview within 24h for login_preview
  events with Furnace >= 7. At slot end the previous event is archived; when
  integral >= rank_reward_limit the rank 1 reward row is mailed with template
  10293 (30-day deadline estimated) and claimed via req_mail_receive. Natural
  req_building_queue_speed now validates/deducts speedup items (and charges 5
  diamonds per started remaining minute with use_diamond) instead of finishing
  free; legacy unchanged. Tests: test_natural_target_integral.py **110**
  checks; 48/48 test_natural_*.py pass; smoke 2088/2088 legacy + natural
  (8001..8004 added to allowed business errors); login push baseline for
  natural accounts is now 57 on day 1 (target info is always active; existing
  tests updated +1). Live server restarted as PID 20292
  (backup backups\20270101_target_integral\before_mock_state.*); live natural
  account read-only init at 00:31 UTC shows 2400001 Plan your City with
  act_conf_id 1 and reward_conf_idx [1,2,3,4] (state unchanged).
- **Thanksgiving Seven Days / CommonSevenDays sign-in (section 59):**
  `tools/thanksgiving_sign.py` + `tools/thanksgiving_sign_config.json`
  (generated by `tools/gen_thanksgiving_sign_config.py`): activity_type 2905,
  4 prefab activities 2905001..2905004 (BuildMeta duration [604800,0] = 7
  days; Harvest Messages, Holiday Greetings, Colorful Greetings x2, localized
  from the client language table); thanksgivingday_sign has 7 days per
  server_index 290500101..290500401 (activity_id*100+1) with free reward_1 and
  paid reward_2 flat pairs (292400101 belongs to GardenSign and stays in
  garden_activity); thanksgivingday_config provides payment_id 190099,
  item_1/item_2, stamp, condition (290500101 item_1 620132 / stamp 4646%,
  290500301 stamp 4586%). Protocols: req_thanksgiving_sign_get_reward 15601
  {id, day} -> {code, received_mark[{day, receive_type[{k,v}]}]} (claims all
  unclaimed eligible types for that day: free; paid too when has_pay),
  req_thanksgiving_sign_get_all_reward 15602 {id} -> {code, rewards[{id,
  count}], received_mark} (aggregates days 1..sign_days; 11825 when nothing),
  notify_thanksgiving_sign_info 15610 {info{id, start_ts, end_ts, serial_no,
  server_index, last_sign_ts, sign_days, free_award_record[],
  buy_award_record[], has_pay}}, notify_thanksgiving_sign_purchase 15611
  (payment provider absent -> not sent, has_pay stays false; paid branch
  verified with a fixture). Errors 11821 not_open, 11822 exceed_sign_day,
  11823 already_get, 11824 conf_not_exist, 11825 reward_count_not_enough,
  11826 empty_reward, 11827 repeat_purchase, 11828 buy_server_index_error.
  State data["thanksgiving_sign"]; sign_days 1..7 unlocks at 00:00 UTC, last_sign_ts
  = start + (sign_days-1)*86400; rewards via experts._grant_pairs reason
  thanksgiving_sign_reward with add pushes; audits thanksgiving_sign_start /
  day / claim / claim_all / expire; init_pushes read-only; tick creates/rolls/
  archives and pushes info on day rollover/new slot. Estimated schedule: 28-day
  cycle anchored to natural account opening UTC midnight, active cycle days
  2..8 (offset 1 day + 7 days) with variant cycle_index % 4 in order 2905001,
  2905002, 2905003, 2905004 (112-day supercycle). Day-1 baseline stays 57
  pushes; active windows add one sign info push. Tests:
  test_natural_thanksgiving_sign.py **50** checks; 49/49 test_natural_*.py
  pass (login push counts +1 updated in daily_activity, arena_slg,
  arena_slg_cross, arena_explore_cross, infinite_box, lords_equipment,
  polar_expedition, refine_science, truck_escort, unlock_module); smoke
  2088/2088 legacy + natural (11821..11828 added to allowed errors). Live
  server restarted as PID 11836 (backup
  backups\20270101_thanksgiving_sign\before_mock_state.*); live natural
  account on server day 2 read-only init returns 2905001 Harvest Messages,
  server_index 290500101, sign_days 1, start_ts 1798761600, end_ts 1799366400,
  has_pay false (plus target integral 2400001 and Vision of Dawn 2414001).
- **Festival Turntable (section 60):** `tools/festival_turntable.py` +
  `tools/festival_turntable_config.json` (generated by
  `tools/gen_festival_turntable_config.py`): activity_type 2951 with 8 themed
  variants 2951001..2951008 (FestivalTurntable, Anniversary, SportsMeet,
  WhiteBear, Halloween, WorldCup2026, Thanksgiving, MusicFestival; prefab
  duration [432000, 86400] = 5-day draw/task/gift stage + 1-day shop stage,
  activity_name festival_turntable_ui_01 "Kasia's Wish House"). Config:
  festival_turntable_config (Wish Voucher 620212 draw currency, Dream Mark
  620213 shop/lucky currency, lucky_roll_cost 100, roll_num [1,10,20,50], 13
  tasks 1319381..1319411, gift_group 400843..400847, daily gift_free 620212x1
  + 100013x10 + 100023x10 + 100032x20 + 100042x5), 72 group rows (warzone-day
  ranges -> reward/shop/progress groups), 84 reward rows (7 groups x 12 slots,
  rate sum 10000; lucky pool slots 1/4/7/10 via mark_effect_a/s, rate sum
  200), 21 progress rows (3 groups x 7 tiers 10/30/70/200/400/600/1000), 150
  shop rows (indices 133..282, 15 groups, 144 event + 6 UTC-daily limit_type 1,
  all priced in 620213, no limit_buy), 13 basic_task_config category-31 tasks
  (105 login days x3 -> 620212, 141 Arena Challenge x3 -> 620213, 160 Polar
  Terror hunt x3 -> 620212, 134 Intel Mission x4 -> 620212). Protocols: normal
  roll 20641 {id,count} -> {slot_list, reward[{id,reward[{id,count}]}]} (cost
  count Wish Vouchers, weighted slots, lucky_value/process_value += count),
  lucky roll 20642 {id} -> {slot, reward} (cost 100 lucky_value, lucky pool
  weighted by rate), process reward 20643 {id} -> {reward} (next tier when
  process_value >= times), task reward 20644 {id,task_id}, shop buy 20645
  {id,index,num} -> {code} (price*num Dream Marks, item_id*item_num*num),
  free gift 20646 {id} -> {last_free_gift_ts} (once per UTC day in stage 1),
  notify info 20647, notify task update 20648. Errors 16921..16940. State
  data["festival_turntable"]; stage2 disables roll/lucky/process/task/free
  gift (16921/16932) but keeps shop open; daily limit_type 1 rows reset at
  00:00 UTC (audit festival_turntable_day, shop_refresh_ts); rewards via
  experts._grant_pairs reasons festival_turntable_roll/lucky_roll/
  process_reward/task_reward/free_gift/shop_buy with del/add pushes; audits
  start/stage/day/login_day/task_progress/roll/lucky_roll/process_reward/
  task_reward/free_gift/shop_buy/expire; init_pushes read-only; tick pushes
  info on start/stage/day/login and flushes pending task updates; hooks from
  daily.add_progress arena_fight / intel_mission / defeat_polar_terror; legacy
  accounts and non-festival ids delegate to previous handlers. Schedule
  estimated: 28-day cycle anchored to account opening UTC midnight, offset 22,
  active 6 days (server days 23..28), variant cycle_index % 8 in order
  2951001..2951008 (224-day supercycle), group row locked at start from the
  server-day condition range. Tests: test_natural_festival_turntable.py 79
  checks; 50/50 test_natural_*.py pass; smoke 2088/2088 legacy + natural
  (16921..16940 allowed). Live server restarted as PID 18836 (backup
  backups\20270101_festival_turntable\before_mock_state.*); live state hash
  82c96fc1790c unchanged, natural account day 2 has no festival state/push;
  state-copy active day-23 simulation returns 2951001 info and start audit.
- **Pitch Pot / Pot of Fortune (section 61):** `tools/pitch_pot.py` +
  `tools/pitch_pot_config.json` (generated by `tools/gen_pitch_pot_config.py`):
  activity_type 2436 with two seasonal variants 2436001 PitchPot and 2436003
  PitchPot_MidAutumn2026 (`duration [604800, 600]` = 7-day event + 600 s
  settlement, name "Pot of Fortune"). Config: pitchpot_config score rules
  (normal mouth 100 / handle 150, golden pot 150 / 200, First Hit 300, Final
  Hit 200, Hit Streak 100, Precision Streak 200, Perfect Round 350, golden pot
  every 3 precision hits; ticket_item 960 Pot Tickets, ticket_num 2;
  reward_mail 10327/105017, daily_reward_mail 10339/105018), 2 levels
  (difficulty 1000/2000, 8 normal + 3 golden, perfect score 4650, 4 pot rows,
  16 difficulty rows), 4 score reward tiers per activity (0/1000/1500/2500:
  Skin Token 117, 200103/200104 speedups, 100114/100124), 26 tasks (13 per
  activity: daily login 105 and finish-round 262, seasonal total points 263
  3000/10000/30000/60000 and achievement counters 264 with condition 8 =
  ContinueHit 4 + ContinuePerfectHit 5; 2436003 adds 620281 Lantern of
  Blessings), achievement types 1..7. Protocols: start 20901 {id} (costs 1
  Pot Ticket, started=true; duplicate start resumes free), settle 20902
  {id, score, achieve[*pair_int_int], n_normal, n_advance} -> {code,
  main_data{level, started, ticket, max_score, history}} (validates
  started=40704, over grace=40703, score max 4650=40705, exact score formula
  + achievement caps=40706: score = 100*n_normal + 150*n_advance +
  50*PerfectHit + 300*FirstHit + 100*HitStreak + 200*PrecisionStreak +
  200*FinalHit + 350*PerfectRound, Hit+PerfectHit == n_normal+n_advance,
  c4+c5<=hits-1, c5<=PerfectHit-1, Perfect Round requires n_normal=8, golden
  requires n_normal>=3; advances level 1->2 then repeats, accumulates
  history/total_score, grants round reward tier via experts._grant_pairs
  reason pitch_pot_round_reward, pushes task updates), task reward 20903
  {id, task_id} (40710 unknown task, 40709 claimed, 40708 incomplete; reward
  via pitch_pot_task_reward; 960 rewards push notify_pitch_pot_ticket),
  notify info 20925 {id, info}, ticket 20926, task update 20927, task info
  20928. Errors 40701..40710. State data["pitch_pot"]; Pot Tickets resource
  960 mirrored by main_data.ticket (new event tops up to ticket_num 2,
  estimated; daily tasks +2/+1, start -1); daily tasks reset at 00:00 UTC
  (finishs cleared, notify_pitch_pot_task_info); seasonal claims persist;
  grace window end..end+600 allows settle only; expiry archives at
  settle_ts with audit pitch_pot_expire; init_pushes read-only info +
  task_info; legacy accounts and other ids delegate to features_war.
  Schedule estimated: 28-day cycle anchored to account opening UTC midnight,
  offset 21, active 7 days (server days 22..28, same final festival week as
  Festival Turntable 23..28), settle 600 s, variant cycle_index % 2 in order
  2436001, 2436003 (56-day supercycle). Tests:
  test_natural_pitch_pot.py 59 checks (including 50k simulated client rounds
  accepted by the validator); 51/51 test_natural_*.py pass; smoke 2088/2088
  legacy + natural (40701..40710 allowed). Live server restarted as PID
  15236 (backup backups\20270101_pitch_pot\before_mock_state.*); live
  state hash 82c96fc1790c unchanged, natural account day 2 has no pitch_pot
  state/push; state-copy active day-22 simulation returns 2436001 info +
  task_info and creates state with resource 960 +2 / activity_start audit.
- **Slot Matrix / Easter Egg Wonderland & Mysteries of Numbers (section 62):**
  `tools/slot_matrix.py` + `tools/slot_matrix_config.json` (generated by
  `tools/gen_slot_matrix_config.py`): activity_type 2966 with two 7-day
  seasonal variants, 2966002 Easter Egg Wonderland (draw item 620283 Easter
  Egg Gift Box, token 620284 Fantasy Coin, level-2 upgrade rate 120 bp/path)
  and 2966004 Mysteries of Numbers (MidAutumn: draw item 620281 Lantern of
  Blessings, token 620299 Plenilune Badge, level-2 rate 180 bp/path).
  Config: prefab duration [604800] = 7 days, ending reminder 43200 s;
  5x5 matrix keyed 1000*x+y with 25 distinct numbers from 1..50; 10 lines
  (row slots 1..5, column slots 7..11), 108 line pools / 900 weighted rows
  (rate sums 100000, label counts 3/5/2 per pool level), 36 jackpot rows
  (12 groups x 3 levels, each 3 reward pairs), 132 progress rows (11 tiers
  5..1000 per group; global row index 1..132 is idx), 16 daily tasks per
  activity (2x type 270 "Encounter N Centennial Matrixes" nums 1/2 and 6x
  type 269 "Complete N Paths" nums 10/25/40/65/80/120; rewards 500220,
  620284/620299, 500240), 18 item names (incl. 100003 "100 Gems" and
  100004 "1,000 Gems" template resolution). Protocols: draw 30722
  {id,times} -> {code,times,numbers[],lines[]} (times 1..5, cost
  times*draw_cost=1 draw item, uniform draws from remaining 1..50 without
  replacement, stops when all 25 cells are lit and refunds unused boxes;
  40841 not enough draw item, 40846 matrix full, 40845 invalid times /
  insufficient progress); gain_times_reward 30723 {id,idx} -> {code}
  (40845 not enough acc_times, 40843 already claimed, 3503 invalid idx);
  gain_jackpot 30724 {id} -> {code} (3 rewarded lines required else 40842;
  duplicate 40843; grants 3 pairs via experts._grant_pairs); reset 30725
  {id} -> {code,level_data} (requires jackpot rewarded else 40844; level
  1 -> 2 probability min(lines,10)*fixed_rate_1=200bp cap 2000bp, level
  2 -> 3 min(lines,10)*120/180bp cap 1200/1800bp, otherwise and always
  after level 3 -> level 1; round increments; reward_records count
  increments for the entered level); task_reward 30729
  {id,task_id_list[]} -> {code,result[]} (batch, only eligible unclaimed
  tasks; daily reset at 00:00 UTC with notify_slot_matrix_task 30331);
  watch_record_info 30726 + rsp_slot_matrix_watch_records 30727 (local
  real Millennial records only, newest-first first batch and ascending
  incremental batch; no fake players); notify_slot_matrix_info 30721,
  broadcast_records 30728, task_update 30730. Line/jackpot/progress/task
  rewards use experts._grant_pairs reasons slot_matrix_line_reward /
  slot_matrix_jackpot_reward / slot_matrix_times_reward /
  slot_matrix_task_reward with audit entries; expiry archives to history
  and converts leftover draw items 1:1 into 100095 10K Secured Resource
  Supply Chest via item_recycle (slot_matrix_recycle). First round of an
  event uses a deterministic RNG seeded from account anchor/cycle/
  activity/group so read-only login init_pushes match persisted state;
  later upgrades/rounds use module _RNG. Legacy non-natural accounts
  delegate the six requests to captured legacy/cleanup handlers. Schedule
  estimated: 28-day cycle anchored to opening UTC midnight, offset 7,
  active 7 days (cycle days 8..14), variants [2966002, 2966004] by
  cycle_index % 2 (56-day supercycle), reward group tier from start-day
  thresholds [1,30,60,90,150,225] -> groups 1..6 (Easter) / 13..18
  (MidAutumn). Tests: test_natural_slot_matrix.py 74 checks PASS; 52/52
  test_natural_*.py PASS (arena day36/64 init tests updated 59->60 pushes
  for the new window); smoke 2089/2089 legacy + natural (7410/7411/
  40841..40846 allowed). Live server PID 3600 (backup
  backups\20270101_slot_matrix\before_mock_state.*); live state hash
  82c96fc1790c unchanged, day 2 has no slot_matrix state/push; state-copy
  day-8 simulation read-only info matched the state created by tick with
  slot_matrix_activity_start audit. Limits: 620283/620281 have no free
  acquisition protocol in this event config and no payment provider is
  integrated (boxes come from packs/mail/other events; fixtures in tests);
  token expiry conversion is not in slot_matrix_conf; broadcasts record
  only the local player's Millennial triggers; task type 270 counts new
  level-2 (Centennial) rounds only, not Millennial.
- **Magic Potion / Slush Station / Spectral Ice Shack (section 63):**
  `tools/magic_potion.py` + `tools/magic_potion_config.json` (generated by
  `tools/gen_magic_potion_config.py`): activity_type 2439, activity 2439001.
  Client prefab: duration [259200, 86400] = 3 running days + 1 display day
  (Shaved Ice Stall), open_condiftion [1, 7] (Furnace >= 7), show_currency
  620517, main_icon_id 444, calendar_show_rule 1, priority 999, name
  "Slush Station"; related activities MagicPotionTask 35, MagicPotionExchange
  2702010, MagicPotionPassCheck 2904009. Config: 31 level rows (1..30 normal,
  31 special_level=1; client clamps 31+ to special), 6 groups x 31 level
  rewards (all groups share 1500, 1800, 2400, 3000, 4500, 5200, 5200,
  6300 x13, 9000 x10, 10000 Vivid Vouchers), 6 groups x 13 consumption
  rewards (thresholds 50..1000; group 1: 600022x30, 200104x4, 600047x3,
  510000x30, ..., 510000x50; group 449 adds 100081 Fire Crystal up to
  x400), group conditions 1, 70, 155, 225, 323, 449, 6 warzone calendar
  rows, 6 Jam Gloop colors (red/pink/yellow/green/blue/purple ids 1..6),
  3 survivor talk lines + 33 avatars, 4 category-49 daily tasks, 7 item
  names, 70 localized strings, errors 41051..41064 + 7401/7410/3503.
  Vivid Jam 620516 is the cost item; Vivid Voucher 620517 is the reward
  currency; both are kept after the event. Daily tasks: 1319644 type 160
  Polar Terror hunt x1 -> Jam x10; 1319645 type 120 Alliance Contribution
  x5 -> Jam x10; 1319646 type 158 Troop Power 30000 -> Jam x15; 1319647
  type 164 payment x1 -> Jam x25 (no payment provider hook). Completed but
  unclaimed daily task rewards are combined into one reward mail at the
  00:00 UTC daily reset (mail_conf 10367, subType 367, life 1209600) and at
  event end/expiry (mail_conf 10368, subType 368, life 1209600), per
  magic_potion_des_02 rule 3; mailed tasks are marked finished and rewards
  are collected through req_mail_receive (no double claim). Protocols:
  start 21031 {id, mul} -> {code, level}; submit 21032 {id, seq[]} ->
  {code, result, next_level, process_val}; task_reward 21033 {id, task_id}
  -> {code}; process_reward 21034 {id, process} -> {code}; give_up 21035
  {id} -> {code}; notify_magic_potion_init 21031 {id, level_id, level_mul,
  process_val, process_rewarded, task_info, level_group, cost_group,
  stage_start_list[3] = [start, running_end, display_end]};
  notify_magic_potion_task_update 21032 {id, quest{id, progress}}.
  Mechanics: normal levels need mul=1 and resume the same puzzle/round
  history; new normal orders generate N distinct colors from 1..6 as
  init_data and a different permutation as the hidden target (server-side
  estimated reconstruction; N = 3 for levels 1..7, 4 for 8..20, 5 for
  21..30, 6 for 31+). Submit requires a 1..N permutation (41053/41054),
  locked correct slots must keep their source (41055), a color previously
  marked wrong at a slot cannot be repeated (41054), cost =
  (N - locked_correct) * level_mul Vivid Jams (41064 if insufficient, no
  state change), process_val increases by cost, result.position_data maps
  each slot to [source_pos, 0/1], and round history is returned on resume
  in auto-map wire form keyed by consecutive round ids. All correct grants
  level_reward[min(level, 31)] * mul Vivid Vouchers via
  experts._grant_pairs reason magic_potion_level_reward, audits
  magic_potion_submit, advances 1..29 to an auto-started next_level, turns
  level 30 into special level 31 (mul=0, no puzzle, no next_level), and
  after a special clear increments level_id with mul=0/no next_level so a
  new start is required. Special multipliers [1, 2, 5] require current
  Vivid Jam >= [0, 60, 150] (41064), cannot change while started (41059),
  and give_up (41035, special only else 41063; not started -> 41052) resets
  the stage/puzzle without refunding spent Jams. Consumption rewards
  validate group tier (41057), unclaimed (41056) and process_val (41058).
  Hooks: daily.add_progress defeat_polar_terror -> type 160 and
  alliance_donate -> type 120; features_live._finish_barrack_training ->
  magic_potion.on_troops_trained -> type 158 using the real
  mobilization_config.troop_power delta; hooks queue
  notify_magic_potion_task_update pushes flushed on tick/request; type 164
  stays incomplete. UTC daily rollover (tick or any request) mails
  completed-unclaimed tasks, resets tasks and pushes new mail cover +
  notify_magic_potion_init; expiry after end+600 s archives to history with
  magic_potion_expire audit and mails any remaining completed-unclaimed
  tasks with mail 10368. init_pushes is read-only and emits
  notify_magic_potion_init only while active with Furnace >= 7; legacy
  non-natural accounts delegate all five requests to captured
  legacy/cleanup handlers. Schedule (estimated): 28-day cycle anchored to
  the natural account opening UTC midnight, offset 11, active 3 days
  (cycle days 12..14), display day 15, 600 s grace after running end for
  in-progress submit/give_up; group = largest threshold
  [1,70,155,225,323,449] <= event start server day. Tests:
  test_natural_magic_potion.py 72 checks PASS; 53/53 test_natural_*.py
  PASS; smoke 2089/2089 legacy + natural (41051..41064 + 7401 allowed);
  test_daily 38, test_daily_hooks 15, test_new_player_start 51, furniture
  41 PASS. Live server restarted 01.01.2027 14:45 local as PID 13484
  (backup backups\20270101_magic_potion\before_mock_state.*); live state
  hash 82c96fc1790c unchanged, day 2 / Furnace 10 has no magic_potion
  state/push; state-copy day-12 simulation produced 88 init pushes (1
  notify_magic_potion_init), read-only payload level1/mul0/process0/group1
  matched tick-created state with magic_potion_activity_start audit, and
  with fixture 1000 Jams a start/solve reached level2 with 1500 Vouchers,
  997 Jams and process_val 3. Limits: puzzle generation and bottle-size
  tiers are estimated (no layouts in client config); schedule/group
  thresholds estimated; special give_up UI call is inferred from protocol,
  errCode 41052/41063 and tips_21; type 164 payment, store 2702010, bp
  2904009 and gift packs 300335..300341 have no payment/provider
  integration; event-end mail body is descriptive English (daily reset
  body is the client string); grace window does not reset daily tasks at
  UTC midnight before expiry.
- **Three Tiles / Christmas Fantasia & Marvelous Fantasia (section 64):**
  `tools/three_tiles.py` + `tools/three_tiles_config.json` (generated by
  `tools/gen_three_tiles_config.py`): activity_type 2911, activities
  2911001 (Christmas Fantasia), 2911002 and 2911003 (Marvelous Fantasia),
  prefab duration [259200, 0] = 3 days, calendar_show_rule 2, priority
  993/996, main icons 310/123/374. Config per activity: recover resource
  214 Marvelous Bell (2911001, rank group 1, reward_mail 10166) or 215
  Marvelous Cocoa (2911002/2911003, rank group 2, reward_mail 10191); both
  recover_res_initial [res, 6], recover_attr_conf BuildMeta defaults max 10,
  cd 7200, recover 1 (resource_conf: begin with 6, +1 every 2 hours up to
  10); max_stage [998, 21/42/63]; rank_reward_mail 10167; task_groups
  [106..110]. 63 global levels = 3 activities x 21 stages (indices 1..21,
  22..42, 43..63; local 20 standard stages + final "The Grand Challenge"
  with name_type=1 and next_level self). 20 piles / 156 layer rows
  (pile 1: 2 layers x 9 = 18 tiles; pile 20: 14 layers = 196 tiles plus
  countable_cards [7,7] at systemconfig.three_tiles.countable_pos ->
  210 tiles). 23 card types (christmas_icon_icecube_*). cards_group counts
  are always multiples of 3; levels carry free_items (stage 6 refresh,
  7 remove, 8+ all), challenge_cost [214/215, 1], rewards (e.g. stage 1
  gives 620154/620155/620156 x1; stage 2 gives 101x10, 200102x10,
  100092x10; repeat stages 16..21 give 101x100, 200103x3, 100092x10),
  previous_level / next_level (20->16, 21->21, 41->37, 42->42, 62->58,
  63->63). 24 progress reward rows (3x8 thresholds 1/3/5/10/15/16/18/20;
  threshold 15 is special_reward 1 = 306505 + 500220x2), 16 rank reward
  rows (2 groups x 8 brackets 1/2/3/4-5/6-10/11-25/26-50/51-200; rank 1 =
  500220x20, 117x600, 101x5000, 200103x10, 200303x10), 21 gift rows
  (3 activities x 7 server-day/Furnace brackets -> gift groups
  300093..300113; condition_1 is an elapsed server-day pair and
  condition_2 a LockCondition array with type 1 Stove>=v, 25
  StoveLevelRange, 70 NotInTheScene). Tasks: group 106..110 ->
  1314006..1314010 (category 18): 1314006 type 172 challenge x1 ->
  100003x2+200302x5; 1314007/8/9 type 171 eliminate 90/180/360 tiles ->
  100003x3+200302x10 / 100003x5+200302x20 / 100004x1+117x20; 1314010
  type 173 use any item x5 -> 500240x1+117x30. 18 item/resource names,
  63 threetiles_* strings, errors 12001..12022 + 3503. Protocols:
  get_quest_reward 15781, get_progress_reward 15782, get_rank_info 15783,
  start_level 15784, over_level 15785, level_use_item 15786,
  level_click_gray 15787, get_level_info 15788; notify_three_tiles_info
  15810, quest_upadte 15811 (client spelling), level_settlement 15812,
  level_info 15813, task_info 15814. Note the global schema `rank_data`
  for get_rank_info is {key, value} (not the nested rank_data struct):
  list_data is the ranked array (index = rank, key = uid,
  value = [progress, ts]). Auto-maps: pass_level / received_progress_reward
  [{k,v:true}], task_info quests/finishs, use_free_items [{k,v}],
  reward_card [{k,v}], level_data [{layer,data:[{key,id}]}] (all layers
  including empty kept consecutive from 1), select_data/back_data plain
  struct arrays {key,id,layer,index}. Mechanics: click requires level in
  progress (12005), existing tile (12021), not covered by any higher-layer
  tile within dx,dy [-1,1] (12010), elimination zone < 7 (12017); invalid
  clicks reaching cheating_detection=5 return 12018. Tiles enter
  select_data grouped after the last same card id (index +1, back_data
  appended); three same ids auto-eliminate (back_data cleared, clear_total
  +3, cleared triples +1, task 171 +3, audit three_tiles_eliminate).
  Items: 620154 Remove shifts first up to 3 select tiles to back_pos keys
  (5,17),(7,17),(9,17) in the first layer lacking each key (appending a
  layer if needed; storage zone max 4 layers -> 12020, empty select ->
  12013); 620155 Withdraw returns the last back_data tile to its original
  layer/key (12014 if empty); 620156 Reconstruct reshuffles board card ids
  in place, keeps select_data/index, clears back_data and pushes
  notify_three_tiles_level_info (12015 if board empty). Free uses from the
  stage's free_items are consumed first, then one backpack item (12011 if
  unavailable); use_free_items increments on every use; task 173 +1.
  Start costs one recover resource (mirrored in resources and
  data['recover']; pushes resource del + recover update; 12022 if
  insufficient/start error), increments task 172 and generates a solvable
  board (server-side estimated shuffle: click order top layer to bottom
  with within-layer shuffle, card triples assigned to consecutive click
  slots). Clearing all tiles grants the stage reward via
  experts._grant_pairs, increments progress (cap 998), marks pass_level,
  and pushes notify_three_tiles_level_settlement result 1 with reward_card
  and next_challenge_level. Estimated Grand Challenge routing: first clear
  of 20/41/62 when final 21/42/63 is not yet passed goes to the final
  level; later clears use config next_level (16/37/58); final loops to
  itself. over_level settles result 2 (progress/challenge unchanged, entry
  cost not refunded). Progress rewards use thresholds (12004/12003/12002);
  task rewards use 3503 for invalid/incomplete/claimed. Rank info: single
  real account only (no fake players): progress >= 1 -> rank 1 and
  list_data [{key:uid, value:[progress, ts]}], self_rank 1; progress 0 ->
  empty list, self_rank -1. End of event (end_ts tick or new_cycle jump):
  in-progress stage settles result 3 and refunds the entry cost via
  ret_item; unclaimed milestone rewards plus completed-unclaimed task
  rewards are combined into one mail (reward_mail 10166/10191, life
  604800, subType 166/191) and the rank 1 reward is sent as a second mail
  (rank_reward_mail 10167, subType 167), both with the client unclaimed
  text threetiles_desc_09/14; history + three_tiles_expire audit;
  recover resources keep regenerating outside the event and a new cycle
  tops up to 6 when below 6. init_pushes is read-only
  notify_three_tiles_info {info, is_start_level}; notify_recover_resource_
  init also carries existing 214/215 entries. Schedule estimated: 28-day
  cycle anchored to opening UTC midnight, offset 17 -> cycle days 18..20,
  variant cycle_index % 3 -> 2911001, 2911002, 2911003 (84-day supercycle).
  Legacy non-natural accounts delegate all 8 requests to captured legacy/
  cleanup handlers. Tests: test_natural_three_tiles.py 81 checks PASS;
  54/54 test_natural_*.py PASS; smoke 2089/2089 legacy + natural
  (12001..12022 allowed); test_daily 38, test_daily_hooks 15,
  test_new_player_start 51, test_furniture 41 PASS. Live server restarted
  01.01.2027 15:22 local as PID 16324 (backup
  backups\20270101_three_tiles\before_mock_state.*); live state hash
  82c96fc1790c unchanged, day 2 / Furnace 10 has no three_tiles or
  214/215 recover state; state-copy day-18 simulation: read-only
  notify_three_tiles_info 2911001/serial1/challenge1/gifts
  [300095,300093,300094], tick created state + recover214 count 6
  (max10/7200s) mirrored to resources + initial/activity_start audits,
  start level1 2 layers/18 tiles (token 6->5) and an 18-click solution
  settled result1 progress1 next2 with 620154/155/156 x1 and token 5.
  Limits: schedule, board generation, Grand Challenge routing, reward_card
  triples interpretation and local-only rank are estimated; gift packs
  300093..300113 require payment and are only advertised via
  gift_group_arr; no payment provider; three_tiles_1 legacy layout file is
  unused/omitted; real Android device UI verification still pending.
- **Matching Pairs / Snap Spree + Sweet Dreams Shop (section 65):**
  `tools/matching_pairs.py` + `tools/matching_pairs_config.json` (generated
  by `tools/gen_matching_pairs_config.py`, 86,447 bytes, sha256
  `0486f0a411ce8f6c01c82cb6fe5d2d7b850fd9f0aca53adfce34b6af4a22ef2e`):
  activity 2957002 "Snap Spree" (activity_type 2957, matching_pairs_ui_40,
  desc "Send sparks flying with a color clash!", duration [604800, 600] =
  7 days + 600 s grace, main_icon_id 527, calendar_show_reward [500240,
  510000, 600025, 600024]) and 2702015 "Sweet Dreams Shop" (activity_type
  2702, duration [691200, 0] = 8 days, ending_reminder_item 620308 /
  [43200], calendar_show_reward [304647, 7152, 303575, 306594]).
  matching_pairs_config: clear_points 15, match_points 2, lucky_points 2,
  recycle_points 1, collection_target 50, auto_unlock 10, default_ticket 3,
  default_num 9, coin 620308, ticket [620307, 1], combo_reward 8 tiers
  5..850 Rose Badge, gift_free [620307x1, 100013x10, 100023x10, 100032x20,
  100042x5], gift_group 300387..300393, gear_type 1..9.
  matching_pairs_random: 117 rows = 111 normal + 6 Jackpot (rows 67/68/69
  and 83/84/85; rows 70..85 duplicate the 54..69 block); normal points
  9+P+2L, Jackpot 15+9+2L (42 all-lucky / 26 all-diff / 24 all-same);
  probability P=0..8 [1996, 3572, 11613, 16523, 22425, 19386, 12678, 8814,
  2993] (sum 100000), lucky 16 weights (sum 100000), super_lucky [5000,
  25000, 70000]. Card rewards icon 1/2/3 = 620308x3000/1500/600; 14
  extra_reward ticket tiers 5..720 (620307/620308/302987/600020/7152);
  matching_pairs_interation 6 server-day rows 1..69 / 70..154 / 155..224 /
  225..322 / 323..448 / 449+ -> drop_conf 801703..801708 (each weights sum
  10000); tasks 1319769..72 type 273 Lucky 5/20/40/70 -> 620308x250 and
  1319773..76 type 277 rounds 5/20/35/60 -> 500240x3 / 500220x3 / 500240x5
  / 500220x5; 7 paid packs 300387..300393 (payment ids 100099..109999);
  mails 10409/10410/10411 (1209600 s, subType 409/410/411) and 10116
  (2592000 s, subType 116). Protocols 21266..21272 / 21274..21279, notifies
  21266/21267/21268, cheats 14320/14324/14327..14329, ValueExchange
  10801/10802/10826; errors 41501..41506 + 3503/51/8701. show_detail wire
  auto-map is [{k: round, v: [types]}], card_flipped [{k: pos, v: icon}],
  task_info quests/finishs. Mechanics: start costs 620307x1, samples a row
  (estimated P -> L -> row), builds rounds from 69 canonical patterns
  (66 (P,L) + 3 Jackpot; normal type 1 = Lucky, types 2..9 permuted and
  rounds shuffled; estimated), increments ticket_consume/game_count/points,
  daily lucky/rounds counters, grants combo 620308 coin, appends record +
  audit; Jackpot sets card_flip (sequence [A,B,W,A,B,W,W], 7 flips finish,
  41504/41503/41505/41502, card claim completes record, icon chosen with
  super_lucky weights, estimated). box_claim opens floor(points/50) chests
  from drop_id (41501 if < 50); consume_claim grants all tiers in
  (claimed_consume, ticket_consume] (41506 if none); task_claim 3503
  guards; task_watch/rsp push/ack protocol; free_reward once per UTC day;
  guide_finish once (41505 repeat); record/summary/kingdom records (own
  real Jackpot rows only, no fake players); UTC day rollover resets daily
  counters and mails completed-unclaimed task rewards (10409); event
  expiry at real_end_ts = end_ts + 600 archives and mails pending card +
  chest rolls + unused vouchers -> 100095 (10410), unclaimed ticket tiers
  (10411), unclaimed completed tasks (10409), keeps 620308 for the shop;
  new_cycle archive on gap. Shop 2702015 chains to curious_shop/
  frozen_exchange for other ids and non-natural accounts; 7 versions
  201501..201507 (server days 1/50/70/155/225/323/449), 136 goods
  (16/16/18/21/21/22/22; 14 daily limit_type 1 + 122 event limit_type 0;
  21 limit_buy LockCondition 67/75), 10801 buy (8701 over limit, 51
  insufficient, 3503 closed/unknown/limit_buy-owned), daily limit reset,
  version change resets exchange_data + single notify_value_exchange_init,
  shop close converts leftover 620308 to 100112 via mail 10116 (also
  without shop state). Schedule estimated: 28-day cycle offset 18 ->
  event cycle days 19..25 + 600 s grace, shop 19..26. Legacy non-natural
  requests delegate to captured legacy handlers; natural cheats -> 3503.
  Tests: test_natural_matching_pairs.py 106 checks PASS; 55/55
  test_natural_*.py PASS (curious_shop ownership assertion updated for the
  matching_pairs -> frozen_exchange -> curious_shop chain, 47 checks);
  smoke 2089/2089 legacy + natural; test_daily 38, test_daily_hooks 15,
  test_new_player_start 51, test_furniture 41 PASS. Live server restarted
  01.01.2027 16:03 local as PID 13580 (backup
  backups\20270101_matching_pairs\before_mock_state.*); live state hash
  82c96fc1790c unchanged, day 2 / Furnace 10 has no matching_pairs or
  matching_pairs_shop state; state-copy day-19 simulation: read-only
  notify_matching_pairs_info 2957002 + notify_value_exchange_init 2702015,
  tick created event + shop state (tickets 620307x3, audit activity_start/
  initial_tickets/shop_start), free_reward + start row1 (P1/L0/10 points,
  ticket 4->3, combo 620308x5), shop 20150101 buy with fixture coins,
  REAL_END 10410 mail (100095x3) and SHOP_END 10116 mail (100112x405).
  Limits: schedule, row sampling, pattern generation and card-icon
  sequence are estimated; packs 300387..300393 need payment (advertised
  only); special_show/recycle_points not modelled; kingdom records are
  local real records only; limit_buy 67 HaveDressUp proxied by owned dress
  item id; real Android device UI verification still pending.
- **Harvest Festival: Thanksgiving Cooking + Feast Preparation (section 66):**
  `tools/feast_prep.py` + `tools/feast_prep_config.json` (generated by
  `tools/gen_feast_prep_config.py`, 77,616 bytes, sha256 `b37f97730156f117c1045f893a06a5dd41f5bbc2cef0ba1a0a1139c6b0a86a66`): cooking activity_type 2907
  (2907001 Harvest Festival Menu, 2907002 A Whiff of Childhood, 2907003 Feast
  Overture, 2907004 Aurora Prelude; prefab duration [604800, 0] = 7 days) and
  the paired Feast Preparation / Menu event activity_type 2906 (2906001
  Harvest Festival Menu, 2906002 Party Prelude, 2906003 Feast Overture,
  2906004 Aurora Prelude; duration [604800, 172800] = 7 days active + 2 days
  settlement). Cooking config: bag items 620132 Gourmet Bag / 620169
  Ingredient Bag / 620215 Feast Bag / 620259 Aurora Gourmet Pack
  (additional_change_item [bag, 100095, 1]); drop_conf 800719 / 800736 /
  800748 / 800755 (12 ingredients x1, weight 1000 each); 24 foods (6 per
  activity, from_item_id 2+1+1 ingredients, pointer_speed 30/35/37,
  valid_area_params); 48 ingredients (12 per activity, give_person /
  give_alliance points x10, change_num 20 -> 100095 x1); request_time 50
  daily request budget, exchange_limit 1; mails 10030 (2907001 change/quit),
  10156/10158/10154/10155 + countdown_remaining 21600 (2907002), 10274/10273
  (2907003/2907004). Menu config: daily_chest_point 2500 ->
  daily_chest_reward 500220x2, 500240x3, 200104x1 sent with mail 10205;
  person_reward_mail 10201, alliance_reward_mail 10202, change_mail 10203,
  hint_mail 10204 at 6h before end; personrank_num 200 / alliancerank_num 50;
  preview_reward 100003x1 (empty for 2906002); 24 dishes (menu_order rows
  1001001..1004006, need [dish item, 1], 40/40 points, limit 9999; names
  Roast Turkey, Apple Pie, Roasted Lamb Chops, Sweet Bean Hammer, ...);
  menu_food change [100095, 4]; 96 urgent rows = 16 groups x 6 days (groups
  1..4 / 5..8 / 9..12 / 13..16, 2 dishes at 25% per day) + urgent_random
  101..104 with absolute group weights 2500; 62 rank rows (person 9/8/8/9
  bands, alliance 7 each; e.g. 2906001 rank 1 = 502114x1 + 101x80000 +
  200203/200403/200303x30, alliance rank 1 = 101x5000 + 200203/200403/200303
  x10). Errors: menu 11841..11847, cooking 11901..11922 + 3503/51.
  Protocols: 16 cooking requests 15651..15666 + 5 notifies 15670..15674,
  6 menu requests 15621..15626 + notifies 15635/15636, cheats 14016/14017.
  Auto-maps: food_adept [{k,v}], exchange_info [{exchange_id, info}],
  apply_info [{apply_id, info}], exchange_lst / apply_food_lst grouped by
  owner, rank_infos [{type, list_data [{key, value}], self_rank,
  self_rank_data}]. Mechanics: bags open through req_use_item (drop roll,
  del/add pushes, audit); tiro type 1/2 consumes from_item_id and grants one
  dish, Perfect unlocks food_adept (Quick Cook), adept cooks nums at once;
  ingredient trade (submit holds sub_id x sub_num, cancel refunds, exchange
  takes another owner's trade paying add_id x add_num, get_exchange claims
  it; exchange_lst + empty watch/rsp) and requests (apply_food daily budget,
  cancel refunds budget, give_food pays food and grants give_person /
  give_alliance Feast Points on the paired menu when the bound alliance
  matches, get_apply_food claims, apply_food_lst); submit_dishes during Doing
  only with urgent percent for the cycle's dishes_group_id and doing day,
  personal points always + alliance points only while still in the alliance
  bound at start; daily chest mail 10205; preview reward in Forecast only;
  self_rank / rank single real account + single real alliance (rank 1 when
  points > 0); ending-soon hint mails; settlement at end_ts refunds active
  trade, converts bags (x1), ingredients (floor(count/20)) and dishes (x4)
  into 100095 via 10030/10156/10274 and 10203, mails rank 1 rewards 10201 /
  10202, then archives at final_end (new_cycle when jumping into a later
  window). Schedule estimated: 28-day cycle offset 19 -> cycle days 20..26
  active (day 20 forecast, days 21..26 doing) + days 27..28 settlement;
  variant = cycle_index % 4. Tests: test_natural_feast_prep.py 108 checks
  PASS; smoke 2089/2089 legacy + natural (11841..11847 + 11901..11922 allowed); test_daily 38, test_daily_hooks 15, test_new_player_start 51, test_furniture 41 PASS. Live server restarted 01.01.2027 16:34 local as PID 2568 (backup backups\20270101_feast_prep\before_mock_state.*); live state hash 82c96fc1790c unchanged, day 2 has no feast_prep state/push; state-copy checks: day-20 read-only init (cooking 2907001 + menu 2906001 stage 1), day-20 tick state, day-21 stage change, bag open/tiro/submit and END settlement mails 10030/10203/10201. Limits:
  schedule, forecast length, urgent group draw (deterministic per uid/cycle)
  are estimated; cooking timing runs client-side (type accepted); daily chest
  delivered by the config-named mail 10205; single real account/alliance rank
  tables; other owners' trades/requests exist only with real second accounts
  (tests use fixture entries); gift_item and quit mails unused, alliance
  leave refunds directly to backpack; real Android device UI verification
  still pending.
- **Find Goods / FindingGame (section 67):** `tools/find_goods.py` +
  `tools/find_goods_config.json` (generated by `tools/gen_find_goods_config.py`,
  208,394 bytes, sha256
  `a4b0c11b9e634279bc9233bfef16047ca546989c008977e59939ff8b39a0b7d8`): activity
  2967001 "Dreamscape Memory" (activity_type 2967, duration [259200, 600] =
  3 days + 600 s grace) with slave activities 2968001 (team, 2968) and 2904008
  (level pass, 2904). Config: 50 chapters (101..110 .. 501..510; cost_energy
  10..50, return_energy, quick_cost [814, x, 620287, y], file_rewards,
  file_experience), 20 find_stage rows = 5 warzone_day bands (1/83/225/323/701)
  x 4 stage_id with 10-chapter groups, 485 solo find_level rows (+ two_levels;
  challenge time 39/42 s, free_prompt, old_item_number, new_item_number
  [difficulty, count], show_rewards), 35 find_grade rows (stra_progress
  0..76300; 101/200103/500231/500240/7133/302660), 52 find_map + 2706
  find_map_item rows (53 empty rows inherit BuildMeta item_resource_id 30), 7
  daily tasks (1319990 login -> 814x50+620287x50; 1319991 payment, 0; 1319992..
  96 finds 10/20/30/40/50), 17 rule + 6 imag rule + 9 quick_chat + 3 preview
  (83/225/323), find_two_config + 5 find_two_reward, 70 errors err_find_goods_*
  40721..40790 and 54 protocol tags (31 requests 20931..20962, 23 notifies
  20970..20993). read-only init: notify_find_goods_act_info x3 (2967001/2968001/
  2904008) + notify_find_goods_common (chapter 101/map 101 level 1 not started,
  energy 20, 7 tasks login=1). Tick (28-day cycle, offset 24 -> cycle days
  25..27 + 600 s grace; warzone_day = server day) creates state with 20 energy
  as resource 814, resets daily tasks at UTC midnight, unlocks fast mode after
  5 passed chapters (estimated), expires at real_end_ts (unclaimed completed
  tasks mailed with task_mail_id 10335, archive + new cycle). Solo handlers:
  start_chapter (energy cost, 40723/40721/40732/40771), scene_start (targets
  from chapter pool + map_items difficulty pools, 32-hex xxx_key), time_begin
  (stop_ts = now + level_challenge_time), scene_mark (client HMAC token
  base64(hmac_sha1(xxx_key, "<item_id>&<time>")), 40776 cheat, 40729 + 2 wrong
  clicks -> 4 s punish 40728, task 238 progress), scene_tip (free_prompt),
  over_option (0 abandon refunds return_energy; 1 revive after timeout),
  settle (level show_rewards + chapter file_rewards via experts._grant_pairs,
  file_experience, _advance_chapter to next chapter or chapter_pass_all),
  progress_grade_reward (claims all reachable grades at once),
  progress_infinite_receive (ex_point 2800), task_reward (multi-id),
  quick_pass (fast mode + quick_cost, 40785/40786), exchange (energy 814 ->
  5x 620287 Dreambell, limit 200 in fast_mode.exchange_count, 40787/40788/
  40771), quick_chat (sender push), rank_info (single real account: empty,
  self_rank -1), daily_score_reward 40773, update_find_goods_server_time
  {time}; team endpoints return explicit errors / empty records (no fake
  players or rooms); grace serves scene requests only; legacy accounts
  delegate to the captured features_more find_goods family. The wire proto for
  start_chapter/scene_start carries only id, so the server falls back to the
  state current chapter/level (verified over TCP). Tests:
  test_natural_find_goods.py 90 checks PASS; 57/57 natural tests PASS; smoke
  2089/2089 legacy + natural (40721..40790 allowed); test_daily 38,
  test_daily_hooks 15, test_new_player_start 51, test_furniture 41 PASS. Live
  server restarted 01.01.2027 17:08 local as PID 13600 (backup
  backups\20270101_find_goods\before_mock_state.*); live state hash
  82c96fc1790c unchanged, day 2 has no find_goods state. Limits: 28-day cycle/
  offset/stage band selection, target generation and fast-mode unlock rule are
  estimated; quick_chat is a self echo; 2-player mode is not playable with one
  real account; payment task 1319991 never completes; real Android device UI
  verification still pending.
- **Gourmet Rally / Thanksgiving BP (section 68):** `tools/thanksgiving_bp.py` +
  `tools/thanksgiving_bp_config.json` (generated by
  `tools/gen_thanksgiving_bp_config.py`, 16,697 bytes, sha256
  `6d382645184ca6c54c79a1cf989c6404dd432e4d0b33f02451919f87b150a50b`): activity
  2909001 "Gourmet Rally" (activity_type 2909; prefab BuildMeta duration
  [604800, 0] = 7 days, icon activity_icon_2909001, calendar reward
  [306510, 500220, 101]). English rule text thanksgiving_alliancebp_desc_01:
  "Submit dishes in [Feast Preparations] to earn this event's Points, raise
  your level, and unlock rewards. [Fine Dining] and [Gastronomic Delights] can
  be purchased to unlock their respective reward tracks... Unclaimed rewards
  will be mailed to you after the event." Config: 63 thanksgiving_bp_reward
  rows = 3 reward groups x 21 levels (thresholds 0, 3000..30000, 36000..90000;
  rewards01 Ordinary Meal free, rewards02 Fine Dining, rewards03 Gastronomic
  Delights; BuildMeta last-row defaults fill sparse rows), thanksgiving_bp_gear
  290900101 (type 2, payment 190499) + 290900102 (type 3, payment 190999),
  thanksgiving_bp_gear_client 3 tracks (icons thanksgiving_icon_012..014,
  discounts 3214%/3214%/4000%), thanksgiving_bp_group_condition (reward_group
  1 server day 1 / city_lv 0; 2: day 70 + city_lv 30; 3: day 225 + city_lv 30),
  mail_conf 10148 (mail_quit, subType 148) / 10149 (mail_bp, subType 149),
  errors 11871..11878 and protocols 15681..15683 + 15690..15692. Runtime
  (CommonSpecialPassCheckCtrl/Read/Helper + SubView/Item/RankSubView
  evidence): read-only init notify_thanksgiving_bp_info during the 7-day
  window (estimated: 28-day cycle offset 19 -> cycle days 20..26, aligned with
  feast_prep); tick creates state (serial, integral, reward_group from server
  day + Furnace level, contributions), rolls day_key, expires at end_ts;
  points come 1:1 from feast_prep req_thanksgiving_menu_submit_dishes gain_p
  via feast_prep.SUBMIT_HOOKS (notify_thanksgiving_bp_integral_update +
  audit thanksgiving_bp_integral); req_thanksgiving_bp_get_reward (11871 /
  11877 / 11874 / 11873; free track always, paid tracks only when privilege is
  set; receive_type [{k,v}]; ledger thanksgiving_bp_reward),
  req_thanksgiving_bp_get_all_reward (rewards + received_mark; claims every
  reachable open-track stage once), req_thanksgiving_bp_alliance_member_rank
  (11878 without alliance; only real member contributions {uid, data
  {integral, time}}); expiry mails unclaimed earned open-track rewards with
  mail 10149 (Gourmet Rally Reward Reissuance texts) + notify_new_mail_syn +
  history + audit thanksgiving_bp_expire; legacy non-natural accounts
  delegate to the captured thanksgiving family. Tests:
  test_natural_thanksgiving_bp.py 53 checks PASS; 58/58 natural tests PASS
  (feast_prep 108 still PASS); smoke 2089/2089 legacy + natural (11871..11878
  allowed); test_daily 38, test_daily_hooks 15, test_new_player_start 51,
  test_furniture 41 PASS. Live server restarted 01.01.2027 17:33 local as PID
  17100 (backup backups\20270101_gourmet_rally\before_mock_state.*); live
  state hash 82c96fc1790c unchanged, day 2 has no thanksgiving_bp state; a
  state-copy cycle-day-21 simulation verified read-only init, tick state,
  submit 3 dishes -> +30 points + integral push, stage 1 claim (100092x2),
  stage 2 -> 11877, rank without alliance -> 11878, expiry mail 10149. Limits:
  28-day cycle/offset/window alignment estimated; paid tracks (Fine Dining
  190499, Gastronomic Delights 190999) cannot be purchased (no payment
  provider) so privilege_mark only reports track 1 and
  notify_thanksgiving_bp_purchase is never emitted (paid path verified with a
  privilege fixture); mail_quit 10148 unused naturally; BuildMeta defaults
  fill sparse reward rows; 3/30 item names use formatted keys; real Android
  device UI verification still pending.
- **Sign-in & Earn It / Epic-7 Pass (section 69):** `tools/fourteen_sign.py` +
  `tools/fourteen_sign_config.json` (generated by
  `tools/gen_fourteen_sign_config.py`, 6,219 bytes, sha256
  `c680c74acc9838b9118e721606f5cb2ef596725df1aae922f9df66e28887fbf7`):
  FourteenSign (ActivityType/ActivityId 3; activity_prefab array entry 3, name
  14day_sign_in_ui_01 = "Sign-in & Earn It", icon activity_icon_3;
  systemconfig.fourteen_sign day_count 7, mail_id 10024,
  fourteen_sign_receive_all 3). three server_index variants from
  fourteenday_config: 5004001 default, 5004002 Stove 30 + OpenServerDay 70,
  5004003 Stove 30 + BattleFieldDay 701 (condition pairs decoded via
  LockConditionDefine: 1 Stove, 10 OpenServerDay, 11 BattleFieldDay; payment
  190099, stamps 5226%/7111%/7616%); fourteenday_sign_in 21 rows = 3 x 7 days
  (reward_1 free track, reward_2 Epic-7 Pass paid track; BuildMeta last-row
  defaults fill sparse rows, e.g. day 6 free 200302x1, day 4 pass
  500200x5+500210x5); mail_conf 10024 (subType 24, 14 days, "[Sign-in & Earn
  It] Event Reward" + mail_text_012); errcode 7501..7507 err_14day_*;
  protocols 9701/9702 + notify 9731/9732. Runtime: 28-day cycle anchored to
  the account creation UTC midnight, offset 16 -> cycle days 17..28 (12 days,
  estimated; keeps the day 1/2/4/5/7/8/15/16 init-push fixtures);
  read-only init notify_fourteen_sign_info; tick creates state with
  server_index from Furnace level + server day and signs day 1 automatically;
  each new UTC day signs once (sign_days max 7, missed days not backfilled,
  fourteen_sign_daily audit + info push); end_ts expiry mails unclaimed earned
  rewards (free and, if purchased, paid) with mail 10024 + notify_new_mail_syn
  + history + audit fourteen_sign_expire, next cycle opens a new serial.
  req_fourteen_sign_get_reward {day}: 7501 not open, 7504 conf_not_exist,
  7502 exceed_sign_day (day > sign_days), 7503 already_get, 7506 empty_reward;
  grants free reward_1 and reward_2 when has_pay (Epic-7 Pass), ledger
  fourteen_sign_reward, audit. req_fourteen_sign_get_all_reward claims all
  claimable days when at least fourteen_sign_receive_all (3) are open (else
  7505 reward_count_not_enough; 7506 when zero), returns merged rewards
  *item(). Epic-7 Pass purchase is the internal apply_purchase() callback
  (payment_id 190099): has_pay=true, notify_fourteen_purchase {} push, audit;
  no payment provider exists so natural play never triggers it (paid track
  verified with a direct fixture). Tests:
  test_natural_fourteen_sign.py 57 checks PASS; 59/59 natural tests PASS; smoke
  2089/2089 legacy + natural (7501..7507 allowed); test_daily 38,
  test_daily_hooks 15, test_new_player_start 51, test_furniture 41,
  test_garden_activity 34, test_event_calendar 14, test_alliance_core 79,
  test_capital_war 108 PASS. Live server restarted 01.01.2027 17:52 local as
  PID 15748 (backup backups\20270101_sign_in_earn_it\before_mock_state.*);
  live state hash 82c96fc1790c unchanged, day 2 (cycle day 2, outside window)
  has no fourteen_sign state; a state-copy cycle-day-17 simulation verified
  read-only init, tick state (sign_days 1, server_index 5004001), day 18
  sign-in, get_all 7505, day 1/2 claims, purchase fixture push, day 1 paid
  claim and expiry mail 10024. Limits: schedule/daily sign-in window is
  estimated; Epic-7 Pass cannot be purchased (no payment provider), so
  has_pay stays false naturally and notify_fourteen_purchase is only emitted
  by the purchase fixture; 7505/7506 split estimated from the
  fourteen_sign_receive_all UI threshold; 2/21 item names use formatted keys;
  real Android device UI verification still pending.
- **Home & Beyond / Home & Beyond Epic Pass (section 70):** `tools/twentyone_sign.py` +
  `tools/twentyone_sign_config.json` (generated by
  `tools/gen_twentyone_sign_config.py`, 6,610 bytes, sha256
  `8a8df52ea6693ce50403e83aa6dcd78bd347ff75cb9099a3db54aeab5a1aeb73`):
  TwentyoneSign (ActivityType/Id 14; activity_prefab entry 14, name
  twentyone_signin_ui_01 = "Home & Beyond", slogan "Log in daily and fight
  alongside your heroes!", icon activity_icon_14, banner activity_banner_14,
  func_des 330; systemconfig.twentyone_sign server_open_day 8, day_count 21,
  day_duration 30, twentyone_sign_unlock 6, mail_id 10139,
  fourteen_sign_receive_all 3; systemconfig.activity.function_open_conditon
  [1, 6] = Stove 6). single server_index 4002721 from twentyone_config
  (payment_id 190499, stamp ["1","4500%"], no paid_rewards); twentyone_signin
  21 rows (400272101..400272121, key server_index*100+day; reward_1 free,
  reward_2 Epic Pass; BuildMeta defaults type_1/type_2 1, server_index
  4002721, reward_1 [500029,10], reward_2 [500027,10,101,100]); days 1/4/7
  free reward_1 are HEAVY hero cards 50028 Jasser / 50027 Seo-yoon / 50029
  Lumak Bokan (IDSection 50000..51999 -> IDType.Hero; duplicate converts at
  hero_config recruit_return = [shard, 10] -> 500028/500027/500029); pass
  track gives shards + 101 Gems + 306501 Action Emote: Tears + 500201/500211
  manuals + 500220 hero shard; mail_conf 10139 (life 2592000 = 30 days,
  subType 139, "[Home & Beyond] Event Rewards" / mail_03 text); errors
  11501..11507 err_21day_*; protocols req_sign_21day_get_reward 15301,
  req_sign_21day_get_all_reward 15302, notify_sign_21day_info 15311,
  notify_sign_21day_purchase 15312, cheat req_cheat_unlock_sign_21day 14005.
  Runtime: one-shot window (estimated) anchored to the server-open day
  (account created UTC midnight = day 1 00:00): start_ts = anchor + 7 days
  (server day 8 00:00 UTC), end_ts = start_ts + 30 days (client GetEndTs
  formula), Furnace >= 6 unlock (twentyone_sign_unlock). read-only init
  notify_sign_21day_info (with start_ts); tick creates state and signs day 1
  automatically, each new UTC day signs once (sign_days max 21, missed days
  not backfilled, notify push + twentyone_sign_daily audit); end_ts expiry
  mails unclaimed earned rewards (free + paid when has_pay) with mail 10139 +
  notify_new_mail_syn + history + twentyone_sign_expire audit, no reopen.
  req_sign_21day_get_reward {day}: 11501 not open, 11504 conf_not_exist,
  11502 exceed_sign_day, 11503 already_get, 11506 empty_reward; grants free
  reward_1 and reward_2 when has_pay; hero cards unlock the hero
  (notify_hero_update, level 1 star 0 6 skills) or convert to recruit_return
  shards; ledger twentyone_sign_reward, audit. req_sign_21day_get_all_reward
  claims all claimable days when at least 3 are open (else 11505
  reward_count_not_enough / 11506 when zero), returns merged rewards. Epic
  Pass purchase is the internal apply_purchase() callback (payment_id
  190499): has_pay=true, notify_sign_21day_purchase {} push, audit; no
  payment provider exists so natural play never triggers it (verified with a
  direct fixture). hero_recruit.grant_hero_card shared helper +
  features.h_mail_receive hero-card handling (mail 10139 hero cards unlock
  the hero or convert to shards). Natural req_cheat_unlock_sign_21day is
  rejected 3503; legacy non-natural accounts delegate to the previous
  handlers. Tests: test_natural_twentyone_sign.py 60 checks PASS; 60/60
  natural tests PASS; smoke 2089/2089 legacy + natural (11501..11507
  allowed); test_daily 38, test_daily_hooks 15, test_new_player_start 51,
  test_furniture 41, test_garden_activity 34, test_event_calendar 14,
  test_alliance_core 79, test_capital_war 108, test_heroes 30,
  test_hero_skills 36 PASS. Live server restarted 01.01.2027 18:23 local as
  PID 3632 (backup backups\20270101_home_beyond\before_mock_state.*); live
  state hash 82c96fc1790c unchanged, server day 2 (window 2027-01-07 00:00
  UTC -> 2027-02-06 00:00 UTC) has no twentyone_sign state; a state-copy
  server-day-8 simulation verified read-only init, tick state (sign_days 1,
  server_index 4002721, start_ts 1799280000), day 9 sign-in, get_all 11505,
  day 1 free hero 50028 notify_hero_update, day 2 free 500028x10, day 3
  11502, day-12 get_all days 3-5 (500028x10 + hero 50027 + 500027x10),
  purchase fixture push, day 1 paid-only claim and expiry mail 10139. Limits:
  schedule (server-open day 8 + 30 days, Furnace 6 unlock) is estimated; Epic
  Pass cannot be purchased (no payment provider), so has_pay stays false
  naturally and notify_sign_21day_purchase is only emitted by the purchase
  fixture; 11505/11506 split estimated from the receive_all (3) threshold;
  duplicate hero cards convert via client recruit_return; err_21day_sign_11507
  has no client lang text; real Android device UI verification still pending.
- **Thanksgiving Feast / Alliance Feast (section 71):** `tools/thanksgiving_feast.py` +
  `tools/thanksgiving_feast_config.json` (generated by
  `tools/gen_thanksgiving_feast_config.py`, 62,308 bytes, sha256
  `057ef32b9f82a86685aa1aee2accb7ff75fb3126de2cbd3f542fb685decbe094`):
  activity_type 2908, four variants 2908001..2908004 (Harvest Festival /
  Children's Day / Anniversary / Music Festival, activity_prefab rows 2908001..4,
  duration [86400,86400], slogan thanksgiving_heast_ui_71); thanksgiving_feast_config
  sustain_time 3600 (1 hour); thanksgiving_feast board_march_limit 6.
  thanksgiving_feast_build 12 venues (4 activities x 3 tiers): tier 1 Banquet
  Pavilion (alliance_build_id 9/12/20/23, alliance rank 4-10, map_obj 42),
  tier 2 Celebration Square (10/13/21/24, rank 2-3, map_obj 43), tier 3
  Feastmaster's Hall (11/14/22/25, rank 1, map_obj 44); alliance_building_conf
  limit_group 5 unlock_condition [72 ActivityRankRange, activity, rank_lo,
  rank_hi], free. thanksgiving_feast_gift 16 groups of 4 gifts with
  OpenServerDayRange/BattleFieldDayRange bands (BuildMeta default 2908004
  [24,449,99999]); thanksgiving_feast_gift_board 72 Extra Course packs
  (payment_id 110499..119999, purchase_num 5, board [board_id, count]);
  thanksgiving_feast_board 36 boards (ids 1..27 + 30..38: Rustic/Classic/
  Elegant/Lavish Table, board_quality 1..4, drop_conf_id 800937..800940,
  luck_reward); thanksgiving_feast_system_board 37 rounds (send_time 1..3600 s
  after feast start, per build pairs [board_id, count]); drop_conf 800937..800940
  weighted rates (sum 10000); mail_conf + mail_content_2000000/4000000: type 20
  subType 111/112/144/145 (+130/131/132/137 Children) start/reservation/
  change/auto-start mails (20111/20112/20144/20145...), type 40 subType 32 seat
  reward (40032, "<board> Dining Gift!"), subType 33 Extra Course reward (40033);
  errors 11931..11938 err_thanksgiving_feast_*; 7 reqs 15701..15707 + 6 notifies
  15711..15716 (notify_thanksgiving_feast_init/alliance/add_table,
  notify_thanksgiving_table_tink, gift_buy, unread_record) +
  req_world_search_table 5635 + req_world_march 5701 (type 1001 to_a_banquet).
  Runtime: estimated 28-day cycle offset 25 (stage_ts: cycle day 26 00:00
  preview, day 27 00:00 open, day 28 00:00 display/doing, day 28 06:00 end;
  variant = cycle_index % 4 paired with Harvest Festival menu 2906001..2906004);
  read-only init notify_thanksgiving_feast_init; tick creates state; eligibility
  from the settled feast_prep menu (alliance_integral > 0, same alliance ->
  single-alliance rank 1 -> venue tier 3); venue building placed through the
  existing req_alliance_building_add (limit_group 5 precheck in
  alliance_buildings.py: stage, R4+ permission, tier, single venue) and removed
  with req_alliance_building_remove only before open/reserve (auto-removed at
  activity end); req_thanksgiving_feast_open starts the feast immediately;
  req_thanksgiving_feast_reserve schedules/changes time <= stage_ts[3]-1;
  unreserved eligible venues auto-start at 23:59:00 (stage_ts[3]-60); feasts last
  3600 s; system rounds serve tables from system_board for the venue build
  (uid 0, over_time = feast end) with world mapobj updates and
  notify_thanksgiving_table_tink; req_world_march type 1001 dispatches a dining
  march (no troops, 5 s travel + 3 s, limit 6, one per table) and on arrival
  marks the table satiated, rolls the board drop and mails the reward with
  40032 (system table) or 40033 (Extra Course table, host pname), stores the
  player record and unread_record, audit; apply_gift_purchase internal payment
  callback adds Extra Course tables (24 h) and pushes gift_buy + add_table
  (no payment provider exists so natural play never triggers it; verified with
  a fixture); req_world_search_table / list / tables / table_satiated_info /
  player_records / self_rank implemented from real state; world map
  map_alliance_feast (types 42/43/44) + map_dinner_table (type 45) streamed by
  make_world_map_objs. Tests: test_natural_thanksgiving_feast.py 87 checks PASS;
  61/61 natural tests PASS; smoke 2089/2089 legacy + natural (11931..11938
  allowed); test_alliance_buildings 45, test_alliance_core 79, test_daily 38,
  test_daily_hooks 15, test_new_player_start 51, test_furniture 41,
  test_event_calendar 14, test_main_module_import 5, test_live_stage2/3/4 OK,
  test_heroes 30, test_hero_skills 36, test_science_march 8 PASS. Live server
  restarted 01.01.2027 19:05 local as PID 6560 (backup
  backups\20270101_thanksgiving_feast\before_mock_state.*); live state hash
  98efa456b84a... unchanged (server day 2, furnace 11, no alliance, no
  thanksgiving_feast state), next window 2027-01-25 00:00 UTC preview ->
  2027-01-26 00:00 open -> 2027-01-27 00:00 display -> 2027-01-27 06:00 end;
  a state-copy preview simulation verified read-only init, tick state, can_join
  false (no alliance), open/reserve 3503, self_rank -1, empty list/tables and no
  map objects. Limits: schedule/stage durations, table ring positions and
  system table pack-up time (feast end) are estimated; single real alliance ->
  feast list only shows the own alliance at rank 1 (top-10 qualification from
  the settled menu, tiers 1-2 exist in config); Extra Course packs cannot be
  bought (no payment provider), so gift_buy/add_table/Extra Course paths are
  verified with apply_gift_purchase fixtures; table expiry relies on over_time
  and map refresh (no map_dinner_table delete keys in the client proto);
  luck_reward is a client display check only; mail rendering on a real Android
  device is still pending.
- **Furniture:** `req_create_furniture` / `req_upgrade_furniture` with real
  costs driven by `furnitureinfo` + `build<bid>` caps (215 furniture items,
  2195 levels).
- **Natural alliance:** `systemconfig.alliance` rules (join at Furnace 7, free
  creation at Furnace 10, 400 diamonds before that), application/settings/
  name-abbr fees, real member state without NPCs.
- **Heroes:** Client `hero_level.need_center_lv` Furnace caps, Hero EXP (107)
  consumption, `req_recruit_hero` with real shard costs, 5 free + first epic
  free hero search.
- **Early-game loop:** Exploration + hang-up, survivor assignment/work
  validation, raw resource production, barracks training, research, daily
  quests, config-based online rewards, world march/gather with troop reservation
  after Furnace 7, and item-cost teleports.
- **Natural safety:** On natural accounts `req_cheat_*` / `*_cheat_*` and generic
  `features_more` mock-event endpoints return 3503; pets (Furnace 18 + day 25),
  hero training (Furnace 13), Daybreak Island (Furnace 19) and Supremacy rewards
  are lock/condition gated.
- **7-day sign-in:** `req_getaward_byday` / `req_seven_sign_one_click_award` with
  client `sevendays_sign_in` rewards (101×500, 50012×1, ...) and a
  `notify_sevensign_info` push.
- **Daybreak Island & Garden:** Island unlocks at Furnace 19; `garden_guide` 3
  stages × 24 hours and the 7-day Home Sign (7031/7025/7016 warehouse parts, 118
  resources with ledger), single/multi/one-click collection, expiry and
  duplicate-claim checks.
- **Natural event seasons:** Supremacy War, Arsenal League/War and Alliance
  Duel/Showdown cycles are anchored to local midnight of the natural account's
  opening day (weekly / Arsenal League 21 days); legacy `--midgame-start` keeps
  the fixed-day anchors.
- **Natural guide/tutorial:** A new account starts empty with
  `notify_guide_init`; `req_guide_set_step` advances by +1 based on the real max
  steps of 137 guides, with idempotent repeats, audit and restart persistence;
  `req_guide_come_survivor` (3 options, real 308/102 bed requirement,
  healthy/sick survivor push) and `req_guide_dead_survivor` (Plot_StoryLine
  step 8) run on the real client `guide.survivor` config.
- **Natural Furnace 1 Android E2E fixes (section 53):** (1) Plot_StoryLine
  step 8: the client tree `Guide_Plot_StoryLine_8` waits for
  `GUIDE_SURVIVOR_DEAD` via `ReqGuideDeadSurvivor("309;101;66;106")` →
  `SurvivorSubsystem.GetSidOnFid(bid, fid, nameId, modelId)` → survivor sid 3
  in the natural seed (img 106/name 66 at 309;101), not
  `dead_survivor_index=4` (img 107/name 67); `gen_guide_config.py` now emits
  `survivor.dead_target` parsed from the real btree and `guide.py` validates
  that target (the old handler rejected sid 3 with 3503 and the tutorial
  froze after `guide_anim_03`). (2) `req_shop_info_array` now omits stores
  whose client `StoreRead.GetStoreConf(storeId)` has no active
  `store_base_conf` LockCondition row (`gen_store_open_config.py` →
  `store_open_config.json`, 63 rows / 27 store types, condition types 1
  Stove, 2 VIP, 5 BuildingUnlock, 10 OpenServerDay, 11 BattleFieldDay, 39
  Timestamp, 49 OpenServerWeekRange): on Furnace 1 the client's 30 requested
  ids return 22 open stores and skip 601 Mysterious, 801 Vendor, 1101, 1501,
  2001, 2401, 2601, 3401; sending 801 left `StoreInfo._fresgCostCfs` nil and
  crashed `StoreHelper.GetRefreshGoodsPrice` / `GetRedPointVendor` every
  red-point tick. `req_shop_info`/`req_shop_refresh`/`req_shop_buy` now
  return 3503 for locked stores (module-gated 1101/2401/2601/3401 keep their
  gates). Verified live on the real Android client: after the fix
  `req_guide_dead_survivor` returned code 0 (sid 3), guide 100101 reached
  step 9, survivors [1,2,4], Furnace 1→2, buildings 302/305 built, no
  StoreHelper/HandleGuideError exceptions in logcat. Tests:
  `test_natural_guide.py` **43**, `test_natural_store_open.py` **15**.
- **Early Snowstorm guide:** Client `snowstorm_comming` two waves
  (SnowStormFirst guide step 1 → 3600s countdown; Furnace 6 → 86400s),
  `snowstrom_task` missions (Furnace 5/8 + wood/coal stock),
  `notify_snow_guide_info` / `notify_update_snowquest` / `notify_snow_end`,
  `req_get_snow_guide_reward` real rewards, fail and auto-success flow;
  SQLite/JSON persistence + audit. Once the event has started,
  `notify_snow_guide_info` is added to the login init package (56 → 57).
- **Module unlocks:** Client `unlock_module_config` 45 module rows;
  `req_unlock_module` conditions (Furnace, building, guide step, server open day)
  are verified against server state, `unlocked_modules` is persisted,
  `module_unlock` is audited, and `notify_unlock_module_info` is added to the
  login package only when there is a recorded unlock. The `BattleFieldDay`
  condition is the 1-based server open day (UTC midnight anchor); modules such
  as Expert/ExpertTravel (day 114 + F25), FirecrystalScience (F35 + day 225) and
  RefineScience (F35 + day 701) unlock on this calendar.
- **Arena unlock:** On natural accounts, the Arena unlocks when the Arena
  building (326), buildable at Furnace 8, is completed (`Guide_Arena_Build_1` /
  `build_levels 326`). While the building is missing, all regular `req_arena_*`
  requests return 3503 and do not touch arena state. On the legacy fixture the
  Arena is open.
- **Arena explore cross-server & rank rewards:** Before SLG day 64, the
  natural regular Arena follows `ArenaCtrl.IsOpenCrossArena()`
  (`cross_server_open_time=30`, next-Monday 00:00 UTC with opening-weekend
  extension): `arena_type=1/cross_groupid=0` local explore, then
  `arena_type=2/cross_groupid=1` cross-server explore; `notify_arena_init`,
  `notify_arena_info_update` and `req_arena_rank_range` return the matching
  mode. Rank lists follow the client helper: local daily `rank_type 1` +
  season `rank_type 2`; cross daily `rank_type 3` + season `rank_type 4`.
  Natural UTC daily settlement mails the previous day's daily row
  (`Arena Daily Reward`, 101/109 resources + items, +3d deadline,
  `day_rank_remain=3` backfill cap); Monday 00:00 UTC settlement mails the
  season row (`Arena Season Reward`, +1w deadline, `week_rank_remain=1` cap);
  cross season mail is limited to rank <= 500 (`cross_server_mail_rank`,
  estimated), higher ranks are archived without mail. Score/robots/players/
  opponents reset weekly, reports/defence kept, `season_history`/
  `daily_history` + `arena_daily_settle`/`arena_season_settle`/
  `arena_mode_switch` audits; no rewards accrue while Arena building 326 is
  missing (first unlock baselines now); legacy fixture unchanged.
  `test_natural_arena_explore_cross.py` **45**.
- **Arena SLG (expedition arena):** Client
  `arena_slg_system_config[1].open_limit = [11, 64]` → `BattleFieldDay`
  (UTC-based server open day) >= 64. On natural accounts, before the gate,
  `notify_arena_slg_init` arrives closed (`arena_type=1`, zero base), 12
  `req_arena_slg_*` return 3503 and no state/audit is created; on day 64 the
  client cross-server rule `ArenaCtrl.IsOpenCrossArena()` (next Monday 00:00
  UTC with the opening-weekend extension) is always satisfied by
  `systemconfig.arena.cross_server_open_time=30`, so the account opens as
  **cross-server SLG `arena_type=4` / `cross_groupid=1`** (a single real
  kingdom group; local 3/0 remains only as a config fallback). The natural
  `notify_arena_init` carries the same `arena_type`/`cross_groupid` so
  `ArenaCtrl.UpdateArenaTypeInfo` switches the client to the SLG UI; mode
  changes push `notify_arena_info_update` + `notify_arena_slg_init` once and
  are archived in `mode_history`/audit (`arena_slg_mode_switch`). 141 real
  robot configs (5 fight tiers), 3 front + 2 back matchmaking, formation
  validation (recruited hero + idle soldiers + `troop_limit=500`), zero-sum
  ELO (K=20), `arena_explore_award` rewards, 5 free + 100..800 diamonds
  challenges, 3 free + 5..50 diamonds refresh (2s interval), daily reward
  (5 challenges → `[109,100]+[560000,1]`), rank/report/battle_report,
  ledger/audit/restart persistence. Rank lists follow the client helper:
  cross daily `rank_type 3` (9 rows) + season `rank_type 4` (16 rows); local
  daily `rank_type 1` (9 rows) + season `rank_type 4`. Weekly season
  settlement: Monday 00:00 UTC rollover computes the previous rank, mails the
  matching `arena_explore_ranking_award` rank_type 4 award (16 rank bands;
  real resources 101/109 + items 302505/560011/500220/500200; natural mail
  receive routes resource ids to resources + ledger), resets score/robot
  scores/players/opponents/reports/daily counters, stores `season_history`
  and audits `arena_slg_season_settle`; `notify_new_mail_syn` is pushed on
  tick. In cross mode only ranks <= `cross_server_mail_rank` (500, estimated
  server cutoff) receive the reward mail; higher ranks are archived without
  mail. Single-server limit: no rival kingdoms/players are invented; regular
  explore cross-server (`arena_type=2`) is handled by the regular Arena module
  above (section 41).
- **Infinite Box (activity 2510001, type 2510):** `tools/infinite_box.py` +
  `tools/infinite_box_config.json` (generated by
  `tools/gen_infinite_box_config.py`): client `activity_prefab[2510001]`
  duration 48h, 18 `infinite_box_main` rows (6 server-day groups × 3 Furnace
  bands 0-21/22-29/30+) mapping to 16 reward groups (pairs), 496
  `infinite_box_gift` rows (16 groups × 31 orders, `FPFFP...` pattern: 21
  free + 10 paid at orders 2/5/8/11/14/17/20/23/26/29, real item rewards,
  group 1/2 paid choice 500220 vs 500240), 160 `infinite_box_recharge`
  recharge_idx→payment_id rows, errors 9901..9906. `get_reward` claims the
  current free order (9902 for paid, 9901 missing config, no duplicate),
  grants via resource ledger + backpack, advances `cur_order`, audits and
  pushes `notify_infinite_box_info` + resource/backpack updates;
  `change_group` validates the pair (9905) and only before first claim
  (9906). Estimated 28-day cycle anchored to server open UTC midnight with a
  48h window on server days 3-4; login pushes read-only
  `notify_infinite_box_info` in the window (fresh day-1 stays 56 pushes);
  tick archives/reset on the next cycle and pushes
  `notify_infinite_box_prepared`. Paid orders need the real-money payment
  flow (no client protocol/provider here, so naturally unavailable; internal
  `apply_paid_order` hook validated by tests, no fake purchase);
  `test_natural_infinite_box.py` **35**.
- **Red Packet / Lucky Pouch (8 real client protocols):**
  `tools/red_packet.py` + `tools/red_packet_config.json` (generated by
  `tools/gen_red_packet_config.py`): `red_packet_config` (28-char text limit,
  1s refresh cooldown, 7-day data retention `save_time`, daily receive limits
  `gift_limit` Normal 10 / Vvip 200 / Furnace 5 / Birthday 10 / VipMonthly 10,
  `collect_limit [1,10]` = Furnace 10 for world-channel claims), 25
  `red_packet_reward` rows (types 1 Normal, 2 Vvip, 3 Furnace x20, 4 Birthday
  x2, 5 VipMonthly; e.g. row 1 item 620209 pool 20000/10 slots
  [500,5000] 24h world allowed; row 3 620262 5000/10 [50,1250] world
  forbidden; row 22 620285 20000/20 [200,2000]; row 24 620303
  20000/10 [500,5000]), 25 `use_type=39` items mapping `result_condition[1]`
  to config ids 1..25, 15 chat rows, 12 desc rows and errors 16871..16888 +
  51/52. Handlers: `check_content` (16871 length / 16872 control chars),
  `send` (alliance 16873, conf 16875, item 51, world forbidden 16883;
  consumes 1 item, persists packet with `index` + optional `world_index`
  alias, grants sender a direct bonus in `single_reward_limit` that is not
  counted toward the daily limit, ledger `red_packet_sender_reward`, audit,
  backpack/resource/user_info pushes), `refresh` (per-channel cooldown
  16877, type filter, aid check, user_info push), `get_brief`,
  `get_detail` (`info: [{uid, info:[amount, ts]}]`), `exist`, and `get`
  (own 16887, expired 16880, finished 16881, duplicate 16879, daily limit
  16876, world Furnace<10 3503, wrong aid 16882; pool split inside
  `single_reward_limit` with last share taking the remainder so the sum
  equals `reward`, ledger `red_packet_get`, audit, resource/user_info
  pushes and `notify_red_packet_get_finish`). `tick` resets daily counters
  at UTC midnight, marks expiration and archives packets after 7 days
  (`red_packet_archive` audit). `req_use_item` guard rejects red packet
  items with 52 instead of opening them as generic chests; legacy fixtures
  delegate to `features_more`; login pushes stay at 56.
  `test_natural_red_packet.py` **47**. Honest limits: a sender cannot claim
  their own packet (16887; inbound claims are exercised by a test fixture
  from another uid, no live fake NPC packets), `guarant`/`original` raw
  bonus-pouch 50% formula is not decoded/wired, world share is deterministic
  when `limit_send_world=0`, and the profanity table is not in client config
  (length + control characters only).
- **Lost Treasurebox / FiveDaysRecharge (activity type 2706):**
  `tools/lost_treasurebox.py` + `tools/lost_treasurebox_config.json`
  (generated by `tools/gen_lost_treasurebox_config.py`): activity_prefab
  2706001 (6 days, 518400s) and 2706002 (7 days, 604800s), 7 groups 8..14
  with server-day conditions (group 8 fallback; group 9 days 1-69, 10
  70-154, 11 155-224, 12 225-322, 13 323-448, 14 449+; group fixed at event
  start), 14x5 `daily_gift_unlock` ids (groups 8..14, e.g. group 9
  4011841..4011881), 35 real gift packs all `payment_id=110499` (4.99 USD,
  499 cents, `com.gof.whiteoutsurvival.gem05`) with real `gift_reward`, 7
  `grand_prix` choice pools (`reward`, `reissue_reward` = first pair,
  `order_1==order_2`), systemconfig `mail_id=10079`/`day_gift=800601`,
  drop 800601 (10 weighted entries, weights sum 10000, last 100002x5), errors
  10501 already_get / 10502 conf_not_exist / 10503 gift_first. Handlers:
  `req_lost_treasure_get_daily_reward` (once per UTC day while open, weighted
  drop via `experts._grant_pairs`, ledger `lost_treasurebox_daily_reward`,
  audit, backpack+info pushes, duplicate 10501), `req_lost_treasure_set_grand_idx`
  (item in group reward pool else 10502, blocked after claim 10501, audit +
  info push), `req_lost_treasure_get_grand_reward` (invalid 10502, all five
  purchased required else 10503, already 10501; grants only the selected
  `[item,count]` pair with ledger `lost_treasurebox_grand_reward`, sets
  receive/select and audits). Internal `apply_purchase(st, gift_id, ...)`
  validates activity/group/tab unlock day/payment id/duplicates and grants a
  pack's `gift_reward` (ledger `lost_treasurebox_purchase`, audit,
  `purchase_pushes` for `notify_lost_treasure_purchase` + resource/backpack/
  info); it is NOT a client request (no purchase protocol exists, no fake
  purchase). `tick` archives after `end_ts` and, when all 5 packs were bought
  but the grand reward was unclaimed, creates one `reissue_reward` mail
  template 10079 with `notify_new_mail_syn` (no duplicate; none for partial
  purchases). `init_pushes` adds read-only `notify_lost_treasure_info` during
  the estimated 28-day cycle window (cycle_start+7 days, server day 8;
  fresh day-1 stays 56 pushes). `test_natural_lost_treasurebox.py` **44**.
  Honest limits: schedule (28-day cycle, +7-day offset) and reissue semantics
  are estimated; group 8 / 6-day prefab 2706001 is a fallback not reached by
  the day-range groups; premium packs need real money/payment provider, so
  natural solo play can claim the daily free drop and choose a grand item but
  grand claim returns 10503 until packs are marked via the internal hook.
- **Balloon / Dead Shot (activity 2965001, type 2965):**
  `tools/balloon.py` + `tools/balloon_config.json` (generated by
  `tools/gen_balloon_config.py`): permanent `activity_prefab` (duration
  863913600), 5 `balloon_conf` groups (14-day `sign_time`, `num=4`,
  `chest_level=4`, `num_super=9999`, `chest_level_super=4`,
  `times_if_infinite`), 6 `balloon_point` rows (1 Key, 2 Up, 3..6 Add +1),
  3 `balloon_stage_type` costs (Free 0, Normal 1, Boss 5 x 700050),
  5 groups x 12-day `balloon_daily_sign` (real rewards, e.g. day 1 700050x1,
  day 6 115x300, day 7 700050+500220, day 12 700050x2+500240+510001),
  20 `balloon_reward` rows -> drop ids 1001001..1005004, 250 weighted
  `balloon_drop` entries (rates sum 10000 per drop, super weights
  6%/13.5%/29%/62.5% for chest levels 1..4), 20 `balloon_extra_reward`
  exchange thresholds 5..1000 (default reward 600047x2 at 240/300),
  `systemconfig.balloon` constants (`coin_id2num` 1x700050 = 10 coins) and
  errors 40501..40507. Eligibility: Furnace >= 7 (official Dead Shot Help
  Center) + server day >= 8 (estimated; fresh Furnace-1 / day-1 accounts
  stay at the 56-push baseline, eligible accounts get +1
  `notify_balloon_data`). 7 client requests + watch/rsp: `start_level`
  (in-level 40506, free 40502, cost 40501, board of 12 targets = 2 Keys +
  6 Upgrades + 4 Point Boosts 3..6 shuffled, basePoint Free/Normal 1 and
  Boss 5), `hit` (not-in-level 40507, bad index 40504, duplicate 40505;
  point counters identical to client `BalloonData`: 2nd Key finishes,
  2nd Upgrade raises chest level up to 4, Boost adds +1 chest; weighted
  `chest_num` rolls from the group/level drop, `experts._grant_pairs`
  grants `count * basePoint` with ledger `balloon_level_reward`,
  `notify_balloon_level_end` carries base counts, personal `level_record`
  max 100, Big/Super result creates a self-only global record and pushes
  `notify_balloon_level_reward_records`), `sign_reward` /
  `sign_reward_all` (day <= sign_day else 40504, duplicate 40503, ledger
  `balloon_sign_reward`), `coin_exchange` / `coin_exchange_all` (unknown
  40504, insufficient 40501, already 40503, ledger
  `balloon_coin_exchange`; free attempts add 0 coins), `panel` (one-time
  acknowledgement, reset on group change), `watch` / `rsp` reward records.
  Estimated 14-day cycle anchored to UTC midnight of server day 8
  (`group = min(5, cycle+1)`, `sign_day = min(day, 12)`, `rewarded_day`
  reset each cycle, panel reset on group change). `tick` pushes
  `notify_balloon_sign` on daily sign-day advance and full
  `notify_balloon_data` on cycle/group change; init push is read-only
  (no state created); raw 8-row `balloon_stage` table is preserved as
  `stage_table` but not used (client has no reader, `point_get` semantics
  unknown); super_reward_idx is estimated. `test_natural_balloon.py`
  **158** (section 45).
- **Souvenir / Birthday Card (630001..630020):**
  `tools/souvenir.py` + `tools/souvenir_config.json` (generated by
  `tools/gen_souvenir_config.py`): 20 numeric-keyed cards 630001..630020 with
  BuildMeta defaults (`type=2023`, card_title_01, desc_titile
  souvenir_title_01, desc_sign hero_name_50012, desc_txt souvenir_desc_01,
  Npc_photo birthdaycard_bg_007, red_packet 0,
  reward_1=100004x1+510001x10+500220x2+200105x1,
  reward_2=100004x2+510001x20+500220x2+200105x1,
  reward_3=100004x3+510001x30+500220x2+200105x1); overrides 630002 (2024),
  630003 (2025), 630004 (2026, red_packet 620285 -> birthday red packet
  config 22), 630005 (2027, red_packet 620306 -> config 25); empty rows
  630006..630020 inherit defaults. item_config 630001..630020 use_type 31
  SOUVENIR, quality 5, use_limit 0, use_way [7], result_condition [] (cards
  are backpack collectibles, not consumed). Errors 16701 not_exist, 16702
  not_get_reward, 16703 already_get_reward. Handlers:
  `req_souvenir_get_reward` (unknown item or box index outside 1..3 -> 16701,
  card not owned -> 16702, already claimed -> 16703; grants config
  reward_<index> via `experts._grant_pairs` with ledger reason
  `souvenir_reward`, marks reward_info[item_id][index]=true, records claim,
  audits `souvenir_get_reward`, pushes backpack/resource adds +
  `notify_souvenir_info`; card count unchanged) and
  `req_souvenir_get_birthday_wish` (16701/16702 validations, returns
  birthday_wish rows {uid,wish_id,name,abbr}; empty list in single-account
  play). Internal `record_birthday_wish(data, item_id, uid, name, abbr,
  wish_id=None)` records wishes for birthday cards (red_packet_type 4) with
  unique uid and wish_id 1..15 (`souvenir_chat_01..15`); no fake NPC wishes.
  `init_pushes` adds read-only `notify_souvenir_info` only when the natural
  account owns a card or has souvenir records (fresh baseline stays 56);
  `req_use_item` guard rejects card items with 52 without consuming them
  (chains after the red packet guard). Legacy fixtures delegate to
  `features_more`. `test_natural_souvenir.py` **61** (section 46).
- **Research-based troop_limit (AttributeHelper buff 10506):**
  `tools/research.py` + `tools/research_config.json` (`tools/gen_research_config.py`):
  `systemconfig.world_march.default_troop_limit=500`; technology rows
  3014/3037/3057/3080/3100/3123 carry `add_type_vaule=10506` ->
  `troop_limit_increase.value` with current researched level values (3014
  320/640/1000; 3037 320/640/1400; 3057 620/1200/1800/2800; 3080
  990/1900/2900/3900/5600; 3100 1200/2400/3600/4800/6000/8000; 3123
  2000/4000/6000/8000/10000/13400; replace not cumulative). Generator now
  reads `technology_config` `slot1` (was empty), adds `add_type_vaule` and
  meta `troop_limit_tech_ids` (191 techs, 720 levels). `troop_limit_bonus()` /
  `troop_limit()` (base 500 + bonus) wired into `arena_slg._troop_limit`
  (`over_troop_limit` 3503), `frostfire_war._troop_capacity` (+skill 3),
  `truck_escort._auto_soldiers`, and `features_live._natural_march_check`
  (natural march capacity -> 3503, no march/troop deduction). SLG 3 League
  special capacity 100500 is unchanged. Only research flat bonus is wired;
  hero/alliance/pet/item/reduce/boost sources are not fabricated.
  `test_natural_troop_limit.py` **26** (section 47).
- **Duck Market / Wander Theater (activity 2953001, type 2953):**
  `tools/duck_market.py` + `tools/duck_market_config.json` (generated by
  `tools/gen_duck_market_config.py`): activity_prefab 2953001 (type 2953,
  `duckmarket_ui_7`, 6 days / 518400s), 2954001 (task activity type 2954)
  and 2702009 (DuckMarketExchange shop type 2702); `duckmarket_config`:
  protect_num 3, sp_protect 5, second_protect_num 2, mail 10358,
  recycle_mail 10359, Talisman of Ice 620289 costs floors 1..7 =
  5/7/20/30/50/90/120; 5 gift ids 3003291..3003331; 21
  extra_reward milestones (index 1..21, consume 100..5900, reward 620295
  coins 1000/2000/3000/9000); 16 gacha groups 3..18 (odd = normal 7 floors,
  even = Astral 8 floors), 120 gacha rows, 374 weighted reward rows
  (reward_id 1..152, coin ladder rid19=50, 18=500, 16=2500, 13=9500,
  10=20000, 7=28000, 4=56000, 1=120000); 8 interation bands mapping days
  1-49..449+ to normal/special groups 3/4..17/18; instruction
  probabilities rule1 80/19.5/0.5, rule2 24/5.9/0.1 + 60/10 blocked,
  rule4 19.4/0.59/0.01 + 70/10, rule3 stars 72/14/8/4/2; daily tasks
  1319640..1319643 (160 Polar Terror, 120 alliance donate 5, 158 train
  30000, 164 payment) and errors 40901..40908. Handlers:
  `req_duck_market_gacha` (first round roll forced protected and always
  ascends; floor1 regular -> 40901; is_down -> 40903; top floor -> 40902;
  protected costs 620289 and blocks descents accumulating protect stacks
  until guaranteed ascent after 3; regular descents move down and end the
  round; landing on normal floor 7 rolls 1..5 stars capped 5),
  `req_duck_market_reward` (reward_flag 0 -> 40906, invalid idx -> 40905;
  grants selected floor reward row via `experts._grant_pairs` ledger
  `duck_market_reward`, records personal history, resets round/board;
  5 stars -> next round Astral 8 floors, stars cleared; Astral reward claim
  returns to normal 7 floors), `req_duck_market_get_cost_award` (claims all
  reachable unclaimed milestones, ledger `duck_market_cost_award`, 40908
  when none), `req_duck_market_get_quest_award` (daily tasks via
  `daily.add_progress` hooks: alliance_donate 120, defeat_polar_terror 160,
  train_321/322/323 158; 164 payment has no free hook; pending progress
  pushed by tick; unknown 40907, duplicate 3503, incomplete 40906, reward
  ledger `duck_market_quest_award`) and `req_duck_market_records`.
  Notifies `notify_duck_market_act_info` / `notify_update_duck_market_quest`;
  estimated 28-day cycle with 6 active days on server days 9..14, Furnace
  >= 6 official + day >= 8; tick handles online start, daily task reset,
  pending quest pushes, expiry archive (`duck_market_expire`) and new
  cycle; init push read-only (fresh baseline 56); `req_use_item` guard
  rejects 620289/620295 with 52 without consuming. Legacy fixtures
  delegate to `features_more`. `test_natural_duck_market.py` **111**
  (section 48). Honest limits: schedule/board regeneration and
  sp_protect=5 star-goal mapping are estimated; second_protect_num=2
  semantics not recoverable (unused); task 158 follows the existing daily
  hook soldier-count convention (client wording: troop power); 164
  payment requires real money; 5 gift packs need a payment provider;
  2702009 shop and recycle_mail 10359 conversion are outside this module.
- **Hunt Treasure / Icebound Amazing — Frosty Fortune (activity 2415001,
  type 2415):** `tools/icebound_amazing.py` + `tools/icebound_amazing_config.json`
  (generated by `tools/gen_icebound_amazing_config.py`): activity_prefab
  2415001 (`frozen_treasure_name_01`, calendar rewards [500220,100003,200103],
  no duration in prefab); `icebound_amazing_config` BuildMeta refresh_num 90,
  refresh_free_time 3, gift_group 300070, lottery_num 60, lottery_item
  620115 (Gems of Enigma), special_reward [620116,100,100081,100]; 20
  warzone_day config rows (1,50,113,...,1541; row 1 special 620116x100);
  57 lottery rows = 19 warzone_day groups x 3 chest types (row 1..3 =
  Regular 6750 / Exquisite 2400 / Splendid 850 -> drops 800801/800802/800803;
  day 145+ rows 4..6 -> 800804/800805/800806 with 100081 outcomes; row
  index 1..57 is `ice_chest.id`); 20 reward groups x milestones 5/10/20/30/
  50/100/150/200/300/500 (day 1 rewards 100004x1, 500231x5/10,
  620116x30/50/100/200, 501004x20/30, 500220x20; day 50 switches 100/500 to
  501005; day 1541 to 501045); drop_conf 800801..800806 weighted outcomes
  summing 10000 per drop (800801 620116x100 w30, x6 w1070, x2 w4050, 510006,
  500220 3/2/1, 510001; 800806 100081x100 w50, x20 w350, x10 w800); 7
  real-money gift packs 3000701..3000707 (620115 x120..6000, payment ids
  110099..119999); system mail_id 10118, brocast_num 100, hunt_treasure
  record limits 50/10, move_speed 100, 11-point curve; errors 10651..10655.
  Handlers: `req_icebound_amazing_open_chest` (ids 1..9, 10651 unknown /
  10652 opened or duplicate, atomic validation, 60 Gems per box, insufficient
  -> 51; rolls each chest drop_id, grants via `experts._grant_pairs` ledger
  `icebound_amazing_chest`, stores revealed item, increments chest_progress,
  exact special_reward pair -> real winner record + winner_list push; returns
  chest_progress/items), `req_icebound_amazing_refresh` (unopened boxes:
  daily free 3 then 90 Gems -> 51 when poor; empty board free without
  consuming daily free; new 9 chests, refresh_time; audit kinds
  free_daily/paid/free_empty_board), `req_icebound_amazing_progress_reward`
  (10655 invalid milestone, 10653 already claimed, 10654 progress not enough;
  grants [item,count] via ledger `icebound_amazing_progress`; sets
  reward_got), `req_icebound_amazing_winners_watch` (pushes real winner
  records id > request id ascending, capped 50, is_full; returns code 0) and
  `req_icebound_amazing_winners_watch_rsp` (empty ack `{}`). Notifies
  `notify_icebound_amazing_info` (9 chests map, base serial/stage_ts, free
  count, refresh_time, chest_progress, reward_got map) and
  `notify_icebound_amazing_winner_list`. Estimated schedule: 28-day cycle
  anchored to server open UTC midnight, active server days 16..22, Furnace
  >= 6 (official generic threshold; community guide says Lv.10+) + server
  day >= 8; read-only init push (fresh F1/day1 stays at 56 pushes); tick
  handles online start, UTC day reset of free refreshes, expiry archive
  (`icebound_amazing_expire`) and next cycle; `req_use_item` guard rejects
  620115/620116 with 52 without consuming (chained over duck/souvenir/red
  packet guards). Legacy non-natural states delegate to `features_more`
  handlers. `test_natural_icebound_amazing.py` **133** (section 49).
  Honest limits: 7-day duration is confirmed by the prefab BuildMeta default
  `duration [604800,0]`; 28-day cycle / days 16..22 / eligibility and
  warzone_day=server day are estimated; Gems of Enigma (620115) is granted by
  the paired Frozen Soil Pass / Treasure Hunt Drill (section 50); the 7
  real-money packs are outside this module (no fake grants); 620116 shop
  2702003 is implemented in section 51 (while Duck Market shop 2702009 stays
  outside); winner feed holds only this account's real records (no fake
  players).
- **Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, type 2416,
  7-day free/paid pass paired with Frosty Fortune):**
  `tools/frozen_soil.py` + `tools/frozen_soil_config.json` (generated by
  `tools/gen_frozen_soil_config.py`): activity_prefab 2416001 (frozen_soil_bp_001,
  duration [604800,0] = 7 days, calendar rewards [101,620115,500220,610002]);
  exchange prefab 2702003 (type 2702, 8 days, ending reminder 620116; shop
  implemented in section 51); base config mail_bp 10114, alliance_gift 90101, payment_id
  190499, group 1, ex_point 500, currency_id 714 (FrozenSoilItem points),
  mail_task 10115, rewards [101,100,200103,1], paid_rewards [], stamp;
  bp_group[1] reward_group 1 / task_group 1 / banner / condition [11,1];
  bp_reward 20 stages integral 200..4000 step 200 with free rewards01 and paid
  rewards02 (BuildMeta defaults reward_group 1, rewards01 [620115,60],
  rewards02 [500220,2,620115,60]); stage 1 free 620115x60 / paid 101x50 +
  620115x120; stage 2 free 100113x100 / paid 101x50 + 500231x1; stages
  5/10/15 defaults; stage 20 free 500220x1 / paid 500220x2 + 620115x60;
  special stage 21 repeatable reward [101x100, 200103x1] with
  available = floor(max(0, score-4000)/500) (first at 4500, then 5000, ...;
  `extra_reward_count` tracks claimed). frozen_soil_task[1] reward_multiple 2,
  tasks 1317101..1317106: 106 recruit hero x1 [714x200, 620115x30, 200102x10];
  133 speedup minutes x1000 [714x100, 620115x30, 510006x1, 200102x20];
  139 monster kills x10 [714x100, 620115x30, 200302x10]; 118 recruit hero x2
  [714x100, 620115x30, 200402x10]; 134 intel missions x5 [714x100, 100073x1,
  100092x2]; 158 troop power x30000 [714x100, 500230x5, 100092x2]. Hooks
  cross-checked with existing verified hooks: daily.add_progress ->
  frozen_soil.on_progress (recruit_hero -> types 106/118, intel_mission ->
  134); GameState.add_item negative -> on_speedup_item (type 133, 36 speedup
  items, use_type 3/4/5/6/7/43, minutes table); features_live world march
  victory -> on_monster_kill (type 139, mtype 3/25/101 +1); features_live
  `_finish_barrack_training` -> on_troop_trained (type 158,
  troop_power[sid]*count, 36 soldiers from troops_config). Handlers:
  `req_frozen_soil_get_bp_reward` (stage 1..20; 10622 invalid, 10623 points
  short, 3503 already claimed; grants free and, if buy, paid track via
  `experts._grant_pairs` ledger `frozen_soil_bp_reward`; returns {code, type}
  0 both / 1 free / 2 paid), `req_frozen_soil_get_extra_reward` (new extra
  claims count, grants [101x100, 200103x1] x count, ledger
  `frozen_soil_extra_reward`, 10623 none, returns {code, count}),
  `req_frozen_soil_get_all_reward` (all reachable unclaimed free/paid stages +
  all extra rewards; response rewards = normal only, received_mark,
  count only when >0; empty call returns code 0 empty rewards without count),
  `req_frozen_soil_get_task_reward` (10627 unknown, 10625 incomplete, 10626
  already max or locked behind pass; multiplier = min(2-received, 2 if buy
  else 1): free first claim count 1, buy-before-claim count 2 double in one
  click, claim-then-buy remaining count 1; grants reward x count via ledger
  `frozen_soil_task_reward`, updates received_count/finishs, pushes
  notify_frozen_soil_integral_update when 714 changes). Notifies
  notify_frozen_soil_info (bp_info maps, task_info maps), task_update,
  integral_update, task_info; tick handles online start, UTC daily task reset,
  pending task pushes, expiry archive (`frozen_soil_expire`) + leftover 714
  points reset (`frozen_soil_points_reset`) and next cycle; read-only init push
  (fresh F1/day1 stays at 56 pushes). Estimated schedule: same 28-day cycle as
  2415001, active server days 16..22, Furnace >= 6 + server day >= 8.
  `test_natural_frozen_soil.py` **140** (section 50). Honest limits: 7-day
  duration from prefab; 28-day cycle/days 16..22 estimated; payment_id 190499
  (paid pass) requires real money and no payment provider exists -> buy stays
  false naturally (paid track/2x claims tested only with buy=true); shop
  2702003 and 620116 spending/conversion are implemented in section 51;
  notify_frozen_soil_purchase is not emitted naturally.
- **FrozenExchange / Emporium of Enigma (activity 2702003, type 2702,
  8-day shop paired with Frosty Fortune / Frozen Soil pass):**
  `tools/frozen_exchange.py` + `tools/frozen_exchange_config.json`
  (generated by `tools/gen_frozen_exchange_config.py`): activity_prefab
  2702003 (`frozen_soil_store_001`, duration [691200,0] = 8 days,
  ending_reminder_item 620116, reminder [43200], calendar rewards
  [500240,302508,302703,500220]); good_value_conf 21 versions/groups
  1001..1021 with open_time ladder 1,89,145,173,229,313,397,481,565,617,
  701,785,901,985,1037,1121,1205,1289,1373,1457,1541, currency 620116,
  mail 10116, item_exchange [100092,1]; good_value 313 rows for these groups
  (group 1001: 13 rows, 1002..1021: 15 each), all table 1 / currency 620116:
  100101 500240x1 price 5 limit 5 limit_type 1 (daily); 100102 302508 price
  1500 limit 1 limit_buy [67,6000060,75,302508]; 100104 302703/420; 100105
  302704/280; 100114 600020x500/10/limit 30; 100106 501004/10/limit 200;
  100107 500220/10/limit 10; 100108 501001/300/limit 2; 100111 resource
  115x1000/5/limit 200; 100112 510019/5/limit 200; 100113 600047/20/limit
  100; 100109 200103/1/limit 25; 100110 100093/1/limit 99999. limit_buy
  LockConditions [67,dress,75,item]: 67 HaveDressUp, 75 HaveItem; any match
  means HasOwn -> non-buyable. limit_type 1 resets at UTC midnight
  (ValueExchangeCtrl.OnNewDay); limit_type 0 persists for the event. No
  table 2 (free diamond exchange) or table 3 (daily box) rows exist for
  2702003. Handlers: `req_value_exchange_exchange` (id 2702003 + active
  window; count<=0 / unknown idx / limit_buy owned -> 3503; over limit ->
  8701; insufficient 620116 -> 51; deducts price*count 620116 with backpack
  del push, grants item_id*item_num*count via `experts._grant_pairs` ledger
  `frozen_exchange_buy`, increments exchange_data[idx], audits
  `frozen_exchange_buy`, returns {code:0}) and
  `req_value_exchange_free_exchange` (table 2 only; none for 2702003 ->
  3503; real once-per-cycle table-2 path ready for future 2702 shops).
  Notify `notify_value_exchange_init` {ve_info: {id, preview_ts, start_ts,
  end_ts, exchange_data map, version, is_free_exchange}}. Version = latest
  good_value_conf row with open_time <= server day. Estimated schedule:
  same 28-day cycle/offset 15 as 2415001/2416001; shop open 8 server days
  16..23 (ends day24 00:00, one day after pass ends at day23 00:00);
  Furnace >= 6 + day >= 8; read-only init push (fresh F1/day1 stays at 56
  pushes). Expiry tick removes leftover 620116 and mails 100092 x leftover
  (item_exchange [100092,1]) via mail template 10116 (life 2592000), pushes
  notify_new_mail_syn, audits `frozen_exchange_convert_mail` +
  `frozen_exchange_expire`; works even if the player never opened the shop
  state; stale leftover on a new cycle is converted before the fresh state;
  collected through normal `req_mail_receive`. `test_natural_frozen_exchange.py`
  **107** (section 51). Honest limits: offset/cycle estimated, 8-day
  duration prefab-confirmed; 1 Thorn = 1x100092 and mail 10116 follow
  item_exchange/mail config and official "unused Thorns converted" rule
  (mail title/content is our English template, template id stored as
  mail_template_id); 67 HaveDressUp uses a backpack/skins-state proxy
  because no dress-up equip system exists (75 HaveItem is real); other 2702
  shops (e.g. Duck Market 2702009) are outside.
- **Tundra Album / Puzzle (permanent collection, section 52):**
  `tools/puzzle.py` + `tools/puzzle_config.json` (generated by
  `tools/gen_puzzle_config.py`): puzzle_config[1] (use_limit 100, guide 200,
  currency 620261, auto_puzzle 5, give_num 5, auto_task 3, request_num 3,
  quit_alliance_mail 10325, unlock_condition [1,10,10,10] = Furnace 10 +
  OpenServerDay 10 + BattleFieldDay 10, gift_box [6270002,1,6270003,5,6270013,1]);
  photo_theme_conf 16 themes (1 Rekindled Flames, 2 Song of Heroes, 3 Explore
  the World, 4 Daybreak Island, 5 Tundra Alliance, 6 Battlefield Epic,
  7 Spectacular Adventures, 8 Divine Weapons, 9 The Labyrinth, 10 Nature's
  Strength, 11 Crystalline Mysteries, 12 Ballad of Wind and Cold, 13 Infernal
  Power, 14 Prerogative of the Flame, 15 Frostdragon Empire, 16 Kings of
  Combat); themes 1/2/3/5/6/7/8 free; 4 GardenGuideActivity [79]; 9
  [49,4,99999, 1,19, 5,331,1] (week 4 + Furnace 19 + building 331 lv1); 10
  PetUnlock [73,55001]; 11 OpenServerDay 70; 12 OpenServerWeekRange 12..;
  13..16 BattleFieldDay 225/323/365/274; each theme carries rewards,
  reward_buffs, rewards_attr. puzzle_photo 144 (16x9, simple_idx 1..9,
  model_id, reward; e.g. 6250011 -> 600021x2000); puzzle_fragments 2211
  (quality 1..5 = 340/466/464/531/410; 1-4 star fragments_share 0 ->
  request/give, fragments_share_number [620261, 2/4/8/10],
  fragments_recycle_number [620261, 1/2/4/5]; 5-star share 1 -> not
  shareable, recycle [620261,10]; items = pack pools). puzzle_box 68 = 17 pools
  (0 General + 16 themes) x 4: type 1 Q3/Q4/Q5 num 4/5/6 with normal_floors
  (Q5 [5,10,4,30,3,30,2,20,1,10], Q4 [4,10,3,20,2,40,1,30], Q3
  [3,10,2,40,1,50]); type 2 Master Fragment (quality 5, num 1; rule tip 71:
  highest-star missing fragment in scope guaranteed, owned 5-star copy when
  scope complete). photo_album 95 tiers 25..2211 (80 normal + 15 milestone
  rewards_type 2; idx4=100 -> 101x1000+500240x16, idx95=2211 ->
  101x1000+500220x12). puzzle_photo_task 844 tasks / 16 themes / 69 task_type
  (English texts resolved from the client language table via SDBM hash;
  support split 409 live state/event, 351 event-ready, 84 unsupported types
  217/246/257/258). puzzle_shop 230101 (group_condition [23,0,9999999999]),
  puzzle_shop_item 4 rows (6270003/60, 6270002/120, 6270001/250 unlimited,
  6270004/2500 monthly limit 1). puzzle_gift 1, puzzle_rule 8, puzzle_teach 8,
  puzzle_photo_model 16 (9/12/15/18 tiles). Errors 40481..40546 + 51 + 3503.
  13 real handlers (30651..30660, 30361..30363) + 10 notifies (30651..30660).
  State data["puzzle"] (fragments, photos, boxes, fragment_unlock_count,
  fragment_process, theme_reward, server/client_theme_map, tasks, counters,
  pending_q, exchange_map, request/send_cnt, cnt_day, give/receive_record,
  receive_like_map, shop, gift_claimed, init_pushed). Unlock gate is natural +
  Furnace >= 10 + server day >= 10 + battlefield day >= 10 (battlefield day =
  server day, estimated); fresh F1/day1 gets no state/push (56 baseline); first
  state grants gift_box once (`puzzle_init` audit). Pack opening: unknown box
  40491, count<=0/>100 3503, insufficient 51, locked theme 40492, no open theme
  40493; type 1 rolls quality by normal_floors and picks from fragments.items
  pools of open themes; type 2 Master walks missing highest-star fragments in
  scope (multiple Masters pick different missing ones) or owned 5-star copy
  when complete; response map:[{id,count}]; notify_puzzle_item_update and
  notify_puzzle_process_update are deferred after the response via
  MockServer.defer_push so the client isNew check sees the old count; audit
  puzzle_open_photo_box. Photo assembly (40481/40482/40485, photo reward via
  experts._grant_pairs ledger puzzle_photo_reward), album progress reward
  (40534/40535, puzzle_progress_reward, idx 1..95), theme reward (40492/40534/
  40535, puzzle_theme_reward; reward_buffs/rewards_attr stored in audit only),
  recycle (40538/40488/3503, keeps first copy, 620261 tokens, max 100 kinds,
  unlock_count unchanged), shop (51/40536/3503/40537, limit_type 1/2/3 UTC
  day/Monday week/month reset via _shop_reset_locked, boxes go to boxes, others
  to backpack, audit puzzle_shop_buy), tasks (_task_value 14 state sources +
  16 live event counters + 35 event-ready types over the central on_event bus;
  request/task_unlock/preconditions, multi ids, succ_ids, boxes into
  boxes, pending_q flushed by tick as notify_puzzle_update_quest; init_pushes
  send 16 quest_info), alliance exchange (request 3/day, give 5/day, 1-4 star
  only, first copy protected, CanGet receive, receive_like, auto recall +
  refund when fragment obtained elsewhere, leave hook Requesting refund /
  CanGet auto-deliver; no fake players), add_client_theme_map,
  `init_pushes` (21 read-only pushes: item_info with photo bits, 1-based
  simple_idx fragment_map arrays and box_map, process_info, 16 quest_info,
  cnt_info, shop_info, alliance_fragment_info), tick resets/new theme/pending
  pushes. Integration hooks: daily.add_progress -> puzzle.on_hook,
  GameState.spend/negative add_item -> on_item_consumed(save=False),
  economy.accrue -> produce_city, features_live hero search ->
  recruit_advanced/recruit_epic and world monster -> defeat_beast, pets ->
  pet_tame, mobilization -> mobilization_points, spar_purify ->
  standard/super_refine, homeland assist -> tree_help, alliance quit/dismiss
  -> on_leave_alliance. `test_natural_puzzle.py` **208** (section 52).
  Honest limits: battlefield day = server day estimated; reward_buffs/
  rewards_attr audit-only; 84 tasks (types 217/246/257/258) stay 0; 35
  event-ready types wait for their producer modules; alliance give/receive
  needs a second real account (second-uid fixture in tests); live 30101
  (PID 16332) and device session untouched.
- **Capital War (Sunfire Castle):** Client `systemconfig.capital_war` schedule:
  a natural account starts at state 0 / without a president; the event opens at
  `UTC midnight + 53 days` and becomes visible 7 days earlier; the first battle
  is the first Saturday 12:00 UTC after opening, followed by weekly 5-hour
  windows. Before opening / the real phase, all `req_capital_war_*` requests
  return 3503 and do not touch state; the battle window begins with
  `notify_capital_war_update_state` + a world map update, and the winner becomes
  president through the existing Sunfire Castle flow.
- **Alliance Duel:** Client `activity_prefab[2425001].open_condiftion = [1, 6]`
  (Furnace >= 6) and the event is alliance-based. On natural accounts, before
  Furnace 6 + a real `data.alliance` (alliance_core), all `req_alliance_duel_*`
  return 12606 and state/audit do not change; init pushes arrive with closed
  content (`activity.id=0`, empty `stage_ts`, `is_can=false`). Once the alliance
  is created, active `notify_alliance_duel_info` +
  `notify_alliance_duel_base_info` are announced once per cycle. On the legacy
  fixture Duel is open.
- **Tundra/Frontier Trek (Travel):** Client `unlock_module_config[44]`
  (ExpertTravel) conditions: BattleFieldDay >= 114 (server day) + Furnace >= 25
  and guide `ExpertTravel_Game_First` (400039) step >= 1. On natural accounts,
  before this gate opens, all `req_*` endpoints of the travel module return 3503
  and state/audit do not change. On the legacy fixture it is unrestricted.
- **Arsenal League / Arsenal War:** Client `player_castlelv = 16` (Furnace >= 16)
  + alliance requirement (`arsenalwar_config` / `arsenal_league match_config`).
  On natural accounts, before this gate opens, all `req_*` endpoints of the
  arsenal_league/arsenal_war modules return 3503, state/audit do not change and
  tick does not run. After Furnace 16 + a real alliance, the normal flow runs.
- **Alliance Showdown:** Client `showdown_config[1].player_level = 10` →
  Furnace >= 10 + real alliance requirement. On natural accounts before the gate,
  init pushes arrive closed (`activity.endtime=0`, `season=0`, `grade=0/0`), 23
  `req_alliance_showdown_*` requests return 3503 and tick does not run; after
  Furnace 10 + alliance, active Showdown is announced once per cycle. On the
  legacy fixture Showdown is open.
- **Natural mid-game (Hospital / training camp / pets):** Until Hospital
  building 331 (Furnace 10, `103x80`, 2s) is completed, 4 `req_hospital_*`
  return 3503; in natural world battles, per squad 10% (ceil, min 1; `estimated`)
  become wounded and go to `soldiers.wounded`, announced via `hospital_wound`
  audit + `notify_hospital_wound_soldiers` push, and the real treatment
  queue/cost/ledger/tick flow runs. Hero Training Camp gate is Furnace 13; pet
  gate is Furnace 18 + server day 25 (UTC anchor) — 3503 on day 24, and on day 25
  starter pet food (115x500) + 55001 domestication/unlock/upgrade run with real
  config and audit/ledger.
- **Hero gear natural acquisition:** The `800038` drop in Arena
  `arena_explore_award` city_level 15–20 rewards writes real hero gear eids
  (36 eids, quality 3/4/5) into the `equipment.common_gear` bag instead of the
  backpack and notifies via `notify_equipment_update`. Natural
  `req_wear_equipment {uid:0,eid,...}` consumes 1 item from the bag and creates
  an owned gear uid; `req_strengthen_equipment` consumes remaining common gear
  for `material_exp` XP (`equip_common` delta push, audit, restart persistence).
  `req_quick_wear_equipment` returns 3503 on natural accounts.
- **Crystal sciences (Firecrystal/Spar 37 + Refine Science 45):**
  `tools/refine_science.py` + `tools/refine_science_config.json` (from client
  configs: 30 + 69 technologies, 264 + 1662 levels; T11 unlock 7007/8007/9007,
  T12 unlock 10006/11006/12006). Both trees share one research queue (a single
  active research across both). Natural gate: Furnace 35 + server day 225 (spar)
  / 701 (refine); before that all 8 `req_spar_science_*` / `req_refine_science_*`
  endpoints return 3503 with no state/audit. Real rules: level/precondition
  checks (building 337 WarCollege + tech level with refine→spar fallback), costs
  from inventory (102..106, 100082/100083), `cost_time=0` weapon/T12 techs
  complete instantly on begin, timed research uses the shared duration scale
  (WOS_BUILD_TIME_SCALE / CAP), diamond finish `ceil(remaining*0.2222)`,
  Scientific/Common speed-up items (200401..200406 / 200101..200106, seconds =
  `result_condition[1]`), instant completion purchase (steel group
  106/100082/100083 owned + missing resources priced in diamonds), 50% stop
  refund, tick/offline completion, audit/ledger, combat power from `add_combat`,
  and `notify_<...>_all_research` pushed at login only when that tree has
  persisted state (fresh account init stays 56 pushes). Details:
  `raporlar/PROJECT_STATUS.md` sections 23-24.
- **Crystal sources + T11/T12 barracks gate:** `tools/spar_purify.py` +
  `tools/spar_purify_config.json` implement the Crystal Refining Lab (building
  336, natural gate module 32 / server day 155): `req_spar_purify` runs the 9
  daily purify tiers (102..105 resources -> weighted 100081 x1..5; tiers open at
  days 155/225/323/491/701; counter per UTC day) and `req_spar_super_purify`
  turns 100081 into weighted 100082 (weekly cap 100, brackets 20/50/100/130/160,
  first super purify of the day costs 50 %; counters per Monday UTC week).
  Client error codes 10051-10055 are used; `notify_spar_info` is pushed from
  persisted state. Shop 1101 (`tools/shop_catalog.json`: per-purchase `count` +
  goods `refresh_condition`; `features_live.py`: opens on day 225, per-unit
  delivery, day windows 1..700 / 701+) sells 100083 for 5000 steel or
  10x 100081 -> 13x 100083. `features_live._start_barrack` gates natural
  T11/T12 training and upgrades on the researched crystal unlock tech
  (7007/8007/9007, 10006/11006/12006 -> 3503 until unlocked). Details:
  `raporlar/PROJECT_STATUS.md` section 24. Limits: cash gifts use real payment
  outside the game protocol.
- **Spar Laboratory (FireCrystalLab, activities 2602001-2602004):**
  `tools/spar_laboratory.py` + `tools/spar_laboratory_config.json` (4 phases,
  2 quests, 5 gifts, 5-6-6-6 exchanges each). Schedule (estimated): crystal era
  anchor = server day 155 (module 32), four 48 h phases rotate in id order
  (172800 s from activity_prefab); before the anchor the lab is closed (9956).
  `req_spar_laboratory_exchange` (token 720001 -> 100081/resources, exchange
  limits, 9954), `req_spar_laboratory_buy_gift_by_diamond` (pay_type 1: 500
  diamonds -> 720001, limit 15, 9952; cash gifts 9951; unknown 9955),
  `req_spar_laboratory_get_quest_reward` (claims count - receive_count units,
  9953 when nothing to claim); `notify_spar_laboratory_activity` pushed at
  login while a phase is active (day 155+; fresh accounts stay at 56 init
  pushes) and on phase change, `notify_spar_laboratory_quest_update` on quest
  progress (estimated hooks: world gathering for task_type 137, completed
  radar/intel events for task_type 122; num progress = +1 unit, limit 5).
  State persists per phase, audit/ledger, legacy fixtures delegate to
  `features_more`. Details: `raporlar/PROJECT_STATUS.md` section 25.
- **FireCrystalLeak ("Flame and Fangs", activity 2705001, type 2705):**
  `tools/fire_crystal_leak.py` + `tools/fire_crystal_leak_config.json` (8 shop
  tables / 76 `intel_event_store` rows, currency 610601, 10 type-11 intel
  events). Schedule (estimated): weekly cycle anchored at crystal era day 155
  (preview 12h, active 48h, redeem 24h, gap 84h); `notify_spar_leak_info`
  pushed while a cycle is live (day 155+; fresh account stays at 56 pushes),
  `tick` advances PREVIEW→ACTIVE→REDEEM→END with `fire_crystal_leak_stage`
  audit. `req_spar_leak_buy` opens in ACTIVE/REDEEM: stock `limit - bought`
  (10201), locked 10202, item/currency errors 3503/51; 610601 is spent, the
  configured item is granted via `experts._grant_pairs`, `buy_info` persists,
  `fire_crystal_leak_buy` audit + backpack/resource pushes. Leftover 610601 is
  converted at cycle end via the table row's `event_expired_item_exchange`
  (100013/100113) with `fire_crystal_leak_expire` audit. While ACTIVE the
  radar pool switches to 2 type-11 events (quality 5, `intel_config` power
  gate; normal board restored afterwards) and completed type-11 intel events
  grant the extra 610601 x1. Shop table follows the cycle-start server day
  (3→4→5→6→7→8 at days 1/155/225/323/491/701). Legacy fixtures delegate to
  `features_more`. Details: `raporlar/PROJECT_STATUS.md` section 26.
- **Firecrystal Science Week (Firecrystal Week, protocols 30311-30315):**
  `tools/firecrystal_week.py` + `tools/firecrystal_week_config.json` (4 mission
  groups, 9 weekly tasks, 36 task rewards, 16 integral chests). Natural gate:
  War Academy 337 lv >= 1 (the client's `build337` rows start at blv 35, so
  natural first construction now uses the real queue -> lv 35 with unlock gates
  module 37 at lv 35..55 [Furnace 35 + day 225], module 33 at lv 56..70 [day
  323], module 34 at lv 71..80 [day 491]). Tasks: 105 login days 1/3/5, 134
  intel missions 10/20/40 (radar receive hooks), 160 Polar Terrors 5/15/30
  (world march type-3 victory hook). Weekly reset Monday 00:00 UTC; `tick`
  counts the first active request of each UTC day for login days and pushes
  `notify_update_firecrystal_quest`; `notify_firecrystal_quests` is pushed at
  login when 337 is built (fresh/locked accounts stay at 56 init pushes).
  `req_get_firecrystal_quest_award` claims atomic free reward (integral 277 +
  100083; integral id is accumulated, not a backpack item) and paid extra
  (100083 + steel 106, only when `is_pay`) with reward_types 0 both / 1 free /
  2 paid, errors 3503 unknown/locked, 901 incomplete, 40172 already claimed;
  `req_get_firecrystal_chest_award` claims all reachable unclaimed chests and
  returns the newly rewarded ids (40173 when none). Group chosen from the
  Monday-zero 00:00 UTC server day and the Timestamp condition_2 (ts < now):
  g1 [225,322] gift 300279; g3 [323,700] gift 300280; g4 [701+] gift 300350;
  g2 [323,9999] fallback; no match -> (1,0). Paid weekly gift is real money
  (PayCtrl/GiftCtrl, no game protocol) so `is_pay` stays false (extra-reward
  path is implemented and tested with `is_pay=true`). `firecrystal_points_config`
  (100081=10, 100082=150, 100083=5) is the Alliance Mobilization Fire Crystal
  Points table, not a crystal source. Legacy fixtures delegate to
  `features_more`. Details: `raporlar/PROJECT_STATUS.md` section 27.
- **Polar Expedition / Journey of Light (activity 2937001, type 2937):**
  `tools/polar_expedition.py` + `tools/polar_expedition_config.json` (4 teams,
  8 h flights, 5-day exploration + 1-day treasure collection, 6 reward-box
  groups and 5 gift groups by server day, chests 700016..700019, 14 milestone
  rewards per group, drops 801205/801206/801207). Schedule (estimated; the
  client has no calendar anchor and guides call it irregular): 60-day cycle
  anchored at server day 7 -> explore days 7..11 (432000 s, stage 2), collect
  day 12 (86400 s, stage 3), 54-day gap. Team 1 is auto-unlocked; team 2 costs
  2000 diamonds, team 3 10000 diamonds, team 4 is a real-money pack (3503);
  `req_polar_expedition_unlock/start/start_all/speed_up/speed_up_all/get_chest/
  get_all_chest/get_times_reward/merge_chest/get_daily_reward` (tags
  20301..20310) plus `notify_polar_expedition_info` / `notify_polar_expedition_
  update`. One Pocket Watch (700020) removes 3600 s; flights complete by tick
  into 700016/700017 (90/10 drop 801207) and increment `num`; chest claims move
  them to the backpack. Natural `req_use_item` opens 700016..700019 with the
  active group's chest_reward; `merge_chest` turns 3x700016 -> 700017 (drop
  801205) and 3x700017 -> 700018 (75%) / 700019 (25%) (drop 801206). Daily free
  watch once per UTC day in stage 2; milestones pay at 3..900 completed
  flights; errors 16651..16663. At event end all remaining chests (backpack,
  unclaimed team item_maps, in-flight) auto-open with the cycle group rewards
  (`polar_expedition_settle` audit); watches stay in the backpack. Fresh
  accounts and all existing day-1/155/225/702 flows keep their init push counts;
  days 7..12 / 67..72 ... add `notify_polar_expedition_info`. Legacy fixtures
  delegate to the captured features_more / legacy_cleanup handlers (the 5
  former cleanup reward endpoints stay 3503 on legacy). Details:
  `raporlar/PROJECT_STATUS.md` section 28.
- **Tundra Trade Route / Truck Escort (activity 2426001, type 2426):**
  `tools/truck_escort.py` + `tools/truck_escort_config.json` (2426001
  `[24h preview, 24h trade, 28h trade, 20h end]`, open condition furnace 6,
  unlock furnace 12; 2426002 7-day multi-server variant config tables;
  4 dispatches/stage, 2 driving slots, 4 plunders/stage, 8-truck list with 3 s
  cooldown, 600 s be-plundered interval, 4 h out_end_time, refresh item
  600061 x1, special resource 734; qualities 2=N..6=UR formation 2001..2005;
  6 quality rows with SSR guaranteed on the 6th refresh; diamond costs
  100..500; basis rewards 102/103/104/105 + 734 by quality; day-ranged random
  rewards over drops 800975..801000; 5 assist rewards; 820 routes; error
  codes 12681..12709). Schedule (estimated; no client calendar anchor):
  weekly 7-day cycle anchored at server day 3 -> 4 active days (stages 1..4)
  + 3 gap days. Dispatches use the real `req_world_march` type 23
  (`extra.event_id/param1/param2`) creating a world march with the
  `truck_escort` sub-struct; refresh runs free -> expert free -> 600061 ->
  diamonds 100/200/300/400/500 with SSR pity at row 6; NPC plunder list is a
  deterministic simulated pool (real routes/rewards, power from the player's
  reference power x quality factor) pushed as world marches; `plunder_fight`
  steals 50% ceil of each remaining basis/random stack on a win (4 per
  stage, 2 plunders per truck, 600 s cooldown, 1 for UR), losses cost
  nothing, and `plunder_battle_report` encodes a real `battle_report` binary.
  Support units: issue/modify/withdraw (locked/hired states), watch list with
  3 deterministic virtual alliance-mate helpers + own unit, helper escort
  formation on dispatch, NPC allied truck hires the player's unit and pays an
  `assist_reward` (max 3 per stage). Tick handles arrivals
  (`notify_refresh_truck_escort_info`, world march del), deterministic NPC
  predator checkpoints on the player's truck, assist jobs and end-stage /
  cycle-end auto-claim (`truck_escort_auto_claim` / `cycle_settle` audits);
  `req_world_march_detail` returns truck details. Legacy fixtures delegate to
  the captured handlers with no init push/state. Details:
  `raporlar/PROJECT_STATUS.md` section 29.
- **Alliance Mobilization (activity 2300001, type 2300):**
  `tools/mobilization.py` + `tools/mobilization_config.json` (2310 task rows,
  456 milestone rows = 4 groups x 5 leagues, 30 personal-rank + 28
  alliance-rank rows, 18 real-money gift rows, 5 leagues, 27 score levels,
  2310 tasks of types 122/133/135/139/150/151/156/157/158/166/167/275/282,
  expert 7006 skill 70061 score chests 1500/3000/5000, drop 801211, store
  3401 currency 630300). Schedule (estimated; official cadence monthly):
  weekly Monday 00:00 UTC active 6 days (stage 3) + Sunday settlement
  (stage 4), Monday rollover. 16 request + 4 cheat endpoints (natural cheat
  3503, legacy delegates to features_more) and notify_mobilization_* pushes.
  Mechanics: weighted open board (`public_task_position` 14/14/14/17/20,
  1800 s refresh), 2 personal exclusive slots (one 200% + one 120% per day,
  120/300 s cooldown, 500-diamond instant refresh, 510028 voucher pick,
  daily 2 completions/slot), 9 base accepts + up to 10 bought/day
  (0/50/50/50/200/200/200/1000/1000/1000 gems), single active quest, give-up
  spends the attempt, completion grants personal/alliance score + 630300
  Mobilization Coin (store 3401, open during activity/settlement).
  Milestone single/batch claims (bitmask 1 alliance / 2 personal), unlimited
  chest beyond last milestone + 200 points, expert score chests gated by
  skill level, Sunday settlement with final bracket rank, personal/alliance
  rank rewards, promotion/demotion (grade_old display), idempotent and
  offline-safe. Progress hooks: item consumption (122 explicit items, hero
  shards type 3, expert sigils type 6, Fire Crystal Points 275, Gear/Charm
  material points 282), diamond spending (101), speedup minutes (133,
  build/research/training/treatment/any), world gather (166), monsters and
  Polar Terrors (139/156), barrack troop power (158), pet awakening points
  (167), Chief Gear/Charm score deltas (150/151). Natural solo alliance
  joins with a real alliance aid (estimated; 15-member rule relaxed) and
  the 20-alliance league bracket is filled with 19 deterministic NPC
  alliances (estimated). Details: `raporlar/PROJECT_STATUS.md` section 30.
- **Brawl War / Wild Brawl (activity 2438001, type 2438):**
  `tools/brawl_war.py` + `tools/brawl_war_config.json` (activity 2438001
  duration [172800, 86400] = 2 Fight days + 1 Show day; brawl_war_config:
  Furnace 25, 10 matches, 10 players, 600 s battle, 30 s preparation, 30 s
  ready time, 10 s building control, burn 1800 s / 533 per s, outfire 100
  diamonds, fix 240 / 600 s, crates 60 s / 10 per wave, airdrops 120 s,
  match windows [2,4,9,11,14,16,19,21]; 4 buildings 601 centre (37,37)
  7000/35 and 602..604 (43,18)/(18,43)/(53,53) 2000/10, 4 airdrop items,
  14 tasks and 28 achievements in 3 chains, store 2401 currency 620288
  Brawl Coin, 72 brawl error names). Schedule (estimated; official cadence
  4 weeks): weekly Monday 00:00 UTC Fight 48 h -> Show 24 h -> closed;
  match windows 02-04, 09-11, 14-16, 19-21 UTC on the two Fight days.
  Natural gate: Furnace >= 25 + Hero Generation >= 3 (server day 113);
  init pushes `notify_brawl_war_init` + `notify_brawl_war_player_init`
  only in Fight/Show (fresh accounts keep the 56-push baseline). 28 request
  + 10 cheat endpoints (natural cheat 3503, legacy delegates to
  features_more). Single-player accommodation (estimated): 10-slot room =
  player + 9 deterministic NPC chiefs, NPCs become ready inside ready_time,
  ready at expiry starts the battle else the room dissolves; 80x80 map with
  10 cities, 4 buildings (10 s occupy, first-control bonus, 35/10 points per
  second, defender 1.15x), crates 150 units @5/s (partial recall), airdrop
  marches 1405/25 (one active at a time), NPC marches/raids simulated in
  real time; FireworkBullet (burn 1800 s), FrozenBullet (10 s freeze + 20 s
  cooldown), FirstAidKit (30% wounded), SmokeBomb (20 s hidden); wall
  outfire/fix/cooldown; brawl hospital heal queue, speedups, cancel, free
  and gem instant heals; score rank, 4 MVPs, mvp_like, 50-record history
  with pagination, task/achievement claims via `experts._grant_pairs`
  (backpack + audit + ledger for gem spends), store 2401 open only in
  Fight/Show for natural accounts, weekly rollover keeps career/achievements
  /records. Details: `raporlar/PROJECT_STATUS.md` section 31.
- **Mia's Fortune / Divination Room (activity 2703001, type 2703):**
  `tools/fortune_card.py` + `tools/fortune_card_config.json` (activity
  [172800, 0] = 2 days; cost item 600029 Fortune Token; 10-card board:
  chosen wish reward from 28 `choose_reward` rows (4 per version group 1 &
  101..106) at a weighted position (`fortune_card_reward` rate_c sums to
  10000) + 3/2/1/1/1/1 side rewards from 190-row stage pools; draw cost
  ladder 1/2/3/4/6/8/12/15/20/25 tokens; reset ladder
  15/14/13/10/6/5/4/3/2/1 (free first set / after wish found); multipliers
  x2/x3/x4/x5 add together and apply to the next reward, then reset;
  wish-open winning records + live ticker; token-spend boxes at
  20/100/250/750; daily free gift 600029x1 + resources once per UTC day;
  error 10151). Schedule (estimated; official monthly 2 days): weekly
  Saturday 00:00 UTC -> Monday 00:00 UTC; version group 1 below Furnace 31,
  Furnace >= 31 eras [155,225,323,491,701,900] server days -> 101..106.
  Natural gate Furnace >= 6 + open window; `notify_fortune_card_init` is
  read-only (fresh accounts keep the 56-push baseline). 7 endpoints (legacy
  delegates to features_more) + 3 notifies; state/audit; rewards via
  `experts._grant_pairs`; daily integral chests pay Fortune Tokens through
  `daily.grant_boxes` -> `fortune_card.on_daily_box` (40->1, 80->1, 120->1,
  160->2, 215->2, 270->5, 325->10). Details:
  `raporlar/PROJECT_STATUS.md` section 32.
- **Chief Gear & Chief Charm (lords equipment / lords gems):**
  `tools/lords_equipment.py` + `tools/lords_equipment_config.json` (906
  equipment rows = 6 parts x 151, strength 0..54 with in-level stages;
  228 gem rows = 3 gem types x 76, strength 0..18 with stages; exact
  client `GetNextLordEquipmentId` / `GetNextLordGemId` chains; costs in
  backpack items 600021..600026/600051; server-day gates >=176/365 for
  gear and >=281/533 for gems). Natural gates: show Furnace 20, gear
  Furnace 22, gems Furnace 25 + part gear strength > 0. 3 endpoints
  (`req_uplv_lords_equipment`, `req_uplv_lords_equipment_gem`,
  `req_set_lords_equipment_show`) + `notify_lords_equipment_info`; real
  cost deduction, saved state in `equipment.lords` / `lords_gems` /
  `lords_show`, audit (cost/day/before/after), real config combat in
  `compute_power`, mobilization score hooks 150/151. Legacy fixtures
  delegate to features_gameplay; fresh natural accounts keep 56 init
  pushes and 3503 on all three before Furnace 20/22/25.
  `tools/test_natural_lords_equipment.py` **51** checks (full 1000->10540
  gear chain and 3 full gem chains included). Details:
  `raporlar/PROJECT_STATUS.md` section 33.
- **Fortress / Fort War (PivotFight, alliance stronghold season):**
  `tools/fort_war.py` + `tools/fort_war_config.json` (16 forts = 4
  strongholds type 21 open phase 4 worth 2 points + 12 fortresses type 22
  open phase 1 worth 1 point; 304 NPC buildings, 25 goal rows, 10 season
  reward bands 1..88+, 2432 special reward rows = 19 groups x 16 forts x 8
  phases, 4 drop tables 800501..800504, 12 Phaethon monster powers: 10.49M
  minor / 53.05M stronghold, battle hours [3,9,13,14,17] UTC, 2 h fights).
  Weekly season (estimated boundaries): Monday preview, Tuesday 00 -> Friday
  00 sign-up (`start_week_day=2`), Friday fight, Saturday-Monday
  protect/settlement; 8 weeks per season; `index=phase` in season 1 and
  `max(4,phase)` afterwards. Natural gates: real alliance member (else 8315),
  alliance level >= 4 (8302), rank >= 4 for apply/cancel/dispense (8301);
  fresh accounts keep 56 pushes, qualified alliances get
  `notify_fortwar_activity_init`. 13 request + 3 cheat endpoints (natural
  cheat 3503) + 6 notifications. Apply requires 3 distinct slots, manual
  limit 1 per fort type and max 2 manual, owned forts auto-apply (8308).
  Friday battles resolve deterministically at slot end: `compute_power` vs
  `monster_power x 0.15` (solo scale, estimated); owned forts auto-defend.
  Wins grant 800501/800502/800504 drops via `experts._grant_pairs`, set the
  phase special pool and 800503 warrior boxes, update owner /
  occupy_history / war_records / member goal ladders and audit. R4+ reward
  distribution (`req_fortwar_dispense_rewards`) enforces window, owner,
  single item type, pool and per-member caps (8303..8315) and records
  allocations. Phase rollover adds `integrals` {21:2, 22:1} for owned forts
  to the season goal; after phase 8 the matching band is mailed
  ("Fortress Season Reward") and all forts reset to NPCs. Offline catch-up
  processes every missed week (auto-apply -> battles -> points -> season
  mail). Legacy fixtures delegate to previous handlers.
  `tools/test_natural_fort_war.py` **71** checks. Details:
  `raporlar/PROJECT_STATUS.md` section 35.
- **Triangle War / Strongest Kingdom (activity 2920001, type 2920) — activity
  layer:** `tools/triangle_war.py` + `tools/triangle_war_config.json`
  (strongest_king_base_conf: vote 2d + sign-up 2d + matching 1d + fighting 1d
  = activity_prefab duration 6 days; 5 `match_time_stage` slots
  [7200,43200,50400,68400,75600], battle limit 30, substitute limit 10,
  troop_num 3, voting Furnace 16, legion 2 gate alliance lv 6 + 40 weekly
  logins; 3 alliance rank rewards, 7 personal rank rewards, 30 exploit rows,
  4 battle conditions, 94 buildings + 94 map positions + 126 edges with
  `from`/`bidirect` + 28 NPCs + 30 speedup items). Weekly estimated schedule:
  Monday 00 UTC Vote (Mon-Tue) -> SignUp (Wed-Thu) -> Matching (Fri) ->
  Fighting (Sat) -> Sunday closed. 22 request endpoints: vote, vote_notice,
  vote/request mail,
  sign_up, login_weekly, allowed_alliance, dispatch, dispatch_operator,
  onekey_dispatch (phase > 1), ask/forbid_for_battle, appoint_commander,
  records, get/set_formations, get_show_info, player/alliance_settle,
  player_score, like_mvp, get_history. Natural gates: no alliance 1507 (no
  state/audit, fresh 56 pushes); manager actions R4+ (1508); furnace 16 for
  voting/ask/forbid/one-key (3503). Signs up 1..4 distinct time slots,
  validates fighter/substitute limits and forbidden lists, stores owned-hero
  formations, commander slots, chronological operation records and supports
  settlements. At Fighting start a signed legion whose local account is a
  fighter/substitute enters a **solo NPC-guarded warzone** (`is_bye=false`,
  `match_count=max(real,15)` for the client's matching_need_number check,
  real 94-building / 126-edge / 28-NPC config map, NPC power x0.15 estimated):
  19 request endpoints (enter_warzone, map_info, del_watch, march_move,
  march_rush, march_retreat, march_revive, march_speedup, battle_speedup,
  march_conscription, march_dismiss, quit_warzone, score_rank, apply_for_lord,
  appoint_lord, get_player_info_by_appoint, get_building_battle_report,
  get_building_battle_report_detail, heartbeat) + map/march/building/result
  notifications. One working march per non-empty saved formation spawns at
  base 101 (full 3x100000 soldiers, power = player_power / formations);
  Dijkstra path on triangle_war_edge with per-edge fuel, 180/1200/2400/3600s
  battle stages gate building unlock_stage, NPC battles after `fight_time`
  (center 5s, others 10s), win captures + first-capture extra_goal (center
  50000) + 10% loss, loss kills 60% and auto-revives after 60s, manual revive
  costs 600 food per remaining second, conscription ceil(missing x 0.12)
  food, speedup via 30 real speedup items or 5 diamonds per started minute
  (estimated), battle speedup 5000 diamonds per -1s. Score follows client
  GetScore: capture_goal x floor(held seconds) per owned building + extra
  score. Warzone end settles rank1 alliance reward + rank1 personal reward +
  matching exploit reward row into a `Triangle War Reward` mail, pushes
  `notify_triangle_war_warzone_result` / camp / info / new mail, and archives
  history with score_map + MVP; offline catch-ups (including never-entered
  alliance-only reward and rollover) are handled inside ensure_state/tick.
  A signed legion with no local combatant keeps the config bye flow
  (`Triangle War Bye Reward`, alliance-only mail; no invented rival alliance).
  Natural mail receive routes resources to resources + ledger and items to
  backpack; Monday rollover resets cycle state while keeping formations.
  Login init push `notify_alliance_triangle_war_info` is added for real
  alliances (fresh accounts stay at 56 pushes; qualified truck escort test
  expects 58). 6 cheat endpoints stay 3503 in natural mode; legacy fixtures
  delegate all 22 + 19 handlers to previous handlers.
  `tools/test_natural_triangle_war.py` **130** checks. Details:
  `raporlar/PROJECT_STATUS.md` sections 36-37. Solo assumptions (NPC x0.15,
  10%/60% battle losses, match_count relaxation, deterministic NPC pick
  `bid % rows`, diamond speedup price) are marked estimated; there is no
  rival alliance/player, so only rank1 / group1 rewards are reachable.
- **Frostfire Mine / Frostfire War (MineWar, activity 2417001):**
  `tools/frostfire_war.py` + `tools/frostfire_war_config.json` (generated by
  `tools/gen_frostfire_war_config.py` from 16 `frostfire_war_*` and 6
  `mine_war_*` client tables, `activity_prefab[2417001]`, `systemconfig.world_march`,
  `world_common_def`, `errcode`, Kathy expert 7009 data and 30 speedup items).
  Furnace 16+ daily event day on a 7-day cycle anchored at the server open day
  (`activity_interval_time=7`, estimated cadence), 7 UTC slots
  [2,5,11,14,16,18,21]; sign-up before T-600, battle window T..T+1800 (first
  180s preparation, Smelter unlocks at T+1380, total 30 minutes). 23 request
  endpoints (apply, enter_warzone, map_info, move_city, del_watch, march,
  exit_warzone, player_record, march_recall, march_speedup, march_off_work,
  score_rank, set_prefab, learn_skill, use_skill, center_rank, resource_info,
  search_monster, march_detail_4_player_situation, get_collect_reward,
  building/march_send_map_expression, self_score_rank) + 3 cheat endpoints
  (always 3503 on natural accounts) + 24 notify schemas. 240x240 map with the
  Smelter at (115,115), forbidden zone [109..129]^2, 36 veins (18 Lv1, 12 Lv2,
  6 Lv3 with guards 315k / 1.95M / 18.81M; 8640 / 17280 / 34560 yield at
  8 / 16 / 32 per second; dead drops 4000 / 5000 / 6000), 36 Mine Patrols
  (Lv1/Lv2, 75/150 Frostfire XP, recommend power 315k..106.92M) and 6 Vein
  Outbursts (10000 total per battle, 200/s, 4000 each; marks [590,650,710,
  1190,1250,1310] + 10s omen, 240s lifetime). Marches: 801 pickup (free
  separate queue, no troops, banks score tag 3), 802 patrol attack, 803 vein
  guard fight/collect, 804 Smelter, 805 burst collect; 6 general queues
  (`world_march.march_max`), 1 Smelter, 1 pickup. Real formation validation
  (owned/uninjured heroes, 3 soldier types, capacity 500 + 12000 with skill
  3), deterministic power vs NPC recommendPower (skill 9 +66% while active,
  Kathy 70091 bonus), 300s hero injury (skill 8 -30%), 60s active skill
  cooldown, 240s initial free relocation then 360s cooldown, 5 paid moves
  costing 610104 x1..x5. Collecting freezes speed at start (skill 7 +15%,
  active skill 10 +50% re-bases working marches, Kathy 70092 +6%/level),
  accrues as DoingOrichalcos and banks into score tag 1 on depletion/recall;
  score tags 1..9 match MineWarDefine.ScoreTag. Smelter rank = held seconds
  x1000; settlement adds occupation_rank[1] = 100000 tag 4, mails the
  warzone_day band rank reward (`frostfire_war_gather_rank`, second_type 122),
  mails Kathy 70093/70094 200k-threshold bonus (second_type 373), keeps
  gathering missions claimable until event end (unclaimed completed missions
  are mailed in one aggregate mail at day rollover, second_type 123), archives
  player_record history and pushes `notify_frostfire_war_warzone_result`.
  Skills 1..10 (two branches per slot, thresholds 200/500/900/1500/2300)
  reset with XP at UTC midnight; prefs persist. Login push
  `notify_frostfire_war_player_init` only on event days for natural Furnace
  16+ accounts (fresh Furnace-1 accounts keep the 56-push baseline; the
  Furnace-19 garden test is updated 58->59 for this extra push). Legacy
  (non-natural) states delegate to previous handlers. `test_natural_frostfire_war.py`
  **162** checks PASS; all pushes/responses encode/decode with sproto schemas.
  Details: `raporlar/PROJECT_STATUS.md` section 38. Solo/estimated
  assumptions (event-day anchor, map placement, 4.0 cells/s base speed,
  deterministic battle power, single-player skills 5/6 triggers, Kathy
  percentages) are marked in code/config; no rival Chiefs are invented.
- **SLG 3 League / 3-Team Champion (activity 2980001, type 2980):**
  `tools/slg3_league.py` + `tools/slg3_league_config.json` (generated by
  `tools/gen_slg3_league_config.py` from 11 `slg_3_league_*` tables,
  `slg3_team_champ_process`, `activity_prefab[2980001]`,
  `systemconfig.world_march` and `game_proto_errcode`). 8-day cycle anchored
  at the server open UTC midnight (`activity_prefab` duration
  [86400,172800,86400,86400,126000,133200] = preview 1d, sign-up 2d,
  qualifiers 1d, knockout 1d, finals 35h, display 37h; estimated anchor),
  Furnace 30+ gate. 24 request endpoints (apply, save/swap_formation,
  set/check_manifesto, get_rank, get_match_info, schedule, get_kids,
  get_player_info, like, get/set/check_champion_manifesto,
  get_champion_info, get_match_result, get_battle_result_overview,
  get_battle_report, share_report_detail, get_all_qua_win_reward,
  guess_add/get_info/get_history/cancel, get_task_reward) + 7 cheat
  endpoints (always 3503 on natural accounts) + 6 notify schemas. 63-match
  plan (knockout 8 groups x 7 = ids 1..56; finals ids 57..63), 10 qualifier
  rounds (`qualifiers_start=43200`, 1h cadence, 900s settlement), knockout
  rounds at +10/16/22h, finals at +11/23/35h, pre-war edit lock 60s and
  settlement wait 900s, 10 qualifier victory rewards, 7 personal rank reward
  rows, 5 kingdom rows, 26 war groups, 2 task groups / 70 tasks (types 105
  login days, 120 alliance donate, 137 meat 102 gather, 160 Polar Terror,
  133 speedup minutes), 55 `err_slg_3_league_*` codes. 3 formations x 3
  heroes + 3 soldier types, capacity 500 + 100000 = 100500 (client counts
  scaled proportionally), power = hero (lv*1200+star*10000) + soldier tier
  power, real hero/soldier ownership validation, deterministic 3v3 relay
  battle engine (max 5 rounds, best-of-3 in knockout/finals) with
  `battle_result_overview` and real `battle_report` binary for two-sided
  matches, qualifier win reward aggregate claim, participation/Top64/
  elimination/defeat/champion/rank1 mails (second_type 343/355/344/371/370/
  354/346), guess rules (bet item 700101, min 1 / max 200 per match, 5
  matches, 300s cancel cooldown, odds 2, win/loss mails 341/342) and like
  (limit 3, reward 100003 x1, cannot like self 40976). Store 2601 opens
  from sign-up start to display end for Furnace 30+ with its 16 real goods
  and resets buy counters each season. Single real account policy: no rival
  Chiefs/NPC players are invented; the applied player advances through the
  real bracket by walkovers (forfeit after 3 no-formation losses in
  qualifiers, or no formation in knockout/finals), so guess panels stay
  empty and the local champion cannot like itself under the real rules;
  kingdom ranking reward is not mailed (needs multi-kingdom conditions).
  Solo/estimated assumptions (cycle anchor, battle power/model, qualifier
  point rates, loss rate interpretation, cancel cooldown, manifesto word
  filter) are marked in code/config. `test_natural_slg3_league.py` **114**
  checks PASS; all pushes/responses encode/decode with sproto schemas.
  Details: `raporlar/PROJECT_STATUS.md` section 39.
- **Reports (Turkish):** `raporlar/` contains `README.md` (index),
  `PROJECT_STATUS.md` (completed/remaining work, tests, risks) and
  `DURUM_RAPORU.md` (analysis + status report).
- **No dependencies:** Python standard library only.

---

## Requirements

| Requirement | Description |
|---|---|
| **Python 3.10+** | Tested with 3.12. No extra `pip` packages needed. |
| **Server files** | `tools/` and `research/` folders must be kept in the same layout. |
| **Network** | The phone/emulator must be able to reach this server over TCP. |
| **Client redirect** | The original client's traffic must be redirected to this server (see below). |

If Windows Firewall asks for permission for Python on first run, click **Allow**.

---

## Installation and Running

### Windows

```bat
start.bat
```

or directly:

```powershell
python tools\mock_server.py --host 0.0.0.0 --port 30101
```

### Linux / macOS

```bash
chmod +x start.sh
./start.sh
```

or directly:

```bash
python3 tools/mock_server.py --host 0.0.0.0 --port 30101
```

On a successful start the console shows:

```
[server] listening on 0.0.0.0:30101 crypt=mirror
```

- `--host 0.0.0.0` → listens on all network interfaces so your phone or another
  device can connect. If you only test from the same computer, the default
  `127.0.0.1` is enough.
- `--port 30101` → must match the client redirect port (default 19401).

### Command-Line Options

| Option | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Network interface to listen on. |
| `--port` | `19401` | TCP port. |
| `--crypt` | `mirror` | Response/push encryption: `mirror`, `plain`, `xor`, `rc4`. |
| `--state` | `tools/mock_state.json` | Persistent state JSON path (SQLite companion `.db` file). Empty = memory only. |
| `--fresh-state` | off | Deletes the state JSON file before starting. |
| `--midgame-start` | off | Uses the legacy Furnace-22 fixture (legacy test compatibility); the default is the natural Furnace 1 start. |
| `--secret-key` | `WOS_MOCK_SECRET!` | `loginauth` session key (text or hex). |
| `--init-delay` | `0.35` | Delay between the login push package and the `req_loaddata` response. |
| `--no-init-pushes` | off | Does not send the login push package (legacy behavior; for tests). |
| `--no-push-base-info` | off | Disables the `notify_base_info` push after `req_loaddata`. |

### Environment Variables

| Variable | Default | Description |
|---|---|---|
| `WOS_STATE` | `tools/mock_state.json` | State path used when `--state` is not given. |
| `WOS_DB` | `1` | When `0`, SQLite is disabled and only JSON is used. |
| `WOS_DB_PATH` | same name as state, `.db` | SQLite file path. |
| `WOS_BACKUP_DIR` | `<state_dir>/backups_auto` | Automatic backup folder. |
| `WOS_BACKUP_INTERVAL` | `600` | Automatic backup interval (seconds). |
| `WOS_BACKUP_KEEP` | `30` | Number of backups to keep. |
| `WOS_BUILD_TIME_SCALE` | `0.01` | Build/research duration scale. |
| `WOS_BUILD_TIME_CAP` | `300` | Build/research maximum duration cap (seconds). |
| `WOS_SOLDIER_INIT` | `1` | When `0`, soldier/barracks pushes are not sent at login. |

---

## File Structure

```
WOS-Private-Server/
├─ tools/
│  ├─ mock_server.py                # TCP server, protocol, login pushes, CLI, tick chain
│  ├─ pysproto.py                   # Sproto encode/decode + sproto_pack + XOR/RC4
│  ├─ game_state.py / game_db.py    # Persistent state (SQLite + JSON mirror), ledger/audit/request_log
│  ├─ live_state.py                 # Init push package and state -> payload conversions
│  ├─ features.py                   # City, research, heroes, army, alliance, mail, etc.
│  ├─ features_more.py              # Event/reward families (939 protos, stateful engine)
│  ├─ features_live.py              # Queues, world map, march, Sunfire, arena, shop
│  ├─ features_gameplay.py          # Teleports, online reward, pets, item usage, suggestion box
│  ├─ features_war.py               # SvS, Supremacy/Capital War base, event states
│  ├─ capital_war.py                # Capital War presidency: skills/gifts/offices/election (config-driven)
│  ├─ supremacy.py                  # Supremacy War: guess/feast/gift/shop/battlefield
│  ├─ arsenal_war.py / arsenal_league.py / arsenal_battle.py / arsenal_battlefield_config.py
│  ├─ alliance_*.py, daily.py, economy.py, experts.py, explore.py, hero*.py,
│  │  heroes.py, homeland.py, hospital.py, labyrinth.py, pets.py, pet_adventure.py,
│  │  radar.py, research.py, travel.py, travel_achievements.py, vip.py, arena.py,
│  │  legacy_cleanup.py, alliance_chests.py
│  ├─ refine_science.py             # Firecrystal/Spar + Refine Science trees (shared queue)
│  ├─ refine_science_config.json    # 30+69 techs, 264+1662 levels, rules
│  ├─ spar_purify.py                # Crystal Refining Lab 336: purify / super purify
│  ├─ spar_purify_config.json       # 9 daily tiers, 5 weekly brackets, gates
│  ├─ spar_laboratory.py            # Spar Laboratory activity 2602001..2602004
│  ├─ spar_laboratory_config.json   # 4 phases: quests, gifts, exchanges, schedule
│  ├─ fire_crystal_leak.py          # FireCrystalLeak (Flame and Fangs) 2705001
│  ├─ fire_crystal_leak_config.json # 8 tables, 76 store rows, type-11 pool, schedule
│  ├─ firecrystal_week.py           # Firecrystal Science Week tasks 30311-30315
│  ├─ firecrystal_week_config.json  # 4 groups, 9 tasks, 36 rewards, 16 chests
│  ├─ polar_expedition.py           # Polar Expedition / Journey of Light 2937001
│  ├─ polar_expedition_config.json  # 4 teams, chests, drops, milestones, schedule
│  ├─ truck_escort.py               # Tundra Trade Route / Truck Escort 2426001
│  ├─ truck_escort_config.json      # qualities, rewards, drops, 820 routes, errors
│  ├─ mobilization.py               # Alliance Mobilization 2300001
│  ├─ mobilization_config.json      # 2310 tasks, 456 milestones, ranks, shop/drop tables
│  ├─ brawl_war.py                  # Brawl War / Wild Brawl 2438001
│  ├─ brawl_war_config.json         # 4 buildings, 4 airdrop items, 14 tasks, 28 achievements, store 2401
│  ├─ fortune_card.py               # Mia's Fortune / Divination Room 2703001
│  ├─ fortune_card_config.json      # 28 wishes, 190 stage pool rows, 70 position rows, tickets, gift, boxes
│  ├─ lords_equipment.py            # Chief Gear & Chief Charm (lords equipment / gems)
│  ├─ lords_equipment_config.json   # 906 gear + 228 gem rows, next chains, day gates, costs
│  ├─ fort_war.py                   # Fortress / Fort War (PivotFight, alliance stronghold season)
│  ├─ fort_war_config.json          # 16 forts, 304 buildings, 25 goals, 2432 special rewards, drops
│  ├─ triangle_war.py               # Triangle War / Strongest Kingdom 2920001 (activity + solo warzone)
│  ├─ frostfire_war.py             # Frostfire Mine / Frostfire War (MineWar 2417001)
│  ├─ slg3_league.py             # SLG 3 League / 3-Team Champion 2980001
│  ├─ triangle_war_config.json      # vote/signup rules, rewards, 94 buildings, 126 edges, NPCs, 30 speedups
│  ├─ gen_refine_science_config.py  # crystal sciences config generator (client chunks)
│  ├─ gen_spar_purify_config.py     # spar purify config generator
│  ├─ gen_spar_laboratory_config.py # spar laboratory config generator
│  ├─ gen_fire_crystal_leak_config.py # firecrystal leak config generator
│  ├─ gen_firecrystal_week_config.py # firecrystal week config generator
│  ├─ gen_polar_expedition_config.py # polar expedition config generator
│  ├─ gen_truck_escort_config.py    # truck escort config generator
│  ├─ gen_brawl_war_config.py       # brawl war config generator (client chunks)
│  ├─ gen_fortune_card_config.py    # fortune card config generator (client chunks)
│  ├─ gen_lords_equipment_config.py # chief gear/gem config generator (client chunks)
│  ├─ gen_fort_war_config.py        # fortress / fort war config generator (client chunks)
│  ├─ gen_triangle_war_config.py    # triangle war / strongest kingdom config generator
│  ├─ gen_frostfire_war_config.py   # frostfire war / mine war config generator
│  ├─ gen_slg3_league_config.py     # slg3 league / 3-team champion config generator
│  ├─ gen_shop_sp_fields.py         # store_item_sp_conf count/refresh_condition patch
│  ├─ *_config.json / build_levels.json / hero_skills.json / mock_guides.json /
│  │  shop_catalog.json / hero_recruit_data.json / troops_config.json
│  └─ (created at runtime) mock_state.json, mock_state.db, backups_auto/
├─ research/
│  ├─ game_proto_game_proto_c2s.txt # Client -> server sproto schema
│  ├─ game_proto_game_proto_s2c.txt # Server -> client sproto schema
│  └─ endpoints_catalog.json        # Endpoint catalog (generic handlers)
├─ raporlar/
│  ├─ README.md                     # Reports index (Turkish)
│  ├─ PROJECT_STATUS.md             # Completed/remaining work, tests, roadmap
│  └─ DURUM_RAPORU.md               # Analysis and status report
├─ start.bat / start.sh
├─ requirements.txt
├─ LICENSE (Apache-2.0)
└─ README.md
```

Runtime files (`tools/mock_state.json`, `tools/mock_state.db*`,
`tools/backups_auto/`, `tools/fresh_state*.json`, `__pycache__/`) are excluded
by `.gitignore`.

---

## State Management

- Progress lives in `tools/mock_state.json` + `tools/mock_state.db`; they are
  created automatically on first save.
- **Full reset:** stop the server and delete `tools/mock_state.json`,
  `tools/mock_state.db`, `tools/mock_state.db-wal`, `tools/mock_state.db-shm`
  (or pass a new file with `--state C:\path\new.json`). Deleting only the JSON is
  not enough; the SQLite snapshot restores it.
- Different state file: `--state C:\path\state.json`
- While the server is stopped the JSON can be edited by hand; if the JSON is
  newer it is imported into SQLite on startup.
- Audit: `request_log`, `audit_log`, `resource_ledger` tables inside
  `tools/mock_state.db`; resource spends/rewards are tracked with a reason and
  ref.

---

## Redirecting the Game Client

This server works by redirecting the connection to the official server address
to your own computer. Since the original client determines the target address
internally, a simple TCP redirect (NAT) on the device side is enough:

1. The phone and the computer should be on the same Wi-Fi network.
2. Find your computer's local IP (e.g. `192.168.1.107`).
3. Start the server on all interfaces with the port you redirect:
   `python tools\mock_server.py --host 0.0.0.0 --port 30101`
4. Redirect the client's port to your computer. Example used on a rooted Android
   device (run inside the device's own NAT table):

   ```sh
   iptables -t nat -A OUTPUT -p tcp --dport 30101 -j DNAT --to-destination 192.168.1.107:30101
   ```

   (The same redirect can be done on Windows/emulators with a port proxy or
   virtual network settings.)
5. Open the game; the connection lands on the server on your computer. You will
   see `accepted ...`, `loginauth ...`, `RESPONSE req_loaddata ...` lines in the
   console.

> A game update may change the protocol schema; this server is built for the
> **1.35.46** client.

---

## Troubleshooting

| Symptom | Solution |
|---|---|
| `Address already in use` | Stop the process using the same port, or choose another port with `--port`. |
| Cannot connect from phone | Make sure you use `--host 0.0.0.0`, the firewall allows it, and the devices are on the same network. |
| Missing module / `FileNotFoundError` | Make sure `tools/` and `research/` are copied completely; run the server from the repository root. |
| Progress is not saved | Make sure the state folder is writable. |
| Clean start after a broken attempt | Stop the server and delete `tools/mock_state.json` + `tools/mock_state.db*` (see State Management). |
| Blank UI / stuck after login | Check the Python error in the console and `err.log`; if the state file is incompatible with the new version, do a clean start. |

---

## Legal Notice

- This project is **unofficial**; it is not affiliated with or endorsed by
  Century Games or any of its affiliates.
- All game names, protocol schemas, in-game configs/data and related materials
  belong to their respective owners.
- The code and data in this repository are provided for **educational, security
  research and personal testing** purposes only. Commercial use or abuse in
  online services is not intended.
- Any liability arising from use rests with the user.

---
---

[English](#whiteout-survival-private-server-13546) | **Türkçe**

# Whiteout Survival Özel Sunucu (1.35.46)

Whiteout Survival **1.35.46** istemcisinin konuştuğu TCP/sproto protokolünü
uygulayan, gerçek mobil istemcinin bağlanabildiği **özel (private) oyun sunucusu**.
Mock yanıtlar yerine client config tabloları + kalıcı state + SQLite kayıt/denetim
katmanı ile çalışır.

> **Not:** Bu proje resmi değildir; Century Games ile hiçbir bağlantısı yoktur.
> Eğitim, araştırma ve kişisel test amaçlıdır. Ayrıntılar için
> [Yasal Uyarı](#yasal-uyarı) bölümüne bakın.

---

## Özellikler

- **Gerçek protokol:** TCP üzerinden 2 baytlık uzunluk öneki + sproto paketleme,
  XOR (tip 1) ve RC4 (tip 2) şifreleme, `loginauth` oturum anahtarı, 56 parçalı
  giriş push paketi (`notify_reward_info` + `notify_sevensign_info` dahil; Daybreak
  Island açıldığında Garden Guide/Sign push'larıyla 58).
- **Kalıcı state:** Birincil kayıt SQLite (`tools/mock_state.db`, WAL) + atomik
  JSON aynası (`tools/mock_state.json`). Kaynak değişimleri `resource_ledger`,
  önemli işlemler `audit_log`, tüm istekler `request_log` tablolarına yazılır.
  Aynı `(tag, session)` isteği tekrar gönderilirse önbellekten yanıtlanır
  (çift ödül engeli).
- **Şehir / ekonomi:** Fırın, binalar, üretim ve offline birikim, mutfak,
  araştırma ağacı, inşaat/araştırma kuyrukları, hızlandırma, eşya kullanımı.
- **Kahramanlar:** Çağırma, seviye, yıldız, yetenekler, ekipman (kahraman +
  şef), demirci/usta işçilik, kahraman eğitim kampı.
- **Ordu / hastane:** T1–T12 asker eğitimi, terhis, revir (yara, iyileştirme
  süresi/elmas, Supremacy Champions' Eve healing buff entegrasyonu), hazır birlik.
- **Dünya haritası:** Kaynak toplama, yabani hayvan/şehir/kale saldırıları,
  gözetleme, yürüyüş (march) yaşam döngüsü, Sunfire Kalesi ve Capital War.
- **Capital War (Başkanlık):** Krallık adı/bayrak/tebliğ, başkan ödülü, ihsan
  (hediye) limitleri, 5 tip başkan yeteneği (buff, savaş yasağı, şehir taşıma,
  şehir arama, haraç) + randevu kuyruğu, ofis atama/azil/sıra/başvuru/buff,
  seçim ve watch push'ları — client config (`capital_war_*`, `capital_flag`,
  `systemconfig.capital_war`) tabanlı.
- **İttifak:** Kurma/katılma, yardım, bilim, tesisler, sandıklar, tuzak, ittifak
  teknolojisi, Alliance Duel, Alliance Showdown.
- **Etkinlikler / savaşlar:** Supremacy War (guess, feast, king gift, shop,
  Champions' Eve, savaş alanı uçları), Arsenal War & Arsenal League (bina,
  occupy, embassy, clinic, wall, workshop, spectator), The Labyrinth (relic
  adventure), Daybreak Island (homeland), Tundra/Frontier Trek (travel),
  Radar/Lighthouse, VIP, evcil hayvanlar, uzmanlar, arena, Polar Expedition,
  Tundra Trade Route / Truck Escort, Alliance Mobilization, Brawl War / Wild
  Brawl, Mia's Fortune / Divination Room, Başkomutan Ekipmanı / Tılsımı
  (Chief Gear & Chief Charm), Fortress / Fort War (PivotFight ittifak kale sezonu),
  Triangle War / Strongest Kingdom (activity 2920001 aktivite + solo NPC
  savaş alanı harita katmanı), Frostfire Mine / Frostfire War (MineWar
  2417001; 23 uç + solo harita/toplama/Smelter/skiller/Kathy uzmanı),
  SLG 3 League / 3-Team Champion (activity 2980001; 24 uç + 8 günlük
  bracket/eleme, 3v3 röle motoru, görevler, guess/like, mağaza 2601),
  Arena SLG cross-server (`arena_type=4`, `cross_groupid=1`; client
  `IsOpenCrossArena` takvimi, rank_type 3/4 listeleri, rank<=500 cross sezon
  postası), regular explore Arena cross-server (`arena_type=2`, günlük
  rank_type 1/3 + sezon rank_type 2/4 posta settlement'ı, mode geçişi),
  Infinite Box (activity 2510001, 16 ödül grubu × 31 sipariş ücretsiz/ücretli
  zincir, grup seçimi, audit/ledger, 28 günlük estimated döngü), Red Packet /
  Lucky Pouch (8 gerçek protokol, 25 config satırı, gönderen bonusu, havuz
  bölme, günlük limitler, ittifak/dünya kanalı), Lost Treasurebox /
  FiveDaysRecharge (tip 2706, 7 sunucu-gün grubu, 5 günlük paket, grand ödül
  seçim havuzu, günlük ücretsiz drop 800601, reissue postası) ve Balloon /
  Dead Shot (activity 2965001, kalıcı 12 hedefli board, 5 grup × 14 günlük
  giriş döngüsü, Free/Normal/Boss sahneleri, ağırlıklı sandık drop'ları,
  exchange kademeleri), Souvenir / Birthday Card (20 backpack kartı, kart
  başına 3 tek seferlik ödül kutusu, doğum günü dilek kayıtları), araştırma
  tabanlı troop_limit (3014/3037/3057/3080/3100/3123, buff 10506), Duck
  Market / Wander Theater (activity 2953001, 7/8 kat, gacha/koruma/yıldız,
  21 kademe, günlük görevler), Hunt Treasure / Icebound Amazing — Frosty
  Fortune (activity 2415001, 9 sandıklı tahta, 57 lottery satırı, 10 eşik,
  gerçek winner feed), Frozen Soil Pass / Treasure Hunt Drill (activity
  2416001, ücretsiz/ücretli pass, 620115 veren 6 gerçek görev, 714 puan,
  her 500 puanda ek ödül) ve FrozenExchange / Emporium of Enigma (activity
  2702003, 21 versiyon, 313 ürün satırı, 620116 harcama, kalan dönüşüm
  maili 10116) ve Tundra Album / Puzzle (kalıcı koleksiyon: 16 tema, 144
  sahne, 2211 fragment, 68 kutu + Master, 95 albüm basamağı, 844 görev,
  mağaza 230101, 13 handler + 10 notify, ittifak fragment exchange).
- **Doğal yeni oyuncu (Fırın 1):** Yeni/boş state'te yalnızca `build_Initialize`
  başlangıç binaları (301/308/309/332), `systemconfig.init_item` kaynak/çantaları,
  4 rehber survivor (2 yatak) ve 1 başlangıç kahramanı (50006) ile başlar; eski
  Fırın-22 fixture için `--midgame-start` kullanılır.
- **Mobilya:** `furnitureinfo` + `build<bid>` limitleriyle gerçek maliyetli
  `req_create_furniture` / `req_upgrade_furniture` (215 mobilya, 2195 seviye).
- **Doğal ittifak:** `systemconfig.alliance` kuralları (Fırın 7 katılım, Fırın 10
  ücretsiz kurma, öncesi 400 elmas), başvuru/ayarlar/isim-abbr ücretleri, NPC'siz
  gerçek üye state'i.
- **Kahraman:** Client `hero_level.need_center_lv` Fırın limitleri, Hero EXP (107)
  tüketimi, gerçek shard maliyetli `req_recruit_hero`, 5 ücretsiz + ilk epik
  ücretsiz hero search.
- **Erken oyun döngüsü:** Keşif + hang-up, survivor atama/çalışma doğrulaması,
  hammadde üretimi, kışla eğitimi, araştırma, günlük görevler, config tabanlı
  online ödül, Fırın 7 sonrası asker rezervli dünya march/gather ve item maliyetli
  teleportlar.
- **Doğal güvenlik:** Doğal hesapta `req_cheat_*` / `*_cheat_*` ve generic
  `features_more` mock-event uçları 3503; pet (Fırın 18 + gün 25), hero training
  (Fırın 13), Daybreak Island (Fırın 19) ve Supremacy ödülleri kilit/şart kontrollü.
- **7 günlük giriş:** `req_getaward_byday` / `req_seven_sign_one_click_award`
  client `sevendays_sign_in` ödülleriyle (101×500, 50012×1, ...), `notify_sevensign_info`
  push'u ile.
- **Daybreak Island & Garden:** Fırın 19'da ada açılışı; `garden_guide` 3 aşama ×
  24 saat ve 7 günlük Home Sign (7031/7025/7016 warehouse parçaları, 118 kaynağı
  ledger ile), tek/çoklu/tek-tık toplama, süre sonu ve çift talep kontrolleri.
- **Doğal etkinlik sezonları:** Supremacy War, Arsenal League/War ve Alliance
  Duel/Showdown döngüleri doğal hesapta açılış günü yerel gece yarısına çapalıdır
  (haftalık / Arsenal League 21 gün); legacy `--midgame-start` sabit gün çapalarını korur.
- **Doğal guide/tutorial:** Yeni hesap `notify_guide_init` ile boş başlar; 
  `req_guide_set_step` 137 guide'ın gerçek max adımlarına göre +1 ilerleme, idempotent
  tekrar, audit ve restart kalıcılığı sağlar; `req_guide_come_survivor` (3 seçenek,
  gerçek yatak 308/102 şartı, sağlıklı/hasta survivor push'u) ve `req_guide_dead_survivor`
  (Plot_StoryLine step 8) gerçek client `guide.survivor` config'iyle çalışır.
- **Erken Snowstorm rehberi:** Client `snowstorm_comming` iki dalga (SnowStormFirst
  guide step 1 → 3600s countdown; Fırın 6 → 86400s), `snowstrom_task` görevleri
  (Fırın 5/8 + wood/coal stoğu), `notify_snow_guide_info` / `notify_update_snowquest` /
  `notify_snow_end`, `req_get_snow_guide_reward` gerçek ödüller, fail ve otomatik
  başarı akışı; SQLite/JSON kalıcı + audit. Etkinlik başladıktan sonra login init
  paketine `notify_snow_guide_info` eklenir (56 → 57).
- **Modül açılışları:** Client `unlock_module_config` 45 modül satırı; `req_unlock_module`
  koşulları (Fırın, bina, guide adımı, sunucu açılış günü) sunucu state'inden doğrulanır,
  `unlocked_modules` kalıcı saklanır, `module_unlock` audit yazılır ve `notify_unlock_module_info`
  yalnız kayıtlı açılış varsa login paketine eklenir. `BattleFieldDay` koşulu 1 tabanlı
  sunucu açılış günüdür (UTC gece yarısı çapası); Expert/ExpertTravel (gün 114 + F25),
  FirecrystalScience (F35 + gün 225), RefineScience (F35 + gün 701) gibi modüller bu
  takvimle açılır.
- **Arena açılışı:** Doğal hesapta Arena, Fırın 8'de inşa edilebilen Arena binası (326)
  tamamlanınca açılır (`Guide_Arena_Build_1` / `build_levels 326`). Bina yokken tüm düzenli
  `req_arena_*` istekleri 3503 döner ve arena state'ine dokunmaz. Legacy fixture'da Arena
  serbesttir.
- **Arena explore cross-server + rank ödülleri:** SLG günü (64) öncesi doğal düzenli Arena
  client `ArenaCtrl.IsOpenCrossArena()` takvimini izler (`cross_server_open_time=30`,
  sonraki Pazartesi 00:00 UTC; açılış Cumartesi/Pazar haftası +1 hafta): önce
  `arena_type=1/cross_groupid=0` local explore, sonra `arena_type=2/cross_groupid=1`
  cross-server explore; `notify_arena_init`, `notify_arena_info_update` ve
  `req_arena_rank_range` eşleşen modu döner. Sıra listeleri client helper'ına uyar: local
  günlük `rank_type 1` + sezon `rank_type 2`; cross günlük `rank_type 3` + sezon
  `rank_type 4`. Doğal UTC günlük settlement önceki günün günlük satırını postalar
  (`Arena Daily Reward`, 101/109 kaynak + item, +3 gün deadline, `day_rank_remain=3`
  backfill sınırı); Pazartesi 00:00 UTC sezon settlement sezon satırını postalar
  (`Arena Season Reward`, +1 hafta deadline, `week_rank_remain=1` sınırı); cross sezon
  postası yalnız rank <= 500 (`cross_server_mail_rank`, estimated), üstü postasız arşiv.
  Skor/robot/oyuncu/rakipler haftalık sıfırlanır, rapor/defence korunur,
  `season_history`/`daily_history` + `arena_daily_settle`/`arena_season_settle`/
  `arena_mode_switch` audit'leri yazılır; Arena binası 326 yokken ödül birikmez (ilk
  açılışta baseline sıfırlanır); legacy fixture değişmez.
  `test_natural_arena_explore_cross.py` **45**.
- **Arena SLG (expedition arena):** Client `arena_slg_system_config[1].open_limit = [11, 64]`
  → `BattleFieldDay` (UTC tabanlı sunucu açılış günü) >= 64. Doğal hesapta kapı öncesi
  `notify_arena_slg_init` kapalı gelir (`arena_type=1`, sıfır base), 12 `req_arena_slg_*`
  3503 döner, state/audit oluşmaz; gün 64'te client cross-server formülü
  `ArenaCtrl.IsOpenCrossArena()` (`GetSeasonEndTime` sonraki Pazartesi 00:00 UTC, açılış
  Cumartesi/Pazar haftası +1 hafta) `systemconfig.arena.cross_server_open_time=30` koşulunu
  her zaman sağladığı için **cross-server SLG `arena_type=4` / `cross_groupid=1`** ile açılır
  (tek gerçek krallık grubu; 3/0 local yalnız config fallback). Doğal `notify_arena_init`
  aynı `arena_type`/`cross_groupid` değerlerini taşır; mod değişiminde tek kez
  `notify_arena_info_update` + `notify_arena_slg_init` push edilir, `mode_history` ve
  `arena_slg_mode_switch` audit'i yazılır. 141 gerçek robot config'i (5 fight kademesi),
  3 front + 2 back eşleştirme, formation doğrulaması (recruited hero + idle asker +
  `troop_limit=500`), sıfır toplamlı ELO (K=20), `arena_explore_award` ödülleri, 5 ücretsiz
  + 100..800 elmasla challenge, 3 ücretsiz + 5..50 elmasla refresh (2s aralık), günlük ödül
  (5 challenge → `[109,100]+[560000,1]`), rank/rapor/battle_report, ledger/audit/restart
  kalıcılığı. Sıra listeleri client helper'ına uyar: cross günlük `rank_type 3` (9 satır) +
  sezon `rank_type 4` (16); local günlük `rank_type 1` (9) + sezon `rank_type 4`. Haftalık
  sezon settlement: Pazartesi 00:00 UTC devrinde önceki sıra hesaplanır,
  `arena_explore_ranking_award` rank_type 4 ödülü (16 sıra bandı; gerçek kaynaklar 101/109 +
  item 302505/560011/500220/500200; doğal `req_mail_receive` kaynak id'lerini kaynak+ledger'a
  yazar) posta ile verilir; skor/robot skorları/oyuncular/rakipler/raporlar/günlük sayaçlar
  sıfırlanır, `season_history` ve `arena_slg_season_settle` audit'i yazılır;
  `notify_new_mail_syn` tick'te push edilir. Cross modda yalnız rank <=
  `cross_server_mail_rank` (500, estimated sunucu sınırı) ödül postası alır; üst sıralar
  postasız arşivlenir. Tek sunucu sınırı: sahte rakip krallık/oyuncu üretilmez; regular
  explore cross-server (`arena_type=2`) yukarıdaki düzenli Arena modülüyle (bölüm 41)
  yönetilir.
- **Infinite Box (activity 2510001, tip 2510):** `tools/infinite_box.py` +
  `tools/infinite_box_config.json` (`tools/gen_infinite_box_config.py`):
  client `activity_prefab[2510001]` 48s süre; `infinite_box_main` 18 satır
  (6 sunucu-gün grubu × 3 Fırın bandı 0-21/22-29/30+) → 16 ödül grubu (çift);
  `infinite_box_gift` 496 satır (16 grup × 31 sipariş, `FPFFP...` deseni: 21
  ücretsiz + 10 ücretli; 2,5,8,11,14,17,20,23,26,29; gerçek item ödülleri;
  grup 1/2 farkı 500220 vs 500240); `infinite_box_recharge` 160 satır
  recharge_idx→payment_id; hatalar 9901..9906. `get_reward` mevcut ücretsiz
  siparişi verir (ücretli 9902, config yok 9901, çift ödül yok), kaynak
  ledger + backpack, `cur_order++`, audit, `notify_infinite_box_info` +
  resource/backpack push; `change_group` çift içi doğrulama (9905) ve sadece
  ilk talepten önce (9906). 28 günlük estimated döngü (sunucu açılış UTC gece
  yarısı; sunucu günü 3-4'te 48s pencere); login aktif pencerede read-only
  `notify_infinite_box_info` (gün 1'de 56 push); tick yeni döngüde arşiv/sıfırlama
  + `notify_infinite_box_prepared`. Ücretli siparişler gerçek para ödeme akışına
  bağlı (client protokolü/ödeme sağlayıcısı yok, doğal oyunda açılmaz; iç
  `apply_paid_order` hook'u testlerle doğrulandı, sahte satın alma yok);
  `test_natural_infinite_box.py` **35**.
- **Red Packet / Lucky Pouch (8 gerçek client protokolü):**
  `tools/red_packet.py` + `tools/red_packet_config.json`
  (`tools/gen_red_packet_config.py`): `red_packet_config` (28 karakter metin,
  1s refresh cooldown, 7 gün `save_time`, günlük alma limitleri `gift_limit`
  Normal 10 / Vvip 200 / Furnace 5 / Birthday 10 / VipMonthly 10,
  `collect_limit [1,10]` = dünya kanalı için Fırın 10), 25 `red_packet_reward`
  satırı (tip 1 Normal, 2 Vvip, 3 Furnace ×20, 4 Birthday ×2, 5 VipMonthly;
  ör. satır 1 item 620209 havuz 20000/10 hak [500,5000] 24s world açık;
  satır 3 620262 5000/10 [50,1250] world kapalı; satır 22 620285
  20000/20 [200,2000]; satır 24 620303 20000/10 [500,5000]), `use_type=39`
  25 item `result_condition[1]`→config 1..25, 15 chat, 12 desc satırı,
  hatalar 16871..16888 + 51/52. Handler'lar: `check_content` (16871 uzunluk /
  16872 kontrol karakteri), `send` (ittifak 16873, config 16875, item 51,
  dünya yasak 16883; 1 item tüketir, `index` + opsiyonel `world_index` alias
  ile paket kaydeder, gönderene `single_reward_limit` içinde günlük limite
  sayılmayan doğrudan bonus verir, ledger `red_packet_sender_reward`, audit,
  backpack/resource/user_info push), `refresh` (kanal başına cooldown 16877,
  tip filtresi, aid, user_info push), `get_brief`, `get_detail`
  (`info: [{uid, info:[amount, ts]}]`), `exist` ve `get` (kendi 16887, süre
  16880, bitmiş 16881, tekrar 16879, günlük limit 16876, dünya Fırın<10 3503,
  yanlış aid 16882; pay `single_reward_limit` içinde, son hak kalanı alır ve
  toplam `reward` olur; ledger `red_packet_get`, audit, resource/user_info
  push, bitişte `notify_red_packet_get_finish`). `tick` UTC gece yarısı
  günlük sayaç sıfırlama, expiry işareti ve 7 gün sonra `history` arşivi
  (`red_packet_archive` audit). `req_use_item` guard red packet item'ını
  jenerik sandık gibi açmak yerine 52 döner; legacy fixture `features_more`'a
  delege eder; login push 56 kalır. `test_natural_red_packet.py` **47**.
  Dürüst sınırlar: gönderen kendi paketini alamaz (16887; inbound claim yolu
  başka uid'li test fixture'ı ile doğrulanır, canlı sahte NPC paketi yok),
  `guarant`/`original` "Bonus Lucky Pouches %50" formülü çözülüp bağlanmadı,
  `limit_send_world=0` iken dünya paylaşımı deterministik, küfür filtresi
  client config'inde tablo değil (yalnız uzunluk + kontrol karakteri).
- **Lost Treasurebox / FiveDaysRecharge (activity tip 2706):**
  `tools/lost_treasurebox.py` + `tools/lost_treasurebox_config.json`
  (`tools/gen_lost_treasurebox_config.py`): activity_prefab 2706001 (6 gün,
  518400s) / 2706002 (7 gün, 604800s); 7 grup 8..14 sunucu-günü koşulları
  (grup 8 fallback; 9 gün 1-69, 10 70-154, 11 155-224, 12 225-322, 13
  323-448, 14 449+; grup pencere başında sabit); 14×5 `daily_gift_unlock`
  paket id (grup 9 `4011841..4011881`); 35 gerçek paket `payment_id=110499`
  (4.99 USD, 499 cent, `com.gof.whiteoutsurvival.gem05`) gerçek
  `gift_reward`; 7 `grand_prix` seçim havuzu (`reward`, `reissue_reward`=ilk
  çift, `order_1==order_2`); systemconfig `mail_id=10079`/`day_gift=800601`;
  drop 800601 10 ağırlıklı giriş (toplam 10000, son `100002x5`); hatalar
  10501/10502/10503. Handler'lar: `req_lost_treasure_get_daily_reward` (açık
  pencerede UTC günü 1 kez, ağırlıklı drop `experts._grant_pairs`, ledger
  `lost_treasurebox_daily_reward`, audit, backpack+info push, tekrar 10501),
  `req_lost_treasure_set_grand_idx` (grup havuzunda değilse 10502, grand
  alınmışsa 10501, audit + info push), `req_lost_treasure_get_grand_reward`
  (geçersiz item 10502, 5 paket şartı 10503, zaten alınmışsa 10501; yalnız
  seçilen `[item,count]` çiftini ledger `lost_treasurebox_grand_reward` ile
  verir, receive/select günceller, audit). İç `apply_purchase(st, gift_id, ...)`
  aktivite/grup/sekme günü/payment/kopya doğrular, paketin `gift_reward`'ını
  ledger `lost_treasurebox_purchase` ile verir, audit yazar;
  `purchase_pushes` → `notify_lost_treasure_purchase` + resource/backpack/info
  push'ları; client request'i DEĞİLDİR (satın alma protokolü yok, sahte
  satın alma yapılmaz). `tick` `end_ts` sonrası arşivler; 5 paket alınıp grand
  alınmadıysa tek `reissue_reward` postası (şablon 10079, `notify_new_mail_syn`)
  oluşturur (kısmi alımda/ikinci tick'te yok). `init_pushes` tahmini 28 günlük
  çevrim penceresinde (cycle_start+7 gün, sunucu günü 8) read-only
  `notify_lost_treasure_info` ekler (gün 1'de 56 push). `test_natural_lost_treasurebox.py`
  **44**. Dürüst sınırlar: 28 günlük çevrim + 7 gün offset ve reissue semantiği
  estimated; grup 8 / 6 günlük 2706001 gün aralığı gruplarınca kapsanmayan
  fallback; premium paketler gerçek para/ödeme sağlayıcısı gerektirir, doğal
  solo günlük ücretsiz ödül + grand seçimi yapabilir, grand alma iç hook ile
  paketler işaretlenmeden 10503 döner.
- **Balloon / Dead Shot (activity 2965001, tip 2965):**
  `tools/balloon.py` + `tools/balloon_config.json`
  (`tools/gen_balloon_config.py`): kalıcı activity_prefab (`duration=863913600`),
  5 `balloon_conf` grubu (`sign_time=1209600` 14 gün, `num=4`,
  `chest_level=4`, `num_super=9999`, `chest_level_super=4`,
  `times_if_infinite`), 6 `balloon_point` satırı (1 Key, 2 Up, 3..6 Add +1),
  3 `balloon_stage_type` maliyeti (Free 0, Normal 1, Boss 5 × `700050`),
  5 grup × 12 gün `balloon_daily_sign` (gerçek ödüller; gün 1 `700050x1`,
  gün 6 `115x300`, gün 7 `700050+500220`, gün 12 `700050x2+500240+510001`),
  20 `balloon_reward` satırı → drop `1001001..1005004`, 250 ağırlıklı
  `balloon_drop` girişi (drop başına toplam 10000; seviye 1..4 süper ağırlık
  %6/%13.5/%29/%62.5), 20 `balloon_extra_reward` exchange eşiği 5..1000
  (240/300 default `600047x2`), `systemconfig.balloon` sabitleri
  (`coin_id2num` 1×`700050` = 10 coin) ve hatalar 40501..40507. Uygunluk:
  Fırın ≥ 7 (resmi Dead Shot yardımı) + sunucu günü ≥ 8 (estimated; taze
  Fırın 1 / gün 1 hesaplar 56 push tabanında kalır, uygun hesap +1
  `notify_balloon_data` alır). 7 client isteği + watch/rsp: `start_level`
  (in-level 40506, ücretsiz 40502, maliyet 40501; 12 hedef = 2 Key + 6 Up +
  4 Boost (3..6) karıştırılır; basePoint Free/Normal 1, Boss 5), `hit`
  (in-level değilse 40507, hatalı indeks 40504, tekrar 40505; sayaçlar client
  `BalloonData` ile birebir: 2. Key bitirir, 2. Up sandık seviyesini max 4'e
  çıkarır, Boost sandık sayısını +1 artırır; `chest_num` adet ağırlıklı çekiliş,
  `experts._grant_pairs` ile `count*basePoint` gerçek ödül, ledger
  `balloon_level_reward`; `notify_balloon_level_end` base sayılar;
  kişisel `level_record` max 100; Big/Super sonucu yalnız kendi hesabından
  küresel kayıt + `notify_balloon_level_reward_records`), `sign_reward` /
  `sign_reward_all` (gün > sign_day 40504, tekrar 40503, ledger
  `balloon_sign_reward`), `coin_exchange` / `coin_exchange_all` (bilinmeyen
  40504, yetersiz 40501, alınmış 40503, ledger `balloon_coin_exchange`;
  ücretsiz deneme 0 coin), `panel` (grup değişiminde sıfırlanır), `watch` /
  `rsp` kayıtları. Tahmini 14 günlük döngü sunucu gün 8 UTC gece yarısı
  çapalıdır (`group=min(5,cycle+1)`, `sign_day=min(gün,12)`, yeni döngüde
  `rewarded_day=[]`, grup değişiminde panel sıfır). `tick` günlük
  `notify_balloon_sign`, döngü/grup değişiminde tam `notify_balloon_data`
  push eder; init push read-only (state oluşturmaz); ham 8 satırlık
  `balloon_stage` `stage_table` olarak korunur, `point_get` anlamı
  bilinmediğinden kullanılmaz; `super_reward_idx` estimated.
  `test_natural_balloon.py` **158** (bölüm 45).
- **Souvenir / Birthday Card (630001..630020):**
  `tools/souvenir.py` + `tools/souvenir_config.json`
  (`tools/gen_souvenir_config.py`): sayısal anahtarlı 20 kart 630001..630020;
  BuildMeta default (`type=2023`, card_title_01, desc_titile
  souvenir_title_01, desc_sign hero_name_50012, desc_txt souvenir_desc_01,
  Npc_photo birthdaycard_bg_007, red_packet 0,
  reward_1=100004x1+510001x10+500220x2+200105x1,
  reward_2=100004x2+510001x20+500220x2+200105x1,
  reward_3=100004x3+510001x30+500220x2+200105x1); override 630002 (2024),
  630003 (2025), 630004 (2026, red_packet 620285 → doğum günü red packet
  config 22), 630005 (2027, red_packet 620306 → config 25); boş satırlar
  630006..630020 default’ları miras alır. item_config 630001..630020
  use_type 31 SOUVENIR, quality 5, use_limit 0, use_way [7],
  result_condition [] (kartlar backpack koleksiyonu, tüketilmez). Hatalar
  16701 not_exist, 16702 not_get_reward, 16703 already_get_reward.
  `req_souvenir_get_reward` (bilinmeyen item veya kutu indeksi 1..3 dışı →
  16701, kart sahiplenilmemişse → 16702, kutu alınmışsa → 16703; değilse
  `reward_<index>` `experts._grant_pairs` ile ledger `souvenir_reward`,
  `reward_info[item_id][index]=true`, `claims[]`, `souvenir_get_reward`
  audit, backpack/resource add + `notify_souvenir_info` push; kart sayısı
  değişmez) ve `req_souvenir_get_birthday_wish` (16701/16702 doğrulaması,
  `birthday_wish {uid,wish_id,name,abbr}` listesi; tek hesaplı doğal oyunda
  boş). İç `record_birthday_wish(data, item_id, uid, name, abbr,
  wish_id=None)` doğum günü kartları (red_packet_type 4) için uid başına tek
  kayıt ve `wish_id` 1..15 (`souvenir_chat_01..15`); sahte NPC dileği yok.
  `init_pushes` doğal hesapta kart sahiplenilmiş veya souvenir kaydı varsa
  read-only `notify_souvenir_info` ekler (taze 56 tabanı korunur);
  `req_use_item` kart item’larını 52 ile reddeder, tüketmez (red packet
  guard’ı üzerine zincirlenir). Legacy `features_more` delegasyonu.
  `test_natural_souvenir.py` **61** (bölüm 46).
- **Araştırma tabanlı troop_limit (AttributeHelper buff 10506):**
  `tools/research.py` + `tools/research_config.json`
  (`tools/gen_research_config.py`): `world_march.default_troop_limit=500`;
  `add_type_vaule=10506` teknolojileri 3014/3037/3057/3080/3100/3123,
  tamamlanmış mevcut seviye `value`’ları (3014 320/640/1000; 3037
  320/640/1400; 3057 620/1200/1800/2800; 3080 990/1900/2900/3900/5600; 3100
  1200/2400/3600/4800/6000/8000; 3123 2000/4000/6000/8000/10000/13400; önceki
  seviyeler toplanmaz). Üretici `technology_config` `slot1`’i okur (önceden
  boştu), `add_type_vaule` + `meta.troop_limit_tech_ids` ekler (191 tech, 720
  level). `troop_limit_bonus()`/`troop_limit()` (taban 500 + bonus):
  `arena_slg._troop_limit` (`over_troop_limit` 3503),
  `frostfire_war._troop_capacity` (+skill 3), `truck_escort._auto_soldiers`
  ve `features_live._natural_march_check` (doğal march kapasitesi → 3503,
  march/asker düşmez). SLG 3 League özel 100500 kapasitesi değişmedi. Yalnız
  araştırma sabit bonusu bağlandı; hero/ittifak/pet/eşya/reduce/boost
  kaynakları uydurulmadı. `test_natural_troop_limit.py` **26** (bölüm 47).
- **Duck Market / Wander Theater (activity 2953001, tip 2953):**
  `tools/duck_market.py` + `tools/duck_market_config.json`
  (`tools/gen_duck_market_config.py`): activity_prefab 2953001 (tip 2953,
  `duckmarket_ui_7`, 6 gün/518400s), 2954001 (görev aktivitesi tip 2954) ve
  2702009 (DuckMarketExchange mağazası tip 2702); `duckmarket_config`:
  protect_num 3, sp_protect 5, second_protect_num 2, mail 10358, recycle_mail
  10359, Talisman of Ice `620289` kat 1..7 maliyet 5/7/20/30/50/90/120;
  5 hediye id `3003291..3003331`; 21 extra_reward kademesi (index 1..21,
  consume 100..5900, 620295 coin 1000/2000/3000/9000); 16 gacha grubu
  3..18 (tek normal 7 kat, çift Astral 8 kat), 120 gacha satırı, 374
  ağırlıklı reward satırı (reward_id 1..152; coin merdiveni rid19=50,
  18=500, 16=2500, 13=9500, 10=20000, 7=28000, 4=56000, 1=120000); 8
  interation bandı gün 1-49..449+ → normal/özel grup 3/4..17/18;
  instruction olasılıkları kural1 80/19.5/0.5, kural2 24/5.9/0.1 + 60/10
  engelli, kural4 19.4/0.59/0.01 + 70/10, kural3 yıldız 72/14/8/4/2;
  günlük görevler 1319640..1319643 (160 Polar Terror, 120 ittifak bağışı 5,
  158 eğitim 30000, 164 ödeme) ve hatalar 40901..40908. Handler’lar:
  `req_duck_market_gacha` (tur ilk rulosu zorunlu korumalı ve daima
  yükselir; kat1 normal → 40901; is_down → 40903; üst kat → 40902;
  korumalı 620289 harcar ve düşüşleri engelleyip koruma stack’i biriktirir,
  3 sonrası garanti yükseliş; normal düşüşte kat azalır ve tur biter; normal
  kat 7’de 1..5 yıldız, toplam max 5), `req_duck_market_reward` (flag0 →
  40906, geçersiz idx → 40905; seçilen kat ödül satırı
  `experts._grant_pairs` ledger `duck_market_reward`, kişisel geçmiş,
  tur/board reset; 5 yıldız → sonraki tur Astral 8 kat, yıldızlar sıfır;
  Astral ödül claim’i normal 7 kata döner), `req_duck_market_get_cost_award`
  (ulaşılan alınmamış tüm kademeler, ledger `duck_market_cost_award`, yoksa
  40908), `req_duck_market_get_quest_award` (günlük görevler
  `daily.add_progress` kancalarıyla: alliance_donate 120,
  defeat_polar_terror 160, train_321/322/323 158; 164 ödeme ücretsiz
  kancasız; bekleyen ilerleme tick ile push; bilinmeyen 40907, kopya 3503,
  tamamlanmamış 40906, ödül ledger `duck_market_quest_award`) ve
  `req_duck_market_records`. Notify `notify_duck_market_act_info` /
  `notify_update_duck_market_quest`; tahmini 28 günlük döngü, sunucu gün
  9..14 aktif 6 gün, Fırın ≥ 6 (resmi) + gün ≥ 8; tick çevrimiçi başlangıç,
  günlük görev reset, bekleyen görev push, kapanış arşivi
  (`duck_market_expire`) ve yeni çevrim; init push read-only (taze 56);
  `req_use_item` 620289/620295 → 52 tüketimsiz. Legacy `features_more`
  delegasyonu. `test_natural_duck_market.py` **111** (bölüm 48). Dürüst
  sınırlar: çizelge/board yeniden üretimi ve sp_protect=5 yıldız hedefi
  estimated; second_protect_num=2 semantiği kullanılmadı; görev 158 mevcut
  daily hook asker-sayısı geleneğinde (istemci “troop power” der); 164
  ödeme; 5 hediye paketi ödeme sağlayıcısı yok; 2702009 mağaza ve
  recycle_mail 10359 dönüşümü bu modül dışında.
- **Hunt Treasure / Icebound Amazing — Frosty Fortune (activity 2415001,
  tip 2415):** `tools/icebound_amazing.py` + `tools/icebound_amazing_config.json`
  (`tools/gen_icebound_amazing_config.py`): activity_prefab 2415001
  (`frozen_treasure_name_01`, calendar [500220,100003,200103], prefab'da
  duration yok); `icebound_amazing_config` BuildMeta refresh_num 90,
  refresh_free_time 3, gift_group 300070, lottery_num 60, lottery_item
  620115 (Gems of Enigma), special_reward [620116,100,100081,100]; 20
  warzone_day satırı (1,50,113,...,1541; satır 1 special 620116×100); 57
  lottery satırı = 19 grup × 3 sandık (satır 1..3 = Regular 6750 / Exquisite
  2400 / Splendid 850 → drop 800801/800802/800803; gün 145+ satır 4..6 →
  800804/800805/800806 + 100081 sonuçları; satır indeksi 1..57 =
  `ice_chest.id`); 20 reward grubu × eşik 5/10/20/30/50/100/150/200/300/500
  (gün 1: 100004×1, 500231×5/10, 620116×30/50/100/200, 501004×20/30,
  500220×20; gün 50: 100/500 → 501005; gün 1541 → 501045); drop_conf
  800801..800806 ağırlık toplamı 10000 (800801 620116×100 w30, ×6 w1070,
  ×2 w4050, 510006, 500220 3/2/1, 510001; 800806 100081×100 w50, ×20 w350,
  ×10 w800); 7 gerçek para paketi 3000701..3000707 (620115 ×120..6000,
  payment 110099..119999); system mail 10118, brocast 100, hunt_treasure
  record 50/10, move_speed 100, 11 noktalı curve; hatalar 10651..10655.
  Handler’lar: `req_icebound_amazing_open_chest` (id 1..9; 10651 bilinmeyen,
  10652 açılmış/çift, atomik doğrulama, sandık başına 60 Gems, yetersiz 51;
  her sandık drop_id ağırlıklı çekilir, `experts._grant_pairs` ledger
  `icebound_amazing_chest`, açılan item saklanır, chest_progress artar,
  `special_reward` çiftiyle birebir eşleşme → gerçek winner kaydı +
  winner_list push; cevap chest_progress/items), `req_icebound_amazing_refresh`
  (açık sandık varsa günde 3 ücretsiz sonra 90 Gems, yetersiz 51; boş tahta
  ücretsiz ve günlük hak yakmaz; 9 yeni sandık + refresh_time; audit
  free_daily/paid/free_empty_board), `req_icebound_amazing_progress_reward`
  (geçersiz eşik 10655, alınmış 10653, yetersiz 10654; `[item,count]`
  `experts._grant_pairs` ledger `icebound_amazing_progress`; reward_got),
  `req_icebound_amazing_winners_watch` (id’den büyük gerçek kayıtlar artan
  sırada, cap 50, is_full; code 0) ve `req_icebound_amazing_winners_watch_rsp`
  (boş ack `{}`). Notify `notify_icebound_amazing_info` (9 sandık map’i,
  base serial/stage_ts, free sayısı, refresh_time, chest_progress, reward_got
  map’i) ve `notify_icebound_amazing_winner_list`. Tahmini çizelge: 28 günlük
  döngü sunucu açılış UTC çapalı, aktif sunucu günleri 16..22, Fırın ≥ 6
  (resmi genel eşik; komünite Lv.10+) + gün ≥ 8; read-only init push (taze
  F1/gün1 56 push’ta kalır); tick çevrimiçi başlangıç, UTC gün dönümünde
  ücretsiz yenileme reset, kapanış arşivi (`icebound_amazing_expire`) ve yeni
  çevrim; `req_use_item` 620115/620116 → 52 tüketimsiz (duck/souvenir/red
  packet guard’larının üzerinde). Non-natural state `features_more`
  handler’larına delege eder. `test_natural_icebound_amazing.py` **133**
  (bölüm 49). Dürüst sınırlar: 7 günlük süre prefab BuildMeta default
  `duration [604800,0]` ile kanıtlı; 28 gün döngü / gün 16..22 / uygunluk ve
  warzone_day=sunucu günü estimated; 620115 (Gems of Enigma) kaynağı eşleşen
  Frozen Soil Pass / Treasure Hunt Drill (bölüm 50); 7 gerçek para paketi bu
  modül dışında (sahte jeton verilmez); 620116 mağazası 2702003 bölüm 51’de
  tamamlandı (Duck Market 2702009 hâlâ kapsam dışı); winner feed yalnız bu
  hesabın gerçek kayıtları (sahte oyuncu yok).
- **Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, tip 2416,
  Frosty Fortune ile eşleşen 7 günlük ücretsiz/ücretli pass):**
  `tools/frozen_soil.py` + `tools/frozen_soil_config.json`
  (`tools/gen_frozen_soil_config.py`): activity_prefab 2416001
  (`frozen_soil_bp_001`, `duration [604800,0]` = 7 gün, calendar
  [101,620115,500220,610002]); mağaza prefab 2702003 (tip 2702, 8 gün,
  ending_reminder_item 620116; mağaza bölüm 51’de tamamlandı); base config `mail_bp 10114,
  alliance_gift 90101, payment_id 190499, group 1, ex_point 500,
  currency_id 714 (FrozenSoilItem puanı), mail_task 10115,
  rewards [101,100,200103,1], paid_rewards [], stamp`; bp_group[1]
  reward_group 1 / task_group 1 / banner / condition [11,1]; bp_reward 20
  aşama 200..4000 (adım 200), ücretsiz `rewards01` + ücretli `rewards02`
  (BuildMeta default reward_group 1, rewards01 [620115,60],
  rewards02 [500220,2,620115,60]); aşama 1 ücretsiz 620115×60 / ücretli
  101×50+620115×120; aşama 2 ücretsiz 100113×100 / ücretli 101×50+500231×1;
  5/10/15 default; aşama 20 ücretsiz 500220×1 / ücretli 500220×2+620115×60;
  özel 21. tekrarlı ödül [101×100, 200103×1], `available =
  floor(max(0, score-4000)/500)` (ilk 4500, sonra 5000, ...;
  `extra_reward_count` alınan). `frozen_soil_task[1]` reward_multiple 2,
  görevler 1317101..1317106: 106 hero recruit ×1 [714×200, 620115×30,
  200102×10]; 133 hızlandırma dakikası ×1000 [714×100, 620115×30, 510006×1,
  200102×20]; 139 canavar ×10 [714×100, 620115×30, 200302×10]; 118 hero
  recruit ×2 [714×100, 620115×30, 200402×10]; 134 intel ×5 [714×100,
  100073×1, 100092×2]; 158 birlik gücü ×30000 [714×100, 500230×5, 100092×2].
  Hook’lar mevcut doğrulanmış hook’larla aynı: `daily.add_progress` →
  `frozen_soil.on_progress` (recruit_hero → 106/118, intel_mission → 134);
  `game_state.add_item` negatif → `on_speedup_item` (tip 133, 36 hızlandırma
  item’ı, use_type 3/4/5/6/7/43, dakika tablosu); `features_live` dünya
  yürüyüşü zaferi → `on_monster_kill` (tip 139, mtype 3/25/101 +1);
  `features_live._finish_barrack_training` → `on_troop_trained` (tip 158,
  `troop_power[sid]×count`, 36 asker `troops_config.json`). Handler’lar:
  `req_frozen_soil_get_bp_reward` (stage 1..20; 10622 geçersiz, 10623 puan
  yetersiz, 3503 zaten alınmış; ücretsiz ve `buy` ise ücretli track
  `experts._grant_pairs` ledger `frozen_soil_bp_reward`; cevap `{code,type}`
  0 ikisi / 1 ücretsiz / 2 ücretli), `req_frozen_soil_get_extra_reward` (yeni
  ek ödül adedi; `[101×100, 200103×1]×count`, ledger
  `frozen_soil_extra_reward`, yoksa 10623; cevap `{code,count}`),
  `req_frozen_soil_get_all_reward` (ulaşılan tüm alınmamış ücretsiz/ücretli
  aşamalar + tüm ek ödüller; cevap `rewards` yalnız normal, `received_mark`,
  `count` yalnız >0 ise; boş çağrı code0 boş rewards, count yok),
  `req_frozen_soil_get_task_reward` (10627 bilinmeyen, 10625 tamamlanmamış,
  10626 maksimum veya pass kilidi; çarpan `min(2-received, 2 if buy else 1)`:
  ücretsiz ilk claim count 1, satın alıp ilk claim count 2 (tek tıkta 2×),
  önce ücretsiz sonra satın alma kalan count 1; ödül `reward×count`, ledger
  `frozen_soil_task_reward`, `received_count`/`finishs` güncellenir, 714
  değişince `notify_frozen_soil_integral_update` push). Notify
  `notify_frozen_soil_info` (bp_info/task_info map’leri), task_update,
  integral_update, task_info; tick çevrimiçi başlangıç, UTC günlük görev
  reset, bekleyen görev push’ları, kapanış arşivi (`frozen_soil_expire`) +
  kalan 714 sıfırlama (`frozen_soil_points_reset`) ve yeni çevrim; read-only
  init push (taze F1/gün1 56 push’ta). Tahmini çizelge: 2415001 ile aynı 28
  günlük döngü, gün 16..22, Fırın ≥ 6 + gün ≥ 8.
  `test_natural_frozen_soil.py` **140** (bölüm 50). Dürüst sınırlar: 7 gün
  prefab kanıtı; 28 günlük döngü/gün 16..22 estimated; `payment_id 190499`
  ücretli pass gerçek para, ödeme sağlayıcısı yok → `buy` doğal oyunda false
  (ücretli track/2× claim yalnız `buy=true` ile test edildi); 2702003 mağazası
  ve 620116 harcama/dönüşümü bölüm 51’de tamamlandı;
  `notify_frozen_soil_purchase` doğal olarak gönderilmez.
- **FrozenExchange / Emporium of Enigma (activity 2702003, tip 2702,
  Frosty Fortune / Frozen Soil pass ile eşleşen 8 günlük mağaza):**
  `tools/frozen_exchange.py` + `tools/frozen_exchange_config.json`
  (`tools/gen_frozen_exchange_config.py`): activity_prefab 2702003
  (`frozen_soil_store_001`, `duration [691200,0]` = 8 gün,
  ending_reminder_item 620116, `[43200]`, calendar
  [500240,302508,302703,500220]); good_value_conf 21 versiyon/grup
  1001..1021, open_time 1,89,145,173,229,313,397,481,565,617,701,785,901,
  985,1037,1121,1205,1289,1373,1457,1541; currency 620116, mail 10116,
  item_exchange [100092,1]; good_value 313 satır (grup 1001: 13,
  1002..1021: 15’er), tamamı table 1 / currency 620116: 100101 500240×1
  fiyat 5 limit 5 limit_type 1 (günlük); 100102 302508/1500/limit1/
  limit_buy [67,6000060,75,302508]; 100104 302703/420; 100105 302704/280;
  100114 600020×500/10/limit30; 100106 501004/10/limit200; 100107
  500220/10/limit10; 100108 501001/300/limit2; 100111 resource 115×1000/
  5/limit200; 100112 510019/5/limit200; 100113 600047/20/limit100; 100109
  200103/1/limit25; 100110 100093/1/limit99999. `limit_buy`
  LockCondition `[67,dress,75,item]`: 67 HaveDressUp, 75 HaveItem; herhangi
  biri sağlanınca HasOwn → alınamaz. `limit_type=1` UTC gün dönümünde
  sıfırlanır (`ValueExchangeCtrl.OnNewDay`), `limit_type=0` etkinlik boyu.
  2702003’te table 2 (ücretsiz elmas exchange) / table 3 (günlük kutu)
  satırı yoktur. Handler’lar: `req_value_exchange_exchange` (id 2702003 +
  aktif pencere; count<=0 / bilinmeyen idx / limit_buy sahipliği → 3503;
  limit aşımı → 8701; yetersiz 620116 → 51; `price*count` 620116 düşer
  (backpack del push), `item_id*item_num*count` `experts._grant_pairs`
  (ledger `frozen_exchange_buy`), `exchange_data[idx]+=count`, audit
  `frozen_exchange_buy`, cevap `{code:0}`) ve
  `req_value_exchange_free_exchange` (yalnız table 2; 2702003’te yok → 3503;
  gelecekteki 2702 mağazaları için gerçek tek-seferlik table-2 yolu hazır).
  Notify `notify_value_exchange_init {ve_info:{id, preview_ts, start_ts,
  end_ts, exchange_data map, version, is_free_exchange}}`. Versiyon =
  `open_time <= sunucu günü` en büyük good_value_conf satırı. Tahmini
  çizelge: 2415001/2416001 ile aynı 28 günlük döngü offset 15; mağaza 8 gün
  = sunucu günleri 16..23 (24. gün 00:00 kapanır, pass 23. gün 00:00
  kapandıktan 1 gün sonra); Fırın ≥ 6 + gün ≥ 8; read-only init push (taze
  F1/gün1 56 push’ta). Kapanış tick’inde kalan 620116 silinir ve
  `item_exchange [100092,1]` ile `100092 × kalan` mail 10116 (life 2592000)
  olarak eklenir, `notify_new_mail_syn` push edilir, audit
  `frozen_exchange_convert_mail` + `frozen_exchange_expire`; oyuncu
  mağazayı hiç açmamış olsa bile state’siz expiry çalışır; yeni çevrimde
  stale kalan 620116 yeni state öncesi maile çevrilir; mail normal
  `req_mail_receive` ile alınır. `test_natural_frozen_exchange.py` **107**
  (bölüm 51). Dürüst sınırlar: offset/çizelge estimated, 8 gün prefab
  kanıtı; 1 Thorn = 1×100092 ve mail 10116 yorumu config + resmi “kalan
  Thorns dönüştürülür” kuralına dayanır (mail başlık/içerik bizim İngilizce
  şablonumuz, template id `mail_template_id` alanında); 67 HaveDressUp
  gerçek dress-up equip sistemi olmadığından çanta/skins state proxy’sidir
  (75 HaveItem gerçek çanta sayımı); diğer 2702 mağazaları (Duck Market
  2702009 vb.) kapsam dışı.
- **Capital War (Sunfire Castle):** Client `systemconfig.capital_war` takvimi: doğal hesap
  state 0 / başkansız başlar; etkinlik `UTC gece yarısı + 53 gün` açılır, 7 gün önce görünür
  olur; ilk savaş açılış sonrası ilk Cumartesi 12:00 UTC, sonrası haftalık 5 saatlik
  pencerelerdir. Açılış/gerçek faz öncesi tüm `req_capital_war_*` istekleri 3503 döner ve
  state'e dokunmaz; savaş penceresi `notify_capital_war_update_state` + dünya haritası
  güncellemesiyle başlar, kazanan mevcut Sunfire Castle akışıyla başkan olur.
- **Alliance Duel:** Client `activity_prefab[2425001].open_condiftion = [1, 6]`
  (Fırın >= 6) ve etkinlik ittifak tabanlıdır. Doğal hesapta Fırın 6 + gerçek
  `data.alliance` (alliance_core) öncesi tüm `req_alliance_duel_*` 12606 döner, state/audit
  değişmez; init push kapalı içerikle gelir (`activity.id=0`, boş `stage_ts`, `is_can=false`).
  İttifak kurulunca döngü başına bir kez aktif `notify_alliance_duel_info` +
  `notify_alliance_duel_base_info` duyurulur. Legacy fixture'da Duel açıktır.
- **Tundra/Frontier Trek (Travel):** Client `unlock_module_config[44]` (ExpertTravel)
  koşulları BattleFieldDay >= 114 (sunucu günü) + Fırın >= 25 ve guide
  `ExpertTravel_Game_First` (400039) step >= 1. Doğal hesapta bu kapı açılmadan travel
  modülünün tüm `req_*` uçları 3503 döner, state/audit değişmez. Legacy fixture'da serbesttir.
- **Arsenal League / Arsenal War:** Client `player_castlelv = 16` (Fırın >= 16) + ittifak
  şartı (`arsenalwar_config` / `arsenal_league match_config`). Doğal hesapta bu kapı
  açılmadan arsenal_league/arsenal_war modüllerinin tüm `req_*` uçları 3503 döner,
  state/audit değişmez; tick çalışmaz. Fırın 16 + gerçek ittifak sonrası normal akış.
- **Alliance Showdown:** Client `showdown_config[1].player_level = 10` → Fırın >= 10 +
  gerçek ittifak şartı. Doğal hesapta kapı öncesi init push'ları kapalı gelir
  (`activity.endtime=0`, `season=0`, `grade=0/0`), 23 `req_alliance_showdown_*` isteği
  3503 döner ve tick çalışmaz; Fırın 10 + ittifak sonrası döngü başına bir kez aktif
  Showdown duyurusu yapılır. Legacy fixture'da Showdown açıktır.
- **Doğal orta oyun (Hastane / eğitim kampı / pet):** Hastane binası 331 (Fırın 10,
  `103x80`, 2s) tamamlanmadan 4 `req_hospital_*` 3503 döner; doğal dünya savaşlarında
  müfreze başına %10 (ceil, min 1; `estimated`) yaralı `soldiers.wounded`'a ayrılır,
  `hospital_wound` audit + `notify_hospital_wound_soldiers` push ile bildirilir ve
  gerçek tedavi kuyruğu/maliyet/ledger/tick akışı çalışır. Hero Training Camp kapısı
  Fırın 13; pet kapısı Fırın 18 + sunucu günü 25 (UTC çapası) — gün 24'te 3503, gün
  25'te starter pet food (115x500) + 55001 domestication/unlock/upgrade gerçek
  config ve audit/ledger ile çalışır.
- **Hero gear doğal edinimi:** Arena `arena_explore_award` city_level 15–20
  ödüllerindeki `800038` drop'u gerçek hero gear eid'lerini (36 eid, kalite 3/4/5)
  backpack yerine `equipment.common_gear` çantasına yazar ve
  `notify_equipment_update` ile bildirir. Doğal `req_wear_equipment {uid:0,eid,...}`
  çantadan 1 eşya tüketip sahipli gear uid'i oluşturur; `req_strengthen_equipment`
  kalan common gear'ı `material_exp` XP'si için tüketir (`equip_common` delta push,
  audit, restart kalıcılığı). `req_quick_wear_equipment` doğal hesapta 3503'tür.
- **Crystal bilimleri (Firecrystal/Spar 37 + Refine Science 45):**
  `tools/refine_science.py` + `tools/refine_science_config.json` (client
  config'lerinden: 30 + 69 teknoloji, 264 + 1662 seviye; T11 açan 7007/8007/9007,
  T12 açan 10006/11006/12006). İki ağaç tek araştırma kuyruğunu paylaşır (aynı anda
  tek aktif araştırma). Doğal kapı: Fırın 35 + sunucu günü 225 (spar) / 701 (refine);
  kapı öncesi 8 `req_spar_science_*` / `req_refine_science_*` ucu 3503 döner, state/
  audit oluşmaz. Gerçek kurallar: seviye/ön koşul (bina 337 WarCollege + teknoloji
  seviyesi; refine→spar fallback), envanterden maliyet (102..106, 100082/100083),
  `cost_time=0` weapon/T12 tech'leri begin'de anında tamamlanır, süreli araştırma
  ortak süre ölçeğiyle (WOS_BUILD_TIME_SCALE / CAP) çalışır, elmasla bitirme
  `ceil(kalan*0.2222)`, Scientific/Common hızlandırma item'ları (200401..200406 /
  200101..200106, saniye = `result_condition[1]`), anında satın alma (steel grubu
  106/100082/100083 sahipli + eksik kaynaklar elmasla), %50 stop iadesi, tick/offline
  tamamlanma, audit/ledger, `add_combat` ile güç ve login'de yalnız o ağaçta kalıcı
  state varsa `notify_<...>_all_research` push'u (taze hesap init 56 push kalır).
  Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 23-24.
- **Crystal kaynakları + T11/T12 kışla kapısı:** `tools/spar_purify.py` +
  `tools/spar_purify_config.json` Crystal Refining Lab'ı (bina 336; doğal kapı
  modül 32 / sunucu günü 155) uygular: `req_spar_purify` günlük 9 kademeyi işletir
  (102..105 kaynakları → ağırlıklı 100081 x1..5; kademeler gün 155/225/323/491/701;
  sayaç UTC günü) ve `req_spar_super_purify` 100081'i ağırlıklı 100082'ye çevirir
  (haftalık üst sınır 100, aralıklar 20/50/100/130/160, günün ilk super purify'ı
  %50 indirimli; sayaç Pazartesi UTC haftası). Client hata kodları 10051-10055
  kullanılır; `notify_spar_info` kalıcı state'ten push edilir. Mağaza 1101
  (`tools/shop_catalog.json`: alış başına `count` + ürün `refresh_condition`;
  `features_live.py`: gün 225'te açılır, ürün başına teslim, gün pencereleri
  1..700 / 701+) 5000 steel veya 10×100081 → 13×100083 ile 100083 satar.
  `features_live._start_barrack` doğal T11/T12 eğitim ve yükseltmelerini araştırılan
  crystal açılış teknolojisine bağlar (7007/8007/9007, 10006/11006/12006 → açılmadan
  3503). Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 24. Limitler: nakit hediyeler
  oyun protokolü dışında gerçek ödeme gerektirir.
- **Spar Laboratory (FireCrystalLab, activity 2602001-2602004):**
  `tools/spar_laboratory.py` + `tools/spar_laboratory_config.json` (4 faz; her biri
  2 görev, 5 hediye, 5-6-6-6 takas). Çizelge (estimated): kristal çağı çapası =
  sunucu günü 155 (modül 32), 172800 s'lik dört faz id sırasıyla döner; çapa
  öncesi laboratuvar kapalı (9956). `req_spar_laboratory_exchange` (jeton 720001 →
  100081/kaynaklar, takas limitleri, 9954), `req_spar_laboratory_buy_gift_by_diamond`
  (pay_type 1: 500 elmas → 720001, limit 15, 9952; nakit 9951; bilinmeyen 9955),
  `req_spar_laboratory_get_quest_reward` (count - receive_count birimini verir,
  alınacak yoksa 9953); `notify_spar_laboratory_activity` aktif fazda login'de
  (gün 155+; taze hesap 56 push kalır) ve faz değişiminde, `notify_spar_laboratory_
  quest_update` görev ilerlemesinde push edilir (estimated kancalar: task_type 137
  için dünya toplama, task_type 122 için tamamlanan radar/intel olayları; num
  ilerleme = +1 birim, limit 5). State faz başına kalıcı, audit/ledger, legacy
  fixture'lar `features_more`'a delege edilir. Ayrıntı: `raporlar/PROJECT_STATUS.md`
  bölüm 25.
- **FireCrystalLeak ("Flame and Fangs", activity 2705001, tip 2705):**
  `tools/fire_crystal_leak.py` + `tools/fire_crystal_leak_config.json` (8 mağaza
  tablosu / 76 `intel_event_store` satırı, para birimi 610601, 10 tip-11 intel
  olayı). Çizelge (estimated): kristal çağı gün 155 çapalı haftalık döngü
  (önizleme 12s, aktif 48s, redeem 24s, boşluk 84s); döngü canlıyken
  `notify_spar_leak_info` push edilir (gün 155+; taze hesap 56 push kalır), `tick`
  PREVIEW→ACTIVE→REDEEM→END ilerletir ve `fire_crystal_leak_stage` audit yazar.
  `req_spar_leak_buy` ACTIVE/REDEEM'de açık: stok `limit - bought` (10201), kapalı
  10202, ürün/para hataları 3503/51; 610601 düşülür, config'teki ürün
  `experts._grant_pairs` ile verilir, `buy_info` kalıcıdır, `fire_crystal_leak_buy`
  audit + backpack/resource push edilir. Döngü sonunda kalan 610601 tablo satırının
  `event_expired_item_exchange` değeriyle (100013/100113) dönüştürülür
  (`fire_crystal_leak_expire` audit). ACTIVE boyunca radar havuzu 2 tip-11 olaya
  geçer (kalite 5, `intel_config` güç kapısı; sonra normal board geri gelir) ve
  tamamlanan tip-11 intel olayları ek 610601 x1 verir. Mağaza tablosu döngü
  başlangıç gününe göre seçilir (gün 1/155/225/323/491/701 → tablo 3/4/5/6/7/8).
  Legacy fixture'lar `features_more`'a delege edilir. Ayrıntı:
  `raporlar/PROJECT_STATUS.md` bölüm 26.
- **Firecrystal Science Week (Firecrystal Week, protokoller 30311-30315):**
  `tools/firecrystal_week.py` + `tools/firecrystal_week_config.json` (4 görev grubu,
  9 haftalık görev, 36 görev ödülü, 16 integral sandığı). Doğal kapı: War Academy
  337 lv >= 1 (client `build337` satırları blv 35'ten başlar; doğal ilk inşa artık
  gerçek kuyrukla lv 35'e tamamlanır: lv 35..55 modül 37 [Fırın 35 + gün 225],
  lv 56..70 modül 33 [gün 323], lv 71..80 modül 34 [gün 491]). Görevler: 105 giriş
  günü 1/3/5, 134 intel görevi 10/20/40 (radar receive kancaları), 160 Polar Terror
  5/15/30 (dünya march tip 3 zaferi kancası). Haftalık reset Pazartesi 00:00 UTC;
  `tick` her UTC gününün ilk aktif isteğini giriş günü sayar ve
  `notify_update_firecrystal_quest` push eder; 337 kurulunca login'de
  `notify_firecrystal_quests` push edilir (taze/kilitli hesap 56 push kalır).
  `req_get_firecrystal_quest_award` atomik olarak ücretsiz ödülü (integral 277 +
  100083; integral id biriktirilir, backpack item'ı değildir) ve ücretli ekstra
  ödülü (100083 + steel 106, yalnız `is_pay`) verir; reward_types 0 ikisi / 1
  ücretsiz / 2 ücretli; hatalar 3503 bilinmeyen/kilitli, 901 tamamlanmamış, 40172
  zaten alınmış. `req_get_firecrystal_chest_award` erişilebilir tüm alınmamış
  sandıkları verir ve yeni verilen id'leri döner (yoksa 40173). Grup, Pazartesi
  00:00 UTC sunucu günü + Timestamp condition_2 (ts < now) ile seçilir: g1 [225,322]
  gift 300279; g3 [323,700] gift 300280; g4 [701+] gift 300350; g2 [323,9999]
  fallback; hiçbiri yoksa (1,0). Haftalık ücretli hediye gerçek paradır
  (PayCtrl/GiftCtrl, oyun protokolü yok), `is_pay` false kalır (`is_pay=true` ile
  ekstra ödül yolu uygulandı ve test edildi). `firecrystal_points_config`
  (100081=10, 100082=150, 100083=5) Alliance Mobilization "Fire Crystal Points"
  tablosudur, kristal kaynağı değildir. Legacy fixture'lar `features_more`'a delege
  edilir. Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 27.
- **Polar Expedition / Journey of Light (activity 2937001, tip 2937):**
  `tools/polar_expedition.py` + `tools/polar_expedition_config.json` (4 ekip,
  8 saatlik uçuş, 5 gün keşif + 1 gün sandık toplama, server gününe göre 6
  ödül kutusu grubu ve 5 hediye grubu, 700016..700019 sandıkları, grup başına
  14 sefer ödülü, 801205/801206/801207 düşüşleri). Çizelge (estimated; client
  config'te takvim çapası yok, rehberler "irregular" der): 60 günlük döngü gün 7
  çapası → gün 7..11 keşif (432000s, stage 2), gün 12 toplama (86400s, stage 3),
  54 gün boşluk. Ekip 1 otomatik açık; ekip 2 2000 elmas, ekip 3 10000 elmas,
  ekip 4 nakit paket (3503). `req_polar_expedition_unlock/start/start_all/
  speed_up/speed_up_all/get_chest/get_all_chest/get_times_reward/merge_chest/
  get_daily_reward` (tag 20301..20310) + `notify_polar_expedition_info` /
  `notify_polar_expedition_update`. Bir Pocket Watch (700020) 3600s kısaltır;
  uçuşlar tick ile 700016/700017 sandığına döner (drop 801207 %90/%10) ve
  `num` artar; sandık alma backpack'e taşır. Doğal `req_use_item` 700016..700019
  sandıklarını aktif grubun chest_reward'ıyla açar; `merge_chest` 3x700016 →
  700017 (drop 801205) ve 3x700017 → 700018 (%75) / 700019 (%25) (drop 801206).
  Günlük ücretsiz watch stage 2'de UTC günü başına 1; sefer ödülleri 3..900
  tamamlanan uçuşta; hatalar 16651..16663. Etkinlik sonunda kalan tüm sandıklar
  (backpack, alınmamış ekip item_map'leri, uçuştaki ekipler) döngü grubunun
  ödülleriyle otomatik açılır (`polar_expedition_settle` audit); watch'lar
  backpack'te kalır. Taze hesap ve mevcut gün 1/155/225/702 akışları init push
  sayılarını korur; gün 7..12 / 67..72 ... +1 `notify_polar_expedition_info`
  alır. Legacy fixture'lar yakalanan features_more / legacy_cleanup
  handler'larına delege edilir (eski 5 cleanup ödül ucu legacy'de 3503 kalır).
  Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 28.
- **Tundra Trade Route / Truck Escort (activity 2426001, tip 2426):**
  `tools/truck_escort.py` + `tools/truck_escort_config.json` (2426001
  `[24s önizleme, 24s ticaret, 28s ticaret, 20s bitiş]`, açılış Fırın 6,
  eylem kilidi Fırın 12; 2426002 7 günlük çok sunuculu varyant config
  tabloları; aşama başına 4 sefer, 2 sürücü slot, 4 yağma, 3s cooldown'lu
  8'li liste, 600s soyulma aralığı, 4s `out_end_time`, 600061×1 yenileme
  bileti, özel kaynak 734; kaliteler 2=N..6=UR formasyon 2001..2005; 6 kalite
  satırı, 6. yenilemede SSR garanti; elmas 100..500; kaliteye göre
  102/103/104/105 + 734 basis ödülü; 800975..801000 drop tablolarıyla gün
  aralıklı random ödül; 5 destek ödülü; 820 rota; hata kodları
  12681..12709). Çizelge (estimated; client'ta takvim çapası yok): haftalık
  7 günlük döngü, sunucu günü 3 çapası → 4 aktif gün (aşama 1..4) + 3 boşluk
  günü. Seferler gerçek `req_world_march` type 23 (`extra.event_id/param1/
  param2`) ile yapılır ve `truck_escort` alt yapılı dünya march'ı oluşturur;
  yenileme ücretsiz → expert ücretsizleri → 600061 → 100/200/300/400/500
  elmas, satır 6 SSR garanti. NPC yağma listesi deterministik simülasyon
  havuzudur (gerçek rota/ödüller, güç oyuncu referans gücü × kalite çarpanı)
  ve dünya march'ı olarak push edilir; `plunder_fight` kazanınca kalan her
  basis/random yığınından %50 tavan çalar (aşama başına 4, araç başına 2,
  600s cooldown, UR için 1), kayıp sayaç/ödül harcamaz, `plunder_battle_report`
  gerçek `battle_report` binary'si döner. Destek birimleri: issue/modify/
  withdraw (kilit/işe alım durumları), 3 sanal ittifak üyesi + kendi birimi
  listesi, seferde helper formasyonu, allied NPC aracın oyuncunun birimini
  kiralaması ve `assist_reward` ödemesi (aşama başına en fazla 3). Tick
  varışları (`notify_refresh_truck_escort_info`, dünya march del), oyuncunun
  aracındaki deterministik NPC predator kontrollerini, destek işlerini ve
  bitiş aşaması/döngü sonu otomatik claim'i (`truck_escort_auto_claim` /
  `cycle_settle` audit) işler; `req_world_march_detail` truck ayrıntısı
  döner. Legacy fixture'lar önceki handler'lara delege edilir (init
  push/state yok). Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 29.
- **Alliance Mobilization (activity 2300001, tip 2300):**
  `tools/mobilization.py` + `tools/mobilization_config.json` (2310 görev
  satırı, 456 milestone = 4 grup × 5 lig, 30 personal + 28 alliance rank
  satırı, 18 gerçek para hediyesi, 5 lig, 27 skor seviyesi; görev tipleri
  122/133/135/139/150/151/156/157/158/166/167/275/282; expert 7006 skill
  70061 skor sandıkları 1500/3000/5000; drop 801211; mağaza 3401 para
  birimi 630300). Çizelge (estimated; resmi kadans aylık): haftalık Pazartesi
  00:00 UTC aktif 6 gün (stage 3) + Pazar settlement (stage 4), Pazartesi
  devri. 16 req + 4 cheat ucu (doğal cheat 3503, legacy features_more
  delegasyonu) ve `notify_mobilization_*` push'ları. Mekanik: ağırlıklı açık
  pano (`public_task_position` 14/14/14/17/20, 1800s yenileme), 2 kişisel
  özel slot (günde bir 200% + bir 120%, 120/300s bekleme, 500 elmasla
  anında, 510028 ile seçim, slot başına günde 2 tamamlama), 9 temel kabul +
  günde en fazla 10 satın alma (0/50/50/50/200/200/200/1000/1000/1000
  elmas), tek aktif görev, iptal hakkı yakar, tamamlama kişisel/ittifak
  skoru + 630300 Mobilization Coin verir (mağaza 3401 aktivite/settlement
  açık). Milestone tekli/toplu (bitmask 1 ittifak / 2 kişisel), son
  milestone + 200 puan sonrası sınırsız sandık, expert skor sandıkları skill
  seviyesine kilitli, Pazar settlement'ta final sıra, personal/alliance rank
  ödülleri, promotion/demotion (`grade_old` gösterimi), idempotent ve
  çevrimdışı güvenli. İlerleme kancaları: item tüketimi (122 açık item, hero
  shard tip 3, expert sigil tip 6, Fire Crystal Points 275, Gear/Charm
  material puanı 282), elmas harcama (101), hızlandırma dakikaları (133;
  inşaat/araştırma/eğitim/tedavi/herhangi), dünya toplama (166), canavar ve
  Polar Terror (139/156), kışla asker gücü (158), pet awakening puanı (167),
  Chief Gear/Charm skor farkı (150/151). Doğal tek oyunculu ittifak gerçek
  aid ile katılır (estimated; 15 üye kuralı esnetildi), 20'lik lig fıravunu
  19 deterministik NPC ittifakla doldurulur (estimated). Ayrıntı:
  `raporlar/PROJECT_STATUS.md` bölüm 30.
- **Brawl War / Wild Brawl (activity 2438001, tip 2438):**
  `tools/brawl_war.py` + `tools/brawl_war_config.json` (activity 2438001
  duration [172800, 86400] = 2 gün Fight + 1 gün Show; brawl_war_config:
  Fırın 25, 10 maç, 10 oyuncu, 600s savaş, 30s hazırlık, 30s hazır olma,
  10s bina işgali, yanma 1800s / 533/sn, outfire 100 elmas, fix 240 / 600s,
  kasa 60s'de 10, airdrop 120s, eşleşme pencereleri [2,4,9,11,14,16,19,21];
  4 bina 601 merkez (37,37) 7000/35 ve 602..604 (43,18)/(18,43)/(53,53)
  2000/10, 4 airdrop eşyası, 14 görev ve 3 zincirde 28 başarım, mağaza 2401
  para birimi 620288 Brawl Coin, 72 brawl hata adı). Çizelge (estimated;
  resmi kadans 4 hafta): haftalık Pazartesi 00:00 UTC Fight 48s -> Show 24s
  -> kapalı; Fight günlerinde 02-04, 09-11, 14-16, 19-21 UTC pencereleri.
  Doğal kapı: Fırın >= 25 + Hero Generation >= 3 (sunucu günü 113); init
  `notify_brawl_war_init` + `notify_brawl_war_player_init` yalnız
  Fight/Show'da (taze hesapta 56 push korunur). 28 req + 10 cheat ucu (doğal
  cheat 3503, legacy features_more delegasyonu). Tek oyunculu uyarlama
  (estimated): 10 kişilik oda = oyuncu + 9 deterministik NPC; NPC'ler
  ready_time içinde hazır olur, süre dolunca oyuncu hazırsa savaş başlar,
  değilse oda dağılır; 80x80 harita, 10 şehir, 4 bina (10s işgal, ilk
  kontrol bonusu, 35/10 puan/sn, savunucu 1.15x), kasa 150 birim @5/s
  (kısmi recall), airdrop march 1405/25 (tek aktif), NPC march/baskın
  simülasyonu; FireworkBullet (1800s yanma), FrozenBullet (10s dondurma +
  20s soğuma), FirstAidKit (%30 yaralı), SmokeBomb (20s gizlenme); duvar
  outfire/fix/cooldown; brawl hastanesi tedavi kuyruğu, hızlandırma, iptal,
  ücretsiz/elmaslı anında iyileştirme; score_rank, 4 MVP, mvp_like, 50
  kayıtlı geçmiş + sayfalama, görev/başarım ödülleri `experts._grant_pairs`
  (backpack + audit, elmas harcamaları ledger), mağaza 2401 doğalda yalnız
  Fight/Show açık, haftalık rollover kariyer/başarımları/kayıtları korur.
  Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 31.
- **Mia's Fortune / Divination Room (activity 2703001, tip 2703):**
  `tools/fortune_card.py` + `tools/fortune_card_config.json` (activity
  [172800, 0] = 2 gün; 600029 Fortune Token; 10 kartlık tahta: 28 dilek
  ödülünden (sürüm grubu 1 ve 101..106 için 4'er) seçilen dilek ağırlıklı
  konumda + 3/2/1/1/1/1 yan ödül 190 satırlık aşama havuzlarından; çekiliş
  maliyeti 1/2/3/4/6/8/12/15/20/25 token; sıfırlama 15/14/13/10/6/5/4/3/2/1
  (ilk tahta ve dilek bulunduktan sonra ücretsiz); x2/x3/x4/x5 çarpanları
  toplanır ve sonraki ödüle uygulanır, sonra 1'e döner; dilek açılışında
  kazanma kaydı + canlı ticker; 20/100/250/750 harcama kutuları; UTC günü
  başına ücretsiz hediye 600029x1 + kaynaklar; hata 10151). Çizelge
  (estimated; resmi aylık 2 gün): haftalık Cumartesi 00:00 UTC → Pazartesi
  00:00 UTC; sürüm grubu Fırın 31 altında 1, Fırın >= 31'de gün eşikleri
  [155,225,323,491,701,900] → 101..106. Doğal kapı Fırın >= 6 + açık pencere;
  `notify_fortune_card_init` read-only (taze hesapta 56 push korunur). 7 uç
  (legacy features_more delegasyonu) + 3 notify; state/audit; ödüller
  `experts._grant_pairs`; günlük integral sandıkları `daily.grant_boxes` →
  `fortune_card.on_daily_box` ile Fortune Token verir (40→1, 80→1, 120→1,
  160→2, 215→2, 270→5, 325→10). Ayrıntı: `raporlar/PROJECT_STATUS.md`
  bölüm 32.
- **Başkomutan Ekipmanı / Başkomutan Tılsımı (Chief Gear & Chief Charm):**
  `tools/lords_equipment.py` + `tools/lords_equipment_config.json` (906
  ekipman satırı = 6 parça × 151, güç 0..54 ve seviye içi stage'ler; 228 gem
  satırı = 3 tip × 76, güç 0..18 ve stage'ler; client
  `GetNextLordEquipmentId` / `GetNextLordGemId` zincirlerinin birebir aynısı;
  maliyetler 600021..600026/600051 backpack item'ları; sunucu günü kapıları
  ekipmanda ≥176/365, gemde ≥281/533). Doğal kapılar: görünürlük Fırın 20,
  ekipman Fırın 22, gem Fırın 25 + parça ekipman gücü > 0. 3 uç
  (`req_uplv_lords_equipment`, `req_uplv_lords_equipment_gem`,
  `req_set_lords_equipment_show`) + `notify_lords_equipment_info`; gerçek
  maliyet düşümü, `equipment.lords` / `lords_gems` / `lords_show` kalıcı
  state, audit (maliyet/gün/önce/sonra), `compute_power`'da gerçek config
  `combat`, mobilization 150/151 skor kancaları. Legacy fixture'lar
  features_gameplay'e delege edilir; taze doğal hesap 56 init push korur ve
  Fırın 20/22/25 öncesi üç uçta 3503 döner.
  `tools/test_natural_lords_equipment.py` **51** check (tam 1000→10540
  ekipman zinciri ve 3 tam gem zinciri dahil). Ayrıntı:
  `raporlar/PROJECT_STATUS.md` bölüm 33.
- **Fortress / Fort War (PivotFight, ittifak kale sezonu):**
  `tools/fort_war.py` + `tools/fort_war_config.json` (16 kale = 4 güçlü kale
  tip 21, faz 4'te açılır ve 2 puan + 12 kale tip 22, faz 1'de açılır ve 1
  puan; 304 NPC binası, 25 hedef satırı, 10 sezon ödül bandı 1..88+, 19 grup ×
  16 kale × 8 faz = 2432 özel ödül satırı, 4 drop tablosu 800501..800504, 12
  Phaethon NPC gücü: 10,49M minor / 53,05M güçlü kale; UTC savaş saatleri
  [3,9,13,14,17], 2 saatlik savaş). Haftalık sezon (estimated sınırlar):
  Pazartesi önizleme, Salı 00 → Cuma 00 başvuru (`start_week_day=2`), Cuma
  savaş, Cumartesi-Pazartesi koruma/dağıtım; sezon 8 hafta; sezon 1'de
  `index=phase`, sonrasında `max(4,phase)`. Doğal kapılar: gerçek ittifak üyesi
  (değilse 8315), ittifak seviyesi ≥ 4 (8302), başvuru/iptal/dağıtım için rank
  ≥ 4 (8301); taze hesap 56 push korur, nitelikli ittifak
  `notify_fortwar_activity_init` alır. 13 istek + 3 cheat ucu (doğalda 3503) +
  6 bildirim. Başvuru 3 farklı slot ister; manuel limit her kale tipinden 1 ve
  toplam en fazla 2; sahip kaleler otomatik başvurur (iptal 8308). Cuma
  savaşları slot bitişinde deterministik çözülür: `compute_power` vs
  `monster_power × 0.15` (solo ölçek, estimated); sahip kaleler otomatik
  savunur. Kazanınca 800501/800502/800504 drop'ları `experts._grant_pairs` ile
  verilir, fazın özel havuzu ve 800503 savaşçı sandıkları tanımlanır; sahiplik /
  occupy_history / war_records / üye hedef merdiveni ve audit güncellenir. R4+
  ganimet dağıtımı (`req_fortwar_dispense_rewards`) zaman aralığı, sahiplik,
  tek item tipi, havuz ve üye başı cap kurallarını uygular (8303..8315) ve
  dağıtım kayıtlarını yazar. Faz devrinde sahip kalelerin `integrals`
  {21:2, 22:1} puanı sezon hedefine eklenir; 8. faz sonunda eşleşen bant
  "Fortress Season Reward" postasıyla gönderilir ve tüm kaleler NPC'ye döner.
  Offline catch-up kaçırılan her haftayı sırayla işler (otomatik başvuru →
  savaşlar → puanlar → sezon postası). Legacy fixture'lar önceki handler'lara
  delege eder. `tools/test_natural_fort_war.py` **71** check. Ayrıntı:
  `raporlar/PROJECT_STATUS.md` bölüm 35.
- **Triangle War / Strongest Kingdom (activity 2920001, tip 2920) — aktivite
  katmanı:** `tools/triangle_war.py` + `tools/triangle_war_config.json`
  (`strongest_king_base_conf`: Vote 2 gün + SignUp 2 gün + Matching 1 gün +
  Fighting 1 gün = `activity_prefab` süresi 6 gün; 5 `match_time_stage` slotu
  [7200,43200,50400,68400,75600], savaş limiti 30, yedek limiti 10, troop_num
  3, oy için Fırın 16, legion 2 kapısı ittifak lv 6 + 40 haftalık giriş; 3
  ittifak sıra ödülü, 7 kişisel sıra ödülü, 30 exploit satırı, 4 savaş koşulu,
  94 bina + 94 harita konumu + `from`/`bidirect` alanlı 126 kenar + 28 NPC +
  30 hızlandırma item'ı). Haftalık estimated çizelge: Pazartesi 00 UTC Vote
  (Pzt-Sal) → SignUp (Çrş-Prş) → Matching (Cum) → Fighting (Cmt) → Pazar
  kapalı. 22 istek ucu: vote, vote_notice, vote/request mail, sign_up,
  login_weekly, allowed_alliance, dispatch, dispatch_operator, onekey_dispatch
  (faz > 1), ask/forbid_for_battle, appoint_commander, records,
  get/set_formations, get_show_info, player/alliance_settle, player_score,
  like_mvp, get_history. Doğal kapılar: ittifak yoksa 1507 (state/audit yok,
  taze 56 push); manager işlemleri R4+ (1508); oy/ask/forbid/one-key Fırın 16
  ister (3503). Başvuru 1..4 farklı zaman slotu, savaşçı/yedek limitleri ve
  yasaklı listesi doğrulanır, sahip olunan kahramanlarla formasyon, komutan
  slotları, kronolojik operasyon kayıtları ve settlement uygulanır. Fighting
  başında yerel hesap savaşçı/yedekse **solo NPC korumalı savaş alanı** açılır
  (`is_bye=false`, client giriş şartı için `match_count=max(gerçek,15)`,
  gerçek 94 bina/126 kenar/28 NPC config haritası, NPC gücü ×0.15 estimated):
  19 istek ucu (enter_warzone, map_info, del_watch, march_move, march_rush,
  march_retreat, march_revive, march_speedup, battle_speedup,
  march_conscription, march_dismiss, quit_warzone, score_rank,
  apply_for_lord, appoint_lord, get_player_info_by_appoint,
  get_building_battle_report, get_building_battle_report_detail, heartbeat) +
  harita/march/bina/sonuç bildirimleri. Dolu her kayıtlı formasyon için base
  101'de çalışan march yaratılır (tam 3×100000 asker, güç = oyuncu gücü /
  formasyon sayısı); `triangle_war_edge` üzerinde Dijkstra yol + kenar başına
  yakıt, 180/1200/2400/3600s savaş aşamalarıyla `unlock_stage` kilidi, NPC
  savaşı `fight_time` sonra (merkez 5s, dış 10s); kazanma binayı alır + ilk
  fetih `extra_goal` (merkez 50000) + %10 kayıp, kaybetme %60 kayıp + 60s
  otomatik revive; manuel revive kalan saniye başına 600 yakıt; conscription
  `ceil(eksik×0.12)` yakıt; 30 gerçek speedup item'ı veya başlayan dakika
  başına 5 elmas (estimated); battle_speedup 5000 elmas/-1s. Skor client
  `GetScore`: sahip olunan bina başına `capture_goal × floor(tutulan saniye)`
  + extra skor. Savaş alanı sonunda rank1 ittifak + rank1 kişisel + exploit
  aralığı ödülü birleşik `Triangle War Reward` postasına yazılır,
  `notify_triangle_war_warzone_result`/camp/info/yeni posta push edilir,
  history skor map + MVP ile arşivlenir; offline catch-up (hiç girilmemiş
  savaşçı için yalnız ittifak ödülü ve hafta devri dahil) ensure_state/tick
  içinde çözülür. Yerel savaşçısı olmayan imzalı legion eski config **bye**
  akışını korur (`Triangle War Bye Reward`, yalnız ittifak postası; rakip
  ittifak/oyuncu uydurulmaz). Doğal mail receive kaynakları resources+ledger'a,
  item'ları backpack'e ekler; Pazartesi devrinde cycle state sıfırlanır,
  formasyonlar korunur. Gerçek ittifakta login init push'una
  `notify_alliance_triangle_war_info` eklenir (taze hesap 56 push'ta kalır;
  nitelikli truck escort testi 58 bekler). 6 cheat ucu doğalda 3503; legacy
  fixture'lar 22 + 19 ucu önceki handler'lara delege eder.
  `tools/test_natural_triangle_war.py` **130** check. Ayrıntı:
  `raporlar/PROJECT_STATUS.md` bölüm 36-37. Solo varsayımlar (NPC ×0.15,
  %10/%60 kayıp, `match_count` gevşetmesi, deterministik NPC seçimi
  `bid % rows`, elmas hızlandırma fiyatı) estimated işaretlidir; rakip
  ittifak/oyuncu olmadığından yalnız rank1 / group1 ödülleri ulaşılabilir.
- **Frostfire Mine / Frostfire War (MineWar, activity 2417001):**
  `tools/frostfire_war.py` + `tools/frostfire_war_config.json`
  (`tools/gen_frostfire_war_config.py`; 16 `frostfire_war_*` + 6 `mine_war_*`
  tablosu, `activity_prefab[2417001]`, `systemconfig.world_march`,
  `world_common_def`, `errcode`, Kathy 7009 ve 30 speedup item'dan üretilir).
  Fırın 16+ doğal hesaplarda sunucu açılış gününe çapalı 7 günlük döngüde
  etkinlik günü (`activity_interval_time=7`, estimated), 7 UTC slot
  [2,5,11,14,16,18,21]; başvuru T-600 öncesi, savaş T..T+1800 (ilk 180s
  hazırlık, Smelter T+1380'de açılır, toplam 30 dk). 23 istek ucu (apply,
  enter_warzone, map_info, move_city, del_watch, march, exit_warzone,
  player_record, march_recall, march_speedup, march_off_work, score_rank,
  set_prefab, learn_skill, use_skill, center_rank, resource_info,
  search_monster, march_detail_4_player_situation, get_collect_reward,
  building/march_send_map_expression, self_score_rank) + 3 cheat (doğalda
  daima 3503) + 24 notify şeması. 240x240 harita: Smelter (115,115), yasak
  bölge [109..129]^2, 36 damar (18 Lv1 + 12 Lv2 + 6 Lv3; korumalar
  315k/1.95M/18.81M; 8640/17280/34560 üretim, 8/16/32 hız; dead_drop
  4000/5000/6000), 36 Mine Patrol (Lv1/Lv2, 75/150 Frostfire XP, önerilen güç
  315k..106.92M) ve 6 Vein Outburst (savaş başına 6×4000, 200/s; markalar
  [590,650,710,1190,1250,1310] + 10s omen, 240s ömür). March'lar: 801 pickup
  (formasyonsuz, ayrı kuyruk, tag 3), 802 patrol, 803 damar koruma/savaş +
  toplama, 804 Smelter, 805 burst; 6 genel kuyruk (`world_march.march_max`),
  1 Smelter, 1 pickup. Gerçek formasyon doğrulaması (sahip olunan/yaralı
  olmayan kahraman, 3 asker tipi, kapasite 500 + skill 3 ile 12000),
  NPC `recommendPower` ile deterministik güç savaşı (skill 9 aktifken +%66,
  Kathy 70091 bonusu), 300s kahraman yaralanması (skill 8 -%30), 60s aktif
  skill cd, 240s ilk ücretsiz taşınma + 360s cd, 5 ücretli taşınma (610104
  ×1..×5). Toplama başlangıçta hızı dondurur (skill 7 +%15, aktif skill 10
  +%50 çalışan march'ı anında yeniden tabanlar, Kathy 70092 seviye başına
  +%6), DoingOrichalcos olarak birikir ve tükenme/recall'da tag 1'e banklanır;
  skor tag 1..9 `MineWarDefine.ScoreTag` ile eşleşir. Smelter sırası tutulan
  saniye ×1000; settlement'ta occupation_rank[1]=100000 tag 4'e eklenir,
  `warzone_day` bandına göre `frostfire_war_gather_rank` sıra ödülü
  (second_type 122), Kathy 70093/70094 200.000 eşiği bonusu (second_type 373)
  postalanır; toplama görevleri event sonuna kadar `get_collect_reward` ile
  alınabilir (alınmayan tamamlanmış görevler gün devrinde tek birleşik
  postayla second_type 123 gönderilir); `player_record` geçmişi arşivlenir ve
  `notify_frostfire_war_warzone_result` push edilir. 10 Frostfire Skill (slot
  başına iki dal, eşikler 200/500/900/1500/2300) XP ile birlikte UTC gece
  yarısında sıfırlanır; formation prefab'ları korunur. Login push'u
  `notify_frostfire_war_player_init` yalnız doğal + Fırın 16+ + etkinlik
  gününde eklenir (taze Fırın 1 hesabı 56 push'ta kalır; Fırın 19 garden
  testi bu push için 58→59 güncellendi). Legacy (non-natural) state önceki
  handler'lara delege eder. `tools/test_natural_frostfire_war.py` **162**
  check PASS; tüm push/response'lar sproto encode/decode ile doğrulanır.
  Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 38. Solo/estimated varsayımlar
  (etkinlik günü çapası, harita yerleşimi, 4.0 hücre/s taban hız,
  deterministik savaş gücü, tek oyunculu skill 5/6 tetikleyicileri, Kathy
  yüzdeleri) kod ve config notlarında işaretlidir; rakip Chief uydurulmaz.
- **SLG 3 League / 3-Team Champion (activity 2980001, tip 2980):**
  `tools/slg3_league.py` + `tools/slg3_league_config.json`
  (`tools/gen_slg3_league_config.py`; 11 `slg_3_league_*` tablosu,
  `slg3_team_champ_process`, `activity_prefab[2980001]`,
  `systemconfig.world_march`, `game_proto_errcode`). Sunucu açılış UTC gece
  yarısına çapalı 8 günlük döngü (`activity_prefab` süresi
  [86400,172800,86400,86400,126000,133200] = önizleme 1g, başvuru 2g, eleme
  1g, nakavt 1g, final 35s, gösterim 37s; çapa estimated), Fırın 30+ kapısı.
  24 istek ucu (apply, save/swap_formation, set/check_manifesto, get_rank,
  get_match_info, schedule, get_kids, get_player_info, like,
  get/set/check_champion_manifesto, get_champion_info, get_match_result,
  get_battle_result_overview, get_battle_report, share_report_detail,
  get_all_qua_win_reward, guess_add/get_info/get_history/cancel,
  get_task_reward) + 7 cheat (doğalda daima 3503) + 6 notify şeması. 63
  maçlık plan (nakavt 8 grup × 7 = id 1..56; final id 57..63), 10 eleme turu
  (`qualifiers_start=43200`, 1 saat aralık, 900s settlement), nakavt
  +10/16/22s, final +11/23/35s, savaş öncesi 60s formasyon kilidi ve 900s
  settlement, 10 galibiyet ödülü, 7 kişisel sıra ödülü, 5 krallık satırı, 26
  war group, 2 görev grubu / 70 görev (tip 105 giriş günü, 120 ittifak
  bağışı, 137 meat 102 toplama, 160 Polar Terror, 133 hızlandırma dakikası),
  55 `err_slg_3_league_*` kodu. 3 formasyon × 3 kahraman + 3 asker tipi,
  kapasite 500 + 100000 = 100500 (istemci sayıları orantılı ölçeklenir), güç
  = kahraman (lv*1200+star*10000) + asker tier gücü, gerçek kahraman/asker
  sahiplik doğrulaması, deterministik 3v3 röle savaş motoru (en fazla 5
  raund, nakavt/finalde best-of-3), iki gerçek taraflı maçlarda
  `battle_result_overview` + gerçek `battle_report` binary; eleme galibiyet
  ödülü toplu talebi; katılım/Top64/eleme/yenilgi/şampiyon/rank1 postaları
  (second_type 343/355/344/371/370/354/346); guess kuralları (bahis item
  700101, maç başına min 1 / max 200, 5 maç, 300s iptal bekleme, odds 2,
  kazanç/kayıp postası 341/342) ve like (limit 3, ödül 100003×1, kendine
  like 40976). Mağaza 2601 başvuru başlangıcından gösterim sonuna kadar Fırın
  30+ ile açılır, 16 gerçek ürününü gösterir ve sezon devrinde alım
  sayaçlarını sıfırlar. Tek gerçek hesap politikası: rakip Chief/NPC oyuncu
  uydurulmaz; başvuran oyuncu gerçek bracket maçlarını hükmen galibiyetle
  geçer (elemelerde formasyonsuz 3 yenilgi veya nakavt/finalde formasyonsuz
  tur hükmen yenilgi), bu nedenle guess paneli boş kalır ve yerel şampiyon
  gerçek kuralla kendine like veremez; krallık sıralama ödülü postalanmaz.
  Solo/estimated varsayımlar (döngü çapası, savaş gücü/modeli, eleme puan
  oranları, kayıp oranı yorumu, iptal bekleme, manifesto kelime filtresi)
  kod/config içinde işaretlidir. `tools/test_natural_slg3_league.py` **114**
  check PASS; tüm push/response'lar sproto encode/decode ile doğrulanır.
  Ayrıntı: `raporlar/PROJECT_STATUS.md` bölüm 39.
- **Raporlar (Türkçe):** `raporlar/` klasöründe `README.md` (dizin),
  `PROJECT_STATUS.md` (tamamlanan/kalan işler, testler, riskler) ve
  `DURUM_RAPORU.md` (analiz + durum raporu) bulunur.
- **Bağımlılık yok:** Yalnızca Python standart kütüphanesi.

---

## Gereksinimler

| Gereksinim | Açıklama |
|---|---|
| **Python 3.10+** | 3.12 ile test edilmiştir. Ek `pip` paketi gerekmez. |
| **Sunucu dosyaları** | `tools/` ve `research/` klasörleri aynı düzenle korunmalıdır. |
| **Ağ** | Telefon/emülatör bu sunucuya TCP ile ulaşabilmelidir. |
| **İstemci yönlendirmesi** | Orijinal istemcinin trafiği bu sunucuya yönlendirilmelidir (aşağıya bakın). |

Windows Güvenlik Duvarı ilk çalıştırmada Python için bağlantı izni sorarsa
**İzin Ver**'e basın.

---

## Kurulum ve Çalıştırma

### Windows

```bat
start.bat
```

veya doğrudan:

```powershell
python tools\mock_server.py --host 0.0.0.0 --port 30101
```

### Linux / macOS

```bash
chmod +x start.sh
./start.sh
```

veya doğrudan:

```bash
python3 tools/mock_server.py --host 0.0.0.0 --port 30101
```

Başarılı başlatta konsolda şu satır görünür:

```
[server] listening on 0.0.0.0:30101 crypt=mirror
```

- `--host 0.0.0.0` → telefonunuzun/başka cihazın bağlanabilmesi için tüm ağ
  arayüzlerini dinler. Yalnızca aynı bilgisayardan test edecekseniz varsayılan
  `127.0.0.1` yeterlidir.
- `--port 30101` → istemci yönlendirmenizle aynı port olmalıdır (varsayılan 19401).

### Komut Satırı Seçenekleri

| Seçenek | Varsayılan | Açıklama |
|---|---|---|
| `--host` | `127.0.0.1` | Dinlenecek ağ arayüzü. |
| `--port` | `19401` | TCP portu. |
| `--crypt` | `mirror` | Yanıt/push şifrelemesi: `mirror`, `plain`, `xor`, `rc4`. |
| `--state` | `tools/mock_state.json` | Kalıcı state JSON yolu (SQLite kardeş `.db` dosyasıdır). Boş = yalnızca bellek. |
| `--fresh-state` | kapalı | Başlamadan önce state JSON dosyasını siler. |
| `--midgame-start` | kapalı | Eski Fırın-22 fixture'ını (legacy test uyumluluğu) kullanır; varsayılan doğal Fırın 1 başlangıcıdır. |
| `--secret-key` | `WOS_MOCK_SECRET!` | `loginauth` oturum anahtarı (metin veya hex). |
| `--init-delay` | `0.35` | Giriş push paketi ile `req_loaddata` yanıtı arasındaki bekleme. |
| `--no-init-pushes` | kapalı | Giriş push paketini göndermez (eski davranış; test). |
| `--no-push-base-info` | kapalı | `req_loaddata` sonrası `notify_base_info` push'unu kapatır. |

### Ortam Değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `WOS_STATE` | `tools/mock_state.json` | `--state` verilmezse kullanılacak state yolu. |
| `WOS_DB` | `1` | `0` yapılırsa SQLite kapatılır, yalnızca JSON kullanılır. |
| `WOS_DB_PATH` | state ile aynı ad, `.db` | SQLite dosya yolu. |
| `WOS_BACKUP_DIR` | `<state_dir>/backups_auto` | Otomatik yedek klasörü. |
| `WOS_BACKUP_INTERVAL` | `600` | Otomatik yedek aralığı (saniye). |
| `WOS_BACKUP_KEEP` | `30` | Tutulacak yedek sayısı. |
| `WOS_BUILD_TIME_SCALE` | `0.01` | İnşa/araştırma süre ölçeği. |
| `WOS_BUILD_TIME_CAP` | `300` | İnşa/araştırma üst süre sınırı (saniye). |
| `WOS_SOLDIER_INIT` | `1` | `0` ise girişte asker/kışla push'ları gönderilmez. |

---

## Dosya Yapısı

```
WOS-Private-Server/
├─ tools/
│  ├─ mock_server.py                # TCP sunucu, protokol, giriş push'ları, CLI, tick zinciri
│  ├─ pysproto.py                   # Sproto encode/decode + sproto_pack + XOR/RC4
│  ├─ game_state.py / game_db.py    # Kalıcı state (SQLite + JSON ayna), ledger/audit/request_log
│  ├─ live_state.py                 # Init push paketi ve state -> payload dönüşümleri
│  ├─ features.py                   # Şehir, araştırma, kahraman, ordu, ittifak, posta vb.
│  ├─ features_more.py              # Etkinlik/ödül aileleri (939 proto, stateful motor)
│  ├─ features_live.py              # Kuyruklar, dünya haritası, march, Sunfire, arena, mağaza
│  ├─ features_gameplay.py          # Işınlanma, online ödül, pet, eşya kullanımı, öneri kutusu
│  ├─ features_war.py               # SvS, Supremacy/Capital War temel, etkinlik durumları
│  ├─ capital_war.py                # Capital War başkanlık: yetenek/ihsan/ofis/seçim (config'li)
│  ├─ supremacy.py                  # Supremacy War: guess/feast/gift/shop/savaş alanı
│  ├─ arsenal_war.py / arsenal_league.py / arsenal_battle.py / arsenal_battlefield_config.py
│  ├─ alliance_*.py, daily.py, economy.py, experts.py, explore.py, hero*.py,
│  │  heroes.py, homeland.py, hospital.py, labyrinth.py, pets.py, pet_adventure.py,
│  │  radar.py, research.py, travel.py, travel_achievements.py, vip.py, arena.py,
│  │  legacy_cleanup.py, alliance_chests.py
│  ├─ refine_science.py             # Firecrystal/Spar + Refine Science ağaçları (ortak kuyruk)
│  ├─ refine_science_config.json    # 30+69 tech, 264+1662 seviye, kurallar
│  ├─ spar_purify.py                # Crystal Refining Lab 336: purify / super purify
│  ├─ spar_purify_config.json       # 9 günlük kademe, 5 haftalık aralık, kapılar
│  ├─ spar_laboratory.py            # Spar Laboratory etkinliği 2602001..2602004
│  ├─ spar_laboratory_config.json   # 4 faz: görev, hediye, takas, çizelge
│  ├─ fire_crystal_leak.py          # FireCrystalLeak (Flame and Fangs) 2705001
│  ├─ fire_crystal_leak_config.json # 8 tablo, 76 mağaza satırı, tip-11 havuzu, çizelge
│  ├─ firecrystal_week.py           # Firecrystal Science Week görevleri 30311-30315
│  ├─ firecrystal_week_config.json  # 4 grup, 9 görev, 36 ödül, 16 sandık
│  ├─ polar_expedition.py           # Polar Expedition / Journey of Light 2937001
│  ├─ polar_expedition_config.json  # 4 ekip, sandıklar, düşüşler, ödüller, çizelge
│  ├─ truck_escort.py               # Tundra Trade Route / Truck Escort 2426001
│  ├─ truck_escort_config.json      # kaliteler, ödüller, droplar, 820 rota, hatalar
│  ├─ mobilization.py               # Alliance Mobilization 2300001
│  ├─ mobilization_config.json      # 2310 görev, 456 milestone, sıralar, mağaza/drop tabloları
│  ├─ brawl_war.py                  # Brawl War / Wild Brawl 2438001
│  ├─ brawl_war_config.json         # 4 bina, 4 airdrop eşyası, 14 görev, 28 başarım, mağaza 2401
│  ├─ fortune_card.py               # Mia's Fortune / Divination Room 2703001
│  ├─ fortune_card_config.json      # 28 dilek, 190 havuz satırı, 70 konum satırı, bilet/hediye/kutular
│  ├─ lords_equipment.py            # Başkomutan Ekipmanı / Tılsımı (lords equipment / gems)
│  ├─ lords_equipment_config.json   # 906 ekipman + 228 gem satırı, next zincirleri, gün kapıları, maliyetler
│  ├─ fort_war.py                   # Fortress / Fort War (PivotFight, ittifak kale sezonu)
│  ├─ fort_war_config.json          # 16 kale, 304 bina, 25 hedef, 2432 özel ödül, drop tabloları
│  ├─ triangle_war.py               # Triangle War / Strongest Kingdom 2920001 (aktivite + solo warzone)
│  ├─ frostfire_war.py             # Frostfire Mine / Frostfire War (MineWar 2417001)
│  ├─ slg3_league.py             # SLG 3 League / 3-Team Champion 2980001
│  ├─ triangle_war_config.json      # oy/başvuru kuralları, ödüller, 94 bina, 126 kenar, NPC'ler, 30 speedup item
│  ├─ gen_refine_science_config.py  # crystal bilimleri config üreticisi (client chunk)
│  ├─ gen_spar_purify_config.py     # spar purify config üreticisi
│  ├─ gen_spar_laboratory_config.py # spar laboratory config üreticisi
│  ├─ gen_fire_crystal_leak_config.py # firecrystal leak config üreticisi
│  ├─ gen_firecrystal_week_config.py # firecrystal week config üreticisi
│  ├─ gen_polar_expedition_config.py # polar expedition config üreticisi
│  ├─ gen_truck_escort_config.py    # truck escort config üreticisi
│  ├─ gen_brawl_war_config.py       # brawl war config üreticisi (client chunk)
│  ├─ gen_fortune_card_config.py    # fortune card config üreticisi (client chunk)
│  ├─ gen_lords_equipment_config.py # başkomutan ekipman/tılsım config üreticisi (client chunk)
│  ├─ gen_fort_war_config.py        # fortress / fort war config üreticisi (client chunk)
│  ├─ gen_triangle_war_config.py    # triangle war / strongest kingdom config üreticisi
│  ├─ gen_frostfire_war_config.py   # frostfire war / mine war config generator
│  ├─ gen_slg3_league_config.py     # slg3 league / 3-team champion config generator
│  ├─ gen_shop_sp_fields.py         # store_item_sp_conf count/refresh_condition eki
│  ├─ *_config.json / build_levels.json / hero_skills.json / mock_guides.json /
│  │  shop_catalog.json / hero_recruit_data.json / troops_config.json
│  └─ (çalışma zamanında oluşur) mock_state.json, mock_state.db, backups_auto/
├─ research/
│  ├─ game_proto_game_proto_c2s.txt # İstemci -> sunucu sproto şeması
│  ├─ game_proto_game_proto_s2c.txt # Sunucu -> istemci sproto şeması
│  └─ endpoints_catalog.json        # Uç nokta kataloğu (genel işleyiciler)
├─ raporlar/
│  ├─ README.md                     # Rapor dizini (Türkçe)
│  ├─ PROJECT_STATUS.md             # Tamamlanan/kalan işler, testler, yol haritası
│  └─ DURUM_RAPORU.md               # Analiz ve durum raporu
├─ start.bat / start.sh
├─ requirements.txt
├─ LICENSE (Apache-2.0)
└─ README.md
```

Çalışma zamanı dosyaları (`tools/mock_state.json`, `tools/mock_state.db*`,
`tools/backups_auto/`, `tools/fresh_state*.json`, `__pycache__/`) `.gitignore`
ile dışlanır.

---

## Durum (State) Yönetimi

- İlerleme `tools/mock_state.json` + `tools/mock_state.db` dosyalarındadır; ilk
  kayıtta otomatik oluşur.
- **Tam sıfırlama:** sunucuyu durdurup `tools/mock_state.json`,
  `tools/mock_state.db`, `tools/mock_state.db-wal`, `tools/mock_state.db-shm`
  dosyalarını silin (veya `--state C:\yol\yeni.json` ile yeni bir dosya verin).
  Yalnızca JSON'u silmek yetmez; SQLite snapshot'ı geri yükler.
- Farklı durum dosyası: `--state C:\yol\durum.json`
- Sunucu kapalıyken JSON elle düzenlenebilir; JSON daha yeniyse açılışta
  SQLite'a içe aktarılır.
- Denetim: `tools/mock_state.db` içinde `request_log`, `audit_log`,
  `resource_ledger` tabloları; kaynak harcamaları/ödülleri gerekçe ve ref ile izlenir.

---

## Oyun İstemcisini Yönlendirme

Bu sunucu, resmi sunucu adresine giden bağlantının kendi bilgisayarınıza
yönlendirilmesiyle çalışır. Orijinal istemci hedef adresi kendi içinde belirlediği
için cihaz tarafında basit bir TCP yönlendirmesi (NAT) yeterlidir:

1. Telefon ve bilgisayar aynı Wi-Fi ağında olsun.
2. Bilgisayarın yerel IP'sini öğrenin (ör. `192.168.1.107`).
3. Sunucuyu tüm arayüzlerde, yönlendirdiğiniz portla başlatın:
   `python tools\mock_server.py --host 0.0.0.0 --port 30101`
4. İstemcinin ilgili portunu bilgisayarınıza yönlendirin. Root'lu Android
   cihazda kullanılan örnek (cihazın kendi NAT tablosunda çalıştırılır):

   ```sh
   iptables -t nat -A OUTPUT -p tcp --dport 30101 -j DNAT --to-destination 192.168.1.107:30101
   ```

   (Windows/emülatörde port proxy veya sanal ağ ayarlarıyla aynı yönlendirme yapılabilir.)
5. Oyunu açın; bağlantı bilgisayarınızdaki sunucuya düşer. Konsolda
   `accepted ...`, `loginauth ...`, `RESPONSE req_loaddata ...` satırlarını görürsünüz.

> Oyun güncellemesi protokol şemasını değiştirebilir; bu sunucu **1.35.46**
> istemcisi için hazırlanmıştır.

---

## Sorun Giderme

| Belirti | Çözüm |
|---|---|
| `Address already in use` | Aynı portu kullanan süreci kapatın veya `--port` ile başka port seçin. |
| Telefondan bağlanmıyor | `--host 0.0.0.0` kullandığınızdan, güvenlik duvarının izin verdiğinden ve cihazların aynı ağda olduğundan emin olun. |
| Eksik modül / `FileNotFoundError` | `tools/` ve `research/` klasörlerini eksiksiz kopyaladığınızdan emin olun; sunucuyu depo kökünden çalıştırın. |
| İlerleme kaydedilmiyor | State klasörünün yazma izni olduğundan emin olun. |
| Bozuk denemeden sonra temiz başlangıç | Sunucuyu durdurup `tools/mock_state.json` + `tools/mock_state.db*` dosyalarını silin (bkz. Durum Yönetimi). |
| Arayüz boş / girişten sonra takılma | Konsol ve `err.log` çıktısındaki Python hatasına bakın; state dosyası yeni sürümle uyumsuzsa temiz başlangıç yapın. |

- **All-events-open operator mode (section 72):** `tools/event_force.py` +
  state flag `all_events_open` + `events_force_base_ts` force the 14 calendar
  events and 22 cycle/eligibility events active simultaneously through their
  real config, handlers and persistent state (36 modules wired; default natural
  schedule unchanged when the flag is absent). Login init grows from 57/61 to
  120/122 pushes (all schema-encoded); test_natural_all_events_open.py 22 checks
  PASS, 62/62 natural tests PASS, smoke 2089/2089 legacy + natural. PC hosts and
  Nox guest hosts map six Whiteout domains to 127.0.0.1; Nox uses adb reverse
  30101 + 30443, iptables 443 -> 30443, mock CA `14c2ab61.0` and host
  `mock_cdn.py` 30443 for the version check. Live server PID 15496, CDN PID
  10440; real Nox login/UI verification pending. Honest limits: this is an
  operator showcase mode, alliance actions still need a real alliance, payment
  provider still absent, Nox remount/iptables/reverse reset on emulator reboot.
- **Puzzle event-ready producers (section 73):** 9 of the 35 event-ready task
  types (109 of 351 tasks) are now fed by real module hooks: pets active skill
  use (259), truck escort claims (178), Frostfire Orichalcum collection/bank
  (220), Fort War simulated battles (227), Arsenal League season signup (255),
  Arsenal personal points (256), match/champion stake amounts (265), Alliance
  Showdown final-round win (225) and Capital War president transition (221).
  `puzzle_config` support: 518 live (409 + 109), 242 event-ready (26 types),
  84 unsupported (217/246/257/258); `wired_producers` evidence map added.
  test_natural_puzzle_producers.py 16 checks, test_natural_puzzle.py 208,
  63/63 natural tests, smoke 2089/2089 legacy + natural. Live server PID 8116
  (CDN 10440), state sha256 5E3739E6... unchanged on deploy. Honest limits:
  remaining 26 event-ready types have no real event module yet (no fabricated
  progress); Supreme President office 14 stays event-ready; reliance on
  natural puzzle unlock (Furnace 10 + server day 10) untouched.

---

## Yasal Uyarı

- Bu proje **resmi değildir**; Century Games veya herhangi bir iştirakiyle
  bağlantılı değildir, onlar tarafından onaylanmamıştır.
- Tüm oyun isimleri, protokol şemaları, oyun içi config/veriler ve ilgili
  materyaller hak sahiplerine aittir.
- Depodaki kod ve veriler yalnızca **eğitim, güvenlik araştırması ve kişisel
  test** amacıyla sunulmuştur. Ticari kullanım veya çevrim içi hizmetlerde
  kötüye kullanım amaçlanmamıştır.
- Kullanımdan doğabilecek sorumluluk kullanıcıya aittir.
