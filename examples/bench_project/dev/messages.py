"""Mesajlar: her hat için bir TX (bench gönderir) ve bir RX (bench alır). Gövde kısa, sonda CRC.

    hat    TX (bench -> DUT / hat)          RX (hat -> bench)
    CTRL   ctrl_command  0x0101             ctrl_status  0x0102   (DUT'un durumu: heartbeat, mod, BIT)
    BUS    bus_reply     0x0202 (sensör)    bus_poll     0x0201   (DUT sensörü sorar)
    DATA   data_request  0x0301             data_report  0x0302
    MON    clock_tick    0x0401 (saat)      clock_ack    0x0402   (DUT zamanı onaylar)

BUS ve MON'da TX'i bench'teki düğümler gönderir (dev/nodes.py): sensör ve saat birimini bench simüle eder.
"""

from ctypes import c_uint8, c_uint16, c_uint32

from asl_testing import Direction
from dev.channels import DevChannels
from dev.project import DevProject
from dev.settings import CLOCK, DUT, HOST, SENSOR
from dev.types import Crc16


# ---------------------------------------------------------------- CTRL (rs422.p1)

class ctrl_command(DevProject):
    """Komut: 1 = IBIT çalıştır, 2 = sıfırla."""
    _id, _source, _destination = 0x0101, HOST, DUT
    _direction = Direction.TX
    _fields_ = [("command", c_uint8), ("crc", Crc16)]


class ctrl_status(DevProject):
    """DUT durumu, periyodik (heartbeat). mode: 0 açılıyor, 1 PBIT, 2 çalışıyor, 3 IBIT, 7 arıza;
    pbit / ibit: 0 yapılmadı, 1 geçti, 2 kaldı."""
    _id, _source, _destination = 0x0102, DUT, HOST
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("crc", Crc16)]


# ---------------------------------------------------------------- BUS (rs485.p2)

class bus_poll(DevProject):
    """DUT sensöre sorar (bench'te RX: sensör düğümü bunu dinler)."""
    _id, _source, _destination = 0x0201, DUT, SENSOR
    _channel = DevChannels.BUS
    _fields_ = [("sensor", c_uint8), ("crc", Crc16)]


class bus_reply(DevProject):
    """Sensörün cevabı (bench'te TX: sensör düğümü gönderir)."""
    _id, _source, _destination = 0x0202, SENSOR, DUT
    _channel = DevChannels.BUS
    _direction = Direction.TX
    _fields_ = [("sensor", c_uint8), ("value", c_uint16), ("crc", Crc16)]


# ---------------------------------------------------------------- DATA (ethernet.p1)

class data_request(DevProject):
    _id, _source, _destination = 0x0301, HOST, DUT
    _channel = DevChannels.DATA
    _direction = Direction.TX
    _fields_ = [("item", c_uint8), ("crc", Crc16)]


class data_report(DevProject):
    _id, _source, _destination = 0x0302, DUT, HOST
    _channel = DevChannels.DATA
    _fields_ = [("item", c_uint8), ("value", c_uint32), ("crc", Crc16)]


# ---------------------------------------------------------------- MON (ethernet.p2)

class clock_tick(DevProject):
    """Saat birimi periyodik zaman basar (bench'te TX: saat düğümü)."""
    _id, _source, _destination = 0x0401, CLOCK, DUT
    _channel = DevChannels.MON
    _direction = Direction.TX
    _fields_ = [("time", c_uint32), ("crc", Crc16)]


class clock_ack(DevProject):
    """DUT aldığı zamanı onaylar (bench'te RX)."""
    _id, _source, _destination = 0x0402, DUT, CLOCK
    _channel = DevChannels.MON
    _fields_ = [("time", c_uint32), ("crc", Crc16)]
