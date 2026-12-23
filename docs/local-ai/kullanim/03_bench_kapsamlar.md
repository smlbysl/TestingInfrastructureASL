# Bench ve kapsamlar

`Bench(station, channels, projects, rules=(), logger=None, log_dir=None, variants=None)` → bir masanın her şeyi: istasyon, adaptörler,
Comm, güç, kurallar, node'lar, DUT. Yanlış istasyon dosyası kurulurken hata verir (hiçbir şey açılmadan).

```python
with Bench("stations/sim.toml", Channels, [ProjectBase], rules=project_rules(), log_dir="logs") as bench:
    bench.comm.send(cmd)
```

| Öznitelik / imza | Amaç |
|---|---|
| `open()`, `close()` (ya da `with`) | Adaptörleri ve thread'leri açar / kapatır; `[power.output.N]` değerlerini yazar ama çıkışı açmaz |
| `comm` | [01_mesajlar.md](01_mesajlar.md#comm) |
| `adapters` | `AdapterSet` ([02_kanal_istasyon.md](02_kanal_istasyon.md)) |
| `power` | `PsuPower` ya da `[power]` yoksa `ManualPower` ([09_guc.md](09_guc.md)) |
| `rules` | `RuleEngine` ([06_kurallar.md](06_kurallar.md)); varsayılanlar `default_rules()` |
| `nodes`, `node(name)` | `[nodes]`; olmayan ad `LookupError` ([08_node_dut.md](08_node_dut.md)) |
| `dut` | Variant'ın `dut`'u, yoksa `[dut]` sınıfı; o da yoksa `None` |
| `variant`, `signals` | İstasyonun variant'ı ve mesajları ([15_variant.md](15_variant.md)); yoksa `None` |
| `values` | Variant'ın değerleri: `bench.values.boot_time` ([15_variant.md](15_variant.md)) |
| `mark() -> int` | Şimdiki genel sıra (`rx_history.since(mark)` için) |
| `test_mark` | Testin başındaki işaret |
| `run_precondition(name)` | Bir ön koşulu elle çalıştırır |
| `event_record(name)` | Sınıfın `@after_event` kaydı ([07_onkosul_olay.md](07_onkosul_olay.md)) |
| `marker(kind, name)` | `BenchMarker` olayı yayınlar: traffic.csv'ye sınır satırı (altyapı yazar) |
| `log_dir`, `run_dir` | Koşu klasörünün kökü ve bu koşunun klasörü |

`default_rules()` → `[Crc(), ExtraBytes(), UnknownPacket(), LinkOk(), RxTimeoutWarning()]`, her Bench'te vardır.

## Kapsamlar

| Kapsam | Başlar / biter | pytest | unittest |
|---|---|---|---|
| run | `open()` → `close()` | session fixture `bench` | `shared_bench` |
| suite | `begin_suite(cls)` → `end_suite()` (ya da `with bench.suite(cls):`) | class fixture `each_class` | `setUpClass` / `tearDownClass` |
| test | `begin_test(test)` → `end_test()` (ya da `with bench.test(test):`) | autouse `each_test` | `setUp` / `tearDown` |

Suite = test grubu: test sınıfı, sınıfsız testlerde modül.

**Kapsam sonunda geri alınanlar:** başlatılan periyodik gönderimler, enjekte edilen hatalar (`msg.inject`), eklenen aboneler, eklenen kurallar ve
`allow()`, değişen filtreler, güç değerleri (`set()`), `TxGroup` değerleri ([15_variant.md](15_variant.md)), node öznitelikleri (`node.scenario`) ve node'ların
`on_reset()` kancası.

**Geri alınmayanlar:** gücün açık / kapalı olması, DUT durumu, mesaj geçmişi (koşu boyunca kalır; testin
paketleri `since(bench.test_mark)`).

```python
def test_a(bench):
    bench.comm.start(beat)                     # test sonunda durur
    bench.node("device").scenario = "silent"   # sonraki test "normal" ile başlar
    bench.power.set(voltage=24.0)              # sonunda eski değer yazılır; aç/kapa geri alınmaz
```

**begin_test(test) sırası:** önceki ihlaller atılır → `@precondition` çalışır → `test_mark` → `TEST_BEGIN` satırı →
adaptör `begin_test` (Replay) → `@spec` satırları → testin `@rules`'ı eklenir.

**end_test() sonucu:** kuralların son denetimi → geri alma → `error` seviyeli ihlal varsa `RuleError` (ERROR),
yoksa soft hatalar tek `AssertionError` (FAILED). `TEST_END` satırı sonucu taşır.

**begin_suite(cls):** sınıfın `@after_event`'i burada bir kez olur; olmazsa `ConditionFailed`.

## Koşu dosyaları

`log_dir` verilince her açılış bir klasör: `<log_dir>/<YYYY-MM-DD_HH-MM-SS>_<istasyon>/` (varsa `_2` eki).

| Dosya | İçerik |
|---|---|
| `traffic.csv` | RX / TX / TX-FAULT (enjekte edilen hata, `note` sütununda adı) / RX-INVALID / RX-UNKNOWN satırları + `RUN_BEGIN` (`sim_b (variant B)`), `SUITE_BEGIN`, `TEST_BEGIN`, `TEST_END <ad> <SONUÇ>`, `EVENT_BEGIN/END`, `SUITE_END`, `RUN_END` |
| `errors.log` | Bağlantı hataları, bozuk paketler, zaman aşımları |
| `spec.csv` | Test başına `@spec` alanları ve sonuç ([10_spec.md](10_spec.md)) |
| `results.jsonl` | Test başına bir satır: adımlar, doğrulamalar, kural ihlalleri, log satırları ([16_rapor_doors.md](16_rapor_doors.md)) |
| `report.html` | `[tool.asl] report = true` ise pytest koşusu bitince; yoksa `asl-report` yazar |

Arayüz bu dosyaları izler; Replay bu traffic.csv'yi oynatır. Adım ve doğrulamalar yalnızca `results.jsonl`'dedir ve
test bitince yazılır.

Bench'siz: `Comm(Station.load(path).adapters(Channels), projects)`.
