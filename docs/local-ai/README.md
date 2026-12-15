# asl_testing: local AI için konu dosyaları

Kaynak: repo `smlbysl/testinginfrastructureasl`, dal `v2.2-adapter-bench-dev` + arayüz dalı + ayar
sadeleştirmesi (2026-12-13) + Python 3.10 desteği (2026-12-15; 472 test geçiyor). Dosyalar o koda göre yazıldı.

## Bugünkü durum (2026-12-13, kullanıcı kararları)

- **Tek seçici, ayarlar dosyada:** komut satırında yalnızca `--station` (unittest `ASL_STATION`); gerisi
  `[tool.asl]` ve istasyon dosyasında. Tek komut `asl` (station, ui, unittest, report, monitor). → `15_ayarlar.md`
- **HttpCom servisi ve gerçek adaptör kütüphanede:** servis `asl_testing/adapter/httpcom/service/`, varsayılan
  yollar oradaki `defaults.toml`'dan; istasyon dosyası yol yazmaz, yalnızca ezer (`{asl}` öneki, proje köküne göre
  göreli yol). → `03` "Gömülü servis", eksikler L0
- **Yeni adaptör türü kütüphane değişmeden:** `station/vias/<ad>.py` + `@via`, ya da istasyonda
  `via = "modül:Sınıf"`. → `02`
- **Güç kaynakları:** CPX400DP, Genesys (GEN60-40), N5700 (N5765A), SCPI tabanı; tür dosya adından ya da
  `"modül:Sınıf"`. → `12`
- **Arayüz:** `asl ui` (yapılandırma + izleme, istasyon düzenleyici, canlı koşu). → `docs/UI.md`, `16_arayuz.md`
- **Başlangıç projesi:** `examples/httpcom_project` (RS-422 + Ethernet, gerçek HttpCom; sim / lab1 / loopback).
  README'sindeki "Doldurulacaklar" = local AI işleri.

## Python sürümü

- En düşük **Python 3.10** (`requires-python = ">=3.10"`); 3.10, 3.11 ve 3.13'te tüm suite geçiyor (2026-12-15).
- 3.10'da istasyon dosyaları için `tomli` gerekir; `pip install -e <repo>` onu kendisi kurar
  (`tomli; python_version < '3.11'`). Kodda `tomllib` yalnızca `station/file.py` `read_toml` içinden okunur.
- 3.10'da OLMAYAN, kullanılmayacaklar: `tomllib` (yedeksiz), `ExceptionGroup` / `except*`, `typing.Self`,
  `enum.StrEnum`, `datetime.UTC`, `asyncio.TaskGroup` / `asyncio.timeout`, `slice`'ı dict anahtarı / set
  elemanı yapmak (3.12+), f-string `{...}` içinde ters bölü ya da dıştakiyle aynı tırnak (3.12+),
  argparse'ta seçenekten sonra gelen `nargs="?"` konumsal (3.12 öncesi `parse_intermixed_args` kullan).
- Kontrol: `uv venv -p 3.10` + `pip install -e ".[test]"` + `python -m pytest -q`; derleme taraması
  `vermin -t=3.10- asl_testing`.

## Local AI'ın yapacakları (sırayla; ayrıntı `eksikler/acik_noktalar.md`)

1. L0: servis dosyalarını `asl_testing/adapter/httpcom/service/`'e koy, `defaults.toml`'u doldur.
2. L5: servis başlat / durdur / url; `asl station apply lab1` servisi başlatsın.
3. L4: INI biçimi → `asl_testing/adapter/httpcom/ini.py`.
4. L1 / L2: HTTP istemcisi ve config / filtre yolları → `asl_testing/adapter/httpcom/client.py`; `real.py` ile
   `pytest real_httpcom`.
5. L3: RS-422 / 1553 config anahtarları → `protocols.py`.
6. Laboratuvar değerleri: COM, baud, IP, portlar → `stations/lab1.toml` / `local.toml`.
7. `examples/httpcom_project`'te `pytest --station=lab1` uçtan uca; `ini_format` / `client` satırlarını ve
  `dev/httpcom.py`'yi kaldır.
8. Her adımdan sonra `python -m pytest -q` (repo) geçmeli; kod değişince bu md'ler ve skill'ler güncellenir.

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
| `15_ayarlar.md` | Tek seçici (`--station`), `[tool.asl]` + istasyon dosyası ayarları, `asl` komutu, yollar (`{asl}`, proje kökü), kaldırılan seçenekler |
| `16_arayuz.md` | `asl ui`: açma, ne gösterir, koşu başlatma, istasyon düzenleme (ayrıntı `docs/UI.md`) |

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
`docs/KNOWN_ISSUES.md`, `docs/UI.md`, `docs/MIGRATION.md`, `examples/` (usage, bench_project, station_project,
signals_project, httpcom_project).
