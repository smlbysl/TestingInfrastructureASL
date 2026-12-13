# Örnek proje: istasyon dosyası ve klasik Bench

Aynı proje ve aynı testler dört istasyonda koşar. Kanal yalnızca mantıksal addır (`"rs422.p1"`). Onu hangi
adaptörün taşıdığını ve hattın ayarlarını istasyon belirler. Bunun iki yolu var:

| Yol | Nerede | Seçim |
|---|---|---|
| İstasyon dosyası | `stations/<ad>.toml` | `pytest --station=lab2`, unittest'te `ASL_STATION=lab2` |
| Klasik Bench | `create_adapters()` yazan bir sınıf (`dev/benches.py`) | `pytest --station=classic-lab2`, unittest'te `use_bench(ClassicLab2Bench)` |

## Yapı

```
station_project/
├── pyproject.toml            [tool.asl]: project, channels, bench, station (varsayılanlar)
├── dev/
│   ├── channels.py           DevChannels: Channel("rs422.p1"), Channel("rs485.p1"), Channel("ethernet.p1"), ...
│   ├── project.py            mesajlar (her mesaj kanalını bilir)
│   ├── benches.py            DevBench (istasyonu genişletir: güç, operatör), ClassicLab2Bench (klasik yol)
│   └── station_tools.py      DevIni (HttpCom INI biçimi), make_client (laboratuvarın HttpClient'ı)
├── stations/
│   ├── lab1.toml             bütün arayüzler HttpCom'da (INI ayarları + config)
│   ├── lab2.toml             USB Moxa (seri) + UDP, HttpCom yok
│   ├── lab3.toml             karışık: seri hatlar HttpCom'da, izleme akışı UDP'de
│   ├── sim.toml              simülasyon (varsayılan)
│   └── local.toml.example    bu bilgisayara özel değerler (local.toml olarak kopyalanır, repoya girmez)
└── tests/
    ├── test_dev_pytest.py    pytest örneği
    ├── test_dev_unittest.py  unittest örneği
    └── test_station_tool.py  INI nasıl oluşur, config nasıl gider (gerçek HttpCom olmadan)
```

Kurulum: `pip install -e <asl_testing reposu>`. Kurmadan denemek için `PYTHONPATH=<repo>` verin. Bu durumda
`asl station` yerine `python -m asl_testing.station` yazın.

## 1. İstasyon dosyası

Her arayüz tek satırdır: kanalın adı, onu taşıyan (`via`) ve o hattın bütün ayarları.

```toml
# stations/lab2.toml
[interfaces]
"rs422.p1"    = { via = "serial", com = "COM5", baudrate = 115200 }                     # Moxa port 1
"rs485.p1"    = { via = "serial", com = "COM6", baudrate = 9600, parity = "E" }         # Moxa port 2
"ethernet.p1" = { via = "udp", ip = "192.168.1.50", port = 5000, local_port = 5001 }
"ethernet.p2" = { via = "udp", ip = "192.168.1.51", port = 5000, local_port = 5002 }

[psu]
address = "TCPIP::10.0.0.5"
```

| via | Ne | Ayarlar |
|---|---|---|
| `httpcom` | HttpCom servisi | INI'ye giden ayarlar (`com`, `baudrate`, `ip`, `port`, `local_port` ...), `config = {...}`, `interface = N` |
| `serial` | Bilgisayarın ya da USB Moxa'nın COM portu | `com`, ya da `serial` ile `index`; ayrıca `baudrate`, `bytesize`, `parity`, `stopbits` |
| `udp` | Bilgisayardan doğrudan Ethernet | `ip`, `port` (cihaz), `local_port`, `local_ip` |
| `sim` | HttpCom simülasyonu | `interface` |

`project`, `channels` ve `bench` her dosyada yazılabilir. Yazılmazlarsa `pyproject.toml` `[tool.asl]`
değerleri kullanılır. Proje kökü (`pyproject.toml` ya da `pytest.ini` olan klasör) `sys.path`'e eklenir.
İstasyon klasörü varsayılan olarak `<kök>/stations`'tır. `[tool.asl] stations = "..."` başka bir
klasör seçer. `--station` bir dosya yolu da alabilir.

Bench açılırken önce dosyayı projenin kanallarıyla karşılaştırır. Satırı olmayan kanal, kanalı olmayan satır,
yanlış ayar, link'e uymayan via ya da iki kez kullanılan port tek bir hatada listelenir. Sonra kısa bir
hazırlık kontrolü yapar: HttpCom çalışıyor mu, INI güncel mi. İstasyon hazır değilse test başlamaz ve şu
mesaj çıkar:

