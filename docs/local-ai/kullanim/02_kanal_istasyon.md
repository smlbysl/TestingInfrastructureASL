# Kanal, istasyon, adaptör

Kanal projenin, adaptör masanın (istasyonun) işidir. Kanal yalnızca addır; onu neyin taşıdığını istasyon dosyası söyler.

## Kanal

`Channel(name, framing=Framing(), byte_order="little")` → mantıksal arayüz. Ad serbest ("rs422.p0" yalnızca alışkanlık).
`byte_order` yalnızca MIL-STD-1553 kanalının 16 bit kelime sırası.

`ChannelSet` → projenin kanalları; aynı ad iki kez yazılırsa hata. `Channels.all()` hepsini verir.

```python
class Channels(ChannelSet):               # lib/project/channels.py
    CTRL = Channel("rs422.p0")
    DIAG = Channel("ethernet.p1", Framing(envelope=EthHeader()))
    BUS_A = Channel("mil1553.p1", byte_order="big")
```

## Framing

`Framing(splitter=Splitter(), envelope=Envelope())` → mesaj ile hat arasındaki baytlar.

- `Envelope.on_send(data) -> bytes`, `on_receive(wire) -> bytes | None`, `offset` (UTS filtresi için header boyu).
- `Splitter.split(data) -> list[bytes]` → okunan baytları paketlere böler (varsayılan: her okuma tek paket; UTS, UDP).
- `LengthSplitter(length_at=, length_size=2, endian="little", length_adds=0, sync=b"", max_length=4096, timeout=0.5)`
  → **`via = "serial"` kanalında gerekir**: bölünen mesajı birleştirir, yapışanları ayırır. `length_adds=0`: uzunluk
  alanı tüm paketi sayar. `length_at` hattaki ilk bayttan sayılır (envelope varsa onun başından).
- `StreamSplitter` → uzunluk alanı olmayan akış için taban: `length(buffer) -> int | None` yaz (`None`: bayt eksik).
- Bekleyen baytlar: `splitter.waiting`; `timeout` boyunca yeni bayt gelmezse `expired()` onları ayrı paket olarak verir
  (`UnknownReceived` / `InvalidReceived`), `reset()` adaptör açılırken çağrılır. Bir ayırıcı tek kanalındır.

```python
SER = Channel("rs422.p2", Framing(splitter=LengthSplitter(length_at=2, sync=b"\xA5\x5A", max_length=256)))
```

```python
class EthHeader(Envelope):
    SIZE = 8; offset = SIZE
    def on_send(self, data): return b"\x55\xAA" + struct.pack("<H", 8 + len(data)) + bytes(4) + data
    def on_receive(self, wire): return wire[8:] if wire[:2] == b"\x55\xAA" else None
```

## İstasyon dosyası (`stations/<ad>.toml`)

`[interfaces]` → kanal başına bir satır: `via` + o hattın ayarları. `[<via>]` → o via'nın adaptör ayarları.

```toml
[interfaces]
"rs422.p0"    = { via = "sim", protocol = "rs422", interface = 0 }
"ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"rs422.p2"    = { via = "serial", port = "COM5", baudrate = 115200 }

[sim]
poll_interval = 0.005

[power]               # isteğe bağlı: 09_guc.md
type = "sim"

[nodes]               # isteğe bağlı: 08_node_dut.md
device = "lib.project.nodes:DeviceNode"

[dut]                 # isteğe bağlı
class = "lib.project.dut:MyDut"
```

Cihazın variant'ı: ilk bölümden önce `variant = "B"` ([15_variant.md](15_variant.md)).

Hazır via'lar:

| via | Adaptör | Satır ayarları |
|---|---|---|
| `sim` | `FakeUtsAdapter` (bellekte UTS) | `protocol` (rs422 / ethernet / mil1553), `interface`, `config` |
| `httpcom` | `RealUtsAdapter` (gerçek UTS) | aynı; `[httpcom]` exe, ini, start, `[httpcom.client]` ([uts_adapter.md](../uts_adapter.md)) |
| `serial` | `SerialAdapter` (pyserial) | `port`, `baudrate`, `bytesize`, `parity`, `stopbits` |
| `udp` | `UdpAdapter` | `ip`, `port`, `local_port`, `local_ip` |
| `replay` | `ReplayAdapter` | `recorded` ([11_replay.md](11_replay.md)) |

