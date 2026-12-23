"""LinkAdapter: the base of the adapters that reach the device directly (serial port, UDP).

    adapter = UdpAdapter({MyChannels.DIAG: {"ip": "192.168.1.50", "port": 5000, "local_port": 5001}})

One port per channel: connect() opens the port of every line, disconnect() closes them. The reading is the
Adapter base's (Read-<channel> thread, receive() every poll_interval seconds); receive() takes what is waiting
in the port without blocking. Times are host times (time.time() of the read / of the write).

A subclass says which settings a line takes (line_keys, required) and writes:
    open_port(line) -> port        read_port(port) -> list[bytes]        write_port(port, line, wire)
    close_port(port)

Config and filters: not supported (AdapterError), like any adapter without them.
A serial line has no packets: a read may bring half a packet or two of them. The channel's splitter puts them right
(LengthSplitter / StreamSplitter, channel/framing.py).
"""

__author__ = "İsmail Baysal"

import threading
import time
from typing import Any, Optional

from asl_testing.adapter.base import Adapter, AdapterError, Polled, Received
from asl_testing.channel.channel import Channel


class LinkAdapter(Adapter):
    host_clock = True
    line_keys: tuple = ()           # settings a line may have
    required: tuple = ()            # settings a line must have

    def __init__(self, lines: dict[Channel, dict], **reading):
        super().__init__(lines, **reading)
        for channel, line in self.lines.items():
            unknown = set(line) - set(self.line_keys)
            missing = [key for key in self.required if key not in line]
            if unknown or missing:
                raise ValueError(f"{channel}: {type(self).__name__} line "
                                 + (f"has unknown settings {sorted(unknown)}" if unknown else "")
                                 + ("; " if unknown and missing else "")
                                 + (f"needs {', '.join(missing)}" if missing else "")
                                 + f" (settings: {', '.join(self.line_keys)})")
        self._ports: dict[Channel, Any] = {}
        self._write_locks = {channel: threading.Lock() for channel in self.lines}

    # ---------------------------------------------------------------- written by a subclass

    def open_port(self, line: dict) -> Any:
        raise NotImplementedError(f"{type(self).__name__}.open_port")

    def read_port(self, port) -> list[bytes]:
        """What is waiting in the port, without blocking; [] if nothing."""
        raise NotImplementedError(f"{type(self).__name__}.read_port")

    def write_port(self, port, line: dict, wire: bytes) -> None:
        raise NotImplementedError(f"{type(self).__name__}.write_port")

    def close_port(self, port) -> None:
        """Closes the port. Default: port.close()."""
        port.close()

    # ---------------------------------------------------------------- open and close

    def connect(self) -> None:
        """Opens the port of every line; AdapterError if one cannot be opened (the opened stay for disconnect)."""
        for channel, line in self.lines.items():
            try:
                self._ports[channel] = self.open_port(line)
            except AdapterError:
                raise
            except Exception as error:
                raise AdapterError(f"{channel}: {type(self).__name__} cannot open its port: {error}") from error

    def disconnect(self) -> None:
        while self._ports:
            channel, port = self._ports.popitem()
            try:
                self.close_port(port)
            except Exception:
                self.log.exception("closing the port of %s failed", channel)

    # ---------------------------------------------------------------- message flow

    def send(self, channel, wire: bytes) -> Optional[float]:
        """Writes the bytes to the channel's port; returns the host time of the send."""
        line = self.line(channel)
        port = self._port(channel)
        sent = time.time()
        try:
            with self._write_locks[channel]:
                self.write_port(port, line, wire)
        except Exception as error:
            raise AdapterError(f"{channel}: write failed: {error}") from error
        return sent

    def receive(self, channel) -> Polled:
        """What the channel's port received since the last call (host times)."""
        port = self._port(channel)
        try:
            packets = self.read_port(port)
        except Exception as error:
            raise AdapterError(f"{channel}: read failed: {error}") from error
        now = time.time()
        return Polled([Received(data, now) for data in packets if data])

    def _port(self, channel):
        self.line(channel)
        try:
            return self._ports[channel]
        except KeyError:
            raise AdapterError(f"{type(self).__name__} is not open (comm.open())") from None
