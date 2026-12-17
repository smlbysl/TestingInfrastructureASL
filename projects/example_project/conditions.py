"""Preconditions and events of the example project (asl_testing/testing/conditions.py). The conftest imports this
module, so the names are known to the tests."""

__author__ = "İsmail Baysal"

import time

from asl_testing import event_def, precondition_def
from projects.example_project.dut import STATUS


@precondition_def("operational")
def operational(bench):
    bench.dut.ensure("OPERATIONAL")


@precondition_def("off")
def off(bench):
    bench.dut.power_off()
    time.sleep(bench.power.off_time)            # [power] off_time: the device is really off


@event_def("powerup", requires="off", until="OPERATIONAL", timeout=3.0, extra=0.1)
def powerup(bench):
    bench.dut.power_on()


@event_def("ibit", requires="operational", until=lambda bench: bench.dut.state == "OPERATIONAL"
           and any(a == "IBIT" for _, _, a in bench.dut.history[-3:]), timeout=2.0, messages=[STATUS])
def ibit(bench):
    bench.dut.go_IBIT()
