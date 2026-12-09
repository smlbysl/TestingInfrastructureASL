"""Projenin ayarları: bayt sırası ve adresler."""

ENDIAN = "big"          # RS422 başlığı, gövde ve model; 1553 kelimeleri de big (kanalda byte_order="big")

HOST = 0x01             # test bilgisayarı (bench)
DUT = 0x10              # test edilen cihaz
RT = 5                  # variant B: DUT'un 1553 uzak terminal adresi
