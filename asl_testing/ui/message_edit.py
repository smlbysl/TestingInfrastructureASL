"""Message classes from the page (Bench → Mesajlar): a new class (and an object), and the fields of a plain class.

A class is editable when its body is only a docstring and `_fields_ = [("name", type), ...]`: the page rewrites that
list and nothing else. A class with more (its own methods, _defaults, a computed field, a variable size, a _fields_
that is not a plain list) is read-only here: it is edited in code. A new class goes at the end of a message module,
its object (optional) at the end of a module of objects. Before anything is written the page sees the diff and the
lines that use a field that goes away; the file is copied to <logs>/.source-backup/ first and a sha guards against a
file changed in between. Nothing is imported: the source is parsed with ast.
"""

from __future__ import annotations

import ast
import builtins
import ctypes
import difflib
import keyword
import re
import shutil
import time
from pathlib import Path

from asl_testing.ui.decorators import SourceError, _sha
from asl_testing.ui.rules_edit import add_imports

CTYPES = sorted(n for n in dir(ctypes) if re.fullmatch(r"c_(u?int(8|16|32|64)|float|double|char|bool|byte|ubyte|short|ushort|long|ulong)", n))
PLAIN = ("_fields_",)


class MessageEditError(SourceError):
    pass


def _file(project, rel: str) -> Path:
    path = (project.root / rel).resolve()
    if not path.is_file() or not path.is_relative_to(project.root) or path.suffix != ".py":
        raise MessageEditError(f"{rel}: not a Python file of the project")
    return path


def _class(tree: ast.Module, cls: str) -> ast.ClassDef:
    node = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls), None)
    if node is None:
        raise MessageEditError(f"class {cls} not found at the top level of the file")
    return node


def _fields_node(node: ast.ClassDef):
    """(the _fields_ assignment, the reason it is read-only or "")."""
    assign, extra = None, []
    for i, item in enumerate(node.body):
        if i == 0 and isinstance(item, ast.Expr) and isinstance(getattr(item, "value", None), ast.Constant) \
                and isinstance(item.value.value, str):
            continue
        if isinstance(item, ast.Assign) and len(item.targets) == 1 and getattr(item.targets[0], "id", "") == "_fields_":
            assign = item
            continue
        extra.append(getattr(item, "name", None) or (getattr(getattr(item, "targets", [None])[0], "id", None)
                                                      if isinstance(item, ast.Assign) else type(item).__name__))
    if assign is None:
        return None, "no _fields_ of its own"
    if extra:
        return assign, "its own code: " + ", ".join(str(e) for e in extra[:4])
    if node.decorator_list:
        return assign, "a decorator"
    value = assign.value
    if not isinstance(value, ast.List) or not all(
            isinstance(e, ast.Tuple) and len(e.elts) == 2 and isinstance(e.elts[0], ast.Constant)
            and isinstance(e.elts[0].value, str) for e in value.elts):
        return assign, "_fields_ is not a plain list of (name, type)"
    return assign, ""


def read(project, rel: str, cls: str) -> dict:
    """{editable, reason, fields: [{name, type}], doc, bases, sha} of a class."""
    path = _file(project, rel)
    text = path.read_text(encoding="utf-8")
    node = _class(ast.parse(text), cls)
    assign, reason = _fields_node(node)
    fields = []
    if assign is not None and isinstance(assign.value, ast.List):
        for e in assign.value.elts:
            if isinstance(e, ast.Tuple) and len(e.elts) == 2:
                fields.append({"name": getattr(e.elts[0], "value", "?"), "type": ast.get_source_segment(text, e.elts[1])})
    return {"file": rel, "class": cls, "editable": not reason, "reason": reason, "fields": fields,
            "doc": ast.get_docstring(node) or "", "bases": [ast.get_source_segment(text, b) for b in node.bases],
            "sha": _sha(text), "names": _names(ast.parse(text))}


def _names(tree: ast.Module) -> list[str]:
    """Names a type in the module may use: imported or defined at the top level."""
    out = set()
    for n in tree.body:
        if isinstance(n, ast.ImportFrom):
            out.update(a.asname or a.name for a in n.names)
        elif isinstance(n, ast.Import):
            out.update((a.asname or a.name).split(".")[0] for a in n.names)
        elif isinstance(n, (ast.ClassDef, ast.FunctionDef)):
            out.add(n.name)
        elif isinstance(n, ast.Assign):
            out.update(t.id for t in n.targets if isinstance(t, ast.Name))
    return sorted(out)


