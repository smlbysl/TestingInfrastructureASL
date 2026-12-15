"""Bench'ler: iki yol, aynı proje ve aynı testler.

1. İstasyon dosyası (TOML): adaptörleri ve güç kaynağını dosya kurar, DevBench yalnızca dosyanın
   veremediğini ekler (operatör). pyproject.toml [tool.asl] bench = "dev.benches:DevBench" ile her istasyonun bench'idir.
       pytest --station=lab2           unittest: ASL_STATION=lab2

2. Klasik: Bench alt sınıfı adaptörlerini kendisi kurar (ClassicLab2Bench), istasyon dosyası gerekmez.
       pytest --station=classic-lab2     unittest: use_bench(ClassicLab2Bench)
"""

from asl_testing import Bench, SerialAdapter, SerialPort, Udp, UdpAdapter
from asl_testing.bench.manual import Manual
from asl_testing.bench.power import PsuPower
from asl_testing.psu import Cpx400dp, TcpTransport
from dev.channels import DevChannels
from dev.project import DevProject


# ---------------------------------------------------------------- 1. istasyon dosyasından

class DevBench(Bench):
    """Adaptörler ve güç kaynağı istasyon dosyasından (create_adapters / create_power yazılmaz): [power] varsa
    o güç kaynağı, yoksa operatör (ManualPower). sim istasyonunda operatör sorulara hemen Evet der."""
    name = "dev"
    station = "sim"                                  # varsayılan; --station / ASL_STATION başkasını seçer

    def create_manual(self):
        return Manual.auto() if self.station.name == "sim" else super().create_manual()


# ---------------------------------------------------------------- 2. klasik: adaptörler sınıfta

class ClassicLab2Bench(Bench):
    """stations/lab2.toml ile aynı istasyon, Python'da: USB Moxa'nın iki portu + iki UDP hattı."""
    name = "classic-lab2"
    projects = [DevProject]
    channels = DevChannels

    def create_adapters(self):
        return {
            "moxa": SerialAdapter({
                DevChannels.CONTROL: SerialPort("COM5", baudrate=115200),            # Moxa port 1 (RS-422)
                DevChannels.BUS: SerialPort("COM6", baudrate=9600),                  # Moxa port 2 (RS-485)
            }),
            "udp": UdpAdapter({
                DevChannels.DIAG: Udp(("0.0.0.0", 5001), ("192.168.1.50", 5000)),
                DevChannels.MONITOR: Udp(("0.0.0.0", 5002), ("192.168.1.51", 5000)),
            }),
        }

    def create_power(self):
        """stations/lab2.toml [power] ile aynı: CPX400DP, LAN, iki çıkış, açılışta yazılan değerler."""
        psu = Cpx400dp(transport=TcpTransport("10.0.0.5", 9221))
        return PsuPower(psu, outputs=[1, 2], off_time=2.0, defaults={
            1: {"voltage": 28.0, "current": 1.5, "ovp": 32.0},
            2: {"voltage": 12.0, "current": 0.5},
        })
