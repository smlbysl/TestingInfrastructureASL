"""Kanallar: yalnızca mantıksal ad ve paketleme. Onu hangi adaptörün taşıdığını istasyon dosyası söyler.

    CTRL  "rs422.p1"     DUT'un kontrol hattı (komut / durum)
    BUS   "rs485.p2"     sensör hattı: DUT sorar, bench'teki sensör düğümü cevaplar
    DATA  "ethernet.p1"  DUT'un veri hattı (istek / rapor)
    MON   "ethernet.p2"  saat hattı: bench'teki saat düğümü periyodik zaman basar, DUT onaylar

Seri hatlar bayt akışıdır (Moxa): paket sınırını messageLength verir (stream). HttpCom ve UDP paketi bütün verir.
"""

from asl_testing import Channel, ChannelSet, Framing, LengthSplitter
from dev.settings import ENDIAN


def stream() -> LengthSplitter:
    """messageLength başlıkta 6. bayttan başlar, 2 bayt, tüm paketi sayar."""
    return LengthSplitter(length_at=6, length_size=2, endian=ENDIAN, max_length=256)


class DevChannels(ChannelSet):
    CTRL = Channel("rs422.p1", Framing(stream=stream()))
    BUS = Channel("rs485.p2", Framing(stream=stream()))
    DATA = Channel("ethernet.p1")
    MON = Channel("ethernet.p2")
