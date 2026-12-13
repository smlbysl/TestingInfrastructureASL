"""The example project examples/station_project runs on its default station (sim): pytest, unittest and the
station tool example (INI and HttpCom config without a real HttpCom)."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "examples" / "station_project"
BENCH_PROJECT = REPO / "examples" / "bench_project"
HTTPCOM_PROJECT = REPO / "examples" / "httpcom_project"


def run(*args, cwd=PROJECT):
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    for key in ("ASL_STATION", "ASL_STATIONS", "ASL_BENCH", "ASL_BENCHES"):
        env.pop(key, None)
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


class StationProjectTests(unittest.TestCase):
    def test_pytest(self):
        done = run("-m", "pytest", "-q", "-p", "no:cacheprovider")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_unittest(self):
        done = run("-m", "unittest", "discover", "-s", "tests", "-p", "test_dev_unittest.py")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_station_tool(self):
        done = run("-m", "asl_testing.station", "check", "sim")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "station ready"), done.stderr)
        done = run("-m", "asl_testing.station", "check", "lab1")
        self.assertEqual(done.returncode, 1)
        self.assertIn("asl station apply lab1", done.stdout)


class BenchProjectTests(unittest.TestCase):
    """examples/bench_project: sim station, the hand-built bench, unittest and the Python set-up script."""

    def test_pytest_on_sim_and_hand_sim(self):
        for extra in ((), ("--station=hand-sim",)):
            with self.subTest(extra):
                done = run("-m", "pytest", "-q", "-p", "no:cacheprovider", *extra,
                           cwd=BENCH_PROJECT)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_unittest_and_build_script(self):
        done = run("-m", "unittest", "discover", "-s", "tests", "-p", "test_unittest.py", cwd=BENCH_PROJECT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        done = run("build_bench.py", cwd=BENCH_PROJECT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("IBIT: geçti", done.stdout)

    def test_every_station_file_fits_the_project(self):
        for name in ("httpcom_popup", "httpcom_psu", "link_popup", "link_psu", "full", "sim"):
            with self.subTest(name):
                done = run("-c", f"from asl_testing.station import Station; s = Station.load({name!r}); "
                                 f"s.check(s.channels())", cwd=BENCH_PROJECT)
                self.assertEqual(done.returncode, 0, done.stderr)


class HttpComProjectTests(unittest.TestCase):
    """examples/httpcom_project: sim station, the real HttpCom adapter on a local HTTP stand-in, unittest."""

    def test_pytest(self):
        done = run("-m", "pytest", "-q", "-p", "no:cacheprovider", cwd=HTTPCOM_PROJECT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_unittest(self):
        done = run("-m", "unittest", "discover", "-s", "tests", "-t", ".", "-p", "test_dev_unittest.py",
                   cwd=HTTPCOM_PROJECT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


SIGNALS_PROJECT = BENCH_PROJECT.parent / "signals_project"


class SignalsProjectTests(unittest.TestCase):
    """examples/signals_project: the same tests on variant A (RS422) and variant B (MIL-1553, split messages)."""

    def test_pytest_on_both_variants(self):
        for station in ("sim_a", "sim_b"):
            with self.subTest(station):
                done = run("-m", "pytest", "-q", "-p", "no:cacheprovider",
                           f"--station={station}", cwd=SIGNALS_PROJECT)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_lab_stations_fit_the_project(self):
        for name in ("lab_a", "lab_b"):
            with self.subTest(name):
                done = run("-c", f"from asl_testing import Bench; b = Bench.for_station({name!r}); "
                                 f"b.station = b._load_station(); b.projects = b.station.projects(); "
                                 f"b._select_variant(); b.station.check(b.project_channels())", cwd=SIGNALS_PROJECT)
                self.assertEqual(done.returncode, 0, done.stderr)
