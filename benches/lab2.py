"""Lab bench 2: the example project without HttpCom: serial channels on a USB Moxa, Ethernet over UDP.

The bench writes no adapters(): the station file stations/lab2.toml says which driver carries each interface
(rs422.0 -> COM5, rs422.2 -> COM6, ethernet.1 -> UDP). The project (channels, messages) and the tests do not
change. Select it with pytest --station=lab2 (ASL_STATION=lab2).
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab2Bench(Bench):
    name = "lab2"
    projects = [ProjectBase]
    channels = MyChannels
    default_station = "lab2"
