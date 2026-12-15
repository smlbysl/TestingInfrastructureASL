# Kullanım kılavuzu

Yazar: İsmail Baysal

> Güncel ve tam kullanım kılavuzu: `Bench_Kullanim_Kilavuzu.docx` (proje dosyaları, `guide/`) ve çalışan örnekler
> `examples/usage/`, `examples/*_project/`. Bu belge kısa başvuru içindir; 2026-12-10'da koda göre düzeltildi.

Bu belge nasıl yazılacağını gösterir. Her arayüzün ayrıntılı listesi, test için anlamlı olup olmadığı ve açık tasarım soruları için `docs/TEST_API.md`'ye bak.

Test yazarken bütün isimler tek bir yerden gelir:

```python
from asl_testing import Comm, FakeHttpComAdapter, Timing, Direction, MessageReceived
```

Kütüphanenin iç modüllerine (`asl_testing.runtime`, `asl_testing.message.state` ...) test kodunda gerek yoktur. Mesaj tanımları (`comut`, `request` gibi) ve kanallar proje tarafında tanımlanır ve proje modülünden import edilir. Örnek proje `projects/example_project/` altındadır.

Bu belge, sık yapılan işler için ne yazacağını gösterir. Tam isim listesi için `asl_testing/__init__.py` içindeki `__all__` listesine bak.

---

## 1. Kurulum

