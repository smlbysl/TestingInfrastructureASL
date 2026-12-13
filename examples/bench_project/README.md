# Örnek proje: beş istasyon, DUT, düğümler

Aynı proje ve aynı testler altı istasyonda koşar: beş laboratuvar istasyonu ve donanımsız `sim`. Bench üç
yoldan kurulabilir:

- istasyon dosyasıyla (`stations/*.toml`),
- Python'dan (`build_bench.py`),
- toml kullanmadan, tamamen elle (`dev/hand_benches.py`).

## Yapı

```
bench_project/
├── pyproject.toml           [tool.asl]: project, channels, bench, station = "sim"; pytest ayarları
├── build_bench.py           bench'i Python'dan kurma (içinde terminal komutları yorum olarak)
├── dev/                     projeye özgü her şey
│   ├── settings.py          bayt sırası, adresler (HOST, DUT, SENSOR, CLOCK)
│   ├── types.py             Length16, Counter8, Crc16
│   ├── channels.py          CTRL "rs422.p1", BUS "rs485.p2", DATA "ethernet.p1", MON "ethernet.p2"
│   ├── project.py           ortak başlık: sourceId, destinationId, messageId, messageLength, messageCounter
│   ├── messages.py          her hat için bir TX ve bir RX mesajı (sonda CRC)
│   ├── dut.py               DevDut: durum ctrl_status'tan, IBIT ctrl_command ile
│   ├── nodes.py             SensorNode (cevap veren), ClockNode (periyodik)
│   ├── sim_device.py        SimDut: donanım yokken DUT'un yerine konuşur
│   ├── benches.py           DevBench: istasyon dosyasına DUT, düğümler, simüle DUT ekler
│   ├── hand_benches.py      toml'suz bench'ler: HandSimBench, HandLabBench
│   ├── popups.py            operatör popup'ı (tkinter, yoksa konsol)
│   └── station_tools.py     HttpClient (make_client), HttpCom INI biçimi (LabIni)
├── stations/                istasyonlar (aşağıdaki tablo) + local.toml.example
└── tests/
    ├── test_pytest.py       pytest örnekleri
    └── test_unittest.py     unittest örnekleri
```

## İstasyonlar

| Dosya | Hatlar | Güç | Operatör |
|---|---|---|---|
| `httpcom_popup.toml` | dört hat da HttpCom | operatör açar / kapatır | popup |
| `httpcom_psu.toml` | dört hat da HttpCom | CPX400DP, LAN | popup |
| `link_popup.toml` | seri hatlar USB Moxa, Ethernet UDP | operatör | popup |
| `link_psu.toml` | seri hatlar USB Moxa, Ethernet UDP | CPX400DP, **seri port** | popup |
| `full.toml` | CTRL, DATA HttpCom; BUS Moxa; MON UDP | CPX400DP, LAN | popup |
| `sim.toml` | sahte HttpCom, simüle DUT | simüle | otomatik Evet |

Güç kaynağı olmayan istasyonda `bench.power.on()` operatöre popup açar: "Gücü AÇIN, sonra Tamam'a basın".
Popup fonksiyonları `[manual]` bölümünde verilir:

```toml
[manual]
ask = "dev.popups:ask"              # adım: Tamam
confirm = "dev.popups:confirm"      # soru: Evet / Hayır
# auto = true                       # donanımsız koşu: hep Tamam / Evet
```

## Güç kaynağını seri porttan bağlamak

Ayarlar `stations/link_psu.toml` dosyasındadır. CPX400DP'nin bütün arayüzleri (LAN, USB, RS-232) her zaman
açıktır, cihazda bir seçim yapılmaz.

**RS-232 (arka paneldeki 9 pinli dişi konnektör):**

- Hız 9600 baud'dur ve cihazda sabittir; değiştirilecek bir ayar yoktur. Hat 8 veri biti, parite yok, 1 stop
  bitidir ve XON/XOFF akış kontrolü kullanır.
- Kablo düz (1:1) erkek-dişi bir kablodur, null-modem kablosu kullanılmaz. En az 2, 3 ve 5 numaralı pinler bağlı
  olmalıdır.
- İstasyon dosyasındaki ayar:

  ```toml
  [power]
  type = "cpx400dp"
  transport = "serial"
  com = "COM8"                    # PC'deki COM portu (USB-RS232 çevirici ya da Moxa'nın RS-232 portu da olur)
  baudrate = 9600
  xonxoff = true
  ```

