"""asl-ui on a v2.3 project: the server API (stations, tests, runs from traffic.csv, station editing), one interface
per project, asl-ui init. The project is a copy of projects/example_project with its station files."""

__author__ = "İsmail Baysal"

import importlib.util
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from asl_testing.ui import instance, launcher
from asl_testing.ui.server import main as server_main, serve

REPO = Path(__file__).resolve().parents[1]

PYPROJECT = '''[tool.asl]
channels = "projects.example_project.channels:MyChannels"
projects = ["projects.example_project.header:ProjectBase"]
rules = "projects.example_project.rules:project_rules"
station = "sim"
'''

PYTEST_INI = '''[pytest]
testpaths = projects/example_project/tests
addopts = -p asl_testing.testing.pytest_plugin
'''

SPEC_TEST = '''from asl_testing import precondition
from asl_testing.testing.spec import spec
from asl_testing.testing.verify import verify_equal


@spec(id="TC-900", requirements=["SRS-900"], description="Spec on a test")
@precondition("operational")            # the device is powered and talks: traffic inside the test
def test_with_spec(bench):
    bench.dut.request("IBIT", timeout=1.0)
    verify_equal(1, 1, "one")


def test_fails(bench):
    verify_equal(1, 2, "two")
'''


def make_project(root: Path) -> None:
    """A small project: the example project, its stations, [tool.asl] and pytest.ini."""
    ignore = shutil.ignore_patterns("__pycache__", "logs")
    shutil.copytree(REPO / "projects", root / "projects", ignore=ignore)
    shutil.copytree(REPO / "stations", root / "stations", ignore=ignore)
    (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (root / "pytest.ini").write_text(PYTEST_INI, encoding="utf-8")
    (root / "projects" / "example_project" / "tests" / "test_ui_spec.py").write_text(SPEC_TEST, encoding="utf-8")


class Api:
    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=120) as res:
            body = res.read()
            return json.loads(body) if res.headers.get_content_type() == "application/json" else body

    def post(self, path, data=None, header=True):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(data or {}).encode(),
                                     headers={"Content-Type": "application/json", **({"X-ASL": "1"} if header else {})},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=120) as res:
            return json.loads(res.read())

    def error(self, path, data=None):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.post(path, data)
        return caught.exception.code

    def start_server(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "project"
        make_project(self.root)
        self._saved = {k: os.environ.pop(k, None) for k in ("ASL_STATION", "ASL_STATIONS", "ASL_LOG_DIR")}
        self.server = serve(str(self.root), port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        for k, v in self._saved.items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)


class UiTests(Api, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_server(cls)

    @classmethod
    def tearDownClass(cls):
        cls.stop_server(cls)

    def wait_idle(self, timeout=90):
        end = time.time() + timeout
        while time.time() < end:
            status = self.get("/api/status")
            if not status["busy"]:
                return status
            time.sleep(0.2)
        self.fail("run did not end")

    def test_project_and_stations(self):
        info = self.get("/api/project")
        self.assertTrue(info["configured"])
        self.assertEqual(info["default_station"], "sim")
        self.assertTrue(info["results"].endswith(os.path.join("logs", "runs")))
        stations = {s["name"]: s for s in self.get("/api/stations")["stations"]}
        self.assertEqual(sorted(stations), ["lab1", "sim"])
        self.assertEqual(stations["sim"]["lines"]["rs422.p0"]["via"], "sim")
        self.assertEqual(stations["sim"]["nodes"], {"device": "projects.example_project.nodes:DeviceNode"})
        self.assertEqual(stations["sim"]["dut"], "projects.example_project.dut:MyDut")
        self.assertEqual(stations["sim"]["power_outputs"]["1"]["voltage"], 28.0)

    def test_tests_with_their_properties(self):
        before = sorted(p.name for p in self.root.iterdir())
        found = self.get("/api/tests?refresh=1")
        after = sorted(p.name for p in self.root.iterdir())
        self.assertEqual(before, after, "collecting must not create files in the project")
        tests = {t["name"]: t for t in found["tests"]}
        spec = tests["test_with_spec"]
        self.assertEqual((spec["tc_id"], spec["spec"]["requirements"]), ("TC-900", ["SRS-900"]))
        self.assertEqual(spec["spec_own"]["id"], "TC-900")
        self.assertEqual(tests["test_ibit_and_back"]["precondition"], "operational")
        unit = next(t for t in found["tests"] if t["file"].endswith("test_example_unittest.py"))
        self.assertEqual(unit["dotted"].rsplit(".", 1)[-1], unit["name"])          # module.Class.method
        self.assertIn("operational", found["conditions"]["preconditions"])
        self.assertIn("powerup", [e["name"] for e in found["conditions"]["events"]])
        with_rules = next(t for t in found["tests"] if t["rules"])
        self.assertEqual(with_rules["rule_info"][0]["key"], "timing/notreceived")
        self.assertIn("comut is not received", with_rules["rule_info"][0]["condition"])

    def test_rules_of_the_project(self):
        found = self.get("/api/rules")
        self.assertEqual(found["error"], "")
        self.assertIn("integrity/crc", [r["key"] for r in found["defaults"]])
        common = found["common"][0]
        self.assertEqual((common["key"], common["kind"], common["severity"]), ("content/to_the_test_side", "@rule", "warn"))
        self.assertIn("addressed to the test side", common["condition"])

    def test_source_stays_in_the_project(self):
        self.assertIn("TC-900", self.get("/api/source?path=projects/example_project/tests/test_ui_spec.py")["text"])
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/api/source?path=../../etc/passwd")
        self.assertEqual(cm.exception.code, 404)

    def test_post_needs_the_header(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post("/api/run", {}, header=False)
        self.assertEqual(cm.exception.code, 403)

    def test_station_check(self):
        self.assertEqual(self.post("/api/stations/sim/check")["code"], 0)
        self.assertEqual(self.error("/api/stations/sim/apply"), 400)                # v2.3: the adapters do it

    def test_page(self):
        self.assertIn(b"<html", self.get("/").lower())

    def test_run_from_traffic_csv(self):
        self.get("/api/tests")                                                    # node ids for the events
        started = self.post("/api/run", {"station": "sim",
                                         "tests": ["projects/example_project/tests/test_ui_spec.py"]})
        self.assertIn("projects/example_project/tests/test_ui_spec.py", started["argv"])
        self.assertEqual(self.error("/api/run", {"station": "sim"}), 409)        # one owner of the hardware
        status = self.wait_idle()
        self.assertEqual(status["returncode"], 1, status["output"])              # test_fails
        run = self.get("/api/runs")["runs"][0]
        self.assertEqual(run["station"], "sim")
        self.assertEqual(status["run"], run["id"])
        self.assertFalse(run["running"])
        self.assertEqual(run["summary"], {"PASSED": 1, "FAILED": 1})
        live = self.get(f"/api/runs/{run['id']}/live?offset=0")
        kinds = [e["type"] for e in live["lines"]]
        self.assertEqual((kinds[0], kinds[-1]), ("run_start", "run_end"))
        self.assertEqual(live["lines"][0]["total"], 2)
        ends = {e["tc_id"]: e["outcome"] for e in live["lines"] if e["type"] == "test_end"}
        self.assertEqual(ends, {"TC-900": "passed", "test_fails": "failed"})
        self.assertEqual(self.get(f"/api/runs/{run['id']}/live?offset={live['offset']}")["lines"], [])
        traffic = self.get(f"/api/runs/{run['id']}/traffic?offset=0")["lines"]
        self.assertTrue(all(row[2] in ("RX", "TX") for row in traffic))
        self.assertTrue(all(len(row) == 9 for row in traffic))          # + the test the row fell in
        self.assertTrue(any(row[8].endswith("test_with_spec") for row in traffic))
        named = [row for row in traffic if row[4]][:1]
        if named:
            decoded = self.post("/api/decode", {"rows": [{"message": named[0][4], "data": named[0][7]},
                                                         {"message": "no_such", "data": ""}]})["rows"]
            self.assertEqual(decoded[0]["message"], named[0][4])
            self.assertIn("fields", decoded[0])
            self.assertIn("no class", decoded[1]["error"])
            self.assertTrue(decoded[1]["missing_class"])
        m = self.post("/api/measure", {"run": run["id"], "signals": [], "points": 10})
        self.assertTrue(m["streams"])
        stream = m["streams"][0]
        path = next(f["path"] for f in stream["fields"] if f["plot"])
        m = self.post("/api/measure", {"run": run["id"], "signals": [[stream["id"], path]], "points": 10})
        values = m["series"][f"{stream['id']}|{path}"]
        self.assertEqual(len(values), 10)
        self.assertIsNotNone(values[-1])                    # the grid ends on the last packet
        report = self.get(f"/api/runs/{run['id']}/report")
        self.assertEqual({t["result"] for t in report["tests"]}, {"PASSED", "FAILED"})
        with_spec = next(t for t in report["tests"] if t["name"].endswith("test_with_spec"))
        self.assertGreaterEqual(with_spec["duration_s"], 0)
        self.assertGreater(with_spec["rx"] + with_spec["tx"], 0)                    # packets inside the test
        self.assertEqual(with_spec["spec"]["requirements"], "SRS-900")
        self.assertIn(b"RUN_BEGIN", self.get(f"/api/runs/{run['id']}/file/traffic.csv"))
        with self.assertRaises(urllib.error.HTTPError):
            self.get(f"/api/runs/{run['id']}/file/..%2F..%2Fpyproject.toml")
        # Report → Rapor oluştur: asl-report for that run, then Raporu aç serves its report.html
        listed = next(r for r in self.get("/api/runs")["runs"] if r["id"] == run["id"])
        if listed["has_results"]:
            made = self.post(f"/api/runs/{run['id']}/make_report")
            self.assertTrue(made["report"], made)
            self.assertIn("report.html", made["files"])
            self.assertTrue(next(r for r in self.get("/api/runs")["runs"] if r["id"] == run["id"])["has_report"])
            self.assertIn(b"<html", self.get(f"/api/runs/{run['id']}/file/report.html").lower())

    def test_help_guides(self):
        """Yardım → Arayüz kılavuzu / Kod kılavuzu open docs/kilavuz/*.html; anything else is 404."""
        self.assertIn(b"<html", self.get("/api/docs/arayuz_kilavuzu").lower())
        for bad in ("nope", "..%2Fpyproject"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(f"/api/docs/{bad}")
            self.assertEqual(caught.exception.code, 404)


@unittest.skipUnless(importlib.util.find_spec("tomlkit"), "tomlkit is not installed")
class InteractiveBenchTests(Api, unittest.TestCase):
    """The page's own bench: a Bench in a process of its own, one owner of the hardware."""

    def setUp(self):
        self.start_server()

    def tearDown(self):
        try:
            self.post("/api/bench/close")
        finally:
            self.stop_server()

    def test_open_drive_close(self):
        self.assertFalse(self.get("/api/bench")["open"])
        self.assertEqual(self.error("/api/bench/cmd", {"cmd": "status"}), 400)              # not open
        opened = self.post("/api/bench/open", {"station": "sim"})
        self.assertTrue(opened["open"])
        status = self.get("/api/status")
        self.assertEqual((status["owner"], status["run"]), ("bench", opened["run"]))
        self.assertEqual(self.error("/api/bench/open", {"station": "sim"}), 409)
        self.assertEqual(self.post("/api/bench/cmd", {"cmd": "power", "on": True}), {"is_on": True})
        end = time.time() + 5
        while time.time() < end and self.get("/api/bench")["bench"]["dut"]["state"] != "OPERATIONAL":
            time.sleep(0.1)
        self.post("/api/bench/cmd", {"cmd": "dut_request", "state": "IBIT", "timeout": 1.0})
        bench = self.get("/api/bench")["bench"]
        self.assertIn(bench["dut"]["state"], ("IBIT", "OPERATIONAL"))
        self.assertIn("IBIT", bench["dut"]["requests"])
        self.assertEqual([n["name"] for n in bench["nodes"]], ["device"])
        self.assertIn("content/to_the_test_side", [r["key"] for r in bench["rules"]])     # [tool.asl] rules
        self.assertIn("comut", [c["name"] for c in bench["classes"]])
        key = self.post("/api/bench/cmd", {"cmd": "create", "class": "comut", "args": [1, 2, 0x33],
                                           "period": 0.05})["key"]
        self.post("/api/bench/cmd", {"cmd": "set", "key": key, "fields": {"comut[0]": 7}})
        self.assertEqual(self.post("/api/bench/cmd", {"cmd": "send", "key": key}), {"sent": True})
        self.post("/api/bench/cmd", {"cmd": "start", "key": key})
        time.sleep(0.3)
        row = next(m for m in self.get("/api/bench")["bench"]["messages"] if m["key"] == key)
        self.assertTrue(row["running"])
        self.assertEqual(next(f["value"] for f in row["fields"] if f["path"] == "comut[0]"), 7)
        self.post("/api/bench/cmd", {"cmd": "node_set", "name": "device", "attr": "scenario", "value": "silent"})
        self.post("/api/bench/cmd", {"cmd": "remove", "key": key})
        self.assertFalse(self.post("/api/bench/close")["open"])
        traffic = self.get(f"/api/runs/{opened['run']}/traffic?offset=0")["lines"]
        sent = [r for r in traffic if r[2] == "TX" and r[5] == "0x3300000002"]
        self.assertGreaterEqual(len(sent), 2)                                               # send + periodic
        self.assertEqual(self.get("/api/status")["owner"], "idle")

    def test_send_raw_and_why_a_send_failed(self):
        """Trace → send(): a row's bytes are sent again from the open bench; a failed send says why."""
        opened = self.post("/api/bench/open", {"station": "sim"})
        raw = "01 00 00 00 02 00 00 00 33 00 00 00 00 00 00 00"
        got = self.post("/api/bench/cmd", {"cmd": "send_raw", "class": "comut", "data": raw})
        self.assertTrue(got["sent"])
        self.assertEqual(self.error("/api/bench/cmd", {"cmd": "send_raw", "class": "nope", "data": raw}), 400)
        self.post("/api/bench/close")
        traffic = self.get(f"/api/runs/{opened['run']}/traffic?offset=0")["lines"]
        self.assertTrue(any(r[2] == "TX" and r[5] == "0x3300000002" for r in traffic))

    def test_link_and_services_from_the_page(self):
        """Bench → kanal Kes / Bağlan and servis Kapat / Aç work on the open bench (no more "open the bench" notes)."""
        opened = self.post("/api/bench/open", {"station": "sim"})
        bench = self.get("/api/bench")["bench"]
        channel = bench["channels"][0]["channel"]
        self.assertTrue(all(c["connected"] for c in bench["channels"]))
        self.assertEqual([s["name"] for s in bench["services"]], ["CommLogger", "ErrorLog", "MonitorService"])
        key = self.post("/api/bench/cmd", {"cmd": "create", "class": "comut", "args": [1, 2, 0x33],
                                           "period": 0.05})["key"]
        self.post("/api/bench/cmd", {"cmd": "start", "key": key})
        self.assertEqual(self.post("/api/bench/cmd", {"cmd": "link", "channel": channel, "connect": False}),
                         {"connected": False})
        bench = self.get("/api/bench")["bench"]
        self.assertFalse(next(c for c in bench["channels"] if c["channel"] == channel)["connected"])
        self.assertFalse(next(m for m in bench["messages"] if m["key"] == key)["running"])      # paused with it
        self.assertEqual(self.post("/api/bench/cmd", {"cmd": "link", "channel": channel, "connect": True}),
                         {"connected": True})
        self.assertTrue(next(m for m in self.get("/api/bench")["bench"]["messages"] if m["key"] == key)["running"])
        self.assertEqual(self.error("/api/bench/cmd", {"cmd": "link", "channel": "nope", "connect": False}), 400)
        self.assertEqual(self.post("/api/bench/cmd", {"cmd": "service", "name": "MonitorService", "on": False}),
                         {"on": False})
        self.assertFalse(next(s for s in self.get("/api/bench")["bench"]["services"]
                              if s["name"] == "MonitorService")["on"])
        self.post("/api/bench/cmd", {"cmd": "service", "name": "CommLogger", "on": False})
        self.post("/api/bench/cmd", {"cmd": "service", "name": "CommLogger", "on": True})
        self.post("/api/bench/close")
        csv_text = self.get(f"/api/runs/{opened['run']}/file/traffic.csv").decode()
        for kind in ("ADAPTER_DOWN", "ADAPTER_UP", "SERVICE_OFF", "SERVICE_ON"):
            self.assertIn(f",{kind},", csv_text)

    def test_rule_suspend_and_allow_from_the_page(self):
        """Rules → suspended / allow on the open bench: the RuleEngine state changes, the page sees it, close ends it."""
        opened = self.post("/api/bench/open", {"station": "sim"})
        key = "integrity/crc"
        state = self.post("/api/bench/cmd", {"cmd": "rule_state", "key": key, "suspended": True})
        self.assertEqual(state["rule_state"], {"suspended": [key], "allowed": []})
        state = self.post("/api/bench/cmd", {"cmd": "rule_state", "key": key, "allowed": True})
        self.assertEqual(state["rule_state"], {"suspended": [key], "allowed": [key]})
        self.assertEqual(self.get("/api/bench")["bench"]["rule_state"]["allowed"], [key])
        state = self.post("/api/bench/cmd", {"cmd": "rule_state", "key": key, "suspended": False, "allowed": False})
        self.assertEqual(state["rule_state"], {"suspended": [], "allowed": []})
        self.post("/api/bench/close")
        csv_text = self.get(f"/api/runs/{opened['run']}/file/traffic.csv").decode()
        for kind in ("RULE_SUSPENDED", "RULE_RESUMED", "RULE_ALLOWED", "RULE_DISALLOWED"):
            self.assertIn(f",{kind},", csv_text)

    def test_station_fields_save_and_import(self):
        """The right panel's fields save into the station file (locked while the bench is open); İçe aktar writes
        a station file into stations/ after the check, never over an existing one."""
        data = self.get("/api/stations/sim/file")["data"]
        data["power"]["output"]["1"]["voltage"] = 24.5
        self.post("/api/bench/open", {"station": "sim"})
        self.assertEqual(self.error("/api/stations/sim/save", {"data": data}), 409)
        self.post("/api/bench/close")
        self.assertTrue(self.post("/api/stations/sim/save", {"data": data})["saved"])
        self.assertIn("voltage = 24.5", (self.root / "stations" / "sim.toml").read_text(encoding="utf-8"))
        text = (self.root / "stations" / "sim.toml").read_text(encoding="utf-8")
        made = self.post("/api/stations/import", {"name": "brought", "text": text})
        self.assertTrue(made["saved"], made)
        self.assertTrue((self.root / "stations" / "brought.toml").is_file())
        self.assertEqual(self.error("/api/stations/import", {"name": "brought", "text": text}), 400)
        self.assertEqual(self.error("/api/stations/import", {"name": "bad", "text": "[interfaces"}), 400)
        self.assertFalse((self.root / "stations" / "bad.toml").exists())

    def wait_run(self, timeout=120):
        end = time.time() + timeout
        while time.time() < end and self.get("/api/bench")["testing"]:
            time.sleep(0.2)
        return self.get("/api/status")

    def test_run_inside_the_bench(self):
        """Run while the bench is open: pytest inside it, the page's periodic goes on, the bench stays open."""
        opened = self.post("/api/bench/open", {"station": "sim"})
        key = self.post("/api/bench/cmd", {"cmd": "create", "class": "comut", "args": [1, 2, 0x34], "period": 0.05})["key"]
        self.post("/api/bench/cmd", {"cmd": "start", "key": key})
        self.get("/api/tests")
        file = "projects/example_project/tests/test_example_pytest.py"
        started = self.post("/api/run", {"tests": [file]})
        self.assertTrue(started["in_bench"])
        self.assertEqual(started["run"], opened["run"])
        self.assertEqual(self.error("/api/bench/cmd", {"cmd": "stop", "key": key}), 400)    # locked while it runs
        status = self.wait_run()
        self.assertEqual((status["owner"], status["returncode"]), ("bench", 0))
        self.assertIn("passed", status["output"][-1])
        for name in ("projects/example_project/tests/test_example_unittest.py", file):     # BenchTestCase, again
            self.post("/api/run", {"tests": [name]})
            self.assertEqual(self.wait_run()["returncode"], 0, name)
        row = next(m for m in self.get("/api/bench")["bench"]["messages"] if m["key"] == key)
        self.assertTrue(row["running"])                                                    # the page's periodic
        live = self.get(f"/api/runs/{opened['run']}/live?offset=0")["lines"]
        starts = [e for e in live if e["type"] == "run_start" and e.get("in_bench")]
        self.assertEqual(len(starts), 3)
        self.assertEqual(starts[0]["total"], 9)
        self.assertTrue(any(e["type"] == "test_end" and e["outcome"] == "passed" for e in live))
        self.post("/api/run", {"tests": ["projects/example_project/tests"]})
        self.assertTrue(self.post("/api/run/stop")["in_bench"])
        self.assertEqual(self.wait_run()["returncode"], 2)                                 # stopped after a test
        self.assertTrue(self.get("/api/bench")["open"])


class DecoratorEditTests(Api, unittest.TestCase):
    """@spec / @precondition / @after_event / @rules rewritten in the source: diff first, then written with a backup."""

    def setUp(self):
        self.start_server()
        self.file = "projects/example_project/tests/test_ui_spec.py"

    def tearDown(self):
        self.stop_server()

    def test_read_plan_write(self):
        q = f"/api/source/decorators?path={self.file}&func=test_with_spec"
        found = self.get(q)
        self.assertEqual(found["spec"]["id"], "TC-900")
        self.assertEqual(found["precondition"], "operational")
        changes = {"spec": {"id": "TC-901", "requirements": ["SRS-900", "SRS-901"], "description": "Changed"},
                   "precondition": "", "rules": ["NotReceived(X)"]}
        plan = self.post("/api/source/decorators", {"path": self.file, "func": "test_with_spec", "changes": changes})
        self.assertIn('+@spec(id="TC-901", requirements=["SRS-900", "SRS-901"], description="Changed")', plan["diff"])
        self.assertIn('-@precondition("operational")', plan["diff"])
        self.assertIn("+from asl_testing import rules", plan["diff"])
        self.assertEqual(plan["unknown_names"], ["NotReceived", "X"])
        before = (self.root / self.file).read_text(encoding="utf-8")
        self.assertIn('@spec(id="TC-900"', before)                                         # dry run: unchanged
        self.assertEqual(self.error("/api/source/decorators", {"path": self.file, "func": "test_with_spec",
                                                               "changes": changes, "sha": "0" * 64,
                                                               "dry_run": False}), 400)  # stale file
        changes["rules"] = []
        written = self.post("/api/source/decorators", {"path": self.file, "func": "test_with_spec", "changes": changes,
                                                       "sha": found["sha"], "dry_run": False})
        self.assertTrue(written["written"])
        self.assertTrue(Path(written["backup"]).is_file())
        after = (self.root / self.file).read_text(encoding="utf-8")
        self.assertIn('@spec(id="TC-901"', after)
        self.assertNotIn("@precondition", after.split("def test_with_spec")[0].split("def test_fails")[0][-200:])
        self.assertIn("def test_fails(bench):", after)                                      # the rest stays
        test = next(t for t in self.get("/api/tests")["tests"] if t["name"] == "test_with_spec")
        self.assertEqual(test["tc_id"], "TC-901")

    def test_outside_the_project_is_refused(self):
        self.assertEqual(self.error("/api/source/decorators", {"path": "../x.py", "func": "f", "changes": {}}), 400)


class StationEditTests(Api, unittest.TestCase):
    """Station files edited through the API: checked first, comments stay, locked while a run goes."""

    def setUp(self):
        self.start_server()
        self.stations = self.root / "stations"

    def tearDown(self):
        self.stop_server()

    def test_schema_and_file(self):
        schema = self.get("/api/schema")
        self.assertTrue({"sim", "udp", "serial", "httpcom"} <= set(schema["vias"]))
        self.assertIn("protocol", schema["vias"]["sim"]["line_keys"])
        self.assertIn("exe", [s["name"] for s in schema["vias"]["httpcom"]["section"]])
        self.assertIn("poll_interval", [s["name"] for s in schema["vias"]["udp"]["section"]])
        self.assertTrue({"sim", "cpx400dp", "genesys", "n5700"} <= set(schema["power_types"]))
        file = self.get("/api/stations/sim/file")
        self.assertEqual(file["data"]["nodes"], {"device": "projects.example_project.nodes:DeviceNode"})
        check = self.post("/api/stations/sim/validate")
        self.assertEqual(check["problems"], [])
        self.assertEqual([c["name"] for c in check["channels"]], ["rs422.p0", "ethernet.p1", "rs422.p2"])

    def test_save_keeps_comments(self):
        data = self.get("/api/stations/sim/file")["data"]
        data["sim"]["poll_interval"] = 0.01
        data["interfaces"]["rs422.p2"]["interface"] = 5
        before = (self.stations / "sim.toml").read_text(encoding="utf-8")
        dry = self.post("/api/stations/sim/save", {"data": data, "dry_run": True})
        self.assertFalse(dry["saved"])
        self.assertEqual((self.stations / "sim.toml").read_text(encoding="utf-8"), before)    # nothing written
        done = self.post("/api/stations/sim/save", {"data": data})
        self.assertTrue(done["saved"], done["problems"])
        text = (self.stations / "sim.toml").read_text(encoding="utf-8")
        self.assertIn("# simulated power supply", text)
        self.assertIn("poll_interval = 0.01", text)
        self.assertIn('"rs422.p2"    = { via = "sim", protocol = "rs422", interface = 5 }', text)
        self.assertTrue(Path(done["backup"]).is_file())
        self.assertEqual(sorted(p.stem for p in self.stations.glob("*.toml")), ["lab1", "sim"])  # no check copy left

    def test_problems_block_the_save(self):
        data = self.get("/api/stations/sim/file")["data"]
        data["interfaces"]["rs422.p9"] = {"via": "sim", "protocol": "rs422", "interface": 9}     # not a channel
        data["nodes"]["ghost"] = "projects.example_project.nodes:NoSuchNode"
        before = (self.stations / "sim.toml").read_text(encoding="utf-8")
        result = self.post("/api/stations/sim/save", {"data": data})
        self.assertFalse(result["saved"])
        self.assertTrue(any("rs422.p9" in p for p in result["problems"]), result["problems"])
        self.assertTrue(any("ghost" in p or "NoSuchNode" in p for p in result["problems"]), result["problems"])
        self.assertEqual((self.stations / "sim.toml").read_text(encoding="utf-8"), before)
        self.assertTrue(self.post("/api/stations/sim/save", {"data": data, "force": True})["saved"])

    def test_create_copy_default(self):
        self.post("/api/stations", {"name": "lab9", "copy_from": "sim"})
        self.assertEqual((self.stations / "lab9.toml").read_text(encoding="utf-8"),
                         (self.stations / "sim.toml").read_text(encoding="utf-8"))
        self.post("/api/stations", {"name": "empty"})
        self.assertIn("[interfaces]", (self.stations / "empty.toml").read_text(encoding="utf-8"))
        self.assertEqual(self.error("/api/stations", {"name": "lab9"}), 400)                  # exists
        self.assertEqual(self.error("/api/stations", {"name": "../x"}), 400)
        self.post("/api/default-station", {"name": "lab9"})
        self.assertIn('station = "lab9"', (self.root / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(self.get("/api/stations")["default"], "lab9")

    def test_locked_while_a_run_goes(self):
        app = self.server.RequestHandlerClass.app
        app.runner.status = lambda: {"busy": True}
        data = self.get("/api/stations/sim/file")["data"]
        self.assertEqual(self.error("/api/stations/sim/save", {"data": data}), 409)
        self.assertEqual(self.error("/api/stations", {"name": "new"}), 409)
        self.assertFalse(self.post("/api/stations/sim/save", {"data": data, "dry_run": True})["saved"])


class ProjectWizardTests(Api, unittest.TestCase):
    """Dosya → Yeni proje / Aç / Farklı kaydet, and the header editor: a new project made, its test passes, the header
    changed with its impact, the interface switched to another project."""

    def setUp(self):
        from asl_testing.ui import server as server_module
        self.server_module = server_module
        self._recent = server_module.RECENT
        self.start_server()
        server_module.RECENT = self.tmp / "recent.json"

    def tearDown(self):
        self.server_module.RECENT = self._recent
        self.stop_server()

    def run_pytest(self, root: Path):
        import subprocess
        import sys
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root, env=env,
                              capture_output=True, text=True, timeout=300)

    def test_new_project_header_save_as(self):
        new = self.tmp / "motor"
        template = self.get("/api/project/template")
        channels = template["channels"] + [{"name": "ethernet.p1", "protocol": "ethernet", "interface": 1}]
        made = self.post("/api/project/new", {"root": str(new), "name": "Motor", "channels": channels})
        self.assertEqual(made["check"]["tests"], 1)                       # test_cases/test_example.py collected
        self.assertEqual(made["project"]["root"], str(new.resolve()))     # the interface switched to it
        for rel in ("pyproject.toml", "lib/project/header.py", "lib/project/fixtures.py", "lib/icd/instances.py",
                    "stations/sim.toml", "test_cases/conftest.py", "asl-ui.bat", ".vscode/tasks.json"):
            self.assertTrue((new / rel).is_file(), rel)
        self.assertIn("ETHERNET_P1", (new / "lib/project/channels.py").read_text(encoding="utf-8"))
        self.assertEqual(self.run_pytest(new).returncode, 0)
        self.assertEqual(self.error("/api/project/new", {"root": str(new), "name": "x", "channels": channels}), 400)

        header = self.get("/api/header")
        self.assertEqual([f["name"] for f in header["fields"]][:3], ["sourceId", "destinationId", "messageId"])
        self.assertIn("Channels.ETHERNET_P1", header["channels"])
        spec = {k: header[k] for k in ("endian", "channel", "direction", "timing", "families")}
        spec["fields"] = [dict(f, orig=f["name"]) for f in header["fields"]]
        spec["fields"][2]["name"] = "msgId"
        spec["fields"].append({"name": "flags", "type": "c_uint8", "count": 0, "init": False})
        spec["families"][0]["signature"] = ["destinationId", "msgId"]
        plan = self.post("/api/header", {"spec": spec})
        self.assertIn('+        ("msgId",', plan["diff"])
        self.assertIn("+        self.msgId = msgid", plan["diff"])
        impact = plan["impact"]
        self.assertEqual(impact["renamed"], {"messageId": "msgId"})
        self.assertEqual((impact["header_size_old"], impact["header_size_new"]), (15, 16))
        self.assertEqual(impact["sizes"][0]["message"], "example_status")
        self.assertEqual(impact["blocking"], [])
        removed = json.loads(json.dumps(spec))
        removed["families"] = []                                           # example_status derives from Family1
        self.assertTrue(self.post("/api/header", {"spec": removed})["impact"]["blocking"])
        written = self.post("/api/header", {"spec": spec, "sha": header["sha"], "dry_run": False})
        self.assertTrue(written["written"])
        self.assertIn('Signature("destinationId", "msgId")', (new / "lib/project/header.py").read_text(encoding="utf-8"))
        self.assertEqual(self.run_pytest(new).returncode, 0)               # positional calls kept their places

        copy = self.tmp / "motor_copy"
        (new / "stations" / "local.toml").write_text("[sim]\n", encoding="utf-8")
        saved = self.post("/api/project/save_as", {"root": str(copy), "skeleton": True})
        self.assertIn("test_cases/conftest.py", saved["files"])
        self.assertNotIn("test_cases/test_example.py", saved["files"])
        self.assertFalse((copy / "stations" / "local.toml").exists())
        self.assertFalse((copy / "logs").exists())

        recent = self.get("/api/project/recent")
        self.assertEqual(recent["current"], str(new.resolve()))
        opened = self.post("/api/project/open", {"root": str(self.root)})
        self.assertEqual(opened["root"], str(self.root.resolve()))

    def test_link_a_project_without_tool_asl(self):
        folder = self.tmp / "old"
        shutil.copytree(REPO / "projects", folder / "projects", ignore=shutil.ignore_patterns("__pycache__", "logs"))
        found = self.get(f"/api/project/inspect?path={folder}")
        self.assertFalse(found["ready"])
        self.assertIn("projects.example_project.channels:MyChannels", found["candidates"]["channels"])
        self.assertIn("projects.example_project.header:ProjectBase", found["candidates"]["projects"])
        self.assertIn("projects.example_project.messages", found["candidates"]["messages"])
        linked = self.post("/api/project/link", {"root": str(folder), "settings": {
            "channels": found["candidates"]["channels"][0], "projects": [found["candidates"]["projects"][0]]}})
        self.assertEqual(linked["project"]["root"], str(folder.resolve()))
        self.assertEqual(self.get("/api/header")["fields"][0]["name"], "sourceId")
        self.assertEqual(self.error("/api/project/open", {"root": str(self.tmp / "nothing")}), 404)

    def test_folder_list(self):
        listed = self.get(f"/api/fs/list?path={self.tmp}")
        self.assertIn("project", [d["name"] for d in listed["dirs"]])
        self.assertTrue(next(d for d in listed["dirs"] if d["name"] == "project")["project"])

    def test_asl_ui_new_command(self):
        folder = self.tmp / "cli"
        self.assertEqual(server_main(["new", str(folder), "--channel", "CTRL=rs422.p0:rs422:0", "--no-example"]), 0)
        self.assertIn('CTRL = Channel("rs422.p0")', (folder / "lib/project/channels.py").read_text(encoding="utf-8"))
        self.assertFalse((folder / "test_cases" / "test_example.py").exists())
        self.assertEqual(server_main(["new", str(folder)]), 2)                 # not empty


class InstanceTests(unittest.TestCase):
    """One interface per project: a second start finds the running one."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "p"
        make_project(self.root)

    def tearDown(self):
        instance.note_path(self.root).unlink(missing_ok=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_running_and_stale(self):
        self.assertIsNone(instance.running(self.root))
        server = serve(str(self.root), port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            port = server.server_address[1]
            instance.write(self.root, port, "127.0.0.1", f"http://127.0.0.1:{port}/", "")
            self.assertEqual(instance.running(self.root)["port"], port)
            self.assertEqual(server_main(["--root", str(self.root)]), 0)          # finds it, starts nothing
            other = self.tmp / "other"
            make_project(other)
            note = json.loads(instance.note_path(self.root).read_text(encoding="utf-8"))
            instance.note_path(other).write_text(json.dumps(note), encoding="utf-8")
            self.assertIsNone(instance.running(other))                            # answers for another root
            self.assertFalse(instance.note_path(other).exists())
        finally:
            server.shutdown()
            server.server_close()
        self.assertIsNone(instance.running(self.root))                            # no answer: stale note
        self.assertFalse(instance.note_path(self.root).exists())
        instance.write(self.root, 1, "127.0.0.1", "x", "")
        instance.remove(self.root)                                                # own note: removed
        self.assertFalse(instance.note_path(self.root).exists())

    def test_busy_port_is_refused(self):
        server = serve(str(self.root), port=0)
        try:
            self.assertFalse(instance.port_free("127.0.0.1", server.server_address[1]))
            with self.assertRaises(OSError):
                serve(str(self.root), port=server.server_address[1])
        finally:
            server.server_close()


class InitTests(unittest.TestCase):
    """asl-ui init writes the start files once and keeps the user's files."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "pyproject.toml").write_text("[tool.asl]\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_files(self):
        lines = launcher.init(self.root)
        self.assertEqual([line.split()[0] for line in lines], ["wrote"] * 3)
        bat = (self.root / "asl-ui.bat").read_bytes()
        self.assertIn(b"\r\n", bat)
        self.assertIn(b"-m asl_testing.ui --root", bat)
        self.assertIn(b'".venv"', bat)
        tasks = json.loads((self.root / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
        task = tasks["tasks"][0]
        self.assertEqual(task["command"], "${command:python.interpreterPath}")
        self.assertEqual(task["args"][:4], ["-m", "asl_testing.ui", "--root", "${workspaceFolder}"])
        again = launcher.init(self.root)
        self.assertEqual([line.split()[0] for line in again], ["kept"] * 3)
        self.assertEqual(len(json.loads((self.root / ".vscode" / "tasks.json").read_text("utf-8"))["tasks"]), 1)

    def test_existing_tasks(self):
        vscode = self.root / ".vscode"
        vscode.mkdir()
        (vscode / "tasks.json").write_text(json.dumps({"version": "2.0.0", "tasks": [{"label": "mine"}]}),
                                           encoding="utf-8")
        launcher.init(self.root)
        labels = [t["label"] for t in json.loads((vscode / "tasks.json").read_text("utf-8"))["tasks"]]
        self.assertEqual(labels, ["mine", launcher.TASK_LABEL])
        jsonc = "// comment\n{}"
        (vscode / "tasks.json").write_text(jsonc, encoding="utf-8")
        lines = launcher.init(self.root)
        self.assertEqual((vscode / "tasks.json").read_text("utf-8"), jsonc)        # untouched
        self.assertIn("by hand", lines[-1])

    def test_project_in_subfolder(self):
        sub = self.root / "proj"
        sub.mkdir()
        launcher.init(sub, self.root / ".vscode")
        task = json.loads((self.root / ".vscode" / "tasks.json").read_text("utf-8"))["tasks"][0]
        self.assertEqual(task["args"][3], "${workspaceFolder}/proj")


if __name__ == "__main__":
    unittest.main()


class ViolationTests(unittest.TestCase):
    def test_rule_lines_of_errors_log(self):
        from asl_testing.ui.runs import violations
        text = ("2026-12-22 10:00:01,250 ERROR RULE content/range: motor_cmd.speed = 20, expected 0..10 (fail)\n"
                "2026-12-22 10:00:02,000 WARNING motor_cmd on rs422.p0 not received for 0.300 s (period 0.1 s)\n"
                "2026-12-22 10:00:03,500 WARNING RULE content/no_zero: speed 0 (warn)\n")
        found = violations(text)
        self.assertEqual([(v["key"], v["severity"]) for v in found], [("content/range", "fail"), ("content/no_zero", "warn")])
        self.assertEqual(found[0]["reason"], "motor_cmd.speed = 20, expected 0..10")
        self.assertAlmostEqual(found[1]["t"] - found[0]["t"], 2.25)



class RunResultsTests(unittest.TestCase):
    def test_results_of_a_run(self):
        """GET runs/<run>/results: results.jsonl as {run, tests} (the steps and checks the page shows)."""
        from asl_testing.ui.runs import Runs
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "2026-12-22_10-00-00_sim"
            run.mkdir()
            self.assertEqual(Runs(Path(tmp)).results(run.name), {"run": {}, "tests": []})       # none yet
            lines = [{"kind": "run", "started": 100.0, "station": "sim"},
                     {"kind": "test", "name": "t.py::test_a", "key": "t.test_a", "result": "PASSED", "begin": 100.1,
                      "end": 100.5, "error": "", "events": [
                          {"t": 100.2, "kind": "step", "id": "1", "title": "Send", "end": 100.4, "error": ""},
                          {"t": 100.3, "kind": "check", "step": "1", "name": "Answer count", "op": "==",
                           "expected": "1", "actual": "1", "result": "PASSED", "soft": False}]}]
            (run / "results.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n{cut", encoding="utf-8")
            found = Runs(Path(tmp)).results(run.name)
        self.assertEqual(found["run"]["started"], 100.0)
        self.assertEqual([e["kind"] for e in found["tests"][0]["events"]], ["step", "check"])


class MessagesAndAdapterTests(Api, unittest.TestCase):
    """Bench → Mesajlar (classes, objects, a messages module [tool.asl] does not reach, added with one click) and
    Yeni adaptör (a skeleton beside the header, what the station editor knows of its class)."""

    def setUp(self):
        from asl_testing.ui import server as server_module
        self.server_module = server_module
        self._recent = server_module.RECENT
        self.start_server()
        server_module.RECENT = self.tmp / "recent.json"

    def tearDown(self):
        self.server_module.RECENT = self._recent
        self.stop_server()

    def test_messages_missing_module_and_new_adapter(self):
        import re
        new = self.tmp / "rig"
        template = self.get("/api/project/template")
        self.post("/api/project/new", {"root": str(new), "name": "Rig", "channels": template["channels"]})
        py = new / "pyproject.toml"
        py.write_text(re.sub(r"(?m)^messages = .*\n", "", py.read_text(encoding="utf-8")), encoding="utf-8")

        found = self.get("/api/messages")                       # lib/icd is not beside lib/project/header.py
        self.assertEqual(found["classes"], [])
        self.assertEqual(found["missing"], ["lib.icd.messages", "lib.icd.instances"])
        added = self.post("/api/messages/add", {"modules": found["missing"]})
        self.assertEqual(added["added"], ["lib.icd.messages", "lib.icd.instances"])
        self.assertTrue((new / "pyproject.toml.bak").is_file())
        found = self.get("/api/messages")
        self.assertEqual(found["missing"], [])
        cls = found["classes"][0]
        self.assertEqual((cls["name"], cls["family"], cls["file"]), ("example_status", "Family1", "lib/icd/messages.py"))
        self.assertEqual([f["name"] for f in cls["fields"] if f["own"]], ["value", "checksum"])
        self.assertEqual(cls["fields"][0]["offset"], 0)
        self.assertEqual([(o["name"], o["cls"], o["direction"]) for o in found["objects"]], [("STATUS", "example_status", "RX")])
        self.assertEqual(self.error("/api/messages/add", {"modules": ["not a module"]}), 400)

        made = self.post("/api/adapter/new", {"name": "can_box", "kind": "link", "line_keys": ["port", "speed"],
                                              "required": ["port"], "settings": ["bitrate"]})
        self.assertEqual(made["spec"], "lib.project.adapters.can_box:CanBoxAdapter")
        self.assertTrue((new / "lib/project/adapters/__init__.py").is_file())
        raw = self.post("/api/adapter/new", {"name": "lab_rig", "kind": "raw", "line_keys": ["address"]})
        self.assertEqual(self.error("/api/adapter/new", {"name": "can_box"}), 400)          # the file is there
        self.assertEqual(self.error("/api/adapter/new", {"name": "Bad-Name"}), 400)
        info = self.post("/api/via/describe", {"classes": [made["spec"], raw["spec"], "nowhere:X"]})
        self.assertEqual(info[made["spec"]]["line_keys"], ["port", "speed"])
        self.assertEqual(info[made["spec"]]["required"], ["port"])
        self.assertIn("bitrate", [s["name"] for s in info[made["spec"]]["section"]])
        self.assertEqual(info[raw["spec"]]["line_keys"], ["address"])
        self.assertIn("error", info["nowhere:X"])

        data = self.get("/api/stations/sim/file")["data"]       # the station with the new via passes the check
        first = next(iter(data["interfaces"]))
        data["interfaces"][first] = {"via": "can_box", "port": "COM9"}
        data["can_box"] = {"class": made["spec"], "bitrate": 500000}
        checked = self.post("/api/stations/sim/save", {"data": data, "dry_run": True})
        self.assertEqual(checked["problems"], [])

        # Rules → Kural ekle: written as code into [tool.asl] rules and into a test's @rules
        rule = {"kind": "Range", "message": {"cls": "example_status", "module": "lib.icd.messages"}, "field": "value",
                "low": "0", "high": "100", "severity": "warn"}
        planned = self.post("/api/rules/add", {"target": "common", "rule": rule})
        self.assertIn("+    return [Range(example_status, 'value', 0, 100, severity='warn')]", planned["diff"])
        self.post("/api/rules/add", {"target": "common", "rule": rule, "dry_run": False, "sha": planned["sha"]})
        self.assertIn("value", [r["condition"] for r in self.get("/api/rules")["common"]][0])
        listed = {"kind": "InList", "message": {"cls": "example_status", "module": "lib.icd.messages"},
                  "field": "value", "values": "0, 1, 2"}
        added = self.post("/api/rules/add", {"target": "test", "rule": listed, "path": "test_cases/test_example.py",
                                             "func": "test_status_arrives", "dry_run": False})
        self.assertTrue(added["written"])
        text = (new / "test_cases/test_example.py").read_text(encoding="utf-8")
        self.assertIn("@rules(InList(example_status, 'value', [0, 1, 2]))", text)
        self.assertIn("from lib.icd.messages import example_status", text)
        self.assertEqual(self.error("/api/rules/add", {"target": "common", "rule": {**rule, "field": "no field"}}), 400)
        test = next(t for t in self.get("/api/tests")["tests"] if t["name"] == "test_status_arrives")
        self.assertEqual([r["kind"] for r in test["rule_info"]], ["InList"])

        # Ekle → DUT / güç kaynağı / node: a new DUT skeleton, the parts the project has, the station still passes
        dut = self.post("/api/dut/new", {"class": "RigDut", "heartbeat": "lib.icd.instances:STATUS", "ready": "OPERATIONAL"})
        self.assertEqual(dut["spec"], "lib.project.dut:RigDut")
        self.assertEqual(self.error("/api/dut/new", {"class": "rig dut"}), 400)
        parts = self.get("/api/parts")
        self.assertIn(dut["spec"], parts["duts"])
        self.assertFalse([d for d in parts["duts"] + parts["nodes"] if d.startswith("asl_testing.")])
        data = self.get("/api/stations/sim/file")["data"]
        data["dut"] = {"class": dut["spec"]}
        data["power"] = {"type": "sim", "switch": [1], "output": {"1": {"voltage": 28, "current": 3}}}
        checked = self.post("/api/stations/sim/save", {"data": data, "dry_run": True})
        self.assertEqual(checked["problems"], [])


class SendFailureTests(unittest.TestCase):
    def test_failed_send_names_the_adapter_error(self):
        import logging
        from types import SimpleNamespace
        from asl_testing.ui.bench_worker import Worker as BenchWorker
        log = logging.getLogger("test.ui.tx")

        def send(msg):
            try:
                raise ConnectionError("port closed")
            except ConnectionError:
                log.exception("send failed")
            return False

        stub = SimpleNamespace(bench=SimpleNamespace(comm=SimpleNamespace(send=send, tx=SimpleNamespace(log=log))))
        msg = SimpleNamespace(_channel="rs422.p0")
        with self.assertRaisesRegex(ValueError, "ConnectionError: port closed"):
            BenchWorker._send(stub, msg)


class UtsServiceTests(Api, unittest.TestCase):
    """HttpCom (UTS) service by hand: [httpcom] start = false, the exe started and stopped from the interface."""

    def setUp(self):
        from asl_testing.ui import server as server_module
        self.server_module = server_module
        self._recent = server_module.RECENT
        self.start_server()
        server_module.RECENT = self.tmp / "recent.json"

    def tearDown(self):
        try:
            self.post("/api/uts/stop", {"station": "lab", "via": "httpcom"})
        except Exception:                                   # noqa: BLE001
            pass
        self.server_module.RECENT = self._recent
        self.stop_server()

    @unittest.skipIf(os.name == "nt", "the fake service is a shell-less Python script with a shebang")
    def test_start_status_stop(self):
        import stat
        import sys as _sys
        new = self.tmp / "rig"
        template = self.get("/api/project/template")
        self.post("/api/project/new", {"root": str(new), "name": "Rig", "channels": template["channels"]})
        flag = self.tmp / "uts.ready"
        (new / "lib/project/fakeuts.py").write_text(
            "import os\nfrom asl_testing.adapter.uts.real import RealUtsAdapter\n\n\n"
            "class FakeUts(RealUtsAdapter):\n"
            "    def make_wrapper(self):\n        return None\n\n"
            "    def is_ready(self):\n        return os.path.exists(self.client['flag'])\n", encoding="utf-8")
        exe = new / "stations/fake_uts"
        exe.write_text(f"#!{_sys.executable}\nimport os, signal, time\nflag = {str(flag)!r}\n"
                       "def end(*_):\n    os.path.exists(flag) and os.remove(flag)\n    raise SystemExit(0)\n"
                       "signal.signal(signal.SIGTERM, end)\nopen(flag, 'w').close()\nwhile True:\n    time.sleep(0.1)\n",
                       encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        channel = template["channels"][0]["name"]
        (new / "stations/lab.toml").write_text(
            f'[interfaces]\n"{channel}" = {{via = "httpcom", protocol = "rs422", interface = 0}}\n\n'
            f'[httpcom]\nclass = "lib.project.fakeuts:FakeUts"\nexe = "fake_uts"\nstart = false\nstart_timeout = 5\n\n'
            f'[httpcom.client]\nflag = {str(flag)!r}\n', encoding="utf-8")

        found = self.get("/api/uts?station=lab")["services"][0]
        self.assertEqual((found["via"], found["start"], found["ready"], found["started_here"]), ("httpcom", False, False, False))
        self.assertTrue(found["exe_found"])
        started = self.post("/api/uts/start", {"station": "lab", "via": "httpcom"})
        self.assertIn("answers", started["message"])
        found = started["services"][0]
        self.assertTrue(found["ready"] and found["started_here"])
        again = self.post("/api/uts/start", {"station": "lab", "via": "httpcom"})
        self.assertIn("already", again["message"])
        stopped = self.post("/api/uts/stop", {"station": "lab", "via": "httpcom"})
        self.assertEqual(stopped["message"], "stopped")
        self.assertFalse(stopped["services"][0]["started_here"])
        self.assertFalse(flag.exists())
        self.assertEqual(self.post("/api/uts/stop", {"station": "lab"})["message"], "nothing started here to stop")
        self.assertEqual(self.error("/api/uts/start", {"station": "nope"}), 400)
        sim = self.get("/api/uts?station=sim")                  # a station without HttpCom
        self.assertEqual(sim["services"], [])
