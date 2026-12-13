"""RS-422 mesajları (kanal CONTROL = "rs422.p1")."""

from ctypes import c_uint8

from asl_testing import Direction
from dev.base import DevMessage, Sum16
from dev.channels import DevChannels


class mode_command(DevMessage):
    """Test -> cihaz: mod değiştir (0 bekleme, 1 test, 2 çalışma)."""
    _id = 0x01
    _channel = DevChannels.CONTROL
    _direction = Direction.TX
    _fields_ = [("mode", c_uint8), ("checksum", Sum16)]


class mode_status(DevMessage):
    """Cihaz -> test: geçerli mod ve hata kodu."""
    _id = 0x02
    _channel = DevChannels.CONTROL
    _fields_ = [("mode", c_uint8), ("error", c_uint8), ("checksum", Sum16)]
