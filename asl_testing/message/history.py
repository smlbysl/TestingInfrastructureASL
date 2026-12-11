"""Message history: the last N received packets of a message, in order.

The object shows only the last packet; packets that arrive together in one HttpCom poll are all kept here.
Reading does not remove records, so every reader keeps its own mark. The history lasts for the whole run (a message
made again takes over the history of the one before, message/registry.py); this_case() / case_mark() give the part
of the running test case.

    mark = status.rx_history.mark()
    ...
    for rec in status.rx_history.since(mark):
        print(rec.seq, rec.timestamp, rec.snapshot().speed)
"""

__author__ = "İsmail Baysal"

import itertools
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

_log = logging.getLogger(__name__)
_seq = itertools.count(1)               # one order for all messages
_last = 0                               # the last seq given
_case_start = 0                         # seq at the start of the running test case (case_mark)


def next_seq() -> int:
    global _last
    _last = next(_seq)
    return _last


def begin_case() -> None:
    """A test case starts (the bench calls it): case_mark() is the position now."""
    global _case_start
    _case_start = _last


def case_mark() -> int:
    """Mark of the start of the running test case: history.since(case_mark()) are the packets of this test.
    The history itself is kept for the whole run (earlier tests' packets stay; since(0) gives them too)."""
    return _case_start


@dataclass(frozen=True)
class Record:
    """One received packet."""
    seq: int                            # arrival order over all messages
    timestamp: Optional[float]          # HttpCom time in seconds
    host_time: float                    # host time (time.time)
    image: bytes                        # ctypes layout of the message
    cls: type                           # message class

    def snapshot(self):
        """Separate object with the values of this packet (not registered, no channel or state)."""
        return self.cls.from_buffer_copy(self.image)


class MessageHistory:
    """Last `capacity` records of one message; the oldest is dropped when full."""

    def __init__(self, capacity: int, name: str = ""):
        if capacity < 1:
            raise ValueError("history capacity must be at least 1")
        self.capacity = capacity
        self.name = name
        self.dropped = 0                # records pushed out by newer ones
        self._records: deque[Record] = deque(maxlen=capacity)
        self._cond = threading.Condition()

    def push(self, record: Record) -> None:
        """Adds a record (RX thread). Warns once when the first record is dropped."""
        with self._cond:
            if len(self._records) == self.capacity:
                self.dropped += 1
                if self.dropped == 1:
                    _log.warning("history of %s is full (%d records): older packets are dropped",
                                 self.name or "message", self.capacity)
            self._records.append(record)
            self._cond.notify_all()

    def mark(self) -> int:
        """Current position; since() and wait_for() look only after it."""
        with self._cond:
            return self._records[-1].seq if self._records else 0

    def since(self, mark: int) -> list[Record]:
        """Records after mark, oldest first."""
        with self._cond:
            return [r for r in self._records if r.seq > mark]

    def this_case(self) -> list[Record]:
        """Records received since the running test case started (case_mark()), oldest first."""
        return self.since(_case_start)

    def between(self, start: int, end: int) -> list[Record]:
        """Records after mark start up to mark end (both from mark()), oldest first."""
        with self._cond:
            return [r for r in self._records if start < r.seq <= end]

    def last(self) -> Optional[Record]:
        with self._cond:
            return self._records[-1] if self._records else None

    def wait_for(self, predicate: Callable[[object], bool], after: int, timeout: float) -> Optional[Record]:
        """First record after `after` whose snapshot satisfies predicate, or None on timeout.

        Wakes up when a record arrives. Each record is tested once. predicate runs outside the lock, so a slow
        predicate does not hold up the RX thread that adds the records.
        """
        deadline = time.monotonic() + max(0.0, timeout)
        checked = after
        while True:
            with self._cond:
                new = [r for r in self._records if r.seq > checked]
                if not new:
                    left = deadline - time.monotonic()
                    if left <= 0 or not self._cond.wait_for(
                            lambda: bool(self._records) and self._records[-1].seq > checked, left):
                        return None
                    continue
            for record in new:
                checked = record.seq
                if predicate(record.snapshot()):
                    return record

    def clear(self) -> None:
        with self._cond:
            self._records.clear()
            self.dropped = 0

    def __len__(self) -> int:
        with self._cond:
            return len(self._records)
