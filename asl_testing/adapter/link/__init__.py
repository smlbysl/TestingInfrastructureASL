"""Link adapters: reach the device directly, without HttpCom.

    SerialAdapter   serial line: a USB Moxa (each port is a COM port) or a serial port of the PC (pyserial)
    UdpAdapter      Ethernet, UDP

Both read by themselves (one thread per port), give host times and filter in software.
"""

__author__ = "İsmail Baysal"

from asl_testing.adapter.link.base import LinkAdapter
from asl_testing.adapter.link.serial_port import SerialAdapter, SerialPort
from asl_testing.adapter.link.udp import Udp, UdpAdapter

__all__ = ["LinkAdapter", "SerialAdapter", "SerialPort", "Udp", "UdpAdapter"]
