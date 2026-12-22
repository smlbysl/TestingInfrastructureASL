"""The device under test. A and C: [dut] of the station (MyDut); B: DutB, from the table of the variants.

heartbeat and @on name message classes, not objects: a class registers nothing, so this file can be imported on every
desk.
"""

__author__ = "İsmail Baysal"

from asl_testing import Dut, on
from projects.variant_example.icd.variant_a.messages import status_a
from projects.variant_example.icd.variant_b.messages import status_b

STATES = {0: "BOOTING", 2: "OPERATIONAL", 4: "MAINTENANCE"}


class MyDut(Dut):
    heartbeat = status_a
    lost_after = 0.5
    boot_timeout = 2.0

    @on(status_a)
    def read_status(self, values):
        self.state = STATES.get(values.mode, "UNKNOWN")


class DutB(MyDut):                          # only what differs
    heartbeat = status_b
    boot_timeout = 4.0

    @on(status_b)
    def read_status(self, values):
        self.state = STATES.get(values.op_state, "UNKNOWN")
