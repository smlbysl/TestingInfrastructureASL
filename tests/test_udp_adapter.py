"""UdpAdapter on 127.0.0.1: send, read, shared port, software filter, through Comm."""

__author__ = "İsmail Baysal"

import socket
import threading
import time
import unittest

from asl_testing import Comm
from asl_testing.adapter.base import AdapterError
from asl_testing.adapter.link import LinkAdapter, Udp, UdpAdapter
from asl_testing.channel.channel import ChannelSet, EthernetChannel
from asl_testing.channel.framing import Framing, LengthSplitter

LOCAL = "127.0.0.1"


class UdpChannels(ChannelSet):
    A = EthernetChannel(10)
    B = EthernetChannel(11)
    S = EthernetChannel(12, Framing(stream=LengthSplitter(length_at=0, length_size=1)))


class Sink:
    """Records what the adapter gives the frame."""

    def __init__(self):
        self.packets = []
        self.failed = []
        self.event = threading.Event()

    def deliver(self, channel, polled):
        for received in polled.received:
            self.packets.append((channel, received.data))
        self.event.set()

    def fail(self, channel, error):
        self.failed.append((channel, error))
        self.event.set()

    def wait(self, count, timeout=2.0):
        end = time.monotonic() + timeout
        while len(self.packets) < count and time.monotonic() < end:
            time.sleep(0.005)
        return self.packets


