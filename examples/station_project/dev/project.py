"""Mesajlar (ICD). Her mesaj kanalını bilir; kanal adaptörü bilmez."""

from ctypes import c_uint8, c_uint16, c_uint32

from asl_testing import BaseMessageStructure, ChecksumType, CounterType, Direction, LengthType, Signature
from dev.channels import DevChannels

HOST, DEVICE = 0x10, 0x20


class Length16(LengthType, endian="little"):
    _fields_ = [("value", c_uint16)]


class Counter8(CounterType, endian="little"):
    _fields_ = [("value", c_uint16)]

    def on_set(self, v) -> int:
        return v % 256


class Sum16(ChecksumType, endian="little"):
    _fields_ = [("value", c_uint16)]

    def compute(self, data: bytes) -> int:
        return sum(data) & 0xFFFF


class DevProject(BaseMessageStructure, endian="little"):
    _fields_ = [
        ("sourceId",        c_uint32),
        ("destinationId",   c_uint32),
        ("messageId",       c_uint32),
        ("messageLength",   Length16),
        ("messageCounter",  Counter8),
    ]
    _signature = Signature("destinationId", "messageId")
    _channel = DevChannels.CONTROL

    def __init__(self, source=DEVICE, destination=HOST, **kw):
        self.sourceId = source
        self.destinationId = destination
        self.messageId = self._id
        super().__init__(**kw)


class command(DevProject):
    _id = 0x01
    _fields_ = [("command", c_uint8), ("checksum", Sum16)]
    _direction = Direction.TX


class status(DevProject):
    _id = 0x02
    _fields_ = [("mode", c_uint8), ("checksum", Sum16)]


class bus_poll(DevProject):
    _id = 0x10
    _channel = DevChannels.BUS
    _fields_ = [("address", c_uint8), ("checksum", Sum16)]
    _direction = Direction.TX


class diag_report(DevProject):
    _id = 0x20
    _channel = DevChannels.DIAG
    _fields_ = [("code", c_uint16), ("checksum", Sum16)]


class monitor_frame(DevProject):
    _id = 0x30
    _channel = DevChannels.MONITOR
    _fields_ = [("value", c_uint32), ("checksum", Sum16)]
