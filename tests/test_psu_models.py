"""Other power-supply models (Genesys, N5700, any SCPI supply) through their emulators, and how the station file
finds a model: by its file name in asl_testing/psu, or "module:Class" for a model outside the library."""

__author__ = "İsmail Baysal"

import importlib.util
import sys
import unittest

from asl_testing.psu import (EmulatorTransport, Genesys, GenesysEmulator, N5700, Psu, PsuError, Reading,
                             ScpiEmulator, ScpiPsu, Setting, check_power, make_psu)
from asl_testing.psu.base import PSU_TYPES, model_names, psu_class
from asl_testing.psu.sim import SimPsu


class BenchTopPsu(SimPsu):
    """A model written outside the library (here: in a test module)."""


class ScpiTests(unittest.TestCase):
    def test_commands_and_answers(self):
        emulator = ScpiEmulator(max_voltage=30)
        psu = ScpiPsu(EmulatorTransport(emulator), max_voltage=30, max_current=5)
        psu.set_ovp(1, 25)
        psu.set_voltage(1, 12)
        psu.set_current(1, 2)
        self.assertEqual(emulator.commands[:4], ["VOLT:PROT:LEV 25.000", "VOLT 12.000", "VOLT?", "CURR?"])
        emulator.load = 10.0
        psu.output(True)
        self.assertTrue(psu.is_on(1))
        self.assertEqual(psu.measure(1), Reading(12.0, 1.2))
        self.assertIn("OUTP:STAT ON", emulator.commands)
        with self.assertRaises(PsuError):
            psu.set_voltage(1, 31)                                          # checked before sending
        with self.assertRaises(PsuError):                                   # refused: above the OVP margin
            psu.set_voltage(1, 24.5)

    def test_long_forms_and_on_off_answers(self):
        emulator = ScpiEmulator(on_answer=("ON", "OFF"))
        self.assertIsNone(emulator.handle("SOURce:VOLTage:LEVel 5;:OUTPut:STATe ON"))
        self.assertEqual(emulator.handle("VOLT?"), "5.000")
        self.assertEqual(emulator.handle("OUTP?"), "ON")


class GenesysTests(unittest.TestCase):
    def test_ratings_come_from_the_model(self):
        psu = make_psu({"type": "genesys", "model": "GEN60-40", "host": "10.0.0.6"})
        self.assertEqual((psu.max_voltage, psu.max_current, psu.transport.port, psu.protocol),
                         (60.0, 40.0, 8003, "scpi"))
        self.assertEqual(psu.transport.terminator, "\n")
        self.assertIn("voltage 61 out of range (0..60.0)", "\n".join(check_power(
            {"type": "genesys", "host": "h", "output": {"1": {"voltage": 61}}})))
        self.assertIn("GEN<V>-<A>", check_power({"type": "genesys", "host": "h", "model": "X"})[0])

    def test_lan_scpi(self):
        emulator = ScpiEmulator("LAMBDA,GEN60-40,S/N:1,1U:1.0-LAN:1.0", max_voltage=60, on_answer=("ON", "OFF"))
        host, port = emulator.serve()
        self.addCleanup(emulator.close)
        psu = make_psu({"type": "genesys", "host": host, "port": port})
        self.addCleanup(psu.close)
        psu.set_voltage(1, 28)
        psu.set_current(1, 3)
        psu.output(True)
        self.assertEqual((psu.settings(1), psu.is_on(1)), (Setting(28.0, 3.0), True))
        self.assertIn("GEN60-40", psu.identify())

    def test_serial_protocol_addresses_first_and_needs_ok(self):
        emulator = GenesysEmulator(address=6)
        psu = Genesys(EmulatorTransport(emulator), protocol="gen", address=6)
        psu.set_voltage(1, 24)
        psu.set_current(1, 2)
        emulator.load = 4.0                                                  # 6 A wanted: limited to 2 A
        psu.output(True)
        self.assertEqual(emulator.commands[:3], ["ADR 6", "PV 24.000", "PV?"])
        self.assertEqual((psu.is_on(1), psu.measure(1)), (True, Reading(8.0, 2.0)))
        self.assertEqual(psu.identify(), "LAMBDA,GEN60-40")
        with self.assertRaises(PsuError) as caught:                          # voltage above the OVP margin
            psu.set_ovp(1, 25.0)
        self.assertIn("E04", str(caught.exception))

    def test_wrong_address_is_not_answered(self):
        psu = Genesys(EmulatorTransport(GenesysEmulator(address=6)), protocol="gen", address=7)
        with self.assertRaises(PsuError):
            psu.identify()

    @unittest.skipUnless(importlib.util.find_spec("serial"), "needs pyserial")
    def test_serial_ends_lines_with_cr(self):
        emulator = GenesysEmulator(address=3)
        host, port = emulator.serve()                                        # lines end with "\r"
        self.addCleanup(emulator.close)
        psu = make_psu({"type": "genesys", "transport": "serial", "com": f"socket://{host}:{port}",
                        "baudrate": 19200, "address": 3})
        self.addCleanup(psu.close)
        self.assertEqual((psu.protocol, psu.transport.terminator), ("gen", "\r"))
        psu.set_voltage(1, 5)
        self.assertEqual(psu.settings(1).voltage, 5.0)


class N5700Tests(unittest.TestCase):
    def test_model_and_lan(self):
        emulator = ScpiEmulator("EMULATOR,N5765A,0,A.00", max_voltage=30)
        host, port = emulator.serve()
        self.addCleanup(emulator.close)
        psu = make_psu({"type": "n5700", "host": host, "port": port})
        self.addCleanup(psu.close)
        self.assertEqual((psu.max_voltage, psu.max_current), (30.0, 50.0))
        psu.set_voltage(1, 12.5)
        psu.output(True)
        self.assertTrue(psu.is_on(1))
        self.assertIn("OUTP ON", emulator.commands)
        self.assertEqual(make_psu({"type": "n5700", "host": "h"}).transport.port, 5025)

    def test_other_model_needs_its_ratings(self):
        self.assertIn("give max_voltage", "\n".join(str(e) for e in [_error(lambda: N5700(model="N5799A"))]))
        self.assertEqual(N5700(model="N5799A", max_voltage=10, max_current=1).max_voltage, 10.0)
        self.assertIn("voltage 40 out of range", check_power(
            {"type": "n5700", "host": "h", "output": {"1": {"voltage": 40}}})[0])


class FindingModelsTests(unittest.TestCase):
    def test_module_and_class(self):
        name = f"{__name__}:BenchTopPsu"
        psu = make_psu({"type": name, "outputs": 1})
        self.assertIsInstance(psu, BenchTopPsu)
        self.assertEqual(check_power({"type": name}), [])
        for wrong in (f"{__name__}:Nothing", "no_such_module:X", f"{__name__}:ScpiTests"):
            with self.subTest(wrong):
                self.assertTrue(check_power({"type": wrong}))

    def test_a_model_file_is_found_by_its_name(self):
        module = sys.modules.pop("asl_testing.psu.n5700")                    # as if never imported
        PSU_TYPES.pop("n5700")
        self.addCleanup(PSU_TYPES.__setitem__, "n5700", N5700)
        self.addCleanup(sys.modules.__setitem__, "asl_testing.psu.n5700", module)
        self.assertTrue(issubclass(psu_class({"type": "n5700"}), Psu))
        self.assertIn("genesys", model_names())
        self.assertNotIn("transport", model_names())


def _error(call):
    try:
        call()
    except PsuError as error:
        return error
    return None


if __name__ == "__main__":
    unittest.main()
