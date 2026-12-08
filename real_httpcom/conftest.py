"""Fixtures of the real HttpCom tests: a probe message, the adapter and an opened Comm (closed after each test)."""

__author__ = "İsmail Baysal"

from ctypes import c_uint8, c_uint32

import pytest

from asl_testing import BaseMessageStructure, Comm
from real_httpcom import settings


class ProbeProject(BaseMessageStructure, endian="little"):
    """Test messages: no signature, found by channel (one RX message per channel)."""
    _signature = None


class Probe(ProbeProject):
    """16 bytes: sequence number + pattern. Even size, so it also fits 16-bit words."""
    _fields_ = [("seq", c_uint32), ("data", c_uint8 * 12)]


@pytest.fixture
def adapter():
    """RealHttpComAdapter on RealChannels, not opened; closed after the test."""
    a = settings.make_adapter(settings.RealChannels, poll_interval=settings.POLL_INTERVAL)
    yield a
    a.close()


@pytest.fixture
def comm(adapter):
    """Opened Comm on the adapter (opening also opens the adapter); closed after the test."""
    ProbeProject.clear_registry()
    c = Comm(adapter, [ProbeProject])
    c.open()
    yield c
    c.close()
