"""AdapterSet: several adapters used at the same time; Comm sees them as one adapter.

    uts    = MyUts({MyChannels.CONTROL: {"protocol": "rs422", "interface": 0},
                    MyChannels.DIAG:    {"protocol": "ethernet", "interface": 1}})
    serial = SerialAdapter({MyChannels.SER2: {"port": "COM5", "baudrate": 115200}})
    comm = Comm(AdapterSet([uts, serial]), [ProjectBase])
    # CONTROL, DIAG -> uts; SER2 -> serial

Which channel goes through which adapter comes from the lines of the adapters; the channel does not know it (the
channel belongs to the project, the adapter to the station). A channel in two adapters is a ValueError.

    send / receive / reads / config / filters   go to the adapter of the channel (or of the message's channel)
    open(sink)          opens the adapters in order; one fails: the opened are closed again, the error is raised
    close()             closes them in reverse order
    adapter_of(target)  the adapter of a channel or a message (comm.adapter.adapter_of(MyChannels.SER2))
    manual_for(channel) whether the channel's adapter is manual; manual: True if one adapter is manual
    mark_filters()      opens a layer (a test, a suite): the filter of a channel is noted before its first change
    restore_filters()   closes the last layer: its noted filters are written back (only the changed channels)

Time: the times of an adapter with its own clock (host_clock = False, UTS) are turned into host times, so every
channel is on one time line: offset = host time - adapter time, the smallest seen (least delay); a larger one
moves it slowly (drift).
"""

__author__ = "İsmail Baysal"

import logging
import threading
import time
from typing import Optional

from asl_testing.adapter.base import Adapter, AdapterError, FilterGroups, Polled, Received
from asl_testing.channel.channel import Channel


