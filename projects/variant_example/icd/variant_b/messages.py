"""Variant B, MIL-STD-1553: the status in two messages (no serial number)."""

__author__ = "İsmail Baysal"

from ctypes import c_uint16

from asl_testing import Direction
from projects.variant_example.header import Bus1553


class status_b1(Bus1553):
    _fields_ = [("mode", c_uint16), ("submode", c_uint16)]
    _defaults = {"wordCount": 2}


class status_b2(Bus1553):
    _fields_ = [("temps", c_uint16 * 4)]
    _defaults = {"wordCount": 4}


class command_b1(Bus1553):
    _fields_ = [("mode_req", c_uint16)]
    _defaults = {"wordCount": 1}
    _direction = Direction.TX
