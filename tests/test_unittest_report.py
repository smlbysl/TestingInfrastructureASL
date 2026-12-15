"""Run report of plain unittest runs (asl_testing.report.unittest_runner): the same results folder as under pytest."""

__author__ = "İsmail Baysal"

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SAMPLE = '''
import unittest
from asl_testing import BenchTestCase, CheckedTestCase, check, spec, step
from asl_testing import Direction
from projects.example_project.messages import comut
from tests.settings import DEST, SRC


class PlainTests(unittest.TestCase):
    def test_passes(self):
        self.assertEqual(1, 1)

    def test_fails(self):
        self.assertEqual(1, 2)

    def test_errors(self):
        raise RuntimeError("broken")

    @unittest.skip("not on this bench")
    def test_skipped(self):
        pass

    def test_sub(self):
        for i in range(2):
            with self.subTest(i=i):
                self.assertEqual(i, 0)


class CheckedTests(CheckedTestCase):
    @spec(title="mode", requirements=["SRS-1"])
    def test_tc001_mode(self):
        with step("set mode", requirements=["SRS-1"]):
            check(what="mode", expected=2, actual=2)

    @spec(title="soft", requirements=["SRS-2"])
    def test_tc002_soft(self):
        with step("two checks", requirements=["SRS-2"]):
            check(what="a", expected=1, actual=3)
            check(what="b", expected=1, actual=1)


class BenchTests(BenchTestCase):
    def test_send(self):
        msg = comut(SRC, DEST, 0x20, direction=Direction.TX)
        self.send(msg)


@unittest.skip("whole class")
class SkippedClass(unittest.TestCase):
    def test_x(self):
        pass
'''


class UnittestReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tests = Path(cls.tmp.name) / "sample"
        tests.mkdir()
        (tests / "test_sample.py").write_text(textwrap.dedent(SAMPLE), encoding="utf-8")
        cls.results = Path(cls.tmp.name) / "results"
        (Path(cls.tmp.name) / "pyproject.toml").write_text(            # the sample project: bench sim of the repo
            '[tool.asl]\nstation = "sim"\nbenches = ["benches.sim"]\n[tool.asl.report]\nfolder = "results"\n',
            encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), os.environ.get("PYTHONPATH", "")]))
        env.pop("ASL_STATION", None)
        cls.proc = subprocess.run(
            [sys.executable, "-m", "asl_testing.cli", "unittest", "discover", "-s", str(tests), "-t", str(tests)],
            cwd=cls.tmp.name, env=env, capture_output=True, text=True, timeout=120)
        runs = list(cls.results.iterdir()) if cls.results.exists() else []
        cls.run_folder = runs[0] if runs else None

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def report(self) -> dict:
        self.assertIsNotNone(self.run_folder, self.proc.stdout + self.proc.stderr)
        return json.loads((self.run_folder / "report.json").read_text(encoding="utf-8"))

    def test_files_of_the_run(self):
        self.assertNotEqual(self.proc.returncode, 0)            # failed tests: unittest exit code stays
        for name in ("report.json", "results.jsonl", "trace_matrix.csv", "test.log", "report.html", "traffic.csv"):
            self.assertTrue((self.run_folder / name).exists(), name)
        self.assertIn("asl_testing report:", self.proc.stderr)

    def test_outcomes(self):
        outcomes = {t["id"].split(".", 1)[-1]: t["outcome"] for t in self.report()["tests"]}
        self.assertEqual(outcomes["PlainTests.test_passes"], "passed")
        self.assertEqual(outcomes["PlainTests.test_fails"], "failed")
        self.assertEqual(outcomes["PlainTests.test_errors"], "error")
        self.assertEqual(outcomes["PlainTests.test_skipped"], "skipped")
        self.assertEqual(outcomes["PlainTests.test_sub"], "failed")
        self.assertEqual(outcomes["CheckedTests.test_tc001_mode"], "passed")
        self.assertEqual(outcomes["CheckedTests.test_tc002_soft"], "failed")     # soft check after the body
        self.assertEqual(outcomes["BenchTests.test_send"], "passed")
        self.assertTrue(any("SkippedClass" in k and v == "skipped" for k, v in outcomes.items()), outcomes)

    def test_spec_steps_and_requirements(self):
        data = self.report()
        mode = next(t for t in data["tests"] if t["id"].endswith("test_tc001_mode"))
        self.assertEqual(mode["tc_id"], "SAMPLE-TC001")
        self.assertEqual(mode["steps"][0]["title"], "set mode")
        self.assertEqual(data["coverage"]["SRS-1"]["status"], "NORMAL_ONLY")    # only NORMAL tests
        soft = next(t for t in data["tests"] if t["id"].endswith("test_tc002_soft"))
        self.assertIn("a", soft["message"])

    def test_folder_per_test(self):
        folders = [p for p in self.run_folder.iterdir() if p.is_dir()]
        names = {p.name.rsplit("_", 1)[0] for p in folders}
        self.assertTrue({"PlainTests", "CheckedTests", "BenchTests"} <= names, names)
        checked = next(p for p in folders if p.name.startswith("CheckedTests"))
        tc = next(p for p in checked.iterdir() if p.name.startswith("SAMPLE-TC001"))
        for name in ("log.txt", "trace.json", "result.json"):
            self.assertTrue((tc / name).exists(), name)
        bench = next(p for p in folders if p.name.startswith("BenchTests"))
        send = next(bench.iterdir())
        self.assertIn("comut", (send / "traffic.csv").read_text(encoding="utf-8"))
        rules = json.loads((send / "result.json").read_text(encoding="utf-8")).get("rules")
        self.assertTrue(rules)

    def test_bench_in_the_report(self):
        data = self.report()
        self.assertEqual(data["run"]["bench"], "sim")
        self.assertTrue(data["run"].get("bench_info"))


if __name__ == "__main__":
    unittest.main()
