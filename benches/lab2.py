"""Lab bench 2: the example project without HttpCom: serial channels on a USB Moxa, Ethernet over UDP.

Which channel goes through which adapter is said here, in the constructors of the adapters; the project
(channels, messages) and the tests do not change. Select it with pytest --bench=lab2 (ASL_BENCH=lab2).

    CONTROL, SER2   USB Moxa, 2 ports (Windows: COM5, COM6; or SerialPort.find(serial=..., index=...))
    DIAG            Ethernet, UDP: PC port 5001 <-> device 192.168.1.50:5000

Ports and addresses are of this station; change them here (or read them from a station table).
A serial line is a byte stream: the channels of the project used here need a stream splitter
(Framing(stream=LengthSplitter(...))); without one every read is handed on as one packet.
"""

__author__ = "İsmail Baysal"

from asl_testing import Bench, SerialAdapter, SerialPort, Udp, UdpAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lab2Bench(Bench):
    name = "lab2"
    projects = [ProjectBase]

    def adapters(self):
        return {
            "moxa": SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200),
                                   MyChannels.SER2:    SerialPort("COM6", baudrate=460800, parity="E")}),
            "udp":  UdpAdapter({MyChannels.DIAG: Udp(local=("0.0.0.0", 5001), remote=("192.168.1.50", 5000))}),
        }
