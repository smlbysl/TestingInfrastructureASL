"""Alan tipleri: uzunluk, sayaç, CRC (projenin bayt sırasıyla). RS422 mesajlarında kullanılır."""

from ctypes import c_uint8, c_uint16

from asl_testing import ChecksumType, CounterType, LengthType
from dev.settings import ENDIAN


class Length16(LengthType, endian=ENDIAN):
    """messageLength: paketin tamamı (başlık + gövde + CRC)."""
    _fields_ = [("value", c_uint16)]


class Counter8(CounterType, endian=ENDIAN):
    """messageCounter: her gönderimde bir artar, 255'ten sonra 0."""
    _fields_ = [("value", c_uint8)]

    def on_set(self, v) -> int:
        return v % 256


class Crc16(ChecksumType, endian=ENDIAN):
    """CRC-16/CCITT (0x1021, başlangıç 0xFFFF), CRC'den önceki bütün baytlar üzerinden."""
    _fields_ = [("value", c_uint16)]

    def compute(self, data: bytes) -> int:
        crc = 0xFFFF
        for b in data:
            crc ^= b << 8
            for _ in range(8):
                crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
                crc &= 0xFFFF
        return crc
