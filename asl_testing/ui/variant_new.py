"""A new variant from the page (Bench → İstasyon → Variant → Yeni variant): an empty template, no logic.

Two kinds:
  base   "C": Variant(base="A", values={})                  like A; only what is written differs
  own    "C": Variant(signals="<pkg>.variant_c:SignalsC", values={})  + <pkg>/variant_c/__init__.py (SignalsC, an
         empty build() listing the common names) and <pkg>/variant_c/messages.py (only a docstring)

The row goes at the end of the VARIANTS table of [tool.asl] variants ("module:VARIANTS"). A project without one gets
<header package>/variants.py and the [tool.asl] line. The new package goes beside the packages of the variants that are
there (icd/variant_a → icd/variant_c), else beside the header. Files that are there are never overwritten; the table
file is copied to <logs>/.source-backup/ before it is written. Nothing is imported: the files are read as text.
"""

from __future__ import annotations

import ast
import difflib
import re
import shutil
import time
from pathlib import Path

from asl_testing.ui.adapter_new import AdapterSkeletonError, _package

NAME = re.compile(r"[A-Za-z0-9_]+")


class VariantError(AdapterSkeletonError):
    pass


def _module_file(root: Path, module: str) -> Path:
    base = root.joinpath(*module.split("."))
    return base / "__init__.py" if base.is_dir() else base.with_suffix(".py")


def _table_end(text: str, var: str) -> int:
    """Offset of the closing brace of `<var> = {...}` (parsed with ast, so braces in strings do not count)."""
    tree = ast.parse(text)
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(t, ast.Name) and t.id == var for t in targets) and isinstance(node.value, ast.Dict):
            lines = text.splitlines(keepends=True)
            return sum(len(x) for x in lines[:node.value.end_lineno - 1]) + node.value.end_col_offset - 1
    raise VariantError(f"{var} = {{...}} not found in the variants file")


def _common(root: Path, init_text: str, cls_line: re.Match | None) -> tuple[str, list[str]]:
    """(the import line of the common Signals class, its group names) from an existing variant's __init__.py."""
    if not cls_line:
        return "from asl_testing import Signals", []
    base = cls_line.group(1)
    imp = next((ln for ln in init_text.splitlines() if re.match(rf"from\s+[\w.]+\s+import\s+.*\b{base}\b", ln)), "")
    names: list[str] = []
    mod = re.match(r"from\s+([\w.]+)\s+import", imp)
    if mod:
        path = _module_file(root, mod.group(1))
        if path.is_file():
            body = re.search(rf"(?ms)^class\s+{base}\b[^\n]*:\n(.*?)(?=^\S|\Z)", path.read_text(encoding="utf-8"))
            if body:
                names = re.findall(r"(?m)^\s+(\w+)\s*:\s*\w", body.group(1))
    return (f"from {mod.group(1)} import {base}" if mod else "from asl_testing import Signals"), names


def _first_values(text: str, var: str) -> tuple[str, str]:
    """(the values={...} source of the first variant that has its own (every variant needs the same names), its name)."""
    for node in ast.parse(text).body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if any(isinstance(t, ast.Name) and t.id == var for t in targets) and isinstance(node.value, ast.Dict):
            for key, value in zip(node.value.keys, node.value.values):
                if isinstance(value, ast.Call) and not any(k.arg == "base" for k in value.keywords):
                    for k in value.keywords:
                        if k.arg == "values":
                            return ast.get_source_segment(text, k.value) or "{}", getattr(key, "value", "")
    return "{}", ""


