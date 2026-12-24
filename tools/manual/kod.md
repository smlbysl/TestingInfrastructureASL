# Koddan kullanım kılavuzu
> asl_testing ile mesaj, istasyon, test, kural ve kayıt yazımı

@@ baslangic | Başlangıç | Kurulum, parçaların birbirine bağlanışı ve ilk test.

## Kurulum

```bash
pip install -e yol/testinginfrastructureasl
pip install -e "yol/testinginfrastructureasl[test,ui,report]"     # pytest, arayüz ve Word raporu desteğiyle
```

Python 3.10 ve üstü gerekir. Yeni bir proje iskeletini tek komutla oluşturabilirsiniz:

```bash
asl-ui new fan_kontrol --channel CONTROL=rs422.p0:rs422:0
cd fan_kontrol
pytest
```

## Parçalar

| Parça | Görevi | Yeri |
|---|---|---|
| Kanal | Mantıksal hat adı. Neyin taşıdığını bilmez. | `channels.py` |
| Mesaj | Alanlar, header, checksum. Hem gönderilir hem alınır. | `header.py`, `messages.py` |
| İstasyon | Hangi kanal hangi adaptörle, hangi güç kaynağı, hangi node'lar. | `stations/<ad>.toml` |
| Bench | İstasyonu açar, parçaları bir arada tutar, test sonunda geri alır. | `bench` fixture'ı |
| Comm | Gönderme, periyodik gönderim, bekleme. | `bench.comm` |
| DUT | Test edilen cihazın durumu ve hazır hale getirilmesi. | `bench.dut` |
| Node | Masadaki bir birimin taklidi. | `bench.node("ad")` |
| Power | Güç kaynağı ya da elle güç adımı. | `bench.power` |
| Kurallar | Test sürerken arka planda yapılan denetimler. | `bench.rules` |

Test aynı kalır, istasyon değişir. Simülasyonda yazdığınız test gerçek masada `stations/lab1.toml` ile koşar.

## İlk test

Cihaza `0x21` isteği gider, `0x20` cevabı beklenir.

```python run
from asl_testing import Direction, verify_equal
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002

def test_istek_cevap(bench):
    cevap = comut(DEST, SRC, 0x20)                                       # beklenen (RX)
    istek = comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(5, 0))  # gönderilecek (TX)

    cevap.has_new()                                                      # eski sayacı temizle
    bench.comm.send(istek)
    verify_equal(bench.comm.wait_new(cevap, timeout=1.0), 1, "Cevap sayısı")
    verify_equal(cevap.comut[0], 6, "Cevap değeri")
```

::: ornek Testleri koşturma komutları
```bash
pytest                                          # hepsi
pytest test_cases/test_ibit.py                  # bir dosya
pytest -k "ibit and not negatif"                # adında geçenler
ASL_STATION=stations/lab1.toml pytest           # başka istasyon (Linux, macOS)
```

Windows PowerShell'de istasyonu ayrı satırda verin:

```bash
$env:ASL_STATION = "stations/lab1.toml"
pytest
```

`ASL_STATION` değişkenini projenin `bench` fixture'ı okur.
:::

## Örneklerde kullanılan adlar

Örnekler depodaki `projects/example_project` ile çalışır. `asl-ui new` ile oluşturulan projede importlar `lib.project...` ve `lib.icd...` olur, kanal sınıfının adı `Channels`'tır.

```python
import time

from asl_testing import (AsciiType, BaseMessageStructure, Bench, BenchTestCase, Channel, ChannelSet, ChecksumType,
                         Counter, CounterType, Direction, Dut, FieldType, InList, InvalidReceived, LengthType,
                         MessageSent, Node, NotReceived, Periodic, Range, ReceivedWithin, Signature, Timing,
                         after_event, event_def, log, on, precondition, precondition_def, rule, rules, spec)
from asl_testing.testing.verify import *

from projects.example_project.channels import MyChannels
from projects.example_project.dut import STATUS                # comut(DEST, SRC, 0x50): cihazın durumu
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002                                     # test tarafı, cihaz
```

Simülasyon istasyonunda cihazı `device` node'u oynatır: `0x21` isteğine `0x20` ile cevap verir, güç açıkken 50 ms'de bir durum gönderir ve `0x51` komutuyla IBIT'e girer.

@@ proje | Mesaj tanımlama | Kanal, header, alan tipleri ve mesaj sınıfları.

## Kanallar

:: Channel(name, framing=Framing(), byte_order="little") :: Bir hattın mantıksal adı. Ad, istasyon dosyasındaki satırla eşleşir.
:: ChannelSet :: Projenin kanallarını toplayan sınıf.

```python
class MyChannels(ChannelSet):
    CONTROL = Channel("rs422.p0")
    DIAG = Channel("ethernet.p1")
```

`byte_order` yalnızca 1553 gibi 16 bitlik kelimelerle çalışan hatlarda önemlidir ve mesajın bayt sırasıyla aynı olmalıdır.

::: ornek Her paketin önüne hat başlığı eklemek
Mesajın kendi uzunluğuna ve checksum'ına girmeyen başlıklar kanala yazılır.

```python
import struct
from asl_testing import Channel, ChannelSet, Envelope, Framing

class EthHeader(Envelope):
    offset = 8                                            # mesaj 8. bayttan başlar

    def on_send(self, data):
        return b"\x55\xAA" + struct.pack("<H", 8 + len(data)) + bytes(4) + data

    def on_receive(self, wire):
        if wire[:2] != b"\x55\xAA":
            return None                                   # paket bu kanalın değil
        return wire[8:]

class MyChannels(ChannelSet):
    DIAG = Channel("ethernet.p1", Framing(envelope=EthHeader()))
```
:::

::: ornek Seri porttan gelen mesajları ayırmak ve birleştirmek
Seri hatta paket sınırı yoktur. Bir mesaj iki okumaya bölünebilir ya da iki mesaj tek okumada gelebilir. `LengthSplitter` eksik baytları bekletir ve mesajı header'daki uzunluğa göre tamamlar.

```python
from asl_testing import Channel, Framing, LengthSplitter

SER = Channel("rs422.p2", Framing(splitter=LengthSplitter(
    length_at=2,                # uzunluk alanı paketin 2. baytında
    sync=b"\xA5\x5A",           # her paketin ilk baytları (yoksa yazma)
    max_length=256)))           # olabilecek en uzun paket
```

Uzunluk alanı 2 bayt ve little-endian kabul edilir; `length_size` ve `endian` ile değişir. Alan tüm paketi saymıyorsa eksik kalan bayt sayısı `length_adds` ile verilir.

Yarım kalan paket, 0,5 saniye yeni bayt gelmezse bilinmeyen paket olarak görünür (`timeout`). UTS ve UDP hatlarında ayırıcı gerekmez.
:::

::: ornek Uzunluk alanı olmayan sabit boylu paketler
```python
from asl_testing import Channel, Framing, StreamSplitter

class Fixed26(StreamSplitter):
    def length(self, buffer):
        return 26

SER = Channel("rs422.p2", Framing(splitter=Fixed26()))
```
:::

## Header ve aileler

:: BaseMessageStructure :: Bütün mesajların tabanı. Header alanları, bayt sırası ve varsayılanlar burada verilir.
:: Signature("alan1", "alan2") :: Gelen paketin hangi mesaj olduğunu belirleyen alanlar.
:: _signature = None :: Paket kanalından tanınır. Kanalda bu aileden tek RX mesajı olabilir.
:: _channel, _direction, _timing :: Varsayılan kanal, yön ve zamanlama. Nesne oluştururken değiştirilebilir.

```python
from ctypes import c_uint32
from projects.example_project.types import Counter8, Length16

class ProjectBase(BaseMessageStructure, endian="little"):
    _fields_ = [
        ("sourceId",       c_uint32),
        ("destinationId",  c_uint32),
        ("messageId",      c_uint32),
        ("messageLength",  Length16),
        ("messageCounter", Counter8),
    ]
    _channel = MyChannels.CONTROL
    _direction = Direction.RX
    _timing = Timing()                                    # periyot yok: olay mesajı

    def __init__(self, sourceid, destinationid, messageid, **kw):
        self.sourceId, self.destinationId, self.messageId = sourceid, destinationid, messageid
        super().__init__(**kw)

class Family1(ProjectBase):
    _signature = Signature("destinationId", "messageId")
```

Aynı kanalda aynı signature değerine sahip iki farklı RX mesajı oluşturulursa `ValueError` gelir.

## Mesaj sınıfı

Sınıf yalnızca kendi alanlarını yazar ve checksum ile biter. Header aileden gelir.

```python
from ctypes import c_int16, c_uint16
from projects.example_project.header import Family1
from projects.example_project.types import CRC16

class fan_status(Family1):
    _fields_ = [
        ("mode",     c_uint16),
        ("speed",    c_int16),
        ("checksum", CRC16),
    ]
    _defaults = {"mode": 1}                               # yeni nesnenin başlangıç değeri

durum = fan_status(DEST, SRC, 0x60)                       # RX
komut = fan_status(SRC, DEST, 0x61, direction=Direction.TX, speed=1200)
```

