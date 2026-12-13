"""Lab bench 2, the classic way: the bench class makes its adapters itself (no station file needed).

The same station as stations/lab2.toml (USB Moxa + UDP), written in Python. Select it with pytest --station=lab2
(unittest: use_bench(Lab2Bench) or ASL_STATION=lab2). The project (channels, messages) and the tests do not change.
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench, SerialAdapter, SerialPort, Udp, UdpAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab2Bench(Bench):
    name = "lab2"
    projects = [ProjectBase]
    channels = MyChannels

    def create_adapters(self):
        return {
            "moxa": SerialAdapter({
                MyChannels.CONTROL: SerialPort("COM5", baudrate=115200),
                MyChannels.SER2: SerialPort("COM6", baudrate=460800, parity="E"),
            }),
            "udp": UdpAdapter({MyChannels.DIAG: Udp(("0.0.0.0", 5001), ("192.168.1.50", 5000))}),
        }
