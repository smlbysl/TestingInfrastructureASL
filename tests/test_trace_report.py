"""Trace (records of a test without code in the test), @spec and the run report."""

__author__ = "İsmail Baysal"

import json
import tempfile
import time
import unittest
from pathlib import Path

from asl_testing.message.history import case_mark
from asl_testing import Direction, LinkError, Timing, trace
from asl_testing.report.run_report import RunReport, collect_baseline, read_revisions, steps_of
from asl_testing.testing.spec import Change, Kind, Level, Priority, Spec, Technique, report_id, spec, spec_of, tc_id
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
        self.expect_value(status, lambda s: s.comut[0] == 2, after=case_mark())
        with self.assertRaises(AssertionError):
            self.expect_value(status, lambda s: s.comut[0] == 9, timeout=0.02, after=case_mark())
        checks = [r for r in self.records() if r["kind"] == "check"]
        self.assertEqual([c["result"] for c in checks], ["pass", "fail"])
        self.assertIn("no packet met the condition", checks[1]["detail"])

    def test_link_problems_are_errors(self):
        self.rules.allow("linkok")                             # fault on purpose: the rule only warns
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
        self.assertEqual(info.requirements, ("SRS-1",))         # default: its own id
        self.assertEqual(info.as_dict()["requirements"], ["SRS-1"])
        self.assertNotIn("extra", info.as_dict())

    def test_unknown_field_and_id_from_the_name(self):
        with self.assertRaises(TypeError):
            spec(id="SRS-1", titel="typo")

        @spec(requirements=["SRS-1"])
        def test_tc004_mode_command():
            pass
        info = spec_of(test_tc004_mode_command)
        self.assertEqual(info.id, "")
        self.assertEqual(tc_id("tests/test_dev_modes.py", "test_tc004_mode_command"), "DEV_MODES-TC004")
        self.assertIsNone(tc_id("tests/test_dev_modes.py", "test_mode_command"))
        self.assertEqual(report_id(info, "tests/test_dev_modes.py", "test_tc004_mode_command"), "DEV_MODES-TC004")
        self.assertEqual(report_id(spec_of(test_tc004_mode_command), "x.py", "test_y", "x.py::test_y"), "x.py::test_y")
        self.assertEqual((info.kinds, info.priority), ((Kind.NORMAL,), Priority.MEDIUM))     # defaults

    def test_on_a_unittest_method(self):
        class T(unittest.TestCase):
            @spec(id="TC-7", requirements=["SRS-2", "SRS-3"], extra={"rig": "A"})
            def test_y(self):
                pass
        self.assertEqual(spec_of(T("test_y").test_y), Spec(id="TC-7", requirements=("SRS-2", "SRS-3"),
                                                            extra={"rig": "A"}))

    def test_fields_of_the_attribute_block(self):
        @spec(id="TC-DEV-104", title="MODE_A", description="d", requirements=["SRS-101", "SRS-104"],
              level="HSI", technique=[Technique.EP, "TIMING"], kinds=[Kind.NORMAL],
              preconditions="DUT is OPERATIONAL", priority=Priority.HIGH, suite="DEV.Modes", version="1.1",
              history=[Change("1.0", "2026-10-02", "İlk sürüm"),
                       Change("1.1", "2026-11-15", "300 -> 200 ms", requirement="SRS-104 rev B")])
        def test_x():
            pass
        info = spec_of(test_x)
        self.assertIs(info.level, Level.HSI)
        self.assertEqual(info.technique, (Technique.EP, Technique.TIMING))
        self.assertEqual(info.preconditions, ("DUT is OPERATIONAL",))
        self.assertEqual(info.revisions(), {"SRS-104": "B"})
        d = info.as_dict()
        self.assertEqual((d["level"], d["kinds"], d["priority"]), ("HSI", ["NORMAL"], "HIGH"))
        self.assertEqual(d["history"][1], {"version": "1.1", "date": "2026-11-15", "text": "300 -> 200 ms",
                                           "requirement": "SRS-104 rev B"})
        self.assertNotIn("postconditions", d)                   # empty fields are left out
        with self.assertRaises(ValueError):
            spec(id="TC-1", level="XYZ")

    def test_validators_of_the_project(self):
        check = lambda s: None if len(s.description.split()) >= 8 else "description: at least 8 words"
        spec.validators.append(check)
        self.addCleanup(spec.validators.remove, check)
        with self.assertRaises(ValueError) as ctx:
            spec(id="TC-1", description="too short")
        self.assertIn("8 words", str(ctx.exception))
        spec(id="TC-2", description="this description is long enough to pass the check")


