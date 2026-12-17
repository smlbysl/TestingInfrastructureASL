"""The device under test of the example project (asl_testing/bench/dut.py), given in [dut] of a station.

Its status 0x50 is the heartbeat; the first value is the mode. On stations/sim.toml the node "device" plays it.
"""

__author__ = "İsmail Baysal"

from asl_testing import Direction, Dut, on
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002
STATUS = comut(DEST, SRC, 0x50)
STATES = {0: "BOOTING", 1: "PBIT", 2: "OPERATIONAL", 3: "IBIT", 7: "FAULT"}


class MyDut(Dut):
    heartbeat = STATUS
    lost_after = 0.3
    boot_timeout = 2.0
    ready = "OPERATIONAL"

    transitions = {                                  # optional: the state manager
        "OFF":         {"BOOTING"},
        "BOOTING":     {"PBIT", "LOST"},
        "PBIT":        {"OPERATIONAL", "FAULT", "LOST"},
        "OPERATIONAL": {"IBIT", "FAULT", "LOST"},
        "IBIT":        {"OPERATIONAL", "FAULT", "LOST"},
        "FAULT":       {"LOST"},
    }
    max_time = {"BOOTING": 1.0, "IBIT": 1.0}

    @on(STATUS)
    def read_status(self, values):
        self.state = STATES.get(values.comut[0], "UNKNOWN")

    def go_IBIT(self):
        self.send(comut(SRC, DEST, 0x51, direction=Direction.TX, comut=(1, 0)))
