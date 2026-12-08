"""Transport: moves bytes between a channel and its HttpCom interface.

TX: envelope -> adapter.send
RX: frames_of: what the adapter read -> splitter -> envelope -> RxFrame (used by RxSink)
Knows channels and bytes only, not messages, signatures or timing.
"""

__author__ = "İsmail Baysal"

from dataclasses import dataclass
from typing import Optional

from asl_testing.channel.channel import Channel
from asl_testing.adapter.base import Adapter, Polled


@dataclass(frozen=True)
class RxFrame:
    channel: Channel
    data: bytes                         # message bytes (envelope removed); the wire if rejected
    wire: bytes                         # bytes on the line
    timestamp: Optional[float]          # HttpCom time in seconds
    host_time: float                    # host time (time.time) of the read
    accepted: bool = True               # False: the channel's envelope rejected the packet


class Transport:
    def __init__(self, adapter: Adapter):
        self.adapter = adapter

    def send(self, channel: Channel, data: bytes) -> tuple[bytes, Optional[float]]:
        """Sends message bytes on a channel; returns the bytes on the line and the adapter's time of the send."""
        wire = channel.framing.envelope.on_send(data)
        return wire, self.adapter.send(channel, wire)


def frames_of(channel: Channel, polled: Polled, host_time: float) -> list[RxFrame]:
    """What the adapter received on a channel -> frames: splitter, then envelope of each packet."""
    frames = []
    for received in polled.received:
        for wire in channel.framing.splitter.split(received.data):
            data = channel.framing.envelope.on_receive(wire)
            accepted = data is not None
            frames.append(RxFrame(channel, data if accepted else wire, wire, received.timestamp, host_time, accepted))
    return frames
