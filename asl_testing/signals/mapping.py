"""Mapping of a variant's messages onto the model, compiled once.

    VARIANT_A = Variant("A", status=From(status_a, at="body"), command=To(command_a, at="body"))
    VARIANT_B = Variant("B",
        status=From(status_b1, status_b2, rename={"temp": "temps"}, sync=Key("cycleCounter")),
        command=To(command_b1, command_b2, key="cycleCounter"))
    DevSignals = Interface(inputs={"status": Status}, outputs={"command": Command},
                           variants=[VARIANT_A, VARIANT_B])

Fields with the same name are mapped by themselves (a whole structure or array at once); only differences are
written: rename (message field -> model path), convert (model path -> (to_model, to_wire)), absent (model
paths the variant does not have), ignore (message fields with no model field). Header fields (of the project
base), length / counter / checksum fields and the sync key are skipped. check_signals() lists every problem.
"""

__author__ = "İsmail Baysal"

import ctypes
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence, Union

from asl_testing.message.endian import byte_order
from asl_testing.signals.model import (Node, SignalsError, child, element, fields_of, get, is_array, is_special,
                                       is_struct, leaves, own_fields, parse, put, resolve, shape, show)


# ---------------------------------------------------------------- sync of split messages

@dataclass(frozen=True)
class Window:
    """One record when every part came within `seconds` of the first one; else incomplete."""
    seconds: float
    incomplete: str = "keep"            # "keep": recorded with complete=False; "drop": not recorded


@dataclass(frozen=True)
class Key:
    """One record when every part with the same value of the field `name` came."""
    name: str
    incomplete: str = "keep"


@dataclass(frozen=True)
class Last:
    """One record when the part `message` (the one closing the cycle) comes, with the parts since the last one."""
    message: type
    incomplete: str = "keep"


Sync = Union[str, Window, Key, Last]


# ---------------------------------------------------------------- declarations

class _Side:
    def __init__(self, *messages: type, at: Optional[str] = None, rename: Optional[dict] = None,
                 convert: Optional[dict] = None, absent: Iterable[str] = (), ignore: Iterable[str] = ()):
        if not messages:
            raise SignalsError(f"{type(self).__name__}() needs at least one message class")
        if at is not None and len(messages) != 1:
            raise SignalsError(f"{type(self).__name__}(at=...) takes one message")
        self.messages = list(messages)
        self.at = at
        self.rename = dict(rename or {})
        self.convert = dict(convert or {})
        self.absent = list(absent)
        self.ignore = set(ignore)

    def key_name(self) -> Optional[str]:
        return None


class From(_Side):
    """RX: the messages that make an input group. history: records kept; sync: see Window / Key / Last."""

    def __init__(self, *messages: type, sync: Sync = "latest", history: int = 2000, **kw):
        super().__init__(*messages, **kw)
        if not (sync == "latest" or isinstance(sync, (Window, Key, Last))):
            raise SignalsError(f"sync={sync!r}: use \"latest\", Window(s), Key(\"field\") or Last(message)")
        if isinstance(sync, Last) and sync.message not in self.messages:
            raise SignalsError(f"Last({sync.message.__name__}): not one of the messages")
        self.sync = sync
        self.history = history

    def key_name(self) -> Optional[str]:
        return self.sync.name if isinstance(self.sync, Key) else None


class To(_Side):
    """TX: the messages an output group is sent with. key: a counter written to every part on each send;
    last: the part sent last (trigger); send: "changed" (parts whose fields changed) or "all"."""

    def __init__(self, *messages: type, key: Optional[str] = None, last: Optional[type] = None,
                 send: str = "changed", **kw):
        super().__init__(*messages, **kw)
        if send not in ("changed", "all"):
            raise SignalsError(f"send={send!r}: \"changed\" or \"all\"")
        if last is not None and last not in self.messages:
            raise SignalsError(f"last={last.__name__}: not one of the messages")
        self.key = key
        self.send = send
        if last is not None:                            # the trigger goes last
            self.messages = [m for m in self.messages if m is not last] + [last]

    def key_name(self) -> Optional[str]:
        return self.key


