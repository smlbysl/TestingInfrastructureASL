"""Unit tests of channels and framing: no threads, no UTS."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import Channel, ChannelSet, Framing
from asl_testing.channel.channel import check_channels
from projects.example_project.framing import EthHeader


class ChannelRuleTests(unittest.TestCase):
    def test_one_name_is_one_channel(self):
        for second in (Channel("ethernet.p1"), Channel("ethernet.p1", Framing(envelope=EthHeader()))):
            with self.subTest(second=second), self.assertRaises(ValueError):
                check_channels([Channel("ethernet.p1"), second])

    def test_the_same_channel_twice_is_one_channel(self):
        ch = Channel("rs422.p1")
        check_channels([ch, ch])

    def test_rule_is_checked_when_the_set_is_defined(self):
        with self.assertRaises(ValueError):
            class Twice(ChannelSet):
                A = Channel("rs422.p3")
                B = Channel("rs422.p3")

    def test_a_channel_needs_a_name(self):
        for name in ("", 3, None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                Channel(name)


class ChannelTests(unittest.TestCase):
    def test_the_name_is_free_and_not_read(self):
        ch = Channel("whatever name")
        self.assertEqual((str(ch), ch.name), ("whatever name", "whatever name"))

    def test_byte_order_given_with_the_channel(self):
        ch = Channel("mil1553.p4", byte_order="big")
        self.assertEqual((ch.byte_order, str(ch)), ("big", "mil1553.p4"))
        self.assertEqual(Channel("mil1553.p5").byte_order, "little")

    def test_set_lists_its_channels(self):
        class Set(ChannelSet):
            A = Channel("a")
            B = Channel("b")
        self.assertEqual([str(ch) for ch in Set.all()], ["a", "b"])


class EthHeaderTests(unittest.TestCase):
    def test_roundtrip(self):
        header = EthHeader()
        self.assertEqual(header.on_receive(header.on_send(b"abc")), b"abc")

    def test_foreign_packet_is_not_accepted(self):
        self.assertIsNone(EthHeader().on_receive(bytes(10)))


if __name__ == "__main__":
    unittest.main()
