"""Editing station files from the interface.

- read(): the file as it is written (no local.toml, no [tool.asl] defaults), local.toml separately, the text.
- save(): the new content is written into the existing file with tomlkit, so comments and the order of the
  lines stay; it is checked first (asl_testing.ui.validate in a separate process, the same check a run does),
  and not written if the check finds a problem (unless force).
- create(): a new station file, empty or a copy of another one (text copy: comments come too).
- set_default(): [tool.asl] station of pyproject.toml.
- schema(): what the editor offers: vias and their settings, power types, HttpCom config keys per link.

Project code is never imported here: the check and the channel list run in a separate process.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Optional

from asl_testing.station.errors import StationError
from asl_testing.station.file import LINKS, TOP_KEYS, _entries, read_toml

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
LOCAL = "local"
TEMPLATE = """# {name}: station file (asl-ui).
#   pytest --station={name}           (unittest: ASL_STATION={name})
#   asl station check {name}
# Every line: logical name of the channel = {{ via = what carries it, settings of that line }}.

[interfaces]
"""


def _tomlkit():
    try:
        import tomlkit
    except ImportError:
        raise StationError("editing station files needs tomlkit (pip install tomlkit, or asl-testing[ui])") from None
    return tomlkit


# ---------------------------------------------------------------- reading

def flat_interfaces(table: dict) -> dict:
    """[interfaces] with every line under its "link.port" name (also when written [interfaces.rs422] p1 = ...)."""
    return {name: value for name, value in _entries(table or {})}


def normalized(data: dict) -> dict:
    out = json.loads(json.dumps(data, default=str))           # dates and such as text
    if "interfaces" in out:
        out["interfaces"] = flat_interfaces(out["interfaces"])
    return out


def path_of(folder: Path, name: str) -> Path:
    if name != LOCAL and not NAME.match(name):
        raise ValueError(f"bad station name {name!r} (letters, digits, _ . -)")
    return folder / f"{name}.toml"


def read(folder: Path, name: str) -> dict:
    path = path_of(folder, name)
    if not path.is_file():
        if name == LOCAL:
            return {"name": name, "path": str(path), "exists": False, "data": {}, "text": ""}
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

def check_data(data: dict, name: str) -> list[str]:
    """Problems that need no project code: keys, link names, via present."""
    problems = []
    if name != LOCAL:
        problems += [f"unknown key {k!r}" for k in data if k not in TOP_KEYS]
    for key, line in (data.get("interfaces") or {}).items():
        link, _, port = key.partition(".")
        if link not in LINKS or not port:
            problems.append(f"{key}: \"link.port\" expected (links: {', '.join(LINKS)})")
        elif not isinstance(line, dict) or (name != LOCAL and not line.get("via")):
            problems.append(f"{key}: via is missing")
    return problems


def save(project, name: str, data: dict, station: str = "", force: bool = False, dry_run: bool = False) -> dict:
    """Writes data into stations/<name>.toml (name "local": local.toml, checked with station).

    Returns {"saved", "problems", "text", "path", "backup"}; problems from the same check a run does.
    """
    folder = project.stations_dir
    path = path_of(folder, name)
    if name != LOCAL and not path.is_file():
        raise FileNotFoundError(f"no station file {path}")
    data = normalized(data)
    text = render(path, data, header="" if name != LOCAL else "# local.toml: settings of this computer "
                                                           "(not in the repository), laid over every station.\n")
    problems = check_data(data, name)
    target = station if name == LOCAL else name
    if not problems and target:
        problems = validate(project, target, {name: text})["problems"]
    out = {"saved": False, "problems": problems, "text": text, "path": str(path), "backup": ""}
    if dry_run or (problems and not force):
        return out
    out["backup"] = _backup(project, path)
    _write(path, text)
    out["saved"] = True
    return out


def create(project, name: str, copy_from: str = "") -> dict:
    folder = project.stations_dir
    if name == LOCAL:
        raise ValueError("local is not a station (it is laid over every station)")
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
    """Copy of the file before it is overwritten: <results>/.station-backup/<name>-<time>.toml."""
    if not path.is_file():
        return ""
    folder = project.results / ".station-backup"
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"{path.stem}-{time.strftime('%Y%m%d_%H%M%S')}{path.suffix}"
    shutil.copy2(path, copy)
    return str(copy)


# ---------------------------------------------------------------- the check (separate process)

def validate(project, name: str, replace: Optional[dict] = None, timeout: float = 120) -> dict:
    """The station check of a run (Station.load + check(channels)) in a separate process, on a copy of the
    stations folder where replace = {file name: new text} is put first. Returns problems and the channels."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "stations"
        if project.stations_dir.is_dir():
            shutil.copytree(project.stations_dir, copy, ignore=shutil.ignore_patterns("*.tmp", "__pycache__"))
        else:
            copy.mkdir()
        for file, text in (replace or {}).items():
            (copy / f"{file}.toml").write_text(text, encoding="utf-8")
        done = project._python(["-m", "asl_testing.ui.validate", "--root", str(project.root),
                                "--stations-dir", str(copy), name], timeout)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "problems": [(done.stderr or done.stdout or "the check did not answer")[-2000:]],
                "channels": []}


# ---------------------------------------------------------------- what the editor offers

def schema() -> dict:
    from asl_testing.psu.base import POWER_KEYS, PSU_TYPES, model_names, psu_class
    from asl_testing.psu.transport import TRANSPORTS
    from asl_testing.station.via import load_builtin

    VIAS = load_builtin()                               # every file of station/vias/
    vias = {}
    for name, kind in VIAS.items():
        vias[name] = {"keys": None if kind.keys is None else sorted(kind.keys),
                      "links": None if kind.links is None else sorted(x.value for x in kind.links)}
    if "httpcom" in vias:
        vias["httpcom"]["keys"] = ["com", "baudrate", "ip", "port", "local_port", "interface", "config"]
        vias["httpcom"]["free"] = True                          # any INI key of the line
    configs = {}
    try:
        from asl_testing.adapter.httpcom.protocols import EthernetProtocol, Mil1553Protocol, Rs422Protocol
        from asl_testing.adapter.httpcom.adapter import LINK_PROTOCOLS
        protocols = {"ethernet": EthernetProtocol, "rs422": Rs422Protocol, "mil1553": Mil1553Protocol}
        for link in LINKS:
            from asl_testing.channel.channel import Link
            cls = protocols.get(LINK_PROTOCOLS.get(Link(link)))
            if cls is not None:
                configs[link] = [{"name": f.name, "default": None if f.default is MISSING else f.default}
                                 for f in fields(cls.config_type)]
    except Exception:                                   # noqa: BLE001 - the editor works without them
        pass
    for name in model_names():                          # every model file of psu/ registers itself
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
        "links": LINKS,
        "top_keys": sorted(TOP_KEYS),
        "vias": vias,
        "httpcom_keys": ["url", "ini", "ini_format", "start", "stop", "ready_timeout", "client", "config_check",
                         "service"],
        "httpcom_configs": configs,
        "power_keys": sorted(POWER_KEYS),
        "power_types": power,
        "transports": {name: {"keys": sorted(t.keys), "required": sorted(t.required)} for name, t in TRANSPORTS.items()},
        "output_keys": ["voltage", "current", "ovp"],
        "manual_keys": ["ask", "confirm", "auto"],
    }


def _finite(value):
    return None if value == float("inf") else value
