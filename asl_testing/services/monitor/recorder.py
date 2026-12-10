"""Recorder: keeps (time, image) of every packet per message stream; decodes values on request.

A stream is (direction, class name, channel, signature id). Sources: live events of a Comm, or a
CommLogger CSV (the class is found by name). Times are host time; the page shows them from the first packet.

Memory: at most `capacity` packets per stream (Recorder(projects, capacity=200_000)); when full the oldest tenth
is dropped. Indexes (series since_index / next) count every packet ever kept, so a page reading on is not
confused by the drop.
"""

__author__ = "İsmail Baysal"
import csv
import ctypes
import io
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional, Sequence

from asl_testing.events.types import MessageReceived
from asl_testing.services.monitor.signals import is_number, signal_paths

StreamKey = tuple[str, str, str, str]       # direction, class, channel, signature (hex)


@dataclass
class Stream:
    key: StreamKey
    cls: type
    times: list[float] = field(default_factory=list)
    images: list[bytes] = field(default_factory=list)
    dropped: int = 0                    # oldest packets dropped (capacity)

    @property
    def id(self) -> str:
        return "|".join(self.key)


class Recorder:
    def __init__(self, projects: Sequence[type], capacity: int = 200_000):
        if capacity < 10:
            raise ValueError("capacity: at least 10 packets per stream")
        self.capacity = capacity
        self.projects = list(projects)
        self.classes = _message_classes(projects)          # class name -> class
        self.streams: dict[StreamKey, Stream] = {}
        self._paths: dict[type, list] = {}                 # class -> [(path, getter)]
        self._lock = threading.Lock()                      # event thread writes, HTTP thread reads
        self.source = "empty"                              # "live", "csv: <name>" or "empty"

    # ---------------------------------------------------------------- input

    def on_event(self, event) -> None:
        """Handler for MessageReceived / MessageSent (runs in its subscriber thread)."""
        direction = "RX" if isinstance(event, MessageReceived) else "TX"
        msg = event.message
        sig = f"0x{msg._signature_id:X}" if msg._signature_id is not None else ""
        self._add((direction, type(msg).__name__, str(msg._channel), sig), type(msg),
                  event.host_time, event.image)

    def load_csv(self, text: str, name: str = "") -> int:
        """Adds the RX / TX rows of a CommLogger CSV; returns the number of packets loaded."""
        self.classes = _message_classes(self.projects)     # include classes imported later
        count = 0
        for row in csv.DictReader(io.StringIO(text)):
            if row["direction"] not in ("RX", "TX"):
                continue
            cls = self.classes.get(row["message"])
            if cls is None:
                continue
            raw = bytes.fromhex(row["data"])
            t = datetime.fromisoformat(row["host_time"]).timestamp()
            self._add((row["direction"], row["message"], row["channel"], row["signature"]), cls,
                      t, _image(cls, raw))
            count += 1
        self.source = f"csv: {name}" if name else "csv"
        return count

    def clear(self) -> None:
        with self._lock:
            self.streams.clear()

    def _add(self, key: StreamKey, cls: type, t: float, image: bytes) -> None:
        with self._lock:
            stream = self.streams.get(key)
            if stream is None:
                stream = self.streams[key] = Stream(key, cls)
            stream.times.append(t)
            stream.images.append(image)
            if len(stream.times) > self.capacity:
                cut = self.capacity // 10
                del stream.times[:cut], stream.images[:cut]
                stream.dropped += cut

    # ---------------------------------------------------------------- output

    def t0(self) -> Optional[float]:
        with self._lock:
            starts = [s.times[0] for s in self.streams.values() if s.times]
        return min(starts) if starts else None

    def message_list(self) -> list[dict]:
        with self._lock:
            streams = list(self.streams.values())
        return [{"id": s.id, "direction": s.key[0], "name": s.key[1], "channel": s.key[2],
                 "signature": s.key[3], "count": len(s.times), "dropped": s.dropped} for s in streams]

    def fields(self, stream_id: str) -> list[dict]:
        """Every signal of a stream with its latest value."""
        stream = self._stream(stream_id)
        with self._lock:
            image = stream.images[-1] if stream.images else None
        msg = stream.cls.from_buffer_copy(image) if image else None
        out = []
        for path, get in self._signal_paths(stream.cls):
            value = _safe(get, msg) if msg is not None else None
            out.append({"path": path, "value": value, "plot": is_number(value)})
        return out

    def series(self, stream_id: str, path: str, since_index: int = 0) -> tuple[list, list, int]:
        """(times, values, next index) of one signal from since_index on."""
        stream = self._stream(stream_id)
        get = dict(self._signal_paths(stream.cls))[path]
        with self._lock:
            start = max(0, since_index - stream.dropped)
            times = stream.times[start:]
            images = stream.images[start:]
            first = stream.dropped + start
        values = [_safe(get, stream.cls.from_buffer_copy(img)) for img in images]
        return times, values, first + len(times)

    def _stream(self, stream_id: str) -> Stream:
        with self._lock:
            for s in self.streams.values():
                if s.id == stream_id:
                    return s
        raise KeyError(stream_id)

    def _signal_paths(self, cls: type) -> list:
        if cls not in self._paths:
            self._paths[cls] = signal_paths(cls)
        return self._paths[cls]


def _message_classes(projects: Sequence[type]) -> dict[str, type]:
    """Every class below the projects, by name (the name CommLogger writes)."""
    found: dict[str, type] = {}
    todo = list(projects)
    while todo:
        cls = todo.pop()
        found.setdefault(cls.__name__, cls)
        todo.extend(cls.__subclasses__())
    return found


def _image(cls: type, raw: bytes) -> bytes:
    """ctypes layout from wire bytes, like decode without validation."""
    size = ctypes.sizeof(cls)
    if not getattr(cls, "_variable_size", False) or len(raw) >= size:
        return raw[:size].ljust(size, b"\0")
    probe = cls.from_buffer_copy(bytes(size))              # unregistered; only its layout is used
    return probe._image(raw, max(len(raw) - probe._trailer_size(), 0))


def _safe(get, msg) -> Any:
    try:
        value = get(msg)
    except Exception:
        return None
    return value if isinstance(value, (int, float, str)) else str(value)
