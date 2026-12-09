"""Channels of the project: one per HttpCom interface. Messages get them as class defaults (_channel)."""

__author__ = "İsmail Baysal"

from asl_testing import ChannelSet, EthernetChannel, Framing, LengthSplitter, Rs422Channel
from projects.example_project.framing import EthHeader
from projects.example_project.settings import ENDIAN


def serial_stream() -> LengthSplitter:
    """Packet boundaries on a serial line (a project setting): messageLength (byte 12, 2 bytes) counts the
    whole packet. Used only where the line is a byte stream (SerialAdapter); HttpCom gives whole packets."""
    return LengthSplitter(length_at=12, length_size=2, endian=ENDIAN, max_length=1024)


class MyChannels(ChannelSet):
    CONTROL = Rs422Channel(0, Framing(stream=serial_stream()))  # RS-422 control messages
    DIAG = EthernetChannel(1, Framing(envelope=EthHeader()))    # Ethernet, with the 8-byte header
    SER2 = Rs422Channel(2, Framing(stream=serial_stream()))     # RS-422, messages identified by the channel
