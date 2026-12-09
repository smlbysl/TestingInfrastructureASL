"""Toml'suz bench'ler: her şey Python'da, elle. İstasyon dosyası, asl-station ve hazırlık kontrolü yoktur;
HttpCom'un INI'si ve servisi elle hazırlanır.

    pytest --bench=hand-sim                    donanım yok (çalışır)
    pytest --bench=hand-lab                    laboratuvar: HttpCom + Moxa + UDP + seri güç kaynağı
    unittest: use_bench(HandLabBench)  ya da  ASL_BENCH=hand-lab ASL_BENCHES=dev.hand_benches
"""

from asl_testing import (Bench, Cpx400dp, EthernetConfig, FakeHttpComAdapter, PsuPower, Rs422Config, SerialAdapter,
                         SerialPort, Udp, UdpAdapter)
from asl_testing.adapter.httpcom.real import RealHttpComAdapter
from asl_testing.manual import Manual
from asl_testing.psu import SerialTransport
from dev import popups
from dev.benches import DevParts
from dev.channels import DevChannels
from dev.project import DevProject
from dev.station_tools import make_client


class HandSimBench(DevParts, Bench):
    """Donanımsız: sahte HttpCom, simüle DUT, operatör hep Evet."""
    name = "hand-sim"
    projects = [DevProject]
    channels = DevChannels

    def create_adapters(self):
        return {"httpcom": FakeHttpComAdapter(channels=DevChannels)}

    def create_manual(self):
        return Manual.auto()


class HandLabBench(DevParts, Bench):
    """stations/full.toml ile aynı istasyon, elle:
        CTRL, DATA  -> HttpCom (interface 1)          BUS -> USB Moxa port 2 (COM6, RS-485)
        MON         -> UDP                            güç -> CPX400DP, RS-232 (COM8), çıkış 1
        operatör    -> dev/popups.py
    """
    name = "hand-lab"
    projects = [DevProject]
    channels = DevChannels

    def create_adapters(self):
        httpcom = RealHttpComAdapter(
            make_client({"url": "http://127.0.0.1:8080"}),
            channels=[DevChannels.CTRL, DevChannels.DATA],
            configs={DevChannels.CTRL: Rs422Config(baudRate=115200),
                     DevChannels.DATA: EthernetConfig(maxMessageSize=512, buffersize=1000)})
        moxa = SerialAdapter({DevChannels.BUS: SerialPort("COM6", baudrate=9600)})
        udp = UdpAdapter({DevChannels.MON: Udp(("0.0.0.0", 5002), ("192.168.1.51", 5000))})
        return {"httpcom": httpcom, "moxa": moxa, "udp": udp}

    def create_power(self):
        # CPX400DP arka panel RS-232: 9600 baud (cihazda sabit), 8N1, XON/XOFF; düz (1:1) kablo.
        # USB ile: SerialTransport("COM9") (baud önemsiz). LAN ile: TcpTransport("10.0.0.5", 9221).
        psu = Cpx400dp(transport=SerialTransport("COM8", baudrate=9600, xonxoff=True))
        return PsuPower(psu, outputs=[1], off_time=2.0,
                        defaults={1: {"voltage": 28.0, "current": 1.5, "ovp": 32.0}})

    def create_manual(self):
        return Manual(ask=popups.ask, confirm=popups.confirm)
