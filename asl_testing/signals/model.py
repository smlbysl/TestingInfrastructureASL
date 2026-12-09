"""Model side of the signals layer: the Group base, paths ("nav.lat", "voltages[0:8]") and layouts.

A group of the model is one ctypes structure (nested structures and arrays allowed). Everything here works on
types and byte offsets, so a mapping is compiled once and copying at run time is a slice of bytes.
"""

__author__ = "İsmail Baysal"

import ctypes
import re
from ctypes import Array, Structure
from typing import Any, NamedTuple, Optional

from asl_testing.message.endian import EndianMeta, byte_order
from asl_testing.message.fields import FieldType


class SignalsError(Exception):
    """The signals of a project do not fit (mapping, coverage, variant): every problem in one message."""


class NotInVariant(AttributeError):
    """The field / group is not in the selected variant (absent=...)."""


class Group(Structure, metaclass=EndianMeta):
    """Base of a model group: packed, the same layout everywhere. class Body(Group, endian=ENDIAN): pass"""
    _pack_ = 1
    _layout_ = "ms"


# ---------------------------------------------------------------- paths

_TOKEN = re.compile(r"\.?([A-Za-z_]\w*)|\[(\d+)(?::(\d+))?\]")


def parse(path: str) -> list:
    """"nav.lat" -> ["nav", "lat"]; "voltages[0:8]" -> ["voltages", slice(0, 8)]; "temps[3]" -> ["temps", 3]."""
    tokens, pos = [], 0
    while pos < len(path):
        m = _TOKEN.match(path, pos)
        if not m or m.end() == pos:
            raise SignalsError(f"bad path {path!r} at {path[pos:]!r}")
        if m.group(1):
            tokens.append(m.group(1))
        elif m.group(3) is not None:
            tokens.append(slice(int(m.group(2)), int(m.group(3))))
        else:
            tokens.append(int(m.group(2)))
        pos = m.end()
    return tokens


def show(tokens) -> str:
    out = ""
    for t in tokens:
        if isinstance(t, str):
            out += ("." if out else "") + t
        elif isinstance(t, slice):
            out += f"[{t.start}:{t.stop}]"
        else:
            out += f"[{t}]"
    return out


def get(obj, tokens) -> Any:
    for t in tokens:
        if isinstance(t, str):
            obj = getattr(obj, t)
        elif isinstance(t, slice):
            obj = list(obj[t])
        else:
            obj = obj[t]
    return obj


def put(obj, tokens, value) -> None:
    """Writes value at the path: a scalar, a list (array), a dict (structure) or a ctypes object."""
    for t in tokens[:-1]:
        obj = getattr(obj, t) if isinstance(t, str) else obj[t]
    last = tokens[-1] if tokens else None
    if last is None:
        assign(obj, value)
        return
    current = getattr(obj, last) if isinstance(last, str) else obj[last]
    if isinstance(value, dict) or (isinstance(value, (list, tuple)) and not isinstance(last, slice)
                                   and isinstance(current, Array)):
        assign(current, value)
    elif isinstance(last, str):
        setattr(obj, last, value)
    elif isinstance(last, slice):
        for i, v in zip(range(last.start, last.stop), value):
            obj[i] = v
    else:
        obj[last] = value


def assign(target, value) -> None:
    """Writes a dict into a structure or a list into an array, recursively."""
    if isinstance(value, dict):
        for name, v in value.items():
            put(target, parse(name), v)
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            if isinstance(v, (dict, list, tuple)):
                assign(target[i], v)
            else:
                target[i] = v
    elif isinstance(value, (Structure, Array)):
        ctypes.memmove(ctypes.addressof(target), ctypes.addressof(value), ctypes.sizeof(target))
    else:
        raise SignalsError(f"cannot write {value!r} into a {type(target).__name__}")


# ---------------------------------------------------------------- layouts

