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
| L9 | Adım ve doğrulamaların rapora düşmesi | Şirketin `soft_step`'i ve EXPECTED / ACTUAL / RESULT satırları | Gerekirse `log.step_begin` / `step_end`, `report/record.py` `_EXPANDED` | report.html'de adımlar ve doğrulamalar tablo olarak görünür ([16](../kullanim/16_rapor_doors.md)) |
| L10 | Hata enjeksiyonu gerçek hatta | UTS bozuk boylu / CRC'li paketi olduğu gibi gönderiyor mu, yoksa reddediyor ya da CRC'yi kendisi mi yazıyor (protokol başına) | Gerekirse `adapter/uts/real.py` `post` ya da satır config'i | Gerçek masada `Fault.bad_checksum()`, `resize(5)`, `extra(b"\x00")`: hatta giden baytlar traffic.csv `TX-FAULT` satırıyla aynı |

## A — Kod açıkları

| No | Ne | Not |
|---|---|---|
| A1 | Adım ve doğrulama kayıtları test bitince gelir | `results.jsonl` test sonunda yazılır; arayüz (Tests & Steps, Trace) adımları test sürerken değil, test bitince gösterir |
| A2 | `LengthSplitter` gerçek seri hatta denenmedi | pyserial `loop://` ile sınandı; gerçek COM portunda bölünen ve yapışan mesajla dene ([02](../kullanim/02_kanal_istasyon.md)) |
| A3 | Paket sonundaki fazla bayt kabul ediliyor | `ExtraBytes` kuralı uyarır (KNOWN_ISSUES K2, karar bekliyor) |
| A4 | `flush(kanal)` yok | `flush()` adaptörün tüm kanallarını boşaltır |
| A5 | bench-dev'den taşınmayanlar | `--station` seçici, `SerialPort.find` (liste: `/mnt/project-files/review/bench-dev_v23_fark.md`, kullanıcı kararı bekliyor) |
| A6 | Arayüzde lib modülleri yeniden yüklenmez | Bench açıkken koşuda mesaj / node değişikliği için Bench kapat-aç |
| A7 | Arayüzden hata enjekte edilemez | Yalnızca kodda `msg.inject(...)`; Trace `TX-FAULT` gösterir, hatanın adını (`note`) göstermez |
| A8 | DOORS'a içe aktarma denenmedi | `asl-report` CSV'leri gerçek DOORS Classic'te sınanmadı ([16](../kullanim/16_rapor_doors.md)) |
| A9 | Variant yapısı gerçek cihazda denenmedi | Yalnızca sim ([15](../kullanim/15_variant.md)) |

## B — Bilinçli yapılmayanlar

- Altyapıda `step` / `soft_step` yok (projenin conftest'i).
- Gücün aç / kapa durumu ve DUT durumu kapsam sonunda geri alınmaz; mesaj geçmişi silinmez.
- Geriye uyumluluk katmanı / eski yol alias'ları yok.
- `@replay` etiketi yok (oynatma istasyonla seçilir).
- Arayüzde kod düzenleme yok (dekoratör satırları ve header dışında).
