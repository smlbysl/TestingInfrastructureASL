"""RxSink: what the adapter received on a channel -> events and messages.

    deliver(channel, polled)    RxOverflow (if the adapter lost packets), then for each packet:
                                splitter / envelope -> clock -> WireReceived -> dispatcher
    fail(channel, error)        a read failed: LinkError

Called by the RX thread of the frame (adapters that do not read themselves), by the reading thread of an
adapter that does (UtsAdapter with channels), and by comm.receive(). One channel is handled by one thread at
a time (a lock per channel), so the packets of a channel keep their order. A packet that fails in the
dispatcher is logged and skipped; the caller goes on.
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time

from asl_testing.adapter.base import Polled
from asl_testing.channel.channel import Channel
from asl_testing.events.bus import EventBus
from asl_testing.events.types import LinkError, RxOverflow, WireReceived
from asl_testing.runtime.clock import UtsClock
from asl_testing.runtime.dispatcher import Dispatcher
from asl_testing.runtime.transport import RxFrame, frames_of


class RxSink:
    def __init__(self, dispatcher: Dispatcher, bus: EventBus, clock: UtsClock, log=None):
        self.dispatcher = dispatcher
        self.bus = bus
        self.clock = clock
        self.log = log or logging.getLogger(__name__)
        self._locks: dict[Channel, threading.Lock] = {}
        self._guard = threading.Lock()                  # creating a lock in _locks

    def deliver(self, channel: Channel, polled: Polled) -> list[RxFrame]:
        """Handles what the adapter received on a channel; returns the frames."""
        host_time = time.time()
        with self._lock(channel):
            if polled.overflow:
                self.log.warning("receive buffer of %s overflowed: packets were lost", channel)
                self.bus.publish(RxOverflow(channel, host_time))
            frames = frames_of(channel, polled, host_time)
            for frame in frames:
                self.clock.update(frame.timestamp)
                self.bus.publish(WireReceived(frame.channel, frame.wire, frame.timestamp, frame.host_time))
                try:
                    self.dispatcher.dispatch(frame)
                except Exception:
                    self.log.exception("RX of a %d byte packet on %s failed", len(frame.data), channel)
        return frames

    def fail(self, channel: Channel, error: Exception) -> None:
        """A read of the channel failed (call it inside the except block: the traceback is logged)."""
        self.log.exception("UTS poll failed on %s", channel)
        self.bus.publish(LinkError(channel, "poll", error, time.time()))

    def _lock(self, channel: Channel) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(channel, threading.Lock())
