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
addopts = -p asl_testing.pytest_plugin
"""

TOOL_ASL = """
[tool.asl]
station = "sim"
benches = ["benches.sim"]
"""


def write_project(folder: Path, extra: str = "") -> None:
    """pytest.ini + pyproject.toml [tool.asl] of a sample project (extra: more [tool.asl] lines)."""
    (folder / "pytest.ini").write_text(INI, encoding="utf-8")
    (folder / "pyproject.toml").write_text(TOOL_ASL + extra, encoding="utf-8")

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
        write_project(cls.dir)
        (cls.dir / "test_sample.py").write_text(textwrap.dedent(TESTS), encoding="utf-8")

    def run_pytest(self, *args) -> subprocess.CompletedProcess:
        env = dict(os.environ, PYTHONPATH=str(ROOT))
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
        self.assertRegex(Path(send["folder"]).name, r"^TC-1_\d{6}$")                # test case id + time
        traffic = (Path(send["folder"]) / "traffic.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual([line.split(",")[2] for line in traffic[1:]], ["TX"])       # only this test's packet
        self.assertEqual(json.loads((Path(send["folder"]) / "result.json").read_text(encoding="utf-8"))["outcome"],
                         "passed")
        self.assertRegex(Path(tests["test_without_spec"]["folder"]).name, r"^test_without_spec_\d{6}$")
        failed = tests["test_no_answer"]
        self.assertEqual(failed["outcome"], "failed")
        self.assertIn("no comut", failed["message"])
        self.assertEqual(failed["trace"][-1]["result"], "timeout")
        self.assertIn("hardware = true", tests["test_on_target"]["message"])
        self.assertEqual({r: [t["outcome"] for t in ts] for r, ts in data["requirements"].items()},
                         {"SRS-1": ["passed", "failed"], "SRS-2": ["passed"]})

    def test_select_by_requirement(self):
        self.assertIn("1 passed", self.run_pytest("-k", "SRS-2").stdout)
        self.assertIn("2 deselected", self.run_pytest("-m", "requirement").stdout)

    def test_unknown_station(self):
        result = self.run_pytest("--station=lab9", "-k", "test_send")
        self.assertIn("no station file or bench 'lab9'", result.stdout)
        self.assertIn("benches: sim", result.stdout)

    def test_removed_options_say_what_replaces_them(self):
        result = self.run_pytest("--bench=sim", "--no-station-check", "-k", "test_send")
        out = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--bench is removed: use --station=<name>", out)
        self.assertIn("--no-station-check is removed: use station_check = false", out)

    def test_removed_environment_variable_stops_the_run(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT), ASL_BENCH="lab1")
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", "test_send"],
                                cwd=self.dir, env=env, capture_output=True, text=True, timeout=60)
        self.assertIn("ASL_BENCH is no longer read: use ASL_STATION", result.stdout + result.stderr)

    def test_report_files_setting(self):
        folder = Path(tempfile.mkdtemp())
        write_project(folder, '\n[tool.asl.report]\nfolder = "out"\nfiles = ["json"]\n')
        (folder / "test_sample.py").write_text(textwrap.dedent(TESTS), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", "test_send"],
                       cwd=folder, env=env, capture_output=True, text=True, timeout=60)
        run = next((folder / "out").glob("*"))
        self.assertTrue((run / "report.json").exists())
        self.assertFalse((run / "report.html").exists())
        self.assertFalse((run / "traffic.csv").exists())


STANDARD_TESTS = '''
import pytest
from asl_testing import Kind, Level, Logic, Technique, check, measure, require, spec, step

DESCRIPTION = "This test case verifies that; Motor Mode is the commanded mode after the mode command."


@spec(description=DESCRIPTION, requirements=["SRS-101", "SRS-102"], level=Level.HSI, technique=Technique.EP,
      preconditions=["DUT is OPERATIONAL"])
def test_tc001_mode_command(comm):
    with step("Mod 2", requirements=["SRS-101"]):
        check(what="Motor Mode", expected=2, actual=1)
        check(what="Motor Speed", expected=0, actual=0)
    with step(requirements=["SRS-102"]):
        check(what="Supply Voltage", expected=28.0, actual=28.2, logic=Logic.IS_APPROX_EQUAL, tolerance=0.5)


@spec(description=DESCRIPTION, requirements=["SRS-101"], level="HSI", technique=["BVA"], kinds=[Kind.ROBUSTNESS],
      preconditions=["DUT is OPERATIONAL"])
@pytest.mark.parametrize("mode", [0, 3])
def test_tc002_mode_out_of_range(mode):
    with step(requirements=["SRS-101"]):
        check(what=f"Motor Mode for mode={mode}", expected=[1, 2], actual=mode, logic=Logic.IS_NOT_IN_LIST)


@spec(description=DESCRIPTION, requirements=["SRS-102"], level="HSI", technique="EP",
      preconditions=["DUT is OPERATIONAL"])
def test_tc003_needs_operational():
    with step(requirements=["SRS-102"]):
        measure(what="Supply Voltage", value=28.1, low=27, high=29, unit="V")
        require(what="DUT State", expected="OPERATIONAL", actual="OFF")
'''

BAD_TESTS = '''
from asl_testing import spec


def test_tc001_no_spec():
    pass


@spec(description="This test case verifies that; a thing happens when another thing is done.",
      requirements=["SRS-999"], level="HSI", technique="EP", preconditions=["x"])
def test_without_number():
    pass


@spec(description="This test case verifies that; a thing happens when another thing is done.",
      requirements=["SRS-101"], level="HSI", technique="EP", preconditions=["x"])
def test_tc001_again():
    pass
'''


DESCRIPTION_START = "This test case verifies that; "


class StandardTests(unittest.TestCase):
    """Checks, steps, the reports of the standard and strict mode, through pytest."""

    def project(self, tests: str) -> Path:
        folder = Path(tempfile.mkdtemp())
        write_project(folder, 'strict = true\nrequirements = "export.csv"\n')
        (folder / "test_dev_modes.py").write_text(textwrap.dedent(tests), encoding="utf-8")
        (folder / "export.csv").write_text("id,revision\nSRS-101,A\nSRS-102,A\nSRS-103,A\n", encoding="utf-8")
        return folder

    def run_in(self, folder: Path, *args) -> subprocess.CompletedProcess:
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
                              cwd=folder, env=env, capture_output=True, text=True, timeout=60)

    def test_checks_and_reports(self):
        folder = self.project(STANDARD_TESTS)
        result = self.run_in(folder, "--junitxml=junit.xml")
        self.assertIn("2 failed, 2 passed", result.stdout, result.stdout + result.stderr)
        self.assertIn("DEV_MODES-TC001: 1 check FAILED\n  [Mod 2] Motor Mode: expected=2 (IS_EQUAL) actual=1",
                      result.stdout)
        self.assertIn("requirements: 1 COVERED, 1 NORMAL_ONLY, 1 NOT_COVERED", result.stdout)
        run = sorted((folder / "results").glob("*"))[-1]
        lines = [json.loads(x) for x in (run / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        first = lines[0]
        self.assertEqual((first["tc_id"], first["verdict"], first["requirements"], first["level"]),
                         ("DEV_MODES-TC001", "FAIL", "SRS-101, SRS-102", "HSI"))
        self.assertEqual([(s["title"], s["requirements"], s["passed"], len(s["checks"])) for s in first["steps"]],
                         [("Mod 2", ["SRS-101"], False, 2), ("", ["SRS-102"], True, 1)])
        self.assertEqual(first["steps"][1]["checks"][0]["logic"], "IS_APPROX_EQUAL(tol=0.5)")
        self.assertEqual([x["tc_id"] for x in lines[1:3]], ["DEV_MODES-TC002", "DEV_MODES-TC002"])
        self.assertEqual((lines[3]["tc_id"], lines[3]["verdict"]), ("DEV_MODES-TC003", "ERROR"))   # require
        self.assertIn("precondition not met: DUT State", lines[3]["message"])
        self.assertEqual([c["what"] for c in lines[3]["steps"][0]["checks"]], ["Supply Voltage [V]", "DUT State"])
        result_json = json.loads(next(run.glob("DEV_MODES-TC001_*/result.json")).read_text(encoding="utf-8"))
        self.assertEqual((result_json["description"][:30], result_json["requirements"], result_json["level"],
                          result_json["priority"], result_json["verdict"], len(result_json["steps"])),
                         (DESCRIPTION_START, ["SRS-101", "SRS-102"], "HSI", "MEDIUM", "FAIL", 2))
        self.assertEqual((run / "trace_matrix.csv").read_text(encoding="utf-8").splitlines(), [
            "Gereksinim,Test durumları,Normal,Sağlamlık,Durum",
            "SRS-101,DEV_MODES-TC001; DEV_MODES-TC002,Y,Y,COVERED",
            "SRS-102,DEV_MODES-TC001; DEV_MODES-TC003,Y,N,NORMAL_ONLY",
            "SRS-103,,N,N,NOT_COVERED"])
        data = json.loads((run / "report.json").read_text(encoding="utf-8"))
        baseline = data["run"]["baseline"]
        self.assertEqual((baseline["bench"], baseline["strict"]), ("sim", True))
        self.assertEqual(len(baseline["requirements_export_sha256"]), 64)
        self.assertIn("[EXPECTED] Motor Mode is equal to 2   FAILED (actual: 1)  [SRS-101]",
                      (run / "test.log").read_text(encoding="utf-8"))
        junit = (folder / "junit.xml").read_text(encoding="utf-8")
        self.assertIn('name="tc_id" value="DEV_MODES-TC001"', junit)
        self.assertIn('name="steps"', junit)

    def test_strict_collection(self):
        folder = self.project(BAD_TESTS)
        result = self.run_in(folder)
        out = result.stdout + result.stderr
        self.assertIn("asl strict: 4 problem(s)", out)
        for text in ("test_tc001_no_spec: no @spec", "test_without_number: name is not test_tcNNN",
                     "test_without_number: requirements not in the export: ['SRS-999']",
                     "test_tc001_again: test case id DEV_MODES-TC001 repeated"):
            self.assertIn(text, out)


if __name__ == "__main__":
    unittest.main()
