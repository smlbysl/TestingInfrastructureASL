"""The names the tests see, the same in every variant (also for the completion of the editor)."""

__author__ = "İsmail Baysal"

from asl_testing import BaseMessageStructure, RxGroup, Signals


class Status(RxGroup):
    mode: int
    temp: float                             # degrees
    serial: int


class Health(RxGroup):
    voltage: int


class DeviceSignals(Signals):
    status: Status
    health: Health
    command: BaseMessageStructure           # mode_req
