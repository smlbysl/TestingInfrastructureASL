# Olaylar ve servisler

## Olaylar (`asl_testing.events`)

Comm her paket ve durum için bir olay yayınlar; kurallar, node'lar, servisler ve aboneler bunları dinler.

| Olay | Ne zaman | Alanlar |
|---|---|---|
| `MessageEvent` | Mesaj olaylarının tabanı | `message`, `raw`, `host_time`, `image`, `channel`, `snapshot()` |
| `MessageReceived` | Geçerli paket | + `timestamp`, `extra` (fazla bayt) |
| `MessageSent` | Gönderim | + `timestamp`, `seq`, `fault` (enjekte edilen hatanın adı), `rejected` (alıcı reddetmeli) |
| `InvalidReceived` | Mesaja eşlendi ama bozuk (boy, uzunluk, checksum) | + `timestamp` |
| `UnknownReceived` | Hiçbir mesaja eşlenmedi | `channel`, `raw`, `host_time`, `timestamp` |
| `RxTimeout` / `RxRestored` | Periyodik RX gecikti / yeniden geldi | `message`, `age` (RxTimeout), `host_time` |
| `RxOverflow` | Adaptörün alma tamponu taştı | `channel`, `host_time` |
| `LinkError` | Adaptör isteği başarısız | `channel`, `operation` ("send"/"poll"), `error`, `host_time` |
| `WireReceived`, `WireSent` | Hat düzeyi baytlar (envelope dahil) | `channel`, `wire`, ... |
| `DutStateChanged`, `DutStateTooLong` | DUT durumu ([08_node_dut.md](08_node_dut.md)) | |
| `BenchMarker` | Koşu sınırı (`RUN_BEGIN`, `TEST_END` ...) | `kind`, `name`, `host_time` |

```python
sub = bench.comm.subscribe(LinkError, lambda e: log.warning(f"link {e.operation}: {e.error}"))
bench.comm.subscribe(MessageReceived, handler, where=STATUS)     # where: nesne (sınıf değil)
```

Aboneler test sonunda kaldırılır. Handler'daki hata yalnızca log'a düşer.

`EventBus` (`bench.comm.bus`) → `subscribe(event_type, handler, where=None, name=None) -> Subscriber`,
`unsubscribe(sub)`, `subscribers()`, `publish(event)`, `close()`. `Subscriber` kendi thread'inde koşar
(`accepts(event)`, `run()`, `stop()`).

## Servisler

| Sınıf | Ne yapar |
|---|---|
| `CommLogger(comm, path)` | Her RX/TX paketini ve `BenchMarker` sınırlarını CSV'ye yazar (traffic.csv). Sütunlar: `host_time, uts_time, direction, channel, message, signature, length, data, note`. `close()` |
| `ErrorLog(comm, path)` | Hata olaylarını metin dosyasına yazar (errors.log). `close()` |
| `MonitorService(comm=None, projects=(), port=8050, host="127.0.0.1")` | Yerel sayfada değerleri zamana göre izler (canlı ya da CSV'den). `start()`, `stop()`, `listen()`, `unlisten()`, `state()`, `series(request)` |

Bench `log_dir` ile CommLogger ve ErrorLog'u kendisi açar; elle gerekmez.

## UTS protokolleri

`Rs422Protocol`, `EthernetProtocol`, `Mil1553Protocol` (`adapter/uts/protocols.py`, taban `Protocol(time_unit=1e-6)`)
→ satırdaki `protocol` değerinin UTS'ye nasıl gönderildiği. `Mil1553Protocol.to_list(channel, data)` /
`to_bytes(channel, values)` 16 bit kelimelere çevirir (kanalın `byte_order`'ı ile). Yeni protokol:
[eksikler L6](../eksikler/acik_noktalar.md).

## Alt düzey (alan tipleri, kanal)

`FieldType.offset_in(msg)`, `FieldType.from_raw(msg, raw)` → alanın paketteki yeri ve ham değeri (alan kancalarında).
`LengthType.min_length(msg)` → geçerli paketin en küçük boyu. `check_channels(channels)` → aynı ad iki kez mi
(ChannelSet ve adaptörler kullanır).
