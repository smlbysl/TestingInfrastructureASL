"""Variant A, RS-422: one message per direction."""

__author__ = "İsmail Baysal"

from ctypes import c_uint16, c_uint32

from asl_testing import Direction
from projects.variant_example.header import ProjectBase


class status_a(ProjectBase):
    _fields_ = [("mode", c_uint16), ("submode", c_uint16), ("temps", c_uint16 * 4), ("serial", c_uint32)]


class command_a(ProjectBase):
    _fields_ = [("mode_req", c_uint16)]
    _direction = Direction.TX
