# Kullanım kılavuzu

Sekmeli, aranabilir kılavuzlar: `docs/kilavuz/kod_kilavuzu.html` (kod) ve `docs/kilavuz/arayuz_kilavuzu.html` (asl-ui).
Kaynakları `tools/manual`; değişince `python tools/manual/build.py`.

Yazar: İsmail Baysal

Bu belge nasıl yazılacağını gösterir. Her arayüzün ayrıntılı listesi, test için anlamlı olup olmadığı ve açık tasarım soruları için `docs/TEST_API.md`'ye bak.

Test yazarken bütün isimler tek bir yerden gelir:

```python
from asl_testing import Comm, FakeUtsAdapter, Timing, Direction, MessageReceived
```

Kütüphanenin iç modüllerine (`asl_testing.runtime`, `asl_testing.message.state` ...) test kodunda gerek yoktur. Mesaj tanımları (`comut`, `request` gibi) ve kanallar proje tarafında tanımlanır ve proje modülünden import edilir. Örnek proje `projects/example_project/` altındadır.

Bu belge, sık yapılan işler için ne yazacağını gösterir. Tam isim listesi için `asl_testing/__init__.py` içindeki `__all__` listesine bak. Konu konu kısa başvuru: `docs/local-ai/README.md`.
Yeni bir test projesini `asl-ui new <klasör>` kurar (klasör yapısı, fixture'lar, örnek test).

---

## 1. Kurulum

```python
from asl_testing import Comm, FakeUtsAdapter
from projects.example_project.header import ProjectBase
from projects.example_project.lines import UTS_LINES      # kanal -> UTS satırı (bkz. bölüm 8)

adapter = FakeUtsAdapter(UTS_LINES)    # gerçek cihazda kendi UtsAdapter alt sınıfınız (bkz. bölüm 6)
comm = Comm(adapter, [ProjectBase])
comm.open()                            # RX ve TX thread'leri başlar (kanal başına)
...
comm.close()
```

İstasyon dosyasıyla (masanın tarifi; bkz. bölüm 8, "İstasyon dosyası ve Bench"):

```python
from asl_testing import Bench
with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
    bench.comm.send(cmd)
```

`with` ile de kullanılabilir:

```python
with Comm(adapter, [ProjectBase]) as comm:
    ...
```

`Comm`, test kodunun konuştuğu tek nesnedir. Gönderim, alım, olay aboneliği, UTS yönetimi ve izleme servisleri bu nesneden bağlanır.

---

## 2. Mesajı göndermek

Mesajlar proje tanımından oluşturulur. Gönderim yönü ve periyot tanımda ya da oluşturma sırasında verilir.

```python
req = request(SRC, DEST, 0x10, direction=Direction.TX)
comm.send(req)                  # bir kez; başarılıysa True
```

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
- Yüksek hızlı RX'te (ör. 200 Hz) UTS alım tamponu iki GET arasında taşabilir: logda
  `receive buffer of ... overflowed`. Çözüm: adaptörün okuma aralığını küçült (`MyUts(..., poll_interval=0.001)`)
  ya da UTS tampon boyutunu büyüt. `Comm(..., poll_interval=...)` artık sadece zaman aşımı denetiminin aralığıdır.

UTS adaptörünün okuması: kanallar adaptöre verilir; `comm.open()` adaptörü de açar (eski paketler atılır, okuma
başlar), `comm.close()` kapatır. Her kanalı adaptörün kendi thread'i (`Read-<kanal>`) `poll_interval`'de okur ve
gelen paketi aynı thread'de mesaja işler; GET, frame'i beklemez.

```python
uts  = MyUts(UTS_LINES)                      # manual=False (varsayılan), poll_interval=0.005
comm = Comm(uts, [ProjectBase])
comm.open()
```

- `manual=True`: adaptör kendiliğinden okumaz; test `comm.receive(ch)` ile okur (tek GET, gelen paketler işlenir,
  frame'ler döner). `wait_*` sadece bekler, okumaz. Bu adaptörün mesajları zaman aşımı denetimine girmez.
  Periyodik okunan kanalda `comm.receive` `AdapterError` verir.
- Frame kendisi okuma yapmaz; adaptör yalnızca satırlarındaki (`lines`) kanalları okur.
- Satırlarda olmayan kanal okunmaz; o kanalda RX mesajı varsa bir kez hata loglanır.
- Testlerde adaptör `tests/settings.make_adapter()`'dan gelir: `FakeUtsAdapter(UTS_LINES)`
  (`projects/example_project/lines.py`).
- `comm.adapter.flush()`: UTS tamponunu boşaltır.

Birden fazla adaptör aynı anda: `AdapterSet`. Her kanal, satırının bulunduğu adaptöre gider; Comm değişmez.

```python
uts    = MyUts({MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
                MyChannels.DIAG:    {"protocol": "ethernet", "interface": 1}})
serial = SerialAdapter({MyChannels.SER2: {"port": "COM5", "baudrate": 115200}})
comm = Comm(AdapterSet([uts, serial]), [ProjectBase])
comm.adapter.adapter_of(MyChannels.SER2)     # -> serial
```

- Bir kanal iki adaptörde varsa `AdapterSet` kurulurken `ValueError`; hiçbirinde olmayan kanala gönderim `AdapterError`.
- `open` adaptörleri sırayla açar; biri açılamazsa açılanları kapatıp hatayı yükseltir.
- `manual` adaptör başınadır: `comm.receive(ch)` yalnızca manual adaptörün kanalında çalışır.
- Zamanlar tek çizgide: kendi saati olan adaptörün (UTS) zamanları host zamanına çevrilir.

UTS'siz doğrudan hat adaptörleri (`asl_testing/adapter/link/`): her kanal kendi portunu kullanır, zamanlar host zamanıdır,
config ve filtre yoktur.

```python
SerialAdapter({MyChannels.SER2: {"port": "COM5", "baudrate": 115200}})          # pip install pyserial
UdpAdapter({MyChannels.DIAG: {"ip": "192.168.1.50", "port": 5000, "local_port": 5001}})
```

- Seri satır: `port` (zorunlu; "COM5", "/dev/ttyUSB0" ya da pyserial URL'si "loop://"), `baudrate` (9600),
  `bytesize` (8), `parity` ("N"), `stopbits` (1).
- UDP satırı: `ip`, `port` (cihaz, zorunlu), `local_port` (zorunlu), `local_ip` ("0.0.0.0"). Bir datagram bir pakettir.
- Bir port tek kanala verilir. Port açılamazsa `comm.open()` `AdapterError` verir.
- Seri hatta paket sınırı yoktur: mesaj iki okumaya bölünebilir ya da iki mesaj tek okumada gelebilir. Kanala
  `LengthSplitter` ver (bkz. Başlık ve akış); vermezsen her okuma tek paket sayılır.
- Yeni bir adaptör: `Adapter`'dan türet, `send` ve `receive` yaz (gerekirse `connect` / `disconnect`); okuma thread'i,
  `manual`, `flush` tabandadır. Doğrudan port açan bir adaptör için `LinkAdapter` (`open_port`, `read_port`,
  `write_port`).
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

### Bilerek bozuk paket göndermek (`msg.inject`)

```python
from asl_testing import Fault

cmd.inject(Fault.bad_checksum())                             # sonraki gönderim bozuk, ondan sonraki doğru
cmd.inject(Fault.bad_checksum(), times=3)                    # sonraki üç; times=None: cmd.inject(None)'a kadar
cmd.inject(Fault.bad_length(+2) + Fault.good_checksum())     # yalnızca uzunluk yanlış, checksum doğru
comm.send(cmd)
```

| Fault | Ne bozulur |
|---|---|
| `Fault.bad_checksum()` | Checksum baytları ters |
| `Fault.bad_length(+2)`, `bad_length(value=3)` | Uzunluk alanı gerçeğinden 2 fazla / 3; paket boyu aynı |
| `Fault.resize(10)` | Yalnızca ilk 10 bayt (uzun verilirse sıfırla doldurulur) |
| `Fault.extra(b"\x00\x00")` | Paketin arkasına bayt |
| `Fault.flip(13)` | Tek bit ters (bit 0: 0. baytın en düşük biti) |
| `Fault.corrupt(4, 0xFF)` | 4. bayt 0xFF (eksi: sondan) |
| `Fault.raw(b"\x01\x02")` | Paketin yerine bu baytlar |
| `Fault.good_checksum()` | Değişmiş baytların doğru checksum'ı, son baytlara |

- Sıra: `pack()` → hata → envelope → adaptör. Mesajın değerleri değişmez, sayaç ilerler.
- Bench testin sonunda hatayı kaldırır. traffic.csv'de yön `TX-FAULT`, `note` sütununda hatanın adı.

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

`wait_sent` yalnızca başarılı UTS gönderimlerini sayar. Hedefin paketi aldığını doğrulamaz; bunun için cevabı `wait_new` ile beklemek gerekir.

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

Özel alan tipleri (`CounterType`, `LengthType`, …) `.val` olmadan sayı gibi kullanılır: `s.messageCounter == 4`,
`< > <= >=`, `s.messageCounter + 1`, `int(...)`, atama `msg.messageCounter = 7`; log ve `verify_*` değeri yazar
(`actual 4`). `.val` de aynen çalışır. Tek değeri olmayan tipler (yalnız bit alanları, ör. `CmdByte`) sayıyla eşit sayılmaz;
bit alanına adıyla bakılır: `s.cmd.mode == 2`.

### Bütün paketleri görmek: mesaj geçmişi

UTS her yoklamada o ana kadar biriken paketlerin hepsini verir. Aynı mesajdan birkaç paket gelirse hepsi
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
- Her kayıt (`Record`): `seq` (geliş sırası, bütün mesajlar arasında), `timestamp` (UTS zamanı), `host_time`,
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
status.rx_timestamp    # UTS'in verdiği zaman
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
| `MessageSent` | Mesaj gönderildi (`ev.timestamp`: UTS'in POST cevabındaki gönderim zamanı) |
| `InvalidReceived` | Paket geldi ama doğrulanamadı (bozuk CRC, yanlış boy ...) |
| `UnknownReceived` | Hiçbir mesajla eşleşmeyen paket (`ev.channel` ile kanalı belli) |
| `WireReceived` / `WireSent` | Tel üzerindeki ham bayt |
| `RxTimeout` / `RxRestored` | Periyodik RX kesildi / geri geldi |
| `RxOverflow` | UTS'in alım tamponu taştı, önceki paketler kayboldu (o GET'in paketleri yine işlenir) |
| `LinkError` | UTS hatası (gönderim veya alım; hata cevabında `ev.error.status`, `ev.error.code`) |

Olayın içinde `ev.message`, `ev.raw` (envelope'suz mesaj baytları; tel üzerindeki hali için `WireReceived` / `WireSent`), `ev.host_time`, `ev.image` ve `ev.snapshot()` bulunur. `snapshot()` olayın anındaki değerleri ayrı bir nesne olarak verir; sonraki paketlerden etkilenmez.

---

## 5. Hedefi taklit etmek (simülasyon)

`FakeUtsAdapter` gerçek cihazın yerine geçer. Cihazın ürettiği paketi `inject` ile verirsin:

Cihazın gönderdiği paket, kanalın başlığıyla birlikte enjekte edilir:

```python
ch = status.channel
wire = ch.framing.envelope.on_send(status.pack())      # başlık varsa eklenir, yoksa değişmez
adapter.inject(ch, wire)
```

`inject` paketi kanalın protokol tanımına (`UtsAdapter`'daki) göre UTS'in döndüreceği biçime çevirir (Ethernet / RS422: bayt listesi,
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
- Gerçek düzenekte örnekteki "fake DUT" kısmı çıkarılır, adaptör olarak `UtsAdapter` alt sınıfı kullanılır.

---

## 6. UTS yapılandırması ve filtreler

`comm.adapter` UTS'in ayarlarına ve filtrelerine doğrudan erişir:

```python
comm.adapter.set_config(channel, ...)        # hedefin yapılandırması (alan adları örnekte)
comm.adapter.get_config(channel)
comm.adapter.add_filter(status)              # mesajın imzası UTS filtresine eklenir
comm.adapter.remove_filter(status)
comm.adapter.get_filter(channel)
comm.adapter.clear_filter(channel)
```

Hedef olarak kanal ya da mesaj verilebilir.

**İstek timeout'u.** Her UTS isteği cevabı sınırlı süre bekler: Ethernet ve 1553'te 2 sn, RS422'de 3 sn (GET için
de aynı). Süre dolarsa istek başarısız sayılır (`AdapterError`); tekrar denenmez. Gönderimde `comm.send` `False` döner ve
`LinkError` yayınlanır. Hepsi için tek değer vermek istersen:

```python
adapter = FakeUtsAdapter(timeout=5.0)   # gerçek adaptör için de aynı parametre
```

Gerçek `UtsAdapter`'ı yazarken `post` ve `get` bu süreyi `timeout` parametresi olarak alır; süre içinde cevap gelmezse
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

Kanal projenin mantıksal bir arayüzüdür: yalnızca bir ad ve çerçevesi. Neyin taşıdığını bilmez.

```python
from asl_testing import Channel, ChannelSet, Framing

class MyChannels(ChannelSet):
    CONTROL = Channel("rs422.p0")
    DIAG    = Channel("ethernet.p1", Framing(envelope=EthHeader()))  # 8 baytlık başlıkla
    BUS_A   = Channel("mil1553.p1", byte_order="big")
```

- Ad serbesttir; altyapı adı yorumlamaz ("rs422.p0" yalnızca bir alışkanlık). Aynı ad iki kez kullanılırsa
  `ChannelSet` tanımlanırken hata verir.
- Mesaj kanalını sınıf varsayılanından (`_channel = MyChannels.CONTROL`) ya da nesne oluştururken (`channel=`) alır.

### Satırlar: kanalı hangi adaptör, hangi ayarla taşır

Adaptör kanal başına bir satırla kurulur (`lines`). İstasyon dosyası aynı tabloyu verir (aşağıda).

```python
UTS_LINES = {
    MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
    MyChannels.DIAG:    {"protocol": "ethernet", "interface": 1, "config": {"bufferSize": 2000}},
    MyChannels.BUS_A:   {"protocol": "mil1553", "interface": 1},
}
uts = MyUts(UTS_LINES)
```

- UTS satırı: `protocol` (`"rs422"`, `"ethernet"`, `"mil1553"`), `interface` (UTS interface numarası), isteğe bağlı
  `config` (adaptör açılırken `set_config` ile UTS'e yazılır). Başka bir anahtar, bilinmeyen protokol ya da aynı
  interface'e iki kanal: adaptör kurulurken `ValueError`.
- Satırlarda olmayan bir kanala gönderim `AdapterError` verir.

### İstasyon dosyası ve Bench

İstasyon dosyası (`stations/<ad>.toml`) hangi kanalın hangi adaptörle, hangi ayarla taşındığını tutar. Yalnızca
adaptörleri kurar. Gerçek UTS adaptörü (`httpcom`) açılırken UTS'yi başlatma, INI ve config işlerini kendisi yapar.

```toml
[interfaces]                                   # kanal adı = { via, satır ayarları }
"rs422.p0"    = { via = "httpcom", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }

[httpcom]                                      # via başına isteğe bağlı bölüm: adaptörün ayarları
poll_interval = 0.005
# exe / ini = "..."                            # yalnızca paketteki UTS dosyalarını ezmek için
```

```python
adapters = Station.load("stations/lab1.toml").adapters(MyChannels)      # AdapterSet
comm = Comm(adapters, [ProjectBase])
bench = Bench("stations/lab1.toml", MyChannels, [ProjectBase])          # aynısı + open / close
```

- Hazır via'lar: `sim` (FakeUtsAdapter), `udp`, `serial`, `replay` (kayıt), `httpcom` (RealUtsAdapter). Yeni bir adaptör türü: kendi
  via adı + bölümünde `class = "modül:Sınıf"`.
- `httpcom` açılırken: wrapper'ı kurar, UTS cevap vermiyorsa `asl_testing/adapter/uts/service/` içindeki exe'yi
  başlatır, INI satırlardan farklıysa yazıp yeniden başlatır, config'te yalnızca farklı anahtarları yazar. Masa
  zaten doğruysa hiçbir şeye dokunmaz. Ayarlar: `exe`, `ini` (göreli yol istasyon klasörüne göre), `start`,
  `start_timeout`, `stop_at_close`, `[httpcom.client]`.
- `[interfaces]` içindeki ad `ChannelSet`'te yoksa, via bilinmiyorsa ya da ayar yanlışsa `ValueError`
  (Bench kurulurken, hiçbir şey açılmadan).
- Örnekler: `stations/sim.toml` (cihazsız), `stations/lab1.toml`, `python -m examples.bench_example`.
- Kurulum: `pip install -e .` (pyproject.toml; Python 3.10'da tomli kendiliğinden gelir).

### Güç kaynağı (`[power]`, `bench.power`)

```toml
[power]
type = "cpx400dp"            # genesys (model = "GEN60-40"), n5700 (model = "N5765A"), scpi, sim
host = "192.168.1.60"        # LAN; USB / RS-232: transport = "serial", com = "COM7"
switch = [1]                 # on / off'un anahtarladığı çıkışlar (varsayılan: hepsi)
[power.output.1]
voltage = 28.0
current = 3.0                # ovp = 30.0 da verilebilir
```

```python
bench.power.on(); bench.power.off(); bench.power.cycle(off_time=1.0)
bench.power.set(voltage=24.0)                  # anahtarlanan çıkışlar (ya da output=2)
bench.power.measure()                          # {1: Reading(voltage, current)}
bench.power.psu                                # cihazın kendisi (her çıkış, ovp ...)
```

- `bench.open()` `[power.output.N]` değerlerini yazar, çıkışı açmaz; `close()` çıkışlara dokunmaz.
- `[power]` yoksa `bench.power` elle adım sorar (`ManualPower`; `set` / `measure` yok). Yanlış bölüm Bench kurulurken `ValueError` verir.
- Testte `set()` ile değişen değerler `bench.test()` sonunda geri yazılır; aç / kapa durumu geri alınmaz.
- Sürücüler emülatörle test edildi, gerçek cihazda henüz denenmedi.

### Test başı ve sonu (`bench.test()`)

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

- `begin_test()`: o an çalışan periyodikleri ve aboneleri not eder, test işaretini koyar (`bench.test_mark`).
  History **silinmez** (Faz 6): `wait_new`/`has_new` zaten yalnızca yeni paketlere bakar; geçmişe
  `msg.rx_history.since(bench.test_mark)` ile test başından, `all()` ile koşu başından bakılır.
- `end_test()`: testte başlatılan periyodikleri durdurur, testte eklenen aboneleri kaldırır, testte filtresi değişen
  kanalları eski filtreye, testte `bench.power.set` ile değişen çıkışları eski gerilim / akıma (ve bilinen ovp'ye)
  döndürür. Her adım çalışır, ilk hata sonda verilir.
- Yalnızca test kapsamı: test başlamadan önce başlatılan (setUpClass, fixture) her şey kalır.
- Geri alınmayanlar: adaptör tamponları, güç aç / kapa durumu, DUT. Node'ların `on_reset()` kancası her test ve
  suite sonunda çağrılır.

### Doğrulama (`asl_testing.testing.verify`) ve log (`asl_testing.testing.log`)

```python
from asl_testing import log
from asl_testing import verify_equal, verify_in, soft_verify_equal     # ya da: from asl_testing.testing.verify import ...

verify_equal(ret, WriteSuccess, "Status")            # tutmazsa test durur (AssertionError)
verify_in(vals[1], ("KKK", "ADOP"), "CAMNAME")
soft_verify_equal(vals[3], "100", "Serial Number")   # tutmazsa kaydedilir, test devam eder, sonunda FAILED
log.info("RET CAMINFO:DAY", vals)
```

- Fonksiyonlar: `verify_equal`, `verify_not_equal`, `verify_in`, `verify_approx(a, e, tol, name)`,
  `verify_between(a, low, high, name)`, `verify_less`, `verify_greater`, `verify_true`, `verify_false`,
  `verify_wait(status, mode=4, timeout=1.0, after=mark)` (süresinde gelmezse kalır); her birinin
  `soft_verify_*` eşi var.
- Her çağrı, geçse de kalsa da `asl_testing.testing.log` ile yazılır (varsayılan: `asl.verify` logger'ında
  `CHECK ad: expected == 'x', actual 'y' -> PASSED`). Standart logging olduğu için log_cli ve pytest-reporter-html
  satırları o an açık adımın altına alır.
- Biçim değiştirme: `log.use(ExpansionSink(logger))` (EXPECTED / ACTUAL / RESULT), birden fazla sink:
  `log.use(DefaultSink(), ExpansionSink(logger))`. Kendi biçimi: `Sink` alt sınıfı, `write_check` + `write_note`.
- Soft hata testi FAILED yapar: pytest'te `-p asl_testing.testing.pytest_plugin` (pytest.ini `addopts`), test gövdesi
  bitince; unittest'te `bench.end_test()` (tearDown) `AssertionError` verir.
- Bench, test sırasında kontrolü tutmayan paketi (checksum, uzunluk, boyut) `Crc` kuralıyla soft hata olarak yazar
  (`RULE integrity/crc: ...`); test durmaz, sonunda FAILED olur. RX zaman aşımı yalnızca uyarı satırıdır.
- `step` / `soft_step` altyapıda yok: projenin conftest'indeki tanımlar kullanılır.

### Kurallar (`asl_testing.testing.rules`) ve kapsamlar (`bench.suite()`)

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
def setUpClass(cls):    cls.bench.begin_suite(cls)
def setUp(self):        self.bench.begin_test(self)
def tearDown(self):     self.bench.end_test()
@classmethod
def tearDownClass(cls): cls.bench.end_suite()
```


### Node ve DUT (`[nodes]`, `[dut]`)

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

- Durum adları projenin. Altyapı yalnızca `OFF` (açılıştan beri heartbeat yok ya da `power_off`), `NO_RESPONSE`
  (güç açık, `boot_timeout` içinde heartbeat yok) ve `LOST` (heartbeat kesildi) koyar. DUT durumu test sonunda geri alınmaz.
- Durum yöneticisi yalnızca cihazın yaptığını denetler (`request` her zaman gönderilir): tabloda olmayan geçiş
  `RULE dut/transition: A -> B`, `max_time` aşımı `RULE dut/time` (seviye fail). Denetlenmez: ilk görülen durum,
  `OFF`'a geçiş, tabloda anahtarı olmayan durumdan çıkış. `allow("dut")`, `expect_violation("dut/transition",
  count=1)`, `suspended("dut/time")` diğer kurallar gibi.
- Her durum değişimi log satırıdır (`DUT A -> B`), raporda açık adımın altında görünür.

### Ön koşul ve olay (`@precondition`, `@after_event`) — Faz 6

Cihazı bir duruma getirmenin iki yolu var. Tanımlar projede tek dosyada durur (örnek
`projects/example_project/conditions.py`), testler yalnızca adı söyler.

```python
from asl_testing import precondition_def, event_def, precondition, after_event

@precondition_def("operational")                 # cihaz nasıl hazırlanır
def operational(bench):
    bench.dut.ensure("OPERATIONAL")

@event_def("powerup", requires="off",            # önce bu ön koşul
           until="OPERATIONAL", timeout=3.0,     # bitiş: DUT durumu ya da lambda bench: ...
           extra=0.1)                            # bitişten sonra biraz daha kaydet
def powerup(bench):                              # gövde yalnızca tetik
    bench.dut.power_on()

@precondition("operational")                     # her testten önce
class TestLive: ...

@after_event("powerup")                          # sınıfta bir kez, testler kayda bakar
class TestPowerUp:
    def test_boot(self, bench):
        rec = bench.event_record("powerup")
        verify_less(rec.duration, 2.0, "Açılış süresi")
        verify_equal([yeni for _, _, yeni in rec.states],      # states: (zaman, önceki, yeni)
                     ["BOOTING", "PBIT", "OPERATIONAL"], "Durumlar")
        first = rec.history(STATUS).first()      # MessageHistory ile aynı metotlar
        # variant'lı projede ortak adla: rec.history(signals.status).first(mode=1)
        cmd = rec.sent(CMD).last()               # gönderilenler de var; seq ile sıra
```

| | `@precondition` | `@after_event` |
|---|---|---|
| Ne zaman | Her testten önce | Sınıf başında bir kez |
| Test | Cihazla canlı konuşur | Donmuş kayda bakar (`bench.event_record`) |
| Sağlanamazsa | O sınıfın kalan testleri tek tek denenmez, hepsi ERROR | Sınıfın bütün testleri ERROR |

- Kayıt (`EventRecord`): `start`/`end` (seq), `duration`, `states`, `history(msg)` (RX), `sent(msg)` (TX).
  Pencere bitişte kopyalanır; halka tampon dolsa da etkilenmez. Pencerenin başı tampondan düşmüşse olay ERROR.
- `messages=[...]` verilmezse bütün kayıtlı RX mesajları kopyalanır.
- pytest aynı ön koşulu / olayı isteyen sınıfları art arda koşturur. unittest için `BenchTestCase`:

```python
from asl_testing import BenchTestCase, close_benches

class ProjectTestCase(BenchTestCase):
    station = STATION; channels = MyChannels; projects = [ProjectBase]

@after_event("powerup")
class PowerUpTests(ProjectTestCase):
    def test_boot(self):
        rec = self.bench.event_record("powerup")

def tearDownModule(): close_benches()
```

### Elle güç, açılış kaydı (Faz 6)

- İstasyonda `[power]` yoksa `bench.power` bir `ManualPower` olur: `on()`/`off()`/`cycle()` operatöre Evet/Hayır
  penceresi açar (tkinter), Hayır → test FAILED. Kendi pencereniz: `from asl_testing.bench import manual;
  manual.use(lambda soru: ...)` (True/False döner). `set`/`measure` hata verir.
- DUT: güç açılıp `boot_timeout` içinde heartbeat gelmezse durum `NO_RESPONSE`. Her açılış `bench.dut.boots`
  listesine yazılır, `bench.dut.last_boot.to_first_beat` / `to_ready` (saniye); raporda `DUT boot: ...` satırı.
- Node: `def on_reset(self):` her test ve suite sonunda çağrılır (özellik olmayan iç durumlar için).

### Koşu dosyaları (`log_dir`): trafik ve hata kaydı

```python
with Bench(STATION, MyChannels, PROJECTS, log_dir="logs/runs") as bench: ...   # pytest conftest
class ProjectTestCase(BenchTestCase): log_dir = "logs/runs"                     # unittest
```

- Her koşu kendi klasörüne yazar: `logs/runs/<YYYY-MM-DD_HH-MM-SS>_<istasyon>/`. Aynı saniyede ikinci koşu `_2`
  ekiyle açılır; dosyalar karışmaz. Klasör `bench.run_dir`.
- `traffic.csv`: bütün RX/TX paketleri (CommLogger; enjekte edilen hata `TX-FAULT`, adı `note`'ta) ve sınır satırları `RUN_BEGIN`, `SUITE_BEGIN/END`,
  `TEST_BEGIN/END`, `EVENT_BEGIN/END`, `RUN_END` (`message` sütununda test / sınıf / olay adı; `TEST_END`
  satırında adın arkasında sonuç: `PASSED`, `FAILED`, `ERROR`, `SKIPPED`). Paketlerle aynı
  sırada yazılır; bir testin paketleri onun `TEST_BEGIN` ile `TEST_END` satırları arasındadır.
- `errors.log`: hat hataları, tampon taşması, RX zaman aşımı (ErrorLog) ve kural ihlalleri (`RULE ...`).
- `results.jsonl`: test başına bir satır; adımlar, doğrulamalar, kural ihlalleri, log satırları. Rapor ve arayüz bunu okur.
- `log_dir` verilmezse dosya yazılmaz. Sonuç pytest'te eklentiden, unittest'te tearDown anındaki sonuçtan gelir;
  soft hata ya da kural ihlali sonucu `FAILED` / `ERROR` yapar.

### Test kimliği (`@spec`)

```python
from asl_testing import spec

@spec(id="TC-012", requirements=["SRS-101", "SRS-102"], description="IBIT komutu",
      type="normal", priority="high")
def test_ibit(bench): ...

@spec(type="normal", priority="high")       # sınıfa: bütün testlerine; testteki alanlar sınıftakini ezer
class DeviceTests(ProjectTestCase): ...
```

- Test başında (`bench.begin_test`) her alan bir log satırıdır (`SPEC id: TC-012`, `SPEC requirements: ...`);
  raporda testin ilk adımının altında görünür. Rapor biçimi değişmez.
- Başka anahtarlar da verilebilir (`level="system"`), onlar da satır olur.
- Koşu klasöründe `spec.csv`: test, id, requirements, description, type, priority, result (her test bir satır).
- Satırların görünüşü tek yerde: `asl_testing/testing/spec.py` `format_lines()`. Değiştirmek için conftest'te
  `from asl_testing.testing import spec as spec_mod; spec_mod.use_format(lambda s: [...])`.

### Rapor ve DOORS aktarımı (`asl-report`)

```
asl-report                     # son koşu: report.html, test_report.docx, doors/*.csv
asl-report --procedure         # koşu gerekmez: test_procedure.docx, doors/test_cases.csv
```

- `report.html`: testler, neden kaldıkları, adımlar, paketlerle log analizi, gereksinimler, kurallar.
- DOORS dosyaları: adımlar ve beklenen sonuçlar test dosyasından, PASS / FAIL / NOT RUN koşudan. Anahtar `@spec` `id`'dir,
  sonradan değiştirme.
- Her pytest koşusunun sonunda kendiliğinden: `pyproject.toml`'da `[tool.asl] report = true`.
- Word için `pip install -e .[report]`. Ayrıntı: `docs/local-ai/kullanim/16_rapor_doors.md`.

### Variant'lar (`Variant`, `bench.signals`, `bench.values`)

Cihazın farklı sürümleri aynı testlerle koşar. İstasyon dosyası hangisinin takılı olduğunu söyler (`variant = "B"`, ilk
bölümden önce); farklar tek tabloda durur.

```python
VARIANTS = {
    "A": Variant(signals="lib.icd.variant_a:SignalsA", values={"boot_time": 3.0}),
    "B": Variant(signals="lib.icd.variant_b:SignalsB", values={"boot_time": 5.0}),
}
Bench(STATION, Channels, [ProjectBase], variants=VARIANTS)

def test_mode(bench):
    signals = bench.signals
    mark = bench.mark()
    signals.command.send(mode_req=4)                                    # ortak ad; mesajlar variant'a göre
    verify_wait(signals.status, mode=4, timeout=bench.values.boot_time, after=mark, name="Mode")

@variant(has="status.serial")                                           # yalnızca bu sinyali olan variant'larda
def test_serial(bench): ...
```

Çalışan örnek `projects/variant_example/`; ayrıntı `docs/local-ai/kullanim/15_variant.md`.

### Kayıttan oynatma (`via = "replay"`)

Bir koşunun `traffic.csv`'si (`Bench(log_dir=...)`) masada yeniden oynatılır; test hattan geliyormuş gibi okur.

```toml
# stations/replay_ariza.toml
[interfaces]
"rs422.p0"    = { via = "replay" }
"ethernet.p1" = { via = "replay", recorded = "ethernet.p9" }   # kayıtta kanalın adı farklıysa
[replay]
file  = "kayitlar/2026-12-18_08-00-18_lab1/traffic.csv"        # göreli: istasyon klasörüne göre
speed = 1.0                                                     # 2.0 iki kat hızlı, 0 beklemeden
```

- Her test başladığında kayıttaki **aynı testin** `TEST_BEGIN` ile `TEST_END` arasındaki RX paketleri, kayıttaki
  zaman aralıklarıyla (/ speed) oynatılır. Test sırası önemli değil, tek test de koşturulabilir.
- Test tam adıyla bulunur; bulunamazsa son parçasıyla (fonksiyon adı, kayıtta tekse). Kaydı olmayan test hiçbir şey
  almaz (log'da uyarı). Test bitince oynanmayan paketler atılır; testler arasında bir şey oynatılmaz.
- Testin gönderdikleri bir yere gitmez, yalnızca log satırı (`REPLAY TX ...`).
- Bazı kanallar replay, bazıları gerçek hat olabilir. Başka bir kayıt: `file` satırını değiştir ya da yeni istasyon.

### Protokol: UTS'e ne gider

Protokolün UTS'te nasıl yazıldığı `UtsAdapter`'daki tanımdadır: hattaki baytları UTS isteğine çevirir, UTS'ten geleni
geri baytlara çevirir. Test kodu bunu görmez; `comm.send` / `comm.start` / `wait_for` her protokolde aynıdır.

| Satırdaki `protocol` | Protokol tanımı (`UtsAdapter`) | UTS yolu | UTS'e giden / UTS'ten gelen |
|---|---|---|---|
| `"ethernet"` | `EthernetProtocol` | `/ethernet` | `{"message": [b0, b1, ...]}` |
| `"rs422"` | `Rs422Protocol` | `/serials` | `{"message": [b0, b1, ...]}` |
| `"mil1553"` | `Mil1553Protocol` | `/mil1553` | `{"message": [rt, subnet, word_count, word, ...]}` |

UTS'in cevapları (seri port için belgelenmiş; diğerlerinde aynı biçim varsayılıyor):

```
POST 200: {"statusInfo": {"status": "OK", "code": 200, "message": "..."}, "timestamp": t}
GET  200: {"statusInfo": {...}, "messages": [{"message": [...], "timestamp": t}, ...], "isBufferOverflow": false}
Hata    : aynı statusInfo; ör. 400 (boş mesaj / port kapalı), 404 (geçersiz interface), 500 (HAL timeout), 503 (eINIT)
```

- `t` mikrosaniyedir; adaptör saniyeye çevirir (`time_unit=1e-6`, varsayılan).
- POST cevabındaki zaman `MessageSent.timestamp` olur.
- GET tamponu boşaltır. Tampon taşarsa UTS en yeni paketleri tutar ve `isBufferOverflow` verir; RX thread'i bir uyarı
  loglar ve `RxOverflow` yayınlar, gelen paketler yine işlenir.
- 200 olmayan cevap `AdapterError` olur (`status`, `code`, mesaj); gönderim başarısız sayılır, `LinkError` yayınlanır.

Ayarın yeri, neye bağlı olduğuna göre:

- 1553 kelime sırası projenin mesaj yapısına bağlıdır, kanalda verilir.
- UTS zaman birimi UTS'e bağlıdır, adaptörde verilir (varsayılan mikrosaniye).

```python
class MyChannels(ChannelSet):
    BUS_A = Channel("mil1553.p1", byte_order="big")    # proje endian="big"

adapter = FakeUtsAdapter(UTS_LINES, time_unit=1e-3)     # UTS zamanı milisaniye olsaydı (varsayılan 1e-6)
```

Gönderim, alım ve sahte UTS (`adapter.inject(kanal, ...)`) aynı tanımı adaptörden, kelime sırasını kanaldan alır.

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
- `Channel(..., byte_order=...)` projenin `ENDIAN` değeriyle aynı olmalı: `"little"` (32 bitlik alanda düşük kelime önce),
  `"big"` (yüksek kelime önce). Uyuşmazsa her değerin baytları ters gider: `30` → `7680`.

### Başlık ve akış (framing)

- `Envelope.on_send` gönderimde başlık ekler, `Envelope.on_receive` alımda başlığı kontrol edip çıkarır. Paket bu kanala ait değilse `None` döner.
- `Splitter` okunan baytları paketlere böler. Varsayılan: her okuma bir paket (UTS ve UDP için yeterli).
- `LengthSplitter` seri hat içindir: eksik mesajın baytlarını saklar, uzunluk alanına göre tamamlanınca teslim eder,
  yapışık gelen mesajları ayırır.

```python
SER = Channel("rs422.p2", Framing(splitter=LengthSplitter(length_at=2, sync=b"\xA5\x5A", max_length=256)))
```

  `length_at` uzunluk alanının paketteki yeri, `length_size` boyu (2), `endian` bayt sırası ("little"), `length_adds`
  değere eklenen (0: alan tüm paketi sayar), `sync` paketin sabit ilk baytları (yoksa verme), `max_length` olabilecek
  en uzun paket (4096), `timeout` yarım paketten vazgeçme süresi (yeni bayt gelmeden 0,5 s).
- Atlanan ya da yarım kalan baytlar kaybolmaz: ayrı paket olarak bilinmeyen / bozuk görünür. `sync` varsa ayırıcı
  bozuk veriden sonra bir sonraki `sync`'ten devam eder; `max_length`'i en uzun mesaja yakın ver.
- Uzunluk alanı yoksa `StreamSplitter`'dan türet, `length(buffer)` yaz (paketin boyu; henüz belli değilse `None`).
- Her kanalın ayırıcısı kendisinindir; iki kanala aynı nesne verilirse `ValueError`.
- Envelope'u kabul etmeyen paket, geldiği kanalda bilinmeyen paket olur (`UnknownReceived`, `comm.unknown`).
- RX mesajı olmayan bir kanalın paketleri de görünür: adaptör satırlarındaki her kanalı okur (eşleşmeyen paket `UnknownReceived`).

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

## Henüz olmayanlar

- **1553 RX etkinleştirme**: periyodik olmayan 1553 RX mesajı için UTS'e önce bir kez `[rt, subnet, wordCount]` gönderilmesi. Tasarlandı (DESIGN.md, Tasarım 4), henüz eklenmedi.
- **`comm.unsubscribe`** kısayolu: şimdilik `comm.bus.unsubscribe(sub)`.
- **Gerçek UTS adaptörü:** `RealUtsAdapter` iskeleti hazır (açılış sırası, INI ve config karşılaştırması); wrapper'a bağlı
  metotlar `TODO` (`docs/local-ai/uts_adapter.md`).
- **CAN:** protokol tanımı yok (`adapter/uts/protocols.py`).
- Güncel tam liste: `docs/local-ai/eksikler/acik_noktalar.md`.
