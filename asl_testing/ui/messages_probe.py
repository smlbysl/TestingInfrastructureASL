"""The project's message classes and the message objects its modules make, for the Mesajlar panel.

Run by the asl-ui server in a separate process (the project code never runs inside the server):

    python -m asl_testing.ui.messages_probe --root R

Nothing is opened: the modules of [tool.asl] messages and those beside the header are imported, and the objects
their top level makes are read. The answer is one JSON line:

    {"classes": [{name, module, family, size, doc, file, line, fields: [{name, type, offset, size}]}],
     "objects": [{name, module, cls, channel, direction, signature, period}],
     "module_errors": {module: error}, "searched": [modules], "imported": [project modules], "error"?}
"""

__author__ = "İsmail Baysal"

import argparse
import ctypes
import importlib
import inspect
import json
import sys
import traceback
from pathlib import Path

from asl_testing.ui.decode import _import_neighbours, _subclasses
from asl_testing.ui.project import Project


def _where(e: BaseException) -> str:
    last = traceback.extract_tb(e.__traceback__)[-1:]
    return f" ({Path(last[0].filename).name}:{last[0].lineno})" if last else ""


def run(project: Project) -> dict:
    settings = project.settings
    specs = settings.get("projects") or []
    if not specs:
        return {"error": "[tool.asl] projects is not set", "classes": [], "objects": [], "module_errors": {}, "searched": []}
    searched, module_errors, bases = [], {}, []
    for spec in specs:
        module, _, attr = str(spec).partition(":")
        try:
            base = getattr(importlib.import_module(module), attr or "ProjectBase")
        except Exception as e:                          # noqa: BLE001 - the page shows it
            module_errors[module] = f"{type(e).__name__}: {e}{_where(e)}"
            continue
        bases.append(base)
        package = module.rpartition(".")[0]
        searched.append(f"{package}.*" if package else module)
        _import_neighbours(module)
    for name in settings.get("messages", []) or []:
        searched.append(name)
        try:
            importlib.import_module(name)
        except Exception as e:                          # noqa: BLE001
            module_errors[name] = f"{type(e).__name__}: {e}{_where(e)}"
    classes, seen = [], set()
    for base in bases:
        families = {c.__name__ for c in _subclasses(base) if c.__module__ == base.__module__}
        for cls in _subclasses(base):
            if cls in seen or cls.__module__ == base.__module__ or getattr(cls, "_fields_", None) is None:
                continue
            seen.add(cls)
            try:
                size = ctypes.sizeof(cls)
            except TypeError:
                size = None
            try:
                file = str(Path(inspect.getsourcefile(cls)).resolve().relative_to(project.root))
                line = inspect.getsourcelines(cls)[1]
            except (TypeError, OSError, ValueError):
                file, line = "", 0
            own = {f[0] for f in cls.__dict__.get("_fields_", [])}
            fields = []
            for klass in reversed(cls.__mro__):
                for field in klass.__dict__.get("_fields_", []) or []:
                    descriptor = getattr(cls, field[0], None)
                    ftype = field[1]
                    if isinstance(ftype, type) and issubclass(ftype, ctypes.Array):
                        type_name = f"{getattr(ftype._type_, '__name__', '?')} * {ftype._length_}"
                    else:
                        type_name = getattr(ftype, "__name__", str(ftype))
                    fields.append({"name": field[0], "type": type_name, "own": field[0] in own and klass is cls,
                                   "offset": getattr(descriptor, "offset", None), "size": getattr(descriptor, "size", None)})
            family = next((c.__name__ for c in cls.__mro__[1:] if c.__name__ in families), base.__name__)
            classes.append({"name": cls.__name__, "module": cls.__module__, "family": family, "size": size,
                            "doc": (inspect.getdoc(cls) or "").split("\n")[0][:200] if cls.__doc__ else "",
                            "file": file, "line": line, "variable": bool(getattr(cls, "_variable_size", False)),
                            "fields": fields})
    objects, ids, imported = [], set(), []
    for modname, mod in list(sys.modules.items()):      # objects the top level of a project module made
        path = getattr(mod, "__file__", None)
        try:
            if not path or not Path(path).resolve().is_relative_to(project.root):
                continue
        except (OSError, ValueError):
            continue
        imported.append(modname)
        for var, value in list(vars(mod).items()):
            if var.startswith("_") or type(value) not in seen or id(value) in ids:
                continue
            ids.add(id(value))
            timing = getattr(value, "_tx", None) and value._tx.timing
            rx = getattr(value, "_rx", None)
            period = getattr(timing, "period", None) or getattr(getattr(rx, "timing", None), "period", None)
            sig = getattr(value, "_signature_id", None)
            direction = getattr(value, "_direction", None)
            objects.append({"name": var, "module": modname, "cls": type(value).__name__,
                            "channel": str(getattr(value, "_channel", "")),
                            "direction": getattr(direction, "name", str(direction or "")) or "",
                            "signature": f"0x{sig:X}" if isinstance(sig, int) else "", "period": period})
    classes.sort(key=lambda c: (c["module"], c["name"]))
    objects.sort(key=lambda o: (o["module"], o["name"]))
    return {"classes": classes, "objects": objects, "module_errors": module_errors, "searched": searched,
            "imported": sorted(imported)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args(argv)
    project = Project(args.root)
    sys.path[:0] = [str(project.root)]
    try:
        out = run(project)
    except Exception as e:                                  # noqa: BLE001 - the page shows it
        out = {"error": f"{type(e).__name__}: {e}{_where(e)}", "classes": [], "objects": [], "module_errors": {},
               "searched": []}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
