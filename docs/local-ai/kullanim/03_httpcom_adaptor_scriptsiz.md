# Script object olmadan HttpCom adaptörü

Bugün `RealHttpComAdapter`, istasyondaki script nesnesinin wrapper'ını (`scriptObject.apiWrapper`, burada
`HttpClient`) kullanır. Script nesnesi yokken HttpCom'un HTTP arayüzüne doğrudan istek atan iki yol var.

| Yol | Ne yazılır | Ne zaman |
|---|---|---|
| **A (önerilen)** | Wrapper ile aynı metotları sunan küçük bir HTTP istemcisi | Testler ve `asl-station` (config okuma / yazma) kod değişmeden çalışsın |
| B | `HttpComAdapter` alt sınıfı | Ortak kilit istenmiyor (çok kanal, yüksek hız); `asl-station` config'i bu yoldan gitmez |

## HttpCom istekleri (bilinen)

| İstek | Yol | Gövde / cevap |
|---|---|---|
| Gönder | `POST /{path}/{no}/messages` | `{"message": [..]}` → `{"statusInfo", "timestamp"}` |
| Oku (tamponu boşaltır) | `GET /{path}/{no}/messages` | `{"messages": [{"message", "timestamp"}], "isBufferOverflow"}` |
| Tampon sil | `DELETE /{path}/{no}/messages` | 200 "Messages deleted"; 404 arayüz yok; 503 INIT modu |
| Config / filtre | **yolu doğrulanmadı** (local AI işi L2) | config: ayar sözlüğü; filtre: `{"type", "filter": [[{"filterBytePos", "filterValue"}]]}` |

`path`: `ethernet`, `serials` (RS-232/422/485), `mil1553`. Zaman birimi µs (`time_unit=1e-6`).
200 dışı cevapta gövde `statusInfo` taşır; `HttpComAdapter.answer(status, body)` bunu `AdapterError` yapar.

## Yol A: HttpClient yerine geçen istemci

`RealHttpComAdapter`'ın beklediği sözleşme: her metot `(status, header, json)` döndürür; protokol
`set_protocol_type(path)` ile seçilir. `dev/station_tools.py` içinde:

```python
import threading
import requests

class RestClient:
    """Script nesnesi olmadan HttpCom: RealHttpComAdapter'ın kullandığı metotlar."""

    def __init__(self, url, timeout=2.0, config_path="config", filter_path="filter"):
        self.url = url.rstrip("/")
        self.timeout = timeout                   # wrapper'da olmayan istek süresi burada var
        self.config_path, self.filter_path = config_path, filter_path   # DOĞRULA (local AI işi L2)
        self._local = threading.local()          # thread başına oturum (keep-alive)
        self._path = "ethernet"

    def set_protocol_type(self, path):
        self._path = path

    def _session(self):
        if not hasattr(self._local, "s"):
            self._local.s = requests.Session()
        return self._local.s

    def call(self, method, path, tail, body=None, timeout=None):
        r = self._session().request(method, f"{self.url}/{path}/{tail}", json=body,
                                    timeout=timeout or self.timeout)
        return r.status_code, r.headers, (r.json() if r.content else {})

    # wrapper ile aynı adlar (RealHttpComAdapter bunları çağırır; protokol set_protocol_type'tan)
    def post(self, no, body):            return self.call("POST", self._path, f"{no}/messages", body)
    def get_messages(self, no):          return self.call("GET", self._path, f"{no}/messages")
    def delete_message(self, no):        return self.call("DELETE", self._path, f"{no}/messages")
    def get_config(self, no):            return self.call("GET", self._path, f"{no}/{self.config_path}")
    def post_configure_post_message(self, no, body):
        return self.call("POST", self._path, f"{no}/{self.config_path}", body)
    def get_filter(self, no):            return self.call("GET", self._path, f"{no}/{self.filter_path}")
    def post_configure_filter_message(self, no, body):
        return self.call("POST", self._path, f"{no}/{self.filter_path}", body)


def make_client(settings: dict):
    """[httpcom] client = "dev.station_tools:make_client"; settings = [httpcom] bölümü."""
    return RestClient(settings["url"], timeout=settings.get("timeout", 2.0))
```

Bağlama: istasyon dosyasında `client = "dev.station_tools:make_client"`. Bench (`Bench.create_httpcom`) ve
`asl-station` (config) aynı istemciyi kullanır; testler değişmez.

