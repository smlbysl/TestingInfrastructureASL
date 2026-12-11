"""RX / TX state of a message object: the values that change while it is used.

count is written only by the RX (or TX) thread and read once by check_new / check_sent, so no packet is lost
between two checks. A Condition wakes the waiters (wait_new / wait_sent) as soon as the count grows: no polling.
"""

__author__ = "İsmail Baysal"

import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from asl_testing.message.history import MessageHistory
from asl_testing.message.timing import Timing


@dataclass
class RxState:
    timing: Timing
    timestamp: Optional[float] = None    # HttpCom time of the last valid packet (seconds)
    last_time: Optional[float] = None    # host time of the last valid packet (time.monotonic)
    host_time: Optional[float] = None    # host time of the last valid packet (time.time)
    count: int = 0                       # valid packets
    errors: int = 0                      # packets that failed validation
    created: float = field(default_factory=time.monotonic)
    history: Optional[MessageHistory] = None
    _seen: int = 0                       # count at the last check_new()
    _cond: threading.Condition = field(default_factory=threading.Condition, repr=False, compare=False)

    def on_receive(self, timestamp: Optional[float] = None) -> None:
        with self._cond:
            self.timestamp = timestamp
            self.last_time = time.monotonic()
            self.host_time = time.time()
            self.count += 1
            self._cond.notify_all()

    def wait_new(self, timeout: float) -> int:
        """Waits until a packet came since the last check_new() (at most timeout s); returns check_new()."""
        with self._cond:
            self._cond.wait_for(lambda: self.count > self._seen, timeout)
            return self.check_new()

    def check_new(self) -> int:
        """Valid packets since the last call; clears the count (under the lock: a wait_new in another thread
        and this call never both take the same packets)."""
        with self._cond:
            count = self.count
            new = count - self._seen
            self._seen = count
            return new

    def peek_new(self) -> int:
        """Like check_new() without clearing."""
        with self._cond:
            return self.count - self._seen

    def on_error(self) -> None:
        self.errors += 1

    def age(self) -> Optional[float]:
        """Seconds since the last packet, or None."""
        if self.last_time is None:
            return None
        return time.monotonic() - self.last_time


@dataclass
class TxState:
    timing: Timing
    last_time: Optional[float] = None    # host time of the last successful send (time.monotonic)
    host_time: Optional[float] = None    # host time of the last successful send (time.time)
    count: int = 0                       # successful sends
    _seen: int = 0                       # count at the last check_sent()
    _cond: threading.Condition = field(default_factory=threading.Condition, repr=False, compare=False)

    def on_send(self) -> None:
        with self._cond:
            self.last_time = time.monotonic()
            self.host_time = time.time()
            self.count += 1
            self._cond.notify_all()

    def wait_sent(self, timeout: float) -> int:
        """Waits until a send happened since the last check_sent() (at most timeout s); returns check_sent()."""
        with self._cond:
            self._cond.wait_for(lambda: self.count > self._seen, timeout)
            return self.check_sent()

    def check_sent(self) -> int:
        """Successful sends since the last call; clears the count (under the lock, see RxState.check_new)."""
        with self._cond:
            count = self.count
            new = count - self._seen
            self._seen = count
            return new

    def peek_sent(self) -> int:
        """Like check_sent() without clearing."""
        with self._cond:
            return self.count - self._seen
