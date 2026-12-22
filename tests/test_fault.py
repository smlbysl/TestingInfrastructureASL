"""Fault injection: msg.inject(Fault...) changes the bytes of the next send(s), after pack(), before the envelope."""

__author__ = "İsmail Baysal"

import csv
import tempfile
import time
import unittest
from ctypes import c_uint8, c_uint32
from pathlib import Path

from asl_testing import (BaseMessageStructure, Bench, Channel, ChannelSet, Direction, Fault, MessageSent, Node, Signals,
                         Signature, Station, Timing, TxGroup, Variant, on)
from asl_testing.report.html import read_traffic
from asl_testing.services.monitor.recorder import Recorder
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut, diag_log
from projects.example_project.types import CRC16
from tests.base import CommTestCase
from tests.settings import DEST, SRC

ROOT = Path(__file__).resolve().parents[1]


def tx(**kw):
    return comut(SRC, DEST, 0x21, direction=Direction.TX, **kw)


def crc_ok(raw: bytes) -> bool:
    field = CRC16()
    field.val = field.compute(raw[:-2])
    return raw[-2:] == memoryview(field).tobytes()


class BytesTests(CommTestCase):
    def setUp(self):
        super().setUp()
        self.events = []
        self.comm.subscribe(MessageSent, self.events.append)

    def sent(self, msg) -> MessageSent:
        """The event of one send."""
        before = len(self.events)
        self.assertTrue(self.comm.send(msg))
        end = time.monotonic() + self.timeout
        while len(self.events) == before and time.monotonic() < end:
            time.sleep(0.002)
        return self.events[before]

    def pair(self, msg, fault) -> tuple[MessageSent, bytes]:
        """(the event of a send with the fault, the right bytes of that send)."""
        msg.inject(fault)
        event = self.sent(msg)
        self.assertEqual(event.fault, fault.name)
        self.assertEqual(bytes(self.adapter.posted[-1][2]["message"]), event.raw)
        now = bytes(msg)                                       # the object: as it was packed
        return event, now[:msg.body_size()] + now[msg._trailer_offset():]

    def test_kinds(self):
        at = comut.messageLength.offset
        size = len(bytes(tx()))

        def length(raw):
            return type(tx().messageLength).from_buffer_copy(raw, at).val

        cases = [
            (Fault.bad_checksum(), True, lambda b, g: b[:-2] == g[:-2] and bytes(x ^ 0xFF for x in b[-2:]) == g[-2:]),
            (Fault.bad_length(+2), True, lambda b, g: length(b) == size + 2 and b[at + 2:] == g[at + 2:]),
            (Fault.bad_length(-1), True, lambda b, g: length(b) == size - 1),
            (Fault.bad_length(value=3), True, lambda b, g: length(b) == 3),
            (Fault.resize(5), True, lambda b, g: b == g[:5]),
            (Fault.resize(size + 2), False, lambda b, g: b == g + b"\0\0"),
            (Fault.extra(b"\1\2"), False, lambda b, g: b == g + b"\1\2"),
            (Fault.flip(9), True, lambda b, g: b[1] == g[1] ^ 2 and b[:1] + b[2:] == g[:1] + g[2:]),
            (Fault.corrupt(-1, 0xAB), True, lambda b, g: b == g[:-1] + b"\xab"),
            (Fault.raw(b"\x07"), True, lambda b, g: b == b"\x07"),
            (Fault.bad_length(+2) + Fault.good_checksum(), True, lambda b, g: length(b) == size + 2 and crc_ok(b)),
            (Fault.resize(20) + Fault.good_checksum(), True, lambda b, g: len(b) == 20 and crc_ok(b)),
        ]
        for fault, rejected, right in cases:
            with self.subTest(fault.name):
                event, good = self.pair(tx(comut=(1, 2)), fault)
                self.assertTrue(right(event.raw, good), event.raw[:80].hex(" "))
                self.assertEqual(event.rejected, rejected)

    def test_wrong_value_with_a_right_checksum_is_what_the_receiver_reads(self):
        event, _ = self.pair(tx(comut=(1, 2)), Fault.flip(8 * comut.comut.offset) + Fault.good_checksum())
        self.assertFalse(event.rejected)
        self.assertNotEqual(event.snapshot().comut[0], 1)
        other_id = tx()
        event, _ = self.pair(other_id, Fault.flip(8 * comut.messageId.offset) + Fault.good_checksum())
        self.assertTrue(event.rejected)                         # not this message any more

    def test_object_and_counter_go_on(self):
        cmd = tx(comut=(1, 2))
        cmd.inject(Fault.raw(b""))
        first = self.sent(cmd)
        self.assertEqual((first.raw, list(first.snapshot().comut), list(cmd.comut)), (b"", [1, 2], [1, 2]))
        second = self.sent(cmd)
        self.assertIsNone(second.fault)
        self.assertEqual(second.snapshot().messageCounter, first.snapshot().messageCounter + 1)
        self.assertTrue(comut(SRC, DEST, 0x21).validate(second.raw))

    def test_times_and_remove(self):
        cmd = tx()
        cmd.inject(Fault.bad_checksum(), times=2)
        self.assertEqual([self.sent(cmd).fault for _ in range(3)], ["bad_checksum", "bad_checksum", None])
        cmd.inject(Fault.bad_checksum(), times=None)
        self.assertEqual([self.sent(cmd).fault for _ in range(3)], ["bad_checksum"] * 3)
        cmd.inject(None)
        self.assertIsNone(self.sent(cmd).fault)

    def test_periodic(self):
        cmd = tx(tx=Timing(0.01))
        cmd.inject(Fault.bad_checksum(), times=2)
        self.comm.start(cmd)
        end = time.monotonic() + self.timeout
        while len(self.events) < 4 and time.monotonic() < end:
            time.sleep(0.005)
        self.comm.stop(cmd)
        self.assertEqual([e.fault for e in self.events[:4]], ["bad_checksum", "bad_checksum", None, None])

    def test_failed_send_keeps_the_fault(self):
        cmd, post = tx(), self.adapter.post
        cmd.inject(Fault.bad_checksum())
        self.adapter.post = lambda *a: (_ for _ in ()).throw(ConnectionError("UTS unreachable"))
        self.assertFalse(self.comm.send(cmd))
        self.adapter.post = post
        self.assertEqual(self.sent(cmd).fault, "bad_checksum")

    def test_variable_size(self):
        log = diag_log(SRC, DEST, 0x30, direction=Direction.TX, count=2)
        event, good = self.pair(log, Fault.bad_checksum())
        self.assertEqual(len(event.raw), len(good))
        self.assertEqual(event.raw[:-2], good[:-2])
        self.assertTrue(event.rejected)

    def test_wrong_use_is_an_error_at_once(self):
        cmd = tx()
        for fault in (Fault.flip(8 * len(bytes(cmd))), Fault.corrupt(500, 0), Fault.resize(1) + Fault.bad_checksum()):
            with self.subTest(fault.name), self.assertRaises(ValueError):
                cmd.inject(fault)
        with self.assertRaisesRegex(ValueError, "times"):
            cmd.inject(Fault.flip(0), times=0)
        with self.assertRaisesRegex(TypeError, "a Fault or None"):
            cmd.inject("bad_checksum")
        with self.assertRaisesRegex(ValueError, "not sent"):
            comut(DEST, SRC, 0x20).inject(Fault.flip(0))
        with self.assertRaises(ValueError):
            Fault.corrupt(0, 256)
        self.assertIsNone(self.sent(cmd).fault)


