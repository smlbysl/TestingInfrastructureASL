# Bench ile pytest ve unittest testleri

Bench = test istasyonu: adaptörler, Comm, kurallar, güç, operatör, düğümler, DUT. Koşu başına bir kez açılır,
her test temiz başlar (`reset`). Test istasyonu bilmez; aynı test sim'de ve laboratuvarda koşar.

## Bench sınıfı

| Öğe | Amaç |
|---|---|
| `name`, `projects`, `channels`, `station`, `signals`, `variant` | Seçim adı, mesaj tabanları, kanal seti, varsayılan istasyon, Signals |
| `create_adapters() -> {ad: Adapter}` | Klasik yol (istasyon dosyası yoksa zorunlu) |
| `create_httpcom(channels, station)` | `via = "httpcom"` satırlarının adaptörü (varsayılan: `RealHttpComAdapter` + `[httpcom] client`) |
| `create_power()` / `create_manual()` / `create_dut()` / `nodes()` | Güç, operatör, DUT, simüle birimler |
| `default_rules()` | Her testte geçerli kurallar (varsayılan `Integrity`, `NoUnknown`, `LinkOk`) |
| `baseline() -> dict` / `describe() -> dict` | Rapora SUT kimliği vb. / bench'in yapısı (report.json `bench_info`, report.html Ortam) |
| `on_open()` / `on_reset()` | Açılışta (simüle cihaz, koşu boyu periyodik) / her reset'te ek temizlik |
| `keep_message(msg)` / `keep_sending(msg)` / `keep(sub)` / `service(svc)` | Reset'te silinmesin (koşu boyu) |

```python
class DevBench(Bench):                  # istasyon dosyasını genişletir: adaptörler dosyadan
    name = "dev"
    station = "sim"
    def create_dut(self):  return DevDut(self)
    def nodes(self):       return [SensorNode(self), ClockNode(self)]
```
`[tool.asl] bench = "dev.benches:DevBench"` ile her istasyonun bench'i olur.

Reset yalnızca testin yaptığını geri alır: testin periyodikleri durur, mesajları kayıttan düşer, aboneleri
silinir, düğümler varsayılana döner, güç değerleri testin başına döner. Bench'in açtıkları ve `for_suite` /
`for_run` bloklarında kurulanlar kalır. Alınan veri silinmez (koşu boyu; `bench.clear_history()`). Güç açık /
kapalı ve DUT durumu geri alınmaz.
Test sonunda geri alınamayan bir şey (filtre, config, güç, signals) `bench.end_problems` listesine girer ve
testi ERROR yapar (`not taken back: ...`). Bench açılışı yarıda kalırsa açılan parçalar kapatılır (thread
kalmaz); kapanış parça parça yapılır, biri hata verse de ötekiler kapanır.

| Öğe | Amaç |
|---|---|
| `bench.pause()` / `bench.resume()` | Bench'in adaptörünü kapat, okuma ve periyodikleri durdur / yeniden aç (aynı porta başka Comm açmak için; `own_comm` bunu kendi yapar) |
| `bench.end_problems` | Son `end_test`'in geri alamadıkları |

## pytest

`addopts = "-p asl_testing.pytest_plugin"`. Fixture'lar:

| Fixture | Amaç |
|---|---|
| `bench` (session) | Açık bench |
| `comm` | Temizlenmiş Comm; kurallar başlar, test sonunda `end_test` |
| `adapter` / `rules` / `dut` / `signals` | Adaptör / kural motoru / DUT (fazına göre) / Signals |

Bench'i kullanan her test (yalnızca `bench` istese de) test penceresi alır: başta `reset`, sonda `end_test`.
Testin grubu (sınıf, sınıfsızsa modül) bench'e suite olarak verilir; grup boyunca ya da koşu boyunca
kalacak kurulum `bench.for_suite()` / `for_run()` ve `@precondition(..., scope=)` ile (`14`).

```python
def test_tc003_data_report(comm, dut):
    dut.ensure(State.OPERATIONAL)
    report = data_report()
    mark = report.rx_history.mark()
    comm.send(data_request(item=3))
    rec = comm.wait_for(report, lambda r: r.item == 3, timeout=1.0, after=mark)
    assert rec and rec.snapshot().value == 3000
```

| İşaret / seçenek | Amaç |
|---|---|
| `@pytest.mark.phase("powerup" \| "operational" \| "malfunction")` | DUT'un başlangıç durumu; testler faza göre sıralanır; `--phase` |
| `@pytest.mark.rules(...)`, `@pytest.mark.allow("ad")` | Modül / test kuralları (08) |
| `@pytest.mark.hardware` | Yalnızca `hardware = true` (istasyon dosyası ya da `[tool.asl]`) |
| `--station` (istasyon dosyası ya da bench adı), `--phase` | Tek seçenekler; gerisi ayar: 15_ayarlar.md |

Sınıf kapsamlı reset (açılışı bir kez yapıp birkaç testte incelemek):
```python
class TestPowerUpOnce:
    reset = "class"
    @pytest.fixture(scope="class", autouse=True)
    @classmethod
    def boot(cls, bench):
        cls.status = bench.dut.msgs["status"]
        cls.start = cls.status.rx_history.mark()
        bench.dut.power_cycle()
    def test_boot(self, comm): ...
```

## unittest

Taban: `asl_testing.BenchTestCase` (kütüphanede). Bench koşu başına bir kez açılır (pytest eklentisiyle aynı
bench); her test `reset` ile başlar, test sonunda kurallar değerlendirilir; `@use_rules`, `@allow`,
`@precondition`, `@variant` ve `check()` pytest'teki gibi çalışır.

