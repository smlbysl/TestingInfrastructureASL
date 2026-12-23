"""Editing station files from the interface (asl_testing/bench/station.py format).

- read(): the file as it is written, and its text.
- save(): the new content is written into the existing file with tomlkit, so comments and the order of the
  lines stay; it is checked first (asl_testing.ui.validate in a separate process: what a Bench does when it is made,
  nothing opened), and not written if the check finds a problem (unless force).
- create(): a new station file, empty or a copy of another one (text copy: comments come too).
- set_default(): [tool.asl] station of pyproject.toml (the station the interface selects first).
- schema(): what the editor offers: the vias with their line settings and section settings, power types.

Project code is never imported here: the check runs in a separate process.
"""

from __future__ import annotations

import inspect
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Optional

from asl_testing.ui.project import StationError, read_toml

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
SECTIONS = ("interfaces", "power", "nodes", "dut")         # the rest of the tables: one per via
TEMPLATE = """# {name}: station file (asl-ui).
#   Bench("stations/{name}.toml", MyChannels, [ProjectBase])
# Every line: name of the channel = {{ via = what carries it, settings of that line }}.

[interfaces]
"""


def _tomlkit():
    try:
        import tomlkit
    except ImportError:
        raise StationError("editing station files needs tomlkit (pip install tomlkit, or asl-testing[ui])") from None
    return tomlkit


# ---------------------------------------------------------------- reading

def normalized(data: dict) -> dict:
    return json.loads(json.dumps(data, default=str))         # dates and such as text


def path_of(folder: Path, name: str) -> Path:
    if not NAME.match(name):
        raise ValueError(f"bad station name {name!r} (letters, digits, _ . -)")
    return folder / f"{name}.toml"


def read(folder: Path, name: str) -> dict:
    path = path_of(folder, name)
    if not path.is_file():
        raise FileNotFoundError(f"no station file {path}")
    text = path.read_text(encoding="utf-8")
    return {"name": name, "path": str(path), "exists": True, "data": normalized(read_toml(path)), "text": text}


# ---------------------------------------------------------------- writing into the document

def _plain(item):
    return item.unwrap() if hasattr(item, "unwrap") else item


def _is_table(item) -> bool:
    from tomlkit.items import InlineTable, Table
    return isinstance(item, (Table, InlineTable))


def _new_value(value, inline: bool):
    """A new value for the document: tables as inline tables where wanted."""
    tk = _tomlkit()
    if isinstance(value, dict):
        table = tk.inline_table() if inline else tk.table()
        for k, v in value.items():
            table[k] = _new_value(v, True if inline else isinstance(v, dict) and k in ("config",))
        return table
    return value


def _sync(container, new: dict, inline_children: bool) -> None:
    """Makes the container equal to new, keeping comments and order of what does not change."""
    for key in [k for k in list(container.keys()) if k not in new]:
        del container[key]
    for key, value in new.items():
        if key in container:
            old = container[key]
            if isinstance(value, dict) and _is_table(old):
                _sync(old, value, True)
            elif _plain(old) != value:
                container[key] = _new_value(value, True)
        else:
            container[key] = _new_value(value, inline_children or not isinstance(value, dict))


def _sync_interfaces(doc, lines: dict) -> None:
    tk = _tomlkit()
    if "interfaces" not in doc:
        doc["interfaces"] = tk.table()
    table = doc["interfaces"]
    where = {}                                              # "rs422.p1" -> (container, key)
    for name in list(table.keys()):
        value = table[name]
        plain = _plain(value)
        if isinstance(plain, dict) and "via" not in plain and plain and all(isinstance(v, dict) for v in plain.values()):
            for port in list(value.keys()):
                where[f"{name}.{port}"] = (value, port)
        else:
            where[str(name)] = (table, name)
    for full, (container, key) in where.items():
        if full not in lines:
            del container[key]
    for full, settings in lines.items():
        if full in where:
            container, key = where[full]
            old = container[key]
            if _is_table(old):
                _sync(old, settings, True)
            else:
                container[key] = _new_value(settings, True)
        else:
            table[full] = _new_value(settings, True)


