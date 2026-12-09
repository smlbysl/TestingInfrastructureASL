"""asl-station'ın yaptığı, gerçek HttpCom olmadan: lab1 istasyonundan INI nasıl oluşur, config nasıl gider.

Gerçek istasyonda aynı iş tek komuttur:  asl-station apply lab1
Burada servis ve HttpClient yerine geçenler (stand_ins.py), INI geçici bir klasöre yazılır.
"""

import tempfile
from pathlib import Path

from asl_testing.station import Station, apply, check
from stand_ins import StandInClient, StandInService


def lab1_here(ini: Path) -> Station:
    station = Station.load("lab1")
    station.data["httpcom"].update(ini=str(ini), service="stand_ins:StandInService", client="stand_ins:make_client")
    return station


def test_apply_writes_the_ini_and_posts_the_configs():
    ini = Path(tempfile.mkdtemp()) / "httpcom.ini"
    station = lab1_here(ini)
    StandInService.up, StandInService.calls = False, []
    assert [i.what for i in check(station)] == ["httpcom service", "httpcom INI"]   # çalışmıyor, INI yok

    log = []
    assert apply(station, log=log.append) == []                                     # artık fark yok
    assert StandInService.calls == ["start", "stop", "start"]                       # başlat; INI değişti: yeniden
    print("\n" + ini.read_text())                                                   # pytest -s ile görün
    text = ini.read_text()
    assert "[Serial1]" in text and "Port = COM3" in text and "Mode = RS422" in text
    assert "[Serial2]" in text and "Mode = RS485" in text                           # rs485.p1, interface = 2
    assert "[Ethernet1]" in text and "RemoteIp = 192.168.1.50" in text
    assert StandInClient.configs[("serials", 1)] == {"buffersize": 500}             # config = {...} yalnızca
    assert StandInClient.configs[("ethernet", 1)]["maxMessageSize"] == 1500

    log.clear()
    assert apply(station, log=log.append) == [] and log == []                       # ikinci kez: hiçbir şey