class ReportTests(unittest.TestCase):
    def test_report_json_and_requirements(self):
        report = RunReport(tempfile.mkdtemp(), bench="sim", run_name="run")
        folder = report.test_folder("tests/test_a.py::Cls::test_b[1]", name="test_b[1]", group="Cls")
        self.assertRegex(folder.name, r"^test_b_1__\d{6}$")
        self.assertRegex(folder.parent.name, r"^Cls_\d{6}$")                  # tests of a class together
        other = report.test_folder("tests/test_a.py::Cls::test_b[1]", name="test_b[1]", group="Cls")
        self.assertEqual(other.parent, folder.parent)
        self.assertNotEqual(other, folder)                                     # the same name again: _2
        self.assertRegex(report.test_folder("tests/test_a.py::test_c", name="A-TC001").name, r"^A-TC001_\d{6}$")
        report.add_test("tests/test_a.py::Cls::test_b[1]", "passed", 0.5, spec={"id": "TC-1", "requirements": ["SRS-1"],
                        "kinds": ["NORMAL"], "suite": "S", "history": [{"requirement": "SRS-1 rev A"}]},
                        trace=[{"kind": "send"}], folder=folder)
        report.add_test("tests/test_a.py::test_c", "failed", 0.1, spec={"id": "TC-2", "requirements": ["SRS-1"],
                        "kinds": ["ROBUSTNESS"], "suite": "S", "history": [{"requirement": "SRS-1 rev B"}]},
                        message="AssertionError: x")
        data = json.loads(report.write().read_text(encoding="utf-8"))
        self.assertEqual(data["run"]["summary"], {"passed": 1, "failed": 1, "skipped": 0, "error": 0})
        self.assertEqual([t["outcome"] for t in data["requirements"]["SRS-1"]], ["passed", "failed"])
        self.assertEqual(data["coverage"]["SRS-1"], {"NORMAL": 1, "ROBUSTNESS": 1, "tests": ["TC-1", "TC-2"],
                                                     "status": "COVERED"})
        lines = [json.loads(x) for x in report.results_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(x["tc_id"], x["verdict"]) for x in lines], [("TC-1", "PASS"), ("TC-2", "FAIL")])
        self.assertEqual(report.matrix_path.read_text(encoding="utf-8").splitlines(),
                         ["Gereksinim,Test durumları,Normal,Sağlamlık,Durum", "SRS-1,TC-1; TC-2,Y,Y,COVERED"])
        self.assertEqual(data["suites"]["S"], ["tests/test_a.py::Cls::test_b[1]", "tests/test_a.py::test_c"])
        self.assertNotIn("impact", data)                        # no requirement export
        self.assertEqual(json.loads((folder / "trace.json").read_text(encoding="utf-8")), [{"kind": "send"}])
        result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        self.assertEqual((result["tc_id"], result["requirements"], result["kinds"], result["verdict"]),
                         ("TC-1", ["SRS-1"], ["NORMAL"], "PASS"))
        with self.assertRaises(ValueError):
            report.add_test("x", "broken", 0)


    def test_impact_with_a_requirement_export(self):
        folder = Path(tempfile.mkdtemp())
        export = folder / "export.csv"
        export.write_text("id,revision\nSRS-1,B\nSRS-2,A\n", encoding="utf-8")
        report = RunReport(str(folder), run_name="run", revisions=read_revisions(str(export)))
        report.add_test("t1", "passed", 0, spec={"id": "TC-1", "requirements": ["SRS-1"],
                                                 "history": [{"requirement": "SRS-1 rev A"}]})
        report.add_test("t2", "passed", 0, spec={"id": "TC-2", "requirements": ["SRS-1"],
                                                 "history": [{"requirement": "SRS-1 rev B"}]})
        data = report.as_dict()
        self.assertEqual(data["impact"], [{"test": "t1", "requirement": "SRS-1", "test_revision": "A",
                                           "current_revision": "B"}])
        self.assertEqual(data["coverage"]["SRS-2"]["status"], "NOT_COVERED")     # in the export, no test
        self.assertEqual(data["run"]["not_covered"], 1)

    def test_steps_of_the_trace(self):
        records = [{"kind": "step", "no": 1, "title": "a", "requirements": ["SRS-2"]},
                   {"kind": "check", "step_no": 1, "what": "Mode", "result": "pass", "logic": "IS_EQUAL",
                    "expected": "2", "actual": "2"},
                   {"kind": "step_end", "no": 1, "result": "pass"},
                   {"kind": "check", "what": "manual: ok?", "result": "fail", "detail": "operator answered No"}]
        self.assertEqual(steps_of(records, ["SRS-1", "SRS-2"]), [
            {"title": "a", "requirements": ["SRS-2"], "passed": True,
             "checks": [{"what": "Mode", "passed": True, "logic": "IS_EQUAL", "expected": "2", "actual": "2"}]},
            {"title": "", "requirements": ["SRS-1", "SRS-2"], "passed": False,
             "checks": [{"what": "manual: ok?", "passed": False, "detail": "operator answered No"}]}])

    def test_baseline(self):
        info = collect_baseline(str(Path(__file__).parent), sut_id="DEV 1.0", empty="")
        self.assertEqual(info["sut_id"], "DEV 1.0")
        self.assertNotIn("empty", info)
        self.assertIn("python", info)


if __name__ == "__main__":
    unittest.main()
