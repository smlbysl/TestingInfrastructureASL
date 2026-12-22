# Local AI için dokümanlar (dal `v2.3-adapter-impl`)

Bu klasör yerel AI'ın altyapıyı tanıması için yazıldı. Her madde: imza → bir satır amaç → kısa örnek.
Kullanım ve açık noktalar ayrıdır. Kod örnekleri sim istasyonunda denendi.

İki skill bu dosyaları kullanır: `.claude/skills/asl-test-dev` (test yazar) ve `.claude/skills/asl-infra-dev`
(altyapıyı geliştirir, bu dosyaları ve test skill'ini güncel tutar).

## Kullanım (`kullanim/`)

| Dosya | Konu |
|---|---|
| [01_mesajlar.md](kullanim/01_mesajlar.md) | Header, aileler, signature, mesaj sınıfı, alan tipleri, `.val`'siz alanlar, history, hata enjeksiyonu (`Fault`) |
| [02_kanal_istasyon.md](kullanim/02_kanal_istasyon.md) | Kanal, framing, istasyon dosyası, via'lar, adaptörler, filtre ve config |
| [03_bench_kapsamlar.md](kullanim/03_bench_kapsamlar.md) | Bench, run / suite / test kapsamı, ne geri alınır, koşu dosyaları |
| [04_pytest_unittest.md](kullanim/04_pytest_unittest.md) | fixtures.py, conftest, BenchTestCase, pytest eklentisi, `current_bench` |
| [05_dogrulama_log.md](kullanim/05_dogrulama_log.md) | `verify_*`, `soft_verify_*`, `log`, sink'ler, step / soft_step |
| [06_kurallar.md](kullanim/06_kurallar.md) | Kural sınıfları, seviyeler, `@rules`, `bench.rules`, `[tool.asl] rules` |
| [07_onkosul_olay.md](kullanim/07_onkosul_olay.md) | `@precondition_def` / `@precondition`, `@event_def` / `@after_event` |
| [08_node_dut.md](kullanim/08_node_dut.md) | Node, `@on`, Dut, durumlar, `ensure` / `request` |
| [09_guc.md](kullanim/09_guc.md) | `[power]`, PsuPower, ManualPower, `manual.use` |
| [10_spec.md](kullanim/10_spec.md) | `@spec`, spec.csv, satır biçimi |
| [11_replay.md](kullanim/11_replay.md) | Kayıttan oynatma (`via = "replay"`) |
| [12_arayuz.md](kullanim/12_arayuz.md) | asl-ui: başlatma, `[tool.asl]`, istasyon düzenleyici, etkileşimli Bench, Bench içinde koşu, dekoratör düzenleme |
| [13_proje_yapisi.md](kullanim/13_proje_yapisi.md) | Proje sihirbazı, klasör yapısı (lib/project, lib/icd, test_cases), header düzenleyici |
| [14_olaylar_servisler.md](kullanim/14_olaylar_servisler.md) | Olaylar, EventBus, CommLogger / ErrorLog / MonitorService, UTS protokolleri |
| [15_variant.md](kullanim/15_variant.md) | Cihaz variant'ları: istasyonda `variant`, `Variant(...)` tablosu, `bench.values`, `Signals`, `RxGroup`, `TxGroup`, `@variant`, DUT / node / kuralda sinyal adı |
| [16_rapor_doors.md](kullanim/16_rapor_doors.md) | `asl-report`: report.html, DOORS CSV'leri, test prosedürü; adımların kaydı |

## Diğerleri

| Dosya | Ne |
|---|---|
| [uts_adapter.md](uts_adapter.md) | Gerçek UTS adaptörünü (`RealUtsAdapter`) yazma işi |
| [assertion_prompt.md](assertion_prompt.md) | Şirketin assertion modülünü log sink'ine bağlama işi |
| [eksikler/acik_noktalar.md](eksikler/acik_noktalar.md) | Local AI işleri (L), kod açıkları (A), bilinçli yapılmayanlar (B) |
| [araclar/kapsam_kontrolu.py](araclar/kapsam_kontrolu.py) | Genel API'nin md'lerde anlatılıp anlatılmadığını denetler |

Altyapının faz geçmişi: `docs/FAZLAR.md`. Arayüzün kendi kılavuzu: `docs/UI.md`.

## Kurallar (yerel AI için)

- Bilmediğin bir şeyi tahmin etme; açık noktaya yaz.
- Proje adları ve kısaltmaları yerine genel adlar: DEV, SRS-101, MODE_A.
- Servisin adı dokümanda "UTS" (kodda `adapter/uts`, via `httpcom`).
- Geriye uyumluluk katmanı ekleme; eski yazımı tutmak için alias yazma.
