# Variant'lı projeler: adım adım

Variant = aynı DUT'un farklı arayüzle gelen sürümü (ör. A: RS422, 1 TX + 1 RX mesaj; B: MIL-1553, durum 6
mesaja, komut 4 mesaja bölünmüş). Gereksinimler ortak olduğu için testler mesajlara değil **ortak modele**
yazılır: `bench.signals` (Signals katmanı; API ayrıntısı `09`). Hangi variant'ın koşacağını istasyon seçer;
test kodu değişmez.

```
test           signals.status.wait(mode=2), signals.command.set(mode_req=4)     (variant bilmez)
Signals        ortak model  <->  Variant("A") / Variant("B") eşlemesi
Comm           A: status_a, command_a (rs422.p1)   B: status_b1..b6, command_b1..b4 (mil1553.1)
```

Variant yoksa (tek arayüz) Signals gerekmez; testler mesajları doğrudan kullanır.

## 1. Projeyi kur

| Dosya | İçerik |
|---|---|
| `dev/signals/model.py` | Ortak model: `class Status(Group)`, `class Command(Group)` (ctypes; iç içe yapı, dizi olabilir) |
| `dev/signals/variant_a.py` | A'nın mesajları + `VARIANT_A = Variant("A", status=From(...), command=To(...))` |
| `dev/signals/variant_b.py` | B'nin mesajları + `VARIANT_B = Variant("B", ...)` |
| `dev/signals/__init__.py` | `DevSignals = Interface(inputs={"status": Status}, outputs={"command": Command}, variants=[VARIANT_A, VARIANT_B])` |
| `dev/channels.py` | İki variant'ın hatları birlikte (`rs422.p1`, `mil1553.1`); istasyonda olmayanlar düşer |
| `pyproject.toml` | `[tool.asl] signals = "dev.signals:DevSignals"` |

```python
VARIANT_A = Variant("A", status=From(status_a, at="body"), command=To(command_a, at="body"))
VARIANT_B = Variant("B",
    status=From(status_b1, status_b2, status_b3, status_b4, status_b5, status_b6,
                rename={"temp": "temps", "volt_lo": "voltages[0:8]", "volt_hi": "voltages[8:16]",
                        "counters_lo": "counters[0:12]", "counters_hi": "counters[12:24]"},
                convert={"nav.speed": (lambda raw: raw // 2, lambda v: v * 2)},   # (okurken, yazarken)
                absent=["serial"],                    # B'de yok: okuyan test @variant("A")
                sync=Key("cycleCounter")),            # aynı sayaçlı 6 parça = bir kayıt
    command=To(command_b1, command_b2, command_b3, command_b4,
               rename={"gains_lo": "gains[0:8]", "gains_hi": "gains[8:16]"},
               key="cycleCounter", last=command_b1, send="all"))   # b1 en son gider (DUT onu tetik sayar)
```
Aynı adlı alanlar kendiliğinden eşlenir; yalnızca farkı yaz (`rename`, `convert`, `absent`, `ignore`).
Bölünmüş giriş için `sync` (`"latest"`, `Key`, `Window`, `Last`), bölünmüş çıkış için `key` / `last` (`09`).

Eşlemeyi donanımsız denetle (her variant için eksik / fazla / çift alan tek hatada):
```python
def test_mapping():
    assert check_signals(DevSignals) == {"A": ["command", "status"], "B": ["command", "status"]}
```

## 2. Variant'ı seç

| Nerede | Nasıl |
|---|---|
| İstasyon dosyası | `variant = "B"` (en üstte); `pytest --station=sim_b`, unittest: `ASL_STATION=sim_b` |
| `[tool.asl]` | `variant = "A"` (istasyon vermezse varsayılan) |
| Klasik bench | `class LabB(Bench): variant = "B"` |
| Tek variant | Kendiliğinden seçilir |

Seçim yoksa ve birden fazla variant varsa bench açılmaz (`StationError: give variant = one of A, B`).
Bilinmeyen ad `SignalsError`. Seçilen variant: `bench.variant`, `signals.variant`, rapor `run.variant` ve
report.html Ortam sekmesi. Her variant için ayrı istasyon dosyası olur: `sim_a`, `sim_b`, `lab_a`, `lab_b`.

