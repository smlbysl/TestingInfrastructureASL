"""SerialAdapter with pyserial's loop:// port (what is written comes back): no hardware."""

__author__ = "İsmail Baysal"

import unittest
from types import SimpleNamespace
from unittest import mock

from asl_testing.adapter.base import AdapterError
from asl_testing.channel.channel import ChannelSet, Rs422Channel
from asl_testing.channel.framing import Framing, LengthSplitter
from tests.test_udp_adapter import Sink

try:
    import serial                                       # noqa: F401
except ImportError:                                     # pyserial is optional
    serial = None

from asl_testing.adapter.link import SerialAdapter, SerialPort

SYNC = b"\xA5\x5A"


class SerialChannels(ChannelSet):
    RAW = Rs422Channel(20)
    FRAMED = Rs422Channel(21, Framing(stream=LengthSplitter(sync=SYNC, length_at=2, length_size=1)))


@unittest.skipIf(serial is None, "pyserial is not installed")
class SerialAdapterTests(unittest.TestCase):
    def open(self, ports):
        adapter = SerialAdapter(ports)
        self.sink = Sink()
        adapter.open(self.sink)
        self.addCleanup(adapter.close)
        return adapter

    def test_written_bytes_come_back(self):
        adapter = self.open({SerialChannels.RAW: SerialPort("loop://", baudrate=9600)})
        adapter.send(SerialChannels.RAW, b"abc")
        self.assertEqual(b"".join(d for _, d in self.sink.wait(1)), b"abc")
        self.assertEqual(adapter._threads[0].name, "Link-RAW")

    def test_stream_is_cut_into_packets(self):
        adapter = self.open({SerialChannels.FRAMED: SerialPort("loop://")})
        first = SYNC + b"\x04x"
        second = SYNC + b"\x05yz"
        adapter.send(SerialChannels.FRAMED, b"\x00" + first + second[:2])        # garbage, one and a half
        adapter.send(SerialChannels.FRAMED, second[2:])
        packets = [d for _, d in self.sink.wait(3)]
        self.assertEqual(packets, [b"\x00", first, second])

    def test_config_changes_the_open_port(self):
        adapter = self.open({SerialChannels.RAW: SerialPort("loop://", baudrate=9600)})
        adapter.set_config(SerialChannels.RAW, baudrate=460800, parity="E")
        self.assertEqual(adapter.get_config(SerialChannels.RAW)["baudrate"], 460800)
        self.assertEqual(adapter._conns["loop://"].parity, "E")
        with self.assertRaises(AdapterError):
            adapter.set_config(SerialChannels.RAW, speed=1)

    def test_one_port_is_one_channel(self):
        with self.assertRaises(ValueError):
            SerialAdapter({SerialChannels.RAW: SerialPort("COM5"), SerialChannels.FRAMED: SerialPort("COM5")})

    def test_a_port_that_does_not_exist(self):
        adapter = SerialAdapter({SerialChannels.RAW: SerialPort("/dev/no-such-port")})
        with self.assertRaises(AdapterError):
            adapter.open(Sink())


class FindTests(unittest.TestCase):
    PORTS = [SimpleNamespace(device="COM8", serial_number="TA1234B", location="1-2:1.1"),
             SimpleNamespace(device="COM7", serial_number="TA1234A", location="1-2:1.0"),
             SimpleNamespace(device="COM3", serial_number="OTHER", location="1-1")]

    def test_find_by_serial_number_and_place(self):
        with mock.patch("asl_testing.adapter.link.serial_port._list_ports", return_value=self.PORTS):
            self.assertEqual(SerialPort.find(serial="TA1234", index=1).device(), "COM7")
            self.assertEqual(SerialPort.find(serial="TA1234", index=2, baudrate=9600).device(), "COM8")
            with self.assertRaises(AdapterError):
                SerialPort.find(serial="TA1234", index=3).device()

    def test_found_ports_are_told_apart(self):
        a, b = SerialPort.find(serial="TA1234", index=1), SerialPort.find(serial="TA1234", index=2)
        SerialAdapter({SerialChannels.RAW: a, SerialChannels.FRAMED: b})          # no ValueError


@unittest.skipIf(serial is None, "pyserial is not installed")
class ProjectOnSerialTests(unittest.TestCase):
    """The example project on a serial line (loop://): messages written come back whole, also in pieces."""

    def test_messages_over_loop(self):
        from asl_testing import Comm, Direction, Timing
        from projects.example_project.channels import MyChannels
        from projects.example_project.header import ProjectBase
        from projects.example_project.messages import comut
        from tests.settings import DEST, SRC

        adapter = SerialAdapter({MyChannels.CONTROL: SerialPort("loop://")})
        comm = Comm(adapter, [ProjectBase])
        comm.open()
        self.addCleanup(comm.close)
        status = comut(DEST, SRC, 0x20, rx=Timing(1.0))
        status.has_new()
        wire = comut(DEST, SRC, 0x20, direction=Direction.TX).pack()
        conn = adapter._conns["loop://"]
        conn.write(wire[:7])                                      # half a packet, then the rest and a second one
        conn.write(wire[7:] + wire)
        count = comm.wait_new(status, timeout=1.0)
        if count < 2:
            count += comm.wait_new(status, timeout=1.0)
        self.assertEqual(count, 2)
        self.assertEqual(comm.unknown, [])