**USB:** Cihaz bilgisayarda sanal bir COM portu olarak görünür. Windows'un CDC sürücüsü yoksa cihazın CD'sindeki
`USB_ARM_VCP` .INF dosyası kurulur. COM numarası Aygıt Yöneticisi'nde görünür. USB'de baud ve diğer seri ayarlar
önemsizdir, bu yüzden yalnızca şu yazılır: `transport = "serial"`, `com = "COM9"`.

**LAN:** `host = "10.0.0.5"` yazılır, port 9221'dir. Cihaz önce DHCP'den, olmazsa Auto-IP'den adres alır.
Adresi öğrenmek için cihazın LXI keşif aracı ya da web sayfası kullanılır.

**Bağlantıyı denemek:** `asl station status link_psu` komutunu çalıştırın. Bağlantı çalışıyorsa
`OK  power: <cihaz kimliği> (serial COM8)` satırı görünür.

Gerilim ve akım değerleri istasyon dosyasında çıkış başına `[power.output.N]` altında yazılır ve bench açılırken
cihaza gönderilir. Testte `bench.power.set(voltage=24.0)` ile değiştirilebilir. Test bitince değerler eski
haline döner.

## Mesajlar

Her mesaj aynı başlıkla başlar ve CRC ile biter: `sourceId`, `destinationId`, `messageId`, `messageLength`,
`messageCounter`, gövde, `crc` (CRC-16/CCITT). Gelen paket `messageId` ile tanınır.

| Hat | TX (bench gönderir) | RX (bench alır) |
|---|---|---|
| CTRL `rs422.p1` | `ctrl_command` (command) | `ctrl_status` (mode, pbit, ibit) |
| BUS `rs485.p2` | `bus_reply` (sensör düğümü) | `bus_poll` (DUT sensöre sorar) |
| DATA `ethernet.p1` | `data_request` (item) | `data_report` (item, value) |
| MON `ethernet.p2` | `clock_tick` (saat düğümü, periyodik) | `clock_ack` (DUT onaylar) |

## DUT ve düğümler

- **`DevDut`** (`dev/dut.py`): `ctrl_status` periyodik olarak gelir ve heartbeat olarak kullanılır.
  `mode` alanı durumu verir: açılıyor, PBIT, çalışıyor, IBIT, arıza.
  - `dut.ensure(State.OPERATIONAL)`: gerekirse güç verir ve DUT'un çalışır duruma gelmesini bekler.
  - `dut.run_ibit()`: IBIT ister ve sonucu bekler.
  - `dut.power_cycle()`: gücü kapatıp yeniden açar.
- **`SensorNode`** (`"sensor"`): cevap veren bir düğümdür. DUT `bus_poll` ile sorar, düğüm `bus_reply` ile
  cevaplar. Test düğümün davranışını değiştirebilir: `bench.node("sensor").scenario = "no_answer"` ya da
  `"stuck"`, `readings = {...}`. Test bitince düğüm varsayılan davranışına döner.
- **`ClockNode`** (`"clock"`): periyodik bir düğümdür. `clock_tick` mesajını koşu boyunca, testler arasında da
  basar. Her gönderimde zaman bir artar (`on_send` callout'u). DUT'un gönderdiği `clock_ack` mesajlarını sayar.

## Bench'i kurmak

**1. İstasyon dosyasıyla:**

```
asl station check full           istasyon hazır mı
asl station apply full           hazırla: HttpCom, INI, config, güç değerleri
pytest --station=full
ASL_STATION=full python -m unittest discover -s tests       (Windows: set ASL_STATION=full)
```

**2. Python'dan:** `python build_bench.py full --apply` komutu sırayla şunları yapar: istasyonu yükler ve
denetler, hazır değilse hazırlar, bench'i açar, bir mesaj gönderip cevabını bekler, IBIT yapar ve bench'i kapatır.
Dosyanın başındaki yorum bloğu her adımın terminal karşılığını gösterir.

**3. Elle (toml'suz):** `dev/hand_benches.py`. Bu yolda adaptörler, güç kaynağı ve popup'lar Python'da kurulur;
istasyon dosyası ve `asl station` kullanılmaz.

```
pytest --station=hand-sim          donanım yok (çalışır)
pytest --station=hand-lab          HttpCom + Moxa + UDP + seri güç kaynağı
```

## Durum

- Donanımsız koşular denendi: `pytest` (sim), `pytest --station=hand-sim`, unittest ve `python build_bench.py`.
- Laboratuvar istasyonları gerçek donanımla denenmedi; CPX400DP sürücüsü de gerçek cihazda denenmedi.
- `make_client` laboratuvarın HttpClient'ıyla doldurulmalıdır. `LabIni` şimdilik uydurma bir INI biçimidir.
