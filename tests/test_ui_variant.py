"""The Variant field of asl-ui: the variants of the project, the choice in the station file, the tests each variant
skips, the variant of a run, and a new project with variants."""

__author__ = "İsmail Baysal"

import json
import os
import subprocess
import sys
import time
import unittest

from asl_testing.ui import scaffold
from asl_testing.ui.project import Project
from asl_testing.ui.runs import split_station
from asl_testing.ui.server import App
from tests.test_ui_server import REPO, Api

EXAMPLE = "projects/variant_example"


class VariantFieldTests(Api, unittest.TestCase):
    def setUp(self):
        self.start_server()
        self.example = self.root / EXAMPLE
        self.post("/api/project/open", {"root": str(self.example)})
        self.sim_a = self.example / "stations" / "sim_a.toml"

    def tearDown(self):
        self.stop_server()

    def tool(self, module, *args, request):
        """A tool of asl-ui on the changed copy of the example (its package is projects, like the one of this repo)."""
        done = subprocess.run([sys.executable, "-m", f"asl_testing.ui.{module}", *args], input=json.dumps(request),
                              capture_output=True, text=True, timeout=60, cwd=self.root,
                              env={**os.environ, "PYTHONPATH": os.pathsep.join([str(self.root), str(REPO)])})
        return json.loads(done.stdout.strip().splitlines()[-1])

    def test_variants_and_tests_they_skip(self):
        found = self.get("/api/variants")
        self.assertEqual([(v["name"], v["channels"], v["error"]) for v in found["variants"]],
                         [("A", ["rs422.p1"], ""), ("B", ["ethernet.p1"], ""), ("C", ["rs422.p1"], "")])
        runs_on = {t["name"]: t.get("runs_on") for t in self.get("/api/tests")["tests"]}
        self.assertIsNone(runs_on["test_boot_time"])                    # no @variant: everywhere
        self.assertEqual(runs_on["test_serial_number"], ["A", "C"])     # has="status.serial"
        self.assertEqual(runs_on["test_voltage"], ["B"])                # has="health" on the class

    def test_rules_by_variant(self):
        rules = self.example / "rules.py"
        text = rules.read_text(encoding="utf-8")
        rules.write_text(text.replace('return [InList(', 'return [Range("status", "serial", 1, 999), InList('), encoding="utf-8")
        found = self.tool("ruleinfo", str(self.example), request={"signals": ["health.voltage"]})     # of a test's @rules
        self.assertEqual(found["error"], "")
        self.assertEqual([r["signal"] for r in found["common"]], ["status.serial", "status.mode"])
        own = {name: ([r["condition"] for r in v["rules"]], v["absent"]) for name, v in found["variants"].items()}
        self.assertEqual(own, {"A": ([], ["health.voltage"]),
                               "B": (["20 <= health.voltage <= 32"], ["status.serial"]),
                               "C": ([], ["health.voltage"])})

    def test_rules_of_the_page(self):
        self.get("/api/tests")
        found = self.get("/api/rules")
        self.assertEqual([r["condition"] for r in found["variants"]["B"]["rules"]], ["20 <= health.voltage <= 32"])
        self.assertEqual(found["variants"]["A"]["rules"], [])

    def test_choice_goes_into_the_station_file(self):
        before = self.sim_a.read_text(encoding="utf-8")
        self.assertEqual(self.get("/api/stations/sim_a")["variant"], "A")
        self.assertEqual(self.post("/api/stations/sim_a/variant", {"variant": "C"})["problems"], [])
        self.assertEqual(self.sim_a.read_text(encoding="utf-8"), before.replace('variant = "A"', 'variant = "C"'))
        # B talks on another line: written, and the check says what the desk lacks
        problems = self.post("/api/stations/sim_a/variant", {"variant": "B"})["problems"]
        self.assertEqual(problems, ['variant "B" needs a line in [interfaces] for: ethernet.p1'])
        self.assertEqual(self.get("/api/stations/sim_a")["variant"], "B")
        self.assertEqual(self.error("/api/stations/sim_a/variant", {"variant": "X"}), 400)
        self.assertEqual(self.get("/api/stations/sim_a")["variant"], "B")

    def test_a_station_without_the_line_gets_it_before_the_sections(self):
        self.sim_a.write_text(self.sim_a.read_text(encoding="utf-8").replace('variant = "A"\n', ""), encoding="utf-8")
        self.assertIn("no variant", self.post("/api/stations/sim_a/validate")["problems"][0])
        self.assertEqual(self.post("/api/stations/sim_a/variant", {"variant": "A"})["problems"], [])
        text = self.sim_a.read_text(encoding="utf-8")
        self.assertLess(text.index('variant = "A"'), text.index("[interfaces]"))

    def test_run_says_its_variant_and_locks_the_field(self):
        self.post("/api/bench/open", {"station": "sim_b"})
        try:
            self.assertEqual(self.error("/api/stations/sim_a/variant", {"variant": "C"}), 409)
        finally:
            self.post("/api/bench/close")
        deadline = time.monotonic() + 30
        while not (runs := self.get("/api/runs")["runs"]) or not runs[0]["ended"]:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.1)
        self.assertEqual((runs[0]["station"], runs[0]["variant"]), ("sim_b", "B"))

    def test_a_broken_variant_shows_its_error_the_others_stay(self):
        messages = self.example / "icd" / "variant_b" / "__init__.py"
        messages.write_text("raise RuntimeError('half written')\n", encoding="utf-8")
        a, b, c = self.tool("variantinfo", "--root", str(self.example), request={"has": ["health"]})["variants"]
        self.assertEqual((a["error"], a["has"], c["error"]), ("", {"health": False}, ""))
        self.assertIn("half written", b["error"])
        self.assertEqual(b["has"], {"health": None})                    # not known: the tests are not dimmed


