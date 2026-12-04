"""UtsAdapter reading: open / close, periodic read (manual=False), manual read, channels defined in UTS; with Comm."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest

from asl_testing import AdapterError, Comm, Direction, FakeUtsAdapter, RxTimeout, Timing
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


def rx_threads() -> list[str]:
    return sorted(t.name for t in threading.enumerate() if t.name.startswith("Rx-"))


class CommReadingTests(unittest.TestCase):
    """Comm opens and closes the adapter; the reading thread of the adapter hands the packets to the frame."""

    def setUp(self):
        for project in PROJECTS:
            project.clear_registry()

    def comm(self, adapter) -> Comm:
        comm = Comm(adapter, PROJECTS, poll_interval=0.005)
        comm.open()
        self.addCleanup(comm.close)
        return comm

    def device_sends(self, adapter, msg) -> None:
        ch = msg.channel
        adapter.inject(ch, ch.framing.envelope.on_send(msg.pack()))

    def reply(self):
        return bambaşka(0x07, SRC, 0x40, direction=Direction.TX, request=(1, 2, 3, 4))

    def test_comm_opens_and_closes_the_adapter(self):
        adapter = FakeUtsAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        self.assertEqual(readers(), sorted(f"UtsRead-{ch}" for ch in MyChannels.all()))
        comm.close()
        self.assertEqual(readers(), [])

    def test_message_defined_after_open_arrives_without_an_rx_thread_of_the_frame(self):
        adapter = FakeUtsAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        self.device_sends(adapter, self.reply())
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertEqual(rx_threads(), [])

    def test_packets_are_handled_in_the_reading_thread(self):
        adapter = FakeUtsAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        threads = []
        comm.on_receive(diag, lambda event: None)
        original = comm.dispatcher.dispatch
        comm.dispatcher.dispatch = lambda frame: (threads.append(threading.current_thread().name), original(frame))[1]
        self.device_sends(adapter, self.reply())
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertEqual(threads, ["UtsRead-DIAG"])

    def test_get_does_not_wait_for_the_frame(self):
        adapter = CountingUtsAdapter(channels=MyChannels, poll_interval=0.002)
        bambaşka(0x07, SRC, 0x40)
        self.comm(adapter)
        gets = adapter.gets
        time.sleep(0.1)
        self.assertGreater(adapter.gets - gets, 10)

    def test_failing_dispatch_does_not_stop_the_reading(self):
        adapter = FakeUtsAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        original = comm.dispatcher.dispatch
        comm.dispatcher.dispatch = lambda frame: 1 / 0
        with self.assertLogs(level="ERROR"):
            self.device_sends(adapter, self.reply())
            time.sleep(0.05)
        comm.dispatcher.dispatch = original
        self.device_sends(adapter, self.reply())
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)

    def test_channel_not_defined_is_not_read_and_logged_once(self):
        adapter = FakeUtsAdapter(channels=[DIAG], poll_interval=0.002)
        with self.assertLogs("asl_testing.adapter.uts.adapter", "ERROR") as logs:
            self.comm(adapter)
            from projects.example_project.messages import comut
            comut(0x0002, SRC, 0x20)                        # an RX message on CONTROL
            time.sleep(0.05)
        self.assertEqual(sum("CONTROL is not defined" in line for line in logs.output), 1)
        self.assertEqual(rx_threads(), [])
        self.assertEqual(readers(), ["UtsRead-DIAG"])

    def test_manual_adapter_is_read_only_by_comm_receive(self):
        adapter = CountingUtsAdapter(channels=MyChannels, manual=True)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        self.device_sends(adapter, self.reply())
        gets = adapter.gets
        time.sleep(0.05)
        self.assertEqual(adapter.gets, gets)                # nobody reads
        self.assertEqual(readers() + rx_threads(), [])
        frames = comm.receive(DIAG)
        self.assertEqual(len(frames), 1)
        self.assertEqual(adapter.gets, gets + 1)
        self.assertEqual(diag.has_new(), 1)

    def test_manual_adapter_has_no_rx_timeout(self):
        adapter = FakeUtsAdapter(channels=MyChannels, manual=True)
        comm = self.comm(adapter)
        timeouts = []
        comm.subscribe(RxTimeout, timeouts.append)
        bambaşka(0x07, SRC, 0x40, rx=Timing(0.02, tolerance=2))
        time.sleep(0.15)
        self.assertEqual(timeouts, [])

    def test_receive_is_refused_when_read_automatically(self):
        comm = self.comm(FakeUtsAdapter(channels=MyChannels, poll_interval=0.002))
        with self.assertRaises(AdapterError):
            comm.receive(DIAG)
        for project in PROJECTS:
            project.clear_registry()
        legacy = self.comm(FakeUtsAdapter())                 # no channels: the frame polls
        with self.assertRaises(AdapterError):
            legacy.receive(DIAG)


if __name__ == "__main__":
    unittest.main()
