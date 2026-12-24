---
name: asl-test-migration
description: Mevcut proje ve test dosyalarını asl_testing altyapısına uyarlar; her referans test için bir unittest ve bir pytest dosyası üretir, test başındaki attribute bloklarını aynen korur.
---

# asl_testing test ve proje uyarlama

Bu skill, eski yapıyla yazılmış proje tanımlarını (mesajlar, header, CRC, kanallar) ve testleri
`asl_testing` altyapısına uyarlar. Her referans test dosyası için **iki dosya** üretir: biri `unittest`,
biri `pytest`. Test mantığı, test adları ve her testin başındaki attribute bloğu (gereksinim, açıklama,
yorum vb.) **değişmeden** korunur.

Hedef: dal `v2.3-adapter-impl` (Bench, istasyon dosyası, `lib/` düzeni). Yeni test yazmak `asl-test-dev`'in,
altyapıyı değiştirmek `asl-infra-dev`'in işidir.

## 0. Önce oku (her oturumda)

Altyapıyı tahmin etme; şu dosyaları oku ve oradaki API'yi kullan:

| Dosya | Neden |
|---|---|
| `docs/local-ai/kullanim/01`, `02` | Mesaj, header, alan tipleri, history, Comm; kanal, adaptör, istasyon |
| `docs/local-ai/kullanim/03`, `04`, `05` | Bench kapsamları; pytest fixture'ları ve `BenchTestCase`; `verify_*` ve log |
| `docs/local-ai/kullanim/13` | Proje klasör yapısı, sihirbaz (`asl-ui new`) |
| `docs/TEST_API.md` | Bütün API'nin tablosu |
| `projects/example_project/` | Proje dosyalarının ve testlerin çalışan örneği (kanal, header, mesaj, node, DUT) |
| `docs/local-ai/eksikler/acik_noktalar.md` | Desteklenmeyenler |

Kullanıcının verdiği şunları da oku:
- **Referans testler:** dönüştürülecek test dosyaları.
- **Kullanıcının test base'i:** `setUp` / `tearDown` vb. metodları olan sınıf. Adı ve yeri kullanıcıdan alınır.
- **Eski proje dosyaları:** mesaj tanımları, header / footer, CRC, kanal / protokol bilgisi.

Bir şey belirsizse tahmin etme; listeye yaz ve kullanıcıya sor (bkz. adım 1).

## 1. Envanter ve eşleme raporu (dosya yazmadan önce)

Önce hiçbir dosya yazma. Şu raporu çıkar ve kullanıcının onayını bekle:

1. **Referans test listesi:** dosya → sınıflar → test metodları (sırasıyla), her testin attribute bloğu
   (biçimiyle birlikte: decorator, docstring, yorum bloğu, sınıf özniteliği, sözlük...).
2. **Kullanıcının test base'i:** metodları, `setUp` / `tearDown` içinde ne yapıldığı, testlerin ondan
   kullandığı yardımcılar.
3. **Eski proje → yeni proje eşlemesi** (bölüm 3'teki tablo): her eski sınıf / kavram için yeni karşılığı.
4. **Eski test API'si → yeni API eşlemesi** (bölüm 4'teki tablo): testlerde kullanılan her eski çağrı.
5. **Eşleşmeyenler:** karşılığı bulunamayan her şey, nedeniyle birlikte.
6. **Sorular:** kullanıcıya sorulacaklar.

## 2. Çıktılar ve dosya düzeni

Proje yoksa iskelet sihirbazla kurulur (`--channel KodAdı=kanal.adı:protokol:arayüz`, kanal başına bir kez):

```
asl-ui new <klasör> --name <proje> --channel CONTROL=rs422.p0:rs422:0 --no-example
```

