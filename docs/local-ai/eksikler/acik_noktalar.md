# Açık noktalar (dal `v2.3-adapter-impl`)

Üç bölüm: **L** local AI'ın yapacağı işler (kullanıcı bilgisi ya da donanım ister), **A** koddaki açıklar,
**B** bilinçli yapılmayanlar. Her L işi: ne bulunmalı → nereye kodlanmalı → nasıl doğrulanmalı.

## L — Local AI işleri

| No | İş | Bul | Kodla | Doğrula |
|---|---|---|---|---|
| L1 | Gerçek UTS adaptörü | ApiWrapper (script object) imzaları, cevap biçimleri | `adapter/uts/real.py` TODO'ları: `make_wrapper`, `is_ready`, `post`, `get`, `read/write_config`, `read/write_filter` | `tests/test_real_uts_adapter.py` + [uts_adapter.md](../uts_adapter.md) kabul testleri, gerçek masada `stations/lab1.toml` |
| L2 | UTS INI | INI biçimi ve satırların karşılığı | `RealUtsAdapter.ini_text(current)` | İki kez açılışta INI değişmez; farklı satırda yeniden başlatma |
| L3 | UTS dosyaları | exe / INI adları | `adapter/uts/service/` + `EXE_NAME`, `INI_NAME` | `pip install -e .` sonrası paketle geliyor |
| L4 | Assertion modülü | Şirket modülünün satır biçimi, step / soft_step | Projede bir `Sink` ([assertion_prompt.md](../assertion_prompt.md)) | pytest-reporter-html raporunda satırlar aynı |
| L5 | `@spec` satır biçimi | `requirement` / `description` marker satırları | Projede `spec.use_format(...)` | Rapor satırları eskisiyle aynı |
| L6 | Yeni protokol (CAN, CameraLink ...) | UTS'deki protokol tanımı ve config anahtarları | `adapter/uts/protocols.py` (Protocol + config), satırda `protocol = "can"`, `FakeUtsAdapter` | Fake ile gönder / al testi; gerçek masada bir paket |
| L7 | PSU modelleri | Gerçek cihazda komutlar | `asl_testing/psu/` (cpx400dp, genesys, n5700, scpi emülatörle denendi) | Gerçek cihazda `on/off/set/measure` |
| L8 | Operatör penceresi | Şirketteki popup | `manual.use(fn)` fixtures.py'de | Güçsüz masada `ensure()` |

## A — Kod açıkları

| No | Ne | Not |
|---|---|---|
| A1 | Adım (step) ve doğrulama satırları koşu dosyalarında yok | Yalnızca log'da; arayüz Trace'te adım göremez. Öneri: CHECK / STEP satırları traffic.csv'ye (onay yok) |
| A2 | Durumlu splitter yok | Seri hatta parçalı gelen paket birleştirilmez (`Splitter.split` tek çağrılık) |
| A3 | Paket sonundaki fazla bayt kabul ediliyor | `ExtraBytes` kuralı uyarır (KNOWN_ISSUES K2, karar bekliyor) |
| A4 | `flush(kanal)` yok | `flush()` adaptörün tüm kanallarını boşaltır |
| A5 | bench-dev'den taşınmayanlar | Hata enjeksiyonu (`msg.inject(Fault...)`), `--station` seçici, `SerialPort.find` (liste: `/mnt/project-files/review/bench-dev_v23_fark.md`, kullanıcı kararı bekliyor) |
| A6 | Arayüzde lib modülleri yeniden yüklenmez | Bench açıkken koşuda mesaj / node değişikliği için Bench kapat-aç |
| A8 | `BenchTestCase` (shared_bench) ilk açılışta `clear_registry()` çağırıyor | `lib/icd/instances.py` nesneleri unittest'te kayıttan düşer (sihirbazın pytest fixture'ı çağırmıyor, ikisi tutarsız). Aynı pytest koşusunda BenchTestCase sınıfı varsa sonraki fonksiyon testleri de etkilenir. Öneri: shared_bench'ten kaldırmak (onay yok) |
| A7 | `bench.py` modül doc'unda "begin_test rx history'leri temizler" yazıyor | Kod temizlemiyor (geçmiş koşu boyunca kalır); doc düzeltilmeli |

## B — Bilinçli yapılmayanlar

- Altyapıda `step` / `soft_step` yok (projenin conftest'i).
- Kendi rapor biçimi yok (pytest-reporter-html ana rapor; koşu dosyaları izleme için).
- Gücün aç / kapa durumu ve DUT durumu kapsam sonunda geri alınmaz; mesaj geçmişi silinmez.
- Geriye uyumluluk katmanı / eski yol alias'ları yok.
- `@replay` etiketi yok (oynatma istasyonla seçilir).
- Arayüzde kod düzenleme yok (dekoratör satırları ve header dışında).
