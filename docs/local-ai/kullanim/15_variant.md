# Variant'lar

Testler ve ortak kod bir kez yazılır; variant'ların bütün farkları tek tabloda durur. Hangisinin takılı olduğunu istasyon
söyler. Variant sayısı, adı ve hattı serbesttir. Variant'sız projede hiçbir şey gerekmez.

Çalışan örnek: `projects/variant_example/` (A, B, C). Yeni projede yerler: `lib/project/variants.py`,
`lib/icd/signals.py`, `lib/icd/variant_a/`, `lib/icd/variant_b/`.

```python
# lib/project/variants.py
VARIANTS = {
    "A": Variant(signals="lib.icd.variant_a:SignalsA", values={"boot_time": 3.0, "temp_max": 85}),
    "B": Variant(signals="lib.icd.variant_b:SignalsB", values={"boot_time": 5.0, "temp_max": 70},
                 dut="lib.project.dut:DutB", rules="lib.project.rules:rules_b"),
    "C": Variant(base="A", values={"temp_max": 95}),      # A ile aynı, tek sınır farklı
}

# fixtures.py
Bench(STATION, Channels, [ProjectBase], variants=VARIANTS, ...)

# test: her variant'ta aynı
def test_boot_time(bench):
    bench.dut.restart()
    bench.dut.ensure()
    verify_less(bench.dut.last_boot.to_ready, bench.values.boot_time, "Boot time")
```

```toml
variant = "B"                # stations/lab_b.toml: ilk [bölüm]den ÖNCE
```

| `Variant(...)` | Anlamı (hepsi isteğe bağlı, adıyla yazılır) |
|---|---|
| `signals` | Mesajlar: `Signals` alt sınıfı. Yoksa `bench.signals` `None` |
| `values` | Sınır, süre, adres: `bench.values.<ad>`, salt okunur. Adlar bütün variant'larda aynı olmalı, eksik ad Bench kurulurken hata |
| `dut` | DUT sınıfı, istasyonun `[dut]`'unun yerine |
| `rules` | Yalnızca bu variant'ın kuralları; ortak kurallara eklenir (liste ya da fonksiyon) |
| `base` | Başka bir variant'tan başlar. `values` ad ad birleşir; yazılan `signals`, `dut`, `rules` base'dekinin yerini alır |

`"modül:ad"` yaz: yalnızca seçilen variant'ınki import edilir. Hat, node ve güç farkı tabloya değil istasyon dosyasına yazılır.

## Sinyaller: ortak ad, variant'ın mesajı

Testin gördüğü adlar bir kez yazılır. Cihazdan gelen veri `RxGroup`, cihaza giden `TxGroup`'tur: değerlerin bir ya da
birkaç mesajda olması testi değiştirmez.

```python
# lib/icd/signals.py
class Status(RxGroup):
    mode: int
    temp: float
    serial: int

class Command(TxGroup):
    mode_req: int
    temp_limit: float

class DeviceSignals(Signals):
    status: Status
    command: Command

# lib/icd/variant_a/__init__.py: alan adları aynı, eşleme yok
class SignalsA(DeviceSignals):
    def build(self):
        self.status = Status(status_a(DEV, TEST, 0x50))      # nesneler burada; modül düzeyinde DEĞİL
        self.command = Command(command_a(TEST, DEV, 0x51))

# lib/icd/variant_b/__init__.py: iki mesaj, yalnızca farklar yazılır
class SignalsB(DeviceSignals):
    def build(self):
        self.status = Status(status_b(DEV, TEST, 0x60), health_b(DEV, TEST, 0x61),
                             names={"mode": "op_state", "temp": Convert("temp_raw", read=lambda v: v / 10)},
                             missing=["serial"])
        self.command = Command(limit_b(TEST, DEV, 0x63), command_b(TEST, DEV, 0x62),    # bu sırayla gönderilir
                               names={"temp_limit": Convert("limit_raw", read=lambda v: v / 10,
                                                            write=lambda v: round(v * 10))})
```

