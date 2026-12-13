# HttpCom'a yeni protokol eklemek (CAN, CameraLink ...)

HttpCom'da altyapının bilmediği protokoller var (CAN, CameraLink ve diğerleri). Her biri için yapılacak iş
aynı: HttpCom'u tara, protokol tanımını yaz, kanala link adı ver, adaptöre ve istasyona bağla, sahte HttpCom
ile test et, gerçek HttpCom'da doğrula. Örnek alınacak en yakın protokol 1553'tür (`Mil1553Protocol`; ötekiler `EthernetProtocol`, `Rs422Protocol`): mesajın
ilk alanları HttpCom'un istediği başlığı taşır, protokol yalnızca bayt ↔ liste çevirir.

## 1. HttpCom'u tara (tahmin etme)

HttpCom kaynağından / API dokümanından / gerçek cevaptan şu tabloyu çıkar ve DESIGN'a yaz:

| Soru | Örnek (Ethernet) |
|---|---|
| URL'deki yol adı (`/{path}/{no}/messages`) ve wrapper'ın `set_protocol_type` değeri | `ethernet` |
| POST gövdesi | `{"message": [b0, b1, ...]}` |
| GET öğesi ve taşma bayrağı | `{"message": [...], "timestamp": t}`, `isBufferOverflow` |
| Bir öğe bir paket mi, akış parçası mı | paket |
| Zaman birimi | µs |
| Config anahtarları, tipleri, varsayılanları | `buffersize`, `timeoutAsMs`, `maxMessageSize` ... |
| Filtre desteği ve biçimi | `filterBytePos`, `filterValue` |
| INI bölümü ve anahtarları | proje `IniFormat`'ında |
| Cevap süresi (timeout payı) | 1 s + pay |
| Arayüz numaralandırma | 0'dan / 1'den |

Mesaj tarafı: bir paketin baytları nasıl görünmeli? CAN için öneri 1553 deseni: mesajın ilk alanları
`canId`, `dlc` (ve gerekiyorsa bayraklar), sonra veri; protokol bunları HttpCom gövdesine çevirir, imza
`Signature("canId")`. CameraLink gibi paket olmayan (görüntü / büyük akış) protokollerde mesaj modeli uymayabilir:
önce tasarım notu yaz, kullanıcıya sor.

## 2. Dokunulacak yerler

| Adım | Dosya | Ne |
|---|---|---|
| a | `asl_testing/channel/channel.py` | `Link` enum'una değer (`CAN = "can"`); çok baytlı alan çeviren protokolde `byte_order` alanlı kanal sınıfı (`Mil1553Channel` gibi: `class CanChannel(Channel): default_link = Link.CAN; byte_order: str = "little"`) |
| b | `asl_testing/adapter/httpcom/protocols.py` | `CanConfig(InterfaceConfig)` + `CanProtocol(Protocol)`: `path`, `timeout`, `config_type`; gövde farklıysa `encode` / `decode` / `to_list` / `to_bytes` / `simulate` |
| c | `asl_testing/adapter/httpcom/adapter.py` | `HttpComAdapter.__init__` `self.protocols` sözlüğüne, `LINK_PROTOCOLS`'a `Link.CAN: "can"` |
| d | `asl_testing/station/vias/httpcom.py` | `config_type()` sözlüğüne protokol (istasyonda `config = {...}` denetimi) |
| e | `asl_testing/__init__.py` | `CanProtocol`, `CanConfig` (ve kanal sınıfı) dışa aktarım |
| f | proje `IniFormat.sections` | `line.protocol == "can"` satırları için INI bölümü (L4) |
| g | `asl_testing/adapter/httpcom/real.py` | Değişmez; yalnızca wrapper'ın bu protokolü `set_protocol_type(path)` ile seçtiğini doğrula |

c ve d'deki sabit listeler açık nokta A5'tir. İki protokolden fazlası eklenecekse önce küçük bir kayıt tablosu
(`@httpcom_protocol("can", links=[Link.CAN])` gibi) önerilebilir; bu altyapı tasarımıdır, kullanıcı onayı ister.

Protokol tanımı örneği (gövde 1553'teki gibi düz liste değilse):
```python
@dataclass
class CanConfig(InterfaceConfig):
    bitrate: int = 500000                    # HttpCom'daki gerçek anahtarlar (L3)

class CanProtocol(Protocol):
    path = "can"                             # taramada bulunan
    timeout = 2.0
    config_type = CanConfig

    def encode(self, channel, data):         # mesaj baytları: canId (4) + dlc (1) + veri
        can_id = int.from_bytes(data[0:4], channel.byte_order)
        dlc = data[4]
        return {"id": can_id, "data": list(data[5:5 + dlc])}       # HttpCom'un istediği biçim (örnek)

    def decode(self, channel, item):
        data = int(item["id"]).to_bytes(4, channel.byte_order) + bytes([len(item["data"])]) + bytes(item["data"])
        return Received(data, self._seconds(item.get("timestamp")))
```
`simulate` varsayılanı `encode` + zaman damgasıdır; GET öğesi POST gövdesinden farklıysa onu da yaz.
`FakeHttpComAdapter.inject` ve `posted` protokolü kendiliğinden kullanır, Fake'e ayrıca kod gerekmez.

## 3. Proje tarafı

```python
class CanBase(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [("canId", c_uint32), ("dlc", c_uint8)]
    _signature = Signature("canId")
    _channel = DevChannels.CAN1               # CanChannel("can.p1", byte_order=ENDIAN)

class engine_status(CanBase):
    _fields_ = [("rpm", c_uint16), ("temp", c_int8)]
    _defaults = {"canId": 0x101, "dlc": 3}
```
İstasyon: `"can.p1" = { via = "httpcom", bitrate = 500000, config = { bitrate = 500000 } }`.

Bu örnek (a, b, c adımları + yukarıdaki mesaj) sahte HttpCom ile denendi: gönderim `{"id": 257, "data": [...]}`
gövdesi üretti, `inject` edilen paket `engine_status` olarak alındı.

## 4. Doğrula

| Seviye | Test |
|---|---|
| Birim | `tests/test_protocol.py` deseni: `encode` / `decode` gidiş-dönüş, `simulate`, zaman birimi |
| Comm üstünden | `tests/test_mil1553.py` deseni: Fake + `Comm`: `send` → `posted` gövdesi doğru; `inject` → mesaj alınır, imza ile tanınır |
| İstasyon | `tests/test_station.py` deseni: `config` anahtarı denetimi, bilinmeyen anahtar hatası, INI satırı |
| Gerçek HttpCom | `real_httpcom/settings.py`'de bu protokolün arayüzü `RealChannels` ve `LOOPBACKS`'e; `python -m pytest -q -s real_httpcom` |
| Hepsi | `python -m pytest -q` (önceki sayı + yeni testler) |

## 5. Doküman

`kullanim/02` (link listesi), `kullanim/04` (config sınıfı), `docs/USAGE.md` bölüm 8 tablosu, `docs/DESIGN.md`
yeni "Tasarım N: <protokol>" (tarama tablosu + kararlar), `eksikler/acik_noktalar.md` (L10'a eklenen protokol).
Sonra `asl-test-dev` skill'ine, test yazarın bilmesi gereken bir şey varsa (ör. CAN mesajında `dlc`).

Kaynak: `asl_testing/adapter/httpcom/{protocols,adapter,fake}.py`, `asl_testing/channel/channel.py`,
`asl_testing/station/vias/httpcom.py`, `tests/test_protocol.py`, `tests/test_mil1553.py`.
