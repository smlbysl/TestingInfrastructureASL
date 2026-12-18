# Gerçek UTS adaptörünü yazmak (dal `v2.3-adapter-impl`, yerel AI için)

Amaç: gerçek UTS servisiyle konuşan `RealUtsAdapter`'ı yazmak, istasyon dosyasına bağlamak ve hazır kabul
testlerini geçirmek. Ayrıntılı kurallar (cevap biçimleri, thread, filtre gövdesi, ölçümler) `real_uts/README.md`'de;
bu not o işin bu daldaki yerini ve sırasını verir. Tahmin etme: bilmediğin her şey bölüm 6'daki iş listesine girer.

## 1. Bu dalda yapı (kısaca)

| Parça | Ne | Dosya |
|---|---|---|
| Kanal | Yalnızca ad: `Channel("rs422.p0")`. Neyin taşıdığını bilmez | `asl_testing/channel/channel.py` |
| Satır (`lines`) | Adaptör kanal başına bir satırla kurulur: `{kanal: {ayarlar}}` | `asl_testing/adapter/base.py` |
| `Adapter` tabanı | Okuma thread'i (`Read-<kanal>`), `manual`, `poll_interval`, `flush`, `connect`/`disconnect`, `host_clock` | `asl_testing/adapter/base.py` |
| `UtsAdapter` | UTS'ye özgü: protokol tanımları, `send`/`receive`, config, filtre. Soyut: `post`, `get` | `asl_testing/adapter/uts/adapter.py` |
| `FakeUtsAdapter` | Aynı sözleşmenin bellekteki örneği (cevap biçimleri için bak) | `asl_testing/adapter/uts/fake.py` |
| `AdapterSet` | Birden fazla adaptör, Comm'a tek adaptör gibi | `asl_testing/adapter/set.py` |
| `Station`, `Bench` | `stations/<ad>.toml` → adaptörler → Comm | `asl_testing/bench/station.py`, `asl_testing/bench/bench.py` |

UTS satırı: `protocol` (`"rs422"`, `"ethernet"`, `"mil1553"`), `interface` (UTS interface numarası), isteğe bağlı
`config` (adaptör açılırken `set_config` ile yazılır). Başka anahtar `ValueError` verir.

## 2. Doldurulacak: `asl_testing/adapter/uts/real.py` (iskelet hazır)

UTS'ye özgü her şey bu adaptörde: wrapper'ı kendisi kurar, UTS cevap vermiyorsa exe'yi başlatır, INI'yi satırlardan
yazar, config'leri uygular. Wrapper dışarıdan verilmez. Sıra, karşılaştırma, loglar ve hatalar hazır ve sahte bir
istemciyle test ediliyor (`tests/test_real_uts_adapter.py`). Senin işin `TODO` işaretli metotlar:

| Metot | Ne yapar |
|---|---|
| `make_wrapper()` | ApiWrapper'ı (script object) `asl_testing/adapter/uts/service/` içinden import edip kurar; `self.client` = istasyondaki `[httpcom.client]` |
| `is_ready()` | UTS cevap veriyor mu (ucuz bir istek); bağlantı hatasında `False` |
| `ini_text(current)` | `self.lines`'tan UTS'nin istediği INI metni (mevcut metinde satırların ayarlamadığı yerler korunur). Yazılana kadar INI adımı atlanır |
| `post`, `get` | `self.wrapper` ile istek; `return self.answer(status, answer)`; zaman aşımı / bağlantı hatası → `AdapterError(...) from error` |
| `read_config`, `write_config` | Interface config'i oku / yaz (açılışta yalnızca farklı anahtarlar yazılır) |
| `read_filter`, `write_filter` | Filtre (kind, groups) |

**Dosyalar:** `asl_testing/adapter/uts/service/` klasörüne UTS exe'si, INI'si ve script object konur (package data,
`pip install` getirir). Gerçek dosya adlarını `service/__init__.py` içindeki `EXE_NAME` ve `INI_NAME`'e yaz.

**Yazma, override etme:** `connect` / `disconnect` (sıra hazır), `send`, `receive`, `open`, `close`, `flush`,
okuma thread'leri, `get_config` / `set_config` / `*_filter`.

