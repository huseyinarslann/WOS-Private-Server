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
- Son eklenen gerçek modüller: Hastane 331 + savaş yaralanması, Hero Training Camp F13,
  Pet F18+gün 25, Hero gear doğal kaynağı (`arena_explore_award 800038` →
  `equipment.common_gear`), Crystal bilimleri (`refine_science.py`: Firecrystal/Spar 37 +
  Refine Science 45, 8 uç, ortak kuyruk, test 51).
- Canlı 30101 sunucusu 31.12.2026 02:51'de kullanıcı isteğiyle kapatıldı; state
  dosyalarına dokunulmadı.
- Açık ana başlıklar: 100082/100083 doğal gelir kaynağı, T11/T12 kışla eğitim kapısı,
  Android 1 GB resmi CDN ek içerik indirmesi ve cihaz üzerinde doğal Fırın 1 E2E,
  kalan `features_more` etkinlik aileleri.
