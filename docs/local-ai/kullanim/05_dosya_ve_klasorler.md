# Dosyalar ve klasörler: nerede ne aranır, nereye ne yazılır

## Proje kökü ve ayar dosyaları

| Ne | Nerede | Nasıl değişir |
|---|---|---|
| Proje kökü | `pyproject.toml` ya da `pytest.ini` olan klasör; `sys.path`'e eklenir | — |
| Proje varsayılanları | `pyproject.toml [tool.asl]`: `project`, `channels`, `bench`, `signals`, `station`, `stations` | dosyadaki değer geçer |
| İstasyon klasörü | `<kök>/stations` | `[tool.asl] stations` |
| İstasyon | `stations/<ad>.toml` | `--station=<ad ya da yol>`, `ASL_STATION` |
| Bu bilgisayara özel | `stations/local.toml` (repoya girmez, `.gitignore`) | seçilen istasyonun üstüne yazılır |
| HttpCom INI | `[httpcom] ini` (göreli yol köke göre) | `asl station apply` yazar |
| pytest ayarları | `[tool.pytest.ini_options]` ya da `pytest.ini` | aşağıda |

```toml
# pyproject.toml
[tool.asl]
project  = "dev.project:DevProject"
channels = "dev.channels:DevChannels"
bench    = "dev.benches:DevBench"
station  = "sim"
benches  = ["dev.benches"]             # --station=<bench adı> ile seçilebilecek bench modülleri
strict   = false                       # test standardı kuralları (istasyon dosyası ezebilir)
[tool.asl.report]
folder = "results"                     # rapor kökü (proje köküne göre)
files  = ["json", "html", "traffic", "live"]

[tool.pytest.ini_options]
addopts = "-p asl_testing.pytest_plugin"
pythonpath = ["."]
```

`local.toml` örneği (yalnızca farklı olanı yaz):
```toml
[interfaces]
"rs422.p1" = { via = "serial", com = "COM7" }
[httpcom]
url = "http://127.0.0.1:9090"
```

## Sonuç klasörleri (pytest koşusu)

```
results/<YYYY-MM-DD_HHMMSS>/              koşum
    report.json  report.html  results.jsonl  trace_matrix.csv  test.log  traffic.csv
    DEV_MODES-TC001_204512/               test: <tc_id ya da test adı>_<HHMMSS>
        log.txt  trace.json  traffic.csv  result.json
    TestPower_204513/                     sınıf: <Sınıf>_<ilk testin saati>
        test_on_204513/ ...
```
- Parametreli test: `DEV_MODES-TC002_OFF_1__204512`; aynı ad tekrar: `_2`.
- `traffic.csv` test klasöründe yalnızca o testin paketleri; koşum klasöründe hepsi.
- `report.html`: report.json üzerinde tek sayfa (özet, adımlar ve check'ler, izlenebilirlik, ortam / bench
  bilgisi); eski koşu için `asl report results/<koşum>`.
- Ayarlar (komut satırı seçeneği yok): `[tool.asl.report] folder` (klasör), `files` (`[]` = rapor ve test
  klasörü yok; "html", "traffic", "live" çıkarılabilir); istasyon dosyasında `[report]` ezer. 15_ayarlar.md.
- `report.json` koşu sırasında da yazılır (en çok `RunReport.write_interval` = 10 s'de bir, `write_if_due`;
  geçici dosya + `os.replace`): yarıda kesilen koşunun raporu kalır, okuyan araç yarım dosya görmez.
- Düz `python -m unittest` rapor klasörü üretmez; `asl unittest ...` ya da pytest ile koşunca üretilir.

## Kayıt dosyaları (servisler)

| İmza | Amaç |
|---|---|
| `CommLogger(comm, path)` | Paketleri CSV'ye yazar (`message` sütunu sınıf adı; `note`: `TX-FAULT` adı, fazla bayt). Diske kuyruk boşken, en geç `flush_interval` (0,5 s) ve `bench.flush()` / `logger.flush()`'ta yazar |
| `ErrorLog(comm, path)` | Hata olaylarını dosyaya yazar |
| `MonitorService(comm, projects, port=8050)` | Tarayıcıda canlı izleme (akış başına `capacity` 200 000 paket); `start()` / `stop()`, kayıt `listen()` / `unlisten()` / `listening` (sayfadaki Start / Stop); `port=0`: boş port, `monitor.port` / `monitor.url`; `series(istek)` sayfanın JSON API'si |
| `python -m asl_testing.services.monitor <Taban> <mesaj modülü>` | Kayıtlı CSV'yi testsiz açar |
| `bench.service(svc)` | Koşu boyu servis (bench kapanınca kapanır; reset düşürmez) |

```python
@pytest.fixture(scope="session", autouse=True)
def run_log(bench):
    bench.service(CommLogger(bench.comm, "run.csv"))
```
Test başına trafik zaten test klasörüne yazılır; ek `CommLogger` yalnızca özel bir dosya gerekiyorsa.

## Log

Standart `logging`, `asl_testing.*` logger'ları. `Comm(..., logger=x)` hepsini bir logger'a toplar. pytest
koşusunda test başına `log.txt`, koşum için `test.log` (`[EXPECTED] ... PASSED/FAILED [SRS-..]`).

Kaynak: `asl_testing/station/file.py`, `asl_testing/report/run_report.py`, `asl_testing/pytest_plugin.py`,
`examples/bench_project/pyproject.toml`.
