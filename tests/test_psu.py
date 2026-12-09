"""Power supplies: the model-independent interface, the CPX400DP driver (through its emulator, in memory and over
TCP), the [power] section of a station file, bench.power (values from the file, a test's changes go back)."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing import Bench, PsuPower
from asl_testing.psu import (Cpx400dp, CpxEmulator, EmulatorTransport, PsuError, Reading, Setting, SimPsu,
                             TcpTransport, check_power, make_psu)
from asl_testing.psu.cpx400dp import number
from asl_testing.station import Station, status
from asl_testing.station.tool import apply
from projects.example_project.header import ProjectBase


def cpx():
    emulator = CpxEmulator()
    return Cpx400dp(transport=EmulatorTransport(emulator)), emulator


class Cpx400dpTests(unittest.TestCase):
    def test_answers(self):
        self.assertEqual(number("V1 12.00"), 12.0)
        self.assertEqual(number("12.00V"), 12.0)
        self.assertEqual(number("0.500A"), 0.5)
        with self.assertRaises(PsuError):
            number("")

    def test_set_and_read(self):
        psu, emulator = cpx()
        psu.set_voltage(1, 28)
        psu.set_current(1, 1.5)
        psu.set_ovp(1, 30)
        self.assertEqual(psu.settings(1), Setting(28.0, 1.5))
        self.assertEqual(emulator.commands[:2], ["V1 28.000", "V1?"])           # set, then read back
        self.assertIn("OVP1 30.000", emulator.commands)
        self.assertIn("CPX400DP", psu.identify())

    def test_outputs_and_measure(self):
        psu, emulator = cpx()
        psu.set_voltage(1, 12)
        psu.set_current(1, 2)
        emulator.load[1] = 10.0                                                  # 1.2 A: constant voltage
        self.assertEqual(psu.measure(1), Reading(0.0, 0.0))
        psu.output(True, 1)
        self.assertEqual((psu.is_on(1), psu.is_on(2)), (True, False))
        self.assertEqual(psu.measure(1), Reading(12.0, 1.2))
        psu.set_current(1, 0.5)                                                  # limit: constant current
        self.assertEqual(psu.measure(1), Reading(5.0, 0.5))
        psu.output(False)                                                        # every output: OPALL 0
        self.assertIn("OPALL 0", emulator.commands)
        self.assertFalse(psu.is_on(1))

    def test_limits_and_outputs_are_checked_before_sending(self):
        psu, emulator = cpx()
        for call in (lambda: psu.set_voltage(1, 61), lambda: psu.set_current(2, 21), lambda: psu.output(True, 3),
                     lambda: psu.measure(0)):
            with self.subTest(), self.assertRaises(PsuError):
                call()
        self.assertEqual(emulator.commands, [])

    def test_a_setting_that_did_not_take_is_an_error(self):
        psu, emulator = cpx()
        emulator._one = lambda c, one=emulator._one: None if c.startswith("V1 ") else one(c)   # ignores V1
        with self.assertRaises(PsuError) as caught:
            psu.set_voltage(1, 5)
        self.assertIn("the supply reads 0.0", str(caught.exception))

    def test_over_tcp_like_the_lan_socket(self):
        emulator = CpxEmulator()
        host, port = emulator.serve()
        self.addCleanup(emulator.close)
        psu = make_psu({"type": "cpx400dp", "host": host, "port": port})
        self.addCleanup(psu.close)
        self.assertIsInstance(psu.transport, TcpTransport)
        psu.set_voltage(2, 3.3)
        psu.output(True, 2)
        self.assertEqual((psu.settings(2).voltage, psu.is_on(2)), (3.3, True))

    def test_no_supply_there(self):
        psu = make_psu({"type": "cpx400dp", "host": "127.0.0.1", "port": 1, "timeout": 0.5})
        with self.assertRaises(PsuError) as caught:
            psu.identify()
        self.assertIn("cannot connect", str(caught.exception))


class PowerSectionTests(unittest.TestCase):
    def test_problems(self):
        self.assertIn("unknown", check_power({"type": "acme"})[0])
        problems = check_power({"type": "cpx400dp", "com": "COM1", "switch": [3],
                                "output": {"1": {"voltage": 70, "speed": 1}, "4": {}}})
        text = "\n".join(problems)
        for part in ("needs host", "does not take com", "no output 3", "voltage 70 out of range", "speed",
                     "[power.output.4]: no such output"):
            self.assertIn(part, text)
        self.assertEqual(check_power({"type": "cpx400dp", "transport": "serial", "com": "COM7"}), [])
        self.assertEqual(check_power({"type": "sim", "outputs": 3, "switch": [3]}), [])

    def test_transport_is_a_setting(self):
        psu = make_psu({"type": "cpx400dp", "transport": "serial", "com": "COM7", "baudrate": 9600})
        self.assertEqual(str(psu.transport), "serial COM7")
        self.assertEqual(make_psu({"type": "cpx400dp", "host": "10.0.0.5"}).transport.port, 9221)


class PsuPowerTests(unittest.TestCase):
    def setUp(self):
        self.psu = SimPsu(outputs=2)
        self.power = PsuPower(self.psu, outputs=[1, 2], off_time=0, defaults={
            1: {"voltage": 28.0, "current": 1.5}, 2: {"voltage": 12.0, "current": 0.5}})

    def test_defaults_are_written_and_outputs_switched_in_order(self):
        self.assertEqual(self.psu.settings(1), Setting(28.0, 1.5))
        self.psu.log.clear()
        self.power.on()
        self.power.off()
        self.assertEqual(self.psu.log, ["OP1 1", "OP2 1", "OP2 0", "OP1 0"])

    def test_a_test_changes_values_and_they_go_back(self):
        self.power.begin_test()
        self.power.set(voltage=24.0, output=1)
        self.power.set(current=0.2)                                     # every switched output
        self.assertEqual(self.psu.settings(1), Setting(24.0, 0.2))
        self.power.end_test()
        self.assertEqual((self.psu.settings(1), self.psu.settings(2)), (Setting(28.0, 1.5), Setting(12.0, 0.5)))

    def test_class_values_stay_for_its_tests_and_reset_puts_the_file_back(self):
        self.power.reset()
        self.power.set(voltage=20.0, output=1)                          # setUpClass of a reset = "class" class
        self.power.begin_test()
        self.power.set(voltage=5.0, output=1)
        self.power.end_test()
        self.assertEqual(self.psu.settings(1).voltage, 20.0)            # back to the class value
        self.power.reset()
        self.assertEqual(self.psu.settings(1).voltage, 28.0)            # next class: the station file

    def test_measure(self):
        self.psu.load[1] = 28.0
        self.power.on()
        self.assertEqual(self.power.measure(1), {1: Reading(28.0, 1.0)})


class BenchPowerTests(unittest.TestCase):
    def station(self, power):
        return Station("p", {"project": "projects.example_project.header:ProjectBase",
                             "channels": "projects.example_project.channels:MyChannels",
                             "interfaces": {"rs422.0": {"via": "sim"}, "ethernet.1": {"via": "sim"},
                                            "rs422.2": {"via": "sim"}},
                             "power": power})

    def test_power_of_the_station_file(self):
        bench = Bench(station=self.station({"type": "sim", "switch": [2], "output": {"2": {"voltage": 12.0}}}))
        bench.projects = [ProjectBase]
        bench.open()
        self.addCleanup(bench.close)
        self.assertIsInstance(bench.power, PsuPower)
        self.assertEqual(bench.power.psu.settings(2).voltage, 12.0)
        bench.reset()
        bench.power.on()
        bench.power.set(voltage=9.0)
        self.assertEqual(bench.power.psu.measure(2).voltage, 9.0)
        bench.end_test()
        self.assertEqual(bench.power.psu.settings(2).voltage, 12.0)

    def test_wrong_power_section_stops_before_opening(self):
        from asl_testing.station import StationError
        with self.assertRaises(StationError):
            Bench(station=self.station({"type": "cpx400dp"})).open()


class StationToolPowerTests(unittest.TestCase):
    def test_status_and_apply_set_the_values_without_switching(self):
        emulator = CpxEmulator()
        host, port = emulator.serve()
        self.addCleanup(emulator.close)
        st = Station("p", {"channels": "tests.test_station:Lines",
                           "interfaces": {"rs422.p1": {"via": "sim"}, "rs485.p2": {"via": "sim"},
                                          "ethernet.p1": {"via": "sim"}},
                           "power": {"type": "cpx400dp", "host": host, "port": port,
                                     "output": {"1": {"voltage": 28.0, "current": 1.5}}}})
        items = {i.what: i for i in status(st)}
        self.assertIn("CPX400DP", items["power"].detail)
        self.assertFalse(items["power output 1"].ok)
        self.assertEqual(apply(st, log=lambda text: None), [])
        self.assertEqual((emulator.state[1].voltage, emulator.state[1].current, emulator.state[1].on),
                         (28.0, 1.5, False))


if __name__ == "__main__":
    unittest.main()
