"""The header of each variant's messages. The bench gets both projects; only one of them has messages on a desk."""

__author__ = "İsmail Baysal"

from ctypes import c_uint16

from asl_testing import BaseMessageStructure, Signature
from projects.variant_example.channels import Channels


class ProjectBase(BaseMessageStructure, endian="little"):
    """Variant A: RS-422 header."""
    _fields_ = [("sourceId", c_uint16), ("destinationId", c_uint16), ("messageId", c_uint16)]
    _signature = Signature("destinationId", "messageId")
    _channel = Channels.CTRL

    def __init__(self, source, destination, message_id, **kw):
        self.sourceId, self.destinationId, self.messageId = source, destination, message_id
        super().__init__(**kw)


class Bus1553(BaseMessageStructure, endian="little"):
    """Variant B: the head of a 1553 packet of UTS."""
    _fields_ = [("rt", c_uint16), ("subaddress", c_uint16), ("wordCount", c_uint16)]
    _signature = Signature("rt", "subaddress")
    _channel = Channels.BUS

    def __init__(self, rt, subaddress, **kw):
        self.rt, self.subaddress = rt, subaddress
        super().__init__(**kw)
