"""Framing: what happens to the bytes between a message and the line.

Splitter   read level: cuts what the adapter returned in one read into packets (stateless; default: one packet)
Envelope   packet level: what a channel adds around a message (e.g. a header)
stream     byte stream level (serial line): a StreamSplitter that keeps the bytes of a packet not complete yet
           and returns whole packets; used by the adapter that reads a byte stream (SerialAdapter), before its
           software filter. HttpCom and UDP give whole packets: they do not need it.

    CONTROL_SPLIT = LengthSplitter(sync=b"\xA5\x5A", length_at=2, length_size=2)   # a project setting
    CONTROL = Rs422Channel(0, Framing(stream=CONTROL_SPLIT))

The defaults pass the bytes through unchanged.
"""

__author__ = "İsmail Baysal"

from dataclasses import dataclass, field
from typing import Optional

from asl_testing.message.endian import byte_order


class Splitter:
    def split(self, data: bytes) -> list[bytes]:
        """Packets in data. Default: data is one packet."""
        return [data]


class Envelope:
    offset = 0      # header size in front of the message; used for filters

    def on_send(self, data: bytes) -> bytes:
        """TX: message bytes -> bytes on the line."""
        return data

    def on_receive(self, wire: bytes) -> Optional[bytes]:
        """RX: bytes on the line -> message bytes, or None if the packet is not for this channel."""
        return wire


class StreamSplitter:
    """Packets in a byte stream. Keeps the bytes of a packet that is not complete yet.

    A subclass writes length(buffer): the size of the packet at the start of buffer, 0 if more bytes are needed
    to tell, or None if the start is not a packet. sync: start bytes of a packet (b"": none); with a sync the
    bytes up to the next sync are skipped, without one the buffer is dropped. Skipped bytes are returned as a
    packet of their own, so the frame shows them as an unknown packet. One thread feeds a stream (its reading
    thread): no lock.
    """

    sync: bytes = b""

    def __init__(self):
        self._buffer = bytearray()

    def length(self, buffer: bytes) -> Optional[int]:
        raise NotImplementedError(f"{type(self).__name__}.length")

    def split(self, data: bytes) -> list[bytes]:
        """Whole packets after data was added (skipped bytes as packets of their own)."""
        self._buffer += data
        packets = []
        while self._buffer:
            if self.sync and not self._buffer.startswith(self.sync):
                at = self._buffer.find(self.sync)
                if at < 0:                              # no sync: keep what may be the start of one
                    at = len(self._buffer) - self._partial_sync_at_end()
                    if at:
                        packets.append(self._take(at))
                    break
                packets.append(self._take(at))
                continue
            size = self.length(bytes(self._buffer))
            if size is None:                            # the start is not a packet
                at = self._buffer.find(self.sync, 1) if self.sync else -1
                packets.append(self._take(len(self._buffer) if at < 0 else at))
                continue
            if size == 0 or size > len(self._buffer):   # more bytes needed
                break
            packets.append(self._take(size))
        return packets

    def _take(self, n: int) -> bytes:
        packet = bytes(self._buffer[:n])
        del self._buffer[:n]
        return packet

    def reset(self) -> None:
        """Forgets the kept bytes (on open and after the port was opened again)."""
        self._buffer.clear()

    @property
    def pending(self) -> int:
        """Bytes kept for a packet that is not complete yet."""
        return len(self._buffer)

    def _partial_sync_at_end(self) -> int:
        for n in range(min(len(self.sync) - 1, len(self._buffer)), 0, -1):
            if self._buffer.endswith(self.sync[:n]):
                return n
        return 0


class LengthSplitter(StreamSplitter):
    """Packets that carry their size in a length field: size = field value + length_adds.

        LengthSplitter(sync=b"\xA5\x5A", length_at=2, length_size=2, endian="little")
        LengthSplitter.from_message(ProjectBase)          # place and size of the field from the message class

    length_at: byte position of the field in the packet; length_adds: added to the field value (0: the field
    counts the whole packet). A size below the field's end or above max_length is not a packet.
    """

    def __init__(self, *, length_at: int, length_size: int = 2, endian: str = "little", length_adds: int = 0,
                 sync: bytes = b"", max_length: int = 65535):
        super().__init__()
        if endian not in ("little", "big"):
            raise ValueError(f"endian must be 'little' or 'big', not {endian!r}")
        self.sync = bytes(sync)
        self.length_at = length_at
        self.length_size = length_size
        self.endian = endian
        self.length_adds = length_adds
        self.max_length = max_length

    @classmethod
    def from_message(cls, message_class, field: str = "messageLength", offset: int = 0, **settings):
        """Takes place and size of the length field from a message class (offset: envelope header in front)."""
        sizes = _field_layout(message_class)
        if field not in sizes:
            raise ValueError(f"{message_class.__name__} has no field {field!r}")
        at, size = sizes[field]
        settings.setdefault("endian", byte_order(message_class))
        return cls(length_at=offset + at, length_size=size, **settings)

    def length(self, buffer: bytes) -> Optional[int]:
        end = self.length_at + self.length_size
        if len(buffer) < end:
            return 0
        size = int.from_bytes(buffer[self.length_at:end], self.endian) + self.length_adds
        if size < end or size > self.max_length:
            return None
        return size


class FixedSplitter(StreamSplitter):
    """Packets of one size (no length field)."""

    def __init__(self, size: int, sync: bytes = b""):
        super().__init__()
        if size <= 0:
            raise ValueError("size must be positive")
        self.size = size
        self.sync = bytes(sync)

    def length(self, buffer: bytes) -> Optional[int]:
        return self.size


def _field_layout(message_class) -> dict[str, tuple[int, int]]:
    """name -> (byte offset, byte size) of the fields of a ctypes structure (base classes too)."""
    layout = {}
    for klass in reversed(message_class.__mro__):
        for name, *_ in vars(klass).get("_fields_", []):
            descriptor = getattr(message_class, name)
            layout[name] = (descriptor.offset, descriptor.size)
    return layout


@dataclass
class Framing:
    splitter: Splitter = field(default_factory=Splitter)
    envelope: Envelope = field(default_factory=Envelope)
    stream: Optional[StreamSplitter] = None     # byte stream lines (serial): applied by the adapter
