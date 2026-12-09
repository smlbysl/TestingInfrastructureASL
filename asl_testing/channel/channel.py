"""Channel: one logical interface (link = line type, interface = its number) and its framing.

    class MyChannels(ChannelSet):
        CONTROL = Rs422Channel(0)
        DIAG    = EthernetChannel(1, Framing(envelope=EthHeader()))
        SER3    = Channel(link=Link.RS485, interface=1)
        BUS_A   = Mil1553Channel(1, byte_order="big")

A channel does not know what carries it: the station file maps its link and interface to a driver (HttpCom,
a Moxa COM port, UDP), and the HttpCom adapter maps the link to its own protocol definition. Protocol (HttpCom's
word) and framing (splitter, envelope) stay apart from the link.

Messages get their channel as a class default (_channel). Equality is identity: each channel is
defined once in the project, and an interface has one channel. Physical settings (IP, port, baud rate,
buffer) are not part of a channel; the HttpCom config of an interface is given to the HttpCom adapter (configs=).
"""

__author__ = "İsmail Baysal"

from dataclasses import dataclass, field
from enum import Enum
from typing import ClassVar, Iterable, Iterator, Optional, Union

from asl_testing.channel.framing import Framing


class Link(str, Enum):
    """Physical line type of a channel. Not the protocol of HttpCom: an adapter maps a link to what it needs
    (HttpCom: its protocol definition; a station file: a driver such as a Moxa COM port or UDP)."""

    RS232 = "rs232"
    RS422 = "rs422"
    RS485 = "rs485"
    ETHERNET = "ethernet"
    MIL1553 = "mil1553"

    def __str__(self) -> str:
        return self.value


@dataclass(eq=False)
class Channel:
    """A logical interface of the project, and how its bytes are framed.

        Channel("rs422.p1")                     # link "rs422", port "p1" (the name a station file uses)
        Channel("ethernet.p2", Framing(envelope=EthHeader()))
        Rs422Channel(0)                         # older form: Channel(link=Link.RS422, interface=0) = "rs422.0"

    The channel knows nothing of what carries it: a station file (asl_testing/station/) gives every logical
    name an adapter and the settings of the line. interface is the number of the line where an adapter needs one
    (HttpCom): the digits of the port name ("rs422.p1" -> 1) unless the station file gives another.
    """

    interface: Union[int, str]
    framing: Framing = field(default_factory=Framing)
    name: str = ""                              # set by ChannelSet
    link: Link = None                           # given, or the default of the subclass

    default_link: ClassVar[Optional[Link]] = None

    def __post_init__(self):
        self.port = None
        if isinstance(self.interface, str):
            link, sep, port = self.interface.partition(".")
            if not sep or not port:
                raise ValueError(f"channel {self.interface!r}: \"link.port\" expected, e.g. \"rs422.p1\"")
            if self.link is not None and Link(self.link) != Link(link):
                raise ValueError(f"channel {self.interface!r}: link {self.link} given twice")
            self.link = link
            self.port = port
            digits = "".join(ch for ch in port if ch.isdigit())
            self.interface = int(digits) if digits else None
        if self.link is None:
            self.link = self.default_link
        if self.link is None:
            raise ValueError("a channel needs a link: Channel(\"rs422.p1\") or Channel(link=Link.RS422, interface=0)")
        self.link = Link(self.link)
        if self.port is None:
            self.port = str(self.interface)

    @property
    def key(self) -> str:
        """The logical name: "rs422.p1" (Channel("rs422.p1")) or "rs422.0" (Rs422Channel(0))."""
        return f"{self.link.value}.{self.port}"

    def __str__(self) -> str:
        return self.name or self.key


@dataclass(eq=False)
class EthernetChannel(Channel):
    default_link = Link.ETHERNET


@dataclass(eq=False)
class Rs232Channel(Channel):
    default_link = Link.RS232


@dataclass(eq=False)
class Rs422Channel(Channel):
    default_link = Link.RS422


@dataclass(eq=False)
class Rs485Channel(Channel):
    default_link = Link.RS485


@dataclass(eq=False)
class Mil1553Channel(Channel):
    default_link = Link.MIL1553

    byte_order: str = "little"                  # of the 16-bit words; must match the message structures


class ChannelSet:
    """Channels of a project: names them and checks that no interface is used twice."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        for name, value in vars(cls).items():
            if isinstance(value, Channel):
                value.name = name
        check_channels(cls.all())

    @classmethod
    def all(cls) -> Iterator[Channel]:
        for klass in reversed(cls.__mro__):
            for value in vars(klass).values():
                if isinstance(value, Channel):
                    yield value


def check_channels(channels: Iterable[Channel]) -> None:
    """One channel per logical interface (link + number)."""
    seen: dict[tuple[str, int], Channel] = {}
    for ch in channels:
        if ch.key in seen:
            raise ValueError(f"{seen[ch.key]} and {ch} use the same interface {ch.key}; "
                             f"an interface has one channel")
        seen[ch.key] = ch
