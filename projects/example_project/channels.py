"""Channels of the project: logical names only. What carries them is given to the adapter (lines.py)."""

__author__ = "İsmail Baysal"

from asl_testing import Channel, ChannelSet, Framing
from projects.example_project.framing import EthHeader


class MyChannels(ChannelSet):
    CONTROL = Channel("rs422.p0")                                   # RS-422 control messages
    DIAG = Channel("ethernet.p1", Framing(envelope=EthHeader()))    # Ethernet, with the 8-byte header
    SER2 = Channel("rs422.p2")                                      # RS-422, messages identified by the channel
