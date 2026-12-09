"""Station file: logical interfaces of the project -> drivers; checked before anything is opened."""

__author__ = "İsmail Baysal"

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from asl_testing import AdapterSet, Bench, FakeHttpComAdapter, SerialAdapter, UdpAdapter
from asl_testing.channel.channel import Channel, ChannelSet, EthernetChannel, Link, Mil1553Channel, Rs422Channel
from asl_testing.station import Route, Station, StationError
from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase


class Lines(ChannelSet):
    CONTROL = Rs422Channel(0)
    RS485 = Channel(link=Link.RS485, interface=1)
    DIAG = EthernetChannel(1)


def station(data, name="test"):
    return Station(name, data)


MOXA = {"type": "serial", "serial": "TA1234", "baudrate": 115200,
        "ports": {"p1": {"index": 1}, "p2": {"index": 2, "baudrate": 460800}}}
NET = {"type": "udp", "local": "0.0.0.0:5001", "remote": "10.0.0.5:5000"}


class StationFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def write(self, name, text):
        (self.folder / f"{name}.toml").write_text(text, encoding="utf-8")

    def test_load_and_local_is_laid_over(self):
        self.write("lab", 'bench = "lab"\n[adapters.moxa1]\ntype = "serial"\nbaudrate = 115200\n'
                          '[adapters.moxa1.ports]\np1 = { port = "COM5" }\n'
                          '[interfaces]\n"rs422.0" = { adapter = "moxa1", port = "p1" }\n')
        self.write("local", '[adapters.moxa1.ports]\np1 = { port = "COM9" }\n')
        st = Station.load("lab", self.folder)
        self.assertEqual(st.bench, "lab")
        self.assertEqual(st.route(Lines.CONTROL), Route("moxa1", "p1"))
        self.assertEqual(st.settings_of(Lines.CONTROL), {"baudrate": 115200, "port": "COM9"})   # port over adapter

    def test_missing_file_lists_the_stations(self):
        self.write("lab", "")
        with self.assertRaises(StationError) as ctx:
            Station.load("nope", self.folder)
        self.assertIn("lab", str(ctx.exception))

    def test_both_ways_of_writing_an_interface(self):
        self.write("lab", '[interfaces]\n"rs485.1" = "net"\n[interfaces.ethernet]\n1 = { adapter = "h" }\n')
        st = Station.load("lab", self.folder)
        self.assertEqual(st.route(Lines.RS485), Route("net"))
        self.assertEqual(st.route(Lines.DIAG), Route("h"))


