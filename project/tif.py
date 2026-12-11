"""TIF (target instrumentation) over the project's own line.

TIF has no line of its own: its payloads travel inside two messages reserved in the ICD,
one command (test -> device) and one response (device -> test). Framing, header, CRC and the
UTS side are what Comm already does for every other message, so TIF traffic shows up in
comm.log and comm_history.csv next to the rest.

    transport = TifTransport(comm)               # in baseline(), BEFORE comm.mark_baseline()
    tif = tif_client.Tif(transport, "tif_points.def", key_fn=...)
    tif.connect(); tif.unlock()
    tif.override("FI_SPEED", 999.0)

The host client (tif_client.py) and the def file come from the TIF repository
(InsrumentationAndXcp). Its location is taken from the TIF_ROOT environment variable.
"""
import os
import queue
import sys
from ctypes import c_uint8, c_uint16
from typing import Optional

from generic.enumerations import Direction
from project.project import Family1
from project.types import CRC16

# ---------------------------------------------------------------- ICD (edit for the project)

TIF_SRC, TIF_DEST = 0x01, 0x02          # test station / device ids in the header
MSG_TIF_CMD = 0x7F01                    # test -> device
MSG_TIF_RSP = 0x7F02                    # device -> test
TIF_MAX_PAYLOAD = 64                    # must match TIF_MAX_PAYLOAD in the target's tif_config.h


class _TifMessage(Family1):
    """Header + count + payload (variable size) + CRC16."""
    _fields_ = [
        ("count",       c_uint16),
        ("payload",     c_uint8 * TIF_MAX_PAYLOAD),
        ("checksum",    CRC16),
    ]
    _variable_size = True

    def body_size(self) -> int:
        return type(self).payload.offset + self.count

    def data(self) -> bytes:
        return bytes(self.payload[:self.count])

    def set_data(self, data: bytes) -> None:
        if len(data) > TIF_MAX_PAYLOAD:
            raise ValueError(f"TIF payload {len(data)} > {TIF_MAX_PAYLOAD}")
        self.count = len(data)
        self.payload[:len(data)] = data


class tif_cmd(_TifMessage):
    pass


class tif_rsp(_TifMessage):
    pass


# ---------------------------------------------------------------- transport for tif_client.Tif

class TifTransport:
    """send(payload) / recv(timeout): what tif_client.Tif needs, carried by Comm.

    Create it before comm.mark_baseline(): comm.reset() removes listeners added after the baseline.
    """

    def __init__(self, comm, channel=None):
        kw = {} if channel is None else {"channel": channel}
        self.comm = comm
        self.cmd = tif_cmd(TIF_SRC, TIF_DEST, MSG_TIF_CMD, direction=Direction.TX, **kw)
        self.rsp = tif_rsp(TIF_DEST, TIF_SRC, MSG_TIF_RSP, **kw)
        self._rx: "queue.Queue[bytes]" = queue.Queue()
        self.pending_tif: list = []                     # used by tif_client.Tif
        self._sub = comm.on_receive(self.rsp, lambda ev: self._rx.put(ev.snapshot().data()))

    def send(self, payload: bytes) -> None:
        with self.comm.tx.lock:                         # the object is shared with other senders
            self.cmd.set_data(payload)
        if not self.comm.send(self.cmd):
            raise IOError("TIF command could not be sent")

    def recv(self, timeout: float) -> Optional[bytes]:
        try:
            return self._rx.get(timeout=max(0.0, timeout))
        except queue.Empty:
            return None

    def flush(self) -> None:
        """Drops responses that were not read (e.g. between tests)."""
        while True:
            try:
                self._rx.get_nowait()
            except queue.Empty:
                return


# ---------------------------------------------------------------- host client from the TIF repository

def tif_root() -> str:
    root = os.environ.get("TIF_ROOT", os.path.join(os.path.dirname(__file__), "..", "..", "insrumentationandxcp"))
    return os.path.abspath(root)


def import_tif_client():
    """The tif_client module of the TIF repository (TIF_ROOT/host/tif_client.py)."""
    host = os.path.join(tif_root(), "host")
    if not os.path.isfile(os.path.join(host, "tif_client.py")):
        raise ImportError(f"tif_client.py not found under {host}; set TIF_ROOT to the TIF repository")
    if host not in sys.path:
        sys.path.insert(0, host)
    import tif_client
    return tif_client
