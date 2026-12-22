__author__ = "İsmail Baysal"

from projects.variant_example.header import DEV, TEST
from projects.variant_example.icd.signals import DeviceSignals
from projects.variant_example.icd.variant_a.messages import command_a, status_a


class SignalsA(DeviceSignals):
    def build(self):
        self.status = status_a(DEV, TEST, 0x50)
        self.command = command_a(TEST, DEV, 0x51)
