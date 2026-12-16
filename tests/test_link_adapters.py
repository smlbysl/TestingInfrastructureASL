"""SerialAdapter (pyserial loop://) and UdpAdapter (localhost); a UTS and a UDP adapter at the same time."""

__author__ = "İsmail Baysal"

import importlib.util
import socket
import time
import unittest

from asl_testing import AdapterError, AdapterSet, Comm, Direction, FakeUtsAdapter, SerialAdapter, UdpAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.lines import UTS_LINES
from projects.example_project.messages import bambaşka, comut, ser_report
from tests.settings import DEST, PROJECTS, SRC

CONTROL, DIAG, SER2 = MyChannels.CONTROL, MyChannels.DIAG, MyChannels.SER2
HAS_SERIAL = importlib.util.find_spec("serial") is not None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Peer:
    """The device on the other end of a UDP line."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(1.0)
        self.port = self.sock.getsockname()[1]

    def receive(self) -> bytes:
        return self.sock.recvfrom(65535)[0]

    def send(self, data: bytes, port: int) -> None:
        self.sock.sendto(data, ("127.0.0.1", port))

    def close(self) -> None:
        self.sock.close()


def open_comm(test, adapter) -> Comm:
    for project in PROJECTS:
        project.clear_registry()
    comm = Comm(adapter, PROJECTS)
    comm.open()
    test.addCleanup(comm.close)
    return comm


class LineRuleTests(unittest.TestCase):
    def test_udp_line_needs_its_settings(self):
        with self.assertRaises(ValueError):
            UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": 5000}})                   # no local_port
        with self.assertRaises(ValueError):
            UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": 5000, "local_port": 1, "baudrate": 9600}})

    def test_one_local_port_is_one_channel(self):
        with self.assertRaises(ValueError):
            UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": 5000, "local_port": 6000},
                        CONTROL: {"ip": "127.0.0.1", "port": 5001, "local_port": 6000}})

    def test_serial_line_needs_a_port_and_one_port_is_one_channel(self):
        with self.assertRaises(ValueError):
            SerialAdapter({SER2: {"baudrate": 9600}})
        with self.assertRaises(ValueError):
            SerialAdapter({SER2: {"port": "COM5"}, CONTROL: {"port": "COM5"}})

    def test_send_before_open_is_an_error(self):
        adapter = UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": 5000, "local_port": free_port()}})
        with self.assertRaises(AdapterError):
            adapter.send(DIAG, b"\x01")


class UdpTests(unittest.TestCase):
    def setUp(self):
        self.peer = Peer()
        self.addCleanup(self.peer.close)
        self.local_port = free_port()
        self.adapter = UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": self.peer.port, "local_port": self.local_port,
                                          "local_ip": "127.0.0.1"}}, poll_interval=0.002)

    def test_send_and_receive_through_comm(self):
        comm = open_comm(self, self.adapter)
        self.assertTrue(comm.send(bambaşka(0x07, SRC, 0x40, direction=Direction.TX)))
        self.assertEqual(self.peer.receive()[:2], b"\x55\xAA")                  # the header is on the line
        diag = bambaşka(0x07, SRC, 0x40)
        diag.has_new()
        reply = bambaşka(0x07, SRC, 0x40, direction=Direction.TX, request=(5, 6, 7, 8))
        self.peer.send(DIAG.framing.envelope.on_send(reply.pack()), self.local_port)
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertEqual(list(diag.request), [5, 6, 7, 8])

    def test_close_frees_the_port(self):
        comm = open_comm(self, self.adapter)
        comm.close()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", self.local_port))                          # free again

    def test_port_in_use_stops_the_open(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busy:
            busy.bind(("127.0.0.1", self.local_port))
            with self.assertRaises(AdapterError):
                Comm(self.adapter, PROJECTS).open()


@unittest.skipUnless(HAS_SERIAL, "pyserial is not installed")
class SerialTests(unittest.TestCase):
    def test_loop_port_brings_back_what_was_sent(self):
        adapter = SerialAdapter({SER2: {"port": "loop://", "baudrate": 115200}}, poll_interval=0.002)
        comm = open_comm(self, adapter)
        report = ser_report(DEST, SRC, 0x51)
        report.has_new()
        adapter.send(SER2, ser_report(DEST, SRC, 0x51, direction=Direction.TX, count=2,
                                      values=(3, 4, 0, 0, 0, 0, 0, 0)).pack())
        self.assertEqual(comm.wait_new(report, timeout=1.0), 1)
        self.assertEqual(list(report.values)[:2], [3, 4])

    def test_manual_serial_is_read_by_comm_receive(self):
        adapter = SerialAdapter({SER2: {"port": "loop://"}}, manual=True)
        comm = open_comm(self, adapter)
        adapter.send(SER2, b"\x01\x02")
        time.sleep(0.01)
        self.assertEqual([frame.wire for frame in comm.receive(SER2)], [b"\x01\x02"])


class UtsAndUdpTogetherTests(unittest.TestCase):
    def test_control_on_uts_and_diag_on_udp(self):
        peer = Peer()
        self.addCleanup(peer.close)
        local_port = free_port()
        uts = FakeUtsAdapter({CONTROL: UTS_LINES[CONTROL]}, poll_interval=0.002)
        udp = UdpAdapter({DIAG: {"ip": "127.0.0.1", "port": peer.port, "local_port": local_port,
                                 "local_ip": "127.0.0.1"}}, poll_interval=0.002)
        comm = open_comm(self, AdapterSet([uts, udp]))

        self.assertTrue(comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX)))
        self.assertTrue(comm.send(bambaşka(0x07, SRC, 0x40, direction=Direction.TX)))
        self.assertEqual([(p, i) for p, i, _ in uts.posted], [("serials", 0)])
        self.assertEqual(peer.receive()[:2], b"\x55\xAA")

        status, diag = comut(DEST, SRC, 0x20), bambaşka(0x07, SRC, 0x40)
        status.has_new(), diag.has_new()
        uts.inject(CONTROL, comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
        peer.send(DIAG.framing.envelope.on_send(bambaşka(0x07, SRC, 0x40, direction=Direction.TX).pack()), local_port)
        self.assertEqual(comm.wait_new(status, timeout=1.0), 1)
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)


if __name__ == "__main__":
    unittest.main()
