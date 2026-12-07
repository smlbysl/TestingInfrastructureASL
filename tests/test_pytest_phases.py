"""Phases under pytest (separate pytest process): order, --phase, and the gate after a failed powerup test."""

__author__ = "İsmail Baysal"

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.test_pytest_plugin import INI, ROOT

TESTS = '''
import pytest
from asl_testing.dut import State


@pytest.mark.phase("operational")
def test_b_operational(dut):
    assert dut.state is State.OPERATIONAL


@pytest.mark.phase("powerup")
def test_a_powerup(dut):
    dut.power_on()
    dut.wait_state(State.OPERATIONAL)
    assert FAIL_POWERUP is False


def test_no_phase(comm):
    pass

FAIL_POWERUP = False
'''


class PhaseTests(unittest.TestCase):
    def run_sample(self, fail_powerup: bool, *args):
        folder = Path(tempfile.mkdtemp())
        (folder / "pytest.ini").write_text(INI, encoding="utf-8")
        source = TESTS.replace("FAIL_POWERUP = False", f"FAIL_POWERUP = {fail_powerup}")
        (folder / "test_phase_sample.py").write_text(textwrap.dedent(source), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        env.pop("ASL_BENCH", None)
        out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=folder,
                             env=env, capture_output=True, text=True, timeout=60).stdout
        reports = list((folder / "results").glob("*/report.json"))
        data = json.loads(reports[0].read_text(encoding="utf-8")) if reports else {"tests": []}
        return out, [(t["id"].split("::")[-1], t["outcome"]) for t in data["tests"]]

    def test_order_by_phase(self):
        out, tests = self.run_sample(False)
        self.assertEqual(tests, [("test_no_phase", "passed"), ("test_a_powerup", "passed"),
                                 ("test_b_operational", "passed")], out)

    def test_gate_after_a_failed_powerup(self):
        out, tests = self.run_sample(True)
        self.assertEqual(tests[1:], [("test_a_powerup", "failed"), ("test_b_operational", "error")], out)
        self.assertIn("DUT did not power up", out)

    def test_only_one_phase(self):
        out, tests = self.run_sample(False, "--phase=powerup")
        self.assertEqual(tests, [("test_a_powerup", "passed")], out)


if __name__ == "__main__":
    unittest.main()
