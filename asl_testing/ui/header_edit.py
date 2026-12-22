"""Reads and rewrites the header of a project: the base class of [tool.asl] projects (ProjectBase) and its families.

The header file (lib/project/header.py in a project made by the wizard) is the only source; the interface writes it.
What is edited:

    ProjectBase   _fields_ (name, type, array size, in the constructor or not), endian=, _channel, _direction,
                  _timing and the constructor __init__ when it is the plain one this module writes
    families      the classes of the same file derived from ProjectBase: _signature, _channel; new ones, removed ones

Every other line (docstrings, comments, own methods, a constructor written by hand) stays as it is. The file is
parsed with ast here; nothing is imported into the server. What the change does to the messages (their sizes,
the calls that pass the header values by position, the fields used by name) is found by plan(): the sizes come from
asl_testing.ui.header_probe, run in a separate process once with the file as it is and once with the new text.
"""

__author__ = "İsmail Baysal"

import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

CTYPES = re.compile(r"\bc_[a-z0-9_]+\b")
ASL_NAMES = ("BaseMessageStructure", "Direction", "Signature", "Timing")
SKIP_DIRS = {"asl_testing", ".git", ".venv", "venv", "env", "__pycache__", "node_modules", "logs", "build", "dist", ".backup"}

# The header of a new project (the example project's): sources, destination, message id, length, counter.
TEMPLATE_FIELDS = [
    {"name": "sourceId", "type": "c_uint32", "count": 0, "init": True},
    {"name": "destinationId", "type": "c_uint32", "count": 0, "init": True},
    {"name": "messageId", "type": "c_uint32", "count": 0, "init": True},
    {"name": "messageLength", "type": "Length16", "count": 0, "init": False, "comment": "# length of the packet, filled in when it is sent"},
    {"name": "messageCounter", "type": "Counter8", "count": 0, "init": False, "comment": "# one up at every send"},
]


class HeaderError(ValueError):
    pass


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def template(channel_expr: str = "") -> dict:
    """The header of a new project as the editor's data."""
    return {"class": "ProjectBase", "endian": "ENDIAN", "fields": [dict(f) for f in TEMPLATE_FIELDS],
            "channel": channel_expr, "direction": "Direction.RX", "timing": "Timing()",
            "families": [{"name": "Family1", "signature": ["destinationId", "messageId"], "channel": ""}],
            "init": "generated"}


# ------------------------------------------------------------------------ where

def header_file(project) -> tuple[Path, str]:
    """(file, class name) of the first [tool.asl] projects base."""
    specs = project.settings.get("projects") or []
    if not specs:
        raise HeaderError("[tool.asl] projects is not set: the header class is not known")
    module, _, cls = str(specs[0]).partition(":")
    base = project.root / Path(*module.split("."))
    for file in (base.with_suffix(".py"), base / "__init__.py"):
        if file.is_file():
            return file, cls or "ProjectBase"
    raise HeaderError(f"{module}: no such file under the project ({base}.py)")


# ------------------------------------------------------------------------ reading

def _seg(text: str, node) -> str:
    return ast.get_source_segment(text, node) or ""


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    node = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name), None)
    if node is None:
        raise HeaderError(f"no class {name!r} in the header file")
    return node


def _assign(body: list, name: str):
    for n in body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and n.targets[0].id == name:
            return n
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name:
            return n
    return None


def _func(body: list, name: str):
    return next((n for n in body if isinstance(n, ast.FunctionDef) and n.name == name), None)