Açılış sırası (`bench.open()`): wrapper → UTS cevap vermiyorsa exe başlat (`start_timeout`) → INI farklıysa yaz ve
UTS'yi yeniden başlat (UTS dışarıdan başlatılmışsa yazmaz, hata verir) → config'te farklı anahtarları yaz (kanal
başına log satırı) → flush → okuma.

## 3. İstasyona bağlama

`httpcom` hazır via: doğrudan `RealUtsAdapter`. `[httpcom]` yalnızca ayar tutar, `class` satırı yok.

```toml
[interfaces]
"rs422.p0"    = { via = "httpcom", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "httpcom", protocol = "ethernet", interface = 1, config = { bufferSize = 2000 } }

[httpcom]
poll_interval = 0.005
# exe = "D:/UTS/HttpCom.exe"     # yalnızca paketteki yerine başkası gerekirse; göreli yol istasyon klasörüne göre
# ini = "D:/UTS/HttpCom.ini"
# start = false                  # UTS'yi başlatma, cevap vermiyorsa hata
# stop_at_close = true           # adaptörün başlattığı UTS bench kapanınca dursun
# [httpcom.client]               # make_wrapper()'ın okuyacağı serbest ayarlar (adres ...)
```

## 4. Kabul testleri

1. `real_uts/settings.py`'yi doldur: `LINES` (her kanalın `protocol` / `interface`'i), `LOOPBACKS`, `CONFIG`,
   `UNREACHABLE_CLIENT` (cevap vermeyen adres için `client` ayarları; `None` ise test atlanır), yük limitleri.
   Testleri (`test_real_uts.py`, `conftest.py`) değiştirme.
2. `python -m pytest -q -s real_uts`: hepsi geçmeli. Geçmeyeni sebebiyle incele, yalnızca onu yeniden koş (`-k`).
3. `python -m pytest -q`: mevcut testler de geçmeli.
4. İstasyonla bir kez dene: `stations/lab1.toml` ile `Bench` aç (UTS kapalıyken: adaptör başlatmalı), bir mesaj
   gönder, bir mesaj al.

## 5. Teslim

- `asl_testing/adapter/uts/real.py`, `service/` dosyaları (senin yerel reponda), doldurulmuş `real_uts/settings.py`,
  güncel `stations/lab1.toml`.
- Son `real_uts` çıktısı ve kısa rapor: wrapper metotları → adaptör metotları tablosu, biçim farkları ve nerede
  çevrildikleri, thread-safety notu, ölçümler (`real_uts/README.md` bölüm 7).

## 6. Kullanıcı bilgisi gereken işler (önce bunları çöz)

| İş | Neden gerekli | Nereye yazılır |
|---|---|---|
| `ApiWrapper` modülünün yeri ve public metotları | `post` / `get` / config / filtre buna bağlanır | `real.py`, rapor |
| UTS adresinin nereden okunacağı | Adres koda yazılmaz | `make_wrapper()`, `[httpcom.client]` |
| UTS exe / INI dosya adları, INI biçimi, INI değişince yeniden başlatma gerekiyor mu | Açılışta INI ve servis | `service/__init__.py`, `ini_text` |
| Yerel UTS'deki interface numaraları ve türleri (INI) | Satırlardaki `interface` | `LINES`, `stations/lab1.toml` |
| Hangi interface'ler arasında loopback var | Loopback testleri | `LOOPBACKS` |
| Config anahtar adları ve güvenle yazılabilecek bir ayar | `config = {...}` ve config testi | `CONFIG`, istasyon |
| Filtre gövdesinin gerçek biçimi | `read_filter` / `write_filter` dönüşümü | `real.py` |
| Zaman birimi (mikrosaniye mi) | `time_unit` | gerekirse `[httpcom] time_unit = ...` |
| Wrapper thread-safe mi | Okuma thread'leri aynı anda `get` çağırır | `real.py`, rapor |
| Python sürümü (3.10 ise `pip install tomli`) | İstasyon dosyası okuma | kurulum notu |

Cevabı bulamadığın bir iş varsa işi durdurma: raporda "kullanıcıya soruldu" diye işaretle, geri kalanla devam et.

## 7. Testte kullanımı

İstasyon testin yanında, sabit bir yolla verilir; kütüphanede ayar ya da `--station` yok. Örnekler cihazsız çalışır
(`stations/sim.toml`): `projects/example_project/tests/`.

