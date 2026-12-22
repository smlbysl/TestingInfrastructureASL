__author__ = "İsmail Baysal"

from projects.variant_example.header import DEV, TEST
from projects.variant_example.icd.signals import Command, DeviceSignals, Status
from projects.variant_example.icd.variant_a.messages import command_a, status_a


class SignalsA(DeviceSignals):
    def build(self):
        self.status = Status(status_a(DEV, TEST, 0x50))         # the fields have the common names
        self.health = None                                      # this variant has none
        self.command = Command(command_a(TEST, DEV, 0x51))