def fields_of(cls) -> list[tuple[str, type]]:
    """(name, type) of a structure, base classes first (ctypes appends the fields of subclasses)."""
    out = []
    for klass in reversed(cls.__mro__):
        for f in klass.__dict__.get("_fields_", ()):
            out.append((f[0], f[1]))
    return out


def own_fields(cls) -> list[tuple[str, type]]:
    return [(f[0], f[1]) for f in cls.__dict__.get("_fields_", ())]


def is_struct(t) -> bool:
    return isinstance(t, type) and issubclass(t, Structure)


def is_array(t) -> bool:
    return isinstance(t, type) and issubclass(t, Array)


def is_special(t) -> bool:
    """Length / counter / checksum and other field types of the message itself."""
    return isinstance(t, type) and issubclass(t, FieldType)


def shape(t, endian: str):
    """Comparable description of a type's bytes: equal shapes can be copied as bytes."""
    if is_struct(t):
        e = byte_order(t)
        return ("S", e, tuple((n, getattr(t, n).offset, shape(ft, e)) for n, ft in fields_of(t)))
    if is_array(t):
        return ("A", t._length_, shape(t._type_, endian))
    return ("V", getattr(t, "_type_", t.__name__), endian if ctypes.sizeof(t) > 1 else "-")


class Node(NamedTuple):
    """A place in a structure: offset in bytes, type, byte order, path tokens."""
    offset: int
    type: type
    endian: str
    tokens: tuple


def resolve(cls, tokens, base: Optional[Node] = None) -> Node:
    """Node of a path in structure cls ([] is the structure itself)."""
    node = base or Node(0, cls, byte_order(cls), ())
    for t in tokens:
        tp = node.type
        if isinstance(t, str):
            if not is_struct(tp):
                raise SignalsError(f"{show(node.tokens) or tp.__name__} is not a structure (path {show(tokens)})")
            types = dict(fields_of(tp))
            if t not in types:
                raise SignalsError(f"{tp.__name__} has no field {t!r} (path {show(tokens)})")
            node = Node(node.offset + getattr(tp, t).offset, types[t], byte_order(tp), node.tokens + (t,))
        else:
            if not is_array(tp):
                raise SignalsError(f"{show(node.tokens)} is not an array (path {show(tokens)})")
            elem, size = tp._type_, ctypes.sizeof(tp._type_)
            if isinstance(t, slice):
                if not 0 <= t.start < t.stop <= tp._length_:
                    raise SignalsError(f"{show(node.tokens)}{show([t])}: out of 0..{tp._length_}")
                node = Node(node.offset + t.start * size, elem * (t.stop - t.start), node.endian, node.tokens + (t,))
            else:
                if not 0 <= t < tp._length_:
                    raise SignalsError(f"{show(node.tokens)}[{t}]: out of 0..{tp._length_}")
                node = Node(node.offset + t * size, elem, node.endian, node.tokens + (t,))
    return node


def leaves(node: Node) -> list[Node]:
    """Scalar places under a node (array elements one by one)."""
    tp = node.type
    if is_struct(tp):
        out = []
        for name, _ in fields_of(tp):
            out.extend(leaves(resolve(tp, [name], Node(node.offset, tp, node.endian, node.tokens))))
        return out
    if is_array(tp):
        out = []
        size = ctypes.sizeof(tp._type_)
        for i in range(tp._length_):
            out.extend(leaves(Node(node.offset + i * size, tp._type_, node.endian, _index(node.tokens, i))))
        return out
    return [node]


def _index(tokens: tuple, i: int) -> tuple:
    """Path of element i of an array path (a slice path counts from its start)."""
    if tokens and isinstance(tokens[-1], slice):
        return tokens[:-1] + (tokens[-1].start + i,)
    return tokens + (i,)


def element(node: Node, i: int) -> Node:
    size = ctypes.sizeof(node.type._type_)
    return Node(node.offset + i * size, node.type._type_, node.endian, _index(node.tokens, i))


def child(node: Node, name: str) -> Node:
    return resolve(node.type, [name], Node(node.offset, node.type, node.endian, node.tokens))
