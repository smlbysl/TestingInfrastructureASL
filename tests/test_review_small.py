"""Regressions of the small findings of the code review (k1-k11) and the monitor web service."""

__author__ = "İsmail Baysal"

import csv
import json
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from asl_testing import Direction, FakeHttpComAdapter, Timing
from asl_testing.adapter.link import Udp, UdpAdapter
from asl_testing.message.history import MessageHistory, Record
from asl_testing.services.comm_logger import CommLogger
from asl_testing.services.monitor.service import MonitorService
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut, motor_cmd
from tests.base import PROJECTS, open_comm
from tests.settings import DEST, SRC
from tests.test_udp_adapter import LOCAL, Device, Sink, UdpChannels, free_port


class CommTests(unittest.TestCase):
    def test_stop_all_is_in_the_actions(self):                      # k1
        comm = open_comm(FakeHttpComAdapter(channels=MyChannels))
        self.addCleanup(comm.close)
        seen = []
        comm.action_listeners.append(lambda kind, msg, info: seen.append(kind))
        comm.start(motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.05)))
        comm.stop_all()
        self.assertEqual(seen, ["start", "stop"])

    def test_close_ends_everything_when_the_adapter_fails(self):    # k2
        class Broken(FakeHttpComAdapter):
            def close(self):
                super().close()
                raise RuntimeError("close")
        comm = open_comm(Broken(channels=MyChannels))
        sub = comm.subscribe(object, lambda e: None)
        with self.assertRaises(RuntimeError):
            comm.close()
        self.assertFalse(comm._opened)
        self.assertFalse(sub.is_alive())
        self.assertFalse(comm.rx._thread)


class HistoryTests(unittest.TestCase):
    def test_a_slow_predicate_does_not_hold_up_the_rx_thread(self):     # k3
        history = MessageHistory(16)
        image = bytes(comut(DEST, SRC, 0x20))
        history.push(Record(1, None, 0.0, image, comut))
        entered = threading.Event()

        def slow(_):
            entered.set()
            time.sleep(0.3)
            return False

        waiter = threading.Thread(target=history.wait_for, args=(slow, 0, 0.5))
        waiter.start()
        entered.wait(1)
        started = time.monotonic()
        history.push(Record(2, None, 0.0, image, comut))              # the RX thread
        self.assertLess(time.monotonic() - started, 0.1)
        waiter.join()

    def test_wait_for_finds_a_later_record(self):
        history = MessageHistory(16)
        image = bytes(comut(DEST, SRC, 0x20))
        threading.Timer(0.05, lambda: history.push(Record(5, None, 0.0, image, comut))).start()
        found = history.wait_for(lambda s: True, 0, 1.0)
        self.assertEqual(found.seq, 5)
        self.assertIsNone(history.wait_for(lambda s: True, 5, 0.05))


class StateTests(unittest.TestCase):
    def test_counts_are_taken_once_by_two_threads(self):             # k4
        msg = comut(DEST, SRC, 0x20)
        for _ in range(1000):
            msg._rx.on_receive()
        taken = []
        threads = [threading.Thread(target=lambda: taken.append(msg.has_new())) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(taken), 1000)


class CommLoggerTests(unittest.TestCase):
    def test_rows_are_on_disk_after_flush_and_not_flushed_per_row(self):    # k5
        comm = open_comm(FakeHttpComAdapter(channels=MyChannels))
        self.addCleanup(comm.close)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "traffic.csv"
            logger = CommLogger(comm, str(path))
            flushes = []
            real = logger._flush_files
            logger._flush_files = lambda: (flushes.append(1), real())
            logger.flush_interval = 10.0
            msg = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
            gate = threading.Event()
            comm.subscribe(object, lambda e: None)
            logger._sub.queue.put(_Wait(gate))                      # events queue up behind it (a busy run)
            for _ in range(200):
                comm.send(msg)
            gate.set()
            self.assertTrue(comm.bus.flush(2.0))
            with open(path, newline="", encoding="utf-8") as f:
                self.assertEqual(len(list(csv.reader(f))), 201)
            self.assertLess(len(flushes), 50)
            comm.close()
            logger.close()


class _Wait:
    """An event that holds the subscriber until gate is set."""

    def __init__(self, gate):
        self.gate = gate
        self.host_time = time.time()


class LookupTests(unittest.TestCase):
    def test_channels_of_a_family_are_not_rebuilt_per_packet(self):    # k6
        msg = comut(DEST, SRC, 0x20)
        self.assertIs(msg._registry.channels, msg._registry.channels)


