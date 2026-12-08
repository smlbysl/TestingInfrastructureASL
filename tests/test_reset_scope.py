"""reset = "class": one bench reset for the class; each test takes back only what it started."""

__author__ = "İsmail Baysal"

from asl_testing import Direction, MessageReceived, Timing
from projects.example_project.messages import comut, motor_cmd
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class ClassResetTests(CommTestCase):
    reset = "class"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.status = comut(DEST, SRC, 0x20, history=50)                    # shared by the tests
        cls.beat = motor_cmd(SRC, DEST, 0x36, direction=Direction.TX, tx=Timing(0.02))
        cls.comm.start(cls.beat)                                            # runs for the class
        cls.seen = []
        cls.comm.subscribe(MessageReceived, cls.seen.append)

    def test_1_receive(self):
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX))
        self.expect_new(self.status)
        self.mine = motor_cmd(SRC, DEST, 0x37, direction=Direction.TX, tx=Timing(0.02))
        self.comm.start(self.mine)
        type(self).mine = self.mine

    def test_2_shared_state_stays_own_sends_go(self):
        self.assertTrue(self.status._registered)
        self.assertGreaterEqual(len(self.status.rx_history), 1)            # history of test 1
        self.assertTrue(self.comm.tx.is_running(self.beat))                # setUpClass's send goes on
        self.assertFalse(self.comm.tx.is_running(type(self).mine))         # test 1's send was stopped
        self.bench.flush()
        self.assertTrue(self.seen)                                         # setUpClass's subscriber stays
