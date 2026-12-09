"""Projenin ortak başlığı. Her mesaj: sourceId, destinationId, messageId, messageLength, messageCounter, gövde, CRC.

    bayt  0-1  sourceId        uint16
          2-3  destinationId   uint16
          4-5  messageId       uint16
          6-7  messageLength   uint16   paketin tamamı
          8    messageCounter  uint8
          9..  gövde
          son 2  crc           uint16   (her mesajın son alanı)

Gelen paket messageId ile tanınır (_signature). Mesaj sınıfı kanalını, yönünü ve id'sini kendisi verir.
"""

from ctypes import c_uint16

from asl_testing import BaseMessageStructure, Direction, Signature
from dev.channels import DevChannels
from dev.settings import ENDIAN
from dev.types import Counter8, Length16


class DevProject(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [
        ("sourceId",        c_uint16),
        ("destinationId",   c_uint16),
        ("messageId",       c_uint16),
        ("messageLength",   Length16),
        ("messageCounter",  Counter8),
    ]
    _signature = Signature("messageId")
    _channel = DevChannels.CTRL
    _direction = Direction.RX
    _id = 0                             # her mesaj sınıfı kendi id'sini verir
    _source = 0                         # varsayılan gönderen / alıcı (mesaj sınıfı verir)
    _destination = 0

    def __init__(self, **kw):
        self.sourceId = kw.pop("source", self._source)
        self.destinationId = kw.pop("destination", self._destination)
        self.messageId = self._id
        super().__init__(**kw)
