"""AdapterSet: several adapters behind one; Comm sees a single adapter.

    AdapterSet({"httpcom": RealHttpComAdapter(client, channels=[MyChannels.DIAG, MyChannels.BUS_A]),
                "moxa":    SerialAdapter({MyChannels.CONTROL: SerialPort("COM5", baudrate=115200)})})
    # routes: DIAG -> httpcom, BUS_A -> httpcom, CONTROL -> moxa

Which channel goes through which adapter: the channels each adapter is given in its constructor
(HttpComAdapter: channels=, a link adapter: its port table). A channel does not know its adapter: the channel
belongs to the project, the adapter to the station. The set builds the table channel -> adapter from those
lists; a channel in two adapters is a ValueError. A bench with more than one adapter gets a set by itself.

    send / receive / reads / config / filters   go to the adapter of the channel (of the target)
    open(sink)          opens every adapter (one fails: the opened are closed again, the error is raised)
    close()             closes them in reverse order
    manual              True if one adapter is manual; manual_for(channel) tells it per channel
    adapter_of(target)  the adapter of a channel or a message; name_of(target) its name

Time: Comm keeps one clock. Link adapters give host times; an adapter with its own clock (HttpCom) gets its
times turned into host times by the set (offset = host time - adapter time, the smallest seen; it follows a
slowly growing offset), so all channels share one time line.
"""

__author__ = "İsmail Baysal"

import threading
import time
from typing import Optional, Union

from asl_testing.adapter.base import Adapter, AdapterError, FilterGroups, Polled, Received, _channel_of
from asl_testing.channel.channel import Channel


class AdapterSet(Adapter):
    host_clock = True

    def __init__(self, adapters: Union[dict[str, Adapter], list[Adapter]]):
        super().__init__()
        if not isinstance(adapters, dict):
            adapters = {type(a).__name__ if i == 0 else f"{type(a).__name__}{i + 1}": a
                        for i, a in enumerate(adapters)}
        if not adapters:
            raise ValueError("AdapterSet needs at least one adapter")
        self.adapters: dict[str, Adapter] = dict(adapters)
        self.routes: dict[Channel, str] = {}                # channel -> name of its adapter
        for name, adapter in self.adapters.items():
            for channel in getattr(adapter, "channels", ()):
                if channel in self.routes:
                    raise ValueError(f"{channel} is in two adapters: {self.routes[channel]} and {name}; "
                                     f"a channel goes through one adapter")
                self.routes[channel] = name
        self._clocks = {name: _Offset() for name, a in self.adapters.items() if not a.host_clock}
        self._opened: list[str] = []

    # ---------------------------------------------------------------- routing

    def name_of(self, target) -> str:
        """Name of the adapter of a channel or a message."""
        channel = _channel_of(target)
        try:
            return self.routes[channel]
        except KeyError:
            raise AdapterError(f"{channel} is in no adapter of the bench (give it in an adapter's channels)") \
                from None

    def adapter_of(self, target) -> Adapter:
        """The adapter of a channel or a message."""
        return self.adapters[self.name_of(target)]

    @property
    def channels(self) -> list[Channel]:
        return list(self.routes)

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        name = self.name_of(channel)
        sent = self.adapters[name].send(channel, wire)
        clock = self._clocks.get(name)
        return clock.to_host(sent) if clock is not None and sent is not None else sent

    def receive(self, channel) -> Polled:
        name = self.name_of(channel)
        adapter = self.adapters[name]
        if not adapter.manual:
            raise AdapterError(f"{channel} is read periodically ({name}); comm.receive() is for a manual adapter")
        return self._to_host(name, adapter.receive(channel))

    def reads(self, channel) -> bool:
        name = self.routes.get(channel)
        return name is not None and self.adapters[name].reads(channel)

    @property
    def manual(self) -> bool:
        return any(a.manual for a in self.adapters.values())

    def manual_for(self, channel) -> bool:
        name = self.routes.get(channel)
        return name is not None and self.adapters[name].manual

    # ---------------------------------------------------------------- open and close

    def open(self, sink) -> None:
        if self._opened:
            return
        try:
            for name, adapter in self.adapters.items():
                clock = self._clocks.get(name)
                adapter.open(sink if clock is None else _HostTimeSink(sink, clock))
                self._opened.append(name)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        while self._opened:
            self.adapters[self._opened.pop()].close()

    def begin_test(self) -> None:
        for adapter in self.adapters.values():
            adapter.begin_test()

    def end_test(self) -> None:
        for adapter in self.adapters.values():
            adapter.end_test()

    def keep_begin(self):
        return {name: a.keep_begin() for name, a in self.adapters.items()}

    def keep_since(self, token) -> dict:
        return {name: self.adapters[name].keep_since(t) for name, t in token.items()}

    def undo_kept(self, saved: dict) -> None:
        for name, part in saved.items():
            self.adapters[name].undo_kept(part)

    # ---------------------------------------------------------------- config and filters: the channel's adapter

    def get_config(self, target):
        return self.adapter_of(target).get_config(target)

    def set_config(self, target, config=None, **settings) -> None:
        self.adapter_of(target).set_config(target, config, **settings)

    def get_filter(self, target) -> tuple[str, FilterGroups]:
        return self.adapter_of(target).get_filter(target)

    def set_filter(self, target, groups: FilterGroups, kind: str = "INCLUSIVE") -> None:
        self.adapter_of(target).set_filter(target, groups, kind)

    def clear_filter(self, target) -> None:
        self.adapter_of(target).clear_filter(target)

    def add_filter(self, msg) -> None:
        self.adapter_of(msg).add_filter(msg)

    def remove_filter(self, msg) -> None:
        self.adapter_of(msg).remove_filter(msg)

    def filtered(self, channel) -> int:
        """Packets the software filter of the channel's adapter dropped (0 for a hardware filter)."""
        adapter = self.adapter_of(channel)
        return adapter.filtered(channel) if hasattr(adapter, "filtered") else 0

    # ---------------------------------------------------------------- time

    def _to_host(self, name: str, polled: Polled) -> Polled:
        clock = self._clocks.get(name)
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
