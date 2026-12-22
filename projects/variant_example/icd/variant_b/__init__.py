__author__ = "İsmail Baysal"

from projects.variant_example.header import DEV, TEST
from projects.variant_example.icd.signals import DeviceSignals
from projects.variant_example.icd.variant_b.messages import command_b, health_b, status_b


class SignalsB(DeviceSignals):
    def build(self):
        self.status = status_b(DEV, TEST, 0x60)
        self.health = health_b(DEV, TEST, 0x61)         # only this variant has it
        self.command = command_b(TEST, DEV, 0x62)
