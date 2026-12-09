# Signals örnek projesi: iki variant, aynı testler

Bir DUT'un iki variant'ı var. Dış arayüzün içeriği aynı, taşındığı yol farklı:

| Variant | Hat | Durum (DUT → bench) | Komut (bench → DUT) |
|---|---|---|---|
| A | RS422 (`rs422.p1`) | 1 mesaj: `status_a`, gövde 236 bayt | 1 mesaj: `command_a`, gövde 116 bayt |
| B | MIL-1553 (`mil1553.1`, DUT RT 5) | 6 mesaj: `status_b1` .. `status_b6` | 4 mesaj: `command_b1` .. `command_b4` |

Testler mesajları değil **ortak modeli** görür: `bench.signals`. Ortak gereksinimlerin testleri bu yüzden bir kez
yazılır ve iki variant'ta da koşar. Hangi variant'ın koşacağını istasyon dosyası seçer (`variant = "B"`).

```
pytest                              sim_a: donanım yok, variant A
pytest --station=sim_b              sim_b: donanım yok, variant B (aynı testler)
pytest --station=lab_a              HttpCom + RS422 + güç kaynağı
pytest --station=lab_b              HttpCom + MIL-1553, güç operatörde
python -m unittest discover -s tests            (ASL_STATION=sim_b ...)
```

## Signals hangi katmanda?

```
 testler (pytest / unittest)        bench.signals.status.wait(mode=2), bench.signals.command.set(...)
 ─────────────────────────────────
 Signals  (asl_testing/signals/)    ortak model, variant eşlemesi, birleştirme, geçmiş
 Bench    (bench.py)                istasyon, variant seçimi, reset / test penceresi, DUT, güç
 ─────────────────────────────────
 Comm     (comm.py)                 mesajlar, kanallar, adaptörler (HttpCom, seri, UDP)   ← değişmedi
```

Signals Comm'un üstünde, testlerin altında, Bench'in açtığı bir katmandır. Comm ve mesaj modeli değişmedi;
Signals mesajların `on_receive` / `send` kancalarını kullanır. Eski testler ve ham mesajlar aynen çalışır.

## Dosyalar

```
pyproject.toml                [tool.asl] project, channels, signals, bench, station
dev/
  settings.py                 bayt sırası, adresler, 1553 RT adresi
  types.py                    Length16, Counter8, Crc16 (RS422 başlığı)
  channels.py                 CTRL "rs422.p1" (A), BUS "mil1553.1" (B)
  project.py                  DevProject (RS422 başlığı), Dev1553 (rt, subaddress, wordCount)
  signals/
    model.py                  ORTAK MODEL: Status (Nav, diziler), Command
    variant_a.py              status_a / command_a, eşleme: tek kopya (at="body")
    variant_b.py              6 + 4 mesaj, eşleme: rename / convert / absent / sync=Key
    __init__.py               DevSignals = Interface(inputs, outputs, variants)
  dut.py                      DevDut: durumu Signals'tan okur (variant'tan bağımsız)
  sim_device.py               SimDut: modeli doldurur, variant'ın mesajlarını encoder üretir
  benches.py                  DevBench: DUT + (sim'de) simüle DUT
  station_tools.py, popups.py HttpCom istemcisi / INI biçimi, operatör popup'ları
stations/
  sim_a.toml, sim_b.toml      donanımsız, variant A / B
  lab_a.toml, lab_b.toml      HttpCom ile gerçek istasyon, variant A / B
tests/
  test_mapping.py             eşleme denetimi (donanımsız)
  test_pytest.py              ortak testler + @variant testleri
  test_unittest.py            aynısı unittest ile
```

## 1. Ortak model (`dev/signals/model.py`)

Model bir ctypes yapısıdır, iç içe yapı ve dizi içerebilir. Variant A'nın gövdesiyle aynıdır:

```python
class Body(Group, endian=ENDIAN): ...

class Status(Body):
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("submode", c_uint8),
                ("faults", c_uint32), ("uptime", c_uint32), ("nav", Nav),
                ("temps", c_int16 * 8), ("voltages", c_uint16 * 16), ("currents", c_uint16 * 16),
                ("counters", c_uint32 * 24), ("sw_version", c_char * 16), ("serial", c_char * 16)]
```

## 2. Variant'lar ve eşleme

Variant A'da gövde modelin kendisidir, eşleme tek bir kopyadır:

```python
class status_a(DevProject):
    _fields_ = [("body", Status), ("crc", Crc16)]

VARIANT_A = Variant("A", status=From(status_a, at="body"), command=To(command_a, at="body"))
```

Variant B'de aynı adlı alanlar kendiliğinden eşlenir; yalnızca farklar yazılır:

```python
VARIANT_B = Variant("B",
    status=From(status_b1, status_b2, status_b3, status_b4, status_b5, status_b6,
                rename={"temp": "temps", "volt_lo": "voltages[0:8]", "volt_hi": "voltages[8:16]",
                        "counters_lo": "counters[0:12]", "counters_hi": "counters[12:24]"},
                convert={"nav.speed": (lambda raw: raw // 2, lambda v: v * 2)},
                absent=["serial"],
                sync=Key("cycleCounter")),
    command=To(command_b1, command_b2, command_b3, command_b4,
               rename={"gains_lo": "gains[0:8]", "gains_hi": "gains[8:16]"},
               key="cycleCounter", last=command_b1, send="all"))
```

