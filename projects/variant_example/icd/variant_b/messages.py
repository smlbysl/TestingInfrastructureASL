"""Messages of variant B: another line and layout, no serial number, a health message of its own."""

__author__ = "İsmail Baysal"

from ctypes import c_int32, c_uint8, c_uint16

from asl_testing import Direction
from projects.variant_example.channels import Channels
from projects.variant_example.header import ProjectBase


class status_b(ProjectBase):
    _fields_ = [("temp", c_int32), ("mode", c_uint8)]
    _channel = Channels.LAN


class health_b(ProjectBase):
    _fields_ = [("voltage", c_uint16)]
    _channel = Channels.LAN


class command_b(ProjectBase):
    _fields_ = [("mode_req", c_uint8)]
    _channel = Channels.LAN
    _direction = Direction.TX