```python
from asl_testing import BenchTestCase
from asl_testing.bench import use_bench
from asl_testing.bench.dut import State

class DevTestCase(BenchTestCase):                 # projenin tabanı (isteğe bağlı)
    @classmethod
    def open_bench(cls):     # [tool.asl] station yoksa: varsayılan bench (hiçbir şey seçilmediyse)
        use_bench("sim", ["benches.sim"], default=True)
        return super().open_bench()

class ModeTests(DevTestCase):
    phase = "operational"                         # DUT'un başlangıç durumu
    def test_tc001_mode(self):
        status = ctrl_status()                    # mesajlar testte ya da setUp'ta kurulur (modül düzeyinde değil)
        self.expect_value(status, lambda s: s.mode == 2, after=0)
```

| Öğe | Amaç |
|---|---|
| `self.bench`, `comm`, `adapter`, `dut`, `rules`, `power`, `manual`, `node(ad)` | Bench parçaları |
| `phase = "powerup" \| "operational" \| "malfunction"`, `reset = "class"` | Sınıf öznitelikleri |
| `send`, `start`, `device_sends(msg)` | Gönder / periyodik (test sonunda durur) / simülasyonda cihaz gibi |
| `mark`, `wait_new`, `wait_sent`, `wait_value`, `find_value`, `values`, `send_and_wait` | Bekle / bak; başarısız olmaz (`find_value` / `values` / `expect_in_history` bu testten bakar, koşu için `after=0`) |
| `expect_new`, `expect_sent`, `expect_value`, `expect_in_history`, `send_and_expect` | Aynısı, doğrular (`show=alan`) |
| `expect_no_value`, `expect_silence`, `expect_not_sent` | Süre boyunca olmasın |
| `own_comm(adapter)`, `replace(obj, ad, değer)` | Testin kendi Comm'u (süresince paylaşılan bench durur, sonra devam eder) / test sonuna kadar öznitelik değiştir |
| `HardwareTestCase` | Yalnızca `hardware = true` (istasyon dosyası ya da `[tool.asl]`) |

Ortam: yalnızca `ASL_STATION` (istasyon dosyası ya da bench adı). expect_* süresi `[tool.asl] timeout`.
Kaldırılan değişkenler (`ASL_BENCH`, `ASL_BENCHES`, `ASL_STATIONS`, `ASL_STATION_CHECK`, `ASL_RESULTS`,
`ASL_HARDWARE`, `ASL_TIMEOUT`) tanımlıysa koşu yerine geçeni söyleyerek durur (15_ayarlar.md).

Koşma:
```
python -m unittest discover -s tests                     [tool.asl] station
asl unittest discover -s tests -t .                      aynısı + results/<koşu>/ raporu
ASL_STATION=lab1 python -m unittest discover -s tests    (Windows: set ASL_STATION=lab1)
pytest tests/test_x_unittest.py --station=lab1           unittest sınıfları + rapor klasörleri
```
Düz unittest de aynı rapor klasörünü üretir: `asl unittest discover -s tests -t .`
(unittest argümanları aynı; klasör ve dosyalar `[tool.asl.report]`'tan). Kod içinden:
`unittest.main(testRunner=ReportRunner())` (`from asl_testing.report.unittest_runner import ReportRunner`).
`python -m unittest` (raporsuz) de çalışmaya devam eder.
Bir pytest koşusu tek bench açar: kendi bench'ini kuran `examples/usage` başka testlerle birlikte koşulursa
atlanır, ayrı koş (`pytest examples/usage`).

## Script'ten bench (test dışında: araç, deneme, demo)

Paylaşılan bench ve koşu durumu `asl_testing/bench/run.py`'de; aynı adlar `asl_testing.bench`'ten de alınır.

| İmza | Amaç |
|---|---|
| `use_station(ad=None, folder=None, check=True)` / `run_station()` | Koşunun istasyonu (yoksa `ASL_STATION`) / seçilen istasyon |
| `use_bench(ad_ya_da_Sınıf, modules=(), default=False)` | Koşunun bench'i |
| `shared_bench()` / `opened_bench()` / `close_shared_bench()` | Aç (ilk çağrıda) / açıksa ver / kapat |
| `Bench.for_station("lab1")`, `Bench.find("dev")`, `Bench.load(["dev.benches"])` | Bench nesnesi / kayıtlı sınıf / modülleri yükle |
| `bench.reset()` ... `bench.end_test()` | Test gibi temiz başla / geri al |
| `bench.flush(timeout)`, `bench.stop_sending(msg)`, `bench.adapters` | Olaylar işlensin / koşu boyu periyodiği durdur / adaptörler |

```python
from asl_testing.bench import use_station, shared_bench, close_shared_bench
use_station("sim")
bench = shared_bench()
try:
    bench.reset(); bench.power.on(); bench.comm.send(command()); bench.end_test()
finally:
    close_shared_bench()
```

## Güç ve operatör (iki yolda aynı; ayrıntı 12)

| İmza | Amaç |
|---|---|
| `bench.power.on()` / `off()` / `cycle(off_time)` / `is_on` | PSU varsa PSU, yoksa operatör popup'ı |
| `bench.power.set(voltage=, current=, output=)` / `measure(output)` | Yalnızca PSU; test bitince eski değer |
| `bench.manual.step(text)` / `verify(question) -> bool` | Operatör adımı / Evet-Hayır sorusu (trace'e yazılır) |

Kaynak: `asl_testing/bench/bench.py`, `asl_testing/testing/` (`testcase.py`, `marks.py`, `checks.py`), `pytest_plugin.py`,
`examples/usage/`, `examples/bench_project/tests/`.
