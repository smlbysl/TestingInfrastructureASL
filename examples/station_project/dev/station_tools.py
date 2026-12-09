"""İstasyonun dosyaya yazılamayan iki parçası: HttpCom INI biçimi ve HttpClient.

INI: asl_testing INI'nin gerçek biçimini bilmez. İstasyon dosyasındaki her via = "httpcom" satırını tarafsız bir
listeye çevirir (IniLine: ad, HttpCom protokolü, arayüz no, link, satırın ayarları); IniFormat bunu gerçek dosyanın
bölümlerine çevirir. Aşağıdaki DevIni UYDURMA bir biçimdir; gerçek INI için aynı üç metodu yazın ve
[httpcom] ini_format = "dev.station_tools:DevIni" ile verin.

    istasyon satırı                                                   DevIni bölümü
    "rs422.p1" = { via = "httpcom", com = "COM3", baudrate = 115200 }  [Serial1]  Port=COM3  BaudRate=115200
                                                                                  Mode=RS422
    "rs485.p2" = { via = "httpcom", com = "COM4", baudrate = 9600 }    [Serial2]  Port=COM4  BaudRate=9600
                                                                                  Mode=RS485
    "ethernet.p1" = { via = "httpcom", ip = "192.168.1.50",            [Ethernet1] RemoteIp=192.168.1.50
                      port = 5000, local_port = 5001 }                             RemotePort=5000 LocalPort=5001

config = {...} INI'ye girmez: HttpCom'a arayüz config'i olarak gönderilir (adaptör açılırken ve asl-station apply).
"""


from asl_testing.station import IniLine, SimpleIni

SECTION = {"rs422": "Serial", "ethernet": "Ethernet", "mil1553": "Bus1553"}     # HttpCom protokolü -> bölüm adı
KEYS = {"com": "Port", "baudrate": "BaudRate", "parity": "Parity",               # istasyon anahtarı -> INI anahtarı
        "ip": "RemoteIp", "port": "RemotePort", "local_port": "LocalPort"}


class DevIni(SimpleIni):
    """Uydurma INI biçimi: okuma / yazma SimpleIni'den (configparser), yalnızca bölümler farklı."""

    def sections(self, lines: list[IniLine]) -> dict:
        found = {}
        for line in lines:
            keys = {KEYS.get(k, k): str(v) for k, v in line.settings.items()}
            if line.protocol == "rs422":
                keys["Mode"] = line.link.upper()                 # RS422 / RS485 / RS232: hat türü
            found[f"{SECTION[line.protocol]}{line.interface}"] = keys
        return found

    # read(path) / write(path, sections): SimpleIni'ninki yeter. Gerçek dosya başka biçimdeyse (XML, sabit
    # sıralı satırlar ...) bu ikisini de yazın; araç yalnızca bölüm adı -> {anahtar: metin} sözlüğü ister.


def make_client(settings: dict):
    """Laboratuvarın HttpClient'ı ([httpcom] client = "dev.station_tools:make_client"); settings: [httpcom] bölümü.
    Hem testteki adaptör hem asl-station (config okuma / yazma) bunu kullanır."""
    raise NotImplementedError(f"make_client: laboratuvarın HttpClient'ını burada oluşturun ({settings.get('url')})")


__all__ = ["DevIni", "make_client"]
