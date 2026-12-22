# Ön koşul ve olay

Projede bir kez tanımlanır (`lib/project/conditions.py`, fixtures.py import eder), testlerde etiketle kullanılır.

## Ön koşul

`@precondition_def(name)` → `fn(bench)`: cihazı hazırlar.
`@precondition(name)` → test ya da sınıf: **her test** başlamadan önce çalışır.

```python
@precondition_def("operational")
def operational(bench):
    bench.dut.ensure("OPERATIONAL")

@precondition("operational")
class TestCommands:
    def test_ibit(self, bench):
        bench.dut.request("IBIT", timeout=1.0)     # sonraki test yine OPERATIONAL'dan başlar
```

Olmazsa `ConditionFailed` → test ERROR. Bir suite'te bir kez olmazsa aynı ön koşulu isteyen sonraki testler
yeniden denemeden aynı nedenle ERROR olur (kapı). Elle: `bench.run_precondition("operational")`.

## Olay

`@event_def(name, requires=None, until=None, timeout=5.0, extra=0.0, messages=None)` → gövde yalnızca tetiktir.

- `requires`: önce bu ön koşul.
- `until`: DUT'un ulaşacağı durum adı ya da `fn(bench) -> bool`; `timeout` içinde olmazsa ERROR.
- `extra`: sondan sonra bu kadar daha kayıt.
- `messages`: kaydedilecek mesajlar ya da sinyal adları (`["status"]`; variant'ta olmayan ad atlanır). Verilmezse hepsi.

`@after_event(name)` → sınıf: olay sınıf için **bir kez** olur (begin_suite), testler donmuş kaydı okur.

```python
@event_def("powerup", requires="off", until="OPERATIONAL", timeout=3.0, extra=0.1)
def powerup(bench):
    bench.dut.power_on()

@after_event("powerup")
class TestPowerUp:
    def test_boot_time(self, bench):
        rec = bench.event_record("powerup")
        verify_less(rec.duration, 2.0, "Power on -> OPERATIONAL")
        verify_equal([a for _, _, a in rec.states], ["BOOTING", "PBIT", "OPERATIONAL"], "States")
        first = rec.history(STATUS).first().snapshot()
```

`EventRecord` → `duration`, `states` (`[(zaman, önce, sonra)]`), `history(msg)` (pencere içi RX), `sent(msg)`
(pencere içi TX; yalnızca mesaj nesnesi), `start` / `end` (sıra), `start_time` / `end_time` / `window_end_time`.

Variant'lı projede `history` ortak adı da alır; metotlar `signals.status.history` ile aynıdır (`first`, `where`, `changes`),
cevap her variant'ta aynıdır:

```python
rec.history(signals.status).first(mode=1)            # pencerede mode ilk ne zaman 1 oldu (None: olmadı)
rec.history(signals.status).changes("mode")          # [0, 1, 2]
```

Grubun bir mesajı `messages` dışında kaldıysa `LookupError`.

Alt düzey: `EventDef`, `run_event(bench, ev)`, `find_precondition(name)`, `find_event(name)`, `precondition_of(test)`,
`event_of(test)`, `group_of(test)` (pytest sıralaması).

pytest'te aynı ön koşulu / olayı isteyen testler art arda koşar (eklenti).
