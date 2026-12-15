"""Settings in one place (asl_testing/station/settings.py), the asl command, and the paths of [httpcom]."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from asl_testing import cli
from asl_testing.station.settings import SettingsError, check_environment, is_station_file, project_settings, run_settings
from asl_testing.station import Station
from asl_testing.station.httpcom import ASL_DIR, HttpComSide, Service, resolve_path


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "stations").mkdir()

    def write(self, rel: str, text: str) -> None:
        (self.root / rel).write_text(text, encoding="utf-8")

    def test_defaults_tool_asl_and_the_station_file(self):
        self.write("pyproject.toml", '[tool.asl]\nstation = "sim"\nstrict = true\n[tool.asl.report]\nfiles = ["json"]\n')
        self.write("stations/lab.toml", 'station_check = false\nhardware = true\n[report]\nfolder = "lab_runs"\n'
                                        '[interfaces]\n"rs422.p1" = { via = "sim" }\n')
        base = project_settings(self.root)
        self.assertEqual((base["station"], base["strict"], base["station_check"], base["hardware"]),
                         ("sim", True, True, False))
        self.assertEqual(base["report"], {"folder": "results", "files": ["json"]})
        lab = run_settings("lab", self.root)
        self.assertEqual((lab["station_check"], lab["hardware"], lab["strict"]), (False, True, True))
        self.assertEqual(lab["report"], {"folder": "lab_runs", "files": ["json"]})      # tables merge
        self.assertTrue(is_station_file("lab", self.root))
        self.assertFalse(is_station_file("hand-sim", self.root))                       # a bench name

    def test_wrong_settings(self):
        self.write("pyproject.toml", '[tool.asl]\nstaton = "sim"\n')
        with self.assertRaisesRegex(SettingsError, "unknown key"):
            project_settings(self.root)
        self.write("pyproject.toml", '[tool.asl.report]\nfiles = ["html"]\n')
        with self.assertRaisesRegex(SettingsError, "json"):
            project_settings(self.root)

    def test_removed_environment_variables(self):
        with mock.patch.dict(os.environ, {"ASL_STATION_CHECK": "0"}):
            with self.assertRaisesRegex(SettingsError, "station_check = false"):
                check_environment()


class HttpComPathTests(unittest.TestCase):
    def test_asl_prefix_and_project_root(self):
        root = Path(tempfile.mkdtemp())
        (root / "tools").mkdir()
        (root / "tools" / "HttpCom.exe").write_text("", encoding="utf-8")
        self.assertEqual(resolve_path("{asl}/adapter/httpcom/service/x.ini", root),
                         ASL_DIR / "adapter" / "httpcom" / "service" / "x.ini")
        self.assertEqual(resolve_path("cfg/httpcom.ini", root), root / "cfg" / "httpcom.ini")
        service = Service({"start": "tools/HttpCom.exe --port 8080"}, root=root)
        self.assertEqual(service.command(service.settings["start"]),
                         [str((root / "tools" / "HttpCom.exe").resolve()), "--port", "8080"])
        self.assertEqual(service.command("{asl}/x.exe")[0], (ASL_DIR / "x.exe").as_posix())

    def test_status_shows_the_paths_and_where_they_come_from(self):
        root = Path(tempfile.mkdtemp())
        (root / "stations").mkdir()
        (root / "stations" / "lab.toml").write_text(
            '[httpcom]\nini = "cfg/httpcom.ini"\nstart = "{asl}/adapter/httpcom/service/HttpCom.exe"\n'
            '[interfaces]\n"rs422.p1" = { via = "httpcom" }\n', encoding="utf-8")
        st = Station.load("lab", root=root)
        side = HttpComSide(st, st.channels())
        lines = side.paths()
        self.assertIn(f"ini = {root / 'cfg' / 'httpcom.ini'} (station)", lines)
        self.assertTrue(any(line.startswith("start = " + ASL_DIR.as_posix()) for line in lines), lines)


class CommandTests(unittest.TestCase):
    def test_asl_lists_its_commands(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main([]), 0)
        for name in ("station", "ui", "unittest", "report", "monitor"):
            self.assertIn(f"  {name}", out.getvalue())
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["nothing"]), 2)


if __name__ == "__main__":
    unittest.main()
