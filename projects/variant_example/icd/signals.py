"""The names the tests see, the same in every variant (also for the completion of the editor)."""

__author__ = "İsmail Baysal"

from asl_testing import RxGroup, Signals, TxGroup


class Status(RxGroup):
    mode: int
    temp: float                             # degrees
    serial: int


class Health(RxGroup):
    voltage: int


class Command(TxGroup):
    mode_req: int
    temp_limit: float                       # degrees


class DeviceSignals(Signals):
    status: Status
    health: Health
    command: Command
