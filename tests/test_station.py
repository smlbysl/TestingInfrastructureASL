"""Station file (one line per logical interface: via + settings) and the station tool (status / check / apply)."""

__author__ = "İsmail Baysal"

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from asl_testing import AdapterSet, Bench, FakeHttpComAdapter, SerialAdapter, UdpAdapter
from asl_testing.channel.channel import Channel, ChannelSet, Link, Rs422Channel
from asl_testing.station import Service, SimpleIni, Station, StationError, apply, check, main, ready, status
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase
from tests.test_real_adapter import StandInWrapper


class Lines(ChannelSet):
    CONTROL = Channel("rs422.p1")
    BUS = Channel("rs485.p2")
    DIAG = Channel("ethernet.p1")


def station(interfaces, **top):
    return Station("test", {"interfaces": interfaces, **top})


# ---------------------------------------------------------------- fakes the station file names ("tests.test_station:...")

class FakeService(Service):
    """HttpCom service of the tests: running is a flag; starts and stops are counted."""
    up = False
    starts = 0
    stops = 0

    def running(self):
        return FakeService.up

    def start(self):
        FakeService.starts += 1
        FakeService.up = True

    def stop(self):
        FakeService.stops += 1
        FakeService.up = False

    @classmethod
    def reset(cls, up=False):
        cls.up, cls.starts, cls.stops = up, 0, 0


CLIENT = StandInWrapper()


def make_client(settings):
    return CLIENT


# ---------------------------------------------------------------- channel names

class ChannelNameTests(unittest.TestCase):
    def test_logical_name(self):
        self.assertEqual((Lines.CONTROL.link, Lines.CONTROL.port, Lines.CONTROL.interface), (Link.RS422, "p1", 1))
        self.assertEqual(Lines.BUS.key, "rs485.p2")
        self.assertEqual(str(Channel("ethernet.p3")), "ethernet.p3")

    def test_older_form_has_the_number_as_port(self):
        self.assertEqual(Rs422Channel(0).key, "rs422.0")
        self.assertEqual(MyChannels.DIAG.key, "ethernet.1")

    def test_bad_names(self):
        for bad in ("rs422", "rs422.", "can.p1"):
            with self.subTest(bad), self.assertRaises(ValueError):
                Channel(bad)


# ---------------------------------------------------------------- the file

class StationFileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "stations").mkdir()

    def write(self, name, text):
        (self.root / "stations" / name).write_text(text, encoding="utf-8")

    def test_load_by_name_with_local_laid_over(self):
        self.write("lab.toml", '[interfaces]\n"rs422.p1" = { via = "serial", com = "COM5", baudrate = 9600 }\n')
        self.write("local.toml", '[interfaces]\n"rs422.p1" = { com = "COM9" }\n')
        st = Station.load("lab", root=self.root)
        self.assertEqual(st.settings(Lines.CONTROL), {"com": "COM9", "baudrate": 9600})
        self.assertEqual(st.via_of(Lines.CONTROL), "serial")

    def test_load_by_path_and_unknown_name(self):
        self.write("lab.toml", '[interfaces]\n"rs422.p1" = { via = "sim" }\n')
        self.assertEqual(Station.load(str(self.root / "stations" / "lab.toml"), root=self.root).name, "lab")
        with self.assertRaises(StationError) as caught:
            Station.load("other", root=self.root)
        self.assertIn("stations: lab", str(caught.exception))

    def test_stations_folder_from_tool_asl(self):
        other = self.root / "elsewhere"
        other.mkdir()
        (other / "x.toml").write_text('[interfaces]\n"rs422.p1" = { via = "sim" }\n', encoding="utf-8")
        (self.root / "pyproject.toml").write_text('[tool.asl]\nstations = "elsewhere"\n', encoding="utf-8")
        self.assertEqual(Station.load("x", root=self.root).lines, {"rs422.p1": {"via": "sim"}})

    def test_tool_asl_defaults_and_the_file_wins(self):
        (self.root / "pyproject.toml").write_text(
            '[tool.asl]\nproject = "projects.example_project.header:ProjectBase"\nbench = "a:B"\n', encoding="utf-8")
        self.write("lab.toml", 'bench = "c:D"\n[interfaces]\n"rs422.0" = { via = "sim" }\n')
        st = Station.load("lab", root=self.root)
        self.assertEqual(st.data["bench"], "c:D")
        self.assertEqual(st.projects(), [ProjectBase])
        self.assertIn(MyChannels.CONTROL, st.channels())        # channels of the project's messages

    def test_table_per_link_is_the_same(self):
        st = station({"rs422": {"p1": {"via": "sim"}}, "ethernet.p1": {"via": "sim"}})
        self.assertEqual(sorted(st.lines), ["ethernet.p1", "rs422.p1"])

    def test_file_errors(self):
        with self.assertRaises(StationError) as caught:
            Station("t", {"interface": {}, "interfaces": {"can.p1": {"via": "sim"}, "rs422": "sim",
                                                          "rs422.p1": "sim"}})
        text = str(caught.exception)
        for part in ("unknown key 'interface'", "unknown link 'can'", "\"link.port\" expected",
                     "rs422.p1: { via"):
            self.assertIn(part, text)