def _init_kind(fn) -> tuple[str, list]:
    """("generated", [field names in order]) for the plain constructor, else ("custom", [])."""
    if fn is None:
        return "none", []
    a = fn.args
    params = [x.arg for x in a.args]
    if params[:1] != ["self"] or a.vararg or a.kwonlyargs or a.defaults or not a.kwarg:
        return "custom", []
    *sets, last = fn.body if fn.body else [None]
    ok_last = (isinstance(last, ast.Expr) and isinstance(last.value, ast.Call)
               and isinstance(last.value.func, ast.Attribute) and last.value.func.attr == "__init__"
               and isinstance(last.value.func.value, ast.Call) and _seg_name(last.value.func.value.func) == "super")
    fields = []
    for s in sets:
        if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Attribute)
                and isinstance(s.targets[0].value, ast.Name) and s.targets[0].value.id == "self"
                and isinstance(s.value, ast.Name)):
            return "custom", []
        fields.append((s.targets[0].attr, s.value.id))
    if not ok_last or [p for _, p in fields] != params[1:]:
        return "custom", []
    return "generated", [f for f, _ in fields]


def _seg_name(node) -> str:
    return node.id if isinstance(node, ast.Name) else (node.attr if isinstance(node, ast.Attribute) else "")


def _fields(text: str, node) -> list:
    """[{name, type, count, comment}] of a _fields_ list; raises HeaderError for a list written with code."""
    if node is None:
        return []
    value = node.value
    if not isinstance(value, (ast.List, ast.Tuple)):
        raise HeaderError("_fields_ is not a plain list: edit it in the editor")
    lines = text.splitlines()
    out = []
    for item in value.elts:
        if not (isinstance(item, ast.Tuple) and len(item.elts) in (2, 3) and isinstance(item.elts[0], ast.Constant)):
            raise HeaderError("_fields_: every item must be (\"name\", type)")
        kind = item.elts[1]
        count = 0
        if isinstance(kind, ast.BinOp) and isinstance(kind.op, ast.Mult) and isinstance(kind.right, ast.Constant):
            count, kind = int(kind.right.value), kind.left
        line = lines[item.end_lineno - 1]
        tail = line[item.end_col_offset:]
        comment = tail[tail.index("#"):].strip() if "#" in tail else ""
        field = {"name": item.elts[0].value, "type": _seg(text, kind), "count": count, "comment": comment}
        if len(item.elts) == 3:
            field["bits"] = _seg(text, item.elts[2])
        out.append(field)
    return out


def _signature(text: str, node):
    if node is None:
        return "inherit"
    v = node.value
    if isinstance(v, ast.Constant) and v.value is None:
        return None
    if isinstance(v, ast.Call) and _seg_name(v.func) == "Signature" and all(isinstance(a, ast.Constant) for a in v.args):
        return [a.value for a in v.args]
    return {"expr": _seg(text, v)}


def parse(text: str, base: str) -> dict:
    """The header of a file as the editor's data."""
    tree = ast.parse(text)
    node = _class(tree, base)
    endian = next((_seg(text, k.value) for k in node.keywords if k.arg == "endian"), "")
    kind, init_fields = _init_kind(_func(node.body, "__init__"))
    fields = _fields(text, _assign(node.body, "_fields_"))
    for f in fields:
        f["init"] = f["name"] in init_fields
    order = {name: i for i, name in enumerate(init_fields)}
    expr = lambda name: _seg(text, _assign(node.body, name).value) if _assign(node.body, name) else ""  # noqa: E731
    families = []
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and any(_seg_name(b) == base for b in n.bases):
            sig = _signature(text, _assign(n.body, "_signature"))
            ch = _assign(n.body, "_channel")
            families.append({"name": n.name, "signature": sig, "channel": _seg(text, ch.value) if ch else "",
                             "line": n.lineno})
    return {"class": base, "endian": endian, "fields": fields, "init": kind, "init_order": list(order),
            "channel": expr("_channel"), "direction": expr("_direction"), "timing": expr("_timing"),
            "families": families}


def read(project) -> dict:
    file, base = header_file(project)
    text = file.read_text(encoding="utf-8")
    try:
        data = parse(text, base)
        error = ""
    except HeaderError as e:
        data, error = {"class": base, "fields": [], "families": []}, str(e)
    return {**data, "path": file.relative_to(project.root).as_posix(), "sha": _sha(text), "error": error,
            "types": _known_types(project, file, text), "channels": _channel_names(project)}