:: Mesaj(..., direction=Direction.TX) :: Gönderilecek mesaj. `Direction.RX` alınacak mesajdır.
:: Mesaj(..., tx=Timing(0.1)) :: 100 ms'de bir gönderilecek mesaj. `comm.start` ile başlar.
:: Mesaj(..., rx=Timing(0.1, tolerance=2.0)) :: 100 ms'de bir beklenen mesaj. Periyot x tolerans geçince `RxTimeout` olayı gelir.
:: Mesaj(..., channel=MyChannels.DIAG) :: Ailenin kanalı yerine başka kanal.
:: Mesaj(..., history=500) :: Saklanan son paket sayısı. Yazılmazsa 64.
:: Mesaj(..., alan=değer) :: Alanın ilk değeri. Dizi alanına demet verilir: `comut=(5, 0)`.

::: ornek Değişken boylu mesaj
Gerçek boy uzunluk alanında taşınır. Sınıf en büyük boyu tanımlar, `body_size` gönderirken checksum'a kadar kaç bayt gideceğini söyler.

```python
from ctypes import c_uint16, c_uint32
from projects.example_project.header import Family1
from projects.example_project.types import CRC16

class kayit_listesi(Family1):
    _fields_ = [
        ("count",    c_uint16),
        ("entries",  c_uint32 * 16),
        ("checksum", CRC16),
    ]
    _variable_size = True

    def body_size(self):
        return kayit_listesi.entries.offset + self.count * 4
```
:::

## Alan tipleri

Uzunluk, sayaç, checksum gibi alanlar değerini kendisi hesaplar. Tipi projede bir kez tanımlarsınız.

:: LengthType :: Paketin toplam boyunu yazar, gelen pakette denetler.
:: CounterType :: Her gönderimde bir artar.
:: ChecksumType :: Mesajın son alanı. `compute(data)` yazılır, gelen pakette denetlenir.
:: AsciiType :: Metin alanı. Değeri `str` olarak okunur.
:: FieldType :: Kendi alan tipinizin tabanı.

```python
from ctypes import c_char, c_uint8, c_uint16

class Length16(LengthType, endian="little"):
    _fields_ = [("value", c_uint16)]

class Counter8(CounterType, endian="little"):
    _fields_ = [("value", c_uint8)]

class Sum16(ChecksumType, endian="little"):
    _fields_ = [("value", c_uint16)]

    def compute(self, data):
        return sum(data) & 0xFFFF

class SeriNo(AsciiType, endian="little"):
    _fields_ = [("value", c_char * 8)]
```

Alan değerleri düz sayı gibi kullanılır: `if durum.messageCounter > 4`, `durum.messageCounter + 1`.

::: ornek Bir kez gönderilip kendiliğinden sıfırlanan komut biti
```python
from ctypes import c_uint8

class CmdByte(FieldType, endian="little"):
    _fields_ = [("startReq", c_uint8, 1), ("mode", c_uint8, 3), ("reserved", c_uint8, 4)]

    def on_init(self, msg):                    # nesne oluşurken
        self.mode = 1

    def after_send(self, msg):                 # başarılı gönderimden sonra
        self.startReq = 0
```

Kullanımı: `motor.cmd.startReq = 1`, sonra `bench.comm.send(motor)`. Sonraki periyodik gönderimlerde bit 0'dır. Diğer kancalar `on_send(msg)` ve paketi reddedebilen `on_receive(msg, raw)`.
:::

@@ istasyon | İstasyon ve Bench | Donanım ayarı, Bench'in açılması ve testlerin birbirinden ayrılması.

## İstasyon dosyası

Her kanal için bir satır vardır. `via` hattı neyin taşıdığını, kalan alanlar o hattın ayarını söyler. `[via adı]` bölümü o adaptörün ortak ayarlarıdır.

```toml
# stations/sim.toml
[interfaces]
"rs422.p0"    = { via = "sim", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "sim", protocol = "ethernet", interface = 1 }

[sim]
poll_interval = 0.005

[power]
type = "sim"
off_time = 0.2
switch = [1]
[power.output.1]
voltage = 28.0
current = 3.0

[nodes]
device = "projects.example_project.nodes:DeviceNode"

[dut]
class = "projects.example_project.dut:MyDut"
```

| `via` | Hat | Satır ayarları |
|---|---|---|
| `sim` | Simülasyon | `protocol` (rs422, ethernet, mil1553), `interface`, `config` |
| `httpcom` | HttpCom servisi | `protocol`, `interface`, `config` |
| `serial` | COM portu | `port`, `baudrate`, `bytesize`, `parity`, `stopbits` |
| `udp` | UDP | `ip`, `port`, `local_port`, `local_ip` |
| `replay` | Kayıttan oynatma | `recorded` |

::: ornek Aynı masada COM portu, UDP ve simülasyon
```toml
[interfaces]
"rs422.p0"    = { via = "serial", port = "COM5", baudrate = 115200 }
"ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"rs422.p2"    = { via = "sim", protocol = "rs422", interface = 2 }

[serial]
poll_interval = 0.002
```

Testte bir şey değişmez; `bench.comm.send(mesaj)` paketi mesajın kanalından gönderir.
:::

::: ornek HttpCom istasyonu
```toml
[interfaces]
"rs422.p0" = { via = "httpcom", protocol = "rs422", interface = 0 }

[httpcom]
poll_interval = 0.005
# exe = "D:/HttpCom/HttpCom.exe"      # pakettekinin yerine başka servis
# stop_at_close = true                # Bench kapanınca servisi de kapat
```

Bu hat, servise özgü kısımları `asl_testing/adapter/uts/real.py` içinde doldurulduktan sonra çalışır. Doldurulana kadar aynı testleri `sim` ile koşabilirsiniz.
:::

::: ornek Kendi adaptörünüzü bağlamak
```python
from asl_testing import Adapter
from asl_testing.adapter.base import Polled, Received

class KartAdapter(Adapter):
    def connect(self):                         # Bench açılırken
        self.kart = {ch: kart_ac(self.line(ch)["slot"]) for ch in self.channels}

    def send(self, channel, wire):
        self.kart[channel].yaz(wire)

    def receive(self, channel):                # beklemeden, son çağrıdan beri gelenler
        return Polled([Received(data, time.time()) for data in self.kart[channel].oku()])

    def disconnect(self):
        for kart in self.kart.values():
            kart.kapat()
```

```toml
[interfaces]
"rs422.p0" = { via = "kart", slot = 3 }

[kart]
class = "lib.project.kart:KartAdapter"
```

`kart_ac` sizin sürücünüzdür. Okuma döngüsünü ve zaman aşımı izlemesini taban sınıf yapar.
:::

## Bench

:: Bench(station, channels, projects, rules=[], log_dir=None) :: İstasyonu, kanal sınıfını ve header sınıflarını birleştirir. `log_dir` verilirse koşu dosyaları yazılır.
:: bench.open() / bench.close() :: Bağlantıyı açar, kapatır. `with Bench(...) as bench:` ikisini de yapar.
:: bench.comm :: Gönderme ve bekleme.
:: bench.dut, bench.power, bench.node("ad"), bench.rules :: Bench'in parçaları.
:: bench.run_dir :: Bu koşunun klasörü.
:: bench.mark() :: Şu anın işareti. `rx_history.since(işaret)` ile birlikte kullanılır.
:: bench.test_mark :: Testin başladığı anın işareti.

::: ornek Test çerçevesi olmadan küçük bir betik
```python
def main():
    with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
        bench.dut.ensure()                                   # aç ve OPERATIONAL olmasını bekle
        print(bench.dut.state, bench.power.measure())

if __name__ == "__main__":
    main()
```
:::

## pytest ile

Üç fixture yeter: koşu için tek Bench, sınıf kapsamı, test kapsamı.

```python
import os
from pathlib import Path

import pytest
import projects.example_project.conditions                 # ön koşul ve olay adları tanınsın
from asl_testing.ui.inbench import current_bench
from projects.example_project.rules import project_rules

STATION = Path(os.environ.get("ASL_STATION") or "stations/sim.toml")
LOG_DIR = Path(os.environ.get("ASL_LOG_DIR") or "logs/runs")

@pytest.fixture(scope="session")
def bench():
    shared = current_bench()                               # arayüzde açık Bench varsa o
    if shared is not None:
        yield shared
        return
    with Bench(STATION, MyChannels, [ProjectBase], rules=project_rules(), log_dir=LOG_DIR) as b:
        yield b

@pytest.fixture(scope="class", autouse=True)
def each_class(bench, request):
    with bench.suite(request.cls):
        yield

@pytest.fixture(autouse=True)
def each_test(bench, each_class, request):
    with bench.test(request.node):
        yield
```

`pytest.ini` ya da `pyproject.toml` içinde eklentiyi açın. Yumuşak doğrulamaların ve kuralların testi FAILED yapması buna bağlıdır.

```toml
[tool.pytest.ini_options]
addopts = "-p asl_testing.testing.pytest_plugin"
```

## unittest ile

