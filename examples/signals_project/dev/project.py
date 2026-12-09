"""Mesaj tabanları: her variant'ın kendi başlığı var. Signals başlığı bilmez, yalnızca gövdeyi eşler.

DevProject (variant A, RS422):
    bayt  0-1  sourceId        uint16
          2-3  destinationId   uint16
          4-5  messageId       uint16      gelen paket bununla tanınır
          6-7  messageLength   uint16      paketin tamamı
          8    messageCounter  uint8
          9..  gövde                       (Signals modeli: dev/signals/model.py)
          son 2  crc           uint16

Dev1553 (variant B, MIL-1553): HttpCom paketi [rt, subaddress, wordCount, kelime ...]; gelen paket rt +
subaddress ile tanınır. Her mesaj en fazla 32 veri kelimesi (64 bayt).
"""

import ctypes
from ctypes import c_uint16

from asl_testing import BaseMessageStructure, Direction, Signature
from dev.channels import DevChannels
from dev.settings import ENDIAN, RT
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
    _id = 0                             # her mesaj sınıfı kendi id'sini, göndereni ve alıcısını verir
    _source = 0
    _destination = 0

    def __init__(self, **kw):
        self.sourceId = kw.pop("source", self._source)
        self.destinationId = kw.pop("destination", self._destination)
        self.messageId = self._id
        super().__init__(**kw)


class Dev1553(BaseMessageStructure, endian=ENDIAN):
    _fields_ = [
        ("rt",          c_uint16),      # uzak terminal adresi
        ("subaddress",  c_uint16),      # alt adres: mesajı tanıtır
        ("wordCount",   c_uint16),      # veri kelimesi sayısı
    ]
    _signature = Signature("rt", "subaddress")
    _channel = DevChannels.BUS
    _direction = Direction.RX
    _subaddress = 0                     # her mesaj sınıfı kendi alt adresini verir

    def __init__(self, **kw):
        self.rt = RT
        self.subaddress = self._subaddress
        self.wordCount = (ctypes.sizeof(type(self)) - 6) // 2
        if self.wordCount > 32:
            raise ValueError(f"{type(self).__name__}: {self.wordCount} words (1553: at most 32)")
        super().__init__(**kw)
