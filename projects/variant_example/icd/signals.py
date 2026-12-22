"""The names the tests see, the same in every variant. (The type hints are for the editor's completion.)"""

__author__ = "İsmail Baysal"

from asl_testing import BaseMessageStructure, Signals


class DeviceSignals(Signals):
    status: BaseMessageStructure            # mode, submode
    command: BaseMessageStructure           # mode_req
