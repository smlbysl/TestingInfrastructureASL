"""Comm: the entry point for test code; builds and connects the layers.

    TX: TxScheduler -> Transport -> Adapter
    RX: Adapter (its reading thread) -> RxSink -> Dispatcher -> message, EventBus; RxWatchdog: timeouts

    comm = Comm(FakeHttpComAdapter(), [ProjectBase])
    comm.open()
    comm.send(req)                                  # once
    comm.start(cmd)                                 # periodic, until comm.stop(cmd)
    comm.start_all(MyChannels.CONTROL)              # every periodic message on a channel
    comm.stop_all()                                 # every periodic send
    comm.wait_for(status, lambda s: s.speed == 10)
    comm.adapter.add_filter(status)                 # config and filters of the adapter (HttpCom)
    comm.close()

Actions (send, start, stop, waits) are told to the callables in comm.action_listeners as
listener(kind, msg, info): the trace of a test records them without code in the test (asl_testing/testing/trace.py).

Every part logs on its own logger (asl_testing.*). Comm(..., logger=x) sends all of it to x.
"""

__author__ = "İsmail Baysal"
import logging
import time
from typing import Callable, Optional, Sequence

from asl_testing.runtime import timer
from asl_testing.runtime.dispatcher import Dispatcher
from asl_testing.runtime.rx import RxWatchdog
from asl_testing.runtime.transport import RxFrame, Transport
from asl_testing.runtime.tx import TxScheduler
from asl_testing.adapter.base import Adapter, AdapterError
from asl_testing.events.bus import EventBus, Subscriber
from asl_testing.events.types import MessageReceived
from asl_testing.message.base import BaseMessageStructure
from asl_testing.message.history import Record
from asl_testing.channel.channel import Channel


def _wait_state(state, method: str, timeout: float) -> int:
    """state.wait_new / wait_sent (woken by the RX / TX thread, no polling); a message without that direction
    waits the timeout and gives 0. (interval= of wait_new / wait_sent is kept for old calls, not used.)"""
    if state is None:
        time.sleep(max(0.0, timeout))
        return 0
    return getattr(state, method)(timeout)


