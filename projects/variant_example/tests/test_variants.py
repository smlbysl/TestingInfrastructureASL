"""The same tests on every variant, with the common names; @variant marks the ones for some variants only."""

__author__ = "İsmail Baysal"

import time

from asl_testing import after_event, variant, verify_equal, verify_less, verify_true, verify_wait


def test_boot_time(bench):
    bench.dut.restart()
    bench.dut.ensure()
    verify_less(bench.dut.last_boot.to_ready, bench.values.boot_time, "Boot time")


def test_modes_of_the_start(bench, signals):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)
    mark = bench.mark()
    bench.dut.power_on()
    bench.dut.ensure()
    first = signals.status.history.first(mode=2, after=mark)            # when was mode 2 for the first time
    verify_true(first is not None, "Mode 2 seen")
    verify_equal(signals.status.history.changes("mode", after=mark), [0, 2], "Modes")


def test_mode_change(bench, signals):
    bench.dut.ensure()
    mark = bench.mark()
    verify_true(signals.command.send(mode_req=4, temp_limit=80.0), "Command sent")
    rec = verify_wait(signals.status, mode=4, timeout=1.0, after=mark)
    verify_less(rec.snapshot().temp, bench.values.temp_max, "Temperature")


@variant(has="status.serial")
def test_serial_number(bench, signals):
    bench.dut.ensure()
    verify_equal(signals.status.serial, 123, "Serial number")


@variant(has="health")
class TestHealth:
    def test_voltage(self, bench, signals):
        bench.dut.ensure()
        rec = signals.health.wait(lambda s: s.voltage > 0, timeout=1.0)
        verify_equal(rec.snapshot().voltage, 28, "Voltage")


@after_event("powerup")
class TestPowerUp:
    """One power cycle for the class; its tests read the record by the common names."""

    def test_modes(self, bench, signals):
        history = bench.event_record("powerup").history(signals.status)
        verify_equal(history.changes("mode"), [0, 2], "Modes")

    def test_time_of_mode_2(self, bench, signals):
        rec = bench.event_record("powerup")
        first = rec.history(signals.status).first(mode=2)
        verify_less(first.host_time - rec.start_time, bench.values.boot_time, "Time to mode 2")
