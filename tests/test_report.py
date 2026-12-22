"""asl_testing/report: the run record, the procedure from the test files, their match, the files written."""

__author__ = "İsmail Baysal"

import csv
import json
import logging
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from asl_testing.report import doors, html, record
from asl_testing.report.match import match
from asl_testing.report.procedure import read_tests
from asl_testing.testing import log, verify

ROOT = Path(__file__).resolve().parents[1]

SOURCE = '''
import pytest

@spec(type="normal")
class TestA:
    @spec(id="TC-1", requirements=["R-1", "R-2"], description="first")
    @precondition("operational")
    def test_one(self, bench):
        with step("Send"):
            verify_equal(bench.x, 1, "X")
            with step(f"Round {i} of 3"):
                soft_verify_between(v, 0, 5, "V")
        with soft_step("Read"):
            assert actual(r[1]) in ("A", "B"), "Name"
            bench.dut.request("IBIT", timeout=1.0)
        with step("End"):
            verify_wait(signals.status, mode=4, timeout=0.5, after=m)
            soft_verify_wait(STATUS, lambda s: s.temp > 50, name="Hot")

@pytest.mark.requirement("R-3")
@pytest.mark.description("marks")
@rules(NotReceived(ALARM))
def test_two():
    verify_true(a, "A")
'''


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.addCleanup(verify.take_soft_failures)

    def cases(self, source=SOURCE):
        (self.dir / "test_a.py").write_text(textwrap.dedent(source), encoding="utf-8")
        return read_tests(self.dir, ["."])


class ProcedureTests(Case):
    def test_identity_and_steps(self):
        one, two = self.cases()
        self.assertEqual((one.tc_id, one.requirements, one.type, one.precondition, one.key),
                         ("TC-1", ["R-1", "R-2"], "normal", ["operational"], "test_a.TestA.test_one"))
        self.assertEqual([(s.id, s.title) for s in one.steps],
                         [("1", "Send"), ("1.1", "Round {i} of 3"), ("2", "Read"), ("3", "End")])
        self.assertEqual([s.expected for s in one.steps],
                         [["X == 1"], ["0 <= V <= 5"], ["Name in ('A', 'B')", "DUT state == IBIT (1.0 s)"],
                          ["signals.status: mode == 4 within 0.5 s", "Hot: s.temp > 50 within 1.0 s"]])
        self.assertEqual((two.requirements, two.description, two.always), (["R-3"], "marks", ["NotReceived(ALARM)"]))
        self.assertEqual([(s.id, s.title, s.expected) for s in two.steps], [("1", "marks", ["A: True"])])

    def test_the_same_id_twice(self):
        with self.assertRaisesRegex(ValueError, "TC-1"):
            self.cases("@spec(id='TC-1')\ndef test_a(): pass\n@spec(id='TC-1')\ndef test_b(): pass\n")


