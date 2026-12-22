"""The device under test, written once: signals by name. A and C: MyDut ([dut] of the station); B: DutB (variants.py)."""

__author__ = "İsmail Baysal"

from asl_testing import Dut, on

STATES = {0: "BOOTING", 2: "OPERATIONAL", 4: "MAINTENANCE"}


class MyDut(Dut):
    heartbeat = "status"
    lost_after = 0.5
    boot_timeout = 2.0

    @on("status.mode")
    def read_mode(self, values):
        self.state = STATES.get(values.mode, "UNKNOWN")


class DutB(MyDut):                          # behaves differently: only the difference
    boot_timeout = 4.0
