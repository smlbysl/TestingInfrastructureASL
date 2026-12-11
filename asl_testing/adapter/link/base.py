"""LinkAdapter: the base of the adapters that reach the device directly (serial, UDP).

    adapter = UdpAdapter({MyChannels.DIAG: Udp(local=("0.0.0.0", 5001), remote=("192.168.1.50", 5000))})

The constructor gets channel -> port settings: the channels the adapter carries (this is where a bench says
which channel goes through which adapter). A port is opened once; channels whose settings name the same port
(port_key) share it, and route() tells which channel a read belongs to (UDP: by the sender's address).

What the base does, a subclass writes only connect / read / write / disconnect (and drain, port_key, route):
    open(sink)      opens the ports, drops what was waiting in them, starts one thread per port (Link-<channel>)
                    that reads and gives the packets to sink.deliver in the same thread
    send(ch, wire)  writes to the port of the channel; returns the host time of the send
    stream          a channel with Framing(stream=...) (serial line) gets its byte stream cut into packets (by a
                    copy of the splitter per adapter: pending(channel) tells the bytes it keeps)
    filter          software: set_filter / add_filter(msg) keep the filter, a packet that does not pass is
                    dropped and counted (filtered(channel))
    lost port       a failed read: sink.fail (LinkError event, the LinkOk rule makes the test an ERROR), the port
                    is closed and opened again every reopen_interval seconds (USB Moxa pulled out and put back)
    close()         stops the threads, closes the ports

No manual reading: the line brings its data by itself (receive() is not used; comm.receive raises).
Reads wait at most read_timeout seconds, so close() does not wait for a quiet line.
"""

__author__ = "İsmail Baysal"

import copy
import logging
import threading
import time
from collections import Counter
from typing import Any, Hashable, Optional

from asl_testing.adapter.base import Adapter, AdapterError, Polled, Received
from asl_testing.channel.channel import Channel


