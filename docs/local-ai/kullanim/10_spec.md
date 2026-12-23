# @spec

`@spec(id="", requirements=(), description="", type="", priority="", **diğer)` → testin kimliği. Test fonksiyonu,
metodu ya da sınıfı üstüne; sınıfın alanları tüm testlerine geçer, testin kendi alanı kazanır.

```python
@spec(id="TC-EX-01", requirements=["SRS-101", "SRS-102"], description="IBIT on command",
      type="normal", priority="high", level="system")
def test_ibit(bench):
    bench.dut.ensure(); bench.dut.request("IBIT", timeout=1.0)
```

- Test başında log satırları (`log.info`): rapor ilk adımın altında gösterir.
- Koşu klasörü varsa `spec.csv`'ye test adı, alanlar ve sonuç yazılır.
- `id` DOORS aktarımının anahtarıdır, sonradan değiştirme ([16_rapor_doors.md](16_rapor_doors.md#anahtar-key)).
- pytest ve unittest için aynı.

| İmza | Amaç |
|---|---|
| `Spec(id, requirements, description, type, priority, extra)` | Alanlar |
| `spec_of(test) -> Spec \| None` | Testin birleşmiş spec'i |
| `format_lines(s) -> list[str]` | Log satırları (tek yer) |
| `use_format(fn)` | Satır biçimini değiştir (`None`: varsayılan) |
| `csv_row(test_name, s, result)` | spec.csv satırı |

```python
from asl_testing.testing import spec
spec.use_format(lambda s: [f"Requirement: {r}" for r in s.requirements] + [f"Description: {s.description}"])
```

Arayüzde `@spec` alanları Tests & Steps → Testi düzenle ile değiştirilir ([12_arayuz.md](12_arayuz.md)).
