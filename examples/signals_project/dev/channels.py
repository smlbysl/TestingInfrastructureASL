"""Kanallar: yalnızca mantıksal ad ve paketleme. Hangi adaptörün taşıdığını istasyon dosyası söyler.

    CTRL  "rs422.p1"    variant A: DUT'un dış arayüzü (bayt akışı, paket sınırını messageLength verir)
    BUS   "mil1553.1"   variant B: aynı arayüz 1553 üzerinden (bench BC, DUT RT 5)

Bir istasyon yalnızca kendi variant'ının hattını yazar: bench diğer variant'ın hattını kendiliğinden düşürür.
"""

from asl_testing import Channel, ChannelSet, Framing, LengthSplitter, Mil1553Channel
from dev.settings import ENDIAN


def stream() -> LengthSplitter:
    """messageLength başlıkta 6. bayttan başlar, 2 bayt, tüm paketi sayar."""
    return LengthSplitter(length_at=6, length_size=2, endian=ENDIAN, max_length=512)


class DevChannels(ChannelSet):
    CTRL = Channel("rs422.p1", Framing(stream=stream()))
    BUS = Mil1553Channel("mil1553.1", byte_order=ENDIAN)
