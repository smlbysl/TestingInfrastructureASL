"""Adds a rule from the interface (Rules → Kural ekle): to the project's common rules ([tool.asl] rules), to a suite
(@rules of a test class) or to one test (@rules of the test).

The rule is written as code, the way it would be written by hand (`Range(status, "mode", 0, 3, severity="fail")`),
so the source stays the one place the rules are defined. A plan answers the new text and a unified diff; the page
shows the diff and writes after the user confirms (with the file's sha256). The old file is copied to
<logs>/.source-backup/ first. Nothing is imported: the source is parsed with ast.

Common rules: the function named by [tool.asl] rules must end with `return [ ... ]` (a list written out); the rule
goes at the end of that list. A function built another way is left to the editor (SourceError says so).
"""

__author__ = "İsmail Baysal"

import ast
import difflib
import re
import shutil
import time
from pathlib import Path

from asl_testing.ui import decorators
from asl_testing.ui.decorators import SourceError, _module_names, _resolve, _sha

KINDS = ("Range", "InList", "Counter", "Periodic", "NotReceived", "ReceivedWithin")
SEVERITIES = ("fail", "error", "warn")
_NAME = re.compile(r"^[A-Za-z_]\w*$")
_DOTTED = re.compile(r"^[A-Za-z_][\w.]*$")


def _num(value, what: str):
    text = str(value).strip()
    try:
        number = float(text) if any(c in text for c in ".eE") else int(text, 0)
    except ValueError:
        raise SourceError(f"{what}: a number expected, not {value!r}") from None
    return repr(number)


def expression(spec: dict) -> tuple[str, list]:
    """(the rule as Python code, [(module, name)] it needs imported) of a rule from the form.

    spec: kind, message {cls, module} (a message class of the project) or signal ("status", a variant signal),
    field, low, high, values, step, wrap, period, tolerance, seconds, name, severity.
    """
    kind = str(spec.get("kind") or "")
    if kind not in KINDS:
        raise SourceError(f"kind: one of {', '.join(KINDS)} (a @rule function is written in code)")
    imports = [("asl_testing", kind)]
    message = spec.get("message") or {}
    signal = str(spec.get("signal") or "").strip()
    if message.get("cls"):
        cls, module = str(message["cls"]), str(message.get("module") or "")
        if not _NAME.match(cls) or not _DOTTED.match(module):
            raise SourceError(f"message: {module}:{cls} is not a class of a module")
        target = cls
        imports.append((module, cls))
    elif signal:
        if not re.match(r"^[A-Za-z_]\w*$", signal):
            raise SourceError("signal: the name of a signal group, such as status")
        target = repr(signal)
    else:
        raise SourceError("message: pick the message the rule checks")
    args = [target]
    field = str(spec.get("field") or "").strip()
    if kind in ("Range", "InList", "Counter"):
        if not _NAME.match(field):
            raise SourceError("field: the name of a field of the message")
        args.append(repr(field))
    if kind == "Range":
        args += [_num(spec.get("low"), "low"), _num(spec.get("high"), "high")]
    elif kind == "InList":
        values = [v for v in re.split(r"[,\s]+", str(spec.get("values") or "")) if v]
        if not values:
            raise SourceError("values: the allowed values, comma separated")
        args.append("[" + ", ".join(_num(v, "values") for v in values) + "]")
    elif kind == "Counter":
        if str(spec.get("step") or "").strip():
            args.append(f"step={_num(spec['step'], 'step')}")
        if str(spec.get("wrap") or "").strip():
            args.append(f"wrap={_num(spec['wrap'], 'wrap')}")
    elif kind == "Periodic":
        args.append(_num(spec.get("period"), "period"))
        if str(spec.get("tolerance") or "").strip():
            args.append(f"tolerance={_num(spec['tolerance'], 'tolerance')}")
    elif kind == "ReceivedWithin":
        args.append(_num(spec.get("seconds"), "seconds"))
    name = str(spec.get("name") or "").strip()
    if name:
        if not re.match(r"^[\w./-]+$", name):
            raise SourceError("name: letters, digits, _ . / -")
        args.append(f"name={name!r}")
    severity = str(spec.get("severity") or "").strip()
    if severity:
        if severity not in SEVERITIES:
            raise SourceError(f"severity: one of {', '.join(SEVERITIES)}")
        args.append(f"severity={severity!r}")
    expr = f"{kind}({', '.join(args)})"
    ast.parse(expr, mode="eval")
    return expr, imports


