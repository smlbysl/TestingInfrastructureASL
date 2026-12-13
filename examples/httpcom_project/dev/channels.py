"""Kanallar: yalnızca mantıksal ad. Hangi adaptörün taşıdığını (HttpCom, simülasyon ...) istasyon dosyası söyler.

    "rs422.p1"      link rs422, port p1     HttpCom'da protokol "serials", arayüz no 1 (port adının rakamları)
    "ethernet.p1"   link ethernet, port p1  HttpCom'da protokol "ethernet", arayüz no 1

HttpCom paketi bütün verir, bu yüzden paket sınırı (Framing / LengthSplitter) gerekmez. Aynı kanal ileride
doğrudan seri porttan (via = "serial") okunacaksa Framing(stream=LengthSplitter(...)) eklenir.
"""

from asl_testing import Channel, ChannelSet


class DevChannels(ChannelSet):
    CONTROL = Channel("rs422.p1")       # komut / durum (RS-422)
    DATA = Channel("ethernet.p1")       # veri istek / rapor (Ethernet, UDP)
