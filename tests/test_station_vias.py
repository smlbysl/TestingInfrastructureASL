"""Adapters are added without changing the library: a @via registration (one file in station/vias/) or
via = "module:Class" / "module:function" in the station file."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing.adapter.base import Adapter
from asl_testing.channel.channel import Channel, ChannelSet
from asl_testing.station import Station, StationError, find_via, status, via
from asl_testing.station.via import load_builtin


class Lines(ChannelSet):
    CONTROL = Channel("rs422.p1")
    BUS = Channel("rs485.p2")


def station(interfaces):
    return Station("test", {"interfaces": interfaces})


# ---------------------------------------------------------------- adapters the station file names ("tests.test_station_vias:...")

class CardAdapter(Adapter):
    """An adapter outside the library; nothing registers it. lines: {Channel: settings of its line}."""
    station_keys = ("device", "baudrate")
    station_links = ("rs422", "rs485")

    def __init__(self, lines):
        super().__init__()
        self.lines = dict(lines)

    def send(self, channel, wire):
        return None

    def receive(self, channel):
        return None

    @staticmethod
    def check_line(channel, line):
        return [] if "device" in line else ["card needs device"]

    @staticmethod
    def line_place(channel, line):
        return ("card", line["device"])

    @staticmethod
    def line_status(channel, line):
        return line["device"].startswith("card"), line["device"]


class AnyAdapter(CardAdapter):
    """No station_keys / station_links / hooks: any setting, any link."""
    station_keys = None
    station_links = None
    check_line = line_place = line_status = None


def build_any(lines, station, bench):
    return AnyAdapter(lines)


@via("tcard", keys=("device",), links=("rs422",))
class RegisteredCard(CardAdapter):
    pass


# ---------------------------------------------------------------- tests

class TestBuiltIn(unittest.TestCase):
    def test_every_file_of_vias_is_loaded(self):
        self.assertLessEqual({"serial", "udp", "httpcom", "sim"}, set(load_builtin()))

    def test_old_imports_still_work(self):
        from asl_testing.station import VIAS
        from asl_testing.station.via import VIAS as VIAS2, serial_port, udp_settings
        self.assertIs(VIAS, VIAS2)
        self.assertEqual(serial_port({"com": "COM5"}).device(), "COM5")
        self.assertEqual(udp_settings({"ip": "1.2.3.4", "port": 1, "local_port": 2}).local, ("0.0.0.0", 2))


class TestRegistered(unittest.TestCase):
    def test_a_registered_class_is_a_via_by_name(self):
        st = station({"rs422.p1": {"via": "tcard", "device": "card0"}})
        adapters = st.adapters([Lines.CONTROL])
        self.assertIsInstance(adapters["tcard"], RegisteredCard)
        self.assertEqual(adapters["tcard"].lines, {Lines.CONTROL: {"device": "card0"}})

    def test_its_keys_and_links_are_checked(self):
        with self.assertRaises(StationError) as e:
            station({"rs422.p1": {"via": "tcard", "device": "a", "speed": 1},
                     "rs485.p2": {"via": "tcard", "device": "b"}}).check(list(Lines.all()))
        self.assertIn("tcard does not take speed", str(e.exception))
        self.assertIn("tcard carries rs422, not rs485", str(e.exception))

    def test_a_registered_class_named_by_module_keeps_its_registration(self):
        kind = find_via("tests.test_station_vias:RegisteredCard")
        self.assertEqual(kind.keys, frozenset({"device"}))


class TestModuleClass(unittest.TestCase):
    SPEC = "tests.test_station_vias:CardAdapter"

    def test_class_outside_the_library(self):
        st = station({"rs422.p1": {"via": self.SPEC, "device": "card0", "baudrate": 9600},
                      "rs485.p2": {"via": self.SPEC, "device": "card1"}})
        adapters = st.adapters(list(Lines.all()))
        adapter = adapters[self.SPEC]
        self.assertIsInstance(adapter, CardAdapter)
        self.assertEqual(adapter.lines, {Lines.CONTROL: {"device": "card0", "baudrate": 9600},
                                         Lines.BUS: {"device": "card1"}})

    def test_its_class_settings_and_hooks_are_used(self):
        with self.assertRaises(StationError) as e:
            station({"rs422.p1": {"via": self.SPEC, "baudrate": 1, "speed": 2},
                     "rs485.p2": {"via": self.SPEC, "baudrate": 1}}).check(list(Lines.all()))
        self.assertIn("does not take speed", str(e.exception))
        self.assertIn("rs485.p2: card needs device", str(e.exception))
        with self.assertRaises(StationError) as e:
            station({"rs422.p1": {"via": self.SPEC, "device": "c"},
                     "rs485.p2": {"via": self.SPEC, "device": "c"}}).check(list(Lines.all()))
        self.assertIn("the same", str(e.exception))

    def test_without_settings_any_key_and_link(self):
        spec = "tests.test_station_vias:AnyAdapter"
        st = station({"rs422.p1": {"via": spec, "whatever": 1}, "rs485.p2": {"via": spec}})
        self.assertIsInstance(st.adapters(list(Lines.all()))[spec], AnyAdapter)

    def test_build_function(self):
        spec = "tests.test_station_vias:build_any"
        st = station({"rs422.p1": {"via": spec, "x": 1}})
        self.assertIsInstance(st.adapters([Lines.CONTROL])[spec], AnyAdapter)

    def test_bad_names_are_problems_of_the_check(self):
        with self.assertRaises(StationError) as e:
            station({"rs422.p1": {"via": "tests.test_station_vias:Nothing"},
                     "rs485.p2": {"via": "nosuch"}}).check(list(Lines.all()))
        self.assertIn("cannot import tests.test_station_vias:Nothing", str(e.exception))
        self.assertIn("unknown via 'nosuch'", str(e.exception))
        with self.assertRaises(StationError) as e:
            station({"rs422.p1": {"via": "tests.test_station_vias:Lines"}}).check([Lines.CONTROL])
        self.assertIn("is not an Adapter", str(e.exception))

    def test_the_station_tool_uses_its_status_hook(self):
        st = Station("test", {"interfaces": {"rs422.p1": {"via": self.SPEC, "device": "card0"},
                                             "rs485.p2": {"via": self.SPEC, "device": "x1"}},
                              "channels": "tests.test_station_vias:Lines"})
        items = {i.what: i for i in status(st)}
        self.assertTrue(items[f"rs422.p1 {self.SPEC}"].ok)
        self.assertFalse(items[f"rs485.p2 {self.SPEC}"].ok)


if __name__ == "__main__":
    unittest.main()
