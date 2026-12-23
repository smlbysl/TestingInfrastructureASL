# Güç

`bench.power` → istasyonda `[power]` varsa `PsuPower`, yoksa `ManualPower` (operatöre sorar).

## `[power]`

```toml
[power]
type = "cpx400dp"          # cpx400dp, genesys, n5700, scpi, sim ya da "modül:Sınıf"
host = "192.168.1.60"      # ya da transport ayarları (seri / visa)
switch = [1]               # aç / kapa yapılan çıkışlar (varsayılan: hepsi)
off_time = 1.0             # cycle'da kapalı kalma süresi
[power.output.1]
voltage = 28.0
current = 3.0
ovp = 32.0
```

Kapsam ve kural: aç / kapa geri alınmaz, `set()` geri alınır ([03](03_bench_kapsamlar.md#kapsamlar)).

`open()` çıkış değerlerini yazar ama çıkışı AÇMAZ; `close()` çıkışları olduğu gibi bırakır.

## PsuPower

`PsuPower(psu, outputs=None, defaults=None, off_time=1.0)`; `PsuPower.from_station(settings)` istasyondan kurar.

| İmza | Amaç |
|---|---|
| `on()`, `off()` | Anahtarlı çıkışlar sırayla açılır / ters sırayla kapanır |
| `cycle(off_time=None)` | Kapat, bekle, aç |
| `set(voltage=None, current=None, ovp=None, output=None)` | Değer yazar (kapsam sonunda geri yazılır) |
| `measure(output=None) -> dict` | `{çıkış: Reading(voltage, current)}` |
| `is_on`, `off_time`, `psu` | Son komut, süre, cihazın kendisi |
| `mark()`, `restore()`, `open()`, `close()` | Altyapı kullanır |

```python
bench.power.on()                         # measure() kapalı çıkışta 0 okur
bench.power.set(voltage=24.0)            # test sonunda 28.0 geri yazılır
verify_approx(bench.power.measure()[1].voltage, 24.0, 0.5, "Supply voltage")
bench.power.cycle()                      # aç / kapa geri alınmaz
```

## ManualPower ve operatör

`ManualPower()` → `on()` / `off()` / `cycle()` operatöre Evet/Hayır sorar; "Hayır" testi FAILED yapar.
`set()` ve `measure()` `NotImplementedError` verir (elle güçte yalnızca aç / kapa).

`asl_testing.bench.manual`: `ask(question) -> bool` (varsayılan tkinter penceresi), `use(fn)` → kendi pencereni
ver (`fn(question) -> bool`). Arayüzde soru sayfada çıkar.

```python
from asl_testing.bench import manual
manual.use(lambda q: input(q + " [y/n] ") == "y")      # fixtures.py: konsoldan sor
```
