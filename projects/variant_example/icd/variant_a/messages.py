"""Messages of variant A (and C)."""

__author__ = "İsmail Baysal"

from ctypes import c_int16, c_uint16, c_uint32

from asl_testing import Direction
from projects.variant_example.channels import Channels
from projects.variant_example.header import ProjectBase


class status_a(ProjectBase):
    _fields_ = [("mode", c_uint16), ("temp", c_int16), ("serial", c_uint32)]
    _channel = Channels.CTRL


class command_a(ProjectBase):
    _fields_ = [("mode_req", c_uint16), ("temp_limit", c_int16)]
    _channel = Channels.CTRL
    _direction = Direction.TX
