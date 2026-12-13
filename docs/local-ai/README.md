# asl_testing: local AI için konu dosyaları

Kaynak: repo `smlbysl/testinginfrastructureasl`, dal `v2.2-adapter-bench-dev`, commit `7c5cfd3`
(408 test geçiyor, 6 atlanan). Dosyalar o koda göre yazıldı.

## Nasıl kullanılır

- Bir iş için yalnızca ilgili dosyayı oku. Kullanım dosyaları "nasıl yapılır" der; eksikler ayrı dosyada.
- Her öğe: imza → tek satır amaç → kısa örnek. Ayrıntı için dosyanın sonundaki "kaynak" satırına bak.
- Kodda bir şey dosyadan farklıysa kod doğrudur; farkı not et (eksikler dosyasına ya da kullanıcıya).
- Ad kuralı: servis **HttpCom**; projeye özgü ad yok (DEV, MODE_A, SRS-101 gibi genel adlar).

## Kullanım (kullanim/)

| Dosya | Konu |
|---|---|
| `01_mesaj_yapilari.md` | Mesaj tanımı, alan tipleri, endian, imza, gönderme / bekleme / geçmiş, hata enjeksiyonu |
| `02_kanallar_ve_istasyon.md` | Mantıksal kanal, framing / splitter, istasyon dosyası (`via`), yeni adaptör ekleme (`@via` / `"modül:Sınıf"`), AdapterSet, alma filtresi |
| `03_httpcom_adaptor_scriptsiz.md` | Script object (`scriptObject.apiWrapper`) olmadan HttpCom adaptörü yazmak |
| `04_httpcom_init_config.md` | HttpCom açılış, INIT bekleme, INI ve config kontrolü (`config_check`), config setleme ve geri alma |
| `05_dosya_ve_klasorler.md` | Proje kökü, istasyon klasörü, local.toml, INI yolu, sonuç klasörleri |
| `06_bench_pytest_unittest.md` | Bench kurmak; pytest ve `BenchTestCase` (unittest) ile test yazmak, reset kapsamı, script'ten bench |
| `07_dut_node_variant.md` | DUT yaşam döngüsü, simüle düğümler, variant özeti (ayrıntı 13) |
| `08_kurallar.md` | Kurallar (rule): hazır kurallar, `@rule`, `@use_rules`, `@allow`, koşullu kural |
| `09_test_arayuzleri_signals.md` | Variant'tan bağımsız test arayüzü: `bench.signals` |
| `10_spec_check_rapor.md` | `@spec`, `step`, `check` / `expect` / `require` / `verify` / `measure`, strict mod, raporlar (report.html dahil) |
| `11_yeni_protokol_ekleme.md` | HttpCom'a yeni protokol (CAN, CameraLink ...): HttpCom'u taramak, kodlanacak yerler, testler |
| `12_guc_ve_operator.md` | `bench.power` (PSU / operatör / röle), `[power]`, güç kaynağı modeli ekleme, `bench.manual` |
| `13_variant.md` | Variant'lı proje adım adım: model + eşleme, variant seçimi, ortak ve variant'a özgü test, yeni variant |
| `14_kapsamlar.md` | Test / suite (test grubu) / koşu kapsamı: `for_suite`, `for_run`, `@precondition(scope=)`, `power_on`, `dut_state`, koşu boyu history |

## Eksikler (eksikler/)

| Dosya | Konu |
|---|---|
| `acik_noktalar.md` | Local AI işleri (L1–L11: HttpCom, INI, config anahtarları, HTTP yolları, 1553 RX, yeni protokoller, donanım; her biri bul / kodla / doğrula), altyapıda kalan açıklar, bilinçli yapılmayanlar |

## Araçlar (araclar/)

| Dosya | Ne yapar |
|---|---|
| `kapsam_kontrolu.py` | asl_testing'in genel adları md'lerde geçiyor mu (`python docs/local-ai/araclar/kapsam_kontrolu.py`); boş çıkmalı |

## Skill'ler (repoda `.claude/skills/`, proje dosyalarında `skills/`)

| Klasör | Ne yapar |
|---|---|
| `asl-infra-dev/SKILL.md` | Altyapıyı analiz eder, geliştirir; değişiklikten sonra dokümanları ve test skill'ini günceller |
| `asl-test-dev/SKILL.md` | Altyapıyla yeni test yazar (pytest / unittest, spec, check, kurallar, DUT, Signals) |

Repo içi kaynaklar: `docs/DESIGN.md` (kararlar, Tasarım 1–14), `docs/USAGE.md`, `docs/TEST_API.md`,
`docs/KNOWN_ISSUES.md`, `examples/` (usage, bench_project, station_project, signals_project).
