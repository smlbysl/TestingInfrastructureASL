"""Framing: what happens to the bytes between a message and the line.

Splitter         stream level: cuts what the adapter read into packets. Default: one read is one packet (UTS, UDP)
StreamSplitter   for a line without packets (serial port): keeps the bytes of an unfinished packet until the rest comes
LengthSplitter   a StreamSplitter that finds the size of the packet in its length field
Envelope         packet level: what a channel adds around a message (e.g. a header)

    SER = Channel("rs422.p2", Framing(splitter=LengthSplitter(length_at=2, sync=b"\xA5\x5A", max_length=256)))

The defaults pass the bytes through unchanged.
"""

__author__ = "İsmail Baysal"

import time
from dataclasses import dataclass, field
from typing import Optional


class Splitter:
    waiting = False         # True: bytes of an unfinished packet are kept

    def split(self, data: bytes) -> list[bytes]:
        """Packets in data. Default: data is one packet."""
        return [data]

    def expired(self) -> list[bytes]:
        """Called when a read brought nothing: the kept bytes, if their rest is not coming any more."""
        return []

    def reset(self) -> None:
        """Forgets the kept bytes (the adapter calls it when it opens)."""


class StreamSplitter(Splitter):
    """Packets of a byte stream. A subclass says how long the packet at the start of the buffer is:

        class Fixed26(StreamSplitter):
            def length(self, buffer):
                return 26

    sync         first bytes of every packet (b"": none). Bytes in front of it are skipped. Without it nothing marks
                 the next packet: after an impossible length everything read so far comes out as one packet
    max_length   a longer packet is not possible: the length was read from a wrong place
    timeout      seconds without a new byte after which an unfinished packet is given up

    No byte is lost silently: skipped and given up bytes come out as a packet of their own, which the frame reports
    as unknown or invalid. The splitter belongs to one channel (it keeps that channel's bytes); its calls come from
    one thread at a time (RxSink).
    """

    def __init__(self, *, sync: bytes = b"", max_length: int = 4096, timeout: float = 0.5):
        self.sync = bytes(sync)
        self.max_length = max_length
        self.timeout = timeout
        self._buffer = bytearray()
        self._last = 0.0                                # monotonic time of the last byte

    def length(self, buffer: bytes) -> Optional[int]:
        """Size of the packet at the start of buffer (sync included); None: more bytes are needed to tell."""
        raise NotImplementedError(f"{type(self).__name__}.length")

    @property
    def waiting(self) -> bool:
        return bool(self._buffer)

    def split(self, data: bytes) -> list[bytes]:
        """The packets that are complete now that data came."""
        self._buffer += data
        self._last = time.monotonic()
        packets = []
        while self._buffer:
            start = self._find_sync(0)
            if start:                                   # not the start of a packet
                packets.append(self._take(start))
                continue
            if len(self._buffer) < len(self.sync):
                break
            size = self.length(bytes(self._buffer))
            if size is None:
                break
            if not 0 < size <= self.max_length:         # not a packet: go on at the next sync
                packets.append(self._take(self._find_sync(1)))
                continue
            if size > len(self._buffer):
                break
            packets.append(self._take(size))
        return packets

    def expired(self) -> list[bytes]:
        if self._buffer and time.monotonic() - self._last >= self.timeout:
            return [self._take(len(self._buffer))]
        return []

    def reset(self) -> None:
        self._buffer.clear()

    def _find_sync(self, start: int) -> int:
        """Position of the next sync, or of its first bytes at the end of the buffer; the end if there is none."""
        if not self.sync:
            return 0 if start == 0 else len(self._buffer)
        for at in range(start, len(self._buffer)):
            if self.sync.startswith(self._buffer[at:at + len(self.sync)]):
                return at
        return len(self._buffer)

    def _take(self, size: int) -> bytes:
        packet = bytes(self._buffer[:size])
        del self._buffer[:size]
        return packet


class LengthSplitter(StreamSplitter):
    """The packet carries its size in a length field.

    length_at     position of the field in the packet, from the first byte on the line
    length_size   size of the field in bytes
    endian        "little" / "big"
    length_adds   added to the value; 0: the field counts the whole packet
    """

    def __init__(self, *, length_at: int, length_size: int = 2, endian: str = "little", length_adds: int = 0,
                 sync: bytes = b"", max_length: int = 4096, timeout: float = 0.5):
        super().__init__(sync=sync, max_length=max_length, timeout=timeout)
        if endian not in ("little", "big"):
            raise ValueError(f"endian is 'little' or 'big', not {endian!r}")
        self.length_at = length_at
        self.length_size = length_size
        self.endian = endian
        self.length_adds = length_adds

    def length(self, buffer: bytes) -> Optional[int]:
        end = self.length_at + self.length_size
        if len(buffer) < end:
            return None
        size = int.from_bytes(buffer[self.length_at:end], self.endian) + self.length_adds
        return size if size >= end else 0               # shorter than its own header: not a packet


class Envelope:
    offset = 0      # header size in front of the message; used for UTS filters

    def on_send(self, data: bytes) -> bytes:
        """TX: message bytes -> bytes on the line."""
        return data

    def on_receive(self, wire: bytes) -> Optional[bytes]:
        """RX: bytes on the line -> message bytes, or None if the packet is not for this channel."""
        return wire


@dataclass
class Framing:
    splitter: Splitter = field(default_factory=Splitter)
    envelope: Envelope = field(default_factory=Envelope)
