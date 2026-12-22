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

## Mesajlar

```python
# lib/icd/variant_b/__init__.py
class SignalsB(DeviceSignals):              # DeviceSignals(Signals): ortak adlar, lib/icd/signals.py
    def build(self):
        self.status = status_b(DEV, TEST, 0x60)      # nesneler burada; modül düzeyinde DEĞİL
        self.command = command_b(TEST, DEV, 0x62)
```

- Modül düzeyinde kurulan nesne diğer variant'ta "okunmayan kanal" hatası verir. DUT, node ve kurallarda bu yüzden nesne
  değil mesaj **sınıfı** yaz: `heartbeat = status_b`, `@on(status_b)`, `Range(health_b, "voltage", 20, 32)`.
- Testte aynı mesajdan yeni nesne yaratma: kayıtta `bench.signals`'takinin yerini alır, o artık paket almaz.
- Header'ı farklı variant'lar için bütün header sınıfları `projects` listesine verilir.

## Yalnızca bazı variant'ların testi

`@variant("A")`, `@variant("A", "C")`: test ya da sınıf diğerlerinde SKIP. `@after_event` ve `@precondition`'dan önce
atlanır, traffic.csv ve spec.csv'ye yazılmaz. Sınıfta ve testte ayrı `@variant` varsa ikisi de uymalı. Tabloda olmayan ad
hatadır. `base` burada sayılmaz: `@variant("A")` testi C'de koşmaz.

| Öğe | Amaç |
|---|---|
| `bench.variant` | İstasyondaki ad (`"B"`); variant yoksa `None` |
| `bench.signals`, `bench.values` | Seçilen variant'ın mesajları ve değerleri |
| `BenchTestCase.variants` | unittest'te aynı tablo |
| `[tool.asl] variants` | `"lib.project.variants:VARIANTS"`: arayüzün açtığı Bench ve istasyon kontrolü için |

Bütün variant'ları koşmak istasyon başına bir koşudur (örnek projede `ASL_STATION=.../sim_b.toml`).

İç işleyiş: `select_variant(name, variants)` tabloyu denetler, `base`'i doldurur; `signals_class()`, `dut_class()`,
`rule_list()` seçilenin yazdıklarını yükler; `Values` `bench.values`'tır. `variants_of(test)` ve
`skip_other_variant(test, current, known)` Bench'in atlama kararıdır.

**Henüz yok:** alan adı ya da ölçeği farklı, birkaç mesaja bölünmüş verileri tek ad altında okuma / gönderme (şimdilik
mesajlarda alan adlarını aynı tut), `@variant(has=...)`, DUT / node / kurallarda sinyal adı, arayüzde variant seçimi.
Sıradaki adımlar: `docs/FAZLAR.md` Faz 12.
