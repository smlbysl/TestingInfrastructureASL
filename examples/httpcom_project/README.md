# DEV test projesi: RS-422 ve Ethernet, gerçek HttpCom üzerinden

Kendi projenize başlangıç: asl_testing'i pip ile kurar, bu klasörü kendi yerinize kopyalar, mesajlarınızı ve
istasyonunuzu yazarsınız. İki hat var, ikisi de HttpCom üzerinden:

| Kanal | Ad | Mesajlar |
|---|---|---|
| `CONTROL` | `rs422.p1` (HttpCom `serials`, arayüz 1) | `mode_command` (TX), `mode_status` (RX) |
| `DATA` | `ethernet.p1` (HttpCom `ethernet`, arayüz 1) | `data_request` (TX), `data_report` (RX) |

Donanım yokken `sim` istasyonunda her şey koşar (cevapları simüle cihaz verir). Laboratuvarda `lab1` istasyonu
gerçek HttpCom'u kullanır; testler aynıdır.

## Klasörler

```
httpcom_project/
├─ pyproject.toml            [tool.asl]: mesaj tabanı, kanallar, bench, varsayılan istasyon
├─ dev/
│  ├─ channels.py            kanallar (yalnızca mantıksal ad)
│  ├─ base.py                mesaj tabanı: ortak başlık, uzunluk / sayaç / checksum tipleri
│  ├─ messages/
│  │  ├─ __init__.py         bütün mesajları yükler ([tool.asl] project buraya bakar)
│  │  ├─ control.py          RS-422 mesajları
│  │  └─ data.py             Ethernet mesajları
│  ├─ httpcom.py             HttpCom INI biçimi (DevIni) ve HTTP istemcisi (RestClient); kütüphaneye geçecek
│  ├─ benches.py             DevBench: sim'de simüle cihazı bağlar
│  └─ sim_device.py          simüle cihaz (yalnızca sim)
├─ stations/
│  ├─ sim.toml               donanım yok
│  ├─ lab1.toml              gerçek HttpCom (RS-422 + Ethernet)
│  ├─ loopback.toml          gerçek adaptör + küçük yerel HTTP sunucusu (yalnızca kendi testi)
│  └─ local.toml.example     bu bilgisayara özel değerler (local.toml repoya girmez)
└─ tests/
   ├─ test_dev_pytest.py     pytest: @spec, with step, verify / check / expect / measure
   ├─ test_dev_unittest.py   unittest: aynı testler (BenchTestCase)
   ├─ test_httpcom_loopback.py  HTTP yolunun kendisi, donanımsız
   └─ httpcom_standin.py     HttpCom yerine geçen küçük sunucu
```

Mesaj tabanı, mesajlar ve kanallar ayrı dosyalarda. Yeni mesaj dosyası eklerseniz `dev/messages/__init__.py`'ye
bir import satırı ekleyin; yeni hat eklerseniz `dev/channels.py`'ye kanalı, istasyon dosyalarına satırını yazın.

## Kurulum (bir kez)

```bash
python -m venv .venv
.venv\Scripts\activate                       # Linux: source .venv/bin/activate
pip install -e <asl_testing reposu>          # altyapı + asl komutu + gömülü HttpCom servisi
pip install -e .                             # bu proje (dev paketi)
pip install pytest
copy stations\local.toml.example stations\local.toml     # Linux: cp ...; COM no, IP, INI yolu
```

## Donanımsız koşma (sim)

```bash
pytest                                                     # [tool.asl] station = "sim"
python -m unittest discover -s tests -t .
asl unittest discover -s tests -t .                       # unittest + rapor
```

Raporlar `results/<tarih_saat>/`: `report.html` (tarayıcıda açılır), `report.json`, `trace_matrix.csv`,
`test.log` ve test başına klasör (`log.txt`, `trace.json`, `traffic.csv`, `result.json`).

## Gerçek HttpCom ile (lab1)

1. `stations/lab1.toml` ve `stations/local.toml`'daki değerleri laboratuvara göre yazın.
2. İstasyonu kontrol edin, hazırlayın:
   ```bash
   asl station status lab1        # her parça OK / DIFF: servis, INI, config
   asl station check  lab1        # yalnızca farklar, hiçbir şey değiştirmez
   asl station apply  lab1        # HttpCom'u başlat, INI'yi yaz (değiştiyse yeniden başlat), config gönder
   ```
   `status` kullanılan gerçek yolları ve her değerin nereden geldiğini (gömülü servis / istasyon) de yazar.
   (`asl` bulunmazsa: `python -m asl_testing.cli station apply lab1`)
3. Testleri koşun:
   ```bash
   pytest --station=lab1
   set ASL_STATION=lab1  &  python -m unittest discover -s tests -t .      # Windows cmd
   $env:ASL_STATION="lab1"; python -m unittest discover -s tests -t .      # PowerShell
   ```

Bench açılırken: HttpCom cevap veriyor mu, INI istasyonla aynı mı (değilse "run: asl station apply lab1"),
INIT modundaysa (503) `ready_timeout` kadar beklenir, `config = {...}` yazılıp geri okunur, tamponlar silinir.
lab1.toml'da `station_apply = true` olduğu için bench kontrol etmekle kalmaz, eksik olanı kendisi kurar (servisi
başlatır, INI / config yazar; hazırsa bir şey yapmaz); `asl station apply lab1`'i elle çalıştırmak gerekmez.
`asl ui init`'in yazdığı `asl-ui.bat` da arayüzü açmadan önce aynısını yapar. Kontrolü tümden atlamak için
`station_apply` silinip `station_check = false` yazılır.