pytest (`conftest.py`, koşu boyunca tek Bench):

```python
STATION = Path(__file__).resolve().parents[3] / "stations" / "sim.toml"     # gerçek masa: lab1.toml

@pytest.fixture(scope="session")
def bench():
    with Bench(STATION, MyChannels, [ProjectBase]) as b:
        yield b

def test_send_and_wait_for_the_answer(bench):
    status = comut(DEST, SRC, 0x20)
    status.has_new()
    assert bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX))
    assert bench.comm.wait_new(status, timeout=1.0) == 1
```

unittest (sınıf başına tek Bench):

```python
class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bench = Bench(STATION, MyChannels, [ProjectBase])
        cls.bench.open()

    @classmethod
    def tearDownClass(cls):
        cls.bench.close()
```

- Sahte UTS'de cihazın cevabı `bench.adapters.adapter_of(kanal).inject(...)` ile verilir; gerçek masada bu satır olmaz.
- Koşma: `python -m pytest -q` (bu örnekler de toplanır), `python -m unittest projects.example_project.tests.test_example_unittest`.

## 7b. Test başı ve sonu (`bench.test()`)

Bir testin eklediği şeyler testin sonunda geri alınır, böylece testler birbirini etkilemez. Testler yine
`comm.start`, `comm.on_receive`, `comm.adapter.add_filter`, `bench.power.set` kullanır; Bench'e özel çağrı yoktur.

```python
# pytest (conftest.py)
@pytest.fixture(autouse=True)
def each_test(bench):
    with bench.test():              # = bench.begin_test() ... bench.end_test()
        yield

# unittest
def setUp(self):    self.bench.begin_test(self)
def tearDown(self): self.bench.end_test()
```

- `begin_test()`: o an çalışan periyodikleri ve aboneleri not eder; her mesajın `rx_history`'sini ve
  `comm.unknown` listesini temizler.
