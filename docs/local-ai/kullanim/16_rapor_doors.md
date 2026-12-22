# Koşu raporu ve DOORS aktarımı

Test bir kez yazılır; adımları, beklenen sonuçları ve gereksinimleri test dosyasından okunur, sonucu koşudan gelir.

| Çıktı | Ne zaman | Ne içerir |
|---|---|---|
| `results.jsonl` | Koşarken, koşu klasöründe (`log_dir`) | Test başına bir satır: adımlar, doğrulamalar, kural ihlalleri, log satırları |
| `report.html` | Koşu sonunda ya da `asl-report` | Testler, neden kaldı, adım tablosu, log analizi (paketler çözülmüş), gereksinimler, kurallar |
| `doors/test_cases.csv` | `asl-report` | Test durumu ve adım başına satır: metin, beklenen sonuç, gereksinim |
| `doors/test_results.csv` | `asl-report` | Aynı anahtarlarla PASS / FAIL / NOT RUN, gerçekleşen değer, not |
| `doors/trace.csv` | `asl-report` | Gereksinim, test durumu |
| `test_report.docx` / `test_procedure.docx` | `asl-report` / `--procedure` | Test durumu listesi, adım tabloları, izlenebilirlik |

pytest-reporter-html raporu ve `spec.csv` değişmedi; yanında çalışır.

## Komut

```
asl-report                     son koşu: report.html, test_report.docx, doors/*.csv
asl-report logs/runs/<koşu>    o koşu (eski koşu da olur, results.jsonl varsa)
asl-report --procedure         koşu gerekmez: test_procedure.docx, doors/test_cases.csv (procedure/ klasörüne)
asl-report --tests test_cases/test_a.py --out klasör --title "..."
```

Kurulum yenilenmeli (`pip install -e .[report]`; Word için python-docx). Komut yoksa: `python -m asl_testing.report`.

```toml
[tool.asl]
report = true                  # pytest koşusu bitince report.html kendiliğinden yazılır

[tool.asl.doors]
encoding = "cp1254"            # varsayılan "utf-8-sig"
[tool.asl.doors.columns]
"Expected Result" = "Beklenen Sonuç"      # sütun adı = modüldeki öznitelik adı
```

## Test nasıl yazılırsa ne çıkar

```python
@spec(id="TC-DEV-003", requirements=["SRS-104"], description="The identity answer carries the expected fields")
@precondition("operational")
def test_identity(bench):
    with step("Send the identity request"):                     # TC-DEV-003.S1
        verify_equal(bench.comm.wait_new(answer, timeout=1.0), 1, "Answer count")       # beklenen: Answer count == 1
    with soft_step("Check the identity fields"):                # TC-DEV-003.S2
        assert actual(answer.serial) == 40, "Serial number"     # beklenen: Serial number == 40
```

- Adım: `with step("...")` / `soft_step("...")`; iç içe adım `S1.1`. Adımsız test tek adım olur (açıklaması).
- Beklenen sonuç: `verify_*` (`verify_wait` süresiyle: `status: mode == 4 within 1.0 s`), `assert actual(x) == y, "ad"`, `bench.dut.request(...)`. Üçüncü argüman / mesaj adı olur.
- `@rules(...)`: "test boyunca" satırı (`.R`).
- `@spec` yoksa `@pytest.mark.requirement` / `description` okunur; `id` yoksa anahtar testin tam adıdır.
- Yardımcı fonksiyonun içindeki adım ve doğrulama prosedüre girmez (HTML'e girer). Başka dosyadaki taban sınıfın
  `@spec`'i de okunmaz.

## Sonuç eşlemesi

| Test | DOORS |
|---|---|
| PASSED | PASS |
| FAILED, ya da doğrulaması kalmış ERROR | FAIL |
| ERROR (önkoşul, bağlantı), SKIPPED, koşuda yok | NOT RUN, nedeni `Test Comment`'te |
| Testi durduran adımdan sonraki adımlar | NOT RUN |

Parametreli test tek test durumudur: biri kalırsa FAIL, biri koşmazsa NOT RUN.

## Anahtar (`Key`)

`TC-DEV-003`, `TC-DEV-003.S2`. İçe aktarmada mevcut nesne bununla bulunur, bu yüzden `@spec id` değişmemeli. Adım
numarası sıradandır: araya adım eklenince sonrakiler kayar, `test_cases.csv` yeniden aktarılmalı.

## Adımların kayda düşmesi

pytest-reporter-html'in `step`'i (2.6.0 ile denendi) ve onunla yazılmış `soft_step` kendiliğinden izlenir. Elle yazılmış
bir `step` iki çağrı ekler (örnek: `examples/report_demo/conftest.py`):

```python
from asl_testing import log
log.step_begin("Send")          # girişte
log.step_end("hata metni")      # çıkışta; "" = hatasız
```

Şirket modülünün `EXPECTED ...` / `ACTUAL ...` / `RESULT ...` satırları tek doğrulama olarak okunur
(`report/record.py`, `_EXPANDED`). Başka bir biçim yazıyorsa düzeltilecek yer orasıdır.

Kayıtları veri olarak almak: `log.Listener` (`on_check`, `on_note`, `on_rule`, `on_step_begin`, `on_step_end`),
`log.add_listener(l)` / `log.remove_listener(l)`. `log.writing()`: o an bir sink yazıyor.

## Denenmeyenler

- DOORS'a içe aktarma (gerçek DOORS'ta denenmedi).
- Şirket modülüyle gerçek koşu; satır biçimi belgesinden alındı.
