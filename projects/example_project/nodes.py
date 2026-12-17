"""Nodes of the example project (asl_testing/bench/node.py): simulated units, given in [nodes] of a station.

DeviceNode plays the device on stations/sim.toml (a real desk has no [nodes]: the device answers by itself and the
tests stay the same):
  - the request 0x21 is answered with 0x20, whose first value is the request's first value + 1;
  - while the simulated power supply is on, the status 0x50 goes out every 50 ms; its first value is the mode:
    0 BOOTING (first 0.2 s), 1 PBIT (0.1 s), 2 OPERATIONAL, 3 IBIT (0.2 s after the command 0x51 = 1), 7 FAULT.
"""

__author__ = "İsmail Baysal"

import time

from asl_testing import Direction, MessageSent, Node, on
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002              # SRC: the test side, DEST: the device
MODES = {"BOOTING": 0, "PBIT": 1, "OPERATIONAL": 2, "IBIT": 3, "FAULT": 7}


class DeviceNode(Node):
    scenario = "normal"                 # a test may set "no_answer" / "ignore_ibit" / "silent"; back after the test
    answers = 0

    def messages(self):
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX),
                "status": comut(DEST, SRC, 0x50, direction=Direction.TX)}

    def on_open(self):
        self._on_since = None
        self._ibit_until = 0.0
        self._faulted = False
        self.every(0.05, self.play_status)

    def on_reset(self):
        self._ibit_until = 0.0                              # an IBIT asked by a test does not reach the next one

    def fault(self) -> None:
        """The device goes to FAULT and stays there until its power goes off."""
        self._faulted = True

    def play_status(self):
        power = self.bench.power
        if not power.is_on or self.scenario == "silent":    # off (or not switched yet), or "silent": no status
            self._on_since, self._faulted = None, False
            return
        now = time.time()
        if self._on_since is None:
            self._on_since = now
        up = now - self._on_since
        mode = "BOOTING" if up < 0.2 else "PBIT" if up < 0.3 else "OPERATIONAL"
        if mode == "OPERATIONAL" and now < self._ibit_until:
            mode = "IBIT"
        if self._faulted:
            mode = "FAULT"
        self.status.comut[0] = MODES[mode]
        self.play(self.status)

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)       # every request the test sends
    def answer_request(self, values):
        if self.scenario == "no_answer":
            return
        self.answer.comut[0] = values.comut[0] + 1
        self.play(self.answer)
        self.answers += 1

    @on(comut(SRC, DEST, 0x51, direction=Direction.TX), MessageSent)       # command: 1 = IBIT
    def command(self, values):
        if values.comut[0] == 1 and self.scenario != "ignore_ibit":
            self._ibit_until = time.time() + 0.2