class NoVariantTests(Api, unittest.TestCase):
    def test_project_without_variants(self):
        self.start_server()
        try:
            self.assertEqual(self.get("/api/variants")["variants"], [])
            self.assertEqual(self.get("/api/stations/sim")["variant"], "")
            self.assertEqual(self.error("/api/stations/sim/variant", {"variant": "A"}), 400)
        finally:
            self.stop_server()

    def test_split_station(self):
        self.assertEqual(split_station("sim_b (variant B)"), ("sim_b", "B"))
        self.assertEqual(split_station("sim"), ("sim", ""))


class NewProjectTests(unittest.TestCase):
    """asl-ui new --variant A --variant B: the example test passes on the station of every variant."""

    def make(self, **options):
        import shutil
        import tempfile
        from pathlib import Path
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        scaffold.create(tmp / "p", "p", scaffold.default_channels(), variants=["A", "B"], **options)
        return tmp / "p"

    def test_runs_on_every_variant(self):
        root = self.make()
        self.assertFalse((root / "stations" / "sim.toml").exists())
        for name in ("a", "b"):
            done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root,
                                  capture_output=True, text=True, timeout=120,
                                  env={**os.environ, "PYTHONPATH": str(REPO),
                                       "ASL_STATION": str(root / "stations" / f"sim_{name}.toml")})
            self.assertIn("1 passed", done.stdout, done.stdout + done.stderr)
        app = App(Project(root), "")
        self.assertEqual([v["name"] for v in app.variants()["variants"]], ["A", "B"])
        self.assertTrue(app.check("sim_b")["items"][0]["ok"])

    def test_without_example(self):
        app = App(Project(self.make(example=False)), "")
        self.assertEqual([v["error"] for v in app.variants()["variants"]], ["", ""])
        self.assertTrue(app.check("sim_a")["items"][0]["ok"])

    def test_bad_names(self):
        for names in (["A", "a"], ["A-1"], [""]):
            with self.assertRaises(scaffold.ScaffoldError):
                scaffold.render("p", scaffold.default_channels(), variants=names)

    def test_link_finds_the_table(self):
        root = self.make()
        self.assertEqual(scaffold.candidates(root)["variants"], ["lib.project.variants:VARIANTS"])


if __name__ == "__main__":
    unittest.main()