:: BenchTestCase :: Bench'i açar; sınıf ve test başlarını kendisi çağırır. Teste `self.bench` verir.
:: close_benches() :: Ortak Bench'i kapatır.

```python run
import unittest

import projects.example_project.conditions                 # noqa: F401
from asl_testing import BenchTestCase, precondition
from asl_testing.testing.unittest_case import close_benches
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.rules import project_rules

class ProjeTest(BenchTestCase):                            # projede bir kez
    station, channels, projects = "stations/sim.toml", MyChannels, [ProjectBase]
    rules = project_rules
    log_dir = "logs/runs"

@precondition("operational")
class IbitTest(ProjeTest):
    def test_ibit(self):
        self.bench.dut.request("IBIT", timeout=1.0)

def tearDownModule():
    close_benches()

if __name__ == "__main__":
    unittest.main()
```

::: dikkat
Gerçek donanımda pytest `bench` fixture'ı kullanan dosyalarla `BenchTestCase` sınıflarını aynı koşuda karıştırmayın. İkisi ayrı Bench açar ve aynı porta bağlanmaya çalışır.
:::

::: ornek setUp ve tearDown kullanan sınıf
`super()` çağrılarını unutmayın; test kapsamını onlar açıp kapatır.

```python
class HizTest(ProjeTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bench.dut.ensure()

    def setUp(self):
        super().setUp()
        self.cevap = comut(DEST, SRC, 0x20)

    def tearDown(self):
        super().tearDown()                                # testin başlattıkları burada geri alınır
```
:::

## Test sonunda geri alınanlar

| Geri alınır | Kalır |
|---|---|
| Testte başlatılan periyodikler | Gücün açık / kapalı olması |
| Testte eklenen aboneler | DUT'un durumu |
| Testte eklenen kurallar ve `allow` | Mesajların geçmişi |
| Değişen filtreler | Adaptör tamponları |
| `power.set` ile değişen değerler | |
| `msg.inject` ile verilen hatalar | |
| Node özellikleri (`scenario` gibi) | |

Aynı kural sınıf için de geçerlidir: sınıf başında kurduğunuz, sınıf sonunda geri alınır. DUT'u bilinen duruma getirmek için [ön koşul](#kosul/on-kosul) kullanın.

@@ mesaj | Gönderme ve alma | Tek gönderim, periyodik gönderim, bekleme, geçmiş ve olaylar.

## Gönderme

:: bench.comm.send(msg) :: Bir kez gönderir. Başarılıysa `True` döner.
:: bench.comm.start(msg) / stop(msg) :: `tx=Timing(...)` periyoduyla göndermeyi başlatır, durdurur.
:: bench.comm.start_all(kanal) / stop_all(kanal) :: Periyodu olan bütün mesajlar. Kanal yazılmazsa hepsi.
:: bench.comm.wait_sent(msg, timeout=1.0) :: Periyodik mesajın gönderilmesini bekler. Kaç kez gittiğini döner.
:: msg.locked_update() :: Birden çok alanı aynı pakette göndermek için kilit.

```python run
from asl_testing import Direction, Timing, verify_greater
from projects.example_project.messages import comut

def test_periyodik_gonderim(bench):
    durum = comut(0x0001, 0x0002, 0x30, direction=Direction.TX, tx=Timing(0.02))
    bench.comm.start(durum)
    with durum.locked_update():                  # iki değer aynı pakette gider
        durum.comut[0] = 100
        durum.comut[1] = 200
    durum.has_sent()
    verify_greater(bench.comm.wait_sent(durum, timeout=1.0), 0, "Gönderim")
                                                 # stop gerekmez, test sonunda durur
```

::: ornek Her gönderimden önce değer hesaplamak
```python run
import time
from asl_testing import Direction, Timing, verify_greater
from projects.example_project.messages import comut

def test_artan_deger(bench):
    rampa = comut(0x0001, 0x0002, 0x30, direction=Direction.TX, tx=Timing(0.02))

    @rampa.on_send
    def artir(msg):                              # uzunluk, sayaç ve checksum'dan önce çalışır
        msg.comut[0] += 10

    bench.comm.start(rampa)
    time.sleep(0.2)
    verify_greater(rampa.comut[0], 30, "Rampa")
```
:::

## Bozuk paket gönderme

:: msg.inject(hata, times=1) :: Sonraki gönderim bozuk gider. `times=3` sonraki üçü, `times=None` kaldırılana kadar hepsi.
:: msg.inject(None) :: Hatayı kaldırır. Test sonunda kendiliğinden kalkar.
:: signals.command.inject(hata) :: Ortak adla: grubun bütün mesajları.

| Hata | Ne bozulur |
|---|---|
| `Fault.bad_checksum()` | Checksum baytları ters |
| `Fault.bad_length(+2)`, `bad_length(value=3)` | Uzunluk alanı gerçeğinden 2 fazla / 3; paket boyu aynı |
| `Fault.resize(10)` | Yalnızca ilk 10 bayt (uzun verilirse sıfırla doldurulur) |
| `Fault.extra(b"\x00\x00")` | Paketin arkasına bayt |
| `Fault.flip(13)` | Tek bit ters (bit 0: 0. baytın en düşük biti) |
| `Fault.corrupt(4, 0xFF)` | 4. bayt 0xFF (eksi: sondan) |
| `Fault.raw(b"\x01\x02")` | Paketin yerine bu baytlar |
| `Fault.good_checksum()` | Değişmiş baytların doğru checksum'ı, son baytlara |

Birden çok hata `+` ile birleşir, soldan sağa uygulanır.

```python run
from asl_testing import Direction, Fault, verify_equal
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002

def test_bozuk_pakete_cevap_yok(bench):
    cevap = comut(DEST, SRC, 0x20)
    istek = comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(5, 0))
    cevap.has_new()

    istek.inject(Fault.bad_checksum())
    bench.comm.send(istek)
    verify_equal(bench.comm.wait_new(cevap, timeout=0.2), 0, "Bozuk pakete cevap")

    bench.comm.send(istek)                               # hata bir gönderimlikti, bu paket doğru
    verify_equal(bench.comm.wait_new(cevap, timeout=1.0), 1, "Doğru pakete cevap")
```

::: ornek Yalnızca uzunluğu yanlış göndermek
Uzunluk değişince checksum da tutmaz ve cihaz paketi checksum yüzünden reddeder. Uzunluk denetimini sınamak için checksum'ı yeniden hesaplatın.

```python run
import time
from asl_testing import Direction, Fault, MessageSent, verify_equal, verify_true
from projects.example_project.messages import comut

def test_yanlis_uzunluk(bench):
    istek = comut(0x0001, 0x0002, 0x21, direction=Direction.TX)
    gidenler = []
    bench.comm.subscribe(MessageSent, gidenler.append, where=istek)
    istek.inject(Fault.bad_length(+2) + Fault.good_checksum())
    verify_true(bench.comm.send(istek), "Gönderildi")
    time.sleep(0.05)                                     # olay abonenin thread'inde gelir
    verify_equal(gidenler[0].fault, "bad_length(+2) + good_checksum", "Enjekte edilen hata")
```
:::

## Bekleme

:: bench.comm.wait_new(msg, timeout=1.0) :: Son `has_new()` çağrısından sonra gelen paketi bekler. Paket sayısını, gelmezse 0 döner.
:: bench.comm.wait_for(msg, koşul, timeout=1.0, after=None) :: Koşulu sağlayan ilk paketi bekler. `Record` ya da `None` döner.
:: msg.has_new() :: Son çağrıdan beri gelen paket sayısı. Sayacı sıfırlar.
:: msg.peek_new() :: Aynısı, sayacı sıfırlamadan.

```python run
from asl_testing import Direction, verify_equal, verify_true
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002

def test_degere_gore_bekle(bench):
    cevap = comut(DEST, SRC, 0x20)
    isaret = cevap.rx_history.mark()                       # bundan sonrasına bak
    bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(41, 0)))
    kayit = bench.comm.wait_for(cevap, lambda m: m.comut[0] == 42, timeout=1.0, after=isaret)
    verify_true(kayit is not None, "42 geldi")
    verify_equal(kayit.snapshot().comut[0], 42, "Değer")
```

::: ornek Süresi içinde gelen değeri doğrulamak
`verify_wait` beklemeyi doğrulama olarak kaydeder; raporda süresiyle görünür.

```python run
import time

from asl_testing import Direction, verify_wait
from projects.example_project.dut import STATUS
from projects.example_project.messages import comut

def test_ibit_suresi(bench):
    bench.dut.ensure()
    isaret = bench.mark()                                  # komuttan önce
    bench.comm.send(comut(0x0001, 0x0002, 0x51, direction=Direction.TX, comut=(1, 0)))
    verify_wait(STATUS, lambda m: m.comut[0] == 3, timeout=1.0, after=isaret, name="IBIT'e girdi")
```
:::

::: ornek İşareti neden göndermeden önce almalı
Cihaz `send` ile `wait_for` arasında cevap verebilir. `after` ile önceden alınmış işareti verirseniz o paket de sayılır. `wait_new` için aynı işi göndermeden önceki `has_new()` çağrısı yapar.
:::

