"""HttpCom'a özel iki parça: INI dosyasının biçimi (DevIni) ve HttpCom'a HTTP isteği atan istemci (RestClient).
İstasyon dosyası ikisini adıyla seçer:

    [httpcom]
    ini_format = "dev.httpcom:DevIni"
    client     = "dev.httpcom:make_client"

Bench (testteki RealHttpComAdapter) ve asl station (config okuma / yazma) aynı istemciyi kullanır.

==> YER TUTUCULAR (local AI'da doldurulacak, README "Doldurulacaklar"):
    1. DevIni.sections / read / write: gerçek INI biçimi (bölüm ve anahtar adları) bilinmiyor.
    2. RestClient config / filtre yolları (CONFIG_PATH, FILTER_PATH): HTTP yolu doğrulanmadı.
    Mesaj istekleri (POST / GET / DELETE {url}/{protokol}/{no}/messages) bilinen yollardır ve hazırdır.
    HttpCom servisi asl_testing'e gömülür (asl_testing/adapter/httpcom/service/); INI biçimi ve istemci de
    orada (local AI) yazılınca gömülü servisin defaults.toml'u onları verir, bu dosya ve lab1.toml'daki
    ini_format / client satırları silinir.
"""

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from asl_testing.station import IniFormat, IniLine

TODO = "local AI'da doldurulacak (README: Doldurulacaklar)"


# ====================================================================== 1. INI biçimi

class DevIni(IniFormat):
    """HttpCom INI dosyasının biçimi. asl_testing INI'yi bilmez; istasyon dosyasındaki her via = "httpcom"
    satırını tarafsız bir listeye (IniLine) çevirir, bu sınıf da onu gerçek dosyanın bölümlerine çevirir.

        IniLine(name="rs422.p1", protocol="rs422", interface=1, link="rs422",
                settings={"com": "COM3", "baudrate": 115200, "parity": "none", ...})
        IniLine(name="ethernet.p1", protocol="ethernet", interface=1, link="ethernet",
                settings={"ip": "192.168.1.50", "port": 5000, "local_port": 5001})

    Üç metot yazılır; asl station yalnızca istasyonun satırlarına ait bölümleri karşılaştırır / yazar, dosyanın
    öteki bölümleri olduğu gibi kalır. Değerler metin olarak karşılaştırılır (str(115200) == "115200").
    """

    def sections(self, lines: list[IniLine]) -> dict[str, dict[str, str]]:
        """İstasyon satırları -> INI bölümleri: {bölüm adı: {anahtar: metin}}.

        YER TUTUCU: gerçek bölüm / anahtar adları bilinmiyor. Gerçek INI'ye bakıp şuna benzer bir eşleme yazın
        (aşağıdaki adlar UYDURMA değildir, yalnızca biçimi gösterir: <...> yerine gerçeğini koyun):

            SECTION = {"rs422": "<seri bölüm öneki>", "ethernet": "<ethernet bölüm öneki>"}
            KEYS = {"com": "<port anahtarı>", "baudrate": "<baud anahtarı>", "ip": "<uzak ip anahtarı>", ...}
            return {f"{SECTION[l.protocol]}{l.interface}": {KEYS[k]: str(v) for k, v in l.settings.items()}
                    for l in lines}
        """
        raise NotImplementedError(f"DevIni.sections: gerçek HttpCom INI biçimi, {TODO}")

    def read(self, path: Path) -> dict[str, dict[str, str]]:
        """INI dosyası -> {bölüm: {anahtar: metin}} (dosya yoksa {}). Dosya klasik INI ise
        asl_testing.station.SimpleIni().read(path) yeter; değilse (XML, sabit sıralı satırlar ...) burada okuyun."""
        raise NotImplementedError(f"DevIni.read: gerçek HttpCom INI biçimi, {TODO}")

    def write(self, path: Path, sections: dict[str, dict[str, str]]) -> None:
        """{bölüm: {anahtar: metin}} -> INI dosyası (bütün dosya; okunan öteki bölümler sections içinde gelir)."""
        raise NotImplementedError(f"DevIni.write: gerçek HttpCom INI biçimi, {TODO}")


