# Doğrulama ve log

## verify

`from asl_testing.testing.verify import ...` (kökten de: `from asl_testing import verify_equal`).
Hepsi `(actual, expected, name)` alır, bir `Check` kaydı yazar.

| İmza | Geçer, eğer |
|---|---|
| `verify_equal(a, e, name)` / `verify_not_equal` | `a == e` / `a != e` |
| `verify_in(a, values, name)` | `a in values` |
| `verify_approx(a, e, tol, name)` | `abs(a - e) <= tol` |
| `verify_between(a, low, high, name)` | `low <= a <= high` |
| `verify_less(a, e, name)` / `verify_greater` | `a < e` / `a > e` |
| `verify_true(a, name)` / `verify_false` | `bool(a)` / `not a` |
| `verify_wait(kaynak, mode=4, timeout=1.0, after=None, name="")` | değer süresinde gelir (aşağıda) |

`verify_*` hata olunca hemen `AssertionError` atar (test durur).
`soft_verify_equal`, `soft_verify_not_equal`, `soft_verify_in`, `soft_verify_approx`, `soft_verify_between`,
`soft_verify_less`, `soft_verify_greater`, `soft_verify_true`, `soft_verify_false`, `soft_verify_wait` (aynı imzalar) hatayı kaydeder, test sürer; gövde sonunda (pytest eklentisi) ya da `end_test`'te FAILED.

```python
verify_equal(bench.comm.wait_new(STATUS, timeout=1.0), 1, "Status count")
soft_verify_between(STATUS.value, 0, 10, "Value")          # test sürer
```

### Bekleyerek doğrulama

`verify_wait(kaynak, condition=None, *, timeout=1.0, after=None, name="", **değerler)` → kayıt (`rec.snapshot()`).
`kaynak`: alınan mesaj nesnesi ya da `bench.signals.status`. Gelmezse FAIL.

```python
mark = bench.mark()                                    # komuttan ÖNCE: hızlı cevap kaçmaz
bench.comm.send(cmd)
rec = verify_wait(status, mode=4, timeout=1.0, after=mark, name="Komuttan sonraki mod")
soft_verify_wait(signals.status, lambda s: s.temp > 50, timeout=2.0)       # test sürer; gelmezse None
```

- Rapor: beklenen `mode == 4 within 1 s`, gerçekleşen `mode=4 after 0.320 s` ya da
  `did not come, 12 packet(s) received, last mode=2`. DOORS ve prosedürde de beklenen sonuçtur.
- Süre çağrıdan sayılır. `after` yoksa yalnızca çağrıdan sonra gelenlere bakar.
- `comm.wait_for` / `signals.status.wait` değişmedi: yalnızca bekler, kontrol etmez. Hazırlık (cihazın açılması gibi)
  için onları kullan; gereksinimin istediği cevap için `verify_wait`.
- Alan adı `timeout`, `after`, `condition` ya da `name` ise koşulu lambda ile yaz.

Alt düzey (altyapı ve eklenti kullanır): `record(name, expected, actual, passed, op, soft)`, `add_soft(check)`,
`soft_failures()`, `take_soft_failures()`, `discard_soft()`, `raise_soft()`, `add_finisher(fn)` / `remove_finisher(fn)`
(soft hatalar atılmadan önce çağrılacak fonksiyon).

## Adımlar (step / soft_step)

Altyapıda `step` YOK. Adımlar projenin kendi conftest'inden gelir (şirketteki assertion modülü: `step` hata olunca
durur, `soft_step` devam eder). `verify_*` ve kural satırları o an açık adımın altına düşer, çünkü standart
`logging` ile yazılır. Bağlama işi: [assertion_prompt.md](../assertion_prompt.md). Adımların rapora ve arayüze düşmesi
(`log.step_begin` / `log.step_end`): [16_rapor_doors.md](16_rapor_doors.md#adımların-kayda-düşmesi).

## log

`from asl_testing import log` → testin tek loglama noktası.

| İmza | Amaç |
|---|---|
| `log.info(text, *values)`, `log.warning(...)`, `log.error(...)` | Not satırı |
| `log.note(level, text, *values)` | Seviye vererek not |
| `log.check(check)` | Bir `Check`'i sink'lere verir (verify yapar) |
| `log.use(*sinks)` | Biçimi seçer (conftest'te bir kez); birden fazla sink olur |
| `log.sinks()` | Etkin sink'ler |

`Check(name, op, expected, actual, passed, soft=False, detail="")` → `result` ("PASSED"/"FAILED"), `text()`.

Sink'ler (`asl_testing.testing.log`):

| Sınıf | Yazdığı |
|---|---|
| `DefaultSink(logger=None)` | `CHECK Ad: expected == 1, actual 1 -> PASSED` ("asl.verify" logger'ı); varsayılan |
| `ExpansionSink(logger)` | `EXPECTED` / `ACTUAL` / `RESULT` satırları |
| `Sink` | Kendi biçimin: `write_check(check)`, `write_note(level, text)` |

```python
class MySink(Sink):
    def __init__(self, logger): self.logger = logger
    def write_check(self, c): self.logger.info(f"{c.name}: {c.actual} {c.op} {c.expected} [{c.result}]")
    def write_note(self, level, text): self.logger.log(level, text)

log.use(MySink(logging.getLogger("report")))     # fixtures.py
```
