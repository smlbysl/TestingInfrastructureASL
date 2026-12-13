# Kanallar, framing ve istasyon dosyası

Kanal yalnızca mantıksal addır: `"<link>.<port>"`. Onu hangi sürücünün taşıdığını istasyon söyler.
Kanalda "protocol" kelimesi kullanılmaz (HttpCom'un protokolüyle karışır).

## Kanal

`Channel(name, framing=Framing())`: mantıksal arayüz; link = `rs232 | rs422 | rs485 | ethernet | mil1553`.
```python
class DevChannels(ChannelSet):
    CTRL = Channel("rs422.p1", Framing(stream=stream()))   # bayt akışı: paket sınırını splitter bulur
    DATA = Channel("ethernet.p1")                          # paket bütün gelir
    BUS  = Mil1553Channel("mil1553.1", byte_order=ENDIAN)  # 1553: kelime sırası projeyle aynı
```
- `ch.key` = `"rs422.p1"`, `ch.link`, `ch.interface` (port adındaki rakamlar: `p1` → 1).
- Eski yazım `Rs422Channel(0)` çalışır (`key = "rs422.0"`); `Rs232Channel`, `Rs485Channel`, `EthernetChannel` de.
- İstasyon dosyası kodda: `Station.load("lab1")` (`asl_testing.station.file`; `bench.station` açık bench'inki).
- `ChannelSet` aynı arayüzün iki kez tanımlanmasına hata verir.

## Framing

`Framing(splitter=Splitter(), envelope=Envelope(), stream=None)`: başlık ve paket bölme (`stream`: bayt akışı, adaptör uygular).

| İmza | Amaç |
|---|---|
| `Envelope.on_send(data) -> bytes` / `on_receive(wire) -> bytes \| None` / `offset` | Kanal başlığı ekle / çıkar (None: bu kanalın değil) |
| `LengthSplitter(length_at=, length_size=2, endian=, length_adds=0, sync=b"", max_length=)` | Uzunluk alanlı akış; alan tüm paketi sayar (`length_adds=0`) |
| `LengthSplitter.from_message(ProjectBase)` | Alanın yeri mesaj sınıfından |
| `FixedSplitter(size, sync=b"")` | Sabit boylu akış |
| `StreamSplitter.length(buffer)` | Kendi akış kuralın (0: daha bayt lazım, None: paket değil) |

```python
def stream():
    return LengthSplitter(length_at=6, length_size=2, endian=ENDIAN, max_length=256)
```
Splitter proje bazında yazılır (`dev/channels.py`). Atlanan baytlar bilinmeyen paket olarak görünür.

## İstasyon dosyası

`stations/<ad>.toml`: her arayüz tek satır `{ via, o hattın bütün ayarları }`.
```toml
project  = "dev.project:DevProject"       # isteğe bağlı; yoksa pyproject [tool.asl]
channels = "dev.channels:DevChannels"
bench    = "dev.benches:DevBench"         # dosyanın veremediğini ekleyen sınıf (DUT, düğüm, güç)
variant  = "A"                            # Signals'lı projede

[httpcom]
url = "http://127.0.0.1:8080"
ini = "C:/HttpCom/config/httpcom.ini"
ini_format = "dev.station_tools:DevIni"
start = "C:/HttpCom/HttpCom.exe"
stop  = "taskkill /IM HttpCom.exe /F"
client = "dev.station_tools:make_client"

[interfaces]
"rs422.p1"    = { via = "httpcom", com = "COM3", baudrate = 115200, config = { buffersize = 500 } }
"rs485.p2"    = { via = "serial", com = "COM6", baudrate = 9600 }          # Moxa / COM portu
"ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"ethernet.p2" = { via = "sim" }                                             # sahte HttpCom
```

| via | Ayarlar |
|---|---|
| `httpcom` | INI'ye gidenler (`com`, `baudrate`, `ip`, `port`, `local_port` ...), `config = {...}`, `interface = N` |
| `serial` | `com` ya da `serial` + `index` (Moxa seri no), `baudrate`, `bytesize`, `parity`, `stopbits` |
| `udp` | `ip`, `port`, `local_port`, `local_ip` |
| `sim` | `interface` |

- Bench açılırken dosya kanallarla karşılaştırılır; hatalar tek `StationError`'da (satırı olmayan kanal,
  kanalı olmayan satır, bilinmeyen anahtar, link'e uymayan via, aynı port iki satırda).
- Aynı protokolde iki hat aynı numaraya düşerse (`rs422.p1`, `rs485.p1`) birine `interface = N`.
- Yeni sürücü türü: aşağıdaki "Yeni adaptör ekleme" bölümü.
- Diğer bölümler: `[power]` (07 / güç), `[manual]` (`ask`, `confirm` = "modül:fn" ya da `auto = true`).

## Yeni adaptör ekleme (altyapıda başka dosya değişmez)

Kural: yeni bir adaptör türü, altyapının başka hiçbir dosyasına dokunmadan eklenir. İki yol var.

**1. Kütüphanenin içinde: tek dosya + `@via`.** `asl_testing/station/vias/` içindeki her dosya kendiliğinden
yüklenir (`serial.py`, `udp.py`, `httpcom.py`, `sim.py` böyle). Yeni tür bu klasöre yeni bir dosyadır:
```python
# asl_testing/station/vias/usbcard.py
from asl_testing.adapter.link import LinkAdapter
from asl_testing.station.via import via

@via("usbcard", keys=("device", "baudrate"), links=("rs422", "rs485"))
class UsbCardAdapter(LinkAdapter):          # kurucu: {Channel: o satırın ayarları}
    def port_key(self, settings): return settings["device"]
    def connect(self, settings): ...
    def read(self, conn): ...
    def write(self, conn, settings, wire): ...
```
```toml
"rs422.p3" = { via = "usbcard", device = "card0", baudrate = 115200 }
```

**2. Kütüphanenin dışında: istasyon dosyasında `"modül:Sınıf"`.** Hiçbir kayıt gerekmez; sınıf projede durur:
```toml
"rs422.p3" = { via = "dev.usbcard:UsbCardAdapter", device = "card0" }
```
Adaptörün adı via'nın yazıldığı haliyle: `bench.adapters_by_name["dev.usbcard:UsbCardAdapter"]`.

| Kancalar | `@via(...)` argümanı | `"modül:Sınıf"` sınıf niteliği | Ne zaman |
|---|---|---|---|
| Satırın alabildiği ayarlar | `keys=(...)` (`None`: hepsi) | `station_keys` | `check`: bilinmeyen anahtar |
| Taşıdığı link'ler | `links=(...)` (`None`: hepsi) | `station_links` | `check`: link uymazsa |
| Ek denetim | `check=fn(kanal, satır) -> [sorun]` | `check_line` | `check` |
| Tekil kaynak | `place=fn(kanal, satır)` | `line_place` | aynı yer iki satırda: hata |
| `asl station status` | `status=fn(kanal, satır) -> (ok, açıklama)` | `line_status` | status / check |
| `asl station apply` | `apply=fn(kanal, satır, log)` | `line_apply` | apply |

- Kurma: sınıfta `from_station(lines, station, bench)` varsa o, yoksa `Sınıf(lines)`; `lines` = `{Channel: ayarlar}`
  (`LinkAdapter` kurucusu tam bunu bekler). `@via` bir kurma fonksiyonunu da süsleyebilir:
  `@via("ad") def build(lines, station, bench) -> Adapter`; istasyonda `"modül:fonksiyon"` da olur.
- `@via` ile süslenmiş bir sınıf `"modül:Sınıf"` ile gösterilirse kaydındaki ayarlar kullanılır.
- Bilinmeyen ad ya da içe aktarılamayan `"modül:Sınıf"` `check`'te tek `StationError`'da listelenir.
- Sınır: yeni bir **link** türü (ör. CAN) için `Link` enum'una ad eklemek gerekir (`channel/channel.py`).

## Klasik yol (toml'suz)

`Bench.create_adapters() -> {ad: Adapter}`: adaptörler Python'da.
```python
class Lab2Bench(Bench):
    name = "lab2"
    projects = [DevProject]
    def create_adapters(self):
        return {"moxa": SerialAdapter({DevChannels.CTRL: SerialPort("COM5", baudrate=115200)}),
                "udp":  UdpAdapter({DevChannels.DATA: Udp(("0.0.0.0", 5001), ("192.168.1.50", 5000))})}
```
Birden fazla adaptör → `AdapterSet` (kanal → adaptör). `bench.adapter.adapter_of(ch)`,
`bench.adapters_by_name["serial"]`, `bench.adapter.routes`. `SerialPort.find(serial, index)` Moxa'yı seri
numarasından bulur. Akış kanalında (seri) yarım kalan paketin baytları adaptörde tutulur:
`adapter.pending(channel) -> int`.

## Alma filtresi (her adaptörde aynı)

HttpCom filtreyi donanıma yazar; seri / UDP yazılımda süzer. Grup = (hattaki bayt konumu, değer) listesi, hepsi
tutmalı (VE); filtre = gruplar, biri tutmalı (VEYA). Tür: `"INCLUSIVE"` (yalnızca tutan geçer), `"EXCLUSIVE"`
(tutan atılır), `"NONE"`.

| İmza | Amaç |
|---|---|
| `adapter.add_filter(msg)` / `remove_filter(msg)` | Mesajın imza baytlarını kanalın filtresine ekle / çıkar (son grup gidince filtre kalkar) |
| `adapter.set_filter(target, groups, kind="INCLUSIVE")` / `clear_filter(target)` | Bütün filtreyi yaz / kaldır (target: kanal ya da mesaj) |
| `adapter.get_filter(target) -> (kind, groups)` | Şu anki filtre |
| `signature_filter(msg, offset)`, `passes(kind, groups, wire)` | Grup üret / paket geçer mi (`asl_testing.adapter.filters`) |

```python
def test_only_status(comm, adapter):
    adapter.add_filter(status())        # ('INCLUSIVE', [[(4, 16), (5, 0), ...]]): başlık + imza baytları
    ...                                 # test bitince filtre testten önceki haline döner
```
Yeni adaptör filtre destekleyecekse `apply_filter(channel, kind, groups)` yazar (yoksa `AdapterError`).

## Seçim

| Ne | pytest | unittest |
|---|---|---|
| İstasyon | `--station=lab2` (ad ya da yol) | `ASL_STATION=lab2` |
| Klasik bench (adıyla, modülü `[tool.asl] benches`'te) | `--station=lab2` | `ASL_STATION=lab2` / `use_bench(Lab2Bench)` |
| Varsayılan | `[tool.asl] station = "sim"` | aynı |

Kaynak: `docs/DESIGN.md` Tasarım 11 (11.12), `examples/station_project/README.md`, `asl_testing/station/`.
