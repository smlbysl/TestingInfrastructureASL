"""Fault injection: msg.inject(Fault...) changes the bytes of the next send(s), after pack(), before the envelope."""

__author__ = "İsmail Baysal"

import time

from asl_testing import Direction, Fault, Timing
from asl_testing.events.types import InvalidReceived, MessageSent
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka, comut, diag_log, motor_cmd
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class FaultTests(CommTestCase):
    def sent(self, msg) -> bytes:
        self.assertTrue(self.comm.send(msg))
        return bytes(self.adapter.posted[-1][2]["message"])

    def sent_pair(self, msg) -> tuple[bytes, bytes]:
        """(bytes that went out, the right bytes of the same send: from the image in MessageSent)."""
        events = []
        sub = self.comm.subscribe(MessageSent, events.append)
        out = self.sent(msg)
        deadline = time.monotonic() + self.timeout
        while not events and time.monotonic() < deadline:
            time.sleep(0.005)
        self.comm.unsubscribe(sub)
        image = events[0].image
        right = image[:msg.body_size()] + image[msg._trailer_offset():]
        return out, right

    def tx(self, **kw):
        return comut(SRC, DEST, 0x21, direction=Direction.TX, **kw)

    def test_bad_checksum_is_rejected_and_used_once(self):
        cmd = self.tx(comut=(1, 2))
        cmd.inject(Fault.bad_checksum())
        bad, good = self.sent_pair(cmd)
        self.assertEqual(bad[:-2], good[:-2])
        self.assertEqual(bytes(b ^ 0xFF for b in bad[-2:]), good[-2:])
        self.assertFalse(comut(SRC, DEST, 0x21).validate(bad))
        self.assertTrue(comut(SRC, DEST, 0x21).validate(self.sent(cmd)))   # times=1: the next send is right again

    def test_receiver_sees_invalid(self):
        self.rules.allow("integrity")
        events = []
        self.comm.subscribe(InvalidReceived, events.append)
        comut(SRC, DEST, 0x21)                                             # the RX object the packet matches
        cmd = self.tx()
        cmd.inject(Fault.bad_checksum())
        self.adapter.inject(MyChannels.CONTROL, self.sent(cmd))
        deadline = time.monotonic() + self.timeout
        while not events and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(events), 1)

    def test_bad_length_resize_flip_corrupt_extra_raw(self):
        cmd = self.tx()
        at = comut.messageLength.offset
        size = len(self.sent(cmd))
        length = lambda b: int.from_bytes(b[at:at + 2], "little")
        cases = {
            Fault.bad_length(+2): lambda b, g: length(b) == length(g) + 2 and b[at + 2:] == g[at + 2:],
            Fault.bad_length(value=3): lambda b, g: length(b) == 3,
            Fault.resize(5): lambda b, g: b == g[:5],
            Fault.resize(size + 2): lambda b, g: b == g + b"\0\0",
            Fault.flip(9): lambda b, g: b[1] == g[1] ^ 0x02 and b[2:] == g[2:] and b[0] == g[0],
            Fault.corrupt(-1, 0xAB): lambda b, g: b[-1] == 0xAB and b[:-1] == g[:-1],
            Fault.extra(b"\x01\x02"): lambda b, g: b == g + b"\x01\x02",
            Fault.raw(b"\x07"): lambda b, g: b == b"\x07",
        }
        for fault, ok in cases.items():
            with self.subTest(fault=fault.name):
                cmd.inject(fault)
                out, good = self.sent_pair(cmd)
                self.assertTrue(ok(out, good), out.hex(" "))
                self.assertEqual(fault.applied, 1)

    def test_times_none_and_combined(self):
        cmd = self.tx()
        good = self.sent(cmd)
        cmd.inject(Fault.extra(b"\x00", times=None))
        for _ in range(3):
            self.assertEqual(len(self.sent(cmd)), len(good) + 1)
        cmd.inject(None)
        self.assertEqual(len(self.sent(cmd)), len(good))
        cmd.inject(Fault.extra(b"\x00", times=2) + Fault.corrupt(0, 0xEE))
        outs = [self.sent(cmd) for _ in range(3)]
        self.assertEqual([(b[0], len(b)) for b in outs], [(0xEE, len(good) + 1)] * 2 + [(good[0], len(good))])
        self.assertIsNone((Fault.flip(0) + Fault.flip(1, times=None)).times)

    def test_checksum_of_variable_size_message(self):
        log = diag_log(SRC, DEST, 0x50, direction=Direction.TX)
        log.count = 2
        log.inject(Fault.bad_checksum())
        bad, good = self.sent_pair(log)
        self.assertEqual(len(bad), len(good))
        self.assertEqual(bad[:-2], good[:-2])
        self.assertEqual(bad[-2:], bytes(b ^ 0xFF for b in good[-2:]))

    def test_envelope_stays_right(self):
        msg = bambaşka(0x07, SRC, 0x40, direction=Direction.TX)               # DIAG: header 55 AA ...
        good = self.sent(msg)
        msg.inject(Fault.corrupt(-1, 0))
        bad = self.sent(msg)
        self.assertEqual(bad[:8], good[:8])

    def test_event_carries_the_fault_and_periodic(self):
        events = []
        self.comm.subscribe(MessageSent, events.append)
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        motor.inject(Fault.flip(0, times=2))
        self.comm.start(motor)
        time.sleep(0.1)
        self.comm.stop(motor)
        time.sleep(0.05)
        faults = [e.fault for e in events if e.message is motor]
        self.assertGreater(len(faults), 3)
        self.assertEqual(faults[:3], ["flip(0)", "flip(0)", None])

    def test_inject_checks_the_message(self):
        with self.assertRaises(TypeError):
            self.tx().inject("bad")
        with self.assertRaises(ValueError):
            Fault("x", lambda m, r: r, times=0)


class ExtraBytesTests(CommTestCase):
    """A packet longer than its message is accepted (signature matches) but tracked: event, rule, traffic.csv."""

    def test_extra_bytes_are_reported(self):
        from asl_testing.events.types import MessageReceived
        from asl_testing.testing.rules import ExtraBytes
        events = []
        self.comm.subscribe(MessageReceived, events.append)
        rx = comut(SRC, DEST, 0x22)
        rx.has_new()
        packet = comut(SRC, DEST, 0x22, direction=Direction.TX, comut=(3, 4)).pack()
        self.adapter.inject(MyChannels.CONTROL, packet + b"\xAA\xBB")
        self.expect_new(rx)
        self.assertEqual(list(rx.comut), [3, 4])                          # accepted
        deadline = time.monotonic() + self.timeout
        while not events and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertEqual(events[-1].extra, 2)
        rule = ExtraBytes()
        reason = rule.on_event(events[-1])
        self.assertIn("2 extra bytes", reason)
        self.assertIn("aa bb", reason)
        self.assertEqual(rule.severity, "warn")
        self.assertIn("extrabytes", [r.name for r in self.bench.default_rules()])

    def test_traffic_note(self):
        from asl_testing.events.types import MessageReceived
        from asl_testing.services.comm_logger import _note
        msg = comut(SRC, DEST, 0x23)
        self.assertEqual(_note(MessageReceived(msg, b"", 0.0, b"", None, 3)), "extra: 3 bytes")
        self.assertEqual(_note(MessageSent(msg, b"", 0.0, b"", None, "flip(0)")), "fault: flip(0)")
        self.assertEqual(_note(MessageReceived(msg, b"", 0.0)), "")
