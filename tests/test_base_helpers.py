"""Helpers of CommTestCase: wait for a value, look in the history, send and wait for the answer."""

__author__ = "İsmail Baysal"

import threading
import time

from asl_testing.message.history import case_mark
from asl_testing import Direction, Timing
from projects.example_project.messages import comut, motor_cmd
from projects.example_project.types import CmdByte, Counter8
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class HelperTests(CommTestCase):
    def device_sends_later(self, values, delay=0.02):
        def run():
            time.sleep(delay)
            for value in values:
                self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(value, 0)))
        threading.Thread(target=run, daemon=True).start()

    def test_expect_value_returns_the_values_of_that_packet(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([1, 2, 4, 5])
        pkt = self.expect_value(status, lambda s: s.comut[0] == 4)
        self.assertEqual(pkt.comut[0], 4)                   # not 5, the last one

    def test_wait_value_looks_at_new_packets_unless_after_is_given(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([1, 2], delay=0)
        self.expect_value(status, lambda s: s.comut[0] == 2)
        self.assertIsNone(self.wait_value(status, lambda s: s.comut[0] == 1, timeout=0.05))
        self.assertEqual(self.wait_value(status, lambda s: s.comut[0] == 1, timeout=0.05, after=case_mark()).comut[0], 1)

    def test_find_value_and_values(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([7, 8, 7], delay=0)
        self.expect_value(status, lambda s: s.comut[0] == 8)
        time.sleep(0.05)
        self.assertEqual(self.values(status, lambda s: s.comut[0]), [7, 8, 7])
        self.assertIsNone(self.find_value(status, lambda s: s.comut[0] == 9))
        first = self.mark(status)
        self.assertEqual(self.values(status, lambda s: s.comut[0], after=first), [])

    def test_failure_message_lists_what_arrived(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([7, 8], delay=0)
        self.expect_value(status, lambda s: s.comut[0] == 8)
        with self.assertRaises(AssertionError) as caught:
            self.expect_in_history(status, lambda s: s.comut[0] == 9, show=lambda s: s.comut[0])
        self.assertIn("[7, 8]", str(caught.exception))

    def test_send_and_expect(self):
        status = comut(DEST, SRC, 0x20)
        request = comut(SRC, DEST, 0x21, direction=Direction.TX)
        self.device_sends_later([3], delay=0.01)                # answers right after the send
        self.assertEqual(self.send_and_expect(request, status, lambda s: s.comut[0] == 3).comut[0], 3)
        self.assertIsNone(self.send_and_wait(request, status, lambda s: s.comut[0] == 99, timeout=0.05))


class ExpectNothingTests(CommTestCase):
    def device_sends_later(self, values, delay):
        def run():
            time.sleep(delay)
            for value in values:
                self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(value, 0)))
        threading.Thread(target=run, daemon=True).start()

    def test_no_value_passes_when_it_does_not_come(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([1, 2], delay=0)
        started = time.monotonic()
        self.expect_no_value(status, lambda s: s.comut[0] == 9, duration=0.1)
        self.assertGreaterEqual(time.monotonic() - started, 0.09)          # waited the whole time

    def test_no_value_fails_at_once_when_it_comes(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([1, 9], delay=0.02)
        started = time.monotonic()
        with self.assertRaises(AssertionError) as caught:
            self.expect_no_value(status, lambda s: s.comut[0] == 9, duration=2.0, show=lambda s: s.comut[0])
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertIn(": 9", str(caught.exception))

    def test_silence_ignores_earlier_packets(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends_later([1], delay=0)
        self.expect_new(status)                                            # one packet before the check
        self.expect_silence(status, duration=0.1)
        self.device_sends_later([2], delay=0.02)
        with self.assertRaises(AssertionError):
            self.expect_silence(status, duration=1.0)

    def test_not_sent_after_stop(self):
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        self.start(motor)
        self.expect_sent(motor)
        with self.assertRaises(AssertionError):
            self.expect_not_sent(motor, duration=0.2)                      # still running
        self.comm.stop(motor)
        self.expect_not_sent(motor, duration=0.1)


class FieldCompareTests(CommTestCase):
    def test_special_field_compares_with_its_value(self):
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
        motor.messageCounter.val = 4
        self.assertTrue(motor.messageCounter == 4)
        self.assertFalse(motor.messageCounter == 5)
        self.assertEqual(int(motor.messageCounter), 4)
        self.assertEqual([10, 11, 12, 13, 14][motor.messageCounter], 14)       # usable as an index

    def test_two_fields_compare_by_value(self):
        a, b = Counter8(), Counter8()
        a.val = b.val = 3
        self.assertEqual(a, b)
        b.val = 5
        self.assertNotEqual(a, b)

    def test_type_without_a_single_value_is_not_equal_to_a_number(self):
        self.assertFalse(CmdByte() == 0)
