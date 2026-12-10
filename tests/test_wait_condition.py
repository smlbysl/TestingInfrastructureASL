"""wait_new / wait_sent wake up when the packet comes (Condition), not on a polling tick."""

__author__ = "İsmail Baysal"

import threading
import time

from asl_testing import Direction
from asl_testing.message.state import RxState, TxState
from asl_testing.message.timing import Timing
from projects.example_project.messages import comut, motor_cmd
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class StateWaitTests(CommTestCase):
    def test_state_wakes_the_waiter(self):
        for state, notify, wait in ((RxState(Timing()), "on_receive", "wait_new"),
                                    (TxState(Timing()), "on_send", "wait_sent")):
            threading.Timer(0.05, getattr(state, notify)).start()
            started = time.monotonic()
            self.assertEqual(getattr(state, wait)(2.0), 1)
            self.assertLess(time.monotonic() - started, 1.0)
            self.assertEqual(getattr(state, wait)(0.01), 0)      # counted once

    def test_comm_wait_new_and_sent(self):
        status = comut(DEST, SRC, 0x20)
        status.has_new()
        threading.Timer(0.05, self.device_sends,
                        [comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(1, 0))]).start()
        started = time.monotonic()
        self.assertEqual(self.comm.wait_new(status, timeout=2.0), 1)
        self.assertLess(time.monotonic() - started, 1.0)
        cmd = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
        cmd.has_sent()
        threading.Timer(0.05, self.comm.send, [cmd]).start()
        self.assertEqual(self.comm.wait_sent(cmd, timeout=2.0), 1)
        self.assertEqual(self.comm.wait_sent(cmd, timeout=0.01), 0)