| `names={ad: ...}` | Anlamı |
|---|---|
| `"op_state"`, `"nav.speed"` | Alan, yapı içindeki alan |
| `["volt_lo", "volt_hi"]` | Art arda tek liste |
| `Convert(kaynak, read=, write=)` | Ölçek. `RxGroup` `read`, `TxGroup` `write` ister (değeri geri okumak için `read` de) |
| `(health, "temp")` | Alan birden fazla mesajda varsa hangi mesaj nesnesi |

Test kodu (her variant'ta aynı):

| Kod | Sonuç |
|---|---|
| `signals.status.mode` | Son değer (salt okunur) |
| `signals.status.snapshot()` | Bütün son değerler birlikte |
| `signals.status.wait(mode=4, timeout=1.0, after=mark)` | `GroupRecord` ya da `None`; `after` yoksa şu andan sonrası |
| `signals.status.wait(lambda s: s.temp > 50)` | Koşul fonksiyonla |
| `verify_wait(signals.status, mode=4, timeout=1.0, after=mark)` | Aynı bekleme, doğrulama olarak: gelmezse FAIL ([05](05_dogrulama_log.md)) |
| `signals.status.history.first(mode=1, after=bench.test_mark)` | mode ilk ne zaman 1 oldu |
| `signals.status.history.where(mode=2)` | Hepsi, eskiden yeniye |
| `signals.status.history.changes("mode")` | `[0, 1, 2]` |
| `bench.event_record("powerup").history(signals.status).first(mode=1)` | Aynı sorgular `@after_event` kaydında ([07_onkosul_olay.md](07_onkosul_olay.md)) |
| `rec.seq`, `rec.timestamp`, `rec.host_time`, `rec.snapshot().temp` | Kayıt (`GroupRecord`, değerler `GroupValues`) |

| `signals.command.send(mode_req=4)` | Değerleri yazar, grubun bütün mesajlarını verilen sırayla bir kez gönderir; `False`: gönderilemedi |
| `signals.command.start(mode_req=1)`, `.stop()` | Periyodik; periyot mesajın kendisinden (`tx=Timing(0.1)` ya da `_timing`) |
| `signals.command.mode_req = 2`, `.set(a=1, b=2)` | Göndermeden yazar; birlikte değişmesi gerekenleri tek `set` ile |
| `signals.command.inject(Fault.bad_checksum(), times=1)` | Sonraki gönderim(ler)de grubun bütün mesajları bozuk ([01](01_mesajlar.md)); `None` kaldırır |

- `TxGroup`'a yazılan ve `play` ile verilen değerler ve başlatılan gönderim test (suite) sonunda geri alınır; sayaç ve CRC kaldığı yerden sürer.
- Alana sığmayan değer hatadır (300, bir baytta 44'e kesilmez) ve hiçbir şey yazılmaz. `80.0` tam sayı alana da yazılır.
- **Kural:** koşul, okuduğu değerlerden biri yeni gelince denenir ve okuduğu bütün değerler `after`'dan sonra gelmiş
  olmalıdır. `rec.snapshot()` o andaki son değerlerdir, `after`'dan önce gelmiş olabilir; taze olması gereken değeri
  koşula yaz: `lambda s: s.mode == 4 and s.temp < 70`.
- Geçmiş mesajların `rx_history`'sidir (mesaj başına son 64 paket). Uzun testte mesaj sınıfında `_history = 1000`.
- Bench açılırken bütün adlar denetlenir, hataların hepsi tek seferde yazılır. `DeviceSignals`'taki her ad `build()`'de
  verilmelidir; variant'ta yoksa `self.health = None`.
- Modül düzeyinde kurulan nesne diğer variant'ta "okunmayan kanal" hatası verir. DUT, node ve kurallarda sinyal adı yaz.
- Testte aynı mesajdan yeni nesne yaratma: kayıtta gruptakinin yerini alır, o artık paket almaz. Mesajın kendisi gerekirse
  `signals.status.messages`.
- Header'ı farklı variant'lar için bütün header sınıfları `projects` listesine verilir.

## DUT, node ve kurallar: sinyal adıyla

```python
class MyDut(Dut):
    heartbeat = "status"

    @on("status.mode")
    def read_mode(self, values):
        self.state = STATES.get(values.mode, "UNKNOWN")

class DeviceNode(Node):                                     # sim: her variant'ın cihazını oynar
    def play_status(self):
        self.bench.signals.status.play(mode=2, temp=60, serial=123)

    @on("command", MessageSent)
    def command(self, values):
        self.mode = values.mode_req

def project_rules():
    return [Range("status", "mode", 0, 7), Periodic("status", 0.1), NotReceived("fault")]
```

| Ad | Ne zaman gelmiş sayılır |
|---|---|
| `"status"` | Grubun **bütün** mesajları yeniden gelince bir kez. Biri kesilirse `heartbeat` LOST olur |
| `"status.mode"` | mode'u taşıyan mesaj gelince; diğer mesajları beklemez (periyotları farklıysa bunu kullan) |
| `Range` / `InList` / `Counter("status", "mode")` | `"status.mode"` gibi |
| `NotReceived("fault")` | Grubun **herhangi bir** mesajı ihlaldir |

- Variant'ta olmayan sinyal: `@on` çağrılmaz, kural denetlenmez (`rule.absent`), `heartbeat` hatadır. Hiçbir variant'ta
  olmayan ad Bench açılırken hatadır.
- `play(...)`: grubun bütün mesajları cihazdan gelmiş gibi varır. Verilmeyen ad son oynatılan değerinde kalır, variant'ta
  olmayan ad atlanır. Ölçekli alan için `Convert`'te `write=` gerekir. Aynı mesajı paylaşan iki grubun ikisi de o mesajı
  yollar; değerler ortaktır.

## Yalnızca bazı variant'ların testi

`@variant(has="status.serial")`: bu sinyali olan her variant'ta koşar, yeni variant eklenince teste dokunulmaz (tercih et).
`has="health"` bütün grup içindir. `@variant("A", "C")`: adıyla. İkisi birlikte `@variant("A", has=...)`; tek `@variant` yazılır.

Uymayan variant'ta test ya da sınıf SKIP olur. `@after_event` ve `@precondition`'dan önce
atlanır, traffic.csv ve spec.csv'ye yazılmaz. Sınıfta ve testte ayrı `@variant` varsa ikisi de uymalı. Tabloda olmayan ad
ya da hiçbir variant'ta olmayan sinyal hatadır. `base` burada sayılmaz: `@variant("A")` testi C'de koşmaz.

| Öğe | Amaç |
|---|---|
| `bench.variant` | İstasyondaki ad (`"B"`); variant yoksa `None` |
| `bench.signals`, `bench.values` | Seçilen variant'ın mesajları ve değerleri |
| `BenchTestCase.variants` | unittest'te aynı tablo |
| `[tool.asl] variants` | `"lib.project.variants:VARIANTS"`: arayüzün açtığı Bench ve istasyon kontrolü için |

Bütün variant'ları koşmak istasyon başına bir koşudur (örnek projede `ASL_STATION=.../sim_b.toml`).

İç işleyiş: `select_variant(name, variants)` tabloyu denetler, `base`'i doldurur; `signals_class()`, `dut_class()`,
`rule_list()` seçilenin yazdıklarını yükler; `Values` `bench.values`'tır. `variants_of(test)` ve
`skip_other_variant(test, bench)` Bench'in atlama kararıdır.

`RxGroup.names()` / `declared()` variant'ın sahip olduğu / sınıfta yazılı adlar, `problems()` ad denetimi, `Signals.has(yol)`
`@variant(has=)` kararıdır. `Signals.groups()`, `values_now()` / `put_back()` Bench'in geri almasıdır. `Signals.arrivals(yol)` →
`Arrivals` (`see(event)`, `start()`): `@on` ve kuralların saydığı gelişler; `join`, `play_message` iç yardımcılardır. Ortak taban
`Group`'tur. `declared_names(cls, base)` yazılı adları okur. `group.history` bir `GroupHistory`,
`variants_of` sonucu `Mark(names, has)` listesidir.

`Signals.make()` mesajları kurar ve adları denetler, `attach()` buna Bench bağlantısını ekler; `channels()` mesajların
kanal adlarıdır. Arayüzde seçim: [12_arayuz.md](12_arayuz.md#variant-alanı); yeni proje: [13_proje_yapisi.md](13_proje_yapisi.md#sihirbaz).

Gerçek cihazda denenmedi.
