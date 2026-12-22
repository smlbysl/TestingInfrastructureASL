"""Channels of all variants; a station writes only the lines of its own variant."""

__author__ = "İsmail Baysal"

from asl_testing import Channel, ChannelSet


class Channels(ChannelSet):
    CTRL = Channel("rs422.p1")              # variants A and C
    LAN = Channel("ethernet.p1")            # variant B