def _channel_names(project) -> list:
    """["Channels.CONTROL", ...]: the channels of [tool.asl] channels, read with ast."""
    module, _, cls = str(project.settings.get("channels") or "").partition(":")
    if not module or not cls:
        return []
    file = project.root / (module.replace(".", "/") + ".py")
    try:
        node = _class(ast.parse(file.read_text(encoding="utf-8")), cls)
    except (OSError, SyntaxError, HeaderError):
        return []
    return [f"{cls}.{t.id}" for n in node.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)]


def _known_types(project, file: Path, text: str) -> list:
    """Type names the editor offers: ctypes, names imported into the header, classes of a types module beside it."""
    names = ["c_uint8", "c_uint16", "c_uint32", "c_uint64", "c_int8", "c_int16", "c_int32", "c_int64",
             "c_float", "c_double", "c_char"]
    tree = ast.parse(text)
    for n in tree.body:
        if isinstance(n, ast.ImportFrom) and n.module and "type" in n.module.rsplit(".", 1)[-1]:
            names += [a.asname or a.name for a in n.names]
    types = file.parent / "types.py"
    if types.is_file():
        try:
            names += [n.name for n in ast.parse(types.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)]
        except SyntaxError:
            pass
    return list(dict.fromkeys(names))


# ------------------------------------------------------------------------ writing

def _check_name(name: str, what: str) -> None:
    if not isinstance(name, str) or not name.isidentifier():
        raise HeaderError(f"{what}: {name!r} is not a Python name")


def _check_expr(value: str, what: str) -> None:
    try:
        ast.parse(value, mode="eval")
    except SyntaxError:
        raise HeaderError(f"{what}: {value!r} is not a Python expression") from None


def _fields_text(fields: list, indent: str) -> str:
    if not fields:
        return f"{indent}_fields_ = []\n"
    width = max(len(f["name"]) for f in fields) + 5
    out = [f"{indent}_fields_ = [\n"]
    for f in fields:
        kind = f["type"] + (f" * {int(f['count'])}" if int(f.get("count") or 0) > 1 else "")
        bits = f", {f['bits']}" if f.get("bits") else ""
        name = f'"{f["name"]}",'
        comment = f"  {f['comment']}" if f.get("comment") else ""
        out.append(f"{indent}    ({name:<{width}}{kind}{bits}),{comment}\n")
    out.append(f"{indent}]\n")
    return "".join(out)


def _init_text(fields: list, indent: str) -> str:
    names = [f["name"] for f in fields if f.get("init")]
    params = [n.lower() for n in names]
    if len(set(params)) != len(params):
        raise HeaderError("constructor: two fields give the same parameter name")
    out = [f"{indent}def __init__(self, {', '.join(params + ['**kw'])}):\n"]
    out += [f"{indent}    self.{n} = {p}\n" for n, p in zip(names, params)]
    out.append(f"{indent}    super().__init__(**kw)\n")
    return "".join(out)


def _validate(spec: dict) -> None:
    names = []
    for f in spec.get("fields") or []:
        _check_name(f.get("name"), "field")
        if f["name"] in names:
            raise HeaderError(f"field {f['name']!r} twice")
        names.append(f["name"])
        _check_expr(f.get("type") or "", f"type of {f['name']}")
        if int(f.get("count") or 0) < 0:
            raise HeaderError(f"{f['name']}: array size must be 0 (none) or more")
    for key in ("endian", "channel", "direction", "timing"):
        if spec.get(key):
            _check_expr(spec[key], key)
    seen = set()
    for fam in spec.get("families") or []:
        _check_name(fam.get("name"), "family")
        if fam["name"] in seen:
            raise HeaderError(f"family {fam['name']!r} twice")
        seen.add(fam["name"])
        if fam.get("channel"):
            _check_expr(fam["channel"], f"channel of {fam['name']}")
        sig = fam.get("signature")
        if isinstance(sig, list):
            for s in sig:
                if s not in names:
                    raise HeaderError(f"family {fam['name']}: signature field {s!r} is not a header field")


