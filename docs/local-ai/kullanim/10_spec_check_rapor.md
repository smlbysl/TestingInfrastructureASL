# @spec, step, check, strict mod ve raporlar

Test standardına göre (DESIGN Tasarım 14). Eski testler aynen koşar; zorunluluklar yalnızca strict modda.

## Test adı ve kimlik

Dosya + `test_tcNNN_<amaç>` → kimlik: `test_dev_modes.py::test_tc004_mode_command` → `DEV_MODES-TC004`.
`id` yazılmaz (verilirse o geçer); `tcNNN` yoksa pytest node id. Parametreli testler aynı kimliği paylaşır.

## `@spec`

`spec(id="", title="", description="", requirements=(), level=None, technique=(), kinds=(Kind.NORMAL,),
preconditions=(), postconditions=(), priority=Priority.MEDIUM, suite="", version="", history=(), author="",
notes="", extra=None)`: test durumu bilgisi; pytest fonksiyonu ve unittest metodunda aynı.

```python
@spec(description="This test case verifies that; the DUT reports mode 2 within 1 s after a mode command.",
      requirements=["SRS-101", "SRS-102"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DUT is OPERATIONAL"], suite="Modes",
      history=[Change("1.0", "2026-10-02", "İlk sürüm")])
def test_tc001_mode_command(comm, dut): ...
```

| Enum | Değerler |
|---|---|
| `Level` | `LLR`, `SWI`, `HSI`, `SYS` |
| `Technique` | `EP`, `BVA`, `DOMAIN`, `DECISION_TABLE`, `STATE_TRANSITION`, `SCENARIO`, `COMBINATORIAL`, `FUNCTIONAL`, `FAULT_INJECTION`, `TIMING`, `ERROR_GUESSING`, `METAMORPHIC`, `RANDOM` |
| `Kind` | `NORMAL`, `ROBUSTNESS` |
| `Priority` | `HIGH`, `MEDIUM`, `LOW` |

`Change(version, date, text, requirement="")`: geçmiş satırı; `requirement="SRS-104 rev B"` testin o gereksinimin
hangi revizyonunu izlediğini söyler (dışa aktarımdaki `revision` ile karşılaştırılır, rapor `impact`).
Metin de olur (`level="HSI"`, `technique=["BVA"]`). Bilinmeyen alan `TypeError`. Projenin kendi denetimi:
`spec.validators.append(fn)` (`fn(Spec) -> hata metni | None`).

## `step`

`with step(title="", requirements=()):` testin bir adımı. Test, standarttaki test adımları gibi sıralı
`with step` bloklarına bölünür; bloğun içindeki her doğrulama (check / verify / measure / expect / require),
gönderim, bekleme ve kural ihlali o adıma yazılır.

- `requirements`: bu adımın doğruladığı gereksinimler; testin `@spec` gereksinimlerinin alt kümesi olmalı
  (değilse `StepError`). Boş: testinkiler (strict modda zorunlu).
- Adım, içindeki doğrulamalardan biri başarısızsa başarısızdır; blok içinde istisna olursa adım "fail" olarak
  kapanır ve istisna devam eder. Soft check'ten sonra sonraki adımlar yine koşar (test sonda FAIL).
- Strict modda her adımda en az bir doğrulama olmalı; doğrulama adım dışında yazılamaz.
- İç içe adım kullanma; bir test = sıralı adımlar.

```python
@spec(description="This test case verifies that; the DUT runs IBIT and returns to mode 2 after it.",
      requirements=["SRS-110", "SRS-111"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DUT is OPERATIONAL"])
@pytest.mark.phase("operational")
def test_tc010_ibit(comm, dut):
    status = ctrl_status()
    with step("IBIT iste", requirements=["SRS-110"]):
        cmd = ctrl_command(command=1)
        comm.send(cmd)
        verify(what="IBIT Mode", msg=status, field="mode", expected=3, within=1.0, since=cmd)
    with step("IBIT sonucu", requirements=["SRS-110"]):
        verify(what="IBIT Result", msg=status, field="ibit", expected=1, within=2.0, since=cmd)
    with step("Çalışmaya dönüş", requirements=["SRS-111"]):
        verify(what="Mode Back", msg=status, field="mode", expected=2, within=2.0, since=cmd)
```
unittest'te aynısı (`self.send(cmd)` ile). Adımların ve doğrulamaların görüldüğü yerler:

