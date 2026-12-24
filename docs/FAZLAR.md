# v2.3-adapter-impl fazları

Dal `v2.2-adapter` 7163149'dan açıldı. Bir fazın kodu son commit'iyle alınır: `git checkout <commit>`.
Etiket istenirse bir kez (bu ortamdan etiket gönderilemedi):

    git tag v2.3-faz1 ea0747f && git tag v2.3-faz2 5d14bb4 && git tag v2.3-faz3 e073bcb && git push origin v2.3-faz1 v2.3-faz2 v2.3-faz3

| Faz | Etiket (önerilen) | Son commit | Test |
|---|---|---|---|
| Faz 1 | `v2.3-faz1` | `ea0747f` | 230 |
| Faz 2 | `v2.3-faz2` | `5d14bb4` | 237 |
| Faz 3 | `v2.3-faz3` | `e073bcb` | 248 |
| Faz 4: kurallar ve kapsamlar | | `3560b82` | |
| Faz 5: node ve DUT | | `7d6a6a0` | |
| Faz 6: ön koşul, olay, elle güç | | `6460d8a` | |
| Faz 7: koşu dosyaları | | `3c798c3` | |
| Faz 8: `@spec` | | `f5f3229` | |
| Faz 9: UTS adaptörde, pyproject | | `f81a99b` | |
| Faz 10: alanlar `.val` olmadan | | `ee0ec46` | |
| Faz 11: kayıttan oynatma | | `cdad6b6` | |
| Arayüz (`docs/UI.md`) | | `5833904` | |
| Faz 12: variant'lar | | `18cca95` | |
| Faz 13: hata enjeksiyonu | | `c338f06` | |
| Rapor, DOORS, `verify_wait` | | `57db202` | 462 |

## Faz 1: değiştirilebilir ve çoklu adaptör, istasyon, Bench, güç kaynağı

Yapılanlar (sırayla):

| Commit | Değişiklik |
|---|---|
| `0b4f762` | Okuma `Adapter` tabanına taşındı: `Read-<kanal>` thread'leri, `manual`, `poll_interval`, `flush`, `connect/disconnect`, `host_clock`. UTS dışı adaptör yalnızca `send` / `receive` yazar. |
| `373a847` | Kanal yalnızca ad: `Channel(name, framing, byte_order)`; `Rs422Channel` vb. ve kanaldaki protocol / interface kalktı. Her adaptör `Adapter(lines)` ile kurulur: `{kanal: {ayarlar}}`; UTS satırı `protocol`, `interface`, `config`. |
| `921362d` | `AdapterSet([...])`: kanal → adaptör tablosu, Comm'a tek adaptör gibi görünür; UTS zamanı host zamanına çevrilir. **Comm değişmedi.** |
| `7f8f1c9` | `adapter/link/`: `SerialAdapter` (pyserial) ve `UdpAdapter`; UTS ile aynı anda kullanılabilir. |
| `5322683` | İstasyon dosyası (`stations/*.toml`, `[interfaces]` + `[<via>]`) ve sade `Bench` (istasyon + Comm, open / close). |
| `2b8697f` | Local AI notu: `docs/local-ai/uts_adapter.md` (gerçek UTS adaptörü nasıl yazılır). |
| `1be8278` → `76ec9a4` | Wrapper'ı adaptörün kendisinin kurması denendi, kullanıcı isteğiyle **geri alındı**. Gerçek UTS hâlâ `[httpcom] class = "real_uts.settings:make_uts"` ile kurulur; konu ileride ele alınacak. |
| `1338907` | Örnek testler (`projects/example_project/tests/`): pytest `bench` fixture'ı ve unittest `setUpClass`. |
| `ea0747f` | Güç kaynağı: `asl_testing/psu/` (cpx400dp, genesys, n5700, scpi, sim), `[power]` bölümü, `bench.power`. Açılışta değerler yazılır, çıkış açılmaz. |

Kullanım:

