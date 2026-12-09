"""Variant A: RS422, 1 TX + 1 RX mesaj. Gövde = model, eşleme tek kopya (at="body")."""

from asl_testing import Direction, From, To, Variant
from dev.project import DevProject
from dev.settings import DUT, HOST
from dev.signals.model import Command, Status
from dev.types import Crc16


class status_a(DevProject):
    """DUT durumu, periyodik: başlık (9) + Status (236) + CRC (2) = 247 bayt."""
    _id, _source, _destination = 0x0102, DUT, HOST
    _fields_ = [("body", Status), ("crc", Crc16)]


class command_a(DevProject):
    """Komut: başlık + Command (116) + CRC."""
    _id, _source, _destination = 0x0101, HOST, DUT
    _direction = Direction.TX
    _fields_ = [("body", Command), ("crc", Crc16)]


VARIANT_A = Variant(
    "A",
    status=From(status_a, at="body"),
    command=To(command_a, at="body"),
)
