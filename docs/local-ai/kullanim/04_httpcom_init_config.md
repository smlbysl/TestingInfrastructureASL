# HttpCom: açılış (init), config kontrolü ve config setleme

HttpCom'un üç ayar katmanı var; her biri ayrı yerde tutulur ve ayrı zamanda yazılır.

| Katman | Nerede tanımlı | Ne zaman yazılır | Kim kontrol eder |
|---|---|---|---|
| INI (port, baud, IP ...) | istasyon satırı (`config` ve `interface` dışındaki anahtarlar) | `asl station apply` (servis yeniden başlar) | açılışta `ready()`, `asl station check` |
| Arayüz config'i (buffersize, timeoutAsMs ...) | istasyon satırında `config = {...}` | adaptör açılırken (`config_check`) + `asl station apply` | açılışta geri okuma, `asl station check` |
| Test içi config / filtre | test kodu | testte | test; test bitince eski değerine döner |

## Açılış sırası (`bench.open()`)

1. İstasyon dosyası kanallarla karşılaştırılır → hata varsa `StationError` (hiçbir şey açılmaz).
2. `ready(station)`: HttpCom `url`'de cevap veriyor mu, INI dosyası istasyonla aynı mı. Değilse
   `StationError: station lab1 is not ready ... run: asl station apply lab1`.
   Kapatmak: istasyon dosyasında (ya da `[tool.asl]`) `station_check = false`, kodda `Bench.check_station = False`.
   Kontrol yerine kendisi kursun: `station_apply = true` (servisi başlatır, INI / config yazar; hazırsa bir şey
   yapmaz; 15_ayarlar.md).
3. Adaptör açılır (`HttpComAdapter.open`): kanal / arayüz çakışması denetlenir; HttpCom **INIT modundaysa
   (503)** 0,5 s arayla `ready_timeout` (varsayılan 30 s) boyunca beklenir; `configs` `config_check`'e göre
   işlenir; tamponlar silinir (`flush` → DELETE); okuma thread'leri başlar. HttpCom cevap vermezse okuma
   thread'i GET'ler arasını `poll_interval`'dan `adapter.retry_interval`'a (1 s) kadar ikiye katlar (kanal
   başına saniyede en çok bir `LinkError`); cevap gelince normale döner.
   - `config_check = "apply"` (varsayılan): yaz, geri oku; tutmayan her anahtar tek `AdapterError`'da.
   - `"verify"`: yazma, yalnızca oku ve karşılaştır (istasyon önceden `asl station apply` ile kurulmuş olmalı).
   - `"none"`: yalnızca yaz (config okunamayan HttpCom).
   - Yalnızca verilen anahtarlar karşılaştırılır; metin dönen değer (`"2000"`) sayıyla (`2000`) eşit sayılır.
   - 404 = arayüz HttpCom'da yok (INI'de tanımlı değil); süre dolunca hâlâ 503 ise `AdapterError(status=503)`.
4. Comm, kurallar, güç, düğümler, DUT.

## Config sınıfları

`EthernetConfig`, `Rs422Config`, `Mil1553Config` (`InterfaceConfig`): alan adı = HttpCom anahtarı.
İstasyonda: `[httpcom] config_check = "apply" | "verify" | "none"`, `ready_timeout = 30`.
Ortak: `buffersize=1000`, `overwriteEnabled=False`, `timeoutAsMs=10`. Ethernet: `interfaceType="UDP"`,
`maxMessageSize=1024`. RS422 / 1553 alanları **yer tutucu** (local AI işi L3).

| İmza | Amaç |
|---|---|
| `cfg.to_body()` / `Cls.from_body(body)` | Config ↔ HttpCom gövdesi (bilinmeyen anahtar atılır) |
| `adapter.set_config(target, config=None, **keys)` | Config nesnesi ve / veya tek anahtar yaz (target: kanal ya da mesaj) |
| `adapter.get_config(target) -> dict` | HttpCom'un verdiği config |
| `HttpComAdapter(..., configs={ch: EthernetConfig(..)}, config_check="apply", ready_timeout=30.0)` | Açılışta yazılacaklar ve nasıl denetleneceği |

