"""asl-ui: live.jsonl of the pytest plugin and the API of the server, on a copy of examples/station_project."""

__author__ = "İsmail Baysal"

import json
import os
import shutil
import subprocess
import sys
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
EXAMPLE = REPO / "examples" / "station_project"

DEMO_TEST = '''
from asl_testing import check, spec, step


@spec(id="DEV-TC900", title="Adımlı test", requirements=["SRS-900"])
def test_steps(comm):
    with step("Bir", requirements=["SRS-900"]):
        check(what="bir", expected=1, actual=1)
    with step("İki"):
        check(what="iki", expected=2, actual=3)
'''


def _env():
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    for key in ("ASL_STATION", "ASL_STATIONS", "ASL_BENCH", "ASL_BENCHES"):
        env.pop(key, None)
    return env


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.root = cls.tmp / "project"
        shutil.copytree(EXAMPLE, cls.root, ignore=shutil.ignore_patterns("results", "__pycache__"))
        (cls.root / "tests" / "test_steps.py").write_text(DEMO_TEST, encoding="utf-8")
        cls._saved = {k: os.environ.pop(k, None) for k in ("ASL_STATION", "ASL_STATIONS", "ASL_BENCH")}
        cls.server = serve(str(cls.root), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for k, v in cls._saved.items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
        with urllib.request.urlopen(req, timeout=60) as res:
            body = res.read()
            return json.loads(body) if res.headers.get_content_type() == "application/json" else body

    def post(self, path, data=None, header=True):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(data or {}).encode(),
                                     headers={"Content-Type": "application/json", **({"X-ASL": "1"} if header else {})},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=120) as res:
            return json.loads(res.read())

    def wait_idle(self, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            status = self.get("/api/status")
            if not status["busy"]:
                return status
            time.sleep(0.2)
        self.fail("run did not end")

    # ---------------------------------------------------------------- reading

    def test_project_and_stations(self):
        info = self.get("/api/project")
        self.assertEqual(Path(info["root"]), self.root.resolve())
        self.assertEqual(info["default_station"], "sim")
        stations = self.get("/api/stations")
        names = [s["name"] for s in stations["stations"]]
        self.assertEqual(names, ["lab1", "lab2", "lab3", "sim"])          # local.toml.example is not a station
        lab2 = next(s for s in stations["stations"] if s["name"] == "lab2")
        self.assertEqual(lab2["lines"]["rs422.p1"]["via"], "serial")
        self.assertEqual(lab2["bench"], "dev.benches:DevBench")         # [tool.asl] default

    def test_tests_with_spec(self):
        before = sorted(p.name for p in self.root.iterdir())
        tests = self.get("/api/tests?refresh=1")["tests"]
        after = sorted(p.name for p in self.root.iterdir())
        self.assertEqual(before, after, "collecting must not create files in the project")
        steps = next(t for t in tests if t["name"] == "test_steps")
        self.assertEqual(steps["file"], "tests/test_steps.py")
        self.assertEqual(steps["tc_id"], "DEV-TC900")
        self.assertEqual(steps["spec"]["requirements"], ["SRS-900"])

    def test_source_stays_in_the_project(self):
        self.assertIn("DEV-TC900", self.get("/api/source?path=tests/test_steps.py")["text"])
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/api/source?path=../../etc/passwd")
        self.assertEqual(cm.exception.code, 404)

    def test_post_needs_the_header(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post("/api/run", {}, header=False)
        self.assertEqual(cm.exception.code, 403)

    def test_station_check(self):
        result = self.post("/api/stations/sim/check")
        self.assertEqual(result["code"], 0, result)
        result = self.post("/api/stations/lab1/check")
        self.assertEqual(result["code"], 1)
        self.assertTrue(any(not i["ok"] for i in result["items"]))

    def test_page(self):
        body = self.get("/")
        self.assertIn(b"<html", body.lower() if isinstance(body, bytes) else b"")

    # ---------------------------------------------------------------- a run

    def test_run_writes_live_and_report(self):
        started = self.post("/api/run", {"station": "sim", "tests": ["tests/test_steps.py"]})
        self.assertIn("--station=sim", started["argv"])
        with self.assertRaises(urllib.error.HTTPError) as cm:                # one owner of the hardware
            self.post("/api/run", {"station": "sim"})
        self.assertEqual(cm.exception.code, 409)
        status = self.wait_idle()
        self.assertEqual(status["returncode"], 1, status["output"])          # one check fails
        runs = self.get("/api/runs")["runs"]
        run = runs[0]
        self.assertFalse(run["running"])
        self.assertEqual(run["summary"]["failed"], 1)
        live = self.get(f"/api/runs/{run['id']}/live?offset=0")
        kinds = [line["type"] for line in live["lines"]]
        self.assertEqual(kinds[0], "run_start")
        self.assertEqual(kinds[-1], "run_end")
        records = [line["record"] for line in live["lines"] if line["type"] == "record"]
        self.assertEqual([r["kind"] for r in records if r["kind"] in ("step", "step_end", "check")],
                         ["step", "check", "step_end", "step", "check", "step_end"])
        end = next(line for line in live["lines"] if line["type"] == "test_end")
        self.assertEqual((end["tc_id"], end["outcome"]), ("DEV-TC900", "failed"))
        again = self.get(f"/api/runs/{run['id']}/live?offset={live['offset']}")
        self.assertEqual(again["lines"], [])                                  # nothing new
        report = self.get(f"/api/runs/{run['id']}/report")
        self.assertEqual(report["tests"][0]["tc_id"], "DEV-TC900")
        self.assertIn(b"<html", self.get(f"/api/runs/{run['id']}/file/report.html").lower())
        with self.assertRaises(urllib.error.HTTPError):
            self.get(f"/api/runs/{run['id']}/file/..%2F..%2Fpyproject.toml")


class LiveLogTests(unittest.TestCase):
    """--no-asl-live and --collect-only write no live.jsonl."""

    def test_switches(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            root = tmp / "p"
            shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("results", "__pycache__"))
            for extra in (["--no-asl-live"], ["--collect-only"]):
                subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                "--asl-results", str(tmp / "r"), "tests/test_dev_pytest.py", *extra],
                               cwd=root, env=_env(), capture_output=True, text=True, timeout=120)
            self.assertEqual(list((tmp / "r").glob("*/live.jsonl")), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InstanceTests(unittest.TestCase):
    """One interface per project: a second start finds the running one."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "p"
        shutil.copytree(EXAMPLE, self.root, ignore=shutil.ignore_patterns("results", "__pycache__"))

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
            shutil.copytree(EXAMPLE, other, ignore=shutil.ignore_patterns("results", "__pycache__"))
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