class Comm:
    def __init__(self, adapter: Adapter, projects: Sequence[type[BaseMessageStructure]],
                 poll_interval: float = 0.01, logger=None):
        """poll_interval: seconds between two RX timeout checks (the adapter has its own read interval)."""
        self.log = logger or logging.getLogger(__name__)
        self.projects = projects
        self.bus = EventBus(log=logger)
        self.adapter = adapter
        self.transport = Transport(adapter)
        self.dispatcher = Dispatcher(self.bus, projects, log=logger)
        self.rx = RxWatchdog(adapter, self.dispatcher, self.bus, projects, poll_interval, log=logger)
        self.tx = TxScheduler(self.transport, self.bus, log=logger)
        self._opened = False
        self.action_listeners: list[Callable[[str, BaseMessageStructure, dict], None]] = []

    def _action(self, kind: str, msg: BaseMessageStructure, **info) -> None:
        for listener in list(self.action_listeners):
            try:
                listener(kind, msg, info)
            except Exception:
                self.log.exception("action listener failed on %s", kind)

    # ---------------------------------------------------------------- life cycle

    def open(self) -> None:
        """Opens the adapter (it starts reading), starts the watchdog and the TX threads.

        On Windows with 1 ms timer resolution until close. Opened already: nothing.
        """
        if self._opened:
            return
        timer.begin()
        try:
            self.adapter.open(self.rx.sink)
        except Exception:
            timer.end()
            raise
        self._opened = True
        self.rx.start()
        self.tx.start_thread()
        self.log.info("comm opened")

    def close(self) -> None:
        """Stops TX, the watchdog, the adapter's reading and the subscribers (after their queued events)."""
        if self._opened:
            self._opened = False
            error = None
            for step in (self.tx.stop_thread, self.rx.stop, self.adapter.close):
                try:                                # one failing (adapter.close) does not keep the others open
                    step()
                except Exception as e:
                    self.log.exception("comm close: %s failed", getattr(step, "__qualname__", step))
                    error = error or e
            timer.end()
            self.bus.close()
            self.log.info("comm closed")
            if error is not None:
                raise error
            return
        self.bus.close()

    def __enter__(self) -> "Comm":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------------------------------------------------------- TX

    def send(self, msg: BaseMessageStructure) -> bool:
        """Sends a message once."""
        ok = self.tx.send(msg)
        self._action("send", msg, ok=ok)
        return ok

    def start(self, msg: BaseMessageStructure) -> None:
        """Starts sending a message every tx period."""
        self.tx.start(msg)
        self._action("start", msg)

    def stop(self, msg: BaseMessageStructure) -> None:
        """Stops the periodic sending of a message."""
        running = self.tx.is_running(msg)
        self.tx.stop(msg)
        if running:
            self._action("stop", msg)

    def start_all(self, channel: Optional[Channel] = None) -> list[BaseMessageStructure]:
        """Starts every registered message with a periodic tx timing (on a channel, or on all).

        The messages registered at the time of the call are started; messages already running are
        left as they are. Returns the messages started now.
        """
        started = []
        for project in self.projects:
            for reg in project.families():
                for msg in list(reg.all):
                    if (msg._tx is not None and msg._tx.timing.is_periodic
                            and (channel is None or msg._channel is channel)
                            and not self.tx.is_running(msg)):
                        self.tx.start(msg)
                        self._action("start", msg)
                        started.append(msg)
        return started

    def stop_all(self, channel: Optional[Channel] = None) -> list[BaseMessageStructure]:
        """Stops every periodic send (on a channel, or on all). Returns the messages stopped."""
        stopped = self.tx.running(channel)
        for msg in stopped:
            self.tx.stop(msg)
            self._action("stop", msg)
        return stopped

    # ---------------------------------------------------------------- RX

    def on_receive(self, msg: BaseMessageStructure, handler: Callable[[MessageReceived], None]) -> Subscriber:
        """Calls handler(event) in its own thread for every valid packet of msg."""
        return self.bus.subscribe(MessageReceived, handler, where=msg)

    def wait_new(self, msg: BaseMessageStructure, timeout: float = 1.0, interval: float = 0.005) -> int:
        """Waits for a packet of msg since its last has_new(); returns the count (cleared) or 0.

        Call msg.has_new() before the request, so an earlier packet is not taken as the answer.
        """
        started = time.monotonic()
        count = _wait_state(msg.rx_state, "wait_new", timeout)
        self._action("wait_new", msg, timeout=timeout, found=bool(count), elapsed=time.monotonic() - started)
        return count

    def wait_for(self, msg: BaseMessageStructure, predicate: Callable[[BaseMessageStructure], bool],
                 timeout: float = 1.0, after: Optional[int] = None) -> Optional[Record]:
        """Waits for a packet of msg whose values satisfy predicate; returns its Record or None.

        Every packet is checked, also one overwritten by a later packet of the same poll.
        after: a mark from msg.rx_history.mark(); default: from now on.

            mark = status.rx_history.mark()
            comm.send(request)
            rec = comm.wait_for(status, lambda s: s.speed == 10, timeout=1.0, after=mark)
        """
        history = msg.rx_history
        if history is None:
            raise ValueError(f"{type(msg).__name__} is not received (no RX direction), nothing to wait for")
        start = history.mark() if after is None else after
        started = time.monotonic()
        rec = history.wait_for(predicate, start, timeout)
        self._action("wait_for", msg, timeout=timeout, found=rec is not None, elapsed=time.monotonic() - started)
        return rec

    def wait_sent(self, msg: BaseMessageStructure, timeout: float = 1.0, interval: float = 0.005) -> int:
        """Waits for a successful send of msg since its last has_sent(); returns the count (cleared) or 0."""
        started = time.monotonic()
        count = _wait_state(msg.tx_state, "wait_sent", timeout)
        self._action("wait_sent", msg, timeout=timeout, found=bool(count), elapsed=time.monotonic() - started)
        return count

    def receive(self, channel: Channel) -> list[RxFrame]:
        """Reads a channel of a manual adapter once (HttpCom: one GET) and handles the packets; returns the frames.

        AdapterError if the adapter reads the channel periodically or does not read it at all.
        """
        if not self.adapter.reads(channel):
            raise AdapterError(f"{channel} is not read by the adapter (not in channels=)")
        if not self.adapter.manual:
            raise AdapterError(f"{channel} is read periodically; comm.receive() is for a manual adapter")
        return self.rx.sink.deliver(channel, self.adapter.receive(channel))

    @property
    def unknown(self) -> list[RxFrame]:
        """Frames that matched no message, oldest first."""
        return list(self.dispatcher.unknown)

    # ---------------------------------------------------------------- services

    def subscribe(self, event_type: type, handler: Callable, where: Optional[object] = None) -> Subscriber:
        """Subscribes to an event type; `object` subscribes to all events."""
        return self.bus.subscribe(event_type, handler, where=where)

    def unsubscribe(self, subscriber: Subscriber) -> None:
        """Removes a subscription that subscribe() returned (comm.bus.unsubscribe in one step)."""
        self.bus.unsubscribe(subscriber)