```python
with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
    bench.comm.send(cmd)
    bench.power.on()
# Bench'siz: Comm(Station.load(path).adapters(MyChannels), projects)
```

Bilerek dışarıda: INI yazma ve UTS exe başlatma, `--station` / pytest eklentisi, durumlu splitter, `flush(kanal)`,
doğrulama / rapor, DUT, kurallar, uyumluluk katmanı. PSU sürücüleri gerçek cihazda denenmedi.

## Faz 2: test başı ve sonu

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench.py` | `begin_test()`, `end_test()`, `with bench.test():` |
| `asl_testing/events/bus.py` | `subscribers()`: o anki aboneler (yalnızca okuma) |
| `asl_testing/adapter/set.py` | `mark_filters()` / `restore_filters()`: testte değişen kanalın filtresi ilk değişiklikten önce okunur, sonda geri yazılır |
| `asl_testing/power.py` | `begin_test()` / `end_test()`: testte `set()` ile değişen çıkışın gerilim / akımı (ve bilinen ovp) sonda geri yazılır |
| `projects/example_project/tests/` | conftest'te her testi saran `each_test` fixture'ı, unittest'te `setUp` / `tearDown` |
| `tests/test_bench_test_scope.py` | Yeni testler |

Kullanım farkı (testlerin içi değişmez, yalnızca sarılır):

```python
@pytest.fixture(autouse=True)
def each_test(bench):
    with bench.test():
        yield

def setUp(self):    self.bench.begin_test()       # unittest
def tearDown(self): self.bench.end_test()
```

- Test başında: çalışan periyodikler ve aboneler not edilir, `rx_history` ve `comm.unknown` temizlenir.
- Test sonunda: testte başlatılan periyodik durur, eklenen abone kalkar, filtre ve güç değerleri geri yazılır.
- Comm değişmedi.

Bilerek dışarıda: suite / run kapsamı (test başlamadan çalışanlar zaten kalır), adaptör tamponunu boşaltma, güç
aç / kapa durumu, DUT.

## Faz 3: doğrulama (verify) ve log

| Dosya | Değişiklik |
|---|---|
| `asl_testing/verify.py` | Yeni: `verify_*` (tutmazsa test durur), `soft_verify_*` (kaydeder, devam eder), `record`, `raise_soft` |
| `asl_testing/log.py` | Yeni: tek loglama noktası; `log.use(...)` ile takılan sink'ler (`DefaultSink`, `ExpansionSink`, kendi `Sink`) |
| `asl_testing/pytest_plugin.py` | Yeni: soft hata varsa test gövdesi sonunda FAILED (teardown ERROR değil) |
| `asl_testing/bench.py` | `begin_test`: kontrolü tutmayan paket = soft hata, RX zaman aşımı = uyarı; `end_test` sonda `raise_soft` |
| `pytest.ini` | `addopts = -p asl_testing.testing.pytest_plugin` |
| `projects/example_project/tests/` | `verify` / `soft_verify` örnekleri, conftest'te `log.use` notu |
| `tests/test_verify.py` | Yeni testler |

Kullanım:

```python
from asl_testing.testing.verify import verify_equal, soft_verify_equal
verify_equal(ret, WriteSuccess, "Status")
soft_verify_equal(vals[3], "100", "Serial Number")
```

- Altyapı mevcut assertion modülünü ve conftest'i tanımaz; bağlama projede `log.use(...)` ile (local AI notu 7c).
- `step` / `soft_step` altyapıda yok, projenin conftest'indekiler kullanılır.
- Comm değişmedi.

Bilerek dışarıda: kendi rapor biçimi (pytest-reporter-html ana rapor), test başına trace / trafik klasörü, sayaç ve
kural kontrolleri.

### Faz 3 sonrası: klasör düzeni

- `asl_testing/testing/`: `verify.py`, `log.py`, `pytest_plugin.py` (pytest.ini: `-p asl_testing.testing.pytest_plugin`).
- `asl_testing/bench/`: `bench.py`, `station.py`, `power.py`.
- Testlerdeki `from asl_testing import Bench, Station, verify_equal, log` aynen çalışır; eski modül yolları
  (`asl_testing.verify`, `asl_testing.bench` dosyası vb.) için uyumluluk katmanı yok.
- Yukarıdaki tablolardaki dosya yolları commit anındaki yollardır.

## Faz 4: kurallar ve kapsamlar (327775b)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/testing/rules.py` | Yeni: `Rule`, `MessageRule`, `RuleEngine`, `RuleError`, `@rule`, `@rules`; gruplar integrity / timing / content; seviyeler fail / error / warn; `when`, `allow`, `suspended`, `expect_violation` |
| `asl_testing/bench/bench.py` | `Bench(rules=[...])`, `bench.rules`; varsayılan integrity kuralları; `begin_suite` / `end_suite` / `suite()`; `begin_test(test)` testin `@rules`'unu okur; `end_test` error ihlalde `RuleError` |
| `asl_testing/testing/verify.py`, `log.py` | `add_soft`, test sonu kural kontrolü (`add_finisher`); `Check.detail` |
| `asl_testing/testing/pytest_plugin.py` | Kurulumda (fixture) oluşan soft hatalar da sayılır |
| `asl_testing/adapter/set.py`, `bench/power.py` | Filtre ve güç geri alması katmanlı (suite + test) |
| `asl_testing/message/base.py`, `events/types.py`, `runtime/dispatcher.py` | Fazla bayt bilgisi: `MessageReceived.extra` |
| `projects/example_project/tests/` | `each_class` (suite) fixture, `@rules` ve `expect_violation` örnekleri, unittest `begin_test(self)` |
| `tests/test_rules.py` | Yeni testler |

