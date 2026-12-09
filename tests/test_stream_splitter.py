"""Stream splitters (byte stream lines) and the software filter of the adapter base."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing.adapter.base import Adapter, Polled
from asl_testing.adapter.filters import matches, passes
from asl_testing.channel.framing import FixedSplitter, LengthSplitter
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase

SYNC = b"\xA5\x5A"


def packet(body: bytes, sync: bytes = SYNC) -> bytes:
    """sync + 2-byte little-endian length of the whole packet + body."""
    size = len(sync) + 2 + len(body)
    return sync + size.to_bytes(2, "little") + body


class LengthSplitterTests(unittest.TestCase):
    def setUp(self):
        self.split = LengthSplitter(sync=SYNC, length_at=2, length_size=2, max_length=100)

    def test_whole_packet(self):
        self.assertEqual(self.split.split(packet(b"abc")), [packet(b"abc")])

    def test_half_packet_waits_for_the_rest(self):
        p = packet(b"abcdef")
        self.assertEqual(self.split.split(p[:5]), [])
        self.assertEqual(self.split.pending, 5)
        self.assertEqual(self.split.split(p[5:]), [p])
        self.assertEqual(self.split.pending, 0)

    def test_two_packets_in_one_read(self):
        a, b = packet(b"a"), packet(b"bb")
        self.assertEqual(self.split.split(a + b + b[:3]), [a, b])
        self.assertEqual(self.split.split(b[3:]), [b])

    def test_bytes_before_the_sync_are_a_packet_of_their_own(self):
        p = packet(b"x")
        self.assertEqual(self.split.split(b"\x01\x02" + p), [b"\x01\x02", p])

    def test_partial_sync_at_the_end_is_kept(self):
        p = packet(b"x")
        self.assertEqual(self.split.split(b"\x01\xA5"), [b"\x01"])
        self.assertEqual(self.split.split(p[1:]), [p])

    def test_bad_length_skips_to_the_next_sync(self):
        bad = SYNC + (500).to_bytes(2, "little") + b"zz"        # above max_length
        p = packet(b"ok")
        self.assertEqual(self.split.split(bad + p), [bad, p])

    def test_without_sync_a_bad_length_drops_the_buffer(self):
        split = LengthSplitter(length_at=0, length_size=1, max_length=10)
        self.assertEqual(split.split(b"\x03ab\x03cd"), [b"\x03ab", b"\x03cd"])
        self.assertEqual(split.split(b"\x40junk"), [b"\x40junk"])
        self.assertEqual(split.split(b"\x02z"), [b"\x02z"])

    def test_length_adds_and_big_endian(self):
        split = LengthSplitter(length_at=0, length_size=2, endian="big", length_adds=2)
        self.assertEqual(split.split(b"\x00\x03abc\x00\x01d"), [b"\x00\x03abc", b"\x00\x01d"])

    def test_reset_forgets_the_kept_bytes(self):
        self.split.split(packet(b"abc")[:4])
        self.split.reset()
        self.assertEqual(self.split.pending, 0)

    def test_from_message_takes_the_length_field(self):
        split = LengthSplitter.from_message(ProjectBase, offset=2, sync=SYNC)
        self.assertEqual((split.length_at, split.length_size, split.endian), (14, 2, "little"))
        with self.assertRaises(ValueError):
            LengthSplitter.from_message(ProjectBase, field="nothing")


class FixedSplitterTests(unittest.TestCase):
    def test_fixed_size(self):
        split = FixedSplitter(3)
        self.assertEqual(split.split(b"abcdefg"), [b"abc", b"def"])
        self.assertEqual(split.split(b"hi"), [b"ghi"])

    def test_fixed_size_with_sync(self):
        split = FixedSplitter(4, sync=b"\x7E")
        self.assertEqual(split.split(b"x\x7Eabc\x7Ede"), [b"x", b"\x7Eabc"])
        self.assertEqual(split.split(b"f"), [b"\x7Edef"])


class SoftwareFilter(Adapter):
    """An adapter that keeps its filter and drops in software."""

    def send(self, channel, wire):
        return None

    def receive(self, channel):
        return Polled([])

    def apply_filter(self, channel, kind, groups):
        pass


class FilterTests(unittest.TestCase):
    def test_matches_and_kinds(self):
        groups = [[(0, 1), (1, 2)], [(0, 9)]]
        self.assertTrue(matches(groups, b"\x01\x02"))
        self.assertTrue(matches(groups, b"\x09"))
        self.assertFalse(matches(groups, b"\x01\x03"))
        self.assertFalse(matches(groups, b"\x01"))                   # too short
        self.assertTrue(passes("NONE", groups, b"\x00"))
        self.assertFalse(passes("INCLUSIVE", groups, b"\x00"))
        self.assertTrue(passes("EXCLUSIVE", groups, b"\x00"))

    def test_the_base_keeps_the_filter_of_each_channel(self):
        adapter = SoftwareFilter()
        adapter.set_filter(MyChannels.CONTROL, [[(0, 1)]])
        self.assertEqual(adapter.get_filter(MyChannels.CONTROL), ("INCLUSIVE", [[(0, 1)]]))
        self.assertEqual(adapter.get_filter(MyChannels.DIAG), ("NONE", []))
        self.assertTrue(adapter.passes(MyChannels.CONTROL, b"\x01"))
        self.assertFalse(adapter.passes(MyChannels.CONTROL, b"\x02"))
        self.assertTrue(adapter.passes(MyChannels.DIAG, b"\x02"))
        adapter.clear_filter(MyChannels.CONTROL)
        self.assertTrue(adapter.passes(MyChannels.CONTROL, b"\x02"))

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            SoftwareFilter().set_filter(MyChannels.CONTROL, [], "SOME")


if __name__ == "__main__":
    unittest.main()
