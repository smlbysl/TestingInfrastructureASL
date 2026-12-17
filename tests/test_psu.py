"""Power supplies: the model-independent interface, the CPX400DP driver (through its emulator, in memory and over
TCP), the [power] section of a station file, bench.power (values from the file written at open)."""

__author__ = "İsmail Baysal"

import unittest

from asl_testing.bench.manual import ManualPower

from asl_testing import Bench, PsuPower, Station
from asl_testing.psu import (Cpx400dp, CpxEmulator, EmulatorTransport, PsuError, Reading, Setting, SimPsu,
                             TcpTransport, check_power, make_psu)
from asl_testing.psu.cpx400dp import number
from pathlib import Path

from projects.example_project.channels import MyChannels
from projects.example_project.header import ProjectBase

ROOT = Path(__file__).resolve().parent.parent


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

    def test_open_writes_the_values_and_switches_nothing_on(self):
        self.power.open()
        self.assertEqual((self.psu.settings(1), self.psu.settings(2)), (Setting(28.0, 1.5), Setting(12.0, 0.5)))
        self.assertEqual((self.psu.is_on(1), self.psu.is_on(2)), (False, False))

    def test_outputs_switched_in_order(self):
        self.power.open()
        self.psu.log.clear()
        self.power.on()
        self.power.off()
        self.assertEqual(self.psu.log, ["OP1 1", "OP2 1", "OP2 0", "OP1 0"])
        self.assertFalse(self.power.is_on)

    def test_set_one_output_or_the_switched_ones(self):
        self.power.open()
        self.power.set(voltage=24.0, output=1)
        self.power.set(current=0.2)
        self.assertEqual((self.psu.settings(1), self.psu.settings(2)), (Setting(24.0, 0.2), Setting(12.0, 0.2)))

    def test_measure(self):
        self.power.open()
        self.psu.load[1] = 28.0
        self.power.on()
        self.assertEqual(self.power.measure(1), {1: Reading(28.0, 1.0)})


class BenchPowerTests(unittest.TestCase):
    LINE = {"rs422.p0": {"via": "sim", "protocol": "rs422", "interface": 0}}

    def bench(self, power):
        station = Station.from_dict({"interfaces": self.LINE, "power": power})
        return Bench(station, MyChannels, [ProjectBase])

    def test_power_of_the_station_file(self):
        bench = self.bench({"type": "sim", "switch": [2], "output": {"2": {"voltage": 12.0, "current": 0.5}}})
        self.assertEqual(bench.power.psu.settings(2).voltage, 0.0)                # nothing written before open
        with bench:
            self.assertIsInstance(bench.power, PsuPower)
            self.assertEqual(bench.power.psu.settings(2), Setting(12.0, 0.5))
            self.assertFalse(bench.power.psu.is_on(2))                           # open switches nothing on
            bench.power.on()
            bench.power.set(voltage=9.0)
            self.assertEqual(bench.power.psu.settings(2).voltage, 9.0)
            self.assertTrue(bench.power.psu.is_on(2))

    def test_no_power_section_no_power(self):
        bench = Bench(Station.from_dict({"interfaces": self.LINE}), MyChannels, [ProjectBase])
        self.assertIsInstance(bench.power, ManualPower)                 # the operator switches the device

    def test_wrong_power_section_fails_before_anything_opens(self):
        for power in ({"type": "cpx400dp"}, {"type": "acme"}, {"type": "sim", "output": {"9": {"voltage": 1}}}):
            with self.subTest(power=power), self.assertRaises(ValueError):
                self.bench(power)

    def test_sim_station_has_a_sim_supply(self):
        bench = Bench(ROOT / "stations" / "sim.toml", MyChannels, [ProjectBase])
        self.assertIsInstance(bench.power.psu, SimPsu)

    def test_lab_station_power_section_is_valid(self):
        station = Station.load(ROOT / "stations" / "lab1.toml")
        self.assertEqual(check_power(station.power_settings), [])


if __name__ == "__main__":
    unittest.main()
