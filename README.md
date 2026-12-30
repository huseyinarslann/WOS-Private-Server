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
  Radar/Lighthouse, VIP, evcil hayvanlar, uzmanlar, arena.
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
- **Arena SLG (expedition arena):** Client `arena_slg_system_config[1].open_limit = [11, 64]`
  → `BattleFieldDay` (UTC tabanlı sunucu açılış günü) >= 64. Doğal hesapta kapı öncesi
  `notify_arena_slg_init` kapalı gelir (`arena_type=1`, sıfır base), 12 `req_arena_slg_*`
  3503 döner, state/audit oluşmaz; gün 64'te `arena_type=3` ile açılır (online geçişte tek
  `notify_arena_info_update` + `notify_arena_slg_init`). 141 gerçek robot config'i (5 fight
  kademesi), 3 front + 2 back eşleştirme, formation doğrulaması (recruited hero + idle asker
  + `troop_limit=500`), sıfır toplamlı ELO (K=20), `arena_explore_award` ödülleri, 5 ücretsiz
  + 100..800 elmasla challenge, 3 ücretsiz + 5..50 elmasla refresh (2s aralık), günlük ödül
  (5 challenge → `[109,100]+[560000,1]`), rank/rapor/battle_report, ledger/audit/restart
  kalıcılığı. Haftalık sezon settlement ve cross-server (`arena_type=4`) henüz yoktur.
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
- **Crystal bilimleri (Firecrystal/Spar + Refine Science) — araştırma aşaması:**
  Modül 37 (Fırın 35 + gün 225, T11) ve modül 45 (Fırın 35 + gün 701, T12) client
  config'leri çıkarıldı: 30 + 69 teknoloji, 264 + 1662 seviye, ortak
  `FirecrystalScience` (tip 8) kuyruğu, 8 `req_spar_science_*` / `req_refine_science_*`
  ucu, elmas/item hızlandırma ve %50 durdurma iadesi kuralları. Bu klasörde yalnız
  config üretici taslağı (`tools/gen_refine_science_config.py`) bulunur; çalışma
  zamanı modülü (`tools/refine_science.py`) henüz eklenmediği için doğal hesapta bu
  uçlar 3503 döner (legacy fixture eski genel davranışı korur). Ayrıntı ve yol haritası:
  `PROJECT_STATUS.md` bölüm 22.
- **Raporlar:** `PROJECT_STATUS.md` (tamamlanan/kalan işler, testler, riskler) ve
  `docs/DURUM_RAPORU.md` (analiz + durum raporu) depoda tutulur.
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
│  ├─ *_config.json / build_levels.json / hero_skills.json / mock_guides.json /
│  │  shop_catalog.json / hero_recruit_data.json / troops_config.json
│  ├─ gen_refine_science_config.py  # (taslak) crystal bilimleri config üreticisi
│  └─ (çalışma zamanında oluşur) mock_state.json, mock_state.db, backups_auto/
├─ research/
│  ├─ game_proto_game_proto_c2s.txt # İstemci -> sunucu sproto şeması
│  ├─ game_proto_game_proto_s2c.txt # Sunucu -> istemci sproto şeması
│  └─ endpoints_catalog.json        # Uç nokta kataloğu (genel işleyiciler)
├─ docs/
│  └─ DURUM_RAPORU.md               # Analiz ve durum raporu
├─ PROJECT_STATUS.md                # Tamamlanan/kalan işler, testler, yol haritası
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
