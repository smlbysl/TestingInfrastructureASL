"""HttpComClock: estimate of the current HttpCom time for RX timeouts.

HttpCom reports time only with packets, so: last HttpCom timestamp + host time passed since then.
Updated by the RX thread of every channel, read by the watchdog.
"""

__author__ = "İsmail Baysal"
import threading
import time
from typing import Optional


class HttpComClock:
    def __init__(self):
        self._lock = threading.Lock()
        self._httpcom: Optional[float] = None
        self._host: Optional[float] = None

    def update(self, timestamp: Optional[float]) -> None:
        if timestamp is None:
            return
        with self._lock:
            if self._httpcom is None or timestamp >= self._httpcom:
                self._httpcom = timestamp
                self._host = time.monotonic()

    def now(self) -> Optional[float]:
        """Estimated HttpCom time, or None before the first timestamp."""
        with self._lock:
            if self._httpcom is None:
                return None
            return self._httpcom + (time.monotonic() - self._host)