class CheckTests(unittest.TestCase):
    def test_a_valid_station(self):
        station({"adapters": {"moxa1": MOXA, "net": NET},
                 "interfaces": {"rs422.0": {"adapter": "moxa1", "port": "p1"},
                                "rs485.1": {"adapter": "moxa1", "port": "p2"}, "ethernet.1": "net"}}
                ).check(Lines.all())

    def test_every_problem_in_one_error(self):
        st = station({"adapters": {
            "moxa1": {**MOXA, "speed": 9600},                               # unknown setting
            "can1": {"type": "can"},                                        # unknown type
            "bad": {"type": "serial", "ports": {"p1": {"baudrate": 9600}}},  # no port / serial number
        }, "interfaces": {
            "rs422.0": "moxa1",                                             # serial needs a port
            "rs485.1": {"adapter": "moxa1", "port": "p9"},                  # no such port
            "ethernet.7": "net",                                            # not in the project
            "rs232.0": {"adapter": "bad", "port": "p1"},
            "rs232.1": {"adapter": "nowhere"},                              # no such adapter
        }})
        extra = [Channel(link=Link.RS232, interface=0), Channel(link=Link.RS232, interface=1)]
        with self.assertRaises(StationError) as ctx:
            st.check(list(Lines.all()) + extra)
        text = str(ctx.exception)
        for part in ("serial does not take speed", "unknown type 'can'", "needs a port", "no port 'p9'",
                     "ethernet.7: the project has no such channel", "DIAG: interface ethernet.1 is not in",
                     "needs port", "no adapter 'nowhere'"):
            self.assertIn(part, text)

    def test_one_port_is_one_interface(self):
        st = station({"adapters": {"moxa1": MOXA}, "interfaces": {
            "rs422.0": {"adapter": "moxa1", "port": "p1"}, "rs485.1": {"adapter": "moxa1", "port": "p1"}}})
        with self.assertRaises(StationError) as ctx:
            st.check([Lines.CONTROL, Lines.RS485])
        self.assertIn("already used", str(ctx.exception))

    def test_port_mode_and_link_are_checked(self):
        moxa = {"type": "serial", "ports": {"p1": {"port": "COM5", "mode": "rs422"},
                                           "p2": {"port": "COM6", "mode": "rs485"}}}
        good = station({"adapters": {"moxa1": moxa}, "interfaces": {
            "rs422.0": {"adapter": "moxa1", "port": "p1"}, "rs485.1": {"adapter": "moxa1", "port": "p2"}}})
        good.check([Lines.CONTROL, Lines.RS485])                            # one Moxa, rs422 and rs485 ports
        adapters = good.adapters([Lines.CONTROL, Lines.RS485])
        self.assertEqual(adapters["moxa1"].ports[Lines.RS485].port, "COM6")
        wrong = station({"adapters": {"moxa1": moxa, "net": NET}, "interfaces": {
            "rs422.0": {"adapter": "moxa1", "port": "p2"}, "rs485.1": "net"}})
        with self.assertRaises(StationError) as ctx:
            wrong.check([Lines.CONTROL, Lines.RS485])
        self.assertIn("set to rs485, the channel is rs422", str(ctx.exception))
        self.assertIn("carries ethernet, not rs485", str(ctx.exception))

    def test_udp_ports_for_several_interfaces(self):
        net = {"type": "udp", "remote": "10.0.0.5:5000",
               "ports": {"a": {"local": "0.0.0.0:5001"}, "b": {"local": "0.0.0.0:5002"}}}
        st = station({"adapters": {"net": net}, "interfaces": {
            "ethernet.1": {"adapter": "net", "port": "a"}, "ethernet.2": {"adapter": "net", "port": "b"}}})
        diag2 = EthernetChannel(2)
        adapters = st.adapters([Lines.DIAG, diag2])
        self.assertIsInstance(adapters["net"], UdpAdapter)
        self.assertEqual(adapters["net"].ports[diag2].local, ("0.0.0.0", 5002))

    def test_unknown_link_and_bad_names(self):
        with self.assertRaises(StationError) as ctx:
            station({"interfaces": {"can.1": "h", "rs422.x": "h", "rs422.1": {"port": "p"}}})
        text = str(ctx.exception)
        self.assertIn("unknown link 'can'", text)
        self.assertIn("rs422.x", text)
        self.assertIn("rs422.1", text)

    def test_bad_udp_address(self):
        with self.assertRaises(StationError):
            station({"adapters": {"net": {"type": "udp", "local": "5001", "remote": "x:1"}},
                     "interfaces": {"ethernet.1": "net"}}).check([Lines.DIAG])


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
        st = station({"adapters": {
            "moxa": {"type": "serial", "ports": {"p1": {"port": "loop://"}}},
            "hc": {"type": "httpcom", "host": "h"},
            "net": {"type": "udp", "local": "127.0.0.1:0", "remote": "127.0.0.1:9"},
        }, "interfaces": {
            "rs422.0": {"adapter": "moxa", "port": "p1"},                   # CONTROL: serial
            "rs422.2": "hc",                                                # SER2: HttpCom
            "ethernet.1": "net",                                            # DIAG: UDP
        }})
        bench = StationBench(station=st).open()
        self.addCleanup(bench.close)
        self.assertIsInstance(bench.adapter, AdapterSet)
        self.assertIsInstance(bench.adapter.adapter_of(MyChannels.CONTROL), SerialAdapter)
        self.assertIsInstance(bench.adapter.adapter_of(MyChannels.DIAG), UdpAdapter)
        self.assertEqual(bench.httpcom_call, ([MyChannels.SER2], {"host": "h"}))
        self.assertIs(bench.station, st)

    def test_unmapped_channel_fails_before_open(self):
        bench = StationBench(station=station({"adapters": {"s": {"type": "sim"}}, "interfaces": {"rs422.0": "s"}}))
        with mock.patch.object(StationBench, "adapters") as adapters:
            with self.assertRaises(StationError):
                bench.open()
            adapters.assert_not_called()
        self.assertIsNone(bench.comm)

    def test_sim_driver_and_channels_from_the_messages(self):
        class FromMessages(StationBench):
            channels = None
        bench = FromMessages(station=station({"adapters": {"s": {"type": "sim"}},
                                              "interfaces": {"rs422.0": "s", "rs422.2": "s", "ethernet.1": "s"}}))
        self.assertEqual(set(bench.project_channels()), set(MyChannels.all()))
        bench.open()
        self.addCleanup(bench.close)
        self.assertIsInstance(bench.adapter, FakeHttpComAdapter)          # one driver: no set

    def test_selected_by_the_environment(self):
        folder = tempfile.mkdtemp()
        Path(folder, "envlab.toml").write_text('[adapters.s]\ntype = "sim"\n[interfaces]\n"rs422.0" = "s"\n'
                                               '"rs422.2" = "s"\n"ethernet.1" = "s"\n', encoding="utf-8")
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
