"""ReplayAdapter: a recorded run (traffic.csv) is played per test, by test name, with the recorded gaps."""
import tempfile
import time
import unittest
from pathlib import Path

from asl_testing import Bench, Direction
from asl_testing.adapter.replay import ReplayAdapter, read_recording
from asl_testing.bench.station import Station
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.messages import comut

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "stations" / "sim.toml"


class Item:
    """A pytest item as the plugin leaves it."""
    def __init__(self, nodeid):
        self.nodeid = nodeid


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        ProjectBase.clear_registry()
        with Bench(SIM, MyChannels, [ProjectBase], log_dir=cls.tmp.name) as bench:
            with bench.test(Item("tests/t.py::test_powered")):
                bench.power.on()                        # the sim device sends its status every 50 ms
                time.sleep(0.3)
                bench.power.off()
                time.sleep(0.1)
            with bench.test(Item("tests/t.py::test_quiet")):
                time.sleep(0.1)
            cls.trace = bench.run_dir / "traffic.csv"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def bench(self, **replay):
        ProjectBase.clear_registry()
        names = Station.load(SIM).interfaces
        return Bench(Station.from_dict({"interfaces": {n: {"via": "replay"} for n in names},
                                        "replay": {"file": str(self.trace), **replay}}), MyChannels, [ProjectBase])

    def test_recording_is_read_per_test(self):
        tests = read_recording(self.trace)
        self.assertGreaterEqual(len(tests["tests/t.py::test_powered"]), 4)
        self.assertEqual(tests["tests/t.py::test_quiet"], [])

    def test_the_test_gets_its_packets_with_the_gaps(self):
        with self.bench() as bench:
            status = comut(0x0002, 0x0001, 0x50)            # what the device sent
            with bench.test(Item("tests/t.py::test_powered")):
                started = time.monotonic()
                self.assertEqual(bench.comm.wait_new(status, timeout=1.0), 1)
                time.sleep(0.45)
                n = len(status.rx_history.since(bench.test_mark))
                self.assertGreaterEqual(n, 4)
                self.assertGreater(time.monotonic() - started, 0.3)
            with bench.test(Item("tests/t.py::test_quiet")):
                time.sleep(0.1)
                self.assertEqual(len(status.rx_history.since(bench.test_mark)), 0)

    def test_found_by_last_part_and_fast(self):
        with self.bench(speed=0) as bench:
            status = comut(0x0002, 0x0001, 0x50)
            with bench.test(Item("other/folder.py::test_powered")):
                self.assertGreaterEqual(bench.comm.wait_new(status, timeout=0.5), 1)     # all at once

    def test_unknown_test_plays_nothing_and_tx_goes_nowhere(self):
        with self.bench(speed=0) as bench:
            status = comut(0x0002, 0x0001, 0x50)
            cmd = comut(0x0002, 0x0001, 0x51, direction=Direction.TX)
            with self.assertLogs("asl_testing.adapter.replay", "INFO") as logs:
                with bench.test(Item("t.py::test_not_recorded")):
                    bench.comm.send(cmd)
                    time.sleep(0.1)
                    self.assertFalse(status.has_new())
            self.assertTrue(any("no recording" in line for line in logs.output))
            self.assertTrue(any("REPLAY TX" in line for line in logs.output))

    def test_station_resolves_the_file_and_checks_lines(self):
        st = Path(self.tmp.name) / "replay.toml"
        st.write_text(f'[interfaces]\n"rs422.p0" = {{ via = "replay" }}\n[replay]\nfile = "{self.trace.relative_to(self.tmp.name).as_posix()}"\n')
        [adapter] = Station.load(st).adapters(MyChannels).adapters
        self.assertIsInstance(adapter, ReplayAdapter)
        self.assertEqual(adapter.file, self.trace.resolve())
        with self.assertRaises(ValueError):
            ReplayAdapter({MyChannels.CONTROL: {"port": 1}}, file=self.trace)


if __name__ == "__main__":
    unittest.main()
