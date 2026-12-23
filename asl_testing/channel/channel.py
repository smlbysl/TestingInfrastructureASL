"""Channel: a logical interface of the project, by name, and how its bytes are framed.

    class MyChannels(ChannelSet):
        CONTROL = Channel("rs422.p1")
        DIAG    = Channel("ethernet.p1", Framing(envelope=EthHeader()))
        BUS_A   = Channel("mil1553.p1", byte_order="big")

A channel knows nothing of what carries it. The name is free; the library does not read it ("rs422.p1" is only a
habit). Which adapter carries a channel, and with which settings, is given to the adapter (its lines:
{channel: {settings}}), not to the channel: the channel belongs to the project, the adapter to the station.

Messages get their channel as a class default (_channel). Equality is identity: each channel is defined once
in the project. byte_order is the order of the 16-bit words of a MIL-STD-1553 channel; it must match the
message structures (other channels do not use it).
"""

__author__ = "İsmail Baysal"

from dataclasses import dataclass, field
from typing import Iterable, Iterator

from asl_testing.channel.framing import Framing, StreamSplitter


@dataclass(eq=False)
class Channel:
    name: str
    framing: Framing = field(default_factory=Framing)
    byte_order: str = "little"                  # of the 16-bit words (MIL-STD-1553)

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError(f"a channel needs a name, e.g. Channel(\"rs422.p1\"), not {self.name!r}")

    def __str__(self) -> str:
        return self.name


class ChannelSet:
    """Channels of a project: collects them and checks that no name is used twice."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        check_channels(cls.all())

    @classmethod
    def all(cls) -> Iterator[Channel]:
        for klass in reversed(cls.__mro__):
            for value in vars(klass).values():
                if isinstance(value, Channel):
                    yield value


def check_channels(channels: Iterable[Channel]) -> None:
    """One channel per name, and a StreamSplitter for each channel (it keeps the bytes of its channel)."""
    seen: dict[str, Channel] = {}
    splitters: dict[int, Channel] = {}
    for ch in channels:
        if ch.name in seen and seen[ch.name] is not ch:
            raise ValueError(f"two channels are named {ch.name!r}; a name is one channel")
        seen[ch.name] = ch
        splitter = ch.framing.splitter
        if isinstance(splitter, StreamSplitter) and splitters.setdefault(id(splitter), ch) is not ch:
            raise ValueError(f"{splitters[id(splitter)]} and {ch} share one splitter; give each channel its own")
