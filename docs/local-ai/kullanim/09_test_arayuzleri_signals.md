# Test arayüzleri: Signals (`bench.signals`)

Signals, testin mesajlar yerine ortak bir modelle konuştuğu katmandır. Comm'un üstünde, testin altındadır;
Comm ve mesajlar değişmez, ham mesajlar yine kullanılabilir. Aynı test her variant'ta koşar.

```
testler                    bench.signals.status.wait(mode=2), bench.signals.command.set(...)
Signals                    ortak model, variant eşlemesi, birleştirme, geçmiş
Bench / Comm               istasyon, mesajlar, kanallar, adaptörler
```

## Projede

```
dev/signals/model.py       ortak model (ctypes yapısı: iç içe yapı, dizi olabilir)
dev/signals/variant_a.py   Variant("A", ...) eşlemesi
dev/signals/variant_b.py   Variant("B", ...) eşlemesi
dev/signals/__init__.py    DevSignals = Interface(inputs=..., outputs=..., variants=[...])
pyproject.toml             [tool.asl] signals = "dev.signals:DevSignals"
```

Model:
```python
class Status(Group, endian=ENDIAN):
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("nav", Nav), ("temps", c_int16 * 8),
                ("voltages", c_uint16 * 16), ("serial", c_char * 16)]
```

Eşleme:

| İmza | Amaç |
|---|---|
| `Interface(inputs={ad: Model}, outputs={ad: Model}, variants=[...])` | Projenin modeli (giriş: DUT → bench, çıkış: bench → DUT) |
| `Variant(ad, **gruplar)` | Bir variant'ın grup → mesaj eşlemesi |
| `From(*mesajlar, at=None, rename=, convert=, absent=, ignore=, sync="latest", history=2000)` | Giriş grubu |
| `To(*mesajlar, at=None, rename=, convert=, key=None, last=None, send="changed")` (ya da `"all"`) | Çıkış grubu (`key`: her gönderimde parçalara yazılan sayaç, `last`: en son giden parça) |
| `rename={"mesajdaki": "model.yolu[0:8]"}` | Ad / yol farkı (noktalı, dilimli) |
| `convert={"nav.speed": (okurken, yazarken)}` | Birim / ölçek |
| `absent=["serial"]` | Bu variant'ta yok; okunursa `NotInVariant` |
| `ignore=[...]` | Mesajın modelde karşılığı yok (başlık, uzunluk, sayaç, CRC, Key kendiliğinden atlanır) |

```python
VARIANT_A = Variant("A", status=From(status_a, at="body"), command=To(command_a, at="body"))
VARIANT_B = Variant("B",
    status=From(status_b1, status_b2, status_b3, rename={"volt_lo": "voltages[0:8]"},
                absent=["serial"], sync=Key("cycleCounter")),
    command=To(command_b1, command_b2, key="cycleCounter", last=command_b1, send="all"))
```
Aynı adlı alanlar kendiliğinden eşlenir. Eşleme bench açılırken derlenir; eksik / fazla / çift eşleme tek
hatada. Donanımsız denetim: `check_signals(DevSignals)` (`tests/test_mapping.py`).

Bölünmüş mesajlarda `sync`:

| `sync` | Kayıt ne zaman oluşur |
|---|---|
| `"latest"` | Her parça gelince (diğer alanlar son değerinde) |
| `Key("cycleCounter")` | Sayacı aynı bütün parçalar gelince; eksikse `complete=False` |
| `Window(0.05)` | Bütün parçalar 50 ms içinde |
| `Last(status_b6)` | Çevrimi kapatan parça gelince |

## Testte

Fixture `signals` (pytest) ya da `self.bench.signals` (unittest).

| İmza | Amaç |
|---|---|
| `signals.status.value` | Son kaydın modeli (kopya) |
| `signals.status.wait(pred=None, timeout=1.0, since="now", **alanlar) -> SignalRecord \| None` | Koşulu sağlayan ilk kayıt; `since`: `"now"`, `"test"`, `mark()` |
| `signals.status.mark()` | Geçmişte konum |
| `signals.status.history.first(**alanlar)` / `where(...)` / `changes("mode")` / `values("uptime")` / `since(m)` | Geçmiş sorguları (varsayılan pencere: test) |
| `signals.status.partial` | Parçalar geldikçe güncellenen model (senkronsuz) |
| `signals.status.on_update(fn)` | Her yeni kayıtta |
| `signals.status.message(status_b1)` | Ham mesaj nesnesi |
| `rec.value`, `rec.source("nav")`, `rec.time(..)`, `rec.age(..)`, `rec.complete` | Kayıt bilgisi |
| `signals.command.set(send=True, **alanlar)` | Değişen parçaları yaz ve gönder (iç içe: `nav_ref={"lat": 1}`) |
| `signals.command.send()` / `start(period)` / `stop()` / `running` | Gönder / periyodik |
| `signals.encoder("status").encode(model, key=n)` / `signals.decoder("command").feed(msg)` | Simüle DUT için |

```python
def test_reaches_operational(signals, dut):
    dut.ensure(State.OPERATIONAL)
    rec = signals.status.wait(mode=2, since="test", timeout=2.0)   # geçmişte geldiyse hemen döner
    assert rec and rec.value.pbit == 1 and max(rec.value.temps) < 850

def test_boot_sequence(signals, dut):
    dut.power_cycle(off_time=0.1)
    signals.status.wait(mode=2, timeout=2.0)
    modes = [new for _, _, new in signals.status.history.changes("mode")]

def test_command(signals, dut):
    signals.command.set(mode_req=4, limits=[100] * 16)             # B'de birden fazla mesaj gider
```
Test bitince komut değerleri ve periyodik gönderim geri alınır.

Kaynak: `asl_testing/signals/`, `examples/signals_project/README.md`, DESIGN Tasarım 13.