::: ornek Mesajın gelmediğini doğrulamak
```python run
from asl_testing import Direction, verify_equal
from projects.example_project.messages import comut

def test_cevap_gelmemeli(bench):
    bench.node("device").scenario = "no_answer"             # simülasyon: cihaz susar
    cevap = comut(0x0002, 0x0001, 0x20)
    cevap.has_new()
    bench.comm.send(comut(0x0001, 0x0002, 0x21, direction=Direction.TX))
    verify_equal(bench.comm.wait_new(cevap, timeout=0.3), 0, "Cevap sayısı")
```

Test boyunca hiç gelmemesi gerekiyorsa [`NotReceived` kuralı](#kural/hazir-kurallar) daha uygundur.
:::

## Değerleri okuma

:: msg.alan :: Son paketin değeri.
:: msg.snapshot() :: Değerlerin tek anda alınmış kopyası. Birkaç alanı birlikte okurken kullanın.
:: msg.rx_age :: Son paketten beri geçen saniye.
:: msg.rx_host_time :: Son paketin bu bilgisayardaki zamanı.
:: msg.rx_timestamp :: Son paketin adaptör zamanı.

## Geçmiş

Her RX mesajı son paketlerini saklar. Testler arasında silinmez, işaretle ayrılır.

:: msg.rx_history.all() :: Saklanan bütün paketler, eskiden yeniye.
:: msg.rx_history.first() / last() :: İlk ve son paket.
:: msg.rx_history.mark() :: Şu anki konum.
:: msg.rx_history.since(işaret) :: İşaretten sonra gelenler.
:: kayit.snapshot() :: O paketin değerleri.
:: kayit.host_time, kayit.timestamp, kayit.seq :: Zamanı ve bütün mesajlar arasındaki sırası.

```python run
import time
from asl_testing import precondition, verify_equal, verify_greater
from projects.example_project.dut import STATUS

@precondition("operational")
class TestGecmis:
    def test_bu_testin_paketleri(self, bench):
        time.sleep(0.3)
        kayitlar = STATUS.rx_history.since(bench.test_mark)
        verify_greater(len(kayitlar), 3, "Durum sayısı")
        verify_equal({k.snapshot().comut[0] for k in kayitlar}, {2}, "Hep OPERATIONAL")
```

::: ornek Süre ölçme: komuttan cevaba kaç saniye geçti
```python run
from asl_testing import Direction, MessageSent, verify_less
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002

def test_cevap_suresi(bench):
    cevap = comut(DEST, SRC, 0x20)
    istek = comut(SRC, DEST, 0x21, direction=Direction.TX)
    gidenler = []
    bench.comm.subscribe(MessageSent, gidenler.append, where=istek)

    isaret = cevap.rx_history.mark()
    bench.comm.send(istek)
    gelen = bench.comm.wait_for(cevap, lambda m: True, timeout=1.0, after=isaret)
    verify_less(gelen.host_time - gidenler[0].host_time, 0.2, "Cevap süresi (s)")
```
:::

## Olaylara abone olma

:: bench.comm.on_receive(msg, fn) :: Her geçerli pakette `fn(olay)` çağrılır.
:: bench.comm.subscribe(OlayTipi, fn, where=None) :: Bir olay tipinin hepsi, ya da `where` ile tek mesaj / kanal.
:: bench.comm.bus.unsubscribe(abone) :: Aboneliği bitirir. Testte eklenen abone test sonunda kendiliğinden kalkar.

| Olay | Ne zaman |
|---|---|
| `MessageReceived` / `MessageSent` | Geçerli paket geldi / mesaj gönderildi |
| `InvalidReceived` | Mesaj tanındı ama checksum ya da uzunluk tutmadı |
| `UnknownReceived` | Hiçbir mesajla eşleşmedi |
| `RxTimeout` / `RxRestored` | Periyodik mesaj kesildi / geri geldi |
| `RxOverflow` | Alım tamponu taştı |
| `LinkError` | Gönderme ya da okuma hatası |
| `WireReceived` / `WireSent` | Hattaki ham baytlar |

::: ornek Gelen değerleri toplamak
```python run
import time
from asl_testing import precondition, verify_greater
from projects.example_project.dut import STATUS

@precondition("operational")
class TestAbone:
    def test_modlari_topla(self, bench):
        modlar = []
        bench.comm.on_receive(STATUS, lambda olay: modlar.append(olay.snapshot().comut[0]))
        time.sleep(0.3)
        verify_greater(len(modlar), 3, "Toplanan paket")
```

Handler içinde değeri `olay.snapshot()` ile okuyun. Mesaj nesnesi o sırada sonraki paketle değişmiş olabilir.
:::

## Filtre ve kanal ayarı

:: bench.comm.adapter.add_filter(msg) / remove_filter(msg) :: Kanalda yalnızca eklenen mesajları geçirir.
:: bench.comm.adapter.get_filter(kanal) / clear_filter(kanal) :: Filtreyi okur, kaldırır.
:: bench.comm.adapter.get_config(kanal) / set_config(kanal, ayar=değer) :: Hattın ayarını okur, yazar.

Filtre ve ayar `sim` ve `httpcom` hatlarında vardır. `serial` ve `udp` için `AdapterError` gelir.

@@ dogrulama | Doğrulama ve @spec | Beklenen değer kontrolleri, log ve test kimliği.

## Doğrulama fonksiyonları

:: verify_equal(gelen, beklenen, "ad") :: Eşit olmalı.
:: verify_not_equal(gelen, beklenen, "ad") :: Farklı olmalı.
:: verify_in(gelen, (a, b), "ad") :: Listedekilerden biri olmalı.
:: verify_approx(gelen, beklenen, tol, "ad") :: Tolerans içinde olmalı.
:: verify_between(gelen, alt, üst, "ad") :: Aralıkta olmalı.
:: verify_less(gelen, sınır, "ad") / verify_greater(gelen, sınır, "ad") :: Küçük / büyük olmalı.
:: verify_true(gelen, "ad") / verify_false(gelen, "ad") :: Doğru / yanlış olmalı.
:: verify_wait(mesaj, alan=değer, timeout=1.0, after=işaret, name="ad") :: Süresi içinde gelmeli. `after`: komuttan önce alınan `bench.mark()`. `wait_for` yalnızca bekler, bu kontrol eder.

`verify_*` tutmazsa test orada durur. Her birinin `soft_verify_*` eşi vardır: hata kaydedilir, test sürer, sonunda FAILED olur. Geçen kontroller de loga yazılır.

```python run
from asl_testing import soft_verify_between, soft_verify_equal, verify_approx, verify_in

def test_olcum(bench):
    olcum = bench.power.measure()[1]
    verify_approx(olcum.voltage, 28.0, 0.5, "Gerilim (V)")        # tutmazsa burada durur
    soft_verify_between(olcum.current, 0.0, 3.0, "Akım (A)")      # tutmazsa devam eder
    soft_verify_equal(bench.power.off_time, 0.2, "Kapalı kalma")
    verify_in(bench.power.is_on, (True, False), "Çıkış durumu")
```

::: ornek Bir mesajın bütün alanlarını tek testte görmek
İlk hatada durmamak için yumuşak doğrulama kullanın; raporda hepsi görünür.

```python
def alanlari_dogrula(msg, beklenen):
    s = msg.snapshot()
    for ad, deger in beklenen.items():
        soft_verify_equal(getattr(s, ad), deger, ad)

# alanlari_dogrula(durum, {"mode": 2, "speed": 1200})
```
:::

## Log

:: log.info("metin", değer) :: Teste not yazar. `log.warning` ve `log.error` da vardır.
:: log.use(sink, ...) :: Satırların biçimini değiştirir.

Çıktı standart `logging` ile yazılır, pytest raporlarında görünür. Varsayılan satır:

```text
CHECK Gerilim (V): expected == 28.0, actual 28.0 -> PASSED
```

::: ornek EXPECTED / ACTUAL / RESULT biçimi
Projenin fixture dosyasına bir kez yazın.

```python
import logging
from asl_testing.testing.log import DefaultSink, ExpansionSink, use

use(ExpansionSink(logging.getLogger("test")))                     # yalnızca bu biçim
use(DefaultSink(), ExpansionSink(logging.getLogger("test")))      # ikisi birden
```
:::

::: ornek Kendi satır biçiminiz
```python
from asl_testing.testing.log import Sink, use

class KisaSink(Sink):
    def write_check(self, check):
        print(f"{check.result:6} {check.name}: {check.actual!r}")

    def write_note(self, level, text):
        print("       " + text)

use(KisaSink())
```
:::

## Test kimliği: @spec

:: @spec(id, requirements, description, type, priority, ...) :: Testin kimliği. Hepsi isteğe bağlıdır, kendi alanınızı da ekleyebilirsiniz.

Test başlarken loga yazılır, koşu klasöründe `spec.csv` dosyasına sonuçla birlikte eklenir. Arayüzdeki gereksinim matrisi buradan oluşur.

```python run
from asl_testing import precondition, spec

@spec(type="normal", priority="high")                     # sınıfın bütün testlerine
@precondition("operational")
class TestIbitSpec:
    @spec(id="TC-101", requirements=["SRS-101", "SRS-102"], description="Komutla IBIT")
    def test_ibit(self, bench):
        bench.dut.request("IBIT", timeout=1.0)

    @spec(id="TC-102", requirements="SRS-103", priority="low")   # testin değeri sınıfınkini ezer
    def test_hazir(self, bench):
        bench.dut.ensure()
```

::: ornek Spec satırlarının biçimini değiştirmek
```python
from asl_testing.testing.spec import use_format

use_format(lambda s: [f"Requirement: {r}" for r in s.requirements] + [f"Description: {s.description}"])
```
:::

@@ kural | Kurallar | Test sürerken arka planda yapılan denetimler.

## Nasıl çalışır

Kural gelen her pakete bakar. İhlalde testi yarıda kesmez; loga `RULE grup/ad: sebep` yazar, sonuç test bitince belli olur.

| Seviye | Test sonucu |
|---|---|
| `fail` | FAILED |
| `error` | ERROR |
| `warn` | Değişmez, yalnızca satır yazılır |

Her testte açık olanlar:

| Kural | Neyi yakalar | Seviye |
|---|---|---|
| `integrity/crc` | Checksum ya da uzunluğu tutmayan paket | fail |
| `integrity/unknownpacket` | Hiçbir mesajla eşleşmeyen paket | fail |
| `integrity/extrabytes` | Paketin sonunda fazla bayt | warn |
| `integrity/linkok` | Gönderme ya da okuma hatası | error |
| `timing/rxtimeout` | Kesilen periyodik mesaj | warn |

## Hazır kurallar

:: Periodic(msg, period, tolerance=0.2) :: Mesaj bu periyotla gelmeli. 0.2, yüzde 20 sapma demektir.
:: NotReceived(msg) :: Mesaj test boyunca gelmemeli.
:: ReceivedWithin(msg, seconds) :: Mesaj test başından sonra bu süre içinde gelmeli.
:: Counter(msg, "alan", step=1, wrap=256) :: Sayaç atlamadan artmalı.
:: Range(msg, "alan", alt, üst) :: Alan her pakette aralıkta olmalı.
:: InList(msg, "alan", (a, b)) :: Alan her pakette listedekilerden biri olmalı.

Hepsi `severity=` ve `name=` alır.

::: dikkat
Alan adı düz bir alan olmalıdır; `"comut[0]"` gibi dizi elemanı yazılamaz. Yanlış yazılan alan adı kural oluşurken `ValueError` verir (`motor_cmd has no field 'sped'`), test başlamaz. Bir kural koşu sırasında hata verirse (kendi `@rule` fonksiyonunuz dahil) test ERROR olur.
:::

::: ornek Dizi elemanını denetlemek
```python run
import time
from asl_testing import precondition, rule, rules
from projects.example_project.dut import STATUS

@rule
def mod_gecerli(olay):
    if olay.message is not STATUS:
        return None
    mod = olay.snapshot().comut[0]
    return None if mod in (2, 3) else f"mod {mod}"

@rules(mod_gecerli)
@precondition("operational")
class TestMod:
    def test_mod_hep_gecerli(self, bench):
        time.sleep(0.2)
```
:::

## Kuralı teste bağlama

| Kapsam | Yazım |
|---|---|
| Her test | `Bench(..., rules=[...])` |
| Bir sınıf ya da test | `@rules(...)` |
| Testin içinden, test sonuna kadar | `bench.rules.add(...)` |

```python run
import time
from asl_testing import Counter, InList, NotReceived, precondition, rules
from projects.example_project.dut import STATUS
from projects.example_project.messages import comut

@precondition("operational")
@rules(Counter(STATUS, "messageCounter", wrap=256))        # sınıfın her testinde
class TestCalisma:
    @rules(NotReceived(comut(0x0002, 0x0001, 0x22)))       # yalnızca bu testte
    def test_hata_mesaji_yok(self, bench):
        time.sleep(0.2)

    def test_hedef_hep_test_tarafi(self, bench):
        bench.rules.add(InList(STATUS, "destinationId", (0x0001,)))
        time.sleep(0.2)
```

::: ornek Projenin ortak kuralları tek listede
Listeyi bir fonksiyon döndürsün. Fixture, `BenchTestCase` ve arayüz aynı fonksiyonu kullanır.

```python
# lib/project/rules.py
def project_rules():
    return [Counter(STATUS, "messageCounter", wrap=256)]
```

Bağlandığı üç yer: `Bench(rules=project_rules())`, `BenchTestCase` sınıfında `rules = project_rules`, `pyproject.toml` içinde `[tool.asl] rules = "lib.project.rules:project_rules"`.
:::

## Koşullu ve geçici denetim

:: kural.when(koşul) :: Yalnızca koşul doğruyken denetler.
:: bench.rules.allow("ad") :: Bu testte kural ya da grup yalnızca uyarır.
:: bench.rules.suspended("ad") :: `with` bloğu içinde kapalıdır.
:: bench.rules.expect_violation("ad", count=None) :: İhlal beklenir. Gelmezse test FAILED olur.
:: bench.rules.remove("ad") :: Kuralı kaldırır.

::: ornek Yalnızca OPERATIONAL iken periyot denetlemek
```python run
import time
from asl_testing import Periodic, precondition
from projects.example_project.dut import STATUS

@precondition("operational")
class TestPeriyot:
    def test_durum_periyodu(self, bench):
        bench.rules.add(Periodic(STATUS, 0.05, tolerance=0.8)
                        .when(lambda: bench.dut.state == "OPERATIONAL"))
        time.sleep(0.4)
```
:::

::: ornek Cihazdan bozuk checksum gelmesi
```python run
import time
from asl_testing import Direction
from projects.example_project.messages import comut

def test_bozuk_checksum(bench):
    bench.rules.expect_violation("crc", count=1)          # beklenen hata testi düşürmez
    paket = bytearray(comut(0x0002, 0x0001, 0x20, direction=Direction.TX).pack())
    paket[-1] ^= 0xFF
    comut(0x0002, 0x0001, 0x20)                           # alacak mesaj kayıtlı olsun
    kanal = comut._channel
    bench.adapters.adapter_of(kanal).inject(kanal, bytes(paket))     # yalnızca simülasyon
    time.sleep(0.05)
```
:::

::: ornek Güç kesilirken zaman aşımı uyarılarını susturmak
```python
def test_guc_kesme(bench):
    with bench.rules.suspended("timing"):
        bench.power.cycle()
    bench.dut.ensure()
```
:::

## Kendi kuralınız

:: @rule(severity="fail", events=(...), name=..., group="content") :: Olayı alan fonksiyon. Sebep metni dönerse ihlal, `None` dönerse sorun yok.

```python run
import time
from asl_testing import precondition, rule, rules
from projects.example_project.dut import STATUS

@rule(severity="warn")
def test_tarafina_gelmeli(olay):
    hedef = olay.message.destinationId
    if hedef != 0x0001:
        return f"hedef 0x{hedef:04X}"
    return None

@rules(test_tarafina_gelmeli)
@precondition("operational")
class TestKendiKurali:
    def test_izle(self, bench):
        time.sleep(0.2)
```

@@ dut | DUT, node, güç | Cihazın durumu, simüle edilen birimler ve güç kaynağı.

## DUT tanımı

DUT sınıfı cihazın durumunu gelen mesajdan okur. İstasyonda `[dut] class` ile verilir.

:: heartbeat :: Cihazın yaşadığını gösteren mesaj.
:: lost_after = 1.0 :: Bu kadar saniye gelmezse durum `LOST` olur.
:: boot_timeout = 10.0 :: Açılışta beklenecek en uzun süre.
:: ready = "OPERATIONAL" :: `ensure()` hedefi.
:: transitions :: İsteğe bağlı. İzin verilen durum geçişleri; dışına çıkılırsa ihlal.
:: max_time :: İsteğe bağlı. Bir durumda kalınabilecek en uzun süre.

```python
STATES = {0: "BOOTING", 1: "PBIT", 2: "OPERATIONAL", 3: "IBIT", 7: "FAULT"}

class MyDut(Dut):
    heartbeat = STATUS
    lost_after = 0.3
    boot_timeout = 2.0
    ready = "OPERATIONAL"
    max_time = {"BOOTING": 1.0}

    @on(STATUS)
    def read_status(self, values):
        self.state = STATES.get(values.comut[0], "UNKNOWN")

    def go_IBIT(self):                                    # request("IBIT") bunu çağırır
        self.send(comut(SRC, DEST, 0x51, direction=Direction.TX, comut=(1, 0)))
```

`OFF`, `LOST` ve `NO_RESPONSE` durumlarını altyapı verir. Diğer adlar sizindir.

::: ornek Duruma girerken ve çıkarken iş yapmak
```python
class KayitliDut(Dut):
    heartbeat = STATUS

    def on_enter_FAULT(self):
        log.error("Cihaz FAULT durumuna girdi")

    def on_exit_FAULT(self):
        log.info("FAULT bitti")
```
:::

## DUT kullanımı

:: bench.dut.state :: Şu anki durum.
:: bench.dut.ensure(durum=None, timeout=None) :: Cihazı bu duruma getirir. Kapalıysa açar, takılmışsa yeniden başlatır. Olmazsa `DutNotReady`, test ERROR.
:: bench.dut.wait_state(durum, timeout) :: Yalnızca bekler, `True` ya da `False` döner.
:: bench.dut.request(durum, timeout, reached=True) :: `go_<durum>()` çağırır ve geçişi doğrular. `reached=False` geçmemesini doğrular.
:: bench.dut.power_on() / power_off() / restart() :: Gücü cihazın durumuyla birlikte yönetir.
:: bench.dut.last_boot.to_first_beat, .to_ready :: Son açılışta ilk mesaja ve hazır olmaya kadar geçen süre.
:: bench.dut.history :: `(zaman, önceki, yeni)` geçişleri.
:: bench.dut.time_in(durum) :: Bu durumda geçen toplam süre.

```python run
from asl_testing import verify_less

def test_yeniden_baslatma(bench):
    bench.dut.ensure()                                   # OPERATIONAL
    bench.dut.restart()                                  # kapat, off_time bekle, aç
    bench.dut.ensure()
    verify_less(bench.dut.last_boot.to_ready, 2.0, "Açılış süresi (s)")
```

::: ornek Olumsuz test: komuta rağmen geçmemeli
```python run
def test_ibit_reddi(bench):
    bench.dut.ensure()
    bench.node("device").scenario = "ignore_ibit"        # simülasyon: komutu yok sayar
    bench.dut.request("IBIT", timeout=0.3, reached=False)
```
:::

## Node

Node, masada olmayan bir birimi taklit eder. İstasyondaki `[nodes]` bölümünden gelir. Gerçek birim masadaysa satır silinir, test değişmez.

:: messages() :: Node'un mesajları. Adları özellik olur: `self.answer`.
:: @on(msg) :: Mesaj gelince çalışır. `@on(msg, MessageSent)` testin gönderdiğini yakalar.
:: self.send(msg) / start(msg) / stop(msg) :: Hatta gerçekten gönderir.
:: self.play(msg) :: Simülasyonda, cihaz göndermiş gibi teste ulaştırır.
:: self.every(saniye, fn) :: Fonksiyonu periyodik çağırır.
:: on_open() / on_reset() :: Bench açılınca / her testten sonra.
:: bench.node("ad") :: Testten erişim. İstasyonda yoksa `LookupError`.

```python
class CihazNode(Node):
    scenario = "normal"                                  # testte değişir, test sonunda geri döner

    def messages(self):
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)
    def cevapla(self, values):
        if self.scenario == "normal":
            self.answer.comut[0] = values.comut[0] + 1
            self.play(self.answer)
```

::: ornek Gerçek hatta eksik birimin yerine geçmek
Cihaz gerçek, komşu birim yoksa node hatta `send` ve `start` ile konuşur, cihazın mesajını `@on(msg)` ile alır.

```python
class KomsuBirim(Node):
    def messages(self):
        return {"status": comut(SRC, DEST, 0x40, direction=Direction.TX, tx=Timing(0.1))}

    def on_open(self):
        self.start(self.status)                          # Bench açık kaldıkça gönderir

    @on(comut(DEST, SRC, 0x41))
    def komut_geldi(self, values):
        self.status.comut[0] = values.comut[0]           # istenen moda geç
```
:::

## Güç

:: bench.power.on() / off() :: `switch` listesindeki çıkışları açar, kapatır.
:: bench.power.cycle(off_time=None) :: Kapatır, bekler, açar.
:: bench.power.set(voltage=None, current=None, ovp=None, output=None) :: Değer yazar. Test sonunda eski değere döner.
:: bench.power.measure(output=None) :: `{çıkış: Reading(voltage, current)}`.
:: bench.power.is_on :: Son bilinen durum.

`[power] type`: `sim`, `cpx400dp`, `genesys`, `n5700`, `scpi` ya da `"modül:Sınıf"`. Bağlantı `host` ile ağdan, `transport = "serial"` ve `com = "COM7"` ile seri porttandır. Sürücüler emülatörle denendi; gerçek cihazda ilk kullanımda ölçümü ayrıca kontrol edin.

DUT varsa güç için `bench.dut.power_on()` ve `bench.dut.restart()` kullanın; durum ve açılış süresi de tutulur.

::: ornek Düşük gerilimde çalışma
```python run
from asl_testing import precondition, verify_approx, verify_true

@precondition("operational")
class TestGerilim:
    def test_dusuk_gerilim(self, bench):
        bench.power.set(voltage=22.0)                    # test bitince 28 V'a döner
        verify_approx(bench.power.measure()[1].voltage, 22.0, 0.5, "Gerilim (V)")
        verify_true(bench.dut.wait_state("OPERATIONAL", timeout=1.0), "Çalışmaya devam")
```
:::

::: ornek Güç kaynağı olmayan masa
İstasyonda `[power]` yoksa `bench.power` operatöre sorar: "Switch the power of the device ON. Is it on?" Hayır cevabı testi FAILED yapar. `set` ve `measure` kullanılamaz. Kendi pencereniz varsa bir kez bağlayın:

```python
from asl_testing.bench import manual

manual.use(lambda soru: input(soru + " (e/h) ") == "e")

if not manual.ask("Soğutma fanı dönüyor mu?"):           # testte de sorabilirsiniz
    raise AssertionError("Fan dönmüyor")
```
:::

@@ variant | Variant | Cihazın farklı sürümlerini aynı testlerle koşun.

## Variant tablosu

Variant'lar arasındaki bütün farklar tek tabloda durur. Hangi variant'ın bağlı olduğunu istasyon söyler.

```python
from asl_testing import Variant

VARIANTS = {
    "A": Variant(signals="lib.icd.variant_a:SignalsA", values={"boot_time": 3.0, "temp_max": 85}),
    "B": Variant(signals="lib.icd.variant_b:SignalsB", values={"boot_time": 5.0, "temp_max": 70},
                 dut="lib.project.dut:DutB", rules="lib.project.rules:rules_b"),
    "C": Variant(base="A", values={"temp_max": 95}),     # A gibi, yalnızca bir sınır farklı
}
```

```toml
# stations/lab_b.toml, ilk [bölüm]den önce
variant = "B"
```

:: signals :: Variant'ın mesajları, ortak adlarla.
:: values :: Sınırlar, süreler. Testte `bench.values.temp_max`. Her variant'ta aynı adlar bulunmalıdır.
:: dut, rules :: Yalnızca bu variant'ın DUT sınıfı ve kuralları.
:: base :: Başka bir variant'tan başlar; yalnızca yazılan değişir.

Bench'e `Bench(STATION, Channels, PROJECTS, variants=VARIANTS)` ile, unittest'te `BenchTestCase.variants` ile, arayüze `[tool.asl] variants = "lib.project.variants:VARIANTS"` ile verilir. `asl-ui new ... --variant A --variant B` bunların hepsini kurar.

## Ortak sinyal adları

Testler mesaj yerine ortak ad kullanır. Her variant kendi mesajlarını bu adlara bağlar.

```python
from asl_testing import Convert, RxGroup, Signals, TxGroup

class Status(RxGroup):                                   # lib/icd/signals.py: testlerin gördüğü adlar
    mode: int
    temp: float
    serial: int

class Command(TxGroup):
    mode_req: int

class DeviceSignals(Signals):
    status: Status
    command: Command

class SignalsA(DeviceSignals):                           # lib/icd/variant_a: alan adları aynı
    def build(self):
        self.status = Status(status_a(DEV, TEST, 0x50))
        self.command = Command(command_a(TEST, DEV, 0x51))

class SignalsB(DeviceSignals):                           # lib/icd/variant_b: iki mesaj, başka ad ve ölçek
    def build(self):
        self.status = Status(status_b(DEV, TEST, 0x60), health_b(DEV, TEST, 0x61),
                             names={"mode": "op_state",
                                    "temp": Convert("temp_raw", read=lambda v: v / 10,
                                                    write=lambda v: round(v * 10))},
                             missing=["serial"])         # bu variant'ta yok
        self.command = Command(command_b(TEST, DEV, 0x62))
```

Mesaj nesnelerini `build()` içinde oluşturun, dosyanın en üstünde değil. Yanlış ya da eksik adlar Bench açılırken tek hatada yazılır.

## Variant'tan bağımsız test

:: signals.status.mode :: Son gelen değer.
:: signals.status.wait(mode=4, timeout=1.0, after=mark) :: Koşul sağlanınca kayıt, süre dolarsa `None`.
:: signals.status.history.first(mode=1, after=mark) :: Mode ilk ne zaman 1 oldu.
:: signals.status.history.changes("mode", after=mark) :: Mode'un aldığı değerler, sırayla.
:: signals.command.send(mode_req=4) :: Komutun bütün mesajlarını gönderir. Değerler test sonunda geri döner.
:: signals.command.start(mode_req=1) / stop() :: Periyodik gönderim.

```python
def test_mode_degisimi(bench, signals):                  # her variant'ta aynı
    mark = bench.mark()
    signals.command.send(mode_req=4)
    kayit = signals.status.wait(mode=4, timeout=1.0, after=mark)
    verify_true(kayit is not None, "Mode 4")
    verify_less(kayit.snapshot().temp, bench.values.temp_max, "Sıcaklık")
```

DUT, node ve kurallar da ortak adı alır: `heartbeat = "status"`, `@on("status.mode")`, `Range("status", "mode", 0, 7)`.

::: ornek Yalnızca bazı variant'larda koşan test
```python
from asl_testing import variant

@variant(has="status.serial")                            # bu sinyali olan variant'larda
def test_seri_no(signals):
    verify_equal(signals.status.serial, 123, "Seri no")

@variant("A", "C")                                       # adıyla
def test_eski_arayuz(bench): ...
```

Diğer variant'larda test SKIPPED olur, ön koşulu ve olayı da çalışmaz.
:::

::: ornek Bütün variant'ları koşmak
Her istasyon ayrı bir koşudur:

```bash
ASL_STATION=stations/sim_a.toml pytest
ASL_STATION=stations/sim_b.toml pytest
```

Tam örnek depodaki `projects/variant_example` klasöründedir. Variant yapısı simülasyonda denendi, gerçek cihazda henüz denenmedi.
:::

@@ kosul | Ön koşul ve olay | Cihazı hazırlayın; power cycle gibi bir olayı bir kez yapıp testleri kayıttan koşun.

## Hangisini kullanmalı

| | `@precondition` | `@after_event` |
|---|---|---|
| Ne zaman çalışır | Her testten önce | Sınıfın başında bir kez |
| Test neye bakar | Canlı cihaza | Olayın kaydına |
| Örnek | Her test OPERATIONAL başlasın | Bir açılışı on testle incele |
| Sağlanamazsa | Testler ERROR, yeniden denenmez | Sınıfın testleri ERROR |

## Ön koşul

:: @precondition_def("ad") :: Hazırlık fonksiyonunu tanımlar. `bench` alır.
:: @precondition("ad") :: Teste ya da sınıfa bağlar.

```python
@precondition_def("operational")
def operational(bench):
    bench.dut.ensure("OPERATIONAL")

@precondition_def("off")
def off(bench):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)
```

Tanımların bulunduğu modülü fixture dosyasında import edin (`import lib.project.conditions`); yoksa ad tanınmaz.

```python run
from asl_testing import precondition, verify_equal

@precondition("operational")
class TestCanli:
    def test_ibit(self, bench):
        bench.dut.request("IBIT", timeout=1.0)

    def test_yine_operational(self, bench):              # önceki test IBIT'te bıraksa da
        verify_equal(bench.dut.state, "OPERATIONAL", "Başlangıç durumu")
```

## Olay

:: @event_def("ad", requires, until, timeout=5.0, extra=0.0, messages=None) :: Olayı tanımlar. Gövde yalnızca tetiği yazar.
:: @after_event("ad") :: Sınıfa bağlar. Olay sınıf başında bir kez olur.
:: bench.event_record("ad") :: Olayın kaydı.

| Ayar | Anlamı |
|---|---|
| `requires` | Önce sağlanacak ön koşul |
| `until` | Bitiş: DUT durumunun adı ya da `lambda bench: ...` |
| `timeout` | Bitişin en geç geleceği süre. Geçerse sınıfın testleri ERROR olur. |
| `extra` | Bitişten sonra kayda eklenecek süre |
| `messages` | Saklanacak mesajlar ya da sinyal adları (`["status"]`). Yazılmazsa hepsi. |

Kaydın içindekiler:

:: rec.duration :: Tetikten bitişe kadar geçen saniye.
:: rec.states :: `(zaman, önceki, yeni)` durum geçişleri.
:: rec.history(msg) :: Olay sırasında gelen paketler: `first`, `last`, `all`, `since`.
:: rec.history(signals.status) :: Variant'lı projede ortak adla: `first(mode=1)`, `where(mode=1)`, `changes("mode")`. Her variant'ta aynı satır.
:: rec.sent(msg) :: Olay sırasında gönderilenler.
:: rec.start_time, rec.end_time :: Tetik ve bitiş zamanı.

Kayıt olay bitince kopyalanır, sonraki trafikten etkilenmez.

## Power cycle, OPERATIONAL, sonra kayıttan testler

Cihaz bir kez kapatılıp açılır, OPERATIONAL olması beklenir. Sonra istediğiniz kadar test aynı açılışın kaydına bakar.

**1. Olayı tanımlayın.** Örnek projede hazır: `projects/example_project/conditions.py`. Yeni projede `lib/project/conditions.py`.

```python
@precondition_def("off")
def off(bench):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)                     # gerçekten kapansın

@event_def("powerup", requires="off", until="OPERATIONAL", timeout=3.0, extra=0.1)
def powerup(bench):
    bench.dut.power_on()                                 # yalnızca tetik
```

**2. Testleri sınıfta toplayın.** Testler beklemez, kayda bakar.

```python run
from asl_testing import after_event, verify_equal, verify_less
from projects.example_project.dut import STATUS

@after_event("powerup")
class TestAcilis:
    def test_sure(self, bench):
        rec = bench.event_record("powerup")
        verify_less(rec.duration, 2.0, "Açılış süresi (s)")

    def test_durum_sirasi(self, bench):
        rec = bench.event_record("powerup")
        durumlar = [yeni for _, _, yeni in rec.states]
        verify_equal(durumlar, ["BOOTING", "PBIT", "OPERATIONAL"], "Durum sırası")

    def test_ilk_mesaj(self, bench):
        rec = bench.event_record("powerup")
        verify_equal(rec.history(STATUS).first().snapshot().comut[0], 0, "İlk mod BOOTING")

    def test_ilk_mesaj_suresi(self, bench):
        rec = bench.event_record("powerup")
        verify_less(rec.history(STATUS).first().host_time - rec.start_time, 0.5, "İlk mesaja kadar (s)")
```

**3. Koşturun.** `pytest -k TestAcilis`. Dört test için güç bir kez kesilir. Yalnızca bir testi seçseniz de olay önce yapılır.

::: ornek Aynı sınıfta hem kayda hem canlı cihaza bakmak
Olay bitince cihaz OPERATIONAL kalır. Sınıfa ön koşul da eklerseniz canlı testler güvenle çalışır. Kayıt değişmez.

```python run
from asl_testing import after_event, precondition, verify_equal
from projects.example_project.dut import STATUS

@after_event("powerup")
@precondition("operational")
class TestAcilisVeSonrasi:
    def test_once_canli(self, bench):
        bench.dut.request("IBIT", timeout=1.0)

    def test_sonra_kayit(self, bench):
        ilk = bench.event_record("powerup").history(STATUS).first()
        verify_equal(ilk.snapshot().comut[0], 0, "Kayıttaki ilk mod")
```
:::

::: ornek Açılışta bir periyodu kayıttan doğrulamak
```python run
from asl_testing import after_event, soft_verify_less, verify_greater
from projects.example_project.dut import STATUS

@after_event("powerup")
class TestAcilisPeriyodu:
    def test_durum_araligi(self, bench):
        paketler = bench.event_record("powerup").history(STATUS).all()
        verify_greater(len(paketler), 3, "Paket sayısı")
        for once, sonra in zip(paketler, paketler[1:]):
            soft_verify_less(sonra.host_time - once.host_time, 0.15, "İki durum arası (s)")
```
:::

::: ornek Komutla başlayan olay: IBIT
`until` bir fonksiyon olabilir. Burada IBIT'e girilip çıkılması beklenir.

```python
@event_def("ibit", requires="operational", timeout=2.0, messages=[STATUS],
           until=lambda bench: bench.dut.state == "OPERATIONAL"
           and any(yeni == "IBIT" for _, _, yeni in bench.dut.history[-3:]))
def ibit(bench):
    bench.dut.go_IBIT()
```

```python run
from asl_testing import after_event, verify_less, verify_true
from projects.example_project.dut import STATUS
from projects.example_project.messages import comut

IBIT_KOMUTU = comut(0x0001, 0x0002, 0x51)

@after_event("ibit")
class TestIbitKaydi:
    def test_komuttan_sonra(self, bench):
        rec = bench.event_record("ibit")
        komut = rec.sent(IBIT_KOMUTU).last()
        durum = next(k for k in rec.history(STATUS).all() if k.snapshot().comut[0] == 3)
        verify_true(durum.seq > komut.seq, "IBIT durumu komuttan sonra")
        verify_less(durum.host_time - komut.host_time, 0.2, "Cevap süresi (s)")
```
:::

::: ornek unittest ile aynı yapı
```python
@after_event("powerup")
class AcilisTest(ProjeTest):                             # BenchTestCase'ten türeyen proje sınıfı
    def test_sure(self):
        verify_less(self.bench.event_record("powerup").duration, 2.0, "Açılış süresi (s)")
```
:::

@@ kayit | Kayıt ve izleme | Koşu dosyaları, kayıttan oynatma ve canlı izleme sayfası.

## Koşu dosyaları

`log_dir` verilince her koşu kendi klasörünü açar: `<log_dir>/<tarih_saat>_<istasyon>/`.

| Dosya | İçinde |
|---|---|
| `traffic.csv` | Her RX / TX paketi ve test, sınıf, olay sınırları |
| `errors.log` | Zaman aşımları, bozuk ve tanınmayan paketler, hat hataları, kural ihlalleri (`RULE`) |
| `spec.csv` | Test kimlikleri ve sonuçları |
| `results.jsonl` | Test başına bir satır: adımlar, doğrulamalar, ihlaller, log. [Rapor](#kayit/rapor-ve-doors) buradan üretilir |
| `report.html` | Okunur rapor; `asl-report` yazar |

`traffic.csv` sütunları: `host_time, uts_time, direction, channel, message, signature, length, data, note`. `direction` değeri `RX`, `TX`, `TX-FAULT` (bilerek bozulan paket, hatanın adı `note`'ta), `RX-INVALID`, `RX-UNKNOWN` ya da `TEST_BEGIN` gibi bir sınırdır.

::: ornek Kayıttan bir testin paketlerini okumak
```python
import csv

def testin_paketleri(yol, test_adi):
    icinde = False
    with open(yol, newline="", encoding="utf-8") as dosya:
        for satir in csv.DictReader(dosya):
            if satir["direction"] == "TEST_BEGIN":
                icinde = satir["message"].endswith(test_adi)
            elif satir["direction"] == "TEST_END":
                icinde = False
            elif icinde and satir["direction"] in ("RX", "TX", "TX-FAULT"):
                yield satir["host_time"], satir["direction"], satir["message"], bytes.fromhex(satir["data"])
```
:::

::: ornek Kayda kendi işaretinizi koymak
```python run
def test_isaretli(bench):
    bench.marker("NOTE", "yük bağlandı")                 # traffic.csv'ye bir satır
```
:::

## Rapor ve DOORS

Adımlar, beklenen sonuçlar ve gereksinimler test dosyasından, sonuçlar koşudan okunur.

:: asl-report :: Son koşunun raporu: `report.html`, `test_report.docx`, `doors/*.csv`.
:: asl-report logs/<koşu> :: Seçtiğiniz koşu.
:: asl-report --procedure :: Koşu gerekmez: `test_procedure.docx` ve `doors/test_cases.csv`.

`pyproject.toml` içinde `[tool.asl] report = true` yazarsanız `report.html` her pytest koşusunun sonunda kendiliğinden oluşur.

| Dosya | İçinde |
|---|---|
| `doors/test_cases.csv` | Test durumu ve adım başına satır: metin, beklenen sonuç, gereksinim |
| `doors/test_results.csv` | Aynı anahtarlarla PASS, FAIL ya da NOT RUN, gerçekleşen değer |
| `doors/trace.csv` | Gereksinim ve test durumu |

Anahtar `@spec` içindeki `id` değeridir (`TC-101`, adımı `TC-101.S1`). DOORS'taki satır bununla bulunur, bu yüzden sonradan değiştirmeyin. ERROR ve SKIPPED testler NOT RUN olur, nedeni açıklamada yazar.

::: ornek Testi adımlara bölmek
`step` ve `soft_step` projenizin kendi araçlarıdır (örneğin pytest-reporter-html), altyapıda yoktur. Adımın metni raporda ve DOORS'ta test adımı, içindeki doğrulamalar beklenen sonuç olur.

```python
@spec(id="TC-103", requirements=["SRS-104"], description="Kimlik cevabı")
def test_kimlik(bench, step, soft_step):
    with step("Kimlik isteğini gönder"):                 # TC-103.S1
        mark = bench.mark()
        bench.comm.send(istek)
        verify_wait(cevap, mode=1, timeout=1.0, after=mark, name="Kimlik cevabı")
    with soft_step("Alanları denetle"):                  # TC-103.S2
        verify_equal(cevap.serial, 40, "Seri no")
```

Elle yazılmış bir `step` için girişte `log.step_begin("metin")`, çıkışta `log.step_end(hata)` çağırın. Çalışan örnek: `examples/report_demo`.
:::

::: not
CSV dosyaları gerçek DOORS'a henüz aktarılarak denenmedi. İlk aktarımı boş bir modülde yapın.
:::

## Kaydı yeniden oynatma

Kaydedilmiş bir koşunun gelen paketleri aynı testlere verilir. Cihaz olmadan bir hatayı incelemek ya da testi düzeltmek için kullanın.

```toml
# stations/replay_hata.toml
[interfaces]
"rs422.p0"    = { via = "replay" }
"ethernet.p1" = { via = "replay", recorded = "ethernet.p9" }     # kayıtta kanalın adı farklıysa

[replay]
file  = "records/2026-12-18_08-00-18_lab1/traffic.csv"           # istasyon klasörüne göre
speed = 1.0                                                       # 2.0 iki kat hızlı, 0 beklemeden
```

- Her test başlarken kaydın aynı adlı testinin paketleri, kayıttaki aralıklarla oynatılır.
- Testin gönderdikleri hiçbir yere gitmez, yalnızca loga yazılır.
- Testler arasında bir şey oynatılmaz. Ön koşul ve `@after_event` olayı test başlamadan yapılır, bu yüzden cihazın hazır olmasını bekleyen testler `replay` ile ERROR olur.

::: ornek Masadaki hatayı kendi bilgisayarınızda yinelemek
1. Masadaki koşunun klasörünü `stations/records/` altına kopyalayın.
2. Yukarıdaki istasyonu yazın, `file` yolunu değiştirin.
3. `ASL_STATION=stations/replay_hata.toml` ile yalnızca o testi koşturun.
:::

## Canlı izleme sayfası

:: MonitorService(comm, projects, port=8050) :: Mesaj alanlarını tarayıcıda grafikle gösterir. `start()` ve `stop()`.

```python
from asl_testing.services.monitor import MonitorService

with Bench("stations/sim.toml", MyChannels, [ProjectBase]) as bench:
    monitor = MonitorService(bench.comm, [ProjectBase])
    monitor.start()
    print(monitor.url)                                   # http://127.0.0.1:8050
    bench.dut.ensure()
    input("Bitirmek için Enter")
    monitor.stop()
```

::: ornek Eski bir kaydı sayfada açmak
```bash
python -m asl_testing.services.monitor projects.example_project.header:ProjectBase projects.example_project.messages
```

Sayfada File menüsünden Import CSV ile `traffic.csv` dosyasını seçin.
:::

@@ sorun | Sorun giderme | Sık görülen hatalar ve ilk bakılacak yer.

## Sonuçlar ne anlatır

| Sonuç | Neden |
|---|---|
| FAILED | `verify_*`, `soft_verify_*` ya da `fail` seviyeli kural tutmadı |
| ERROR | Hazırlık olmadı (`DutNotReady`, ön koşul, olay) ya da hat hatası |

## Sık görülen durumlar

| Belirti | Bakılacak yer |
|---|---|
| Mesaj geliyor ama `wait_new` 0 dönüyor | Kanal ve signature alanları. Trafikte paket `RX-UNKNOWN` ise hiçbir mesajla eşleşmemiştir. |
| Paket `RX-INVALID` | Checksum, uzunluk ya da bayt sırası (`endian`). |
| `Conflict: ... have the same channel and signature` | Aynı kanalda aynı signature'lı iki RX sınıfı var. Signature alanlarını ayırın. |
| `has no periodic TX timing` | `comm.start` için mesajı `tx=Timing(periyot)` ile oluşturun. |
| Ön koşul ya da olay adı tanınmıyor | Tanım modülü fixture dosyasında import edilmemiş. |
| Yumuşak hata var ama test PASSED | pytest eklentisi açık değil: `-p asl_testing.testing.pytest_plugin`. |
| `LookupError` ile node yok | İstasyonda `[nodes]` satırı eksik ya da bu test yalnızca simülasyon için. |
| Test tek başına geçiyor, birlikte kalıyor | Güç ve DUT durumu test sonunda geri alınmaz. Sınıfa `@precondition` ekleyin. |
| Geçmişte önceki testin paketleri var | `rx_history.since(bench.test_mark)` kullanın. |
| Geçmişin başı eksik | Mesajı daha büyük `history=` ile oluşturun. |

::: ornek Hiçbir mesajla eşleşmeyen paketlere bakmak
```python
for paket in bench.comm.unknown:
    print(paket)
```
:::

::: ornek Hattaki ham baytları görmek
```python run
from asl_testing import Direction, WireReceived, WireSent, verify_greater
from projects.example_project.messages import comut

def test_ham_baytlar(bench):
    satirlar = []
    bench.comm.subscribe(WireSent, lambda o: satirlar.append("TX " + o.wire.hex(" ")))
    bench.comm.subscribe(WireReceived, lambda o: satirlar.append("RX " + o.wire.hex(" ")))
    cevap = comut(0x0002, 0x0001, 0x20)
    cevap.has_new()
    bench.comm.send(comut(0x0001, 0x0002, 0x21, direction=Direction.TX))
    bench.comm.wait_new(cevap, timeout=1.0)
    verify_greater(len(satirlar), 0, "Hat satırı")
```
:::
