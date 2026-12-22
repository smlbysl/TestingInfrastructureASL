"""Channels of both variants; a station writes only the line of its own variant."""

__author__ = "İsmail Baysal"

from asl_testing import Channel, ChannelSet


class Channels(ChannelSet):
    CTRL = Channel("rs422.p1")              # variant A
    BUS = Channel("mil1553.p1")             # variant B