class LinkAdapter(Adapter):
    host_clock = True
    read_timeout = 0.05         # seconds a read waits for data
    reopen_interval = 1.0       # seconds between two tries to open a lost port

    def __init__(self, ports: dict[Channel, Any], log=None):
        super().__init__()
        self.ports: dict[Channel, Any] = dict(ports)        # channel -> port settings
        self.channels: list[Channel] = list(self.ports)
        self.log = log or logging.getLogger(type(self).__module__)
        self._groups: dict[Hashable, list[Channel]] = {}    # port -> channels on it
        for channel, settings in self.ports.items():
            self._groups.setdefault(self.port_key(settings), []).append(channel)
        for key, channels in self._groups.items():
            self.check_shared(key, channels)
        self._conns: dict[Hashable, Any] = {}
        self._write_locks = {key: threading.Lock() for key in self._groups}
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        self._open = False
        self._filtered: Counter = Counter()
        self._streams: dict = {}                            # channel -> its StreamSplitter copy (open())

    # ---------------------------------------------------------------- written by a subclass

    def port_key(self, settings) -> Hashable:
        """What names the port of the settings (channels with the same key share the port)."""
        return settings

    def check_shared(self, key, channels: list[Channel]) -> None:
        """A port given to more than one channel: ValueError unless the subclass can route (UDP)."""
        if len(channels) > 1:
            raise ValueError(f"{', '.join(map(str, channels))} use the same port {key}; one port is one channel")

    def connect(self, settings) -> Any:
        """Opens the port; returns the connection."""
        raise NotImplementedError(f"{type(self).__name__}.connect")

    def read(self, conn) -> list[tuple[bytes, Any]]:
        """What arrived within read_timeout seconds: (data, source) pairs; [] if nothing."""
        raise NotImplementedError(f"{type(self).__name__}.read")

    def write(self, conn, settings, wire: bytes) -> None:
        """Writes the bytes to the port (settings: of the channel sent on)."""
        raise NotImplementedError(f"{type(self).__name__}.write")

    def disconnect(self, conn) -> None:
        """Closes the port."""

    def drain(self, conn) -> None:
        """Drops what was waiting in the port before open."""

    def route(self, channels: list[Channel], source) -> Optional[Channel]:
        """The channel a read of a shared port belongs to (None: no channel). Default: the only channel."""
        return channels[0]

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        """Writes the bytes to the channel's port; returns the host time of the send. AdapterError if it fails."""
        settings = self._settings(channel)
        key = self.port_key(settings)
        conn = self._conns.get(key)
        if conn is None:
            raise AdapterError(f"{channel}: port {key} is not open" if self._open else
                               f"{type(self).__name__} is not open (comm.open())")
        sent = time.time()
        try:
            with self._write_locks[key]:
                self.write(conn, settings, wire)
        except AdapterError:
            raise
        except Exception as error:
            raise AdapterError(f"{channel}: write to {key} failed: {error}") from error
        return sent

    def receive(self, channel) -> Polled:
        raise AdapterError(f"{type(self).__name__} reads by itself; there is no manual reading")

    def reads(self, channel) -> bool:
        return channel in self.ports

    def apply_filter(self, channel, kind, groups) -> None:
        """Software filter: the base keeps it; the reading thread drops what does not pass."""
        self._settings(channel)

    def pending(self, channel) -> int:
        """Bytes kept on the channel for a packet that is not complete yet (stream channels)."""
        stream = self._streams.get(channel)
        return stream.pending if stream is not None else 0

    def filtered(self, channel) -> int:
        """Packets the software filter dropped on the channel since open."""
        return self._filtered[channel]

    # ---------------------------------------------------------------- open and close

    def open(self, sink) -> None:
        """Opens the ports and starts reading. AdapterError if a port cannot be opened (the opened are closed)."""
        if self._open or not self.ports:
            return
        try:
            for key, channels in self._groups.items():
                conn = self._connect(key, channels)
                self.drain(conn)
        except Exception:
            self._disconnect_all()
            raise
        # Each adapter cuts the stream with its own copy of the channel's splitter: the channel is a project
        # definition, the bytes kept for a packet not complete yet belong to this port.
        self._streams = {ch: copy.deepcopy(ch.framing.stream) for ch in self.channels if ch.framing.stream is not None}
        self._filtered.clear()
        self._stop.clear()
        self._open = True
        for key, channels in self._groups.items():
            name = f"Link-{'+'.join(map(str, channels))}"
            thread = threading.Thread(target=self._read_loop, args=(key, channels, sink), name=name, daemon=True)
            self._threads.append(thread)
            thread.start()
        self.log.info("%s opened: %s", type(self).__name__,
                      ", ".join(f"{ch} on {self.port_key(s)}" for ch, s in self.ports.items()))

    def close(self) -> None:
        """Stops reading and closes the ports (a running read ends first, at most read_timeout)."""
        if not self._open:
            return
        self._stop.set()
        for thread in self._threads:
            thread.join()
        self._threads.clear()
        self._disconnect_all()
        self._open = False
        self.log.info("%s closed", type(self).__name__)

    # ---------------------------------------------------------------- reading

    def _read_loop(self, key, channels: list[Channel], sink) -> None:
        while not self._stop.is_set():
            conn = self._conns.get(key)
            if conn is None:
                if not self._reopen(key, channels):
                    self._stop.wait(self.reopen_interval)
                continue
            try:
                items = self.read(conn)
            except Exception as error:
                if self._stop.is_set():
                    break
                for channel in channels:
                    sink.fail(channel, error)
                self.log.error("%s: port %s lost; opening it again every %s s", type(self).__name__, key,
                               self.reopen_interval)
                self._drop(key)
                continue
            for data, source in items:
                channel = self.route(channels, source)
                if channel is None:
                    self.log.warning("%s: %d bytes from %s on %s belong to no channel", type(self).__name__,
                                     len(data), source, key)
                    continue
                self._deliver(channel, data, sink)

    def _deliver(self, channel: Channel, data: bytes, sink) -> None:
        host_time = time.time()
        stream = self._streams.get(channel)
        packets = stream.split(data) if stream is not None else [data]
        passed = [p for p in packets if self.passes(channel, p)]
        self._filtered[channel] += len(packets) - len(passed)
        if not passed:
            return
        try:
            sink.deliver(channel, Polled([Received(p, host_time) for p in passed]))
        except Exception:
            self.log.exception("handling what was read on %s failed", channel)

    def _reopen(self, key, channels: list[Channel]) -> bool:
        try:
            self._connect(key, channels)
        except Exception as error:
            self.log.debug("%s: port %s not open yet: %s", type(self).__name__, key, error)
            return False
        for channel in channels:
            if channel in self._streams:
                self._streams[channel].reset()
        self.log.info("%s: port %s open again", type(self).__name__, key)
        return True

    # ---------------------------------------------------------------- ports

    def _connect(self, key, channels: list[Channel]):
        settings = self.ports[channels[0]]
        try:
            conn = self.connect(settings)
        except Exception as error:
            raise AdapterError(f"{type(self).__name__}: cannot open {key} ({', '.join(map(str, channels))}): "
                               f"{error}") from error
        self._conns[key] = conn
        return conn

    def _drop(self, key) -> None:
        conn = self._conns.pop(key, None)
        if conn is not None:
            try:
                self.disconnect(conn)
            except Exception:
                self.log.exception("closing %s failed", key)

    def _disconnect_all(self) -> None:
        for key in list(self._conns):
            self._drop(key)

    def _settings(self, channel):
        try:
            return self.ports[channel]
        except KeyError:
            raise AdapterError(f"{channel} is not a channel of {type(self).__name__}") from None
