__author__ = "İsmail Baysal"

from projects.variant_example.icd.signals import DeviceSignals
from projects.variant_example.icd.variant_b.messages import command_b1, status_b1, status_b2

RT = 5


class SignalsB(DeviceSignals):
    def build(self):
        self.status = status_b1(RT, 1)
        self.status_2 = status_b2(RT, 2)
        self.command = command_b1(RT, 11)
