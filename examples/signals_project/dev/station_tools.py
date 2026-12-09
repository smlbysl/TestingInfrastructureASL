"""İstasyon dosyasının "modül:ad" ile gösterdiği, laboratuvara özgü iki parça.

    [httpcom] client = "dev.station_tools:make_client"     HttpCom'un HttpClient'ı (adaptör ve asl-station)
    [httpcom] ini_format = "dev.station_tools:LabIni"      HttpCom INI biçimi (gerçek biçim burada yazılır)
"""

from asl_testing.station import SimpleIni


def make_client(settings: dict):
    """Laboratuvarın HttpClient'ı; settings: istasyon dosyasının [httpcom] bölümü (url ...)."""
    raise NotImplementedError(f"make_client: laboratuvarın HttpClient'ını burada oluşturun ({settings.get('url')})")


class LabIni(SimpleIni):
    """HttpCom INI biçimi. Şimdilik SimpleIni'nin uydurma biçimi ([rs422.1] bölümleri); gerçek biçim için
    sections / read / write yazılır (örnek: examples/station_project/dev/station_tools.py DevIni)."""