class StationCheckTests(unittest.TestCase):
    def test_every_problem_in_one_error(self):
        st = station({
            "rs422.p1": {"via": "serial", "port": "COM5"},          # serial takes com, not port
            "rs485.p2": {"via": "udp", "ip": "1.2.3.4", "port": 1, "local_port": 2},   # udp carries ethernet
            "ethernet.p1": {"via": "modem"},
            "ethernet.p9": {"via": "sim"},                          # no such channel
        })
        with self.assertRaises(StationError) as caught:
            st.check(Lines.all())
        text = str(caught.exception)
        for part in ("serial does not take port", "udp carries ethernet, not rs485", "unknown via 'modem'",
                     "ethernet.p9: the project has no such channel"):
            self.assertIn(part, text)

    def test_missing_line_and_place_used_twice(self):
        st = station({"rs422.p1": {"via": "serial", "com": "COM5"}, "rs485.p2": {"via": "serial", "com": "COM5"}})
        with self.assertRaises(StationError) as caught:
            st.check(Lines.all())
        self.assertIn("ethernet.p1 is not in [interfaces]", str(caught.exception))
        self.assertIn("the same serial place as rs422.p1 (COM5)", str(caught.exception))

    def test_httpcom_lines(self):
        st = station({"rs422.p1": {"via": "httpcom", "com": "COM3"},
                      "rs485.p2": {"via": "httpcom", "interface": 1},             # same rs422 interface 1
                      "ethernet.p1": {"via": "httpcom", "ip": "1.2.3.4", "config": {"speed": 1}}})
        with self.assertRaises(StationError) as caught:
            st.check(Lines.all())
        text = str(caught.exception)
        self.assertIn("EthernetConfig has no speed", text)
        self.assertIn("the same httpcom place as rs422.p1 (rs422 1)", text)

    def test_configs_and_numbers_of_httpcom_lines(self):
        st = station({"rs422.p1": {"via": "httpcom", "com": "COM3", "config": {"baudRate": 9600}},
                      "rs485.p2": {"via": "httpcom", "interface": 7}, "ethernet.p1": {"via": "sim"}})
        st.check(Lines.all())
        self.assertEqual(st.httpcom_configs(Lines.all())[Lines.CONTROL].baudRate, 9600)
        self.assertEqual(st.httpcom_interfaces(Lines.all()), {Lines.CONTROL: 1, Lines.BUS: 7})