| Yer | Ne görünür |
|---|---|
| Terminal / VS Code Test Results (pytest çıktısı) | Her doğrulama satırı: `[EXPECTED] IBIT Mode is equal to 3   PASSED  [SRS-110]`; başarısızda `FAILED (actual: 2)` ve sonda özet (`TC010: 1 check FAILED` + `[adım] ne: expected=.. actual=..`) |
| `<test>/log.txt`, koşum `test.log` | Aynı `[EXPECTED]` satırları (log düzeyine göre) |
| `<test>/result.json` | `steps`: her adım başlık, gereksinimler, check'leri (what, logic, expected, actual, passed, zaman), passed |
| `<test>/trace.json` | `step` / `step_end` kayıtları ve adımın içindeki her olay |
| `report.html` | Testler sekmesinde test → adımlar → doğrulamalar tablosu |

Adım başlıkları terminalde / log'da ayrı satır olarak basılmaz (yalnızca başarısızlık özetinde `[adım]`);
adım listesini görmek için `result.json` ya da `report.html` (eksikler A12).

## `check`

`check(*, what, expected, actual, logic=Logic.IS_EQUAL, tolerance=None, fatal=False)`: kayıtlı doğrulama.

| Logic | expected |
|---|---|
| `IS_EQUAL`, `IS_NOT_EQUAL`, `IS_GREATER`, `IS_LESS`, `IS_GREATER_OR_EQUAL`, `IS_LESS_OR_EQUAL` | değer |
| `IS_BETWEEN`, `IS_NOT_BETWEEN` | `(alt, üst)` |
| `IS_IN_LIST`, `IS_NOT_IN_LIST` | liste |
| `IS_APPROX_EQUAL` | değer + `tolerance` (yalnızca bununla) |

- Sıkı tip: bool / int / float / str / Enum karışmaz; uyuşmazlık `CheckError` (script hatası, test durur).
- Soft: başarısız check testi durdurmaz; gövde bitince FAIL: `"<tc_id>: N checks FAILED"` + satırlar.
  `fatal=True` hemen durdurur (devamı anlamsızsa). Hata sınıfları: `CheckFailed` (AssertionError; FAIL),
  `PreconditionFailed` (`require` / `@precondition`; ERROR).
- unittest'te taban `BenchTestCase` (ya da `CheckedTestCase`) olmalı (06).
- Eski `assert` de çalışır ama rapora check olarak girmez; `BenchTestCase` `expect_*` yardımcıları trace'e
  check olarak yazılır.

Sarmallar (hepsi check gibi kaydedilir):

| İmza | Amaç |
|---|---|
| `expect(*, what, expected, actual, logic=, tolerance=)` | Anlık değer; yumuşak (sonda FAIL) |
| `require(*, what, expected, actual, logic=, tolerance=)` | Ön koşul: sağlanmazsa test hemen durur, **ERROR** |
| `verify(*, what, msg, field, expected, logic=, tolerance=, within=1.0, since=None, fatal=False)` | `within` saniye içinde `msg`'in `field` alanı beklenene uyan paket |
| `measure(*, what, value, low=None, high=None, unit="")` | Ölçüm ve limitleri rapora; yumuşak |

`verify` `since=`: `None` (çağrıdan sonra), `THIS_CASE` (testin başından), bir mesaj (son gönderiminden:
komuttan sonra doğrulamak için), float (`time.time()` anı), int (`rx_history.mark()`). `field` alan adı
(`"nav.speed"`) ya da fonksiyon. Paket yoksa actual `"no new <mesaj> packet (last before: X)"`.