| Ayar | Anlamı |
|---|---|
| aynı ad | Mesaj alanı modelde aynı adla varsa (yapı ya da dizi bütünüyle) eşlenir. |
| `rename` | `"mesajdaki ad": "modeldeki yol"`; yol noktalı ve dilimli olabilir (`nav.lat`, `voltages[0:8]`). |
| `convert` | `"modeldeki yol": (okurken, yazarken)`: birim / ölçek farkı. |
| `absent` | Modelin bu variant'ta olmayan kısmı; okunursa `NotInVariant`. |
| `ignore` | Mesajın modelde karşılığı olmayan alanı. Başlık, uzunluk, sayaç, CRC ve `Key` alanı kendiliğinden atlanır. |

Eşleme bench açılırken derlenir ve denetlenir. Eksik, fazla ya da iki kez eşlenen alanlar tek hata mesajında
listelenir. Aynı denetim donanımsız da koşar: `tests/test_mapping.py`, `check_signals(DevSignals)`.

## 3. Testte

```python
def test_status_reaches_operational(signals, operational):
    rec = signals.status.wait(mode=2, since="test", timeout=2.0)   # geçmişte geldiyse hemen döner
    s = rec.value                                                   # o anki tam model
    assert s.pbit == 1 and max(s.temps) < 850 and s.nav.quality == 2

def test_boot_sequence_in_history(signals, dut):
    dut.power_cycle(off_time=0.1)
    signals.status.wait(mode=2, timeout=2.0)
    first1 = signals.status.history.first(mode=1)                  # mode ilk ne zaman 1 oldu
    modes = [new for _, _, new in signals.status.history.changes("mode")]

def test_command_with_many_fields(signals, operational):
    signals.command.set(mode_req=4, nav_ref={"lat": 391234567}, limits=[100] * 16)   # B'de 4 mesaj

@variant("A")                                                      # B'de SKIP
def test_serial_number(signals, operational): ...
```

| Öğe | Amaç |
|---|---|
| `signals.status.value` | Son kaydın modeli (kopya). |
| `signals.status.wait(pred, timeout, since, **alanlar)` | Koşulu sağlayan ilk kayıt ya da `None`. `since`: `"now"` (varsayılan), `"test"`, bir `mark()`. |
| `signals.status.history` | `first`, `where`, `changes("mode")`, `values("uptime")`, `since(mark)`. Varsayılan pencere: test. |
| `signals.status.partial` | Parçalar geldikçe güncellenen model (senkronizasyonsuz). |
| `signals.status.message(status_b1)` | Bench'in ham mesaj nesnesi. |
| `rec.source("nav")`, `rec.time(..)`, `rec.age(..)`, `rec.complete` | Alanın hangi parçadan geldiği, ne kadar eski olduğu, grubun tamam olup olmadığı. |
| `signals.command.set(**alanlar)` / `send()` / `start(period)` / `stop()` | Komut: değişen (ya da bütün) parçaları yazar ve gönderir; periyodik. Test bitince değerler ve periyodik gönderim geri alınır. |
| `@variant("A")` | Test yalnızca o variant'ta koşar (pytest ve unittest). |

## 4. Bölünmüş mesajlarda senkronizasyon

B'de durum 6 mesajdan oluşur. `From(..., sync=...)` parçaların nasıl birleştirileceğini seçer:

| `sync` | Kayıt ne zaman oluşur |
|---|---|
| `"latest"` (varsayılan) | Her parça gelince; diğer alanlar son değerinde kalır. |
| `Key("cycleCounter")` | Sayacı aynı olan bütün parçalar gelince (bu projede). Eksik grup `complete=False`. |
| `Window(0.05)` | Bütün parçalar 50 ms içinde gelince. |
| `Last(status_b6)` | Çevrimi kapatan parça gelince. |

Simüle DUT'ta iki senaryo bunu gösterir (`tests/test_pytest.py`): `sim.drop = "status_b3"` bir parçayı her
ikinci çevrimde düşürür ve o kayıtlar `complete=False` olur; `sim.shuffle = True` parçaları karışık sırayla
gönderir, buna rağmen aynı sayaçlı parçalar tek kayıt olur.

## 5. İstasyon ve variant seçimi

```toml
# stations/lab_b.toml
variant = "B"

[httpcom]
url = "http://127.0.0.1:8080"
client = "dev.station_tools:make_client"
...

[interfaces]
"mil1553.1" = { via = "httpcom", card = 0 }
```

İstasyon yalnızca kendi variant'ının hattını yazar. `channels` iki variant'ın hatlarını içerse de bench diğer
variant'ın hattını kendiliğinden düşürür, 1553 mesaj tabanını (`Dev1553`) da kendisi ekler. Klasik yolda
(istasyon dosyası olmadan) `Bench` alt sınıfına `signals = DevSignals` ve `variant = "B"` yazılır.

## 6. Simüle DUT ve DUT tek yazılır

`SimDut` modeli doldurur, `bench.signals.encoder("status").encode(model, key=n)` o variant'ın mesajlarını
üretir (A'da 1, B'de 6). Gelen komutu `bench.signals.decoder("command").feed(mesaj)` modele çevirir. `DevDut`
modu `signals.status.partial` ile okur ve IBIT'i `signals.command.set(command=1)` ile ister. Üçü de iki variant'ta
aynı kodla çalışır.
