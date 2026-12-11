"""Test support for the project, usable from unittest, pytest and own scripts.

- shared_comm(): loads and opens the environment once per process; every test uses the same Comm.
  The setup file comes from the SETUP environment variable (default: setups/fake.toml).
- CommTestCase: base class; self.comm in every test, comm.reset() after every test.
- baseline(comm): what must run during every test; edit for the project.
- device_send(): plays the device side on the fake UTS.
- TIF: baseline() creates the TIF transport; shared_tif() and TifTestCase use it (see project/tif.py).
"""
import atexit
import os
import time
import unittest
from typing import Callable, Optional

from comm import Comm, FakeUtsClient
from generic.basemessage import BaseMessageStructure
from generic.enumerations import Direction
from generic.timing import Timing
from project.channels import MyChannels
from project.project import Family1, ProjectBase
from project.tif import TifTransport, import_tif_client, tif_root

DEFAULT_SETUP = "setups/fake.toml"

_comm: Optional[Comm] = None


def load_comm(setup: Optional[str] = None) -> Comm:
    """A new, not yet opened Comm for this project."""
    return Comm.load(setup or os.environ.get("SETUP", DEFAULT_SETUP), ProjectBase, MyChannels)


heartbeat: Optional[BaseMessageStructure] = None
tif_transport: Optional[TifTransport] = None


def baseline(comm: Comm) -> None:
    """Started once after open; reset() brings it back after every test."""
    global heartbeat, tif_transport
    heartbeat = Family1(0x01, 0x02, 0x30, direction=Direction.TX, tx=Timing(0.1))
    comm.start(heartbeat)
    # Its listener must exist before mark_baseline(), or reset() removes it after the first test.
    tif_transport = TifTransport(comm)


def shared_comm() -> Comm:
    """The Comm of this process: loaded, opened and baselined on first use, closed at exit."""
    global _comm
    if _comm is None:
        _comm = load_comm()
        _comm.open()
        baseline(_comm)
        _comm.mark_baseline()
        atexit.register(_comm.close)
    return _comm


class CommTestCase(unittest.TestCase):
    comm: Comm

    @classmethod
    def setUpClass(cls):
        cls.comm = shared_comm()

    def tearDown(self):
        self.comm.reset()


# ---------------------------------------------------------------- TIF

def tif_def_path() -> str:
    """The tif_points.def the target was built with: TIF_DEF, or the TIF repository's PC simulator."""
    return os.environ.get("TIF_DEF", os.path.join(tif_root(), "examples", "pc_sim", "tif_points.def"))


def tif_key(seed: int) -> int:
    """UNLOCK key of the project: the same algorithm as TifKey() in the target's tif_glue.cpp."""
    return seed ^ 0xA5A5A5A5


_tif = None


def shared_tif():
    """The tif_client.Tif of this process, on the shared Comm (not connected yet)."""
    global _tif
    if _tif is None:
        shared_comm()
        tc = import_tif_client()
        _tif = tc.Tif(tif_transport, tif_def_path(), key_fn=tif_key)
    return _tif


class TifTestCase(CommTestCase):
    """CommTestCase + self.tif: connected and unlocked before every test, disconnected after it.

    CONNECT resets every TIF state on the target (overrides, hooks, subscriptions), so each
    test starts from the unmodified software.
    """
    tif = None

    def setUp(self):
        super().setUp()
        tif_transport.flush()
        self.tif = shared_tif()
        self.tif.clear()
        self.tif.connect()
        self.tif.unlock()

    def tearDown(self):
        try:
            self.tif.disconnect()
        except Exception:                       # the device may be gone; reset() still has to run
            pass
        finally:
            super().tearDown()


# ---------------------------------------------------------------- helpers

def device_send(comm: Comm, msg: BaseMessageStructure, timestamp: Optional[float] = None) -> bytes:
    """Fake UTS only: puts msg on its link as if the device had sent it; returns the bytes on the line."""
    if not isinstance(comm.uts, FakeUtsClient):
        raise RuntimeError("device_send needs the fake UTS (setups/fake.toml)")
    wire = msg._channel.envelope.on_send(msg.pack())
    comm.uts.inject(msg._channel.link, wire, timestamp)
    return wire


def wait_until(condition: Callable[[], bool], timeout: float = 1.0, step: float = 0.005) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(step)
    return condition()
