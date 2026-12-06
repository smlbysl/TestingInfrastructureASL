"""Trace (records of a test without code in the test), @spec and the run report."""

__author__ = "İsmail Baysal"

import json
import tempfile
import time
import unittest

from asl_testing import Direction, LinkError, Timing, trace
from asl_testing.report import RunReport
from asl_testing.spec import Spec, spec, spec_of
from projects.example_project.channels import MyChannels
from projects.example_project.messages import comut, motor_cmd, request
from tests.base import CommTestCase
from tests.settings import DEST, SRC


class TraceTests(CommTestCase):
    """The trace is begun here by the test itself (under pytest the plugin has begun one: it is replaced)."""

    def setUp(self):
        super().setUp()
        trace.begin(self.id())
        self.addCleanup(trace.end)

    def records(self) -> list[dict]:
        self.bench.flush()
        return trace.current().snapshot()

    def kinds(self) -> list[str]:
        return [r["kind"] for r in self.records()]

    def test_send_start_stop_and_waits_are_recorded(self):
        msg = request(SRC, DEST, 0x10, direction=Direction.TX)
        self.comm.send(msg)
        motor = motor_cmd(SRC, DEST, 0x30, direction=Direction.TX, tx=Timing(0.01))
        self.comm.start(motor)
        self.comm.stop(motor)
        self.comm.stop(motor)                                   # not running: not recorded again
        status = comut(DEST, SRC, 0x20)
        self.comm.wait_for(status, lambda s: True, timeout=0.02)
        self.assertEqual(self.kinds(), ["send", "start", "stop", "wait_for"])
        send = self.records()[0]
        self.assertEqual((send["message"], send["channel"], send["result"]), ("request", str(msg.channel), "pass"))
        self.assertIn("values", send)
        self.assertEqual(self.records()[1]["period_s"], 0.01)
        self.assertEqual(self.records()[3]["result"], "timeout")

    def test_expect_helpers_are_checks(self):
        status = comut(DEST, SRC, 0x20)
        self.device_sends(comut(DEST, SRC, 0x20, direction=Direction.TX, comut=(2, 0)))
        self.expect_value(status, lambda s: s.comut[0] == 2, after=0)
        with self.assertRaises(AssertionError):
            self.expect_value(status, lambda s: s.comut[0] == 9, timeout=0.02, after=0)
        checks = [r for r in self.records() if r["kind"] == "check"]
        self.assertEqual([c["result"] for c in checks], ["pass", "fail"])
        self.assertIn("no packet met the condition", checks[1]["detail"])

    def test_link_problems_are_errors(self):
        self.comm.bus.publish(LinkError(MyChannels.CONTROL, "send", OSError("down"), time.time()))
        errors = [r for r in self.records() if r["kind"] == "error"]
        self.assertEqual(errors[0]["event"], "LinkError")
        self.assertIn("down", errors[0]["detail"])

    def test_step_groups_the_records_and_records_a_failure(self):
        with trace.step("Komut gönderilir"):
            self.comm.send(request(SRC, DEST, 0x10, direction=Direction.TX))
        with self.assertRaises(ValueError):
            with trace.step("Hatalı adım"):
                raise ValueError("bad")
        records = self.records()
        self.assertEqual([r["kind"] for r in records], ["step", "send", "step_end", "step", "step_end"])
        self.assertEqual(records[1]["step"], "Komut gönderilir")
        self.assertEqual(records[4]["result"], "fail")

    def test_nothing_is_kept_without_a_trace(self):
        trace.end()
        self.comm.send(request(SRC, DEST, 0x10, direction=Direction.TX))
        trace.check("x", True)
        self.assertIsNone(trace.current())


class SpecTests(unittest.TestCase):
    def test_spec_is_on_the_function(self):
        @spec(id="SRS-1", title="t", description="d")
        def test_x():
            pass
        info = spec_of(test_x)
        self.assertEqual(info.verifies, ("SRS-1",))             # default: its own id
        self.assertEqual(info.as_dict()["verifies"], ["SRS-1"])
        self.assertNotIn("extra", info.as_dict())

    def test_unknown_field_and_missing_id(self):
        with self.assertRaises(TypeError):
            spec(id="SRS-1", titel="typo")
        with self.assertRaises(ValueError):
            spec(id="")

    def test_on_a_unittest_method(self):
        class T(unittest.TestCase):
            @spec(id="TC-7", verifies=["SRS-2", "SRS-3"], extra={"level": "system"})
            def test_y(self):
                pass
        self.assertEqual(spec_of(T("test_y").test_y), Spec(id="TC-7", verifies=("SRS-2", "SRS-3"),
                                                            extra={"level": "system"}))


class ReportTests(unittest.TestCase):
    def test_report_json_and_requirements(self):
        report = RunReport(tempfile.mkdtemp(), bench="sim", run_name="run")
        folder = report.test_folder("tests/test_a.py::Cls::test_b[1]")
        self.assertEqual(folder.name, "test_a__Cls__test_b_1_")
        report.add_test("tests/test_a.py::Cls::test_b[1]", "passed", 0.5, spec={"id": "TC-1", "verifies": ["SRS-1"]},
                        trace=[{"kind": "send"}], folder=folder)
        report.add_test("tests/test_a.py::test_c", "failed", 0.1, spec={"id": "TC-2", "verifies": ["SRS-1"]},
                        message="AssertionError: x")
        data = json.loads(report.write().read_text(encoding="utf-8"))
        self.assertEqual(data["run"]["summary"], {"passed": 1, "failed": 1, "skipped": 0, "error": 0})
        self.assertEqual([t["outcome"] for t in data["requirements"]["SRS-1"]], ["passed", "failed"])
        self.assertEqual(json.loads((folder / "trace.json").read_text(encoding="utf-8")), [{"kind": "send"}])
        with self.assertRaises(ValueError):
            report.add_test("x", "broken", 0)


if __name__ == "__main__":
    unittest.main()
