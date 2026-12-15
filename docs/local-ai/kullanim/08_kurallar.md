# Kurallar (rule)

Kural, test sürerken arka planda geçerli olması gereken koşuldur (CANoe constraint gibi). İhlal testi
durdurmaz; test bitince sonucu belirler. pytest ve unittest'te aynı yazılır.

| Severity | Sonuç |
|---|---|
| `"fail"` (varsayılan) | Test FAIL (gövde geçse de) |
| `"error"` | Test ERROR (ortam: hat koptu) |
| `"warn"` | Yalnızca raporda |

## Nereden gelir

| Kaynak | Kapsam |
|---|---|
| `Bench.default_rules()` | Her test (varsayılan `Integrity`, `ExtraBytes`, `NoUnknown`, `LinkOk`) |
| `@use_rules(...)` (test, sınıf) / `@pytest.mark.rules(...)` (modül, test) | Bu testler |
| `rules.add(...)` (testte) | Bu test |
| `when(lambda: ...).then(kural)` | Koşul doğruyken |

## Hazır kurallar (`asl_testing.testing.rules`)

| İmza | Amaç |
|---|---|
| `Integrity()` | Geçersiz paket yok (CRC, boy) |
| `ExtraBytes(channel=None, severity="warn")` | Paket mesajdan uzun geldi (kabul edilir; varsayılan yalnızca uyarı, `"fail"` ile FAIL) |
| `NoUnknown()` | Tanımsız paket yok |
| `LinkOk()` | `LinkError` yok (severity error) |
| `Periodic(msg, period, tolerance=0.2)` | Periyotla gelir |
| `Received(msg, within)` / `NotReceived(msg, during=None)` | Süre içinde gelir / gelmez |
| `Sent(msg)` / `NotSent(msg)` | Test boyunca gönderilir / gönderilmez |
| `Counter(msg, field, step=1, wrap=None)` | Sayaç birer artar |
| `Range(msg, field, lo, hi)` / `InList(msg, field, values)` / `NotInList(...)` | Alan aralıkta / listede |
| `Invariant(msg, condition)` / `Forbid(msg, condition)` | Her pakette doğru / hiçbir pakette doğru değil |
| `Custom(name, fn, events=...)` | Olay fonksiyonu |

`msg` bir nesne (yalnızca o nesne) ya da sınıf (her nesnesi). Kural adı = sınıf adı küçük harf
(`"counter"`); `name=` başka ad verir. Hepsi `severity=` alır.

## Kendi kural sınıfın (durumlu kurallar)

`@rule` yetmiyorsa (durum, test sonu kararı) `Rule` / `MessageRule` alt sınıfı:
```python
class MaxGap(MessageRule):                       # adı "maxgap"; severity sınıf alanı ya da severity=
    def __init__(self, msg, gap, **kw):
        super().__init__(msg, **kw); self.gap = gap
    def start(self):                             # test başı / askıdan dönüş: durumu sıfırla
        super().start(); self.last = None; self.worst = 0.0
    def on_event(self, ev):                      # events = (MessageReceived,) varsayılan
        if not self.matches(ev):
            return None
        if self.last is not None:
            self.worst = max(self.worst, ev.host_time - self.last)
        self.last = ev.host_time                 # ihlalse sebep metni döndür
    def finish(self):                            # test sonunda: sebepler listesi
        return [f"gap {self.worst:.3f} s > {self.gap} s"] if self.worst > self.gap else []
```

## Kendi kuralın: `@rule`

`@rule(msg=None, *, events=(MessageReceived,), name=None, severity=None)`: fonksiyon ihlal sebebini döndürür
(None / True: sorun yok).
```python
@rule(ctrl_status)                                   # her geçerli paket; fn değerleri alır
def mode_known(values):
    if values.mode not in (0, 1, 2, 3, 7):
        return f"unknown mode {values.mode}"

@rule(events=[InvalidReceived], severity="warn")     # mesajsız: fn olayı alır
def report_invalid(event):
    return f"invalid packet on {event.channel}"
```

## Testte

| İmza | Amaç |
|---|---|
| `@use_rules(kural, ...)` | Test / sınıf için kural ekle |
| `@allow("integrity")` / `rules.allow(ad)` | Bu testte yalnızca uyarır (bilerek bozuk paket) |
| `rules.add(*kurallar)` | Testte kural ekle |
| `with rules.suspended("counter"):` | Blok içinde kapalı |
| `rules.expect_violation("integrity", count=1)` | Bu ihlal olmalı (olmazsa FAIL) |
| `rules.violations(ad=None)` | Şu ana kadarki ihlaller |
| `@precondition(fn, scope="test")` | Gövdeden önce `fn(bench)`; False / istisna → ERROR (FAIL değil). `scope="suite"` / `"run"`: grupta / koşuda bir kez; hazırları `power_on`, `dut_state(State.X)` (`14`) |

`with bench.for_suite():` içinde eklenen kural grubun bütün sonraki testlerinde geçerli olur (`rules.defaults`).

```python
@use_rules(mode_known)
class TestModes(BenchTestCase):              # pytest sınıfı / fonksiyonu da aynı
    @allow("integrity")
    def test_bad_crc(self):
        bad = bytearray(ctrl_status().pack()); bad[-1] ^= 0xFF
        self.adapter.inject(DevChannels.CTRL, bytes(bad))

def test_counter(comm, rules):
    status = ctrl_status()
    rules.add(Counter(status, "messageCounter", wrap=256), Periodic(status, 0.1))
    with rules.suspended("counter"):
        ...                                    # sayaç bilerek atlıyor

def test_only_while_running(comm, rules, dut):
    rules.add(when(lambda: dut.state is State.OPERATIONAL).then(Range(ctrl_status, "mode", 2, 3)))
```

Kuralın kendisi hata verirse (istisna) test ERROR olur (`rule crashed`); öteki kurallar olayı yine görür.
Test sonunda kurallar olayların işlenmesini `RuleEngine.flush_timeout` (5 s) kadar bekler; yetişmezse karar
eksik sayılır, test ERROR (çok yoğun koşuda `rules.flush_timeout` büyütülebilir).

Sonuç `report.json`'da test başına `rules` (aktif, izinli, askıda, ihlaller); trace'te ihlal kayıtları.

Kaynak: `asl_testing/testing/rules.py`, `asl_testing/testing/marks.py`, `examples/usage/test_usage_pytest.py` bölüm 4,
DESIGN 9.3, 10.1.
