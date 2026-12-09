"""Variant B: aynı arayüz MIL-1553 üzerinden. Durum 6 mesaja (RT -> BC), komut 4 mesaja (BC -> RT) bölünmüş.

Her parçanın başında DUT'un çevrim sayacı (cycleCounter) var: aynı sayaçlı parçalar aynı çevrimdendir.
Eşlemede yalnızca farklar yazılır; aynı adlı alanlar (nav gibi bütün bir yapı da) kendiliğinden eşlenir.

    parça        alt adres   alanlar                          modelde
    status_b1    1           mode..submode, faults, uptime    aynı adlar
                             nav (speed 0.5 m/s birimli)       nav (convert: speed)
    status_b2    2           temp, volt_lo                    temps, voltages[0:8]
    status_b3    3           volt_hi, currents                voltages[8:16], currents
    status_b4    4           counters_lo                      counters[0:12]
    status_b5    5           counters_hi                      counters[12:24]
    status_b6    6           sw_version                       sw_version          (serial: B'de yok)
    command_b1   11          command..spare, nav_ref          aynı adlar (tetik: en son gönderilir)
    command_b2   12          limits                           limits
    command_b3   13          gains_lo                         gains[0:8]
    command_b4   14          gains_hi                         gains[8:16]
"""

from ctypes import c_char, c_int16, c_int32, c_uint8, c_uint16, c_uint32

from asl_testing import Direction, From, Key, To, Variant
from dev.project import Dev1553
from dev.signals.model import Nav


class Part(Dev1553):
    """Her parçanın ilk kelimesi çevrim sayacı."""
    _fields_ = [("cycleCounter", c_uint16)]


class status_b1(Part):
    _subaddress = 1
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("submode", c_uint8),
                ("faults", c_uint32), ("uptime", c_uint32), ("nav", Nav)]


class status_b2(Part):
    _subaddress = 2
    _fields_ = [("temp", c_int16 * 8), ("volt_lo", c_uint16 * 8)]


class status_b3(Part):
    _subaddress = 3
    _fields_ = [("volt_hi", c_uint16 * 8), ("currents", c_uint16 * 16)]


class status_b4(Part):
    _subaddress = 4
    _fields_ = [("counters_lo", c_uint32 * 12)]


class status_b5(Part):
    _subaddress = 5
    _fields_ = [("counters_hi", c_uint32 * 12)]


class status_b6(Part):
    _subaddress = 6
    _fields_ = [("sw_version", c_char * 16)]


class CommandPart(Part):
    _direction = Direction.TX


class command_b1(CommandPart):
    _subaddress = 11
    _fields_ = [("command", c_uint8), ("mode_req", c_uint8), ("ibit_req", c_uint8), ("spare", c_uint8),
                ("nav_ref", Nav)]


class command_b2(CommandPart):
    _subaddress = 12
    _fields_ = [("limits", c_uint16 * 16)]


class command_b3(CommandPart):
    _subaddress = 13
    _fields_ = [("gains_lo", c_int32 * 8)]


class command_b4(CommandPart):
    _subaddress = 14
    _fields_ = [("gains_hi", c_int32 * 8)]


VARIANT_B = Variant(
    "B",
    status=From(
        status_b1, status_b2, status_b3, status_b4, status_b5, status_b6,
        rename={"temp": "temps",                               # B'deki ad -> modeldeki yol
                "volt_lo": "voltages[0:8]", "volt_hi": "voltages[8:16]",
                "counters_lo": "counters[0:12]", "counters_hi": "counters[12:24]"},
        convert={"nav.speed": (lambda raw: raw // 2,           # B: 0.5 m/s birim; okurken
                               lambda v: v * 2)},              # yazarken (simüle DUT)
        absent=["serial"],                                     # B'de yok: okuyan test @variant("A")
        sync=Key("cycleCounter"),                              # aynı sayaçlı 6 parça = bir kayıt
    ),
    command=To(
        command_b1, command_b2, command_b3, command_b4,
        rename={"gains_lo": "gains[0:8]", "gains_hi": "gains[8:16]"},
        key="cycleCounter",                                    # her gönderimde bütün parçalara aynı sayaç
        last=command_b1,                                       # DUT komutu b1 gelince işler: en son gider
        send="all",
    ),
)
