"""Projenin ayarları: bayt sırası ve adresler (source / destination id)."""

ENDIAN = "little"

HOST = 0x01         # test bilgisayarı (bench)
DUT = 0x10          # test edilen cihaz
SENSOR = 0x20       # bench'in simüle ettiği sensör birimi (BUS hattı)
CLOCK = 0x30        # bench'in simüle ettiği saat birimi (MON hattı)
