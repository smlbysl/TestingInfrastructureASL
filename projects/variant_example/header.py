"""The header, the same in every variant. (With a header per variant the bench gets all of them as projects.)"""

__author__ = "İsmail Baysal"

from ctypes import c_uint16

from asl_testing import BaseMessageStructure, Signature

TEST, DEV = 0x01, 0x02                      # addresses: the test side, the device


class ProjectBase(BaseMessageStructure, endian="little"):
    _fields_ = [("sourceId", c_uint16), ("destinationId", c_uint16), ("messageId", c_uint16)]
    _signature = Signature("destinationId", "messageId")

    def __init__(self, source, destination, message_id, **kw):
        self.sourceId, self.destinationId, self.messageId = source, destination, message_id
        super().__init__(**kw)