```
<proje>/
  pyproject.toml                  # [tool.asl], [tool.pytest.ini_options]
  lib/project/                    # uyarlanmış proje (bölüm 3): settings, types, channels, header,
                                  #   conditions, rules, fixtures (bench, each_class, each_test)
  lib/icd/messages.py             # mesaj sınıfları
  lib/icd/instances.py            # testlerin paylaştığı mesaj nesneleri
  lib/helpers/
      user_base.py                # kullanıcının test base'i (değiştirilmeden) ya da onu import eden satır
      project_case.py             # kullanıcının base'i + BenchTestCase birleşimi (unittest)
      case_fixtures.py            # aynı hazırlık pytest fixture'ı olarak
  stations/sim.toml, <masa>.toml  # kanal -> hat, güç, node, DUT
  test_cases/
      conftest.py                 # pytest_plugins = ["lib.project.fixtures", "lib.helpers.case_fixtures"]
      unittest_suite/test_<referans>.py
      pytest_suite/test_<referans>.py
  MIGRATION_REPORT.md             # bölüm 7
```

- Her referans dosya için **tam olarak iki** dosya: `test_cases/unittest_suite/test_<ad>.py` ve
  `test_cases/pytest_suite/test_<ad>.py`. `<ad>`, referans dosyanın adından gelir.
- İki klasör ayrı koşulur (proje kökünden); unittest sınıfları pytest altında da koştuğu için aynı testler iki
  kez sayılmaz ve aynı koşuda iki Bench açılmaz:
  ```
  python -m unittest discover -s test_cases/unittest_suite
  python -m pytest
  ```
  Bunun için `pyproject.toml`'da `testpaths = ["test_cases/pytest_suite"]`. Klasörlere `__init__.py` konmaz.
- `pytest_plugins` yalnızca `test_cases/conftest.py`'de olur; alt klasörde pytest reddeder.

## 3. Proje dosyalarını uyarlama

### Hedef yapı (`lib/project/`, `lib/icd/`; çalışan örnek `projects/example_project/`)

| Dosya | İçerik |
|---|---|
| `settings.py` | `ENDIAN = "little"` ya da `"big"`: projenin bayt sırası, tek yer |
| `types.py` | Özel alanlar: `class Length16(LengthType, endian=ENDIAN)`, `class Counter8(CounterType, endian=ENDIAN)`, `class CRC16(ChecksumType, endian=ENDIAN)` + `compute()`, `AsciiType`, bit alanlı `FieldType` (`on_init`, `after_send`) |
| `framing.py` | Gerekirse mesajın dışındaki zarf (`Envelope`: `on_send`, `on_receive`, `offset`); doğrudan COM portundan okunan kanalda `LengthSplitter` |
| `channels.py` | `class Channels(ChannelSet)`: `CONTROL = Channel("rs422.p0")`, `DIAG = Channel("ethernet.p1", Framing(...))`, 1553'te `Channel("mil1553.p0", byte_order=...)`. Kanal yalnızca addır; protokol ve interface numarası yazılmaz |
| `stations/<ad>.toml` | `[interfaces]`: her kanal için `via` ve hattın ayarı (`protocol`, `interface`, `port` ...); `[power]`, `[nodes]`, `[dut]` |
| `header.py` | `class ProjectBase(BaseMessageStructure, endian=ENDIAN)`: ortak header alanları, `_channel`, `_direction`, `_timing`, `__init__`; aileler: `_signature = Signature("alan1", "alan2")` ya da `_signature = None` (kanala göre bulunur) |
| `lib/icd/messages.py` | Mesaj sınıfları: `_fields_` (CRC en sonda), `_defaults`, gerekirse `_direction`, `_channel`, `_variable_size` + `body_size()`, `_history` |
| `lib/icd/instances.py` | Testlerin kullandığı nesneler: `STATUS = motor_status(DEST, SRC, 0x31)` |
| `rules.py`, `conditions.py` | Her testin ortak kuralları (`project_rules()`); `@precondition_def` / `@event_def`. Referansta karşılığı yoksa boş kalır |

### Kurallar

- **Bayt düzeni birebir korunur.** Her mesajın alan sırası, tipi, bit genişliği ve toplam boyu eski
  tanımla aynı olmalı. Doğrulama: aynı değerlerle eski ve yeni nesnenin `bytes(...)` çıktısı aynı (bölüm 6).