```
station lab1 is not ready: HttpCom service does not answer at http://127.0.0.1:8080
  run: asl station apply lab1
```

Bu kontrolü kapatmak için istasyon dosyasına (ya da `[tool.asl]`'e) `station_check = false` yazılır.

## 2. Klasik Bench

```python
class ClassicLab2Bench(Bench):
    name = "classic-lab2"
    projects = [DevProject]
    channels = DevChannels

    def create_adapters(self):
        return {
            "moxa": SerialAdapter({DevChannels.CONTROL: SerialPort("COM5", baudrate=115200),
                                   DevChannels.BUS: SerialPort("COM6", baudrate=9600)}),
            "udp": UdpAdapter({DevChannels.DIAG: Udp(("0.0.0.0", 5001), ("192.168.1.50", 5000)),
                               DevChannels.MONITOR: Udp(("0.0.0.0", 5002), ("192.168.1.51", 5000))}),
        }
```

İki yol birleşebilir. Bir bench sınıfı adaptörleri istasyon dosyasından alıp yalnızca dosyanın veremediğini
ekleyebilir. `DevBench` bunu yapar: `[psu]` varsa güç kaynağını kullanır, yoksa operatöre sorar.

## 3. asl station: istasyonu hazırlamak

```
asl station status lab1     her parça: OK / DIFF
asl station check  lab1     yalnızca farklar; hiçbir şey değiştirmez (fark varsa çıkış kodu 1)
asl station apply  lab1     istasyonu dosyaya getirir, sonra yeniden kontrol eder
```

Aynı işler Python'dan da yapılır: `from asl_testing.station import check, apply`, sonra `apply("lab1")`.

`apply` sırasıyla şunları yapar. Zaten doğru olan adımı atlar, bu yüzden tekrar çalıştırmak güvenlidir.

1. HttpCom çalışmıyorsa `[httpcom] start` ile başlatır ve `url` cevap verene kadar bekler (`ready_timeout`).
2. INI'yi dosyadaki `via = "httpcom"` satırlarından oluşturur. Dosyada fark varsa yazar ve servisi yeniden
   başlatır.
3. `config = {...}` değerlerini HttpCom'dan okur ve farklı olanları gönderir. Bunun için `[httpcom] client`
   gerekir.
4. Seri portları ve UDP portlarını açıp kapatır.

## 4. INI nasıl oluşur

asl_testing gerçek INI biçimini bilmez. Her HttpCom satırından tarafsız bir kayıt (`IniLine`) çıkarır: ad,
HttpCom protokolü, arayüz no, link ve satırın ayarları (`config` ve `interface` hariç). Bu kayıtları dosyanın
bölümlerine `IniFormat` çevirir. Projenin biçimi `dev/station_tools.py` içindeki `DevIni` sınıfıdır ve
`[httpcom] ini_format` ile verilir. `DevIni` uydurma bir biçimdir; gerçek INI için aynı metotları yazın:

| Metot | Görev |
|---|---|
| `sections(lines)` | Satırların INI'de istediği bölümler: `{"Serial1": {"Port": "COM3", ...}}` |
| `read(path)` | Dosyadaki bölümler |
| `write(path, sections)` | Dosyayı yazar |

Yalnızca istasyonun satırlarına ait bölümler karşılaştırılır ve yazılır. Dosyadaki diğer bölümler olduğu gibi
kalır. lab1 için oluşan INI şudur (`pytest -s tests/test_station_tool.py`):

```ini
[Serial1]                 ; "rs422.p1" = { via = "httpcom", com = "COM3", baudrate = 115200, ... }
Port = COM3
BaudRate = 115200
Mode = RS422

[Serial2]                 ; "rs485.p1" = { ..., interface = 2 }: aynı protokol, başka arayüz no
Port = COM4
BaudRate = 9600
Mode = RS485

[Ethernet1]               ; "ethernet.p1" = { via = "httpcom", ip = "192.168.1.50", port = 5000, local_port = 5001 }
RemoteIp = 192.168.1.50
RemotePort = 5000
LocalPort = 5001

[Ethernet2]
RemoteIp = 192.168.1.51
RemotePort = 5000
LocalPort = 5002
```

## 5. HttpCom config

Satırdaki `config = {...}` INI'ye girmez. Hattın protokolünün config sınıfıyla denetlenir: Ethernet için
`EthernetConfig`, seri hatlar için `Rs422Config`. Bilinmeyen bir anahtar istasyon hatası verir.

```toml
"rs422.p1" = { via = "httpcom", com = "COM3", baudrate = 115200, config = { buffersize = 500 } }

[interfaces."ethernet.p1"]            # uzun satır kendi tablosu olarak da yazılabilir
via = "httpcom"
ip = "192.168.1.50"
port = 5000
local_port = 5001
config = { interfaceType = "UDP", maxMessageSize = 1500, buffersize = 2000, timeoutAsMs = 10 }
```

Config iki yerde gider:

- **Test başlarken.** Bench, HttpCom adaptörünü `configs=` ile kurar ve adaptör açılırken config'i yazar
  (`Bench.create_httpcom`). Adaptör, `[httpcom] client` fonksiyonunun verdiği HttpClient'ı kullanır.
- **`asl station apply` ile.** Araç yalnızca dosyada yazılı anahtarları karşılaştırır ve farklı olanları
  gönderir.

HttpCom arayüz numarası, port adının rakamlarından gelir (`"rs422.p1"` için 1). Aynı protokolde iki hat aynı
numaraya düşerse (`rs422.p1` ve `rs485.p1`), satırlardan birine `interface = N` yazılır.

## 6. Güç kaynağı

Güç kaynağı modele bağlı değildir. Ortak bir arayüz (`Psu`) var ve her model tek bir dosyadır
(`asl_testing/psu/`). Model `[power] type` ile seçilir. İlk model CPX400DP'dir: iki çıkışı vardır, LAN (TCP 9221)
üzerinden bağlanır, USB / RS-232 ile de kullanılabilir.

```toml
[power]
type = "cpx400dp"
host = "10.0.0.5"                 # LAN; USB / RS-232: transport = "serial", com = "COM8"
switch = [1, 2]                   # bench.power.on() / off() bu çıkışları açar / kapatır
off_time = 2.0                    # bench.power.cycle() kapalı kalma süresi

[power.output.1]                  # bench açılırken yazılır
voltage = 28.0
current = 1.5
ovp = 32.0
```

| Ne | Nasıl |
|---|---|
| Aç / kapat / çevir | `bench.power.on()`, `off()`, `cycle()` |
| Testte değer değiştir | `bench.power.set(voltage=24.0, output=1)`, `bench.power.set(current=0.8)` (anahtarlanan bütün çıkışlar) |
| Ölç | `bench.power.measure(1)` → `{1: Reading(voltage, current)}` |
| Cihazın kendisi | `bench.power.psu.settings(2)`, `bench.power.psu.output(True, 2)` |

Test değerleri değiştirirse, test bitince değerler testin başındaki haline döner. Sınıf kapsamlı reset
kullanılıyorsa (`reset = "class"`), `setUpClass` içinde verilen değerler sınıfın testleri boyunca kalır.
Sonraki reset değerleri yeniden istasyon dosyasındaki haline getirir.

`asl station status` güç kaynağının cevap verip vermediğini ve değerlerin dosyadakiyle aynı olup olmadığını
gösterir. `apply` değerleri yazar, çıkışları açıp kapatmaz. `sim.toml` dosyasında `type = "sim"` vardır,
böylece aynı testler donanım olmadan da koşar.

Yeni bir model için `asl_testing/psu/<model>.py` dosyasına `@psu_type("<ad>")` ile bir `Psu` alt sınıfı yazılır.
Bu sınıfta `_set_voltage`, `_set_current`, `_output`, `_is_on`, `_measure_voltage`, `_measure_current` ve
`_settings` metotları gerekir.

CPX400DP sürücüsü cihazın kılavuzundaki komut setine göre yazıldı ve bir emülatörle test edildi.
**Gerçek cihazda henüz denenmedi.**

## 7. Testler

```
pytest                              sim ([tool.asl] station = "sim")
pytest --station=lab1               HttpCom
pytest --station=classic-lab2         klasik Bench
python -m unittest discover -s tests                     sim
ASL_STATION=lab2 python -m unittest discover -s tests    (Windows: set ASL_STATION=lab2)
```

Testler istasyonu bilmez. Bir mesaj kanalını bilir, kanalı taşıyan adaptörü istasyon seçer. Cihaz
simülasyonu gerektiren testler (`device` fixture'ı) gerçek istasyonda atlanır.
