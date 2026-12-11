"""RX of the frame: the sink and one watchdog thread. The frame does not read; the adapter does.

The adapter reads its channels (HttpComAdapter: one HttpComRead-<channel> thread each) and gives what it read to
the sink (runtime/sink.py), which handles it in that thread: events, dispatcher, message.

Watchdog (RxWatchdog), every interval:
1. logs an error once for a channel that has RX messages but is not read by the adapter
2. checks periodic RX messages for timeout on the HttpCom clock (RxTimeout / RxRestored); the messages of a
   manual adapter (read only when the test asks) are not checked
"""

__author__ = "İsmail Baysal"
import logging
import threading
import time
from typing import Optional, Sequence

from asl_testing.adapter.base import Adapter
from asl_testing.runtime.clock import HttpComClock
from asl_testing.runtime.dispatcher import Dispatcher
from asl_testing.runtime.sink import RxSink
from asl_testing.events.bus import EventBus
from asl_testing.events.types import RxRestored, RxTimeout
from asl_testing.message.base import BaseMessageStructure
from asl_testing.channel.channel import Channel


class RxWatchdog:
    def __init__(self, adapter: Adapter, dispatcher: Dispatcher, bus: EventBus,
                 projects: Sequence[type[BaseMessageStructure]], interval: float, log=None):
        self.adapter = adapter
        self.bus = bus
        self.projects = projects
        self.log = log or logging.getLogger(__name__)
        self.interval = interval                    # seconds between two checks
        self.clock = HttpComClock()
        self.sink = RxSink(dispatcher, bus, self.clock, log=self.log)     # handles what the adapter read
        self._late: set[int] = set()                # id() of late messages; ctypes objects are not hashable
        self._unread: set[Channel] = set()          # channels with RX messages the adapter does not read (logged)
        self._started = time.monotonic()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def channels(self) -> set[Channel]:
        """Channels that have RX messages."""
        found = set()
        for project in self.projects:
            for reg in project.families():
                found |= reg.channels
        return found

    def check(self) -> None:
        """One cycle of the watchdog (also callable from a test without threads)."""
        self._check_unread()
        for project in self.projects:
            for reg in project.families():
                for msg in list(reg.periodic_rx):
                    self._check_timeout(msg)

    def _check_unread(self) -> None:
        for channel in self.channels() - self._unread:
            if not self.adapter.reads(channel):
                self._unread.add(channel)
                self.log.error("%s has RX messages but the adapter does not read it (not in channels=)", channel)

    def reset(self) -> None:
        """Forgets late messages and logged channels (between tests: id() of a dropped message can be reused)."""
        self._late.clear()
        self._unread.clear()
        self._started = time.monotonic()

    # ---------------------------------------------------------------- timeouts

    def _check_timeout(self, msg: BaseMessageStructure) -> None:
        if self.adapter.manual_for(msg._channel):
            return                                          # read only when the test asks: no timeout
        rx = msg._rx
        limit = rx.timing.period * rx.timing.tolerance
        age = self._age(rx)
        late = id(msg) in self._late
        if age > limit and not late:
            self._late.add(id(msg))
            self.log.warning("%s on %s not received for %.3f s (period %s s)", type(msg).__name__,
                             msg._channel, age, rx.timing.period)
            self.bus.publish(RxTimeout(msg, age, time.time()))
        elif age <= limit and late:
            self._late.discard(id(msg))
            self.log.info("%s on %s received again", type(msg).__name__, msg._channel)
            self.bus.publish(RxRestored(msg, time.time()))

    def _age(self, rx) -> float:
        """Age of the last packet on the HttpCom clock (host clock until a HttpCom time is known)."""
        now = self.clock.now()
        if rx.timestamp is not None and now is not None:
            return now - rx.timestamp
        # Never received: count from the later of the start and object creation.
        since = rx.last_time if rx.last_time is not None else max(self._started, rx.created)
        return time.monotonic() - since

    # ---------------------------------------------------------------- thread

    def start(self) -> None:
        self._started = time.monotonic()
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="RxWatchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    def _watch(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.check()
            except Exception:                       # the watchdog must not die: timeouts would stop silently
                self.log.exception("RX watchdog check failed")
