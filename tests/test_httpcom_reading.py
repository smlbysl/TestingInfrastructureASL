"""HttpComAdapter reading: open / close, periodic read (manual=False), manual read, channels defined in HttpCom; with Comm."""

__author__ = "İsmail Baysal"

import threading
import time
import unittest

from asl_testing import AdapterError, Comm, Direction, FakeHttpComAdapter, RxTimeout, Timing
from projects.example_project.channels import MyChannels
from projects.example_project.messages import bambaşka
from tests.base import running_threads
from tests.settings import PROJECTS, SRC

CONTROL, DIAG = MyChannels.CONTROL, MyChannels.DIAG


class CountingHttpComAdapter(FakeHttpComAdapter):
    """Counts the GETs; GET and DELETE raise `error` while it is set."""

    def __init__(self, **reading):
        super().__init__(**reading)
        self.gets = 0
        self.error = None

    def delete_messages(self, path, interface, timeout=0.0):
        if self.error is not None:
            raise self.error
        return super().delete_messages(path, interface, timeout)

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
    return running_threads("HttpComRead-")


class RecordingSink:
    """Stands in for the frame: keeps what the adapter gave it."""

    def __init__(self):
        self.delivered: list = []           # (channel, Polled)
        self.failed: list = []              # (channel, error)
        self.threads: set[str] = set()
        self._lock = threading.Lock()

    def deliver(self, channel, polled):
        with self._lock:
            self.delivered.append((channel, polled))
            self.threads.add(threading.current_thread().name)

    def fail(self, channel, error):
        with self._lock:
            self.failed.append((channel, error))

    def data(self, channel) -> list[bytes]:
        with self._lock:
            return [r.data for ch, polled in self.delivered if ch is channel for r in polled.received]


class ReadingTests(unittest.TestCase):
    def make(self, **reading) -> CountingHttpComAdapter:
        adapter = CountingHttpComAdapter(**{"channels": MyChannels, "poll_interval": 0.002, **reading})
        self.addCleanup(adapter.close)
        return adapter

    def test_receive_makes_one_get(self):
        adapter = self.make()
        adapter.inject(DIAG, b"\x01\x02")
        self.assertEqual([r.data for r in adapter.receive(DIAG).received], [b"\x01\x02"])
        self.assertEqual(adapter.gets, 1)
        self.assertEqual(readers(), [])

    def test_reads_only_the_channels_given(self):
        adapter = self.make(channels=[DIAG])
        self.assertEqual((adapter.reads(DIAG), adapter.reads(CONTROL)), (True, False))

    def test_open_drops_old_packets_and_starts_one_reader_per_channel(self):
        adapter, sink = self.make(), RecordingSink()
        adapter.inject(DIAG, b"old")
        adapter.open(sink)
        self.assertEqual(readers(), sorted(f"HttpComRead-{ch}" for ch in MyChannels.all()))
        adapter.inject(DIAG, b"new")
        self.assertTrue(wait_until(lambda: sink.data(DIAG) == [b"new"]))
        self.assertEqual(sink.threads, {"HttpComRead-DIAG"})

    def test_periodic_read_keeps_the_order(self):
        adapter, sink = self.make(), RecordingSink()
        adapter.open(sink)
        for i in range(20):
            adapter.inject(DIAG, bytes([i]))
        self.assertTrue(wait_until(lambda: len(sink.data(DIAG)) == 20))
        self.assertEqual([d[0] for d in sink.data(DIAG)], list(range(20)))

    def test_manual_has_no_reader(self):
        adapter, sink = self.make(manual=True), RecordingSink()
        adapter.open(sink)
        self.assertEqual(readers(), [])
        gets = adapter.gets
        time.sleep(0.02)
        self.assertEqual((adapter.gets, sink.delivered), (gets, []))

    def test_httpcom_overflow_is_delivered(self):
        adapter, sink = self.make(), RecordingSink()
        adapter.open(sink)
        adapter.overflow(DIAG)
        self.assertTrue(wait_until(lambda: any(p.overflow for ch, p in list(sink.delivered) if ch is DIAG)))

    def test_error_of_the_periodic_read_goes_to_the_sink_and_reading_goes_on(self):
        adapter, sink = self.make(), RecordingSink()
        adapter.open(sink)
        adapter.error = AdapterError("HttpCom not reachable")
        self.assertTrue(wait_until(lambda: len(sink.failed) >= len(adapter.channels)))
        adapter.error = None
        adapter.inject(DIAG, b"\x09")
        self.assertTrue(wait_until(lambda: sink.data(DIAG) == [b"\x09"]))

    def test_open_fails_when_httpcom_is_not_reachable(self):
        adapter = self.make()
        adapter.error = AdapterError("HttpCom not reachable")
        with self.assertRaises(AdapterError):
            adapter.open(RecordingSink())
        self.assertEqual(readers(), [])

    def test_close_stops_the_readers(self):
        adapter = self.make()
        adapter.open(RecordingSink())
        adapter.close()
        self.assertEqual(readers(), [])
        gets = adapter.gets
        time.sleep(0.02)
        self.assertEqual(adapter.gets, gets)


