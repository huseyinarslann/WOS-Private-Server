# Savaş / PvP Motor Entegrasyonu Denetimi (01.01.2027, Bölüm 83 sonrası)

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

Ortak: `build_report_payload` kullanan tüm raporlarda `statistics` (`stat_type 1`) ve `battle_buff`
motor sonucundan doldurulur (Bölüm 80).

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
  - Supremacy proto'sunda savaş raporu okuma endpoint'i yok; tam `battle_report` state + audit'te,
    client'a görünen sonuç `control_list` hücresi ve puan/yaralı state'i.

### 2.7 Generic/placeholder uçlar
- `req_alliance_battle_logs` -> `features.h_alliance_ranks` boş `ok()`.
- `req_battle_by_key`, `req_battle_field_rank_info`, `req_battle_field_rank_range` -> `features_more`
  generic aile op'ları (gerçek savaş kaydı değil).
- `req_alliance_showdown_*` legacy kopyaları `features_war.py`'de durur ama aktif handler'lar
  `alliance_showdown.py` tarafından override edilir (motorlu).

## 3) Rapor alanları — hâlâ boş kalanlar

| Alan | Durum | Neden |
|---|---|---|
| `battle_side.statistics` | Dolu (motorlu `build_report_payload` raporlarında; Base War 31 dahil) | `stat_type 1`; cast sayısı + doğrudan Judge hasar/iyileşme. Buff tick/DoT/reflect atfedilmiyor; başka `stat_type` semantiği config'te yok. |
| `battle_side.battle_buff` | Dolu (asker birimlerine uygulanan buff'lar) | `buff_define` id + level; hero buff'ları kapsam dışı. |
| `battle_side.skill_change_infos` | **Boş** | Ölü/yaralı dönüşümü yapan skill state/config modeli yok. |
| `member.ext_soldier_skills` | **Boş** | Asker yıldız/refine skill state'i yok (`battle_soldier.star` her yerde 0). |
| `battle_troops_info.me/enemy_expression_info` | **Boş** | Savaş ifadesi state'i yok; Supremacy `send_map_expression` bina ifadesi, savaş expression'ı değil. |
| `battle_troops_info.me_expert_effect_map` | Kısmi | `attach_expert_effect_map`: arena, arena_slg, explore, radar, features_live, base_war (flat), `duel_with_power` (truck, triangle, fort, frostfire, brawl, arsenal_battle). `travel`, `arsenal_war`, `arsenal_league`, `alliance_showdown`, `slg3_league` wire sunmuyor / eklenmedi. |
| `battle_troops_info.enemy_expert_effect_map` | Yalnız Supremacy | Oyuncu savunan (`enemy`) tarafta; rakip ittifakın uzmanı yok. Diğer modüllerde rakip NPC olduğundan boş. |
| `side.buff` / `buff_provider_idx` | Boş / varsayılan 1 | Modüller meta'da aktif savaş buff listesi sağlamıyor. |
| Fallback raporlar | Minimal şema | Motor side kuramadığında `arena_slg`/`slg3_league`/`triangle` fallback payload'ları `statistics`/`skill_infos` içermez. |

Bu alanlar gerçek state/config olmadan doldurulmadı (sahte veri yok).
