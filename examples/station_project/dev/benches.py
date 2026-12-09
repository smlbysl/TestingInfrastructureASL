"""Bench'ler: iki yol, aynı proje ve aynı testler.

1. İstasyon dosyası (TOML): adaptörleri dosya kurar, DevBench yalnızca dosyanın veremediğini ekler (güç,
   operatör). pyproject.toml [tool.asl] bench = "dev.benches:DevBench" ile her istasyonun bench'idir.
       pytest --station=lab2           unittest: ASL_STATION=lab2

2. Klasik: Bench alt sınıfı adaptörlerini kendisi kurar (ClassicLab2Bench), istasyon dosyası gerekmez.
       pytest --bench=classic-lab2     unittest: use_bench(ClassicLab2Bench)
"""

from asl_testing import Bench, SerialAdapter, SerialPort, Udp, UdpAdapter
from asl_testing.manual import Manual
from asl_testing.power import PsuPower
from dev.channels import DevChannels
from dev.project import DevProject


class LabPsu:
    """Laboratuvarın güç kaynağı sürücüsü (yer tutucu): output(True / False)."""

    def __init__(self, address: str):
        self.address = address

    def output(self, on: bool) -> None:
        raise NotImplementedError(f"LabPsu({self.address}).output: güç kaynağı sürücüsünü buraya yazın")


# ---------------------------------------------------------------- 1. istasyon dosyasından

class DevBench(Bench):
    """Adaptörler istasyon dosyasından (create_adapters yazılmaz). Güç: dosyada [psu] varsa PSU, yoksa
    operatör (ManualPower). sim istasyonunda operatör sorulara hemen Evet der."""
    name = "dev"
    station = "sim"                                  # varsayılan; --station / ASL_STATION başkasını seçer

    def create_manual(self):
        return Manual.auto() if self.station.name == "sim" else super().create_manual()

    def create_power(self):
        psu = self.station.psu
        return PsuPower(LabPsu(psu["address"])) if psu else super().create_power()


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
