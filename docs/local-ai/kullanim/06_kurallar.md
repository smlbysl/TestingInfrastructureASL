# Kurallar

Kural test sürerken arka planda denetlenir (CANoe constraint gibi). Testi durdurmaz; ihlal bir log satırıdır
(`RULE grup/ad: neden`), sonuç test sonunda seviyeye göre verilir. Satır koşunun `errors.log` dosyasına da
yazılır (`... RULE grup/ad: neden (seviye)`); arayüzün Rules sekmesi ihlalleri oradan okur.

`Counter` / `Range` / `InList` alan adını kural oluşurken denetler: alan yoksa `ValueError`
(`motor_cmd has no field 'sped'`). Bir kuralın `on_event` / `finish`'i hata verirse (kendi `@rule` dahil)
test ERROR olur (`RuleError`), yalnızca log'a düşüp geçmez.

| Seviye | Sonuç |
|---|---|
| `"fail"` | FAILED (soft hata) |
| `"error"` | ERROR (`RuleError`, teardown'da) |
| `"warn"` | Yalnızca satır |

Mesaj yerine sinyal adı da yazılır: `Range("status", "mode", 0, 7)`, `Periodic("status", 0.1)`; her variant'ta aynı
kuraldır ([15_variant.md](15_variant.md)).

## Hazır kurallar (`asl_testing.testing.rules`)

| İmza | Grup | Denetler |
|---|---|---|
| `Crc(channel=None)` | integrity | Bozuk paket (checksum / uzunluk) |
| `ExtraBytes(channel=None)` | integrity | Paket sonunda fazla bayt (warn) |
| `UnknownPacket(channel=None)` | integrity | Tanınmayan paket |
| `LinkOk()` | integrity | Bağlantı hatası (error) |
| `RxTimeoutWarning()` | timing | Periyodik RX gecikmesi (warn) |
| `Periodic(msg, period, tolerance=0.2)` | timing | Mesaj bu periyotla gelmeli |
| `NotReceived(msg)` | timing | Mesaj hiç gelmemeli |
| `ReceivedWithin(msg, seconds)` | timing | Mesaj test başından bu süre içinde gelmeli |
| `Counter(msg, field, step=1, wrap=None)` | content | Alan her pakette `step` artmalı |
| `Range(msg, field, low, high)` | content | Alan aralıkta olmalı |
| `InList(msg, field, values)` | content | Alan listede olmalı |
| `dut/transition`, `dut/time` | dut | DUT durum yöneticisi ([08_node_dut.md](08_node_dut.md)) |

İlk beşi her Bench'te açıktır (`default_rules()`). Her kural `name=` ve `severity=` alır.
`rule.when(lambda: ...)` → yalnızca koşul sağlanırken denetlenir.

`msg` bir nesne (`comut(DEST, SRC, 0x20)`) ya da sınıf olur; nesne sınıf + kanal + signature ile eşlenir.

## Nereye eklenir

```python
Bench(..., rules=project_rules())                       # her test (proje kuralları)

@rules(NotReceived(FAULT), Counter(STATUS, "messageCounter", wrap=256))   # bir test ya da sınıf
def test_x(bench): ...

def test_y(bench):
    bench.rules.add(Range(STATUS, "value", 0, 100))     # yalnızca bu test
    bench.rules.allow("crc")                            # bu testte yalnızca uyarı (grup da olur: "integrity")
    bench.rules.expect_violation("crc", count=1)        # bu test görmeli (None: en az bir)
    with bench.rules.suspended("periodic"):             # blok içinde kapalı
        ...
```

## Proje kuralları (`[tool.asl] rules`)

Her testin kuralları tek fonksiyonda; üç yer aynı fonksiyonu kullanır:

```python
# lib/project/rules.py
from asl_testing.testing.rules import Periodic, rule

@rule(severity="warn")
def to_the_test_side(event):
    if getattr(event.message, "destinationId", SRC) != SRC:
        return "wrong destination"

def project_rules() -> list:
    return [to_the_test_side, Periodic(STATUS, 0.05)]
```

| Yer | Yazım |
|---|---|
| fixtures.py | `Bench(..., rules=project_rules())` |
| BenchTestCase | `rules = project_rules` |
| pyproject.toml (asl-ui) | `[tool.asl] rules = "lib.project.rules:project_rules"` |

Fonksiyon olmasının nedeni: her Bench kendi kural nesnelerini alır.

## Kendi kuralın

`@rule(fn=None, *, name=None, severity=None, events=(MessageReceived,), group="content")` → `fn(event) -> neden | None`.

Sınıfla: `Rule(name=None, severity=None)` alt sınıfı; `on_event(event) -> neden | None`, isteğe bağlı `start()`
(test başı), `idle()`, `finish() -> list[str]` (test sonu nedenleri), `active()`, `key`.
Mesaja bağlı kural: `MessageRule(msg, ...)` → `seen(event)` (değerler ya da `None`; sinyal adıyla da çalışır), `matches(event)`, `msg_name`, `need_field(field)` (alan yoksa ValueError; kurucuda çağır).
Yardımcılar: `same_message(m, target)`, `ensure_received(msg)`, `value_of(event, field)`, `rules_of(test)`.
`bind(signals)`: Bench sinyalleri kurunca çağırır; sinyal adı veren kural burada bağlanır.
`FunctionRule` `@rule`'un ürettiği sınıftır.

```python
class MaxGap(MessageRule):
    group = "timing"
    def __init__(self, msg, seconds, **kw):
        super().__init__(msg, **kw); self.seconds = seconds
    def start(self):
        super().start(); self.last = None
    def on_event(self, event):
        if not self.matches(event): return None
        now, last, self.last = event.host_time, self.last, event.host_time
        if last is not None and now - last > self.seconds:
            return f"gap {now - last:.3f} s > {self.seconds}"
```

## RuleEngine (`bench.rules`)

`add(*rules)`, `remove(name)`, `all`, `allow(*names)`, `expect_violation(name, count=None)`, `suspended(*names)`.
Altyapının kullandıkları: `state()` / `restore(state)` (kapsam), `attach(comm)` / `detach(comm)`,
`begin_test(extra)`, `finish()`, `take_errors()`, `end_test()`, `sync(timeout=2.0)` (kuyruktaki olayları bekler),
`on_event(event)`.