- Rapor ve `step` / `soft_step` mantığı değişmedi: kural yalnızca satır yazar; fail test gövdesi bitince FAILED,
  error teardown'da ERROR.
- Bench'in eski "Packet check" soft hatası artık `RULE integrity/crc` satırı.
- Comm değişmedi.

Bilerek dışarıda: DUT (node'larla birlikte gelecek), run kapsamı ayrı API'si (open ile ilk suite arası zaten run),
test başına trace / trafik klasörü, durumlu splitter, INI yazma.

## Faz 5: node ve DUT (050129b, 7d1cb60)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/node.py` | Yeni: `Node` (messages, on_open, send/start/stop, play, every), `@on` |
| `asl_testing/bench/dut.py` | Yeni: `Dut` (node'un dinleyen hali): state, OFF/LOST, ensure, wait_state, request + `go_<DURUM>`, restart, history/time_in; isteğe bağlı durum yöneticisi (transitions, max_time, on_enter/on_exit) → kurallar `dut/transition`, `dut/time` |
| `asl_testing/bench/station.py` | `[nodes]` ad = "modül:Sınıf", `[dut]` class = "modül:Sınıf" |
| `asl_testing/bench/bench.py` | Node'lar ve DUT istasyondan; open'da bağlanır, close'da kapanır; `bench.node(ad)` (yoksa LookupError), `bench.dut`; node özellikleri kapsam sonunda geri döner |
| `asl_testing/testing/rules.py` | `dut` grubu; ad, grup ya da `grup/ad` ile allow / suspended / expect_violation |
| `asl_testing/events/types.py` | `DutStateChanged`, `DutStateTooLong` |
| `projects/example_project/` | `nodes.py` (DeviceNode: sim'de cihaz), `dut.py` (MyDut), örnek testler |
| `stations/sim.toml` | `[nodes] device`, `[dut]` |
| `tests/test_node.py`, `tests/test_dut.py` | Yeni testler |

- Testin istediği node istasyonda yoksa hata (kullanıcı kararı). Node mesajı kendi kanalından gönderir.
- DUT durumu test sonunda geri alınmaz. Comm değişmedi.

Bilerek dışarıda: BIT/IBIT yardımcıları (projede `go_` / kendi metodu), faz (phase) sıralaması, test başına trace
klasörü, durumlu splitter, INI yazma.

## Faz 6: ön koşul, olay, history işareti, elle güç (7a1bf53)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/message/history.py` | Global `next_seq()`/`current_seq()`; `since(mark, until)`, `all()`, `first()`, `frozen()` |
| `asl_testing/events/types.py` | `MessageSent.seq` (RX ile aynı sıra) |
| `asl_testing/testing/conditions.py` | Yeni: `@precondition_def`, `@event_def`, `@precondition`, `@after_event`, `EventRecord`, `ConditionFailed` |
| `asl_testing/bench/bench.py` | History test başında silinmez, `bench.mark()`, `test_mark`; ön koşul her testten önce + kapı; olay sınıf başında, `event_record`; `power` her zaman nesne; node `on_reset` |
| `asl_testing/bench/manual.py` | Yeni: `ManualPower` (Evet/Hayır, Hayır = FAILED), `manual.use(fn)` |
| `asl_testing/bench/dut.py` | `NO_RESPONSE`, `boots`/`last_boot` (`Boot`), `restart` = power_off + power_on |
| `asl_testing/bench/node.py` | `on_reset()` kancası |
| `asl_testing/testing/pytest_plugin.py` | Aynı ön koşul / olay grubundaki testler art arda |
| `asl_testing/testing/unittest_case.py` | Yeni: `BenchTestCase`, `shared_bench`, `close_benches` |
| `projects/example_project/` | `conditions.py` (operational, off, powerup, ibit), örnek pytest/unittest testleri |
| `tests/test_conditions.py` | Yeni testler |

- Tasarım: `docs/TASARIM_FAZ6.md`. Comm değişmedi.
- Sonraya: `@spec` (rapor tarafıyla), test başına trace dosyası, durumlu splitter, INI yazma.

## Faz 7: koşu dosyaları (CommLogger + ErrorLog Bench'e bağlı)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/bench.py` | `Bench(log_dir=...)`: koşu başına `<tarih_saat>_<istasyon>/` klasörü (çakışırsa `_2`), `traffic.csv` + `errors.log`; `bench.marker()`, `bench.run_dir` |
| `asl_testing/events/types.py` | `BenchMarker` (RUN/SUITE/TEST/EVENT _BEGIN/_END) |
| `asl_testing/services/comm_logger.py` | Sınır satırlarını yazar |
| `asl_testing/testing/conditions.py` | Olay `EVENT_BEGIN/END` |
| `asl_testing/testing/unittest_case.py` | `BenchTestCase.log_dir` |
| `projects/example_project/tests/` | Örnekler `logs/runs` kullanır |
| `tests/test_run_files.py` | Yeni testler |

- Kullanıcı kararı: koşu başına tek dosya (test başına değil). `TEST_END` satırında test adı + sonuç
  (PASSED/FAILED/ERROR/SKIPPED; pytest eklentisi `asl_result`, unittest tearDown'daki sonuç).

## Faz 8: test kimliği (`@spec`)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/testing/spec.py` | Yeni: `@spec(id, requirements, description, type, priority, **diğer)`, `spec_of`, `format_lines` / `use_format` (satır biçimi tek yerde), spec.csv satırı |
| `asl_testing/bench/bench.py` | begin_test spec satırlarını log'a yazar; koşu klasöründe `spec.csv` (test + alanlar + sonuç) |
| `projects/example_project/tests/` | `@spec` örnekleri (pytest fonksiyon, unittest sınıf + metot) |
| `tests/test_spec.py` | Yeni testler |

- Kullanıcı kararı: marker'ları (`requirement`, `description`) gibi log'a çıksın, rapor değişmesin. Satır biçimini
  kullanıcının marker satırlarıyla eşleştirmek local AI'ın işi (`use_format`).

## Faz 9: UTS her şeyiyle adaptörde, pyproject

| Dosya | Değişiklik |
|---|---|
| `asl_testing/adapter/uts/real.py` | Yeni iskelet: `RealUtsAdapter(lines, exe, ini, start, start_timeout, stop_at_close, client, ...)`; açılışta wrapper → UTS başlat → INI → config (idempotent). TODO (local AI): make_wrapper, is_ready, ini_text, post/get/config/filter |
| `asl_testing/adapter/uts/service/` | UTS exe, INI ve script object'in varsayılan yeri (package data); `EXE_NAME`, `INI_NAME` |
| `asl_testing/bench/station.py` | `httpcom` hazır via (RealUtsAdapter); adaptörün `path_settings` yolları istasyon klasörüne göre |
| `pyproject.toml` | Yeni: `pip install -e .`; bağımlılıklar pyserial, tomli (3.10); service/ package data |
| `real_uts/settings.py` | `make_uts`, `make_wrapper` kalktı; `UNREACHABLE_CLIENT` |
| `stations/lab1.toml` | `[httpcom] class` satırı kalktı |
| `tests/test_real_uts_adapter.py` | Yeni testler (sahte istemci) |

- Kullanıcı kararı: UTS dosyaları paketin içinde, istasyon yalnızca ezer. Varsayım (kullanıcıya bildirildi): UTS exe
  olarak çalışır, INI yalnızca açılışta okunur (değişirse yeniden başlatılır), kapanışta açık kalır.
- Faz 1'deki `1be8278 → 76ec9a4` geri almasının yerini alır.

## Faz 10: alanlar `.val` olmadan

- `asl_testing/message/fields.py`: `FieldType` `< <= > >=`, `+ -` (iki yönlü), `repr` = değer (log'da `actual 4`).
- `asl_testing/message/base.py`: `msg.messageCounter = 7` özel alanın `.val`'ine yazar.
- `tests/test_field_ops.py`.

## Faz 11: kayıttan oynatma (ReplayAdapter)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/adapter/replay.py` | Yeni: `ReplayAdapter(lines, file, speed)`; traffic.csv test başına okunur, test başında o testin RX paketleri kayıttaki aralıklarla |
| `asl_testing/adapter/base.py`, `set.py` | `begin_test(name)` / `end_test(name)` kancası (varsayılan boş) |
| `asl_testing/bench/bench.py` | begin_test / end_test adaptörlere testin adını bildirir |
| `asl_testing/bench/station.py` | `replay` hazır via; `file` istasyon klasörüne göre |
| `tests/test_replay.py` | Yeni testler (sim'de kayıt, replay'de oynatma) |

- Kullanıcı kararı: kayıt istasyondan seçilir (`[replay] file`), oynatma her test başında o testin aralığı; test
  başına `@replay` etiketi yok.

## Faz 12: variant'lar

Tasarım: https://claude.ai/artifact/4Aj4V3H2CoYyq9u32sSbBM (6 adım, her adım kullanıcı onayıyla). Kullanım:
`docs/local-ai/kullanim/15_variant.md`.

### Adım 1: seçim ve @variant

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/signals.py` | Yeni: `Signals` (variant başına alt sınıf, `build()`), `signals_class` |
| `asl_testing/testing/variant.py` | Yeni: `@variant("A")`; önkoşul ve olaydan önce atlanır, bilinmeyen ad hata |
| `asl_testing/bench/station.py`, `bench.py` | İstasyonda `variant = "B"`; `Bench(variants=)`, `bench.variant`, `bench.signals`; mesajlar açılışta kurulur, kapanışta kayıttan çıkar |
| `asl_testing/testing/unittest_case.py` | `BenchTestCase.variants` |
| `asl_testing/ui/` | `[tool.asl] variants`: açık Bench ve istasyon kontrolü; editör `variant` satırını korur. Seçim alanı adım 6'da |
| `projects/variant_example/` | Aynı testler iki istasyonda (adım 2'de A, B, C oldu) |
| `tests/test_variant.py` | Yeni testler |

### Adım 2: variant tablosu

Kullanıcı kararı: yapı belirli bir hatta özgü değil, genel.

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/variants.py` | Yeni: `Variant(signals=, values=, dut=, rules=, base=)`, `Values`, `select_variant` (`signals_class`'ın yerine; tablo artık yalnızca `Variant(...)` alır) |
| `asl_testing/bench/bench.py` | `bench.values`; variant'ın DUT'u `[dut]`'un önüne geçer, kuralları ortaklara eklenir |
| `asl_testing/testing/rules.py` | `rule_list` buraya taşındı (`unittest_case.py`'den) |
| `asl_testing/ui/validate.py` | İstasyon kontrolü variant'ın sinyal, DUT ve kurallarını da yükler |
| `projects/variant_example/` | A, B (başka hat, mesaj, DUT, kural), C (`base="A"`, tek sınır farklı) |

### Adım 3: ortak sinyal adları (okuma)

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/group.py` | Yeni: `RxGroup` (`names`, `missing`, `wait`, `history.first / where / changes`), `Convert`, `GroupRecord`, `GroupValues` |
| `asl_testing/bench/signals.py` | Açılışta ad denetimi (hepsi tek hatada), yazılı her ad `build()`'de verilir, `has()` |
| `asl_testing/testing/variant.py` | `@variant(has="status.serial")`; iki `@variant` üst üste hata |
| `projects/variant_example/` | B'de status iki mesaj, başka ad ve ölçek; testler ortak adlarla |
| `tests/test_group.py` | Aynı veri bir ve üç mesajla: aynı cevaplar |

### Adım 4: ortak adla gönderme

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/group.py` | Yeni: `TxGroup` (`set`, `send`, `start`, `stop`), `Convert(write=)`, ortak taban `Group`; sığmayan değer hata |
| `asl_testing/bench/signals.py`, `bench.py` | `TxGroup` değerleri test / suite sonunda geri yazılır (sayaç ve CRC sürer) |
| `projects/variant_example/` | Komut A'da tek, B'de iki mesaj; aynı `signals.command.send(...)` |

### Adım 5: DUT, node ve kurallarda sinyal adları

| Dosya | Değişiklik |
|---|---|
| `asl_testing/bench/group.py` | `Arrivals` (bir sinyalin gelişi, mesaj sayısından bağımsız), `RxGroup.play()` |
| `asl_testing/bench/node.py`, `dut.py` | `@on("status")`, `@on("status.mode")`, `heartbeat = "status"` |
| `asl_testing/testing/rules.py` | Mesaj kuralları sinyal adı alır; `bind`, `absent`, `MessageRule.seen(event)` değerleri verir. `Periodic` `period` / `tolerance` tutar: Rules sekmesi koşulu gösterebilir |
| `projects/variant_example/` | DUT, node ve ortak kurallar tek yazılır |
| `tests/test_signal_names.py` | Bir ve iki mesajla aynı çağrılar, aynı kural sonuçları |

### Adım 6: arayüz, sihirbaz, kılavuzlar

| Dosya | Değişiklik |
|---|---|
| `asl_testing/ui/variantinfo.py` | Yeni: projenin variant'ları, kanalları, `has=` cevapları (ayrı süreç) |
| `asl_testing/ui/server.py`, `station_edit.py`, `project.py`, `collect.py` | `GET /api/variants`, `POST /api/stations/<ad>/variant`, testte `runs_on` |
| `asl_testing/ui/validate.py` | Variant'ın mesajları kurulur; eksik `[interfaces]` satırı bildirilir |
| `asl_testing/bench/signals.py`, `bench.py` | `Signals.make()`, `channels()`; `RUN_BEGIN` satırında variant |
| `asl_testing/ui/scaffold.py` | `asl-ui new --variant A --variant B`, sihirbazda aynı alan; Bağla'da `variants` |
| `ui/web/` | Variant listesi, soluk testler, raporda variant |
| `asl_testing/ui/ruleinfo.py` | Rules sekmesinde variant'ın kendi kuralları; o variant'ta denetlenmeyenler soluk |
| `tools/manual/` | Arayüz: Variant seçme; kod: Variant sekmesi |
| `tests/test_ui_variant.py` | Yeni testler |

### Adım 7: `@after_event` kaydında ortak ad

| Dosya | Değişiklik |
|---|---|
| `asl_testing/testing/conditions.py` | `rec.history(signals.status)`; `@event_def(messages=["status"])` |
| `asl_testing/bench/group.py` | `GroupHistory` kaydın donmuş paketlerini de okur |
| `projects/variant_example/` | `conditions.py`, `TestPowerUp` |
| `tests/test_signal_names.py` | `RecordTests` |

Gerçek cihazda denenmedi.

## Faz 13: hata enjeksiyonu

| Dosya | Değişiklik |
|---|---|
| `asl_testing/message/fault.py` | Yeni: `Fault` türleri, `+` ile birleştirme; hangi mesajda hangi hata var |
| `asl_testing/message/base.py`, `bench/group.py` | `msg.inject(fault, times=1)`, `signals.command.inject(...)` |
| `asl_testing/runtime/tx.py` | `pack()` → hata → envelope → adaptör |
| `asl_testing/events/types.py`, `bench/node.py` | `MessageSent.fault`, `.rejected`; node reddedilecek paketi görmez |
| `asl_testing/bench/bench.py` | Hatalar test / suite sonunda kaldırılır |
| `asl_testing/services/comm_logger.py`, `report/` | `TX-FAULT` satırı, yeni `note` sütunu; report.html'de sarı satır; grafikte yer almaz |
| `tests/test_fault.py` | Bütün türler, kapsam, node, grup, kayıt |

bench-dev'den farkı: `times` `inject`'in parametresi, `Fault.good_checksum()` yeni. Gerçek hatta denenmedi (local AI işi L10).
Dışarıda: arayüzden hata enjekte etme.

## Rapor ve DOORS aktarımı

| Dosya | Değişiklik |
|---|---|
| `asl_testing/report/` | Yeni: koşu kaydı (`results.jsonl`), test dosyasından prosedür, eşleme, `report.html`, DOORS CSV, Word, `asl-report` |
| `asl_testing/testing/log.py` | `Listener`, `rule`, `step_begin` / `step_end`; satır biçimleri aynı |
| `asl_testing/testing/pytest_plugin.py` | pytest-reporter-html adımlarını izler, hata metnini kayda yazar, `[tool.asl] report = true` |
| `asl_testing/bench/bench.py` | Koşu klasörüne `results.jsonl` |
| `examples/report_demo/` | Bilerek kalan testlerle örnek |

Kullanım: `docs/local-ai/kullanim/16_rapor_doors.md`. Gerçek DOORS'ta ve şirket modülüyle denenmedi.

Ek (kullanıcı isteği): `verify_wait` / `soft_verify_wait` (`testing/verify.py`): bekleme doğrulama olarak raporda, DOORS'ta ve prosedürde. `wait_for` aynı.

## Seri hatta parçalı paketler

| Dosya | Değişiklik |
|---|---|
| `asl_testing/channel/framing.py` | `StreamSplitter` (eksik paketin baytlarını saklar), `LengthSplitter` (uzunluk alanı, `sync`, `max_length`, `timeout`) |
| `asl_testing/runtime/transport.py`, `adapter/base.py` | Yarım kalan paket süre dolunca bilinmeyen / bozuk olarak bildirilir; açılışta ayırıcı boşaltılır |
| `asl_testing/channel/channel.py` | İki kanal aynı ayırıcıyı paylaşamaz (`ValueError`) |
| `tests/test_splitter.py` | Her noktadan bölme, yapışma, bozuk veri, seri port (`loop://`) |

Ayırıcı verilmeyen kanallarda davranış aynıdır. Gerçek COM portunda denenmedi.