class StreamTests(unittest.TestCase):
    def test_every_adapter_has_its_own_stream(self):                 # k7
        dev = Device()
        self.addCleanup(dev.close)
        port = free_port()
        adapter = UdpAdapter({UdpChannels.S: Udp((LOCAL, port), dev.address)})
        sink = Sink()
        adapter.open(sink)
        self.addCleanup(adapter.close)
        dev.sock.sendto(b"\x05ab", (LOCAL, port))                     # 3 of 5 bytes
        deadline = time.monotonic() + 2
        while adapter.pending(UdpChannels.S) != 3 and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertEqual(adapter.pending(UdpChannels.S), 3)
        self.assertEqual(UdpChannels.S.framing.stream.pending, 0)      # the project's channel keeps nothing


class AdapterBaseTests(unittest.TestCase):
    def test_base_state_with_and_without_super_init(self):           # k8
        from asl_testing.adapter.base import Adapter

        class WithoutInit(Adapter):
            def __init__(self):
                pass

            def send(self, channel, wire):
                return None

            def receive(self, channel):
                return None

            def apply_filter(self, channel, kind, groups):
                pass
        adapter = WithoutInit()
        adapter.set_filter(MyChannels.CONTROL, [[(0, 1)]])
        self.assertEqual(adapter.get_filter(MyChannels.CONTROL), ("INCLUSIVE", [[(0, 1)]]))
        self.assertEqual(FakeHttpComAdapter()._filters, {})


class RunModuleTests(unittest.TestCase):
    def test_shared_bench_functions_are_importable_from_bench(self):  # k9
        from asl_testing import bench, run
        for name in ("use_bench", "shared_bench", "opened_bench", "close_shared_bench", "use_station",
                     "run_station"):
            self.assertIs(getattr(bench, name), getattr(run, name))


def _get(url):
    with urllib.request.urlopen(url, timeout=2) as answer:
        return answer.status, answer.read()


def _post(url, body=b""):
    request = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=2) as answer:
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


class MonitorServiceTests(unittest.TestCase):                        # k11
    def setUp(self):
        self.adapter = FakeHttpComAdapter(channels=MyChannels)
        self.comm = open_comm(self.adapter)
        self.addCleanup(self.comm.close)
        self.monitor = MonitorService(self.comm, PROJECTS, port=0)
        self.monitor.start()
        self.addCleanup(self.monitor.stop)

    def test_page_and_state(self):
        status, page = _get(self.monitor.url + "/")
        self.assertEqual(status, 200)
        self.assertIn(b"<html", page.lower())
        status, body = _get(self.monitor.url + "/api/state")
        self.assertFalse(json.loads(body)["listening"])

    def test_live_recording_and_series(self):
        status, state = _post(self.monitor.url + "/api/start")
        self.assertTrue(state["listening"])
        msg = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
        for _ in range(3):
            self.comm.send(msg)
        self.comm.bus.flush()
        status, state = _get(self.monitor.url + "/api/state")
        streams = json.loads(state)["messages"]
        self.assertTrue(streams)
        stream = streams[0]["id"]
        status, fields = _get(self.monitor.url + f"/api/fields?id={stream}")
        self.assertEqual(status, 200)
        path = next(f["path"] for f in json.loads(fields) if f["plot"])
        status, series = _post(self.monitor.url + "/api/series",
                               json.dumps({"signals": [{"id": stream, "path": path}]}).encode())
        self.assertEqual(status, 200)
        self.assertEqual(len(series["series"][0]["t"]), 3)
        status, state = _post(self.monitor.url + "/api/stop")
        self.assertFalse(state["listening"])
        status, state = _post(self.monitor.url + "/api/clear")
        self.assertEqual(state["messages"], [])

    def test_errors(self):
        with self.assertRaises(urllib.error.HTTPError):
            _get(self.monitor.url + "/api/fields?id=nope")
        status, body = _post(self.monitor.url + "/api/nope")
        self.assertEqual(status, 404)
        offline = MonitorService(None, PROJECTS, port=0)
        with self.assertRaises(RuntimeError):
            offline.listen()

    def test_import_a_comm_logger_csv(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "traffic.csv"
            logger = CommLogger(self.comm, str(path))
            msg = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX)
            self.comm.send(msg)
            self.comm.bus.flush()
            logger.close()
            status, body = _post(self.monitor.url + "/api/import?name=traffic.csv", path.read_bytes())
        self.assertEqual(status, 200)
        self.assertEqual(body["loaded"], 1)


if __name__ == "__main__":
    unittest.main()
