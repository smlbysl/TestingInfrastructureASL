"""CommLogger: writes every received and sent packet to a CSV file.

One subscription to all events, so the lines keep publish order. Raw bytes are written, so any
field can be decoded later with the message class.

Columns: host_time, httpcom_time, direction, channel, message, signature, length, data

Per test: test_file is a function that returns the file of the running test (None between tests); the packets
are written there too (the pytest plugin: results/<run>/<test>/traffic.csv). end_test() closes it.
"""

__author__ = "İsmail Baysal"
import csv
import threading
from datetime import datetime
from typing import Callable, Optional

from asl_testing.comm import Comm
from asl_testing.events.types import InvalidReceived, MessageReceived, MessageSent, UnknownReceived

HEADER = ["host_time", "httpcom_time", "direction", "channel", "message", "signature", "length", "data", "note"]
DIRECTIONS = {
    MessageReceived: "RX",
    MessageSent: "TX",
    InvalidReceived: "RX-INVALID",
    UnknownReceived: "RX-UNKNOWN",
}


class CommLogger:
    def __init__(self, comm: Comm, path: str, test_file: Optional[Callable[[], Optional[str]]] = None):
        self.path = path
        self._file = open(path, "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        self._writer.writerow(HEADER)
        self.test_file = test_file
        self._test_path: Optional[str] = None
        self._test_out = None
        self._lock = threading.Lock()
        self._sub = comm.subscribe(object, self._on_event)

    @property
    def subscriptions(self) -> tuple:
        """Its subscriptions on the event bus (Bench.service keeps them)."""
        return (self._sub,)

    def _on_event(self, event) -> None:
        direction = DIRECTIONS.get(type(event))
        if direction is None:
            return
        if getattr(event, "fault", None):
            direction = "TX-FAULT"
        msg = getattr(event, "message", None)
        row = [
            _host_time(event.host_time),
            _httpcom_time(getattr(event, "timestamp", None)),
            direction,
            str(event.channel) if event.channel is not None else "",
            type(msg).__name__ if msg is not None else "",
            f"0x{msg._signature_id:X}" if msg is not None and msg._signature_id is not None else "",
            len(event.raw),
            event.raw.hex(" "),
            _note(event),
        ]
        self._writer.writerow(row)
        self._file.flush()
        with self._lock:
            out = self._test_writer()
            if out is not None:
                out[1].writerow(row)
                out[0].flush()

    def _test_writer(self):
        path = self.test_file() if self.test_file is not None else None
        if path != self._test_path:
            self._close_test()
            if path:
                f = open(path, "a", newline="", encoding="utf-8")
                w = csv.writer(f)
                if f.tell() == 0:
                    w.writerow(HEADER)
                self._test_out, self._test_path = (f, w), path
        return self._test_out

    def _close_test(self) -> None:
        if self._test_out is not None:
            self._test_out[0].close()
        self._test_out, self._test_path = None, None

    def end_test(self) -> None:
        """The file of the test is closed (after bench.flush(), at the end of the test)."""
        with self._lock:
            self._close_test()

    def close(self) -> None:
        """Call after comm.close(), so queued events are written first."""
        self.end_test()
        self._file.close()


def _note(event) -> str:
    """Remarks on the packet: the injected fault of a TX, the extra bytes of an RX."""
    fault = getattr(event, "fault", None)
    if fault:
        return f"fault: {fault}"
    extra = getattr(event, "extra", 0)
    return f"extra: {extra} bytes" if extra else ""


def _host_time(t: float) -> str:
    return datetime.fromtimestamp(t).isoformat(sep=" ", timespec="milliseconds")


def _httpcom_time(t: Optional[float]) -> str:
    return "" if t is None else f"{t:.6f}"
