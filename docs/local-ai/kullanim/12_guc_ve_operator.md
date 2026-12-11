# Güç (PSU ya da operatör) ve operatör adımları

Test gücü tek arayüzle açar / kapatır: `bench.power`. İstasyonda güç kaynağı varsa o, yoksa operatör (popup),
simülasyonda simüle cihaz. Test değişmez; yalnızca istasyon / bench değişir.

## bench.power (her türde)

| İmza | Amaç |
|---|---|
| `power.on()` / `off()` / `cycle(off_time=1.0)` | Aç / kapat / kapat-bekle-aç (trace'e not düşer) |
| `power.is_on` | Son komut (`None`: henüz bilinmiyor) |
| `power.ensure_on() -> bool` / `read_on()` | Açık değilse aç, kapatma (ön koşul `power_on` bunu kullanır) / açık mı (PSU'da kaynağa sorar) |

Güç açık / kapalı durumu testten sonra geri alınmaz; testin istediği durumu ön koşul kurar (`14`). PSU değerleri
(`set`) test sonunda geri alınır; `bench.for_suite()` içinde verilen değer grup boyunca kalır.

Türler (`asl_testing/power.py`):

| Sınıf | Ne zaman |
|---|---|
| `PsuPower(psu, outputs=[1, 2], defaults={1: {"voltage": 28.0, "current": 1.5, "ovp": 32.0}}, off_time=2.0)` | Güç kaynağı (istasyonda `[power]`) |
| `ManualPower(manual, what="the DUT")` | Güç kaynağı yok: `manual.step("Turn ON ...")` popup'ı |
| `SwitchPower(fn)` | Başka her şey: `fn(on)` (röle, simüle cihaz) |
| `Power` | Yeni tür için taban: yalnızca `switch(on)` yazılır |

Yalnızca `PsuPower`'da:

| İmza | Amaç |
|---|---|
| `power.set(voltage=, current=, ovp=, output=None)` | Değer değiştir (varsayılan: anahtarlanan çıkışlar); test bitince testin başındaki değere döner |
| `power.measure(output=None) -> {çıkış: Reading(voltage, current)}` | Ölçüm |
| `power.psu` | Kaynağın kendisi (her çıkış) |

```python
def test_tc005_low_voltage(bench, comm, dut):          # comm: test penceresi (reset / geri alma) için şart
    bench.power.set(voltage=18.0)
    dut.power_cycle()
    measure(what="Supply Current", value=bench.power.measure(1)[1].current, high=1.5, unit="A")
```

## İstasyon dosyası `[power]`

```toml
[power]
type = "cpx400dp"            # model: cpx400dp | sim
host = "10.0.0.5"            # transport = "tcp" (model varsayılanı, port 9221) | "serial" (com, baudrate, xonxoff) | "visa"
switch = [1, 2]              # on() 1 sonra 2'yi açar, off() ters sırada; yoksa hepsi
off_time = 2.0               # cycle() beklemesi
verify = true                # set'ten sonra geri oku

[power.output.1]             # bench açılırken yazılır; her reset'te bu değerlere döner
voltage = 28.0
current = 1.5
ovp = 32.0
```
`asl-station check <ist>` bölümü bağlanmadan denetler (bilinmeyen anahtar, çıkış no, aralık). Simülasyon:
`type = "sim"` (`outputs`, `max_voltage`, `max_current`). `[power]` yoksa `ManualPower`.

## Güç kaynağı (model) arayüzü

| İmza | Amaç |
|---|---|
| `psu.set_voltage(out, V)` / `set_current(out, A)` / `set_ovp(out, V)` | Ayar (sınır aşımı gönderilmeden `PsuError`) |
| `psu.output(on, out=None)` / `is_on(out)` | Çıkış aç / kapat (None: hepsi) |
| `psu.measure(out) -> Reading` / `settings(out) -> Setting` | Ölçülen / ayarlı değer |
| `psu.identify()` / `close()` | Kimlik / kapat |
| `make_psu(settings)` | `[power]` sözlüğünden kaynak (bağlanmadan) |
| `Cpx400dp(transport=TcpTransport(host, 9221))`, `SimPsu(outputs=2)` | Hazır modeller |
| `TcpTransport`, `SerialTransport`, `VisaTransport` | Bağlantı |

Yeni model: `asl_testing/psu/<model>.py`, `@psu_type("ad") class X(Psu)`, `_identify`, `_set_voltage`,
`_set_current`, `_set_ovp`, `_output`, `_is_on`, `_measure_voltage`, `_measure_current`, `_settings` yazılır;
`outputs`, `max_voltage`, `max_current`, `default_transport`, `default_port` sınıf alanları. Örnek
`psu/cpx400dp.py`, test için `psu/sim.py` (`CpxEmulator` gerçek komutları taklit eder).
CPX400DP komutları kılavuzdan yazıldı, gerçek cihazda denenmedi (local AI işi L11).

## Operatör: bench.manual

| İmza | Amaç |
|---|---|
| `bench.manual.step(text)` | Operatör işi; OK'a basınca döner (trace'e yazılır) |
| `bench.manual.verify(question) -> bool` | Evet / Hayır; cevap trace'te |
| `Manual(ask=popup_ok, confirm=popup_yes_no)` | Projenin popup'ları (asl_testing'de yok, dışarıdan verilir) |
| `Manual.auto(answer=True)` | Simülasyon / gözetimsiz koşu: hemen OK, hep `answer` |

İstasyonda:
```toml
[manual]
ask = "dev.popups:ask"           # ask(text) -> None
confirm = "dev.popups:confirm"   # confirm(question) -> bool
# ya da: auto = true
```
Hiçbiri yoksa konsol (`pytest -s` gerekir). Klasik bench'te `create_manual()` / `create_power()` override.

```python
check(what="LED Green", expected=True, actual=bench.manual.verify("LED yeşil mi?"))
```

Kaynak: `asl_testing/power.py`, `manual.py`, `psu/`, `examples/station_project/stations/*.toml`,
`examples/station_project/dev/benches.py`.
