# Vetelsan İşletme Yönetim Sistemi — Gereksinim ve Mimari Dokümanı

> Sürüm: 1.0 · Tarih: 05.12.2026
> Durum: **Onaylandı (05.12.2026).** 1., 2. ve 3. aşamalar tamamlandı.

### Netleşen kararlar (v0.2)
| Konu | Karar |
|---|---|
| Arayüz | **NiceGUI** (proje sanal ortamına kuruldu) |
| Firma | Vetelsan — **kedi/köpek kafesi üretimi, hayvan yakalama ekipmanları, elektrostatik toz boya, demir doğrama işleri** |
| Çalışma ortamı | Şimdilik **tek bilgisayar**; ileride ortak ağ (mimari buna hazır tutulur, bugünün konusu değil) |
| Personel giriş-çıkış | **Tek bir sorumlu** tüm personelin giriş-çıkış bilgisini toplu girer (personel kendi hesabıyla giriş yapmaz) |
| Fatura | Faturalar başka programda kesilir; bu sistem **kayıt + takip** yapar |
| Para birimi | **Yalnızca TL**, döviz yok |
| Çoklu şube/firma | Şimdilik yok |
| Firma kimliği (logo/adres/renk) | Şimdilik **PROF COMPANY** (profteklif'teki gibi); Ayarlar'dan değiştirilebilir |
| Eski veriler | Çoğunlukla **PDF** → toplu PDF aktarımı + otomatik bilgi çıkarma (§9) |
| Ek istek | **Fiyat teklifi hazırlayıcı** (teklif no, kime, kapsam, içerik, malzeme, fiyat, not) — mevcut *profteklif* incelendi, yapısı korunarak entegre edilecek (§4.3) |

---

## 1. Amaç ve Kapsam

Vetelsan'ın bugün dağınık duran (Excel, klasör, kâğıt, e-posta) verilerini tek bir yerde toplayan, **lokalde çalışan**, **modüler** ve **görsel (grafik/pano destekli)** bir işletme yönetim yazılımı.

Toplanacak veriler:
- Malzeme stoğu ve stok hareketleri
- Yapılan işler / projeler / çalışmalar ve bunların geçmişi
- Eski ve yeni teklifler
- Faturalar (alış / satış) ve ödeme takibi
- Ciro, gelir-gider takibi
- Personel bilgileri, giriş-çıkış (puantaj), izinler
- Bu kayıtlara bağlı dokümanlar (PDF, fotoğraf, çizim, sözleşme)

**Kapsam dışı (ilk sürüm):** e-Fatura / e-Arşiv GİB entegrasyonu, banka entegrasyonu, muhasebe programına (Logo, Mikro, Luca vb.) otomatik aktarım, mobil uygulama, internet üzerinden erişim. Bunlar mimaride "ileride eklenebilecek modül" olarak öngörülür.

---

## 2. Teknoloji Seçimi

Bilgisayarda **Python 3.13 kurulu, Node.js kurulu değil.** Buna göre iki seçenek değerlendirildi:

| | **A) NiceGUI (seçildi)** | B) FastAPI + React + Ant Design |
|---|---|---|
| Dil | Tamamen Python | Python (backend) + TypeScript (frontend) |
| Arayüz | Quasar/Vue tabanlı hazır bileşenler, AG Grid tablolar, ECharts grafikler | Ant Design (kurumsal, çok zengin) |
| Kurulum | `pip install` yeter | Node.js kurulumu + derleme süreci gerekir |
| Çalışma | Tarayıcıda veya **masaüstü penceresi** olarak (native mode) | Tarayıcıda |
| Bakım | Tek kod tabanı, tek dil, kolay | İki proje, daha fazla bilgi gerektirir |
| Ölçek | Tek firma / lokal ağ için fazlasıyla yeterli | Büyük ekipler ve web ürünü için daha uygun |

**Seçilen: A — NiceGUI.** Gerekçe: lokal çalışma, tek dil, hızlı geliştirme, hazır tablo + grafik + form bileşenleri, ileride aynı backend'e REST API eklenip başka istemciler bağlanabilir.

