# Raporlar (Türkçe)

Bu klasör Whiteout Survival özel sunucu projesinin Türkçe raporlarını içerir.
Tüm raporlar Türkçe yazılır; İngilizce özet için depo kökündeki `README.md`
dosyasının ilk bölümüne bakın.

| Dosya | İçerik |
|---|---|
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Canlı durum takibi: tamamlanan ve kalan işler, sistem matrisi, test sonuçları, riskler, sonraki öncelikler ve çalıştırma komutları. |
| [DURUM_RAPORU.md](DURUM_RAPORU.md) | Ayrıntılı analiz ve durum raporu: istemci config/Lua kanıtları, modül modül mekanikler, test kapsamı, bilinen limitler ve dürüst notlar. |

## Kısa durum (31.12.2026)

- Sunucu: doğal Fırın 1 başlangıcı + erken/orta oyun döngüsü, etkinlik sezonları ve
  doğal kapılar; Android `__main__` çift import / `unlock_module` recursion düzeltmesi.
  Canlı 30101 sunucusu 31.12.2026 14:01'de açıldı (PID 16332, `0.0.0.0:30101`); cihaz
  bağlı ve heartbeat akıyor.
- Son eklenen gerçek modüller:
  - Hastane 331 + savaş yaralanması, Hero Training Camp F13, Pet F18+gün 25,
    Hero gear doğal kaynağı (`arena_explore_award 800038` → `equipment.common_gear`).
  - Crystal bilimleri (`refine_science.py`: Firecrystal/Spar 37 + Refine Science 45,
    30+69 teknoloji, 264+1662 seviye, ortak tek kuyruk, 8 uç; test 51).
  - Crystal kaynakları + T11/T12 kışla kapısı (`spar_purify.py`: Crystal Refining Lab
    336, günlük 9 kademe → 100081, haftalık 100082; mağaza 1101: 106/100081 → 100083,
    `count` ve gün koşulları; bina 336 gün 155 kapısı; T11 7007/8007/9007 ve
    T12 10006/11006/12006 araştırma kapısı; test 60).
  - Spar Laboratory etkinliği (`spar_laboratory.py`: activity 2602001-2602004, gün 155
    çapalı 4 faz × 48 saat (estimated), 2 görev (137 toplama / 122 radar; estimated),
    5 hediye (500 elmas → 720001), 5-6-6-6 takas (jeton → 100081 ve kaynaklar),
    `notify_spar_laboratory_*`, 9951-9956 kodları, audit/ledger; test 47).
  - FireCrystalLeak / Flame and Fangs (`fire_crystal_leak.py`: activity 2705001 tip 2705,
    gün 155 çapalı haftalık çizelge (estimated: 12s önizleme / 48s aktif / 24s redeem /
    84s boşluk), 8 mağaza tablosu + 76 satır, 610601 para birimi, 10 tip-11 intel olayı,
    radar ACTIVE havuzu, ek 610601 ödülü, döngü sonu dönüşümü, 10201/10202/51/3503,
    audit/ledger, legacy delegasyon; test 45).
  - Firecrystal Science Week (`firecrystal_week.py`: 9 haftalık görev — 105 giriş 1/3/5,
    134 intel 10/20/40, 160 Polar Terror 5/15/30; 4 grup × 36 ödül (ücretsiz 277+100083,
    ücretli ekstra 100083+steel), 4 integral sandığı 2/4/6/8, Pazartesi UTC reset,
    `req_get_firecrystal_quest_award` / `req_get_firecrystal_chest_award`, 40172/40173/901/
    3503, radar + Polar Terror + tick kancaları; War Academy 337 doğal ilk inşa lv35 +
    modül 37/33/34 kapıları; test 48). `firecrystal_points_config` Alliance Mobilization
    puan tablosudur, kristal kaynağı değildir.
  - Polar Expedition / Journey of Light (`polar_expedition.py`: activity 2937001, 4 ekip
    (1 ücretsiz, 2=2000, 3=10000 elmas, 4 nakit paket), 8 saatlik uçuşlar, gün 7 çapalı
    60 günlük estimated çizelge (5 gün keşif + 1 gün toplama), 6 ödül/5 hediye grubu,
    700016..700019 sandıkları, %90/10 uçuş + 3→1 merge, 14 sefer ödülü, günlük 700020,
    `req_use_item` sandık açma, settlement otomatik açma, 10 req + 2 notify, 16651..16663,
    legacy delegasyon; test 70).
  - Tundra Trade Route / Truck Escort (`truck_escort.py`: activity 2426001 tip 2426,
    4 aşamalı (önizleme 24s / ticaret 24s / ticaret 28s / bitiş 20s), Fırın 6 açılış +
    Fırın 12 eylem kapısı, 7 günlük estimated haftalık çizelge (gün 3 çapası, 4 aktif
    gün); 2426002 çok sunuculu varyant config tabloları; 4 sefer + 2 sürücü slot,
    gerçek `req_world_march` type 23 + `truck_escort` alt yapısı, kalite yenileme
    (ücretsiz → 600061 → 100..500 elmas, 6. satır SSR garanti), 820 rota, 26 drop
    tablosu, 8'li NPC yağma listesi + dünya march'ı, 4 yağma / 50% tavan pay / 600s
    cooldown / 2 soyulma (UR 1), destek birimi/helper + NPC işe alımı, predator tick,
    22 uç + 6 notify, gerçek `battle_report` binary, end-stage/cycle oto-claim,
    `req_world_march_detail`, audit/ledger, legacy delegasyon; test 122).
  - Alliance Mobilization (`mobilization.py`: activity 2300001 tip 2300, 16 req + 4 cheat
    ucu, 9 notify; 2310 görev, 456 milestone (4 grup × 5 lig), 5 lig, 27 skor seviyesi,
    30/28 rank satırı, 18 hediye, mağaza 3401 (630300 coin), expert 7006/70061 üç skor
    sandığı 1500/3000/5000, drop 801211; haftalık estimated çizelge (Pzt-Cmt aktif + Pazar
    settlement), 2 kişisel slot (200%/120%, 510028 seçimi, 120/300s bekleme, 500 elmas
    anında), 9+10 kabul hakkı (0/50/50/50/200/200/200/1000/1000/1000 elmas), açık pano
    (14/17/20, 1800s), milestone tekli/toplu + sınırsız sandık, Pazar settlement
    promotion/demotion + rank ödülleri, 122/133/135/139/150/151/156/157/158/166/167/275/282
    görev kancaları, `GameState.add_item`/`spend` + features_live + pets + features_gameplay
    entegrasyonu, legacy delegasyon; test 102).
  - Brawl War / Wild Brawl (`brawl_war.py`: activity 2438001 tip 2438, 28 req + 10 cheat
    ucu, 10 notify; 20.1 KB client config: 4 puan binası 7000/35 ve 2000/10, 3 kasa bölgesi
    150 birim/speed 5, 4 airdrop eşyası, 1800s/533 yanma, outfire 100 elmas, fix 240/600s,
    hospital 10000, 10 görünür görev + 3 başarım zinciri (28 satır), mağaza 2401 (620288
    Brawl Coin), 72 hata adı; haftalık estimated çizelge: Pzt 00:00 UTC Fight 48s + Show 24s,
    4×2 saatlik pencere; 10 kişilik oda = oyuncu + 9 deterministik NPC, 600s savaş
    (30s hazırlık), 80×80 harita, bina işgali/ilk bonus/saniye puanı, kasa toplama + kısmi
    recall, airdrop march (tek aktif), NPC bina/kasa/airdrop/şehir baskını simülasyonu,
    Firework/Frozen/FirstAidKit/SmokeBomb + soğuma + ücretsiz dolum, duvar yanma/outfire/fix,
    brawl hastanesi (normal/hızlandırma/iptal/anında), `mvp_like`, 50 kayıt + sayfalama,
    görev/başarım ödülleri `experts._grant_pairs` + audit, `player_init/battlefield_result`,
    mağaza 2401 doğal kilidi, haftalık rollover (kariyer/başarımlar korunur), legacy
    delegasyon; `test_natural_brawl_war.py` 145 check; smoke 2086/2086).
  - Mia's Fortune / Divination Room (`fortune_card.py`: activity 2703001 tip 2703,
    7 uç + 3 notify; 600029 Fortune Token; 28 dilek ödülü, 190 satırlık aşama havuzu
    (182 eşya + 8 çarpan x2/x3/x4/x5), 70 satırlık 10 kart konumu (3/2/1/1/1/1 +
    dilek), çekiliş 1/2/3/4/6/8/12/15/20/25 + sıfırlama 15/14/13/10/6/5/4/3/2/1;
    çarpanlar toplanır ve sonraki ödüle uygulanır; 20/100/250/750 harcama kutuları;
    UTC günü başına ücretsiz hediye; kazanma kaydı + watch/tick NPC akışı; günlük
    integral sandıkları `daily.grant_boxes` → 600029 (40→1 … 270→5); haftalık
    Cumartesi-Pazartesi estimated pencere; sürüm grupları 1 / 101..106; Fırın ≥ 6
    doğal kapı; legacy delegasyon; `test_natural_fortune_card.py` 60 check).
  - Başkomutan Ekipmanı / Tılsımı (`lords_equipment.py`: 906 ekipman + 228 gem satırı;
    6 parça × 151 (güç 0..54, stage'ler), 3 gem tipi × 76 (güç 0..18, stage'ler); client
    `GetNextLordEquipmentId`/`GetNextLordGemId` zincirleri; Fırın 20 görünürlük / 22
    ekipman / 25 gem + ekipman gücü > 0; sunucu günü 176/365 ve 281/533; 600021..600026
    + 600051 gerçek maliyet; `equipment.lords`/`lords_gems`/`lords_show` kalıcı state;
    audit; `compute_power`'da gerçek `combat`; mobilization 150/151; legacy delegasyon;
    `test_natural_lords_equipment.py` 51 check; tam 1000→10540 ekipman ve 3 tam gem zinciri).
  - Arena SLG haftalık sezon settlement + cross-server (`arena_slg.py` +
    `gen_arena_slg_config.py`): `arena_explore_ranking_award` 50 satır (local günlük
    rank_type 1, cross günlük rank_type 3, sezon rank_type 4 = 16 sıra bandı); Pazartesi
    00:00 UTC devrinde önceki ELO sırasına göre sezon ödülü postası
    (302505/560011/101/109/500220/500200), skor/robot/oyuncu/rakip/rapor/günlük sıfırlama,
    `season_history` + `arena_slg_season_settle` audit, `notify_new_mail_syn` push; doğal
    `req_mail_receive` kaynak id'lerini (101/109) resources + `mail_reward` ledger'a yazar.
    Cross-server (`arena_type=4`, `cross_groupid=1`, bölüm 40): client
    `ArenaCtrl.IsOpenCrossArena()` formülü (`cross_server_open_time=30 <=
    DayCount(open, GetSeasonEndTime()-604800)`, açılış hafta sonu uzatması ile), gün 64'te
    doğal hesap doğrudan 4/1 (3/0 local fallback); `notify_arena_init` doğal modda
    `arena_slg` ile eşit; `mode_history`/`arena_slg_mode_switch`; cross sezon postası
    yalnız rank<=500 (`cross_server_mail_rank`, estimated), üstü arşiv; `test_natural_arena_slg.py`
    60 + `test_natural_arena_slg_season.py` 23 + `test_natural_arena_slg_cross.py` 34 check.
    Tek gerçek krallık grubu (grup 1), sahte rakip yok.
  - Regular explore Arena cross-server (`arena_type=2`, `arena.py` + `arena_config.json`,
    bölüm 41): SLG günü (64) öncesi client `ArenaCtrl.IsOpenCrossArena()` formülüyle
    `arena_type=1/0` local → `arena_type=2/1` cross explore; `notify_arena_init` /
    `notify_arena_info_update` / `req_arena_rank_range cross_groupid`; rank_type 1/2 local,
    3/4 cross; UTC günlük settlement (günlük `Arena Daily Reward`, 101/109 + item, +3g
    deadline, `day_rank_remain=3` backfill) ve Pazartesi sezon settlement (`Arena Season
    Reward`, +1w deadline, `week_rank_remain=1`, cross rank<=500 posta cut-off estimated);
    skor/robot/oyuncu/rakip reset, rapor/defence korunur, `season_history`/`daily_history`
    + `arena_*_settle`/`arena_mode_switch` audit; bina 326 yokken retro ödül yok;
    `test_natural_arena_explore_cross.py` 45 check.
  - Infinite Box (activity 2510001, tip 2510) (`infinite_box.py` +
    `infinite_box_config.json` + `gen_infinite_box_config.py`): activity_prefab
    48s süre; infinite_box_main 18 satır = 6 sunucu-gün grubu × 3 Fırın bandı
    (0-21/22-29/30+) → 16 ödül grubu çifti; infinite_box_gift 496 satır = 16 grup
    × 31 sipariş (FPFFP... deseni: 21 ücretsiz + 10 ücretli 4800000..4800159,
    gerçek item ödülleri, grup 1/2 farkı); infinite_box_recharge 160 satır
    recharge_idx→payment_id (default 109999); hatalar 9901..9906. `get_reward`
    mevcut ücretsiz sipariş (ücretli 9902, config yok 9901), ledger+backpack,
    cur_order, claims, audit, info+resource/backpack push; `change_group` çift
    içi (9905) ve ilk talepten önce (9906). 28 günlük estimated döngü (sunucu
    açılış UTC gece yarısı; sunucu günü 3-4'te 48s pencere), login read-only
    info (gün1 56 push), tick döngü arşivi + prepared push; ücretli siparişler
    ödeme sağlayıcısı olmadığından doğal oyunda açılmaz (iç `apply_paid_order`
    hook'u test edildi, sahte satın alma yok); `test_natural_infinite_box.py` 35
    check.
  - Red Packet / Lucky Pouch (8 gerçek client protokolü) (`red_packet.py` +
    `red_packet_config.json` + `gen_red_packet_config.py`): red_packet_config
    (28 karakter, refresh 1s, save_time 7g, gift_limit Normal10/Vvip200/Furnace5/
    Birthday10/VipMonthly10, collect_limit Fırın>=10); red_packet_reward 25 satır
    (Normal/Vvip/Furnace×20/Birthday×2/VipMonthly; satır 1 620209 20000/10
    [500,5000] world, satır 3 620262 5000/10 [50,1250] world kapalı, satır 22
    620285 20000/20 [200,2000], satır 24 620303 20000/10 [500,5000]); use_type=39
    25 item→config eşlemesi; 16871..16888 + 51/52. `check_content`, `send`
    (ittifak 16873, item tüketimi, alliance index + opsiyonel world_index, gönderene
    günlük sayılmayan bonus pay, `red_packet_sender_reward` ledger, audit, push),
    `refresh` (kanal cooldown 16877, tip filtresi, aid), `get_brief`, `get_detail`,
    `exist`, `get` (kendi 16887, süre 16880, bitmiş 16881, tekrar 16879, limit
    16876, dünya Fırın<10 3503, aid 16882; pay [min,max], son hak kalan, toplam
    `reward`; `red_packet_get` ledger, audit, finish push); UTC gün reset + 7 gün
    arşiv tick; `req_use_item` red packet item guard 52; legacy delegasyon;
    `test_natural_red_packet.py` 47 check. Sınır: tek hesap kendi paketini alamaz
    (inbound claim fixture), `guarant/original` bonus %50 formülü ve küfür filtresi
    bağlı değil, dünya paylaşımı deterministik.
  - Lost Treasurebox / FiveDaysRecharge (activity tip 2706) (`lost_treasurebox.py` +
    `lost_treasurebox_config.json` + `gen_lost_treasurebox_config.py`):
    activity_prefab 2706001 6 gün / 2706002 7 gün; gruplar 8..14 gün aralıkları
    (1-69→9, 70-154→10, 155-224→11, 225-322→12, 323-448→13, 449+→14; fallback 8,
    pencere başında sabit); 14×5 günlük paket id (grup 9 `4011841..4011881`);
    35 gerçek paket `payment_id=110499` (4.99 USD) gerçek `gift_reward`; 7
    grand_prix seçim havuzu + `reissue_reward`; systemconfig `mail_id=10079`,
    `day_gift=800601`; drop 800601 10 ağırlıklı giriş (toplam 10000); hatalar
    10501/10502/10503. `get_daily_reward` (UTC günü 1 kez, ağırlıklı drop,
    `lost_treasurebox_daily_reward` ledger, audit, push; tekrar 10501),
    `set_grand_idx` (havuz doğrulaması 10502, grand sonrası 10501, audit/info push),
    `get_grand_reward` (5 paket şartı 10503, yalnız seçilen çift,
    `lost_treasurebox_grand_reward` ledger, audit); iç `apply_purchase` hook'u
    (client request'i yok; paket `gift_reward`, `lost_treasurebox_purchase` ledger,
    `purchase_pushes`/`notify_lost_treasure_purchase`); `tick` expiry arşivi + 5
    paket alınıp grand alınmadıysa tek `reissue_reward` postası (10079, cover push);
    `init_pushes` read-only info (gün 1'de 56); legacy delegasyon;
    `test_natural_lost_treasurebox.py` 44 check. Sınır: 28 günlük çevrim + 7 gün
    offset ve reissue semantiği estimated; premium paketler ödeme sağlayıcısı
    olmadığından doğal solo grand 10503 (sahte satın alma yok).
  - Balloon / Dead Shot (activity 2965001, tip 2965) (`balloon.py` +
    `balloon_config.json` + `gen_balloon_config.py`): kalıcı activity
    (`duration=863913600`), 5 `balloon_conf` grubu (`sign_time=1209600` 14 gün,
    `num=4`, `chest_level=4`, `num_super=9999`, `chest_level_super=4`),
    `balloon_point` (1 Key, 2 Up, 3..6 Add +1), `balloon_stage_type`
    (Free 0× / Normal 1× / Boss 5× `700050`; basePoint 1/1/5), 5×12
    `balloon_daily_sign` (gün 1 `700050x1`, gün 6 `115x300`, gün 7
    `700050+500220`, gün 12 `700050x2+500240+510001`), 20 `balloon_reward` →
    drop `1001001..1005004`, 250 ağırlıklı `balloon_drop` girişi (10000/drop;
    süper ağırlık %6/%13.5/%29/%62.5), 20 `balloon_extra_reward` eşiği 5..1000
    (240/300 default `600047x2`), `systemconfig.balloon` (`coin_id2num` 1×700050
    = 10 coin), hatalar 40501..40507. Uygunluk: Fırın ≥ 7 (resmi) + sunucu
    günü ≥ 8 (estimated; F1/gün1 56 push korunur, uygun hesapta +1 push). 7
    client req + watch/rsp: `start_level` (12 hedef = 2 Key + 6 Up + 4 Boost;
    maliyet/40501/40502/40506), `hit` (2. Key biter, 2. Up kalite +1 max 4,
    Boost sandık +1; 40504/40505/40507; `chest_num` ağırlıklı çekiliş,
    `experts._grant_pairs` `count*basePoint`, ledger `balloon_level_reward`,
    `notify_balloon_level_end` base sayılar, kişisel `level_record` max 100,
    Big/Super yalnız kendi gerçek sonucundan küresel kayıt + push),
    `sign_reward`/`sign_reward_all` (40504/40503, ledger
    `balloon_sign_reward`), `coin_exchange`/`coin_exchange_all` (40504/40501/
    40503, ledger `balloon_coin_exchange`, ücretsiz 0 coin), `panel` (grup
    değişiminde sıfır), `watch`/`rsp`. Tahmini 14 günlük döngü sunucu gün 8 UTC
    çapalı (`group=min(5,cycle+1)`, `sign_day=min(gün,12)`, döngüde
    `rewarded_day=[]`); `tick` günlük `notify_balloon_sign` + döngü/grup
    değişiminde tam `notify_balloon_data`; read-only init; `balloon_stage` ham
    8 satırı `stage_table` (point_get semantiği bilinmediğinden kullanılmaz);
    `super_reward_idx` estimated; legacy delegasyon;
    `test_natural_balloon.py` 158 check.
  - Souvenir / Birthday Card (630001..630020; proto 20371/20372/20391)
    (`souvenir.py` + `souvenir_config.json` + `gen_souvenir_config.py`): 20
    kart BuildMeta default (type 2023, card_title_01, desc_titile
    souvenir_title_01, desc_sign hero_name_50012, desc_txt souvenir_desc_01,
    Npc_photo birthdaycard_bg_007, red_packet 0, reward_1/2/3 =
    100004+510001+500220+200105 artan miktarlar); override 630002 (2024),
    630003 (2025), 630004 (2026, red_packet 620285→config 22), 630005 (2027,
    red_packet 620306→config 25); 630006..630020 default. item_config
    use_type 31 SOUVENIR, quality 5, use_limit 0, use_way [7],
    result_condition [] (kart tüketilmez); hatalar 16701/16702/16703.
    `req_souvenir_get_reward` (bilinmeyen item/kutu 1..3 dışı 16701, kart
    sahipsiz 16702, kutu alınmış 16703; reward_<index> `experts._grant_pairs`
    ledger `souvenir_reward`, kart item-only olduğundan varsayılan ledger yok;
    reward_info + claims + audit `souvenir_get_reward`, backpack/resource add +
    `notify_souvenir_info` push; kart sayısı sabit); `req_souvenir_get_birthday_wish`
    (16701/16702; birthday_wish uid/wish_id/name/abbr listesi; solo boş);
    iç `record_birthday_wish` çok hesaplı hook (yalnız 630004/630005,
    uid başına tek, wish_id 1..15 = souvenir_chat_01..15; sahte NPC yok);
    `init_pushes` kart sahiplenilmiş/kayıt varsa read-only notify (taze 56
    korunur); `req_use_item` kart guard 52 (red packet guard zinciri korunur);
    legacy delegasyon; `test_natural_souvenir.py` 61 check. Sınır: doğum günü
    dilekleri gerçek başka oyuncu claim’i ister (solo boş); kart elde etme
    kaynağı dış akış (sahte grant yok).
  - Araştırma tabanlı troop_limit (AttributeHelper buff 10506) (`research.py` +
    `research_config.json` + `gen_research_config.py`): `default_troop_limit=500`;
    `technology_config.add_type_vaule=10506` olan 6 teknoloji (3014, 3037, 3057,
    3080, 3100, 3123) tamamlanmış mevcut seviye `value`’sıyla katkı verir (3014
    320/640/1000; 3037 320/640/1400; 3057 620/1200/1800/2800; 3080
    990/1900/2900/3900/5600; 3100 1200/2400/3600/4800/6000/8000; 3123
    2000/4000/6000/8000/10000/13400; önceki seviyeler toplanmaz). Üretici
    `technology_config` `slot1` okuma düzeltmesi + `add_type_vaule` + meta
    `troop_limit_tech_ids` (191 tech, 720 level). `troop_limit_bonus()` /
    `troop_limit()` → `arena_slg._troop_limit` (3503 `over_troop_limit`),
    `frostfire_war._troop_capacity` (+skill3), `truck_escort._auto_soldiers`,
    `features_live._natural_march_check` (doğal march 3503); SLG3 özel 100500
    korunur. Sınır: yalnız araştırma sabit bonusu; hero/ittifak/pet/eşya/reduce/
    boost bağlanmadı. `test_natural_troop_limit.py` 26 check.
  - Duck Market / Wander Theater (activity 2953001, tip 2953) (`duck_market.py` +
    `duck_market_config.json` + `gen_duck_market_config.py`): 6 günlük
    activity_prefab 2953001/2954001 ve mağaza 2702009; `protect_num=3`,
    `sp_protect=5`, `second_protect_num=2`, `620289` maliyet 5/7/20/30/50/90/120;
    21 extra_reward kademesi (100..5900 → 620295); 16 gacha grubu (normal 7 kat /
    Astral 8 kat), 374 reward satırı (152 reward_id; coin 50..120000), 8
    interation bandı, 4 olasılık kuralı (80/19.5/0.5; 24/5.9/0.1+60/10;
    19.4/0.59/0.01+70/10; yıldız 72/14/8/4/2), 4 günlük görev
    (1319640..43). 5 handler: gacha (ilk korumalı garanti; 3 koruma sonrası
    garanti; normal düşüş turu bitirir; kat7’de 1..5 yıldız), reward
    (`duck_market_reward` ledger, tur reset, 5 yıldız → Astral 8 kat, Astral
    çıkışı normal 7 kat), get_cost_award (`duck_market_cost_award`),
    get_quest_award (`daily.add_progress` kancaları 120/160/158, 164 ödeme
    kancasız), records. Tahmini 28 günlük döngü gün 9..14, Fırın ≥ 6 (resmi);
    tick başlangıç/günlük reset/bekleyen görev/arşiv/yeni çevrim; read-only init
    (taze 56); `req_use_item` 620289/620295 → 52. Sınır: board yeniden üretimi,
    sp_protect yıldız hedefi ve görev 158 asker-sayısı geleneği estimated;
    second_protect_num kullanılmadı; hediye paketleri gerçek para; 2702009
    mağaza ve recycle_mail 10359 dönüşümü kapsam dışı.
    `test_natural_duck_market.py` 111 check.
  - Hunt Treasure / Icebound Amazing — Frosty Fortune (activity 2415001, tip 2415)
    (`icebound_amazing.py` + `icebound_amazing_config.json` +
    `gen_icebound_amazing_config.py`): 9 sandıklı tahta; 60 Gems of Enigma
    (`620115`)/sandık, günde 3 ücretsiz yenileme sonrası 90, boş tahta
    yenilemesi ücretsiz; 20 warzone_day config satırı (1..1541), 57 lottery
    satırı = 19 grup × 3 (satır indeksi = `ice_chest.id`; gün 145+ drop
    800804/800805/800806), 20 reward grubu × 10 eşik (5..500; gün 50 501005,
    gün 1541 501045), 6 drop tablosu (her biri toplam 10000; 800806 100081×100
    w50), 7 gerçek para paketi 3000701..3000707, system mail 10118 / brocast 100
    / record 10-50, hatalar 10651..10655. 4 gerçek handler + boş ack: open_chest
    (atomik 60×adet, `experts._grant_pairs` ledger `icebound_amazing_chest`,
    drop ağırlıklı sonuç, special_reward çifti → gerçek winner kaydı + push),
    refresh (günlük hak/90 paid/boş tahta ücretsiz), progress_reward
    (`icebound_amazing_progress` ledger, 10653/10654/10655), winners_watch
    (gerçek kayıtlar artan sıra, cap 50) + winners_watch_rsp `{}`. Tahmini
    28 gün döngü gün 16..22, Fırın ≥ 6 (resmi; komünite Lv.10+); tick online
    başlangıç/gün reset/arşiv (`icebound_amazing_expire`)/yeni çevrim; read-only
    init (taze 56); `req_use_item` 620115/620116 → 52. Sınır: çizelge/pencere/
    Fırın eşiği estimated; 7 günlük süre prefab BuildMeta default
    `duration [604800,0]` ile kanıtlı; 620115 kaynağı Frozen Soil Pass /
    Treasure Hunt Drill (bölüm 50); 7 gerçek para paketi kapsam dışı; 620116
    mağazası 2702003/2702009 ve dönüşüm kapsam dışı; winner feed tek hesap
    gerçek kayıtları. `test_natural_icebound_amazing.py` 133 check.
  - Frozen Soil Pass / Treasure Hunt Drill (activity 2416001, tip 2416)
    (`frozen_soil.py` + `frozen_soil_config.json` + `gen_frozen_soil_config.py`):
    Frosty Fortune ile eşleşen 7 günlük ücretsiz/ücretli pass (prefab
    `duration [604800,0]`; mağaza prefab 2702003 8 gün model dışı);
    `payment_id=190499`, `ex_point=500`, puan resource `714`; 20 aşama
    200..4000 ücretsiz `rewards01` / ücretli `rewards02` (default 620115×60 /
    500220×2+620115×60; aşama 1 ücretli 101×50+620115×120; aşama 20 ücretsiz
    500220×1); 21. özel tekrarlı ödül her 500 puanda (4500'den itibaren)
    101×100+200103×1 (`extra_reward_count`); 6 görev 1317101..06
    (`reward_multiple=2`): 106 recruit ×1 [714×200,620115×30,200102×10],
    133 hızlandırma dk ×1000 [714×100,620115×30,510006×1,200102×20],
    139 canavar ×10 [714×100,620115×30,200302×10], 118 recruit ×2
    [714×100,620115×30,200402×10], 134 intel ×5 [714×100,100073×1,100092×2],
    158 birlik gücü ×30000 [714×100,500230×5,100092×2]; 36 hızlandırma ve 36
    troop_power tablosu. Hook'lar: `daily.add_progress` recruit_hero/
    intel_mission, `game_state.add_item` hızlandırma dakikaları, `features_live`
    canavar öldürme + `_finish_barrack_training` birlik gücü. 4 gerçek handler:
    bp_reward (type 0/1/2, ledger `frozen_soil_bp_reward`), extra_reward
    (count, ledger `frozen_soil_extra_reward`), all_reward (normal-only
    rewards + received_mark + count yalnız >0), task_reward (10625/10626/10627;
    ücretsiz ilk count 1, buy ile ilk count 2, önce ücretsiz sonra buy kalan
    count 1; ledger `frozen_soil_task_reward`). `tick` online başlangıç, UTC
    günlük görev reset (`notify_frozen_soil_task_info`), expiry
    (`frozen_soil_expire` + 714 sıfırlama `frozen_soil_points_reset`), yeni
    çevrim; read-only init (taze 56). Sınır: 28 gün döngü/gün 16..22 estimated
    (7 gün prefab kanıtı); `buy` doğal oyunda false (ödeme sağlayıcısı yok,
    ücretli track/2× claim `buy=true` ile test edildi); 2702003 mağazası ve
    620116 dönüşümü bölüm 51'de tamamlandı; `notify_frozen_soil_purchase` doğal yok.
    `test_natural_frozen_soil.py` 140 check.
  - FrozenExchange / Emporium of Enigma (activity 2702003, tip 2702)
    (`frozen_exchange.py` + `frozen_exchange_config.json` +
    `gen_frozen_exchange_config.py`): 8 günlük mağaza (prefab
    `duration [691200,0]`, ending_reminder_item 620116, [43200]); 21 versiyon
    grubu 1001..1021 (good_value_conf.open_time 1..1541; sunucu gününe göre
    en büyük eşik), 313 goods satırı (1001=13, diğerleri 15; hepsi table 1 /
    currency 620116); limit_type=1 günlük 21 satır, limit_type=0 etkinlik
    toplamı; limit_buy 67 HaveDressUp / 75 HaveItem. 2 gerçek handler:
    req_value_exchange_exchange (fiyat×adet 620116 düşer, item_id×item_num×adet
    `experts._grant_pairs` ledger `frozen_exchange_buy`, limit aşımı 8701,
    yetersiz 51, bilinmeyen/sahip 3503, audit) ve
    req_value_exchange_free_exchange (2702003'te table 2 yok → 3503; gelecek
    2702 mağazaları için gerçek table-2 yolu hazır). notify_value_exchange_init
    (ve_info map), günlük limit reset, 8 gün pencere gün 16..23 (24. gün 00:00
    kapanır); expiry'de kalan 620116 → mail 10116 ile 100092×kalan (1:1,
    `notify_new_mail_syn`, `req_mail_receive` ile alınır; state'siz expiry ve
    yeni çevrim stale dönüşümü dahil), online başlangıç/yeni çevrim, read-only
    init (taze 56). Sınır: offset/çizelge estimated (8 gün prefab kanıtı);
    item_exchange [100092,1] 1:1 yorumu + mail 10116 template; 67 HaveDressUp
    proxy (dress-up equip sistemi yok); diğer 2702 mağazaları kapsam dışı.
    `test_natural_frozen_exchange.py` 107 check.
  - Tundra Album / Puzzle (kalıcı koleksiyon) (`puzzle.py` +
    `puzzle_config.json` + `gen_puzzle_config.py`, bölüm 52):
    `puzzle_config[1]` (Fırın 10 + OpenServerDay 10 + BattleFieldDay 10,
    currency 620261, istek 3/gün, hediye 5/gün, use_limit 100, auto_puzzle 5,
    gift_box 6270002×1/6270003×5/6270013×1); 16 tema (7 ücretsiz; 4 GardenGuide
    79, 9 hafta4+Fırın19+bina331, 10 Pet 55001, 11 gün 70, 12 hafta 12,
    13..16 BF 225/323/365/274; rewards/reward_buffs/rewards_attr), 144 sahne
    (16×9; ör. 6250011→600021×2000), 2211 fragment (kalite 340/466/464/531/410;
    1-4 yıldız paylaşılır share 2/4/8/10 recycle 1/2/4/5; 5 yıldız paylaşılamaz
    recycle 10), 68 kutu (17 havuz×4: Q3/Q4/Q5 4/5/6 fragment `normal_floors` +
    tip 2 Master Q5×1; eksik en yüksek yıldız garanti, tamamsa 5 yıldız kopya),
    95 albüm basamağı 25..2211 (15 milestone), 844 görev/69 tip (409 canlı
    state/event, 351 event-ready, 84 unsupported 217/246/257/258), mağaza
    230101 (6270003/60, 6270002/120, 6270001/250 limitsiz, 6270004/2500 aylık
    1), 13 gerçek handler (30651..30660/30361..30363) + 10 notify. Kutu açma
    (deferred response-sonrası item/process push; `fragment_map` 1-tabanlı
    simple_idx), sahne birleştirme, albüm/tema ödülleri (çift ödül engelli,
    ledger), recycle, mağaza limit/reset, görev claim (preconditions +
    task_unlock + çoklu ids; ödül kutuları `boxes`), ittifak istek/iptal/hediye/
    teslim/beğeni (günlük 3/5, ilk kopya korunur, otomatik iptal+iade, ayrılma
    hook'u), `init_pushes` 21 read-only + tick; `daily.add_progress`/
    `game_state`/`economy`/`features_live`/`pets`/`mobilization`/`spar_purify`/
    `homeland`/`alliance_core` hook'ları; audit + SQLite/JSON kalıcılık.
    Sınır: BF günü=sunucu günü estimated; rewards_attr/buffs yalnız audit;
    217/246/257/258 kaynak yok; event-ready 35 tip üretici bekler; tek gerçek
    hesapta give/receive oluşmaz (ikinci uid fixture); canlı 30101 ve cihaz
    oturumuna dokunulmadı. `test_natural_puzzle.py` 208 check.
  - Fortress / Fort War (PivotFight) (`fort_war.py` + `fort_war_config.json`): 16 kale
    (4 güçlü tip 21 faz 4 / 2 puan + 12 kale tip 22 faz 1 / 1 puan), 304 NPC binası,
    25 hedef satırı, 10 sezon ödül bandı (1..88+), 2432 özel ödül satırı (19 grup × 16
    kale × 8 faz), 4 drop tablosu (800501..800504), 12 Phaethon NPC gücü (10,49M /
    53,05M); 8 haftalık sezon (Pzt önizleme, Sal-Cum başvuru, Cum 5 slot 2 saatlik
    savaş, Cmt-Pzt koruma; estimated sınırlar), otomatik başvuru, NPC %15 solo güç +
    otomatik savunma, ilk fetih/işgal/kontrol drop ödülleri, özel + savaşçı havuzu
    dağıtımı (8303..8315), faz puanı + sezon sonu posta ödülü, çok haftalı offline
    catch-up, audit/ledger, legacy delegasyon; `test_natural_fort_war.py` 71 check.
  - Triangle War / Strongest Kingdom (activity 2920001) aktivite + solo warzone
    (`triangle_war.py` + `triangle_war_config.json`): 22 aktivite + 19 savaş alanı
    istek ucu (enter/map_info/del_watch/march_move/rush/retreat/revive/speedup/
    battle_speedup/conscription/dismiss/quit/score_rank/apply_for_lord/appoint_lord/
    get_player_info_by_appoint/get_building_battle_report(_detail)/heartbeat), 6 cheat
    doğalda 3503, 94 bina + 94 konum, `from`/`bidirect` alanlı 126 kenar, 28 NPC,
    30 hızlandırma item'ı; 6 günlük estimated haftalık çizelge (Vote 2g → SignUp 2g →
    Matching 1g → Fighting 1g → Pazar kapalı), 5 `match_time_stage` slotu, 3 ittifak
    + 7 kişisel + 30 exploit ödül satırı; doğal kapılar 1507/1508/3503. Fighting
    başında yerel hesap savaşçı/yedekse `is_bye=false` ile solo NPC korumalı savaş
    alanı açılır (`match_count=max(gerçek,15)`, NPC gücü ×0.15 estimated): dolu
    formasyon başına base 101'de march, Dijkstra yol + yakıt, 180/1200/2400/3600s
    aşamalı bina kilidi, NPC savaşları (fight_time merkez 5s / dış 10s), kazanma
    fetih + extra_goal (merkez 50000) + %10 kayıp, kayıp %60 + 60s otomatik revive,
    manuel revive 600 yakıt/sn, conscription %12 yakıt, speedup item/elmas,
    battle_speedup 5000 elmas/-1s, lord atama/başvuru, rapor + `battle_report` struct,
    client `GetScore` skoru, savaş sonu rank1 ittifak + rank1 kişisel + exploit
    aralığı birleşik `Triangle War Reward` postası, `warzone_result`, gerçek
    sıralamayla `like_mvp`, offline catch-up ve haftalık `history` arşivi (skor map +
    MVP). Yerel savaşçısı olmayan imzalı legion eski config **bye** akışını korur
    (`Triangle War Bye Reward`, yalnız ittifak postası); `notify_alliance_triangle_war_info`
    + `notify_new_mail_syn`; audit/ledger; legacy 22 + 19 delegasyon;
    `test_natural_triangle_war.py` 130 check. Solo NPC %15, kayıp oranları, NPC seçimi
    ve elmas hızlandırma estimated; rakip ittifak/oyuncu yok.
  - Frostfire Mine / Frostfire War (MineWar, activity 2417001) (`frostfire_war.py` +
    `frostfire_war_config.json`): 23 istek ucu + 3 cheat (doğalda 3503) + 24 notify
    şeması; 7 UTC slot [2,5,11,14,16,18,21], T-600 başvuru, T..T+1800 savaş (180s
    hazırlık + 1620s), Smelter T+1380; 4 kaynak (8/16/32/200 hız, 8640/17280/34560/4000,
    guard 315k/1.95M/18.81M, dead_drop 4000/5000/6000), 12 Mine Patrol (75/150 XP,
    315k..106.92M), 10 Frostfire Skill (5 eşik 200/500/900/1500/2300, iki dal), 6 görev
    (10k..150k), 40 sıra satırı (4 gün bandı), 10 Smelter ödülü (100k..20k); 240×240
    harita, 36 damar + 36 patrol + 6 Outburst (mark+10s, 240s ömür); 801 pickup / 802
    patrol / 803 damar / 804 Smelter / 805 burst march, formasyon + güç doğrulaması,
    yaralı kahraman (300s, skill 8 -%30), skill 1..10 (aktif skill 9/10, 60s süre / 300s
    cd), Kathy 7009 (70091/70092/70093/70094; 200k eşik postası), skor tag 1..9, Smelter
    süre×1000 sıralaması, settlement 100000 tag4 + rank postası (`warzone_day` bandı,
    second_type 122) + Kathy postası (373) + `warzone_result` + `history`, görev
    ödülleri event sonuna kadar `get_collect_reward` ile alınır (alınmayanlar gün
    devrinde birleşik posta 123), gün devri + offline catch-up + SQLite/JSON kalıcılık;
    audit/ledger; legacy delegasyon; `test_natural_frostfire_war.py` 162 check. Etkinlik
    günü 7 günlük çapa, harita yerleşimi, 4.0 hücre/s taban hız, deterministik savaş,
    skill 5/6 tetikleyicileri ve Kathy yüzdeleri estimated; rakip Chief yoktur.
  - SLG 3 League / 3-Team Champion (activity 2980001, tip 2980) (`slg3_league.py` +
    `slg3_league_config.json`): 24 istek ucu + 7 cheat (doğalda 3503) + 6 notify;
    8 günlük döngü (1g önizleme + 2g başvuru + 1g eleme + 1g nakavt + 35s final +
    37s gösterim; sunucu açılış UTC gece yarısı çapası estimated), Fırın 30 kapısı;
    63 maçlık plan (nakavt 8×7 id 1..56, final 57..63), 10 eleme turu (+12s'den
    itibaren 1s aralık, 900s settlement), nakavt +10/16/22s, final +11/23/35s,
    formasyon kilidi 60s önce/900s; 3 formasyon × 3 kahraman + 3 asker tipi,
    kapasite 100500, güç kahraman+asker tier, gerçek sahiplik doğrulaması; hükmen
    galibiyet / 3 yenilgide eleme, galibiyet ödülü toplu talebi, katılım/Top64/
    eleme/şampiyon/rank1 postaları (343/355/344/371/370/354/346); deterministik 3v3
    röle savaş motoru + overview/battle_report/share; 70 görev (105 giriş, 120 bağış,
    137 meat 102, 160 Polar Terror, 133 hızlandırma) ve kancalar; guess (700101,
    min1/max200/limit5, 300s iptal cd, odds 2, posta 341/342), like (3×100003, kendine
    40976); mağaza 2601 16 gerçek ürün + sezon sıfırlama; SQLite/JSON kalıcılık,
    offline catch-up, audit; legacy delegasyon; `test_natural_slg3_league.py` 114
    check. Tek hesapta rakip Chief yok: maçlar hükmen ilerler, guess paneli boş,
    kendi şampiyonuna like 40976, krallık sıralama ödülü postalanmaz.
- Android: kullanıcı 1 GB resmi CDN ek içerik indirmesini telefonda tamamladı; cihaz
  30101'e bağlı. Showdown `AllianceWarActivityView.UpdateRank` Lua hatası içerik
  tamamlandıktan sonra yeniden test edilecek.
- Açık ana başlıklar: kalan küçük etkinlik aileleri (Thanksgiving,
  Find Goods vb.), Puzzle'ın event-ready 35 görev tipi için eksik üreticiler
  (Frostfire Orichalcum, Alliance Chest, Bear Hunt, Frostdragon vb.) ve
  217/246/257/258 için gerçek state kaynakları (84 görev), tam `battle_report`
  yaygınlaştırması, Truck Escort expert
  40/41/42/44 ve 2426002 çok sunuculu zamanlama, Android doğal Fırın 1 E2E
  doğrulaması ve Showdown `UpdateRank` hatasının yeniden testi.
  Canlı 30101 süreci 14:01 koduyla (PID 16332) çalışıyor; Brawl War, Mia's Fortune,
  Başkomutan Ekipmanı/Tılsımı, Arena SLG haftalık sezon settlement, Fortress /
  Fort War, Triangle War aktivite katmanı + solo warzone harita katmanı, Frostfire
  Mine / Frostfire War, SLG 3 League, Arena SLG cross-server (`arena_type=4`),
  regular explore Arena cross-server (`arena_type=2`), Infinite Box (2510001),
  Red Packet / Lucky Pouch, Lost Treasurebox / FiveDaysRecharge (2706),
  Balloon / Dead Shot (2965001), Souvenir / Birthday Card (630001..630020),
  araştırma tabanlı troop_limit (bölüm 47), Duck Market / Wander Theater
  (bölüm 48), Hunt Treasure / Icebound Amazing — Frosty Fortune (bölüm 49),
  Frozen Soil Pass / Treasure Hunt Drill (bölüm 50), FrozenExchange /
  Emporium of Enigma (bölüm 51) ve Tundra Album / Puzzle (bölüm 52) dahil
  yeni modüller diskte/repoda olup yeniden başlatmada yüklenir.
- **Canlı 30101 güncel durum (01.01.2027 01:43):** ASLAN hesabı silindi (yedek
  `backups\20270101_aslan_account_deleted\`), yeni doğal Fırın 1 hesabı
  oluşturuldu; sunucu düzeltmelerle **PID 15332** olarak çalışıyor ve cihaz
  bağlı. Bölüm 53 (gerçek Android E2E): Plot_StoryLine adım 8 hedefi
  `Guide_Plot_StoryLine_8` ParamName `309;101;66;106` → sid 3 (`dead_target`)
  düzeltildi (test 43); `req_shop_info_array` kilitli mağazaları atlar
  (`store_open_config.json`, 801 Vendor `_fresgCostCfs` nil exception bitti;
  test 15). Cihazda tutorial takılmadan ilerledi: `guide 100101=9`,
  `dead_done=true`, survivors [1,2,4], Fırın 2, bina 302/305, logcat'te yeni
  LuaException/HandleGuideError yok (log `backups\20270101_guide_store_fix\`).
- **Fırın 20 başlangıç kaynak paketi (bölüm 54, 01.01.2027 01:57):** Yeni doğal
  hesaplar `init_item` üzerine `tools/furnace20_pack.json` paketini alır
  (`gen_furnace20_pack.py`; `build_levels.json` gerçek maliyetleriyle Fırın 1→20
  + ön koşullar = 71 yükseltme): yiyecek +87,220,000, odun +89,097,090, kömür
  +18,029,270, demir +4,431,610 (elmas 0, Hero EXP 500 kalır). Binalar gerçek
  `req_upgrade_building` ile yükseltilir (71 adım testi Fırın 20'de biter).
  Mevcut doğal hesaba bir kez eklendi (`ensure_start_pack`, audit
  `furnace20_start_pack`); canlı sunucu **PID 3584** (state yedeği
  `backups\20270101_furnace20_pack\`). `test_natural_furnace20_pack` 14; 45/45
  `test_natural_*.py` PASS. Not: depo kapasitesi üstü stokta pasif üretim 0
  (mevcut kural), inşaat süreleri gerçek zamanlı.
- **Nox emülatör denemesi (bölüm 55, 01.01.2027):** Kurulu NoxPlayer 7.0.6.2
  varsayılan VM'i (127.0.0.1:62001, Android 7.1.2, root, abilist
  x86,armeabi-v7a,armeabi) arm64-v8a-only APK'yı kuramıyor
  (`INSTALL_FAILED_NO_MATCHING_ABIS`). Multi-Drive'dan 64-bit instance
  (Android 9 64bit / Android 7 64bit) gerekli. `tools/nox_setup.py` eklendi ve
  32-bit VM'de doğrulandı (hosts + iptables DNAT 30101 → 192.168.1.107,
  hosts_ok/iptables_ok True; `toybox nc` login domaini canlı sunucuya ulaştı).
  Nox adb'si `~/.android/adbkey` dosyasını yenilediği için telefon
  platform-tools adb'de `unauthorized` (telefonda RSA onayı gerekebilir).
- **Vision of Dawn / Daily Task Activity (bölüm 56, 01.01.2027):**
  `daily_activity.py` + `daily_activity_config.json` +
  `gen_daily_activity_config.py`: 2 aktivite (2414001 erken / 2414002 Fire
  Crystal Age, gün≥113 estimated), 10 günlük görev/aktivite (1316000..09 /
  1316100..09; 139/160/137/158 veya 118/164), Hope=712 (5 sandık 10/30/50/
  80/110; F2P 34/gün→102, 110 ücretli 164 ister), günlük UTC sıfırlama
  (görev ilerleme/claim), Hope+sandık kalıcı, üst hedef alt hedefi tamamlar;
  gerçek hook'lar (`daily.add_progress` beast/polar/gather/recruit,
  `_finish_barrack_training`→train_power); 12921/12922 handler + 12931..33
  notify + deferred integral_update; `init_pushes` read-only (gün 2-4 → 57
  push), tick start/reset/archive audit; 28 gün döngü gün 2..4 estimated;
  164 ödeme yok→0; canlı sunucu PID 19464, canlı hesap gün 2'de (UTC
  midnight) etkinleşir; `test_natural_daily_activity.py` 57, 46/46 natural
  test PASS, smoke 2088/2088 legacy+natural.
- **Curious Shop / Duck Market coin mağazası (bölüm 57, 01.01.2027):**
  `curious_shop.py` + `curious_shop_config.json` +
  `gen_curious_shop_config.py`: activity 2702009 (tip 2702, Duck Market /
  Wander Theater bozuk para mağazası; prefab adı duckmarket_ui_41,
  ending_reminder_item 620295/[43200], default duration [604800,0] = 7 gün);
  `good_value_conf` 8 versiyon (grup 5001..5008, etkin günler 1/50/70/113/155/
  225/323/449; currency 620295, mail 10376, item_exchange [100001,1],
  jump 2953); `good_value` 127 ürün (13/13/14/17/17/17/18/18; tümü table 1,
  8 günlük `limit_type 1` + 119 etkinlik `limit_type 0`, `limit_buy` boş);
  10801 alım (fiyat×adet 620295 düşer, `experts._grant_pairs` ledger
  `curious_shop_buy`, limit aşımı 8701, yetersiz 51, geçersiz 3503, audit),
  10802 → 3503 (table 2 yok), 10826 init; günlük limit UTC sıfırlama, sürüm
  geçişi reset + audit; kapanışta kalan 620295 → mail 10376 ile 100001×kalan
  (1:1, 14 gün, `notify_new_mail_syn`, audit convert+expire, state'siz de
  çalışır); 28 gün döngü gün 9..15 ve Fırın ≥ 6/gün ≥ 8 estimated; legacy ve
  2702003 `frozen_exchange`'e delege; `test_natural_curious_shop.py` 47, 47/47
  natural test PASS, smoke 2088/2088 legacy+natural; canlı 30101 PID 18908,
  yedek `backups\20270101_curious_shop\`.
- **Target Integral / Development 2 günlük etkinlikleri (bölüm 58, 01.01.2027):**
  `target_integral.py` + `target_integral_config.json` +
  `gen_target_integral_config.py`: activity_type 2400, 17 aktivite
  (2400001..2400016 + 2400018; 2 gün `duration [172800,0]`; İngilizce dil
  tablosundan çözülen adlar: Plan your City, Working Overtime, Power Up,
  Defeat nearby beasts, Brothers in Arms, Develop new tech, War Preparation,
  City Development, Grow your heroes, Stand of Arms, Armament Competition
  2400011/2400012, Officer Project 2400013/2400014, alt 2400015/2400016/
  2400018); `target_activity_conf` 37 `warzone_day` varyantı (1/50/113/176/
  225/281/323/701; `conf_idx` raw index = `act_conf_id`), 218
  `target_integral_reward` satırı (18 grup, `center_lv` Furnace tier,
  `reward_conf_idx`), 65 görev, 144 rank satırı (18 stage × 8 bant); 10251
  claim (8001/8002/8003/8004; `experts._grant_pairs` reason
  `target_integral_reward`, audit `target_integral_claim`), 10252 rank (tek
  hesap rank 1), 10281 info / 10282 prepared / 10283 preview / 10284
  change_integral; puan `floor(kümülatif × reward / num)`; gerçek hook'lar
  (`GameState.add_item` item/speedup, `_pay_cost`/`research._pay` refined FC,
  `_finish_building_queue` building power, `_finish_due` tech power,
  `_finish_barrack_training` troop power + train level/terfi farkı,
  `daily.add_progress` beast/polar, lords_equipment gear/charm score); slot
  sonunda arşiv + `rank_reward_limit` üstünde mail 10293 rank ödülü; 2 günlük
  17'li rotasyon 34 günlük döngü ve 24s preview `estimated`; type 154 gerçek
  PvP yok → 0, Mithril tüketen akış yok; doğal `req_building_queue_speed`
  item/elmas tüketir; `test_natural_target_integral.py` 110, 48/48 natural
  test PASS, smoke 2088/2088 legacy+natural; canlı 30101 PID 20292.
- **Thanksgiving Seven Days / CommonSevenDays 7 günlük sign-in (bölüm 59, 01.01.2027):**
  `thanksgiving_sign.py` + `thanksgiving_sign_config.json` +
  `gen_thanksgiving_sign_config.py`: activity_type 2905, 4 aktivite
  (2905001 Harvest Messages, 2905002 Holiday Greetings, 2905003/2905004
  Colorful Greetings; prefab `duration [604800,0]` = 7 gün), `server_index`
  290500101..290500401 için 7 gün free `reward_1` + paid `reward_2` item
  çiftleri (292400101 GardenSign dışarıda), `thanksgivingday_config`
  `payment_id 190099`/stamp/item_1/item_2; 15601 `req_thanksgiving_sign_get_reward`
  (free + has_pay ise paid, `received_mark` tip 1/2, `experts._grant_pairs`
  reason `thanksgiving_sign_reward`, audit `thanksgiving_sign_claim`), 15602
  `req_thanksgiving_sign_get_all_reward` (1..sign_days agregat, yoksa 11825),
  15610 `notify_thanksgiving_sign_info` (read-only init + gün dönümü), 15611
  purchase (ödeme sağlayıcısı yok → gönderilmez, `has_pay` doğal oyunda
  false; paid dal fixture ile test); hatalar 11821..11828; `sign_days` UTC
  00:00'da 1..7, expiry arşiv; 28 gün döngü gün 2..8 + `cycle_index % 4`
  varyant sırası `estimated` (gün1 baseline 57 korunur); yeni test 50, 49/49
  natural test PASS, smoke 2088/2088 legacy+natural; canlı 30101 PID 11836,
  canlı gün2 read-only sign info 2905001/sign_days1.
- **Festival Turntable (bölüm 60, 01.01.2027):**
  `festival_turntable.py` + `festival_turntable_config.json` +
  `gen_festival_turntable_config.py`: activity_type 2951, 8 temalı varyant
  (2951001 FestivalTurntable, 2951002 Anniversary, 2951003 SportsMeet,
  2951004 WhiteBear, 2951005 Halloween, 2951006 WorldCup2026, 2951007
  Thanksgiving, 2951008 MusicFestival; prefab `duration [432000,86400]` =
  5 gün + 1 gün, "Kasia's Wish House"); 72 group satırı (warzone gün
  aralığı), 7×12 reward (rate 10000; lucky slot 1/4/7/10 toplam 200), 3×7
  progress (10/30/70/200/400/600/1000), 150 shop satırı (index 133..282,
  15 grup, 144 event + 6 günlük limit), 13 görev (105×3, 141×3, 160×3,
  134×4); 20641 normal roll, 20642 lucky roll, 20643 process reward, 20644
  task reward, 20645 shop buy, 20646 free gift, 20647 info, 20648 task
  update; hatalar 16921..16940; Wish Voucher 620212 / Dream Mark 620213;
  stage1 5 gün + stage2 1 gün (stage2'de çekiliş/görev/free gift kapalı,
  mağaza açık); günlük limit UTC sıfırlama; `experts._grant_pairs` ledger
  (`festival_turntable_*`) + audit; `daily.add_progress`
  `arena_fight`/`intel_mission`/`defeat_polar_terror` hook'ları; schedule
  28 gün döngü offset 22 (gün 23..28), varyant `cycle_index % 8` estimated;
  yeni test 79 PASS, 50/50 natural test PASS, smoke 2088/2088 legacy+natural
  (16921..16940 allowlist); canlı 30101 PID 18836, state sha256
  `82c96fc1790c` değişmedi, gün2 festival state/push yok; state kopyasında
  gün23 read-only info 2951001 + tick start audit doğrulandı.
- **Pitch Pot / Pot of Fortune (bölüm 61, 01.01.2027):**
  `pitch_pot.py` + `pitch_pot_config.json` + `gen_pitch_pot_config.py`:
  activity_type 2436, 2 sezonluk varyant (2436001 PitchPot, 2436003
  PitchPot_MidAutumn2026; prefab `duration [604800,600]` = 7 gün + 600 sn
  settlement, "Pot of Fortune"); 2 seviye (8 normal + 3 altın pot, mükemmel
  tur 4650 puan), 4 puan ödül basamağı (0/1000/1500/2500), 26 görev (günlük
  login 105 / biten tur 262 + sezonluk toplam puan 3000/10000/30000/60000
  ve başarım 3/6/8/7; 2436003'te 620281 Lantern of Blessings), Pot Tickets
  resource 960; 20901 start, 20902 settle (puan formülü + başarım tavanı +
  tutarlılık doğrulaması; 40701..40710), 20903 task reward, 20925..20928
  notify; `experts._grant_pairs` ledger (`pitch_pot_round_reward`,
  `pitch_pot_task_reward`, `pitch_pot_initial_ticket`) + audit; schedule
  28 gün döngü offset 21 (gün 22..28), varyant `cycle_index % 2` estimated;
  yeni test 59 PASS (validator 50.000 simüle client turu kabul), 51/51
  natural test PASS, smoke 2088/2088 legacy+natural (40701..40710
  allowlist); canlı 30101 PID 15236, state sha256 `82c96fc1790c` değişmedi,
  gün2 pitch_pot state/push yok; state kopyasında gün22 read-only info+task
  info 2436001 + tick activity_start audit / resource 960+2 doğrulandı.
- **Slot Matrix / Easter Egg Wonderland & Mysteries of Numbers (bölüm 62, 01.01.2027):**
  `slot_matrix.py` + `slot_matrix_config.json` + `gen_slot_matrix_config.py`:
  activity_type 2966; 2966002 Easter Egg Wonderland (draw 620283, token
  620284, rate2 120bp) ve 2966004 Mysteries of Numbers (draw 620281, token
  620299, rate2 180bp); prefab süresi [604800]=7 gün + 43200 sn bitiş
  hatırlatması; 5x5 matris (1..50'den 25 sayı), 10 çizgi (satır 1..5,
  sütun 7..11), 108 havuz/900 ağırlıklı satır (rate toplamı 100000, 3/5/2
  etiket), 36 jackpot (3 çift), 132 ilerleme satırı (eşik 5..1000, idx
  1..132), 16 günlük görev (tip 270 Centennial 1/2; tip 269 Paths
  10/25/40/65/80/120; ödüller 500220/620284/620299/500240), 18 eşya adı.
  30722 draw (times 1..5, 1 draw item, tekrarsız rastgele 1..50, matris
  tamamlanınca erken durma + kutu iadesi; 40841/40845/40846), 30723
  gain_times_reward (40843/40845), 30724 gain_jackpot (3 çizgi → 40842,
  duplicate 40843), 30725 reset (jackpot ister 40844; seviye 1→2 200bp/yol
  cap 2000bp, 2→3 120/180bp/yol cap 1200/1800bp, aksi ve seviye 3 → 1;
  round +1), 30729 toplu task_reward, 30726/30727 broadcast watch, 30721/
  30728/30730/30331 notify; hatalar 40841..40846 + 7410/7411. Çizgi/
  jackpot/ilerleme/görev ödülleri `experts._grant_pairs` + audit; günlük
  UTC görev sıfırlama; expiry arşiv + kalan draw item → 100095 1:1
  (`item_recycle`); ilk tur deterministik RNG ile read-only login push’u
  ile kalıcı state’i eşitler; legacy delegasyon. Schedule estimated: 28
  gün döngü offset 7 (gün 8..14), varyant `cycle_index % 2` (2966002,
  2966004), grup eşikleri [1,30,60,90,150,225] → 1..6/13..18. Yeni test
  74 PASS; 52/52 natural test PASS (arena gün36/64 init 59→60 push
  güncellendi); smoke 2089/2089 legacy+natural (7410/7411/40841..40846
  allowlist); canlı 30101 PID 3600, state sha256 `82c96fc1790c` değişmedi,
  gün2 slot_matrix state/push yok; state kopyasında gün8 read-only info
  2966002 grup1/level1/round1 + tick eşleşen state + activity_start audit
  doğrulandı. Sınırlar: 620283/620281 için bu etkinlik config’inde ücretsiz
  kaynak/ödeme entegrasyonu yok (paket/mail/diğer etkinlik; testlerde
  fixture), token expiry dönüşümü config’te yok, broadcast yalnız yerel
  Millennial kayıtları, tip 270 yalnız seviye 2 Centennial turlarını sayar.
- **Magic Potion / Slush Station / Spectral Ice Shack (bölüm 63, 01.01.2027):**
  `magic_potion.py` + `magic_potion_config.json` + `gen_magic_potion_config.py`:
  activity_type 2439, activity 2439001; prefab süresi [259200, 86400] = 3 gün
  aktif + 1 gün Shaved Ice Stall görünümü, Fırın≥7, Vivid Jam 620516 (maliyet)
  ve Vivid Voucher 620517 (ödül, ikisi de etkinlik sonunda kalır); 31 seviye
  (1..30 normal, 31+ special_level=1), 6×31 seviye ödülü (1500/1800/2400/3000/
  4500/5200/5200, 8..20→6300, 21..30→9000, 31→10000 ×çarpan), 6×13 tüketim
  ödülü (eşik 50..1000; grup 1 600022×30, 200104×4, 600047×3, 510000×30...;
  grup 449 100081×400'e kadar), 6 grup [1,70,155,225,323,449], 6 warzone,
  6 renk (red/pink/yellow/green/blue/purple), 3 konuşma + 33 avatar, 4 günlük
  görev (1319644 tip160 av×1→Jam10, 1319645 tip120 bağış×5→Jam10, 1319646
  tip158 birlik gücü 30000→Jam15, 1319647 tip164 ödeme×1→Jam25 hook yok),
  2 mail (10367 günlük sıfırlama / 10368 etkinlik sonu, life 1209600,
  subType 367/368), 7 eşya adı, 70 metin, 7 proto (21031 start / 21032 submit
  / 21033 task_reward / 21034 process_reward / 21035 give_up + notify init
  21031 / task_update 21032), hatalar 41051..41064 + 7401/7410/3503.
  Mekanik: normal seviye start mul=1 ve resume; yeni seviyede N farklı renk
  init_data + farklı permütasyon hedef (N: 1..7→3, 8..20→4, 21..30→5, 31+→6
  estimated); submit seq 1..N permütasyonu, kilitli doğru slot korunur,
  yanlış işaretlenmiş renk tekrarı 41054, maliyet (N−kilitli)×level_mul
  Vivid Jam (yetersizse 41064, değişiklik yok), process_val += maliyet,
  result.position_data slot→[src,0/1], round_data auto-map ardışık round
  id'leri; tüm doğru → level_reward[min(level,31)]×mul Voucher
  (`experts._grant_pairs`, audit), 1..29→next_level otomatik başlar,
  30→31 special (mul0, puzzle yok), special sonrası level_id+1/mul0 yeni
  start bekler. Special çarpan [1,2,5] eşik [0,60,150] Vivid Jam (41064),
  başladıktan sonra değişmez (41059), give_up (yalnız special 41063;
  başlamamışsa 41052) stage/puzzle sıfırlar, Jam iadesi yok. Tüketim ödülü
  41057/41056/41058. Hook: daily.add_progress defeat_polar_terror→160,
  alliance_donate→120; features_live._finish_barrack_training→
  on_troops_trained→158 (gerçek troop_power farkı); pending update tick/istek
  ile push; tip164 ödeme yok. Günlük UTC sıfırlama (tick veya istek): tamamlanmış
  alınmamış görevler tek mailde (10367), görevler sıfırlanır, yeni mail +
  init push; etkinlik sonu expiry (end+600 sn) arşiv + kalan görevler 10368
  maili + `magic_potion_expire` audit. init_pushes read-only; legacy
  delegasyon. Schedule estimated: 28 gün döngü offset 11 (gün 12..14 aktif
  + gün 15 görünüm, 600 sn grace), grup eşiği başlangıç gününe göre
  [1,70,155,225,323,449]. Test 72 PASS; 53/53 natural test PASS; smoke
  2089/2089 legacy+natural (41051..41064 + 7401 allowlist); test_daily 38,
  daily_hooks 15, new_player_start 51, furniture 41 PASS. Canlı 30101
  PID 13484 (01.01.2027 14:45 local restart), state sha256
  `82c96fc1790c` değişmedi, gün2/Fırın10 magic_potion state/push yok; state
  kopyası gün12: 88 init push (1 magic), read-only init 2439001 level1/mul0/
  process0/grup1 + tick eşleşen state/`magic_potion_activity_start` audit;
  fixture 1000 Jam ile start→3 renk, çözüm→level2/1500 Voucher/997 Jam/
  process_val3. Sınırlar: puzzle/şişe sayıları ve takvim/grup estimated;
  tip164 + mağaza 2702010 + pass 2904009 + hediye paketleri ödeme sağlayıcısı
  olmadığından doğal açılmaz; etkinlik sonu mail metni açıklayıcı; grace
  sırasında UTC gün dönümü görev sıfırlamaz.
- **Three Tiles / Christmas Fantasia & Marvelous Fantasia (bölüm 64, 01.01.2027):**
  `three_tiles.py` + `three_tiles_config.json` + `gen_three_tiles_config.py`:
  activity_type 2911; 2911001 Christmas Fantasia (recover 214 Marvelous Bell,
  rank grubu 1, reward_mail 10166), 2911002/2911003 Marvelous Fantasia
  (recover 215 Marvelous Cocoa, rank grubu 2, reward_mail 10191); prefab
  [259200, 0] = 3 gün, calendar_show_rule 2, öncelik 993/996, ikon 310/123/374;
  recover_attr_conf 214/215 BuildMeta max 10 / cd 7200 / recover 1, başlangıç
  6 (resource_conf açıklaması: 6 ile başla, 2 saatte +1, max 10). 63 küresel
  seviye = 3 aktivite × 21 (1..21 / 22..42 / 43..63; 20 standart + final
  "The Grand Challenge" name_type=1); 20 deste / 156 katman satırı (deste 1
  2×9=18; deste 20 14 katman 196 + countable [7,7] → 210), 23 kart
  (christmas_icon_icecube_*), cards_group adetleri 3'ün katı, free_items
  (sv6 refresh, sv7 remove, sv8+ üçü), challenge_cost [214/215, 1], ödüller
  (sv1 620154/5/6×1; sv2 101×10+200102×10+100092×10; ...; sv16..21
  101×100+200103×3+100092×10), previous/next (20→16, 21→21; 41→37, 42→42;
  62→58, 63→63). 24 ilerleme ödülü (3×8; eşik 1/3/5/10/15/16/18/20; 15
  special 306505+500220×2), 16 sıra ödülü (2 grup × 8 kademe 1/2/3/4-5/6-10/
  11-25/26-50/51-200; rank1 500220×20, 117×600, 101×5000, 200103×10,
  200303×10), 21 hediye satırı (3×7 gün/Fırın kademesi; LockCondition tip 1
  Stove≥v, 25 StoveLevelRange, 70 NotInTheScene; gruplar 300093..300113).
  Aktif 5 görev (106..110 → 1314006..1314010, kategori 18): 1314006 tip172
  challenge×1 → 100003×2+200302×5; 1314007/8/9 tip171 90/180/360 taş →
  100003×3+200302×10 / 100003×5+200302×20 / 100004×1+117×20; 1314010 tip173
  item×5 → 500240×1+117×30. 18 eşya/kaynak adı, 63 `threetiles_*` metni,
  22 özel hata (12001..12022) + 3503, 8 istek (15781..15788) + 5 notify
  (15810..15814, `notify_three_tiles_quest_upadte` yazımı). Küresel
  `rank_data {key,value}`: list_data sıralı dizi (indeks=rank, key=uid,
  value=[progress, ts]); auto-map wire: pass_level/received_progress_reward
  [{k,v}], task_info quests/finishs, use_free_items, reward_card,
  level_data [{layer,data:[{key,id}]}] (boş katmanlar dahil 1..N),
  select_data/back_data düz dizi. Mekanik: click_gray (level yok 12005,
  anahtar yok 12021, üst katman 3×3 komşuluk engeli 12010, select max 7
  12017, 5 hatalı tık 12018; aynı id 3'lü otomatik eliminasyon, görev 171
  +3); item 620154 Remove/Shift (back_pos (5,17),(7,17),(9,17), 4 katman
  limiti 12020, boş select 12013), 620155 Withdraw (12014), 620156
  Reconstruct (tahtayı yerinde karıştırır, select/index korunur, back
  temizlenir, `notify_three_tiles_level_info` push; boş tahta 12015);
  ücretsiz kota önce, sonra backpack 1 item (yoksa 12011), use_free_items
  her kullanımda +1, görev 173 +1. Start: recover 214/215×1 (resources
  aynası + recover update; yetersizse 12022), görev 172 +1, sunucu
  tarafında çözülebilir tahta üretimi (üst katmandan alta sıralı, katman içi
  ve üçlü bloklar karıştırılır). Çözüm: seviye ödülü `experts._grant_pairs`,
  progress +1 (cap 998), pass_level, settlement result1 (reward_card üçlü
  sayıları, clear_card_nums, next_challenge_level); Grand Challenge
  yönlendirmesi estimated (20/41/62 ilk geçişte final 21/42/63'e, sonra
  config 16/37/58; final kendine). over_level result2 (iade yok); ilerleme
  ödülü 12004/12003/12002; görev 3503; rank info tek gerçek oyuncu
  (progress≥1 → rank 1 + [{key:uid,value:[progress,ts]}]; progress 0 →
  self_rank -1). Etkinlik sonu/new_cycle: açık seviye result3 + giriş
  iadesi (ret_item 214/215×1); alınmamış milestone + tamamlanmış alınmamış
  görev ödülleri tek mail (10166/10191, life 604800, subType 166/191),
  rank 1 maili (10167, subType 167), içerik threetiles_desc_09/14; history
  + `three_tiles_expire` audit; recover etkinlik dışında da yenilenir, yeni
  döngüde 6 altındaysa 6'ya tamamlanır. init_pushes read-only
  `notify_three_tiles_info`; `notify_recover_resource_init` mevcut 214/215
  kayıtlarını taşır; legacy delegasyon (8 istek, cleanup 3×3503).
  Schedule estimated: 28 gün döngü offset 17 (gün 18..20), varyant
  `cycle_index % 3` (2911001, 2911002, 2911003). Yeni test 81 PASS; 54/54
  natural test PASS (mevcut testlerde değişiklik yok); smoke 2089/2089
  legacy+natural (12001..12022 allowlist); test_daily 38, daily_hooks 15,
  new_player_start 51, furniture 41 PASS. Canlı 30101 PID 16324
  (01.01.2027 15:22 local restart), state sha256 `82c96fc1790c` değişmedi,
  gün2/Fırın10 three_tiles ve recover 214/215 yok; state kopyası gün18:
  read-only info 2911001/serial1/challenge1/gifts [300095,300093,300094],
  tick state + recover214=6 + resources214=6 + audit'ler, start level1
  2 katman/18 taş (token 6→5), 18 tıklık çözüm → settlement result1
  progress1 next2 + 620154/5/6×1. Sınırlar: takvim, tahta üretimi, Grand
  Challenge yönlendirmesi, reward_card yorumu ve yerel rank estimated;
  hediye paketleri 300093..300113 ödeme gerektirir (yalnız gift_group_arr);
  `three_tiles_1` eski dosya kullanılmıyor; gerçek Android UI doğrulaması
  bekliyor.
- **Matching Pairs / Snap Spree + Sweet Dreams Shop (bölüm 65, 01.01.2027):**
  `matching_pairs.py` + `matching_pairs_config.json` + `gen_matching_pairs_config.py`
  (86.447 bayt, sha256 `0486f0a411ce…`): aktivite 2957002 Snap Spree (tip 2957,
  `matching_pairs_ui_40`, süre [604800, 600] = 7 gün + 600 sn grace, icon 527,
  `calendar_show_reward [500240, 510000, 600025, 600024]`) + mağaza 2702015
  Sweet Dreams Shop (tip 2702, süre [691200, 0] = 8 gün, `ending_reminder_item
  620308` / [43200], `calendar_show_reward [304647, 7152, 303575, 306594]`).
  `matching_pairs_config`: clear_points 15, match_points 2, lucky_points 2,
  recycle_points 1, collection_target 50, auto_unlock 10, default_ticket 3,
  default_num 9, coin 620308, ticket [620307, 1], combo_reward 8 eşik 5..850
  Rose Badge, gift_free [620307×1, 100013×10, 100023×10, 100032×20, 100042×5],
  gift_group 300387..300393, gear_type 1..9. `matching_pairs_random`: 117
  satır = 111 normal + 6 Jackpot (67/68/69 ve 83/84/85; 70..85 bloğu 54..69
  kopyası); normal puan 9+P+2L, Jackpot 15+9+2L (42 all-lucky / 26 all-diff /
  24 all-same); probability P=0..8 [1996, 3572, 11613, 16523, 22425, 19386,
  12678, 8814, 2993], lucky 16 ağırlık, super_lucky [5000, 25000, 70000].
  Kart ödülü icon 1/2/3 = 620308×3000/1500/600; 14 extra_reward tüketim
  basamağı 5..720 (620307/620308/302987/600020/7152); matching_pairs_interation
  6 sunucu-günü satırı 1..69 / 70..154 / 155..224 / 225..322 / 323..448 / 449+
  → drop_conf 801703..801708 (ağırlık toplamı 10000); görevler 1319769..72 tip
  273 Lucky 5/20/40/70 → 620308×250, 1319773..76 tip 277 rounds 5/20/35/60 →
  500240×3 / 500220×3 / 500240×5 / 500220×5; 7 ücretli paket 300387..300393
  (payment 100099..109999); mailler 10409/10410/10411 (1209600 sn, subType
  409/410/411) ve 10116 (2592000 sn, subType 116). Proto 21266..21272 /
  21274..21279, notify 21266/21267/21268, cheat 14320/14324/14327..14329,
  ValueExchange 10801/10802/10826; hatalar 41501..41506 + 3503/51/8701.
  `show_detail` wire auto-map `[{k: round, v: [tipler]}]`, `card_flipped
  [{k: pos, v: icon}]`, `task_info` quests/finishs. Mekanik: start 620307×1,
  satır çekilişi (estimated P → L → satır), 69 canonical pattern (66 (P,L) +
  3 Jackpot; normal tip 1 Lucky, 2..9 permute + round karıştırma; estimated),
  ticket_consume/game_count/points, günlük lucky/rounds sayaçları, kombo
  620308, kayıt + audit; Jackpot `card_flip` (sekans [A,B,W,A,B,W,W], 7 flip
  tamamlar; 41504/41503/41505/41502, kart claim kaydı tamamlar, ikon
  super_lucky ağırlıklarıyla, estimated). box_claim floor(points/50) sandık
  açar (puan<50 → 41501); consume_claim (claimed_consume, ticket_consume]
  basamaklarını verir (yoksa 41506); task_claim 3503 guard'ları;
  task_watch/rsp push/ack; free_reward UTC günü 1 kez; guide_finish 1 kez
  (tekrar 41505); record/summary/kingdom (yalnız kendi gerçek Jackpot
  kayıtları, sahte oyuncu yok); UTC gün dönümü günlük sayaç sıfırlama +
  tamamlanmış alınmamış görevler 10409; etkinlik sonu (`real_end_ts = end_ts
  + 600`) arşiv + bekleyen kart/açılmamış sandık/kullanılmayan bilet →
  100095 (10410), alınmamış tüketim basamakları (10411), alınmamış
  tamamlanmış görevler (10409), 620308 mağazaya kalır; `new_cycle` arşivi.
  Mağaza 2702015 diğer id'lerde ve non-natural hesaplarda `curious_shop` →
  `frozen_exchange` zincirine delege; 7 sürüm 201501..201507 (gün
  1/50/70/155/225/323/449), 136 ürün (16/16/18/21/21/22/22; 14 günlük
  limit_type 1 + 122 etkinlik limit_type 0; 21 limit_buy LockCondition
  67/75), 10801 alım (8701 limit, 51 yetersiz, 3503 kapalı/bilinmeyen/
  limit_buy sahipli), günlük limit reset, sürüm geçişi `exchange_data`
  reset + tek `notify_value_exchange_init`, kapanışta kalan 620308 → 10116
  ile `100112` (state'siz de). Schedule estimated: 28 gün döngü offset 18
  (etkinlik gün 19..25 + 600 sn grace, mağaza 19..26). Legacy delegasyon;
  doğal cheat → 3503. Yeni test 106 PASS; 55/55 natural test PASS
  (`test_natural_curious_shop.py` zincir sahiplik asserti güncellendi, 47);
  smoke 2089/2089 legacy+natural; test_daily 38, daily_hooks 15,
  new_player_start 51, furniture 41 PASS. Canlı 30101 PID 13580 (01.01.2027
  16:03 local restart), state sha256 `82c96fc1790c` değişmedi, gün2/Fırın10
  matching state yok; state kopyası gün19: read-only info 2957002 +
  value_exchange 2702015, tick event+shop state (620307×3 + audit'ler),
  free_reward + start row1 (P1/L0/10 puan, bilet 4→3, 620308×5), mağaza
  20150101 alımı (fixture coin), REAL_END 10410 (100095×3), SHOP_END 10116
  (100112×405). Sınırlar: takvim, çekiliş, pattern ve kart sekansı
  estimated; paketler 300387..300393 ödeme gerektirir (yalnız duyurulur);
  special_show/recycle_points modellenmedi; kingdom kayıtları yerel gerçek
  kayıtlar; limit_buy 67 HaveDressUp sahip olunan dress item id'siyle proxy;
  gerçek Android UI doğrulaması bekliyor.
- **Harvest Festival: Thanksgiving Cooking + Feast Preparation (bölüm 66, 01.01.2027):**
  `feast_prep.py` + `feast_prep_config.json` + `gen_feast_prep_config.py`
  (77.616 bayt, sha256 `b37f9773…`): yemek aktivitesi tip 2907 (2907001 Harvest Festival Menu,
  2907002 A Whiff of Childhood, 2907003 Feast Overture, 2907004 Aurora
  Prelude; prefab [604800, 0] = 7 gün) + eşlenik Feast Preparation / Menu
  etkinliği tip 2906 (2906001 Harvest Festival Menu, 2906002 Party Prelude,
  2906003 Feast Overture, 2906004 Aurora Prelude; [604800, 172800] = 7 gün
  aktif + 2 gün settlement). Yemek config: çuvallar 620132 Gourmet Bag /
  620169 Ingredient Bag / 620215 Feast Bag / 620259 Aurora Gourmet Pack
  (`additional_change_item [çanta, 100095, 1]`); drop 800719/800736/800748/
  800755 (12 ingredient ×1, ağırlık 1000); 24 yemek (4×6; `from_item_id`
  2+1+1, `pointer_speed 30/35/37`); 48 ingredient (4×12; `give_person`/
  `give_alliance` ×10, `change_num 20` → 100095×1); `request_time 50` günlük
  talep bütçesi, `exchange_limit 1`; mailler 10030 (2907001), 10156/10158/
  10154/10155 + `countdown_remaining 21600` (2907002), 10274/10273 (2907003/4).
  Menü config: `daily_chest_point 2500` → `daily_chest_reward 500220×2,
  500240×3, 200104×1` mail **10205** ile; `person_reward_mail 10201`,
  `alliance_reward_mail 10202`, `change_mail 10203`, `hint_mail 10204` (bitişten
  6 sa önce); `personrank_num 200` / `alliancerank_num 50`; `preview_reward
  100003×1` (2906002 boş); 24 menü yemeği (1001001..1004006, `need [yemek,1]`,
  40/40 puan, limit 9999; Roast Turkey, Apple Pie, Roasted Lamb Chops, Sweet
  Bean Hammer…); `menu_food change [100095, 4]`; 96 acil satırı = 16 grup × 6
  gün (gruplar 1..4/5..8/9..12/13..16, günde 2 yemek %25) + `urgent_random`
  101..104 mutlak grup ağırlıkları 2500; 62 sıra satırı (kişisel 9/8/8/9 bant,
  ittifak 7'şer; ör. 2906001 kişisel 1. `502114×1, 101×80000, 200203/200403/
  200303×30`, ittifak 1. `101×5000, 200203/200403/200303×10`). Hatalar: menü
  11841..11847, yemek 11901..11922 + 3503/51. Proto: 16 yemek isteği
  15651..15666 + 5 notify 15670..15674, 6 menü isteği 15621..15626 + notify
  15635/15636, cheat 14016/14017. Auto-map: `food_adept [{k,v}]`,
  `exchange_info [{exchange_id, info}]`, `apply_info [{apply_id, info}]`,
  `exchange_lst`/`apply_food_lst` owner gruplu, `rank_infos [{type, list_data
  [{key, value}], self_rank, self_rank_data}]`. Mekanik: çuvallar
  `req_use_item` hook'u ile açılır (drop çekilişi, del/add push, audit); tiro
  tip 1/2 `from_item_id` düşer + 1 yemek verir, Perfect `food_adept` açar
  (Quick Cook), adept `nums` adet pişirir; ingredient takası (submit rehin,
  cancel iade, exchange başkasının takasını alır `add_id×add_num` ödeyip
  `sub_id×sub_num` alır, get_exchange sahibine `add_id×add_num` verir,
  exchange_lst + boş watch/rsp) ve talepler (apply_food günlük bütçe, cancel
  iade, give_food bağışçıya `give_person`/`give_alliance` Feast Points'i bağlı
  ittifak eşleşiyorsa yazar, get_apply_food teslim alır, apply_food_lst);
  submit_dishes yalnız Doing'de, döngünün `dishes_group_id` + doing günü acil
  yüzdesiyle, kişisel puan her zaman + ittifak puanı yalnız başlangıçta bağlı
  ittifak güncelse; günlük sandık mail 10205; preview yalnız Forecast'ta;
  self_rank/rank tek gerçek hesap + tek gerçek ittifak (puan>0 → sıra 1);
  bitiş-hatırlatma mailleri; `end_ts`'de settle: aktif takas iadesi, çuvallar
  (×1), ingredient'lar (`floor(adet/20)`) ve yemekler (×4) → 100095
  (10030/10156/10274 + 10203), sıra 1 ödülleri 10201/10202, `final_end_ts`
  sonrası arşiv (yeni pencereye atlanırsa `new_cycle`). Schedule estimated:
  28 gün döngü offset 19 → döngü günleri 20..26 (gün 20 Forecast, 21..26
  Doing) + 27..28 Settlement; varyant `cycle_index % 4`. Yeni test 108 PASS;
  56/56 natural test PASS (icebound guard işaretçisi kopyalandı, 133 check); smoke 2089/2089 legacy+natural (11841..11847 + 11901..11922 allowlist); test_daily 38, daily_hooks 15, new_player_start 51, furniture 41 PASS. Canlı 30101 PID 2568 (01.01.2027 16:34 local restart), state sha256 `82c96fc1790c` değişmedi, gün 2 feast_prep yok; kopyada gün 20/21 init+state+stage, çuval/tiro/submit ve END settle mailleri 10030/10203/10201 doğrulandı. Sınırlar: takvim/Forecast
  süresi/acil grup çekilişi (uid+cycle deterministik) estimated; pişirme
  zamanlaması client'ta (type kabul edilir); günlük sandık config'teki adlı
  mail 10205 ile; sıra tabloları tek hesap/ittifak; başka sahiplerin
  takas/talepleri ancak gerçek ikinci hesapla oluşur (testler fixture);
  `gift_item` ve quit mailleri kullanılmaz, ittifaktan ayrılınca iade
  doğrudan backpack'e; gerçek Android UI doğrulaması bekliyor.
- **Find Goods / FindingGame (bölüm 67, 01.01.2027):**
  `find_goods.py` + `find_goods_config.json` + `gen_find_goods_config.py`
  (208.394 bayt, sha256 `a4b0c11b9e63…`): aktivite 2967001 Dreamscape Memory
  (tip 2967, süre [259200, 600] = 3 gün + 600 sn grace) ve kardeş aktiviteler
  2968001 (ekip, 2968) + 2904008 (level pass, 2904). Config: 50 bölüm
  (101..110 .. 501..510; cost_energy 10..50, return_energy, quick_cost
  [814, x, 620287, y], file_rewards, file_experience), 20 find_stage satırı =
  5 warzone_day bandı (1/83/225/323/701) × 4 stage_id (10 bölümlük gruplar),
  485 solo find_level (+ two_levels; challenge 39/42 sn, free_prompt,
  old_item_number, new_item_number [zorluk, adet], show_rewards), 35
  find_grade (stra_progress 0..76300; 101/200103/500231/500240/7133/302660),
  52 find_map + 2706 find_map_item (53 boş satır BuildMeta item_resource_id
  30), 7 günlük görev (1319990 login → 814×50+620287×50; 1319991 ödeme, 0;
  1319992..96 finds 10/20/30/40/50), 17 rule + 6 imag rule + 9 quick_chat +
  3 preview (83/225/323), find_two_config + 5 find_two_reward, 70 hata
  err_find_goods_* 40721..40790 ve 54 proto etiketi (31 istek 20931..20962,
  23 notify 20970..20993). Read-only init: notify_find_goods_act_info ×3
  (2967001/2968001/2904008) + notify_find_goods_common (chapter 101/map 101
  seviye 1 başlamamış, enerji 20, 7 görev login=1). Tick (28 günlük döngü,
  offset 24 → döngü günleri 25..27 + 600 sn grace; warzone_day = sunucu günü)
  state oluşturur (resource 814 olarak 20 enerji), UTC gece yarısı günlük
  görevleri sıfırlar, 5 bölüm geçilince fast mode açar (estimated),
  real_end_ts'de expire eder (tamamlanmış alınmamış görevler mail 10335,
  arşiv + yeni döngü). Solo uçlar: start_chapter (enerji maliyeti;
  40723/40721/40732/40771), scene_start (bölüm havuzu + map_items zorluk
  havuzlarından hedefler, 32 hex xxx_key), time_begin (stop_ts = now +
  level_challenge_time), scene_mark (client HMAC token
  base64(hmac_sha1(xxx_key, "<item_id>&<time>")), 40776 cheat; 40729 + 2
  hatalı tık → 4 sn ceza 40728; görev 238), scene_tip (free_prompt),
  over_option (0 bırak return_energy iadesi; 1 süre dolunca canlandır),
  settle (seviye show_rewards + bölüm file_rewards experts._grant_pairs,
  file_experience, _advance_chapter → sonraki bölüm veya chapter_pass_all),
  progress_grade_reward (erişilebilir tüm kademeleri tek istekte alır),
  progress_infinite_receive (ex_point 2800), task_reward (çoklu id),
  quick_pass (fast mode + quick_cost; 40785/40786), exchange (enerji 814 → 5×
  620287 Dreambell; limit 200 fast_mode.exchange_count; 40787/40788/40771),
  quick_chat (sender push), rank_info (tek gerçek hesap: boş, self_rank -1),
  daily_score_reward 40773, update_find_goods_server_time {time}; ekip uçları
  açık hata / boş records (sahte oyuncu/oda yok); grace'ta yalnız sahne
  uçları; legacy hesaplar features_more find_goods ailesine delege. Wire
  proto start_chapter/scene_start yalnız `id` taşıdığı için sunucu state'teki
  mevcut bölüm/seviyeye düşer (TCP ile doğrulandı). Yeni test 90 check PASS;
  57/57 natural test PASS; smoke 2089/2089 legacy+natural (40721..40790
  allowlist); test_daily 38, daily_hooks 15, new_player_start 51, furniture 41
  PASS. Canlı sunucu 01.01.2027 17:08 local'de PID 13600 olarak yeniden
  başlatıldı (yedek `backups\20270101_find_goods\before_mock_state.*`); canlı
  state hash `82c96fc1790c…` değişmedi, gün 2'de `find_goods` yok. Sınır: 28
  günlük döngü/offset/bant seçimi, hedef üretimi ve fast mode açılış kuralı
  `estimated`; quick_chat kendi uid'ine yankı; 2 kişilik mod tek gerçek
  hesapla oynanamaz; ödeme görevi 1319991 tamamlanmaz; gerçek Android UI
  doğrulaması bekliyor.
- **Gourmet Rally / Thanksgiving BP (bölüm 68, 01.01.2027):**
  `thanksgiving_bp.py` + `thanksgiving_bp_config.json` + `gen_thanksgiving_bp_config.py`
  (16.697 bayt, sha256 `6d382645184c…`): aktivite 2909001 Gourmet Rally (tip 2909;
  prefab BuildMeta süre [604800, 0] = 7 gün, ikon activity_icon_2909001, takvim
  ödülü [306510, 500220, 101]). İngilizce kural metni `thanksgiving_alliancebp_desc_01`:
  "Submit dishes in [Feast Preparations] to earn this event's Points, raise your
  level, and unlock rewards. [Fine Dining] and [Gastronomic Delights] can be
  purchased to unlock their respective reward tracks... Unclaimed rewards will be
  mailed to you after the event." Config: 63 `thanksgiving_bp_reward` satırı =
  3 reward grubu × 21 seviye (eşikler 0, 3000..30000, 36000..90000; rewards01
  Ordinary Meal ücretsiz, rewards02 Fine Dining, rewards03 Gastronomic Delights;
  BuildMeta son satır varsayılanları eksik alanları doldurur), `thanksgiving_bp_gear`
  290900101 (type 2, payment 190499) + 290900102 (type 3, payment 190999),
  `thanksgiving_bp_gear_client` 3 track (ikonlar thanksgiving_icon_012..014,
  indirim 3214%/3214%/4000%), `thanksgiving_bp_group_condition` (reward_group 1
  gün 1 / city_lv 0; 2: gün 70 + city_lv 30; 3: gün 225 + city_lv 30), `mail_conf`
  10148 (mail_quit, subType 148) / 10149 (mail_bp, subType 149), hatalar
  11871..11878, protolar 15681..15683 + 15690..15692, 17 İngilizce metin.
  Runtime (CommonSpecialPassCheckCtrl/Read/Helper + SubView/Item/RankSubView
  kanıtı): read-only init `notify_thanksgiving_bp_info` 7 günlük pencerede
  (estimated: 28 gün döngü offset 19 → döngü günleri 20..26, feast_prep ile hizalı);
  tick state oluşturur (serial, integral, sunucu günü + Fırın seviyesinden
  reward_group, contributions), gün döner, `end_ts`'de expire eder; puan
  `feast_prep` `req_thanksgiving_menu_submit_dishes` `gain_p`'sinden 1:1 gelir
  (`feast_prep.SUBMIT_HOOKS`; `notify_thanksgiving_bp_integral_update` + audit
  `thanksgiving_bp_integral`); `req_thanksgiving_bp_get_reward` (11871 / 11877 /
  11874 / 11873; ücretsiz track her zaman, paid track'ler yalnız privilege ile;
  `receive_type [{k,v}]`; ledger `thanksgiving_bp_reward`),
  `req_thanksgiving_bp_get_all_reward` (`rewards` + `received_mark`; erişilebilir
  tüm açık track seviyelerini tek kez alır), `req_thanksgiving_bp_alliance_member_rank`
  (ittifaksız 11878; yalnız gerçek üye katkıları {uid, data{integral, time}});
  expiry'de alınmamış kazanılmış açık track ödülleri mail 10149 (Gourmet Rally
  Reward Reissuance metinleri) + `notify_new_mail_syn` + history + audit
  `thanksgiving_bp_expire`; legacy hesaplar thanksgiving ailesine delege. Yeni test
  53 check PASS; 58/58 natural test PASS (`feast_prep` 108 PASS); smoke 2089/2089
  legacy+natural (11871..11878 allowlist); test_daily 38, daily_hooks 15,
  new_player_start 51, furniture 41 PASS. Canlı sunucu 01.01.2027 17:33 local'de
  PID 17100 olarak yeniden başlatıldı (yedek `backups\20270101_gourmet_rally\before_mock_state.*`);
  canlı state hash `82c96fc1790c…` değişmedi, gün 2'de `thanksgiving_bp` yok; state
  kopyasında döngü günü 21 simülasyonu: read-only init 1 push, tick state, 3 yemek
  submit → +30 puan + integral push, stage 1 → 100092×2, stage 2 → 11877, ittifaksız
  rank → 11878, expiry mail 10149 100092×5. Sınır: 28 günlük döngü/offset/pencere
  hizalaması `estimated`; ücretli track'ler (Fine Dining 190499, Gastronomic
  Delights 190999) ödeme sağlayıcısı olmadığından doğal oyunda satın alınamaz
  (`privilege_mark` yalnız track 1, `notify_thanksgiving_bp_purchase` gönderilmez;
  paid yol fixture ile test); `mail_quit` 10148 doğal akışta kullanılmaz; 3/30 eşya
  adı biçimlendirilmiş anahtar; gerçek Android UI doğrulaması bekliyor.
- **Sign-in & Earn It / Epic-7 Pass (bölüm 69, 01.01.2027):**
  `fourteen_sign.py` + `fourteen_sign_config.json` + `gen_fourteen_sign_config.py`
  (6.219 bayt, sha256 `c680c74acc98…`): FourteenSign (ActivityType/Id 3;
  activity_prefab dizi girdisi 3, ad `14day_sign_in_ui_01` = **"Sign-in & Earn
  It"**, ikon activity_icon_3; systemconfig.fourteen_sign day_count 7, mail_id
  10024, fourteen_sign_receive_all 3). `fourteenday_config` 3 server_index
  varyantı: 5004001 varsayılan; 5004002 Stove 30 + OpenServerDay 70; 5004003
  Stove 30 + BattleFieldDay 701 (koşul çiftleri LockConditionDefine: 1 Stove,
  10 OpenServerDay, 11 BattleFieldDay; payment_id 190099, stamp
  5226%/7111%/7616%). `fourteenday_sign_in` 21 satır = 3 × 7 gün (reward_1
  ücretsiz track, reward_2 Epic-7 Pass ücretli track; BuildMeta son satır
  varsayılanları eksik alanları doldurur — ör. gün 6 ücretsiz 200302×1, gün 4
  pass 500200×5+500210×5). Mail 10024 (subType 24, 14 gün, "[Sign-in & Earn It]
  Event Reward" + mail_text_012), hatalar 7501..7507 `err_14day_*`, protolar
  9701/9702 + notify 9731/9732. Runtime: 28 günlük döngü hesap açılış UTC gece
  yarısına çapalı, offset 16 → döngü günleri 17..28 (12 gün, estimated; gün
  1/2/4/5/7/8/15/16 init-push fixture'larını korur); read-only init
  `notify_fourteen_sign_info`; tick state oluşturur (server_index Fırın
  seviyesi + sunucu gününden; ilk gün otomatik giriş sign_days 1); her yeni UTC
  gününde bir giriş (sign_days max 7, kaçan günler geri yüklenmez,
  `fourteen_sign_daily` audit + info push); `end_ts` expiry'de alınmamış
  kazanılmış ödüller (ücretsiz + satın alındıysa paid) mail 10024 +
  `notify_new_mail_syn` + history + audit `fourteen_sign_expire` ile postalanır,
  sonraki çevrimde yeni serial. `req_fourteen_sign_get_reward {day}`: 7501 not
  open, 7504 conf_not_exist, 7502 exceed_sign_day (day > sign_days), 7503
  already_get, 7506 empty_reward; ücretsiz reward_1 ve `has_pay` ise reward_2
  verilir, ledger `fourteen_sign_reward`, audit. `req_fourteen_sign_get_all_reward`
  en az `fourteen_sign_receive_all` (3) açık gün varsa hepsini tek istekte alır
  (yoksa 7505 reward_count_not_enough; 0 ise 7506), birleştirilmiş `rewards`
  döner. Epic-7 Pass satın alımı iç `apply_purchase()` callback'i (payment_id
  190099): `has_pay=true`, `notify_fourteen_purchase {}` push, audit; ödeme
  sağlayıcısı olmadığından doğal oyunda tetiklenmez (paid track fixture ile
  test). Yeni test 57 check PASS; 59/59 natural test PASS; smoke 2089/2089
  legacy+natural (7501..7507 allowlist); test_daily 38, daily_hooks 15,
  new_player_start 51, furniture 41, garden_activity 34, event_calendar 14,
  alliance_core 79, capital_war 108 PASS. Canlı sunucu 01.01.2027 17:52
  local'de PID 15748 olarak yeniden başlatıldı (yedek
  `backups\20270101_sign_in_earn_it\before_mock_state.*`); canlı state hash
  `82c96fc1790c…` değişmedi, gün 2'de (çevrim günü 2 → pencere dışı)
  `fourteen_sign` yok; state kopyasında çevrim günü 17 simülasyonu: read-only
  init 1 push, tick state (sign_days 1, server_index 5004001), gün 18 girişi,
  get_all 7505, gün 1/2 claim'leri, purchase fixture push'u, gün 1 paid claim
  ve expiry mail 10024. Sınır: çizelge/günlük giriş penceresi `estimated`;
  Epic-7 Pass satın alınamaz (`has_pay` doğal oyunda false,
  `notify_fourteen_purchase` yalnız fixture ile), 7505/7506 ayrımı UI eşiğinden
  `estimated`; 2/21 eşya adı biçimlendirilmiş anahtar; gerçek Android UI
  doğrulaması bekliyor.
- **Home & Beyond / Home & Beyond Epic Pass (bölüm 70, 01.01.2027):**
  `twentyone_sign.py` + `twentyone_sign_config.json` + `gen_twentyone_sign_config.py`
  (6.610 bayt, sha256 `8a8df52e…`): TwentyoneSign (ActivityType/Id 14;
  activity_prefab girdisi 14, ad `twentyone_signin_ui_01` = **"Home & Beyond"**,
  slogan "Log in daily and fight alongside your heroes!", ikon activity_icon_14,
  banner activity_banner_14, func_des 330; systemconfig.twentyone_sign
  server_open_day 8, day_count 21, day_duration 30, twentyone_sign_unlock 6,
  mail_id 10139, fourteen_sign_receive_all 3; systemconfig.activity
  .function_open_conditon [1, 6] = Stove 6). Tek server_index 4002721
  (`twentyone_config`: payment_id 190499, stamp ["1","4500%"], paid_rewards
  yok). `twentyone_signin` 21 satır (400272101..400272121 = server_index*100+gün;
  reward_1 ücretsiz, reward_2 Epic Pass; BuildMeta varsayılanları type_1/type_2 1,
  server_index 4002721, reward_1 [500029,10], reward_2 [500027,10,101,100]).
  Gün 1/4/7 ücretsiz `reward_1` **hero kartı**: 50028 Jasser / 50027 Seo-yoon /
  50029 Lumak Bokan (IDSection 50000..51999 → IDType.Hero; dublör client
  `recruit_return` = [shard, 10] → 500028/500027/500029); pass track shard +
  101 Gems + 306501 Action Emote: Tears + 500201/500211 manual + 500220 hero
  shard verir. Mail 10139 (life 2592000 = 30 gün, subType 139, "[Home & Beyond]
  Event Rewards" + mail_03 metni), hatalar 11501..11507 `err_21day_*`, protolar
  req_sign_21day_get_reward 15301 / req_sign_21day_get_all_reward 15302 +
  notify_sign_21day_info 15311 / notify_sign_21day_purchase 15312 + cheat
  req_cheat_unlock_sign_21day 14005, 11 eşya. Runtime: tek seferlik pencere
  (estimated) sunucu açılış gününe çapalı (hesap `created` UTC gece yarısı =
  gün 1 00:00): `start_ts` = anchor + 7 gün (sunucu günü 8 00:00 UTC), `end_ts`
  = start_ts + 30 gün (client GetEndTs formülü), Fırın ≥ 6 kilidi
  (`twentyone_sign_unlock`). Read-only init `notify_sign_21day_info` (start_ts
  dahil); tick state oluşturur ve gün 1 otomatik giriş yapar, her yeni UTC
  gününde bir kez +1 (sign_days max 21, kaçan günler geri yüklenmez, info push
  + `twentyone_sign_daily` audit); `end_ts` expiry'de alınmamış kazanılmış
  ödüller (ücretsiz + has_pay ise paid) mail 10139 + `notify_new_mail_syn` +
  history + `twentyone_sign_expire` audit ile postalanır, yeniden açılmaz.
  `req_sign_21day_get_reward {day}`: 11501 not open, 11504 conf_not_exist,
  11502 exceed_sign_day, 11503 already_get, 11506 empty_reward; ücretsiz
  reward_1 ve `has_pay` ise reward_2 verilir; hero kartı eksikse hero açar
  (`notify_hero_update`, lev 1 star 0 6 skill), sahipse `recruit_return`
  shard'ına dönüşür; ledger `twentyone_sign_reward`, audit.
  `req_sign_21day_get_all_reward` en az 3 açık gün varsa hepsini tek istekte alır
  (yoksa 11505 reward_count_not_enough; 0 ise 11506), birleştirilmiş `rewards`
  döner. Epic Pass satın alımı iç `apply_purchase()` callback'i (payment_id
  190499): `has_pay=true`, `notify_sign_21day_purchase {}` push, audit; ödeme
  sağlayıcısı olmadığından doğal oyunda tetiklenmez (fixture ile test).
  `hero_recruit.grant_hero_card` ortak helper'ı + `features.h_mail_receive` hero
  kartı desteği (mail 10139 hero kartı hero'yu açar veya shard'a dönüşür).
  Natural `req_cheat_unlock_sign_21day` → 3503; legacy non-natural hesaplar eski
  handler'lara delege eder. Yeni test 60 check PASS; 60/60 natural test PASS;
  smoke 2089/2089 legacy+natural (11501..11507 allowlist); test_daily 38,
  daily_hooks 15, new_player_start 51, furniture 41, garden_activity 34,
  event_calendar 14, alliance_core 79, capital_war 108, heroes 30,
  hero_skills 36 PASS. Canlı sunucu 01.01.2027 18:23 local'de PID 3632 olarak
  yeniden başlatıldı (yedek `backups\20270101_home_beyond\before_mock_state.*`);
  canlı state hash `82c96fc1790c…` değişmedi, sunucu günü 2 (pencere
  2027-01-07 00:00 UTC → 2027-02-06 00:00 UTC) `twentyone_sign` yok; state
  kopyasında sunucu günü 8 simülasyonu: read-only init 1 push, tick state
  (sign_days 1, server_index 4002721, start_ts 1799280000), gün 9 girişi,
  get_all 11505, gün 1 ücretsiz hero 50028 + notify_hero_update, gün 2 ücretsiz
  500028×10, gün 3 11502, gün 12 get_all gün 3-5 (500028×10 + hero 50027 +
  500027×10), purchase fixture push'u, gün 1 paid-only claim ve expiry mail
  10139. Sınır: çizelge (sunucu günü 8 + 30 gün, Fırın 6 kilidi) `estimated`;
  Epic Pass satın alınamaz (`has_pay` doğal oyunda false,
  `notify_sign_21day_purchase` yalnız fixture ile), 11505/11506 ayrımı
  receive_all (3) eşiğinden `estimated`; dublör hero kartı client
  `recruit_return` ile dönüşür; `err_21day_sign_11507` client lang'de metinsiz;
  gerçek Android UI doğrulaması bekliyor.
- **Thanksgiving Feast / Alliance Feast (bölüm 71, 01.01.2027):**
  `thanksgiving_feast.py` + `thanksgiving_feast_config.json` +
  `gen_thanksgiving_feast_config.py` (62.308 bayt, sha256 `057ef32b…`):
  activity_type 2908, 4 varyant 2908001..2908004 (Harvest Festival / Children /
  Anniversary / Music Festival; activity_prefab, süre `[86400,86400]`, slogan
  `thanksgiving_heast_ui_71`); `thanksgiving_feast_config` sustain_time 3600;
  `thanksgiving_feast` board_march_limit 6; `thanksgiving_feast_build` 12 mekân
  (tier 1 **Banquet Pavilion** bid 9/12/20/23 rank 4-10 map_obj 42, tier 2
  **Celebration Square** 10/13/21/24 rank 2-3 map_obj 43, tier 3
  **Feastmaster's Hall** 11/14/22/25 rank 1 map_obj 44; alliance_building_conf
  limit_group 5 `unlock_condition [72, activity, rank_lo, rank_hi]`, ücretsiz);
  `thanksgiving_feast_gift` 16 grup × 4 hediye (OpenServerDayRange/
  BattleFieldDayRange bantları; BuildMeta varsayılanı 2908004 [24,449,99999]);
  `thanksgiving_feast_gift_board` 72 Extra Course paketi (payment_id
  110499..119999, purchase_num 5, board [id, count]); `thanksgiving_feast_board`
  36 tahta (1..27 + 30..38: Rustic/Classic/Elegant/Lavish Table, kalite 1..4,
  drop 800937..800940, luck_reward); `thanksgiving_feast_system_board` 37 tur
  (send_time 1..3600 sn, build başına [board,count]); drop 800937..800940
  ağırlıklı (toplam 10000); mail_conf + mail_content_2000000/4000000: tip 20
  subType 111/112/144/145 (+130/131/132/137) başlama/rezerv/değişim/otomatik
  (20111/20112/20144/20145), tip 40 subType 32 masa ödülü (40032, "<Board> Dining
  Gift!"), subType 33 Extra Course ödülü (40033); hatalar 11931..11938, 7 istek
  15701..15707 + 6 notify 15711..15716 + `req_world_search_table` 5635 +
  `req_world_march` 5701 tip 1001 to_a_banquet. Runtime (estimated 28 gün döngü
  offset 25; stage_ts gün 26 00:00 önizleme, gün 27 00:00 açılış, gün 28 00:00
  sergileme, gün 28 06:00 bitiş; varyant = cycle_index % 4, menü
  2906001..2906004 eşleşir): read-only init `notify_thanksgiving_feast_init` (doğru
  ad `notify_thanksgiving_feast_init`); tick state; uygunluk feast_prep settled
  menüden (alliance_integral>0, aynı ittifak → sıra 1 → tier 3); çadır mevcut
  `req_alliance_building_add` ile (limit_group 5 ön kontrolü: aşama, R4+,
  tier, tek çadır), `req_alliance_building_remove` yalnız açılış/rezerv
  öncesi (bitişte otomatik kaldırma); `req_thanksgiving_feast_open` anında başlatır,
  `req_thanksgiving_feast_reserve` `time <= stage_ts[3]-1` rezerve eder/değiştirir;
  rezervesiz uygun çadır **23:59:00**'da (stage_ts[3]-60) otomatik başlar; süre
  3600 sn; `system_board` turları çadır build'ine göre sistem masaları üretir
  (uid 0, over_time feast sonu) + `notify_world_mapobj_update` +
  `notify_thanksgiving_table_tink`; `req_world_march` tip 1001 (askersiz,
  5 sn yol + 3 sn yemek, limit 6, masa başına 1 sefer) varışta masayı satiated
  yapar, drop yuvarlar, **40032** (sistem masası) / **40033** (Extra Course,
  host pname) maili postalar, kayıt + unread_record + audit; `apply_gift_purchase`
  iç ödeme callback'i Extra Course masaları (24 saat) ekler, `gift_buy` +
  `add_table` push eder (ödeme sağlayıcısı yok → doğal oyunda tetiklenmez,
  fixture ile test); search/list/tables/table_satiated_info/player_records/
  self_rank gerçek state'ten; dünya haritası `map_alliance_feast` (42/43/44) +
  `map_dinner_table` (45) `make_world_map_objs` içinde. Yeni test 87 check PASS;
  61/61 natural test PASS; smoke 2089/2089 legacy+natural (11931..11938
  allowlist); test_alliance_buildings 45, test_alliance_core 79, test_daily 38,
  daily_hooks 15, new_player_start 51, furniture 41, event_calendar 14,
  main_module_import 5, live_stage2/3/4 OK, heroes 30, hero_skills 36,
  science_march 8 PASS. Canlı sunucu 01.01.2027 19:05 local'de PID 6560 olarak
  yeniden başlatıldı (yedek `backups\20270101_thanksgiving_feast\before_mock_state.*`);
  canlı state sha `98efa456b84a…` değişmedi (sunucu günü 2, Fırın 11, ittifak
  yok, `thanksgiving_feast` yok); sonraki pencere 2027-01-25 00:00 UTC önizleme
  → 2027-01-26 00:00 açılış → 2027-01-27 00:00 sergileme → 2027-01-27 06:00
  bitiş; state kopyasında önizleme simülasyonu: read-only init 1 push, tick
  state (can_join false), open/reserve 3503 (ittifak yok), self_rank -1,
  list/tables boş, map objesi yok. Sınır: çizelge/aşama süreleri, masa halka
  konumları ve sistem masası paketlenme süresi `estimated`; tek gerçek ittifak
  → list yalnız kendi ittifakı sıra 1 (üst-10 uygunluğu settled menüden, tier
  1-2 config'te mevcut); Extra Course paketleri satın alınamaz (ödeme yok),
  gift_buy/add_table/Extra Course yolları `apply_gift_purchase` fixture'ı ile
  doğrulandı; masa süresi `over_time` + harita yenilemesine bağlı
  (`map_dinner_table` için client proto'sunda delete anahtarı yok); `luck_reward`
  yalnız client görsel kontrolü; gerçek Android cihazda mail/UI doğrulaması
  bekliyor.

- **Tüm etkinlikler açık operatör modu + PC/Nox hosts (bölüm 72, 01.01.2027):**
  `tools/event_force.py` + `data["all_events_open"]` / `events_force_base_ts`
  bayrağı; 14 çizelge + 22 döngü/uygunluk modülü (36) gerçek config/handler/state
  ile aynı anda açılır (flag yokken doğal takvim değişmez). Canlı init 61 -> 122
  push (tümü S2C şemasına uygun); `test_natural_all_events_open.py` 22 check,
  **62/62 natural test**, smoke 2089/2089 legacy+natural PASS. PC hosts ve Nox
  guest hosts 6 Whiteout alan adı -> 127.0.0.1; Nox'ta `adb reverse` 30101 ve
  30443, iptables 443 -> 30443, sistem CA `14c2ab61.0`, host `mock_cdn.py` 30443
  (PID 10440), canlı oyun sunucusu PID 15496; Nox'tan version-info HTTPS ve
  30101 TCP bağlantısı doğrulandı. Sınırlar: operatör vitrin modu; ittifak
  aksiyonları gerçek ittifak ister, ödeme sağlayıcısı yok, Nox remount/iptables/
  reverse reboot'ta sıfırlanabilir; Nox'ta gerçek login/UI doğrulaması kullanıcı
  girişiyle yapılacak.

- **Puzzle event-ready üreticileri (bölüm 73, 01.01.2027):** 35 event-ready
  görev tipinden gerçek modül/state karşılığı olan 9 tip (109 görev) hook'lara
  bağlandı: pets aktif beceri (259), truck escort ödül alımı (178), Frostfire
  Orichalcum toplama/bank (220), Fort War savaş simülasyonu (227), Arsenal
  League sezon kaydı (255), Arsenal personal points (256), match/champion stake
  (265), Alliance Showdown final turu galibiyeti (225), Capital War başkanlık
  geçişi (221). `puzzle_config` kapsamı: 518 canlı (409+109), 242 event-ready
  (26 tip), 84 unsupported (217/246/257/258); `wired_producers` kanıt haritası.
  `test_natural_puzzle_producers.py` 16 check, `test_natural_puzzle.py` 208,
  **63/63 natural test**, smoke 2089/2089 legacy+natural PASS. Canlı sunucu
  PID 8116 (CDN 10440), state sha256 `5E3739E6…` deploy'da değişmedi. Sınır:
  kalan 26 event-ready tipin gerçek olay modülü yok (uydurma ilerleme yok);
  Supreme President office 14 event-ready kalır; doğal puzzle kilidi
  (Fırın 10 + sunucu günü 10) korunur.
