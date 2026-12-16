"""An adapter that is not UTS: the base reads for it, it writes only send() and receive()."""

__author__ = "İsmail Baysal"

import threading
import unittest
from collections import defaultdict

from asl_testing import Adapter, Comm, Direction, Polled, Received
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka
from tests.settings import PROJECTS, SRC

DIAG = MyChannels.DIAG
LINES = {channel: {} for channel in MyChannels.all()}    # a loopback line needs no settings


class LoopbackAdapter(Adapter):
    """What is sent on a channel comes back on the same channel."""

    def __init__(self, lines, fail_connect: bool = False, **reading):
        super().__init__(lines, **reading)
        self.buffers: dict = defaultdict(list)
        self.lock = threading.Lock()
        self.fail_connect = fail_connect
        self.calls: list[str] = []

    def send(self, channel, wire):
        with self.lock:
            self.buffers[channel].append(wire)
        return None

    def receive(self, channel):
        with self.lock:
            return Polled([Received(wire, None) for wire in self.buffers.pop(channel, [])])

    def connect(self):
        self.calls.append("connect")
        if self.fail_connect:
            raise OSError("port busy")

    def disconnect(self):
        self.calls.append("disconnect")


class LoopbackTests(unittest.TestCase):
    def comm(self, adapter) -> Comm:
        for project in PROJECTS:
            project.clear_registry()
        comm = Comm(adapter, PROJECTS)
        comm.open()
        self.addCleanup(comm.close)
        return comm

    def reply(self):
        return bambaşka(0x07, SRC, 0x40, direction=Direction.TX, request=(1, 2, 3, 4))

    def test_sent_message_comes_back_through_the_reading_thread(self):
        comm = self.comm(LoopbackAdapter(LINES, poll_interval=0.002))
        diag = bambaşka(0x07, SRC, 0x40)
        diag.has_new()
        self.assertTrue(comm.send(self.reply()))
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertIn("Read-ethernet.p1", [t.name for t in threading.enumerate()])

    def test_manual_reads_only_on_comm_receive(self):
        comm = self.comm(LoopbackAdapter({DIAG: {}}, manual=True))
        diag = bambaşka(0x07, SRC, 0x40)
        comm.send(self.reply())
        self.assertNotIn("Read-ethernet.p1", [t.name for t in threading.enumerate()])
        self.assertEqual(len(comm.receive(DIAG)), 1)
        self.assertEqual(diag.has_new(), 1)

    def test_open_and_close_call_the_hooks(self):
        adapter = LoopbackAdapter({DIAG: {}})
        comm = self.comm(adapter)
        comm.close()
        self.assertEqual(adapter.calls, ["connect", "disconnect"])

    def test_failed_connect_disconnects_and_raises(self):
        adapter = LoopbackAdapter({DIAG: {}}, fail_connect=True)
        with self.assertRaises(OSError):
            adapter.open(sink=None)
        self.assertEqual(adapter.calls, ["connect", "disconnect"])


if __name__ == "__main__":
    unittest.main()