### Önerilen yığın
- **Arayüz:** NiceGUI (Quasar bileşenleri, Material ikonlar, açık/koyu tema)
- **Tablolar:** AG Grid (sıralama, filtre, gruplama, Excel'e aktarım)
- **Grafikler:** ECharts (çizgi, sütun, pasta, ısı haritası)
- **Veri katmanı:** SQLModel (SQLAlchemy + Pydantic)
- **Veritabanı:** SQLite (tek dosya, kurulum gerektirmez) → ileride PostgreSQL'e geçiş kod değişmeden mümkün
- **Şema göçleri:** Alembic
- **Rapor/çıktı:** PDF (teklif, fatura özeti) için ReportLab veya WeasyPrint; Excel için openpyxl
- **Şifreleme:** parolalar bcrypt/argon2 ile hash'lenir
- **Test:** pytest

---

## 3. Kullanıcılar ve Roller

| Rol | Yetkiler (özet) |
|---|---|
| **Yönetici** | Her şey; kullanıcı/rol yönetimi, ayarlar, yedekleme, tüm raporlar |
| **Muhasebe** | Fatura, ödeme, ciro, cari hesaplar; stok görüntüleme |
| **Depo / Satın alma** | Stok kartları, stok giriş-çıkış, sayım, tedarikçi |
| **Proje / Satış** | Müşteri, teklif, iş/proje kayıtları, dokümanlar |
| **Puantaj / İK sorumlusu** | Tüm personelin giriş-çıkış ve izin kayıtlarını girer, puantaj raporu alır |

Personel sisteme kendisi giriş yapmaz; izin talepleri sorumlu tarafından girilir, yönetici onaylar.

- Yetkiler **modül × işlem** (görüntüle / ekle / düzenle / sil / onayla / dışa aktar) bazında tanımlanır; roller özelleştirilebilir.
- Her kayıt değişikliği **denetim günlüğüne** (kim, ne zaman, neyi, eski → yeni değer) yazılır.

---

## 4. Modüller

Sistem bir **çekirdek** ve onun üzerine takılan **modüllerden** oluşur. Her modül kendi menüsünü, sayfalarını, veri tablolarını, yetkilerini ve pano kartlarını sisteme kaydeder. Modüller ayarlardan açılıp kapatılabilir.

### 4.0 Çekirdek (her zaman açık)
- Giriş / çıkış, oturum, parola değiştirme
- Kullanıcı, rol ve yetki yönetimi
- Firma bilgileri (unvan, vergi no, adres, logo) — teklif/fatura çıktılarında kullanılır
- **Gruplama altyapısı** (bkz. §5)
- Ortak tanımlar: birimler (adet, m, kg, lt…), para birimleri ve kur, KDV oranları, kategoriler, etiketler
- Doküman eki altyapısı: her kayda dosya eklenebilir
- Genel arama (müşteri, malzeme, teklif no, fatura no… tek kutudan)
- Bildirimler (kritik stok, vadesi geçen fatura, bekleyen izin onayı)
- Denetim günlüğü
- Yedekleme / geri yükleme
- Excel'den toplu veri içe aktarma (eski verilerin sisteme alınması için)

### 4.1 Cari Hesaplar (Müşteri / Tedarikçi)
Teklif, iş ve faturanın ortak temeli olduğu için ayrı modül.
- Cari kartı: unvan, tür (müşteri / tedarikçi / ikisi), vergi dairesi-no, adres, yetkili kişiler, telefon, e-posta, notlar
- Cari ekstresi: faturalar, ödemeler, bakiye
- Carinin tüm teklifleri, işleri, faturaları tek ekranda (360° görünüm)

### 4.2 Stok / Malzeme
- **Malzeme kartı:** kod, ad, kategori, birim, marka/model, barkod (opsiyonel), alış/satış fiyatı, KDV, minimum stok, depo yeri (raf), fotoğraf
- **Vetelsan'a özel hazır kategoriler (düzenlenebilir):**
  - *Hammadde:* kutu/lama/köşebent profil, boru, tel/hasır, sac, yuvarlak demir (birim: boy, m, kg, adet)
  - *Boya:* elektrostatik toz boya (RAL kodu ile, birim kg), astar, kimyasallar (yağ alma/fosfat)
  - *Sarf:* kaynak teli, gaz, disk, matkap ucu, zımpara
  - *Aksesuar:* menteşe, kilit/mandal, tekerlek, tabla/tepsi, yay, vida-cıvata
  - *Mamul:* kafes modelleri, yakalama ekipmanları (yakalama çubuğu, kapan, taşıma kutusu vb.)
  - *Yarı mamul:* boyaya giden/boyadan çıkan parçalar
- **Ürün ağacı (reçete):** Bir mamulün (ör. "Köpek kafesi 90×60×70") hangi malzemelerden, ne miktarda oluştuğu tanımlanır. Teklif hazırlarken ve üretim çıkışında malzeme ihtiyacı/maliyeti otomatik hesaplanır.
- **Depolar:** birden fazla depo / alan tanımlanabilir (ör. Hammadde, Boyahane, Mamul)
- **Stok hareketleri:** giriş (satın alma), çıkış (işe/üretime sarf), mamul girişi (üretimden), depolar arası transfer, iade, sayım düzeltmesi, fire
  - Her hareket bir belgeye bağlanabilir (fatura, iş emri, irsaliye no)
- Anlık stok miktarı ve değeri (ortalama maliyet yöntemi)
- **Kritik stok uyarısı** (minimum seviyenin altına düşünce)
- Stok sayımı ekranı (sayılan vs. sistem farkı)
- Malzeme bazında hareket geçmişi
- Raporlar: depo bazında stok, en çok kullanılan malzemeler, stok değeri, hareketsiz stok

### 4.3 Teklifler ve Fiyat Teklifi Hazırlayıcı
**Teklif hazırlayıcı** — mevcut *profteklif* (PROF Fiyat Teklifi Oluşturucu) uygulamasının yapısı esas alınır, sisteme entegre edilir.

*profteklif'te incelenen ve aynen korunacak yapı:*
- **Başlık bilgileri:** Teklif No (5 haneli, sıralı, ör. `00355`), Tarih, Müşteri, Adres
- **İş kalemleri — her kalem PDF'te ayrı sayfa.** Her kalemde:
  - İş başlığı (ör. "ELEKTROSTATİK TOZ BOYA") ve şablon seçimi
  - **Ölçü (en × boy, metre)** → "Malzemeyi şablondan yeniden hesapla"
  - **Kapsam ve Ölçüler** (maddeli liste)
  - **Malzeme** (maddeli liste)
  - **Teslimat** (ör. "Sipariş onayından itibaren 15 iş günü")
  - **Fiyat etiketi** (ör. "İmalat & İşçilik", "Boya & İşçilik") + **Tutar** + **KDV seçimi** (+KDV / KDV Dahil / Yok)
  - **Notlar** (maddeli)
  - **Örnek görsel**
  - Kalemler yukarı taşınabilir / silinebilir; "+ Yeni Kalem Ekle"
- **Zengin metin:** maddeli alanlarda Enter yeni madde; seçili metne kalın, italik, altı çizili, renk, vurgu
- **Şablon dili** (Ayarlar'dan düzenlenebilir metin):
  ```
  # KÖPEK KAFESİ
  anahtar: kafes, köpek kafesi, barınak
  kapsam: Boyut: {encm}x{boycm}cm
  - 40x40x2mm kutu profil {cevre*3}m
  - 5mm tel hasır {alan}m²
  - {yukari(en)+1} adet menteşe
  fiyat: İmalat & İşçilik
  not: Elektrostatik toz boya, RAL rengi müşteri tercihidir.
  ```
  Değişkenler: `{en}`, `{boy}` (m), `{encm}`, `{boycm}`, `{alan}` (m²), `{cevre}` (m), aritmetik ve `yukari()` (yukarı yuvarla)
- **Ayarlar:** firma adresi (sayfanın sağ şeridinde dikey), sayfa başlığı ("DETAYLI FİYAT TEKLİFİ"), logo
- **PDF görünümü:** sol üstte logo ve kavisli bant, sağ üstte Teklif No / Tarih / Müşteri / Adres, sağ kenarda renkli şerit + dikey adres, kalem başlığı gri bantta, sayfa numarası
- Canlı önizleme (form solda, PDF önizleme sağda)

*Yeni sistemde eklenenler:*
- Müşteri **carilerden seçilir** (yoksa hızlıdan yeni cari açılır); teklif cariye ve ileride işe bağlanır
- Teklifler **veritabanında saklanır**: listele, ara, aç, kopyala, revize et (profteklif'te tarayıcıda tek taslak var)
- Malzeme satırları istenirse **stok kartlarına bağlanır** → şablon hesabından **maliyet tahmini** ve **kâr marjı** (yalnız içeride görünür, PDF'e basılmaz)
- Vetelsan'a özel varsayılan şablonlar: köpek kafesi, kedi kafesi, taşıma kafesi, yakalama çubuğu/kapan, elektrostatik toz boya (m²), demir kapı, korkuluk, genel demir doğrama
- Firma bilgileri/logo/renkler Ayarlar'dan değiştirilebilir; **şimdilik profteklif'teki PROF COMPANY kimliği** (logo, adres, sarı-siyah renkler) varsayılan olarak kullanılır
- Teklifin altında opsiyonel **genel toplam sayfası** (kalemlerin özet tablosu, KDV ve genel toplam)
- İç notlar (PDF'e çıkmaz) ayrı alan
- Para birimi: yalnızca TL

*Ertelenen:* profteklif'teki **Sesli Anlat / Görselden Oku (Gemini yapay zekâ)** internet ve API anahtarı gerektirdiği için çekirdekte yok; ileride isteğe bağlı "Yapay Zekâ ile Hızlı Doldur" modülü olarak eklenebilir.

**Teklif yönetimi:**
- **Revizyon takibi:** Teklif-0045 Rev.1, Rev.2… eski revizyonlar saklanır
- Durum: Taslak → Gönderildi → Kabul / Red / Süresi doldu
- Kabul edilen teklif tek tıkla **İş/Proje**ye dönüştürülür
- PDF teklif çıktısı (firma logolu şablon)
- **Eski tekliflerin arşivi:** eski PDF/Excel teklifler belge olarak yüklenip temel bilgileri (müşteri, tarih, tutar, konu) girilerek aranabilir hâle getirilir
- Raporlar: kazanma oranı, aylık teklif tutarı, müşteri bazında teklifler

### 4.4 İşler / Üretim (Yapılan Çalışmalar)
- İş kartı: iş no, ad, cari, iş türü (**kafes üretimi / yakalama ekipmanı / elektrostatik boya (fason) / demir doğrama / montaj**), adres/lokasyon, başlangıç-teslim tarihi, sorumlu, açıklama
- Durum akışı (ayarlanabilir): Sipariş alındı → Kesim → Kaynak/İmalat → Boya → Montaj/Paketleme → Teslim edildi (ayrıca Beklemede / İptal)
- Fason boya işleri için: müşterinin getirdiği parça adedi/m², RAL rengi, giriş-çıkış tarihi
- Bağlı teklif(ler)
- **İşe harcanan malzemeler** (stoktan çıkış hareketleri ile otomatik bağlantı)
- **İşe harcanan işçilik** (personel + saat, puantajdan veya elle)
- Ek giderler (yol, konaklama, taşeron)
- **Maliyet / kârlılık özeti:** teklif tutarı – (malzeme + işçilik + diğer) = kâr
- İş günlüğü / notlar, fotoğraflar, teslim tutanakları
- Görünümler: liste, **kanban** (duruma göre), **takvim / zaman çizelgesi**
- Raporlar: tamamlanan işler, müşteri bazında işler, kârlılık

### 4.5 Faturalar
- Alış ve satış faturası kaydı: fatura no, tarih, vade, cari, kalemler, KDV, toplam (TL)
- Satış faturası bir işe/teklife, alış faturası stok girişine bağlanabilir (alış faturası kaydedilince stok girişi otomatik önerilir)
- Fatura PDF/görsel eki (e-Fatura PDF'leri yüklenir)
- **Ödeme / tahsilat kaydı:** kısmi ödeme, ödeme yöntemi (nakit, havale, kart, çek)
- Durum: Ödenmedi / Kısmi / Ödendi / Vadesi geçti
- Vade takvimi ve vadesi yaklaşan/geçen uyarıları
- Raporlar: alacak/borç yaşlandırma, KDV özeti (dönemsel), cari bakiyeleri

### 4.6 Ciro ve Finans
- Ciro = satış faturaları üzerinden otomatik hesaplanır (elle gelir girişi de mümkün)
- Gider kayıtları (kira, fatura, yakıt, maaş vb.) kategoriyle
- Kasa / banka hesapları ve hareketleri (basit)
- **Grafikler:** aylık/yıllık ciro, gelir-gider, nakit akışı, müşteri bazında ciro dağılımı, önceki yıl ile karşılaştırma
- Hedef ciro tanımlama ve gerçekleşme göstergesi

### 4.7 Personel
- Personel kartı: ad-soyad, TC no (yetkiye bağlı görünür), görev, departman, işe giriş tarihi, telefon, acil durum kişisi, ücret bilgisi (yalnız yönetici/muhasebe), belgeler (sözleşme, sertifika, sağlık raporu, ehliyet) ve **belge geçerlilik bitiş uyarısı**
- **Giriş-çıkış (puantaj):**
  - **Tek sorumlu girişi:** puantaj sorumlusu günlük ekranda tüm personeli tek listede görür; her kişi için giriş/çıkış saati, durum (geldi / gelmedi / izinli / raporlu / yarım gün) hızlıca işaretlenir. Varsayılan mesai saatleri otomatik dolar, yalnız farklılıklar düzeltilir
  - Toplu işlem: "Herkes tam gün geldi" + istisnaları düzelt
  - Geriye dönük düzeltme yapılabilir (düzeltmeler günlüğe yazılır)
  - Günlük/aylık çalışma saati, fazla mesai, geç kalma hesaplaması
  - Çalışma takvimi: mesai saatleri, hafta sonu, resmî tatiller
  - Aylık puantaj tablosu ve Excel çıktısı
- **İzin yönetimi:**
  - İzin türleri: yıllık, mazeret, raporlu (hastalık), ücretsiz, idari vb. (tanımlanabilir)
  - Talep → Onay / Red akışı (bildirimli)
  - Yıllık izin hakedişi (kıdeme göre — İş Kanunu 53. madde varsayılanları: 1-5 yıl 14 gün, 5-15 yıl 20 gün, 15+ yıl 26 gün; ayarlanabilir), kullanılan/kalan izin bakiyesi
  - İzin takvimi (kim ne zaman yok)
- Raporlar: devamsızlık, fazla mesai, izin kullanımı

### 4.8 Doküman Arşivi
- Tüm yüklenen dosyalar tek yerde; kayıtlara (cari, iş, teklif, fatura, personel) bağlı
- Klasör/etiket ile gruplama, dosya önizleme (PDF, görsel)
- Dosyalar veritabanında değil, uygulama klasöründe düzenli tutulur

### 4.9 Ana Pano (Dashboard)
Kişiye/role göre değişen kartlar ve grafikler:
- Bu ayın cirosu, geçen aya göre değişim
- Açık teklifler ve toplam tutarı
- Devam eden işler
- Vadesi yaklaşan / geçen faturalar
- Kritik stoktaki malzemeler
- Bugün içeride olan personel, izinde olanlar, bekleyen izin talepleri
- Son aktiviteler

### 4.10 Raporlar
- Her modülün raporları tek menüde
- Tarih aralığı, cari, proje, depo, grup filtreleri
- Excel ve PDF'e aktarma
- Tablo + grafik birlikte

---

## 5. Gruplama

"Gruplanabilir" ifadesi üç farklı şekilde karşılanacak (hangilerinin gerektiği onayda netleşecek — bkz. §11):

1. **Menü/modül gruplama:** Modüller menüde başlıklar altında toplanır (ör. *Operasyon*: Stok, İşler, Teklif · *Finans*: Fatura, Ciro, Cari · *İnsan Kaynakları*: Personel, Puantaj, İzin).
2. **Veri gruplama:** Her listede kategoriye, duruma, cariye, tarihe göre gruplama (AG Grid satır gruplama), alt toplamlar; kayıtlara serbest etiketler.
3. **Organizasyon gruplama (çoklu şube/firma) — şimdilik gerekmiyor;** veritabanında alanı ayrılır, ileride açılır: Veriler *Firma → Şube/Birim → Depo* hiyerarşisinde tutulur; kullanıcılar yalnız yetkili oldukları birimin verisini görür; raporlar birim bazında veya konsolide alınır.

---

## 6. Modüler Mimari

```
vetelsan-yonetim/
├── app/
│   ├── main.py                 # Uygulamayı başlatır, modülleri yükler
│   ├── core/                   # Çekirdek: db, auth, yetki, menü, ayarlar, audit, dosya, ui şablonu
│   │   ├── db.py
│   │   ├── auth.py
│   │   ├── permissions.py
│   │   ├── registry.py         # Modül kayıt sistemi
│   │   ├── audit.py
│   │   ├── files.py
│   │   └── ui/                 # Ortak layout, tablo, form, grafik bileşenleri
│   └── modules/
│       ├── cari/
│       │   ├── __init__.py     # MODULE = Module(id, ad, menü grubu, ikon, yetkiler, pano kartları)
│       │   ├── models.py       # Veri tabloları
│       │   ├── service.py      # İş kuralları (UI'dan bağımsız)
│       │   ├── pages.py        # Ekranlar
│       │   └── reports.py
│       ├── stok/
│       ├── teklif/
│       ├── is_proje/
│       ├── fatura/
│       ├── finans/
│       ├── personel/
│       └── dokuman/
├── migrations/                 # Alembic
├── data/                       # vetelsan.db, yüklenen dosyalar, yedekler
├── tests/
├── baslat.bat                  # Çift tıkla çalıştır
└── requirements.txt
```

Kurallar:
- **Katmanlar:** `models` (veri) → `service` (iş kuralı) → `pages` (arayüz). Arayüz doğrudan veritabanına yazmaz; böylece ileride REST API veya mobil istemci aynı servisleri kullanır.
- **Modül sözleşmesi:** Her modül `registry`'ye kendini kaydeder: menü öğeleri, sayfa yolları, yetki tanımları, pano kartları, genel aramaya katkı, bildirim kontrolleri.
- **Modüller arası bağımlılık** yalnızca servis fonksiyonları ve olaylar (event) üzerinden: ör. "fatura kaydedildi" olayı → stok modülü giriş önerir.
- **Yeni modül eklemek** = `modules/` altına klasör eklemek + ayarlardan etkinleştirmek.

---

## 7. Arayüz Tasarımı

- Sol tarafta gruplanmış daraltılabilir menü, üstte genel arama + bildirim + kullanıcı menüsü
- Her modül için standart ekran seti: **Liste** (filtre, gruplama, arama, Excel'e aktar) → **Detay** (sekmeler: genel, kalemler, hareketler, dosyalar, geçmiş) → **Form** (doğrulamalı)
- Açık / koyu tema, Türkçe arayüz, tarih `GG.AA.YYYY`, para `1.234,56 ₺`
- 1366×768 ve üzeri ekranlar için optimize
- Kısayollar: yeni kayıt, kaydet, arama

---

## 8. Fonksiyonel Olmayan Gereksinimler

| Konu | Gereksinim |
|---|---|
| Çalışma ortamı | Windows 10/11, internet gerektirmez; tek PC'de veya lokal ağda sunucu PC üzerinden diğer bilgisayarlar tarayıcıdan bağlanır |
| Başlatma | `baslat.bat` ile tek tıklama; ilk çalıştırmada veritabanı ve yönetici hesabı oluşturulur |
| Performans | 50.000 stok hareketi / 10.000 fatura ölçeğinde listeler < 1 sn |
| Eşzamanlı kullanıcı | Lokal ağda ~10-20 kullanıcı (SQLite WAL modu); daha fazlası için PostgreSQL |
| Güvenlik | Parola hash, rol bazlı yetki, oturum zaman aşımı, hassas alan (TC, maaş) gizleme |
| KVKK | Personel kişisel verileri için erişim sınırlama, denetim günlüğü, silme/anonimleştirme imkânı |
| Yedekleme | Günlük otomatik yedek (veritabanı + dosyalar, son N yedek saklanır) + elle yedek/geri yükleme |
| Veri bütünlüğü | Silme yerine "pasife alma"; faturası kesilmiş kaydın silinmesi engellenir |
| Dil / yerel ayar | Türkçe; çoklu dil altyapısı hazır |
| Bakım | Kod yorumları ve geliştirici notu; her modülün testleri |

---

## 9. Eski Verilerin Aktarımı

Eski veriler **çoğunlukla PDF** (teklifler, faturalar, iş belgeleri). Bu yüzden öncelik PDF aktarımında:

- **Toplu PDF aktarımı:** bir klasör ya da birden çok PDF seçilir, hepsi arşive kopyalanır
- **Otomatik bilgi çıkarma:** dijital PDF'lerden metin okunur (pdfplumber); teklif/fatura no, tarih, müşteri unvanı, vergi no, kalemler ve genel toplam bulunmaya çalışılır
  - *profteklif* ile üretilmiş tekliflerin düzeni sabit olduğu için bunlar için **özel okuyucu** yazılır; kalemler dahil neredeyse tam aktarım hedeflenir
  - e-Fatura/e-Arşiv PDF'leri de standart düzende olduğu için fatura no, tarih, cari, KDV ve toplam okunur
- **Kontrol ekranı:** her PDF için çıkarılan alanlar PDF önizlemesinin yanında gösterilir; kullanıcı düzeltir → onaylar → kayıt oluşur. Tanınmayan müşteri için yeni cari kartı önerilir
- **Taranmış (resim) PDF'ler:** metin okunamazsa dosya arşive "elle doldurulacak" olarak alınır ve temel alanlar elle girilir. OCR (Tesseract) ileride eklenebilecek bir modül olarak bırakılır
- Aynı dosyanın iki kez aktarılması engellenir (dosya özeti/hash ile)
- Excel aktarımı ikincil olarak kalır: cari, malzeme, stok açılışı ve personel listeleri için **Excel şablonu** + sütun eşleştirme + önizleme

---

## 10. Geliştirme Aşamaları

| Aşama | İçerik | Çıktı |
|---|---|---|
| **1. Temel** | Proje iskeleti, çekirdek (db, giriş, roller, menü, modül kayıt sistemi, layout, tema, ayarlar, audit, yedek) | Giriş yapılan, boş modüllü çalışan uygulama |
| **2. Cari + Stok + Teklif hazırlayıcı** | Cari kartlar, malzeme kartları, ürün ağacı, depolar, stok hareketleri, kritik stok; teklif hazırlayıcı + revizyon + PDF | Stok takibi ve teklif hazırlama kullanılabilir |
| **3. İşler / Üretim** | Teklif → iş dönüşümü, üretim durum akışı, işe malzeme sarfı, maliyet özeti, kanban, fason boya | Satış-üretim akışı |
| **4. Fatura + Finans** | Alış/satış fatura, ödeme, vade, gider, ciro grafikleri | Finans takibi |
| **5. Personel** | Personel kartı, giriş-çıkış, puantaj, izin talep/onay | İK takibi |
| **6. Pano + Raporlar + İçe aktarma** | Dashboard, raporlar, Excel içe/dışa aktarma, doküman arşivi | Tam kullanılabilir v1.0 |

Her aşama sonunda çalışan sürüm gösterilir ve geri bildirim alınır. Örnek (sahte) verilerle doldurulmuş demo veritabanı sağlanır.

---

## 11. Onay Bekleyen Sorular

Yanıtlananlar (arayüz, sektör, kullanım şekli, giriş-çıkış, fatura, para birimi, şube) en üstteki *Netleşen kararlar* tablosuna taşındı. Kalanlar:

Açık soru kalmadı. Firma kimliği şimdilik PROF; aşama sırası onaylandı.

---

## 12. Kabul Kriterleri (v1.0)

- [ ] `baslat.bat` ile uygulama internet olmadan açılıyor, yönetici ile giriş yapılabiliyor
- [ ] Rol bazlı kullanıcı oluşturulup yetkisiz ekranlar gizleniyor
- [ ] Malzeme ekleme, stok giriş/çıkış/transfer yapılabiliyor; stok anlık doğru hesaplanıyor; kritik stok uyarısı çıkıyor
- [ ] Teklif hazırlanıp revize edilip PDF alınabiliyor; kabul edilen teklif işe dönüşüyor
- [ ] İşe malzeme ve işçilik bağlanıp maliyet/kâr görülebiliyor
- [ ] Alış/satış faturası ve ödemeleri girilip vade takibi yapılabiliyor
- [ ] Ciro ve gelir-gider grafikleri aylık/yıllık görüntüleniyor
- [ ] Puantaj sorumlusu tüm personelin günlük giriş-çıkışını tek ekrandan girip aylık puantaj alabiliyor; izin kaydı → onay akışı çalışıyor, izin bakiyesi doğru
- [ ] Teklif hazırlayıcıda teklif no otomatik geliyor; kime, kapsam, içerik, malzeme-fiyat kalemleri ve not girilip logolu PDF alınabiliyor
- [ ] Ana panoda rol bazlı özet kartlar ve grafikler görünüyor
- [ ] Listeler gruplanabiliyor, filtrelenebiliyor, Excel'e aktarılabiliyor
- [ ] Excel'den toplu veri aktarımı çalışıyor
- [ ] Otomatik yedek alınıyor ve geri yüklenebiliyor
- [ ] Yeni bir modül, çekirdeğe dokunmadan `modules/` altına eklenerek menüde görünebiliyor
