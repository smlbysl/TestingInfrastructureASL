"""Rules under pytest (separate pytest process): markers, a violation fails a passing test, LinkOk is an ERROR."""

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
import time
import pytest
from asl_testing import Direction, LinkError, precondition, rule, use_rules
from asl_testing.rules import Counter
from projects.example_project.messages import comut


def device(adapter, counter):
    tx = comut(2, 1, 0x20, direction=Direction.TX)
    tx.messageCounter.val = counter - 1
    adapter.inject(tx.channel, tx.pack())


def bad_checksum(adapter):
    rx = comut(2, 1, 0x20)
    wire = bytearray(comut(2, 1, 0x20, direction=Direction.TX).pack())
    wire[-1] ^= 0xFF
    adapter.inject(rx.channel, bytes(wire))
    time.sleep(0.05)


@pytest.mark.rules(Counter(comut, "messageCounter"))
def test_counter_jump(comm, adapter):
    rx = comut(2, 1, 0x20)
    device(adapter, 1)
    device(adapter, 3)
    assert comm.wait_new(rx, timeout=1.0)
    time.sleep(0.05)


@pytest.mark.allow("integrity")
def test_allowed(comm, adapter):
    bad_checksum(adapter)


def test_expected(comm, adapter, rules):
    rules.expect_violation("integrity", count=1)
    bad_checksum(adapter)


def test_link_down(comm):
    comm.bus.publish(LinkError(None, "send", OSError("down"), time.time()))


@rule(comut)
def small(values):
    return f"big {values.comut[0]}" if values.comut[0] > 10 else None


@use_rules(small)
def test_function_rule_without_comm(adapter):
    rx = comut(2, 1, 0x20)
    tx = comut(2, 1, 0x20, direction=Direction.TX)
    tx.comut[0] = 20
    adapter.inject(tx.channel, tx.pack())
    time.sleep(0.05)


@precondition(lambda bench: False)
def test_precondition_not_met():
    pass
'''


class PytestRulesTests(unittest.TestCase):
    def test_rules_under_pytest(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "pytest.ini").write_text(INI, encoding="utf-8")
        (folder / "test_rules_sample.py").write_text(textwrap.dedent(TESTS), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        env.pop("ASL_BENCH", None)
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=folder,
                                env=env, capture_output=True, text=True, timeout=60)
        self.assertIn("2 failed, 3 passed, 2 errors", result.stdout, result.stdout)
        data = json.loads(next((folder / "results").glob("*/report.json")).read_text(encoding="utf-8"))
        tests = {t["id"].split("::")[-1]: t for t in data["tests"]}
        self.assertEqual(tests["test_counter_jump"]["outcome"], "failed")
        self.assertIn("1 -> 3, expected 2", tests["test_counter_jump"]["message"])
        self.assertEqual([v["severity"] for v in tests["test_allowed"]["rules"]["violations"]], ["warn"])
        self.assertEqual(tests["test_allowed"]["rules"]["allowed"], ["integrity"])
        self.assertEqual(tests["test_expected"]["outcome"], "passed")
        self.assertEqual(tests["test_link_down"]["outcome"], "error")
        self.assertIn("violation", [r["kind"] for r in tests["test_counter_jump"]["trace"]])
        self.assertIn("big 20", tests["test_function_rule_without_comm"]["message"])
        self.assertIn("precondition <lambda> not met", tests["test_precondition_not_met"]["message"])
        self.assertTrue(any((folder / "results").glob("*/traffic.csv")))


if __name__ == "__main__":
    unittest.main()
