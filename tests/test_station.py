"""Station file -> adapters (AdapterSet), and the Bench built on it."""

__author__ = "İsmail Baysal"

import socket
import unittest
from pathlib import Path

from asl_testing import (AdapterSet, Bench, Direction, FakeUtsAdapter, Station, UdpAdapter)
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from projects.example_project.lines import UTS_LINES
from projects.example_project.messages import comut
from tests.settings import DEST, PROJECTS, SRC

ROOT = Path(__file__).resolve().parent.parent
CONTROL, DIAG = MyChannels.CONTROL, MyChannels.DIAG


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class StationTests(unittest.TestCase):
    def test_sim_station_builds_the_fake_uts_with_the_lines_of_the_project(self):
        adapters = Station.load(ROOT / "stations" / "sim.toml").adapters(MyChannels)
        self.assertIsInstance(adapters, AdapterSet)
        [uts] = adapters.adapters
        self.assertIsInstance(uts, FakeUtsAdapter)
        self.assertEqual(uts.lines, UTS_LINES)
        self.assertEqual(uts.poll_interval, 0.005)

    def test_lab_station_file_reads(self):
        station = Station.load(ROOT / "stations" / "lab1.toml")
        self.assertEqual({line["via"] for line in station.interfaces.values()}, {"httpcom", "serial"})
        self.assertEqual(station.sections["httpcom"], {"poll_interval": 0.005})

    def test_httpcom_builds_the_real_uts_adapter(self):
        station = Station.from_dict({"interfaces": {"rs422.p0": {"via": "httpcom", "protocol": "rs422",
                                                                  "interface": 0}}})
        with self.assertRaises(NotImplementedError) as caught:              # until make_wrapper() is written
            station.adapters(MyChannels)
        self.assertIn("RealUtsAdapter.make_wrapper", str(caught.exception))

    def test_two_vias_two_adapters(self):
        station = Station.from_dict({
            "interfaces": {
                "rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0},
                "ethernet.p1": {"via": "udp", "ip": "127.0.0.1", "port": 5000, "local_port": free_port()},
            },
            "udp": {"poll_interval": 0.001},
        })
        adapters = station.adapters(MyChannels)
        self.assertIsInstance(adapters.adapter_of(CONTROL), FakeUtsAdapter)
        self.assertIsInstance(adapters.adapter_of(DIAG), UdpAdapter)
        self.assertEqual(adapters.adapter_of(DIAG).poll_interval, 0.001)
        self.assertEqual(adapters.line(DIAG)["port"], 5000)                     # via is not part of the line

    def test_class_of_a_section_builds_a_new_via(self):
        station = Station.from_dict({
            "interfaces": {"rs422.p0": {"via": "bench_uts", "protocol": "rs422", "interface": 0}},
            "bench_uts": {"class": "asl_testing.adapter.uts.fake:FakeUtsAdapter", "manual": True},
        })
        [adapter] = station.adapters(MyChannels).adapters
        self.assertIsInstance(adapter, FakeUtsAdapter)
        self.assertTrue(adapter.manual)

    def test_errors_name_what_is_wrong(self):
        line = {"via": "sim", "protocol": "rs422", "interface": 0}
        cases = {
            "unknown channel": {"interfaces": {"rs422.p9": line}},
            "no via": {"interfaces": {"rs422.p0": {"protocol": "rs422", "interface": 0}}},
            "no interfaces": {"sim": {}},
            "unknown via": {"interfaces": {"rs422.p0": dict(line, via="nowhere")}},
            "bad class": {"interfaces": {"rs422.p0": line}, "sim": {"class": "nowhere:Nothing"}},
            "class without module": {"interfaces": {"rs422.p0": line}, "sim": {"class": "FakeUtsAdapter"}},
            "unknown adapter setting": {"interfaces": {"rs422.p0": line}, "sim": {"speed": 1}},
            "bad line": {"interfaces": {"rs422.p0": dict(line, baud=9600)}},
            "not a section": {"interfaces": {"rs422.p0": line}, "name": "lab"},
        }
        for case, data in cases.items():
            with self.subTest(case), self.assertRaises(ValueError):
                Station.from_dict(data).adapters(MyChannels)


class BenchTests(unittest.TestCase):
    def setUp(self):
        for project in PROJECTS:
            project.clear_registry()

    def test_bench_opens_sends_receives_and_closes(self):
        with Bench(ROOT / "stations" / "sim.toml", MyChannels, [ProjectBase]) as bench:
            status = comut(DEST, SRC, 0x20)
            status.has_new()
            self.assertTrue(bench.comm.send(comut(SRC, DEST, 0x21, direction=Direction.TX)))
            uts = bench.adapters.adapter_of(CONTROL)
            self.assertEqual(uts.posted[-1][:2], ("serials", 0))
            uts.inject(CONTROL, comut(DEST, SRC, 0x20, direction=Direction.TX).pack())
            self.assertEqual(bench.comm.wait_new(status, timeout=1.0), 1)
        self.assertFalse(uts._open)

    def test_wrong_station_fails_before_anything_opens(self):
        station = Station.from_dict({"interfaces": {"rs422.p9": {"via": "sim", "protocol": "rs422", "interface": 0}}})
        with self.assertRaises(ValueError):
            Bench(station, MyChannels, [ProjectBase])


if __name__ == "__main__":
    unittest.main()
