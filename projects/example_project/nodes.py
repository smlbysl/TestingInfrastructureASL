"""Nodes of the example project: simulated units on the bench (asl_testing/bench/node.py).

MotorNode plays the motor unit: the DUT sends it motor_cmd, it answers with motor_status (the speed it got),
and it sends a heartbeat (motor_status) every 0.1 s for the whole run. A test changes its behaviour with
scenario; after the test it is "normal" again.
"""

__author__ = "İsmail Baysal"

from asl_testing import Direction, Node, Timing, on
from projects.example_project.dut import DEVICE
from projects.example_project.messages import motor_cmd, motor_status

MOTOR = 0x0003
CMD_ID, ANSWER_ID, HEARTBEAT_ID = 0x30, 0x31, 0x32
RUNNING, STOPPED = 1, 0


class MotorNode(Node):
    name = "motor"
    scenario = "normal"         # "normal" | "no_answer" (silent) | "wrong_speed" (answers speed + 1)
    heartbeat_period = 0.1

    def messages(self):
        return {
            "command": motor_cmd(DEVICE, MOTOR, CMD_ID),                  # RX: what the DUT sends the motor
            "answer": motor_status(MOTOR, DEVICE, ANSWER_ID, direction=Direction.TX),
            "heartbeat": motor_status(MOTOR, DEVICE, HEARTBEAT_ID, direction=Direction.TX,
                                      tx=Timing(self.heartbeat_period)),
        }

    def on_open(self):
        self.start(self.heartbeat)                      # goes on between tests too

    @on(motor_cmd)
    def on_command(self, cmd):
        if self.scenario == "no_answer":
            return
        self.answer.speed = cmd.speed + (1 if self.scenario == "wrong_speed" else 0)
        self.answer.state = RUNNING if cmd.speed else STOPPED
        self.send(self.answer)