Notlar:
- `requests.Session` thread'ler arasında paylaşılmaz; `threading.local()` bu yüzden. `requests` yoksa `urllib`.
- `RealHttpComAdapter` istekleri tek kilitte sıraya koyar (protokol wrapper'ın durumu olduğu için). İstemci
  durumsuz olsa da kilit kalır: çok kanallı yüksek hızda yol B'ye geç.
- Cevap gövdesi JSON değilse (boş, metin) `call` içinde sözlüğe çevir; çekirdeğe dokunma.

## Yol B: HttpComAdapter alt sınıfı

`HttpComAdapter` üç zorunlu (`post`, `get`, `delete_messages`) ve dört isteğe bağlı (`read_config`,
`write_config`, `read_filter`, `write_filter`) metot ister. Kilit yok; `path` her çağrıda gelir.

```python
from asl_testing import AdapterError, HttpComAdapter

class RestHttpComAdapter(HttpComAdapter):
    def __init__(self, url, **kw):    # kw: channels, configs, interfaces, manual, poll_interval, config_check, ready_timeout
        super().__init__(**kw)
        self.client = RestClient(url)                  # yukarıdaki istemci; path her çağrıda verilir

    def _req(self, method, path, no, tail, body=None, timeout=None):
        try:
            status, _h, data = self.client.call(method, path, f"{no}/{tail}", body, timeout)
        except Exception as e:
            raise AdapterError(f"HttpCom {method} {path}/{no}: {e!r}") from e
        return self.answer(status, data)

    def post(self, path, no, body, timeout):         return self._req("POST", path, no, "messages", body, timeout)
    def get(self, path, no, timeout):                return self._req("GET", path, no, "messages", None, timeout)
    def delete_messages(self, path, no, timeout):    return self._req("DELETE", path, no, "messages", None, timeout)
    def read_config(self, path, no):
        return {k: v for k, v in self._req("GET", path, no, "config").items() if k != "statusInfo"}
    def write_config(self, path, no, settings):      self._req("POST", path, no, "config", settings)
    # read_filter / write_filter: RealHttpComAdapter'daki çeviriyle aynı (asl_testing/adapter/httpcom/real.py)
```
`set_protocol_type` kullanılmaz: path her çağrıda URL'ye girer, thread'ler birbirini beklemez.

Bağlama: `Bench.create_httpcom(self, channels, station)` override edilir:
```python
class DevBench(Bench):
    def create_httpcom(self, channels, station):
        settings = station.httpcom
        return RestHttpComAdapter(settings["url"], channels=channels,
                                  configs=station.httpcom_configs(channels),
                                  interfaces=station.httpcom_interfaces(channels),
                                  config_check=settings.get("config_check", "apply"),
                                  ready_timeout=float(settings.get("ready_timeout", 30)))
```

## Yazma (override etme)

`send`, `receive`, `open`, `close`, `flush`, `_poll`, `get_config`, `set_config`, `*_filter`, `begin_test`,
`end_test`: base hazır (config kontrolü, INIT bekleme, test sonunda config / filtre geri alma dahil).
Okuma thread'lerini (`HttpComRead-<kanal>`) base açar; ek thread ve kuyruk yok.

## Doğrulama

1. Sahte sunucuyla birim testi: `tests/test_real_adapter.py` deseni (istemci yerine sahte sınıf).
2. Gerçek HttpCom: `real_httpcom/` kabul testleri (`python -m pytest -q -s real_httpcom`); `settings.py`'de
   `make_wrapper()` yeni istemciyi döndürür. Testleri değiştirme; ölçümleri rapora yaz.
3. `python -m pytest -q`: mevcut testler geçmeli.

Adaptör tabanı (`asl_testing/adapter/base.py`): `Adapter` (`open(sink)`, `close`, `send(channel, wire)`,
`receive(channel)` → `Polled(received, overflow)`); fiziksel hat (seri, UDP gibi, HttpCom'suz) için taban `LinkAdapter` (`adapter/link/base.py`).
Alt sınıf `super().__init__()` çağırır.

Kaynak: `asl_testing/adapter/httpcom/{adapter,real,protocols}.py`, `real_httpcom/README.md`, DESIGN Tasarım 7.