## 3. Ortak test yaz (iki variant'ta aynı)

```python
from asl_testing import Level, NotInVariant, Technique, check, spec, step, variant
from asl_testing.bench.dut import State

@spec(description="This test case verifies that; the DUT reaches mode 2 with valid PBIT on every variant.",
      requirements=["SRS-301"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])
def test_tc001_operational(signals, dut):
    with step("Durum", requirements=["SRS-301"]):
        dut.ensure(State.OPERATIONAL)
        rec = signals.status.wait(mode=2, since="test", timeout=2.0)
        check(what="Mode 2", expected=True, actual=rec is not None, fatal=True)
        check(what="PBIT", expected=1, actual=rec.value.pbit)

@spec(description="This test case verifies that; the DUT applies the submode command on every variant.",
      requirements=["SRS-302"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])
def test_tc002_command(signals, dut):
    with step("Komut", requirements=["SRS-302"]):
        dut.ensure(State.OPERATIONAL)
        signals.command.set(mode_req=4)                       # A: 1 mesaj, B: 4 parça
        rec = signals.status.wait(submode=4, timeout=1.0)
        check(what="Submode", expected=True, actual=rec is not None)
```
`pytest --station=sim_a` ve `--station=sim_b`: ikisi de geçer (denendi, strict mod).

## 4. Variant'a özgü test

```python
@variant("A")                                     # B'de SKIP ("variant B; the test is for A")
@spec(description="This test case verifies that; the DUT reports its serial number on variant A.",
      requirements=["SRS-303"], level=Level.HSI, technique=Technique.EP, preconditions=["DUT is OPERATIONAL"])
def test_tc003_serial(signals, dut):
    with step("Seri no", requirements=["SRS-303"]):
        dut.ensure(State.OPERATIONAL)
        signals.status.wait(mode=2, since="test", timeout=2.0)
        check(what="Serial", expected=b"SN-000123", actual=signals.status.value.serial)
```
- `@variant("A", "C")` birden fazla variant; sınıfa konursa bütün testleri.
- B'de olmayan alan okunursa `NotInVariant` (`absent=["serial"]`).
- Variant'a özgü ham mesaj: `signals.status.message(status_b1)` (bench'in nesnesi; `rt`, `subaddress` ...).
- `rec.complete` (B'de bütün parçalar aynı çevrimden mi), `rec.source("voltages")` (hangi mesajlardan).

unittest'te aynısı:
```python
class VariantTests(BenchTestCase):
    @variant("B")
    def test_tc004_no_serial_in_b(self):
        self.dut.ensure(State.OPERATIONAL)            # signals.status.value ilk kayıt gelene kadar None
        with self.assertRaises(NotInVariant):
            self.bench.signals.status.value.serial
```

## 5. DUT, simüle DUT ve DUT sınıfı

- `Dut` alt sınıfı durumu `signals` üzerinden okur / komutu `signals.command` ile verir: iki variant'ta tek kod
  (`examples/signals_project/dev/dut.py`).
- Simüle DUT (sim istasyonları): `signals.encoder("status").encode(model, key=n)` modeli variant'ın
  mesajlarına çevirir (B'de 6 parça), `signals.decoder("command").feed(msg)` gelen parçaları modele toplar.
  Bench `on_open`'da `FakeHttpComAdapter` ise kurar (`dev/benches.py`, `dev/sim_device.py`).

## 6. Yeni variant ekleme

1. `dev/signals/variant_c.py`: mesaj sınıfları + `VARIANT_C = Variant("C", ...)`.
2. `Interface(..., variants=[..., VARIANT_C])`; yeni hat varsa `dev/channels.py`'ye.
3. `check_signals(DevSignals)` geçmeli (`tests/test_mapping.py`).
4. `stations/sim_c.toml` (`variant = "C"`, hattı `via = "sim"`), gerçek istasyon `lab_c.toml`.
5. `pytest --station=sim_c`: ortak testler değişmeden geçmeli; C'ye özgü olanlar `@variant("C")`.

Kaynak: `asl_testing/signals/`, `asl_testing/testing/marks.py` (`variant`), `asl_testing/bench/bench.py` (`_select_variant`),
`examples/signals_project/` (README Türkçe), DESIGN Tasarım 13.