def rx_threads() -> list[str]:
    return running_threads("Rx-")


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
        adapter = FakeHttpComAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        self.assertEqual(readers(), sorted(f"HttpComRead-{ch}" for ch in MyChannels.all()))
        comm.close()
        self.assertEqual(readers(), [])

    def test_message_defined_after_open_arrives_without_an_rx_thread_of_the_frame(self):
        adapter = FakeHttpComAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        self.device_sends(adapter, self.reply())
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertEqual(rx_threads(), [])

    def test_packets_are_handled_in_the_reading_thread(self):
        adapter = FakeHttpComAdapter(channels=MyChannels, poll_interval=0.002)
        comm = self.comm(adapter)
        diag = bambaşka(0x07, SRC, 0x40)
        threads = []
        comm.on_receive(diag, lambda event: None)
        original = comm.dispatcher.dispatch
        comm.dispatcher.dispatch = lambda frame: (threads.append(threading.current_thread().name), original(frame))[1]
        self.device_sends(adapter, self.reply())
        self.assertEqual(comm.wait_new(diag, timeout=1.0), 1)
        self.assertEqual(threads, ["HttpComRead-DIAG"])

    def test_get_does_not_wait_for_the_frame(self):
        adapter = CountingHttpComAdapter(channels=MyChannels, poll_interval=0.002)
        bambaşka(0x07, SRC, 0x40)
        self.comm(adapter)
        gets = adapter.gets
        time.sleep(0.1)
        self.assertGreater(adapter.gets - gets, 10)

    def test_failing_dispatch_does_not_stop_the_reading(self):
        adapter = FakeHttpComAdapter(channels=MyChannels, poll_interval=0.002)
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
        adapter = FakeHttpComAdapter(channels=[DIAG], poll_interval=0.002)
        with self.assertLogs("asl_testing.runtime.rx", "ERROR") as logs:
            self.comm(adapter)
            from projects.example_project.messages import comut
            comut(0x0002, SRC, 0x20)                        # an RX message on CONTROL
            time.sleep(0.05)
        self.assertEqual(sum("CONTROL has RX messages" in line for line in logs.output), 1)
        self.assertEqual(rx_threads(), [])
        self.assertEqual(readers(), ["HttpComRead-DIAG"])

    def test_manual_adapter_is_read_only_by_comm_receive(self):
        adapter = CountingHttpComAdapter(channels=MyChannels, manual=True)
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
        adapter = FakeHttpComAdapter(channels=MyChannels, manual=True)
        comm = self.comm(adapter)
        timeouts = []
        comm.subscribe(RxTimeout, timeouts.append)
        bambaşka(0x07, SRC, 0x40, rx=Timing(0.02, tolerance=2))
        time.sleep(0.15)
        self.assertEqual(timeouts, [])

    def test_receive_is_refused_when_read_automatically(self):
        comm = self.comm(FakeHttpComAdapter(channels=MyChannels, poll_interval=0.002))
        with self.assertRaises(AdapterError):
            comm.receive(DIAG)
        manual = self.comm(FakeHttpComAdapter(channels=[CONTROL], manual=True))
        with self.assertRaises(AdapterError):
            manual.receive(DIAG)                            # not in channels


if __name__ == "__main__":
    unittest.main()