class Variant:
    """Messages of one variant: Variant("B", status=From(...), command=To(...))."""

    def __init__(self, name: str, **groups: _Side):
        self.name = name
        self.groups = groups

    def messages(self) -> list[type]:
        out = []
        for side in self.groups.values():
            out.extend(m for m in side.messages if m not in out)
        return out

    def __repr__(self) -> str:
        return f"Variant({self.name!r})"


class Interface:
    """The model of a project and its variants: inputs / outputs are {group name: model structure}."""

    def __init__(self, inputs: Optional[dict] = None, outputs: Optional[dict] = None,
                 variants: Sequence[Variant] = ()):
        self.inputs = dict(inputs or {})
        self.outputs = dict(outputs or {})
        self.variants = {v.name: v for v in variants}
        both = set(self.inputs) & set(self.outputs)
        if both:
            raise SignalsError(f"group names used as input and output: {', '.join(sorted(both))}")
        self._plans: dict[str, dict] = {}

    def variant(self, name: str) -> Variant:
        try:
            return self.variants[name]
        except KeyError:
            raise SignalsError(f"no variant {name!r}; variants: {', '.join(self.variants) or 'none'}") from None

    def plans(self, name: str) -> dict[str, "Plan"]:
        """Compiled mappings of a variant by group name (compiled once; SignalsError lists every problem)."""
        if name not in self._plans:
            variant = self.variant(name)
            problems, plans = [], {}
            for group, side in variant.groups.items():
                model = self.inputs.get(group) or self.outputs.get(group)
                if model is None:
                    problems.append(f"{name}.{group}: no such group in the interface")
                    continue
                want = From if group in self.inputs else To
                if not isinstance(side, want):
                    problems.append(f"{name}.{group}: an {'input' if want is From else 'output'} group needs "
                                    f"{want.__name__}(...)")
                    continue
                plan = Plan(group, model, side)
                problems.extend(f"variant {name}: {p}" for p in plan.problems)
                plans[group] = plan
            if problems:
                raise SignalsError("signals do not fit:\n  " + "\n  ".join(problems))
            self._plans[name] = plans
        return self._plans[name]

    def channels(self, name: str) -> list:
        out = []
        for m in self.variant(name).messages():
            ch = vars(m).get("_channel") or getattr(m, "_channel", None)
            if ch is not None and ch not in out:
                out.append(ch)
        return out

    def foreign_channels(self, name: str) -> list:
        """Channels only the other variants use."""
        mine = self.channels(name)
        return [ch for other in self.variants if other != name for ch in self.channels(other) if ch not in mine]


def check_signals(interface: Interface) -> dict[str, list[str]]:
    """Compiles every variant without hardware; SignalsError lists all problems. Returns {variant: groups}."""
    problems, out = [], {}
    for name in interface.variants:
        try:
            out[name] = sorted(interface.plans(name))
        except SignalsError as error:
            problems.append(str(error))
    if problems:
        raise SignalsError("\n".join(problems))
    return out


# ---------------------------------------------------------------- compiled mapping

@dataclass
class Part:
    """One message of a group: byte copies (message offset, model offset, size) and value copies."""
    cls: type
    copies: list = field(default_factory=list)          # [(msg_off, model_off, size)]
    values: list = field(default_factory=list)          # [(msg_tokens, model_tokens, (to_model, to_wire) | None)]
    ranges: list = field(default_factory=list)          # model byte ranges [(start, end)]
    key: Optional[tuple] = None                         # tokens of the key field in this message

    def to_model(self, image: bytes, msg, model, buf: memoryview) -> None:
        """Copies this message (its ctypes image, and the object for value copies) into the model."""
        for src, dst, size in self.copies:
            buf[dst:dst + size] = image[src:src + size]
        if self.values:
            for mt, gt, conv in self.values:
                v = get(msg, mt)
                put(model, gt, conv[0](v) if conv else v)

    def to_message(self, model, buf: memoryview, msg) -> None:
        """Writes the model into the message object."""
        mbuf = memoryview(msg).cast("B")
        for dst, src, size in self.copies:
            mbuf[dst:dst + size] = buf[src:src + size]
        if self.values:
            for mt, gt, conv in self.values:
                v = get(model, gt)
                put(msg, mt, conv[1](v) if conv else v)


