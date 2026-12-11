"""FakeHttpComAdapter: HttpCom stand-in for development and tests (keeps the HttpCom JSON)."""

__author__ = "İsmail Baysal"

import threading
import time
from collections import defaultdict
from typing import Optional

from asl_testing.channel.channel import Channel
from asl_testing.adapter.base import FilterGroups
from asl_testing.adapter.httpcom.adapter import HttpComAdapter


OK = {"status": "OK", "code": 200, "message": "OK"}


class FakeHttpComAdapter(HttpComAdapter):
    """post() records what is sent; inject() plays the device; get() drains the receive buffer;
    delete_messages() empties it.

    The answers have the layout of HttpCom: POST {statusInfo, timestamp}; GET {statusInfo, messages,
    isBufferOverflow}. overflow(channel) makes the next GET of the channel report a buffer overflow.

    inject() stores the item HttpCom would return, built by the protocol definition (protocol.simulate).
    Give the channels like for the real HttpCom (FakeHttpComAdapter(channels=MyChannels)): only they are read.
    Configs and filters are only stored; the filter is not applied.
    """

    def __init__(self, time_unit: float = 1e-6, timeout: Optional[float] = None, log=None, **reading):
        super().__init__(time_unit, timeout, log, **reading)      # channels, configs, manual, poll_interval
        self.time_unit = time_unit
        self.posted: list[tuple[str, int, dict]] = []                  # (path, interface, body)
        self._items: dict[tuple[str, int], list[dict]] = defaultdict(list)
        self._overflowed: set[tuple[str, int]] = set()
        self._items_lock = threading.Lock()   # inject (test thread) vs get (reading thread)
        self.written: dict[tuple[str, int], dict] = defaultdict(dict)    # configs written to HttpCom
        self.filters: dict[tuple[str, int], tuple[str, FilterGroups]] = {}

    def post(self, path: str, interface: int, body: dict, timeout: float = 0.0) -> dict:
        self.posted.append((path, interface, dict(body)))
        return {"statusInfo": dict(OK), "timestamp": round(time.time() / self.time_unit)}

    def get(self, path: str, interface: int, timeout: float = 0.0) -> dict:
        with self._items_lock:
            items = self._items.pop((path, interface), [])
            overflow = (path, interface) in self._overflowed
            self._overflowed.discard((path, interface))
        return {"statusInfo": dict(OK), "messages": items, "isBufferOverflow": overflow}

    def delete_messages(self, path: str, interface: int, timeout: float = 0.0) -> dict:
        with self._items_lock:
            self._items.pop((path, interface), None)
            self._overflowed.discard((path, interface))
        return {"statusInfo": {"status": "OK", "code": 200, "message": "Messages deleted"}}

    def reset(self) -> None:
        """Forgets everything a test left: received items, overflow flags, sends, configs, filters."""
        self.forget_traffic()
        self.written.clear()
        self.filters.clear()

    def forget_traffic(self) -> None:
        """Forgets the received items, overflow flags and sends; configs and filters stay (a bench between tests:
        end_test takes back what a test changed, a suite / run block keeps what it set)."""
        with self._items_lock:
            self._items.clear()
            self._overflowed.clear()
        self.posted.clear()

    def overflow(self, channel: Channel) -> None:
        """The next GET of the channel reports that the receive buffer of HttpCom overflowed."""
        with self._items_lock:
            self._overflowed.add((self.protocol(channel).path, self.number(channel)))

    def inject(self, channel: Channel, data: bytes, timestamp: Optional[float] = None) -> None:
        """The device sent data (bytes on the line) on the channel's interface."""
        stamp = time.time() if timestamp is None else timestamp
        protocol = self.protocol(channel)
        item = protocol.simulate(channel, bytes(data), stamp)
        with self._items_lock:
            self._items[(protocol.path, self.number(channel))].append(item)     # where get() looks

    # ---------------------------------------------------------------- config and filter requests

    def read_config(self, path: str, interface: int) -> dict:
        return dict(self.written[(path, interface)])

    def write_config(self, path: str, interface: int, settings: dict) -> None:
        self.written[(path, interface)].update(settings)

    def read_filter(self, path: str, interface: int) -> tuple[str, FilterGroups]:
        kind, groups = self.filters.get((path, interface), ("NONE", []))
        return kind, [list(g) for g in groups]

    def write_filter(self, path: str, interface: int, kind: str, groups: FilterGroups) -> None:
        self.filters[(path, interface)] = (kind, [list(g) for g in groups])
