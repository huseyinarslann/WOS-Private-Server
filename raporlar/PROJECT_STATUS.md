# PROJECT_STATUS — Whiteout Survival Özel Sunucu (v1.35.46)

> Amaç: Mevcut çalışan sunucuyu (login/endpoint/Android bağlantısı bozulmadan) **Fırın
> seviyesi 1'den başlayan, tamamen doğal, eksiksiz** bir oyun sunucusuna dönüştürmek.
> Tüm işlemler gerçek client config + kalıcı SQLite/JSON state + audit/ledger ile
> çalışacak; sahte/göstermelik özellik ve uydurma veri olmayacak.
>
> Son güncelleme: 01.01.2027 — Bölüm 59 Thanksgiving Seven Days /
> CommonSevenDays 7 günlük sign-in (activity_type 2905, 2905001..2905004):
> 4 aktivite (Harvest Messages / Holiday Greetings / Colorful Greetings ×2),
> 28 gün satırı (7 gün × 4 server_index), 15601/15602 claim + 15610/15611
> notify, 11821..11828 hata kodları, free/paid track (paid ödeme yok → kilitli),
> 50 check PASS; canlı sunucu PID 11836. Önceki: Bölüm 58 Target Integral /
> Development (activity_type 2400, 2400001..2400018; 17 aktivite, 37 varyant,
> 65 görev, 218 integral ödülü, 110 check PASS). Önceki: Bölüm 57 Curious Shop (activity 2702009, tip 2702; 8
> versiyon, 127 ürün, 10801/10802/10826, kalan coin → mail 10376 100001 1:1,
> test 47 PASS). Önceki: Bölüm 56 Vision of Dawn / Daily Task Activity
> (2414001 erken / 2414002 Fire Crystal Age): 10 günlük görev + 5 Hope sandığı
> (10/30/50/80/110), günlük UTC sıfırlama, Hope 712, gerçek hook'lar, 12921/12922
> + 12931..33, test 57 PASS. Önceki: Bölüm 56 Vision of
> Dawn / Daily Task Activity (2414001 erken / 2414002 Fire Crystal Age): 10 günlük
> görev + 5 Hope sandığı (10/30/50/80/110), günlük UTC sıfırlama, Hope 712, gerçek
> hook'lar, 12921/12922 + 12931..33, test 57 PASS. Önceki: Bölüm 54 Fırın 20 başlangıç kaynak paketi: yeni doğal
> hesaplar `tools/furnace20_pack.json` ile gerçek `build_levels.json` maliyetlerinin
> tamamını (Fırın 1→20 + 71 ön koşul yükseltmesi: yiyecek 87,220,000 / odun 89,097,090
> / kömür 18,029,270 / demir 4,431,610) init_item üzerine alır; binalar gerçek
> `req_upgrade_building` ile yükseltilir. Mevcut doğal hesaba bir kez eklendi (PID 3584).
> Önceki: Bölüm 53 doğal Fırın 1 Android E2E: Plot_StoryLine adım 8
> ölü survivor hedefi (`Guide_Plot_StoryLine_8` ParamName `309;101;66;106` → sid 3) ve
> kilitli mağaza bilgisi (`req_shop_info_array`; 801 Vendor `_fresgCostCfs` nil) düzeltildi;
> gerçek cihazda tutorial takılmadan Fırın 2 + 302/305 binalarına ilerledi (PID 15332).
> Önceki: Bölüm 52 Tundra Album / Puzzle (kalıcı koleksiyon: 16 tema,
> 144 sahne, 2211 fragment, 68 kutu, 95 albüm basamağı, 844 görev, 13 gerçek handler +
> 10 notify, Master/kutu açma, sahne/albüm/tema ödülleri, recycle, mağaza, ittifak
> istek/hediye/teslim, görev hook'ları, deferred push; test 208 PASS) tamamlandı.
> Önceki turlar: 31.12.2026 — Doğal başlangıç: mobilya, ittifak, kahraman, üretim,
> keşif, araştırma, asker, online ödül ve anti-freebie korumaları; ayrıca Daybreak Island
> (Fırın 19), doğal etkinlik sezon takvimi, doğal guide/tutorial adım senkronu, iki dalgalı
> erken Snowstorm rehberi, 45 modüllü `unlock_module_config` açılış protokolü, Arena'nın
> Fırın 8 + Arena binası (326) kapısı, Capital War'ın gün 53 + haftalık Cumartesi savaş
> takvimi, Alliance Duel'in Fırın 6 + gerçek ittifak doğal kapısı, BattleFieldDay=sunucu
> açılış günü düzeltmesi, Travel'ın gün 114 + Fırın 25 + guide 400039 doğal kapısı ve
> Arsenal League/War'ın Fırın 16 + gerçek ittifak doğal kapısı, Alliance Showdown'ın
> Fırın 10 + gerçek ittifak doğal kapısı ve Arena SLG'nin (expedition arena) sunucu
> günü 64 (`open_limit [11,64]` = BattleFieldDay) doğal kapısı + gerçek config/state/
> ELO/ödül modülü tamamlandı. Ardından Android `__main__` çift import / unlock_module
> recursion düzeltmesi, doğal orta oyun (Hastane 331 + savaş yaralanması, Hero Training
> F13, Pet F18+gün 25) ve Hero gear doğal kaynağı (arena 800038 → common_gear + giyme/
> güçlendirme) tamamlandı. **31.12.2026 02:51 itibarıyla canlı 30101 sunucusu kullanıcı
> isteğiyle kapatıldı** (PID 24100 durduruldu, port kapalı, state dosyalarına dokunulmadı).
> Ardından crystal bilimleri (Firecrystal/Spar modül 37 + Refine Science modül 45)
> tamamlandı: `tools/refine_science.py` + `tools/refine_science_config.json` (30+69
> teknoloji, 264+1662 seviye, ortak tek kuyruk, 8 req + 6 notify, elmas/item hızlandırma,
> %50 stop iadesi, anında bitirme, tick/offline, audit/ledger, T11/T12 zinciri);
> `test_natural_refine_science` **51** check. Ardından crystal kaynakları ve asker kapısı:
> Spar Purify (Crystal Refining Lab 336; günlük 9 kademe 100081, haftalık 100082), spar
> mağazası 1101 (106/100081 → 100083, `count` alanı ile), bina 336 gün 155 kapısı ve
> kışla T11/T12 eğitim kapısı (7007/8007/9007, 10006/11006/12006) bağlandı;
> `test_natural_spar_purify` **60** check. Ardından **Spar Laboratory** etkinliği
> (activity 2602001-2602004): 4 faz × 48 saat (gün 155 çapası), 2 görev (137 toplama,
> 122 radar), 5 hediye (500 elmas → 720001 jeton), 5-6-6-6 takas (jeton → 100081 ve
> kaynaklar), `notify_spar_laboratory_*`, audit/ledger, `test_natural_spar_laboratory`
> **47** check. Ardından **FireCrystalLeak / Flame and Fangs** etkinliği (activity
> 2705001, tip 2705): 8 tablo, 76 mağaza satırı, 10 tip-11 intel olayı, 610601 mağaza
> para birimi + ek ödül + döngü sonu dönüşümü, radar ACTIVE havuzu, `notify_spar_leak_info`
> / `req_spar_leak_buy`, audit/ledger, `test_natural_firecrystal_leak` **45** check.
> Ardından **Firecrystal Science Week** (Firecrystal Week; 9 görev: 1/3/5 gün giriş,
> 10/20/40 intel, 5/15/30 Polar Terror; 4 görev grubu, 4 integral sandığı, 100083/steel
> ödülleri, haftalık Pazartesi UTC sıfırlama, `req_get_firecrystal_quest_award` /
> `req_get_firecrystal_chest_award`, 40172/40173/901/3503); War Academy 337 doğal
> inşası (ilk seviye 35, modül 37/33/34 kapıları) düzeltildi; `test_natural_firecrystal_week`
> **48** check. Not: `firecrystal_points_config` (100081=10, 100082=150, 100083=5 puan)
> Alliance Mobilization "Fire Crystal Points" içindir, 100083 kaynağı değildir.
> Ardından **Polar Expedition / Journey of Light** (activity 2937001, tip 2937):
> 4 ekip (1 ücretsiz, 2=2000, 3=10000 elmas, 4=nakit paket), 8 saatlik uçuşlar,
> 5 gün keşif + 1 gün toplama, 6 ödül kutusu/grup, 700016-700019 sandıkları,
> %90/10 uçuş düşüşü, 3→1 sandık birleştirme, 14 basamaklı sefer ödülleri,
> günlük ücretsiz Pocket Watch, etkinlik sonu otomatik sandık açma; 10 req ucu +
> 2 notify, `req_use_item` sandık açma kancası, legacy delegasyon;
> `test_natural_polar_expedition` **70** check. Ardından **Tundra Trade Route /
> Truck Escort** (activity 2426001, tip 2426; 2426002 çok sunuculu varyant config):
> 4 aşamalı haftalık döngü (önizleme/ticaret/ticaret 28s/bitiş, Fırın 6 açılış +
> Fırın 12 eylem kapısı), 4 sefer + 2 sürücü slot, gerçek `req_world_march` type 23
> sefer, kalite yenileme (ücretsiz → 600061 → 100..500 elmas, 6. satır SSR garanti),
> 8'li NPC yağma listesi + dünya march'ı, 4 yağma/2 soyulma + 600s cooldown + 50%
> paylaşım, 820 rota, 26 drop tablosu, destek birimi/helper + NPC işe alımı,
> predator tick, 22 uç + 8 notify, gerçek `battle_report` binary, audit/ledger,
> legacy delegasyon; `test_natural_truck_escort` **122** check; `test_live_stage6`
> star_lv 30 + state gücü ile düzeltildi. `smoke_handlers` 2084/2084.
> Canlı 30101 sunucusu 31.12.2026 14:01'de yeniden açıldı (PID 16332; cihaz bağlı,
> heartbeat akıyor). Ayrıntı bölüm 22-29. Son olarak **Chief Gear & Chief Charm**
> (lords equipment / lords gems) gerçek config ilerlemesi tamamlandı: 906 ekipman +
> 228 gem satırı, 6 parça/3 gem tipi, Fırın 20/22/25 ve sunucu günü 176/365 +
> 281/533 kapıları, gerçek maliyetler, audit + mobilization 150/151 skor kancaları,
> `test_natural_lords_equipment` **51** check; `smoke_handlers` 2086/2086. Ayrıntı bölüm 33.
> Ardından **Arena SLG haftalık sezon settlement** tamamlandı: Pazartesi 00:00 UTC devri,
> `arena_explore_ranking_award` rank_type 4 (16 sıra bandı) posta ödülü, skor/robot/oyuncu/
> rakip/rapor/günlük sıfırlama, `season_history` + audit, `notify_new_mail_syn` push;
> doğal `req_mail_receive` kaynak id'lerini (101/109) artık resources + ledger'a yazar;
> `test_natural_arena_slg_season` **23** check. Ayrıntı bölüm 34.
> Son olarak **Fortress / Fort War (PivotFight)** tamamlandı: 16 kale (4 güçlü
> tip 21 + 12 kale tip 22), 304 NPC binası, 25 hedef satırı, 10 sezon ödül bandı
> (1..88+), 2432 özel ödül satırı (19 grup × 16 kale × 8 faz), 4 drop tablosu ve
> 12 NPC gücü; 8 haftalık sezon, 13 req + 3 cheat + 6 notify, tek oyunculu
> NPC/otomatik savunma simülasyonu, ganimet dağıtımı, sezon sonu posta ödülü,
> çok haftalı offline catch-up, audit/ledger; `test_natural_fort_war` **71**
> check. Ayrıntı bölüm 35.
> Ardından **Triangle War / Strongest Kingdom (activity 2920001)** aktivite
> katmanı tamamlandı: 6 günlük haftalık çizelge (Vote 2g → SignUp 2g →
> Matching 1g → Fighting 1g → Pazar kapalı), 22 req ucu, oy/başvuru/dispatch/
> komutan/formatyon/kayıt/geçmiş/settlement, tek gerçek ittifak için config
> bye ödül postası (`match_bye_alliance_reward` + `match_bye_personal_reward`),
> `notify_alliance_triangle_war_info` + `notify_new_mail_syn`, audit/ledger,
> `test_natural_triangle_war` **62** check. Ayrıntı bölüm 36.
> Son olarak **Triangle War solo warzone harita katmanı** tamamlandı: 94 bina
> (merkez id1 dahil konum), 126 çift yönlü kenar (`from`/`bidirect`), 30
> hızlandırma item'ı; 19 warzone req + harita push'ları; savaşçı/yedek yerel
> hesap için gerçek config haritasında NPC korumalı solo savaş alanı (NPC %15
> ölçek), 3 formasyondan base 101'de yürüyen march'lar, Dijkstra yol + yakıt,
> aşamalı bina kilidi (180/1200/2400/3600s), NPC savaşları, yaralanma/otomatik
> + manuel revive, conscription, speedup/battle_speedup, lord, rapor +
> battle_report struct, aşamalı skor, sezon sonu rank1 ittifak + rank1 kişisel
> + exploit ödül postası, `warzone_result`, gerçek sıralamayla `like_mvp`,
> offline catch-up ve haftalık arşiv; `test_natural_triangle_war` **130**
> check. Ayrıntı bölüm 37.

## Durum lejantı
- ✅ Tamam (gerçek config + state + audit + test + mümkünse canlı doğrulama)
- 🟡 Kısmi (çalışıyor ama doğal oyun döngüsünde eksik/estimated/kapı yok)
- ❌ Eksik / araştırma gerekli / engellendi

## Bu turda tamamlananlar (31.12.2026 — Doğal erken oyun + güvenlik)

### 1) Mobilya sistemi (gerçek `furnitureinfo` + `build<bid>` limitleri)
- `tools/gen_furniture_config.py` → `tools/furniture_config.json` (215 mobilya, 2195 seviye,
  39 bina için seviye-bazlı mobilya limitleri; `costRes`/`exp`/`type`/`isstation`).
- `tools/furniture.py` (`req_create_furniture`, `req_upgrade_furniture`):
  - Oluşturma: `conf_fid` binanın mevcut seviyesinde açık mı (`build_caps`), bina lv>=1 ve
    inşaat halinde değil, lv1 maliyeti (ör. 401 → yemek 15, 101 → odun 10) düşülür; tekrar
    oluşturma 154, yanlış fid 156, bilinmeyen fid 157, kaynak yok 51.
  - Yükseltme: `add_lv` kadar kümülatif maliyet, üst sınır `min(bina limiti, mobilya max_lv)`
    (aşım 127), yetersiz kaynak 51, add_lv<=0 3503; `furniture_create`/`furniture_upgrade`
    audit + resource_ledger + kalıcı state.
  - Doğal state'te `live_state.sync_furniture` yalnız gerçekten oluşturulmuş mobilyayı korur
    (şablon şişmesi yok); legacy fixture eski davranışı korur.
- `tools/test_furniture.py` → **PASS 41** (config, 302 lv1 sonrası mobilya yok → 401 oluştur,
  kopya/yanlış/limit/aidiyet, bina lv2 sonrası 402 açılışı, çoklu seviye, 302→liv4 ve limit,
  51/127/154/156/157/3503, ledger/audit/DB snapshot, restart kalıcılık, legacy fixture).

### 2) Doğal ittifak çekirdeği (gerçek `systemconfig.alliance` + ittifak configleri)
- `tools/gen_alliance_config.py` → `tools/alliance_config.json`:
  `join_min_level=7`, `free_create_min_level=10`, `create_cost=400` elmas, `member_count=50`,
  `default_language=1`, 13 bayrak/13 arka plan, 21 dil, R5..R0, 11 seviye eşiği,
  ilk isim/abbr değişimi ücretsiz sonra 200/300/.../1000 elmas, `init_resources`
  (501/502 150K, 503/504 100K).
- `tools/alliance_core.py` (`natural_start` için gerçek kurallar; legacy handler'lara delege):
  - Kurma: Fırın >=7 (altı 1523), Fırın >=10 ücretsiz; 7..9 arası 400 elmas (yoksa 51);
    isim 2..20 (1502/1527), benzersizlik (1503), bayrak/arka plan 1..13 (1505), dil 1..21 (1504),
    manifesto <=140; gerçek aid 10001, abbr isimden türetilir, `natural=true`, tek gerçek üye
    (NPC yok), `alliance_ever_joined`; `notify_alliance_init` push; audit `alliance_create`.
  - Üyelik/başvuru: aid yok 1511, zaten üye 1501, Fırın <7 1523, dolu 1513, özel ittifak 1512,
    başvuru/iptal/applys/deal_apply/invite/deal_invite/quit_and_join gerçek state ile.
  - Arama/öneri/üye/ayrıntı/güç/online/applys/check_name/check_abbr gerçek değerlerle.
  - Yönetim: notice/manifesto/flag/language/recruit_type/recruit_cond/rank_name; isim ve abbr
    değişimi gerçek elmas maliyeti + `setting.{name_count,abbr_count}`; leader/rütbe kontrolleri
    (R5/R4), dismiss/quit kuralları (lider tek başına çıkamaz 1530, dismiss 1508/1507);
    her mutasyon audit + DB/JSON kalıcı.
  - `live_state.user_alliance/alliance_struct`: doğal state'te gerçek aid/rank/leader/power/
    count/condition/notice/member_max; legacy çıktısı korunur.
  - `alliance_science`: doğal ittifakta NPC üye enjeksiyonu ve NPC yardım/donation simülasyonu
    kapatıldı (`natural` guard); gerçek oyuncu bilimi/donasyonu çalışır.
- `tools/test_alliance_core.py` → **PASS 79** (config, Fırın1/7/10 kurma, 400 elmas, hatalar,
  arama/üye/ayrıntı, tüm modify alanları, isim/abbr ücretleri, leader/rütbe, dismiss/re-create,
  doğal ittifakta alliance_science donate (NPC yok), DB audit/ledger/snapshot, restart, legacy).

### 3) Doğal erken oyun döngüsü (Fırın 1 → keşif/üretim/asker/araştırma/kahraman)
- `tools/gen_hero_config.py` güncellendi: Fırın gereksinimi artık client
  `game_config_default_hero_level.need_center_lv` (lv1..20 Fırın şartsız, lv21 Fırın10,
  lv60 Fırın22, lv80 Fırın25); XP = client `uplv_cost [107,xp]` (dataset ile aynı).
  `tools/hero_config.json` yenilendi (F1 cap 20, F10 cap 22, F22 cap 64).
- `tools/gen_hero_recruit_config.py` → `tools/hero_recruit_config.json` (74 kahraman
  `recruit_cost`: ör. 50000 → 500000×10, 50006 → 500006×10).
- `tools/hero_recruit.py` + `mock_server.on_req_recruit_hero`: doğal state'te eski bedava
  `_find_hero` yerine gerçek shard tüketimi; sahip olunan hero tekrar çağrılırsa ücretsiz
  sonuç, shard yoksa 51, bilinmeyen 3503; lv1/star0 + normalize skill listesi; audit
  `hero_recruit`, push backpack/hero.
- `new_player_seed.py`: 5 ücretsiz gelişmiş arama (`free_search_times=5`,
  `time_interval=300`, `max_times=5`), ilk epik arama ücretsiz (`epic_free_ts=0`), eski
  10×600001+3×600002 fake grant yok; homeland `unlocked=false`; `hero_search` state.
- `features_live.py`:
  - `_RES_KEYS` 106 (Component) ve 107 (Hero EXP) kaynaklarını da kapsıyor (307 bina ve
    diğer resource maliyetleri artık doğru kaynaktan düşüyor).
  - Survivor atama/çalışma: doğal state'te `req_survivor_send_or_fired` /
    `send_and_fired_batch` gerçek doğrulama (bilinmeyen sid 6303, işgal 6300, çalışma durumu
    6302, istasyon yok 3503); `work_start` atanmış istasyon ister (6305), `work_pause`;
    `notify_survivor_info` push, audit, `sync_furniture` sid_list.
  - Kışla: 321/322/323 gerçek bina; T1 eğitimi gerçek kaynak (102/103/104/105) + süre;
    kışla seviyesi unlock_camp_level; süre dolunca `notify_barrack_train_finish` +
    `notify_soldier_update`, günlük görev ilerlemesi.
  - Hero search doğal state'te yeni kahramanları lv1/star0 oluşturur (legacy lv30/3★ değil).
  - `world_march_create` doğal state: Fırın>=7 (world_city.unlock_world_map_lv), hedef/endpoint
    ve formasyon zorunlu, sahip olunan hero ve yeterli idle asker (yoksa 51/3503); askerler
    idle'dan düşülür, recall ve otomatik dönüşte iade edilir (`_natural_troops`); gather/battle
    tick kaynakları `world_gather`/`world_battle` ledger nedenleriyle yazılır.
  - `req_purchase_queue_time`: var olmayan kuyruk 3503, elmas yok 51, gerçek kuyruk için 100×n
    elmas + audit.
  - `req_shop_buy`: bilinmeyen ürün 3503 (sahte item 0 yok), limit/elmas/backpack döviz
    kontrolleri, gerçek kaynak/backpack düşümü + audit.
  - `req_soldier_set_prefab` / `auto_join_prefab`: doğal state'te boş/geçersiz istek 3503.
- `tools/test_natural_early_game.py` → **PASS 94**:
  keşif stage1 + tekrar ödül yok + fast explore 2..7 + 2 saat hang-up toplama; 302/303/304/305
  binaları + mobilya 401/501/601/301 + 327/329/307; survivor atama hataları/başarısı/start/pause;
  5 saat offline üretim (4 kaynak × 3600), işçi yokken üretim durur; 321 kışla + 10 T1 asker
  eğitimi + T2 kilit 3503 + günlük görev 1320040 çift talep reddi; araştırma 10011 gerçek
  maliyet + gerçek zamanlı tamamlanma; 5 ücretsiz + ilk epik ücretsiz hero search (gerçek drop,
  yeni hero lv1/star0); shard ile hero recruit; Hero EXP ile hero lv1→2; shard ile yıldız;
  SQLite audit/ledger/request_log/snapshot; restart kalıcılık.

### 4) Doğal hesap anti-freebie / kilit korumaları
- `tools/natural_cleanup.py` (yalnız `natural_start`; legacy'ye dokunmaz):
  - Tüm `req_cheat_*` ve adında `_cheat_` geçen protokoller dispatch'te 3503
    (`mock_server.py`); doğal hesapta cheat imkânsız.
  - `req_batch_use_item`, `req_recruitment_*`, `req_uplv_lords_equipment[_gem]`,
    `req_strengthen_exclusive_equipment` → 3503.
  - İttifak yokken `alliance_core` dışındaki tüm `req_alliance_*` → 1507 (placeholder alliance
    oluşmaz; `alliance_buildings._a` doğal state'te placeholder yazmaz).
  - Pet sistemi (`pet_open_condition=[1,18,10,25]` → Fırın 18 + sunucu günü 25) kilitliyken
    `req_pet_*`/`req_domestication_*` → 3503 (pet initial item dahil).
  - Hero training camp (Fırın 13) kilitliyken `req_hero_train*` → 3503.
  - Homeland/Daybreak Island `homeland.unlocked=false` iken tüm `req_homeland_*` → 3503
    (token shop haftalık elmas dahil); doğal seed'de unlocked=false.
  - Supremacy `get_president_reward` / `shop_get_free_gift` gerçek ofis sahibi değilse 3503.
  - World teleport'lar Fırın 7 öncesi 3503; sonrası `move_city` 610104, `random_move` 610101,
    `gohome` 610103 item tüketir; wormhole 3 ücretsiz (config free_count) sonra 100 elmas.
  - `req_world_alliance_*` Fırın 7 + ittifak yoksa 3503.
  - `features_more` generic mock-event handler'ları (938 protokol; skor/claim/uydurma kayıt)
    doğal hesapta 3503; gerçek modüller (arena/travel/pets/experts/events/alliance_core...)
    ve `on_req_*` explicit handler'lar çalışmaya devam eder.
  - `arena.dispatch` doğal hesapta cross-server `req_arena_slg_*` → 3503.
- `tools/gen_online_reward_config.py` → `tools/online_reward_config.json`:
  `first_online_rewards` 9 drop id + `drop_conf` garantili ödüller (800356→200201×10, ...,
  800360→101×50, ...); `online_rewards` 26 bekleme süresi (0,30,60,...,7200).
- `tools/online_reward.py`: doğal state'te ilk talep gerçek config ödülü + sonraki bekleme
  süresi; günde 9 ödül, sonrası boş; audit `online_reward_claim`, günlük görev ilerlemesi,
  push; legacy eski davranışı korur. `notify_reward_info` init push eklendi.
- `tools/gen_seven_sign_config.py` → `tools/seven_sign_config.json` + `tools/seven_sign.py`:
  client `sevendays_sign_in` 7 günlük ödül (101×500, 50012×1, 600002×10, 500012×15,
  500200×20, 620007×1, 500253×5); hesap yaşına göre `sign_days=min(7,1+gün)`;
  `req_getaward_byday` / `req_seven_sign_one_click_award` gerçek ödül + audit + push;
  `notify_sevensign_info` init push eklendi (init push 55→56).
- `features.py`: doğal state'te `req_batch_use_item` 3503; `req_wear_equipment` yalnız mevcut
  sahip olunan ekipmanı günceller (yeni ekipman üretmez, sahipsiz hero/geçersiz slot 3503).
- `tools/test_natural_guards.py` → **PASS 73** (10 cheat, 20+ kilitli uç, sıfır maddi mutasyon,
  shop/queue doğrulama, 9 online ödül + cooldown + günlük limit, Fırın7 march doğrulama +
  asker düşüm/iade + gather döngüsü + otomatik dönüş, teleport item/elmas, audit/ledger).
- `tools/audit_natural_freebies.py`: 2082 protokole boş istekle doğal state mutasyon taraması;
  maddi mutasyonlar yalnız meşru config akışlarına indi (keşif, ücretsiz hero search, online
  ödül, günlük travel enerjisi, labyrinth günlük 3 bilet).
- `smoke_handlers.py --natural` → **2082/2082** yanıt, 0 hata.

### 5) Test / regresyon özeti (31.12.2026)
- `test_new_player_start.py` **50**, `test_furniture.py` **41**, `test_alliance_core.py` **79**,
  `test_natural_early_game.py` **94**, `test_natural_guards.py` **73**.
- `test_fresh_e2e.py` **52** (`--midgame-start`), `test_economy_db.py` **60**,
  `test_daily_hooks.py` **15**, `test_live_stage2/3/4/5` OK, `test_arena.py` **60**,
  `test_capital_war.py` **108**, `test_alliance_science.py` **169**,
  `test_alliance_buildings.py` **45**, `test_legacy_cleanup.py` **8/8** (84/84),
  `smoke_handlers.py` **2082/2082** (legacy ve `--natural`).

## Bu tur ekleri (31.12.2026 — Daybreak Island, sezon takvimi, doğal guide)

### 6) Daybreak Island / Garden Activity (Fırın 19)
- `tools/gen_garden_activity_config.py` → `tools/garden_activity_config.json`:
  `garden_guide` unlock_lv `[1,19]` (Fırın 19), 3 stage × 86400s, award1
  `[[100003,5],[500220,2],[200103,2]]`, award2 `[[100003,5],[500220,3],[200103,3]]`,
  award3 boş; `garden_signin` 7 gün: 7031×1, 118×2000, 7025×1, 118×2500/3000/3500, 7016×1
  (7031/7025/7016 `homeland_config.buildings` parçaları → warehouse `hm["pieces"]`).
- `tools/homeland.py`: `garden_unlock_met` Fırın >= 19; `maybe_unlock` unlock anında
  `garden_start_ts`, `home_sign_start_ts`, `home_sign_end_ts=+7g`, audit `homeland_unlock`.
  Açık adada guide stage N `now-garden_start_ts >= 86400*N`, sign günü
  `min(7, 1+(now-start)//86400)`, aktivite penceresi `start <= now < end`. Çift/erken/expired
  talepler 3503; biriken ödüller tek mapa toplanır (118 çoklu gün one-click).

### 7) Doğal etkinlik sezon takvimi (server-open anchor)
- `supremacy.py`, `arsenal_league.py`, `arsenal_war.py`, `alliance_showdown.py`,
  `alliance_duel.py`: `natural_start=True` ise döngü çapası **hesabın oluşturulduğu günün yerel
  gece yarısı** (yeni sunucu gün 1 = sezon 1 başlangıç fazı: Supremacy prep, Arsenal League/War
  signup, Showdown apply, Duel stage 1). Haftalık döngüler 7g, Arsenal League 21g.
- Seçilen çapa state'e `_anchor` olarak yazılır; login/heartbeat/restart sezonu sıfırlamaz.
  Legacy `--midgame-start` fixture'ı eski sabit çarşamba (2026-01-07) / pazartesi (2026-01-05)
  çapalarını korur. `tools/test_event_calendar.py` **14**.

### 8) Doğal guide/tutorial (Fırın 1'den itibaren gerçek adımlar)
- `tools/gen_guide_config.py` → `tools/guide_config.json`: `GuideDefine.GuideConfig` 137 guide
  (max step) + `systemconfig.guide.survivor`: init 4 survivor, health 2 (img 102/103, name
  62/63, yatak 308/102), sick 1 (img 101/name 61, yatak 309/101), `dead_survivor_index=4`,
  `guide_sick_cure_time=360`, `guide_bed_survivor_arise_cd=720`, `guide_reward_hero=50006`.
- `tools/guide.py`:
  - Doğal state'te `notify_guide_init` ilk push olarak **yalnız sunucuda kayıtlı adımları** yollar
    (yeni hesap: `{"data": []}`); client `GuideBTreeModule` gerçek tutorial ağaçlarını kendisi
    çalıştırır. Legacy fixture 137 guide'ı max step'te göndermeye devam eder (eski davranış).
  - `req_guide_set_step`: bilinen guide id, `1..max_step`, yalnız `+1` ilerleme; aynı adım
    tekrarı idempotent; geçersiz/sıra atlama 3503; `guide_step` audit + persist. (`fakeEnd`
    sproto request şemasında yok; tel üzerinde normal adım senkronu olarak işlenir.)
  - `req_guide_come_survivor`: `option` 1=hepsini kabul (2 sağlıklı + 1 hasta), 2=sadece
    sağlıklılar (2), 3=reddet (0). Guide tetikleyicisi `FurnitureCreated(308;102)` gerçek yatak
    şartı; katılanlar `notify_survivor_add` ile push edilir, `fid_source` gerçek yatak
    (`bid*1e6+fid`), hasta 360s `cure_end_time`/`total_cure_time`; tamamlanmış guide veya
    tekrar 3503/idempotent; `guide_come_survivor` audit.
  - `req_guide_dead_survivor`: yalnız `Plot_StoryLine` (100101) step 7/8 sırasında, 4. başlangıç
    survivor'ı (img 107/name 67, yatak 309000101) siler, yatak `sid_list` temizlenir,
    `guide_dead_survivor` audit; farklı sid / guide bittikten sonra 3503.
  - Diğer tutorial uçları (`req_back_guide_finish`, `req_get_snow_guide_reward`) doğal modda
    hâlâ 3503. `tools/test_natural_guide.py` **42** (init boş veri, legacy 137, adım
    validasyonu/idempotency/persist/restart, 3 seçenek + yatak şartı + push, ölüm & yatak
    temizliği, guard'lar).

### 9) Test / regresyon özeti (bu tur)
- Yeni: `test_garden_activity.py` **34**, `test_event_calendar.py` **14**,
  `test_natural_guide.py` **42**, `test_natural_snow_guide.py` **37**.
- Regresyon: `test_homeland.py` **115**, `test_new_player_start.py` **50**,
  `test_natural_guards.py` **73**, `test_natural_early_game.py` **94**,
  `test_furniture.py` **41**, `test_alliance_core.py` **79**, `test_fresh_e2e.py` **52**,
  `test_economy_db.py` **60**, `test_supremacy.py` **135**, `test_supremacy_battle.py` **40**,
  `test_supremacy_events.py` **59**, `test_supremacy_heal.py` **17**, `test_alliance_duel.py`
  **53**, `test_alliance_showdown.py` **67**, `test_arsenal_league.py` **214**,
  `test_arsenal_war.py` **163**, `smoke_handlers.py` **2082/2082** (legacy + `--natural`).

### 10) Doğal erken Snowstorm rehberi (notify_snow_guide_info + req_get_snow_guide_reward) — 31.12.2026
- `tools/gen_snow_guide_config.py` → `tools/snow_guide_config.json` (gerçek client configleri):
  - `snowstorm_comming[1]`: snow_type 5 (countdown **3600s**, storm **720s**), next_id 2, tetik
    `GuideStepCompleted(200131 SnowStormFirst, step 1)`, görevler 1350003 + 1350001,
    başarı `102×4000, 103×4000, 104×1200`, başarısızlık `102×2000, 103×2000, 104×600`.
  - `snowstorm_comming[2]`: snow_type 6 (countdown **86400s**, storm **720s**), next_id 0, tetik
    `Stove(furnace) >= 6`, görevler 1350006 + 1350004, başarı/başarısızlık
    `500220×5, 500200×20, 600002×2, 100072×20`.
  - `snowstrom_task`: 1350001/1350004 = Fırın level 5/8 (task_type 107, jump 301); 1350003/1350006 =
    kaynak stoğu (sırasıyla **wood 103 → 10000**, **coal 104 → 200000**) — condition {200,193/194}
    server-driven olduğu ve jump building 302/303 (Sawmill/Coal Mine) bu kaynaklara işaret ettiği
    için `estimated` işaretli.
  - `systemconfig.snow_guide`: mailid 10013, function_open_conditon [1,1].
- `tools/snow_guide.py` (doğal state; legacy'de eski handler'a delege):
  - Durum `data["snow_guide"]`: active, phase (coming/storm/idle), trigger_time, snow_time,
    end_time, quests, claimed, quest_finish, finished[], system_finish, last_result. Tüm geçişler
    audit (`snow_guide_start`, `snow_guide_quests_done/undone`, `snow_guide_storm_hit`,
    `snow_guide_reward`, `snow_guide_complete`, `snow_guide_fail`, `snow_guide_auto_success`) +
    SQLite/JSON persist.
  - `tick` (her istek öncesi + login): wave 1 guide 200131 step 1 sonrası başlar; wave 2 Fırın>=6
    ve wave 1 bittikten sonra (wave 1 aktifken başlamaz). Görev ilerlemesi gerçek state'ten
    (Fırın lv, resources[103]/[104]) hesaplanır; değişimde `notify_update_snowquest`, görev
    tamamlanınca `notify_system_finish_update` (buton yenileme) push edilir. Login init push'una
    yalnız etkinlik başladıysa `notify_snow_guide_info` eklenir (taze hesap 56 push'ta kalır;
    dalga 1 sonrası 57).
  - `req_get_snow_guide_reward`: yalnız aktif dalga + tüm görevler tamam + talep edilmemişse
    success_reward verir (kaynaklar `add_res` + ledger `snow_guide_reward`, itemler `add_item`),
    push (`notify_resource_update`/`notify_backpack_update`), audit; çift/eksik talepler 3503.
    Dalga kapanışı bir sonraki tick'te yapılır (client response sonrası ödül popup'ı açabilsin).
  - Countdown dolarsa `phase=storm`; görevler yetişmemişse `notify_snow_end{id, manual_getaward=0,
    quest_finish=false}` (client `TryRequestSick`), storm bitince fail_reward otomatik verilir.
    Görevler storm sırasında da tamamlanıp claim edilebilir; tamamlanmış ama talep edilmemiş dalga
    storm sonunda otomatik success_reward alır (estimated davranış, config değerleri gerçek).
  - Wave 2 bitince `system_finish=true` + `notify_system_finish_update`; sonrası client'ın kendi
    periyodik snowstorm mekanizması (snowstorm_trigger, Fırın 9+ olasılık) devreye girebilir.
- `tools/test_natural_snow_guide.py` **37** check (config, sahiplik, taze 56 push, wave1/2 başlangıç
  ve ödüller, çift talep, init push 57, restart, başarısızlık + fail_reward + tek notify_snow_end,
  storm içinde tamamlama/claim, otomatik başarı).

### 11) Doğal modül açılış protokolü (`req_unlock_module` / `notify_unlock_module_info`) — 31.12.2026
- `tools/gen_unlock_config.py` → `tools/unlock_config.json`: gerçek client
  `unlock_module_config` (45 modül satırı) + `UnlockDefine.ModuleID` +
  `LockConditionDefine` koşul tipleri. Koşul tipleri: `Stove(1)` Fırın seviyesi,
  `BuildingUnlock(5)` bina seviyesi (bid/lv), `OpenServerDay(10)` sunucu açılış günü,
  `GuideStepCompleted(31)` kayıtlı guide adımı, `BattleFieldDay(11)` ayrı battlefield
  takvimi (bu sunucuda modellenmedi → `supported=false`, kilitli değerlendirilir).
- `tools/unlock_module.py`:
  - `req_unlock_module` doğal state'te modül id'sini 45 gerçek satıra karşı doğrular ve
    tüm koşulları sunucu state'inden yeniden kontrol eder (Fırın, bina lv, sunucu günü
    `1 + (now-created)//86400`, persisted guide step). Koşul sağlanmıyorsa/bilinmeyen
    modülse 3503; sağlanıyorsa `data["unlocked_modules"]`'a ekler, `module_unlock` audit
    yazar, idempotent tekrar 0 döner. `auto_unlock` 0 olan manuel modüller de koşul
    sağlandığında kabul edilir.
  - `notify_unlock_module_info` login init push'una yalnız hesapta persisted unlock
    varsa eklenir (taze hesap 56 push'ta kalır; örn. F35 + ada açılışı + unlock → 59 push).
    Restart'ta liste ve push korunur; `is_unlocked(data, id)` ileride feature gate'leri için hazır.
  - Legacy fixture eski `features_more` handler'ına delege eder (davranış değişmez).
  - Doğrulanan örnek eşlemeler: Alliance modül 4 Fırın 7; Opinion 5 Fırın 2; Hero_Recruit 9
    bina 318 lv1; Menu_Battle 10 guide 200106 step 1; Menu_Hero 11 guide 200111 step 2;
    Menu_SevenSign 16 guide 200111 step 4; Online_Reward 17 bina 327 lv1; Vip 19 Fırın 5;
    Menu_Store 22 Fırın 5; Overview 23 Fırın 9; BattlePass 27 Fırın 7; WarZoneRank 38 gün 7;
    Alliance_Res_Exchange 36 gün 45; Pet 40 Fırın 18 + gün 25; SocialGift 48 Fırın 13.
- `tools/test_natural_unlock_module.py` **45** check (config 45 satır + koşullar, sahiplik,
  taze 56 push, Fırın/bina/guide/sunucu günü koşulları, manuel modül, Pet F18+gün25 sınırı,
  BattleFieldDay kilitli, init push 59, restart, legacy delegasyon).
- Kapsam notu: bu tablo menü/modül açılışlarıdır; Arena, Capital War, Labyrinth, Travel,
  Arsenal gibi etkinliklerin kendi `function_open_conditon` / aktivite takvim koşulları
  ayrıca araştırılıp doğal Fırın/gün kilitlerine bağlanmalıdır.

### 12) Arena doğal açılış kapısı (Arena binası 326) — 31.12.2026
- Gerçek client kanıtı: `CityDefine.Arena = 326`; `build_levels[326]` max_lv 1, maliyet `{}`,
  süre 2 sn, `preCond [301, 8]` (Fırın 8); `Guide_Arena_Build_1` (GuideID 200118, max_step 2)
  Fırın 8'de (`IsSameBuildingLevel 301;8`) binayı inşa ettirir; Arena ekranı bina üzerinden
  açılır (`Guide_Arena_Open_1` ARENA_MAIN_VIEW).
- `tools/arena.py`:
  - `ARENA_BUILDING_BID = 326`, `building_lv`, `arena_unlocked(data)`: doğal hesapta bina 326
    lv>=1 şartı; legacy fixture'da kapı yok (eski davranış).
  - `dispatch`: doğal hesapta bina 326 yokken tüm düzenli `req_arena_*` istekleri (opponent,
    refresh, fight, report, battle_data, rank_range, daily_reward, buy_challenge, defence,
    read_report) **3503** döner ve arena state'ine hiç dokunmaz (opponents/engine/players/audit
    oluşmaz). `req_arena_slg_*` cross-server zaten doğal modda 3503.
  - Bina 326 gerçek `req_upgrade_building` akışıyla Fırın 8'de (7'de 3503) 1 sn ölçekli süreyle
    inşa edilir; tamamlanınca Arena istekleri çalışır (5 robot rakip, rank, rapor).
- `tools/test_natural_arena_unlock.py` **30** check (client config kanıtı, kilitli 11 uç + rank
  şeması, state byte-identical, F7 ret / F8 kuyruk / gerçek zamanlı tamamlanma, açılış sonrası
  opponent/rank/report, slg 3503, restart kalıcılığı, F10'da bina yoksa kilitli, legacy serbest).
- Not: `req_arena_rank_range` response şemasında `code` alanı yoktur; kilitliyken boş
  rank/data/list döner ve state değiştirmez.

### 13) Capital War doğal açılış kapısı + haftalık Sunfire Castle takvimi — 31.12.2026
- Gerçek client config (`systemconfig.capital_war` + `capital_war_config[1].war_fight_time`):
  `first_open_day=53`, `first_show_day=604800` (7 gün önceden görünürlük),
  `first_start_hour=12`, `start_week_day=6`, `start_hour=12`, `war_fight_time=18000` (5 saat).
  Client formülü (`CapitalWarHelper`): `open_ts = ZeroTime(serverOpen) + 53*86400`,
  `show_ts = open_ts - 604800`, `GetAdvanceOpenTime = open_ts - now`;
  `ZeroTime` utc_offset=0 ile UTC gece yarısıdır.
- `tools/capital_war.py`:
  - `natural_timeline(data, now)`: open/show/first_war/round penceresi; `first_war_ts` =
    `open_ts` sonrası ilk `start_week_day=6` (Pzt=1..Paz=7 → Cumartesi) 12:00 UTC;
    sonraki turlar 7 günde bir 12:00 UTC, süre 18000 sn (`[start, start+18000)`).
  - `seed_natural_idle(data)`: doğal hesapta legacy mock preset'i (state=2, Dave başkan)
    temizler → `state=0, show_state=0, president_uid=0, occupant yok, dominance=0, war_log=[]`.
  - `sync_natural_state(st, now)` + `capital_war.tick`: savaş penceresi gelince
    `state=3/show_state=3`, `endtime=round_end`, düşman occupant, `natural_war_round_ts`
    (tekrar engeli), audit `capital_war_natural_start`; push'lar
    `notify_capital_war_update_state`, `notify_world_mapobj_update`,
    `notify_capital_war_watch_info`. Savaş sonu mevcut `features_live.tick`
    `_finalize_capital_war` akışıyla state=4 (protected), kazanan occupant başkan olur
    (bizim ittifak kazandıysa `notify_capital_war_win` + `president_uid=MOCK_UID`).
  - `natural_requests_open`: doğal hesapta `now < open_ts` veya state 0 (ilk savaş öncesi)
    veya state 3 iken savaş penceresi dışıysa kapalı; state 1/2/4/5 veya savaş içi state 3 açık.
- `tools/live_state.py`: `ensure_seed` doğal hesapta `seed_natural_idle` çağırır
  (`capital_war_natural_seed` marker; mevcut natural state'lerde bir kez migration).
  `capital_init_push` doğal + state 0 iken `capital_pre_open_push` döner: state/show_state 0,
  president 0, boş president_data (uid 0, boş ofis/gift map, varsayılan skill_info_map),
  `buff_office=1` (client GetOfficeConfig(0) çökmesini önlemek için). Taze doğal init 56 push.
- `tools/natural_cleanup.py`: tüm `req_capital_war_*` handler'ları (36 `capital_war` +
  `goal_rank`/`get_merge_history` `features_war`) doğal hesapta kapı açık değilse **3503**;
  state/audit mutasyonu yok; legacy fixture değişmez.
- `tools/test_natural_capital_war_gate.py` **31** check (config, UTC timeline + cumartesi 12:00
  + 5 saatlik pencere + haftalık turlar, taze seed state 0 + 56 push pre-open payload,
  13 kilitli uç + state byte-identical, preview penceresi, open sonrası ilk savaş öncesi kilit,
  scheduler ilk tur + idempotent + 2. tur, tick entegrasyonu + gate açılışı + 8804 başkansız
  ödül reddi, legacy state 2/başkan korunur).
- Not: haftalık Cumartesi eşlemesi `start_week_day=6` → Pzt=1..Paz=7 (web belgeleriyle uyumlu)
  ve ilk savaşın `open_ts` sonrası ilk Cumartesi 12:00 UTC olduğu varsayımı `estimated`;
  client'ta ayrı bir sunucu-taraflı ay takvimi bulunamadı. `first_show_day` görünürlük
  penceresi client formülüyle birebir aynıdır.

### 14) Alliance Duel doğal açılış kapısı (Fırın 6 + gerçek ittifak) — 31.12.2026
- Gerçek client config: `activity_prefab[2425001]` (`alliance_duel_ui_1`) →
  `open_condiftion = [1, 6]` → LockCondition `Stove` Fırın seviyesi >= 6
  (`ActivityHelper.IsShowConditionOK`); süre listesi 7 aşama (8 `stage_ts`).
  Etkinlik ittifak tabanlıdır (`AllianceDuelCtrl.GetAlliance().target.aid`), doğal hesapta
  `data.alliance` ancak `alliance_core` ile (Fırın 7+) oluşur.
- `tools/alliance_duel.py`:
  - `natural_unlocked(data)`: doğal hesapta Fırın >= 6 **ve** gerçek `data.alliance`
    (`aid > 0`) şartı; legacy fixture'da sınırsız.
  - `closed_info_payload`: açılış öncesi doğal init push'unda `activity.id=0`,
    `stage_ts=[]` (client `IsOpen()` false), `is_can=false`, `player.aid=0`, hedef aid 0,
    boş settlement/like_mvp — NPC/ittifak uydurulmaz. `base_info_payload` → grade 0/max 0.
    Taze doğal init **56 push** kalır (notify_alliance_duel_info yine gönderilir, kapalı içerikle).
  - `on_progress`: kilitliyken 0 döner, skor yazmaz. `tick`: kilitliyken sync/settlement/push
    yapmaz; açıldıktan sonra döngü başına bir kez `notify_alliance_duel_info` +
    `notify_alliance_duel_base_info` aktif duyurusu yapar (`_natural_announced_cycle`).
- `tools/natural_cleanup.py`: tüm `req_alliance_duel_*` handler'ları doğal hesapta kapı kapalıyken
  **12606** (`err_activity_not_open`) döner; state/audit mutasyonu yok (önceki 1507 ittifaksız
  kapısının önüne geçer). Legacy fixture değişmez.
- `tools/test_natural_alliance_duel_gate.py` **27** check (prefab kanıtı, `natural_unlocked`
  kombinasyonları, taze kapalı init payload 56 push, 11 kilitli uç → 12606 + state byte-identical,
  on_progress 0, kilitli tick sessiz, F6 ittifaksız kilitli, F7 + gerçek `req_alliance_create`
  sonrası aktif duyuru (id 2425001, 8 stage_ts, is_can true, player aid 10001, grade 1/10),
  döngüde tek duyuru, açık `get_history/show_info` code 0, restart kalıcılığı, legacy serbest).

### 15) BattleFieldDay düzeltmesi + Tundra/Frontier Trek (Travel) doğal kapısı — 31.12.2026
- `BattleFieldDay` (koşul tipi 11) artık destekli: client `TimeUtil.GetBattleFieldOpenDay()`
  = `floor((now - GetBattleFieldOpenTime())/86400)+1`; `GetBattleFieldOpenTime` UTC gece
  yarısına indirgenir (ZeroTime(serverOpen)) → değer **1 tabanlı sunucu açılış günü** ile aynıdır.
  - `unlock_module.server_day` UTC gece yarısı formülüne düzeltildi:
    `(now - utc_midnight(created))//86400 + 1` (önce created anına göre kısmi gün farkı vardı).
  - `gen_unlock_config.py` → `unlock_config.json`: `battlefield_day` `supported=true`;
    artık kilitli olmayan modüller: Expert 43 & ExpertTravel 44 (gün 114 + Fırın 25),
    FirecrystalScience 37 (F35 + gün 225), RefineScience 45 (F35 + gün 701),
    Crystal modülleri 32/33/34 (gün 155/323/491), 47 (gün 15).
  - `test_natural_unlock_module.py` güncellendi: **51** check (gün 201'de 43/44 açılır, 37/45
    kilitli; gün 226'da 37 açılır; gün 702'de 45 açılır; gün 113'te 44 kilitli).
- Travel (client ExpertTravel / Tundra Trek + Frontier Trek) gerçek açılış koşulu:
  - `ExpertTravelHelper.CheckTravelIsUnLock` = `UnlockHelper.CheckIsUnlock(ModuleID.ExpertTravel=44)`
    → `unlock_module_config[44]` = BattleFieldDay >= 114 + Furnace >= 25.
  - `CheckIsUnLockExpertTravelModule` ek olarak guide `ExpertTravel_Game_First (400039)`
    step >= 1 ister; `Guide_ExpertTravel_Game_First_1` precondition'ı `CheckTravelIsUnLock`.
  - `tools/travel.py`: `TRAVEL_GUIDE_ID=400039`, `natural_unlocked(data, now)` → doğal hesapta
    modül 44 koşulları (gün 114 + Fırın 25) **ve** guide 400039 step >= 1; legacy sınırsız.
  - `tools/natural_cleanup.py`: `travel` modülüne ait tüm `req_*` handler'ları (14 uç:
    travel_info, recv/buy_energy, choice_expert, normal/expert_travel, finish_segment,
    record, expert_memory, expert/normal_travel_afk, cancel_travel_afk,
    submit_checkpoint, atk_info_noted) doğal hesapta kapı kapalıyken **3503**; state/audit
    mutasyonu yok. Taze doğal init 56 push (notify_travel_info UI'da modül 44 kilidiyle gizli).
- `tools/test_natural_travel_gate.py` **36** check (koşul matrisi gün 113/114 × F24/25 ×
  guide 0/1, taze 56 push, 14 kilitli uç → 3503 + state byte-identical + audit yok,
  gün 113'te modül 44 3503, gün 200 + F25'te modül 44 unlock 0 ama guide 0 iken travel 3503,
  guide 400039 step 1 sonrası travel_info/record 0, restart kalıcılığı, legacy serbest).

### 16) Arsenal League / Arsenal War doğal açılış kapısı (Fırın 16 + gerçek ittifak) — 31.12.2026
- Gerçek client config: `arsenal_war_config[1].player_castlelv = 16` ve
  `arsenal_league_match_config.player_castlelv = 16` → katılım için **Fırın >= 16**;
  her iki etkinlik ittifak tabanlıdır (`ArsenalWarHelper.GetArsenalWarActivityTabState`
  alliance şartı, `IsUnlockLegion`; `ArsenalLeagueCompetitionHelper.IsCanJoinCompetition`
  Fırın >= player_castlelv + `IsUnlockLegion` alliance şartı). `activity_prefab`
  satırlarında (6001, 27/28, 2960-2964) `open_condiftion` boştur; açılış bu oyun
  kuralları + sunucu state'i ile yönetilir.
- `tools/arsenal_war.py` / `tools/arsenal_league.py`: `ARSENAL_OPEN_FURNACE_LV = 16`,
  `natural_unlocked(data)` → doğal hesapta Fırın >= 16 **ve** gerçek `data.alliance`
  (`aid > 0`); legacy sınırsız. `tick` doğal+kilitliyken çalışmaz (state/push yok).
- `tools/natural_cleanup.py`: `arsenal_league` / `arsenal_war` modüllerine ait tüm
  `req_*` handler'ları (client protokolleri 173 uç: alliance/arsenal/favorites/spectator/
  guess/battlefield) doğal hesapta kapı kapalıyken **3503**; state/audit mutasyonu yok.
  Taze doğal init 56 push kalır.
- `tools/test_natural_arsenal_gate.py` **17** check (config 16, predicate kombinasyonları,
  taze 56 push, 173 kilitli protokol → 3503 + arsenal state byte-identical + audit yok,
  kilitli tick sessiz, F16 ittifaksız kilitli, F16 + gerçek `req_alliance_create` sonrası
  `allowed_alliance`/`get_history`/`guess_get_rank`/`battlefield_map_info` code 0,
  restart kalıcılığı, F15 + ittifak fixture kilitli, legacy serbest).

### 17) Alliance Showdown doğal açılış kapısı (Fırın 10 + gerçek ittifak) — 31.12.2026
- Gerçek client config: `showdown_config[1].player_level = 10` (`AllianceWarHelper.GetRedPointEnroll`
  ve `AllianceWarActivityView` kayıt/UI için **Fırın >= 10** ister), etkinlik ittifak tabanlıdır
  (`AllianceCtrl.IsPlayerInAlliance`; UI ittifaksızken "no alliance" durumunu gösterir).
  `activity_prefab[2301001]` (`showdown_ui_1`) `open_condiftion` boştur; açılış sunucu
  activity state'i ile yönetilir (`AllianceWarCtrl.IsOpenActivity`: `now < activityEndTime`).
- `tools/alliance_showdown.py`:
  - `SHOWDOWN_OPEN_FURNACE_LV = 10`, `natural_unlocked(data)` → doğal hesapta Fırın >= 10
    **ve** gerçek `data.alliance` (`aid > 0`); legacy sınırsız.
  - `closed_kingdom_payload` (`id 2430001, starttime 0, endtime 0`) / `closed_global_payload`
    (`season/stage/round/starttime/stagetime/endtime 0`) / grade `{grade:0,max_grade:0}`;
    `init_payloads(data, now)` doğal+kilitliyken bunları, açıkken gerçek sezonu döner.
  - `tick`: kilitliyken çalışmaz (sync/settlement/push yok); doğal+açıkken döngü başına bir kez
    `notify_alliance_showdown_activity` + `notify_alliance_showdown_global_activity` +
    `notify_alliance_showdown_grade` aktif duyurusu yapar (`_natural_announced_cycle`).
- `tools/mock_server.py`: init push'ları `alliance_showdown.init_payloads(data, now)` kullanır
  (taze doğal 56 push içinde Showdown kapalı içerikle gelir; legacy testler aktif sezonu görür).
- `tools/natural_cleanup.py`: 23 `req_alliance_showdown_*` client protokolü doğal hesapta kapı
  kapalıyken **3503**; state/audit mutasyonu yok.
- `tools/test_natural_alliance_showdown_gate.py` **16** check (config 10, predicate, taze 56
  push kapalı payload, 23 uç → 3503 + state byte-identical + audit yok, kilitli tick sessiz,
  F10 ittifaksız kilitli, F10 + gerçek `req_alliance_create` sonrası aktif duyuru (endtime
  gelecekte, season 1/stage>=1, grade 0/max>=1), döngüde tek duyuru, activity_info code 0,
  restart aktif init, F9+ittifak fixture kilitli, legacy aktif).

### 18) Arena SLG (expedition arena) doğal kapısı + gerçek modül — 31.12.2026
- Gerçek client kanıtı: `arena_slg_system_config[1].open_limit = [11, 64]`;
  `LockConditionDefine.CONDITION_TYPE.BattleFieldDay = 11` ve
  `LockConditionHelper.IsConditionCompleted` `GetBattleFieldOpenDay() >= 64` kontrolü
  (`notify_game_init utc_offset=0` → 1 tabanlı UTC gece yarısı sunucu günü; `unlock_module.server_day`).
  `ArenaSlgRead` günlük ödül/ challenge/refresh fiyatlarını `ArenaRead`'a delege eder
  (`arena_explore_config[1].times=5`, ödül `[109,100]+[560000,1]`, buy `100..800`,
  refresh `0,0,0,5,10,20,30,40,50`); `arena_slg_robot_atb` 150 slotun 141'i dolu
  (123/125/128/131/133/134/142/145/148 boş), 5 fight kademesi
  `1123/6302/19365/114744/419436` (30/30/30/30/21), point 1000; `arena_slg_expert`
  7003/7004/7010; `systemconfig.world_march.default_troop_limit=500`; `soldiers`
  type 1=shield/infantry, 2=spear/cavalry, 3=archer.
- `tools/gen_arena_slg_config.py` → `tools/arena_slg_config.json` (config + meta).
- `tools/arena_slg.py`:
  - `natural_unlocked`: doğal hesapta sunucu günü >= 64 (legacy serbest); `init_payload`:
    kilitliyken `arena_type=1` + sıfır base (kapalı), açıkken `arena_type=3` + kalıcı base.
    `tick`: gün 64'e geçişte bir kez `notify_arena_info_update{arena_type:3}` +
    `notify_arena_slg_init` push eder (`_natural_announced_open`).
  - State `data["arena_slg"]` (engine v2): daily base, score/score_time, robot_scores
    (config point 1000; ELO K=20 `systemconfig.arena`), players, opponents, reports
    (limit 50), defence/attack formation, next_report; günlük UTC reset + audit.
  - Formasyon doğrulama: `hero_ids` pozisyon→recruited hero (tekrar yok, <=5),
    asker sayıları idle asker tipiyle sınırlı, toplam <= `troop_limit=500`;
    güç = `hero_level.power[effective level]` + `count × max owned free_weight`;
    `capacity = sum(counts)`.
  - `req_arena_slg_get_opponent`: 3 front (+50 skor) + 2 back (-100 skor) aralığından
    config robotları (5 farklı); `refresh_opponent`: ilk 3 ücretsiz, sonra 5..50 elmas,
    2s aralık içinde ücretsiz aynı liste; `buy_challenge_times`: 5 slot 100..800 elmas (yoksa 51).
  - `req_arena_slg_fight`: challenge hakkı (5 ücretsiz + alınan `left_times`), formation
    zorunlu, robot mevcut 5 rakipten biri olmalı, `atk_power >= robot.fight` → win;
    sıfır toplamlı ELO, `arena_explore_award` kazan/kaybet ödülü (drop_conf dahil),
    report + resource/backpack push + ledger/audit; `get_battle_data`/`get_share_battle_data`
    geçerli `battle_report` binary'si döner; `rank_range` gerçek skor sıralaması
    (value `[score, score_time, power]`); `get_daily_reward` 5 tamamlanan challenge
    sonrası günde bir kez; `read_report` kalıcı.
  - Legacy fixture eski `features_live.arena_dispatch`/`features_more` davranışına delege edilir.
- `tools/mock_server.py`: `arena_slg` importu, init push'u doğal için `init_payload`,
  tick çağrısı; eski 5 `on_req_arena_slg_*` sarmalayıcısı kaldırıldı (tümü tek modülden).
- `tools/natural_cleanup.py`: 12 `req_arena_slg_*` protokolü kapı kapalıyken 3503
  (state/audit mutasyonu yok).
- `tools/test_natural_arena_slg.py` **60** check (config kanıtları, gün 63/64 predikatı,
  taze 56 push kapalı payload + state yok, 12 uç → 3503 + byte-identical + audit yok,
  kilitli tick sessiz, gün 63 seed'li fixture kilitli, gün 64 aktif init/state,
  5 robot rakip, formation hataları/başarısı + güç, robot/oyuncu defence team info,
  kazan/kaybet fight + ELO + ödül/ledger/push/audit + battle_report decode/share,
  challenge tüketimi/elmas alımı (51/3503), günlük ödül tek/çift, read_report,
  refresh 3 ücretsiz + 5 elmas + 2s aralık + yetersiz elmas, rank_range, günlük reset,
  restart kalıcılık, online tick unlock push'u, legacy fixture koruması).

### 19) Android canlı oturum + `__main__` çift import / unlock_module recursion düzeltmesi — 31.12.2026
- Cihaz (192.168.1.142, TECNO KI7, `com.gof.global` 1.35.46) 01:59'dan itibaren 30101'e
  bağlanıp oynayabildi; ancak `req_unlock_module` isteğinde sunucu `RecursionError` verip
  bağlantıyı kapatıyordu (canlı log: `[conn] error: RecursionError`, 02:07–02:16 arası
  her denemede tekrar).
- Kök neden: `python tools/mock_server.py` script olarak çalışırken (`__main__`),
  `features_live._battle_data` içindeki tembel `import mock_server` modülü ikinci kez
  çalıştırıyor ve `unlock_module.install()` tekrar çağrılarak `_ORIG["req_unlock_module"]`
  kendi `h_unlock_module` fonksiyonuna dönüyordu.
- Düzeltme: `mock_server.py` başında `if __name__ == "__main__": sys.modules.setdefault("mock_server",
  sys.modules[__name__])`; `unlock_module.install` + legacy fallback self-reference guard;
  `snow_guide`/`seven_sign` install idempotent guard. Sunucu 02:17'de yeni kodla yeniden
  başlatıldı (PID 24100, `listening on 0.0.0.0:30101`); cihaz 02:20'de bağlandı, heartbeat /
  oyun içi istekler akıyor, stderr boş, `req_unlock_module` yanıtı code 0.
- Regresyon: `tools/test_main_module_import.py` **5** check (subprocess `__main__` ile
  başlatma, tembel import tetikleme, `req_unlock_module` code 0, bağlantı canlı, RecursionError yok).
- Bu arada Android logcat'te `AllianceWarActivityView.UpdateRank` Lua exception'ı görüldü
  (Showdown ekranı); cihazda 1.85GB `files/data` + 950MB `split_game_asset.apk` mevcut,
  ancak oyunun istemci içi ek içerik indirmesi (~1GB, resmi CDN) tamamlanmamış olabilir.
  Sunucunun servis ettiği bir paket değildir; CDN indirmesi için yönlendirme kapatılıp
  resmi istemcide indirmenin tamamlanması gerekir.

### 20) Doğal orta oyun: Hastane (bina 331) kapısı + savaş yaralanması + eğitim kampı/pet unlock doğrulaması — 31.12.2026
- Client kanıtı: `build_levels 331` lv1 `pre [301,10]`, `cost {103:80}`, `time 2s`
  (Fırın 10'da Hastane inşa edilir); `hospital_vip_config.json` gerçek asker
  `treatment_time`/`cost_mh` (10100: 1s, 102x4/103x3/104x1) ve kapasite 1000;
  `systemconfig.pet_system.pet_open_condition=[1,18,10,25]` (Fırın 18 + sunucu günü 25);
  `hero_train_camp.open_furnace=13` (slot 1-5 F13).
- `tools/hospital.py` + `tools/natural_cleanup.py`: `HOSPITAL_BUILDING_BID=331`,
  `natural_unlocked(data)`; doğal hesapta bina 331 lv>=1 olmadan 4 `req_hospital_*`
  isteği **3503**, state/audit mutasyonu yok; Fırın 10 + gerçek inşaat kuyruğu ile
  bina 331 lv1 olunca Hastane açılır. Legacy fixture serbest kalır.
- `tools/features_live.py`: doğal dünya savaşı sonrası yaralı üretimi
  (`_natural_battle_wounds`): her savaşan müfreze için %10 (ceil, min 1) yaralı
  `soldiers.wounded`'a ayrılır, hayatta kalanlar eve döner; `hospital_wound` audit,
  `notify_hospital_wound_soldiers` push. Oran client config'te olmadığı için
  `estimated` işaretlendi (`NATURAL_BATTLE_WOUND_PCT=10`).
- `tools/natural_cleanup.py`: `_server_day` UTC gece yarısı çapasına (unlock_module /
  client `GetSeverOpenDay` ile aynı) düzeltildi; pet kapısı Fırın 18 + gün 25
  (gün 24 kilitli, gün 25 açık).
- `tools/test_natural_midgame.py` **23** check: config kanıtları; F1 hastane/pet/
  eğitim kapıları 3503 + state/audit yok; gear anti-freebie (wear/strengthen 3503,
  `hero_gear` boş); F10'da gerçek 331 inşaatı (qid/kuyruk/103x80) → lv1; gerçek dünya
  haritası canavar koordinatı ile 10 askerli sefer → savaş → 1 yaralı (%10) + 9 dönen,
  state korunumu 100; `notify_hospital_wound_soldiers`; yaralıyı 1s kuyrukla iyileştirme
  (102x4/103x3/104x1, ledger `hospital_heal`, audit `hospital_heal_start`), tick ile
  tamamlanma (idle 99→100, push `notify_hospital_heal_finish`, audit); F10'da hero
  training 3503, F13'te reset hero 50001 lev5→1 + Hero EXP 107 iadesi + audit;
  Fırın 18 + gün 24'te pet 3503, gün 25'te starter item 500 pet food (115) tek sefer +
  `pet_initial_reward`, 55001 domestication ride 100 → unlock lv1 + `notify_pet_update`
  + `pet_unlock`, upgrade lv1→2 (115: 500→350) + `pet_upgrade` + ledger; restart
  kalıcılığı (bina 331, pet 55001 lv2 init push, hero lev1, wounded state) ve unlock
  sonrası `req_pet_set_show` code 0.
- Limitler (dürüst): dünya savaşı yaralanma oranı `estimated` %10; Hastane kapasite
  buff'ları (Supremacy/arsenal) yok sayılıyor; hero gear eşyası için doğal edinim
  kaynağı (etkinlik/ödül) hâlâ eksik, bu yüzden doğal hesapta yalnız owned-only
  equip/strengthen doğrulaması var.

### 21) Hero gear doğal edinim kaynağı + common_gear giyme/güçlendirme — 31.12.2026
- Client kanıtı: `arena_explore_award` city_level 15–20 kazan/kaybet ödülünde
  `drop 800038 x1` var; `drop_conf[800038]` 36 item içeriyor ve tamamı
  `hero_equipment_config` hero gear eid'leri (`1011101..1043501`, kalite 3/4/5).
  `HeroEquipCtrl`: `notify_equipment_info/update.equip_common` sahipsiz ekipman
  çantası (eid→adet); `req_wear_equipment {uid=0, eid, hid, sid}` bir çanta
  eşyasını sahipli gear uid'ine dönüştürür; `req_strengthen_equipment`
  `cost_item.equip_common` ile eşya tüketip `material_exp` XP verir
  (kalite 3 = 60 XP; strength `need_exp`: 10/25/45/70...).
- `tools/arena.py`: `_gear_ids()` `hero_gear_config.json` eid seti;
  `grant_pairs` 800xxx drop sonucu gear eid'lerini **backpack'e değil**
  `equipment.common_gear`'a yazar, `equip_add` döner; arena fight/daily
  push'ları `notify_equipment_update {equip_common:[{eid,count}], equip_detail_change:[]}`
  gönderir. `arena_slg.py` aynı `grant_pairs` sonucunu push eder.
- `tools/features.py` (`req_wear_equipment` doğal dal): `uid` sahipli gear ise
  equip/update; `uid=0` + `eid` ise `equipment.common_gear[eid]` adedinden 1
  düşürüp yeni sahipli gear uid'i oluşturur (hid sahip olunan hero, sid 1..4
  doğrulaması), `equipment_wear` audit (`from_common_gear:true`),
  `notify_equipment_update` add + `equip_common -1` push eder; eşya yoksa 3503
  ve mutasyon yok. `req_quick_wear_equipment` doğal hesapta sahte uid 9000
  yerine 3503 döner (legacy davranış korunur).
- `tools/hero_gear.py`: `equip_common` map/list iki biçimi de kabul edilir;
  tüketilen common gear `commons` olarak döner ve `notify_equipment_update`
  içinde `{eid:-count}` delta push edilir; audit `hero_gear_strengthen`.
- `tools/test_natural_gear_source.py` **8** check: config (award 15-20 + 36 drop
  gear eid), doğal F15 arena kazanımı → 1 gear `common_gear` (backpack'te yok,
  `equip_common` push), ikinci fight → 2 gear, geçersiz/uid=0 eksik/quick_wear
  → 3503 + state sabit, `uid=0 eid` giyme → uid 9001 + common -1 + audit + push,
  kalan common gear ile güçlendirme → slv/exp artar + common -1 + audit + push,
  restart kalıcılığı (`notify_equipment_info` sahipli gear + common eşleşir),
  restart sonrası materialsız güçlendirme 51.
- Regresyon: `test_arena` 60, `test_hero_gear` 29, `test_hero_gear_advanced` 78,
  `test_natural_arena_slg` 60, `test_natural_midgame` 23,
  `test_natural_early_game` 94, `test_fresh_e2e` 52, `test_economy_db` 60,
  `smoke_handlers` 2082/2082 (legacy + natural); `audit_natural_freebies
  req_wear_equipment` / `req_strengthen_equipment` temiz.
- Limit: doğal hesapta `req_quick_wear_equipment` henüz gerçek akışa bağlanmadı
  (3503); diğer gear ileri mekanikleri (break/temper/recast) mevcut legacy
  davranışında.

### 22) Crystal bilimleri (Firecrystal/Spar + Refine Science) keşfi + 30101'in kapatılması — 31.12.2026 (gece)
- **30101 kapatıldı (kullanıcı isteği, 02:51):** PID 24100 (`python -X utf8 tools\mock_server.py
  --host 0.0.0.0 --port 30101`) `Stop-Process` ile durduruldu; port 30101 artık dinlemiyor,
  çalışan python/mock_server prosesi yok. Kapatma öncesi son log: `req_heartbeat` (conn 5,
  session 945, 02:50:53); `wos_30101_run2.log` 158.819 byte, `wos_30101_run2.err.log` 0 byte.
  `tools/mock_state.json/.db` ve diğer state dosyalarına dokunulmadı. Yeniden açılış komutu
  "Çalıştırma" bölümünde; yarın aynı komutla 30101 açılabilir (state legacy Fırın 80 fixture).
- **Sıradaki modül için client araştırması (v1.35.46, `research/luachunks` → decompile):**
  - İki ağaç tek araştırma kuyruğunu paylaşır: client `QueueDefine.QueueType.FirecrystalScience = 8`;
    `FirecrystalAndRefineScienceHelper.GetIsHaveTechnologyResearch` refine'a bakar, yoksa
    firecrystal'a düşer; bir ağaçta aktif araştırma varken diğerinde başlatma UI'da kapalıdır.
  - **Spar / FirecrystalScience (modül 37, T11 askerler):** `systemconfig.spar_science`
    `stop_research_return=50`, `fire_science_open_day=[11,225]`; `unlock_module_config[37]`
    = Fırın 35 + gün 225. `firecrystal_technology_config/conf/tree`: 30 tech
    (7001..9010; tip 1/2/3 = infantry/cavalry/archer), 264 seviye (her satır `cost_time>0`,
    28800..7.892.100s), 30 ağaç satırı (3 kategori). T11 açan `add_type=2` tech'ler
    7007/8007/9007 (`limit_lv=1`, `add_type_vaule` 11100/21100/31100); maliyetler 102..106
    + 100083 (Firecrystal_Particle); ön koşul tip 5 (bina 337 = WarCollege, lv 35..55) ve
    tip 14 (spar tech seviyesi).
  - **Refine Science (modül 45, T12 askerler):** `refine_technology_system[1]`
    `stop_refine_research_return=50`, `refine_science_open_day=[11,701,1,35]` (gün 701 +
    Fırın 35; `unlock_module_config[45]` aynı). `refine_technology_config/conf/tree`:
    69 tech (her tipte 23 tech: 10001..10023, 11001..11023, 12001..12023), 1662 seviye
    (78'i `cost_time=0`: x01..x05 `if_weapon=1` 5'er seviye ekipman tech'i + x06 T12 açma
    `add_type=2` (`limit_lv=1`, maliyet boş); 1584'ü süreli 36000..1.728.000s), 54 ağaç satırı
    (3 kategori × 18). T12 tech id'leri `RefineScienceDefine`: 10006/11006/12006; T11→T12
    eşlemesi 7007→10006, 8007→11006, 9007→12006. Refine ön koşul tip 14 önce refine'da
    aranır, yoksa spar'a düşer (x01 satırları 7007/8007/9007 lv 1 ister). Maliyetler:
    106 (steel), 102..105, 100082 (`Firecrystal_Refine`), 100083 (`Firecrystal_Particle`).
  - **Protokol (her ağaç için 4 req + 3 notify):** `req_<spar|refine>_science_begin_research
    {tid_lev,qid}` → `researchinfo {endtime,qid,cost_time}`; `_research_speed_up {tid_lev,
    use_diamond,items}` → `give_change`; `_research_complete_immediately {tid_lev}` → `code`;
    `_research_stop {tid_lev}` → `code`; push'lar `notify_<...>_all_research
    {researched:[{tid,lev}], researching:[{tid_lev,endtime:{endtime,qid,cost_time}}]}`,
    `notify_<...>_research_complete {tid_lev}`, `notify_<...>_research_update {tid_lev,
    researchinfo}`. `qid` client'ta `QueueCtrl:GetQueueByType(FirecrystalScience)`'dan gelir
    (sunucu qtype 8 kuyruğu tutmadığından 0 → normal araştırmadaki gibi 1'e normalize edilebilir).
  - **Kurallar (client kodu):** `cost_time=0` satırlarda başlatma anında tamamlanır (begin
    yanıtında researchinfo yok; `notify_..._research_complete` push edilir); maliyet yetersizse
    client `err_reduceitemfail=4105` bekler (kaynak yenileme mesajı); kuyruk dolu 4206
    (`err_cost_item_fail`, `research.py` ile aynı); hızlandırma `use_diamond=true` → kalan süre
    elmasla `ceil(kalan_sn * 0.2222222222222222)` (`systemconfig.time_convert_price`); item ile
    hızlandırma `item_use[5]` (Scientific 200401..200406) + `item_use[6]` (Common 200101..200106),
    her item `result_condition[1]` saniye; durdurmada ödenen maliyetin %50'si iade
    (`technology_stop_return=50` / `stop_research_return=50`).
  - **Başlamadan anında bitirme (`req_..._research_complete_immediately`, aktif araştırma yokken):**
    client `OnCompleteNow`/`GetResearchNeedDiamond(tech,false)`: steel grubu (106, 100082,
    100083) tam sahiplenilmiş olmalı ve tüketilir; eksik diğer kaynaklar (102..105) elmasa
    çevrilir (`resource_convert_price` 102/103=1, 104=5, 105=20 × `resource_convert_factor`
    0.0005, `ceil`); süre bedeli aynı `time_convert_price`; 500007 eksiği × 15 elmas.
  - **Doğal kaynak/entegrasyon boşlukları (dürüst not):** 100082/100083 client config'inde
    Fırın 55+ (Crystal Refining Lab 336) ve etkinlik/mağaza kaynaklı (intel, climb tower, store
    `100082/100083`, crystal era) — spar/refine araştırmasının doğal gelir kaynağı ayrıca
    bağlanmalı. Kışla eğitimi şu an yalnız `unlock_camp_level` kontrol ediyor; T11/T12
    eğitiminin spar 7007/8007/9007 ve refine 10006/11006/12006 ile kapılanması henüz yok.
- **Bu turda yazılan (henüz çalıştırılmadı/doğrulanmadı):** `tools/gen_refine_science_config.py`
  taslağı (firecrystal + refine `technology_config/conf/tree`, `refine_technology_system`,
  `systemconfig` time/resource dönüşümleri, `item_use` 5/6 hızlandırma item'ları; çıktı
  `tools/refine_science_config.json`). Decompile edilen chunk'lar `%TEMP%\opencode\lua_tmp`
  altında (RefineScienceCtrl/Read/Helper/Define, FirecrystalScienceCtrl/Read/Helper,
  FirecrystalAndRefineScienceHelper, refine/firecrystal tree/system configleri,
  CommonItemAccelerateHelper/PopupView, CommonQuickAccelerationPopupView,
  RefineScienceSpecificPopupView vb.).
- **Yarın yapılacaklar (sırayla):**
  1. `python -X utf8 tools\gen_refine_science_config.py` çalıştır, `refine_science_config.json`'ı doğrula.
  2. `tools/refine_science.py`: iki ağaç (spar+refine) ortak kuyruk, 8 req handler, begin
     (maliyet/ön koşul/zero-time anında tamam/4105/4206), speed_up (elmas + item + update/complete push),
     complete_immediately (aktifken kalan süre elması; değilken steel grubu + elmasla anında satın alma),
     stop (%50 iade), tick + offline recovery, `notify_<...>_all_research` login push'u (yalnız
     state doluysa; taze init 56 push korunur), audit + ledger, `natural_start` kapısı
     (spar F35+gün 225 / refine F35+gün 701), legacy `features_more` delegasyonu.
  3. `tools/test_natural_refine_science.py`, smoke/regresyon (`test_natural_unlock_module`,
     `smoke_handlers`, `audit_natural_freebies`), `PROJECT_STATUS.md` + `docs/DURUM_RAPORU.md`,
     GitHub push.
  4. T11/T12 kışla eğitim kapısı ve 100082/100083 doğal kaynakları (Crystal Refining Lab 336 /
     ilgili etkinlikler) sonraki adım.

### 23) Crystal bilimleri gerçek modülü: Firecrystal/Spar (37, T11) + Refine Science (45, T12) — 31.12.2026
- **Config:** `python -X utf8 tools\gen_refine_science_config.py` çalıştırıldı →
  `tools/refine_science_config.json` (851.773 byte): spar 30 tech / 264 timed level / 30 tree;
  refine 69 tech / 1662 level (78 zero-time x01..x06) / 54 tree; `rules`: time_convert_price
  0.2222222222222222, resource_convert_price {102:1,103:1,104:5,105:20,192:1,193:1,194:5,195:20},
  resource_convert_factor 0.0005, steel_group [106,100082,100083], speedup_items
  {'5': 200401..200406 (60..86400s), '6': 200101..200106 (60..86400s)}; spar open F35+gün 225
  (stop %50), refine open F35+gün 701 (stop %50).
- **`tools/refine_science.py`** (yeni, 8 req handler'ın sahibi; `__module__=refine_science`):
  - State `data["spar_science"]` / `data["refine_science"]`: `researched {tid: lev}`,
    `researching {tid_lev: {endtime,qid,cost_time,_paid,_base_time}}`, `done`; okuma yolları
    boş state anahtarı oluşturmaz.
  - **Ortak tek kuyruk:** iki ağaçta aynı anda en fazla 1 aktif araştırma; ikinci `begin` → 4206
    (`err_cost_item_fail`), maliyet düşülmez.
  - **Doğal kapı:** `natural_unlocked` = Fırın 35 + sunucu günü (spar 225, refine 701; UTC
    çapası `unlock_module.server_day`); kapı öncesi 8 uç → 3503, state/audit/ledger yok.
    Legacy fixture (`natural_start` yok) eski `features_more` handler'larına delege edilir.
  - **`begin_research {tid_lev,qid}`:** seviye sırası `lev == researched+1 <= limit_lv`;
    ön koşullar tip 5 (bina, ör. 337 WarCollege 35..80) ve tip 14 (teknoloji; refine önce,
    yoksa spar'a fallback — client `IsConditionSatisfy`); maliyet gerçek envanterden
    (102..106 resources + 100082/100083 backpack), eksikse **4105** `err_reduceitemfail`;
    `cost_time=0` (x01..x05 weapon + x06 T12 unlock) anında tamamlanır (researched + complete
    push + audit, researchinfo yok); süreli satırlar `features_live._build_duration`
    (WSS scale 0.01, cap 300s) ile `researching`'e yazılır, `researchinfo` döner, audit
    `{kind}_science_start` + ledger `{kind}_science_begin`.
  - **`research_speed_up {tid_lev,use_diamond,items}`:** `use_diamond=true` → kalan süre
    elması `ceil(kalan*0.2222)` (101), yoksa 51; item'lar Scientific/Common hızlandırma
    olmalı (aksi 60), stok yetersiz 51; item süresi `result_condition[1]` sn × adet; kısmi
    → `endtime` azalır + `notify_<...>_research_update` + bag delta + audit
    `{kind}_science_speedup`; yeterliyse tamamlanır + `notify_<...>_research_complete`.
  - **`research_complete_immediately {tid_lev}`:** (A) `tid_lev` aktif araştırma ise kalan süre
    elmasla bitirilir (`diamond_time`, audit + complete push); (B) değilse "anında satın alma":
    steel grubu (106/100082/100083) tam sahiplenilmiş olmalı (yoksa 51), tüketilir; eksik
    diğer kaynaklar `resource_convert_price × resource_convert_factor` elmasıyla (102/103=1,
    104=5, 105=20; `500007` ×15), süre `ceil(ölçekli süre*0.2222)`; sadece sıradaki seviye
    (atlanırsa 3503). Push complete + resource/backpack del + audit `via=instant_buy` + ledger.
  - **`research_stop {tid_lev}`:** aktif araştırmayı iptal, ödenenin %50'si (floor) iade
    (resource/backpack + push add), audit `{kind}_science_stop`; aktif yoksa 3503.
  - **tick / offline:** `mock_server.py` tick'ine `refine_science.tick` eklendi; süresi dolan
    araştırma tamamlanır (researched, complete push, audit `via=timer`, güç push'u).
    `refine_science.init_pushes` login'de süresi geçmiş araştırmayı tamamlar ve yalnız o
    ağaçta kalıcı state varsa `notify_<...>_all_research` push eder (taze doğal 56 push
    korunur; örn. F35'te spar state varken 59, ikisi de varken 60).
  - **Güç:** `live_state.compute_power` crystal `add_combat` toplamını ekler
    (`RefineScienceCtrl:GetSciencePower` mantığı); tamamlanmada `notify_player_power_update`.
  - **Entegrasyon:** `mock_server.py` import + `make_init_pushes` crystal push'ları + tick;
    `live_state.compute_power`; `natural_cleanup` ek sarmalayıcı gerektirmez (modül kendi
    kapısını uygular, `features_more` generic wrap'ı dışında kalır). `audit_natural_freebies
    refine_science` / `spar_science` temiz.
- **`tools/test_natural_refine_science.py` → PASS 51:** config kanıtları; taze doğal 56 push;
  F1 ve F35+gün 1 kilitli 3503 + state/audit/ledger yok; gün 226 spar açık/refine kilitli;
  WarCollege 35 ön koşulu; maliyetsiz 4105; 700101 begin (qid 1, süre 288, maliyet, push,
  audit, ledger); 4206 ortak kuyruk; tip 60 / stok 51; 200401 ile kısmi hızlandırma (update
  push + bag del + audit); elmasla bitirme (51 elmas, complete push, +60000 güç, ledger);
  700102 stop (%50 iade + audit) ve tekrar stop 3503; 700102 tick ile tamamlanma; 700103
  offline tamamlanma + restart 59 push (56+2 garden+1 spar); gün 702 refine açık; 7007
  öncesi 1000101 3503; 58 spar seviyesi (55 instant-buy isteği) ile 7007=1 (T11); 1000101
  begin anında tamam (maliyet 40000/10/70); 1000601 ön koşulu; 10001..10005 + 1000601
  (T12, 10006=1); 1000701 süreli araştırma (300s) + maliyet + audit; ortak kuyrukta spar
  4206; refine kısmi 200401 (update) + 200402 ile bitirme; complete_immediately aktifken
  0 elmas 51 / 5000 elmas ile 67 elmas harcama; instant-buy 1000901 (eksik 102/104/105
  elmasla, 67+550=617 elmas, steel grubu tüketimi, audit/ledger); eksik 100082 51; seviye
  atlama 3503; tekrar begin 3503; ikinci restart 60 push + iki all_research + kalıcı
  haritalar + güç 28.864.260; legacy fixture families davranışı korunur.
- **Regresyon:** `test_natural_unlock_module` 51, `test_natural_midgame` 23,
  `test_natural_gear_source` 8, `test_natural_arena_slg` 60, `test_natural_early_game` 94,
  `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52,
  `test_economy_db` 60, `test_research` 34, `test_main_module_import` 5, `smoke_handlers`
  2082/2082 (legacy + natural) PASS. `test_client.py` (eski legacy harness) 13 grup FAIL:
  nedeni bu değişiklik dışı bayat beklentiler (lupa modülü yok, eski init push sayısı,
  refsproto Lua harness, eski `families` anahtarları); refine/spar bölümü kendi test grubunda
  KeyError('alliance_arsenal') öncesi çalışıp geçti, ayrıca legacy delegasyonu yeni testte
  ayrıca doğrulandı.
- **Limitler / dürüst notlar:**
  - 100082 (`Firecrystal_Refine`) ve 100083 (`Firecrystal_Particle`) doğal gelir kaynağı
    henüz bağlanmadı (client'ta Fırın 55+ Crystal Refining Lab 336 / etkinlik-mağaza);
    araştırma gerçek envanteri tüketir, testler envanteri state'e koyarak doğrular.
  - T11/T12 asker eğitimi kapısı (kışla) spar 7007/8007/9007 ve refine 10006/11006/12006
    ile henüz kilitlenmedi; kışla yalnız `unlock_camp_level` kontrol ediyor.
  - Instant-buy süre elmas bedeli sunucu ölçekli süre (cap 300s) üzerinden hesaplanır;
    client diyaloğu ham config süresinden daha yüksek gösterebilir (modül docstring'inde not).
  - Sunucu qtype 8 kuyruk girdisi tutmaz; client'ın gönderdiği `qid=0` 1'e normalize edilir
    (mevcut `research.py` ile aynı davranış; client `GetQueueByType(FirecrystalScience)` 0 döner).
  - Hızlandırma item'ları yalnız Scientific (200401..200406) + Common (200101..200106);
    `item_use` içindeki diğer tipler (ör. 200601) bu kuyruk için client'ta da kullanılmıyor.

### 24) Crystal kaynakları + T11/T12 kışla kapısı: Spar Purify (bina 336), spar mağazası 1101 — 31.12.2026
- **Client kanıtı:**
  - `systemconfig.spar_purify`: `purify_condition=[5,336,1]` (Crystal Refining Lab 336 lv1),
    `super_purify_condition=[5,336,1, 5,301,55, 32,33]` (bina 336 + Fırın 55 + modül 33).
  - `spar_purify_cnf` (ConfigMeta.BuildMeta(slot1) varsayılanlarıyla): 9 günlük kademe;
    kademe 1-5 maliyet 102..105 (5000/10000/20000/30000/40000), kademe 6-9 varsayılan 50000;
    ödül tüm kademelerde ağırlıklı 100081 (x1..5; 4000/3000/1500/1000/500); koşullar:
    1-5 `[32,32]` (modül 32 = Crystal_4_To_5, gün 155), 6 `[11,225]`, 7 `[32,33]` (gün 323),
    8 `[32,34]` (gün 491), 9 `[11,701]`.
  - `spar_super_purify_cnf`: haftalık üst sınır 100; kademe aralıkları 1..20/21..40/41..60/
    61..80/81..100 → 100081 x20/50/100/130/160; ödül ağırlıklı 100082 (x1..12); günün ilk
    super purify'ı %50 indirimli (`floor(x*0.5)`; PurifyCtrl.IsFirstTime/GetSuperPurifyConsume).
  - Sayaç sıfırlama: `purify_count` UTC gün (`TimeUtil.IsSameDay`), `super_purify_count`
    Pazartesi 00:00 UTC haftası (`TimeUtil.IsSameWeek`/`MondayZeroTime`, utc_offset=0).
  - `build336`: lv1 `pre=[301,30]`, cost {}, süre 2s, `unlock_condition={32,32}` (modül 32 →
    gün 155); `build_levels.json` 336 max_lv 1.
  - Mağaza 1101 (`store_base_conf[11011]`: condition `[11,225]`, `store_item_sp_conf`):
    110110101 10×100081 → 13×100083 (limit 200, koşul []); 110110201 5000 steel → 1×100083
    (limit 20, []); 110110401 10×100081 → 13×100083 (koşul [24,1,700]); 110110402 aynı
    (koşul [24,701,999999]); 110110102/202/301 `[11,9999]` (pratikte kapalı). `count` alanı
    (alış başına ürün adedi) temel katalogda yoktu; `gen_shop_sp_fields.py` ile 365 ürün
    için `count`, 1101 ürünleri için `refresh_condition` eklendi.
  - Kışla: `FirecrystalScienceHelper.GetIsUnlockSoldierT11` / `RefineScienceHelper.
    GetIsUnlockSoldierT12` ilgili `add_type=2` teknolojisinin araştırılmış olmasını ister:
    T11 7007/8007/9007, T12 10006/11006/12006 (piyade/süvari/okçu).
- **`tools/gen_spar_purify_config.py` → `tools/spar_purify_config.json`** (9 kademe, 5 super
  aralığı, yapılandırılmış koşullar, kurallar). `tools/gen_shop_sp_fields.py` →
  `shop_catalog.json` güncellemesi (count + 1101 koşulları).
- **`tools/spar_purify.py`:** `req_spar_purify` (günlük kademe ilerlemesi; bina 336 yoksa/
  modül 32 yoksa 10051, kademe bitti 10053, kaynak yok 51; kaynak düşümü + ledger
  `spar_purify`, ağırlıklı 100081, audit `spar_purify`, resource del + backpack add +
  `notify_spar_info` push, cevap `items`) ve `req_spar_super_purify {count}` (koşul yoksa
  10052, hafta bitti 10054, aşım 10055, 100081 yok 51; sıralı aralık maliyeti + günün ilk
  işlemine %50 indirim; ağırlıklı 100082 toplamı; audit `spar_super_purify`, backpack delta +
  `notify_spar_info`, cevap `items` + `time`). Login `notify_spar_info` artık
  `spar_purify.push_payload(data, now)` (taze hesap 56 push, sıfır sayaç). Legacy fixture
  eski `features_more` aile davranışına delege edilir. Doğal kapı kodları sistemin kendi
  client hata kodlarıdır (10051/10052), state/audit mutasyonu yoktur.
- **`tools/features_live.py`:** bina 336 doğal hesapta modül 32 (gün 155) öncesi 3503;
  `h_shop_info`/`h_shop_refresh`/`h_shop_buy` doğal hesapta mağaza 1101 için gün 225 öncesi
  3503; `_shop_cond_ok` ürün `refresh_condition` (tip 11 gün≥, tip 24 gün aralığı; bilinmeyen
  tip = kapalı); `h_shop_buy` ürün başına `count` kadar verir (give = count × alış, push/audit
  `give`/`per_unit`). `tools/features_gameplay.py`: mağaza 1101'e "ucuz ürün" ekleme kancası
  atlandı (yalnız gerçek config ürünleri). `features_live._start_barrack`: doğal hesapta
  T11/T12 eğitim ve yükseltme (T11→T12) araştırma yoksa 3503. `refine_science.py`:
  `SOLDIER_TIER_TECH`, `researched_level`, `soldier_tier_unlocked` yardımcıları.
- **`tools/mock_server.py`:** `import spar_purify` (refine_science sonrası, natural_cleanup
  öncesi) + `notify_spar_info` init push'u modülden. `smoke_handlers.py` iş kuralı kod
  allowlist'ine 10051..10055 eklendi (natural smoke 2082/2082).
- **`tools/test_natural_spar_purify.py` → PASS 60:** config kanıtları (9 kademe, super
  aralıkları, koşullar, mağaza 1101 count/koşul, bina 336, modül günleri); ağırlıklı seçim
  sınırları; UTC gün / Pazartesi hafta sınırları; günün ilk super işlemi tespiti; taze doğal
  56 push + sıfır `notify_spar_info`; F1 kilitli (10051/10052/3503, state/audit/ledger yok);
  F30+gün 1'de 336 → 3503; gün 156'da 336 gerçek kuyrukla (maliyet {}, 1s ölçekli) → lv1;
  kademe 1/2 (5000/10000, 100081 x2/x3, audit/ledger/push), kaynak yokken 51, kademe 3-5
  gerçek ağırlıklı çekilişle, 6. istek 10053, gün dönümü sıfırlaması ve tekrar kademe 1,
  gün 226'da kademe 6 (50000) + 7. istek 10053, gün eşikleri (154→0,155→5,224→5,225→6,323→7,
  491→8,701→9); super purify: 10052 (F30/gün 226) → gün 324+F55 açık, 100081 yok 51, ilk işlem
  %50 indirim (10) + 100082 x2 + audit/push/cevap time, ikinci işlem 20, aralık geçişi 20→50
  (19'dan count=2 → 70), 99'dan count=2 → 10055, 100/100'de 160 maliyet, sonra 10054, hafta
  sıfırlama + indirim tekrar; mağaza 1101: gün 324 bilgi listesi {110110101,110110201,110110401},
  5000 steel → 100083 x1 + push/audit, yetersiz 51, 10×100081 → 13×100083 (count), limit 20,
  gün 702'de 401 kapanır/402 açılır, 402 count=2 → 26×100083; kışla kapısı: araştırmasız
  T11/T12 eğitim ve T10→T11 yükseltme 3503 (state sabit), T1 eğitim çalışır, 7007 ile T11
  piyade eğitim + iptal, diğerleri 3503, 7007/8007/9007 + 10006 ile T11 süvari/okçu ve T12
  piyade eğitim, T11→T12 yükseltme (idle 11100 tüketimi) ve iptal, T12 süvari 11006 yoksa
  3503; restart kalıcılığı (336, sayaçlar, 100082=53, 100083=14, shop buys, araştırma state,
  `notify_spar_info`); legacy fixture (spar_purify aile davranışı, mağaza 1101 gün kapısı yok,
  5000 steel → 100083 x1).
- **Regresyon:** `test_natural_refine_science` 51, `test_natural_unlock_module` 51,
  `test_natural_midgame` 23, `test_natural_gear_source` 8, `test_natural_arena_slg` 60,
  `test_natural_early_game` 94, `test_natural_guards` 73, `test_new_player_start` 50,
  `test_fresh_e2e` 52, `test_economy_db` 60, `test_research` 34, `test_main_module_import` 5,
  `test_family_shops` 8, `test_hospital_vip` 61, `test_pets` 97, `smoke_handlers` 2082/2082
  (legacy + natural) PASS; `audit_natural_freebies` (spar_purify, spar_super_purify,
  shop_buy, barrack_train, barrack_upgrade) temiz.
- **Limitler / dürüst notlar:**
  - Spar Laboratory etkinliği (activity 2602001-2602004: `req_spar_laboratory_exchange/get_
    quest_reward/buy_gift_by_diamond`, `req_spar_leak_buy`, `notify_spar_laboratory_*`) ve
    Firecrystal Week/mission etkinlikleri hâlâ generic `features_more` (doğalda 3503);
    ek 100082/100083 kaynakları ileride bağlanmalı.
  - Mağaza 1101 ürün `refresh_condition` kuralları yalnız 1101 için uygulanıyor; diğer
    mağazaların ürün koşulları (stove günü vb.) katalogda yok (davranış değişmedi).
  - `count` alanı tüm katalog ürünlerine eklendi (56 üründe >1); mevcut mağaza satın alma
    davranışı bu ürünlerde config'e uygun hale geldi.
  - Canlı 30101 sunucusu 14:01'de açılan süreçle (PID 16332) çalışıyor; bu turdaki yeni
    modüller (spar_purify/mağaza/kışla kapısı) ancak sunucu yeniden başlatıldığında yüklenir
    (cihaz bağlı olduğu için kesinti yapılmadı; legacy canlı state doğal kapıları etkilemez).

### 25) Spar Laboratory etkinliği (FireCrystalLab, activity 2602001-2602004) — 31.12.2026
- **Client kanıtı:** `activity_prefab` 2602001..2602004: activity_type 2602, ad
  `spar_ui_01`, `duration=[172800,0]` (48 saat). `spar_laboratory_exchange`: 23 satır
  (faz başına 5/6/6/6); ör. id 1: 720001 x4 → 100081 x4 + 200103 + 100013/23/33/43
  (limit 5); id 5: 720001 x500 → 100081 x300 + 510005 x10 + ... (limit 1).
  `spar_laboratory_gift`: 20 satır (faz başına 5); pay_type 1 = 500 elmas (101) → 720001 x1
  (limit 15), pay_type 2 = nakit (110499.., sunucu tarafı yok). `spar_laboratory_task`:
  faz başına 2 görev — task_type 137 (num 5.000.000, jump [40031 Search_Resource, 102],
  ödül 720001 x1, task_limit 5) ve task_type 122 (num 10, condition [200,201], jump
  [40042 RadarWeakGuide], ödül 720001 x1, task_limit 5). Protokol: `FireCrystalLabCtrl`
  (`notify_spar_laboratory_activity {data{id,starttime,endtime,quests,gifts,exchanges}}`,
  `notify_spar_laboratory_quest_update {quest}`, `req_spar_laboratory_exchange {id,count}`
  → `exchange`, `req_spar_laboratory_buy_gift_by_diamond {gift_id,count}` → `gift`,
  `req_spar_laboratory_get_quest_reward {quest_id}` → `quest`+`rewards`); client hata
  kodları: 9951 pay_type, 9952 hediye limiti, 9953 görev alınamaz, 9954 takas limiti,
  9955 hediye yok, 9956 laboratuvar açık değil.
- **Config:** `tools/gen_spar_laboratory_config.py` → `tools/spar_laboratory_config.json`
  (4 aktivite, görev/hediye/takas tabloları, kurallar, `meta.estimated`).
- **`tools/spar_laboratory.py`:**
  - State `data["spar_laboratory"] = {activity_id, starttime, endtime, quests:{qid:{count,
    receive_count, acc}}, gifts:{gid:count}, exchanges:{eid:count}}`; faz değişince sıfırlanır.
  - **Çizelge (estimated):** çapa = sunucu günü 155 (modül 32 Crystal_4_To_5); 4 faz 172800s
    ile id sırasıyla döner (8 günlük döngü). Çapa öncesi etkinlik yok → 9956, state/audit yok.
    Login `init_pushes` yalnız aktif fazda `notify_spar_laboratory_activity` push eder (taze
    hesap 56 push; gün 155+ hesapta +1). `tick` fazı bir kez başlatır/duyurur
    (`spar_laboratory_phase_start` audit) ve faz değişiminde yeni aktiviteyi push eder.
  - **Takas (`h_spar_laboratory_exchange`):** aktif fazın takas id'si (değilse 3503),
    limit aşımı 9954, jeton (720001) yetersiz 51; jeton düşülür, ödüller
    `experts._grant_pairs` ile verilir (backpack/resource), audit
    `spar_laboratory_exchange`, backpack del + add push, cevap `exchange{id,count}`.
  - **Hediye (`h_spar_laboratory_buy_gift_by_diamond`):** pay_type 1 için elmas (101) ×
    pay_id[1] × count düşülür (yetersiz 51 → `spar_laboratory` ledger nedeni), ödül
    (720001) eklenir; limit 9952, pay_type 2 → 9951, bilinmeyen 9955, faz dışı id 9955;
    audit `spar_laboratory_gift_buy`, cevap `gift{id,count}`.
  - **Görev ödülü (`h_spar_laboratory_get_quest_reward`):** `claimable = count -
    receive_count`; 0 ise 9953; ödül × claimable verilir, `receive_count = count`; audit
    `spar_laboratory_quest_reward`, cevap `quest{id,count,receive_count}` + `rewards`.
  - **Görev ilerlemesi (estimated tetikleyiciler):** `on_resource_gathered` (features_live
    tick dünya toplama tamamlanması; task_type 137, jump[1] kaynak id eşleşmesi; 5.000.000
    → +1 birim) ve `on_intel_event` (radar `h_intel_end` ve `h_intel_finish_all`; task_type
    122; 10 olay → +1 birim); task_limit 5'e kadar; `acc` artışı kaydedilir, birim
    tamamlanınca `notify_spar_laboratory_quest_update` push + `spar_laboratory_quest_progress`
    audit (`estimated_trigger:true`).
  - Legacy fixture eski `features_more` aile davranışına delege edilir.
- **Entegrasyon:** `mock_server.py` (import, init `lab_pushes`, tick), `features_live.tick`
  (toplama kancası + `notify_spar_laboratory_quest_update` push), `radar.py`
  (`h_intel_end` / `h_intel_finish_all` kancaları); `smoke_handlers.py` allowlist'ine
  9951..9956 eklendi (natural smoke 2082/2082).
- **`tools/test_natural_spar_laboratory.py` → PASS 47:** config (çizelge, 4 faz, 2 görev/5
  hediye/5-6-6-6 takas, 137/122, 720001/101, tahmin işaretleri); saf çizelge fonksiyonu
  (çapa öncesi yok, 4 faz 48'er saat, 8 günde döngü); taze doğal 56 push + state yok; gün 1
  üç uç → 9956 + state/audit/ledger yok; gün 155 init 57 push (payload 2602001, [anchor,
  anchor+48h], 2 görev sıfır, 5 hediye, 5 takas, state yaratılmaz); tick → state + audit +
  push (tekrar tick yok); jetonsuz takas 51, bilinmeyen id 3503, count 0 → 3503; hediye
  500 elmas → 720001 x1 (audit/push), count=2 → 3, yetersiz 51, nakit hediye 9951,
  bilinmeyen 9955, limit 15 (count=12 → 15), aşım 9952; takas limit aşımı 9954, takas 1
  (4 jeton → 100081 x4 + ..., push/audit), tekrar → 2, count=3 → limit 5, sonra 9954,
  takas 5 jetonsuz 51 → 500 jetonla 100081 x300 + 510005 x10; görev 137: ödül öncesi 9953,
  toplama kancası 4.999.999 → acc, yanlış kaynak 103 etkisiz, +1 → count 1, 5.000.000 →
  count 2, claim → 720001 x2 + receive_count 2 + push/audit, tekrar 9953, bilinmeyen 3503;
  görev 122: radar `finish_all` 5 tur (15 olay) → count 1 + acc 5 + 1 quest_update push,
  `end_battle` +1 → acc 6, claim → 720001 x1; gün 157 faz 2602002 (init payload, tick
  state sıfırlama + push + audit #2), eski faz id'leri 3503/9955/3503, yeni faz hediye
  (3999905) + takas (6) + nakit 3999906 9951, faz 2 toplama → 1370003 count 1; restart
  kalıcılığı (state, init payload, jeton/elmas, 1370003 claim); legacy fixture (features_more
  code 0, init push yok, `spar_laboratory` state yok).
- **Regresyon:** `test_natural_spar_purify` 60, `test_natural_refine_science` 51,
  `test_natural_unlock_module` 51, `test_natural_midgame` 23, `test_natural_gear_source` 8,
  `test_natural_arena_slg` 60, `test_natural_early_game` 94, `test_natural_guards` 73,
  `test_new_player_start` 50, `test_fresh_e2e` 52, `test_economy_db` 60, `test_research` 34,
  `test_main_module_import` 5, `test_family_shops` 8, `test_radar` 25,
  `test_natural_travel_gate` 36, `test_natural_arsenal_gate` 17,
  `test_natural_alliance_showdown_gate` 16, `test_natural_alliance_duel_gate` 27,
  `test_natural_capital_war_gate` 31, `test_natural_arena_unlock` 30, `test_natural_guide`
  42, `test_natural_snow_guide` 37, `test_garden_activity` 34, `smoke_handlers` 2082/2082
  (legacy + natural) PASS; `audit_natural_freebies spar_laboratory/spar_purify` temiz.
  Güncellenen testler: `test_natural_refine_science` (gün 226 restart 59→60, gün 702
  restart 60→61: +1 Spar Laboratory push) ve `test_natural_unlock_module` (gün 702 init
  59→60: +1 Spar Laboratory push).
- **Limitler / dürüst notlar:**
  - **Çizelge `estimated`:** çapa (gün 155) ve 4 fazlık 48 saatlik döngü client config'te
    yok (client yalnız sunucunun push ettiği start/end zamanlarını kullanır); `activity_prefab`
    süresi (172800s) ve kristal çağı başlangıcı (modül 32 → gün 155) esas alındı.
  - **Görev tetikleyicileri `estimated`:** client görev tipi 122/137 değerlendirmesi içermez;
    jump hedefleri (102 meat toplama; RadarWeakGuide) ve `num` değerlerinden türetildi.
    Gerçek sunucu kuralları farklıysa yalnız bu oranlar değişir, protokol/ödüller config'ten.
  - Nakit hediyeler (pay_type 2) gerçek ödeme gerektirir → 9951; `notify_spar_laboratory_
    preview` (yaklaşan faz önizlemesi) push edilmiyor; FireCrystalLeak etkinliği
    (`req_spar_leak_buy`, `notify_spar_leak_info`) henüz generic `features_more` (3503).
  - Canlı 30101 sunucusu 14:01'de açılan süreçle (PID 16332) çalışıyor; bu turdaki
    `spar_laboratory` değişiklikleri diskte olup bir sonraki yeniden başlatmada yüklenir
    (cihaz oturumu kesilmedi).

### 26) FireCrystalLeak etkinliği (Flame and Fangs, activity 2705001, tip 2705) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2705001]`: activity_type 2705, ad
  `flame_and_fangs_ui_01`, `duration=[172800, 86400]` (48 saat aktif, 24 saat redeem),
  `ending_reminder_seconds=43200` (12 saat önizleme). `intel_event_config` 8 satır
  (`table_id` 1..8): koşullar `[10,70]`, `[11,330]`, `[11,1]`, `[11,155]`, `[11,225]`,
  `[11,323]`, `[11,491]`, `[11,701]`; tümü currency 610601, activity_id 2705001,
  `event_additional_rewards [610601,1]`, mail 10069; `event_expired_item_exchange`
  satır 1/2 `[100013,1]`, diğerleri (ConfigMeta default) `[100113,1]`; calendar_rewards
  satır bazında override. `intel_event_store` 76 satır (tablolar 2..8: 10/9/10/11/12/12/12);
  ör. tablo 5: 402 = 100083 x8 / 3 (limit 5); tablo 6: 503 = 100082 x1 / 20 (limit 2);
  tablo 8: 701 100081 x9/5, 702 100083 x9/3, 703 100082 x2/30. `intel_event_refresh[2705001]`:
  quest_num 999, `quality_rate [5,10000]`, `type_num [11,2,2]` (2 adet tip-11 intel olayı),
  upgrade_require 0. `intel_config` tip 11 = 11001..11010 (power_level 1..10, kalite 5,
  existence 54000s, beat_reward).
- **Protokol / client davranışı (`FireCrystalLeakCtrl`, `RadarRead`,
  `FireCrystalLeakHelper`, `FireCrystalLeakActiveSubPanel`, `ShopItem`):**
  - `notify_spar_leak_info {base{id, serial_no, cur_stage_idx, stage_ts[4]},
    buy_info[*item()], table_id}`. Client aşamayı `stage_ts[cur_stage_idx+1] <= now`
    olunca ilerletir: STAGE PREVIEW=1, ACTIVE=2, REDEEM=3, END=4; `stage_ts` =
    [döngü başı, önizleme sonu, aktif sonu, redeem sonu]. `buy_info` auto-map (`*item()`)
    = {mağaza index: alınan adet}; client mağaza stoğunu `limit_num - bought` hesaplar.
  - `req_spar_leak_buy {activity_id, index, count} -> {code}`; yanıt şemasında yalnız
    `code` var, `request_data`'yı client NetMsg kendi ekler (`_OnSyncExchangeResult`
    `request_data.index/count` okur). Client hata kodları: 10202 `err_spar_leak_locked`
    (etkinlik/aşama kapalı), 10201 `err_spar_leak_not_enough_count` (stok aşımı);
    sunucu ayrıca bilinmeyen index/count<=0 → 3503, 610601 yetersiz → 51.
  - Mağaza tablosu `RadarRead.GetActivityEventConfigByWarZoneDays` mantığıyla seçilir:
    satırlar `table_id` sırasıyla tersten taranır, koşulu tutan ilk satır (gün >= eşik)
    seçilir → gün 1..154 tablo 3, 155..224 tablo 4, 225..322 tablo 5, 323..490 tablo 6,
    491..700 tablo 7, 701+ tablo 8 (satır 1/2 diğerleri tarafından gölgelenir). Tablo
    döngü başına bir kez (döngü başlangıç günü) sabitlenir.
- **Config:** `tools/gen_fire_crystal_leak_config.py` → `tools/fire_crystal_leak_config.json`
  (activity, schedule estimated, events 8, store 76, refresh, rules).
- **`tools/fire_crystal_leak.py`:**
  - State `data["fire_crystal_leak"] = {serial_no, start, stage_idx, table_id,
    buy_info:{index:count}, expired_exchange?}`; yeni haftalık döngüde sıfırlanır.
  - **Çizelge (estimated):** çapa = sunucu günü 155 (modül 32 / kristal çağı); 604800s
    haftalık döngü: PREVIEW 43200s, ACTIVE 172800s, REDEEM 86400s, kalan 302400..604800s
    boşluk (END). Client yalnız sunucunun push ettiği `stage_ts`'i kullandığından çapa
    config'te yoktur; `activity_prefab` süreleri + gün 155 çapası kullanıldı.
    `init_pushes` yalnız önizleme/aktif/redeem boyunca (gün 155+) `notify_spar_leak_info`
    push eder (taze hesap 56 push; gün 155+ +1). `tick` aşama/segment değişiminde state
    günceller, `fire_crystal_leak_stage` audit (`estimated_schedule:true`, stage_ts,
    table_id) yazar ve push eder; aynı aşamada tekrar audit/push yok.
  - **Mağaza (`h_req_spar_leak_buy`, doğal):** ACTIVE(2) ve REDEEM(3) açık; activity_id
    yanlış/aşama dışı → 10202; tablo satırı yok/count<=0 → 3503; `bought+count > limit`
    → 10201; 610601 (currency) yetersiz → 51; 610601 düşülür, ürün `item[0]` ×
    `item[1]*count` `experts._grant_pairs` ile verilir (backpack/kaynak), `buy_info`
    güncellenir, `fire_crystal_leak_buy` audit (index, count, cost, currency, rewards,
    table_id, stage, serial_no), `notify_backpack_update` del/add + gerekiyorsa
    `notify_resource_update` push edilir. Legacy fixture `features_more`'a delege edilir.
  - **Döngü sonu (END):** kalan 610601, o döngünün `event_expired_item_exchange` çiftiyle
    (`[hedef_item, birim_başı_adet]`; tablo 4 → 100113 x1) dönüştürülür; state stage 4 +
    `expired_exchange`, `fire_crystal_leak_stage` (END) + `fire_crystal_leak_expire`
    audit, backpack del/add push. Boşlukta tick tekrar dönüştürmez; çevrimdışı kalıp
    yeni döngüye geçilirse eski döngü önce sonlandırılır.
  - **Radar entegrasyonu:** ACTIVE boyunca `intel_event_refresh[2705001]` havuzu:
    `type_num [11,2,2]` → 2 tip-11 olay (quest_num 999 yerine board cap 2; kalite
    [5,10000], power_level sınırı `intel_config`). `radar.py` `_sync_leak_board` /
    `_leak_pool` ile ACTIVE'e girerken normal olaylar silinip tip-11 olaylar üretilir,
    ACTIVE'den çıkınca tip-11 olaylar silinip normal radar havuzu doldurulur (del/events
    push). Tip-11 intel olayı `req_intelligence_receive` / `receive_onekey` ile
    alındığında `event_additional_rewards` = 610601 x1 eklenir (audit `intel_receive` /
    `intel_receive_onekey` rewards içinde görünür).
- **Entegrasyon:** `mock_server.py` (import, init `leak_pushes`, tick), `radar.py`
  (`_leak_pool`, `_sync_leak_board`, `_topup`/tick/receive kancaları, quality_rate
  normalizasyonu, `tick` dönüşü mode_gone), `smoke_handlers.py` allowlist 10201/10202;
  güncellenen testler: `test_natural_spar_laboratory` (gün 155 init 57→58: +1 leak push),
  `test_natural_refine_science` (gün 226 restart 60→61, gün 702 restart 61→62),
  `test_natural_unlock_module` (gün 702 init/restart 60→61).
- **`tools/test_natural_firecrystal_leak.py` → PASS 45:** config (activity/schedule/
  event 8 satır/store 76/refresh tip 11 / key satırlar); gün eşikleri tablo 3→8;
  saf çizelge (aşama sınırları, serial, radar_override, init_pushes read-only); tick
  yaşam döngüsü (preview→active→redeem→gap→yeni döngü, audit, push, tekillik, kalan
  610601 x7 → 100113 x7, boşlukta tekrar yok, çevrimdışı gap atlama); HTTP doğal sunucu
  (gün 1 56 push + kilit 10202; gün 156 58 push + stage 2/table 4; tick state/audit/push;
  radar havuzu 2 tip-11; mağaza: 51/3503/10202, 301 x2/x4, limit 10201, 302 x1, login
  buy_info; REDEEM fake saat ile 303 x1, gap 10202; tip-11 receive/onekey 610601
  ek ödülü, radar level 2; radar REDEEM'de normal havuza dönüş, ACTIVE'de tip-11'e
  dönüş; legacy delegasyon code 0 + state/audit yok).
- **Regresyon:** `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60,
  `test_natural_refine_science` 51, `test_natural_unlock_module` 51, `test_natural_midgame`
  23, `test_natural_gear_source` 8, `test_natural_arena_slg` 60, `test_natural_early_game`
  94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52,
  `test_economy_db` 60, `test_research` 34, `test_main_module_import` 5, `test_family_shops`
  8, `test_radar` 25, `test_hospital_vip` 61, `test_pets` 97, `test_natural_travel_gate`
  36, `test_natural_arsenal_gate` 17, `test_natural_alliance_showdown_gate` 16,
  `test_natural_alliance_duel_gate` 27, `test_natural_capital_war_gate` 31,
  `test_natural_arena_unlock` 30, `test_natural_guide` 42, `test_natural_snow_guide` 37,
  `test_garden_activity` 34, `test_event_calendar` 14, `smoke_handlers` 2082/2082
  (legacy + natural) PASS; `audit_natural_freebies` içinde `req_spar_leak_buy`/leak
  mutasyonu yok. (`test_live_stage6` eski legacy beklentisi star 5 iken admin
  full_village star 30 üretiyor; bu turdan bağımsız mevcut durum.)
- **Limitler / dürüst notlar:**
  - Çizelge `estimated` (gün 155 çapası + haftalık 12h/48h/24h + 84h boşluk); client
    config'te etkinlik takvimi yok, client yalnız sunucu stage_ts'ini kullanır.
  - `event_expired_item_exchange` için `[item, adet]` çifti "kalan 1 para birimi →
    belirtilen item x adet" olarak yorumlandı (systemconfig `expired_item_exchange` map
    deseni ve alan adından; kesin oran gerçek sunucuda farklıysa yalnız bu dönüşüm değişir).
  - Radar havuzu tip-11 olaylarını `intel_config.power_level` sınırına göre üretir;
    düşük radar gücünde (power_level 1) yalnız 11001 uygun olduğundan board 2 yerine
    1 tip-11 olay içerebilir (tick ilerledikçe uygun olaylar tamamlanır). Canlı 30101
    süreci 14:01'deki kodla (PID 16332) çalışıyor; bu turdaki FireCrystalLeak modülü
    diskte ve repoda, yeniden başlatmada yüklenir (cihaz oturumu kesilmedi).

### 27) Firecrystal Science Week (Firecrystal Week, protokoller 30311-30315) — 31.12.2026
- **Client kanıtı:** `firecrystal_mission_config`: `integral_id=277`,
  `lock_condition=[5,337,1]` (BuildingUnlock: War Academy 337 lv >= 1).
  `firecrystal_mission_group` 4 satır (order 1..4):
  grup 1 `[225,322]` gift 300279; grup 2 `[323,9999]` gift 300280; grup 3 `[323,700]`
  + `condition_2 [39,1776643200]` gift 300280; grup 4 `[701,99999]` + `[39,1776643200]`
  gift 300350. Client `GetMissionGroup()` (FirecrystalScienceTaskHelper) aktif haftanın
  Pazartesi 00:00 UTC'sindeki `GetBattleFieldOpenDayByTime` gününü kullanır, grupları
  `order` azalan sırada tarar, `condition` aralığı + `condition_2` (tip 39 Timestamp:
  `ts < server_time`) tutan ilk grubu döndürür; hiçbiri tutmazsa (1,0). `LockConditionHelper`
  Timestamp için `ts < GetServerTime()`; BuildingUnlock için `GetBuildingLevel(bid) >= lv`.
  `firecrystal_mission_progress` 16 satır (dizi id 1..16): grup 1..4 × 4 sandık,
  integral eşikleri 2/4/6/8, ödüller 100083 veya 106 steel (grup 1: 1→100083x20,
  2→106x10000, 3→100083x30, 4→106x20000; grup 4: 35/20000/50/30000).
  `firecrystal_mission_reward` 36 satır = 4 grup × 9 görev (1319412..1319420):
  `reward` (ücretsiz) `[277 x1, 100083 x10/13/13/18]`, `extra_reward` (haftalık
  ücretli hediye) `[100083 x aynı, 106 x 4000/6000/12000/8000]`.
  `basic_task_config` kategori 33 (FirecrystalScienceWeekTask): 1319412-14 tip 105
  num 1/3/5; 1319415-17 tip 134 num 10/20/40 (jump 40042); 1319418-20 tip 160 num
  5/15/30 (jump 40028). Görev tipleri: 105 = kümülatif giriş günü, 134 = intel
  görevi, 160 = Polar Terror (Japon "Fire Crystal Deep Exploration" rehberi + daily
  config eşlemeleriyle doğrulandı). Client hata kodları: 40171
  `err_firecrystal_repeat_purchase`, 40172 `err_firecrystal_already_rewarded`,
  40173 `err_firecrystal_no_rewarded_chest`; genel 901 `err_quest_unfinish`, 3503.
  `firecrystal_points_config` (100081=10, 100082=150, 100083=5) `AllianceMobilizationRead`
  ve `AllianceMobilizationQuestDetailsPopupView` tarafından kullanılır (Alliance
  Mobilization "Fire Crystal Points" görevleri); Firecrystal Week kaynağı değildir.
- **Protokol (`FirecrystalScienceTaskCtrl`, `FirecrystalScienceTaskInfo`,
  `FirecrystalScienceWeekTaskView/TaskItem/ProgressItem`):**
  - `notify_firecrystal_quests {quests *quest(id), finishs *firecrystal_quest_reward(id),
    integral, rewarded_chest_ids[], is_pay}`; client `quests` için `progress` alır,
    `finishs` için progress=config.num + `is_free_rewarded/is_pay_rewarded` alır,
    `_weekTaskGoal=integral`, `_rewardedChestIds=rewarded_chest_ids`, `_isPay=is_pay`.
  - `notify_update_firecrystal_quest {quest{id, progress}}`; `notify_update_firecrystal_integral
    {integral}`.
  - `req_get_firecrystal_quest_award {quest_ids[]}` → `{code, reward_types *pair_int_int(),
    finish_infos *firecrystal_quest_reward(id)}`. Client `finish_infos` ile görev
    bayraklarını günceller; `reward_types` (map id→tip) UI'da 0=ücretsiz+ücretli,
    1=sadece ücretsiz, 2=sadece ücretli ödül animasyonu için kullanılır.
    `request_data`'yı client NetMsg ekler; liste birden fazla görevi toplu claim eder.
  - `req_get_firecrystal_chest_award {}` → `{code, rewarded_chest_ids[]}`; istek id
    taşımaz, erişilebilir tüm alınmamış sandıkları aktif grup için verir; yanıt o
    istekte YENİ verilen sandık id'lerini döner (client bunları yerel listeye ekler ve
    fly-tip açar).
- **Config:** `tools/gen_firecrystal_week_config.py` → `tools/firecrystal_week_config.json`
  (mission, groups 4, tasks 9, rewards 36, progress 16, rules; `meta.estimated`
  `["login_day_activity_rule"]`; `meta.task_types` 105/134/160).
- **`tools/firecrystal_week.py`:**
  - State `data["firecrystal_week"] = {week_start (Pazartesi 00:00 UTC), progress:{tid:int},
    finishs:{tid:{is_free_rewarded,is_pay_rewarded}}, integral:int,
    rewarded_chest_ids:[int], is_pay:bool, login_days:[utc gün indeksi]}`.
  - **Haftalık reset:** Pazartesi 00:00 UTC (`week_start` değişince); `tick` state'i
    sıfırlar, eski özetle `firecrystal_week_reset` audit yazar ve yeni tam
    `notify_firecrystal_quests` push eder (giriş günü ilerlemesi dahil).
  - **Görev 105 (kümülatif giriş günü):** `tick` her UTC gününün ilk aktif isteğinde
    `login_days`e günü ekler, aktif gruptaki tip 105 görevlerini gün sayısına göre
    (1/3/5 tavan) ilerletir; değişenler için `notify_update_firecrystal_quest` +
    `firecrystal_week_login_day` audit.
  - **Görev 134 (intel):** `radar.h_intel_receive` (+1) ve `h_intel_receive_onekey`
    (+len(ids)) → `on_daily_progress(st,"intel_mission", amount, now)`; görev ilerlemesi
    (10/20/40 tavan), `firecrystal_week_progress` audit (`hook=intel_mission`) ve
    `notify_update_firecrystal_quest` push. Radar günlük `intel_mission` sayacıyla aynı
    anda tetiklenir.
  - **Görev 160 (Polar Terror):** `features_live.tick` dünya haritası tip 3 (Polar
    Terror) zaferinde `daily.add_progress("defeat_polar_terror",1)` yanında
    `on_daily_progress(st,"defeat_polar_terror",1,now)`; ilerleme 5/15/30 tavan,
    audit + push.
  - **Ödül claim (`h_req_get_firecrystal_quest_award`):** doğal + bina 337 lv>=1 kapısı
    (değilse 3503, state/audit yok); legacy non-natural `features_more`'a delege.
    Atomik doğrulama: bilinmeyen görev 3503, tamamlanmamış 901
    (`err_quest_unfinish`), tüm haklar alınmış 40172. Ücretsiz ödül `277` integral_id
    ise `integral`e eklenir (backpack'e item olarak girmez), diğerleri
    `experts._grant_pairs` ile verilir; ücretli `extra_reward` yalnız `is_pay=true`
    ise verilir. Ücretsiz+ücretli birlikte → reward_type 0, sadece ücretsiz → 1,
    sadece ücretli → 2. `notify_backpack_update`/`notify_resource_update` +
    `notify_update_firecrystal_integral` push; `firecrystal_week_quest_award` audit.
  - **Sandık (`h_req_get_firecrystal_chest_award`):** aktif grubun integral eşiği
    karşılanan ve alınmamış sandıklarını toplu verir; yoksa 40173; 277/106/100083
    grant, `rewarded_chest_ids` güncelleme, `firecrystal_week_chest_award` audit,
    yeni id listesi döner.
  - **Login push:** doğal + bina 337 lv>=1 ise `notify_firecrystal_quests` (taze/kilitli
    hesap 56 push kalır; 337 açılınca +1); `init_pushes` read-only state yaratmaz.
  - **`is_pay`:** haftalık ücretli hediye (gift 300279/300280/300350) PayCtrl/GiftCtrl
    üzerinden gerçek para satın alımıdır; oyun protokolünde satın alma ucu yoktur, bu
    yüzden `is_pay` doğal akışta false kalır (nakit ödeme entegrasyonu yok). Ödeme
    sağlanırsa `extra_reward` claim yolu hazır ve test edilmiştir (state üzerinden
    `is_pay=true`).
- **War Academy 337 doğal inşası (`features_live.py`):** client `build337` satırları
  `blv 35..80` olduğundan (lv1 yok) ilk inşada hedef seviye `min(levels)=35` yapılır;
  `unlock_condition=[32,mod]` doğal kapısı: lv 35..55 modül 37 (`FirecrystalScience`,
  F35 + gün 225), lv 56..70 modül 33 (gün 323), lv 71..80 modül 34 (gün 491);
  F35 öncesi veya gün 225 öncesi 337 → 3503. `pre [301,35]`, maliyet lv35 boş, süre
  2s (ölçekli 1s) gerçek kuyrukla `lv=35` olarak tamamlanır. Mevcut F80/legacy
  kurulumları etkilenmez (`is_new_build` dalı).
- **Entegrasyon:** `mock_server.py` import + init `fcweek_pushes` + tick; `radar.py`
  intel hook push'ları; `features_live.py` Polar hook push'ları + build337; `smoke_handlers.py`
  allowlist 901/40171/40172/40173; güncellenen testler: `test_natural_refine_science`
  (gün 226 restart 61→62, gün 702 restart 62→63: +1 `notify_firecrystal_quests`),
  `test_natural_spar_laboratory` (radar finish_all test bölümünde FireCrystalLeak
  aktif saatlerinde tip-11 havuzu yerine test-local `radar_override` ile seviye havuzu
  kullanılır; 47 check korunur).
- **`tools/test_natural_firecrystal_week.py` → PASS 48:** config (mission/4 grup/9
  görev/36 ödül/16 sandık); `week_start` Pazartesi UTC sınırları; grup seçimi gün
  224/225/322/323/700/701/99999 + Timestamp condition (ts öncesi/eşit/sonrası);
  unlock 337 lv kapısı; read-only payload/init; tick gün 1..6 login ilerlemesi
  (1/1/1→1/2/2→…→1/3/5, aynı gün tekrar yok), Pazartesi reset + audit + tam payload;
  HTTP doğal: gün 1 56 push, kilitli 3503, gün 226+Monday 226 grup1; 337 F34→3503,
  F35+kuyruk→lv35, heartbeat sonrası state+3 update push; init +1 payload; sandık
  40173→claim; 1319412 ücretsiz (integral 1, 100083+10, audit/push), tekrar 40172,
  eksik 901, bilinmeyen/boş 3503; radar receive intel hook 1319415..17=1/1/1 + 3 push;
  doğrudan intel hook +9/+10/+20 tavanlar; polar hook +3/+2; **gerçek Polar Terror
  world march (tip 3) zaferi** → 1319418=5 tavan, 1319419/20=6, 2 push + audit;
  toplu intel claim (integral 4), sandık 1,2 (100083+20, steel+10000), tekrar 40173;
  `is_pay=true` pay-only 1319412 → tip 2 (steel+4000), both 1319414 → tip 0
  (100083+20, steel+8000, integral 5); mid-week init payload; 1319418 both → integral 6;
  sandık 3 (100083+30); audit sayıları; restart state + init; aynı gün login tekrarı yok;
  HTTP haftalık reset (stale week_start heartbeat) + audit + tam payload; legacy
  delegasyon code 0 + state/audit/notify yok.
- **Regresyon:** `test_natural_firecrystal_leak` 45, `test_natural_refine_science` 51,
  `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60,
  `test_natural_unlock_module` 51, `test_natural_midgame` 23, `test_natural_early_game`
  94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52,
  `test_economy_db` 60, `test_research` 34, `test_radar` 25, `test_natural_arena_slg`
  60, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity` 34,
  `test_event_calendar` 14, `smoke_handlers` 2082/2082 (legacy + natural) PASS.
- **Limitler / dürüst notlar:**
  - Giriş günü kuralı `estimated`: UTC gününün ilk aktif isteği "giriş günü" sayılır
    (rehber kümülatif giriş günü diyor; gerçek sunucu login anını ayrı tutuyorsa yalnız
    bu zamanlama nüansı değişir).
  - Haftalık ücretli hediye gerçek para (PayCtrl/GiftCtrl) gerektirir; oyun içi
    protokolü yoktur, `is_pay` doğal akışta false kalır; ücretli ödül claim kodu
    `is_pay=true` iken test edildi.
  - `firecrystal_mission_reward` grup 2/3/4 ödülleri config'ten birebir; grup 2 ve 3
    aynı ödül içerikli (13 adet 100083), farkları gift/koşul.
  - Canlı 30101 süreci 14:01'deki kodla (PID 16332) çalışıyor; FireCrystalLeak ve
    Firecrystal Week modülleri diskte ve repoda, yeniden başlatmada yüklenir (cihaz
    oturumu kesilmedi).

### 28) Polar Expedition / Journey of Light (activity 2937001, tip 2937) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2937001]`: type 2937, ad
  `polarExpedition_title_01`, `duration=[432000, 86400]` = 5 gün keşif + 1 gün
  sandık toplama; `polar_expedition_config[2937001]`: speedup_item 700020
  (Pocket Watch), speedup_time 3600, queue_gift 3001951, speedup_confirm 300,
  gift_free [700020,1], gift_free_name `polarExpeditionGift_name_01`, mail
  10241, mail_recyle 10242, auto_explore_set [1.2,0.5,1]. `polar_expedition_queue`:
  4 ekip, expedition_time 28800s (8 saat): ekip 1 unlock [1] (NoCost; UI'da
  NoCost tıklama dalı yok, sunucu initial info'da otomatik açık gönderir),
  ekip 2 [2,2000] elmas, ekip 3 [2,10000] elmas, ekip 4 [3,700021] nakit paket
  (helper queue_gift 3001951'e eşler; oyun protokolünde satın alma yok).
  `polar_expedition_reward_box`: 6 ödül grubu server günü aralıklarıyla
  [0,49]/[50,154]/[155,224]/[225,322]/[323,448]/[449,99999], flight drop
  801207. `polar_expedition_gift`: 5 hediye grubu [0,154]/[155,224]/[225,322]/
  [323,448]/[449,99999], queue_gift 3001951/3002431/3002491/3002551/3002611.
  `polar_expedition_chest_reward`: 6 grup × 4 sandık (grup 6'da 700019 yok):
  700016 ödül 100003x2+500230x5+200102x10 combine [3,801205]; 700017 ödül
  100003x5+500231x2+200103x2 combine [3,801206]; 700018 ödül
  500220x2+510001x2+200103x2; 700019 ödül 500220x10+510001x10+200103x10.
  `polar_expedition_times_reward`: 6 grup × 14 eşik (3/10/20/30/50/70/100/150/
  200/270/420/570/720/900). `drop_conf`: 801205 → 700017 x1; 801206 →
  700018 x1 %75 / 700019 x1 %25; 801207 → 700016 x1 %90 / 700017 x1 %10.
  Client hata kodları 16651..16663: conf_not_exist, unlocked, prev_locked,
  locked, not_idle, not_working, not_finish, times_not_enough,
  not_enough_combine_fail, receive_same_day, received, stage_err,
  speed_up_finish.
- **Protokol (`PolarExpeditionCtrl`, `ExploreSubView`, `BoxSubView`):**
  `notify_polar_expedition_info {info pe_act_info}` (id, start_ts, end_ts,
  serial_no, stage 2 keşif / 3 toplama, num tamamlanan sefer, receive_set
  map times→bool, team_infos, group, daily_reward_ts, cur_stage_end_ts,
  gift_group) ve `notify_polar_expedition_update {team_info pe_team_info}` (id,
  state 0 Normal/1 Exploring/2 CanReceive, end_ts, item_map chest→count).
  `req_polar_expedition_unlock {id,team_id}->{code}`;
  `start {id,team_id}->{team_info}`; `start_all {id,auto}->{team_infos}`;
  `speed_up {id,team_id,num}->{team_info,num}`; `speed_up_all {id,auto}->
  {team_infos,num}`; `get_chest {id,team_id}->{code}`; `get_all_chest
  {id,auto}->{team_infos}`; `get_times_reward {id,times}->{code}`;
  `merge_chest {id,item_id,num}->{items[{id,num}]}`; `get_daily_reward
  {id}->{code}` (tag 20301..20310). `pe_team_info.item_map` ve `receive_set`
  pair map olarak encode edilir. Sandık açma ayrı oyun protokolü
  `req_use_item` (700016..700019, use_type 38; `OpenBoxView` →
  `ItemUseHelper.JustUseItem`) üzerinden çalışır.
- **Config:** `tools/gen_polar_expedition_config.py` → `tools/polar_expedition_config.json`
  (activity, main, queue 4, reward_boxes 6, gifts 5, chests 6 grup, times 6×14,
  drops 801205-801207, schedule estimated, rules). ConfigMeta varsayılanları
  (queue expedition_time 28800, reward_box expedition_reward 801207 /
  activity_id 2937001) parse_lua_data tarafından merge edilmediğinden generator
  elle uygular; boş `slot2` elemanı atlanır.
- **`tools/polar_expedition.py`:**
  - **Çizelge (estimated):** client config'te takvim çapası yok (rehberler
    "irregular" der); 60 günlük döngü, sunucu günü 7 çapası: gün 7..11 keşif
    (432000s, stage 2), gün 12 toplama (86400s, stage 3), 54 gün boşluk. Açık
    pencere 518400s; stage 2→3 start+432000'de. Taze hesap (gün 1) ve testlerin
    çoğu (gün 155/225/226/229/702 vb.) pencere dışında kaldığından mevcut init
    push sayıları değişmedi; yalnız gün 7..12 / 67..72 ... penceresinde +1
    `notify_polar_expedition_info` gelir.
  - **Grup seçimi:** döngü başlangıç gününde `server_day(data, start)` →
    `reward_boxes` (1..6) ve `gifts` (1..5) aralıkları; döngü boyunca sabit
    (state group/gift_group).
  - **State:** `data["polar_expedition"] = {serial_no,start,end,stage,group,
    gift_group,num,teams:{id:{id,state,end_ts,item_map}},receive_set,
    daily_reward_ts,settled}`. Yeni döngüde sıfırlanır; ekip 1 otomatik açık.
  - **Ekip açma:** 16652 zaten açık, 16653 önceki ekip açık değil, 16654 kilitli
    (start/get), 16651 bilinmeyen id, 16656 etkinlik kapalı, 16662 stage 3'te
    unlock/start/speed_up/daily yasak. Ekip 2/3 elmas (101) düşer, ledger
    `polar_expedition_unlock`; ekip 4 nakit paket → 3503.
  - **Sefer:** start/start_all yalnız stage 2, Normal ekip → Exploring
    end_ts=now+28800; 16655 meşgul. `tick` süresi dolan ekipleri tamamlar:
    drop 801207 ile 700016/700017 sandığını item_map'e koyar, state 2,
    num+1, `polar_expedition_arrive` audit + `notify_polar_expedition_update`
    push (tam info push edilecekse çift sayım olmaması için update atlanır).
  - **Hızlandırma:** speed_up num Pocket Watch (700020) düşer, end_ts'den
    num×3600s azaltır; süre biterse sefer tamamlanır; yetersiz item 51,
    tamamlanmış ekip 16663, num<=0 3503, stage 3 16662. speed_up_all keşifteki
    tüm ekipler için ceil(kalan/3600) toplam watch düşer ve hepsini tamamlar;
    keşifte ekip yoksa 16663. Response `num` güncel tamamlanan sefer sayısıdır.
  - **Sandık alma:** get_chest state 2 ekibin item_map'ini `experts._grant_pairs`
    ile backpack'e aktarır (state 0); değilse 16657. get_all_chest tüm state 2
    ekipleri toplu alır, `team_infos` döner; yoksa 16657. Push backpack/resource
    add + audit.
  - **Sandık açma (`open_chest`, features_gameplay `req_use_item` kancası):**
    doğal hesapta 700016..700019 için aktif döngünün group chest_reward tablosu
    uygulanır (açık döngü yoksa güncel server günü grubu); sandık düşülür,
    ödüller backpack'e verilir, `polar_expedition_open_chest` audit + push;
    cevap `result[{id,count}]`.
  - **Sandık birleştirme:** 700016×3 → 801205 → 700017×1; 700017×3 → 801206 →
    700018 (%75) veya 700019 (%25); combine'sız/eksik sandık 16659, num<=0
    3503; kaynak sandık düşer, sonuç eklenir, `items[{id,num}]` döner, audit.
  - **Sefer ödülleri:** get_times_reward `receive_set` ve `num >= times`
    kontrolü; bilinmeyen eşik 16651, zaten alınmış 16661, yetersiz 16658;
    grup reward'ı backpack'e verilir, audit.
  - **Günlük ücretsiz:** get_daily_reward stage 2'de UTC günü başına 1 kez
    [700020,1] verir (`daily_reward_ts`); aynı gün 16660, stage 3 16662.
  - **Etkinlik sonu (settlement):** süre bitince `tick` (aktif döngü yokken)
    `settled` olmayan state'i kapatır: keşifteki ekipleri tamamlar, backpack'teki
    ve ekip item_map'lerindeki tüm Radiance sandıklarını döngü grubunun
    chest_reward'ıyla otomatik açar (backpack'ten siler, ödülleri verir),
    `polar_expedition_settle` audit + backpack del/add + resource add push;
    Pocket Watch'lar backpack'te kalır. Yeni döngüye atlarken de eski state
    önce kapatılır; tekrar tick'te çift açma yok.
  - **Legacy delegasyon:** non-natural state'te 5 uç (`unlock`, `start`,
    `start_all`, `speed_up`, `speed_up_all`) features_more generic'e,
    5 ödül ucu (`get_chest`, `get_all_chest`, `get_times_reward`,
    `merge_chest`, `get_daily_reward`) legacy_cleanup'ın 3503 handler'ına
    delege edilir; legacy init push yok, state/audit yok.
- **Entegrasyon:** `mock_server.py` import + init `polar_pushes` + tick;
  `features_gameplay.h_use_item` doğal 700016..700019 → `polar_expedition.open_chest`;
  `smoke_handlers.py` allowlist 16651..16663; `test_legacy_cleanup.py` 5 polar
  ödül ucunun sahipliğini `polar_expedition` (legacy'de legacy_cleanup'a delege)
  kabul eder; legacy davranış tüm 84 temizleme ucu için 3503/no-mutation korunur.
- **`tools/test_natural_polar_expedition.py` → PASS 70:** config (activity,
  schedule, main, queue 4, reward_box 6, gift 5, chest 6 grup+combine, times
  6×14, drops); drop sınır testleri (90/10, 75/25); saf çizelge (gün 7 çapası,
  432000/518400 sınırları, 60 gün sonra serial 2); gün→grup tablosu 12 sınır;
  read-only payload/init (otomatik ekip 1); tick başlangıç/stage 2→3/collect
  içinde uçuş tamamlanması + notify_update; HTTP doğal: gün 1 56 push + kapalı
  16656/16651, gün 7 57 push + read-only info, heartbeat tick state/audit/push,
  ekip 1 16652, ekip 2/3 elmas (12000→10000→0, ledger), önceki ekip 16653,
  ekip 4 nakit 3503, start/start_all, speed_up (2 watch -7200s; 51; 0→3503;
  +6 watch tamamlanma; 16663), speed_up_all (16 watch, num 3), get_chest/
  get_all_chest (3 sandık), `req_use_item` sandık açma (grup 1 ödülleri),
  merge 700016×3→700017, merge 700017×3→700018/700019, hatalı merge 16659/3503,
  times 3 ödülü/16661/16658/16651, daily 16660, stage 3 kilitleri 16662,
  gün 14 settlement (backpack+team2+team3 uçuşu otomatik açma, audit/push,
  watch korunur), tekrar tick yok, gün 67 yeni döngü serial2 group2/gift1
  reset + watch taşınması, restart kalıcılığı + yeni gün daily, legacy
  delegasyon + 10 handler kaydı.
- **Regresyon:** `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak`
  45, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47,
  `test_natural_spar_purify` 60, `test_natural_unlock_module` 51,
  `test_natural_midgame` 23, `test_natural_early_game` 94, `test_natural_guards`
  73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_economy_db` 60,
  `test_research` 34, `test_radar` 25, `test_natural_arena_slg` 60,
  `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity`
  34, `test_event_calendar` 14, `test_legacy_cleanup` 8, `smoke_handlers`
  2082/2082 (legacy + natural) PASS; `audit_natural_freebies polar` temiz.
- **Limitler / dürüst notlar:**
  - **Çizelge `estimated`:** Polar Expedition/Journey of Light client
    config'inde takvim çapası yoktur (rehberler "irregular" der); 60 günlük
    döngü + gün 7 çapası sunucu kuralıdır, yalnız bu zamanlamayı etkiler.
  - **Ekip 4 nakit paket:** `queue_gift` 3001951 gerçek para (5 USD pack) ile
    açılır; oyun protokolünde satın alma yoktur → 3503 (kilitli kalır).
  - **Aylık/haftalık ek paket hediyeleri** (gift_group 3001901..) ve `mail`
    10241/10242 şablonları kullanılmıyor; otomatik sandık açma ödülleri
    doğrudan backpack'e verilir (posta yerine) ve audit'lenir.
  - **Rastgelelik:** uçuş sandığı %90/%10 ve merge %75/%25 sunucu RNG ile
    yuvarlanır; test sınırları deterministik FakeRng ile doğrulanır.
  - Canlı 30101 süreci 14:01'deki kodla (PID 16332) çalışıyor; FireCrystalLeak,
    Firecrystal Week ve Polar Expedition modülleri diskte ve repoda, yeniden
    başlatmada yüklenir (cihaz oturumu kesilmedi).

### 29) Tundra Trade Route / Truck Escort (activity 2426001, tip 2426) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2426001]`: type 2426, ad `truck_escort_ui_1`,
  slogan `truck_escort_ui_2`, `duration=[86400, 86400, 100800, 72000]` = 4 aşama
  (1 önizleme 24s, 2 ticaret 24s, 3 ticaret 28s, 4 bitiş 20s = 4 gün);
  `open_condiftion=[1,6]` (Fırın 6'da etkinlik açılır), `calendar_show_reward=[101]`.
  `activity_prefab[2426002]`: 7 aşama (`[5×86400, 100800, 72000]`, 7 gün),
  `truck_escort_config.alliance_duel_id=2425001` (çok sunuculu / Alliance Duel
  varyantı; tek krallık doğal sunucuda zamanlanmaz, config tabloları JSON'da).
  `truck_escort_config`: `initial_drive_number=4` (aşama başına 4 sefer),
  `meanwhile_drive_umber=2` (2 eşzamanlı sürücü slot), `plunder_number=4`
  (aşama başına 4 yağma), `plunder_list_number=8`, `plunder_list_cd=3` (sn),
  `be_plundered_interval=600` (sn), `out_end_time=14400` (son ticaret
  aşamasının bitiminden 4 saat önce sefer durur), `invite_assist_number=1`,
  `assist_reward_limit=3`, `assist_number=10`, `cost_item=[600061,1]`
  (yenileme bileti), `special_reward=734`, `unlock=[1,12]` (Fırın 12: sefer/
  yağma/destek için gerekli). `truck_escort_quality`: 2=N
  `truck_escort_name_2` (form 2001), 3=R `truck_escort_name_3` (2002),
  4=SR `truck_escort_name_4` (2003), 5=SSR `truck_escort_name_5` (2004),
  6=UR `truck_expert_05` (2005); `suffer_plunder_number` 2 (UR 1).
  `truck_escort_random`: 6 satır (kalite ağırlıkları; satır 1 = 5000/3500/
  1000/500, satır 6 = SSR 10000 → ilk 5 yenilemeden sonra 6. yenileme SSR
  garantili). `truck_escort_diamond_cost`: 100/200/300/400/500 elmas (101).
  `truck_escort_basis_reward` (metatable tablosu, 8 satır + baz): 2426001/
  2426002 × q2..q5 → kaynak 102/103/104/105 (q2 250k/250k/50k/12.5k →
  q5 1M/1M/200k/50k) + özel kaynak 734 (100k/200k/300k/400k).
  `truck_escort_random_reward` (52 satır + baz): aktivite/grup/kalite/gün
  koşulu `[24,lo,hi]` → `grid_number` (5..8), `drop_confirm=[drop_id,2]`,
  `drop_random=[drop_id,weight...]`; 2426001 grup 1 (gün 0-14/15-21/22-24/
  25+), 2426002 grup 1 (aynı) ve grup 2 (0-14/15-21/22-24/25-29/30+);
  `drop_conf` 800975..801000 (26 tablo, ağırlık toplamı 10000; örn. 800979
  ilk ödül 100004×1, 801000 ilk ödül 100004×1). `truck_escort_assist_reward`
  5 satır (500220×1, 100004×1, 200103×1, 100102×5, 200102×5).
  `truck_escort_group`: 2426001 grup 1 tüm günler `reward_c=[500220,500240,
  600023,600024]`; 2426002 grup 1..6 gün 0-69/70-147/148-224/225-322/323-448/
  449+ `reward_c=[500220,500240,600044,600043]`. `truck_escort_route`: 820
  rota (`time` sn; 4 satırda ConfigMeta varsayılanı 12439; başlangıç noktası
  `world_map_fixed_obj` x/y). Client hata kodları 12681..12709
  (`not_enough_count`, `not_in_stage`, `no_find_activity_config`,
  `no_exist_truck`, `truck_not_finish`, `plunder_index`, `battle_timeout`,
  `can_not_fight_self`, `be_plundered_too_many_times`, `list_is_empty`,
  `assist_is_self`, `not_same_alliance`, `is_over_max_assisted_count`,
  `pack_battle_info`, `no_truck_info`, `no_truck_record_info`,
  `requested_too_frequently`, `truck_no_assist`, `truck_assist_info_err`,
  `not_the_same_group`, `not_the_same_activity`, `be_plundered_too_soon`,
  `report_not_exist`, `can_not_send_truck`, `visit_truck_info_fail`,
  `already_send_truck`, `no_route_info`, `fight_too_soon`).
- **Protokol:** `TruckEscortCtrl` + `ExploreSubView`/`BoxSubView`/`DepartureView`:
  8 notify: `notify_truck_escort_info {base, plunder_count, count_refresh_stage,
  truck_infos(slot_id), group_id, send_truck_info{stage_index,count}, enemy,
  assist_info{stage_idx,assisted_count}, last_refresh_list, group_kids,
  exist_assist, is_finish_refresh_quality_guide, assisting_issued,
  last_plunder_time, last_refresh_enemy_list, redpoint_info,
  expert_total_take_truck_reward_count, expert_refresh_quality_count}`,
  `notify_refresh_truck_escort_info {activity_id, truck_infos(slot_id),
  expert_...}`, `notify_truck_escort_send_truck_info {activity_id,
  send_truck_info, truck_id, march_info, formation, assist_info, assist_uid}`,
  `notify_truck_escort_truck_predator_info {activity_id, id,
  basis/random/plundered_basis/plundered_random items, predator_info,
  be_plundered, take_back_reward_items_array, expert_items_array}`,
  `notify_truck_assisting_unit_list {is_full, list(uid), del, update, add}`,
  `notify_finish_refresh_quality_guide {activity_id,
  is_finish_refresh_quality_guide}`; 2426002 için `notify_truck_escort_update`,
  `notify_truck_escort_new_enemy`, `notify_truck_escort_enemy_redpoint` (tek
  krallık 2426001'de kullanılmaz). 22 c2s ucu: `req_truck_escort_fliter_kingdom_self`,
  `refresh_truck_reward {id,truck_id,use_diamond}` → `{code,truck_info}`,
  `take_truck_reward {id,truck_id}` → `{code, basis_reward_items,
  random_reward_items, truck_info, formation_info, extra_reward_items,
  take_back_reward_items, expert_...}` (SlotIndex istemci extra alanı),
  `get_truck_record {id}` → `record_infos`, `new_plunder_list`/
  `refresh_plunder_list {id}` → `{code, trucks *truck_cover,
  last_refresh_list}`, `plunder_fight {id, map_heros, target_uid,
  target_march_id, target_kid}` → `{code, win, items, plunder_count,
  count_refresh_stage, last_plunder_time, target_report_id,
  take_back_reward_items, expression}`, `plunder_records {id}` → `records`,
  `plunder_battle_report {id, record_id, uid, kid}` → `{code, report binary}`,
  `issue/modify/withdraw_assisting_unit {id, hero_id}`, `get_assist_info {id}`
  → `list`, `get_assist_unit {id}` → `unit`, `get_truck_assist_formation
  {id, truck_id}` → `{formation, nick}`, `get_other_truck_info {id, uid,
  truck_id, kid}` → `truck_info`, `new/refresh_enemy_list {id}`,
  `watch_truck_escort_assisting_unit_list {id}` (push tam liste),
  `rsp_truck_escort_assisting_unit_list {id}` (ack), `req_cheat_truck_escort_*`
  (doğalda 3503). Sefer gerçek `req_world_march` (type=23 `truck_escort`,
  `extra.event_id=activity_id`, `extra.param1=truck_id`, `extra.param2=destek
  uid) ile yapılır; `world_march.truck_escort` alt yapısı (route_id, quality,
  start_time, end_time, start_point, be_plundered, activity_id, truck_id)
  gerçek march'a eklenir. `req_world_march_detail` truck march'ları için
  `detail.truck` (world_march_detail.truck_escort) döndürür.
- **Üretilen / modül:** `tools/gen_truck_escort_config.py` →
  `tools/truck_escort_config.json` (activity 2426001/2426002, system/config,
  5 kalite, 6 kalite-ağırlık satırı, 5 elmas maliyeti, 8 basis satırı,
  52 random_reward satırı (koşullara göre 4/5 aralık), 26 drop_conf tablosu,
  5 assist ödülü, gruplar, 6 defeat satırı, 820 rota, 28 hata kodu,
  estimated schedule). `tools/truck_escort.py`: state `data["truck_escort"] =
  {activity_id, serial_no, cycle_start, stage, group_id, send/plunder/assist
  sayaç+stage, last_plunder_time, last_refresh_list, trucks{slot:
  truck_escort_truck_info}, next_truck_id, my_unit, helper_locks, assist_jobs,
  assist_records, assist_rewards_stage/count, arrival_records,
  plunder_records, battles, npc_pool/list, filter, week_guide_done, settled}`.
  - **Çizelge (estimated):** client config'te takvim çapası yok; 7 günlük
    haftalık döngü UTC sunucu günü 3 çapası (open_mid + 2 gün), 4 ardışık aktif
    gün (aşama 1 önizleme, 2 ticaret, 3 ticaret 28s, 4 bitiş 20s) + 3 gün
    boşluk; `stage_ts` = [start, +24s, +48s, +76s, +96s]. Fırın >= 6'da
    etkinlik açık (`activity_open`), init `notify_truck_escort_info` bu koşul
    ve aktif döngüde read-only gider; Fırın 1 taze hesap 56 push kalır (gün 1
    zaten boşluk). Fırın 12 (`unlocked`) sefer/yağma/destek için gerekir;
    değilse 3503. Testlerin çoğu (gün 1, 64, 155, 156, 226, 702) boşluk
    günlerine düşer; mevcut init push sayıları değişmedi.
  - **Sefer:** Aşama 2 başlarken slot 1..2'ye `next_truck_id` 1001/1002...
    ile araç üretilir (kalite `quality_random` satır 1, gerçek basis
    (102..105+734) ve random_reward + drop_conf öğeleri). `refresh_truck_reward`:
    ilk yenileme ücretsiz; expert 7008 etkisi 39 (free refresh) doldukça
    ücretsiz; sonra `cost_item` 600061×1 veya `use_diamond` ile 100/200/300/
    400/500 elmas (101) düşer; kalite satırı = min(6, önceki yenileme
    sayısı+1) → 6. yenileme SSR garantili; kalite 5+ ilk kez `week_guide_done`
    set eder + `notify_finish_refresh_quality_guide` push. `req_world_march`
    type 23 `dispatch`: aşama 2/3, `now < stage_departure_end` (aşama 3'te
    bitiş - `out_end_time`), Fırın 12, `send_count < 4 + expert 43`,
    eşzamanlı sürücü < 2, kahraman sahipliği/meşgul değil, destek guard'ları
    (12691 self, 12692 same alliance, 12693 invite limit 1, 12699 kilitli
    helper); rota 1..820 rastgele, süre `route.time` (expert 38 indirimi
    baz puan), gerçek `world.marches` + `notify_world_march_add`/
    `notify_player_march_add`, truck `march_info`/`formation`/`power`,
    `notify_truck_escort_send_truck_info`, audit `truck_escort_dispatch`.
    Tick'te varış: `is_finish=True`, march silinir + world/player march del,
    `notify_refresh_truck_escort_info`, helper kilidi bırakılır, audit
    `truck_escort_arrive`. `take_truck_reward`: yalnız bitmiş araç (12685),
    kalan basis+random `experts._grant_pairs` ile verilir (ledger
    `truck_escort_take_reward`, random item'lar backpack), arrival_records'a
    kayıt (predator/plundered/formation dahil), slot'a yeni araç üretilir
    (aşama 2..N-1'de); audit + resource/backpack add push. Aşama 4 (bitiş)
    başlarken ve döngü kapanırken kalan araçlar otomatik claim edilir
    (`truck_escort_auto_claim` / `truck_escort_cycle_settle` audit; UI bitiş
    aşamasında claim butonu göstermez; mail modellenmedi).
  - **Yağma:** `refresh/new_plunder_list`: 3 sn cooldown (yeni → 12697,
    refresh → önbellek liste); 8 NPC araç üretilir (estimated simülasyon:
    kalite satır 1, gerçek rota/süre/başlangıç, gerçek basis+random ödüller,
    güç = oyuncunun en iyi 3 kahraman + otomatik asker gücü × kalite
    çarpanı {N:.45,R:.65,SR:.85,SSR:1.1} × 0.9-1.1; ilk kayıt alliance
    varsa allied oyuncu uid 200310011, aid oyuncu ittifakı). NPC araçlar
    `notify_world_march_add` ile gerçek type 23 march olarak istemciye
    eklenir; `req_world_march_detail` NPC detayını `npc_pool`'dan döner.
    `plunder_fight`: hedef NPC pool'da değilse 12686, self 12688, süresi
    geçmiş 12686, plunder_count 4/4 → 12681, aynı saniye tekrar → 12709,
    be_plundered max (2; UR 1) → 12689, 600 sn cooldown → 12702; saldırgan
    gücü kahraman config gücü + otomatik asker free_weight (estimated);
    kazanırsa her kalan basis/random yığınından %50 tavan (ceil) çalınır
    (`_share_half`, estimated oran), anında `experts._grant_pairs`
    (`truck_escort_plunder`, ledger) ile verilir, hedefin kalan ödülleri
    azalır, `plundered_*`/`predator_infos`/`be_plundered`/`last_plundered_time`
    güncellenir, `plunder_records` + `battles` kaydı, audit
    `truck_escort_plunder_win`; kaybederse sayaç/ödül değişmez, hedefe
    `last_plundered_time` yazılır (600 sn tekrar koruması), audit
    `truck_escort_plunder_lose`. `plunder_battle_report`: `battles` kaydından
    gerçek `battle_report` binary'si (overview.result 1/2, atk/def
    playerinfo + hero/soldier, battletype 7 estimated) encode edilir; kayıt/
    uid uyuşmazlığı 12703. `plunder_records` yalnız kazanılan yağmaları
    döner.
  - **Destek (assist):** Tek oyunculu ittifakta gerçek başka üye yoktur;
    ittifak varsa destek listesi 3 deterministik sanal ittifak üyesi
    (uid 200310011..013, isim Bjorn/Astrid/Rurik, 3 kahraman + 300 asker,
    güç Fırın seviyesine göre; estimated) + oyuncunun kendi birimini gösterir.
    `issue_assisting_unit` (ittifak yoksa 12692; zaten varsa 12699; kahraman
    sahipliği 3503; audit), `modify_assisting_unit` (yoksa 12698; kilitliyse
    12699), `withdraw_assisting_unit` (yoksa 12698; kilitliyse 12699), kilit
    `lock_uid` + `finish_ts` ile `get_assist_unit`/list proto'sunda görünür.
    Seferde `extra.param2` ile destek seçilirse araç formasyonu helper
    kahramanlarına geçer, `assist_count` (+1, aşama başına 1), helper
    `helper_locks` ile kilitlenir, `send_truck_info.assist_info` ve
    `assist_uid` gider; `get_truck_assist_formation` helper formasyonu+ismi
    döner (yoksa 12698, araç yoksa 12684). Oyuncunun birimi müsaitse yeni NPC
    listesindeki allied NPC aracı birimi kiralar (`assist_jobs`, unit kilitli),
    tick'te süre bitince `truck_escort_assist_reward` audit'i ile sıradaki
    `truck_escort_assist_reward` ödülü (500220×1 vb.) verilir, `assist_records`
    kaydı (uid, time, quality, reward_items, truck_id, kid, is_lose=false),
    birim kilidi açılır, `count` artar; aşama başına en fazla 3 ödül
    (`assist_reward_limit`).
  - **Kendi aracının yağmalanması (estimated):** tick'te sürüşteki araç için
    1/3 ve 2/3 seyahat anlarında deterministik NPC predator kontrolü (kalite
    sha256 ile N/R/SR/SSR dağılımı; güç = oyuncunun referans gücü × kalite
    çarpanı × 0.9-1.1); kazanırsa kalan ödüllerin %50 tavanı `plundered_*`
    olarak işaretlenir (oyuncuya geri verilmez), `be_plundered` +1,
    `predator_infos` (en fazla 6 başarı/6 başarısız), `notify_truck_escort_
    truck_predator_info` push + `truck_escort_be_plundered` audit; kaybederse
    yalnız başarısız predator kaydı + push. 600 sn `be_plundered_interval`
    uygulanır. Claim'de yalnız kalan ödüller verilir.
  - **Legacy delegasyon:** non-natural state'te tüm 22 uç önceden yakalanan
    handler'lara (features_more generic; watch/rsp eskiden yoktu → boş yanıt)
    delege edilir; legacy init push/state/audit yoktur. `req_world_march`
    type 23 yalnız natural'da hook'lanır.
- **Entegrasyon:** `mock_server.py` import + init `truck_pushes` + tick
  `truck_escort.tick`; `features_live.py` `world_march_create` natural type 23
  → `truck_escort.dispatch`; `smoke_handlers.py` allowlist 12681..12709
  (+watch/rsp handler sayısı 2084); `test_legacy_cleanup.py` etkilenmedi.
- **`tools/test_natural_truck_escort.py` → PASS 122:** config (activity/
  system/kalite/random/diamond/basis/random_reward/drops/assist/gruplar/820
  rota/hata kodları); kalite roll satır sınırları; `_gen_random_items` q5/q2
  deterministik FakeRng(0) (100003×12+100004×2; 100002×35); `_share_half`;
  çizelge aşama sınırları/boşluk/serial 2/departure deadline; grup ve Fırın
  6/12 kapıları; expert 7008 etkileri (38/39/43); read-only init; FakeState
  tick stage 1→2→3→4 (otomatik claim, audit, world del, 2 kayıt)→gap→serial 2;
  HTTP doğal: gün1 56 push/12682/12683/read-only, Fırın 6 gün 4 57 push +
  3503 kilit, Fırın 15 gün 4 stage 2: refresh #1 ücretsiz → #2 item 600061 →
  #3 100 elmas → #4 200 elmas → #5 item → #6 300 elmas satır 6 SSR guarantee
  + guide push, 51/12684; dispatch guard'ları 12683/12701/12684/3503/12706/
  12704; gerçek world march type 23 + 8 alanlı truck_escort + push'lar +
  audit; world_march_detail kendi aracı (power 45400) ve NPC; plunder list 8
  NPC cover + 8 world_march_add + cooldown 12697/önbellek; get_other_truck_info
  12705; plunder_fight kazanma (50% ceil basis/random, hedef azalma,
  be_plundered 1, predator, grant/ledger, audit), hemen tekrar 12702, kayıp
  (sayaç/ödül yok, last_plundered_time), 600 sn sonra 2. kazanma → 3. 12689,
  4/4 → 12681, battle_report binary encode/decode (result 1/2, atk/def uid),
  12703, plunder_records 2 kayıt; destek: ittifaksız 12692, issue/modify/
  withdraw (12698/12699), watch 4 birim (3 helper + kendi), rsp {}, seferde
  helper (Astrid formasyonu/power 97800, assist_count 1, kilit, 12691/12692/
  12693), get_truck_assist_formation 12698/12684, NPC hire job → tick →
  kayıt+ödül 500220×1+backpack+birim kilidi açma+count 1, cap 3; varış tick
  (is_finish, world/player del, refresh push) + take_reward (tüm delta'lar
  birebir, yeni araç 1003, kayıt) + ikinci destekli araç kaydı (formasyon
  97800, kilit bırakma); dispatch limit 4/4 → 12704; enemy list boş; filter;
  kendi aracında 2 predator checkpoint (zayıf araçta çalma, güçlü araçta
  başarısız) + claim kalan ödüller + kayıtta 2 predator; restart kalıcılığı
  (3 arrival/2 plunder kaydı, 2 araç, 57 push, refresh ücretsiz); stage 3
  sunucu dispatch; legacy delegasyon + 22 handler sahipliği.
- **Regresyon:** `test_natural_polar_expedition` 70, `test_natural_firecrystal_week`
  48, `test_natural_firecrystal_leak` 45, `test_natural_refine_science` 51,
  `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60,
  `test_natural_unlock_module` 51, `test_natural_midgame` 23, `test_natural_early_game`
  94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52,
  `test_economy_db` 60, `test_research` 34, `test_radar` 25, `test_natural_arena_slg`
  60, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity`
  34, `test_event_calendar` 14, `test_legacy_cleanup` 8, `smoke_handlers`
  2084/2084 (legacy + natural) PASS; legacy testleri PASS. `test_live_stage6`
  düzeltildi: hero `star` alanı `HeroData.star_lv` 0..30 (5 tam yıldız = 30),
  admin full_village 30 üretiyor; base_info gücü artık state'ten
  `live_state.compute_power` ile geliyor; test bu gerçek değerlerle
  güncellendi (`STAGE6 OK`).
- **Limitler / dürüst notlar:** Çizelge `estimated` (client'ta takvim yok;
  haftalık 7 gün, gün 3 çapası, 4 aktif gün). Random ödül slot dağılımı
  `estimated` (`drop_confirm[1]`=2 garanti çekiliş + `grid_number-2` ağırlıklı
  drop çekilişi; her çekiliş `drop_conf.rates` ağırlıklı item). NPC plunder
  havuzu, NPC gücü, destek helper'ları ve kendi aracına predator saldırıları
  tek oyunculu sunucu için deterministik simülasyondur (`estimated`);
  `plunder_fight` kazancı 50% ceil, güç formülü kahraman config gücü +
  asker free_weight. Expert 7008'in 38 (süre azaltma), 39 (ücretsiz
  yenileme), 43 (+1 sefer) etkileri bağlı; 40/41/42/44 (UR zorlama, yağma
  uzatma/geri alma, ekstra ödül) ve `expert_quality_drop_id`/expert_* dizileri
  bağlı değil (UR araç doğal akışta üretilmez, 12689 UR için 1 plunder).
  `2426002` çok sunuculu varyant config tabloları JSON'da var; tek krallık
  doğal sunucuda zamanlanmaz (grup 2 random tablosu, group_kids/enemy
  listeleri kullanılmaz). Bitiş aşaması/döngü sonu otomatik claim posta
  yerine doğrudan backpack/kaynak verir; NPC march'ları yeniden girişte
  istemci haritasında yoktur (plunder listesi yenilenince yeniden eklenir).
  Canlı 30101 süreci 14:01'deki kodla (PID 16332) çalışıyor; Truck Escort
  modülü diskte ve repoda, yeniden başlatmada yüklenir.

### 30) Alliance Mobilization (activity 2300001, tip 2300) — 31.12.2026
- **Config (`tools/gen_mobilization_config.py` → `tools/mobilization_config.json`, 662 KB):** client v1.35.46 Lua config'lerinden üretildi: `activity_prefab[2300001]` (`league_name_1`, `duration [518400, 86400]` = 6 gün aktif + 1 gün settlement, `ending_reminder_item 630300`), `systemconfig.mobilization_conf` (`player_level 10`, `alliance_count 15`, `refresh_time 1800`, `receive_count 9`, `buy_cost [0,50,50,50,200,200,200,1000,1000,1000]`, `optional_itemid 510028`, `personal_position {count 2, refresh_time [120,300], cd_pay_cost [101,500]}`, `activity_end_time 60`, `special_count 10`, `unlimited_goal 200`, `unlimited_reward [801211]`, `mobilization_milestone`), `mobilization_grade` 5 lig (`public_task_position` 14/14/14/17/20, promote/downgrade rank/score), `mobilization_score_lv` 27 eşik (0..120000), `mobilization_task_config` 9 satır (kategori 1 public, 2 personal_normal, 3 personal_high; `weak_range` server açılış haftası + `weak_1..weak_6` gün), `mobilization_task_detail` **2310** satır (görev tipleri 122/133/135/139/150/151/156/157/158/166/167/275/282; skorlar 100%/120%/200% çarpanıyla config'te hazır), `mobilization_milestone` **456** satır (4 grup × 5 lig × 18..27 seviye; alliance/personal reward + bitmask 1/2), `mobilization_personal_rank` 30, `mobilization_alliance_rank` 28, `mobilization_gift_config` 18 (gerçek para `payment_id` 100199, `week_day [1,2]/[3,4]/[5,6]`), `firecrystal_points_config` (100081=10, 100082=150, 100083=5), `drop_conf[801211]` (`[110,5000,10000,510024,1,10000]`), item hızlandırma kategorileri (`use_type` 3/4/5/6/7/43 → dakika `resources_num`; görev 133: 1=inşaat(use_type3), 2=araştırma(use_type5), 3=eğitim(use_type4), 5=tedavi(use_type7), boş=herhangi), `item_type` 3 (hero shard) / 6 (expert sigil), `lords_equipment_config.score` (906) + `lords_gem_config.score` (228), `troops_config` güçleri, `pet_awake` awakening puanları.
- **Modül (`tools/mobilization.py`):** 16 req ucu + 4 cheat ucu (doğalda 3503, legacy'de features_more delegasyonu) ve `notify_mobilization_init/activity_update/position_update/personal_position_update/score_update/quest_update/del_receive_info/alliance_init` push'ları. **Çizelge (estimated):** haftalık Pazartesi 00:00 UTC → Cumartesi 23:59 aktif (stage 3), Pazar 00:00–Pazartesi settlement (stage 4); `stage_ts [mon, mon, mon+6d, mon+7d]` (prediction sıkıştırıldı; resmi kadans 4 haftada 1, özel sunucu haftalık çalışır). **Tek oyunculu ittifak (estimated):** gerçek ittifak `aid>0` ise 15 üye şartı aranmadan katılım (`is_join=true`); `alliance.score` gerçek üye skorlarının toplamı (tek oyuncu = kendi skoru); 20'lik lig fıravunu 19 deterministik NPC ittifakla tamamlanır (skor 800..6499; sıra/promotion/demotion/ödül bu fıravuna göre).
- **Mekanikler:** açık pano görevleri `grade.public_task_position` kadar slot (grup 1, `public_weight` ağırlıklı, `public_condition <= lig`, `get_condition <= fırın`), kabulde slot boşalır + `receive_list` kaydı; sahiplenilen görev bitince slot anında yeni görevle dolar; R4/R5 yenilemesi 1800s kilit + tick'te yeni görev. Kişisel 2 slot: ilk üretimde bir 200% (`finish_high=false` iken `IsPersonalHigh` → grup 3) + bir 120%, günlük ilk 200% tamamlanınca `finish_high=true`; `get_personal_quest`/`give_up_quest` 120s (o slot bugün tamamlandıysa 300s) yenileme kilidi, tick'te yeni görev; `pick_personal_quest` 510028 rozeti tüketir (`is_pick`, günlük slot başına en fazla 2 tamamlama), `refresh_personal_quest_immediately` 500 elmas (kalan >60s); günlük reset UTC gece yarısı (`day_data.count/finish_map/finish_high`, boş slotlar yenilenir). Kabul hakkı `receive_count 9 + buy_count` (günlük 10 satın alma; ilk ücretsiz, sonra 50/50/50/200/200/200/1000/1000/1000 elmas; `day_data.count` günlük, `buy_count` toplam). Tek aktif görev; iptal hakkı yakmaz. Ödül: görev skoru kadar `player.score` + `alliance.score` + **630300 Alliance Mobilization Coin** (mağaza 3401 para birimi; `experts._grant_pairs` ile ledger/backpack), audit `mobilization_quest_reward`.
- **Görev ilerleme kancaları (`GameState.add_item` negatif + `GameState.spend(101)` + `features_live` + `pets` + `features_gameplay`):** 122 item kullanımı (`[200,101]` elmas, `[200,100081/500240/570300/600047]`, `[250,3]` item_type 3 hero shard, `[250,6]` item_type 6 expert sigil), 275 Fire Crystal Points (100081=10/100082=150/100083=5), 282 Chief Gear/Charm material puanı (`[203,item,unit,points]`, artık puan `mat_acc`'ta taşınır), 133 hızlandırma dakikaları (item `resources_num`), 166 dünya toplama (`features_live` gather tamamlanması), 139 her canavar (mtype 3/25/101) / 156 Polar Terror (yalnız mtype 3), 158 kışla eğitim gücü (`troops_config.power × adet`, `_finish_barrack_training`), 150 Chief Gear skoru (`lords_equipment_config.score` farkı, `req_uplv_lords_equipment`), 151 Chief Charm skoru (`lords_gem_config.score` farkı), 167 pet awakening puanı (`pet_awakening.awakening_point` farkı, `pets.pet_break`); 135/157 nakit/paket puanı ödeme entegrasyonu olmadığı için ilerlemez (dürüst not).
- **Ödüller/settlement:** milestone tekli (`get_milestone_reward`, bitmask 1=a alliance / 2=personal) ve toplu (`batch_get_milestone`); puan yetersizse 8412, zaten alınmışsa 8413. Expert 7006 skill 70061 (`sp_buff2`): skor sandıkları 1500→100081×20+600025×20 (lv1), 3000→500240×10+500231×10 (lv6), 5000→100081×30+600024×20 (lv10); `get_score_reward` 8424/8425/8416 ve `score_reward_lst`. Sınırsız sandık: son milestone `personal_score + 200×(count+1)` eşiği, `unlimited_reward_count` artar, drop 801211 ([110×5000] veya [510024×1]) grant. Pazar settlement'ta (`ts[3]`): lig fıravun sırası, personal rank ödülü (`personal_rank`, skor seviyesi + kişisel skor eşiği), alliance rank ödülü (`alliance_rank`, sıra aralığı + skor seviyesi), promotion/demotion (`promote_rank/score`, `downgrade_rank/score`), `grade_old` gösterimi, ödüller `experts._grant_pairs` ile doğrudan grant (`mobilization_settlement` audit, 101 ledger); idempotent (tek settlement), çevrimdışı Pazar atlanırsa Pazartesi ilk istekte eski döngü settle edilir. Yeni hafta: skor/sayaç/görevler sıfır, lig korunur, init+activity_update push. Mağaza 3401 doğalda yalnız aktivite/settlement açık (`features_live`), oyuncu görev ödülü coin'i ile gerçek katalogdan alışveriş yapar. Legacy non-natural istekler features_more handler'larına delege edilir; doğal cheat uçları 3503.
- **Test:** `tools/test_natural_mobilization.py` **102** check PASS (config 2310/456/30/28/18, skor çarpanı/chest parse/equip-gem score/speedup tablosu; çizelge; read-only init; login state; open_info; rank listeleri; açık görev kabul/red/claim/board replenish/receive_list; 200% voucher seçimi/finish_high/finish_map/300s tick; 120s give-up/500 elma immediate/1800s board refresh; buy_count maliyet 0+50+50+200.../günlük reset/10 limit/8408; milestone tekli+toplu+8412/8413; expert skor sandıkları lv1/6/10 + 8424/8425/8416; sınırsız sandık; mağaza 3401 coin alışverişi; tüm 122/133/275/282/139/156/158/166/150/151/167 kancaları + gerçek world march gather, kışla eğitim, pet_break, chief gear entegrasyonu; Pazar settlement promotion 1→2 + ödüller + idempotent + settlement'ta eski lig milestone; Pazartesi devri; restart SQLite/JSON; legacy delegasyon).
- **Regresyon:** `test_client` eski/bağımsız gruplarındaki lupa/refsproto ortam hataları hariç bu turda çalıştırılan tüm ilgili testler PASS: `test_natural_truck_escort` 122, `test_natural_polar_expedition` 70, `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak` 45, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60, `test_natural_unlock_module` 51, `test_natural_travel_gate` 36, `test_natural_arena_slg` 60, `test_natural_arena_unlock` 30, `test_natural_arsenal_gate` 17, `test_natural_capital_war_gate` 31, `test_natural_alliance_duel_gate` 27, `test_natural_alliance_showdown_gate` 16, `test_natural_midgame` 23, `test_natural_early_game` 94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_economy_db` 60, `test_research` 34, `test_radar` 25, `test_family_shops` 8, `test_pets` 97, `test_hospital_vip` 61, `test_expert` 102, `test_heroes` 30, `test_hero_train` 41, `test_hero_skills` 36, `test_hero_gear_advanced` 78, `test_arena` 60, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity` 34, `test_event_calendar` 14, `test_natural_gear_source` 8, `test_live_stage2..6` OK, `test_legacy_cleanup` 8, `audit_natural_freebies` (mobilization mutasyonu yok), `smoke_handlers` 2084/2084 legacy + natural. Init push yalnız Fırın>=10 + kendi üyesi olan gerçek ittifakta eklenir; mevcut 56/57 push sayıları bozulmaz.
- **Limitler / dürüst notlar:** Çizelge haftalık (resmi 4 hafta), tek oyunculu ittifak üye sayısı kapısı 15 yerine gerçek ittifak aid'i, NPC lig fıravunu/skor profili, görev havuzu ağırlık/optional seçiminden bazıları `estimated`. 135/157 nakit puan görevleri ödeme yok → ilerlemez. Gerçek para hediye paketleri (`mobilization_gift_config`, payment_id 100199) oyun protokolü olmadığından satın alınamaz; `gift_group_id=1` varsayılan. Chief Gear/Charm upgrade handler'ları doğal cleanup tarafından kapılı olduğundan 150/151 kancaları gerçek skor farkı hesaplanarak bağlandı; gem upgrade state'i (lords_gems) tam chief charm akışı ileride genişletilecek. Görev ödülü item 630300'dür (resource ledger değil, backpack + audit/DB snapshot). Canlı 30101 süreci hâlâ 14:01 kodundadır (PID 16332); bu modül diskte/repoda olup bir sonraki yeniden başlatmada yüklenir.

### 31) Brawl War / Wild Brawl (activity 2438001, tip 2438) — 31.12.2026
- **Config (`tools/gen_brawl_war_config.py` → `tools/brawl_war_config.json`, 20.1 KB):** client v1.35.46 Lua config'lerinden üretildi: `activity_prefab[2438001]` (type 2438, duration `[172800, 86400]` = 2 gün Fight + 1 gün Show), `brawl_war_config[1]` (level 25 Fırın, battle_num 10, people_num 10, battle_time 600, prepare_time 30, ready_time 30, building_control 10, move_times 1 / move_recovery_time 30, burn_time 1800 / burn_speed 533 / burn_time_max 172800, fix_time 600 / fix_value 240, outfire_cost 100, resource_refresh_time 60 / interval 60 / num 10, airdrop_refresh_time 120 / interval 120, match_open_time `[2,4,9,11,14,16,19,21]`, unready_limit `[2,60,30,300]`, march_counter_limit `[25,1]`, hospital_speed 10000, mail id'leri), `brawl_war_fixed_obj` 4 bina (601 merkez (37,37) 7000/35; 602 (43,18) / 603 (18,43) / 604 (53,53) 2000/10 — BuildMeta varsayılanları uygulandı), `brawl_war_obj` (6x6 / 4x4), `brawl_war_resource` (res_count 150, speed 5), `brawl_war_resource_refresh` 3 bölge (BuildMeta `is_x_axis_center` dahil), `brawl_war_point_resource` (tip 4: 1 puan/birim collect; tip 5: 200 puan/kullanım airdrop), `brawl_war_airdrop_item` 4 eşya (1 FireworkBullet free 1 / 120s, etki 30000; 2 FrozenBullet cool 20, etki 10s; 3 FirstAidKit free 1, etki `[30, 500000]`; 4 SmokeBomb, etki 20s), `brawl_war_hero_generation` (gün 1→gen1, 50→2, 113→3, 197→4, … 1541→20), `brawl_war_task` 14 satır (10 görünür: 1500000..5 katılım 1..6 maç, 1500021..3 airdrop eşyası 5/10/15 kullanımı, 1500031 25.000 sezon puanı; 1500006..9 `close=1` gizli legacy 7..10), `brawl_war_achievement` 28 satır 3 zincir (1502001..11 `[253,3]` 10k..10M; 1502100..7 tip 242 20..800; 1502200..8 `[253,1]` 100k..10M), `game_config_default_soldiers` tedavi süreleri (T11/T12 gerçek `treatment_time`; diğerleri `ceil(training_time/2)` estimated), 30 hızlandırma eşyası (`200101`=60s vb.), mağaza 2401 (para birimi 620288 Brawl Coin, 8 ürün) ve 72 brawl hata adı (69 kod 40631..40699 + 8667/8669/12326) + 3403.
- **Modül (`tools/brawl_war.py`):** 28 req ucu + 10 cheat ucu (doğalda 3503, legacy'de `features_more` delegasyonu); doğal olmayan state'lerde tüm handler'lar generic davranışa delege edilir. State `data["brawl_war"]`: cycle_start/serial_no/stage, fight_num, match (oda), battle (savaş alanı), season `{matches, items_used, points}`, career `{points, items_used, best_match, best_kill, best_occupy, best_collect, best_airdrop}`, task_claimed, ach_claimed, records (en yeni 50), record_totals, last_result, last_likes, next_room_serial/next_match_serial/next_march_id, bekleyen push'lar; her mutasyon `st.save()` + audit, harcamalar `resource_ledger` (`brawl_war_wall_outfire`, `brawl_war_march_speedup`, `brawl_war_hospital_heal_immediate`).
- **Çizelge / uygunluk (ESTIMATED):** haftalık Pazartesi 00:00 UTC döngüsü — Fight 48s (Pzt 00:00 → Çar 00:00; 2 Fight günü), Show 24s (Çar 00:00 → Per 00:00), sonra gelecek Pazartesi'ye kadar kapalı; `stage_start_list=[fight, show, finish]`; her Fight günü 4 eşleşme penceresi (02-04, 09-11, 14-16, 19-21 UTC sunucu saati). Doğal kapı: Fırın ≥ 25 + Hero Gen ≥ 3 (`hero_generation`, sunucu günü 113) + `natural_start`; `init_pushes` yalnız Fight/Show aşamasında `notify_brawl_war_init` + `notify_brawl_war_player_init` gönderir (Fırın 1 / gün 1 hesaplarında push sayısı 56 korunur; state oluşturmaz).
- **Eşleşme / oda:** `match_request{mode}` (1 aynı nesil / 2 çapraz nesil) → 10 kişilik oda (oyuncu + 9 deterministik NPC; ticket uid/ready_at hash'ten); `match_ready` → kendi ticket'ı; NPC'ler `ready_time` içinde kademeli hazır olur, hepsi hazır olunca veya süre dolunca oyuncu hazırsa savaş başlar (kalan NPC'ler hazır sayılır); süre dolunca oyuncu hazır değilse oda dağılır (match_state 1); `match_cancel`; pencere/aşama dışında oda otomatik iptal; `fight_num` savaşa girişte artar, 10/10'da `40691`; oda/maç durumları client enum'larıyla (MatchStage 0/1/2/3) uyumlu `notify_brawl_war_match_info` + `notify_brawl_war_room_info`.
- **Savaş alanı (80×80, 600s = 30s hazırlık + 570s savaş):** 10 şehir (deterministik halka konumları), 4 bina, 3 bölgede 60s'de ilk 10 kasa (sonra her 60s 10 kasa, canlı max 30), 120s'de ilk airdrop (sonra her 120s, merkez çevresi); NPC'ler gerçek zamanlı simüle edilir: bina saldırısı (10s işgal → kontrollü state 4; ilk kontrol bonusu 7000/2000, saniyede 35/10 puan; saldırıda savunucu 1.15× avantajlı, kaybeden geri döner), kasa toplama (150 birim, 5/s = 30s, birim başına 1 collect puanı), airdrop kapma (1405/25 tipi, aynı anda 1 airdrop march — `march_counter_limit [25,1]`), şehir baskını (%6 olasılık; duvar yanar + yaralı). Oyuncu march'ları: 1401 bina saldırı, 1402 keşif, 1403 kasa toplama (kısmi toplama + recall/off_work), 1404 kaynak keşfi, 1405/25 airdrop, 2/1 şehir saldırı/keşif; seyahat hızı ~4 karo/sn (`march_speed_extra_percent` 4 dahil, estimated), hızlandırma item (30 client eşyası) veya elmas (dakika başına 1 elmas); `march_detail` + `detail_4_player_situation`; `resource_info`; `move_city` (1 ücretsiz taşınma, 30s'de yenilenir; bina içine/başka şehre taşınamaz; `40652/40653`).
- **Airdrop eşyaları / puan:** 4 tip; kullanımda `point_resource` tip 5 → +200 airdrop puanı; FireworkBullet düşman şehrini 1800s yakma (`burn_speed 533`) / düşman binasında bomb_state, FrozenBullet düşman şehrini 10s dondurma + 20s global/hedef soğuma (`40694` + `cool_ts`), FirstAidKit kendi şehrinde yaralıların %30'unu (max 500000) iyileştirme (`40669`), SmokeBomb kendi şehrini 20s gizleme (gizliyken hedef alınamaz `40670`); 1 ve 3 için 120s'de 1 ücretsiz dolum (`free_recover`), `airdrop_item_update{is_pickup}` push'ları; airdrop march dönüşünde rastgele 1 eşya.
- **Duvar / hastane:** duvar havuzu `wall_defense_max = burn_speed × burn_time = 959400` (estimated türetim); yanma 533/s gerçek zamanlı; `wall_outfire` 100 elmas (`outfire_cost`), `wall_fix_defense` +240 (`fix_value`) ve 600s bekleme (`fix_time`, çakışmada `3403`); duvar 0 olunca `burn_down` savaşı erken bitirir. Brawl hastanesi: yaralı haritası + tek tedavi kuyruğu (`heal_data`, `soldiers`), tedavi süresi `treatment_time × adet / (hospital_speed/10000)`, `hospital_heal_soldier` (normal / anında; ilk anında ücretsiz `free_heal_cnt=1`, sonrası elmas), `hospital_speed_up` (elmas veya 30 hızlandırma eşyası, `give_change`), `hospital_cancel_heal` (yaralıları geri koyar); savaş sonunda hastane sıfırlanır (client `battlefield_result` ile temizler).
- **Görev / başarı / kayıt / ödül:** 10 görünür görev (1500000..5 katılım: >0 puanlı maç sayısı; 1500021..3 airdrop eşyası kullanımı 5/10/15; 1500031 sezon toplam puanı 25000), `close=1` 4 satır gizli ve talep edilemez; başarımlar 3 zincir, yalnız zincir başı `quests`'te ve son tamamlanan `finishs`'te (`[253,1]` sezon puanı, `[253,3]` kariyer puanı, 242 kariyer eşya kullanımı; yorum `estimated`); ödüller `experts._grant_pairs` ile gerçek backpack/ledger + audit (`brawl_war_task_reward`, `brawl_war_achievement_reward`), çift talep engelli; `player_record` 10'arlı sayfalama, 1..5 `score_detail` haritası; `mvp_like` 4 MVP tipi (toplam/işgal/toplama/airdrop; kendine `40697`, tekrar `40698`, geçersiz `40696`); savaş sonu `battlefield_result` + `player_init state 0`, `season.points/career.points` + `matches` (yalnız >0 puanlı maç) güncellenir, en iyi skorlar `is_new_record`; haftalık rollover'da görevler/sezon sıfırlanır, kariyer/başarımlar/kayıtlar korunur. Mağaza 2401 (`features_live._shop_natural_locked`) doğalda yalnız Fight/Show aşamasında açıktır; Brawl Coin görev ödüllerinden gelir.
- **Test:** `tools/test_natural_brawl_war.py` **145** check PASS (config 20 anahtar/4 bina/14 görev/28 başarım/3 zincir/69+4 hata; çizelge+pencere; uygunluk+read-only init; oda expire/ready/iptal; 600s savaş; bina işgal+ilk bonus+saniye puanı; kasa spawn/toplama/kısmi recall/tam toplama; airdrop spawn/march 1 limit/pickup/rastgele eşya; 4 eşya kullanımı + soğuma + hediye + free recover; şehir saldırısı kill/yaralı/yanma; NPC raid duvar yanması + outfire/fix/CD; hastane normal/hızlandırma/iptal/ücretsiz+elmaslı anında; ifade/misc; elmas+item march hızlandırma; settlement/sıralama/MVP/record; görev+başarım talepleri ve zincir ilerlemesi; mağaza 2401 alım + doğal kilit; mvp_like; do-nothing maç; erken çıkış; burn_down erken bitiş; 10 maç limiti; haftalık rollover; restart kalıcılığı; legacy delegasyon; 10 cheat 3503; gerçek TCP/sproto match_request+ready+room_info push; make_init_pushes). Tüm push ve response payload'ları testte gerçek sproto şemalarıyla encode edilir.
- **Regresyon:** `test_natural_mobilization` 102, `test_natural_truck_escort` 122, `test_natural_polar_expedition` 70, `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak` 45, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60, `test_natural_unlock_module` 51, `test_natural_travel_gate` 36, `test_natural_arena_slg` 60, `test_natural_arena_unlock` 30, `test_natural_arsenal_gate` 17, `test_natural_capital_war_gate` 31, `test_natural_alliance_duel_gate` 27, `test_natural_alliance_showdown_gate` 16, `test_natural_midgame` 23, `test_natural_early_game` 94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_economy_db` 60, `test_research` 34, `test_radar` 25, `test_family_shops` 8, `test_pets` 97, `test_hospital_vip` 61, `test_expert` 102, `test_heroes` 30, `test_hero_train` 41, `test_hero_skills` 36, `test_hero_gear_advanced` 78, `test_arena` 60, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity` 34, `test_event_calendar` 14, `test_natural_gear_source` 8, `test_live_stage2..6`, `test_legacy_cleanup` 8; `smoke_handlers.py` 2084/2084 (legacy + natural), `audit_natural_freebies.py` brawl filtresinde mutasyon yok.
- **Limitler / dürüst notlar:** Haftalık çizelge (resmi 4 hafta) estimated; tek oyunculu oda 9 NPC ve NPC AI/kuvvet dağılımı (oyuncu gücünün 0.35..0.94×), şehir spawn halkası, ~4 karo/sn march hızı, savunucu 1.15× avantajı, NPC baskın oranı %6, airdrop düşüş noktası (merkez çevresi) ve eşya etkilerinin sunucu yorumu (FirstAidKit %30, Firework bina bomb_state/şehir yakma) estimated; `[253,1]`/`[253,3]`/242 istatistik eşlemesi ve tedavi süresi olmayan askerlerde `ceil(training/2)` estimated; kill_score yalnız oyuncunun NPC şehrine saldırısından gelir (puan ağırlığı bina/toplama/airdrop); sohbet odası yalnız sayısal id (gerçek chat sunucusu yok); `brawl_war_hero_show` görsel tablosu config'e alınmadı; maç başına 4 MVP beğenisi tek oturumda sınırlıdır (oy verme popülaritesi başka modüle bağlanmadı).

### 32) Mia's Fortune / Divination Room (Fortune Card, activity 2703001, tip 2703) — 31.12.2026
- **Config (`tools/gen_fortune_card_config.py` → `tools/fortune_card_config.json`, 37.2 KB):** client v1.35.46 Lua config'lerinden üretildi: `activity_prefab[2703001]` (tip 2703, `fortune_card_ui_1`, duration `[172800, 0]` = 2 gün), `systemconfig.fortune_card` (cost_item **600029 Fortune Token**, times 3, times_super 9, number 2, resources_id 711, record_max_number 100, broadcast_number 50, mail 10034), `systemconfig_client.fortune_card` (record_limit 10, reward_number `[3,2,1,1,1,1]`), `fortune_card_conf` 8 satır (calendar_id 1..8 → grup 1,1,101..106; `calendar_show`), `fortune_card_ticket` (açılan kart 0..9 için çekiliş 1/2/3/4/6/8/12/15/20/25, sıfırlama 15/14/13/10/6/5/4/3/2/1; 10 → 0/0), `fortune_card_gift` (günlük ücretsiz 600029×1 + 100013×10 + 100023×10 + 100033×2 + 100043×1), `fortune_card_extra_reward` 7 grup × 4 kutu (20/100/250/750 harcama; BuildMeta varsayılanları ile), `fortune_card_choose_reward` 28 dilek ödülü (10001..10028; 4/grup; slot1 BuildMeta varsayılanları), `fortune_card_random_pool` 190 satır (182 eşya + 8 çarpan x2/x3/x4/x5; `(grup, aşama 1..6)` havuzlarında `rate_c` toplamı 10000), `fortune_card_reward` 70 satır (grup başına 10 kart konumu; 9 yan ödül aşaması 3/2/1/1/1/1 + tip 2 dilek satırı; `rate_c` toplamı 10000 = dilek konum olasılığı), `daily_integral_reward.active_reward_client` (2703001 → 600029 ×1/1/1/2/2/5/10; integral 40/80/120/160/215/270/325) ve hata 10151 (`err_fortune_card_already_get`).
- **Modül (`tools/fortune_card.py`):** 7 uç (`req_fortune_card_restart`, `req_fortune_card_open`, `req_fortune_card_extra_reward`, `req_fortune_card_set_flag`, `req_fortune_card_get_daily_free_gift`, `watch_fortune_card_winning_info`, `rsp_watch_fortune_card_winning_info`) + `notify_fortune_card_init/reward_pool/winning_records`. State `data["fortune_card"]`: cycle_start/serial_no/start_ts/end_ts, version, grand_award_idx, reward_pool (kart pozisyonu→ödül id), geted_reward_pool, geted_multiple, multiple, cost_num, extra_reward, client_flag, daily_reward_ts, round_seq, records, next_record_id, watch_record_id/watch_until, last_npc_record_ts. Legacy non-natural'da tüm uçlar `features_more`'a delege; doğal kapı **Fırın ≥ 6** + açık pencere (değilse 3503, state/audit yok).
- **Çizelge / sürüm (ESTIMATED):** haftalık Cumartesi 00:00 UTC → Pazartesi 00:00 UTC (48 saat açık; resmi kadans aylık 2 gün). Sürüm grubu: Fırın < 31 (FC öncesi) → grup 1; Fırın ≥ 31 ise sunucu günü eşikleri `[155, 225, 323, 491, 701, 900]` → gruplar 101..106. `init_pushes` doğal + Fırın ≥ 6 + açık pencerede `notify_fortune_card_init{fc_info}` push eder (Fırın 1 taze hesapta 56 push korunur; read-only).
- **Mekanik:** `restart{grand_award_idx}`: seçilen dilek ödülü grup için geçerli `choose_reward` satırı olmalı; ilk tahta veya dilek ödülü zaten açılmışsa ücretsiz, aksi halde açılan kart sayısına göre `fortune_card_ticket[n].reset_card_consume` token düşülür (yetersiz → 51), `cost_num` artar; 10 kartlık tahta üretilir: dilek kartı `fortune_card_reward` `rate_c` ağırlıklı konuma, 9 yan ödül `reward_number [3,2,1,1,1,1]` aşama havuzlarından `rate_c` ağırlıklı seçilir; `notify_fortune_card_reward_pool` push edilir. `open{card_idx}`: sıradaki çekiliş maliyeti (1..25 token) düşülür, `reward_pool[card_idx]` açılır: dilek (>=10000) veya eşya kartı `taban × aktif çarpan` kadar `experts._grant_pairs` ile verilir (backpack/ledger + audit `fortune_card_open`), çarpan kartı (tip 2) eşya vermez ve yeni çarpanı belirler (ilk çarpanda `m`, sonrakilerde `önceki + m`; eşya/dilek açılınca çarpan 1'e döner); `geted_multiple[kart]` o kart açılırken geçerli çarpanı saklar; dilek açılışında `fortune_card_winning_record` üretilir + `notify_fortune_card_winning_records` push edilir; havuz boşalınca tahta tamamlanır (yeni tahta için ücretsiz restart). `extra_reward{cost_num}`: 20/100/250/750 eşiklerinden biri, `cost_num >= eşik` ve alınmamışsa gerçek ödül (600029×5/12, eşya paketleri) verilir; tekrar → 10151, yetersiz/bilinmeyen → 3503. `set_flag`: `client_flag` (karıştırma animasyonu bayrağı) kaydedilir. `get_daily_free_gift`: UTC günü başına 1 kez `fortune_card_gift.free_gift` (600029×1 + kaynaklar), aynı gün tekrar → 10151. `watch/rsp`: `watch_until=now+300`, `record_id` sonrası kayıtlar (en fazla 10, kronolojik) push edilir; `tick` izleme aktifken 30 saniyede bir deterministik NPC dilek kaydı üretip push eder. Haftalık rollover tahta/maliyet/kayıtları/günlük hediye zamanını sıfırlar; `next_record_id` ve backpack'teki Fortune Token'lar korunur.
- **Günlük sandık entegrasyonu (`daily.py`):** `daily.grant_boxes` her yeni integral sandığı için `fortune_card.on_daily_box` çağırır; doğal + Fırın ≥ 6 + açık pencerede `active_reward_client` tablosuna göre 600029 verir (40→1, 80→1, 120→1, 160→2, 215→2, 270→5, 325→10; F25'te 6 sandık = +12 token), audit `fortune_card_daily_box_ticket`; pencere dışında ödeme yok, tekrar çağrı idempotent.
- **Entegrasyon:** `mock_server.py` import + `fortune_pushes` init + `fortune_card.tick`; `daily.py` sandık kancası; `smoke_handlers.py` allowlist 10151 (2086/2086 legacy + natural — 2 yeni watch/rsp ucu dahil). `research/luachunks/game_module_logic_module_activity_DivinationRoomCtrl.ljbc` lua64_blocks'tan çıkarılıp decompile edildi (`lua_tmp`, protokol/state kanıtı).
- **Test:** `tools/test_natural_fortune_card.py` **60** check PASS (config 190/70/28/7×4 + rate_c toplamları; çizelge + sürüm eşikleri + uygunluk; read-only init + taze 56 korunumu; kapalı pencerede 3503/state yok; restart invalid/ilk ücretsiz 10 kart + aşama dağılımı 3/2/1/1/1/1; 10 kart açma maliyet merdiveni 96 token, ödül/çarpan/audit/push doğrulaması, dilek kaydı; 10/10 sonrası ücretsiz restart; extra 20/100/250/750 eşikleri + 10151 + crafted çarpan x2+x3=5 → dilek 12×5=60 → sıfırlama; 4 kart açıp dilek bulmadan sıfırlama 6 token; günlük hediye + aynı gün 10151 + ertesi gün; watch/rsp + tick NPC kaydı + izleme bitişi; init state yansıması; daily.grant_boxes 6 sandık +12 token + audit + idempotent + pencere dışı 0; haftalık rollover; restart kalıcılık; legacy delegasyon; gerçek TCP restart/open + push'lar + make_init_pushes). Tüm push/response payload'ları gerçek sproto şemalarıyla encode edilir.
- **Regresyon:** `test_natural_brawl_war` 145, `test_natural_mobilization` 102, `test_daily` 38, `test_daily_hooks` 15, `test_daily_train` 9, `test_natural_truck_escort` 122, `test_natural_polar_expedition` 70, `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak` 45, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60, `test_natural_unlock_module` 51, `test_natural_travel_gate` 36, `test_natural_arena_slg` 60, `test_natural_arena_unlock` 30, `test_natural_arsenal_gate` 17, `test_natural_capital_war_gate` 31, `test_natural_alliance_duel_gate` 27, `test_natural_alliance_showdown_gate` 16, `test_natural_midgame` 23, `test_natural_early_game` 94, `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_economy_db` 60, `test_research` 34, `test_radar` 25, `test_family_shops` 8, `test_pets` 97, `test_hospital_vip` 61, `test_expert` 102, `test_heroes` 30, `test_hero_train` 41, `test_hero_skills` 36, `test_hero_gear_advanced` 78, `test_arena` 60, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_garden_activity` 34, `test_event_calendar` 14, `test_natural_gear_source` 8, `test_live_stage2..6` OK, `test_legacy_cleanup` 8, `test_main_module_import` 5; `smoke_handlers.py` 2086/2086 (legacy + natural); `audit_natural_freebies.py` fortune/brawl mutasyonu yok.
- **Limitler / dürüst notlar:** Haftalık Cumartesi-Pazartesi çizelgesi (resmi aylık 2 gün) estimated; sürüm grubu eşikleri (FC Fırın 31 + gün 155/225/323/491/701/900) estimated; tahta üretiminde dilek konumu `fortune_card_reward.rate_c`, yan ödüller aşama havuzları `rate_c` ağırlığıyla seçilir; `first_grand_prize_probability` alanı kullanılmadı; `fortune_card_ticket` 7. günlük sandık (325 → +10 token) `daily_config.json` mevcut 6 sandığında olmadığı için pratikte tetiklenmez (hook tablosunda hazır); `fortune_card_gift.gift` paket id'leri (gerçek para) kullanılmaz; `travel_fortune_card_*` (Expert Travel Divination Room) ayrı alt sistem olup bu modüle dahil edilmedi; canlı NPC kayıt akışı yalnız istemci izlerken (`watch`) tick'te üretilir.

### 33) Chief Gear & Chief Charm (lords equipment / lords gems) — 31.12.2026
- **Config (`tools/gen_lords_equipment_config.py` → `tools/lords_equipment_config.json`, 227.610 byte):** client v1.35.46 Lua config'lerinden üretildi: `lords_equipment_config` 906 satır (6 parça × 151; `strength_level` 0..54, seviye içi `level_stage` 0..4, `t_level`, `quality`, `star`, `score`, `combat`, `cost`, `open_condition`, `next`); `lords_gem_config` 228 satır (3 gem tipi × 76; `strength_level` 0..18, `level_stage` 0..8, `cost`, `open_condition`, `next`); `lords_equipment_gem` slot1 BuildMeta (parçalar 1/2 → equip 1000/2000, gem 200/tip 2; 3/4 → 3000/4000, gem 100/tip 1; 5/6 → 5000/6000, gem 300/tip 3); `systemconfig.lords_equipment` (`function_show_condition [1,20]`, `equip_open_condition [1,22]`, `gem_open_condition [1,25]`, ekipman item 600021/600022/600023, gem item 600024/600025/600026). Gün kapıları: ekipman 504 satır gün ≥176, 240 satır gün ≥365; gem 75 satır gün ≥281, 54 satır gün ≥533. Hata kodları meta'da: 322/323/324/8103. `next` zinciri client `GetNextLordEquipmentId` / `GetNextLordGemId` mantığının birebir aynısı: aynı strength seviyesinde id sırası (stage), sonra sonraki strength (`10424 → 1043`, `1154 → 116 → 1161`, `10540 → 10540`).
- **Modül (`tools/lords_equipment.py`):** 3 uç — `req_uplv_lords_equipment {e_pid,is_upgrade_stage}`, `req_uplv_lords_equipment_gem {e_pid,g_pid,is_upgrade_stage}`, `req_set_lords_equipment_show {show}`; yanıt yalnız `{code}`, başarılı yükseltmede `notify_lords_equipment_info` push. Hedef satır zincirden gelir; maliyet hedef satırın `cost` çiftleridir ve backpack item'larından `st.add_item(-n)` ile düşülür (GameState item hook'u tetiklenir).
- **Kapılar / kurallar:** show Fırın ≥20; ekipman Fırın ≥22; gem Fırın ≥25 + parçanın ekipman `strength_level > 0` olması (client `OnBtnUpgradeGemClick` kuralı); hedef satırın `open_condition [11,gün]` şartı `unlock_module.server_day` (UTC gece yarısı çapalı 1-tabanlı sunucu günü) ile kontrol edilir. Uygun olmayan istek / max / geçersiz arg 3503, yetersiz item 51 (`err_item_not_enough`); reddedilen istekte state, varsayılan kayıt, audit ve push oluşmaz.
- **State / audit / push:** `data["equipment"]["lords"][pid] = {e_pid, equip_id}`, `data["equipment"]["lords_gems"]["pid:slot"] = {e_pid, g_pid, gem_id}`, `data["equipment"]["lords_show"]` bool. İlk başarılı işlemde 6 ekipman + (Fırın ≥25 ise) 18 gem slotu varsayılanlarla tamamlanır. Başarıda `st.save()` + audit (`lords_equipment_upgrade` / `lords_equipment_gem_upgrade` / `lords_equipment_set_show`; önce/sonra id, skor, harcanan item listesi, gün, süre). Push map biçimi sproto `pair_int_int` map'idir (`{"1":{"k":1,"v":201}}` → client `gems[1]=201`). `live_state.lords_equipment_push` doğal state için read-only varsayılan merge yapar (Fırın <25'te `gems {}`), legacy `mock_state` yolu değişmedi.
- **Güç / skor / hook:** `live_state.compute_power` doğal hesapta `lords_equipment.combat_power(data)` kullanır (6 parça + 9 slot gerçek `combat`; legacy 250k/parça formülü korunur). `compute_equip_score` / `compute_gem_score` state şekliyle uyumlu; başarılı yükseltmede delta hesaplanıp `mobilization.on_equip_score_delta` (görev tipi 150) / `on_gem_score_delta` (tip 151) çağrılır.
- **Legacy delegasyon / entegrasyon:** non-natural state'te `_ORIG` (features_gameplay orijinalleri) çalışır. `natural_cleanup.py` hard-deny listesinden `req_uplv_lords_equipment[_gem]` çıkarıldı (artık gerçek modül doğal kapıları uygular; taze Fırın 1'de 3503). `mock_server.py` import `lords_equipment`; init push `live_state.lords_equipment_push` (taze doğal 56 push, varsayılan 1000..6000); tick gerekmez (anlık yükseltme, kapılar gerçek zamanlı sunucu günü). `smoke_handlers` 2086/2086 legacy+natural.
- **Test (`tools/test_natural_lords_equipment.py`):** **51** check PASS — config 906/228/6/3 ve tüm 900+225 geçişin zincir/maliyet doğrulaması; taze Fırın 1 üç uç 3503 + state/push/audit yok; read-only init push + 56 push; Fırın 20/21/22/25 rampası; yetersiz item 51; tam maliyet 1500/15 ile 1000→1001; push map decode; audit alanları; güç farkı +224400; gün 176/365/281/533 sınırları; **tam ekipman zinciri** 1000→10540 (150 yükseltme, 150 audit, item toplamları birebir) ve **üç gem tipi tam zinciri** 200→2180 / 100→1180 / 300→3180 (225 yükseltme, 225 audit), max 3503; restart kalıcılığı; mobilization 150/151; legacy delegasyon + `mock_state` push; gerçek TCP login/loaddata init push + iki yükseltme + 51 + show + restart init push.
- **Regresyon:** `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_natural_midgame` 23, `test_natural_early_game` 94 (ilk çalıştırmada zamanlama kaynaklı araştırma maliyeti kontrolü düştü; tekrar çalıştırmada 94 PASS), `test_economy_db` 60, `test_natural_mobilization` 102, `test_natural_brawl_war` 145, `test_natural_fortune_card` 60, `test_natural_arena_slg` 60, `test_legacy_cleanup` 8, `test_main_module_import` 5, `smoke_handlers` 2086/2086 (legacy + natural; natural state diff'te `equipment` yok), `audit_natural_freebies` exit 0 (lords mutasyonu yok). `test_client.py` bu ortamda lupa/refsproto eksikliği ve legacy beklentileriyle zaten FAIL (önceki not); bu değişikliklerle ilgili değil.
- **Limitler / dürüst notlar:** `is_upgrade_stage` güncel client tarafından her zaman `true` gönderilir; sunucu hedefi config zincirinden hesaplar (`false` da kabul edilir) — client tahmini `GetNextLordEquipmentId` ile aynıdır. 600021..600026/600051 gerçek backpack item'larıdır; doğal kaynakları mevcut modüllerin ödül havuzlarından gelir, bu turda ek kaynak/mağaza akışı eklenmedi. Gün eşikleri `BattleFieldDay = unlock_module.server_day` (hesap açılışı UTC gecesi) ile değerlendirilir; gerçek sunucu açılış tarihi yerine tek oyunculu hesap açılışı çapası kullanılır. 322/323/324/8103 hata kodları config meta'da kayıtlıdır; iş kuralı reddi diğer doğal modüllerle tutarlı olarak 3503 (koşul) / 51 (item) döner. Gerçek para gerektiren kaynak paketleri kapsam dışıdır. Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışıyor; yeni modül restart ile yüklenir.

### 34) Arena SLG haftalık sezon settlement + doğal mail kaynak yönlendirmesi — 31.12.2026
- **Config (`tools/gen_arena_slg_config.py` → `tools/arena_slg_config.json`):** `arena_explore_ranking_award` (slot2 BuildMeta) 50 satır: `rank_type` 1=günlük yerel 9 satır, 2=16, 3=9, 4=sezon (yerel + cross) 16 satır; her satır `{rank_type, ranking:[lo,hi], award:[[item,count],...]}`. `season_rule`: `week_start=monday_00_utc`, `local_daily_rank_type=1`, `local_season_rank_type=4` (`ArenaSlgHelper.GetRankAwardList` yerel modda günlük listeyi tip 1, sezon listesini tip 4'ten kurar). Örnek: sıra 1 → 302505×1, 560011×1, 101×10000, 109×20000, 500220×20, 500200×30; sıra 2 → 101×8000, 109×15000, 500220×15, 500200×20 + 302505/560011; 1001+ → 101×200, 109×1000.
- **Modül (`tools/arena_slg.py`):** `week_start(ts)` Pazartesi 00:00 UTC (1970-01-01 Perşembe hizası), `season_serial`, `season_rank_awards()`, `season_reward_for_rank(rank)` (aralık eşleşmesi, son satır açık uçlu). State'e `season_start`, `season_serial`, `season_version`, `season_history` (son 12 özet), `last_season_mail_id`, `_pending_season_mail_id` eklendi (engine v2 korunur; eski doğal state ilk çağrıda mevcut haftayla tohumlanır, geçmiş hafta için geriye dönük ödül verilmez).
- **Settlement:** `ensure_state` / `_ensure` (her handler) / `tick` Pazartesi sınırı geçildiğinde `_settle_season_locked` çalışır: önceki ELO liderlik tablosundan oyuncunun sırası (tek hesaplı sunucuda 1; `players` haritasında başka hesaplar varsa gerçek sıra) ve skoru alınır; eşleşen rank_type 4 satırının ödülleri `data["mail"]["mails"]`'e eklenir (id, title "Arena Season Reward", 6/4/2 ek, `deadline=now+30g`, `season_start`, `rank`, `arena_slg_season=True`); ardından skor `default_score=1000`, `robot_scores` 141 robot varsayılanı, `players` yalnız kendi hesabı (yeni skor), `opponents=[]`, `reports=[]`, günlük sayaçlar + `read_report_id=0` sıfırlanır; savunma/saldırı formasyonu korunur. `season_history` özeti + `arena_slg_season_settle` audit (önceki sıra/skor/oyuncu sayısı, yeni sezon, mail id, rank_type, ödüller, mail template id listesi) yazılır; aynı hafta tekrar çağrılar idempotenttir (yeni mail/audit yok).
- **Push / mail:** `_pending_season_mail_id` tick'te `notify_new_mail_syn {mail_cover_info}` olarak bir kez push edilir (tick her istek öncesi çalıştığı için devri geçen ilk istekte de push istemciye ulaşır). `features.py h_mail_receive` doğal hesapta ödül id'si `experts._res_ids()` içindeyse (101/109 gibi) `st.add_res` + `note_resource_reason(..., "mail_reward")` (resource_ledger), değilse backpack item olarak ekler; legacy davranış değişmedi. Çift `req_mail_receive` koleksiyonu engelli.
- **Entegrasyon / legacy:** `_ensure` sezon haftası değişimini de kontrol eder; `tick` önce unlock duyurusunu (gün 64) sonra bekleyen sezon mailini push eder; `init_payload` read-only değil `state` verildiğinde `ensure_state` ile rollover'ı uygular. Legacy fixture `dispatch` içinde doğal kapıdan önce eski handler'lara delege olur; sezon settlement/mail oluşmaz.
- **Test (`tools/test_natural_arena_slg_season.py`):** **23** check PASS — config 50 satır / tip sayıları / sezon satır 1-2-son; `season_reward_for_rank` 17 sınır noktası; `week_start` Pazar 23:59:59 / Pazartesi 00:00 / serial; doğal state tohumlama; 3 oyunculu tabloda sıra 2 → rank 2 ödül maili + sıfırlama + `season_history` + audit (günlük reset audit'i duplike değil); idempotent ensure; tick `notify_new_mail_syn` bir kez + ikinci tick yok; doğal `req_mail_receive` 101/109 resources + `mail_reward` ledger, 4 item backpack, çift toplama yok; ikinci hafta sıra 1 ödülü + version 2 + history 2; tick'in doğrudan settlement tetiklemesi + aynı tick push; init payload sıfır base; gerçek TCP: formasyon → hafta sınırı öncesi state → `rank_range` ile rollover (sıra 1, skor 1000, mail + push) → heartbeat tekrar push yok → `req_mail_receive` +10000 elmas/+20000 109/+item'lar → çift toplama yok → `buy_challenge_times` season paramı code 0.
- **Regresyon:** `test_natural_arena_slg` 60 (mevcut akış korunur; engine v2), `test_natural_guards` 73, `test_natural_midgame` 23, `smoke_handlers` 2086/2086 (legacy + natural; natural state diff'inde arena_slg yok), `test_natural_lords_equipment` 51; ayrıca `audit_natural_freebies` (aşağıda).
- **Limitler / dürüst notlar:** Tek hesaplı doğal sunucuda liderlik tablosu yalnız kendi hesabı içerir; bu yüzden sezon settlement pratikte sıra 1 ödülü verir (çok hesaplı `players` haritası gelirse sıra gerçek ELO'dan hesaplanır, NPC sahte oyuncu eklenmez). Cross-server SLG (`arena_type=4`, rank_type 2/3) ve `arena_slg` güç formülündeki hero gear/star/skill/uzman katkıları hâlâ bağlı değildir. Haftalık sınır istemci `ArenaHelper.GetSeasonEndTime` ile aynı Pazartesi 00:00 UTC'dir; istemcinin "sunucu Pazar/Pazartesi açıldıysa ilk sezon 2 hafta" özel kuralı uygulanmadı (tek oyunculu hesap açılış çapası). Sezon ödül postası 30 gün sonra expired olur; mail şablonu düz metindir (`reward_mail_id` 10056..10059 yalnız audit detayında referans). `arena_slg_daily_reset` ile aynı güne denk gelen rollover'da tek reset yapılır. Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışıyor; yeni modül restart ile yüklenir.

### 35) Fortress / Fort War (PivotFight, ittifak kale sezonu) — 31.12.2026
- **Config (`tools/gen_fort_war_config.py` → `tools/fort_war_config.json`, 374.809 byte):** client v1.35.46 Lua config'lerinden üretildi. `system` (`systemconfig.fort_war_conf`): `phase_num=8`, `start_week_day=2` (Mon=1 → Salı), `apply_rank=4`, `apply_alliance_lv=4`, `dispense_rank=4`, `time_num=3`, `fight_time=21600`, `distribute_time_limit=86400`, `record_limit=200`, `integrals={"21":2,"22":1}`, mail id'leri 20055..20059, `territory_level [10,10]`; Lua map-literal alanları (`integrals`, `occupy_reward_mail`) parser çıktısından normalize edilir. `fort_pro`: `control_duration=1800` (30 dk), `fight_duration=7200` (2 saat). `battle_times`: 5 slot UTC başlangıç saati `[3,9,13,14,17]`. `forts`: 16 kayıt (id 2..17) — 4 güçlü kale `type=21` (`open_phase=4`, `goal=2`, first/occupation/control ödülü 2'şer, `warriors_treasure=800503×100`, `warriors_ceiling=2`) + 12 kale `type=22` (`open_phase=1`, `goal=1`, ödüller 1'er, `warriors_treasure=800503×40`, `warriors_ceiling=1`); drop havuzları `800501` (ilk fetih), `800502` (işgal), `800503` (savaşçı sandığı), `800504` (kontrol). `buildings`: 304 satır (19 grup × 16 kale) → Phaethon NPC id; `monsters`: 12 NPC gücü (minor `1243003` = 10.491.876, güçlü `1243004` = 53.047.200). `goals`: 25 satır — tip 1 sabit `[100,60]` 1 puan; tip 2 (saldırı) ve tip 3 (savunma) merdiveni `[1,n]` n=1..12 → `1,1,2,3,4,5,7,9,11,13,15,17`. `season_goal_rewards`: 10 bant (`1,2-4,5-7,8-15,16-29,30-42,43-55,56-71,72-87,88+`); örn. 30 puan → 303105×1 + 100003×4 + 600002×6 + 200103×8; 88+ → 303106×1 + 100004×1 + 600002×10 + 200103×20. `special_rewards`: 2432 satır (19 grup × 16 kale × 8 faz), her satır `special_reward [item,total]`, `special_reward_limit [item,üye başı cap]`, `calendar_show_reward`; varsayılan grup 1 (örn. fort6 faz1 `500012×200/cap10`, faz2 `301401×60/cap2`, faz4 `610104×90/cap4`; fort2 faz1 `500017×420/cap15`, faz8 `500012×420/cap15`). `drops`: 4 tablo (`800501` 4, `800502` 7, `800503` 6, `800504` 3 ağırlıklı satır). `meta.schedule_estimated=true` ve çizelge notları.
- **Modül (`tools/fort_war.py`):** 13 req + 3 cheat = 16 handler; natural cheat uçları (`req_cheat_fortwar_*`) 3503; non-natural state önceki handler'lara (`_ORIG`, ağırlıklı `features_more` + `features` world_fort_pro) delege eder. Erişim: gerçek ittifak üyesi değilse 8315, ittifak `lv < apply_alliance_lv(4)` ise 8302; `apply/cancel/dispense` için rank ≥ 4 değilse 8301. Reddedilen istekte state/audit/push oluşmaz; taze doğal hesap 56 init push korunur, nitelikli ittifakta (lv≥4) `notify_fortwar_activity_init` eklenir.
- **Çizelge (estimated sınırlar, config meta'da işaretli):** hesap açılış haftasının Pazartesi 00:00 UTC çapası; haftalık döngü Pzt 00→Sal 00 önizleme (stage 1), Sal 00→Cum 00 başvuru (stage 2, `start_week_day=2`), Cum 00→Cmt 00 savaş (stage 3; 5 slot, her kale savaşı `fight_duration=7200`s), Cmt 00→Pzt 00 koruma/dağıtım (stage 4); 8 hafta = 1 sezon. Tüm slotlar Cuma günü seçilen saatin UTC karşılığında başlar (topluluk rehberi + 5 saat config; istemcide gün adı yok). `index = phase` (sezon 1; güçlü kaleler faz 4'te açılır), sonraki sezonlarda `max(4, phase)` (topluluk kuralı, estimated). `protect_endtime` savaş/koruma aşamasında sonraki Pazartesi 00:00 UTC.
- **Başvuru / otomatik başvuru:** Başvuru yalnız SIGN_UP'ta (8307); 3 farklı slot zorunlu (`time_num=3`, 1..5; aksi 3503); kale açık değilse (`open_phase > index`) 8309. Manuel olarak her tipten (21/22) en fazla 1 kale, toplam en fazla 2 manuel başvuru (aşım 8301); aynı kaleye tekrar başvuru slotları günceller; iptal `notify_fortwar_alliance_apply_update {del_fort_id}` push eder. Sahip olunan kaleler için ensure sırasında otomatik başvuru üretilir (önceki manuel slotlar korunur, yoksa `[1,2,3]`; `auto_apply=true`); otomatik başvuru iptal/değiştirilemez (8308). Sahiplik dışındaki kaleler NPC'de kalır; manuel başvuru yoksa savaş olmaz.
- **Savaş çözümü (tek oyunculu uyarlama, estimated):** FIGHT'ta başvurular slotun Cuma saatine + 7200 s'ye zamanlanır; `tick`/ensure bitişte deterministik çözer: oyuncu gücü `live_state.compute_power` (bina + kahraman + asker + Chief Gear/Charm), NPC etkin gücü `monster.monster_power × 0.15` (tam ittifak rallisi yerine solo ölçek, `SOLO_NPC_SCALE`). Zaten sahip olunan kale otomatik savunma kazanır; sahipsiz kale güç yeterliyse ilk fetih, değilse saldırı yenilgisi (tip 3) olur. Kazanınca: `800501/800502/800504` (ilk fetih/işgal/kontrol) drop tablolarından ağırlıklı çözülüp `experts._grant_pairs` ile kaynak (+ledger) veya backpack'e verilir; kalenin o fazdaki `special_reward` havuzu ve `warrior_rewards` (800503×40/100) dağıtılabilir hale gelir; `owner {aid,abbr,name}`, `occupy_history[period]` (alliance_base + zaman), `battle_report` yerine `war_records[fort][period]` (tip 1 ilk fetih / 2 saldırı / 3 yenilgi / 4 savunma), üye katkı merdiveni (saldırı tip2 / savunma tip3, 1..12 → 1,1,2..17), `member_joined`, audit `fort_war_battle_resolved` (NPC/oyuncu gücü, ölçek, drop çözümü, kayıt tipi) yazılır; `notify_backpack_update`/`notify_resource_update` + `notify_fortwar_fortinfo_update` push edilir. Yenilgide sahiplik/ödül/puan/çanta değişmez.
- **Ganimet dağıtımı (`req_fortwar_dispense_rewards`):** R4+ (8301), yalnız kalenin sahibi ittifak (8303), savaş bitişi `battle_end` ile `min(battle_end+86400, sonraki_Pazartesi-86400)` aralığında (dışı 8313), dağıtılacak havuz yoksa 8304. Aynı istekte yalnız özel ödül item'ı veya yalnız savaşçı sandığı item'ı (800503) dağıtılabilir; karışık 8310, bilinmeyen item 8312. Havuz toplamı aşılırsa 8305, üye başı cap aşılırsa 8306 (`special_reward_limit`; `warriors_ceiling` 1/2). Tek oyunculu state yalnız yerel hesabın envanterini tuttuğundan alıcı yalnız kendi uid'si olabilir; başka uid 8315 döner (NPC üye envanteri yok, dürüst sınır). Başarıda havuz düşülür, `alloc[uid][item]` ve `reward_records` (en fazla 200, yeni baştan) yazılır, item `_grant_pairs_locked` ile verilir (800503 drop_conf ağırlıklı açılır), backpack/resource + fortinfo push, audit.
- **Sorgular / push'lar:** `req_fortwar_season_goal_rank` (puan sırasına göre `goals` + kendi `alliance_base`), `req_fortwar_alliance_reward_record` (yeni→eski kayıt listesi), `req_fortwar_alliance_reward_record_by_fort` (`data` map uid→item map + `goal_data` map uid→puan), `req_fortwar_goal_data` (`goal_data` + `new_goal_data` uid→{goal,is_join}), `req_fortwar_apply_data` (kayıtlı başvurular), `req_world_fort_pro_fight_members` (başvurulu kaleler için kendi uid), `req_fortwar_occupy_history` (istemci penceresi `hi-num..hi`, dönem anahtarlı map, `max_index`), `req_fortwar_war_record` (`start_index`/`num`, en yeni→eski). `notify_fortwar_activity_init/update`, `notify_fortwar_alliance_apply_update` (`fort` veya `del_fort_id`), `notify_fortwar_fortinfo_update`, `notify_fortwar_alliance_goal_update`, `notify_all_fortwar_forts_info` (16 kale map + goal) sproto şemalarıyla encode edilir; `req_watch_fortwar_fort_info` activity + tüm kaleleri push eder, `req_rsp_fortwar_fort_info` code 0.
- **Faz / sezon devri + offline catch-up:** `ensure_state` / `tick` her istek öncesi çalışır. Hafta değişiminde eski fazın biten savaşları çözülür, sahip olunan kalelerin `integrals` puanı (tip21=2, tip22=1) `season_goal`'a eklenir, `fort_war_phase_settle` audit + goal push; faz 8 sonunda eşleşen `season_goal_rewards` bandı `Fortress Season Reward` postasıyla (30 gün geçerli, `season_history` son 8, `fort_war_season_settle` audit, `notify_new_mail_syn`) gönderilir ve tüm kaleler NPC'ye döner (goal/apply/battles/alloc/reward_records sıfır). Aradaki fazlarda önceki faz havuzları/allocları temizlenir, sahip kaleler otomatik başvurur. **Çok haftalı offline catch-up:** kaçırılan her hafta sırayla işlenir (otomatik başvuru → takvim → savaş simülasyonu → savunma kazanma → faz puanı → sezon sonu postası); güvenlik sınırı 600 hafta. Doğal `req_mail_receive` sezon postasındaki kaynakları (101/109) resources + ledger'a, item'ları backpack'e yazar; çift toplama engelli.
- **Entegrasyon / legacy:** `mock_server.py` import `fort_war`, `fort_pushes` init (yalnız nitelikli ittifak; taze 56 korunur) ve tick zinciri; `smoke_handlers.py` allowlist'e iş kuralı kodları 8301..8310, 8312, 8313, 8315 eklendi (2086/2086). `natural_cleanup.py` değişmedi (doğal ittifaksız hesapta 8315, state/audit yok). Legacy fixture'da 16 uç önceki handler'lara delege olur; fort_war state/audit oluşmaz.
- **Test (`tools/test_natural_fort_war.py`):** **71** check PASS — config sayıları/örnek satırlar/NPC güçleri/drop tabloları; timeline Pzt/Sal/Cum/Cmt sınırları, faz4 güçlü kale, sezon2 index4/period9; sezon ödül bandı fonksiyonu; taze hesap 8315 + state/audit yok + 56 push; lv3 8302; lv4 rank3 okuma 0 / başvuru 8301 / init push; güç eşiği; Pazartesi önizleme push'ları; 8307; Salı başvuru + apply_update; geçersiz slot 3503; faz1 güçlü kale 8309; manuel limit 8301; slot güncelleme; iptal del_fort_id; apply_data; goal_data; tüm boş sorgular; Cuma FIGHT state2 + end_time + members; sahiplik yokken 8303; savaş sonu tick/watch push'ları; ilk fetih sahiplik/havuzlar/alloc; audit (NPC 10.491.876 × 0.15, 3 drop çözümü); ilk fetih kaydı tip1; occupy_history; season_goal_rank; dağıtım hataları 8310/8312/8306/8315 + başarılı 10×500012 (havuz 200→190, alloc 10) + tekrar 8306; savaşçı sandığı 800503 dağıtımı (drop_conf çözümü, havuz 40→39, alloc 1) + tekrar 8306; by_fort/goal_data ve reward_record; rank3 8301; +24s sonra 8313; audit sayıları; faz2 rollover (+1 puan, otomatik başvuru [1,3,5], eski havuz temizliği); otomatik iptal 8308 + manuel fort7; slot1/slot2 takvimi; faz2 otomatik savunma (tip4, yeni faz havuzu 301401×60, hedef 2); manuel fort7 ilk fetih (500012×200, hedef 1); occupy_history dönem 1+2 / fort7 dönem2 boşluk; faz4'e offline geçiş (faz2+faz3 puanı → 5, otomatikler); faz4 manuel güçlü kale fort2 + kale fort8, ikinci manuel 8301; faz4→sezon2 offline catch-up (faz4 5 puan + faz5-8 × 5 = 30 → bant 30-42 postası 303105/100003×4/600002×6/200103×8, 8 faz settle, 16 kale NPC'ye dönüş, mail push); mail toplama + çift toplama yok; sezon2 faz1 güçlü kale başvurusu; restart kalıcılığı (sezon/başvuru/history/audit) + init push; ayrı state çok haftalı offline catch-up (faz1→faz3 hedef 2; faz3→sezon2 hedef 8 → bant 8-15 postası); zayıf hesap yenilgisi (güç 3720 < 1.573.781; sahiplik/havuz/ödül/kaynak/çanta yok, hedef 0, kayıt tip3, occupy max_index 0, dispense 8303); legacy 16 uç delegasyon + state/audit yok; gerçek TCP login/watch/apply/apply_data/heartbeat savaş push'u/dispense (Lua map wire) /kayıt sorguları/restart kalıcılık + init push. Tüm push ve response'lar gerçek sproto şemalarıyla encode/decode edilir.
- **Regresyon:** `smoke_handlers.py` 2086/2086 legacy + natural; `audit_natural_freebies.py` exit 0 (fortwar mutasyonu yok); `test_natural_guards` 73, `test_new_player_start` 50, `test_fresh_e2e` 52, `test_natural_early_game` 94, `test_natural_midgame` 23, `test_natural_lords_equipment` 51, `test_natural_arena_slg` 60, `test_natural_arena_slg_season` 23, `test_arena` 60, `test_natural_arena_unlock` 30, `test_natural_mobilization` 102, `test_natural_fortune_card` 60, `test_natural_brawl_war` 145, `test_economy_db` 60, `test_legacy_cleanup` 8, `test_main_module_import` 5 ve tüm diğer `test_natural_*` dosyaları (alliance_duel_gate 27, alliance_showdown_gate 16, arsenal_gate 17, capital_war_gate 31, firecrystal_leak 45, firecrystal_week 48, gear_source 8, guide 42, polar_expedition 70, refine_science 51, snow_guide 37, spar_laboratory 47, spar_purify 60, travel_gate 36, truck_escort 122, unlock_module 51) PASS. `test_natural_arena_slg` ilk paralel koşuda bir kez timing kaynaklı kilitli-state kontrolünde düştü, tekrar çalıştırmada 60 PASS.
- **Limitler / dürüst notlar:** Haftalık çizelge sınırları (Pzt önizleme, Sal-Cum başvuru, Cum savaş, Cmt-Pzt koruma) ve sezon≥2 `index=max(4,phase)` kuralı `estimated`; istemci config yalnız `start_week_day=2`, 5 savaş saati ve 2 saatlik süreyi verir. Tek oyunculu sunucuda rakip ittifak yoktur; NPC Phaethon gücü %15 ölçeklenir (`SOLO_NPC_SCALE`, estimated), sahip kaleler otomatik savunma kazanır, savaşlar güç karşılaştırmalı deterministik çözülür (interaktif world march/battle_report yok). `group_id=1` kullanılır (19 grubun config'i JSON'da mevcut). Ganimet dağıtımı yalnız yerel uid'ye yapılabilir (başka üye envanteri saklanmaz → 8315); NPC üye/rakip eklenmez, sıralama yalnız kendi ittifakını listeler. Dağıtılmayan özel/savaşçı havuzları faz sonunda dolar; `apply/occupy/warrior/special/season_mail` id'leri (20055..20059) config'te ve audit'te referans olarak tutulur, posta düz başlık/içerikle yazılır. Offline catch-up kaçırılan savaşları giriş anındaki güçle değerlendirir ve 600 haftada sınırlıdır. Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışıyor; Fort War modülü diskte/repoda olup bir sonraki yeniden başlatmada yüklenir.

### 36) Triangle War / Strongest Kingdom (activity 2920001) — aktivite katmanı — 31.12.2026
- **Config (`tools/gen_triangle_war_config.py` → `tools/triangle_war_config.json`, 64.127 byte):** client v1.35.46 `strongest_king_*`, `systemconfig_client.triangle_war`, `triangle_war_edge`, `custom_trianglewar_map_building` ve `activity_prefab[2920001]` verisinden üretildi. `meta`: activity_id 2920001, activity_type 2920, duration `[518400, 0]` (6 gün; `vote_time 172800 + sign_up_time 172800 + matching_time 86400 + match 86400 = 518400`), `schedule_estimated=true`. `base` (`strongest_king_base_conf[1]`): `vote_time=172800`, `sign_up_time=172800`, `matching_time=86400`, `match_time=86400`, `match_battle_time=3600`, `match_time_stage=[7200,43200,50400,68400,75600]` (Fighting günü 00:00 UTC'den slot 1..5 savaş alanı başlangıç ofseti), `battle_quantity_limit=30`, `substitute_quantity_limit=10`, `matching_need_number=15`, `sign_up_max=4`, `vote_max=5`, `troop_num=3`, `player_castlelv=16`, `group2_condition1=6` + `group2_condition2=40` (legion 2 için ittifak lv≥6 ve haftalık 40 giriş), `soldier_num`, `battle_stage_time`, `fight_speed_up_cost [101,5000]`, `match_bye_alliance_reward` (7 çift: 119×3000, 100003×6, 600002×4, 100013×80, 100023×80, 100033×16, 100043×4) ve `match_bye_personal_reward` (6 çift: 119×13500, 100081×40, 500220×4, 500240×9, 100003×15, 200303×15). `battle_times` 5 UTC saat `[3,9,13,14,17]`; `battle_conditions` 4 satır; `alliance_rewards` 3 sıra (rank 1..3); `personal_rewards` 7 sıra (rank 1..51+, örn. rank1 303153×1 + 500220×10 + 510001×10 + 500231×20 + 200303×20); `exploits_rewards` 30 satır (group 1 ve 24 × corps_rank 1..3, `points_from` aralıkları ve ödül çiftleri); `buildings` 94 (merkez id1 `build_type=402`, `capture_goal=30`, `npc_id=1`; 101 spawn `build_type=401`, `unlock_stage=1`; 93 kale/liman/üs), `building_objects` 5, `map_buildings` 93 konum, `edges` 126 kenar (ör. 1128→128, distance 220, cost_food 5500), `npcs` 28 (1001 gücü 3.420.000; 2003 varsayılan BuildMeta 2.520.000), `map_camps` [1,2,3,5], `records` 11, `rules` 7, `guide` 9. Savaş alanı verileri (bina/konum/kenar/NPC) sonraki warzone katmanı için JSON'dadır.
- **Modül (`tools/triangle_war.py`):** 22 activity request ucu (Vote: `req_alliance_triangle_war_vote`, `vote_notice`, `send_vote_mail`; SignUp/dispatch: `sign_up`, `login_weekly`, `allowed_alliance`, `dispatch`, `dispatch_operator`, `onekey_dispatch`, `ask_for_battle`, `forbid_for_battle`, `alliance_appoint_commander`, `records`, `send_request_mail`; formasyon: `get_formations`, `set_formation`; sonuç/sorgu: `get_show_info`, `player_settle`, `alliance_settle`, `player_score`, `like_mvp`, `get_history`). Warzone map uçları (19 req: enter/map_info/march/del_watch/retry/speedup/retreat/lord/rapor/heartbeat; 6 cheat) bu turda değiştirilmedi; doğalda önceki 3503 davranışı korunuyor ve sahte savaş alanı state'i oluşturulmuyor. Legacy (non-natural) state'te 22 uç `_ORIG` (features_more) handler'larına delege edilir.
- **Erişim / init / push:** doğal hesapta gerçek ittifak üyesi değilse tüm activity uçları 1507 (`err_alliance_1507`), state/audit/push yok; taze hesap 56 init push korunur. Gerçek ittifakta `notify_alliance_triangle_war_info` login init push'una eklenir (nitelikli ittifakta örn. truck escort testi 57→58 güncellendi; taze 56 değişmedi). Manager uçları (notice, sign_up, dispatch, dispatch_operator, onekey, send mail, commander) R4 altında 1508 (`err_alliance_no_permission`); oy ve ask/forbid/onekey Fırın ≥16 ister (3503). Tüm mutasyonlar `st.save()` + `triangle_war_*` audit; push'lar `notify_alliance_triangle_war_info` ve `notify_new_mail_syn`.
- **Çizelge (estimated):** hesap açılış haftası Pazartesi 00:00 UTC çapası; haftalık tekrar: Pzt 00→Çrş 00 Vote (stage1, 2 gün), Çrş 00→Cum 00 SignUp (stage2, 2 gün), Cum 00→Cmt 00 Matching (stage3, 1 gün), Cmt 00→Paz 00 Fighting (stage4, 1 gün; 5 savaş slotu), Pazar 00→Pzt 00 kapalı (stage0). Config süreleri birebir kullanılır; istemci yalnız `state_begin_ts/state_end_ts` aldığı için Pazar boşluğu/haftalık çapa sunucu tercihidir (config meta'da estimated).
- **Vote / SignUp / dispatch kuralları:** Vote'ta üye 1..5 arası benzersiz index listesi oylar (max 5, boş/tekrar/aralık dışı 3503; aynı oy idempotent); `vote_notice` R4+ `is_notice` bayrağını açar; `send_vote_mail` yalnız Vote, `send_request_mail` SignUp/Matching içinde ittifak üyelerine (tek oyunculu state'te kendine) cevapsız bildirim postası yazar (`triangle_war_mail=vote/request`). SignUp'ta R4+ legion 1/2 için 1..`sign_up_max(4)` benzersiz index seçer; legion2 yalnız ittifak lv≥6 ve gerçek haftalık 40 üye girişiyle açılır (tek oyunculu ittifakta 1 giriş → kilitli, 3503). Dispatch `fights`≤30, `substitutes`≤10, kesişim/forbidden/üye olmayan/başka legiona atanmış reddedilir (3503); `dispatch_operator` 1/2/3/4 (set/unset fighter/substitute) rol değişiminde tip 6, legion değişiminde tip 5, eklemede 3, çıkarmada 4 kaydı üretir; `onekey_dispatch` yalnız kingdom_phase>1 (client `GetReallyKingdomPhase()>1`), `except` uid set'i ve forbidden'ları atlayıp boş yerlere güç sırasıyla üye ekler (tek oyunculu ittifakta kendini fighter yapar, tip 7 kaydı). `ask_for_battle` gönüllü isteği diğer legiona taşır ve hedef legiondaki forbid'i kaldırır; `forbid_for_battle` `{legion,state}` atomik doğrulanır, mevcut combatant'ı yasaklamaz, state1 ask'i kaldırır. Her başarılı değişiklikte info push gider.
- **Formasyon / komutan / kayıt / puan:** `set_formation {formationid 1..troop_num(3), hero_map pos 1..5 → hero_id}` sahip olunan kahramanları doğrular, aynı kahramanı başka formasyonda/slotta kullanmayı reddeder (3503), boş harita ile temizlemeye izin verir; `get_formations` `battle_formation` map'ini (id→hero_map) döner; formasyonlar sezon/hafta devrinde korunur. `alliance_appoint_commander {legion, commanders slot1/2→uid}` R4+, üye ve tekrar eden uid'i reddeder; randevu tip8, değiştirme tip9 (appoint+dismiss ops), azil tip11 kaydı üretir; bye Fighting'te de komutan değişikliği yapılabilir (aktif savaş alanı yoktur). `records` kronolojik (eski→yeni) operasyon kayıtlarını (1/2 signup, 3/4/5/6 dispatch, 7 one-key, 8/9/10/11 commander; en fazla 200) döner. `player_score` üye→güç map'i (yerel hesap `live_state.compute_power`). `get_history {start,count}` en yeni index'ten geriye doğru en fazla 50 kayıt döner.
- **Matching / bye sonucu / settlement / mail:** Fighting başlangıcında (`ensure_state`/`tick`) imzalanmış her legion için tek gerçek ittifak nedeniyle config bye sonucu üretilir: `is_bye=true`, `fight_index=sign_indexes[0]`, `warzone_starttime/endtime = fighting_start + match_time_stage[idx-1] (+3600)`, `match_count = fights+substitutes`; `notify_alliance_triangle_war_info` `match_res_avaiable=true` olur. `show_info`: `infos[legion] {show_map: camp1 kendi ittifakı (aid, kid=WORLD_KID, rank1, fighter_count, score0), is_bye=true, commanders}`; `self_legion`/`self_rank`/`self_legion_rank=1` (savaşçıysa), `self_exploit=0`, `kingdom_phase=fw.phase`; savaşçı değilse 0. `match_bye_alliance_reward` (her zaman) + `match_bye_personal_reward` (yalnız yerel hesap fights/substitutes içindeyse) birleştirilip `Triangle War Bye Reward` postasına yazılır (çiftler tekrarlı item'larda toplanır: 119×16500, 100003×21, …; `triangle_war_bye`, phase, legion, alliance_reward/personal_reward alanları; 30 gün; `notify_new_mail_syn`). Doğal `req_mail_receive` 119 gibi kaynak id'lerini resources + `mail_reward` ledger'a, item'ları backpack'e yazar; çift toplama engelli. `player_settle`/`alliance_settle` yalnız sonuç hazır ve legion imzalıysa: oyuncu `stat {100 exploit:0,101 kill:0,102 dead:0,103 assist:0,104 exploit_ts:now}`, ittifak `stat {200 alliance_score:0}`, `occupy_building=[]` döner. `like_mvp` bye'da 3503 (sahte MVP üretilmez).
- **Arşiv / reset / offline:** Hafta devrinde (Pzt 00 UTC) imzalı eski cycle önce sonuçlandırılır (Fighting'e hiç girilmediyse bile bye postası oluşturulur), `history` kaydı eklenir (`index=phase`, `bye=true`, `camps=[kendi ittifakı camp1 skor0 legion]`, `starttime=fighting_start`, `endtime=fighting_end`, `score_map=[{uid:self,values:[0]}]` savaşçıysa, mvp yok); ardından vote/legions/records/result sıfırlanır, formasyonlar ve history korunur. Bekleyen mail/info event'leri yeni cycle info push'uyla birlikte flush edilir; `cycle_archive` / `cycle_start` audit yazılır. Sunday kapalı stage0'da önceki sonuç hâlâ sorgulanabilir; Pazartesi reset sonrası history'den okunur.
- **Test (`tools/test_natural_triangle_war.py`):** **62** check PASS — config sayıları/örnek satırlar (base, 3 alliance, 7 personal, 30 exploits, 94 building, 93 konum, 126 edge, 28 NPC, 5 obje, 4 camp, 11 record, 7 rule, 9 guide); timeline Pzt/Çrş/Cum/Cmt/Paz/Pzt sınırları; legion2 lv6+40 giriş kuralı; taze hesap 1507 + state/audit yok + 56 push; Fırın10/rank1 kapıları (vote 3503, manager 1508, okumalar 0, init info); nitelikli hesap init + login auditi; Vote [2,4] + geçersiz oylar + notice + vote maili + new_mail push; show_info/formasyonlar/player_score/login_weekly/allowed_alliance; SignUp [3]→[2] kayıt tip1/2 + idempotent + request mail; 31 synthetic üye ile dispatch limitleri 30/10, overlap, temizleme; forbid/ask atomik davranış; rank3 1508; dispatch_operator tip3/6/4 ve info fights map; onekey phase1 3503; komutan tip8/9/8/11 + duplicate/slot3 3503; records kronolojik tip kümesi; Friday Matching 3503 kontrolleri + fid3 formasyon; Saturday Fighting bye: mail + info push, show_info (is_bye, camp1, commanders), birleşik bye ödülleri (119×16500 …), audit; settlement map'leri + legion2 3503 + like_mvp 3503; bye Fighting komutan değişikliği; mail receive kaynak+ledger/item+çift toplama yok; Sunday stage0; Pazartesi rollover history index1 + reset + formasyon korunumu + push/audit; phase2 init; phase2 SignUp + one-key except/ekleme tip7; restart kalıcılık + init info; ayrı state offline SignUp→Pzt (dispatchesiz yalnız alliance bye postası, mail push korunur, history1); legacy 22 uç delegasyon + state/audit yok; gerçek TCP login/init/vote/formation/heartbeat SignUp/sign_up/forbid-unforbid/dispatch_operator/records/heartbeat Fighting mail+info/get_show_info/settle/restart. Tüm push ve response'lar gerçek sproto şemalarıyla encode/decode edilir.
- **Regresyon:** `smoke_handlers.py` 2086/2086 (legacy + natural); `audit_natural_freebies.py` exit 0 (triangle mutasyonu yok); `test_natural_fort_war` 71, `test_natural_lords_equipment` 51, `test_natural_arena_slg` 60, `test_natural_arena_slg_season` 23, `test_natural_arena_unlock` 30, `test_arena` 60, `test_natural_mobilization` 102, `test_natural_fortune_card` 60, `test_natural_brawl_war` 145, `test_natural_truck_escort` 122 (init push 57→58 güncellendi), `test_natural_polar_expedition` 70, `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak` 45, `test_natural_guards` 73, `test_natural_early_game` 94, `test_natural_midgame` 23, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_natural_unlock_module` 51, `test_natural_alliance_duel_gate` 27, `test_natural_alliance_showdown_gate` 16, `test_natural_arsenal_gate` 17, `test_natural_capital_war_gate` 31, `test_natural_travel_gate` 36, `test_natural_gear_source` 8, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60, `test_economy_db` 60, `test_legacy_cleanup` 8, `test_main_module_import` 5, `test_fresh_e2e` 52, `test_new_player_start` 50 PASS.
- **Limitler / dürüst notlar (aktivite katmanı, bölüm 36):** Haftalık Pazartesi çapası ve Pazar boşluğu `estimated`; asıl savaş zamanı `match_time_stage` ofsetleridir (client config'te `battle_time [3,9,13,14,17]` ayrı tablo olarak durur). Tek oyunculu sunucuda tek gerçek ittifak vardır; rakip ittifak/oyuncu uydurulmaz. `legion 2` gerçek 40 haftalık üye girişi gerektirir; tek üyeli ittifakta kilitlidir. `records`/`history` tek oyunculu gerçek işlemlerden oluşur; sahte NPC kayıt yoktur. Not: bu bölümde anlatılan "her imzalı legion bye" kuralı bölüm 37 ile güncellendi: yerel hesap savaşçı/yaresek atanmışsa artık solo savaş alanı açılır; bye yalnız yerel savaşçısı olmayan imzalı legion için geçerlidir. Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışıyor.

### 37) Triangle War — solo warzone harita katmanı (19 req + harita notify'ları) — 31.12.2026
- **Config (`tools/gen_triangle_war_config.py` → `tools/triangle_war_config.json`, 68.362 byte):** `map_buildings` artık 94 konum (merkez `id1 pos [70.5,0.0,68.5]` + 93 kamp binası); `edges` 126 kenarın tamamı BuildMeta varsayılanlarıyla `from`/`bidirect` içerir (ör. 1128 `from=1,to=128,distance=220,cost_food=5500,bidirect=1`, ortak varsayılan 60/1500); `speedup_items` 30 satır (`200101=60s .. 200506=86400s`, `speedup_items.py` gerçek client süreleri) eklendi. `buildings` 94 (merkez id1 `build_type=402/npc_id=1/capture_goal=30/extra_goal=50000/unlock_stage=4/fight_time=5`; kamplar 1/2/3: base 101 `build_type=401/unlock=1/fight_time=10`, core 103 `403/unlock=3`, 5 high capital `404/unlock=2/cap=10/appointment=1`, 9 capital `404/unlock=2/cap=3/appointment=1`, 6 port + 9 watchtower `405/unlock=2/cap=1`; 101/201/301 base `npc_id=0`), `npcs` 28 (group 1: 1001-1010 3.42M; group 2: 2001-2002 3.42M, 2003-2010 2.52M; group 3: 3001 3.42M, 3002-3003 2.52M; group 4: 4001 3.42M, 4002-4005 2.52M; her satır `soldier` 3×30000), `building_objects` 5, `map_camps` [1,2,3,5].
- **Warzone uçları (`tools/triangle_war.py`):** 19 req: `enter_warzone`, `map_info`, `del_watch`, `march_revive`, `march_move`, `quit_warzone`, `march_speedup`, `score_rank`, `appoint_lord`, `march_conscription`, `march_dismiss`, `march_rush`, `march_retreat`, `battle_speedup`, `apply_for_lord`, `get_building_battle_report`, `get_player_info_by_appoint`, `get_building_battle_report_detail`, `heartbeat`. Push'lar (`events.kind="push"`): `notify_triangle_war_mapobjs`, `marchs`, `mapobj_update`, `march_update`, `march_del`, `warzone_result`, `camp_update`, `player_enter`, `player_quit`, `player_food_update`, `player_init`, `information`, `player_stat_info_update`, `player_lord`; mail için `notify_new_mail_syn`; login init'te `warzone_result`/mail/info dahil bekleyen event'ler `init_pushes` ile iletilir. 6 cheat (`14033/14035/14036/14038/14039/14040`) doğalda generic `req_cheat_*` kapısıyla 3503; `WARZONE_CHEAT_NAMES` envanteri modülde. Legacy (non-natural) state'te 19 uç `_ORIG` legacy handler'larına delege edilir.
- **Solo eşleşme kuralı:** Fighting başlangıcında (`ensure_state`/`tick`) imzalı legionda yerel hesap `fights` veya `substitutes` içindeyse `is_bye=false`, `mode="warzone"`, `match_count=max(gerçek,15)` (client `GetMatchingNeedNumber() >= matching_need_number(15)` giriş şartı için estimated solo gevşetmesi; gerçek `fights/substitutes` değişmez), `warzone_starttime/endtime = fighting_start + match_time_stage[idx-1] (+3600)`. Yerel savaşçı yoksa eski config **bye** akışı korunur: `is_bye=true`, yalnız `match_bye_alliance_reward` postası (kişisel bye ödülü savaşçı olmayan hesaba verilmez; `triangle_war_matching_bye` audit `is_combatant=false`). `match_time_stage` dışındaki slotlar `match_battle_time=3600`.
- **Harita modeli:** 94 bina state'i (`aid`, `defense_begin_ms`, `first_captured`, `lord`, `is_monster`, `attacks`, `defenses`, `next_battle_ms`, `applications`). Base 101 baştan `aid=own_aid`, `defense_begin_ms=start_ms`, `first_captured=true`, `is_monster=false`. Diğer `npc_id>0` binalar `is_monster=true`, `aid=0`; **NPC savunucusu client formatında** `defenses=[{"uid":0,"march_id":<npc id>,"is_monster":true}]` + `monsters_list=[world_march_detail{id:<npc id>, soldier_map: 3×{id,star,count}, power:<npc power>, ...}]` olarak yayınlanır (client `TriangleWarBuildingDataBase.UpdateNpcMarchMap/UpdateDefData` ve `TriangleWarBuildingInfoWarItem.GetMapNpcCfg(marchId)` bu eşleşmeyi okur; `aid` alanı yalnız aid>0 iken yazılır, nötr binada 0 gönderilmez). `world_mapobj` alanları: `id`, `type=build_type (401..405)`, `point{x,y}`, nested `map_triangle_base/center/core/city/port`; `notify_triangle_war_mapobjs session` echo edilir. `map_info` yanıtı code0 + mapobjs (94) + marchs push'ları. NPC eşlemesi `rows[bid % len(rows)]` (deterministik, estimated).
- **Giriş / march'lar:** `enter_warzone` yalnız Fighting ve `[start,end)` içinde; savaşçı her zaman, yedek yalnız `start+substitute_battle_time(180s)` sonrası girebilir; `quit_warzone` sonrası 720s (`battle_quit_cooling_time`) cd. Kayıtlı her dolu formasyon için base 101'de `state=working(3)` march yaratılır (`formationid`, hero listesi `pos/id/lv/training_lv/star` — `training_lev` state'ten okunur, 3×{11200/21200/31200: 100000} asker, `base_power = player_power / dolu_formasyon_sayısı`, `power=base_power`, `origin_power=base_power`); en az 1 dolu formasyon şart. `enter_warzone` yanıtı `{starttime,endtime,chat_room_id,state,camp_map,player_map,food_info,self_stat,warzone_ts,main_chat_room_id}`; `camp_map` kendi ittifakı (aid, kid, abbr, aname, flag/bg, stat 200 = canlı skor, commanders) + `player_map uid_set`; push `player_enter/player_init/camp_update`. Tekrar giriş (reconnect) idempotenttir. `map_info {session}` mapobjs+marchs push'larını `end_flag=true` döner; `del_watch` code0.
- **Hareket / yakıt / hızlandırma:** `march_move {id,path}` hedefi `path[-1]`; ağda Dijkstra (`triangle_war_edge.from→to`, `bidirect=1` ise ters kenar; ağırlık `distance`); yol `march.path=[{dst:src,t:0},{dst:hop,t:ms}...]` (client `_CalculatePathInfo` ilk elemanı kaynak kabul edip ardışık dst'lerden yol kesimi üretir) ve yanıt `path=[src,...hedef]`. Süre `ceil(distance/troop_speed(11)*1000)` ms; `rush`/`retreat` hız çarpanı 1.5 (yol ms'leri `/1.5` ceil). Yakıt = yol `cost_food` toplamı; state `food {value,last_ts,recover 400/s,max 300000}`, ilk değer `default_res=100000`; her mutasyonda `player_food_update` push + audit. `march_rush {id,targetid}` ve `march_retreat {id,targetid}` (retreat hedefi yalnız sahip olunan bina) working march'ı taşır. `march_speedup {id,itemid,use_diamond}`: `speedup_items`'tan gerçek saniye (item envanterden 1 düşer, mobilization hızlandırma kancası `add_item` üzerinden çalışır; `endtime` ms döner); item yoksa `use_diamond=true` ile başlayan dakika başına 5 elmas (estimated, `spend(101)` + ledger); süre sıfıra inince varış aynı anda işlenir.
- **Aşama / bina kilidi / savaş:** `battle_stage_time=[180,1020,1200,1200]` kümülatif 180/1200/2400/3600s → stage1 hazırlık, 2 şehir, 3 core, 4 merkez; bina `unlock_stage <= stage` (base 1, capital/port/watchtower 2, core 3, merkez 4). Varışta hedef sahipse `working` + savunmaya eklenir (garrison); değilse `battling(4)` + `attacks` + `next_battle_ms = ts + fight_time*1000` (merkez 5s, dış binalar 10s; client config `fight_time`). Savaş anında saldıran march güçleri toplamı `NPC_gücü × SOLO_NPC_SCALE(0.15)` ile karşılaştırılır (estimated solo ölçek). **Kazanma:** bina `aid=own_aid`, `defense_begin_ms=ts`, `is_monster=false`, `first_captured=true`, ilk fetihte `extra_goal` (yalnız merkez 50000) `extra_score`'a eklenir; her saldıran march %10 asker kaybeder (ters sıradan, önce 31200 archer; estimated), `kills += NPC toplam asker (90000)`, `dead += kayıp`; her march için rapor (`atk_power` savaş öncesi güç, `atk_total/loss`, `def_*` NPC) + `information type=1 occupy {aid,bid}` + `camp_update` + `player_stat_info_update`. **Kaybetme:** her saldıran %60 kayıp (estimated), bina nötr/NPC kalır, `attacks` temizlenir, march `idle(1)` + `end_ms=ts+60000`, güç 0; 60s sonra `_wz_auto_revive` base 101'de tam askerle geri getirir. `march_revive {id}` idle march'ı hemen diriltir: `ceil(600 × kalan_saniye)` yakıt (`march_revive_cost`), base 101 + tam asker + savunmaya ekleme. `battle_speedup {bid}` `fight_speed_up_cost [101,5000]` elmas ile `next_battle_ms -= fight_speed_up_time(1s)`; süre dolunca savaşı anında çözer. `get_building_battle_report {bid}` yeni→eski rapor listesi; `get_building_battle_report_detail {bid,report_id}` proto `battle_report` struct'ını (`overview.result 1/2, battletype 7, randomseed=report_id, atk/def formations, hero_list, soldier formation`; NPC tarafı force=true ile görünür) döner.
- **Diğer uçlar:** `march_conscription {id,bid}` sahip olunan, saldırı altında olmayan binadaki working march'ın eksik askerini `ceil(eksik × 0.12)` yakıtla tamamlar (limit `soldier_num` toplamı 300000); `march_dismiss {id}` working march'ı haritadan siler (`march_del` + mapobj); `apply_for_lord {bid}` yalnız sahip olunan `appointment=1` binada idempotent başvuru kaydı; `appoint_lord {bid,uid}` R4+ ve üye doğrulaması ile `lord` atar (`mapobj_update` + `player_lord`); `get_player_info_by_appoint {uids}` gerçek üyeler için `{uid, food_value}` (yerel hesap güncel yakıt); `score_rank` `triangle_war_player` listesi (giriş yapmışsa; settled sonrası gerçek sıralama); `heartbeat {warzone_ts}`.
- **Skor / settlement / posta:** Skor client `GetScore` formülü: sahip olunan her bina için `capture_goal × floor((now_ms - defense_begin_ms)/1000)` + `extra_score` (base 101 30/s'den başlar). `player stat`: 100 exploit=skor, 101 kill, 102 dead, 103 assist=0, 104 son işlem zamanı; `alliance stat`: 200 ittifak skoru = aynı skor. Savaş alanı sonunda (`now>=end`, `ensure_state`/`tick`/offline): `final_score`, `final_exploit` (giriş yapılmadıysa 0), `alliance_rewards` rank1 + giriş yapıldıysa `personal_rewards` rank1 + `exploits_rewards` (group 1, corps_rank 1, `final_exploit` aralığına uyan satır) çiftleri tekrar item'larda toplanarak `Triangle War Reward` postasına yazılır (`triangle_war_reward, phase, legion, rank=1, score, exploit, entered, alliance_reward, personal_reward, exploit_reward`, 30 gün). Push: `warzone_result {player_settle, alliance_settle}`, `camp_update`, `notify_alliance_triangle_war_info`, `notify_new_mail_syn`. `player_settle`/`alliance_settle` settled olmadan 3503; settled sonrası gerçek listeler (ittifak `occupy_building` sorted sahip olunan tüm binalar, base 101 dahil). `like_mvp {legion,rank}` artık settled savaş alanında gerçek `player_list` sırasına göre çalışır (rank>len → 3503, tekrar idempotent, `mvp_likes` state + audit). Posta doğal `req_mail_receive` ile resources + `mail_reward` ledger (kaynak id'leri) ve backpack (item'lar) olarak toplanır; çift toplama engelli.
- **Arşiv / offline:** `_archive_cycle_locked` önce savaş alanını sonuçlandırır (rollover'da hiç girilmemiş olsa bile `_ensure_result_locked` sonrası `_wz_advance_locked` çağrılır), `history` kaydı: `mode="warzone"`, `bye=false`, `camps[0].score=final_score`, `starttime/endtime = savaş alanı penceresi`, giriş yapıldıysa `score_map=[{uid,values:[exploit]}]` ve `mvp={uid,aid,name,image,upload_image:""}`; giriş yapılmadıysa score_map/mvp yok. Sonra reset (`warzone=None`). Bye akışı eski formatta (`bye=true`, `mode="bye"`). Giriş yapmadan geçen hafta: `final_score=108000` (base 30/s×3600), `exploit=0`, yalnız rank1 ittifak ödülü 7 çiftlik posta; giriş yapmış ama savaş alanı kapanmadan çıkmış/offline kalmış hesap: hareket eden march'ların varış/savaşları sırayla çözülür (NPC %15), sonra settlement. `init_pushes` bekleyen `warzone_result`/mail/camp push'larını info push ile birlikte iletir.
- **Test (`tools/test_natural_triangle_war.py`):** **130** check PASS — config 94 konum/126 `from`+`bidirect` kenar/30 speedup + warzone sabitleri; tüm eski 22 activity uç senaryoları korunur; Fighting öncesi solo savaş alanı state'i (3 dolu formasyondan 3 working march, base 101 sahipli, 94 bina, audit, bye mail yok, bye audit yok, `match_count=15`); `show_info` wire (is_bye false, score0, commander); savaş alanı başlamadan 3503 kontrolleri; `enter_warzone` yanıtı wire decode (camp_map/player_map/food/self_stat/warzone_ts) + push'lar + tekrar idempotent; `map_info session7` 94 mapobj (NPC defenses + monsters_list + soldier_map 3×30000, 108 NPC 3001 3.42M, merkez 1002) ve 3 march; del_watch/heartbeat/score_rank/player_info; stage1 kilitli hareket 3503; stage2 `march_move` 101→108 (path `[101,108]`, state 2, yakıt 174000, push'lar, audit, path[0] kaynak `{dst:101,t:0}`); item ile `march_speedup` (200101 60s, anında varış, state 4, attacks, next_battle +10s); `battle_speedup` 5000 elmas/-1s + yetersiz elmas 51 + saldırı yok 3503; heartbeat savaşı çözmesi (108 owned, defense_begin, archer 70000, güç 270000/300000 oranı, kills 90000, dead 30000, 5 push sırası, information id1/camp/stat, audit); `get_building_battle_report` ve `_detail` struct round-trip (overview.result 1, battletype 7, randomseed, atk self power/hero/soldier, def NPC power 513000; yanlış bid 3503, boş rapor []); conscription (eksik 30000 → 3600 yakıt, tam asker + güç, push/audit; dolu/yanlış bina 3503); apply_for_lord/appoint_lord (self, non-member 3503, rank3 1508, base 3503, idempotent başvuru, mapobj lord + player_lord push); dismiss march 3 (march_del+mapobj, sonraki map_info 2 march); stage3 `march_rush` 101→102 (6 kenar, 450 mesafe, 10500 yakıt, `/1.5` süre, path, 3 push, audit) → varış state 4 → 102 core savaşı (NPC 2003 2.52M×0.15=378000, owned, defense{2}, kills 180000, dead 60000, information id2, skor, rapor 2); `march_retreat` 102→108 (owned hedef, garrison varış, defenses {1,2}, kills değişmez, 109 hedef 3503); stage4 zayıf march1 (test fixture 3 asker) 108→103 savaşı kaybı (NPC 4004 378000, %60 kayıp, idle +60s, building nötr, defense NPC korunur, rapor 3 win false, dead 60002) → 60s otomatik revive (base 101, tam asker, güç, defense{1}, push+audit); zayıf march2 108→104 kaybı → 20s sonra manuel revive (`ceil(600×39.274)=23565` yakıt, `march_revive` push+audit); iki tam march ile merkez id1'e hareket (9 kenar, 790 mesafe, 19000 yakıt, aynı varış) → merkez savaşı (fight_time 5s, NPC 1002 3.42M×0.15=513000, extra_goal 50000, defenses {1,2}, iki march da archer 70000, kills 270000, dead 120004, skor 178346, information id3, raporlar [6,5] en yeni önce, detail 6 round-trip); quit_warzone (720 cd, player_quit push, audit; cd içinde giriş 3503, hareket 3503) → cd sonrası re-enter (push'lar, food cap 300000, camp stat canlı skor, map_info owned durum); savaş alanı sonu +5s: settled `final_score=267503` (base 108000 + 108 10203 + 102 70560 + merkez 28740 + extra 50000), rank1 birleşik posta 15 çift (119×21000, 100003×26, 500220×15, 200303×40, 700050×3…), `warzone_result`/camp/info/mail push'ları, `show_info`, `score_rank`, `player_settle`/`alliance_settle` wire decode (occupy [1,101,102,108], legion2 3503), `like_mvp` rank1 OK + idempotent + rank2 3503, bitiş sonrası 3503'ler, posta toplama (kaynak + ledger + backpack + çift toplama yok); Pazar kapalı; Pazartesi rollover history index1 (bye false, mode warzone, skor 267503, warzone penceresi, mvp self, score_map) + reset + audit + formasyon kalıcı; restart kalıcılığı (audit matching_result1/warzone_settle1, bye0, mail); ayrı state offline dispatchesiz bye (srv3) ve offline savaşçı savaş alanı catch-up (srv5: hiç girmemiş, skor 108000, exploit 0, yalnız ittifak postası, score_map/mvp yok, boş player_settle, occupy [101]); legacy 22 activity + 19 warzone delegasyonu; gerçek TCP: heartbeats, `enter_warzone`, `map_info` push'ları, `march_move` 101→108, varış state4, restart + offline catch-up (108 savaşı çözülür, skor 118173, exploit tier 90000-119999 → 119×17400, settle listeleri/audit/mail), show_info/settle sorguları. Tüm response/push'lar gerçek sproto şemalarıyla encode/decode edilir.
- **Regresyon:** `test_natural_triangle_war` 130; `smoke_handlers.py` 2086/2086 (legacy) ve `--natural` 2086/2086; `audit_natural_freebies.py` exit 0; 28 `test_natural_*.py` tamamı PASS (not: `test_natural_truck_escort` 122, `test_natural_fort_war` 71, `test_natural_arena_slg` 60, `test_natural_arena_slg_season` 23, `test_natural_lords_equipment` 51, `test_natural_brawl_war` 145, `test_natural_mobilization` 102, `test_natural_fortune_card` 60, `test_natural_polar_expedition` 70, `test_natural_firecrystal_week` 48, `test_natural_firecrystal_leak` 45, `test_natural_guards` 73, `test_natural_early_game` 94, `test_natural_midgame` 23, `test_natural_guide` 42, `test_natural_snow_guide` 37, `test_natural_unlock_module` 51, `test_natural_refine_science` 51, `test_natural_spar_laboratory` 47, `test_natural_spar_purify` 60); diğer tüm `test_*.py` (71 dosya) PASS; `test_economy_db` 60, `test_legacy_cleanup` 8, `test_main_module_import` 5, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_arena` 60.
- **Limitler / dürüst notlar:** Tek oyunculu sunucuda rakip ittifak/oyuncu yoktur; NPC korumalı solo savaş alanı `SOLO_NPC_SCALE=0.15`, kazanma kaybı %10 / yenilgi kaybı %60, `match_count=max(gerçek,15)` gevşetmesi, NPC eşleme `bid % len(rows)`, base 101'in baştan sahipli ve 30/s skor üretmesi, merkez `fight_time=5` dışı 10s, item yoksa elmas hızlandırmanın başlayan dakika başına 5 elmas olması ve `apply_for_lord` sonrası tek üyeli ittifakta otomatik atama yapılmaması `estimated`/solo uyarlamalardır. `warzone` savaşlarında rakip saldırısı, bina geri alma/kuşatma, çok ittifaklı 3 kamp sıralaması ve gerçek 15 kişilik eşleşme yoktur; bu nedenle `alliance_rewards` yalnız rank1, `personal_rewards` yalnız rank1, `exploits_rewards` yalnız `group_id=1/corps_rank=1` satırlarından seçilir (diğer satırlar config'te durur). 6 cheat ucu doğalda generic kapıyla 3503 döner. Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışıyor; bu turdaki triangle warzone katmanı diskte/repoda olup bir sonraki restart'ta yüklenir; canlı state ve cihaz oturumuna dokunulmadı.
- **Push:** `c98370c` — Triangle War solo warzone map layer (31.12.2026).

### 38) Frostfire Mine / Frostfire War (MineWar, activity 2417001) — 31.12.2026
- **Config (`tools/gen_frostfire_war_config.py` → `tools/frostfire_war_config.json`, 25.475 byte):** client v1.35.46 `frostfire_war_*` (16 tablo), `mine_war_*` (6), `activity_prefab[2417001]`, `systemconfig.world_march`, `systemconfig_client.mine_war`, `world_common_def`, `errcode`, `expert_config` (Kathy 7009) ve `speedup_items` verisinden üretildi. `meta`: activity_id 2417001, activity_type 2417, duration `[86400, 0]`, `schedule_estimated=true`. `config` (`frostfire_war_config[1]`): `stove_lv=16`, `battle_prepare_time=180`, `battle_keep_time=1620` (toplam 30 dk), `match_offset_time=600`, `match_wait_time=0`, `box_unlock_time=1380` (Smelter T+23:00), `super_res_omen=10`, `vein_refresh_time=[590,650,710,1190,1250,1310]` (Outburst markları; gerçek spawn +10s → T+600/660/720/1200/1260/1320), `drop_duration=240`, `hero_injured_time=300`, `soldier_injured_time=20`, `relocation_initial_cd=240`, `relocation_free_cd=360`, `relocation_free_max_count=1`, `relocation_max_num=5`, `move_cost_item=[1,2,3,4,5]`, `march_counter_limit=[10,1,11,1]`, `march_speed_extra_percent=1`, `march_pick_speed_extra_percent=4`, `activity_interval_time=7`, `warzone_player_num_base=300`. `times`: 7 günlük UTC slot `[2,5,11,14,16,18,21]`; her slot `apply=T-600`, `match=T`, `end=T+1800` (slot1 6600/7200/9000, slot7 75000/75600/77400). `resources`: 4 satır — 1300001/2/3 (guard 7210013/14/15, hız 8/16/32, `threshold_value` 3000/5000/9000, `res_count` 8640/17280/34560, `dead_drop` 4000/5000/6000) + 1300004 (Vein Outburst, hız 200, 4000, guard 0). `monsters`: 15 satır — 12 Mine Patrol (7210001..12, lv1/lv2, XP drop 75/150, `recommendPower` 315.000..106.920.000, asker 1244001..1244012) + 3 Mine Guard (7210013/14/15, 315.000/1.950.000/18.810.000, drop 0). `skills`: 10 satır (slot 1..5, iki dal); etkiler `[1080,60]` (GetResByMin 60/dk), `[1500]` (GetResByKillMonster), `[12000]` (BattleSoldierCapacity), `[25]` (BattleMarchSpeed %25), `[5000,60]` ×2 (Tier3 success/fail), `[15]` (OccupyGetResSpeed), `[30]` (HeroReviveReduceTime), `[60,66,300,60]` ve `[60,50,300]` (Tier5 aktif); `skill_slots` eşikleri `[200,500,900,1500,2300]`. `gather_tasks`: 6 satır (10.000/25.000/40.000/75.000/100.000/150.000; ilk 3 varsayılan 200303×4 + 100013×240 + 100023×240 + 100033×48 + 100043×12; 4. satır 600025×10 + 200303×4 + 100013/100023×320 + 100033×64; 5-6 600025×10 + 200303×6 + 100013/100023×320 + 100033×64). `gather_ranks`: 40 satır, 4 `warzone_day` bandı `[1,84]/[85,196]/[197,280]/[281,9999999]` × 10 sıra aralığı; örn. gün 1-84 rank1 `303133×1, 600024×80, 600025×50, 101×4000, 100102×150`, son bant rank 201-500 `600024×12, 600025×12, 700050×1, 101×600, 100102×75`. `occupation_ranks`: 10 sıra `[100000,80000,60000,55000,50000,40000,35000,30000,25000,20000]`. `fixed_objects`: tek Smelter `(115,115)` 9×9 tip 303, `occupy_rewards` yukarıdaki 10 değer. `objects`: 301 2×2 aoi1×1, 302 4×4, 303 9×9, 304/305 1×1. `notices` 12, `result_details` 8, `rules` 10, `teach` 8; `world_common`: mapobj 1/301..305, march tipleri 801 pickup, 802 atk_monster, 803 collect, 804 atk_center, 805 burst_collect (+806..808 recon), `march_counter_classify` 10/11; `errors`: 31 `err_frostfire_war_*` kodu (stove 10727, enter_match_fail 10716, warzone_entered 10724, slot_locked 10741, skill_cd 10745, had_gotten 10746, score_not_enough 10748, map_target_not_ready 11004 vb.). `system`: harita 240×240, yasak bölge `[109,109,129,129]`, başlangıç şehri `(200,200)`, `world_march` (`atk_time=5`, `default_troop_limit=500`, `march_max=6`), 12 formasyon prefab kilidi, 30 speedup item (`200101=60s .. 200506=86400s`).
- **Modül (`tools/frostfire_war.py`):** 23 req + 3 cheat (`req_cheat_create_frostfire_warzone 1297`, `req_cheat_frostfire_add_skill_point 1298`, `req_cheat_refresh_burst_res 1299`; doğalda 3503) ve 24 notify şeması. Non-natural state önceki handler'lara (`_ORIG`, generic `features_more`) delege eder; doğalda Fırın <16 tüm uçlarda 10727 döner, state/audit/event oluşmaz. `mock_server.py`: import, `make_init_pushes` içinde `frostfire_pushes` ve tick zinciri. Init push `notify_frostfire_war_player_init` yalnız doğal + Fırın ≥16 + etkinlik gününde eklenir; taze Fırın 1 hesabı 56 push'ta kalır. Garden testi Fırın 19'da Frostfire push'u için 58→59 güncellendi.
- **Çizelge / etkinlik günü (estimated):** `activity_interval_time=7` sunucu açılış gününe (data.created UTC gece yarısı) çapalı 7 günlük döngü olarak uygulanır (gün 0, 7, 14 ... etkinlik günü; resmi rehberlerin iki haftalık tarifinden farklı olabilir, config değeri esastır). Etkinlik gününde 7 slot: başvuru `apply_ts=T-600` anına kadar açıktır; `time_apply_index` henüz başvurusu açılmamış ilk slotu verir; yalnız `index >= time_apply_index` ve `now < apply_ts` olan slotlara başvurulur/değiştirilir (aksi 10723; geçersiz index 10721; gün dışı 10725). Bir kez savaş alanı oluşturulduysa veya girildiyse aynı gün başka slota başvuru 10724 (`warzone_entered`; günde 1 savaş). `enter_warzone`: kayıt yoksa 10720, `T` öncesi 10717, `[T,T+1800)` dışında/kaçırılan slotta 10716 (`enter_match_fail` → `rejected_index`, player_init state 4), savaş alanı aktifken tekrar giriş (rejoin) idempotenttir; `exit_warzone` haritadan çıkarır (state 0) fakat savaş alanı simülasyonu devam eder, tekrar girilebilir. `[T, T+180]` hazırlık: aksiyonlar `10718 battle_preparing`; `[T+180, T+1800)` serbest; Smelter `T+1380`'de açılır.
- **Harita (tek oyunculu, deterministik, estimated yerleşim):** 240×240; Smelter `(115,115)` 9×9, yasak bölge `[109..129]^2` dışında kalır. 36 damar (18×1300001 dış halka, 12×1300002 orta, 6×1300003 iç), 36 Mine Patrol (12 satırın 3 kopyası; 18 lv1 + 18 lv2, toplam 4050 XP → 2300 tavanına yeter), 6 Outburst noktası rezerve edilir; çakışma/kenar/yasak bölge kontrolü deterministik golden-angle + fallback ile yapılır. Tüm nesneler `world_mapobj` wire formatında (`map_city`, `map_frostfire_resource/burst_res/center/monster/sub_res`) yayınlanır. `map_info {session}` → `notify_frostfire_war_mapobjs {session,datalist,end_flag:true}` + `notify_frostfire_war_marchs {session,datalist,end_flag:true,dellist:[]}` (session echo). Yeni/ değişen nesneler `mapobj_add/update/del` push'larıyla gider; `point` koordinat anahtarıdır.
- **Şehir / yeniden konumlandırma:** Başlangıç `(200,200)`; hedef 2×2 şehir dikdörtgeni sınır içinde, yasak bölge dışında, Smelter/damar/patrol/outburst/drop/rezerve Outburst alanlarıyla çakışmamalı ve mevcut konumdan farklı olmalı (aksi 3503). `relocation_initial_cd=240s`: ilk ücretsiz taşınma `T+240`'ta açılır (`next_calc_ts`; `enter` T+300'de count 1). Ücretsiz taşınma `free_next_ts=now+relocation_free_cd(360)` yapar, push `notify_frostfire_war_move_city_free {count:0,next_calc_ts}`; süre dolunca tick `count:1,next_calc_ts:0` push eder ve `move_num=0` sıfırlar. Ücretsiz yokken ücretli taşınma `move_cost_item[move_num]` (1,2,3,4,5) adet `610104` Advanced Teleporter tüketir (yetersizse 51); `move_num>=5` iken 10711. Eski şehir `mapobj_del type1` + yeni şehir `mapobj_add` push edilir; audit + ledger/item kaydı.
- **March'lar (5 tip):** 801 pickup (formasyonsuz, ayrı sayaç limit 1, hedef 305 sub_res; varışta `count` kadar tag3 Pick, drop silinir, squad hemen döner), 802 atk_monster (hedef 304, `extra.monsterid` eşleşmeli; hedef ölüyse 11004), 803 collect/guard (hedef 301; damar korumalıysa `monster_id` NPC'siyle savaş, kazanınca `monster_dead=true`, 4 adet `dead_drop/4` (kalan artık ilkine) pickup yığını `drop_duration=240s` boyunca spawn edilir ve march 8/16/32/s hızla çalışmaya başlar; korumasız/boş damar doğrudan işgal edilir), 804 atk_center (Smelter; `T+1380` öncesi 11004; boşsa işgal, `center_rank` skoru `held_s*1000`), 805 burst_collect (hedef 302; gerçek spawn öncesi 11004, 200/s, 4000 rezerv; tükenince nesne silinir). Genel kuyruk limiti `world_march.march_max=6`, Smelter limiti 1, pickup limiti 1; pickup genel kuyruktan bağımsızdır. Formasyon `formation_build` → `formation {id, soldier:[{id,count,minor_wound:0}], hero_id:[{k,v}]}`; kahraman sahipliği + yaralı olmama (10722) + başka aktif march'ta kullanılmama (3503), asker id formatı (tip 1..3, tier 1..12, lvl 00), toplam asker ≤ `default_troop_limit(500) + skill3(12000)` (aşım 3503). `formation_update` push'u march başlarken dolu, eve dönüşte boş formation yayınlar; `formation_map` enter yanıtında aktif march formasyonlarıdır. Hız: `4.0*(1+march_speed_extra_percent/100)` (pickup için `march_pick_speed_extra_percent`; skill 4 +%25, sadece savaş march'ları; taban 4.0 aynı config alanını kullanan Brawl War konvansiyonundan estimated). `march_speedup`: speedup item (30 gerçek süre; 1 adet tüketir) veya `use_diamond=true` ile başlayan dakika başına 5 elmas (ledger `frostfire_war_march_speedup`); yeni `endtime=max(now, end-süre)` döner; süre sıfıra inerse varış aynı istekte işlenir. `march_recall`: hareket halindeki march'ı `max(2, geçen_süre)` içinde geri döndürür; çalışan march'ı durdurur (damar/burst: biriken tag1 banklanır, kalan kaynak damara yazılır; Smelter: süre `center_hold`'a eklenir, nesne boşaltılır). `march_off_work` yalnız working march'ta çalışır (aksi 3503). `march_detail_4_player_situation {owner,id}` kendi march'ı için `world_march_detail` (hero_map, soldier_map, state, power, troop_limit) + `buff_map` döner; yok/yabancı 11001. `search_monster` şehre en yakın canlı patrol noktasını döner (yoksa 11001).
- **Savaş / skor / yetenekler:** Savaşlar deterministik güç karşılaştırmasıdır: formasyon asker gücü (`live_state._SOLDIER_TIER_POWER[tier] × count`) + konuşlu kahramanlar (`lev*1200 + star*10000`), skill 9 aktifse ×1.66, Kathy 70091 code46 bonusu (örn. lv2 +%10) eklenir; NPC `recommendPower` ile karşılaştırılır. Kaybeden march'ın kahramanları `hero_injured_time=300s` boyunca yaralanır (skill 8 varsa %30 azalır → 210s), `notify_frostfire_hero_injured {hero_injured pair_int_int}` push edilir, savaşan march eve döner; askerler ölmez. Patrol galibiyeti `dropid` kadar Frostfire XP verir (Kathy 70092 code45/10506 bonusu: lv başına +%50, örn. lv3 75→188), `skill_point` ve `notify_frostfire_skill_point_update` güncellenir; skill 2 öğrenildiyse +1500 tag6. `score` tag'leri (`MineWarDefine.ScoreTag`): 1 Collect (damar/burst banklanan), 2 Skill (rezerve, 0), 3 Pick (pickup), 4 CenterRank (settlement Smelter ödülü 100000), 5 SillProduceScore (skill 1, öğrenildiği andan itibaren 60/dk), 6 SkillAtkNPcScore (skill 2, patrol başına 1500), 7 SkillOccupySuccessScore (skill 5: başarılı damar işgali +5000, config 60s cooldown), 8 SkillOccupyFailedScore (skill 6: başarısız guard saldırısı +5000, 60s cooldown), 9 ExpertTimedReward (Kathy 70094 code49, 500×seviye/dk). Tag 5/6/7/8/9 tek oyunculu uyarlaması `estimated`; tag 5/6 dal seçimi nedeniyle aynı gün birlikte açılmaz. Çalışan collect march'ın birikimi banklanmadan önce `DoingOrichalcos` olarak `self_score_rank`/`score_rank` toplamına girer; `resource_info {point}` damar/burst için `res_count, collect_begin_time, collect_speed, collect_finish_time, collect_speed_add:0` döner (çalışan march'ta kalan = rezerv − hız×geçen süre). `learn_skill {skillid}` eşik (`skill_slots[slot-1].point`) altındaysa 10741, slot doluysa 10742; XP harcanmaz, gün sonunda sıfırlanır. `use_skill {slot}` yalnız slot 5 (id 9/10), savaş alanında ve hazırlık sonrası; cd 300s (10745), diğer slotlar 10743, öğrenilmemişse 10744; skill 9 60s boyunca güç +%66; skill 10 60s boyunca toplayıcılara +%50 hız verir, çalışan march'ların `collect_speed/sit_begin_time` değerlerini anında yeniden tabanlar (`self_march_update` push). Skill 7 +%15 toplama hızı, skill 3 +12000 asker kapasitesi, skill 4 +%25 savaş march hızı, skill 8 %30 yaralanma süresi azaltımı, skill 1/2/5/6 yukarıdaki skor tetikleyicileri.
- **Outburst / drop / Smelter:** `vein_refresh_time` marklarında (T+590,650,710,1190,1250,1310) `notify_frostfire_war_mapobj_add` ile `create_time=mark` olan burst nesnesi eklenir; gerçek spawn `mark+super_res_omen(10)` (client `GetRealCreateTime`), ömür `spawn+drop_duration(240)`. Boş kalan burst süre sonunda `mapobj_del type302` ile silinir; işgal edilip tükenen burst de silinir. Guard ölümünde 4 pickup yığını `create_time=varış`, `expire=varış+240`; süre sonunda `mapobj_del type305`. Smelter `center_rank` yanıtı `{rank:[{uid,score,rank}], on_chair:{uid,begin_time}, self:{uid,score,rank}}`; gerçek katılımcı yalnız yerel hesap olduğundan sıra listesi kendi uid'sini içerir (0s'de sıra 0). İşten çekme/recall'da `center_hold.seconds` birikir; `center_rank` sonraki çağrılarda bu süreyi de sayar.
- **Settlement / posta / gün devri:** `now >= end` (T+1800) olduğunda `ensure_state`/`tick` savaş alanını sonuçlandırır: çalışan tüm collect march'ları banklanır, Smelter'daki son oturum süresi `center_hold`'a eklenir, `center_score=total_held_s*1000`; `held>0` ise rank 1 ve `occupation_ranks[0].rewards=100000` tag4'e yazılır. `self_value` = tüm banklanmış tag'lerin toplamı; `rank=1` (self_value>0); `rank_data=[{uid,value,score_info:9 çift, expert_info?}]`, `center_rank_data` aynı hücrenin `value=center_score` hali, `self_center_rank/value`, `self_type_value` (tam 9 tag), `self_expert_info` (Kathy açıksa `{id:7009,lv,skills:[{k,v}]}`). `notify_frostfire_war_warzone_result` push edilir; `history` kaydı (`enter_ts, warzone_no, rank, self_value, rank_data, type_value, center_rank, center_value, ts`; en fazla 50, `player_record` yeni→eski döner). Posta: (1) `frostfire_war_gather_rank` güncel `warzone_day` (server açılış günü) ve rank satırından `Frostfire Mine Rank Rewards` (second_type 122; gün 1-84 rank1: 303133×1, 600024×80, 600025×50, 101×4000, 100102×150), (2) Kathy 70093/70094 code48 eşiği (200000) aşıldıysa `Kathy's Frostfire Mine Bonus` (second_type 373; lv4/10: 600024×24 + 600025×100). Gather task ödülleri savaş sonunda hâlâ event panelinden `get_collect_reward {idx}` ile alınabilir (skor `fw.score` = settlement toplamı; yetersiz 10748, geçersiz 10747, alınmış 10746; `experts._grant_pairs` kaynak/ledger+backpack, `notify_backpack_update`/`notify_resource_update`, `gotten[idx]=true`). Gün sonunda (ertesi UTC 00:00 rollover, `ensure_state`) önce tamamlanıp alınmamış görevler tek birleşik `Frostfire Mine Gathering Rewards` postasına (second_type 123) yazılır; ardından signup/entered/score/gotten/skill_point/skill_slots/skill1_learn_ts/hero_injured/warzone/last_result sıfırlanır, history ve formation_prefabs korunur. Yeni gün etkinlik günüyse ve Fırın ≥16 ise `notify_frostfire_war_player_init` push edilir. Savaş alanı sonucu aynı gün içinde offline kalınıp sonradan girilirse mail + `warzone_result` event'leri tick ile flush edilir; eski güne rollover'da `warzone_result` push edilmez yalnız posta/history işlenir. Posta `req_mail_receive` doğal yönlendirmesi kaynak id'lerini (101 vb.) resources+`mail_reward` ledger'a, item'ları backpack'e yazar; çift toplama engelli. `mail_cover` second_type alanını korur (`features._mail_cover` güncellendi); kalıcı event verisinde bytes yoktur (mail cover `param` alanı gönderilmez).
- **Yardımcı uçlar:** `set_prefab {prefab:{id 1..12, prefab:{hero_id,soldier,formation_name,formation_rate}}}` sahip olunan kahraman/geçerli asker doğrulamasıyla kaydeder, `player_init.formation_prefab` 12 giriş (boşlar dahil) döner. `building_send_map_expression {point,expression_id}` ve `march_send_map_expression {id,expression_id}` `map_expression {expression_id,expression_time}` alanını update push'una ekler; bilinmeyen nokta 11001. `del_watch` code0. `player_num` gerçek katılımcı sayısı 1 (sahte oyuncu yok). `player_record` geçmiş savaşları döner. Cheat uçları doğalda 3503, non-natural'da 0.
- **Test (`tools/test_natural_frostfire_war.py`):** **162** check PASS — config tüm tablo sayıları/örnek değerler/error kodları/harita sabitleri; slot ofsetleri, `timeApplyIndex` sınırı, 7 günlük etkinlik günü; taze Fırın1 56 push + 23 uç 10727 + state/audit yok, 3 cheat 3503; legacy delegasyon; Fırın30 etkinlik dışı push yok/state yok, etkinlik günü init push wire decode (12 prefab, 6 görev); başvuru 10721/10723/geçersiz gün 10725, slot değiştirme, 01:50 kilit; giriş 10720/10717/10716+Rejected state 4 ve sonraki slota başvuru; giriş yanıtı tam wire decode + push'lar + rejoin + 10724 tek savaş kuralı; exit/re-enter; hazırlık 10718; `map_info session7` 74 nesne (1 şehir, 1 Smelter, 36 damar 18/12/6, 36 patrol 18+18; yasak bölge dışı, benzersiz, canlı); taşınma (yasak/Smelter/sınır/aynı hücre 3503; ücretli 1→2 item; T+240 ücretsiz push; ücretsiz tüketimi; sonraki ücretli 1; limit 10711; 360s sonra sıfırlama; T+300 girişte count1); march doğrulamaları (tip 999 11002, boş nokta 11001, formasyonsuz 3503, 501 asker 3503, geçersiz asker/kahraman 3503, aynı kahraman 3503); 802 patrol wire + güç; varış XP 75 + push'lar + dönüş; detail yapısı; search_monster; eve dönüş; 3 patrol → 225 XP; 10741/learn skill2/10742/3503; skill2 kill +1500 tag6; 3 kill → 525 XP, skill3 +12000 kapasite (12500); slot5 10744, pasif slot 10743; 12500 formasyonla lv2 patrol (1.95M) +150 XP/tag6; 12501→3503; speedup item 200101 doğru endtime/item tüketimi; yanlış item 51; elmas speedup (dakika başına 5, ledger, anında varış); off_work hareket halinde 3503; recall hareket halinde; eve dönüş; kayıp savaş (kahraman 300s yaralı, push, 10722, süre sonra tekrar march); skill8 210s; skill6 başarısız işgal +5000 tag8 ve 60s cooldown; damar işgali (4 drop toplam 4000, 240s ömür, çalışma 8/s, tag7 +5000, resource_info, doing skor, pickup 801 formasyonsuz + limit 1 + tag3, off_work banklama/remaining, yeniden işgal, 60s sonra ikinci tag7, recall +160 bank, tükenme 7832 tag1 + nesne silme, 3 eski drop expiry + 4 yeni drop kalması); Outburst (6 mark, +10 spawn, create_time, erken 11004, 805 200/s 4000, tükenme tag1 4000 + del, boş expiry del, expired 11001); Smelter (T+1379 11004, T+1381 march, ikinci 3503, varış işgal, center_rank 0→60000, recall 60s bank, ikinci işgal, bitişte toplam süre×1000, 100000 tag4, warzone_result wire/score_info 9, history, rank maili ve mail_receive yönlendirmesi, görev talepleri 10747/0/10746/10748, gün rollover birleşik görev postası + reset + prefab/history korunumu); Kathy (70092 lv3 XP 188, 70093/94 bonus, 70091 +%10 güç; 5 dal öğrenme, tag9 5000/dk, tag5 60/dk, skill9 aktif güç ×1.60 ve 60s sonra düşüş + cd 10745, 200k üstü settlement Kathy postası, expert_info, gün sonu 6 görev birleşik postası); skill10 ile çalışan damar hızı 10→14 anında re-base; skill4 +%25 hız; set_prefab + player_init; harita ifadeleri; gerçek state dosyası + SQLite/JSON reload ile offline catch-up (damar tamamen 8640 toplandı, settled, rank maili, player_init 8640, event flush, görev 10748, gün7 yeni döngü); gerçek TCP login (init push + player_record). Tüm response ve push'lar gerçek sproto şemalarıyla encode/decode edilir.
- **Regresyon:** `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py` exit 0 (Frostfire mutasyonu yok); 29 `test_natural_*.py` tamamı PASS (Frostfire 162, Triangle 130, Brawl 145, Truck 122, Mobilization 102, Early 94, Guards 73, Fort 71, Polar 70, Arena SLG 60, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Spar Lab 47, Firecrystal Week 48, Leak 45, Guide 42, Snow 37, Travel 36, Capital 31, Arena Unlock 30, Duel 27, Arena SLG Season 23, Midgame 23, Arsenal 17, Showdown 16, Gear 8, Unlock 51); `test_garden_activity` 34 (58→59 push güncellendi), `test_fresh_e2e` 52, `test_new_player_start` 50, `test_main_module_import` 5 PASS. Legacy `test_client.py` geniş test paketindeki önceden var olan stale beklentiler bu turda değiştirilmedi.
- **Limitler / dürüst notlar:** Etkinlik günü 7 günlük çapa (activity_interval_time=7), harita damar/patrol yerleşimi, taban march hızı 4.0 hücre/s, Smelter/güç formülü, skill 5/6 işgal başarı/başarısızlık tetikleyicileri, hasar gücünün NPC `recommendPower` ile deterministik karşılaştırılması ve skill/kathy yüzdelerinin bazı yorumları `estimated`'tir (kod içinde ve config meta notlarında işaretli). Tek oyunculu state'te rakip Chief yoktur; sıralamalar yalnız gerçek yerel hesabı listeler, sahte oyuncu/NPC Chief üretilmez. PvP damar işgali, gerçek 300 kişilik eşleşme, 10 sıralı Smelter rekabeti, diğer oyuncuların damarlarını alma ve gerçek zamanlı rakip march'ları yoktur; bu nedenle skill 5/6 yalnız yerel başarı/başarısızlık olaylarında 60s cooldown ile çalışır. Kathy 70092'nin ikinci buffı (code47) toplama hızına +%6×seviye olarak, 70091 code46 savaş gücüne +%5×seviye olarak yorumlandı; 70093/70094 200.000 eşiği ve 600024/600025 postası config `sp_buffs` değerlerinden okunur. `request_log`/audit/ledger tüm önemli işlemlerde çalışır; mail gövdeleri düz başlık/içerikledir (mail şablon id'leri second_type 122/123/373 olarak korunur). Canlı 30101 süreci (PID 16332) 14:01 koduyla çalışmaya devam ediyor; Frostfire modülü diskte/repoda olup bir sonraki güvenli restart'ta yüklenir, canlı state ve cihaz oturumuna dokunulmadı. Android doğal Fırın 1 E2E ve Showdown `AllianceWarActivityView.UpdateRank` yeniden doğrulaması hâlâ bekliyor. Bu bölümdeki model `estimated` uyarlamalarla tam oynanabilir; kalan büyük aileler (bölüm 39 sonrası) Arena SLG cross-server (`arena_type=4`), küçük etkinlik aileleri, araştırma tabanlı `troop_limit` ve tam `battle_report` yaygınlaştırmasıdır.

- **Push:** `d039f66` — Frostfire Mine / Frostfire War (MineWar 2417001) tam modül + config + test 162 (31.12.2026).

### 39) SLG 3 League / 3-Team Champion (activity 2980001, tip 2980) — 31.12.2026
- **Config (`tools/gen_slg3_league_config.py` → `tools/slg3_league_config.json`, 80.706 byte):** client v1.35.46 `slg_3_league_*` (11 tablo), `slg3_team_champ_process`, `activity_prefab[2980001]`, `systemconfig.world_march` ve `game_proto_errcode` verisinden üretildi. `meta`: activity_id 2980001, activity_type 2980, duration `[86400,172800,86400,86400,126000,133200]` = 8 gün (1g preview + 2g başvuru + 1g eleme + 1g nakavt + 35s final + 37s gösterim), `cycle_seconds=691200`; `config` 50 alan: `level_require=30`, `qualifiers_start=43200`, `qualifiers_coolown=3600`, `qualifiers_max_round=10`, `qualifiers_defeat_times=3`, `qualifiers_battle_points=[0.0015,0.001,500000]`, `battle_settlement_waiting_time=900`, `battle_settlement_match_show_time=300`, `pre_war_deadline=60`, `eliminations_timeline=[36000,57600,79200]`, `finals_timeline=[39600,82800,126000]`, `declaration_cd=300`, `hero_soldier_num=100000`, `like_num=3`/`like_reward=[100003,1]`, `bet_item=700101`/`bet_mininum=1`/`bet_max=200`/`bet_limit=5`/`bet_interval=300`/`bet_close_waiting_time=46800`/`eliminations_bet_odds=2`/`finals_bet_odds=2`/`loss_return_rate=100`, mail id 10340..10393. `match_plan`: 63 maç — stage 4 nakavt 8 grup × 7 (id 1..56; seed eşleşmeleri `[1,s1]`–`[1,s2]`), stage 5 final grup 1 id 57..63 (`[4,1]`–`[4,8]`, `[57]`–`[58]`, `[61]`–`[62]`). `pq_rewards`: 10 tur (`victory_reward=[700101,100,510001,1,510027,1,500231,1]`, `mail_defeat_reward=[700101,50,510027,1,500230,5]`). `rank_rewards` 7 satır (sezon 1..9999; rank1 `7135×5, 302685×1, 100003×500, 700101×12000, 500220×40`), `server_rewards` 5 satır (sunucu sıralaması; tek gerçek hesap/20 katılımcı koşulu sağlanmadığından postalanmaz), `honors` 2, `process` 7 düğüm, `war_groups` 26 (`show_reward=[302685,7134,7135]`), `task_groups` 2 (sunucu günü `[24,0..224]` grup 1, `[24,225..]` grup 2), `tasks` 70 (2 grup × 5 zincir × 7 kademe: tip 105 giriş günü, 120 ittifak bağışı, 137 harita meat 102 toplama, 160 Polar Terror avı, 133 hızlandırma dakikası; örn. 1510000–6, 1510007–13, 1510014–20, 1510021–7, 1510028–34), `skins` 14, `errors` 55 `err_slg_3_league_*` (40930..40984). `system`: `default_troop_limit=500` + `hero_soldier_num=100000` → formasyon kapasitesi 100500, 3 formasyon/3 kahraman/3 asker tipi, 5 raund üst sınırı, ilk 64 nakavt, 8 final.
- **Modül (`tools/slg3_league.py`):** 24 istek ucu (apply, save_formation, set/check_manifesto, get_rank, get_match_info, schedule, get_kids, get_player_info, like, get/set/check_champion_manifesto, get_champion_info, get_match_result, get_battle_result_overview, get_battle_report, share_report_detail, swap_formation, get_all_qua_win_reward, guess_add/get_info/get_history/cancel, get_task_reward) + 7 cheat (`req_cheat_*slg_3_league*`/`req_cheat_send_slg_3_league_mail`, doğalda 3503) + 6 notify şeması. Non-natural state `_ORIG` (generic `features_more`) delegasyonu korunur. Doğal Fırın <30: login push/state yok, apply 40946, diğer uçlar 3503. `mock_server.py` import + `make_init_pushes` (`notify_slg_3_league_init`, görev penceresi açıksa `notify_slg_3_league_info_init`) + tick; `store 2601` (SLG3 mağazası) `features_live._shop_natural_locked` içinde aynı Fırın≥30 + başvuru başlangıcı..gösterim sonu penceresine bağlandı, `features_gameplay` gerçek 16 ürünü koruyacak şekilde 1101 yanına eklendi, sezon devrinde `shop.buys` 2601 sayaçları sıfırlanır. `game_state.add_item` hızlandırma kancası (`on_speedup_item`, tip 133), `features_gameplay._donate` (`on_hook("alliance_donate")`, tip 120), `features_live` harita toplama (`gather_resource`, meat 102, tip 137) ve Polar Terror (`defeat_polar_terror`, tip 160) kancaları bağlandı.
- **Çizelge (estimated çapa):** 8 günlük döngü sunucu açılış UTC gece yarısına (`data.created - created % 86400`) çapalı; sezon = döngü indeksi + 1. Aşamalar: preview `[0,1g)`, SignUp `[1g,3g)`, eleme `[3g,4g)`, nakavt `[4g,5g)`, final `[5g,6g11s)`, gösterim `[6g11s,8g)`. Eleme turları: `stage3_start + 43200 + 3600*(r-1)` (r 1..10; +12s..+21s), nakavt: `stage4_start + [36000,57600,79200]` (+10/+16/+22s), final: `stage5_start + [39600,82800,126000]` (+11s/+23s/+35s; 3. tur gösterim sınırında başlar). Maç sonucu tur başlangıcı + `battle_settlement_waiting_time=900s` sonra açılır; formasyon düzenleme `[tur-60s, tur+900s)` aralığında kilitlidir (40980).
- **Tek oyunculu state (rakip Chief/NPC oyuncu uydurulmaz):** Başvuru SignUp aşamasında (`applied`, `reg_power`, audit; tekrar 40970). Formasyon kaydı 3 formasyon × 3 kahraman (sahip olunan, tekrar etmeyen) + 3 asker tipi; istemci `soldier_setting` sayıları `capacity` ile tutarlı olmalı (aksi 40978), server kapasitesine (100500) orantılı ölçeklenir; asker id'leri tip başına en yüksek sahip olunan idle asker (yoksa kışla kamp seviyesine göre en yüksek açık gerçek asker) ile eşlenir. Formasyon gücü = 3 kahraman `(lev*1200 + star*10000)` + asker `tier gücü × adet` (`live_state._SOLDIER_TIER_POWER`); `save_formation`/`swap_formation` yanıtı `formation_power`, `troop_limit`, `formation_prefab` (3 giriş; temizlenen boş) ve `formation_extra_skill` döner; `formation_prefab` başlangıçta dolu formasyonları taşır. Manifesto: trim, 3..30 karakter (40943), kontrol karakteri 40944, yasaklı kalıp 40945, aynı metin 40949, `declaration_cd=300s` (40947), ban 40948+`ban_ts`; şampiyon manifestosu aynı kurallar + şampiyon değilse 40968, gösterim dışı 40963.
- **Eleme / nakavt / final akışı:** Her eleme turunda yerel hesap tek taraflı bye maçı oynar (`match_id = 10000 + tur`, `10001..10010`; `win_his=[1]`, `score_add = min(500000, floor(power*0.0015))`; galibiyet sayısı/`score`/`wins` işlenir, `match_result`, `match_result_map`, `qua_reward`, `match_info` push edilir). Geçerli formasyon yoksa tur hükmen yenilgi: `fail_num+1`, `pq_reward[round].mail_defeat_reward` postası (second_type 355), 3 yenilgide `out_stage=3` + eliminasyon (344) + Top 64 failure postası (371, `arena_64_failure_mail_reward`). İlk eleme maçında katılım postası (343, `arena_qualifiers_participate_mail_reward`), eleme bitince hak kazanan oyuncuya Top 64 başarı postası (370, `arena_64_victory_mail_reward`) gider. `get_all_qua_win_reward` kazanılan ve alınmamış turların `victory_reward` toplamını backpack'e verir, `qua_reward[match_id]=1` işaretler; tekrar/uygun olmayan çağrı 40973. Eleme sonucu `qua_result={rank:1,score}`; hak kazanan `qualified`, nakavt grubu 1'de seed 1 / finalde pozisyon 1 olarak gerçek `match_plan` maçlarını oynar: nakavt `[1,5,7]` (+10/+16/+22s), final `[57,61,63]` (+11s/+23s/+35s), her biri rakip taraf yoksa walkover galibiyeti. Final 3. turu gösterim aşamasında (+900s) sonuçlanınca `finals_done`, `champion_uids={1:uid}`, `notify_slg_3_league_champion_update {uids}` push'u, şampiyon postası (354) ve `champion_info` verisi oluşur; `get_champion_info` şampiyon yoksa 40975, `win_nums`/`score_nums`/`init_kids`/`nums`/`total_nums` döner. `get_rank` rank_type 1/2 için `list_data=[{key:uid,value:[galibiyet,puan,reg_power]}]`, `self_rank=1`, `self_rank_data`; başvuru yoksa boş liste/`-1`. `schedule` stage 4/5 `pos_players=[{pos:1,uid}]` ve kazanılan maçların `match_results=[{match_id,winner:1}]` listesini döner. `get_match_result` kronolojik maç listesi, `last_match_id` sonrası dilim; `get_match_info` bilinmeyen maç 40932; `get_kids` `[1]`.
- **3v3 röle savaş motoru + raporlar:** İki gerçek taraflı maçlarda (çoklu hesap/gelecek veya test fixture) deterministik motor: her formasyon sırayla arenaya girer, güç karşılaştırmasıyla kaybeden formasyon elenir, kazanan kalan askerlerle devam eder (en fazla 5 raund = 3+3-1); eleme tek maç, nakavt/final best-of-3 (`win_his` 1/2). `battle_result_overview` (`battle_result` raund sonuçları, `formation_blue/red`, `formation_power_blue/red`) ve `battle_report` binary (gerçek `battle_report` şemasıyla encode edilir) üretilir; `get_battle_result_overview` 40961, `get_battle_report` 40960, `share_report_detail` (`slg3:<match>:<game>:<round>` veya `<match>:<game>:<round>`) 40977/40960 hataları. Solo bye maçlarında rapor yoktur (istemci bye yolu bunu bekler). Savaş motoru/skor formülü `estimated` işaretlidir; maç başına tek oyunculu galibiyet dışında rakip üretilmez.
- **Guess / like (gerçek kurallar, tek hesap sınırı):** `guess_add`: stage 4..5 ve final bitişine kadar (40938), maç (40932), taraf 1/2 (40936), min 1/max 200 (40930/40931), tur başlamamış (40934), kendi maçına bahis yok (40940), iki gerçek taraf yok (40939), 5 maç limiti (40935), 700101 bakiyesi (51); bahis `bet_ts` ile saklanır, `sides` havuzları/`attend_num` raporlanır. `guess_cancel`: bahis yoksa 40984, maç başladıysa 40982, ilk bahisten 300s önce 40983; tam iade + bahis silinir. Maç sonuçlanınca bahis `reward=True`, `profit = payout - num` (kazanç 2×, `loss_return_rate=100` yorumuyla kayıp 0 iade), kazanç postası second_type 341 (700101×payout), kayıp bildirimi 342; `guess_get_history` tüm bahisleri döner. Like: yalnız gösterim aşamasında ve şampiyon varken; rank 1..3 hedefi (40965/40966), kendine like 40976, toplam 3 like limiti 40964; her like `like_reward` 100003×1'i backpack'e verir ve `champ_like`/`champ_total_like` günceller. Tek gerçek hesapta üçüncü taraf maçı/şampiyonu olmadığından üretimde guess paneli boş kalır, kendi şampiyonuna like 40976 döner; sahte bahisçi/şampiyon üretilmez (çok taraflı yollar test fixture'larıyla doğrulanır).
- **Görevler / kancalar:** `notify_slg_3_league_info_init` görev penceresi (SignUp başlangıcı..döngü sonu) açıkken `group_idx` + `task.data.quests/finishs` gönderir; `notify_slg_3_league_task_update` artışlarını push eder. Günlük giriş günleri (tip 105) UTC gün başına bir kez sayılır (SignUp gününden itibaren), `on_hook("alliance_donate")` 120, `on_hook("gather_resource", res_id=102)` 137, `on_hook("defeat_polar_terror")` 160, `on_speedup_item` 133 (dakika) ilerletir; `get_task_reward` yalnız tamamlanmış/almamış görevde config `reward` verir (finishs+audit; tekrar 3503, yanlış görev 40942). Sunucu günü 225'te görev grubu 2'ye geçer, ilerleme sıfırlanır ve yeni info_init push edilir.
- **Sezon devri / kalıcılık:** 8 gün sonunda yeni sezona geçer; başvuru/skor/maçlar/görevler/bahisler/şampiyon sıfırlanır, formasyonlar ve `history` (önceki sezon özeti) korunur; hak kazanan oyuncuya `slg_3_league_rank_reward` rank1 postası (second_type 346: 7135×5, 302685×1, 100003×500, 700101×12000, 500220×40) eklenir, `shop.buys` 2601 sayaçları temizlenir, `notify_slg_3_league_init`/`info_init` event'leri kuyruklanır. Tüm state `data["slg3_league"]` içinde JSON-uyumlu (bytes yok) olarak SQLite + JSON aynasında tutulur; önemli işlemler audit, resource değişimleri `experts._grant_pairs`/`add_res` + ledger, item'lar backpack üzerinden yürür.
- **Test (`tools/test_natural_slg3_league.py`):** **114** check PASS — config tabloları/plan/görev/55 hata kodu; 8 günlük çizelge ve tur başlangıçları; Fırın 1/29 kilitleri (56 push temelli) ve legacy delegasyon; init/preview/SignUp push wire decode; apply/duplicate; formasyon doğrulama (kapasite, sahip olunmayan/tekrar kahraman, <3 kahraman) ve 10/20/30 → 100500 ölçekleme, güç 18.429.000, swap; manifesto tüm hata kodları/cd/ban; rank/kids/player_info; eleme tur 1 start/settle/kilit/update push, galibiyet ödülü ve toplu 9 tur talebi, 10 tur offline catch-up, `qua_result`; nakavt/final offline catch-up `[1,5,7,57,61,63]`, şampiyon push/post, schedule 4/5, champion_info, champion manifesto, kendi şampiyonuna like 40976; fixture like limiti/ödülü; simülasyon motoru + overview/battle_report binary decode + share_report_detail; fixture rakip maçla guess_add/cancel(cd/iade)/settle/win mail/history/mail_receive; hükmen yenilgi (3 fail + postalar) ve nakavt forfeit; görev talebi/günlük ilerleme/tüm kancalar/grup 2 geçişi; mağaza 2601 açılış/limit/Fırın29-preview kilitleri/sezon sıfırlama; SQLite+JSON reload, sezon devri rank postası, audit; gerçek TCP login init push + get_kids/apply. Tüm response/push'lar gerçek sproto şemalarıyla encode/decode edilir.
- **Regresyon:** `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py slg_3_league` exit 0 (mutasyon yok); 30 `test_natural_*.py` tamamı PASS (`test_natural_slg3_league` 114 dahil); 53 diğer `test_*.py` PASS; `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_main_module_import` 5 PASS. `test_natural_refine_science` (64/65 push) ve `test_natural_unlock_module` (63 push) yeni SLG3 init/info push'ları için güncellendi (Frostfire garden 58→59 ile aynı yöntem).
- **Limitler / dürüst notlar:** 8 günlük döngü çapası, 3.5g/4g vb. tur formülleri, formasyon kapasitesi 100500 (araştırma/atölye troop_limit bonusları yok), güç formülü, 3v3 röle savaş çözümü, eleme puan katsayısı (`0.0015` galibiyet / `0.001` yenilgi / 500k tavan yorumu), `loss_return_rate=100`'ün %100 kayıp yorumu, iptal bekleme süresi ve manifesto yasak kelime listesi `estimated`'tir. Tek oyunculu state'te rakip Chief/itfifak/oyuncu yoktur: eleme/nakavt/final maçları devre dışı rakip nedeniyle hükmen galibiyetle ilerler, gerçek 64 kişilik eşleşme/seed dağılımı, 3. taraf maçlarına bahis, başka şampiyonlara like ve sunucu/kingdom sıralama ödülü (`server_reward_conditions [1,20]`) oluşmaz; `battle_report`/`overview` çok taraflı maçlarda çalışır (test fixture'larıyla doğrulandı), soyda bye maçlarında rapor yoktur. Canlı 30101 süreci (PID 16332, 14:01 kodu) dokunulmadan çalışıyor; SLG3 modülü diskte/repoda olup bir sonraki güvenli restart'ta yüklenir; canlı state ve cihaz oturumu kesilmedi. Android doğal Fırın 1 E2E ve Showdown `UpdateRank` doğrulaması hâlâ bekliyor; kalan büyük aileler: Arena SLG cross-server (`arena_type=4`), küçük etkinlik aileleri, araştırma tabanlı `troop_limit` ve tam `battle_report` yaygınlaştırması.

- **Push:** `c8224b1` — SLG 3 League / 3-Team Champion (activity 2980001) tam modül + config + test 114 (31.12.2026).

### 40) Arena SLG cross-server (`arena_type=4`, `cross_groupid=1`) — 31.12.2026
- **Client kanıtı:** `systemconfig.arena` bloğu (`cross_server_open_time=30`, `cross_server_mail_rank=500`, `cross_server_banner="arena_single_bg_001"`, `elo_k_value=20`, `reward_mail_id=[10056..10059]`) ve `arena_slg_system_config[1].cross_server_mail_rank=500`; `ArenaCtrl.IsOpenCrossArena()` = `cross_server_open_time <= TimeUtil.DayCount(TimeUtil.GetSeverOpenTime(), ArenaHelper.GetSeasonEndTime() - 604800)`. `TimeUtil.DayCount(open,t)=floor((t-ZeroTime(open))/86400)+1` (UTC gece yarısı); `ArenaHelper.GetSeasonEndTime()` = sonraki Pazartesi 00:00 UTC, yalnız sunucu Cumartesi/Pazar açıldıysa ve hâlâ açılış haftasındaysa (`IsOpenWeekendWeek`, Lua wday 7/1) +604800. `ArenaCtrl.UpdateArenaTypeInfo`: `arena_type` veya `cross_groupid` değişince `InvalidateSeason` + `ArenaSlgCtrl:InvalidateSeason` + `CloseArenaViews`; `notify_arena_init` (8401) ve `notify_arena_info_update` (8403) `arena_type`/`cross_groupid` taşır. `ArenaSlgCtrl.IsCrossSlg()=arena_type==4`; `ArenaSlgHelper.GetRankAwardList`: cross SLG günlük `rank_type 3` (9 satır; son aralık `[501,999999999]`), sezon `rank_type 4` (16 satır); local SLG günlük `rank_type 1` (9 satır; son `[501,99999]`), sezon `rank_type 4`. `ArenaSlgChallengeItem`: cross'ta yalnız `type==0` gerçek oyuncu rakiplerinde `KingdomGroup`/server bilgisi gösterilir; `type==1` robot satırları değişmez. `arena_slg` `open_limit [11,64]` gün 64 (hafta Pazartesi gün sayısı en az 58) `cross_server_open_time=30` koşulunu her zaman aştığından doğal hesap gün 64'te doğrudan 4/1 (cross SLG) açılır; 3/0 local SLG yalnız config'te cross daha geç açılırsa fallback.
- **Config (`tools/gen_arena_slg_config.py` → `tools/arena_slg_config.json`):** `shared_arena` (systemconfig.arena tam skalar blok), `cross_server {open_time_days:30, mail_rank_limit:500, group_id:1, group_id_estimated:true, rule}`, `season_rule` (local daily 1 / season 4; cross daily 3 / season 4), `meta.rules` cross akışı; robots 141/empty 9/experts 3/buy 5/refresh 9/soldiers 36/troop_base 500 değerleri korunur.
- **Modül (`tools/arena_slg.py`):** `ARENA_TYPE_LOCKED=1`, `ARENA_TYPE_LOCAL_SLG=3`, `ARENA_TYPE_CROSS_SLG=4`; client formülü birebir: `is_open_weekend_week`, `season_end_time`, `cross_open_day_count`, `cross_server_unlocked` (legacy non-natural serbest), `current_mode` (doğal: gün<64 → 1/0; gün>=64 + cross açık → 4/1; değilse 3/0; legacy 3/0), `client_mode`, `daily_rank_type`/`daily_rank_awards`, `rank_award_rows`, `season_rank_awards(arena_type)` (cross/local sezon 4).
- **State/mode geçişi:** `data["arena_slg"]` engine v2'ye `arena_type`, `cross_groupid`, `mode_since`, `mode_history` eklendi; eski (cross öncesi) v2 state mode alanları yoksa local 3/0 kabul edilir. `ensure_state`: önce mevcut modda haftalık settlement (`_settle_season_locked`), sonra `current_mode` farklıysa `_reset_for_mode_switch_locked`. Pazartesiye denk gelen mod değişiminde önce eski modun haftası settle edilir (posta + reset), ardından yeni moda geçilir; ikinci reset/versiyon artışı/günlük reset audit'i yoktur (`mode_history` kaydı `settled:true`, settlement mail id/rank_type/skor/rank/players/reports; audit `arena_slg_mode_switch` `coincided_with_settlement:true`). Hafta ortası mod değişiminde (eski state migrasyonu) posta yok, state arşivlenip sıfırlanır (`settled:false`, audit). `_ensure` mod uyuşmazlığında `ensure_state` çağırır.
- **Cross settlement / mail:** Cross modda sezon `rank_type 4` satırları kullanılır; `cross_server_mail_rank=500` yorumu gereği yalnız rank <= 500'e ödül postası eklenir (mail `arena_type=4`, `cross_groupid=1`), rank > 500'de posta üretilmez; `season_history` özeti (`rank_type`, `mail_eligible`, `cross_mail_limit`, `config_rewards`, `rewards=[]`) ve audit (`arena_type`, `cross_groupid`, `cross_mail_limit`, `mail_eligible`) yine yazılır; `_pending_season_mail_id` yalnız uygun postada set edilir. Local modda mail sınırı yoktur. `arena_slg_fight`/`buy_challenge`/`refresh_opponent`/`daily_reward` audit detail'larına `arena_type`/`cross_groupid` eklendi.
- **Init/tick/API:** `init_payload` doğal açar durumda `arena_type 4` + `cross_groupid 1` (veya local fallback 3/0) + kalıcı base döner; `mock_server.make_init_pushes` doğal `notify_arena_init` payload'ının `arena_type`/`cross_groupid` alanlarını `arena_slg.init_payload` ile eşitler (legacy 1/0 ve legacy slg 3/0 değişmez). `tick`: unlock veya mod değişiminde bir kez `notify_arena_info_update {cross_groupid, arena_type}` + `notify_arena_slg_init` (payload aynı mod) push eder; `_pending_season_mail_id` için `notify_new_mail_syn` korunur. `rank_range` state `cross_groupid` alanını döner (cross'ta 1; client `GetCrossServerIsBegin` bunu kullanır).
- **Tek oyunculu sınır (dürüst):** Tek gerçek krallık grubu olduğu için `cross_groupid=1` (`group_id_estimated=true`); sahte rakip sunucu/oyuncu/NPC üretilmedi. Cross sıralamada da yalnız gerçek yerel hesap (ve varsa state'teki gerçek oyuncular) vardır; doğal akışta sıra 1, rakipler aynı 141 config robotu (client cross'ta robot satırı yerel gibidir). `cross_server_mail_rank` istemci Lua'sında kullanılmıyor (sunucu alanı); 500 eşiği posta uygunluk sınırı olarak `estimated` yorumlandı.
- **Test (`tools/test_natural_arena_slg_cross.py`):** **34** check PASS — config cross alanları + rank_type 3/1/4 sayıları/aralıkları/ödülleri; client formülü (Pazartesi açılış gün 36; Cumartesi/Pazar açılış weekend uzatması gün 31/30; Çarşamba açılış -1→6→34; gün 63/64 current_mode 1/0→4/1; open_time=100 fallback 3/0→4/1); legacy non-natural 3/0; taze cross state 4/1 + init audit; init_payload + rank_range cross_groupid 1; idempotent ensure; cross öncesi v2 migrasyonu (hafta ortası 3→4 arşiv/reset, posta yok); cross rollover rank 1 (6 ödül, mail metadata, history/audit, reset, pending mail, idempotent); rank 500 posta sınırı (tam rank_type 4 rank-500 ödülü) ve rank 501 posta yok (özet/config_rewards arşiv); local fallback haftalık settlement (3/0) → Pazartesi local→cross geçişi (önce local settlement postası, sonra 4/1, tek reset/versiyon, mode_history settled true, audit); tick mod geçişi push'ları (info_update 4/1 + slg_init 4/1 + mail sync) ve tekrar yok; legacy init 1/0 + 3/0 korunumu; gerçek TCP: gün 64 init 56 push (notify_arena_init + slg_init 4/1), formation, robot rakip, fight win + skor/audit mode alanları, rank_range cross_groupid 1, restart kalıcılığı.
- **Regresyon:** `test_natural_arena_slg.py` **60** (gün 64 init/tick/restart 4/1 ve rank_range cross_groupid 1 beklentileri güncellendi, check sayısı korundu), `test_natural_arena_slg_season.py` **23** (cross config + rollover init 4/1 beklentisi), `test_natural_arena_slg_cross.py` **34**; `test_natural_arena_unlock` 30, `test_natural_midgame` 23, `test_natural_slg3_league` 114, `test_arena` 60, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_main_module_import` 5, `test_garden_activity` 34 PASS; `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py arena_slg` mutasyon yok (exit 0). Legacy `test_client.py` geniş paketindeki önceden var olan stale beklentiler değiştirilmedi.
- **Limitler / dürüst notlar:** Cross mod tek gruplu (grup 1) tek gerçek krallıkla sınırlı; gerçek çoklu sunucu eşleşmesi/rakip oyuncu yok. Regular explore arena cross-server modu (`arena_type=2`, explore rank_type 3/4 settlement) ayrı alt sistem olarak bu turda değiştirilmedi; kalan iş. `troop_limit` taban 500, battle_report özet binary, Android istemci doğrulaması (doğal Fırın 1 E2E + Showdown `UpdateRank`) ve canlı 30101 güvenli restart beklemede. Canlı 30101 süreci (PID 16332) ve cihaz oturumu kesilmedi; cross modülü diskte/repoda olup bir sonraki güvenli restart'ta yüklenir.

- **Push:** `0b0aeeb` — Arena SLG cross-server (`arena_type=4`) modül + config + test 34 (31.12.2026).

### 41) Regular explore Arena cross-server (`arena_type=2`) + günlük/haftalık rank ödül postaları — 31.12.2026
- **Client kanıtı:** `ArenaCtrl` `arena_type`: 1 local explore, 2 cross explore, 3 local SLG, 4 cross SLG; `IsExploreArena()` 1/2; `GetCrossServerIsBegin()` = `cross_groupid > 0` (`notify_arena_init` ve `req_arena_rank_range` yanıtından gelir); `IsOpenCrossArena()` = `cross_server_open_time(30) <= DayCount(open, GetSeasonEndTime()-604800)` (SLG bölüm 40 ile aynı formül; açılış Cumartesi/Pazar haftası +1 hafta). `ArenaHelper.GetRankAwardList`: local explore günlük `rank_type 1` + sezon `rank_type 2`; cross explore günlük `rank_type 3` + sezon `rank_type 4` (`arena_explore_ranking_award` 50 satır). `ArenaRankingRewardPopupView`: günlük sekme sonraki UTC 00:00, sezon sekmesi sonraki Pazartesi 00:00 UTC geri sayımı; resmi yardım: günlük rank ödülleri posta ile, sezon ödülleri Pazartesi postası. `systemconfig.arena`: `day_rank_remain=3`, `week_rank_remain=1`, `reward_mail_id=[10056..10059]`, `cross_server_open_time=30`, `cross_server_mail_rank=500`, `cross_server_banner`.
- **Config (`tools/gen_arena_config.py` → `tools/arena_config.json`):** `system` bloğuna `cross_server_open_time=30`, `cross_server_mail_rank=500`, `cross_server_banner="arena_single_bg_001"`, `day_rank_remain=3`, `week_rank_remain=1`, `reward_mail_id=[10056..10059]` eklendi; `meta.rules` günlük/sezon/mode kurallarıyla güncellendi; robots 150 / awards 7 / ranking 50 / drops korunur.
- **Modül (`tools/arena.py`):** `ARENA_TYPE_LOCAL_EXPLORE=1`, `ARENA_TYPE_CROSS_EXPLORE=2`; `current_explore_mode(data, now)`: doğal hesap SLG gününe (<64) kadar client cross formülüne göre `2/1` veya `1/0`, gün >=64'te `None` (arena_slg 4/1 veya 3/0 sahibi), legacy `1/0`. `week_start`/`season_serial`; `daily_rank_type` 1/3, `season_rank_type` 2/4, `daily_rank_awards`, `season_rank_awards`, `rank_reward_for`. `rank_range` state `cross_groupid` döner (cross'ta 1, legacy 0). `init_payload` doğal explore modu + natural zeroed base (state varsa ensure); init `_announced_mode` işaretler. `tick` due günlük/sezon settlement, `_pending_mail_ids` için `notify_new_mail_syn`, mod değişiminde `notify_arena_info_update {cross_groupid, arena_type}` push eder; `_maybe_announce_mode` dispatch sonrasında da çalışır. `mock_server.make_init_pushes`: doğal SLG gününe kadar `arena_mod.init_payload` explore modunu, sonra `arena_slg` modunu `notify_arena_init`'e koyar; tick döngüsüne `arena_mod.tick` eklendi; legacy 1/0 + slg 3/0 korunur.
- **State/settlement:** engine v2'ye `arena_type`, `cross_groupid`, `mode_since`, `mode_history`, `season_start`, `season_serial`, `season_version`, `season_history`, `daily_history`, `last_daily_day`, `last_season_mail_id`, `_pending_mail_ids`, `_announced_mode`, `_settlement_active` eklendi. Arena binası 326 yokken settlement aktifleşmez; baseline kayar, ilk açılışta baseline sıfırlanır (kilitli dönem için retro ödül yok). UTC gün sınırı: önceki gün rankına göre günlük `rank_type` (local 1 / cross 3) postası (`Arena Daily Reward`, 101/109 resources + itemlar; deadline +3 gün), `day_rank_remain=3` en fazla 3 gün backfill (`skipped_expired_days`), günlük sayaç reset, skor/rapor/defence korunur, `arena_daily_settle` audit. Pazartesi: önce günlük sonra sezon settlement; sezon `rank_type 2` (local) / `4` (cross) `Arena Season Reward` postası (302505/560011/101/109/500220/500200 gerçek satır), deadline +1 hafta; cross'ta yalnız rank<=500 postalanır (`cross_server_mail_rank`, üstü `mail_eligible:false, rewards:[], config_rewards` arşiv); skor/robot_scores/players/opponents reset, raporlar/defence/challenge_hero korunur, `season_history` + `arena_season_settle` audit, `notify_new_mail_syn`. Mod geçişi Pazartesi önce eski modu settle eder (eski rank_type/mode maili), sonra yeni moda geçer (`mode_history settled:true`, `arena_mode_switch coincided:true`); hafta ortası migrasyon postasız arşiv/reset. Legacy non-natural eski davranışını korur.
- **Audit:** `arena_fight`/`arena_buy_challenge`/`arena_refresh_opponent`/`arena_daily_reward` detail'larına `arena_type`/`cross_groupid` eklendi; `arena_daily_settle`, `arena_season_settle`, `arena_mode_switch` audit'leri sırasıyla günlük/sezon/mode geçişlerini kaydeder.
- **Tek oyunculu sınır (dürüst):** Tek gerçek krallık grubu için `cross_groupid=1` (estimated); sahte rakip krallık/oyuncu/NPC üretilmedi. `cross_server_mail_rank=500` explore cross sezon postası için de sınır (estimated); `day_rank_remain=3`/`week_rank_remain=1` posta saklama + backfill sınırı (deadline +3g/+1w, en fazla 3 gün/1 hafta) olarak yorumlandı (estimated). `reward_mail_id [10056..10059]` audit detail'e yazılır; istemci Lua'sında bireysel şablon eşlemesi yok (`second_type=0`).
- **Test (`tools/test_natural_arena_explore_cross.py`):** **45** check PASS — config alanları; rank listeleri type 1/2/3/4 sayı/aralık/ödüller (local sezon rank1'de 560011 yok, cross sezon rank1'de var); mod predikatı (gün21/28 local 1/0, gün35 cross 2/1, gün64 None/SLG, legacy 1/0, cross açılış sınırı 30/29); local state/init/rank_range; local günlük settlement (rank2 type1 mail +3g deadline, audit, idempotent); tick pending mail push bir kez; local Pazartesi (daily + season type2 rank3 gerçek ödüller, reset, rapor korunumu, pending, audit); mail_receive (101/109 resources + ledger, itemlar backpack, çift toplama yok); local→cross Pazartesi (eski mod 1/0 maili, mode_history settled, tek versiyon artışı, rapor korunumu); rank_range 2/1 + init 2/1; tick info_update 2/1 + mail cover; cross günlük type3; cross sezon rank1 type4 560011 dahil 6 ödül + audit; cross rank 500 posta / 501 posta yok (günlük type3 rank501 var, sezon arşiv); 6 gün→3 günlük backfill (skipped 3); pre-cross v2 migrasyon (hafta ortası 1→2 arşiv, postasız); bina 326 yokken 11 gün/Monday/cross açılışında ödül yok, ilk açılış baseline, sonraki gün ilk cross type3; tick mod geçişi (3 daily + 1 season, 4 mail cover + info_update); init 56 push gün36 2/1 / gün0 1/0 / legacy 1/0 + slg 3/0; TCP: 2/1 init+state, rank_range cross_groupid 1, 5 robot, en zayıf config robotuna karşı fight win (2 lv30 hero 90800), audit mode alanları, restart kalıcılığı.
- **Regresyon:** `test_natural_arena_slg` 60, `test_natural_arena_slg_season` 23, `test_natural_arena_slg_cross` 34, `test_natural_arena_unlock` 30, `test_arena` 60, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_natural_midgame` 23, `test_natural_early_game` 94, `test_natural_guards` 73, `test_natural_slg3_league` 114, `test_garden_activity` 34, `test_main_module_import` 5, `test_natural_frostfire_war` 162, `test_natural_triangle_war` 130, `test_natural_polar_expedition` 70, `test_natural_truck_escort` 122, `test_natural_unlock_module` 51, `test_natural_refine_science` 51, `test_natural_lords_equipment` 51, `test_natural_mobilization` 102, `test_natural_fortune_card` 60, `test_natural_spar_purify` 60 PASS; `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py arena` temiz (exit 0). Legacy `test_client.py` geniş paketindeki önceden var olan stale beklentiler değiştirilmedi.
- **Limitler / dürüst notlar:** Regular explore cross tek gerçek krallık grubu (grup 1) ile sınırlı; gerçek çoklu sunucu eşleşmesi/rakip oyuncu yok. Günlük/sezon mail saklama, backfill ve cross rank 500 kesmesi `estimated`; `reward_mail_id` şablon eşlemesi belirsiz (audit detail). Regular explore tek oyunculu sıralamada rakip yoktur. `arena_slg_*` ayrı modül (bölüm 40); `troop_limit` taban 500, battle_report özet binary. Android istemci doğrulaması (doğal Fırın 1 E2E + Showdown `UpdateRank`) ve canlı 30101 güvenli restart beklemede; PID 16332 ve cihaz oturumuna dokunulmadı.

- **Push:** `e41fa3a` — Regular explore Arena cross-server (`arena_type=2`) + günlük/haftalık rank ödül postaları, modül + config + test 45 (31.12.2026).

### 42) Infinite Box etkinliği (activity 2510001, tip 2510) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2510001]`: `activity_type=2510`, `activity_name="infinite_box_01"`, `duration=[172800,0]` (48 saat). `infinite_box_main`: 18 satır = 6 sunucu-gün grubu × 3 Fırın bandı (`StoveLevelRange [25,0,21]` / `[25,22,29]` / `[25,30,99999]`); sunucu koşulları gün 1-69 `OpenServerDayRange [23,1,69]`, gün 70-154 `[91,70,154]`, gün 155-224 `BattleFieldDayRange [24,155,224]`, 225-322 `[24,225,322]`, 323-490 `[24,323,490]`, 491+ BuildMeta default `[24,491,999999]`; ödül grubu çiftleri `[1,2]`/`[3,4]`, F30+ için `[5,6]`→`[7,8]`→`[9,10]`→`[11,12]`→`[13,14]`→`[15,16]`. `infinite_box_gift`: 496 satır = 16 grup × 31 sipariş; her grupta `FPFFPFFP...` deseni (21 ücretsiz `recharge_idx=0`, 10 ücretli `recharge_idx 4800000..4800159`, ücretliler sipariş 2,5,8,11,14,17,20,23,26,29); gerçek `[item,count]` ödülleri; grup 1/grup 2 ücretli ödüllerde farklı (ör. sipariş2 `500220` vs `500240`). `infinite_box_recharge`: 160 satır `recharge_idx→payment_id` (`4800000→100099`; boş satırlar BuildMeta default `109999`). `game_proto_errcode`: 9901 `err_infinite_box_conf_not_exist`, 9902 `err_infinite_box_not_free_reward`, 9903 `err_infinite_box_recharge_id_not_match`, 9904 `err_infinite_box_already_buy`, 9905 `err_infinite_box_group_not_exist`, 9906 `err_infinite_box_cur_order_cannot_change`. Dil anahtarı `infinite_box_03`: önceki hediyeyi aldıktan sonra açılır.
- **Config (`tools/gen_infinite_box_config.py` → `tools/infinite_box_config.json`):** `activity` (id 2510001, type 2510, name, duration, open_seconds 172800), `schedule` (28 gün döngü, +2 gün offset, 2 gün pencere; `estimated:true`), `main_conditions` 18 satır, `gifts` 16×31 (ücretsiz/ücretli, fiyat, recharge_idx, alliance_gift, gerçek ödül çiftleri), `recharge` 160 satır, `default_payment_id=109999`, `errors` 9901..9906.
- **Modül (`tools/infinite_box.py`):** state `data["infinite_box"]` (`id`, `cycle_start`, `start_ts`, `end_ts`, `serial_no`, `cur_order`, `reward_group`, `reward_group_arr`, `buy_gift_mark`, `claims[]`, `history[]` son 12 döngü, `created_ts`/`updated_ts`). `cycle_for` (sunucu açılış UTC gece yarısı çapası, döngü=28 gün, pencere=cycle+2g..+4g → sunucu günü 3-4, serial=döngü+1), `match_main_row`/`groups_for` (tip 23/24/91 sunucu günü, tip 25 Fırın seviyesi), `eligible`, `info_payload`. `req_infinite_box_change_group`: grup `reward_group_arr` içinde değilse 9905, `cur_order!=1` veya ücretli işaret varsa 9906, başarıda `reward_group` güncellenir + `notify_infinite_box_info` push + audit. `req_infinite_box_get_reward`: mevcut sipariş config satırı yoksa 9901, ücretliyse (recharge_idx>0) 9902 ve mutasyon yok; ücretsizse `experts._grant_pairs` ile gerçek `gift_reward` (kaynaklar resources+`infinite_box_get_reward` ledger, diğer itemlar backpack), `cur_order++`, `claims[]`, `infinite_box_get_reward` audit, `notify_infinite_box_info` + `notify_resource_update`/`notify_backpack_update` push; tekrar/çift ödül ilerleme ve `buy_gift_mark` ile engelli. `apply_paid_order` sunucu içi ödeme hook'u (client protokolünde yok): mevcut ücretli siparişin `recharge_idx` ve `payment_id` eşleşmesini doğrular, ücretli `gift_reward`'ı `infinite_box_recharge_success` ledger'ı ile verir, `buy_gift_mark[order]=true` işaretler, `cur_order++`, audit yazar. `tick`: önceki döngü state'i varken yeni pencere açıldığında state'i `history`'ye arşivleyip sıfırlar ve bir kez `notify_infinite_box_prepared` push eder. `mock_server.make_init_pushes`: doğal + aktif pencere + koşul satırında read-only `notify_infinite_box_info` önizlemesi ekler (gün 1'de 56 push tabanı korunur); tick döngüsüne `infinite_box.tick` eklendi. Kapalı pencere/yanlış activity id → 3503, state/audit/push yok; legacy (non-natural) `features_more` orijinal handler'larına delege eder.
- **Estimated / tek oyunculu sınır (dürüst):** 28 günlük çizelge ve +2g offset `estimated`'tir (activity_prefab yalnız 48 saatlik süreyi verir). Ödül grubu `reward_group_arr` döngü başında kilitlenir. Ücretli hediyeler gerçek para `payment_id` akışına bağlıdır; bu sunucuda ödeme sağlayıcısı ve client ödeme protokolü olmadığından doğal oyunda ücretli siparişler açılmaz (client `get_reward` 9902 döner, sahte satın alma yoktur); `apply_paid_order` yalnız gelecekteki ödeme entegrasyonu için sunucu içi fonksiyondur (test fixture'ında doğrulandı, client'a açık endpoint değil). Doğal oyunda ücretsiz ilk sipariş (grup başına sipariş 1) alınabilir; ücretli sipariş 2 sonrası ücretsiz 3/4 ancak ödeme hook'u ile açılır.
- **Test (`tools/test_natural_infinite_box.py`):** **35** check PASS — config (activity/duration, 18 koşul satırı ve tüm Fırın/gün bantları, 16×31 hediye + FPFFP deseni, gerçek ödüller, grup1/2 farkı, 160 recharge eşlemesi + default 109999, 6 error kodu); cycle_for (gün2/5 kapalı, gün3-4 açık, serial 1→2, gün30 kapalı); groups_for (gün3 F1/21 [1,2], F22/29 [3,4], F30 [5,6]; gün87 [7,8], 171 [9,10], 227 [11,12], 339 [13,14], 507 [15,16]); eligible; read-only init_pushes (aktif gün3 info, kapalı gün2 boş, F22/F30 bantları, serial2); gün2 56 push + kapalı iki uç 3503 state/audit/push yok; gün3 57 push (+info) state yok; yanlış id 3503 state yok; change_group 1→2 (state/audit/info push), 99→9905, geri 1, aynı grup no-op; get_reward sipariş1 ücretsiz (200102/100013/100023 +10 backpack, resources değişmez, cur_order2, claims[0], bag+info push, audit); sipariş2 ücretli client→9902 state/audit/push/ödül yok; change_group cur_order2→9906; apply_paid_order yanlış recharge_idx→9903; doğru 4800000→ödenen ödül (101+500 ledger, 500220+1/200103+5/620001+5), mark {2:true}, cur_order3, audit payment_id 100099/alliance 90101; ardından ücretsiz 3 (200203/200403) ve 4 (510001/500231), cur_order5, sadece mark 2; sipariş5 ücretli 9902 + eski hook tekrarı 9903; restart kalıcılığı; kapalı gün30 tick sessiz; gün31 tick arşiv (serial1 cur_order5/4 claim/paid[2]) + sıfırlama + `notify_infinite_box_prepared` bir kez; ikinci tick yok; gün87 F30 grup7 arr[7,8] serial4 ücretsiz sipariş; legacy delegasyon; gerçek TCP (gün3 aktif init, get_reward code0 + state/backpack/audit/push, sipariş2 9902, change_group 9906, restart kalıcılığı).
- **Regresyon:** 32 `test_natural_*.py` tamamı PASS — Infinite Box 35, Truck Escort 122 (gün4 init 57→58, restart 58→59: +1 Infinite Box push beklentisi güncellendi), Early 94 (ilk toplu koşuda üretim tick'i zamanlama dalgalanması, tekrar PASS), Arena explore cross 45, Arena SLG 60/23/34, Frostfire 162, Brawl 145, Triangle 130, Truck 122, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Leak 45, Guide 42, Snow 37, Travel 36, Capital 31, Arena Unlock 30, Duel 27, Midgame 23, Arsenal 17, Showdown 16, Gear 8; `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py infinite_box` temiz (exit 0); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_main_module_import` 5 PASS. Legacy `test_client.py` geniş paketindeki önceden var olan stale beklentiler değiştirilmedi.
- **Limitler / dürüst notlar:** Doğal oyunda yalnız ücretsiz sipariş 1 alınabilir; ücretli siparişler ödeme sağlayıcısı olmadığından açılmaz (sahte satın alma/başarı üretilmez). 28 günlük tekrar çizelgesi estimated; reward_group_arr döngü başında kilitlenir. Kalan işler: diğer küçük etkinlik aileleri (Puzzle, Thanksgiving, Find Goods vb.), tam `battle_report`; Android doğal Fırın 1 E2E, Showdown `UpdateRank` ve canlı 30101 güvenli restart beklemede (PID 16332 ve cihaz oturumuna dokunulmadı).

- **Push:** `0aa5489` — Infinite Box (2510001) modül + config + test 35 (31.12.2026).

### 43) Red Packet / Lucky Pouch (8 gerçek client protokolü) — 31.12.2026
- **Client kanıtı:** `red_packet_config[1]`: `text_limit=28`, `text_limit_02=15`, `refresh=1` (sn), `save_time=604800` (7 gün veri saklama), `refresh_lst_max=10`, `gift_limit=[1,10, 2,200, 3,5, 4,10, 5,10]` (tip başına günlük alma limiti), `collect_limit=[1,10]` (LockCondition tip 1 = Stove/Fırın >= 10 dünya kanalından alma), `compensate_mail=10333`, `auto_reward_mail=10331`, `without_alliance_mail=10332`. `red_packet_reward`: 25 satır → tip 1 Normal ×1, 2 Vvip ×1, 3 Furnace ×20, 4 Birthday ×2, 5 VipMonthly ×1; örnekler: satır 1 item `620209` reward `20000` times `10` limit `[500,5000]` valid `86400` world açık (`limit_send_world=0`, `guarant=3`, `original=2`); satır 2 `620260` `300000`/100 `[800,8000]` world açık; satır 3 `620262` `5000`/10 `[50,1250]` world kapalı; satır 22 `620285` (Birthday) `20000`/20 `[200,2000]` world kapalı; satır 24 `620303` (VipMonthly) `20000`/10 `[500,5000]` world açık; `reward_resource=101`, `type=1` (RandomDiamond). `item_config` `use_type=39` (RED_PACKET): 25 item, her biri `result_condition[1]` → config id 1..25 (ör. `620269→10`, `620294→23`, `620306→25`); `red_packet_chat` 15 satır, `red_packet_desc` 12 satır. `game_proto_errcode`: 16871 content_length, 16872 content_illegal, 16873 no_alliance, 16874 jump_not_send_world, 16875 conf_not_exist, 16876 get_limit, 16877 refresh_cd_limit, 16878 not_exist, 16879 already_get, 16880 is_expire, 16881 already_get_finish, 16882 aid_error, 16883 no_send_world, 16884 generate_fail, 16885 create_fail, 16886 repeat_index, 16887 not_get_self, 16888 limit_send_world; item hataları 51 `err_item_not_enough`, 52 `err_item_can_not_use`. `blocked_types=[6]` (BestZoneNew client'ta kapalı, reward satırı yok).
- **Config (`tools/gen_red_packet_config.py` → `tools/red_packet_config.json`):** `meta`, `global` (yukarıdaki ayarlar + `gift_limit` sözlük), `types` (`Normal=1..VipMonthly=5, BestZoneNew=6`), `blocked_types`, `records` (`record_expire_time=172800`, `world_channel_red_packet_expire_time=60`, `like_from_uid=111`), `rewards` 25 satır (item/reward/times/single_reward_limit/valid_time/limit_send_world/order/desc/desc_group/default_blessing/cover_blessing/chat_tips/guarant/original), `items` 25 (id/config_id/name/desc/icon/quality/order/use_limit), `chat` 15, `desc` 12, `errors` 20.
- **Modül (`tools/red_packet.py`):** state `data["red_packet"]` (`day_index`, `daily_counts`, `refresh_ts`, `next_seq`, `packets` indeksli kayıtlar, `aliases` dünya indeksi→kanonik indeks, `history` son 200 arşiv, `created_ts`/`updated_ts`). Paket kaydı: `index`, `world_index`, `world_shared`, `id`, `type`, `uid`, `aid`, `send_ts`, `valid_ts` (+24s), `data_expire_ts` (+7g), `content` (varsayılan boş), `expression_id`, `mid`, `item`, `reward`, `remaining_reward`, `reward_resource`, `times`, `remaining_times`, `single_reward_limit`, `claimers {uid:[amount,ts]}`, `claim_order`, `status` (`active`/`finished`), `finished_ts`, `expired_notified`, `sender_reward`, `sender_reward_not_counted`, `guarant`, `original`.
  - `req_red_packet_check_content` (17172): Unicode kod noktası uzunluğu ≤ 28 (16871), kontrol karakteri yok (16872); salt okunur, state/audit yok. Küfür filtresi client config'inde tablo olarak yok → yalnız uzunluk + kontrol karakteri (estimated).
  - `req_red_packet_send` (17171): ittifak yok → 16873; config yok → 16875; içerik → 16871/16872; `is_send_world` ve `limit_send_world!=0` → 16883; item yok → 51; item tüketilir (`notify_backpack_update` del), paket oluşturulur (alliance `index`, dünya paylaşımı ise ayrı `world_index` + alias); gönderene `single_reward_limit` aralığında doğrudan bonus verilir (resmi item metni kural 4; günlük alma limitine sayılmaz), `reward_resource` ledger `red_packet_sender_reward`, `red_packet_send` audit, `notify_resource_update` + `notify_red_packet_user_info` push. Cevapta `world_index` yoksa alan hiç gönderilmez (client nil kontrolü).
  - `req_red_packet_refresh` (17174): kanal başına `refresh` sn cooldown (16877), aktif + süresi dolmamış + bitmemiş paketler, `id_lst` tip filtresi; alliance kanalında aid eşleşmesi (16882), dünya kanalında `world_index`; `notify_red_packet_user_info` push.
  - `req_red_packet_get_brief` (17176): `is_get` / `left_count` (16880 süre dolmuş, 16878 yok, 16882 aid). `req_red_packet_get_detail` (17175): `info=[{uid, info:[amount, ts]}]` talep sırasıyla, 7 gün saklama boyunca okunur. `req_red_packet_exist` (17177): yalnız bu kullanıcı için alınabilir paket varsa `is_exist=true` (kendi paketi, alınmış, süresi dolmuş/bitmiş, yanlış aid, dünya Fırın<10, günlük limit dolu hariç).
  - `req_red_packet_get` (17173): kendi paketi → 16887; süre dolmuş → 16880; bitmiş → 16881; tekrar → 16879; günlük tip limiti → 16876; dünya kanalı Fırın < 10 → 3503; aid uyuşmazlığı → 16882. Pay, `single_reward_limit` içinde rastgele seçilir ve kalan haklar için `[min,max]` fizibilitesi korunur; son hak tam kalanı alır → tüm payların toplamı `reward` (tüm 25 config için deterministik test). Kaynak `reward_resource` ledger `red_packet_get`, `claimers`/`claim_order`, günlük tip sayacı (alliance + world ortak), `red_packet_get` audit, `notify_resource_update` + `notify_red_packet_user_info` push; paket bitti ve o kanal/tip için alınabilir paket kalmadıysa `notify_red_packet_get_finish`.
  - `tick`: UTC gün değişiminde günlük sayaç sıfırlama + `notify_red_packet_user_info`; süresi dolan paketleri `expired_notified` işaretleyip gerekirse `notify_red_packet_get_finish`; `save_time` (7 gün) geçen paketleri `history`'ye arşivleme (`archived=true`, `red_packet_archive` audit).
  - `mock_server.py`: `red_packet` import + tick entegrasyonu; login init push sayısı değişmedi (fresh 56). `req_use_item` sarmalayıcısı: doğal hesapta `use_type=39` red packet item'ı jenerik sandık açma handler'ına düşerse 52 (`err_item_can_not_use`) döner, item tüketmez. Legacy (non-natural) tüm 8 handler orijinal `features_more` handler'larına delege eder.
- **Estimated / tek oyunculu sınır (dürüst):** Red packet'i gönderen kendi paketinden pay alamaz (client kendi paketini `Got` gösterir, sunucu 16887 döner). Tek gerçek hesap/tek uid olduğundan doğal solo oyunda gönderme, listeleme, brief/detail, exist, cooldown, limit ve restart akışları çalışır; başka uid'den gelen paketi alma yolu aynı `req_red_packet_get` handler'ıdır ve testlerde başka uid'li inbound paket fixture'ı ile doğrulanır (canlıda sahte NPC/rakip paket üretilmez). `guarant`/`original` ham alanlar korunur; resmi metindeki "Bonus Lucky Pouches %50" formülü client config'inden çözülemediği için bağlanmadı; `limit_send_world=0` olan türlerde açık dünya paylaşımı deterministik çalışır, ek bonus paket üretilmez. Küfür filtresi tablosu yok; özel dil 15 karakter limiti server'da genel 28 olarak uygulanır. 16874/16884/16885/16886/16888 hata kodları client/cross-server/özellikle tetiklenmeyen iç hatalar için tanımlıdır.
- **Test (`tools/test_natural_red_packet.py`):** **47** check PASS — config (global, 25 satır/tip dağılımı, item→config 1:1, örnek satırlar, chat/desc/error kodları); tüm 25 config için pay bölme invariant'ı (tam `times` pay, `[min,max]`, son kalan, toplam `reward`); fresh Fırın 1 init 56 + state yok; check_content (28/29/UTF-8/kontrol/boş); ittifaksız tüm handler'lar 16873 + state/audit/push yok, `req_use_item` 52 tüketimsiz; geçersiz kanal 3503; ittifak sonrası bilinmeyen config 16875, set-bypass item 620260 → 51; içerik 16871/16872, dünya yasak tip 3 → 16883; Normal gönderim (index 1, world_index yok, paket alanları, item -1, bonus [500,5000], günlük sayaç boş, `red_packet_send` audit, ledger `red_packet_sender_reward`, 3 push); dünya paylaşımlı Normal (index 2 + world_index w2, alias, içerik varsayılan); Furnace tip 3 (pool 5000/10 [50,1250], world yok); refresh (tip filtresi, içerik yalnız özelde, mid, cooldown 16877, dünya kanalı bağımsız cooldown, boş liste); exist kendi paketlerinde false; kendi paketi get (alliance+world) 16887 no push/audit; brief/detail kendi; yanlış kanal indeksi 16878; inbound paket (uid 200217908) exist/brief/detail; ilk claim (random pay, packet 9/pool-amount, claimer, günlük {1:1}, resource+user_info push, audit+ledger); sonrası brief/detail/exist; tekrar 16879; 9 ek claim → günlük {1:10}, 11. → 16876; yanlış aid 16882 (get/brief/detail/refresh/exist dışı); süre dolmuş 16880 (brief/claim, detail hâlâ okunur); 7 gün verisi dolmuş 16878; dünya paketi world_index ile refresh/exist; Fırın 5 → 3503 (mutasyonsuz), Fırın 10 + sonraki UTC gün → başarılı claim + günlük {1:1}; dünya refresh cooldown; SQLite/JSON restart tüm state/kaynak/backpack/audit kalıcı; ayrı state'te 1 haklı paket tam kalan 1234 ödeme + `finished` + `notify_red_packet_get_finish`, tekrar 16881; tick aynı gün sessiz, sonraki gün reset+expire push, ikinci tick sessiz, 7 gün sonra 2 paket `history` + 2 `red_packet_archive` audit; legacy delegasyon; gerçek TCP (send code 0 + push'lar + audit, refresh, kendi get 16887, restart kalıcı).
- **Regresyon:** 34 `test_natural_*.py` tamamı PASS — Red Packet 47, Infinite Box 35, Truck Escort 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60 (×2 dosya), Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8; `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086 (boş istekte red packet iş hata kodları 52/16871..16888 allowlist'e eklendi; doğal smoke state değişim listesinde red_packet yok); `audit_natural_freebies.py red_packet` ve `req_use_item` temiz (çıktısız, exit 0); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS.
- **Limitler / dürüst notlar:** Doğal solo oyunda kendi paketini alma yoktur (16887); inbound claim yolu test fixture'ı ile doğrulanmıştır, canlı çok hesaplı oyuncu yoktur. `guarant`/`original` bonus paket formülü ve küfür filtresi bağlı değildir; özel dil 15 karakter limiti yerine genel 28 uygulanır. Kalan işler: diğer küçük etkinlik aileleri (Puzzle, Thanksgiving, Find Goods vb.), tam `battle_report`; Android doğal Fırın 1 E2E, Showdown `UpdateRank` ve canlı 30101 güvenli restart beklemede (PID 16332 ve cihaz oturumuna dokunulmadı).

- **Push:** `0eb7c27` — Red Packet / Lucky Pouch (8 req) modül + config + test 47 (31.12.2026).

### 44) Lost Treasurebox / FiveDaysRecharge (activity tip 2706) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2706001]`: tip 2706, `activity_name="lost_treasurebox_ui_1"`, `duration=[518400,0]` (6 gün); `activity_prefab[2706002]`: tip 2706, aynı isim, `duration=[604800,0]` (7 gün, BuildMeta default), `func_des=45`, `calendar_show_reward=[500240,600024,200105,100004]`. `lost_treasurebox` 7 grup: grup 8 prefab 2706001 `[24,1,999999]` (fallback), grup 9 `[23,1,69]` (gün 1-69), grup 10 `[91,70,154]` (70-154), grup 11 `[24,155,224]` (155-224), grup 12 `[24,225,322]` (225-322), grup 13 `[24,323,448]` (323-448), grup 14 `[24,449,999999]` (449+); `calendar_show` grup 9 `[500220,510001,500231,500240]`, grup 10+ default `[100081,500220,510001,500240]`. `lost_treasurebox_conf`: tek satır `condition=[3000000]` (client `GetRewardOrder` toplam recharge >= eşikte `order_2`; grup 8..14'te `order_1==order_2`). `lost_treasurebox_gift`: 14 satır × 5 `daily_gift_unlock` (grup id satırı doğrudan indeksler: grup 9 `4011841,4011851,4011861,4011871,4011881`; grup 14 `4012091..4012131`). `lost_treasurebox_grand_prix`: grup 8..14 satırları `reward` seçim havuzu ([item,count] çiftleri), `reissue_reward` (ilk ödül çifti), `order_1/order_2` (UI döngü indeksleri, eşit); ör. grup 8 `500220x40,200103x120,510001x35,500231x70,500240x35,600020x10000`, grup 9 `... 600020x12500 ... 600023x150`, grup 14 `100081x500 ...`. `gift_config`: gruplar 8..14 için 35 paket, hepsi `payment_id=110499` (`payment_config`: `price=4.99`, `cents=499`, `google/ios_payment=com.gof.whiteoutsurvival.gem05`), gerçek `gift_reward` çiftleri (ör. 4011841 `101x2500,200103x30,500231x8,620001x25,100103x20`). `systemconfig.lost_treasurebox`: `mail_id=10079`, `day_gift=800601`. `drop_conf[800601]`: 10 ağırlıklı `[item,count,weight]` (toplam 10000; %10/10/2/12/12/12/12/10/10/10; son giriş `100002 x5`). `game_proto_errcode`: 10501 `err_lost_treasurebox_already_get`, 10502 `err_lost_treasurebox_conf_not_exist`, 10503 `err_lost_treasurebox_gift_first`.
- **Config (`tools/gen_lost_treasurebox_config.py` → `tools/lost_treasurebox_config.json`):** `meta` (schedule_estimated true + kurallar), `schedule` (28 gün döngü, +7 gün offset → sunucu günü 8 penceresi; estimated), `system` (mail_id 10079, day_gift 800601), `conf`, `activity_prefabs` (2706001/2706002), `groups` 7, `gift_unlock` 14×5, `gift_packs` 35, `grand_prix` 7 (8..14), `drop` 10 giriş, `errors` 3.
- **Modül (`tools/lost_treasurebox.py`):** doğal state `data["lost_treasurebox"]` (`id`, `group_id`, `cycle_start`, `start_ts`, `end_ts`, `serial_no`, `daily_reward_get_ts`, `purchase_mark`, `receive_grand_reward`, `select_grand_reward_id`, `claims[]`, `purchase_log[]`, `history[]` son 12, `reissue_mail_sent`/`reissue_mail_id`, `archived`/`archived_ts`, zaman damgaları).
  - `server_day` (hesap açılışı UTC gece yarısı), `group_for` (config sırasıyla son eşleşen satır: gün aralığı grupları 9..14 fallback grup 8'i ezer), `cycle_for` (28 gün çözümlenmiş tahmini çevrim; pencere `cycle_start+7g` başlar, grup penceresi başında sabitlenir, süre prefab süresidir: 2706002 7 gün / 2706001 6 gün; `serial_no=çevrim+1`), `eligible`, `activity_cfg`, `info_payload`.
  - `req_lost_treasure_get_daily_reward` (12901): açık pencerede UTC günü başına 1 kez; drop 800601 ağırlıklı seçim → `experts._grant_pairs` (ledger `lost_treasurebox_daily_reward`, item backpack), `daily_reward_get_ts`, `claims[]`, `lost_treasurebox_daily_reward` audit, kaynak/backpack + `notify_lost_treasure_info` push; aynı gün tekrar → 10501, state/audit/push yok. Açık değilse 3503; yanlış id → 10502.
  - `req_lost_treasure_set_grand_idx` (12903): `item_id` grup `grand_prix.reward_item_ids` içinde değilse 10502; grand zaten alınmışsa 10501; aynı değer no-op; `select_grand_reward_id`, `lost_treasurebox_set_grand_idx` audit + info push.
  - `req_lost_treasure_get_grand_reward` (12902): item havuzda değilse 10502; zaten alınmışsa 10501; 5 günlük paketin tamamı `purchase_mark` içinde değilse 10503 `gift_first`; yalnızca seçilen ödül çiftini (`[item,count]`) `experts._grant_pairs` ile verir (ledger `lost_treasurebox_grand_reward`), `receive_grand_reward` ve `select_grand_reward_id` = item_id, `claims[]`, audit, kaynak/backpack + info push; cevap yalnız `code` (client seçilen item'ı kendi animasyonuyla gösterir).
  - `apply_purchase(st, gift_id, activity_id, payment_id, now)` iç hook (client protokolünde satın alma request'i yok; client `PayCtrl/GiftCtrl` ile gerçek para `payment_id=110499` kullanır): aktivite/ grup / sekme günü (`start_ts+(gün-1)*86400`) / `payment_id` / kopya satın alma doğrulaması; `gift_reward` çiftlerini `experts._grant_pairs` (ledger `lost_treasurebox_purchase`) ile verir, `purchase_mark[gift_id]=true`, `purchase_log[]`, `lost_treasurebox_purchase` audit; `purchase_pushes(res)` → `notify_resource_update`/`notify_backpack_update`/`notify_lost_treasure_purchase {id,gift_id}`/`notify_lost_treasure_info`. Client handler olarak kayıtlı değildir; testlerde doğrulandı (sahte satın alma yok).
  - `tick`: `end_ts` sonrası açık state'i `history`'ye arşivler (`lost_treasurebox_archive` audit); 5 paket de alınmış ve grand ödül alınmamışsa `grand_prix[group].reissue_reward` ile `systemconfig.mail_id=10079` posta oluşturur (30 gün deadline, `lost_treasurebox_reissue`, `lost_treasurebox_reissue_mail` audit, `notify_new_mail_syn` cover push); ikinci tick posta tekrarlamaz. Kısmi alımda posta yok.
  - `init_pushes`: doğal + açık pencerede read-only `notify_lost_treasure_info` (gün 1'de 56 push tabanı korunur, state oluşmaz); `mock_server.py` import + init + tick entegrasyonu. Legacy (non-natural) 3 handler `features_more` `families.lost_treasure`'a delege eder.
- **Estimated / dürüst sınır:** 28 günlük çevrim ve +7 gün offset `estimated` (client config'te takvim yok; grup penceresi başında sabitlenir; gün aralıkları 9..14 tüm 1..999999 günlerini kapsadığından fallback grup 8 / 6 günlük 2706001 doğal akışta seçilmez, config ve `activity_cfg` ile korunur). `reissue_reward` postası anlamı `estimated` (grand ödül alınmadan biten ve 5 paket alınmış state'e ilk ödül çifti postalanır). Premium paketler gerçek para `payment_id=110499` (4.99 USD) gerektirir; ödeme sağlayıcısı/client satın alma protokolü yoktur, bu yüzden doğal solo oyunda günlük ücretsiz ödül ve grand seçimi çalışır, grand ödül alma `purchase_mark` 5 paket olmadan 10503 döner; `apply_purchase` yalnız iç hook/test kapsamındadır (sahte satın alma yapılmaz). `order_1/order_2` aynı; `conf.condition=3000000` toplam recharge eşiği aynı sıralamayı verir.
- **Test (`tools/test_natural_lost_treasurebox.py`):** **44** check PASS — config (prefab süreleri, gruplar, conf, gift_unlock, 35 paket/payment/gerçek ödüller, grand_prix havuz/reissue/order, drop 10 ağırlık toplam 10000, mail_id/day_gift, 3 hata kodu, ağırlıklı roll dağılımı); group_for gün bantları 1-69/70-154/155-224/225-322/323-448/449+; cycle_for gün7 kapalı/gün8 açık (serial1 grup9 2706002 7 gün)/gün15 kapalı/çevrim2 gün36; grup başlangıçları gün92→10, 176→11, 232→12, 344→13, 456→14, fallback 2706001 6 gün; eligible; init_pushes gün1 56, gün7 kapalı, gün8 read-only info state yok, gün92 grup10; açıkken yanlış id 10502 state/audit/push yok; kapalı gün7 3503; günlük ödül (drop + backpack + state + audit + push), aynı gün 10501 state sabit, sonraki UTC günü tekrar başarı; set_grand_idx geçersiz 10502, geçerli 510001→600020 audit+push, aynı değer no-op; 5 paket yokken grand 10503; iç satın alma hook doğrulamaları (grup dışı 10502, yanlış payment 10502, gün2 kilidi 3503, gün1 4011841 başarı + ledger 101+2500 + audit + `purchase_pushes` şeması, kopya 10501), T5'te kalan 4 paket → 5 mark/5 log/101+10000/200103+20/5 audit; grand geçersiz item 10502; grand 600020 → yalnız 600020x12500 (diğer havuz item'ları değişmez) + receive/select + audit + push; sonrası 10501; restart state/kaynak kalıcılığı; expiry tick grand alınmışsa arşiv ve posta yok, ikinci tick sessiz, sonraki çevrim init info read-only; ayrı state'te 5 paket alınıp grand alınmadan expiry tick → tek reissue postası (10079, 500220x50, cover push, audit), ikinci tick yok, `req_mail_receive` ile 500220x50 alma; kısmi 1/5 pakette posta yok; legacy delegasyon; gerçek TCP (gün8 açık init read-only, daily code0 + info push, tekrar 10501, set_grand_idx 510001, grand 10503, audit; restart daily ts/select kalıcı).
- **Regresyon:** 35 `test_natural_*.py` tamamı PASS — Lost Treasurebox 44, Red Packet 47, Infinite Box 35, Truck Escort 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8; Lost Treasurebox gün8-14/36-42/64-70 pencereleri nedeniyle `test_natural_arena_explore_cross` gün36 init 56→57, `test_natural_arena_slg` gün64 init 56→57 (2 kontrol), `test_natural_arena_slg_cross` gün64 TCP init 56→57 beklentileri güncellendi; `smoke_handlers.py` 2086/2086 legacy + `--natural` 2086/2086; `audit_natural_freebies.py lost_treasure` temiz (çıktısız exit 0); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS.
- **Limitler / dürüst notlar:** Premium satın alma gerçek para gerektirir ve client protokolü yoktur; doğal solo oyunda grand ödül için 5 paket alınamaz (10503), `apply_purchase` yalnız gelecekteki ödeme entegrasyonu/test hook'udur (sahte satın alma yok). `reissue` postası ve 28 günlük çevrim estimated. Kalan işler: diğer küçük etkinlik aileleri (Puzzle, Thanksgiving, Find Goods vb.), tam `battle_report`; Android doğal Fırın 1 E2E, Showdown `UpdateRank` ve canlı 30101 güvenli restart beklemede (PID 16332 ve cihaz oturumuna dokunulmadı).

- **Push:** `5dcb500` — Lost Treasurebox / FiveDaysRecharge (2706) modül + config + test 44 (31.12.2026).

### 45) Balloon / Dead Shot (activity 2965001, tip 2965) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2965001]`: tip 2965, `activity_name="balloon_ui_1"`, `duration=[863913600]` (~9999 gün, kalıcı), `priority=2`, `calendar_show_rule=0`, `open_condiftion=[]`. Resmi Dead Shot yardım merkezi: kalıcı mini oyun; ilk açılışta 1 ücretsiz deneme (`free_times=1`), 12 hedef; her sahnede 2 Chest Key sandığı açar ve sahneyi bitirir, 2 Point Upgrade sandık kalitesini 1 artırır (max 3 kez → 4 kalite), Point Boost (+1) sandık sayısını artırır; 1× (1 Shotchit) veya 5× (5 Shotchit, 5× ödül); 12 günlük giriş ödülü; harcanan Shotchit kademeleri (ücretsiz deneme sayılmaz). Resmi uygunluk: “Why don't I have the event? Requirements: Your Furnace must be Lv. 7 or above.”; “When will the Dead Shot event start? Once the server has been open for a certain number of days…”. `balloon_conf`: 5 grup (1..5), hepsi `activity=2965001`, `sign_time=1209600` (14 gün), `num=4`, `chest_level=4`, `num_super=9999`, `chest_level_super=4`, `times_if_infinite=true`. `balloon_point`: 1 Key (`type=1`, `multiple_num=0`), 2 Up (`type=2`, `multiple_num=0`), 3..6 Add (`type=3`, BuildMeta `multiple_num=1`, `point_prefab=balloon_point_3` vb.). `balloon_stage_type`: Free 0 (`cost=[700050,0]`), Normal 1 (`[700050,1]`), Boss 2 (`[700050,5]`). `BalloonDefine.StageScene[2965001]`: `needKey=2`, `needUp=2`, `chestCnt=4`, `pointCnt=12`, `coinTipNum=10`, `basePoint={Free:1, Normal:1, Boss:5}`, `ChestLevel={Green:1,Blue:2,Purple:3,Orange:4}`, `RewardType={Normal:0,Big:1,Super:2}`. `BalloonData`: başlangıç `chestLevel=1, chestNum=1, keyNum=0, upNum=0`; point1 `keyNum++` (2 olunca `Result`); point2 `upNum++` (2 olunca ve `chestLevel<4` ise `chestLevel++`, `upNum=0`); diğer pointler `chestNum += multiple_num`; `rewardType=Big` (chestNum≥`num` ve chestLevel≥`chest_level`), `Super` (chestNum≥`num_super` ve chestLevel≥`chest_level_super`). `balloon_daily_sign`: 60 satır = 5 grup × 12 gün; ör. gün 1 `700050x1`, gün 2 `600046x1`, gün 3 `600022x1`, gün 4 `200103x1`, gün 5 `500231x1`, gün 6 `115x300`, gün 7 `700050x1 + 500220x1`, gün 8 `600046x1`, gün 9 `500231x1`, gün 10 `700050x1`, gün 11 `100004x1`, gün 12 `700050x2 + 500240x1 + 510001x1`. `balloon_reward`: 20 satır = 5 grup × 4 sandık seviyesi → drop id `100g00l` (grup1 `1001001..1001004`, grup5 `1005001..1005004`). `balloon_drop`: 250 ağırlıklı satır (drop başına 10/13/14 giriş), her drop id toplam `rates=10000`; `if_super_reward` “lucky” girişler (seviye 1..4 için süper ağırlık %6 / %13.5 / %29 / %62.5 = 600/1350/2900/6250). `balloon_extra_reward`: 20 eşik `consume` = 5,10,30,60,90,120,150,180,210,240,270,300,360,420,480,540,600,700,800,1000; BuildMeta default `activity=2965001`, `reward=[600047,2]` (240 ve 300 satırları bu default’u kullanır; 5→`500231x1`, 10→`600046x3`, 60→`306542x1`, 150→`510001x2`, 240/300→`600047x2` vb.). `systemconfig.balloon`: `max_balloon_idx=12`, `loop_sign_day=14`, `max_sign_day=12`, `max_level_record_num=100`, `key_num=2`, `max_box_level=4`, `coin_id2num={2965001:[700050,10]}` (1 Shot Token = 10 exchange coin). Hatalar: 40501 cost_not_enough, 40502 free_not_enough, 40503 reward_already_get, 40504 level_not_in_time, 40505 level_repeat_click, 40506 level_repeat_start, 40507 level_not_in_level. Proto: 7 client req (`req_balloon_sign_reward` 20751, `req_balloon_start_level` 20752, `req_balloon_hit` 20753, `req_balloon_coin_exchange` 20754, `req_balloon_panel` 20762, `req_balloon_sign_reward_all` 20763, `req_balloon_coin_exchange_all` 20764) + one-way `watch_balloon_level_reward_records` 20760 / `rsp_watch_balloon_level_reward_records` 20761; notify: `notify_balloon_data` 20755, `notify_balloon_level_end` 20756, `notify_balloon_sign` 20757, `notify_balloon_exchange_num` 20758, `notify_balloon_level_reward_records` 20759, `notify_balloon_add_level_record` 20761. `balloon_stage` ham tablosu 8 satır (tip 0/1, her tip ağırlık toplamı 10000, `point_get` çiftleri; BuildMeta default `rate=2000, activity=2965001, type=1`) config’te `stage_table` olarak korunur; client’ta okuyucusu yoktur ve server semantiği çözülememiştir → board üretiminde kullanılmaz.
- **Config (`tools/gen_balloon_config.py` → `tools/balloon_config.json`):** `meta` (`schedule_estimated=true` + kurallar), `activity`, `client_constants`, `conf` 5, `points` 6, `stage_types` 3, `sign` 5×12, `rewards` 20, `drops` 20 (250 giriş), `extra_rewards` 20, `stage_table` 8, `system`, `errors` 7. BuildMeta default’ları `slot1` tabloları için manuel uygulanır; `balloon_daily_sign` `slot2` olduğundan `parse_lua_data` default’ları verir.
- **Modül (`tools/balloon.py`):** doğal state `data["balloon"]` (`id`, `free_times`, `panel`, `exchange{accumulate_coin_num,exchanged[]}`, `sign{cycle_index,group,start_time,sign_day,rewarded_day[]}`, `in_level`, `level`/`null`, `level_records[]`, `records[]` (küresel sadece kendi gerçek Big/Super sonuçları), `next_record_id`, `claims[]`, `history[]`, `created_ts`, `updated_ts`).
  - **Uygunluk:** `eligible(data, now)` = doğal hesap + Fırın (bina 301) `>= 7` (resmi) + sunucu günü `>= 8` (ESTIMATED; resmi metin belirli gün sayısı vermez; F1/gün1 taze hesap 56 push tabanında kalır). Uygun olmayan hesapta tüm ballon req’leri 3503 döner, state/audit/push yok; `init_pushes` boştur.
  - **Döngü (ESTIMATED):** 14 günlük sunucu geneli döngü çapası = sunucu gün 8 UTC gece yarısı (`cycle_anchor`); `cycle_index = floor((now-anchor)/14g)`, `group = min(5, cycle_index+1)`, `sign_day = min(cycle günü, 12)`, `start_time = anchor + cycle_index*14g`; yeni döngüde `rewarded_day=[]`; grup değişiminde `panel=false` (client `curGroup>1 && !hasUpdatePanel` iken `req_balloon_panel` çağırır ve yeni ödül popup’ını açar); aynı grupta yeni 14 günlük döngüde panel korunur. İlk uygun gün (gün 8) grup 1 / gün 1 / `free_times=1`.
  - **`req_balloon_start_level`:** tip 0/1/2 doğrulanır (bilinmeyen tip 40504); `in_level` ise 40506; tip 0 `free_times>0` ister (yoksa 40502, tüketmez) ve 0 maliyetlidir; tip 1/2 Fırın’dan `cost_num` (1/5) `700050` düşer (yetersizse 40501, mutasyonsuz) ve `exchange.accumulate_coin_num += cost_num*10` (`coin_id2num`), `notify_backpack_update {type:del}` + `notify_balloon_exchange_num {id,num}` push edilir; `free_times` yanıtta döner; board üretilir: resmi kurallara göre 12 hedef = 2 Key (point 1) + 6 Up (point 2) + 4 Point Boost (point 3,4,5,6; hepsi `multiple_num=1`) rastgele karıştırılır; `base_point` = 1 Free/Normal, 5 Boss; level `key_num=0, up_num=0, chest_level=1, chest_num=1, reward_type=0, opened={}, start_ts`; `balloon_start_level` audit (board, stage_type, cost, free, base_point).
  - **`req_balloon_hit`:** `in_level` değilse 40507; `balloon_index` 1..12 değilse 40504; açılmış indeks 40505; board’daki point açılır (`opened[str(idx)] = point`), client `BalloonData.SetLevelPoint` ile birebir sayaç güncellemesi (2 Key→bitiş, 2 Up→chest_level+1 max 4 ve up_num=0, Add→chest_num+=1, Big/Super koşulları). Bitişte: `chest_num` adet ağırlıklı çekiliş `balloon_drop[balloon_reward[group][chest_level]]` (`rates` toplam 10000; süper girişler normal ağırlık içinde); `experts._grant_pairs` ile `count * base_point` kadar gerçek ödül (kaynaklar `resources` + `balloon_level_reward` ledger, itemlar backpack; `notify_resource_update`/`notify_backpack_update` add); `notify_balloon_level_end {id,group,rewards}` **base** sayılarla push edilir (client Boss’ta `basePoint` ile çarpar, sunucu da `basePoint` ile verir); kişisel `level_record` (`level_type, box_level, box_num, item_list=base, big_reward, ts, group, super_reward_idx`) `level_records`’a eklenir (en fazla `max_level_record_num=100`) ve `notify_balloon_add_level_record {level_record}` ile push edilir; `reward_type>=1` (Big/Super) ise kendi gerçek sonucundan küresel `balloon_reward_record` (`uid=MOCK_UID`, `nick_name`, `abbr`, `box_level`, `multi=chest_num`, `group`, `item_list=base`, `record_id` artan, `super_share=Super`, `level_type`, `record_ts`) üretilir, `records` (son 50) + `notify_balloon_level_reward_records {id,records:[rec]}`; `in_level=false`, `level=null`; `balloon_level_end` audit (drop_id, base_point, reward_type, rewards_base, rewards_granted, res_add, bag_add, global_record) + `claims[]`.
  - **`req_balloon_sign_reward` / `req_balloon_sign_reward_all`:** gün 1..12 ve `sign_day` üstü 40504; zaten alınmış 40503; config `balloon_daily_sign[group][day].reward` çiftleri `experts._grant_pairs` (ledger `balloon_sign_reward` kaynaklar için; itemlar backpack), `rewarded_day` sıralı, kaynak/backpack push, audit (`balloon_sign_reward` / `balloon_sign_reward_all` gün listesi). Tek gün çekimi ve kalan tüm günleri toplu çekme; çift ödül engelli.
  - **`req_balloon_coin_exchange` / `req_balloon_coin_exchange_all`:** eşik `balloon_extra_reward.consume` (5..1000); bilinmeyen eşik 40504; `accumulate_coin_num < eşik` 40501; zaten alınmış 40503; `exchange_all` `<= accumulate_coin_num` ve alınmamış tüm eşikleri sırayla çeker (yoksa 40503); ödüller `experts._grant_pairs` (ledger `balloon_coin_exchange`), `exchanged` sıralı, resource/backpack push, audit (`balloon_coin_exchange` / `balloon_coin_exchange_all` consume/granted listesi). Ücretsiz deneme coin kazandırmaz (0×10).
  - **`req_balloon_panel`:** panel zaten true ise no-op code 0; değilse true + `balloon_panel` audit.
  - **`watch_balloon_level_reward_records` / `rsp_watch_balloon_level_reward_records`:** `record_id`’tan büyük küresel kayıtlar yeniden eskiye `notify_balloon_level_reward_records` ile push edilir (en fazla 20), `rsp` ack code 0; uygun olmayan/yanlış id 3503; legacy non-natural’da orijinal handler yoksa protokol default code 0 korunur.
  - **`tick`:** uygun hesapta günlük `sign_day` artışında `notify_balloon_sign {id,sign_group,sign_day}`; döngü/grup değişiminde `rewarded_day=[]`, grup değişiminde `panel=false`, `notify_balloon_data` tam payload push; aynı gün sessiz. `init_pushes`: uygun doğal hesapta read-only `notify_balloon_data` (state oluşturmaz; F1/gün1 56 push korunur, uygun hesapta +1 push; `level_data` sadece `in_level` ise `{group,type,play_data:{data:[{idx,point}]}}`). `mock_server.py` import + `make_init_pushes` + tick entegrasyonu. Legacy (non-natural) 7 eski req `features_more` handler’larına delege edilir; watch/rsp code 0.
- **Estimated / dürüst sınır:** `MIN_SERVER_DAY=8` ve 14 günlük döngü çapası (sunucu gün 8 UTC gece yarısı) `estimated` (resmi yardım yalnız “belirli bir gün sayısı” der); grup ilerleyişi `min(5, cycle_index+1)` `estimated` ve 5 grubun giriş ödülleri config’te birebir aynıdır. Board yerleşimi: hedef kompozisyonu (2 Key + 6 Up + 4 Boost) resmi kurallar + client `BalloonData` sayaçlarından; boost 3..6 mekanik olarak özdeş (+1) ve karıştırılır; karıştırma sırası sunucu RNG’sidir. `balloon_stage` ham 8 satırı (`rate`/`type`/`point_get`) `stage_table` olarak korunur fakat client’ta okuyucusu yoktur, server semantiği bilinmediğinden board üretiminde kullanılmaz (uydurulmadı). `super_reward_idx` 1-tabanlı süper giriş gelen toplu ödül indeksleri olarak yorumlandı (`estimated`). Küresel kayıtlar yalnız kendi gerçek Big/Super sonuçlarından oluşur; sahte oyuncu/NPC kaydı üretilmez, bu yüzden tek hesaplı oyunda küresel kayıt listesi yalnız kendi kayıtlarını içerir. `roller` client `BalloonData`’nın point==2 için `== needUp` ve chest_level>=4 kontrolü ile birebir uyumludur.
- **Test (`tools/test_natural_balloon.py`):** **158** check PASS — config (activity, conf 5×14g, point türleri, stage_type maliyetleri, 60 giriş satırı + örnek günler, 20 reward → 20 drop, 250 drop girişi/10000/`super_rate` 600/1350/2900/6250, 20 ek ödül eşiği + default 600047x2, stage_table 8 satır, system sabitleri, 7 hata kodu, client sabitleri); uygunluk (F1 gün1 56 push/state yok, gün7 F7 kilit, gün8 F6 kilit, gün8 F7 +1 push ve schema encode/read-only, gün8 grup1 gün1, gün22 grup2 gün1); panel (set/idempotent/audit); giriş (gün 1/2/0/13 hataları, tek gün ve all çekimleri, tam config ödülleri, 115x300 ledger, audit, rewarded_day, gün 8 tek, gün 9..12, gün 13/14 cap 12, gün 36 grup3 reset + panel reset, grup 4→5 geçişi panel reset, grup 5 döngü reset panel korunumu); oyun (ücretsiz başlangıç, board kompozisyonu 2/6/4, 2 Key bitişi, Up 1→4 max, Add +1, Big eşiği, base reward + grant eşitliği, ledger, 100 kayıt sınırı, Big/Super küresel kayıt/super_share, boss basePoint 5 → 5× grant, boss audit, free/normal/boss maliyetleri 0/1/5, 40501/40502/40504/40505/40506/40507, 3503 yanlış id); watch (0/1 record_id, rsp, yanlış id); exchange (3 boss = 15 token → 150 coin, 40501/40503/40504, all 5..150 tam ödül/audit, tek 5/tekrar/10, ücretsiz 0 coin); restart (mid-level opened/key/up, init `level_data`, devam eden hit, audit/SQLite ledger kalıcılığı); legacy delegasyon (7 req `_ORIG`, non-natural state/legacy code 0 watch); tüm C2S/S2C push şemaları. Ek olarak gerçek TCP login/panel/sign/start/hit/watch smoke PASS (uygun hesap, `notify_balloon_data` init dahil).
- **Regresyon:** 36 `test_natural_*.py` tamamı PASS — Balloon 158, Lost Treasurebox 44, Red Packet 47, Infinite Box 35, Truck Escort 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8. Uygun Fırın≥7 hesaplarda +1 `notify_balloon_data` nedeniyle `test_natural_unlock_module` 63→64 (2 kontrol) ve `test_natural_refine_science` 64→65 / 65→66 güncellendi; taze F1 testleri 56’da kaldı. `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py balloon` temiz (çıktısız, exit 0); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS.
- **Limitler / dürüst notlar:** Sunucu gün 8 eşiği ve 14 günlük döngü çapası `estimated`; 5 grup giriş içeriği aynı olduğundan grup ilerleyişi yalnız drop tablosu (`100g00l`) ve popup/panel davranışını değiştirir. `balloon_stage.point_get` semantiği client’tan çözülemedi → kullanılmadı. `super_reward_idx` yorumu `estimated`. Tek gerçek hesap olduğundan küresel kayıt akışı yalnız kendi Big/Super sonuçlarıyla çalışır (canlı çok hesaplı yarış yok). Canlı 30101 (PID 16332) ve cihaz oturumu kesilmedi; Balloon modülü diskte/repoda olup bir sonraki güvenli restart’ta yüklenir. Kalan işler: diğer küçük etkinlik aileleri (Puzzle, Thanksgiving, Find Goods vb.), tam `battle_report`; Android doğal Fırın 1 E2E, Showdown `UpdateRank` ve canlı 30101 güvenli restart beklemede.

- **Push:** `ccec2b7` — Balloon / Dead Shot (2965001 / tip 2965) modül + config + test 158 (31.12.2026).

### 46) Souvenir / Birthday Card (630001..630020; proto 20371/20372/20391) — 31.12.2026
- **Client kanıtı:** `game_config_default_souvenir` sayısal anahtarlı 20 kart 630001..630020; `ConfigMeta.BuildMeta(slot1, ...)` default’ları: `type=2023`, `card_title="card_title_01"`, `desc_titile="souvenir_title_01"`, `desc_sign="hero_name_50012"`, `desc_txt="souvenir_desc_01"`, `Npc_photo="birthdaycard_bg_007"`, `red_packet=0`, `reward_1=[100004,1,510001,10,500220,2,200105,1]`, `reward_2=[100004,2,510001,20,500220,2,200105,1]`, `reward_3=[100004,3,510001,30,500220,2,200105,1]`. Override satırları: 630002 `type=2024, card_title_02, desc_sign=hero_name_50006, desc_txt=souvenir_desc_02`; 630003 `type=2025, card_title_03, desc_sign=hero_name_50011, desc_txt=souvenir_desc_03`; 630004 `type=2026, card_title_04, desc_sign=hero_name_50009, desc_txt=souvenir_desc_04, red_packet=620285`; 630005 `type=2027, card_title_05, desc_txt=souvenir_desc_05, red_packet=620306`. Boş satırlar 630006..630020 BuildMeta default’larını miras alır (`type=2023`, default metinler, `red_packet=0`, default `reward_1/2/3`). `item_config` 630001..630020: `use_type=31` (`ItemUseType.SOUVENIR`), `quality=5`, `use_limit=0`, `use_way=[7]`, `result_condition=[]`, `item_type=0` → backpack koleksiyon kartı; `BackpackHelper` doğrudan `BirthdayCardView` açar, `req_use_item` ile tüketilmez. Hatalar: 16701 `err_souvenir_not_exist`, 16702 `err_souvenir_not_get_reward`, 16703 `err_souvenir_already_get_reward`. Proto: `req_souvenir_get_reward` 20371 `{item_id,index}`→`{code}`; `req_souvenir_get_birthday_wish` 20372 `{item_id}`→`{code,lst:[birthday_wish{uid,wish_id,name,abbr}]}`; `notify_souvenir_info` 20391 `{info:{reward_info:[get_reward_info{item_id, reward_info:[{index,is_get}]}]}}`. Client `BackpackCtrl`: `OnNotifySouvenirInfo` `souvenir_info=info.reward_info`; `OnResGetSouvenir` başarıda `souvenir_info[item_id][index]=true` + `SOUVENIR_GET_REWARD_SUCCESS`; `OnResGetWish` `SOUVENIR_GET_WISH_REWARD` ile `lst` gönderir. `BirthdayCardView`: 3 kutu (`BtnBox1..3`) `IsGetSouvenir(item_id,box)` false ise `ReqGetSouvenir(item_id,box)`; `GetSouvenirReward` `souvenir[item_id]["reward_"..index]` ödülünü açar; `BtnCake` `souvenirCfg.red_packet` item’ını (varsa) açar; `BtnRedPacket` `BirthdayWishRecordView` açar → `ReqGetWish(itemID)`. `BirthdayWishRecordView`/`BirthdayWishRecordItem`: her kayıt `ui d=uid`, `name`/`abbr` ile oyuncu, `wish_id` `red_packet_chat[wish_id].chat_desc` metni. `red_packet_config`: item 620285→config 22, 620306→config 25, ikisi de `red_packet_type=4` (birthday), `chat_tips=[1..15]`; `red_packet_chat` 15 satır `souvenir_chat_01..15` → `wish_id` 1..15.
- **Config (`tools/gen_souvenir_config.py` → `tools/souvenir_config.json`):** `meta` (`birthday_wish_estimated=true`, kurallar, notlar), `items` 20 (tip/metinler/red_packet/red_packet_config_id/red_packet_type/rewards 1..3 çiftleri), `item_use` (`use_type=31`, 20 id, kalite 5, use_limit 0, use_way [7]), `wishes` 15 (`1..15` → `souvenir_chat_01..15`), `errors` 3. BuildMeta default’ları `slot1` sayısal tablosu için manuel uygulanır; `red_packet_config.json` ile 620285/620306 tip 4 ve chat_tips 1..15 çapraz doğrulanır.
- **Modül (`tools/souvenir.py`):** kalıcı state `data["souvenir"]` = `{reward_info:{item_id:{index:true}}, wish_records:{item_id:[{uid,wish_id,name,abbr}]}, claims[], created_ts, updated_ts}`.
  - `req_souvenir_get_reward`: bilinmeyen item veya kutu indeksi 1..3 dışı → 16701; kart backpack’te yoksa (`item_count(item_id)<=0`, kilit altında tekrar doğrulanır) → 16702; kutu zaten alınmışsa → 16703 (mutasyon/audit/push yok); aksi halde `souvenir[item_id].reward_<index>` çiftleri `experts._grant_pairs` (ledger `souvenir_reward`; mevcut tüm satırlar backpack item’ı olduğundan ledger satırı oluşmaz, itemlar `notify_backpack_update add` ile push edilir) verilir, `reward_info[item_id][index]=true`, `claims[]` (son 200), `souvenir_get_reward` audit (önce/sonra reward_info, type, rewards, res_add/bag_add, card_consumed=false, ledger_reason), `st.save()`; push’lar: resource/backpack add (varsa) + `notify_souvenir_info` (güncel `reward_info`, client `souvenir_info` tablosunu her durumda başlatmak için) → cevap `{code:0}`. Kart item’ı tüketilmez; kutu başına tek hak, çift ödül engelli.
  - `req_souvenir_get_birthday_wish`: bilinmeyen item → 16701; kart sahiplenilmemişse → 16702; aksi halde `wish_records[item_id]` içinden geçerli `wish_id` (1..15), `uid>0`, tekrarsız uid kayıtları `birthday_wish` listesi olarak döner (`souvenir_chat_01..15`); state yoksa/ kayıt yoksa `{code:0,lst:[]}` (read-only). `red_packet_type!=4` kartlarda her zaman boş liste.
  - `record_birthday_wish(data, item_id, uid, name, abbr, wish_id=None)`: çok hesaplı/gelecek için iç hook; yalnız `red_packet_type==4` kart (630004/630005), `uid>0`, uid başına tek kayıt, `wish_id` verilmezse `chat_tips` 1..15’ten RNG seçimi; geçersizde `None`. Sunucu doğal tek hesapta sahte NPC/oyuncu kaydı üretmez.
  - `init_pushes`: doğal hesapta kart (630001..630020) backpack’te varsa veya souvenir kaydı varsa read-only `notify_souvenir_info` (state oluşturmaz; taze hesap 56 push tabanında kalır, kart/kayıt varsa +1 push). `notify_souvenir_info` push’u claim sonrasında da gönderilir.
  - `req_use_item` guard: doğal hesapta item 630001..630020 için `{code:52, result:[]}` döner, kart tüketilmez/ödül verilmez; red packet guard’ının üzerine zincirlenir (620285 gibi maddelerde 52 korunur), non-natural’da orijinal zincire geçer.
  - Legacy (non-natural) 2 req `features_more` handler’larına delege edilir; `mock_server.py` import + `make_init_pushes` entegrasyonu (tick gerekmez).
- **Estimated / dürüst sınır:** `birthday_wish` kayıtları gerçek başka oyuncuların doğum günü pasta red packet’ini (620285/620306) almasıyla oluşur; tek gerçek hesaplı doğal oyunda başka oyuncu claim’i olmadığından `req_souvenir_get_birthday_wish` doğal olarak `lst=[]` döner; `record_birthday_wish` test/fixture ve gelecek çok hesaplı entegrasyon hook’udur (sahte NPC hayranı üretilmez). Kartların doğal elde edilme kaynağı (hediye/posta/etkinlik paketi) bu modülün dışındadır; config’te kart için drop/ödül kaynağı yoktur, sahte grant yapılmaz. Varsayılan `reward_1/2/3` tamamen backpack item’larıdır (100004/510001/500220/200105), bu yüzden varsayılan kartlarda `resource_ledger` satırı oluşmaz; ileride kaynak içeren satır gelirse `experts._grant_pairs` `souvenir_reward` reason’ı ile ledger’a yazar. 630006..630020 boş satırları BuildMeta default’uyla `type=2023`/default ödüller alır (client config davranışı).
- **Test (`tools/test_natural_souvenir.py`):** **61** check PASS — config (20 kart, BuildMeta default’ları + 630006..020, 630002/3 override, 630004/5 birthday red packet 620285/620306→22/25 tip4, item_use use_type31/quality5/limit0/use_way[7], 15 wish, 3 hata, C2S/S2C şemaları); taze F1 56 push + state yok; sahipsiz get_reward/get_wish 16702, bilinmeyen item 16701, mutasyon/audit/push yok; 630001 sahiplenince +1 `notify_souvenir_info` read-only boş reward_info, 56→57; geçersiz kutu indeksi 0/4 → 16701 state yok; 630001 3 kutu ayrı ayrı: exact reward_1/2/3 backpack deltaları, kart tüketilmedi, backpack+info push’ları, kümülatif 100004+6/510001+60/500220+6/200105+3, kopya 16703 (push/audit/ödül yok), audit detayları (item/index/rewards/card_consumed false/ledger_reason), 3 claim state’i, varsayılan item-only için ledger satırı yok; çoklu kart 630001/630004/630005, 630001+630005 kutu1, solo doğum günü dilek listesi boş, sahipsiz 16702; `record_birthday_wish` (630004 uid 200217908 wish 1..15, ikinci uid 7, kopya uid/geçersiz wish/non-birthday kart/uid0 red), `get_birthday_wish` 2 kayıt şeması, 630005 boş, init notify sadece reward_info; 630002 kutu2 default reward_2 ve sıralı info; `req_use_item` 630004 → 52 tüketimsiz, 620285 → 52 guard zinciri korunur, sonrasında 630004 claim çalışır; restart (reward_info 630001 3 kutu + 630005 kutu1, 4 claim, 2 wish kaydı, init notify, wish yanıtı [3,9], kopya 16703, yeni claim 630005 kutu2 + info push, SQLite audit 5 satır); legacy delegasyon (2 `_ORIG` + non-natural state/init boş). Ek gerçek TCP smoke: 630004 sahipli login’de `notify_souvenir_info` (wire reward_info {}), claim code0 + backpack/info push, kopya 16703, wish `lst=[]`, use_item 52 ve kart sayısı 1.
- **Regresyon:** 37 `test_natural_*.py` tamamı PASS — Souvenir 61, Balloon 158, Lost Treasurebox 44, Red Packet 47, Infinite Box 35, Truck Escort 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8; ilk toplu koşuda `test_natural_arena_slg` bilinen tick zamanlama flake’iyle FAIL verdi, 2 ardışık tekrar PASS 60. `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088** (yerel smoke allowlist’ine 16701..16703 eklendi); `audit_natural_freebies.py souvenir` temiz (çıktısız, exit 0); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS.
- **Limitler / dürüst notlar:** Doğal solo oyunda doğum günü dilek listesi boş (gerçek başka oyuncu yok; `record_birthday_wish` gelecek/çok hesaplı hook); kartların elde edilmesi hediye/posta/etkinlik akışına bağlıdır, bu modül sahte kart dağıtmaz. Canlı 30101 (PID 16332) ve cihaz oturumu kesilmedi; Souvenir modülü diskte/repoda olup bir sonraki güvenli restart’ta yüklenir. Kalan işler: diğer küçük etkinlik aileleri (Puzzle, Thanksgiving, Find Goods vb.), tam `battle_report`; Android doğal Fırın 1 E2E, Showdown `UpdateRank` ve canlı 30101 güvenli restart beklemede.

- **Push:** `a576bea` — Souvenir / Birthday Card modül + config + test 61 (31.12.2026).

### 47) Araştırma tabanlı troop_limit (AttributeHelper buff 10506) — 31.12.2026
- **Client kanıtı:** `systemconfig.world_march.default_troop_limit = 500`. `game_helper_AttributeHelper.lua`: `GetTroopLimit(slot0, slot1, slot2, slot3)` = `floor(ceil((slot5 + slot6 - slot7 + default_troop_limit) * (Divisor + slot8)) / Divisor)`, burada `slot6 = BuffCtrl.GetBuffValue(troop_limit_increase)`, `slot7 = troop_limit_reduce`, `slot8 = boost`, `slot5 = slot1` attr toplamı; buff eşlemesi `[10506] = { troop_limit_increase = { value = 10506 } }`; `ExpeditionHelper.GetUpperLimitOfFight` `max(GetTroopLimit(...), default_troop_limit)` döner. `game_config_default_technology_config.lua` satırlarında `add_type_vaule = 10506` olan tam 6 teknoloji vardır: **3014, 3037, 3057, 3080, 3100, 3123**; `technology_detail_config` seviye `value` değerleri: 3014 → 320/640/1000; 3037 → 320/640/1400; 3057 → 620/1200/1800/2800; 3080 → 990/1900/2900/3900/5600; 3100 → 1200/2400/3600/4800/6000/8000; 3123 → 2000/4000/6000/8000/10000/13400. Her teknolojide araştırılmış **mevcut seviyenin** `value`’su eklenir (önceki seviyeler toplanmaz: 3014 lv3 = +1000, 320+640+1000=1960 değil). `1001` gibi `add_type_vaule=10406` (building speed) teknolojileri troop_limit’e katkı vermez.
- **Config üretici (`tools/gen_research_config.py` → `tools/research_config.json`):** `technology_config.lua` satırları `slot1`’de olduğu halde üretici `slot2` okuduğundan `tech` boş kalıyordu; `slot2 or slot1` fallback + `add_type_vaule` alanı eklendi. Yeni `research_config.json`: 720 level, **191 tech** (her biri `name,type,limit_lv,add_type_vaule`), `meta.troop_limit_buff_type=10506`, `meta.troop_limit_tech_ids=[3014,3037,3057,3080,3100,3123]`, `meta.troop_limit_rule` ve buff kaynağı. `levels` içeriği değişmedi; `test_research` 34 check PASS.
- **Modül (`tools/research.py`):** `DEFAULT_TROOP_LIMIT=500`, `TROOP_LIMIT_BUFF_TYPE=10506`; `troop_limit_bonus(data)`: `data["research"]["researched"]` içindeki tamamlanmış seviyelerden `add_type_vaule==10506` olan teknolojilerin mevcut seviye `value` toplamı (bozuk/eksik state, bilinmeyen tid, lv≤0 veya eksik satır → 0 katkı; negatif olmaz); `troop_limit(data, base=500) = max(1, base + bonus)`. Devam eden (`researching`) araştırma tamamlanana kadar sayılmaz; `research.py` tamamlanınca `researched` güncellenir.
- **Entegrasyon:**
  - `arena_slg._troop_limit(data)` = `config.troop_limit_base` (500) + araştırma bonusu; oluşturma/kaydetme formasyon toplamı limit üstünde `over_troop_limit` 3503; `get_formation_info`/formation yanıtları güncel limiti döner (taze 500, 3014:1 → 820, 3014:3+3037:1 → 1820).
  - `frostfire_war._troop_capacity(data, fw)` = `default_troop_limit` (500) + araştırma bonusu + skill 3 etkisi (`effects[0]`, örn. +12000), `max(500, cap)`.
  - `truck_escort._auto_soldiers(data)` `arena_slg._troop_limit(data)` kullandığından otomatik asker ataması araştırma bonusuyla genişler (ör. 500 → 13900).
  - `features_live._natural_march_check(st, req)` doğal dünya march’ında `sum(soldier count) <= research.troop_limit(st.data)` kontrolü yapar; aşımda 3503 döner, march/asker rezervasyonu/audit oluşmaz. Idle asker yetersizliği (51) kapasite kontrolünden önce gelir (mevcut davranış).
  - `slg3_league._formation_capacity()` özel formülü `default_troop_limit (500) + hero_soldier_num (100000) = 100500` korunur (turnuva modu kendi `hero_soldier_num` kuralını kullanır; araştırma bonusu buraya eklenmedi).
- **Sınırlar / dürüst notlar:** Yalnız araştırma kaynaklı `troop_limit_increase.value` (sabit bonus, 10506) bağlandı. `AttributeHelper.GetTroopLimit` formülündeki diğer kaynaklar (hero attr `slot1`, ittifak bilimi, pet, eşya, `troop_limit_reduce`, yüzde `boost`) bu turda bağlanmadı ve uydurulmadı; araştırma ağacında reduce/boost türü yoktur. SLG3 özel kapasitesi değiştirilmedi. Doğal march kapasite kontrolü yeni eklenen doğrulamadır; taze hesap 500 tabanı ve mevcut testler korunur. Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı; değişiklikler bir sonraki güvenli restart’ta yüklenir.
- **Test (`tools/test_natural_troop_limit.py`):** **26** check PASS — config (191 tech, `add_type_vaule`, tam 6 id, 6 teknolojinin tüm seviye `value`’ları, 1001’in 10406 olması); formül (boş/bozuk state 0/500, 3014 lv1/2/3 → 320/640/1000 ve 820/1140/1500, 6 teknoloji toplamı +26720 → 27220, 1001/1002/unknown/invalid/lv0/eksik satır 0, `base` parametresi); entegrasyon (`arena_slg` 500/820/1820 + bozuk state fallback; `frostfire_war` 500/820/15220 + skill 3 +eff; `slg3_league` 100500 sabit; `truck_escort._auto_soldiers` 500→13900); doğrudan `_natural_march_check` (500 kabul/501 3503; 3014:1 820/821; 3014:3+3037:1 1820/1821; idle 100 ile 101→51); gerçek TCP (login, F7, idle 3000: 501→3503 march yok/idle sabit; 500 kabul march oluşur idle 2500; recall idle 3000; research 3014:1 sonrası 821→3503, 820 kabul idle 2180; restart sonrası limit 3 sistemde 820; `world_march_start` audit kalıcı).
- **Regresyon:** 38 `test_natural_*.py` tamamı PASS (Troop limit 26, Souvenir 61, Balloon 158, Lost Treasurebox 44, Red Packet 47, Infinite Box 35, Truck 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8); `test_research` 34 PASS; `smoke_handlers.py` 2088/2088 legacy + `--natural` 2088/2088; `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS (toplu koşuda flake yok).
- **Push:** `349f82d` — Araştırma tabanlı troop_limit (buff 10506) config/refactor + entegrasyon + test 26 (31.12.2026).

### 48) Duck Market / Wander Theater (activity 2953001, tip 2953) — 31.12.2026
- **Client kanıtı:** `activity_prefab[2953001]`: tip 2953, `activity_name="duckmarket_ui_7"`, `duration=[518400,0]` (6 gün), `calendar_show_rule=1`; `[2954001]`: tip 2954, `duckmarket_ui_39`, `duration=[518400,0]` (görev aktivitesi); `[2702009]`: tip 2702, `duckmarket_ui_41` (DuckMarketExchange mağazası, `ending_reminder_item=620295`). Resmi Yardım Merkezi: “Requires the server to reach a certain level of progress, and your Furnace must be Lv. 6 or above.”; kurallar: 7 kat (Wonderland), 5 Wonderstar toplayınca sonraki tur 8 katlı Astral Wonderland (girişte yıldızlar sıfırlanır, tur bitince normale dönülür), ilk korumalı keşif (kat 1) daima yükselir, 3 kez koruma tetiklenirse sonraki korumalı keşif garanti yükselir, Normal keşif kat 1’de yoktur, düşüş turu bitirir, 1 Wonderstar Coin = 10K Secured Resource Supply Chest (etkinlik sonunda dönüşüm). `duckmarket_config[1]`: `activity_id=2953001`, `protect_num=3`, `sp_protect=5`, `second_protect_num=2`, `mail=10358`, `recycle_mail=10359`, `banner=duckmarket_ui_34`, `gacha_use`: kat 1..7 → item `620289` (Talisman of Ice) maliyet `5,7,20,30,50,90,120`. `duckmarket_gift`: 5 gerçek para hediyesi `3003291..3003331`. `duckmarket_extra_reward`: 21 satır (index 1..21), grup 1, koşul `[24,1,999999]`, `consume` 100,200,500,800..5900; ödüller `620295` (Wonderstar Coins) 1000/2000/3000, satır 4..21 BuildMeta default `[620295,9000]`. `duckmarket_gacha`: 120 satır, gruplar 3..18: tek gruplar (3,5,..17) 7 öncelik (normal 7 kat), çift gruplar (4,6,..18) 8 öncelik (Astral 8 kat; öncelik 8 `[1,2,3]`, default öncelik 7 `[137,138,139]`); grup 3/4 kat kuralları: 1:[19], 2:[18], 3:[16,17], 4:[13,14,15], 5:[10,11,12], 6:[7,8,9], 7:[4,5,6], 8:[1,2,3]. `duckmarket_reward`: 374 satır (1-tabanlı dizi indeksi = proto `floor_infos.reward_list` değeri), `reward_id` 1..152, `weight` (default 100), `detail` `[item,count]` (default `[620295,50]`); aynı reward_id satırları ağırlıklı varyantlardır; madeni para merdiveni: rid19=50, rid18=500, rid16=2500, rid13=9500, rid10=20000, rid7=28000, rid4=56000, rid1=120000; ör. rid17 5 varyant (600022x40/600021x4000/600023x8/600025x8/600024x8), rid14/15 4 varyant. `duckmarket_interation`: 8 satır, BuildMeta `activity_id=2953001`, `task_activity_id=2954001`, `task=[1319640,1319641,1319642,1319643]`, `calendar_show=[510000,600025,600024]`; koşul bantları ve `group`: `[24,1,49]→[1,3,2,4]`, `[132,50,69]→[1,5,2,6]`, `[91,70,112]→[1,7,2,8]`, `[24,113,154]→[1,9,2,10]`, `[24,155,224]→[1,11,2,12]`, `[24,225,322]→[1,13,2,14]`, `[24,323,448]→[1,15,2,16]`, `[24,449,999999]→[1,17,2,18]`; normal grup `group[2]` (tek), özel/Astral grup `group[4]` (çift), extra grup `group[1]=1`. `duckmarket_instruction` olasılıkları (on binde): kural 1 ilk korumalı `+1 %80, +2 %19.5, +3 %0.5`; kural 2 sonraki korumalı `+1 %24, +2 %5.9, +3 %0.1, -1 %60, -2 %10` (negatif korumayla engellenir); kural 4 normal `+1 %19.4, +2 %0.59, +3 %0.01, -1 %70, -2 %10`; kural 3 yıldız `1..5 = %72/14/8/4/2`. `duckmarket_tips` 6 rehber görseli. `basic_task_config` kategori 48: 1319640 tip 160 (Polar Terror) num 1 ödül `620289x5`; 1319641 tip 120 (ittifak bağışı) num 5 ödül `620289x5`; 1319642 tip 158 (asker eğit/yükselt) num 30000 ödül `620289x10`; 1319643 tip 164 (ödeme) num 1 ödül `620289x20`. Hatalar: 40901 item_gacha_only, 40902 top_floor_cant_gacha, 40903 down_effect, 40904 floor_not_exist, 40905 reward_not_exist, 40906 reward_not_get, 40907 task_not_found, 40908 no_extra_reward. Proto: `req_duck_market_gacha` 21001, `req_duck_market_reward` 21002, `req_duck_market_get_quest_award` 21003, `req_duck_market_get_cost_award` 21004, `req_duck_market_records` 21005; `notify_duck_market_act_info` 21021, `notify_update_duck_market_quest` 21022. Client `DuckMarketCtrl`: `OnNotifyActivity` act_info/task_info; `OnResGetGacha` effect/is_down/is_protect/protect_num/floor/star/cost_item_cnt; `OnResGetReward` yeni `market_info`; `OnResQuestReward` `finishs[quest_id]=true`; `OnResGetItemReward` `rewarded_idx_lst`; `OnResGetRecords` `records`; `DuckMarketHelper`: `GetActivityInteration` `interation_id`/koşul, `GetRewardRules` `group[4]`, `GetExtraReward` `score_group`, `GetCurCost` `gacha_use[kat*3]`, `GetLastProtect = protect_num - market.protect_num`.
- **Config (`tools/gen_duck_market_config.py` → `tools/duck_market_config.json`):** `meta` (`schedule_estimated`, `reward_regen_estimated`, `protection_mapping_estimated`, `task_158_amount_estimated`, `recycle_mail_unmodeled` + kurallar), `schedule` (28 gün döngü, offset 8 gün, 6 aktif gün, Furnace 6, min sunucu günü 8; estimated), `activity_prefabs` 3, `config`, `gifts` 5, `extra_rewards` 21, `rewards` 374, `gacha` 16 grup, `interations` 8, `instructions` 4 kural, `tasks` 4, `tips` 6, `errors` 8. `slot1`/`slot2` BuildMeta default’ları uygulanır; boş Lua tablosu `{}` olarak ele alınır (grup 18 öncelik 7 default satırı).
- **Modül (`tools/duck_market.py`):** kalıcı state `data["duck_market"]` (`cycle_start,start_ts,end_ts,serial_no,interation_id,group_type(1 normal/2 Astral),group_id,floor,is_down,floor_infos[{id,reward_list[]}],reward_flag(0/1),last_gacha_info,protect_stacks,protect_num,total_star,cost_item_cnt,rewarded_idx_lst,extra_reward_group_id,round_seq,task_day,quests,finishs,pending_quest_updates,claims[],reward_records[],history[],archived,created_ts,updated_ts`).
  - **Uygunluk / çizelge (ESTIMATED):** doğal + Fırın ≥ 6 (resmi) + sunucu günü ≥ 8; 28 günlük döngü sunucu açılış UTC gece yarısı çapalı, pencere `cycle_start+8g .. +14g` (sunucu günleri 9..14, 6 gün); taze F1/gün1 hesabı 56 push tabanında kalır. `interation_id` sunucu günü bandına göre 1..8 (koşul tipleri 24/132/91 gün aralığı olarak yorumlandı, estimated); normal/özel grup ve extra grup bu satırdan gelir.
  - **`floor_infos`:** geçerli grup için kat f, gacha satırı öncelik f’deki `reward_group` reward_id listesini alır; her reward_id için ağırlıklı satır seçilir ve `duckmarket_reward` 1-tabanlı satır indeksi `reward_list`’e yazılır (ör. kat1 rid19=50 coin, kat2 rid18=500, kat3 rid16=2500+rid17 item, ..., kat8 rid1=120000 coin + rid2/3 item). Deterministik tohum `(uid, cycle_start, group_id, round_seq)` ile üretilir (read-only login önizlemesi ile ilk istek state’i aynı board’u gösterir); her tur sonunda (reward claim) yeniden üretilir (estimated).
  - **`req_duck_market_gacha`:** `act_id` yanlış/etkinlik kapalı 3503; kat geçersiz 40904; `is_down` 40903; üst kat 40902; `gacha_type` 1 normal (yalnız kat ≥2; kat1/`reward_flag=0` → 40901), 2 korumalı/item; ilk tur `reward_flag=0` zorunlu korumalı kural 1 (garanti yükseliş); sonra korumalı kural 2, negatif sonuçta `is_protect=true`, kat değişmez, `protect_stacks++`, `protect_num=max(0,3-stacks)`; `stacks>=protect_num` (3) olunca sonraki korumalı rulo garanti yükseliş (yalnız +1/+2/+3 ağırlıklarıyla) ve yükselişte stack sıfırlanır; normal kural 4 negatif sonuçta kat düşer ve `is_down=true` (tur biter, ödül talebi gerekir). Korumalı rulo `gacha_use[kat]` kadar `620289` düşer (yetersiz 51), `cost_item_cnt += cost`, `notify_backpack_update del` push; normal rulo ücretsizdir. Normal grupta kat 7’ye ulaşınca kural 3 ile 1..5 yıldız atılır (`total_star` 5’te kapalı; cevapta `star` yalnız kazanıldıysa); `last_gacha_info` güncellenir, `duck_market_gacha` audit (kural, garanti, koruma, maliyet, yıldız). Cevap `{code,effect,floor,is_down,is_protect,protect_num,cost_item_cnt[,star]}`.
  - **`req_duck_market_reward`:** `reward_flag=0` → 40906; `reward_idx` 1..geçerli kat `reward_list` uzunluğu dışı → 40905; seçilen `duckmarket_reward` satırı detayı `experts._grant_pairs` (ledger `duck_market_reward`; kaynaklar resources+ledger, itemlar backpack) ile verilir, `reward_records` (en yeni önde, son 50) ve `claims[]`, `duck_market_reward` audit; tur biter: `floor=1,is_down=false,reward_flag=0,protect_stacks=0,protect_num=3,last_gacha_info={},round_seq++`, `floor_infos` yeniden üretilir. Normal grupta `total_star >= sp_protect(5)` ise sonraki tur Astral (`group_type=2`, özel grup, 8 kat, yıldızlar 0, `entered_astral=true`); Astral’de herhangi bir ödül alınınca normal gruba dönülür (`group_type=1`, 7 kat, `left_astral=true`). Cevap `{code, market_info}`.
  - **`req_duck_market_get_cost_award`:** `cost_item_cnt`’e ulaşılan ve alınmamış tüm extra_reward satırları (grup `extra_reward_group_id=1`, index 1..21) tek istekte `experts._grant_pairs` (ledger `duck_market_cost_award`) ile verilir; yoksa 40908; `rewarded_idx_lst` sıralı güncellenir, backpack/kaynak push, audit; cevap `{code, rewarded_idx_lst}`.
  - **Görevler:** günlük 4 görev (1319640..43) UTC gününde sıfırlanır (`task_day`); `daily.add_progress` kancası `duck_market.on_progress` ile 120 `alliance_donate`, 160 `defeat_polar_terror`, 158 `train_321/322/323` ilerletilir (miktar mevcut daily hook asker-sayısı geleneğini izler; istemci metni “troop power” → `estimated`); 164 ödeme için ücretsiz kanca yoktur (ilerlemez). İlerleme `pending_quest_updates`’e kuyruklanır, `tick` `notify_update_duck_market_quest {act_id,quest:{id,progress}}` push eder; gün dönümünde `tick` tam `notify_duck_market_act_info` (boş task_info) push eder. `req_duck_market_get_quest_award`: aktif listede olmayan/bilinmeyen görev 40907; zaten alınmış 3503; tamamlanmamış 40906; tamamlanmışsa görev ödülü `experts._grant_pairs` (ledger `duck_market_quest_award`), `finishs[id]=true`, audit, push; cevap `{code}`.
  - **`req_duck_market_records`:** kişisel `reward_records` en yeni önce (`group_type,floor,rewards:[{k,v}]`) döner; `code 0`.
  - **`tick`:** aktif pencerede state yoksa oluşturup tam `notify_duck_market_act_info` push eder (çevrimiçi etkinlik başlangıcı); günlük görev sıfırlama, bekleyen görev güncellemeleri, interation değişimi; pencere kapanınca state’i arşivler (`duck_market_expire` audit, `history` özeti), yeni çevrimde yeni state + push. `init_pushes`: uygun ve aktif pencerede read-only `notify_duck_market_act_info` (state oluşturmaz; F1/gün1 56 korunur). `req_use_item` guard: 620289/620295 doğalda 52 (tüketilmez; red packet + souvenir guard zincirinin üzerine eklenir). Legacy 5 req `features_more` handler’larına delege edilir. `mock_server.py` import + init + tick; `daily.add_progress` kanca çağrısı.
- **Sınırlar / dürüst notlar:** 28 günlük çizelge, gün 9-14 penceresi ve Furnace 6 üstü uygunluk (Furnace 6 resmi, gün eşiği estimated); `floor_infos` detay satırlarının her turda yeniden üretilmesi `estimated` (client config yalnız ağırlıklı satırları verir); interation koşul tipleri 132/91 gün aralığı olarak yorumlandı; `protect_stacks` 3 koruma kuralı resmi kurallara dayanır, `protect_num` sunumu (3-stacks) ve `sp_protect=5`’in yıldız hedefi olarak kullanımı `estimated`; `second_protect_num=2` semantiği client’tan çözülemedi → kullanılmadı; görev 158 miktarı mevcut daily hook asker-sayısı geleneğini izler (istemci “30,000 troop power” der) → `estimated`; görev 164 gerçek ödeme gerektirir (ücretsiz kanca yok, sahte ilerleme yok). `duckmarket_gift` 5 paket gerçek para (ödeme sağlayıcısı yok; satın alma açılmadı). `2702009` Curious Shop (2702) genel mağaza protokollerine ait olup bu modülün 5 DuckMarket protokolü dışındadır; `recycle_mail=10359` etkinlik sonu 620295 dönüşümü (1 coin = 10K Secured Resource Supply Chest) öğe id’si/ödeme biçimi client config’ten çözülemediği için uygulanmadı (`duck_market_expire` audit’te `recycle_mail_unmodeled=true`). Tek hesapta `records` yalnız kendi gerçek ödül geçmişini listeler; sahte oyuncu/geçmiş yok. Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı.
- **Test (`tools/test_natural_duck_market.py`):** **111** check PASS — config (meta/schedule/config/gacha_use/activity_prefabs/gifts/extra_reward 21/reward 374+152+coin merdiveni/gacha 16 grup kuralları/interation 8 bant/instruction 4 kural olasılık toplamları/tasks/tips/8 hata/C2S+S2C şemaları); çizelge & uygunluk (F1 gün1 56 push/state yok; gün9 F5 kilit; F6 gün8 pencere kapalı; gün9 F6 aktif cycle0 start/end/serial ve read-only notify schema; floor_infos 7 kat [1,1,2,3,3,3,3], F1 rid19 50/F2 rid18 500/F3 rid16 2500+rid17; interation gün bantları 1/49/50/70/449; gün15 kapalı; gün37 cycle1 serial2); oyun (yanlış act 3503; kat1 normal 40901; tokensız 51; ilk korumalı rulo +1 cost 5 push/audit; normal -2 düşüş is_down+floor1; is_down gacha 40903; düşüşte ödül 50 coin+push+round reset+records+audit; flag0 ödül 40906; 2. tur; korumalı 3 engelleme protect_num 2/1/0 ve 4. rulo garanti +2, stack reset; normal +3 kat7 + 5 yıldız; top 40902; geçersiz reward_idx 40905; kat7 item ödülü + 5 yıldız → Astral group_type2/group4/8 kat/yıldız0/audit entered; Astral kat8 rid1=120000+rid2/3; Astral +3/+1 kat8, yıldız yok, top 40902, 120000 coin ödülü → normal grup/7 kat/audit left); ekonomi/görev (cost_item_cnt 5→40908; 500→index 1,2,3 = 6000 coin push/audit; tekrar 40908; 5900→4..21 = 162000 coin, liste 1..21; `daily.add_progress` alliance_donate 2→tick quest push 1319641=2, ikinci tick sessiz, +3→5 tamamla/ödül +5 talisman/audit, kopya 3503, bilinmeyen 40907, polar terror 1319640, train 29999→40906, +1→30000/ödül, 164 kancasız/40906, UTC gün dönümü reset + tam act_info push, sonra 1’den başlama); guard & legacy (620289/620295/620285/630004 use_item 52 tüketimsiz, guard zinciri; 5 legacy `_ORIG`, non-natural init boş/delegasyon); restart (floor/is_down/cost/tokens/task progress/pending persist; init push; ödül + records; tick pending quest; SQLite audit); tick yaşam döngüsü (gün8 sessiz, gün9 state+push, ikinci tick sessiz, gün15 arşiv+audit, gün37 yeni çevrim state+history+push); gerçek TCP (login init `notify_duck_market_act_info`, ilk korumalı gacha code0 + backpack push 50→45, reward reset, records 1 kayıt, cost award 40908).
- **Regresyon:** 39 `test_natural_*.py` tamamı PASS (Duck Market 111, Balloon 158, Souvenir 61, Troop limit 26, Lost Treasurebox 44, Red Packet 47, Infinite Box 35, Truck 122, Early 94, Frostfire 162, Brawl 145, Triangle 130, SLG3 114, Mobilization 102, Polar 70, Guards 73, Fort 71, Fortune 60, Spar Purify 60, Refine 51, Lords 51, Unlock 51, Firecrystal Week 48, Spar Lab 47, Arena explore cross 45, Leak 45, Guide 42, Snow 37, Travel 36, Arena SLG cross 34, Capital 31, Arena Unlock 30, Duel 27, Arena SLG season 23, Midgame 23, Arsenal 17, Showdown 16, Arena SLG 60, Gear 8); `test_garden_activity` 34, `test_fresh_e2e` 52, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS (toplu koşuda flake yok). `test_natural_souvenir` req_use_item guard kontrolü duck guard zinciriyle uyumlu güncellendi (52 davranışı korunur). `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py duck_market` temiz (çıktısız, exit 0).
- **Push:** `6b884ac` — Duck Market / Wander Theater (2953001) modül + config + test 111 (31.12.2026).

### 49) Hunt Treasure / Icebound Amazing — Frosty Fortune (activity 2415001, tip 2415) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2415001]`: tip 2415, `activity_name="frozen_treasure_name_01"`, `calendar_show_rule=1`, `func_des=41`, `calendar_show_reward=[500220,100003,200103]`; prefab'da `duration` alanı yok. Resmi/komünite rehberleri (Frosty Fortune 3 parçalı seri: Treasure Hunt Drill + 9 sandıklı tahta + Emporium of Enigma): 7 gün, ~4 haftada bir; sandık 60 Gems of Enigma (`620115`); günde 3 ücretsiz yenileme, sonrası 90; tüm sandıklar açılınca yenileme ücretsiz ve günlük hakkı tüketmez; 9 sandık Regular/Exquisite/Splendid %67.5/24/8.5; kilometre taşları 5,10,20,30,50,100,150,200,300,500; WosTime Fırın Lv.10+ der, resmi genel Help Center eşiği Fırın Lv.6+. `icebound_amazing_config` BuildMeta: `activity_id=2415001, refresh_num=90, refresh_free_time=3, gift_group=300070, lottery_num=60, lottery_item=620115, special_reward=[620116,100,100081,100]`; 20 `warzone_day` satırı (1,50,113,197,...,1541); satır 1 `special_reward=[620116,100]`, `calendar_show_reward=[620116,500220,501004]`; gün 50'den itibaren `special_reward` 100081×100 ekler. `icebound_amazing_lottery`: 57 satır = 19 grup × 3 sandık; grup 1 satır 1/2/3 = tip 1/2/3 ağırlık 6750/2400/850 drop 800801/800802/800803; gün 145+ satır 4/5/6 = drop 800804/800805/800806 (100081 yangın kristali sonuçları); satır indeksi 1..57 = proto `ice_chest.id`. `icebound_amazing_reward`: 20 grup × 10 eşik (5..500), her biri `[item,count]`; gün 1: 5→100004×1, 10→500231×5, 20→620116×30, 30→500231×10, 50→620116×50, 100→501004×20, 150→620116×100, 200→500220×20, 300→620116×200, 500→501004×30; gün 50: 100/500→501005×20/30; gün 1541: 501045×20/30. `drop_conf` 800801..800806 ağırlık toplamı 10000 (ör. 800801: 620116×100 w30, ×6 w1070, ×2 w4050, 510006×1 w1000, 500220×3/2/1 w100/400/1300, 510001×1 w2050; 800803: 620116×100 w200, ×50 w600, ×20 w4200, 510006×10 w900, 510001×1 w2000; 800804: ek 100081×20/5/2 w50/400/800; 800806: 100081×100 w50, ×20 w350, ×10 w800). `gift_config` grup 300070: 7 gerçek para paketi 3000701..3000707 (`payment_id` 110099..119999, 620115 ×120/360/500/900/1700/3500/6000, son paket ×3). `systemconfig.icebound_amazing`: `mail_id=10118, brocast_num=100`; `systemconfig_client.hunt_treasure`: `record_limit=10, record_limit_first=50, move_speed=100`, `curve` 11 nokta. Hatalar 10651..10655 (`index_not_exist, chest_opened, reward_had_gotten, progress_not_enough, progress_error`). Proto: `req_icebound_amazing_open_chest` 13251, `_refresh` 13252, `_progress_reward` 13253, `_winners_watch` 13254, `_winners_watch_rsp` 13255; `notify_icebound_amazing_info` 13275, `notify_icebound_amazing_winner_list` 13276. Client `HuntTreasureCtrl` + `HuntTreasureBoxItem` + `HuntTreasureView`: 9 sandık (idx 1..9), `chest` map idx→`{id, item:{item_id:count}}`, `reward_got[progress]=true`, `openAll` tüm açık sandık id'lerini yollar, maliyet 60×adet, boş tahta yenilemesi ücretsiz, `refresh_time`/`free_refresh_count`; `item` keyed map (`id→count`), `items` map (chest idx→item map), winner listesi ters çevrilip yeni→eski tutulur (sunucu eski→yeni artan id gönderir).
- **Config (`tools/gen_icebound_amazing_config.py` → `tools/icebound_amazing_config.json`):** `meta` (`schedule_estimated`, `board_roll`, `gift_purchases_unmodeled`, `treasure_hunt_drill_unmodeled` + notlar), `schedule` (`cycle_days 28, active_days 7, offset_days 15, active_start_day 16, active_end_day 22, duration_sec 604800, furnace_min 6, min_server_day 8, estimated`), `system` (`mail_id 10118, brocast_num 100, record_limit 10, record_limit_first 50, move_speed 100, curve`), `activity_prefab`, `config`, `config_days` 20, `lottery` 57 + `lottery_days` 19, `reward_days` 20, `drops` 6, `gifts` 7, `errors` 5. BuildMeta varsayılanları (boş Lua tablosu default satırı) uygulanır.
- **Modül (`tools/icebound_amazing.py`):** kalıcı state `data["icebound_amazing"]` (`cycle_start,start_ts,end_ts,serial_no,chests[{idx,id,box_type,drop_id,item:[iid,cnt]|None}×9],chest_progress,free_refresh_count,refresh_day,refresh_time,reward_got{},winner_records[],next_winner_id,claims[],history[],archived,created_ts,updated_ts`).
  - **Uygunluk / çizelge (ESTIMATED):** doğal + Fırın ≥ 6 (resmi genel eşik; komünite Lv.10+ notu) + sunucu günü ≥ 8; 28 günlük döngü sunucu açılış UTC gece yarısı çapalı, pencere `cycle_start+15g .. +22g` = sunucu günleri 16..22 (7 gün); taze F1/gün1 hesabı 56 push tabanında kalır. `warzone_day` eşikleri config (1,50,113,...,1541), lottery (1,145,197,...,1541) ve reward (1,50,113,...,1541) için sunucu gününe göre ayrı seçilir (`_config_row_for_day`, `_lottery_group_for_day`, `_milestones_for_day`).
  - **Tahta:** `notify_icebound_amazing_info.chest` 9 giriş `{idx, chest:{id[, item:[{id,count}]]}}`; `id` geçerli `warzone_day` grubundaki `refresh_weight` ile seçilmiş lottery satır indeksidir (1..57). İlk state deterministik tohum `(uid, cycle_start, 'init')` ile üretilir (read-only login önizlemesi = ilk kalıcı state); yenileme `_RNG` ile 9 yeni sandık açar. `base = {id:2415001, serial_no, cur_stage_idx:0, stage_ts:[end_ts]}`; `reward_got = [{progress,b:true}]` map.
  - **`req_icebound_amazing_open_chest {ids, activity_id}`:** her id 1..9 değil → 10651; çift/ikinci kez veya açılmış → 10652; tüm doğrulama atomik (ücret alınmadan hata). Toplam maliyet `60 × len(ids)` adet `620115` (yetersiz → 51); düşülür + `notify_backpack_update del` push. Her sandık için `drop_id` ağırlıklı sonuç çekilir, `experts._grant_pairs` (ledger `icebound_amazing_chest`) ile verilir (kaynak→`notify_resource_update`, item→`notify_backpack_update add` push), `chest.item=[iid,cnt]`, `chest_progress++`. Tek sonuç güncel `special_reward` çiftiyle birebir eşleşirse (gün 1: 620116×100; gün 50+: 620116×100 veya 100081×100) `winner_records`'a gerçek kayıt eklenir (`id,name,type,item_id,item_count,abbr`; `brocast_num=100` cap) ve `notify_icebound_amazing_winner_list {list,is_full:false}` push edilir. Cevap `{code,chest_progress,items:[{id:chest_idx,item:[{id,count}]}]}`; audit `icebound_amazing_open_chest`; `claims` son 200. Boş `ids` no-op code 0.
  - **`req_icebound_amazing_refresh {activity_id}`:** açık sandık varsa `free_refresh_count < 3` ise ücretsiz (`free_refresh_count++`), aksi halde 90 `620115` (yetersiz → 51; del push). Açık sandık yoksa (9'u da açılmış) ücretsiz ve günlük hak tüketilmez. Güncel `warzone_day` grubundan 9 yeni sandık, `refresh_time=now`; audit `icebound_amazing_refresh` (`kind=free_daily|paid|free_empty_board`, cost, unopened_before, ids/types); cevap `{code, chest, refresh_time}`. UTC günü değişince `refresh_day` güncellenir, `free_refresh_count=0`.
  - **`req_icebound_amazing_progress_reward {progress, activity_id}`:** güncel `reward_days` grubunda `progress` eşiği değilse → 10655; `reward_got[progress]` varsa → 10653; `chest_progress < progress` → 10654; değilse `[item,count]` `experts._grant_pairs` (ledger `icebound_amazing_progress`) ile verilir (add push), `reward_got[str(progress)]=true`, audit, cevap `{code, reward:[{id,count}]}`.
  - **`req_icebound_amazing_winners_watch {id?, activity_id}`:** `id`'den büyük gerçek `winner_records` artan sırada (en eski→en yeni; client >1 ise ters çevirir) `record_limit_first=50` cap ile push `notify_icebound_amazing_winner_list {list,is_full}`; kayıt yoksa push yok; cevap `{code:0}`. `req_icebound_amazing_winners_watch_rsp`: doğalda `{}` (boş ack), state'siz; legacy delegasyon korunur. Sahte oyuncu/geçmiş yok; feed yalnız bu hesabın gerçek büyük ödüllerini listeler.
  - **`tick`:** aktif pencerede state yoksa oluşturur + tam `notify_icebound_amazing_info` push; UTC gün dönümünde `free_refresh_count=0` + tam push; pencere kapanınca `archived=true`, `history` özeti, `icebound_amazing_expire` audit; yeni çevrimde yeni state + geçmiş + push. `init_pushes`: uygun + aktif pencerede read-only `notify_icebound_amazing_info` (state oluşturmaz). `req_use_item` guard: 620115/620116 doğalda 52, tüketimsiz; mevcut red packet + souvenir + duck guard zincirinin üzerine eklenir. Legacy 5 req `_ORIG` (`features_more`) delegasyonu. `mock_server.py` import + init_pushes + tick entegrasyonu.
- **Sınırlar / dürüst notlar:** 7 günlük süre, 28 günlük çizelge, gün 16..22 penceresi ve Fırın eşiği (resmi genel Lv.6+, komünite Lv.10+) `estimated`; `warzone_day` = sunucu açılış günü yorumu. 620115 (Gems of Enigma) kaynağı olan Treasure Hunt Drill / Frozen Soil pass (2416001 vb.) ve 7 gerçek para paketi (3000701..3000707, `payment_id` 110099..119999) bu modül dışında: ücretsiz sahte jeton verilmez, paket satın alma ödeme sağlayıcısı olmadığından kapalıdır; 620116 (Thorns of Enigma) mağazası 2702003/2702009 ve etkinlik sonu dönüşümü de bu modül dışındadır. `notify_icebound_amazing_winner_list` yalnız tek hesabın gerçek kayıtlarını taşır (çok oyunculu sunucu yok). Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı.
- **Test (`tools/test_natural_icebound_amazing.py`):** **133** check PASS — config (meta/schedule/system/config/prefab/gifts 7/57 lottery satırı 19 grup/20 reward grubu 10 eşik/drop 6×10000/errors/proto 13251..13255 + 13275/13276/şema encode); uygunluk & çizelge (F1/gün1, F1/gün16, F5/gün16 kilit; F6 gün15 kapalı, gün16 aktif cycle0 start/end/serial; init read-only 9 sandık; önizleme = ilk state; gün22/23 sınırı; gün44 cycle1; warzone_day seçimleri 1/50/113/145/1541; gün156 cycle5 serial6 lottery 4/5/6; taze F1/gün1 init yok); açma & kazanç (gün1 refresh 1/2/3/1×6; yanlış act 3503; id0/10 10651; boş ids no-op; jeton yok 51; idx1 big prize 620116×100, del/add/winner push + audit; tekrar/çift/karışık 10652 atomik; idx2 Exquisite big prize id2 tip2; idx3 Splendid 620116×50 special değil winner yok; çoklu idx4..9 drop sırası 620116×6/2, 510006×1, 500220×3/2, 510001×1 ve bakiye; winners_watch tümü/artan filtre/son id sessiz/yanlış act; rsp {}; boş tahta ücretsiz yenileme günlük hak yakmaz; 2./3. günlük hak; 4. yenileme 90 jeton + del push + audit paid; jeton yok 51 tahta değişmez; UTC gün dönümü free 0→1); gün50 (12 tahta 108 sandık, 6480 jeton, boş tahta yenilemeleri ücretsiz; 6 eşik 5/10/20/30/50/100 → 100004×1, 500231×5/10, 620116×30/50, 501005×20; kopya 10653, 150 10654, 7 10655, yanlış act 3503; audit + claims 6); gün156 (grup 4/5/6; 800806 8800→100081×100 winner tip3; 800804 8750→100081×20 ve 9250→100081×2 special değil; special çiftleri gün1/gün156; gün1 drop 100081 yok); guard & legacy (620115/620116/620289/620295/620285/630004 use_item 52 tüketimsiz push yok; `_icebound_guard`; 5 `_ORIG`; doğal pasif 4 req 3503 state'siz; non-natural `_ORIG` delegasyon); restart (progress/chest/ürün/jeton/reward_got/free/winner persist; init push; kopya 10653; winner feed; SQLite audit; tick gün8 sessiz, gün16 create+push, tekrar sessiz, gün17 free reset+push, gün23 arşiv+audit, gün44 yeni çevrim history+push); gerçek TCP (login init 9 sandık; open code0 600→540 + push; re-open 10652; refresh ücretsiz; progress 5→10654; open all 9 progress10 540→0; claim 5→100004×1).
- **Regresyon:** 40 `test_natural_*.py` PASS (yeni Hunt Treasure 133 + önceki 39; `test_natural_arena_unlock` toplu koşuda bir kez zamanlama flake'i verdi, tekrar 2/2 PASS 30; `test_natural_souvenir` use_item guard zinciri kontrolü `_icebound_guard` ile güncellendi, 61 PASS); `test_garden_activity` 34, `test_fresh_e2e`, `test_new_player_start` 50, `test_economy_db` 60, `test_main_module_import` 5 PASS; `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py icebound` / `icebound_amazing` temiz (exit 0).
- **Push:** `304a06e` — Hunt Treasure / Icebound Amazing (2415001) modül + config + test 133 (01.01.2027).

### 50) Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, tip 2416) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2416001]`: tip 2416, `activity_name="frozen_soil_bp_001"`, `calendar_show_reward=[101,620115,500220,610002]`, BuildMeta default `duration=[604800,0]` = **7 gün** (bölüm 49'daki 2415001 prefab'ının da BuildMeta default `duration=[604800,0]` = 7 gün olduğu doğrulandı; `gen_icebound_amazing_config.py` + `icebound_amazing_config.json` buna göre güncellendi, test 133 PASS). `[2702003]`: tip 2702, `frozen_soil_store_001`, `duration=[691200,0]` (8 gün), `ending_reminder_item=620116` (mağaza model dışı). `frozen_soil_bp_config[2416001]`: `mail_bp=10114, alliance_gift=90101, payment_id=190499, group=1, ex_point=500, currency_id=714, mail_task=10115, rewards=[101,100,200103,1], paid_rewards=[], stamp=["1","3944%"]`. `frozen_soil_bp_group[1]`: `group=1, reward_group=1, task_group=1, banner=frozensoil_single_bg_005, condition=[11,1]`. `frozen_soil_bp_reward`: 20 aşama (integral 200..4000, adım 200), her satırda ücretsiz `rewards01` ve ücretli `rewards02` düz [item,count] çiftleri; BuildMeta default `reward_group=1, rewards01=[620115,60], rewards02=[500220,2,620115,60]`; aşama 1 ücretsiz 620115×60 / ücretli 101×50+620115×120; aşama 2 ücretsiz 100113×100 / ücretli 101×50+500231×1; 5/10/15 default; aşama 20 ücretsiz 500220×1 / ücretli 500220×2+620115×60. Client `Read.GetFSRewardConfig` 21. özel (special) girişi ekler: `rewards01=base.rewards` [101×100, 200103×1], `rewards02=[]`, integral = 4000 + (floor(max(0, score-4000)/500)+1)×500; `Helper.GetSpecialRewardCount=floor(max(0,score-4000)/500)`; `Ctrl.IsRewardGet` özel girişi `HelperCount <= extra_reward_count` olunca alınmış sayar → 4500'den itibaren her 500 puanda bir ek ödül (4500, 5000, ...), `extra_reward_count` alınan adet. `frozen_soil_task[1]`: `task_group=1, reward_multiple=2, task_list=[1317101..1317106], show_rewards=[714,510006,620115,100073]`. `basic_task_config` (BuildMeta default `rule=1,num=1,...`): 1317101 tip 106 num 1 ödül `[714×200, 620115×30, 200102×10]` (hero recruit); 1317102 tip 133 num 1000 `[714×100, 620115×30, 510006×1, 200102×20]` (hızlandırma dakikası, koşul boş = her tür); 1317103 tip 139 num 10 `[714×100, 620115×30, 200302×10]` (her dünya canavarı); 1317104 tip 118 num 2 `[714×100, 620115×30, 200402×10]` (2 hero recruit); 1317105 tip 134 num 5 `[714×100, 100073×1, 100092×2]` (intel görevi); 1317106 tip 158 num 30000 `[714×100, 500230×5, 100092×2]` (birlik gücü). Hook kanıtı: 106/118→`recruit_hero` (`daily_config` hook'ları), 134→`intel_mission`, 133→hızlandırma item dakikaları (`mobilization.on_speedup` tip 133, `use_type 3/4/5/6/7/43`), 139→canavar öldürme mtype 3/25/101 (`mobilization.on_monster_kill`), 158→`troop_power[sid]×count` (`mobilization.on_troop_trained`, `troops_config.json` 10100=3 vb.). `item_config` 36 hızlandırma item'ı (ör. 200302 tip4 5d, 200203 tip3 60d, 200503 tip7 60d); `systemconfig.frozen_soil_bp.frozen_soil_bp_receive_all=5`; hatalar 10621 bp_not_exist, 10622 bp_conf_not_exist, 10623 integral_not_enough, 10624 repeat_purchase, 10625 task_not_complete, 10626 task_reward_already_get, 10627 task_not_exist. Proto: `req_frozen_soil_get_bp_reward` 13201, `_get_all_reward` 13202, `_get_extra_reward` 13203, `_get_task_reward` 13204; `notify_frozen_soil_info` 13231, `_purchase` 13232, `_task_update` 13233, `_integral_update` 13234, `_task_info` 13235. Client `FrozenSoilPassCheckCtrl`/`Helper`/`SubView`/`Item`/`TaskItem`: `bp_info` `received_mark[{type,value[{k,v}]}]`, `privilege_mark`, `integral`, `extra_reward_count`; `task_info` `quests` map id→progress, `finishs` map id→bool, `received_count` map id→adet; task claim `count` = bu talebin çarpanı, `received_count += count`, `finishs` `>= reward_multiple(2)` olunca; `received_count==1` ve `buy=false` iken buton satın alma istemi açar; `get_all_reward` cevabı `rewards` yalnız normal (ücretsiz+ücretli) ödüller, `received_mark`, `count` yalnız ek ödül alındıysa; `get_extra_reward` yalnız `count` döner, client taban ödülü `count` ile çarpar.
- **Config (`tools/gen_frozen_soil_config.py` → `tools/frozen_soil_config.json`):** `meta` (`schedule_estimated, payment_unmodeled, shop_prefab_unmodeled, duration_evidence, extra_reward_rule, task_multiplier_rule` + notlar), `schedule` (`cycle_days 28, active_days 7, offset_days 15, active_start_day 16, active_end_day 22, duration_sec 604800, furnace_min 6, min_server_day 8, estimated, paired_activity_id 2415001`), `base`, `group`, `rewards` 20 aşama, `special` (aşama 21, base 4000, step 500, first_claim 4500, ödüller), `task_group`, `tasks` 6, `speedups` 36, `troop_power` 36, `system`, `activity_prefab` 2416001, `exchange_prefab` 2702003, `errors` 10621..10627.
- **Modül (`tools/frozen_soil.py`):** kalıcı state `data["frozen_soil"]` (`id, cycle_start, start_ts, end_ts, serial_no, reward_group, task_group, buy, integral, extra_reward_count, free_received{}, paid_received{}, task_day, quests{}, finishs{}, received_count{}, pending_task_updates[], claims[], history[], archived, created_ts, updated_ts`).
  - **Puan/para birimi:** 714 (`FrozenSoilItem`) gerçek resource (`resource_conf[714]`, `experts` resource_ids içinde); görev ödülleri `experts._grant_pairs` ile 714'ü resource + ledger olarak ekler; `state.integral` daima `st.res(714)` aynası. Süresi dolan çalıştırmadan kalan 714, expiry/yeni çevrimde sıfırlanır (`frozen_soil_points_reset` audit; eski integral `history` özetinde korunur), yeni çevrim 0 puanla başlar. İlk state oluşturulurken mevcut 714 korunur ve integral ona eşitlenir.
  - **Çizelge/uygunluk (ESTIMATED cadence; 7 gün prefab kanıtı):** Frosty Fortune 2415001 ile aynı 28 günlük döngü, sunucu açılış UTC gece yarısı çapalı, `cycle_start+15g..+22g` = sunucu günleri 16..22; doğal + Fırın ≥ 6 + sunucu günü ≥ 8; taze F1/gün1 56 push tabanında kalır.
  - **`notify_frozen_soil_info`:** `info={id,start_ts,end_ts,serial_no,reward_group,task_group,buy,bp_info{received_mark:[{type:1,value:[{k,v}]},{type:2,...}], privilege_mark:[{k:1,v:true},{k:2,v:buy}], integral, extra_reward_count}, task_info{quests:[{id,progress}], finishs:[{id,isgetaward}], received_count:[{k,v}]}}`. `init_pushes`: uygun + aktif pencerede read-only `notify_frozen_soil_info` (state oluşturmaz; önizlemede integral mevcut 714'ü yansıtır).
  - **`req_frozen_soil_get_bp_reward {id, stage}`:** `id` 2416001 değilse/etkinlik kapalı 3503; `stage` 1..20 değilse 10622; puan < aşama integrali → 10623; `free_received[stage]` yoksa ücretsiz alınır; `buy` true ve `paid_received[stage]` yoksa ücretli alınır; ikisi de alınmışsa 3503. Alınan tüm çiftler `experts._grant_pairs` (ledger `frozen_soil_bp_reward`) ile verilir; cevap `{code:0, type}` (0 ikisi, 1 ücretsiz, 2 ücretli); audit `frozen_soil_bp_reward`.
  - **`req_frozen_soil_get_extra_reward {id}`:** `n = floor(max(0, score-4000)/500) - extra_reward_count`; `n<=0` → 10623; taban ödül `[101×100, 200103×1] × n` `experts._grant_pairs` (ledger `frozen_soil_extra_reward`) ile verilir, `extra_reward_count += n`; cevap `{code:0, count:n}`; audit `frozen_soil_extra_reward`.
  - **`req_frozen_soil_get_all_reward {id}`:** 1..20 arası ulaşılan tüm alınmamış ücretsiz (ve `buy` ise ücretli) aşamalar ile mevcut tüm ek ödüller tek seferde alınır. Normal ödüller `frozen_soil_bp_reward`, ek ödüller `frozen_soil_extra_reward` ledger'ıyla verilir; cevap `{code:0, rewards:[{id,count}] (yalnız normal), received_mark:[...], [count:n yalnız n>0 ise]}`; hiçbir şey yoksa `code 0, rewards boş, count alanı yok`, push yok; audit `frozen_soil_get_all_reward`.
  - **`req_frozen_soil_get_task_reward {id, task_id}`:** bilinmeyen görev 10627; `progress < num` 10625; `received_count >= reward_multiple(2)` veya (`received_count==1` ve `buy=false`) → 10626. Çarpan `mult = min(2 - received, 2 if buy else 1)`: satın alma öncesi ücretsiz claim `count=1` (received 1, finishs yok); `buy=true` iken ilk claim `count=2` (tek tıkta 2× ödül, finishs true) veya ücretsiz claim sonrası satın alma ile kalan claim `count=1` (toplam 2×); ödül `reward × mult` `experts._grant_pairs` (ledger `frozen_soil_task_reward`) ile verilir, `received_count += mult`, `>=2` ise `finishs[task_id]=true`; 714 değiştiyse `notify_frozen_soil_integral_update {id, integral}` push; cevap `{code:0, count:mult}`; audit `frozen_soil_task_reward`.
  - **Görev hook'ları:** `daily.add_progress` → `frozen_soil.on_progress` (`recruit_hero` → tip 106+118; `intel_mission` → tip 134); `game_state.add_item` negatif → `frozen_soil.on_speedup_item` (tip 133, 36 hızlandırma item'ı dakika tablosu, `use_type 3/4/5/6/7/43`); `features_live` dünya yürüyüşü zaferi → `frozen_soil.on_monster_kill` (tip 139, mtype 3/25/101 +1; `_mob.on_monster_kill` yanında); `features_live._finish_barrack_training` → `frozen_soil.on_troop_trained` (tip 158, `troop_power[sid]×count`; `_mob.on_troop_trained` yanında). İlerleme `quests`'te `num`'a clamp edilir, `pending_task_updates` kuyruğuna yazılır; `_run`/`tick` `notify_frozen_soil_task_update {id, quest:{id,progress}}` push eder. UTC gün dönümünde `quests/finishs/received_count` sıfırlanır, `tick` `notify_frozen_soil_task_info` push eder; integral, `received_mark` ve `extra_reward_count` etkinlik boyunca korunur.
  - **`tick`:** aktif pencerede state yoksa oluşturur + `notify_frozen_soil_info`; gün dönümünde görev reset + `notify_frozen_soil_task_info`; bekleyen görev güncellemelerini push eder; pencere kapanınca arşivler (`frozen_soil_expire`), kalan 714'ü sıfırlar (`frozen_soil_points_reset`), yeni çevrimde temiz state + `history` + `notify_frozen_soil_info`. `notify_frozen_soil_purchase` doğal olarak gönderilmez (ödeme sağlayıcısı yok, `buy` false kalır). Legacy 4 req `_ORIG` (`features_more`) delegasyonu.
- **Sınırlar / dürüst notlar:** 7 günlük süre prefab kanıtı; 28 günlük döngü ve gün 16..22 penceresi (Frosty Fortune ile eşleşen) `estimated`. `payment_id=190499` ücretli pass ve `alliance_gift`/gerçek para satın alımı ödeme sağlayıcısı olmadığından açılmaz; `buy` yalnız gelecekteki ödeme entegrasyonu state'i true yaparsa ücretli track/2× claim çalışır (testlerde bu dallar gerçek handler'larla doğrulandı, doğal oyunda satın alma yok). `2702003` Frozen Soil mağazası (8 gün, 620116 harcama) ve `620116` dönüşümü bu modül dışında. Görev 133 "her tür hızlandırma" ve 139 "mtype 3/25/101" yorumu `mobilization.py`'deki doğrulanmış hook davranışıyla birebir aynı; 158 gerçek `troop_power` tablosuyla hesaplanır (Duck Market'teki asker-sayısı yaklaşımından farklı). `notify_frozen_soil_purchase` yok. Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı.
- **Test (`tools/test_natural_frozen_soil.py`):** **140** check PASS — config (meta/schedule/base/group/reward 20 aşama + default'lar/special 21/task_group/tasks 6 tip+reward+hook/speedups 36/troop_power 36/system/prefab 7 gün + 2702003 8 gün/errors/proto 13201..04 + 13231..35/şema encode); uygunluk & init (F1/gün1, F1/gün16, F5/gün16 kilit; F6 gün15 kapalı, gün16 cycle0 start/end/serial; read-only init, bp_info/task_info boş, privilege 1 true/2 false; gün22/23 sınırı; gün44 serial2; taze F1/gün1 push yok); görev hook'ları & ücretsiz claim'ler (recruit_hero state oluşturur 1317101/1317104 kuyruk; tick push + ikinci tick sessiz; +1 cap; intel_mission 1317105=5; hatalar 10627/10625/3503; hızlandırma 5+60+60=125→+60=185, non-speedup yok sayılır, 1440→cap 1000; canavar 3/25/101=3, 999 yok, 8 daha→10; troop_power 10100×10000=30000, bilinmeyen sid yok; `features_live._finish_barrack_training` gerçek çağrı ile 1317106=30000 + tick push; 6 görev ücretsiz claim count 1 + ödüller + 714=700 + audit/ledger + push'lar; ikinci claim 10626; `buy` sonrası kalan claim 1317104 count 1 → received 2 finishs true, üçüncü 10626; toplamlar); `buy=true` 2× claim (1317101/1317104 tek tık count 2, 714 200→400→600, finishs; tekrar 10626); pas ödülleri (puan yok 10623, stage 0/21 10622, 700 puanda stage 4 10623, stage 1/2/3 ücretsiz type1 + ödüller + audit + kopya 3503; boş get_all_reward code0 boş/no count/marks; extra 700→10623; 4500'de get_all_reward 20 ücretsiz + extra 1 + response normal-only + audit + 101×100/200103×1; 5000 extra count1, 6000 extra count2, sonrası 10623); ücretli track (buy=true: stage1/2 type0 çift ödül, stage3 free önceden alınmış type2 yalnız ücretli; get_all_reward kalan tüm ücretsiz+ücretli 17'şer aşama + extra 1, response normal-only, ikinci çağrı boş/no count, audit stage listeleri; 3 bp audit); guard & legacy (pasif 4 req 3503 state'siz; 4 `_ORIG`; non-natural delegasyon; yanlış id 3503; 620115/620116 use_item 52 tüketimsiz); restart/tick (tick gün16 state+push; 1317101 claim 200; stage1/2 free; 4500 puan; restart sonrası resource/integral/quests/received/marks/extra persist; init push integral 4500, marks 1/2, quests 1317101=1/1317104=1/1317105=5, received 1317101=1; restart extra count1 +200103; SQLite audit'ler; gün17 tick task_info boş + puan/marks/extra korunur, yeni gün intel 1317105=1; gün23 expiry archive + 714→0 + audit expire/points_reset + history integral 4500; tekrar tick sessiz; gün44 yeni çevrim serial2 puan0 boş marks history korunur; gün8 tick state yok); gerçek TCP (login init `notify_frozen_soil_info` + `notify_icebound_amazing_info`; seed 200 puanla bp_reward stage1 type1 +620115×60 + backpack push; extra 10623; task 1317101 10625; get_all_reward boş code0/no count).
- **Regresyon:** 41 `test_natural_*.py` + 5 ek test = **46/46 PASS** (yeni Frozen Soil 140; Icebound 133; Duck Market 111; Souvenir 61; Balloon 158; Truck 122; Early 94; vb.); `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py frozen_soil` / `frozen` temiz (exit 0).
- **Push:** `4c33ae1` — Frozen Soil Pass / Treasure Hunt Drill (2416001) modül + config + test 140 + icebound prefab 7 gün düzeltmesi (01.01.2027).

### 51) FrozenExchange / Emporium of Enigma (activity 2702003, tip 2702) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2702003]`: tip 2702, `activity_name="frozen_soil_store_001"`, `duration=[691200,0]` = **8 gün**, `ending_reminder_item=620116`, `ending_reminder_seconds=[43200]`, `calendar_show_reward=[500240,302508,302703,500220]`. `good_value_conf`: activity 2702003 için 21 satır (versiyon/grup `1001..1021`), `open_time` eşikleri `1,89,145,173,229,313,397,481,565,617,701,785,901,985,1037,1121,1205,1289,1373,1457,1541`; tümünde `currency=620116` (Thorns of Enigma), `mail=10116`, `item_exchange=[100092,1]`, `activity_icon=activity_icon_2702005`. `good_value`: 1001..1021 gruplarında toplam **313** satır (grup 1001: 13, 1002..1021: 15’er), tamamı `table=1` ve `currency=620116`; örnek grup 1001: 100101 500240×1 fiyat 5 limit 5 `limit_type=1` (günlük); 100102 302508 fiyat 1500 limit 1 `limit_buy=[67,6000060,75,302508]`; 100104 302703/420; 100105 302704/280; 100114 600020×500/10/limit 30; 100106 501004/10/limit 200; 100107 500220/10/limit 10; 100108 501001/300/limit 2; 100111 resource 115×1000/5/limit 200; 100112 510019/5/limit 200; 100113 600047/20/limit 100; 100109 200103/1/limit 25; 100110 100093/1/limit 99999. `limit_buy` LockCondition çiftleri `[67,dress_id,75,item_id]`: 67 HaveDressUp (kalıcı skin), 75 HaveItem (çantada >0); client `IsAnyConditionCompleted` ile herhangi biri sağlanınca HasOwn (satın alınamaz). `limit_type=1` olan 21 satır (her versiyonda xxx01) UTC gün dönümünde sıfırlanır (`ValueExchangeCtrl.OnNewDay`); `limit_type=0` etkinlik boyu toplam. 2702003 için `table=2` (elmasla ücretsiz exchange) veya `table=3` (günlük kutu) satırı yoktur. `mail_conf[10116]` vardır (`life=2592000`); `item_config[100092]` `use_type=2`, `result_condition=[800046]` (10K kaynak seçme paketi drop tablosu). Resmi Help Center: “Only Thorns of Enigma will be reclaimed, not Gems of Enigma”; rehberler Emporium’un ana etkinlikten 1 gün fazla açık kaldığını söyler. Proto: `req_value_exchange_exchange` 10801 `{id,idx,count}→{code}`; `req_value_exchange_free_exchange` 10802 `{id,idx}→{code}`; `notify_value_exchange_init` 10826 `{ve_info:value_exchange{id,preview_ts,start_ts,end_ts,exchange_data:*pair_int_int(),version,is_free_exchange}}`. Hatalar: 8701 `exchange_num_over`, 51 `item_not_enough`, 3503 genel. Client `ValueExchangeCtrl/Helper/Read`: `GetData(id).version` = grup; `GetGoodsIndexs(version)` = `good_value` içinde `group==version && table==1`; `GetRemainCount=limit_num-buy_count`; `OnExchange` `exchange_data[idx]+=count`; `OnNewDay` `limit_type==1` sayaçlarını sıfırlar; `IsGoing` `start_ts<=now<end_ts`.
- **Config (`tools/gen_frozen_exchange_config.py` → `tools/frozen_exchange_config.json`):** `meta` (`schedule_estimated, duration_evidence, version_rule, leftover_rule, limit_buy_rule, daily_limit_rule, unmodeled` + notlar), `schedule` (`cycle_days 28, offset_days 15, active_days 8, start_day 16, end_day 23, duration_sec 691200, furnace_min 6, min_server_day 8, estimated, paired_activity_id 2415001`), `prefab`, `versions` 21, `goods` 313, `system` (`currency 620116, mail_id 10116, mail_life 2592000, item_exchange [100092,1], conversion_item_use_type 2`), `errors`.
- **Modül (`tools/frozen_exchange.py`):** kalıcı state `data["frozen_exchange"]` (`id, cycle_start, start_ts, end_ts, preview_ts, serial_no, version, exchange_data{idx:count}, is_free_exchange, day_key, claims[], history[], archived, conversion_mail_id, converted_amount, converted_currency, pending_mail_cover, created_ts, updated_ts`).
  - **Çizelge / uygunluk (ESTIMATED offset; 8 gün prefab kanıtı):** 2415001/2416001 ile aynı 28 günlük döngü, offset 15 gün; ana etkinlik 7 gün (gün 16..22), mağaza **8 gün** = sunucu günleri 16..23 (`cycle_start+15g..+23g`), 24. gün 00:00’da kapanır (pass 23. gün 00:00’da kapanırken mağaza 1 gün daha açık). Doğal + Fırın ≥ 6 + sunucu günü ≥ 8; taze F1/gün1 56 push tabanında. Versiyon: `good_value_conf` 2702003 satırlarından `open_time <= sunucu günü` en büyüğü (gün 16..23 → 1001; gün 100.. → 1002; gün 156.. → 1003; ...; 1541+ → 1021).
  - **`notify_value_exchange_init`:** `ve_info={id:2702003, preview_ts, start_ts, end_ts, exchange_data:[{k:idx,v:count}] (sıralı, >0), version, is_free_exchange:false}`. `init_pushes`: uygun + aktif pencerede read-only (state oluşturmaz); `tick` çevrimiçi pencerede state yoksa oluşturur + tam notify push eder; gün dönümünde `limit_type=1` sayaçlarını sıfırlar (push gerekmez; client `OnNewDay`’de lokal sıfırlar), `changed=True` döner.
  - **`req_value_exchange_exchange {id, idx, count}`:** doğal değilse legacy default `{code:0}`; `id != 2702003` veya pencere dışı → 3503; `count<=0`, bilinmeyen/aktif versiyonda olmayan `idx`, `limit_buy` sahipliği → 3503; `count > limit_num - kullanılan` veya limit dolu → 8701 (atomik, ücret yok); `620116 < price*count` → 51 (atomik). Başarıda `price*count` adet 620116 düşülür (`notify_backpack_update del`), `item_id × item_num × count` `experts._grant_pairs` (ledger `frozen_exchange_buy`; resource ise `notify_resource_update`, item ise backpack add) ile verilir, `exchange_data[idx] += count`, audit `frozen_exchange_buy`, cevap `{code:0}`.
  - **`req_value_exchange_free_exchange {id, idx}`:** yalnız `table=2` satırı varsa ve `is_free_exchange` false ise bir kez çalışır; 2702003’te table 2 satırı olmadığından daima 3503 (flag değişmez). (Gelecekteki 2702 mağazaları için gerçek `table=2` grant yolu hazır.)
  - **Sahiplik (`limit_buy`):** 67 HaveDressUp için sunucuda dress-up equip sistemi olmadığından `_owned_dress` çantasında ilgili id veya `skins/dress/dress_up` state’inde kayıt varsa sahip sayar; 75 HaveItem `st.item_count(id)>0`; herhangi biri sağlanırsa 3503. Satın alınan skin item’ı çantada kaldığı için ikinci alım da 3503 döner.
  - **Kapanış / 620116 dönüşümü:** `tick` pencere kapalıyken state varsa ve `now >= end_ts` ise: kalan 620116 çantadan silinir (`st.add_item(620116,-have)`), `item_exchange=[100092,1]` oranıyla `100092 × have` (1:1) mail olarak eklenir (mail template 10116, `life=2592000` → 30 gün deadline, `frozen_exchange_conversion=true`, `mail_template_id=10116`, `converted_currency=620116`, `converted_count`, `converted_cycle_start`), `notify_new_mail_syn {mail_cover_info}` push edilir; mail `req_mail_receive` ile normal yolla alınır (`100092` çantaya eklenir). Audit `frozen_exchange_convert_mail` + `frozen_exchange_expire`; state `archived=true`, `conversion_mail_id`, `converted_amount`, `converted_currency`, `history` özeti. Kalan 0 ise mail/push/convert audit yok. State hiç açılmamış olsa bile (oyuncu mağazayı açmadı) sona eren pencere için `tick` kalan 620116’yı aynı şekilde maile çevirir (`shop_expire_no_state`, tekrar tick idempotent). Yeni çevrim başlarken eski state arşivli/expired ve çantada 620116 kalmışsa yeni state öncesi maile çevrilir (`shop_new_cycle`, `pending_mail_cover` ile push). Kalan 620116, `req_use_item` guard’ı nedeniyle zaten harcanamaz (52).
  - **Legacy:** 2 req `_ORIG` yakalanır (önceden handler yoktu → non-natural legacy `{code:0}` default davranışı korunur); `mock_server.py` import + init_pushes + tick (frozen_soil.tick’ten sonra).
- **Sınırlar / dürüst notlar:** 8 günlük süre prefab kanıtı (`duration [691200,0]`, `ending_reminder_seconds [43200]`); 28 günlük döngü/offset 15 ve gün 16..23 penceresi `estimated` (Frosty Fortune/Frozen Soil ile eşleşir). `item_exchange [100092,1]` → 1 Thorn = 1×100092 ve mail 10116 yorumu client config formatı (`systemconfig.expired_item_exchange` aynı biçim) + resmi “unused Thorns converted into resources/reclaimed” bilgisine dayanır; mail başlık/içerik metni bizim İngilizce şablonumuzdur (client template 10116 görseli `mail_template_id` alanında saklanır). `limit_buy` 67 HaveDressUp gerçek skin equip sistemimiz olmadığı için çanta/state proxy’sidir; 75 HaveItem gerçek çanta sayımıdır. 2702003’te table 2/3 yok; diğer 2702 mağazaları (Duck Market 2702009 vb.) bu modül dışında. Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı.
- **Test (`tools/test_natural_frozen_exchange.py`):** **107** check PASS — config (meta/schedule/prefab/21 versiyon+open_time/goods 313 + grup sayıları + tüm key satırlar/daily 21/limit_type/system/errors/proto şemaları/versiyon sınırları 1..1541); uygunluk & init (F1/gün1, F1/gün16, F5/gün16 kilit; F6 gün15 kapalı/gün16 cycle0 start MON+15d end MON+23d; init read-only ve şema encode; gün23/24 sınırı; gün44 serial2; gün100 version 1002 preview+tick; 144/145 version sınırı; taze F1/gün1 push yok); alım & limitler (yanlış id/idx/count 0/-2 3503; currency yok 51; free_exchange 3503; 100111 resource 115×1000 -5 currency + push'lar + audit/ledger; 100114×3 600020×1500 -30; kalan 27 iken 28 → 8701 atomik; 100108×2 limit2 sonra 8701; günlük 100101×3+×3(8701)+×2=5, gün17 tick reset (changed no push), tekrar ×1; limit_buy HaveItem 302508 → 3503, HaveDressUp proxy skins 6000060 → 3503, temiz 100102 alımı -1500/+302508, tekrar 3503; ledger `frozen_exchange_buy`); versiyonlu satırlar (gün100 version1002 eski 100101 3503, 100201/100209 alım; gün156 version1003 eski 100201 3503, 100301 alım); expiry & dönüşüm (500→495 alım sonrası gün24 tick: archived, 620116→0, mail 10116 100092×495, deadline +2592000, push mail cover, audit iki kayıt, tekrar tick sessiz, doğrudan 100092 verilmez, req_mail_receive +495; no-state expiry 120→mail 120 + push + idempotent; sıfır kalan expiry mail yok; gün44 eski state varken stale 7→mail 7 + init/mail push + history run1); restart/tick (tick gün16 state+push, ikinci tick sessiz; 100114×2 + 100101×2; restart currency 3970/version 1001/exchange_data 2+2/ürünler; restart init push sorted map; kalan 28 iken 29→8701, ×28 limit 30, tekrar 8701; audit persist; gün17 daily reset 100101, 100114=30 kalır; gün24 expiry 3685→mail; gün44 serial2 boş exchange_data history; gün8 tick state yok); guard & legacy (pasif 2 req 3503 state'siz; `_ORIG` anahtarları; non-natural `{code:0}` state'siz; yanlış id 3503; 620116 use_item 52 tüketimsiz); gerçek TCP (login init `notify_value_exchange_init` version 1001 + icebound + frozen_soil; 100111×1 code0 500→495 + resource 115 +1000 + iki push; 100111×200 → 8701 ücret yok; 100102 yetersiz → 51; free 3503; yanlış id 3503).
- **Regresyon:** 42 `test_natural_*.py` + 5 ek test = **47/47 PASS** (yeni FrozenExchange 107; Frozen Soil 140; Icebound 133; Duck Market 111; Souvenir 61; Early 94; vb.; `test_natural_arena_unlock` toplu koşuda bir kez bilinen zamanlama flake’i verdi, tek başına 3/3 PASS 30 check); `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py frozen_exchange` / `value_exchange` temiz (exit 0).
- **Push:** `3dc501a` — FrozenExchange / Emporium of Enigma (2702003) modül + config + test 107 (01.01.2027).

### 52) Tundra Album / Puzzle (kalıcı koleksiyon: 16 tema, 144 sahne, 2211 fragment) — 01.01.2027
- **Client kanıtı:** `puzzle_config[1]`: `use_limit=100, guide=200, currency=620261, auto_puzzle=5, give_num=5, auto_tips=0, auto_task=3, request_num=3, quit_alliance_mail=10325, unlock_condition=[1,10,10,10]` (Fırın 10 + OpenServerDay 10 + BattleFieldDay 10), `jump=[41068,40088,40991,40885,40035]`, 5 emoji, `gift_box=[6270002,1,6270003,5,6270013,1]`. `photo_theme_conf` 16 tema: 1 Rekindled Flames, 2 Song of Heroes, 3 Explore the World, 4 Daybreak Island, 5 Tundra Alliance, 6 Battlefield Epic, 7 Spectacular Adventures, 8 Divine Weapons, 9 The Labyrinth, 10 Nature's Strength, 11 Crystalline Mysteries, 12 Ballad of Wind and Cold, 13 Infernal Power, 14 Prerogative of the Flame, 15 Frostdragon Empire, 16 Kings of Combat; ücretsiz temalar 1/2/3/5/6/7/8; kilitli temalar: 4 `[79]` GardenGuideActivity, 9 `[49,4,99999,1,19,5,331,1]` (hafta 4+ / Fırın 19 / bina 331 lv1), 10 `[73,55001]` PetUnlock, 11 `[10,70]`, 12 `[49,12,999999]`, 13..16 `[11,225/323/365/274]` BattleFieldDay; her tema `rewards`, `reward_buffs`, `rewards_attr`. `puzzle_photo` 144 = 16×9 sahne (`simple_idx` 1..9, `model_id`, `reward`; ör. 6250011 → 600021×2000); `puzzle_fragments` 2211 (kalite 1/2/3/4/5 = 340/466/464/531/410; `fragments_share=0` 1-4 yıldız → istek/hediye serbest, `fragments_share=1` 5 yıldız → paylaşılamaz; `fragments_share_number=[620261,2/4/8/10]`, `fragments_recycle_number=[620261,1/2/4/5/10]`; `items` hangi kutu(lar)dan düştüğünü belirler); `puzzle_box` 68 = 17 havuz (0 General + 1..16 tema) × 4: tip 1 sıradan Q3/Q4/Q5 = 4/5/6 fragment (`normal_floors`: Q5 5:10/4:30/3:30/2:20/1:10, Q4 4:10/3:20/2:40/1:30, Q3 3:10/2:40/1:50), tip 2 Master Fragment (Q5, `num=1`; `puzzlephoto_tip_71`: ait olduğu kapsamda sahip olunmayan en yüksek yıldızlı fragment garanti, kapsam tamamsa sahip olunan 5 yıldız verilir); `photo_album` 95 basamak 25..2211 (80 normal + 15 milestone `rewards_type=2`; idx4=100, idx95=2211 → 101×1000+500220×12); `puzzle_photo_task` 844 görev / 16 tema / 69 farklı `task_type` (İngilizce açıklamalar client dil tablosundan SDBM hash ile çözüldü: 105 giriş, 107 bina seviyesi, 116 asker eğitimi, 118 Advanced/Epic Recruitment, 134 intel, 137 toplama, 139 canavar, 142 şehir üretimi, 146 Chief Orders, 152/230/233 Hero Gear, 168/211/259/266 pet, 180/183/216/217 Daybreak Island, 224 Alliance Mobilization, 249/260 Crystal Lab, 258 Labyrinth vb.); `puzzle_shop` 230101 `group_condition=[23,0,9999999999]`, `puzzle_shop_item` 4 satır: 6270003/60, 6270002/120, 6270001/250 (limitsiz), 6270004/2500 `limit_type=3` (aylık) `limit_num=1`; `puzzle_gift` 1 satır, `puzzle_rule` 8, `puzzle_teach` 8, `puzzle_photo_model` 16 (9/12/15/18 karo). Kurallar (`puzzlephoto_tip_71..74`): Master garantisi/5 yıldız fallback; 1-4 yıldız yalnız istenebilir, günde 3 istek (1 aktif), 5 yıldız istenemez; istekli fragment kazanılınca istek otomatik geri çekilir ve hak iade edilir; günde 5 hediye (fazla kopya, 1-4 yıldız), ilk kopya verilemez; recycle yalnız fazla kopyalar, tek seferde en fazla 100 çeşit, ilk kopya ve koleksiyon ilerlemesi korunur. Hatalar 40481..40546 + 51 + 3503; proto 13 req (`req_puzzle_unlock_photo` 30651, `open_photo_box` 30652, `get_task_reward` 30653, `alliance_request_fragment` 30654, `alliance_unrequest_fragment` 30655, `alliance_give_fragment` 30656, `get_progress_reward` 30657, `get_theme_reward` 30658, `alliance_receive_fragment` 30659, `recycle_fragment` 30660, `shop_buy_item` 30361, `add_client_theme_map` 30362, `alliance_receive_like` 30363) + 10 notify (30651..30660).
- **Config (`tools/gen_puzzle_config.py` → `tools/puzzle_config.json`):** `meta` (kaynak, 69 görev anlamı, `task_support` canlı state/event/event-ready/unsupported, `unlock_condition_estimated.battlefield_day=server_day`), `system`, `themes`, `theme_photo`, `photos`, `fragments`, `boxes`, `album`, `tasks`, `theme_tasks`, `shop`, `shop_items`, `gift`, `rules`, `teach`, `photo_models`, `errors`, `protocols`. BuildMeta default'ları uygulanır; 68 kutu ailesi, 16×9 foto, 2211 fragment, 95 albüm, 844 görev ve 4 mağaza satırı assert edilir.
- **Modül (`tools/puzzle.py`):** kalıcı state `data["puzzle"]`: `fragments{id:count}, photos{id:1}, boxes{id:count}, fragment_unlock_count, fragment_process{idx:true}, theme_reward{theme:true}, server_theme_map, client_theme_map, tasks{id:{progress,finish,claim_ts}}, counters{event:total}, pending_q{id:progress}, exchange_map{uid:{...}}, request_cnt, send_cnt, cnt_day, give_record[], receive_record[], receive_like_map, shop{group,buy_record,last_refresh}, gift_claimed, init_pushed, created_ts, updated_ts`.
  - **Açılış/kilit:** doğal + Fırın ≥10 + sunucu günü ≥10 + battlefield günü ≥10 (battlefield günü = sunucu günü `estimated`); F1/gün1 ve kilitli hesaplarda state/push yoktur (56 tabanı korunur). İlk state'te `gift_box` bir kez verilir (`puzzle_init` audit); tema kilitleri her senkronda gerçek state'ten (Fırın, bina, gün/hafta, garden guide, pet, battle günü) hesaplanır, `server_theme_map` monotondur; serbest bırakma anında `notify_puzzle_process_info` push edilir.
  - **`req_puzzle_open_photo_box {box_id,count}`:** bilinmeyen kutu 40491; count ≤0 / >100 → 3503; yetersiz kutu 51; tema kilitli 40492 (hiç açık tema yoksa 40493). Tip 1: her kutu için `num` fragment, kalite `normal_floors` ağırlıklarıyla, fragment o kutu havuzundan (`fragments.items` içinde box_id) ve yalnız açık temalardan (General için) seçilir. Tip 2 Master: kapsamda sahip olunmayan en yüksek kalite fragment (birden fazla Master'da sırayla farklı eksikler), kapsam tamamsa sahip olunan en yüksek kalite (5 yıldız) kopya. Kutu düşülür, fragmentler eklenir, yeni benzersiz fragmentte `fragment_unlock_count++`; cevap `map:[{id,count}]`; `notify_puzzle_item_update` (fragment +, kutu −) ve yeni fragment varsa `notify_puzzle_process_update` **response sonrası** `MockServer.defer_push` ile yollanır (client `OnPuzzleOpenPhotoBoxRsp` `isNew` kontrolü eski sayıyı görsün diye); audit `puzzle_open_photo_box`.
  - **`req_puzzle_unlock_photo {id}`:** bilinmeyen 40481; zaten açık 40482; sahnedeki tüm fragmentler yoksa 40485; başarıda `photos[id]=1`, `photo.reward` (`experts._grant_pairs`, ledger `puzzle_photo_reward`) verilir, audit; client cevabı kendi sayacını günceller (çift notify yok).
  - **`req_puzzle_get_progress_reward {idx}`:** 1..95 dışı / eşik altı 40534; alınmış 40535; başarıda `fragment_process[idx]=true`, albüm ödülü `experts._grant_pairs` (ledger `puzzle_progress_reward`), audit. `fragment_unlock_count` yalnız benzersiz sahiplikle artar; recycle/hediye düşürmez.
  - **`req_puzzle_get_theme_reward {theme_id}`:** tema yok/kilitli 40492; 9 sahne tamam değilse 40534; alınmış 40535; başarıda `theme_reward[theme]=true`, `theme.rewards` (`puzzle_theme_reward`), `reward_buffs/rewards_attr` audit detayında saklanır (combat gücüne ayrıca uygulanmadı — dürüst sınır).
  - **`req_puzzle_recycle_fragment {map:*item()}`:** boş/ilk kopya dahil fazla seçim 40538, bilinmeyen fragment 40488, >100 çeşit 3503; her fragment için `fragments_recycle_number` (`620261×1/2/4/5/10`) toplanır, fazla kopyalar düşülür (her fragmentte en az 1 kalır), `620261` çantaya eklenir; `notify_puzzle_item_update` (negatif fragment) + `notify_backpack_update add`; `fragment_unlock_count` değişmez; audit.
  - **`req_puzzle_shop_buy_item {idx,count}`:** bilinmeyen idx/grup 40536, count ≤0 3503, aylık/günlük/haftalık limit aşımı 40537, `620261` yetersiz 51; `price×count` düşülür, `item_id×count` (kutular `boxes`'a, diğerleri çantaya) verilir; `buy_record[idx]+=count`; `notify_puzzle_item_update`/`notify_backpack_update del`; audit `puzzle_shop_buy`. `limit_type` 1/2/3 UTC gün/Pazartesi haftası/ay başına `_shop_reset_locked` ile sıfırlanır; tick reset + `notify_puzzle_shop_info`/`notify_puzzle_cnt_info` push eder.
  - **Görevler:** `_task_value` 14 state kaynağı (101 sahip olunan kahraman, 103 Epic/Mythic kahraman yıldızı, 105 sunucu günü, 107 bina seviyesi [Fırın/kışlalar/War Academy], 123 keşif aşaması, 132 Helios bayrağı, 152 Hero Gear seviyesi, 168 Lv.N pet sayısı, 180 bahçe binası seviyesi, 216 Daybreak Island refahı, 230 Hero Gear Mastery, 231 Chief Gear skoru, 232 Chief Charm skoru, 233 Mythic Hero Gear sayısı, 247 Fire Crystal Tech Power) + 16 canlı event sayacı (116 eğitim, 118 recruit_advanced/epic, 120 bağış, 121 yardım, 122 `spend_<item>` (110 Alliance Token / 610601 Crystallite Core), 128 tedavi, 134 intel, 137 `gather_total`, 139 canavar, 142 şehir üretimi, 183 Tree of Life yardımı, 211 pet adventure, 224 mobilization puanı, 249/260 Crystal Lab, 266 pet tame) + event-ready 35 tip (146,147,154,160,162,174,178,192,199,218..223,225..229,243..245,248,250..256,259,261,265) `on_event` merkezî sayaç veri yoluyla hazır; 4 tip (217 Mythic dekorasyon türü, 246 Pet Power, 257 Arsenal lig sıralaması, 258 Labyrinth aşaması) bu sunucuda güvenilir state kaynağı olmadığından 0 kalır (asla uydurulmaz). Toplam 844 görevin 409'u canlı state/event, 351'i event-ready, 84'ü unsupported. `req_puzzle_get_task_reward {id|ids,theme_id}`: bilinmeyen/yanlış tema/tamamlanmamış 40534, ön görev (`preconditions`) veya `task_unlock` (BattleFieldDay/OpenServerDay) sağlanmamış 40543, alınmış 40535; başarıda `finish=true`, `reward` kutuları `boxes`'a (diğerleri `experts._grant_pairs`), `succ_ids`, audit; toplu `ids` yalnız uygun olanları verir. İlerleme `counters` + `tasks` üzerinde tutulur, `pending_q` tick'te `notify_puzzle_update_quest` ile boşaltılır; `init_pushes` 16 tema için `notify_puzzle_quest_info` verir.
  - **Alliance exchange (tek gerçek hesap sınırı):** `alliance_request_fragment`: ittifak yok 40495, paylaşılamayan 5 yıldız 40539, zaten sahip 40494, aktif istek 40497, günlük 3 hak 40496; `exchange_map[uid]=Requesting`, `request_cnt++`, cnt+update push. `unrequest`: yok 40498, verilmiş (CanGet) 40500; hak iade. `give_fragment {fragment_id,request_uid}`: kendine 40533, istek yok 40498, fragment uyuşmaz 40545, durum 40531, paylaşılamaz 40539, günlük 5 hak 40540, fazla kopya yok 40532; ilk kopya korunur, istek CanGet(2)+give_uid/ts, `give_record`, giver'a `fragments_share_number` (`620261×2/4/8/10`), push/audit. `receive_fragment`: yalnız CanGet(2), fragment eklenir, `receive_record [frag_id,give_uid,req_ts,give_ts,like]`, notify item/process. `receive_like`: kayıt yok 40544, zaten beğenilmiş 40546, başarı record[4]=1. İstekli fragment başka yoldan kazanılınca (ör. Master/kutu) istek otomatik geri çekilir ve hak iade edilir (rule tip 72.4). İttifaktan ayrılma (`on_leave_alliance`, `req_alliance_quit`/`dismiss` hook): Requesting → iade, CanGet → otomatik teslim; tick bekleyen cnt/item/process/alliance push'larını yollar. Başka oyuncu/istek yoksa give/receive doğal olarak gerçekleşmez; sahte NPC/oyuncu üretilmez.
  - **`add_client_theme_map {theme_id}`:** tema açık/kilitli kontrolü + `client_theme_map[theme]=true` audit (tekrar idempotent). **`init_pushes`:** uygun doğal hesapta read-only 21 push (`notify_puzzle_item_info` [photo_map bitleri, fragment_map 1-tabanlı simple_idx dizileri, box_map], `process_info`, 16× `quest_info`, `cnt_info`, `shop_info`, `alliance_fragment_info`); state yoksa persist etmez, tick ilk kez oluşturur + aynı 21 push'u yollar. Hook/handler state'i tick'ten önce oluşturursa `init_pushed=false` bayrağıyla tick tam 21 push'u bir kez yollar. `tick`: günlük istek/hediye + mağaza resetleri, yeni tema `process_info`, bekleyen push kuyrukları, arşiv yok.
  - **Entegrasyon hook'ları:** `daily.add_progress` → `puzzle.on_hook` (tüm mevcut hook'lar + `gather_total` ve `train_any` türetimi); `game_state.spend` ve `add_item(negative)` → `on_item_consumed` (`save=False`, kaynak reason'ı bozulmadan çağıran `st.save()` ile ledger doğru kalır; `spend_110`/`spend_610601`); `economy.accrue` → `produce_city`; `features_live.hero_search_times` → `recruit_advanced`/`recruit_epic` (search_type 1/2, çekiliş adedi); `features_live` dünya canavar zaferi (mtype 3) → `daily.add_progress("defeat_beast",1)`; `pets` unlock → `pet_tame`; `mobilization` görev ödülü → `mobilization_points`; `spar_purify` → `standard_refine`/`super_refine`; `homeland.req_homeland_assist` → `tree_help`; `alliance_core` quit/dismiss → `puzzle.on_leave_alliance`; `mock_server` import + `make_init_pushes` + tick + `defer_push` response-sonrası kuyruk.
- **Sınırlar / dürüst notlar:** `battlefield_day = server_day` estimated (state'te ayrı proje çapası yok); tema 9 hafta 4 eşiği ve haftalık tema 12 aynı sunucu günü sayımına dayanır (`(gün-1)//7+1`). Master fallback kapsam tamamlandığında 5 yıldız sahip olunan kopya (rule tip 71). `rewards_attr`/`reward_buffs` yalnız audit kaydıdır, savaş formülüne uygulanmadı. 217/246/257/258 görevleri (84 görev) bu sunucuda karşılık gelen sistem olmadığından ilerlemez; event-ready 35 tipin üreticileri (Frostfire Orichalcum, Balina/Etkinlik avı, Alliance Chest, Bear Hunt, Tundra Arms rank, State of Power, Frostwind, Frostdragon vb.) modül bazında eklendiğinde merkezî `on_event` ile çalışır. Ittifak verme/teslim alma tek gerçek hesapta gerçekleşmez (çok hesaplı state yok); testlerde ikinci uid fixture ile akış doğrulandı, üretimde sahte oyuncu yoktur. Canlı 30101 (PID 16332) ve cihaz oturumuna dokunulmadı; modül diskte/repoda olup bir sonraki güvenli restart'ta yüklenir.
- **Test (`tools/test_natural_puzzle.py`):** **208** check PASS — config (meta/16 tema adları+kilitler+attr/sistem/144 foto/2211 fragment kalite+paylaşım+recycle/68 kutu aile+floors/95 albüm+15 milestone/844 görev+69 anlam+support 409/351/84/shop/gift+rule+teach+16 model/error/proto/şema encode); kilit & init (F1/gün1 state yok, F5 gün20, F10 gün9 kilit, F10 gün10 açık; read-only 21 push + sıra + box_map gift + photo_map 0 + fragment_map 16 dizi + process_info ücretsiz 7 tema + quest_info gün10 7/10/10 + shop_info 3 refresh; tick state+gift+audit; ikinci tick sessiz; legacy delege; hook-önce-state → tick tam init bir kez; kilitliyken hook state yaratmaz; 16 tema kilit açılış senaryoları Pet55001/Garden 3 stage/gün70/hafta12/hafta4+F19+331/BF 225/274/323/365); kutu açma (hata 40491/3503/51/40492; Rare tema1 kutu 4 fragment 1-3 yıldız + deferred item/process update + fragment_map simple_idx-1; 10 Mythic General 60 fragment yalnız açık tema + kutu −10; Q3 kalite aralığı; tema1 Master 3 farklı 5 yıldız eksik + tema tamamken 5 yıldız kopya; General Master 5 yıldız eksik; audit 7); foto/ilerleme/tema (hata 40481/40485/40482; 9 fragmentle unlock + 600021×2000 + audit; 25 benzersizde idx1 +101×100+200104×2, kopya 40535, idx2 40534, idx0 40534; tema1 9 sahne + tema ödülü 200105×30+500220×20 + kopya 40535 + audit; add_client_theme_map açık/kilitli; process_info encode); recycle/mağaza (40538/40488/boş/ilk kopya; 1 yıldız 2 fazla +2; 2 yıldız +4 / 5 yıldız +10; >100 çeşit 3503; mağaza 51/40536/3503/40537; idx1 −60 +6270003; idx4 −2500 +6270004 aylık 1 + tekrar 40537; idx3 ×2 −500 +6270001×2; audit 3; ay dönümü tick idx4 reset + shop/cnt push, limitsiz satırlar korunur, günlük istek/hediye reset, sonraki ay içi tekrar 40537); görev/hook (gün10 1400001/2 7/10; 1400001 +2 kutu 6270013, kopya 40535, 1400002 40534, toplu kısmi 40535, yanlış tema 40534, audit; gün30 tick quest push 1400002=30 + claim +3; 1400003 40534; Fırın10 → tip107 1400046/47/48 7/10/10; claim 1400046 +2, 1400047 +3, 1400048 40534; Fırın13 → 1400048/49 13/13 + claim +4; Fırın16 40534; `daily.add_progress` alliance_donate 150/alliance_help 500/intel_mission 150/heal_soldiers 10000/pet_adventure 100 → ilgili görev ilerlemeleri; gather_102+103 → gather_total 3M; train_321 10000 → train_any; recruit_advanced 50/recruit_epic 25; `st.spend(110,500000)` → spend_110; `st.add_item(610601,+150/−150)` → spend_610601; `pet_tame`/`standard_refine`/`super_refine`/`mobilization_points`/`tree_help`/`defeat_beast`/`truck_escort` event'leri; tick quest update kuyruğu; tema5 1400216 claim +2 kutu 6270053; doğal başlangıç 1 kahraman → 101 görev 1/1, 5 kahramanla 3/5; Epic 50006 yıldız 18 → 103 zinciri 6/12/18/18; pet Lv10/10/30 → 168 hedef 10'da 2, hedef 30'da 1; bahçe binası 7000 Lv5 → 180 1/2 + refah 1200 → 216 1200; Mythic Hero Gear slv20/rlv4 → 152=1, 233=1, 230 max 1/2/3/4 true 6 false + adet 4 true 6 false; lords score 231/232 fonksiyon eşleşmesi; task_unlock 1400575 gün~51 40543 → gün155 claim 0; 258 ve 246 0 (uydurma yok); economy.accrue 9480 üretim → produce_city; gerçek `hero_search_times` advanced ×1 → recruit_advanced +1; gerçek `req_spar_purify` → standard_refine +1); ittifak (ittifaksız 40495; gerçek `req_alliance_create`; sahip 40494; 5 yıldız 40539; bilinmeyen 40488; istek 0 + cnt/update push + audit; ikinci 40497; iptal iade + state 4; yok 40498; günlük 3 limit 40496; tema2 Master eksik fragmenti verince otomatik iptal+iade + cnt/delete push + deferred item; kendine give 40533, bilinmeyen 40498, ikinci uid isteğine give → fazla kopya −1, hedef CanGet, +2 token, give_record, push'lar; tekrar/limit 40540; alıcı uid görünümüyle receive → +1 fragment + receive_record + push; ikinci 40531; like 0, tekrar 40546, yok 40544; alliance payload 1-tabanlı satır + encode; leave Requesting iade, tick push; leave CanGet otomatik teslim + pending item/process/alliance tick push; gün dönümü reset; gerçek `req_alliance_quit` hook recall/refund + tick push); restart (parçalar/kutular/görev/unlock/audit SQLite-json reload; init 21 snapshot güncel fragment/box + quest_info finish; taze F1 restart state yok); gerçek TCP (login sonrası 6270013 açma code0 4 fragment response önce, `notify_puzzle_item_update` deferred response sonrası box −1).
- **Regresyon:** 43/43 `test_natural_*.py` PASS (Puzzle 208, Frozen Exchange 107, Frozen Soil 140, Icebound 133, Duck Market 111, Souvenir 61, Balloon 158, Truck 122, Early 94, vb.); `smoke_handlers.py` **2088/2088** legacy + `--natural` **2088/2088**; `audit_natural_freebies.py req_puzzle_` temiz (exit 0); `test_natural_unlock_module` 51, `test_natural_refine_science` 51, `test_natural_firecrystal_week` 48 yeni 21'lik Puzzle init push sayılarına göre güncellendi (85/86/87 push; firecrystal_week loop arka plan push'larını atlar); diğer 53 feature/legacy testinin 52'si PASS, `test_client.py` geniş paketindeki önceden var olan stale `family-engine` beklentileri bu turun dışında kaldı (değiştirilmedi).
- **Push:** `20219fd` — Tundra Album / Puzzle modül + config + generator + entegrasyon hook'ları + deferred push (01.01.2027).

### 53) Doğal Fırın 1 Android E2E: Plot_StoryLine adım 8 + kilitli mağaza düzeltmeleri — 01.01.2027
- **Hata 1 — Plot_StoryLine adım 8 animasyonunda takılma:** Canlı logcat `GuideBTreeModule:HandleGuideError,id:100101, step:8, outIndex:1`; `req_guide_dead_survivor` gelmesine rağmen state `guide.dead_done=false`, 4 survivor, adım 7'de kalıyor. Kök neden: client `Guide_Plot_StoryLine_8` (`research/luachunks/game_config_btree_guide_Guide_Plot_StoryLine_8.ljbc` → `research/decomp/lua/...lua`) `Guide_Wait_Action MsgId=GUIDE_SURVIVOR_DEAD FunctionName=ReqGuideDeadSurvivor ParamName="309;101;66;106"` çağırıyor. `GuideHelper.ReqGuideDeadSurvivor` → `ConstructHelper.GetSidOnFid(309,101,66,106)` → `SurvivorSubsystem.GetSidOnFid(bid,fid,nameId,modelId)`; `SurvivorData` `name_id=slot1.name_id`, `model_id=slot1.img_id`, `own_bid=fid_source//1e6`, `own_fid=fid_source%1000`. Doğal seed'de hedef satır sid 3 (img 106/name 66, fid_source 309000101); eski handler `dead_survivor_index=4` olan sid 4'ü (img 107/name 67) beklediği için 3503 dönüyor, client `GUIDE_SURVIVOR_DEAD` mesajını alamayınca `MaxWaitTime=20` sonrası `HandleGuideError`'a düşüp `guide_anim_03`/cutscene sonrasında takılıyordu. Düzeltme: `tools/gen_guide_config.py` artık `Guide_Plot_StoryLine_8` ParamName'ini parse edip `survivor.dead_target={bid:309,fid:101,name_id:66,img_id:106,source:...}` üretiyor (`tools/guide_config.json`); `tools/guide.py h_guide_dead_survivor` doğrulamayı bu hedefe göre yapıyor. `tools/test_natural_guide.py` güncellendi: **43** check PASS (config dead_target; sid 1 ve sid 4 red → 3503; sid 3 kabul; bed 309 [3,4]→[4]; dead_sid=3; audit; idempotent retry; restart).
- **Hata 2 — `StoreHelper` `_fresgCostCfs` nil LuaException (Vendor 801):** Canlı logcat `LuaException: game/helper/StoreHelper:0: attempt to get length of field '_fresgCostCfs' (a nil value)`, `GetRefreshGoodsPrice` ← `GetRedPointVendor`, `req_shop_info_array` yanıtından hemen sonra 2×. Kök neden: client `StoreCtrl.EnterGame` `store_conf`'taki tüm non-fixed/special 30 mağaza id'sini `req_shop_info_array` ile ister; `StoreInfo.Init` yalnız `GRead.StoreRead:GetStoreConf(storeId)` truthy ise `_fresgCostCfs=reset_cost` atar; `GetStoreConf` `store_base_conf` içinde `store_type==storeId` ve LockCondition'ı tamamlanmış satır arar. Taze Fırın 1'de 801 VENDOR (`condition=[1,5]`, Fırın 5), 601 MYSTERIOUS (`[1,15]/[1,20]`), 1501 (VIP12+gün15), 2001 (hafta4+F19+bina331), 1101 (gün225) vb. kilitlidir; eski sunucu 801 info'sunu da döndürdüğünden `_fresgCostCfs` nil kalıp `GetRedPointVendor` (guard'sız `#storeInfo._fresgCostCfs`) her red-point tick'inde çöküyordu. Düzeltme: `tools/gen_store_open_config.py` → `tools/store_open_config.json` (63 `store_base_conf` satırı, 27 store_type, ayrıştırılmış LockCondition tipleri 1 Stove/2 VIP/5 BuildingUnlock/10 OpenServerDay/11 BattleFieldDay/39 Timestamp/49 OpenServerWeekRange, fixed [201,1601,2801,3101], special [1601,2801,3101], module-gated [1101,2401,2601,3401]); `tools/features_live.py`: `_store_open_cfg`, `_store_lock_cond_ok`, `_store_conf_available`, `_store_base_locked`, `_shop_info_visible`; `req_shop_info_array` yalnız açık mağazaları döndürür (F1'de 30 istek → 22 açık; 601/801/1101/1501/2001/2401/2601/3401 atlanır; 701 base satırı `[1,1]` olduğu için açık kalır), `req_shop_info`/`req_shop_refresh`/`req_shop_buy` base koşulu kilitli mağazada 3503 döner, modül kapılı 4 mağaza mevcut `_shop_natural_locked` ile korunur. `tools/test_natural_store_open.py` **15** check PASS (config; F1 30-id filtre; 801 info/refresh/buy→3503; 701 açık; F5→801 açılır + gerçek buy; F15→601; gün23+VIP12+F19+bina331→1501/2001; gün225→1101; Timestamp 39; legacy tümünü görür).
- **Canlı E2E doğrulaması (01.01.2027 01:42–01:43):** Sunucu düzeltmelerle yeniden başlatıldı (**PID 15332**, `0.0.0.0:30101`; state yedeği `backups\20270101_guide_store_fix\`, log aynı klasörde `server_after.out.log`, stderr 0 byte). Cihaz (`192.168.1.142`) otomatik bağlandı (`conn 1`, loginauth account 1446103123 → uid 200217707); `req_shop_info_array` yanıtı 14646→10736 byte (kilitli mağazalar çıkarıldı), logcat'te yeni `StoreHelper`/`_fresgCostCfs` exception YOK. Cutscene "Atla" (948,250) sonrası: `req_guide_dead_survivor` 01:42:31 code 0 (sid 3 kabul), ardından `req_guide_set_step`'ler → state `guide.steps={'100101':9}`, `dead_done=true`, `dead_sid=3`, survivors `[1,2,4]`; `req_upgrade_building` ile Fırın 301 lv1→2, bina 302 lv1, bina 305 lv1 (306 lv1), kaynaklar 102=3000/103=717/104=800/105=200, `req_stove_combustion_switch`, `req_survivor_send_or_fired` işlendi; logcat'te yeni `HandleGuideError`/LuaException yok. Doğal Fırın 1 tutorial gerçek cihazda takılmadan ilerliyor.
- **Regresyon:** `test_natural_guide` 43, `test_natural_store_open` 15, `test_natural_guards` 73, `test_natural_early_game` 94, `test_new_player_start` 50, `test_natural_slg3_league` 114, `test_natural_unlock_module` 51, `test_natural_spar_purify` 60, `test_natural_mobilization` 102, `test_natural_brawl_war` 145, `smoke_handlers.py` 2088/2088 PASS.
- **Push:** runtime commit (Bölüm 53) + docs commit — 01.01.2027.

### 54) Fırın 20 başlangıç kaynak paketi (yeni doğal hesaplar) — 01.01.2027
- **Talep / politika:** Kullanıcı isteğiyle yeni açılan doğal hesaplar Fırın 20'ye basabilecek kadar kaynakla başlar. Paket yalnızca kaynak ekler; binalar gerçek `req_upgrade_building` akışıyla gerçek maliyet/süre/ön koşulla yükseltilir (otomatik inşaat veya ücretsiz yükseltme yoktur).
- **Hesap (`tools/gen_furnace20_pack.py` → `tools/furnace20_pack.json`):** `build_levels.json` (client v1.35.46) üzerinden Fırın 301 lv1→20 + tüm ön koşul binalarının özyinelemeli kapanışı: **71 yükseltme** (301×19, 302×1, 303×3, 304×5, 305×6, 308×1, 318×1, 321×7, 323×9, 325×19; final seviyeler 301:20, 302:1, 303:3, 304:5, 305:6, 308:2, 309:1, 318:1, 321:7, 323:9, 325:19, 332:1; toplam süre 1,796,777 sn). Toplam gerçek maliyet: yiyecek `102=87,220,000`, odun `103=89,097,090`, kömür `104=18,029,270`, demir `105=4,431,610` (yalnız Fırın doğrudan: 76,100,000 / 77,038,385 / 15,607,660 / 3,835,660). Plan adım adım `plan[{bid,lv,from,cost,time,pre}]` olarak config'te saklanır; generator ön koşul sırasını ve toplamları assert eder.
- **Uygulama:** `new_player_seed.seed_new_player` `init_item` üzerine paketi ekler ve `data["furnace20_pack"] = {id:"furnace20_start_pack", target_furnace_lv:20, claimed:true, claimed_ts, granted, source, rule}` yazar; `new_player_seed.ensure_start_pack` + `live_state.ensure_seed` paketi olmayan mevcut doğal hesaplara bir kez ekler (audit `furnace20_start_pack`, idempotent); legacy/midgame hesaplar etkilenmez. Taze doğal başlangıç kaynakları: `101=0, 102=87,223,000, 103=89,098,090, 104=18,029,270, 105=4,431,610, 106=0, 107=500` (elmas 0 ve Hero EXP 500 init_item'dan aynen kalır).
- **Canlı uygulama (01.01.2027 01:57, PID 3584):** State yedeği `backups\20270101_furnace20_pack\`; sunucu yeniden başlatıldı (`0.0.0.0:30101`, stderr 0 byte). Mevcut doğal hesaba (Fırın 2; kaynaklar 102=3092/103=1050/104=800/105=200) paket bir kez eklendi → `102=87,223,092 / 103=89,098,140 / 104=18,030,070 / 105=4,431,850`; `furnace20_pack.claimed=true`, audit `furnace20_start_pack` before/after kayıtlı; Fırın 2, 302 lv2, 305/306/308, guide 100101=9, survivors [1,2,4] korunur.
- **Test (`tools/test_natural_furnace20_pack.py`):** **14** check PASS — config meta/71 adım/toplamlar/final seviyeler; taze seed init+pack + `furnace20_pack` + audit; 71 gerçek `req_upgrade_building` + `_finish_building_queue` ile Fırın 20'ye çıkış (tüm adımlar code 0, final seviyeler), kaynakların tam olarak init_item'a dönmesi (harcanan = paket toplamı), Fırın 20→21 engeli (3503 ön koşul); mevcut doğal hesap migration (`ensure_start_pack` tek sefer + audit, ikinci çağrı yok); `live_state.ensure_seed` migration; legacy dokunulmaz. Bağımlı testler güncellendi: `test_new_player_start` 51, `test_furniture` 41, `test_natural_early_game` 94 (üretim testi öncesi stoklar düşürülür), `test_natural_puzzle` 208, `test_natural_snow_guide` 37 (odun hedefi paketle anında 10000), `test_natural_lords_equipment` 51 (legacy fixture canlı mock_state.json'a bağlı değil).
- **Regresyon:** 45/45 `test_natural_*.py` PASS; `smoke_handlers.py` 2088/2088; `test_furniture` 41, `test_alliance_core` 79, `test_economy_db` 60, `test_fresh_e2e`, `test_daily` 38, `test_daily_hooks` 15, `test_new_player_start` 51 PASS.
- **Dürüst not:** `economy_config.storehouse_capacity` (depo 327 lv1=100,000) üstünde kaynak varken `economy.accrue` şehir üretimini 0'a kısar (mevcut kapasite kuralı değiştirilmedi); paket stokları bu tavanın çok üzerinde olduğundan kaynaklar harcanana kadar pasif üretim gelmez, görev/etkinlik kaynakları etkilenmez. İnşaat süreleri gerçek zamanlıdır; paket yalnızca kaynak yeterliliği sağlar.
- **Push:** runtime (Bölüm 54) + docs — 01.01.2027.

### 55) Nox emülatör denemesi + `tools/nox_setup.py` — 01.01.2027
- **Kurulum/bağlantı:** Kullanıcının indirdiği Nox (`nox_setup_v7.0.6.2_full_intl.exe`, `D:\Program Files\Nox`, NoxPlayer 7.0.6.2) VM'i `Nox.exe -clone:nox` ile başlatıldı; `adb connect 127.0.0.1:62001` → model SM-G977N, Android 7.1.2 (SDK 25), `ro.product.cpu.abilist=x86,armeabi-v7a,armeabi`, `su`/adbd `uid=0` (root açık).
- **APK kurulum denemesi:** `adb -s 127.0.0.1:62001 install-multiple -r com.gof.global.apk config.arm64_v8a.apk` → `Failure [INSTALL_FAILED_NO_MATCHING_ABIS: Failed to extract native libraries, res=-113]`. Neden: oyun yalnız `arm64-v8a` yerel kütüphaneler içeriyor (`config.arm64_v8a.apk`; XAPK da yalnız bu split'i içeriyor), kurulu Nox 32-bit Android 7 instance'ı (x86/armeabi-v7a) ARM64 çalıştıramaz. Nox 7.0.1.5+ Multi-Drive ile **Android 9 (64-bit)** veya **Android 7 (64-bit)** instance oluşturulmalı (ROM indirmesi gerekir); `NoxConsole add -name:nox9 -systemtype:9` → `system not exist!` (64-bit ROM yüklü değil).
- **Hazırlık (`tools/nox_setup.py`):** Root'lu Nox/emülatörde `/system/etc/hosts` (gof-login-formal-ga/aka.centurygame.com, k8s-gofforma-gateway..., gof-gloabl-cdn.akamaized.net → 192.168.1.107) yazar ve `iptables -t nat OUTPUT -p tcp --dport 30101 -j DNAT --to-destination 192.168.1.107:30101` kuralını ekler (idempotent). Mevcut 32-bit Nox'ta çalıştırıldı: `hosts_ok=True iptables_ok=True`; `toybox nc gof-login-formal-ga.centurygame.com 30101` bağlantısı canlı sunucu logunda `accepted 192.168.1.107:50109` olarak görüldü (host/DNAT yönlendirmesi hazır).
- **Engel:** 64-bit Nox instance'ı (Multi-Drive → Add emulator → Android 9 64bit / Android 7 64bit) oluşturulması kullanıcı tarafı gerektiriyor (ROM indirmesi); sonrasında `python -X utf8 tools/nox_setup.py --serial <yeni_port>` + split APK kurulumu ile E2E yapılacak. Nox'un eski adb'si (v36) `%USERPROFILE%\.android\adbkey` dosyasını yeniden ürettiği için fiziksel telefon platform-tools adb'de `unauthorized` görünüyor (telefonda RSA onayı gerekebilir); kullanıcı telefon adb'sine gerek olmadığını belirtti.

### 56) Vision of Dawn / Daily Task Activity (2414001 erken / 2414002 Fire Crystal Age) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2414001/2414002]`: `activity_type=2414`, `duration=[259200,0]` = **3 gün**, `activity_name="daily_activity_name_01"`, `calendar_desc="daily_task_ui_3"`, `func_des=40`, `calendar_show_reward` 2414001 `[500220,610002,200104]` / 2414002 `[500220,100081,610002]`. `daily_activity_task`: 2414001 → `1316000..1316009`, 2414002 → `1316100..1316109` (10 görev/aktivite; `basic_task_config` kategori 12). Görevler: 139 Canavar 5/15 (Hope 2+4), 160 Polar Terror rally 3/10 (2+4), 137 Kaynak topla 3,000,000/10,000,000 (2+4), 158 (2414001) Birlik gücü 50k/100k/150k (2+4+10; jump [40025,321]), 118 (2414002) Advanced 10 + Epic 10/30 (2+4+10; `condition [250,1]`/`[250,2]`), 164 gerçek para paket (20; jump [40052]). `reward` düz çiftlerinde id **712 = Hope** (`resource_conf[712]`, `systemconfig.daily_target_activity.act_id_to_resouce` 2414001/2414002→712, `mail_id=10077`); diğer çiftler yan ödül. F2P 34/gün → 3 günde 102; 5 sandık eşiği 10/30/50/80/110 (110 ancak ücretli 164 +20 ile). `daily_activity_reward` + BuildMeta (integration default 110, activity_id default 2414002, box_open `box_bg_010`, box_close `box_bg_009`): 2414001 sandıkları `[100003×3+610002×2, 200103×2+610002×2, 100074×1+610002×3, 100004×2+610002×3, 501012×3+610002×10]`; 2414002 `[100004×1+610002×5, 200104×1+610002×5, 500231×5+610002×5, 100081×15+610002×5, 501012×3+610002×20]`. Proto: `req_daily_task_activity_get_task_reward` 12921 `{id,task_id}`→`{code}`; `req_daily_task_activity_get_integral_reward` 12922 `{id,integral}`→`{code}` (client `idx` sproto'da yok; `received_reward` eşik integral değeriyle anahtarlanır); `notify_daily_task_activity_info` 12931 `{info:{id,start_ts,end_ts,received_reward[{id,value}],quests[{id,progress}],finishs[{id,isgetaward}],integral}}`; `notify_daily_task_activity_task_update` 12932 `{id,quest{id,progress}}`; `notify_daily_task_activity_integral_update` 12933 `{id,integral}`. Resmi kurallar (Help Center/guides + `DailyTaskCtrl`/`DailyTaskView`/`DailyTaskItem`/`DailyTaskIntegralItem`): görev ilerleme ve claim'ler her gün 00:00 UTC sıfırlanır; Hope ve açılan sandıklar 3 gün boyunca kalır; aynı seride üst hedef alt hedefleri de tamamlar.
- **Config (`tools/gen_daily_activity_config.py` → `tools/daily_activity_config.json`):** `meta` (`schedule_estimated`: cycle_days 28, active_from_day 2, active_days 3, fc_variant_start_day 113, `task_support`), `activities` 2414001/2414002 (10 görev + 5 sandık; görev başına `metric` 139→defeat_beast, 160→defeat_polar_terror, 137→gather_total, 158→train_power, 118→recruit_advanced/recruit_epic, 164→None), `point_resource` 712, `mail` 10077, `troop_power` 36 (`troops_config.json`), `errors`, `protocols`. Generator görev tipleri, Hope dizileri [2,4,2,4,2,4,2,4,10,20], F2P 34, sandık eşikleri ve ödülleri assert eder.
- **Modül (`tools/daily_activity.py`):** `schedule(data,now)`: `unlock_module.server_day`; `day_in_cycle=(gün-1)%28+1`; aktif `2<=day_in<=4`; `start_ts` döngünün 2. sunucu gününün UTC gece yarısı, `end_ts=start_ts+259200`; varyant: etkinlik başlangıç günü >=113 ise **2414002** (FC Age), değilse **2414001**. State `data["daily_task_activity"] = {current:{id,start_ts,end_ts,start_day,day,integral,received_reward,finishs,progress,counters,pending_updates,claims,archived,created_ts,updated_ts}, history:[...]}`. `init_pushes` read-only `notify_daily_task_activity_info` (gün 2-4 penceresinde; taze gün 1 hesap 56 push'ta kalır, gün 2'de 57). `tick`: aktif pencerede yeni çevrim state'i (`daily_task_activity_start` audit) ve `req_loaddata`/`loginauth` dışı isteklerde info push (login'de init batch taşır, çift push yok); UTC gün dönümünde günlük alanları sıfırlar (`finishs`, `progress`, `counters`, `pending_updates`), `integral` + `received_reward` korunur, info push + `daily_task_day_reset` audit; bekleyen görev ilerlemelerini `notify_daily_task_activity_task_update` yollar; pencere kapanınca `history` özeti + `daily_task_activity_expire` audit, `current=None`; pasifken state yaratmaz.
  - **Hook'lar:** `daily.add_progress` → `daily_activity.on_progress`: `defeat_beast`, `defeat_polar_terror`, `gather_<rid>` (sayısal → `gather_total`), `recruit_advanced`, `recruit_epic`; `features_live._finish_barrack_training` → `on_troops_trained(sid,count,bid)` → `train_power += troop_power[sid]×count`. İlerleme `min(counter, task.num)`; üst hedef alt hedefleri de tamamlar; 164 (paid) metriği yok → daima 0, asla tamamlanmaz.
  - **`req_daily_task_activity_get_task_reward {id,task_id}`:** doğal değilse eski `features.py` handler'ına delege; pasif/yanlış aktivite, bilinmeyen/başka aktivite görevi, bugün alınmış veya hedefe ulaşmamış görev 3503; başarıda 712 dışı yan ödüller `experts._grant_pairs(..., "daily_task_reward")` (audit `daily_task_claim`, resource/backpack push), `integral += hope`, `finishs[task_id]=true`, cevaptan sonra `srv.defer_push` ile `notify_daily_task_activity_integral_update {id,integral}`. Hope (712) backpack/resources'a yazılmaz.
  - **`req_daily_task_activity_get_integral_reward {id,integral}`:** geçersiz eşik/aktivite 3503; `integral < eşik` 3503; alınmış 3503; başarıda sandık `noraml_reward` `experts._grant_pairs(..., "daily_task_integral_reward")` (audit `daily_task_integral_reward`, push'lar), `received_reward[eşik]=true`.
- **Sınırlar / dürüst notlar:** 3 gün süre prefab kanıtı; günlük sıfırlama + 3 gün resmi Help Center/guides; 28 gün döngü / gün 2..4 / varyant sınırı gün 113 `estimated` (resmi rehber "between day 100 and day 113" + "occasional/monthly, no fixed date"). 164 gerçek para görevi ödeme sağlayıcısı olmadığından doğal oyunda tamamlanmaz (F2P 102 Hope → 110 sandığı açılmaz; sandık 110 yolu test fixture'ında integral 110 ile doğrulandı). Hope miktarı event dışına taşınmaz. Canlı 30101 **PID 19464** ile yeniden başlatıldı (01.01.2027 02:42 local / 23:42 UTC; state yedeği `backups\20270101_daily_task_activity\`, stderr 0 byte); canlı doğal hesap sunucu günü 1'de olduğundan etkinlik UTC gece yarısında (gün 2) otomatik açılır.
- **Test (`tools/test_natural_daily_activity.py`):** **57** check PASS — config (2 aktivite/10 görev tipleri/Hope dizileri/F2P 34 toplam 54/5 sandık eşik+ödüller+BuildMeta box ikonları/task id'leri/3 gün duration/name/712/mail 10077/36 troop power/proto tag); schedule (gün 1/5/29/33/113/117 pasif; gün 2..4, 30..32 start_ts; gün 114..116 ve 142 → 2414002; gün 86 → 2414001); taze gün 1 (56 push, info yok, tick/handler/hook state yaratmaz); erken varyant (gün 2 init 57 push + read-only; tick start audit+info; ikinci tick sessiz; `daily.add_progress defeat_beast` 5→1316000/1316001 5; +10→1316001 15; polar 3→1316002/03 3; gather 102 1.2M+103 1.8M→1316004/05 3M, `gather_any` yok sayılır; +7M→1316005 10M; recruit erken görevleri etkilemez; gerçek barrack finish 10100×16667×power3→train_power 50001→1316006 50k + 1316007/08 50001; ek güç 150k; claim 1316000 code0 Hope 2 + 100073×1/100013×10/100023×10 + backpack push + deferred integral_update {2414001,2} + audit; 712 backpack/resources'a yazılmaz; duplicate/1316003/unknown/yanlış aktivite 3503; 164 paid 0/3503; 4 free claim→integral 12; sandık 10→100003×3+610002×2+audit; duplicate/30/25/yanlış aktivite 3503; info payload; gün 2 rollover tick sıfırlama+info push+audit, integral 12/sandık 10 korunur; gün 2 9 free task +34→46, sandık 30 açılır 50 kilitli; gün 3 rollover+9 task→80, sandık 50/80 açılır, 110 80<110 kilitli; gün 5 archive/history/expire audit/init yok/claim 3503); FC varyantı (gün 114 init 2414002/13161xx/start_ts; tick start; hook ilerlemeleri 1316100..05/06/07/08; Epic +20→1316108 30; claim 1316106/07/08 Hope 2/4/10 + 100003×3+100032×20+100042×5 / 200202×10 / 500220×2+100081×5+100102×10; 6 free claim→34; sandık 10→100004×1+610002×5; fixture integral 110 sandık 110→501012×3+610002×20); legacy (init/tick yok, handler delegasyon code0 state yok); gerçek TCP (gün 2 login tick start audit, çift info yok; heartbeat tick task_update 1316000/1316001=5; claim code0; deferred integral_update response sonrası; restart persistence info integral 2/finish/progress; SQLite audit `daily_task_claim`=1 + `daily_task_activity_start`=1, snapshot integral 2).
- **Regresyon:** Yeni test 57 PASS; 46/46 `test_natural_*.py` PASS (gün 2-4 / 30-32 / 58-60 / 86-88 / 114-116 / 226-228 / 702 aktif penceresine düşen mevcut testlerin push sayıları güncellendi: infinite_box 57/58, lords_equipment 57, refine_science 87/88, truck_escort 59/60, unlock_module 86); smoke_handlers 2088/2088 legacy + 2088/2088 natural; test_daily 38, test_daily_hooks 15, test_new_player_start 51, test_furniture 41 PASS.
- **Push:** runtime + docs — 01.01.2027.
### 57) Curious Shop (activity 2702009, Duck Market / Wander Theater coin shop, tip 2702) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2702009]`: `activity_type 2702`, `activity_name duckmarket_ui_41`, `calendar_desc duckmarket_ui_48`, `icon activity_icon_2955001`, `main_icon_id 447`, `func_des 275`, `priority 997`, `calendar_show_rule 1`, `calendar_show_reward [510001,600025,600024,600023]`, `ending_reminder_item 620295`, `ending_reminder_seconds [43200]`; prefabda `duration` yok → BuildMeta default `[604800,0]` = 7 gün.
- **Config (`tools/gen_curious_shop_config.py` → `tools/curious_shop_config.json`):** `good_value_conf` 8 versiyon (activity 2702009): grup `5001..5008`, `open_time`/`sever_time` → etkin günler `1, 50, 70, 113, 155, 225, 323, 449` (5003 `open_time 50`, `sever_time 70`); hepsi `currency 620295`, `mail 10376`, `item_exchange [100001,1]`, `jump_activity [40036,2953]`. `good_value` 127 satır (grup 13/13/14/17/17/17/18/18), tümü `table 1`, `currency 620295`, `limit_buy` boş; `limit_type 0` (etkinlik) 119, `limit_type 1` (günlük UTC) 8; `item_num` varsayılan 1. `item_config[620295]` (expired 1, use_type 0, jump_id `[40036,2702,2702009]`), `item_config[100001]` (`result_condition [101,1]`, 1:1 dönüşüm), `mail_conf[10376]` (life 1209600 = 14 gün, subType 376). Örnek satırlar: 500101 = 510000×1 / 700 / limit 5 günlük, 500102 = 501001×1 / 72000 / limit 2 etkinlik, 500103 = 600025×5 / 1800 / limit 200, 500201 = 510000 / 600, 500301 = 510000 / 450.
- **Modül (`tools/curious_shop.py`):** ValueExchange ailesi: 10801 `req_value_exchange_exchange {id, idx, count}` → `{code}`, 10802 `req_value_exchange_free_exchange {id, idx}` (2702009'da table 2 yok → 3503), 10826 `notify_value_exchange_init {ve_info{id, preview_ts, start_ts, end_ts, exchange_data[{k,v}], version, is_free_exchange}}`.
  - Satın alma: hedef sürümün `good_value` satırı (`idx` örn 500101); `count <= 0` / bilinmeyen `idx` / başka sürümün ürünü → 3503; kalan limit yok veya `count > kalan` → 8701; yetersiz 620295 → 51; başarıda `price*count` 620295 düşer (`notify_backpack_update del`), `item_id * item_num * count` `experts._grant_pairs(..., "curious_shop_buy")` (ledger + add push'ları), `exchange_data[idx] += count`, `claims` (son 200), audit `curious_shop_buy`; mail ödülü `req_mail_receive` ile alınır.
  - Limitler: `limit_type 1` (8 günlük ürün) UTC gün dönümünde `exchange_data`'dan silinir; `limit_type 0` (119 etkinlik ürünü) çevrim boyunca kalır. Sürüm etkin gün değişimi (örn gün 69→70, 5002→5003) `exchange_data` sıfırlar, tam `notify_value_exchange_init` push + audit `curious_shop_version_change`.
  - Çizelge (estimated): Duck Market 2953001 ile eşleşik 28 günlük döngü, `offset_days 8`, 7 gün aktif (sunucu günleri 9..15; Duck Market 9..14 + 1 gün), koşul Fırın ≥ 6 + sunucu günü ≥ 8 + doğal hesap. `init_pushes` read-only; `tick` ilk açılışta state + init push, gün dönümünde günlük reset, pencere kapanışında arşiv; kapalıyken state yaratmaz.
  - Kapanış/dönüşüm: kalan 620295 varsa `100001 × kalan` (1:1) mail template 10376 (14 gün) ile gönderilir; doğrudan envantere yazılmaz, `notify_new_mail_syn` push; audit `curious_shop_convert_mail` + `curious_shop_expire`; state `archived`, `history` özeti (`conversion_mail_id`/`converted_amount`/`converted_currency`). State yoksa bile kapanış sonrası kalan coin bir kez dönüştürülür (`shop_expire_no_state`).
  - State `data["curious_shop"]`: `cycle_start/start_ts/end_ts/preview_ts/serial_no/version/exchange_data/is_free_exchange/day_key/claims/history/archived/conversion_mail_id/converted_amount/converted_currency/created_ts/updated_ts`. Legacy (non-natural) hesaplar ve id 2702003 istekleri `frozen_exchange.py` zincirine delege; handler zinciri `features_live` sonrası kurulur, `mock_server` init+tick sırası `frozen_exchange` → `curious_shop` → `daily_activity`.
- **Sınır / dürüst not:** 7 günlük süre prefab default `604800`'dan; pencere gün 9..15, Fırın ≥ 6 / gün ≥ 8 ve 28 gün döngü `estimated` (Duck Market ile eşleşik). `item_exchange [100001,1]` 1:1 kabul edildi (`item_config[100001].result_condition [101,1]`).
- **Test (`tools/test_natural_curious_shop.py`):** **47** check PASS — config (7 gün, reminder 620295/43200, 8 versiyon, 127 ürün, 8 günlük + 119 etkinlik limiti, örnek satırlar); schedule (gün 8 kapalı, gün 9..15 açık, sonraki döngü 37..43, Fırın 5 kapalı, gün 6 kapalı, legacy kapalı); taze gün-1 Fırın 1 (56 push, init yok, tick state yaratmaz); gün 9 (read-only init state'siz; tick state + init push; ikinci tick sessiz; 500101 ×1 → 700 coin düşer, +1 510000, add/del push, audit; ×4 limit 5; limit aşımı 8701; count 0/bilinmeyen idx/başka sürüm 3503; 100 coin ile 500102 → 51 state değişmez; 500102 ×2 → −144000 coin/+2 501001, 3. alım 8701; 500103 ×2 → +10 600025, 199 → 8701; free_exchange 3503; 2702003 delegasyonu ve bilinmeyen id 3503); UTC gün dönümü (günlük 500101 limiti sıfır, 500102/500103 korunur; ertesi gün 500101×5 tekrar, 500102 yine 8701); gün 69→70 sürüm geçişi (5002→5003, reset, init push version 5003, audit; eski ürün 3503, yeni 500301 alımı); kapanışta kalan 4321 coin → mail 10376 `100001×4321` (doğrudan grant yok, 14 gün deadline, `notify_new_mail_syn`, audit convert+expire, history; `req_mail_receive` → 100001×4321 + collected), ikinci tick sessiz; state'siz kapanışta 777 coin → mail + push + audit, ikinci tick sessiz; gün 16 FrozenExchange 2702003 ile birlikte (sadece 2702003 init; curious kapalı, 2702009 istek 3503); legacy (state yok, delegasyon); gerçek TCP + restart (exchange_data/coin/item kalıcı, init `exchange_data [{k:500101,v:2}]`, SQLite audit `curious_shop_buy` + snapshot).
- **Regresyon:** Yeni test 47 PASS; **47/47 `test_natural_*.py` PASS** (tamamı tek tek çalıştırıldı, 0 hata); `smoke_handlers.py` 2088/2088 legacy + 2088/2088 natural; `test_daily` 38, `test_daily_hooks` 15, `test_new_player_start` 51, `test_furniture` 41 PASS.
- **Canlı:** 01.01.2027 02:49 local restart **PID 18908**, `0.0.0.0:30101`, stderr 0 byte; state yedeği `backups\20270101_curious_shop\before_mock_state.*`; canlı doğal hesap Fırın 10, `curious_shop` state henüz yok (pencere gün 9..15). Gerçek UTC midnight sonrası (01.01.2027 00:00:06 UTC) Vision of Dawn doğrulaması: canlı state üzerinde `init_pushes` read-only `notify_daily_task_activity_info` 2414001 (start 1798761600, end 1799020800, 10 görev) döndürdü; state sha256 `82c96fc1790c…` değişmedi ve `daily_task_activity` state yaratılmadı (cihaz bağlı değil); aynı state kopyasında `tick` state + info push + audit `daily_task_activity_start` oluşturdu.
- **Push:** runtime + docs — 01.01.2027.

### 58) Target Integral / Development 2 günlük etkinlikleri (activity_type 2400, 2400001..2400018) — 01.01.2027
- **Client kanıtı:** `activity_prefab` 17 aktivite (2400001..2400016 + 2400018; 2400017 prefab'ı yok): `activity_type 2400`, `duration [172800,0]` = 2 gün, `priority 995`, `calendar_show_rule 1`. İsim/açıklamalar English client dil tablosundan (`game_languages_local_bin_en.ljbc` CFGS; FNV-1a sıralı hash + SDBM doğrulama) çözüldü: Plan your City, Working Overtime, Power Up, Defeat nearby beasts, Brothers in Arms, Develop new tech, War Preparation, City Development, Grow your heroes, Stand of Arms, Armament Competition (2400011/2400012), Officer Project (2400013/2400014), Grow your heroes (2400015), Defeat nearby beasts (2400016), Brothers in Arms (2400018).
- **Config (`tools/gen_target_integral_config.py` → `tools/target_integral_config.json`, 80 KB):** `target_activity_conf` 37 satır (BuildMeta default'larıyla; `warzone_day` 1/50/113/176/225/281/323/701; `conf_idx` 1-based raw index = proto `act_conf_id`; rewards grubu 1..18; `rank_reward_limit`; `login_preview` 2400005/2400018); `target_integral_reward` 218 satır (18 grup; `center_lv` Furnace tier 0/14/19/22/26/30; `sort`; integral eşiği; flat reward çiftleri; `idx` 1-based raw index = `reward_conf_idx`); `integral_activity_conf` 65 farklı task (`task_type`/`condition`/`num`/`reward`/`jump` + İngilizce açıklama); `target_rank_reward` 144 satır (18 stage × 8 rank bandı; stage 2400017 prefab'sız raw korunur); `systemconfig.target_activity` (`rank_mail_id 10293`, `reward_mail_id 10010`, `mail_rank_num 10`, `foreshow_open_condition [1,7]`, `login_foreshow_activity_id [2400005,2400018]`); `item_rules` (Rare 4 / Epic 9 / Mythic 61 shard `item_type` 1/2/3; 61 exclusive widget `cost_id`; 12 non-common expert sigil `item_type 6`, Common 570000 hariç; 36 speedup item).
- **Görev/mekanik eşlemesi:** puan = `floor(kümülatif miktar × reward / num)` (örn. 50 Hardened Alloy → 28 puan; 75 → 42). Kurallar: 125 `building_power`/`tech_power` (1 puan/power), 133 speedup construction/research/training/expert learning (1 puan/dk; general/gem speedup hariç), 158 `troop_power` (1 puan/power), 159 `train_level` Lv1..12 (hedef seviye reward'ı; terfi farkı = yeni seviye − önceki seviye puanı, type 999 açıklaması; 2070005 `rule_only`), 139 Canavar (1), 160 Polar Terror (3), 154 düşman Lv1..12 asker kaybı/yaralanması (Lv başına 1..17), 122 item kullanımı (`condition [200,item]` veya `[250,1/2/3/4/6]` Rare/Epic/Mythic shard, exclusive widget, non-common expert sigil), 271/272 Refined Fire Crystal (100082) bina (1500) / araştırma (1500), 150 Chief Gear skoru ×3, 151 Chief Charm skoru ×5.
- **Modül (`tools/target_integral.py`):** 10251 `req_target_integral_get_reward {id, stage}` → `{code}` (8001 already_get, 8002 stage_reward_not_exist, 8003 conf_not_exist, 8004 not_enough; başarıda `experts._grant_pairs(..., "target_integral_reward")` + resource/backpack add push + audit `target_integral_claim`); 10252 `req_target_integral_rank {id, all}` → `{code, rank, rank_data{key:uid, value:[integral,ts]}, all_rank_data}` (tek gerçek hesap: integral>0 → rank 1; all=true → [self], false → []); notify 10281 info (login init read-only), 10282 prepared (slot başı), 10283 preview (gelecek slot activity `login_preview=1`, 24s tahmini lead, Furnace≥7, slot başına bir kez), 10284 change_integral (tick'te `pushed_integral` farkı). State `data["target_integral"] = {current{id, slot_start, start_ts, end_ts, start_day, conf_idx, warzone_day, rewards_group, rank_reward_limit, login_preview, reward_conf_idx[], furnace_tier, integral, pushed_integral, received, task_acc, task_bonus, task_points, claims, ...}, preview, history[], updated_ts}`. Slot başında önceki current arşivlenir; integral ≥ `rank_reward_limit` ise `stage=activity id` rank 1 ödülü mail 10293 ile oluşturulur (`target_integral_rank_mail`; `req_mail_receive` ile alınır; 30 gün deadline estimated); audit `target_integral_start/score/claim/expire/rank_mail/preview`; legacy non-natural hesaplar eski generic handler'a delege (state yok).
- **Çizelge (estimated):** 2 günlük slot'lar doğal hesabın açılış UTC gece yarısına çapalı; 17 aktivite sırası `[2400001, 2400002, 2400003, 2400004, 2400005, 2400006, 2400007, 2400008, 2400009, 2400010, 2400011, 2400013, 2400012, 2400014, 2400015, 2400016, 2400018]`, 34 günlük döngü (her aktivite 2 gün, döngüde bir kez). Variant seçimi slot başlangıç gününe göre en yüksek `warzone_day ≤ gün`; reward tier slot başındaki Furnace ile kilitlenir (max `center_lv ≤ Furnace`). Resmi config'te takvim yok (sadece 2 gün süre ve `warzone_day` varyantları); sıra/gün/preview lead `estimated`.
- **Kancalar (gerçek state):** `GameState.add_item` negatif → `on_item_used` + `on_speedup`; `features_live._pay_cost(purpose="building")` → `on_refined_fc(100082,"building")`; `research._pay` → `on_refined_fc(100082,"research")`; `features_live._finish_building_queue` → `on_building_power` (`build_levels` power farkı); `research._finish_due` → `on_tech_power` (`add_combat`); `features_live._finish_barrack_training` → `on_troops_trained(sid,count,from_sid)` (`mobilization_config.troop_power` farkı + train_level/terfi farkı); `daily.add_progress` → `on_progress(defeat_beast/defeat_polar_terror)`; `lords_equipment._notify_score_delta` → `on_equip_score_delta/on_gem_score_delta`; `on_enemy_casualties(levels_counts)` gerçek PvP kayıtları için hazır.
- **Ek düzeltme:** doğal hesapta `req_building_queue_speed` artık item'ları doğrular ve `st.add_item(iid,-cnt)` ile düşer (yetersiz item 51, kuyruk bitmez); `use_diamond` kalan dakika başına 5 elmas harcar; legacy davranış korunur. Böylece hızlandırma puanı gerçek tüketimle oluşur.
- **Sınırlar / dürüst notlar:** (a) 2 günlük 17'li rotasyon, preview 24s ve 34 gün döngü `estimated`; (b) type 154 düşman asker kaybı (2400005/2400018) gerçek başka oyuncu/PvP olmadığından doğal oyunda 0 kalır; NPC asker uydurulmaz, hook API hazır; (c) 500235 Mithril tüketen doğal modül akışı henüz yok (hook item tüketiminde çalışır, testte doğrudan tüketimle doğrulandı); (d) 164/ödeme yok; (e) `center_lv` tier seçimi ve `act_conf_id`/`reward_conf_idx` raw index yorumu client `DevelopmentRead` + proto açıklamasına dayanır; (f) 2400017 prefab'sız, sadece raw rank stage config'te korunur; (g) terfi puanı type 999 açıklamasına göre fark (yeni − önceki) olarak uygulanır.
- **Test (`tools/test_natural_target_integral.py`):** **110** check PASS — config (17 aktivite/37 varyant/65 task/218 reward/18 rank stage, isimler/açıklamalar, kind eşlemesi, item rules, reward tier'ları), schedule/variant/conf_idx, taze gün1 57 push init + read-only + Furnace19/26 tier + preview penceresinde root None tick, tüm 17 aktivite gerçek hook/claim/rank/audit/push, rank mail + `req_mail_receive`, preview Furnace7/6 + tek sefer, late varyantlar (2400011 conf32 day701, 2400016 conf22 day303 group17), refined FC purpose hook'ları, building speedup tüketimi, legacy, gerçek TCP login/claim/rank/restart + SQLite audit/snapshot/resource_ledger.
- **Regresyon:** Yeni test 110 PASS; **48/48 `test_natural_*.py` PASS**; smoke 2088/2088 legacy + 2088/2088 natural; `test_daily` 38, `test_daily_hooks` 15, `test_new_player_start` 51, `test_furniture` 41 PASS. Baseline etkilenen testlerde doğal login push sayıları +1 güncellendi (gün1 56→57; örn. gün36 57→58, gün64 57→58, truck 59/60→60/61, unlock 86→87, refine 87/88→88/89, garden 56/59→57/60); smoke allowed errcodes 8001..8004 eklendi.
- **Canlı:** 01.01.2027 03:32 local restart **PID 20292**, `0.0.0.0:30101`, stderr 0 byte; state yedeği `backups\20270101_target_integral\before_mock_state.*`; canlı state sha256 `82c96fc1790c…` değişmedi, `target_integral` state henüz yok (cihaz bağlı değil). Canlı state read-only: 00:31 UTC'de slot 2400001 (Plan your City, start_ts 1798675200, end_ts 1798848000, act_conf_id 1, reward_conf_idx [1,2,3,4], integral 0); state kopyasında tick 2400001 current + `notify_target_integral_prepared` oluşturdu, read-only init state'e dokunmadı. Cihaz bağlanınca login batch'inde `notify_target_integral_info` alacak ve Fırın 20 paketiyle bina/araştırma gücünden gerçek puan kazanabilecek.
- **Push:** runtime + docs — 01.01.2027.

### 59) Thanksgiving Seven Days / CommonSevenDays 7 günlük sign-in (activity_type 2905, 2905001..2905004) — 01.01.2027
- **Client kanıtı:** `activity_prefab[2905001..2905004]` (BuildMeta default `duration [604800,0]` = 7 gün, `calendar_show_rule 2`): 2905001 **Harvest Messages** (`thanksgivingday_sign_ui_01` / `…_ui_07`: "Amidst autumn's bounty, let's share words of hope and gratitude."), 2905002 **Holiday Greetings** (`festival_sign_ui_01` / `festival_sign_txt_01`), 2905003 & 2905004 **Colorful Greetings** (`festival_sign_ui_03` / `festival_sign_txt_02`). `thanksgivingday_sign` (BuildMeta defaults `day=7`, `server_index=290500401`, `reward_1=[500220,1]`, `reward_2=[]`): her `server_index` `290500101..290500401` (activity_id×100+1) için 7 gün, `reward_1` ücretsiz / `reward_2` ücretli flat item çiftleri (ör. 290500101 gün1: 620132 Gourmet Bag×10 / 510001 Lucky Hero Gear Chest×2; gün2: 500240 Essence Stones×1 / 620132×20; gün7: 500220 Mythic General Hero Shard×1 / ×2). `292400101` satırları GardenSign'a ait (mevcut `garden_activity.py`), dışarıda bırakıldı. `thanksgivingday_config` (slot1 + BuildMeta: `payment_id 190099`, `item_1 620201`, `item_2 100095`, `alliance_gift 0`, `condition []`, `stamp ["1","9374%"]`; override'lar 290500101 `item_1 620132` / `stamp ["1","4646%"]`, 290500301 `stamp ["1","4586%"]`). `CommonSevenDaysCtrl/Helper/Read`: `sign_days` gün kilidi (`day ≤ sign_days`), `has_pay` ücretli track, `free_award_record` / `buy_award_record`, `last_sign_ts`, `serial_no`, `server_index`. Proto: `req_thanksgiving_sign_get_reward 15601 {id, day}` → `{code, received_mark[{day, receive_type[{k,v}]}]}`; `req_thanksgiving_sign_get_all_reward 15602 {id}` → `{code, rewards[{id,count}], received_mark}`; `notify_thanksgiving_sign_info 15610 {info{id, start_ts, end_ts, serial_no, server_index, last_sign_ts, sign_days, free_award_record[], buy_award_record[], has_pay}}`; `notify_thanksgiving_sign_purchase 15611 {id}`. Hata kodları: 11821 not_open, 11822 exceed_sign_day, 11823 already_get, 11824 conf_not_exist, 11825 reward_count_not_enough, 11826 empty_reward, 11827 repeat_purchase, 11828 buy_server_index_error; reward type 1=free, 2=paid.
- **Config (`tools/gen_thanksgiving_sign_config.py` → `tools/thanksgiving_sign_config.json`):** 4 aktivite, 28 gün satırı (4×7), 10 item adı; `pay` bloğu (`conf_index`, `item_1`, `item_2`, `payment_id`, `alliance_gift`, `stamp`, `condition`); `schedule` (`cycle_days 28, offset_days 1, active_days 7, variants [2905001,2905002,2905003,2905004], estimated true`); `system.protocols` 15601/15602/15610/15611 ve `system.errors` 11821..11828.
- **Modül (`tools/thanksgiving_sign.py`):** State `data["thanksgiving_sign"] = {current{id, server_index, start_ts, end_ts, serial_no, sign_days, last_sign_ts, day_key, free_award_record[], buy_award_record[], has_pay, claims[], created_ts, updated_ts, archived}, history[], updated_ts}`. `init_pushes` read-only `notify_thanksgiving_sign_info`; `tick` slot başında state + audit `thanksgiving_sign_start`, UTC gün dönümünde `sign_days` +1 (max 7, `last_sign_ts = start + (sign_days-1)*86400`, audit `thanksgiving_sign_day`, non-login istekte info push), etkinlik bitiminde arşiv + audit `thanksgiving_sign_expire`; `req_thanksgiving_sign_get_reward` gün için uygun tüm tipleri verir (free; `has_pay` ise paid), `experts._grant_pairs(..., "thanksgiving_sign_reward")` + resource/backpack add push + audit `thanksgiving_sign_claim`, cevap `received_mark` (tip 1/2); `req_thanksgiving_sign_get_all_reward` 1..sign_days arası tüm uygun günleri toplar, `rewards` agregat + `received_mark`, audit `thanksgiving_sign_claim_all`, alınacak yoksa 11825. Gün/etkinlik doğrulaması: yanlış/aktif olmayan id 11821; gün aralığı dışı 11824; `day > sign_days` 11822; zaten alınmış 11823. Legacy non-natural hesaplar eski handler'lara delege (state yok).
- **Çizelge (estimated):** Client config'te takvim yok (mevsimsel tatil sign-in'leri). 28 günlük döngü doğal hesabın açılış UTC gece yarısına çapalı; etkinlik döngü günleri **2..8** (offset 1 gün + 7 gün = prefab `duration [604800,0]`), varyant `cycle_index % 4` sırasıyla **2905001 → 2905002 → 2905003 → 2905004** (112 günlük süper döngü). Gün 1 taze hesap baseline'ı korunur (57 push); canlı hesap sunucu günü 2'de 2905001 ile başlar.
- **Sınırlar / dürüst notlar:** (a) 28 gün döngü / gün 2..8 / 4'lü varyant sırası `estimated` (gerçek oyun mevsimsel takvim); (b) **ücretli track (`has_pay`, `notify_thanksgiving_sign_purchase`):** gerçek ödeme sağlayıcısı/PayCtrl olmadığından doğal hesapta `has_pay=false` kalır, paid `reward_2` doğal akışta alınamaz; paid dal `has_pay=true` fixture'ı ile test edildi (ödeme endpoint'i yok); (c) `sign_days` UTC gün dönümünde otomatik artar (lunar saat/`last_sign_ts` gün başlangıcı olarak modellendi; ayrı "sign" isteği yok); (d) GardenSign `292400101` bu modüle dahil edilmedi; (e) ödeme bildirimi 15611 yalnız gelecekteki ödeme entegrasyonu içindir, doğal oyunda gönderilmez.
- **Test (`tools/test_natural_thanksgiving_sign.py`):** **50** check PASS — config (4 aktivite/28 gün/10 item, isimler, reward çiftleri, pay config/stamp, protocols/errors); schedule (gün1 pasif, gün2..8 2905001, gün30 2905002, gün36 son gün, gün37 kapalı, gün58 2905003, gün86 2905004, gün114 2905001 serial5; sign_days 1..7); taze gün1 57 push (sign push yok) + tick state yok; gün2 init 59 push (target + daily_activity + sign) read-only, info 2905001/server_index 290500101/sign_days1/start day2/end day9; tick start audit; gün1 free claim (620132×10, received_mark tip1, backpack push, audit), duplicate 11823, gün2 11822, gün0/8 11824, yanlış id 11821; gün dönümü tick sign_days2 + info push + audit, ikinci tick sessiz, gün2 free claim (500240×1); get_all gün2 (620132×10) + ikinci 11825 + yanlış id 11821; gün8 sign_days7, paid kilitli get_all tüm 7 free ödül agregatı (620132×10,500240×1,500231×2,100003×5,200104×1,510001×1,500220×1), paid kayıt boş; paid fixture gün8 get_all free+paid (620132=60,500240=3,500231=7,510001=3,500220=3...), her iki kayıt [1..7]; paid tek gün (önce free sonra has_pay true → yalnız tip2 510001×2; ikisi birlikteyken tek istekte tip1+2); rollover gün3..8 ve gün9 expiry (history, audit, init yok, claim 11821); gün30/58/86 varyantları (2905002/03/04 server_index, day1 free+paid 620201); legacy (state yok, delegasyon); gerçek TCP login init 1× notify_thanksgiving_sign_info 2905001 sign_days1, claim gün1 code0 `received_mark` map {1:{day1, receive_type{1:{k1,v true}}}}, duplicate 11823 boş received_mark, restart persistence + tick sessiz + SQLite audit `thanksgiving_sign_claim/start` + snapshot state/620132×10.
- **Regresyon:** Yeni test 50 PASS; **49/49 `test_natural_*.py` PASS**; smoke_handlers 2088/2088 legacy + 2088/2088 natural (allowed errcodes 11821..11828 eklendi); doğal login push sayıları aktif pencerelerde (gün 2..8 / 30..36 / 58..64 / 86..92 / …) +1 güncellendi: daily_activity (gün2/114), arena_slg (gün64), arena_slg_cross (gün64), arena_explore_cross (gün36), infinite_box (gün2/3), lords_equipment (gün2), polar_expedition (gün7), refine_science (gün226), truck_escort (gün4/5), unlock_module (gün702).
- **Canlı:** 01.01.2027 03:45 local restart **PID 11836**, `0.0.0.0:30101`, stderr 0 byte; state yedeği `backups\20270101_thanksgiving_sign\before_mock_state.*`; canlı state sha256 `82c96fc1790c…` değişmedi, `thanksgiving_sign` state henüz yok (cihaz bağlı değil). Canlı state read-only (00:45 UTC, sunucu günü 2): `notify_thanksgiving_sign_info` → id 2905001, server_index 290500101, sign_days 1, start_ts 1798761600, end_ts 1799366400, free/buy kayıtları boş, has_pay false; ayrıca `notify_target_integral_info` 2400001 ve `notify_daily_task_activity_info` 2414001 (10 görev). State kopyasında `make_init_pushes` 61 push; tick 2905001 current + `thanksgiving_sign_start` audit + `notify_thanksgiving_sign_info` ve target 2400001 prepared oluşturdu, canlı state'e dokunulmadı.
- **Push:** runtime + docs — 01.01.2027.


## Sistem matrisi (özet)

| Alan | Durum | Not / Kanıt |
|---|---|---|
| TCP/sproto/login/init push | ✅ | `mock_server.py`, `pysproto.py`; smoke 2086/2086 (legacy+natural) |
| SQLite state + JSON ayna + audit/ledger/request_log | ✅ | `game_db.py`, `game_state.py`; natural testleri |
| Doğal Fırın 1 başlangıcı | ✅ | `new_player_seed.py`; 4 bina, 4 survivor/2 yatak, hero 50006, kaynak init_item |
| Bina inşaat/yükseltme/kuyruk/iptal | 🟡 | config cost/time/preCond + tick gerçek; süreler 100× ölçekli (env ile ayarlanır) |
| Mobilya oluşturma/yükseltme | ✅ | `furniture.py`, 215 fid/2195 seviye; test 41 |
| Kaynak üretimi / offline birikim | 🟡 | `economy.py` çalışıyor; output katsayıları `estimated` (client config'te yok) |
| Survivor atama/çalışma | ✅/🟡 | doğrulama + push + audit; `guide.py` Survivors_Join gerçek yatak (308/102) şartıyla 0/2/3 survivor ekler, Plot_StoryLine step 8 4. survivor'ı öldürür; hastane/ileri cure akışı geniş test bekliyor |
| Araştırma ağacı | ✅/🟡 | `research.py` config maliyet/süre/ön koşul + tick; 10011 doğal test; tüm ağaç geniş test bekliyor |
| Crystal bilimleri (Firecrystal/Spar 37 + Refine Science 45) | ✅/🟡 | `tools/refine_science.py` + `refine_science_config.json` (bölüm 23): 30+69 tech, 264+1662 seviye (78 zero-time), ortak tek kuyruk, 8 req + 6 notify, elmas/item hızlandırma, anında bitirme (steel grubu + elmas), %50 stop iadesi, 4105/4206/60/51 kodları, tick/offline, login all_research yalnız state doluysa, audit/ledger, `compute_power` add_combat, doğal kapı F35+gün 225/701, legacy delegasyon; `test_natural_refine_science` **51**. Kaynak/kapı (bölüm 24): `spar_purify.py` (bina 336; günlük 9 kademe → 100081, haftalık 100082, %50 ilk işlem indirimi, 10051-10055 kodları), mağaza 1101 (106/100081 → 100083, `count`, gün 225 açılışı, ürün `refresh_condition`), bina 336 gün 155 kapısı, kışla T11/T12 eğitim/yükseltme kapısı (7007/8007/9007, 10006/11006/12006); `test_natural_spar_purify` **60**; Spar Laboratory etkinliği (bölüm 25): `spar_laboratory.py` + `spar_laboratory_config.json` (activity 2602001-2602004, 4 faz × 48s, görev 137/122, hediye 500 elmas → 720001, takaslar, `notify_spar_laboratory_*`, 9951-9956 kodları, radar/toplama kancaları, audit/ledger); `test_natural_spar_laboratory` **47**; FireCrystalLeak (bölüm 26): `fire_crystal_leak.py` + `fire_crystal_leak_config.json` (activity 2705001 tip 2705, 8 tablo, 76 mağaza satırı, 10 tip-11 intel olayı, 610601 mağaza + ek ödül + döngü sonu dönüşümü, 10201/10202/51/3503, radar ACTIVE havuzu 2 tip-11, audit/ledger, legacy delegasyon); `test_natural_firecrystal_leak` **45**; Firecrystal Science Week (bölüm 27): `firecrystal_week.py` + `firecrystal_week_config.json` (9 görev: 105 giriş 1/3/5, 134 intel 10/20/40, 160 Polar Terror 5/15/30; 4 grup × 9 ödül (ücretsiz 277+100083, ücretli ekstra 100083+steel); 4 integral sandığı 2/4/6/8; Pazartesi UTC reset; `req_get_firecrystal_quest_award` / `req_get_firecrystal_chest_award`; 40172/40173/901/3503; radar intel + Polar Terror + tick login kancaları; War Academy 337 doğal ilk inşa lv35 + modül 37/33/34 kapıları); `test_natural_firecrystal_week` **48**. Kalan crystal: `firecrystal_points_config` Alliance Mobilization puanlarıdır (100083 kaynağı değil); UI sıralama/help update testi. Ayrıca Polar Expedition / Journey of Light (bölüm 28): `polar_expedition.py` + `polar_expedition_config.json` (activity 2937001, 4 ekip, 8h uçuş, 5g keşif + 1g toplama, 6 ödül grubu/5 hediye grubu, 700016..700019 sandıkları, %90/10 uçuş + 3→1 merge, 14 sefer ödülü, günlük 700020, `req_use_item` sandık açma, settlement otomatik açma, 10 req + 2 notify, 16651..16663, legacy delegasyon); `test_natural_polar_expedition` **70**; Tundra Trade Route / Truck Escort (bölüm 29): `truck_escort.py` + `truck_escort_config.json` (activity 2426001/2426002, 4 aşama, Fırın 6/12 kapıları, 4 sefer + 2 slot, kalite yenileme + SSR garanti, 820 rota, 26 drop tablosu, 8'li NPC yağma + dünya march'ı, 50% yağma payı, 600s cooldown, destek birimi/helper + NPC işe alımı, predator tick, `req_world_march` type 23, `req_world_march_detail`, 22 uç + 8 notify, `battle_report` binary, legacy delegasyon); `test_natural_truck_escort` **122** |
| Kahraman seviye/yıldız/yetenek/çağırma/search | ✅ | client hero_level + Hero EXP 107; shard ile recruit/star; ücretsiz 5 + epik; skill modülü |
| Başkomutan Ekipmanı / Tılsımı (Chief Gear/Charm) | ✅ | `lords_equipment.py` + `lords_equipment_config.json`: 906 ekipman + 228 gem, Fırın 20/22/25, gün 176/365/281/533, gerçek maliyet/push/audit/güç, mobilization 150/151; test 51 (bölüm 33) |
| Fortress / Fort War (PivotFight) | ✅/🟡 | `fort_war.py` + `fort_war_config.json`: 16 kale (4 tip21 + 12 tip22), 304 NPC binası, 25 hedef, 10 sezon bandı, 2432 özel ödül satırı, 4 drop, 12 NPC gücü; 8 haftalık sezon (Pzt önizleme / Sal-Cum başvuru / Cum 5 slot 2s savaş / Cmt-Pzt koruma), 13 req + 3 cheat + 6 notify, otomatik başvuru, NPC %15 solo güç + otomatik savunma (estimated), ilk fetih/işgal/kontrol drop ödülleri, özel+savaşçı havuzu dağıtımı (8303..8315), faz puanı + sezon sonu posta ödülü, çok haftalı offline catch-up, audit/ledger, legacy delegasyon; test 71 (bölüm 35) |
| Triangle War / Strongest Kingdom (activity 2920001 + solo warzone) | ✅/🟡 | `triangle_war.py` + `triangle_war_config.json`: 22 activity req + 19 warzone req + 6 cheat (doğalda 3503), 94 bina/konum, 126 `from`+`bidirect` kenar, 30 speedup item; haftalık 6 günlük çizelge (Vote 2g, SignUp 2g, Matching 1g, Fighting 1g, Pazar kapalı; estimated); yerel savaşçı/yedek varsa solo NPC korumalı savaş alanı (3 formasyon march, Dijkstra hareket, aşamalı kilit, NPC savaşları, loss/auto+manuel revive, conscription, speedup/battle_speedup, lord, rapor+battle_report struct, skor, rank1 ittifak+kişisel+exploit postası, warzone_result, gerçek sıralamayla like_mvp, offline catch-up, haftalık arşiv/MVP); yoksa config bye postası; tüm push'lar client wire formatında (NPC `defenses`+`monsters_list`, path kaynak dahil); audit/ledger; legacy delegasyon; test 130 (bölüm 37). Solo NPC %15, kayıp oranları, `match_count=max(15)` ve elmas hızlandırma estimated; rakip ittifak/oyuncu yok. |
| Frostfire Mine / Frostfire War (MineWar, activity 2417001) | ✅/🟡 | `frostfire_war.py` + `frostfire_war_config.json`: 23 req + 3 cheat (doğalda 3503), 24 notify şeması; 7 günlük UTC slot [2,5,11,14,16,18,21], T-600 başvuru, T'de açılan 180s hazırlık + 1620s savaş (toplam 1800s), Smelter T+1380; 4 kaynak (8/16/32/200 hız, 8640/17280/34560/4000, guard 315k/1.95M/18.81M), 12 patrol (75/150 XP, 315k..106.92M), 10 skill (5 eşik 200..2300), 6 görev, 40 rank, 10 Smelter ödülü; 240×240 harita, 36 damar + 36 patrol + 6 Outburst, 801 pickup/802 patrol/803 damar/804 Smelter/805 burst march, formasyon/güç, yaralı kahraman, skill 1..10, Kathy 7009 (XP/toplama/savaş/200k eşik), skor tag 1..9, Smelter sıralaması, settlement rank+görev+Kathy postaları, offline catch-up, gün devri, audit/ledger; test 162 (bölüm 38). Etkinlik günü çapası, yerleşim, taban hız, skill 5/6 tetikleyicileri estimated; rakip Chief yok. |
| SLG 3 League / 3-Team Champion (activity 2980001, tip 2980) | ✅/🟡 | `slg3_league.py` + `slg3_league_config.json`: 24 req + 7 cheat (doğalda 3503) + 6 notify; 8 günlük döngü (1g preview + 2g başvuru + 1g eleme + 1g nakavt + 35s final + 37s gösterim; estimated çapa sunucu açılış UTC gece yarısı), Fırın 30 kapısı; 3 formasyon × 3 kahraman / 3 asker tipi, kapasite 100500, güç=kahraman+asker tier; eleme 10 tur (1s aralık, +12s başlar, 900s settlement), nakavt `[1,5,7]`, final `[57,61,63]`, hükmen galibiyet / 3 yenilgide eleme, galibiyet ödülü toplu talebi, Top 64/katılım/şampiyon/rank postaları; 3v3 röle savaş motoru + overview/battle_report/share; 70 görev (105 giriş, 120 bağış, 137 meat, 160 Polar Terror, 133 hızlandırma) + kancalar; guess (700101, min1/max200/limit5, 300s iptal cd, odds2, posta 341/342) ve like (3×100003) gerçek kurallar; mağaza 2601 gerçek 16 ürün + sezon sıfırlama; SQLite/JSON kalıcılık, offline catch-up, audit; legacy delegasyon; test 114 (bölüm 39). Tek hesapta rakip Chief yok: maçlar hükmen, guess/like üçüncü taraf olmadan boş/engelli; `server_reward` postalanmaz. |
| Hero gear doğal kaynağı + giyme/güçlendirme | ✅/🟡 | `arena.py` 800038 drop → `equipment.common_gear` (backpack değil) + `equip_common` push; `features.py` uid=0/eid giyme + `hero_gear.py` common gear ile XP güçlendirme; test 8. `quick_wear` doğal 3503; break/temper ileri mekanikleri legacy |
| Kışla / asker eğitimi | ✅/🟡 | 321-323 T1 config maliyet/süre; hastane/ileri seviye doğal akışı `test_natural_midgame` ile F10/F13/F18 doğrulandı; T11/T12 doğal kapısı (spar 7007/8007/9007, refine 10006/11006/12006) `test_natural_spar_purify` 60 ile doğrulandı (legacy serbest) |
| Hastane / yaralı asker | ✅/🟡 | `hospital.py` + `natural_cleanup.py` bina 331 (F10) kapısı; doğal dünya savaşı %10 `estimated` yaralı + `notify_hospital_wound_soldiers`/audit; gerçek tedavi kuyruğu/maliyet/ledger/tick/restart; test 23. Kapasite buff'ları yok |
| Dünya haritası / march / gather | 🟡 | doğal guard + asker rezerv/iade + gather; savaş formülleri/hediye dengeleri basitleştirilmiş legacy |
| İttifak çekirdeği | ✅ | `alliance_core.py`; test 79; gerçek kurma/katılma/başvuru/ayarlar/üyelik |
| İttifak bilimi | ✅/🟡 | `alliance_science.py` doğal NPC'siz donasyon; tam araştırma/seviye akışı geniş test bekliyor |
| Günlük görevler / keşif | ✅ | `daily.py`, `explore.py`; doğal testte görev 1320040, stage 1..7, hang-up |
| Online ödül | ✅ | `online_reward.py` config drop + cooldown; test 73 |
| 7 günlük giriş (seven sign) | ✅ | `seven_sign.py` client 7 ödül; günlük açılan gün + tek tık; test 94 |
| Etkinlikler (Duel/Showdown/Supremacy/Arsenal/Labyrinth/Homeland/Travel/Pets/Experts/Radar/Arena) | 🟡 | Doğal sezon çapası (hesap açılış günü gece yarısı; haftalık/21g) Supremacy/Arsenal League/Arsenal War/Alliance Showdown/Alliance Duel'de uygulandı (`test_event_calendar` 14); Daybreak Island Fırın19'da açılıyor + Garden Guide/7 gün Home Sign (`test_garden_activity` 34); diğer etkinliklerin doğal Fırın/gün kilitleri ve generic mock event'lerin gerçek modülleri sürüyor (3503) |
| Capital War başkanlık | 🟡 | 108 check; doğal hesapta etkinlik başlangıç seviyesi/takvimi yok |
| Alliance Duel doğal kapısı | ✅/🟡 | `alliance_duel.py` + `natural_cleanup.py`: client `activity_prefab[2425001].open_condiftion=[1,6]` → Fırın 6 + gerçek ittifak (`data.alliance`, alliance_core); öncesi tüm `req_alliance_duel_*` 12606 + state koruması, kapalı init payload (id0/boş stage_ts/is_can false), skor hook/tick sessiz; ittifak kurulunca döngü başına bir kez aktif duyuru + normal akış; test 27. Showdown prefab'ında açılış koşulu yok (boş) — ayrıca incelenecek |
| Capital War doğal takvimi | ✅/🟡 | `capital_war.py` + `live_state.py` + `natural_cleanup.py`: doğal hesap state 0/başkansız başlar (legacy mock preset temizlenir), `open_ts = UTC gece yarısı + 53 gün`, görünürlük 7 gün önce (client formülü), ilk savaş `open_ts` sonrası ilk Cumartesi 12:00 UTC + haftalık 5 saatlik pencereler, mevcut Sunfire Castle dünya savaşı/finalize akışı; tüm `req_capital_war_*` açılış öncesi 3503 + state koruması; test 31. Haftalık gün/ilk savaş eşlemesi `estimated` |
| Arena doğal açılışı | ✅/🟡 | `arena.py` bina 326 (Arena) lv>=1 kapısı: doğal hesapta bina öncesi tüm düzenli `req_arena_*` 3503 + state mutasyonu yok; F7'de 326 inşaatı 3503, F8'de gerçek kuyruk/süre; **regular explore cross-server `arena_type=2`** (bölüm 41): SLG günü (<64) öncesi client `IsOpenCrossArena` formülüyle 1/0→2/1, `notify_arena_init`/`notify_arena_info_update`/`rank_range cross_groupid` tutarlı, günlük `rank_type 1/3` + sezon `rank_type 2/4` posta settlement (UTC gün/Pazartesi, `day_rank_remain=3`/`week_rank_remain=1` retention+backfill estimated, cross sezon rank<=500), bina 326 yokken retro ödül yok, migration/mode geçişi audit; test 45
| Arena SLG (expedition arena) | ✅/🟡 | `arena_slg.py` + `arena_slg_config.json`: client `open_limit [11,64]` → BattleFieldDay (sunucu günü) >= 64; 12 `req_arena_slg_*` kapı öncesi 3503 + state/audit koruması, kapalı init (arena_type 1); gün 64'te **cross-server SLG `arena_type=4` / `cross_groupid=1`** (client `ArenaCtrl.IsOpenCrossArena` formülü: `cross_server_open_time=30 <= DayCount(open, GetSeasonEndTime()-604800)`, açılış hafta sonu uzatması dahil; gün 64'te koşul zorunlu sağlanır, 3/0 local fallback config'e bağlı), `notify_arena_init`/`notify_arena_info_update`/`notify_arena_slg_init` tutarlı 4/1, mod geçişi `mode_history`/audit, cross günlük `rank_type 3` + sezon `rank_type 4`, cross posta sınırı rank<=500 (`cross_server_mail_rank`, estimated), gerçek robot/formation/ELO/ödül/challenge/refresh/daily/rank/rapor + ledger/audit; **haftalık sezon settlement** (Pazartesi 00:00 UTC, rank_type 4 posta ödülü, `season_history`, audit, `notify_new_mail_syn`; doğal mail receive kaynak yönlendirmesi) — test 60 + sezon 23 + cross 34 (bölüm 40). Kalan limitler: tek gerçek hesap/krallık grubu (grup 1), regular explore cross bölüm 41'de tamamlandı, troop_limit taban 500 (araştırma bonusu yok), battle_report özet binary; gerçek istemci Arena UI doğrulaması Android engeli nedeniyle bekliyor |
| Infinite Box (activity 2510001, tip 2510) | ✅/🟡 | `infinite_box.py` + `infinite_box_config.json`: activity 48s, 28 günlük estimated döngü (sunucu günü 3-4), 6 sunucu-gün grubu × 3 Fırın bandı → 16 ödül grubu (çift seçim), 16×31 hediye (21 ücretsiz + 10 ücretli, FPFFP deseni, gerçek ödüller), 160 recharge_idx→payment_id, 6 hata kodu 9901..9906; `req_infinite_box_get_reward` (ücretsiz sipariş, ledger+backpack, tekrar engeli), `req_infinite_box_change_group` (grup seçimi/9905/9906), `apply_paid_order` iç ödeme hook'u (client'a açık değil), `notify_infinite_box_info`/`notify_infinite_box_prepared` push, döngü arşivi, audit/ledger, restart; `test_natural_infinite_box.py` 35 (bölüm 42). Kalan: ücretli siparişler ödeme sağlayıcısı yok → 9902 (sahte satın alma yok); çizelge estimated |
| Red Packet / Lucky Pouch (8 req) | ✅/🟡 | `red_packet.py` + `red_packet_config.json` + `gen_red_packet_config.py`: `red_packet_config` (28 karakter, refresh 1s, save_time 7g, gift_limit 1:10/2:200/3:5/4:10/5:10, collect_limit Fırın>=10), `red_packet_reward` 25 satır (Normal/Vvip/Furnace×20/Birthday×2/VipMonthly), `item_config` use_type=39 25 item→config eşlemesi, 20 hata kodu (16871..16888 + 51/52). 8 gerçek handler: send (ittifak 16873, item tüketimi, alliance + opsiyonel world_index, gönderene günlük limite sayılmayan bonus pay, ledger `red_packet_sender_reward`, audit, push), refresh (kanal cooldown 16877, tip filtresi, aid), brief/detail/exist, get (kendi 16887, süre 16880, bitmiş 16881, tekrar 16879, günlük limit 16876, dünya Fırın<10 3503, aid 16882; pay `single_reward_limit` içinde ve toplam `reward`, son hak kalan; ledger `red_packet_get`; audit; finish push), UTC gün reset + 7 gün arşiv tick; `req_use_item` red packet item guard 52; legacy delegasyon; `test_natural_red_packet.py` 47 (bölüm 43). Kalan: tek hesap kendi paketini alamaz (inbound claim fixture ile test), `guarant/original` bonus %50 formülü ve küfür filtresi bağlı değil |
| Lost Treasurebox / FiveDaysRecharge (tip 2706) | ✅/🟡 | `lost_treasurebox.py` + `lost_treasurebox_config.json` + `gen_lost_treasurebox_config.py`: iki activity_prefab (2706001 6 gün / 2706002 7 gün), 7 grup (8..14) gün aralığı koşulları (1-69/70-154/155-224/225-322/323-448/449+, grup 8 fallback), 14×5 günlük paket id, 35 gerçek paket (payment_id 110499, 4.99 USD, gerçek gift_reward), 7 grand_prix seçim havuzu + reissue, drop 800601 10 ağırlıklı giriş, mail_id 10079, hatalar 10501/10502/10503. 3 gerçek handler: daily reward (UTC günü 1 kez, ağırlıklı drop, ledger, audit, push, tekrar 10501), set_grand_idx (havuz doğrulaması 10502, audit/info push), get_grand_reward (5 paket şartı 10503, seçilen ödül çifti, tekrar 10501); `apply_purchase` iç ödeme hook'u (client'a açık değil; ledger `lost_treasurebox_purchase`, purchase_pushes), expiry tick arşiv + `reissue_reward` postası (mail 10079, notify_new_mail_syn), read-only init push (gün 1'de 56); legacy delegasyon; `test_natural_lost_treasurebox.py` 44 (bölüm 44). Kalan: premium paketler ödeme sağlayıcısı yok → doğal solo grand 10503 (sahte satın alma yok); 28 günlük çevrim + reissue semantiği estimated |
| Balloon / Dead Shot (activity 2965001, tip 2965) | ✅/🟡 | `balloon.py` + `balloon_config.json` + `gen_balloon_config.py`: kalıcı activity (`duration 863913600`), 5 grup × 14 günlük döngü (çapa sunucu gün 8 UTC, estimated), günlük 12 gün giriş serisi (60 satır), 20 sandık drop tablosu (`100g00l`, 250 ağırlıklı giriş, toplam 10000, süper ağırlık %6/13.5/29/62.5), 20 exchange eşiği (5..1000), 7 hata kodu 40501..40507; uygunluk Fırın ≥ 7 (resmi) + sunucu günü ≥ 8 (estimated). 7 client req + watch/rsp: start_level (Free 0× / Normal 1× / Boss 5× `700050`, basePoint 1/1/5), hit (12 hedef = 2 Key + 6 Up + 4 Boost, 2 Key bitirir, 2 Up sandık kalitesi +1 max 4, Boost sandık sayısı +1), ağırlıklı drop + `experts._grant_pairs` (ledger `balloon_level_reward`), base sayılı `notify_balloon_level_end`, kişisel `level_record` (max 100), Big/Super küresel kayıt (yalnız kendi gerçek sonucu, record_id artan), sign_reward/all (çift ödül engeli, ledger `balloon_sign_reward`), coin_exchange/all (10 coin/paid token, ücretsiz 0, ledger `balloon_coin_exchange`), panel, watch/rsp; tick günlük sign + döngü/grup reset, read-only init push (uygun hesapta +1; F1/gün1 56 korunur); audit + restart kalıcı; `test_natural_balloon.py` 158 (bölüm 45). Kalan: `balloon_stage.point_get` semantiği kullanılmadı, `super_reward_idx` yorumu estimated; çok hesaplı küresel kayıt yarışı yok |
| Souvenir / Birthday Card (630001..630020) | ✅/🟡 | `souvenir.py` + `souvenir_config.json` + `gen_souvenir_config.py`: 20 kart (BuildMeta default type 2023 + 630002 2024 / 630003 2025 / 630004 2026 (red_packet 620285) / 630005 2027 (red_packet 620306), 630006..020 default), kart başına 3 tek seferlik kutu (`reward_1/2/3` = 100004/510001/500220/200105 item’ları; kart tüketilmez), hatalar 16701/16702/16703, `notify_souvenir_info` (kart sahiplenilince/claim sonrası; taze 56 korunur), `req_souvenir_get_birthday_wish` (birthday red packet 620285/620306 → red_packet_chat 1..15), iç `record_birthday_wish` çok hesaplı hook (solo doğal liste boş, sahte NPC yok), `req_use_item` kart guard 52 (red packet guard zinciri korunur), audit `souvenir_get_reward`, `experts._grant_pairs` ledger `souvenir_reward` (varsayılan item-only), legacy delegasyon; `test_natural_souvenir.py` 61 (bölüm 46). Kalan: doğum günü dilekleri gerçek başka oyuncu claim’i gerektirir; kart elde etme kaynağı dış akış |
| Araştırma tabanlı troop_limit | ✅ | `research.py`: `troop_limit_bonus`/`troop_limit` (base 500 + `researched` içindeki `add_type_vaule=10506` teknolojilerin mevcut seviye `value` toplamı; 3014/3037/3057/3080/3100/3123; 3014 lv1/2/3 = +320/+640/+1000). `gen_research_config.py` `technology_config` `slot1` okuma düzeltmesi + `tech` 191 satır + `add_type_vaule` + meta (`troop_limit_tech_ids`). Entegrasyon: `arena_slg._troop_limit` (oluşturma/kaydetme 3503 `over_troop_limit`), `frostfire_war._troop_capacity` (+skill3), `truck_escort._auto_soldiers`, `features_live._natural_march_check` (doğal march kapasite 3503), SLG3 özel 100500 korunur; `test_natural_troop_limit.py` 26 (bölüm 47). Kalan: hero/ittifak/pet/eşya/yüzde boost kaynakları bağlanmadı |
| Duck Market / Wander Theater (activity 2953001, tip 2953) | ✅/🟡 | `duck_market.py` + `duck_market_config.json` + `gen_duck_market_config.py`: 6 günlük activity_prefab 2953001 (2953) / 2954001 (2954 görev) / 2702009 (2702 mağaza); 5 gerçek handler (`gacha`, `reward`, `get_quest_award`, `get_cost_award`, `records`) + 2 notify; 16 gacha grubu (normal 7 kat / Astral 8 kat), 374 ağırlıklı reward satırı (152 reward_id; coin merdiveni 50..120000), 21 extra_reward eşiği (100..5900 → 620295), 4 olasılık kuralı (80/19.5/0.5; 24/5.9/0.1+60/10; 19.4/0.59/0.01+70/10; yıldız 72/14/8/4/2), koruma sayacı (3 engelleme → garanti), 5 yıldız → Astral (girişte yıldız sıfırlama, çıkışta normal 7 kat), günlük 4 görev (160/120/158 kancaları; 164 ödeme kancasız), `tick` günlük reset/bekleyen görev push/arşiv/yeni çevrim, `620289`/`620295` use_item guard 52, `experts._grant_pairs` ledger (`duck_market_reward`/`duck_market_cost_award`/`duck_market_quest_award`), audit; `test_natural_duck_market.py` 111 (bölüm 48). Sınır: 28 günlük çizelge + gün 9-14 penceresi ve board yeniden üretimi estimated; `sp_protect` yıldız hedefi yorumu, `second_protect_num` kullanılmadı; görev 158 asker-sayısı geleneği estimated; 164 ödeme; hediye paketleri gerçek para; 2702009 mağaza ve recycle_mail 10359 dönüşümü bu modül dışı |
| Hunt Treasure / Icebound Amazing — Frosty Fortune (activity 2415001, tip 2415) | ✅/🟡 | `icebound_amazing.py` + `icebound_amazing_config.json` + `gen_icebound_amazing_config.py`: 9 sandıklı tahta (60 Gems of Enigma `620115`/sandık; günde 3 ücretsiz yenileme sonrası 90; boş tahta yenilemesi ücretsiz; Regular/Exquisite/Splendid %67.5/24/8.5); 20 warzone_day config satırı (1..1541), 57 lottery satırı = 19 grup × 3 (satır indeksi = `ice_chest.id`; gün 145+ drop 800804/800805/800806), 20 reward grubu × 10 eşik (5..500; gün 50 501005, gün 1541 501045), 6 drop tablosu (her biri toplam 10000; 800806 100081×100 w50), 7 gerçek para paketi 3000701..3000707, system mail 10118 / brocast 100 / record 10-50, 5 hata (10651..10655); 4 gerçek handler (`open_chest`, `refresh`, `progress_reward`, `winners_watch` + `winners_watch_rsp` boş ack) + 2 notify; atomik açma (60×adet, `experts._grant_pairs` ledger `icebound_amazing_chest`), günlük hak/90 ücretli yenileme, kilometre taşı ödülleri (`icebound_amazing_progress`), special_reward çifti → gerçek winner feed (sahte oyuncu yok), `tick` online başlangıç/gün reset/arşiv (`icebound_amazing_expire`)/yeni çevrim, read-only init (taze 56 korunur), `req_use_item` 620115/620116 → 52 guard zinciri, audit; `test_natural_icebound_amazing.py` 133 (bölüm 49). Sınır: 7 gün/28 gün döngü/gün 16..22/Fırın eşiği (resmi Lv.6+, komünite Lv.10+) ve warzone_day=server günü estimated; 620115 kaynağı Treasure Hunt Drill / Frozen Soil pass ve gerçek para paketleri kapsam dışı; 620116 mağazası 2702003/2702009 ve dönüşüm kapsam dışı; winner feed tek hesap gerçek kayıtları |
| Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, tip 2416) | ✅/🟡 | `frozen_soil.py` + `frozen_soil_config.json` + `gen_frozen_soil_config.py`: 7 günlük pass (prefab `duration [604800,0]`); 20 aşama 200..4000 ücretsiz/ücretli track (BuildMeta default 620115×60 / 500220×2+620115×60; aşama 1 ücretli 101×50+620115×120; aşama 20 ücretsiz 500220×1); 21. özel tekrarlı ödül her 500 puanda (4500'den itibaren) 101×100+200103×1; 6 görev (106 hero recruit ×1, 133 hızlandırma dk ×1000, 139 canavar ×10, 118 hero recruit ×2, 134 intel ×5, 158 birlik gücü ×30000; `reward_multiple=2`); 36 hızlandırma + 36 troop_power tablosu; 4 gerçek handler (`bp_reward`, `all_reward`, `extra_reward`, `task_reward`) + 5 notify; görev ödülleri 714 puan (resource+ledger) ve 620115 (Gems of Enigma) / 620116 (Thorns of Enigma) verir; hook'lar: `daily.add_progress` recruit_hero/intel_mission, `game_state.add_item` hızlandırma dakikaları, `features_live` canavar öldürme + birlik eğitimi (troop power); `tick` online başlangıç/günlük görev reset (`notify_frozen_soil_task_info`)/expiry (`frozen_soil_expire` + 714 sıfırlama)/yeni çevrim; read-only init (taze 56 korunur); audit/ledger; `test_natural_frozen_soil.py` 140 (bölüm 50). Sınır: 28 gün döngü/gün 16..22 penceresi estimated (7 gün prefab kanıtı); ücretli pass `payment_id=190499` ödeme sağlayıcısı yok → `buy` doğal oyunda false, ücretli track/2× claim yalnız `buy=true` ile çalışır; 2702003 mağazası ve 620116 harcama/dönüşümü bölüm 51'de tamamlandı; `notify_frozen_soil_purchase` yok |
| FrozenExchange / Emporium of Enigma (activity 2702003, tip 2702) | ✅/🟡 | `frozen_exchange.py` + `frozen_exchange_config.json` + `gen_frozen_exchange_config.py`: 8 günlük mağaza (prefab `duration [691200,0]`, `ending_reminder_item 620116`, `[43200]`); 21 versiyon/grup 1001..1021 (`good_value_conf.open_time` 1..1541; sunucu gününe göre en büyük eşik), 313 goods satırı (grup 1001 13, diğerleri 15; hepsi table 1 / currency 620116), `limit_type=1` günlük 21 satır + `limit_type=0` etkinlik limiti, `limit_buy` 67 HaveDressUp / 75 HaveItem; `req_value_exchange_exchange` 10801 (fiyat×adet 620116 düşer, `item_id×item_num×adet` `experts._grant_pairs` ledger `frozen_exchange_buy`, limit aşımı 8701, yetersiz 51, bilinmeyen/sahip 3503, audit), `req_value_exchange_free_exchange` 10802 (2702003'te table 2 yok → 3503), `notify_value_exchange_init` 10826 (ve_info map), günlük limit reset, 8 gün pencere gün 16..23, expiry’de kalan 620116 → mail 10116 ile `100092 × kalan` (1:1, `notify_new_mail_syn`, mail `req_mail_receive` ile alınır; state’siz expiry dahil), online başlangıç/yeni çevrim/stale dönüşüm, read-only init (taze 56); `test_natural_frozen_exchange.py` 107 (bölüm 51). Sınır: offset/çizelge estimated (8 gün prefab kanıtı); `item_exchange [100092,1]` 1:1 yorumu + mail 10116 template; 67 HaveDressUp proxy (gerçek dress-up equip sistemi yok); diğer 2702 mağazaları kapsam dışı |
| Curious Shop (Duck Market coin shop, activity 2702009, tip 2702) | ✅/🟡 | `curious_shop.py` + `curious_shop_config.json` + `gen_curious_shop_config.py`: 7 günlük mağaza (prefab default `duration [604800,0]`, `ending_reminder_item 620295`, `[43200]`), 8 versiyon/grup 5001..5008 (`good_value_conf` open/sever → gün 1,50,70,113,155,225,323,449), 127 goods (13/13/14/17/17/17/18/18; hepsi table 1 / currency 620295, `limit_buy` boş), 8 günlük `limit_type 1` + 119 etkinlik `limit_type 0`; 10801 `req_value_exchange_exchange` (fiyat×adet 620295 düşer, `experts._grant_pairs` ledger `curious_shop_buy`, limit aşımı 8701, yetersiz 51, geçersiz 3503, audit), 10802 → 3503 (table 2 yok), 10826 `notify_value_exchange_init` (`exchange_data[{k,v}]`); günlük limit UTC sıfırlama, sürüm geçişi reset + audit; kapanışta kalan 620295 → mail 10376 ile `100001 × kalan` (1:1, 14 gün, `notify_new_mail_syn`, audit convert+expire, state'siz de çalışır); 28 gün döngü gün 9..15 + Fırın≥6/gün≥8 `estimated`; legacy ve 2702003 `frozen_exchange`'e delege; `test_natural_curious_shop.py` 47; canlı PID 18908 |
| Target Integral / Development (activity_type 2400, 2400001..2400018) | ✅/🟡 | `target_integral.py` + `target_integral_config.json` + `gen_target_integral_config.py`: 17 aktivite (2400001..2400016 + 2400018, 2 günlük `duration [172800,0]`), 37 `warzone_day` varyantı (gün 1/50/113/176/225/281/323/701; raw `conf_idx` = `act_conf_id`), 65 görev (task_type 122/125/133/139/150/151/154/158/159/160/271/272/999), 218 `target_integral_reward` satırı (18 grup, `center_lv` Furnace tier, `reward_conf_idx`), 144 rank satırı (18 stage × 8 bant, `req_mail_receive` ile alınan mail 10293 rank ödülü), 10251 claim (8001/8002/8003/8004) + 10252 rank + 10281 info / 10282 prepared / 10283 preview / 10284 change_integral; gerçek hook'lar (GameState.add_item item/speedup, `_pay_cost`/`research._pay` refined FC, `_finish_building_queue` building power, `_finish_due` tech power, `_finish_barrack_training` troop power + train level/terfi farkı, `daily.add_progress` beast/polar, lords_equipment gear/charm score); 2 günlük 17'li rotasyon gün 1'den 34 günlük döngü ve preview 24s `estimated`; type 154 gerçek PvP kaydı olmadığından 0, Mithril tüketen akış yok; doğal `req_building_queue_speed` item/elmas tüketir; `test_natural_target_integral.py` 110 PASS; canlı PID 20292 |
| Thanksgiving Seven Days / CommonSevenDays sign-in (activity_type 2905, 2905001..2905004) | ✅/🟡 | `thanksgiving_sign.py` + `thanksgiving_sign_config.json` + `gen_thanksgiving_sign_config.py`: 4 aktivite (2905001 Harvest Messages, 2905002 Holiday Greetings, 2905003/2905004 Colorful Greetings; prefab `duration [604800,0]` = 7 gün), `thanksgivingday_sign` 7 gün × `server_index` 290500101..290500401 (ücretsiz `reward_1` / ücretli `reward_2` flat item çiftleri; 292400101 GardenSign dışarıda), `thanksgivingday_config` `payment_id 190099`/stamp/item_1/item_2; 15601 `req_thanksgiving_sign_get_reward` (gün için uygun free + has_pay ise paid, `received_mark` tip 1/2, `experts._grant_pairs` ledger `thanksgiving_sign_reward`, audit `thanksgiving_sign_claim`), 15602 `get_all_reward` (1..sign_days agregat, yoksa 11825), 15610 `notify_thanksgiving_sign_info` (read-only init + gün dönümü), 15611 purchase (ödeme yok); hatalar 11821/11822/11823/11824/11825/11826; `sign_days` UTC gün dönümünde 1..7, expiry arşiv; 28 gün döngü gün 2..8 + `cycle_index % 4` varyant sırası `estimated`; paid track gerçek ödeme olmadığından doğal hesapta kilitli (fixture ile test); `test_natural_thanksgiving_sign.py` 50 PASS; canlı PID 11836 |
| Tundra Album / Puzzle (kalıcı koleksiyon) | ✅/🟡 | `puzzle.py` + `puzzle_config.json` + `gen_puzzle_config.py`: 16 tema (adlar/kilitler/rewards_attr/reward_buffs; 7 ücretsiz, 4 GardenGuide, 9 hafta4+F19+bina331, 10 Pet55001, 11 gün70, 12 hafta12, 13..16 BF 225/274/323/365), 144 sahne (16×9), 2211 fragment (kalite 340/466/464/531/410; 1-4 yıldız paylaşılabilir share 2/4/8/10 recycle 1/2/4/5; 5 yıldız share kapalı recycle 10), 68 kutu (17 havuz×4: Q3/Q4/Q5 4/5/6 fragment + tip2 Master Q5×1; `normal_floors` Q5 5:10/4:30/3:30/2:20/1:10, Q4 4:10/3:20/2:40/1:30, Q3 3:10/2:40/1:50), 95 albüm basamağı 25..2211 (15 milestone), 844 görev/16 tema/69 tip (409 canlı state/event, 351 event-ready, 84 unsupported 217/246/257/258), shop 230101 (6270003/60, 6270002/120, 6270001/250 limitsiz, 6270004/2500 aylık 1); 13 gerçek handler + 10 notify (30651..30660/30361..30363); açılış Fırın10+gün10+BF10 (gift_box 6270002×1/6270003×5/6270013×1); kutu açma (kalite ağırlıkları + Master en yüksek eksik, tamamsa 5 yıldız kopya), sahne birleştirme + ödül, albüm/tema ödülleri (çift ödül engelli), recycle (fazla kopya, ≤100 çeşit, 620261), mağaza limitleri (günlük/haftalık/aylık reset), görev ilerleme/claim (pre+task_unlock+çoklu ids), alliance istek/iptal/hediye/teslim/beğeni (günde 3/5, ilk kopya korunur, otomatik iptal+iade, üyeden ayrılınca iade/auto-claim), `init_pushes` 21 read-only + tick + `defer_push` response-sonrası item/process update; `daily.add_progress`/`game_state`/`economy`/`features_live`/`pets`/`mobilization`/`spar_purify`/`homeland`/`alliance_core` hook'ları; audit + SQLite/JSON kalıcılık; `test_natural_puzzle.py` 208 (bölüm 52). Sınır: BF günü=server günü estimated; rewards_attr/buffs yalnız audit; 217/246/257/258 kaynak yok; event-ready 35 tip üretici bekler; tek gerçek hesapta give/receive oluşmaz (ikinci uid fixture); canlı 30101 ve cihaz oturumuna dokunulmadı |
| Doğal Fırın 1 Android E2E düzeltmeleri | ✅ | `guide.py` + `guide_config.json` `dead_target` (Guide_Plot_StoryLine_8 `309;101;66;106` → sid 3): adım 8 ölü survivor kabulü, cutscene takılması giderildi; `store_open_config.json` + `features_live.py` `_shop_info_visible`/`_store_base_locked`: `req_shop_info_array` yalnız `store_base_conf` koşulu açık mağazaları döndürür (F1'de 30→22; 601/801/1101/1501/2001/2401/2601/3401 atlanır, 801 Vendor `_fresgCostCfs` nil exception bitti); gerçek cihazda Fırın 2 + 302/305 inşası, `guide 100101=9`, `dead_done` doğrulandı (PID 15332); test 43 + 15 (bölüm 53). Sınır: 39 Timestamp/49 hafta aralığı `(gün-1)//7+1`, BFD=sunucu günü estimated |
| Fırın 20 başlangıç kaynak paketi | ✅ | `furnace20_pack.json` + `gen_furnace20_pack.py`: `build_levels.json` gerçek maliyetleriyle Fırın 1→20 + ön koşullar (71 yükseltme; 301×19, 302:1, 303:3, 304:5, 305:6, 308:1, 318:1, 321:7, 323:9, 325:19): 102=+87,220,000 / 103=+89,097,090 / 104=+18,029,270 / 105=+4,431,610 init_item üzerine; `new_player_seed` seed + `ensure_start_pack`/`live_state.ensure_seed` mevcut doğal hesap migration (tek sefer, audit `furnace20_start_pack`); 71 adım gerçek `req_upgrade_building` ile Fırın 20 testi; canlı hesaba eklendi (PID 3584); `test_natural_furnace20_pack` 14. Sınır: depo kapasitesi üstü stokta pasif üretim 0 (mevcut kural); elmas 0/Hero EXP 500 kalır |
| Vision of Dawn / Daily Task Activity | ✅/🟡 | `daily_activity.py` + `daily_activity_config.json` + `gen_daily_activity_config.py`: 2 aktivite (2414001 erken / 2414002 Fire Crystal Age, gün≥113 `estimated`), 10 günlük görev (139/160/137/158 veya 118/164) + 5 Hope sandığı (10/30/50/80/110; F2P 34/gün → 102, 110 ücretli 164 ister); Hope=712 (backpack'e yazılmaz), günlük UTC sıfırlama (progress/claim) Hope+sandık kalıcı, üst hedef alt hedefi tamamlar; gerçek hook'lar (`daily.add_progress`: beast/polar/gather/recruit; `_finish_barrack_training`→train_power); 12921/12922 handler + 12931..33 notify + deferred integral_update; `init_pushes` read-only (gün 2-4 → 57 push), tick start/reset/archive audit; 28 gün döngü gün 2..4 `estimated`; 164 ödeme yok → 0; canlı sunucu PID 19464, canlı hesap gün 2'de (UTC midnight) etkinleşir; `test_natural_daily_activity.py` 57 PASS, 46/46 natural test PASS |
| Modül açılış protokolü | ✅ | `unlock_module.py` + `unlock_config.json`: 45 gerçek `unlock_module_config` satırı; Fırın/bina/guide/sunucu günü/**BattleFieldDay (=sunucu açılış günü)** koşulları sunucuda doğrulanır, `unlocked_modules` persist + `module_unlock` audit + `notify_unlock_module_info` init push; test 51 (Expert 43/ExpertTravel 44 gün114+F25, FirecrystalScience 37 F35+gün225, RefineScience 45 F35+gün701 dahil) |
| Alliance Showdown kapısı | ✅/🟡 | `alliance_showdown.py` + `mock_server.py` + `natural_cleanup.py`: client `player_level=10` → Fırın >=10 + gerçek ittifak; öncesi 23 `req_alliance_showdown_*` 3503 + state/audit koruması, init push'ları kapalı (endtime 0/season 0), kilitli tick sessiz; açılınca döngü başına tek aktif duyuru + activity_info; test 16; legacy 67 PASS. Gerçek istemci UI doğrulaması Android engeli nedeniyle bekliyor |
| Arsenal League / War kapısı | ✅/🟡 | `arsenal_league.py` + `arsenal_war.py` + `natural_cleanup.py`: client `player_castlelv=16` + alliance şartı; doğal hesapta Fırın >=16 ve gerçek ittifak öncesi 173 arsenal protokolü 3503 + state/audit koruması, kilitli tick sessiz; F16 + `req_alliance_create` sonrası`allowed_alliance`/`get_history`/`guess_get_rank`/`battlefield_map_info` çalışır; test 17; legacy 163+214 PASS. Gerçek istemci UI doğrulaması Android engeli nedeniyle bekliyor |
| Tundra/Frontier Trek (Travel) | ✅/🟡 | `travel.py` + `natural_cleanup.py`: modül 44 koşulları (gün 114 + Fırın 25) + guide 400039 step 1; öncesi 14 `req_*travel*` ucu 3503 ve state/audit mutasyonu yok; `test_natural_travel_gate` 36; legacy travel testleri 561/40/18/31 PASS. Gerçek istemci UI/etkinlik doğrulaması Android engeli nedeniyle bekliyor |
| Erken Snowstorm rehberi | ✅/🟡 | `snow_guide.py` + `snow_guide_config.json`: iki dalga (Fırın 3 cutscene → 3600s, Fırın 6 → 86400s), gerçek görev/ödül configleri, `notify_snow_guide_info`/`notify_update_snowquest`/`notify_snow_end`, `req_get_snow_guide_reward`, fail/auto-success; test 37. Kaynak görev eşlemesi (wood 10000/coal 200000) `estimated`; gerçek istemci UI doğrulaması Android engeli nedeniyle bekliyor |
| Guide/tutorial | ✅/🟡 | Doğal state `notify_guide_init` boş başlar, `req_guide_set_step` gerçek adım kaydı (137 guide max step, +1, idempotent, audit, restart); `req_guide_come_survivor` (3 seçenek, yatak 308/102 şartı, push) + `req_guide_dead_survivor` (Plot_StoryLine step 8); `test_natural_guide` 42. Legacy fixture eski tamam-işaretli davranışı korur. Gerçek istemcide snow/guide UI doğrulaması Android engeli nedeniyle bekliyor |
| Android istemci doğrulaması | 🟡 | Cihaz (`com.gof.global` 1.35.46) 31.12.2026 02:20–02:50 arası 30101'e bağlanıp oynadı (`__main__`/unlock_module recursion düzeltmesi sonrası, heartbeat + oyun içi istekler kesintisiz, stderr 0); 1 GB resmi CDN ek içerik indirmesi kullanıcı tarafında tamamlanmadı; Showdown `AllianceWarActivityView.UpdateRank` Lua exception'ı içerik tamamlandıktan sonra yeniden test edilecek; doğal Fırın 1 redirect E2E hâlâ cihaz yönlendirmesi bekliyor (aşağıya bakın) |
| GitHub temiz sürüm senkronu | ✅ | `huseyinarslann/WOS-Private-Server`: runtime commitleri `e90ade8` (hero gear), `51228e5` (raporlar + generator taslağı), `58265eb` (iki dilli README); `d0490d1` ile crystal bilimleri gerçek modülü (`refine_science.py` + `refine_science_config.json`, `mock_server.py`/`live_state.py` entegrasyonu) ve `raporlar/` klasörü (`README.md`, `PROJECT_STATUS.md`, `DURUM_RAPORU.md`; eski kök `PROJECT_STATUS.md` ve `docs/DURUM_RAPORU.md` kaldırıldı); `f34cf60` ile crystal kaynakları + T11/T12 kışla kapısı (`spar_purify.py`, `spar_purify_config.json`, `shop_catalog.json`, `features_live.py`, `features_gameplay.py`, `mock_server.py`, `refine_science.py`, `gen_spar_purify_config.py`, `gen_shop_sp_fields.py`) ve güncel raporlar; `4d90eca` ile Spar Laboratory etkinliği (`spar_laboratory.py`, `spar_laboratory_config.json`, `gen_spar_laboratory_config.py`, `features_live.py`/`radar.py`/`mock_server.py` kancaları, test 47) ve güncel raporlar push edildi; `44aaa87` ile FireCrystalLeak modülü (`fire_crystal_leak.py`, `fire_crystal_leak_config.json`, `gen_fire_crystal_leak_config.py`, radar/mock_server kancaları, test 45) push edildi; Firecrystal Science Week modülü (`firecrystal_week.py`, `firecrystal_week_config.json`, `gen_firecrystal_week_config.py`, radar/features_live/mock_server kancaları, War Academy 337 doğal inşası, test 48) `0d730f5` ile push edildi; Polar Expedition / Journey of Light modülü (`polar_expedition.py`, `polar_expedition_config.json`, `gen_polar_expedition_config.py`, `features_gameplay.py` sandık açma kancası, mock_server init/tick, test 70) `245b67c` ile push edildi; Tundra Trade Route / Truck Escort modülü (`truck_escort.py`, `truck_escort_config.json`, `gen_truck_escort_config.py`, `features_live.py` world_march_create type 23 kancası, mock_server init/tick, test 122) push edildi; Fortress / Fort War modülü (`fort_war.py`, `fort_war_config.json`, `gen_fort_war_config.py`, `mock_server.py` import/init/tick kancaları, test 71) push edildi; Triangle War / Strongest Kingdom aktivite katmanı (`triangle_war.py`, `triangle_war_config.json`, `gen_triangle_war_config.py`, `mock_server.py` import/init/tick kancaları, test 62) bu commit ile push edildi (31.12.2026) |

## Android engeli (31.12.2026)
- Cihaz: TECNO KI7, `com.gof.global` 1.35.46 (`versionCode=401`), ADB `1005954355102605`,
  Wi-Fi `192.168.1.142`, PC `192.168.1.107` (ping OK).
- **31.12.2026 gece canlı bağlantı:** Cihaz 01:59–02:25 arasında 30101'e bağlandı (`accepted 192.168.1.142`);
  tüm oyun içi istekler yanıtlandı; `req_unlock_module` recursion düzeltmesinden (02:17, PID 24100)
  sonra 02:20'de bağlanıp kesintisiz oynadı (heartbeat, relic_adventure_draw vb.). Cihazda
  `com.gof.global` 1.35.46 yanında `com.xyz.gofpro` 1.33.1 de kurulu.
- **31.12.2026 akşam tekrar kontrol (ADB bağlı):** `adb devices` cihazı görüyor, cihaz PC'yi
  ping'liyor; ancak `adb root` "adbd cannot run as root in production builds", `su` yok,
  `/data/adb` Permission denied, `/system/etc/hosts` varsayılan (yalnız localhost),
  `http_proxy`/`private_dns_mode` null, `run-as com.gof.global` "package not debuggable",
  VPN/proxy uygulaması yok; `wos_bootstrap` modülü `/data/local/tmp/wos_cleanup.sh` ile
  devre dışı bırakılmış. Oyun süreci (`com.gof.global`, pid 5431) gerçek uzak sunuculara
  TCP 443 bağlantısı kurmuş durumda (`/proc/net/tcp`: `:01BB`); cihazdan yerel sunucuya
  yönlendirme yapılamıyor. Yeniden yönlendirme (root/Magisk veya kullanıcı onayıyla VPN/proxy
  kurulumu) sağlanmadan gerçek istemci E2E mümkün değil.
- Eski yönlendirme (`/data/local/tmp/wos_service.sh`): `wos_bootstrap` Magisk modülü ile
  `/system/etc/hosts` + `iptables -t nat OUTPUT --dport 30101 DNAT 192.168.1.107:30101`.
- Şu an cihazda `su`/Magisk/root yok (`adb root` production build reddi, `/data/adb` erişilemez,
  `iptables` permission denied), modül devre dışı; PC tarafında admin/WlanSvc yok (hotspot/DNS
  yönlendirme kurulamıyor). Bu nedenle doğal Fırın 1 Android E2E oturumu başlatılamadı.
- Gereken: cihazda root/redirect (Magisk modülü veya hosts+DNAT) yeniden etkinleştirilip
  sunucu 30101/30102'de doğal state ile başlatıldığında login + şehir + 302 inşaatı +
  kaynak üretimi + keşif/araştırma/asker/hero akışının logcat ile doğrulanması.
- **Güncelleme (31.12.2026 02:20–02:50):** Cihaz bu gece 30101'e bağlanabildi ve `__main__`
  düzeltmesi sonrası oynadı (conn 5, heartbeat + oyun içi istekler, `req_unlock_module` code 0,
  stderr 0 byte); yani cihaz erişimi o oturumda sağlanmıştı. Kalan engel: oyun içi ~1 GB resmi
  CDN ek içerik indirmesi (Python sunucusu bu paketi sunmaz; yönlendirme tüm trafiği PC'ye
  çekiyorsa indirme sırasında geçici kapatılmalı). Cihazda ayrıca Showdown ekranında
  `AllianceWarActivityView.UpdateRank` Lua exception'ı görüldü; 1 GB içerik tamamlandıktan
  sonra tekrar test edilecek (server payload'ı `grade=0`, `activity`, `group` dönüyor).
  Doğal Fırın 1 (redirect ile 30102) E2E'si henüz yapılmadı.
- **Canlı 30101 restart (01.01.2027 01:25):** Kullanıcı isteğiyle eski PID 16332 durduruldu
  ve sunucu aynı komutla (`python -X utf8 tools\mock_server.py --host 0.0.0.0 --port 30101`,
  çalışma klasörü kök) yeni **PID 5696** olarak başlatıldı. Öncesinde state yedeği
  `backups\20270101_restart_before\` (mock_state.db + mock_state.json) alındı. Yeni süreç
  0.0.0.0:30101 dinliyor, stderr 0 byte, log'da Traceback/Error yok; cihaz (192.168.1.142)
  birkaç saniye içinde otomatik yeniden bağlandı ve istekleri yanıtlanıyor. Bölüm 39–52
  modülleri (Puzzle dahil) artık canlı süreçte yüklü. Log: `backups\20270101_restart_before\server_after.out.log`.
- **ASLAN hesabı silindi / sıfırdan doğal hesap (01.01.2027 01:27):** Kullanıcı isteğiyle
  eski ASLAN hesabı (legacy Fırın 80, uid 0/200217707) arşivlendi ve state dosyaları
  kaldırıldı: `backups\20270101_aslan_account_deleted\` (mock_state.json + mock_state.db,
  yedekte nickname='ASLAN', bina 301 lv80 doğrulandı). Sunucu aynı komutla (doğal mod,
  `--midgame-start` yok) yeni **PID 6000** ile başlatıldı; state yokken `new_player_seed`
  taze doğal Fırın 1 hesabı oluşturdu: binalar yalnız 301/308/309/332 lv1, kaynaklar
  102=3000 / 103=1000 / 107=500 (diğer 0), 1 kahraman (50006), 4 survivor, ittifak yok,
  VIP 0, `natural_start=true`, `new_player_seed_version=1`. 0.0.0.0:30101 dinleniyor,
  stderr 0 byte. Log: `backups\20270101_aslan_account_deleted\server_after.out.log`.
  Not: yeni hesap için istemci tarafında isim oluşturma ekranı gerekebilir (varsayılan
  nickname "Dave"); cihaz yeniden bağlandığında doğal Fırın 1 init push'ları gönderilir.
- **Doğal Fırın 1 Android E2E — ilk canlı oturum (01.01.2027 01:29–01:31, devam ediyor):**
  Cihaz (`192.168.1.142`) yeni sunucuya (PID 6000) otomatik bağlandı: `conn 1` 01:29:09
  loginauth account=1446103123 → uid 200217707, 56 doğal init push, 01:31:04 kapandı;
  `conn 2` 01:31:14 tekrar login + loaddata, istekler sürüyor (`req_shop_info_array`,
  `req_mail_type_info`, `req_rank_info`, `req_save_client_data` vb.). State ilerledi:
  bina `306` lv1 eklendi, kaynaklar 102=3000/103=957, çanta `620188×3`, guide adımı
  `100101=7`, `new_player_seed_version=1`. **Açık istemci hatası:** logcat'te
  `LuaException: game/helper/StoreHelper:0: attempt to get length of field
  '_fresgCostCfs' (a nil value)` (01:31:14 ve 01:31:16, `req_shop_info_array`
  yanıtından hemen sonra). `StoreInfo.Init` (lua_tmp) yalnız
  `GRead.StoreRead:GetStoreConf(storeId)` truthy ise `_fresgCostCfs = reset_cost`
  atıyor; 30 mağaza id'sinin (`store_conf` 31 id) hangisinde `GetStoreConf`'in nil
  döndüğü araştırılacak. `GetStoreConf`/`StoreHelper` henüz decompile edilmedi;
  chunk'lar `research/luachunks/game_read_StoreRead.ljbc` ve
  `game_helper_StoreHelper.ljbc` olarak mevcut. Kullanıcı isteğiyle çalışma burada
  duraklatıldı; sunucu PID 6000 açık, state'e dokunulmadı.

## Sonraki öncelikler (sırayla)
0. **Crystal devamı**: FireCrystalLeak (bölüm 26) ve Firecrystal Science Week (bölüm 27)
   tamamlandı; 100083 kaynakları (Spar Purify 100081, mağaza 1101, Spar Laboratory,
   Flame and Fangs mağazası 610601, Firecrystal Week görev/sandıkları) gerçek config ile
   bağlı. Kalanlar: (a) `refine_technology_tree` / `firecrystal_technology_tree` UI
   sıralaması testi, `notify_..._research_update` (alliance help) ve
   `notify_spar_laboratory_preview` akışı ileride doğrulanmalı; (b) Spar Laboratory görev
   tetikleyicileri (137/122), faz çizelgesi, FireCrystalLeak çizelgesi ve Firecrystal Week
   giriş günü kuralı `estimated` — gerçek sunucu davranışı doğrulandıkça güncellenebilir;
   (c) Firecrystal Week haftalık ücretli hediyesi gerçek para (PayCtrl/GiftCtrl) olduğundan
   `is_pay` doğal akışta false; ödeme sağlayıcı entegrasyonu yok; (d) diğer mağazaların
   ürün `refresh_condition` koşulları (stove günü, timestamp vb.) istenirse 1101 modeliyle
   genişletilebilir. Not: `firecrystal_points_config` Alliance Mobilization "Fire Crystal
   Points" puanlarıdır (100081=10, 100082=150, 100083=5), ayrı bir 100083 kaynağı değildir.
1. **Android E2E**: 1 GB resmi CDN ek içerik indirmesi kullanıcı tarafından tamamlanınca
   Showdown `AllianceWarActivityView.UpdateRank` Lua exception'ını logcat + payload ile yeniden
   test et; cihaz yönlendirmesi/root erişimi sağlandığında 30102'de izole doğal state
   ile gerçek istemci testi; 56 init push (boş `notify_guide_init` dahil) ve doğal tutorial /
   snow cutscene adımlarının UI'da hatasız ilerlemesi.
2. **Kalan etkinlik kilitleri / takvimleri**: Arena (bina 326), Arena SLG (sunucu günü 64),
   Capital War (gün 53 + haftalık Cumartesi savaşı), Alliance Duel (Fırın 6 + ittifak),
   Alliance Showdown (Fırın 10 + ittifak), Travel (gün 114 + F25 + guide 400039) ve
   Arsenal League/War (Fırın 16 + ittifak) tamam; BattleFieldDay=server günü düzeltildi.
   Sırada Labyrinth/Relic Adventure (config gün 0'dan başlıyor; gerçek açılış kaynağı
   doğrulanmalı), diğer `activity_prefab.open_condiftion` / `function_open_conditon`
   koşulları; generic `features_more` ailelerinin (kalan etkinlik/uçlar) gerçek modülleri;
   doğal orta oyun (hospital/gear/pet/ileri savaş) ve gerçek istemci E2E.
   Polar Expedition / Journey of Light (bölüm 28), Tundra Trade Route / Truck
   Escort (bölüm 29), Alliance Mobilization (bölüm 30), Brawl War / Wild
   Brawl (bölüm 31), Mia's Fortune / Divination Room (bölüm 32), Chief Gear &
   Chief Charm (bölüm 33), Arena SLG haftalık sezon settlement (bölüm 34),
   Fortress / Fort War (bölüm 35), Triangle War / Strongest Kingdom
   aktivite katmanı (bölüm 36), solo warzone harita katmanı (bölüm 37),
   Frostfire Mine / Frostfire War (bölüm 38), SLG 3 League / 3-Team
   Champion (bölüm 39) ve Arena SLG cross-server (`arena_type=4`,
   bölüm 40), regular explore Arena cross-server (`arena_type=2`, bölüm 41),
   Infinite Box (2510001, bölüm 42), Red Packet / Lucky Pouch (bölüm 43),
   Lost Treasurebox / FiveDaysRecharge (bölüm 44), Balloon / Dead Shot
   (2965001, bölüm 45), Souvenir / Birthday Card (bölüm 46), araştırma
   tabanlı troop_limit (bölüm 47), Duck Market / Wander Theater (bölüm 48)
   ve Hunt Treasure / Icebound Amazing — Frosty Fortune (2415001, bölüm 49)
   ile 620115 kaynağı Frozen Soil Pass / Treasure Hunt Drill (2416001,
   bölüm 50) ve 620116 harcama/dönüşümü FrozenExchange / Emporium of Enigma
   (2702003, bölüm 51) ve Tundra Album / Puzzle (bölüm 52) tamamlandı;
   Target Integral / Development (bölüm 58) ve Thanksgiving Seven Days sign-in (bölüm 59, 2905001..2905004) tamamlandı; sıradaki işler: kalan küçük etkinlik aileleri (Thanksgiving Feast/Cooking, Find Goods vb.),
   Puzzle'ın event-ready 35 görev tipi için eksik üreticiler (Frostfire Orichalcum,
   Alliance Chest, Bear Hunt, Frostdragon vb.) ve 217/246/257/258 için gerçek state
   kaynakları, tam `battle_report` ve doğal E2E. (Truck Escort
   limitleri: çizelge/NPC/helper/predator/random slot dağılımı estimated;
   expert 40/41/42/44 ve 2426002 çok sunuculu zamanlama bağlı değil.
   Mobilization: haftalık estimated çizelge, tek oyunculu ittifak/NPC lig
   fıravunu estimated, 135/157 nakit görevleri ilerlemez, nakit hediye
   paketleri satın alınamaz. Brawl War: haftalık estimated çizelge, 9 NPC'li
   oda + NPC savaş simülasyonu estimated, `[253,1]/[253,3]/242` istatistik
   eşlemesi ve eşya etkileri sunucu yorumu; ayrıntılar bölüm 31'dedir.
   Mia's Fortune: haftalık Cumartesi-Pazartesi estimated çizelge, sürüm
   grupları/`first_grand_prize_probability` kullanımı ve 7. sandık eşiği
   (325) estimated/bağlı değil; ayrıntılar bölüm 32'dedir. Chief Gear & Chief
   Charm (bölüm 33): 906 ekipman + 228 gem, Fırın 20/22/25, gün 176/365/281/533
   ve tüm zincir tam; 600021..600026/600051 kaynakları mevcut modül ödüllerinden
   gelir, ayrı kaynak akışı ileride genişletilebilir. Fort War (bölüm 35):
   haftalık çizelge sınırları (Pzt önizleme, Sal-Cum başvuru, Cum savaş, Cmt-Pzt
   koruma), tek oyunculu NPC %15 güç ölçeği, otomatik savunma, ganimetin yalnız
   kendi hesabına dağıtımı ve grup 1 kullanımı estimated; ayrıntılar bölüm
   35'tedir. Triangle War (bölüm 36): haftalık Pzt çapası + Pazar boşluğu
   estimated; tek gerçek ittifak için `matching_need_number=15` gevşetilip
   imzalı legion config bye kabul edilir (rakip uydurulmaz), bu yüzden rank/
   exploit/personal savaş ödülleri ve MVP doğal akışta oluşmaz; legion2 40
   haftalık üye girişi ister ve tek üyeli ittifakta kilitlidir. Solo
   warzone harita katmanı (bölüm 37) tamamlandı: savaşçı/yedek hesap NPC
   %15 ölçekli gerçek 94 bina/126 kenar haritasında savaşır, rank1/exploit
   ödülleri ve MVP gerçek skorla oluşur; kayıp oranları (%10/%60), NPC eşleme
   ve elmas hızlandırma estimated; rakip ittifak yoktur.)
3. **Doğal orta oyun**: hospital/ileri cure, arena doğal fight, world map savaş formülleri,
   ekipman üretimi (hero gear / chief gear kaynak ve ileri seviye akışları), pet unlock
   akışı, kalan Fırın seviyeleri ve bina ön koşul zinciri.
4. **Kalan `features_more` aileleri**: doğal modda 3503 kalan generic mock uçlarının (etkinlik
   market/çekiliş/görev aileleri) gerçek client config + state + audit ile modül modül yazılması.
5. **GitHub senkronu**: yeni garden/guide/snow-guide dosyaları ve testler `WOS-Private-Server`
   temiz yapısına eklenip test + commit + push (her tur sonunda).

## Riskler / notlar
- İnşaat/araştırma/eğitim süreleri `WOS_BUILD_TIME_SCALE=0.01` (100× hızlı, max 300s) ile
  ölçekleniyor; gerçek zamanlı timer mekanizması çalışır ama süreler tek oyunculu test içindir.
- `economy_config.json` üretim katsayıları `estimated` (client config'te yok).
- Online ödül zamanlaması `online_reward_config.json` meta.estimated (claim n → rewards[n],
  cooldown durations[n+1]); drop ödülleri config'ten birebir.
- Doğal hesapta `features_more` generic aileleri 3503; bu ailelerin gerçek karşılıkları ileride
  ayrı modüllerle yazılmalı.
- Canlı 30101 state (`tools/mock_state.*`, uid 200217707, legacy Fırın 80 fixture) ve
  `--midgame-start` legacy fixture korunuyor; testler ayrı state/port kullanır. **30101
  sunucusu 31.12.2026 14:01'de yeniden açıldı** (PID 16332, `listening on 0.0.0.0:30101`,
  log `%TEMP%\opencode\wos_30101_run3.log`, err 0 byte; cihaz bağlı ve heartbeat akıyor).
  Bu süreç 14:01'deki kodla çalışıyor; bu turdaki spar_laboratory, FireCrystalLeak,
  Firecrystal Science Week, Polar Expedition, Truck Escort, Alliance Mobilization,
  Brawl War, Mia's Fortune / Divination Room, Chief Gear & Chief Charm
  (lords_equipment), Arena SLG haftalık sezon settlement + doğal mail
  kaynak yönlendirmesi, Fortress / Fort War (PivotFight), Triangle War /
  Strongest Kingdom aktivite katmanı, solo warzone harita katmanı, Frostfire
  Mine / Frostfire War (MineWar), SLG 3 League (bölüm 39), Arena SLG
  cross-server `arena_type=4` (bölüm 40), regular explore Arena cross-server
  `arena_type=2` + günlük/haftalık rank postaları (bölüm 41), Infinite Box
  (2510001, bölüm 42), Red Packet / Lucky Pouch (bölüm 43), Lost Treasurebox
  / FiveDaysRecharge (bölüm 44), Balloon / Dead Shot (bölüm 45), Souvenir /
  Birthday Card (bölüm 46), araştırma tabanlı troop_limit (bölüm 47),
  Duck Market / Wander Theater (bölüm 48), Hunt Treasure / Icebound
  Amazing — Frosty Fortune (bölüm 49), Frozen Soil Pass / Treasure Hunt
  Drill (bölüm 50), FrozenExchange / Emporium of Enigma (bölüm 51) ve
  Tundra Album / Puzzle (bölüm 52)
  diskte ve repoda olup bir sonraki yeniden başlatmada yüklenir (cihaz oturumu kesilmedi). Mobilization haftalık estimated çizelge, tek oyunculu
  ittifak (15 üye yerine gerçek aid) ve 19 NPC lig fıravunu kullanır; 135/157 nakit
  görevleri ile gerçek para hediye paketleri (payment_id 100199) ödeme entegrasyonu
  olmadığından ilerlemez/satın alınamaz.
  Brawl War (bölüm 31) haftalık estimated çizelge (Pzt 00:00 UTC Fight 48s + Show 24s,
  4×2 saatlik pencere), 10 kişilik oda (oyuncu + 9 deterministik NPC), NPC bina/kasa/
  airdrop/şehir baskını simülasyonu, duvar yanma/outfire/fix, brawl hastanesi, 4 airdrop
  eşyası, 10 görünür görev + 3 başarım zinciri ve mağaza 2401 (doğalda yalnız Fight/Show
  açık); ayrıntılı estimated varsayımlar bölüm 31 "Limitler" maddesinde.
  Truck Escort çizelgesi `estimated` (haftalık 7 gün, sunucu günü 3 çapası, 4 aktif
  gün); NPC yağma havuzu/helper birimleri/predator/güç formülü ve random ödül slot
  dağılımı `estimated` simülasyon; 2426002 çok sunuculu varyant zamanlanmaz;
  expert 7008'in 38/39/43 etkileri bağlı, 40/41/42/44 ve UR zorlama bağlı değil.
  Polar Expedition
  çizelgesi `estimated` (60 günlük döngü, gün 7 çapası; client config'te takvim yok);
  ekip 4 nakit paket → 3503; otomatik sandık açma ödülleri posta yerine doğrudan
  backpack'e verilir. FireCrystalLeak çizelgesi `estimated`
  (gün 155 çapası, haftalık 12h/48h/24h + 84h boşluk); `event_expired_item_exchange`
  dönüşüm oranı alan adı/systemconfig deseninden yorumlandı (kalan 610601 x1 →
  100113/100013 x1); radar tip-11 havuzu `intel_config.power_level` sınırına tabidir
  (düşük güçte 2 yerine 1 olay olabilir). Firecrystal Week giriş günü kuralı
  `estimated` (UTC gününün ilk aktif isteği); haftalık ücretli hediye gerçek para
  satın alımıdır, oyun protokolü yoktur (`is_pay` doğal akışta false).
  Fort War (bölüm 35): haftalık çizelge (Pzt önizleme, Sal-Cum başvuru, Cum 5
  slot 2 saatlik savaş, Cmt-Pzt koruma), sezon≥2 `index=max(4,phase)`, NPC
  Phaethon gücü %15 solo ölçeği (`SOLO_NPC_SCALE`), sahip kalelerin otomatik
  savunması ve güç karşılaştırmalı deterministik savaş `estimated`; tek
  oyunculu state'te rakip ittifak/NPC üye envanteri yoktur, bu yüzden ganimet
  dağıtımı yalnız kendi uid'sine yapılabilir (diğer uid 8315) ve sıralama
  yalnız kendi ittifakını listeler. `group_id=1` kullanılır; 19 grubun config'i
  JSON'da mevcuttur. Dağıtılmayan havuzlar faz sonunda dolar; offline catch-up
  kaçırılan savaşları giriş gücüyle çözer ve 600 haftada sınırlıdır.
  Triangle War (bölüm 36-37): haftalık Pzt 00 UTC çizelgesi (Vote 2g, SignUp
  2g, Matching 1g, Fighting 1g, Pazar kapalı) ve `match_time_stage` ofsetleri
  estimated; yerel hesap savaşçı/yedek atanmışsa solo savaş alanı açılır
  (NPC gücü %15 ölçek, `match_count=max(gerçek,15)` giriş gevşetmesi, kazanma
  kaybı %10 / yenilgi kaybı %60, NPC eşleme `bid % len(rows)`, elmas
  hızlandırma başlayan dakika başına 5 — hepsi estimated); savaşçı yoksa
  config bye sonucu + yalnız ittifak bye postası üretilir. Solo harita
  gerçek 94 bina/126 kenar/28 NPC satırı ve 30 speedup item'ı kullanır;
  rakip ittifak/oyuncu yoktur, ödüller yalnız rank1 + group1/corps_rank1
  satırlarından seçilir. Nitelikli ittifakta login push'una
  `notify_alliance_triangle_war_info` eklenir (taze 56 korunur; truck escort
  testi 57→58 güncellendi). Canlı 30101 (PID 16332) 14:01 koduyla çalışıyor;
  solo savaş alanı modülü diskte/repoda olup bir sonraki restart'ta yüklenir.
   Frostfire Mine / Frostfire War (bölüm 38): etkinlik günü 7 günlük çapa
   (`activity_interval_time=7`), harita yerleşimi, taban march hızı 4.0,
   deterministik NPC güç savaşı, skill 5/6 tetikleyicileri ve Kathy yüzdeleri
   estimated; tek oyunculu state'te rakip Chief yoktur, sıralamalar yalnız
   gerçek yerel hesabı listeler. Garden testi Fırın 19'da Frostfire push'u
   için 58→59 güncellendi. Canlı 30101 (PID 16332) 14:01 koduyla çalışıyor;
   Frostfire modülü diskte/repoda, bir sonraki restart'ta yüklenir.
- Crystal bilimleri (bölüm 23-24): `gen_refine_science_config.py`, `gen_spar_purify_config.py`,
  `gen_shop_sp_fields.py` çalıştırıldı; `refine_science_config.json`, `spar_purify_config.json`
  üretildi, `shop_catalog.json` güncellendi. Doğal hesapta 100082 (super purify) ve 100083
  (mağaza 1101) artık gerçek config ile kazanılıyor; 100081 normal purify'dan gelir.
  Instant-buy süre elması ölçekli süre üzerinden hesaplanır (client diyaloğu ham config
  süresinden fazla gösterebilir).

## Çalıştırma
```powershell
# Doğal yeni oyuncu (Fırın 1) — yeni/boş state
python tools\mock_server.py --host 0.0.0.0 --port 30101 --state C:\yol\yeni_state.json

# Eski Fırın-22 fixture (testler / uyumluluk)
python tools\mock_server.py --host 0.0.0.0 --port 30101 --midgame-start

# Testler
python -X utf8 tools\test_new_player_start.py
python -X utf8 tools\test_furniture.py
python -X utf8 tools\test_alliance_core.py
python -X utf8 tools\test_natural_early_game.py
python -X utf8 tools\test_natural_guards.py
python -X utf8 tools\test_garden_activity.py
python -X utf8 tools\test_event_calendar.py
python -X utf8 tools\test_natural_guide.py
python -X utf8 tools\test_natural_snow_guide.py
python -X utf8 tools\test_natural_unlock_module.py
python -X utf8 tools\test_natural_arena_unlock.py
python -X utf8 tools\test_natural_capital_war_gate.py
python -X utf8 tools\test_natural_alliance_duel_gate.py
python -X utf8 tools\test_natural_travel_gate.py
python -X utf8 tools\test_natural_arsenal_gate.py
python -X utf8 tools\test_natural_alliance_showdown_gate.py
python -X utf8 tools\test_natural_arena_slg.py
python -X utf8 tools\test_main_module_import.py
python -X utf8 tools\test_natural_midgame.py
python -X utf8 tools\test_natural_gear_source.py
python -X utf8 tools\test_natural_refine_science.py
python -X utf8 tools\test_natural_spar_purify.py
python -X utf8 tools\test_natural_spar_laboratory.py
python -X utf8 tools\test_natural_firecrystal_leak.py
python -X utf8 tools\test_natural_firecrystal_week.py
python -X utf8 tools\test_natural_polar_expedition.py
python -X utf8 tools\test_natural_truck_escort.py
python -X utf8 tools\test_natural_mobilization.py
python -X utf8 tools\test_natural_brawl_war.py
python -X utf8 tools\test_natural_fortune_card.py
python -X utf8 tools\test_natural_lords_equipment.py
python -X utf8 tools\test_natural_fort_war.py
python -X utf8 tools\test_natural_triangle_war.py
python -X utf8 tools\test_natural_frostfire_war.py
python -X utf8 tools\test_natural_arena_slg.py
python -X utf8 tools\test_natural_arena_slg_season.py
# crystal bilimleri + polar + truck escort + mobilization + brawl war + fortune card + chief gear + arena slg config üreticileri (client chunk decompile önbelleği gerekir)
python -X utf8 tools\gen_refine_science_config.py
python -X utf8 tools\gen_spar_purify_config.py
python -X utf8 tools\gen_spar_laboratory_config.py
python -X utf8 tools\gen_fire_crystal_leak_config.py
python -X utf8 tools\gen_firecrystal_week_config.py
python -X utf8 tools\gen_polar_expedition_config.py
python -X utf8 tools\gen_truck_escort_config.py
python -X utf8 tools\gen_mobilization_config.py
python -X utf8 tools\gen_brawl_war_config.py
python -X utf8 tools\gen_fortune_card_config.py
python -X utf8 tools\gen_lords_equipment_config.py
python -X utf8 tools\gen_arena_slg_config.py
python -X utf8 tools\gen_fort_war_config.py
python -X utf8 tools\gen_triangle_war_config.py
python -X utf8 tools\gen_frostfire_war_config.py
python -X utf8 tools\gen_shop_sp_fields.py
```
