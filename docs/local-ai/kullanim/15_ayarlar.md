# Ayarlar ve komutlar (tek yer)

Komut satırında yalnızca **istasyon seçilir**; geri kalan her şey dosyadadır. Kod: `asl_testing/station/settings.py`,
`asl_testing/cli.py`.

## Seçim

| Ne | pytest | unittest |
|---|---|---|
| İstasyon ya da bench | `--station=lab1` | `ASL_STATION=lab1` |
| Varsayılan | `[tool.asl] station` | aynı |
| Test seçimi | `--phase=powerup`, `-k SRS-101`, `-m requirement` | `-k` |

Ad önce istasyon dosyası olarak aranır (`stations/<ad>.toml` ya da `x.toml` / klasörlü yol); yoksa
`[tool.asl] benches` modüllerindeki bir `Bench` sınıfının `name`'i (klasik yol). İkisi de yoksa hata, iki listeyi
de yazar. Python'dan: `use_station("lab1")`, `use_bench(Lab2Bench)`; okumak için `selected_name()` (seçilen ad
ya da `[tool.asl] station`), `run_station_file()` (ad bir istasyon dosyasıysa o, değilse None),
`settings.run_settings(istasyon)` (birleşmiş ayarlar). Bench açılınca bir şey yapmak: `when_opened(fn)` /
`forget_when_opened(fn)` (asl unittest raporu bunu kullanır).

## `pyproject.toml [tool.asl]` (proje varsayılanları)

```toml
[tool.asl]
project  = "dev.messages:DevMessage"     # mesaj tabanı; channels, bench, signals, variant da (istasyon ezer)
station  = "sim"                         # seçim yoksa
benches  = ["dev.benches"]               # adıyla seçilen Bench sınıfları
stations = "stations"                    # istasyon klasörü (varsayılan <kök>/stations)
phases   = ["powerup", "operational", "malfunction"]
strict   = false                         # test standardı kuralları (10)
requirements = "export.csv"              # gereksinim dışa aktarımı (id, revision); proje köküne göre
station_check = true                     # bench açılırken servis / INI hazır mı; değilse durur
station_apply = false                    # true: bench açılırken eksik olanı kendisi kurar (asl station apply)
hardware = false                         # @pytest.mark.hardware / HardwareTestCase koşsun mu
timeout  = 1.0                           # BenchTestCase expect_* bekleme süresi (s)

[tool.asl.report]
folder = "results"                       # proje köküne göre
files  = ["json", "html", "traffic", "live"]   # [] = rapor yok; "json" ötekiler için gerekli
```

Bilinmeyen anahtar → hata (yazım yanlışı sessizce geçmez).

## İstasyon dosyası ezer

`station_check`, `station_apply`, `strict`, `requirements`, `hardware` ve `[report]` istasyon dosyasında da
yazılabilir; o
istasyon seçilince `[tool.asl]`'in üstüne geçer (tablolar anahtar anahtar birleşir). `local.toml` da ezer.

```toml
# stations/lab1.toml
station_check = false          # servis elle kuruluyor
hardware = true                # donanım testleri bu istasyonda koşar
[report]
files = ["json", "html"]
```

## Otomatik kurulum: `station_apply = true`

İstasyon dosyasında (ya da `[tool.asl]`) açıksa her koşu açılışında (pytest, unittest, VS Code, arayüz) bench,
kontrol yerine `asl station apply`'ın aynısını yapar: servis kapalıysa başlatır, INI farklıysa yazar ve servisi
yeniden başlatır, config ve güç değerlerini gönderir. Hazırsa hiçbir şey yapmaz (yalnızca kontrol süresi).
Kuramazsa koşu `StationError` ile durur. `asl ui init`'in yazdığı `asl-ui.bat` / `asl-ui.sh` arayüzü açmadan
önce `asl station apply --auto` çalıştırır: varsayılan istasyonda `station_apply = true` ise kurar, değilse bir şey
yapmaz. (Eski bir `asl-ui.bat` varsa silip `asl ui init` ile yeniden yazdırın.)

## Komutlar: `asl`

| Komut | Ne yapar |
|---|---|
| `asl station status\|check\|apply [<ad>] [--auto]` | İstasyon: her parça OK / DIFF + kullanılan gerçek yollar / yalnızca farklar / kur (HttpCom, INI, config, seri, UDP, güç) |
| `asl ui [init] [--open] [--root] [--results]` | Arayüz (docs/UI.md); `init` çift tıklanan `asl-ui.bat` / `asl-ui.sh` ve VS Code görevi yazar |
| `asl unittest <unittest argümanları>` | unittest + `results/<koşu>/` raporu (`asl unittest discover -s tests -t .`) |
| `asl report <results/koşu> [-o x.html]` | report.html'i yeniden üret |
| `asl monitor <modül:Proje> ...` | Çevrimdışı monitör sayfası (CommLogger CSV içe aktarma) |

Her biri `python -m asl_testing.cli <komut>` ile de çalışır.

## Yollar

`[httpcom] ini / start / stop`, `requirements`, `[tool.asl.report] folder`: göreli yol **proje köküne** göredir
(pyproject.toml klasörü), çalışma klasörüne değil. `{asl}` öneki kurulu asl_testing paketinin klasörüdür:
`start = "{asl}/adapter/httpcom/service/HttpCom.exe"`. start / stop komutu proje kökünde çalışır.

## Kaldırılanlar (geçiş)

Kullanılırsa koşu açılmaz ve yerine geçeni yazar.

| Eski | Yeni |
|---|---|
| `--bench=X`, `ASL_BENCH=X` | `--station=X`, `ASL_STATION=X` |
| `asl_benches` (ini), `ASL_BENCHES` | `[tool.asl] benches = [...]` |
| `--stations-dir`, `ASL_STATIONS` | `[tool.asl] stations` (ya da `--station=yol/x.toml`) |
| `--no-station-check`, `ASL_STATION_CHECK=0` | `station_check = false` (istasyon ya da `[tool.asl]`) |
| `--asl-strict`, `asl_strict` (ini) | `strict = true` |
| `--asl-requirements=x.csv` | `requirements = "x.csv"` |
| `--asl-results`, `asl_results` (ini), `ASL_RESULTS`, unittest `--results` | `[tool.asl.report] folder` |
| `--no-asl-report` / `--no-asl-html` / `--no-asl-traffic` / `--no-asl-live`, unittest `--no-html` / `--no-traffic` | `[tool.asl.report] files` |
| `asl_phases` (ini) | `[tool.asl] phases` |
| `ASL_HARDWARE=1` | `hardware = true` |
| `ASL_TIMEOUT` | `[tool.asl] timeout` |
| `asl-station ...`, `asl-ui ...` | `asl station ...`, `asl ui ...` |
| `python -m asl_testing.report.unittest_runner`, `... report.html`, `... services.monitor` | `asl unittest`, `asl report`, `asl monitor` (modül yolları da çalışır) |

Arayüzün "strict" kutusu tek koşu için `-p asl_testing.ui.strict_run` ekler (kullanıcı yazmaz).

Kaynak: `asl_testing/station/settings.py`, `cli.py`, `pytest_plugin.py`, `bench/run.py`, `report/unittest_runner.py`,
`tests/test_settings.py`, `docs/MIGRATION.md` "Ayarlar ve komutlar".