### HttpCom servisi nerede

Servis asl_testing'in içine gömülüdür: `asl_testing/adapter/httpcom/service/` (pip kurulumuyla gelir). Varsayılan
`url`, `ini`, `start`, `stop` oradaki `defaults.toml`'dan gelir; istasyon dosyasında yol yazmak gerekmez. Ezmek
isteyen `[httpcom]` altında yazar:

```toml
start = "{asl}/adapter/httpcom/service/HttpCom.exe"   # {asl}: kurulu asl_testing paketi
start = "tools/httpcom/HttpCom.exe"                   # göreli: proje köküne göre (pyproject.toml klasörü)
ini   = "C:/HttpCom/config/httpcom.ini"               # mutlak
```

## Ayarlar

Komut satırında yalnızca istasyon seçilir: `pytest --station=<ad>` (unittest: `ASL_STATION=<ad>`); test seçimi
için `--phase`, `-k`, `-m`. Gerisi dosyada:

| Nerede | Anahtar | Ne |
|---|---|---|
| `pyproject.toml [tool.asl]` | `project`, `channels`, `bench`, `station`, `benches`, `stations` | proje, varsayılan istasyon, adıyla seçilen bench'ler, istasyon klasörü |
| `[tool.asl]` ya da istasyon dosyası | `station_check`, `station_apply`, `strict`, `requirements`, `hardware` | hazırlık kontrolü / otomatik kurulum, standart kuralları, gereksinim dosyası, donanım testleri |
| `[tool.asl.report]` ya da istasyonda `[report]` | `folder`, `files` | rapor klasörü; `["json","html","traffic","live"]`, `[]` = rapor yok |
| `[tool.asl]` | `phases`, `timeout` | faz sırası, expect_* bekleme süresi |

## Arayüz

```bash
pip install -e "<asl_testing reposu>[ui]"
asl ui init          # asl-ui.bat / asl-ui.sh / VS Code görevi yazar (çift tıkla açılır)
asl ui --open        # istasyonlar, testler, canlı koşu, raporlar
```

Bütün komutlar: `asl` (station, ui, unittest, report, monitor).

## Doldurulacaklar (local AI'da)

Aşağıdakiler bu projede bilerek yer tutucu bırakıldı: bilgileri yalnızca laboratuvarda var. Hepsi
`<<YER TUTUCU>>` / `NotImplementedError("... local AI'da doldurulacak")` ile işaretli.

| # | Ne | Nerede | Nasıl doğrulanır |
|---|---|---|---|
| 1 | HttpCom servis dosyalarını koy | `asl_testing/adapter/httpcom/service/` (README orada) | `asl station status lab1` gömülü yolları gösterir |
| 2 | Gömülü servisin url / ini / start / stop değerleri | `asl_testing/adapter/httpcom/service/defaults.toml` | `asl station apply lab1` servisi başlatıyor |
| 3 | HttpCom INI biçimi: bölüm ve anahtar adları, dosya biçimi | Şimdilik `dev/httpcom.py` `DevIni`; kalıcı yeri `asl_testing/adapter/httpcom/ini.py` | `asl station status lab1` INI satırı OK |
| 4 | Gerçek HTTP istemcisi ve config / filtre yolları | Şimdilik `dev/httpcom.py` `RestClient` + `[httpcom] config_path / filter_path`; kalıcı yeri `asl_testing/adapter/httpcom/client.py` | `asl station status lab1` config satırları OK; `pytest real_httpcom` |
| 5 | RS-422 config anahtarları | `asl_testing/adapter/httpcom/protocols.py` `Rs422Config` | lab1'de `config = {...}` satırını açıp `pytest --station=lab1` |
| 6 | Hat ayarları: COM, baud, IP, portlar | `lab1.toml [interfaces]`, `local.toml` | `pytest --station=lab1` |

3 ve 4 kütüphaneye girince `lab1.toml`'daki `ini_format` / `client` satırları ve `dev/httpcom.py` silinir; gömülü
servisin `defaults.toml`'u onları verir.

`config = {...}` satırları lab1.toml'da yorum içinde: config yolu (4) bulunmadan açılırsa bench açılışta
"config_path bilinmiyor" hatası verir. Mesaj istekleri (POST / GET / DELETE `.../messages`) bilinen yollardır:
lab1.toml'da `station_apply` silinip `station_check = false` açılarak INI biçimi yazılmadan da mesajlaşma
denenebilir.

## Mesaj ve test yazma

Mesaj (`dev/messages/control.py`):
```python
class mode_command(DevMessage):
    _id = 0x01
    _channel = DevChannels.CONTROL
    _direction = Direction.TX
    _fields_ = [("mode", c_uint8), ("checksum", Sum16)]
```

Test (`tests/test_dev_pytest.py`):
```python
@spec(description="This test case verifies that; ...", requirements=["SRS-201"],
      level=Level.HSI, technique=Technique.EP, preconditions=["DEV is powered"])
def test_tc001_mode_command(comm):
    status = mode_status()
    with step("Test moduna geç", requirements=["SRS-201"]):
        cmd = mode_command(HOST, DEVICE, mode=1)
        comm.send(cmd)
        verify(what="Mode", msg=status, field="mode", expected=1, within=1.0, since=cmd)
```

Ayrıntılar altyapı reposunda: `docs/local-ai/kullanim/` (mesajlar 01, istasyon 02, HttpCom 03–04,
pytest / unittest 06, spec / check / rapor 10).
