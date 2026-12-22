# Mesajlar

Hiyerarşi: `BaseMessageStructure` → proje tabanı (`ProjectBase`: bayt sırası, header alanları, varsayılan kanal /
yön / zamanlama) → aile (`_signature`) → mesaj sınıfı (`_fields_`, sonda checksum). Yeni projede header
`lib/project/header.py`, mesaj sınıfları `lib/icd/messages.py`, nesneler `lib/icd/instances.py`.

## Proje tabanı ve aile

`class ProjectBase(BaseMessageStructure, endian=ENDIAN)` → header alanları ve varsayılanlar.

```python
class ProjectBase(BaseMessageStructure, endian=ENDIAN):     # ENDIAN: lib/project/settings.py
    _fields_ = [("sourceId", c_uint32), ("destinationId", c_uint32), ("messageId", c_uint32),
                ("messageLength", Length16), ("messageCounter", Counter8)]
    _channel = Channels.CTRL            # varsayılan kanal
    _direction = Direction.RX           # varsayılan yön
    _timing = Timing()                  # olay mesajı (period yok)

    def __init__(self, sourceid, destinationid, messageid, **kw):
        self.sourceId, self.destinationId, self.messageId = sourceid, destinationid, messageid
        super().__init__(**kw)
```

`Signature(*alanlar)` → gelen paketin hangi mesaj olduğunu header alanlarından bulur.

```python
class Family1(ProjectBase):
    _signature = Signature("destinationId", "messageId")

class Serial2(ProjectBase):
    _signature = None                   # kanalda tek RX mesajı: kanaldan bulunur
    _channel = Channels.SER2
```

Header'ı arayüzden düzenlemek: [13_proje_yapisi.md](13_proje_yapisi.md#header-düzenleyici).

## Mesaj sınıfı

`_fields_` → payload alanları, checksum en sonda. `_defaults` → ilk değerler (signature alanları buraya yazılmaz).

```python
class comut(Family1):
    _fields_ = [("comut", c_uint32 * 2), ("checksum", CRC16)]
    _defaults = {"comut": (0, 0)}
```

`_variable_size = True` + `body_size()` → değişken boy (TX boyu; RX boyu uzunluk alanından okunur).

```python
class diag_log(Family1):
    _fields_ = [("count", c_uint16), ("entries", c_uint32 * 16), ("checksum", CRC16)]
    _variable_size = True
    def body_size(self): return diag_log.entries.offset + self.count * 4
```

## Nesne

`Mesaj(header değerleri, channel=, direction=, rx=, tx=, history=, **alanlar)` → bir nesne; RX nesnesi kayıt
defterine girer, gelen paketler ona yazılır.

```python
status = comut(DEST, SRC, 0x20)                                     # RX (varsayılan yön)
cmd = comut(SRC, DEST, 0x21, direction=Direction.TX, comut=(5, 0))  # TX, alan değeriyle
beat = comut(DEST, SRC, 0x50, rx=Timing(0.05, tolerance=3))          # periyodik RX: 0.15 s gelmezse RxTimeout
```

