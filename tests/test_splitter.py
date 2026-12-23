"""Packets of a byte stream: StreamSplitter, LengthSplitter, and a serial line that cuts and joins messages."""

__author__ = "İsmail Baysal"

import importlib.util
import time
import unittest

from asl_testing import (Channel, ChannelSet, Comm, Direction, FakeUtsAdapter, Framing, LengthSplitter,
                         SerialAdapter, StreamSplitter, UnknownReceived)
from projects.example_project.messages import ser_report
from tests.settings import DEST, PROJECTS, SRC

SYNC = b"\xA5\x5A"


def packet(body: bytes) -> bytes:
    """sync | whole length (uint16 LE) | body"""
    return SYNC + (4 + len(body)).to_bytes(2, "little") + body


def splitter(**settings) -> LengthSplitter:
    return LengthSplitter(**{"length_at": 2, "sync": SYNC, "max_length": 64, **settings})


class LengthSplitterTests(unittest.TestCase):
    def test_a_cut_packet_is_joined_at_every_position(self):
        whole = packet(b"0123456789")
        for at in range(1, len(whole)):
            with self.subTest(at=at):
                s = splitter()
                self.assertEqual(s.split(whole[:at]), [])
                self.assertTrue(s.waiting)
                self.assertEqual(s.split(whole[at:]), [whole])
                self.assertFalse(s.waiting)

    def test_byte_by_byte(self):
        s, stream = splitter(), packet(b"one") + packet(b"three")
        self.assertEqual([p for byte in stream for p in s.split(bytes([byte]))], [packet(b"one"), packet(b"three")])

    def test_joined_packets_are_cut_and_the_unfinished_one_waits(self):
        s, a, b, c = splitter(), packet(b"a"), packet(b"bb"), packet(b"ccc")
        self.assertEqual(s.split(a + b + c[:5]), [a, b])
        self.assertEqual(s.split(c[5:]), [c])

    def test_bytes_in_front_of_the_sync_come_out_on_their_own(self):
        self.assertEqual(splitter().split(b"\x01\xA5\x02" + packet(b"x")), [b"\x01\xA5\x02", packet(b"x")])

    def test_a_sync_cut_in_two_is_kept(self):
        s, whole = splitter(), packet(b"x")
        self.assertEqual(s.split(b"\x01" + whole[:1]), [b"\x01"])
        self.assertEqual(s.split(whole[1:]), [whole])

    def test_an_impossible_length_goes_on_at_the_next_sync(self):
        for length in (0, 3, 65, 65535):
            with self.subTest(length=length):
                bad = SYNC + length.to_bytes(2, "little") + b"zz"
                self.assertEqual(splitter().split(bad + packet(b"x")), [bad, packet(b"x")])

    def test_without_sync_an_impossible_length_drops_the_buffer(self):
        s = LengthSplitter(length_at=0, max_length=64)
        self.assertEqual(s.split(b"\xFF\xFFabc"), [b"\xFF\xFFabc"])
        self.assertEqual(s.split(b"\x04\x00ab"), [b"\x04\x00ab"])

    def test_big_endian_and_a_length_that_does_not_count_the_header(self):
        s = LengthSplitter(length_at=1, endian="big", length_adds=3)
        self.assertEqual(s.split(b"\x07\x00\x02ab\x07"), [b"\x07\x00\x02ab"])
        with self.assertRaises(ValueError):
            LengthSplitter(length_at=1, endian="middle")

    def test_an_unfinished_packet_is_given_up_after_the_timeout(self):
        s, half = splitter(timeout=0.02), packet(b"0123")[:5]
        s.split(half)
        self.assertEqual(s.expired(), [])
        time.sleep(0.03)
        self.assertEqual(s.expired(), [half])
        self.assertEqual((s.expired(), s.waiting), ([], False))

    def test_reset_forgets_the_kept_bytes(self):
        s = splitter()
        s.split(packet(b"old")[:5])
        s.reset()
        self.assertEqual(s.split(packet(b"new")), [packet(b"new")])


class StreamSplitterTests(unittest.TestCase):
    def test_own_length(self):
        class Fixed3(StreamSplitter):
            def length(self, buffer):
                return 3
        s = Fixed3()
        self.assertEqual(s.split(b"abcde"), [b"abc"])
        self.assertEqual(s.split(b"f"), [b"def"])

    def test_two_channels_cannot_share_one(self):
        shared = splitter()
        with self.assertRaises(ValueError):
            class Shared(ChannelSet):
                A = Channel("a", Framing(splitter=shared))
                B = Channel("b", Framing(splitter=shared))


class ThroughCommTests(unittest.TestCase):
    """The bytes come from an adapter in pieces; the messages come out whole."""

    def setUp(self):
        for project in PROJECTS:
            project.clear_registry()
        length = ser_report.messageLength
        self.channel = Channel("ser", Framing(splitter=LengthSplitter(length_at=length.offset, max_length=64,
                                                                      timeout=0.05)))

    def open(self, adapter) -> Comm:
        comm = Comm(adapter, PROJECTS)
        self.addCleanup(comm.close)
        self.unknown = []
        comm.subscribe(UnknownReceived, self.unknown.append)
        comm.open()
        return comm

    def report(self, *values) -> bytes:
        values += (0,) * (8 - len(values))
        return ser_report(DEST, SRC, 0x51, direction=Direction.TX, channel=self.channel, count=8,
                          values=values).pack()

    def check(self, comm, write):
        rx = ser_report(DEST, SRC, 0x51, channel=self.channel)
        first, second = self.report(1), self.report(2)
        rx.has_new()
        write(first[:9])
        time.sleep(0.02)
        self.assertEqual(rx.has_new(), 0)
        write(first[9:] + second)                       # the rest and the next message in one read
        deadline = time.monotonic() + 1.0
        while len(rx.rx_history) < 2 and time.monotonic() < deadline:
            time.sleep(0.002)
        self.assertEqual([r.snapshot().values[0] for r in rx.rx_history.since(0)], [1, 2])
        self.assertEqual(self.unknown, [])

    @unittest.skipUnless(importlib.util.find_spec("serial"), "pyserial is not installed")
    def test_serial_port(self):
        adapter = SerialAdapter({self.channel: {"port": "loop://"}}, poll_interval=0.002)
        self.check(self.open(adapter), lambda data: adapter.send(self.channel, data))

    def test_any_adapter(self):
        """The splitter is the channel's: the simulation gives the same pieces the same way."""
        adapter = FakeUtsAdapter({self.channel: {"protocol": "rs422", "interface": 0}}, poll_interval=0.002)
        self.check(self.open(adapter), lambda data: adapter.inject(self.channel, data))

    def test_a_packet_that_never_ends_is_reported(self):
        adapter = FakeUtsAdapter({self.channel: {"protocol": "rs422", "interface": 0}}, poll_interval=0.002)
        self.open(adapter)
        half = self.report(1)[:9]
        adapter.inject(self.channel, half)
        deadline = time.monotonic() + 1.0
        while not self.unknown and time.monotonic() < deadline:
            time.sleep(0.002)
        self.assertEqual([event.raw for event in self.unknown], [half])

    def test_open_starts_with_an_empty_splitter(self):
        self.channel.framing.splitter.split(b"\x01\x02")
        self.open(FakeUtsAdapter({self.channel: {"protocol": "rs422", "interface": 0}}, manual=True))
        self.assertFalse(self.channel.framing.splitter.waiting)


if __name__ == "__main__":
    unittest.main()