class Plan:
    """A group of one variant, compiled: parts, coverage, the absent paths."""

    def __init__(self, group: str, model: type, side: _Side):
        self.group, self.model, self.side = group, model, side
        self.size = ctypes.sizeof(model)
        self.problems: list[str] = []
        self.parts: list[Part] = []
        self._root = Node(0, model, _order(model), ())
        self.absent = []
        for path in side.absent:
            try:
                self.absent.append(resolve(model, parse(path)))
            except SignalsError as error:
                self.problems.append(f"{group}: absent {path!r}: {error}")
        self._convert = {}
        for path, conv in side.convert.items():
            if not (isinstance(conv, tuple) and len(conv) == 2 and all(callable(c) for c in conv)):
                self.problems.append(f"{group}: convert[{path!r}] must be (to_model, to_wire)")
                continue
            try:
                self._convert[_key(resolve(model, parse(path)).tokens)] = conv
            except SignalsError as error:
                self.problems.append(f"{group}: convert {path!r}: {error}")
        used_rename = set()
        for cls in side.messages:
            self.parts.append(self._part(cls, used_rename))
        for name in set(side.rename) - used_rename:
            self.problems.append(f"{group}: rename {name!r}: no message of the group has this field")
        for name in side.ignore - {n for c in side.messages for n, _ in fields_of(c)}:
            self.problems.append(f"{group}: ignore {name!r}: no message of the group has this field")
        self._coverage()
        self._owner = self._owners()

    # -------------------------------------------------------------- compile

    def _part(self, cls: type, used_rename: set) -> Part:
        part = Part(cls)
        side, name = self.side, cls.__name__
        key = side.key_name()
        if key is not None:
            types = dict(fields_of(cls))
            if key not in types:
                self.problems.append(f"{self.group}: {name} has no key field {key!r}")
            else:
                part.key = (key,)
        msg_root = Node(0, cls, _order(cls), ())
        if side.at is not None:
            try:
                self._pair(part, resolve(cls, parse(side.at)), self._root)
            except SignalsError as error:
                self.problems.append(f"{self.group}: {name}: {error}")
            return part
        model_names = {n for n, _ in fields_of(self.model)}
        for fname, ftype in own_fields(cls):
            if is_special(ftype) or fname in side.ignore or fname == key:
                continue
            target = side.rename.get(fname)
            if target is not None:
                used_rename.add(fname)
            elif fname in model_names:
                target = fname
            else:
                self.problems.append(f"{self.group}: {name}.{fname}: no model field of this name "
                                     f"(rename={{{fname!r}: \"model.path\"}} or ignore=[{fname!r}])")
                continue
            try:
                self._pair(part, child(msg_root, fname), resolve(self.model, parse(target)))
            except SignalsError as error:
                self.problems.append(f"{self.group}: {name}.{fname} -> {target}: {error}")
        return part

    def _pair(self, part: Part, src: Node, dst: Node) -> None:
        """src (in the message) -> dst (in the model): bytes when the layouts are equal, else field by field."""
        key = _key(dst.tokens)
        conv = self._convert.get(key)
        inner = any(len(t) > len(key) and t[:len(key)] == key for t in self._convert)
        if conv is None and not inner and shape(src.type, src.endian) == shape(dst.type, dst.endian):
            part.copies.append((src.offset, dst.offset, ctypes.sizeof(dst.type)))
            part.ranges.append((dst.offset, dst.offset + ctypes.sizeof(dst.type)))
            return
        if conv is None and is_struct(src.type) and is_struct(dst.type):
            src_names = {n for n, _ in fields_of(src.type)}
            for n, _ in fields_of(dst.type):
                if n in src_names:
                    self._pair(part, child(src, n), child(dst, n))
            for n in src_names - {n for n, _ in fields_of(dst.type)}:
                self.problems.append(f"{self.group}: {part.cls.__name__}.{show(src.tokens + (n,))}: "
                                     f"no field {n!r} in {show(dst.tokens) or dst.type.__name__}")
            return
        if conv is None and inner and not (is_struct(src.type) or is_array(src.type)):
            raise SignalsError(f"convert inside {show(dst.tokens)}, which is not a structure")
        if conv is None and is_array(src.type) and is_array(dst.type):
            if src.type._length_ != dst.type._length_:
                raise SignalsError(f"{src.type._length_} elements -> {dst.type._length_}")
            for i in range(src.type._length_):
                self._pair(part, element(src, i), element(dst, i))
            return
        if conv is None and (is_struct(src.type) or is_array(src.type) or is_struct(dst.type) or is_array(dst.type)):
            raise SignalsError(f"{src.type.__name__} does not fit {dst.type.__name__}")
        part.values.append((src.tokens, dst.tokens, conv))
        part.ranges.append((dst.offset, dst.offset + ctypes.sizeof(dst.type)))

    def _coverage(self) -> None:
        count = [0] * self.size
        for part in self.parts:
            part.copies = _merged(part.copies)
            for a, b in part.ranges:
                for i in range(a, b):
                    count[i] += 1
        absent = [0] * self.size
        for node in self.absent:
            for i in range(node.offset, node.offset + ctypes.sizeof(node.type)):
                absent[i] = 1
        missing, twice = [], []
        for leaf in leaves(self._root):
            span = range(leaf.offset, leaf.offset + ctypes.sizeof(leaf.type))
            if any(count[i] > 1 for i in span):
                twice.append(show(leaf.tokens))
            elif any(count[i] == 0 and not absent[i] for i in span):
                missing.append(show(leaf.tokens))
            elif any(count[i] and absent[i] for i in span):
                twice.append(show(leaf.tokens) + " (absent and mapped)")
        if missing:
            self.problems.append(f"{self.group}: model fields no message gives: {_short(missing)} "
                                 f"(map them, or absent=[...])")
        if twice:
            self.problems.append(f"{self.group}: model fields given twice: {_short(twice)}")

    def _owners(self) -> list:
        """Part index of every model byte (-1: absent)."""
        owner = [-1] * self.size
        for i, part in enumerate(self.parts):
            for a, b in part.ranges:
                for j in range(a, b):
                    owner[j] = i
        return owner

    # -------------------------------------------------------------- questions

    def parts_of(self, path: str) -> list[int]:
        """Indices of the parts that give a model path (in part order)."""
        node = resolve(self.model, parse(path))
        found = sorted({self._owner[i] for i in range(node.offset, node.offset + ctypes.sizeof(node.type))})
        if found == [-1]:
            return []
        return [i for i in found if i >= 0]

    def absent_tokens(self) -> list[tuple]:
        return [n.tokens for n in self.absent]


def _key(tokens) -> tuple:
    """Path tokens as a dict key: slices are hashable only on Python 3.12+."""
    return tuple(("[:]", t.start, t.stop) if isinstance(t, slice) else t for t in tokens)


def _order(cls) -> str:
    return byte_order(cls)


def _merged(copies: list) -> list:
    """Neighbouring byte copies become one."""
    out = []
    for src, dst, size in sorted(copies, key=lambda c: c[1]):
        if out and out[-1][0] + out[-1][2] == src and out[-1][1] + out[-1][2] == dst:
            out[-1] = (out[-1][0], out[-1][1], out[-1][2] + size)
        else:
            out.append((src, dst, size))
    return out


def _short(names: list, limit: int = 12) -> str:
    return ", ".join(names[:limit]) + (f" ... ({len(names)} in all)" if len(names) > limit else "")