def _check_fields(fields, known: set) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """[(name, type source)], and the ctypes names to import."""
    out, need, seen = [], [], set()
    for f in fields or []:
        name, typ = str(f.get("name") or "").strip(), str(f.get("type") or "").strip()
        if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("_"):
            raise MessageEditError(f"field {name!r}: a Python name, not starting with _")
        if name in seen:
            raise MessageEditError(f"field {name}: twice")
        seen.add(name)
        try:
            expr = ast.parse(typ, mode="eval")
        except SyntaxError:
            raise MessageEditError(f"field {name}: type {typ!r} is not an expression (c_uint16, c_uint8 * 4)") from None
        for n in ast.walk(expr):
            if isinstance(n, ast.Name) and n.id not in known:
                if n.id in CTYPES:
                    need.append(("ctypes", n.id))
                    known.add(n.id)
                else:
                    raise MessageEditError(f"field {name}: {n.id} is not imported in the module (import it first)")
            elif isinstance(n, (ast.Call, ast.Lambda)):
                raise MessageEditError(f"field {name}: a type, not a call")
        out.append((name, typ))
    if not out:
        raise MessageEditError("a message needs at least one field")
    return out, need


def _fields_text(fields, indent: str) -> str:
    width = max(len(n) for n, _ in fields) + 4
    rows = "".join(f'{indent}    ({(chr(34) + n + chr(34) + ",").ljust(width)} {t}),\n' for n, t in fields)
    return f"_fields_ = [\n{rows}{indent}]"


def _uses(project, names: list[str], skip: Path) -> list[dict]:
    """Lines of the project's .py files that use .<name> (a field that goes away or gets another name)."""
    if not names:
        return []
    alt = "|".join(map(re.escape, names))
    pattern = re.compile(rf"\.({alt})\b|[\"']({alt})[\"']|[(,]\s*({alt})\s*=(?!=)")   # .x, "x", f(x=...)
    out = []
    for path in sorted(project.root.rglob("*.py")):
        if any(p.startswith(".") or p in ("__pycache__", "node_modules", "logs", "asl_testing", "build")
               for p in path.relative_to(project.root).parts):
            continue
        if path == skip:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for i, line in enumerate(lines, 1):
            if pattern.search(line) and "_fields_" not in line and not re.match(r"\s*\(\s*[\"']\w+[\"']\s*,", line):
                out.append({"file": path.relative_to(project.root).as_posix(), "line": i, "text": line.strip()[:160]})
                if len(out) >= 60:
                    return out
    return out


def _diff(rel: str, old: str, new: str) -> str:
    return "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{rel}", f"b/{rel}"))


def plan_edit(project, rel: str, cls: str, fields, doc: str | None = None) -> dict:
    path = _file(project, rel)
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = _class(tree, cls)
    assign, reason = _fields_node(node)
    if reason:
        raise MessageEditError(f"{cls} is edited in code ({reason})")
    old_names = [getattr(e.elts[0], "value", "") for e in assign.value.elts]
    clean, need = _check_fields(fields, set(_names(tree)) | {"ctypes"})
    lines = text.splitlines(keepends=True)
    start = sum(len(x) for x in lines[:assign.lineno - 1]) + assign.col_offset
    end = sum(len(x) for x in lines[:assign.end_lineno - 1]) + assign.end_col_offset
    new_text = text[:start] + _fields_text(clean, " " * assign.col_offset) + text[end:]
    if doc is not None and doc.strip() != (ast.get_docstring(node) or ""):
        new_text = _set_doc(new_text, cls, doc.strip())
    new_text = add_imports(new_text, need)
    ast.parse(new_text)
    gone = [n for n in old_names if n not in {n for n, _ in clean}]
    return {"file": rel, "class": cls, "text": new_text, "sha": _sha(text), "diff": _diff(rel, text, new_text),
            "removed": gone, "uses": _uses(project, gone, path)}


def _set_doc(text: str, cls: str, doc: str) -> str:
    node = _class(ast.parse(text), cls)
    lines = text.splitlines(keepends=True)
    quoted = '"""' + doc.replace('"""', "'''") + '"""'
    first = node.body[0]
    indent = " " * first.col_offset
    if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) and isinstance(first.value.value, str):
        a = sum(len(x) for x in lines[:first.lineno - 1]) + first.col_offset
        b = sum(len(x) for x in lines[:first.end_lineno - 1]) + first.end_col_offset
        return text[:a] + quoted + text[b:]
    a = sum(len(x) for x in lines[:first.lineno - 1])
    return text[:a] + indent + quoted + "\n" + text[a:]


