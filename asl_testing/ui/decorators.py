"""Reads and rewrites the decorators of a test or a suite (test class): @spec, @precondition, @after_event, @rules.

Only the lines of these decorators change; the rest of the file (other decorators, the test body, comments) stays as
it is. The source is parsed with ast, nothing is imported or run. A plan answers the new text and a unified diff; the
page shows the diff and writes after the user confirms (with the file's sha256, so a file changed meanwhile is not
overwritten). The old file is copied to <logs>/.source-backup/ first.
"""

__author__ = "İsmail Baysal"

import ast
import difflib
import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Optional

MANAGED = ("spec", "precondition", "after_event", "rules")
SPEC_ORDER = ("id", "requirements", "description", "type", "priority")


class SourceError(ValueError):
    pass


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dec_name(dec: ast.expr) -> str:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return ""


def _find(tree: ast.Module, cls: str, func: str):
    body, node = tree.body, None
    if cls:
        node = next((n for n in body if isinstance(n, ast.ClassDef) and n.name == cls), None)
        if node is None:
            raise SourceError(f"no class {cls!r} in the file")
        body = node.body
    if func:
        node = next((n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func), None)
        if node is None:
            raise SourceError(f"no test {func!r} in {'class ' + cls if cls else 'the file'}")
    if node is None:
        raise SourceError("a class or a test is needed")
    return node


def _resolve(project, path: str) -> Path:
    file = (project.root / path).resolve()
    root = project.root.resolve()
    if root not in file.parents or file.suffix != ".py" or not file.is_file():
        raise SourceError(f"{path}: not a Python file of the project")
    return file


def read(project, path: str, cls: str = "", func: str = "") -> dict:
    """The managed decorators of a test or class as values the page can edit."""
    file = _resolve(project, path)
    text = file.read_text(encoding="utf-8")
    node = _find(ast.parse(text), cls, func)
    out = {"path": path, "class": cls, "func": func, "sha": _sha(text), "line": node.lineno, "spec": None,
           "precondition": "", "after_event": "", "rules": [], "fixed": [], "other": []}
    for dec in node.decorator_list:
        name = _dec_name(dec)
        if name not in MANAGED:
            out["other"].append(ast.get_source_segment(text, dec))
            continue
        call = dec if isinstance(dec, ast.Call) else None
        if name == "spec":
            fields = {}
            for kw in (call.keywords if call else []):
                try:
                    fields[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    out["fixed"].append(name)        # not a literal: the page shows it, does not edit it
                    fields[kw.arg] = ast.get_source_segment(text, kw.value)
            out["spec"] = {**(out["spec"] or {}), **fields}
        elif name in ("precondition", "after_event"):
            try:
                out[name] = ast.literal_eval(call.args[0]) if call and call.args else ""
            except ValueError:
                out["fixed"].append(name)
                out[name] = ast.get_source_segment(text, call.args[0])
        else:
            out["rules"] += [ast.get_source_segment(text, a) for a in (call.args if call else [])]
    return out


# ------------------------------------------------------------------------ writing

def _literal(value) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_literal(v) for v in value) + "]"
    if isinstance(value, bool) or value is None or isinstance(value, (int, float)):
        return repr(value)
    raise SourceError(f"value {value!r}: text, number, true/false or a list of them")


def _spec_text(fields: dict) -> str:
    keys = [k for k in SPEC_ORDER if k in fields] + sorted(k for k in fields if k not in SPEC_ORDER)
    parts = []
    for k in keys:
        if not str(k).isidentifier():
            raise SourceError(f"@spec field {k!r} is not a name")
        v = fields[k]
        if v in ("", None, []):
            continue
        if k == "requirements" and isinstance(v, str):
            v = [r.strip() for r in v.replace(";", ",").split(",") if r.strip()]
        parts.append(f"{k}={_literal(v)}")
    return f"@spec({', '.join(parts)})" if parts else ""


def _block(changes: dict, current: dict) -> dict:
    """{decorator name: source text or ""} for the managed decorators after the changes."""
    want = {name: current.get(name) for name in MANAGED}
    want.update({k: v for k, v in changes.items() if k in MANAGED})
    out = {}
    out["spec"] = _spec_text(want["spec"]) if want["spec"] else ""
    for name in ("precondition", "after_event"):
        value = (want[name] or "").strip()
        if value and not value.replace("_", "").replace(".", "").isalnum():
            raise SourceError(f"@{name}: {value!r} is not a name")
        out[name] = f"@{name}({_literal(value)})" if value else ""
    exprs = [e.strip() for e in (want["rules"] or []) if e and e.strip()]
    for e in exprs:
        try:
            ast.parse(e, mode="eval")
        except SyntaxError:
            raise SourceError(f"@rules: {e!r} is not a Python expression") from None
    out["rules"] = f"@rules({', '.join(exprs)})" if exprs else ""
    return out


