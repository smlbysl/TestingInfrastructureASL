"""Decodes rows of traffic.csv into the fields of the project's message classes.

Run by the asl-ui server in a separate process, so the project code never runs inside the server:

    python -m asl_testing.ui.decode --root R < rows.json

rows.json is a list of {"message": class name, "data": "hex bytes"}; the answer is one JSON line,
a list of {"message", "fields": [[name, value], ...], "valid": bool} or {"message", "error"} in the same order.

The classes are the subclasses of the [tool.asl] projects bases, found after importing the modules beside each
base (its package, not the subpackages: test modules are left alone) and the [tool.asl] messages modules.
"""

__author__ = "İsmail Baysal"

import argparse
import ctypes
import importlib
import json
import pkgutil
import sys

from asl_testing.ui.project import Project


def _import_neighbours(module_name: str) -> None:
    package = module_name.rpartition(".")[0]
    if not package:
        return
    try:
        pkg = importlib.import_module(package)
    except Exception:                                   # noqa: BLE001
        return
    for info in pkgutil.iter_modules(getattr(pkg, "__path__", [])):
        if not info.ispkg and not info.name.startswith(("test", "conftest")):
            try:
                importlib.import_module(f"{package}.{info.name}")
            except Exception:                           # noqa: BLE001
                pass


def _subclasses(cls) -> list:
    found, todo = [], [cls]
    while todo:
        c = todo.pop()
        for sub in c.__subclasses__():
            if sub not in found:
                found.append(sub)
                todo.append(sub)
    return found


def message_classes(settings: dict) -> dict:
    """{class name: class} of the project's messages."""
    for name in settings.get("messages", []) or []:
        importlib.import_module(name)
    classes = {}
    for spec in settings.get("projects", []) or []:
        module, _, attr = spec.partition(":")
        _import_neighbours(module)
        base = getattr(importlib.import_module(module), attr)
        for cls in _subclasses(base):
            if getattr(cls, "_fields_", None) is not None:
                classes.setdefault(cls.__name__, cls)
    return classes


def _value(v):
    if hasattr(v, "val"):
        try:
            return _value(v.val)
        except Exception:                               # noqa: BLE001
            pass
    if isinstance(v, ctypes.Array):
        return [_value(x) for x in v]
    if isinstance(v, bytes):
        return v.hex(" ")
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    return str(v)


def field_names(cls) -> list:
    return [f[0] for c in reversed(cls.__mro__) for f in c.__dict__.get("_fields_", [])]


def decode(cls, raw: bytes) -> dict:
    empty = cls.from_buffer_copy(bytes(ctypes.sizeof(cls)))
    valid = empty.validate(raw)
    try:
        image = empty._image(raw, empty._rx_body(raw))
    except Exception:                                   # noqa: BLE001
        image = (raw + bytes(ctypes.sizeof(cls)))[:ctypes.sizeof(cls)]
    msg = cls.from_buffer_copy(image)
    return {"message": cls.__name__, "valid": bool(valid),
            "fields": [[n, _value(getattr(msg, n))] for n in field_names(cls)],
            "own": [f[0] for f in cls.__dict__.get("_fields_", [])]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args(argv)
    project = Project(args.root)
    sys.path[:0] = [str(project.root)]
    rows = json.load(sys.stdin)
    try:
        classes = message_classes(project.settings)
    except Exception as e:                              # noqa: BLE001
        print(json.dumps([{"message": r.get("message", ""), "error": f"{type(e).__name__}: {e}"} for r in rows]))
        return 0
    out = []
    for row in rows:
        name = row.get("message", "")
        cls = classes.get(name)
        if cls is None:
            out.append({"message": name, "error": (
                f"no class {name!r} in the modules the interface reads (the header package and [tool.asl] messages)"
                if name and name != "?" else "the row names no message class"), "missing_class": True})
            continue
        try:
            out.append(decode(cls, bytes.fromhex(row.get("data", ""))))
        except Exception as e:                          # noqa: BLE001
            out.append({"message": name, "error": f"{type(e).__name__}: {e}"})
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