def plan(project, name: str, kind: str = "own", base: str = "") -> dict:
    name, kind, base = str(name).strip(), str(kind or "own"), str(base or "").strip()
    if not NAME.fullmatch(name):
        raise VariantError("name: letters, digits and _ (A, B, MK2)")
    if kind not in ("own", "base"):
        raise VariantError('kind: "own" (its own messages) or "base" (like another variant)')
    root = project.root
    spec = str(project.settings.get("variants") or "")
    files: dict[str, str] = {}
    pyproject_line = ""
    if spec:
        module, _, var = spec.partition(":")
        table = _module_file(root, module)
        if not table.is_file():
            raise VariantError(f"[tool.asl] variants = {spec!r}: {table.relative_to(root)} not found")
        text = table.read_text(encoding="utf-8")
        var = var or "VARIANTS"
    else:
        package, folder = _package(project)
        module, var = ".".join([*(package.split(".") if package else []), "variants"]), "VARIANTS"
        table = folder / "variants.py"
        if table.exists():
            raise VariantError(f"{table.relative_to(root)} is there but [tool.asl] variants is not set: add the line")
        text = ('"""The variants of the device: every difference between them is here. A station picks one: '
                f'variant = "{name}"."""\n\nfrom asl_testing import Variant\n\n{var} = {{\n}}\n')
        pyproject_line = f'variants = "{module}:{var}"'
    if re.search(rf"""(?m)^\s*["']{re.escape(name)}["']\s*:""", text):
        raise VariantError(f"variant {name} is in the table already")
    present = re.findall(r"""(?m)^\s*["'](\w+)["']\s*:\s*Variant\(""", text)
    if kind == "base":
        if base not in present:
            raise VariantError(f"base: one of {', '.join(present) or '(no variant yet)'}")
        row = f'    "{name}": Variant(base="{base}", values={{}}),            # like {base}; write only what differs\n'
    else:
        low = name.lower()
        sig = re.search(r"""signals\s*=\s*["']([\w.]+)\.variant_\w+:\w+["']""", text)
        pkg = sig.group(1) if sig else module.rpartition(".")[0]
        folder = root.joinpath(*pkg.split(".")) / f"variant_{low}"
        if folder.exists():
            raise VariantError(f"{folder.relative_to(root)} is there already")
        sample = next(iter(sorted(folder.parent.glob("variant_*/__init__.py"))), None)
        sample_text = sample.read_text(encoding="utf-8") if sample else ""
        common, names = _common(root, sample_text, re.search(r"(?m)^class\s+\w+\((\w+)\)\s*:", sample_text))
        base_cls = common.rsplit(" ", 1)[-1]
        header = (project.settings.get("projects") or [""])[0]
        hmod, _, hcls = str(header).partition(":")
        build = "\n".join(f"        self.{n} = None                # {n}(<message of {name}>(...)), None: {name} has none"
                          for n in names) or "        pass                            # self.status = Status(status_x(...))"
        files[f"{folder.relative_to(root).as_posix()}/__init__.py"] = (
            f'"""Variant {name}: its messages under the common names."""\n\n{common}\n'
            f"# from {pkg}.variant_{low}.messages import ...\n\n\n"
            f"class Signals{name}({base_cls}):\n    def build(self):\n{build}\n")
        files[f"{folder.relative_to(root).as_posix()}/messages.py"] = (
            f'"""Message definitions (ICD) of variant {name}."""\n\n'
            + (f"from {hmod} import {hcls}            # the header; a message: class status_{low}({hcls}): _fields_ = [...]\n"
               if hcls else ""))
        values, source = _first_values(text, var)
        row = (f'    "{name}": Variant(signals="{pkg}.variant_{low}:Signals{name}",\n'
               f'                 values={values}),' + (f"            # copied from {source}: write {name}'s own" if source else "")
               + "\n")
    end = _table_end(text, var)
    line_start = text.rfind("\n", 0, end) + 1
    if text[line_start:end].strip():                        # `... }` on one line: break it
        new_text = text[:end].rstrip() + ("," if not text[:end].rstrip().endswith((",", "{")) else "") + "\n" + row + text[end:]
    else:
        new_text = text[:line_start] + row + text[line_start:]
    ast.parse(new_text)
    rel = table.relative_to(root).as_posix()
    diff = "".join(difflib.unified_diff(text.splitlines(keepends=True) if spec else [], new_text.splitlines(keepends=True),
                                        f"a/{rel}", f"b/{rel}"))
    return {"name": name, "kind": kind, "table": rel, "table_text": new_text, "new_table": not spec,
            "files": files, "pyproject": pyproject_line, "diff": diff,
            "station": f'variant = "{name}"'}


def apply(project, name: str, kind: str = "own", base: str = "", backup_dir: Path | None = None) -> dict:
    done = plan(project, name, kind, base)
    root = project.root
    table = root / done["table"]
    if table.exists() and backup_dir:
        backup_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(table, backup_dir / f"{time.strftime('%Y%m%d-%H%M%S')}_{table.name}")
    for rel, body in done["files"].items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text(done["table_text"], encoding="utf-8")
    if done["pyproject"]:
        _add_tool_line(root / "pyproject.toml", done["pyproject"])
    done["written"] = [done["table"], *done["files"]]
    return done


def _add_tool_line(py: Path, line: str) -> None:
    if not py.is_file():
        raise VariantError("pyproject.toml not found")
    text = py.read_text(encoding="utf-8")
    head = re.search(r"(?m)^\[tool\.asl\][ \t]*\n", text)
    if not head:
        raise VariantError("pyproject.toml has no [tool.asl]: link the project first (Dosya → Aç)")
    shutil.copy2(py, py.with_suffix(".toml.bak"))
    py.write_text(text[:head.end()] + line + "\n" + text[head.end():], encoding="utf-8")


__all__ = ["VariantError", "apply", "plan"]
