"""Nodes of the example project (asl_testing/bench/node.py): simulated units, given in [nodes] of a station.

DeviceNode plays the device on stations/sim.toml: it answers the request 0x21 with 0x20, whose first value is the
request's first value + 1. A real desk has no [nodes]: the device answers by itself and the tests stay the same.
"""

__author__ = "İsmail Baysal"

from asl_testing import Direction, MessageSent, Node, on
from projects.example_project.messages import comut

SRC, DEST = 0x0001, 0x0002              # SRC: the test side, DEST: the device


class DeviceNode(Node):
    scenario = "normal"                 # a test may set "no_answer"; it goes back at the end of the test
    answers = 0

    def messages(self):
        return {"answer": comut(DEST, SRC, 0x20, direction=Direction.TX)}

    @on(comut(SRC, DEST, 0x21, direction=Direction.TX), MessageSent)       # every request the test sends
    def answer_request(self, values):
        if self.scenario == "no_answer":
            return
        self.answer.comut[0] = values.comut[0] + 1
        self.play(self.answer)
        self.answers += 1
