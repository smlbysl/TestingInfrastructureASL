"""Ortak model: DUT'un dış arayüzü, variant'tan bağımsız. Testler yalnızca bunu görür (bench.signals).

Model variant A'nın gövdesidir: A'da mesaj gövdesi tek kopyayla modele geçer. B aynı alanları 1553
mesajlarına bölünmüş taşır (variant_b.py). Alan eklemek: buraya ve variant'ların mesajlarına aynı adla eklenir;
eşleme kendiliğinden olur, eksik kalırsa bench açılırken (ve tests/test_mapping.py) söyler.
"""

from ctypes import c_char, c_int16, c_int32, c_uint8, c_uint16, c_uint32

from asl_testing import Group
from dev.settings import ENDIAN


class Body(Group, endian=ENDIAN):
    """Modelin tabanı: projenin bayt sırası, paketlenmiş."""


class Nav(Body):
    """Konum ve hız (16 bayt)."""
    _fields_ = [("lat", c_int32),           # 1e-7 derece
                ("lon", c_int32),
                ("alt", c_int16),           # m
                ("speed", c_uint16),        # m/s
                ("heading", c_uint16),      # 0.01 derece
                ("quality", c_uint8),       # 0 yok, 1 2D, 2 3D
                ("satellites", c_uint8)]


class Status(Body):
    """DUT -> bench, periyodik (236 bayt).

    mode: 0 açılıyor, 1 PBIT, 2 çalışıyor, 3 IBIT, 7 arıza; pbit / ibit: 0 yapılmadı, 1 geçti, 2 kaldı.
    """
    _fields_ = [("mode", c_uint8), ("pbit", c_uint8), ("ibit", c_uint8), ("submode", c_uint8),
                ("faults", c_uint32),               # arıza bitleri
                ("uptime", c_uint32),               # ms
                ("nav", Nav),
                ("temps", c_int16 * 8),             # 0.1 °C
                ("voltages", c_uint16 * 16),        # mV
                ("currents", c_uint16 * 16),        # mA
                ("counters", c_uint32 * 24),        # olay sayaçları
                ("sw_version", c_char * 16),        # "1.4.2"
                ("serial", c_char * 16)]            # yalnızca variant A'da var


class Command(Body):
    """Bench -> DUT (116 bayt).

    command: 0 yok, 1 IBIT çalıştır, 2 yeniden başlat; mode_req: istenen alt mod (status.submode'a yansır).
    """
    _fields_ = [("command", c_uint8), ("mode_req", c_uint8), ("ibit_req", c_uint8), ("spare", c_uint8),
                ("nav_ref", Nav),                   # referans konum
                ("limits", c_uint16 * 16),
                ("gains", c_int32 * 16)]
