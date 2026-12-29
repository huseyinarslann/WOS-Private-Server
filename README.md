# Whiteout Survival Mock Server (1.35.46)

Whiteout Survival **1.35.46** istemcisinin konuştuğu TCP/sproto protokolünü taklit eden,
tek dosyayla çalışan bağımsız bir **mock (özel) oyun sunucusu**. Gerçek mobil istemci
bu sunucuya bağlanıp giriş yapabilir; şehir, kahramanlar, arena, dünya haritası,
ittifak, posta, evcil hayvanlar ve etkinlikler gibi tüm ana sistemler sahte verilerle
çalışır.

> **Not:** Bu proje resmi değildir; Century Games ile hiçbir bağlantısı yoktur.
> Eğitim, araştırma ve kişisel test amaçlıdır. Ayrıntılar için en alttaki
> [Yasal Uyarı](#yasal-uyarı) bölümüne bakın.

---

## Özellikler

- **Gerçek protokol:** TCP üzerinden 2 baytlık uzunluk öneki + sproto paketleme,
  XOR (tip 1) ve RC4 (tip 2) şifreleme, `loginauth` ile oturum anahtarı.
- **Kalıcı durum:** Tüm oyuncu/dünya verisi tek bir JSON dosyasında (`mock_state.json`)
  saklanır; sunucu kapatılıp açıldığında ilerleme kaybolmaz.
- **Şehir:** fırın, binalar, üretim, mutfak, araştırma, kuyruklar, hızlandırma,
  tadilat/nesne kullanımı.
- **Kahramanlar:** çağırma, seviye, yıldız, yetenek, arama; 74 kahramanın tamamı
  desteklenir.
- **Ordu:** T1–T12 asker eğitimi, yükseltme, terhis, hastane, hazır birlikler.
- **Dünya haritası:** kaynak toplama, yabani hayvan avı, şehir/kale saldırıları,
  gözetleme, yürüyüş (march) yaşam döngüsü, ışınlanma, Sunfire Kalesi savaşı.
- **Arena:** rakip yenileme, savaş verisi (`battle_data`), raporlar, sıralama ve
  günlük ödül.
- **İttifak:** kurma/katılma, yardım, bilim bağışı, tesisler, sandıklar, tuzak.
- **Diğer:** VIP, evcil hayvanlar, uzmanlar, ekipman (kahraman + şef), posta,
  sohbet, arkadaşlar, liderlik tabloları, görevler, giriş ödülleri, etkinlik
  uç noktaları, mağaza, öneri kutusu, online ödül, kalkan vb.
- **Bağımlılık yok:** Yalnızca Python standart kütüphanesi.

---

## Gereksinimler

| Gereksinim | Açıklama |
|---|---|
| **Python 3.10+** | 3.12 ile test edilmiştir. Ek `pip` paketi **gerekmez** (tamamı standart kütüphane). |
| **Sunucu dosyaları** | Bu klasördeki `.py` dosyaları + `data/` klasörü aynı düzenle korunmalıdır. |
| **Ağ** | İstemci (telefon/emülatör) bu sunucuya TCP ile ulaşabilmelidir (aynı Wi-Fi ağı veya port yönlendirme). |
| **İstemci yönlendirmesi** | Orijinal oyun istemcisinin bu sunucuya yönlendirilmesi gerekir (aşağıya bakın). İstemci tarafı bu depoya dahil değildir. |

Windows Güvenlik Duvarı ilk çalıştırmada Python için bağlantı izni sorarsa **İzin Ver**'e basın.

---

## Kurulum ve Çalıştırma

Kurulum adımı yoktur; klasörü indirip çalıştırmak yeterlidir.

### Windows

```bat
start.bat
```

veya doğrudan:

```powershell
python mock_server.py --host 0.0.0.0 --port 30101
```

### Linux / macOS

```bash
chmod +x start.sh
./start.sh
```

veya doğrudan:

```bash
python3 mock_server.py --host 0.0.0.0 --port 30101
```

Başarılı başlatta konsolda şu satır görünür:

```
[server] listening on 0.0.0.0:30101 crypt=mirror
```

- `--host 0.0.0.0` → telefonunuzun/başka cihazın bağlanabilmesi için tüm ağ arayüzlerini dinler.
  Yalnızca aynı bilgisayardan test edecekseniz varsayılan `127.0.0.1` yeterlidir.
- `--port 30101` → kullandığınız yönlendirme kuralıyla aynı port olmalıdır
  (varsayılan port belirtilmezse `19401`'dir).

### Komut Satırı Seçenekleri

| Seçenek | Varsayılan | Açıklama |
|---|---|---|
| `--host` | `127.0.0.1` | Dinlenecek ağ arayüzü. Telefondan bağlanmak için `0.0.0.0`. |
| `--port` | `19401` | TCP portu. |
| `--crypt` | `mirror` | Sunucu yanıt/ push şifrelemesi: `mirror` (isteğin şifrelemesini aynen uygula), `plain` (şifresiz), `xor`, `rc4`. |
| `--state` | `mock_state.json` | Kalıcı durum dosyası yolu. Boş bırakılırsa yalnızca bellekte çalışır. |
| `--fresh-state` | kapalı | Başlamadan önce mevcut durum dosyasını siler (sıfırdan başlangıç). |
| `--secret-key` | `WOS_MOCK_SECRET!` | `loginauth` yanıtında istemciye verilen oturum anahtarı (metin veya hex). |
| `--init-delay` | `0.35` | Giriş push'ları gönderildikten sonra `req_loaddata` yanıtından önce beklenecek saniye. |
| `--no-init-pushes` | kapalı | Giriş push'larını göndermez (eski davranış; yalnızca test için). |
| `--no-push-base-info` | kapalı | `req_loaddata` sonrası `notify_base_info` push'unu kapatır. |

### Ortam Değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `WOS_STATE` | `mock_state.json` | `--state` verilmezse kullanılacak durum dosyası. |
| `WOS_SOLDIER_INIT` | `1` | `0` yapılırsa girişte asker/kışla başlangıç push'ları gönderilmez. |
| `WOS_BUILD_TIME_SCALE` | `0.01` | İnşa/araştırma sürelerini gerçek config süresine uygulanan oran (tek oyunculu hız). |
| `WOS_BUILD_TIME_CAP` | `300` | İnşa/araştırma için üst süre sınırı (saniye). |

Örnek (PowerShell):

```powershell
$env:WOS_BUILD_TIME_SCALE = "0.001"
python mock_server.py --host 0.0.0.0 --port 30101
```

---

## Dosya Yapısı

```
whiteout-survival-mock-server/
├─ mock_server.py            # Ana sunucu: TCP dinleyici, protokol, giriş push'ları, CLI
├─ pysproto.py               # Sproto paketleyici/çözücü + XOR/RC4 yardımcıları
├─ game_state.py             # Kalıcı oyun durumu (mock_state.json)
├─ live_state.py             # Durum yardımcıları: bina/kahraman/asker/pet/ittifak push'ları
├─ features.py               # Şehir, araştırma, kahraman, ordu, ittifak, posta vb. işleyiciler
├─ features_more.py          # Kalan olay/ödül aileleri için durumlu genel işleyiciler
├─ features_live.py          # Kuyruklar, dünya haritası, yürüyüşler, arena, mağaza, Sunfire
├─ features_gameplay.py      # Işınlanma, online ödül, pet, şef ekipmanı, öneri kutusu, eşya kullanımı
├─ features_war.py           # Savaş/etkinlik durumlu işleyiciler (SvS, kuşatma, turnuva vb.)
├─ data/
│  ├─ game_proto_game_proto_c2s.txt  # İstemci → sunucu protokol şeması
│  ├─ game_proto_game_proto_s2c.txt  # Sunucu → istemci protokol şeması
│  ├─ endpoints_catalog.json         # Uç nokta kataloğu (genel işleyici kaydı için)
│  ├─ mock_guides.json               # Eğitim/guide adımları (tamamlanmış olarak işaretlenir)
│  ├─ build_levels.json              # Bina seviye/ güç/ süre tablosu
│  ├─ hero_recruit_data.json         # Kahraman çağırma havuzu
│  ├─ hero_skills.json               # Kahraman savaş yeteneği eşlemesi
│  └─ shop_catalog.json              # Mağaza ürün kataloğu
├─ start.bat                 # Windows başlatıcı
├─ start.sh                  # Linux/macOS başlatıcı
├─ requirements.txt          # (Boş) harici bağımlılık yok
├─ .gitignore
└─ README.md
```

Çalışma sırasında yanına `mock_state.json` (oyuncu verisi) ve `__pycache__/` oluşur;
`.gitignore` bunları dışlar.

---

## Oyun İstemcisini Yönlendirme

Bu sunucu, resmi sunucu adresine giden bağlantının **kendi bilgisayarınıza**
yönlendirilmesiyle çalışır. Orijinal istemci hedef adresi kendi içinde belirlediği için
cihaz tarafında basit bir TCP yönlendirmesi (NAT) yeterlidir:

1. Telefon ve bilgisayar aynı Wi-Fi ağında olsun.
2. Bilgisayarın yerel IP'sini öğrenin (ör. `192.168.1.107`).
3. Sunucuyu tüm arayüzlerde, yönlendirdiğiniz portla başlatın:
   `python mock_server.py --host 0.0.0.0 --port 30101`
4. İstemcinin ilgili portunu bilgisayarınıza yönlendirin. Root'lu Android cihazda
   kullanılan örnek (cihazın kendi NAT tablosunda çalıştırılır):

   ```sh
   iptables -t nat -A OUTPUT -p tcp --dport 30101 -j DNAT --to-destination 192.168.1.107:30101
   ```

   (Windows/emülatör kullanıyorsanız aynı işi port proxy veya sanal ağ ayarlarıyla yapabilirsiniz.)

5. Oyunu açın; bağlantı bilgisayarınızdaki sunucuya düşecektir. Sunucu konsolunda
   `accepted ...`, `loginauth ...`, `RESPONSE req_loaddata ...` satırlarını görmelisiniz.

> Oyun güncellemesi (sürüm değişikliği) protokol şemasını değiştirebilir; bu sunucu
> **1.35.46** istemcisi için hazırlanmıştır.

---

## Durum (State) Yönetimi

- Tüm ilerleme `mock_state.json` dosyasındadır (ilk istekte/ kayıtta otomatik oluşur).
- Sıfırdan başlamak için sunucuyu durdurup dosyayı silin veya `--fresh-state` kullanın.
- Farklı bir durum dosyasıyla çalışmak için: `--state C:\yol\durum.json`
- Dosya JSON'dur; sunucu kapalıyken elle düzenlenebilir (para, bina seviyesi, nesne vb.).
- Varsayılan başlangıç: fırın 22 ve dengeli bir orta seviye köy, 50M kaynak, 999K elmas,
  açılmış/ dolu kahraman ve ittifak verileri.

---

## Protokol Özeti (teknik)

```
TCP akışı : [2 bayt büyük-endian uzunluk][paket]
paket     : sproto_pack( başlık || gövde )
başlık    : sproto "package" yapısı
            { type: protokol etiketi (istek/push),
              session: oturum no (istek/yanıt),
              ud: { crypt_method: 1|2 } (isteğe bağlı) }
gövde     : ilgili protokolün request/response yapısı; ud.crypt_method varsa şifreli
```

- `loginauth` yanıtındaki `secret_key` hem XOR hem RC4 için anahtardır.
- İstemci, `MsgMethod` tablosundaki 48 isteği XOR (tip 1) ile şifreler; diğerleri düz metindir.
- Sunucu `--crypt mirror` ile isteğin şifrelemesini yanıt/push'lara uygular; `plain`,
  `xor` veya `rc4` ile sabit bir yöntem seçilebilir.
- Protokol tanımları `data/game_proto_game_proto_c2s.txt` ve `s2c.txt` dosyalarındadır.

---

## Sorun Giderme

| Belirti | Çözüm |
|---|---|
| `Address already in use` / port dolu | Aynı portu kullanan süreci kapatın veya `--port` ile başka port seçin. |
| Telefondan bağlanmıyor | `--host 0.0.0.0` kullandığınızdan, güvenlik duvarının izin verdiğinden ve cihazların aynı ağda olduğundan emin olun. |
| Giriş yapılıyor ama ekran boş kalıyor | `data/` klasörünün `.py` dosyalarıyla aynı dizinde olduğundan emin olun; konsol çıktısında eksik dosya hatası olup olmadığına bakın. |
| İlerleme kaydedilmiyor | `--state` yolunun yazılabilir olduğundan emin olun; klasör `mock_state.json` yazma iznine sahip olmalı. |
| Bozuk denemeden sonra temiz başlangıç | Sunucuyu durdurup `mock_state.json` dosyasını silin ya da `--fresh-state` ile başlatın. |

---

## Yasal Uyarı

- Bu proje **resmi değildir**; Century Games veya herhangi bir iştirakiyle bağlantılı
  değildir, onlar tarafından onaylanmamıştır.
- Tüm oyun isimleri, protokol şemaları ve ilgili veriler hak sahiplerine aittir.
- Depodaki kod ve veriler yalnızca **eğitim, güvenlik araştırması ve kişisel test**
  amacıyla sunulmuştur. Ticari kullanım veya çevrim içi hizmetlerde kötüye kullanım
  amaçlanmamıştır.
- Kullanımdan doğabilecek sorumluluk kullanıcıya aittir.
