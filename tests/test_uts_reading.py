"""UtsAdapter reading: open / close, periodic read (manual=False), manual read, channels defined in UTS."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest

from asl_testing import AdapterError, Comm, Direction, FakeUtsAdapter
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka
from tests.settings import PROJECTS, SRC

CONTROL, DIAG = MyChannels.CONTROL, MyChannels.DIAG


class CountingUtsAdapter(FakeUtsAdapter):
    """Counts the GETs; GET raises `error` while it is set."""

    def __init__(self, **reading):
        super().__init__(**reading)
        self.gets = 0
        self.error = None

    def get(self, path, interface, timeout=0.0):
        self.gets += 1
        if self.error is not None:
            raise self.error
        return super().get(path, interface, timeout)


def wait_until(condition, timeout=1.0) -> bool:
    """True as soon as condition() is true (called once per try: receive() takes what it returns)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.002)
    return False


def readers() -> list[str]:
    return sorted(t.name for t in threading.enumerate() if t.name.startswith("UtsRead-"))


class ReadingTests(unittest.TestCase):
    def make(self, **reading) -> CountingUtsAdapter:
        adapter = CountingUtsAdapter(**{"channels": MyChannels, "poll_interval": 0.002, **reading})
        self.addCleanup(adapter.close)
        return adapter

    def test_not_opened_receive_makes_a_get(self):
        adapter = self.make()
        adapter.inject(DIAG, b"\x01\x02")
        self.assertEqual([r.data for r in adapter.receive(DIAG).received], [b"\x01\x02"])
        self.assertEqual(readers(), [])

    def test_open_drops_old_packets_and_starts_one_reader_per_channel(self):
        adapter = self.make()
        adapter.inject(DIAG, b"old")
        adapter.open()
        self.assertEqual(readers(), sorted(f"UtsRead-{ch}" for ch in MyChannels.all()))
        adapter.inject(DIAG, b"new")
        self.assertTrue(wait_until(lambda: adapter.pending(DIAG) == 1))
        self.assertEqual([r.data for r in adapter.receive(DIAG).received], [b"new"])
        self.assertEqual(adapter.receive(DIAG).received, [])

    def test_periodic_read_keeps_the_order(self):
        adapter = self.make()
        adapter.open()
        for i in range(20):
            adapter.inject(DIAG, bytes([i]))
        self.assertTrue(wait_until(lambda: adapter.pending(DIAG) == 20))
        self.assertEqual([r.data[0] for r in adapter.receive(DIAG).received], list(range(20)))

    def test_receive_does_not_make_a_get_when_reading_periodically(self):
        adapter = self.make(poll_interval=10.0)       # the reader makes one GET, then waits
        adapter.open()
        self.assertTrue(wait_until(lambda: adapter.gets >= 2 * len(adapter.channels)))   # flush + first read
        gets = adapter.gets
        adapter.receive(DIAG)
        self.assertEqual(adapter.gets, gets)

    def test_manual_has_no_reader_and_receive_makes_a_get(self):
        adapter = self.make(manual=True)
        adapter.open()
        self.assertEqual(readers(), [])
        adapter.inject(DIAG, b"\x07")
        self.assertEqual([r.data for r in adapter.receive(DIAG).received], [b"\x07"])

    def test_channel_not_defined_raises_after_open(self):
        adapter = self.make()
        adapter.channels = [DIAG]
        adapter.open()
        with self.assertRaises(AdapterError):
            adapter.receive(CONTROL)

    def test_uts_overflow_is_reported(self):
        adapter = self.make()
        adapter.open()
        adapter.overflow(DIAG)
        self.assertTrue(wait_until(lambda: adapter.receive(DIAG).overflow))

    def test_queue_limit_drops_the_oldest_and_reports_an_overflow(self):
        adapter = self.make(queue_limit=5)
        adapter.open()
        for i in range(8):
            adapter.inject(DIAG, bytes([i]))
        time.sleep(0.05)
        polled = adapter.receive(DIAG)
        self.assertTrue(polled.overflow)
        self.assertEqual([r.data[0] for r in polled.received], [3, 4, 5, 6, 7])

    def test_error_of_the_periodic_read_is_raised_by_receive_and_reading_goes_on(self):
        adapter = self.make()
        adapter.open()
        adapter.error = AdapterError("UTS not reachable")
        time.sleep(0.03)                                    # every reader failed at least once
        with self.assertRaises(AdapterError):
            adapter.receive(DIAG)
        adapter.error = None
        adapter.inject(DIAG, b"\x09")
        self.assertTrue(wait_until(lambda: adapter.pending(DIAG) == 1))
        self.assertEqual([r.data for r in adapter.receive(DIAG).received], [b"\x09"])

    def test_open_fails_when_uts_is_not_reachable(self):
        adapter = self.make()
        adapter.error = AdapterError("UTS not reachable")
        with self.assertRaises(AdapterError):
            adapter.open()
        self.assertEqual(readers(), [])

    def test_close_stops_the_readers(self):
        adapter = self.make()
        adapter.open()
        adapter.close()
        self.assertEqual(readers(), [])
        gets = adapter.gets
        time.sleep(0.02)
        self.assertEqual(adapter.gets, gets)


class CommReadingTests(unittest.TestCase):
    """With Comm unchanged: the RX threads of Comm take what the periodic read kept."""

    def setUp(self):
        for project in PROJECTS:
            project.clear_registry()

    def test_message_arrives_through_the_periodic_read(self):
        adapter = FakeUtsAdapter(channels=MyChannels, poll_interval=0.002)
        diag = bambaşka(0x07, SRC, 0x40)
        with adapter, Comm(adapter, PROJECTS, poll_interval=0.005) as comm:
            reply = bambaşka(0x07, SRC, 0x40, direction=Direction.TX, request=(1, 2, 3, 4))
            adapter.inject(DIAG, DIAG.framing.envelope.on_send(reply.pack()))
            self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)

    def test_get_does_not_wait_for_the_rx_thread_of_comm(self):
        adapter = CountingUtsAdapter(channels=MyChannels, poll_interval=0.002)
        bambaşka(0x07, SRC, 0x40)                          # DIAG has an RX message: Comm reads it
        with adapter, Comm(adapter, PROJECTS, poll_interval=0.2):
            gets = adapter.gets
            time.sleep(0.1)                                 # Comm reads once in 0.2 s
            self.assertGreater(adapter.gets - gets, 10)


if __name__ == "__main__":
    unittest.main()
