"""Receive filters, the same for every adapter.

A group is a list of (byte position on the line, value), all of which must match (AND); a filter is a list of
groups, one of which must match (OR). kind: "INCLUSIVE" (only matching packets pass), "EXCLUSIVE" (matching
packets are dropped) or "NONE" (no filter).
"""

__author__ = "İsmail Baysal"


def signature_filter(msg, offset: int = 0) -> list[tuple[int, int]]:
    """Signature bytes of a message as one filter group.

    offset: header size in front of the message (envelope.offset). A byte only partly covered by
    the mask (bit field) is given with its masked value; whether a hardware filter accepts that is up to it.
    """
    sig = msg._signature
    if sig is None or sig.mask is None:
        raise ValueError(f"{type(msg).__name__} has no signature: no filter bytes")
    data = bytes(msg)[sig.offset:sig.offset + len(sig.mask)]
    return [(offset + sig.offset + i, b & m) for i, (b, m) in enumerate(zip(data, sig.mask)) if m]


KINDS = ("NONE", "INCLUSIVE", "EXCLUSIVE")


def matches(groups, wire: bytes) -> bool:
    """True if one group matches the bytes on the line."""
    return any(all(pos < len(wire) and wire[pos] == value for pos, value in group) for group in groups)


def passes(kind: str, groups, wire: bytes) -> bool:
    """True if the packet passes the filter."""
    if kind == "INCLUSIVE":
        return matches(groups, wire)
    if kind == "EXCLUSIVE":
        return not matches(groups, wire)
    return True