def _module_names(tree: ast.Module) -> set:
    names = set()
    for n in tree.body:
        if isinstance(n, ast.ImportFrom):
            names |= {a.asname or a.name for a in n.names}
        elif isinstance(n, ast.Import):
            names |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            names.add(n.name)
        elif isinstance(n, ast.Assign):
            names |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return names


def plan(project, path: str, cls: str, func: str, changes: dict) -> dict:
    """The new text after the changes, and a unified diff."""
    file = _resolve(project, path)
    text = file.read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = _find(tree, cls, func)
    current = read(project, path, cls, func)
    for name in current["fixed"]:
        if name in changes:
            raise SourceError(f"@{name} is written with code, not plain values: edit it in the editor")
    if "after_event" in changes and changes["after_event"] and not isinstance(node, ast.ClassDef):
        raise SourceError("@after_event goes on a test class (it happens once for the class)")
    block = _block(changes, current)
    lines = text.splitlines(keepends=True)
    indent = " " * node.col_offset
    managed = [d for d in node.decorator_list if _dec_name(d) in MANAGED]
    comments = {}
    for dec in managed:                                 # a trailing comment stays with its decorator
        tail = lines[dec.end_lineno - 1][dec.end_col_offset:].strip()
        if tail.startswith("#"):
            comments[_dec_name(dec)] = tail
        first = lines[dec.lineno - 1][:dec.col_offset - 1].strip()
        if first or (tail and not tail.startswith("#")):
            raise SourceError(f"@{_dec_name(dec)} shares its line with other code: edit it in the editor")
    new_lines = []
    for name in MANAGED:
        if block[name]:
            comment = f"  {comments[name]}" if name in comments else ""
            new_lines.append(f"{indent}{block[name]}{comment}\n")
    at = (managed[0].lineno if managed else (node.decorator_list[0].lineno if node.decorator_list else node.lineno)) - 1
    drop = set()
    for dec in managed:
        drop |= set(range(dec.lineno - 1, dec.end_lineno))
    out = []
    for i, line in enumerate(lines):
        if i == at:
            out += new_lines
        if i not in drop:
            out.append(line)
    new_text = "".join(out)
    have = _module_names(tree)
    needed = [n for n in MANAGED if block[n] and n not in have]
    if needed:
        new_text = _add_import(new_text, needed)
    ast.parse(new_text)                                 # never write a file that does not parse
    import builtins
    known = _module_names(ast.parse(new_text)) | set(dir(builtins))
    warnings = []
    for e in (changes.get("rules") or []):
        if e and e.strip():
            for n in ast.walk(ast.parse(e.strip(), mode="eval")):
                if isinstance(n, ast.Name) and n.id not in known and n.id not in warnings:
                    warnings.append(n.id)
    diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                        f"a/{path}", f"b/{path}"))
    return {"path": path, "sha": _sha(text), "diff": diff, "text": new_text, "changed": new_text != text,
            "unknown_names": warnings}


def _add_import(text: str, names: list) -> str:
    """from asl_testing import ... after the last import of the module (or its docstring)."""
    tree = ast.parse(text)
    imports = [n.end_lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    line = f"from asl_testing import {', '.join(names)}\n"
    if imports:
        at = max(imports)
    else:
        first = tree.body[0] if tree.body else None
        doc = isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
        at = first.end_lineno if doc else 0
        line = ("\n" if doc else "") + line
    lines = text.splitlines(keepends=True)
    lines.insert(at, line)
    return "".join(lines)


def apply(project, path: str, cls: str, func: str, changes: dict, sha: str, backup_dir: Path) -> dict:
    """Writes the plan if the file is still the one the page read (sha)."""
    result = plan(project, path, cls, func, changes)
    if sha and result["sha"] != sha:
        raise SourceError("the file changed since it was read: read it again")
    if not result["changed"]:
        return {**result, "written": False}
    file = _resolve(project, path)
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{file.stem}.{time.strftime('%Y%m%d-%H%M%S')}.py"
    shutil.copy2(file, backup)
    file.write_text(result["text"], encoding="utf-8", newline="")
    return {"path": path, "diff": result["diff"], "written": True, "backup": str(backup), "sha": _sha(result["text"])}
