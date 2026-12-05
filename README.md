# Vetelsan İşletme Yönetimi

Lokalde çalışan, modüler işletme yönetim yazılımı (NiceGUI + SQLite). Gereksinimler: [GEREKSINIMLER.md](GEREKSINIMLER.md).

## Çalıştırma

`baslat.bat` dosyasına çift tıklayın. Tarayıcıda **http://127.0.0.1:8765** açılır.
İlk açılışta **İlk kurulum** ekranında yönetici hesabı oluşturulur.

Komut satırından:

```powershell
.venv\Scripts\python.exe -m app.main
```

Seçenekler: `--veri <klasör>` (farklı veri klasörü, ör. deneme için), `--tarayici-yok`.
Ortam değişkenleri: `VETELSAN_PORT`, `VETELSAN_HOST` (ileride ağdan erişim için `0.0.0.0`), `VETELSAN_DEV=1` (kod değişince otomatik yeniden yükleme).

## Veriler

Tüm veriler `data/` klasöründedir:

| Yol | İçerik |
|---|---|
| `data/vetelsan.db` | Veritabanı |
| `data/dosyalar/` | Yüklenen dosyalar (logo, ekler) |
| `data/yedekler/` | Otomatik ve elle alınan yedekler (zip) |

Yedekleri düzenli olarak harici diske kopyalayın. Geri yükleme: **Sistem → Yedekleme**.

## Klasör yapısı

```
app/
  main.py            uygulamayı başlatır
  core/              çekirdek: veritabanı, giriş, yetki, ayarlar, denetim, yedek, dosya, arayüz çerçevesi
    pages/           çekirdek sayfalar (pano, giriş, sistem sayfaları)
    ui/layout.py     üst bar, gruplanmış menü, secure_page dekoratörü
  modules/           iş modülleri (her biri ayrı klasör)
tests/               pytest testleri
```

## Yeni modül eklemek

1. `app/modules/<modul_adi>/__init__.py` içinde modülü tanımlayın:

   ```python
   from app.core.registry import MenuItem, Module

   MODULE = Module(
       id='ornek', name='Örnek', icon='star', group='Operasyon',  # Genel, Satış, Operasyon, Finans, İnsan Kaynakları, Sistem
       menu=[MenuItem('Örnek', '/ornek', 'star')],
   )
   ```

2. Tablolar için `models.py` (SQLModel, `table=True`) ekleyin, ardından şema değişikliği için migration üretin:

   ```powershell
   .venv\Scripts\python.exe -m app.core.migrate yeni "ornek tablolari"
   ```

   Uygulama açılışta bekleyen migration'ları otomatik uygular (önce yedek almanız önerilir).
3. Sayfalar için `pages.py` içinde `register()` yazın:

   ```python
   from app.core.ui.layout import secure_page, page_header

   def register():
       @secure_page('/ornek', 'Örnek', permission='ornek.goruntule', module_id='ornek')
       def sayfa(user):
           page_header('Örnek')
   ```

Modül menüde ilgili grubun altında çıkar. Yetkileri **Roller ve yetkiler** ekranında görünür. **Ayarlar → Modüller** bölümünden açılıp kapatılabilir.
İş kuralları `service.py` içinde, arayüzden bağımsız tutulmalıdır.

## Test

```powershell
.venv\Scripts\python.exe -m pytest -q tests
```

## Durum

- 1. aşama (çekirdek) tamamlandı.
- 2. aşama tamamlandı: **Cari hesaplar**, **Stok** (malzeme, depo, hareket, ortalama maliyet, reçete/üretim, sayım), **Teklif hazırlayıcı** (profteklif yapısında şablonlar, ölçüden otomatik malzeme, revizyon, canlı PDF önizleme).
  Teklif numarası 00355'ten başlar; **Teklif ayarları** ekranından değiştirilebilir. profteklif şablonları aynı söz dizimiyle oraya yapıştırılabilir.
- 3. aşama tamamlandı: **İşler / Üretim** (tekliften tek tıkla iş, ayarlanabilir üretim akışı, sürükle-bırak pano, liste, takvim, stoktan malzeme sarfı, işçilik ve gider, maliyet/kâr özeti, fason boya bilgileri, iş günlüğü ve fotoğraflar, geciken iş uyarıları).
- Sıradaki aşama: Fatura ve Finans. Diğer modüller menüde "yakında" olarak görünür.