Python 3.10 ve üstü: `pip install -e <repo>` (3.10'da `tomli` kendiliğinden gelir).

```python
from asl_testing import Comm, FakeHttpComAdapter
from projects.example_project.header import ProjectBase

adapter = FakeHttpComAdapter()             # gerçek cihazda kendi HttpComAdapter alt sınıfınız (bkz. bölüm 6)
comm = Comm(adapter, [ProjectBase])
comm.open()                            # RX ve TX thread'leri başlar (kanal başına)
...
comm.close()
```

`with` ile de kullanılabilir:

```python
with Comm(adapter, [ProjectBase]) as comm:
    ...
```

`Comm`, test kodunun konuştuğu tek nesnedir. Gönderim, alım, olay aboneliği, HttpCom yönetimi ve izleme servisleri bu nesneden bağlanır.

### İstasyon: `Bench`

Adaptör ve `Comm` kurulumu bir istasyon sınıfında bir kez yazılır; testler istasyonu değil `comm`'u kullanır:

```python
# benches/sim.py
class SimBench(Bench):
    name = "sim"
    projects = [ProjectBase]
    def create_adapters(self):
        return {"httpcom": FakeHttpComAdapter(channels=MyChannels)}   # gerçekte RealHttpComAdapter(wrapper, channels=...)
    def on_reset(self):
        self.adapter.reset()                                  # test başına ek temizlik (isteğe bağlı)

with SimBench() as bench:          # open(): adaptör + Comm
    bench.reset()                  # test başına temiz durum (aynı açık Comm)
    bench.comm.send(...)
    bench.rules.violations()       # son reset'ten beri kural ihlalleri (LinkError, geçersiz paket ...)
```

Testler (unittest: `asl_testing.BenchTestCase`, pytest: `comm` fixture'ı) koşunun bench'ini bir kez açar
(`--station` / `ASL_STATION`, `[tool.asl] station`; ad bir istasyon dosyası ya da `[tool.asl] benches` içindeki bir bench), her testten önce `reset()` çağırır.
İstasyon dosyasıyla (stations/<ad>.toml) bench sınıfı yazmadan da kurulur. Kendi Comm'u gereken test
`self.own_comm(adapter)` kullanır.

### pytest ile koşu: istasyon, `@spec`, rapor

```toml
# pyproject.toml (ayarların tamamı: docs/local-ai/kullanim/15_ayarlar.md)
[tool.pytest.ini_options]
addopts = "-p asl_testing.pytest_plugin"
[tool.asl]
station = "sim"
benches = ["benches.sim", "benches.lab1"]
```

```
pytest                     # [tool.asl] station (sim)
pytest --station=lab1      # gerçek HttpCom istasyonu; testler aynı
pytest -k SRS-123          # bu gereksinimi doğrulayan testler
pytest -m requirement      # @spec'li testler
```
unittest'te istasyon `ASL_STATION=lab1` ile seçilir. Rapor klasörü için
`asl unittest discover -s tests -t .` (pytest'teki `results/<koşu>/` ile aynı dosyalar).

```python
from asl_testing import Change, Kind, Level, Technique, spec, step, verify

@spec(title="Motor mod komutu",                    # kimlik yazılmaz: test_motor.py + tc012 -> MOTOR-TC012
      description="This test case verifies that; the device reports mode 2 within 100 ms after the mode command.",
      requirements=["SRS-123", "SRS-124"], preconditions=["DUT is OPERATIONAL"],
      level=Level.HSI, technique=[Technique.EP], kinds=[Kind.NORMAL], suite="Motor", version="1.1",
      history=[Change("1.0", "2026-10-02", "İlk sürüm"),
               Change("1.1", "2026-11-15", "Süre 100 ms", requirement="SRS-123 rev B")])
def test_tc012_motor_mode(comm):                   # comm: pytest verir (açık, temizlenmiş)
    with step("Motor mod 2'ye alınır", requirements=["SRS-123"]):
        comm.send(cmd)
        verify(what="Motor Mode", msg=status, field="mode", expected=2, within=0.1, since=cmd)
```

Testte ek kod olmadan kaydedilenler: gönderimler (değerleriyle), periyodik başlat / durdur, beklemeler (bulundu /
zaman aşımı, süre), `check` / `expect` / `verify` / `measure` / `expect_*` kontrolleri, LinkError / RxTimeout /
geçersiz paket. Çıktı:

```
results/2026-12-07_013000/
    report.json                          # koşu özeti + baseline, test başına sonuç + spec + adımlar + trace,
                                         # gereksinim tablosu, kapsam, suite'ler, ([tool.asl] requirements) etki analizi
    results.jsonl                        # test başına bir satır
    trace_matrix.csv                     # gereksinim -> test durumları, COVERED / NORMAL_ONLY / ...
    test.log, traffic.csv                # koşunun logu, bütün paketleri ([tool.asl.report] files'ta "traffic" yoksa yazılmaz)
    MOTOR-TC012_013002/                  # test kimliği (ya da adı) + saat; sınıf testleri <Sınıf>_<saat>/ altında
        log.txt, trace.json, traffic.csv, result.json
```

---

## 2. Mesajı göndermek

Mesajlar proje tanımından oluşturulur. Gönderim yönü ve periyot tanımda ya da oluşturma sırasında verilir.

```python
req = request(SRC, DEST, 0x10, direction=Direction.TX)
comm.send(req)                  # bir kez; başarılıysa True
```

İki yönlü mesaj (aynı yapı hem gönderilir hem alınır): `Direction.BOTH` ile tek nesne yerine iki nesne
oluşturun; adları siz seçersiniz. Gelen paket yalnızca RX nesnesine yazılır, gönderilecek değerler bozulmaz.

```python
cmd  = comut(SRC, DEST, 0x21, direction=Direction.TX)   # gönderdiğimiz
echo = comut(SRC, DEST, 0x21)                           # cihazdan gelen (varsayılan RX)
```

RX ve TX'in alanları farklıysa iki ayrı sınıf tanımlayın (ör. `config_set` ve `config_report`).

Periyodik gönderim:

```python
motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.05))
comm.start(motor)               # 50 ms'de bir
...
comm.stop(motor)
```

Bir kanaldaki (ya da hepsindeki) bütün periyodik mesajları birlikte başlatmak ve durdurmak:

```python
comm.start_all(MyChannels.CONTROL)      # CONTROL'de tx=Timing(periyot) tanımlı bütün TX mesajları
comm.start_all()                        # bütün kanallar
comm.stop_all(MyChannels.CONTROL)
comm.stop_all()
```

- `start_all` çağrıldığı anda kayıtlı olan mesajları başlatır; sonradan tanımlanan mesaj kendiliğinden başlamaz.
- Zaten çalışan mesaj yeniden başlatılmaz, zamanı kaymaz. Periyodik `tx` zamanlaması olmayan mesaj başlatılmaz.
- İkisi de başlattığı / durdurduğu mesajların listesini döndürür.
- Bir sonraki gönderim zamanı `önceki planlanan zaman + periyot`: saniyedeki gönderim sayısı periyotla birebir tutar;
  bir gönderim geç kalırsa sonraki tur telafi eder.
- Yüksek hızlı RX'te (ör. 200 Hz) HttpCom alım tamponu iki GET arasında taşabilir: logda
  `receive buffer of ... overflowed`. Çözüm: adaptörün okuma aralığını küçült (`MyHttpCom(..., poll_interval=0.001)`)
  ya da HttpCom tampon boyutunu büyüt. `Comm(..., poll_interval=...)` artık sadece zaman aşımı denetiminin aralığıdır.

HttpCom adaptörünün okuması: kanallar adaptöre verilir; `comm.open()` adaptörü de açar (eski paketler atılır, okuma
başlar), `comm.close()` kapatır. Her kanalı adaptörün kendi thread'i (`HttpComRead-<kanal>`) `poll_interval`'de okur ve
gelen paketi aynı thread'de mesaja işler; GET, frame'i beklemez.

```python
httpcom  = MyHttpCom(channels=MyChannels)            # manual=False (varsayılan), poll_interval=0.005
comm = Comm(httpcom, [ProjectBase])
comm.open()
```

- `manual=True`: adaptör kendiliğinden okumaz; test `comm.receive(ch)` ile okur (tek GET, gelen paketler işlenir,
  frame'ler döner). `wait_*` sadece bekler, okumaz. Bu adaptörün mesajları zaman aşımı denetimine girmez.
  Periyodik okunan kanalda `comm.receive` `AdapterError` verir.
- Frame kendisi okuma yapmaz; `channels` verilmemiş adaptör hiçbir şey okumaz.
- `channels` içinde olmayan kanal okunmaz; o kanalda RX mesajı varsa bir kez hata loglanır.
- Testlerde adaptör `tests/settings.make_adapter()`'dan gelir: `FakeHttpComAdapter(channels=MyChannels)`.
- `comm.adapter.flush()`: HttpCom tamponunu boşaltır.
- Windows: `Comm` açıkken zamanlayıcı çözünürlüğü 1 ms'ye alınır (`timeBeginPeriod(1)`, kapanınca geri verilir) ve
  TX zamanı `time.perf_counter()` ile ölçülür. Aksi halde Windows'ta uyuma ve `time.monotonic()` (Python 3.12 ve öncesi)
  15,6 ms adımlarla ilerler; 5 ms periyot ~64 Hz'de kalır.

Alanları gönderimden önce değiştirmek:

```python
motor.speed = 120
motor.cmd.startReq = 1          # bit alanı
req.request[1] = 50             # dizi elemanı
```

Düz yazma kilitsizdir: periyodik gönderilen bir mesajda iki alanın arasına bir paket girebilir ve gönderim sırasında
yazılan istek biti `after_send` tarafından silinebilir (B12). Birlikte gitmesi gereken alanlar ve istek bitleri
mesajın kilidi altında yazılır:

```python
with motor.locked_update():
    motor.speed = 3
    motor.cmd.mode = 1
    motor.cmd.startReq = 1
```

- Blok başlarken bu mesajın süren bir gönderimi varsa (`after_send` dahil) bitmesi beklenir; blok sürerken bu
  mesajın gönderimi (periyodik ya da `comm.send`) başlamaz. Yazılanlar aynı pakette, birlikte gider.
- İstek biti blok içinde yazılırsa `after_send` onu gönderilmeden silemez (B12).
- Blok kısa tutulur: içinde `sleep`, `wait_new`, `wait_for` olmaz. Blok sürerken bu mesajın periyodik gönderimi
  bekler; aynı kanaldaki diğer mesajlar etkilenmez.
- Blokları arada hiç beklemeden arka arkaya açan bir döngü, periyodik gönderimin kilidi almasını geciktirebilir
  (Python kilidi bekleyenler arasında sıra garantisi vermez).
- Blok içinden `comm.send(motor)` çağrılabilir. Düz atama olduğu için yanlış alan adı hata vermez.

Her gönderimde bir değeri o an hesaplamak için `on_send` kancası kullanılır:

```python
def update_speed(m):
    m.speed = setpoint_now()        # setpoint_now: test kodunun kendi fonksiyonu

motor.on_send(update_speed)         # ya da dekoratör: @motor.on_send
comm.start(motor)                   # her periyodik gönderimde önce update_speed çalışır
```

- Kanca her `pack()` çağrısında, yani her gönderimde (tek seferlik ya da periyodik) çalışır.
- Kancanın yazdığı değerler pakete girer: uzunluk, sayaç ve CRC kancadan **sonra** hesaplanır.
- Periyodik mesajda kanca TX thread'inde çalışır; kısa tutulmalı, beklememeli.
- Kanca mesajın kilidi altında çalışır. Kanca başka bir mesajı `comm.send` ile gönderebilir; ama iki mesajın
  kancası birbirini göndermemeli (ikisi aynı anda gönderilirse birbirini bekleyip kilitlenir).
- Kanca checksum'a dokunmamalıdır; `pack()` onu en son hesaplar.
- Gelen paket için karşılığı `msg.on_receive(fn)`: geçerli paket nesneye yazıldıktan sonra RX thread'inde çalışır.

---

## 3. Cevap beklemek

Tipik istek-cevap testi:

```python
status.has_new()                # önce eski paketleri temizle
comm.send(req)
if comm.wait_new(status, timeout=0.5):
    assert status.comut[0] == expected
else:
    raise AssertionError("cevap gelmedi")
```

- `has_new()` sayacı okur ve sıfırlar. Gönderimden **önce** çağrılması, eski bir paketin cevap sayılmasını önler.
- `wait_new(msg, timeout)` yeni geçerli paket gelene kadar bekler. Dönüş değeri yeni paket sayısıdır, zaman aşımında `0`.
- `peek_new()` aynı sayıyı verir ama sayacı sıfırlamaz. Bir kontrolü tekrarlamak için kullan.

Gönderim tarafı için aynı yapı:

```python
motor.has_sent()
comm.wait_sent(motor, timeout=0.2)   # periyodik mesajın bir sonraki karesi
motor.peek_sent()                    # sıfırlamadan bak
```

`wait_sent` yalnızca başarılı HttpCom gönderimlerini sayar. Hedefin paketi aldığını doğrulamaz; bunun için cevabı `wait_new` ile beklemek gerekir.

Bir yanıtta **belirli bir değeri** beklemek için `wait_for` kullan. `has_new` sadece "paket geldi mi" der;
`wait_for` gelen her paketin değerine bakar:

```python
mark = status.rx_history.mark()            # bundan önceki paketler sayılmaz
comm.send(req)
rec = comm.wait_for(status, lambda s: s.speed == 10, timeout=1.0, after=mark)
assert rec is not None, "speed 10 olmadı"
```

- `wait_for` bir `Record` döndürür; değerler `rec.snapshot()` ile okunur: `rec.snapshot().speed` (parantezle).
- Koşul parametreye bakmalı (`lambda s: s.speed == 10`); `status.speed` mesajın o anki değeridir.

### Testte kısa yollar: `CommTestCase` yardımcıları

`tests/base.py` içindeki `CommTestCase` (ve ondan türeyen `HardwareTestCase`) bekleme ve doğrulamayı `self` üzerinde toplar.
Değer döndürenler paketin değerlerini verir (`.snapshot()` gerekmez):

| Yardımcı | Ne yapar | Bulamazsa |
|---|---|---|
| `self.send(msg)` / `self.start(msg)` | Bir kez / periyodik gönder (periyodik test sonunda durur) | Gönderilemezse test başarısız |
| `self.mark(msg)` | Geçmişteki şu anki konum, `after=` için | — |
| `self.wait_new(msg)` / `self.wait_sent(msg)` | Yeni paket / gönderim bekle | `0` |
| `self.wait_value(msg, koşul, after=None)` | Koşulu sağlayan paketi bekle; `after=0` geçmişin tamamı da | `None` |
| `self.find_value(msg, koşul, last=False)` | Beklemeden geçmişte ara | `None` |
| `self.values(msg, alan)` | Geçmişteki bütün paketlerden bir alanın listesi | `[]` |
| `self.send_and_wait(istek, cevap, koşul, retries=0)` | İşareti göndermeden önce alır, gönderir, cevabı bekler | `None` |
| `self.expect_new` / `expect_sent` / `expect_value` / `expect_in_history` / `send_and_expect` | Aynıları, doğrulayarak | Test başarısız; `show=alan` verilirse gelen son değerler mesajda listelenir |
| `self.expect_no_value(msg, koşul, duration)` | Süre boyunca koşulu sağlayan paket gelmesin | Gelirse hemen test başarısız (gelen değerle) |
| `self.expect_silence(msg, duration)` | Süre boyunca hiç paket gelmesin (öncekiler sayılmaz) | Gelirse test başarısız |
| `self.expect_not_sent(msg, duration)` | Süre boyunca gönderilmesin (ör. `stop`'tan sonra) | Gönderilirse test başarısız |

```python
class MotorTests(CommTestCase):
    def test_counter(self):
        status = rt30_status()
        ack = self.send_and_expect(cmd, status, lambda s: s.mode == 2, show=lambda s: s.mode)
        pkt = self.expect_value(status, lambda s: s.messageCounter == 4, after=0)
        self.assertEqual(self.values(status, lambda s: s.messageCounter.val)[:3], [1, 2, 3])
```

Hata mesajı örneği: `comut: no packet met the condition (waited 1.0 s); last 2: [7, 8]`.

Özel alan tipleri (`CounterType`, `LengthType`, …) sayıyla doğrudan karşılaştırılabilir: `s.messageCounter == 4`,
`int(s.messageCounter)`. `.val` de aynen çalışır. Tek değeri olmayan tipler (yalnız bit alanları, ör. `CmdByte`) sayıyla eşit sayılmaz;
bit alanına adıyla bakılır: `s.cmd.mode == 2`.

### Bütün paketleri görmek: mesaj geçmişi

HttpCom her yoklamada o ana kadar biriken paketlerin hepsini verir. Aynı mesajdan birkaç paket gelirse hepsi
sırayla nesneye yazılır ve `status.speed` sadece sonuncusunu gösterir. Aradaki değerler mesajın geçmişinde durur:

```python
mark = status.rx_history.mark()
comm.start(motor)
...
values = [r.snapshot().speed for r in status.rx_history.since(mark)]
assert values == [0, 10, 20, 30]           # sıra kontrolü
assert status.rx_history.dropped == 0      # kapasite yetti mi
```

- `rx_history.mark()` şu anki konumu verir. `since(mark)` ve `wait_for(..., after=mark)` sadece sonrasına bakar.
- Okumak hiçbir şeyi silmez. İki ayrı yer kendi `mark`'ıyla aynı geçmişi bağımsız okuyabilir (`has_new`'den farkı).
- Her kayıt (`Record`): `seq` (geliş sırası, bütün mesajlar arasında), `timestamp` (HttpCom zamanı), `host_time`,
  `snapshot()` (o paketin değerleri).
- Kapasite mesaj başına son 64 paket. Sınıfta `_history = 256` ya da nesnede `motor_status(..., history=256)`.
  Dolunca en eski düşer, `dropped` artar ve log'a bir kez uyarı yazılır.
- Mesaj nesnesi yeniden oluşturulunca geçmiş boş başlar. Sadece gelen (RX) paketler kaydedilir.

**Birden fazla alanı birlikte okumak:** `status.speed` ve `status.mode` iki ayrı okumadır, arada yeni paket
gelebilir. Aynı paketin değerleri için tek kopya al:

```python
s = status.snapshot()
assert s.speed == 10 and s.mode == 2
```

Zamanla ilgili bilgiler:

```python
status.rx_age          # son geçerli paketten bu yana saniye (yoksa None)
status.rx_timestamp    # HttpCom'un verdiği zaman
status.rx_host_time    # bu makinenin saatine göre zaman
```

Periyodik RX mesajı kesilirse `RxTimeout` olayı gelir; geri gelirse `RxRestored`.

---

## 4. Olaylarla izlemek

Her paket bir olay olarak yayınlanır. Olayı kendi thread'inde işleyen bir handler yazabilirsin.

```python
def on_status(ev: MessageReceived):
    print(ev.host_time, ev.message.comut[0], ev.raw.hex())

sub = comm.on_receive(status, on_status)     # yalnızca bu mesaj
```

Her mesaja değil, bir olay tipinin tamamına abone olmak:

```python
from asl_testing import WireReceived, InvalidReceived

comm.subscribe(InvalidReceived, lambda ev: print("bozuk:", ev.raw.hex()))
comm.subscribe(WireReceived, lambda ev: wires.append(ev.wire))
```

Abonelik bitince:

```python
comm.bus.unsubscribe(sub)
```

Olay tipleri:

| Olay | Ne zaman |
|---|---|
| `MessageReceived` | Geçerli paket alındı |
| `MessageSent` | Mesaj gönderildi (`ev.timestamp`: HttpCom'un POST cevabındaki gönderim zamanı) |
| `InvalidReceived` | Paket geldi ama doğrulanamadı (bozuk CRC, yanlış boy ...) |
| `UnknownReceived` | Hiçbir mesajla eşleşmeyen paket (`ev.channel` ile kanalı belli) |
| `WireReceived` / `WireSent` | Tel üzerindeki ham bayt |
| `RxTimeout` / `RxRestored` | Periyodik RX kesildi / geri geldi |
| `RxOverflow` | HttpCom'un alım tamponu taştı, önceki paketler kayboldu (o GET'in paketleri yine işlenir) |
| `LinkError` | HttpCom hatası (gönderim veya alım; hata cevabında `ev.error.status`, `ev.error.code`) |

Olayın içinde `ev.message`, `ev.raw` (envelope'suz mesaj baytları; tel üzerindeki hali için `WireReceived` / `WireSent`), `ev.host_time`, `ev.image` ve `ev.snapshot()` bulunur. `snapshot()` olayın anındaki değerleri ayrı bir nesne olarak verir; sonraki paketlerden etkilenmez.

---

## 5. Hedefi taklit etmek (simülasyon)

`FakeHttpComAdapter` gerçek cihazın yerine geçer. Cihazın ürettiği paketi `inject` ile verirsin:

Cihazın gönderdiği paket, kanalın başlığıyla birlikte enjekte edilir:

```python
ch = status.channel
wire = ch.framing.envelope.on_send(status.pack())      # başlık varsa eklenir, yoksa değişmez
adapter.inject(ch, wire)
```

`inject` paketi kanalın protokol tanımına (`HttpComAdapter`'daki) göre HttpCom'un döndüreceği biçime çevirir (Ethernet / RS422: bayt listesi,
1553: 16 bitlik değer listesi). Gönderilenleri kontrol etmek için `adapter.posted` kullanılır:

```python
comm.send(req)
path, interface, body = adapter.posted[-1]                 # ("serials", 0, {"message": [...]})
```

Bozuk paket göndermek için baytları değiştirip enjekte edersin:

```python
bad = bytearray(wire)
bad[-1] ^= 0xFF                                        # son bayt (CRC) bozuk
adapter.inject(ch, bytes(bad))
```

Sonuç `InvalidReceived` olarak görülür.

Periyodik cihaz davranışı için bir thread yazıp `inject` çağırmak yeterlidir. `examples/monitor_demo.py` bunun örneğidir.

### Bir düğümü taklit etmek: abonelerle simülasyon

Test sistemi bir düğümün yerine geçebilir (CAPL düğümü gibi): gelen mesaja tepki verir, kendi durumunu periyodik gönderir.
`examples/simulation.py` tam bir örnek; özü:

```python
class NodeSimulator:
    def __init__(self, comm):
        self.command = request(DUT, SIM, 0x10, rx=Timing(0.02, tolerance=5))           # DUT'tan gelen
        self.status = comut(SIM, DUT, 0x20, direction=Direction.TX, tx=Timing(0.05))  # bizim durumumuz
        self.status.on_send(self._fill_status)                     # her gönderimden hemen önce
        comm.on_receive(self.command, self._on_command)            # her geçerli istekte
        comm.subscribe(RxTimeout, self._on_timeout, where=self.command)   # istekler kesilince

    def _on_command(self, event):
        self.mode = event.snapshot().request[0]                    # o paketin değeri
        self.comm.send(self.status)                                # hemen cevap

    def _fill_status(self, msg):
        msg.comut[0] = self.mode
```

- Her handler kendi abone thread'inde çalışır; `on_send` hook'u gönderen thread'de, mesaj kilidi altında çalışır.
- Değerler `event.snapshot()` ile okunur (o paketin değerleri, sonradan gelen paketin değil).
- Gerçek düzenekte örnekteki "fake DUT" kısmı çıkarılır, adaptör olarak `HttpComAdapter` alt sınıfı kullanılır.

---

## 6. HttpCom yapılandırması ve filtreler

Kanalın HttpCom ayarı HttpCom adaptörüne verilir (kanal HttpCom'dan bağımsız kalır); adaptör `open()` sırasında yazar. Her protokolün kendi
config sınıfı var (`EthernetConfig`, `Rs422Config`, `Mil1553Config`); verilmeyen alan varsayılanı alır.
`overwriteEnabled` varsayılan `False`: `True` olursa dolu buffer eski paketlerin üzerine yazar ve overflow
bildirilmez (sessiz kayıp).

```python
httpcom = MyHttpCom(channels=MyChannels, configs={
    MyChannels.DIAG: EthernetConfig(buffersize=2000),
    MyChannels.CONTROL: Rs422Config(baudRate=460800)})

comm.adapter.set_config(MyChannels.DIAG, EthernetConfig(timeoutAsMs=20))   # test sırasında
EthernetConfig.from_body(comm.adapter.get_config(MyChannels.DIAG))         # tipli okuma
```

`comm.adapter` HttpCom'un ayarlarına ve filtrelerine doğrudan erişir:

```python
comm.adapter.set_config(channel, ...)        # hedefin yapılandırması (alan adları örnekte)
comm.adapter.get_config(channel)
comm.adapter.add_filter(status)              # mesajın imzası HttpCom filtresine eklenir
comm.adapter.remove_filter(status)
comm.adapter.get_filter(channel)
comm.adapter.clear_filter(channel)
```

Hedef olarak kanal ya da mesaj verilebilir.

**Açılışta denetim ve test sonunda geri alma.** `config_check` (adaptör parametresi ya da istasyon dosyasında
`[httpcom] config_check`): `"apply"` (varsayılan) yazar, geri okur, tutmayan anahtarları `AdapterError` ile listeler;
`"verify"` yazmadan karşılaştırır; `"none"` yalnızca yazar. Bir testin değiştirdiği config anahtarları ve filtreler
test bitince eski değerine döner (bench `end_test`). HttpCom INIT modundaysa (503) açılış `ready_timeout` saniye
(varsayılan 30) bekler.

**İstek timeout'u.** Her HttpCom isteği cevabı sınırlı süre bekler: Ethernet ve 1553'te 2 sn, RS422'de 3 sn (GET için
de aynı). Süre dolarsa istek başarısız sayılır (`AdapterError`); tekrar denenmez. Gönderimde `comm.send` `False` döner ve
`LinkError` yayınlanır. Hepsi için tek değer vermek istersen:

```python
adapter = FakeHttpComAdapter(timeout=5.0)   # gerçek adaptör için de aynı parametre
```

Gerçek `HttpComAdapter`'ı yazarken `post` ve `get` bu süreyi `timeout` parametresi olarak alır; süre içinde cevap gelmezse
`AdapterError` fırlatmalıdır.

Hatalar `AdapterError` olarak fırlatılır:

```python
from asl_testing import AdapterError
try:
    comm.adapter.set_config(channel, ...)
except AdapterError as e:
    ...
```

---

## 7. Kayıt ve izleme

CSV'ye kayıt (sonradan analiz veya izleme için):

```python
from asl_testing import CommLogger
history = CommLogger(comm, "run.csv")
...
history.close()
```

Hataları ayrı dosyaya yazmak:

```python
from asl_testing import ErrorLog
errors = ErrorLog(comm, "errors.log")
```

Tarayıcıda canlı izleme (`http://127.0.0.1:8050`):

```python
from asl_testing import MonitorService
monitor = MonitorService(comm, [ProjectBase], port=8050)
monitor.start()
...
monitor.stop()
```

Kayıtlı bir CSV'yi testsiz açmak:

```
python -m asl_testing.services.monitor projects.example_project.header:ProjectBase projects.example_project.messages
```

Logging standart `logging` modülüyle yapılır: `asl_testing.*` logger'ları. `Comm(..., logger=x)` ile hepsini tek bir logger'a yönlendirebilirsin.

---

## 8. Kanallar ve protokoller (interface kullanımı)

Bu bölüm proje tanımında kullanılır, test kodunda değil.

### Kanal tanımı

Kanal mantıksal bir arayüzdür: hat türü (link) + port adı. Hangi sürücüden (HttpCom, seri, UDP) gittiği istasyon
dosyasında yazılır (`stations/<ad>.toml`, `[interfaces] "rs422.p1" = { via = "httpcom", ... }`):

```python
from asl_testing import Channel, ChannelSet, Framing, Mil1553Channel

class MyChannels(ChannelSet):
    CONTROL = Channel("rs422.0")                                 # RS422; HttpCom interface = port adının rakamları
    DIAG    = Channel("ethernet.1", Framing(envelope=EthHeader()))  # 8 baytlık başlıkla
    BUS_A   = Mil1553Channel("mil1553.1", byte_order="big")      # 1553, kelime sırasıyla
```

Eski yazım (`Rs422Channel(0)`, `EthernetChannel(1)`) hâlâ çalışır ve `"rs422.0"`, `"ethernet.1"` adını verir.

- Bir interface'in tek kanalı vardır. Aynı interface iki kez tanımlanırsa `ChannelSet` tanımlanırken hata verir.
  Farklı protokollerde aynı numara (Ethernet 1, 1553 1) farklı interface'tir.
- Mesaj kanalını sınıf varsayılanından (`_channel = MyChannels.CONTROL`) ya da nesne oluştururken (`channel=`) alır.

### Protokol: HttpCom'a ne gider

Kanal yalnızca hat türünü taşır (`ch.link`: ethernet, rs232, rs422, rs485, mil1553); HttpCom adaptörü onu kendi
protokolüne eşler (seri hatların hepsi `"rs422"`). O protokolün HttpCom'da
nasıl yazıldığı `HttpComAdapter`'daki tanımdadır: hattaki baytları HttpCom isteğine çevirir, HttpCom'dan geleni geri baytlara çevirir.
Test kodu bunu görmez; `comm.send` / `comm.start` / `wait_for` her protokolde aynıdır.

| Kanal | Protokol tanımı (`HttpComAdapter`) | HttpCom yolu | HttpCom'a giden / HttpCom'dan gelen |
|---|---|---|---|
| `EthernetChannel` | `EthernetProtocol` | `/ethernet` | `{"message": [b0, b1, ...]}` |
| `Rs422Channel` | `Rs422Protocol` | `/serials` | `{"message": [b0, b1, ...]}` |
| `Mil1553Channel` | `Mil1553Protocol` | `/mil1553` | `{"message": [rt, subnet, word_count, word, ...]}` |

HttpCom'un cevapları (seri port için belgelenmiş; diğerlerinde aynı biçim varsayılıyor):

```
POST 200: {"statusInfo": {"status": "OK", "code": 200, "message": "..."}, "timestamp": t}
GET  200: {"statusInfo": {...}, "messages": [{"message": [...], "timestamp": t}, ...], "isBufferOverflow": false}
Hata    : aynı statusInfo; ör. 400 (boş mesaj / port kapalı), 404 (geçersiz interface), 500 (HAL timeout), 503 (init mode)
```

- `t` mikrosaniyedir; adaptör saniyeye çevirir (`time_unit=1e-6`, varsayılan).
- POST cevabındaki zaman `MessageSent.timestamp` olur.
- GET tamponu boşaltır. Tampon taşarsa HttpCom en yeni paketleri tutar ve `isBufferOverflow` verir; RX thread'i bir uyarı
  loglar ve `RxOverflow` yayınlar, gelen paketler yine işlenir.
- 200 olmayan cevap `AdapterError` olur (`status`, `code`, mesaj); gönderim başarısız sayılır, `LinkError` yayınlanır.

Ayarın yeri, neye bağlı olduğuna göre:

- 1553 kelime sırası projenin mesaj yapısına bağlıdır, kanalda verilir.
- HttpCom zaman birimi HttpCom'a bağlıdır, adaptörde verilir (varsayılan mikrosaniye).

```python
class MyChannels(ChannelSet):
    BUS_A = Mil1553Channel(1, byte_order="big")    # proje endian="big"

adapter = FakeHttpComAdapter(time_unit=1e-3)            # HttpCom zamanı milisaniye olsaydı (varsayılan 1e-6)
```

Gönderim, alım ve sahte HttpCom (`adapter.inject(kanal, ...)`) aynı tanımı adaptörden, kelime sırasını kanaldan alır.

### Bayt sırası (endian)

Projenin bayt sırası tek yerde, projenin `settings.py` dosyasında tutulur; proje sınıfı ve projenin bütün özel alan
tipleri onu `endian=ENDIAN` ile alır. Verilmezse little-endian'dır.

```python
# projects/<proje>/settings.py
ENDIAN = "big"

# types.py
class Counter8(CounterType, endian=ENDIAN):
    _fields_ = [("value", c_uint16)]

# header.py
class ProjectBase(BaseMessageStructure, endian=ENDIAN):
    ...

class motor_cmd(Family1):                           # alt sınıflar endian'ı miras alır, yazılmaz
    ...
```

- Big-endian mesaja little-endian bir özel tip konursa (ya da tersi) sınıf tanımlanırken `TypeError` verir. Bir tipte
  `endian=ENDIAN` unutulursa hata bu şekilde hemen görünür.
- Big-endian'da bit alanları baytın en yüksek bitinden başlar: `CmdByte.startReq = 1` big'de `0x80`, little'da `0x01`.
- Eski yazım `class X(BaseMessageStructure, BigEndianStructure)` artık hata verir (`metaclass conflict`);
  `endian="big"` yazılır.
- Bir bit grubu tek tiple yazılır (ör. hepsi `c_uint8`). `c_uint8` bitlerinin hemen arkasından `c_uint16` bitleri
  gelirse yerleşim Python sürümüne göre değişir: Linux'ta 3.13 ikisini aynı bayta sıkıştırır, 3.14 `c_uint16`'yı
  kendi kelimesinde başlatır. Kütüphane `_layout_ = "ms"` (MSVC kuralları) kullanır, Windows ve Linux'ta aynıdır.

### 1553 mesajı tanımlamak

`rt`, `subnet` ve `word_count` mesajın ilk üç alanıdır ve `c_uint16` tanımlanır. Liste bu alanların değerleriyle başlar:

```python
class Bus1553(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [("rt", c_uint16), ("subnet", c_uint16), ("wordCount", c_uint16)]
    _signature = Signature("rt", "subnet")          # gelen paket rt + subnet ile tanınır
    _channel = MyChannels.BUS_A

class rt30_status(Bus1553):
    _fields_ = [("mode", c_uint16), ("speed", c_uint32)]
    _defaults = {"rt": 30, "subnet": 1, "wordCount": 3}

# mode=1, speed=0x11223344 -> {"message": [30, 1, 3, 0x0001, 0x3344, 0x1122]}
```

- Değerleri protokol tanımı kontrol etmez; `rt`, `subnet` ve `wordCount` mesaj tanımından ve testten gelir.
- Her alan 16 bitlik sınırda başlamalı ve boyu çift bayt olmalı (`c_uint16`, `c_uint32`, `c_uint16` bit alanı).
  Aksi halde bir kelime iki alanın parçalarını taşır ve liste yanlış olur; kod bunu kontrol etmez.
- `Mil1553Channel(..., byte_order=...)` projenin `ENDIAN` değeriyle aynı olmalı: `"little"` (32 bitlik alanda düşük kelime önce),
  `"big"` (yüksek kelime önce). Uyuşmazsa her değerin baytları ters gider: `30` → `7680`.

### Başlık ve akış (framing)

- `Envelope.on_send` gönderimde başlık ekler, `Envelope.on_receive` alımda başlığı kontrol edip çıkarır. Paket bu kanala ait değilse `None` döner.
- `Splitter` HttpCom'dan gelen akışı paketlere böler (ör. RS422'de bir GET öğesinde birden fazla paket). Protokol çözdükten sonra çalışır.
- Envelope'u kabul etmeyen paket, geldiği kanalda bilinmeyen paket olur (`UnknownReceived`, `comm.unknown`).
- RX mesajı olmayan bir kanalın paketleri de görünür: adaptör `channels=` listesindeki her kanalı okur (eşleşmeyen paket `UnknownReceived`).

---

## 9. Sık yapılan işler

**Periyodik cihaz, komut tepkisi:**
```python
comm.start(motor)
status.has_new()
assert comm.wait_new(status, timeout=0.3) > 0
assert status.comut[0] > 0
comm.stop(motor)
```

**Cevap gelmeyince hata:**
```python
status.has_new()
comm.send(req)
assert comm.wait_new(status, timeout=0.5), "cevap yok"
```

**Bir değerin kısa süreliğine oluştuğunu yakalamak:**
```python
mark = status.rx_history.mark()
comm.send(req)
assert comm.wait_for(status, lambda s: s.errorBit == 1, timeout=0.5, after=mark), "hata biti hiç 1 olmadı"
```

**Bozuk cevabı görmek:**
```python
invalid = []
comm.subscribe(InvalidReceived, lambda ev: invalid.append(ev))
...
assert len(invalid) == 1
```

**Bilinmeyen paketleri saymak:**
```python
assert len(comm.unknown) == 0
```

---

## Fazla baytlı paket

İmzası uyan ama mesajdan uzun gelen paket kabul edilir ve takip edilir: `MessageReceived.extra` fazla bayt sayısıdır,
traffic.csv'nin `note` sütununda `extra: N bytes` yazar, varsayılan `ExtraBytes()` kuralı raporda WARN verir.
Testi düşürmek için bench'te `ExtraBytes(severity="fail")` (ya da `channel=` ile yalnızca bir kanal).

## Hata enjeksiyonu

Mesajın sonraki gönderimi bilerek bozuk gider (sağlamlık testleri). Bozma `pack()`'ten sonra (uzunluk, sayaç, CRC
hesaplandıktan sonra), envelope'tan önce yapılır: başlık doğru kalır, yalnızca mesaj bozuktur. Nesnedeki değerler
değişmez. `comm.send` ve periyodik gönderimde çalışır.

```python
from asl_testing import Fault

cmd.inject(Fault.bad_checksum())                  # sonraki gönderim: CRC baytları ters
cmd.inject(Fault.bad_length(+2))                  # uzunluk alanı 2 fazla (value=3: doğrudan 3)
cmd.inject(Fault.resize(10))                      # ilk 10 bayt gider (uzunsa sıfırla doldurulur)
cmd.inject(Fault.flip(13))                        # 13. bit ters (bit 0: 0. baytın en düşük biti)
cmd.inject(Fault.corrupt(4, 0xFF))                # 4. bayt 0xFF (eksi: sondan)
cmd.inject(Fault.extra(b"\x00\x00"))              # paketin arkasına bayt
cmd.inject(Fault.raw(b"\x01\x02"))                # paket yerine bu baytlar
cmd.inject(Fault.bad_checksum(times=3))           # sonraki 3 gönderim; times=None: kaldırılana kadar
cmd.inject(Fault.flip(0) + Fault.bad_length(-1))  # birlikte (times: büyüğü; biri None ise None)
cmd.inject(None)                                  # kaldır
```

Metot (`inject`), çünkü mesajda `fault` adlı bir alan olabilir. CRC / uzunluk alanı olmayan mesajda
`bad_checksum` / `bad_length` `inject` anında ValueError verir. `MessageSent.fault` bozmanın adını taşır;
traffic.csv'de yön `TX-FAULT`, `note` sütununda adı görünür. Kullanılan sayısı: `fault.applied`.

## Henüz olmayanlar

- ~~Hata enjeksiyonu~~: eklendi, `msg.inject(Fault...)` (bkz. "Hata enjeksiyonu").
- **1553 RX etkinleştirme**: periyodik olmayan 1553 RX mesajı için HttpCom'a önce bir kez `[rt, subnet, wordCount]` gönderilmesi. Tasarlandı (DESIGN.md, Tasarım 4), henüz eklenmedi.
- ~~`comm.unsubscribe` kısayolu~~: eklendi, `comm.unsubscribe(sub)`.
- **Gerçek HttpCom adaptörü:** yazıldı (`RealHttpComAdapter`, `HttpClient` constructor'da verilir), gerçek HttpCom'da
  denenmedi.
- **CAN:** kanal sınıfı ve protokol tanımı yok.
