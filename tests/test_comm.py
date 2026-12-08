"""Integration tests: Comm with the simulated HttpCom (FakeHttpComAdapter), real threads."""

__author__ = "İsmail Baysal"

import time

from asl_testing import Direction, InvalidReceived, MessageReceived, RxTimeout, Timing
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut, diag_log, motor_cmd, request, ser_cmd
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class CommTests(CommTestCase):
    def test_device_packet_is_received(self):
        status = comut(DEST, SRC, 0x20, rx=Timing(0.05))
        status.has_new()
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX))
        self.assertEqual(self.comm.wait_new(status, timeout=0.5), 1)

    def test_bad_checksum_is_reported_as_invalid(self):
        self.rules.allow("integrity")                             # fault on purpose: the rule only warns
        invalid = []
        self.comm.subscribe(InvalidReceived, invalid.append)
        wire = comut(DEST, SRC, 0x20, direction=Direction.TX).pack()
        bad = bytearray(wire)
        bad[-1] ^= 0xFF
        ch = comut(DEST, SRC, 0x20).channel
        self.adapter.inject(ch, bytes(bad))
        deadline = time.monotonic() + 0.5
        while not invalid and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(invalid), 1)

    def test_too_small_length_does_not_stop_the_receiver(self):          # K1
        self.rules.allow("integrity")                             # fault on purpose: the rule only warns
        invalid = []
        self.comm.subscribe(InvalidReceived, invalid.append)
        rx = diag_log(DEST, SRC, 0x40)
        rx.has_new()
        tx = diag_log(DEST, SRC, 0x40, direction=Direction.TX)
        tx.count = 2
        bad = bytearray(tx.pack())
        offset = tx.messageLength.offset_in(tx)
        bad[offset:offset + 2] = (0).to_bytes(2, "little")
        ch = rx.channel
        self.adapter.inject(ch, bytes(bad))
        self.device_sends(tx)                                               # a valid one right after
        self.expect_new(rx)
        deadline = time.monotonic() + self.timeout              # events are delivered by the bus thread
        while not invalid and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(invalid), 1)
        self.assertEqual(rx.count, 2)

    def test_unsubscribe_twice_does_nothing(self):
        sub = self.comm.subscribe(MessageReceived, lambda ev: None)
        self.comm.bus.unsubscribe(sub)
        self.comm.bus.unsubscribe(sub)                                       # e.g. a service closed twice

    def test_missing_periodic_message_times_out(self):
        status = comut(DEST, SRC, 0x20, rx=Timing(0.05, tolerance=2))
        timeouts = []
        self.comm.subscribe(RxTimeout, timeouts.append)
        deadline = time.monotonic() + 0.5
        while not timeouts and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(any(ev.message is status for ev in timeouts))

    def test_periodic_send_is_counted(self):
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.05))
        self.comm.start(motor)
        self.addCleanup(self.comm.stop, motor)
        self.assertGreaterEqual(self.comm.wait_sent(motor, timeout=0.5), 1)



class StartAllTests(CommTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.comm.stop_all)
        self.motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.05))      # CONTROL
        self.req = request(SRC, DEST, 0x10, direction=Direction.TX, tx=Timing(0.05))          # CONTROL
        self.ser = ser_cmd(SRC, DEST, 0x50, direction=Direction.TX, tx=Timing(0.05))          # SER2

    def test_start_all_on_a_channel(self):
        started = self.comm.start_all(MyChannels.CONTROL)
        self.assertEqual({id(m) for m in started}, {id(self.motor), id(self.req)})
        self.assertTrue(self.comm.tx.is_running(self.motor) and self.comm.tx.is_running(self.req))
        self.assertFalse(self.comm.tx.is_running(self.ser))
        self.assertGreaterEqual(self.comm.wait_sent(self.req, timeout=0.5), 1)

    def test_start_all_skips_running_and_not_periodic_messages(self):
        self.comm.start(self.motor)
        once = comut(SRC, DEST, 0x21, direction=Direction.TX)                                  # no tx timing
        rx_only = comut(DEST, SRC, 0x20, rx=Timing(0.05))
        started = self.comm.start_all(MyChannels.CONTROL)
        self.assertEqual([id(m) for m in started], [id(self.req)])
        self.assertFalse(self.comm.tx.is_running(once) or self.comm.tx.is_running(rx_only))

    def test_start_all_without_a_channel(self):
        started = self.comm.start_all()
        self.assertEqual({id(m) for m in started}, {id(self.motor), id(self.req), id(self.ser)})

    def test_stop_all(self):
        self.comm.start_all()
        stopped = self.comm.stop_all(MyChannels.CONTROL)
        self.assertEqual({id(m) for m in stopped}, {id(self.motor), id(self.req)})
        self.assertEqual([id(m) for m in self.comm.tx.running()], [id(self.ser)])
        self.assertEqual([id(m) for m in self.comm.stop_all()], [id(self.ser)])
        self.assertEqual(self.comm.tx.running(), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
