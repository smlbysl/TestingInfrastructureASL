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

Türler (`asl_testing/bench/power.py`):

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
type = "cpx400dp"            # model: cpx400dp | genesys | n5700 | scpi | sim | "modül:Sınıf"
host = "10.0.0.5"            # transport = "tcp" (model varsayılanı, port 9221) | "serial" (com, baudrate, xonxoff) | "visa"
switch = [1, 2]              # on() 1 sonra 2'yi açar, off() ters sırada; yoksa hepsi
off_time = 2.0               # cycle() beklemesi
verify = true                # set'ten sonra geri oku

[power.output.1]             # bench açılırken yazılır; her reset'te bu değerlere döner
voltage = 28.0
current = 1.5
ovp = 32.0
```
`asl station check <ist>` bölümü bağlanmadan denetler (bilinmeyen anahtar, çıkış no, aralık). Simülasyon:
`type = "sim"` (`outputs`, `max_voltage`, `max_current`). `[power]` yoksa `ManualPower`.

### Hazır modeller

| `type` | Cihaz | Bağlantı (varsayılan önce) | Ek anahtar |
|---|---|---|---|
| `cpx400dp` | CPX400DP, 2 çıkış 60 V / 20 A | tcp 9221; serial (RS-232 9600, `xonxoff = true`; USB sanal COM) | |
| `genesys` | Genesys GEN<V>-<A> (ör. GEN60-40, 60 V / 40 A), 1 çıkış | tcp 8003 (SCPI); visa `TCPIP::<ip>::INSTR`; serial (RS-232/485, Genesys protokolü, satır sonu CR) | `model = "GEN60-40"`, `address = 6` (seri), `protocol = "gen"\|"scpi"` (zorlamak için) |
| `n5700` | N5700 serisi (ör. N5765A, 30 V / 50 A), 1 çıkış | tcp 5025 (SCPI); visa (USB / GPIB / LAN). RS-232 yok | `model = "N5765A"`; tabloda olmayan model `max_voltage`, `max_current` |
| `scpi` | Ortak SCPI komutlarını alan herhangi tek çıkışlı kaynak | tcp 5025; visa; serial | `max_voltage`, `max_current`, `port` |

```toml
[power]                      # Genesys, LAN
type = "genesys"
model = "GEN60-40"
host = "10.0.0.6"

[power]                      # Genesys, seri (ön panelde RS-232/485, adres ve baud seçilir)
type = "genesys"
transport = "serial"
com = "COM7"
baudrate = 9600              # 1200 / 2400 / 4800 / 9600 / 19200
address = 6

[power]                      # N5765A, LAN (USB: transport = "visa", resource = "USB0::...::INSTR")
type = "n5700"
host = "10.0.0.7"
```
Genesys ve N5700'de gerilim OVP'nin ~%5 altına kadar ayarlanabilir: OVP'yi gerilimden önce yükselt, gerilimi
OVP'den önce düşür (`power.set` sırası: ovp, current, voltage). Seri Genesys her komuta "OK" ya da hata kodu
(C01, E01, E04 ...) döner; sürücü "OK" değilse `PsuError` verir.

## Güç kaynağı (model) arayüzü

| İmza | Amaç |
|---|---|
| `psu.set_voltage(out, V)` / `set_current(out, A)` / `set_ovp(out, V)` | Ayar (sınır aşımı gönderilmeden `PsuError`) |
| `psu.output(on, out=None)` / `is_on(out)` | Çıkış aç / kapat (None: hepsi) |
| `psu.measure(out) -> Reading` / `settings(out) -> Setting` | Ölçülen / ayarlı değer |
| `psu.identify()` / `close()` | Kimlik / kapat |
| `make_psu(settings)` | `[power]` sözlüğünden kaynak (bağlanmadan) |
| `Cpx400dp(transport=TcpTransport(host, 9221))`, `Genesys(transport, model="GEN60-40")`, `N5700(transport, model="N5765A")`, `ScpiPsu(transport, max_voltage=, max_current=)`, `SimPsu(outputs=2)` | Hazır modeller |
| `TcpTransport`, `SerialTransport`, `VisaTransport` | Bağlantı |

### Yeni model (tek dosya, başka dosyaya dokunulmaz)

Kütüphanede: `asl_testing/psu/<ad>.py`, içinde `@psu_type("<ad>") class X(Psu)`; dosya adı = tip adı olunca
istasyon `type = "<ad>"` ile dosyayı kendisi bulur (`__init__.py`'ye eklemek gerekmez, yalnızca dışa açmak
için). Kütüphane dışında: projede herhangi bir modül, istasyonda `type = "lab_psus.my_supply:MySupply"`
(sınıf `Psu` alt sınıfı olmalı; `@psu_type` gerekmez). Ek anahtarlar `keys = ("model", ...)` ile, kurucuya geçer.

Yazılacaklar: `_identify`, `_set_voltage`, `_set_current`, `_set_ovp`, `_output`, `_is_on`,
`_measure_voltage`, `_measure_current`, `_settings`; sınıf alanları `outputs`, `max_voltage`, `max_current`,
`default_transport`, `default_port`. Sınırlar bir ayara bağlıysa `rated(settings)` sınıf metodu (`check`
bağlanmadan denetlesin); seri protokol satırı CR ile bitiriyorsa `terminator_for(kind)` → `"\r"`.

SCPI konuşan kaynak: `ScpiPsu`'dan türet, yalnızca port / sınırlar / farklı yazılan komutlar
(`VOLTAGE`, `CURRENT`, `OVP`, `OUTPUT`, `MEASURE_VOLTAGE`, `MEASURE_CURRENT`) değişir (örnek `psu/n5700.py`).
Kendi metin protokolü olan: `Psu`'dan türet (örnek `psu/cpx400dp.py`, `psu/genesys.py` seri kısmı).
Test: modelin emülatörü `LineEmulator`'dan (`_one(komut) -> cevap`), bellekte `EmulatorTransport` ya da TCP
`serve()`; seri için `com = "socket://host:port"` (pyserial). Örnek `tests/test_psu_models.py`.

CPX400DP, Genesys ve N5700 komutları kılavuzlardan yazıldı, gerçek cihazda denenmedi (local AI işi L11).
AF-R400D için yayımlanmış programlama arayüzü bulunamadı; sürücü yok (ön panelde yalnızca güç anahtarı var):
`ManualPower` (popup) ya da röleyle `SwitchPower` kullanılır.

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

Kaynak: `asl_testing/bench/power.py`, `bench/manual.py`, `psu/` (`base.py`, `transport.py`, `scpi.py`, `cpx400dp.py`,
`genesys.py`, `n5700.py`, `sim.py`), `examples/station_project/stations/*.toml`,
`examples/station_project/dev/benches.py`.
