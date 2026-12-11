# Mesaj yapıları

Mesaj = ctypes yapısı (`BaseMessageStructure`). Proje bir taban sınıf (ortak başlık) yazar, her mesaj ondan türer.
Her şey `from asl_testing import ...` ile alınır. Örnek: `examples/bench_project/dev/`.

## Dosya düzeni (proje)

```
dev/settings.py    ENDIAN = "big" | "little", adresler (HOST, DUT ...)
dev/types.py       özel alanlar: uzunluk, sayaç, CRC
dev/channels.py    kanallar (02_kanallar_ve_istasyon.md)
dev/project.py     taban sınıf: ortak başlık, imza, varsayılan kanal / yön
dev/messages.py    mesajlar
```

## Taban sınıf

`class P(BaseMessageStructure, endian=ENDIAN)`: ortak başlık; alt sınıflar endian'ı miras alır.
```python
class DevProject(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [("sourceId", c_uint16), ("destinationId", c_uint16), ("messageId", c_uint16),
                ("messageLength", Length16), ("messageCounter", Counter8)]
    _signature = Signature("messageId")      # gelen paket bu alan(lar)la tanınır
    _channel = DevChannels.CTRL              # varsayılan kanal
    _direction = Direction.RX                # varsayılan yön
```

## Mesaj

Alt sınıf yalnızca gövdesini ekler; CRC her zaman son alan.
```python
class ctrl_status(DevProject):
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("crc", Crc16)]
    _defaults = {"messageId": 0x0102}        # oluştururken yazılan değerler
    _history = 256                           # RX geçmişi kapasitesi (varsayılan 64)
```

Sınıf ayarları: `_channel`, `_direction`, `_timing` (`Timing`), `_signature`, `_defaults`, `_history`.
Nesne ayarları (oluştururken): `channel=`, `direction=`, `rx=Timing(..)`, `tx=Timing(..)`, `history=`, alan değerleri.
```python
cmd = ctrl_command(command=1)                                   # TX, tek seferlik
hb  = clock_tick(tx=Timing(0.05))                               # periyodik TX, 50 ms
st  = ctrl_status(rx=Timing(0.1, tolerance=3))                  # periyodik RX: 0,3 s gelmezse RxTimeout
```

## Alan tipleri

| Tip | Amaç |
|---|---|
| `c_uint8/16/32`, diziler (`c_uint16 * 8`), bit alanları | Düz alan |
| `LengthType` | Paketin tamamının boyu; `pack()` hesaplar, RX'te denetlenir |
| `CounterType` | Her `pack()`'te artar; `on_set` ile sarma (`v % 256`) |
| `ChecksumType` | Son alan; `compute(data)` yazılır, `pack()` hesaplar, RX'te denetlenir |
| `AsciiType` | Metin alanı (`.val` str) |
| `FieldType` | Kendi tipin: kancalar `on_init`, `on_send`, `on_receive(msg, raw) -> bool`, `after_send` |

```python
class Crc16(ChecksumType, endian=ENDIAN):
    _fields_ = [("value", c_uint16)]
    def compute(self, data: bytes) -> int: ...
```
- Özel tipte `endian=ENDIAN` unutulursa mesaj tanımlanırken `TypeError` verir.
- Özel tip sayıyla karşılaştırılır: `s.messageCounter == 4`, `int(...)`, `.val`.
- Bir bit grubu tek tiple yazılır (hepsi `c_uint8` gibi); karışık tip yerleşimi Python sürümüne göre değişir.
- `after_send` deseni (tek seferlik istek biti): alan gönderimden sonra 0'a çeker. Periyodik mesajda biti
  `with msg.locked_update():` içinde yaz, yoksa kaybolabilir.

## 1553 mesajı

İlk üç alan `rt`, `subnet` (ya da `subaddress`), `wordCount`, hepsi `c_uint16`; alanlar 16 bit sınırında.
```python
class Bus1553(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [("rt", c_uint16), ("subnet", c_uint16), ("wordCount", c_uint16)]
    _signature = Signature("rt", "subnet")
```
Kanalın `byte_order`'ı projenin `ENDIAN`'ı ile aynı olmalı.

## Testte mesaj

| İmza | Amaç |
|---|---|
| `msg.<alan> = v` | Alan yaz (kilitsiz) |
| `with msg.locked_update():` | Birlikte gitmesi gereken alanları yaz |
| `msg.on_send(fn)` / `msg.on_receive(fn)` | Her gönderimde / alımda kanca |
| `msg.snapshot()` | Alanların tek kopyası (çok alanı birlikte okumak için) |
| `msg.pack()` / `wire_size()` | Gönderilecek baytlar / boy |
| `msg.has_new()` / `peek_new()` | Yeni paket sayısı (sıfırlar / sıfırlamaz) |
| `msg.has_sent()` / `peek_sent()` | Başarılı gönderim sayısı |
| `msg.rx_history.mark()` / `since(m)` / `between(a, b)` / `last()` / `wait_for(pred, after, timeout)` / `clear()` | Gelen paketlerin geçmişi (`MessageHistory`, kayıt `Record`: `snapshot()`, `host_time`, `timestamp`). Bench'le koşu boyunca kalır: `since(0)` = koşunun başı |
| `msg.rx_history.this_case()` / `case_mark()` | Yalnızca bu testin paketleri / bu testin başlangıç işareti (`14`) |
| `msg.initialize()` / `msg.validate(raw) -> bool` / `body_size()` / `wire_size()` | Varsayılanlara dön (uzunluk, checksum yeniden) / paketi denetle / boyutlar |
| `msg.rx_age`, `rx_timestamp`, `rx_host_time` | Son paketin zamanları (`host_time` = `time.time()` saati; `timestamp` = HttpCom saati) |
| `msg.tx_host_time`, `msg.signature_id`, `msg.rx_state` / `tx_state` | Son başarılı gönderimin zamanı / imza değeri / alma ve gönderme durum nesneleri |

