"""@spec: fields from class and test, log lines at begin_test, spec.csv with the result, use_format."""
import csv
import logging
import tempfile
import unittest
from pathlib import Path

from asl_testing import Bench, spec
from asl_testing.testing import spec as spec_mod
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase

STATION = Path(__file__).resolve().parents[1] / "stations" / "sim.toml"


@spec(type="normal", priority="low", level="system")
class Specced(unittest.TestCase):
    __test__ = False                    # only a holder of @spec here
    @spec(id="TC-1", requirements="SRS-1", priority="high", description="Does it")
    def test_a(self):
        pass

    def test_b(self):
        pass


class SpecTests(unittest.TestCase):
    def setUp(self):
        spec_mod.use_format(None)
        self.addCleanup(spec_mod.use_format, None)

    def test_class_then_test_fields(self):
        s = spec_mod.spec_of(Specced("test_a"))
        self.assertEqual((s.id, s.requirements, s.description, s.type, s.priority),
                         ("TC-1", ("SRS-1",), "Does it", "normal", "high"))
        self.assertEqual(s.extra, {"level": "system"})
        self.assertEqual(spec_mod.spec_of(Specced("test_b")).priority, "low")
        self.assertIsNone(spec_mod.spec_of(self))

    def test_pytest_item_like(self):
        class Item:
            function = Specced.test_a
            cls = Specced
        self.assertEqual(spec_mod.spec_of(Item()).id, "TC-1")

    def test_default_lines_and_use_format(self):
        s = spec_mod.spec_of(Specced("test_a"))
        self.assertEqual(spec_mod.format_lines(s)[:2], ["SPEC id: TC-1", "SPEC requirements: SRS-1"])
        spec_mod.use_format(lambda x: [f"Requirement: {r}" for r in x.requirements])
        self.assertEqual(spec_mod.format_lines(s), ["Requirement: SRS-1"])

    def test_bench_writes_lines_and_csv(self):
        ProjectBase.clear_registry()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with self.assertLogs(level=logging.INFO) as logs:
            with Bench(STATION, MyChannels, [ProjectBase], log_dir=tmp.name) as bench:
                with bench.test(Specced("test_a")):
                    pass
                with bench.test(Specced("test_b")):
                    pass
                run_dir = bench.run_dir
        self.assertTrue(any("SPEC id: TC-1" in line for line in logs.output))
        rows = list(csv.reader(open(run_dir / "spec.csv", encoding="utf-8")))
        self.assertEqual(rows[0], spec_mod.CSV_HEADER)
        self.assertEqual(rows[1][1:], ["TC-1", "SRS-1", "Does it", "normal", "high", "UNKNOWN"])
        self.assertEqual(rows[2][1:6], ["", "", "", "normal", "low"])


if __name__ == "__main__":
    unittest.main()