class AdapterSet(Adapter):
    host_clock = True

    def __init__(self, adapters: list[Adapter], log=None):
        # The base __init__ is not called: the set has no lines and no reading of its own.
        if not adapters:
            raise ValueError("AdapterSet needs at least one adapter")
        self.adapters: list[Adapter] = list(adapters)
        self.log = log or logging.getLogger(__name__)
        self.routes: dict[Channel, Adapter] = {}            # channel -> its adapter
        names: dict[str, Channel] = {}
        for adapter in self.adapters:
            for channel in adapter.channels:
                if channel in self.routes:
                    raise ValueError(f"{channel} is in two adapters: {type(self.routes[channel]).__name__} and "
                                     f"{type(adapter).__name__}; a channel goes through one adapter")
                if channel.name in names:
                    raise ValueError(f"two channels are named {channel.name!r}; a name is one channel")
                self.routes[channel] = adapter
                names[channel.name] = channel
        self._clocks = {id(a): _Offset() for a in self.adapters if not a.host_clock}
        self._opened: list[Adapter] = []
        self._filters_before: list[dict[Channel, tuple[str, FilterGroups]]] = []   # one per open layer

    # ---------------------------------------------------------------- routing

    def adapter_of(self, target) -> Adapter:
        """The adapter of a channel or a message; AdapterError if no adapter carries the channel."""
        channel = target if isinstance(target, Channel) else target.channel
        try:
            return self.routes[channel]
        except KeyError:
            raise AdapterError(f"{channel} is in no adapter (give it in the lines of one)") from None

    @property
    def channels(self) -> list[Channel]:
        return list(self.routes)

    @property
    def lines(self) -> dict[Channel, dict]:
        return {channel: adapter.lines[channel] for channel, adapter in self.routes.items()}

    def line(self, channel) -> dict:
        return self.adapter_of(channel).line(channel)

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        adapter = self.adapter_of(channel)
        sent = adapter.send(channel, wire)
        clock = self._clocks.get(id(adapter))
        return clock.to_host(sent) if clock is not None and sent is not None else sent

    def receive(self, channel) -> Polled:
        """One read of the channel (comm.receive); only for a channel of a manual adapter."""
        adapter = self.adapter_of(channel)
        if not adapter.manual:
            raise AdapterError(f"{channel} is read periodically ({type(adapter).__name__}); "
                               f"comm.receive() is for a manual adapter")
        return self._to_host(adapter, adapter.receive(channel))

    def reads(self, channel) -> bool:
        adapter = self.routes.get(channel)
        return adapter is not None and adapter.reads(channel)

    @property
    def manual(self) -> bool:
        return any(a.manual for a in self.adapters)

    def manual_for(self, channel) -> bool:
        adapter = self.routes.get(channel)
        return adapter is not None and adapter.manual_for(channel)

    # ---------------------------------------------------------------- open and close

    def open(self, sink) -> None:
        if self._opened:
            return
        try:
            for adapter in self.adapters:
                clock = self._clocks.get(id(adapter))
                adapter.open(sink if clock is None else _HostTimeSink(sink, clock))
                self._opened.append(adapter)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        while self._opened:
            self._opened.pop().close()

    def flush(self) -> None:
        for adapter in self.adapters:
            adapter.flush()

    def begin_test(self, name: str) -> None:
        for adapter in self.adapters:
            adapter.begin_test(name)

    def end_test(self, name: str) -> None:
        for adapter in self.adapters:
            adapter.end_test(name)

    # ---------------------------------------------------------------- config and filters: the channel's adapter

    def get_config(self, target):
        return self.adapter_of(target).get_config(target)

    def set_config(self, target, **settings) -> None:
        self.adapter_of(target).set_config(target, **settings)

    def get_filter(self, target) -> tuple[str, FilterGroups]:
        return self.adapter_of(target).get_filter(target)

    def set_filter(self, target, groups: FilterGroups, kind: str = "INCLUSIVE") -> None:
        self._note_filter(target)
        self.adapter_of(target).set_filter(target, groups, kind)

    def clear_filter(self, target) -> None:
        self._note_filter(target)
        self.adapter_of(target).clear_filter(target)

    def add_filter(self, msg) -> None:
        self._note_filter(msg)
        self.adapter_of(msg).add_filter(msg)

    def remove_filter(self, msg) -> None:
        self._note_filter(msg)
        self.adapter_of(msg).remove_filter(msg)

    def mark_filters(self) -> None:
        """Opens a layer: from now on, the filter of a channel is read and noted before its first change."""
        self._filters_before.append({})

    def restore_filters(self) -> None:
        """Closes the last layer: writes back its noted filters (only the channels changed since its mark)."""
        before = self._filters_before.pop() if self._filters_before else {}
        for channel, (kind, groups) in before.items():
            if kind == "NONE" or not groups:
                self.adapter_of(channel).clear_filter(channel)
            else:
                self.adapter_of(channel).set_filter(channel, groups, kind)

    def _note_filter(self, target) -> None:
        if not self._filters_before:
            return
        channel = target if isinstance(target, Channel) else target.channel
        missing = [layer for layer in self._filters_before if channel not in layer]
        if missing:
            now = self.adapter_of(channel).get_filter(channel)
            for layer in missing:                      # every open layer puts back its own start
                layer[channel] = now

    # ---------------------------------------------------------------- time

    def _to_host(self, adapter: Adapter, polled: Polled) -> Polled:
        clock = self._clocks.get(id(adapter))
        return polled if clock is None else clock.polled(polled)


class _Offset:
    """host time - adapter time: the smallest seen (least delay); a larger one moves it slowly (drift)."""

    follow = 0.01

    def __init__(self):
        self._lock = threading.Lock()
        self.value: Optional[float] = None

    def see(self, timestamp: float) -> None:
        offset = time.time() - timestamp
        with self._lock:
            if self.value is None or offset < self.value:
                self.value = offset
            else:
                self.value += (offset - self.value) * self.follow

    def to_host(self, timestamp: float) -> float:
        self.see(timestamp)
        return timestamp + self.value

    def polled(self, polled: Polled) -> Polled:
        received = [r if r.timestamp is None else Received(r.data, self.to_host(r.timestamp))
                    for r in polled.received]
        return Polled(received, polled.overflow)


class _HostTimeSink:
    """The sink of an adapter with its own clock: turns its times into host times."""

    def __init__(self, sink, clock: _Offset):
        self.sink = sink
        self.clock = clock

    def deliver(self, channel, polled: Polled):
        return self.sink.deliver(channel, self.clock.polled(polled))

    def fail(self, channel, error: Exception) -> None:
        self.sink.fail(channel, error)