def plan_add(project, rel: str, cls: str, base: str, fields, doc: str = "", obj: dict | None = None) -> dict:
    """A new class at the end of a message module; with obj {file, name, args} also `name = cls(args)`."""
    path = _file(project, rel)
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    cls, base = str(cls).strip(), str(base).strip()
    if not cls.isidentifier() or keyword.iskeyword(cls):
        raise MessageEditError("class: a Python name (status_msg)")
    known = set(_names(tree))
    if cls in known:
        raise MessageEditError(f"{cls} is in the module already")
    if base not in known:
        raise MessageEditError(f"base {base!r}: a family imported in the module (Family1)")
    clean, need = _check_fields(fields, known | {"ctypes"})
    quoted = ('    """' + doc.strip().replace('"""', "'''") + '"""\n') if doc.strip() else ""
    block = f"\n\nclass {cls}({base}):\n{quoted}    {_fields_text(clean, '    ')}\n"
    new_text = add_imports(text.rstrip("\n") + "\n" + block, need)
    ast.parse(new_text)
    out = {"file": rel, "class": cls, "text": new_text, "sha": _sha(text), "diff": _diff(rel, text, new_text),
           "removed": [], "uses": []}
    if obj and str(obj.get("name") or "").strip():
        ofile = _file(project, str(obj.get("file") or ""))
        name, args = str(obj["name"]).strip(), str(obj.get("args") or "").strip()
        if not name.isidentifier() or keyword.iskeyword(name):
            raise MessageEditError("object: a Python name (status)")
        try:
            ast.parse(f"f({args})", mode="eval")
        except SyntaxError:
            raise MessageEditError(f"object arguments {args!r}: not valid (SRC, DEST, 0x50)") from None
        otext = new_text if ofile == path else ofile.read_text(encoding="utf-8")
        have = set(_names(ast.parse(otext))) | {cls, "Direction"} | set(dir(builtins))
        unknown = sorted({n.id for n in ast.walk(ast.parse(f"f({args})", mode="eval")) if isinstance(n, ast.Name)} - have - {"f"})
        if unknown:
            raise MessageEditError(f"object arguments: {', '.join(unknown)} not defined in {obj['file']} (write the values)")
        if name in _names(ast.parse(otext)):
            raise MessageEditError(f"{name} is in {obj['file']} already")
        module = ".".join(path.relative_to(project.root).with_suffix("").parts)
        module = module[:-len(".__init__")] if module.endswith(".__init__") else module
        line = f"{name} = {cls}({args})\n"
        last = (ast.parse(otext).body or [None])[-1]
        onew = otext.rstrip("\n") + ("\n" if isinstance(last, ast.Assign) else "\n\n\n") + line
        if ofile != path:
            onew = add_imports(onew, [(module, cls)])
        ast.parse(onew)
        if ofile == path:
            out.update(text=onew, diff=_diff(rel, text, onew))
        else:
            orel = ofile.relative_to(project.root).as_posix()
            out["object"] = {"file": orel, "text": onew, "sha": _sha(otext), "diff": _diff(orel, otext, onew)}
    return out


def apply(project, planned: dict, sha: str, backup_dir: Path, object_sha: str = "") -> dict:
    files = [(planned["file"], planned["text"], sha)]
    if planned.get("object"):
        files.append((planned["object"]["file"], planned["object"]["text"], object_sha))
    for rel, _, want in files:
        if _sha(_file(project, rel).read_text(encoding="utf-8")) != want:
            raise MessageEditError(f"{rel} changed since the preview: look again")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for rel, new_text, _ in files:
        path = _file(project, rel)
        shutil.copy2(path, backup_dir / f"{stamp}_{path.name}")
        path.write_text(new_text, encoding="utf-8")
    return {"written": [f[0] for f in files], "diff": planned["diff"] + (planned.get("object") or {}).get("diff", ""),
            "uses": planned.get("uses", []), "removed": planned.get("removed", [])}


__all__ = ["CTYPES", "MessageEditError", "apply", "plan_add", "plan_edit", "read"]
