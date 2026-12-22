"""RxGroup: the same names and the same answers, whether one message carries the values or three."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest
from ctypes import LittleEndianStructure, c_uint8, c_uint16, c_uint32

from asl_testing import (BaseMessageStructure, Channel, ChannelSet, Comm, Convert, Direction, FakeUtsAdapter, RxGroup,
                         Signature)


class Ch(ChannelSet):
    ONE = Channel("one")
    TWO = Channel("two")


LINES = {Ch.ONE: {"protocol": "rs422", "interface": 1}, Ch.TWO: {"protocol": "rs422", "interface": 2}}


class Head(BaseMessageStructure, endian="little"):
    _fields_ = [("messageId", c_uint32)]
    _signature = Signature("messageId")
    _channel = Ch.ONE


class Nav(LittleEndianStructure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("speed", c_uint16)]


class whole(Head):
    _fields_ = [("mode", c_uint8), ("temp", c_uint16), ("volts", c_uint16 * 4), ("nav", Nav), ("serial", c_uint32)]


class part_1(Head):
    _fields_ = [("op_state", c_uint8), ("speed", c_uint16)]


class part_2(Head):
    _fields_ = [("temp_raw", c_uint16), ("volt_lo", c_uint16 * 2)]
    _channel = Ch.TWO


class part_3(Head):
    _fields_ = [("volt_hi", c_uint16 * 2)]


class Status(RxGroup):
    mode: int
    temp: float
    volts: list
    speed: int
    serial: int


def one():
    return Status(whole(messageId=1), names={"speed": "nav.speed"})


def three():
    return Status(part_1(messageId=1), part_2(messageId=2), part_3(messageId=3), missing=["serial"],
                  names={"mode": "op_state", "temp": Convert("temp_raw", lambda v: v / 10),
                         "volts": ["volt_lo", "volt_hi"]})


class GroupCase(unittest.TestCase):
    def setUp(self):
        Head.clear_registry()
        self.adapter = FakeUtsAdapter(LINES, poll_interval=0.002)
        self.comm = Comm(self.adapter, [Head])
        self.comm.open()
        self.addCleanup(self.comm.close)

    def arrive(self, msg, **values):
        """A packet of msg arrives; returns when it is in the history."""
        packet = msg.snapshot()
        for name, value in values.items():
            setattr(packet, name, value)
        mark = msg.rx_history.mark()
        self.adapter.inject(msg.channel, bytes(packet))
        self.assertIsNotNone(msg.rx_history.wait_for(lambda m: True, mark, 1.0))

    def cycle(self, group, mode, temp=20):
        if len(group.messages) == 1:
            self.arrive(group.messages[0], mode=mode, temp=temp, volts=(5, 6, 7, 8), nav=Nav(10))
        else:
            a, b, c = group.messages
            self.arrive(a, op_state=mode, speed=10)
            self.arrive(b, temp_raw=temp * 10, volt_lo=(5, 6))
            self.arrive(c, volt_hi=(7, 8))


class SameAnswerTests(GroupCase):
    def answers(self, make):
        Head.clear_registry()
        group = make()
        for mode in (0, 0, 1, 1, 2, 2, 2):
            self.cycle(group, mode, temp=20 + mode)
        first, last = group.history.first(mode=1), group.history.first(mode=2)
        both = group.history.first(lambda s: s.mode == 2 and s.temp == 22 and max(s.volts) == 8)
        return {"now": (group.mode, group.temp, group.volts, group.speed),
                "changes": group.history.changes("mode"), "order": first.seq < last.seq,
                "counts": [len(group.history.where(mode=m)) for m in (0, 1, 2, 3)],
                "speed": last.snapshot().speed, "volts": both.snapshot().volts,
                "tuple": group.history.first(volts=(5, 6, 7, 8)) is not None,
                "after": group.history.changes("mode", after=first.seq), "never": group.history.first(mode=9)}

    def test_one_message_or_three(self):
        a, b = self.answers(one), self.answers(three)
        self.assertEqual(a, b)
        self.assertEqual((a["now"], a["changes"], a["counts"], a["after"]),
                         ((2, 22, [5, 6, 7, 8], 10), [0, 1, 2], [2, 2, 3, 0], [1, 2]))


class WaitTests(GroupCase):
    def test_an_old_value_does_not_count(self):
        group = three()
        self.cycle(group, 2)
        mark = group.messages[2].rx_history.mark()
        self.arrive(group.messages[1], temp_raw=300)            # new packets, but none with the mode
        self.assertIsNone(group.wait(mode=2, after=mark, timeout=0.05))
        self.assertIsNone(group.wait(lambda s: s.mode == 2 and s.temp == 30, after=mark, timeout=0.05))
        self.arrive(group.messages[0], op_state=2)
        rec = group.wait(lambda s: s.mode == 2 and s.temp == 30, after=mark, timeout=1.0)
        self.assertEqual((rec.snapshot().temp, rec.snapshot().volts), (30, [5, 6, 7, 8]))  # volts: from before the mark

    def test_wait_wakes_on_a_later_packet(self):
        for make in (one, three):
            with self.subTest(make.__name__):
                Head.clear_registry()
                group = make()
                timer = threading.Timer(0.05, self.cycle, (group, 4))
                timer.start()
                self.assertEqual(group.wait(mode=4, timeout=1.0).snapshot().mode, 4)
                timer.join()

    def test_a_wrong_name_is_an_error_at_once(self):
        group = three()
        t0 = time.monotonic()
        with self.assertRaisesRegex(AttributeError, "no 'mod'.*mode, temp"):
            group.wait(mod=1, timeout=5)
        with self.assertRaisesRegex(AttributeError, r'@variant\(has='):
            group.wait(serial=1, timeout=5)
        with self.assertRaisesRegex(AttributeError, "no 'mod'"):
            group.history.changes("mod")
        with self.assertRaisesRegex(TypeError, "condition"):
            group.wait(timeout=5)
        self.assertLess(time.monotonic() - t0, 1)
        self.cycle(group, 1)
        with self.assertRaisesRegex(AttributeError, "no 'mod'"):
            group.history.first(lambda s: s.mod == 1)

    def test_read_only_and_not_received_yet(self):
        group = three()
        with self.assertRaisesRegex(AttributeError, "read only"):
            group.mode = 1
        self.arrive(group.messages[0], op_state=1)
        values = group.history.first(mode=1).snapshot()
        self.assertEqual(repr(values), "Status(mode=1, temp=-, volts=-, speed=0)")
        with self.assertRaisesRegex(LookupError, "part_2 has not been received"):
            values.temp


class NameTests(GroupCase):
    def test_every_mistake_is_listed(self):
        group = Status(part_1(messageId=1), part_2(messageId=2), names={"mode": "state", "tempp": "temp_raw"},
                       missing=["serial", "nothing"])
        text = "\n".join(group.problems())
        for part in ("mode: no field 'state' in part_1, part_2", "temp: no field 'temp'", "volts: no field",
                     "tempp: not a name", "nothing: not a name"):
            self.assertIn(part, text)
        self.assertNotIn("Status.speed", text)
        for make in (one, three):
            Head.clear_registry()
            self.assertEqual(make().problems(), [])

    def test_a_field_in_two_messages_names_its_message(self):
        class Pair(RxGroup):
            left: int
            right: int

        a, b = part_3(messageId=3), part_3(messageId=4)
        self.assertIn("more than one message", Pair(a, b, names={"left": "volt_hi", "right": (b, "volt_hi")}).problems()[0])
        pair = Pair(a, b, names={"left": (a, "volt_hi"), "right": (b, "volt_hi")})
        self.assertEqual(pair.problems(), [])
        self.arrive(b, volt_hi=(1, 2))
        self.assertEqual((pair.left, pair.right), ([0, 0], [1, 2]))

    def test_names_that_are_taken(self):
        class Bad(RxGroup):
            wait: int
            after: int
            mode: int = 0

        text = "\n".join(Bad(whole(messageId=1), names={"wait": "temp", "after": "temp"}).problems())
        for part in ("wait: the name is taken", "after: the name is taken", "mode: write only the type"):
            self.assertIn(part, text)

    def test_a_sent_message_is_not_a_part(self):
        group = Status(whole(messageId=1, direction=Direction.TX), names={"speed": "nav.speed"})
        self.assertIn("whole is not received", group.problems()[0])
        with self.assertRaises(TypeError):
            Status()


if __name__ == "__main__":
    unittest.main()
