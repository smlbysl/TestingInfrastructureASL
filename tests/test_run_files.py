"""Bench log_dir: one folder per run, traffic.csv with the boundary lines, errors.log."""
import csv
import tempfile
import time
import unittest
from pathlib import Path

from asl_testing import Bench
from asl_testing.bench.station import Station
from projects.example_project.header import ProjectBase
from projects.example_project.channels import MyChannels

ROOT = Path(__file__).resolve().parents[1]
STATION = ROOT / "stations" / "sim.toml"


class RunFilesTests(unittest.TestCase):
    def setUp(self):
        ProjectBase.clear_registry()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def rows(self, bench):
        return list(csv.reader(open(bench.run_dir / "traffic.csv", encoding="utf-8")))

    def test_without_log_dir_no_files(self):
        with Bench(STATION, MyChannels, [ProjectBase]) as bench:
            self.assertIsNone(bench.run_dir)

    def test_one_folder_per_run_with_boundaries(self):
        with Bench(STATION, MyChannels, [ProjectBase], log_dir=self.tmp.name) as bench:
            run_dir = bench.run_dir
            self.assertTrue(run_dir.name.endswith("_sim"))
            with bench.suite(RunFilesTests):
                with bench.test(self):
                    bench.power.on()                # the sim device sends its status
                    time.sleep(0.15)
                    bench.power.off()
        rows = list(csv.reader(open(run_dir / "traffic.csv", encoding="utf-8")))
        kinds = [r[2] for r in rows[1:] if r[2].isupper() and "_" in r[2]]
        self.assertEqual(kinds, ["RUN_BEGIN", "SUITE_BEGIN", "TEST_BEGIN", "TEST_END", "SUITE_END", "RUN_END"])
        names = {r[2]: r[4] for r in rows[1:]}
        self.assertEqual(names["TEST_BEGIN"], self.id())
        self.assertTrue(names["TEST_END"].startswith(self.id() + " "))
        self.assertTrue(names["SUITE_BEGIN"].endswith("RunFilesTests"))
        self.assertTrue((run_dir / "errors.log").exists())
        begin = next(i for i, r in enumerate(rows) if r[2] == "TEST_BEGIN")
        end = next(i for i, r in enumerate(rows) if r[2] == "TEST_END")
        self.assertTrue(any(r[2] == "RX" for r in rows[begin:end]), "the packets of the test are between")

    def test_result_on_the_end_line(self):
        class Item:                                         # a pytest item as the plugin leaves it
            nodeid = "t.py::test_x"
            asl_result = "PASSED"
        with Bench(STATION, MyChannels, [ProjectBase], log_dir=self.tmp.name) as bench:
            with bench.test(Item()):
                pass
            failing = Item()
            failing.asl_result = "FAILED"
            with bench.test(failing):
                pass
            with self.assertRaises(AssertionError):
                with bench.test(Item()):
                    from asl_testing import soft_verify_equal
                    soft_verify_equal(1, 2, "soft")         # the body passes, a soft failure fails the test
            run_dir = bench.run_dir
        ends = [r[4] for r in csv.reader(open(run_dir / "traffic.csv", encoding="utf-8")) if r[2] == "TEST_END"]
        self.assertEqual(ends, ["t.py::test_x PASSED", "t.py::test_x FAILED", "t.py::test_x FAILED"])

    def test_two_runs_in_the_same_second_do_not_mix(self):
        st = Station.load(STATION)
        dirs = []
        for _ in range(2):
            ProjectBase.clear_registry()
            with Bench(st, MyChannels, [ProjectBase], log_dir=self.tmp.name) as bench:
                dirs.append(bench.run_dir)
        self.assertNotEqual(dirs[0], dirs[1])
        self.assertEqual(len(list(Path(self.tmp.name).iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