# ---------------------------------------------------------------- on a bench: scopes, node, group, files

class Ch(ChannelSet):
    ONE = Channel("one")


class Plain(BaseMessageStructure, endian="little"):             # no checksum, no length
    _fields_ = [("messageId", c_uint32), ("value", c_uint8)]
    _signature = Signature("messageId")
    _channel = Ch.ONE
    _direction = Direction.TX


class order_1(Plain):
    pass


class order_2(Plain):
    _fields_ = [("limit", c_uint8)]


class Command(TxGroup):
    value: int
    limit: int


class Common(Signals):
    command: Command

    def build(self):
        first, second = order_1(messageId=1), order_2(messageId=2)
        self.command = Command(first, second, names={"value": (first, "value")})


class Device(Node):
    def on_open(self):
        self._seen = []

    @on(order_1, MessageSent)
    def order(self, values):
        self._seen.append(values.value)


class BenchTests(unittest.TestCase):
    def open(self, log_dir=None) -> Bench:
        Plain.clear_registry()
        station = Station.from_dict({
            "interfaces": {"one": {"via": "sim", "protocol": "rs422", "interface": 1}},
            "nodes": {"device": f"{__name__}:Device"}, "variant": "X"})
        bench = Bench(station, Ch, [Plain], variants={"X": Variant(signals=Common)}, log_dir=log_dir)
        bench.open()
        self.addCleanup(bench.close)
        self.events = []
        bench.comm.subscribe(MessageSent, lambda e: self.events.append((type(e.message).__name__, e.fault)))
        return bench

    def send(self, bench, **values) -> list:
        self.events.clear()
        self.assertTrue(bench.signals.command.send(**values))
        end = time.monotonic() + 1
        while len(self.events) < 2 and time.monotonic() < end:
            time.sleep(0.002)
        time.sleep(0.02)
        return list(self.events)

    def test_group_and_the_end_of_the_test(self):
        bench = self.open()
        wrong = [("order_1", "resize(2)"), ("order_2", "resize(2)")]
        right = [("order_1", None), ("order_2", None)]
        with bench.test():
            bench.signals.command.inject(Fault.resize(2), times=None)
            self.assertEqual(self.send(bench, value=1), wrong)
        self.assertEqual(self.send(bench), right)
        with bench.test(), self.assertRaises(ValueError):       # only order_2 has a byte 5: neither gets it
            bench.signals.command.inject(Fault.corrupt(5, 0))
        self.assertEqual(self.send(bench), right)

    def test_suite_fault_comes_back_after_a_test(self):
        bench = self.open()
        first = bench.signals.command.messages[0]
        with bench.suite():
            first.inject(Fault.resize(2), times=None)
            with bench.test():
                first.inject(None)
                self.assertEqual(self.send(bench)[0], ("order_1", None))
            self.assertEqual(self.send(bench)[0], ("order_1", "resize(2)"))
        self.assertEqual(self.send(bench)[0], ("order_1", None))

    def test_simulated_device_refuses_what_a_real_one_would(self):
        bench = self.open()
        first, seen = bench.signals.command.messages[0], bench.node("device")._seen
        first.inject(Fault.resize(2))
        self.send(bench, value=1)
        self.assertEqual(seen, [])
        first.inject(Fault.corrupt(4, 9))                       # no checksum: accepted, with the wrong value
        self.send(bench, value=2)
        self.send(bench, value=3)
        self.assertEqual(seen, [9, 3])

    def test_run_files(self):
        bench = self.open(log_dir=tempfile.mkdtemp())
        with bench.test():
            bench.signals.command.messages[0].inject(Fault.resize(2))
            self.send(bench, value=1)
        run = bench.run_dir
        bench.close()
        with open(run / "traffic.csv", encoding="utf-8", newline="") as f:
            text = f.read()
        rows = [r for r in csv.DictReader(text.splitlines()) if r["direction"].startswith("TX")]
        self.assertEqual([(r["direction"], r["message"], r["length"], r["note"]) for r in rows],
                         [("TX-FAULT", "order_1", "2", "fault: resize(2)"), ("TX", "order_2", "6", "")])
        self.assertEqual([p["note"] for p in read_traffic(run)], ["fault: resize(2)", ""])
        recorder = Recorder([Plain])
        self.assertEqual(recorder.load_csv(text), 1)            # the wrong packet is not a value


class ExampleProjectTests(unittest.TestCase):
    def test_no_answer_to_a_bad_checksum_on_the_sim_station(self):
        ProjectBase.clear_registry()
        with Bench(ROOT / "stations" / "sim.toml", MyChannels, [ProjectBase]) as bench, bench.test():
            answer, cmd = comut(DEST, SRC, 0x20), tx(comut=(5, 0))
            cmd.inject(Fault.bad_checksum())
            bench.comm.send(cmd)
            self.assertEqual(bench.comm.wait_new(answer, timeout=0.2), 0)
            bench.comm.send(cmd)
            self.assertEqual(bench.comm.wait_new(answer, timeout=1.0), 1)


if __name__ == "__main__":
    unittest.main()
