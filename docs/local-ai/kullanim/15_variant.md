# Variant'lar

Bir cihazın birden fazla variant'ı varsa (ör. A: RS422 tek mesaj, B: MIL-1553 birkaç mesaj) hangisinin takılı olduğunu
istasyon söyler. Bench yalnızca o variant'ın mesaj nesnelerini kurar. Variant'sız projede hiçbir şey gerekmez.

Çalışan örnek: `projects/variant_example/`. Yeni projede yerler `lib/project/variants.py`, `lib/icd/signals.py`,
`lib/icd/variant_a/`, `lib/icd/variant_b/`.

```toml
variant = "B"                # stations/lab_b.toml: ilk [bölüm]den ÖNCE

[interfaces]
"mil1553.p1" = { via = "sim", protocol = "mil1553", interface = 1 }
```

```python
# lib/project/variants.py
VARIANTS = {"A": "lib.icd.variant_a.signals:SignalsA", "B": "lib.icd.variant_b.signals:SignalsB"}

# lib/icd/variant_b/signals.py
class SignalsB(DeviceSignals):              # DeviceSignals(Signals): ortak adlar, lib/icd/signals.py
    def build(self):
        self.status = status_b1(RT, 1)      # nesneler burada; modül düzeyinde DEĞİL
        self.command = command_b1(RT, 11)

# fixtures.py: iki header da verilir
Bench(STATION, Channels, [ProjectBase, Bus1553], variants=VARIANTS, ...)
```

| Öğe | Amaç |
|---|---|
| `Signals` | Variant başına alt sınıf; `build()` mesajları öznitelik olarak kurar (Bench açılırken, node ve DUT'tan önce) |
| `bench.variant` | İstasyondaki ad (`"B"`); variant yoksa `None` |
| `bench.signals` | Seçilen variant'ın nesnesi; yoksa `None` |
| `@variant("A")`, `@variant("A", "C")` | Test ya da sınıf yalnızca bu variant'larda koşar, diğerinde SKIP |
| `BenchTestCase.variants` | unittest'te aynı tablo |
| `[tool.asl] variants` | `"lib.project.variants:VARIANTS"`: arayüzün açtığı Bench ve istasyon kontrolü için |

- Atlama, `@after_event` ve `@precondition`'dan önce olur. Atlanan test traffic.csv ve spec.csv'ye yazılmaz, pytest
  raporunda nedeniyle SKIPPED görünür.
- Sınıfta ve testte ayrı `@variant` varsa ikisi de uymalı. Tabloda olmayan ad hatadır (yazım hatası testi sessizce atlatmasın).
- Mesaj sınıfları her yerden import edilebilir. Nesne modül düzeyinde kurulursa diğer variant'ta "okunmayan kanal" hatası çıkar.
- Testte aynı mesajdan yeni nesne yaratma: kayıtta `bench.signals`'takinin yerini alır, o artık paket almaz.
- İki variant'ı koşmak iki koşudur: `ASL_STATION=stations/sim_a.toml`, sonra `sim_b.toml`.

`signals_class(name, variants)` istasyondaki adı sınıfa çevirir (Bench ve istasyon kontrolü kullanır); `variants_of(test)`
ve `skip_other_variant(test, current, known)` Bench'in atlama kararıdır.

**Henüz yok:** bölünmüş mesajları tek ad altında okuma / gönderme (`signals.status.mode` B'de yalnızca `status_b1`'in
alanı), DUT / node / kurallarda grup adı, arayüzde variant seçimi. Sıradaki adımlar: `docs/FAZLAR.md` Faz 12.
