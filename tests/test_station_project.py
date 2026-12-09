"""The example project examples/station_project runs on its default station (sim): pytest, unittest and the
station tool example (INI and HttpCom config without a real HttpCom)."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "examples" / "station_project"


def run(*args):
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    for key in ("ASL_STATION", "ASL_STATIONS", "ASL_BENCH", "ASL_BENCHES"):
        env.pop(key, None)
    return subprocess.run([sys.executable, *args], cwd=PROJECT, env=env, capture_output=True, text=True, timeout=120)


class StationProjectTests(unittest.TestCase):
    def test_pytest(self):
        done = run("-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-asl-report")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_unittest(self):
        done = run("-m", "unittest", "discover", "-s", "tests", "-p", "test_dev_unittest.py")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_station_tool(self):
        done = run("-m", "asl_testing.station", "check", "sim")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "station ready"), done.stderr)
        done = run("-m", "asl_testing.station", "check", "lab1")
        self.assertEqual(done.returncode, 1)
        self.assertIn("asl-station apply lab1", done.stdout)