class Device:
    """The other end: a UDP socket on 127.0.0.1."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((LOCAL, 0))
        self.sock.settimeout(2.0)
        self.address = self.sock.getsockname()

    def close(self):
        self.sock.close()


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((LOCAL, 0))
        return s.getsockname()[1]


class UdpAdapterTests(unittest.TestCase):
    def setUp(self):
        self.dev = Device()
        self.dev2 = Device()
        self.addCleanup(self.dev.close)
        self.addCleanup(self.dev2.close)

    def adapter(self, ports):
        adapter = UdpAdapter(ports)
        self.sink = Sink()
        adapter.open(self.sink)
        self.addCleanup(adapter.close)
        return adapter

    def test_send_and_read(self):
        port = free_port()
        adapter = self.adapter({UdpChannels.A: Udp((LOCAL, port), self.dev.address)})
        sent = adapter.send(UdpChannels.A, b"hello")
        self.assertAlmostEqual(sent, time.time(), delta=1.0)
        data, source = self.dev.sock.recvfrom(100)
        self.assertEqual((data, source[1]), (b"hello", port))
        self.dev.sock.sendto(b"answer", (LOCAL, port))
        self.assertEqual(self.sink.wait(1), [(UdpChannels.A, b"answer")])
        self.assertTrue(adapter.reads(UdpChannels.A))
        self.assertFalse(adapter.reads(UdpChannels.B))
        self.assertTrue(adapter.host_clock)

    def test_shared_port_routes_by_sender(self):
        port = free_port()
        adapter = self.adapter({UdpChannels.A: Udp((LOCAL, port), self.dev.address),
                                UdpChannels.B: Udp((LOCAL, port), self.dev2.address)})
        self.dev2.sock.sendto(b"from-2", (LOCAL, port))
        self.dev.sock.sendto(b"from-1", (LOCAL, port))
        packets = self.sink.wait(2)
        self.assertCountEqual(packets, [(UdpChannels.A, b"from-1"), (UdpChannels.B, b"from-2")])
        self.assertEqual([t.name for t in adapter._threads], ["Link-A+B"])

    def test_same_port_and_remote_twice_is_refused(self):
        with self.assertRaises(ValueError):
            UdpAdapter({UdpChannels.A: Udp((LOCAL, 7000), self.dev.address),
                        UdpChannels.B: Udp((LOCAL, 7000), self.dev.address)})

    def test_software_filter(self):
        port = free_port()
        adapter = self.adapter({UdpChannels.A: Udp((LOCAL, port), self.dev.address)})
        adapter.set_filter(UdpChannels.A, [[(0, 0x01)]])
        self.dev.sock.sendto(b"\x02drop", (LOCAL, port))
        self.dev.sock.sendto(b"\x01keep", (LOCAL, port))
        self.assertEqual(self.sink.wait(1), [(UdpChannels.A, b"\x01keep")])
        self.assertEqual(adapter.filtered(UdpChannels.A), 1)
        self.assertEqual(adapter.get_filter(UdpChannels.A), ("INCLUSIVE", [[(0, 1)]]))

    def test_stream_splitter_of_the_channel(self):
        port = free_port()
        self.adapter({UdpChannels.S: Udp((LOCAL, port), self.dev.address)})
        self.dev.sock.sendto(b"\x02a\x03bc", (LOCAL, port))
        self.assertEqual(self.sink.wait(2), [(UdpChannels.S, b"\x02a"), (UdpChannels.S, b"\x03bc")])

    def test_errors(self):
        adapter = UdpAdapter({UdpChannels.A: Udp((LOCAL, free_port()), self.dev.address)})
        with self.assertRaises(AdapterError):
            adapter.send(UdpChannels.A, b"x")                       # not open
        with self.assertRaises(AdapterError):
            adapter.receive(UdpChannels.A)                          # no manual reading
        busy = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        busy.bind((LOCAL, 0))
        self.addCleanup(busy.close)
        taken = UdpAdapter({UdpChannels.A: Udp((LOCAL, free_port()), self.dev.address),
                            UdpChannels.B: Udp(busy.getsockname(), self.dev.address)})
        with self.assertRaises(AdapterError):
            taken.open(Sink())
        self.assertEqual(taken._conns, {})                          # the opened port was closed again


class LostPort(LinkAdapter):
    """A port whose reads fail until it is opened again."""

    reopen_interval = 0.05

    def __init__(self, ports):
        super().__init__(ports)
        self.opened = 0
        self.fail_reads = 0

    def connect(self, settings):
        self.opened += 1
        return object()

    def read(self, conn):
        if self.fail_reads:
            self.fail_reads -= 1
            raise OSError("device removed")
        time.sleep(0.01)
        return []

    def write(self, conn, settings, wire):
        pass


class LostPortTests(unittest.TestCase):
    def test_a_lost_port_is_reported_and_opened_again(self):
        adapter = LostPort({UdpChannels.A: "PORT1"})
        sink = Sink()
        adapter.open(sink)
        self.addCleanup(adapter.close)
        adapter.fail_reads = 1
        sink.event.wait(1.0)
        self.assertEqual(len(sink.failed), 1)
        end = time.monotonic() + 1.0
        while adapter.opened < 2 and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual(adapter.opened, 2)
        self.assertIsNotNone(adapter.send(UdpChannels.A, b"x"))

    def test_one_port_is_one_channel(self):
        with self.assertRaises(ValueError):
            LostPort({UdpChannels.A: "PORT1", UdpChannels.B: "PORT1"})


class CommOverUdpTests(unittest.TestCase):
    """Comm does not change: a message on a UDP channel goes out and comes back as a message."""

    def test_comm_on_a_udp_adapter(self):
        from asl_testing import Direction, Timing
        from projects.example_project.header import ProjectBase
        from projects.example_project.channels import MyChannels
        from projects.example_project.messages import comut
        from tests.settings import DEST, SRC

        dev = Device()
        self.addCleanup(dev.close)
        port = free_port()
        comm = Comm(UdpAdapter({MyChannels.CONTROL: Udp((LOCAL, port), dev.address)}), [ProjectBase])
        comm.open()
        self.addCleanup(comm.close)
        status = comut(DEST, SRC, 0x20, rx=Timing(1.0))
        status.has_new()
        cmd = comut(SRC, DEST, 0x21, direction=Direction.TX)
        self.assertTrue(comm.send(cmd))
        wire, _ = dev.sock.recvfrom(1000)
        self.assertEqual((len(wire), wire[:12]), (len(bytes(cmd)), bytes(cmd)[:12]))     # counter differs
        dev.sock.sendto(comut(DEST, SRC, 0x20, direction=Direction.TX).pack(), (LOCAL, port))
        self.assertEqual(comm.wait_new(status, timeout=1.0), 1)