class RecordTests(Case):
    def record(self, body, result="PASSED", name="test_a.py::TestA::test_one", error=""):
        recorder = record.RunRecorder(self.dir / record.FILE, station="sim")
        try:
            recorder.begin_test(name, None)
            body()
            recorder.end_test(result)
            if error:
                recorder.outcome(name, None, result, error)
        finally:
            recorder.close()
        return record.read(self.dir)

    def test_events_and_steps(self):
        def body():
            log.step_begin("Send")
            verify.verify_equal(1, 1, "X")
            log.step_begin("Round 1 of 3")
            log.info("note")
            log.step_end()
            log.step_end()
            log.rule("timing/x", "late", "warn")
        run, (test,) = self.record(body)
        self.assertEqual(run["station"], "sim")
        self.assertIn("finished", run)
        self.assertEqual([(e["kind"], e.get("id") or e["step"]) for e in test["events"]],
                         [("step", "1"), ("check", "1"), ("step", "1.1"), ("log", "1.1"), ("rule", None)])

    def test_expected_actual_result_lines_are_a_check(self):
        logger = logging.getLogger("project")
        logger.setLevel(logging.INFO)

        def body():
            logger.info("EXPECTED  CRC check == 4660")
            logger.info("ACTUAL  CRC check = 4661")
            logger.error("RESULT  FAILED")
            logger.info("other")
        _, (test,) = self.record(body)
        check, other = test["events"]
        self.assertEqual([check[k] for k in ("name", "op", "expected", "actual", "result")],
                         ["CRC check", "==", "4660", "4661", "FAILED"])
        self.assertEqual((other["kind"], other["logger"]), ("log", "project"))

    def test_our_own_lines_are_not_recorded_twice(self):
        _, (test,) = self.record(lambda: verify.verify_equal(1, 1, "X"))
        self.assertEqual([e["kind"] for e in test["events"]], ["check"])

    def test_match(self):
        def body():
            for i in (1, 2):
                log.step_begin("Send")
                verify.soft_verify_equal(1, 1, "X")
                log.step_begin(f"Round {i} of 3")
                verify.soft_verify_equal(i, 1, "V")
                log.step_end()
                log.step_end()
        run, tests = self.record(body, "FAILED")
        (one, two), unknown = match(self.cases(), tests)
        self.assertEqual((one.result, two.result, unknown), ("FAIL", "NOT RUN", []))
        self.assertEqual([s.result for s in one.steps], ["FAIL", "FAIL", "NOT RUN", "NOT RUN"])
        self.assertEqual(one.steps[1].actual, ["V = 1", "V = 2 [FAIL]"])
        self.assertEqual(one.comment, "V: expected == 1, actual 2")
        doors.write(self.dir / "d", [one, two], run, {"Test Result": "Sonuç"})
        with open(self.dir / "d" / "test_results.csv", encoding="utf-8-sig", newline="") as f:
            rows = {r["Key"]: r["Sonuç"] for r in csv.DictReader(f)}
        self.assertEqual((rows["TC-1"], rows["TC-1.S1.1"], rows["TC-1.S2"], rows["test_a.test_two.R"]),
                         ("FAIL", "FAIL", "NOT RUN", "NOT RUN"))

    def test_error_and_parameters(self):
        rec = {"begin": 0, "end": 1, "spec": {}, "rules": [], "events": [], "error": "", "result": "PASSED"}
        tests = [{**rec, "key": "test_a.test_two[1]"},
                 {**rec, "key": "test_a.test_two[2]", "result": "ERROR", "error": "no power"}]
        (_, two), _ = match(self.cases(), tests)
        self.assertEqual((two.result, two.comment), ("NOT RUN", "[2] ERROR: no power"))
        tests[1]["result"] = "FAILED"
        self.assertEqual(match(self.cases(), tests)[0][1].result, "FAIL")

    def test_html_keeps_the_page_whole(self):
        run, _ = self.record(lambda: log.info("</script><b>"))
        path = html.write(self.dir, self.dir, self.cases())
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count("</script>"), 1)
        self.assertIn('"NOT RUN"', text)


class RunTests(Case):
    """A real run of the demo in its own process: pytest plugin, bench, recorder, asl-report."""

    def test_demo(self):
        env = {**__import__("os").environ, "ASL_LOG_DIR": str(self.dir)}
        subprocess.run([sys.executable, "-m", "pytest", "examples/report_demo", "-q"], cwd=ROOT, env=env,
                       capture_output=True, timeout=120)
        run_dir = next(p for p in self.dir.iterdir() if p.is_dir())
        done = subprocess.run([sys.executable, "-m", "asl_testing.report", str(run_dir), "--tests",
                               "examples/report_demo"], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(run_dir / "doors" / "test_results.csv", encoding="utf-8-sig", newline="") as f:
            rows = {r["Key"]: r for r in csv.DictReader(f)}
        self.assertEqual([rows[f"TC-DEV-00{i}"]["Test Result"] for i in range(1, 8)],
                         ["PASS", "PASS", "FAIL", "FAIL", "FAIL", "NOT RUN", "NOT RUN"])
        self.assertEqual([rows[f"TC-DEV-008.S{i}"]["Test Result"] for i in (1, 2, 3)], ["PASS", "PASS", "FAIL"])
        self.assertRegex(rows["TC-DEV-008.S3"]["Actual Result"], r"did not come, \d packet.*last comut=\[3, 0\]")
        self.assertEqual([rows[f"TC-DEV-004.S{i}"]["Test Result"] for i in (1, 2, 3)], ["PASS", "FAIL", "NOT RUN"])
        self.assertEqual(rows["TC-DEV-005.R"]["Test Result"], "FAIL")
        self.assertIn("MAINTENANCE", rows["TC-DEV-006"]["Test Comment"])
        page = (run_dir / "report.html").read_text(encoding="utf-8")
        data = json.loads(page.split("const D = ", 1)[1].split(";\nconst $", 1)[0])
        self.assertTrue(any(p.get("fields") for p in data["packets"]))


if __name__ == "__main__":
    unittest.main()
