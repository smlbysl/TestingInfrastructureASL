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
│  ├─ httpcom.py             HttpCom INI biçimi (DevIni) ve HTTP istemcisi (RestClient)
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
pip install -e <asl_testing reposu>          # altyapı + asl-station komutu
pip install -e .                             # bu proje (dev paketi)
pip install pytest
copy stations\local.toml.example stations\local.toml     # Linux: cp ...; COM no, IP, INI yolu
```

## Donanımsız koşma (sim)

```bash
pytest                                                     # [tool.asl] station = "sim"
python -m unittest discover -s tests -t .
python -m asl_testing.unittest_report discover -s tests -t .   # unittest + rapor
```

Raporlar `results/<tarih_saat>/`: `report.html` (tarayıcıda açılır), `report.json`, `trace_matrix.csv`,
`test.log` ve test başına klasör (`log.txt`, `trace.json`, `traffic.csv`, `result.json`).

## Gerçek HttpCom ile (lab1)

1. `stations/lab1.toml` ve `stations/local.toml`'daki değerleri laboratuvara göre yazın.
2. İstasyonu kontrol edin, hazırlayın:
   ```bash
   asl-station status lab1        # her parça OK / DIFF: servis, INI, config
   asl-station check  lab1        # yalnızca farklar, hiçbir şey değiştirmez
   asl-station apply  lab1        # HttpCom'u başlat, INI'yi yaz (değiştiyse yeniden başlat), config gönder
   ```
   (`asl-station` bulunmazsa: `python -m asl_testing.station apply lab1`)
3. Testleri koşun:
   ```bash
   pytest --station=lab1
   set ASL_STATION=lab1  &  python -m unittest discover -s tests -t .      # Windows cmd
   $env:ASL_STATION="lab1"; python -m unittest discover -s tests -t .      # PowerShell
   pytest --station=lab1 --no-station-check     # açılıştaki servis / INI kontrolünü atla
   ```

Bench açılırken: HttpCom cevap veriyor mu, INI istasyonla aynı mı (değilse "run: asl-station apply lab1"),
INIT modundaysa (503) `ready_timeout` kadar beklenir, `config = {...}` yazılıp geri okunur, tamponlar silinir.

## Arayüz (asl-ui)

Arayüz dalı bench-dev'e girdiğinde:

```bash
pip install -e "<asl_testing reposu>[ui]"
asl-ui init          # asl-ui.bat / asl-ui.sh / VS Code görevi yazar
asl-ui --open        # istasyonlar, testler, canlı koşu, raporlar
```

## Doldurulacaklar (local AI'da)

Aşağıdakiler bu projede bilerek yer tutucu bırakıldı: bilgileri yalnızca laboratuvarda var. Hepsi
`<<YER TUTUCU>>` / `NotImplementedError("... local AI'da doldurulacak")` ile işaretli.

| # | Ne | Nerede | Nasıl doğrulanır |
|---|---|---|---|
| 1 | HttpCom INI biçimi: bölüm ve anahtar adları, dosya biçimi | `dev/httpcom.py` `DevIni.sections / read / write` | `asl-station status lab1` INI satırı OK; `apply` sonrası HttpCom açılıyor |
| 2 | Config ve filtre HTTP yolları | `[httpcom] config_path / filter_path` (lab1.toml), `RestClient` | `asl-station status lab1` config satırları OK |
| 3 | RS-422 config anahtarları | `asl_testing/adapter/httpcom/protocols.py` `Rs422Config` (altyapı) | lab1'de `config = {...}` satırını açıp `pytest --station=lab1` |
| 4 | Servis adresi, INI yolu, başlat / durdur komutları | `lab1.toml [httpcom]`, `local.toml` | `asl-station apply lab1` servisi başlatıyor |
| 5 | Hat ayarları: COM, baud, IP, portlar | `lab1.toml [interfaces]` | `pytest --station=lab1` |
| 6 | Gerçek HttpCom adaptörünün istemcisi | `asl_testing/adapter/httpcom/` (altyapıda, herkes kullanır) | yazılınca `lab1.toml`'da `client = "asl_testing.adapter.httpcom.<modül>:<ad>"`; `pytest real_httpcom` kabul testleri |

`config = {...}` satırları lab1.toml'da yorum içinde: config yolu (2) bulunmadan açılırsa bench açılışta
"config_path bilinmiyor" hatası verir. Mesaj istekleri (POST / GET / DELETE `.../messages`) bilinen yollardır,
INI kontrolü `--no-station-check` ile atlanarak 1–3 doldurulmadan da mesajlaşma denenebilir.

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
