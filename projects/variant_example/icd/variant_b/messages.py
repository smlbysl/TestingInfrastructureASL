"""Messages of variant B: another line, the status in two messages with other names and scale, no serial number."""

__author__ = "İsmail Baysal"

from ctypes import c_int16, c_uint8, c_uint16

from asl_testing import Direction
from projects.variant_example.channels import Channels
from projects.variant_example.header import ProjectBase


class status_b(ProjectBase):
    _fields_ = [("op_state", c_uint8)]
    _channel = Channels.LAN


class health_b(ProjectBase):
    _fields_ = [("temp_raw", c_int16), ("voltage", c_uint16)]           # temperature in 0.1 degrees
    _channel = Channels.LAN


class limit_b(ProjectBase):
    _fields_ = [("limit_raw", c_int16)]                                 # 0.1 degrees
    _channel = Channels.LAN
    _direction = Direction.TX


class command_b(ProjectBase):
    _fields_ = [("mode_req", c_uint8)]
    _channel = Channels.LAN
    _direction = Direction.TX
