"""Sizes of a project's header and messages, with the header file as it is or with a new text of it.

Run by the asl-ui server in a separate process (the project code never runs inside the server):

    python -m asl_testing.ui.header_probe --root R < {"source": null | "new text of the header file"}

With a source, the header module is made from that text before anything of the project is imported, so the message
classes derive from the new header. The answer is one JSON line:
{"header_size", "header_fields": [{name, offset, size}], "families": {name: signature fields | null}, "classes": {name: {size, family, module}}} or {"error"}.
"""

__author__ = "İsmail Baysal"

import argparse
import ctypes
import importlib
import importlib.util
import json
import sys
import traceback
from pathlib import Path

from asl_testing.ui.decode import _import_neighbours, _subclasses
from asl_testing.ui.project import Project


def _load_source(module: str, source: str, file: str) -> None:
    parent, _, leaf = module.rpartition(".")
    if parent:
        importlib.import_module(parent)
    spec = importlib.util.spec_from_loader(module, loader=None, origin=file)
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = file
    sys.modules[module] = mod
    exec(compile(source, file, "exec"), mod.__dict__)       # noqa: S102 - the project's own header, in its process
    if parent:
        setattr(sys.modules[parent], leaf, mod)


def run(project: Project, source) -> dict:
    settings = project.settings
    specs = settings.get("projects") or []
    if not specs:
        return {"error": "[tool.asl] projects is not set"}
    module, _, attr = str(specs[0]).partition(":")
    if source is not None:
        file = str(project.root / (module.replace(".", "/") + ".py"))
        _load_source(module, source, file)
    base = getattr(importlib.import_module(module), attr or "ProjectBase")
    header_module = sys.modules[base.__module__]
    families = {}
    for name, obj in vars(header_module).items():
        if isinstance(obj, type) and issubclass(obj, base) and obj is not base and obj.__module__ == base.__module__:
            sig = getattr(obj, "_signature", None)
            families[name] = list(getattr(sig, "fields", None) or getattr(sig, "names", None) or []) if sig else None
    module_errors = {}
    for name in settings.get("messages", []) or []:     # a module that breaks with the new header is reported
        try:
            importlib.import_module(name)
        except Exception as e:                          # noqa: BLE001
            last = traceback.extract_tb(e.__traceback__)[-1:]
            where = f" ({Path(last[0].filename).name}:{last[0].lineno})" if last else ""
            module_errors[name] = f"{type(e).__name__}: {e}{where}"
    _import_neighbours(module)
    classes = {}
    for cls in _subclasses(base):
        name = cls.__name__
        if cls.__module__ == base.__module__ or getattr(cls, "_fields_", None) is None or name in classes:
            continue
        family = next((c.__name__ for c in cls.__mro__[1:] if c.__name__ in families), base.__name__)
        try:
            size = ctypes.sizeof(cls)
        except TypeError:
            size = None
        classes[name] = {"size": size, "family": family, "module": cls.__module__}
    layout = []                                         # the header's own fields as ctypes lays them out
    for field in getattr(base, "_fields_", None) or []:
        descriptor = getattr(base, field[0], None)
        if hasattr(descriptor, "offset"):
            layout.append({"name": field[0], "offset": descriptor.offset, "size": descriptor.size})
    return {"header_size": ctypes.sizeof(base), "header_fields": layout, "families": families, "classes": classes,
            "module_errors": module_errors}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args(argv)
    project = Project(args.root)
    sys.path[:0] = [str(project.root)]
    request = json.load(sys.stdin)
    try:
        out = run(project, request.get("source"))
    except Exception as e:                                  # noqa: BLE001 - the page shows it
        last = traceback.extract_tb(e.__traceback__)[-1:]
        where = f" ({Path(last[0].filename).name}:{last[0].lineno})" if last else ""
        out = {"error": f"{type(e).__name__}: {e}{where}"}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