# ====================================================================== 2. HTTP istemcisi

class RestClient:
    """HttpCom'a doğrudan HTTP isteği (yalnızca standart kütüphane). RealHttpComAdapter'ın beklediği metotlar:
    her biri (status, header, json) döndürür, protokol set_protocol_type(path) ile seçilir
    (path: "serials" RS-232/422/485, "ethernet", "mil1553").

        POST   {url}/{path}/{no}/messages      gönder     {"message": [..]}        bilinen
        GET    {url}/{path}/{no}/messages      oku        {"messages": [..], "isBufferOverflow"}   bilinen
        DELETE {url}/{path}/{no}/messages      tampon sil                          bilinen
        GET / POST {url}/{path}/{no}/{config_path}   config      YER TUTUCU (yol doğrulanmadı)
        GET / POST {url}/{path}/{no}/{filter_path}   filtre      YER TUTUCU (yol doğrulanmadı)
    """

    def __init__(self, url: str, timeout: float = 2.0, config_path: Optional[str] = None,
                 filter_path: Optional[str] = None):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.config_path = config_path          # [httpcom] config_path = "..."  (YER TUTUCU)
        self.filter_path = filter_path          # [httpcom] filter_path = "..."  (YER TUTUCU)
        self.path = "ethernet"                  # seçili protokol: adaptör set_protocol_type + isteği tek
                                                # kilitte yapar (RealHttpComAdapter), thread'ler paylaşır

    # ---------------------------------------------------------------- RealHttpComAdapter'ın çağırdıkları

    def set_protocol_type(self, path: str) -> None:
        self.path = path

    def post(self, no: int, body: dict):
        return self.call("POST", f"{no}/messages", body)

    def get_messages(self, no: int):
        return self.call("GET", f"{no}/messages")

    def delete_message(self, no: int):
        return self.call("DELETE", f"{no}/messages")

    def get_config(self, no: int):
        return self.call("GET", f"{no}/{self._known(self.config_path, 'config_path')}")

    def post_configure_post_message(self, no: int, body: dict):
        return self.call("POST", f"{no}/{self._known(self.config_path, 'config_path')}", body)

    def get_filter(self, no: int):
        return self.call("GET", f"{no}/{self._known(self.filter_path, 'filter_path')}")

    def post_configure_filter_message(self, no: int, body: dict):
        return self.call("POST", f"{no}/{self._known(self.filter_path, 'filter_path')}", body)

    # ---------------------------------------------------------------- HTTP

    def call(self, method: str, tail: str, body: Optional[dict] = None):
        path = self.path
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(f"{self.url}/{path}/{tail}", data=data, method=method,
                                         headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as answer:
                return answer.status, dict(answer.headers), self._json(answer.read())
        except urllib.error.HTTPError as error:             # 404 / 503 ...: gövde statusInfo taşır
            return error.code, dict(error.headers or {}), self._json(error.read())

    @staticmethod
    def _json(raw: bytes) -> dict:
        if not raw:
            return {}
        try:
            found = json.loads(raw.decode("utf-8"))
        except ValueError:
            return {"text": raw.decode("utf-8", "replace")}     # "Messages deleted" gibi düz metin
        return found if isinstance(found, dict) else {"value": found}

    @staticmethod
    def _known(value: Optional[str], key: str) -> str:
        if not value:
            raise NotImplementedError(f"HttpCom {key}: config / filtre HTTP yolu bilinmiyor, [httpcom] {key} = "
                                      f"\"...\" yazın ({TODO})")
        return value


def make_client(settings: dict) -> RestClient:
    """[httpcom] client = "dev.httpcom:make_client"; settings = istasyon dosyasının [httpcom] bölümü."""
    return RestClient(settings["url"], timeout=float(settings.get("timeout", 2.0)),
                      config_path=settings.get("config_path"), filter_path=settings.get("filter_path"))