def render(path: Optional[Path], data: dict, header: str = "") -> str:
    """Text of the file with data, written into the existing text of path (comments stay)."""
    tk = _tomlkit()
    text = path.read_text(encoding="utf-8") if path is not None and path.is_file() else header
    doc = tk.parse(text)
    data = dict(data)
    lines = data.pop("interfaces", None)
    top = {k: v for k, v in data.items()}
    # keys of the document other than interfaces
    for key in [k for k in list(doc.keys()) if k != "interfaces" and k not in top]:
        del doc[key]
    for key, value in top.items():
        if key in doc and isinstance(value, dict) and _is_table(doc[key]):
            _sync(doc[key], value, False)
        elif key not in doc or _plain(doc[key]) != value:
            doc[key] = _new_value(value, False)
    if lines is not None:
        _sync_interfaces(doc, lines)
    elif "interfaces" in doc:
        del doc["interfaces"]
    return tk.dumps(doc)


# ---------------------------------------------------------------- save / create

def check_data(data: dict) -> list[str]:
    """Problems that need no project code: every line a table with via, sections are tables."""
    problems = []
    lines = data.get("interfaces")
    if not isinstance(lines, dict) or not lines:
        problems.append("a station needs [interfaces] with one line per channel")
    else:
        for key, line in lines.items():
            if not isinstance(line, dict) or not isinstance(line.get("via"), str) or not line.get("via"):
                problems.append(f"{key}: via is missing")
    for key, value in data.items():
        if key == "variant" and isinstance(value, str) and value:
            continue
        if key not in SECTIONS and not isinstance(value, dict):
            problems.append(f"{key!r}: only variant, [interfaces], [power], [nodes], [dut] and one section per via")
    return problems


def save(project, name: str, data: dict, force: bool = False, dry_run: bool = False, **_ignored) -> dict:
    """Writes data into stations/<name>.toml. Returns {"saved", "problems", "text", "path", "backup"}."""
    path = path_of(project.stations_dir, name)
    if not path.is_file():
        raise FileNotFoundError(f"no station file {path}")
    data = normalized(data)
    text = render(path, data)
    problems = check_data(data)
    if not problems:
        problems = validate(project, name, text)["problems"]
    out = {"saved": False, "problems": problems, "text": text, "path": str(path), "backup": ""}
    if dry_run or (problems and not force):
        return out
    out["backup"] = _backup(project, path)
    _write(path, text)
    out["saved"] = True
    return out


def set_variant(project, name: str, variant: str, names: list) -> dict:
    """Writes variant = "..." into the station file. The choice is written also when the check of the station then
    finds problems (a line of the new variant is missing): they are in the answer, the rest of the desk is the user's."""
    if variant not in names:
        raise ValueError(f"no variant {variant!r} (variants: {', '.join(names) or 'none'})")
    data = {**read(project.stations_dir, name)["data"], "variant": variant}
    return save(project, name, data, force=True)


def create(project, name: str, copy_from: str = "") -> dict:
    folder = project.stations_dir
    path = path_of(folder, name)
    if path.exists():
        raise ValueError(f"station {name} exists")
    if copy_from:
        source = path_of(folder, copy_from)
        if not source.is_file():
            raise FileNotFoundError(f"no station file {source}")
        text = source.read_text(encoding="utf-8")
    else:
        text = TEMPLATE.format(name=name)
    folder.mkdir(parents=True, exist_ok=True)
    _write(path, text)
    return read(folder, name)


def import_text(project, name: str, text: str, force: bool = False) -> dict:
    """A station file brought in from elsewhere (İçe aktar): checked like a save, then written as
    stations/<name>.toml. An existing file is not overwritten. Returns {"saved", "problems", "path"}."""
    try:
        import tomllib
    except ModuleNotFoundError:                          # Python 3.10
        import tomli as tomllib
    path = path_of(project.stations_dir, name)
    if path.exists():
        raise ValueError(f"station {name} exists: choose another name")
    try:
        data = normalized(tomllib.loads(text))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"not a TOML file: {error}") from None
    problems = check_data(data)
    if not problems:
        project.stations_dir.mkdir(parents=True, exist_ok=True)
        problems = validate(project, name, text)["problems"]
    out = {"saved": False, "problems": problems, "path": str(path), "name": name}
    if problems and not force:
        return out
    project.stations_dir.mkdir(parents=True, exist_ok=True)
    _write(path, text)
    out["saved"] = True
    return out


