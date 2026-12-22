"""Events of the project, the same on every variant (imported by the conftest)."""

__author__ = "İsmail Baysal"

import time

from asl_testing import event_def, precondition_def


@precondition_def("off")
def off(bench):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)


@event_def("powerup", requires="off", until="OPERATIONAL", timeout=5.0, extra=0.1)
def powerup(bench):
    bench.dut.power_on()
