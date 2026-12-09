"""unittest: aynı testler, istasyonu ortam değişkeni seçer.

    python -m unittest discover -s tests                        sim_a
    ASL_STATION=sim_b python -m unittest discover -s tests       (Windows: set ASL_STATION=sim_b)
"""

import time
import unittest

from asl_testing import NotInVariant, marks, variant
from asl_testing.bench import shared_bench
from asl_testing.dut import State


class SignalsTestCase(unittest.TestCase):
    """Bench koşu boyunca bir kez açılır; her test reset ile başlar, end_test ile biter.
    @variant'ı marks.apply uygular (başka variant: SKIP)."""

    @classmethod
    def setUpClass(cls):
        cls.bench = shared_bench()
        cls.signals = cls.bench.signals
        cls.dut = cls.bench.dut

    def setUp(self):
        self.bench.reset()
        self.addCleanup(self.bench.end_test)
        marks.apply(self.bench, getattr(self, self._testMethodName), type(self))
        self.dut.ensure(State.OPERATIONAL)


class CommonTests(SignalsTestCase):
    def test_operational(self):
        rec = self.signals.status.wait(mode=2, since="test", timeout=2.0)
        self.assertTrue(rec)
        self.assertEqual(rec.value.pbit, 1)
        self.assertLess(max(rec.value.temps), 850)

    def test_first_time_in_history(self):
        self.dut.power_cycle(off_time=0.1)
        self.assertTrue(self.signals.status.wait(mode=2, timeout=2.0))
        first1 = self.signals.status.history.first(mode=1)
        self.assertIsNotNone(first1)

    def test_command(self):
        self.assertTrue(self.signals.command.set(mode_req=5, nav_ref={"lat": 7}))
        rec = self.signals.status.wait(submode=5, timeout=1.0)
        self.assertEqual(rec.value.nav.lat, 7)

    def test_ibit(self):
        self.assertTrue(self.dut.run_ibit(timeout=2.0).passed)


class VariantTests(SignalsTestCase):
    @variant("A")
    def test_serial_number(self):
        self.assertEqual(self.signals.status.value.serial, b"SN-000123")

    @variant("B")
    def test_serial_not_in_b(self):
        with self.assertRaises(NotInVariant):
            self.signals.status.value.serial

    @variant("B")
    def test_one_record_per_cycle(self):
        mark = self.signals.status.mark()
        time.sleep(0.3)
        records = self.signals.status.history.since(mark)[2:]      # başlangıçta yarım kalmış çevrim hariç
        self.assertTrue(records and all(r.complete for r in records))


if __name__ == "__main__":
    unittest.main()