class _Edit:
    """Line edits on a text: replace / delete line ranges, insert after a line; applied bottom up."""

    def __init__(self, text: str):
        self.lines = text.splitlines(keepends=True)
        if self.lines and not self.lines[-1].endswith("\n"):
            self.lines[-1] += "\n"
        self.ops = []                                   # (start, end, new text): lines [start, end) -> text

    def add(self, start: int, end: int, new: str) -> None:
        self.ops.append((start, end, len(self.ops), new))

    def replace(self, node, new: str) -> None:
        self.add(node.lineno - 1, node.end_lineno, new)

    def insert(self, after_line: int, new: str) -> None:
        self.add(after_line, after_line, new)

    def text(self) -> str:
        lines = list(self.lines)
        for start, end, _, new in sorted(self.ops, reverse=True):     # same place: added first comes first
            lines[start:end] = [new] if new else []
        return "".join(lines)


def _body_start(node: ast.ClassDef) -> int:
    """Line after which a new statement goes: after the docstring, else after the class line."""
    first = node.body[0] if node.body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        return first.end_lineno
    if isinstance(first, ast.Pass):
        return first.lineno - 1
    return (node.body[0].lineno - 1) if node.body else node.lineno


def edit_text(text: str, spec: dict) -> str:
    """The header text with spec applied (see the module doc for what is written)."""
    _validate(spec)
    base = spec.get("class") or "ProjectBase"
    tree = ast.parse(text)
    node = _class(tree, base)
    current = parse(text, base)
    ed = _Edit(text)
    indent = " " * (node.body[0].col_offset if node.body else node.col_offset + 4)
    fields = spec.get("fields") or []

    # class line: endian=
    if spec.get("endian") is not None and spec.get("endian") != current.get("endian"):
        header_line = ed.lines[node.lineno - 1]
        if not header_line.rstrip().endswith(":"):
            raise HeaderError("the class line spans several lines: change endian= in the editor")
        bases = ", ".join([_seg(text, b) for b in node.bases]
                          + [f"{k.arg}={_seg(text, k.value)}" for k in node.keywords if k.arg != "endian"]
                          + ([f"endian={spec['endian']}"] if spec.get("endian") else []))
        ed.add(node.lineno - 1, node.lineno, f"{' ' * node.col_offset}class {base}({bases}):\n")

    # statements of the class, each replaced where it is; missing ones go after the last one there
    last = _body_start(node)
    pending = []
    managed = [("_fields_", _fields_text(fields, indent) if fields or _assign(node.body, "_fields_") else ""),
               ("_channel", f"{indent}_channel = {spec['channel']}\n" if spec.get("channel") else ""),
               ("_direction", f"{indent}_direction = {spec['direction']}\n" if spec.get("direction") else ""),
               ("_timing", f"{indent}_timing = {spec['timing']}\n" if spec.get("timing") else "")]
    for name, new in managed:
        old = _assign(node.body, name)
        if old is not None:
            if name == "_fields_":
                old_fields = {f["name"]: f for f in _fields(text, old)}
                for f in fields:                        # a comment stays with its field
                    if not f.get("comment") and (f.get("orig") or f["name"]) in old_fields:
                        f["comment"] = old_fields[f.get("orig") or f["name"]].get("comment", "")
                new = _fields_text(fields, indent) if fields else f"{indent}_fields_ = []\n"
            if name != "_fields_" and new and _seg(text, old.value) == new.split("=", 1)[1].strip():
                new = None                              # unchanged: the line stays as it is (its comment too)
            elif name != "_fields_" and new:
                tail = ed.lines[old.end_lineno - 1][old.end_col_offset:].rstrip("\n")
                if tail.strip().startswith("#"):
                    new = new.rstrip("\n") + tail + "\n"
            if new is not None:
                ed.replace(old, new)
            last = old.end_lineno
            if pending:
                ed.insert(old.end_lineno, "".join(pending))
                pending = []
        elif new:
            pending.append(new)
    fn = _func(node.body, "__init__")
    kind, _ = _init_kind(fn)
    wants_init = any(f.get("init") for f in fields)
    if kind == "none" and wants_init:
        pending.append("\n" + _init_text(fields, indent))
    only_pass = [s for s in node.body if isinstance(s, ast.Pass)]
    if pending and only_pass and len(node.body) == 1:
        ed.replace(only_pass[0], "".join(pending))
    elif pending:
        ed.insert(last if kind != "none" or not wants_init else node.end_lineno, "".join(pending))
    if kind == "generated":
        ed.replace(fn, _init_text(fields, indent) if wants_init else "")

    # families
    want = {f["name"]: f for f in spec.get("families") or []}
    have = {}
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and any(_seg_name(b) == base for b in n.bases):
            have[n.name] = n
    for name, n in have.items():
        if name not in want:
            start = n.lineno - 1
            while start > 0 and not ed.lines[start - 1].strip():
                start -= 1                              # the blank lines before it go too
            ed.add(start, n.end_lineno, "")
            continue
        fam, ind = want[name], " " * (n.body[0].col_offset if n.body else n.col_offset + 4)
        sig, ch = fam.get("signature", "inherit"), fam.get("channel") or ""
        old_sig, old_ch = _assign(n.body, "_signature"), _assign(n.body, "_channel")
        sig_text = "" if sig == "inherit" else (f"{ind}_signature = None\n" if sig is None else (
            f"{ind}_signature = {sig['expr']}\n" if isinstance(sig, dict)
            else f"{ind}_signature = Signature({', '.join(json.dumps(s) for s in sig)})\n"))
        ch_text = f"{ind}_channel = {ch}\n" if ch else ""
        only_pass = len(n.body) == 1 and isinstance(n.body[0], ast.Pass)
        def same(old, new):
            return old is not None and new and _seg(text, old.value) == new.split("=", 1)[1].strip()
        if old_sig is not None and not (same(old_sig, sig_text) and (old_ch is not None or not ch_text)):
            ed.replace(old_sig, sig_text + ("" if old_ch is not None else ch_text))
        if old_ch is not None and not (same(old_ch, ch_text) and old_sig is not None):
            ed.replace(old_ch, ch_text if old_sig is not None else (sig_text + ch_text))
        if old_sig is None and old_ch is None and (sig_text or ch_text):
            if only_pass:
                ed.replace(n.body[0], sig_text + ch_text)
            else:
                ed.insert(_body_start(n), sig_text + ch_text)
    new_fams = [f for f in spec.get("families") or [] if f["name"] not in have]
    if new_fams:
        block = ""
        for fam in new_fams:
            sig = fam.get("signature", "inherit")
            body = ""
            if sig is None:
                body += "    _signature = None\n"
            elif isinstance(sig, list):
                body += f"    _signature = Signature({', '.join(json.dumps(s) for s in sig)})\n"
            if fam.get("channel"):
                body += f"    _channel = {fam['channel']}\n"
            block += f"\n\nclass {fam['name']}({base}):\n{body or '    pass' + chr(10)}"
        ed.insert(len(ed.lines), block)
    out = ed.text()
    out = re.sub(r"\n{4,}", "\n\n\n", out)
    out = _ensure_imports(out, base)
    ast.parse(out)                                      # never answer a text that does not parse
    return out


