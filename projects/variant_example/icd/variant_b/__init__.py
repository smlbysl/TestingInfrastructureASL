__author__ = "İsmail Baysal"

from asl_testing import Convert
from projects.variant_example.header import DEV, TEST
from projects.variant_example.icd.signals import Command, DeviceSignals, Health, Status
from projects.variant_example.icd.variant_b.messages import command_b, health_b, limit_b, status_b


class SignalsB(DeviceSignals):
    def build(self):
        health = health_b(DEV, TEST, 0x61)
        self.status = Status(status_b(DEV, TEST, 0x60), health,
                             names={"mode": "op_state",                                 # another name
                                    "temp": Convert("temp_raw", read=lambda v: v / 10,
                                                    write=lambda v: round(v * 10))},    # another scale (write: play)
                             missing=["serial"])                                        # not in this variant
        self.health = Health(health)
        self.command = Command(limit_b(TEST, DEV, 0x63), command_b(TEST, DEV, 0x62),        # sent in this order
                               names={"temp_limit": Convert("limit_raw", read=lambda v: v / 10,
                                                            write=lambda v: round(v * 10))})
