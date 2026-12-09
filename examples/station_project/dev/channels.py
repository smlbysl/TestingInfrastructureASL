"""Kanallar: yalnızca mantıksal ad ve paketleme. Hangi adaptörün taşıdığını istasyon dosyası söyler.

    "rs422.p1"     link rs422, port p1   (HttpCom'da arayüz no 1: port adının rakamları)
    "rs485.p1"     link rs485, port p1   (aynı no, başka link: HttpCom'da da ayrı tampon)
    "ethernet.p1"  Ethernet, port p1
"""

from asl_testing import Channel, ChannelSet, Framing, LengthSplitter


def stream() -> LengthSplitter:
    """Seri hatta paket sınırı: messageLength (12. bayt, 2 bayt) tüm paketi sayar. Yalnızca hat bayt akışı
    olduğunda kullanılır (via serial); HttpCom paketi bütün verir."""
    return LengthSplitter(length_at=12, length_size=2, endian="little", max_length=1024)


class DevChannels(ChannelSet):
    CONTROL = Channel("rs422.p1", Framing(stream=stream()))     # komut / durum
    BUS = Channel("rs485.p1", Framing(stream=stream()))         # RS-485 sorgu hattı
    DIAG = Channel("ethernet.p1")                               # tanı raporları
    MONITOR = Channel("ethernet.p2")                            # izleme akışı