class StationAdapterTests(unittest.TestCase):
    def test_one_adapter_per_via(self):
        st = station({"rs422.p1": {"via": "serial", "com": "loop://"}, "rs485.p2": {"via": "sim", "interface": 3},
                      "ethernet.p1": {"via": "udp", "ip": "127.0.0.1", "port": 9, "local_port": 0}})
        built = st.adapters(Lines.all())
        self.assertIsInstance(built["serial"], SerialAdapter)
        self.assertIsInstance(built["udp"], UdpAdapter)
        self.assertIsInstance(built["sim"], FakeHttpComAdapter)
        self.assertEqual(built["sim"].number(Lines.BUS), 3)

    def test_httpcom_needs_the_bench(self):
        with self.assertRaises(StationError):
            station({"rs422.p1": {"via": "httpcom"}}).adapters([Lines.CONTROL])

    def test_bench_from_the_station(self):
        st = station({"rs422.0": {"via": "sim"}, "rs422.2": {"via": "sim"},
                      "ethernet.1": {"via": "udp", "ip": "127.0.0.1", "port": 9, "local_port": 0}},
                     project="projects.example_project.header:ProjectBase",
                     channels="projects.example_project.channels:MyChannels")
        bench = Bench.for_station(st).open()
        self.addCleanup(bench.close)
        self.assertEqual(bench.projects, [ProjectBase])
        self.assertIsInstance(bench.adapter, AdapterSet)
        self.assertEqual(sorted(bench.adapters_by_name), ["sim", "udp"])
        self.assertIs(bench.adapter.adapter_of(MyChannels.DIAG), bench.adapters_by_name["udp"])

    def test_the_repository_stations_fit_the_example_project(self):
        for name in ("lab1", "lab2", "sim"):
            with self.subTest(name):
                st = Station.load(name)
                st.check(st.channels())


# ---------------------------------------------------------------- the tool

HTTPCOM = {"url": "http://httpcom", "service": "tests.test_station:FakeService",
           "client": "tests.test_station:make_client"}