- **Endian sadece `settings.py` → `ENDIAN`**; proje sınıfı ve bütün özel tipler `endian=ENDIAN` alır.
  `BigEndianStructure` / `LittleEndianStructure` tabanı yazılmaz (`metaclass conflict` verir).
- **Bir bit grubu tek tiple yazılır** (ör. hepsi `c_uint8`); karışık tip Python sürümüne göre farklı yerleşir.
- **CRC her mesajın son alanıdır** (header'da değil). Algoritma `ChecksumType.compute()` içinde.
- **Length** header + gövde + CRC toplamıdır; **Counter** her gönderimde artar. İkisi de elle hesaplanmaz.
- **1553:** her alan 16 bit sınırında; `Channel(..., byte_order=...)` `ENDIAN` ile aynı.
- **Kimlik (signature):** paketi tanıyan alanlar ailenin `Signature(...)`'ına yazılır; değerleri mesaj
  nesnesi oluşturulurken verilir (ör. `ProjectBase.__init__` parametreleri).
- Eşleşmeyen bir eski davranış varsa sessizce atlama: `# TODO(migration): ...` ve rapora yaz.

### Eski yapı → yeni yapı (genel eşleme; eski projeye göre düzelt)

| Eski kavram (ör. v1) | Yeni karşılık |
|---|---|
| `BaseMessage` + `BaseHeader` / `BaseFooter` | `ProjectBase(BaseMessageStructure, endian=ENDIAN)` + aileler; footer'daki CRC mesajın son alanı |
| `Header1` (header alanları) | `ProjectBase._fields_` |
| `CRC16` (footer / checksum sınıfı) | `types.py` → `class CRC16(ChecksumType, endian=ENDIAN)` + `compute()` |
| Length / counter alanının header'daki yeri | `LengthType` / `CounterType` alt sınıfı, header alanının tipi olarak |
| `MessageMetadata(protocol, interface, direction, periodic, period_ms)` | `_channel = Channels.Y`, `_direction = Direction.TX/RX`, `_timing = Timing(period_s)` (ms → s) |
| `@message(...)` decorator ile verilen header değerleri | `ProjectBase.__init__` parametreleri ya da `_defaults` |
| Signature (offset + mask) | Ailede `Signature("alan", ...)` |
| Protokol / interface numarası, port, baudrate | İstasyon dosyasında kanalın satırı (`[interfaces]`); mesaja kanal `_channel` ile |
| Güç kaynağı kodu, cihaz simülatörü | İstasyonda `[power]`; `Node` sınıfı + `[nodes]` |
| Endian seçimi | `settings.py` → `ENDIAN` |

## 4. Testleri uyarlama

### Değişmezler (en önemli kurallar)

1. **Attribute bloğu aynen korunur.** Her testin başındaki blok (decorator, docstring, yorum, sözlük,
   sınıf özniteliği — biçimi ne ise) karakter karakter aynı kalır: aynı alanlar, aynı sıra, aynı metin,
   aynı yer (testin hemen üstü / ilk satırı). İki çıktı dosyasında da aynı.
2. **Test adları, sırası ve sayısı korunur.** Hiçbir test silinmez, birleştirilmez, bölünmez.
3. **Beklenen değerler, toleranslar, süreler, adım sırası değişmez.** Sadece çağrı biçimi değişir.
4. **Yorumlar korunur.** Testin içindeki adım yorumları yerinde kalır.
5. **Dönüştürülemeyen test silinmez:** `@unittest.skip("migration: <neden>")` /
   `@pytest.mark.skip(reason="migration: <neden>")` + `# TODO(migration): ...` + rapora yazılır.
6. **Testte UTS, port ya da interface adı geçmez.** Sadece `bench` / mesaj nesneleri / yardımcılar kullanılır.
7. **Yeni davranış eklenmez.** `@precondition`, `@rules`, `@spec` gibi etiketler kendiliğinden konmaz; öneri olarak
   rapora yazılır. Varsayılan kurallar (checksum, bilinmeyen paket ...) her testte açıktır: referansta geçen
   bir test yalnızca kural yüzünden kalırsa kuralı kapatma, rapora yaz ve sor.

### Kullanıcının test base'i

- **unittest:** kullanıcının base'i değiştirilmez. `lib/helpers/project_case.py` içinde ikisini birleştiren
  bir sınıf yazılır:
  ```python
  class ProjectTestCase(UserTestBase, BenchTestCase):
      """User's TestBase on top of BenchTestCase: the opened bench is self.bench."""
      station, channels, projects, log_dir = STATION, Channels, PROJECTS, LOG_DIR
      rules = project_rules
  ```
  - `STATION`, `PROJECTS`, `LOG_DIR` `lib/project/fixtures.py`'den gelir; istasyon tek yerde seçilir.
  - Kullanıcının `setUp` / `tearDown`'ı `super()` çağırmıyorsa Bench kapsamı hiç açılmaz. O zaman sıra elle
    kurulur: önce `BenchTestCase.setUp(self)`, sonra `UserTestBase.setUp(self)`; `tearDown`'da tersi, `try /
    finally` ile. `setUpClass` / `tearDownClass` için de aynısı. `super()` çağırıyorsa elle kurma, iki kez açılır.
  - Kullanıcı base'inin yardımcı metodları aynen kullanılabilir kalır.
- **pytest:** aynı hazırlık `lib/helpers/case_fixtures.py` içinde fixture olur:
  ```python
  @pytest.fixture
  def case(bench, each_test):
      """Same preparation as ProjectTestCase.setUp / tearDown, for pytest tests."""
      ctx = UserContext(bench)                # user's setUp steps
      yield ctx
      ctx.teardown()                          # user's tearDown steps
  ```
  `each_test`'e bağlı olduğu için hazırlık test kapsamının içindedir: başlattıkları test sonunda geri alınır.

### Sınıf yapısı

- **unittest dosyası:** referanstaki sınıf ve metod yapısı birebir; taban `ProjectTestCase`
  (yalnızca donanımda koşan test için aşağıdaki tabloya bak).
- **pytest dosyası:** aynı sınıf adları, **düz sınıf** (`class TestX:`, `unittest.TestCase`'ten türemez),
  aynı metod adları; hazırlık fixture'dan gelir:
  ```python
  class TestMotor:
      <ATTRIBUTE BLOCK — referanstan aynen>
      def test_start_request(self, case, bench):
          ...
  ```
  pytest sınıf adlarının `Test` ile başlaması gerekir. Referans sınıf adı `Test` ile başlamıyorsa pytest
  dosyasında `Test<RefAdı>` kullanılır ve raporda belirtilir; metod adları değişmez (`test_` ile başlamıyorsa
  `pyproject.toml`'daki pytest ayarına `python_functions` eklenir, ad değiştirilmez).
- Attribute bloğu bir decorator ise ve `unittest.TestCase`'e bağımlıysa pytest tarafında çalışıp çalışmadığı
  kontrol edilir; çalışmıyorsa `lib/helpers/` içine aynı imzalı ince bir uyarlama yazılır, blok metni yine
  değişmez.

### Eski test API'si → yeni API

unittest'te `self.bench`, pytest'te `bench` fixture'ı; gerisi iki tarafta aynıdır.

| İş | Yeni çağrı |
|---|---|
| Mesaj nesnesi | `lib/icd/instances.py`'deki nesne. Aynı mesajdan testte yeni nesne yaratılırsa kayıtta öncekinin yerini alır ve paketler ona gelir |
| Bir kez gönder | `verify_true(bench.comm.send(msg), "Sent")`; referans sonuca bakmıyorsa `bench.comm.send(msg)` |
| Periyodik gönder / durdur | `bench.comm.start(msg)` (test sonunda kendiliğinden durur) / `bench.comm.stop(msg)` |
| Yeni paket bekle | `msg.has_new()` (göndermeden önce), sonra `verify_greater(bench.comm.wait_new(msg, timeout=t), 0, "ad")` |
| Gönderimi bekle | `msg.has_sent()`, sonra `verify_greater(bench.comm.wait_sent(msg, timeout=t), 0, "ad")` |
| Değer süresi içinde gelmeli (doğrulama) | `mark = bench.mark()`, gönder, `verify_wait(msg, alan=değer, timeout=t, after=mark, name="ad")` |
| Koşul gerçekleşene kadar bekle | `rec = bench.comm.wait_for(msg, lambda m: ..., timeout=t, after=mark)`; kayıt ya da `None` |
| Bulunan paketin değerleri | `rec.snapshot().alan` |
| Son değer | `msg.alan` |
| Bu testte gelen paketler | `msg.rx_history.since(bench.test_mark)` (geçmiş testler arasında silinmez) |
| Birlikte yazılacak alanlar | `with msg.locked_update(): ...` |
| `assertEqual(gelen, beklenen)` | `verify_equal(gelen, beklenen, "ad")`: önce gelen değer. Referansta sıra tersse düzelt |
| `assertTrue` / `assertIn` / `assertLess` / `assertGreater` | `verify_true` / `verify_in` / `verify_less` / `verify_greater` |
| `assertAlmostEqual(a, b, delta=d)` | `verify_approx(a, b, d, "ad")`; `places=n` ise `d = 0.5 * 10**-n` |
| `assertLessEqual`, `assertRaises` gibi karşılığı olmayan | Olduğu gibi kalır (pytest'te `assert a <= b`, `pytest.raises`) |
| Hatayı kaydedip devam eden kontrol | `soft_verify_*` |
| Olay dinleme | `bench.comm.subscribe(EventType, handler, where=msg)` |
| Güç aç / kapa / ölç | `bench.power.on()`, `off()`, `cycle()`, `measure()` |
| Bozuk paket gönderme | `msg.inject(Fault.bad_checksum())`, sonra `send` |
| Cihazı taklit (sadece simülasyon) | İstasyonda `[nodes]`; tek paket için `bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))` |
| Yalnızca donanımda koşan test | Attribute bloğuna dokunmadan testin ilk satırında: `if bench.station.path.stem == "sim": pytest.skip("hardware only")` / `self.skipTest(...)` |
| Yön / periyot | `msg(..., direction=Direction.TX, tx=Timing(0.02))`, `rx=Timing(p, tolerance=n)` |

- `time.sleep` ile "cevap gelmiştir" diye beklemek yerine `wait_new` / `verify_wait` kullanılır; ama
  referans testte bilinçli bir bekleme süresi varsa (ör. "5 s boyunca gönderilmemeli") korunur.
- Bir referans çağrının karşılığı yoksa tahmin etme: skip + TODO + rapor.

### Dosya kuralları

- Her dosyanın başında modül docstring'i ve `__author__ = "İsmail Baysal"`.
- Kod içi yorumlar İngilizce, sade (PEP 257). Docstring'ler kısa ve açıklayıcı.
- Import'lar: `asl_testing` (public API), `asl_testing.testing.verify`, `lib.project...`, `lib.icd...`, `lib.helpers...`.
- Python 3.10 uyumlu.

## 5. Şablonlar

### unittest: `test_cases/unittest_suite/test_<ad>.py`

```python
"""<Referans dosyanın açıklaması>. Migrated from <referans yolu>."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing.testing.verify import verify_wait
from lib.helpers.project_case import ProjectTestCase
from lib.icd.instances import MOTOR_CMD, MOTOR_STATUS


class MotorTests(ProjectTestCase):
    <ATTRIBUTE BLOCK — referanstan aynen>
    def test_start_request(self):
        mark = self.bench.mark()
        with MOTOR_CMD.locked_update():
            MOTOR_CMD.startReq = 1
        self.bench.comm.start(MOTOR_CMD)
        verify_wait(MOTOR_STATUS, running=1, timeout=1.0, after=mark, name="Motor started")


if __name__ == "__main__":
    unittest.main()
```

### pytest: `test_cases/pytest_suite/test_<ad>.py`

```python
"""<Referans dosyanın açıklaması>. Migrated from <referans yolu>."""

__author__ = "İsmail Baysal"

from asl_testing.testing.verify import verify_wait
from lib.icd.instances import MOTOR_CMD, MOTOR_STATUS


class TestMotorTests:
    <ATTRIBUTE BLOCK — referanstan aynen>
    def test_start_request(self, case, bench):
        mark = bench.mark()
        with MOTOR_CMD.locked_update():
            MOTOR_CMD.startReq = 1
        bench.comm.start(MOTOR_CMD)
        verify_wait(MOTOR_STATUS, running=1, timeout=1.0, after=mark, name="Motor started")
```

Nesnelerin alan değerleri test sonunda geri alınmaz: referans her testte yeni nesne kuruyorsa testin yazdığı
alanları `case` / `setUp` hazırlığında başlangıç değerine getir.

## 6. Doğrulama (rapordan önce, hepsi yapılır)

1. **Import:** bütün yeni modüller hatasız import edilir.
2. **Bayt düzeni:** her mesaj için eski ve yeni tanımdan aynı değerlerle oluşturulan nesnelerin baytları
   karşılaştırılır (CRC / sayaç / length dahil). Eski kod çalıştırılamıyorsa en az boy (`ctypes.sizeof`) ve
   alan ofsetleri karşılaştırılır.
3. **Koşum:** iki takım da simülasyon istasyonunda (`stations/sim.toml`) koşulur:
   ```
   python -m unittest discover -s test_cases/unittest_suite
   python -m pytest
   ```
   Simülasyonda cevap veren bir cihaz yoksa RX bekleyen testler zaman aşımına düşer; bu beklenen bir
   durumdur, rapora yazılır (istenirse cihazı taklit eden bir `Node` önerilir). Hata (import, attribute, tip) olmamalı.
4. **Test sayısı:** her referans dosya için referans, unittest ve pytest dosyalarında aynı sayıda ve aynı
   adlarda test var.
5. **Attribute blokları:** her testin bloğu referans, unittest ve pytest dosyalarında birebir aynı.
   Bunu bir script ile kontrol et (`ast` ile her test metodunun decorator listesi ve docstring'i; yorum
   bloğu ise metod tanımından önceki ardışık yorum satırları) ve sonucu rapora yaz.
6. **Koşu dosyaları:** `logs/<tarih_saat>_sim/` içinde `errors.log`'daki `RULE` satırları ve `traffic.csv`'deki
   `RX-INVALID` / `RX-UNKNOWN` paketler; varsa nedeni rapora yazılır (çoğu kez eksik mesaj ya da yanlış signature).

## 7. Rapor: `MIGRATION_REPORT.md`

- Uyarlanan proje dosyaları ve eski → yeni eşleme tablosu.
- Her referans dosya: üretilen iki dosya, test sayıları (referans / unittest / pytest), attribute kontrolü sonucu.
- Skip edilen testler ve TODO'lar, nedenleriyle.
- Bayt düzeni karşılaştırma sonucu (mesaj başına).
- Koşum sonuçları (iki takım), beklenen zaman aşımları ayrı.
- Kullanıcıya açık sorular.

## Çalışma biçimi

- Büyük işler için sırayla: önce proje dosyaları (bölüm 3) ve doğrulaması, sonra testler **dosya dosya**.
  Her referans dosyadan sonra o dosyanın iki çıktısını doğrula, sonra sıradakine geç.
- Altyapının kendisini (`asl_testing/`) değiştirme. Gerekli görünen bir değişiklik varsa öneri olarak rapora yaz.
- Kullanıcının referans testlerini ve test base'ini değiştirme; onlar sadece okunur.