Kendi adaptörün: istasyonda `[benim]` bölümü + `class = "modül:Sınıf"`, satırda `via = "benim"`. Kod değişmez.

Göreli yollar (ör. `[httpcom] exe`) istasyon klasörüne göredir. `stations/local.toml` repoya girmez.

`Station.load(path)` → dosyayı okur. `Station.from_dict(data, path)` → sözlükten.
`station.adapters(Channels) -> AdapterSet`, `station.power()`, `station.node_classes()`, `station.dut_class()`,
`Station.builder(via, name)` (bir via'nın kurucusu). `load("modül", "ad")` → `"modül:ad"` çözer.

```python
station = Station.load("stations/sim.toml")
comm = Comm(station.adapters(Channels), [ProjectBase])     # Bench'siz kullanım
```

## Adaptör

`Adapter(lines, manual=False, poll_interval=..., log=None)` → `lines = {Channel: {ayarlar}}`. Taban okumayı yapar
(kanal başına `Read-<kanal>` thread'i). Alt sınıf yalnızca `send(channel, wire)` ve `receive(channel) -> Polled` yazar;
`connect()` / `disconnect()` kancaları isteğe bağlı.

| İmza | Amaç |
|---|---|
| `channels()`, `line(channel)`, `reads(channel)`, `manual_for(channel)` | Bilgi |
| `open(sink)`, `close()` | Comm açar / kapatır |
| `flush()` | Bekleyen paketleri atar (açılışta) |
| `begin_test(name)`, `end_test(name)` | Test başı / sonu kancası (Replay kullanır) |
| `get_config(target)`, `set_config(target, **ayarlar)` | Hat ayarı (UTS); destek yoksa `AdapterError` |
| `get_filter(target)`, `set_filter(target, groups, kind="INCLUSIVE")`, `clear_filter(target)` | Filtre |
| `add_filter(msg)`, `remove_filter(msg)` | Mesajı filtreye ekle / çıkar |
| `host_clock` | Zaman host saatinde mi (UTS: hayır) |

`Received(data, timestamp)`, `Polled(received, overflow=False)` → `receive()` dönüşü.

`AdapterSet([adaptörler])` → birden fazla adaptör, Comm'a tek adaptör gibi. Ek: `adapter_of(target)`, `lines()`,
`manual()`, `mark_filters()` / `restore_filters()` (Bench test sonunda filtreleri geri yazar).

```python
bench.comm.adapter.add_filter(status)                        # test sonunda geri alınır
kind, groups = bench.comm.adapter.get_filter(Channels.CTRL)
bench.adapters.adapter_of(Channels.CTRL)                     # o kanalın adaptörü
```

### UTS adaptörleri

`UtsAdapter` (soyut: `post`, `get`, `read_config`, `write_config`, `read_filter`, `write_filter`) →
`protocol(channel)`, `interface(channel)`, `timeout_of(protocol)`, `answer(status, body)`.

`FakeUtsAdapter(lines, time_unit=1e-6, **ayarlar)` → bellekte UTS; `inject(channel, data, timestamp=None)` cihaz
gibi paket koyar, `overflow(channel)` taşma bildirir, `posted` gönderilenler.

```python
def device_sends(bench, msg):            # yalnızca sim: msg cihazdan gelmiş gibi
    ch = msg.channel
    bench.adapters.adapter_of(ch).inject(ch, ch.framing.envelope.on_send(msg.pack()))
```

`RealUtsAdapter` → gerçek UTS; doldurulacak kısımlar [uts_adapter.md](../uts_adapter.md).

### Hat adaptörleri

`LinkAdapter` → port başına bir kanal: alt sınıf `open_port(line)`, `read_port(port)`, `write_port(port, line, wire)`,
`close_port(port)` yazar. `SerialAdapter`, `UdpAdapter` bundan.
