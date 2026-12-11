"""TxScheduler: one-shot sends and one TX thread per channel for its periodic messages.

send(msg)      pack, envelope, HttpCom request and after_send under the lock of the message, so the scheduler
               and the test cannot mix up its counter; then WireSent and MessageSent.
               Different messages do not wait for each other; the HttpCom client sends one POST at a time
               per interface. Lock order: message -> interface.
start / stop   add / remove a periodic message; the next time is due + period, so the rate stays exact.
               Every channel has its own table and thread (Tx-<channel>), started with its first
               periodic message; a channel whose POST hangs does not hold up the others.
A message that is no longer registered (replaced by a new object) is dropped from the table.
A message whose pack fails (a callout or field hook raises) is not sent this time: the error is logged and a
LinkError("pack") is published; the thread and the other messages of the channel go on.
Late by a period or more (a POST hung): the late send goes out, one catch-up send follows, then the schedule
moves to now, so the device does not get a burst of the missed periods (comm.tx.catch_up = True: every missed
period is sent, the older behaviour).
Times use time.perf_counter(): time.monotonic() moves in 15.6 ms steps on Windows before Python 3.13.
"""

__author__ = "İsmail Baysal"
import logging
import threading
import time
from typing import Optional

from asl_testing.runtime.transport import Transport
from asl_testing.events.bus import EventBus
from asl_testing.events.types import LinkError, MessageSent, WireSent
from asl_testing.message.fault import apply_fault
from asl_testing.message.base import BaseMessageStructure
from asl_testing.channel.channel import Channel


class ChannelTx:
    """Periodic table and TX thread of one channel."""

    def __init__(self, channel: Channel):
        self.channel = channel
        # id(msg) -> [msg, next due time (monotonic)]; ctypes objects are not hashable
        self.table: dict[int, list] = {}
        self.wake = threading.Event()
        self.thread: Optional[threading.Thread] = None


class TxScheduler:
    def __init__(self, transport: Transport, bus: EventBus, log=None, catch_up: bool = False):
        self.transport = transport
        self.catch_up = catch_up                # True: every missed period is sent after a delay
        self.bus = bus
        self.log = log or logging.getLogger(__name__)
        self._lines: dict[Channel, ChannelTx] = {}
        self._guard = threading.Lock()          # _lines and starting a thread: one per channel
        self._running = False
        self._stop = threading.Event()

    def _line(self, channel: Channel) -> ChannelTx:
        with self._guard:
            line = self._lines.get(channel)
            if line is None:
                line = self._lines[channel] = ChannelTx(channel)
            return line

    # ---------------------------------------------------------------- sending

    def send(self, msg: BaseMessageStructure) -> bool:
        """Sends a message once; False if the HttpCom request failed (LinkError is published)."""
        with msg._lock:
            try:
                raw, image = msg._pack()
                raw, fault = apply_fault(msg, raw)
            except Exception as error:
                self.log.exception("pack of %s failed on %s; not sent", type(msg).__name__, msg._channel)
                self.bus.publish(LinkError(msg._channel, "pack", error, time.time()))
                return False
            if fault is not None:
                self.log.info("TX %s on %s with fault %s", type(msg).__name__, msg._channel, fault)
            try:
                wire, sent_time = self.transport.send(msg._channel, raw)
            except Exception as error:
                self.log.exception("HttpCom send of %s failed on %s", type(msg).__name__, msg._channel)
                self.bus.publish(LinkError(msg._channel, "send", error, time.time()))
                return False
            msg._sent()
        self.log.debug("TX %s on %s (%d bytes)", type(msg).__name__, msg._channel, len(raw))
        now = time.time()
        self.bus.publish(WireSent(msg._channel, msg, wire, now))
        self.bus.publish(MessageSent(msg, raw, now, image, sent_time, fault))
        return True

    # ---------------------------------------------------------------- periodic

    def start(self, msg: BaseMessageStructure) -> None:
        if msg._tx is None or not msg._tx.timing.is_periodic:
            raise ValueError(f"{type(msg).__name__} has no periodic TX timing (tx=Timing(period))")
        line = self._line(msg._channel)
        line.table[id(msg)] = [msg, time.perf_counter()]
        self.log.info("periodic TX started: %s every %s s", type(msg).__name__, msg._tx.timing.period)
        self._start_line(line)
        line.wake.set()

    def stop(self, msg: BaseMessageStructure) -> None:
        line = self._lines.get(msg._channel)
        if line is None or line.table.pop(id(msg), None) is None:
            return                                  # not running: nothing to stop
        self.log.info("periodic TX stopped: %s", type(msg).__name__)
        line.wake.set()

    def is_running(self, msg: BaseMessageStructure) -> bool:
        line = self._lines.get(msg._channel)
        return line is not None and id(msg) in line.table

    def running(self, channel: Optional[Channel] = None) -> list[BaseMessageStructure]:
        """Messages sent periodically now; with a channel, only those on it."""
        with self._guard:
            lines = list(self._lines.values())
        return [msg for line in lines if channel is None or line.channel is channel
                for msg, _ in list(line.table.values())]

    def tick(self, line: ChannelTx) -> Optional[float]:
        """Sends what is due on a channel; returns seconds to its next due message, None if there is none."""
        now = time.perf_counter()
        for key, entry in list(line.table.items()):
            msg, due = entry
            if not msg._registered:
                line.table.pop(key, None)
                continue
            if due <= now:
                try:
                    self.send(msg)
                except Exception:                   # never stop the thread of the channel
                    self.log.exception("periodic send of %s failed", type(msg).__name__)
                period = msg._tx.timing.period
                due += period
                if not self.catch_up and due <= now:  # a period or more late: one catch-up, then from now on
                    late = now - due + period
                    due = now
                    self.log.warning("%s on %s: periodic send %.3f s late; missed periods skipped",
                                     type(msg).__name__, msg._channel, late)
                entry[1] = due
        if not line.table:
            return None
        return max(0.0, min(due for _, due in list(line.table.values())) - time.perf_counter())

    # ---------------------------------------------------------------- threads

    def start_thread(self) -> None:
        """Starts the TX thread of every channel that has periodic messages; later ones start with start(msg)."""
        self._stop.clear()
        with self._guard:
            self._running = True
            lines = list(self._lines.values())
        for line in lines:
            if line.table:
                self._start_line(line)

    def stop_thread(self) -> None:
        """Stops every TX thread (a running request ends first, at most its timeout)."""
        self._stop.set()
        with self._guard:
            self._running = False
            lines = list(self._lines.values())
        for line in lines:
            line.wake.set()
        for line in lines:
            if line.thread is not None:
                line.thread.join()
                line.thread = None

    def _start_line(self, line: ChannelTx) -> None:
        with self._guard:
            if not self._running or (line.thread is not None and line.thread.is_alive()):
                return
            line.thread = threading.Thread(target=self._run, args=(line,), name=f"Tx-{line.channel}", daemon=True)
            line.thread.start()

    def _run(self, line: ChannelTx) -> None:
        while not self._stop.is_set():
            try:
                wait = self.tick(line)
            except Exception:                       # the thread of a channel must not die
                self.log.exception("TX of %s failed", line.channel)
                wait = 0.01
            line.wake.wait(wait)
            line.wake.clear()