- `end_test()`: testte başlatılan periyodikleri durdurur, testte eklenen aboneleri kaldırır, testte filtresi değişen
  kanalları eski filtreye, testte `bench.power.set` ile değişen çıkışları eski gerilim / akıma (ve bilinen ovp'ye)
  döndürür. Her adım çalışır, ilk hata sonda verilir.
- Yalnızca test kapsamı: test başlamadan önce başlatılan (setUpClass, fixture) her şey kalır.
- Geri alınmayanlar: adaptör tamponları (yerine history temizlenir), güç aç / kapa durumu, DUT.

## 7c. Doğrulama ve log: mevcut assertion yapısına bağlama

Altyapıda `asl_testing/testing/verify.py` (verify_* / soft_verify_*) ve `asl_testing/testing/log.py` (sink'ler) var; kullanıcının
`assert_expansion` modülünü ve conftest'ini altyapı tanımaz. Bağlama projenin conftest'inde yapılır, sırayla dene:

1. Hiçbir şey bağlamadan koş (`pytest --report-html --keep-json`). `verify_*` satırları (`CHECK ... -> PASSED`)
   raporda step'lerin altında görünüyorsa iş bitti.
2. Görünüyor ama biçim farklıysa conftest'e: `log.use(ExpansionSink(logger))` (`logger` = conftest'in logger'ı).
3. Hâlâ biçim tutmuyorsa: `assert_expansion.py` ve conftest'i oku; EXPECTED / ACTUAL / RESULT satırlarının tam
   metnini, logger adını ve seviyesini bul. Projede (`asl_testing` içinde DEĞİL) bir `Sink` alt sınıfı yaz:
   `write_check(check)` (check.name, op, expected, actual, passed, result) bu satırları birebir aynı yazsın,
   `write_note(level, text)` düz satır. conftest'te `log.use(BizimSink(logger))`. Modülün kendisine dokunma,
   repoya kopyalama.
4. Kontrol: bir testte `verify_equal(1, 2, "deneme")` ve `assert actual(1) == 2, "deneme"` yan yana; raporda iki
   kayıt aynı görünmeli. Soft hata (`soft_verify_equal`) test sonunda FAILED olmalı (pytest.ini'de
   `-p asl_testing.testing.pytest_plugin` var mı bak).

Rapor: kullanıcının `step` / `soft_step`'i ve pytest-reporter-html aynen kalır; `verify` kayıtları açık adımın altına
düşer. Adım kutusu yalnızca içinden istisna çıkınca FAILED olur (soft hata kırmızı satır, test FAILED).

## 7d. Kurallar ve kapsamlar

Kurallar test sürerken arka planda gelen paketleri izler. Bir ihlal yalnızca `RULE grup/ad: sebep (seviye)`
satırı yazar; test gövdesinde ya da adımda istisna atmaz, bu yüzden `step` / `soft_step` ve rapor aynen kalır.

```python
from asl_testing import rules, NotReceived, Periodic, Counter, Range, rule

@rules(NotReceived(fault_msg))                      # yalnızca bu testte: bu mesaj gelmemeli
def test_normal_mod(bench): ...

@rules(Periodic(status, 0.1).when(lambda: mode.value == OPERATIONAL))   # yalnızca koşul doğruyken
class TestCalisma(unittest.TestCase): ...           # sınıfın her testinde

def test_hata_enjeksiyonu(bench):
    bench.rules.expect_violation("crc", count=1)    # CRC hatası beklenir; gelmezse FAILED
    bench.rules.allow("timing")                     # bu testte timing grubu yalnızca uyarı
    with bench.rules.suspended("integrity"):        # bu blokta integrity kuralları bakmaz
        ...
    bench.rules.add(Range(status, "temp", 0, 80))   # yalnızca bu testte

bench = Bench(STATION, MyChannels, [ProjectBase], rules=[Counter(status, "cnt")])   # her testte
```

| Grup | Kurallar | Varsayılan |
|---|---|---|
| integrity | `Crc` (fail), `ExtraBytes` (warn), `UnknownPacket` (fail), `LinkOk` (error) | Bench'te hep açık |
| timing | `Periodic(msg, period, tolerance)`, `NotReceived(msg)`, `ReceivedWithin(msg, s)`, `RxTimeoutWarning` (warn) | `RxTimeoutWarning` açık |
| content | `Counter(msg, field, step, wrap)`, `Range(msg, field, low, high)`, `InList(msg, field, values)`, `@rule` | kapalı |

- Seviyeler: **fail** soft hata olur, test sonunda FAILED; **error** testin sonunda (teardown) `RuleError` verir,
  test ERROR; **warn** yalnızca satır. Seviye kurala verilir: `Periodic(status, 0.1, severity="warn")`.
- Kendi kuralı: `@rule` ile bir fonksiyon `event -> sebep ya da None` (`@rule(severity="warn", events=(InvalidReceived,))`), ya da `Rule` alt sınıfı.
- `expect_violation(ad, count=None)`: beklenen ihlal FAILED yazmaz; hiç gelmezse (ya da sayı tutmazsa) FAILED.
- Kapsamlar: `bench.suite()` (ya da `begin_suite()` / `end_suite()`) bir test grubunun (sınıf) başı ve sonu; grupta
  başlatılan periyodik, abone, filtre, güç değeri ve kural grup sonunda geri alınır. Test kapsamı onun içindedir.

```python
# pytest (conftest.py)
@pytest.fixture(scope="class", autouse=True)
def each_class(bench):
    with bench.suite():
        yield

@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    with bench.test(request.node):      # request.node: @rules dekoratörünü okumak için
        yield

# unittest
@classmethod
def setUpClass(cls):    cls.bench.begin_suite()
def setUp(self):        self.bench.begin_test(self)
def tearDown(self):     self.bench.end_test()
@classmethod
def tearDownClass(cls): cls.bench.end_suite()
```

Local AI için işler:
- Gerçek adaptörde bağlantı hatası `LinkError` olarak yayınlanmalı (LinkOk kuralı onu ERROR yapar).
- Projede gereken içerik kuralları (sayaç alanı adı, aralıklar) ICD'den yazılır; `asl_testing` içine değil, projenin
  conftest'ine ya da test dosyasına.

## 7e. Node ve DUT

**Node:** masadaki bir birimi taklit eder (CANoe simülasyon node'u gibi). İstasyon dosyası hangi node'ların olduğunu
söyler; gerçek masada `[nodes]` yoktur, gerçek birim cevap verir, testler aynı kalır.

```python
from asl_testing import Direction, MessageSent, Node, on

class DeviceNode(Node):
    scenario = "normal"                          # test değiştirebilir, test sonunda geri döner

    def messages(self):                          # bench açılınca bir kez kurulur (self.answer)
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

    def on_open(self):
        self.every(0.05, self.play_status)       # periyodik iş (bench kapanana kadar)

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)    # testin gönderdiği her istek
    def answer_request(self, values):
        if self.scenario != "no_answer":
            self.play(self.answer)               # sim: cihaz göndermiş gibi gelir; gerçek hatta: self.send(...)
```

```toml
[nodes]
device = "projects.example_project.nodes:DeviceNode"
```

- Testte: `bench.node("device").scenario = "no_answer"`. İstasyonda olmayan node `LookupError` verir.
- `@on(msg)` alınan her geçerli paket, `@on(msg, MessageSent)` gönderilen her paket (values: paketin kopyası),
  `@on(LinkError)` bir olay türü. Node mesajı kendi kanalından gönderir: `send`, `start`, `stop`; `play` (sim),
  `every(period, fn)`.
- Node bench açılınca kurulur; mesajları, işleyicileri ve periyodikleri koşu boyunca kalır. Testte (suite'te)
  değiştirilen özellikleri kapsam sonunda geri döner (`_` ile başlayanlar hariç).

**DUT:** cihazı izleyen node; cevap vermez, paketlerden durumu çıkarır.

```python
from asl_testing import Dut, on

class MyDut(Dut):
    heartbeat = STATUS                           # paketleri geldikçe canlı
    lost_after = 0.3                             # gelmezse "LOST"
    boot_timeout = 2.0
    ready = "OPERATIONAL"                        # ensure() varsayılanı

    @on(STATUS)
    def read_status(self, values):
        self.state = {0: "BOOTING", 1: "PBIT", 2: "OPERATIONAL", 3: "IBIT", 7: "FAULT"}.get(values.comut[0])

    def go_IBIT(self):                           # request("IBIT") bunu çağırır
        self.send(comut(SRC, DEST, 0x51, direction=Direction.TX, comut=(1, 0)))

    # isteğe bağlı durum yöneticisi
    transitions = {"OFF": {"BOOTING"}, "BOOTING": {"PBIT", "LOST"}, "OPERATIONAL": {"IBIT", "FAULT", "LOST"}}
    max_time = {"BOOTING": 1.0}
    def on_enter_FAULT(self, before): ...        # on_enter_<DURUM>(before), on_exit_<DURUM>(after)
    def restart(self): ...                       # varsayılan: güç kapat, off_time, aç
```

```toml
[dut]
class = "projects.example_project.dut:MyDut"
```

| Testte | Ne yapar |
|---|---|
| `bench.dut.ensure()` / `ensure("PBIT")` | Durumda değilse: `OFF` ise gücü açar, `recover_from` (`LOST`, `FAULT`) ise `restart()`; `boot_timeout` bekler; olmazsa `DutNotReady` (test ERROR) |
| `bench.dut.state` | Şu anki durum (ilk paketten önce `None`) |
| `bench.dut.wait_state("FAULT", timeout=2)` | True / False |
| `bench.dut.request("IBIT", timeout=3)` | `go_IBIT()`, cihaz geçmeli (kontrol satırı; geçmezse test durur) |
| `bench.dut.request("IBIT", timeout=2, reached=False)` | Negatif test: istek gider, cihaz geçmemeli |
| `bench.dut.history`, `time_in("BOOTING")` | Geçişler (zaman, önce, sonra), bir durumda geçen süre |
| `power_on()`, `power_off()`, `restart()` | `[power]` üzerinden; `power_off` durumu `OFF` yapar |

- Durum adları projenin. Altyapı yalnızca `OFF` (açılıştan beri heartbeat yok ya da `power_off`) ve `LOST`
  (heartbeat kesildi) koyar. DUT durumu test sonunda geri alınmaz.
- Durum yöneticisi yalnızca cihazın yaptığını denetler (`request` her zaman gönderilir): tabloda olmayan geçiş
  `RULE dut/transition: A -> B`, `max_time` aşımı `RULE dut/time` (seviye fail). Denetlenmez: ilk görülen durum,
  `OFF`'a geçiş, tabloda anahtarı olmayan durumdan çıkış. `allow("dut")`, `expect_violation("dut/transition",
  count=1)`, `suspended("dut/time")` diğer kurallar gibi.
- Her durum değişimi log satırıdır (`DUT A -> B`), raporda açık adımın altında görünür.

Local AI için işler:
- Projenin gerçek DUT sınıfı: heartbeat / durum mesajı ve mod değerleri ICD'den, `go_<DURUM>` komutları, gerekiyorsa
  `restart()` (reset komutu) ve `transitions` tablosu. `projects/<proje>/dut.py`, istasyonda `[dut] class`.
- Gerçek masa istasyonunda `[nodes]` yazılmaz (sim'deki cihaz node'u yalnızca `sim.toml`'da).

## 7f. Ön koşul, olay, elle güç (Faz 6)

- Tanımlar projede tek dosya: `projects/<proje>/conditions.py` (`@precondition_def`, `@event_def`), conftest'te
  import edilir. Testler `@precondition("ad")` (her testten önce) ya da `@after_event("ad")` (sınıfta bir kez,
  `bench.event_record("ad")` ile kayıt) kullanır. Ayrıntı `docs/USAGE.md` ve `docs/TASARIM_FAZ6.md`.
- History artık test başında silinmez; `bench.test_mark` ile test başından sonrasına bakılır.
- PSU yoksa `bench.power` = `ManualPower` (tkinter Evet/Hayır). Şirketin mevcut manual step penceresini bağlamak
  için conftest'te: `from asl_testing.bench import manual; manual.use(benim_pencerem)` (soru metni alır, True/False döner).
- unittest: `BenchTestCase` taban sınıfı (station/channels/projects sınıf özellikleri), modül sonunda `close_benches()`.

Local AI için işler:
- Projenin gerçek ön koşulları ve olayları (ör. powerup, ibit, fault): tetik komutları ve `until` durumları ICD'den.
- Mevcut manual step penceresini `manual.use` ile bağlamak.

## 7g. Koşu dosyaları

- `Bench(..., log_dir="logs/runs")` ya da `BenchTestCase.log_dir`: koşu başına `logs/runs/<tarih_saat>_<istasyon>/`
  içinde `traffic.csv` (paketler + TEST_BEGIN/TEST_END gibi sınır satırları) ve `errors.log`. Ayrıntı USAGE.md.

## 7h. Test kimliği (`@spec`)

- `@spec(id=..., requirements=[...], description=..., type=..., priority=...)` test başında log'a satır yazar
  (varsayılan `SPEC id: ...`), koşu klasörüne `spec.csv`.
- Local AI için iş: projedeki conftest'in `@pytest.mark.requirement` / `description` marker'larını log'a yazdığı
  satır biçimini bul; `@spec` satırlarını aynı biçimde yazdırmak için conftest'te
  `from asl_testing.testing import spec as spec_mod; spec_mod.use_format(lambda s: [...])` yaz (Spec alanları:
  id, requirements (tuple), description, type, priority, extra). `asl_testing` içinde değişiklik gerekmez.

## 8. Güç kaynağı (`[power]`, `bench.power`)

İstasyon dosyası güç kaynağını da tutar; Bench onu kurar. Modeller `asl_testing/psu/`: `cpx400dp`, `genesys`,
`n5700`, `scpi`, `sim`; bağlantı `tcp` (varsayılan), `serial`, `visa`.

```toml
[power]
type = "cpx400dp"
host = "192.168.1.60"
switch = [1]
[power.output.1]
voltage = 28.0
current = 3.0
```

- `bench.open()` değerleri yazar, çıkışı **açmaz**; testte `bench.power.on()` / `off()` / `cycle()` / `set(...)` /
  `measure()`. `[power]` yoksa `bench.power` `None`.
- Sürücüler yalnızca emülatörle test edildi. Gerçek cihazda ilk iş: `identify()`, bir çıkışa düşük gerilim yazıp
  `settings()` ile geri okumak, `on` / `off`, `measure()`. Farkları (komut, cevap biçimi, satır sonu) rapora yaz;
  sürücüyü düzelt ve `tests/test_psu*.py` geçmeye devam etsin.
- Kullanıcıdan gereken: cihaz modeli, IP ya da COM portu, hangi çıkışın DUT'a bağlı olduğu, güvenli gerilim / akım.