def set_default(project, name: str) -> dict:
    tk = _tomlkit()
    if name and name not in project.station_names():
        raise FileNotFoundError(f"no station {name}")
    path = project.root / "pyproject.toml"
    doc = tk.parse(path.read_text(encoding="utf-8")) if path.is_file() else tk.document()
    tool = doc.setdefault("tool", tk.table(is_super_table=True))
    asl = tool.setdefault("asl", tk.table())
    if name:
        asl["station"] = name
    elif "station" in asl:
        del asl["station"]
    _backup(project, path)
    _write(path, tk.dumps(doc))
    return {"default_station": name}


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    os.replace(tmp, path)


def _backup(project, path: Path) -> str:
    """Copy of the file before it is overwritten: <stations>/.backup/<name>-<time>.toml (not read as a station)."""
    if not path.is_file():
        return ""
    folder = project.stations_dir / ".backup"
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{path.stem}-{time.strftime('%Y%m%d_%H%M%S')}{path.suffix}"
    shutil.copy2(path, copy)
    return str(copy)


# ---------------------------------------------------------------- the check (separate process)

def validate(project, name: str, text: Optional[str] = None, timeout: float = 120) -> dict:
    """The check of asl_testing.ui.validate in a separate process, on the file or on text (the file not changed:
    the text goes to a copy next to it, so relative paths of the file mean the same)."""
    path = path_of(project.stations_dir, name)
    if text is None:
        return _validate(project, path, timeout)
    tmp = path.with_name(f".{path.stem}.asl-ui-check.toml")
    try:
        tmp.write_text(text, encoding="utf-8")
        return _validate(project, tmp, timeout)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _validate(project, path: Path, timeout: float) -> dict:
    done = project._python(["-m", "asl_testing.ui.validate", "--root", str(project.root), str(path)], timeout)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "problems": [(done.stderr or done.stdout or "the check did not answer")[-2000:]],
                "channels": []}


# ---------------------------------------------------------------- what the editor offers

def _keywords(fn) -> list[dict]:
    """Keyword settings of a callable (the keyword-only and **kwargs of an adapter's __init__, along its bases)."""
    out, seen = [], set()
    targets = [c.__init__ for c in fn.__mro__] if isinstance(fn, type) else [fn]
    for target in targets:
        try:
            params = inspect.signature(target).parameters.values()
        except (TypeError, ValueError):
            continue
        more = False
        for p in params:
            if p.kind is p.VAR_KEYWORD:
                more = True
            elif p.kind in (p.KEYWORD_ONLY, p.POSITIONAL_OR_KEYWORD) and p.name not in ("self", "lines") \
                    and p.name not in seen:
                seen.add(p.name)
                default = None if p.default is p.empty else p.default
                out.append({"name": p.name, "default": default if isinstance(default, (int, float, str, bool))
                            or default is None else str(default)})
        if not more:
            break
    return out


def schema() -> dict:
    from asl_testing.bench.station import VIAS
    from asl_testing.psu.base import POWER_KEYS, PSU_TYPES, model_names, psu_class
    from asl_testing.psu.transport import TRANSPORTS

    vias = {}
    for name, cls in VIAS.items():
        vias[name] = {"class": f"{cls.__module__}:{cls.__qualname__}",
                      "line_keys": list(getattr(cls, "line_keys", ()) or ()),
                      "required": list(getattr(cls, "required", ()) or ()),
                      "section": _keywords(cls),
                      "paths": list(getattr(cls, "path_settings", ()) or ()),
                      "config_keys": dict(getattr(cls, "config_keys", None) or {})}
    protocols = []
    try:
        from asl_testing.adapter.uts import protocols as uts_protocols
        found = getattr(uts_protocols, "PROTOCOLS", None)
        protocols = sorted(found) if isinstance(found, dict) else []
    except Exception:                                   # noqa: BLE001
        pass
    for name in model_names():
        try:
            psu_class({"type": name})
        except Exception:                               # noqa: BLE001 - a helper module, not a model
            pass
    power = {}
    for name, cls in sorted(PSU_TYPES.items()):
        power[name] = {"keys": sorted(getattr(cls, "keys", ())), "outputs": cls.outputs,
                       "transport": cls.default_transport, "max_voltage": _finite(cls.max_voltage),
                       "max_current": _finite(cls.max_current)}
    return {
        "vias": vias,
        "protocols": protocols or ["ethernet", "rs422", "mil1553"],
        "power_keys": sorted(POWER_KEYS),
        "power_types": power,
        "transports": {name: {"keys": sorted(t.keys), "required": sorted(t.required)} for name, t in TRANSPORTS.items()},
        "output_keys": ["voltage", "current", "ovp"],
    }


def _finite(value):
    return None if value == float("inf") else value
