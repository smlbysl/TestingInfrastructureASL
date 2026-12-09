"""Station file: logical interfaces of the project -> drivers; checked before anything is opened."""

__author__ = "İsmail Baysal"

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from asl_testing import AdapterSet, Bench, FakeHttpComAdapter, SerialAdapter, UdpAdapter
from asl_testing.channel.channel import Channel, ChannelSet, EthernetChannel, Link, Mil1553Channel, Rs422Channel
from asl_testing.station import Station, StationError
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lines(ChannelSet):
    CONTROL = Rs422Channel(0)
    RS485 = Channel(link=Link.RS485, interface=1)
    DIAG = EthernetChannel(1)


def station(data, name="test"):
    return Station(name, data)


class StationFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def write(self, name, text):
        (self.folder / f"{name}.toml").write_text(text, encoding="utf-8")

    def test_load_and_local_is_laid_over(self):
        self.write("lab", 'bench = "lab"\n[services.httpcom]\nhost = "10.0.0.1"\nport = 80\n'
                          '[interfaces]\n"rs422.0" = { port = "COM5", baudrate = 115200 }\n')
        self.write("local", '[interfaces]\n"rs422.0" = { port = "COM9" }\n[services.httpcom]\nhost = "10.0.0.2"\n')
        st = Station.load("lab", self.folder)
        self.assertEqual(st.bench, "lab")
        self.assertEqual(st.services["httpcom"], {"host": "10.0.0.2", "port": 80})
        self.assertEqual(st.interface(Lines.CONTROL), {"driver": "serial", "port": "COM9", "baudrate": 115200})

    def test_missing_file_lists_the_stations(self):
        self.write("lab", "")
        with self.assertRaises(StationError) as ctx:
            Station.load("nope", self.folder)
        self.assertIn("lab", str(ctx.exception))

    def test_both_ways_of_writing_an_interface(self):
        self.write("lab", '[interfaces]\n"rs485.1" = { port = "COM6" }\n[interfaces.ethernet]\n'
                          '1 = "httpcom"\n')
        st = Station.load("lab", self.folder)
        self.assertEqual(st.interface(Lines.RS485)["driver"], "serial")     # serial link: serial by default
        self.assertEqual(st.interface(Lines.DIAG), {"driver": "httpcom"})


class CheckTests(unittest.TestCase):
    def test_a_valid_station(self):
        station({"interfaces": {"rs422.0": {"port": "COM5"}, "rs485.1": {"serial": "TA1", "index": 2},
                                "ethernet.1": {"local": "0.0.0.0:5001", "remote": "10.0.0.5:5000"}}}
                ).check(Lines.all())

    def test_every_problem_in_one_error(self):
        st = station({"interfaces": {
            "rs422.0": {"port": "COM5", "speed": 9600},                     # unknown setting
            "rs485.1": {"driver": "can"},                                   # unknown driver
            "ethernet.7": "httpcom",                                        # not in the project
            "rs232.0": {"baudrate": 9600},                                  # no port
        }})
        with self.assertRaises(StationError) as ctx:
            st.check(list(Lines.all()) + [Channel(link=Link.RS232, interface=0)])
        text = str(ctx.exception)
        for part in ("speed", "unknown driver 'can'", "ethernet.7: the project has no such channel",
                     "DIAG: interface ethernet.1 is not in the station file", "needs port"):
            self.assertIn(part, text)

    def test_unknown_link_and_bad_names(self):
        with self.assertRaises(StationError) as ctx:
            station({"interfaces": {"can.1": "httpcom", "rs422.x": "httpcom"}})
        self.assertIn("unknown link 'can'", str(ctx.exception))
        self.assertIn("rs422.x", str(ctx.exception))

    def test_mil1553_needs_a_driver(self):
        with self.assertRaises(StationError):
            station({"interfaces": {"mil1553.1": {}}}).check([Mil1553Channel(1)])

    def test_bad_udp_address(self):
        with self.assertRaises(StationError):
            station({"interfaces": {"ethernet.1": {"local": "5001", "remote": "x:1"}}}).check([Lines.DIAG])


class StationBench(Bench):
    projects = [ProjectBase]
    channels = MyChannels

    def default_rules(self):
        return []

    def create_httpcom(self, channels, settings):
        self.httpcom_call = (channels, settings)
        return FakeHttpComAdapter(channels=channels)


class BenchFromStationTests(unittest.TestCase):
    def test_adapters_from_the_station_file(self):
        st = station({"services": {"httpcom": {"host": "h"}}, "interfaces": {
            "rs422.0": {"port": "loop://"},                                 # CONTROL: serial
            "rs422.2": "httpcom",                                           # SER2: HttpCom
            "ethernet.1": {"local": "127.0.0.1:0", "remote": "127.0.0.1:9"},   # DIAG: UDP
        }})
        bench = StationBench(station=st).open()
        self.addCleanup(bench.close)
        self.assertIsInstance(bench.adapter, AdapterSet)
        self.assertIsInstance(bench.adapter.adapter_of(MyChannels.CONTROL), SerialAdapter)
        self.assertIsInstance(bench.adapter.adapter_of(MyChannels.DIAG), UdpAdapter)
        self.assertEqual(bench.httpcom_call, ([MyChannels.SER2], {"host": "h"}))
        self.assertIs(bench.station, st)

    def test_unmapped_channel_fails_before_open(self):
        bench = StationBench(station=station({"interfaces": {"rs422.0": "sim"}}))
        with mock.patch.object(StationBench, "adapters") as adapters:
            with self.assertRaises(StationError):
                bench.open()
            adapters.assert_not_called()
        self.assertIsNone(bench.comm)

    def test_sim_driver_and_channels_from_the_messages(self):
        class FromMessages(StationBench):
            channels = None
        bench = FromMessages(station=station({"interfaces": {"rs422.0": "sim", "rs422.2": "sim",
                                                              "ethernet.1": "sim"}}))
        self.assertEqual(set(bench.project_channels()), set(MyChannels.all()))
        bench.open()
        self.addCleanup(bench.close)
        self.assertIsInstance(bench.adapter, FakeHttpComAdapter)          # one driver: no set

    def test_selected_by_the_environment(self):
        folder = tempfile.mkdtemp()
        Path(folder, "envlab.toml").write_text('[interfaces]\n"rs422.0" = "sim"\n"rs422.2" = "sim"\n'
                                               '"ethernet.1" = "sim"\n', encoding="utf-8")
        with mock.patch.dict(os.environ, {"ASL_STATION": "envlab", "ASL_STATIONS": folder}):
            bench = StationBench().open()
        self.addCleanup(bench.close)
        self.assertEqual(bench.station.name, "envlab")

    def test_repository_station_files_fit_the_example_project(self):
        root = Path(__file__).resolve().parent.parent / "stations"
        for name in ("lab1", "lab2"):
            with self.subTest(name=name):
                st = Station.load(name, root)
                self.assertEqual(st.bench, name)
                st.check(MyChannels.all())


if __name__ == "__main__":
    unittest.main()