def _ensure_imports(text: str, base: str) -> str:
    """ctypes names and the asl_testing names (Signature, Direction, Timing) the header uses are imported."""
    tree = ast.parse(text)
    defined = set()
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            defined |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, (ast.ClassDef, ast.FunctionDef)):
            defined.add(n.name)
        elif isinstance(n, ast.Assign):
            defined |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    missing_c = sorted(u for u in used - defined if CTYPES.fullmatch(u))
    missing_a = sorted(u for u in used - defined if u in ASL_NAMES)
    for module, missing in (("ctypes", missing_c), ("asl_testing", missing_a)):
        if not missing:
            continue
        tree = ast.parse(text)
        lines = text.splitlines(keepends=True)
        node = next((n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == module
                     and not any(a.name == "*" for a in n.names)), None)
        if node is not None:
            names = [a.name if not a.asname else f"{a.name} as {a.asname}" for a in node.names]
            names = sorted(set(names) | set(missing))
            lines[node.lineno - 1:node.end_lineno] = [f"from {module} import {', '.join(names)}\n"]
        else:
            imports = [n.end_lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
            first = tree.body[0] if tree.body else None
            doc = isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant)
            starts = [n.lineno - 1 for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
            if module == "ctypes" and starts:                   # the standard library first
                at, line = min(starts), f"from {module} import {', '.join(missing)}\n\n"
            else:
                at = max(imports) if imports else (first.end_lineno if doc else 0)
                line = f"from {module} import {', '.join(missing)}\n"
            lines.insert(at, line)
        text = "".join(lines)
    return text


# ------------------------------------------------------------------------ impact

def _py_files(root: Path):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for f in files:
            if f.endswith(".py"):
                yield Path(folder) / f


def scan_uses(root: Path, classes: set, names: set, limit: int = 200) -> dict:
    """Calls of the message classes with values by position, and attributes named as header fields."""
    calls, attrs = [], []
    for file in _py_files(root):
        try:
            text = file.read_text(encoding="utf-8")
            tree = ast.parse(text)
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        rel = file.relative_to(root).as_posix()
        lines = text.splitlines()
        for n in ast.walk(tree):
            if classes and isinstance(n, ast.Call) and n.args and isinstance(n.func, ast.Name) and n.func.id in classes and len(calls) < limit:
                calls.append({"file": rel, "line": n.lineno, "code": lines[n.lineno - 1].strip()[:160],
                              "message": _seg_name(n.func), "positional": len(n.args)})
            elif names and isinstance(n, ast.Attribute) and n.attr in names and len(attrs) < limit:
                attrs.append({"file": rel, "line": n.lineno, "code": lines[n.lineno - 1].strip()[:160],
                              "field": n.attr})
    return {"calls": calls, "attrs": attrs}


def probe(project, source: Optional[str] = None) -> dict:
    """Sizes of the header and the messages (asl_testing.ui.header_probe in a separate process)."""
    proc = subprocess.run([project.python, "-m", "asl_testing.ui.header_probe", "--root", str(project.root)],
                          cwd=project.root, env=project.env(), input=json.dumps({"source": source}),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (proc.stderr or proc.stdout)[-800:] or "the probe gave no answer"}


def layout(project) -> Optional[dict]:
    """The header as the class in the file really is (size and field offsets by ctypes), None if it does not load."""
    found = probe(project)
    if found.get("error") or found.get("header_size") is None:
        return None
    return {"size": found["header_size"], "fields": found.get("header_fields") or []}


def impact(project, old: dict, new: dict, old_probe: dict, new_probe: dict) -> dict:
    blocking, warnings = [], []
    if new_probe.get("error"):
        blocking.append(f"the new header does not load: {new_probe['error']}")
    for module, error in (new_probe.get("module_errors") or {}).items():
        if module not in (old_probe.get("module_errors") or {}):
            warnings.append(f"{module} does not load with the new header: {error}")
    old_names = [f["name"] for f in old.get("fields", [])]
    new_names = [f["name"] for f in new.get("fields", [])]
    renamed = {f["orig"]: f["name"] for f in new.get("fields", []) if f.get("orig") and f["orig"] != f["name"]}
    kept = {f.get("orig") or f["name"] for f in new.get("fields", [])}
    removed = [n for n in old_names if n not in kept]
    old_init = [f["name"] for f in old.get("fields", []) if f.get("init")]
    new_init = [f["name"] for f in new.get("fields", []) if f.get("init")]
    new_init_orig = [f.get("orig") or f["name"] for f in new.get("fields", []) if f.get("init")]
    init_changed = new.get("init") != "custom" and old_init != new_init_orig     # a renamed one keeps its place
    have = {f["name"] for f in old.get("families", [])}
    for fam in old.get("families", []):
        if fam["name"] not in {f["name"] for f in new.get("families", [])}:
            subs = [c for c, v in (old_probe.get("classes") or {}).items() if v.get("family") == fam["name"]]
            if subs:
                blocking.append(f"family {fam['name']} is removed but {len(subs)} messages derive from it: "
                                f"{', '.join(subs[:8])}")
    sigs = {}
    for fam in new.get("families", []):
        if isinstance(fam.get("signature"), list):
            key = (tuple(fam["signature"]), fam.get("channel") or new.get("channel") or "")
            if key in sigs:
                warnings.append(f"families {sigs[key]} and {fam['name']} have the same signature on the same "
                                "channel: their messages are told apart only by the values")
            sigs[key] = fam["name"]
    sizes = []
    for name, v in (old_probe.get("classes") or {}).items():
        n = (new_probe.get("classes") or {}).get(name, {})
        if n.get("size") != v.get("size"):
            sizes.append({"message": name, "old": v.get("size"), "new": n.get("size"), "family": v.get("family")})
    hs_old, hs_new = old_probe.get("header_size"), new_probe.get("header_size")
    if hs_old is not None and hs_new is not None and hs_old != hs_new:
        warnings.append(f"the header changes from {hs_old} to {hs_new} bytes: runs recorded before decode wrongly "
                        "with the new header")
    classes = set((old_probe.get("classes") or {}).keys()) | {f["name"] for f in old.get("families", [])} \
        | {old.get("class", "")}
    uses = scan_uses(project.root, classes if init_changed else set(), set(removed) | set(renamed))
    if init_changed and uses["calls"]:
        warnings.append(f"the constructor changes ({', '.join(old_init) or '-'} -> {', '.join(new_init) or '-'}): "
                        f"{len(uses['calls'])} calls pass values by position, check them (they are not changed)")
    if uses["attrs"]:
        warnings.append(f"removed or renamed fields are used by name in {len(uses['attrs'])} place(s)")
    return {"blocking": blocking, "warnings": warnings, "sizes": sizes, "removed": removed, "renamed": renamed,
            "init_old": old_init, "init_new": new_init, "header_size_old": hs_old, "header_size_new": hs_new,
            **uses, "families_before": sorted(have)}


# ------------------------------------------------------------------------ plan / apply

def plan(project, spec: dict) -> dict:
    file, base = header_file(project)
    text = file.read_text(encoding="utf-8")
    old = parse(text, base)
    spec = {**spec, "class": base}
    if old["init"] == "custom":
        for f in spec.get("fields", []):            # a constructor written by hand is not changed
            f["init"] = False
    new_text = edit_text(text, json.loads(json.dumps(spec)))
    rel = file.relative_to(project.root).as_posix()
    diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                        f"a/{rel}", f"b/{rel}"))
    old_probe = probe(project)
    new_probe = probe(project, new_text) if new_text != text else old_probe
    result = impact(project, old, {**spec, "init": old["init"]}, old_probe, new_probe)
    return {"path": rel, "sha": _sha(text), "diff": diff, "text": new_text, "changed": new_text != text,
            "impact": result, "custom_init": old["init"] == "custom"}


def apply(project, spec: dict, sha: str, backup_dir: Path) -> dict:
    result = plan(project, spec)
    if sha and result["sha"] != sha:
        raise HeaderError("the header file changed since it was read: read it again")
    if result["impact"]["blocking"]:
        raise HeaderError("; ".join(result["impact"]["blocking"]))
    if not result["changed"]:
        return {**{k: v for k, v in result.items() if k != "text"}, "written": False}
    file, _ = header_file(project)
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{file.stem}.{time.strftime('%Y%m%d-%H%M%S')}.py"
    shutil.copy2(file, backup)
    file.write_text(result["text"], encoding="utf-8", newline="")
    return {"path": result["path"], "diff": result["diff"], "written": True, "backup": str(backup),
            "sha": _sha(result["text"]), "impact": result["impact"]}


__all__ = ["HeaderError", "apply", "edit_text", "header_file", "parse", "plan", "read", "template"]
