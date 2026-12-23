# pytest ve unittest

## pytest

Yeni projede fixture'lar `lib/project/fixtures.py`'de; `test_cases/conftest.py` yalnızca şunu içerir:

```python
pytest_plugins = ["lib.project.fixtures"]       # yalnızca en üst conftest'te; alt klasörde pytest reddeder
```

`fixtures.py` (sihirbazın yazdığı):

```python
STATION = Path(os.environ.get("ASL_STATION") or ROOT / "stations" / "sim.toml")   # asl-ui verir
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or ROOT / "logs")

@pytest.fixture(scope="session")
def bench():
    shared = current_bench()                    # asl-ui'de açık Bench içinde koşu
    if shared is not None:
        yield shared; return                    # arayüzün Bench'i: kapatılmaz
    with Bench(STATION, Channels, PROJECTS, rules=project_rules(), log_dir=LOG_DIR) as b:
        yield b

@pytest.fixture(scope="class", autouse=True)
def each_class(bench, request):
    with bench.suite(request.cls): yield

@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    with bench.test(request.node): yield
```

`import lib.project.conditions` fixtures.py'de olmalı: ön koşul ve olay adları böyle tanınır.

pytest eklentisi `asl_testing.testing.pytest_plugin` (`addopts = "-p asl_testing.testing.pytest_plugin"`):
soft hatalar test gövdesinden sonra FAILED yapar; aynı `@precondition` / `@after_event`'li testleri art arda sıralar;
sonucu `item.asl_result` ile Bench'e verir.

Komut: `python -m pytest` (kökten; `pythonpath = ["."]` lib'i bulur), VS Code Test paneli de aynısını koşar.

```python
def test_answer(bench):
    status = STATUS; status.has_new()
    bench.comm.send(CMD)
    verify_equal(bench.comm.wait_new(status, timeout=1.0), 1, "Answer count")
```

## unittest

`BenchTestCase` → aynı kapsamlar: `setUpClass` begin_suite, `setUp` begin_test, `tearDown` end_test.
Sınıf öznitelikleri: `station`, `channels`, `projects`, `log_dir`, `rules` (liste ya da liste döndüren fonksiyon),
`variants` ([15_variant.md](15_variant.md)).
Test içinde `self.bench`.

```python
class ProjectTestCase(BenchTestCase):          # projede bir kez
    station, channels, projects = STATION, Channels, [ProjectBase]
    rules = project_rules
    log_dir = LOG_DIR

class TestStatus(ProjectTestCase):
    def test_ready(self):
        self.bench.dut.ensure()
```

| İmza | Amaç |
|---|---|
| `shared_bench(station, channels, projects, log_dir=None, rules=None, variants=None)` | İstasyon başına bir açık Bench (koşu boyunca; asl-ui içindeyse onun Bench'i) |
| `close_benches()` | Hepsini kapatır (`tearDownModule`'da) |
| `rule_list(rules)` (`testing/rules.py`) | Liste ya da fonksiyonu listeye çevirir |

Koşu: kökten `python -m unittest discover -s test_cases` (test_cases'te `__init__.py` yok, `-t .` verme) ya da
pytest (unittest sınıflarını da koşar).
BenchTestCase, aynı Bench'te pytest fixture'ları suite / testi başlatmışsa ikinci kez başlatmaz.

`BenchTestCase` Bench'i açarken kayıtları silmez: `lib/icd/instances.py`'deki nesneler unittest'te de paket alır
(pytest fixture'ı ile aynı). Testte aynı mesajdan yeni nesne yaratırsan kayıtta öncekinin yerini alır ve paketler artık
ona gelir; bu yüzden hazır nesneyi kullan:

```python
def test_status(self):
    STATUS.has_new()                            # lib/icd/instances.py
    verify_equal(self.bench.comm.wait_new(STATUS, timeout=1.0), 1, "Status count")
```

## Arayüzdeki açık Bench içinde koşu

`current_bench()` (`asl_testing.ui.inbench`) → asl-ui'nin açık Bench'i, koşu onun içindeyse; değilse `None`.
VS Code'dan ya da terminalden koşuda hep `None`, hiçbir şey değişmez. Ayrıntı [12_arayuz.md](12_arayuz.md).
