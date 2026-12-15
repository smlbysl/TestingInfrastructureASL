# Kapsamlar: test, suite, koşu

Testin kurduğu her şey (abone, periyodik gönderim, mesaj, kural, düğüm özelliği, filtre / config, PSU değeri,
signals çıkışı) test sonunda geri alınır. Bir şeyin bir test grubu ya da bütün koşu boyunca kalması
gerekiyorsa onu bir kapsam bloğunda kurarsın.

| Kapsam | Ne kadar kalır | Nasıl |
|---|---|---|
| test (varsayılan) | Test sonuna kadar | Blok yok |
| suite | Test grubu bitene kadar | `with bench.for_suite():` |
| run | Bench kapanana kadar | `with bench.for_run():` |

**Suite = test grubu:** pytest / unittest sınıfı; sınıfsız fonksiyon testlerinde modül. Sonraki test başka
gruptaysa ya da bench kapanınca grup biter (`bench.end_suite()`); blokların yaptıkları sondan başa geri alınır.
Raporda testin suite adı `@spec(suite=...)` ya da sınıf özelliği `suite = "DEV.Modes"`.

**Hiçbir kapsamda geri alınmayanlar:** güç açık / kapalı ve DUT durumu. Testin istediği durumu ön koşul kurar
(aşağıda). Alınan veri (history) de testler arasında silinmez, koşu boyunca kalır.

## Ön koşul kapsamı

| İmza | Amaç |
|---|---|
| `@precondition(fn, scope="test")` | Her testten önce `fn(bench)` (varsayılan) |
| `@precondition(fn, scope="suite")` / `scope="run"` | Grupta / koşuda bir kez, bir `for_suite` / `for_run` bloğunun içinde; başarısızsa sonraki testte yeniden |
| `power_on` | Hazır ön koşul: DUT kapalıysa açar (`dut.power_on`), DUT yoksa `bench.power.ensure_on()`; hiç kapatmaz |
| `dut_state(State.OPERATIONAL, timeout=None)` | Hazır ön koşul: `bench.dut.ensure(...)` |
| `bench.once_in("suite" \| "run", anahtar) -> bool` / `forget_once(...)` | Kendi "bir kez" mantığın için (ön koşul bunları kullanır) |

```python
from asl_testing import precondition, power_on
from dev.project import status

def suite_filter(bench):                            # grupta bir kez; grup bitince geri alınır
    with bench.for_suite():
        bench.adapter.add_filter(status())
        bench.power.set(voltage=24.0, output=1)

@precondition(power_on)                             # her testte: kapalıysa açar, asla kapatmaz
@precondition(suite_filter, scope="suite")
class TestModes:
    suite = "DEV.Modes"

    def test_tc001_first(self, bench, comm):
        bench.power.set(voltage=20.0, output=1)     # testin kendi değişikliği: test sonunda 24'e döner

    def test_tc002_second(self, bench, comm):
        assert bench.power.psu.settings(1).voltage == 24.0      # suite değeri duruyor

def test_tc003_after_suite(bench, comm):            # başka grup: filtre kalktı, 28 V (istasyon değeri)
    assert bench.adapter.get_filter(status())[0] == "NONE"
```
(Denendi: `examples/station_project`, sim istasyonu.) unittest'te aynı dekoratörler `BenchTestCase` sınıfında.

## Blokta neyin nasıl kaldığı

| Ne | Blokta yapılınca |
|---|---|
| Abone, periyodik gönderim, yeni mesaj | Grubun / koşunun (reset düşürmez; test durdurduysa periyodik yeniden başlar) |
| `rules.add(...)` | Sonraki her testin kuralı olur (`rules.defaults`) |
| Düğüm özelliği (`node.scenario = ...`) | Her testten sonra bu değere döner |
| Filtre, config | Test sonunda geri alınmaz; grup bitince alınır |
| PSU değeri (`power.set`) | Test sonunda geri alınmaz ve reset'in varsayılanı olur |
| Signals çıkışı | Test sonunda geri alınmaz |

## Güç ve DUT

| İmza | Amaç |
|---|---|
| `bench.power.ensure_on() -> bool` | Açık değilse açar (açtıysa True); kapatmaz |
| `bench.power.read_on()` | Açık mı (PSU'da kaynağa sorar; bilinmiyorsa None) |
| `phase("powerup")` | DUT yalnızca grubun **ilk** testinden önce kapatılır; grubun sonraki testleri aynı açılış ve aynı alınan veri üzerinde koşar (`dut.enter_phase(ad, suite=...)`) |

```python
@pytest.mark.phase("powerup")
class TestBoot:                                     # tek açılış, üç test
    def test_tc001_power_up(self, dut):
        dut.power_on()
        dut.wait_state(State.OPERATIONAL, timeout=5.0)
    def test_tc002_first_heartbeat(self, dut):
        assert dut.boot.first_heartbeat is not None
    def test_tc003_pbit(self, dut):
        assert dut.bit["pbit"].passed
```

## Alınan veri (history)

| İmza | Amaç |
|---|---|
| `msg.rx_history.this_case()` | Yalnızca bu testin paketleri |
| `case_mark()` | Bu testin başlangıç işareti (`since(case_mark())` = `this_case()`) |
| `msg.rx_history.since(0)` | Koşunun başından beri |
| `bench.clear_history()` | Bütün geçmişi boşalt |
| `Bench.keep_history = False` | Eski davranış: geçmiş her testte silinir |

Mesaj test içinde yeniden yaratılınca (`status()`) önceki nesnenin geçmişini devralır. `BenchTestCase`'in
`find_value`, `values`, `expect_in_history` yardımcıları varsayılan olarak bu testten bakar; bütün koşu için
`after=0`. `verify(since=THIS_CASE)` da bu testten.

Kaynak: `asl_testing/bench/scope.py`, `bench/bench.py` (`for_suite`, `for_run`, `end_suite`), `testing/marks.py` (`precondition`),
`testing/preconditions.py`, `message/history.py`, `tests/test_scopes.py`, `docs/MIGRATION.md` "Test, suite ve koşu kapsamı".