| `comm` | Amaç |
|---|---|
| `send(msg) -> bool` | Bir kez gönder |
| `start(msg)` / `stop(msg)` / `start_all(ch)` / `stop_all(ch)` | Periyodik (bir periyottan fazla gecikirse tek telafi gönderimi, sonra takvim şimdiye hizalanır; eskisi gibi hepsini göndermek için `comm.tx.catch_up = True`) |
| `wait_new(msg, timeout) -> int` | Yeni paket bekle |
| `wait_sent(msg, timeout) -> int` | Gönderim bekle |
| `wait_for(msg, pred, timeout, after=mark) -> Record \| None` | Koşulu sağlayan paket |
| `subscribe(Olay, fn, where=msg)` / `on_receive(msg, fn)` / `unsubscribe(sub)` | Olaya abone ol / bırak |
| `receive(ch)` | Elle okuma (`manual=True` adaptör) |
| `unknown` | Eşleşmeyen paketler |

```python
mark = status.rx_history.mark()               # istekten ÖNCE
comm.send(req)
rec = comm.wait_for(status, lambda s: s.mode == 2, timeout=1.0, after=mark)
assert rec and rec.snapshot().pbit == 1
```

Olaylar: `MessageReceived`, `MessageSent`, `InvalidReceived`, `UnknownReceived`, `RxTimeout`, `RxRestored`,
`RxOverflow`, `LinkError`, `WireReceived`, `WireSent`. Handler olayı alır (`ev.message`, `ev.snapshot()`),
`where=` bir mesaj nesnesidir (sınıf değil), handler hatası yalnızca loga düşer. `subscribe` bir `Subscriber`
döndürür (`unsubscribe(sub)` için); mesajlı olayların tabanı `MessageEvent`. Olaylar `comm.bus`'tan (`EventBus`: `subscribe`,
`publish`, `flush(timeout)`) geçer; her abonenin kendi thread'i ve kuyruğu vardır.
`MessageReceived.extra`: paketin mesajdan sonra taşıdığı fazla bayt sayısı (paket kabul edilir, `ExtraBytes`
kuralı uyarır). `MessageSent.fault`: hata enjekte edildiyse adı.
`LinkError.operation`: `"send"`, `"poll"` ya da `"pack"` (mesajın `pack`'i / `on_send` / alan hook'u hata
verdi: o gönderim yapılmaz, kanalın TX thread'i ve öteki mesajlar devam eder; `LinkOk` kuralı testi ERROR yapar).

İki yönlü mesaj: `Direction.BOTH` yerine aynı sınıftan iki nesne (biri `direction=Direction.TX`, biri RX) ya da
iki sınıf; tek nesnede gelen paket gönderilecek değerlerin üstüne yazar.

## Hata enjeksiyonu (sağlamlık testi)

`msg.inject(Fault...)`: sonraki gönderim(ler) bilerek bozuk gider; nesnenin değerleri değişmez. Bozma
`pack()`'ten sonra, kanal başlığından önce yapılır (başlık doğru, mesaj bozuk). traffic.csv'de yön `TX-FAULT`.

| İmza | Amaç |
|---|---|
| `Fault.bad_checksum()` | CRC baytları ters |
| `Fault.bad_length(delta)` / `bad_length(value=)` | Uzunluk alanı yanlış |
| `Fault.resize(n)` | İlk n bayt gider (ya da sıfırla uzar) |
| `Fault.flip(bit)` / `Fault.corrupt(offset, value)` | Bit çevir / bayt değiştir (negatif offset sondan) |
| `Fault.extra(data)` / `Fault.raw(data)` | Sona bayt ekle / paket yerine bu baytlar |
| `times=n` / `times=None`, `a + b`, `msg.inject(None)` | n gönderim / kaldırılana kadar, birleştir, kaldır |

```python
cmd = ctrl_command(command=1)
cmd.inject(Fault.bad_checksum())               # yalnızca sonraki gönderim
comm.send(cmd)                                 # DUT bunu reddetmeli
```
Test bitince test mesajlarının hataları mesajlarla birlikte düşer.

## Simülasyon (sahte cihaz)

```python
wire = ch.framing.envelope.on_send(tx_msg.pack())
adapter.inject(ch, wire)                     # FakeHttpComAdapter: cihazdan geliyormuş gibi
path, interface, body = adapter.posted[-1]   # gönderilenler
```

Kaynak: `asl_testing/message/` (`fault.py` dahil), `docs/USAGE.md` 2–5, `examples/usage/test_usage_pytest.py` bölüm 1–2.
