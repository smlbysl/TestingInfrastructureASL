"""Ethernet mesajları (kanal DATA = "ethernet.p1")."""

from ctypes import c_uint16, c_uint32

from asl_testing import Direction
from dev.base import DevMessage, Sum16
from dev.channels import DevChannels


class data_request(DevMessage):
    """Test -> cihaz: bir veri kalemini iste."""
    _id = 0x10
    _channel = DevChannels.DATA
    _direction = Direction.TX
    _fields_ = [("item", c_uint16), ("checksum", Sum16)]


class data_report(DevMessage):
    """Cihaz -> test: istenen kalemin değeri."""
    _id = 0x11
    _channel = DevChannels.DATA
    _fields_ = [("item", c_uint16), ("value", c_uint32), ("checksum", Sum16)]