def add_imports(text: str, imports: list) -> str:
    """`from module import name` for the names the module does not have yet (after its last import)."""
    have = _module_names(ast.parse(text))
    wanted: dict = {}
    for module, name in imports:
        if name not in have:
            wanted.setdefault(module, [])
            if name not in wanted[module]:
                wanted[module].append(name)
    if not wanted:
        return text
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    added = "".join(f"from {m} import {', '.join(n)}\n" for m, n in wanted.items())
    imported = [n.end_lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    if imported:
        at = max(imported)
    else:
        first = tree.body[0] if tree.body else None
        doc = isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
        at = first.end_lineno if doc else 0
        added = ("\n" if doc else "") + added
    lines.insert(at, added)
    return "".join(lines)


def _common_file(project) -> tuple[Path, str, str]:
    spec = str((project.settings or {}).get("rules") or "")
    module, _, func = spec.partition(":")
    if not module or not func:
        raise SourceError('[tool.asl] rules is not set: the project has no common rules function '
                          '(rules = "lib.project.rules:project_rules")')
    path = project.root / Path(*module.split(".")).with_suffix(".py")
    if not path.is_file():
        raise SourceError(f"[tool.asl] rules = {spec!r}: {path.relative_to(project.root)} is not there")
    return path, func, spec


def _add_to_common(text: str, func: str, expr: str) -> str:
    tree = ast.parse(text)
    node = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == func), None)
    if node is None:
        raise SourceError(f"there is no function {func}() in the rules file")
    last = node.body[-1]
    if not (isinstance(last, ast.Return) and isinstance(last.value, ast.List)):
        raise SourceError(f"{func}() does not end with return [ ... ]: add the rule to it in the editor")
    lst = last.value
    lines = text.splitlines(keepends=True)
    if not lst.elts:                                    # return []
        row = lines[lst.lineno - 1]
        lines[lst.lineno - 1] = row[:lst.col_offset] + f"[{expr}]" + row[lst.end_col_offset:]
    elif lst.lineno == lst.end_lineno:                  # return [a, b]
        row = lines[lst.end_lineno - 1]
        at = lst.end_col_offset - 1
        lines[lst.end_lineno - 1] = row[:at].rstrip().rstrip(",") + f", {expr}" + row[at:]
    else:                                               # a list over several lines: a line of its own
        tail = lst.elts[-1]
        indent = " " * tail.col_offset
        row = lines[tail.end_lineno - 1]
        after = row[tail.end_col_offset:]
        if not after.lstrip().startswith(","):
            row = row[:tail.end_col_offset] + "," + after
        lines[tail.end_lineno - 1] = row
        lines.insert(tail.end_lineno, f"{indent}{expr},\n")
    return "".join(lines)


def plan(project, target: str, rule: dict, path: str = "", cls: str = "", func: str = "") -> dict:
    """The new text with the rule added, and a unified diff. target: common | suite | test."""
    expr, imports = expression(rule)
    if target == "common":
        file, function, _ = _common_file(project)
        text = file.read_text(encoding="utf-8")
        new_text = add_imports(_add_to_common(text, function, expr), imports)
        rel = file.relative_to(project.root).as_posix()
    elif target in ("suite", "test"):
        if target == "suite":
            func = ""
        if not path or (target == "test" and not func) or (target == "suite" and not cls):
            raise SourceError("pick the test (or the suite) the rule is for")
        current = decorators.read(project, path, cls, func)
        if "rules" in current.get("fixed", []):
            raise SourceError("its @rules is written with code: add the rule in the editor")
        planned = decorators.plan(project, path, cls, func, {"rules": [*current["rules"], expr]})
        file = _resolve(project, path)
        text = file.read_text(encoding="utf-8")
        new_text = add_imports(planned["text"], imports)
        rel = path
    else:
        raise SourceError("target: common, suite or test")
    ast.parse(new_text)                                 # never write a file that does not parse
    diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                        f"a/{rel}", f"b/{rel}"))
    return {"path": rel, "file": str(file), "sha": _sha(text), "diff": diff, "text": new_text, "expr": expr,
            "changed": new_text != text}


def apply(project, target: str, rule: dict, sha: str, backup_dir: Path, path: str = "", cls: str = "",
          func: str = "") -> dict:
    """Writes the plan if the file is still the one the page read (sha)."""
    result = plan(project, target, rule, path, cls, func)
    if sha and result["sha"] != sha:
        raise SourceError("the file changed since it was read: look at the diff again")
    file = Path(result["file"])
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{file.stem}.{time.strftime('%Y%m%d-%H%M%S')}.py"
    shutil.copy2(file, backup)
    file.write_text(result["text"], encoding="utf-8", newline="")
    return {"path": result["path"], "diff": result["diff"], "expr": result["expr"], "written": True,
            "backup": str(backup)}
