"""Mesaj tabanı: bütün DEV mesajlarının ortak başlığı (header) ve alan tipleri.

    | sourceId u32 | destinationId u32 | messageId u32 | messageLength u16 | messageCounter u16 | gövde ... | checksum u16 |

messageLength tüm paketi sayar; messageCounter her gönderimde artar (0..255); checksum gövdedeki baytların
toplamı. Bunlar ÖRNEK alanlardır: kendi ICD'nize göre değiştirin.
"""

from ctypes import c_uint16, c_uint32

from asl_testing import BaseMessageStructure, ChecksumType, CounterType, LengthType, Signature

HOST, DEVICE = 0x10, 0x20               # test bilgisayarı ve cihazın adresleri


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


class DevMessage(BaseMessageStructure, endian="little"):
    """Ortak başlık. Alt sınıf _id, _channel, _fields_ (gövde) ve TX ise _direction verir."""
    _fields_ = [
        ("sourceId",        c_uint32),
        ("destinationId",   c_uint32),
        ("messageId",       c_uint32),
        ("messageLength",   Length16),
        ("messageCounter",  Counter8),
    ]
    _signature = Signature("destinationId", "messageId")      # gelen paket hangi mesaj: hedef + id

    def __init__(self, source=DEVICE, destination=HOST, **kw):
        self.sourceId = source
        self.destinationId = destination
        self.messageId = self._id
        super().__init__(**kw)