Kayıt defteri: Bench açılırken kayıtlar silinmez (fixture'lar, örnek conftest ve `BenchTestCase` aynı);
`lib/icd/instances.py`'deki nesneler pytest'te de unittest'te de koşu boyunca kayıtlı kalır ve paket alır.
Testte yapılan nesne de koşu boyunca kayıtlı kalabilir; temiz kayıt isteyen `clear_registry()`'yi kendisi çağırır.

`Timing(period=None, tolerance=2.0)` → period None: olay mesajı; değilse periyodik (`is_periodic`).
`Direction.RX` / `TX` / `BOTH` → yön.

## Alan tipleri

| Tip | Ne yapar |
|---|---|
| `LengthType` | Gönderirken paket boyunu yazar, alırken boyu denetler |
| `CounterType` | Her gönderimde bir artar |
| `ChecksumType` | `compute(data)` ile gönderirken yazar, alırken denetler (bozuksa `InvalidReceived`) |
| `AsciiType` | `c_char` dizisini metin olarak okur / yazar |
| `FieldType` | Kendi tipin: bit alanları ve kancalar |

`class X(FieldType, endian=ENDIAN)` kancaları: `on_init(msg)`, `on_send(msg)`, `on_receive(msg, raw) -> bool`,
`after_send(msg)`, `on_set(v)`, `on_get(v)`.

```python
class CmdByte(FieldType, endian=ENDIAN):
    _fields_ = [("startReq", c_uint8, 1), ("mode", c_uint8, 3), ("reserved", c_uint8, 4)]
    def after_send(self, msg): self.startReq = 0         # bir kez gönderilir, sonra 0
```

## Alanlar `.val`'siz

Özel tipli alan düz alan gibi okunur, karşılaştırılır ve yazılır; `.val` gerekmez (Faz 10).

```python
status.messageCounter == 4            # karşılaştırma (< > <= >= == de)
status.messageCounter + 1             # aritmetik
cmd.messageCounter = 7                # atama .val'e yazar
print(status.messageCounter)          # değeri yazar
cmd.cmd.startReq = 1                  # bit alanları adla
```

## Mesaj yöntemleri

| İmza | Amaç |
|---|---|
| `has_new() -> int` | Son çağrıdan beri gelen geçerli paket sayısı; sayacı sıfırlar |
| `peek_new() -> int` | Aynısı, sıfırlamadan |
| `has_sent()`, `peek_sent()` | Başarılı gönderim sayısı |
| `snapshot()` | Tüm alanların tek adımda kopyası |
| `locked_update()` | Birlikte gitmesi gereken alanları kilit altında yaz (`with cmd.locked_update(): ...`) |
| `initialize()` | Varsayılanlara döner, uzunluk / checksum yeniden hesaplanır |
| `on_receive(fn)`, `on_send(fn)` | Geçerli paket sonrası / pack öncesi çağrılır (dekoratör olarak da) |
| `rx_timestamp`, `rx_host_time`, `rx_age` | Son paketin adaptör zamanı, host zamanı, yaşı |
| `channel`, `direction`, `signature_id`, `rx_state`, `tx_state` | Bilgi |
| `pack()`, `decode(raw, timestamp)`, `validate(raw)`, `wire_size()`, `body_size()` | Baytlar |
| `clear_registry()` (sınıf) | Kayıt defterini boşaltır (yeni koşu öncesi) |
| `families(channel)`, `lookup_signature(channel, raw)`, `lookup_channel(channel)` (sınıf) | Gelen paketin sahibini bulma (altyapı kullanır) |

```python
status.has_new()                                      # sayacı sıfırla
bench.comm.send(cmd)
verify_equal(bench.comm.wait_new(status, timeout=1.0), 1, "Answer count")
s = status.snapshot(); verify_equal(s.comut[0], 6, "Answer value")
```

## Hata enjeksiyonu (`msg.inject`)

`msg.inject(fault, times=1)` → sonraki gönderim(ler) bilerek bozuk gider; `send`, `start` ve node'un gönderimi aynı.
`times=3`: sonraki üç gönderim, `times=None`: kaldırılana kadar, `inject(None)`: kaldırır.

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

```python
cmd.inject(Fault.bad_checksum())
mark = bench.mark()
bench.comm.send(cmd)
verify_true(bench.comm.wait_for(answer, lambda s: True, timeout=0.3, after=mark) is None, "No answer to a bad packet")

cmd.inject(Fault.bad_length(+2) + Fault.good_checksum())       # birleşik, soldan sağa: yalnızca uzunluk yanlış
signals.command.inject(Fault.bad_checksum())                   # TxGroup: grubun bütün mesajları
signals.command.messages[0].inject(Fault.bad_checksum())       # yalnızca biri
```

- Yalnızca checksum'ı değil başka bir denetimi sınamak için sona `+ Fault.good_checksum()` ekle; yoksa cihaz paketi
  zaten checksum yüzünden reddeder.
- Mesaj nesnesinin değerleri değişmez, sayaç ilerler. Kanalın eklediği başlık (envelope) doğru kalır.
- Test (suite) sonunda kaldırılır. Başarısız gönderim (`LinkError`) hakkı harcamaz.
- Olmayacak hata (`checksum` alanı yok, paket o kadar uzun değil, mesaj TX değil) `inject` anında `ValueError`.
- Kayıt: traffic.csv'de yön `TX-FAULT`, `note` = `fault: bad_checksum`; report.html'de aynı satır. `MessageSent.fault`, `.rejected`.
- Sim'de node'un `@on(cmd, MessageSent)`'i, gerçek cihazın reddedeceği paketi görmez; kabul edilecekse bozuk değeri görür.
- Cihazdan bozuk paket **gelmesi** bu değildir: sim'de `adapter.inject(kanal, baytlar)` ve `expect_violation("crc")` ([06](06_kurallar.md)).
- Kendi türün: `Fault("ad", lambda msg, raw: raw[::-1])` (`apply(msg, raw)`'ı altyapı çağırır).

## Geçmiş (`rx_history`)

Her RX nesnesi aldığı paketleri tutar (`MessageHistory`); geçmiş koşu boyunca silinmez. Her kayıt (`Record`):
`seq` (genel sıra), `timestamp`, `host_time`, `image`, `snapshot()`.

| İmza | Amaç |
|---|---|
| `mark() -> int` | Şimdiki sıra; sonra `since(mark)` |
| `since(mark, until=None)` | İşaretten sonraki kayıtlar |
| `all()`, `first()`, `last()` | Tümü, ilki, sonuncusu |
| `wait_for(predicate, after, timeout)` | Koşulu sağlayan kaydı bekler |
| `clear()` | Boşaltır |
| `MessageHistory.frozen(records)` | Donmuş kopya (olay kayıtlarında) |
| `push(record)` | Altyapı yazar |

`next_seq()`, `current_seq()` → TX ve RX'in ortak sırası (`MessageSent.seq` de bundan).

```python
mark = status.rx_history.mark()
...
first_after = status.rx_history.since(mark)[0].snapshot()
since_test = status.rx_history.since(bench.test_mark)      # yalnızca bu testin paketleri
```

## Comm

`Comm(adapter, projects, poll_interval=0.01, logger=None)` → adaptörün üstündeki iletişim katmanı; Bench kurar
(`bench.comm`).

| İmza | Amaç |
|---|---|
| `send(msg) -> bool` | Bir kez gönder |
| `start(msg)`, `stop(msg)`, `start_all(channel=None)`, `stop_all(channel=None)` | Periyodik gönderim (`tx=Timing(...)`) |
| `wait_new(msg, timeout=1.0)` | Yeni paket gelene kadar bekler, sayıyı verir |
| `wait_for(msg, predicate, timeout=1.0, after=None)` | Koşulu sağlayan paket (Record) ya da None |
| `wait_sent(msg, timeout=1.0)` | Gönderilene kadar bekler |
| `on_receive(msg, handler)` | Her paket için `handler(event)` (abone) |
| `subscribe(event_type, handler, where=None)` | Olay aboneliği (`MessageReceived`, `LinkError`, ...) |
| `receive(channel)` | Elle okuma (`manual=True` adaptörde) |
| `unknown` | Tanınmayan paketler |
| `open()`, `close()` | Bench yapar |

```python
rec = bench.comm.wait_for(status, lambda s: s.comut[0] == 7, timeout=1.0, after=mark)
sub = bench.comm.subscribe(MessageReceived, lambda e: print(e.message), where=status)
```