class StationToolTests(unittest.TestCase):
    def setUp(self):
        FakeService.reset()
        CLIENT.configs.clear()
        CLIENT.calls.clear()
        self.ini = Path(tempfile.mkdtemp()) / "httpcom.ini"
        self.ini.write_text("[other.5]\nkeep = yes\n", encoding="utf-8")
        self.station = station(
            {"rs422.p1": {"via": "httpcom", "com": "COM3", "baudrate": 115200, "config": {"baudRate": 115200}},
             "rs485.p2": {"via": "httpcom", "com": "COM4"},
             "ethernet.p1": {"via": "udp", "ip": "127.0.0.1", "port": 9, "local_port": 0}},
            channels="tests.test_station:Lines", httpcom={**HTTPCOM, "ini": str(self.ini)})

    def test_status_lists_everything_and_check_only_differences(self):
        items = {i.what: i for i in status(self.station)}
        self.assertFalse(items["httpcom service"].ok)
        self.assertIn("INI [rs422.1] missing", items["httpcom INI"].detail)
        self.assertIn("service not running", items["rs422.p1 config"].detail)
        self.assertTrue(items["ethernet.p1 udp"].ok)
        self.assertEqual([i.what for i in check(self.station)], ["httpcom service", "httpcom INI"])
        self.assertEqual(FakeService.starts, 0)                         # check changes nothing

    def test_apply_starts_writes_the_ini_restarts_and_posts_the_config(self):
        logged = []
        self.assertEqual(apply(self.station, log=logged.append), [])
        self.assertEqual((FakeService.starts, FakeService.stops), (2, 1))   # start, then restart for the INI
        sections = SimpleIni().read(self.ini)
        self.assertEqual(sections["rs422.1"], {"link": "rs422", "com": "COM3", "baudrate": "115200"})
        self.assertEqual(sections["rs422.2"], {"link": "rs485", "com": "COM4"})
        self.assertEqual(sections["other.5"], {"keep": "yes"})            # not ours: kept
        self.assertEqual(CLIENT.configs[("serials", 1)], {"baudRate": 115200})        # only the keys of the file
        self.assertEqual(ready(self.station), [])

    def test_apply_twice_does_nothing_the_second_time(self):
        apply(self.station, log=lambda text: None)
        FakeService.reset(up=True)
        posts = len([c for c in CLIENT.calls if c[0] == "post_configure_post_message"])
        logged = []
        self.assertEqual(apply(self.station, log=logged.append), [])
        self.assertEqual((FakeService.starts, FakeService.stops), (0, 0))
        self.assertEqual(logged, ["ethernet.p1: local 0.0.0.0:0 opened and closed"])    # only the tries
        self.assertEqual(len([c for c in CLIENT.calls if c[0] == "post_configure_post_message"]), posts)

    def test_ready_is_the_quick_part(self):
        self.assertIn("does not answer", ready(self.station)[0])
        FakeService.reset(up=True)
        self.assertIn("INI [rs422.1] missing", ready(self.station))

    def test_bench_stops_when_the_station_is_not_ready(self):
        class HttpBench(Bench):
            projects = [ProjectBase]
            channels = Lines

            def create_httpcom(self, channels, st):
                return FakeHttpComAdapter(channels=channels, interfaces=st.httpcom_interfaces(channels))

        with self.assertRaises(StationError) as caught:
            HttpBench(station=self.station).open()
        self.assertIn("asl station apply test", str(caught.exception))
        self.station.data["station_check"] = False              # station_check = false in the file
        bench = HttpBench(station=self.station).open()
        bench.close()

    def test_bench_sets_up_the_station_with_station_apply(self):
        class HttpBench(Bench):
            projects = [ProjectBase]
            channels = Lines

            def create_httpcom(self, channels, st):
                return FakeHttpComAdapter(channels=channels, interfaces=st.httpcom_interfaces(channels))

        self.station.data["station_apply"] = True               # station_apply = true in the file
        bench = HttpBench(station=self.station).open()          # not ready: started, INI written, config posted
        bench.close()
        self.assertEqual((FakeService.starts, FakeService.stops), (2, 1))
        self.assertEqual(ready(self.station), [])
        FakeService.starts = FakeService.stops = 0
        HttpBench(station=self.station).open().close()          # ready: nothing is done again
        self.assertEqual((FakeService.starts, FakeService.stops), (0, 0))

    def test_command_line_auto_applies_only_when_asked(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "lab.toml").write_text('channels = "tests.test_station:Lines"\n[interfaces]\n'
                                         '"rs422.p1" = { via = "sim" }\n', encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["apply", "--auto", str(folder / "lab.toml")]), 0)
        self.assertEqual(out.getvalue(), "")                    # station_apply not set: nothing
        (folder / "lab.toml").write_text('station_apply = true\nchannels = "tests.test_station:Lines"\n'
                                         '[interfaces]\n"rs422.p1" = { via = "sim" }\n"rs485.p2" = { via = "sim" }\n'
                                         '"ethernet.p1" = { via = "sim" }\n', encoding="utf-8")
        with redirect_stdout(out):
            self.assertEqual(main(["apply", "--auto", str(folder / "lab.toml")]), 0)
        self.assertIn("station ready", out.getvalue())

    def test_command_line_exit_codes(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "ok.toml").write_text('channels = "tests.test_station:Lines"\n[interfaces]\n'
                                        '"rs422.p1" = { via = "sim" }\n"rs485.p2" = { via = "sim" }\n'
                                        '"ethernet.p1" = { via = "sim" }\n', encoding="utf-8")
        (folder / "bad.toml").write_text('[interfaces]\n"rs422.p1" = { via = "modem" }\n', encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.dict(os.environ):
            self.assertEqual(main(["check", str(folder / "ok.toml")]), 0)
            with mock.patch("sys.stderr", io.StringIO()):
                self.assertEqual(main(["check", str(folder / "bad.toml")]), 2)
        self.assertIn("station ready", out.getvalue())


if __name__ == "__main__":
    unittest.main()
