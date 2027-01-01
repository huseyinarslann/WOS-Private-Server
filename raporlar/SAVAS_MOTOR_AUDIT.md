# Savaş / PvP Motor Entegrasyonu Denetimi (02.01.2027, Bölüm 85 sonrası)

Amaç: Hangi PvP/savaş uçlarının orijinal savaş motoruna (`tools/battle_engine.py` + `tools/battle_stats.py`)
bağlı olduğunu, hangilerinin hâlâ placeholder/hash/projeksiyon olduğunu ve `battle_report` /
`battle_troops_info` alanlarındaki eksikleri tek yerde listelemek.

## 1) Aktif motor entegrasyonu olan savaş akışları

| Modül | Akış | Motor kullanımı | Rapor / wire |
|---|---|---|---|
| `arena.py` | Arena (PvP savunma takımı) | `make_battle` + `simulate` (battletype 2) | `battle_troops_info` wire (`me_expert_effect_map`), `get_battle_data` |
| `arena_slg.py` | Expedition Arena (PvP + robot) | `make_battle` + `simulate(with_units)` (battletype 5) | Tam `battle_report` (`build_report_payload`), `battle_data` wire, `report_payload` kalıcı |
| `explore.py` | Adventure / Explore checkpoint | `make_battle` + `simulate` (battletype 1) | `battle_troops_info` wire (`me_expert_effect_map`) |
| `radar.py` | War Intel | `make_battle` + `simulate` (battletype 1) | `battle_troops_info` wire (`me_expert_effect_map`) |
| `features_live.py` | Dünya PvP / dünya savaşları | `make_battle` + `simulate` (battletype 2) | `battle_troops_info` wire (`me_expert_effect_map`) |
| `travel.py` | ClimbTower | `make_battle` + `simulate` | Wire yok (yalnız sonuç) |
| `truck_escort.py` | Truck Escort / plunder | `duel_with_power` + `build_report_payload` (battletype 7) | Tam `battle_report` + `battle_data` |
| `triangle_war.py` | Triangle War | `duel_with_power` + `build_report_payload` (battletype 7) | Tam `battle_report` (building detail) |
| `slg3_league.py` | SLG3 League 3v3 relay | `make_battle` + `build_report_payload` (battletype 7) | Tam `battle_report` |
| `alliance_showdown.py` | Alliance Showdown dalgaları | `make_battle` + `build_report_payload` (battletype 26) | Tam `battle_report` (wave/round) |
| `arsenal_war.py`, `arsenal_league.py` | Arsenal War / League maçları | `make_battle` + `simulate` | `match_engine` özeti (rapor/wire endpoint'i yok) |
| `arsenal_battle.py`, `fort_war.py`, `frostfire_war.py`, `brawl_war.py` | Arsenal Battle, Fort, Frostfire, Brawl War | `duel_with_power` (battletype 2) | Sonuç + `wire` (`me_expert_effect_map`); tam `battle_report` yok |
| `supremacy.py` | Supremacy War spire contest'leri | `make_battle` + `simulate(with_units)` (**battletype 801 Supremacy_War_Guard**) | Tam `battle_report` + `battle_troops_info` (`enemy_expert_effect_map`), `battle_reports` state + audit |
| `supremacy.py` | Supremacy War capital/palace contest'leri (Bölüm 82) | `make_battle` + `simulate(with_units)` (**battletype 802 Supremacy_War_Palace**) | Tam `battle_report` + `battle_troops_info` (`enemy_expert_effect_map`), `battle_reports` state + audit |
| `base_war.py` | Base War / Castle Battle (Bölüm 83) | `make_battle` + `simulate(with_units)` (**battletype 31 Base_War**) | Tam `battle_report` + `me_expert_effect_map`; binary `content` (`get_report_detail`, `get_alliance_report_detail`, `share_report_detail`) + cover listeleri (my/base/alliance) |
| `features_live.py` + `world_battle.py` | Chief's City dünya-marşı saldırısı (`req_world_march` type 2/100, Bölüm 85) | `side_from_soldier_list_alloc` + `make_battle` + `simulate(with_units)` (**battletype 7 City**); hedef şehir garnizonu `projected_army_side` (`enemy_projected`); aktif Supremacy skill 2 (201) rapor dönüşümü; `apply_attacker_casualties` gerçek squad/hospital state | Tam `battle_report` (`world.battle_reports`, cap 60) + yapısal `Battle/atk_city` maili (`msgpack_min` content.battle_result + cover param), `world_battle_city`/`hospital_wound` audit; canlı state'te başka Chief şehri yoksa 3503 |

Ortak: `build_report_payload` kullanan tüm raporlarda `statistics` (`stat_type 1`) ve `battle_buff`
motor sonucundan doldurulur (Bölüm 80); Bölüm 84'ten itibaren `statistics` ayrıca gerçek asker
`starslv` config'inden aktif speciality/senior/fire-crystal işaretlerini (count=1, value=0) taşır.
Oyuncu raporlarında `formation.detail[].id/star` gerçek asker id'si + kışla (321/322/323) seviyesinden
türetilen yıldızdır; `member.ext_soldier_skills` gerçek `refine_science.researched` araştırmasından
gelen refine skill `{k: real_skill_id, v: lv}` çiftleridir (araştırma yoksa boş).

## 2) Motor dışı kalan PvP / savaş uçları

### 2.1 Base War / Castle Battle — motor entegre edildi (Bölüm 83), kalan 6 uç
- Config: `tools/base_war_config.json` + `tools/gen_base_war_config.py`; client
  `base_war_build/config/guardian_c/status_c/status/dan/dan_c/dan_reward/dan_reward_c/init_dan/soldiers_fly_c`
  çıkarıldı (`base_war_fight_points` read-only metatable olduğu için atlandı, meta'da açık).
- Motorlu/gerçek state uçları (30/36 `req_base_war_*`):
  - `set_troop`: 3 farklı recruited hero (iki troop arasında hero tekrarı yok), base lock, gerçek owned
    idle asker sayıları (iki troop toplamı dahil), `total <= capacity <= troop_limit`, gerçek engine
    side rating güç, audit.
  - `dispatch_troop` / `relocate_troops`: formasyon revalide, base sahipliği/kilidi, garrison state,
    operation log, audit.
  - `attack_base` (fight_type 1 normal / 2 practice): gerçek saldıran formasyon vs hedef enemy base
    defender'ı (projected), `battletype 31 Base_War`, tam `battle_report`; normal saldırıda HP -1
    (hp<=0 takım ölür, 0 canlı takımda base yıkılır), yenilgide `status_c` ile state düşüşü
    (500/200/0), base yıldızları `troop_property`/`guardian_extra_property`, saldırı hakkı
    `initial_attack_times=3` + `[7200,7]` recovery, `kill_score` gerçek düşman kayıpları, `last_result`
    ve audit; practice kalıcı state/atk_cnt değiştirmez.
  - `base_detail` / `get_base_troops` / `get_base_reports` / `get_troop_detail` /
    `get_defense_formation` / `get_self_troop_formation` / `get_garrison_threshold` /
    `get_guardian_details` / `guardians_detail` / `get_guardian_logs` / `set_guardian` /
    `get_my_reports` / `get_alliance_reports` / `get_report_detail` /
    `get_alliance_report_detail` / `share_report_detail` / `get_last_battlefield_result` /
    `get_operation_logs` / `get_match_status` / `enter/exit_battlefield` / `rank` /
    `mvp_rank_list` / `like_mvp` / `get_prepare_invite_uids` / `send_prepare_invite`.
- Kalan 6 uç (savaş motoruyla ilgili değil):
  - `req_base_war_modify_alliance_tab`, `req_base_war_delete_alliance_tab`: legacy boş `h_bw_misc`.
  - `req_base_war_history_brief`, `req_base_war_history_detail`: geçmiş sezon kaydı üretilmiyor.
  - `req_base_war_get_base_reward`, `req_base_war_get_task_reward`: `legacy_cleanup` tarafından
    bloklu (gerçek ödül/task tablosu ve doğrulaması yok).
- Sınırlar: hedef enemy alliance oyuncuları gerçek formasyon olarak saklanmadığından `enemy_projected`
  (base `guardian_level` kadar takım: 1..3; takım hedef rating = oyuncunun en iyi 3-hero/500-asker
  takım rating'i * (0.10 + 0.25*base_level)); `kill_score` = gerçek düşman kaybı (fight_points
  tablosu düz veri değil); kendi birlikleri de saldırıda rezerve/eksiltilmez; enemy AI karşı saldırısı yok.

### 2.2 Cross Capital / SvS (`req_cross_capital_*`, 18 uç)
- Aktif: `features_war.py` + `legacy_cleanup.py`; proto'da saldırı/formasyon/savaş raporu isteği yok.
- `req_cross_capital_get_fight_winner` yalnızca `cross_capital.winner_uid` okur; bu değer yalnızca
  `req_cheat_cross_capital_set_fight_result` ile yazılır (doğal modda cheat engelli).
- `revive`/`medkit`/rank/arms goal uçları placeholder; `req_cross_capital_get_match_result` aktif
  handler'a sahip değil. Motor bağlanacak savaş/formasyon/rapor endpoint'i bu proto setinde yok.

### 2.3 Capital War / Sunfire Castle presidency (`req_capital_war_*`, 38 uç)
- `capital_war.py` president/office/gift/skill/application akışlarını gerçek config + SQLite state +
  audit ile yönetiyor; ancak proto'da capital savaşı için saldırı/formasyon/rapor isteği yok.
- Savaşın kendisi (Sunfire Castle kuşatması) ayrı dünya haritası/savaş modeli gerektiriyor; bu modülde
  bağlanacak motor endpoint'i bulunmuyor.

### 2.4 Alliance Duel
- Puan/görev yarışı; proto'da savaş/formasyon/rapor endpoint'i yok (önceki kapsam kararı geçerli).

### 2.5 Most Lords / Most Lords Cross (`req_(cross_)most_lords_*`, 6 uç)
- Sıralama/ödül etkinliği; savaş endpoint'i yok, skorlar placeholder.

### 2.6 Supremacy War kalan kapsam
- Spire (801) ve Capital (802) contest'leri motor savaşı; kalanlar:
  - **Old Guard defenders**: resmi metin ("Claimants to the Capital must also defeat the Old Guard
    defenders") gereği ilk işgalde NPC koruma savaşı; client config'te güç/roster tablosu yok
    (`default_defense` 0) — ayrı model/config gerekli.
  - **First Occupancy Reward / Frostdragon Tyrant** taçlandırma ve kişisel işgal süresi sıralaması
    (protoda rapor/ödül ucu yok; mevcut `capital_hold_sec` state'te tutuluyor).
  - **Dragonite / Frostdragon Escorts / Frogs** ve `atk_supremacy_palace_battle` mail akışı yok.
  - Capital contest kuralı `estimated`: her tamamlanan turda deterministik rakip ittifak saldırısı
    (`_capital_contest_aid`); skill 4 shackle (`contest_bp <= 0`) contest'i bastırır; skill 5 kayıp
    turda puan/işgal süresini %15'e (bp5) ölçekler, yaraları %85 uygular; skill 6 %30 revive.
  - **Bölüm 84 — Supremacy skill 1 (Dragonblood Ward, config 101, `show_position_decrease=2`,
    `buff_id [1,5000]`)**: natural 801/802 motor savaşında oyuncu (engine `enemy`/def tarafı) kazanırsa
    rapor `battle_side.skill_change_infos` içine `type=2, skill_id=101, count=-floor(pre_wound*0.5)`
    (side-level, işaretli) yazılır ve `wound_count` %50 azaltılır; `overview.def` ve
    `wounded/revive` beslemesi bu post-skill yaralı sayısını kullanır. Kaybedilen savaşta etki yok.
    Skill 2/4 (config 201/401) rapor dönüşümleri `battle_stats.supremacy_report_skill_changes` ile
    Chief's City savaşları (`BattleType.City=7`, `kvk_City=301`) için hazırdır: 201 saldıranın
    ölülerinin %50'sini yaralıya çevirir (`type1 -m`, `type2 +m`, detail-level); 401 savunan şehirde
    saldıranın ölülerini +%50 artırır (`type1 +m`, detail-level), savunanın yaralılarını -%50 azaltır
    (`type2 -r`, detail-level). Sunucuda gerçek Chief's City saldırı savaş ucu olmadığı için bu iki
    skill doğal akışta tetiklenmez; helper + `build_report_payload(skill_changes=...)` testlidir.
  - Supremacy proto'sunda savaş raporu okuma endpoint'i yok; tam `battle_report` state + audit'te,
    client'a görünen sonuç `control_list` hücresi ve puan/yaralı state'i. Audit detayına
    `skill_bp` ve `skill_change_infos` snapshot'ı eklendi.

### 2.7 Generic/placeholder uçlar
- `req_alliance_battle_logs` -> `features.h_alliance_ranks` boş `ok()`.
- `req_battle_by_key`, `req_battle_field_rank_info`, `req_battle_field_rank_range` -> `features_more`
  generic aile op'ları (gerçek savaş kaydı değil).
- `req_alliance_showdown_*` legacy kopyaları `features_war.py`'de durur ama aktif handler'lar
  `alliance_showdown.py` tarafından override edilir (motorlu).

## 3) Rapor alanları — hâlâ boş kalanlar

| Alan | Durum | Neden |
|---|---|---|
| `battle_side.statistics` | Dolu (motorlu `build_report_payload` raporlarında; Base War 31 dahil) | `stat_type 1`: motor cast sayısı + doğrudan Judge hasar/iyileşme; ayrıca asker `speciality`/`senior_speciality`/`fire_crystal_speciality_c` gerçek config'ten aktif işaret (count=1, value=0) olarak eklenir (client `MailBattleDetailSkillInfoItem` yalnız `statistics`'te olan asker skill'lerini listeler). `skill_config_mapping` (`GetRealSkillId`) ve `skill_statistics.null_value` (`GetSkillMailDefaultValue`) config'i `soldier_skill_config.json`'da. SLG pasif tetik sayısı/değeri motor tarafından simüle edilmediğinden işaret `estimated` (değer 0); buff tick/DoT/reflect atfedilmiyor; başka `stat_type` semantiği config'te yok. |
| `battle_side.battle_buff` | Dolu (asker birimlerine uygulanan buff'lar) | `buff_define` id + level; hero buff'ları kapsam dışı. |
| `battle_side.skill_change_infos` | Dolu (Supremacy skill 1 doğal; 201/401 helper) | İşaretli sayım: negatif = azaltma, pozitif = artırma; `type 1=dead, 2=wound, 3=minor_wound` (`MailBattlePropertyItem` `skillType`). Supremacy 101 side-level (801/802 galibiyet, config `show_position_decrease=2`); 201/401 detail-level dönüşümleri Chief's City helper'ında. Aynı etki hem side hem detail'e yazılmaz (client ikisini toplar). |
| `formation.detail[].skill_change_infos` | Dolu (201/401 detail-level; 101'de boş) | 201: `type1 -m`, `type2 +m`; 401: saldıran `type1 +m`, savunan `type2 -r`; 101 side-level olduğundan detail'de tekrar yok. |
| `member.ext_soldier_skills` | Dolu (oyuncu raporlarında gerçek refine skill) | `refine_science.researched` + `soldiers_starlv.refine_speciality` -> `{soldier_type: [{k: GetRealSkillId, v: RefineSkillLv}]}` (sproto auto-map); araştırma yoksa boş. Robot/projeksiyon rakiplerde boş; `slg3_league` relay snapshot'ında yalnız asker sayısı olduğu için boş/star 0. |
| `battle_soldier_detail.id/star` | Dolu (oyuncu raporları) | Asker id'si gerçek owned/formation askeri; star kışla binası 321/322/323 seviyesinden `CityRead.Build2PyrocrystalStep` (`lv<=30 -> 0`, `floor((lv-30)/5)`; `special_fire_crystal_level` override config'ten desteklenir). Canlı state kışla lv 12/14/13 -> star 0. |
| `member.hero_list[].arr_skill_lv` | Dolu (normal skill hariç) | `skill_normal` (ör. 500060) `skill_config`'te yok; client `GetSkillConfig(k).skill_type` çağrısı için `hero_skill_config`'teki upgrade skill'leri (skill_01..) gönderilir. |
| `battle_troops_info.me/enemy_expression_info` | **Boş** | Savaş ifadesi state'i yok; Supremacy `send_map_expression` bina ifadesi, savaş expression'ı değil. |
| `battle_troops_info.me_expert_effect_map` | Kısmi | `attach_expert_effect_map`: arena, arena_slg, explore, radar, features_live, base_war (flat), `duel_with_power` (truck, triangle, fort, frostfire, brawl, arsenal_battle). `travel`, `arsenal_war`, `arsenal_league`, `alliance_showdown`, `slg3_league` wire sunmuyor / eklenmedi. |
| `battle_troops_info.enemy_expert_effect_map` | Yalnız Supremacy | Oyuncu savunan (`enemy`) tarafta; rakip ittifakın uzmanı yok. Diğer modüllerde rakip NPC olduğundan boş. |
| `side.buff` / `buff_provider_idx` | Boş / varsayılan 1 | Modüller meta'da aktif savaş buff listesi sağlamıyor. |
| Fallback raporlar | Minimal şema | Motor side kuramadığında `arena_slg`/`slg3_league`/`triangle` fallback payload'ları `statistics`/`skill_infos` içermez. |

Bu alanlar gerçek state/config olmadan doldurulmadı (sahte veri yok). `soldier_skill_config.json`
kaynakları: `soldiers`, `soldiers_starlv`, `skill_config_mapping`, `skill_statistics`,
`systemconfig_client.fire_crystal_speciality`, `build321/322/323`; `supremacy_config.json` skill
satırları `supremacy_war_skill` config_id/show_position/report_num alanlarıyla genişletildi.
Bölüm 84 testleri: `test_natural_battle_skills.py` 33 PASS; `test_natural_battle_engine.py` 30 PASS;
`test_natural_supremacy_battle.py` 33 PASS; tam natural suite 67/67 PASS; smoke 2089/2089 legacy +
2089/2089 natural.


## 4) Bölüm 85 notu — dünya-marşı city ve kalan world-march tipleri
- `req_world_march` type 2/100 (atk_city/mass_city) başka Chief şehrine (state'te hedef city; ör. `world.bot_cities`) Bölüm 85 ile gerçek engine battletype 7, tam rapor, yapısal battle maili, gerçek squad/hospital kayıpları ve aktif Supremacy skill 201 (dead→wound) ile çalışır; kendi şehri/hedefsiz 3503.
- Diğer dünya-marşı tipleri (type 3/101 monster, 20 capital, 21 tower, 25 world boss) hâlâ `mirror_enemy_side` + rating oranı ve `NATURAL_BATTLE_WOUND_PCT=10` estimated akışındadır; tam `battle_report`/mail/kayıp uygulaması yoktur. Skill 401 (savunma) için oyuncu şehrine doğal enemy saldırısı yoktur.
- Eski düz metin maillerin `detail_info` formatı değiştirilmedi; yapısal msgpack yalnız city battle maili (`first_type=30`, `second_type=1`) içindir.