```python
with step("Mod komutu", requirements=["SRS-101"]):
    mark, t0 = status.rx_history.mark(), time.time()      # Record.host_time time.time() saatinde
    comm.send(ctrl_command(command=2))
    rec = comm.wait_for(status, lambda s: s.mode == 2, timeout=1.0, after=mark)
    check(what="Mode Answer", expected=True, actual=rec is not None, fatal=True)
    check(what="Mode", expected=2, actual=rec.snapshot().mode)
with step("Süre", requirements=["SRS-102"]):
    check(what="Answer Time", expected=(0.0, 1.0), actual=rec.host_time - t0, logic=Logic.IS_BETWEEN)

with step("Komut sonrası", requirements=["SRS-101"]):
    require(what="DUT State", expected="OPERATIONAL", actual=dut.state.name)     # olmazsa ERROR
    cmd = ctrl_command(command=2)
    comm.send(cmd)
    verify(what="DUT Mode", msg=status, field="mode", expected=2, within=1.0, since=cmd)
    measure(what="Status Age", value=status.rx_age or 0.0, high=1.0, unit="s")
```

## Strict mod

Açmak: `[tool.asl] strict = true` (ya da istasyon dosyasında `strict = true`), kodda `strict.enable()`
(kapatmak `strict.disable()`). Açıkken:
- description `"This test case verifies that;"` / `"Bu test durumu;"` ile başlar, 8+ kelime;
- requirements boş değil, `^[A-Z]{2,6}-\d{1,6}$`, tekrar yok; level, technique, preconditions zorunlu
  (dosya import edilirken `ValueError`);
- `step` gereksinim ister ve en az bir check içerir; `check` yalnızca step içinde;
- pytest toplama denetimi (koşum başlamadan, tek liste): @spec yok, ad `test_tcNNN_<amaç>` değil, kimlik
  tekrarı, dışa aktarımda olmayan gereksinim (`[tool.asl] requirements = "export.csv"`, sütun `id`, isteğe bağlı `revision`).

## Raporlar (pytest)

Klasör yapısı: `05_dosya_ve_klasorler.md`. Dosyalar:

| Dosya | İçerik |
|---|---|
| `report.json` | Koşum: baseline (git commit / kirli, sürümler, platform, bench, istasyon, variant, dışa aktarım + sha256, `Bench.baseline()`), `bench_info` (`Bench.describe()`: kanallar ve adaptörleri, güç, DUT, düğümler, kurallar; gizli anahtarlar `***`), testler (tc_id, spec, steps, checks, kurallar, trace), gereksinim tablosu, atlananlar (gerekçe), not_covered |
| `report.html` | report.json üzerinde tek sayfa: özet, testler (adımlar, check'ler), izlenebilirlik, ortam |
| `results.jsonl` | Test başına bir satır |
| `trace_matrix.csv` | Gereksinim → testler, Normal, Sağlamlık, Durum: `COVERED` / `NORMAL_ONLY` / `ROBUSTNESS_ONLY` / `NOT_COVERED` |
| `test.log` | `[EXPECTED] ... PASSED/FAILED [SRS-..]` |
| `<test>/log.txt`, `trace.json`, `traffic.csv` | O testin logu, kayıtları, paketleri |
| `<test>/result.json` | Spec alanları düz (tc_id, title, description, requirements, level, technique, kinds, priority, preconditions ...) + outcome, verdict, adımlar, kurallar |
| `--junitxml=x.xml` | Testte tc_id, description, requirements, level, technique, steps özellikleri |

Seçim: `pytest -k SRS-101` (o gereksinimin testleri), `pytest -m requirement` (@spec'liler).
Testte ek kod olmadan kaydedilenler: gönderimler, periyodik başlat / durdur, beklemeler, check'ler, kural
ihlalleri, LinkError / RxTimeout / geçersiz paket, DUT durum değişimleri, operatör cevapları.
Ek serbest kayıt: `trace.note("metin", alan=değer)` (`from asl_testing import trace`).

Kaynak: `asl_testing/testing/{spec,checks,strict,trace}.py`, `asl_testing/report/{run_report,html}.py`, `pytest_plugin.py`, DESIGN Tasarım 14,
`examples/usage/test_usage_pytest.py` bölüm 9.