`overwriteEnabled=True` yapma: tampon dolunca eski paketler sessizce silinir, taşma bildirilmez.

## Config setlemek

İstasyonda (kalıcı, açılışta yazılır):
```toml
"ethernet.p1" = { via = "httpcom", ip = "192.168.1.50", port = 5000, local_port = 5001,
                  config = { buffersize = 2000, timeoutAsMs = 20 } }
```
Bilinmeyen anahtar → `StationError` (protokolün config sınıfıyla denetlenir).

Testte (geçici):
```python
adapter.set_config(DevChannels.DATA, EthernetConfig(timeoutAsMs=20))
adapter.set_config(DevChannels.CTRL, baudRate=115200)
assert EthernetConfig.from_body(adapter.get_config(DevChannels.DATA)).timeoutAsMs == 20
```
Test bitince testin değiştirdiği config anahtarları ve filtreler test öncesi değerine döner (bench
`adapter.begin_test()` / `end_test()` çağırır; eski değer ilk değişiklikten önce okunur: config için
`get_config`, filtre için `get_filter`, HttpCom'da donanımdan). Geri yazılamayan değer testi ERROR yapar
(`bench.end_problems`, rapor: `not taken back: ...`).
`reset = "class"` sınıfında `setUpClass`'taki değişiklik sınıf boyunca kalır.

Klasik bench'te:
```python
RealHttpComAdapter(client, channels=DevChannels, configs={DevChannels.DATA: EthernetConfig(buffersize=2000)})
```

## Kontrol: `asl station`

| Komut | Ne yapar |
|---|---|
| `asl station status lab1` | Her parça OK / DIFF (servis, INI, config, seri, UDP, güç) |
| `asl station check lab1` | Yalnızca farklar; değiştirmez; fark varsa çıkış kodu 1 |
| `asl station apply lab1` | Servisi başlat → INI farkını yaz + yeniden başlat → config farkını gönder → portları dene → yeniden kontrol |

Python'dan: `from asl_testing.station import status, check, apply, ready`.
Config yalnızca dosyada yazılı anahtarlar için karşılaştırılır; `[httpcom] client` yoksa config denetlenmez.
`apply` idempotent: doğru olanı yapmaz. Kurmadan: `python -m asl_testing.station apply lab1`.

## INI biçimi

asl_testing gerçek INI biçimini bilmez (gerçek biçim: local AI işi L4). Satırlar tarafsız kayda (`IniLine`: ad, protokol, arayüz no, link,
ayarlar) çevrilir; proje `IniFormat`'ı yazar ve `[httpcom] ini_format = "modül:Sınıf"` ile verir.

| `IniFormat` metodu | Amaç |
|---|---|
| `sections(lines) -> {bölüm: {anahtar: metin}}` | İstasyon satırlarının INI'de istediği bölümler |
| `read(path)` / `write(path, sections)` | Dosyayı oku / yaz |

```python
class DevIni(SimpleIni):                       # read / write SimpleIni'den (configparser)
    def sections(self, lines):
        return {f"Serial{l.interface}": {"Port": l.settings["com"], "BaudRate": str(l.settings["baudrate"])}
                for l in lines if l.protocol == "rs422"}
```
Yalnızca istasyonun bölümleri karşılaştırılır / yazılır; dosyadaki diğer bölümler kalır.
Servisi başlatma / durdurma başka türlüyse: `[httpcom] service = "modül:Sınıf"` (`Service`: `running`,
`start`, `stop`, `restart`, `wait_ready(timeout) -> bool`).

Kaynak: `asl_testing/station/{tool,httpcom}.py`, `adapter/httpcom/{adapter,protocols}.py`,
`examples/station_project/README.md` 3–5, DESIGN 11.12.
