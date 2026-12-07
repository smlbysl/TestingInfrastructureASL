"""The pytest plugin end to end: a small test project is run in a separate pytest process.

The separate process keeps the bench and the trace of this run out of it.
"""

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

INI = """
[pytest]
addopts = -p asl_testing.pytest_plugin --bench=sim
asl_benches = benches.sim
asl_results = results
"""

TESTS = '''
import pytest
from asl_testing import Direction, spec, step
from projects.example_project.messages import comut, request


@spec(id="TC-1", title="Request is sent", description="d", requirements=["SRS-1", "SRS-2"])
def test_send(comm):
    with step("Komut gönderilir"):
        assert comm.send(request(1, 2, 0x10, direction=Direction.TX))


@spec(id="TC-2", requirements="SRS-1")
def test_no_answer(comm):
    status = comut(2, 1, 0x20)
    assert comm.wait_for(status, lambda s: True, timeout=0.02) is not None, "no comut"


def test_without_spec(bench, adapter):
    assert bench.adapter is adapter


@pytest.mark.hardware
def test_on_target(comm):
    pass
'''


class PluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        (cls.dir / "pytest.ini").write_text(INI, encoding="utf-8")
        (cls.dir / "test_sample.py").write_text(textwrap.dedent(TESTS), encoding="utf-8")

    def run_pytest(self, *args) -> subprocess.CompletedProcess:
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        env.pop("ASL_HARDWARE", None)
        env.pop("ASL_BENCH", None)
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
                              cwd=self.dir, env=env, capture_output=True, text=True, timeout=60)

    def report(self) -> dict:
        reports = sorted((self.dir / "results").glob("*/report.json"))
        return json.loads(reports[-1].read_text(encoding="utf-8"))

    def test_report_json(self):
        result = self.run_pytest()
        self.assertIn("1 failed, 2 passed, 1 skipped", result.stdout)
        self.assertIn("asl_testing report:", result.stdout)
        data = self.report()
        self.assertEqual(data["run"]["bench"], "sim")
        self.assertEqual(data["run"]["summary"], {"passed": 2, "failed": 1, "skipped": 1, "error": 0})
        tests = {t["id"].split("::")[-1]: t for t in data["tests"]}
        send = tests["test_send"]
        self.assertEqual(send["spec"]["title"], "Request is sent")
        self.assertEqual([r["kind"] for r in send["trace"]], ["step", "send", "step_end"])
        self.assertTrue((Path(send["folder"]) / "trace.json").exists())
        self.assertTrue((Path(send["folder"]) / "log.txt").exists())
        failed = tests["test_no_answer"]
        self.assertEqual(failed["outcome"], "failed")
        self.assertIn("no comut", failed["message"])
        self.assertEqual(failed["trace"][-1]["result"], "timeout")
        self.assertIn("ASL_HARDWARE", tests["test_on_target"]["message"])
        self.assertEqual({r: [t["outcome"] for t in ts] for r, ts in data["requirements"].items()},
                         {"SRS-1": ["passed", "failed"], "SRS-2": ["passed"]})

    def test_select_by_requirement(self):
        self.assertIn("1 passed", self.run_pytest("--no-asl-report", "-k", "SRS-2").stdout)
        self.assertIn("2 deselected", self.run_pytest("--no-asl-report", "-m", "requirement").stdout)

    def test_unknown_bench(self):
        result = self.run_pytest("--no-asl-report", "--bench=lab9", "-k", "test_send")
        self.assertIn("no bench 'lab9'; known: sim", result.stdout)


if __name__ == "__main__":
    unittest.main()
